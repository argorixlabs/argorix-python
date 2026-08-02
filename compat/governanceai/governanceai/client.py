"""Deprecated compatibility shim for ``governanceai.client``. Use ``argorix.client``."""

from argorix.client import (  # noqa: F401
    API_PREFIX,
    DEFAULT_RETRY_STATUS_CODES,
    ArgorixClient,
    ArgorixError,
    EffectiveScope,
    GuardrailsDecision,
    GuardrailsEvaluation,
    GuardrailsFinding,
    GuardrailsState,
    SDK_VERSION,
    StreamEvent,
)

GovernanceAIClient = ArgorixClient
GovernanceGuardrailsClient = ArgorixClient
GovernanceAIError = ArgorixError

__all__ = [
    "API_PREFIX",
    "DEFAULT_RETRY_STATUS_CODES",
    "ArgorixClient",
    "ArgorixError",
    "EffectiveScope",
    "GovernanceAIClient",
    "GovernanceAIError",
    "GovernanceGuardrailsClient",
    "GuardrailsDecision",
    "GuardrailsEvaluation",
    "GuardrailsFinding",
    "GuardrailsState",
    "SDK_VERSION",
    "StreamEvent",
]
