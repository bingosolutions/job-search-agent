import datetime as dt
import json
from zoneinfo import ZoneInfo

import pytest

from conftest import install_example, run_cli
from jobsearch_agent import interviews as I, paths, profile as P
from jobsearch_agent.schedule import render

CHI = ZoneInfo("America/Chicago")


def _edit(uid, change):
    path = paths.profile_path(uid)
    prof = P.load(path)
    change(prof)
    P.save(prof, path)
    return prof


def _tracked(uid, tmp_path, **job):
    job = {"title": "Marketing Coordinator", "company": "Brightleaf Foods", "location": "Chicago, IL",
           "url": "https://jobs.example.com/brightleaf/1", "description": "Plan Instagram and social media campaigns and events.",
           **job}
    jobs_dir = paths.user_dir(uid) / "materials" / "jobs"
    jobs_dir.mkdir(parents=True, exist_ok=True)
    (jobs_dir / "brightleaf.json").write_text(json.dumps(job))
    f = tmp_path / "job.json"
    f.write_text(json.dumps(job))
    run_cli("--user", uid, "track", "add", "--job-file", str(f))
    from jobsearch_agent.tracker import Tracker
    return Tracker(paths.tracker_path(uid)).rows[0]


# ---- E2: slots ----

WINDOWS = [{"days": ["mon", "wed"], "start": "09:00", "end": "10:00"}, {"start": "14:00", "end": "15:00"}]


def test_slots_spread_across_business_days_and_skip_the_past():
    now = dt.datetime(2026, 12, 11, 16, 0, tzinfo=CHI)  # a Friday afternoon
    slots = I.next_slots(WINDOWS, CHI, now, days=5, count=3, length=30, notice_hours=0)
    assert [s.strftime("%a %H:%M") for s in slots] == ["Mon 09:00", "Tue 14:00", "Wed 09:00"]
    assert all(s.weekday() < 5 for s in slots)


def test_slots_respect_notice_and_fill_from_the_same_day_when_short():
    now = dt.datetime(2026, 12, 14, 8, 0, tzinfo=CHI)  # Monday 8am
    slots = I.next_slots(WINDOWS, CHI, now, days=1, count=3, length=30, notice_hours=2)
    assert [s.strftime("%H:%M") for s in slots] == ["14:00", "14:30"]  # 9-10 is inside the notice; 1 day only


def test_slot_format_and_bad_window():
    t = dt.datetime(2026, 12, 14, 9, 0, tzinfo=CHI)
    assert I.format_slot(t, 30) == "Mon Dec 14, 9:00 AM to 9:30 AM CST"
    with pytest.raises(ValueError):
        I.next_slots([{"start": "12:00", "end": "09:00"}], CHI, t)
    with pytest.raises(ValueError):
        I.zone("Mars/Base")
    with pytest.raises(ValueError, match="length"):
        I.next_slots(WINDOWS, CHI, t, length=0)


def test_slots_cli_needs_windows_and_profile_accepts_them(home, capsys):
    uid = install_example("new-grad-marketing")
    with pytest.raises(SystemExit, match="ask the user"):
        run_cli("--user", uid, "slots")
    prof = _edit(uid, lambda p: p["user"].setdefault("availability", {}).update(
        {"timezone": "America/Chicago", "windows": WINDOWS}))
    assert P.validate(prof) == []
    run_cli("--user", uid, "slots", "--count", "2", "--days", "10")
    assert len(capsys.readouterr().out.strip().splitlines()) == 2
    prof["user"]["availability"]["windows"] = [{"days": ["sat"], "start": "9:00", "end": "10:00"}]
    assert P.validate(prof)


# ---- E4: salary ----

