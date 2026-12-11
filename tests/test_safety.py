import datetime as dt
import json

import pytest

from conftest import install_example, run_cli
from jobsearch_agent import paths, profile as P, safety
from jobsearch_agent.schedule import render

ALL = json.loads((paths.SCHEMA_DIR / "user-profile.schema.json").read_text())[
    "properties"]["permissions"]["properties"]["standing_approvals"]["items"]["enum"]


def _approve_all(uid):
    path = paths.profile_path(uid)
    prof = P.load(path)
    prof["permissions"]["standing_approvals"] = ALL
    prof["automation"]["morning_routine"] = {"sender_email": "jordan@example.com", "emails_per_day": 20,
                                             "bounce_stop_percent": 10}
    P.save(prof, path)


def test_dry_run_acts_on_nothing_even_with_every_approval(home):
    uid = install_example("new-grad-marketing")
    _approve_all(uid)
    text = render("morning-routine", uid, dry_run=True)
    assert text.count("Not pre-approved") >= len(ALL)
    assert "click Submit, confirm" not in text and "Send each a connection request" not in text
    data = str(paths.user_dir(uid))
    assert "# DRY RUN" in text and f"{data}/dry-run/<YYYY-MM-DD>-morning.md" in text
    assert f'"{data}/dry-run/applications/<Company - Role>/"' in text and f"{data}/dry-run/jobs/" in text
    assert "runlog add <tracker id>" not in text and "mailbox record --sent" not in text
    real = render("morning-routine", uid)
    assert "Not pre-approved" not in real and "runlog add <tracker id>" in real and "DRY RUN" not in real
    assert f"{data}/reports/<YYYY-MM-DD>-morning.md" in real and "dry-run" not in real
    with pytest.raises(SystemExit):
        render("daily-search", uid, dry_run=True)


def test_routine_runs_the_safety_checks(home):
    uid = install_example("new-grad-marketing")
    _approve_all(uid)
    text = render("morning-routine", uid)
    data = str(paths.user_dir(uid))
    assert text.index("mailbox limit") < text.index("runlog unfinished")
    for needle in (f"{data}/PAUSED", "right before every Submit or Send", "--status needs-user", "runlog unfinished", "mailbox limit", "remaining_today", "formats get <domain>",
                   "mailbox record --sent", "never over today's", 'exempt\n  from "never prepare a role twice"'):
        assert needle in text
    assert text.index("RUN SAFETY") < text.index("STEPS")


def test_pause_and_resume_leave_the_profile_alone(home, capsys):
    uid = install_example("new-grad-marketing")
    before = paths.profile_path(uid).read_bytes()
    run_cli("--user", uid, "pause", "--reason", "on vacation")
    assert "on vacation" in safety.paused(paths.user_dir(uid))
    capsys.readouterr()
    run_cli("status")
    assert "on vacation" in json.loads(capsys.readouterr().out)["users"][0]["sending_paused"]
    run_cli("--user", uid, "resume")
    (paths.user_dir(uid) / "PAUSED").write_text("")
    assert safety.paused(paths.user_dir(uid)) == "Paused (no reason given)"
    run_cli("--user", uid, "resume")
    assert safety.paused(paths.user_dir(uid)) is None
    with pytest.raises(SystemExit, match="No profile"):
        run_cli("--user", "jordn", "pause")
    assert not paths.user_dir("jordn").exists()
    assert paths.profile_path(uid).read_bytes() == before
    assert P.load(paths.profile_path(uid))["profile_status"] == "approved"


def test_run_log_resumes_unfinished_and_never_repeats(tmp_path):
    safety.log_run(tmp_path, "role", "abc123", "started", step="fill form", new=True)
    safety.log_run(tmp_path, "role", "abc123", "filled")
    safety.log_run(tmp_path, "email", "Pat@Example.com", "started", new=True)
    safety.log_run(tmp_path, "email", "pat@example.com", "sent")
    safety.log_run(tmp_path, "role", "def456", "started", new=True)
    safety.log_run(tmp_path, "role", "def456", "needs-user", note="captcha")
    left = safety.unfinished(tmp_path)
    assert [(r["key"], r["status"], r["step"]) for r in left] == [("role:abc123", "filled", "fill form")]
    with pytest.raises(ValueError, match="already sent"):
        safety.log_run(tmp_path, "email", "pat@example.com", "started", new=True)
    safety.log_run(tmp_path, "role", "abc123", "submitted")
    with pytest.raises(ValueError, match="already submitted"):
        safety.log_run(tmp_path, "role", "abc123", "failed")
    with pytest.raises(ValueError, match="add it first"):
        safety.log_run(tmp_path, "role", "zzz", "filled")
    assert safety.unfinished(tmp_path) == []


