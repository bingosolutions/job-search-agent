import copy

import pytest

from conftest import EXAMPLES
from jobsearch_agent import profile as P

EXAMPLE_FILES = sorted(EXAMPLES.glob("*.yaml")) + [EXAMPLES.parents[1] / "configuration" / "example-profile.yaml"]


@pytest.mark.parametrize("path", EXAMPLE_FILES, ids=lambda p: p.stem)
def test_examples_are_valid(path):
    assert P.validate(P.load(path)) == []


def base():
    return P.load(EXAMPLES / "software-engineer-remote.yaml")


def test_locked_approvals_cannot_be_removed():
    prof = base()
    prof["permissions"]["require_approval"].remove("submit_application")
    assert any("require_approval" in e for e in P.validate(prof))


def test_duplicate_fact_ids_rejected():
    prof = base()
    prof["background"]["facts"].append(copy.deepcopy(prof["background"]["facts"][0]))
    assert any("duplicate ids" in e for e in P.validate(prof))


def test_position_must_reference_real_facts():
    prof = base()
    prof["background"]["positions"][0]["fact_ids"].append("nope")
    assert any("unknown fact" in e for e in P.validate(prof))


def test_custom_criterion_needs_signals():
    prof = base()
    prof["evaluation"]["criteria"].append({"id": "vibes", "weight": 1})
    assert any("vibes" in e for e in P.validate(prof))


def test_unknown_fields_rejected():
    prof = base()
    prof["objectives"]["favourite_color"] = "blue"
    assert P.validate(prof)


def _routine(**options):
    prof = base()
    prof.setdefault("automation", {})["morning_routine"] = options
    return prof


def test_morning_routine_options_are_checked():
    assert P.validate(_routine(applications_per_day=100, cold_email=False, unknown_product="omit",
                               outreach_contacts="recruiter_first", linkedin_invites_per_run=20,
                               skip_video_applications=True)) == []
    for bad in ({"applications_per_day": 101}, {"applications_per_day": 0}, {"cold_email": "no"}, {"unknown_product": "deny"},
                {"skip_video_applications": "yes"},
                {"outreach_contacts": "executives"}, {"linkedin_invites_per_run": 26}):
        assert P.validate(_routine(**bad)), bad


def test_target_and_fit_options_are_checked_and_summarized():
    prof = _routine(keep_going_until_target=True, commission_only="w2_only", approved_terms_platforms=["ExampleHire"])
    prof["evaluation"]["hard_filters"] = []
    assert P.validate(prof) == []
    text = P.summary_markdown(prof)
    assert "Keeps going, searching wider" in text and "Commission-only roles: only when the job is W-2" in text
    assert "when it submits on: ExampleHire" in text
    prof["evaluation"]["hard_filters"] = [
        {"field": "description", "op": "contains_any", "value": ["night shift", "commission only"]}]
    assert any("w2_only would do nothing" in e for e in P.validate(prof))
    plain = P.summary_markdown(_routine(sender_email="a@example.com"))
    assert "Keeps going" not in plain and "Commission-only" not in plain and "arbitration" not in plain
    for bad in ({"keep_going_until_target": "yes"}, {"commission_only": "1099"}, {"approved_terms_platforms": "ExampleHire"},
                {"approved_terms_platforms": ["all"]}, {"approved_terms_platforms": ["Any platform"]},
                {"approved_terms_platforms": [""]}):
        assert P.validate(_routine(**bad)), bad


def test_summary_shows_the_morning_routine_options():
    text = P.summary_markdown(_routine(sender_email="a@example.com"))
    assert "10 applications a day; 35 emails a day, stopping at 10% bounces; 10 LinkedIn profile visits and 20" in text
    assert "Morning routine outreach: the hiring manager and a recruiter for each role" in text
    text = P.summary_markdown(_routine(applications_per_day=100, cold_email=False, unknown_product="omit",
                                       outreach_contacts="recruiter_first"))
    assert "100 applications a day; no cold email (email_outreach is not used; follow_up_email only to verified" in text
    assert "needs a video" not in text
    assert "Morning routine outreach: one person per role, recruiter first" in text
    assert "10 LinkedIn profile visits and 20 connection requests a run" in text  # unchanged by the target
    assert "Outreach follow-ups: every 10 days with no reply, at most 1, LinkedIn first" in text  # base(): 10 and 1
    text = P.summary_markdown(_routine(skip_video_applications=True))
    assert "Skips any role whose application needs a video of you" in text


def test_nudge_interval_and_cap_are_checked():
    prof = base()
    prof["application"]["followup"] = {"nudge_interval_days": 12, "max_nudges": 3}
    assert P.validate(prof) == []
    assert "every 12 days with no reply, at most 3" in P.summary_markdown(prof)
    for bad in ({"nudge_interval_days": 0}, {"max_nudges": -1}):
        prof["application"]["followup"] = bad
        assert P.validate(prof), bad


def test_skeleton_is_valid_draft_but_cannot_be_approved(home):
    from jobsearch_agent import paths
    path = paths.profile_path("newbie")
    P.save(P.new_skeleton("newbie", "New Person"), path)
    assert P.validate(P.load(path)) == []
    with pytest.raises(ValueError, match="blocking gaps"):
        P.approve(path)


def test_approve_then_edit_drops_back_to_draft(home):
    from jobsearch_agent import paths
    prof = base()
    prof["profile_status"], prof["approved_at"] = "draft", None
    path = paths.profile_path(prof["user"]["id"])
    P.save(prof, path)
    approved = P.approve(path)
    assert approved["profile_status"] == "approved" and approved["approved_at"]
    edited = P.mark_changed(path, "added Denver")
    assert edited["profile_status"] == "draft"
    assert edited["changelog"][-1]["change"] == "added Denver"


@pytest.mark.parametrize("path", EXAMPLE_FILES, ids=lambda p: p.stem)
def test_summary_has_all_required_sections(path):
    md = P.summary_markdown(P.load(path))
    for heading in ["Professional background", "Career objective", "Qualification framework", "Search strategy",
                    "Search sources", "Application preferences", "Automation and permissions", "Open gaps"]:
        assert heading in md
