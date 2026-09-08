"""Argorix SDK for Python runtimes and guardrails instrumentation."""

from .transport import DEFAULT_RETRY_STATUS_CODES, ArgorixError, HttpTransport, StreamEvent
from .client import API_PREFIX, ArgorixClient
from .models import (
    EffectiveScope,
    GuardrailsDecision,
    GuardrailsEvaluation,
    GuardrailsEvaluatorError,
    GuardrailsFinding,
    GuardrailsState,
)
from .version import SDK_VERSION

#: Deprecated aliases kept so pre-0.2 code keeps importing successfully.
ArgorixGuardrailsClient = ArgorixClient
GovernanceAIClient = ArgorixClient
GovernanceGuardrailsClient = ArgorixClient
GovernanceAIError = ArgorixError

__version__ = SDK_VERSION

__all__ = [
    "API_PREFIX",
    "DEFAULT_RETRY_STATUS_CODES",
    "ArgorixClient",
    "ArgorixError",
    "ArgorixGuardrailsClient",
    "EffectiveScope",
    "GovernanceAIClient",
    "GovernanceAIError",
    "GovernanceGuardrailsClient",
    "GuardrailsDecision",
    "GuardrailsEvaluation",
    "GuardrailsEvaluatorError",
    "GuardrailsFinding",
    "GuardrailsState",
    "HttpTransport",
    "SDK_VERSION",
    "StreamEvent",
    "__version__",
]