def test_salary_cache_round_trip_and_staleness(tmp_path):
    with pytest.raises(ValueError, match="source"):
        I.salary_set(tmp_path, "Analyst", "Denver", 60000, 80000, [])
    I.salary_set(tmp_path, "Data Analyst", "Denver, CO", 60000, 80000, ["https://a.example", "https://b.example"],
                 date="2026-01-02")
    I.salary_set(tmp_path, "Data Analyst", "Denver, CO", 65000, 85000, ["https://c.example"], date="2026-11-01")
    got = I.salary_get(tmp_path, "data analyst", "Denver CO", today=dt.date(2026, 12, 1))
    assert got["low"] == "65000" and got["sources"] == ["https://c.example"] and not got["stale"]
    assert I.salary_get(tmp_path, "Data Analyst", "Denver, CO", today=dt.date(2027, 6, 1))["stale"]
    assert I.salary_get(tmp_path, "Data Analyst", "Boise") is None
    assert len(I._read_csv(I.salary_path(tmp_path))) == 1


def test_pay_answer_never_below_floor_and_prefers_approved_answer():
    prof = {"objectives": {"compensation": {"base_min": 70000, "base_target": 60000,
                                            "location_overrides": [{"location": "Boston", "base_min": 90000}]}},
            "application": {"standard_answers": []}}
    assert I.pay_answer(prof, "Austin")[0] == "70,000 USD per year"
    assert I.pay_answer(prof, "Boston, MA")[0] == "90,000 USD per year"
    prof["application"]["standard_answers"] = [
        {"question": "Desired salary?", "answer": "Open to discuss", "approved": False}]
    assert I.pay_answer(prof, "Austin")[0] == "70,000 USD per year"
    prof["application"]["standard_answers"][0]["approved"] = True
    assert I.pay_answer(prof, "Austin") == ("Open to discuss", 'approved standard answer to "Desired salary?"')
    assert I.pay_answer({"objectives": {}, "application": {}}, None)[0] is None


def test_salary_cli(home, capsys):
    uid = install_example("new-grad-marketing")
    with pytest.raises(SystemExit):
        run_cli("--user", uid, "salary", "set", "--title", "X", "--location", "Y", "--low", "1", "--high", "2")
    run_cli("--user", uid, "salary", "set", "--title", "Marketing Coordinator", "--location", "Chicago, IL",
            "--low", "48000", "--high", "58000", "--source", "https://a.example", "--source", "https://b.example")
    capsys.readouterr()
    run_cli("--user", uid, "salary", "get", "--title", "Marketing Coordinator", "--location", "Chicago, IL")
    out = json.loads(capsys.readouterr().out)
    assert out["found"] and out["sources"] == ["https://a.example", "https://b.example"] and out["answer_basis"]


# ---- E1: prep ----

def test_prep_scaffold_uses_row_job_verified_facts_and_salary(home, tmp_path, capsys):
    uid = install_example("new-grad-marketing")
    row = _tracked(uid, tmp_path)
    I.salary_set(paths.user_dir(uid), row["role"], row["location"], 48000, 58000, ["https://a.example"])
    run_cli("--user", uid, "prep", "scaffold", row["id"])
    path = paths.user_dir(uid) / "reports" / "prep" / "brightleaf-foods-marketing-coordinator.md"
    text = path.read_text()
    assert "# Interview prep: Marketing Coordinator at Brightleaf Foods" in text
    assert "Plan Instagram and social media" in text and "48,000-58,000" in text and I.TODO in text
    assert "Grew Instagram followers 35%" in text  # shares "instagram" with the posting
    assert "product launch event" not in text and "team of 4 writers" not in text  # unverified; no overlap
    path.write_text("filled in")
    run_cli("--user", uid, "prep", "scaffold", row["id"])
    assert path.read_text() == "filled in" and "Kept" in capsys.readouterr().out


def test_prep_scaffold_without_saved_posting(home, tmp_path):
    uid = install_example("new-grad-marketing")
    row = _tracked(uid, tmp_path)
    (paths.user_dir(uid) / "materials" / "jobs" / "brightleaf.json").unlink()
    path, written = I.write_prep(paths.user_dir(uid), P.load(paths.profile_path(uid)), row)
    assert written and "No saved posting found; open https://jobs.example.com/brightleaf/1" in path.read_text()


