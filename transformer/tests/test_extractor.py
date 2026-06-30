import io
import json
import pytest
from transformer.extractor import (
    extract_csv, extract_ats_json, extract_notes, RawField
)


# ---------------------------------------------------------------------------
# CSV extractor
# ---------------------------------------------------------------------------

CSV_DATA = """\
name,email,phone,skills,company
Jane Doe,jane@example.com,+14155552671,"Python,Go",Acme Corp
"""

def test_extract_csv_basic():
    rows = extract_csv(io.StringIO(CSV_DATA))
    assert len(rows) == 1
    row = rows[0]
    fields = {rf.field: rf.value for rf in row}
    assert fields["full_name"] == "Jane Doe"
    assert fields["emails"] == "jane@example.com"
    assert fields["phones"] == "+14155552671"
    assert fields["skills"] == "Python,Go"

def test_extract_csv_source_and_method():
    rows = extract_csv(io.StringIO(CSV_DATA))
    for rf in rows[0]:
        assert rf.source == "recruiter_csv"
        assert rf.method == "csv"

def test_extract_csv_skips_empty_values():
    data = "name,email\nJane,\n"
    rows = extract_csv(io.StringIO(data))
    fields = {rf.field for rf in rows[0]}
    assert "emails" not in fields


# ---------------------------------------------------------------------------
# ATS extractor
# ---------------------------------------------------------------------------

ATS_JSON = json.dumps({
    "applicant_name": "Jane Doe",
    "contact_email": "jane@example.com",
    "mobile": "+14155552671",
    "skills": ["Python", "Go"],
    "current_title": "Engineer",
})

def test_extract_ats_json_basic():
    fields = extract_ats_json(ATS_JSON.encode())
    by_field = {rf.field: rf.value for rf in fields}
    assert by_field["full_name"] == "Jane Doe"
    assert by_field["emails"] == "jane@example.com"
    assert by_field["headline"] == "Engineer"

def test_extract_ats_json_skills_list():
    fields = extract_ats_json(ATS_JSON.encode())
    skill_fields = [rf.value for rf in fields if rf.field == "skills"]
    assert "Python" in skill_fields
    assert "Go" in skill_fields

def test_extract_ats_source():
    fields = extract_ats_json(ATS_JSON.encode())
    for rf in fields:
        assert rf.source == "ats_json"


# ---------------------------------------------------------------------------
# Notes extractor
# ---------------------------------------------------------------------------

NOTES = """
Candidate: Jane Doe
Email: jane@example.com, work: jane.work@corp.com
Phone: +14155552671
LinkedIn: https://linkedin.com/in/janedoe
GitHub: https://github.com/janedoe
Skills: Python, Go, Kubernetes
"""

def test_extract_notes_email():
    fields = extract_notes(NOTES)
    emails = [rf.value for rf in fields if rf.field == "emails"]
    assert "jane@example.com" in emails
    assert "jane.work@corp.com" in emails

def test_extract_notes_phone():
    fields = extract_notes(NOTES)
    phones = [rf.value for rf in fields if rf.field == "phones"]
    assert any("+14155552671" in ph for ph in phones)

def test_extract_notes_linkedin():
    fields = extract_notes(NOTES)
    linkedin = [rf.value for rf in fields if rf.field == "links.linkedin"]
    assert linkedin[0] == "https://linkedin.com/in/janedoe"

def test_extract_notes_github():
    fields = extract_notes(NOTES)
    github = [rf.value for rf in fields if rf.field == "links.github"]
    assert github[0] == "https://github.com/janedoe"

def test_extract_notes_skills():
    fields = extract_notes(NOTES)
    skills = [rf.value for rf in fields if rf.field == "skills"]
    assert "Python" in skills
    assert "Kubernetes" in skills

def test_extract_notes_name():
    fields = extract_notes(NOTES)
    names = [rf.value for rf in fields if rf.field == "full_name"]
    assert names[0] == "Jane Doe"

def test_extract_notes_source():
    fields = extract_notes(NOTES)
    for rf in fields:
        assert rf.source == "recruiter_notes"
        assert rf.method == "regex"
