"""
Normalization functions for phone numbers, dates, and skill names.
"""
from __future__ import annotations
import re


# ---------------------------------------------------------------------------
# Phone → E.164
# ---------------------------------------------------------------------------

_digits_re = re.compile(r"\D")
_e164_re   = re.compile(r"^\+[1-9]\d{6,14}$")


def normalize_phone(raw: str) -> tuple[str, bool]:
    """
    Return (e164_string, True) when the number can be normalized
    unambiguously, or ("", False) when it cannot.

    Rules:
    - Already E.164 → return as-is.
    - 11 digits starting with "1" → "+1XXXXXXXXXX" (unambiguous North America).
    - Explicit "+" prefix → treat digits as international.
    - Bare 10-digit (or other) → drop; region-specific normalization would
      require a default country code or location metadata.
    """
    raw = raw.strip()
    if not raw:
        return "", False

    if _e164_re.match(raw):
        return raw, True

    has_plus = raw.startswith("+")
    digits = _digits_re.sub("", raw)
    if not digits:
        return "", False

    # 11 digits starting with "1" — unambiguously North American
    if len(digits) == 11 and digits[0] == "1":
        candidate = "+" + digits
        if _e164_re.match(candidate):
            return candidate, True

    # Explicit country code via leading +
    if has_plus:
        candidate = "+" + digits
        if _e164_re.match(candidate):
            return candidate, True

    # Ambiguous — drop rather than guess
    return "", False


# ---------------------------------------------------------------------------
# Date → YYYY-MM
# ---------------------------------------------------------------------------

_iso_re      = re.compile(r"^(\d{4})-(\d{2})(?:-\d{2})?$")
_slash_re    = re.compile(r"^(\d{1,2})/(\d{4})$")
_mon_year_re = re.compile(r"^([A-Za-z]{3,9})\.?\s+(\d{4})$")
_year_re     = re.compile(r"^\d{4}$")
_current_re  = re.compile(r"^(?:present|current|now|ongoing)$", re.IGNORECASE)

_MONTH_NAMES = {
    "jan": "01", "feb": "02", "mar": "03", "apr": "04",
    "may": "05", "jun": "06", "jul": "07", "aug": "08",
    "sep": "09", "oct": "10", "nov": "11", "dec": "12",
}


def normalize_date(raw: str) -> tuple[str, bool]:
    """
    Return (normalized_string, True) or ("", False).
    Output is YYYY-MM (or bare YYYY for year-only inputs).
    "Present" / "Current" / etc. → ("", False).
    """
    raw = raw.strip()
    if not raw or _current_re.match(raw):
        return "", False

    m = _iso_re.match(raw)
    if m:
        return f"{m.group(1)}-{m.group(2)}", True

    m = _slash_re.match(raw)
    if m:
        month = m.group(1).zfill(2)
        return f"{m.group(2)}-{month}", True

    m = _mon_year_re.match(raw)
    if m:
        key = m.group(1).lower()[:3]
        mon = _MONTH_NAMES.get(key)
        if mon:
            return f"{m.group(2)}-{mon}", True

    if _year_re.match(raw):
        return raw, True

    return "", False


# ---------------------------------------------------------------------------
# Skills → canonical name
# ---------------------------------------------------------------------------

_SKILL_ALIASES: dict[str, str] = {
    # Python
    "python": "Python", "python3": "Python", "py": "Python",
    "django": "Django", "flask": "Flask", "fastapi": "FastAPI",
    "pandas": "pandas", "numpy": "NumPy",
    "scikit-learn": "scikit-learn", "sklearn": "scikit-learn",
    "pytorch": "PyTorch", "torch": "PyTorch",
    "tensorflow": "TensorFlow", "tf": "TensorFlow",
    # JavaScript / TypeScript
    "javascript": "JavaScript", "js": "JavaScript",
    "typescript": "TypeScript", "ts": "TypeScript",
    "react": "React", "reactjs": "React", "react.js": "React",
    "vue": "Vue.js", "vuejs": "Vue.js", "vue.js": "Vue.js",
    "angular": "Angular",
    "node": "Node.js", "node.js": "Node.js", "nodejs": "Node.js",
    "nextjs": "Next.js", "next.js": "Next.js",
    # Data
    "sql": "SQL", "mysql": "MySQL",
    "postgresql": "PostgreSQL", "postgres": "PostgreSQL",
    "mongodb": "MongoDB", "mongo": "MongoDB",
    "redis": "Redis",
    "spark": "Apache Spark", "apache spark": "Apache Spark",
    "kafka": "Apache Kafka", "apache kafka": "Apache Kafka",
    # Cloud
    "aws": "AWS", "amazon web services": "AWS",
    "gcp": "GCP", "google cloud": "GCP",
    "azure": "Azure", "microsoft azure": "Azure",
    # DevOps
    "docker": "Docker",
    "kubernetes": "Kubernetes", "k8s": "Kubernetes",
    "terraform": "Terraform",
    "ci/cd": "CI/CD", "github actions": "GitHub Actions", "jenkins": "Jenkins",
    # Languages
    "java": "Java", "go": "Go", "golang": "Go",
    "rust": "Rust", "c++": "C++", "cpp": "C++",
    "c#": "C#", "csharp": "C#",
    "ruby": "Ruby", "scala": "Scala", "kotlin": "Kotlin",
    "swift": "Swift",
}


def canonicalize_skill(raw: str) -> str:
    """Map a raw skill string to its canonical form; return stripped original if unknown."""
    key = raw.strip().lower()
    return _SKILL_ALIASES.get(key, raw.strip())
