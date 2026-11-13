"""Command groups for the SEU HPC CLI."""

from seu_hpc.commands.auth import auth_app
from seu_hpc.commands.fs import fs_app
from seu_hpc.commands.jobs import job_app, queue_app

__all__ = ["auth_app", "fs_app", "job_app", "queue_app"]
