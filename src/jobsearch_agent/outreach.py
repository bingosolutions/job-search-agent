"""Outreach the morning routine keeps up: follow-up nudges, the approved thank-you queue, and referral asks.

All three files live in the user's data dir:
- outreach.csv: every send, hold, bounce and answer (written by the routine)
- thank-you-queue.csv: thank-you notes the user wrote and approved, sent by the routine exactly as written
- referrals.csv: 1st-degree connections found at a company and the referral ask to each
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import re
from pathlib import Path

from .tracker import norm_company, norm_title

OUTREACH_COLUMNS = ["date", "company", "role", "person", "title", "channel", "address or link", "status", "notes",
                    "verified"]
# sent and nudge are sends; replied, no and bounced end the thread; held never went out.
OUTREACH_STATUSES = ["sent", "nudge", "held", "bounced", "replied", "no"]
# An email address that will not bounce: found published online, or the person wrote first. Blank: guessed.
VERIFIED = ("published", "wrote first")
THANKS_COLUMNS = ["id", "added", "person", "company", "channel", "address or link", "text", "approved", "status", "notes"]
REFERRAL_COLUMNS = ["date", "company", "role", "person", "title", "link", "status", "notes"]
# Tracker statuses after which a nudge is never right: an answer came, or the role is over.
_TRACKER_STOP = {"interviewing", "offer", "accepted", "closed", "withdrawn", "on-hold", "skipped"}
HOLD_DAYS = 14  # a held LinkedIn note older than this is dropped, not sent
LINKEDIN_NUDGES_PER_RUN = 20
NUDGE_LATE_DAYS = 21  # a LinkedIn follow-up this many days overdue is dropped, not sent


def read_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_rows(path: Path, columns: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".csv.tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)


def _date(s: str | None):
    try:
        return dt.date.fromisoformat((s or "").strip()[:10])
    except ValueError:
        return None


def _person(s: str | None) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def off_limits(prof: dict, company: str, person: str) -> str | None:
    """Why this person may never be contacted, or None."""
    ap = prof.get("application", {})
    c = norm_company(company)
    for emp in ap.get("current_employers", []):
        if norm_company(emp["name"]) and re.search(r"(?<![a-z0-9])" + re.escape(norm_company(emp["name"])) + r"(?![a-z0-9])", c):
            return f"{emp['name']} is a current employer"
    if _person(person) in {_person(p) for p in ap.get("people_to_avoid", []) if p}:
        return f"{person} is on the do-not-contact list"
    return None


# ---------------- D1: follow-up nudges ----------------

def _linkedin(r: dict) -> bool:
    return "linkedin" in (r.get("channel") or "").lower()


def _email(r: dict) -> bool:
    return (r.get("channel") or "").strip().lower() == "email"


def _status(r: dict) -> str:
    return (r.get("status") or "").strip().lower()


def nudge_settings(prof: dict) -> tuple[int, int]:
    """(days between contacts, most nudges per person). Each falls back to the older followup key, then 7 and 2."""
    fu = prof.get("application", {}).get("followup", {})
    return (fu.get("nudge_interval_days", fu.get("days_after_apply", 7)),
            fu.get("max_nudges", fu.get("max_followups", 2)))


def nudges_due(outreach: list[dict], tracker_rows: list[dict], prof: dict, today: dt.date | None = None,
               gone: set[tuple[str, str]] = frozenset()) -> list[dict]:
    """People due one more follow-up: contacted N+ days ago (last send), no answer, under the nudge cap.

    One entry per person, whatever channels they were reached on, so the cap counts every nudge. LinkedIn is the
    channel when they were reached there. Email only goes to an address flagged verified (published online, or the
    person wrote first); a guessed address is never nudged. The role must still be applied in the tracker.

    `gone` holds (person, company) pairs known to have left the company (people.gone).

    A LinkedIn contact drops off once the follow-up is NUDGE_LATE_DAYS overdue, so an old list is never messaged.

    Fails closed: a person with an unknown status or an unreadable date is never nudged.
    """
    today = today or dt.date.today()
    wait, cap = nudge_settings(prof)
    if cap <= 0:
        return []
    # An answer from anyone at a company (or a no with no person, such as an ATS mail) ends every thread there.
    answered = {norm_company(r.get("company")) for r in outreach if _status(r) in ("replied", "no")}
    stopped_roles = {(norm_company(r.get("company")), norm_title(r.get("role"))) for r in tracker_rows
                     if r.get("status") in _TRACKER_STOP}
    applied_roles = {(norm_company(r.get("company")), norm_title(r.get("role"))) for r in tracker_rows
                     if r.get("status") == "applied"}
    threads: dict[tuple, list[dict]] = {}
    for r in outreach:
        threads.setdefault((_person(r.get("person")), norm_company(r.get("company"))), []).append(r)

    def role_matches(roles, company, role):
        return any(c == company and (not role or not t or t == role) for c, t in roles)

    due = []
    for (person, company), rows in threads.items():
        statuses = [_status(r) for r in rows]
        if not person or any(s not in OUTREACH_STATUSES for s in statuses):
            continue
        if company in answered or (person, company) in gone:
            continue
        # Every send counts toward the wait and the cap, also one logged under an unknown channel.
        sends = [r for r in rows if _status(r) in ("sent", "nudge")]
        dates = [_date(r.get("date")) for r in sends]
        if not sends or None in dates:
            continue
        first = sends[dates.index(min(dates))]
        role = norm_title(first.get("role"))
        if role_matches(stopped_roles, company, role):
            continue
        # The outreach row may spell the role differently from the tracker ("Sr." for "Senior"): an applied row at
        # the company still counts when no row there has stopped, and the entry says so.
        if role_matches(applied_roles, company, role):
            matched = "role"
        elif any(c == company for c, _ in applied_roles) and not any(c == company for c, _ in stopped_roles):
            matched = "company"
        else:
            continue
        if off_limits(prof, first.get("company", ""), first.get("person", "")):
            continue
        nudged = sum(_status(r) == "nudge" for r in sends)
        if nudged >= cap or (today - max(dates)).days < wait:
            continue
        linkedin = [r for r in sends if _linkedin(r) and r.get("address or link")]
        if linkedin:
            if (today - max(dates)).days > wait + NUDGE_LATE_DAYS:
                continue
            channel, address, verified = "linkedin", linkedin[0]["address or link"], ""
        else:
            # An address counts as verified when any row for this person flags that same address.
            flags = {(r.get("address or link") or "").strip().lower(): (r.get("verified") or "").strip().lower()
                     for r in rows if _email(r) and (r.get("verified") or "").strip().lower() in VERIFIED}
            address = next((r["address or link"] for r in sends if _email(r) and r.get("address or link")
                            and r["address or link"].strip().lower() in flags), "")
            if not address or "bounced" in statuses:
                continue
            channel, verified = "email", flags[address.strip().lower()]
        due.append({"channel": channel, "company": first.get("company", ""), "role": first.get("role", ""),
                    "person": first.get("person", ""), "title": first.get("title", ""), "address": address,
                    "verified": verified, "matched": matched,
                    "first_sent": min(dates).isoformat(), "last_sent": max(dates).isoformat(),
                    "nudge": f"{nudged + 1} of {cap}"})
    return sorted(due, key=lambda d: d["last_sent"])


# ---------------- I4: LinkedIn notes held for a later run ----------------

def to_send(outreach: list[dict], tracker_rows: list[dict], prof: dict, today: dt.date | None = None) -> list[dict]:
    """LinkedIn notes a run drafted but could not send within its invite cap, oldest first.

    A note is a row with channel linkedin and status held. It leaves the list once any row for that person is sent,
    the company answers or its role is over, or HOLD_DAYS pass. Fails closed like nudges_due.
    """
    today = today or dt.date.today()
    answered = {norm_company(r.get("company")) for r in outreach
                if (r.get("status") or "").strip().lower() in ("replied", "no")}
    stopped_roles = {(norm_company(r.get("company")), norm_title(r.get("role"))) for r in tracker_rows
                     if r.get("status") in _TRACKER_STOP}
    threads: dict[tuple, list[dict]] = {}
    for r in outreach:
        if "linkedin" in (r.get("channel") or "").lower():
            threads.setdefault((_person(r.get("person")), norm_company(r.get("company"))), []).append(r)

    due = []
    for (person, company), rows in threads.items():
        dates = [_date(r.get("date")) for r in rows]
        if not person or company in answered or None in dates:
            continue
        if any((r.get("status") or "").strip().lower() != "held" for r in rows):
            continue
        first = rows[dates.index(min(dates))]
        role = norm_title(first.get("role"))
        if any(c == company and (not role or not t or t == role) for c, t in stopped_roles):
            continue
        if (today - min(dates)).days > HOLD_DAYS or off_limits(prof, first.get("company", ""), first.get("person", "")):
            continue
        due.append({"company": first.get("company", ""), "role": first.get("role", ""), "person": first.get("person", ""),
                    "title": first.get("title", ""), "link": first.get("address or link", ""),
                    "held": min(dates).isoformat(), "note": first.get("notes", "")})
    return sorted(due, key=lambda d: d["held"])


# ---------------- D2: approved thank-you queue ----------------

def _digest(r: dict) -> str:
    """What the approval covers: the text and where it goes."""
    what = "\n".join(r.get(k) or "" for k in ("channel", "address or link", "text"))
    return hashlib.sha256(what.encode("utf-8")).hexdigest()[:12]


def thanks_add(rows: list[dict], prof: dict, person: str, company: str, channel: str, to: str, text: str,
               notes: str = "", today: dt.date | None = None) -> dict:
    why = off_limits(prof, company, person)
    if why:
        raise ValueError(why)
    if not text.strip():
        raise ValueError("the thank-you text is empty")
    n = max((int(r["id"][1:]) for r in rows if re.fullmatch(r"t\d+", r.get("id") or "")), default=0) + 1
    row = {"id": f"t{n}", "added": (today or dt.date.today()).isoformat(), "person": person, "company": company,
           "channel": channel, "address or link": to, "text": text, "approved": "", "status": "queued", "notes": notes}
    rows.append(row)
    return row


def _find(rows: list[dict], row_id: str) -> dict:
    for r in rows:
        if r.get("id") == row_id:
            return r
    raise KeyError(f"No thank-you row {row_id}")


def thanks_approve(rows: list[dict], row_id: str) -> dict:
    """Approve the row as it stands now; any later change to its text, channel or address undoes the approval."""
    r = _find(rows, row_id)
    if r.get("status") == "sent":
        raise ValueError(f"{row_id} was already sent")
    r["approved"] = f"yes {_digest(r)}"
    return r


def thanks_ready(r: dict) -> bool:
    return r.get("status") != "sent" and r.get("approved") == f"yes {_digest(r)}"


def thanks_mark_sent(rows: list[dict], row_id: str, today: dt.date | None = None) -> dict:
    r = _find(rows, row_id)
    if r.get("status") == "sent":
        raise ValueError(f"{row_id} was already sent")
    if not thanks_ready(r):
        raise ValueError(f"{row_id} is not approved, or it changed after approval")
    r["status"] = "sent"
    r["notes"] = "; ".join(x for x in (r.get("notes"), f"sent {(today or dt.date.today()).isoformat()}") if x)
    return r


# ---------------- D3: referrals ----------------

def referral_add(rows: list[dict], prof: dict, company: str, person: str, role: str = "", title: str = "",
                 link: str = "", status: str = "found", notes: str = "", today: dt.date | None = None) -> dict:
    """Record a connection at a company, or move an existing one on. Never lets one person be asked twice."""
    why = off_limits(prof, company, person)
    if why:
        raise ValueError(why)
    key = (_person(person), norm_company(company))
    for r in rows:
        if (_person(r.get("person")), norm_company(r.get("company"))) == key:
            if r.get("status") in ("sent", "replied", "no"):
                if status == "sent":
                    raise ValueError(f"{person} at {company} was already asked")
                if status in ("found", "drafted"):
                    status = ""  # an ask that went out never moves back to unasked
            r.update({k: v for k, v in {"role": role, "title": title, "link": link, "status": status}.items() if v})
            r["notes"] = "; ".join(x for x in (r.get("notes"), notes) if x)
            return r
    row = {"date": (today or dt.date.today()).isoformat(), "company": company, "role": role, "person": person,
           "title": title, "link": link, "status": status, "notes": notes}
    rows.append(row)
    return row


# ---------------- morning-routine text (schedule.py wraps each (do, draft) pair in its _act) ----------------

def held_notes(jsa: str) -> tuple[str, str]:
    return (f"""run `{jsa} to-send` and send each note it lists to its person as a connection request, oldest
   first; they count toward the run's connection requests. After each, set that outreach.csv row's status to sent and
   its date to today.""",
            f'run `{jsa} to-send` and list each note it prints under "Outreach to send"')


def referral_search(jsa: str, visits: int, name: str) -> str:
    return f"""5b. Referrals, before applying: for each picked role run `{jsa} referrals list --company "<Company>"` and skip
   anyone already asked. Then one LinkedIn people search per company, target companies first, using at most
   {(visits + 1) // 2} of the {visits} profile visits so step 8 still has the rest: search the company name in People,
   filter Connections to 1st and Current company to that company, and read the rows with get_page_text. For each 1st-degree connection who works there now, run `{jsa} referrals add --company
   "<Company>" --role "<Role>" --person "<Name>" --title "<Title>" --link <profile url>`. How they know {name} is
   unknown, so the ask never implies a shared history: "Hi [first name], I hope you're doing well. I'm applying for
   the [role] role at [Company] and saw you work there. Would you be open to referring me, or pointing me to the
   right person? Happy to send my resume. Thanks either way. {name}". Run `{jsa} draft-check <file>` on it. Still apply."""


def referral_send(jsa: str) -> tuple[str, str]:
    return (f"""Send each referral ask as a LinkedIn message from the connection's profile, one per person, and stop
   LinkedIn at any limit or verification page. Then `{jsa} referrals add --company "<Company>" --person "<Name>"
   --status sent` (it refuses anyone already asked).""",
            f'Draft each referral ask and run `{jsa} referrals add ... --status drafted`')


def nudge_send(jsa: str, sender: str, cold_email: bool = True) -> dict[str, tuple[str, str]]:
    """Step text for `jsa nudges`: the shared opening, then a (do, draft) pair per channel for schedule._act."""
    still_there = f"""first check they still work there: if `{jsa} people list --company "<Company>"` has them, open
   their profile link (one profile visit, within the day's visit limit). If its current position is elsewhere, run
   `{jsa} people mark-left <link>` and skip them; if the visit limit is reached or the profile can't be read, go on."""
    log = """A thread with a reply: log it as replied. Log each follow-up as a new outreach.csv row on the same channel with status nudge and "follow-up <n> of <max>"
   (the item's nudge) in notes. After the last one, never write to that person again."""
    limit = ("Each nudge counts toward the day's email limit." if cold_email else
             f"Before the first one run `{jsa} mailbox limit` and send at most its remaining_today (none at 0, which also "
             "covers a 7-day bounce rate over the stop). Stop email at any limit, warning or verification page; after each, "
             f"`{jsa} mailbox record --sent 1 --bounced 0`. About 10 minutes later search Gmail for a bounce of it; on one, "
             f"log the row bounced so it is never emailed again and run `{jsa} mailbox record --sent 0 --bounced 1`.")
    return {
        "intro": f"""Run `{jsa} nudges`. Each item has its channel (linkedin or email) and its nudge ("1 of 2"); matched
   "company" means its outreach role is spelled differently from the applied tracker row, so check it is that role. For each,
   {still_there} Read the existing thread first: if there is any reply, send nothing. Never follow up with a
   company that said no.""",
        "linkedin": (
            f"""If the person has accepted the connection request (1st-degree now), send a message in the existing
   thread: 2-3 sentences, still interested in the role, one headline number, a simple ask (a quick call, or who to
   talk to). Run `{jsa} draft-check <file>` on it first. If the invite is still pending, send nothing, never InMail,
   and leave it for the next run; list a pending invite older than 21 days once under "Follow-ups" and then stop.
   Messages are not connection requests, but send at most {LINKEDIN_NUDGES_PER_RUN} of these follow-ups a run, human-paced, and leave the
   rest for the next run. Stop LinkedIn at any warning or limit page.
   {log}""",
            "Draft each LinkedIn follow-up message, once: skip any drafted in an earlier report"),
        "email": (
            f"""The engine lists only addresses flagged verified (published online, or the person wrote first); never
   email a guessed or pattern-built address. Reply in the existing thread in Gmail (signed in as {sender}) when there
   is one, else a new email to that address: 2-3 sentences, still interested in the role, one headline number, a
   simple ask. Run `{jsa} draft-check <file>` on it, read it back, send. {limit} {log}""",
            "Draft each email follow-up (a reply in the existing thread), once: skip any drafted in an earlier report"),
    }


def thanks_queue(jsa: str, name: str, sender: str, cold_email: bool = True) -> tuple[str, str]:
    only_user = f"Never run `thanks add` or `thanks approve`: only {name} writes and approves the queue."
    how = ("as a new email to the address" if cold_email else
           "as a reply in the existing thread with that address (no thread: leave the row queued and list it)")
    return (f"""Run `{jsa} thanks list --ready --json` and send each row's text exactly as written, changing
   nothing: email rows {how} from {sender} (confirm Gmail is signed in as {sender}
   first), LinkedIn rows as a message at the link. Stop LinkedIn at any limit or verification page. After each send run `{jsa} thanks mark-sent <id>` (it refuses a second send).
   {only_user}""",
            f"Run `{jsa} thanks list --ready --json` and list each approved row to send. {only_user}")
