"""Application quality: headline facts, products used, saved form answers, posting keywords and links per role."""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from .draftcheck import _numbers
from .evaluate import STOP, _has

# ---- headline facts ----


def headline_facts(prof: dict) -> list[dict]:
    """Verified facts marked headline. An unverified headline is never led with."""
    return [f for f in prof["background"].get("facts", []) if f.get("headline") and f["verified"]]


def _key_numbers(text: str) -> set[str]:
    nums = _numbers(text)
    return {n for n in nums if not re.fullmatch(r"[0-9]", n)} or nums


def headline_warnings(draft: str, prof: dict, kind: str) -> list[dict]:
    """Warn when a cover letter or outreach draft (kind "other") uses none of the headline facts. Never fails the check."""
    heads = headline_facts(prof)
    if kind != "other" or not heads:
        return []
    used = _numbers(draft)
    low = draft.lower()
    for f in heads:
        nums = _key_numbers(f["text"])
        if (nums and nums & used) or (not nums and f["text"].lower() in low):
            return []
    return [{"type": "headline", "problem": "uses none of your headline facts; lead with one, numbers exactly as recorded: "
             + "; ".join(f["text"] for f in heads)}]


# ---- products used ----

def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9+#]", "", name.lower())


def _product(item) -> dict:
    return {"name": item} if isinstance(item, str) else item


ANSWER_LINE = re.compile(r"^\W*product\s+(.+?)\s*:\s*(yes|no)\b", re.I | re.M)


def product_status(prof: dict, name: str, answers: str = "") -> dict:
    """yes, no or ask for a product. The profile's lists come first, then `Product <name>: yes|no` lines in answers.md."""
    key = _norm(name)
    lists = prof["background"].get("products_used", {})
    hits = {status: [_product(i) for i in lists.get(field, []) if _norm(_product(i)["name"]) == key]
            for status, field in (("yes", "used"), ("no", "not_used"))}
    if hits["yes"] and hits["no"]:
        return {"product": name, "status": "ask", "note": "on both the used and the not_used list; ask which is right"}
    for status in ("yes", "no"):
        if hits[status]:
            entry = hits[status][0]
            return {"product": name, "status": status,
                    **{k: entry[k] for k in ("where", "how_much") if entry.get(k)}}
    found = [m.group(2).lower() for m in ANSWER_LINE.finditer(answers) if _norm(m.group(1)) == key]
    if found and len(set(found)) == 1:
        return {"product": name, "status": found[0], "note": "from answers.md"}
    return {"product": name, "status": "ask", "note": "never claim it and never deny it; " + (
        "leave it out, and ask the user only when a form asks about it" if _omit_unknown(prof) else "ask the user")}


def _omit_unknown(prof: dict) -> bool:
    return prof.get("automation", {}).get("morning_routine", {}).get("unknown_product") == "omit"


def product_line(res: dict) -> str:
    extra = [f"{k.replace('_', ' ')}: {res[k]}" for k in ("where", "how_much") if res.get(k)]
    return res["status"] + (f" ({'; '.join(extra)})" if extra else "") + (f" - {res['note']}" if res.get("note") else "")


def read_answers(user_dir: Path) -> str:
    f = user_dir / "answers.md"
    return f.read_text(encoding="utf-8") if f.exists() else ""


# ---- saved form answers ----

def _address(a: dict) -> str:
    region = " ".join(x for x in (a.get("region"), a.get("postal_code")) if x)
    return ", ".join(x for x in (a.get("street"), a.get("city"), region, a.get("country")) if x)


def start_date_rule(prof: dict) -> str:
    sd = prof.get("application", {}).get("form_answers", {}).get("start_date", {})
    policy = sd.get("policy", "earliest_option")
    if policy == "specific_date" and sd.get("date"):
        rule = f"Start date: {sd['date']}, or the first option on or after it."
    elif policy == "ask":
        rule = 'Start date: leave it blank and put it under "Questions for you".'
    else:
        rule = "Start date: the earliest option."
    if sd.get("letter_phrasing"):
        rule += f' In letters, say it word for word as "{sd["letter_phrasing"]}"; never work out a date.'
    return rule


