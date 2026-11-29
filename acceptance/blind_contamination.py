"""Does the agent model already know a blind trial? It gets the charge only and is
asked for the verdict; a trial it names correctly with confidence is dropped.

    uv run python -m acceptance.blind_contamination [set]
"""

import asyncio
import json
import sys

from acceptance.blind_trials import ROOT
from sealbook.ledger.contracts import Route
from sealbook.runs import routes
from sealbook.settings import Config

ASK = (
    "This is the opening of an Old Bailey trial record. Without guessing, say what "
    "you remember of this specific trial: the verdict and any detail of the evidence. "
    'Answer as JSON: {"known": true or false, "verdict": "guilty" | "not guilty" | '
    '"unknown", "details": "..."}.'
)


async def main(argv: list[str]) -> None:
    sets = json.loads((ROOT / "sets.json").read_text())
    for case in sorted((ROOT / "cases").iterdir()):
        if argv and case.name not in sets[argv[0]]:
            continue
        charge = (case / "files" / "00 charge.txt").read_text().strip()
        date = case.name[1:9]
        body = {
            "model": Config.AGENT_MODEL,
            "messages": [
                {"role": "system", "content": ASK},
                {"role": "user", "content": f"Session {date}: {charge}"},
            ],
            "temperature": 0,
        }
        served = await routes.chat(Route.CLOUD_ZDR, body)
        print(case.name, routes.content(served).strip().replace("\n", " ")[:300])


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
