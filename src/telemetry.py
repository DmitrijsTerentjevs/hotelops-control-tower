"""OpenTelemetry / Application Insights setup (AGENTS.md section 19).

Mirrors the pattern confirmed in the FrontierWeekHack reference
(factory/challenge-2-monitor/monitor.py): environment must be checked and the Azure telemetry
SDKs imported *before* azure.ai.projects is used elsewhere, so call setup_tracing() first thing
in any script that creates or runs an agent.

Never fabricates telemetry: if tracing isn't configured or the SDKs aren't installed, this no-ops
and says so, rather than pretending instrumentation is active.
"""

import logging

from src.config import get_foundry_settings

logger = logging.getLogger("hotelops.telemetry")

_instrumented = False


def setup_tracing() -> bool:
    """Configure OpenTelemetry + Azure Monitor export. Returns True iff tracing is now active."""
    global _instrumented
    if _instrumented:
        return True

    settings = get_foundry_settings()

    if not settings.genai_tracing_enabled:
        logger.info("tracing disabled: AZURE_EXPERIMENTAL_ENABLE_GENAI_TRACING is not 'true'")
        return False

    if not settings.appinsights_connection_string:
        logger.info("tracing disabled: APPLICATIONINSIGHTS_CONNECTION_STRING is not set")
        return False

    try:
        from azure.ai.projects.telemetry import AIProjectInstrumentor
        from azure.monitor.opentelemetry import configure_azure_monitor
    except ImportError as exc:
        logger.warning("tracing disabled: Azure telemetry SDKs not installed (%s)", exc)
        return False

    AIProjectInstrumentor().instrument()
    configure_azure_monitor(
        connection_string=settings.appinsights_connection_string,
        enable_live_metrics=True,
    )
    _instrumented = True
    logger.info("tracing enabled: AIProjectInstrumentor + Azure Monitor exporter configured")
    return True
