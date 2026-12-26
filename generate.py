#!/usr/bin/env python3
"""Builds the static site into docs/ from data/ and static/.

    python3 generate.py

Name, domain and service ids live in the block below and nowhere else.
API_URL is the submission Worker (worker/). With an empty API_URL the owner form
is not built and nothing links to it.
"""
import csv
import datetime
import html
import json
import os
import math
import re
import shutil
import statistics
import sys
from pathlib import Path
from urllib.parse import quote

import yaml

ROOT = Path(__file__).parent
DATA = ROOT / "data"
STATIC = ROOT / "static"
OUT = ROOT / "docs"

# --- Site identity (change here when the domain is bought) -----------------
DOMAIN = "fullgrownmix.com"
SITE = f"https://{DOMAIN}"
NAME_A, NAME_B = "FullGrown", "Mix"        # logo, second part in accent color
SITE_NAME = NAME_A + NAME_B
EMAIL = f"info@{DOMAIN}"
CSS_V = "3"

# --- Services (empty = left out of the pages) ------------------------------
API_URL = os.environ.get("API_URL", "https://api.fullgrownmix.com")
EXPORT_URL = "https://fullgrownmix-api.729r2pzfqs.workers.dev"  # the same Worker on workers.dev, for the nightly build
TURNSTILE_KEY = os.environ.get("TURNSTILE_KEY", "0x4AAAAAAHDFdC3bzy_45Rch")  # public site key
GA_ID = "G-53Z0E0TVDZ"
AHREFS_KEY = "+vcXXTO2sVbLhFrTiunmBg"   # Ahrefs Web Analytics (cookieless)
ADSENSE_PUB = ""
CONSENT_DENIED_REGIONS = [
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR",
    "HU", "IE", "IT", "LV", "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK",
    "SI", "ES", "SE", "IS", "LI", "NO", "GB", "CH"]

TODAY = datetime.date.today()
UPDATED = TODAY.strftime("%B %-d, %Y")
TITLE_MAX = 60
KG = 0.45359237

PAGES, DESCS, NOINDEX = {}, {}, set()

STUDY_URL = "https://doi.org/10.1371/journal.pone.0182064"
STUDY_DATA = "https://doi.org/10.17638/datacat.liverpool.ac.uk/377"
CC_BY = "https://creativecommons.org/licenses/by/4.0/"

# Owner data stages (see README)
DOTS_FROM, OWN_STATS_FROM = 10, 30


def esc(s):
    return html.escape(str(s), quote=True)


def load(name):
    return yaml.safe_load((DATA / name).read_text(encoding="utf-8"))


MIXES = sorted(load("mixes.yaml")["mixes"], key=lambda m: m["name"])
BREED_DATA = load("breeds.yaml")
BREEDS = {b["id"]: b for b in BREED_DATA["breeds"]}
for _b in BREEDS.values():
    if _b.get("max_only"):
        for _s in "fm":
            _b[_s] = [_b[_s][1] * 0.7, _b[_s][1]]
PHOTOS = load("photos.yaml")   # fetched by scripts/get_photos.py
DOGS = json.loads((DATA / "dogs.json").read_text(encoding="utf-8"))


# --------------------------------------------------------------------------
# Growth model: share of adult weight by age, per adult size class
# --------------------------------------------------------------------------

CLASSES = [  # number, upper limit in kg, label
    (1, 6.5, "{under 14 lb|under 6.5 kg}"), (2, 9, "{14 to 20 lb|6.5 to 9 kg}"), (3, 15, "20 to 33 lb"),
    (4, 30, "33 to 66 lb"), (5, 40, "66 to 88 lb"), (6, 999, "over 88 lb")]


def load_growth():
    raw = {}
    with open(DATA / "growth.csv") as f:
        for r in csv.DictReader(f):
            raw.setdefault((int(r["size_class"]), int(r["age_months"])), []).append(int(r["p50"]))
    ages = sorted({a for _, a in raw})
    growth = {}
    for c, _, _ in CLASSES:
        top, curve = 0, []
        for a in ages:                       # mean of both sexes, never falling
            top = max(top, sum(raw[c, a]) / len(raw[c, a]) / 1000)
            curve.append(round(top, 3))
        growth[c] = curve
    return ages, growth


AGES, GROWTH = load_growth()


def size_class(lb):
    kg = lb * KG
    return next(c for c, top, _ in CLASSES if kg < top)


def frac(cls, age):
    """Share of adult weight at an age in months (linear between data points)."""
    curve = GROWTH[cls]
    if age >= AGES[-1]:
        return 1.0
    for i in range(1, len(AGES)):
        if age <= AGES[i]:
            a, b = AGES[i - 1], AGES[i]
            return curve[i - 1] + (curve[i] - curve[i - 1]) * (age - a) / (b - a)


def age_at(cls, share):
    """Age in months when the typical dog reaches a share of adult weight."""
    curve = GROWTH[cls]
    for i in range(1, len(AGES)):
        if curve[i] >= share:
            a, b = curve[i - 1], curve[i]
            return AGES[i - 1] + (AGES[i] - AGES[i - 1]) * (share - a) / (b - a)


def lbs(v):
    return f"{v:.1f}".rstrip("0").rstrip(".") if v < 10 else f"{v:.0f}"


def kgs(v):
    k = v * KG
    return f"{k:.1f}".rstrip("0").rstrip(".") if k < 10 else f"{k:.0f}"


def lb_range(r):
    return f"{lbs(r[0])} to {lbs(r[1])} lb"


def kg_range(r):
    return f"{{{kgs(r[0])} to {kgs(r[1])} kg|{lb_range(r)}}}"


def charted(m):
    return [s for s in m["sizes"] if s.get("chart", True)]


# --------------------------------------------------------------------------
# Units: pages are written in pounds and inches. Every measure in the page body
# becomes <span data-alt="metric text">, and units.js swaps the two texts.
#   "40 to 70 lb", "8 pounds", "12 inches"   found automatically
#   {10 to 15}                               pounds without the unit word
#   {half a pound|200 grams}                 both texts given by hand
# --------------------------------------------------------------------------

NUM = r"\d+(?:\.\d+)?"
MEASURE = re.compile(
    r"\{([^{}|]+)\|([^{}|]+)\}"
    rf"|\{{({NUM}(?: to {NUM})?)\}}"
    rf"|\b({NUM}(?: to {NUM})?) (lb|pounds?|inches|in(?= tall|$))(?![a-z])")
UNIT_WORDS = {"lb": "kg", "pounds": "kilos", "pound": "kilo", "inches": "cm", "in": "cm"}


def convert(numbers, length=False):
    return re.sub(NUM, lambda m: f"{float(m[0]) * 2.54:.0f}" if length else kgs(float(m[0])), numbers)


def swap(m):
    if m[1]:
        us, alt = m[1], m[2]
    elif m[3]:
        us, alt = m[3], convert(m[3])
    else:
        us, alt = f"{m[4]} {m[5]}", f"{convert(m[4], m[5].startswith('in'))} {UNIT_WORDS[m[5]]}"
    return f'<span data-alt="{alt}">{us}</span>'


def with_units(doc):
    """Marks measures in the text of an HTML fragment. Skips tags and SVG."""
    out, skip = [], False
    for part in re.split(r"(<[^>]+>)", doc):
        if part.startswith("<"):
            skip = part.startswith("<svg") or (skip and part != "</svg>")
        elif not skip:
            part = MEASURE.sub(swap, part)
        out.append(part)
    return "".join(out)


def plain(text):
    """The US text only, for structured data."""
    return re.sub(r"\{([^{}|]+)(?:\|[^{}]+)?\}", r"\1", text)


# --------------------------------------------------------------------------
# Page frame
# --------------------------------------------------------------------------

LOGO = ('<svg viewBox="0 0 32 32" aria-hidden="true"><rect x="1" y="1" width="30" height="30" rx="8" fill="#2456C7"/>'
        '<path d="M6 24C12 23 13 9 26 8" fill="none" stroke="#FFC845" stroke-width="3" stroke-linecap="round"/>'
        '<circle cx="12.5" cy="18.6" r="3" fill="#fff"/><circle cx="26" cy="8" r="3" fill="#fff"/></svg>')
