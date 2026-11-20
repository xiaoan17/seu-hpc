import time
from typing import Any

import pytest

import seu_hpc.session as session_module
from seu_hpc.credentials import Credentials
from seu_hpc.errors import AuthenticationError
from seu_hpc.session import SSO_URL, PlatformSession

VALID = {"httpStatus": 200, "code": 0, "username": "test-user"}
EXPIRED = {"httpStatus": 401, "code": 401}


class FakeBridge:
    def __init__(
        self,
        identity: dict[str, Any] | None = None,
        url: str = "https://sc.seu.edu.cn/home",
        *,
        second_factor: bool = False,
        captcha: bool = False,
    ) -> None:
        self.identity = dict(identity) if identity is not None else dict(EXPIRED)
        self.url = url
        self.second_factor = second_factor
        self.captcha = captcha
        self.opened = False
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def open_platform(self, url: str) -> None:
        self.opened = True

    def current_url(self) -> str:
        return self.url

    def evaluate(self, code: str) -> Any:
        if "6位数字" in code:
            return {
                "username": True,
                "password": True,
                "sms": self.second_factor,
                "captcha": self.captcha,
            }
        assert "return JSON.stringify" in code
        assert "httpStatus" in code
        assert 'token.startsWith("Bearer ") ? token : `Bearer ${token}`' in code
        return self.identity

    def call(self, action: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = args or {}
        self.calls.append((action, payload))
        if action == "navigate":
            self.url = str(payload["url"])
        elif action == "click":
            if self.second_factor or self.captcha:
                self.url = SSO_URL
            else:
                self.url = "https://sc.seu.edu.cn/home"
                self.identity = dict(VALID)
        return {"success": True}


class NoSleep:
    """Fail the test instead of silently blocking for seconds."""

    monotonic = staticmethod(time.monotonic)

    @staticmethod
    def sleep(seconds: float) -> None:
        raise AssertionError(f"unexpected sleep({seconds})")


def test_valid_identity() -> None:
    bridge = FakeBridge(VALID)
    status = PlatformSession(bridge).status()  # type: ignore[arg-type]
    assert status.logged_in
    assert status.username == "test-user"
    assert bridge.opened


def test_expired_session() -> None:
    bridge = FakeBridge()
    assert not PlatformSession(bridge).status().logged_in  # type: ignore[arg-type]


def test_external_sso_page_is_not_an_api_failure() -> None:
    bridge = FakeBridge({}, url="https://idp.seu.edu.cn/login")
    assert not PlatformSession(bridge).status(open_page=False).logged_in  # type: ignore[arg-type]


def test_token_does_not_leave_identity_script() -> None:
    bridge = FakeBridge(VALID)
    PlatformSession(bridge).status()  # type: ignore[arg-type]
    assert "username" in bridge.identity
    assert "token" not in bridge.identity


def test_ensure_reuses_existing_session() -> None:
    bridge = FakeBridge(VALID)
    session = PlatformSession(bridge, credentials_loader=lambda: None)  # type: ignore[arg-type]
    assert session.ensure().logged_in
    assert bridge.calls == []


def test_ensure_auto_logs_in_with_credentials() -> None:
    bridge = FakeBridge()
    session = PlatformSession(  # type: ignore[arg-type]
        bridge, credentials_loader=lambda: Credentials("test-user", "secret")
    )

    status = session.ensure()

    assert status.logged_in
    assert [action for action, _ in bridge.calls] == ["navigate", "fill", "fill", "click"]
    assert bridge.calls[1][1]["value"] == "test-user"
    assert bridge.calls[2][1]["value"] == "secret"


def test_ensure_without_credentials_fails_fast() -> None:
    bridge = FakeBridge()
    session = PlatformSession(bridge, credentials_loader=lambda: None)  # type: ignore[arg-type]

    with pytest.raises(AuthenticationError) as error:
        session.ensure()

    assert error.value.code == "login_required"
    assert not any(action == "fill" for action, _ in bridge.calls)


def test_ensure_does_not_sleep_when_second_factor_appears(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bridge = FakeBridge(second_factor=True)
    monkeypatch.setattr(session_module, "time", NoSleep)
    session = PlatformSession(  # type: ignore[arg-type]
        bridge, credentials_loader=lambda: Credentials("test-user", "secret")
    )

    with pytest.raises(AuthenticationError) as error:
        session.ensure()

    assert error.value.code == "second_factor_required"
    assert "短信二次验证" in error.value.message


def test_login_without_credentials_opens_sso_page() -> None:
    bridge = FakeBridge()
    session = PlatformSession(bridge, credentials_loader=lambda: None)  # type: ignore[arg-type]

    with pytest.raises(AuthenticationError) as error:
        session.login()

    assert error.value.code == "login_required"
    assert bridge.calls == [("navigate", {"url": SSO_URL, "newTab": False})]


def test_force_login_ignores_a_valid_session() -> None:
    bridge = FakeBridge(VALID)
    session = PlatformSession(  # type: ignore[arg-type]
        bridge, credentials_loader=lambda: Credentials("test-user", "secret")
    )

    assert session.login(force=True).logged_in
    assert [action for action, _ in bridge.calls] == ["navigate", "fill", "fill", "click"]


def test_captcha_is_reported_as_a_manual_step(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bridge = FakeBridge(captcha=True)
    monkeypatch.setattr(session_module, "time", NoSleep)
    session = PlatformSession(  # type: ignore[arg-type]
        bridge, credentials_loader=lambda: Credentials("test-user", "secret")
    )

    with pytest.raises(AuthenticationError) as error:
        session.ensure()

    assert error.value.code == "captcha_required"
