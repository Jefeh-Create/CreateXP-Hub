"""Build the public, view-only MycoQuest progress page for friends (director, 2026-12-09).

    python local/friends_page.py --source <command-center folder> [--hub-db <hub .sqlite3>] --out <folder>

The page is a static snapshot: one index.html with its data inside it (no requests to the Hub, no
tokens), the Create XP artwork, and a web app manifest so it can be added to a phone's home screen.

Privacy works by allowlist, never by dumping records: only the fields named below are copied, every
text passes clean_text(), and a final leak check refuses to write the page if anything private is
left (PC paths, Tailscale hosts, e-mail addresses, tokens, the PC user name, private folders).
Director verdicts, director quotes, launch paths, branches, worktrees and agent session details
are never copied.
"""
import argparse
import html
import json
import re
import shutil
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / "assets" / "brand"

CREW_NAMES = {"claude": "Claudius", "copilot": "Copilot", "codex": "Codex / Dot", "gemini": "Gemini",
              "hydrogen": "Hydrogen", "gpt": "Codex / Dot"}
STATUS_LABELS = {"done": "Done", "active": "In progress", "next": "Up next", "planned": "Planned"}

# Anything matching these makes a text private: it is dropped, never published.
PRIVATE = [
    re.compile(r"[A-Za-z]:[\\/]"),                     # Windows paths
    re.compile(r"(?:^|[^\w.])(?:~|/(?:c|Users|home))/", re.I),  # home and Unix-style paths
    re.compile(r"\buser://", re.I),                    # Godot save paths
    re.compile(r"\b[\w.-]+\.ts\.net\b", re.I),         # Tailscale hosts
    re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b"),        # IP addresses
    re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),           # e-mail addresses
    re.compile(r"\b(?:ghp|gho|github_pat|sk|xox[bp])[-_][A-Za-z0-9_]{8,}"),  # tokens
    re.compile(r"\.(?:cmd|ps1|bat|sqlite3?)\b", re.I),  # launchers and databases
    re.compile(r"jeyma|Undergrowth\.RPG|agent-worktrees|underbloom-|localhost|127\.0\.0\.1", re.I),
]


# Internal working notes (verdict counts, reviews, words addressed to the director) are not for
# friends: a body text with these is left out, and a decision with a verdict is skipped.
INTERNAL = re.compile(r"\byour?\b|\bQA\b|review|acceptance|false-pass|playtester|\bD-\d+|awaiting", re.I)
VERDICT = re.compile(r"\d+\s*(?:pass|refine|fail)|playtest", re.I)


def is_private(text):
    return any(pattern.search(text) for pattern in PRIVATE)


def clean_text(value, limit=400):
    """A short public string, or None if it is empty or private."""
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    if not text or is_private(text):
        return None
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def _public_note(value):
    text = clean_text(value, 260)
    return None if not text or INTERNAL.search(text) else text


def _load(source, name):
    path = Path(source) / "data" / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _crew(hub_db, meta_roles):
    """Who works on the game: the Hub's crew roles when a Hub database is given, else the project's roles."""
    crew = []
    if hub_db and Path(hub_db).is_file():
        with closing(sqlite3.connect(f"file:{Path(hub_db).as_posix()}?mode=ro", uri=True)) as db:
            try:
                rows = db.execute("SELECT label, lead FROM role_routes ORDER BY position").fetchall()
            except sqlite3.Error:
                rows = []
        crew = [{"name": CREW_NAMES.get(lead, lead.title()), "role": clean_text(label, 60)}
                for label, lead in rows if lead in CREW_NAMES]
    if not crew:
        for role in meta_roles or []:
            if role.get("id") == "director":
                continue
            name = CREW_NAMES.get(role.get("id"))
            lane = clean_text(role.get("lane"), 40)
            if name and lane:
                crew.append({"name": name, "role": lane})
    crew.insert(0, {"name": "Jefeh", "role": "Director"})
    return [member for member in crew if member["role"]]


