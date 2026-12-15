import datetime as dt
import json

import pytest

from conftest import install_example, run_cli
from jobsearch_agent import paths, people as PE

PROF = {"application": {"current_employers": [{"name": "Globex"}], "people_to_avoid": ["Pat Doe"]}}
DAY = dt.date(2026, 12, 14)
# Search results in the shape web search returns them, with made-up people.
RESULTS = [
    {"title": "Riley Stone - Senior Technical Recruiter - Acme", "url": "https://www.linkedin.com/in/riley-stone/?_l=en"},
    {"title": "Sam Lee - Head of Data at Acme | LinkedIn", "url": "https://uk.linkedin.com/in/samlee"},
    {"title": "Jo Park - Recruiter @ Initech", "url": "https://www.linkedin.com/in/jopark/"},
    {"title": "Ava Cole - Acme", "url": "https://www.linkedin.com/in/avacole/"},
    {"title": "Pat Doe - Talent Partner - Acme", "url": "https://www.linkedin.com/in/patdoe/"},
    {"title": "Acme careers", "url": "https://acme.example/careers"},
    {"title": "Kim Wu - Recruiter - Acme Rockets", "url": "https://www.linkedin.com/in/kimwu/"},
]


@pytest.mark.parametrize("title, want", [
    ("Riley Stone - Senior Technical Recruiter - Acme", ("Riley Stone", "Senior Technical Recruiter", "Acme")),
    ("Sam Lee - Head of Data at Acme | LinkedIn", ("Sam Lee", "Head of Data", "Acme")),
    ("Jo Park - Recruiter @ Initech", ("Jo Park", "Recruiter", "Initech")),
    ("Ava Cole - Acme", ("Ava Cole", "", "Acme")),
    ("Lee Ray – VP, Sales – Acme Inc. – LinkedIn", ("Lee Ray", "VP, Sales", "Acme Inc.")),
    ("Acme careers", None),
])
def test_parse_title(title, want):
    assert PE.parse_title(title) == want


def test_add_results_keeps_same_company_recruiters_and_managers_only():
    rows = []
    new = PE.add_results(rows, PROF, "Acme Inc", RESULTS, DAY)
    got = {(r["person"], r["kind"], r["link"]) for r in new}
    # Kim Wu works at "Acme Rockets", another company; Jo Park at Initech; Ava Cole has no title; Pat Doe is avoided.
    assert got == {("Riley Stone", "recruiter", "https://www.linkedin.com/in/riley-stone"),
                   ("Sam Lee", "manager", "https://www.linkedin.com/in/samlee")}
    assert all(r["status"] == "found" and r["confirmed"] == "" for r in rows)
    assert PE.add_results(rows, PROF, "Acme Inc", RESULTS, DAY) == []  # the same links are not added twice


def test_current_employer_is_never_searched_into_the_list():
    assert PE.add_results([], PROF, "Globex", [{"title": "Lu Fox - Recruiter - Globex",
                                                 "url": "https://www.linkedin.com/in/lufox"}], DAY) == []


def test_search_result_is_never_fresh_until_confirmed():
    rows = []
    PE.add_results(rows, PROF, "Acme", RESULTS[:1], DAY)
    assert not PE.listing(rows, "acme", today=DAY)[0]["fresh"]
    PE.confirm(rows, "https://www.linkedin.com/in/riley-stone/", DAY)
    assert PE.listing(rows, "Acme", today=DAY)[0]["fresh"]
    assert not PE.fresh(rows[0], DAY + dt.timedelta(days=PE.FRESH_DAYS + 1))


def test_left_and_bounced_people_drop_out_and_cannot_be_confirmed():
    rows = []
    PE.add_results(rows, PROF, "Acme", RESULTS[:2], DAY)
    PE.mark(rows, "https://www.linkedin.com/in/riley-stone", "bounced", "riley.stone@acme.example")
    PE.mark(rows, "https://uk.linkedin.com/in/samlee", "left")
    assert PE.listing(rows, "Acme", today=DAY) == []
    assert PE.gone(rows) == {("sam lee", "acme")}
    with pytest.raises(ValueError, match="marked bounced"):
        PE.confirm(rows, "https://www.linkedin.com/in/riley-stone", DAY)
    with pytest.raises(ValueError, match="left or bounced"):
        PE.mark(rows, "https://uk.linkedin.com/in/samlee", "found")


