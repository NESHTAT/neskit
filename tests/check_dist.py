"""Verify the current wheel and sdist against this checkout and write SHA-256 sums."""

import hashlib
import tarfile
import tomllib
import zipfile
from configparser import ConfigParser
from email.parser import BytesParser
from pathlib import Path, PurePosixPath


def check_source(source: tarfile.TarFile, stem: str) -> None:
    """Reject machine-local output and files outside the distribution tree."""
    seen = set()
    for member in source:
        path = PurePosixPath(member.name)
        assert path.parts and path.parts[0] == stem and str(path) == member.name, path
        assert member.isfile() and path not in seen and "\\" not in member.name, path
        seen.add(path)
        name = path.relative_to(stem)
        assert name.parts and (
            str(name) == ".gitignore"
            or not any(
                part.startswith(".") or part == "__pycache__" for part in name.parts
            )
        ), path
        assert name.suffix.lower() not in {".db", ".pem", ".key", ".pyc", ".log"}, path
        assert ".sqlite" not in name.name.lower(), path
        if name.parts[0] == "benchmarks":
            assert name.suffix == ".py" or name.name == "requirements.txt", path
        if name.parts[0] == "research":
            assert name.suffix in {".md", ".py"} or name.name in {
                "sources.txt",
                "supplement.txt",
            }, path
        assert name.parts[0] not in {
            "dist",
            "site",
            "neskit-apps",
            "AGENTS.md",
            "REPORT.md",
        }, path
        if str(name) != "PKG-INFO":
            local = Path(name)
            assert (
                not local.is_symlink()
                and source.extractfile(member).read() == local.read_bytes()
            ), path


def main():
    project = tomllib.loads(Path("pyproject.toml").read_text())["project"]
    version = project["version"]
    stem = f"neskit-{version}"
    wheel = Path("dist") / f"{stem}-py3-none-any.whl"
    sdist = Path("dist") / f"{stem}.tar.gz"
    package = Path("src/neskit")
    expected = {
        path.relative_to("src").as_posix(): path.read_bytes()
        for path in [
            *package.rglob("*.py"),
            package / "py.typed",
            package / "favicon.svg",
            package / "pixels.js",
            package / "pixel_banner.js",
            package / "animated_metric.js",
            package / "workspace.css",
            package / "builder.css",
            package / "layouts.css",
            package / "motion.css",
        ]
    }
    with zipfile.ZipFile(wheel) as archive, tarfile.open(sdist) as source:
        check_source(source, stem)
        info = f"{stem}.dist-info/"
        assert archive.testzip() is None
        assert len(set(archive.namelist())) == len(archive.namelist())
        assert {
            n.removeprefix(info) for n in archive.namelist() if n.startswith(info)
        } == {
            "METADATA",
            "WHEEL",
            "entry_points.txt",
            "RECORD",
            "licenses/LICENSE",
            "licenses/THIRD_PARTY_NOTICES.md",
        }
        for notice in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
            assert (
                archive.read(info + "licenses/" + notice) == Path(notice).read_bytes()
            )
        assert {n for n in archive.namelist() if not n.startswith(info)} == set(
            expected
        )
        metadata = BytesParser().parsebytes(archive.read(info + "METADATA"))
        assert metadata["Name"] == project["name"] == "neskit"
        assert metadata["Version"] == version
        assert set(metadata.get_all("License-File", [])) == set(
            project["license-files"]
        )
        assert set(metadata.get_all("Provides-Extra")) == set(
            project["optional-dependencies"]
        )
        scripts = ConfigParser()
        scripts.read_string(archive.read(info + "entry_points.txt").decode())
        assert dict(scripts["console_scripts"]) == {"neskit": "neskit.cli:main"}
        for name, contents in expected.items():
            assert archive.read(name) == contents, name
            assert source.extractfile(f"{stem}/src/{name}").read() == contents, name
        for name in (
            "README.md",
            "LICENSE",
            "THIRD_PARTY_NOTICES.md",
            "benchmarks/inventory.py",
            "tests/wheel_smoke.py",
            "examples/counter.py",
            "examples/deliveries.csv",
            "pyproject.toml",
            "site_hooks.py",
            "docs/assets/neskit.svg",
        ):
            assert (
                source.extractfile(f"{stem}/{name}").read() == Path(name).read_bytes()
            )
    sums = "".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
        for p in (wheel, sdist)
    )
    (wheel.parent / f"{stem}-SHA256SUMS").write_text(sums)
    print(sums, end="")


if __name__ == "__main__":
    main()
