"""Optional local credentials for unattended SSO recovery.

Credentials come from environment variables or a user-only file. They are
never printed, logged, or written into run state.
"""

import os
import stat
from dataclasses import dataclass, field
from pathlib import Path

from platformdirs import user_config_path

from seu_hpc.errors import AuthenticationError

ENV_USERNAME = "SEU_HPC_USERNAME"
ENV_PASSWORD = "SEU_HPC_PASSWORD"
ENV_FILE = "SEU_HPC_CREDENTIALS_FILE"


@dataclass(frozen=True)
class Credentials:
    """One account's SSO login values; the password never appears in repr."""

    username: str
    password: str = field(repr=False)


def credentials_path() -> Path:
    """Return the credentials file path, honoring an explicit override."""
    override = os.environ.get(ENV_FILE)
    if override:
        return Path(override).expanduser()
    return user_config_path("seu-hpc") / "credentials"


def _parse(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        key, separator, value = stripped.partition("=")
        if separator:
            values[key.strip().lower()] = value
    return values


def _read_file(path: Path) -> Credentials | None:
    try:
        info = path.stat()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise AuthenticationError(
            "credentials_unreadable", f"无法读取凭据文件 {path}: {exc.strerror}"
        ) from exc
    if info.st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise AuthenticationError(
            "credentials_insecure",
            f"凭据文件 {path} 对其他用户可读；请执行 chmod 600 {path}",
        )
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise AuthenticationError(
            "credentials_unreadable", f"无法读取凭据文件 {path}: {exc.strerror}"
        ) from exc
    values = _parse(text)
    username = values.get("username", "").strip()
    password = values.get("password", "")
    if not username or not password:
        raise AuthenticationError(
            "credentials_incomplete",
            f"凭据文件 {path} 需要 username= 和 password= 两行。",
        )
    return Credentials(username, password)


def load_credentials(path: Path | None = None) -> Credentials | None:
    """Load credentials from the environment or a 0600 file.

    Returns:
        Credentials when configured, or None when the user has not opted in.

    Raises:
        AuthenticationError: If a configured file is unreadable, incomplete,
            or readable by other users.
    """
    username = os.environ.get(ENV_USERNAME, "").strip()
    password = os.environ.get(ENV_PASSWORD, "")
    if username or password:
        if not username or not password:
            raise AuthenticationError(
                "credentials_incomplete",
                f"{ENV_USERNAME} 和 {ENV_PASSWORD} 必须同时设置。",
            )
        return Credentials(username, password)
    return _read_file(path or credentials_path())


__all__ = [
    "Credentials",
    "credentials_path",
    "load_credentials",
]