FAVICON = '<svg xmlns="http://www.w3.org/2000/svg" ' + LOGO[5:]

NAV = [("/dog-mixes/", "All mixes"),
       ("/puppy-weight-calculator/", "Weight calculator"),
       ("/mix-size-estimator/", "Mix two breeds"),
       ("/when-do-dogs-stop-growing/", "When dogs stop growing")]
if API_URL:
    NAV.append(("/add-your-dog/", "Add your dog"))


def ldjson(obj):
    return ('<script type="application/ld+json">'
            + json.dumps(obj, ensure_ascii=False).replace("</", "<\\/") + "</script>\n")


def head(title, desc, path, ld=None, noindex=False):
    canon = SITE + path
    tags = ""
    if GA_ID or ADSENSE_PUB:
        regions = json.dumps(CONSENT_DENIED_REGIONS).replace('"', "'")
        keys = ("analytics_storage", "ad_storage", "ad_user_data", "ad_personalization")
        denied = ",".join(f"'{k}':'denied'" for k in keys)
        granted = ",".join(f"'{k}':'granted'" for k in keys)
        tags += ("<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}"
                 f"gtag('consent','default',{{{denied},'wait_for_update':500,'region':{regions}}});"
                 f"gtag('consent','default',{{{granted}}});</script>\n")
    if ADSENSE_PUB:
        tags += ('<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js'
                 f'?client={ADSENSE_PUB}" crossorigin="anonymous"></script>\n')
    if GA_ID:
        tags += (f'<script async src="https://www.googletagmanager.com/gtag/js?id={GA_ID}"></script>\n'
                 f"<script>gtag('js',new Date());gtag('config','{GA_ID}');</script>\n")
    if AHREFS_KEY:
        tags += f'<script src="https://analytics.ahrefs.com/analytics.js" data-key="{AHREFS_KEY}" async></script>\n'
    robots = '<meta name="robots" content="noindex,follow">\n' if noindex else ""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{tags}<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
{robots}<link rel="canonical" href="{esc(canon)}">
<meta property="og:type" content="website">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(canon)}">
<meta property="og:site_name" content="{SITE_NAME}">
<meta property="og:image" content="{SITE}/og-default.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#17233F">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="preload" href="/fonts/inter-latin.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/css/style.css?v={CSS_V}">
{"".join(ldjson(o) for o in (ld or []))}</head>
"""


def brand():
    return f'<a class="brand" href="/">{LOGO}<span>{NAME_A}<span>{NAME_B}</span></span></a>'


def header(path):
    links = "".join(
        f'<a href="{u}"{" aria-current=" + chr(34) + "page" + chr(34) if path == u else ""}>{esc(t)}</a>'
        for u, t in NAV)
    return f"""<body>
<a class="skip-link" href="#main-content">Skip to main content</a>
<header class="site-header"><div class="wrap">{brand()}<div class="units" role="group" aria-label="Units"><button type="button" data-unit="lb" aria-pressed="true">lb</button><button type="button" data-unit="kg" aria-pressed="false">kg</button></div><nav class="nav" aria-label="Main">{links}</nav></div></header>
"""


FOOTER_MIXES = ["bernedoodle", "cavapoo", "goldendoodle", "labradoodle", "maltipoo",
                "aussiedoodle", "morkie", "pomsky", "schnoodle"]


def footer():
    names = {m["slug"]: m["name"] for m in MIXES}
    links = [f'<li><a href="/{s}/">{esc(names[s])}</a></li>' for s in FOOTER_MIXES]
    links.append(f'<li><a href="/dog-mixes/">All {len(MIXES)} mixes</a></li>')
    tools = "".join(f'<li><a href="{u}">{esc(t)}</a></li>' for u, t in NAV + [("/f1-vs-f1b/", "F1, F1B and F2 explained")])
    return f"""<footer class="site-footer"><div class="wrap">
<div class="foot-grid">
<div>{brand()}<p>Full grown sizes and weight charts for mixed breed dogs. We do not sell or broker puppies.</p></div>
<div><h2>Mixes</h2><ul>{"".join(links[:5])}</ul></div>
<div><h2>More mixes</h2><ul>{"".join(links[5:])}</ul></div>
<div><h2>Tools and guides</h2><ul>{tools}</ul></div>
</div>
<p class="foot-note">&copy; {TODAY.year} {SITE_NAME}. <a href="/about/">About</a> &middot; <a href="/methodology/">How the numbers are made</a> &middot;
<a href="/contact/">Contact</a> &middot; <a href="/privacy/">Privacy</a> &middot; <a href="/terms/">Terms</a><br>
General information, not veterinary advice. If your puppy is losing weight or you are worried, call your vet.</p>
</div></footer>
"""


def crumbs(items):
    parts = ['<a href="/">Home</a>']
    ld = [{"@type": "ListItem", "position": 1, "name": "Home", "item": SITE + "/"}]
    for i, (u, label) in enumerate(items, start=2):
        parts.append(f'<a href="{u}">{esc(label)}</a>' if u else esc(label))
        it = {"@type": "ListItem", "position": i, "name": label}
        if u:
            it["item"] = SITE + u
        ld.append(it)
    return ('<p class="crumbs">' + " &rsaquo; ".join(parts) + "</p>",
            {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": ld})


def page(path, title, desc, body, ld=None, hero="", scripts=(), noindex=False):
    if path in PAGES:
        sys.exit(f"duplicate path {path}")
    DESCS[path] = desc
    if noindex:
        NOINDEX.add(path)
    js = f'<script src="/js/units.js?v={CSS_V}"></script>\n'
    js += "".join(f'<script src="/js/{s}?v={CSS_V}" defer></script>\n' for s in scripts)
    PAGES[path] = (head(title, desc, path, ld, noindex) + header(path) + hero
                   + f'<main id="main-content"><div class="wrap">\n{with_units(body)}\n</div></main>\n'
                   + footer() + js + "</body>\n</html>\n")


def faq_block(faq):
    items = "".join(f"<details><summary>{esc(q)}</summary><p>{esc(a)}</p></details>" for q, a in faq)
    ld = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": plain(a)}} for q, a in faq]}
    return f'<h2>Common questions</h2><div class="faq">{items}</div>', ld


# --------------------------------------------------------------------------
# Charts and tables
# --------------------------------------------------------------------------

def nice_top(v):
    for step in (1, 2, 5, 10, 20, 25, 50):
        if v / step <= 6:
            n = int(v / step) + 1
            return step * n, step
    return v, v / 5


def growth_chart(size, dogs=()):
    lo, hi = size["lb"]
    mid = (lo + hi) / 2
    cls = size_class(mid)
    w, h, left, right, top, bot = 720, 380, 46, 96, 16, 42
    ymax, step = nice_top(hi * 1.04)

    def x(a):
        return left + (a - 2) / 22 * (w - left - right)

    def y(v):
        return top + (1 - v / ymax) * (h - top - bot)

    pts = [(a, frac(cls, a)) for a in AGES]
    upper = " ".join(f"{x(a):.1f},{y(f * hi):.1f}" for a, f in pts)
    lower = " ".join(f"{x(a):.1f},{y(f * lo):.1f}" for a, f in reversed(pts))
    line = " ".join(f"{x(a):.1f},{y(f * mid):.1f}" for a, f in pts)

    def scale(name, unit, step):
        """Horizontal lines at round numbers; unit is the size of one unit in pounds."""
        out, v = "", 0
        while v * unit <= ymax * 1.001:
            out += (f'<line class="grid" x1="{left}" x2="{w - right}" y1="{y(v * unit):.1f}" y2="{y(v * unit):.1f}"/>'
                    f'<text class="tick" x="{left - 8}" y="{y(v * unit) + 4:.1f}" text-anchor="end">{v:g}</text>')
            v += step
        return f'<g class="scale-{name}">{out}</g>'

    grid = scale("lb", 1, step) + scale("kg", 1 / KG, nice_top(ymax * KG)[1])
    xt = "".join(f'<text class="tick" x="{x(a):.1f}" y="{h - 20}" text-anchor="middle">{a}</text>'
                 for a in (2, 4, 6, 8, 10, 12, 15, 18, 24))
    dots = ""
    if len(dogs) >= DOTS_FROM:
        for d in dogs:
            for p in d["weights"]:
                a = p["weeks"] / 4.345
                if 2 <= a <= 24 and p["lb"] <= ymax:
                    dots += f'<circle class="owner-dot" cx="{x(a):.1f}" cy="{y(p["lb"]):.1f}" r="4"/>'
    end = "".join(
        f'<text class="end{" strong" if s else ""}" x="{w - right + 8}" y="{y(val) + 4:.1f}" data-alt="{kgs(val)} kg">{lbs(val)} lb</text>'
        for val, s in ((hi, 0), (mid, 1), (lo, 0)))
    cfg = esc(json.dumps({"lo": lo, "hi": hi, "ages": AGES, "f": GROWTH[cls], "ymax": ymax,
                          "box": [w, h, left, right, top, bot]}))
    return f"""<figure class="chart" data-chart="{cfg}">
