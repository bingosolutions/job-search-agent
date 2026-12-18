import importlib.util
import json
import sys
import types

import pytest

from conftest import ROOT, install_example, run_cli
from jobsearch_agent import jobs, paths, profile as P, quality as Q
from jobsearch_agent.schedule import render


def _edit(uid, change):
    path = paths.profile_path(uid)
    prof = P.load(path)
    change(prof)
    P.save(prof, path)
    return prof


def _approve(prof):
    prof["profile_status"] = "approved"
    prof["approved_at"] = "2026-01-01T00:00:00"


def _prof(**background):
    prof = P.new_skeleton("sam", "Sam Example")
    prof["background"].update(background)
    return prof


FACTS = [
    {"id": "f1", "text": "Cut invoice errors by 38% across 1,200 monthly invoices", "source": "user", "verified": True,
     "headline": True},
    {"id": "f2", "text": "Grew revenue 250%", "source": "inferred", "verified": False, "headline": True},
    {"id": "f3", "text": "Trained 4 new hires on Procore scheduling", "source": "resume", "verified": True},
    {"id": "f4", "text": "Built dashboards in Tableau", "source": "inferred", "verified": False},
]


# ---- headline facts ----

def test_only_verified_headline_facts_lead():
    assert [f["id"] for f in Q.headline_facts(_prof(facts=FACTS))] == ["f1"]


def test_headline_warning_only_for_letters_and_outreach_that_use_none():
    prof = _prof(facts=FACTS)
    assert Q.headline_warnings("I cut invoice errors by 38%.", prof, "other") == []
    assert Q.headline_warnings("I handled 1,200 invoices a month.", prof, "other") == []
    warn = Q.headline_warnings("I trained 4 new hires.", prof, "other")
    assert warn and "38%" in warn[0]["problem"] and "250%" not in warn[0]["problem"]
    assert Q.headline_warnings("No numbers here.", prof, "resume") == []
    assert Q.headline_warnings("Yes, I am authorized to work in the US.", prof, "answer") == []
    assert Q.headline_warnings("No numbers here.", _prof(facts=FACTS[2:]), "other") == []


def test_draft_check_warns_without_failing(home, tmp_path, capsys):
    uid = install_example("new-grad-marketing")
    _edit(uid, lambda p: p["background"]["facts"][0].update(headline=True, verified=True))
    draft = tmp_path / "letter.md"
    draft.write_text("Dear team, I would love to join.")
    run_cli("--user", uid, "draft-check", str(draft))
    res = json.loads(capsys.readouterr().out)
    assert res["ok"] is True and res["warnings"][0]["type"] == "headline"


# ---- products used ----

PRODUCTS = {"used": ["Salesforce", {"name": "Gainsight", "where": "Cloudly", "how_much": "3 years"}],
            "not_used": ["HubSpot", "Gain sight"]}


def test_product_status_yes_no_ask():
    prof = _prof(products_used=PRODUCTS)
    assert Q.product_status(prof, "salesforce")["status"] == "yes"
    assert Q.product_status(prof, "Hub-Spot")["status"] == "no"
    assert Q.product_status(prof, "Gainsight")["status"] == "ask"  # on both lists
    assert Q.product_status(prof, "Zendesk")["status"] == "ask"
    assert Q.product_status(_prof(), "Zendesk")["status"] == "ask"
    assert Q.product_status(_prof(), "Zendesk")["note"].endswith("ask the user")
    omit = _prof()
    omit["automation"]["morning_routine"]["unknown_product"] = "omit"
    res = Q.product_status(omit, "Zendesk")
    assert res["status"] == "ask" and "leave it out" in res["note"]


def test_product_answers_file_counts_after_the_profile():
    prof = _prof(products_used=PRODUCTS)
    answers = "- Product Zendesk: yes (2 years)\n- Product Salesforce: no\n"
    assert Q.product_status(prof, "zendesk", answers)["status"] == "yes"
    assert Q.product_status(prof, "Salesforce", answers)["status"] == "yes"
    assert Q.product_status(prof, "Jira", answers + "Product Jira: yes\nProduct Jira: no\n")["status"] == "ask"


def test_products_cli(home, capsys):
    uid = install_example("new-grad-marketing")
    _edit(uid, lambda p: p["background"].update(products_used=PRODUCTS))
    paths.user_dir(uid).joinpath("answers.md").write_text("Product Asana: no\n")
    for name, want in (("Salesforce", "yes"), ("Asana", "no"), ("Notion", "ask")):
        run_cli("--user", uid, "products", "check", name)
        assert capsys.readouterr().out.startswith(want)
    run_cli("--user", uid, "products", "check", "Gainsight")
    assert capsys.readouterr().out.startswith("ask")


# ---- saved form answers ----

