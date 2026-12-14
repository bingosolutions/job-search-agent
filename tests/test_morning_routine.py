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
    assert text.count("Not pre-approved") == 7
    assert "click Submit, confirm" not in text
    assert "discover --add" not in text


def test_morning_routine_acts_on_standing_approvals(home):
    uid = install_example("new-grad-marketing")

    def grant(prof):
        _with_employer_and_targets(prof)
        prof["permissions"]["standing_approvals"] = [
            "submit_clean_applications", "email_outreach", "linkedin_outreach", "rejection_thank_you",
            "follow_up_email", "referral_ask"]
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
    letter = check("At Day Job LLC I ran campaigns.", prof)
    assert any(i["type"] == "current_employer" for i in letter["issues"])
    resume = check("At Day Job LLC I ran campaigns.", prof, kind="resume")
    assert not any(i["type"] == "current_employer" for i in resume["issues"])
    other = jobs.normalize({"id": "y", "title": "Marketing Coordinator", "company": "Hidden Corporation Labs",
                            "location": "Chicago, IL", "description": "Entry level marketing."})
    assert not any("current employer" in e for e in evaluate(other, prof)["excluded_because"])


@pytest.mark.parametrize("location,scope,fit", [
    ("Remote (US)", None, 1.0), ("Remote (US/Canada)", None, 1.0), ("Remote - US - East", None, 1.0),
    ("Remote, United States - CA, NY", None, 1.0), ("Remote - California", None, 0.0), ("Ontario - Remote", None, 0.0),
    ("Remote (UK)", "UK", 1.0), ("Remote - USA", "UK", 0.0), ("Remote - Latin America", None, 0.0),
])
def test_remote_fit_follows_the_remote_scope(location, scope, fit):
    from jobsearch_agent.evaluate import _remote_fit
    loc = {"name": "Remote", **({"remote_scope": scope} if scope else {})}
    assert _remote_fit({"location": location, "work_arrangement": "remote"}, loc) == fit


def test_morning_linkedin_searches_carry_the_home_location(home):
    uid = install_example("new-grad-marketing")
    assert "linkedin.com/jobs/search/?keywords=Marketing+Coordinator&location=Chicago&f_TPR=r86400" in render("morning-routine", uid)


def test_remote_scope_defaults_to_the_home_country():
    from jobsearch_agent.evaluate import _remote_fit
    job = {"location": "Remote (Germany)", "work_arrangement": "remote"}
    assert _remote_fit(job, {"name": "Remote"}, "Germany") == 1.0
    assert _remote_fit(job, {"name": "Remote"}) == 0.0


def test_morning_routine_refuses_an_invalid_profile(home):
    uid = install_example("new-grad-marketing")
    _edit(uid, lambda p: p["permissions"].__setitem__("standing_approvals", ["email_outreach"]))
    with pytest.raises(SystemExit, match="sender_email"):
        render("morning-routine", uid)


def test_morning_routine_skips_gmail_without_a_sender(home):
    uid = install_example("new-grad-marketing")
    assert "skip Gmail" in render("morning-routine", uid)


def test_morning_routine_never_edits_the_profile(home):
    uid = install_example("new-grad-marketing")
    text = render("morning-routine", uid)
    assert "to the profile's company_groups" not in text
    assert "Proposed profile changes" in text


def test_morning_routine_batches_account_walled_portals(home):
    uid = install_example("new-grad-marketing")
    text = render("morning-routine", uid)
    assert "create an account, type or set a password" in text
    assert 'sign-in batch at the top of "Needs you first"' in text
    assert '"sign-in: google"' in text and '"sign-in: password"' in text
