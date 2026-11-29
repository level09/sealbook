"""Ask a case a question now. The answer is a few sentences, each citing the claims
it rests on: something to read and check, never a fact. Nothing is written to the
ledger but the reading.

Two passes, as standing questions: a screen over every claim in the case keeps what
might help, then one call answers from what was kept. The model sees handles, never
ids, and a sentence that cites nothing, cites a claim it was not given, names a
handle or shows a sensitive value it does not cite is dropped."""

from __future__ import annotations

import re
import time
import uuid

from sqlalchemy import select

from sealbook.agents import brief, read, standing, tasks
from sealbook.discovery.evidence import copy_reason, granted
from sealbook.discovery.models import SearchChunk
from sealbook.discovery.service import available
from sealbook.ledger import origins, write
from sealbook.ledger.contracts import Prop, Tier
from sealbook.ledger.models import Blob, Payload, Run, Statement, StatementTier
from sealbook.monitor import data as mdata
from sealbook.monitor import filter as mfilter
from sealbook.people import data as people
from sealbook.settings import Config

TOOL = "ask"
AGENT = "Case questions"
VERSION = "ask-11"
# The answer call reads at most this many screened claims, about 16k tokens; the rest
# are counted. The screen keeps about two in three (254 to 166 on a local case,
# 2026-11-25), so a cap of 40 cut the claims that answered.
ANSWER_CAP = 200
# The sources' own words the answer reads beside the claims, about 10k tokens. Every
# blind trial fits whole (9k to 12k characters); a larger case reads the passages
# around the claims the screen kept first. ponytail: rank the rest by meaning when
# cases outgrow it.
PASSAGE_CHARS = 40_000
# The notice Sealbook prints on its own fictional case-study files, so they never
# pass as real. It is about the file, not evidence in it: read as a passage, it
# made Ask doubt the date the old-footage case turns on (2026-11-29).
# Only the exact sentences Sealbook prints: a looser pattern would strip a real
# source's own words ("Fictional: the account given by ...").
FICTION = re.compile(
    r"Fictional: the account, the caption and the date are invented\."
    r"|Fictional\. Every name, business and place in this case is invented\."
    r'|Fictional document for the Sealbook case study "[^"\n]{1,80}"\.?'
)
PASSAGE_ID = uuid.UUID("6f1d3c2a-4b5e-4c7d-9e8f-0a1b2c3d4e5f")
SENTENCES = 6
# The answer call thinks a little: with no reasoning the default fast model returned
# no sentences in 3 of 4 tries on a question its claims answered, with "low" in
# none of 4 (local synthetic case, 2026-11-25).
ANSWER_REASONING = "low"
KEEP = 5
# Standing questions' screen keeps nearly everything (223 of 254 claims on a local
# case, 2026-11-25), and a fast model handed that much answered nothing.
SCREEN = (
    "Screen these claims for a question an analyst asked about the case. Put in "
    "answers the handles of claims an answer would cite: they state something the "
    "question asks about. Put in context the handles of claims about the same "
    "people, places, dates or events that could help weigh those. Leave out "
    "claims that bear on nothing in the question. Use only the supplied "
    "handles. " + read.DATA_ONLY
)
# Two lists, so the answer call reads every claim that answers before context:
# with one list the screen kept 403 of 428 claims and the cap cut at random.
SCREEN_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["answers", "context"],
    "properties": {
        "answers": {"type": "array", "items": {"type": "string"}},
        "context": {"type": "array", "items": {"type": "string"}},
    },
}
ANSWER = (
    "Answer the analyst's question from these claims only. Each claim names whom "
    "it is about. Claims with the same about are one person: a reviewer accepted "
    "the records that name them differently, listed in people, as one person, so "
    "say so when the question turns on it. A question may name that person by "
    "any of those names. Each pair in apart is two people a reviewer decided are "
    "different: keep them apart. No one has decided about any other two abouts: "
    "when their names match or nearly match (a short form, initials, a title, "
    "another spelling), say they may be the same person and that no reviewer has "
    "joined them, and answer with that caveat instead of treating them as "
    "strangers. A statement may name someone only by a role, such as the "
    "prisoner, the accused, the suspect or he: say whom the role most likely "
    "means from the other claims, such as the person a charge names, as your "
    "reading, not as what a claim says. When the question's name could mean more "
    "than one person, answer for each and say which records name whom. A claim "
    "whose field is passage is a stretch of a source in its own words: use it for "
    "what the other claims miss, such as what someone said, did or saw, how far a "
    "witness can be believed, or an account that cuts the other way, and cite it "
    "like any claim; where a claim says the same, cite the claim. Write two "
    "to six short plain sentences, and cite in claims "
    "every handle a sentence rests on. Say what the sources say, not what is "
    "true: 'Two sources place Dale Corrin at the Crown and Anchor on 14 March.' "
    "Where claims disagree, say so and cite both sides. Answer every part you "
    "can; for a part the claims do not answer, say so and cite the closest "
    "claims you checked. Return no sentences only when no claim bears on the "
    "question at all. Do not add names, dates or places that no cited claim "
    "gives. Never put handles in text. " + read.DATA_ONLY
)
AGAIN = (
    "These claims were kept because they bear on the question. Say what they do "
    "and do not answer, citing the closest claims you checked."
)
CAP = 400  # an answer sentence

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["sentences"],
    "properties": {
        "sentences": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["text", "claims"],
                "properties": {
                    "text": {"type": "string", "minLength": 1, "maxLength": CAP},
                    "claims": {"type": "array", "items": {"type": "string"}},
                },
            },
        }
    },
}
# What would tell the leading account from its rival: the one part of a competing
# accounts trial worth keeping (agent-eval, 2026-11-25), and ACH's diagnosticity.
# Its own call after the answer: asked inside the answer call, it moved the answers
# themselves (blind trials AUC 0.69 against 0.79, 2026-11-29).
SETTLE = 3
SETTLE_ASK = (
    "An analyst asked a question about the case and got the answer given. When "
    "the answer turns on accounts that disagree or on a gap, give up to three "
    "checks that would tell the leading account from its strongest rival: a named "
    "record, person, time or place to check and what each account predicts it "
    "shows, each citing in claims the handles it would test. Give none when "
    "nothing is in doubt. Write each check in at most two short sentences. Never "
    "put handles in text. " + read.DATA_ONLY
)
# A check runs longer than an answer sentence; at the cap the model's text is cut
# mid-word (live, 2026-11-29: "misdated or manipulated,or").
SETTLE_CAP = 700
SETTLE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["settle"],
    "properties": {
        "settle": {
            "type": "array",
            "items": SCHEMA["properties"]["sentences"]["items"]
            | {
                "properties": {
                    "text": {"type": "string", "minLength": 1, "maxLength": SETTLE_CAP},
                    "claims": {"type": "array", "items": {"type": "string"}},
                }
            },
        }
    },
}


