from __future__ import annotations

from collections.abc import Iterator
from http.client import HTTPConnection, HTTPResponse, HTTPSConnection
import json
import time
from typing import Any
from urllib import parse

DEFAULT_RETRY_STATUS_CODES = frozenset({408, 429, 500, 502, 503, 504})


class ArgorixError(RuntimeError):
    """Raised when the Argorix control plane rejects or fails a request."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        response_body: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.response_body = response_body


class StreamEvent:
    """A single Server-Sent Event emitted by an Argorix streaming endpoint."""

    __slots__ = ("event", "data")

    def __init__(self, event: str, data: dict[str, Any]) -> None:
        self.event = event
        self.data = data

    def __repr__(self) -> str:
        return f"StreamEvent(event={self.event!r}, data={self.data!r})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, StreamEvent):
            return NotImplemented
        return self.event == other.event and self.data == other.data


def normalize_base_url(base_url: str) -> str:
    """Strip trailing slashes and a trailing ``/v1`` so callers can pass either form."""
    normalized = (base_url or "").strip().rstrip("/")
    if normalized.endswith("/v1"):
        normalized = normalized[: -len("/v1")]
    return normalized


class HttpTransport:
    """Minimal dependency-free HTTP transport with retries and SSE support."""

    def __init__(
        self,
        *,
        base_url: str,
        app_api_key: str,
        user_agent: str,
        timeout_seconds: float = 10.0,
        max_retries: int = 2,
        retry_backoff_seconds: float = 0.5,
        retry_status_codes: set[int] | None = None,
    ) -> None:
        self.base_url = normalize_base_url(base_url)
        if not self.base_url:
            raise ValueError("base_url is required.")
        self.app_api_key = (app_api_key or "").strip()
        if not self.app_api_key:
            raise ValueError("app_api_key is required.")
        self.user_agent = user_agent
        self.timeout_seconds = float(timeout_seconds)
        self.max_retries = max(0, int(max_retries))
        self.retry_backoff_seconds = max(0.0, float(retry_backoff_seconds))
        self.retry_status_codes = set(retry_status_codes or DEFAULT_RETRY_STATUS_CODES)

    def _headers(self, *, accept: str, with_body: bool) -> dict[str, str]:
        headers = {
            "Accept": accept,
            "Authorization": f"Bearer {self.app_api_key}",
            "User-Agent": self.user_agent,
        }
        if with_body:
            headers["Content-Type"] = "application/json"
        return headers

    def _connect(self, url: str) -> tuple[Any, str]:
        parsed = parse.urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ArgorixError(f"Unsupported Argorix endpoint URL: {url}")
        request_path = parsed.path or "/"
        if parsed.query:
            request_path = f"{request_path}?{parsed.query}"
        connection_cls = HTTPSConnection if parsed.scheme == "https" else HTTPConnection
        return (
            connection_cls(parsed.hostname, parsed.port, timeout=self.timeout_seconds),
            request_path,
        )

    def should_retry(self, status_code: int | None) -> bool:
        return status_code is not None and status_code in self.retry_status_codes

    def sleep_before_retry(self, attempt: int) -> None:
        if self.retry_backoff_seconds <= 0:
            return
        time.sleep(self.retry_backoff_seconds * (2 ** max(0, attempt - 1)))

    def request_json(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        last_error: ArgorixError | None = None
        for attempt in range(self.max_retries + 1):
            connection, request_path = self._connect(url)
            body = json.dumps(payload).encode("utf-8") if payload is not None else None
            try:
                connection.request(
                    method.upper(),
                    request_path,
                    body=body,
                    headers=self._headers(accept="application/json", with_body=body is not None),
                )
                response: HTTPResponse = connection.getresponse()
                raw = response.read().decode("utf-8")
                if response.status >= 400:
                    error = ArgorixError(
                        f"HTTP {response.status} calling {url}: {raw}",
                        status_code=response.status,
                        response_body=raw,
                    )
                    if attempt < self.max_retries and self.should_retry(response.status):
                        last_error = error
                        self.sleep_before_retry(attempt + 1)
                        continue
                    raise error
                return json.loads(raw) if raw else {}
            except OSError as exc:
                error = ArgorixError(f"Unable to call {url}: {exc}")
                if attempt < self.max_retries:
                    last_error = error
                    self.sleep_before_retry(attempt + 1)
                    continue
                raise error from exc
            finally:
                connection.close()
        if last_error is not None:
            raise last_error
        raise ArgorixError(f"Unexpected request failure calling {url}")

    def stream_sse(self, path: str, payload: dict[str, Any]) -> Iterator[StreamEvent]:
        """POST ``payload`` and yield decoded SSE events until the stream closes.

        Retries only cover connection setup and the response status line; once the
        first byte of the event stream has been consumed the stream is not replayed.
        """
        url = f"{self.base_url}{path}"
        last_error: ArgorixError | None = None
        for attempt in range(self.max_retries + 1):
            connection, request_path = self._connect(url)
            body = json.dumps(payload).encode("utf-8")
            try:
                connection.request(
                    "POST",
                    request_path,
                    body=body,
                    headers=self._headers(accept="text/event-stream", with_body=True),
                )
                response: HTTPResponse = connection.getresponse()
                if response.status >= 400:
                    raw = response.read().decode("utf-8")
                    error = ArgorixError(
                        f"HTTP {response.status} calling {url}: {raw}",
                        status_code=response.status,
                        response_body=raw,
                    )
                    if attempt < self.max_retries and self.should_retry(response.status):
                        last_error = error
                        connection.close()
                        self.sleep_before_retry(attempt + 1)
                        continue
                    raise error
            except OSError as exc:
                connection.close()
                error = ArgorixError(f"Unable to call {url}: {exc}")
                if attempt < self.max_retries:
                    last_error = error
                    self.sleep_before_retry(attempt + 1)
                    continue
                raise error from exc
            except BaseException:
                connection.close()
                raise

            try:
                yield from _iter_sse_events(response)
            finally:
                connection.close()
            return
        if last_error is not None:
            raise last_error
        raise ArgorixError(f"Unexpected request failure calling {url}")


def _iter_sse_events(response: HTTPResponse) -> Iterator[StreamEvent]:
    event_name = "message"
    data_lines: list[str] = []
    for raw_line in response:
        line = raw_line.decode("utf-8").rstrip("\r\n")
        if line == "":
            if data_lines:
                yield StreamEvent(event_name, _decode_sse_data("\n".join(data_lines)))
            event_name = "message"
            data_lines = []
            continue
        if line.startswith(":"):
            continue
        field, _, value = line.partition(":")
        value = value[1:] if value.startswith(" ") else value
        if field == "event":
            event_name = value
        elif field == "data":
            data_lines.append(value)
    if data_lines:
        yield StreamEvent(event_name, _decode_sse_data("\n".join(data_lines)))


def _decode_sse_data(raw: str) -> dict[str, Any]:
    try:
        decoded = json.loads(raw)
    except json.JSONDecodeError:
        return {"raw": raw}
    return decoded if isinstance(decoded, dict) else {"raw": decoded}
