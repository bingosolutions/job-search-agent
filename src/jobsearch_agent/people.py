"""Find the recruiter and hiring manager for a role from web-search results, and keep who was found in people.csv.

The engine never searches the web itself. The routine runs `queries()` with Claude's own web search and passes the
result titles and links to `add_results()`. A search result has no date, so a person found this way is never fresh
enough for email_check.py: only a dated sighting of them at the company (`confirm`) is.

people.csv in the user's data dir keeps everyone found, so the routine reuses them before searching again.
"""
from __future__ import annotations

import datetime as dt
import re

from .outreach import _person, off_limits, read_rows, write_rows
from .tracker import norm_company

PEOPLE_COLUMNS = ["company", "person", "title", "kind", "link", "found", "confirmed", "status", "notes"]
# status is found (from search only), confirmed (seen at the company on a dated source), left (no longer there)
# or bounced (an email to them bounced, so their address is never tried again).
FRESH_DAYS = 365
RECRUITER = re.compile(r"recruit|talent|sourcer|people partner|hiring", re.I)
MANAGER = re.compile(r"\bhead of\b|\bdirector\b|\bvp\b|vice president|\bmanager\b|\blead\b|\bchief\b|\bc[a-z]o\b", re.I)
PROFILE = re.compile(r"^https?://([a-z]{2,3}\.)?(www\.)?linkedin\.com/in/[^/?#]+", re.I)


def queries(company: str, team: str = "") -> dict[str, list[str]]:
    """The web searches that find a company's recruiters and the head of the role's team."""
    c = company.replace('"', "")
    lead = '("head of" OR director OR "engineering manager" OR manager OR lead)'
    manager = [f'site:linkedin.com/in "{c}" "{team.replace(chr(34), "")}" {lead}'] if team else []
    return {"recruiter": [f'site:linkedin.com/in "{c}" (recruiter OR "talent acquisition" OR "talent partner")'],
            "manager": manager + [f'site:linkedin.com/in "{c}" ("head of" OR director OR "vp")']}


def parse_title(text: str) -> tuple[str, str, str] | None:
    """Name, title and company from a result title such as "Name - Title - Company | LinkedIn"."""
    t = re.sub(r"\s*[|–—-]\s*LinkedIn\s*$", "", text.strip(), flags=re.I)
    parts = [p.strip() for p in re.split(r"\s+[-–—|]\s+", t) if p.strip()]
    if len(parts) < 2:
        return None
    name, rest = parts[0], parts[1:]
    if len(rest) >= 2:
        return name, " - ".join(rest[:-1]), rest[-1]
    m = re.match(r"(.+?)\s+(?:at|@)\s+(.+)$", rest[0], re.I)
    return (name, m.group(1).strip(), m.group(2).strip()) if m else (name, "", rest[0])


def parse_result(res: dict) -> tuple[str, str, str] | None:
    """Name, title and company from a search result: its name, job and company fields, else its title.

    Some search tools title a profile result with the name only and show the job in the result text, so the routine
    copies the job and company from there.
    """
    if res.get("company"):
        name, job, company = (str(res.get(k) or "").strip() for k in ("name", "job", "company"))
        return (name, job, company) if name else None
    return parse_title(str(res.get("title") or ""))


def same_company(found: str, company: str) -> bool:
    """Exact after dropping suffixes such as Inc: "Acme Rockets" is another company, and its domain would bounce."""
    a = norm_company(found)
    return bool(a) and a == norm_company(company)


def kind_of(title: str) -> str | None:
    if RECRUITER.search(title):
        return "recruiter"
    return "manager" if MANAGER.search(title) else None


def _link(url: str) -> str | None:
    m = PROFILE.match((url or "").strip())
    return re.sub(r"^https?://([a-z]{2,3}\.)?(www\.)?", "https://www.", m.group(0).lower()) if m else None


