"""Local pages and the phone summary: the pipeline page, the open-questions form, and the morning notification text.

Pages are single self-contained HTML files in the user's data dir: inline CSS and JS, no external requests
(a Content-Security-Policy blocks them), every value escaped, because postings and emails are untrusted text.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import os
import re
from html import escape
from pathlib import Path

from .tracker import STATUSES, norm_company, norm_title

NEEDS_SECTIONS = ("Needs your reply", "Needs you first")
SECTION = re.compile(r"^\s*(#{1,6}\s+|\*\*)(?P<title>[^*#]+?)(\*\*)?:?\s*$")
BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?P<text>.+)$")
NONE_TEXT = re.compile(r"^(none|nothing|n/a)( (yet|today))?[.!]?$", re.I)
SUBMITTED = ("applied", "interviewing", "offer", "accepted")
YES, NO = ("interviewing", "offer"), ("closed",)


def _was_sent(o: dict) -> bool:
    return o.get("status", "").lower().startswith(("sent", "repl"))


def _replied(o: dict) -> bool:
    return o.get("status", "").lower().startswith("repl")

CSP = ("default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
       "form-action 'none'; base-uri 'none'")
CSS = """
:root{color-scheme:light dark;--bg:#f7f7f5;--card:#fff;--fg:#1d1d1f;--mute:#6b6b70;--line:#e3e3e0;--accent:#2f6fde;--warn:#b25b00}
@media (prefers-color-scheme:dark){:root{--bg:#141416;--card:#1e1e22;--fg:#ececef;--mute:#9a9aa2;--line:#2e2e34;--accent:#7aa7ff;--warn:#f0a45a}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
main{max-width:1080px;margin:0 auto;padding:24px 16px 48px}h1{font-size:22px;margin:0 0 4px}h2{font-size:17px;margin:28px 0 8px}
.mute{color:var(--mute)}.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin:10px 0}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px;margin:16px 0}
.tile{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px}.tile b{display:block;font-size:26px}
.tile.warn b{color:var(--warn)}table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top}th{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--mute)}
tr:last-child td{border-bottom:0}a{color:var(--accent)}ul{margin:6px 0;padding-left:20px}
input[type=search],textarea{width:100%;padding:8px 10px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--fg);font:inherit}
label.opt{display:block;margin:4px 0}button{font:inherit;padding:9px 16px;border:0;border-radius:8px;background:var(--accent);color:#fff;cursor:pointer}
@media (max-width:640px){td,th{padding:6px}.hide-sm{display:none}}
"""


def _page(title: str, body: str, script: str = "") -> str:
    return (f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
            f'<meta http-equiv="Content-Security-Policy" content="{CSP}">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer">'
            f"<title>{escape(title)}</title><style>{CSS}</style></head><body><main>{body}</main>"
            + (f"<script>{script}</script>" if script else "") + "</body></html>\n")


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)
    return path


def _link(url: str) -> str:
    url = (url or "").strip()
    if not re.match(r"^https?://", url, re.I):
        return escape(url)
    return f'<a href="{escape(url)}" target="_blank" rel="noopener noreferrer">open</a>'


# ---------------- inputs ----------------

def read_outreach(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [{k.strip().lower(): (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(f)]


def latest_report(reports_dir: Path) -> tuple[Path | None, str]:
    found = sorted(reports_dir.glob("*-morning.md")) if reports_dir.is_dir() else []
    return (found[-1], found[-1].read_text(encoding="utf-8")) if found else (None, "")


def report_sections(text: str) -> dict[str, list[str]]:
    """Bullets under each named heading of a morning report, without markdown emphasis ("none" bullets dropped)."""
    out, current = {t: [] for t in NEEDS_SECTIONS}, None
    for line in text.splitlines():
        m = SECTION.match(line)
        if m:
            name = m["title"].strip().strip('"')
            current = next((t for t in NEEDS_SECTIONS if name.lower().startswith(t.lower())), None)
            continue
        b = BULLET.match(line)
        if current and b and not NONE_TEXT.match(b["text"].strip()):
            out[current].append(re.sub(r"\*\*|__|`", "", b["text"]).strip())
    return out


def _report_date(path: Path | None) -> str:
    return path.name[:10] if path else ""


# ---------------- summary (F2) ----------------

def day_summary(rows: list[dict], report_path: Path | None, report_text: str, open_questions: int,
                today: dt.date | None = None) -> dict:
    today_s = (today or dt.date.today()).isoformat()
    changed_today = [r for r in rows if (r.get("status_date") or "")[:10] == today_s]
    needs = report_sections(report_text) if _report_date(report_path) == today_s else {t: [] for t in NEEDS_SECTIONS}
    return {
        "date": today_s,
        "submitted": sum(1 for r in changed_today if r.get("status") == "applied"),
        "replies_yes": sum(1 for r in changed_today if r.get("status") in YES),
        "replies_no": sum(1 for r in changed_today if r.get("status") in NO),
        "needs_reply": needs["Needs your reply"],
        "needs_you_first": needs["Needs you first"],
        "open_questions": open_questions,
    }


def short_text(s: dict, notify: str) -> str:
    """One notification line, or "" when automation.notify says to stay silent."""
    replies = s["replies_yes"] + s["replies_no"]
    needs = len(s["needs_reply"]) + len(s["needs_you_first"]) + s["open_questions"]
    if notify == "never" or (notify == "only_on_change" and not (s["submitted"] or replies or needs)):
        return ""
    day = dt.date.fromisoformat(s["date"])
    yes = f" ({s['replies_yes']} yes)" if s["replies_yes"] else ""
    text = (f"Job search {day:%b} {day.day}: {s['submitted']} submitted, {replies} "
            f"{'reply' if replies == 1 else 'replies'}{yes}, {needs} need you.")
    top = (s["needs_reply"] or s["needs_you_first"] or [""])[0]
    if top:
        text += f" First: {top}"
    return text if len(text) <= 200 else text[:197].rstrip() + "..."


# ---------------- pipeline page (F1) ----------------

def _outreach_for(row: dict, outreach: list[dict]) -> list[dict]:
    key = (norm_company(row.get("company")), norm_title(row.get("role")))
    return [o for o in outreach if (norm_company(o.get("company")), norm_title(o.get("role"))) == key]


def pipeline_html(name: str, rows: list[dict], outreach: list[dict], report_path: Path | None, report_text: str,
                  open_questions: int, now: dt.datetime | None = None) -> str:
    now = now or dt.datetime.now()
    needs = report_sections(report_text)
    sent = [o for o in outreach if _was_sent(o)]
    replies = [o for o in outreach if _replied(o)]
    waiting = [r for r in rows if r.get("status") in ("needs-user", "ready-to-submit")]
    tiles = [("Tracked", len(rows), False), ("Submitted", sum(r.get("status") in SUBMITTED for r in rows), False),
             ("Interviewing / offer", sum(r.get("status") in YES for r in rows), False),
             ("Outreach sent", len(sent), False), ("Replies", len(replies), False),
             ("Needs you", sum(map(len, needs.values())) + len(waiting) + open_questions, True)]
    source = f" from the {escape(_report_date(report_path))} morning report" if report_path else ""
    body = [f"<h1>Job search: {escape(name)}</h1>",
            f'<p class="mute">Private local page. Updated {now:%Y-%m-%d %H:%M}{source}.</p>',
            '<div class="tiles">' + "".join(
                f'<div class="tile{" warn" if warn and n else ""}"><b>{n}</b><span class="mute">{escape(label)}</span></div>'
                for label, n, warn in tiles) + "</div>"]

    body.append("<h2>Needs you</h2>")
    items = [f"<li><b>{escape(t)}:</b> {escape(i)}</li>" for t, lst in needs.items() for i in lst]
    items += [f"<li><b>{escape(r.get('status', ''))}:</b> {escape(r.get('company', ''))}, {escape(r.get('role', ''))}"
              + (f" ({escape(r['next_action'])})" if r.get("next_action") else "") + "</li>" for r in waiting]
    if open_questions:
        items.append(f'<li><b>Questions:</b> {open_questions} open. Answer them on '
                     f'<a href="questions.html">questions.html</a> (run <code>jsa questions page</code> to refresh it).</li>')
    body.append(f'<div class="card"><ul>{"".join(items)}</ul></div>' if items
                else '<div class="card mute">Nothing needs you right now.</div>')

    body.append('<h2>Roles by status</h2><input type="search" id="q" placeholder="Filter by company or role" aria-label="Filter">')
    order = STATUSES + sorted({r.get("status", "") for r in rows} - set(STATUSES))
    for status in order:
        group = sorted((r for r in rows if r.get("status", "") == status),
                       key=lambda r: r.get("status_date") or r.get("date_found") or "", reverse=True)
        if not group:
            continue
        trs = []
        for r in group:
            mine = _outreach_for(r, outreach)
            people = "".join(f"<li>{escape(o.get('person', ''))} ({escape(o.get('channel', ''))}, "
                             f"{escape(o.get('status', ''))})</li>" for o in mine)
            n_sent, n_repl = sum(map(_was_sent, mine)), sum(map(_replied, mine))
            trs.append(f'<tr data-k="{escape((r.get("company", "") + " " + r.get("role", "")).lower())}">'
                       f"<td>{escape(r.get('company', ''))}</td><td>{escape(r.get('role', ''))}</td>"
                       f'<td class="hide-sm">{escape(r.get("status_date") or r.get("date_found") or "")}</td>'
                       f"<td>{_link(r.get('url', ''))}</td>"
                       f"<td>{n_sent} sent{'<ul>' + people + '</ul>' if people else ''}</td><td>{n_repl}</td></tr>")
        body.append(f'<section><h2 class="grp">{escape(status or "no status")} <span class="mute">({len(group)})</span></h2>'
                    "<table><thead><tr><th>Company</th><th>Role</th><th class=\"hide-sm\">Date</th><th>Link</th>"
                    f"<th>Outreach</th><th>Replies</th></tr></thead><tbody>{''.join(trs)}</tbody></table></section>")
    if not rows:
        body.append('<div class="card mute">No roles tracked yet.</div>')
    script = ("document.getElementById('q').addEventListener('input',function(e){var v=e.target.value.toLowerCase();"
              "document.querySelectorAll('tr[data-k]').forEach(function(tr){tr.style.display="
              "tr.dataset.k.indexOf(v)<0?'none':''});document.querySelectorAll('section').forEach(function(s){"
              "s.style.display=s.querySelector('tr[data-k]:not([style*=none])')?'':'none'})})")
    return _page(f"Job search: {name}", "".join(body), script)


# ---------------- open questions (F3) ----------------

class Questions:
    """Form questions the morning routine could not answer: <data>/questions.json."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.items: list[dict] = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else []

    def save(self) -> None:
        write(self.path, json.dumps(self.items, indent=2, ensure_ascii=False) + "\n")

    def open(self) -> list[dict]:
        return [q for q in self.items if q["status"] == "open"]

    def add(self, role: str, question: str, options: list[str] | None = None) -> tuple[dict, bool]:
        """Record a question; the same open question for the same role is not added twice."""
        role, question = " ".join(role.split()), " ".join(question.split())
        if not role or not question:
            raise ValueError("questions add needs a role and a question")
        qid = hashlib.sha1(f"{role.lower()}|{question.lower()}".encode()).hexdigest()[:10]
        for q in self.items:
            if q["id"] == qid and q["status"] == "open":
                return q, False
        item = {"id": qid, "role": role, "question": question,
                "options": [o.strip() for o in options or [] if o.strip()],
                "added": dt.date.today().isoformat(), "status": "open"}
        self.items.append(item)
        return item, True

    def import_answers(self, answers: dict, answers_md: Path) -> list[dict]:
        """Append answered open questions to answers.md and mark them answered. Returns the ones imported."""
        today = dt.date.today().isoformat()
        done = []
        for q in self.open():
            a = answers.get(q["id"])
            if not isinstance(a, str) or not a.strip():
                continue
            q.update(status="answered", answer=a.strip(), answered=today)
            done.append(q)
        if done:
            answers_md.parent.mkdir(parents=True, exist_ok=True)
            new = not answers_md.exists() or not answers_md.read_text(encoding="utf-8").strip()
            with open(answers_md, "a", encoding="utf-8") as f:
                if new:
                    f.write("# Answers\n")
                for q in done:
                    f.write(f"\n## {q['question']}\n{q['answer']}\n(Asked for {q['role']}; answered {today})\n")
        return done


def parse_answers_file(raw: str) -> dict:
    """The page's download: {"answers": [{"id", "answer", ...}]}. Returns {id: answer}."""
    data = json.loads(raw)
    items = data.get("answers") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise ValueError('Not an answers file: expected {"answers": [...]}')
    return {a["id"]: a.get("answer") for a in items if isinstance(a, dict) and isinstance(a.get("id"), str)}


def questions_html(open_qs: list[dict], today: dt.date | None = None) -> str:
    today = today or dt.date.today()
    cards = []
    for i, q in enumerate(open_qs):
        field = f"q{i}"
        if q.get("options"):
            inp = "".join(f'<label class="opt"><input type="radio" name="{field}" value="{escape(o)}"> {escape(o)}</label>'
                          for o in q["options"])
        else:
            inp = f'<textarea name="{field}" rows="3" aria-label="Answer"></textarea>'
        cards.append(f'<fieldset class="card" data-id="{escape(q["id"])}" data-field="{field}" style="border:1px solid var(--line)">'
                     f'<legend class="mute">{escape(q["role"])}</legend><p><b>{escape(q["question"])}</b></p>{inp}</fieldset>')
    if not cards:
        return _page("Open questions", '<h1>Open questions</h1><div class="card mute">No open questions.</div>')
    body = ("<h1>Open questions</h1>"
            f'<p class="mute">{len(cards)} question{"s" if len(cards) != 1 else ""} the morning run could not answer. '
            "Answer what you can, then download the answers and run "
            "<code>jsa questions import &lt;file&gt;</code>. Nothing leaves this computer.</p>"
            f'<form id="f">{"".join(cards)}<p><button type="submit">Download answers</button> '
            '<span id="msg" class="mute"></span></p></form>')
    script = ("document.getElementById('f').addEventListener('submit',function(e){e.preventDefault();var out=[];"
              "document.querySelectorAll('fieldset[data-id]').forEach(function(fs){var n=fs.dataset.field,v='';"
              "var r=fs.querySelector('input[name='+n+']:checked'),t=fs.querySelector('textarea');"
              "if(r)v=r.value;else if(t)v=t.value.trim();"
              "if(v)out.push({id:fs.dataset.id,question:fs.querySelector('b').textContent,answer:v})});"
              "var m=document.getElementById('msg');if(!out.length){m.textContent='Answer at least one question first.';return}"
              "var b=new Blob([JSON.stringify({answers:out},null,2)],{type:'application/json'});"
              "var a=document.createElement('a');a.href=URL.createObjectURL(b);"
              f"a.download='jsa-answers-{today.isoformat()}.json';document.body.appendChild(a);a.click();a.remove();"
              "m.textContent=out.length+' answer(s) downloaded.'})")
    return _page("Open questions", body, script)

