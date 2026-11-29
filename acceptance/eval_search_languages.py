"""Cross-language search: an English question finds the post it asks about, written
in Russian, Ukrainian, Chinese, Spanish, Persian, French or Turkish. It uses the app's
own embedding call (`EMBEDDING_ROUTE`, `EMBEDDING_MODEL`) on the posts in
acceptance/extract/multilingual.json and ranks every post by cosine for each query.

  uv run python acceptance/eval_search_languages.py
"""

import asyncio
import json
import math
from pathlib import Path

from sealbook.discovery import embeddings
from sealbook.settings import Config

POSTS = Path(__file__).parent / "extract" / "multilingual.json"


def cosine(a, b) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True)) / (
        math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    )


async def main() -> None:
    posts = json.loads(POSTS.read_text())["posts"]
    asked = [p for p in posts if p.get("query")]
    texts, _, served, _, _ = await embeddings._post(
        [p["text"] for p in posts], [], Config.EMBEDDING_MODEL, None
    )
    queries, _, _, _, _ = await embeddings._post(
        [p["query"] for p in asked], [], Config.EMBEDDING_MODEL, None
    )
    hits = 0
    for p, q in zip(asked, queries, strict=True):
        ranked = sorted(
            zip(posts, texts, strict=True),
            key=lambda pt: cosine(q, pt[1]),
            reverse=True,
        )
        rank = [x["id"] for x, _ in ranked].index(p["id"]) + 1
        hits += rank == 1
        print(f"{p['lang']}  rank {rank}  {p['query']}")
    print(f"{served}: {hits} of {len(asked)} first")


if __name__ == "__main__":
    asyncio.run(main())
