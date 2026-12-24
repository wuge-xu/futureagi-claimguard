"""OpenTelemetry + Future AGI Observe tracing bridge for ClaimGuard.

Supports two seamless modes:
- Live Future AGI Observe mode (when FI_API_KEY + FI_SECRET_KEY are set and
  fi-instrumentation-otel is installed): registers the Future AGI OTel tracer
  and exports spans directly to Future AGI Observe.
- Local Deterministic OTel mode (zero-API-key default): emits standards-aligned
  OpenTelemetry-shaped JSONL span trees (trace_id, span_id, parent_span_id,
  fi.span.kind, attributes, latency_ms, status) so CI, judges, and offline demos
  can inspect every step of agent execution without secrets.
"""

from __future__ import annotations

import json
import os
import time
import uuid
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional


@dataclass
class SpanRecord:
    trace_id: str
    span_id: str
    parent_span_id: Optional[str]
    name: str
    span_kind: str
    start_time_unix_ms: int
    end_time_unix_ms: int
    latency_ms: float
    status: str
    attributes: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class ClaimGuardTracer:
    """Dual-mode tracer compatible with Future AGI fi-instrumentation-otel."""

    def __init__(self, project_name: str = "claimguard-research-agent", enable_live: bool = True) -> None:
        self.project_name = project_name
        self.spans: List[SpanRecord] = []
        self._stack: List[str] = []
        self._current_trace_id: Optional[str] = None
        self.live_backend: str = "local-otel-jsonl"
        self._otel_tracer = None

        if enable_live and os.environ.get("FI_API_KEY") and os.environ.get("FI_SECRET_KEY"):
            try:  # pragma: no cover - requires live Future AGI credentials
                from fi_instrumentation import Transport, register  # type: ignore
                from fi_instrumentation.fi_types import ProjectType  # type: ignore

                provider = register(
                    project_type=ProjectType.OBSERVE,
                    project_name=self.project_name,
                    transport=Transport.GRPC,
                )
                self._otel_tracer = provider.get_tracer(self.project_name)
                self.live_backend = "futureagi-observe-grpc"
            except Exception as exc:
                self.live_backend = f"local-otel-jsonl (live fallback: {type(exc).__name__})"

    def new_trace(self) -> str:
        self._current_trace_id = uuid.uuid4().hex
        self._stack.clear()
        return self._current_trace_id

    @contextmanager
    def span(
        self,
        name: str,
        span_kind: str = "CHAIN",
        attributes: Optional[Dict[str, Any]] = None,
    ) -> Iterator[Dict[str, Any]]:
        trace_id = self._current_trace_id or self.new_trace()
        span_id = uuid.uuid4().hex[:16]
        parent_id = self._stack[-1] if self._stack else None
        attrs: Dict[str, Any] = {
            "fi.span.kind": span_kind,
            "fi.project.name": self.project_name,
        }
        if attributes:
            attrs.update(attributes)

        self._stack.append(span_id)
        t0_ms = int(time.time() * 1000)
        perf0 = time.perf_counter()
        status = "OK"

        otel_cm = None
        if self._otel_tracer is not None:  # pragma: no cover
            otel_cm = self._otel_tracer.start_as_current_span(name)
            otel_span = otel_cm.__enter__()
            for k, v in attrs.items():
                otel_span.set_attribute(k, str(v)[:1000])
        else:
            otel_span = None

        try:
            yield attrs
        except Exception as exc:
            status = f"ERROR:{type(exc).__name__}"
            attrs["error.message"] = str(exc)
            raise
        finally:
            latency_ms = round((time.perf_counter() - perf0) * 1000.0, 3)
            t1_ms = int(time.time() * 1000)
            self._stack.pop()
            if otel_cm is not None:  # pragma: no cover
                if otel_span is not None:
                    for k, v in attrs.items():
                        otel_span.set_attribute(k, str(v)[:1000])
                otel_cm.__exit__(None, None, None)

            self.spans.append(
                SpanRecord(
                    trace_id=trace_id,
                    span_id=span_id,
                    parent_span_id=parent_id,
                    name=name,
                    span_kind=span_kind,
                    start_time_unix_ms=t0_ms,
                    end_time_unix_ms=t1_ms,
                    latency_ms=latency_ms,
                    status=status,
                    attributes=attrs,
                )
            )

    def export_jsonl(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = [json.dumps(s.to_dict(), ensure_ascii=False) for s in self.spans]
        path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        return path