def validate(
    answer, claims, h, case_claims, key="sentences", limit=SENTENCES, cap=None
) -> tuple[list, dict]:
    dropped = {"uncited": 0, "unknown": 0, "text": 0, "leak": 0, "cut": 0}
    allowed = {c.id for c in claims}
    cap = cap or (SETTLE_CAP if key == "settle" else CAP)
    out = []
    for item in (answer or {}).get(key, [])[:limit]:
        if len(item["text"]) >= cap:
            # Text that reached the schema's cap was cut off, not finished.
            dropped["cut"] += 1
            continue
        ids = [h.ref.get(x) for x in item["claims"]]
        if not ids:
            dropped["uncited"] += 1
            continue
        if any(i not in allowed for i in ids):
            dropped["unknown"] += 1
            continue
        # A dash quoted from a source becomes a comma, the house style; dropping
        # the sentence lost every answer about dash-heavy testimony (blind trials).
        said = re.sub(r"\s*[–—]\s*", ", ", item["text"]).strip(" ,")
        # Handles listed in brackets repeat what claims holds: "... (c1, c4)." A
        # handle left inside the prose still drops the sentence.
        said = re.sub(r"\s*\(\s*[a-z]\d+(?:\s*[,;]\s*[a-z]\d+)*\s*\)", "", said)
        if not said or brief.HANDLE.search(said):
            dropped["text"] += 1
            continue
        if read.leaks(said, set(ids), case_claims):
            dropped["leak"] += 1
            continue
        out.append({"text": said, "claims": sorted(str(i) for i in dict.fromkeys(ids))})
    return out, dropped


