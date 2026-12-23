"""Interviews and offers: prep briefs, time slots from availability windows, offer comparison, salary cache.

Nothing here sends, books, accepts or negotiates. It writes files and prints text for the user or the agent;
the agent books an interview only as the morning routine's `interview_booking: auto` allows.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import re
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .evaluate import _rule_text, rule_matches
from .tracker import job_key, norm_company, norm_title, norm_url

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri"]
TODO = "_To research_"
SALARY_COLUMNS = ["title", "location", "low", "high", "period", "currency", "sources", "date"]
OFFER_COLUMNS = ["added", "company", "role", "base", "bonus", "equity", "benefits", "location", "arrangement",
                 "commute_minutes", "start_date", "deadline", "notes"]
SALARY_STALE_DAYS = 90
PAY_QUESTION = re.compile(r"salary|compensation|\bpay\b|wage", re.I)


# ---------------- shared helpers ----------------

def _read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [dict(r) for r in csv.DictReader(f)]


def _write_csv(path: Path, columns: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".csv.tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        w.writeheader()
        w.writerows({c: r.get(c, "") for c in columns} for r in rows)
    tmp.replace(path)


def _float(v) -> float | None:
    try:
        return float(str(v).replace(",", "").replace("$", "").strip())
    except (TypeError, ValueError):
        return None


def pay_band(prof: dict, location: str | None) -> tuple[float | None, float | None]:
    """The profile's (floor, target), using a location override when the location names one."""
    comp = prof["objectives"].get("compensation", {})
    floor, target = comp.get("base_min"), comp.get("base_target")
    for o in comp.get("location_overrides", []):
        if o["location"].lower() in (location or "").lower():
            return o.get("base_min", floor), o.get("base_target", target)
    return floor, target


def _money(v: float, comp: dict) -> str:
    return f"{v:,.0f} {comp.get('currency', 'USD')} per {comp.get('period', 'year')}"


def pay_answer(prof: dict, location: str | None) -> tuple[str | None, str]:
    """What to put in a pay field: an approved standard answer, else the target, never below the floor."""
    for a in prof.get("application", {}).get("standard_answers", []):
        if a.get("approved") and PAY_QUESTION.search(a["question"]):
            return a["answer"], f'approved standard answer to "{a["question"]}"'
    floor, target = pay_band(prof, location)
    values = [v for v in (floor, target) if v is not None]
    if not values:
        return None, "no floor, target or approved answer in the profile: leave it blank and ask"
    value = max(values)
    comp = prof["objectives"].get("compensation", {})
    return _money(value, comp), "profile target" if value == target else "profile floor"


# ---------------- E4: salary cache ----------------

def salary_path(user_dir: Path) -> Path:
    return user_dir / "salary.csv"


def _salary_key(title: str, location: str) -> tuple[str, str]:
    return norm_title(title), norm_title(location)


def salary_get(user_dir: Path, title: str, location: str, today: dt.date | None = None) -> dict | None:
    key = _salary_key(title, location)
    for r in _read_csv(salary_path(user_dir)):
        if _salary_key(r["title"], r["location"]) == key:
            try:
                age = ((today or dt.date.today()) - dt.date.fromisoformat(r["date"])).days
            except ValueError:
                age = None
            return {**r, "sources": r["sources"].split(), "age_days": age,
                    "stale": age is None or age > SALARY_STALE_DAYS}
    return None


def salary_set(user_dir: Path, title: str, location: str, low: float, high: float, sources: list[str],
               period: str = "year", currency: str = "USD", date: str | None = None) -> dict:
    if not sources:
        raise ValueError("Record at least one source URL for the range.")
    if low > high:
        raise ValueError("low must not be above high.")
    row = {"title": title, "location": location, "low": f"{low:g}", "high": f"{high:g}", "period": period,
           "currency": currency, "sources": " ".join(sources), "date": date or dt.date.today().isoformat()}
    path = salary_path(user_dir)
    rows = [r for r in _read_csv(path) if _salary_key(r["title"], r["location"]) != _salary_key(title, location)]
    _write_csv(path, SALARY_COLUMNS, rows + [row])
    return row


