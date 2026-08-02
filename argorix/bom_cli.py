from __future__ import annotations

import argparse
from http.client import HTTPConnection, HTTPSConnection, HTTPResponse
import json
import os
from pathlib import Path
import re
import sys
import time
from typing import Any
from urllib import parse


def _request(
    *,
    method: str,
    url: str,
    cookie: str,
    payload: dict[str, Any] | None = None,
) -> tuple[int, str, dict[str, str]]:
    parsed = parse.urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise RuntimeError(f"Unsupported URL: {url}")

    request_path = parsed.path or "/"
    if parsed.query:
        request_path = f"{request_path}?{parsed.query}"

    connection_cls = HTTPSConnection if parsed.scheme == "https" else HTTPConnection
    connection = connection_cls(parsed.hostname, parsed.port, timeout=30.0)
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Cookie": cookie.strip()}
    if payload is not None:
        headers["Content-Type"] = "application/json"

    try:
        connection.request(method.upper(), request_path, body=body, headers=headers)
        response: HTTPResponse = connection.getresponse()
        raw = response.read().decode("utf-8")
        return response.status, raw, {key.lower(): value for key, value in response.headers.items()}
    finally:
        connection.close()


SESSION_COOKIE_ENV_VARS = ("ARGORIX_SESSION_COOKIE", "GOVERNANCEAI_SESSION_COOKIE")


def _require_cookie(value: str | None) -> str:
    cookie = (value or "").strip()
    if cookie:
        return cookie
    raise RuntimeError("Missing session cookie. Pass --cookie or set ARGORIX_SESSION_COOKIE.")


def _base_url(value: str) -> str:
    return value.rstrip("/")


def _write_output(*, output_path: str | None, content: str) -> None:
    if output_path:
        with open(output_path, "w", encoding="utf-8") as handle:
            handle.write(content)
        print(output_path)
        return
    sys.stdout.write(content)
    if not content.endswith("\n"):
        sys.stdout.write("\n")