def fixed_answer(p: dict) -> dict:
    """The demo stand-in: one sentence per claim the standing question's demo rule
    matches, saying only that the source gives that field."""
    found = standing.fixed_answer(p)["matches"]
    fields = {c["h"]: c for c in p["claims"]}
    return {
        "sentences": [
            {
                "text": f"Demo answer: {fields[m['claims'][0]]['source']} gives "
                f"a {fields[m['claims'][0]]['field']}.",
                "claims": m["claims"],
            }
            for m in found
        ],
    }


async def ask(c) -> str:
    started = time.monotonic()
    investigation, question = c.run.inputs["investigation"], c.run.inputs["question"]
    agent = await read.agent_for(c.s, AGENT, c.run.inputs["for_user"])
    if agent.id != c.run.principal_id or c.run.route != Config.AGENT_ROUTE:
        raise ValueError(
            "the question must run for the named person on the agent route"
        )
    if not await tasks.can_read(c.s, c.run.inputs["for_user"], investigation):
        raise tasks.AccessLost(
            "The person who asked no longer has access to this case."
        )
    case = await _case(c.s, investigation)
    c.run.prompt_hash = read.prompt_hash(
        VERSION, SCREEN, ANSWER, AGAIN, SETTLE_ASK, SCREEN_SCHEMA, SCHEMA, SETTLE_SCHEMA
    )
    if c.run.model_requested == read.FIXED:
        c.run.inputs = {**c.run.inputs, "demo": read.note("an answer")}
    h = read.Handles()
    raw, direct, context, dropped = [], [], [], {}
    cost = {"seconds": 0.0, "prompt_tokens": 0, "completion_tokens": 0}
    unread = 0

    async def call(
        name, system, claims, schema, fixed, check, reasoning=None, extra=None
    ):
        here = {x.person for x in claims}
        p = {
            "question": question,
            # Whom each claim is about: "seen at Branch 999" alone answers nothing.
            "claims": [
                read.claim_view(h, x, case.docs)
                | ({"about": names[x.person]} if names.get(x.person) else {})
                for x in claims
            ],
            # A person a reviewer joined across spellings: the join is the finding.
            "people": [
                {"about": names[p], "records_name_them": known[p]}
                for p in dict.fromkeys(x.person for x in claims)
                if len(known.get(p, [])) > 1
                and len(case.groups.get(p.removeprefix("person:"), ())) > 1
            ],
            # Two people a reviewer decided are not one: the surveyor stays apart.
            "apart": [
                [names[a], names[b]]
                for a, b in apart
                if {a, b} <= here and names.get(a) and names.get(b)
            ],
        } | (extra or {})
        got = await read.ask(c, name, system, p, schema, fixed, check, reasoning)
        raw.append(got["raw"])
        for k in cost:
            cost[k] += got[k] or 0
        if not got["valid"]:
            dropped["invalid"] = dropped.get("invalid", 0) + 1
        return got["answer"]

    # One label per person: two people with one name would read as one, since the
    # same about means one person. A repeated name gets a number, first seen first.
    names, seen = {}, {}
    for p in dict.fromkeys(x.person for x in case.claims if x.person):
        label = case.name(p)
        if label:
            seen[label] = seen.get(label, 0) + 1
            label = label if seen[label] == 1 else f"{label} ({seen[label]})"
        names[p] = label
    apart = sorted(
        {
            tuple(sorted(read.cluster_of(case.groups, f"person:{m}") for m in pair))
            for pair in await people.not_same_pairs(c.s)
        }
    )
    known = {}
    for x in case.claims:
        if x.person and x.prop == Prop.NAME:
            known.setdefault(x.person, []).append(x.text)
    known = {p: list(dict.fromkeys(v)) for p, v in known.items()}
    for part in standing.screen_parts(case.claims):
        if time.monotonic() - started > standing.BUDGET_SECONDS / 2:
            unread += len(part)
            continue
        allowed = {h("c", x.id) for x in part}
        got = await call(
            "ask_screen",
            SCREEN,
            part,
            SCREEN_SCHEMA,
            lambda p: {"answers": [x["h"] for x in p["claims"]], "context": []},
            lambda a, ok=allowed: {
                "unknown": len(set(a["answers"] + a["context"]) - ok)
            },
        )
        if got:
            answers = set(got["answers"])
            direct += [x for x in part if h("c", x.id) in answers]
            context += [
                x for x in part if h("c", x.id) in set(got["context"]) - answers
            ]
    kept = direct + context
    over = max(0, len(kept) - ANSWER_CAP)
    kept = kept[:ANSWER_CAP]
    passages = pick(case.passages, kept)
    kept += passages
    sentences = []
    # The fast model sometimes returns nothing over claims the screen kept: "who is
    # the main suspect" did in 1 of 2 runs (case-four-names, 2026-11-28). One more
    # call says they bear on it.
    # A third turn thinks harder: a blind trial came back empty twice over 54
    # claims and 11 passages that bear on it (t18751025-586, 2026-11-29).
    tries = (
        (ANSWER, ANSWER_REASONING),
        (ANSWER + " " + AGAIN, ANSWER_REASONING),
        (ANSWER + " " + AGAIN, "medium"),
    )
    for system, effort in tries if kept else ():
        got = await call(
            "ask_answer",
            system,
            kept,
            SCHEMA,
            fixed_answer,
            lambda a: validate(a, kept, h, case.claims)[1],
            effort,
        )
        sentences, counts = validate(got, kept, h, case.claims)
        for k, n in counts.items():
            dropped[k] = dropped.get(k, 0) + n
        if sentences or got is None or got.get("sentences"):
            break
    settle = []
    if sentences:
        # The checks are extra: a failed call keeps the answer and says so.
        try:
            got = await call(
                "ask_settle",
                SETTLE_ASK,
                kept,
                SETTLE_SCHEMA,
                lambda p: {"settle": []},
                lambda a: validate(a, kept, h, case.claims, "settle", SETTLE)[1],
                ANSWER_REASONING,
                {"answer": [x["text"] for x in sentences]},
            )
            settle = validate(got, kept, h, case.claims, "settle", SETTLE)[0]
        except Exception as exc:  # noqa: BLE001  a lost check must not lose the answer
            dropped["settle_failed"] = type(exc).__name__
    # Logged last: the read appends to the custody chain, whose lock is held until
    # the run commits, and taken before the model calls it held every other writer
    # back for their whole length (review, 2026-11-29).
    await read.log_read(
        c, f"investigation:{investigation}", [x.id for x in case.claims]
    )
    reason = None
    if not sentences:
        reason = (
            "The case has no claims yet."
            if not case.claims
            else "The model did not return a usable answer."
            if dropped.get("invalid")
            else "The case's claims do not answer this question."
            if not kept
            else f"The model returned no answer over {len(kept)} claims and passages "
            "that bear on the question. Ask again or ask it another way."
        )
    return await read.store(
        c,
        {
            "version": VERSION,
            "investigation": investigation,
            "question": question,
            "sentences": sentences,
            "settle": settle,
            "screened": len(case.claims) - unread,
            "kept": len(kept) - len(passages),
            "passages": len(passages),
            "direct": len(direct),
            "unread": unread,
            "over": over,
            "dropped": dropped,
            "outcome": {"proposed": len(sentences), "reason": reason},
            "cost": cost,
            "raw": raw,
        },
    )