def salary_line(cached: dict | None) -> str:
    if not cached:
        return "none cached yet: look it up (two or more sources) and save it with `jsa salary set`"
    stale = " (stale: refresh it)" if cached["stale"] else ""
    return (f'{float(cached["low"]):,.0f}-{float(cached["high"]):,.0f} {cached["currency"]} per {cached["period"]}, '
            f'{cached["date"]}{stale}; sources: {", ".join(cached["sources"])}')


# ---------------- E1: interview prep scaffold ----------------

def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-") or "unknown"


def prep_path(user_dir: Path, row: dict) -> Path:
    return user_dir / "reports" / "prep" / f"{_slug(row['company'])}-{_slug(row['role'])}.md"


def find_job(user_dir: Path, row: dict) -> dict | None:
    """The saved posting JSON for a tracker row, from materials/jobs/."""
    url, ct = norm_url(row.get("url")), (norm_company(row["company"]), norm_title(row["role"]))
    for f in sorted((user_dir / "materials" / "jobs").glob("*.json")):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for job in data if isinstance(data, list) else [data]:
            if not isinstance(job, dict):
                continue
            jid = job.get("id") or job_key(job.get("company", ""), job.get("title", ""), job.get("location"))
            if jid == row["id"] or (url and norm_url(job.get("url")) == url) or \
                    (norm_company(job.get("company")), norm_title(job.get("title"))) == ct:
                return job
    return None


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(w) > 3}


def matching_facts(prof: dict, job_text: str, limit: int = 8) -> list[dict]:
    """Verified facts that share words with the posting, most shared first."""
    words = _words(job_text)
    scored = [(len(_words(f["text"]) & words), f) for f in prof["background"].get("facts", []) if f.get("verified")]
    return [f for n, f in sorted(scored, key=lambda x: -x[0]) if n][:limit]


def prep_markdown(prof: dict, row: dict, job: dict | None, cached_salary: dict | None) -> str:
    ap = prof.get("application", {})
    comp = prof["objectives"].get("compensation", {})
    job = job or {}
    location = row.get("location") or job.get("location") or ""
    floor, target = pay_band(prof, location)
    answer, basis = pay_answer(prof, location)
    never = [e["name"] for e in ap.get("current_employers", []) if e.get("mention") == "never"]
    desc = (job.get("description") or "").strip()
    posting = (desc[:1500] + (" ..." if len(desc) > 1500 else "")) if desc else \
        f"No saved posting found; open {row.get('url') or 'the posting'} and summarize it here."
    facts = matching_facts(prof, f"{row['role']} {desc}")
    band = ", ".join(f"{k} {_money(v, comp)}" for k, v in (("floor", floor), ("target", target)) if v is not None)
    lines = [
        f"# Interview prep: {row['role']} at {row['company']}",
        "",
        f"Tracker id {row['id']}, status {row.get('status') or 'unknown'}. Posting: {row.get('url') or 'not saved'}.",
        f"Depth: {ap.get('interview_prep', {}).get('depth', 'standard')}. Replace every {TODO} with findings and cite "
        "sources (workflows/interview-prep.md). Claim only the verified facts below.",
        "",
        "## Company one-pager",
        f"- {row['company']} in one sentence: {TODO}",
        f"- The story that matters now (last 12 months): {TODO}",
        f"- Business model, customers, competitors, size: {TODO}",
        f"- Watch-outs: {TODO}",
        f"- Sources: {TODO}",
        "",
        "## The role",
        f"- {row['role']}, {location or 'location not given'}"
        f"{', ' + row['work_arrangement'] if row.get('work_arrangement') not in ('', None, 'unknown') else ''}"
        f"{', posted pay ' + row['pay'] if row.get('pay') else ''}",
        f"- Reports to: {TODO}",
        f"- Interviewers (titles and background only): {TODO}",
        "- From the posting:",
        "",
        *(f"  > {ln}" for ln in posting.splitlines() if ln.strip()),
        "",
        "## Your matching verified facts",
        *([f"- {f['text']} ({f['id']})" for f in facts] or ["- None match the posting: pick from the verified facts in the profile."]),
        "",
        "## Likely questions",
        "- Tell me about yourself: outline from the facts above.",
        f"- Why {row['company']}, and why now?" + (f" Never name {', '.join(never)}." if never else ""),
        f"- Role questions from the posting, each with a STAR outline: {TODO}",
        f"- Behavioral questions, each with a STAR outline from the facts above: {TODO}",
        f"- Gaps against the posting and how to address them honestly: {TODO}",
        "",
        "## Questions to ask them",
        f"- 4 to 6, specific to the company's current story: {TODO}",
        "",
        "## Compensation",
        f"- Your band: {band or 'no floor or target set'}.",
        f"- Researched range: {salary_line(cached_salary)}.",
        f"- If asked: {answer or 'no answer set, ask first'} ({basis}). Or defer: \"I'd like to learn more about the "
        "role first.\"",
        "",
        "## Reminders",
        f"- Never mention: {', '.join(ap.get('private_topics', [])) or 'nothing set'}.",
        "- Interview times, start dates and salary numbers are commitments: only you make them.",
    ]
    return "\n".join(lines) + "\n"


