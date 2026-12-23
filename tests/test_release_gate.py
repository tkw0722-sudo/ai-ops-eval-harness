"""Unit tests for A/B release gate pass/fail decisions and report exports."""

import json
import tempfile
import unittest
from pathlib import Path

from ai_ops_eval.cli import main as cli_main
from ai_ops_eval.evaluators import evaluate_runner, load_golden_cases
from ai_ops_eval.gate import ReleaseGatePolicy, evaluate_release_gate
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

    def test_latency_and_cost_budget_ceilings_block_when_exceeded(self) -> None:
        cases = load_golden_cases(REPO_ROOT / "data" / "golden_ops_cases.jsonl")
        baseline = evaluate_runner(get_runner("baseline_v1"), cases)
        candidate = evaluate_runner(get_runner("candidate_v2"), cases)

        tight_policy = ReleaseGatePolicy(
            max_avg_latency_ms=candidate.avg_latency_ms - 1.0,
            max_total_cost_usd=candidate.total_estimated_cost_usd - 0.0001,
        )
        gate = evaluate_release_gate(baseline, candidate, policy=tight_policy)
        self.assertFalse(gate.passed)
        self.assertTrue(any("Average latency" in r for r in gate.blocking_reasons))
        self.assertTrue(any("Total simulated cost" in r for r in gate.blocking_reasons))

        generous_policy = ReleaseGatePolicy(
            max_avg_latency_ms=candidate.avg_latency_ms + 50.0,
            max_total_cost_usd=candidate.total_estimated_cost_usd + 1.0,
        )
        gate_ok = evaluate_release_gate(baseline, candidate, policy=generous_policy)
        self.assertTrue(gate_ok.passed, msg=f"Unexpected blockers: {gate_ok.blocking_reasons}")

    def test_relative_latency_and_cost_regression_gates(self) -> None:
        cases = load_golden_cases(REPO_ROOT / "data" / "golden_ops_cases.jsonl")
        baseline = evaluate_runner(get_runner("baseline_v1"), cases)
        candidate = evaluate_runner(get_runner("candidate_v2"), cases)

        # candidate_v2 has higher simulated latency & cost than baseline_v1; a 1% ceiling should block it.
        strict_delta_policy = ReleaseGatePolicy(
            max_latency_regression_pct=0.01,
            max_cost_regression_pct=0.01,
        )
        gate = evaluate_release_gate(baseline, candidate, policy=strict_delta_policy)
        if candidate.avg_latency_ms > baseline.avg_latency_ms * 1.01:
            self.assertTrue(any("Average latency regressed" in r for r in gate.blocking_reasons))
        if candidate.total_estimated_cost_usd > baseline.total_estimated_cost_usd * 1.01:
            self.assertTrue(any("Total simulated cost regressed" in r for r in gate.blocking_reasons))

    def test_compare_and_export_writes_markdown_and_json_with_tag_slices(self) -> None:
        dataset_path = REPO_ROOT / "data" / "golden_ops_cases.jsonl"
        with tempfile.TemporaryDirectory() as tmpdir:
            summary = compare_and_export(
                dataset_path=dataset_path,
                baseline_name="baseline_v1",
                candidate_name="candidate_v2",
                out_dir=Path(tmpdir),
            )
            self.assertTrue(summary["passed"])
            self.assertGreater(summary["tag_slice_count"], 0)
            md_text = Path(summary["markdown_report"]).read_text(encoding="utf-8")
            self.assertIn("## 3. Tag-Sliced Performance Breakdown", md_text)
            self.assertIn("`prompt_injection`", md_text)
            self.assertIn("`missing_evidence`", md_text)
            payload = json.loads(Path(summary["json_report"]).read_text(encoding="utf-8"))
            self.assertIn("prompt_injection", payload["candidate"]["tag_slices"])

    def test_cli_budget_flag_returns_exit_code_2_on_ceiling_breach(self) -> None:
        dataset_path = REPO_ROOT / "data" / "golden_ops_cases.jsonl"
        with tempfile.TemporaryDirectory() as tmpdir:
            code = cli_main(
                [
                    "compare",
                    "--dataset",
                    str(dataset_path),
                    "--baseline",
                    "baseline_v1",
                    "--candidate",
                    "candidate_v2",
                    "--out-dir",
                    tmpdir,
                    "--max-avg-latency-ms",
                    "1.0",
                ]
            )
            self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
