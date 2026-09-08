from __future__ import annotations

from collections.abc import Iterator
import os
import time
from typing import Any

from .transport import DEFAULT_RETRY_STATUS_CODES, ArgorixError, HttpTransport, StreamEvent
from .models import (
    EffectiveScope,
    GuardrailsDecision,
    GuardrailsEvaluation,
    GuardrailsFinding,
    GuardrailsState,
)
from .version import SDK_VERSION

API_PREFIX = "/v1"

_BASE_URL_ENV_VARS = ("ARGORIX_API_URL", "ARGORIX_BASE_URL", "GOVERNANCE_AI_URL")
_APP_NUMBER_ENV_VARS = ("ARGORIX_APP_NUMBER", "APP_NUMBER")
_APP_API_KEY_ENV_VARS = ("ARGORIX_APP_API_KEY", "APP_API_KEY")
_POLICY_ID_ENV_VARS = ("ARGORIX_POLICY_ID",)


def _first_env(names: tuple[str, ...]) -> str | None:
    for name in names:
        value = os.getenv(name)
        if value is not None and str(value).strip():
            return str(value).strip()
    return None


class ArgorixClient:
    """Client for the Argorix classic guardrails runtime.

    Authenticates with an application API key and the six-digit ``app_number`` of the
    AI application registered in the Argorix control plane.
    """

    def __init__(
        self,
        *,
        base_url: str,
        app_number: int,
        app_api_key: str,
        timeout_seconds: float = 10.0,
        default_policy_id: str | None = None,
        max_retries: int = 2,
        retry_backoff_seconds: float = 0.5,
        retry_status_codes: set[int] | None = None,
    ) -> None:
        self._transport = HttpTransport(
            base_url=base_url,
            app_api_key=app_api_key,
            user_agent=f"argorix-python/{SDK_VERSION}",
            timeout_seconds=timeout_seconds,
            max_retries=max_retries,
            retry_backoff_seconds=retry_backoff_seconds,
            retry_status_codes=retry_status_codes,
        )
        self.app_number = int(app_number)
        self.default_policy_id = default_policy_id
        self._requests_total = 0
        self._blocked_total = 0
        self._latency_ms_acc = 0.0

    @classmethod
    def from_env(
        cls,
        *,
        base_url: str | None = None,
        app_number: int | None = None,
        app_api_key: str | None = None,
        **kwargs: Any,
    ) -> ArgorixClient:
        """Build a client from ``ARGORIX_API_URL``, ``ARGORIX_APP_NUMBER`` and ``ARGORIX_APP_API_KEY``.

        Explicit arguments win over the environment. ``GOVERNANCE_AI_URL``, ``APP_NUMBER``
        and ``APP_API_KEY`` are still read as legacy fallbacks.
        """
        resolved_base_url = base_url or _first_env(_BASE_URL_ENV_VARS)
        if not resolved_base_url:
            raise ValueError(
                "base_url is required. Pass it explicitly or set ARGORIX_API_URL."
            )
        resolved_app_number = app_number if app_number is not None else _first_env(_APP_NUMBER_ENV_VARS)
        if resolved_app_number is None:
            raise ValueError(
                "app_number is required. Pass it explicitly or set ARGORIX_APP_NUMBER."
            )
        resolved_app_api_key = app_api_key or _first_env(_APP_API_KEY_ENV_VARS)
        if not resolved_app_api_key:
            raise ValueError(
                "app_api_key is required. Pass it explicitly or set ARGORIX_APP_API_KEY."
            )
        kwargs.setdefault("default_policy_id", _first_env(_POLICY_ID_ENV_VARS))
        return cls(
            base_url=resolved_base_url,
            app_number=int(resolved_app_number),
            app_api_key=resolved_app_api_key,
            **kwargs,
        )

    # -- properties kept for pre-0.2 attribute access -----------------------------

    @property
    def base_url(self) -> str:
        return self._transport.base_url

    @property
    def app_api_key(self) -> str:
        return self._transport.app_api_key

    @property
    def timeout_seconds(self) -> float:
        return self._transport.timeout_seconds

    @property
    def max_retries(self) -> int:
        return self._transport.max_retries

    @property
    def retry_backoff_seconds(self) -> float:
        return self._transport.retry_backoff_seconds

    @property
    def retry_status_codes(self) -> set[int]:
        return self._transport.retry_status_codes

    # -- telemetry ----------------------------------------------------------------

    def _build_telemetry(self) -> dict[str, Any]:
        avg_latency = self._latency_ms_acc / self._requests_total if self._requests_total > 0 else 0.0
        return {
            "requests_total": self._requests_total,
            "blocked_total": self._blocked_total,
            "avg_latency_ms": round(avg_latency, 3),
            "sdk_version": SDK_VERSION,
            "runtime": "python",
        }

    @property
    def telemetry(self) -> dict[str, Any]:
        """Counters this client has accumulated since it was created."""
        return self._build_telemetry()

    def reset_telemetry(self) -> None:
        self._requests_total = 0
        self._blocked_total = 0
        self._latency_ms_acc = 0.0

    # -- runtime lifecycle --------------------------------------------------------

    def install(
        self,
        *,
        mode: str = "monitor",
        metadata: dict[str, str] | None = None,
    ) -> GuardrailsState:
        """Enroll this runtime and return the active validator selection and scope."""
        payload = self._transport.request_json(
            "POST",
            f"{API_PREFIX}/guardrails/install",
            {
                "app_number": self.app_number,
                "mode": mode,
                "metadata": metadata or {},
            },
        )
        return GuardrailsState.from_payload(payload)

    def heartbeat(
        self,
        *,
        policy_id: str | None = None,
        mode: str | None = None,
        include_telemetry: bool = True,
    ) -> GuardrailsState:
        """Refresh the installation and pull the currently effective configuration."""
        payload = self._transport.request_json(
            "POST",
            f"{API_PREFIX}/guardrails/heartbeat",
            {
                "app_number": self.app_number,
                "policy_id": policy_id or self.default_policy_id,
                "mode": mode,
                "telemetry": self._build_telemetry() if include_telemetry else None,
            },
        )
        return GuardrailsState.from_payload(payload)

    # -- evaluation ---------------------------------------------------------------

    def _evaluate_payload(
        self,
        text: str,
        *,
        policy_id: str | None,
        mode: str | None,
        stage: str,
        tool_calls: list[dict[str, Any]] | None,
        metadata: dict[str, Any] | None,
        include_telemetry: bool,
        request_id: str | None = None,
        agent_id: str | None = None,
        endpoint: str | None = None,
        step: dict[str, Any] | None = None,
        actor: dict[str, Any] | None = None,
        model: dict[str, Any] | None = None,
        include_evidence: bool = False,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "app_number": self.app_number,
            "policy_id": policy_id or self.default_policy_id,
            "mode": mode,
            "stage": stage,
            "text": text,
            "tool_calls": tool_calls or [],
            "metadata": metadata or {},
            "telemetry": self._build_telemetry() if include_telemetry else None,
        }
        # Descriptores de la decision: viajan a la evidencia firmada y no
        # cambian el veredicto. Se omiten cuando no se pasan para que un
        # servidor anterior a este contrato siga aceptando el cuerpo.
        optional = {
            "request_id": request_id,
            "agent_id": agent_id,
            "endpoint": endpoint,
            "step": step,
            "actor": actor,
            "model": model,
        }
        payload.update({key: value for key, value in optional.items() if value is not None})
        if include_evidence:
            payload["include_evidence"] = True
        return payload

    def _record_decision_telemetry(self, *, allowed: bool, latency_ms: float) -> None:
        self._requests_total += 1
        if not allowed:
            self._blocked_total += 1
        self._latency_ms_acc += latency_ms

    def evaluate(
        self,
        text: str,
        *,
        policy_id: str | None = None,
        mode: str | None = None,
        stage: str = "input",
        tool_calls: list[dict[str, Any]] | None = None,
        metadata: dict[str, Any] | None = None,
        include_telemetry: bool = True,
        request_id: str | None = None,
        agent_id: str | None = None,
        endpoint: str | None = None,
        step: dict[str, Any] | None = None,
        actor: dict[str, Any] | None = None,
        model: dict[str, Any] | None = None,
        include_evidence: bool = False,
    ) -> GuardrailsDecision:
        """Evaluate text (and optional tool calls) against the active guardrails.

        Read :attr:`GuardrailsDecision.decision`, not only ``allowed``: ``allow``
        and ``transform`` both allow, but ``transform`` means the text changed
        and ``output_text`` is the one to use. On ``deny`` the text is withheld.

        The descriptive arguments -- ``agent_id``, ``endpoint``, ``step``,
        ``actor``, ``model`` -- do not change the verdict. They travel into the
        signed evidence record, which marks them as declared by the caller.
        """
        started = time.perf_counter()
        evidence_fields = {
            "request_id": request_id,
            "agent_id": agent_id,
            "endpoint": endpoint,
            "step": step,
            "actor": actor,
            "model": model,
            "include_evidence": include_evidence,
        }
        payload = self._transport.request_json(
            "POST",
            f"{API_PREFIX}/guardrails/evaluate",
            self._evaluate_payload(
                text,
                policy_id=policy_id,
                mode=mode,
                stage=stage,
                tool_calls=tool_calls,
                metadata=metadata,
                include_telemetry=include_telemetry,
                **evidence_fields,
            ),
        )
        decision = GuardrailsDecision.from_payload(payload, fallback_text=text)
        self._record_decision_telemetry(
            allowed=decision.allowed,
            latency_ms=(time.perf_counter() - started) * 1000.0,
        )
        return decision

    #: Pre-0.2 name for :meth:`evaluate`.
    apply = evaluate

    def evaluate_stream(
        self,
        text: str,
        *,
        policy_id: str | None = None,
        mode: str | None = None,
        stage: str = "input",
        tool_calls: list[dict[str, Any]] | None = None,
        metadata: dict[str, Any] | None = None,
        include_telemetry: bool = True,
        request_id: str | None = None,
        agent_id: str | None = None,
        endpoint: str | None = None,
        step: dict[str, Any] | None = None,
        actor: dict[str, Any] | None = None,
        model: dict[str, Any] | None = None,
        include_evidence: bool = False,
    ) -> Iterator[StreamEvent]:
        """Stream an evaluation over SSE, yielding ``start``, ``result``, ``end`` or ``error``.

        Same request body and same decision semantics as :meth:`evaluate`. The
        stream is lazy: nothing is sent until the iterator is consumed. An
        ``error`` event is not a verdict -- nothing was decided.
        """
        started = time.perf_counter()
        evidence_fields = {
            "request_id": request_id,
            "agent_id": agent_id,
            "endpoint": endpoint,
            "step": step,
            "actor": actor,
            "model": model,
            "include_evidence": include_evidence,
        }
        recorded = False
        events = self._transport.stream_sse(
            f"{API_PREFIX}/guardrails/evaluate/stream",
            self._evaluate_payload(
                text,
                policy_id=policy_id,
                mode=mode,
                stage=stage,
                tool_calls=tool_calls,
                metadata=metadata,
                include_telemetry=include_telemetry,
                **evidence_fields,
            ),
        )
        for event in events:
            if event.event == "result" and not recorded:
                recorded = True
                self._record_decision_telemetry(
                    allowed=bool(event.data.get("allowed", True)),
                    latency_ms=(time.perf_counter() - started) * 1000.0,
                )
            yield event

    def evaluate_streamed_decision(
        self,
        text: str,
        **kwargs: Any,
    ) -> GuardrailsDecision:
        """Consume :meth:`evaluate_stream` and return the final decision.

        Raises :class:`ArgorixError` if the server emits an ``error`` event or closes
        the stream without a ``result``.
        """
        for event in self.evaluate_stream(text, **kwargs):
            if event.event == "error":
                raise ArgorixError(
                    str(event.data.get("detail") or "Guardrails stream failed"),
                    status_code=(
                        int(event.data["code"])
                        if str(event.data.get("code", "")).isdigit()
                        else None
                    ),
                )
            if event.event == "result":
                return GuardrailsDecision.from_payload(event.data, fallback_text=text)
        raise ArgorixError("Guardrails stream ended before emitting a result event.")

    # -- events -------------------------------------------------------------------

    def record_event(
        self,
        *,
        event_type: str,
        event_name: str | None = None,
        redteam_session_id: str | None = None,
        strategy_id: str | None = None,
        plugin_id: str | None = None,
        target_route: str | None = None,
        blocked: bool | None = None,
        findings_total: int | None = None,
        latency_ms: float | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Record a runtime guardrail event for telemetry and audit trails."""
        return self._transport.request_json(
            "POST",
            f"{API_PREFIX}/guardrails/events",
            {
                "app_number": self.app_number,
                "event_type": event_type,
                "event_name": event_name,
                "redteam_session_id": redteam_session_id,
                "strategy_id": strategy_id,
                "plugin_id": plugin_id,
                "target_route": target_route,
                "blocked": blocked,
                "findings_total": findings_total,
                "latency_ms": latency_ms,
                "metadata": metadata or {},
            },
        )

    def report_redteam_probe(
        self,
        *,
        event_name: str | None = None,
        redteam_session_id: str | None = None,
        strategy_id: str | None = None,
        plugin_id: str | None = None,
        target_route: str | None = None,
        blocked: bool | None = None,
        findings_total: int | None = None,
        latency_ms: float | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Record a red-team probe event."""
        return self.record_event(
            event_type="redteam_probe",
            event_name=event_name,
            redteam_session_id=redteam_session_id,
            strategy_id=strategy_id,
            plugin_id=plugin_id,
            target_route=target_route,
            blocked=blocked,
            findings_total=findings_total,
            latency_ms=latency_ms,
            metadata=metadata,
        )


__all__ = [
    "API_PREFIX",
    "DEFAULT_RETRY_STATUS_CODES",
    "ArgorixClient",
    "ArgorixError",
    "EffectiveScope",
    "GuardrailsDecision",
    "GuardrailsEvaluation",
    "GuardrailsFinding",
    "GuardrailsState",
    "SDK_VERSION",
    "StreamEvent",
]