def _slugify_application_id(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "application"


def _resolve_application_id(path_value: str, explicit_application_id: str | None) -> str:
    candidate = (explicit_application_id or "").strip()
    if candidate:
        return candidate
    basename = Path(path_value).expanduser().resolve().name
    return _slugify_application_id(basename)


def _local_tree_fingerprint(path_value: str) -> str:
    root = Path(path_value).expanduser().resolve()
    ignored_dirs = {
        ".git",
        ".argorix",
        ".governanceai",
        "node_modules",
        ".venv",
        "venv",
        "__pycache__",
        ".next",
        "dist",
        "build",
    }
    snapshot: list[tuple[str, int, int]] = []
    for current_root, dirnames, filenames in os.walk(root):
        dirnames[:] = [name for name in dirnames if name not in ignored_dirs]
        current_root_path = Path(current_root)
        for filename in filenames:
            path = current_root_path / filename
            try:
                stat = path.stat()
            except OSError:
                continue
            snapshot.append(
                (
                    path.relative_to(root).as_posix(),
                    int(stat.st_size),
                    int(getattr(stat, "st_mtime_ns", int(stat.st_mtime * 1_000_000_000))),
                )
            )
    return json.dumps(sorted(snapshot), separators=(",", ":"))


def _generate(args: argparse.Namespace) -> int:
    cookie = _require_cookie(args.cookie)
    url = f"{_base_url(args.base_url)}/v1/ai-bom/applications/{parse.quote(args.application_id)}/generate"
    status, raw, _ = _request(
        method="POST",
        url=url,
        cookie=cookie,
        payload={
            "include_runtime": True,
            "include_policy": True,
            "force": bool(args.force),
        },
    )
    if status >= 400:
        raise RuntimeError(f"AI-BOM generate failed ({status}): {raw}")
    _write_output(output_path=args.output, content=raw)
    return 0


def _scan_once(args: argparse.Namespace) -> int:
    cookie = _require_cookie(args.cookie)
    target_path = str(Path(args.path).expanduser().resolve())
    application_id = _resolve_application_id(target_path, args.application_id)

    scan_url = f"{_base_url(args.base_url)}/v1/scans/local"
    scan_status, scan_raw, _ = _request(
        method="POST",
        url=scan_url,
        cookie=cookie,
        payload={
            "path": target_path,
            "application_id": application_id,
            "policy_id": (args.policy_id.strip() if args.policy_id else None),
        },
    )
    if scan_status >= 400:
        raise RuntimeError(f"Local scan failed ({scan_status}): {scan_raw}")
    scan_payload = json.loads(scan_raw) if scan_raw else {}

    generate_url = f"{_base_url(args.base_url)}/v1/ai-bom/applications/{parse.quote(application_id)}/generate"
    generate_status, generate_raw, _ = _request(
        method="POST",
        url=generate_url,
        cookie=cookie,
        payload={
            "scan_id": scan_payload.get("scan_id"),
            "include_runtime": True,
            "include_policy": True,
            "force": True,
        },
    )
    if generate_status >= 400:
        raise RuntimeError(f"AI-BOM generate failed ({generate_status}): {generate_raw}")
    generate_payload = json.loads(generate_raw) if generate_raw else {}

    if args.format:
        generated_document_id = str(
            ((generate_payload.get("document") or {}) if isinstance(generate_payload, dict) else {}).get("id") or ""
        ).strip()
        export_target = (
            f"/v1/ai-bom/documents/{parse.quote(generated_document_id)}/export/{args.format}"
            if generated_document_id
            else f"/v1/ai-bom/applications/{parse.quote(application_id)}/export/{args.format}"
        )
        export_query = parse.urlencode({"download": "true"})
        export_url = f"{_base_url(args.base_url)}{export_target}?{export_query}"
        export_status, export_raw, _ = _request(method="GET", url=export_url, cookie=cookie)
        if export_status >= 400:
            raise RuntimeError(f"AI-BOM export failed ({export_status}): {export_raw}")
        _write_output(output_path=args.output, content=export_raw)
        return 0

    _write_output(
        output_path=args.output,
        content=json.dumps(
            {
                "application_id": application_id,
                "scan": scan_payload,
                "ai_bom": generate_payload,
            },
            indent=2,
        ),
    )
    return 0


def _scan(args: argparse.Namespace) -> int:
    if not bool(args.watch):
        return _scan_once(args)

    target_path = str(Path(args.path).expanduser().resolve())
    last_fingerprint = ""
    first_run = True
    try:
        while True:
            current_fingerprint = _local_tree_fingerprint(target_path)
            if first_run or current_fingerprint != last_fingerprint:
                _scan_once(args)
                last_fingerprint = current_fingerprint
                first_run = False
            time.sleep(max(0.5, float(args.interval_seconds)))
    except KeyboardInterrupt:
        return 0


def _export(args: argparse.Namespace) -> int:
    cookie = _require_cookie(args.cookie)
    target = (
        f"/v1/ai-bom/documents/{parse.quote(args.document_id)}/export/{args.format}"
        if args.document_id
        else f"/v1/ai-bom/applications/{parse.quote(args.application_id)}/export/{args.format}"
    )
    query = parse.urlencode({"download": "true"})
    url = f"{_base_url(args.base_url)}{target}?{query}"
    status, raw, _ = _request(method="GET", url=url, cookie=cookie)
    if status >= 400:
        raise RuntimeError(f"AI-BOM export failed ({status}): {raw}")
    _write_output(output_path=args.output, content=raw)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="argorix-bom",
        description="Generate and export Argorix AI-BOM documents from the control-plane API.",
    )
    parser.add_argument("--base-url", required=True, help="Argorix API base URL, e.g. https://api.argorix.com")
    parser.add_argument(
        "--cookie",
        default=None,
        help="Control-plane session cookie. You can also set ARGORIX_SESSION_COOKIE.",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    generate_parser = subparsers.add_parser("generate", help="Generate or refresh the active AI-BOM for an application.")
    generate_parser.add_argument("--application-id", required=True)
    generate_parser.add_argument("--force", action="store_true")
    generate_parser.add_argument("--output", default=None, help="Optional path to write the JSON response.")
    generate_parser.set_defaults(handler=_generate)

    scan_parser = subparsers.add_parser(
        "scan",
        help="Run a local repository scan, generate AI-BOM, and optionally export a standard/reporting document.",
    )
    scan_parser.add_argument("path", help="Local repository or project path to scan.")
    scan_parser.add_argument(
        "--application-id",
        default=None,
        help="Optional AI application id. Defaults to a slug inferred from the scanned folder name.",
    )
    scan_parser.add_argument("--policy-id", default=None, help="Optional policy id for governance enrichment during scan.")
    scan_parser.add_argument(
        "--watch",
        action="store_true",
        help="Watch the local path and rerun scan + AI-BOM generation whenever files change.",
    )
    scan_parser.add_argument(
        "--interval-seconds",
        type=float,
        default=2.0,
        help="Polling interval for --watch mode.",
    )
    scan_parser.add_argument(
        "--format",
        default=None,
        choices=["cyclonedx", "spdx", "sarif", "markdown", "html"],
        help="Optional export format. If omitted, the command prints combined scan + AI-BOM JSON.",
    )
    scan_parser.add_argument("--output", default=None, help="Optional path to write the combined JSON or exported payload.")
    scan_parser.set_defaults(handler=_scan)

    export_parser = subparsers.add_parser("export", help="Export AI-BOM in a standard or reporting format.")
    export_target = export_parser.add_mutually_exclusive_group(required=True)
    export_target.add_argument("--application-id")
    export_target.add_argument("--document-id")
    export_parser.add_argument(
        "--format",
        required=True,
        choices=["cyclonedx", "spdx", "sarif", "markdown", "html"],
    )
    export_parser.add_argument("--output", default=None, help="Optional path to write the exported payload.")
    export_parser.set_defaults(handler=_export)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "cookie", None):
        args.cookie = next(
            (
                os.environ[name]
                for name in SESSION_COOKIE_ENV_VARS
                if os.environ.get(name, "").strip()
            ),
            "",
        )
    try:
        return int(args.handler(args))
    except Exception as exc:  # noqa: BLE001
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
