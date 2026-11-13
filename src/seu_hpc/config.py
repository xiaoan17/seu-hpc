"""Immutable job specifications and safe YAML loading."""

import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

_DEFAULT_UPLOAD_EXCLUDE = (".git", ".venv", "__pycache__")
_REQUIRED_FIELDS = ("name", "partition", "workdir", "command")
_FIELD_NAMES = frozenset(
    {
        "name",
        "partition",
        "nodes",
        "ntasks",
        "cpus_per_task",
        "gpus",
        "time_limit",
        "workdir",
        "modules",
        "conda_env",
        "command",
        "upload_exclude",
        "outputs",
    }
)
_JOB_NAME_RE = re.compile(r"[A-Za-z0-9_.-]{1,80}\Z", re.ASCII)
_SIMPLE_DURATION_RE = re.compile(
    r"(?:[0-9]+|[0-9]+:[0-5][0-9]|[0-9]+:[0-5][0-9]:[0-5][0-9])\Z",
    re.ASCII,
)
_DAY_DURATION_RE = re.compile(
    r"([0-9]+)-([0-9]{1,2})(?::([0-5][0-9])(?::([0-5][0-9]))?)?\Z",
    re.ASCII,
)


def _validate_no_newlines(field: str, value: str) -> None:
    if any(character in value for character in ("\0", "\n", "\r")):
        raise ValueError(f"{field} must not contain NUL or newline characters")


def _validate_nonempty_string(field: str, value: object) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be a string")
    _validate_no_newlines(field, value)
    if not value.strip():
        raise ValueError(f"{field} must not be empty")
    return value


def _validate_positive_int(field: str, value: object) -> int:
    if type(value) is not int:
        raise ValueError(f"{field} must be an integer")
    if value <= 0:
        raise ValueError(f"{field} must be positive")
    return value


def _validate_gpus(value: object) -> int:
    if type(value) is not int:
        raise ValueError("gpus must be an integer")
    if value < 0:
        raise ValueError("gpus must be greater than or equal to zero")
    return value


def _is_valid_slurm_duration(value: str) -> bool:
    """Recognize documented minute, colon, and day-hour duration forms."""
    if _SIMPLE_DURATION_RE.fullmatch(value):
        return True
    match = _DAY_DURATION_RE.fullmatch(value)
    return match is not None and int(match.group(2)) < 24


def _validate_time_limit(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("time_limit must be a string; quote YAML time values")
    _validate_no_newlines("time_limit", value)
    if not _is_valid_slurm_duration(value):
        raise ValueError(
            "time_limit must be a valid Slurm duration, such as HH:MM:SS or D-HH:MM:SS"
        )
    return value


def _validate_string_items(field: str, values: tuple[str, ...]) -> None:
    for value in values:
        if not isinstance(value, str):
            raise ValueError(f"{field} entries must be strings")
        _validate_no_newlines(field, value)


@dataclass(frozen=True, slots=True)
class JobSpec:
    """Describe one batch job without depending on a live cluster."""

    name: str
    partition: str
    workdir: str
    command: str
    nodes: int = 1
    ntasks: int = 1
    cpus_per_task: int = 1
    gpus: int = 0
    time_limit: str = "01:00:00"
    modules: tuple[str, ...] = ()
    conda_env: str | None = None
    upload_exclude: tuple[str, ...] = _DEFAULT_UPLOAD_EXCLUDE
    outputs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Validate all fields, including instances not built from YAML."""
        _validate_nonempty_string("name", self.name)
        if not _JOB_NAME_RE.fullmatch(self.name):
            raise ValueError(
                "name must contain only ASCII letters, digits, underscores, dots, "
                "or hyphens and be at most 80 characters"
            )
        _validate_nonempty_string("partition", self.partition)
        _validate_nonempty_string("workdir", self.workdir)
        if not PurePosixPath(self.workdir).is_absolute():
            raise ValueError("workdir must be an absolute POSIX path")
        _validate_nonempty_string("command", self.command)
        _validate_positive_int("nodes", self.nodes)
        _validate_positive_int("ntasks", self.ntasks)
        _validate_positive_int("cpus_per_task", self.cpus_per_task)
        _validate_gpus(self.gpus)
        _validate_time_limit(self.time_limit)
        _validate_string_items("modules", self.modules)
        if self.conda_env is not None:
            _validate_nonempty_string("conda_env", self.conda_env)
        _validate_string_items("upload_exclude", self.upload_exclude)
        _validate_string_items("outputs", self.outputs)


def _yaml_string_tuple(field: str, value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise ValueError(f"{field} must be a list of strings")
    for item in value:
        if not isinstance(item, str):
            raise ValueError(f"{field} must be a list of strings")
    return tuple(value)


def load_job_spec(path: str | Path) -> JobSpec:
    """Load a job specification from *path* using YAML safe loading.

    Args:
        path: YAML file to read.

    Returns:
        A validated immutable job specification.

    Raises:
        ValueError: If YAML is malformed, the schema is unknown, or a value is invalid.
        OSError: If the file cannot be read.
    """
    file_path = Path(path)
    try:
        with file_path.open("r", encoding="utf-8") as stream:
            raw: Any = yaml.safe_load(stream)
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid YAML in job spec {file_path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ValueError("Job spec must be a YAML mapping")

    unknown = set(raw).difference(_FIELD_NAMES)
    if unknown:
        names = ", ".join(sorted(repr(key) for key in unknown))
        raise ValueError(f"Unknown top-level job spec keys: {names}")

    missing = [field for field in _REQUIRED_FIELDS if field not in raw]
    if missing:
        raise ValueError(f"Missing required job spec keys: {', '.join(missing)}")

    values: dict[str, Any] = {field: raw[field] for field in _REQUIRED_FIELDS}
    values.update(
        nodes=raw.get("nodes", 1),
        ntasks=raw.get("ntasks", 1),
        cpus_per_task=raw.get("cpus_per_task", 1),
        gpus=raw.get("gpus", 0),
        time_limit=raw.get("time_limit", "01:00:00"),
        conda_env=raw.get("conda_env"),
    )
    if "modules" in raw:
        values["modules"] = _yaml_string_tuple("modules", raw["modules"])
    if "upload_exclude" in raw:
        values["upload_exclude"] = _yaml_string_tuple("upload_exclude", raw["upload_exclude"])
    if "outputs" in raw:
        values["outputs"] = _yaml_string_tuple("outputs", raw["outputs"])

    return JobSpec(**values)


__all__ = ["JobSpec", "load_job_spec"]
