"""Read an older job-search setup and write new-format files into a preview folder for review.

The old setup has a markdown answers file ("Form answers.md": `##` sections of `- Question: answer` bullets),
an `outreach.csv` and a `Daily/Email queue.csv` with their own columns, and `Accounts/<Company - Role>/` folders
holding resume.md and cover-letter.md. The importer only reads the old folder and only writes the preview folder;
merging the preview into a profile is a person's call.
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

import yaml

from . import paths

ANSWERS_FILE = "Form answers.md"
OUTREACH_FILE = "outreach.csv"
QUEUE_FILE = "Daily/Email queue.csv"
ACCOUNTS_DIR = "Accounts"

OUTREACH_COLUMNS = ["date", "company", "role", "person", "title", "channel", "address or link", "status", "notes",
                    "verified"]
QUEUE_COLUMNS = ["added", "company", "role", "person", "title", "domain", "status", "notes"]

# New column -> old column names that may hold it, first match wins. Old columns not used here go into notes.
OUTREACH_SOURCES = {
    "date": ["date", "contacted_date", "hm_contacted_date", "sent_date", "sent"],
    "company": ["company"],
    "role": ["role", "title_applied", "job"],
    "person": ["person", "name", "hm_name", "contact", "known_contact"],
    "title": ["title", "hm_title", "contact_title"],
    "channel": ["channel", "hm_channel", "method"],
    "address or link": ["address or link", "address", "link", "hm_link", "email", "url"],
    "status": ["status", "hm_reply", "outreach_status"],
    "notes": ["notes", "note"],
    "verified": ["verified"],
}
QUEUE_SOURCES = {
    "added": ["added", "date", "applied", "date_added"],
    "company": ["company"],
    "role": ["role", "job"],
    "person": ["person", "name", "known_contact", "contact"],
    "title": ["title", "contact_title"],
    "domain": ["domain"],
    "status": ["status"],
    "notes": ["notes", "note"],
}
ROW_NUMBER_COLUMNS = {"n", "#", "id", "row"}
# Old outreach status words -> the six outreach.csv statuses (outreach.OUTREACH_STATUSES). Anything else is kept as
# is and reported: `jsa nudges` never nudges a thread with an unknown status.
OLD_STATUS = {"sent": "sent", "waiting": "sent", "pending": "sent", "contacted": "sent", "no reply": "sent",
              "nudge": "nudge", "followed up": "nudge", "held": "held", "draft": "held", "drafted": "held",
              "bounced": "bounced", "bounce": "bounced", "replied": "replied", "yes": "replied", "reply": "replied",
              "interested": "replied", "no": "no", "declined": "no", "rejected": "no", "not interested": "no"}
FOLLOWUP_COUNT = ("followups_sent", "followups", "nudges_sent")
FOLLOWUP_DATE = ("last_followup_date", "last_followup", "last_nudge")
OUTPUTS = ("profile-additions.yaml", "outreach.csv", "email-queue.csv", "import-report.md")

# Sections whose bullets are rules or logs, not form answers.
RULE_SECTION = re.compile(r"\b(rules?|notes?|decisions?|changed|linkedin|writing|search|submit\w*|tracker|restriction|"
                          r"outreach|audit|stats)\b")
CONTACT_FIELDS = {"email": "email", "phone": "phone", "address": "mailing_address", "mailing address": "mailing_address",
                  "linkedin": "linkedin", "portfolio": "portfolio", "website": "portfolio"}
# Never prefilled by the agent (docs/safety.md), so never carried into standard answers.
SENSITIVE = re.compile(r"\b(date of birth|birth ?date|dob|social security|ssn|bank account|routing|card number|"
                       r"(passport|licen[cs]e) (number|no|#))\b")
MAX_QUESTION_WORDS = 15
BULLET = re.compile(r"(?:[-*]|\d+\.)\s+")


def _norm(text: str) -> str:
    return re.sub(r"[\s_]+", " ", text.strip().lower())


def _plain(text: str) -> str:
    """Drop markdown emphasis and code markers and surrounding quotes."""
    return re.sub(r"\*\*|__|`", "", text).strip().strip('"').strip()


def _sections(text: str) -> list[tuple[str, list[str]]]:
    """(heading, lines) per heading. An indented line joins the line above it."""
    out: list[tuple[str, list[str]]] = [("(before any heading)", [])]
    for line in text.splitlines():
        if re.match(r"#{1,6} ", line):
            out.append((line.lstrip("#").strip(), []))
        elif not line.strip():
            continue
        elif line[0] in " \t" and out[-1][1]:
            out[-1][1][-1] += " " + BULLET.sub("", line.strip(), count=1)
        else:
            out[-1][1].append(line.strip())
    return [s for s in out if s[1]]


def _split(text: str) -> tuple[str, str] | None:
    """`Question: answer`, `**Question?** answer` or `Q: question A: answer` -> (question, answer)."""
    plain = _plain(text)
    m = (re.match(r"\*\*([^*]+?\?)\*\*\s*(.+)$", text) or re.match(r"Q:\s*(.+?)\s+A:\s*(.+)$", plain)
         or re.match(r"(.+?):\s+(.+)$", plain))
    if not m:
        return None
    question, answer = _plain(m.group(1)), _plain(m.group(2))
    if not question or not answer or len(question.split()) > MAX_QUESTION_WORDS:
        return None
    return question, answer


def _yes_no(answer: str) -> str | None:
    word = re.sub(r"[^a-z]", "", _norm(answer).split(" ")[0])
    return {"yes": "yes", "no": "no", "ask": "ask", "unsure": "ask"}.get(word)


ADDRESS = re.compile(r"^(?P<street>.+),\s*(?P<city>[^,]+),\s*(?P<region>[A-Za-z]{2})\.?\s+(?P<postal_code>\d{5}(?:-\d{4})?)$")


def _address(employer: str, value: str) -> dict:
    """An employer address in the profile's fields; anything not shaped "street, city, ST 12345" stays in street."""
    m = ADDRESS.match(value.strip())
    return {"employer": employer, **(m.groupdict() if m else {"street": value.strip()})}


