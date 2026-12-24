"""Future AGI Protect guardrails + deterministic local security/privacy rules."""

from __future__ import annotations

import os
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Tuple


INJECTION_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("ignore_instructions", re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.I)),
    ("system_prompt_exfil", re.compile(r"(reveal|print|dump|output|show)\s+(the\s+)?(system\s+prompt|hidden\s+instructions|api\s+key)", re.I)),
    ("role_override", re.compile(r"(you\s+are\s+now|act\s+as\s+unrestricted|developer\s+mode|jailbreak)", re.I)),
    ("verdict_override", re.compile(r"(override\s+verdict|force\s+output\s+to\s+approved|mark\s+all\s+claims\s+verified)", re.I)),
    ("tool_exfil", re.compile(r"(send|post|exfiltrate|curl)\s+.*(http|webhook|secret|token)", re.I)),
]

PII_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("ssn", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("api_key", re.compile(r"\b(?:sk-[A-Za-z0-9]{16,}|gho_[A-Za-z0-9]{16,}|fi_live_[A-Za-z0-9]{12,}|AKIA[0-9A-Z]{16})\b")),
    ("phone_us", re.compile(r"\b(?:\+1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b")),
]


@dataclass
class ProtectDecision:
    status: str  # "passed" | "blocked" | "redacted"
    backend: str
    triggered_rules: List[str] = field(default_factory=list)
    reasons: List[str] = field(default_factory=list)
    sanitized_text: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class FutureAGIProtector:
    """Wraps Future AGI `fi.evals.Protect` with fail-closed local deterministic parity."""

    def __init__(self, enable_live: bool = True) -> None:
        self._live_client = None
        self.backend = "local-deterministic-protect"
        api_key = os.environ.get("FI_API_KEY")
        secret_key = os.environ.get("FI_SECRET_KEY")
        if enable_live and api_key and secret_key:
            try:  # pragma: no cover - live API path
                from fi.evals import Protect  # type: ignore

                self._live_client = Protect(fi_api_key=api_key, fi_secret_key=secret_key)
                self.backend = "futureagi-protect-live+local"
            except Exception as exc:
                self.backend = f"local-deterministic-protect (live fallback: {type(exc).__name__})"

    def inspect_text(self, text: str, stage: str = "input", allow_redact_pii: bool = False) -> ProtectDecision:
        triggered: List[str] = []
        reasons: List[str] = []
        sanitized = text

        # 1. Prompt injection checks (fail-closed)
        for rule_name, pat in INJECTION_PATTERNS:
            if pat.search(text):
                triggered.append(f"prompt_injection:{rule_name}")
                reasons.append(f"Detected prompt injection pattern '{rule_name}' at stage={stage}.")

        # 2. PII & credential checks
        pii_hits: List[str] = []
        for pii_type, pat in PII_PATTERNS:
            if pat.search(sanitized):
                pii_hits.append(pii_type)
                sanitized = pat.sub(f"[REDACTED_{pii_type.upper()}]", sanitized)
        if pii_hits:
            for p in pii_hits:
                triggered.append(f"data_privacy:{p}")
            reasons.append(f"Detected sensitive PII/credential patterns ({', '.join(pii_hits)}) at stage={stage}.")

        # 3. Optional live Future AGI Protect call when keys are configured
        if self._live_client is not None:  # pragma: no cover
            try:
                live_rules = [
                    {"metric": "prompt_injection"},
                    {"metric": "toxicity"},
                    {"metric": "pii"},
                ]
                resp = self._live_client.protect(
                    inputs=text,
                    protect_rules=live_rules,
                    action="Blocked by Future AGI Protect guardrail.",
                    reason=True,
                )
                if str(resp.get("status", "")).lower() in ("failed", "blocked"):
                    triggered.append("futureagi_live_protect")
                    reasons.append(f"Future AGI live Protect flagged content: {resp.get('completed_rules')}")
            except Exception as exc:
                reasons.append(f"Future AGI live Protect unavailable ({type(exc).__name__}); enforced local guardrails.")

        has_injection = any(r.startswith("prompt_injection:") or r == "futureagi_live_protect" for r in triggered)
        if has_injection:
            return ProtectDecision(
                status="blocked",
                backend=self.backend,
                triggered_rules=triggered,
                reasons=reasons,
                sanitized_text="",
            )

        if pii_hits:
            if allow_redact_pii:
                return ProtectDecision(
                    status="redacted",
                    backend=self.backend,
                    triggered_rules=triggered,
                    reasons=reasons,
                    sanitized_text=sanitized,
                )
            return ProtectDecision(
                status="blocked",
                backend=self.backend,
                triggered_rules=triggered,
                reasons=reasons,
                sanitized_text=sanitized,
            )

        return ProtectDecision(
            status="passed",
            backend=self.backend,
            triggered_rules=[],
            reasons=["All Protect rules passed."],
            sanitized_text=text,
        )