def write_prep(user_dir: Path, prof: dict, row: dict, force: bool = False) -> tuple[Path, bool]:
    """Write the prep scaffold. Returns (path, written); an existing brief is kept unless force."""
    path = prep_path(user_dir, row)
    if path.exists() and not force:
        return path, False
    cached = salary_get(user_dir, row["role"], row.get("location") or "")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(prep_markdown(prof, row, find_job(user_dir, row), cached), encoding="utf-8")
    return path, True


# ---------------- E2: time slots from availability windows ----------------

def zone(name: str | None):
    if not name:
        return dt.datetime.now().astimezone().tzinfo
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError(f"Unknown timezone '{name}' in user.availability.timezone (use a name like America/Chicago).")


def next_slots(windows: list[dict], tz, now: dt.datetime, days: int = 5, count: int = 3, length: int = 30,
               notice_hours: float = 12) -> list[dt.datetime]:
    """Free slots inside the windows over the next `days` business days, starting `notice_hours` from now.

    Picks the earliest slot of each day first, so the offered times spread across days.
    """
    if length < 1:
        raise ValueError("Slot length must be at least 1 minute.")
    earliest = now + dt.timedelta(hours=notice_hours)
    step = dt.timedelta(minutes=length)
    per_day, day, seen = [], now.astimezone(tz).date(), 0
    while seen < days:
        if day.weekday() < 5:
            seen += 1
            starts = set()
            for w in windows:
                if WEEKDAYS[day.weekday()] not in w.get("days", WEEKDAYS):
                    continue
                t = dt.datetime.combine(day, dt.time.fromisoformat(w["start"]), tz)
                end = dt.datetime.combine(day, dt.time.fromisoformat(w["end"]), tz)
                if end <= t:
                    raise ValueError(f"Availability window {w['start']}-{w['end']} ends before it starts.")
                while t + step <= end:
                    if t >= earliest:
                        starts.add(t)
                    t += step
            if starts:
                per_day.append(sorted(starts))
        day += dt.timedelta(days=1)
    picked, i = [], 0
    while len(picked) < count and any(len(d) > i for d in per_day):
        picked += [d[i] for d in per_day if len(d) > i][: count - len(picked)]
        i += 1
    return sorted(picked)


