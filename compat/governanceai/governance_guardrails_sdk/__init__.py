"""Deprecated compatibility shim. Install and import ``argorix`` instead."""

import warnings

from argorix import (  # noqa: F401
    ArgorixClient,
    ArgorixError,
    GuardrailsDecision,
    GuardrailsState,
    SDK_VERSION,
    StreamEvent,
)

warnings.warn(
    "The 'governance_guardrails_sdk' package is deprecated after the Argorix rebrand. "
    "Run 'pip install argorix-guardrails' and import 'argorix' instead.",
    DeprecationWarning,
    stacklevel=2,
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
