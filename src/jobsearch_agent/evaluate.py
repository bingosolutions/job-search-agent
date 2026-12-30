"""Deterministic, explainable job scoring driven entirely by the user profile.

Pipeline: hard filters -> weighted criteria (each 0..1) -> adjustments -> caps.
Unknown data scores a neutral 0.5 and is listed in `unknowns` so Claude (or the
user) can check it. This baseline is a "rule score"; Claude records its own
judgement separately as the fit score.
"""
from __future__ import annotations

import re

STOP = {"and", "or", "of", "the", "a", "an", "for", "to", "in", "at", "with", "&", "-", "/", "i", "ii", "iii"}
LEVEL_WORDS = [
    ("executive", r"\b(chief|ceo|cfo|coo|cto|cmo|president|evp|svp)\b"),
    ("vp", r"\b(vp|vice president)\b"),
    ("director", r"\b(director|head of)\b"),
    ("manager", r"\bmanager\b"),
    ("lead", r"\b(lead|principal|staff)\b"),
    ("senior", r"\b(senior|sr\.?)\b"),
    ("intern", r"\b(intern|internship|co-op)\b"),
    ("entry", r"\b(junior|jr\.?|entry[- ]level|graduate|new grad|trainee|apprentice|assistant)\b"),
    ("associate", r"\bassociate\b"),
]
SIZE_WORDS = {"startup": "startup", "small": "small", "mid": "mid", "large": "large", "enterprise": "enterprise"}


