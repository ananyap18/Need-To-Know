"""Tracing with OpenTelemetry: what each answer did, step by step, with timings.

Spans: `answer` (one per question) with children `search`, `model` and `citations`. They
record ids, counts, the model name and outcomes, so a trace shows exactly which chunks the
model saw and which it cited. They never record document text or the question: a trace
viewer isn't protected by Row-Level Security, so ids are the most a trace may hold (look the
text up under the user's identity if needed).

Export is off by default. `NTK_TRACE=console` prints spans; `NTK_TRACE=otlp` sends them over
OTLP/HTTP to `NTK_TRACE_ENDPOINT`, by default the self-hosted Phoenix viewer from compose.yaml
(`docker compose up -d phoenix`, then http://localhost:6006). Tests install an in-memory
exporter.
"""

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import SpanProcessor, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter, SpanExporter

import ntk

tracer = trace.get_tracer("ntk", ntk.__version__)


def provider_with(processor: SpanProcessor | None) -> TracerProvider:
    provider = TracerProvider(
        resource=Resource.create({"service.name": "needtoknow", "service.version": ntk.__version__})
    )
    if processor is not None:
        provider.add_span_processor(processor)
    return provider


_installed = False


MODES = ("off", "console", "otlp")


def exporter_for(mode: str, endpoint: str) -> SpanExporter | None:
    if mode not in MODES:
        raise ValueError(f"unknown NTK_TRACE mode {mode!r}: use {', '.join(MODES)}")
    if mode == "console":
        return ConsoleSpanExporter()
    return OTLPSpanExporter(endpoint=endpoint) if mode == "otlp" else None


def setup_tracing(mode: str, endpoint: str = "http://localhost:6006/v1/traces") -> None:
    """Install the global tracer provider (once per process) for `mode` (see `MODES`)."""
    global _installed
    exporter = exporter_for(mode, endpoint)
    if exporter is None or _installed:
        return
    trace.set_tracer_provider(provider_with(BatchSpanProcessor(exporter)))
    _installed = True
