"""Load, validate, create, approve and summarize user profiles."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import jsonschema
import yaml

from . import interviews, paths, quality
from .evaluate import says_commission_only

REQUIRED_APPROVALS = [
    "submit_application", "send_message", "contact_person",
    "share_personal_data", "accept_offer", "make_commitment",
]
MORNING_DEFAULTS = {"applications_per_day": 10, "emails_per_day": 35,
                    "linkedin_profile_visits": 10, "bounce_stop_percent": 10, "linkedin_invites_per_run": 20,
                    "outreach_contacts": "manager_and_recruiter", "cold_email": True, "unknown_product": "hold",
                    "skip_video_applications": False, "interview_booking": "ask",
                    "keep_going_until_target": False, "commission_only": "filters", "approved_terms_platforms": []}
BUILTIN_CRITERIA = {"title", "content", "location", "compensation", "seniority",
                    "company", "travel", "arrangement", "industry"}


def load(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        try:
            data = yaml.safe_load(f)
        except yaml.YAMLError as e:
            mark = getattr(e, "problem_mark", None)
            where = f" (line {mark.line + 1}, column {mark.column + 1})" if mark else ""
            raise ValueError(f"{path} is not valid YAML{where}: {getattr(e, 'problem', e)}") from None
    if not isinstance(data, dict):
        raise ValueError(f"{path} is not a YAML mapping")
    return data


def save(profile: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".yaml.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        yaml.safe_dump(profile, f, sort_keys=False, allow_unicode=True, width=100)
    tmp.replace(path)


def schema() -> dict:
    with open(paths.SCHEMA_DIR / "user-profile.schema.json", encoding="utf-8") as f:
        return json.load(f)


def validate(profile: dict) -> list[str]:
    """Return a list of problems (empty = valid). Schema errors plus semantic checks."""
    errors = []
    validator = jsonschema.Draft202012Validator(schema())
    for err in sorted(validator.iter_errors(profile), key=lambda e: list(e.path)):
        loc = "/".join(str(p) for p in err.path) or "(root)"
        errors.append(f"{loc}: {err.message}")
    if errors:
        return errors

    bg = profile["background"]
    fact_ids = [f["id"] for f in bg.get("facts", [])]
    dupes = {i for i in fact_ids if fact_ids.count(i) > 1}
    if dupes:
        errors.append(f"background/facts: duplicate ids {sorted(dupes)}")
    for pos in bg.get("positions", []):
        for fid in pos.get("fact_ids", []):
            if fid not in fact_ids:
                errors.append(f"background/positions: '{pos['title']}' references unknown fact '{fid}'")

    variant_ids = [v["id"] for v in profile.get("application", {}).get("variants", [])]
    if len(set(variant_ids)) < len(variant_ids):
        errors.append("application/variants: ids must be unique")

    crit = profile["evaluation"]["criteria"]
    if sum(c["weight"] for c in crit) <= 0:
        errors.append("evaluation/criteria: weights must sum to more than 0")
    for c in crit:
        if c["id"] not in BUILTIN_CRITERIA and not (c.get("positive_signals") or c.get("negative_signals")):
            errors.append(f"evaluation/criteria: custom criterion '{c['id']}' needs positive_signals or negative_signals")

    standing = profile["permissions"].get("standing_approvals", [])
    if set(standing) & {"email_outreach", "rejection_thank_you", "follow_up_email"} and \
            not profile.get("automation", {}).get("morning_routine", {}).get("sender_email"):
        errors.append("automation/morning_routine: standing email approvals need sender_email")

    au = profile.get("automation", {})
    if au.get("morning_routine", {}).get("commission_only") == "w2_only":
        for rule in profile["evaluation"].get("hard_filters", []):
            values = rule.get("value") if isinstance(rule.get("value"), list) else [rule.get("value")]
            if rule["op"] == "contains_any" and any(says_commission_only(str(v)) for v in values):
                errors.append("evaluation/hard_filters: a filter drops every commission-only posting, so "
                              "commission_only: w2_only would do nothing; remove those phrases or the option")
    if au.get("morning_routine", {}).get("interview_booking") == "auto":
        cals = profile["user"].get("availability", {}).get("calendars", [])
        writes = [c for c in cals if c.get("write")]
        if au.get("integrations", {}).get("calendar", "none") == "none":
            errors.append("automation/morning_routine: interview_booking auto needs automation.integrations.calendar")
        if len(writes) != 1 or writes[0]["kind"] == "work":
            errors.append("user/availability/calendars: interview_booking auto needs exactly one personal calendar "
                          "with write: true")
        if not profile["user"].get("availability", {}).get("windows"):
            errors.append("user/availability/windows: interview_booking auto needs the hours interviews may be booked")
        if not profile["user"].get("availability", {}).get("timezone"):
            errors.append("user/availability/timezone: interview_booking auto needs a named time zone, such as "
                          "America/Chicago, so the hours stay right when the clocks change")
    availability = profile["user"].get("availability", {})
    if availability.get("timezone"):
        try:
            interviews.zone(availability["timezone"])
        except ValueError as e:
            errors.append(f"user/availability/timezone: {e}")
    for blocked in availability.get("blocked_dates", []):
        try:
            interviews.date_range(blocked)
        except ValueError as e:
            errors.append(f"user/availability/blocked_dates: {blocked}: {e}")

    if profile["profile_status"] == "approved":
        blocking = [g for g in profile.get("gaps", []) if g.get("blocking")]
        if blocking:
            errors.append(f"profile is approved but has blocking gaps: {[g['field'] for g in blocking]}")
        if not profile.get("approved_at"):
            errors.append("profile is approved but approved_at is empty")
    return errors


def new_skeleton(user_id: str, name: str) -> dict:
    """A minimal draft profile the onboarding interview fills in."""
    today = dt.date.today().isoformat()
    return {
        "schema_version": 1,
        "profile_status": "draft",
        "approved_at": None,
        "user": {"id": user_id, "name": name},
        "background": {"summary": "", "years_experience": None, "education": [], "certifications": [],
                       "licenses": [], "skills": {}, "positions": [], "facts": [], "documents": []},
        "objectives": {"summary": "", "target_titles": ["TBD"], "locations": [], "work_arrangements": [],
                       "compensation": {"currency": "USD", "period": "year", "base_min": None, "base_target": None}},
        "evaluation": {
            "recommend_threshold": 6, "strong_match_threshold": 8, "hard_filters": [],
            "criteria": [
                {"id": "title", "weight": 3}, {"id": "content", "weight": 2}, {"id": "location", "weight": 3},
                {"id": "compensation", "weight": 2}, {"id": "seniority", "weight": 2},
                {"id": "arrangement", "weight": 1}, {"id": "company", "weight": 1},
            ],
            "caps": [], "adjustments": [],
        },
        "search": {"queries": [], "recency_days": 14, "sources": [], "job_boards": ["linkedin", "indeed"],
                   "frequency": "on_demand"},
        "application": {"resume": {"tailoring": "light"}, "cover_letter": {"when": "when_required"},
                        "demographic_questions": "decline",
                        "followup": {"days_after_apply": 7, "days_after_interview": 2, "max_followups": 2}},
        "permissions": {"may_fill_forms": False, "may_use_browser": True, "may_read_email": False,
                        "require_approval": list(REQUIRED_APPROVALS)},
        "automation": {"schedules": [], "notify": "only_on_change",
                       "morning_routine": dict(MORNING_DEFAULTS),
                       "integrations": {"email": "none", "calendar": "none", "browser": "none", "documents": "markdown"}},
        "extra_tracker_fields": [],
        "gaps": [{"field": "objectives.target_titles", "note": "Not collected yet", "blocking": True}],
        "changelog": [{"date": today, "change": "Profile created"}],
    }


def approve(path: Path) -> dict:
    prof = load(path)
    prof["profile_status"] = "approved"
    prof["approved_at"] = dt.datetime.now().isoformat(timespec="seconds")
    errors = validate(prof)
    if errors:
        raise ValueError("Cannot approve; fix these first:\n  " + "\n  ".join(errors))
    prof.setdefault("changelog", []).append({"date": dt.date.today().isoformat(), "change": "Profile approved"})
    save(prof, path)
    return prof


def mark_changed(path: Path, change: str) -> dict:
    """Record an edit. Any edit to an approved profile drops it back to draft until re-approved."""
    prof = load(path)
    prof.setdefault("changelog", []).append({"date": dt.date.today().isoformat(), "change": change})
    if prof.get("profile_status") == "approved":
        prof["profile_status"] = "draft"
        prof["approved_at"] = None
    save(prof, path)
    return prof


def _fmt_money(v, prof):
    if v is None:
        return "not set"
    comp = prof["objectives"].get("compensation", {})
    return f"{comp.get('currency', 'USD')} {v:,.0f}/{comp.get('period', 'year')}"


def summary_markdown(prof: dict) -> str:
    """Human-readable profile summary the user approves at the end of onboarding."""
    u, bg, ob, ev = prof["user"], prof["background"], prof["objectives"], prof["evaluation"]
    s, ap, perm = prof["search"], prof.get("application", {}), prof["permissions"]
    au = prof.get("automation", {})
    out = [f"# Job-search profile: {u.get('preferred_name') or u['name']}",
           f"Status: **{prof['profile_status']}**" + (f" (approved {prof['approved_at']})" if prof.get("approved_at") else ""), ""]

    out += ["## 1. Professional background", bg.get("summary") or "_missing_", ""]
    if bg.get("years_experience") is not None:
        out.append(f"- Experience: {bg['years_experience']} years")
    for e in bg.get("education", []):
        out.append(f"- Education: {e.get('degree', '')} {e.get('field', '')}, {e['institution']} "
                   f"({e.get('status', 'completed')}{', ' + str(e['year']) if e.get('year') else ''})")
    for c in bg.get("certifications", []) + bg.get("licenses", []):
        out.append(f"- Credential: {c['name']} ({c.get('status', 'active')})")
    for p in bg.get("positions", []):
        out.append(f"- {p['title']}, {p['employer']} ({p.get('start') or '?'} to {p.get('end') or 'present'})")
    facts = bg.get("facts", [])
    out.append(f"- Accomplishments ({len(facts)}). Only ✓ items are used in resumes, letters and answers; "
               "confirm or correct any marked ?:")
    for f in facts:
        out.append(f"  - {'✓' if f['verified'] else '?'} {f['text']} _(from {f['source']})_")
    for c in bg.get("certifications", []) + bg.get("licenses", []) + bg.get("education", []):
        if c.get("verified") is False:
            out.append(f"  - ? credential/education not yet confirmed: {c.get('name') or c.get('institution')}")
    out.append("")

    out += ["## 2. Career objective", ob.get("summary") or "_missing_", "",
            f"- Target titles: {', '.join(ob['target_titles'])}"]
    if ob.get("target_industries"):
        out.append(f"- Industries: {', '.join(ob['target_industries'])}")
    if ob.get("seniority"):
        sen = ob["seniority"]
        out.append(f"- Seniority: {', '.join(sen.get('levels', [])) or 'any'}; postings asking up to "
                   f"{sen.get('max_years_required', '?')} yrs (+{sen.get('stretch_years', 0) or 0} stretch)")
    out.append("- Locations:" if ob.get("locations") else "- Locations: not set")
    for l in ob.get("locations", []):
        extra = []
        if l.get("aliases"):
            extra.append("also matches " + ", ".join(l["aliases"]))
        if l.get("max_commute_minutes"):
            extra.append(f"max {l['max_commute_minutes']} min commute")
        if l.get("remote_scope"):
            extra.append(f"scope {l['remote_scope']}")
        out.append(f"  - {l['name']} ({l.get('priority', 'acceptable')})" + (f": {'; '.join(extra)}" if extra else ""))
    if ob.get("relocation"):
        out.append(f"- Relocation: {'yes' if ob['relocation'].get('willing') else 'no'}"
                   + (f" ({ob['relocation']['conditions']})" if ob["relocation"].get("conditions") else ""))
    out.append(f"- Arrangements: {', '.join(ob.get('work_arrangements', [])) or 'any'}")
    comp = ob.get("compensation", {})
    out.append(f"- Pay floor: {_fmt_money(comp.get('base_min'), prof)}; target: {_fmt_money(comp.get('base_target'), prof)}")
    for o in comp.get("location_overrides", []):
        out.append(f"  - {o['location']}: floor {_fmt_money(o.get('base_min'), prof)}, target {_fmt_money(o.get('base_target'), prof)}")
    if ob.get("companies_target"):
        out.append(f"- Target companies, top choice first: {', '.join(ob['companies_target'])}")
    for g in ob.get("company_groups", []):
        out.append(f"  - Competitor group {g['name']}: {', '.join(g['companies'])}")
    if ob.get("companies_avoid"):
        out.append(f"- Companies to avoid: {', '.join(ob['companies_avoid'])}")
    if ob.get("travel"):
        out.append(f"- Travel: up to {ob['travel'].get('max_percent', '?')}% ({ob['travel'].get('preference', 'neutral')})")
    out.append("")

    out += ["## 3. Qualification framework",
            f"- Recommend at {ev.get('recommend_threshold', 6)}+/10; strong match at {ev.get('strong_match_threshold', 8)}+/10",
            "- Dealbreakers (auto-skip):"]
    implicit = []
    if ob.get("companies_avoid"):
        implicit.append("any company on the avoid list")
    if ob.get("title_keywords_exclude"):
        implicit.append(f"titles containing {', '.join(ob['title_keywords_exclude'])}")
    if ob.get("industries_avoid"):
        implicit.append(f"industries: {', '.join(ob['industries_avoid'])}")
    for r in ev.get("hard_filters", []):
        implicit.append(r.get("reason") or f"{r['field']} {r['op']} {r.get('value')}")
    out += [f"  - {x}" for x in implicit] or ["  - none"]
    total = sum(c["weight"] for c in ev["criteria"])
    out.append("- What counts, by weight:")
    for c in sorted(ev["criteria"], key=lambda c: -c["weight"]):
        out.append(f"  - {c.get('label') or c['id']}: {c['weight'] / total:.0%}" + (f" ({c['description']})" if c.get("description") else ""))
    for cap in ev.get("caps", []):
        out.append(f"- Cap: max {cap['max_score']} when {cap.get('reason') or cap['field'] + ' ' + cap['op']}")
    for adj in ev.get("adjustments", []):
        out.append(f"- Adjustment: {adj['points']:+} when {adj.get('reason') or adj['field'] + ' ' + adj['op']}")
    out.append("")

    out += ["## 4. Search strategy",
            f"- Frequency: {s.get('frequency', 'on_demand')}; look back {s.get('recency_days', '?')} days",
            f"- Queries: {', '.join(s.get('queries', [])) or 'derived from target titles'}"]
    out.append("")
    out += ["## 5. Search sources"]
    for src in s["sources"]:
        out.append(f"- {src['type']}: {src.get('name') or src.get('id') or src.get('url', '')}"
                   + ("" if src.get("enabled", True) else " (disabled)"))
    if s.get("job_boards"):
        out.append(f"- Click-through board links: {', '.join(s['job_boards'])} (never scraped)")
    out.append("")

    out += ["## 6. Application preferences"]
    r = ap.get("resume", {})
    out.append(f"- Resume: {r.get('master_path', 'not provided')}; tailoring: {r.get('tailoring', 'light')}"
               + (f"; max {r['max_pages']} page(s)" if r.get("max_pages") else ""))
    cl = ap.get("cover_letter", {})
    when = {"never": "never", "when_required": "only when the posting requires one",
            "strong_matches": "for strong matches", "always": "always"}.get(cl.get("when", "when_required"))
    out.append(f"- Cover letters: {when}" + (f", ~{cl['length_words']} words" if cl.get("length_words") else "")
               + (f", tone: {cl['tone']}" if cl.get("tone") else ""))
    ws = ap.get("writing_style", {})
    if ws:
        out.append(f"- Voice: {ws.get('voice', '')}; avoid: {', '.join(ws.get('avoid', []))}")
    if ap.get("private_topics"):
        out.append(f"- Never mention to employers: {len(ap['private_topics'])} private topic(s)")
    for emp in ap.get("current_employers", []):
        how = "never named" if emp["mention"] == "never" else "on the resume only"
        out.append(f"- Current employer {emp['name']}: {how}; never contacted, applied to or used as a reference")
    out.append(f"- Demographic questions: {ap.get('demographic_questions', 'decline').replace('_', ' ')}")
    for a in ap.get("standard_answers", []):
        out.append(f"- Standard answer{'' if a.get('approved') else ' (not yet approved)'}: \"{a['question']}\" → {a['answer']}")
    out += quality.summary_lines(prof)
    fu = ap.get("followup", {})
    out.append(f"- Follow up {fu.get('days_after_apply', 7)} days after applying, at most {fu.get('max_followups', 2)} times")
    from .outreach import nudge_settings
    every, most = nudge_settings(prof)
    out.append(f"- Outreach follow-ups: every {every} days with no reply, at most {most}, LinkedIn first; "
               "email only to a verified address")
    out.append("")

    out += ["## 7. Automation and permissions",
            f"- Prefill forms (never submit): {'yes' if perm.get('may_fill_forms') else 'no'}; "
            f"use a browser to read pages: {'yes' if perm.get('may_use_browser') else 'no'}; "
            f"read job email (read-only): {'yes' if perm.get('may_read_email') else 'no'}",
            f"- Always asks you first: {', '.join(perm['require_approval'])}"]
    if perm.get("standing_approvals"):
        out.append(f"- Pre-approved for the morning routine only: {', '.join(perm['standing_approvals'])}")
    if au.get("morning_routine"):
        mr = {**MORNING_DEFAULTS, **au["morning_routine"]}
        email = (f"{mr['emails_per_day']} emails a day, stopping at {mr['bounce_stop_percent']:g}% bounces"
                 if mr["cold_email"] else
                 "no cold email (email_outreach is not used; follow_up_email only to verified addresses; "
                 "otherwise email only replies in a thread)")
        out.append(f"- Morning routine limits: {mr['applications_per_day']} applications a day; {email}; "
                   f"{mr['linkedin_profile_visits']} LinkedIn profile visits and {mr['linkedin_invites_per_run']} "
                   "connection requests a run")
        who = ("one person per role, recruiter first" if mr["outreach_contacts"] == "recruiter_first"
               else "the hiring manager and a recruiter for each role")
        out.append(f"- Morning routine outreach: {who}")
        if mr["skip_video_applications"]:
            out.append("- Skips any role whose application needs a video of you")
        if mr["keep_going_until_target"]:
            out.append("- Keeps going, searching wider, until the daily target is met or no eligible posting is left")
        if mr["commission_only"] != "filters":
            out.append("- Commission-only roles: " + ("only when the job is W-2" if mr["commission_only"] == "w2_only"
                                                      else "never"))
        if mr["approved_terms_platforms"]:
            out.append("- May accept the platform's own terms, arbitration included, when it submits on: "
                       f"{', '.join(mr['approved_terms_platforms'])}")
        if mr["interview_booking"] == "auto":
            cals = prof["user"].get("availability", {}).get("calendars", [])
            out.append("- Interviews: booked from a company's scheduling link at the earliest time that clears "
                       f"{', '.join(c['name'] for c in cals)}; events go to "
                       f"{next((c['name'] for c in cals if c.get('write')), 'none')}")
    for sch in au.get("schedules", []):
        out.append(f"- Scheduled: {sch['task']} {sch.get('when', '')}" + ("" if sch.get("enabled", True) else " (off)"))
    integ = au.get("integrations", {})
    if integ:
        out.append("- Integrations: " + ", ".join(f"{k}={v}" for k, v in integ.items()))
    out.append("")

    out += ["## 8. Open gaps"]
    gaps = prof.get("gaps", [])
    out += [f"- {'BLOCKING ' if g.get('blocking') else ''}{g['field']}: {g['note']}" for g in gaps] or ["- none"]
    return "\n".join(out) + "\n"
