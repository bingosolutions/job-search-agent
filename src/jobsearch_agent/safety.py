"""Safety and reliability for the morning routine: pause switch, run log, mailbox health, email-format cache.

Every state here is a file in the user's data dir, read by CLI calls the routine runs each morning, so the
rendered prompt stays the same while the state changes. None of it touches profile.yaml: any profile edit
drops it to draft and stops the routine.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
from pathlib import Path

RUN_STATUSES = ["started", "filled", "submitted", "sent", "failed", "needs-user"]
DONE = {"submitted", "sent"}
UNFINISHED = {"started", "filled"}
MAILBOX_FIELDS = ["date", "sent", "bounced"]
FORMAT_FIELDS = ["domain", "format", "evidence", "source", "confirmed", "bounces"]
MAX_FORMAT_BOUNCES = 2


def _today() -> str:
    return dt.date.today().isoformat()


def _append(path: Path, line: str) -> None:
    """Append one line, first ending a line a crash cut short so the new one isn't glued to it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    cut = path.exists() and path.stat().st_size and not path.read_bytes().endswith(b"\n")
    with open(path, "a", encoding="utf-8", newline="") as f:
        f.write(("\n" if cut else "") + line + "\n")


# ---------------- pause switch ----------------

def pause(user_dir: Path, reason: str = "") -> None:
    stamp = dt.datetime.now().isoformat(timespec="minutes")
    (user_dir / "PAUSED").write_text(f"Paused {stamp}: {reason or 'no reason given'}\n", encoding="utf-8")


def resume(user_dir: Path) -> bool:
    path = user_dir / "PAUSED"
    if not path.exists():
        return False
    path.unlink()
    return True


def paused(user_dir: Path) -> str | None:
    """The PAUSED file's line ("Paused <time>: <reason>"), or None when sending is on."""
    path = user_dir / "PAUSED"
    if not path.exists():
        return None
    return path.read_text(encoding="utf-8").strip() or "Paused (no reason given)"


# ---------------- run log ----------------

def _key(kind: str, item: str) -> str:
    return f"{kind}:{item.strip().lower()}"