<svg viewBox="0 0 {w} {h}" role="img" aria-label="{esc(size["label"])} weight by age in months. Adult range {lb_range(size["lb"])}. The table below has the same numbers.">
{grid}{xt}<text class="tick" x="{(left + w - right) / 2}" y="{h - 3}" text-anchor="middle">Age in months</text>
<polygon class="band" points="{upper} {lower}"/><polyline class="mid" points="{line}"/>{dots}{end}
<g class="hover" hidden><line class="cross" y1="{top}" y2="{h - bot}"/><circle r="5"/></g><g class="mine"></g></svg>
<div class="tip" hidden></div>
<figcaption>Weight in {{pounds|kilos}}. Shaded area: the full adult range of {lb_range(size["lb"])}. Line: a dog that ends up in the middle of it.{" Dots: weights sent in by owners." if dots else ""}</figcaption>
</figure>"""


TABLE_AGES = [(2, "8 weeks"), (3, "3 months"), (4, "4 months"), (5, "5 months"), (6, "6 months"), (8, "8 months"),
              (10, "10 months"), (12, "12 months"), (18, "18 months"), (24, "Full grown")]


def growth_table(size):
    lo, hi = size["lb"]
    mid = (lo + hi) / 2
    cls = size_class(mid)
    rows = ""
    for a, label in TABLE_AGES:
        f = frac(cls, a)
        r = (lo * f, hi * f)
        rows += (f"<tr><th>{label}</th><td>{lbs(r[0])} to {lbs(r[1])} lb</td><td><strong>{lbs(mid * f)} lb</strong></td>"
                 f"<td>{kg_range(r)}</td><td>{f * 100:.0f}%</td></tr>")
    return (f'<div class="table-scroll"><table><caption>{esc(size["label"])} weight chart by age</caption>'
            "<thead><tr><th>Age</th><th>Range</th><th>Middle</th><th>{In kilos|In pounds}</th><th>Share of adult weight</th></tr></thead>"
            f"<tbody>{rows}</tbody></table></div>")


def range_chart():
    """Horizontal adult weight ranges of every charted size, lightest first."""
    rows = [(s["label"], m["slug"], s["lb"]) for m in MIXES for s in charted(m)]
    rows.sort(key=lambda r: (sum(r[2]), r[0]))
    out = ""
    for label, slug, (lo, hi) in rows:
        out += (f'<li><a href="/{slug}/">{esc(label)}</a><span class="track">'
                f'<span class="bar" style="left:{lo}%;width:{hi - lo}%"></span></span>'
                f'<span class="val">{lo} to {hi} lb</span></li>')
    return f'<ul class="ranges">{out}</ul>'


# --------------------------------------------------------------------------
# Calculator
# --------------------------------------------------------------------------

def calculator(mix=None):
    model = {"ages": AGES, "f": GROWTH, "tops": [c[1] for c in CLASSES]}
    opts = ""
    if mix is None:
        opts = '<option value="">Another mix or breed</option>'
    for m in ([mix] if mix else MIXES):
        for s in charted(m):
            opts += f'<option value="{s["lb"][0]},{s["lb"][1]}">{esc(s["label"])}</option>'
    kind = ("" if mix and len(charted(mix)) == 1 else
            f'<div><label for="c-kind">Type</label><select id="c-kind">{opts}</select></div>')
    fixed = f' data-range="{charted(mix)[0]["lb"][0]},{charted(mix)[0]["lb"][1]}"' if mix and not kind else ""
    who = esc(mix.get("short", mix["name"])) if mix else "puppy"
    return f"""<form class="calc" id="calc" data-model="{esc(json.dumps(model))}"{fixed}>
