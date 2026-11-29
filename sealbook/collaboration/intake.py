"""Tell the collector once when every run of an acquisition batch has finished, and
queue the linker and the intake brief for them. A batch is the acquisitions sharing
context["batch"] (set at upload)."""

import logging
import uuid
from urllib.parse import quote

from sqlalchemy import Text, cast, func, select, text

from sealbook.cases.models import Case
from sealbook.collaboration.models import Notification
from sealbook.collaboration.notifications import notify
from sealbook.ledger import queue
from sealbook.ledger.models import Acquisition, Principal, Run

log = logging.getLogger(__name__)


async def finished(Session, run_id):  # noqa: N803
    """A notification problem must not stop the worker loop."""
    try:
        await _finished(Session, run_id)
    except Exception:
        log.exception("intake notification for run %s failed", run_id)


async def _finished(Session, run_id):  # noqa: N803
    async with Session() as s:
        run = await s.get(Run, run_id)
        if not run.inputs.get("acquisition"):
            return
        acq = await s.get(Acquisition, uuid.UUID(run.inputs["acquisition"]))
        batch = acq.context.get("batch")
        if not batch:
            return
        owner = await s.scalar(
            select(Principal.user_id).where(Principal.id == acq.collector_id)
        )
        if owner is None:
            return
        ids = select(cast(Acquisition.id, Text)).where(
            Acquisition.context["batch"].astext == batch
        )
        counts = dict(
            (
                await s.execute(
                    select(Run.status, func.count())
                    .where(
                        Run.inputs["acquisition"].astext.in_(ids),
                        # Search indexing may trail; the brief and links read claims.
                        Run.tool.not_in(queue.BACKGROUND),
                    )
                    .group_by(Run.status)
                )
            ).all()
        )
        if counts.get("queued") or counts.get("running"):
            return
        subject = f"batch:{batch}"
        # One notification per batch even when its last two runs finish together.
        await s.execute(
            text("select pg_advisory_xact_lock(hashtext(:b))"), {"b": subject}
        )
        if await s.scalar(
            select(Notification.id).where(
                Notification.user_id == owner,
                Notification.kind == "intake_done",
                Notification.subject == subject,
            )
        ):
            return
        failed = counts.get("failed", 0)
        files = await s.scalar(
            select(func.count(func.distinct(Acquisition.blob_sha256))).where(
                Acquisition.context["batch"].astext == batch
            )
        )
        inv = acq.context.get("investigation")
        case = inv and await s.scalar(select(Case.name).where(Case.slug == inv))
        await notify(
            s,
            owner,
            "intake_done",
            f"Intake finished in {case}" if case else "Intake finished",
            f"{files} file{'s' * (files != 1)} read"
            + (f", {failed} reading{'s' * (failed != 1)} failed" if failed else ""),
            f"/sources?batch={quote(batch)}",
            subject,
        )
        await agents(s, batch, acq.context.get("investigation"), owner)


async def agents(s, batch, investigation, owner):
    """The linker first, so the brief can name the links it proposed. With the
    agents off there is no linker, and the brief is written by its rules alone:
    the counts, and one templated line per connection and disagreement."""
    from sealbook.agents import brief, linker, read
    from sealbook.agents.views import missing
    from sealbook.settings import Config

    if not investigation or await brief.runs(s, batch):
        return
    if missing():
        await brief.queue(s, batch, owner, read.RULES)
    else:
        linked = await linker.queue(
            s, investigation, owner, Config.AGENT_MODEL, f"batch:{batch}"
        )
        await brief.queue(s, batch, owner, Config.AGENT_MODEL, after=linked.id)
    await s.commit()
