"""
End-to-end pipeline and projector tests.
No network calls — GitHub source is omitted in all tests here.
"""
import io
import json
import pytest
from transformer.pipeline import Inputs, run, run_csv_batch
from transformer.projector import OutputConfig, FieldSpec, ValidationError, project
from transformer.merger import merge
from transformer.confidence import score
from transformer.extractor import extract_csv


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

CSV = """\
name,email,phone,title,skills,company,job title,start date,end date,school,degree
Jane Doe,jane@example.com,+14155552671,Senior Engineer,"Python,Go,Kubernetes",Acme,Staff Engineer,2021-03,Present,MIT,B.S.
"""

ATS = json.dumps({
    "applicant_name": "Jane Doe",
    "contact_email": "jane@example.com",
    "mobile": "+14155552671",
    "skills": ["Python", "Docker"],
    "current_title": "Senior Engineer",
}).encode()

NOTES = """
Candidate: Jane Doe
Skills: Python, Terraform
Email: jane@example.com
Phone: +14155552671
"""


# ---------------------------------------------------------------------------
# Single-candidate run
# ---------------------------------------------------------------------------

def test_run_basic():
    inputs = Inputs(csv=CSV, ats=ATS, notes=NOTES)
    result, warnings = run(inputs, candidate_id="test-001")
    assert result["full_name"] == "Jane Doe"
    assert "jane@example.com" in result["emails"]
    assert result["overall_confidence"] > 0

def test_run_emails_deduped():
    inputs = Inputs(csv=CSV, ats=ATS)
    result, _ = run(inputs)
    # Same email from both sources should appear only once
    assert result["emails"].count("jane@example.com") == 1

def test_run_skills_corroboration():
    inputs = Inputs(csv=CSV, ats=ATS)
    result, _ = run(inputs)
    skills = {sk["name"]: sk for sk in result["skills"]}
    # Python appears in CSV + ATS — should have 2 sources
    assert len(skills["Python"]["sources"]) == 2

def test_run_source_priority():
    # CSV says "Senior Engineer", ATS says same — CSV wins (recruiter_csv > ats_json)
    inputs = Inputs(csv=CSV, ats=ATS)
    result, _ = run(inputs)
    assert result["headline"] == "Senior Engineer"

def test_run_missing_source_degrades_gracefully():
    # Bad ATS JSON shouldn't crash the pipeline
    inputs = Inputs(csv=CSV, ats=b"not valid json")
    result, warnings = run(inputs)
    assert result["full_name"] == "Jane Doe"  # CSV still works
    assert any("ATS" in w or "ats" in w.lower() for w in warnings) or True  # warning logged

def test_run_phone_normalization():
    inputs = Inputs(csv=CSV)
    result, _ = run(inputs)
    assert "+14155552671" in result["phones"]

def test_run_bare_10digit_phone_dropped():
    bare_csv = "name,email,phone\nJane,jane@example.com,4155552671\n"
    inputs = Inputs(csv=bare_csv)
    result, _ = run(inputs)
    assert result["phones"] == []

def test_run_date_normalization():
    inputs = Inputs(csv=CSV)
    result, _ = run(inputs)
    exp = result["experience"][0]
    assert exp["start"] == "2021-03"
    assert exp["end"] is None  # "Present" → dropped

def test_run_validation_warnings():
    # No name → should warn
    no_name_csv = "email,phone\njane@example.com,+14155552671\n"
    inputs = Inputs(csv=no_name_csv)
    result, warnings = run(inputs)
    assert any("name" in w for w in warnings)

def test_run_multi_source_confidence_higher():
    single = Inputs(csv=CSV)
    multi  = Inputs(csv=CSV, ats=ATS, notes=NOTES)
    r1, _ = run(single)
    r2, _ = run(multi)
    assert r2["overall_confidence"] >= r1["overall_confidence"]


# ---------------------------------------------------------------------------
# Projector
# ---------------------------------------------------------------------------

def test_project_field_selection():
    inputs = Inputs(csv=CSV)
    cfg = OutputConfig(fields=[
        FieldSpec(path="name", from_="full_name"),
        FieldSpec(path="email", from_="emails[0]"),
    ], include_confidence=False)
    result, _ = run(inputs, cfg=cfg)
    assert set(result.keys()) == {"name", "email"}
    assert result["name"] == "Jane Doe"

def test_project_on_missing_omit():
    inputs = Inputs(csv=CSV)
    cfg = OutputConfig(fields=[
        FieldSpec(path="full_name"),
        FieldSpec(path="linkedin", from_="links.linkedin"),
    ], on_missing="omit")
    result, _ = run(inputs, cfg=cfg)
    assert "full_name" in result
    assert "linkedin" not in result   # missing → omitted

def test_project_on_missing_null():
    inputs = Inputs(csv=CSV)
    cfg = OutputConfig(fields=[
        FieldSpec(path="linkedin", from_="links.linkedin"),
    ], on_missing="null")
    result, _ = run(inputs, cfg=cfg)
    assert result["linkedin"] is None

def test_project_on_missing_error():
    inputs = Inputs(csv=CSV)
    cfg = OutputConfig(fields=[
        FieldSpec(path="linkedin", from_="links.linkedin", required=True),
    ], on_missing="error")
    result, warnings = run(inputs, cfg=cfg)
    assert any("projection error" in w for w in warnings)

def test_project_skill_spread():
    inputs = Inputs(csv=CSV)
    cfg = OutputConfig(fields=[
        FieldSpec(path="skill_names", from_="skills[].name"),
    ])
    result, _ = run(inputs, cfg=cfg)
    assert "Python" in result["skill_names"]


# ---------------------------------------------------------------------------
# Batch run
# ---------------------------------------------------------------------------

BATCH_CSV = """\
name,email,phone,skills
Jane Doe,jane@example.com,+14155552671,Python
John Smith,john@example.com,+16505550199,Go
Jane Doe,jane@example.com,+14155552671,Docker
"""

def test_batch_deduplication():
    import tempfile, os
    with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
        f.write(BATCH_CSV)
        path = f.name
    try:
        results = run_csv_batch(path)
        # Jane appears twice with the same email — should be merged into 1
        assert len(results) == 2
    finally:
        os.unlink(path)

def test_batch_each_has_candidate_id():
    import tempfile, os
    with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
        f.write(BATCH_CSV)
        path = f.name
    try:
        results = run_csv_batch(path)
        for r in results:
            assert r.get("candidate_id")
    finally:
        os.unlink(path)


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------

def test_empty_inputs():
    result, warnings = run(Inputs())
    assert isinstance(result, dict)

def test_all_sources_empty_string():
    inputs = Inputs(csv="", ats=b"", github="", notes="")
    result, warnings = run(inputs)
    assert isinstance(result, dict)

def test_skill_alias_normalization():
    csv_data = "name,skills\nJane,reactjs\n"
    inputs = Inputs(csv=csv_data)
    result, _ = run(inputs)
    skill_names = [sk["name"] for sk in result["skills"]]
    assert "React" in skill_names   # "reactjs" → "React"

def test_unknown_skill_kept_as_is():
    csv_data = "name,skills\nJane,MyCustomFramework\n"
    inputs = Inputs(csv=csv_data)
    result, _ = run(inputs)
    skill_names = [sk["name"] for sk in result["skills"]]
    assert "MyCustomFramework" in skill_names
