# Multi-Source Candidate Data Transformer

A command-line pipeline that pulls candidate data from multiple sources, normalizes and merges it into a single canonical JSON profile, and scores it with a confidence value.

Built for the Eightfold Engineering Intern take-home assignment (Jul–Dec 2026).

---

## What it does

Recruiters often have the same candidate spread across a CSV export, an ATS record, GitHub, and freeform notes — with different field names, phone formats, and date styles. This pipeline:

1. **Detects** which sources are present
2. **Extracts** structured fields from each (including regex over free text)
3. **Normalizes** phones to E.164, dates to YYYY-MM, skills to canonical names
4. **Merges** everything with a source-priority policy (recruiter CSV > ATS JSON > recruiter notes > GitHub API)
5. **Scores** the result with a heuristic confidence value
6. **Projects** the output to whatever shape the caller needs via a runtime config

---

## Project structure

```
candidate_transformer_py/
├── main.py                        # CLI entry point
├── requirements.txt               # pytest only; runtime is stdlib
├── samples/
│   ├── candidates.csv             # example recruiter CSV
│   ├── ats_record.json            # example ATS export
│   ├── recruiter_notes.txt        # example freeform notes
│   └── output_config.json        # example projection config
└── transformer/
    ├── schema.py       # CandidateProfile and related dataclasses
    ├── extractor.py    # per-source extractors → RawField list
    ├── normalizer.py   # phone, date, skill normalization
    ├── merger.py       # source-priority merge + fuzzy name dedup
    ├── confidence.py   # overall_confidence scoring
    ├── projector.py    # runtime output field selection / renaming
    ├── pipeline.py     # run() and run_csv_batch()
    └── tests/
        ├── test_normalizer.py
        ├── test_extractor.py
        └── test_pipeline.py
```

---

## Setup

Python 3.10+. No runtime dependencies — stdlib only.

```bash
# Run tests
pip install pytest
python -m pytest transformer/tests/ -v
```

---

## Usage

**Single candidate — all sources:**
```bash
python main.py \
  --csv samples/candidates.csv \
  --ats samples/ats_record.json \
  --notes samples/recruiter_notes.txt \
  --config samples/output_config.json \
  --pretty
```

**Batch mode — one profile per CSV row:**
```bash
python main.py --batch --csv samples/candidates.csv --pretty
```

**Minimal — CSV only:**
```bash
python main.py --csv samples/candidates.csv
```

**All flags:**
```
--csv      Path to recruiter CSV
--ats      Path to ATS JSON file
--github   GitHub username or profile URL
--notes    Path to recruiter notes text file
--config   Path to output config JSON (controls field selection)
--out      Write output to file instead of stdout
--pretty   Pretty-print JSON
--batch    One profile per CSV row (with fuzzy dedup)
--id       Candidate ID to assign (single mode only)
```

---

## Sample output

```json
{
  "candidate_id": "09d9505a-72fe-4112-8b89-1f700598b609",
  "full_name": "Jane Doe",
  "email": "jane.doe@example.com",
  "phone": "+14155552671",
  "headline": "Senior Software Engineer",
  "city": "San Francisco",
  "country": "USA",
  "linkedin": "https://linkedin.com/in/janedoe",
  "github": "https://github.com/janedoe",
  "skills": ["Python", "Go", "Kubernetes", "Docker", "PostgreSQL"],
  "overall_confidence": 1.0
}
```

---

## Design decisions

**Phone normalization:** only normalized when unambiguous. 11-digit numbers starting with 1 → `+1XXXXXXXXXX`. Bare 10-digit numbers are dropped rather than assumed North American — correct region-specific handling would require a default country code or location metadata from the source.

**Merge policy:** scalar fields use the highest-priority non-empty source. Array fields (emails, phones, skills) use union with deduplication. Skills from multiple sources get a small corroboration bonus on their confidence score.

**Fuzzy deduplication:** in batch mode, rows are matched by email → normalized phone → fuzzy name (lowercase, punctuation stripped, middle initials dropped), so "John A. Doe" and "John Doe" from different sources collapse into one profile.

**Graceful degradation:** each extractor is wrapped independently. A malformed ATS JSON or unreachable GitHub API logs a warning and lets the rest of the pipeline continue.

**Output projection:** an `OutputConfig` JSON lets callers select fields, rename them, spread arrays, and control missing-field behavior (`null`, `omit`, or `error`) — no code change needed to reshape the output.

Full design doc: `Vishakha_vishakha0865@gmail.com_Eightfold.pdf`
