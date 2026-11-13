"""Queue, job, and read-only diagnostic commands."""

from pathlib import Path

import typer

from seu_hpc.bridge import WebBridgeClient
from seu_hpc.config import load_job_spec
from seu_hpc.output import emit_ok
from seu_hpc.platform_api import PlatformAPI
from seu_hpc.session import PlatformSession
from seu_hpc.webshell import WebShellExecutor
from seu_hpc.workflow import run_job

queue_app = typer.Typer(help="Read Slurm queue information.", no_args_is_help=True)
job_app = typer.Typer(help="Inspect and prepare Slurm jobs.", no_args_is_help=True)


@queue_app.command("list")
def queue_list(ctx: typer.Context) -> None:
    """List queues visible to the current account."""
    emit_ok({"queues": _api(ctx).list_queues()})


@job_app.command("list")
def job_list(
    ctx: typer.Context,
    page: int = typer.Option(1, min=1),
    page_size: int = typer.Option(20, min=1, max=100),
) -> None:
    """Read one page of jobs."""
    emit_ok(_api(ctx).list_jobs(page_no=page, page_size=page_size))


@job_app.command("status")
def job_status(ctx: typer.Context, job_id: int = typer.Argument(..., min=1)) -> None:
    """Read a job's current platform details."""
    emit_ok(_api(ctx).get_job(job_id))


@job_app.command("run")
def job_run(
    config: Path = typer.Argument(..., exists=True, dir_okay=False, readable=True),
    dry_run: bool = typer.Option(False, "--dry-run", help="Render the plan without remote access."),
    yes: bool = typer.Option(False, "--yes", help="Confirm a real submission."),
    wait: bool = typer.Option(False, "--wait", help="Wait after a verified submission."),
) -> None:
    """Prepare or execute the recoverable job workflow."""
    del wait  # Polling is enabled only after real submission is verified.
    emit_ok(run_job(load_job_spec(config), dry_run_requested=dry_run, confirmed=yes))


def doctor(
    ctx: typer.Context, probe: bool = typer.Option(False, help="Run read-only WebSSH checks.")
) -> None:
    """Check browser, authentication, queue access, and optionally WebSSH/Slurm."""
    bridge = _bridge(ctx)
    session = PlatformSession(bridge)
    identity = session.ensure()
    api = PlatformAPI(session)
    checks: dict[str, object] = {
        "bridge": {"status": "ok"},
        "authentication": identity.as_dict(),
        "queues": {"status": "ok", "value": api.list_queues()},
    }
    if probe:
        checks["webshell_slurm"] = WebShellExecutor(session).probe()
    else:
        checks["webshell_slurm"] = {"status": "skipped", "hint": "Use --probe for read-only checks"}
    emit_ok(checks)


def _bridge(ctx: typer.Context) -> WebBridgeClient:
    return WebBridgeClient(daemon_url=ctx.obj.daemon_url)


def _api(ctx: typer.Context) -> PlatformAPI:
    return PlatformAPI(PlatformSession(_bridge(ctx)))