<h2>How big will your {who} get?</h2>
<div class="calc-grid">{kind}
<div><label for="c-age">Age today</label><div class="pair"><input id="c-age" type="number" inputmode="decimal" min="1" max="104" step="any" value="16"><select id="c-ageu" aria-label="Age unit"><option value="w">weeks</option><option value="m">months</option></select></div></div>
<div><label for="c-w">Weight today</label><div class="pair"><input id="c-w" type="number" inputmode="decimal" min="0.5" max="250" step="any" placeholder="for example 8"><select id="c-wu" aria-label="Weight unit"><option value="lb">lb</option><option value="kg">kg</option></select></div></div>
</div>
<div class="calc-out" aria-live="polite"><div class="big" id="c-big">?</div><p id="c-txt">Enter your puppy's age and weight to see an estimated adult weight.</p></div>
</form>"""


# --------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------

def sources(items, extra=True):
    lis = "".join(f'<li><a href="{esc(u)}" rel="noopener">{esc(n)}</a></li>' for n, u in items)
    if extra:
        lis += (f'<li>Growth by age: <a href="{STUDY_URL}" rel="noopener">Salt and others, PLOS ONE 2017</a>, our calculation. '
                '<a href="/methodology/">How the numbers are made</a></li>'
                f'<li>Parent breed weights: <a href="{BREED_DATA["source"]}" rel="noopener">Association for Pet Obesity Prevention</a></li>')
    return f'<h2>Sources</h2><ul class="src">{lis}</ul>'


def mix_dogs(slug):
    return [d for d in DOGS if d["mix"] == slug]


def owner_block(m):
    dogs = mix_dogs(m["slug"])
    if not dogs:
        return "" if not API_URL else (
            f'<h2>Do you have a {esc(m["name"])}?</h2><div class="cta"><p>These charts are built from breed data, not from '
            f'{esc(m["plural"])} on a scale. Add your dog\'s weights and photo, and help the next owner get a better answer.</p>'
            f'<a class="btn" href="/add-your-dog/?mix={m["slug"]}">Add your dog</a></div>')
    cards = ""
    for d in dogs[:24]:
        last = max(d["weights"], key=lambda p: p["weeks"])
        age = f'{last["weeks"]:g} weeks' if last["weeks"] < 26 else f'{last["weeks"] / 4.345:.0f} months'
        img = (f'<img src="{esc(d["photo"])}" alt="{esc(d.get("name") or m["name"])}, {esc(m["name"])}, {age}" '
               'width="400" height="300" loading="lazy">') if d.get("photo") else ""
        gen = f' &middot; {esc(d["generation"])}' if d.get("generation") else ""
        cards += (f'<li class="dog">{img}<b>{esc(d.get("name") or "Unnamed")}</b>'
                  f'<span>{lbs(last["lb"])} lb at {age}{gen}</span></li>')
    stat = ""
    adults = [max(d["weights"], key=lambda p: p["weeks"]) for d in dogs]
    adults = sorted(p["lb"] for p in adults if p["weeks"] >= 78)
    if len(adults) >= OWN_STATS_FROM:
        q = statistics.quantiles(adults, n=10)
        stat = (f'<p class="answer">{len(adults)} full grown {esc(m["plural"])} from owners: the middle dog weighs '
                f'<strong>{lbs(statistics.median(adults))} lb</strong>, and 8 out of 10 are between {lbs(q[0])} and {lbs(q[-1])} lb.</p>')
    n = len(dogs)
    more = (f'<p><a class="btn" href="/add-your-dog/?mix={m["slug"]}">Add your dog</a></p>') if API_URL else ""
    return (f'<h2>{n} real {esc(m["plural"] if n > 1 else m["name"])} from owners</h2>{stat}'
            f'<ul class="dogs">{cards}</ul>{more}')


def months(v):
    return f"{v:.0f}"


def mix_photo(m):
    """The photo with the credit its licence asks for."""
    p = PHOTOS.get(m["slug"])
    if not p:
        return ""
    src = "https://commons.wikimedia.org/wiki/File:" + quote(p["file"].replace(" ", "_"))
    lic = esc(p["license"])
    if p["license"].startswith("CC BY"):
        kind, version = p["license"][3:].rsplit(" ", 1)
        lic = f'<a href="https://creativecommons.org/licenses/{kind.lower()}/{version}/" rel="noopener license">{lic}</a>'
    note = f', {esc(p["note"])}' if p.get("note") else ""
    return (f'<figure class="photo"><img src="/photos/{m["slug"]}.webp" alt="{esc(m["name"])}{note}" width="640" height="640">'
            f'<figcaption>{esc(m["name"])}{note}. Photo: <a href="{esc(src)}" rel="noopener">{esc(p["by"])}</a>, {lic}, cropped.</figcaption></figure>')


def build_mix(m):
    name, plural = m["name"], m["plural"]
    sizes = charted(m)
    main = sizes[0]
    path = f'/{m["slug"]}/'
    c, cld = crumbs([("/dog-mixes/", "All mixes"), (None, name)])
    bits = " ".join(
        f'{"A full grown" if i == 0 else "A"} <strong>{esc(s["label"])} weighs {lb_range(s["lb"])}</strong> ({kg_range(s["lb"])}).'
        for i, s in enumerate(sizes))
    grown = []
    for s in sizes:
        cls = size_class(sum(s["lb"]) / 2)
        grown.append((s, months(age_at(cls, .5)), months(age_at(cls, .95))))
    if len(grown) == 1:
        when = f"The typical dog this size has half of its adult weight at about {grown[0][1]} months and 95% of it at about {grown[0][2]} months."
    else:
        when = " ".join(f'A {g[0]["label"]} has half of its adult weight at about {g[1]} months and 95% of it at about {g[2]} months.' for g in grown)
    tiles = "".join(f'<div class="fact"><b>{esc(s["text"]) if "text" in s else lb_range(s["lb"])}</b><span>{esc(s["label"])}'
                    f'{"" if "not given" in s["inches"] else ", " + esc(s["inches"]) + " tall"}</span></div>' for s in m["sizes"])
    tiles += f'<div class="fact"><b>{esc(m["life"].split(" years")[0])} years</b><span>Typical lifespan{" (standard)" if "(standard)" in m["life"] else ""}</span></div>'
    charts = "".join(
        (f'<h3>{esc(s["label"])}</h3>' if len(sizes) > 1 else "") + growth_chart(s, mix_dogs(m["slug"])) + growth_table(s)
        for s in sizes)
    prow = ""
    for pid in m["parents"]:
        b = BREEDS[pid]
        def cell(r):
            if r[0] == r[1]:
                return f"about {lbs(r[1])} lb"
            return f"up to {lbs(r[1])} lb" if b.get("max_only") else lb_range(r)
        prow += f'<tr><th>{esc(b["name"])}</th><td>{cell(b["f"])}</td><td>{cell(b["m"])}</td></tr>'
    s = main
    f16 = frac(size_class(sum(s["lb"]) / 2), 4)
    faq = [
        (f"How much does a full grown {name} weigh?",
         " ".join(f'A {x["label"]} usually weighs {lb_range(x["lb"])} ({kg_range(x["lb"])}).' for x in sizes)),
        (f"When does a {name} stop growing?", when),
        (f"How big is a {name} at 4 months?",
         f'About {lbs(s["lb"][0] * f16)} to {lbs(s["lb"][1] * f16)} pounds for a {s["label"]}, which is close to {f16 * 100:.0f}% of adult weight.'),
        (f"How long do {plural} live?", f'The typical lifespan is {m["life"]}.'),
    ]
    fq, fld = faq_block(faq)
    aka = (f'<p class="aka">Also called: {esc(", ".join(m["aka"]))}. Parents: {esc(m["pair"])}.</p>')
    def mid(x):
        return sum(charted(x)[0]["lb"])
    near = sorted((o for o in MIXES if o is not m), key=lambda o: abs(math.log(mid(o) / mid(m))))[:8]
    others = "".join(f'<li><a href="/{o["slug"]}/">{esc(o["name"])}</a></li>' for o in near)
    others += f'<li><a href="/dog-mixes/">All {len(MIXES)} mixes</a></li>'
    rel = m.get("related")
    related = f'<p><a href="/{rel["slug"]}/">{esc(rel["text"])}</a>.</p>' if rel else ""
    poodle = any(p.startswith("poodle") for p in m["parents"])
    gen = ('<p>Labels such as F1 and F1B tell you how much Poodle is in the mix, not how big the dog gets. '
           '<a href="/f1-vs-f1b/">See what the generations mean</a>.</p>') if poodle else ""
    body = f"""{c}<h1>Full Grown {esc(name)}: Size and Weight by Age</h1>
<div class="intro"><div><p class="answer">{bits} {esc(when)}</p>{aka}</div>{mix_photo(m)}</div>
<div class="facts">{tiles}</div>
{calculator(m)}
<h2>{esc(name)} weight chart by age</h2>
{charts}
<p class="note"><strong>These are estimates.</strong> The adult range comes from the sources below. The growth curve comes from vet records of purebred dogs of the same size, because no large study has followed {esc(plural)}. A healthy puppy can sit outside the shaded area.</p>
{owner_block(m)}
<h2>What decides how big a {esc(name)} gets</h2><div class="prose"><p>{esc(m["size_text"])}</p>{related}{gen}</div>
<div class="table-scroll"><table><caption>Adult weight of the parent breeds</caption><thead><tr><th>Parent breed</th><th>Female</th><th>Male</th></tr></thead><tbody>{prow}</tbody></table></div>
<p>Know both parents' breeds but not this mix? Try the <a href="/mix-size-estimator/">two-breed size estimator</a>.</p>
<div class="two"><section><h2>Coat and grooming</h2><p>{esc(m["coat"])}</p></section>
<section><h2>Temperament</h2><p>{esc(m["temper"])}</p></section></div>
<h2>Health problems to know about</h2><div class="prose"><ul>{"".join(f"<li>{esc(h)}</li>" for h in m["health"])}</ul><p>{esc(m["ask"])}</p></div>
{fq}
{sources(m["sources"])}
<h2>Mixes of a similar size</h2><ul class="inline-list">{others}</ul>
<p class="updated">Updated {UPDATED}</p>"""
    title = f"Full Grown {name}: Size & Weight Chart by Age"
    if len(title) > TITLE_MAX:
        title = f"{name}: Full Grown Size & Weight"
    page(path, title, m["desc"], body, [cld, fld], scripts=("calc.js", "chart.js"))


def mix_cards():
    out = ""
    for m in MIXES:
        rng = "<br>".join(f'{esc(s["label"].replace(m["name"], "").strip() or "Adult")}: {lb_range(s["lb"])}' for s in charted(m)) \
            if len(charted(m)) > 1 else f'Adult: {lb_range(charted(m)[0]["lb"])}'
        out += f'<li><a class="card" href="/{m["slug"]}/"><b>{esc(m["name"])}</b><span>{rng}</span></a></li>'
    return f'<ul class="cards">{out}</ul>'


def build_home():
    hero = """<div class="hero"><div class="wrap"><h1>How big will your mixed breed puppy get?</h1>
<p>Full grown sizes, weight charts by age and a calculator for Doodles and other mixes.</p></div></div>"""
    body = f"""{calculator()}
