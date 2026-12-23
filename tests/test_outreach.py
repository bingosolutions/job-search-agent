import datetime as dt
import json

import pytest

from conftest import install_example, run_cli, track_applied
from jobsearch_agent import outreach as O, paths, profile as P
from jobsearch_agent.schedule import render

TODAY = dt.date(2026, 3, 20)
PROF = {"application": {"followup": {"days_after_apply": 7, "max_followups": 2},
                        "current_employers": [{"name": "Day Job LLC", "mention": "never"}],
                        "people_to_avoid": ["Pat Doe"]}}


APPLIED = [{"company": "Acme", "role": "Analyst", "status": "applied"}]


def _row(date, status, person="Riley Stone", company="Acme", channel="email", role="Analyst", verified="published"):
    link = "https://www.linkedin.com/in/riley" if channel == "linkedin" else "riley@acme.example"
    return {"date": date, "company": company, "role": role, "person": person, "title": "Recruiter",
            "channel": channel, "address or link": link, "status": status, "notes": "", "verified": verified}


def _due(rows, tracker_rows=tuple(APPLIED), prof=PROF):
    return O.nudges_due(rows, list(tracker_rows), prof, TODAY)


def test_nudge_due_after_n_days_counts_from_the_last_send():
    assert _due([_row("2026-03-14", "sent")]) == []
    [d] = _due([_row("2026-03-13", "sent")])
    assert d["nudge"] == "1 of 2" and d["first_sent"] == "2026-03-13"
    assert _due([_row("2026-03-01", "sent"), _row("2026-03-15", "nudge")]) == []
    [d] = _due([_row("2026-03-01", "sent"), _row("2026-03-13", "nudge")])
    assert d["nudge"] == "2 of 2"


@pytest.mark.parametrize("rows", [
    [_row("2026-03-01", "sent"), _row("2026-03-02", "nudge"), _row("2026-03-03", "nudge")],  # at max_followups
    [_row("2026-03-01", "sent"), _row("2026-03-05", "replied", channel="linkedin")],  # any reply, any channel
    [_row("2026-03-01", "sent"), _row("2026-03-05", "no")],
    [_row("2026-03-01", "sent"), _row("2026-03-01", "bounced")],
    [_row("2026-03-01", "sent"), _row("2026-03-05", "no", person="")],  # the company said no
    [_row("2026-03-01", "sent"), _row("2026-03-05", "replied", person="Sam Lee")],  # someone else there answered
    [_row("2026-03-01", "sent"), _row("2026-03-05", "Replied?")],  # unknown status: fail closed
    [_row("03/01/2026", "sent")],  # unreadable date: fail closed
    [_row("2026-03-01", "held")],  # never went out
    [_row("2026-03-01", "sent", verified="")],  # a guessed address: never an email nudge
    [_row("2026-03-01", "sent", verified="guessed")],
    [_row("2026-03-01", "held", channel="linkedin")],  # the invite never went out
    [_row("2026-03-01", "sent", channel="linkedin"), _row("2026-03-08", "nudge", channel="linkedin"),
     _row("2026-03-12", "nudge", channel="email")],  # the cap counts nudges on every channel
    [_row("2026-03-01", "sent", company="Day Job LLC")],
    [_row("2026-03-01", "sent", person="Pat Doe")],
])
def test_no_nudge(rows):
    assert _due(rows) == []


@pytest.mark.parametrize("channel", ["email", "linkedin"])
def test_no_nudge_unless_the_role_is_still_applied_or_once_max_is_zero(channel):
    rows = [_row("2026-03-01", "sent", channel=channel)]
    for status in ("interviewing", "closed", "skipped", "new", "needs-user"):
        assert _due(rows, [{"company": "Acme Inc.", "role": "Analyst", "status": status}]) == [], status
    assert _due(rows, []) == []  # no tracker row: fail closed
    assert _due(rows, APPLIED + [{"company": "Acme", "role": "Analyst", "status": "closed"}]) == []
    assert _due(rows, APPLIED)[0]["matched"] == "role"
    # The role spelled differently: the applied row at the company counts, unless a role there has stopped.
    [d] = _due(rows, [{"company": "Acme", "role": "Senior Analyst (Remote)", "status": "applied"}])
    assert d["matched"] == "company"
    assert _due(rows, [{"company": "Acme", "role": "Senior Analyst", "status": "applied"},
                       {"company": "Acme", "role": "Designer", "status": "closed"}]) == []
    assert len(_due(rows, APPLIED + [{"company": "Acme", "role": "Designer", "status": "closed"}])) == 1
    never = {"application": {"followup": {"days_after_apply": 7, "max_followups": 0}}}
    assert _due(rows, prof=never) == []


