#!/usr/bin/env python3
"""
Multi-Source Candidate Data Transformer — CLI entry point.

Usage examples
--------------
Single candidate (all sources):
  python main.py --csv samples/candidates.csv \
                 --ats samples/ats_record.json \
                 --notes samples/recruiter_notes.txt \
                 --config samples/output_config.json \
                 --pretty

Batch mode (one profile per CSV row):
  python main.py --batch --csv samples/candidates.csv --pretty

Minimal (CSV only):
  python main.py --csv samples/candidates.csv
"""
import argparse
import json
import sys

from transformer.pipeline import Inputs, run, run_csv_batch
from transformer.projector import OutputConfig, output_config_from_dict


def main():
    parser = argparse.ArgumentParser(description="Multi-Source Candidate Data Transformer")
    parser.add_argument("--csv",    help="Path to recruiter CSV file")
    parser.add_argument("--ats",    help="Path to ATS JSON file")
    parser.add_argument("--github", help="GitHub username or profile URL")
    parser.add_argument("--notes",  help="Path to recruiter notes text file")
    parser.add_argument("--config", help="Path to output config JSON file")
    parser.add_argument("--out",    help="Output file path (default: stdout)")
    parser.add_argument("--pretty", action="store_true", help="Pretty-print JSON output")
    parser.add_argument("--batch",  action="store_true", help="Batch mode: one profile per CSV row")
    parser.add_argument("--id",     default="", help="Candidate ID (single mode only)")
    args = parser.parse_args()

    # Load output config
    cfg: OutputConfig | None = None
    if args.config:
        with open(args.config, encoding="utf-8") as f:
            cfg = output_config_from_dict(json.load(f))

    # Build inputs
    inputs = Inputs(
        csv=args.csv or "",
        ats=open(args.ats, "rb").read() if args.ats else b"",
        github=args.github or "",
        notes=open(args.notes, encoding="utf-8").read() if args.notes else "",
    )

    # Run pipeline
    indent = 2 if args.pretty else None
    if args.batch:
        if not args.csv:
            print("ERROR: --batch requires --csv", file=sys.stderr)
            sys.exit(1)
        results = run_csv_batch(args.csv, extra=inputs, cfg=cfg)
        output = json.dumps(results, indent=indent, default=str)
    else:
        result, warnings = run(inputs, cfg=cfg, candidate_id=args.id)
        if warnings:
            result["_warnings"] = warnings
        output = json.dumps(result, indent=indent, default=str)

    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(output)
        print(f"Output written to {args.out}")
    else:
        print(output)


if __name__ == "__main__":
    main()
