"""Tests for pure Slurm script rendering and output parsing."""

import pytest

from seu_hpc.config import JobSpec
from seu_hpc.slurm import (
    SQUEUE_FIELDS,
    SQUEUE_FORMAT,
    parse_sbatch_output,
    parse_squeue_output,
    render_job_script,
)


def make_spec(**changes: object) -> JobSpec:
    """Build a valid spec with selected fields replaced."""
    values: dict[str, object] = {
        "name": "train",
        "partition": "cpu",
        "workdir": "/work/project",
        "command": "python train.py --epochs 2",
    }
    values.update(changes)
    return JobSpec(**values)  # type: ignore[arg-type]


def test_render_cpu_job_with_modules_and_conda() -> None:
    spec = make_spec(
        name="cpu.train",
        nodes=2,
        ntasks=4,
        cpus_per_task=8,
        time_limit="02:03:04",
        modules=("gcc/12", "openmpi/4"),
        conda_env="research",
    )

    script = render_job_script(spec, "run-01")

    assert script.startswith("#!/bin/bash\n")
    assert "#SBATCH --job-name=cpu.train\n" in script
    assert "#SBATCH --partition=cpu\n" in script
    assert "#SBATCH --nodes=2\n" in script
    assert "#SBATCH --ntasks=4\n" in script
    assert "#SBATCH --cpus-per-task=8\n" in script
    assert "#SBATCH --time=02:03:04\n" in script
    assert "#SBATCH --output=%x-%j.out\n" in script
    assert "#SBATCH --error=%x-%j.err\n" in script
    assert "#SBATCH --comment=seu-hpc:run-01\n" in script
    assert "--gres" not in script
    assert "module load gcc/12\n" in script
    assert "module load openmpi/4\n" in script
    assert "source activate research\n" in script
    assert "cd -- /work/project\n" in script
    assert script.endswith("exec python train.py --epochs 2\n")


def test_render_gpu_job_without_conda() -> None:
    script = render_job_script(make_spec(partition="gpu", gpus=2), "gpu-01")

    assert "#SBATCH --gres=gpu:2\n" in script
    assert "#SBATCH --partition=gpu\n" in script
    assert "source activate" not in script


def test_workdir_and_environment_values_are_shell_quoted() -> None:
    spec = make_spec(
        workdir="/work/a project;touch injected",
        modules=("compiler/1;echo injected",),
        conda_env="env name;touch injected",
        command="python train.py --flag 'a value' && echo done",
    )

    script = render_job_script(spec, "safe-run")

    assert "cd -- '/work/a project;touch injected'\n" in script
    assert "module load 'compiler/1;echo injected'\n" in script
    assert "source activate 'env name;touch injected'\n" in script
    assert script.endswith("exec python train.py --flag 'a value' && echo done\n")


def test_user_command_is_not_quoted_as_a_whole() -> None:
    command = "python train.py | tee train.log"
    script = render_job_script(make_spec(command=command), "pipeline")

    assert f"exec {command}\n" in script
    assert f"exec '{command}'" not in script


def test_directives_precede_setup_and_exec_is_last() -> None:
    script = render_job_script(make_spec(modules=("gcc/12",)), "ordered")
    lines = script.splitlines()

    assert lines[0] == "#!/bin/bash"
    assert lines.index("module load gcc/12") > lines.index("#SBATCH --comment=seu-hpc:ordered")
    assert lines[-1] == "exec python train.py --epochs 2"


@pytest.mark.parametrize(
    "run_id",
    ["run_2026.01-01", "123e4567-e89b-42d3-a456-426614174000"],
)
def test_valid_run_ids(run_id: str) -> None:
    assert f"#SBATCH --comment=seu-hpc:{run_id}\n" in render_job_script(make_spec(), run_id)


@pytest.mark.parametrize(
    "run_id",
    [
        "",
        "has space",
        "bad/slash",
        "run\n#SBATCH --nodes=99",
        "run\0bad",
        "run:colon",
        "x" * 81,
    ],
)
def test_invalid_run_ids_cannot_inject_directives(run_id: str) -> None:
    with pytest.raises(ValueError, match="run_id"):
        render_job_script(make_spec(), run_id)


@pytest.mark.parametrize(
    ("output", "expected"),
    [
        ("Submitted batch job 12345", 12345),
        ("Submitted batch job 12345\n", 12345),
        ("12345", 12345),
        ("12345;cluster", 12345),
        ("Submitted batch job 12345;cluster\n", 12345),
    ],
)
def test_parse_sbatch_output(output: str, expected: int) -> None:
    assert parse_sbatch_output(output) == expected


@pytest.mark.parametrize(
    "output",
    [
        "",
        "Submission failed",
        "Submitted batch job",
        "123abc",
        "12;cluster extra",
        "123\n456",
        "-1",
        "0",
    ],
)
def test_parse_sbatch_output_rejects_unexpected_text(output: str) -> None:
    with pytest.raises(ValueError, match="sbatch"):
        parse_sbatch_output(output)


def test_squeue_format_has_a_stable_field_list() -> None:
    assert SQUEUE_FIELDS == (
        "job_id",
        "partition",
        "name",
        "user",
        "state",
        "time",
        "nodes",
        "reason",
    )
    assert len(SQUEUE_FORMAT.split("|")) == len(SQUEUE_FIELDS)


def test_parse_squeue_output() -> None:
    output = """\
123|cpu|train|example|RUNNING|00:10:00|1|node01
456|gpu|evaluate|example|PENDING|0:00|2|(Priority)

"""

    rows = parse_squeue_output(output)

    assert rows == [
        {
            "job_id": "123",
            "partition": "cpu",
            "name": "train",
            "user": "example",
            "state": "RUNNING",
            "time": "00:10:00",
            "nodes": "1",
            "reason": "node01",
        },
        {
            "job_id": "456",
            "partition": "gpu",
            "name": "evaluate",
            "user": "example",
            "state": "PENDING",
            "time": "0:00",
            "nodes": "2",
            "reason": "(Priority)",
        },
    ]


def test_parse_squeue_output_strips_padding() -> None:
    rows = parse_squeue_output(" 123 | cpu | train | example | RUNNING | 0:01 | 1 | node01 ")

    assert rows[0]["job_id"] == "123"
    assert rows[0]["reason"] == "node01"


def test_parse_empty_squeue_output() -> None:
    assert parse_squeue_output("") == []


@pytest.mark.parametrize("output", ["123|cpu", "123|cpu|name|user|R|0:01|1|node|extra"])
def test_parse_squeue_output_rejects_malformed_rows(output: str) -> None:
    with pytest.raises(ValueError, match="squeue"):
        parse_squeue_output(output)
