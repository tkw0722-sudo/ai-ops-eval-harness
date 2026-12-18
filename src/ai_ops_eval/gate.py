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


@dataclass(frozen=True)
class ReleaseGateDecision:
    passed: bool
    baseline_runner: str
    candidate_runner: str
    category_accuracy_delta: float
    priority_accuracy_delta: float
    blocking_reasons: list[str]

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

    return ReleaseGateDecision(
        passed=(len(reasons) == 0),
        baseline_runner=baseline.runner_name,
        candidate_runner=candidate.runner_name,
        category_accuracy_delta=cat_delta,
        priority_accuracy_delta=prio_delta,
        blocking_reasons=reasons,
    )
