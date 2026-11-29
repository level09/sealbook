"""Extraction runs and model routes against a throwaway Postgres per test."""

import hashlib
import os
import subprocess
import tempfile
import unittest
import uuid
from datetime import UTC, date, datetime
from io import BytesIO
from pathlib import Path
from unittest import mock

import httpx2
import orjson
from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from stk.migrations import (
    migrated_database_url,
)

from sealbook import blobs
from sealbook.ledger.contracts import Prop, Tier
from sealbook.ledger.models import (
    Blob,
    Payload,
    Principal,
    Run,
    RunEvent,
    Statement,
    StatementTier,
)
from sealbook.ledger.write import record_acquisition, verify_db
from sealbook.monitor import data as mdata
from sealbook.runs import routes
from sealbook.runs.worker import locate, valid_range, work_once
from sealbook.settings import Config

POSTGRES = make_url(Config.SQLALCHEMY_DATABASE_URI).get_backend_name() == "postgresql"
TEXT = "Register entry: Samir Haddad, born 1990-03-14 in Aleppo."
NAME = "Samir Haddad"


def completion(content: str, model="vendor/model-x-2026", provider="AcmeCloud"):
    return {
        "model": model,
        "provider": provider,
        "choices": [{"finish_reason": "stop", "message": {"content": content}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 20},
    }


def item(value, occurrence=1, prop="name", mention="Samir Haddad", valid=None):
    return {
        "mention": mention,
        "prop": prop,
        "value": {"text": value, "lang": "en"},
        "occurrence": occurrence,
        "evidence": ["printed_text"],
        "valid": valid,
    }


class LocateTest(unittest.TestCase):
    def test_nth_exact_occurrence(self):
        text = "يوسف خالد، ثم يوسف"
        self.assertEqual(locate(text, "يوسف", 1), {"start": 0, "end": 4})
        self.assertEqual(locate(text, "يوسف", 2), {"start": 14, "end": 18})
        self.assertIsNone(locate(text, "يوسف", 3))
        self.assertIsNone(locate(text, "", 1))
        self.assertIsNone(locate(text, "Yusuf", 1))

    def test_quote_across_a_line_break(self):
        text = "وفاة بتوقف قلب\nونحول"
        self.assertEqual(locate(text, "بتوقف قلب ونحول", 1), {"start": 5, "end": 20})
        self.assertIsNone(locate(text, "قلبونحول", 1))

    def test_valid_range(self):
        d = date.fromisoformat
        self.assertEqual(valid_range(None), (None, None))
        self.assertEqual(valid_range("2013"), (d("2013-01-01"), d("2013-12-31")))
        self.assertEqual(valid_range("2013-02"), (d("2013-02-01"), d("2013-02-28")))
        self.assertEqual(valid_range("2013-09-17"), (d("2013-09-17"),) * 2)
        for bad in ("2013-13", "17-09-2013", "soon"):
            with self.assertRaises(ValueError):
                valid_range(bad)


class WhereaboutsTest(unittest.TestCase):
    """Extraction proposes where a person says they or someone else were: who,
    where, the day, the time of day or range when the text gives one, and in
    whose words, quoted from the passage. The never-there case lost every alibi
    because the prompt asked only where someone "was seen"."""

    TEXT = (
        "Statement of Mara Quill. On Saturday 14 March 2026 I drove to my sister "
        "Jo's house in Brindle Cross. I was there from about six until past "
        "midnight."
    )

    def answer(self, **seen):
        return {
            "statements": [
                item("Mara Quill", mention="Mara Quill")
                | {"time": None, "account": None},
                item(
                    "Brindle Cross",
                    prop="seen_at",
                    mention="Mara Quill",
                    valid="2026-03-14",
                )
                | {"time": "18:00-24:00", "account": "own"}
                | seen,
            ],
            "events": [],
        }

    def test_prompt_and_schema_ask_for_whereabouts_in_whose_words(self):
        from sealbook.runs.worker import EXTRACT_SCHEMA, EXTRACT_SYSTEM

        fields = EXTRACT_SCHEMA["schema"]["properties"]["statements"]["items"]
        self.assertIn("time", fields["required"])
        self.assertIn("account", fields["required"])
        self.assertIn("own account", EXTRACT_SYSTEM)

    def test_time_and_account_are_kept_on_a_place(self):
        from sealbook.runs.worker import facts

        [name, seen], _ = facts(self.answer(), self.TEXT)
        self.assertEqual(
            seen["value"],
            {
                "text": "Brindle Cross",
                "lang": "en",
                "time": "18:00-24:00",
                "account": "own",
            },
        )
        self.assertEqual(name["value"], {"text": "Mara Quill", "lang": "en"})

    def test_a_time_not_in_clock_form_is_left_out(self):
        from sealbook.runs.worker import facts

        for bad in ("six", "25:00", "18:00-", "18:00-02:00-04:00"):
            [_, seen], _ = facts(self.answer(time=bad), self.TEXT)
            self.assertNotIn("time", seen["value"], bad)
        # An answer recorded before the fields existed still reads.
        old = self.answer()
        for s in old["statements"]:
            del s["time"], s["account"]
        [_, seen], _ = facts(old, self.TEXT)
        self.assertEqual(seen["value"], {"text": "Brindle Cross", "lang": "en"})


@unittest.skipUnless(POSTGRES, "runs need Postgres (set SQLALCHEMY_DATABASE_URI)")
class RunsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(mock.patch.object(Config, "EMBEDDING_MODEL", None))
        self.enterContext(
            mock.patch.object(Config, "EMBEDDING_URL", "http://local.test")
        )
        # These tests mock an Ollama-style /api/embed server with a model that reads
        # images and audio, as EmbeddingGemma 2 does.
        self.enterContext(mock.patch.object(Config, "EMBEDDING_ROUTE", "local"))
        self.enterContext(
            mock.patch.object(Config, "EMBEDDING_MEDIA", ("audio", "image"))
        )
        url = self.enterContext(
            migrated_database_url("sealbook", Config.SQLALCHEMY_DATABASE_URI)
        )
        self.url = make_url(url)
        blob_dir = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(mock.patch.object(Config, "BLOB_DIR", blob_dir))
        self.enterContext(
            mock.patch.dict(
                os.environ,
                {
                    "ROUTE_LOCAL_BASE_URL": "http://local.test/v1",
                    # Mocked transports never send it; the live test uses the real one.
                    "OPENROUTER_API_KEY": os.environ.get("OPENROUTER_API_KEY")
                    or "test-key",
                },
            )
        )
        self.requests = []

    async def asyncSetUp(self):
        self.engine = create_async_engine(self.url)
        self.Session = async_sessionmaker(self.engine, expire_on_commit=False)
        async with self.Session() as s, s.begin():
            self.human = Principal(kind="human", name="analyst")
            self.agent = Principal(kind="agent", name="extractor")
            s.add_all([self.human, self.agent])
            await s.flush()

    async def asyncTearDown(self):
        await self.engine.dispose()

    def transport(self, body=None, error=None):
        def handle(request):
            self.requests.append(request)
            if error:
                raise error
            from sealbook.discovery.embeddings import QUERY_PREFIX, TEXT_PROBES

            inputs = orjson.loads(request.content).get("input", [])
            response = body
            if (
                inputs[-6:-4] == [QUERY_PREFIX + q for q in TEXT_PROBES]
                and body
                and "embeddings" in body
            ):
                data = list(body["embeddings"])
                for index in range(6):
                    vector = [0.0] * 768
                    vector[index + 1] = 1.0
                    data.append(vector)
                response = body | {"embeddings": data}
            return httpx2.Response(200, json=response)

        return httpx2.MockTransport(handle)

    async def queue(
        self,
        data=TEXT.encode(),
        mime="text/plain",
        sensitivity="ordinary",
        route="cloud",
        tool="extract",
        investigation=None,
        **inputs,
    ):
        async with self.Session() as s, s.begin():
            blob = await blobs.put(s, data, mime, Config.BLOB_DIR)
            acq = await record_acquisition(
                s,
                blob_sha256=blob.sha256,
                origin="device:test",
                collector_id=self.human.id,
                at=datetime.now(UTC),
                context={"investigation": investigation} if investigation else {},
                sensitivity=sensitivity,
                doc_type="register",
            )
            run = Run(
                principal_id=self.agent.id,
                tool=tool,
                route=route,
                model_requested="vendor/model-x",
                inputs={"blobs": [blob.sha256], "acquisition": str(acq.id), **inputs},
            )
            s.add(run)
        return run.id

    async def events(self, run_id):
        async with self.Session() as s:
            q = select(RunEvent).where(RunEvent.run_id == run_id).order_by(RunEvent.id)
            return list((await s.execute(q)).scalars())

    async def get_run(self, run_id):
        async with self.Session() as s:
            return await s.get(Run, run_id)

    async def test_sensitive_input_refused_on_cloud(self):
        run_id = await self.queue(sensitivity="sensitive", route="cloud")
        await work_once(self.Session, transport=self.transport(completion("{}")))
        run = await self.get_run(run_id)
        self.assertEqual(run.status, "failed")
        self.assertIn("not allowed", run.error)
        self.assertEqual(self.requests, [])
        self.assertEqual([e.stage for e in await self.events(run_id)][-1], "failed")

    async def test_sensitive_input_refused_on_anthropic(self):
        run_id = await self.queue(sensitivity="sensitive", route="anthropic")
        await work_once(self.Session, transport=self.transport(completion("{}")))
        run = await self.get_run(run_id)
        self.assertEqual(run.status, "failed")
        self.assertIn("route anthropic not allowed", run.error)
        self.assertEqual(self.requests, [])

    async def test_local_down_fails_without_other_route(self):
        run_id = await self.queue(sensitivity="sensitive", route="local")
        down = self.transport(error=httpx2.ConnectError("refused"))
        with mock.patch.object(routes, "CONNECT_RETRY_SECONDS", 0):
            await work_once(self.Session, transport=down)
        run = await self.get_run(run_id)
        self.assertEqual(run.status, "failed")
        # Tried once more, as any connection that never opened, and never elsewhere.
        self.assertEqual([r.url.host for r in self.requests], ["local.test"] * 2)
        self.assertFalse(await work_once(self.Session, transport=down))

    async def test_extract_spans_tiers_events_and_tamper(self):
        out = {
            "statements": [
                item(NAME),
                item("Aleppo", 2, prop="place_of_birth"),  # no second occurrence
                item("Aleppo", prop="seen_at", valid="1990-03"),
            ]
        }
        run_id = await self.queue()
        await work_once(
            self.Session,
            transport=self.transport(completion(orjson.dumps(out).decode())),
        )
        run = await self.get_run(run_id)
        self.assertEqual(run.status, "done", run.error)
        self.assertEqual(
            (run.route, run.model_served, run.provider_served),
            ("cloud", "vendor/model-x-2026", "AcmeCloud"),
        )
        self.assertEqual(run.endpoint, "https://openrouter.ai/api/v1/chat/completions")
        sent = orjson.loads(self.requests[0].content)
        self.assertEqual(sent["response_format"]["type"], "json_schema")
        self.assertNotIn("tools", sent)
        async with self.Session() as s:
            raw = blobs.read(await s.get(Blob, run.raw_output_ref), Config.BLOB_DIR)
            self.assertEqual(run.output_hash, hashlib.sha256(raw).hexdigest())
            self.assertEqual(orjson.loads(raw)["provider"], "AcmeCloud")
            rows = (
                await s.execute(
                    select(Statement.prop, Statement.subject, StatementTier.tier)
                    .join(StatementTier, StatementTier.statement_id == Statement.id)
                    .where(Statement.run_id == run_id)
                )
            ).all()
            tiers = {prop: tier for prop, _, tier in rows}
            seen = (
                await s.execute(select(Statement).where(Statement.prop == Prop.SEEN_AT))
            ).scalar_one()
            self.assertEqual(
                (seen.valid_from, seen.valid_to),
                (date(1990, 3, 1), date(1990, 3, 31)),
            )
            self.assertEqual(tiers[Prop.NAME], Tier.UNCONFIRMED)
            self.assertEqual(tiers[Prop.PLACE_OF_BIRTH], Tier.REJECTED)
            self.assertEqual(len({subj for _, subj, _ in rows}), 1)  # one mention
            self.assertEqual(await verify_db(s), [])

        events = await self.events(run_id)
        self.assertEqual([e.seq for e in events], list(range(1, len(events) + 1)))
        self.assertEqual(
            [e.stage for e in events],
            [
                "claimed",
                "input_read",
                "model_called",
                "dropped",
                "statements_written",
                "sealed",
            ],
        )
        self.assertEqual(events[3].drop_reason, "quote_not_in_text")
        self.assertEqual(events[4].counts["dropped"], 1)

        async with self.Session() as s, s.begin():
            (await s.get(Run, run_id)).model_served = "vendor/other-model"
        async with self.Session() as s:
            self.assertTrue(any("modified" in p for p in await verify_db(s)))

    async def test_assess_writes_the_first_pass_with_quotes(self):
        text = (
            "Shelling hit the market in Kafr Nabl this morning; two men were wounded."
        )
        answer = {
            "lang": "en",
            "content": "incident",
            "reliability": "some_evidence",
            "triage_quote": "two men were wounded",
            "why": "The text reports wounded civilians at a market.",
            "title": "Shelling hits market, two wounded",
            "title_ar": "قصف يصيب السوق وجرح رجلين",
            "title_quote": "Shelling hit the market",
            "description": [
                {
                    "line": "A market in Kafr Nabl was shelled.",
                    "quote": "Shelling hit the market in Kafr Nabl",
                },
                {"line": "A clinic was hit.", "quote": "the clinic"},
            ],
            "labels": [
                {"label": "Type, Martial, Shelling", "quote": "Shelling"},
                {"label": "Type, Martial, Shelling", "quote": "Shelling"},
            ],
        }
        run_id = await self.queue(data=text.encode(), tool="assess")
        await work_once(
            self.Session,
            transport=self.transport(completion(orjson.dumps(answer).decode())),
        )
        run = await self.get_run(run_id)
        self.assertEqual(run.status, "done", run.error)
        async with self.Session() as s:
            rows = (
                await s.execute(
                    select(Statement, Payload.value, StatementTier.tier)
                    .join(Payload, Payload.commitment == Statement.commitment)
                    .join(StatementTier, StatementTier.statement_id == Statement.id)
                    .where(Statement.run_id == run_id)
                )
            ).all()
            self.assertEqual(await verify_db(s), [])
        props = sorted(st.prop for st, _, _ in rows)
        # The clinic line quotes words the text lacks; the repeated label is one.
        self.assertEqual(props, ["description", "label", "title", "triage"])
        self.assertTrue(all(t == Tier.UNCONFIRMED for _, _, t in rows))
        for st, value, _ in rows:
            self.assertEqual(text[st.span["start"] : st.span["end"]], value["text"])
        triage = next(v for st, v, _ in rows if st.prop == Prop.TRIAGE)
        self.assertEqual(
            mdata.display(triage, Prop.TRIAGE),
            "Incident, some sign of a violation, high priority",
        )
        events = await self.events(run_id)
        self.assertEqual(sum(e.drop_reason == "quote_not_in_text" for e in events), 1)

    async def test_assess_a_photo_pins_each_part_to_a_box(self):
        png = BytesIO()
        Image.new("RGB", (200, 100), (90, 90, 90)).save(png, format="PNG")
        answer = {
            "content": "post_incident",
            "reliability": "some_evidence",
            "triage_box": [0, 0, 1000, 1000],
            "why": "Damage is visible.",
            "title": "Damaged wall",
            "title_ar": "جدار متضرر",
            "title_box": [100, 100, 600, 900],
            "description": [
                {"line": "A wall has a hole.", "box": [200, 200, 400, 400]},
                {"line": "Nothing.", "box": [500, 500, 500, 600]},
            ],
            "labels": [
                {"label": "Property/Buildings", "box": [0, 0, 1000, 1000]},
                {"label": "Property/Buildings, Damaged", "box": [0, 0, 500, 1000]},
            ],
        }
        run_id = await self.queue(data=png.getvalue(), mime="image/png", tool="assess")
        await work_once(
            self.Session,
            transport=self.transport(completion(orjson.dumps(answer).decode())),
        )
        run = await self.get_run(run_id)
        self.assertEqual(run.status, "done", run.error)
        sent = orjson.loads(self.requests[0].content)
        self.assertEqual(sent["messages"][1]["content"][0]["type"], "image_url")
        async with self.Session() as s:
            rows = (
                await s.execute(
                    select(Statement, Payload.value)
                    .join(Payload, Payload.commitment == Statement.commitment)
                    .where(Statement.run_id == run_id)
                )
            ).all()
            self.assertEqual(await verify_db(s), [])
        spans = {st.prop: st.span for st, _ in rows}
        self.assertEqual(spans[Prop.TITLE], {"page": 1, "bbox": [20, 10, 120, 90]})
        # The empty box is dropped; the parent label gives way to its sub-label.
        self.assertEqual(sum(st.prop == Prop.DESCRIPTION for st, _ in rows), 1)
        [label] = [v for st, v in rows if st.prop == Prop.LABEL]
        self.assertEqual(
            mdata.display(label, Prop.LABEL), "Seen: Property/Buildings, Damaged"
        )
        # Its words become text derived from the photo, indexed as its description.
        [(derived, source)] = [
            (st, v) for st, v in rows if st.prop == Prop.DERIVED_FROM
        ]
        async with self.Session() as s:
            text = blobs.read(await s.get(Blob, derived.subject[5:]), Config.BLOB_DIR)
            index = await s.scalar(
                select(Run).where(
                    Run.tool == "index",
                    Run.inputs["blobs"][0].astext == derived.subject[5:],
                )
            )
        self.assertEqual(text.decode(), "Damaged wall\nجدار متضرر\nA wall has a hole.")
        [photo] = {st.subject for st, _ in rows if st.prop == Prop.TITLE}
        self.assertEqual(source, {"blob": photo[5:]})
        self.assertEqual(index.inputs["segment_kind"], "description")

    async def test_a_reported_event_keeps_only_place_words_the_text_has(self):
        text = "Warplanes struck the market in Kafr Nabl on 2016-05-17.\n"
        event = {
            "what": "Warplanes struck the market",
            "lang": "en",
            "kind": "airstrike",
            "place": "the market in Kafr Nabl",
            "town": "Kafranbel",  # the model's spelling, not the text's
            "date": "2016-05-17",
        }
        run_id = await self.queue(data=text.encode())
        out = {"statements": [], "events": [event]}
        await work_once(
            self.Session,
            transport=self.transport(completion(orjson.dumps(out).decode())),
        )
        self.assertEqual((await self.get_run(run_id)).status, "done")
        async with self.Session() as s:
            st = (
                await s.execute(select(Statement).where(Statement.run_id == run_id))
            ).scalar_one()
            value = (await s.get(Payload, st.commitment)).value
        self.assertEqual(st.prop, Prop.REPORTS)
        self.assertTrue(st.subject.startswith("blob:"))
        self.assertEqual(st.span, {"start": 0, "end": 27})
        self.assertEqual(st.valid_from, date(2016, 5, 17))
        self.assertEqual(value["place"], "the market in Kafr Nabl")
        self.assertNotIn("town", value)

    async def test_a_headline_or_link_is_not_a_person(self):
        headline = "#Aleppo airstrike hits the market this morning near the old souk"
        text = f"{TEXT}\n{headline}\nhttps://video.test/x\nPosted in Aleppo."
        out = {
            "statements": [
                item(NAME),
                item(headline, mention="post"),
                item("Aleppo", prop="seen_at", mention="post"),
                item("https://video.test/x", mention="link"),
            ]
        }
        run_id = await self.queue(data=text.encode())
        await work_once(
            self.Session,
            transport=self.transport(completion(orjson.dumps(out).decode())),
        )
        self.assertEqual((await self.get_run(run_id)).status, "done")
        async with self.Session() as s:
            written = (
                await s.execute(
                    select(Statement.prop).where(Statement.run_id == run_id)
                )
            ).scalars()
            self.assertEqual(list(written), [Prop.NAME])
        drops = [e.drop_reason for e in await self.events(run_id) if e.drop_reason]
        self.assertEqual(drops, ["not_a_person"] * 3)

    async def test_placeholder_dates_keep_the_quoted_claims(self):
        # Recorded from openai/gpt-4o-mini on OpenRouter, 2026-10-24: both claims
        # quote real spans, but `valid` echoed the string "null" and the old code
        # dropped them, so a real model wrote no claims at all.
        recorded = (
            '{"statements":[{"mention":"Samir Haddad","prop":"birth_date","value":'
            '{"text":"1990-03-14","lang":"en"},"occurrence":1,"valid":"null",'
            '"evidence":["registry_stamp"]},{"mention":"Samir Haddad","prop":'
            '"place_of_birth","value":{"text":"Aleppo","lang":"en"},"occurrence":1,'
            '"valid":"YYYY-MM-DD","evidence":["registry_stamp"]}]}'
        )
        run_id = await self.queue()
        await work_once(
            self.Session,
            transport=self.transport(completion(recorded, model="openai/gpt-4o-mini")),
        )
        self.assertEqual((await self.get_run(run_id)).status, "done")
        [counts] = [
            e.counts
            for e in await self.events(run_id)
            if e.stage == "statements_written"
        ]
        self.assertEqual(
            {k: counts[k] for k in ("proposed", "written", "dropped", "undated")},
            {"proposed": 2, "written": 2, "dropped": 0, "undated": 2},
        )
        async with self.Session() as s:
            rows = (
                await s.execute(
                    select(Statement.span, Statement.valid_from, StatementTier.tier)
                    .join(StatementTier, StatementTier.statement_id == Statement.id)
                    .where(Statement.run_id == run_id)
                )
            ).all()
        self.assertEqual(
            sorted(rows, key=lambda r: r[0]["start"]),
            [
                ({"start": 35, "end": 45}, None, Tier.UNCONFIRMED),
                ({"start": 49, "end": 55}, None, Tier.UNCONFIRMED),
            ],
        )
        sent = orjson.loads(self.requests[0].content)
        valid = sent["response_format"]["json_schema"]["schema"]["properties"][
            "statements"
        ]["items"]["properties"]["valid"]
        self.assertEqual(valid["anyOf"][1], {"type": "null"})

    async def test_empty_input_is_a_drop_event(self):
        run_id = await self.queue(data=b"  \n")
        await work_once(self.Session, transport=self.transport(completion("{}")))
        events = await self.events(run_id)
        self.assertEqual(events[1].drop_reason, "empty_text")
        self.assertEqual(self.requests, [])
        self.assertEqual((await self.get_run(run_id)).status, "done")

    async def test_embedding_indexes_exact_spans_and_skips_existing_model(self):
        from sealbook.discovery.models import Segment, SegmentEmbedding

        run_id = await self.queue(tool="embed", route="local")
        body = {
            "model": "vendor/model-x",
            "embeddings": [[1.0] + [0.0] * 767],
        }
        await work_once(self.Session, transport=self.transport(body))
        self.assertEqual((await self.get_run(run_id)).status, "done")
        async with self.Session() as s:
            rows = (
                await s.execute(
                    select(Segment).join(
                        SegmentEmbedding, SegmentEmbedding.segment_id == Segment.id
                    )
                )
            ).scalars()
            self.assertEqual([(r.start, r.end) for r in rows], [(0, len(TEXT))])
            self.assertEqual(await verify_db(s), [])
        second = await self.queue(tool="embed", route="local")
        await work_once(self.Session, transport=self.transport(body))
        self.assertEqual((await self.get_run(second)).status, "done")
        # The second acquisition retains custody while the unchanged source is not embedded twice.
        self.assertEqual(len(self.requests), 1)

    async def test_embedding_dimension_failure_leaves_no_search_rows(self):
        from sealbook.discovery.models import SegmentEmbedding

        run_id = await self.queue(tool="embed", route="local")
        await work_once(
            self.Session,
            transport=self.transport(
                {"model": "vendor/model-x", "embeddings": [[1, 2]]}
            ),
        )
        self.assertEqual((await self.get_run(run_id)).status, "failed")
        async with self.Session() as s:
            self.assertEqual(
                (await s.execute(select(SegmentEmbedding))).scalars().all(), []
            )

    async def test_explicit_rebuild_replaces_an_old_model_alias_index(self):
        from sealbook.discovery.models import SegmentEmbedding

        body = {
            "model": "served-v1",
            "embeddings": [[1.0] + [0.0] * 767],
        }
        await self.queue(tool="embed", route="local")
        await work_once(self.Session, tools=["embed"], transport=self.transport(body))
        rid = await self.queue(tool="embed", route="local", rebuild=True)
        await work_once(
            self.Session,
            tools=["embed"],
            transport=self.transport(body | {"model": "served-v2"}),
        )
        async with self.Session() as s:
            row = (await s.execute(select(SegmentEmbedding))).scalar_one()
            self.assertEqual(row.run_id, rid)
            self.assertEqual((await s.get(Run, rid)).model_served, "served-v2")
            self.assertEqual(await verify_db(s), [])

    async def test_actor_change_queues_a_followup_behind_a_running_job(self):
        from sealbook.discovery.service import queue_actor
        from sealbook.ledger.models import Acquisition

        self.enterContext(
            mock.patch.object(Config, "EMBEDDING_MODEL", "vendor/model-x")
        )
        rid = await self.queue(tool="embed_actor", route="local")
        async with self.Session() as s, s.begin():
            running = await s.get(Run, rid)
            running.status = "running"
            running.inputs = {
                **running.inputs,
                "subject": "person:example",
                "investigation": "",
            }
            acq = await s.get(Acquisition, uuid.UUID(running.inputs["acquisition"]))
            await queue_actor(s, "person:example", acq)
        async with self.Session() as s:
            statuses = list(
                (
                    await s.execute(select(Run.status).where(Run.tool == "embed_actor"))
                ).scalars()
            )
            self.assertCountEqual(statuses, ["running", "queued"])

    async def test_actor_embedding_is_excluded_after_its_profile_changes(self):
        from sealbook.discovery import service
        from sealbook.discovery.models import EmbeddingSpace, EntityEmbedding
        from sealbook.ledger.contracts import StatementIn
        from sealbook.ledger.write import append

        self.enterContext(
            mock.patch.object(Config, "EMBEDDING_MODEL", "vendor/model-x")
        )
        await self.queue(route="local")
        await work_once(
            self.Session,
            tools=["extract"],
            transport=self.transport(
                completion(orjson.dumps({"statements": [item(NAME)]}).decode())
            ),
        )
        response = {
            "model": "vendor/model-x",
            "embeddings": [[1.0] + [0.0] * 767],
        }
        await work_once(
            self.Session, tools=["embed_actor"], transport=self.transport(response)
        )
        async with self.Session() as s:
            profile = (await s.execute(select(EntityEmbedding))).scalar_one()
            subject = profile.subject
            space = await s.scalar(select(EmbeddingSpace.id))
            found = await service.actor_search(
                s,
                "unmatched question",
                {"investigation": None, "time": None},
                ([1.0] + [0.0] * 767, space),
            )
            self.assertEqual([r["subject"] for r in found], [subject])
        async with self.Session() as s, s.begin():
            name = await s.scalar(select(Statement).where(Statement.prop == Prop.NAME))
            await append(
                s,
                StatementIn(
                    subject=subject,
                    prop=Prop.FATHER_NAME,
                    value={"text": "Samir", "lang": "en"},
                    author_id=self.human.id,
                    span_blob=name.span_blob,
                    span={"start": 16, "end": 21},
                ),
            )
        async with self.Session() as s:
            found = await service.actor_search(
                s,
                "unmatched question",
                {"investigation": None, "time": None},
                ([1.0] + [0.0] * 767, space),
            )
            self.assertEqual(found, [])

    async def test_new_actor_model_does_not_reuse_an_old_queued_job(self):
        from sealbook.discovery.service import queue_actor
        from sealbook.ledger.models import Acquisition

        rid = await self.queue(tool="embed_actor", route="local")
        async with self.Session() as s, s.begin():
            old = await s.get(Run, rid)
            old.inputs = {
                **old.inputs,
                "subject": "person:example",
                "investigation": "",
            }
            acq = await s.get(Acquisition, uuid.UUID(old.inputs["acquisition"]))
            with mock.patch.object(Config, "EMBEDDING_MODEL", "vendor/new-model"):
                await queue_actor(s, "person:example", acq, rebuild=True)
        async with self.Session() as s:
            models = list((await s.execute(select(Run.model_requested))).scalars())
            self.assertCountEqual(models, ["vendor/model-x", "vendor/new-model"])

    async def test_keyword_search_keeps_investigations_separate(self):
        from sealbook.discovery.service import search

        for case in ("one", "two"):
            await self.queue(
                data=f"shared phrase in case {case}".encode(),
                tool="index",
                route="local",
                investigation=case,
            )
            await work_once(self.Session, tools=["index"])
        async with self.Session() as s:
            found = await search(
                s, "shared phrase", "keyword", {"investigation": "one", "time": None}
            )
            self.assertEqual(len(found), 1)
            blob = await s.get(Blob, found[0]["sha256"])
            self.assertEqual(
                blobs.read(blob, Config.BLOB_DIR), b"shared phrase in case one"
            )

    async def test_audio_fingerprint_recovers_an_excerpt_without_picture(self):
        import subprocess
        from pathlib import Path

        from sealbook.ledger.models import Payload

        original = (
            Path(__file__).resolve().parents[1] / "acceptance/data/witness_clip.ogg"
        )
        excerpt = Path(Config.BLOB_DIR) / "excerpt.wav"
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-ss",
                "8",
                "-t",
                "12",
                "-i",
                str(original),
                str(excerpt),
            ],
            check=True,
            capture_output=True,
        )
        for path, mime in ((original, "audio/ogg"), (excerpt, "audio/wav")):
            rid = await self.queue(
                data=path.read_bytes(), mime=mime, tool="fingerprint", route="local"
            )
            await work_once(self.Session, tools=["fingerprint"])
            run = await self.get_run(rid)
            self.assertEqual(run.status, "done", run.error)
        async with self.Session() as s:
            value = await s.scalar(
                select(Payload.value)
                .join(Statement, Statement.commitment == Payload.commitment)
                .where(Statement.prop == Prop.MEDIA_MATCH)
            )
            self.assertIsNone(value["picture"])
            self.assertLess(abs(value["sound"]["offset_ms"] - 8000), 500)
            self.assertEqual(await verify_db(s), [])

    async def test_perceptual_media_match_is_a_reviewable_proposal(self):
        from io import BytesIO

        import numpy as np
        from PIL import Image

        pixels = np.random.default_rng(7).integers(
            0, 256, (256, 256, 3), dtype=np.uint8
        )
        image = Image.fromarray(pixels)
        png, jpg = BytesIO(), BytesIO()
        image.save(png, format="PNG")
        image.save(jpg, format="JPEG", quality=90)
        for data, mime in (
            (png.getvalue(), "image/png"),
            (jpg.getvalue(), "image/jpeg"),
        ):
            run_id = await self.queue(
                data=data, mime=mime, tool="fingerprint", route="local"
            )
            await work_once(self.Session)
            run = await self.get_run(run_id)
            self.assertEqual(run.status, "done", run.error)
        async with self.Session() as s:
            matches = (
                (
                    await s.execute(
                        select(Statement).where(Statement.prop == Prop.MEDIA_MATCH)
                    )
                )
                .scalars()
                .all()
            )
            self.assertEqual(len(matches), 1)
            self.assertEqual(
                (await s.get(StatementTier, matches[0].id)).tier, "unconfirmed"
            )
            self.assertEqual(await verify_db(s), [])

    async def test_ocr_derives_text_and_queues_extract(self):
        run_id = await self.queue(
            data=b"\x89PNG fake",
            mime="image/png",
            tool="ocr",
            extract_route="local",
            extract_model="m/e",
        )
        answer = orjson.dumps({"has_text": True, "text": TEXT}).decode()
        await work_once(self.Session, transport=self.transport(completion(answer)))
        self.assertEqual((await self.get_run(run_id)).status, "done")
        async with self.Session() as s:
            derived = (
                await s.execute(select(Statement).where(Statement.run_id == run_id))
            ).scalar_one()
            self.assertEqual(derived.prop, Prop.DERIVED_FROM)
            child = (
                await s.execute(select(Run).where(Run.tool == "extract"))
            ).scalar_one()
            self.assertEqual(
                child.inputs["blobs"][0], derived.subject.removeprefix("blob:")
            )
            # Extraction keeps the route its own policy chose, not the OCR one.
            self.assertEqual((child.route, child.model_requested), ("local", "m/e"))

    async def test_ocr_without_text_stores_nothing(self):
        # A generative model once wrote this sentence for a photo with no text.
        said = {"has_text": False, "text": "There is no text in this image."}
        llm = await self.queue(data=b"\x89PNG one", mime="image/png", tool="ocr")
        vision = await self.queue(
            data=b"\x89PNG two", mime="image/png", tool="ocr", route="vision"
        )

        def handle(request):
            self.requests.append(request)
            if request.url.host == "vision.googleapis.com":
                return httpx2.Response(200, json={"responses": [{}]})
            return httpx2.Response(200, json=completion(orjson.dumps(said).decode()))

        with mock.patch.dict(os.environ, {"GOOGLE_VISION_API_KEY": "test"}):
            for _ in range(4):
                await work_once(self.Session, transport=httpx2.MockTransport(handle))
        (sent,) = [r for r in self.requests if r.url.host == "vision.googleapis.com"]
        body = orjson.loads(sent.content)["requests"][0]
        self.assertEqual(body["features"], [{"type": "vendor/model-x"}])
        self.assertEqual(sent.headers["x-goog-api-key"], "test")
        for run_id in (llm, vision):
            run = await self.get_run(run_id)
            self.assertEqual(run.status, "done", run.error)
            async with self.Session() as s:
                written = await s.scalar(
                    select(func.count()).where(Statement.run_id == run_id)
                )
            self.assertEqual(written, 0)
        self.assertEqual(
            (await self.get_run(vision)).provider_served, "Google Cloud Vision"
        )

    async def test_video_first_pass_rests_on_frames_and_speech(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "clip.mp4")
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc2=size=64x64:rate=5:duration=4",
                    "-pix_fmt",
                    "yuv420p",
                    out,
                ],
                check=True,
            )
            clip = Path(out).read_bytes()
        said = "the market was shelled"
        async with self.Session() as s, s.begin():
            transcript = await blobs.put(
                s, said.encode(), "text/plain; charset=utf-8", Config.BLOB_DIR
            )
        run_id = await self.queue(
            data=clip, mime="video/mp4", tool="assess", transcript=transcript.sha256
        )
        rest = {"frame": 2, "quote": ""}
        answer = {
            "lang": "en",
            "content": "incident",
            "reliability": "some_evidence",
            "why": "The speaker says it.",
            "triage_rests": {"frame": 0, "quote": "was shelled"},
            "title": "Market shelled",
            "title_ar": "قصف السوق",
            "title_rests": rest,
            "description": [
                {"line": "A test card.", "rests": {"frame": 7, "quote": ""}}
            ],
            "seen_labels": [],
            "said_labels": [],
        }
        transport = self.transport(completion(orjson.dumps(answer).decode()))
        await work_once(self.Session, transport=transport)
        run = await self.get_run(run_id)
        self.assertEqual(run.status, "done", run.error)
        sent = orjson.loads(self.requests[0].content)["messages"][1]["content"]
        # Four seconds give four frames, then the transcript.
        self.assertEqual(sum(p["type"] == "image_url" for p in sent), 4)
        self.assertEqual(sent[-1]["text"], f"Transcript:\n{said}")
        async with self.Session() as s:
            rows = {
                st.prop: st
                for st in (
                    await s.execute(select(Statement).where(Statement.run_id == run_id))
                ).scalars()
            }
        # The line on frame 7 of 4 is dropped; the others rest where they say, and
        # the title is kept as the video's description text.
        self.assertEqual(set(rows), {Prop.TRIAGE, Prop.TITLE, Prop.DERIVED_FROM})
        self.assertEqual(rows[Prop.TRIAGE].span_blob, transcript.sha256)
        self.assertEqual(rows[Prop.TRIAGE].span, {"start": 11, "end": 22})
        self.assertEqual(rows[Prop.TITLE].span, {"ms": [1500, 2500]})
        self.assertEqual(rows[Prop.TITLE].subject, rows[Prop.TRIAGE].subject)

    @unittest.skipUnless(os.environ.get("OPENROUTER_API_KEY"), "no OPENROUTER_API_KEY")
    async def test_live_openrouter_extract(self):
        run_id = await self.queue(route="cloud")
        async with self.Session() as s, s.begin():
            (await s.get(Run, run_id)).model_requested = "openai/gpt-4o-mini"
        await work_once(self.Session)
        run = await self.get_run(run_id)
        self.assertEqual(run.status, "done", run.error)
        self.assertTrue(run.model_served.startswith("openai/gpt-4o-mini"))
        self.assertTrue(run.provider_served)
        written = [
            e for e in await self.events(run_id) if e.stage == "statements_written"
        ]
        counts = written[0].counts
        # Quotes located server-side: most proposals must land on real spans.
        self.assertGreater(counts["proposed"], 0)
        self.assertLess(counts["dropped"], counts["proposed"], counts)
        async with self.Session() as s:
            located = (
                await s.execute(
                    select(Statement.prop).where(
                        Statement.run_id == run_id, Statement.span.is_not(None)
                    )
                )
            ).scalars()
            self.assertIn(Prop.NAME, set(located))
            self.assertEqual(await verify_db(s), [])
