"""Atomic, credential-free state for recoverable job runs."""

import json
import os
import tempfile
import uuid
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from platformdirs import user_state_path

from seu_hpc.errors import SeuHpcError


@dataclass(frozen=True)
class RunState:
    """Persistent state for one logical submission."""

    run_id: str
    phase: str
    config_hash: str
    created_at: str
    updated_at: str
    remote_workdir: str | None = None
    job_id: int | None = None

    def transition(self, phase: str, **changes: Any) -> "RunState":
        """Return a new state with an updated phase and timestamp."""
        return replace(self, phase=phase, updated_at=_now(), **changes)


def new_run(config_hash: str) -> RunState:
    """Create a new run before any remote write occurs."""
    timestamp = _now()
    return RunState(
        run_id=str(uuid.uuid4()),
        phase="CREATED",
        config_hash=config_hash,
        created_at=timestamp,
        updated_at=timestamp,
    )


def state_path(run_id: str) -> Path:
    """Return a safe per-run state path."""
    _validate_run_id(run_id)
    return user_state_path("seu-hpc") / "runs" / f"{run_id}.json"


def save_state(state: RunState) -> Path:
    """Atomically save non-sensitive state with user-only permissions."""
    path = state_path(state.run_id)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    descriptor, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(asdict(state), handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise
    return path


def load_state(run_id: str) -> RunState:
    """Load and validate a saved run state."""
    path = state_path(run_id)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Run state is not an object")
        allowed = set(RunState.__dataclass_fields__)
        if set(payload) != allowed:
            raise ValueError("Run state fields do not match this CLI version")
        return RunState(**payload)
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        raise SeuHpcError("invalid_run_state", f"Cannot load run state {run_id}: {exc}") from exc


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _validate_run_id(run_id: str) -> None:
    try:
        uuid.UUID(run_id)
    except ValueError as exc:
        raise ValueError("run_id must be a UUID") from exc
