import pytest

from conftest import install_example
from jobsearch_agent import jobs, paths, profile as P
from jobsearch_agent.draftcheck import check
from jobsearch_agent.evaluate import evaluate
from jobsearch_agent.schedule import render


def _edit(uid, change):
    path = paths.profile_path(uid)
    prof = P.load(path)
    change(prof)
    P.save(prof, path)
    return prof


def _with_employer_and_targets(prof):
    prof["application"]["current_employers"] = [
        {"name": "Hidden Corp", "mention": "never"},
        {"name": "Day Job LLC", "mention": "resume_only", "refer_to_as": "my current company"},
    ]
    prof["objectives"]["companies_target"] = ["Dream Co", "Second Co"]
    prof["objectives"]["company_groups"] = [{"name": "Coffee", "companies": ["Dream Co", "Bean Co"]}]


def test_morning_routine_drafts_without_standing_approvals(home):
    uid = install_example("new-grad-marketing")
    text = render("morning-routine", uid)
    assert text.count("Not pre-approved") == 4
    assert "click Submit, confirm" not in text


def test_morning_routine_acts_on_standing_approvals(home):
    uid = install_example("new-grad-marketing")

    def grant(prof):
        _with_employer_and_targets(prof)
        prof["permissions"]["standing_approvals"] = [
            "submit_clean_applications", "email_outreach", "linkedin_outreach", "rejection_thank_you"]
        prof["automation"]["morning_routine"] = {"sender_email": "jordan@example.com", "emails_per_day": 20}

    _edit(uid, grant)
    text = render("morning-routine", uid)
    assert "Not pre-approved" not in text
    assert "click Submit, confirm" in text and "jordan@example.com" in text
    assert "about 20 a day" in text and "at most 10 profile visits" in text
    assert "Never name: Hidden Corp" in text and 'Day Job LLC (call it "my current company")' in text
    assert "top target companies first: Dream Co, Second Co" in text and "Coffee: Dream Co, Bean Co" in text
    assert "never solve a captcha" in text.lower()


def test_email_approval_needs_a_sender(home):
    uid = install_example("new-grad-marketing")
    prof = _edit(uid, lambda p: p["permissions"].__setitem__("standing_approvals", ["email_outreach"]))
    assert any("sender_email" in e for e in P.validate(prof))


def test_current_employer_is_never_a_match_or_named(home):
    uid = install_example("new-grad-marketing")
    prof = _edit(uid, _with_employer_and_targets)
    job = jobs.normalize({"id": "x", "title": "Marketing Coordinator", "company": "Hidden Corp",
                          "location": "Chicago, IL", "description": "Entry level marketing."})
    assert any("current employer" in e for e in evaluate(job, prof)["excluded_because"])
    res = check("At Hidden Corp I ran campaigns.", prof)
    assert any(i["type"] == "current_employer" for i in res["issues"])
    assert not any(i["type"] == "current_employer" for i in check("At Day Job LLC I ran campaigns.", prof)["issues"])


@pytest.mark.parametrize("location,fit", [("Remote (US)", 1.0), ("Remote - California", 0.0), ("Ontario - Remote", 0.0)])
def test_remote_tied_to_another_place_is_not_a_fit(location, fit):
    from jobsearch_agent.evaluate import _remote_fit
    assert _remote_fit({"location": location, "work_arrangement": "remote"}, {"name": "Remote"}) == fit
