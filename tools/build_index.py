#!/usr/bin/env python3
"""Build index.html from a Reference Library export.

Usage: python3 tools/build_index.py registry.json > index.html

registry.json is a list of rows exported from the Notion Reference Library:
  {"No.": "04", "Name": "...", "Skill": ["EO"], "Status": "Live", "Live URL": "...", "Notes": "..."}
Only rows with Status "Live" are shown. Rows not listed in SECTIONS go to the
section of their first skill, with the first sentence of Notes as the blurb.
"""
import html
import json
import re
import sys

NOTION_HUB = "https://app.notion.com/p/35bfc87fb75a819eb5b0c444cac340bc"
REFERENCE_LIBRARY = "https://app.notion.com/p/c87c70a9b9634fbc8291015943c7d1f3"
CARNET = "https://app.notion.com/p/8d3b81d782b9414b86a2d23f354176a7"

SECTIONS = [
    ("Start here", ["P3", "D2", "D3"]),
    ("Speaking (EO)", ["04", "18", "19", "21"]),
    ("Writing (EE)", ["08", "16", "17", "13", "06", "20"]),
    ("Listening (CO)", ["05"]),
    ("Reading (CE)", ["12", "14"]),
    ("Grammar", ["01", "02", "03", "07", "10", "15", "R1", "R2", "R3"]),
    ("Vocabulary", ["V1", "V2", "V3"]),
    ("Reports", ["M1"]),
]
SKILL_SECTION = {"EO": "Speaking (EO)", "EE": "Writing (EE)", "CO": "Listening (CO)",
                 "CE": "Reading (CE)", "Grammar": "Grammar", "Vocabulary": "Vocabulary",
                 "Cross-cutting": "Start here"}
HIDDEN = {"T4"}  # Live, but a Windows desktop app on the old PC

