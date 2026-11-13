"""Typed client for the local Kimi WebBridge daemon."""

import json
from typing import Any
from urllib.parse import urlparse

import httpx

from seu_hpc.errors import BridgeError


class WebBridgeClient:
    """Call the local browser bridge without accessing browser credentials."""

    def __init__(
        self,
        daemon_url: str = "http://127.0.0.1:10086",
        session: str = "seu",
        timeout_seconds: float = 30.0,
    ) -> None:
        parsed = urlparse(daemon_url)
        if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"}:
            raise BridgeError("invalid_daemon_url", "Only a local HTTP WebBridge URL is allowed.")
        self.daemon_url = daemon_url.rstrip("/")
        self.session = session
        self.timeout_seconds = timeout_seconds

    def call(self, action: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        """Execute one bridge action and return its data object."""
        request = {"action": action, "args": args or {}, "session": self.session}
        try:
            response = httpx.post(
                f"{self.daemon_url}/command",
                json=request,
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
            envelope = response.json()
        except httpx.ConnectError as exc:
            raise BridgeError(
                "bridge_unavailable",
                "Kimi WebBridge is unavailable. Start it with kimi-webbridge start.",
            ) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise BridgeError("bridge_request_failed", str(exc)) from exc
        if not isinstance(envelope, dict):
            raise BridgeError(
                "bridge_invalid_response", "The bridge returned a non-object response."
            )
        if not envelope.get("ok"):
            error = envelope.get("error", {})
            if not isinstance(error, dict):
                error = {}
            raise BridgeError(
                str(error.get("code", "bridge_command_failed")),
                str(error.get("message", f"Bridge action failed: {action}")),
            )
        data = envelope.get("data", {})
        if not isinstance(data, dict):
            return {"value": data}
        return data

    def evaluate(self, code: str) -> Any:
        """Evaluate bounded JavaScript in the current platform page."""
        result = self.call("evaluate", {"code": code})
        value = result.get("value")
        if isinstance(value, str):
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return value
        return value

    def current_url(self) -> str:
        """Return the current tab URL without reading page data."""
        return str(self.call("snapshot", {"format": "aria", "max_chars": 1000}).get("url", ""))

    def open_platform(self, url: str) -> None:
        """Reuse the platform tab or create one for this CLI session."""
        try:
            found = self.call("find_tab", {"url": url})
            current = str(found.get("url", ""))
            if urlparse(current).hostname != urlparse(url).hostname:
                self.call("navigate", {"url": url, "newTab": False})
            return
        except BridgeError as exc:
            if "no tab" not in exc.message.lower() and "not found" not in exc.message.lower():
                raise
        self.call("navigate", {"url": url, "newTab": True, "group_title": "SEU HPC CLI"})
