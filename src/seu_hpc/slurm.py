"""Pure Slurm script rendering and command-output parsing."""

import re
import shlex
import uuid

from seu_hpc.config import JobSpec

SQUEUE_FIELDS = (
    "job_id",
    "partition",
    "name",
    "user",
    "state",
    "time",
    "nodes",
    "reason",
)
SQUEUE_FORMAT = "%i|%P|%j|%u|%T|%M|%D|%R"

_SAFE_RUN_ID_RE = re.compile(r"[A-Za-z0-9_.-]{1,80}\Z", re.ASCII)
_SBATCH_OUTPUT_RE = re.compile(
    r"(?:Submitted batch job )?([0-9]+)(?:;[A-Za-z0-9_.-]+)?\Z",
    re.ASCII,
)


def _validate_run_id(run_id: str) -> None:
    if not isinstance(run_id, str):
        raise ValueError("run_id must be a UUID or safe identifier")
    if _SAFE_RUN_ID_RE.fullmatch(run_id):
        return
    try:
        uuid.UUID(run_id)
    except (ValueError, AttributeError) as exc:
        raise ValueError("run_id must be a UUID or safe identifier") from exc


def render_job_script(spec: JobSpec, run_id: str) -> str:
    """Render a batch script without submitting it.

    The ``source activate`` form follows the SEU HPC platform manual and assumes
    that the batch shell provides that Conda activation command. The command is
    intentionally inserted as user-owned shell syntax rather than quoted whole.
    """
    _validate_run_id(run_id)

    lines = [
        "#!/bin/bash",
        f"#SBATCH --job-name={spec.name}",
        f"#SBATCH --partition={spec.partition}",
        f"#SBATCH --nodes={spec.nodes}",
        f"#SBATCH --ntasks={spec.ntasks}",
        f"#SBATCH --cpus-per-task={spec.cpus_per_task}",
    ]
    if spec.gpus > 0:
        lines.append(f"#SBATCH --gres=gpu:{spec.gpus}")
    lines.extend(
        [
            f"#SBATCH --time={spec.time_limit}",
            "#SBATCH --output=%x-%j.out",
            "#SBATCH --error=%x-%j.err",
            f"#SBATCH --comment=seu-hpc:{run_id}",
        ]
    )
    lines.extend(f"module load {shlex.quote(module)}" for module in spec.modules)
    if spec.conda_env is not None:
        lines.append(f"source activate {shlex.quote(spec.conda_env)}")
    lines.append(f"cd -- {shlex.quote(spec.workdir)}")
    lines.append(f"exec {spec.command}")
    return "\n".join(lines) + "\n"


def parse_sbatch_output(output: str) -> int:
    """Extract a positive job ID from standard or parsable sbatch output."""
    if not isinstance(output, str):
        raise ValueError("Invalid sbatch output: expected text")
    match = _SBATCH_OUTPUT_RE.fullmatch(output.strip())
    if match is None:
        raise ValueError(
            "Invalid sbatch output: expected 'Submitted batch job ID' or 'ID[;cluster]'"
        )
    job_id = int(match.group(1))
    if job_id <= 0:
        raise ValueError("Invalid sbatch output: job ID must be positive")
    return job_id


def parse_squeue_output(output: str) -> list[dict[str, str]]:
    """Parse rows produced by ``squeue --noheader --format SQUEUE_FORMAT``."""
    if not isinstance(output, str):
        raise ValueError("Invalid squeue output: expected text")

    rows: list[dict[str, str]] = []
    for line_number, line in enumerate(output.splitlines(), start=1):
        if not line.strip():
            continue
        values = [value.strip() for value in line.split("|")]
        if len(values) != len(SQUEUE_FIELDS):
            raise ValueError(
                f"Invalid squeue output at line {line_number}: "
                f"expected {len(SQUEUE_FIELDS)} pipe-delimited fields"
            )
        rows.append(dict(zip(SQUEUE_FIELDS, values, strict=True)))
    return rows


__all__ = [
    "SQUEUE_FIELDS",
    "SQUEUE_FORMAT",
    "parse_sbatch_output",
    "parse_squeue_output",
    "render_job_script",
]
