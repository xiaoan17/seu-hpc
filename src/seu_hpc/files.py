"""Safe local file manifests; remote writes remain gated until verified."""

import fnmatch
import hashlib
from dataclasses import asdict, dataclass
from pathlib import Path

from seu_hpc.errors import SeuHpcError

DEFAULT_EXCLUDES = (".git", ".venv", "__pycache__", ".env", ".env.*", "*.pem", "*.key")


@dataclass(frozen=True)
class FileEntry:
    """One local file selected for synchronization."""

    path: str
    size: int
    sha256: str

    def as_dict(self) -> dict[str, str | int]:
        """Return a serializable manifest entry."""
        return asdict(self)


def build_manifest(source: Path, excludes: tuple[str, ...] = ()) -> list[FileEntry]:
    """Build a deterministic manifest without following directory symlinks."""
    root = source.expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"Source is not a directory: {source}")
    patterns = DEFAULT_EXCLUDES + excludes
    entries: list[FileEntry] = []
    for path in sorted(root.rglob("*")):
        relative_path = path.relative_to(root)
        relative = relative_path.as_posix()
        if any(
            fnmatch.fnmatch(part, pattern) for part in relative_path.parts for pattern in patterns
        ):
            continue
        if any(fnmatch.fnmatch(relative, pattern) for pattern in patterns):
            continue
        if path.is_symlink():
            raise SeuHpcError(
                "unsafe_sync_symlink",
                f"Symbolic links are not synchronized automatically: {relative}",
            )
        if not path.is_file():
            continue
        entries.append(FileEntry(relative, path.stat().st_size, _sha256(path)))
    return entries


def require_verified_write() -> None:
    """Block live writes until the current account and disposable fixture are verified."""
    raise SeuHpcError(
        "write_not_verified",
        "真实文件写入尚未完成授权联调；请先使用 --dry-run，并完成临时目录验证。",
    )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
