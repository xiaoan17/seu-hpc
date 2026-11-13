"""Authentication commands."""

import typer

from seu_hpc.bridge import WebBridgeClient
from seu_hpc.errors import AuthenticationError
from seu_hpc.output import emit_ok
from seu_hpc.session import PlatformSession

auth_app = typer.Typer(
    help="Manage browser-mediated platform authentication.", no_args_is_help=True
)


@auth_app.command("status")
def status(ctx: typer.Context) -> None:
    """Check the current platform session without opening a login form."""
    session = PlatformSession(_bridge(ctx))
    current = session.status()
    if not current.logged_in:
        raise AuthenticationError("not_logged_in", "请运行 seu-hpc auth login 完成认证。")
    emit_ok(current.as_dict())


@auth_app.command("login")
def login(
    ctx: typer.Context,
    wait_seconds: int = typer.Option(300, min=0, max=3600, help="Seconds to wait for manual SSO."),
) -> None:
    """Reuse a valid session or open the official login page."""
    session = PlatformSession(_bridge(ctx))
    emit_ok(session.login(wait_seconds=wait_seconds).as_dict())


def _bridge(ctx: typer.Context) -> WebBridgeClient:
    return WebBridgeClient(daemon_url=ctx.obj.daemon_url)
