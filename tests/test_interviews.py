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
