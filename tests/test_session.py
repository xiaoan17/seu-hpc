from typing import Any

from seu_hpc.session import PlatformSession


class FakeBridge:
    def __init__(self, result: dict[str, Any], url: str = "https://sc.seu.edu.cn/home") -> None:
        self.result = result
        self.url = url
        self.opened = False

    def open_platform(self, url: str) -> None:
        self.opened = True

    def current_url(self) -> str:
        return self.url

    def evaluate(self, code: str) -> dict[str, Any]:
        assert "return JSON.stringify" in code
        assert "httpStatus" in code
        assert 'token.startsWith("Bearer ") ? token : `Bearer ${token}`' in code
        return self.result


def test_valid_identity() -> None:
    bridge = FakeBridge({"httpStatus": 200, "code": 0, "username": "test-user"})
    status = PlatformSession(bridge).status()  # type: ignore[arg-type]
    assert status.logged_in
    assert status.username == "test-user"
    assert bridge.opened


def test_expired_session() -> None:
    bridge = FakeBridge({"httpStatus": 401, "code": 401})
    assert not PlatformSession(bridge).status().logged_in  # type: ignore[arg-type]


def test_external_sso_page_is_not_an_api_failure() -> None:
    bridge = FakeBridge({}, url="https://idp.seu.edu.cn/login")
    assert not PlatformSession(bridge).status(open_page=False).logged_in  # type: ignore[arg-type]


def test_token_does_not_leave_identity_script() -> None:
    bridge = FakeBridge({"httpStatus": 200, "code": 0, "username": "test-user"})
    PlatformSession(bridge).status()  # type: ignore[arg-type]
    assert "username" in bridge.result
    assert "token" not in bridge.result
