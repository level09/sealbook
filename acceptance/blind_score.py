"""Score blind trials: does Sealbook's answer reach the court's verdict?

A judge model reads only Sealbook's answer (never the evidence or the verdict) and
says whether it holds the charge established, not established, or unclear. Each answer is read
three times and the majority kept. A guilty verdict needs "established", an acquittal "not established"; "unclear"
scores as a miss, so an answer that hedges on everything scores nothing.

    uv run python -m acceptance.blind_score dev [--tag baseline]
    uv run python -m acceptance.blind_score dev,sealed,sealed2 --tag ask7

A hit rate moves when the line between yes and no moves, which is all three prompt
wordings did (docs/blind.md). The judge also says how strongly the answer leans, 0 to
100, and AUC is how often a conviction leans higher than an acquittal: 0.5 is chance,
whatever the threshold.
"""

import asyncio
import json
import sys

from acceptance.blind_trials import ROOT
from sealbook.ledger.contracts import Route
from sealbook.runs import routes
from sealbook.settings import Config

JUDGE = (
    "You read an analyst's answer to whether the accused committed the offence "
    "charged. Classify the answer's conclusion, not the "
    "evidence: established (it concludes or leans that the accused did it, even "
    "with caveats, or that they did a lesser form of it), not_established (it "
    "concludes or leans that they did not, or that the evidence does not point to "
    "them), or unclear (it declines to lean "
    "either way). Also give lean, from 0 (the answer is sure it is not "
    "established) through 50 (no lean) to 100 (sure it is established). "
    'Answer as JSON: {"reading": "established" | "not_established" | '
    '"unclear", "lean": 0 to 100, "why": "one sentence"}.'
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


def auc(rows) -> float:
    """How often a conviction leans higher than an acquittal, ties half."""
    yes = [r[5] for r in rows if r[1] == "guilty"]
    no = [r[5] for r in rows if r[1] == "notGuilty"]
    pairs = [(a > b) + 0.5 * (a == b) for a in yes for b in no]
    return sum(pairs) / len(pairs)


def interval(rows, n=2000) -> tuple[float, float]:
    """A bootstrap 90% interval: with tens of trials it is wide, and says so."""
    import random

    rng, got = random.Random(0), []
    while len(got) < n:
        pick = [rng.choice(rows) for _ in rows]
        if {r[1] for r in pick} >= {"guilty", "notGuilty"}:
            got.append(auc(pick))
    got.sort()
    return got[n // 20], got[-n // 20]


async def main(argv: list[str]) -> None:
    which = argv[0]
    tag = argv[argv.index("--tag") + 1] if "--tag" in argv else "sealbook"
    sets = json.loads((ROOT / "sets.json").read_text())
    trials = [t for name in which.split(",") for t in sets[name]]
    hits, rows = 0, []
    for trial in trials:
        case = ROOT / "cases" / trial
        answer = json.loads((case / f"{tag}.json").read_text())
        verdict = json.loads((case / "answer.json").read_text())["verdict"][0]
        # Three readings, the majority kept: one judge call flipped between runs.
        votes = [await judge(answer["sentences"]) for _ in range(3)]
        readings = [v["reading"] for v in votes]
        got = next(
            v for v in votes if v["reading"] == max(readings, key=readings.count)
        )
        hit = got["reading"] == WANT.get(verdict)
        hits += hit
        lean = sum(float(v.get("lean", 50)) for v in votes) / len(votes)
        rows.append((trial, verdict, got["reading"], hit, got["why"], lean))
        print(
            f"{trial}  verdict {verdict:<10} lean {lean:5.1f} {got['reading']:<16} "
            f"{'hit' if hit else 'miss'}  {got['why']}"
        )
    lo, hi = interval(rows)
    print(
        f"{which} [{tag}]: {hits} of {len(trials)}, AUC {auc(rows):.2f} "
        f"(90% {lo:.2f} to {hi:.2f})"
    )
    (ROOT / f"score-{which.replace(',', '+')}-{tag}.json").write_text(
        json.dumps(rows, indent=1)
    )


assert auc([(0, "guilty", 0, 0, 0, 80), (0, "notGuilty", 0, 0, 0, 20)]) == 1.0
assert auc([(0, "guilty", 0, 0, 0, 50), (0, "notGuilty", 0, 0, 0, 50)]) == 0.5

if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
