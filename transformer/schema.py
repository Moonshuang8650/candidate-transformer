"""
Canonical data types for the candidate transformer pipeline.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Location:
    city: Optional[str] = None
    region: Optional[str] = None
    country: Optional[str] = None


@dataclass
class Links:
    linkedin: Optional[str] = None
    github: Optional[str] = None
    portfolio: Optional[str] = None
    other: list[str] = field(default_factory=list)


@dataclass
class Skill:
    name: str = ""
    confidence: float = 1.0
    sources: list[str] = field(default_factory=list)


@dataclass
class Experience:
    company: Optional[str] = None
    title: Optional[str] = None
    start: Optional[str] = None
    end: Optional[str] = None
    summary: Optional[str] = None


@dataclass
class Education:
    institution: Optional[str] = None
    degree: Optional[str] = None
    field_of_study: Optional[str] = None
    end_year: Optional[int] = None


@dataclass
class ProvenanceEntry:
    field: str
    source: str
    method: str


@dataclass
class CandidateProfile:
    candidate_id: str = ""
    full_name: Optional[str] = None
    emails: list[str] = field(default_factory=list)
    phones: list[str] = field(default_factory=list)
    location: Location = field(default_factory=Location)
    links: Links = field(default_factory=Links)
    headline: Optional[str] = None
    skills: list[Skill] = field(default_factory=list)
    experience: list[Experience] = field(default_factory=list)
    education: list[Education] = field(default_factory=list)
    provenance: list[ProvenanceEntry] = field(default_factory=list)
    overall_confidence: float = 0.0

    def validate(self) -> list[str]:
        """Return a list of warning strings for missing or suspicious fields."""
        warnings = []
        if not self.full_name:
            warnings.append("missing full_name")
        if not self.emails:
            warnings.append("missing emails")
        if not self.phones:
            warnings.append("missing phones")
        if not self.experience:
            warnings.append("missing experience")
        if not self.skills:
            warnings.append("missing skills")
        return warnings

    def to_dict(self) -> dict:
        """Serialize to a plain dict for JSON output."""
        import dataclasses
        def _convert(obj):
            if dataclasses.is_dataclass(obj):
                return {k: _convert(v) for k, v in dataclasses.asdict(obj).items()}
            if isinstance(obj, list):
                return [_convert(i) for i in obj]
            return obj
        return _convert(self)
