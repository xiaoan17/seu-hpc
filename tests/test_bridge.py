from typing import Any

import httpx
import pytest

from seu_hpc.bridge import WebBridgeClient
from seu_hpc.errors import BridgeError


def test_rejects_nonlocal_daemon() -> None:
    with pytest.raises(BridgeError, match="local HTTP"):
        WebBridgeClient("https://example.com")


def test_call_returns_data(monkeypatch: pytest.MonkeyPatch) -> None:
    def post(*args: Any, **kwargs: Any) -> httpx.Response:
        request = httpx.Request("POST", "http://127.0.0.1:10086/command")
        return httpx.Response(200, json={"ok": True, "data": {"success": True}}, request=request)

    monkeypatch.setattr(httpx, "post", post)
    assert WebBridgeClient().call("test") == {"success": True}


def test_call_preserves_bridge_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def post(*args: Any, **kwargs: Any) -> httpx.Response:
        request = httpx.Request("POST", "http://127.0.0.1:10086/command")
        return httpx.Response(
            200,
            json={"ok": False, "error": {"code": "not_logged_in", "message": "login required"}},
            request=request,
        )

    monkeypatch.setattr(httpx, "post", post)
    with pytest.raises(BridgeError) as caught:
        WebBridgeClient().call("test")
    assert caught.value.code == "not_logged_in"


def test_connection_failure_is_not_login_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    def post(*args: Any, **kwargs: Any) -> httpx.Response:
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(httpx, "post", post)
    with pytest.raises(BridgeError) as caught:
        WebBridgeClient().call("test")
    assert caught.value.code == "bridge_unavailable"
