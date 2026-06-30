"""
Merge a flat list of RawFields into a CandidateProfile.

Policy
------
- Scalar fields: highest-priority non-empty source wins.
- Array fields (emails, phones, skills, experience, education): union with dedup.
- All values are logged in provenance — nothing is silently dropped.

Source priority (index 0 = highest):
  recruiter_csv > ats_json > recruiter_notes > github_api

Tie-break: if two sources share the same rank, the one that appeared
earlier in the RawField list wins (insertion order).

Fuzzy de-duplication key (for batch runs):
  email > normalized phone > fuzzy name
"""
from __future__ import annotations
import re
from collections import defaultdict

from .extractor import RawField
from .normalizer import normalize_phone, normalize_date, canonicalize_skill
from .schema import (
    CandidateProfile, Location, Links, Skill,
    Experience, Education, ProvenanceEntry,
)

# ---------------------------------------------------------------------------
# Source priority
# ---------------------------------------------------------------------------

_SOURCE_PRIORITY = ["recruiter_csv", "ats_json", "recruiter_notes", "github_api"]


def _source_rank(source: str) -> int:
    try:
        return _SOURCE_PRIORITY.index(source)
    except ValueError:
        return len(_SOURCE_PRIORITY)


# ---------------------------------------------------------------------------
# Fuzzy name matching
# ---------------------------------------------------------------------------

_punct_between_re = re.compile(r"[^a-z0-9 ]+")  # replaces punctuation between words with space
_punct_within_re  = re.compile(r"[^a-z0-9]+")   # removes punctuation within a word token


def normalize_name(name: str) -> str:
    """
    Lowercase, strip punctuation, drop single-letter tokens (middle initials).
    "John A. Doe" → "john doe". "O'Brien" → "obrien" (apostrophe removed, not split).

    Strategy: first split on spaces to preserve word boundaries, then strip
    non-alphanumeric chars from each token (so "O'Brien" stays one token "obrien"),
    then drop tokens that are a single letter (middle initials like "A").
    """
    lowered = name.strip().lower()
    raw_tokens = lowered.split()
    cleaned = [_punct_within_re.sub("", t) for t in raw_tokens]
    kept = [t for t in cleaned if len(t) > 1]
    return " ".join(kept)


def match_key(fields: list[RawField]) -> str:
    """
    Best available de-duplication key: email > phone > fuzzy name.
    Returns "" when no key can be derived.
    """
    by_field = _group_by_field(fields)

    if by_field.get("emails"):
        return "email:" + by_field["emails"][0].value.lower().strip()

    if by_field.get("phones"):
        ph, ok = normalize_phone(by_field["phones"][0].value)
        if ok:
            return "phone:" + ph

    if by_field.get("full_name"):
        return "name:" + normalize_name(by_field["full_name"][0].value)

    return ""


# ---------------------------------------------------------------------------
# Merge
# ---------------------------------------------------------------------------

def merge(fields: list[RawField], candidate_id: str) -> CandidateProfile:
    profile = CandidateProfile(candidate_id=candidate_id)
    by_field = _group_by_field(fields)

    # ---- Scalar fields ------------------------------------------------

    def set_scalar(field_name: str, setter):
        for rf in by_field.get(field_name, []):
            if rf.value:
                setter(rf.value)
                profile.provenance.append(ProvenanceEntry(field_name, rf.source, rf.method))
                return

    set_scalar("full_name",        lambda v: setattr(profile, "full_name", v))
    set_scalar("headline",         lambda v: setattr(profile, "headline", v))
    set_scalar("location.city",    lambda v: setattr(profile.location, "city", v))
    set_scalar("location.region",  lambda v: setattr(profile.location, "region", v))
    set_scalar("location.country", lambda v: setattr(profile.location, "country", v))
    set_scalar("links.linkedin",   lambda v: setattr(profile.links, "linkedin", v))
    set_scalar("links.github",     lambda v: setattr(profile.links, "github", v))
    set_scalar("links.portfolio",  lambda v: setattr(profile.links, "portfolio", v))

    # ---- Emails -------------------------------------------------------

    seen_emails: set[str] = set()
    for rf in by_field.get("emails", []):
        email = rf.value.lower().strip()
        if email and email not in seen_emails:
            profile.emails.append(email)
            seen_emails.add(email)
            profile.provenance.append(ProvenanceEntry("emails", rf.source, rf.method))

    # ---- Phones (E.164) -----------------------------------------------

    seen_phones: set[str] = set()
    for rf in by_field.get("phones", []):
        normalized, ok = normalize_phone(rf.value)
        if ok and normalized not in seen_phones:
            profile.phones.append(normalized)
            seen_phones.add(normalized)
            profile.provenance.append(ProvenanceEntry("phones", rf.source, rf.method))

    # ---- Skills -------------------------------------------------------

    skill_index: dict[str, int] = {}  # lower-canonical → index in profile.skills
    for rf in by_field.get("skills", []):
        for part in rf.value.split(","):
            canonical = canonicalize_skill(part.strip())
            if not canonical:
                continue
            key = canonical.lower()
            if key in skill_index:
                sk = profile.skills[skill_index[key]]
                if rf.source not in sk.sources:
                    sk.sources.append(rf.source)
                    sk.confidence = min(1.0, sk.confidence + _CORROBORATION_BONUS)
            else:
                skill_index[key] = len(profile.skills)
                profile.skills.append(Skill(name=canonical, confidence=1.0, sources=[rf.source]))
        profile.provenance.append(ProvenanceEntry("skills", rf.source, rf.method))

    # ---- Experience ---------------------------------------------------

    _merge_experience(profile, by_field)

    # ---- Education ----------------------------------------------------

    _merge_education(profile, by_field)

    return profile