# Display title and blurb. Anything missing falls back to the Notion row.
CARDS = {
    "P3": ("TEF Retake Plan — March 2027", "The current plan: one fixed week, one theme per week, the Noji feed rules and the structures card. Checkpoint Feb 6–7."),
    "D2": ("Noji — Produce deck (EN → FR)", "In your Noji app. English cue with a hint → French chunk. Weekly sets add to it; the master list is in the French Learning project."),
    "D3": ("Noji — Recognise deck (FR → EN)", "In your Noji app. Words you need to understand in CO and CE; the master list is in the French Learning project."),
    "04": ("EO Section A — Obtenir des renseignements", "Ten universal categories, five question forms, the relance toolkit, five ad-type banks, two worked runs."),
    "18": ("EO Section A — La grille à questions", "The 88 ads from your EO book in seven families, nine question dimensions, a follow-up engine and a price-question bank."),
    "19": ("EO Section B — Objections et réponses", "168 objections in twelve families, ten all-purpose answer moves, and how to hold ten minutes."),
    "21": ("Phrase Bank — EO & EE", "Formal and informal chunks from your 'how do I say X' questions: facilities, frequency, reassurance, selling benefits, connectors."),
    "08": ("EE Section A — Fait divers", "Narrative position, the headline tense trap, five tense slots, 25-minute plan, chunk bank, worked models, self-check."),
    "16": ("Atelier fait divers", "Builds a Section A article step by step as you answer, marking the words that change between past and present versions."),
    "17": ("EE — Modèles à mémoriser (A + B)", "Section A: two templates with past and present versions and switches. Section B: one letter with fill-in modules."),
    "13": ("EE Section B Toolkit", "Five letter templates with B2 targets and B1 fallbacks, recall drills, theme notes and logged practice letters, saved in the page."),
    "06": ("Production Inventory — EE & EO", "55 structural moves, 12 CORE for the active set, SUBJ flags, trap pairs."),
    "20": ("Vocabulaire TEF — EE B + EO", "Strong verbs, word upgrades, nine theme banks, nuance expressions, EO ad vocabulary, Québec forms, false friends."),
    "05": ("CO — Opening Frames & Genre Schemas", "Ten genre cards, 3-second acoustic ID, slot sequences, re-entry protocol."),
    "12": ("CE Companion — Livre d’entraînement", "Parts A–G and the 40-question test blanc with worked answers, trap categories, vocabulary and reading sources."),
    "14": ("Carnet CE PrepMyTEF", "175 expressions, structures, traps and words from PrepMyFuture CE units 1–5: learn cards, spaced review, three practice modes."),
    "01": ("Tenses Reference — Stem + Ending", "Four stems, the borrowing map, every tense split into stem and ending, the plural-mutation taxonomy."),
    "02": ("Master Comparison Tables", "Every tense side by side for spotting differences."),
    "03": ("10 Essential Irregular Verbs", "Full cards for the ten highest-frequency irregulars, plus the loose-family mutation table."),
    "07": ("Tense Shifts — Discours indirect & si-clauses", "Backshift table, the three si-pairs and their cousins, depuis, the subjonctif anti-shift, EN→FR traps."),
    "10": ("Article Decision Reference", "Three triage questions, the de-finder (du loyer vs besoin d'argent), eleven patterns, and a mixed drill that tracks your weak patterns."),
    "15": ("Word Order Lab", "Stack pronouns, two verbs, compound tense, negation, se-verbs and questions; watch each word move."),
    "R1": ("Carte de révision — grammar roadmap", "33 topic stations on 8 lines across Easy French, Practice Makes Perfect and Grammaire progressive."),
    "R2": ("Faire, mettre & co. — les verbes-outils", "Light-verb locutions, causative faire, the mise/prise/remise nouns, Canadian variants, TEF chunks and drills."),
    "R3": ("French Negation Library", "Negation forms, placement and articles."),
    "V1": ("Lexique TEF · Volume 1 — Socle", "Lessons 1–12. A2–B2 thematic domains. Level filter, English blur, corrigés toggle."),
    "V2": ("Lexique TEF · Volume 2 — Extension", "Lessons 13–24, including Québécois oral register (recognition only) and Canadian procedures."),
    "V3": ("Lexique TEF · Volume 3 — Outillage", "Lessons 25–36. Production tooling: périphrase, floor-holding, nominalization, formal register."),
    "M1": ("Mock 1 — CO and CE report", "B1/B2 thresholds and the analysis of your first PrepMyFuture mock."),
}
# Claude links that are docs (the rest are interactive pages). Rows added later are
# recognised by Notes starting with "Claude Doc".
CLAUDE_DOCS = {"R2", "R3", "M1", "17", "18", "19", "20", "21", "P2", "P3"}
# Claude pages that keep your progress or entries in the page itself.
SAVES_WORK = {"13", "14", "16"}
NOTE_PREFIX = re.compile(r"^Claude (Doc|page)\b[^.]*\.\s*", re.I)
# A second link for Claude pages that also have a copy on this site.
SITE_COPY = {"14": "14_Carnet_CE_PrepMyTEF.html"}


def where(row):
    no, url = row["No."], row.get("Live URL")
    if not url:
        return ("Noji app" if no.startswith("D") else "", None)
    if "github.io/french-reference/" in url:
        return ("", url.split("github.io/french-reference/")[1] or "index.html")
    if "notion.com" in url or "notion.so" in url:
        return ("Notion", url)
    if "claude.ai" in url:
        if no in CLAUDE_DOCS or (row.get("Notes") or "").startswith("Claude Doc"):
            return ("Claude doc", url)
        return ("Claude page, saves your work" if no in SAVES_WORK else "Claude page", url)
    return ("", url)


def first_sentence(text):
    text = NOTE_PREFIX.sub("", (text or "").strip())
    m = re.match(r"(.+?[.!?])(\s|$)", text)
    return m.group(1) if m else text


def card(row):
    no = row["No."]
    title, blurb = CARDS.get(no, (re.sub(r"^\S+\s+·\s+", "", row["Name"]), first_sentence(row.get("Notes"))))
    tag, href = where(row)
    e = html.escape
    tag_html = f'<span class="tag {"ext" if tag else ""}">{e(tag)}</span>' if tag else ""
    inner = (f'<span class="num">{e(no)}</span><span class="t">{e(title)}</span>{tag_html}'
             f'<div class="d">{e(blurb)}</div>')
    out = (f'<a class="card" href="{e(href)}">{inner}</a>' if href
           else f'<div class="card static">{inner}</div>')
    if no in SITE_COPY:
        out += f'\n<a class="alt" href="{e(SITE_COPY[no])}">Copy on this site, without saved progress →</a>'
    return out


