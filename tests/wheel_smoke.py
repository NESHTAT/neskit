"""Use the test runner's browser to drive a fresh, Python-only wheel install."""

import asyncio
import json
import os
import signal
import socket
import subprocess
import tempfile
import time
import zipfile
from dataclasses import replace
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


async def recovery_fixture(root: Path):
    from neskit.layouts import order_insights
    from neskit.records_table import RecordsTable
    from neskit.workspace import Workspace

    source = Workspace(root)
    history = source.create_draft("Original", order_insights())
    first = history.open()
    block = first.draft.blocks[1]
    table = RecordsTable(block.uid, block.value, path=history.directory / "app.sqlite3")
    await table.write(
        {"Customer": "Demo Finch", "Region": "West", "Units": "4", "Amount": "42.50"}
    )
    history.save(first, replace(first.draft, home="Ledger"))
    return await source.download_backup("Original")


def main():
    python = Path(os.getenv("WHEEL_PYTHON", ".venv-wheel/bin/python")).absolute()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {
        "HOME": os.environ["HOME"],
        "PATH": str(python.parent),
        "NESKIT_PORT": str(port),
    }
    subprocess.run(
        [
            python,
            "-I",
            "-c",
            "import shutil, neskit as nk; from importlib.metadata import version; "
            "assert nk.__version__ == version('neskit'); assert not shutil.which('node'); "
            "assert 'site-packages' in nk.__file__; print(nk.__file__)",
        ],
        env=env,
        check=True,
    )
    cli = python.with_name("neskit")
    # Transfer only the backup; remove the synthetic source before restoring.
    with tempfile.TemporaryDirectory() as source:
        blob = asyncio.run(recovery_fixture(Path(source)))
    with tempfile.TemporaryDirectory() as temp, sync_playwright() as p:
        browser = p.chromium.launch(
            channel=os.getenv("BROWSER_CHANNEL", "chrome"), args=["--disable-gpu"]
        )

        def invoke(*args):
            return subprocess.run([cli, *args], cwd=temp, env=env, check=True)

        invoke("version")
        invoke("doctor")
        invoke("create", "demo")
        assert "import neskit as nk" in (Path(temp) / "demo/app.py").read_text()
        invoke("create", "sales", "--template", "dashboard")
        invoke("check", "sales/app.py")
        backup_file = Path(temp) / "orders.nkbackup"
        backup_file.write_bytes(blob)
        checked = subprocess.run(
            [cli, "check-backup", backup_file, "--json"],
            cwd=temp,
            env=env,
            check=True,
            capture_output=True,
        )
        assert json.loads(checked.stdout) == {"revisions": 2, "records": 1, "port": 0}
        assert b"Demo Finch" not in checked.stderr
        broken = Path(temp) / "broken.nkbackup"
        broken.write_bytes(blob[:-1])
        rejected = subprocess.run(
            [cli, "check-backup", broken, "--json"],
            cwd=temp,
            env=env,
            capture_output=True,
        )
        assert rejected.returncode == 2 and not rejected.stdout
        assert b"Demo Finch" not in rejected.stderr
        assert not (Path(temp) / "neskit-apps").exists()
        # Generate the archive in the development SDK and run in the wheel venv.
        from neskit.builder import finance_draft, python_source
        from neskit.layouts import order_insights
        from neskit.revisions import bundle

        archive = Path(temp) / "report.zip"
        (Path(temp) / "insights.py").write_text(python_source(order_insights()))
        archive.write_bytes(bundle(finance_draft()))
        with zipfile.ZipFile(archive) as transfer:
            transfer.extractall(Path(temp) / "transferred")

        def check(*args):
            proc = subprocess.Popen([cli, *args], cwd=temp, env=env)
            try:
                verify(proc, *args)
            finally:
                proc.send_signal(signal.SIGINT)
                assert proc.wait(timeout=10) == 0

        def verify(proc, command, file=None):
            deadline = time.monotonic() + 15
            while True:
                assert proc.poll() is None and time.monotonic() < deadline
                try:
                    with socket.create_connection(("127.0.0.1", port), 0.1):
                        break
                except OSError:
                    time.sleep(0.04)
            page = browser.new_context(locale="en-US").new_page()
            page.goto(f"http://127.0.0.1:{port}/")
            if command == "workspace":
                from neskit.backup import unpack

                page.get_by_role("button", name="Restore backup").click()
                page.get_by_label("New project name").fill("Recovered")
                page.locator('input[type="file"]').set_input_files(backup_file)
                page.get_by_role("button", name="Restore as new project").click()
                card = page.get_by_role("group", name="Recovered", exact=True)
                start = card.get_by_role("button", name="Start", exact=True)
                expect(start).to_be_visible(timeout=15000)
                start.click()
                restored = card.get_by_role("link", name="Open app")
                expect(restored).to_be_visible(timeout=15000)
                app = page.context.new_page()
                app.goto(restored.get_attribute("href"))
                expect(app.get_by_role("cell", name="Demo Finch")).to_be_visible()
                app.get_by_role("link", name="Insights").click()
                expect(app.get_by_text("Total: 42.50", exact=False)).to_be_visible()
                app.close()
                card.get_by_role("button", name="Stop").click()
                expect(start).to_be_visible(timeout=15000)
                with page.expect_download(timeout=15000) as exported:
                    card.get_by_role("button", name="Backup", exact=True).click()
                # The installed wheel must read back all revisions and SQLite rows.
                assert unpack(exported.value.path().read_bytes()) == unpack(blob)
                page.locator('a[href="/preview/finance"]').click(timeout=5000)
                page.get_by_label("From", exact=True).fill("2026-02-01")
                page.get_by_label("Through", exact=True).fill("2026-02-07")
                expect(page.get_by_text("$2,430.00", exact=True)).to_be_visible()
                page.get_by_text("Use template").click()
                page.get_by_label("Project name").fill("Budget")
                page.get_by_text("Create project", exact=True).click()
                budget = page.get_by_role("group", name="Budget", exact=True)
                budget.get_by_role("button", name="Start", exact=True).click()
                link = budget.get_by_role("link", name="Open app")
                expect(link).to_be_visible(timeout=10000)
                page.goto(link.get_attribute("href"))
                expect(page.get_by_text("9 of 9 transactions")).to_be_visible()
                page.context.close()
                return
            if command == "studio":
                page.get_by_role("button", name="Paper").click(timeout=5000)
                expect(page.locator(".nk-preview .ok-panel")).to_have_css(
                    "border-radius", "8px"
                )
                with page.expect_download(timeout=5000) as download:
                    page.get_by_role("button", name="Download Python").click()
                download.value.save_as(Path(temp) / "theme.py")
                page.locator('a[href="/builder"]').click()
                page.get_by_role("button", name="AI assistant").click()
                dialog = page.get_by_role("dialog")
                dialog.get_by_text("Sales plan at 75%").click()
                dialog.get_by_text("Generate layout").click()
                expect(dialog.get_by_text("Target: 75")).to_be_visible()
                dialog.get_by_text("Close", exact=True).click()
                expect(dialog).to_have_count(0)
                page.get_by_role("combobox", name="Columns").click()
                page.get_by_role("option", name="2", exact=True).click()
                preview = page.locator(".builder-preview")
                expect(preview.locator(".ok-grid")).to_be_visible()
                page.get_by_role("combobox", name="Theme").click()
                page.get_by_role("option", name="Ocean").click()
                # Both settings replace the canvas nodes. Select the new heading.
                expect(preview).to_have_css("border-radius", "24px")
                preview.get_by_role("heading", name="Release planner").click()
                expect(page.locator(".builder-inspect")).to_contain_text(
                    "Release planner"
                )
                page.get_by_label("Text color", exact=True).fill("#2443B7")
                page.get_by_label("Text size (px)", exact=True).fill("34")
                page.get_by_role("button", name="Apply style").click()
                expect(
                    page.locator(".builder-preview").get_by_role(
                        "heading", name="Release planner"
                    )
                ).to_have_css("font-size", "34px")
                page.get_by_role("button", name="Bar chart").click()
                page.get_by_role("combobox", name="Scale by").click()
                page.get_by_role("option", name="4 · Capacity").click()
                page.get_by_role("button", name="Add block").click()
                expect(
                    page.get_by_text("Tasks by month", exact=True).last
                ).to_be_visible()
                page.get_by_role("button", name="Data table").click()
                page.get_by_role("button", name="Add block").click()
                expect(
                    page.locator('.builder-preview input[type="file"]')
                ).to_have_count(1)
                page.get_by_role("button", name="Bar chart").click()
                page.get_by_role("combobox", name="Data source").click()
                page.get_by_role("option", name="7 · Sales").click()
                expect(page.get_by_role("combobox", name="Group by")).to_be_visible()
                page.get_by_role("button", name="Add block").click()
                expect(
                    page.get_by_text("Upload a CSV or JSON", exact=False)
                ).to_be_visible()
                page.get_by_role("button", name="New page").click()
                page.get_by_label("Page name").fill("Team notes")
                page.get_by_label("Page path").fill("/team")
                page.get_by_role("button", name="Create page").click()
                expect(page.get_by_role("heading", name="Team notes")).to_be_visible()
                with page.expect_download(timeout=5000) as export:
                    page.get_by_role("button", name="Download app.py").click()
                export.value.save_as(Path(temp) / "built.py")
                page.get_by_text("Finance dashboard", exact=True).click()
                expect(page.get_by_text("9 of 9 rows")).to_be_visible()
                with page.expect_download() as dashboard:
                    page.get_by_role("button", name="Download app.py").click()
                dashboard.value.save_as(Path(temp) / "report_app.py")
                page.get_by_role("button", name="Home", exact=True).click()
                page.get_by_role("button", name="Order book", exact=True).click()
                expect(page.get_by_text("Preview only", exact=False)).to_be_visible()
                with page.expect_download() as order:
                    page.get_by_role("button", name="Download app.py").click()
                order.value.save_as(Path(temp) / "orders.py")
                page.get_by_role("button", name="Sales actions", exact=True).click()
                page.locator(".handle").nth(2).drag_to(
                    page.locator(".builder-line").first
                )
                expect(page.locator(".edit-block").first).to_have_text("Add 10")
                with page.expect_download() as actions:
                    page.get_by_role("button", name="Download app.py").click()
                actions.value.save_as(Path(temp) / "actions.py")
                page.get_by_role("button", name="API sales", exact=True).click()
                with page.expect_download() as api:
                    page.get_by_role("button", name="Download app.py").click()
                api.value.save_as(Path(temp) / "api.py")
                page.context.close()
                return
            if file == "api.py":
                refresh = page.get_by_role("button", name="Refresh data")
                for total in (230, 310):
                    refresh.click()
                    expect(
                        page.get_by_text(f"Total: {total}", exact=False)
                    ).to_be_visible()
                page.context.close()
                return
            if file == "actions.py":
                for label, percent in [
                    ("Add 10", 70),
                    ("Full plan", 100),
                    ("Subtract 10", 90),
                    ("Reset plan", 60),
                ]:
                    page.get_by_role("button", name=label, exact=True).click()
                    expect(
                        page.get_by_text(f"Target: {percent}", exact=True)
                    ).to_be_visible()
                page.context.close()
                return
            if file == "insights.py":
                page.set_default_timeout(6000)

                def click_order(name):
                    page.get_by_role("button", name=name, exact=True).click()

                click_order("Add record")
                for label, value in [
                    ("Customer", "Demo"),
                    ("Region", "West"),
                    ("Units", "6"),
                    ("Amount", "40.50"),
                ]:
                    page.get_by_label(label, exact=True).fill(value)
                click_order("Save record")
                expect(page.get_by_role("cell", name="Demo")).to_be_visible()
                charts = page.context.new_page()
                charts.goto(page.url + "insights")
                expect(charts.get_by_text("Total: 40.50", exact=False)).to_be_visible()
                click_order("Edit")
                page.get_by_label("Units", exact=True).fill("9")
                page.get_by_label("Amount", exact=True).fill("72.25")
                click_order("Save record")
                expect(page.get_by_role("cell", name="72.25")).to_be_visible()
                refresh = charts.get_by_role("button", name="Refresh linked charts")
                refresh.click()
                expect(charts.get_by_text("Total: 9", exact=False)).to_be_visible()
                expect(charts.get_by_text("Total: 72.25", exact=False)).to_be_visible()
                click_order("Edit")
                page.get_by_text("Delete record", exact=True).click()
                click_order("Confirm deletion")
                expect(page.get_by_text("0 records", exact=True)).to_be_visible()
                refresh.click()
                expect(
                    charts.get_by_text("Add a record on", exact=False)
                ).to_have_count(2)
                page.context.close()
                return
            if file == "orders.py":

                def click(tab, name):
                    tab.get_by_role("button", name=name, exact=True).click(timeout=5000)

                if not restart:
                    expect(page.get_by_text("0 records", exact=True)).to_be_visible()
                    click(page, "Add record")
                    for label, value in [
                        ("Customer", "Green Finch"),
                        ("Region", "North"),
                        ("Units", "4"),
                        ("Amount", "42.50"),
                        ("Due", "2026-12-20"),
                    ]:
                        page.get_by_label(label, exact=True).fill(value)
                    page.get_by_role("dialog").get_by_text("Paid", exact=True).click()
                    click(page, "Save record")
                    expect(
                        page.get_by_text("Total: 42.50", exact=False)
                    ).to_be_visible()
                    assert (Path(temp) / "orders.sqlite3").exists()
                else:
                    expect(page.get_by_role("cell", name="Green Finch")).to_be_visible()
                    other = page.context.new_page()
                    other.goto(page.url)
                    click(other, "Edit")
                    click(page, "Edit")
                    page.get_by_label("Amount", exact=True).fill("70.25")
                    click(page, "Save record")
                    expect(
                        page.get_by_text("Total: 70.25", exact=False)
                    ).to_be_visible()
                    click(other, "Save record")
                    expect(
                        other.get_by_text("Record changed", exact=False)
                    ).to_be_visible()
                    other.close()
                    click(page, "Edit")
                    page.get_by_text("Delete record", exact=True).click()
                    click(page, "Confirm deletion")
                    expect(page.get_by_text("0 records", exact=True)).to_be_visible()
                    page.reload()
                    expect(page.get_by_text("0 records", exact=True)).to_be_visible()
                page.context.close()
                return
            if file in ("report_app.py", "transferred/app.py"):
                if file == "report_app.py":
                    page.get_by_role("link", name="Team notes").click()
                    page.wait_for_url("**/team")
                page.get_by_label("From", exact=True).fill("2026-02-01")
                page.get_by_label("Through", exact=True).fill("2026-02-07")
                expect(page.get_by_text("Net by Category · $2,430.00")).to_be_visible()
                expect(page.locator(".nk-kpi").last).to_contain_text("$2,430.00")
                with page.expect_download() as csv:
                    page.get_by_role("button", name="Export CSV").click()
                rows = csv.value.path().read_text().splitlines()
                assert len(rows) == 3 and "3150.00" in rows[1] and "720.00" in rows[2]
                page.context.close()
                return
            if file == "built.py":
                expect(page.get_by_role("heading", name="Release planner")).to_have_css(
                    "font-size", "34px"
                )
                expect(page.get_by_role("heading", name="Release planner")).to_have_css(
                    "color", "rgb(36, 67, 183)"
                )
                expect(page.locator(".ok-panel")).to_have_css("border-radius", "24px")
                expect(page.locator(".ok-grid")).to_be_visible()
                expect(
                    page.get_by_role("heading", name="Release planner")
                ).to_be_visible()
                expect(
                    page.locator("svg text").filter(has_text="Feb").first
                ).to_be_visible()
                page.get_by_role("slider").press("ArrowRight")
                expect(page.get_by_text("Progress: 66%", exact=True)).to_be_visible()
                expect(
                    page.locator("svg text").filter(has_text="12.54")
                ).to_be_visible()
                page.get_by_role("button", name="Reset").click()
                expect(page.get_by_text("Progress: 65%", exact=True)).to_be_visible()
                page.locator("input[type=file]").set_input_files(
                    {
                        "name": "test.json",
                        "mimeType": "application/json",
                        "buffer": b'[{"Region":"North","Units":47},{"Region":"North","Units":3}]',
                    }
                )
                expect(
                    page.locator("svg text").filter(has_text="North")
                ).to_be_visible()
                expect(page.get_by_text("Total: 50", exact=False)).to_be_visible()
                page.get_by_role("link", name="Team notes").click()
                page.wait_for_url("**/team")
                page.reload()
                expect(page.get_by_role("heading", name="Team notes")).to_be_visible()
                expect(page.locator('[aria-current="page"]')).to_have_text("Team notes")
                page.get_by_role("link", name="Home", exact=True).click()
                expect(
                    page.get_by_role("heading", name="Release planner")
                ).to_be_visible()
                page.context.close()
                return
            if file == "theme.py":
                expect(page.locator(".ok-panel")).to_have_css("border-radius", "8px")
                expect(page.locator(".ok-panel")).to_have_css(
                    "background-color", "rgb(255, 253, 248)"
                )
                page.get_by_role("button", name="Review next").click(timeout=5000)
                expect(page.get_by_text("Completion: 70%")).to_be_visible()
                page.context.close()
                return
            if command == "gallery":
                page.get_by_role("link", name="dashboard").click(timeout=5000)
                with page.expect_download(timeout=5000) as download:
                    page.get_by_role("button", name="Download app.py").click()
                assert (
                    download.value.path().read_text()
                    == (Path(temp) / "sales/app.py").read_text()
                )
            if file == "sales/app.py" or command == "gallery":
                page.get_by_text("West", exact=True).click(timeout=5000)
                expect(page.get_by_text("Units sold: 69")).to_be_visible()
                page.context.close()
                return
            heading = (
                "Interactive counter"
                if file and Path(file).name == "counter.py"
                else "Hello, Neskit"
            )
            expect(page.get_by_role("heading", name=heading)).to_be_visible()
            if command == "run":
                page.get_by_role("button", name="Increment").click()
                expect(page.get_by_text("Count: 1")).to_be_visible()
            page.context.close()

        check("hello")
        check("run", "demo/app.py")
        check("run", str(Path("examples/counter.py").absolute()))
        check("workspace")
        check("gallery")
        check("run", "sales/app.py")
        check("studio")
        check("run", "built.py")
        check("run", "actions.py")
        check("run", "api.py")
        check("run", "insights.py")
        for restart in (False, True):
            check("run", "orders.py")
        check("run", "report_app.py")
        check("run", "transferred/app.py")
        check("run", "theme.py")
        browser.close()
        print(
            "Wheel CLI served hello and an interactive counter without Node on the server PATH"
        )


if __name__ == "__main__":
    main()
