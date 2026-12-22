"""Conclusions on a case: the signed write path, status changes, the rule that a
conclusion whose citations fall no longer stands, who may do what, erasure, the
drafter's fixed run and the package opening. Synthetic case on a throwaway Postgres."""

import re
import tempfile
import unittest
import uuid
from datetime import UTC, datetime
from unittest import mock

import stk
import stk.app  # noqa: F401 (registers the CLI before the seed module loads)
import stk.extensions as ext
from quart_security import hash_password
from sqlalchemy import delete, select
from sqlalchemy.engine import make_url
from stk.agent_login import create_agent_login_token
from stk.migrations import migrated_database_url
from stk.user.models import Role, User

from sealbook import blobs
from sealbook.agents import ask, conclude, read
from sealbook.app import create_app
from sealbook.cases import conclusions
from sealbook.cases.service import ensure
from sealbook.ledger.contracts import Prop, StatementIn, Tier
from sealbook.ledger.models import Blob, Payload, Run, Statement, StatementTier
from sealbook.ledger.write import (
    append,
    principal_for_user,
    record_acquisition,
    verify_db,
)
from sealbook.monitor.seed import Seeder
from sealbook.packages import service as packages
from sealbook.packages.models import Brief, Sentence
from sealbook.people.data import erase
from sealbook.review import todo
from sealbook.runs.routes import RouteError
from sealbook.runs.worker import process
from sealbook.settings import Config
from tests.passkey import SoftPasskey

POSTGRES = make_url(Config.SQLALCHEMY_DATABASE_URI).get_backend_name() == "postgresql"
CASE = "case-conclusions"
TEXTS = {
    "vendors": "Ari Example born 1990, son of Bel.",
    "consultants": "A. Example born 1990, son of Bel.",
    "surveyors": "Ari Example born 1991, son of Cor.",
}


