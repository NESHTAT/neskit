import io
import json
import zipfile

import pytest

from neskit import revisions
from neskit.builder import FORMAT, Block, Draft, python_source, serialize
from neskit.revisions import Changed, History, bundle
from neskit.workspace import Workspace


def design(label):
    return Draft((Block("title", label),))


def test_layers_are_local_and_conflict_checked(tmp_path):
    store = History(tmp_path)
    first = {"/": {"heading": {"name": "Private", "locked": True}}}
    store.save_layers({}, first)
    assert store.read_layers() == first
    with pytest.raises(Changed):
        store.save_layers({}, {"/": {"heading": {"hidden": True}}})
    assert store.read_layers() == first
    assert store.versions() == {}
    (store.folder / "layers.json").write_text('{"a":{"b":{"hidden":"false"}}}')
    with pytest.raises(ValueError):
        store.read_layers()


@pytest.mark.parametrize("version", range(1, 13))
def test_migration_retains_original(tmp_path, version):
    folder = tmp_path / "old"
    folder.mkdir()
    (folder / ".neskit.json").write_text('{"template":"builder","port":0}')
    original = json.dumps(
        {
            "format": f"neskit/{version}",
            "blocks": [{"kind": "title", "label": "Original", "uid": "old"}],
        }
    )
    if version < 3:
        document = json.loads(original)
        document["blocks"][0].pop("uid")
        original = json.dumps(document)
    (folder / "draft.json").write_text(original)
    (folder / "app.py").write_text("# manual\n")
    history = History(Workspace(tmp_path).projects["old"].directory)
    migrated = history.open()
    assert history.get(1).raw == original
    assert history.open() == migrated and migrated.number == 2
    assert json.loads(migrated.raw)["format"] == FORMAT
    with pytest.raises(Changed, match="app.py"):
        history.save(migrated, design("New"))
    assert (folder / "app.py").read_text() == "# manual\n"


def test_restore_and_transfer(tmp_path):
    workspace = Workspace(tmp_path)
    workspace.create_draft("demo", design("A"))
    h = History(tmp_path / "demo")
    first = h.open()
    second = h.save(first, design("B"))
    with pytest.raises(Changed):
        h.save(first, design("Lost"))
    third = h.save(second, design("C"))
    restored = h.save(third, h.get(1).draft)
    assert restored.draft == first.draft
    assert h.save(restored, h.get(2).draft).draft == second.draft
    (h.directory / ".env").write_text("private fixture")
    with zipfile.ZipFile(io.BytesIO(bundle(h.open().draft))) as archive:
        assert set(archive.namelist()) == {".neskit.json", "draft.json", "app.py"}
        assert str(tmp_path).encode() not in archive.read("app.py")
        archive.extractall(tmp_path / "copy")
    assert (
        History(Workspace(tmp_path).projects["copy"].directory).open().draft
        == second.draft
    )


@pytest.mark.parametrize("complete", [True, False])
def test_interrupted_publication(tmp_path, complete):
    Workspace(tmp_path).create_draft("demo", design("before"))
    h = History(tmp_path / "demo")
    original = h.open()
    after = design("after")
    h.pending.write_text(serialize(after))
    h.design.write_text(serialize(after))
    if complete:
        h.script.write_text(python_source(after))
    recovered = History(h.directory).open()
    assert recovered.draft == (after if complete else original.draft)
    assert h.design.read_text() == recovered.raw
    assert h.script.read_text() == python_source(recovered.draft)
    assert not h.pending.exists()


def test_failed_write_and_symlink(tmp_path, monkeypatch):
    Workspace(tmp_path).create_draft("demo", design("before"))
    h = History(tmp_path / "demo")
    first = h.open()
    replace = revisions.os.replace

    def fail(src, dst):
        if dst == h.script:
            raise OSError("out of space")
        replace(src, dst)

    monkeypatch.setattr(revisions.os, "replace", fail)
    with pytest.raises(OSError):
        h.save(first, design("after"))
    assert h.open() == first
    h.design.rename(tmp_path / "outside")
    h.design.symlink_to(tmp_path / "outside")
    with pytest.raises(ValueError):
        h.save(first, design("after"))
    assert (tmp_path / "outside").read_text() == first.raw
