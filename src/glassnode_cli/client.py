"""HTTP client wrapper for the Glassnode API."""

from __future__ import annotations

import json
from typing import Any, Callable
from urllib import error, parse, request

from glassnode_cli.models import CLIError

Transport = Callable[[str, str, dict[str, str]], tuple[int, dict[str, str], bytes]]


def default_transport(url: str, method: str, headers: dict[str, str]) -> tuple[int, dict[str, str], bytes]:
    """Execute a network request with urllib.

    Args:
        url: The fully qualified URL.
        method: The HTTP method.
        headers: Request headers.

    Returns:
        A tuple containing the status code, response headers, and response body.
    """

    req = request.Request(url=url, method=method, headers=headers)
    with request.urlopen(req, timeout=30) as response:
        status = response.getcode()
        response_headers = dict(response.headers.items())
        body = response.read()
    return status, response_headers, body


class GlassnodeClient:
    """Minimal API client for metadata and metric fetches."""

    def __init__(self, base_url: str, api_key: str | None, transport: Transport | None = None) -> None:
        """Initialize the client.

        Args:
            base_url: API base URL.
            api_key: Optional Glassnode API key.
            transport: Optional transport override for tests.
        """

        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.transport = transport or default_transport

    def get(self, path: str, params: dict[str, Any] | None = None, requires_key: bool = True) -> Any:
        """Execute a GET request.

        Args:
            path: API path starting with `/`.
            params: Query parameters.
            requires_key: Whether the endpoint requires an API key.

        Returns:
            Decoded JSON data.
        """

        if requires_key and not self.api_key:
            raise CLIError(
                "Missing API key. Set GLASSNODE_API_KEY, pass --api-key, or store it in ~/.glassnode/config.json.",
                code="UNAUTHORIZED",
                status=401,
            )

        query = self._encode_params(params or {})
        url = f"{self.base_url}{path}"
        if query:
            url = f"{url}?{query}"

        headers = {"Accept": "application/json"}
        if self.api_key:
            headers["X-Api-Key"] = self.api_key

        try:
            status, response_headers, body = self.transport(url, "GET", headers)
        except error.HTTPError as exc:
            status = exc.code
            response_headers = dict(exc.headers.items())
            body = exc.read()
        except error.URLError as exc:
            raise CLIError(f"Network error: {exc.reason}", code="NETWORK_ERROR") from exc

        return self._decode_response(status, response_headers, body)

    def fetch_assets(self) -> Any:
        """Fetch supported assets metadata."""

        return self.get("/v1/metadata/assets")

    def fetch_metrics(self) -> Any:
        """Fetch all metrics metadata."""

        return self.get("/v1/metadata/metrics")

    def fetch_metric_metadata(self, path: str) -> Any:
        """Fetch metadata for a single metric path."""

        return self.get("/v1/metadata/metric", params={"path": path})

    def fetch_metric(self, path: str, params: dict[str, Any]) -> Any:
        """Fetch a concrete metric series."""

        return self.get(f"/v1/metrics/{path.lstrip('/')}", params=params)

    @staticmethod
    def _encode_params(params: dict[str, Any]) -> str:
        """Encode query params for the API.

        Args:
            params: Query parameters.

        Returns:
            URL-encoded query string.
        """

        pairs: list[tuple[str, str]] = []
        for key, value in params.items():
            if value is None:
                continue
            if isinstance(value, bool):
                pairs.append((key, "true" if value else "false"))
                continue
            if isinstance(value, (list, tuple)):
                for item in value:
                    pairs.append((key, str(item)))
                continue
            pairs.append((key, str(value)))
        return parse.urlencode(pairs, doseq=True)

    @staticmethod
    def _decode_response(status: int, headers: dict[str, str], body: bytes) -> Any:
        """Decode a JSON response or raise a structured CLI error."""

        payload_text = body.decode("utf-8") if body else ""
        rate_meta = {
            "limit": headers.get("x-rate-limit-limit"),
            "remaining": headers.get("x-rate-limit-remaining"),
            "reset": headers.get("x-rate-limit-reset"),
        }

        if 200 <= status < 300:
            if not payload_text:
                return None
            try:
                return json.loads(payload_text)
            except json.JSONDecodeError as exc:
                raise CLIError("Upstream response was not valid JSON.", code="INVALID_RESPONSE", status=status) from exc

        message = f"Glassnode API returned HTTP {status}."
        code = "UNKNOWN"
        details: dict[str, Any] = {"rate_limit": rate_meta}

        try:
            parsed = json.loads(payload_text) if payload_text else {}
        except json.JSONDecodeError:
            parsed = {}

        if isinstance(parsed, dict):
            message = str(parsed.get("error") or parsed.get("message") or message)
            if status == 401:
                code = "UNAUTHORIZED"
            elif status == 402:
                code = "CREDITS_EXHAUSTED"
            elif status == 404:
                code = "NOT_FOUND"
            elif status == 429:
                code = "RATE_LIMITED"
            elif status >= 500:
                code = "SERVER_ERROR"
            details["upstream"] = parsed
        elif status == 429:
            code = "RATE_LIMITED"
        elif status == 401:
            code = "UNAUTHORIZED"

        raise CLIError(message, code=code, status=status, details=details)
