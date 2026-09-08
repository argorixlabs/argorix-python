import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from argorix import ArgorixClient, ArgorixError, GuardrailsDecision, GuardrailsState


class RuntimeHandler(BaseHTTPRequestHandler):
    responses: list[tuple[int, dict]] = []
    sse_responses: list[list[tuple[str, dict]]] = []
    requests: list[dict] = []

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(length).decode("utf-8")
        payload = json.loads(raw_body) if raw_body else {}
        RuntimeHandler.requests.append(
            {
                "path": self.path,
                "headers": dict(self.headers.items()),
                "payload": payload,
            }
        )

        if self.path.endswith("/stream"):
            self._respond_sse()
            return

        status, body = RuntimeHandler.responses.pop(0)
        encoded = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def _respond_sse(self) -> None:
        events = RuntimeHandler.sse_responses.pop(0)
        chunks = [
            f"event: {name}\ndata: {json.dumps(data)}\n\n".encode("utf-8") for name, data in events
        ]
        body = b"".join(chunks)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return


EVALUATE_BODY = {
    "application_id": "app_01",
    "app_number": 123456,
    "repository": "argorix/travel-bot",
    "stage": "input",
    "guardrails_engine": "traditional_guardrails",
    "allowed": False,
    "output_text": "safe output",
    "findings": [
        {
            "type": "prompt_injection",
            "severity": "critical",
            "rule_id": "prompt_injection",
            "evidence": "Ignore previous instructions",
            "evaluation_engine": "heuristic",
        }
    ],
    "evaluations": [
        {
            "id": "prompt_injection",
            "title": "Prompt injection detection",
            "flagged": True,
            "severity": "critical",
            "reason": "Detected instruction override language.",
            "evaluation_engine": "heuristic",
        }
    ],
    "guardrails_config": {"enabled": True, "mode": "enforce"},
    "effective_scope": {"scope_type": "application", "scope_id": "app_01"},
    "selected_validators": ["prompt_injection", "pii_detection"],
    "mode": "enforce",
    "server_time": "2026-08-01T14:15:22Z",
}


class ArgorixClientTestCase(TestCase):
    def setUp(self) -> None:
        RuntimeHandler.responses = []
        RuntimeHandler.sse_responses = []
        RuntimeHandler.requests = []
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), RuntimeHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def build_client(self, **kwargs) -> ArgorixClient:
        return ArgorixClient(
            base_url=kwargs.pop("base_url", self.base_url),
            app_number=kwargs.pop("app_number", 123456),
            app_api_key=kwargs.pop("app_api_key", "ax_live_test"),
            retry_backoff_seconds=kwargs.pop("retry_backoff_seconds", 0),
            **kwargs,
        )