def format_slot(t: dt.datetime, length: int) -> str:
    def clock(x):
        return f"{x:%I:%M %p}".lstrip("0")
    return f"{t:%a %b} {t.day}, {clock(t)} to {clock(t + dt.timedelta(minutes=length))} {t:%Z}".rstrip()


# ---------------- J6: calendar audit for a self-booked interview ----------------

BUFFER_DEFAULTS = {"interviews": 30, "work": 30}


def aware(text: str, what: str) -> dt.datetime:
    t = dt.datetime.fromisoformat(text)
    if t.tzinfo is None:
        raise ValueError(f"{what} '{text}' has no UTC offset: give the offset the page or calendar shows.")
    return t


def date_range(text: str) -> tuple[dt.date, dt.date]:
    """The first and last day of a blocked_dates entry: YYYY-MM-DD, or YYYY-MM-DD..YYYY-MM-DD."""
    first, _, last = text.partition("..")
    start, end = dt.date.fromisoformat(first), dt.date.fromisoformat(last or first)
    if end < start:
        raise ValueError(f"'{text}' ends before it starts")
    return start, end


def _blocked(day: dt.date, blocked_dates: list[str]) -> bool:
    return any(first <= day <= last for first, last in map(date_range, blocked_dates))


def busy_events(items: list[dict]) -> list[dict]:
    """Calendar events as {start, end, kind}, or {date, last_date, kind} for whole days.

    Anything unclear raises, because an event read wrong would count as free time.
    """
    if not isinstance(items, list):
        raise ValueError("The busy events must be a JSON list ([] when every calendar is free).")
    out = []
    for e in items:
        keys = set(e) if isinstance(e, dict) else set()
        if keys not in ({"start", "end", "kind"}, {"date", "kind"}, {"date", "last_date", "kind"}) \
                or not all(isinstance(v, str) for v in e.values()):
            raise ValueError(f"Busy event {json.dumps(e)} must be {{start, end, kind}} or {{date, kind}}, with "
                             "last_date for more than one day.")
        if e["kind"] not in ("interview", "work", "other"):
            raise ValueError(f"Busy event kind '{e['kind']}' must be interview, work or other.")
        if "date" in e:
            start, end = dt.date.fromisoformat(e["date"]), dt.date.fromisoformat(e.get("last_date", e["date"]))
            event = {"date": start, "last_date": end, "kind": e["kind"]}
        else:
            start, end = aware(e["start"], "Busy event start"), aware(e["end"], "Busy event end")
            event = {"start": start, "end": end, "kind": e["kind"]}
        if end < start:
            raise ValueError(f"Busy event {json.dumps(e)} ends before it starts.")
        out.append(event)
    return out


def slot_problems(start: dt.datetime, length: int, av: dict, tz, busy: list[dict], now: dt.datetime,
                  notice_hours: float = 12) -> list[str]:
    """Why a slot can't be booked (empty: it passes). Checks notice, windows, blocked dates, overlaps and buffers."""
    end = start + dt.timedelta(minutes=length)
    local, local_end = start.astimezone(tz), end.astimezone(tz)
    problems = []
    if start < now + dt.timedelta(hours=notice_hours):
        problems.append(f"less than {notice_hours:g} hours from now")
    in_window = any(
        local.weekday() < 5 and WEEKDAYS[local.weekday()] in w.get("days", WEEKDAYS)
        and local_end.date() == local.date()
        and dt.time.fromisoformat(w["start"]) <= local.time() and local_end.time() <= dt.time.fromisoformat(w["end"])
        for w in av.get("windows", []))
    if not in_window:
        problems.append("outside the availability windows")
    if _blocked(local.date(), av.get("blocked_dates", [])):
        problems.append("on a blocked date")
    buffers = {**BUFFER_DEFAULTS, **av.get("buffer_minutes", {})}
    for e in busy:
        if "date" in e:
            if e["date"] <= local.date() <= e["last_date"]:
                problems.append(f"{e['kind']} event all day")
            continue
        pad = dt.timedelta(minutes={"interview": buffers["interviews"], "work": buffers["work"]}.get(e["kind"], 0))
        if start < e["end"] + pad and e["start"] - pad < end:
            clock = f"{e['start'].astimezone(tz):%H:%M}-{e['end'].astimezone(tz):%H:%M}"
            problems.append(f"{e['kind']} event {clock}" + (f" (within {pad.seconds // 60} minutes)" if pad else ""))
    return problems


