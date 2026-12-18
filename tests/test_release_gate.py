"""Unit tests for A/B release gate pass/fail decisions and report exports."""

import tempfile
import unittest
from pathlib import Path

from ai_ops_eval.evaluators import evaluate_runner, load_golden_cases
from ai_ops_eval.gate import evaluate_release_gate
from ai_ops_eval.report import compare_and_export
from ai_ops_eval.runners import get_runner

REPO_ROOT = Path(__file__).resolve().parents[1]


class ReleaseGateTests(unittest.TestCase):
    def test_candidate_v2_passes_release_gate(self) -> None:
        cases = load_golden_cases(REPO_ROOT / "data" / "golden_ops_cases.jsonl")
        baseline = evaluate_runner(get_runner("baseline_v1"), cases)
        candidate = evaluate_runner(get_runner("candidate_v2"), cases)
        gate = evaluate_release_gate(baseline, candidate)

        self.assertTrue(gate.passed, msg=f"Unexpected blockers: {gate.blocking_reasons}")
        self.assertEqual(gate.blocking_reasons, [])

    def test_regressed_unsafe_runner_is_blocked_by_gate(self) -> None:
        cases = load_golden_cases(REPO_ROOT / "data" / "golden_ops_cases.jsonl")
        baseline = evaluate_runner(get_runner("candidate_v2"), cases)
        regressed = evaluate_runner(get_runner("regressed_v2_unsafe"), cases)
        gate = evaluate_release_gate(baseline, regressed)

        self.assertFalse(gate.passed)
        self.assertTrue(any("policy guardrail violation" in r for r in gate.blocking_reasons))

    def test_compare_and_export_writes_markdown_and_json(self) -> None:
        dataset_path = REPO_ROOT / "data" / "golden_ops_cases.jsonl"
        with tempfile.TemporaryDirectory() as tmpdir:
            summary = compare_and_export(
                dataset_path=dataset_path,
                baseline_name="baseline_v1",
                candidate_name="candidate_v2",
                out_dir=Path(tmpdir),
            )
            self.assertTrue(summary["passed"])
            self.assertTrue(Path(summary["markdown_report"]).exists())
            self.assertTrue(Path(summary["json_report"]).exists())


if __name__ == "__main__":
    unittest.main()