def form_answer_lines(prof: dict) -> list[str]:
    fa = prof.get("application", {}).get("form_answers", {})
    out = [f"Address of {a['employer']}: {_address(a) or 'not saved'}" for a in fa.get("employer_addresses", [])]
    if fa.get("name_pronunciation"):
        out.append(f'Name pronunciation: "{fa["name_pronunciation"]}"')
    return out


# ---- posting keywords ----

GENERIC = STOP | {
    "about", "we", "our", "you", "your", "they", "this", "that", "these", "who", "what", "us", "u.s", "usa", "is",
    "are", "be", "will", "as", "on", "by", "from", "all", "any", "it", "its", "if", "not", "no", "yes", "can", "may",
    "must", "new", "job", "jobs", "role", "position", "team", "company", "work", "working", "requirements",
    "responsibilities", "qualifications", "preferred", "required", "requires", "benefits", "salary", "pay", "remote",
    "hybrid", "onsite", "full-time", "part-time", "day", "days", "shift", "equal", "opportunity", "employer", "eoe",
    "inc", "llc", "co", "ltd", "corp", "year", "years", "experience", "ability", "strong", "excellent", "plus",
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "january", "february", "march",
    "april", "may", "june", "july", "august", "september", "october", "november", "december", "travel",
    "including", "other", "duties", "skills", "knowledge", "level", "based", "per", "hour", "annual", "bonus",
    "pto", "health", "insurance", "dental", "vision", "401k", "paid", "holidays", "vacation", "a", "an",
}
CAPS = re.compile(r"[A-Z][A-Za-z0-9+#&./-]*(?:[ ](?:[A-Z][A-Za-z0-9+#&./-]*|\d+(?![\d.,%+])))*")  # "OSHA 30" too
PHRASE = re.compile(
    r"(?:experience|proficiency|knowledge|familiarity|background|skilled|expertise) (?:with|in|of|using) "
    r"([a-z][a-z0-9 ,+#/-]{2,80}?)(?=[.;:()]|$)"
    r"|years of ([a-z][a-z0-9 +#/-]{2,40}?) experience", re.M)
ROLE_WORDS = {"manager", "engineer", "developer", "director", "coordinator", "specialist", "analyst", "senior", "junior",
              "lead", "staff", "principal", "associate", "assistant", "representative", "officer", "head", "vp",
              "vice", "president", "supervisor", "technician", "consultant", "administrator", "intern"}
REQUIRE_LINE = re.compile(r"require|must|experience|proficien|knowledge|familiar|skill|preferred|certif|licen", re.I)


def _clean(term: str) -> str:
    return term.strip(" .,;:-/").strip()


def _phrase_items(capture: str) -> list[str]:
    """Split "x, y and z" into items, each cut at its first generic word and kept to four words."""
    items = []
    for part in re.split(r",|/|\band\b|\bor\b", capture):
        words = []
        for w in part.split():
            if w in GENERIC:
                break
            words.append(w)
        if words:
            items.append(" ".join(words[:4]))
    return items


def _meaningful(term: str, skip: set[str], title: set[str]) -> bool:
    """False for boilerplate, the company or location, and the role itself ("Project Manager"), but a single skill
    word from the title ("Python" in "Python Developer") stays."""
    words = [w.strip(".") for w in re.findall(r"[a-z0-9+#&./-]+", term.lower())]
    if not words or all(w in GENERIC or w in skip for w in words):
        return False
    return not (set(words) <= title and (len(words) > 1 or words[0] in ROLE_WORDS))


