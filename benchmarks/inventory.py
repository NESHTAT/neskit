"""Run with the isolated wheel interpreter; metadata is not a legal review."""

import argparse
import hashlib
import json
import platform
from importlib.metadata import distribution, distributions, version
from pathlib import Path


def inventory():
    for package in sorted(distributions(), key=lambda p: p.name.casefold()):
        meta = package.metadata
        if package.name == "neskit":
            continue
        yield {
            "name": package.name,
            "version": package.version,
            "expression": meta.get("License-Expression"),
            "label": (meta.get("License") or "").split("\n")[0][:120],
            "classifiers": [
                item
                for item in meta.get_all("Classifier", [])
                if item.startswith("License ::")
            ],
            "license_files": [
                str(f)
                for f in package.files or []
                if f.name.lower().startswith(
                    ("license", "licence", "copyright", "notice", "copying")
                )
            ],
        }


def frontend():
    """Record shipped assets, including optional components not loaded by Neskit."""
    package = distribution("nicegui")
    for path in sorted(package.files or [], key=str):
        if path.suffix not in {
            ".js",
            ".mjs",
            ".css",
            ".woff",
            ".woff2",
            ".ttf",
            ".svg",
            ".png",
            ".ico",
            ".wasm",
        }:
            continue
        data = path.read_binary()
        yield {
            "path": str(path),
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--extras", action="store_true", help="Label an installation with ai,data,xlsx"
    )
    args = parser.parse_args()
    sdk = version("neskit")
    if args.extras:
        for name in (
            "httpx",
            "httpx-sse",
            "pandas",
            "polars",
            "openpyxl",
            "defusedxml",
        ):
            version(name)
    suffix = "-extras" if args.extras else ""
    directory = (
        Path("dist")
        / "review"
        / f"{sdk}-py{platform.python_version()}-{platform.system()}-{platform.machine()}"
    )
    directory.mkdir(parents=True, exist_ok=True)
    base = directory / f"dependencies{suffix}-{sdk}"
    packages = list(inventory())
    base.with_name(base.name + ".json").write_text(
        json.dumps(packages, indent=2) + "\n"
    )
    base.with_name(base.name + ".txt").write_text(
        "".join(f"{p['name']}=={p['version']}\n" for p in packages)
    )
    print(f"{len(packages)} dependencies · {base}.txt")
    assets = list(frontend())
    if not assets:
        raise RuntimeError("No NiceGUI assets found")
    (directory / f"frontend{suffix}.json").write_text(
        json.dumps(
            {
                "distribution": "nicegui",
                "version": version("nicegui"),
                "assets": assets,
            },
            indent=2,
        )
        + "\n"
    )
    print(f"{len(assets)} frontend files · NiceGUI {version('nicegui')}")