def test_morning_routine_preps_drafts_times_and_researches_pay(home):
    text = render("morning-routine", install_example("new-grad-marketing"))
    assert "prep scaffold <id>" in text and "slots`" in text
    assert "never open, read or write a calendar" in text and "Never send the\n   reply" in text
    assert "salary get" in text and "never a number below the floor" in text and '"Pay ranges"' in text


# ---- E3: offers ----

def test_offers_compare_flags_floor_commute_arrangement_and_deadline(home, capsys):
    uid = install_example("new-grad-marketing")
    def change(p):
        p["objectives"]["work_arrangements"] = ["hybrid", "remote"]
        p["evaluation"]["hard_filters"] = [
            {"field": "company_size", "op": "missing", "reason": "size unknown"},
            {"field": "years_required", "op": "gt", "value": 3, "reason": "too senior"},
            {"field": "description", "op": "contains_any", "value": ["unpaid overtime"], "reason": "unpaid overtime"}]
    prof = _edit(uid, change)
    udir = paths.user_dir(uid)
    I.offer_add(udir, {"company": "Brightleaf Foods", "role": "Coordinator", "base": "47,000", "bonus": "10%",
                       "location": "Evanston", "arrangement": "onsite", "commute_minutes": "50",
                       "deadline": "2026-12-20"})
    I.offer_add(udir, {"company": "Pinecone Media", "role": "Associate", "base": "53000", "location": "Remote",
                       "deadline": "2026-12-15", "notes": "a | b, unpaid overtime"})
    row, created = I.offer_add(udir, {"company": "Pinecone Media Inc", "role": "associate", "equity": "0.1%"})
    assert not created and row["equity"] == "0.1%" and len(I.offers_list(udir)) == 2
    md = I.compare_markdown(prof, I.offers_list(udir), today=dt.date(2026, 12, 11))
    header = next(ln for ln in md.splitlines() if ln.startswith("| |"))
    assert header.index("Pinecone") < header.index("Brightleaf")  # soonest deadline first
    assert "below your floor of 48,000" in md and "above floor, 5,000 under target" in md
    assert "commute 50 min over your 45 min" in md and "onsite is not in your arrangements" in md
    assert "Evanston (primary)" in md and "Remote (secondary)" in md
    assert "4 days left" in md and "a / b" in md
    dealbreakers = next(ln for ln in md.splitlines() if ln.startswith("| Dealbreakers"))
    assert dealbreakers.count("unpaid overtime") == 1 and "size unknown" not in md and "too senior" not in md
    assert "| Base + bonus | 53,000 | 51,700 |" in md
    run_cli("--user", uid, "offers", "compare")
    assert "# Offer comparison" in capsys.readouterr().out


# ---- J6: calendar audit for self-booked interviews ----

AV = {"timezone": "America/Chicago", "windows": [{"start": "09:00", "end": "12:00"}],
      "buffer_minutes": {"interviews": 30, "work": 15}, "blocked_dates": ["2026-03-04", "2026-03-10..2026-03-11"]}
NOW = dt.datetime(2026, 3, 1, 8, 0, tzinfo=CHI)  # a Sunday


def _at(day, hm):
    return dt.datetime.fromisoformat(f"2026-03-{day:02d}T{hm}:00-06:00")


