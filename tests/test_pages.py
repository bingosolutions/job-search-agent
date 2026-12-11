import datetime as dt
import json

import pytest

from conftest import install_example, run_cli
from jobsearch_agent import pages, paths, profile as P
from jobsearch_agent.schedule import render
from jobsearch_agent.tracker import Tracker

TODAY = dt.date.today().isoformat()
EVIL = '<script>alert(1)</script>"><img src=x onerror=alert(2)>'
REPORT = f"""# Morning run {TODAY}
Searched 40, 5 fits, 3 drafted, 2 submitted. Chrome and LinkedIn ran.

## Needs your reply
- Brightline Foods recruiter asked for times to talk {EVIL}

## Questions for you
- none

## Needs you first
- **Pinecrest Labs, Analyst**: account-walled portal, finish it yourself
- None
- None of the Oldtown form saved: start it again

## Submitted today
- Brightline Foods, Marketing Coordinator
"""


def _setup(home, notify=None):
    uid = install_example("new-grad-marketing")
    if notify:
        path = paths.profile_path(uid)
        prof = P.load(path)
        prof["automation"]["notify"] = notify
        P.save(prof, path)
    d = paths.user_dir(uid)
    t = Tracker(paths.tracker_path(uid))
    for company, role, status, url in [
        ("Brightline Foods", "Marketing Coordinator", "applied", "https://jobs.example.com/1"),
        ("Pinecrest Labs", "Analyst", "needs-user", "javascript:alert(3)"),
        ("Evil Co " + EVIL, "Role " + EVIL, "interviewing", 'https://x.example.com/" onmouseover="alert(4)'),
        ("Oldtown Bakery", "Brand Assistant", "new", ""),
    ]:
        row, _ = t.add({"company": company, "title": role, "url": url})
        t.update(row["id"], status=status)
    t.save()
    (d / "outreach.csv").write_text(
        "date,company,role,person,title,channel,address or link,status,notes\n"
        f"{TODAY},Brightline Foods Inc.,Marketing Coordinator,Pat Example,Recruiter,email,pat@example.com,sent,\n"
        f"{TODAY},Brightline Foods,Marketing Coordinator,Sam Example,Manager,linkedin,https://example.com/sam,replied,\n",
        encoding="utf-8")
    (d / "reports").mkdir(parents=True, exist_ok=True)
    (d / "reports" / f"{TODAY}-morning.md").write_text(REPORT, encoding="utf-8")
    return uid, d


def test_report_sections_skip_none_and_other_headings():
    s = pages.report_sections(REPORT)
    assert s["Needs your reply"] == [f"Brightline Foods recruiter asked for times to talk {EVIL}"]
    assert s["Needs you first"] == ["Pinecrest Labs, Analyst: account-walled portal, finish it yourself",
                                    "None of the Oldtown form saved: start it again"]


def test_pipeline_page_is_self_contained_and_escaped(home, capsys):
    uid, d = _setup(home)
    run_cli("--user", uid, "page")
    out = d / "pipeline.html"
    assert capsys.readouterr().out.strip() == str(out)
    html = out.read_text(encoding="utf-8")
    assert "<script>alert" not in html and "<img" not in html and 'href="javascript' not in html
    assert '" onmouseover="' not in html and "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "Content-Security-Policy" in html and "default-src 'none'" in html
    assert not any(t in html for t in ("<link", "@import", "url(", "@font-face"))  # nothing fetched
    assert html.count("<script>") == 1 and "prefers-color-scheme:dark" in html
    for status in ("applied", "needs-user", "interviewing", "new"):
        assert f'<h2 class="grp">{status} ' in html
    assert "Pat Example (email, sent)" in html and "Sam Example (linkedin, replied)" in html
    assert "account-walled portal" in html and "Analyst" in html
    assert '<b>2</b><span class="mute">Outreach sent' in html and "<td>2 sent<ul>" in html  # a replied row was sent


def test_page_out_option(home, tmp_path):
    uid, _ = _setup(home)
    run_cli("--user", uid, "page", "--out", str(tmp_path / "p.html"))
    assert (tmp_path / "p.html").read_text(encoding="utf-8").startswith("<!DOCTYPE html>")


