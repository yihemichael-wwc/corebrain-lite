from __future__ import annotations

import typer

from corebrain.commands.init_cmd import init_command, doctor_command
from corebrain.commands.search_cmd import search_command
from corebrain.commands.entity_cmd import entity_app
from corebrain.commands.source_cmd import source_app
from corebrain.commands.link_cmd import link_command
from corebrain.commands.event_cmd import event_command
from corebrain.commands.task_cmd import task_app
from corebrain.commands.page_cmd import page_app
from corebrain.commands.web_cmd import web_app
from corebrain.commands.dream_cmd import dream_app
from corebrain.commands.import_cmd import import_app
from corebrain.commands.enrich_cmd import enrich_app
from corebrain.commands.backup_cmd import backup_app
from corebrain.commands.job_cmd import job_app
from corebrain.commands.merge_cmd import merge_app
from corebrain.config import load_config, set_env

app = typer.Typer(add_completion=False, help="CoreBrain-Lite CLI")
app.command("init")(init_command)
app.command("search")(search_command)
app.command("link")(link_command)
app.command("event")(event_command)
app.command("doctor")(doctor_command)
app.add_typer(entity_app, name="entity")
app.add_typer(source_app, name="source")
app.add_typer(task_app, name="task")
app.add_typer(page_app, name="page")
app.add_typer(web_app, name="web")
app.add_typer(dream_app, name="dream")
app.add_typer(import_app, name="import")
app.add_typer(enrich_app, name="enrich")
app.add_typer(backup_app, name="backup")
app.add_typer(job_app, name="jobs")
app.add_typer(merge_app, name="merge")


@app.callback(invoke_without_command=True)
def global_options(
    env: str | None = typer.Option(None, "--env", help="Environment name (loads config/<env>.yaml)"),
):
    if env:
        set_env(env)


@app.command()
def status():
    """Show current configuration."""
    cfg = load_config()
    typer.echo(f"workspace: {cfg.workspace}")
    typer.echo(f"sqlite: {cfg.sqlite_path}")
    typer.echo(f"pages_dir: {cfg.pages_dir}")


if __name__ == "__main__":
    app()
