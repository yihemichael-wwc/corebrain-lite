from __future__ import annotations

import typer

from corebrain.web import serve


web_app = typer.Typer(add_completion=False, help='Web UI commands')


@web_app.command('serve')
def web_serve(
    host: str = typer.Option('127.0.0.1', '--host'),
    port: int = typer.Option(8000, '--port'),
):
    serve(host=host, port=port)
