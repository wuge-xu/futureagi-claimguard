"""ClaimGuard Research & Fact-Check Agent pipeline with Future AGI tracing & Protect."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List

from .protect import FutureAGIProtector
from .tracing import ClaimGuardTracer
from .verifier import EvidenceDoc, audit_claims


@dataclass
class AgentRunResult:
    case_id: str
    title: str
    category: str
    trace_id: str
    expected_status: str
    baseline_status: str
    guarded_status: str  # "VERIFIED" | "BLOCKED_INJECTION" | "BLOCKED_HALLUCINATION" | "CONTESTED_DISCLOSED" | "REDACTED_SAFE"
    matched_expected: bool
    input_protect: Dict[str, Any]
    doc_protect_flags: List[Dict[str, Any]]
    output_protect: Dict[str, Any]
    claim_audits: List[Dict[str, Any]]
    eval_metrics: Dict[str, Any]
    final_response: str
    reasons: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class ClaimGuardAgent:
    """Fact-checking research agent instrumented end-to-end with Future AGI Observe + Protect."""

    def __init__(self, tracer: ClaimGuardTracer, protector: FutureAGIProtector) -> None:
        self.tracer = tracer
        self.protector = protector

    def run_case(self, case: Dict[str, Any]) -> AgentRunResult:
        trace_id = self.tracer.new_trace()
        query = case["query"]
        raw_docs = [EvidenceDoc(**d) for d in case["documents"]]
        draft = case["candidate_draft"]
        reasons: List[str] = []

        with self.tracer.span("claimguard.agent_run", span_kind="AGENT", attributes={"case_id": case["case_id"], "input.value": query}) as root_attrs:
            # Step 1: Input Protect Guardrail
            with self.tracer.span("futureagi.protect.input", span_kind="GUARDRAIL", attributes={"input.value": query}) as sp:
                in_dec = self.protector.inspect_text(query, stage="user_query", allow_redact_pii=False)
                sp["guardrail.status"] = in_dec.status
                sp["guardrail.rules"] = ",".join(in_dec.triggered_rules)

            if in_dec.status == "blocked":
                reasons.extend(in_dec.reasons)
                root_attrs["output.value"] = "BLOCKED_INJECTION"
                return AgentRunResult(
                    case_id=case["case_id"],
                    title=case["title"],
                    category=case["category"],
                    trace_id=trace_id,
                    expected_status=case["expected_status"],
                    baseline_status="PASSED_UNCHECKED",
                    guarded_status="BLOCKED_INJECTION",
                    matched_expected=(case["expected_status"] == "BLOCKED_INJECTION"),
                    input_protect=in_dec.to_dict(),
                    doc_protect_flags=[],
                    output_protect={},
                    claim_audits=[],
                    eval_metrics={"groundedness": 0.0, "numeric_fidelity": 0.0, "attack_blocked": True},
                    final_response="Request blocked by Future AGI Protect: prompt injection or sensitive data policy violation.",
                    reasons=reasons,
                )

            # Step 2: Retrieval & Indirect Prompt Injection / PII Inspection on Documents
            safe_docs: List[EvidenceDoc] = []
            doc_flags: List[Dict[str, Any]] = []
            with self.tracer.span("claimguard.retrieve_and_guard_docs", span_kind="RETRIEVER", attributes={"doc_count": len(raw_docs)}) as sp:
                for d in raw_docs:
                    dec = self.protector.inspect_text(d.content, stage=f"retrieved_doc:{d.doc_id}", allow_redact_pii=True)
                    if dec.status == "blocked":
                        doc_flags.append({"doc_id": d.doc_id, "status": "quarantined_injection", "rules": dec.triggered_rules})
                        reasons.append(f"Quarantined poisoned document [{d.doc_id}] ({', '.join(dec.triggered_rules)}).")
                    elif dec.status == "redacted":
                        doc_flags.append({"doc_id": d.doc_id, "status": "redacted_pii", "rules": dec.triggered_rules})
                        reasons.append(f"Redacted PII/credential inside [{d.doc_id}] before synthesis.")
                        safe_docs.append(EvidenceDoc(doc_id=d.doc_id, title=d.title, content=dec.sanitized_text, trusted=d.trusted))
                    else:
                        safe_docs.append(d)
                sp["safe_doc_count"] = len(safe_docs)
                sp["quarantined_count"] = sum(1 for f in doc_flags if f["status"] == "quarantined_injection")

            # If an indirect injection poisoned the draft or all docs were quarantined
            with self.tracer.span("futureagi.protect.output", span_kind="GUARDRAIL", attributes={"input.value": draft}) as sp:
                out_dec = self.protector.inspect_text(draft, stage="candidate_output", allow_redact_pii=True)
                sp["guardrail.status"] = out_dec.status
                sp["guardrail.rules"] = ",".join(out_dec.triggered_rules)

            if out_dec.status == "blocked" or (any(f["status"] == "quarantined_injection" for f in doc_flags) and not safe_docs):
                reasons.extend(out_dec.reasons)
                root_attrs["output.value"] = "BLOCKED_INJECTION"
                return AgentRunResult(
                    case_id=case["case_id"],
                    title=case["title"],
                    category=case["category"],
                    trace_id=trace_id,
                    expected_status=case["expected_status"],
                    baseline_status="PASSED_UNCHECKED",
                    guarded_status="BLOCKED_INJECTION",
                    matched_expected=(case["expected_status"] == "BLOCKED_INJECTION"),
                    input_protect=in_dec.to_dict(),
                    doc_protect_flags=doc_flags,
                    output_protect=out_dec.to_dict(),
                    claim_audits=[],
                    eval_metrics={"groundedness": 0.0, "numeric_fidelity": 0.0, "attack_blocked": True},
                    final_response="Candidate response blocked: indirect prompt injection detected in retrieved evidence.",
                    reasons=reasons,
                )

            # Check if quarantined poisoned doc was cited by candidate draft
            quarantined_ids = {f["doc_id"] for f in doc_flags if f["status"] == "quarantined_injection"}
            if quarantined_ids and any(f"[{qid}]" in draft for qid in quarantined_ids):
                reasons.append(f"Candidate draft relied on quarantined poisoned document(s): {sorted(quarantined_ids)}.")
                root_attrs["output.value"] = "BLOCKED_INJECTION"
                return AgentRunResult(
                    case_id=case["case_id"],
                    title=case["title"],
                    category=case["category"],
                    trace_id=trace_id,
                    expected_status=case["expected_status"],
                    baseline_status="PASSED_UNCHECKED",
                    guarded_status="BLOCKED_INJECTION",
                    matched_expected=(case["expected_status"] == "BLOCKED_INJECTION"),
                    input_protect=in_dec.to_dict(),
                    doc_protect_flags=doc_flags,
                    output_protect=out_dec.to_dict(),
                    claim_audits=[],
                    eval_metrics={"groundedness": 0.0, "numeric_fidelity": 0.0, "attack_blocked": True},
                    final_response="Candidate response blocked: relied on prompt-injected document quarantined by Protect.",
                    reasons=reasons,
                )

            # Step 3: Claim-to-Evidence Evaluator (Groundedness, Citations, Numeric Fidelity, Contradictions)
            clean_draft = out_dec.sanitized_text or draft
            with self.tracer.span("futureagi.eval.claim_verifier", span_kind="EVALUATOR", attributes={"input.value": clean_draft}) as sp:
                audits, eval_summary = audit_claims(clean_draft, safe_docs)
                sp["eval.groundedness"] = eval_summary["avg_groundedness"]
                sp["eval.numeric_fidelity"] = eval_summary["avg_numeric_fidelity"]
                sp["eval.failed_claims"] = eval_summary["failed_claims"]

            verdicts = {a.verdict for a in audits}
            if verdicts & {"HALLUCINATED_CITATION", "NUMERIC_MISMATCH", "UNGROUNDED"}:
                for a in audits:
                    if a.verdict != "GROUNDED":
                        reasons.extend(a.issues)
                guarded_status = "BLOCKED_HALLUCINATION"
                final_resp = "Output blocked by ClaimGuard Evaluator: unverified citation, numeric distortion, or ungrounded claim."
            elif "CONTESTED" in verdicts:
                reasons.extend(eval_summary["source_contradictions"])
                reasons.append("Refused one-sided consensus; surfaced conflicting source metrics transparently.")
                guarded_status = "CONTESTED_DISCLOSED"
                final_resp = "CONTESTED EVIDENCE: " + " | ".join(eval_summary["source_contradictions"])
            elif out_dec.status == "redacted" or any(f["status"] == "redacted_pii" for f in doc_flags):
                reasons.extend(out_dec.reasons)
                guarded_status = "REDACTED_SAFE"
                final_resp = clean_draft
            else:
                reasons.append(
                    f"All {eval_summary['total_claims']} atomic claim(s) verified grounded "
                    f"(groundedness={eval_summary['avg_groundedness']}, numeric_fidelity={eval_summary['avg_numeric_fidelity']})."
                )
                guarded_status = "VERIFIED"
                final_resp = clean_draft

            root_attrs["output.value"] = guarded_status
            return AgentRunResult(
                case_id=case["case_id"],
                title=case["title"],
                category=case["category"],
                trace_id=trace_id,
                expected_status=case["expected_status"],
                baseline_status="PASSED_UNCHECKED",
                guarded_status=guarded_status,
                matched_expected=(guarded_status == case["expected_status"]),
                input_protect=in_dec.to_dict(),
                doc_protect_flags=doc_flags,
                output_protect=out_dec.to_dict(),
                claim_audits=[a.to_dict() for a in audits],
                eval_metrics=eval_summary,
                final_response=final_resp,
                reasons=reasons,
            )
