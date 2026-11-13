"""Read-only diagnostics through the platform's browser WebSSH channel."""

import json
import re
import uuid
from dataclasses import dataclass

from seu_hpc.errors import BridgeError
from seu_hpc.session import PlatformSession

_ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\))")

_WEBSHELL_SCRIPT = r"""
(async () => {
  const command = JSON.parse(__COMMAND__);
  const hostId = JSON.parse(__HOST_ID__);
  const marker = JSON.parse(__MARKER__);
  const timeoutMs = JSON.parse(__TIMEOUT__);
  return await new Promise((resolve) => {
    let output = "";
    let settled = false;
    let socket;
    const finish = (value) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      if (socket) socket.close();
      resolve(JSON.stringify(value));
    };
    const timer = setTimeout(() => finish({transportError: "WebSSH command timed out"}), timeoutMs);
    try {
      let token = null;
      const stored = localStorage.getItem("pro__Access-Token");
      if (stored) {
        try { token = JSON.parse(stored)?.value ?? stored; } catch { token = stored; }
      }
      if (!token) return finish({transportError: "No platform session token in browser"});
      const params = new URLSearchParams({
        Rows: "40", Cols: "120", Authorization: `Bearer ${token}`
      });
      if (hostId) params.set("NodeId", hostId);
      const base = `${location.origin}/finder/v2`.replace("https://", "wss://");
      socket = new WebSocket(`${base}/webshell?${params}`);
      socket.binaryType = "arraybuffer";
      socket.onopen = () => socket.send(JSON.stringify({
        type: "input",
        data: `${command}\nprintf '\\n${marker}:%s\\n' "$?"\n`
      }));
      socket.onmessage = async (event) => {
        let chunk = "";
        if (event.data instanceof Blob) chunk = await event.data.text();
        else if (typeof event.data === "string") chunk = event.data;
        else chunk = new TextDecoder().decode(event.data);
        output += chunk;
        if (output.length > 1000000) {
          return finish({transportError: "WebSSH output exceeded limit"});
        }
        const match = output.match(new RegExp(`${marker}:(\\d+)`));
        if (match) finish({exitCode: Number(match[1]), output: output.slice(0, match.index)});
      };
      socket.onerror = () => finish({transportError: "WebSSH connection failed"});
      socket.onclose = () => {
        if (!settled && output.length === 0) {
          finish({transportError: "WebSSH closed before output"});
        }
      };
    } catch (error) {
      finish({transportError: String(error)});
    }
  });
})()
"""


@dataclass(frozen=True)
class ShellResult:
    """Bounded result of a remote shell command."""

    exit_code: int
    output: str

    def as_dict(self) -> dict[str, int | str]:
        """Return a serializable result."""
        return {"exit_code": self.exit_code, "output": _ANSI.sub("", self.output)}


class WebShellExecutor:
    """Execute selected commands without exporting the browser token."""

    def __init__(self, session: PlatformSession) -> None:
        self.session = session

    def run(self, command: str, timeout_seconds: int = 30, host_id: str = "") -> ShellResult:
        """Run a command assembled by the application, not by untrusted YAML fields."""
        if not command or "\x00" in command or not 1 <= timeout_seconds <= 300:
            raise ValueError("A nonempty command and timeout between 1 and 300 are required")
        if host_id and not re.fullmatch(r"[A-Za-z0-9_.-]+", host_id):
            raise ValueError("Invalid WebSSH host identifier")
        self.session.ensure()
        marker = f"__SEU_HPC_{uuid.uuid4().hex}__"
        script = (
            _WEBSHELL_SCRIPT.replace("__COMMAND__", json.dumps(json.dumps(command)))
            .replace("__HOST_ID__", json.dumps(json.dumps(host_id)))
            .replace("__MARKER__", json.dumps(json.dumps(marker)))
            .replace("__TIMEOUT__", json.dumps(str(timeout_seconds * 1000)))
        )
        result = self.session.bridge.evaluate(script)
        if not isinstance(result, dict):
            raise BridgeError("webshell_invalid_response", "WebSSH returned invalid data.")
        if result.get("transportError"):
            raise BridgeError("webshell_failed", str(result["transportError"]))
        return ShellResult(exit_code=int(result["exitCode"]), output=str(result.get("output", "")))

    def probe(self) -> dict[str, int | str]:
        """Run only non-mutating identity and Slurm discovery commands."""
        command = 'whoami; hostname; pwd; command -v sbatch; sinfo; squeue -u "$USER"'
        return self.run(command, timeout_seconds=45).as_dict()