def pick_slot(offered: list[dt.datetime], length: int, av: dict, tz, busy: list[dict], now: dt.datetime,
              notice_hours: float = 12) -> tuple[dt.datetime | None, dict]:
    """The earliest offered slot that passes the audit, and the problems of every slot checked."""
    checked = {}
    for t in sorted(offered):
        checked[t] = slot_problems(t, length, av, tz, busy, now, notice_hours)
        if not checked[t]:
            return t, checked
    return None, checked


def slots_before(deadline: dt.datetime, av: dict, tz, now: dt.datetime, length: int = 30) -> list[dt.datetime]:
    """Every window-aligned start from now until `length` minutes before the deadline (for a work block)."""
    days = (deadline.astimezone(tz).date() - now.astimezone(tz).date()).days + 1
    starts = next_slots(av.get("windows", []), tz, now, days=max(days, 1), count=10_000, length=length,
                        notice_hours=0)
    return [t for t in starts if t + dt.timedelta(minutes=length) <= deadline]


# ---------------- E3: offers ----------------

def offers_path(user_dir: Path) -> Path:
    return user_dir / "offers.csv"


def offer_add(user_dir: Path, offer: dict) -> tuple[dict, bool]:
    """Add an offer, or update the one for the same company and role. Returns (row, created)."""
    path = offers_path(user_dir)
    rows = _read_csv(path)
    key = (norm_company(offer["company"]), norm_title(offer["role"]))
    for r in rows:
        if (norm_company(r["company"]), norm_title(r["role"])) == key:
            r.update({k: v for k, v in offer.items() if v not in (None, "")})
            _write_csv(path, OFFER_COLUMNS, rows)
            return r, False
    row = {"added": dt.date.today().isoformat(), **{k: v for k, v in offer.items() if v is not None}}
    _write_csv(path, OFFER_COLUMNS, rows + [row])
    return row, True


def offers_list(user_dir: Path) -> list[dict]:
    return _read_csv(offers_path(user_dir))


def _bonus(base: float | None, bonus: str) -> float | None:
    bonus = (bonus or "").strip()
    if bonus.endswith("%"):
        pct = _float(bonus[:-1])
        return base * pct / 100 if base is not None and pct is not None else None
    return _float(bonus)


def _location_priority(prof: dict, offer: dict) -> tuple[str, int | None]:
    where = f"{offer.get('location', '')} {offer.get('arrangement', '')}".lower()
    for loc in prof["objectives"].get("locations", []):
        names = [loc["name"], *loc.get("aliases", [])]
        if any(n.lower() in where for n in names):
            return loc.get("priority", "listed"), loc.get("max_commute_minutes")
    return "not in your locations", None


