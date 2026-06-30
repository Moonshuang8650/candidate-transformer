"""
Runtime output projection layer.

OutputConfig lets callers select, rename, and normalize fields from a
CandidateProfile at run time — no code change needed to change the shape
of the output.

Supported path syntax:
  "full_name"          → scalar field
  "location.city"      → nested attribute
  "skills[0]"          → first element of a list
  "skills[].name"      → spread: collect .name from every list element
"""
from __future__ import annotations
import dataclasses
from typing import Any, Optional
from .schema import CandidateProfile


class ValidationError(Exception):
    """Raised when a required field is missing and on_missing == "error"."""


class FieldSpec:
    def __init__(
        self,
        path: str,
        from_: str = "",
        type_: str = "",
        normalize: str = "",
        required: bool = False,
    ):
        self.path = path          # output key name
        self.from_ = from_        # source path (defaults to path)
        self.type_ = type_        # "string" | "integer" | "float" — coerce if set
        self.normalize = normalize  # "lowercase" | "uppercase" | etc.
        self.required = required


class OutputConfig:
    def __init__(
        self,
        fields: Optional[list[FieldSpec]] = None,
        include_confidence: bool = True,
        on_missing: str = "null",   # "null" | "omit" | "error"
    ):
        self.fields = fields or []
        self.include_confidence = include_confidence
        self.on_missing = on_missing


def project(profile: CandidateProfile, cfg: OutputConfig) -> dict[str, Any]:
    """
    Apply cfg to profile and return a plain dict suitable for JSON output.
    If cfg.fields is empty, returns the full profile serialized to dict.
    """
    if not cfg.fields:
        result = _profile_to_dict(profile)
        if not cfg.include_confidence:
            result.pop("overall_confidence", None)
        return result

    result: dict[str, Any] = {}
    raw_dict = _profile_to_dict(profile)

    for spec in cfg.fields:
        src_path = spec.from_ or spec.path
        val = _deep_get(raw_dict, src_path)

        if val is None:
            if cfg.on_missing == "error" or spec.required:
                raise ValidationError(f"required field missing: {src_path!r}")
            if cfg.on_missing == "omit":
                continue
            result[spec.path] = None
            continue

        # Type coercion
        if spec.type_ == "string":
            val = str(val)
        elif spec.type_ == "integer":
            try:
                val = int(val)
            except (TypeError, ValueError):
                val = None
        elif spec.type_ == "float":
            try:
                val = float(val)
            except (TypeError, ValueError):
                val = None

        # Normalization
        if isinstance(val, str):
            if spec.normalize == "lowercase":
                val = val.lower()
            elif spec.normalize == "uppercase":
                val = val.upper()

        result[spec.path] = val

    if cfg.include_confidence:
        result["overall_confidence"] = profile.overall_confidence

    return result


def _profile_to_dict(profile: CandidateProfile) -> dict[str, Any]:
    return dataclasses.asdict(profile)


def _deep_get(obj: Any, path: str) -> Any:
    """
    Navigate a dotted path with optional array indexing.
    Supports:
      "skills[0]"     → first element
      "skills[].name" → list of .name from each element
    """
    # Spread: "skills[].name"
    if "[]." in path:
        list_path, sub_path = path.split("[].", 1)
        lst = _deep_get(obj, list_path)
        if not isinstance(lst, list):
            return None
        return [_deep_get(item, sub_path) for item in lst]

    parts = path.replace("]", "").replace("[", ".").split(".")
    cur = obj
    for part in parts:
        if part == "":
            continue
        if cur is None:
            return None
        if isinstance(cur, dict):
            cur = cur.get(part)
        elif isinstance(cur, list):
            try:
                cur = cur[int(part)]
            except (ValueError, IndexError):
                return None
        else:
            cur = getattr(cur, part, None)
    return cur


def output_config_from_dict(cfg_dict: dict) -> OutputConfig:
    """Deserialize an OutputConfig from a plain dict (loaded from JSON)."""
    specs = []
    for f in cfg_dict.get("fields", []):
        specs.append(FieldSpec(
            path=f["path"],
            from_=f.get("from", ""),
            type_=f.get("type", ""),
            normalize=f.get("normalize", ""),
            required=f.get("required", False),
        ))
    return OutputConfig(
        fields=specs,
        include_confidence=cfg_dict.get("include_confidence", True),
        on_missing=cfg_dict.get("on_missing", "null"),
    )
