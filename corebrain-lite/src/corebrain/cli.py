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

if __name__ == "__main__":
    app()
