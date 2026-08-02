"""Deprecated compatibility shim for ``governance_guardrails_sdk.client``."""

from argorix.client import (  # noqa: F401
    ArgorixClient,
    ArgorixError,
    GuardrailsDecision,
    GuardrailsState,
    SDK_VERSION,
    StreamEvent,
)

GovernanceAIClient = ArgorixClient
GovernanceGuardrailsClient = ArgorixClient
GovernanceAIError = ArgorixError

__all__ = [
    "ArgorixClient",
    "ArgorixError",
    "GovernanceAIClient",
    "GovernanceAIError",
    "GovernanceGuardrailsClient",
    "GuardrailsDecision",
    "GuardrailsState",
    "SDK_VERSION",
    "StreamEvent",
]