def build(rows):
    live = {r["No."]: r for r in rows if r.get("Status") == "Live" and r["No."] not in HIDDEN}
    placed, sections = set(), []
    for name, nos in SECTIONS:
        items = [live[n] for n in nos if n in live]
        placed.update(n for n in nos if n in live)
        sections.append([name, items])
    for no, r in sorted(live.items()):
        if no in placed:
            continue
        skill = (r.get("Skill") or ["Cross-cutting"])[0]
        target = SKILL_SECTION.get(skill, "Start here")
        next(s for s in sections if s[0] == target)[1].append(r)
    body = []
    for name, items in sections:
        if not items:
            continue
        body.append(f"<h2>{html.escape(name)}</h2>")
        if name == "Start here":
            body.append(f'<a class="card" href="{CARNET}"><span class="num">Q</span><span class="t">Carnet de questions</span>'
                        f'<span class="tag ext">Notion</span><div class="d">Every answer from our chats, one page per topic.</div></a>')
        body.extend(card(r) for r in items)
    return TEMPLATE.replace("{{BODY}}", "\n".join(body)).replace("{{COUNT}}", str(len(live)))


TEMPLATE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>French Reference Library 🇫🇷</title>
<style>
:root{
  --ink:#23201c; --paper:#fbfaf7; --line:#e2ddd2; --soft:#f1eee6;
  --stem:#0b6e6e; --dim:#8a8377; --chip:#efece4; --ext:#6b4fa0;
}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);
  font:15px/1.55 "Avenir Next","Segoe UI",system-ui,sans-serif;}
.wrap{max-width:820px;margin:0 auto;padding:0 20px 80px}
header.hero{padding:38px 0 12px;border-bottom:3px solid var(--ink)}
h1{font-size:30px;margin:0 0 4px;letter-spacing:-.02em}
.sub{color:var(--dim);margin:0}
h2{font-size:13px;letter-spacing:.14em;text-transform:uppercase;color:var(--dim);
  margin:34px 0 10px;font-weight:700}
.card{display:block;text-decoration:none;color:inherit;background:#fff;
  border:1px solid var(--line);border-radius:9px;padding:13px 16px;margin-bottom:9px;
  transition:border-color .12s,transform .12s}
a.card:hover{border-color:var(--stem);transform:translateX(2px)}
.card.static{background:var(--soft)}
.num{display:inline-block;font-size:11px;font-weight:800;letter-spacing:.06em;
  background:var(--chip);border:1px solid var(--line);border-radius:99px;
  padding:2px 9px;margin-right:9px;color:var(--dim)}
.t{font-weight:650;font-size:15.5px}
.d{color:var(--dim);font-size:13.5px;margin-top:3px}
.tag{font-size:11px;border-radius:4px;padding:1px 6px;margin-left:6px;
  border:1px solid var(--line);color:var(--dim);white-space:nowrap}
.tag.ext{color:var(--ext);border-color:#ddd0ef}
a.alt{display:block;font-size:12.5px;color:var(--dim);margin:-4px 0 12px 16px}
footer{margin-top:52px;padding-top:16px;border-top:1px solid var(--line);
  color:var(--dim);font-size:13px}
footer a{color:inherit}
</style></head><body><div class="wrap">

<header class="hero">
  <h1>French Reference Library 🇫🇷</h1>
  <p class="sub">TEF Canada retake · everything in one place. A tag shows where a card opens; no tag means this site.</p>
</header>

{{BODY}}

<footer>
  {{COUNT}} live items, built from the <a href=\"""" + REFERENCE_LIBRARY + """\">Notion Reference Library</a>, which also lists retired and superseded items.
  Hub: <a href=\"""" + NOTION_HUB + """\">French Studies on Notion</a>.<br>
  Canadian French variants marked 🇨🇦 · literary forms marked 📚 recognition-only.
</footer>

</div></body></html>
"""

if __name__ == "__main__":
    rows = json.load(open(sys.argv[1], encoding="utf-8"))
    for r in rows:
        if isinstance(r.get("Skill"), str):
            r["Skill"] = json.loads(r["Skill"] or "[]")
    sys.stdout.write(build(rows))