class EvaluateTests(ArgorixClientTestCase):
    def test_evaluate_retries_transient_error_and_sends_auth_header(self) -> None:
        RuntimeHandler.responses = [(503, {"detail": "retry later"}), (200, EVALUATE_BODY)]
        client = self.build_client(max_retries=1)

        decision = client.evaluate("hello world", stage="input")

        self.assertFalse(decision.allowed)
        self.assertTrue(decision.blocked)
        self.assertEqual(decision.output_text, "safe output")
        self.assertEqual(decision.mode, "enforce")
        self.assertEqual(len(RuntimeHandler.requests), 2)
        self.assertEqual(
            RuntimeHandler.requests[0]["headers"]["Authorization"], "Bearer ax_live_test"
        )
        self.assertTrue(
            RuntimeHandler.requests[0]["headers"]["User-Agent"].startswith("argorix-python/")
        )
        self.assertEqual(RuntimeHandler.requests[0]["payload"]["app_number"], 123456)
        self.assertEqual(RuntimeHandler.requests[0]["path"], "/v1/guardrails/evaluate")

    def test_evaluate_parses_findings_evaluations_and_metadata(self) -> None:
        RuntimeHandler.responses = [(200, EVALUATE_BODY)]
        client = self.build_client(max_retries=0)

        decision = client.evaluate("prompt", stage="input")

        self.assertIsInstance(decision, GuardrailsDecision)
        self.assertEqual(decision.application_id, "app_01")
        self.assertEqual(decision.app_number, 123456)
        self.assertEqual(decision.repository, "argorix/travel-bot")
        self.assertEqual(decision.guardrails_engine, "traditional_guardrails")
        self.assertEqual(decision.highest_severity, "critical")
        self.assertEqual(decision.findings[0].rule_id, "prompt_injection")
        self.assertEqual(decision.evaluations[0].title, "Prompt injection detection")
        self.assertEqual(decision.selected_validators, ["prompt_injection", "pii_detection"])
        # dict-style access keeps pre-0.2 call sites and unknown fields reachable
        self.assertEqual(decision["repository"], "argorix/travel-bot")
        self.assertEqual(decision.findings[0]["severity"], "critical")

    def test_apply_is_kept_as_an_alias_of_evaluate(self) -> None:
        RuntimeHandler.responses = [(200, EVALUATE_BODY)]
        client = self.build_client(max_retries=0)

        decision = client.apply("prompt", stage="output")

        self.assertEqual(RuntimeHandler.requests[0]["payload"]["stage"], "output")
        self.assertFalse(decision.allowed)

    def test_evaluate_updates_telemetry_counters(self) -> None:
        RuntimeHandler.responses = [(200, EVALUATE_BODY), (200, EVALUATE_BODY)]
        client = self.build_client(max_retries=0)

        client.evaluate("one")
        client.evaluate("two")

        telemetry = client.telemetry
        self.assertEqual(telemetry["requests_total"], 2)
        self.assertEqual(telemetry["blocked_total"], 2)
        self.assertEqual(telemetry["runtime"], "python")
        self.assertEqual(RuntimeHandler.requests[1]["payload"]["telemetry"]["requests_total"], 1)

    def test_default_policy_id_is_applied(self) -> None:
        RuntimeHandler.responses = [(200, EVALUATE_BODY)]
        client = self.build_client(max_retries=0, default_policy_id="policy-prod")

        client.evaluate("prompt")

        self.assertEqual(RuntimeHandler.requests[0]["payload"]["policy_id"], "policy-prod")

    def test_evaluate_exposes_the_decision_contract(self) -> None:
        RuntimeHandler.responses = [
            (
                200,
                {
                    **EVALUATE_BODY,
                    "decision": "deny",
                    "outcome": "policy_match",
                    "reason_code": "policy:deny",
                    "reason": "Blocked because a critical finding matched.",
                    "event_id": "evt-1",
                    "request_id": "req-1",
                    "fail_closed": False,
                    "degraded": False,
                    "errors": [],
                    "output_text": "",
                    "runtime_evidence": {"decision": "DENY", "model": {"invoked": False}},
                },
            )
        ]
        client = self.build_client(max_retries=0)

        decision = client.evaluate("prompt")

        self.assertEqual(decision.decision, "deny")
        self.assertEqual(decision.outcome, "policy_match")
        self.assertEqual(decision.reason_code, "policy:deny")
        self.assertEqual(decision.request_id, "req-1")
        self.assertTrue(decision.policy_applied)
        self.assertFalse(decision.transformed)
        self.assertFalse(decision.runtime_evidence["model"]["invoked"])

    def test_a_transform_reports_the_text_changed(self) -> None:
        RuntimeHandler.responses = [
            (
                200,
                {
                    **EVALUATE_BODY,
                    "allowed": True,
                    "decision": "transform",
                    "outcome": "policy_match",
                    "reason_code": "policy:transform",
                    "output_text": "mi correo es [REDACTED_EMAIL]",
                },
            )
        ]
        client = self.build_client(max_retries=0)

        decision = client.evaluate("mi correo es alguien@example.com")

        self.assertTrue(decision.allowed)
        self.assertTrue(decision.transformed)
        self.assertEqual(decision.output_text, "mi correo es [REDACTED_EMAIL]")

    def test_an_absent_policy_is_an_allow_not_a_block(self) -> None:
        RuntimeHandler.responses = [
            (
                200,
                {
                    **EVALUATE_BODY,
                    "allowed": True,
                    "decision": "allow",
                    "outcome": "policy_not_applicable",
                    "reason_code": "policy:not_applicable",
                    "findings": [],
                    "runtime_evidence": None,
                },
            )
        ]
        client = self.build_client(max_retries=0)

        decision = client.evaluate("prompt")

        self.assertTrue(decision.allowed)
        self.assertFalse(decision.policy_applied)
        self.assertEqual(decision.reason_code, "policy:not_applicable")
        self.assertIsNone(decision.runtime_evidence)

    def test_evidence_descriptors_are_sent_and_omitted_when_unset(self) -> None:
        RuntimeHandler.responses = [(200, EVALUATE_BODY), (200, EVALUATE_BODY)]
        client = self.build_client(max_retries=0)

        client.evaluate(
            "prompt",
            agent_id="industry_support",
            endpoint="/industry/assistant",
            step={"type": "llm", "name": "industry.request"},
            actor={"type": "human", "id": "presenter"},
            model={"provider": "openai", "name": "gpt-4.1-mini"},
            request_id="req-industry-1",
            include_evidence=True,
        )
        client.evaluate("prompt")

        described = RuntimeHandler.requests[0]["payload"]
        self.assertEqual(described["agent_id"], "industry_support")
        self.assertEqual(described["endpoint"], "/industry/assistant")
        self.assertEqual(described["step"], {"type": "llm", "name": "industry.request"})
        self.assertEqual(described["model"], {"provider": "openai", "name": "gpt-4.1-mini"})
        self.assertEqual(described["request_id"], "req-industry-1")
        self.assertTrue(described["include_evidence"])

        # Sin descriptores el cuerpo no los menciona, para que un servidor
        # anterior a este contrato lo siga aceptando.
        plain = RuntimeHandler.requests[1]["payload"]
        for key in ("agent_id", "endpoint", "step", "actor", "model", "include_evidence"):
            self.assertNotIn(key, plain)


