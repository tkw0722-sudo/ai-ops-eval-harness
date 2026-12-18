"""CLI for running A/B AI workflow evaluations and release gates."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .report import compare_and_export


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-ops-eval",
        description="Evaluate operational AI workflows against a synthetic golden dataset.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    cmp_cmd = subparsers.add_parser("compare", help="Compare baseline vs candidate runner.")
    cmp_cmd.add_argument(
        "--dataset",
        type=Path,
        default=Path("data/golden_ops_cases.jsonl"),
        help="Path to synthetic JSONL golden dataset.",
    )
    cmp_cmd.add_argument("--baseline", default="baseline_v1")
    cmp_cmd.add_argument("--candidate", default="candidate_v2")
    cmp_cmd.add_argument("--out-dir", type=Path, default=Path("outputs"))
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "compare":
        summary = compare_and_export(
            dataset_path=args.dataset,
            baseline_name=args.baseline,
            candidate_name=args.candidate,
            out_dir=args.out_dir,
        )
        print(json.dumps(summary, indent=2))
        return 0 if summary["passed"] else 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