def parse_answers(text: str) -> tuple[dict, list[str]]:
    """Profile additions from the answers file, plus a list of what could not be mapped."""
    answers: dict[str, dict] = {}
    contact, employers, addresses, groups = {}, [], [], []
    products = {"yes": [], "no": []}
    unmapped: list[str] = []

    def answer(question, value):
        key = _norm(question)
        if key in answers:
            unmapped.append(f"Older answer replaced by a later one: {answers[key]['question']}")
        answers[key] = {"question": question, "answer": value, "approved": False}

    for heading, lines in _sections(text):
        h = _norm(heading)
        if RULE_SECTION.search(h):
            unmapped.append(f"Section \"{heading}\": {len(lines)} lines (rules or notes, not form answers)")
            continue
        pending = None  # a `- Q:` bullet waiting for its `- A:` bullet
        for line in lines:
            if not BULLET.match(line):
                unmapped.append(f"{heading}: {line}")
                continue
            raw = BULLET.sub("", line, count=1)
            item = _plain(raw)
            if pending and item.startswith("A:"):
                answer(pending, item[2:].strip())
                pending = None
                continue
            if pending:
                unmapped.append(f"{heading}: question without an answer: {pending}")
                pending = None
            if item.startswith("Q:") and " A:" not in item:
                pending = item[2:].strip()
                continue
            pair = _split(raw)
            if pair is None:
                unmapped.append(f"{heading}: {item}")
                continue
            label, value = pair
            label_n = _norm(label)
            if SENSITIVE.search(label_n):
                unmapped.append(f"{heading}: {label} (left out: the agent never enters this)")
            elif h.startswith("contact") and label_n in CONTACT_FIELDS:
                contact[CONTACT_FIELDS[label_n]] = value
            elif h.startswith("contact") and label_n == "name":
                unmapped.append(f"{heading}: name (the profile already holds it)")
            elif label_n in ("current employer", "current employers"):
                employers += [{"name": n.strip(), "mention": "never"} for n in re.split(r"[,;]", value) if n.strip()]
            elif "address" in h and "employer" in h:
                addresses.append(_address(label, value))
                if "street" in addresses[-1] and "city" not in addresses[-1]:
                    unmapped.append(f"{heading}: {label}: address kept whole in street; split city, region and "
                                    "postal code by hand")
            elif "product" in h and _yes_no(value) == "ask":
                unmapped.append(f"{heading}: {label}: marked ask, so it stays off both product lists and is asked")
            elif "product" in h and _yes_no(value):
                products[_yes_no(value)].append(label)
            elif ("competitor" in h or "company group" in h) and "," in value:
                groups.append({"name": label, "companies": [c.strip() for c in value.split(",") if c.strip()]})
            elif "product" in h or "competitor" in h or "company group" in h:
                unmapped.append(f"{heading}: {item}")
            else:
                answer(label, value)
        if pending:
            unmapped.append(f"{heading}: question without an answer: {pending}")

    application = {}
    if answers:
        application["standard_answers"] = list(answers.values())
    if employers:
        application["current_employers"] = employers
    if addresses:
        application["form_answers"] = {"employer_addresses": addresses}
    additions = {}
    if contact:
        additions["user"] = {"contact": contact}
    if any(products.values()):
        additions["background"] = {"products_used": {k: v for k, v in
                                                     (("used", products["yes"]), ("not_used", products["no"])) if v}}
    if application:
        additions["application"] = application
    if groups:
        additions["objectives"] = {"company_groups": groups}
    return additions, unmapped


