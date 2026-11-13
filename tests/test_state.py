from pathlib import Path

import pytest

import seu_hpc.state as state_module
from seu_hpc.state import load_state, new_run, save_state, state_path


def test_state_round_trip_and_transition(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(state_module, "state_path", lambda run_id: tmp_path / f"{run_id}.json")
    state = new_run("abc123")
    save_state(state)
    loaded = load_state(state.run_id)
    assert loaded.phase == "CREATED"
    assert loaded.job_id is None
    submitted = loaded.transition("SUBMITTED", job_id=42)
    save_state(submitted)
    assert load_state(state.run_id).job_id == 42


def test_invalid_run_id_cannot_escape_state_directory() -> None:
    with pytest.raises(ValueError):
        state_path("../../secret")


def test_no_credentials_in_saved_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "state.json"
    monkeypatch.setattr(state_module, "state_path", lambda run_id: target)
    save_state(new_run("abc123"))
    text = target.read_text().lower()
    assert "password" not in text
    assert "access_token" not in text
    assert "cookie" not in text