def _tokens(s: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9+#]+", (s or "").lower()) if t not in STOP}


def _has(text: str, phrase: str) -> bool:
    p = phrase.lower().strip()
    if not p:
        return False
    if re.fullmatch(r"[a-z0-9 ]+", p):
        return re.search(r"\b" + re.escape(p) + r"\b", text) is not None
    return p in text


def _hits(text: str, phrases) -> list[str]:
    t = (text or "").lower()
    return [p for p in phrases or [] if _has(t, p)]


def _get(job: dict, field: str):
    if field in job:
        return job[field]
    return (job.get("extra") or {}).get(field)


def rule_matches(rule: dict, job: dict) -> bool:
    """True when the job meets the rule's condition. Missing data never matches (except op=missing)."""
    val, op, target = _get(job, rule["field"]), rule["op"], rule.get("value")
    if op == "missing":
        return val in (None, "", [])
    if val in (None, ""):
        return False
    if op in ("contains_any", "not_contains_any"):
        hit = bool(_hits(str(val), target if isinstance(target, list) else [target]))
        return hit if op == "contains_any" else not hit
    if op == "equals":
        return str(val).lower() == str(target).lower()
    if op in ("in", "not_in"):
        inside = str(val).lower() in [str(x).lower() for x in target]
        return inside if op == "in" else not inside
    try:
        v, t = float(val), float(target)
    except (TypeError, ValueError):
        return False
    return {"lt": v < t, "lte": v <= t, "gt": v > t, "gte": v >= t}[op]


def _rule_text(rule: dict) -> str:
    return rule.get("reason") or f"{rule['field']} {rule['op']} {rule.get('value')}"


# ---- built-in criteria: each returns (score 0..1 or None for unknown, explanation) ----

def c_title(job, prof):
    title = job.get("title", "")
    tl = title.lower()
    best, best_t = 0.0, None
    for t in prof["objectives"]["target_titles"]:
        if t.lower() in tl or tl in t.lower():
            return 1.0, f"title matches target '{t}'"
        tt = _tokens(t)
        if tt:
            ov = len(tt & _tokens(title)) / len(tt)
            if ov > best:
                best, best_t = ov, t
    if best_t is None or best == 0:
        return 0.0, "title doesn't resemble any target title"
    return round(best, 2), f"title partially matches '{best_t}' ({best:.0%} of its words)"


def c_content(job, prof):
    kw = prof["objectives"].get("content_keywords", {})
    text = f"{job.get('title', '')} {job.get('description', '')}"
    if not job.get("description"):
        return None, "no description to judge the work"
    pos, neg = _hits(text, kw.get("prefer")), _hits(text, kw.get("avoid"))
    if not kw.get("prefer") and not kw.get("avoid"):
        return None, "no content keywords configured"
    score = max(0.0, min(1.0, 0.4 + 0.15 * min(len(pos), 4) - 0.2 * min(len(neg), 3)))
    parts = []
    if pos:
        parts.append(f"wanted work: {', '.join(pos[:8])}")
    if neg:
        parts.append(f"unwanted work: {', '.join(neg[:3])}")
    return score, "; ".join(parts) or "no preferred-work keywords found"


_US_WORDS = {"us", "usa", "u s", "united states", "americas", "north america", "na", "nationwide"}
_ANYWHERE = {"anywhere", "global", "worldwide"}
_FILLER = re.compile(r"\b(remote|friendly|first|eligible|travel|required|option|optional|fully|100|based|only|or|and|in|the|within|hybrid|work|from|home)\b")


def _remote_fit(job, loc, home_country=None):
    """How well a job fits a 'Remote' target: 1 open to the candidate, 0.5 unclear, 0 remote somewhere else.

    A posting that says "Remote" but ties it to another place ("Remote - California", "Ontario - Remote")
    is not open to someone who lives outside that place.
    """
    jl = (job.get("location") or "").lower()
    flagged = job.get("work_arrangement") == "remote"
    if not jl:
        return 1.0 if flagged else 0.0
    scope = (loc.get("remote_scope") or home_country or "US").lower().replace(".", " ").strip()
    ok = _ANYWHERE | {scope} | {a.lower().replace(".", " ").strip() for a in loc.get("aliases", [])}
    if scope in ("us", "usa", "u s a", "united states", "united states of america"):
        ok |= _US_WORDS
    best = 0.0
    for seg in re.split(r"[;|]|\bor\b", jl):
        rest = re.sub(r"\s+", " ", _FILLER.sub(" ", re.sub(r"[^a-z0-9 ]", " ", seg.replace(".", " ")))).strip()
        in_scope = any(re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", rest) for w in ok if w)
        if "remote" in seg:
            best = max(best, 1.0 if (not rest or in_scope) else 0.0)
        elif flagged and in_scope:
            best = max(best, 1.0)
    if best == 0.0 and flagged and "remote" not in jl:
        return 0.5  # marked remote, but the listed location is a specific place: needs a look
    return best


def _location_hit(job, loc, home_country=None):
    """Return 0..1: how well the job's location matches this target location."""
    jl = (job.get("location") or "").lower()
    names = [loc["name"]] + loc.get("aliases", [])
    if loc["name"].lower() == "remote":
        return _remote_fit(job, loc, home_country)
    return 1.0 if any(n.lower() in jl for n in names if n) else 0.0


def c_location(job, prof):
    locs = prof["objectives"].get("locations", [])
    if not locs:
        return None, "no locations configured"
    if not job.get("location") and job.get("work_arrangement") in (None, "unknown"):
        return None, "location not stated"
    weights = {"primary": 1.0, "secondary": 0.75, "acceptable": 0.5}
    best = None
    for loc in locs:
        fit = _location_hit(job, loc, (prof["user"].get("location") or {}).get("country"))
        if fit:
            w = weights.get(loc.get("priority", "acceptable"), 0.5) * fit
            if best is None or w > best[0]:
                best = (w, loc["name"], fit, loc.get("priority", "acceptable"))
    if best:
        if best[2] < 1:
            return best[0], f"marked remote but listed in {job.get('location')}: check that it is open to you"
        return best[0], f"in {best[1]} ({best[3]} area)"
    reloc = prof["objectives"].get("relocation", {})
    if reloc.get("willing"):
        return 0.25, f"outside target areas ({job.get('location')}); would need relocation"
    return 0.0, f"outside target areas ({job.get('location')})"


def _annual(v, period):
    if v is None:
        return None
    mult = {"hour": 2080, "day": 260, "week": 52, "month": 12}.get((period or "year"), 1)
    return v * mult


def c_compensation(job, prof):
    comp = prof["objectives"].get("compensation", {})
    floor, target = comp.get("base_min"), comp.get("base_target")
    for o in comp.get("location_overrides", []):
        if o["location"].lower() in (job.get("location") or "").lower():
            floor, target = o.get("base_min", floor), o.get("base_target", target)
            break
    if floor is None and target is None:
        return None, "no pay floor configured"
    want_period = comp.get("period", "year")
    hi = job.get("pay_max") if job.get("pay_max") is not None else job.get("pay_min")
    if hi is None:
        return None, "pay not posted"
    hi_a = _annual(hi, job.get("pay_period"))
    floor_a, target_a = _annual(floor, want_period), _annual(target, want_period)
    if floor_a is not None and hi_a < floor_a:
        return 0.0, f"top of posted pay ({hi:,.0f}) is below your floor"
    if target_a is None or hi_a >= target_a:
        return 1.0, f"posted pay reaches your target ({job.get('pay_text') or f'{hi:,.0f}'})"
    lo = floor_a if floor_a is not None else 0
    frac = (hi_a - lo) / (target_a - lo) if target_a > lo else 1
    return round(0.5 + 0.5 * frac, 2), "posted pay clears the floor but is under target"


def _detect_level(title):
    t = (title or "").lower()
    for level, rx in LEVEL_WORDS:
        if re.search(rx, t):
            return level
    return None


def c_seniority(job, prof):
    sen = prof["objectives"].get("seniority", {})
    if not sen:
        return None, "no seniority preferences"
    notes, scores = [], []
    yrs = job.get("years_required")
    mx, stretch, mn = sen.get("max_years_required"), sen.get("stretch_years") or 0, sen.get("min_years_required")
    if yrs is not None and mx is not None:
        if yrs <= mx:
            scores.append(1.0); notes.append(f"asks {yrs:g} yrs (within your range)")
        elif yrs <= mx + stretch:
            scores.append(0.5); notes.append(f"asks {yrs:g} yrs (stretch)")
        else:
            scores.append(0.0); notes.append(f"asks {yrs:g} yrs (too senior)")
    if yrs is not None and mn is not None and yrs < mn:
        scores.append(0.3); notes.append(f"asks only {yrs:g} yrs (likely too junior)")
    lvl = _detect_level(job.get("title"))
    if lvl and sen.get("levels"):
        ok = lvl in sen["levels"]
        scores.append(1.0 if ok else 0.2)
        notes.append(f"title reads as {lvl}-level" + ("" if ok else " (not a level you're targeting)"))
    if not scores:
        return None, "years required not stated"
    return min(scores), "; ".join(notes)


def c_company(job, prof):
    ob = prof["objectives"]
    name = (job.get("company") or "").lower()
    if any(c.lower() in name for c in ob.get("companies_target", []) if c):
        return 1.0, "on your target-company list"
    pref = ob.get("company_size_preference", [])
    size = (job.get("company_size") or "").lower()
    if pref and "any" not in pref and size:
        hit = any(p in size for p in pref)
        return (0.8, f"company size '{size}' matches preference") if hit else (0.3, f"company size '{size}' isn't preferred")
    return None, "no company signal"


def c_travel(job, prof):
    tr = prof["objectives"].get("travel", {})
    pct = job.get("travel_percent")
    if not tr:
        return None, "no travel preference"
    if pct is None:
        return None, "travel not stated"
    mx, pref = tr.get("max_percent"), tr.get("preference", "neutral")
    if mx is not None and pct > mx:
        return 0.0, f"{pct:g}% travel exceeds your max {mx:g}%"
    if pref == "seek":
        return min(1.0, 0.4 + pct / 100), f"{pct:g}% travel (you want travel)"
    if pref == "avoid":
        return max(0.0, 1 - pct / 50), f"{pct:g}% travel (you prefer little)"
    return 1.0, f"{pct:g}% travel is acceptable"


def c_arrangement(job, prof):
    want = prof["objectives"].get("work_arrangements", [])
    arr = job.get("work_arrangement") or "unknown"
    if not want:
        return None, "no arrangement preference"
    if arr == "unknown":
        return None, "remote/onsite not stated"
    return (1.0, f"{arr} matches") if arr in want else (0.0, f"{arr} isn't an arrangement you accept")


def c_industry(job, prof):
    ob = prof["objectives"]
    text = f"{job.get('company', '')} {job.get('title', '')} {job.get('description', '')}"
    bad = _hits(text, ob.get("industries_avoid"))
    if bad:
        return 0.0, f"industry you avoid: {', '.join(bad)}"
    good = _hits(text, ob.get("target_industries"))
    if good:
        return 1.0, f"target industry: {', '.join(good[:3])}"
    return None, "industry unclear"


def c_custom(job, prof, crit):
    text = f"{job.get('title', '')} {job.get('company', '')} {job.get('location', '')} {job.get('description', '')}"
    pos, neg = _hits(text, crit.get("positive_signals")), _hits(text, crit.get("negative_signals"))
    if not pos and not neg:
        return None, "no signals found"
    score = max(0.0, min(1.0, 0.5 + 0.25 * len(pos) - 0.3 * len(neg)))
    bits = ([f"+ {', '.join(pos[:3])}"] if pos else []) + ([f"- {', '.join(neg[:3])}"] if neg else [])
    return score, " ".join(bits)


BUILTINS = {"title": c_title, "content": c_content, "location": c_location, "compensation": c_compensation,
            "seniority": c_seniority, "company": c_company, "travel": c_travel, "arrangement": c_arrangement,
            "industry": c_industry}


def _with_derived(job: dict) -> dict:
    """Add period-normalized pay fields so rules can compare hourly and annual postings safely."""
    j = dict(job)
    for side in ("min", "max"):
        v = job.get(f"pay_{side}")
        annual = _annual(v, job.get("pay_period"))
        j[f"pay_{side}_annual"] = annual
        j[f"pay_{side}_hourly"] = None if annual is None else round(annual / 2080, 2)
    return j


# Phrases a posting uses when the application itself asks for a video of the applicant.
_VIDEO = re.compile(r"\b((submit|include|attach|upload|send|record|share) (a|an|your) (short |brief |quick )?"
                    r"video (introduction|intro|cover letter|resume)"
                    r"|one[- ]way video|(asynchronous|async|pre-?recorded) video interview"
                    r"|record yourself[^.]{0,40}\bvideo|video (of|about) yourself"
                    r"|(include|submit|attach|upload) a (short |brief |quick )?video[^.]{0,40}\b(with|as part of) your application)",
                    re.I)


def needs_video(job: dict) -> bool:
    """True when the job says its application needs a video: the video_required field, else the description."""
    if job.get("video_required") is not None:
        return bool(job["video_required"])
    return bool(_VIDEO.search(job.get("description") or ""))


# Phrases that say the job pays nothing but commission.
_COMMISSION_ONLY = re.compile(r"\b(100\s?(%|percent)\s+commission|commissions?([- ]based)?[- ]only"
                              r"|(straight|fully|purely)[- ]commission)", re.I)
_NEGATED = re.compile(r"(\b(not|no|non|never|without|rather than|instead of)|n['’]t)[\s-]+"
                      r"((a|an|on|just|strictly|offer|pay|paid|have|any)\s+){0,3}$", re.I)
_NOT_1099 = re.compile(r"\b(not|no|never)( an?)? (1099|independent contractor)", re.I)


def says_commission_only(text: str) -> bool:
    return any(not _NEGATED.search(text[max(0, m.start() - 40):m.start()]) for m in _COMMISSION_ONLY.finditer(text))


def commission_only(job: dict) -> bool:
    """True when the job pays commission only: the commission_only field, else the description."""
    if job.get("commission_only") is not None:
        return bool(job["commission_only"])
    return says_commission_only(job.get("description") or "")


def worker_type(job: dict) -> str | None:
    """"w2" or "1099": the worker_type field, else the description; None when it says neither, or both."""
    if job.get("worker_type"):
        return job["worker_type"]
    text = _NOT_1099.sub(" ", job.get("description") or "")
    w2 = re.search(r"\bw-?2\b", text, re.I)
    contractor = re.search(r"\b1099\b|\bindependent contractor", text, re.I)
    if bool(w2) == bool(contractor):
        return None
    return "w2" if w2 else "1099"


def over_limits(job: dict, prof: dict) -> list[str]:
    """Why a job is past the profile's pay floor or years cap. It lowers the score; it does not exclude the job."""
    out = []
    pay, why = c_compensation(job, prof)
    if pay == 0:
        out.append(why)
    sen, yrs = prof["objectives"].get("seniority", {}), job.get("years_required")
    if yrs is not None and sen.get("max_years_required") is not None:
        most = sen["max_years_required"] + (sen.get("stretch_years") or 0)
        if yrs > most:
            out.append(f"asks {yrs:g} yrs, over your limit of {most:g}")
    return out


def evaluate(job: dict, prof: dict, fit_stats: dict | None = None) -> dict:
    """fit_stats: observed reply rates from `funnel.fit_stats`, for the fit-first adjustment."""
    from .funnel import fit_adjustments
    ob, ev = prof["objectives"], prof["evaluation"]
    job = _with_derived(job)
    excluded = []
    company = (job.get("company") or "").lower()
    for c in ob.get("companies_avoid", []):
        if c and c.lower() in company:
            excluded.append(f"company on your avoid list ({c})")
    for emp in prof.get("application", {}).get("current_employers", []):
        if re.search(r"(?<![a-z0-9])" + re.escape(emp["name"].lower()) + r"(?![a-z0-9])", company):
            excluded.append(f"your current employer ({emp['name']})")
    bad_title = _hits(job.get("title", ""), ob.get("title_keywords_exclude"))
    if bad_title:
        excluded.append(f"title contains excluded word(s): {', '.join(bad_title)}")
    bad_industry = _hits(f"{job.get('company', '')} {job.get('title', '')} {job.get('description', '')}",
                         ob.get("industries_avoid"))
    if bad_industry:
        excluded.append(f"industry you avoid: {', '.join(bad_industry)}")
    for rule in ev.get("hard_filters", []):
        if rule_matches(rule, job):
            excluded.append(_rule_text(rule))
    options = prof.get("automation", {}).get("morning_routine", {})
    if options.get("skip_video_applications") and needs_video(job):
        excluded.append("the application needs a video of you (skip_video_applications)")
    commission_rule = options.get("commission_only", "filters")
    check_worker_type = False
    if commission_rule != "filters" and commission_only(job):
        if commission_rule == "never":
            excluded.append("commission-only pay (commission_only: never)")
        elif worker_type(job) == "1099":
            excluded.append("commission-only pay on a 1099 (commission_only: w2_only)")
        else:
            check_worker_type = worker_type(job) is None

    breakdown, unknowns, total_w, acc = [], [], 0.0, 0.0
    for crit in ev["criteria"]:
        fn = BUILTINS.get(crit["id"])
        score, why = fn(job, prof) if fn else c_custom(job, prof, crit)
        label = crit.get("label") or crit["id"]
        w = crit["weight"]
        if score is None:
            unknowns.append(f"{label}: {why}")
            score_used = 0.5
        else:
            score_used = score
        total_w += w
        acc += w * score_used
        breakdown.append({"criterion": label, "weight": w, "score": None if score is None else round(score, 2), "why": why})

    # Facts the profile cares about but the posting doesn't state, even when no criterion scores them.
    unknown_text = " ".join(unknowns).lower()
    checks = [
        ("pay", ob.get("compensation", {}).get("base_min") is not None and job.get("pay_max") is None and job.get("pay_min") is None,
         "pay: not posted"),
        ("years", bool(ob.get("seniority")) and job.get("years_required") is None, "years required: not stated"),
        ("remote", set(ob.get("work_arrangements") or ["remote", "hybrid", "onsite"]) != {"remote", "hybrid", "onsite"}
         and job.get("work_arrangement") in (None, "unknown"), "remote/onsite: not stated"),
        ("travel", (ob.get("travel") or {}).get("max_percent") is not None and job.get("travel_percent") is None,
         "travel: not stated"),
    ]
    for key, missing, text in checks:
        if missing and key not in unknown_text:
            unknowns.append(text)
    if check_worker_type:
        unknowns.append("commission-only pay: W-2 or 1099 not stated")

    raw = 10 * acc / total_w if total_w else 0.0
    weighted = raw
    notes = []
    for adj in ev.get("adjustments", []):
        if rule_matches(adj, job):
            raw += adj["points"]
            notes.append(f"{adj['points']:+g}: {_rule_text(adj)}")
    for points, why in fit_adjustments(job, prof, fit_stats):
        raw += points
        notes.append(f"{points:+g}: {why}")
    for cap in ev.get("caps", []):
        if rule_matches(cap, job) and raw > cap["max_score"]:
            raw = cap["max_score"]
            notes.append(f"capped at {cap['max_score']:g}: {_rule_text(cap)}")
    if raw > 10:
        notes.append(f"clipped from {raw:.1f} to the 10-point maximum")
    score = float(round(max(0.0, min(10.0, float(raw))), 1))

    if excluded:
        verdict = "excluded"
    elif score >= ev.get("strong_match_threshold", 8):
        verdict = "strong"
    elif score >= ev.get("recommend_threshold", 6):
        verdict = "recommend"
    else:
        verdict = "weak"
    return {"title": job.get("title"), "company": job.get("company"), "url": job.get("url"),
            "rule_score": score, "weighted_score": round(weighted, 2), "verdict": verdict, "excluded_because": excluded,
            "over_limits": over_limits(job, prof),
            "breakdown": breakdown, "adjustments_and_caps": notes, "unknowns": unknowns,
            "verified": bool(job.get("verified"))}
