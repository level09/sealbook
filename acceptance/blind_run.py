"""Run one blind trial through Sealbook the way an analyst would: add its files to a
case of their own, let the runner read them with the configured models, then ask
the case one fixed question. Nothing is accepted: Ask reads every claim, whatever
its tier. Local database only; the trials never reach a server (blind_trials.py).

    uv run python -m acceptance.blind_run load t18751025-586   # add the files
    uv run python -m acceptance.blind_run wait t18751025-586   # until the runner is done
    uv run python -m acceptance.blind_run ask t18751025-586
    uv run python -m acceptance.blind_run show t18751025-586   # sealbook-r1.json
    ... --run=2 for a rerun after a change, --tag=name to keep an earlier answer
"""

import asyncio
import json
import sys

from sqlalchemy import func, select

from acceptance.blind_trials import ROOT

# v1 asked whether the evidence "shows" the accused did it; the app held out for
# direct proof, as a reading should, and leaned on nothing circumstantial (2 of 6
# development trials, both acquittals). v2 asks what an investigator weighs: which
# way the evidence leans and how strongly, as a court weighs circumstantial proof.
# v3 asked "proven beyond reasonable doubt", with Ask told to weigh each element of
# the charge: 2 of 6 twice, once calling everything unproven, once with the fraud
# verdicts flipped (2026-11-29, docs/blind.md). v2 stays.
QUESTION = (
    "Weighing direct and circumstantial evidence as an investigator would, is it "
    "more likely than not that the accused committed the offence charged? Give your "
    "leaning and how strong it is, the evidence it rests on, what cuts against it, "
    "and what would change it."
)


# A rerun reads the files again as new bytes (one more trailing newline per run),
# in a case of its own; the same bytes would be a repeat upload that reads nothing.
RUN = int(next((a.split("=")[1] for a in sys.argv if a.startswith("--run=")), 1))


# Where show writes the answer: a new question on cases already read needs no rerun.
TAG = next(
    (a.split("=")[1] for a in sys.argv if a.startswith("--tag=")), f"sealbook-r{RUN}"
)


def slug(trial: str) -> str:
    return f"blind-{trial}" + (f"-r{RUN}" if RUN > 1 else "")


async def load(db, user, trial: str) -> None:
    from sealbook.cases.service import ensure
    from sealbook.ingest.service import ingest_bytes
    from sealbook.ledger.write import principal_for_user
    from sealbook.settings import Config

    me = await principal_for_user(db, user.id, user.name)
    await ensure(db, slug(trial), me.id, name=f"Blind trial {trial}", kind="test")
    for path in sorted((ROOT / "cases" / trial / "files").iterdir()):
        got = await ingest_bytes(
            db,
            path.read_bytes() + b"\n" * (RUN - 1),
            blob_dir=Config.BLOB_DIR,
            mime="text/plain",
            origin=f"file:blind/{trial}/{path.name}",
            collector_id=me.id,
            doc_type="report" if path.name.startswith("00 ") else "witness_statement",
            sensitivity="ordinary",
            context={"investigation": slug(trial), "title": path.stem[3:]},
        )
        print(path.stem, (got["processing"] or {}).get("queued"))


async def wait() -> None:
    """Until no run is queued or running. Reads chain into more reads (claims, then
    the first pass), so the local database is assumed otherwise idle."""
    import stk.extensions as ext

    from sealbook.ledger.models import Run

    while True:
        async with ext.async_session_factory() as db:
            n = await db.scalar(
                select(func.count()).where(Run.status.in_(("queued", "running")))
            )
        if not n:
            return
        print("runs waiting", n, flush=True)
        await asyncio.sleep(15)


async def ask(db, user, trial: str) -> None:
    from sealbook.agents import ask as agent
    from sealbook.settings import Config

    run = await agent.queue(db, slug(trial), user.id, QUESTION, Config.AGENT_MODEL)
    print("queued", run.id)


async def show(db, user, trial: str) -> dict:
    from sealbook.agents import ask as agent

    got = await agent.show(db, user, slug(trial))
    item = got["items"][0] if got["items"] else {}
    answer = {
        "trial": trial,
        "status": item.get("status"),
        "sentences": [s["text"] for s in item.get("sentences", [])],
        "unread": item.get("unread"),
        "over": item.get("over"),
    }
    out = ROOT / "cases" / trial / f"{TAG}.json"
    out.write_text(json.dumps(answer, indent=1, ensure_ascii=False))
    return answer


async def main(argv: list[str]) -> None:
    import stk.extensions as ext
    from stk.user.models import User

    from sealbook.app import app

    command, trial = argv[0], argv[1]
    async with app.test_request_context("/"):
        async with ext.async_session_factory() as db:
            user = await db.scalar(select(User).order_by(User.id))
            if command == "load":
                await load(db, user, trial)
            elif command == "wait":
                await wait()
            elif command == "ask":
                await ask(db, user, trial)
            elif command == "show":
                print(json.dumps(await show(db, user, trial), indent=1))
            else:
                raise SystemExit(__doc__)
            await db.commit()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
