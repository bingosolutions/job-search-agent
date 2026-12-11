import json

from conftest import install_example, run_cli
from jobsearch_agent import paths, profile as P


def _set_draft(uid):
    path = paths.profile_path(uid)
    prof = P.load(path)
    prof["profile_status"] = "draft"
    P.save(prof, path)


def test_users_lists_status_and_schedules(home, capsys):
    jordan = install_example("new-grad-marketing")
    dana = install_example("licensed-electrician")
    _set_draft(dana)
    run_cli("users", "--json")
    rows = {r["id"]: r for r in json.loads(capsys.readouterr().out)}
    assert rows[jordan]["profile_status"] == "approved"
    assert rows[jordan]["scheduled"] == ["daily-search (daily 7am)", "followup-check (daily 6pm)"]
    assert rows[dana] == {"id": dana, "name": rows[dana]["name"], "profile_status": "draft", "scheduled": []}
    run_cli("users")
    assert "nothing scheduled" in capsys.readouterr().out


def test_render_all_writes_one_file_per_approved_user(home, capsys, tmp_path):
    jordan = install_example("new-grad-marketing")
    sam = install_example("construction-pm")
    dana = install_example("licensed-electrician")
    _set_draft(dana)
    out = tmp_path / "routines"
    run_cli("schedule", "render", "morning-routine", "--all", "--out-dir", str(out))
    printed = capsys.readouterr().out
    assert sorted(p.name for p in out.iterdir()) == sorted([f"{jordan}-morning-routine.txt",
                                                            f"{sam}-morning-routine.txt"])
    assert f"Skipped {dana}" in printed
    assert f"user `{sam}`" in (out / f"{sam}-morning-routine.txt").read_text(encoding="utf-8")