def test_company_is_searched_at_most_once_a_month():
    rows = []
    PE.add_results(rows, PROF, "Acme", RESULTS[:1], DAY)
    assert PE.searched_recently(rows, "ACME inc", DAY + dt.timedelta(days=PE.SEARCH_DAYS - 1))
    assert not PE.searched_recently(rows, "Acme", DAY + dt.timedelta(days=PE.SEARCH_DAYS))
    assert not PE.searched_recently(rows, "Initech", DAY)


def test_queries_target_linkedin_profiles_and_the_team():
    q = PE.queries('Acme "Labs"', team="Data Platform")
    assert all(s.startswith('site:linkedin.com/in "Acme Labs"') for v in q.values() for s in v)
    assert '"Data Platform"' in q["manager"][0]
    assert len(PE.queries("Acme")["manager"]) == 1
    assert PE.queries("Acme", person='Riley "R" Stone') == {"person": ['site:linkedin.com/in "Riley R Stone" "Acme"']}


def test_cli_round_trip(home, tmp_path, capsys):
    uid = install_example("new-grad-marketing")
    res = tmp_path / "results.json"
    res.write_text(json.dumps(RESULTS), encoding="utf-8")
    run_cli("--user", uid, "people", "add", "--company", "Acme", "--results", str(res))
    assert {r["person"] for r in json.loads(capsys.readouterr().out)} == {"Riley Stone", "Sam Lee", "Pat Doe"}
    run_cli("--user", uid, "people", "add", "--company", "Acme", "--results", str(res))
    assert json.loads(capsys.readouterr().out)["searched_recently"] is True
    run_cli("--user", uid, "people", "confirm", "https://www.linkedin.com/in/samlee")
    capsys.readouterr()
    run_cli("--user", uid, "people", "list", "--company", "Acme", "--kind", "manager")
    [r] = json.loads(capsys.readouterr().out)
    assert r["fresh"] and r["status"] == "confirmed"
    assert (paths.user_dir(uid) / "people.csv").exists()
    with pytest.raises(SystemExit, match="needs --company"):
        run_cli("--user", uid, "people", "list")
    with pytest.raises(SystemExit, match="No one with the link"):
        run_cli("--user", uid, "people", "mark-left", "https://www.linkedin.com/in/nobody")


def _known(status="confirmed"):
    return [{"company": "Acme", "person": "Riley Stone", "title": "Recruiter", "kind": "recruiter",
             "link": "https://www.linkedin.com/in/rileystone", "found": "2026-11-01", "confirmed": "2026-11-02",
             "status": status, "notes": ""}]


@pytest.mark.parametrize("results, want", [
    ([{"title": "Riley Stone - Recruiter - Acme | LinkedIn", "url": "https://www.linkedin.com/in/rileystone"}], "there"),
    ([{"title": "Riley Stone - Talent Lead - Globex", "url": "https://www.linkedin.com/in/rileystone/"}], "left"),
    # Another Riley Stone elsewhere is a stranger, not a job change: the saved link doesn't match.
    ([{"title": "Riley Stone - Talent Lead - Globex", "url": "https://www.linkedin.com/in/riley-stone-2"},
      {"title": "Riley Stone - Nurse - Mercy", "url": "https://www.linkedin.com/in/rstone"}], "unknown"),
    ([{"title": "Riley Stone - Talent Lead - Globex", "url": "https://www.linkedin.com/in/riley-stone-2"}], "unknown"),
    ([{"title": "Riley Stone - Globex", "url": "https://www.linkedin.com/in/rileystone"}], "unknown"),
    ([], "unknown"),
])
def test_check_matches_by_saved_link(results, want):
    rows = _known()
    assert PE.check(rows, "Acme Inc", "Riley Stone", results) == want
    assert (rows[0]["status"] == "left") == (want == "left")
    assert PE.gone(rows) == ({("riley stone", "acme")} if want == "left" else set())


def test_check_keeps_a_bounced_row_as_it_is():
    rows = _known("bounced")
    moved = [{"title": "Riley Stone - Talent Lead - Globex", "url": "https://www.linkedin.com/in/rileystone"}]
    assert PE.check(rows, "Acme", "Riley Stone", moved) == "left"
    assert rows[0]["status"] == "bounced" and rows[0]["notes"] == ""