def test_slot_check_applies_windows_blocked_dates_overlaps_and_buffers():
    busy = I.busy_events([
        {"start": "2026-03-02T09:00:00-06:00", "end": "2026-03-02T09:45:00-06:00", "kind": "other"},
        {"start": "2026-03-02T10:30:00-06:00", "end": "2026-03-02T11:00:00-06:00", "kind": "interview"},
        {"start": "2026-03-03T10:45:00-06:00", "end": "2026-03-03T11:00:00-06:00", "kind": "work"},
        {"date": "2026-03-05", "kind": "other"},
    ])
    def problems(day, hm):
        return I.slot_problems(_at(day, hm), 30, AV, CHI, busy, NOW)
    assert problems(2, "09:30") == ["other event 09:00-09:45"]               # plain overlap, no buffer
    assert "interview event 10:30-11:00 (within 30 minutes)" in problems(2, "11:15")[0]
    assert problems(2, "11:30") == []                                           # 30 minutes after the interview
    assert problems(3, "10:00") == [] and problems(3, "10:15")                  # work buffer is 15
    assert problems(4, "09:00") == ["on a blocked date"] and problems(11, "09:00") == ["on a blocked date"]
    assert problems(5, "09:00") == ["other event all day"]
    assert problems(2, "11:45") == ["outside the availability windows"]       # ends after 12:00
    assert problems(7, "09:00") == ["outside the availability windows"]       # Saturday
    assert I.slot_problems(_at(1, "09:00"), 30, AV, CHI, [], NOW, notice_hours=12)[0].startswith("less than 12")


def test_pick_slot_takes_the_earliest_that_passes_and_reports_the_rest():
    busy = I.busy_events([{"start": "2026-03-02T09:00:00-06:00", "end": "2026-03-02T10:00:00-06:00", "kind": "work"}])
    offered = [_at(3, "09:00"), _at(2, "09:30"), _at(2, "10:30")]
    slot, checked = I.pick_slot(offered, 30, AV, CHI, busy, NOW)
    assert slot == _at(2, "10:30") and checked[_at(2, "09:30")]
    assert I.pick_slot([_at(4, "09:00")], 30, AV, CHI, busy, NOW)[0] is None


def test_slots_before_a_deadline_stop_a_block_short_of_it():
    starts = I.slots_before(_at(2, "10:00"), AV, CHI, NOW, 30)
    assert [t.strftime("%d %H:%M") for t in starts] == ["02 09:00", "02 09:30"]


def test_slot_check_needs_offsets_and_known_kinds():
    with pytest.raises(ValueError, match="offset"):
        I.aware("2026-03-02T09:00", "Offered time")
    with pytest.raises(ValueError, match="kind"):
        I.busy_events([{"date": "2026-03-02", "kind": "party"}])


def test_busy_events_cover_every_day_away_and_refuse_what_is_unclear():
    away = I.busy_events([{"date": "2026-03-02", "last_date": "2026-03-05", "kind": "other"}])
    assert all(I.slot_problems(_at(d, "09:00"), 30, {**AV, "blocked_dates": []}, CHI, away, NOW) for d in (2, 3, 4, 5))
    assert I.slot_problems(_at(6, "09:00"), 30, AV, CHI, away, NOW) == []
    for bad in ({}, {"events": []}, [None], [{"date": "2026-03-02", "end": "2026-03-05", "kind": "other"}],
                [{"start": "2026-03-02T09:00:00-06:00", "kind": "work"}], [{"date": None, "kind": "other"}],
                [{"date": "2026-03-02"}], [{"date": "2026-03-05", "last_date": "2026-03-02", "kind": "other"}]):
        with pytest.raises(ValueError):
            I.busy_events(bad)


def test_slot_check_cli(home, tmp_path, capsys):
    uid = install_example("new-grad-marketing")
    soon = (dt.datetime.now(CHI) + dt.timedelta(days=2)).replace(hour=9, minute=0, second=0, microsecond=0)
    while soon.weekday() > 4:
        soon += dt.timedelta(days=1)
    _edit(uid, lambda p: p["user"]["availability"].update({"timezone": "America/Chicago", "windows": AV["windows"]}))
    busy = tmp_path / "busy.json"
    busy.write_text(json.dumps([{"start": soon.isoformat(), "end": (soon + dt.timedelta(hours=1)).isoformat(),
                                 "kind": "work"}]))
    later = soon + dt.timedelta(hours=2)
    run_cli("--user", uid, "slot-check", "--busy", str(busy), "--offered", soon.isoformat(), later.isoformat())
    assert capsys.readouterr().out.splitlines()[0] == later.isoformat()
    with pytest.raises(SystemExit, match="book nothing"):
        run_cli("--user", uid, "slot-check", "--busy", str(busy), "--offered", soon.isoformat())
    with pytest.raises(SystemExit, match="either"):
        run_cli("--user", uid, "slot-check")
    with pytest.raises(SystemExit, match="--busy"):
        run_cli("--user", uid, "slot-check", "--offered", later.isoformat())