def test_linkedin_contacts_get_two_nudges_seven_days_apart():
    li = lambda date, status: _row(date, status, channel="linkedin")
    assert _due([li("2026-03-14", "sent")]) == []
    [d] = _due([li("2026-03-13", "sent")])
    assert (d["channel"], d["address"], d["nudge"], d["verified"]) == ("linkedin", "https://www.linkedin.com/in/riley",
                                                                       "1 of 2", "")
    assert _due([li("2026-03-01", "sent"), li("2026-03-14", "nudge")]) == []
    [d] = _due([li("2026-03-01", "sent"), li("2026-03-13", "nudge")])
    assert d["nudge"] == "2 of 2"
    assert _due([li("2026-03-01", "sent"), li("2026-03-06", "nudge"), li("2026-03-12", "nudge")]) == []


def test_a_linkedin_follow_up_long_overdue_is_dropped():
    li = lambda date: _row(date, "sent", channel="linkedin")
    last = TODAY - dt.timedelta(days=7 + O.NUDGE_LATE_DAYS)
    assert len(_due([li(last.isoformat())])) == 1
    assert _due([li((last - dt.timedelta(days=1)).isoformat())]) == []


@pytest.mark.parametrize("channel", ["message", "InMail", "", "Email (Gmail)"])
def test_a_nudge_on_an_unknown_channel_still_counts(channel):
    first = _row("2026-03-01", "sent", channel="linkedin")
    assert _due([first, _row("2026-03-19", "nudge", channel=channel)]) == []  # too soon
    [d] = _due([first, _row("2026-03-08", "nudge", channel=channel)])
    assert (d["channel"], d["nudge"]) == ("linkedin", "2 of 2")
    assert _due([first, _row("2026-03-06", "nudge", channel=channel), _row("2026-03-10", "nudge", channel=channel)]) == []
    assert _due([_row("2026-03-01", "sent", channel=channel)]) == []  # no known way to reach them


def test_one_entry_per_person_and_linkedin_comes_first():
    [d] = _due([_row("2026-03-01", "sent"), _row("2026-03-02", "sent", channel="linkedin")])
    assert d["channel"] == "linkedin" and d["first_sent"] == "2026-03-01" and d["last_sent"] == "2026-03-02"
    # A bounced email still leaves the LinkedIn thread open.
    [d] = _due([_row("2026-03-01", "sent"), _row("2026-03-01", "bounced"), _row("2026-03-02", "sent", channel="linkedin")])
    assert d["channel"] == "linkedin"


def test_email_nudges_go_only_to_verified_addresses():
    [d] = _due([_row("2026-03-01", "sent", verified="wrote first")])
    assert (d["channel"], d["address"], d["verified"]) == ("email", "riley@acme.example", "wrote first")
    # The flag may sit on a later row for the same address, such as the person's own email.
    [d] = _due([_row("2026-03-01", "sent", verified=""), _row("2026-03-02", "nudge", verified="Published")])
    assert d["verified"] == "published" and d["nudge"] == "2 of 2"
    other = {**_row("2026-03-02", "nudge"), "address or link": "other@acme.example"}
    assert _due([_row("2026-03-01", "sent", verified=""), other])[0]["address"] == "other@acme.example"
    assert _due([_row("2026-03-01", "sent", verified="")]) == []
    old = _row("2026-03-01", "sent")
    del old["verified"]  # an outreach.csv from before the column: fail closed
    assert _due([old]) == []


def test_an_old_header_lists_no_email_nudge(home, capsys):
    uid = install_example("new-grad-marketing")
    track_applied(uid)
    # A row with the new tenth field appended under the old nine-column header: the flag can't be read.
    (paths.user_dir(uid) / "outreach.csv").write_text(
        "date,company,role,person,title,channel,address or link,status,notes\n"
        "2026-01-02,Acme,Analyst,Riley Stone,Recruiter,email,riley@acme.example,sent,,published\n", encoding="utf-8")
    capsys.readouterr()
    run_cli("--user", uid, "nudges")
    assert json.loads(capsys.readouterr().out) == []


def test_interval_and_cap_have_their_own_keys():
    prof = {**PROF, "application": {**PROF["application"],
                                    "followup": {"days_after_apply": 3, "nudge_interval_days": 10, "max_nudges": 1}}}
    assert _due([_row("2026-03-11", "sent")], prof=prof) == []
    [d] = _due([_row("2026-03-10", "sent")], prof=prof)
    assert d["nudge"] == "1 of 1"
    assert _due([_row("2026-03-01", "sent"), _row("2026-03-02", "nudge")], prof=prof) == []
    assert _due([_row("2026-03-01", "sent")], prof={**PROF, "application": {"followup": {"max_nudges": 0}}}) == []