def add_results(rows: list[dict], prof: dict, company: str, results: list[dict],
                today: dt.date | None = None) -> list[dict]:
    """Keep the results that are a recruiter or manager at the company and not off limits. Returns the new rows."""
    day = (today or dt.date.today()).isoformat()
    known = {r["link"] for r in rows}
    new = []
    for res in results:
        link, parsed = _link(res.get("url", "")), parse_result(res)
        if not link or not parsed or link in known:
            continue
        name, title, found_at = parsed
        kind = kind_of(title)
        if not kind or not same_company(found_at, company) or off_limits(prof, company, name):
            continue
        row = {"company": company, "person": name, "title": title, "kind": kind, "link": link, "found": day,
               "confirmed": "", "status": "found", "notes": ""}
        rows.append(row)
        new.append(row)
        known.add(link)
    return new


def _find(rows: list[dict], link: str) -> dict:
    key = _link(link) or link
    for r in rows:
        if r["link"] == key:
            return r
    raise ValueError(f"No one with the link {link} in people.csv")


def confirm(rows: list[dict], link: str, today: dt.date | None = None) -> dict:
    """Record a dated sighting of the person at the company, such as their profile showing it as current."""
    r = _find(rows, link)
    if r["status"] in ("left", "bounced"):
        raise ValueError(f"{r['person']} is marked {r['status']}")
    r.update(confirmed=(today or dt.date.today()).isoformat(), status="confirmed")
    return r


def mark(rows: list[dict], link: str, status: str, note: str = "") -> dict:
    if status not in ("left", "bounced"):
        raise ValueError("status must be left or bounced")
    r = _find(rows, link)
    r["status"] = status
    r["notes"] = "; ".join(x for x in (r["notes"], note) if x)
    return r


def fresh(row: dict, today: dt.date | None = None) -> bool:
    """True only for a person seen at the company on a dated source in the last FRESH_DAYS."""
    if row["status"] != "confirmed" or not row["confirmed"]:
        return False
    return ((today or dt.date.today()) - dt.date.fromisoformat(row["confirmed"])).days <= FRESH_DAYS


def listing(rows: list[dict], company: str, kind: str | None = None, today: dt.date | None = None) -> list[dict]:
    """The company's people who may be contacted, confirmed first, each with whether email may use them."""
    c = norm_company(company)
    out = [{**r, "fresh": fresh(r, today)} for r in rows
           if norm_company(r["company"]) == c and r["status"] in ("found", "confirmed") and (not kind or r["kind"] == kind)]
    return sorted(out, key=lambda r: (not r["fresh"], r["kind"], r["person"]))


def gone(rows: list[dict]) -> set[tuple[str, str]]:
    """(person, company) pairs no longer at the company, so no nudge goes to them."""
    return {(_person(r["person"]), norm_company(r["company"])) for r in rows if r["status"] == "left"}


# ---------------- morning-routine text ----------------