def _booking(p, calendar="google_calendar", write=True):
    p["user"]["availability"].update({"timezone": "America/Chicago", "windows": AV["windows"], "calendars": [
        {"name": "Home", "kind": "personal", "write": write}, {"name": "Office", "kind": "work"}]})
    p["automation"].setdefault("integrations", {})["calendar"] = calendar
    p["automation"]["morning_routine"] = {"interview_booking": "auto"}


def test_interview_booking_auto_needs_a_calendar_and_one_write_calendar(home):
    uid = install_example("new-grad-marketing")
    assert P.validate(_edit(uid, _booking)) == []
    assert any("integrations.calendar" in e for e in P.validate(_edit(uid, lambda p: _booking(p, "none"))))
    assert any("write: true" in e for e in P.validate(_edit(uid, lambda p: _booking(p, write=False))))


def test_interview_booking_auto_needs_a_known_timezone_and_real_blocked_dates(home):
    uid = install_example("new-grad-marketing")

    def problems(**availability):
        def change(p):
            _booking(p)
            p["user"]["availability"].update(availability)
        return P.validate(_edit(uid, change))
    assert any("timezone" in e for e in problems(timezone=""))
    assert any("Unknown timezone" in e for e in problems(timezone="America/Nowhere"))
    assert len(problems(timezone="America/Chicago", blocked_dates=["2026-12-26..2026-12-24", "2026-02-30"])) == 2


def test_morning_routine_books_from_a_scheduling_link_when_auto(home):
    uid = install_example("new-grad-marketing")
    ask = render("morning-routine", uid)
    _edit(uid, _booking)
    text = render("morning-routine", uid)
    flat = " ".join(text.split())
    assert "never open, read or write a calendar" not in text and "never open, read or write a calendar" in ask
    assert "Phenom, Microsoft Bookings, Ashby, Lever, GoodTime, Calendly, Rippling" in flat
    assert "Read the calendars Home, Office" in flat and "slot-check --busy <file>" in flat
    assert "30 minutes clear of other interviews and 30 minutes clear of work appointments" in flat
    assert 'Only after the confirmation page or email: add an event to the "Home" calendar' in flat
    assert "alerts 30 and 10 minutes before" in flat and "meeting ID and passcode, the reschedule link" in flat
    assert "--length 30 --before <deadline ISO>" in flat and "all-day event on the deadline's day" in flat
    assert "book nothing, and list it under \"Needs you first\"" in flat and "Never guess" in flat
    assert '"Interviews booked"' in flat and "except a scheduling link as below" in flat
    assert "A paused run books nothing" in flat and 'runlog add "<tracker id> book <round>" --kind role' in flat
    assert "the scheduler's confirmation email, the run log" in flat
    assert "Skip a deadline that already has its all-day event there" in flat
    dry = render("morning-routine", uid, dry_run=True)
    assert "slot-check" not in dry and "never open, read or write a calendar" in dry


def test_a_booking_has_its_own_run_log_item_after_the_application(home):
    from jobsearch_agent import safety
    udir = paths.user_dir(install_example("new-grad-marketing"))
    safety.log_run(udir, "role", "42", "submitted", new=True)
    safety.log_run(udir, "role", "42 book phone screen", "started", new=True)
    assert safety.log_run(udir, "role", "42 book phone screen", "filled")["status"] == "filled"
