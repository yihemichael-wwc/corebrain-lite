from __future__ import annotations

import html
import re
import sqlite3
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

from corebrain.config import load_config
from corebrain.db import connect
from corebrain.utils.files import ensure_workspace


HEADING_RE = re.compile(r'^(#{1,6})\s+(.+?)\s*$')
LINK_RE = re.compile(r'\[([^\]]+)\]\(([^)]+)\)')


def _anchor(text: str) -> str:
    text = text.strip().lower()
    text = re.sub(r'[^\w\u4e00-\u9fff\s-]', '', text)
    text = re.sub(r'\s+', '-', text)
    return re.sub(r'-+', '-', text).strip('-')


def markdown_to_html(markdown_text: str) -> str:
    lines = markdown_text.splitlines()
    out: list[str] = []
    in_list = False
    in_pre = False
    for line in lines:
        if line.startswith('```'):
            if in_pre:
                out.append('</pre>')
            else:
                out.append('<pre>')
            in_pre = not in_pre
            continue
        if in_pre:
            out.append(html.escape(line))
            continue
        m = HEADING_RE.match(line)
        if m:
            level = len(m.group(1))
            text = m.group(2).strip()
            out.append(f'<h{level} id="{_anchor(text)}">{html.escape(text)}</h{level}>')
            continue
        if line.startswith('- '):
            if not in_list:
                out.append('<ul>')
                in_list = True
            content = html.escape(line[2:])
            content = LINK_RE.sub(lambda x: f'<a href="{html.escape(x.group(2), quote=True)}">{html.escape(x.group(1))}</a>', content)
            out.append(f'<li>{content}</li>')
            continue
        if in_list:
            out.append('</ul>')
            in_list = False
        if not line.strip():
            out.append('<p></p>')
        else:
            text = html.escape(line)
            text = LINK_RE.sub(lambda x: f'<a href="{html.escape(x.group(2), quote=True)}">{html.escape(x.group(1))}</a>', text)
            out.append(f'<p>{text}</p>')
    if in_list:
        out.append('</ul>')
    if in_pre:
        out.append('</pre>')
    return '\n'.join(out)


def page_shell(title: str, body: str, nav: str = '') -> bytes:
    html_doc = f'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{html.escape(title)}</title>
