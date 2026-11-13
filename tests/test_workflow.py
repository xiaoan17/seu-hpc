from typing import Any

import pytest

from seu_hpc.config import JobSpec
from seu_hpc.errors import SeuHpcError
from seu_hpc.state import new_run
from seu_hpc.workflow import config_hash, dry_run, reconcile_submission, run_job


def make_spec() -> JobSpec:
    return JobSpec(
        name="test-job",
        partition="normal_test",
        workdir="/work/test",
        command="python -u main.py",
    )


def test_dry_run_has_no_remote_or_persistent_effects(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("dry-run attempted to save state")

    monkeypatch.setattr("seu_hpc.workflow.save_state", fail)
    result = dry_run(make_spec())
    assert result["dry_run"] is True
    assert "#SBATCH --partition=normal_test" in result["plan"]["script"]


def test_real_run_requires_confirmation_before_saving(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("unconfirmed run attempted to save state")

    monkeypatch.setattr("seu_hpc.workflow.save_state", fail)
    with pytest.raises(SeuHpcError) as caught:
        run_job(make_spec(), dry_run_requested=False, confirmed=False)
    assert caught.value.code == "confirmation_required"


def test_interrupted_submission_reconciles_without_resubmission() -> None:
    state = new_run(config_hash(make_spec())).transition("SUBMISSION_UNKNOWN")
    reconciled = reconcile_submission(state, 12345)
    assert reconciled.phase == "SUBMITTED"
    assert reconciled.job_id == 12345
    assert reconcile_submission(state, None).phase == "SUBMISSION_UNKNOWN"


def test_only_unknown_submission_can_be_reconciled() -> None:
    with pytest.raises(ValueError):
        reconcile_submission(new_run("hash"), 12345)
