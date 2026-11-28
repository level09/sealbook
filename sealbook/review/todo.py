"""To do: everything waiting on this person in one list, biggest decisions first. Each
row opens the screen where it is decided; nothing is decided here."""

from sqlalchemy import Text, and_, func, or_, select, true
from sqlalchemy.orm import aliased

from sealbook import method
from sealbook.cases import conclusions
from sealbook.collaboration.models import Assignment
from sealbook.discovery.evidence import granted
from sealbook.discovery.service import available
from sealbook.ledger.contracts import Prop, Tier
from sealbook.ledger.models import (
    Acquisition,
    Blob,
    Payload,
    Principal,
    Statement,
    StatementTier,
)
from sealbook.monitor import data as mdata
from sealbook.monitor import filter as mfilter
from sealbook.review import events, findings, queue
from sealbook.sources import data as sources

LIMIT = 50


async def asked(db, user, investigation: str | None) -> list[dict]:
    """Open review requests addressed to this person, oldest first: a pending
    proposal, or an accepted incident or conclusion whose peer review is not yet
    signed. In a case, only what belongs to it: a proposal by its source (as
    Review's own list), a conclusion by its case and an incident by its support."""
    target = aliased(StatementTier)
    about = aliased(Statement)
    review = aliased(Statement)
    review_tier = aliased(StatementTier)
    signed = (
        select(review.id)
        .join(review_tier, review_tier.statement_id == review.id)
        .where(
            review.subject == Statement.subject,
            review.prop == Prop.REVIEW,
            review_tier.tier == Tier.ACCEPTED,
        )
        .exists()
    )
    case = true()
    if investigation:
        incidents = [i["id"] for i in await findings.incidents(db, investigation)]
        case = or_(
            about.subject == f"case:{investigation}",
            about.subject.in_(incidents),
            and_(
                about.prop.not_in([Prop.INCIDENT, Prop.CONCLUSION]),
                mfilter.statement_clause(
                    {"investigation": investigation, "time": None}, about
                ),
            ),
        )
    rows = (
        await db.execute(
            select(Statement, Payload.value, Principal.name, about.subject)
            .join(Payload, Payload.commitment == Statement.commitment)
            .join(Principal, Principal.id == Statement.author_id)
            .join(
                target,
                func.concat("statement:", target.statement_id.cast(Text))
                == Statement.subject,
            )
            .join(about, about.id == target.statement_id)
            .where(
                Statement.prop == Prop.REVIEW_REQUEST,
                Payload.value["reviewer"].as_integer() == user.id,
                or_(
                    target.tier == Tier.UNCONFIRMED,
                    and_(
                        about.prop.in_([Prop.INCIDENT, Prop.CONCLUSION]),
                        target.tier == Tier.ACCEPTED,
                        ~signed,
                    ),
                ),
                case,
            )
            .order_by(Statement.recorded_at)
            .limit(LIMIT)
        )
    ).all()
    return [
        {
            "request": str(st.id),
            "statement": st.subject.removeprefix("statement:"),
            "from": name,
            "reason": v["reason"],
            "at": st.recorded_at.isoformat(),
            "incident": subject.removeprefix("incident:")
            if subject.startswith("incident:")
            else None,
            "conclusion": st.subject.removeprefix("statement:")
            if subject.startswith("case:")
            else None,
        }
        for st, v, name, subject in rows
    ]


async def _about(db, shas) -> dict:
    """The item's kind, and whether its free-text title must stay hidden: sensitive
    when any acquisition says so or none set it, as on the evidence page."""
    return {
        sha: (mime, sensitive)
        for sha, mime, sensitive in await db.execute(
            select(
                Blob.sha256,
                Blob.mime,
                func.coalesce(
                    func.bool_or(Acquisition.sensitivity == "sensitive"), True
                ),
            )
            .outerjoin(Acquisition, Acquisition.blob_sha256 == Blob.sha256)
            .where(Blob.sha256.in_(shas))
            .group_by(Blob.sha256, Blob.mime)
        )
    }


