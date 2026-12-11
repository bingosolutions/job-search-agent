import datetime as dt
import json
import re
from pathlib import Path

from conftest import ROOT, run_cli
from jobsearch_agent import livechecks

SAMPLE = """# Live checks

Intro text.
- a bullet before any section is not a check

## Morning routine
- Forms behave as described.
- Gmail compose reads back
  with JavaScript.

## Tools
- dig returns MX records.
"""


def test_parse_groups_bullets_by_heading():
    items = livechecks.parse(SAMPLE)
    assert [i["id"] for i in items] == ["morning-routine-1", "morning-routine-2", "tools-1"]
    assert items[1]["text"] == "Gmail compose reads back with JavaScript."
    assert items[2]["section"] == "Tools"


def test_live_checks_doc_stays_headings_and_bullets():
    lines = (ROOT / "docs" / "live-checks.md").read_text(encoding="utf-8").splitlines()
    first = next(n for n, line in enumerate(lines) if line.startswith("## "))
    odd = [line for line in lines[first:] if line.strip() and not re.match(r"(## |- |\s+\S)", line)]
    assert not odd, f"docs/live-checks.md must be ## headings and - bullets only: {odd}"
    assert livechecks.load()


def test_render_is_read_only_and_lists_every_item(tmp_path):
    items = livechecks.parse(SAMPLE)
    text = livechecks.render(items, dt.date(2026, 3, 4), tmp_path)
    assert "Fill in nothing you would submit, send nothing" in text
    assert f"{tmp_path.as_posix()}/live-checks-2026-03-04.md" in text
    for i in items:
        assert f"[{i['id']}]" in text


def test_cli_list_and_render(home, capsys, tmp_path):
    run_cli("live-checks", "list")
    items = json.loads(capsys.readouterr().out)
    assert items and {"id", "section", "text"} <= set(items[0])
    out = tmp_path / "prompt.txt"
    run_cli("live-checks", "render", "--out", str(out))
    assert f"live-checks-{dt.date.today().isoformat()}.md" in out.read_text(encoding="utf-8")
    assert not Path(home).exists()
