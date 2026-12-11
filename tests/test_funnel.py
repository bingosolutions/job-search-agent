import csv
import json

import pytest

from conftest import install_example, run_cli
from jobsearch_agent import funnel, paths, profile as P
from jobsearch_agent.evaluate import evaluate
from jobsearch_agent.schedule import render


def _prof():
    return {
        "objectives": {"target_titles": ["Marketing Coordinator", "Content Writer"],
                       "company_groups": [{"name": "Coffee", "companies": ["Bean Co", "Roast Inc"]}]},
        "strategy": {"role_types": [{"name": "Social", "keywords": ["social media"]}]},
    }


def _row(i, company="Bean Co", role="Marketing Coordinator", status="applied", notes="", **extra):
    return {"id": str(i), "company": company, "role": role, "status": status, "notes": notes, **extra}


def test_role_type_and_company_group():
    prof = _prof()
    assert funnel.role_type("Social Media Specialist", prof) == "Social"
    assert funnel.role_type("Senior Marketing Coordinator", prof) == "Marketing Coordinator"
    assert funnel.role_type("Content Strategist", prof) == "Content Writer"
    assert funnel.role_type("Forklift Operator", prof) == "other"
    assert funnel.company_group("Roast, Inc.", prof) == "Coffee"
    assert funnel.company_group("Tea Shop", prof) == "other"
    assert funnel.company_group("Beanstalk Labs", prof) == "other"


def test_applications_stages_and_splits():
    prof = _prof()
    rows = [
        _row(1, status="interviewing", channel="company_site", cover_letter="yes", cover_variant="warm"),
        _row(2, status="closed", notes="2026-11-01: Applied 2026-11-01 (morning run) | 2026-11-09: Rejected"),
        _row(3, status="closed", notes="2026-11-01: Applied via Easy Apply | 2026-11-05: Interview: phone screen"),
        _row(4, company="Tea Shop", status="applied", notes="2026-11-02: Replied: wants a portfolio"),
        _row(5, company="Tea Shop", role="Content Writer", status="applied"),
        _row(6, status="new"),
        _row(7, status="closed", notes="2026-11-02: not a fit"),
        _row(8, status="offer"),
    ]
    outreach = [
        {"company": "Bean Co", "role": "Marketing Coordinator", "title": "Talent Partner", "status": "sent"},
        {"company": "Bean Co", "role": "Marketing Coordinator", "title": "Head of Marketing", "status": "sent"},
        {"company": "Tea Shop", "role": "Content Writer", "title": "Recruiter", "status": "replied"},
        {"company": "Tea Shop", "role": "Marketing Coordinator", "title": "CMO", "status": "Bounced: no mailbox"},
    ]
    apps = {a["id"]: a for a in funnel.applications(rows, outreach, prof)}
    assert set(apps) == {"1", "2", "3", "4", "5", "8"}
    assert apps["2"]["replied"] is False  # a rejection is not a reply
    assert apps["3"]["interview"] and apps["3"]["channel"] == "easy_apply"
    assert apps["4"]["replied"] and not apps["4"]["interview"] and apps["4"]["contact"] == "none"
    assert apps["5"]["replied"] and apps["5"]["contact"] == "recruiter"
    assert apps["1"]["contact"] == "both" and apps["1"]["variant"] == ["cover_opening: warm"]
    assert apps["8"]["offer"] and apps["8"]["interview"]

    s = funnel.summarize(list(apps.values()), prof)
    assert s["totals"] == {"name": "all", "applied": 6, "replied": 5, "interview": 3, "offer": 1,
                           "reply_rate": 0.833, "interview_rate": 0.5}
    groups = {g["name"]: g for g in s["by"]["company_group"]}
    assert groups["Coffee"]["applied"] == 4 and groups["other"]["applied"] == 2
    md = funnel.markdown(s)
    assert "## By company group" in md and "| Coffee | 4 |" in md and "Change course" not in md


def test_no_reply_flags_after_threshold():
    prof = _prof()
    prof["strategy"]["no_reply_after"] = 3
    rows = [_row(i, company="Tea Shop") for i in range(3)] + [_row(9, status="interviewing")]
    s = funnel.summarize(funnel.applications(rows, [], prof), prof)
    assert any("Company group 'other': 3 applications and no replies" in f for f in s["flags"])
    assert not any(f.startswith("All applications") for f in s["flags"])
    assert funnel.markdown(s).index("## Change course") < funnel.markdown(s).index("All applications")

    rows = [_row(i) for i in range(3)]
    flags = funnel.summarize(funnel.applications(rows, [], prof), prof)["flags"]
    assert len(flags) == 1 and flags[0].startswith("All applications: 3 sent and no replies")


def test_pick_variant_balances_by_use():
    prof = {"application": {"variants": [
        {"id": "warm", "kind": "cover_opening", "text": "a"},
        {"id": "numbers", "kind": "cover_opening", "text": "b"},
        {"id": "short", "kind": "outreach_style", "text": "c"}]}}
    assert funnel.pick_variant(prof, [], "cover_opening")["id"] == "warm"
    picked = funnel.pick_variant(prof, [{"cover_variant": "warm"}], "cover_opening")
    assert picked["id"] == "numbers" and picked["record_with"] == "--set cover_variant=numbers"
    with pytest.raises(ValueError):
        funnel.pick_variant({"application": {}}, [], "outreach_style")


