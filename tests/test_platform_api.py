from typing import Any

import pytest

from seu_hpc.errors import AuthenticationError, SeuHpcError
from seu_hpc.platform_api import PlatformAPI
from seu_hpc.session import AuthStatus


class FakeSession:
    def __init__(self, result: dict[str, Any]) -> None:
        self.result = result
        self.calls = 0
        self.scripts: list[str] = []
        self.bridge = self

    def ensure(self) -> AuthStatus:
        self.calls += 1
        return AuthStatus(logged_in=True, username="test-user")

    def evaluate(self, code: str) -> dict[str, Any]:
        assert "localStorage" in code
        assert 'token.startsWith("Bearer ") ? token : `Bearer ${token}`' in code
        self.scripts.append(code)
        return self.result


def test_queue_read_unwraps_result() -> None:
    session = FakeSession({"httpStatus": 200, "payload": {"code": 0, "result": ["cpu"]}})
    api = PlatformAPI(session)  # type: ignore[arg-type]
    assert api.list_queues() == ["cpu"]
    assert session.calls == 1


def test_job_list_uses_current_account_endpoint() -> None:
    result = {"list": [], "total": 0}
    session = FakeSession({"httpStatus": 200, "payload": {"code": 0, "result": result}})
    assert PlatformAPI(session).list_jobs() == result  # type: ignore[arg-type]
    assert "/api/job/job/dashboard/getMyJobPage" in session.scripts[0]


def test_unauthorized_api_read_has_specific_error() -> None:
    session = FakeSession({"httpStatus": 401, "payload": {"code": 401}})
    with pytest.raises(AuthenticationError):
        PlatformAPI(session).list_jobs()  # type: ignore[arg-type]


def test_platform_error_does_not_look_like_success() -> None:
    session = FakeSession({"httpStatus": 200, "payload": {"code": 1, "message": "failed"}})
    with pytest.raises(SeuHpcError, match="failed"):
        PlatformAPI(session).list_queues()  # type: ignore[arg-type]


def test_only_known_platform_read_prefix_is_allowed() -> None:
    session = FakeSession({})
    with pytest.raises(ValueError):
        PlatformAPI(session)._get("https://example.com")  # type: ignore[arg-type]
    assert session.calls == 0
