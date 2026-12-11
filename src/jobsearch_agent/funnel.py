"""Funnel: what happened to each application, split by the choices that went into it.

An application counts as applied when its status is applied or later, or a note starts "Applied", "Confirmed by
email" or "Rejected". It counts as replied on an interview, an offer, a note starting "Replied", "Interview" or
"Offer", or an outreach.csv row with status "replied". Automated rejections are not replies.
"""
from __future__ import annotations

import csv
import datetime as dt
import re
from collections import Counter
from pathlib import Path

from .evaluate import _has, _tokens
from .tracker import norm_company, norm_title

# Tracker columns the morning routine fills when it prepares an application.
TRACKER_FIELDS = ["channel", "cover_letter", "cover_variant", "outreach_variant"]
CHANNELS = ["company_site", "easy_apply", "job_board", "referral", "email", "other"]
VARIANT_COLUMNS = {"cover_opening": "cover_variant", "outreach_style": "outreach_variant"}
STRATEGY_DEFAULTS = {"no_reply_after": 25, "fit_first_min_applications": 10, "fit_first_max_points": 0.5}
DIMENSIONS = {"role_type": "Role type", "company_group": "Company group", "channel": "Channel",
              "cover_letter": "Cover letter", "contact": "Outreach contact", "variant": "Variant"}

APPLIED_STATUSES = {"applied", "interviewing", "offer", "accepted"}
INTERVIEW_STATUSES = {"interviewing", "offer", "accepted"}
OFFER_STATUSES = {"offer", "accepted"}
NOT_SENT = {"held", "bounced", "queued", "draft", "drafted", "skipped", "failed"}
RECRUITER = re.compile(r"recruit|talent|sourc|people|human resources|\bhr\b", re.I)
FULL_ADJUSTMENT_GAP = 0.25  # a reply rate this far from the overall rate earns the full fit-first points


def strategy(prof: dict) -> dict:
    return {**STRATEGY_DEFAULTS, **prof.get("strategy", {})}


def _notes(row: dict) -> list[str]:
    """Each note's text without its date stamp, lowercased."""
    return [re.sub(r"^\d{4}-\d{2}-\d{2}:\s*", "", n.strip()).lower() for n in (row.get("notes") or "").split(" | ")]


def _noted(row: dict, *prefixes: str) -> bool:
    return any(n.startswith(prefixes) for n in _notes(row))


def role_type(title: str, prof: dict) -> str:
    """The profile's role_types keyword map first, then the closest target title, else "other"."""
    tl = (title or "").lower()
    for rt in prof.get("strategy", {}).get("role_types", []):
        if any(_has(tl, k) for k in rt["keywords"]):
            return rt["name"]
    best, best_t = 0.0, None
    for t in prof["objectives"].get("target_titles", []):
        if t.lower() in tl:
            return t
        tt = _tokens(t)
        overlap = len(tt & _tokens(title)) / len(tt) if tt else 0.0
        if overlap > best:
            best, best_t = overlap, t
    return best_t if best >= 0.5 else "other"


def company_group(company: str, prof: dict) -> str:
    c = norm_company(company)
    for g in prof["objectives"].get("company_groups", []):
        if any(norm_company(m) and re.search(rf"\b{re.escape(norm_company(m))}\b", c) for m in g["companies"]):
            return g["name"]
    return "other"


def _channel(row: dict) -> str:
    if row.get("channel"):
        return row["channel"]
    if any("easy apply" in n for n in _notes(row)):
        return "easy_apply"
    return "unknown"


def _key(company: str, role: str) -> tuple[str, str]:
    return norm_company(company), norm_title(role)


