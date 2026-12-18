"""Tracing with OpenTelemetry: what each answer did, step by step, with timings.

Spans: `answer` (one per question) with children `search`, `model` and `citations`. They
record ids, counts, the model name and outcomes, so a trace shows exactly which chunks the
model saw and which it cited. They never record document text or the question: a trace
viewer isn't protected by Row-Level Security, so ids are the most a trace may hold (look the
text up under the user's identity if needed).

Export is off by default. `NTK_TRACE=console` prints spans; a self-hosted viewer (OTLP) can be
added later. Tests install an in-memory exporter.
"""

from opentelemetry import trace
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


def setup_tracing(mode: str) -> None:
    """Install the global tracer provider (once per process): mode "off" or "console"."""
    global _installed
    if mode not in ("off", "console"):
        raise ValueError(f"unknown NTK_TRACE mode {mode!r}: use off or console")
    if mode == "off" or _installed:
        return
    exporter: SpanExporter = ConsoleSpanExporter()
    trace.set_tracer_provider(provider_with(BatchSpanProcessor(exporter)))
    _installed = True