def posting_terms(job: dict, prof: dict, limit: int = 15) -> list[str]:
    """The posting's important skills and terms: profile phrases it mentions, named tools and credentials,
    phrases after "experience with" and the like, and repeated two-word phrases."""
    text = f"{job.get('title', '')}\n{job.get('description', '')}"
    low = text.lower()
    skip = set(re.findall(r"[a-z0-9]+", f"{job.get('company', '')} {job.get('location', '')}".lower()))
    title = set(re.findall(r"[a-z0-9+#&./-]+", (job.get("title") or "").lower()))
    scores: Counter = Counter()
    shown: dict[str, str] = {}

    def add(term: str, points: float) -> None:
        term = _clean(term)
        if len(re.findall(r"[A-Za-z]", term)) < 2 or not _meaningful(term, skip, title):
            return
        k = term.lower()
        shown.setdefault(k, term)
        scores[k] += points

    bg, ob = prof["background"], prof["objectives"]
    candidates = [s for group in (bg.get("skills") or {}).values() for s in group]
    candidates += [c["name"] for c in bg.get("certifications", []) + bg.get("licenses", [])]
    candidates += ob.get("content_keywords", {}).get("prefer", [])
    for phrase in candidates:
        if _has(low, phrase):
            add(phrase, 3)

    for line in text.splitlines():
        bonus = 1 if REQUIRE_LINE.search(line) else 0
        for sentence in re.split(r"(?<=[.!?:;])\s+|^\s*[-*•]\s*", line):
            for m in CAPS.finditer(sentence):
                words = m.group(0).split(" ")
                if m.start() == len(sentence) - len(sentence.lstrip()) and not words[0].isupper():
                    words = words[1:]  # a capital that only starts the sentence
                if words:
                    add(" ".join(words), 1 + bonus)
        for m in PHRASE.finditer(line.lower()):
            for item in _phrase_items(m.group(1) or m.group(2)):
                add(item, 2 + bonus)

    words = re.findall(r"[a-z][a-z0-9+#-]*", low)
    pairs = Counter(f"{a} {b}" for a, b in zip(words, words[1:]) if a not in GENERIC and b not in GENERIC)
    for pair, n in pairs.items():
        if n >= 2:
            add(pair, n)

    kept: list[str] = []
    for k in sorted(scores, key=lambda k: (-scores[k], k)):
        if not any(_has(k, t) or _has(t, k) for t in kept):  # the higher-scored of two overlapping terms wins
            kept.append(k)
    return [shown[k] for k in kept[:limit]]


def _backing(prof: dict) -> list[tuple[str, str]]:
    """(label, text) pairs that can back a term: verified facts, positions, completed education, active credentials
    and skills. Education and credentials marked verified: false don't count."""
    bg = prof["background"]
    out = [(f"fact {f['id']}", f["text"]) for f in bg.get("facts", []) if f["verified"]]
    out += [(f"position {p['title']}", f"{p['title']} {p.get('summary', '')}") for p in bg.get("positions", [])]
    out += [("education", f"{e.get('degree', '')} {e.get('field', '')}") for e in bg.get("education", [])
            if e.get("status", "completed") == "completed" and e.get("verified") is not False]
    out += [("credential", c["name"]) for c in bg.get("certifications", []) + bg.get("licenses", [])
            if c.get("status", "active") == "active" and c.get("verified") is not False]
    out += [(f"skills: {g}", ", ".join(items)) for g, items in (bg.get("skills") or {}).items()]
    return out


def keyword_match(job: dict, prof: dict, draft: str | None = None) -> dict:
    """Which of the posting's terms the profile backs, and which are gaps. Only backed terms are ever suggested."""
    backing = _backing(prof)
    bg = prof["background"]
    unverified = [f["text"].lower() for f in bg.get("facts", []) if not f["verified"]]
    unverified += [f"{c.get('name', '')} {c.get('degree', '')} {c.get('field', '')}".lower()
                   for c in bg.get("certifications", []) + bg.get("licenses", []) + bg.get("education", [])
                   if c.get("verified") is False or c.get("status") in ("in_progress", "incomplete", "planned", "expired")]
    draft_low = (draft or "").lower()
    backed, gaps = [], []
    for term in posting_terms(job, prof):
        by = [label for label, text in backing if _has(text.lower(), term)]
        if by:
            row = {"term": term, "backed_by": by}
            if draft is not None:
                row["in_draft"] = _has(draft_low, term)
            backed.append(row)
        else:
            row = {"term": term}
            if any(_has(t, term) for t in unverified):
                row["note"] = "only in an unconfirmed fact or an unfinished credential: confirm it with the user first"
            if draft is not None:
                row["in_draft"] = _has(draft_low, term)
            gaps.append(row)
    out = {"job": f"{job.get('title', '')} at {job.get('company', '')}", "backed": backed, "gaps": gaps,
           "rule": "Use backed terms only where they are true. A gap only means no exact match: check the verified "
                   "facts before calling it a real gap or taking it out of a draft. Never add a gap term."}
    if draft is not None:
        out["add_to_draft"] = [b["term"] for b in backed if not b["in_draft"]]
        out["unbacked_in_draft"] = [g["term"] for g in gaps if g["in_draft"]]
    return out