def read_outreach(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [dict(r) for r in csv.DictReader(f)]


def applications(tracker_rows: list[dict], outreach_rows: list[dict], prof: dict) -> list[dict]:
    """One record per applied application: its split values and how far it got."""
    reached: dict[tuple, set] = {}
    replied_by_outreach: set[tuple] = set()
    for o in outreach_rows:
        key = _key(o.get("company", ""), o.get("role", ""))
        status = (re.findall(r"[a-z]+", (o.get("status") or "").lower()) or [""])[0]  # free text: "held: no address"
        if status == "replied":
            replied_by_outreach.add(key)
        if status not in NOT_SENT:
            reached.setdefault(key, set()).add("recruiter" if RECRUITER.search(o.get("title") or "") else "manager")
    apps = []
    for r in tracker_rows:
        status = r.get("status", "")
        if status not in APPLIED_STATUSES and not _noted(r, "applied", "confirmed by email", "rejected"):
            continue
        key = _key(r.get("company", ""), r.get("role", ""))
        offer = status in OFFER_STATUSES or _noted(r, "offer")
        interview = offer or status in INTERVIEW_STATUSES or _noted(r, "interview")
        people = reached.get(key, set())
        variants = [f"{kind}: {r[col]}" for kind, col in VARIANT_COLUMNS.items() if r.get(col)]
        apps.append({
            "id": r.get("id"), "company": r.get("company"), "role": r.get("role"),
            "role_type": role_type(r.get("role", ""), prof), "company_group": company_group(r.get("company", ""), prof),
            "channel": _channel(r), "cover_letter": r.get("cover_letter") or "unknown",
            "contact": "both" if len(people) == 2 else next(iter(people), "none"),
            "variant": variants,
            "replied": interview or _noted(r, "replied") or key in replied_by_outreach,
            "interview": interview, "offer": offer,
        })
    return apps


def _segment(name: str, apps: list[dict]) -> dict:
    n = len(apps)
    replied, interview, offer = (sum(a[k] for a in apps) for k in ("replied", "interview", "offer"))
    return {"name": name, "applied": n, "replied": replied, "interview": interview, "offer": offer,
            "reply_rate": round(replied / n, 3) if n else 0.0, "interview_rate": round(interview / n, 3) if n else 0.0}


def _split(apps: list[dict], dim: str) -> list[dict]:
    groups: dict[str, list] = {}
    for a in apps:
        for v in (a[dim] if isinstance(a[dim], list) else [a[dim]]):
            groups.setdefault(v, []).append(a)
    return sorted((_segment(k, v) for k, v in groups.items()), key=lambda s: (-s["applied"], s["name"]))


def no_reply_flags(totals: dict, by: dict, threshold: int) -> list[str]:
    """Groups and role types with `threshold`+ applications and no replies, each with a way to change course."""
    flags = []
    if totals["applied"] >= threshold and not totals["replied"]:
        flags.append(f"All applications: {totals['applied']} sent and no replies. Stop and change course: different "
                     "titles or search terms, reach the hiring manager before applying, or ask for referrals.")
    advice = {"role_type": "try other titles or search terms for this kind of role, or tailor the resume harder",
              "company_group": "move effort to groups that reply, or reach the hiring manager before applying"}
    for dim, tip in advice.items():
        for s in by[dim]:
            if threshold <= s["applied"] < totals["applied"] and not s["replied"]:  # all of them: said above
                flags.append(f"{DIMENSIONS[dim]} '{s['name']}': {s['applied']} applications and no replies. "
                             f"Change course: {tip}.")
    return flags


def summarize(apps: list[dict], prof: dict) -> dict:
    by = {dim: _split(apps, dim) for dim in DIMENSIONS}
    totals = _segment("all", apps)
    return {"totals": totals, "by": by, "flags": no_reply_flags(totals, by, strategy(prof)["no_reply_after"])}


def markdown(summary: dict) -> str:
    t = summary["totals"]
    out = [f"# Funnel ({dt.date.today().isoformat()})", ""]
    if summary["flags"]:
        out += ["## Change course", *[f"- {f}" for f in summary["flags"]], ""]
    out += [f"All applications: {t['applied']} applied, {t['replied']} replied ({t['reply_rate']:.0%}), "
            f"{t['interview']} interviews ({t['interview_rate']:.0%}), {t['offer']} offers.",
            "A reply is an interview, an offer, or a person writing back; automated rejections don't count.", ""]
    for dim, label in DIMENSIONS.items():
        segs = summary["by"][dim]
        if not segs:
            continue
        out += [f"## By {label.lower()}", "",
                f"| {label} | Applied | Replied | Reply rate | Interviews | Interview rate | Offers |",
                "|---|---|---|---|---|---|---|"]
        out += [f"| {s['name']} | {s['applied']} | {s['replied']} | {s['reply_rate']:.0%} | {s['interview']} | "
                f"{s['interview_rate']:.0%} | {s['offer']} |" for s in segs]
        out.append("")
    return "\n".join(out)


# ---- B3: variants ----

def pick_variant(prof: dict, tracker_rows: list[dict], kind: str) -> dict:
    """The least-used variant of this kind, so variants stay balanced; ties go to the profile's order."""
    options = [v for v in prof.get("application", {}).get("variants", []) if v["kind"] == kind]
    if not options:
        raise ValueError(f"No {kind} variants in the profile's application.variants")
    used = Counter(r.get(VARIANT_COLUMNS[kind]) for r in tracker_rows)
    best = min(options, key=lambda v: used[v["id"]])
    return {**best, "used": used[best["id"]], "record_with": f"--set {VARIANT_COLUMNS[kind]}={best['id']}"}


# ---- B4: fit-first ranking ----

def fit_stats(apps: list[dict]) -> dict | None:
    """Reply counts by company group and role type, for `fit_adjustments`. None without applications."""
    if not apps:
        return None
    stats = {"overall": sum(a["replied"] for a in apps) / len(apps)}
    for dim in ("company_group", "role_type"):
        stats[dim] = {s["name"]: (s["applied"], s["replied"]) for s in _split(apps, dim)}
    return stats


def fit_adjustments(job: dict, prof: dict, stats: dict | None) -> list[tuple[float, str]]:
    """Small score changes from observed reply rates, once a group has enough applications to judge."""
    if not stats:
        return []
    cfg = strategy(prof)
    found = {"company_group": company_group(job.get("company", ""), prof),
             "role_type": role_type(job.get("title", ""), prof)}
    out = []
    for dim, name in found.items():
        n, replied = stats[dim].get(name, (0, 0))
        if n < cfg["fit_first_min_applications"]:
            continue
        rate = replied / n
        gap = max(-1.0, min(1.0, (rate - stats["overall"]) / FULL_ADJUSTMENT_GAP))
        points = round(gap * cfg["fit_first_max_points"], 2)
        if points:
            out.append((points, f"fit-first: {DIMENSIONS[dim].lower()} '{name}' got replies to {replied} of {n} "
                                f"applications ({rate:.0%}) vs {stats['overall']:.0%} overall"))
    return out