def build_snapshot(source, hub_db=None, now=None):
    """The page's data: only the allowlisted fields, every text cleaned."""
    meta, builds, roadmap = _load(source, "meta"), _load(source, "builds"), _load(source, "roadmap")
    timeline, decisions = _load(source, "timeline"), _load(source, "decisions")
    all_builds = {b.get("id"): b for b in builds.get("builds", []) if isinstance(b, dict)}

    current = all_builds.get(builds.get("current")) or {}
    tests = clean_text(current.get("tests"), 80)
    if tests:
        tests = tests.split(" (")[0]  # "747 passed, 0 failed", without where the log lives
    build = {"name": clean_text(current.get("name"), 80), "date": clean_text(current.get("date"), 10),
             "summary": clean_text(current.get("summary"), 500), "tests": tests}

    track = next((t for t in roadmap.get("tracks", []) if t.get("id") == "genesis"), None) \
        or next(iter(roadmap.get("tracks", [])), {})
    milestones = []
    for item in track.get("milestones", []):
        name, status = clean_text(item.get("name"), 80), item.get("status")
        if name and status in STATUS_LABELS:
            milestones.append({"id": clean_text(item.get("id"), 6), "name": name,
                               "status": status, "statusLabel": STATUS_LABELS[status]})
    active = next((m for m in milestones if m["status"] == "active"), None)
    upcoming = [m for m in milestones if m["status"] in ("next", "planned")][:3]

    events = []
    for event in timeline.get("events", []):
        title = clean_text(event.get("t"), 140)
        # Director quotes and verdicts stay private.
        if not title or title.lower().startswith(("you:", "you ")) or "director" in title.lower():
            continue
        if event.get("kind") not in ("build", "playtest", "decision", "milestone"):
            continue
        events.append({"date": clean_text(event.get("d"), 10), "kind": event["kind"], "title": title,
                       "body": _public_note(event.get("b")), "now": bool(event.get("now"))})
    events = sorted(events, key=lambda e: e["date"] or "", reverse=True)[:10]

    confirmed = [{"date": clean_text(item.get("date"), 10), "title": clean_text(item.get("t"), 200)}
                 for item in decisions.get("items", [])
                 if item.get("col") == "confirmed" and item.get("epi") != "historical"
                 and not VERDICT.search(item.get("t") or "")]
    confirmed = sorted([d for d in confirmed if d["title"]], key=lambda d: d["date"] or "", reverse=True)[:6]

    dates = [d for d in [build["date"]] + [e["date"] for e in events] if d]
    return {
        "project": "MycoQuest: UnderGrowth",
        "motto": "RESTORE THE FUNGAL REALM.",
        "tagline": clean_text(meta.get("tagline"), 160),
        "premise": clean_text(meta.get("premise"), 500),
        "milestone": active, "milestoneTrack": clean_text(track.get("name"), 80),
        "build": build, "upcoming": upcoming, "milestones": milestones,
        "timeline": events, "decisions": confirmed,
        "crew": _crew(hub_db, meta.get("roles")),
        "progressAsOf": max(dates) if dates else None,
        "generatedAt": (now or datetime.now(timezone.utc)).strftime("%Y-%m-%d %H:%M UTC"),
    }


def leak_check(text):
    for pattern in PRIVATE:
        found = pattern.search(text)
        if found:
            raise ValueError(f"refusing to write the page: private text '{found.group(0)}' is still in it")


def render(snapshot):
    """The page: self-contained HTML (styles inline, data inline, no requests)."""
    e = lambda value: html.escape(str(value or ""), quote=True)
    build, milestone = snapshot["build"], snapshot["milestone"]
    steps = "".join(
        f'<li class="step s-{e(m["status"])}"><span class="dot" aria-hidden="true"></span>'
        f'<b>{e(m["id"])}</b> {e(m["name"])}<em>{e(m["statusLabel"])}</em></li>' for m in snapshot["milestones"])
    timeline = "".join(
        f'<li class="ev k-{e(ev["kind"])}{" now" if ev["now"] else ""}"><time>{e(ev["date"])}</time>'
        f'<span class="kind">{e(ev["kind"])}</span><h3>{e(ev["title"])}</h3>'
        f'{f"<p>{e(ev["body"])}</p>" if ev["body"] else ""}</li>' for ev in snapshot["timeline"])
    decisions = "".join(f'<li><time>{e(d["date"])}</time>{e(d["title"])}</li>' for d in snapshot["decisions"])
    upcoming = "".join(f'<li><b>{e(m["id"])}</b> {e(m["name"])}</li>' for m in snapshot["upcoming"])
    crew = "".join(f'<li><b>{e(c["name"])}</b><span>{e(c["role"])}</span></li>' for c in snapshot["crew"])
    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{e(snapshot["project"])} · progress</title>
