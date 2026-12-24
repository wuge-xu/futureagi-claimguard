"""ClaimGuard — Evidence-grounded Research Agent with Future AGI Observe & Protect."""

from .agent import AgentRunResult, ClaimGuardAgent
from .protect import FutureAGIProtector, ProtectDecision
from .tracing import ClaimGuardTracer
from .verifier import ClaimAudit, EvidenceDoc, audit_claims

__all__ = [
    "AgentRunResult",
    "ClaimAudit",
    "ClaimGuardAgent",
    "ClaimGuardTracer",
    "EvidenceDoc",
    "FutureAGIProtector",
    "ProtectDecision",
    "audit_claims",
]
