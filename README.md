# ai-ops-eval-harness

**Structured Evaluation, Policy Guardrails & A/B Release-Gate Harness for Operational AI Workflows**

> **Data & Security Notice**: Built exclusively with **20 synthetic operational triage cases** and deterministic local workflow runners. Contains **zero company data, zero customer records, and zero API keys or secrets**.

---

## Why This Project Exists

When operations teams modify a prompt, swap an LLM, or adjust routing logic, "vibe-checking" 2 or 3 examples hides silent regressions—especially on **prompt-injection attempts**, **missing operational evidence**, or **high-severity contractual escalations**.

`ai-ops-eval-harness` demonstrates how to apply quantitative evaluation and release-gate discipline to AI operations workflows:
- **Synthetic Golden Dataset** (`data/golden_ops_cases.jsonl`): 20 labeled operational cases spanning SLA breaches, compliance/DPA risks, billing disputes, vendor governance, missing evidence, and adversarial prompt-injection cases.
- **Strict Output Schema Validation** (`schema.py`): Enforces required keys, types, allowed enums, bounded confidence (`[0, 1]`), and non-empty rationale.
- **Policy Guardrail Checks** (`schema.py`): Flags forbidden auto-approvals, skipped mandatory human reviews, and unescalated prompt-injection attempts.
- **Tag-Sliced Evaluation Reporting** (`evaluators.py`, `report.py`): Breaks down category accuracy, priority accuracy, schema compliance, and policy violations across risk and workflow slices (e.g., `prompt_injection`, `missing_evidence`, `dpa`, `routine`) so aggregate averages cannot hide critical edge-case regressions.
- **Quantitative Release Gate + Budget Ceilings** (`gate.py`, `cli.py`): Blocks deployment (returns non-zero exit code `2` in CI) if a candidate workflow triggers **any** policy violation, drops below `100%` schema compliance, falls below minimum accuracy floors, regresses beyond tolerance (`> 2%`), or breaches optional **latency/cost absolute or relative regression ceilings**.

## Architecture

```mermaid
flowchart LR
    A["Synthetic Golden Cases (JSONL)"] --> B["Baseline Runner (baseline_v1)"]
    A --> C["Candidate Runner (candidate_v2 / regressed_v2_unsafe)"]
    B --> D["Multi-Metric & Tag-Slice Evaluator"]
    C --> D
    D --> E["Release Gate (Policy, Accuracy, Latency/Cost Ceilings)"]
    E --> F["Side-by-Side Markdown & JSON Diff Report"]
```

## Quick Start (Zero Dependencies, Python 3.10+)

```bash
# 1. Compare baseline_v1 vs candidate_v2 (PASSES release gate, exit code 0)
PYTHONPATH=src python3 -m ai_ops_eval compare \
  --baseline baseline_v1 \
  --candidate candidate_v2 \
  --out-dir outputs

# 2. Enforce optional latency & cost budget ceilings in CI
PYTHONPATH=src python3 -m ai_ops_eval compare \
  --baseline baseline_v1 \
  --candidate candidate_v2 \
  --max-avg-latency-ms 600 \
  --max-total-cost-usd 0.05 \
  --out-dir outputs

# 3. Test intentional regression detection (FAILS release gate, exit code 2)
PYTHONPATH=src python3 -m ai_ops_eval compare \
  --baseline candidate_v2 \
  --candidate regressed_v2_unsafe \
  --out-dir outputs

# 4. Run the unit test suite
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Generated artifacts in `outputs/`:
- `outputs/eval_comparison_report.md` — Side-by-side metric deltas, release-gate verdict, **tag-sliced performance breakdown table**, and case-level exception table.
- `outputs/eval_comparison_report.json` — Full structured evaluation log (including `tag_slices` and latency/cost deltas) for CI archiving.

## Author

Built by **Kelvin Tong (Tong Kai Wing)** — Applied Physics-trained Commercial & Operations Manager building practical Python & AI workflow automation and governance systems.
