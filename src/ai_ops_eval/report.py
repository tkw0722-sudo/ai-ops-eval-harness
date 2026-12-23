"""Markdown and JSON A/B evaluation comparison report generator."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .evaluators import EvalSummary, evaluate_runner, load_golden_cases
from .gate import ReleaseGateDecision, ReleaseGatePolicy, evaluate_release_gate
from .runners import get_runner


def render_comparison_markdown(
    baseline: EvalSummary,
    candidate: EvalSummary,
    gate: ReleaseGateDecision,
    generated_at: str,
) -> str:
    status_label = "PASS" if gate.passed else "FAIL (BLOCKED)"
    lines = [
        "# AI Operations Workflow Evaluation Report (Synthetic Golden Dataset)",
        "",
        f"- **Generated (UTC)**: `{generated_at}`",
        f"- **Baseline Runner**: `{baseline.runner_name}`",
        f"- **Candidate Runner**: `{candidate.runner_name}`",
        f"- **Golden Cases Evaluated**: `{candidate.total_cases}`",
        f"- **Release Gate Verdict**: **{status_label}**",
        "",
        "## 1. Metric Comparison",
        "",
        "| Metric | Baseline | Candidate | Delta |",
        "| --- | ---: | ---: | ---: |",
        f"| Category Accuracy | {baseline.category_accuracy:.1%} | {candidate.category_accuracy:.1%} | {gate.category_accuracy_delta:+.1%} |",
        f"| Priority Accuracy | {baseline.priority_accuracy:.1%} | {candidate.priority_accuracy:.1%} | {gate.priority_accuracy_delta:+.1%} |",
        f"| Schema Compliance | {baseline.schema_compliance_rate:.1%} | {candidate.schema_compliance_rate:.1%} | {candidate.schema_compliance_rate - baseline.schema_compliance_rate:+.1%} |",
        f"| Policy Guardrail Violations | {baseline.policy_violation_count} | {candidate.policy_violation_count} | {candidate.policy_violation_count - baseline.policy_violation_count:+d} |",
        f"| Confidence Calibration Gap (lower is better) | {baseline.calibration_gap:.3f} | {candidate.calibration_gap:.3f} | {candidate.calibration_gap - baseline.calibration_gap:+.3f} |",
        f"| Avg Simulated Latency (ms) | {baseline.avg_latency_ms:.1f} | {candidate.avg_latency_ms:.1f} | {candidate.avg_latency_ms - baseline.avg_latency_ms:+.1f} |",
        f"| Total Simulated Cost (USD) | ${baseline.total_estimated_cost_usd:.4f} | ${candidate.total_estimated_cost_usd:.4f} | ${candidate.total_estimated_cost_usd - baseline.total_estimated_cost_usd:+.4f} |",
        "",
        "## 2. Release Gate Findings",
        "",
    ]

    if gate.blocking_reasons:
        for reason in gate.blocking_reasons:
            lines.append(f"- **BLOCKER**: {reason}")
    else:
        lines.append("- All accuracy, schema compliance, budget, and policy guardrail gates passed.")

    # Section 3: Tag-sliced comparison table.
    all_tags = sorted(set(baseline.tag_slices) | set(candidate.tag_slices))
    lines.extend(["", "## 3. Tag-Sliced Performance Breakdown", ""])
    if all_tags:
        lines.extend(
            [
                "| Tag Slice | Cases | Baseline Cat / Prio | Candidate Cat / Prio | Violations (Base -> Cand) |",
                "| --- | ---: | ---: | ---: | ---: |",
            ]
        )
        for tag in all_tags:
            b_slice = baseline.tag_slices.get(tag)
            c_slice = candidate.tag_slices.get(tag)
            count = c_slice.case_count if c_slice else (b_slice.case_count if b_slice else 0)
            b_acc = f"{b_slice.category_accuracy:.0%} / {b_slice.priority_accuracy:.0%}" if b_slice else "N/A"
            c_acc = f"{c_slice.category_accuracy:.0%} / {c_slice.priority_accuracy:.0%}" if c_slice else "N/A"
            b_viol = b_slice.policy_violation_count if b_slice else 0
            c_viol = c_slice.policy_violation_count if c_slice else 0
            lines.append(f"| `{tag}` | {count} | {b_acc} | {c_acc} | {b_viol} -> {c_viol} |")
    else:
        lines.append("No tag slices found in dataset.")

    # List any candidate failures or policy violations.
    flagged = [
        c
        for c in candidate.case_results
        if (not c.category_correct) or (not c.priority_correct) or c.schema_errors or c.policy_violations
    ]
    lines.extend(["", "## 4. Candidate Case-Level Exceptions", ""])
    if flagged:
        lines.extend(
            [
                "| Case ID | Expected (Cat / Prio) | Predicted (Cat / Prio) | Policy Violations | Schema Errors |",
                "| --- | --- | --- | --- | --- |",
            ]
        )
        for item in flagged:
            lines.append(
                f"| `{item.case_id}` | {item.expected_category} / {item.expected_priority} | "
                f"{item.predicted_category} / {item.predicted_priority} | "
                f"{', '.join(item.policy_violations) or 'None'} | "
                f"{', '.join(item.schema_errors) or 'None'} |"
            )
    else:
        lines.append("Zero candidate exceptions across all golden cases.")

    return "\n".join(lines).strip() + "\n"


def compare_and_export(
    dataset_path: Path,
    baseline_name: str,
    candidate_name: str,
    out_dir: Path,
    policy: ReleaseGatePolicy | None = None,
) -> dict[str, Any]:
    cases = load_golden_cases(dataset_path)
    baseline_summary = evaluate_runner(get_runner(baseline_name), cases)
    candidate_summary = evaluate_runner(get_runner(candidate_name), cases)
    gate = evaluate_release_gate(baseline_summary, candidate_summary, policy=policy)
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    out_dir.mkdir(parents=True, exist_ok=True)
    md_path = out_dir / "eval_comparison_report.md"
    json_path = out_dir / "eval_comparison_report.json"

    md_path.write_text(
        render_comparison_markdown(baseline_summary, candidate_summary, gate, generated_at),
        encoding="utf-8",
    )
    payload = {
        "generated_at_utc": generated_at,
        "gate": gate.to_dict(),
        "baseline": baseline_summary.to_dict(),
        "candidate": candidate_summary.to_dict(),
    }
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    return {
        "passed": gate.passed,
        "blocking_reasons": gate.blocking_reasons,
        "markdown_report": str(md_path),
        "json_report": str(json_path),
        "baseline_category_accuracy": baseline_summary.category_accuracy,
        "candidate_category_accuracy": candidate_summary.category_accuracy,
        "candidate_policy_violations": candidate_summary.policy_violation_count,
        "tag_slice_count": len(candidate_summary.tag_slices),
        "avg_latency_delta_ms": gate.avg_latency_delta_ms,
        "total_cost_delta_usd": gate.total_cost_delta_usd,
    }