<meta name="description" content="Progress on {e(snapshot["project"])} by Create XP: {e(snapshot["motto"])}">
<meta name="theme-color" content="#070b18">
<link rel="manifest" href="manifest.webmanifest">
<link rel="icon" href="icons/cxp-app-192.png">
<link rel="apple-touch-icon" href="icons/cxp-app-192.png">
<style>{STYLE}</style>
</head>
<body>
<header class="hero">
  <img class="mark" src="mark.webp" width="430" height="275" alt="Create XP">
  <p class="studio">CREATE XP · IN DEVELOPMENT</p>
  <h1>{e(snapshot["project"])}</h1>
  <p class="motto">{e(snapshot["motto"])}</p>
  {f'<p class="premise">{e(snapshot["premise"])}</p>' if snapshot["premise"] else ""}
</header>
<main>
  <section class="card now" aria-labelledby="now">
    <h2 id="now">Where it is now</h2>
    {f'<p class="label">{e(snapshot["milestoneTrack"])} · milestone {e(milestone["id"])}</p><p class="big">{e(milestone["name"])}</p>' if milestone else ""}
    {f'<div class="build"><p class="label">Latest build · {e(build["date"])}</p><h3>{e(build["name"])}</h3>{f"<p>{e(build["summary"])}</p>" if build["summary"] else ""}{f"<p class=\"tests\">Automated checks: {e(build["tests"])}</p>" if build["tests"] else ""}</div>' if build["name"] else ""}
  </section>
  <section class="card" aria-labelledby="road"><h2 id="road">The road</h2><ol class="steps">{steps}</ol></section>
  <section class="card" aria-labelledby="recent"><h2 id="recent">Recent progress</h2><ol class="timeline">{timeline}</ol></section>
  {f'<section class="card" aria-labelledby="next"><h2 id="next">What&#39;s next</h2><ul class="next">{upcoming}</ul></section>' if upcoming else ""}
  {f'<section class="card" aria-labelledby="decided"><h2 id="decided">Recently decided</h2><ul class="decisions">{decisions}</ul></section>' if decisions else ""}
  <section class="card" aria-labelledby="crew-h"><h2 id="crew-h">The crew</h2><ul class="crew">{crew}</ul></section>
</main>
<footer>
  <p>A view-only snapshot of progress{f" through {e(snapshot['progressAsOf'])}" if snapshot["progressAsOf"] else ""}. Updated {e(snapshot["generatedAt"])}.</p>
  <p class="tag">Create XP · Make technology an experience.</p>
