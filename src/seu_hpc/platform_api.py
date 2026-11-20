"""Same-origin SEU platform API reads through the authorized browser page."""

import json
from typing import Any
from urllib.parse import urlencode

from seu_hpc.errors import AuthenticationError, BridgeError, SeuHpcError
from seu_hpc.session import PlatformSession

_FETCH_SCRIPT = r"""
(async () => {
  const path = JSON.parse(__PATH__);
  try {
    let token = null;
    const stored = localStorage.getItem("pro__Access-Token");
    if (stored) {
      try { token = JSON.parse(stored)?.value ?? stored; } catch { token = stored; }
    }
    const headers = {"Accept": "application/json"};
    if (token) headers["Authorization"] = token.startsWith("Bearer ") ? token : `Bearer ${token}`;
    const response = await fetch(path, {credentials: "include", headers});
    const text = await response.text();
    let payload;
    try { payload = JSON.parse(text); } catch { payload = {message: text.slice(0, 1000)}; }
    return JSON.stringify({httpStatus: response.status, payload});
  } catch (error) {
    return JSON.stringify({transportError: String(error)});
  }
})()
"""


class PlatformAPI:
    """Isolate the portal's private HTTP contract from Slurm workflows."""

    def __init__(self, session: PlatformSession) -> None:
        self.session = session

    def _get(self, path: str, params: dict[str, str | int] | None = None) -> Any:
        """Perform an authenticated GET without exporting its token."""
        if not path.startswith("/api/"):
            raise ValueError("Only platform /api/ read paths are accepted")
        self.session.ensure()
        query = "?" + urlencode(params) if params else ""
        script = _FETCH_SCRIPT.replace("__PATH__", json.dumps(json.dumps(path + query)))
        result = self._evaluate(script)
        status = result.get("httpStatus")
        if status in {401, 403}:
            self.session.recover()
            result = self._evaluate(script)
            status = result.get("httpStatus")
            if status in {401, 403}:
                raise AuthenticationError("session_expired", "平台会话已失效，请重新完成认证。")
        payload = result.get("payload")
        if not isinstance(status, int) or status >= 400:
            raise SeuHpcError("api_http_error", f"Platform API HTTP status: {status}")
        if not isinstance(payload, dict):
            raise SeuHpcError("api_invalid_payload", "Platform API did not return a JSON object.")
        code = payload.get("code")
        if code not in {0, None} or payload.get("success") is False:
            message = payload.get("message") or payload.get("msg") or "Platform API error"
            raise SeuHpcError("api_error", str(message))
        return payload.get("result", payload.get("data"))

    def _evaluate(self, script: str) -> dict[str, Any]:
        result = self.session.bridge.evaluate(script)
        if not isinstance(result, dict):
            raise BridgeError("api_invalid_response", "The platform API returned invalid data.")
        if result.get("transportError"):
            raise BridgeError("api_transport_failed", str(result["transportError"]))
        return result

    def list_queues(self) -> Any:
        """Read queue names visible to the current account."""
        return self._get("/api/job/job/slurm-job/getQueueNameList")

    def list_jobs(self, page_no: int = 1, page_size: int = 20) -> Any:
        """Read one bounded page of the current account's jobs."""
        if page_no < 1 or not 1 <= page_size <= 100:
            raise ValueError("page_no must be positive and page_size must be between 1 and 100")
        return self._get(
            "/api/job/job/dashboard/getMyJobPage",
            {"pageNo": page_no, "pageSize": page_size},
        )

    def get_job(self, job_id: int) -> Any:
        """Read one job's details by its platform identifier."""
        if job_id < 1:
            raise ValueError("job_id must be positive")
        return self._get("/api/job/job/slurm-job/get", {"id": job_id})

    def list_ssh_hosts(self, username: str) -> Any:
        """Read WebSSH hosts assigned to the current account."""
        if not username or any(char in username for char in "\r\n\x00"):
            raise ValueError("A valid platform username is required")
        return self._get("/api/admin/system/ssh-host/list-by-user", {"username": username})
