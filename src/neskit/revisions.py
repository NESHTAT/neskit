"""Immutable design revisions for the single-process local Workspace."""

import difflib
import io
import json
import os
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from .builder import FORMAT, Draft, python_source, restore, serialize


class Changed(ValueError):
    """A visual save would overwrite a newer or manually edited file."""


def _read(path: Path, limit: int = 32768) -> str:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > limit:
        raise ValueError(f"Expected a regular {path.name} up to {limit // 1024} KiB.")
    return path.read_bytes().decode("utf-8")


def _atomic(path: Path, text: str) -> None:
    if path.is_symlink():
        raise ValueError("Cannot replace a symbolic link.")
    with NamedTemporaryFile(dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write(text.encode())
            out.flush()
            os.fsync(out.fileno())
            out.close()
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def bundle(draft: Draft) -> bytes:
    """Export only regenerated files, never the contents of a project folder."""
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("draft.json", serialize(draft))
        archive.writestr("app.py", python_source(draft))
        archive.writestr(".neskit.json", json.dumps({"template": "builder", "port": 0}))
    return data.getvalue()


@dataclass(frozen=True)
class Revision:
    number: int
    raw: str

    @property
    def draft(self) -> Draft:
        return restore(self.raw)


class History:
    def __init__(self, directory: Path):
        self.directory = directory
        self.folder = directory / ".neskit-history"
        self.design = directory / "draft.json"
        self.script = directory / "app.py"
        self.pending = self.folder / "pending.json"

    def read_layers(self) -> dict[str, dict[str, dict]]:
        self._check()
        path = self.folder / "layers.json"
        if not path.exists() and not path.is_symlink():
            return {}
        data = json.loads(_read(path, 131072))
        if not isinstance(data, dict):
            raise ValueError("Invalid layer settings")
        for page in data.values():
            if not isinstance(page, dict):
                raise ValueError("Invalid layer settings")
            for entry in page.values():
                if (
                    not isinstance(entry, dict)
                    or not set(entry) <= {"name", "hidden", "locked", "collapsed"}
                    or not isinstance(entry.get("name", ""), str)
                    or len(entry.get("name", "")) > 64
                    or any(type(v) is not bool for k, v in entry.items() if k != "name")
                ):
                    raise ValueError("Invalid layer settings")
        return data

    def save_layers(self, base: dict, settings: dict) -> None:
        if settings == base:
            return
        if self.read_layers() != base:
            raise Changed(
                "Another tab saved newer layer settings. Reopen or save a copy."
            )
        raw = json.dumps(settings, ensure_ascii=False)
        if len(raw.encode()) > 131072:
            raise ValueError("Layer settings exceed 128 KiB")
        _atomic(self.folder / "layers.json", raw)

    def _check(self) -> None:
        if self.directory.resolve() != self.directory or self.folder.is_symlink():
            raise ValueError("Invalid project directory.")
        self.folder.mkdir(exist_ok=True)

    def _file(self, number: int) -> Path:
        return self.folder / f"{number:08d}.json"

    def versions(self) -> dict[int, str]:
        self._check()
        result = {}
        for path in sorted(self.folder.glob("[0-9]" * 8 + ".json"), reverse=True):
            if path.is_symlink() or not path.is_file():
                raise ValueError("Invalid revision file.")
            n = int(path.stem)
            stamp = datetime.fromtimestamp(path.stat().st_mtime)
            result[n] = f"v{n} · {stamp:%Y-%m-%d %H:%M:%S}"
        return result

    def get(self, number: int) -> Revision:
        self._check()
        return Revision(number, _read(self._file(number)))

    def _recover(self, current: Revision) -> Revision:
        # draft.json goes first; app.py is the last file published. A crash
        # between them can only require a draft rollback, never a Python write.
        proposed = _read(self.pending)
        raw = _read(self.design)
        if raw == proposed and _read(self.script, 262144) == python_source(
            restore(raw)
        ):
            self.pending.rename(self._file(current.number + 1))
            return Revision(current.number + 1, raw)
        if raw == proposed:
            _atomic(self.design, current.raw)
        self.pending.unlink()
        return current

    def open(self) -> Revision:
        number = next(iter(self.versions()), 0)
        if not number:
            raw = _read(self.design)
            restore(raw)
            _atomic(self._file(1), raw)
            number = 1
        current = self.get(number)
        if self.pending.exists() or self.pending.is_symlink():
            current = self._recover(current)
        raw = _read(self.design)
        if raw != current.raw:
            raise Changed(
                "draft.json changed outside Builder. Import it as a new project."
            )
        draft = current.draft
        if json.loads(current.raw).get("format") != FORMAT:
            migrated = serialize(draft)
            restore(migrated)
            current = Revision(current.number + 1, migrated)
            _atomic(self.pending, migrated)
            _atomic(self.design, migrated)
            self.pending.rename(self._file(current.number))
        return current

    def diff(self, draft: Draft) -> str:
        self._check()
        return "".join(
            difflib.unified_diff(
                _read(self.script, 262144).splitlines(True),
                python_source(draft).splitlines(True),
                fromfile="app.py on disk",
                tofile="Builder preview",
                n=2,
            )
        )

    def save(self, base: Revision, draft: Draft) -> Revision:
        current = self.open()
        if base != current:
            raise Changed("Another tab saved a newer version. Reopen or save a copy.")
        expected = python_source(current.draft)
        if _read(self.script, 262144) != expected:
            raise Changed(
                "app.py differs from the generated code. Save a copy to keep both."
            )
        raw = serialize(draft)
        restore(raw)
        if current.raw == raw:
            return current
        code = python_source(draft)
        _atomic(self.pending, raw)
        try:
            _atomic(self.design, raw)
            if _read(self.script, 262144) != expected:
                raise Changed("app.py changed during save. Save a copy.")
            _atomic(self.script, code)
            self.pending.rename(self._file(current.number + 1))
        except (OSError, ValueError):
            if self.pending.exists():
                self._recover(current)
            raise
        return Revision(current.number + 1, raw)
