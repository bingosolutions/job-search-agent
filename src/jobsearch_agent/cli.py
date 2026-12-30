"""`jsa`: the Job Search Agent command line. Claude skills call this; people can too."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__, paths


def _out(obj) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False, default=str))


def _load_profile(user: str, require_approved: bool = False) -> dict:
    from . import profile as P
    path = paths.profile_path(user)
    if not path.exists():
        raise SystemExit(f"No profile at {path}. Run onboarding first.")
    try:
        prof = P.load(path)
    except ValueError as e:
        raise SystemExit(str(e))
    if require_approved and prof.get("profile_status") != "approved":
        raise SystemExit("Profile is still a draft. Finish onboarding and run `jsa profile approve` first.")
    return prof


def _tracker(user: str, prof: dict):
    from .funnel import TRACKER_FIELDS
    from .tracker import Tracker
    fields = (prof.get("extra_tracker_fields") or []) + TRACKER_FIELDS
    return Tracker(paths.tracker_path(user), list(dict.fromkeys(fields)))


def _applications(user: str, prof: dict) -> list[dict]:
    from . import funnel
    outreach = funnel.read_outreach(paths.user_dir(user) / "outreach.csv")
    return funnel.applications(_tracker(user, prof).rows, outreach, prof)


def _fit_stats(user: str, prof: dict) -> dict | None:
    from .funnel import fit_stats
    return fit_stats(_applications(user, prof))


def _read_jobs(args) -> list[dict]:
    from . import jobs
    raw = sys.stdin.read() if args.job_file == "-" else Path(args.job_file).read_text(encoding="utf-8")
    data = json.loads(raw)
    items = data if isinstance(data, list) else [data]
    return [jobs.normalize(j, j.get("source", "manual")) for j in items]


# ---------------- commands ----------------

def cmd_status(args):
    from . import profile as P, safety, skillgen
    users = paths.list_users()
    info = {"engine_version": __version__, "engine_root": str(paths.ENGINE_ROOT), "data_home": str(paths.data_home()),
            "users": [], "onboarding_required": not users}
    skills = skillgen.installed_skills()
    for u in users:
        prof = P.load(paths.profile_path(u))
        info["users"].append({
            "id": u, "name": prof["user"]["name"], "profile_status": prof.get("profile_status"),
            "validation_errors": P.validate(prof),
            "blocking_gaps": [g["field"] for g in prof.get("gaps", []) if g.get("blocking")],
            "skills": [s["skill_name"] for s in skills if s.get("user_id") == u],
            "sending_paused": safety.paused(paths.user_dir(u)) or False,
        })
    info["onboarding_skill_installed"] = any(s.get("kind") == "onboarding" for s in skills)
    _out(info)


def cmd_init(args):
    from . import profile as P
    path = paths.profile_path(args.user)
    if path.exists() and not args.force:
        raise SystemExit(f"{path} already exists. Use `jsa profile ...` to update it, or --force to start over.")
    P.save(P.new_skeleton(args.user, args.name), path)
    for sub in ("materials", "reports", "documents"):
        (path.parent / sub).mkdir(parents=True, exist_ok=True)
    print(f"Created draft profile: {path}")


def cmd_profile(args):
    from . import profile as P
    user = paths.resolve_user(args.user)
    path = paths.profile_path(user)
    if args.action == "path":
        print(path); return
    if args.action == "approve":
        try:
            P.approve(path)
        except ValueError as e:
            raise SystemExit(str(e))
        print(f"Approved {path}"); return
    if args.action == "touch":
        P.mark_changed(path, args.change or "Profile edited")
        print("Recorded change; profile is back to draft until re-approved."); return
    try:
        prof = P.load(path)
    except ValueError as e:
        if args.action == "validate":
            _out({"valid": False, "errors": [str(e)]})
            sys.exit(1)
        raise SystemExit(str(e))
    if args.action == "validate":
        errs = P.validate(prof)
        _out({"valid": not errs, "errors": errs})
        if errs:
            sys.exit(1)
    elif args.action == "show":
        _out(prof)
    elif args.action == "summary":
        print(P.summary_markdown(prof))


def cmd_extract(args):
    from . import extract
    text = extract.extract_text(args.file)
    if args.sections:
        _out({"contact": extract.contact_hints(text), "sections": extract.sections(text)})
    else:
        print(text)


def cmd_evaluate(args):
    from .evaluate import evaluate
    user = paths.resolve_user(args.user)
    prof = _load_profile(user)
    stats = _fit_stats(user, prof)
    results = [evaluate(j, prof, stats) for j in _read_jobs(args)]
    _out(results if len(results) > 1 else results[0])


def cmd_discover(args):
    from . import discover
    from .evaluate import evaluate
    from .tracker import log_history
    user = paths.resolve_user(args.user)
    prof = _load_profile(user, require_approved=True)
    sources = prof["search"]["sources"]
    if args.source:
        sources = []
        for s in args.source:
            typ, _, sid = s.partition(":")
            sources.append({"type": typ, "id": sid})
    tracker = _tracker(user, prof)
    stats = _fit_stats(user, prof)
    days = args.days or prof["search"].get("recency_days")
    results, errors, seen, dupes = [], [], 0, 0
    for src in sources:
        if not src.get("enabled", True) or src["type"] not in discover.ADAPTERS:
            continue
        found, err = discover.fetch_source(src)
        if err:
            errors.append(err)
        for job in found:
            seen += 1
            if not discover.recent(job, days):
                continue
            ev = evaluate(job, prof, stats)
            if ev["verdict"] == "excluded" and not args.all:
                continue
            if ev["rule_score"] < args.min_score and not args.all:
                continue
            dup = tracker.find_duplicate(job)
            if dup:
                dupes += 1
                continue
            results.append({"job": job, "evaluation": ev})
    results.sort(key=lambda r: -r["evaluation"]["rule_score"])
    added = 0
    if args.add:
        threshold = prof["evaluation"].get("recommend_threshold", 6)
        for r in results:
            if r["evaluation"]["verdict"] in ("strong", "recommend") and r["evaluation"]["rule_score"] >= threshold:
                _, created = tracker.add(r["job"], r["evaluation"])
                added += created
        if added:
            tracker.save()
    log_history(paths.history_path(user), {"event": "discover", "sources": len(sources), "postings_seen": seen,
                                           "candidates": len(results), "duplicates_skipped": dupes, "added": added,
                                           "errors": errors})
    summary = [{"rule_score": r["evaluation"]["rule_score"], "verdict": r["evaluation"]["verdict"],
                "company": r["job"]["company"], "title": r["job"]["title"], "location": r["job"].get("location"),
                "url": r["job"].get("url"), "unknowns": r["evaluation"]["unknowns"],
                "over_limits": r["evaluation"]["over_limits"]} for r in results[: args.limit]]
    _out({"postings_seen": seen, "candidates": len(results), "duplicates_skipped": dupes, "added_to_tracker": added,
          "errors": errors, "top": summary})


def cmd_track(args):
    from .evaluate import evaluate
    user = paths.resolve_user(args.user)
    prof = _load_profile(user)
    t = _tracker(user, prof)
    if args.action == "add":
        out = []
        stats = _fit_stats(user, prof)
        for job in _read_jobs(args):
            ev = evaluate(job, prof, stats)
            row, created = t.add(job, ev, status=args.status or "new")
            if args.fit_score is not None:
                row["fit_score"] = str(args.fit_score)
            if args.why:
                row["why_fit"] = args.why
            out.append({"id": row["id"], "created": created, "company": row["company"], "role": row["role"],
                        "rule_score": row.get("rule_score"), "duplicate_of_existing": not created})
        t.save()
        _out(out)
    elif args.action == "update":
        fields = {}
        for kv in args.set or []:
            k, _, v = kv.partition("=")
            fields[k] = v
        if args.status:
            fields["status"] = args.status
        if args.note:
            fields["note"] = args.note
        if args.why:
            fields["why_fit"] = args.why
        if args.fit_score is not None:
            fields["fit_score"] = args.fit_score
        try:
            row = t.update(args.id, **fields)
        except (KeyError, ValueError) as e:
            raise SystemExit(str(e))
        t.save()
        _out(row)
    elif args.action == "list":
        rows = [r for r in t.rows if not args.status or r.get("status") in args.status]
        if args.json:
            _out(rows)
        elif not rows:
            print("No jobs tracked yet." if not args.status else f"No jobs with status {', '.join(args.status)}.")
        else:
            for r in rows:
                print(f"{r['id']}  {r.get('status', ''):<15} {r.get('fit_score') or r.get('rule_score') or '-':>4}  "
                      f"{r['company']}: {r['role']}  ({r.get('location', '')})")


def cmd_followups(args):
    from .report import followups
    user = paths.resolve_user(args.user)
    prof = _load_profile(user)
    _out(followups(_tracker(user, prof), prof))


def cmd_nudges(args):
    from . import outreach, people
    user = paths.resolve_user(args.user)
    prof = _load_profile(user)
    rows = outreach.read_rows(paths.user_dir(user) / "outreach.csv")
    gone = people.gone(outreach.read_rows(paths.user_dir(user) / "people.csv"))
    _out(outreach.nudges_due(rows, _tracker(user, prof).rows, prof, gone=gone))


def cmd_to_send(args):
    from . import outreach
    user = paths.resolve_user(args.user)
    prof = _load_profile(user)
    _out(outreach.to_send(outreach.read_rows(paths.user_dir(user) / "outreach.csv"), _tracker(user, prof).rows, prof))


def cmd_thanks(args):
    from . import outreach as O
    user = paths.resolve_user(args.user)
    path = paths.user_dir(user) / "thank-you-queue.csv"
    rows = O.read_rows(path)
    try:
        if args.action == "add":
            text = sys.stdin.read() if args.text_file == "-" else Path(args.text_file).read_text(encoding="utf-8")
            row = O.thanks_add(rows, _load_profile(user), args.person, args.company, args.channel, args.to,
                               text.strip(), args.notes or "")
        elif args.action == "approve":
            row = O.thanks_approve(rows, args.id)
        elif args.action == "mark-sent":
            row = O.thanks_mark_sent(rows, args.id)
        else:
            shown = [dict(r, ready=O.thanks_ready(r)) for r in rows if not args.ready or O.thanks_ready(r)]
            if args.json:
                _out(shown)
                return
            for r in shown:
                state = "sent" if r["status"] == "sent" else "ready" if r["ready"] else "needs approval"
                print(f"{r['id']}  {state:<15} {r['person']} ({r['company']}, {r['channel']}): {' '.join(r['text'].split())[:60]}")
            return
    except (KeyError, ValueError) as e:
        raise SystemExit(str(e))
    O.write_rows(path, O.THANKS_COLUMNS, rows)
    _out(row)


def cmd_referrals(args):
    from . import outreach as O
    from .tracker import norm_company
    user = paths.resolve_user(args.user)
    path = paths.user_dir(user) / "referrals.csv"
    rows = O.read_rows(path)
    if args.action == "list":
        _out([r for r in rows if not args.company or norm_company(r["company"]) == norm_company(args.company)])
        return
    try:
        row = O.referral_add(rows, _load_profile(user), args.company, args.person, args.role or "", args.title or "",
                             args.link or "", args.status, args.notes or "")
    except ValueError as e:
        raise SystemExit(str(e))
    O.write_rows(path, O.REFERRAL_COLUMNS, rows)
    _out(row)


def cmd_report(args):
    import datetime as dt
    from .report import pipeline_report
    from .tracker import log_history
    user = paths.resolve_user(args.user)
    prof = _load_profile(user)
    md = pipeline_report(_tracker(user, prof), prof)
    if args.save:
        out = paths.user_dir(user) / "reports" / f"{dt.date.today().isoformat()}-pipeline.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(md, encoding="utf-8")
        log_history(paths.history_path(user), {"event": "report", "file": str(out)})
        print(f"Saved {out}\n")
    print(md)


def cmd_funnel(args):
    import datetime as dt
    from . import funnel
    from .tracker import log_history
    user = paths.resolve_user(args.user)
    prof = _load_profile(user)
    summary = funnel.summarize(_applications(user, prof), prof)
    md = funnel.markdown(summary)
    if args.save:
        out = paths.user_dir(user) / "reports" / f"{dt.date.today().isoformat()}-funnel.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(md, encoding="utf-8")
        log_history(paths.history_path(user), {"event": "funnel", "file": str(out), "flags": len(summary["flags"])})
        if not args.json:
            print(f"Saved {out}\n")
    if args.json:
        _out(summary)
    else:
        print(md)


def cmd_variant(args):
    from .funnel import pick_variant
    user = paths.resolve_user(args.user)
    prof = _load_profile(user)
    try:
        _out(pick_variant(prof, _tracker(user, prof).rows, args.kind))
    except ValueError as e:
        raise SystemExit(str(e))


def cmd_history(args):
    from .tracker import read_history
    user = paths.resolve_user(args.user)
    _out(read_history(paths.history_path(user), args.limit))


def cmd_links(args):
    from .links import links_markdown
    user = paths.resolve_user(args.user)
    print(links_markdown(_load_profile(user)))


def cmd_draft_check(args):
    from .draftcheck import check
    from .extract import extract_text
    from .quality import headline_warnings
    user = paths.resolve_user(args.user)
    prof = _load_profile(user)
    draft = extract_text(args.file)
    job_text = ""
    if args.job_file:
        job = json.loads(Path(args.job_file).read_text(encoding="utf-8"))
        job_text = f"{job.get('title', '')} {job.get('company', '')} {job.get('description', '')}"
    res = check(draft, prof, job_text, args.kind)
    res["warnings"] = headline_warnings(draft, prof, args.kind)
    _out(res)
    if not res["ok"]:
        sys.exit(2)


def cmd_products(args):
    from . import quality
    user = paths.resolve_user(args.user)
    res = quality.product_status(_load_profile(user), args.name, quality.read_answers(paths.user_dir(user)))
    print(quality.product_line(res))


def cmd_keywords(args):
    from .extract import extract_text
    from .quality import keyword_match
    user = paths.resolve_user(args.user)
    draft = extract_text(args.draft) if args.draft else None
    _out(keyword_match(_read_jobs(args)[0], _load_profile(user), draft))


def cmd_links_for(args):
    from .quality import links_for
    user = paths.resolve_user(args.user)
    _out(links_for(_load_profile(user), _read_jobs(args)[0]))


def cmd_skill(args):
    from . import skillgen
    if args.action == "install":
        user = paths.resolve_user(args.user)
        dest = skillgen.install(user, args.name, args.force)
        print(f"Installed skill at {dest}\nInvoke it in Claude Code with /{dest.name}")
    elif args.action == "uninstall":
        skillgen.uninstall(args.name)
        print(f"Removed {args.name}")
    elif args.action == "install-onboarding":
        dest = skillgen.install_onboarding()
        print(f"Installed onboarding skill at {dest}\nStart it in Claude Code with /{dest.name}")
    elif args.action == "list":
        _out(skillgen.installed_skills())
    elif args.action == "render":
        user = paths.resolve_user(args.user)
        print(skillgen.render(user, args.name or skillgen.default_skill_name(user)))


def cmd_schedule(args):
    from . import schedule
    if args.action == "list":
        _out(schedule.TASKS); return
    if args.all:
        if args.task not in schedule.TASKS:
            raise SystemExit(f"Unknown task '{args.task}'. Choose from: {', '.join(schedule.TASKS)}")
        out_dir = Path(args.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        for user in paths.list_users():
            try:
                text = schedule.render(args.task, user, args.dry_run)
            except (SystemExit, ValueError) as e:
                print(f"Skipped {user}: {e}")
                continue
            dest = out_dir / f"{user}-{args.task}.txt"
            dest.write_text(text, encoding="utf-8")
            print(f"Wrote {dest}")
        return
    user = paths.resolve_user(args.user)
    text = schedule.render(args.task, user, args.dry_run)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"Wrote {args.out}")
    else:
        print(text)


def cmd_users(args):
    from . import profile as P
    rows = []
    for u in paths.list_users():
        try:
            prof = P.load(paths.profile_path(u))
        except ValueError as e:
            rows.append({"id": u, "profile_status": "unreadable", "error": str(e)}); continue
        schedules = [s for s in prof.get("automation", {}).get("schedules", []) if s.get("enabled", True)]
        rows.append({"id": u, "name": prof.get("user", {}).get("name"), "profile_status": prof.get("profile_status"),
                     "scheduled": [f"{s['task']} ({s.get('when', 'no time set')})" for s in schedules]})
    if args.json:
        _out(rows); return
    if not rows:
        print(f"No users in {paths.data_home()}."); return
    for r in rows:
        print(f"{r['id']:<20} {r['profile_status'] or '-':<11} {', '.join(r.get('scheduled') or []) or 'nothing scheduled'}")


def cmd_live_checks(args):
    import datetime as dt
    from . import livechecks
    items = livechecks.load()
    if args.action == "list":
        _out(items); return
    text = livechecks.render(items, dt.date.today(), paths.data_home())
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"Wrote {args.out}")
    else:
        print(text)


def cmd_import(args):
    from . import importer
    _out(importer.run(Path(args.from_dir).expanduser(), Path(args.out)))
    print(f"Review {Path(args.out) / 'import-report.md'} before copying anything into a profile.")


def cmd_prep(args):
    from . import interviews
    user = paths.resolve_user(args.user)
    prof = _load_profile(user)
    try:
        row = _tracker(user, prof).get(args.id)
    except KeyError as e:
        raise SystemExit(str(e))
    path, written = interviews.write_prep(paths.user_dir(user), prof, row, args.force)
    print(f"Wrote {path}" if written else f"Kept the existing brief at {path} (--force rewrites it)")


def cmd_slots(args):
    import datetime as dt
    from . import interviews
    user = paths.resolve_user(args.user)
    av = _load_profile(user)["user"].get("availability", {})
    if not av.get("windows"):
        raise SystemExit("No user.availability.windows in the profile: ask the user for times instead.")
    try:
        tz = interviews.zone(av.get("timezone"))
        slots = interviews.next_slots(av["windows"], tz, dt.datetime.now(tz), args.days, args.count, args.length,
                                      args.notice_hours)
    except ValueError as e:
        raise SystemExit(str(e))
    if not slots:
        raise SystemExit(f"No free slots in the next {args.days} business days.")
    for t in slots:
        print(interviews.format_slot(t, args.length))


def cmd_slot_check(args):
    import datetime as dt
    from . import interviews
    user = paths.resolve_user(args.user)
    av = _load_profile(user)["user"].get("availability", {})
    if not av.get("windows"):
        raise SystemExit("No user.availability.windows in the profile: book nothing and ask the user.")
    if bool(args.offered) == bool(args.before):
        raise SystemExit("Give either --offered times or --before a deadline.")
    if not args.busy:
        raise SystemExit("Give --busy with the calendars' events ([] when all are free). If a calendar can't be read, "
                         "book nothing and ask the user.")
    notice = args.notice_hours if args.notice_hours is not None else (0 if args.before else 12)
    try:
        tz = interviews.zone(av.get("timezone"))
        now = dt.datetime.now(tz)
        busy = interviews.busy_events(json.loads(Path(args.busy).read_text(encoding="utf-8")))
        if args.before:
            offered = interviews.slots_before(interviews.aware(args.before, "Deadline"), av, tz, now, args.length)
        else:
            offered = [interviews.aware(t, "Offered time") for t in args.offered]
        slot, checked = interviews.pick_slot(offered, args.length, av, tz, busy, now, notice)
    except (ValueError, OSError, json.JSONDecodeError) as e:
        raise SystemExit(str(e))
    if slot is None:
        lines = [f"- {interviews.format_slot(t.astimezone(tz), args.length)}: {'; '.join(p)}"
                 for t, p in checked.items()] if args.offered else []
        raise SystemExit("\n".join(["No time passes the calendar check: book nothing and ask the user.", *lines]))
    print(slot.isoformat())
    print(interviews.format_slot(slot.astimezone(tz), args.length))


def cmd_offers(args):
    from . import interviews
    user = paths.resolve_user(args.user)
    udir = paths.user_dir(user)
    if args.action == "add":
        fields = {"company": args.company, "role": args.role, "base": args.base, "bonus": args.bonus,
                  "equity": args.equity, "benefits": args.benefits, "location": args.location,
                  "arrangement": args.arrangement, "commute_minutes": args.commute, "start_date": args.start,
                  "deadline": args.deadline, "notes": args.notes}
        row, created = interviews.offer_add(udir, {k: v for k, v in fields.items() if v is not None})
        _out({"created": created, **row})
    elif args.action == "list":
        _out(interviews.offers_list(udir))
    else:
        offers = interviews.offers_list(udir)
        if not offers:
            raise SystemExit("No offers yet. Add one with `jsa offers add --company ... --role ...`.")
        print(interviews.compare_markdown(_load_profile(user), offers))


def cmd_salary(args):
    from . import interviews
    user = paths.resolve_user(args.user)
    udir = paths.user_dir(user)
    if args.action == "set":
        try:
            _out(interviews.salary_set(udir, args.title, args.location, args.low, args.high, args.source or [],
                                       args.period, args.currency, args.date))
        except ValueError as e:
            raise SystemExit(str(e))
        return
    cached = interviews.salary_get(udir, args.title, args.location)
    answer, basis = interviews.pay_answer(_load_profile(user), args.location)
    _out({"found": cached is not None, **(cached or {}), "answer": answer, "answer_basis": basis})


def _pages_inputs(user: str):
    from . import pages
    prof = _load_profile(user)
    d = paths.user_dir(user)
    report_path, report_text = pages.latest_report(d / "reports")
    return (prof, _tracker(user, prof).rows, pages.read_outreach(d / "outreach.csv"), report_path, report_text,
            len(pages.Questions(d / "questions.json").open()))


def cmd_page(args):
    from . import pages
    user = paths.resolve_user(args.user)
    prof, rows, outreach, report_path, report_text, n_open = _pages_inputs(user)
    name = prof["user"].get("preferred_name") or prof["user"]["name"]
    out = Path(args.out) if args.out else paths.user_dir(user) / "pipeline.html"
    print(pages.write(out, pages.pipeline_html(name, rows, outreach, report_path, report_text, n_open)))


def cmd_summary(args):
    from . import pages
    user = paths.resolve_user(args.user)
    prof, rows, _, report_path, report_text, n_open = _pages_inputs(user)
    s = pages.day_summary(rows, report_path, report_text, n_open)
    if args.short:
        text = pages.short_text(s, prof.get("automation", {}).get("notify", "only_on_change"))
        if text:
            print(text)
    else:
        _out(s)


def cmd_questions(args):
    from . import pages
    user = paths.resolve_user(args.user)
    d = paths.user_dir(user)
    qs = pages.Questions(d / "questions.json")
    if args.action == "add":
        try:
            item, created = qs.add(args.role or "", args.question or "", args.options)
        except ValueError as e:
            raise SystemExit(str(e))
        if created:
            qs.save()
        _out({"id": item["id"], "created": created})
    elif args.action == "list":
        _out(qs.open())
    elif args.action == "page":
        out = Path(args.out) if args.out else d / "questions.html"
        print(pages.write(out, pages.questions_html(qs.open())))
    elif args.action == "import":
        try:
            answers = pages.parse_answers_file(Path(args.file).read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise SystemExit(f"Can't read {args.file}: {e}")
        done = qs.import_answers(answers, d / "answers.md")
        if done:
            qs.save()
        _out({"imported": len(done), "still_open": len(qs.open()), "answers_file": str(d / "answers.md")})


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="jsa", description="Job Search Agent engine")
    p.add_argument("--version", action="version", version=f"jsa {__version__}")
    p.add_argument("--home", help="data directory (default: $JSA_HOME or ~/.job-search-agent)")
    p.add_argument("--user", help="user id (default: $JSA_USER or the only user)")
    # Also accept --home/--user after the subcommand (`jsa init --user x`); SUPPRESS keeps the global value.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--home", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    common.add_argument("--user", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, **kw):
        return sub.add_parser(name, parents=[common], **kw)

    add("status", help="users, profile state, installed skills").set_defaults(fn=cmd_status)

    s = add("init", help="create a draft profile for a new user")
    s.add_argument("--name", required=True)
    s.add_argument("--force", action="store_true")
    s.set_defaults(fn=cmd_init)

    s = add("profile", help="validate/show/summary/approve/touch/path")
    s.add_argument("action", choices=["validate", "show", "summary", "approve", "touch", "path"])
    s.add_argument("--change", help="for touch: what changed")
    s.set_defaults(fn=cmd_profile)

    s = add("extract", help="extract text from a resume or job description file")
    s.add_argument("file")
    s.add_argument("--sections", action="store_true")
    s.set_defaults(fn=cmd_extract)

    s = add("evaluate", help="score job(s) against the profile")
    s.add_argument("--job-file", required=True, help="JSON file (object or list), or - for stdin")
    s.set_defaults(fn=cmd_evaluate)

    s = add("discover", help="pull configured ATS boards, score, dedupe")
    s.add_argument("--source", action="append", help="override sources, e.g. greenhouse:acme")
    s.add_argument("--add", action="store_true", help="add recommend/strong matches to the tracker")
    s.add_argument("--min-score", type=float, default=0)
    s.add_argument("--days", type=int)
    s.add_argument("--all", action="store_true", help="include excluded and low scores")
    s.add_argument("--limit", type=int, default=25)
    s.set_defaults(fn=cmd_discover)

    s = add("track", help="tracker: add/update/list")
    s.add_argument("action", choices=["add", "update", "list"])
    s.add_argument("id", nargs="?")
    s.add_argument("--job-file")
    s.add_argument("--status")
    s.add_argument("--note")
    s.add_argument("--set", action="append", help="column=value")
    s.add_argument("--fit-score", type=float)
    s.add_argument("--why")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_track)

    add("followups", help="what needs a follow-up").set_defaults(fn=cmd_followups)
    add("nudges", help="outreach due a follow-up, by LinkedIn or a verified email address").set_defaults(fn=cmd_nudges)
    add("to-send", help="LinkedIn notes held for a later run, oldest first").set_defaults(fn=cmd_to_send)

    s = add("thanks", help="thank-you queue: add/list/approve/mark-sent")
    s.add_argument("action", choices=["add", "list", "approve", "mark-sent"])
    s.add_argument("id", nargs="?")
    s.add_argument("--person")
    s.add_argument("--company")
    s.add_argument("--channel", choices=["email", "linkedin"])
    s.add_argument("--to", help="email address or LinkedIn profile link")
    s.add_argument("--text-file", help="file with the exact text, or - for stdin")
    s.add_argument("--notes")
    s.add_argument("--ready", action="store_true", help="list only approved, unsent rows")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_thanks)

    s = add("referrals", help="referral asks: add/list")
    s.add_argument("action", choices=["add", "list"])
    s.add_argument("--company")
    s.add_argument("--person")
    s.add_argument("--role")
    s.add_argument("--title")
    s.add_argument("--link")
    s.add_argument("--status", default="found", choices=["found", "drafted", "sent", "replied", "no"])
    s.add_argument("--notes")
    s.set_defaults(fn=cmd_referrals)

    s = add("report", help="pipeline report")
    s.add_argument("--save", action="store_true")
    s.set_defaults(fn=cmd_report)
    s = add("funnel", help="applied, replied, interviewed and offers, split by what went into each application")
    s.add_argument("--save", action="store_true", help="also write reports/<date>-funnel.md")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_funnel)
    s = add("variant", help="pick the least-used cover-letter opening or outreach style")
    s.add_argument("action", choices=["pick"])
    s.add_argument("--kind", required=True, choices=["cover_opening", "outreach_style"])
    s.set_defaults(fn=cmd_variant)
    s = add("history", help="recent runs")
    s.add_argument("--limit", type=int, default=20)
    s.set_defaults(fn=cmd_history)
    add("search-links", help="job-board search links for the user to open").set_defaults(fn=cmd_links)

    s = add("draft-check", help="flag unverifiable claims in a draft")
    s.add_argument("file")
    s.add_argument("--job-file")
    s.add_argument("--kind", choices=["resume", "answer", "other"], default="other",
                   help="resume allows naming resume_only current employers; answer skips the headline-fact warning")
    s.set_defaults(fn=cmd_draft_check)

    s = add("products", help="may a draft say the user used a product? yes, no or ask")
    s.add_argument("action", choices=["check"])
    s.add_argument("name")
    s.set_defaults(fn=cmd_products)

    s = add("keywords", help="posting terms the profile backs, and the gaps")
    s.add_argument("--job-file", required=True, help="JSON file, or - for stdin")
    s.add_argument("--draft", help="a draft to check for the terms")
    s.set_defaults(fn=cmd_keywords)

    s = add("links-for", help="links to give for a posting's role type")
    s.add_argument("--job-file", required=True, help="JSON file, or - for stdin")
    s.set_defaults(fn=cmd_links_for)

    s = add("skill", help="install/uninstall/list/render personalized skills")
    s.add_argument("action", choices=["install", "uninstall", "install-onboarding", "list", "render"])
    s.add_argument("--name")
    s.add_argument("--force", action="store_true")
    s.set_defaults(fn=cmd_skill)

    s = add("schedule", help="render prompts for scheduled tasks")
    s.add_argument("action", choices=["render", "list"])
    s.add_argument("task", nargs="?")
    s.add_argument("--out")
    s.add_argument("--all", action="store_true", help="render for every user with an approved profile")
    s.add_argument("--out-dir", help="with --all: folder for one <user>-<task>.txt per user")
    s.add_argument("--dry-run", action="store_true", help="morning-routine: submit and send nothing; report titled DRY RUN")
    s.set_defaults(fn=cmd_schedule)

    s = add("users", help="every user in the data folder, profile status and scheduled task")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_users)

    s = add("live-checks", help="list docs/live-checks.md items or render a read-only check prompt")
    s.add_argument("action", choices=["list", "render"])
    s.add_argument("--out")
    s.set_defaults(fn=cmd_live_checks)

    s = add("import", help="preview an older setup's files in the new format (writes only to --out)")
    s.add_argument("--from-dir", required=True, help="the old setup folder (read only)")
    s.add_argument("--out", required=True, help="preview folder, outside the data folder")
    s.set_defaults(fn=cmd_import)

    s = add("prep", help="interview prep brief for a tracker row")
    s.add_argument("action", choices=["scaffold"])
    s.add_argument("id")
    s.add_argument("--force", action="store_true", help="rewrite an existing brief")
    s.set_defaults(fn=cmd_prep)

    s = add("slots", help="next free interview times from the profile's availability windows")
    s.add_argument("--days", type=int, default=5, help="business days to look ahead")
    s.add_argument("--count", type=int, default=3)
    s.add_argument("--length", type=int, default=30, help="minutes")
    s.add_argument("--notice-hours", type=float, default=12, help="earliest slot this many hours from now")
    s.set_defaults(fn=cmd_slots)

    s = add("slot-check", help="earliest offered interview time that passes the calendar audit")
    s.add_argument("--offered", nargs="+", help="offered start times, ISO with their UTC offset")
    s.add_argument("--before", help="deadline (ISO with offset): pick the earliest work block before it")
    s.add_argument("--busy", help="required: JSON list of calendar events, {start, end, kind} or {date, last_date, "
                                  "kind}; last_date only for more than one day; kind is interview, work or other")
    s.add_argument("--length", type=int, default=30, help="minutes")
    s.add_argument("--notice-hours", type=float,
                   help="earliest slot this many hours from now (default 12, or 0 with --before)")
    s.set_defaults(fn=cmd_slot_check)

    s = add("offers", help="offers: add/list/compare")
    s.add_argument("action", choices=["add", "list", "compare"])
    for flag in ("company", "role", "base", "bonus", "equity", "benefits", "location", "notes"):
        s.add_argument(f"--{flag}")
    s.add_argument("--arrangement", choices=["remote", "hybrid", "onsite"])
    s.add_argument("--commute", type=int, help="minutes one way")
    s.add_argument("--start", help="start date, YYYY-MM-DD")
    s.add_argument("--deadline", help="decision deadline, YYYY-MM-DD")
    s.set_defaults(fn=cmd_offers)

    s = add("salary", help="salary range cache: get/set")
    s.add_argument("action", choices=["get", "set"])
    s.add_argument("--title", required=True)
    s.add_argument("--location", required=True)
    s.add_argument("--low", type=float)
    s.add_argument("--high", type=float)
    s.add_argument("--period", choices=["year", "hour", "day", "month"], default="year")
    s.add_argument("--currency", default="USD")
    s.add_argument("--source", action="append", help="URL the range came from (repeat for each)")
    s.add_argument("--date", help="YYYY-MM-DD, default today")
    s.set_defaults(fn=cmd_salary)

    s = add("page", help="write the private pipeline page (local HTML)")
    s.add_argument("--out", help="default: <data dir>/pipeline.html")
    s.set_defaults(fn=cmd_page)

    s = add("summary", help="today's run in numbers; --short gives the phone notification text")
    s.add_argument("--short", action="store_true", help="one line under 200 characters, empty when automation.notify says stay silent")
    s.set_defaults(fn=cmd_summary)

    s = add("questions", help="open form questions: add/list/page/import")
    s.add_argument("action", choices=["add", "list", "page", "import"])
    s.add_argument("file", nargs="?", help="for import: the downloaded answers JSON")
    s.add_argument("--role")
    s.add_argument("--question")
    s.add_argument("--options", nargs="+", help="choices offered on the form")
    s.add_argument("--out", help="for page: default <data dir>/questions.html")
    s.set_defaults(fn=cmd_questions)

    from . import people, safety
    safety.add_commands(add)
    people.add_commands(add)
    return p


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):  # Windows consoles default to a legacy code page
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    if args.home:
        os.environ["JSA_HOME"] = args.home
    if args.cmd == "init" and not args.user:
        raise SystemExit("init needs --user <id>")
    if args.cmd == "track" and args.action == "add" and not args.job_file:
        raise SystemExit("track add needs --job-file")
    if args.cmd == "track" and args.action == "update" and not args.id:
        raise SystemExit("track update needs a row id")
    if args.cmd == "schedule" and args.action == "render" and not args.task:
        raise SystemExit("schedule render needs a task name")
    if args.cmd == "thanks" and args.action == "add" and not all(
            (args.person, args.company, args.channel, args.to, args.text_file)):
        raise SystemExit("thanks add needs --person, --company, --channel, --to and --text-file")
    if args.cmd == "thanks" and args.action in ("approve", "mark-sent") and not args.id:
        raise SystemExit(f"thanks {args.action} needs a row id")
    if args.cmd == "referrals" and args.action == "add" and not (args.company and args.person):
        raise SystemExit("referrals add needs --company and --person")
    if args.cmd == "schedule" and args.all and not args.out_dir:
        raise SystemExit("schedule render --all needs --out-dir")
    if args.cmd == "questions" and args.action == "import" and not args.file:
        raise SystemExit("questions import needs the answers file")
    if args.cmd == "skill" and args.action == "uninstall" and not args.name:
        raise SystemExit("skill uninstall needs --name")
    if args.cmd == "offers" and args.action == "add" and not (args.company and args.role):
        raise SystemExit("offers add needs --company and --role")
    if args.cmd == "salary" and args.action == "set" and (args.low is None or args.high is None):
        raise SystemExit("salary set needs --low and --high")
    args.fn(args)


if __name__ == "__main__":
    main()
