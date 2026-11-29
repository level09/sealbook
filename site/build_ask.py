"""Write the live Ask card on the site from the app's own stored answer.

The card between <!-- ask-live --> and <!-- /ask-live --> in index.html is the
newest Ask answer on case-unwritten-name, as `ask.show` returns it to a reader:
sentences, the claims each cites, its separate sources, the checks under What
would settle it and the numbered sources. Run against a local database that holds
the synthetic case (never a server):

    uv run python site/build_ask.py
"""

import asyncio
import html
import re
from datetime import datetime
from pathlib import Path

PAGE = Path(__file__).parent / "index.html"
CASE = "case-unwritten-name"


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def card(item: dict) -> str:
    """The card's HTML. Sources are numbered in order of first citation, as the
    app numbers them, so a superscript and its source line share a number."""
    numbers: dict[str, int] = {}
    for s in item["sentences"] + item["settle"]:
        for c in s["claims"]:
            numbers.setdefault(c["href"], len(numbers) + 1)
    titles = {
        c["href"]: c["source"]
        for s in item["sentences"] + item["settle"]
        for c in s["claims"]
    }

    def refs(claims) -> str:
        nums = list(dict.fromkeys(numbers[c["href"]] for c in claims))
        return (
            '<sup class="al-refs">'
            + "".join(
                f'<button type="button" data-src="{n}" aria-label="Source {n}: '
                f'{esc(titles[next(h for h, m in numbers.items() if m == n)])}">{n}</button>'
                for n in nums
            )
            + "</sup>"
        )

    def claim(c) -> str:
        when = f", {esc(c['when'])}" if c.get("when") else ""
        tier = "signed" if c["decided"] else "proposed"
        if c["field"].lower() == "passage":
            # A passage is the source's own words; a sheet's are rows of commas, so
            # the card names the source and quotes only prose.
            words = " ".join(c["value"].replace(" …", "").split())
            prose = words.count(",") < len(words) / 25
            quote = (
                f' <q dir="auto">{esc(words[:140].rsplit(" ", 1)[0])}…</q>'
                if prose and words
                else ""
            )
            return (
                f'<li class="{tier}"><span><span class="al-field">Words in</span> '
                f"{esc(c['source'])}{quote}</span></li>"
            )
        return (
            f'<li class="{tier}"><span><span class="al-field">{esc(c["field"])}</span> '
            f'<span dir="auto">{esc(c["value"])}</span>{when}</span></li>'
        )

    lines = []
    for s in item["sentences"]:
        if not s["text"]:
            continue
        n, o = len(s["claims"]), s["origins"]
        lines.append(
            f'<li><span dir="auto">{esc(s["text"])}</span>{refs(s["claims"])}'
            f'<details class="al-claims"><summary>{n} claim{"s" if n > 1 else ""} '
            f"from {o} separate source{'s' if o > 1 else ''}</summary>"
            f"<ul>{''.join(claim(c) for c in s['claims'])}</ul></details></li>"
        )
    settle = "".join(
        f'<li><span dir="auto">{esc(x["text"])}</span>{refs(x["claims"])}</li>'
        for x in item["settle"]
        if x["text"]
    )
    sources = "".join(
        f'<li data-src="{n}"><span class="al-n">{n}</span>{esc(titles[h])}</li>'
        for h, n in numbers.items()
    )
    asked = datetime.fromisoformat(item["at"])
    return f"""<figure class="shot ask-live">
          <div class="al-card" data-ask-live>
            <p class="al-q"><span dir="auto">{esc(item["question"])}</span><time datetime="{asked.date().isoformat()}">{asked.day} {asked:%B %Y}</time></p>
            <ol class="al-lines">{"".join(lines)}</ol>
            <section class="al-settle" aria-label="What would settle it"><h4>What would settle it</h4><ul>{settle}</ul></section>
            <ol class="al-sources" aria-label="Sources">{sources}</ol>
          </div>
          <figcaption>The answer as Sealbook shows it. Point at a number to find its source; open a count to see the claims it rests on, each marked proposed or signed.</figcaption>
        </figure>"""


async def main() -> None:
    import stk.extensions as ext
    from sqlalchemy import select
    from stk.user.models import User

    from sealbook.agents import ask
    from sealbook.app import app

    async with app.test_request_context("/"):
        async with ext.async_session_factory() as db:
            user = await db.scalar(select(User).order_by(User.id))
            item = next(
                i
                for i in (await ask.show(db, user, CASE))["items"]
                if i["status"] == "done" and i["settle"]
            )
    page = PAGE.read_text()
    page, n = re.subn(
        r"(<!-- ask-live -->).*?(<!-- /ask-live -->)",
        lambda m: f"{m[1]}\n        {card(item)}\n        {m[2]}",
        page,
        flags=re.S,
    )
    assert n == 1, "index.html needs one <!-- ask-live --> ... <!-- /ask-live --> block"
    PAGE.write_text(page)
    print("wrote the Ask card:", item["question"])


if __name__ == "__main__":
    asyncio.run(main())
