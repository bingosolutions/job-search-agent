"""Find the recruiter and hiring manager for a role from web-search results, without visiting LinkedIn.

The engine never searches the web itself. The routine runs `queries()` with Claude's own web search and passes the
result titles and links to `add_results()`. A search result has no date, so a person found this way is never fresh
enough for email_check.py: only a dated sighting of them at the company (`confirm`) is.

people.csv in the user's data dir keeps everyone found, so a company is searched at most once in SEARCH_DAYS.
"""
from __future__ import annotations

import datetime as dt
import re

from .outreach import _person, off_limits, read_rows, write_rows
from .tracker import norm_company

PEOPLE_COLUMNS = ["company", "person", "title", "kind", "link", "found", "confirmed", "status", "notes"]
# status is found (from search only), confirmed (seen at the company on a dated source), left (no longer there)
# or bounced (an email to them bounced, so their address is never tried again).
SEARCH_DAYS = 30
FRESH_DAYS = 365
RECRUITER = re.compile(r"recruit|talent|sourcer|people partner|hiring", re.I)
MANAGER = re.compile(r"\bhead of\b|\bdirector\b|\bvp\b|vice president|\bmanager\b|\blead\b|\bchief\b|\bc[a-z]o\b", re.I)
PROFILE = re.compile(r"^https?://([a-z]{2,3}\.)?(www\.)?linkedin\.com/in/[^/?#]+", re.I)


def queries(company: str, team: str = "", person: str = "") -> dict[str, list[str]]:
    """The web searches that find a company's recruiters and the head of the role's team, or one person's profile.

    The person search names the company too: a profile still lists a past employer, so it finds people who left.
    """
    c = company.replace('"', "")
    if person:
        return {"person": [f'site:linkedin.com/in "{person.replace(chr(34), "")}" "{c}"']}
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


def searched_recently(rows: list[dict], company: str, today: dt.date | None = None) -> bool:
    """Whether the company was searched in the last SEARCH_DAYS, so its people can be reused."""
    day = today or dt.date.today()
    c = norm_company(company)
    # Rows `check` added have no kind: they came from a search for one name, not for the company's team.
    return any(norm_company(r["company"]) == c and r["kind"] and r["found"]
               and (day - dt.date.fromisoformat(r["found"])).days < SEARCH_DAYS for r in rows)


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


def check(rows: list[dict], company: str, person: str, results: list[dict], today: dt.date | None = None) -> str:
    """Whether a person still works at the company, from a web search for their name: there, left or unknown.

    A result counts as them by their saved profile link, or, with no saved link, by name when exactly one result has
    that name, since common names match strangers. Left marks them left in people.csv (adding them if missing), so no
    nudge follows; a row already left or bounced stays as it is.
    """
    c, p = norm_company(company), _person(person)
    known = next((r for r in rows if norm_company(r["company"]) == c and _person(r["person"]) == p), None)
    hits = [(_link(x.get("url", "")), parse_result(x)) for x in results]
    hits = [(link, parsed) for link, parsed in hits if link and parsed]
    if known and known["link"]:  # a same-named profile at another link is a stranger, not a job change
        mine = [h for h in hits if h[0] == known["link"]]
    else:
        named = [h for h in hits if _person(h[1][0]) == p]
        mine = named if len(named) == 1 else []
    if not mine:
        return "unknown"
    link, (_, title, found_at) = mine[0]
    if same_company(found_at, company):
        return "there"
    if not title:  # "Name - Recruiter" reads like "Name - Company", so only a titled result can say they moved
        return "unknown"
    if known and known["status"] not in ("left", "bounced"):
        known.update(status="left", notes="; ".join(x for x in (known["notes"], f"now {title} at {found_at}") if x))
    elif not known:
        rows.append({"company": company, "person": person, "title": "", "kind": "", "link": link,
                     "found": (today or dt.date.today()).isoformat(), "confirmed": "", "status": "left",
                     "notes": f"now {title} at {found_at}"})
    return "left"


# ---------------- morning-routine text ----------------

def find_team(jsa: str) -> str:
    """Step 8's way to find the two people: the posting, then people.csv, then web search, then LinkedIn."""
    return f"""Look at "Meet the hiring team" on the posting first. Otherwise run `{jsa} people list --company
   "<Company>"`. If it has no recruiter or no manager, run `{jsa} people queries --company "<Company>" --team "<the
   role's team or department from the posting>"`, run each query with your own web search (never a LinkedIn page),
   and pass the linkedin.com/in results to `{jsa} people add --company "<Company>"` as a JSON list of {{"title",
   "url"}}, or of {{"name", "job", "company", "url"}} copied word for word from the result text when the title is
   only a name (leave out a result whose text doesn't show both job and company). It keeps
   only recruiters and managers at that exact company and never anyone off limits. Pick one of each from what it
   prints, a manager only if their title fits the role's team; if none fits, run the team query again and pass it
   with `--force`. Only if there is still none, a light LinkedIn people search. For each person picked from that list, open their
   profile (one profile visit). If its current position is at the company, run `{jsa} people confirm <link>`; if not,
   `{jsa} people mark-left <link>` and pick the next."""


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
    if args.action in ("queries", "add", "list", "check") and not args.company:
        raise SystemExit(f"people {args.action} needs --company")
    if args.action in ("confirm", "mark-left", "mark-bounced") and not args.link:
        raise SystemExit(f"people {args.action} needs a profile link")
    if args.action == "check" and not args.person:
        raise SystemExit("people check needs --person")
    if args.action == "queries":
        _print(queries(args.company, args.team or "", args.person or "")); return
    path, rows = _rows(args)
    try:
        if args.action == "add":
            if searched_recently(rows, args.company) and not args.force:
                _print({"searched_recently": True, "people": listing(rows, args.company)}); return
            results = _results(args.results)
            prof = P.load(paths.profile_path(paths.resolve_user(args.user)))
            add_results(rows, prof, args.company, results)
            out = listing(rows, args.company)
        elif args.action == "check":
            status = check(rows, args.company, args.person, _results(args.results))
            out = {"person": args.person, "company": args.company, "status": status}
        elif args.action == "list":
            out = listing(rows, args.company, args.kind)
        elif args.action == "confirm":
            out = confirm(rows, args.link)
        else:
            out = mark(rows, args.link, args.action.replace("mark-", ""), args.note or "")
    except (ValueError, OSError, json.JSONDecodeError) as e:
        raise SystemExit(str(e))
    if not args.dry_run:
        write_rows(path, PEOPLE_COLUMNS, rows)
    _print(out)


def add_commands(add) -> None:
    s = add("people", help="find the recruiter and hiring manager from web-search results")
    s.add_argument("action", choices=["queries", "add", "list", "check", "confirm", "mark-left", "mark-bounced"])
    s.add_argument("link", nargs="?", help="LinkedIn profile link (confirm, mark-left, mark-bounced)")
    s.add_argument("--company")
    s.add_argument("--team", help="the role's team or department, for the manager search")
    s.add_argument("--person", help="a person's name (queries, check)")
    s.add_argument("--results", default="-", help='JSON list of {"title", "url"} or {"name", "job", "company", "url"} search results; - for stdin')
    s.add_argument("--kind", choices=["recruiter", "manager"])
    s.add_argument("--force", action="store_true", help="add results even if the company was searched recently")
    s.add_argument("--note")
    s.add_argument("--dry-run", action="store_true", help="print the result and save nothing")
    s.set_defaults(fn=cmd_people)
