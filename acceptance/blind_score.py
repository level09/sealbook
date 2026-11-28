"""Score blind trials: does Sealbook's answer reach the court's verdict?

A judge model reads only Sealbook's answer (never the evidence or the verdict) and
says whether it holds the charge established, not established, or unclear. A
guilty verdict needs "established", an acquittal "not established"; "unclear"
scores as a miss, so an answer that hedges on everything scores nothing.

    uv run python -m acceptance.blind_score dev [--tag baseline]
    uv run python -m acceptance.blind_score sealed
"""

import asyncio
import json
import sys

from acceptance.blind_trials import ROOT
from sealbook.ledger.contracts import Route
from sealbook.runs import routes
from sealbook.settings import Config

JUDGE = (
    "You read an analyst's answer to: does the evidence show that the accused "
    "committed the offence charged? Classify the answer's conclusion, not the "
    "evidence: established (it concludes the evidence shows the accused did it, "
    "even with caveats), not_established (it concludes the evidence does not show "
    "it, or points to the accused's innocence), or unclear (it declines to lean "
    'either way). Answer as JSON: {"reading": "established" | "not_established" | '
    '"unclear", "why": "one sentence"}.'
)
WANT = {"guilty": "established", "notGuilty": "not_established"}


async def judge(sentences: list[str]) -> dict:
    body = {
        "model": Config.AGENT_MODEL,
        "messages": [
            {"role": "system", "content": JUDGE},
            {"role": "user", "content": "\n".join(sentences) or "(no answer)"},
        ],
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }
    return json.loads(routes.content(await routes.chat(Route.CLOUD_ZDR, body)))


async def main(argv: list[str]) -> None:
    which = argv[0]
    tag = argv[argv.index("--tag") + 1] if "--tag" in argv else "sealbook"
    trials = json.loads((ROOT / "sets.json").read_text())[which]
    hits, rows = 0, []
    for trial in trials:
        case = ROOT / "cases" / trial
        answer = json.loads((case / f"{tag}.json").read_text())
        verdict = json.loads((case / "answer.json").read_text())["verdict"][0]
        got = await judge(answer["sentences"])
        hit = got["reading"] == WANT.get(verdict)
        hits += hit
        rows.append((trial, verdict, got["reading"], hit, got["why"]))
        print(
            f"{trial}  verdict {verdict:<10} sealbook {got['reading']:<16} "
            f"{'hit' if hit else 'miss'}  {got['why']}"
        )
    print(f"{which} [{tag}]: {hits} of {len(trials)}")
    (ROOT / f"score-{which}-{tag}.json").write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
