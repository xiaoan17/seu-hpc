"""Tests for immutable job-spec loading and validation."""

from dataclasses import FrozenInstanceError, replace
from pathlib import Path

import pytest

from seu_hpc.config import JobSpec, load_job_spec

MINIMAL_YAML = """\
name: train
partition: cpu
workdir: /work/project
command: python train.py
"""


def write_spec(tmp_path: Path, content: str) -> Path:
    """Write a job spec and return its path."""
    path = tmp_path / "job.yaml"
    path.write_text(content, encoding="utf-8")
    return path


def make_spec(**changes: object) -> JobSpec:
    """Build a valid spec with selected fields replaced."""
    values: dict[str, object] = {
        "name": "train",
        "partition": "cpu",
        "workdir": "/work/project",
        "command": "python train.py",
    }
    values.update(changes)
    return JobSpec(**values)  # type: ignore[arg-type]


def test_load_minimal_spec_applies_defaults(tmp_path: Path) -> None:
    spec = load_job_spec(write_spec(tmp_path, MINIMAL_YAML))

    assert spec.name == "train"
    assert spec.partition == "cpu"
    assert spec.workdir == "/work/project"
    assert spec.command == "python train.py"
    assert spec.nodes == 1
    assert spec.ntasks == 1
    assert spec.cpus_per_task == 1
    assert spec.gpus == 0
    assert spec.time_limit == "01:00:00"
    assert spec.modules == ()
    assert spec.conda_env is None
    assert spec.upload_exclude == (".git", ".venv", "__pycache__")
    assert spec.outputs == ()


def test_load_complete_spec_preserves_values(tmp_path: Path) -> None:
    path = write_spec(
        tmp_path,
        """\
name: gpu.train-1
partition: gpu
nodes: 2
ntasks: 8
cpus_per_task: 4
gpus: 2
time_limit: 2-03:04:05
workdir: /work/project with spaces
modules: [gcc/12, cuda/12.2]
conda_env: research
command: python train.py --distributed
upload_exclude: [.git, checkpoints]
outputs: [metrics.json, logs]
""",
    )

    spec = load_job_spec(path)

    assert spec.name == "gpu.train-1"
    assert spec.nodes == 2
    assert spec.ntasks == 8
    assert spec.cpus_per_task == 4
    assert spec.gpus == 2
    assert spec.time_limit == "2-03:04:05"
    assert spec.modules == ("gcc/12", "cuda/12.2")
    assert spec.conda_env == "research"
    assert spec.upload_exclude == (".git", "checkpoints")
    assert spec.outputs == ("metrics.json", "logs")


def test_job_spec_is_immutable() -> None:
    spec = make_spec()

    with pytest.raises(FrozenInstanceError):
        spec.name = "changed"  # type: ignore[misc]


@pytest.mark.parametrize(
    "time_limit",
    ["00:30:00", "120", "10:30", "2-04", "2-04:05", "2-04:05:06"],
)
def test_supported_slurm_durations(time_limit: str) -> None:
    assert make_spec(time_limit=time_limit).time_limit == time_limit


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", ""),
        ("name", "contains space"),
        ("name", "bad/name"),
        ("name", "x" * 81),
        ("name", "bad\nname"),
        ("name", "bad\0name"),
        ("partition", ""),
        ("partition", "  "),
        ("partition", "cpu\n#SBATCH --nodes=99"),
        ("workdir", ""),
        ("workdir", "relative/path"),
        ("workdir", "/work/project\n"),
        ("command", ""),
        ("command", " \t"),
        ("command", "python train.py\necho injected"),
        ("conda_env", "bad\nenvironment"),
        ("modules", ("gcc/12", "bad\nmodule")),
        ("outputs", ("metrics.json", "bad\0path")),
    ],
)
def test_invalid_text_fields(field: str, value: object) -> None:
    with pytest.raises(ValueError, match=field):
        make_spec(**{field: value})