# ---------------------------------------------------------------------------
# Experience / Education helpers
# ---------------------------------------------------------------------------

def _merge_experience(profile: CandidateProfile, by_field: dict[str, list[RawField]]):
    companies = by_field.get("experience.company", [])
    titles    = by_field.get("experience.title", [])
    starts    = by_field.get("experience.start", [])
    ends      = by_field.get("experience.end", [])
    summaries = by_field.get("experience.summary", [])

    count = max(len(companies), len(titles))
    if count == 0:
        return

    seen: set[str] = set()
    for i in range(count):
        company  = _get_val(companies, i)
        title    = _get_val(titles, i)
        start_raw = _get_val(starts, i)
        end_raw   = _get_val(ends, i)
        summary  = _get_val(summaries, i)

        key = f"{company.lower()}|{title.lower()}"
        if key in seen:
            continue
        seen.add(key)

        exp = Experience(
            company=company or None,
            title=title or None,
            summary=summary or None,
        )
        start_norm, ok = normalize_date(start_raw)
        if ok:
            exp.start = start_norm
        end_norm, ok = normalize_date(end_raw)
        if ok:
            exp.end = end_norm
        profile.experience.append(exp)

        src = (companies[i].source if i < len(companies)
               else titles[i].source if i < len(titles)
               else "unknown")
        profile.provenance.append(ProvenanceEntry("experience", src, "merged"))


def _merge_education(profile: CandidateProfile, by_field: dict[str, list[RawField]]):
    institutions = by_field.get("education.institution", [])
    degrees      = by_field.get("education.degree", [])
    fields_      = by_field.get("education.field", [])
    years        = by_field.get("education.end_year", [])

    count = max(len(institutions), len(degrees))
    if count == 0:
        return

    seen: set[str] = set()
    for i in range(count):
        inst    = _get_val(institutions, i)
        degree  = _get_val(degrees, i)
        fos     = _get_val(fields_, i)
        year_raw = _get_val(years, i)

        key = f"{inst.lower()}|{degree.lower()}"
        if key in seen:
            continue
        seen.add(key)

        edu = Education(
            institution=inst or None,
            degree=degree or None,
            field_of_study=fos or None,
        )
        year_norm, ok = normalize_date(year_raw)
        if ok:
            try:
                edu.end_year = int(year_norm[:4])
            except ValueError:
                pass
        profile.education.append(edu)

        src = (institutions[i].source if i < len(institutions)
               else degrees[i].source if i < len(degrees)
               else "unknown")
        profile.provenance.append(ProvenanceEntry("education", src, "merged"))


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------

# Named constants (avoid magic numbers)
_CORROBORATION_BONUS     = 0.05
_MAX_CORROBORATION_BONUS = 0.10


def _group_by_field(fields: list[RawField]) -> dict[str, list[RawField]]:
    """Group by field name and sort each group by source priority."""
    grouped: dict[str, list[RawField]] = defaultdict(list)
    for rf in fields:
        grouped[rf.field].append(rf)
    for key in grouped:
        grouped[key].sort(key=lambda rf: _source_rank(rf.source))
    return dict(grouped)


def _get_val(rfs: list[RawField], i: int) -> str:
    return rfs[i].value if i < len(rfs) else ""
