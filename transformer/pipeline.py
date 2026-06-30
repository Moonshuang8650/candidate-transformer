"""
Top-level pipeline: detect → extract → normalize → merge → score → validate → project.

run()           — single candidate from any combination of sources
run_csv_batch() — one candidate per CSV row, with optional shared extra sources
"""
from __future__ import annotations
import io
import logging
import os
import uuid

from .extractor import (
    RawField,
    extract_csv, extract_csv_file,
    extract_ats_json,
    extract_github,
    extract_notes,
)
from .merger import merge, match_key
from .confidence import score
from .projector import project, OutputConfig, ValidationError
from .schema import CandidateProfile

logger = logging.getLogger(__name__)


class Inputs:
    """All optional source data for one pipeline run."""
    def __init__(
        self,
        csv: str = "",           # file path OR raw CSV string
        ats: bytes | str = b"",  # raw JSON bytes/string
        github: str = "",        # profile URL or username
        notes: str = "",         # free-text recruiter notes
    ):
        self.csv = csv
        self.ats = ats if isinstance(ats, bytes) else ats.encode()
        self.github = github
        self.notes = notes


def run(
    inputs: Inputs,
    cfg: OutputConfig | None = None,
    candidate_id: str = "",
) -> tuple[dict, list[str]]:
    """
    Execute the full pipeline for a single candidate.
    Returns (projected_dict, warnings).
    """
    if cfg is None:
        cfg = OutputConfig()
    if not candidate_id:
        candidate_id = str(uuid.uuid4())

    all_fields: list[RawField] = []

    # ── CSV ──────────────────────────────────────────────────────────────
    if inputs.csv:
        try:
            rows = _extract_csv_safe(inputs.csv)
            for row in rows:
                all_fields.extend(row)
        except Exception as exc:
            logger.warning("CSV extractor: %s", exc)

    # ── ATS JSON ─────────────────────────────────────────────────────────
    if inputs.ats:
        try:
            all_fields.extend(extract_ats_json(inputs.ats))
        except Exception as exc:
            logger.warning("ATS extractor: %s", exc)

    # ── GitHub ───────────────────────────────────────────────────────────
    if inputs.github:
        try:
            all_fields.extend(extract_github(inputs.github))
        except Exception as exc:
            logger.warning("GitHub extractor: %s", exc)

    # ── Notes ────────────────────────────────────────────────────────────
    if inputs.notes:
        all_fields.extend(extract_notes(inputs.notes))

    # ── Merge → Score → Validate ─────────────────────────────────────────
    profile = merge(all_fields, candidate_id)
    score(profile)
    warnings = profile.validate()

    # ── Project ──────────────────────────────────────────────────────────
    try:
        result = project(profile, cfg)
    except ValidationError as exc:
        warnings.append(f"projection error: {exc}")
        result = project(profile, OutputConfig(include_confidence=True))

    return result, warnings


def run_csv_batch(
    csv_path: str,
    extra: Inputs | None = None,
    cfg: OutputConfig | None = None,
) -> list[dict]:
    """
    Process a CSV where each row is a separate candidate.
    Optional `extra` sources are merged into every row.
    Rows with the same match key (email > phone > fuzzy name) are merged
    into a single profile (de-duplication).
    """
    if cfg is None:
        cfg = OutputConfig()
    if extra is None:
        extra = Inputs()

    try:
        rows = extract_csv_file(csv_path)
    except Exception as exc:
        logger.warning("CSV batch: %s", exc)
        return []

    # Pre-extract shared sources once
    shared_fields: list[RawField] = []
    if extra.ats:
        try:
            shared_fields.extend(extract_ats_json(extra.ats))
        except Exception as exc:
            logger.warning("ATS extractor (shared): %s", exc)
    if extra.github:
        try:
            shared_fields.extend(extract_github(extra.github))
        except Exception as exc:
            logger.warning("GitHub extractor (shared): %s", exc)
    if extra.notes:
        shared_fields.extend(extract_notes(extra.notes))

    # De-duplicate rows by match key
    seen: dict[str, int] = {}   # key → index in groups
    groups: list[list[RawField]] = []

    for row in rows:
        key = match_key(row)
        if not key:
            groups.append(list(row))
        elif key in seen:
            groups[seen[key]].extend(row)
        else:
            seen[key] = len(groups)
            groups.append(list(row))

    results = []
    for group_fields in groups:
        all_fields = group_fields + shared_fields
        profile = merge(all_fields, str(uuid.uuid4()))
        score(profile)
        warnings = profile.validate()
        try:
            result = project(profile, cfg)
        except ValidationError as exc:
            warnings.append(f"projection error: {exc}")
            result = project(profile, OutputConfig(include_confidence=True))
        result["_warnings"] = warnings
        results.append(result)

    return results


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _extract_csv_safe(input_: str) -> list[list[RawField]]:
    """Accept either a file path or raw CSV string."""
    if "\n" not in input_ and os.path.isfile(input_):
        return extract_csv_file(input_)
    return extract_csv(io.StringIO(input_))
