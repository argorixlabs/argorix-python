from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

GuardrailsMode = str
GuardrailsStage = str
GuardrailsSeverity = str


class _RawMapping:
    """Dict-style access to the untouched API payload.

    Typed attributes are the supported surface; ``obj["field"]`` and ``obj.get("field")``
    read straight from :attr:`raw` so payload fields added by the control plane after
    this SDK release stay reachable without an upgrade.
    """

    raw: dict[str, Any]

    def __getitem__(self, key: str) -> Any:
        return self.raw[key]

    def get(self, key: str, default: Any = None) -> Any:
        return self.raw.get(key, default)

    def keys(self):  # noqa: ANN201 - mirrors Mapping.keys
        return self.raw.keys()

    def __contains__(self, key: object) -> bool:
        return key in self.raw


class _AttrMapping:
    """Dict-style reads over dataclass attributes, for pre-0.2 call sites."""

    def __getitem__(self, key: str) -> Any:
        try:
            return getattr(self, key)
        except AttributeError as exc:
            raise KeyError(key) from exc

    def get(self, key: str, default: Any = None) -> Any:
        return getattr(self, key, default)


@dataclass
class GuardrailsFinding(_AttrMapping):
    type: str
    severity: GuardrailsSeverity
    rule_id: str
    evidence: str
    evaluation_engine: str | None = None

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> GuardrailsFinding:
        return cls(
            type=str(payload.get("type", "unknown")),
            severity=str(payload.get("severity", "low")),
            rule_id=str(payload.get("rule_id", "")),
            evidence=str(payload.get("evidence", "")),
            evaluation_engine=(
                str(payload["evaluation_engine"]) if payload.get("evaluation_engine") else None
            ),
        )


@dataclass
class GuardrailsEvaluation(_AttrMapping):
    id: str
    title: str
    flagged: bool
    severity: GuardrailsSeverity
    reason: str
    evaluation_engine: str | None = None

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> GuardrailsEvaluation:
        return cls(
            id=str(payload.get("id", "")),
            title=str(payload.get("title", "")),
            flagged=bool(payload.get("flagged", False)),
            severity=str(payload.get("severity", "low")),
            reason=str(payload.get("reason", "")),
            evaluation_engine=(
                str(payload["evaluation_engine"]) if payload.get("evaluation_engine") else None
            ),
        )


@dataclass
class EffectiveScope:
    scope_type: str
    scope_id: str | None = None

    @classmethod
    def from_payload(cls, payload: dict[str, Any] | None) -> EffectiveScope:
        payload = payload or {}
        return cls(
            scope_type=str(payload.get("scope_type", "global")),
            scope_id=str(payload["scope_id"]) if payload.get("scope_id") else None,
        )


@dataclass
class GuardrailsEvaluatorError(_AttrMapping):
    """A validator that could not answer. Never a finding."""

    id: str
    title: str
    reason: str
    evaluation_engine: str | None = None

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> GuardrailsEvaluatorError:
        return cls(
            id=str(payload.get("id", "")),
            title=str(payload.get("title", "")),
            reason=str(payload.get("reason", "")),
            evaluation_engine=(
                str(payload["evaluation_engine"]) if payload.get("evaluation_engine") else None
            ),
        )


