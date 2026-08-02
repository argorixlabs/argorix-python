"""Deprecated compatibility shim. Install and import ``argorix`` instead.

``governanceai`` is the pre-rebrand name of the Argorix Python SDK. This distribution
now contains no implementation of its own: it depends on ``argorix`` and re-exports it
so existing ``import governanceai`` code keeps working while you migrate.
"""

import warnings

from argorix import (  # noqa: F401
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

warnings.warn(
    "The 'governanceai' package is deprecated after the Argorix rebrand. "
    "Run 'pip install argorix-guardrails' and replace 'import governanceai' with 'import argorix'. "
    "This shim will stop receiving updates.",
    DeprecationWarning,
    stacklevel=2,
)

GovernanceAIClient = ArgorixClient
GovernanceGuardrailsClient = ArgorixClient
GovernanceAIError = ArgorixError

__version__ = SDK_VERSION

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
    "__version__",
]
