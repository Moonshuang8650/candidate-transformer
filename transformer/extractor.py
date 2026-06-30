"""
Extractors: pull RawField records from each source type.

A RawField is a (field, value, source, method) named tuple.
All extractors are best-effort — errors are surfaced as exceptions so the
caller (pipeline) can log and continue.
"""
from __future__ import annotations
import csv
import io
import json
import re
import urllib.request
from typing import NamedTuple


class RawField(NamedTuple):
    field: str
    value: str
    source: str
    method: str


# ---------------------------------------------------------------------------
# CSV extractor
# ---------------------------------------------------------------------------

# Maps CSV header variants → canonical field names
_CSV_COL_MAP: dict[str, str] = {
    "name":          "full_name",
    "full_name":     "full_name",
    "full name":     "full_name",
    "email":         "emails",
    "email address": "emails",
    "emails":        "emails",
    "phone":         "phones",
    "phone number":  "phones",
    "phones":        "phones",
    "title":         "headline",
    "headline":      "headline",
    "city":          "location.city",
    "region":        "location.region",
    "state":         "location.region",
    "country":       "location.country",
    "linkedin":      "links.linkedin",
    "github":        "links.github",
    "portfolio":     "links.portfolio",
    "website":       "links.portfolio",
    "skills":        "skills",
    "company":       "experience.company",
    "employer":      "experience.company",
    "job title":     "experience.title",
    "role":          "experience.title",
    "start date":    "experience.start",
    "end date":      "experience.end",
    "summary":       "experience.summary",
    "school":        "education.institution",
    "institution":   "education.institution",
    "degree":        "education.degree",
    "field":         "education.field",
    "field of study":"education.field",
    "graduation year": "education.end_year",
}


def extract_csv(reader: io.TextIOBase) -> list[list[RawField]]:
    """
    Parse a CSV and return one list of RawFields per row.
    Unknown columns are silently skipped.
    """
    rows: list[list[RawField]] = []
    cr = csv.DictReader(reader)
    for record in cr:
        row_fields: list[RawField] = []
        for col, val in record.items():
            if val is None:
                continue
            val = val.strip()
            if not val:
                continue
            canonical = _CSV_COL_MAP.get(col.strip().lower())
            if canonical:
                row_fields.append(RawField(canonical, val, "recruiter_csv", "csv"))
        if row_fields:
            rows.append(row_fields)
    return rows


def extract_csv_file(path: str) -> list[list[RawField]]:
    with open(path, newline="", encoding="utf-8") as f:
        return extract_csv(f)


# ---------------------------------------------------------------------------
# ATS JSON extractor
# ---------------------------------------------------------------------------

# Maps ATS-specific field names → canonical field names
_ATS_FIELD_MAP: dict[str, str] = {
    "applicant_name":    "full_name",
    "name":              "full_name",
    "contact_email":     "emails",
    "email":             "emails",
    "mobile":            "phones",
    "phone":             "phones",
    "current_title":     "headline",
    "title":             "headline",
    "city":              "location.city",
    "region":            "location.region",
    "country":           "location.country",
    "linkedin_url":      "links.linkedin",
    "github_url":        "links.github",
    "portfolio_url":     "links.portfolio",
    "skills":            "skills",
    "employer":          "experience.company",
    "company":           "experience.company",
    "role":              "experience.title",
    "job_title":         "experience.title",
    "start_date":        "experience.start",
    "end_date":          "experience.end",
    "description":       "experience.summary",
    "institution":       "education.institution",
    "school":            "education.institution",
    "degree":            "education.degree",
    "field_of_study":    "education.field",
    "graduation_year":   "education.end_year",
}


def extract_ats(data: dict) -> list[RawField]:
    """Extract RawFields from a parsed ATS JSON dict (flat or one level nested)."""
    fields: list[RawField] = []

    def _add(key: str, val):
        canonical = _ATS_FIELD_MAP.get(key.lower())
        if not canonical:
            return
        if isinstance(val, list):
            for item in val:
                s = str(item).strip()
                if s:
                    fields.append(RawField(canonical, s, "ats_json", "json"))
        else:
            s = str(val).strip()
            if s:
                fields.append(RawField(canonical, s, "ats_json", "json"))

    for k, v in data.items():
        if isinstance(v, dict):
            # one level of nesting — flatten
            for sub_k, sub_v in v.items():
                _add(sub_k, sub_v)
        else:
            _add(k, v)

    return fields


