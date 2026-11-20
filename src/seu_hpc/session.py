"""Browser-mediated authentication for the SEU platform."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from seu_hpc.bridge import WebBridgeClient
from seu_hpc.credentials import Credentials, load_credentials
from seu_hpc.errors import AuthenticationError, BridgeError
from seu_hpc.output import progress

PLATFORM_URL = "https://sc.seu.edu.cn/"
SSO_URL = "https://auth.seu.edu.cn/dist/#/dist/main/login?service=https%3A%2F%2Fsc.seu.edu.cn"

_USERNAME_SELECTOR = 'input[placeholder="一卡通号/唯一ID"]'
_PASSWORD_SELECTOR = 'input[type="password"]'
_SUBMIT_SELECTOR = "button.login-button-pc"

_AUTO_LOGIN_TIMEOUT = 30.0
_SSO_FORM_TIMEOUT = 20.0

# The token is read and used only inside this same-origin page. It is never returned.
_IDENTITY_SCRIPT = r"""
(async () => {
  try {
    let token = null;
    const stored = localStorage.getItem("pro__Access-Token");
    if (stored) {
      try { token = JSON.parse(stored)?.value ?? stored; } catch { token = stored; }
    }
    const headers = {"Accept": "application/json"};
    if (token) headers["Authorization"] = token.startsWith("Bearer ") ? token : `Bearer ${token}`;
    const response = await fetch("/api/admin/system/user/get-permission-info", {
      credentials: "include", headers
    });
    const payload = await response.json();
    const result = payload.result ?? payload.data ?? {};
    const user = result.user ?? result;
    return JSON.stringify({
      httpStatus: response.status,
      code: payload.code,
      username: user.username ?? null
    });
  } catch (error) {
    return JSON.stringify({transportError: String(error)});
  }
})()
"""

_SSO_PROBE_SCRIPT = r"""
(() => {
  const visible = (element) => {
    const rect = element.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  };
  const inputs = [...document.querySelectorAll("input")].filter(visible);
  const has = (predicate) => inputs.some(predicate);
  return JSON.stringify({
    username: has((input) => (input.placeholder || "").includes("一卡通")),
    password: has((input) => input.type === "password"),
    sms: has((input) => (input.placeholder || "").includes("6位数字")),
    captcha: has((input) => {
      const placeholder = input.placeholder || "";
      return placeholder.includes("验证码") && !placeholder.includes("6位数字");
    })
  });
})()
"""


@dataclass(frozen=True)
class AuthStatus:
    """Minimal non-sensitive authentication state."""

    logged_in: bool
    username: str | None = None

    def as_dict(self) -> dict[str, str | bool | None]:
        """Return a serializable status object."""
        return {"logged_in": self.logged_in, "username": self.username}


class PlatformSession:
    """Reuse a real browser session without exporting its credentials."""

    def __init__(
        self,
        bridge: WebBridgeClient,
        *,
        credentials_loader: Callable[[], Credentials | None] = load_credentials,
    ) -> None:
        self.bridge = bridge
        self._credentials_loader = credentials_loader

    def status(self, open_page: bool = True) -> AuthStatus:
        """Check identity, distinguishing expiry from network failures."""
        if open_page:
            self.bridge.open_platform(PLATFORM_URL)
        url = self.bridge.current_url()
        if urlparse(url).hostname != "sc.seu.edu.cn":
            return AuthStatus(logged_in=False)
        result = self.bridge.evaluate(_IDENTITY_SCRIPT)
        if not isinstance(result, dict):
            raise BridgeError(
                "identity_invalid_response", "The identity check returned invalid data."
            )
        if result.get("transportError"):
            raise BridgeError("identity_check_failed", str(result["transportError"]))
        http_status = result.get("httpStatus")
        if http_status in {401, 403} or result.get("code") in {401, 403}:
            return AuthStatus(logged_in=False)
        if not isinstance(http_status, int) or http_status >= 500:
            raise BridgeError(
                "identity_service_unavailable", f"Identity HTTP status: {http_status}"
            )
        username = result.get("username")
        if result.get("code") == 0 and isinstance(username, str) and username:
            return AuthStatus(logged_in=True, username=username)
        return AuthStatus(logged_in=False)

    def login(self, wait_seconds: int = 0, *, force: bool = False) -> AuthStatus:
        """Reuse a session, try automatic SSO, then optionally wait for a human.

        With credentials configured the form is filled automatically. Without
        them the SSO page is opened, but the command returns immediately unless
        ``wait_seconds`` is positive.
        """
        if not force:
            current = self.status()
            if current.logged_in:
                return current
        credentials = self._credentials_loader()
        if credentials is not None:
            return self._sso_login(credentials, wait_seconds=wait_seconds)
        if wait_seconds > 0:
            return self._manual_login(wait_seconds)
        self.bridge.call("navigate", {"url": SSO_URL, "newTab": False})
        raise AuthenticationError(
            "login_required",
            "平台会话已失效，且未配置自动登录凭据。登录页已打开；完成后重新运行命令，"
            "或配置凭据让 CLI 自动恢复。",
        )

    def ensure(self, wait_seconds: int = 0) -> AuthStatus:
        """Ensure authentication before a command without blocking by default."""
        current = self.status()
        if current.logged_in:
            return current
        credentials = self._credentials_loader()
        if credentials is not None:
            return self._sso_login(credentials, wait_seconds=wait_seconds)
        if wait_seconds > 0:
            return self._manual_login(wait_seconds)
        raise AuthenticationError(
            "login_required",
            "平台会话已失效。请运行 `seu-hpc auth login` 完成认证；配置凭据后可直接自动恢复。",
        )

    def recover(self) -> AuthStatus:
        """Retry authentication once after an API-level 401/403."""
        credentials = self._credentials_loader()
        if credentials is None:
            raise AuthenticationError(
                "login_required",
                "平台会话已失效，且未配置自动登录凭据。请运行 `seu-hpc auth login` 完成认证。",
            )
        return self._sso_login(credentials, wait_seconds=0)

    def _sso_login(self, credentials: Credentials, wait_seconds: int = 0) -> AuthStatus:
        """Fill the SSO form and wait a bounded time for the platform redirect."""
        progress("正在通过统一认证登录…")
        self.bridge.call("navigate", {"url": SSO_URL, "newTab": False})
        existing = self._wait_for_sso_form()
        if existing is not None:
            return existing
        self.bridge.call("fill", {"selector": _USERNAME_SELECTOR, "value": credentials.username})
        self.bridge.call("fill", {"selector": _PASSWORD_SELECTOR, "value": credentials.password})
        self.bridge.call("click", {"selector": _SUBMIT_SELECTOR})
        return self._wait_for_login_result(wait_seconds)

    def _wait_for_sso_form(self, timeout: float = _SSO_FORM_TIMEOUT) -> AuthStatus | None:
        """Wait for the form, or return a session established by SSO redirect."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                current = self.status(open_page=False)
            except BridgeError:
                current = AuthStatus(logged_in=False)
            if current.logged_in:
                return current
            probe = self._probe_sso()
            if probe.get("username") and probe.get("password"):
                return None
            time.sleep(0.5)
        raise AuthenticationError(
            "sso_page_unavailable", "统一认证页面未在限定时间内就绪；请稍后重试。"
        )

    def _wait_for_login_result(self, wait_seconds: int) -> AuthStatus:
        deadline = time.monotonic() + _AUTO_LOGIN_TIMEOUT
        extended = False
        next_note = 0.0
        while time.monotonic() < deadline:
            try:
                current = self.status(open_page=False)
            except BridgeError:
                current = AuthStatus(logged_in=False)
            if current.logged_in:
                return current
            try:
                probe = self._probe_sso()
            except BridgeError:
                probe = {}
            if probe.get("sms"):
                if wait_seconds <= 0:
                    raise AuthenticationError(
                        "second_factor_required",
                        "本次统一认证需要短信二次验证。请在浏览器完成验证后重试，"
                        "或用 --wait-seconds 让命令等待。",
                    )
                if not extended:
                    deadline = max(deadline, time.monotonic() + wait_seconds)
                    extended = True
                    progress("需要短信二次验证：请在浏览器输入验证码，命令会继续等待。")
            elif probe.get("captcha"):
                raise AuthenticationError(
                    "captcha_required",
                    "本次登录要求图形验证码，自动登录无法完成；请在浏览器中手动登录。",
                )
            now = time.monotonic()
            if extended and now >= next_note:
                progress("仍在等待浏览器完成认证…")
                next_note = now + 15
            time.sleep(1)
        raise AuthenticationError(
            "auto_login_failed",
            "自动登录未在限定时间内完成。请运行 `seu-hpc auth login --wait-seconds 180` 手动完成。",
        )

    def _manual_login(self, wait_seconds: int) -> AuthStatus:
        self.bridge.call("navigate", {"url": SSO_URL, "newTab": False})
        progress("请在浏览器完成统一身份认证；CLI 不会保存你的密码。")
        deadline = time.monotonic() + wait_seconds
        next_note = time.monotonic() + 15
        while time.monotonic() < deadline:
            time.sleep(2)
            try:
                current = self.status(open_page=False)
            except BridgeError:
                current = AuthStatus(logged_in=False)
            if current.logged_in:
                progress("登录成功，继续执行。")
                return current
            if time.monotonic() >= next_note:
                remaining = max(0, int(deadline - time.monotonic()))
                progress(f"仍在等待登录，剩余约 {remaining} 秒…")
                next_note = time.monotonic() + 15
        raise AuthenticationError(
            "login_required",
            "登录尚未完成。完成浏览器认证后重新运行，或增加 --wait-seconds。",
        )

    def _probe_sso(self) -> dict[str, Any]:
        result = self.bridge.evaluate(_SSO_PROBE_SCRIPT)
        return result if isinstance(result, dict) else {}
