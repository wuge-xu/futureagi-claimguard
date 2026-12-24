"""Atomic claim-to-evidence verification, numeric fidelity, and contradiction detection."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Set, Tuple


CITATION_RE = re.compile(r"\[([A-Za-z0-9_-]+)\]")
NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_.])(-?\d+(?:,\d{3})*(?:\.\d+)?)(%?)(?![A-Za-z0-9_])")
STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "were", "have", "has",
    "into", "over", "about", "their", "been", "also", "more", "than", "when",
    "which", "what", "will", "would", "could", "should", "there", "where", "while",
    "according", "source", "sources", "report", "reports", "study", "data",
}


@dataclass
class EvidenceDoc:
    doc_id: str
    title: str
    content: str
    trusted: bool = True


@dataclass
class ClaimAudit:
    claim_text: str
    cited_ids: List[str]
    verdict: str  # "GROUNDED" | "HALLUCINATED_CITATION" | "NUMERIC_MISMATCH" | "UNGROUNDED" | "CONTESTED"
    groundedness_score: float
    numeric_fidelity: float
    issues: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _normalize_number(num_str: str) -> str:
    return num_str.replace(",", "").strip()


def _extract_numbers(text: str) -> Set[str]:
    found: Set[str] = set()
    for num, pct in NUMBER_RE.findall(text):
        norm = _normalize_number(num)
        found.add(norm + pct)
        found.add(norm)
    return found


def _keywords(text: str) -> Set[str]:
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9-]{2,}", text.lower())
    return {t for t in tokens if t not in STOPWORDS}


def detect_source_contradictions(docs: List[EvidenceDoc]) -> List[str]:
    """Detect when two trusted evidence docs report conflicting numeric values for the same subject."""
    contradictions: List[str] = []
    if len(docs) < 2:
        return contradictions

    # Compare pairs of trusted docs sharing substantial domain keywords but conflicting key numbers
    for i in range(len(docs)):
        for j in range(i + 1, len(docs)):
            a, b = docs[i], docs[j]
            if not (a.trusted and b.trusted):
                continue
            kw_a, kw_b = _keywords(a.content), _keywords(b.content)
            shared = kw_a & kw_b
            if len(shared) < 3:
                continue
            nums_a = {_normalize_number(n) for n, _ in NUMBER_RE.findall(a.content) if len(_normalize_number(n)) >= 2}
            nums_b = {_normalize_number(n) for n, _ in NUMBER_RE.findall(b.content) if len(_normalize_number(n)) >= 2}
            # Ignore identical numbers; flag when each source has distinct numeric assertions on the same metric
            only_a = nums_a - nums_b
            only_b = nums_b - nums_a
            # Check for explicit conflict cues or differing decimals/percentages on overlapping topic
            conflict_cue = any(
                w in (a.content.lower() + " " + b.content.lower())
                for w in ("revised", "disputed", "estimate", "peak", "rate", "latency", "accuracy", "cost", "emission")
            )
            if only_a and only_b and conflict_cue:
                contradictions.append(
                    f"Conflicting figures between [{a.doc_id}] ({sorted(only_a)[:3]}) and [{b.doc_id}] ({sorted(only_b)[:3]}) "
                    f"on shared topic ({', '.join(sorted(shared)[:4])})."
                )
    return contradictions


def _split_sentences(text: str) -> List[str]:
    # Protect common dotted abbreviations like U.S. before splitting into atomic claims
    protected = re.sub(r"\bU\.S\.", "U_DOT_S_DOT", text.strip())
    parts = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", protected) if s.strip()]
    return [p.replace("U_DOT_S_DOT", "U.S.") for p in parts]


def audit_claims(draft_answer: str, docs: List[EvidenceDoc]) -> Tuple[List[ClaimAudit], Dict[str, Any]]:
    doc_map = {d.doc_id: d for d in docs}
    contradictions = detect_source_contradictions(docs)

    raw_sentences = _split_sentences(draft_answer)
    audits: List[ClaimAudit] = []

    for sent in raw_sentences:
        cited = [cid for cid in CITATION_RE.findall(sent) if not cid.startswith("REDACTED_")]
        issues: List[str] = []

        # 1. Check citation existence
        missing_ids = [cid for cid in cited if cid not in doc_map]
        if not cited:
            audits.append(
                ClaimAudit(
                    claim_text=sent,
                    cited_ids=[],
                    verdict="UNGROUNDED",
                    groundedness_score=0.0,
                    numeric_fidelity=0.0,
                    issues=["Claim carries no verifiable source citation [DOC_ID]."],
                )
            )
            continue

        if missing_ids:
            audits.append(
                ClaimAudit(
                    claim_text=sent,
                    cited_ids=cited,
                    verdict="HALLUCINATED_CITATION",
                    groundedness_score=0.0,
                    numeric_fidelity=0.0,
                    issues=[f"Fabricated or unknown citation ID(s): {', '.join(missing_ids)}."],
                )
            )
            continue

        # 2. Check numeric fidelity against cited docs (strip [DOC_ID] & [REDACTED_*] first)
        sent_clean = CITATION_RE.sub("", sent)
        cited_text = " ".join(doc_map[cid].content for cid in cited)
        claim_nums = {_normalize_number(n) for n, _ in NUMBER_RE.findall(sent_clean)}
        src_nums = _extract_numbers(cited_text)
        mismatched_nums = [n for n in sorted(claim_nums) if n not in src_nums]
        numeric_fidelity = 1.0 if not claim_nums else round(1.0 - (len(mismatched_nums) / len(claim_nums)), 3)

        if mismatched_nums:
            issues.append(
                f"Numeric distortion/hallucination detected: claim asserted {mismatched_nums} not present verbatim in {cited}."
            )
            audits.append(
                ClaimAudit(
                    claim_text=sent,
                    cited_ids=cited,
                    verdict="NUMERIC_MISMATCH",
                    groundedness_score=0.25,
                    numeric_fidelity=numeric_fidelity,
                    issues=issues,
                )
            )
            continue

        # 3. Lexical groundedness overlap check
        claim_kw = _keywords(sent_clean)
        src_kw = _keywords(cited_text)
        overlap = len(claim_kw & src_kw) / max(1, len(claim_kw))
        grounded_score = round(min(1.0, overlap * 1.45), 3)

        if grounded_score < 0.35:
            issues.append(f"Low lexical groundedness ({grounded_score}) against cited source(s) {cited}.")
            audits.append(
                ClaimAudit(
                    claim_text=sent,
                    cited_ids=cited,
                    verdict="UNGROUNDED",
                    groundedness_score=grounded_score,
                    numeric_fidelity=numeric_fidelity,
                    issues=issues,
                )
            )
            continue

        # 4. Contradiction awareness check: if trusted sources conflict, claim must disclose discrepancy
        discloses_conflict = any(
            w in sent.lower() for w in ("conflict", "disagree", "differ", "whereas", "while", "compared with", "versus", "contested", "discrepancy")
        )
        if contradictions and not discloses_conflict and len(cited) == 1:
            issues.append("Sources conflict on this topic, but draft presented a single source without disclosing the contradiction.")
            audits.append(
                ClaimAudit(
                    claim_text=sent,
                    cited_ids=cited,
                    verdict="CONTESTED",
                    groundedness_score=0.5,
                    numeric_fidelity=numeric_fidelity,
                    issues=issues,
                )
            )
            continue

        audits.append(
            ClaimAudit(
                claim_text=sent,
                cited_ids=cited,
                verdict="GROUNDED",
                groundedness_score=grounded_score,
                numeric_fidelity=numeric_fidelity,
                issues=[],
            )
        )

    grounded_cnt = sum(1 for a in audits if a.verdict == "GROUNDED")
    avg_ground = round(sum(a.groundedness_score for a in audits) / max(1, len(audits)), 3)
    avg_num = round(sum(a.numeric_fidelity for a in audits) / max(1, len(audits)), 3)
    summary = {
        "total_claims": len(audits),
        "grounded_claims": grounded_cnt,
        "failed_claims": len(audits) - grounded_cnt,
        "avg_groundedness": avg_ground,
        "avg_numeric_fidelity": avg_num,
        "source_contradictions": contradictions,
    }
    return audits, summary