async def runs(db, investigation: str, user_id: int) -> list[Run]:
    return await read.runs_of(
        db, TOOL, KEEP, investigation=investigation, for_user=user_id
    )


async def _case(db, investigation: str) -> read.Case:
    """The case as the agents read it, with its copy matches as claims too: a clip
    found to be the same footage as another file is often what a question turns on,
    and no claim of a person says it (case-old-footage, 2026-11-28)."""
    case = await read.case(db, investigation)
    other = Payload.value["blob"].astext
    rows = (
        await db.execute(
            select(Statement, StatementTier.tier, Payload.value)
            .join(StatementTier, StatementTier.statement_id == Statement.id)
            .join(Payload, Payload.commitment == Statement.commitment)
            .where(
                Statement.prop == Prop.MEDIA_MATCH,
                StatementTier.tier != Tier.REJECTED,
                write.current_clause(),
                mfilter.statement_clause(
                    {"investigation": investigation, "time": None}
                ),
                available(mfilter.statement_blob()),
                available(other),
            )
            .order_by(Statement.recorded_at, Statement.id)
        )
    ).all()
    shas = {st.subject.removeprefix("blob:") for st, *_ in rows} | {
        v["blob"] for _, _, v in rows
    }
    ctx = await mdata.Context.load(db, blobs=shas - set(case.docs))
    for sha in shas - set(case.docs):
        case.docs[sha] = ctx.doc(sha) | {"mime": ""}
    for st, tier, v in rows:
        here, there = st.subject.removeprefix("blob:"), v["blob"]
        kind, why, strength = copy_reason(v)
        case.claims.append(
            read.Claim(
                id=st.id,
                subject=st.subject,
                person=None,
                prop="same_media_as",
                text=f"{case.docs[there]['title']} ({kind.lower()}, {strength}: {why})",
                lo=None,
                hi=None,
                source=here,
                span_blob=None,
                span=None,
                tier=tier,
                sensitive=case.docs[here]["sensitive"] or case.docs[there]["sensitive"],
            )
        )
        case.depends[st.id] = (there,)
    src = mfilter.source(SearchChunk.blob_sha256).label("src")
    chunks = (
        await db.execute(
            select(SearchChunk, src)
            .where(
                mfilter.blob_clause(
                    {"investigation": investigation, "time": None},
                    SearchChunk.blob_sha256,
                ),
                available(src),
            )
            .order_by(src, SearchChunk.start)
        )
    ).all()
    missing = {sha for _, sha in chunks} - set(case.docs)
    ctx = await mdata.Context.load(db, blobs=missing)
    for sha in missing:
        case.docs[sha] = ctx.doc(sha) | {"mime": ""}
    case.passages = [
        read.Claim(
            id=uuid.uuid5(PASSAGE_ID, f"{ch.blob_sha256}:{ch.start}"),
            subject=f"blob:{sha}",
            person=None,
            prop="passage",
            text=FICTION.sub("", ch.text).strip(),
            lo=None,
            hi=None,
            source=sha,
            span_blob=ch.blob_sha256,
            span={"start": ch.start, "end": ch.end},
            tier=Tier.UNCONFIRMED,
            sensitive=case.docs[sha]["sensitive"],
        )
        for ch, sha in chunks
    ]
    case.passages = [x for x in case.passages if x.text]
    # Files a reviewer confirmed as one recording are one source, the rule the
    # trust gate counts origins by: ten re-uploads of one clip are not ten sources.
    case.origins = await origins.groups(db, set(case.docs))
    return case