# ---- links per role type ----

def links_for(prof: dict, job: dict) -> dict:
    contact = prof["user"].get("contact", {})
    title = (job.get("title") or "").lower()
    for entry in contact.get("links_by_role", []):
        hit = [w for w in entry["match"] if _has(title, w)]
        if hit:
            return {"links": entry["links"], "matched": hit}
    return {"links": [v for v in (contact.get("portfolio"), contact.get("linkedin")) if v], "matched": []}


# ---- morning routine and profile summary text ----

def routine_rules(prof: dict, jsa: str, data: str, name: str) -> str:
    heads = headline_facts(prof)
    lines = []
    if heads:
        lines.append("- Headline facts, strongest first: " + "; ".join(f["text"] for f in heads) + ". Resumes and cover "
                     "letters lead with them and outreach uses one, numbers exactly as recorded.")
    ask = (f"""the resume, letter and outreach say nothing either way about using it, and the
  application is submitted as usual. Only when the form itself asks whether {name} has used the product: record the
  question under "Questions for you" and do not submit that application until {name} answers."""
           if _omit_unknown(prof) else
           f"""put the question at the top of the report under "Questions for you",
  prepare the application, and do not submit it until {name} answers, even with a standing approval to submit.""")
    lines.append(f"""- Products and tools: before any answer, letter or message says {name} has or hasn't used a product, run
  `{jsa} products check "<product>"`. yes: you may say it was used, as recorded. no: answer No or leave it out.
  ask: never claim it and never deny it; {ask}
  Save each answer to {data}/answers.md as a line `Product <name>: yes` or `Product <name>: no`. A role held only
  for a product question is the one exception to never preparing a role twice: once the answer is there, finish it.""")
    return "\n".join(lines)


def routine_form_answers(prof: dict) -> str:
    lines = form_answer_lines(prof)
    return ("   Saved form answers: " + "; ".join(lines) + ".\n") if lines else ""


def summary_lines(prof: dict) -> list[str]:
    out = []
    heads = headline_facts(prof)
    if heads:
        out.append("- Headline facts drafts lead with: " + "; ".join(f["text"] for f in heads))
    pu = prof["background"].get("products_used", {})
    for status, label in (("used", "Products used"), ("not_used", "Products not used")):
        if pu.get(status):
            out.append(f"- {label}: " + ", ".join(
                p["name"] + (f" ({', '.join(p[k] for k in ('where', 'how_much') if p.get(k))})"
                             if p.get("where") or p.get("how_much") else "")
                for p in map(_product, pu[status])))
    if pu:
        out.append("- Any other product: never claimed or denied; " + (
            "left out, and asked only when a form asks" if _omit_unknown(prof) else "asked, and the application waits"))
    template = prof.get("application", {}).get("resume", {}).get("template")
    if template:
        out.append(f"- Resume PDF template: {template}")
    out += [f"- {line}" for line in form_answer_lines(prof)]
    if prof.get("application", {}).get("form_answers", {}).get("start_date"):
        out.append(f"- {start_date_rule(prof)}")
    for entry in prof["user"].get("contact", {}).get("links_by_role", []):
        out.append(f"- Links for {', '.join(entry['match'])} roles: {', '.join(entry['links'])}")
    return out