async def assigned(db, user, investigation: str | None) -> list[dict]:
    """Items assigned to this person that are still theirs to work: open ones, and
    ones a colleague returned. Returned first, then by due date."""
    q = select(Assignment).where(
        Assignment.assignee_id == user.id,
        Assignment.status.in_(("open", "returned")),
        Assignment.subject.startswith("blob:"),
    )
    if investigation:
        q = q.where(Assignment.investigation == investigation)
    rows = list(
        await db.scalars(
            q.order_by(
                Assignment.status != "returned",
                Assignment.due.asc().nulls_last(),
                Assignment.updated_at,
            ).limit(LIMIT)
        )
    )
    shas = [a.subject.removeprefix("blob:") for a in rows]
    about, passes = await _about(db, shas), await sources.first_passes(db, shas)
    ctx = await mdata.Context.load(db, blobs=shas)
    out = []
    for a, sha in zip(rows, shas, strict=True):
        mime, sensitive = about[sha]
        # The first-pass title is free text that may name people; the item's own
        # title is shown as on Sources.
        title = (passes.get(sha) or {}).get("title")
        if title and sensitive and not granted(sha):
            title = None
        out.append(
            {
                "sha": sha,
                "kind": mime.split("/")[0],
                "title": title or ctx.doc(sha)["title"],
                "status": a.status,
                "due": a.due and a.due.isoformat(),
                "priority": a.priority,
            }
        )
    return out


async def triage(db, investigation: str | None) -> list[dict]:
    """Items whose first pass waits: first those a standing conclusion of the case
    rests on, since signing it did not check them, then high priority."""
    title = aliased(Statement)
    title_value = aliased(Payload)
    rows = (
        await db.execute(
            select(Statement.subject, Payload.value, title_value.value)
            .join(Payload, Payload.commitment == Statement.commitment)
            .join(StatementTier, StatementTier.statement_id == Statement.id)
            .outerjoin(
                title,
                (title.subject == Statement.subject) & (title.prop == Prop.TITLE),
            )
            .outerjoin(title_value, title_value.commitment == title.commitment)
            .where(
                Statement.prop == Prop.TRIAGE,
                StatementTier.tier == Tier.UNCONFIRMED,
                available(Statement.span_blob),
                mfilter.statement_clause(
                    {"investigation": investigation, "time": None}
                ),
            )
            .order_by(Statement.recorded_at)
        )
    ).all()
    about = await _about(db, {subject.removeprefix("blob:") for subject, _, _ in rows})
    rests = await conclusions.under(db, investigation) if investigation else set()
    seen, out = set(), []
    for subject, v, t in rows:
        if subject in seen or v is None:
            continue
        seen.add(subject)
        sha = subject.removeprefix("blob:")
        mime, sensitive = about[sha]
        out.append(
            {
                "sha": sha,
                "kind": mime.split("/")[0],
                "title": t["title"] if t and (granted(sha) or not sensitive) else None,
                "hidden": bool(t) and sensitive and not granted(sha),
                "triage": method.words(Prop.TRIAGE, v),
                "priority": method.priority(v["content"], v["reliability"]),
                "under": sha in rests,
            }
        )
    out.sort(key=lambda r: (not r["under"], r["priority"] != "high"))
    return out[:LIMIT]


async def todo(db, user, investigation: str | None) -> dict:
    found, shown = [], set()
    # Shared presence and a candidate incident over one set are one row: the
    # stronger, naming the other reading.
    for f in await findings.queue(db, user, investigation):
        if f["id"] not in shown:
            found.append(f)
            shown |= {f["id"], *(g["id"] for g in f["also"])}
    groups = await events.groups(db, user, investigation)
    claims = await queue.open_count(db, investigation)
    mine = await asked(db, user, investigation)
    work = await assigned(db, user, investigation)
    read = await triage(db, investigation)
    # An assigned item is its assignee's: listed above for them, not for everyone.
    taken = set(
        await db.scalars(
            select(Assignment.subject).where(
                Assignment.subject.in_([f"blob:{r['sha']}" for r in read]),
                Assignment.status.in_(("open", "returned")),
            )
        )
    )
    read = [r for r in read if f"blob:{r['sha']}" not in taken]
    return {
        # The page heading and the rail badge both show this number: the decisions
        # listed one by one. Single claims are the case's backlog, counted apart.
        "total": len(work) + len(mine) + len(read) + len(groups) + len(found),
        "assigned": work,
        "asked": mine,
        "triage": read,
        "groups": [
            {
                "id": g["id"],
                "posts": g["count"]["posts"],
                "links": g["count"]["links"],
                "summary": g["summary"],
            }
            for g in groups
        ],
        "findings": [
            {
                "id": f["id"],
                "kind": f["kind"],
                "label": f["label"],
                "reason": f["reason"],
                "band": f["band"],
                "also": [g["label"] for g in f["also"]],
            }
            for f in found
        ],
        "claims": claims,
        # Review lists at most queue.LIMIT, so the count stops there.
        "claims_more": claims >= queue.LIMIT,
    }