@unittest.skipUnless(
    POSTGRES, "conclusions need Postgres (set SQLALCHEMY_DATABASE_URI)"
)
class ConclusionTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(mock.patch.dict("stk.websocket._clients", {}, clear=True))
        self.enterContext(mock.patch.object(Config, "EMBEDDING_MODEL", None))
        self.enterContext(mock.patch.object(Config, "AGENT_ROUTE", "local"))
        self.enterContext(mock.patch.object(Config, "AGENT_MODEL", read.FIXED))
        url = self.enterContext(
            migrated_database_url("sealbook", Config.SQLALCHEMY_DATABASE_URI)
        )
        db_url = url

        class TestConfig(stk.TestingConfig, Config):
            SQLALCHEMY_DATABASE_URI = db_url
            STK_ENABLE_AGENT_LOGIN = True

        self.app = create_app(TestConfig)
        blob_dir = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(mock.patch.object(Config, "BLOB_DIR", blob_dir))

    async def asyncTearDown(self):
        await ext.engine.dispose()

    async def asyncSetUp(self):
        self.keys = {}
        async with ext.async_session_factory() as s:
            analyst = await s.scalar(select(Role).where(Role.name == "analyst"))
            self.users = {}
            for name in ("author", "peer", "other", "outsider"):
                user = User(
                    email=f"{name}@example.com",
                    name=name,
                    password=hash_password("TestPassword123!", app=self.app),
                    active=True,
                    confirmed_at=datetime.now(),
                )
                if name != "outsider":
                    user.roles.append(analyst)
                s.add(user)
                await s.flush()
                self.keys[name] = SoftPasskey()
                s.add(self.keys[name].register(user))
                self.users[name] = user.id
            me = await principal_for_user(s, self.users["author"], "author")
            self.author = me.id
            await ensure(s, CASE, me.id)
            seed = self.seed = Seeder(s)
            for key, body in TEXTS.items():
                blob = await blobs.put(s, body.encode(), "text/plain", Config.BLOB_DIR)
                await record_acquisition(
                    s,
                    blob_sha256=blob.sha256,
                    origin=f"channel:synthetic/{key}",
                    collector_id=me.id,
                    at=datetime.now(UTC),
                    context={"investigation": CASE, "title": key.title()},
                    sensitivity="ordinary",
                    doc_type="register",
                )
                seed.blobs[key], seed.texts[key] = blob.sha256, body
            extractor = await seed.principal("Synthetic extractor")
            linker = await seed.principal("Synthetic linker")
            self.human = await seed.analyst("clerk", CASE)
            self.person = {k: f"person:{uuid.uuid4()}" for k in TEXTS}
            self.claims = {}
            for doc, body in TEXTS.items():
                run = await seed.run(extractor, "extract", [doc])
                name, year = body.split(" born ")[0], body.split(" born ")[1][:4]
                for prop, value in ((Prop.NAME, name), (Prop.BIRTH_DATE, year)):
                    st = await seed.say(
                        run,
                        doc,
                        self.person[doc],
                        prop,
                        {"text": value, "lang": "en"},
                        value,
                    )
                    self.claims[(doc, prop)] = st
                await seed.done(run, 2)
            await seed.review(
                self.human, self.claims[("vendors", Prop.NAME)], "accept", "read it"
            )
            run = await seed.run(linker, "link", list(TEXTS))
            self.link = await seed.say(
                run,
                "consultants",
                self.person["vendors"],
                Prop.SAME_AS,
                {
                    "person": self.person["consultants"].removeprefix("person:"),
                    "why": "the names match",
                    "basis": [f"statement:{self.claims[('vendors', Prop.NAME)].id}"],
                },
            )
            self.open_link = await seed.say(
                run,
                "surveyors",
                self.person["consultants"],
                Prop.SAME_AS,
                {"person": self.person["surveyors"].removeprefix("person:")},
            )
            await seed.done(run, 2)
            self.link_review = await seed.review(self.human, self.link, "accept", "ok")
            await s.commit()

    # --- helpers ---------------------------------------------------------------

    async def client(self, who="author"):
        client = self.app.test_client()
        async with self.app.app_context():
            token = create_agent_login_token(f"{who}@example.com", "/desk")
        await client.get(f"/_test/login?token={token}")
        page = await (await client.get("/desk")).get_data(as_text=True)
        client.csrf = {
            "X-CSRFToken": re.search(r'name="csrf-token" content="([^"]+)"', page)[1]
        }
        client.who = who
        return client

    async def post(self, client, path, item):
        r = await client.post(path, json={"item": item}, headers=client.csrf)
        return r.status_code, await r.get_json()

    async def sign(self, client, path, item):
        status, body = await self.post(client, path, item)
        if status != 200:
            return status, body
        return await self.post(
            client,
            "/api/review/commit",
            {
                "hash": body["hash"],
                "credential": self.keys[client.who].assert_(body["hash"]),
            },
        )

    def form(self, **kw):
        return {
            "investigation": CASE,
            "text": "The vendor and the consultant are one man.",
            "standard": "reasonable_grounds",
            "rests_on": [str(self.link.id)],
            "alternatives": [
                {"text": "The surveyor is the same man", "why": "born a year later"}
            ],
            "not_established": ["Who approved the payments"],
        } | kw

    async def write(self, client=None, **kw):
        client = client or await self.client()
        status, out = await self.sign(
            client, "/api/review/conclusions/options", self.form(**kw)
        )
        self.assertEqual(status, 200, out)
        return out

    async def listing(self, client=None):
        client = client or await self.client()
        r = await client.get(f"/api/cases/conclusions?investigation={CASE}")
        self.assertEqual(r.status_code, 200)
        return await r.get_json()

    # --- write path --------------------------------------------------------------

    async def test_conclusion_and_status_signed_in_one_gesture(self):
        out = await self.write()
        props = {s["prop"] for s in out["statements"]}
        self.assertEqual(props, {Prop.CONCLUSION, Prop.CASE_STATUS})
        async with ext.async_session_factory() as s:
            rows = (
                await s.execute(
                    select(Statement, StatementTier.tier, Payload.value)
                    .join(StatementTier, StatementTier.statement_id == Statement.id)
                    .join(Payload, Payload.commitment == Statement.commitment)
                    .where(Statement.subject == f"case:{CASE}")
                    .where(Statement.prop != Prop.ACCESS)
                )
            ).all()
            self.assertEqual({t for _, t, _ in rows}, {Tier.ACCEPTED})
            self.assertTrue(all(st.sig["kind"] == "webauthn" for st, _, _ in rows))
            self.assertEqual(len({st.sig["challenge"] for st, _, _ in rows}), 1)
            [value] = [v for st, _, v in rows if st.prop == Prop.CONCLUSION]
            self.assertEqual(value["standard_label"], "Reasonable grounds to believe")
            self.assertEqual(value["rests_on"], [str(self.link.id)])
            self.assertEqual(
                set(value["people"]),
                {self.person["vendors"], self.person["consultants"]},
            )
            self.assertEqual(await verify_db(s), [])
        got = await self.listing()
        self.assertEqual(got["status"]["status"], "concluded")
        [c] = got["conclusions"]
        self.assertTrue(c["stands"])
        self.assertEqual(c["not_established"], ["Who approved the payments"])
        self.assertEqual(c["standard"]["label"], "Reasonable grounds to believe")
        self.assertTrue(c["standard"]["meaning"])
        self.assertEqual([x["key"] for x in got["scale"]][0], "reasonable_suspicion")
        # The read is on the custody record.
        async with ext.async_session_factory() as s:
            logged = await s.scalar(
                select(Payload.value)
                .join(Statement, Statement.commitment == Payload.commitment)
                .where(
                    Statement.subject == f"case:{CASE}", Statement.prop == Prop.ACCESS
                )
            )
        self.assertIn(c["id"], logged["statements"])

    async def test_refusals(self):
        client = await self.client()
        open_claim = str(self.claims[("surveyors", Prop.BIRTH_DATE)].id)
        for bad, words in (
            ({"rests_on": [open_claim]}, "not an accepted"),
            ({"rests_on": [str(self.open_link.id)]}, "not an accepted"),
            ({"standard": "beyond doubt"}, "confidence level"),
            ({"alternatives": []}, "alternative"),
            ({"text": "two\nsentences"}, "one sentence"),
        ):
            status, body = await self.post(
                client, "/api/review/conclusions/options", self.form(**bad)
            )
            self.assertEqual(status, 400, bad)
            self.assertIn(words, body["error"])
        status, _ = await self.post(
            client,
            "/api/review/conclusions/options",
            self.form(investigation="case-nobody"),
        )
        self.assertEqual(status, 404)

    async def test_accepted_claims_links_and_findings_are_citeable(self):
        client = await self.client()
        r = await client.get(f"/api/cases/conclusions/citeable?investigation={CASE}")
        got = await r.get_json()
        self.assertEqual(
            [c["id"] for c in got["claims"]],
            [str(self.claims[("vendors", Prop.NAME)].id)],
        )
        [link] = got["links"]
        self.assertEqual(link["id"], str(self.link.id))
        self.assertIn("Ari Example\u2069 (Vendors)", link["text"])
        self.assertTrue(link["text"].endswith("are the same person"))

    # --- status ------------------------------------------------------------------

    async def test_close_reopen_and_conclude_are_statements(self):
        client = await self.client()
        st, body = await self.post(
            client,
            "/api/review/conclusions/status/options",
            {"investigation": CASE, "status": "closed", "reason": ""},
        )
        self.assertEqual(st, 400, body)
        st, body = await self.post(
            client,
            "/api/review/conclusions/status/options",
            {"investigation": CASE, "status": "concluded", "reason": "x"},
        )
        self.assertEqual(st, 400)
        st, body = await self.post(
            client,
            "/api/review/conclusions/status/options",
            {"investigation": CASE, "status": "open", "reason": "x"},
        )
        self.assertIn("already open", body["error"])
        st, _ = await self.sign(
            client,
            "/api/review/conclusions/status/options",
            {"investigation": CASE, "status": "closed", "reason": "No lead left"},
        )
        self.assertEqual(st, 200)
        self.assertEqual((await self.listing())["status"]["reason"], "No lead left")
        # The case list says so too, from one query over every case.
        r = await client.get("/api/cases")
        cases = {c["slug"]: c["status"] for c in (await r.get_json())["items"]}
        self.assertEqual(cases[CASE], "closed")
        await self.sign(
            client,
            "/api/review/conclusions/status/options",
            {"investigation": CASE, "status": "open", "reason": "New file arrived"},
        )
        await self.write(client)
        got = await self.listing()
        self.assertEqual(
            [h["status"] for h in got["history"]], ["closed", "open", "concluded"]
        )
        # Reopening a concluded case keeps the conclusion on record.
        await self.sign(
            client,
            "/api/review/conclusions/status/options",
            {"investigation": CASE, "status": "open", "reason": "Second look"},
        )
        got = await self.listing()
        self.assertEqual(got["status"]["status"], "open")
        self.assertEqual(len(got["conclusions"]), 1)
        # A second conclusion on an open case concludes it again; a revision
        # replaces the first.
        first = got["conclusions"][0]["id"]
        await self.write(client, text="One man used both names.", revises=first)
        got = await self.listing()
        self.assertEqual(got["status"]["status"], "concluded")
        self.assertEqual(
            [c["text"] for c in got["conclusions"]], ["One man used both names."]
        )
        self.assertEqual(got["earlier"], 1)

    # --- stale citations ---------------------------------------------------------

    async def test_conclusion_no_longer_stands_when_its_link_is_undone(self):
        await self.write()
        async with ext.async_session_factory() as s:
            seed = Seeder(s)
            seed.passkey, seed.credential_id, seed.cose = (
                self.seed.passkey,
                self.seed.credential_id,
                self.seed.cose,
            )
            await seed.review(
                self.human, self.link_review, None, "undo", Prop.RETRACTION
            )
            await s.commit()
        [c] = (await self.listing())["conclusions"]
        self.assertFalse(c["stands"])
        self.assertEqual(c["broken"][0]["state"], "unconfirmed")
        self.assertEqual(c["broken"][0]["words"], "no longer accepted")

    async def test_cited_states(self):
        claim = self.claims[("vendors", Prop.NAME)]
        async with ext.async_session_factory() as s:
            seed = Seeder(s)
            seed.passkey, seed.credential_id, seed.cose = (
                self.seed.passkey,
                self.seed.credential_id,
                self.seed.cose,
            )
            ids = [str(claim.id), str(self.link.id), str(uuid.uuid4())]
            self.assertEqual(
                await conclusions.cited(s, ids),
                dict(zip(ids, ["stands", "stands", "missing"], strict=True)),
            )
            await seed.review(self.human, self.link, "reject", "two people")
            await seed.review(self.human, claim, None, "wrong", Prop.RETRACTION)
            await s.flush()
            got = await conclusions.cited(s, ids[:2])
            self.assertEqual(got, {ids[0]: "retracted", ids[1]: "rejected"})
            await s.execute(
                delete(Payload).where(Payload.commitment == claim.commitment)
            )
            self.assertEqual((await conclusions.cited(s, ids[:1]))[ids[0]], "erased")
            await s.rollback()

    async def test_erasing_a_person_erases_the_conclusion_about_them(self):
        await self.write()
        async with ext.async_session_factory() as s:
            await erase(s, self.person["vendors"], self.author, "subject asked")
            await s.commit()
        [c] = (await self.listing())["conclusions"]
        self.assertEqual(c["state"], "erased")
        self.assertNotIn("text", c)
        self.assertFalse(c["stands"])

    # --- permissions -------------------------------------------------------------

    async def test_peer_review_withdrawal_and_who_may_do_them(self):
        author = await self.client()
        await self.write(author)
        [c] = (await self.listing(author))["conclusions"]
        outsider = await self.client("outsider")
        r = await outsider.get(f"/api/cases/conclusions?investigation={CASE}")
        self.assertEqual(r.status_code, 403)
        st, _ = await self.post(
            outsider, "/api/review/conclusions/options", self.form()
        )
        self.assertEqual(st, 403)
        st, body = await self.post(
            author,
            "/api/collaboration/requests",
            {"statement": c["id"], "reviewer": self.users["peer"], "reason": "Check"},
        )
        self.assertEqual(st, 201, body)
        st, body = await self.post(
            author, "/api/review/conclusions/peer/options", {"conclusion": c["id"]}
        )
        self.assertEqual(st, 403, body)
        other = await self.client("other")
        st, _ = await self.post(
            other, "/api/review/conclusions/peer/options", {"conclusion": c["id"]}
        )
        self.assertEqual(st, 403)
        peer = await self.client("peer")
        todo = await (await peer.get("/api/todo")).get_json()
        self.assertEqual([a["conclusion"] for a in todo["asked"]], [c["id"]])
        # Asked of them in this case, and in no other.
        for case, want in ((CASE, [c["id"]]), ("case-nobody", [])):
            todo = await (await peer.get(f"/api/todo?investigation={case}")).get_json()
            self.assertEqual([a["conclusion"] for a in todo["asked"]], want, case)
        st, _ = await self.sign(
            peer,
            "/api/review/conclusions/peer/options",
            {"conclusion": c["id"], "note": "Agree, the birth dates match"},
        )
        self.assertEqual(st, 200)
        [c] = (await self.listing(author))["conclusions"]
        self.assertEqual(c["peer"]["state"], "agreed")
        self.assertEqual(c["peer"]["by"], "peer")
        st, body = await self.post(
            other,
            "/api/review/conclusions/withdraw/options",
            {"conclusion": c["id"], "reason": "x"},
        )
        self.assertEqual(st, 403, body)
        st, _ = await self.sign(
            author,
            "/api/review/conclusions/withdraw/options",
            {"conclusion": c["id"], "reason": "The link was wrong"},
        )
        self.assertEqual(st, 200)
        got = await self.listing(author)
        self.assertEqual(got["conclusions"], [])
        self.assertEqual(got["status"]["status"], "open")
        self.assertIn("The link was wrong", got["status"]["reason"])
        r = await author.get(f"/api/cases/conclusions/{c['id']}")
        detail = await r.get_json()
        self.assertEqual(detail["conclusion"]["state"], "withdrawn")

    async def test_sensitive_files_stay_hidden_but_the_words_show(self):
        async with ext.async_session_factory() as s:
            # A second acquisition marks a file sensitive; any one that says so does.
            for key in ("vendors", "consultants"):
                await record_acquisition(
                    s,
                    blob_sha256=self.seed.blobs[key],
                    origin=f"channel:synthetic/{key}-again",
                    collector_id=self.author,
                    at=datetime.now(UTC),
                    context={"investigation": CASE, "title": key.title()},
                    sensitivity="sensitive",
                    doc_type="register",
                )
            await s.commit()
        cited = [str(self.claims[("vendors", Prop.NAME)].id)]
        await self.write(rests_on=cited)
        [c] = (await self.listing())["conclusions"]
        self.assertEqual(c["text"], "The vendor and the consultant are one man.")
        self.assertNotIn("locked", c)
        self.assertEqual([x["title"] for x in c["withheld"]], ["Vendors"])
        # Only the sensitive files give 1990: words quoting it wait for the reveal.
        await self.write(
            text="The vendor was born in 1990.", rests_on=cited, revises=c["id"]
        )
        [c] = (await self.listing())["conclusions"]
        self.assertIsNone(c["text"])
        self.assertEqual([x["title"] for x in c["locked"]], ["Vendors"])

    async def test_detail_names_what_it_rests_on(self):
        await self.write()
        [c] = (await self.listing())["conclusions"]
        client = await self.client()
        detail = await (
            await client.get(f"/api/cases/conclusions/{c['id']}")
        ).get_json()
        [item] = detail["items"]
        self.assertEqual((item["kind"], item["state"]), ("link", "stands"))
        self.assertEqual([v["id"] for v in detail["versions"]], [c["id"]])
        # A second reader sees why the link was made, the person who accepted
        # the linker's proposal, and the claim under it with its source.
        self.assertEqual(item["why"], "the names match")
        self.assertNotIn(item["by"], (None, "Synthetic linker"))
        [basis] = item["basis"]
        self.assertEqual(basis["id"], str(self.claims[("vendors", Prop.NAME)].id))
        self.assertTrue(basis["href"].startswith("/evidence/"))
        async with ext.async_session_factory() as s:
            logged = await s.scalar(
                select(Payload.value)
                .join(Statement, Statement.commitment == Payload.commitment)
                .where(
                    Statement.prop == Prop.ACCESS, Statement.subject == f"case:{CASE}"
                )
                .order_by(Statement.recorded_at.desc())
                .limit(1)
            )
        self.assertIn(basis["id"], logged["statements"])
        # The reason may quote the claim under it: once that claim's file is
        # sensitive, the reason waits for the reveal with the claim's value.
        async with ext.async_session_factory() as s:
            await record_acquisition(
                s,
                blob_sha256=self.seed.blobs["vendors"],
                origin="channel:synthetic/vendors-again",
                collector_id=self.author,
                at=datetime.now(UTC),
                context={"investigation": CASE, "title": "Vendors"},
                sensitivity="sensitive",
                doc_type="register",
            )
            await s.commit()
        detail = await (
            await client.get(f"/api/cases/conclusions/{c['id']}")
        ).get_json()
        [item] = detail["items"]
        self.assertTrue(item["basis"][0]["masked"])
        self.assertIsNone(item["why"])

    async def test_todo_puts_open_first_passes_under_the_conclusion_first(self):
        async with ext.async_session_factory() as s:
            seed = Seeder(s)
            seed.blobs, seed.texts = self.seed.blobs, self.seed.texts
            run = await seed.run(
                await seed.principal("Synthetic assessor"), "assess", list(TEXTS)
            )
            for doc, content in (("surveyors", "incident"), ("vendors", "document")):
                value = {"content": content, "reliability": "strong_evidence"}
                await seed.say(
                    run,
                    doc,
                    f"blob:{self.seed.blobs[doc]}",
                    Prop.TRIAGE,
                    value | {"why": "", "text": "born", "lang": "en"},
                    "born",
                )
            await seed.done(run, 2)
            await s.commit()
        await self.write(rests_on=[str(self.claims[("vendors", Prop.NAME)].id)])
        async with self.app.test_request_context("/"):
            async with ext.async_session_factory() as s:
                rows = await todo.triage(s, CASE)
        self.assertEqual(
            [(r["sha"], r["under"], r["priority"]) for r in rows],
            [
                (self.seed.blobs["vendors"], True, "low"),
                (self.seed.blobs["surveyors"], False, "high"),
            ],
        )

    # --- the drafter -------------------------------------------------------------

    async def test_fixed_draft_proposes_and_argues_against_without_writing(self):
        async with ext.async_session_factory() as s:
            run = await conclude.queue(s, CASE, self.users["author"], read.FIXED)
            rid = run.id
            await s.commit()
        await process(ext.async_session_factory, rid)
        async with ext.async_session_factory() as s:
            run = await s.get(Run, rid)
            self.assertEqual(run.status, "done", run.error)
            out = read.read_output(await s.get(Blob, run.output_hash))
            written = list(
                await s.scalars(select(Statement.prop).where(Statement.run_id == rid))
            )
        self.assertEqual(written, [Prop.ACCESS])
        self.assertEqual(run.model_served, read.FIXED)
        self.assertIn("demo", run.inputs)
        [item] = out["items"]
        self.assertEqual(item["kind"], "one person")
        self.assertEqual(item["basis"], [str(self.link.id)])
        self.assertIn("Ari Example", item["conclusion"])
        # The open proposal's record gives another birth year: it does not fit.
        [against] = item["against"]
        self.assertIn(
            str(self.claims[("surveyors", Prop.BIRTH_DATE)].id), against["claims"]
        )
        client = await self.client()
        shown = await (
            await client.get(f"/api/agents/conclusions?investigation={CASE}")
        ).get_json()
        [draft] = shown["items"]
        self.assertTrue(shown["model"]["demo"])
        self.assertEqual(draft["against"][0]["claims"][0]["field"], "Birth date")
        # Nothing was concluded on the drafter's word.
        self.assertEqual((await self.listing())["conclusions"], [])

    def test_validate_drops_uncited_handles_and_foreign_citations(self):
        h = read.Handles()
        basis = {"id": "L1", "text": "x", "same": True}
        cands = [
            {
                "key": "k1",
                "kind": "one person",
                "basis": [basis],
                "claims": [],
                "against": [],
            }
        ]
        h("c", "L1")
        h("c", "other")
        good = {
            "candidate": "k1",
            "basis": ["c1"],
            "conclusion": "One man.",
            "against": [],
        }
        items, dropped = conclude.validate(
            {
                "items": [
                    good,
                    good | {"candidate": "k9"},
                    good | {"basis": ["c2"]},
                    good | {"basis": []},
                    good | {"conclusion": "See c1."},
                ]
            },
            cands,
            h,
            [],
        )
        self.assertEqual([i["basis"] for i in items], [["L1"]])
        self.assertEqual((dropped["unknown"], dropped["handle"]), (3, 1))

    # --- asking the case now --------------------------------------------------------

    async def test_asking_the_case_answers_with_citations_and_writes_nothing(self):
        self.enterContext(
            mock.patch.dict("os.environ", {"ROUTE_LOCAL_BASE_URL": "http://local"})
        )
        client = await self.client()
        ask_ = {"investigation": CASE, "question": "?"}
        code, _ = await self.post(client, "/api/agents/ask", ask_)
        self.assertEqual(code, 400)
        # The clerk decides the surveyor is someone else; the answer must keep them apart.
        async with ext.async_session_factory() as s:
            seed = Seeder(s)
            seed.blobs, seed.texts = self.seed.blobs, self.seed.texts
            seed.passkey, seed.credential_id, seed.cose = (
                self.seed.passkey,
                self.seed.credential_id,
                self.seed.cose,
            )
            run = await seed.run(
                await seed.principal("Synthetic linker"), "link", list(TEXTS)
            )
            apart = await seed.say(
                run,
                "surveyors",
                self.person["vendors"],
                Prop.NOT_SAME,
                {"person": self.person["surveyors"].removeprefix("person:")},
            )
            await seed.done(run, 1)
            await seed.review(self.human, apart, "accept", "born a year later")
            await s.commit()
        ask_["question"] = "Who is Ari Example?"
        code, got = await self.post(client, "/api/agents/ask", ask_)
        self.assertEqual(code, 202)
        rid = uuid.UUID(got["run"])
        code, got = await self.post(
            client, "/api/agents/ask", ask_ | {"question": "And Bel?"}
        )
        self.assertEqual((code, got["reason"]), (409, "busy"))
        sent = []
        real = read.ask

        async def spy(c, name, system, payload, *rest):
            sent.append((name, payload))
            if name == "ask_settle":
                # The checks call fails after a good answer: the answer stays.
                raise RouteError("cloud-zdr unreachable")
            return await real(c, name, system, payload, *rest)

        with mock.patch.object(read, "ask", spy):
            await process(ext.async_session_factory, rid)
        # The answer is told whom a reviewer joined across spellings; the open
        # surveyor link joins no one yet, so that person is not listed.
        [people] = [p["people"] for n, p in sent if n == "ask_answer"]
        self.assertEqual(
            [sorted(p["records_name_them"]) for p in people],
            [["A. Example", "Ari Example"]],
        )
        [apart] = [p["apart"] for n, p in sent if n == "ask_answer"]
        self.assertEqual(
            [sorted(pair) for pair in apart], [["Ari Example", "Ari Example (2)"]]
        )
        async with ext.async_session_factory() as s:
            run = await s.get(Run, rid)
            self.assertEqual(run.status, "done", run.error)
            written = list(
                await s.scalars(select(Statement.prop).where(Statement.run_id == rid))
            )
        self.assertEqual(written, [Prop.ACCESS])
        shown = await (
            await client.get(f"/api/agents/ask?investigation={CASE}")
        ).get_json()
        [item] = shown["items"]
        self.assertEqual(item["question"], "Who is Ari Example?")
        self.assertTrue(item["demo"])
        self.assertTrue(item["sentences"])
        for s in item["sentences"]:
            self.assertTrue(s["claims"])
            self.assertIn("Example", " ".join(c["value"] for c in s["claims"]))
            # No name is sent beside a claim: it could come from an unrevealed file.
            self.assertTrue(all("name" not in c for c in s["claims"]))
        self.assertEqual(item["settle"], [])

    def test_ask_validate_drops_uncited_foreign_and_handle_sentences(self):
        h = read.Handles()
        mine = read.Claim(
            id=uuid.uuid4(),
            subject="person:x",
            person=None,
            prop=Prop.NAME,
            text="Ari",
            lo=None,
            hi=None,
            source="s",
            span_blob=None,
            span=None,
            tier=Tier.UNCONFIRMED,
            sensitive=False,
        )
        h("c", mine.id)
        h("c", uuid.uuid4())
        out, dropped = ask.validate(
            {
                "sentences": [
                    {"text": "One source names Ari.", "claims": ["c1"]},
                    {"text": "Uncited.", "claims": []},
                    {"text": "Foreign.", "claims": ["c2"]},
                    {"text": "See c1.", "claims": ["c1"]},
                    {"text": "Ari said \u2014 he left.", "claims": ["c1"]},
                    {"text": "Ari was born in 1990 (c1).", "claims": ["c1"]},
                ]
            },
            [mine],
            h,
            [mine],
        )
        self.assertEqual(
            [s["text"] for s in out],
            ["One source names Ari.", "Ari said, he left.", "Ari was born in 1990."],
        )
        self.assertEqual(
            (dropped["uncited"], dropped["unknown"], dropped["text"]), (1, 1, 1)
        )
        # A check that would settle it obeys the same rules, three at most.
        settle, _ = ask.validate(
            {
                "settle": [
                    {"text": "Ask for the gate log.", "claims": []},
                    {"text": "Check where Ari was at ten.", "claims": ["c1"]},
                ]
                + [{"text": "More.", "claims": ["c1"]}] * 3
            },
            [mine],
            h,
            [mine],
            "settle",
            ask.SETTLE,
        )
        self.assertEqual(
            [x["text"] for x in settle], ["Check where Ari was at ten.", "More."]
        )
        # Text that reached the schema's cap was cut off mid-word and is dropped.
        cut, why = ask.validate(
            {"settle": [{"text": "x" * ask.SETTLE_CAP, "claims": ["c1"]}]},
            [mine],
            h,
            [mine],
            "settle",
        )
        self.assertEqual((cut, why["cut"]), ([], 1))

    # --- a claim read by hand -------------------------------------------------------

    async def test_a_person_signs_a_claim_on_the_words_they_selected(self):
        client = await self.client()
        sha, body = self.seed.blobs["vendors"], TEXTS["vendors"]
        start = body.index("Bel")
        item = {
            "sha": sha,
            "blob": sha,
            "start": start,
            "end": start + 3,
            "quote": "Bel",
            "prop": "father_name",
            "person": self.person["vendors"],
            "valid": None,
        }
        # The words must be the stored text at those offsets.
        code, _ = await self.post(
            client, "/api/review/handclaim/options", item | {"quote": "Cor"}
        )
        self.assertEqual(code, 400)
        # A person this source does not name is refused.
        code, _ = await self.post(
            client,
            "/api/review/handclaim/options",
            item | {"person": self.person["surveyors"]},
        )
        self.assertEqual(code, 400)
        code, out = await self.sign(client, "/api/review/handclaim/options", item)
        self.assertEqual(code, 200, out)
        async with ext.async_session_factory() as s:
            [made] = out["statements"]
            st = await s.get(Statement, uuid.UUID(made["id"]))
            tier = await s.scalar(
                select(StatementTier.tier).where(StatementTier.statement_id == st.id)
            )
            value = await s.scalar(
                select(Payload.value).where(Payload.commitment == st.commitment)
            )
        self.assertEqual((st.subject, st.prop), (self.person["vendors"], "father_name"))
        self.assertEqual(
            (st.span_blob, st.span), (sha, {"start": start, "end": start + 3})
        )
        self.assertEqual(value, {"text": "Bel", "lang": "und"})
        self.assertEqual(tier, Tier.ACCEPTED)
        self.assertIsNone(st.run_id)

    # --- chronology ------------------------------------------------------------------

    async def test_chronology_lists_standing_claims_with_links_and_logs_it(self):
        import io

        from openpyxl import load_workbook

        client = await self.client()
        r = await client.get(f"/api/cases/chronology.xlsx?investigation={CASE}")
        self.assertEqual(r.status_code, 200)
        book = load_workbook(io.BytesIO(await r.get_data()))
        rows = [
            [c.value for c in row]
            for sheet in book.worksheets
            for row in sheet.iter_rows(min_row=2)
        ]
        # The accepted name is listed; claims nobody decided are not.
        values = [row[4] for row in rows]
        self.assertIn("Ari Example", values)
        self.assertNotIn("A. Example", values)
        cell = book["Undated"]["G2"]
        self.assertTrue(cell.hyperlink.target.endswith(self.seed.blobs["vendors"]))
        async with ext.async_session_factory() as s:
            logged = await s.scalar(
                select(Statement.id).where(
                    Statement.subject == f"chronology:{CASE}",
                    Statement.prop == Prop.ACCESS,
                )
            )
        self.assertIsNotNone(logged)

    # --- packages ----------------------------------------------------------------

    async def test_package_opens_with_the_case_conclusion(self):
        await self.write()
        async with ext.async_session_factory() as s:
            brief = Brief(
                title="Brief", audience="court", author_id=self.users["author"]
            )
            s.add(brief)
            await s.flush()
            s.add(
                Sentence(
                    brief_id=brief.id,
                    ord=1,
                    text="The vendor is named Ari Example.",
                    statement_ids=[self.claims[("vendors", Prop.NAME)].id],
                )
            )
            await s.commit()
        async with ext.async_session_factory() as s:
            brief = await s.get(Brief, brief.id)
            opening = await packages.case_conclusions(s, brief)
            [case] = opening
            self.assertEqual(case["status"]["status"], "concluded")
            rows = await packages.collect(s, brief, opening)
            props = {st.prop for st in rows["statements"]}
            self.assertTrue({Prop.CONCLUSION, Prop.CASE_STATUS, Prop.SAME_AS} <= props)
            seed = Seeder(s)
            seed.passkey, seed.credential_id, seed.cose = (
                self.seed.passkey,
                self.seed.credential_id,
                self.seed.cose,
            )
            # A review undone on a cited claim ships with its undo.
            claim = self.claims[("vendors", Prop.NAME)]
            rejected = await seed.review(self.human, claim, "reject", "misread")
            undone = await seed.review(
                self.human, rejected, None, "undo", prop=Prop.RETRACTION
            )
            await s.flush()
            rows = await packages.collect(s, brief, opening)
            ids = {st.id for st in rows["statements"]}
            self.assertTrue({rejected.id, undone.id} <= ids)
            await seed.review(self.human, self.link, "reject", "two people")
            await s.flush()
            opening = await packages.case_conclusions(s, brief)
            with self.assertRaisesRegex(Exception, "no longer stands"):
                await packages.collect(s, brief, opening)
            await s.rollback()

    async def test_package_carries_accepted_claims_under_a_link(self):
        """A court reader gets the accepted claim the link rested on; a family
        reader, kept from the link's value, does not; a claim nobody accepted or
        one since rejected stays out."""
        name = self.claims[("vendors", Prop.NAME)]
        async with ext.async_session_factory() as s:

            async def under(audience):
                brief = Brief(title="B", audience=audience, author_id=0)
                return await packages._under_links(s, brief, [self.link.id])

            self.assertEqual(await under("court"), [name.id])
            self.assertEqual(await under("family"), [])
            self.assertEqual(
                await packages._under_links(
                    s, Brief(title="B", audience="court"), [self.open_link.id]
                ),
                [],
            )
            seed = Seeder(s)
            seed.passkey, seed.credential_id, seed.cose = (
                self.seed.passkey,
                self.seed.credential_id,
                self.seed.cose,
            )
            await seed.review(self.human, name, "reject", "misread")
            await s.flush()
            self.assertEqual(await under("court"), [])
            await s.rollback()
            # Another row of the same register is erased: the register, and the
            # claim that would ship it, stay out.
            self.assertEqual(await under("court"), [name.id])
            other = await s.scalar(
                select(Statement.commitment).where(
                    Statement.span_blob == name.span_blob, Statement.id != name.id
                )
            )
            await s.execute(delete(Payload).where(Payload.commitment == other))
            self.assertEqual(await under("court"), [])
            await s.rollback()

    # --- the account a conclusion contradicts --------------------------------------

    async def test_a_conclusion_names_the_account_it_contradicts(self):
        """A contradicted claim is cited as what was said: it need not be accepted,
        never counts toward what the conclusion rests on, and falls like any
        citation when it is rejected."""
        said = self.claims[("surveyors", Prop.BIRTH_DATE)]  # unconfirmed
        client = await self.client()
        got = await (
            await client.get(f"/api/cases/conclusions/citeable?investigation={CASE}")
        ).get_json()
        self.assertIn(str(said.id), [i["id"] for i in got["said"]])
        self.assertNotIn(str(said.id), [i["id"] for i in got["claims"]])
        for wrong in ([str(self.link.id)], [str(uuid.uuid4())]):
            status, body = await self.post(
                client,
                "/api/review/conclusions/options",
                self.form(contradicts=wrong),
            )
            self.assertEqual(status, 400, body)

        out = await self.write(client, contradicts=[str(said.id)])
        self.assertEqual(len(out["statements"]), 2)
        [c] = (await self.listing(client))["conclusions"]
        self.assertEqual(c["rests_on"], [str(self.link.id)])
        self.assertEqual(c["contradicts"], [str(said.id)])
        self.assertTrue(c["stands"], c["broken"])
        [against] = c["against"]
        self.assertEqual(against["id"], str(said.id))
        self.assertIn("1991", against["text"])
        detail = await (
            await client.get(f"/api/cases/conclusions/{c['id']}")
        ).get_json()
        self.assertEqual([i["kind"] for i in detail["items"]], ["link"])
        [shown] = detail["against"]
        self.assertEqual((shown["id"], shown["state"]), (str(said.id), "stands"))
        self.assertEqual(shown["source"], "Surveyors")

        # The package carries the contradicted claim beside what it rests on.
        async with ext.async_session_factory() as s:
            brief = Brief(
                title="Brief", audience="court", author_id=self.users["author"]
            )
            s.add(brief)
            await s.flush()
            bid = brief.id
            s.add(
                Sentence(
                    brief_id=bid,
                    ord=1,
                    text="The vendor is named Ari Example.",
                    statement_ids=[self.claims[("vendors", Prop.NAME)].id],
                )
            )
            await s.commit()
        async with ext.async_session_factory() as s:
            brief = await s.get(Brief, bid)
            opening = await packages.case_conclusions(s, brief)
            self.assertEqual(
                opening[0]["conclusions"][0]["contradicts"], [str(said.id)]
            )
            rows = await packages.collect(s, brief, opening)
            self.assertIn(said.id, rows["cited"])

        # Rejected in review, it no longer stands and the package refuses it.
        async with ext.async_session_factory() as s:
            seed = Seeder(s)
            seed.passkey, seed.credential_id, seed.cose = (
                self.seed.passkey,
                self.seed.credential_id,
                self.seed.cose,
            )
            await seed.review(self.human, said, "reject", "misread")
            await s.commit()
            brief = await s.get(Brief, bid)
            with self.assertRaisesRegex(Exception, "no longer stands"):
                await packages.collect(
                    s, brief, await packages.case_conclusions(s, brief)
                )
        [c] = (await self.listing(client))["conclusions"]
        self.assertFalse(c["stands"])
        self.assertEqual(
            [(b["id"], b["state"]) for b in c["broken"]], [(str(said.id), "rejected")]
        )

    async def test_erasing_the_contradicted_person_erases_the_conclusion(self):
        said = self.claims[("surveyors", Prop.BIRTH_DATE)]
        await self.write(contradicts=[str(said.id)])
        async with ext.async_session_factory() as s:
            await erase(s, self.person["surveyors"], self.author, "subject asked")
            await s.commit()
        [c] = (await self.listing())["conclusions"]
        self.assertEqual(c["state"], "erased")

    # --- a match between two files ------------------------------------------------

    async def matched(self, verdict="accept"):
        """Two clips of the case and the fingerprinter's same-recording proposal
        between them, decided by the case's clerk."""
        async with ext.async_session_factory() as s:
            seed = Seeder(s)
            seed.passkey, seed.credential_id, seed.cose = (
                self.seed.passkey,
                self.seed.credential_id,
                self.seed.cose,
            )
            me = await principal_for_user(s, self.users["author"], "author")
            for key, title in (("viral", "Viral clip"), ("original", "Weather video")):
                blob = await blobs.put(
                    s, f"clip {key}".encode(), "video/mp4", Config.BLOB_DIR
                )
                await record_acquisition(
                    s,
                    blob_sha256=blob.sha256,
                    origin=f"channel:synthetic/{key}",
                    collector_id=me.id,
                    at=datetime.now(UTC),
                    context={"investigation": CASE, "title": title},
                    sensitivity="ordinary",
                    doc_type="video",
                )
                seed.blobs[key] = blob.sha256
            run = await seed.run(
                await seed.principal("Synthetic fingerprinter"), "match", ["viral"]
            )
            match = await seed.say(
                run,
                "viral",
                f"blob:{seed.blobs['viral']}",
                Prop.MEDIA_MATCH,
                {
                    "blob": seed.blobs["original"],
                    "kind": "media_similarity",
                    "picture": None,
                    "sound": {"aligned_landmarks": 41, "shared_landmarks": 52},
                    "fingerprint": "ab" * 32,
                },
            )
            await seed.done(run, 1)
            # Accepting a match names how the files relate, as Review requires.
            await append(
                s,
                StatementIn(
                    subject=f"statement:{match.id}",
                    prop=Prop.REVIEW,
                    value={"verdict": verdict, "reason": "the sound lines up"}
                    | (
                        {"relationship": "same_recording"}
                        if verdict == "accept"
                        else {}
                    ),
                    author_id=self.human.id,
                ),
                sign=seed.assertion,
            )
            await s.commit()
            self.clips = dict(seed.blobs)
            return match

    async def test_an_accepted_match_is_citeable_and_falls_like_any_item(self):
        match = await self.matched()
        client = await self.client()
        got = await (
            await client.get(f"/api/cases/conclusions/citeable?investigation={CASE}")
        ).get_json()
        [item] = got["matches"]
        self.assertEqual((item["id"], item["kind"]), (str(match.id), "match"))
        for words in ("Viral clip", "Weather video", "Same recording", "strong"):
            self.assertIn(words, item["text"])
        self.assertIn("41 of 52", item["why"])
        self.assertEqual(item["accepted_by"], "clerk")
        # Ask reads the match as a claim it can cite, with the other file by title.
        async with ext.async_session_factory() as s:
            case = await ask._case(s, CASE)
            [copy] = [c for c in case.claims if c.id == match.id]
        self.assertEqual(copy.prop, "same_media_as")
        # Accepted copies are one origin: Ask counts them as one source.
        self.assertEqual(
            case.origin(self.clips["viral"]), case.origin(self.clips["original"])
        )
        self.assertIn("Weather video", copy.text)

        await self.write(
            client,
            text="The viral clip is a copy of the weather video.",
            rests_on=[str(match.id)],
        )
        [c] = (await self.listing(client))["conclusions"]
        self.assertTrue(c["stands"], c["broken"])
        detail = await (
            await client.get(f"/api/cases/conclusions/{c['id']}")
        ).get_json()
        [shown] = detail["items"]
        self.assertEqual((shown["kind"], shown["state"]), ("match", "stands"))
        self.assertIn("Weather video", shown["text"])

        # A package carries the match and both files it joins.
        async with ext.async_session_factory() as s:
            brief = Brief(
                title="Brief", audience="court", author_id=self.users["author"]
            )
            s.add(brief)
            await s.flush()
            bid = brief.id
            s.add(
                Sentence(
                    brief_id=bid,
                    ord=1,
                    text="The vendor is named Ari Example.",
                    statement_ids=[self.claims[("vendors", Prop.NAME)].id],
                )
            )
            await s.commit()
        async with ext.async_session_factory() as s:
            brief = await s.get(Brief, bid)
            rows = await packages.collect(
                s, brief, await packages.case_conclusions(s, brief)
            )
            self.assertIn(match.id, rows["cited"])
            shipped = {a.blob_sha256 for a in rows["acquisitions"]}
            self.assertLessEqual(set(self.clips.values()), shipped)

        # Rejected later, the conclusion no longer stands and cannot be sealed.
        async with ext.async_session_factory() as s:
            seed = Seeder(s)
            seed.passkey, seed.credential_id, seed.cose = (
                self.seed.passkey,
                self.seed.credential_id,
                self.seed.cose,
            )
            review = await s.scalar(
                select(Statement).where(
                    Statement.subject == f"statement:{match.id}",
                    Statement.prop == Prop.REVIEW,
                )
            )
            await seed.review(self.human, review, None, "undo", Prop.RETRACTION)
            await seed.review(self.human, match, "reject", "two recordings")
            await s.commit()
            brief = await s.get(Brief, bid)
            with self.assertRaisesRegex(Exception, "no longer stands"):
                await packages.collect(
                    s, brief, await packages.case_conclusions(s, brief)
                )
        [c] = (await self.listing(client))["conclusions"]
        self.assertFalse(c["stands"])
        self.assertEqual(c["broken"][0]["state"], "rejected")

    async def test_an_open_match_is_not_citeable(self):
        match = await self.matched(verdict=None)
        async with ext.async_session_factory() as s:
            self.assertEqual((await conclusions.citeable(s, CASE))["matches"], [])
            case = await ask._case(s, CASE)
        # Until a reviewer accepts it, a match joins no origins.
        self.assertNotEqual(
            case.origin(self.clips["viral"]), case.origin(self.clips["original"])
        )
        status, body = await self.post(
            await self.client(),
            "/api/review/conclusions/options",
            self.form(rests_on=[str(match.id)]),
        )
        self.assertEqual(status, 400, body)

    async def test_the_seeder_cites_the_planted_copies(self):
        """A case's `rests_on: ["copies:<source>"]` accepts the strong planted
        matches joining that source to another file and cites them, so the
        conclusion rests on the match, not only on captions."""
        from types import SimpleNamespace

        from sealbook.monitor.study import conclusion as step

        match = await self.matched(verdict=None)
        async with ext.async_session_factory() as s:
            seed = Seeder(s)
            seed.blobs = dict(self.clips)
            human = await seed.analyst("Ines", CASE)
            st = SimpleNamespace(
                session=s,
                s=seed,
                inv=CASE,
                analyst=human,
                written={"vendors.name": self.claims[("vendors", Prop.NAME)]},
                accepted=[self.claims[("vendors", Prop.NAME)]],
                others={},
                out={},
                spec={
                    "conclusion": {
                        "text": "The viral clip is a copy of the weather video.",
                        "standard": "clear_and_convincing",
                        "rests_on": ["copies:viral,original", "vendors.name"],
                        "alternatives": [{"text": "Two recordings", "why": "sound"}],
                        "not_established": [],
                    }
                },
            )
            loaded = await s.get(Statement, match.id)
            with mock.patch.object(
                step, "copies", mock.AsyncMock(return_value=[loaded])
            ):
                await step.conclusion(st, {}, {})
            got = await conclusions.listing(s, CASE)
        [c] = got["conclusions"]
        self.assertEqual(
            sorted(c["rests_on"]),
            sorted([str(match.id), str(self.claims[("vendors", Prop.NAME)].id)]),
        )
        self.assertTrue(c["stands"], c["broken"])

    async def test_seed_plants_a_signed_conclusion(self):
        async with ext.async_session_factory() as s:
            seed = Seeder(s)
            human = await seed.analyst("seeded", CASE)
            rows = await conclusions.seed(
                s,
                CASE,
                {
                    "text": "One man.",
                    "standard": "balance_of_probabilities",
                    "rests_on": ["links"],
                    "alternatives": [{"text": "Two men", "why": "same birth date"}],
                    "not_established": [],
                },
                human.id,
                seed.assertion,
            )
            await s.commit()
            self.assertEqual(
                [r.prop for r in rows], [Prop.CONCLUSION, Prop.CASE_STATUS]
            )
            got = await conclusions.listing(s, CASE)
        self.assertTrue(got["conclusions"][0]["stands"])
        self.assertEqual(got["conclusions"][0]["rests_on"], [str(self.link.id)])