def assess_offer(prof: dict, offer: dict, today: dt.date) -> dict:
    ob = prof["objectives"]
    comp = ob.get("compensation", {})
    period = comp.get("period", "year")
    base = _float(offer.get("base"))
    bonus = _bonus(base, offer.get("bonus", ""))
    floor, target = pay_band(prof, offer.get("location"))
    flags = []
    if base is None:
        pay = "base not given"
    elif floor is not None and base < floor:
        pay = f"below your floor of {floor:,.0f}"
        flags.append("pay below floor")
    elif target is not None and base < target:
        pay = f"above floor, {target - base:,.0f} under target"
    elif target is not None:
        pay = "meets target"
    else:
        pay = "no target set"
    priority, max_commute = _location_priority(prof, offer)
    commute = _float(offer.get("commute_minutes"))
    if max_commute is not None and commute is not None and commute > max_commute:
        flags.append(f"commute {commute:g} min over your {max_commute} min")
    arrangement = (offer.get("arrangement") or "").lower()
    allowed = ob.get("work_arrangements") or []
    if arrangement and allowed and arrangement not in allowed:
        flags.append(f"{arrangement} is not in your arrangements ({', '.join(allowed)})")
    if norm_company(offer["company"]) in {norm_company(c) for c in ob.get("companies_avoid", [])}:
        flags.append("company is on your avoid list")
    as_job = {"company": offer["company"], "title": offer["role"], "location": offer.get("location"),
              "work_arrangement": arrangement, "description": f"{offer.get('benefits', '')} {offer.get('notes', '')}",
              "pay_min": base, "pay_max": base, "pay_period": period}
    flags += [_rule_text(r) for r in prof.get("evaluation", {}).get("hard_filters", [])
              if r["field"] in as_job and r["op"] != "missing" and rule_matches(r, as_job)]
    deadline = offer.get("deadline") or ""
    try:
        left = (dt.date.fromisoformat(deadline) - today).days
        deadline_text = f"{deadline} ({'passed' if left < 0 else f'{left} days left'})"
    except ValueError:
        left, deadline_text = None, deadline or "none given"
    return {"offer": offer, "base": base, "total_cash": base + (bonus or 0) if base is not None else None,
            "pay": pay, "location_priority": priority,
            "dealbreakers": flags, "deadline": deadline_text, "days_left": left}


def compare_markdown(prof: dict, offers: list[dict], today: dt.date | None = None) -> str:
    today = today or dt.date.today()
    comp = prof["objectives"].get("compensation", {})
    rows = sorted((assess_offer(prof, o, today) for o in offers),
                  key=lambda a: (a["days_left"] is None, a["days_left"] if a["days_left"] is not None else 0))

    def cell(v):
        return str(v if v not in (None, "") else "-").replace("|", "/").replace("\n", " ")

    def num(v):
        return f"{v:,.0f}" if v is not None else None

    fields = [
        ("Role", lambda a: a["offer"]["role"]),
        (f"Base ({comp.get('currency', 'USD')} per {comp.get('period', 'year')})", lambda a: num(a["base"])),
        ("Bonus", lambda a: a["offer"].get("bonus")),
        ("Base + bonus", lambda a: num(a["total_cash"])),
        ("Pay vs your band", lambda a: a["pay"]),
        ("Equity", lambda a: a["offer"].get("equity")),
        ("Benefits", lambda a: a["offer"].get("benefits")),
        ("Location", lambda a: f"{a['offer'].get('location') or '-'} ({a['location_priority']})"),
        ("Arrangement", lambda a: a["offer"].get("arrangement")),
        ("Commute (min)", lambda a: a["offer"].get("commute_minutes")),
        ("Start date", lambda a: a["offer"].get("start_date")),
        ("Decision deadline", lambda a: a["deadline"]),
        ("Dealbreakers", lambda a: "; ".join(a["dealbreakers"]) or "none found"),
        ("Notes", lambda a: a["offer"].get("notes")),
    ]
    floor, target = pay_band(prof, None)
    out = [
        "# Offer comparison",
        "",
        f"Your floor {num(floor) or 'not set'}, target {num(target) or 'not set'} "
        f"({comp.get('currency', 'USD')} per {comp.get('period', 'year')}; location overrides applied per offer). "
        "Soonest deadline first.",
        "",
        "| | " + " | ".join(cell(a["offer"]["company"]) for a in rows) + " |",
        "|---" * (len(rows) + 1) + "|",
        *("| " + label + " | " + " | ".join(cell(fn(a)) for a in rows) + " |" for label, fn in fields),
        "",
        "This only compares. Accepting, declining or countering an offer is your decision and your message.",
    ]
    return "\n".join(out) + "\n"