<style>
  body {{ font-family: -apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif; margin: 0; color: #111; background: #fafafa; }}
  header {{ padding: 16px 20px; background: #111827; color: white; }}
  header a {{ color: #93c5fd; text-decoration: none; margin-right: 12px; }}
  .wrap {{ display: grid; grid-template-columns: 280px 1fr; min-height: calc(100vh - 64px); }}
  nav {{ border-right: 1px solid #e5e7eb; padding: 16px; background: #fff; overflow: auto; }}
  main {{ padding: 24px; overflow: auto; }}
  h1,h2,h3,h4 {{ margin-top: 1.2em; }}
  a {{ color: #2563eb; }}
  pre {{ background: #111827; color: #e5e7eb; padding: 16px; overflow: auto; border-radius: 8px; }}
  code {{ background: #f3f4f6; padding: 2px 4px; border-radius: 4px; }}
  .card {{ background: white; border: 1px solid #e5e7eb; border-radius: 10px; padding: 14px; margin-bottom: 12px; }}
  .muted {{ color: #6b7280; }}
  input[type=text] {{ width: 100%; padding: 10px 12px; border: 1px solid #d1d5db; border-radius: 8px; }}
</style>
</head>
<body>
<header>
  <strong>CoreBrain</strong>
  <a href="/">Home</a>
  <a href="/entities">Entities</a>
  <a href="/sources">Sources</a>
  <a href="/tasks">Tasks</a>
  <a href="/search">Search</a>
</header>
<div class="wrap">
<nav>{nav}</nav>
<main>{body}</main>
</div>
</body>
</html>'''
    return html_doc.encode('utf-8')


@dataclass
class Item:
    id: str
    title: str
    subtitle: str
    href: str


class CoreBrainWebApp:
    def __init__(self):
        self.cfg = load_config()
        ensure_workspace(self.cfg.workspace)
        self.pages_dir = (self.cfg.workspace / 'brain' / 'pages').resolve()

    def _safe_page_text(self, page_row) -> str:
        if not page_row:
            return '# Not found\n'
        path = Path(page_row['path']).resolve()
        try:
            path.relative_to(self.pages_dir)
        except ValueError:
            return '# Blocked\n\nPage file is outside the configured workspace pages directory.'
        if path.exists():
            return path.read_text(encoding='utf-8')
        return f'# Missing\n\nPage file not found: {page_row["path"]}'

    def _with_conn(self, fn):
        conn = connect(self.cfg.sqlite_path)
        try:
            return fn(conn)
        finally:
            conn.close()

    def items(self, kind: str) -> list[Item]:
        def _inner(conn):
            rows = []
            if kind == 'entities':
                rows = conn.execute("SELECT id, canonical_name AS title, COALESCE(summary,'') AS subtitle FROM entities ORDER BY updated_at DESC").fetchall()
                return [Item(id=r['id'], title=r['title'] or r['id'], subtitle=r['subtitle'] or '', href=f"/entity/{quote(r['id'])}") for r in rows]
            if kind == 'sources':
                rows = conn.execute("SELECT id, title, COALESCE(url,'') AS subtitle FROM sources ORDER BY COALESCE(imported_at, captured_at) DESC").fetchall()
                return [Item(id=r['id'], title=r['title'] or r['id'], subtitle=r['subtitle'] or '', href=f"/source/{quote(r['id'])}") for r in rows]
            if kind == 'tasks':
                rows = conn.execute("SELECT id, title, COALESCE(description,'') AS subtitle FROM tasks ORDER BY priority ASC, created_at DESC").fetchall()
                return [Item(id=r['id'], title=r['title'] or r['id'], subtitle=r['subtitle'] or '', href=f"/task/{quote(r['id'])}") for r in rows]
            return []
        return self._with_conn(_inner)

    def page_for_entity(self, entity_id: str):
        return self._with_conn(lambda conn: conn.execute('SELECT * FROM pages WHERE entity_id=? ORDER BY updated_at DESC LIMIT 1', (entity_id,)).fetchone())

    def source_page(self, source_id: str):
        return self._with_conn(lambda conn: conn.execute('SELECT * FROM pages WHERE id=?', (f'src_{source_id}',)).fetchone())

    def task_page(self, task_id: str):
        return self._with_conn(lambda conn: conn.execute('SELECT * FROM pages WHERE id=?', (f'pag_{task_id}',)).fetchone())

    def page_by_id(self, page_id: str):
        return self._with_conn(lambda conn: conn.execute('SELECT * FROM pages WHERE id=?', (page_id,)).fetchone())

    def render_page_markdown(self, page_row) -> str:
        return self._safe_page_text(page_row)

    def index_body(self) -> str:
        def _inner(conn):
            stats = {}
            for table in ['entities', 'sources', 'tasks', 'pages', 'search_index']:
                stats[table] = conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
            cards = ''.join(f'<div class="card"><strong>{k}</strong>: {v}</div>' for k, v in stats.items())
            return f'''
<h1>CoreBrain</h1>
<p class="muted">SQLite-backed knowledge pages</p>
<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;">{cards}</div>
<div class="card"><p>Use the links above to browse entities, sources, tasks, and search results.</p></div>
'''
        return self._with_conn(_inner)

    def list_body(self, kind: str) -> str:
        items = self.items(kind)
        rows = ''.join(f'<div class="card"><div><a href="{i.href}"><strong>{html.escape(i.title)}</strong></a></div><div class="muted">{html.escape(i.subtitle)}</div></div>' for i in items)
        return f'<h1>{html.escape(kind.title())}</h1>{rows}'

    def detail_body(self, title: str, page_row, fallback: str = '') -> str:
        md = self.render_page_markdown(page_row) if page_row else fallback
        return f'<h1>{html.escape(title)}</h1><div class="card">{markdown_to_html(md)}</div>'

    def search_body(self, query: str | None) -> str:
        if not query:
            return '<h1>Search</h1><form method="get"><input type="text" name="q" placeholder="search..." /></form>'
        def _inner(conn):
            rows = conn.execute(
                """
                SELECT target_type, target_id, title, summary
                FROM search_index
                WHERE search_index MATCH ?
                LIMIT 50
                """,
                (query,),
            ).fetchall()
            cards = []
            for r in rows:
                href = f'/{r["target_type"]}/{quote(r["target_id"])}' if r['target_type'] in ('entity', 'source', 'task') else '#'
                cards.append(f'<div class="card"><div><a href="{href}"><strong>{html.escape(r["title"] or r["target_id"] or "")}</strong></a></div><div class="muted">{html.escape(r["target_type"])} · {html.escape(r["summary"] or "")}</div></div>')
            return f'''<h1>Search</h1><form method="get"><input type="text" name="q" value="{html.escape(query)}" placeholder="search..." /></form><p class="muted">{len(rows)} hit(s)</p>{''.join(cards)}'''
        return self._with_conn(_inner)


class CoreBrainHandler(BaseHTTPRequestHandler):
    app: CoreBrainWebApp | None = None

    def do_GET(self):
        assert self.app is not None
        parsed = urlparse(self.path)
        path = parsed.path.rstrip('/') or '/'
        params = parse_qs(parsed.query)
        try:
            if path == '/':
                body = self.app.index_body()
                self._reply('CoreBrain', body)
                return
            if path == '/entities':
                self._reply('Entities', self.app.list_body('entities'))
                return
            if path == '/sources':
                self._reply('Sources', self.app.list_body('sources'))
                return
            if path == '/tasks':
                self._reply('Tasks', self.app.list_body('tasks'))
                return
            if path == '/search':
                q = (params.get('q') or [None])[0]
                self._reply('Search', self.app.search_body(q))
                return
            if path.startswith('/entity/'):
                entity_id = unquote(path.split('/', 2)[2])
                page = self.app.page_for_entity(entity_id)
                self._reply(entity_id, self.app.detail_body(f'Entity: {entity_id}', page))
                return
            if path.startswith('/source/'):
                source_id = unquote(path.split('/', 2)[2])
                page = self.app.source_page(source_id)
                self._reply(source_id, self.app.detail_body(f'Source: {source_id}', page))
                return
            if path.startswith('/task/'):
                task_id = unquote(path.split('/', 2)[2])
                page = self.app.task_page(task_id)
                self._reply(task_id, self.app.detail_body(f'Task: {task_id}', page))
                return
            if path.startswith('/page/'):
                page_id = unquote(path.split('/', 2)[2])
                page = self.app.page_by_id(page_id)
                title = page['title'] if page else page_id
                self._reply(title, self.app.detail_body(f'Page: {title}', page))
                return
            self.send_error(404, 'Not found')
        except Exception as e:
            self.send_error(500, f'Internal error: {e}')

    def log_message(self, format, *args):
        return

    def _reply(self, title: str, body: str):
        data = page_shell(title, body)
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Security-Policy', "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def serve(host: str = '127.0.0.1', port: int = 8000):
    app = CoreBrainWebApp()
    CoreBrainHandler.app = app
    server = ThreadingHTTPServer((host, port), CoreBrainHandler)
    try:
        print(f'CoreBrain web: http://{host}:{port}')
        server.serve_forever()
    finally:
        app.close()
        server.server_close()