def test_unfinished_reads_earlier_days(tmp_path):
    runs = tmp_path / "runs"
    runs.mkdir()
    old = {"time": "2026-01-02T08:00:00", "key": "role:r1", "kind": "role", "item": "r1", "status": "started",
           "step": "fill form", "note": ""}
    (runs / "2026-01-02.jsonl").write_text(json.dumps(old) + "\n" + '{"time": "2026-01-02T08:01')  # crash mid-line
    assert [r["item"] for r in safety.unfinished(tmp_path)] == ["r1"]
    today = runs / f"{dt.date.today().isoformat()}.jsonl"
    today.write_text('{"time": "cut')
    safety.log_run(tmp_path, "role", "r1", "submitted")  # must not be glued to the cut line and lost
    assert safety.unfinished(tmp_path) == []
    with pytest.raises(ValueError, match="already submitted"):
        safety.log_run(tmp_path, "role", "r1", "started", new=True)


def test_cli_runlog(home, capsys):
    uid = install_example("new-grad-marketing")
    run_cli("--user", uid, "runlog", "add", "abc123", "--kind", "role", "--step", "fill form")
    run_cli("--user", uid, "runlog", "update", "abc123", "--kind", "role", "--status", "submitted")
    with pytest.raises(SystemExit, match="already submitted"):
        run_cli("--user", uid, "runlog", "update", "abc123", "--kind", "role", "--status", "filled")
    capsys.readouterr()
    run_cli("--user", uid, "runlog", "unfinished")
    assert json.loads(capsys.readouterr().out) == []


TODAY = dt.date(2026, 3, 10)


def _rows(*days):
    return [{"date": (TODAY - dt.timedelta(days=ago)).isoformat(), "sent": s, "bounced": b} for ago, s, b in days]


@pytest.mark.parametrize("rows,limit", [
    ([], 20),
    (_rows((1, 20, 1)), 20),                   # 5% is not over half of 10
    (_rows((1, 20, 1), (0, 10, 1)), 10),       # 2 of 30 is 6.7%: halved
    (_rows((2, 10, 2)), 0),                    # 20%: none today
    (_rows((7, 10, 5), (1, 20, 0)), 20),       # 8 days ago is outside the window
    (_rows((0, 0, 0)), 20),                    # nothing sent is a 0% rate
    (_rows((1, 0, 1)), 0),                     # bounces with nothing sent in the window
])
def test_email_limit(rows, limit):
    out = safety.email_limit(rows, 20, 10, TODAY)
    assert out["limit"] == limit
    if limit == 0:
        assert "no email today" in out["reason"]


def test_cli_mailbox(home, capsys):
    uid = install_example("new-grad-marketing")
    _approve_all(uid)
    run_cli("--user", uid, "mailbox", "record", "--sent", "10", "--bounced", "0")
    run_cli("--user", uid, "mailbox", "record", "--sent", "10", "--bounced", "2")
    capsys.readouterr()
    run_cli("--user", uid, "mailbox", "limit")
    out = json.loads(capsys.readouterr().out)
    assert (out["sent_7d"], out["bounced_7d"], out["limit"]) == (20, 2, 10)  # 10% is over half of 10%, not over 10%
    with open(paths.user_dir(uid) / "mailbox.csv", "a") as f:
        f.write(f"{dt.date.today().isoformat()},5")  # a row cut short by a crash is skipped
    run_cli("--user", uid, "mailbox", "record", "--sent", "0", "--bounced", "1")
    capsys.readouterr()
    run_cli("--user", uid, "mailbox", "limit")
    assert json.loads(capsys.readouterr().out)["limit"] == 0


def test_remaining_counts_todays_sends():
    out = safety.email_limit(_rows((0, 12, 0), (0, 3, 0), (1, 30, 0)), 20, 10, TODAY)
    assert (out["limit"], out["sent_today"], out["remaining_today"]) == (20, 15, 5)
    assert safety.email_limit(_rows((0, 25, 0)), 20, 10, TODAY)["remaining_today"] == 0


def test_format_cache(tmp_path):
    assert safety.get_format(tmp_path, "acme.example")["usable"] is False
    row = safety.set_format(tmp_path, "WWW.Acme.Example", "First.Last", 1, "press page")
    assert (row["domain"], row["format"], row["evidence"], row["usable"]) == ("acme.example", "first.last", 2, True)
    assert safety.bounce_format(tmp_path, "pat@acme.example", "flast")["counted"] is False  # another format
    safety.bounce_format(tmp_path, "pat@acme.example", "first.last")
    assert safety.get_format(tmp_path, "acme.example")["usable"] is True
    safety.bounce_format(tmp_path, "acme.example", "FIRST.LAST")
    assert safety.get_format(tmp_path, "acme.example")["usable"] is False
    assert safety.set_format(tmp_path, "acme.example", "first.last", 3, "again")["usable"] is False
    assert safety.set_format(tmp_path, "acme.example", "flast", 1, "new evidence")["bounces"] == 0
    assert safety.bounce_format(tmp_path, "other.example", "first")["counted"] is False
