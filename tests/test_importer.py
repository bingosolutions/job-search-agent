import csv
import hashlib

import pytest
import yaml

from conftest import FIXTURES, install_example, run_cli
from jobsearch_agent import importer, paths, profile as P

OLD = FIXTURES / "old-setup"


def _snapshot(folder):
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file()}


def _rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


@pytest.fixture
def preview(home, tmp_path):
    before = _snapshot(OLD)
    out = tmp_path / "preview"
    counts = importer.run(OLD, out)
    assert _snapshot(OLD) == before
    assert not home.exists()
    return out, counts


def test_profile_additions(preview):
    out, counts = preview
    add = yaml.safe_load((out / "profile-additions.yaml").read_text(encoding="utf-8"))
    ap = add["application"]
    answers = {a["question"]: a["answer"] for a in ap["standard_answers"]}
    assert answers["Start date"] == "Three weeks after an offer"  # the later section wins
    assert answers["Need visa sponsorship?"] == "No"
    assert answers["Years of CRM experience"] == "4"
    assert answers["Why do you want to work here?"] == "I like building tools people use every day."
    assert answers["What is your favorite product?"] == "The one the customer keeps using."
    assert all(a["approved"] is False for a in ap["standard_answers"])
    assert not any("Keep every letter" in q for q in answers)
    assert "Date of birth" not in answers
    assert ap["current_employers"] == [{"name": "Maple Widget Co", "mention": "never"},
                                       {"name": "Black and Tan Bakery", "mention": "never"}]
    assert ap["form_answers"]["employer_addresses"][1] == {"employer": "Old Gadget LLC",
                                                          "street": "22 Fake Street, Shelbyville"}
    assert add["background"]["products_used"] == {"used": ["Salesforce"], "not_used": ["Procore"]}
    assert add["objectives"]["company_groups"] == [
        {"name": "Widgets", "companies": ["Acme Widgets", "Globex Widgets", "Initech"]}]
    assert add["user"]["contact"] == {"email": "robin.sample@example.com", "phone": "(555) 010-0199"}
    assert counts["profile_fields"]["standard_answers"] == 8  # incl. the emergency contact's email


def test_additions_validate_in_a_profile(preview, home):
    out, _ = preview
    add = yaml.safe_load((out / "profile-additions.yaml").read_text(encoding="utf-8"))
    uid = install_example("new-grad-marketing")
    prof = P.load(paths.profile_path(uid))
    for key in ("standard_answers", "current_employers", "form_answers"):
        prof["application"][key] = add["application"][key]
    prof["background"]["products_used"] = add["background"]["products_used"]
    prof["objectives"]["company_groups"] = add["objectives"]["company_groups"]
    prof["user"].setdefault("contact", {}).update(add["user"]["contact"])
    assert P.validate(prof) == []


def test_csvs_use_the_new_columns(preview):
    out, counts = preview
    outreach = _rows(out / "outreach.csv")
    assert list(outreach[0]) == importer.OUTREACH_COLUMNS
    assert [r["company"] for r in outreach] == ["Globex Widgets", "Initech"]
    assert outreach[1]["person"] == "Sam Testperson"
    assert outreach[1]["address or link"] == "sam@initech.example"
    assert outreach[1]["status"] == "bounced"
    assert outreach[1]["notes"] == "id: t-02b; reply: no"  # a tracker id is kept, not dropped as a row number
    assert outreach[0]["status"] == "sent"  # blank, with a contact date
    assert outreach[0]["channel"] == "linkedin" and outreach[1]["channel"] == "email"
    queue = _rows(out / "email-queue.csv")
    assert list(queue[0]) == importer.QUEUE_COLUMNS
    assert queue[0]["added"] == "2026-01-07" and queue[0]["person"] == "Lee Example"
    assert "email: lee@acme.example" in queue[0]["notes"]
    assert counts["outreach"] == 2 and counts["email-queue"] == 1