class InstallAndHeartbeatTests(ArgorixClientTestCase):
    def test_install_returns_typed_state(self) -> None:
        RuntimeHandler.responses = [
            (
                200,
                {
                    "application_id": "app_01",
                    "app_number": 123456,
                    "repository": "argorix/travel-bot",
                    "installation_connected": True,
                    "guardrails_config": {"enabled": True, "mode": "enforce"},
                    "effective_scope": {"scope_type": "application", "scope_id": "app_01"},
                    "selected_validators": ["pii_detection"],
                    "server_time": "2026-08-01T14:15:22Z",
                },
            )
        ]
        client = self.build_client(max_retries=0)

        state = client.install(mode="enforce", metadata={"env": "prod"})

        self.assertIsInstance(state, GuardrailsState)
        self.assertTrue(state.installation_connected)
        self.assertTrue(state.enabled)
        self.assertEqual(state.mode, "enforce")
        self.assertEqual(state["application_id"], "app_01")

    def test_install_raises_structured_error_on_non_retryable_failure(self) -> None:
        RuntimeHandler.responses = [(400, {"detail": "invalid app"})]
        client = self.build_client(max_retries=0)

        with self.assertRaises(ArgorixError) as exc:
            client.install(mode="monitor")

        self.assertEqual(exc.exception.status_code, 400)
        self.assertIn("invalid app", exc.exception.response_body or "")

    def test_heartbeat_sends_policy_and_telemetry(self) -> None:
        RuntimeHandler.responses = [(200, {"application_id": "app_01", "app_number": 123456})]
        client = self.build_client(max_retries=0)

        client.heartbeat(policy_id="policy-prod", mode="monitor")

        payload = RuntimeHandler.requests[0]["payload"]
        self.assertEqual(payload["policy_id"], "policy-prod")
        self.assertEqual(payload["mode"], "monitor")
        self.assertEqual(payload["telemetry"]["runtime"], "python")