@pytest.mark.parametrize("field", ["nodes", "ntasks", "cpus_per_task"])
@pytest.mark.parametrize("value", [0, -1, 1.5, True, "1"])
def test_resource_counts_must_be_positive_integers(field: str, value: object) -> None:
    with pytest.raises(ValueError, match=field):
        make_spec(**{field: value})


@pytest.mark.parametrize("value", [-1, 1.5, True, "1"])
def test_gpus_must_be_a_nonnegative_integer(value: object) -> None:
    with pytest.raises(ValueError, match="gpus"):
        make_spec(gpus=value)


@pytest.mark.parametrize(
    "time_limit",
    ["", "soon", "1:60:00", "1:00:60", "1-24", " 01:00:00", "01:00:00\n"],
)
def test_invalid_time_limit_strings(time_limit: str) -> None:
    with pytest.raises(ValueError, match="time_limit"):
        make_spec(time_limit=time_limit)


@pytest.mark.parametrize("time_limit", [3600, 1.5, True, None])
def test_time_limit_must_be_a_string(time_limit: object) -> None:
    with pytest.raises(ValueError, match="time_limit"):
        make_spec(time_limit=time_limit)


def test_unquoted_yaml_sexagesimal_time_is_rejected(tmp_path: Path) -> None:
    path = write_spec(tmp_path, MINIMAL_YAML + "time_limit: 12:34:56\n")

    with pytest.raises(ValueError, match="time_limit.*string"):
        load_job_spec(path)


@pytest.mark.parametrize("content", ["", "- name\n- partition\n", "just-a-string\n"])
def test_top_level_yaml_must_be_a_mapping(tmp_path: Path, content: str) -> None:
    with pytest.raises(ValueError, match="mapping"):
        load_job_spec(write_spec(tmp_path, content))


def test_malformed_yaml_has_a_clear_error(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Invalid YAML"):
        load_job_spec(write_spec(tmp_path, "name: [\n"))


def test_unknown_top_level_keys_are_rejected(tmp_path: Path) -> None:
    path = write_spec(tmp_path, MINIMAL_YAML + "unexpected: true\n")

    with pytest.raises(ValueError, match="unexpected"):
        load_job_spec(path)


@pytest.mark.parametrize("required", ["name", "partition", "workdir", "command"])
def test_required_keys_cannot_be_missing(tmp_path: Path, required: str) -> None:
    lines = [line for line in MINIMAL_YAML.splitlines() if not line.startswith(f"{required}:")]

    with pytest.raises(ValueError, match=required):
        load_job_spec(write_spec(tmp_path, "\n".join(lines)))


@pytest.mark.parametrize(
    "field",
    ["name", "partition", "workdir", "command", "nodes"],
)
def test_yaml_fields_reject_invalid_types(tmp_path: Path, field: str) -> None:
    lines = [line for line in MINIMAL_YAML.splitlines() if not line.startswith(f"{field}:")]
    lines.append(f"{field}: [invalid]")

    with pytest.raises(ValueError, match=field):
        load_job_spec(write_spec(tmp_path, "\n".join(lines)))


@pytest.mark.parametrize("field", ["modules", "upload_exclude", "outputs"])
@pytest.mark.parametrize("yaml_value", ["a-string", "[valid, 1]", "null"])
def test_sequence_fields_require_lists_of_strings(
    tmp_path: Path, field: str, yaml_value: str
) -> None:
    path = write_spec(tmp_path, MINIMAL_YAML + f"{field}: {yaml_value}\n")

    with pytest.raises(ValueError, match=field):
        load_job_spec(path)


def test_conda_env_must_be_a_string_or_null(tmp_path: Path) -> None:
    path = write_spec(tmp_path, MINIMAL_YAML + "conda_env: 123\n")

    with pytest.raises(ValueError, match="conda_env"):
        load_job_spec(path)


def test_replace_still_enforces_validation() -> None:
    spec = make_spec()

    with pytest.raises(ValueError, match="nodes"):
        replace(spec, nodes=0)