<h2>Full grown size by mix</h2>{mix_cards()}
<h2>Smallest to largest</h2><p>Typical adult weight on a scale from {{0 to 100 pounds|0 to 45 kilos}}.</p>{range_chart()}
<h2>Your mix is not here?</h2><p>Pick the two parent breeds in the <a href="/mix-size-estimator/">mix size estimator</a>. It covers {len(BREEDS) * (len(BREEDS) - 1) // 2} breed pairs.</p>
<h2>Where the numbers come from</h2><div class="prose"><p>Most puppy weight charts do not say where their numbers come from. Ours start from five million weight records of healthy dogs in vet clinics, published as open data. We turned them into one simple figure: the share of its adult weight a dog has at each age. A puppy that will be a small dog is half grown at about {months(age_at(1, .5))} months. One that will be a very large dog needs almost {months(age_at(6, .5))}, and keeps growing long after that.</p>
<p>The study covered purebred dogs only, so every chart for a mix is an estimate and says so. <a href="/methodology/">Read how the numbers are made</a>.</p></div>"""
    ld = [{"@context": "https://schema.org", "@type": "WebSite", "name": SITE_NAME, "url": SITE + "/"}]
    page("/", "Full Grown Dog Mixes: Size & Weight Charts",
         "How big will your mixed breed puppy get? Full grown sizes, weight charts by age and a puppy weight calculator for Cavapoos, Bernedoodles and more.",
         body, ld, hero=hero, scripts=("calc.js",))


def build_hub():
    c, cld = crumbs([(None, "All mixes")])
    rows = ""
    for m in MIXES:
        for s in m["sizes"]:
            w = esc(s["text"]) if "text" in s else lb_range(s["lb"])
            if s.get("chart", True):
                cls = size_class(sum(s["lb"]) / 2)
                g = f"about {months(age_at(cls, .95))} months"
            else:
                g = "no estimate"
            h = "not stated" if "not given" in s["inches"] else esc(s["inches"])
            rows += f'<tr><th><a href="/{m["slug"]}/">{esc(s["label"])}</a></th><td>{w}</td><td>{h}</td><td>{g}</td></tr>'
    body = f"""{c}<h1>Dog Mix Sizes Compared</h1>
<p class="answer">The smallest popular mixes, the <strong>Pomchi and Morkie, weigh about 3 to 8 pounds</strong> full grown. Standard Bernedoodles are the largest, at <strong>61 to 100 pounds</strong>.</p>
<h2>Smallest to largest</h2><p>Typical adult weight on a scale from {{0 to 100 pounds|0 to 45 kilos}}.</p>{range_chart()}
<h2>Size table</h2><div class="table-scroll"><table><thead><tr><th>Mix</th><th>Adult weight</th><th>Height at shoulder</th><th>95% of adult weight at</th></tr></thead><tbody>{rows}</tbody></table></div>
<p>Sources for each size are listed on the page of the mix.</p>{mix_cards()}"""
    page("/dog-mixes/", "Dog Mix Size Chart: Doodles and More Compared",
         "Compare the full grown size of popular dog mixes, from Pomchis to Bernedoodles: adult weight, height and the age when each one stops growing.",
         body, [cld])


def build_calc_page():
    c, cld = crumbs([(None, "Puppy weight calculator")])
    head_cells = "".join(f"<th>{lab}</th>" for _, _, lab in CLASSES)
    rows = "".join(
        f"<tr><th>{lab}</th>" + "".join(f"<td>{frac(n, a) * 100:.0f}%</td>" for n, _, _ in CLASSES) + "</tr>"
        for a, lab in TABLE_AGES[:-1])
    fq, fld = faq_block([
        ("How accurate is a puppy weight calculator?",
         "It gets better with age. At 8 weeks the real adult weight can easily be 30% above or below the estimate. At 4 months the margin is about 15%, and from 7 months on about 10%."),
        ("Can I just double the weight at 4 months?",
         f"It is a fair shortcut for small and medium dogs. At 4 months a dog that will weigh 20 to 33 pounds has about {frac(3, 4) * 100:.0f}% of its adult weight. For dogs that end up over 88 pounds the share is only {frac(6, 4) * 100:.0f}%, so doubling gives too low a number."),
        ("Do paw size and loose skin predict adult size?",
         "Not in a way you can put a number on. The puppy's weight at a known age and the weights of both parents tell you much more."),
    ])
    body = f"""{c}<h1>Puppy Weight Calculator for Mixed Breeds</h1>
<p class="answer">Divide your puppy's weight by the share of adult weight that is normal for its age. An 8 pound puppy of a small mix at 4 months has about {frac(2, 4) * 100:.0f}% of its adult weight, so it should end up near <strong>{8 / frac(2, 4):.0f} pounds</strong>. The calculator does this for you.</p>
{calculator()}
<h2>Share of adult weight by age</h2><p>Columns are adult size. If you are not sure which one fits, start from the weights of the parents.</p>
<div class="table-scroll"><table><thead><tr><th>Age</th>{head_cells}</tr></thead><tbody>{rows}</tbody></table></div>
<h2>How to weigh a puppy at home</h2><div class="prose"><ol><li>Step on a bathroom scale and note your own weight.</li><li>Pick the puppy up and step on again.</li><li>Subtract the first number from the second. For a puppy under 10 pounds, a kitchen or luggage scale is more exact.</li><li>Weigh at the same time of day, before a meal, once a week.</li></ol></div>
{fq}{sources([], True)}"""
    page("/puppy-weight-calculator/", "Puppy Weight Calculator for Mixed Breed Dogs",
         "Enter your puppy's age and weight to estimate its adult size. Works for Doodles and any mix, and shows how much the estimate can be off at each age.",
         body, [cld, fld], scripts=("calc.js",))


def build_estimator():
    c, cld = crumbs([(None, "Mix two breeds")])
    known = {}
    for m in MIXES:
        for i, a in enumerate(m["parents"]):
            for b in m["parents"][i + 1:]:
                if a.startswith("poodle") and b.startswith("poodle"):
                    continue
                if {a, b} in ({"dachsmini", "dachs"}, {"cocker", "cockeruk"}):
                    continue
                known["+".join(sorted((a, b)))] = [m["name"], m["slug"]]
    data = {"b": {k: {"n": v["name"], "f": v["f"], "m": v["m"]} for k, v in BREEDS.items()}, "k": known,
            "ages": AGES, "f": GROWTH, "tops": [x[1] for x in CLASSES]}

    def opts(sel):
        return "".join(f'<option value="{k}"{" selected" if k == sel else ""}>{esc(v["name"])}</option>' for k, v in BREEDS.items())
    body = f"""{c}<h1>Mix Two Dog Breeds: Adult Size Estimator</h1>
<p class="answer">A first generation puppy usually ends up <strong>between its two parents</strong>. Pick both breeds to see the middle of the two and the ages when the puppy should be half grown and full grown.</p>
<form class="calc" id="est" data-model="{esc(json.dumps(data, ensure_ascii=False))}"><div class="calc-grid">
<div><label for="e-a">First parent</label><select id="e-a">{opts("beagle")}</select></div>
<div><label for="e-b">Second parent</label><select id="e-b">{opts("lab")}</select></div></div>
<div class="calc-out" aria-live="polite"><div class="big" id="e-big">?</div><p id="e-txt">Choose two breeds.</p></div>
<p id="e-link"></p></form>
<h2>How the estimate works</h2><div class="prose"><p>We take the typical adult weights of both breeds and average them, female with female and male with male. That is a rule of thumb. Size depends on many genes, and one puppy can inherit more of them from the big parent than its littermate does.</p>
<ul><li><strong>Trust it most</strong> when the parents are close in size.</li><li><strong>Trust it least</strong> when one parent is several times heavier than the other, as in a Pomsky. Then almost anything between the parents is possible.</li><li><strong>Second generation puppies vary more.</strong> The average works best when both parents are purebred.</li></ul>
<p>When your puppy is about 4 months old, switch to the <a href="/puppy-weight-calculator/">puppy weight calculator</a>. Its own weight is then a better guide than its breeds.</p>
<p>For some small breeds our source gives only an upper limit. There we use 70% of that limit as the low end.</p></div>
{sources([], True)}"""
    page("/mix-size-estimator/", "Dog Mix Size Estimator: Pick Two Breeds",
         "Choose two dog breeds and see how big their puppies are likely to get, with adult weight for males and females and the age when they stop growing.",
         body, [cld], scripts=("estimator.js",))


def build_growing():
    c, cld = crumbs([(None, "When dogs stop growing")])
    rows = "".join(
        f"<tr><th>{lab}</th><td>{months(age_at(n, .5))} months</td><td>{months(age_at(n, .75))} months</td>"
        f"<td>{months(age_at(n, .9))} months</td><td>{months(age_at(n, .95))} months</td></tr>" for n, _, lab in CLASSES)
    fq, fld = faq_block([
        ("At what age is a dog full grown?",
         f"Most dogs reach 95% of their adult weight between {months(min(age_at(n, .95) for n, _, _ in CLASSES))} and {months(max(age_at(n, .95) for n, _, _ in CLASSES))} months of age."),
        ("Do small dogs stop growing earlier than big dogs?",
         f"They are ahead early on. A dog that will stay under {{14 pounds|6.5 kilos}} is half grown at about {months(age_at(1, .5))} months, and one that will weigh over 88 pounds at about {months(age_at(6, .5))}. By the first birthday the gap has almost closed when you count weight."),
        ("Does my dog keep getting heavier after two years?",
         "It can, but after that the gain is usually fat or muscle, not growth. Ask your vet to check your dog's body condition once a year."),
    ])
    body = f"""{c}<h1>When Do Dogs Stop Growing?</h1>
<p class="answer">Most dogs have <strong>half of their adult weight at 4 to 5 months</strong> and <strong>more than 90% of it by their first birthday</strong>. The last few percent come slowly, during the second year.</p>
<h2>Growth milestones by adult size</h2><div class="table-scroll"><table><thead><tr><th>Adult weight</th><th>Half grown</th><th>75%</th><th>90%</th><th>95%</th></tr></thead><tbody>{rows}</tbody></table></div>
<div class="prose"><p>The table shows the typical dog in vet records. Healthy puppies can be a month or two ahead or behind.</p>
<h2>Why the big dogs look slower</h2><p>A large puppy gains far more {{pounds|kilos}} per week than a small one. It just has further to go. At 3 months a dog that will weigh over 88 pounds has about {frac(6, 3) * 100:.0f}% of its adult weight, while one that will stay under {{14 pounds|6.5 kilos}} already has about {frac(1, 3) * 100:.0f}%.</p>
<h2>What this means for your puppy</h2><ul><li><strong>Food:</strong> puppy food is made for growth. Ask your vet when to change to adult food, and whether a large breed puppy formula suits a dog that will pass 50 pounds.</li><li><strong>Crates and harnesses:</strong> buy for the size at 12 months, and use a divider until then.</li><li><strong>Spay and neuter timing:</strong> many vets link it to the expected adult size, so bring your estimate to the appointment.</li></ul>
<p>Want a number for your own dog? Use the <a href="/puppy-weight-calculator/">puppy weight calculator</a> or open the chart for <a href="/dog-mixes/">your mix</a>.</p></div>
{fq}{sources([], True)}"""
    page("/when-do-dogs-stop-growing/", "When Do Dogs Stop Growing? Chart by Size",
         "Most dogs are half grown at 4 to 5 months and have over 90% of adult weight at their first birthday. See milestones for small, medium and large dogs.",
         body, [cld, fld])


def build_generations():
    c, cld = crumbs([(None, "F1 vs F1B")])
    gens = [("F1", "Purebred × Poodle", "50%", "50%"), ("F1B", "F1 × Poodle", "75%", "25%"),
            ("F1BB", "F1B × Poodle", "87.5%", "12.5%"), ("F2", "F1 × F1", "50% on average", "50% on average"),
            ("F2B", "F1 × F1B", "62.5% on average", "37.5% on average"),
            ("Multigen", "Several generations of the mix", "Varies", "Varies")]
    rows = "".join(f"<tr><th>{g}</th><td>{p}</td><td>{a}</td><td>{b}</td></tr>" for g, p, a, b in gens)
    fq, fld = faq_block([
        ("Is an F1B Doodle smaller than an F1?",
         "Only if the Poodle parent is smaller than the other breed. With a Miniature Poodle, an F1B Bernedoodle or Goldendoodle tends to be smaller than an F1. With a Standard Poodle the difference is small."),
        ("Does F1B mean hypoallergenic?",
         "No. No dog is free of allergens. More Poodle often means a curlier coat that sheds less, but individual dogs differ, so spend time with the actual parents before you decide."),
        ("Is one generation healthier than another?",
         "The label does not tell you. Health tests on both parents do."),
    ])
    body = f"""{c}<h1>F1 vs F1B: Doodle Generations Explained</h1>
<p class="answer">An <strong>F1 is half Poodle</strong>, with two purebred parents. An <strong>F1B is about 75% Poodle</strong>, because an F1 dog was bred back to a Poodle. The label describes the family tree, not the size or quality of the puppy.</p>
<h2>Generation chart</h2><div class="table-scroll"><table><thead><tr><th>Label</th><th>Parents</th><th>Poodle</th><th>Other breed</th></tr></thead><tbody>{rows}</tbody></table></div>
<div class="prose"><p>The percentages are simple arithmetic. From the second generation on they are averages, because each puppy gets its own random share. Breeders do not all use the later labels in the same way, so ask what the parents were.</p>
<h2>What it means for size</h2><p>Take a Mini Bernedoodle. The Bernese parent weighs 70 to 115 pounds and the Miniature Poodle {{10 to 15}}. An F1 sits somewhere between the two. An F1B has another Miniature Poodle parent, so on average it moves towards the Poodle. The two real clues are still the weights of both parents and your puppy's own weight at a known age.</p>
<h2>What it means for the coat</h2><p>F1B dogs often have curlier coats that shed less and mat more. Plan for more brushing, not less.</p>
<p>See the sizes of <a href="/bernedoodle/">Bernedoodles</a>, <a href="/mini-goldendoodle/">Mini Goldendoodles</a>, <a href="/cavapoo/">Cavapoos</a> and <a href="/dog-mixes/">other mixes</a>.</p></div>
{fq}{sources([("PetMD: Goldendoodle, on F1B coats and allergies", "https://www.petmd.com/dog/breeds/goldendoodle")], True)}"""
    page("/f1-vs-f1b/", "F1 vs F1B vs F2: Doodle Generations Explained",
         "F1 Doodles are half Poodle and F1B about 75%. See a simple generation chart and what each label does and does not tell you about size, coat and shedding.",
         body, [cld, fld])


def email_link():
    return f'<!--email_off--><a href="mailto:{EMAIL}">{EMAIL}</a><!--/email_off-->'


def build_method():
    c, cld = crumbs([(None, "How the numbers are made")])
    body = f"""{c}<h1>How the Numbers Are Made</h1><div class="prose">
<p class="answer">Two things go into every chart: the <strong>adult weight range</strong> of the mix from published breed guides, and the <strong>share of adult weight</strong> a dog of that size has at each age, which we calculated from open vet data.</p>
<h2>1. Adult weight</h2><p>Each mix page lists the guides we used. Where they disagree, the page says so. There is no official size standard for most mixes, because the big kennel clubs do not register them.</p>
<h2>2. Growth by age</h2><p>The growth data comes from Salt C, Morris PJ, German AJ, Wilson D, Lund EM, Cole TJ and Butterwick RF: <a href="{STUDY_URL}" rel="noopener">Growth standard charts for monitoring bodyweight in dogs of different sizes</a>, PLOS ONE, 2017. The <a href="{STUDY_DATA}" rel="noopener">dataset</a> is published by the University of Liverpool under the <a href="{CC_BY}" rel="noopener license">CC BY 4.0</a> license.</p>
<p>The file has 14,957,947 weight records from vet clinics. We kept 5,019,279: visits for preventive care or by healthy dogs that were not recorded as thin or heavy. We sorted them into six groups by the average adult weight of the breed, took the middle weight at each age for females and males, and divided it by the middle weight at 24 months. The curve we show is the average of both sexes.</p>
<ul><li><strong>Changed by us:</strong> the percentages are our own calculation. The study's authors have not checked or approved them.</li><li><strong>Largest dogs:</strong> the study did not publish a chart for dogs over 40 kilos. That curve is only ours.</li><li><strong>Purebred only:</strong> the study left mixed breeds out of its analysis. We assume a mix grows like a purebred dog of the same adult size.</li></ul>
<h2>3. The calculator</h2><p>Estimated adult weight = weight today ÷ share of adult weight at that age. If you choose a mix, the calculator uses the curve for its size. Otherwise it finds the size group that fits the answer.</p>
<p>The margin next to the result is our estimate of how much healthy puppies differ in timing: about 30% at 8 weeks, 22% at 3 months, 15% at 4 months, 11% at 6 months, 10% from 7 months to a year and 6% at 15 months. We got it by comparing how spread out weights are at each age and at 24 months.</p>
<h2>4. The mix estimator</h2><p>It averages typical adult weights of the two parent breeds from the <a href="{BREED_DATA["source"]}" rel="noopener">Association for Pet Obesity Prevention</a>. This is a rule of thumb, not a study result.</p>
<h2>What these charts are not</h2><p>They are not a health check. A puppy that follows its own steady line is usually doing fine, even far from the middle. Sudden weight loss, or no gain for a week or two in a young puppy, is a reason to call your vet.</p>
<p>Found a mistake? Write to {email_link()}.</p></div>"""
    page("/methodology/", f"How the Numbers Are Made | {SITE_NAME}",
         "Where our dog weight charts come from: published adult weights plus growth shares we calculated from five million open vet records, and what they cannot tell.",
         body, [cld])


def build_form():
    c, cld = crumbs([(None, "Add your dog")])
    mixes = "".join(f'<option value="{m["slug"]}">{esc(m["name"])}</option>' for m in MIXES)
    ts = (f'<div class="cf-turnstile" data-sitekey="{esc(TURNSTILE_KEY)}"></div>'
          '<script src="https://challenges.cloudflare.com/turnstile/v0/api.js" async defer></script>') if TURNSTILE_KEY else ""
    body = f"""{c}<h1>Add Your Dog</h1>
<p class="answer">Two minutes, no account and no email address. Your dog's weights help other owners see how big the mix <strong>really</strong> gets.</p>
<form class="calc sub" id="add" data-api="{esc(API_URL)}">
<div class="calc-grid">
<div><label for="a-mix">Mix</label><select id="a-mix" name="mix" required><option value="">Choose</option>{mixes}</select></div>
<div><label for="a-gen">Generation <span class="hint">if you know it</span></label><select id="a-gen" name="generation"><option value="">Not sure</option><option>F1</option><option>F1B</option><option>F1BB</option><option>F2</option><option>F2B</option><option>Multigen</option></select></div>
<div><label for="a-sex">Sex</label><select id="a-sex" name="sex" required><option value="">Choose</option><option value="f">Female</option><option value="m">Male</option></select></div>
<div><label for="a-name">Dog's first name <span class="hint">optional, shown on the site</span></label><input id="a-name" name="name" maxlength="30" autocomplete="off"></div>
</div>
<fieldset><legend>Weights <span class="hint">one is enough, more is better</span></legend><div id="a-weights"></div>
<button type="button" class="btn ghost" id="a-more">Add another weight</button></fieldset>
<div><label for="a-photo">Photo <span class="hint">optional. Your own photo of the dog, without people</span></label><input id="a-photo" type="file" accept="image/*"></div>
<label class="check"><input type="checkbox" id="a-ok" required> The dog and the photo are mine, and {SITE_NAME} may publish them with the weights. I can delete them at any time. <a href="/privacy/">Privacy</a></label>
{ts}<button class="btn" id="a-send">Send</button><p id="a-msg" role="status"></p></form>
<div class="prose"><h2>What happens next</h2><ul><li>We look at every dog before it goes on the site.</li><li>Location data inside the photo is removed.</li><li>You get a private link for deleting your dog later. Save it, because we do not ask for an email address and cannot send it again.</li></ul></div>"""
    page("/add-your-dog/", "Add Your Dog's Weight and Photo",
         "Share your mixed breed dog's weight by age and a photo to help other owners. It takes two minutes and needs no account, email address or phone number.",
         body, [cld], scripts=("add.js",))
    page("/my-dog/", "Delete Your Dog's Page Entry",
         "Use the private link you received when you added your dog to remove its weights and photo from the site. Deleting is immediate and cannot be undone.",
         f"""<h1>Your dog</h1><div class="calc" id="mine" data-api="{esc(API_URL)}"><p id="m-msg">Open this page with the private link you saved.</p>
<button class="btn" id="m-del" hidden>Delete my dog's data</button></div>""", scripts=("mydog.js",), noindex=True)


def build_static_pages():
    c, cld = crumbs([(None, "About")])
    page("/about/", f"About {SITE_NAME}",
         f"{SITE_NAME} shows how big mixed breed dogs get, with sources and honest margins of error. We are independent and do not sell, breed or broker puppies.",
         f"""{c}<h1>About {SITE_NAME}</h1><div class="prose">
<p>{SITE_NAME} answers one question well: how big will this mixed breed puppy get? Breed clubs publish sizes for purebred dogs, but owners of Doodles and other mixes mostly find guesses.</p>
<h2>How we work</h2><ul>
<li><strong>The answer comes first.</strong> Every page opens with it, then explains it.</li>
<li><strong>Sources are named.</strong> You can check each size and each growth figure.</li>
<li><strong>Estimates are called estimates.</strong> The <a href="/methodology/">method page</a> lists what the numbers cannot tell you.</li>
<li><strong>No puppy sales.</strong> We do not sell, breed or broker dogs, and we do not take money to recommend a breeder.</li></ul>
<h2>Corrections</h2><p>Spotted an error? Write to {email_link()}.</p></div>""", [cld])
    c, cld = crumbs([(None, "Contact")])
    page("/contact/", f"Contact {SITE_NAME}",
         f"Contact {SITE_NAME} by email to report an error, suggest another dog mix or ask how a weight chart was made. We read every message and fix mistakes.",
         f"""{c}<h1>Contact</h1><div class="prose"><p>Email us at {email_link()}.</p>
<p>Corrections and suggestions for new mixes are welcome. We cannot give veterinary advice about your dog, and we do not recommend breeders.</p></div>""", [cld])
    services = []
    if GA_ID:
        services.append("Google Analytics")
    if AHREFS_KEY:
        services.append("Ahrefs Web Analytics, which sets no cookies")
    stats = (f"<p>We count visits with {' and '.join(services)}. In the European Economic Area, the United Kingdom and Switzerland, "
             "Google Analytics runs without cookies unless you have given consent. Elsewhere it sets cookies to tell visits apart.</p>") if services else "<p>We do not use analytics or advertising cookies at the moment. If that changes, this page will say so first.</p>"
    ads = ('<p>Third-party vendors, including Google, use cookies to serve ads based on your earlier visits to this or other websites. '
           'You can turn off personalized ads in <a href="https://adssettings.google.com/" rel="noopener">Google Ads Settings</a>.</p>') if ADSENSE_PUB else ""
    form = f"""<h2>Dogs you add</h2><p>If you use the form, we store what you enter: the mix, sex, generation, weights, the dog's first name and the photo. We publish them only after checking them. We do not ask for your name or email address.</p>
<p>Your browser makes the photo smaller before it is sent, and location and camera data are removed. The data is stored with Cloudflare. To block spam we keep a scrambled form of your IP address for one day, and Cloudflare Turnstile checks that you are a person. We process the data because you gave consent, and you can withdraw it at any time with your private link. The dog is then removed from our database at once and from the public pages at the next daily update.</p>""" if API_URL else ""
    c, cld = crumbs([(None, "Privacy")])
    page("/privacy/", f"Privacy Policy | {SITE_NAME}",
         f"{SITE_NAME} privacy policy: no account is needed and the calculators run in your browser. What we store, what we do not store and how to contact us.",
         f"""{c}<h1>Privacy policy</h1><div class="prose"><p>Last updated {UPDATED}.</p>
<p>You do not need an account. The calculators run in your browser, and the ages and weights you type into them are not sent to us. If you switch between pounds and kilos, your browser remembers the choice. That is not sent to us either.</p>
<h2>Hosting</h2><p>The site is hosted on GitHub Pages behind Cloudflare. Both may log technical data such as your IP address when your browser requests a page.</p>
<h2>Analytics and advertising</h2>{stats}{ads}{form}
<h2>Your rights</h2><p>You may have the right to see, correct or delete personal data about you, and to complain to your local data protection authority. Write to {email_link()} with any request.</p></div>""", [cld])
    c, cld = crumbs([(None, "Terms")])
    page("/terms/", f"Terms of Use | {SITE_NAME}",
         f"{SITE_NAME} terms of use: weight charts and calculators are estimates and general information, not veterinary advice. Ask your vet about your own dog.",
         f"""{c}<h1>Terms of use</h1><div class="prose"><p>Last updated {UPDATED}.</p><ul>
<li><strong>Not veterinary advice.</strong> The site gives general information. Your vet knows your dog.</li>
<li><strong>Estimates.</strong> Weight charts and calculators show what is typical. Your dog can end up smaller or larger, and we do not promise any result.</li>
<li><strong>Buying a puppy.</strong> Do not choose a puppy only because of an estimate on this site. See the parents and their health tests.</li>
<li><strong>Reuse.</strong> You may quote our figures with a link. Growth shares are based on a dataset under <a href="{CC_BY}" rel="noopener license">CC BY 4.0</a>. Dog photos are not ours: each has its own license, named under the photo.</li>
<li><strong>No warranty.</strong> The site is provided as is. To the extent the law allows, we accept no liability for loss that comes from using it.</li></ul>
<p>Questions: {email_link()}.</p></div>""", [cld])
    PAGES["/404.html"] = (
        head(f"Page not found | {SITE_NAME}", "Page not found.", "/404.html", noindex=True) + header("/404.html")
        + '<main id="main-content"><div class="wrap"><h1>Page not found</h1><p>Try the <a href="/dog-mixes/">list of mixes</a> '
          'or the <a href="/puppy-weight-calculator/">puppy weight calculator</a>.</p></div></main>\n'
        + footer() + f'<script src="/js/units.js?v={CSS_V}"></script>\n</body>\n</html>\n')


def build_redirects():
    """Old or alternative names lead to the one page per breed pair."""
    alias = {"cavoodle": "cavapoo", "mini-bernedoodle": "bernedoodle", "miniature-goldendoodle": "mini-goldendoodle",
             "mini-aussiedoodle": "aussiedoodle", "mini-sheepadoodle": "sheepadoodle", "gerberian-shepsky": "german-shepherd-husky-mix",
             "husky-german-shepherd-mix": "german-shepherd-husky-mix", "chihuahua-dachshund-mix": "chiweenie",
             "maltese-poodle-mix": "maltipoo", "pomeranian-husky-mix": "pomsky", "spoodle": "cockapoo",
             "standard-goldendoodle": "goldendoodle", "mini-labradoodle": "labradoodle", "medium-labradoodle": "labradoodle",
             "maltese-yorkie-mix": "morkie", "shih-tzu-yorkie-mix": "shorkie", "shihpoo": "shih-poo",
             "shih-tzu-poodle-mix": "shih-poo", "yorkiepoo": "yorkipoo", "yorkie-poo": "yorkipoo",
             "pomeranian-chihuahua-mix": "pomchi", "mini-schnoodle": "schnoodle", "giant-schnoodle": "schnoodle",
             "pug-beagle-mix": "puggle", "zuchon": "shichon", "teddy-bear-dog": "shichon",
             "pomeranian-poodle-mix": "pomapoo", "havanese-poodle-mix": "havapoo", "sheprador": "german-shepherd-lab-mix",
             "german-sheprador": "german-shepherd-lab-mix", "lab-german-shepherd-mix": "german-shepherd-lab-mix"}
    for a, slug in alias.items():
        u = f"{SITE}/{slug}/"
        PAGES[f"/{a}/"] = (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{esc(a)} redirect</title>'
                           f'<link rel="canonical" href="{u}"><meta http-equiv="refresh" content="0; url=/{slug}/"></head>'
                           f'<body><a href="/{slug}/">Go to the page</a></body></html>\n')
        NOINDEX.add(f"/{a}/")


# --------------------------------------------------------------------------
# Checks and output
# --------------------------------------------------------------------------

def check():
    errors, seen, titles = [], {}, {}
    for path, d in DESCS.items():
        if not 120 <= len(d) <= 160:
            errors.append(f"description length {len(d)} on {path}")
        if d in seen:
            errors.append(f"duplicate description on {path} and {seen[d]}")
        seen[d] = path
    for path, doc in PAGES.items():
        t = html.unescape(re.search(r"<title>(.*?)</title>", doc).group(1))
        if t in titles:
            errors.append(f"duplicate title on {path} and {titles[t]}")
        titles[t] = path
        if path not in NOINDEX and len(t) > TITLE_MAX:
            errors.append(f"title {len(t)} characters on {path}")
        for href in re.findall(r'href="(/[^"#?]*)', doc):
            if href not in PAGES and not (STATIC / href.lstrip("/")).exists() and href != "/favicon.svg":
                errors.append(f"broken link {href} on {path}")
        if re.search(r"[{}]", re.sub(r"<script.*?</script>|<[^>]+>", "", doc, flags=re.S)):
            errors.append(f"unit marker left in the text of {path}")
        if "\u2014" in doc:
            errors.append(f"em dash on {path}")
    worker = (ROOT / "worker" / "src" / "index.js").read_text(encoding="utf-8")
    listed = re.findall(r'"([a-z-]+)"', re.search(r"const MIXES = \[(.*?)\]", worker, re.S).group(1))
    if sorted(listed) != sorted(m["slug"] for m in MIXES):
        errors.append("mix list in worker/src/index.js differs from data/mixes.yaml")
    for slug in PHOTOS:
        if slug not in {m["slug"] for m in MIXES} or not (STATIC / "photos" / f"{slug}.webp").exists():
            errors.append(f"photo {slug}: no such mix, or run scripts/get_photos.py")
    for m in MIXES:   # a number the switch would miss would show pounds among kilos
        for key in ("size_text", "coat", "temper", "ask"):
            rest = re.sub(r"\d+[ -](?:to \d+ )?minutes?|F1B?", "", MEASURE.sub("", m[key]))
            if re.search(r"\d", rest) or (key == "size_text" and re.search(r"\bpounds?\b", rest)):
                errors.append(f'{m["slug"]} {key}: number without a unit, write {{10 to 15}} for pounds')
    if errors:
        sys.exit("QC failed:\n  " + "\n  ".join(sorted(set(errors))))


def keep_dates():
    """Pages whose content did not change keep their old "Updated" date and lastmod."""
    stamp = re.compile(r"[Uu]pdated \w+ \d+, \d{4}")
    old_map = OUT / "sitemap.xml"
    dates = dict(re.findall(r"<loc>([^<]+)</loc><lastmod>([^<]+)</lastmod>",
                            old_map.read_text(encoding="utf-8"))) if old_map.exists() else {}
    lastmod = {}
    for path, doc in PAGES.items():
        f = OUT / path.lstrip("/") / "index.html"
        if path.endswith("/") and SITE + path in dates and f.exists():
            old = f.read_text(encoding="utf-8")
            if stamp.sub("", old) == stamp.sub("", doc):
                PAGES[path] = old
                lastmod[path] = dates[SITE + path]
    return lastmod


def write():
    lastmod = keep_dates()
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(STATIC, OUT)
    for path, doc in PAGES.items():
        f = OUT / path.lstrip("/")
        if path.endswith("/"):
            f = f / "index.html"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(doc, encoding="utf-8")
    (OUT / "favicon.svg").write_text(FAVICON, encoding="utf-8")
    (OUT / "CNAME").write_text(DOMAIN + "\n")
    (OUT / ".nojekyll").write_text("")
    urls = sorted(p for p in PAGES if p.endswith("/") and p not in NOINDEX)
    (OUT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"<url><loc>{SITE}{u}</loc><lastmod>{lastmod.get(u, TODAY.isoformat())}</lastmod></url>\n" for u in urls) + "</urlset>\n")
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n")
    return len(urls)


def main():
    build_home()
    build_hub()
    for m in MIXES:
        build_mix(m)
    build_calc_page()
    build_estimator()
    build_growing()
    build_generations()
    build_method()
    if API_URL:
        build_form()
    build_static_pages()
    build_redirects()
    check()
    print(f"Built {len(PAGES)} files ({write()} indexable pages) into {OUT}")


if __name__ == "__main__":
    main()