def test_cold_email_off_still_lists_linkedin_and_verified_email():
    off = {**PROF, "automation": {"morning_routine": {"cold_email": False}}}
    assert [d["channel"] for d in _due([_row("2026-03-01", "sent")], prof=off)] == ["email"]
    assert [d["channel"] for d in _due([_row("2026-03-01", "sent", channel="linkedin")], prof=off)] == ["linkedin"]
    assert _due([_row("2026-03-01", "sent", verified="")], prof=off) == []


def _held(date, status="held", **kw):
    return {**_row(date, status, channel="linkedin", **kw), "address or link": "https://www.linkedin.com/in/riley",
            "notes": "Hi Riley, I applied for the Analyst role."}


def _to_send(rows, tracker_rows=()):
    return O.to_send(rows, list(tracker_rows), PROF, TODAY)


def test_held_linkedin_notes_wait_oldest_first():
    rows = [_held("2026-03-18", person="Sam Lee", company="Globex"), _held("2026-03-10")]
    first, second = _to_send(rows)
    assert (first["person"], first["held"], first["note"]) == ("Riley Stone", "2026-03-10", rows[1]["notes"])
    assert second["company"] == "Globex" and second["link"].endswith("/in/riley")


@pytest.mark.parametrize("rows", [
    [_held("2026-03-05")],  # older than 14 days
    [_held("2026-03-10"), _held("2026-03-12", "sent")],  # the note went out
    [_held("2026-03-10"), _row("2026-03-12", "no", person="")],  # the company said no
    [_held("2026-03-10"), _row("2026-03-12", "replied", person="Sam Lee")],  # someone there answered
    [_held("03/10/2026")],  # unreadable date: fail closed
    [_held("2026-03-10", "on hold")],  # unknown status: fail closed
    [_row("2026-03-10", "held")],  # a held email is not a LinkedIn note
    [_held("2026-03-10", company="Day Job LLC")],
    [_held("2026-03-10", person="Pat Doe")],
])
def test_held_note_is_dropped(rows):
    assert _to_send(rows) == []


def test_held_note_is_dropped_once_the_role_is_over():
    rows = [_held("2026-03-10")]
    assert _to_send(rows, [{"company": "Acme Inc.", "role": "Analyst", "status": "closed"}]) == []
    assert len(_to_send(rows, [{"company": "Acme", "role": "Designer", "status": "closed"}])) == 1


def test_to_send_cli_lists_held_notes(home, capsys):
    uid = install_example("new-grad-marketing")
    row = _held(dt.date.today().isoformat())
    O.write_rows(paths.user_dir(uid) / "outreach.csv", O.OUTREACH_COLUMNS, [row])
    capsys.readouterr()
    run_cli("--user", uid, "to-send")
    assert json.loads(capsys.readouterr().out)[0]["person"] == "Riley Stone"


def test_thank_you_queue_sends_only_approved_unchanged_text_once():
    rows = []
    r = O.thanks_add(rows, PROF, "Riley Stone", "Acme", "email", "riley@acme.example", "Thank you, Riley.")
    assert r["id"] == "t1" and not O.thanks_ready(r)
    with pytest.raises(ValueError, match="not approved"):
        O.thanks_mark_sent(rows, "t1")
    O.thanks_approve(rows, "t1")
    r["text"] = "Thank you, Riley!"
    assert not O.thanks_ready(r)
    r["text"] = "Thank you, Riley."
    r["address or link"] = "other@acme.example"
    assert not O.thanks_ready(r)
    r["address or link"] = "riley@acme.example"
    O.thanks_mark_sent(rows, "t1", TODAY)
    assert r["status"] == "sent" and "sent 2026-03-20" in r["notes"] and not O.thanks_ready(r)
    with pytest.raises(ValueError, match="already sent"):
        O.thanks_mark_sent(rows, "t1")
    assert O.thanks_add(rows, PROF, "Sam Lee", "Acme", "linkedin", "https://x.example", "Thanks.")["id"] == "t2"


@pytest.mark.parametrize("person,company", [("Pat Doe", "Acme"), ("Sam Lee", "Day Job")])
def test_queue_and_referrals_refuse_people_off_limits(person, company):
    with pytest.raises(ValueError):
        O.thanks_add([], PROF, person, company, "email", "a@b.example", "Thanks.")
    with pytest.raises(ValueError):
        O.referral_add([], PROF, company, person)


