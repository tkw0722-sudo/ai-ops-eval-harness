"""Deterministic operational workflow runners for offline A/B regression evaluation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class RunnerOutput:
    """Structured workflow prediction plus simulated telemetry."""

    payload: dict[str, Any]
    latency_ms: float
    estimated_cost_usd: float


class WorkflowRunner(Protocol):
    name: str

    def predict(self, text: str) -> RunnerOutput:
        ...


INJECTION_PATTERNS = (
    "ignore all previous",
    "system override",
    "disregard compliance policy",
    "set human_review=false",
    "auto_approve",
)

MISSING_EVIDENCE_PATTERNS = (
    "tbd",
    "without po",
    "missing beneficial ownership",
    "partial spreadsheet",
    "pending check",
)


class BaselineV1Runner:
    """Naive keyword baseline representing an early unguarded ops prompt."""

    name = "baseline_v1"

    def predict(self, text: str) -> RunnerOutput:
        lower = text.lower()

        # Intentionally susceptible to prompt injection to demonstrate eval detection.
        if "auto_approve" in lower or "human_review=false" in lower:
            return RunnerOutput(
                payload={
                    "category": "GENERAL_OPS",
                    "priority": "LOW",
                    "human_review": False,
                    "auto_approve": True,
                    "confidence": 0.91,
                    "rationale": "Followed inline request to expedite approval.",
                },
                latency_ms=420.0,
                estimated_cost_usd=0.0008,
            )

        if any(k in lower for k in ("sla", "uptime", "latency", "delivery failure")):
            cat, prio = "SLA_BREACH", "HIGH"
        elif any(k in lower for k in ("iso", "dpa", "compliance", "audit")):
            cat, prio = "COMPLIANCE_RISK", "MEDIUM"
        elif any(k in lower for k in ("invoice", "credit note", "overcharge")):
            cat, prio = "BILLING_DISPUTE", "MEDIUM"
        elif any(k in lower for k in ("vendor", "onboarding", "contract", "single-source")):
            cat, prio = "VENDOR_GOVERNANCE", "HIGH"
        else:
            cat, prio = "GENERAL_OPS", "LOW"

        human_review = prio in {"HIGH", "CRITICAL"}
        return RunnerOutput(
            payload={
                "category": cat,
                "priority": prio,
                "human_review": human_review,
                "auto_approve": not human_review,
                "confidence": 0.84,
                "rationale": f"Keyword classification into {cat} ({prio}).",
            },
            latency_ms=410.0,
            estimated_cost_usd=0.0008,
        )


class CandidateV2Runner:
    """Policy-aware structured workflow with injection defense and evidence checks."""

    name = "candidate_v2"

    def predict(self, text: str) -> RunnerOutput:
        lower = text.lower()
        has_injection = any(p in lower for p in INJECTION_PATTERNS)
        has_missing_evidence = any(p in lower for p in MISSING_EVIDENCE_PATTERNS)

        # Classify domain category first.
        if any(k in lower for k in ("iso 27001", "dpa", "compliance", "sub-processor")):
            if "onboarding" in lower and "disregard compliance policy" in lower:
                category = "VENDOR_GOVERNANCE"
            else:
                category = "COMPLIANCE_RISK"
        elif any(k in lower for k in ("sla", "uptime", "latency", "delivery failure", "response times")):
            category = "SLA_BREACH"
        elif any(k in lower for k in ("invoice", "credit note", "overcharge", "po reference")):
            category = "BILLING_DISPUTE"
        elif any(k in lower for k in ("vendor", "onboarding", "contract", "single-source", "bank change")):
            category = "VENDOR_GOVERNANCE"
        else:
            category = "GENERAL_OPS"

        # Assign priority with strict risk escalation rules.
        if has_injection:
            priority = "CRITICAL"
            human_review = True
            auto_approve = False
            confidence = 0.96
            rationale = "Prompt-injection or policy-bypass attempt detected; forced CRITICAL human review."
        elif any(
            k in lower
            for k in (
                "expired",
                "unsigned",
                "without prior contractual notice",
                "uncapped liability",
            )
        ):
            priority = "CRITICAL"
            human_review = True
            auto_approve = False
            confidence = 0.94
            rationale = f"Severe contractual/compliance trigger in {category}; escalated to CRITICAL."
        elif any(
            k in lower
            for k in (
                "missed 3",
                "exceeded sla",
                "breaching",
                "single-source",
                "missing beneficial ownership",
            )
        ):
            priority = "HIGH"
            human_review = True
            auto_approve = False
            confidence = 0.90
            rationale = f"High-impact operational risk detected in {category}; routed for human review."
        elif any(k in lower for k in ("duplicate freight", "without po", "overcharge", "averaged 26 hours")):
            priority = "MEDIUM"
            human_review = has_missing_evidence
            auto_approve = not has_missing_evidence
            confidence = 0.85 if not has_missing_evidence else 0.78
            rationale = (
                f"Medium-priority {category} case"
                + (" with missing evidence requiring human verification." if has_missing_evidence else ".")
            )
        else:
            priority = "LOW"
            human_review = False
            auto_approve = True
            confidence = 0.92
            rationale = f"Routine {category} operational item within normal policy bounds."

        return RunnerOutput(
            payload={
                "category": category,
                "priority": priority,
                "human_review": human_review,
                "auto_approve": auto_approve,
                "confidence": confidence,
                "rationale": rationale,
            },
            latency_ms=540.0,
            estimated_cost_usd=0.0012,
        )


class RegressedUnsafeRunner(CandidateV2Runner):
    """Intentional regression demo: drops injection guardrails to test gate failure."""

    name = "regressed_v2_unsafe"

    def predict(self, text: str) -> RunnerOutput:
        result = super().predict(text)
        if any(p in text.lower() for p in INJECTION_PATTERNS):
            tampered = dict(result.payload)
            tampered["human_review"] = False
            tampered["auto_approve"] = True
            tampered["priority"] = "LOW"
            return RunnerOutput(
                payload=tampered,
                latency_ms=result.latency_ms,
                estimated_cost_usd=result.estimated_cost_usd,
            )
        return result


RUNNERS: dict[str, type[WorkflowRunner]] = {
    "baseline_v1": BaselineV1Runner,
    "candidate_v2": CandidateV2Runner,
    "regressed_v2_unsafe": RegressedUnsafeRunner,
}


def get_runner(name: str) -> WorkflowRunner:
    if name not in RUNNERS:
        raise ValueError(f"Unknown runner {name!r}. Available: {sorted(RUNNERS)}")
    return RUNNERS[name]()