def _old(row: dict, names: tuple[str, ...]) -> str:
    by_norm = {_norm(k): (v or "").strip() for k, v in row.items() if k}
    return next((by_norm[_norm(n)] for n in names if by_norm.get(_norm(n))), "")


def outreach_rows(new: dict, old: dict) -> tuple[list[dict], str | None]:
    """One old outreach row as rows `jsa nudges` can read, plus the old status if it has no translation.

    The channel becomes "email" only when the address is an email address, so nothing is emailed to a profile link.
    Follow-ups the old setup already sent become nudge rows, so the nudge cap still counts them.
    """
    word = new["status"].lower()
    unknown = None
    if word in OLD_STATUS:
        new["status"] = OLD_STATUS[word]
    elif not word:
        new["status"] = "sent" if new["date"] else "held"
    else:
        unknown = new["status"]
    channel, addr = new["channel"], new["address or link"]
    if "@" in addr and "linkedin" not in addr.lower() and (not channel or "email" in channel.lower()):
        new["channel"] = "email"
    elif "linkedin" in channel.lower() or "linkedin" in addr.lower():
        new["channel"] = "linkedin"
    if new["channel"] != channel and channel:
        new["notes"] = "; ".join(n for n in [new["notes"], f"channel was: {channel}"] if n)
    count = _old(old, FOLLOWUP_COUNT)
    rows = [new]
    if count.isdigit() and new["status"] in ("sent", "replied", "no"):
        date = _old(old, FOLLOWUP_DATE) or new["date"]
        rows += [{**new, "date": date, "status": "nudge", "notes": "imported follow-up"} for _ in range(int(count))]
    return rows, unknown


