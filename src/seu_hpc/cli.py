"""Top-level Typer application and stable error handling."""

from dataclasses import dataclass

import typer

from seu_hpc.commands import auth_app, fs_app, job_app, queue_app
from seu_hpc.commands.jobs import doctor
from seu_hpc.errors import SeuHpcError
from seu_hpc.output import emit_error


@dataclass(frozen=True)
class CliContext:
    """Global CLI settings shared by command groups."""

    daemon_url: str


app = typer.Typer(
    name="seu-hpc",
    help="Browser-assisted SEU Slurm workflows without a bastion client.",
    no_args_is_help=True,
)
app.add_typer(auth_app, name="auth")
app.add_typer(queue_app, name="queue")
app.add_typer(job_app, name="job")
app.add_typer(fs_app, name="fs")
app.command("doctor")(doctor)


@app.callback()
def root(
    ctx: typer.Context,
    daemon_url: str = typer.Option(
        "http://127.0.0.1:10086",
        "--daemon-url",
        help="Local Kimi WebBridge daemon URL.",
    ),
) -> None:
    """Configure shared command settings."""
    ctx.obj = CliContext(daemon_url=daemon_url)


def main() -> None:
    """Run the CLI and convert expected failures to JSON envelopes."""
    try:
        app()
    except SeuHpcError as exc:
        emit_error(exc.code, exc.message)
        raise SystemExit(exc.exit_code) from exc
    except ValueError as exc:
        emit_error("invalid_input", str(exc))
        raise SystemExit(2) from exc
    except KeyboardInterrupt as exc:
        emit_error("interrupted", "操作已中断；未完成的流程可通过 Run ID 恢复。")
        raise SystemExit(130) from exc


if __name__ == "__main__":
    main()