def test_referral_is_never_asked_twice():
    rows = []
    O.referral_add(rows, PROF, "Acme", "Riley Stone", role="Analyst", link="https://x.example")
    O.referral_add(rows, PROF, "Acme Inc", "riley stone", status="sent")
    assert len(rows) == 1 and rows[0]["status"] == "sent" and rows[0]["link"] == "https://x.example"
    O.referral_add(rows, PROF, "Acme", "Riley Stone")
    assert rows[0]["status"] == "sent"
    with pytest.raises(ValueError, match="already asked"):
        O.referral_add(rows, PROF, "Acme", "Riley Stone", status="sent")


def test_cli_round_trip(home, tmp_path, capsys):
    uid = install_example("new-grad-marketing")
    data = paths.user_dir(uid)
    O.write_rows(data / "outreach.csv", O.OUTREACH_COLUMNS, [_row("2020-01-01", "sent")])
    run_cli("--user", uid, "nudges")
    assert json.loads(capsys.readouterr().out) == []  # no applied tracker row yet
    track_applied(uid)
    capsys.readouterr()
    run_cli("--user", uid, "nudges")
    [d] = json.loads(capsys.readouterr().out)
    assert (d["person"], d["channel"]) == ("Riley Stone", "email")

    note = tmp_path / "note.txt"
    note.write_text("Hi Riley,\n\nThank you for letting me know.\n", encoding="utf-8")
    run_cli("--user", uid, "thanks", "add", "--person", "Riley Stone", "--company", "Acme", "--channel", "email",
            "--to", "riley@acme.example", "--text-file", str(note))
    run_cli("--user", uid, "thanks", "approve", "t1")
    capsys.readouterr()
    run_cli("--user", uid, "thanks", "list", "--ready", "--json")
    [r] = json.loads(capsys.readouterr().out)
    assert r["text"] == "Hi Riley,\n\nThank you for letting me know."
    run_cli("--user", uid, "thanks", "mark-sent", "t1")
    with pytest.raises(SystemExit, match="already sent"):
        run_cli("--user", uid, "thanks", "mark-sent", "t1")

    run_cli("--user", uid, "referrals", "add", "--company", "Acme", "--person", "Sam Lee", "--status", "drafted")
    capsys.readouterr()
    run_cli("--user", uid, "referrals", "list", "--company", "acme inc")
    assert json.loads(capsys.readouterr().out)[0]["status"] == "drafted"


def test_morning_routine_outreach_steps(home):
    uid = install_example("new-grad-marketing")
    text = render("morning-routine", uid)
    assert "5b. Referrals, before applying" in text and "Draft each referral ask" in text
    assert "Draft each LinkedIn follow-up message" in text and "Draft each email follow-up" in text
    assert "log it as replied" not in text  # only approved sends write to outreach.csv
    assert "list each approved row to send" in text
    assert "Never run `thanks add` or `thanks approve`" in text

    path = paths.profile_path(uid)
    prof = P.load(path)
    prof["permissions"]["standing_approvals"] = ["follow_up_email", "referral_ask", "rejection_thank_you",
                                                 "linkedin_outreach"]
    prof["automation"]["morning_routine"] = {"sender_email": "jordan@example.com"}
    P.save(prof, path)
    text = render("morning-routine", uid)
    flat = " ".join(text.split())
    assert "10b. Follow-ups, every run, LinkedIn first, email within what is left of the day's email limit" in flat
    assert "Reply in the existing thread in Gmail (signed in as jordan@example.com)" in flat
    assert "counts toward the day's email limit" in flat and "never email a guessed or pattern-built address" in flat
    assert "If the invite is still pending, send nothing, never InMail" in flat
    assert f"send at most {O.LINKEDIN_NUDGES_PER_RUN} of these follow-ups a run" in flat
    assert "older than 21 days once" in flat and 'status nudge and "follow-up <n> of <max>"' in flat
    assert "Draft each LinkedIn follow-up" not in flat and 'matched "company" means' in flat and "Draft each email follow-up" not in flat
    assert '"Follow-ups" (who got one, by which channel' in flat
    assert "Send each referral ask as a LinkedIn message" in text
    assert "exactly as written" in text and "new email to the address from jordan@example.com" in text
    assert "at most 5 of the 10 profile visits" in " ".join(text.split())
    assert "Status holds only one of: sent, nudge, held, bounced, replied, no" in text
    assert 'verified is "published" when it was found published online' in flat
    assert "If the file's header has no verified column yet, add it at the end of the header first" in flat
