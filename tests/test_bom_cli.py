import json
import os
from pathlib import Path
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import StringIO
from unittest import TestCase
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for module_name in list(sys.modules):
    if module_name == "argorix" or module_name.startswith("argorix."):
        del sys.modules[module_name]

from argorix.bom_cli import main


class BomCliHandler(BaseHTTPRequestHandler):
    requests: list[dict] = []
    responses: list[tuple[int, str, str]] = []

    def do_GET(self) -> None:  # noqa: N802
        self._record_and_respond()

    def do_POST(self) -> None:  # noqa: N802
        self._record_and_respond()

    def _record_and_respond(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8") if length else ""
        BomCliHandler.requests.append(
            {
                "path": self.path,
                "method": self.command,
                "headers": dict(self.headers.items()),
                "body": body,
            }
        )
        status, content_type, payload = BomCliHandler.responses.pop(0)
        encoded = payload.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return


class GovernanceAIBomCliTests(TestCase):
    def setUp(self) -> None:
        BomCliHandler.requests = []
        BomCliHandler.responses = []
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), BomCliHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def test_generate_uses_cookie_and_writes_json_to_stdout(self) -> None:
        BomCliHandler.responses = [(200, "application/json", json.dumps({"document": {"id": "bom-1"}}))]
        stdout = StringIO()
        with patch("sys.stdout", stdout):
            exit_code = main(
                [
                    "--base-url",
                    self.base_url,
                    "--cookie",
                    "governance_session=abc",
                    "generate",
                    "--application-id",
                    "travel-assistant",
                    "--force",
                ]
            )

        self.assertEqual(exit_code, 0)
        self.assertIn('"id": "bom-1"', stdout.getvalue())
        self.assertEqual(BomCliHandler.requests[0]["method"], "POST")
        self.assertEqual(
            BomCliHandler.requests[0]["headers"]["Cookie"],
            "governance_session=abc",
        )

    def test_export_can_use_env_cookie(self) -> None:
        BomCliHandler.responses = [(200, "text/markdown", "# AI-BOM travel-assistant\n")]
        stdout = StringIO()
        stderr = StringIO()
        with patch.dict(os.environ, {"ARGORIX_SESSION_COOKIE": "argorix_session=xyz"}):
            with patch("sys.stdout", stdout), patch("sys.stderr", stderr):
                exit_code = main(
                    [
                        "--base-url",
                        self.base_url,
                        "export",
                        "--document-id",
                        "bom-1",
                        "--format",
                        "markdown",
                    ]
                )

        self.assertEqual(exit_code, 0)
        self.assertIn("# AI-BOM", stdout.getvalue())
        self.assertEqual(BomCliHandler.requests[0]["method"], "GET")
        self.assertIn("/v1/ai-bom/documents/bom-1/export/markdown", BomCliHandler.requests[0]["path"])

    def test_export_falls_back_to_legacy_env_cookie(self) -> None:
        BomCliHandler.responses = [(200, "text/markdown", "# AI-BOM travel-assistant\n")]
        stdout = StringIO()
        stderr = StringIO()
        with patch.dict(os.environ, {"GOVERNANCEAI_SESSION_COOKIE": "governance_session=xyz"}):
            with patch("sys.stdout", stdout), patch("sys.stderr", stderr):
                exit_code = main(
                    [
                        "--base-url",
                        self.base_url,
                        "export",
                        "--document-id",
                        "bom-1",
                        "--format",
                        "markdown",
                    ]
                )

        self.assertEqual(exit_code, 0)
        self.assertEqual(
            BomCliHandler.requests[0]["headers"]["Cookie"],
            "governance_session=xyz",
        )

    def test_scan_runs_local_scan_then_generates_and_exports_bom(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            scan_dir = Path(temp_dir) / "Travel Assistant Repo"
            scan_dir.mkdir()

            BomCliHandler.responses = [
                (
                    200,
                    "application/json",
                    json.dumps(
                        {
                            "scan_id": "scan-local-1",
                            "status": "completed",
                            "risk_score": 61,
                            "risk_level": "medium",
                            "total_findings": 2,
                            "summary": {"files_scanned": 10},
                            "top_findings": [],
                            "raw_result": {},
                        }
                    ),
                ),
                (
                    200,
                    "application/json",
                    json.dumps({"document": {"id": "bom-local-1", "application_id": "travel-assistant-repo"}}),
                ),
                (200, "text/markdown", "# AI-BOM travel-assistant-repo\n"),
            ]

            stdout = StringIO()
            with patch("sys.stdout", stdout):
                exit_code = main(
                    [
                        "--base-url",
                        self.base_url,
                        "--cookie",
                        "governance_session=scan",
                        "scan",
                        str(scan_dir),
                        "--format",
                        "markdown",
                    ]
                )

        self.assertEqual(exit_code, 0)
        self.assertIn("# AI-BOM travel-assistant-repo", stdout.getvalue())
        self.assertEqual(len(BomCliHandler.requests), 3)
        self.assertEqual(BomCliHandler.requests[0]["method"], "POST")
        self.assertIn("/v1/scans/local", BomCliHandler.requests[0]["path"])
        self.assertIn('"application_id": "travel-assistant-repo"', BomCliHandler.requests[0]["body"])
        self.assertEqual(BomCliHandler.requests[1]["method"], "POST")
        self.assertIn(
            "/v1/ai-bom/applications/travel-assistant-repo/generate",
            BomCliHandler.requests[1]["path"],
        )
        self.assertIn('"scan_id": "scan-local-1"', BomCliHandler.requests[1]["body"])
        self.assertEqual(BomCliHandler.requests[2]["method"], "GET")
        self.assertIn("/v1/ai-bom/documents/bom-local-1/export/markdown", BomCliHandler.requests[2]["path"])
