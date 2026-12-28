"""Rebuild index.html and the navigation on every recipe page from each page's JSON-LD.

Run: python3 build_index.py
"""
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).parent
TEMPLATE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Dinner recipes</title>
<meta name="viewport" content="width=device-width"><meta name="robots" content="noindex">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Gabarito:wght@700&family=Figtree:wght@400;600&display=swap">
<style>
:root{color-scheme:light dark;--bg:light-dark(#fff,#1c1210);--ink:light-dark(#2a1712,#fbeee2);--hero:light-dark(#ffa928,#8a3c08)}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.5 Figtree,system-ui,sans-serif}
header{background:var(--hero)}
header div,main{max-width:1160px;margin:auto;padding:clamp(24px,4vw,44px) max(5vw,16px)}
h1,h2{font-family:Gabarito,system-ui,sans-serif;line-height:1.1;margin:0}
h1{font-size:clamp(36px,5vw,52px)}h2{font-size:23px;margin-top:12px}
label{display:block;margin:18px 0 6px;font-weight:600}
input{width:100%;max-width:560px;min-height:50px;padding:0 16px;border:2px solid var(--ink);border-radius:10px;background:var(--bg);color:var(--ink);font:inherit}
input:focus-visible,a:focus-visible{outline:3px solid var(--ink);outline-offset:3px}
ul{list-style:none;margin:20px 0 0;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,250px),1fr));gap:32px 24px}
li a{display:block;color:inherit;text-decoration:none;border-radius:14px}li a:hover h2{text-decoration:underline}
img{display:block;width:100%;height:auto;aspect-ratio:1;object-fit:cover;border-radius:14px}
p{margin:4px 0 0}[hidden]{display:none}
</style></head>
<body><header><div><h1>Dinner recipes</h1>
<label for="q">Search by name or ingredient</label>
<input id="q" type="search" autocomplete="off" placeholder="Try chickpeas or kale"></div></header>
<main><p id="count" role="status"></p><ul>
%s
</ul></main>
<script>
{
  const q = document.getElementById('q'), count = document.getElementById('count');
  const plain = s => s.normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').toLowerCase();
  const cards = [...document.querySelectorAll('li')].map(el => {
    const ingredients = JSON.parse(el.dataset.ingredients);
    return {el, ingredients, name: plain(el.querySelector('h2').textContent), match: el.querySelector('.match')};
  });
  const search = () => {
    const words = plain(q.value).split(/[\\s,]+/).filter(Boolean);
    let shown = 0;
    for (const c of cards) {
      const ok = words.every(w => c.name.includes(w) || c.ingredients.some(i => plain(i).includes(w)));
      const hits = words.length ? c.ingredients.filter(i => words.some(w => plain(i).includes(w))) : [];
      c.el.hidden = !ok;
      c.match.hidden = !hits.length;
      c.match.textContent = 'Uses ' + hits.join('; ');
      shown += ok;
    }
    count.textContent = shown ? shown + (shown === 1 ? ' recipe' : ' recipes') : 'No recipes match. Try fewer words.';
  };
  q.value = new URLSearchParams(location.search).get('q') || '';
  q.addEventListener('input', search);
  addEventListener('pageshow', search);
  search();
}
</script></body></html>
"""


def minutes(iso):
    h, m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?", iso).groups(default="0")
    return int(h) * 60 + int(m)


def card(page):
    r = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page.read_text(encoding="utf-8"), re.S)[1])
    e = html.escape
    folder = page.parent.name
    image = f"{folder}/{r['image'][0].rsplit('/', 1)[1]}"
    return r["name"], (
        f'<li data-ingredients="{e(json.dumps(r["recipeIngredient"], ensure_ascii=False))}"><a href="{folder}/">'
        f'<img src="{image}" alt="" width="1200" height="1200" loading="lazy"><h2>{e(r["name"])}</h2>'
        f'<p>{minutes(r["totalTime"])} minutes, {e(r["recipeYield"])}</p><p class="match" hidden></p></a></li>'
    )


def fill(text, marker, content):
    pattern = f"<!-- {marker} -->.*?<!-- /{marker} -->"
    text, n = re.subn(pattern, lambda _: f"<!-- {marker} -->{content}<!-- /{marker} -->", text, flags=re.S)
    if n != 1:
        raise SystemExit(f"expected one {marker} marker, found {n}")
    return text


def add_navigation(pages):
    """pages is a sorted list of (name, path). Previous and next wrap around."""
    for i, (_, page) in enumerate(pages):
        text = page.read_text(encoding="utf-8")
        sections = "".join(
            f'<a href="#{s}">{s.capitalize()}</a>' for s in ("ingredients", "steps", "nutrition") if f'id="{s}"' in text
        )
        bar = f'<nav class="bar" aria-label="Site"><div><a href="../">All recipes</a>{sections}</div></nav>'
        neighbors = []
        if len(pages) > 2:
            neighbors.append(("Previous recipe", pages[i - 1]))
        if len(pages) > 1:
            neighbors.append(("Next recipe", pages[(i + 1) % len(pages)]))
        links = "".join(
            f'<a href="../{p.parent.name}/"><span>{label}</span>{html.escape(name)}</a>' for label, (name, p) in neighbors
        )
        more = (
            '<footer class="more"><div>'
            + (f'<nav aria-label="More recipes">{links}</nav>' if links else "")
            + '<form action="../" role="search"><label for="find">Find another recipe</label>'
            '<div><input id="find" name="q" type="search" placeholder="Name or ingredient"><button>Search</button></div></form></div></footer>'
        )
        page.write_text(fill(fill(text, "bar", bar), "more", more), encoding="utf-8")


entries = sorted((*card(p), p) for p in ROOT.glob("*/index.html"))
(ROOT / "index.html").write_text(TEMPLATE.replace("%s", "\n".join(c for _, c, _ in entries)), encoding="utf-8")
add_navigation([(name, p) for name, _, p in entries])
print(f"{len(entries)} recipes indexed")