</footer>
</body>
</html>
"""
    leak_check(page)
    return page


MANIFEST = {
    "name": "MycoQuest: UnderGrowth · progress", "short_name": "MycoQuest",
    "description": "Follow the development of MycoQuest: UnderGrowth by Create XP.",
    "start_url": "./", "scope": "./", "display": "standalone",
    "background_color": "#070b18", "theme_color": "#070b18",
    "icons": [
        {"src": "icons/cxp-app-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
        {"src": "icons/cxp-app-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
        {"src": "icons/cxp-app-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
    ],
}


def write_site(snapshot, out):
    out = Path(out)
    page = render(snapshot)
    (out / "icons").mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(page, encoding="utf-8")
    (out / "manifest.webmanifest").write_text(json.dumps(MANIFEST, indent=2) + "\n", encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    shutil.copyfile(BRAND / "cxp-mark.webp", out / "mark.webp")
    for name in ("cxp-app-192.png", "cxp-app-512.png", "cxp-app-maskable-512.png"):
        shutil.copyfile(BRAND / name, out / "icons" / name)
    return out / "index.html"


STYLE = """
:root{--bg:#070b18;--panel:#0e1530;--line:#22305e;--ink:#e9eefc;--dim:#9aa7cc;--cyan:#2ee6f0;--violet:#a35cff;--orange:#ff7a3d;--green:#3fd6a4}
*{box-sizing:border-box}html{background:var(--bg)}
body{margin:0;color:var(--ink);font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
background:radial-gradient(120% 60% at 50% -10%,#1a2456 0%,rgba(7,11,24,0) 60%),var(--bg);overflow-wrap:break-word}
.hero{text-align:center;padding:28px 18px 8px;max-width:760px;margin:0 auto}
.mark{width:min(78vw,340px);height:auto;filter:drop-shadow(0 0 22px rgba(46,230,240,.35))}
.studio{margin:6px 0 0;font:700 12px/1 ui-monospace,Consolas,monospace;letter-spacing:.22em;color:var(--cyan)}
h1{margin:10px 0 4px;font-size:clamp(28px,7vw,44px);line-height:1.1;letter-spacing:-.01em}
.motto{margin:0 0 12px;font-weight:800;letter-spacing:.14em;font-size:14px;
background:linear-gradient(90deg,var(--cyan),var(--violet) 55%,var(--orange));-webkit-background-clip:text;background-clip:text;color:transparent}
.premise{color:var(--dim);margin:0 auto;max-width:620px}
main{max-width:760px;margin:0 auto;padding:12px 14px 24px;display:grid;gap:14px}
.card{background:linear-gradient(180deg,rgba(20,30,66,.85),rgba(12,18,42,.85));border:1px solid var(--line);border-radius:18px;padding:18px 18px 16px;
box-shadow:0 10px 30px rgba(0,0,0,.35),inset 0 1px 0 rgba(255,255,255,.04)}
h2{margin:0 0 12px;font-size:18px;display:flex;align-items:center;gap:10px}
h2::before{content:"";width:4px;height:18px;border-radius:2px;background:linear-gradient(var(--cyan),var(--violet))}
h3{margin:2px 0 6px;font-size:17px}
.label{margin:0;font:600 11px/1.4 ui-monospace,Consolas,monospace;letter-spacing:.14em;text-transform:uppercase;color:var(--dim)}
.big{margin:2px 0 14px;font-size:22px;font-weight:800}
.now{border-color:rgba(46,230,240,.45);box-shadow:0 0 0 1px rgba(46,230,240,.15),0 12px 36px rgba(46,230,240,.12)}
.build{border-top:1px solid var(--line);padding-top:12px}.build p{margin:0 0 8px;color:#cfd7f2}
.tests{font-size:13px;color:var(--green)!important}
ol,ul{list-style:none;margin:0;padding:0}
.steps li{display:grid;grid-template-columns:18px 1fr;gap:2px 10px;padding:8px 0;border-bottom:1px dashed rgba(34,48,94,.8)}
.steps li:last-child{border-bottom:0}.steps .dot{grid-row:span 2;margin-top:6px;width:12px;height:12px;border-radius:50%;border:2px solid var(--dim)}
.steps b{color:var(--dim);font-weight:700;margin-right:4px}.steps em{grid-column:2;font-style:normal;font-size:12px;color:var(--dim)}
.s-done .dot{background:var(--green);border-color:var(--green)}.s-done em{color:var(--green)}
.s-active .dot{background:var(--cyan);border-color:var(--cyan);box-shadow:0 0 10px var(--cyan)}.s-active em{color:var(--cyan)}
.s-next .dot{border-color:var(--violet)}.s-next em{color:#c9a6ff}
.timeline li{position:relative;padding:0 0 14px 18px;border-left:2px solid var(--line);margin-left:6px}
.timeline li::before{content:"";position:absolute;left:-7px;top:4px;width:12px;height:12px;border-radius:50%;background:var(--panel);border:2px solid var(--violet)}
.timeline li.now::before{border-color:var(--cyan);box-shadow:0 0 10px var(--cyan)}
.timeline time,.decisions time{font:600 12px ui-monospace,Consolas,monospace;color:var(--dim);margin-right:8px}
.kind{font:700 10px ui-monospace,Consolas,monospace;letter-spacing:.12em;text-transform:uppercase;color:var(--orange)}
.timeline h3{font-size:15px;margin:4px 0}.timeline p{margin:0;color:#c3cbe6;font-size:14px}
.next li,.decisions li{padding:8px 0;border-bottom:1px dashed rgba(34,48,94,.8)}.next li:last-child,.decisions li:last-child{border-bottom:0}
.next b{color:#c9a6ff;margin-right:6px}
.crew{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px}
.crew li{border:1px solid var(--line);border-radius:12px;padding:10px 12px;background:rgba(7,11,24,.5)}
.crew b{display:block}.crew span{font-size:13px;color:var(--dim)}
footer{text-align:center;color:var(--dim);font-size:13px;padding:8px 16px 36px}
footer .tag{font-weight:700;color:#c3cbe6}
@media (prefers-reduced-motion:no-preference){.mark{animation:glow 4s ease-in-out infinite}@keyframes glow{50%{filter:drop-shadow(0 0 30px rgba(163,92,255,.45))}}}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", required=True, type=Path, help="the MycoQuest command-center folder (its data/ files)")
    parser.add_argument("--hub-db", type=Path, help="a Create XP Hub database, read only, for the crew roles")
    parser.add_argument("--out", required=True, type=Path, help="folder to write the page into")
    args = parser.parse_args()
    page = write_site(build_snapshot(args.source, args.hub_db), args.out)
    print(f"Friends page written: {page}")


if __name__ == "__main__":
    main()
