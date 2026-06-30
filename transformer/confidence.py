"""
Confidence scoring for a merged CandidateProfile.

Formula:
    overall_confidence = base + multi_source_bonus - missing_field_penalties
    clamped to [0.0, 1.0]

Base = quality score of the highest-quality source present.
Bonus = corroboration_bonus * (num_sources - 1), capped at max_corroboration_bonus.
Penalties applied for missing name, email, or experience.
"""
from __future__ import annotations
from .schema import CandidateProfile

# Named constants — every number has a rationale
_SOURCE_BASE_CONF = {
    "recruiter_csv":   0.90,  # structured, controlled entry
    "ats_json":        0.85,  # structured but system-generated
    "github_api":      0.75,  # public/self-reported
    "recruiter_notes": 0.60,  # unstructured, regex-extracted
}

_CORROBORATION_BONUS     = 0.05  # per additional agreeing source
_MAX_CORROBORATION_BONUS = 0.10  # cap so we don't over-reward redundancy
_PENALTY_MISSING_NAME    = 0.10
_PENALTY_MISSING_EMAIL   = 0.10
_PENALTY_MISSING_EXP     = 0.05


def score(profile: CandidateProfile) -> None:
    """Compute and set profile.overall_confidence in-place."""
    contributing = {pv.source for pv in profile.provenance}

    # Base: highest source quality present
    base = max((_SOURCE_BASE_CONF.get(s, 0.0) for s in contributing), default=0.0)

    # Multi-source corroboration bonus
    bonus = _CORROBORATION_BONUS * (len(contributing) - 1)
    bonus = min(bonus, _MAX_CORROBORATION_BONUS)

    # Missing-field penalties
    penalty = 0.0
    if not profile.full_name:
        penalty += _PENALTY_MISSING_NAME
    if not profile.emails:
        penalty += _PENALTY_MISSING_EMAIL
    if not profile.experience:
        penalty += _PENALTY_MISSING_EXP

    overall = base + bonus - penalty
    profile.overall_confidence = round(max(0.0, min(1.0, overall)), 3)

    # Round per-skill confidence too
    for sk in profile.skills:
        sk.confidence = round(sk.confidence, 3)