def test_start_date_rule():
    prof = _prof()
    assert Q.start_date_rule(prof) == "Start date: the earliest option."
    prof["application"]["form_answers"] = {"start_date": {"policy": "specific_date", "date": "2027-03-01",
                                                          "letter_phrasing": "I can start in March."}}
    rule = Q.start_date_rule(prof)
    assert "2027-03-01" in rule and '"I can start in March."' in rule
    prof["application"]["form_answers"]["start_date"]["policy"] = "ask"
    assert "Questions for you" in Q.start_date_rule(prof)


def test_form_answers_in_summary(home):
    uid = install_example("new-grad-marketing")

    def add(p):
        p["application"]["form_answers"] = {
            "employer_addresses": [{"employer": "Old Co", "street": "1 Main St", "city": "Springfield",
                                    "region": "IL", "postal_code": "62701"}],
            "name_pronunciation": "JOR-dun",
            "start_date": {"policy": "earliest_option"}}
        p["background"]["products_used"] = PRODUCTS
    prof = _edit(uid, add)
    assert P.validate(prof) == []
    text = P.summary_markdown(prof)
    assert "Address of Old Co: 1 Main St, Springfield, IL 62701" in text
    assert 'Name pronunciation: "JOR-dun"' in text and "Start date: the earliest option." in text
    assert "Gainsight (Cloudly, 3 years)" in text and "Products not used: HubSpot" in text


# ---- morning routine ----

def test_routine_without_new_fields_keeps_old_behaviour(home):
    uid = install_example("new-grad-marketing")
    _edit(uid, _approve)
    text = render("morning-routine", uid)
    assert "Start date: the earliest option." in text and "Saved form answers" not in text
    assert "Headline facts" not in text
    assert "--template classic --max-pages 1" in text
    assert "keywords --job-file <file>" in text and "links-for --job-file <file>" in text


def test_routine_holds_unknown_products_even_with_submit_approval(home):
    uid = install_example("new-grad-marketing")

    def setup(p):
        _approve(p)
        p["permissions"]["standing_approvals"] = ["submit_clean_applications"]
        p["background"]["facts"] = FACTS
        p["application"]["resume"].update(max_pages=None, template="compact")
        p["application"]["form_answers"] = {"name_pronunciation": "JOR-dun",
                                            "start_date": {"policy": "ask"}}
    _edit(uid, setup)
    text = render("morning-routine", uid)
    assert "click Submit, confirm" in text
    assert "do not submit it until" in text and "even with a standing approval to submit" in text
    assert "exception to never preparing a role twice" in text
    assert "products check" in text and "Product <name>: yes" in text
    assert "Headline facts, strongest first: Cut invoice errors by 38%" in text and "250%" not in text
    assert "--template compact --max-pages 1" in text
    assert 'Saved form answers: Name pronunciation: "JOR-dun"' in text
    assert "Start date: the earliest option." not in text


# ---- posting keywords ----

JOB = {"title": "Project Coordinator", "company": "Acme Builders", "location": "Springfield, IL",
       "description": "Requirements:\n- 2+ years of experience with Procore, Tableau and Bluebeam\n"
                      "- Knowledge of Go-Live planning. Strong Excel skills.\n- OSHA 30 preferred."}


def _kw_prof():
    return _prof(facts=FACTS, skills={"tools": ["Excel"]},
                 positions=[{"title": "Coordinator", "employer": "Old Co"}])


def test_keywords_split_backed_and_gaps():
    res = Q.keyword_match(jobs.normalize(JOB), _kw_prof(), "I schedule in Procore and use Bluebeam.")
    backed = {b["term"].lower(): b for b in res["backed"]}
    gaps = {g["term"].lower(): g for g in res["gaps"]}
    assert backed["procore"]["backed_by"] == ["fact f3"] and backed["procore"]["in_draft"] is True
    assert backed["excel"]["backed_by"] == ["skills: tools"]
    assert {"bluebeam", "osha 30", "tableau"} <= set(gaps)
    assert "unconfirmed" in gaps["tableau"]["note"]
    assert res["add_to_draft"] == ["Excel"]
    assert res["unbacked_in_draft"] == ["Bluebeam"]
    assert not {"acme", "springfield", "requirements"} & (set(backed) | set(gaps))


def test_keywords_never_suggest_gaps_or_partial_words():
    prof = _prof(facts=[{"id": "f1", "text": "Good at goal setting", "source": "user", "verified": True}])
    job = jobs.normalize({"title": "Engineer", "company": "X", "description": "Experience with Go and Rust."})
    res = Q.keyword_match(job, prof, "")
    assert res["backed"] == [] and {g["term"].lower() for g in res["gaps"]} == {"go", "rust"}
    assert res["add_to_draft"] == []


def test_keywords_cli(home, tmp_path, capsys):
    uid = install_example("licensed-electrician")
    job = tmp_path / "job.json"
    job.write_text(json.dumps({"title": "Journeyman Electrician", "company": "Volt Co",
                               "description": "Commercial work on data center projects and motor controls."}))
    run_cli("--user", uid, "keywords", "--job-file", str(job))
    res = json.loads(capsys.readouterr().out)
    assert {b["term"] for b in res["backed"]} >= {"motor controls", "data center"}
    assert "add_to_draft" not in res