def test_report_lists_what_did_not_map(preview):
    out, _ = preview
    report = (out / "import-report.md").read_text(encoding="utf-8")
    for expected in ("Notion: daily for notes", "A loose line without a label", 'Section "Writing rules"',
                     "question without an answer: A question nobody answered", "Free text with no label at all",
                     "Older answer replaced by a later one: Start date", "1 rows skipped: no company",
                     "Row numbers dropped: n, id", "Missing resume.md or cover-letter.md: Initech - Account Executive",
                     "Daily/Daily - 2026-01-07.md", "ai_roles.csv",
                     "Date of birth (left out: the agent never enters this)"):
        assert expected in report
    assert "Email queue.csv" not in report.split("## Other files")[1]
    assert "1990" not in report


def test_refuses_unsafe_preview_folders(home, tmp_path):
    with pytest.raises(SystemExit):
        importer.run(OLD, OLD / "preview")
    with pytest.raises(SystemExit):
        importer.run(OLD, home / "preview")
    assert not (OLD / "preview").exists()


def test_missing_files_are_reported(home, tmp_path):
    old = tmp_path / "empty-setup"
    old.mkdir()
    importer.run(OLD, tmp_path / "out")
    importer.run(old, tmp_path / "out")  # a rerun must not leave the first run's files behind
    report = (tmp_path / "out" / "import-report.md").read_text(encoding="utf-8")
    assert report.count("- Not found.") == 4
    assert not (tmp_path / "out" / "outreach.csv").exists()


def test_cli_import(home, tmp_path, capsys):
    run_cli("import", "--from-dir", str(OLD), "--out", str(tmp_path / "p"))
    assert '"outreach": 2' in capsys.readouterr().out


def test_address_is_split_into_profile_fields():
    assert importer._address("Acme", "1 Main St, Springfield, IL 62701") == {
        "employer": "Acme", "street": "1 Main St", "city": "Springfield", "region": "IL", "postal_code": "62701"}
    assert importer._address("Acme", "1 Main St, Suite 200, Springfield, IL 62701")["street"] == "1 Main St, Suite 200"
    assert importer._address("Acme", "Building 4, North campus") == {"employer": "Acme", "street": "Building 4, North campus"}


def _old_row(**kw):
    base = {"company": "Acme", "date": "2026-01-05", "role": "AE", "person": "Pat", "title": "", "channel": "",
            "address or link": "", "status": "", "notes": ""}
    return {**base, **kw}


@pytest.mark.parametrize("old,new", [("waiting", "sent"), ("yes", "replied"), ("No", "no"), ("bounced", "bounced")])
def test_old_statuses_translate(old, new):
    rows, unknown = importer.outreach_rows(_old_row(status=old), {})
    assert rows[0]["status"] == new and unknown is None


def test_unknown_status_is_kept_and_reported():
    rows, unknown = importer.outreach_rows(_old_row(status="ghosted"), {})
    assert rows[0]["status"] == "ghosted" and unknown == "ghosted"


def test_email_channel_only_with_an_email_address():
    rows, _ = importer.outreach_rows(_old_row(channel="LinkedIn connection note + email",
                                              **{"address or link": "https://www.linkedin.com/in/pat"}), {})
    assert rows[0]["channel"] == "linkedin" and "channel was: LinkedIn connection note + email" in rows[0]["notes"]
    rows, _ = importer.outreach_rows(_old_row(channel="email: manager", **{"address or link": "pat@acme.example"}), {})
    assert rows[0]["channel"] == "email"


def test_followups_already_sent_become_nudges():
    rows, _ = importer.outreach_rows(_old_row(status="waiting", channel="email", **{"address or link": "pat@acme.example"}),
                                     {"followups_sent": "2", "last_followup_date": "2026-01-20"})
    assert [r["status"] for r in rows] == ["sent", "nudge", "nudge"]
    assert rows[1]["date"] == "2026-01-20"
