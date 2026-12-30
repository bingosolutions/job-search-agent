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
    assert text.count("Not pre-approved") == 9  # follow-ups: one each for LinkedIn and email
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


ALL_APPROVALS = ["submit_clean_applications", "email_outreach", "linkedin_outreach", "rejection_thank_you",
                 "follow_up_email", "referral_ask"]


def _render_with(uid, dry_run=False, **options):
    def grant(prof):
        prof["permissions"]["standing_approvals"] = list(ALL_APPROVALS)
        prof["automation"]["morning_routine"] = {"sender_email": "jordan@example.com", **options}
    _edit(uid, grant)
    return " ".join(render("morning-routine", uid, dry_run=dry_run).split())


def test_a_target_above_ten_is_worked_in_batches(home):
    uid = install_example("new-grad-marketing")
    text = _render_with(uid, applications_per_day=10)
    assert "Pick exactly 10 new roles" in text and "batches" not in text and "Sign in to apply" not in text
    text = _render_with(uid, applications_per_day=50)
    assert "target is 50 submitted applications. Work in batches of 10" in text and "Pick exactly" not in text
    assert "append it to the report" in text and "a short day is reported, never padded" in text
    assert "prefer a form that needs no account" in text and "only when there is no other way" not in text
    assert "similar) at a top target company or a company in a competitor group: make the PDFs" in text
    assert 'At any other company do not prepare an account-walled role: list it in one line under "Sign in to apply"' in text
    assert "base resume for its role family" in text and "/materials/base-resumes/" in text
    assert "one table row per role" in text and "when it is under 50, what stopped the run" in text
    text = _render_with(uid, applications_per_day=100)
    assert "target is 100 submitted applications. Work in batches of 10" in text
    assert "when it is under 100, what stopped the run" in text
    assert "at most 10 profile visits and 20 connection requests a run" in text  # LinkedIn limits stay put
    dry = _render_with(uid, dry_run=True, applications_per_day=50)
    assert "/dry-run/base-resumes/" in dry and "status held" not in dry and "the run log and outreach.csv" not in dry
    assert 'below the "# DRY RUN" line' in dry
    assert 'below the "Sending paused" line when there is one' in text


def test_cold_email_off_leaves_linkedin_and_in_thread_replies(home):
    uid = install_example("new-grad-marketing")
    on = _render_with(uid)
    assert "9. Email the same two people" in on and "10b. Follow-ups" in on and "email-queue.csv" in on
    for dry_run in (False, True):
        text = _render_with(uid, dry_run=dry_run, cold_email=False)
        for gone in ("9. Email", "email_check", "email-queue", "formats", "Run it again before step 9",
                     "Draft each email (", '"Bounced"', "within what is left of the day's email limit"):
            assert gone not in text, gone
        # Follow-ups still run: LinkedIn, and email to verified addresses only.
        assert "10b. Follow-ups, every run, LinkedIn first:" in text and "Email items:" in text
    assert "8. LinkedIn: every submitted role" in text
    text = _render_with(uid, cold_email=False)
    assert "sends no outreach email or any other new email, whatever the standing approvals say, apart from" in text
    assert "Stop email at any limit, warning or verification page; after each, `" in text
    assert "nudges` lists with channel email (its address is verified" in text
    assert "search Gmail for a bounce of it; on one, log the row bounced" in text
    assert "mailbox limit` and send at most its remaining_today" in text and "counts toward `" in text
    assert "no daily email limit holds it back; the pause switch does" in text
    assert "reply once in the same thread only" in text and "mailbox record --sent 1 --bounced 0" in text
    assert "email rows as a reply in the existing thread" in text and "new email to the address" not in text


def test_unknown_product_omit_submits_without_mentioning_it(home):
    uid = install_example("new-grad-marketing")
    hold = _render_with(uid)
    assert "prepare the application, and do not submit it until Jordan Lee answers" in hold
    text = _render_with(uid, unknown_product="omit")
    assert "ask: never claim it and never deny it; the resume, letter and outreach say nothing either way" in text
    assert "the application is submitted as usual. Only when the form itself asks" in text
    assert "prepare the application, and do not submit it until" not in text