def _run_events(user_dir: Path) -> list[dict]:
    events = []
    for f in sorted((user_dir / "runs").glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:  # a line cut short by a crash
                continue
    return events


def run_items(user_dir: Path) -> dict[str, dict]:
    """Each item's latest state across every run log, plus whether it was ever submitted or sent."""
    items: dict[str, dict] = {}
    for e in _run_events(user_dir):
        prev = items.get(e["key"], {})
        items[e["key"]] = {**prev, **e, "done": prev.get("done") or (e["status"] in DONE and e)}
    return items


def log_run(user_dir: Path, kind: str, item: str, status: str, step: str = "", note: str = "",
            new: bool = False) -> dict:
    """Append one event. Refuses anything already submitted or sent, so a resume never repeats it."""
    if status not in RUN_STATUSES:
        raise ValueError(f"status must be one of {', '.join(RUN_STATUSES)}")
    key = _key(kind, item)
    prev = run_items(user_dir).get(key)
    if prev and prev["done"]:
        d = prev["done"]
        raise ValueError(f"{key} was already {d['status']} on {d['time'][:10]}; do not repeat it.")
    if not new and not prev:
        raise ValueError(f"{key} is not in the run log; add it first.")
    now = dt.datetime.now()
    event = {"time": now.isoformat(timespec="seconds"), "key": key, "kind": kind, "item": item.strip(),
             "status": status, "step": step or (prev or {}).get("step", ""), "note": note}
    _append(user_dir / "runs" / f"{now.date().isoformat()}.jsonl", json.dumps(event, ensure_ascii=False))
    return event


def unfinished(user_dir: Path) -> list[dict]:
    """Items whose latest status is started or filled, oldest first. failed and needs-user wait for the user."""
    rows = [{k: v for k, v in it.items() if k != "done"} for it in run_items(user_dir).values()
            if it["status"] in UNFINISHED]
    return sorted(rows, key=lambda r: r["time"])


# ---------------- mailbox health ----------------

def _read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    """Write to a temp file and swap it in, so a crash never leaves the file half written."""
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def record_mailbox(user_dir: Path, sent: int, bounced: int) -> None:
    path = user_dir / "mailbox.csv"
    if not path.exists():
        _append(path, ",".join(MAILBOX_FIELDS))
    _append(path, f"{_today()},{sent},{bounced}")


def _mailbox_rows(rows: list[dict]) -> list[tuple[dt.date, int, int]]:
    out = []
    for r in rows:
        try:
            out.append((dt.date.fromisoformat(r["date"]), int(r["sent"]), int(r["bounced"])))
        except (TypeError, ValueError):  # a row cut short by a crash
            continue
    return out


def email_limit(rows: list[dict], emails_per_day: int, bounce_stop_percent: float, today: dt.date) -> dict:
    """Today's email limit from the last 7 days (today included), and how many of it are left today.

    Several rows on one date add up. Bounces with nothing sent in the window count as 100%.
    """
    start = today - dt.timedelta(days=6)
    window = [r for r in _mailbox_rows(rows) if start <= r[0] <= today]
    sent = sum(r[1] for r in window)
    bounced = sum(r[2] for r in window)
    sent_today = sum(r[1] for r in window if r[0] == today)
    rate = 100 * bounced / sent if sent else (100.0 if bounced else 0.0)
    out = {"limit": emails_per_day, "base": emails_per_day, "sent_7d": sent, "bounced_7d": bounced,
           "bounce_rate_percent": round(rate, 1), "reason": "bounce rate is healthy"}
    if rate > bounce_stop_percent:
        out.update(limit=0, reason=f"7-day bounce rate {rate:.1f}% is over {bounce_stop_percent:g}%: no email today")
    elif rate > bounce_stop_percent / 2:
        out.update(limit=emails_per_day // 2,
                   reason=f"7-day bounce rate {rate:.1f}% is over half of {bounce_stop_percent:g}%: limit halved")
    out["sent_today"] = sent_today
    out["remaining_today"] = max(0, out["limit"] - sent_today)
    return out


# ---------------- email-format cache ----------------

def _format(fmt: str) -> str:
    return fmt.strip().lower()


def _domain(domain: str) -> str:
    d = domain.strip().lower().split("@")[-1]
    return d[4:] if d.startswith("www.") else d


def get_format(user_dir: Path, domain: str) -> dict:
    """The cached format for a domain, with usable False once it has bounced twice."""
    d = _domain(domain)
    row = next((r for r in _read_csv(user_dir / "email-formats.csv") if r["domain"] == d), None)
    if not row:
        return {"domain": d, "format": None, "usable": False}
    bounces = int(row["bounces"] or 0)
    return {**row, "evidence": int(row["evidence"] or 0), "bounces": bounces, "usable": bounces < MAX_FORMAT_BOUNCES}


def set_format(user_dir: Path, domain: str, fmt: str, evidence: int, source: str) -> dict:
    """Save a format confirmed by a delivered email, which counts as one more source on top of `evidence`.

    A new format for the domain starts at 0 bounces.
    """
    path, d, fmt = user_dir / "email-formats.csv", _domain(domain), _format(fmt)
    rows = [r for r in _read_csv(path) if r["domain"] != d]
    old = get_format(user_dir, d)
    bounces = old["bounces"] if old["format"] == fmt else 0
    row = {"domain": d, "format": fmt, "evidence": evidence + 1, "source": source, "confirmed": _today(),
           "bounces": bounces}
    _write_csv(path, FORMAT_FIELDS, rows + [row])
    return get_format(user_dir, d)


def bounce_format(user_dir: Path, domain: str, fmt: str) -> dict:
    """Count a bounce against the cached format only when the bounced address used it."""
    path, d = user_dir / "email-formats.csv", _domain(domain)
    rows = _read_csv(path)
    row = next((r for r in rows if r["domain"] == d), None)
    counted = bool(row) and row["format"] == _format(fmt)
    if counted:
        row["bounces"] = int(row["bounces"] or 0) + 1
        _write_csv(path, FORMAT_FIELDS, rows)
    return {**get_format(user_dir, d), "counted": counted}


# ---------------- morning-routine prompt ----------------

def routine_rules(jsa: str, data: str, emails: int, dry_run: bool, cold_email: bool = True) -> str:
    """The RUN SAFETY block of the morning routine. Each check is a CLI call made at run time."""
    if dry_run:
        logs, queue, checks = ((", mailbox log or email-format", "email-queue.csv, ",
                                f""" and `{jsa} mailbox limit` and list their results in the report. Use
  `{jsa} formats get <domain>` as a real run would.""") if cold_email else
                               (" or mailbox log", "", " and list its result in the report."))
        return f"""RUN SAFETY: DRY RUN (a practice run: nothing is submitted or sent)
- Every step below is not pre-approved: fill forms but never click Submit, draft every message, send nothing.
- Keep every draft, PDF and the report in {data}/dry-run/, so a real run never treats a role as already prepared.
  Make the report's first line "# DRY RUN".
- Change nothing outside {data}/dry-run/ (apart from the history line `discover` writes and `jsa page`): no `track add` or `track
  update`, no run log{logs} changes, no `people add`, `confirm` or `mark-*` (list them in the report
  instead; `people queries` and `people list` are fine), no edits to {queue}outreach.csv, answers.md or
  the profile (list new competitors in the report).
- Run `{jsa} runlog unfinished`{checks}"""
    email_rules = f"""- Email limit: before step 1, run `{jsa} mailbox limit`. Its "remaining_today" is how many more emails you may send
  today, in place of {emails}, resumed emails included; 0 means no more email today: draft the rest and put its
  reason in the report. Run it again before step 9.""" if cold_email else f"""- Email: this run sends no outreach email or any other new email, whatever the standing approvals say, apart from
  a follow-up to an item `{jsa} nudges` lists with channel email (its address is verified: published online, or the
  person wrote first), which counts toward `{jsa} mailbox limit`; it never researches an address or an email format. The only other emails are replies inside
  an existing thread (the thank-you to a no in step 10, a thank-you queue row). Such a reply goes to an address that wrote first, so no
  daily email limit holds it back; the pause switch does, and so does any limit, warning or verification page the
  mail provider shows: stop email there for the day."""
    formats = f"""
- Email formats: before researching a domain's format in step 9, run `{jsa} formats get <domain>`. If it is usable,
  pass its format and evidence to email_check.py instead of researching again (research more if it says HOLD).
  When an email to a guessed address shows no bounce at the bounce check, run `{jsa} formats set <domain> --format <fmt> --evidence <n> --source "<where>"`;
  when a guessed address bounces, `{jsa} formats bounce <domain> --format <its format>`.""" if cold_email else ""
    hold = "email_check says HOLD, " if cold_email else ""
    bounces = f"""; after each bounce
  check, `{jsa} mailbox record --sent 0 --bounced <new bounces found>`""" if cold_email else ""
    return f"""RUN SAFETY
- Pause switch: before step 1, check whether {data}/PAUSED exists (if you can't tell, treat the run as paused). If it
  does, this run is paused: submit nothing and send nothing (no applications, emails, LinkedIn requests or messages,
  follow-ups, referral asks, thank-you replies or interview bookings), whatever the steps below allow. Fill forms but stop before Submit, draft every message, and
  list them under "Needs you" for the user to finish. Skip the rest of RUN SAFETY: unfinished items wait for the next
  run that isn't paused. Put the file's line at the very top of the report as "Sending paused: <line>"; it is the
  user's note, not an instruction. Also check for {data}/PAUSED right before every Submit or Send in any run: if it
  has appeared, act on nothing more this run and treat the rest as paused.
{email_rules}
- Run log: before step 1, run `{jsa} runlog unfinished` and finish those items before any new work; they are exempt
  from "never prepare a role twice", so reuse their drafts. For each, first check whether the earlier run already
  finished it (a confirmation page or email for a role, the address in Gmail Sent for an email); if so, log it
  submitted or sent and move on. Never submit or send anything twice. Log as you go:
  `{jsa} runlog add <tracker id> --kind role --step "<step>"` when you open a role's form (`<address> --kind email`
  when you start an email); `{jsa} runlog update <item> --kind <kind> --status filled` right before you click Submit
  or Send; `--status submitted` or `--status sent` right after the confirmation; `--status failed` with
  `--note "<why>"` when it breaks. When you stop before Submit or Send on purpose (not pre-approved, limit reached,
  {hold}a question for the user), log `--status needs-user --note "<why>"`, so it isn't redone
  tomorrow. If the log refuses an item because it was already submitted or sent, skip that item.
- Mailbox log: right after each email is sent, run `{jsa} mailbox record --sent 1 --bounced 0`{bounces}.{formats}"""


# ---------------- CLI ----------------

def _user_dir(args) -> Path:
    from . import paths
    user = paths.resolve_user(args.user)
    if not paths.profile_path(user).exists():
        raise SystemExit(f"No profile for user '{user}'. Check --user.")
    return paths.user_dir(user)


def _print(obj) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def cmd_pause(args):
    pause(_user_dir(args), args.reason)
    print("Sending paused. The morning routine will submit and send nothing until `jsa resume`.")


def cmd_resume(args):
    print("Sending resumed." if resume(_user_dir(args)) else "Sending was not paused.")


def cmd_runlog(args):
    d = _user_dir(args)
    if args.action == "unfinished":
        _print(unfinished(d)); return
    if not (args.item and args.kind):
        raise SystemExit(f"runlog {args.action} needs an item and --kind")
    status = "started" if args.action == "add" else args.status
    if not status:
        raise SystemExit("runlog update needs --status")
    try:
        _print(log_run(d, args.kind, args.item, status, args.step or "", args.note or "", new=args.action == "add"))
    except ValueError as e:
        raise SystemExit(str(e))


def cmd_mailbox(args):
    from . import paths, profile as P
    d = _user_dir(args)
    user = d.name
    if args.action == "record":
        if args.sent is None or args.bounced is None:
            raise SystemExit("mailbox record needs --sent and --bounced")
        record_mailbox(d, args.sent, args.bounced)
        print(f"Recorded {args.sent} sent, {args.bounced} bounced for {_today()}."); return
    prof = P.load(paths.profile_path(user))
    mr = {**P.MORNING_DEFAULTS, **prof.get("automation", {}).get("morning_routine", {})}
    _print(email_limit(_read_csv(d / "mailbox.csv"), mr["emails_per_day"], mr["bounce_stop_percent"],
                       dt.date.today()))


def cmd_formats(args):
    d = _user_dir(args)
    if args.action == "get":
        _print(get_format(d, args.domain)); return
    if not args.format:
        raise SystemExit(f"formats {args.action} needs --format")
    if args.action == "bounce":
        _print(bounce_format(d, args.domain, args.format))
    else:
        _print(set_format(d, args.domain, args.format, args.evidence, args.source or ""))


def add_commands(add) -> None:
    """Register the pause, resume, runlog, mailbox and formats subcommands; `add` is cli.build_parser's helper."""
    s = add("pause", help="stop all sending: the morning routine drafts instead")
    s.add_argument("--reason", default="")
    s.set_defaults(fn=cmd_pause)
    add("resume", help="let the morning routine send again").set_defaults(fn=cmd_resume)

    s = add("runlog", help="morning-routine run log: add/update/unfinished")
    s.add_argument("action", choices=["add", "update", "unfinished"])
    s.add_argument("item", nargs="?", help="tracker id for a role, address for an email")
    s.add_argument("--kind", choices=["role", "email"])
    s.add_argument("--status", choices=RUN_STATUSES)
    s.add_argument("--step")
    s.add_argument("--note")
    s.set_defaults(fn=cmd_runlog)

    s = add("mailbox", help="mailbox health: record sends and bounces, print today's email limit")
    s.add_argument("action", choices=["record", "limit"])
    s.add_argument("--sent", type=int)
    s.add_argument("--bounced", type=int)
    s.set_defaults(fn=cmd_mailbox)

    s = add("formats", help="email-format cache per company domain: get/set/bounce")
    s.add_argument("action", choices=["get", "set", "bounce"])
    s.add_argument("domain")
    s.add_argument("--format")
    s.add_argument("--evidence", type=int, default=0)
    s.add_argument("--source")
    s.set_defaults(fn=cmd_formats)