@dataclass
class GuardrailsDecision(_RawMapping):
    """Outcome of a classic guardrails evaluation.

    ``allowed`` answers "may this continue"; :attr:`decision` answers "with what
    text", and :attr:`outcome` answers "on what basis". They are separate because
    a policy that never ran and a policy that ran and found nothing both allow,
    and only :attr:`outcome` tells them apart.
    """

    allowed: bool
    output_text: str
    mode: GuardrailsMode
    findings: list[GuardrailsFinding] = field(default_factory=list)
    evaluations: list[GuardrailsEvaluation] = field(default_factory=list)
    selected_validators: list[str] = field(default_factory=list)
    effective_scope: dict[str, Any] = field(default_factory=dict)
    guardrails_config: dict[str, Any] = field(default_factory=dict)
    guardrails_engine: str | None = None
    stage: GuardrailsStage | None = None
    application_id: str | None = None
    app_number: int | None = None
    repository: str | None = None
    server_time: str | None = None
    #: ``allow``, ``transform`` or ``deny``.
    decision: str = "allow"
    #: ``policy_match``, ``policy_not_applicable``, ``evaluator_error``,
    #: ``configuration_error`` or ``authentication_error``.
    outcome: str = "policy_match"
    reason_code: str = ""
    reason: str = ""
    event_id: str = ""
    request_id: str = ""
    #: True only when a denial came from an evaluator failure under an
    #: explicitly fail-closed policy.
    fail_closed: bool = False
    #: True when the evaluation completed with less engine than configured.
    degraded: bool = False
    errors: list[GuardrailsEvaluatorError] = field(default_factory=list)
    #: Signed record of the decision, when the server attached one.
    runtime_evidence: dict[str, Any] | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def blocked(self) -> bool:
        return not self.allowed

    @property
    def transformed(self) -> bool:
        """The text changed. Use :attr:`output_text`, not what was sent."""
        return self.decision == "transform"

    @property
    def policy_applied(self) -> bool:
        """An applicable validator actually ran on this request."""
        return self.outcome == "policy_match"

    @property
    def highest_severity(self) -> GuardrailsSeverity | None:
        priority = {"low": 1, "medium": 2, "high": 3, "critical": 4}
        highest: str | None = None
        highest_score = 0
        for finding in self.findings:
            score = priority.get(finding.severity.lower(), 0)
            if score > highest_score:
                highest = finding.severity
                highest_score = score
        return highest

    @classmethod
    def from_payload(cls, payload: dict[str, Any], *, fallback_text: str = "") -> GuardrailsDecision:
        guardrails_config = payload.get("guardrails_config") or {}
        guardrails_config = guardrails_config if isinstance(guardrails_config, dict) else {}
        app_number = payload.get("app_number")
        return cls(
            allowed=bool(payload.get("allowed", True)),
            output_text=str(payload.get("output_text", fallback_text)),
            mode=str(payload.get("mode") or guardrails_config.get("mode") or "monitor"),
            findings=[
                GuardrailsFinding.from_payload(item)
                for item in (payload.get("findings") or [])
                if isinstance(item, dict)
            ],
            evaluations=[
                GuardrailsEvaluation.from_payload(item)
                for item in (payload.get("evaluations") or [])
                if isinstance(item, dict)
            ],
            selected_validators=[str(item) for item in (payload.get("selected_validators") or [])],
            effective_scope=dict(payload.get("effective_scope") or {}),
            guardrails_config=dict(guardrails_config),
            guardrails_engine=(
                str(payload["guardrails_engine"]) if payload.get("guardrails_engine") else None
            ),
            stage=str(payload["stage"]) if payload.get("stage") else None,
            application_id=str(payload["application_id"]) if payload.get("application_id") else None,
            app_number=int(app_number) if isinstance(app_number, (int, str)) and str(app_number).strip().isdigit() else None,
            repository=str(payload["repository"]) if payload.get("repository") else None,
            server_time=str(payload["server_time"]) if payload.get("server_time") else None,
            decision=str(payload.get("decision") or ("deny" if not payload.get("allowed", True) else "allow")),
            outcome=str(payload.get("outcome") or "policy_match"),
            reason_code=str(payload.get("reason_code") or ""),
            reason=str(payload.get("reason") or ""),
            event_id=str(payload.get("event_id") or ""),
            request_id=str(payload.get("request_id") or ""),
            fail_closed=bool(payload.get("fail_closed", False)),
            degraded=bool(payload.get("degraded", False)),
            errors=[
                GuardrailsEvaluatorError.from_payload(item)
                for item in (payload.get("errors") or [])
                if isinstance(item, dict)
            ],
            runtime_evidence=(
                dict(payload["runtime_evidence"])
                if isinstance(payload.get("runtime_evidence"), dict)
                else None
            ),
            raw=dict(payload),
        )


@dataclass
class GuardrailsState(_RawMapping):
    """Runtime state returned by ``install`` and ``heartbeat``."""

    application_id: str | None = None
    app_number: int | None = None
    repository: str | None = None
    installation_connected: bool = False
    guardrails_config: dict[str, Any] = field(default_factory=dict)
    effective_scope: dict[str, Any] = field(default_factory=dict)
    selected_validators: list[str] = field(default_factory=list)
    server_time: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def mode(self) -> GuardrailsMode:
        return str(self.guardrails_config.get("mode") or "monitor")

    @property
    def enabled(self) -> bool:
        return bool(self.guardrails_config.get("enabled", False))

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> GuardrailsState:
        app_number = payload.get("app_number")
        guardrails_config = payload.get("guardrails_config") or {}
        return cls(
            application_id=str(payload["application_id"]) if payload.get("application_id") else None,
            app_number=int(app_number) if isinstance(app_number, (int, str)) and str(app_number).strip().isdigit() else None,
            repository=str(payload["repository"]) if payload.get("repository") else None,
            installation_connected=bool(payload.get("installation_connected", False)),
            guardrails_config=dict(guardrails_config if isinstance(guardrails_config, dict) else {}),
            effective_scope=dict(payload.get("effective_scope") or {}),
            selected_validators=[str(item) for item in (payload.get("selected_validators") or [])],
            server_time=str(payload["server_time"]) if payload.get("server_time") else None,
            raw=dict(payload),
        )
