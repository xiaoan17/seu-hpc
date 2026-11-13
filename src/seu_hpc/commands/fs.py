"""File synchronization commands with safe offline previews."""

from dataclasses import asdict
from pathlib import Path

import typer

from seu_hpc.errors import SeuHpcError
from seu_hpc.files import build_manifest, require_verified_write
from seu_hpc.output import emit_ok

fs_app = typer.Typer(help="Synchronize code and results.", no_args_is_help=True)


@fs_app.command("push")
def push(
    source: Path = typer.Argument(..., exists=True, file_okay=False, readable=True),
    remote_dir: str = typer.Argument(...),
    dry_run: bool = typer.Option(False, "--dry-run"),
    exclude: list[str] | None = typer.Option(None, "--exclude"),
) -> None:
    """Preview or synchronize a local directory without remote deletion."""
    if not remote_dir.startswith("/") or "\x00" in remote_dir or "\n" in remote_dir:
        raise SeuHpcError("invalid_remote_path", "Remote directory must be an absolute safe path.")
    entries = build_manifest(source, tuple(exclude or []))
    if dry_run:
        emit_ok(
            {
                "dry_run": True,
                "source": str(source.resolve()),
                "remote_dir": remote_dir,
                "files": [entry.as_dict() for entry in entries],
            }
        )
        return
    require_verified_write()
    emit_ok({"files": [asdict(entry) for entry in entries]})


@fs_app.command("pull")
def pull(
    remote_dir: str = typer.Argument(...),
    destination: Path = typer.Argument(...),
    dry_run: bool = typer.Option(False, "--dry-run"),
) -> None:
    """Preview result download; existing local files are not overwritten."""
    if not remote_dir.startswith("/") or "\x00" in remote_dir or "\n" in remote_dir:
        raise SeuHpcError("invalid_remote_path", "Remote directory must be an absolute safe path.")
    if not dry_run:
        require_verified_write()
    emit_ok(
        {
            "dry_run": True,
            "remote_dir": remote_dir,
            "destination": str(destination.resolve()),
            "overwrite": False,
        }
    )
