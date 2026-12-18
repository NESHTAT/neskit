import asyncio
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest

from neskit.api_table import ApiSource, ApiTable
from neskit.builder import api_draft, python_source, restore, serialize
from neskit.dataset import Sum
from neskit.formats import MAX_INPUT, DataIssue


def test_http_projection_redirect_size_and_secrets(monkeypatch):
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append((self.path, self.headers.get("Authorization")))
            if self.path == "/redirect":
                self.send_response(302)
                self.send_header("Location", "/rows")
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            if self.path == "/large":
                self.wfile.write(b" " * (MAX_INPUT + 1))
            else:
                self.wfile.write(
                    b'{"data":{"items":[{"Region":"East","Units":7,"unused":{"x":1}}]}}'
                )

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            root = f"http://127.0.0.1:{server.server_port}"
            monkeypatch.setenv("NESKIT_API_SALES_TOKEN", "synthetic-token")
            monkeypatch.setenv("NESKIT_API_SALES_URL", root + "/rows")
            draft = json.loads(serialize(api_draft()))
            draft["blocks"][0]["api"] = {"name": "SALES", "path": "data.items"}
            project = restore(json.dumps(draft)).reorder(0, 1)
            assert restore(serialize(project)) == project
            block = project.blocks[1]
            table = ApiTable(block.api, block.options(), project.sums(2))
            assert not seen
            table.accept(asyncio.run(table.request_rows()))
            assert table.rows.get() == [{"Region": "East", "Units": 7}]
            for path, error in [("/redirect", "302"), ("/large", "512,000")]:
                monkeypatch.setenv("NESKIT_API_SALES_URL", root + path)
                with pytest.raises(DataIssue, match=error):
                    asyncio.run(table.request_rows())
            assert seen == [
                (p, "Bearer synthetic-token") for p in ("/rows", "/redirect", "/large")
            ]
            code = python_source(project)
            compile(code, "api.py", "exec")
            for text in (code, serialize(project)):
                assert (
                    "synthetic-token" not in text
                    and root not in text
                    and "East" not in text
                )
        finally:
            server.shutdown()
            thread.join()


def test_bad_refresh_preserves_table_and_chart():
    spec = Sum("Region", "Units")
    table = ApiTable(ApiSource(), ["Region", "Units"], [spec])
    table.accept(asyncio.run(table.request_rows()))
    snapshot = table.rows.get()
    with pytest.raises(DataIssue):
        table.accept([{"Region": "West", "Units": "bad"}])
    assert table.rows.get() == snapshot
    assert table.results[spec].get().total == 230
    for data in [
        b"{}",
        b'[{"Region":"East"}]',
        b'[{"Region":"E","Units":3,"Units":4}]',
        b'[{"Region":"E","Units":[]}]',
    ]:
        with pytest.raises(DataIssue):
            table.source.project(data, table.columns)
    table.accept([])
    assert not table.rows.get() and not table.results[spec].get().points


def test_draft_does_not_supply_connection_settings(monkeypatch):
    for extra in [
        {"name": "http://127.0.0.1"},
        {"token": "secret"},
        {"path": "data..rows"},
        {"url": "https://example.invalid"},
    ]:
        data = json.loads(serialize(api_draft()))
        data["blocks"][0]["api"] = extra
        with pytest.raises(ValueError):
            restore(json.dumps(data))
    for url in [
        "http://example.invalid",
        "https://user:pass@example.invalid",
        "file:///test",
    ]:
        monkeypatch.setenv("NESKIT_API_SALES_URL", url)
        with pytest.raises(DataIssue, match="NESKIT_API_SALES_URL"):
            asyncio.run(ApiSource("SALES").fetch())