def convert_csv(path: Path, columns: list[str], sources: dict[str, list[str]], fix=None) -> tuple[list[dict], dict]:
    """Rows in the new column layout, plus notes on how the old columns were used."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        old = [c for c in reader.fieldnames or [] if c]
        rows = list(reader)
    by_norm = {_norm(c): c for c in old}
    picked = {}
    for col in columns:
        for cand in map(_norm, sources[col]):
            if cand in by_norm and by_norm[cand] not in picked.values():
                picked[col] = by_norm[cand]
                break
    dropped = [c for c in old if _norm(c) in ROW_NUMBER_COLUMNS and c not in picked.values()
               and all((r.get(c) or "").strip().isdigit() for r in rows)]
    to_notes = [c for c in old if c not in picked.values() and c not in dropped]
    out, skipped, unknown = [], 0, []
    for row in rows:
        new = {col: (row.get(picked[col]) or "").strip() if col in picked else "" for col in columns}
        if not new["company"]:
            skipped += 1
            continue
        extra = [f"{c}: {row[c].strip()}" for c in to_notes if (row.get(c) or "").strip()]
        new["notes"] = "; ".join([n for n in [new["notes"]] if n] + extra)
        if fix:
            fixed, bad = fix(new, row)
            out += fixed
            unknown += [bad] if bad else []
        else:
            out.append(new)
    info = {"mapped": picked, "into_notes": to_notes, "dropped": dropped,
            "missing": [c for c in columns if c not in picked and c != "notes"], "skipped_no_company": skipped,
            "unknown_status": unknown,
            "rows_in": len(rows)}
    return out, info


def _write_csv(path: Path, columns: list[str], rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columns)
        w.writeheader()
        w.writerows(rows)


def _inside(child: Path, parent: Path) -> bool:
    return child == parent or parent in child.parents


def run(source: Path, out: Path) -> dict:
    """Import `source` into `out`. Returns counts; everything else is in out/import-report.md."""
    src, dest = source.resolve(), out.expanduser().resolve()
    if not src.is_dir():
        raise SystemExit(f"{source} is not a folder.")
    if _inside(dest, src) or _inside(src, dest):
        raise SystemExit("The preview folder must be outside the old setup folder.")
    if _inside(dest, paths.data_home().resolve()):
        raise SystemExit("The preview folder must be outside the job-search-agent data folder.")
    dest.mkdir(parents=True, exist_ok=True)
    for name in OUTPUTS:  # a file left from an earlier run would mix two imports
        (dest / name).unlink(missing_ok=True)

    report = ["# Import report", "", f"Source: {src}", "",
              "Nothing here has been applied. Review each file, then copy what you want into the user's folder "
              "and profile by hand.", ""]
    counts: dict = {}
    handled = {ANSWERS_FILE, OUTREACH_FILE, QUEUE_FILE, ACCOUNTS_DIR}

    answers_path = src / ANSWERS_FILE
    if answers_path.is_file():
        additions, unmapped = parse_answers(answers_path.read_text(encoding="utf-8"))
        header = ("# Profile additions imported from an older setup. Review before copying any of it into profile.yaml.\n"
                  "# standard_answers come in as approved: false; set true once the user confirms each one.\n"
                  "# current_employers come in as mention: never; change to resume_only if the job belongs on the "
                  "resume.\n")
        (dest / "profile-additions.yaml").write_text(
            header + yaml.safe_dump(additions, sort_keys=False, allow_unicode=True, width=100), encoding="utf-8")
        ap = additions.get("application", {})
        counts["profile_fields"] = {
            "standard_answers": len(ap.get("standard_answers", [])),
            "contact": len(additions.get("user", {}).get("contact", {})),
            "current_employers": len(ap.get("current_employers", [])),
            "employer_addresses": len(ap.get("form_answers", {}).get("employer_addresses", [])),
            "products_used": sum(len(v) for v in additions.get("background", {}).get("products_used", {}).values()),
            "company_groups": len(additions.get("objectives", {}).get("company_groups", [])),
        }
        counts["answers_unmapped"] = len(unmapped)
        report += ["## Profile additions (profile-additions.yaml)", ""]
        report += [f"- {k}: {v}" for k, v in counts["profile_fields"].items()]
        if not ap.get("current_employers"):
            report.append("- No current employer is stated as `Current employer: ...`. Add "
                          "`application.current_employers` by hand.")
        report += ["", "### Not mapped from the answers file", ""] + [f"- {u}" for u in unmapped] + [""]
    else:
        report += [f"## {ANSWERS_FILE}", "", "- Not found.", ""]

    for name, filename, columns, sources, fix in (
            ("outreach", OUTREACH_FILE, OUTREACH_COLUMNS, OUTREACH_SOURCES, outreach_rows),
            ("email-queue", QUEUE_FILE, QUEUE_COLUMNS, QUEUE_SOURCES, None)):
        path = src / filename
        report += [f"## {name}.csv (from {filename})", ""]
        if not path.is_file():
            report += ["- Not found.", ""]
            continue
        rows, info = convert_csv(path, columns, sources, fix)
        _write_csv(dest / f"{name}.csv", columns, rows)
        counts[name] = len(rows)
        report.append(f"- {len(rows)} rows written from {info['rows_in']} old rows (follow-ups already sent add rows)."
                      if fix else f"- {len(rows)} of {info['rows_in']} rows written.")
        report += [f"- {new} <- {old}" for new, old in info["mapped"].items()]
        if info["into_notes"]:
            report.append(f"- Old columns kept in notes as `column: value`: {', '.join(info['into_notes'])}")
        if info["dropped"]:
            report.append(f"- Row numbers dropped: {', '.join(info['dropped'])}")
        if info["missing"]:
            report.append(f"- No old column for: {', '.join(info['missing'])} (left blank)")
        if info["skipped_no_company"]:
            report.append(f"- {info['skipped_no_company']} rows skipped: no company")
        if fix:
            report.append("- Statuses translated to sent, nudge, held, bounced, replied or no; follow-ups already "
                          "sent became nudge rows; channel is email only where the address is an email address.")
        if info["unknown_status"]:
            report.append(f"- {len(info['unknown_status'])} rows kept an untranslated status, so `jsa nudges` never "
                          f"nudges them: {', '.join(sorted(set(info['unknown_status'])))}")
        report.append("")

    accounts = src / ACCOUNTS_DIR
    report += [f"## {ACCOUNTS_DIR}/ (application folders)", ""]
    if accounts.is_dir():
        folders = sorted(p for p in accounts.iterdir() if p.is_dir())
        incomplete = [p.name for p in folders
                      if not ((p / "resume.md").is_file() and (p / "cover-letter.md").is_file())]
        counts["application_folders"] = len(folders)
        report.append(f"- {len(folders)} folders; {len(folders) - len(incomplete)} have both resume.md and "
                      "cover-letter.md. Copy them to `<data>/materials/applications/` so the morning routine does "
                      "not prepare those roles again.")
        report += [f"- Missing resume.md or cover-letter.md: {n}" for n in incomplete]
    else:
        report.append("- Not found.")
    report.append("")

    queue_dir = (src / QUEUE_FILE).parent
    others = sorted(p.relative_to(src).as_posix() + ("/" if p.is_dir() else "")
                    for p in [*src.iterdir(), *(queue_dir.iterdir() if queue_dir.is_dir() else [])]
                    if p != queue_dir and p.relative_to(src).as_posix() not in handled and not p.name.startswith("."))
    report += ["## Other files in the old setup (not read)", ""] + [f"- {o}" for o in others] + [""]
    (dest / "import-report.md").write_text("\n".join(report), encoding="utf-8")
    return counts