def test_unconfirmed_credentials_and_degrees_never_back_a_term():
    prof = _prof(certifications=[{"name": "PMP", "status": "active", "verified": False}],
                 education=[{"institution": "State U", "degree": "MBA", "status": "in_progress"}])
    job = jobs.normalize({"title": "Analyst", "company": "X", "description": "PMP required. MBA preferred."})
    res = Q.keyword_match(job, prof, "")
    assert res["backed"] == [] and res["add_to_draft"] == []
    assert {g["term"] for g in res["gaps"]} == {"PMP", "MBA"} and all("note" in g for g in res["gaps"])


def test_keywords_keep_skill_words_from_the_title():
    job = jobs.normalize({"title": "Senior Python Developer", "company": "X",
                          "description": "Python Developer wanted. Experience with Python and Django."})
    terms = {t.lower() for t in Q.posting_terms(job, _prof())}
    assert {"python", "django"} <= terms and not {"python developer", "senior", "developer"} & terms


# ---- links per role type ----

def test_links_for(home, tmp_path, capsys):
    prof = _prof()
    prof["user"]["contact"] = {"portfolio": "https://p.example", "linkedin": "https://li.example",
                               "links_by_role": [{"match": ["designer", "ux"], "links": ["https://d.example"]},
                                                 {"match": ["engineer"], "links": ["https://gh.example"]}]}
    assert Q.links_for(prof, {"title": "Senior UX Designer"}) == {"links": ["https://d.example"],
                                                                  "matched": ["designer", "ux"]}
    assert Q.links_for(prof, {"title": "Engineering Manager"})["links"] == ["https://p.example", "https://li.example"]
    uid = install_example("software-engineer-remote")
    _edit(uid, lambda p: p["user"].setdefault("contact", {}).update(
        links_by_role=[{"match": ["backend"], "links": ["https://gh.example"]}]))
    job = tmp_path / "job.json"
    job.write_text(json.dumps({"title": "Backend Engineer", "company": "X"}))
    run_cli("--user", uid, "links-for", "--job-file", str(job))
    assert json.loads(capsys.readouterr().out)["links"] == ["https://gh.example"]


# ---- resume PDFs ----

@pytest.fixture
def make_pdfs():
    spec = importlib.util.spec_from_file_location("make_pdfs", ROOT / "tools" / "make_pdfs.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_templates_differ_and_classic_is_the_default(make_pdfs):
    md = "# Sam\n## Work\n- Did things"
    assert make_pdfs.to_html(md, False) == make_pdfs.to_html(md, False, "classic")
    assert make_pdfs.TEMPLATES["classic"] == make_pdfs.CSS
    pages = {make_pdfs.to_html(md, False, t) for t in ("classic", "modern", "compact")}
    assert len(pages) == 3


def _fake_pypdf(monkeypatch, pages):
    mod = types.ModuleType("pypdf")
    mod.PdfReader = lambda path: types.SimpleNamespace(pages=[None] * pages)
    monkeypatch.setitem(sys.modules, "pypdf", mod)


def test_page_check(make_pdfs, monkeypatch, tmp_path):
    pdf = tmp_path / "r.pdf"
    _fake_pypdf(monkeypatch, 2)
    assert "runs 2 pages; the limit is 1" in make_pdfs.check_pages(pdf, 1)
    assert make_pdfs.check_pages(pdf, 2) is None
    monkeypatch.setitem(sys.modules, "pypdf", None)
    assert "skipped" in make_pdfs.check_pages(pdf, 1)


def test_make_pdfs_cli(make_pdfs, monkeypatch, tmp_path, capsys):
    app = tmp_path / "Acme - Analyst"
    app.mkdir()
    (app / "resume.md").write_text("# Sam\n- One")
    (app / "cover-letter.md").write_text("Dear team")
    printed = []

    def fake_run(cmd, **kw):
        out = next(a for a in cmd if a.startswith("--print-to-pdf=")).split("=", 1)[1]
        html = open(cmd[-1].removeprefix("file://")).read()
        printed.append(html)
        open(out, "wb").write(b"%PDF")
    monkeypatch.setattr(make_pdfs.subprocess, "run", fake_run)
    _fake_pypdf(monkeypatch, 3)
    monkeypatch.setattr(sys, "argv", ["make_pdfs.py", str(tmp_path), "--name", "Sam Example",
                                      "--template", "compact", "--max-pages", "2"])
    make_pdfs.main()
    out = capsys.readouterr().out
    assert "Sam Example - Resume - Acme.pdf" in out and "runs 3 pages; the limit is 2" in out
    assert out.count("WARNING") == 1  # cover letters are not page-checked
    assert all("0.45in" in h for h in printed)
    monkeypatch.setattr(sys, "argv", ["make_pdfs.py", str(tmp_path), "--name", "Sam Example"])
    make_pdfs.main()
    assert "runs 3 pages; the limit is 1" in capsys.readouterr().out
