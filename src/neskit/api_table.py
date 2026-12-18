"""Page-local, manual JSON imports from server-configured GET endpoints."""

import os
import re
from collections.abc import Sequence
from dataclasses import dataclass
from urllib.parse import urlsplit

import aiohttp
from nicegui import ui

from .dataset import Dataset, Sum
from .formats import MAX_INPUT, MAX_ROWS, DataIssue, Records, decode_json, records


@dataclass(frozen=True)
class ApiSource:
    name: str = "DEMO"
    path: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not re.fullmatch(
            r"[A-Z][A-Z0-9_]{0,31}", self.name
        ):
            raise ValueError("Use a source name such as SALES, not a URL")
        if (
            not isinstance(self.path, str)
            or len(self.path) > 120
            or (self.path and not re.fullmatch(r"[\w-]+(?:\.[\w-]+){0,7}", self.path))
        ):
            raise ValueError("Use up to eight field names such as data.items")

    async def fetch(self) -> bytes:
        # A draft can select a name, never a URL, header or credential.
        prefix = f"NESKIT_API_{self.name}"
        url = os.getenv(prefix + "_URL", "")
        if not url:
            raise DataIssue(f"Set {prefix}_URL on the server and restart.")
        try:
            parts = urlsplit(url)
            local = parts.scheme == "http" and parts.hostname in ("127.0.0.1", "::1")
            if (
                not parts.hostname
                or parts.username is not None
                or parts.fragment
                or "\\" in url
                or not url.isprintable()
                or (not local and parts.scheme != "https")
            ):
                raise ValueError
            headers = {"Accept": "application/json", "Accept-Encoding": "identity"}
            token = os.getenv(prefix + "_TOKEN")
            if token:
                if not token.isascii() or not token.isprintable():
                    raise ValueError
                headers["Authorization"] = f"Bearer {token}"
            timeout = aiohttp.ClientTimeout(total=10, connect=4)
            async with aiohttp.ClientSession(
                timeout=timeout, auto_decompress=False, trust_env=False
            ) as client:
                async with client.get(
                    url, headers=headers, allow_redirects=False
                ) as response:
                    if response.status != 200:
                        raise DataIssue(
                            f"HTTP {response.status}. Check the configured source."
                        )
                    if (
                        response.headers.get("Content-Encoding", "identity").lower()
                        != "identity"
                    ):
                        raise DataIssue("Expected an uncompressed JSON response.")
                    if (
                        response.content_type != "application/json"
                        and not response.content_type.endswith("+json")
                    ):
                        raise DataIssue("Expected a JSON content type.")
                    data = bytearray()
                    async for chunk in response.content.iter_chunked(16384):
                        if len(data) + len(chunk) > MAX_INPUT:
                            raise DataIssue("Response exceeds 512,000 bytes.")
                        data.extend(chunk)
                    return bytes(data)
        except DataIssue:
            raise
        except TimeoutError:
            raise DataIssue("The API request timed out.") from None
        except (aiohttp.ClientError, OSError, ValueError):
            raise DataIssue(f"Check {prefix}_URL and the server connection.") from None

    def project(self, data: bytes, columns: Sequence[str]) -> Records:
        try:
            rows = decode_json(data)
            if self.path:
                for key in self.path.split("."):
                    rows = rows[key]
            if not isinstance(rows, list) or len(rows) > MAX_ROWS:
                raise ValueError
            return records([{key: row[key] for key in columns} for row in rows])
        except (ValueError, KeyError, TypeError):
            raise DataIssue(
                "Expected up to 5,000 JSON rows. Check the array path and column names."
            ) from None


class ApiTable(Dataset):
    empty_hint = "Refresh the linked API table to load rows."

    def __init__(
        self, source: ApiSource, columns: Sequence[str], sums: Sequence[Sum] = ()
    ) -> None:
        super().__init__(columns, sums)
        self.source = source
        self.refreshes = 0

    async def request_rows(self) -> Records:
        if self.source.name == "DEMO":
            samples = (
                b'[{"Region":"East","Units":120},{"Region":"West","Units":80},{"Region":"East","Units":30}]',
                b'[{"Region":"East","Units":150},{"Region":"West","Units":110},{"Region":"North","Units":50}]',
            )
            data = samples[self.refreshes % 2]
        else:
            data = await self.source.fetch()
        return self.source.project(data, self.columns)

    def accept(self, rows: Records) -> None:
        if rows:
            self.load(rows)
        else:
            self.empty_hint = "No rows returned."
            self._publish([], imported=True)
        self.refreshes += 1

    def _upload_control(self) -> None:
        busy = False

        async def refresh() -> None:
            nonlocal busy
            if busy or button.is_deleted:
                return
            busy = True
            button.disable()
            status.set_text("Loading…")
            try:
                rows = await self.request_rows()
                if button.is_deleted:
                    return
                self.accept(rows)
                status.set_text(f"Loaded {len(rows)} rows.")
            except DataIssue as exc:
                if not button.is_deleted:
                    status.set_text(
                        f"{exc} Previous data kept." if self.refreshes else str(exc)
                    )
            finally:
                busy = False
                if not button.is_deleted:
                    button.enable()

        with ui.row().classes("items-center"):
            button = ui.button("Refresh data", on_click=refresh).props("no-caps")
            ui.label(
                "Offline demo"
                if self.source.name == "DEMO"
                else f"GET · {self.source.name}"
            )
        status = (
            ui.label(
                f"Loaded {len(self.rows.get())} rows."
                if self.refreshes
                else "Ready to refresh."
            )
            .classes("ok-muted")
            .props('role="status"')
        )
