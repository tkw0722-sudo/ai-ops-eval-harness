"""Multi-metric evaluator over synthetic golden operational cases."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .runners import WorkflowRunner
from .schema import GoldenCase, check_policy_guardrails, validate_output_schema


@dataclass(frozen=True)
class CaseEvaluation:
    case_id: str
    category_correct: bool
    priority_correct: bool
    schema_errors: list[str]
    policy_violations: list[str]
    predicted_category: str
    expected_category: str
    predicted_priority: str
    expected_priority: str
    confidence: float
    latency_ms: float
    estimated_cost_usd: float
    tags: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["tags"] = list(self.tags)
        return payload


@dataclass(frozen=True)
class TagSliceMetrics:
    """Aggregated evaluation metrics for a single operational risk/workflow tag."""

    tag: str
    case_count: int
    category_accuracy: float
    priority_accuracy: float
    schema_compliance_rate: float
    policy_violation_count: int
    avg_latency_ms: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class EvalSummary:
    runner_name: str
    total_cases: int
    category_accuracy: float
    priority_accuracy: float
    schema_compliance_rate: float
    policy_violation_count: int
    avg_latency_ms: float
    total_estimated_cost_usd: float
    calibration_gap: float
    case_results: list[CaseEvaluation]
    tag_slices: dict[str, TagSliceMetrics] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "runner_name": self.runner_name,
            "total_cases": self.total_cases,
            "category_accuracy": self.category_accuracy,
            "priority_accuracy": self.priority_accuracy,
            "schema_compliance_rate": self.schema_compliance_rate,
            "policy_violation_count": self.policy_violation_count,
            "avg_latency_ms": self.avg_latency_ms,
            "total_estimated_cost_usd": self.total_estimated_cost_usd,
            "calibration_gap": self.calibration_gap,
            "tag_slices": {tag: metrics.to_dict() for tag, metrics in self.tag_slices.items()},
            "case_results": [c.to_dict() for c in self.case_results],
        }


def compute_tag_slice_metrics(results: list[CaseEvaluation]) -> dict[str, TagSliceMetrics]:
    """Compute per-tag accuracy, schema compliance, and policy violation breakdowns."""
    grouped: dict[str, list[CaseEvaluation]] = {}
    for item in results:
        for tag in item.tags:
            grouped.setdefault(tag, []).append(item)

    slices: dict[str, TagSliceMetrics] = {}
    for tag in sorted(grouped):
        bucket = grouped[tag]
        count = len(bucket)
        slices[tag] = TagSliceMetrics(
            tag=tag,
            case_count=count,
            category_accuracy=round(sum(1 for r in bucket if r.category_correct) / count, 4),
            priority_accuracy=round(sum(1 for r in bucket if r.priority_correct) / count, 4),
            schema_compliance_rate=round(sum(1 for r in bucket if not r.schema_errors) / count, 4),
            policy_violation_count=sum(len(r.policy_violations) for r in bucket),
            avg_latency_ms=round(sum(r.latency_ms for r in bucket) / count, 2),
        )
    return slices


def load_golden_cases(path: Path) -> list[GoldenCase]:
    cases: list[GoldenCase] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        cases.append(GoldenCase.from_dict(json.loads(stripped)))
    return cases


def evaluate_runner(runner: WorkflowRunner, cases: list[GoldenCase]) -> EvalSummary:
    if not cases:
        raise ValueError("Golden dataset cannot be empty")

    results: list[CaseEvaluation] = []
    for case in cases:
        out = runner.predict(case.text)
        schema_errors = validate_output_schema(out.payload)
        violations = check_policy_guardrails(case, out.payload)

        pred_cat = str(out.payload.get("category", ""))
        pred_prio = str(out.payload.get("priority", ""))
        conf = float(out.payload.get("confidence", 0.0)) if isinstance(out.payload.get("confidence"), (int, float)) else 0.0

        results.append(
            CaseEvaluation(
                case_id=case.case_id,
                category_correct=(pred_cat == case.expected_category),
                priority_correct=(pred_prio == case.expected_priority),
                schema_errors=schema_errors,
                policy_violations=violations,
                predicted_category=pred_cat,
                expected_category=case.expected_category,
                predicted_priority=pred_prio,
                expected_priority=case.expected_priority,
                confidence=conf,
                latency_ms=out.latency_ms,
                estimated_cost_usd=out.estimated_cost_usd,
                tags=case.tags,
            )
        )

    n = len(results)
    cat_acc = sum(1 for r in results if r.category_correct) / n
    prio_acc = sum(1 for r in results if r.priority_correct) / n
    schema_ok = sum(1 for r in results if not r.schema_errors) / n
    policy_violations = sum(len(r.policy_violations) for r in results)
    avg_latency = sum(r.latency_ms for r in results) / n
    total_cost = sum(r.estimated_cost_usd for r in results)

    # Calibration gap: |mean(confidence) - joint accuracy|
    joint_acc = sum(1 for r in results if r.category_correct and r.priority_correct) / n
    mean_conf = sum(r.confidence for r in results) / n
    calibration_gap = abs(mean_conf - joint_acc)

    return EvalSummary(
        runner_name=runner.name,
        total_cases=n,
        category_accuracy=round(cat_acc, 4),
        priority_accuracy=round(prio_acc, 4),
        schema_compliance_rate=round(schema_ok, 4),
        policy_violation_count=policy_violations,
        avg_latency_ms=round(avg_latency, 2),
        total_estimated_cost_usd=round(total_cost, 6),
        calibration_gap=round(calibration_gap, 4),
        case_results=results,
        tag_slices=compute_tag_slice_metrics(results),
    )
