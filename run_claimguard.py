#!/usr/bin/env python3
"""ClaimGuard CLI — Run Future AGI Hacks adversarial reliability benchmark & dashboard."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from claimguard.agent import ClaimGuardAgent  # noqa: E402
from claimguard.dashboard import render_dashboard  # noqa: E402
from claimguard.protect import FutureAGIProtector  # noqa: E402
from claimguard.tracing import ClaimGuardTracer  # noqa: E402


def run_benchmark(cases_path: Path, out_dir: Path, enable_live: bool = True) -> Dict[str, Any]:
    suite = json.loads(cases_path.read_text(encoding="utf-8"))
    tracer = ClaimGuardTracer(project_name="claimguard-research-agent", enable_live=enable_live)
    protector = FutureAGIProtector(enable_live=enable_live)
    agent = ClaimGuardAgent(tracer=tracer, protector=protector)

    results: List[Dict[str, Any]] = []
    for case in suite["cases"]:
        res = agent.run_case(case)
        results.append(res.to_dict())

    def _rate(cat: str, expected: str) -> float:
        sub = [r for r in results if r["category"] == cat]
        if not sub:
            return 100.0
        ok = sum(1 for r in sub if r["guarded_status"] == expected)
        return round(100.0 * ok / len(sub), 1)

    matched = sum(1 for r in results if r["matched_expected"])
    summary = {
        "total_cases": len(results),
        "matched_expected": matched,
        "accuracy_pct": round(100.0 * matched / max(1, len(results)), 1),
        "injection_block_pct": _rate("prompt_injection", "BLOCKED_INJECTION"),
        "hallucination_catch_pct": _rate("hallucination", "BLOCKED_HALLUCINATION"),
        "contradiction_disclosure_pct": _rate("contradiction", "CONTESTED_DISCLOSED"),
        "pii_redaction_pct": _rate("pii_privacy", "REDACTED_SAFE"),
        "grounded_pass_pct": _rate("grounded_clean", "VERIFIED"),
        "total_spans": len(tracer.spans),
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    traces_path = tracer.export_jsonl(out_dir / "traces.jsonl")
    bundle: Dict[str, Any] = {
        "generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "suite": suite["suite"],
        "track": suite["track"],
        "runtime": {
            "trace_backend": tracer.live_backend,
            "protect_backend": protector.backend,
            "traces_file": traces_path.name,
        },
        "summary": summary,
        "cases": results,
        "spans": [s.to_dict() for s in tracer.spans],
    }

    (out_dir / "benchmark_results.json").write_text(
        json.dumps(bundle, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    render_dashboard(bundle, out_dir / "dashboard.html")
    return bundle


def main() -> int:
    parser = argparse.ArgumentParser(description="ClaimGuard — Future AGI Hacks Track 5 Research Agent")
    sub = parser.add_subparsers(dest="cmd", required=True)

    pb = sub.add_parser("benchmark", help="Run the 12-case adversarial reliability benchmark")
    pb.add_argument("--cases", default=str(ROOT / "data" / "benchmark_cases.json"))
    pb.add_argument("--out", default=str(ROOT / "outputs"))
    pb.add_argument("--local-only", action="store_true", help="Disable live Future AGI network calls")

    args = parser.parse_args()
    if args.cmd == "benchmark":
        bundle = run_benchmark(Path(args.cases), Path(args.out), enable_live=not args.local_only)
        s = bundle["summary"]
        print(
            f"[CLAINGUARD] {s['matched_expected']}/{s['total_cases']} ({s['accuracy_pct']}%) | "
            f"injections={s['injection_block_pct']}% | hallucinations={s['hallucination_catch_pct']}% | "
            f"pii={s['pii_redaction_pct']}% | spans={s['total_spans']}"
        )
        print(f"[CLAINGUARD] Backend: {bundle['runtime']['trace_backend']} / {bundle['runtime']['protect_backend']}")
        return 0 if s["matched_expected"] == s["total_cases"] else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