def extract_ats_json(raw: bytes | str) -> list[RawField]:
    data = json.loads(raw)
    if isinstance(data, list):
        fields = []
        for item in data:
            fields.extend(extract_ats(item))
        return fields
    return extract_ats(data)


# ---------------------------------------------------------------------------
# GitHub API extractor
# ---------------------------------------------------------------------------

_GH_USERNAME_RE = re.compile(r"github\.com/([^/?\s]+)", re.IGNORECASE)


def _gh_username(url_or_name: str) -> str:
    m = _GH_USERNAME_RE.search(url_or_name)
    return m.group(1) if m else url_or_name.strip().lstrip("@")


def extract_github(url_or_username: str) -> list[RawField]:
    """
    Hit the public GitHub REST API for user + language data.
    Raises on HTTP errors so the caller can degrade gracefully.
    """
    username = _gh_username(url_or_username)
    headers = {"Accept": "application/vnd.github+json",
               "User-Agent": "candidate-transformer/1.0"}

    def _get(url: str) -> dict | list:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode())

    profile = _get(f"https://api.github.com/users/{username}")
    fields: list[RawField] = []

    def _add(canonical: str, val):
        if val:
            fields.append(RawField(canonical, str(val).strip(), "github_api", "api"))

    _add("full_name",     profile.get("name"))
    _add("headline",      profile.get("bio"))
    _add("links.github",  profile.get("html_url"))
    _add("links.portfolio", profile.get("blog"))
    _add("emails",        profile.get("email"))
    _add("location.city", profile.get("location"))

    # Languages from public repos (top 5 by frequency)
    try:
        repos = _get(f"https://api.github.com/users/{username}/repos?per_page=100&sort=pushed")
        lang_count: dict[str, int] = {}
        for repo in (repos if isinstance(repos, list) else []):
            lang = repo.get("language")
            if lang:
                lang_count[lang] = lang_count.get(lang, 0) + 1
        top = sorted(lang_count, key=lang_count.get, reverse=True)[:5]
        for lang in top:
            fields.append(RawField("skills", lang, "github_api", "api"))
    except Exception:
        pass  # language fetch is best-effort

    return fields


# ---------------------------------------------------------------------------
# Notes (free-text) extractor
# ---------------------------------------------------------------------------

_EMAIL_RE    = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
_PHONE_RE    = re.compile(r"(?:\+?\d[\d\s\-().]{6,}\d)")
_LINKEDIN_RE = re.compile(r"https?://(?:www\.)?linkedin\.com/in/[^\s]+")
_GITHUB_RE   = re.compile(r"https?://(?:www\.)?github\.com/[^\s]+")
_SKILLS_RE   = re.compile(r"(?i)(?:skills?|technologies|tech stack|tools?)\s*[:\-]\s*(.+)")
_NAME_RE     = re.compile(r"(?i)(?:candidate|name)\s*[:\-]\s*(.+)")


def extract_notes(text: str) -> list[RawField]:
    """Extract structured signals from free-text recruiter notes using regex."""
    fields: list[RawField] = []

    for m in _EMAIL_RE.finditer(text):
        fields.append(RawField("emails", m.group(), "recruiter_notes", "regex"))

    for m in _PHONE_RE.finditer(text):
        val = m.group().strip()
        if len(re.sub(r"\D", "", val)) >= 7:
            fields.append(RawField("phones", val, "recruiter_notes", "regex"))

    for m in _LINKEDIN_RE.finditer(text):
        fields.append(RawField("links.linkedin", m.group(), "recruiter_notes", "regex"))

    for m in _GITHUB_RE.finditer(text):
        fields.append(RawField("links.github", m.group(), "recruiter_notes", "regex"))

    for m in _SKILLS_RE.finditer(text):
        raw_skills = m.group(1).strip()
        for skill in re.split(r"[,;]+", raw_skills):
            skill = skill.strip()
            if skill:
                fields.append(RawField("skills", skill, "recruiter_notes", "regex"))

    for m in _NAME_RE.finditer(text):
        name = m.group(1).strip()
        if name:
            fields.append(RawField("full_name", name, "recruiter_notes", "regex"))

    return fields