def test_recruiter_first_picks_one_person_within_the_invite_cap(home):
    uid = install_example("new-grad-marketing")
    two = _render_with(uid)
    assert "find TWO people" in two and "at most 10 profile visits and 20 connection requests a run" in two
    text = _render_with(uid, outreach_contacts="recruiter_first", linkedin_invites_per_run=12)
    assert "find ONE person, the one most likely to reply" in text and "TWO people" not in text
    assert "people list --company \"<Company>\" --kind recruiter" in text
    assert "Never a vice president, C-level or other senior executive at a larger company" in text
    assert "without opening the profile wherever the button is there" in text
    assert "Send at most 12 connection requests a run" in text and "9. Email the same one person" in text
    assert "to-send` and send each note it lists to its person as a connection request, oldest first" in text
    assert "status held" in text and "drops it after 14 days" in text
    assert "weekly-invite limit or security check" in text


def test_questions_wait_for_the_end_of_the_run(home):
    uid = install_example("new-grad-marketing")
    text = " ".join(render("morning-routine", uid).split())
    assert "Never stop, pause or wait on a question while other work is left" in text
    assert "tracker status needs-user, run log needs-user, the question recorded with `questions add`" in text
    assert 'list it once under "Tabs open for you", and keep working' in text
    order = [text.index(s) for s in ('- "Questions for you"', '- "Tabs open for you"', '- "Needs your reply"',
                                     '- "Change course"', '- "Submitted today"')]
    assert order == sorted(order)


def test_skip_video_applications_drops_video_roles_as_skipped(home):
    uid = install_example("new-grad-marketing")
    off = _render_with(uid)
    assert "No video applications" not in off and "video_required" not in off
    text = _render_with(uid, skip_video_applications=True)
    assert "No video applications: never apply to a role whose application needs a video of" in text
    assert "Every search and drafting helper drops these roles" in text and '"video_required": true' in text
    assert "--status skipped --note 'Skipped: the application needs a video'" in text
    assert 'under "Not prepared and why" as skipped. It is never a "Needs you" item' in text
    assert "never counts toward the day's target" in text
    assert "each role skipped because it needs a video" in text
    dry = _render_with(uid, dry_run=True, skip_video_applications=True)
    assert "--status skipped" not in dry and 'close the tab and list it under "Not prepared and why"' in dry


def test_keep_going_until_target_widens_before_stopping(home):
    uid = install_example("new-grad-marketing")
    off = _render_with(uid, applications_per_day=30)
    assert "Never stop short" not in off and "lists over_limits for (pay floor, years asked)" in off
    text = _render_with(uid, applications_per_day=30, keep_going_until_target=True)
    assert "Never stop short of 30 while an eligible posting is left" in text
    order = [text.index(s) for s in ("a. tracker rows still new, then every row of", "b. the careers page", "c. web searches of public ATS boards",
                                     "d. the same searches for other names", "e. the LinkedIn searches from step 3")]
    assert order == sorted(order)
    assert "Widening never loosens a rule, a profile limit or a LinkedIn limit" in text
    assert "Count only roles submitted (the run log" in text and "a short day is reported, never padded" in text
    assert "at most 10 profile visits and 20 connection requests a run" in text
    small = _render_with(uid, applications_per_day=5, keep_going_until_target=True)
    assert "while fewer than 5 count, come back here and take the next roles through steps 6 to 8" in small
    assert "Drop any posting with over_limits (pay floor, years asked), whatever its verdict" in off
    assert "Never stop short of 5" in small and "when it is under 5, what stopped the run" in small
    # A run that can't submit still has an end.
    dry = _render_with(uid, dry_run=True, applications_per_day=30, keep_going_until_target=True)
    assert "Count only roles filled up to Submit in this run" in dry


def test_commission_only_rule_follows_the_option(home):
    uid = install_example("new-grad-marketing")
    assert "ommission-only jobs" not in _render_with(uid)
    assert "No commission-only jobs." in _render_with(uid, commission_only="never")
    _edit(uid, lambda p: p["evaluation"].__setitem__("hard_filters", []))
    assert "apply only when the job is W-2" in _render_with(uid, commission_only="w2_only")


