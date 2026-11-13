import json
import subprocess
import sys
from pathlib import Path


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "seu_hpc.cli", *args],
        check=False,
        capture_output=True,
        text=True,
        timeout=20,
    )


def test_dry_run_cli_outputs_json() -> None:
    config = Path(__file__).parents[1] / "examples" / "cpu-job.yaml"
    result = run_cli("job", "run", str(config), "--dry-run")
    payload = json.loads(result.stdout)
    assert result.returncode == 0
    assert payload["ok"] is True
    assert payload["data"]["dry_run"] is True


def test_live_pull_is_blocked_without_local_write(tmp_path: Path) -> None:
    target = tmp_path / "must-not-exist"
    result = run_cli("fs", "pull", "/remote/results", str(target))
    payload = json.loads(result.stdout)
    assert result.returncode != 0
    assert payload["error"]["code"] == "write_not_verified"
    assert not target.exists()


def test_invalid_daemon_is_rejected_before_network_access() -> None:
    result = run_cli("--daemon-url", "https://example.com", "queue", "list")
    payload = json.loads(result.stdout)
    assert result.returncode != 0
    assert payload["error"]["code"] == "invalid_daemon_url"