def test_check_without_a_saved_link_needs_one_name_match():
    one = [{"title": "Kim Wu - Director of Data at Globex", "url": "https://www.linkedin.com/in/kimwu"}]
    rows = []
    assert PE.check(rows, "Acme", "Kim Wu", one, today=dt.date(2026, 12, 1)) == "left"
    assert rows[0]["status"] == "left" and rows[0]["notes"] == "now Director of Data at Globex"
    assert not PE.searched_recently(rows, "Acme", today=dt.date(2026, 12, 1))
    two = one + [{"title": "Kim Wu - Analyst - Initech", "url": "https://www.linkedin.com/in/kimwu2"}]
    assert PE.check([], "Acme", "Kim Wu", two) == "unknown"


def test_nudges_skip_people_who_left(home, tmp_path, capsys):
    uid = install_example("new-grad-marketing")
    d = paths.user_dir(uid)
    (d / "outreach.csv").write_text(
        "date,company,role,person,title,channel,address or link,status,notes\n"
        "2026-01-02,Acme,Analyst,Riley Stone,Recruiter,email,riley@acme.example,sent,\n", encoding="utf-8")
    run_cli("--user", uid, "nudges")
    assert [r["person"] for r in json.loads(capsys.readouterr().out)] == ["Riley Stone"]
    res = tmp_path / "riley.json"
    res.write_text(json.dumps([{"title": "Riley Stone - Talent Lead - Globex",
                                "url": "https://www.linkedin.com/in/rileystone"}]), encoding="utf-8")
    check = ["--user", uid, "people", "check", "--company", "Acme", "--person", "Riley Stone", "--results", str(res)]
    run_cli(*check, "--dry-run")
    assert json.loads(capsys.readouterr().out)["status"] == "left"
    assert not (d / "people.csv").exists()
    run_cli(*check)
    assert json.loads(capsys.readouterr().out)["status"] == "left"
    run_cli("--user", uid, "nudges")
    assert json.loads(capsys.readouterr().out) == []


def test_routine_finds_people_by_web_search_and_never_dates_a_search_result(home):
    from jobsearch_agent.schedule import render
    from jobsearch_agent import profile as P
    uid = install_example("new-grad-marketing")
    path = paths.profile_path(uid)
    prof = P.load(path)
    prof["permissions"]["standing_approvals"] = ["email_outreach", "follow_up_email"]
    prof["automation"]["morning_routine"] = {"sender_email": "jordan@example.com"}
    P.save(prof, path)
    text = " ".join(render("morning-routine", uid).split())
    assert "people queries --company" in text and "people add --company" in text and "people confirm" in text
    assert "a search result has no date and never counts" in text
    assert "a manager only if their title fits the role's team" in text and "with `--force`" in text
    assert "people mark-bounced" in text and "people check --company" in text
    assert "`people check` only with `--dry-run`" in " ".join(render("morning-routine", uid, True).split())


def test_results_must_be_a_list_of_objects(home, tmp_path):
    uid = install_example("new-grad-marketing")
    res = tmp_path / "bad.json"
    res.write_text(json.dumps({"results": []}), encoding="utf-8")
    with pytest.raises(SystemExit, match="must be a JSON list"):
        run_cli("--user", uid, "people", "add", "--company", "Acme", "--results", str(res))


def test_name_only_results_use_the_job_and_company_from_the_result_text():
    rows = []
    new = PE.add_results(rows, PROF, "Acme", [
        {"name": "Riley Stone", "job": "Technical Recruiter", "company": "Acme Inc",
         "url": "https://ie.linkedin.com/in/rileystone"},
        {"name": "Jo Park", "job": "Recruiter", "company": "Acme Rockets", "url": "https://www.linkedin.com/in/jopark"},
        {"title": "Sam Lee", "url": "https://www.linkedin.com/in/samlee"},  # name only, nothing to go on
    ], today=dt.date(2026, 12, 1))
    assert [(r["person"], r["kind"], r["link"]) for r in new] == [
        ("Riley Stone", "recruiter", "https://www.linkedin.com/in/rileystone")]
    moved = [{"name": "Riley Stone", "job": "Talent Lead", "company": "Globex",
              "url": "https://www.linkedin.com/in/rileystone"}]
    assert PE.check(rows, "Acme", "Riley Stone", moved) == "left"