def test_fit_adjustments_need_enough_data():
    prof = _prof()
    replied = [_row(i, status="interviewing") for i in range(10)]
    silent = [_row(i + 20, company="Tea Shop", role="Content Writer") for i in range(10)]
    stats = funnel.fit_stats(funnel.applications(replied + silent, [], prof))
    adj = funnel.fit_adjustments({"company": "Roast Inc", "title": "Marketing Coordinator"}, prof, stats)
    assert [p for p, _ in adj] == [0.5, 0.5]
    assert "company group 'Coffee' got replies to 10 of 10 applications (100%) vs 50% overall" in adj[0][1]
    assert [p for p, _ in funnel.fit_adjustments({"company": "Tea Shop", "title": "Content Writer"}, prof, stats)] \
        == [-0.5, -0.5]

    few = funnel.fit_stats(funnel.applications(replied[:9] + silent[:9], [], prof))
    assert funnel.fit_adjustments({"company": "Roast Inc", "title": "Marketing Coordinator"}, prof, few) == []
    assert funnel.fit_stats([]) is None


def _write_tracker(uid, rows):
    path = paths.tracker_path(uid)
    cols = ["id", "company", "role", "status", "notes", "channel", "cover_letter", "cover_variant"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def test_funnel_cli_and_evaluate_breakdown(home, capsys):
    uid = install_example("new-grad-marketing")
    prof = P.load(paths.profile_path(uid))
    title = prof["objectives"]["target_titles"][0]
    _write_tracker(uid, [_row(i, company="Silent Co", role=title) for i in range(25)])

    run_cli("--user", uid, "funnel")
    assert "All applications: 25 sent and no replies" in capsys.readouterr().out

    run_cli("--user", uid, "funnel", "--json", "--save")
    assert json.loads(capsys.readouterr().out)["totals"]["applied"] == 25
    assert list((paths.user_dir(uid) / "reports").glob("*-funnel.md"))

    _write_tracker(uid, [_row(i, company="Silent Co", role=title, status="interviewing") for i in range(12)]
                   + [_row(i + 20, company="Silent Co", role="Forklift Operator") for i in range(13)])
    job = {"title": title, "company": "Silent Co", "location": "Remote", "description": "x"}
    job_file = home / "job.json"
    job_file.write_text(json.dumps(job))
    run_cli("--user", uid, "evaluate", "--job-file", str(job_file))
    result = json.loads(capsys.readouterr().out)
    plain = evaluate(job, prof)
    assert plain["adjustments_and_caps"] == []
    assert result["adjustments_and_caps"] == [
        f"+0.5: fit-first: role type '{title}' got replies to 12 of 12 applications (100%) vs 48% overall"]
    assert abs(result["rule_score"] - min(10.0, plain["rule_score"] + 0.5)) <= 0.1


def test_variant_cli_records_balance(home, capsys):
    uid = install_example("new-grad-marketing")
    path = paths.profile_path(uid)
    prof = P.load(path)
    prof["application"]["variants"] = [{"id": "a", "kind": "outreach_style", "text": "short and direct"},
                                       {"id": "b", "kind": "outreach_style", "text": "one story"}]
    P.save(prof, path)
    prof["extra_tracker_fields"] = ["channel"]
    P.save(prof, path)
    _write_tracker(uid, [_row(1, outreach_variant="a")])
    run_cli("--user", uid, "track", "update", "1", "--set", "outreach_variant=a")
    capsys.readouterr()
    run_cli("--user", uid, "variant", "pick", "--kind", "outreach_style")
    assert json.loads(capsys.readouterr().out)["id"] == "b"
    assert paths.tracker_path(uid).read_text(encoding="utf-8-sig").splitlines()[0].count("channel") == 1

    prof["application"]["variants"].append({"id": "a", "kind": "cover_opening", "text": "x"})
    assert "application/variants: ids must be unique" in P.validate(prof)


def test_morning_routine_and_weekly_strategy_prompts(home):
    uid = install_example("new-grad-marketing")
    text = render("morning-routine", uid)
    assert "funnel` and keep its \"Change course\" lines" in text
    assert "--set cover_letter=<yes|no>" in text and "'Interview: <next step>'" in text
    assert "variant pick" not in text

    path = paths.profile_path(uid)
    prof = P.load(path)
    prof["application"]["variants"] = [{"id": "warm", "kind": "cover_opening", "text": "Hi"}]
    P.save(prof, path)
    text = render("morning-routine", uid)
    assert "variant pick --kind cover_opening" in text and "--set cover_letter=<yes|no> --set cover_variant=<id>" in text
    assert "outreach_style" not in text

    strat = render("weekly-strategy", uid)
    assert "funnel --save" in strat and "-strategy.md" in strat and "Never edit profile.yaml" in strat
    prof["automation"]["schedules"] = [{"task": "weekly-strategy", "when": "Sundays 6pm"}]
    assert P.validate(prof) == []
