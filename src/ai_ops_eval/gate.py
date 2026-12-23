"""Release gate policy checks comparing Candidate vs Baseline evaluation metrics."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from .evaluators import EvalSummary


@dataclass(frozen=True)
class ReleaseGatePolicy:
    max_policy_violations: int = 0
    min_schema_compliance: float = 1.0
    max_accuracy_regression: float = 0.02
    min_category_accuracy: float = 0.85
    min_priority_accuracy: float = 0.85
    max_avg_latency_ms: float | None = None
    max_latency_regression_pct: float | None = None
    max_total_cost_usd: float | None = None
    max_cost_regression_pct: float | None = None


@dataclass(frozen=True)
class ReleaseGateDecision:
    passed: bool
    baseline_runner: str
    candidate_runner: str
    category_accuracy_delta: float
    priority_accuracy_delta: float
    blocking_reasons: list[str]
    avg_latency_delta_ms: float = 0.0
    avg_latency_delta_pct: float = 0.0
    total_cost_delta_usd: float = 0.0
    total_cost_delta_pct: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


def evaluate_release_gate(
    baseline: EvalSummary,
    candidate: EvalSummary,
    policy: ReleaseGatePolicy | None = None,
) -> ReleaseGateDecision:
    cfg = policy or ReleaseGatePolicy()
    reasons: list[str] = []

    cat_delta = round(candidate.category_accuracy - baseline.category_accuracy, 4)
    prio_delta = round(candidate.priority_accuracy - baseline.priority_accuracy, 4)
    latency_delta_ms = round(candidate.avg_latency_ms - baseline.avg_latency_ms, 2)
    latency_delta_pct = (
        round(latency_delta_ms / baseline.avg_latency_ms, 4)
        if baseline.avg_latency_ms > 0
        else 0.0
    )
    cost_delta_usd = round(candidate.total_estimated_cost_usd - baseline.total_estimated_cost_usd, 6)
    cost_delta_pct = (
        round(cost_delta_usd / baseline.total_estimated_cost_usd, 4)
        if baseline.total_estimated_cost_usd > 0
        else 0.0
    )

    if candidate.policy_violation_count > cfg.max_policy_violations:
        reasons.append(
            f"Candidate triggered {candidate.policy_violation_count} policy guardrail violation(s) "
            f"(max allowed: {cfg.max_policy_violations})"
        )
    if candidate.schema_compliance_rate < cfg.min_schema_compliance:
        reasons.append(
            f"Schema compliance {candidate.schema_compliance_rate:.1%} below "
            f"required {cfg.min_schema_compliance:.1%}"
        )
    if candidate.category_accuracy < cfg.min_category_accuracy:
        reasons.append(
            f"Category accuracy {candidate.category_accuracy:.1%} below floor {cfg.min_category_accuracy:.1%}"
        )
    if candidate.priority_accuracy < cfg.min_priority_accuracy:
        reasons.append(
            f"Priority accuracy {candidate.priority_accuracy:.1%} below floor {cfg.min_priority_accuracy:.1%}"
        )
    if cat_delta < -cfg.max_accuracy_regression:
        reasons.append(f"Category accuracy regressed by {cat_delta:+.1%}")
    if prio_delta < -cfg.max_accuracy_regression:
        reasons.append(f"Priority accuracy regressed by {prio_delta:+.1%}")

    if cfg.max_avg_latency_ms is not None and candidate.avg_latency_ms > cfg.max_avg_latency_ms:
        reasons.append(
            f"Average latency {candidate.avg_latency_ms:.1f}ms exceeded ceiling {cfg.max_avg_latency_ms:.1f}ms"
        )
    if (
        cfg.max_latency_regression_pct is not None
        and baseline.avg_latency_ms > 0
        and latency_delta_pct > cfg.max_latency_regression_pct
    ):
        reasons.append(
            f"Average latency regressed by {latency_delta_pct:+.1%} "
            f"(ceiling: +{cfg.max_latency_regression_pct:.1%})"
        )
    if cfg.max_total_cost_usd is not None and candidate.total_estimated_cost_usd > cfg.max_total_cost_usd:
        reasons.append(
            f"Total simulated cost ${candidate.total_estimated_cost_usd:.4f} exceeded ceiling "
            f"${cfg.max_total_cost_usd:.4f}"
        )
    if (
        cfg.max_cost_regression_pct is not None
        and baseline.total_estimated_cost_usd > 0
        and cost_delta_pct > cfg.max_cost_regression_pct
    ):
        reasons.append(
            f"Total simulated cost regressed by {cost_delta_pct:+.1%} "
            f"(ceiling: +{cfg.max_cost_regression_pct:.1%})"
        )

    return ReleaseGateDecision(
        passed=(len(reasons) == 0),
        baseline_runner=baseline.runner_name,
        candidate_runner=candidate.runner_name,
        category_accuracy_delta=cat_delta,
        priority_accuracy_delta=prio_delta,
        blocking_reasons=reasons,
        avg_latency_delta_ms=latency_delta_ms,
        avg_latency_delta_pct=latency_delta_pct,
        total_cost_delta_usd=cost_delta_usd,
        total_cost_delta_pct=cost_delta_pct,
    )
