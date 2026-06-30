import pytest
from transformer.normalizer import normalize_phone, normalize_date, canonicalize_skill
from transformer.merger import normalize_name, match_key
from transformer.extractor import RawField


# ---------------------------------------------------------------------------
# Phone
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("raw,want,ok", [
    ("+14155552671",  "+14155552671",  True),   # already E.164
    ("14155552671",   "+14155552671",  True),   # 11-digit with leading 1
    ("+447911123456", "+447911123456", True),   # explicit international
    ("4155552671",    "",              False),  # bare 10-digit — ambiguous, dropped
    ("(415) 555-2671","",              False),  # formatted 10-digit — still dropped
    ("415-555-2671",  "",              False),  # dashes — still dropped
    ("123",           "",              False),
    ("",              "",              False),
    ("not a phone",   "",              False),
])
def test_normalize_phone(raw, want, ok):
    got, got_ok = normalize_phone(raw)
    assert got == want
    assert got_ok == ok


# ---------------------------------------------------------------------------
# Date
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("raw,want,ok", [
    ("2023-06-15",    "2023-06", True),
    ("2023-06",       "2023-06", True),
    ("06/2023",       "2023-06", True),
    ("Jan 2023",      "2023-01", True),
    ("September 2021","2021-09", True),
    ("2019",          "2019",    True),
    ("Present",       "",        False),
    ("current",       "",        False),
    ("",              "",        False),
    ("whenever",      "",        False),
])
def test_normalize_date(raw, want, ok):
    got, got_ok = normalize_date(raw)
    assert got == want
    assert got_ok == ok


# ---------------------------------------------------------------------------
# Skills
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("raw,want", [
    ("python",           "Python"),
    ("js",              "JavaScript"),
    ("k8s",             "Kubernetes"),
    ("reactjs",         "React"),
    ("  python  ",      "Python"),
    ("MyCustomFramework", "MyCustomFramework"),
])
def test_canonicalize_skill(raw, want):
    assert canonicalize_skill(raw) == want


# ---------------------------------------------------------------------------
# Fuzzy name matching
# ---------------------------------------------------------------------------

def test_normalize_name():
    assert normalize_name("John Doe")     == "john doe"
    assert normalize_name("John A. Doe")  == "john doe"   # drops middle initial
    assert normalize_name("JANE DOE")     == "jane doe"   # lowercased
    assert normalize_name("O'Brien")      == "obrien"     # punctuation stripped
    assert normalize_name("Li Wei")       == "li wei"     # preserved


def test_match_key_email_wins():
    fields = [
        RawField("full_name", "Jane Doe",           "recruiter_csv", "csv"),
        RawField("phones",    "4155552671",          "recruiter_csv", "csv"),
        RawField("emails",    "jane@example.com",    "recruiter_csv", "csv"),
    ]
    assert match_key(fields) == "email:jane@example.com"


def test_match_key_phone_fallback():
    fields = [
        RawField("full_name", "Jane Doe",  "recruiter_csv", "csv"),
        RawField("phones",    "+14155552671", "recruiter_csv", "csv"),
    ]
    assert match_key(fields) == "phone:+14155552671"


def test_match_key_name_fallback():
    fields = [
        RawField("full_name", "John A. Doe", "recruiter_csv", "csv"),
    ]
    assert match_key(fields) == "name:john doe"


def test_match_key_bare_10digit_phone_no_key():
    # Bare 10-digit is dropped, so phone key can't be derived
    fields = [
        RawField("phones", "4155552671", "recruiter_csv", "csv"),
    ]
    # No email, no normalizable phone → falls through to name (absent) → ""
    assert match_key(fields) == ""