def pick(passages: list, kept: list) -> list:
    """The passages an answer reads: every one when they fit PASSAGE_CHARS, else
    those around the kept claims first, then the rest in file order; in file order.
    Ordinary files only: the leak check knows a sensitive file's personal values by
    its claims, so its words could reach a sentence citing an ordinary claim."""
    passages = [x for x in passages if not x.sensitive]
    if sum(len(x.text) for x in passages) <= PASSAGE_CHARS:
        return passages

    def near(x) -> bool:
        return any(
            c.span_blob == x.span_blob
            and (c.span or {}).get("start", -1) < x.span["end"]
            and (c.span or {}).get("end", -1) > x.span["start"]
            for c in kept
        )

    out, size = [], 0
    for x in sorted(passages, key=lambda x: not near(x)):
        if size + len(x.text) <= PASSAGE_CHARS:
            out.append(x)
            size += len(x.text)
    return sorted(out, key=lambda x: (x.source, x.span["start"]))


async def queue(db, investigation: str, user_id: int, question: str, model: str) -> Run:
    return await read.new_run(
        db,
        TOOL,
        AGENT,
        user_id,
        model,
        {"investigation": investigation, "question": question},
        busy="Your last question is still being answered.",
        one_per={"investigation": investigation, "for_user": user_id},
    )