def test_platform_terms_are_accepted_only_where_approved(home):
    uid = install_example("new-grad-marketing")
    assert "accept an arbitration agreement, or pay a fee" in _render_with(uid)
    options = {"approved_terms_platforms": ["ExampleHire"]}
    text = _render_with(uid, **options)
    assert "Approved platform terms: ExampleHire." in text and "still stops the form" in text
    assert "accept an arbitration agreement (one exception: approved platform terms, below), or pay a fee" in text
    assert "ExampleHire" not in _render_with(uid, dry_run=True, **options)
    _edit(uid, lambda p: p["permissions"].__setitem__("standing_approvals", ["linkedin_outreach"]))
    assert "ExampleHire" not in render("morning-routine", uid)


def _evaluate(prof, description="Entry level marketing.", **fields):
    return evaluate(jobs.normalize({"id": "x", "title": "Marketing Coordinator", "company": "Acme",
                                    "location": "Chicago, IL", "description": description, **fields}), prof)


@pytest.mark.parametrize("rule,description,excluded,unknown", [
    ("filters", "Straight commission, 1099.", False, False),
    ("never", "This is a commission-only role on a W-2.", True, False),
    ("never", "Base salary plus commission. Not commission-only.", False, False),
    ("never", "This isn't a commission-only role; base plus bonus.", False, False),
    ("never", "A salary rather than commission-only pay.", False, False),
    ("never", "No base, 100 percent commission.", True, False),
    ("never", "We do not offer commission-only pay.", False, False),
    ("never", "Not a\n100% commission role.", False, False),
    ("never", "No salary: 100% commission.", True, False),
    ("never", "Straight-commission pay.", True, False),
    ("never", "Commission-based only.", True, False),
    ("w2_only", "100% commission, W-2 employee, not a 1099.", False, False),
    ("w2_only", "Commission only, independent contractor.", True, False),
    ("w2_only", "Commission only, W2 or 1099.", False, True),
    ("w2_only", "Commission only.", False, True),
    ("w2_only", "Base salary, 1099 contract.", False, False),
])
def test_commission_only_postings(home, rule, description, excluded, unknown):
    prof = P.load(paths.profile_path(install_example("new-grad-marketing")))
    prof["evaluation"]["hard_filters"] = []
    prof["automation"]["morning_routine"] = {"commission_only": rule}
    result = _evaluate(prof, description)
    assert any("commission-only" in e for e in result["excluded_because"]) == excluded
    assert any("W-2 or 1099 not stated" in u for u in result["unknowns"]) == unknown


def test_job_fields_override_the_commission_wording(home):
    prof = P.load(paths.profile_path(install_example("new-grad-marketing")))
    prof["evaluation"]["hard_filters"] = []
    prof["automation"]["morning_routine"] = {"commission_only": "w2_only"}
    assert _evaluate(prof, commission_only=True, worker_type="1099")["excluded_because"]
    known = _evaluate(prof, "Commission only.", worker_type="w2")
    assert not known["excluded_because"] and not any("1099" in u for u in known["unknowns"])


def test_over_limits_lists_the_pay_floor_and_years_cap(home):
    prof = P.load(paths.profile_path(install_example("new-grad-marketing")))
    prof["evaluation"]["hard_filters"] = []
    prof["objectives"]["seniority"].update(max_years_required=2, stretch_years=1)
    prof["objectives"]["compensation"] = {"base_min": 40000, "period": "year"}
    assert _evaluate(prof)["over_limits"] == []  # nothing stated, nothing held against it
    assert _evaluate(prof, years_required=3, pay_max=40000, pay_period="year")["over_limits"] == []
    assert _evaluate(prof, "Entry level marketing, $2,000 per week.")["over_limits"] == []
    past = _evaluate(prof, years_required=4, pay_max=39000, pay_period="year")
    assert past["verdict"] != "excluded" and len(past["over_limits"]) == 2
