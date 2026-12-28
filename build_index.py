"""Rebuild index.html and the navigation on every recipe page from each page's JSON-LD.

Run: python3 build_index.py
"""
import html
import json
import re
from urllib.parse import quote_plus
from pathlib import Path

ROOT = Path(__file__).parent
TEMPLATE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Recipes</title>
<meta name="viewport" content="width=device-width"><meta name="robots" content="noindex">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Gabarito:wght@700&family=Figtree:wght@400;600&display=swap">
<style>
:root{color-scheme:light dark;--bg:light-dark(#fff,#1c1210);--ink:light-dark(#2a1712,#fbeee2);--hero:light-dark(#ffa928,#8a3c08)}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.5 Figtree,system-ui,sans-serif}
header{background:var(--hero)}
header>div,main{max-width:1160px;margin:auto;padding:clamp(24px,4vw,44px) max(5vw,16px)}
h1,h2{font-family:Gabarito,system-ui,sans-serif;line-height:1.1;margin:0}
h1{font-size:clamp(36px,5vw,52px)}h2{font-size:23px;margin-top:12px}
label{display:block;margin:18px 0 6px;font-weight:600}
input{width:100%;max-width:560px;min-height:50px;padding:0 16px;border:2px solid var(--ink);border-radius:10px;background:var(--bg);color:var(--ink);font:inherit}
input:focus-visible,a:focus-visible{outline:3px solid var(--ink);outline-offset:3px}
ul{list-style:none;margin:20px 0 0;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,250px),1fr));gap:32px 24px}
li a{display:block;color:inherit;text-decoration:none;border-radius:14px}li a:hover h2{text-decoration:underline}
img{display:block;width:100%;height:auto;aspect-ratio:1;object-fit:cover;border-radius:14px}
p{margin:4px 0 0}
.group{display:flex;align-items:center;margin-top:6px}label+input{margin-bottom:10px}.group b{flex:0 0 72px;font-weight:600}
.chips{display:flex;gap:8px;overflow-x:auto;scrollbar-width:none;padding:4px}@media(min-width:700px){.chips{flex-wrap:wrap}}
button{flex:none;min-height:44px;padding:0 14px;border:2px solid var(--ink);border-radius:22px;background:none;color:var(--ink);font:600 16px Figtree,system-ui,sans-serif;cursor:pointer}
button[aria-pressed=true]{background:var(--ink);color:var(--bg)}
button:focus-visible{outline:3px solid var(--ink);outline-offset:1px}
#clear{margin-top:12px;border-radius:10px}
[hidden]{display:none}
</style></head>
<body><header><div><h1>Recipes</h1>
<label for="q">Search by name or ingredient</label>
<input id="q" type="search" autocomplete="off" placeholder="Try chickpeas or kale">
%filters%
</div></header>
<main><p id="count" role="status"></p><button id="clear" hidden>Clear search and filters</button><ul>
%s
</ul></main>
<script>
{
  const q = document.getElementById('q'), count = document.getElementById('count'), clear = document.getElementById('clear');
  const chips = [...document.querySelectorAll('.chips button')];
  const plain = s => s.normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').toLowerCase();
  const cards = [...document.querySelectorAll('li')].map(el => {
    const ingredients = JSON.parse(el.dataset.ingredients);
    const tags = JSON.parse(el.dataset.tags);
    return {el, ingredients, tags, tagText: plain(tags.join(' ')), name: plain(el.querySelector('h2').textContent), match: el.querySelector('.match')};
  });
  const search = () => {
    const words = plain(q.value).split(/[\\s,]+/).filter(Boolean);
    // Tags in the same group widen the results; different groups narrow them.
    const groups = {};
    for (const b of chips) if (b.getAttribute('aria-pressed') === 'true') (groups[b.dataset.group] ??= []).push(b.textContent);
    const picked = Object.values(groups);
    let shown = 0;
    for (const c of cards) {
      const ok = words.every(w => c.name.includes(w) || c.tagText.includes(w) || c.ingredients.some(i => plain(i).includes(w)))
        && picked.every(g => g.some(t => c.tags.includes(t)));
      const hits = words.length ? c.ingredients.filter(i => words.some(w => plain(i).includes(w))) : [];
      c.el.hidden = !ok;
      c.match.hidden = !hits.length;
      c.match.textContent = 'Uses ' + hits.join('; ');
      shown += ok;
    }
    count.textContent = shown ? shown + (shown === 1 ? ' recipe' : ' recipes') : 'No recipes match. Try fewer words or filters.';
    clear.hidden = !words.length && !picked.length;
    const url = new URLSearchParams();
    if (q.value.trim()) url.set('q', q.value.trim());
    for (const t of picked.flat()) url.append('tag', t);
    history.replaceState(null, '', url.size ? '?' + url : location.pathname);
  };
  const start = new URLSearchParams(location.search);
  q.value = start.get('q') || '';
  for (const b of chips) {
    b.setAttribute('aria-pressed', start.getAll('tag').includes(b.textContent));
    b.onclick = () => { b.setAttribute('aria-pressed', b.getAttribute('aria-pressed') !== 'true'); search(); };
  }
  clear.onclick = () => { q.value = ''; for (const b of chips) b.setAttribute('aria-pressed', false); search(); q.focus(); };
  q.addEventListener('input', search);
  search();
}
</script></body></html>
"""


def duration(total):
    """90 becomes "1 hr 30 min". Up to an hour is written in minutes."""
    if total <= 60:
        return f"{total} minute" + ("" if total == 1 else "s")
    h, m = divmod(total, 60)
    return f"{h} hr" + (f" {m} min" if m else "")


def minutes(iso):
    h, m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?", iso).groups(default="0")
    return int(h) * 60 + int(m)


# Order in which tags are listed. Tags not named here go after these, alphabetically.
ORDER = {
    "Season": ["Spring", "Summer", "Fall", "Winter", "Year-round"],
    "Dish": ["Main", "Side", "Sauce", "Breakfast", "Dessert", "For the dog"],
    "Type": [],
    "Time": ["Quick and easy", "Short prep", "An hour or less", "Weekend project"],
}


def tag_key(group, tag):
    known = ORDER[group]
    return (known.index(tag) if tag in known else len(known), tag)


def read_tags(text, r):
    """Season, Dish and Type are written on the page. Time is worked out from the recipe's times.

    Wait is optional: unattended cooling or chilling that totalTime leaves out, such as "overnight chilling".
    """
    tags = json.loads(re.search(r'<script type="application/json" id="tags">(.*?)</script>', text, re.S)[1])
    total, prep = minutes(r["totalTime"]), minutes(r["prepTime"])
    wait = tags.get("Wait", "")
    tags["Time"] = [
        name
        for name, applies in (
            ("Quick and easy", total <= 30 and not wait),
            ("Short prep", prep <= 20),
            ("An hour or less", total <= 60 and not wait),
            ("Weekend project", total > 90 or "overnight" in wait),
        )
        if applies
    ]
    return {g: sorted(tags.get(g, []), key=lambda t: tag_key(g, t)) for g in ORDER}, wait


def card(page):
    text = page.read_text(encoding="utf-8")
    r = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', text, re.S)[1])
    tags, wait = read_tags(text, r)
    flat = [t for group in tags.values() for t in group]
    e = html.escape
    folder = page.parent.name
    image = f"{folder}/{r['image'][0].rsplit('/', 1)[1]}"
    return r["name"], tags, (
        f'<li data-tags="{e(json.dumps(flat, ensure_ascii=False))}" data-ingredients="{e(json.dumps(r["recipeIngredient"], ensure_ascii=False))}"><a href="{folder}/">'
        f'<img src="{image}" alt="" width="1200" height="1200" loading="lazy"><h2>{e(r["name"])}</h2>'
        f'<p>{duration(minutes(r["totalTime"]))}{e(f" plus {wait}" if wait else "")}, {e(r["recipeYield"])}</p><p class="match" hidden></p></a></li>'
    )


def fill(text, marker, content):
    pattern = f"<!-- {marker} -->.*?<!-- /{marker} -->"
    text, n = re.subn(pattern, lambda _: f"<!-- {marker} -->{content}<!-- /{marker} -->", text, flags=re.S)
    if n != 1:
        raise SystemExit(f"expected one {marker} marker, found {n}")
    return text


def add_navigation(pages):
    """pages is a sorted list of (name, tags, path). Previous and next wrap around."""
    for i, (_, tags, page) in enumerate(pages):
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
            f'<a href="../{p.parent.name}/"><span>{label}</span>{html.escape(name)}</a>' for label, (name, _, p) in neighbors
        )
        more = (
            '<footer class="more"><div>'
            + (f'<nav aria-label="More recipes">{links}</nav>' if links else "")
            + '<form action="../" role="search"><label for="find">Find another recipe</label>'
            '<div><input id="find" name="q" type="search" placeholder="Name or ingredient"><button>Search</button></div></form></div></footer>'
        )
        chips = "".join(
            f'<a href="../?tag={quote_plus(t)}">{html.escape(t)}</a>' for group in tags.values() for t in group
        )
        for marker, content in (("bar", bar), ("more", more), ("tags", f'<nav class="tags" aria-label="Tags">{chips}</nav>')):
            text = fill(text, marker, content)
        page.write_text(text, encoding="utf-8")


def filters(entries):
    rows = []
    for group in ORDER:
        used = sorted({t for _, tags, _, _ in entries for t in tags[group]}, key=lambda t: tag_key(group, t))
        buttons = "".join(
            f'<button type="button" data-group="{group}" aria-pressed="false">{html.escape(t)}</button>' for t in used
        )
        if used:
            rows.append(f'<div class="group" role="group" aria-label="{group}"><b>{group}</b><div class="chips">{buttons}</div></div>')
    return "\n".join(rows)


entries = sorted(((*card(p), p) for p in ROOT.glob("*/index.html")), key=lambda x: x[0])
index = TEMPLATE.replace("%s", "\n".join(c for _, _, c, _ in entries)).replace("%filters%", filters(entries))
(ROOT / "index.html").write_text(index, encoding="utf-8")
add_navigation([(name, tags, p) for name, tags, _, p in entries])
print(f"{len(entries)} recipes indexed")