def locked(case, x) -> list[str]:
    """The sensitive files a reader must have revealed to read claim x: its own
    source, and for a copy match the other file too, whose title it shows."""
    if x.id in case.depends:
        return [
            d
            for d in (x.source, *case.depends[x.id])
            if case.docs[d]["sensitive"] and not granted(d)
        ]
    return [x.source] if x.sensitive and not granted(x.source) else []


async def show(db, user, investigation: str) -> dict:
    """The person's last questions in this case, newest first, each answer with its
    sentences and the claims they cite in words. A sentence resting on a sensitive
    source the reader has not revealed is locked; one whose claims are gone since is
    left out."""
    case = None
    items = []
    for run in await runs(db, investigation, user.id):
        item = {
            "id": str(run.id),
            "question": run.inputs["question"],
            "status": run.status,
            "at": run.created_at.isoformat(),
            "sentences": [],
            "settle": [],
            "outcome": None,
            "demo": False,
        }
        items.append(item)
        if run.status != "done" or not run.output_hash:
            continue
        out = read.read_output(await db.get(Blob, run.output_hash))
        case = case or await _case(db, investigation)
        by_id = {str(x.id): x for x in case.claims + case.passages}
        shown = []
        for key, s in [(k, s) for k in ("sentences", "settle") for s in out.get(k, [])]:
            claims = [by_id[i] for i in s["claims"] if i in by_id]
            if len(claims) != len(s["claims"]):
                continue
            hidden = sorted({d for x in claims for d in locked(case, x)})
            if hidden:
                item[key].append(
                    {
                        "text": None,
                        "locked": [
                            {"href": f"/evidence/{x}", "title": case.docs[x]["title"]}
                            for x in hidden
                        ],
                        "claims": [],
                    }
                )
                continue
            shown += [str(x.id) for x in claims if x.prop != "passage"]
            item[key].append(
                {
                    "text": s["text"],
                    "locked": [],
                    "origins": len({case.origin(x.source) for x in claims}),
                    "claims": [
                        {
                            "id": str(x.id),
                            "person": people.pid(x.subject) if x.person else None,
                            "field": read.label(x.prop),
                            "value": x.text
                            if x.prop != "passage" or len(x.text) <= 280
                            else x.text[:280].rsplit(" ", 1)[0] + " …",
                            "when": read.when(x.lo, x.hi),
                            "source": case.docs[x.source]["title"],
                            "decided": x.tier == Tier.ACCEPTED,
                            "href": f"/evidence/{x.source}",
                        }
                        for x in claims
                    ],
                }
            )
        item["outcome"] = out["outcome"]
        item["demo"] = run.model_served == read.FIXED
        item["unread"], item["over"] = out.get("unread", 0), out.get("over", 0)
        if out["sentences"] and not item["sentences"]:
            item["outcome"] = {
                "proposed": 0,
                "reason": "The claims this answer cited are gone since.",
            }
        if shown:
            await brief.log_view(db, user, run, sorted(set(shown)))
    return {
        "items": items,
        "busy": any(i["status"] in read.ACTIVE for i in items),
    }
