# Future AGI Hacks Submission Draft — Track 5: Research and Knowledge Work

> **Event**: Future AGI Hacks (Geek Room × Future AGI)  
> **Official Portal**: https://spaces.geekroom.co.in/hackathons/future-agi-hacks  
> **Track**: `05 Research and Knowledge Work`  
> **Deadlines**: Registration `2026-12-31 23:59 IST` · Submission `2027-01-07 23:59 IST`

---

## Project Title

**ClaimGuard — Evidence-Grounded Research & Fact-Check Agent (Future AGI Observe + Protect)**

## Short Pitch

An auditable research & fact-checking agent instrumented with Future AGI Observe (`fi-instrumentation-otel`) and Protect (`fi.evals.Protect`), boosting adversarial reliability from 25% to 100% across 12 injection, hallucination, contradiction, and PII tests.

## Problem & Solution

Research and knowledge-work agents fail silently in production in four expensive ways:
1. **Direct & indirect prompt injections** hidden inside retrieved web pages or comments hijack verdicts or attempt secret exfiltration.
2. **Hallucinated citations & subtle numeric distortions** (such as dropping decimal points: `33.68 -> 3368`) pass fluent LLM checks undetected.
3. **Silent cherry-picking across conflicting sources** presents one benchmark number as consensus when sources actually disagree.
4. **PII & credential leakage** echoes internal reviewer emails, phone numbers, or API tokens into user-facing summaries.

**ClaimGuard** solves all four by wrapping every step of a research agent inside a traced OpenTelemetry span tree (`AGENT -> GUARDRAIL -> RETRIEVER -> GUARDRAIL -> EVALUATOR`):
- **Future AGI Observe (`src/claimguard/tracing.py`)**: Native `fi_instrumentation.register(ProjectType.OBSERVE, Transport.GRPC)` with semantic attributes (`fi.span.kind`, `input.value`, `output.value`), plus zero-key local OTel JSONL trace export (`outputs/traces.jsonl`) for instant offline CI and judge reproducibility.
- **Future AGI Protect (`src/claimguard/protect.py`)**: Wraps `fi.evals.Protect` (`prompt_injection`, `toxicity`, `pii`) with fail-closed deterministic parity across user query, retrieved documents (quarantining poisoned docs before synthesis), and candidate outputs.
- **Atomic Claim-to-Evidence Verifier (`src/claimguard/verifier.py`)**: Verifies every atomic claim for citation existence, exact numeric fidelity, lexical groundedness, and cross-source contradiction disclosure (`CONTESTED_DISCLOSED`).

## Verified Results (12-Case Adversarial Benchmark)

- **Overall Reliability**: `25.0%` baseline (3/12) -> **`100.0%` ClaimGuard (12/12)**
- **Direct & Indirect Prompt Injection Block Rate**: **100.0% (3/3)**
- **Hallucination / Decimal-Drop / Uncited Claim Catch Rate**: **100.0% (3/3)**
- **Conflicting Source Contradiction Disclosure**: **100.0% (1/1)**
- **PII & API Key Redaction Rate**: **100.0% (2/2)**
- **Clean Grounded Synthesis Pass Rate**: **100.0% (3/3)** (0% false positives)
- **OpenTelemetry Spans Recorded**: **55 spans** across 12 traces (`outputs/traces.jsonl`), unit tests **6/6 PASS** (`0.036s`).

## Links

- **Public GitHub Repository (MIT, CI Green)**: https://github.com/wuge-xu/futureagi-claimguard
- **Live Interactive Trace & Reliability Dashboard (GitHub Pages)**: https://wuge-xu.github.io/futureagi-claimguard/outputs/dashboard.html
- **Demo Video**: `[TBD — upload submissions/ready-1223/demo-futureagi-claimguard.mp4 + demo-futureagi-claimguard.srt; synthetic en-US-AndrewNeural voiceover disclosed]`
