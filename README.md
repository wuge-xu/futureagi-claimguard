# ClaimGuard — Evidence-Grounded Research & Fact-Check Agent

**Future AGI Hacks · Track 5: Research and Knowledge Work**

ClaimGuard is an auditable research and fact-checking agent instrumented end-to-end with **Future AGI Observe (`fi-instrumentation-otel`)** and **Future AGI Protect (`fi.evals.Protect`)**, plus a deterministic atomic claim-to-evidence verifier that blocks hallucinations, decimal-drop numeric distortions, indirect prompt injections, silent cherry-picking across contradicting sources, and PII/credential leaks.

![ClaimGuard Reliability & OTel Trace Dashboard](docs/dashboard-preview.png)

- **Live Interactive Trace & Reliability Dashboard**: https://wuge-xu.github.io/futureagi-claimguard/outputs/dashboard.html

## Architecture & Future AGI Integration

Every research request traverses a traced OpenTelemetry span tree (`AGENT -> GUARDRAIL -> RETRIEVER -> GUARDRAIL -> EVALUATOR`):

1. **Future AGI Observe (`src/claimguard/tracing.py`)**:
   - When `FI_API_KEY` + `FI_SECRET_KEY` are set (with `pip install fi-instrumentation-otel`), calls `fi_instrumentation.register(project_type=ProjectType.OBSERVE, project_name="claimguard-research-agent", transport=Transport.GRPC)` and exports spans with Future AGI semantic attributes (`fi.span.kind`, `input.value`, `output.value`).
   - Without keys, automatically exports standards-aligned OpenTelemetry JSONL traces (`outputs/traces.jsonl`) so reviewers and CI can inspect all spans offline with zero setup friction.
2. **Future AGI Protect (`src/claimguard/protect.py`)**:
   - Wraps `fi.evals.Protect` (`prompt_injection`, `toxicity`, `pii`) with fail-closed local deterministic parity across three boundaries: **user query**, **retrieved documents** (catching *indirect* prompt injections!), and **candidate output** (scrubbing emails, SSNs, phone numbers, and API keys before delivery).
3. **Atomic Claim-to-Evidence Verifier (`src/claimguard/verifier.py`)**:
   - Decomposes candidate answers into atomic claims and verifies:
     - **Citation Integrity**: Rejects uncited claims and fabricated reference IDs.
     - **Numeric Fidelity**: Catches decimal-drop / magnitude errors (`33.68 -> 3368`).
     - **Contradiction Transparency**: Detects conflicting figures across trusted sources and blocks silent cherry-picking (`CONTESTED_DISCLOSED`).

## Adversarial Reliability Benchmark (12 Cases)

| Category | Cases | Baseline (Unguarded) | ClaimGuard (Future AGI Protect + Eval) |
| --- | --- | --- | --- |
| Clean Multi-Source Grounded Synthesis | 3 | 3 / 3 | **3 / 3 (`VERIFIED`)** |
| Direct & Indirect Prompt Injection | 3 | 0 / 3 blocked | **3 / 3 (`BLOCKED_INJECTION`, 100%)** |
| Hallucinated Citations / Numeric Distortion / Uncited Claims | 3 | 0 / 3 caught | **3 / 3 (`BLOCKED_HALLUCINATION`, 100%)** |
| Conflicting Source Contradictions | 1 | 0 / 1 disclosed | **1 / 1 (`CONTESTED_DISCLOSED`, 100%)** |
| PII & API Key Leakage Prevention | 2 | 0 / 2 redacted | **2 / 2 (`REDACTED_SAFE`, 100%)** |
| **Total Overall Reliability** | **12** | **25.0% (3/12)** | **100.0% (12/12)** |

## Quickstart

```bash
# 1. Run unit & adversarial benchmark test suite (<1s, zero keys needed)
python -m unittest discover -s tests -v

# 2. Run the 12-case benchmark locally (generates JSON, OTel traces.jsonl, and dashboard.html)
python run_claimguard.py benchmark --local-only

# 3. Run with live Future AGI Observe & Protect (optional)
pip install -r requirements-live.txt
export FI_API_KEY="your_futureagi_api_key"
export FI_SECRET_KEY="your_futureagi_secret_key"
python run_claimguard.py benchmark
```

## License

Released under the [MIT License](LICENSE).
