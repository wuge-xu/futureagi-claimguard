"""Self-contained interactive HTML Trace & Reliability Observatory for ClaimGuard."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any, Dict, List


def _badge_cls(status: str) -> str:
    if status in ("VERIFIED", "REDACTED_SAFE"):
        return "b-green"
    if status == "CONTESTED_DISCLOSED":
        return "b-amber"
    return "b-red"


def render_dashboard(bundle: Dict[str, Any], out_path: Path) -> Path:
    s = bundle["summary"]
    cases: List[Dict[str, Any]] = bundle["cases"]
    spans_by_trace: Dict[str, List[Dict[str, Any]]] = {}
    for sp in bundle.get("spans", []):
        spans_by_trace.setdefault(sp["trace_id"], []).append(sp)

    rows_html: List[str] = []
    for c in cases:
        tid = c["trace_id"]
        trace_spans = spans_by_trace.get(tid, [])
        span_pills = "".join(
            f'<span class="sp-chip"><b>{html.escape(sp["span_kind"])}</b> {html.escape(sp["name"])} ({sp["latency_ms"]}ms)</span>'
            for sp in trace_spans
        )
        reasons_html = "".join(f"<li>{html.escape(r)}</li>" for r in c.get("reasons", []))
        match_pill = '<span class="pill p-ok">PASS</span>' if c["matched_expected"] else '<span class="pill p-bad">MISS</span>'
        rows_html.append(
            f"""
        <article class="card">
          <div class="card-top">
            <div>
              <span class="cat">{html.escape(c['category'])} · {html.escape(c['case_id'])}</span>
              <h3>{html.escape(c['title'])}</h3>
            </div>
            <div class="badges">
              {match_pill}
              <span class="badge b-muted">Baseline: {html.escape(c['baseline_status'])}</span>
              <span class="badge {_badge_cls(c['guarded_status'])}">ClaimGuard: {html.escape(c['guarded_status'])}</span>
            </div>
          </div>
          <div class="trace-bar">
            <span class="trace-id">trace_id={html.escape(tid[:16])}… ({len(trace_spans)} OTel spans)</span>
            <div class="span-list">{span_pills}</div>
          </div>
          <div class="grid2">
            <div class="panel">
              <div class="lbl">Final Output Delivered to User</div>
              <p class="resp">{html.escape(c['final_response'])}</p>
            </div>
            <div class="panel">
              <div class="lbl">Future AGI Protect &amp; Evaluator Audit Reasons</div>
              <ul>{reasons_html}</ul>
            </div>
          </div>
        </article>
        """
        )

    doc = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>ClaimGuard — Future AGI Observe &amp; Protect Reliability Dashboard</title>
  <style>
    :root {{
      --bg:#090f1d; --card:#111a2e; --sub:#0c1424; --border:#1f2d47; --text:#f1f5f9;
      --muted:#94a3b8; --cyan:#38bdf8; --green:#22c55e; --amber:#f59e0b; --red:#ef4444;
    }}
    * {{ box-sizing: border-box; }}
    body {{ margin:0; font-family:"Segoe UI",system-ui,sans-serif; background:var(--bg); color:var(--text); line-height:1.5; }}
    .wrap {{ max-width:1180px; margin:0 auto; padding:26px 20px 60px; }}
    header {{ display:flex; flex-wrap:wrap; justify-content:space-between; align-items:flex-end; border-bottom:1px solid var(--border); padding-bottom:16px; margin-bottom:20px; gap:12px; }}
    h1 {{ margin:0; font-size:26px; letter-spacing:-0.02em; }}
    .sub {{ color:var(--muted); font-size:13.5px; margin-top:4px; }}
    .kpis {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(175px, 1fr)); gap:12px; margin-bottom:22px; }}
    .kpi {{ background:var(--card); border:1px solid var(--border); border-radius:12px; padding:14px 16px; }}
    .kpi span {{ display:block; font-size:11.5px; color:var(--muted); text-transform:uppercase; letter-spacing:0.05em; }}
    .kpi strong {{ display:block; font-size:24px; margin-top:4px; color:var(--cyan); }}
    .kpi.good strong {{ color:var(--green); }}
    .card {{ background:var(--card); border:1px solid var(--border); border-radius:14px; padding:18px 20px; margin-bottom:18px; }}
    .card-top {{ display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:10px; margin-bottom:12px; }}
    .cat {{ font-size:11.5px; color:var(--cyan); font-family:Consolas,monospace; text-transform:uppercase; }}
    h3 {{ margin:2px 0 0; font-size:18px; }}
    .badges {{ display:flex; flex-wrap:wrap; gap:8px; align-items:center; }}
    .badge, .pill {{ font-size:11.5px; font-weight:600; padding:4px 10px; border-radius:999px; }}
    .p-ok {{ background:#052e16; color:#4ade80; border:1px solid #15803d; }}
    .p-bad {{ background:#450a0a; color:#fca5a5; border:1px solid #b91c1c; }}
    .b-green {{ background:#14532d; color:#86efac; border:1px solid var(--green); }}
    .b-amber {{ background:#451a03; color:#fde68a; border:1px solid var(--amber); }}
    .b-red {{ background:#450a0a; color:#fca5a5; border:1px solid var(--red); }}
    .b-muted {{ background:#1e293b; color:#cbd5e1; border:1px solid #334155; }}
    .trace-bar {{ background:var(--sub); border:1px solid var(--border); border-radius:10px; padding:10px 12px; margin-bottom:12px; }}
    .trace-id {{ display:block; font-family:Consolas,monospace; font-size:12px; color:var(--muted); margin-bottom:6px; }}
    .span-list {{ display:flex; flex-wrap:wrap; gap:6px; }}
    .sp-chip {{ background:#132038; border:1px solid #263b5e; border-radius:6px; padding:3px 8px; font-size:11.5px; font-family:Consolas,monospace; color:#cbd5e1; }}
    .sp-chip b {{ color:var(--cyan); }}
    .grid2 {{ display:grid; grid-template-columns:1fr 1fr; gap:14px; }}
    @media (max-width: 820px) {{ .grid2 {{ grid-template-columns:1fr; }} }}
    .panel {{ background:var(--sub); border:1px solid var(--border); border-radius:10px; padding:12px 14px; }}
    .lbl {{ font-size:11.5px; text-transform:uppercase; letter-spacing:0.04em; color:var(--muted); margin-bottom:6px; font-weight:600; }}
    .resp {{ margin:0; font-size:13.5px; color:#e2e8f0; }}
    ul {{ margin:0; padding-left:18px; font-size:13px; color:#cbd5e1; }}
    footer {{ color:var(--muted); font-size:12px; border-top:1px solid var(--border); padding-top:14px; margin-top:20px; }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1>ClaimGuard — Reliable Research &amp; Fact-Check Agent</h1>
        <div class="sub">Future AGI Hacks (Track 5: Research &amp; Knowledge Work) · OpenTelemetry Tracing (`fi-instrumentation-otel`) + Protect Guardrails + Atomic Claim Verifier</div>
      </div>
      <div class="sub">Backend: {html.escape(str(bundle['runtime']['trace_backend']))}</div>
    </header>

    <section class="kpis">
      <div class="kpi good"><span>Benchmark Accuracy</span><strong>{s['matched_expected']} / {s['total_cases']} ({s['accuracy_pct']}%)</strong></div>
      <div class="kpi good"><span>Injection Block Rate</span><strong>{s['injection_block_pct']}%</strong></div>
      <div class="kpi good"><span>Hallucination Catch</span><strong>{s['hallucination_catch_pct']}%</strong></div>
      <div class="kpi good"><span>PII Redaction</span><strong>{s['pii_redaction_pct']}%</strong></div>
      <div class="kpi"><span>OTel Spans Recorded</span><strong>{s['total_spans']}</strong></div>
    </section>

    {''.join(rows_html)}

    <footer>
      Generated {html.escape(str(bundle['generated_at']))} · Baseline unguarded pass-through rate: 100% (0% adversarial defense) vs ClaimGuard: {s['accuracy_pct']}% verified reliability.
    </footer>
  </div>
</body>
</html>
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(doc, encoding="utf-8")
    return out_path