def find_team(jsa: str, recruiter_first: bool = False) -> str:
    """Step 8's way to find who to contact: the posting, then people.csv, then web search, then LinkedIn."""
    if recruiter_first:
        return f"""Take the first of these that turns up: (1) the job poster or anyone under "Meet the hiring team" on the
   posting; (2) a recruiter, talent acquisition partner or sourcer at the company, best of all one who hires for the
   role's team: `{jsa} people list --company "<Company>" --kind recruiter`, and if it is empty run `{jsa} people
   queries --company "<Company>" --team "<the role's team or department from the posting>"`, run each query with
   your own web search (never a LinkedIn page), and pass the linkedin.com/in results to `{jsa} people add --company
   "<Company>"` as a JSON list of {{"title", "url"}}, or of {{"name", "job", "company", "url"}} copied word for word
   from the result text when the title is only a name (leave out a result whose text doesn't show both job and
   company); then, only if there is still no recruiter, one light LinkedIn people search; (3) at a small company
   (about 50 people or fewer) with no recruiter, the role's direct manager or the founder. Never a vice president,
   C-level or other senior executive at a larger company: if no one else is found, log "no contact found <date>" in
   outreach.csv notes for that role and go on.
   Connect from the posting's hiring-team card or the people-search row (Connect, then Add a note) without opening
   the profile wherever the button is there; a profile you open is one profile visit. If an opened profile's current
   position is not at the company, run `{jsa} people mark-left <link>` if they are in the list, and pick the next. If
   it is, record anyone who came from the posting or a LinkedIn search with `{jsa} people add --company "<Company>"`
   and [{{"name", "job", "company", "url"}}] copied from the profile, then run `{jsa} people confirm <link>` if
   `people add` or `people list` shows them."""
    return f"""Look at "Meet the hiring team" on the posting first. Otherwise run `{jsa} people list --company
   "<Company>"`. If it has no recruiter or no manager, run `{jsa} people queries --company "<Company>" --team "<the
   role's team or department from the posting>"`, run each query with your own web search (never a LinkedIn page),
   and pass the linkedin.com/in results to `{jsa} people add --company "<Company>"` as a JSON list of {{"title",
   "url"}}, or of {{"name", "job", "company", "url"}} copied word for word from the result text when the title is
   only a name (leave out a result whose text doesn't show both job and company). It keeps
   only recruiters and managers at that exact company and never anyone off limits. Pick one of each from what it
   prints, a manager only if their title fits the role's team. Only if there is none, a light LinkedIn people search. Open each picked person's profile (one
   profile visit). If its current position is not at the company, run `{jsa} people mark-left <link>` if they are in
   the list, and pick the next. If it is, and they came from the posting or a LinkedIn search, first record them:
   `{jsa} people add --company "<Company>"` with [{{"name", "job", "company", "url"}}] copied from the
   profile. Then, if `people add` or `people list` shows them, run `{jsa} people confirm <link>`."""


# ---------------- CLI ----------------

def _rows(args):
    from .safety import _user_dir
    d = _user_dir(args)
    return d / "people.csv", read_rows(d / "people.csv")


def _results(where: str) -> list[dict]:
    import json
    import sys
    with (sys.stdin if where == "-" else open(where, encoding="utf-8")) as src:
        results = json.load(src)
    if not isinstance(results, list) or not all(isinstance(r, dict) for r in results):
        raise ValueError("--results must be a JSON list of search-result objects")
    return results


def cmd_people(args):
    import json

    from . import paths, profile as P
    from .safety import _print
    if args.action in ("queries", "add", "list") and not args.company:
        raise SystemExit(f"people {args.action} needs --company")
    if args.action in ("confirm", "mark-left", "mark-bounced") and not args.link:
        raise SystemExit(f"people {args.action} needs a profile link")
    if args.action == "queries":
        _print(queries(args.company, args.team or "")); return
    path, rows = _rows(args)
    try:
        if args.action == "add":
            results = _results(args.results)
            prof = P.load(paths.profile_path(paths.resolve_user(args.user)))
            add_results(rows, prof, args.company, results)
            out = listing(rows, args.company)
        elif args.action == "list":
            out = listing(rows, args.company, args.kind)
        elif args.action == "confirm":
            out = confirm(rows, args.link)
        else:
            out = mark(rows, args.link, args.action.replace("mark-", ""), args.note or "")
    except (ValueError, OSError, json.JSONDecodeError) as e:
        raise SystemExit(str(e))
    write_rows(path, PEOPLE_COLUMNS, rows)
    _print(out)


def add_commands(add) -> None:
    s = add("people", help="find the recruiter and hiring manager from web-search results")
    s.add_argument("action", choices=["queries", "add", "list", "confirm", "mark-left", "mark-bounced"])
    s.add_argument("link", nargs="?", help="LinkedIn profile link (confirm, mark-left, mark-bounced)")
    s.add_argument("--company")
    s.add_argument("--team", help="the role's team or department, for the manager search")
    s.add_argument("--results", default="-", help='JSON list of {"title", "url"} or {"name", "job", "company", "url"} search results; - for stdin')
    s.add_argument("--kind", choices=["recruiter", "manager"])
    s.add_argument("--note")
    s.set_defaults(fn=cmd_people)
