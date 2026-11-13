"""Browser-mediated authentication for the SEU platform."""

import time
from dataclasses import dataclass
from urllib.parse import urlparse

from seu_hpc.bridge import WebBridgeClient
from seu_hpc.errors import AuthenticationError, BridgeError
from seu_hpc.output import progress

PLATFORM_URL = "https://sc.seu.edu.cn/"
LOGIN_URL = "https://sc.seu.edu.cn/usr/login"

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

    def __init__(self, bridge: WebBridgeClient) -> None:
        self.bridge = bridge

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

    def login(self, wait_seconds: int = 300) -> AuthStatus:
        """Open the official login page and wait for user-driven authentication."""
        current = self.status()
        if current.logged_in:
            return current
        self.bridge.call("navigate", {"url": LOGIN_URL, "newTab": False})
        progress("请在浏览器中完成统一身份认证；CLI 不会读取或填写密码。")
        deadline = time.monotonic() + wait_seconds
        while time.monotonic() < deadline:
            time.sleep(2)
            current = self.status(open_page=False)
            if current.logged_in:
                progress("登录成功，继续执行。")
                return current
        raise AuthenticationError(
            "login_required",
            "登录尚未完成。完成浏览器认证后重新运行，或增加 --wait-seconds。",
        )

    def ensure(self, wait_seconds: int = 300) -> AuthStatus:
        """Ensure authentication before a command, opening login only if necessary."""
        return self.login(wait_seconds=wait_seconds)