def test_short_summary_counts_today_and_stays_short(home, capsys):
    uid, d = _setup(home)
    run_cli("--user", uid, "questions", "add", "--role", "Brightline Foods - Marketing Coordinator",
            "--question", "Are you willing to travel?", "--options", "Yes", "No")
    capsys.readouterr()
    run_cli("--user", uid, "summary", "--short")
    text = capsys.readouterr().out.strip()
    assert text.startswith("Job search ") and len(text) <= 200
    assert "1 submitted, 1 reply (1 yes), 4 need you." in text
    assert "First: Brightline Foods recruiter" in text


def test_short_summary_follows_notify(home, capsys):
    uid, d = _setup(home, notify="never")
    run_cli("--user", uid, "summary", "--short")
    assert capsys.readouterr().out == ""
    quiet = {"date": TODAY, "submitted": 0, "replies_yes": 0, "replies_no": 0, "needs_reply": [],
             "needs_you_first": [], "open_questions": 0}
    assert pages.short_text(quiet, "only_on_change") == ""
    assert "0 submitted, 0 replies, 0 need you." in pages.short_text(quiet, "always")
    long = {**quiet, "needs_reply": ["x" * 500]}
    assert len(pages.short_text(long, "only_on_change")) == 200


def test_summary_ignores_an_old_report(home):
    _, d = _setup(home)
    old = d / "reports" / "2000-01-01-morning.md"
    s = pages.day_summary([], old, REPORT, 0)
    assert s["needs_reply"] == [] and s["needs_you_first"] == []


def test_questions_add_page_import(home, capsys, tmp_path):
    uid, d = _setup(home)
    role = "Pinecrest Labs - Analyst"

    def add(question, *options):
        run_cli("--user", uid, "questions", "add", "--role", role, "--question", question,
                *(["--options", *options] if options else []))
        return json.loads(capsys.readouterr().out)

    outs = [add("Salary expectation?"), add("Salary\n  expectation?"), add("Pick one " + EVIL, "A " + EVIL, "B")]
    assert [o["created"] for o in outs] == [True, False, True]
    first, third = outs[0]["id"], outs[2]["id"]

    run_cli("--user", uid, "questions", "page")
    html = (d / "questions.html").read_text(encoding="utf-8")
    assert "<script>alert" not in html and "<img" not in html
    assert html.count('type="radio"') == 2 and html.count("<textarea") == 1
    assert f'data-id="{first}"' in html and "jsa-answers-" in html
    capsys.readouterr()

    answers = tmp_path / "answers.json"
    answers.write_text(json.dumps({"answers": [{"id": first, "answer": "Open to discussing the range"},
                                               {"id": "nope", "answer": "ignored"}]}), encoding="utf-8")
    run_cli("--user", uid, "questions", "import", str(answers))
    assert json.loads(capsys.readouterr().out) == {
        "imported": 1, "still_open": 1, "answers_file": str(d / "answers.md")}
    md = (d / "answers.md").read_text(encoding="utf-8")
    assert md.startswith("# Answers\n") and "## Salary expectation?\nOpen to discussing the range\n" in md

    run_cli("--user", uid, "questions", "import", str(answers))  # importing twice adds nothing
    assert json.loads(capsys.readouterr().out)["imported"] == 0
    assert (d / "answers.md").read_text(encoding="utf-8") == md

    run_cli("--user", uid, "questions", "list")
    assert [q["id"] for q in json.loads(capsys.readouterr().out)] == [third]


def test_import_rejects_a_wrong_file(home, tmp_path):
    uid, _ = _setup(home)
    bad = tmp_path / "bad.json"
    bad.write_text("[1, 2]", encoding="utf-8")
    with pytest.raises(SystemExit, match="Not an answers file"):
        run_cli("--user", uid, "questions", "import", str(bad))


def test_morning_routine_refreshes_page_and_notifies(home):
    uid = install_example("new-grad-marketing")
    text = render("morning-routine", uid)
    assert "questions add --role" in text and "questions page" in text
    assert "page` to refresh the pipeline page" in text and "pipeline.html" in text
    assert "summary --short`. If it prints a line" in text
    path = paths.profile_path(uid)
    prof = P.load(path)
    prof["automation"]["notify"] = "never"
    P.save(prof, path)
    assert "Send no notification" in render("morning-routine", uid)
