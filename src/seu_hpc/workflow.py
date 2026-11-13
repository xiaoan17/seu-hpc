"""Recoverable orchestration for a single Slurm job run."""

import hashlib
import json
from dataclasses import asdict
from typing import Any

from seu_hpc.config import JobSpec
from seu_hpc.errors import SeuHpcError
from seu_hpc.slurm import render_job_script
from seu_hpc.state import RunState, new_run, save_state


def config_hash(spec: JobSpec) -> str:
    """Hash the complete immutable job specification."""
    canonical = json.dumps(asdict(spec), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def prepare_run(spec: JobSpec, run_id: str) -> dict[str, Any]:
    """Build a side-effect-free execution plan and rendered Slurm script."""
    return {
        "run_id": run_id,
        "partition": spec.partition,
        "workdir": spec.workdir,
        "resources": {
            "nodes": spec.nodes,
            "ntasks": spec.ntasks,
            "cpus_per_task": spec.cpus_per_task,
            "gpus": spec.gpus,
            "time_limit": spec.time_limit,
        },
        "sync": {"exclude": spec.upload_exclude},
        "outputs": spec.outputs,
        "script": render_job_script(spec, run_id),
    }


def dry_run(spec: JobSpec, run_id: str = "00000000-0000-0000-0000-000000000000") -> dict[str, Any]:
    """Prepare a run without browser access, remote writes, or saved state."""
    return {"dry_run": True, "plan": prepare_run(spec, run_id)}


def run_job(spec: JobSpec, *, dry_run_requested: bool, confirmed: bool) -> dict[str, Any]:
    """Run only the verified parts of the workflow; never silently submit twice."""
    if dry_run_requested:
        return dry_run(spec)
    if not confirmed:
        raise SeuHpcError("confirmation_required", "真实提交需要 --yes；请先检查 --dry-run 输出。")
    state = new_run(config_hash(spec))
    save_state(state.transition("PREFLIGHT"))
    save_state(state.transition("READY_TO_SUBMIT"))
    raise SeuHpcError(
        "submission_not_verified",
        "真实提交将在账号只读联调、临时文件写入和最小作业测试确认后启用。",
    )


def reconcile_submission(state: RunState, discovered_job_id: int | None) -> RunState:
    """Resolve an interrupted submission without issuing another submission."""
    if state.phase != "SUBMISSION_UNKNOWN":
        raise ValueError("Only SUBMISSION_UNKNOWN runs can be reconciled")
    if discovered_job_id is not None:
        return state.transition("SUBMITTED", job_id=discovered_job_id)
    return state
