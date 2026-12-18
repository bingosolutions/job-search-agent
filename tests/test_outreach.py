import datetime as dt
import json

import pytest

from conftest import install_example, run_cli
from jobsearch_agent import outreach as O, paths, profile as P
from jobsearch_agent.schedule import render

TODAY = dt.date(2026, 3, 20)
PROF = {"application": {"followup": {"days_after_apply": 7, "max_followups": 2},
                        "current_employers": [{"name": "Day Job LLC", "mention": "never"}],
                        "people_to_avoid": ["Pat Doe"]}}


def _row(date, status, person="Riley Stone", company="Acme", channel="email", role="Analyst"):
    return {"date": date, "company": company, "role": role, "person": person, "title": "Recruiter",
            "channel": channel, "address or link": "riley@acme.example", "status": status, "notes": ""}


def _due(rows, tracker_rows=(), prof=PROF):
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
    [_row("2026-03-01", "sent", channel="linkedin")],  # nudges are email only
    [_row("2026-03-01", "sent", company="Day Job LLC")],
    [_row("2026-03-01", "sent", person="Pat Doe")],
])
def test_no_nudge(rows):
    assert _due(rows) == []


def test_no_nudge_once_the_tracker_moves_on_or_max_is_zero():
    rows = [_row("2026-03-01", "sent")]
    assert _due(rows, [{"company": "Acme Inc.", "role": "Analyst", "status": "interviewing"}]) == []
    assert len(_due(rows, [{"company": "Acme", "role": "Designer", "status": "closed"}])) == 1
    never = {"application": {"followup": {"days_after_apply": 7, "max_followups": 0}}}
    assert _due(rows, prof=never) == []


def test_no_nudge_when_cold_email_is_off():
    off = {**PROF, "automation": {"morning_routine": {"cold_email": False}}}
    assert _due([_row("2026-03-01", "sent")], prof=off) == []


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
    assert json.loads(capsys.readouterr().out)[0]["person"] == "Riley Stone"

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
    assert "draft each nudge" in text and "list each approved row to send" in text
    assert "Never run `thanks add` or `thanks approve`" in text

    path = paths.profile_path(uid)
    prof = P.load(path)
    prof["permissions"]["standing_approvals"] = ["follow_up_email", "referral_ask", "rejection_thank_you"]
    prof["automation"]["morning_routine"] = {"sender_email": "jordan@example.com"}
    P.save(prof, path)
    text = render("morning-routine", uid)
    assert "reply in that same thread" in text and "counts toward the day's email limit" in text
    assert "Send each referral ask as a LinkedIn message" in text
    assert "exactly as written" in text and "new email to the address from jordan@example.com" in text
    assert "at most 5 of the 10 profile visits" in " ".join(text.split())
    assert "Status holds only one of: sent, nudge, held, bounced, replied, no" in text