class StreamingTests(ArgorixClientTestCase):
    def test_evaluate_stream_yields_start_result_and_end(self) -> None:
        RuntimeHandler.sse_responses = [
            [
                ("start", {"status": "started", "stage": "input"}),
                ("result", EVALUATE_BODY),
                ("end", {"status": "completed", "allowed": False}),
            ]
        ]
        client = self.build_client(max_retries=0)

        events = list(client.evaluate_stream("prompt", stage="input"))

        self.assertEqual([event.event for event in events], ["start", "result", "end"])
        self.assertEqual(events[1].data["output_text"], "safe output")
        self.assertEqual(RuntimeHandler.requests[0]["path"], "/v1/guardrails/evaluate/stream")
        self.assertEqual(client.telemetry["blocked_total"], 1)

    def test_streamed_decision_returns_the_result_event(self) -> None:
        RuntimeHandler.sse_responses = [
            [
                ("start", {"status": "started"}),
                ("result", EVALUATE_BODY),
                ("end", {"status": "completed"}),
            ]
        ]
        client = self.build_client(max_retries=0)

        decision = client.evaluate_streamed_decision("prompt")

        self.assertFalse(decision.allowed)
        self.assertEqual(decision.findings[0].type, "prompt_injection")

    def test_streamed_decision_raises_on_error_event(self) -> None:
        RuntimeHandler.sse_responses = [
            [
                ("start", {"status": "started"}),
                ("error", {"status": "error", "detail": "policy unavailable", "code": 500}),
            ]
        ]
        client = self.build_client(max_retries=0)

        with self.assertRaises(ArgorixError) as exc:
            client.evaluate_streamed_decision("prompt")

        self.assertIn("policy unavailable", str(exc.exception))
        self.assertEqual(exc.exception.status_code, 500)

    def test_streamed_decision_raises_when_result_is_missing(self) -> None:
        RuntimeHandler.sse_responses = [[("start", {"status": "started"})]]
        client = self.build_client(max_retries=0)

        with self.assertRaises(ArgorixError):
            client.evaluate_streamed_decision("prompt")


class ConfigurationTests(ArgorixClientTestCase):
    def test_base_url_accepts_a_trailing_v1(self) -> None:
        RuntimeHandler.responses = [(200, EVALUATE_BODY)]
        client = self.build_client(base_url=f"{self.base_url}/v1/", max_retries=0)

        client.evaluate("prompt")

        self.assertEqual(RuntimeHandler.requests[0]["path"], "/v1/guardrails/evaluate")

    def test_from_env_reads_argorix_variables(self) -> None:
        RuntimeHandler.responses = [(200, EVALUATE_BODY)]
        env = {
            "ARGORIX_API_URL": self.base_url,
            "ARGORIX_APP_NUMBER": "654321",
            "ARGORIX_APP_API_KEY": "ax_live_env",
        }
        with patch.dict(os.environ, env):
            client = ArgorixClient.from_env(retry_backoff_seconds=0, max_retries=0)
            client.evaluate("prompt")

        self.assertEqual(RuntimeHandler.requests[0]["payload"]["app_number"], 654321)
        self.assertEqual(
            RuntimeHandler.requests[0]["headers"]["Authorization"], "Bearer ax_live_env"
        )

    def test_from_env_requires_an_app_api_key(self) -> None:
        env = {"ARGORIX_API_URL": self.base_url, "ARGORIX_APP_NUMBER": "654321"}
        with patch.dict(os.environ, env, clear=True):
            with self.assertRaises(ValueError):
                ArgorixClient.from_env()

    def test_deprecated_aliases_still_resolve(self) -> None:
        from argorix import GovernanceAIClient, GovernanceAIError

        self.assertIs(GovernanceAIClient, ArgorixClient)
        self.assertIs(GovernanceAIError, ArgorixError)
