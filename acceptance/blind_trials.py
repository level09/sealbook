"""Blind trials: can Sealbook reach a court's verdict from the evidence alone?

Old Bailey Proceedings trials (1674 to 1913, CC BY-NC 4.0, the Hugging Face copy
biglam/old_bailey_proceedings) are split into what an investigator would hold: the
charge, one statement per witness and the defendant's own account. The verdict, the
sentence and anything said after them are withheld and kept apart for scoring. The
licence is non-commercial, so the trials stay in instance/blind/, which git ignores,
and never reach a server; only scores and lessons are written down (docs/blind.md).

    uv run --with pyarrow python -m acceptance.blind_trials split
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "instance" / "blind"

# A witness is introduced by a name in capitals, then " . ", a role in brackets, or
# (from about 1900) a comma and a role: "ERNEST KITTLE . I live", "BENJAMIN FAIRALL
# (City Detective). I", "JOHN WALDEN PHILLIPS , surveyor of taxes for Holloway."
WITNESS = re.compile(
    r"(?:^|(?<=[.;:—\-] ))((?:[A-Z][A-Z'\-]+ ){1,4}[A-Z][A-Z'\-]+)"
    r"( \([^)]{2,60}\)| , [^.]{2,160})? ?\. "
)
# The verdict closes the evidence: "GUILTY", "NOT GUILTY", "GUILTY of ...". A plea
# before trial reads "PLEADED GUILTY" and is not the verdict.
# Later trials also write "Verdict, Not guilty."
VERDICT = re.compile(r"(?<!PLEADED )\b(?:NOT )?GUILTY\b|\bVerdict[,:.]")
COUNSEL = re.compile(r"\s*(?:MESSRS?\.|MR\.).*$")
WORDS = {"THE", "PRISONER", "PRISONERS", "COURT", "JURY", "WITNESS", "DEFENCE"}
# A session heading, not a witness: "BEFORE THE COMMON SERJEANT. (Thursday, April 25.)"
HEADING = re.compile(
    r"BEFORE (?:THE |MR\.? |MR\. JUSTICE |JUDGE )?[A-Z .']+\.\s*(?:\([^)]*\))?\s*"
)


def split(text: str) -> tuple[dict[str, str], str]:
    """The case files of one trial, and the withheld rest from the verdict on."""
    # "(prisoner, on oath.) At" reads as "(prisoner, on oath). At", as other roles do.
    text = HEADING.sub("", text).replace(".) ", "). ")
    cut = VERDICT.search(text)
    evidence, withheld = (
        (text[: cut.start()], text[cut.start() :]) if cut else (text, "")
    )
    # Witnesses follow the counsel line; the defendant's name in the charge before
    # it ("WILLIAM EVERLEIGH , Forging ...") reads like one and is not.
    counsel = re.search(r"[Pp]rosecut|conducted the|defended", evidence)
    after = counsel.end() if counsel else 1
    marks = [
        m
        for m in WITNESS.finditer(evidence)
        if m.start() >= after and set(m[1].split()) - WORDS
    ]
    head = evidence[: marks[0].start()] if marks else evidence
    # The charge without the case number or counsel: who is accused of what.
    charge = re.sub(
        r"^\d+\.\s*", "", re.split(r"conducted the|\bMr\. \w+ prosecuted", head)[0]
    )
    charge = COUNSEL.sub("", charge.strip()).strip()
    files = {"00 charge.txt": charge}
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(evidence)
        name = m[1].title() + (m[2] or "")[:60].replace(" , ", ", ")
        files[f"{i + 1:02d} {name.strip()}.txt"] = evidence[m.start() : end].strip()
    return files, withheld.strip()


def write(trial: dict) -> Path:
    files, withheld = split(trial["text"])
    out = ROOT / "cases" / trial["trial_id"]
    (out / "files").mkdir(parents=True, exist_ok=True)
    for name, body in files.items():
        (out / "files" / name.replace("/", "-")).write_text(body + "\n")
    (out / "answer.json").write_text(
        json.dumps(
            {
                "trial": trial["trial_id"],
                "verdict": [v["category"] for v in trial["verdicts"]],
                "offence": [
                    f"{o['category']}/{o['subcategory']}" for o in trial["offences"]
                ],
                "withheld": withheld,
                "url": trial["obo_url"],
            },
            indent=1,
        )
    )
    return out


def main(argv: list[str]) -> None:
    import pyarrow.parquet as pq

    if argv[:1] != ["split"]:
        raise SystemExit(__doc__)
    picked = json.loads((ROOT / "picked.json").read_text())
    rows = pq.read_table(ROOT / "raw" / "trials5.parquet").to_pylist()
    for trial in (r for r in rows if r["trial_id"] in picked):
        out = write(trial)
        print(out.name, len(list((out / "files").iterdir())), "files")


assert split(
    "A (1); fraud. GUY FRY (prisoner, on oath.) I paid. Verdict, Not guilty."
) == (
    {
        "00 charge.txt": "A (1); fraud.",
        "01 Guy Fry (prisoner, on oath).txt": "GUY FRY (prisoner, on oath). I paid.",
    },
    "Verdict, Not guilty.",
)
assert split(
    "CLARKE, Ellen (36); forging. Mr. K prosecuted; Mr. J defended. JOHN "
    "PHILLIPS , surveyor of taxes. On November 12 I saw it. GUILTY ."
)[0] == {
    "00 charge.txt": "CLARKE, Ellen (36); forging.",
    "01 John Phillips, surveyor of taxes.txt": "JOHN PHILLIPS , surveyor of taxes. On November 12 I saw it.",
}
assert split(
    "1. A B (2), Stealing. MR. X conducted the Prosecution. CAROL DAY . I saw "
    "him. ED FOX (Policeman). I took him. GUILTY ."
)[0] == {
    "00 charge.txt": "A B (2), Stealing.",
    "01 Carol Day.txt": "CAROL DAY . I saw him.",
    "02 Ed Fox (Policeman).txt": "ED FOX (Policeman). I took him.",
}

if __name__ == "__main__":
    main(sys.argv[1:])
