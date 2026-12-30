import json
import os
import socket
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright
from provider_fixture import FixtureServer


@pytest.fixture
def provider_server():
    with FixtureServer() as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        instance = p.chromium.launch(
            channel=os.getenv("BROWSER_CHANNEL", "chrome"), args=["--disable-gpu"]
        )
        yield instance
        instance.close()


@pytest.fixture
def browser_locale():
    return "en-US"


@pytest.fixture
def page(request, browser, browser_locale):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    script = (
        f"examples/{request.param}.py" if "/" not in request.param else request.param
    )
    env = {**os.environ, "NESKIT_PORT": str(port)}
    if request.param in {"model", "structured", "builder-model"}:
        endpoint = request.getfixturevalue("provider_server")
        env.update(
            NESKIT_BASE_URL=f"http://127.0.0.1:{endpoint.server_port}/v1",
            NESKIT_MODEL="test-model",
            NESKIT_API_KEY="synthetic-test-key",
            NESKIT_USAGE="1",
        )
    if script == "benchmarks/rawcsv.py":
        env["PYTHONPATH"] = str(Path("examples").resolve())
    env.pop("PYTEST_CURRENT_TEST", None)
    argv = (
        ["-m", "neskit", request.param]
        if request.param in ("gallery", "studio")
        else [script]
    )
    if request.param in {"workspace-manager", "builder-model"}:
        tmp_path = request.getfixturevalue("tmp_path")
        argv = ["-m", "neskit", "workspace", "--root", str(tmp_path / "projects")]
    proc = subprocess.Popen([sys.executable, *argv], env=env)
    context = browser.new_context(
        viewport={"width": 1100, "height": 760}, locale=browser_locale
    )
    try:
        deadline = time.monotonic() + 15
        while True:
            assert proc.poll() is None and time.monotonic() < deadline
            try:
                with socket.create_connection(("127.0.0.1", port), 0.1):
                    break
            except OSError:
                time.sleep(0.04)
        tab = context.new_page()
        tab.goto(f"http://127.0.0.1:{port}/")
        yield tab
    finally:
        context.close()
        proc.send_signal(2)
        proc.wait(timeout=8)


def capture(page, name):
    if os.getenv("CAPTURE"):
        page.screenshot(path=Path("docs/screens") / f"{name}.png", full_page=True)


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_dashboard_filters(page):
    page.locator('a[href="/builder"]').click()
    page.get_by_text("Finance dashboard", exact=True).click()
    page.get_by_label("From", exact=True).fill("2026-02-01")
    page.get_by_label("Through", exact=True).fill("2026-02-07")
    expect(page.get_by_text("Net by Category · $2,430.00")).to_be_visible()
    expect(page.locator(".nk-kpi").last).to_contain_text("$2,430.00")
    with page.expect_download() as download:
        page.get_by_role("button", name="Export CSV").click()
    rows = download.value.path().read_text(encoding="utf-8-sig").splitlines()
    assert len(rows) == 3 and "3150.00" in rows[1] and "720.00" in rows[2]
    page.get_by_role("combobox", name="Category").click()
    page.get_by_role("option", name="Rent", exact=True).click()
    expect(page.get_by_text("Net by Category · -$720.00")).to_be_visible()
    page.locator(".nk-report").get_by_label("Search", exact=True).fill("missing")
    expect(page.get_by_text("No matching rows.")).to_be_visible()
    page.get_by_text("Clear filters", exact=True).click()
    expect(page.get_by_text("9 of 9 rows")).to_be_visible()
    page.get_by_text("Import CSV / JSON", exact=True).click()
    page.locator(".nk-report input[type=file]").set_input_files(
        {
            "name": "batch.csv",
            "mimeType": "text/csv",
            "buffer": b"Date,Category,Flow,USD,Note\n"
            + b"2026-02-07,Sales,Income,0.10,Order\n" * 12
            + b"2026-02-08,Rent,Expense,1.00,Lease\n",
        }
    )
    expect(page.get_by_text("13 of 13 rows")).to_be_visible()
    page.locator(".nk-report").get_by_label("Search", exact=True).fill("order")
    expect(page.get_by_text("Net by Category · $1.20")).to_be_visible()
    page.get_by_role("button", name="Next", exact=True).click()
    expect(page.get_by_text("11–12 of 12")).to_be_visible()
    with page.expect_download() as export:
        page.get_by_role("button", name="Export CSV").click()
    assert len(export.value.path().read_text().splitlines()) == 13


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_table_chart(page):
    page.set_default_timeout(6500)
    page.locator('a[href="/builder"]').click()

    def click(label):
        page.get_by_role("button", name=label, exact=True).click()

    click("Clear all")
    click("Data table")
    click("Add block")
    click("Bar chart")
    page.get_by_label("Label", exact=True).fill("Regional sales")
    page.get_by_role("combobox", name="Data source").click()
    page.get_by_role("option", name="1 · Sales").click()
    expect(page.get_by_role("combobox", name="Sum column")).to_be_visible()
    click("Add block")
    preview = page.locator(".builder-preview")
    expect(preview.get_by_text("Upload a CSV or JSON", exact=False)).to_be_visible()
    upload = preview.locator("input[type=file]")
    upload.set_input_files("docs/downloads/regions.csv")
    expect(preview.get_by_text("Sum of Units by Region · Total: 720")).to_be_visible()
    expect(page.get_by_role("dialog")).to_have_count(0)
    page.locator(".handle").last.drag_to(page.locator(".handle").first)
    expect(page.locator(".edit-block").first).to_have_text("Regional sales")
    click("Sales")
    page.get_by_label("Label", exact=True).fill("Orders")
    click("Apply")
    expect(page.locator(".edit-block").last).to_have_text("Orders")
    expect(preview.locator("svg text").filter(has_text="East")).to_be_visible()
    upload.set_input_files(
        {
            "name": "bad.csv",
            "mimeType": "text/csv",
            "buffer": b"Region,Units\nEast,invalid\n",
        }
    )
    expect(preview.get_by_text("Row 1, Units:", exact=False)).to_be_visible()
    expect(preview.get_by_text("Total: 720", exact=False)).to_be_visible()
    with page.expect_download() as downloaded:
        click("Save draft")
    draft = downloaded.value.path().read_bytes()
    assert b"East" not in draft
    click("Load draft")
    page.get_by_label("Paste draft JSON").fill(draft.decode())
    click("Restore draft")
    expect(preview.get_by_text("Upload a CSV or JSON", exact=False)).to_be_visible()
    upload.set_input_files(
        {
            "name": "more.csv",
            "mimeType": "text/csv",
            "buffer": Path("docs/downloads/regions.csv").read_bytes().rstrip()
            + b"\nEast,50\n",
        }
    )
    expect(preview.get_by_text("Total: 770", exact=False)).to_be_visible()
    extra = page.context.new_page()
    extra.goto(page.url)
    expect(extra.locator(".builder-preview")).not_to_contain_text("East")
    extra.close()


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_offline_assistant(page):
    page.set_default_timeout(6000)
    page.locator('a[href="/builder"]').click()
    page.get_by_role("button", name="AI assistant").click()
    dialog = page.get_by_role("dialog")
    brief = dialog.get_by_label("Describe your page")
    brief.fill("План продаж на 75%, 2 колонки")
    dialog.get_by_text("Generate layout").click()
    dialog.get_by_role("button", name="Прибавить 10").click()
    expect(dialog.get_by_text("Цель: 85")).to_be_visible()
    expect(page.locator(".builder-stage")).to_contain_text("Release planner")
    brief.fill("План продаж на 40%")
    expect(dialog.get_by_text("Replace page")).to_be_disabled()
    dialog.get_by_text("Generate layout").click()
    dialog.get_by_text("Replace page").click()
    expect(dialog).to_be_hidden()
    expect(page.locator(".builder-stage")).to_contain_text("Цель: 40")
    page.get_by_role("button", name="Undo", exact=True).click()
    expect(page.locator(".builder-stage")).to_contain_text("Release planner")


@pytest.mark.parametrize("page", ["builder-model"], indirect=True)
def test_model_assistant(page, provider_server):
    page.set_default_timeout(6000)
    page.locator('a[href="/builder"]').click()
    page.get_by_role("button", name="AI assistant").click()
    dialog = page.get_by_role("dialog")
    brief = dialog.get_by_label("Describe your page")
    dialog.get_by_text("Task counter", exact=True).click()
    dialog.get_by_text("Generate layout").click()
    expect(dialog.get_by_text("Completed: 0")).to_be_visible()
    assert not provider_server.payloads
    dialog.get_by_text("Use configured model").click()
    brief.fill("bad target")
    dialog.get_by_text("Generate layout").click()
    expect(dialog.get_by_text("No valid layout received", exact=False)).to_be_visible()
    expect(dialog.get_by_text("Add to page")).to_be_disabled()
    brief.fill("Parcel counter")
    dialog.get_by_text("Generate layout").click()
    expect(dialog.get_by_text("Parcels: 3")).to_be_visible()
    dialog.get_by_text("Add to page").click()
    canvas = page.locator(".builder-stage")
    expect(canvas).to_contain_text("Release planner")
    canvas.get_by_role("button", name="Pack five").click()
    expect(canvas).to_contain_text("Parcels: 8")
    assert len(provider_server.payloads) == 2
    assert "Release planner" not in json.dumps(provider_server.payloads)
    with page.expect_download() as downloaded:
        page.get_by_role("button", name="Download app.py").click()
    source = downloaded.value.path().read_text()
    assert "Parcel counter" not in source and "synthetic-test-key" not in source
    compile(source, "app.py", "exec")


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_studio_pulse(page):
    page.set_default_timeout(6000)
    page.locator('a[href="/builder"]').click()
    page.get_by_role("button", name="Studio pulse").click()
    preview = page.locator(".builder-preview")
    canvas = preview.locator(".nk-poster canvas")
    expect(canvas).to_be_visible()
    canvas.click()
    page.wait_for_function("""() => {
        const c = document.querySelector('.nk-poster canvas');
        const data = c.getContext('2d').getImageData(0,0,c.width,c.height).data;
        return data.some((v,i) => i%4===2 && v>150);
    }""")
    tally = preview.locator(".nk-tally")
    for _ in range(2):
        preview.get_by_role("button", name="Add 10 orders").click()
    expect(tally.get_by_role("status")).to_have_text("Orders: 60")
    expect(tally.locator("strong")).to_have_text("60")
    expect(preview.locator("svg").get_by_text("72", exact=True)).to_be_visible()
    page.emulate_media(reduced_motion="reduce")
    preview.get_by_role("button", name="Reset orders").click()
    expect(tally.locator("strong")).to_have_text("40")
    page.set_viewport_size({"width": 375, "height": 812})
    page.wait_for_function("document.documentElement.scrollWidth <= innerWidth")
    with page.expect_download() as downloaded:
        page.get_by_role("button", name="Download app.py").click()
    source = downloaded.value.path().read_text()
    assert "nk.pixel_banner(" in source and "nk.animated_metric(" in source
    compile(source, "app.py", "exec")


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_api_builder(page):
    page.set_default_timeout(6000)
    page.locator('a[href="/builder"]').click()
    page.get_by_role("button", name="API sales", exact=True).click()
    preview = page.locator(".builder-preview")
    refresh = preview.get_by_role("button", name="Refresh data")
    expect(preview.get_by_text("Ready to refresh.")).to_be_visible()
    refresh.click()
    expect(preview).to_contain_text("Total: 230")
    page.locator(".handle").last.drag_to(page.locator(".builder-line").first)
    expect(page.locator(".edit-block").first).to_have_text("Units by region")
    expect(preview).to_contain_text("Total: 230")
    refresh.click()
    expect(preview).to_contain_text("Total: 310")
    page.locator(".edit-block").last.click()
    page.get_by_label("Source name", exact=True).fill("MISSING_TEST_FEED")
    page.get_by_label("Array path", exact=True).fill("data.items")
    page.get_by_role("button", name="Apply", exact=True).click()
    expect(preview).not_to_contain_text("Total: 310")
    refresh.click()
    expect(preview).to_contain_text("NESKIT_API_MISSING_TEST_FEED_URL")
    with page.expect_download() as downloaded:
        page.get_by_role("button", name="Save draft").click()
    raw = downloaded.value.path().read_text()
    assert "North" not in raw
    assert json.loads(raw)["blocks"][1]["api"] == {
        "name": "MISSING_TEST_FEED",
        "path": "data.items",
    }


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_my_themes(page):
    root = page.url
    page.set_default_timeout(8000)
    page.goto(root + "builder?example=workshop")
    dialog = page.get_by_role("dialog")
    preview = page.locator(".builder-preview")
    tiles = dialog.locator(".theme-tile")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    click("Design theme")
    dialog.get_by_label("Surface", exact=True).fill("#ffeddd")
    click("Apply theme")
    expect(dialog).to_be_hidden()
    click("My themes")
    dialog.get_by_label("Theme name").fill("Clay")
    click("Save current theme")
    expect(tiles).to_have_count(1)
    with page.expect_download() as downloaded:
        click("Download theme")
    file = downloaded.value
    raw = file.path().read_bytes()
    assert json.loads(raw)["surface"] == "#ffeddd"
    page.goto(root + "builder?example=blank")
    page.set_viewport_size({"width": 375, "height": 812})
    click("My themes")
    expect(tiles).to_contain_text("Clay")
    dialog.get_by_text("Import theme JSON", exact=True).click()
    upload = dialog.locator(".theme-upload input[type=file]")
    upload.set_input_files(
        {"name": "bad.json", "mimeType": "application/json", "buffer": b'{"blocks":[]}'}
    )
    expect(dialog.get_by_role("alert")).to_contain_text("4 KiB")
    upload.set_input_files(
        {"name": file.suggested_filename, "mimeType": "application/json", "buffer": raw}
    )
    imported = dialog.get_by_label("Import as", exact=True)
    expect(imported).to_have_value("Clay")
    click("Add to library")
    expect(dialog.get_by_role("alert")).to_contain_text("already in use")
    imported.fill("Sand")
    click("Add to library")
    expect(tiles).to_have_count(2)
    dialog.get_by_label("Search themes").fill("SAND")
    expect(dialog.locator(".theme-tile:visible")).to_have_count(1)
    assert dialog.locator(".theme-library").evaluate(
        "el=>el.scrollWidth<=el.clientWidth"
    )
    click("Apply theme")
    expect(dialog).to_be_hidden()
    expect(preview).to_have_css("background-color", "rgb(255, 237, 221)")
    click("My themes")
    tiles.filter(has_text="Sand").get_by_role("button", name="Remove theme").click()
    expect(tiles).to_have_count(1)
    click("Close")
    expect(dialog).to_be_hidden()
    expect(preview).to_have_css("background-color", "rgb(255, 237, 221)")
    click("Undo")
    expect(preview).to_have_css("background-color", "rgb(255, 255, 255)")


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_builder_theme_designer(page):
    page.set_default_timeout(8000)
    page.emulate_media(reduced_motion="reduce")
    page.goto(page.url + "builder?example=workshop")
    preview = page.locator(".builder-preview")
    dialog = page.get_by_role("dialog")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    preview.get_by_role("slider").first.press("ArrowRight")
    expect(preview).to_contain_text("Clay portions: 27")
    click("Design theme")
    dialog.get_by_label("Surface", exact=True).fill("#efe8df")
    expect(preview).to_have_css("background-color", "rgb(239, 232, 223)")
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    expect(preview).to_have_css("background-color", "rgb(255, 255, 255)")
    click("Design theme")
    accent = dialog.get_by_label("Accent", exact=True)
    accent.fill("oops")
    expect(dialog.get_by_role("button", name="Apply theme")).to_be_disabled()
    accent.fill("#ffffff")
    expect(dialog).to_contain_text("Below 4.5:1")
    accent.fill("#164832")
    dialog.get_by_label("Radius", exact=True).fill("9")
    dialog.get_by_label("Gap", exact=True).fill("12")
    dialog.get_by_role("combobox", name="Font").click()
    page.get_by_role("option", name="Serif", exact=True).click()
    expect(preview).to_have_css("border-radius", "9px")
    expect(preview).to_have_css("gap", "12px")
    expect(preview).to_have_css("font-family", "Georgia, serif")
    click("Apply theme")
    expect(dialog).to_be_hidden()
    expect(preview).to_contain_text("Clay portions: 27")
    click("Undo")
    expect(preview).to_have_css("border-radius", "20px")
    click("Redo")
    expect(preview).to_have_css("border-radius", "9px")
    with page.expect_download() as downloaded:
        click("Save draft")
    assert (
        json.loads(downloaded.value.path().read_bytes())["custom_theme"]["primary"]
        == "#164832"
    )
    with page.expect_download() as source:
        click("Download app.py")
    assert "primary='#164832'" in source.value.path().read_text()
    page.set_viewport_size({"width": 375, "height": 812})
    click("Edit custom theme")
    expect(dialog.get_by_label("Accent", exact=True)).to_have_value("#164832")
    assert dialog.locator(".theme-designer").evaluate(
        "el => el.scrollWidth <= el.clientWidth"
    )
    click("Reset to preset")
    click("Apply theme")
    expect(dialog).to_be_hidden()
    expect(preview).to_have_css("border-radius", "20px")


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_field_event_editor(page):
    page.set_default_timeout(8000)
    page.goto(page.url + "builder?example=blank")
    dialog = page.get_by_role("dialog")
    preview = page.locator(".builder-preview")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def watch(option):
        dialog.get_by_role("combobox", name="Also run on change").click()
        page.get_by_role("option", name=option, exact=True).click()
        expect(page.get_by_role("option")).to_have_count(0)

    for kind in ("Checkbox", "Counter"):
        click(kind)
        click("Add block")
        expect(dialog).to_be_hidden()
    click("Action button")
    dialog.get_by_label("Label", exact=True).fill("Track")
    watch("2 · Reviews")
    click("Add block")
    expect(dialog).to_contain_text("Field changes cannot trigger a loop.")
    watch("1 · Ready for review")
    click("Add block")
    expect(dialog).to_be_hidden()
    expect(preview).to_contain_text("Reviews: 0")
    check = preview.get_by_text("Ready for review", exact=True)
    check.click()
    expect(preview).to_contain_text("Reviews: 10")
    check.click()
    expect(preview).to_contain_text("Reviews: 20")
    preview.get_by_role("button", name="Track").click()
    expect(preview).to_contain_text("Reviews: 30")
    page.locator(".builder-line").last.locator(".edit-block").click()
    expect(dialog).to_contain_text("1 · Ready for review")
    watch("Click only")
    click("Apply")
    expect(dialog).to_be_hidden()
    check.click()
    preview.get_by_role("button", name="Track").click()
    expect(preview).to_contain_text("Reviews: 10")
    with page.expect_download() as downloaded:
        click("Save draft")
    assert (
        "change_uid"
        not in json.loads(downloaded.value.path().read_bytes())["blocks"][-1]
    )


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_compound_button(page):
    page.set_default_timeout(8000)
    page.set_viewport_size({"width": 375, "height": 812})
    page.goto(page.url + "builder?example=blank")
    dialog = page.get_by_role("dialog")
    preview = page.locator(".builder-preview")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def choose(label, option):
        dialog.get_by_role("combobox", name=label, exact=True).click()
        page.get_by_role("option", name=option, exact=True).click()
        expect(page.get_by_role("option")).to_have_count(0)

    for kind in ("Slider", "Counter", "Text input"):
        click(kind)
        click("Add block")
        expect(dialog).to_be_hidden()
    click("Action button")
    dialog.get_by_label("Label", exact=True).fill("Check")
    choose("If", "1 · Capacity — compare")
    choose("Comparison", ">=")
    choose("Compare with", "2 · Reviews")
    click("Add condition")
    choose("Condition", "3 · Owner — filled")
    dialog.get_by_label("Else message").fill("Not ready")
    assert dialog.locator(".ok-card").evaluate("el => el.scrollWidth <= el.clientWidth")
    click("Add block")
    expect(dialog).to_be_hidden()
    run = preview.get_by_role("button", name="Check", exact=True)
    run.click()
    expect(page.get_by_text("Not ready", exact=True)).to_be_visible()
    expect(preview).to_contain_text("Capacity: 50")
    preview.get_by_role("textbox").fill("Alex")
    run.click()
    expect(preview).to_contain_text("Capacity: 60")
    page.locator(".builder-line").last.locator(".edit-block").click()
    expect(dialog.locator(".condition-row").first).to_contain_text("2 · Reviews")
    choose("Combine conditions", "OR")
    choose("Compare with", "Constant")
    dialog.get_by_role("textbox", name="Comparison value").fill("50")
    for _ in range(2):
        click("Add condition")
    expect(dialog.get_by_role("button", name="Add condition")).to_be_disabled()
    for _ in range(2):
        dialog.get_by_role("button", name="Remove condition").last.click()
    click("Apply")
    expect(dialog).to_be_hidden()
    preview.get_by_role("textbox").fill("")
    run.click()
    expect(preview).to_contain_text("Capacity: 60")
    with page.expect_download() as downloaded:
        click("Download app.py")
    code = downloaded.value.path().read_text()
    assert "if value_1.get() >= 50 or input_3.get().strip():" in code


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_button_branches(page):
    page.set_default_timeout(8000)
    page.goto(page.url + "builder?example=blank")
    dialog = page.get_by_role("dialog")
    preview = page.locator(".builder-preview")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    for kind in ("Text input", "Counter"):
        click(kind)
        click("Add block")
        expect(dialog).to_be_hidden()
    click("Action button")
    dialog.get_by_label("Label", exact=True).fill("Check name")
    dialog.get_by_role("combobox", name="If", exact=True).click()
    page.get_by_role("option", name="1 · Owner — filled").click()
    click("Add else step")
    dialog.get_by_label("Step amount").fill("2")
    dialog.get_by_label("Else message").fill("Enter a name")
    click("Add block")
    expect(dialog).to_be_hidden()
    owner = preview.get_by_role("textbox")
    owner.fill("   ")
    preview.get_by_role("button", name="Check name").click()
    expect(preview).to_contain_text("Reviews: 2")
    expect(page.get_by_text("Enter a name", exact=True)).to_be_visible()
    owner.fill("Alex")
    preview.get_by_role("button", name="Check name").click()
    expect(preview).to_contain_text("Reviews: 12")
    page.locator(".builder-line").last.locator(".edit-block").click()
    expect(dialog.get_by_label("Else message")).to_have_value("Enter a name")
    dialog.get_by_role("combobox", name="If", exact=True).click()
    page.get_by_role("option", name="Always", exact=True).click()
    expect(dialog.locator(".event-else")).to_be_hidden()
    click("Apply")
    expect(dialog).to_be_hidden()
    with page.expect_download() as downloaded:
        click("Save draft")
    button = json.loads(downloaded.value.path().read_bytes())["blocks"][-1]
    assert not {"guard", "else_steps", "else_message"}.intersection(button)


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_oversized_form_keeps_edits(page):
    from neskit.builder import Block, Draft, serialize
    from neskit.forms import Field, FormSpec

    fields = tuple(Field(str(i), hint="ю" * 120, default="д" * 160) for i in range(8))
    blocks = [
        Block("form", str(i), form_spec=FormSpec(fields, "OK", "Done"))
        for i in range(5)
    ]
    last = tuple(Field(str(i), hint="ю" * 120, default="д" * 100) for i in range(8))
    blocks.append(Block("form", "Last", form_spec=FormSpec(last, "OK", "Done")))
    raw = serialize(Draft(tuple(blocks)))
    assert 32500 < len(raw.encode()) <= 32768
    page.goto(page.url + "builder?example=blank")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    click("Load draft")
    page.get_by_label("Paste draft JSON").fill(raw)
    click("Restore draft")
    expect(page.get_by_role("heading", name="Last", exact=True)).to_be_visible()
    page.locator(".builder-line").last.locator(".edit-block").click()
    success = page.get_by_label("Success message")
    success.fill("я" * 160)
    click("Apply")
    expect(page.get_by_text("Draft exceeds 32 KiB", exact=True)).to_be_visible()
    expect(success).to_have_value("я" * 160)
    success.fill("OK")
    click("Apply")
    expect(page.get_by_role("dialog")).to_be_hidden()


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_form_table_mapping(page):
    page.set_default_timeout(8000)
    page.goto(page.url + "builder?example=blank")
    dialog = page.get_by_role("dialog")
    rows = dialog.locator(".form-field")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    click("SQLite table")
    click("Add block")
    expect(dialog).to_be_hidden()
    click("Form")
    expect(dialog.get_by_role("combobox", name="Table column")).to_have_count(0)
    rows.first.get_by_label("Field label").fill("Units")
    dialog.get_by_role("combobox", name="Save to table").click()
    page.get_by_role("option", name="1 · Orders").click()
    expect(rows.first).to_contain_text("Units ·")
    click("Add block")
    expect(dialog).to_contain_text("Map each table column exactly once.")
    for i, name in enumerate(("Client", "Area"), 2):
        click("Add field")
        expect(rows).to_have_count(i)
        rows.last.get_by_label("Field label").fill(name)
    rows.first.get_by_role("button", name="Move field down").click()
    expect(rows.nth(1)).to_contain_text("Units ·")
    dialog.get_by_label("Button text").fill("Save order")
    click("Add block")
    expect(dialog).to_be_hidden()
    preview = page.locator(".builder-preview")
    units = preview.get_by_label("Units", exact=True)
    client = preview.get_by_label("Client", exact=True)
    client.fill("Demo")
    preview.get_by_label("Area", exact=True).fill("North")
    units.fill("1.5")
    click("Save order")
    expect(preview).to_contain_text("Enter a whole number")
    expect(units).to_be_focused()
    expect(client).to_have_value("Demo")
    units.fill("3")
    units.press("Enter")
    expect(preview.get_by_role("cell", name="Demo", exact=True)).to_be_visible()
    expect(client).to_have_value("")
    expect(units).to_have_value("")
    save = preview.get_by_role("button", name="Save order")
    expect(save).to_be_disabled()
    client.fill("Next")
    expect(save).to_be_enabled()
    expect(preview.get_by_role("cell", name="Demo", exact=True)).to_have_count(1)


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_form_kind_defaults(page):
    page.set_default_timeout(10000)
    page.goto(page.url + "builder?example=blank")
    dialog = page.get_by_role("dialog")
    rows = dialog.locator(".form-field")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def choose(name):
        rows.last.get_by_role("combobox", name="Field type").click()
        page.get_by_role("option", name=name, exact=True).click()
        expect(page.get_by_role("option")).to_have_count(0)

    click("Form")
    rows.last.get_by_label("Min length").fill("99")
    choose("Select")
    expect(rows.last.get_by_label("Min length")).to_be_hidden()
    rows.last.get_by_label("Options (one per line)").fill(" A \nB")
    rows.last.get_by_role("combobox", name="Default value").click()
    page.get_by_role("option", name="B", exact=True).click()
    expect(page.get_by_role("option")).to_have_count(0)
    kinds = ("Checkbox", "Switch", "Date", "Multiline text")
    for n, kind in enumerate(kinds, 2):
        click("Add field")
        expect(rows).to_have_count(n)
        choose(kind)
        if kind == "Checkbox":
            rows.last.get_by_role("checkbox", name="Default value").click()
        elif kind in ("Date", "Multiline text"):
            value = "2028-02-29" if kind == "Date" else "a\nb"
            rows.last.locator(
                "input[type=date]" if kind == "Date" else "textarea"
            ).fill(value)
    rows.last.get_by_role("button", name="Move field up").click()
    click("Add block")
    expect(dialog).to_be_hidden()
    with page.expect_download() as downloaded:
        click("Save draft")
    draft = json.loads(downloaded.value.path().read_text(encoding="utf-8"))
    fields = draft["blocks"][-1]["form_spec"]["fields"]
    assert fields[0]["options"] == ["A", "B"]
    assert [f["default"] for f in fields] == [
        "B",
        "true",
        "false",
        "a\nb",
        "2028-02-29",
    ]


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_form_conditions_follow_rows(page):
    page.set_default_timeout(10000)
    page.goto(page.url + "builder?example=blank")
    dialog = page.get_by_role("dialog")
    rows = dialog.locator(".form-field")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def choose(row, name, value):
        row.get_by_role("combobox", name=name, exact=True).click()
        page.get_by_role("option", name=value, exact=True).click()
        expect(page.get_by_role("option")).to_have_count(0)

    click("Form")
    expect(rows.first.get_by_role("combobox", name="Show if")).to_have_count(0)
    click("Add field")
    expect(rows).to_have_count(2)
    rows.last.get_by_label("Field label").fill("Plan")
    choose(rows.last, "Field type", "Select")
    rows.last.get_by_label("Options (one per line)").fill("Free\nPro:Plus")
    click("Add field")
    expect(rows).to_have_count(3)
    rows.last.get_by_role("checkbox", name="Required", exact=True).click()
    choose(rows.last, "Show if", "2 · Plan = Pro:Plus")
    choose(rows.last, "Require if", "2 · Plan = Pro:Plus")
    expect(rows.nth(1).get_by_role("button", name="Remove field")).to_be_disabled()
    expect(rows.nth(1).get_by_role("button", name="Move field down")).to_be_disabled()
    expect(rows.last.get_by_role("button", name="Move field up")).to_be_disabled()
    rows.nth(1).get_by_role("button", name="Move field up").click()
    expect(rows.last).to_contain_text("1 · Plan = Pro:Plus")
    click("Add block")
    expect(dialog).to_be_hidden()
    with page.expect_download() as downloaded:
        click("Save draft")
    draft = json.loads(downloaded.value.path().read_bytes())
    field = draft["blocks"][-1]["form_spec"]["fields"][-1]
    assert field["visible_when"] == [1, "Pro:Plus"]
    assert field["required_when"] == [1, "Pro:Plus"]
    preview = page.locator(".builder-preview")
    follow = preview.get_by_label("Field 3", exact=True)
    expect(follow).to_be_hidden()
    choose(preview, "Plan", "Pro:Plus")
    preview.get_by_label("Name", exact=True).fill("Demo")
    click("Submit")
    expect(follow).to_be_focused()
    follow.fill("kept")
    choose(preview, "Plan", "Free")
    expect(follow).to_be_hidden()
    click("Submit")
    expect(page.get_by_text("Form validated", exact=True)).to_be_visible()
    choose(preview, "Plan", "Pro:Plus")
    expect(follow).to_have_value("kept")
    page.locator(".builder-line").last.locator(".edit-block").click()
    expect(rows.last).to_contain_text("1 · Plan = Pro:Plus")
    expect(rows.first.get_by_role("button", name="Remove field")).to_be_disabled()
    rows.first.get_by_label("Options (one per line)").fill("Free\nBasic")
    click("Apply")
    expect(dialog).to_contain_text("Invalid condition")


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_form_editor(page):
    page.set_default_timeout(8000)
    page.set_viewport_size({"width": 375, "height": 812})
    page.goto(page.url + "builder?example=blank")
    dialog = page.get_by_role("dialog")
    rows = dialog.locator(".form-field")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    click("Form")
    dialog.get_by_label("Label", exact=True).fill("Contact")
    expect(rows).to_have_count(1)
    expect(rows.first.get_by_role("button", name="Remove field")).to_be_disabled()
    rows.first.get_by_label("Hint").fill("Your name")
    rows.first.get_by_label("Min length").fill("2")
    click("Add field")
    expect(rows).to_have_count(2)
    rows.last.get_by_label("Field label").fill("Contact email")
    rows.last.get_by_role("combobox", name="Field type").click()
    page.get_by_role("option", name="Email", exact=True).click()
    rows.last.get_by_role("button", name="Move field up").click()
    expect(rows.first.get_by_label("Field label")).to_have_value("Contact email")
    expect(rows.last.get_by_label("Hint")).to_have_value("Your name")
    for n in range(3, 9):
        click("Add field")
        expect(rows).to_have_count(n)
    expect(rows).to_have_count(8)
    expect(dialog.get_by_role("button", name="Add field")).to_be_disabled()
    for n in range(7, 1, -1):
        rows.last.get_by_role("button", name="Remove field").click()
        expect(rows).to_have_count(n)
    expect(rows).to_have_count(2)
    assert dialog.locator(".ok-card").evaluate("el => el.scrollWidth <= el.clientWidth")
    dialog.get_by_label("Button text").fill("Check contact")
    dialog.get_by_label("Success message").fill("Contact checked")
    rows.first.get_by_label("Default value").fill("bad")
    click("Add block")
    expect(dialog).to_contain_text("Invalid field default")
    rows.first.get_by_label("Default value").fill("")
    click("Add block")
    expect(dialog).to_be_hidden()
    preview = page.locator(".builder-preview")
    preview.get_by_label("Contact email").fill("invalid")
    preview.get_by_role("button", name="Check contact").click()
    expect(preview).to_contain_text("Contact email: Invalid email")
    expect(preview.get_by_label("Contact email")).to_be_focused()
    preview.get_by_label("Contact email").fill("sample@example.test")
    preview.get_by_label("Name", exact=True).fill("Ada")
    preview.get_by_label("Name", exact=True).press("Enter")
    expect(page.get_by_text("Contact checked", exact=True)).to_be_visible()
    with page.expect_download() as downloaded:
        click("Save draft")
    raw = downloaded.value.path().read_text(encoding="utf-8")
    assert "sample@example.test" not in raw
    fields = json.loads(raw)["blocks"][-1]["form_spec"]["fields"]
    assert fields[0]["kind"] == "email"
    assert fields[1]["min_length"] == 2
    assert fields[1]["hint"] == "Your name"
    page.locator(".builder-line").last.locator(".edit-block").click()
    expect(rows.first.get_by_label("Field label")).to_have_value("Contact email")
    expect(rows.last.get_by_label("Hint")).to_have_value("Your name")
    rows.first.get_by_role("button", name="Move field down").click()
    expect(rows.first.get_by_label("Field label")).to_have_value("Name")
    click("Apply")
    expect(dialog).to_be_hidden()


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_event_editor_order(page):
    page.set_default_timeout(8000)
    page.set_viewport_size({"width": 375, "height": 812})
    page.goto(page.url + "builder?example=blank")
    dialog = page.get_by_role("dialog")
    flow = dialog.locator(".event-flow:visible")
    steps = dialog.locator(".event-step")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    click("Counter")
    click("Add block")
    expect(dialog).to_be_hidden()
    click("Action button")
    page.get_by_label("Label", exact=True).fill("Run sequence")
    click("Add step")
    page.get_by_label("Step amount").fill("3")
    click("Duplicate step")
    expect(steps.nth(1).get_by_label("Step amount")).to_have_value("3")
    steps.nth(1).get_by_role("combobox", name="Next action").click()
    page.get_by_role("option", name="Set value", exact=True).click()
    steps.nth(1).get_by_label("Step amount").fill("5")
    expect(flow).to_contain_text("3. Set value 5")
    steps.nth(1).get_by_role("button", name="Move step up").click()
    expect(flow).to_contain_text("2. Set value 5")
    expect(flow).to_contain_text("3. Add 3")
    expect(steps.first.get_by_role("button", name="Move step up")).to_be_disabled()
    for _ in range(2):
        steps.first.get_by_role("button", name="Duplicate step").click()
    expect(page.get_by_role("button", name="Add step")).to_be_disabled()
    expect(steps.last.get_by_role("button", name="Duplicate step")).to_be_disabled()
    for remaining in (3, 2):
        steps.first.get_by_role("button", name="Remove step").click()
        expect(steps).to_have_count(remaining)
        expect(page.get_by_role("button", name="Add step")).to_be_enabled()
    expect(flow).to_contain_text("3. Add 3")
    assert dialog.locator(".ok-card").evaluate("el => el.scrollWidth <= el.clientWidth")
    click("Add block")
    preview = page.locator(".builder-preview")
    preview.get_by_role("button", name="Run sequence").click()
    expect(preview).to_contain_text("Reviews: 8")
    page.locator(".builder-line").last.locator(".edit-block").click()
    expect(flow).to_contain_text("2. Set value 5")
    steps.first.get_by_role("button", name="Move step down").click()
    expect(flow).to_contain_text("3. Set value 5")
    click("Apply")
    expect(dialog).to_be_hidden()
    preview.get_by_role("button", name="Run sequence").click()
    expect(preview).to_contain_text("Reviews: 5")


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_action_sequence(page):
    page.set_default_timeout(8000)
    page.goto(page.url + "builder?example=blank")
    preview = page.locator(".builder-preview")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def choose(label, value):
        page.get_by_role("combobox", name=label, exact=True).click()
        page.get_by_role("option", name=value, exact=True).click()
        expect(page.get_by_role("option")).to_have_count(0)

    for kind in ("Slider", "Counter"):
        click(kind)
        click("Add block")
        expect(page.get_by_role("dialog")).to_be_hidden()
    click("Action button")
    page.get_by_label("Label", exact=True).fill("Prepare")
    click("Add step")
    choose("Step target", "2 · Reviews")
    page.get_by_label("Step amount").fill("3")
    page.get_by_label("Message after actions").fill("Ready now")
    click("Add block")
    preview.get_by_role("button", name="Prepare").click()
    expect(preview).to_contain_text("Capacity: 60")
    expect(preview).to_contain_text("Reviews: 3")
    expect(page.get_by_text("Ready now", exact=True)).to_be_visible()
    page.locator(".builder-line").last.locator(".edit-block").click()
    expect(page.get_by_label("Step amount")).to_have_value("3")
    click("Remove step")
    click("Apply")
    expect(page.get_by_role("dialog")).to_be_hidden()
    preview.get_by_role("button", name="Prepare").click()
    expect(preview).to_contain_text("Capacity: 60")
    expect(preview).to_contain_text("Reviews: 0")


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_builder_actions(page):
    page.set_default_timeout(6000)
    page.locator('a[href="/builder"]').click()
    preview = page.locator(".builder-preview")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    click("Sales actions")
    for label, percent in [
        ("Add 10", 70),
        ("Full plan", 100),
        ("Add 10", 100),
        ("Subtract 10", 90),
        ("Reset plan", 60),
    ]:
        preview.get_by_role("button", name=label, exact=True).click()
        expect(preview.get_by_text(f"Target: {percent}", exact=True)).to_be_visible()
        expect(
            preview.locator("svg text").filter(has_text=str(percent * 2)).first
        ).to_be_visible()

    click("Action button")
    page.get_by_label("Label", exact=True).fill("Half plan")
    page.get_by_role("combobox", name="On click").click()
    page.get_by_role("option", name="Set value").click()
    page.get_by_label("Amount", exact=True).fill("101")
    click("Add block")
    expect(page.get_by_text("Set a percentage from 0 to 100")).to_be_visible()
    page.get_by_label("Amount", exact=True).fill("50")
    click("Add block")
    expect(page.get_by_role("dialog")).to_be_hidden()
    expect(page.locator(".builder-line").last).to_contain_text("Half plan")
    page.locator(".handle").last.drag_to(page.locator(".builder-line").first)
    expect(page.locator(".builder-line").first).to_contain_text("Half plan")
    preview.get_by_role("button", name="Half plan").click()
    expect(preview.get_by_text("Target: 50")).to_be_visible()
    with page.expect_download() as downloaded:
        click("Save draft")
    blocks = json.loads(downloaded.value.path().read_bytes())["blocks"]
    assert blocks[0]["source"] == blocks[2]["uid"]
    assert blocks[2]["value"] == "60"


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_builder_connections(page):
    page.set_default_timeout(6000)
    page.locator('a[href="/builder"]').click()

    def choose(label, option):
        page.get_by_role("combobox", name=label).click()
        page.get_by_role("option", name=option, exact=True).click()

    choose("Columns", "2")
    choose("Theme", "Ocean")
    page.get_by_role("button", name="Bar chart").click()
    choose("Scale by", "4 · Capacity")
    page.get_by_role("button", name="Add block").click()
    preview = page.locator(".builder-preview")
    expect(preview.locator("svg text").filter(has_text="12.35")).to_be_visible()
    page.locator(".handle").last.drag_to(page.locator(".builder-line").first)
    expect(page.locator(".edit-block").first).to_have_text("Tasks by month")
    page.get_by_role("slider").press("ArrowRight")
    expect(preview.locator("svg text").filter(has_text="12.54")).to_be_visible()
    page.get_by_role("button", name="Data table").click()
    page.get_by_role("button", name="Add block").click()
    preview.locator('input[type="file"]').set_input_files(
        {
            "name": "demo.csv",
            "mimeType": "text/csv",
            "buffer": b"Region,Units\nNorth,47\n",
        }
    )
    expect(preview.get_by_text("North", exact=True)).to_be_visible()
    with page.expect_download() as downloaded:
        page.get_by_role("button", name="Save draft").click()
    data = json.loads(downloaded.value.path().read_bytes())
    assert data["theme"] == "Ocean" and data["columns"] == 2
    assert data["blocks"][0]["source"] == data["blocks"][4]["uid"]
    assert "North" not in str(data)
    page.set_viewport_size({"width": 375, "height": 812})
    page.wait_for_function("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_data_manager_remote_fields(page):
    page.goto(page.url + "builder?example=client-orders")
    manager = page.locator(".data-manager")
    page.get_by_role("button", name="Data manager", exact=True).click()
    cards = manager.locator(".data-table-card")
    expect(cards).to_have_count(2)
    expect(cards.last).to_contain_text("Linked to: Clients / Customer")
    cards.last.get_by_role("button", name="Edit fields").click()
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_label("Field name").first).to_have_value("Product")
    dialog.get_by_label("Field name").first.fill("Material")
    dialog.get_by_role("button", name="Apply", exact=True).click()
    expect(page.locator(".builder-preview")).to_contain_text("Material")


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
@pytest.mark.parametrize("browser_locale", ["en-US", "ru-RU"])
def test_data_relationships(page, browser_locale, tmp_path):
    ru = browser_locale == "ru-RU"
    page.set_default_timeout(10000)
    page.goto(page.url + "builder?example=client-orders")
    manager = page.locator(".data-manager")
    edge = manager.locator(".data-edge")
    title = "Связи таблиц" if ru else "Relationships"
    field = "Поле подписи" if ru else "Parent display field"
    region = "Регион" if ru else "Region"

    def open_map():
        page.get_by_role(
            "button", name="Менеджер данных" if ru else "Data manager", exact=True
        ).click()
        expect(edge).to_be_hidden()
        manager.get_by_text(title, exact=True).click()
        expect(edge).to_have_count(1)
        expect(edge).to_be_visible()

    open_map()
    expect(edge).to_contain_text("Клиенты / Клиент" if ru else "Clients / Customer")
    expect(edge).to_contain_text("Заказы /" if ru else "Orders /")
    expect(edge).to_contain_text(f"{field}: {'Имя' if ru else 'Name'}")
    page.set_viewport_size({"width": 375, "height": 812})
    assert manager.evaluate("el => el.scrollWidth <= el.clientWidth")
    assert edge.evaluate("el => el.scrollWidth <= el.clientWidth")
    edge.get_by_role(
        "button", name="Настроить связь" if ru else "Edit relationship"
    ).click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("combobox", name=field).click()
    page.get_by_role("option", name=region, exact=True).click()
    dialog.get_by_role(
        "button", name="Применить" if ru else "Apply", exact=True
    ).click()
    expect(dialog).to_be_hidden()
    open_map()
    expect(edge).to_contain_text(f"{field}: {region}")
    assert not list((tmp_path / "projects").rglob("*.sqlite3"))


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_catalog_relationship(page):
    page.goto(page.url + "builder?example=order-cart&lang=en")
    page.get_by_role("button", name="Data manager", exact=True).click()
    manager = page.locator(".data-manager")
    manager.get_by_text("Relationships", exact=True).click()
    edge = manager.locator(".data-edge")
    expect(edge).to_have_count(1)
    expect(edge.locator(".data-target")).to_have_count(2)
    expect(edge).to_contain_text("Parent:")
    expect(edge).to_contain_text("Catalog:")


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_import_records(page):
    page.set_default_timeout(10000)
    page.goto(page.url + "builder?example=blank")
    manager = page.locator(".data-manager")
    dialog = page.locator(".record-import")

    def click(name, scope=page):
        scope.get_by_role("button", name=name, exact=True).click()

    click("SQLite table")
    click("Add block")
    click("Create project")
    page.get_by_label("Project name").fill("ImportDemo")
    click("Save project")
    page.wait_for_url("**/#projects", wait_until="domcontentloaded", timeout=15000)
    click("Edit project")
    page.wait_for_url("**/builder?project=ImportDemo", wait_until="domcontentloaded")
    click("Data manager")
    click("Open records", manager)
    expect(manager).to_contain_text("0 records")
    page.set_viewport_size({"width": 375, "height": 812})
    click("Import CSV / Excel", manager)
    dialog.locator("input[type=file]").set_input_files(
        {
            "name": "file.csv",
            "mimeType": "text/csv",
            "buffer": b"Customer,Region,Units,Count\nDemo One,West,1,3\nDemo Two,East,wrong,4",
        }
    )
    expect(dialog).to_contain_text("Row 3")
    submit = dialog.get_by_role("button", name="Append records")
    expect(submit).to_be_disabled()
    dialog.get_by_role("combobox", name="Units", exact=False).click()
    page.get_by_role("option", name="Count", exact=True).click()
    expect(dialog.locator(".import-sample")).to_contain_text("Demo Two")
    expect(manager).to_contain_text("0 records")
    assert dialog.evaluate("el=>el.scrollWidth<=el.clientWidth")
    submit.click()
    expect(dialog).to_be_hidden()
    expect(manager).to_contain_text("2 records")
    expect(manager.get_by_role("cell", name="4", exact=True)).to_be_visible()
    expect(page.locator(".builder-preview")).to_contain_text("0 records")

    def choose(label, option):
        dialog.get_by_role("combobox", name=label).click()
        page.get_by_role("option", name=option, exact=True).click()

    def upload(rows):
        click("Import CSV / Excel", manager)
        dialog.locator("input[type=file]").set_input_files(
            {
                "name": "matches.csv",
                "mimeType": "text/csv",
                "buffer": b"Customer,Region,Units\n" + rows,
            }
        )
        expect(dialog).to_contain_text("Rows to append")

    upload(b"Demo One,West,9\nDemo Two,East,4\nDemo Three,West,7\n")
    apply = dialog.get_by_role("button", name="Apply changes", exact=True)
    sample = dialog.locator(".import-sample")
    choose("Duplicates", "Skip matches")
    expect(apply).to_be_disabled()
    choose("Key field", "Region")
    expect(dialog).to_contain_text("Row 4 · Region: Duplicate key in the file.")
    expect(apply).to_be_disabled()
    choose("Key field", "Customer")
    expect(dialog).to_contain_text("Skip: 2")
    expect(sample).to_contain_text("Skip")
    choose("Duplicates", "Update matches")
    expect(dialog).to_contain_text("Insert: 1 · Skip: 0 · Update: 1 · Unchanged: 1")
    expect(sample).to_contain_text("Before: 3")
    expect(sample).to_contain_text("After: 9")
    expect(sample).to_contain_text("Unchanged")
    assert dialog.evaluate("el=>el.scrollWidth<=el.clientWidth")
    apply.click()
    expect(dialog).to_be_hidden()
    expect(manager).to_contain_text("3 records")
    expect(manager.get_by_role("cell", name="9", exact=True)).to_be_visible()

    upload(b"Demo One,West,88\nDemo Four,North,15\n")
    choose("Duplicates", "Skip matches")
    choose("Key field", "Customer")
    expect(dialog).to_contain_text("Insert: 1 · Skip: 1")
    apply.click()
    expect(dialog).to_be_hidden()
    expect(manager).to_contain_text("4 records")
    expect(manager.get_by_role("cell", name="88", exact=True)).to_have_count(0)


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_data_manager(page, tmp_path):
    page.set_default_timeout(10000)
    page.goto(page.url + "builder?example=blank")
    manager = page.locator(".data-manager")
    preview = page.locator(".builder-preview")

    def click(name, scope=page):
        scope.get_by_role("button", name=name, exact=True).click()

    click("Data manager")
    click("Create table", manager)
    page.get_by_label("Field name").first.fill("Student")
    click("Add block")
    click("Data manager")
    expect(manager).to_contain_text("Student")
    expect(manager.get_by_role("button", name="Open records")).to_be_disabled()
    click("Close", manager)
    click("Create project")
    page.get_by_label("Project name").fill("Classes")
    click("Save project")
    click("Edit project")
    page.wait_for_url("**/builder?project=Classes", wait_until="domcontentloaded")
    folder = tmp_path / "projects/Classes"
    click("Data manager")
    expect(manager).to_contain_text("Student")
    assert not (folder / "app.sqlite3").exists()
    click("Open records", manager)
    expect(manager).to_contain_text("0 records")
    click("Add record", manager)
    for label, value in [("Student", "Demo Jay"), ("Region", "West"), ("Units", "6")]:
        page.get_by_label(label, exact=True).fill(value)
    click("Save record")
    expect(manager.get_by_role("cell", name="Demo Jay")).to_be_visible()
    click("Edit", manager)
    page.get_by_label("Student", exact=True).fill("Demo Raven")
    click("Save record")
    expect(manager.get_by_role("cell", name="Demo Raven")).to_be_visible()
    click("All tables", manager)
    click("Close", manager)
    expect(preview).to_contain_text("0 records")
    page.reload()
    page.set_viewport_size({"width": 375, "height": 812})
    click("Data manager")
    click("Open records", manager)
    expect(manager.get_by_role("cell", name="Demo Raven")).to_be_visible()
    assert manager.evaluate("el=>el.scrollWidth<=el.clientWidth")
    for filename in ("app.py", "draft.json"):
        assert "Demo Raven" not in (folder / filename).read_text()


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_sqlite_designer(page, tmp_path):
    page.set_default_timeout(6000)
    page.locator('a[href="/builder"]').click()

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    click("Clear all")
    click("SQLite table")
    click("Add field")
    expect(page.get_by_label("Field name")).to_have_count(4)
    page.get_by_label("Field name").last.fill("Value")
    page.get_by_role("combobox", name="Type").last.click()
    page.get_by_role("option", name="Decimal").click()
    click("Add block")
    click("Add record")
    for k, v in [
        ("Customer", "Demo Finch"),
        ("Region", "West"),
        ("Units", "3.5"),
        ("Value", "4.25"),
    ]:
        page.get_by_label(k, exact=True).fill(v)
    click("Save record")
    expect(page.get_by_text("Units: enter a valid integer")).to_be_visible()
    page.get_by_label("Units", exact=True).fill("3")
    click("Save record")
    expect(page.get_by_role("cell", name="Demo Finch")).to_be_visible()
    click("Bar chart")
    for label, option in [
        ("Data source", "1 · Orders"),
        ("Group by", "Region"),
        ("Sum column", "Value"),
    ]:
        page.get_by_role("combobox", name=label).click()
        page.get_by_role("option", name=option, exact=True).click()
    click("Add block")
    expect(page.get_by_text("Total: 4.25", exact=False)).to_be_visible()
    click("Create project")
    page.get_by_label("Project name").fill("records")
    click("Save project")
    click("Edit project")
    page.wait_for_url(
        "**/builder?project=records", wait_until="domcontentloaded", timeout=15000
    )
    expect(page.get_by_text("0 records", exact=True)).to_be_visible()
    root = tmp_path / "projects/records"
    assert not (root / "app.sqlite3").exists()
    (root / "app.sqlite3").write_bytes(b"fixture database")
    with page.expect_download() as downloaded:
        click("Export ZIP")
    with zipfile.ZipFile(downloaded.value.path()) as archive:
        assert set(archive.namelist()) == {"app.py", "draft.json", ".neskit.json"}
        assert all(b"Demo Finch" not in archive.read(k) for k in archive.namelist())


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_builder_pages(page):
    page.set_default_timeout(6000)
    page.locator('a[href="/builder"]').click()

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def create(action, name, path):
        click(action)
        page.get_by_label("Page name").fill(name)
        page.get_by_label("Page path").fill(path)
        click("Create page")

    create("New page", "Sales", "/sales")
    preview = page.locator(".builder-preview")
    expect(preview.get_by_role("heading", name="Sales")).to_be_visible()
    click("Data table")
    click("Add block")
    preview.locator('input[type="file"]').set_input_files(
        {
            "name": "sales.csv",
            "mimeType": "text/csv",
            "buffer": b"Region,Units\nWest,200\n",
        }
    )
    expect(preview.get_by_text("West", exact=True)).to_be_visible()
    create("Duplicate page", "Archive", "/sales")
    expect(page.get_by_role("alert").filter(has_text="unique")).to_be_visible()
    page.get_by_label("Page path").fill("/archive")
    click("Create page")
    expect(preview.locator('[aria-current="page"]')).to_have_text("Archive")
    expect(preview).not_to_contain_text("West")
    click("Move page up")
    expect(preview.get_by_role("link")).to_have_text(["Home", "Archive", "Sales"])
    click("Edit page")
    page.get_by_label("Page name").fill("History log")
    click("Apply page")
    expect(preview.locator('[aria-current="page"]')).to_have_text("History log")
    click("Remove page")
    click("Delete page")
    expect(preview.get_by_role("link")).to_have_count(2)
    click("Undo")
    expect(preview.get_by_role("link")).to_have_count(3)
    preview.get_by_role("link", name="Sales").click()
    expect(preview.get_by_text("West", exact=True)).to_be_visible()
    click("Create project")
    page.get_by_label("Project name").fill("multi")
    click("Save project")
    click("Edit project")
    expect(preview.get_by_role("link")).to_have_text(["Home", "History log", "Sales"])
    preview.get_by_role("link", name="Sales").click()
    expect(preview.get_by_role("heading", name="Sales", level=1)).to_be_visible()
    expect(preview).not_to_contain_text("West")
    expect(page.get_by_text("Saved · v1")).to_be_visible()
    page.set_viewport_size({"width": 375, "height": 812})
    page.wait_for_function("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_formula(page):
    page.set_default_timeout(7000)
    page.goto(page.url + "builder?example=blank")
    preview = page.locator(".builder-preview")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    for kind in ("Slider", "Counter"):
        click(kind)
        click("Add block")
        expect(page.get_by_role("dialog")).to_be_hidden()
    click("Formula")
    page.get_by_role("combobox", name="Operation").click()
    page.get_by_role("option", name="÷ Divide").click()
    expect(page.get_by_role("option")).to_have_count(0)
    click("Add block")
    expect(page.get_by_role("dialog")).to_be_hidden()
    expect(preview.get_by_text("Result: —", exact=True)).to_be_visible()
    preview.get_by_role("button", name="Increment").click()
    expect(preview.get_by_text("Result: 50", exact=True)).to_be_visible()
    preview.get_by_role("slider").press("ArrowRight")
    expect(preview.get_by_text("Result: 51", exact=True)).to_be_visible()


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_live_text(page):
    page.set_default_timeout(7000)
    page.goto(page.url + "builder?example=blank")
    preview = page.locator(".builder-preview")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    for kind in ("Text input", "Counter"):
        click(kind)
        click("Add block")
    click("Text")
    label = page.get_by_label("Label", exact=True)
    for num, option in enumerate(("1 · Owner", "2 · Reviews"), 1):
        page.get_by_role("combobox", name="Insert value").click()
        page.get_by_role("option", name=option, exact=True).click()
        expect(label).to_have_value("{1}" if num == 1 else "{1} {2}")
    label.fill("{1} · Reviews: {2}")
    click("Add block")
    expect(preview.get_by_text("— · Reviews: 0", exact=True)).to_be_visible()
    preview.get_by_label("Owner").fill("Aster {2}")
    preview.get_by_role("button", name="Increment").click()
    expect(preview.get_by_text("Aster {2} · Reviews: 1", exact=True)).to_be_visible()
    page.locator(".builder-line").last.locator(".edit-block").click()
    label.fill("Total: {2}")
    click("Apply")
    expect(preview.get_by_text("Total: 0", exact=True)).to_be_visible()
    page.locator(".builder-line").first.get_by_role("button", name="Remove").click()
    expect(preview.get_by_label("Owner")).to_have_count(0)
    preview.get_by_role("button", name="Increment").click()
    expect(preview.get_by_text("Total: 1", exact=True)).to_be_visible()


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_visibility_conditions(page):
    page.set_default_timeout(7000)
    page.goto(page.url + "builder?example=blank")
    preview = page.locator(".builder-preview")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def add(kind, label, condition=""):
        click(kind)
        page.get_by_label("Label", exact=True).fill(label)
        if condition:
            page.get_by_role("combobox", name="Show when").click()
            page.get_by_role("option", name=condition, exact=True).click()
        click("Add block")

    add("Checkbox", "Details")
    add("Text input", "Name", "1 · Details — on")
    add("Text", "Ready", "2 · Name — filled")
    add("Text", "Missing", "2 · Name — empty")
    field = preview.get_by_label("Name", exact=True)
    expect(preview).to_contain_text("Missing")
    expect(field).to_be_hidden()
    checkbox = preview.get_by_text("Details", exact=True)
    checkbox.click()
    field.fill("   ")
    expect(preview.get_by_text("Missing")).to_be_visible()
    field.fill("Demo")
    expect(preview.get_by_text("Ready")).to_be_visible()
    expect(preview.get_by_text("Missing")).to_be_hidden()
    checkbox.click()
    expect(field).to_be_hidden()
    checkbox.click()
    expect(field).to_have_value("Demo")
    field.clear()
    expect(preview.get_by_text("Missing")).to_be_visible()
    page.locator(".builder-line").first.get_by_role("button", name="Remove").click()
    expect(
        page.get_by_text("Rebind or remove “Name” before deleting this block.")
    ).to_be_visible()


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_visual_events(page):
    page.set_default_timeout(7000)
    page.goto(page.url + "builder?example=blank")
    preview = page.locator(".builder-preview")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    click("Text input")
    click("Add block")
    click("Action button")
    page.get_by_text("Start with target hidden", exact=True).click()
    click("Add block")
    toggle = preview.get_by_role("button", name="Toggle visibility")
    expect(toggle).to_be_visible()
    field = preview.get_by_label("Owner", exact=True)
    expect(field).to_be_hidden()
    toggle.click()
    field.fill("Aster")
    click("Reset visibility")
    expect(field).to_be_hidden()
    toggle.click()
    expect(field).to_have_value("Aster")
    click("New page")
    page.get_by_label("Page name").fill("More")
    page.get_by_label("Page path").fill("/more")
    click("Create page")
    click("Action button")
    page.get_by_role("combobox", name="On click").click()
    page.get_by_role("option", name="Open page").click()
    click("Add block")
    preview.get_by_role("button", name="Open page").click()
    expect(toggle).to_be_visible()
    expect(field).to_be_hidden()
    click("Action button")
    page.get_by_role("combobox", name="On click").click()
    page.get_by_role("option", name="Open page").click()
    click("Add block")
    forward = preview.get_by_role("button", name="Open page")
    forward.click()
    expect(toggle).to_be_hidden()
    expect(preview.locator('[aria-current="page"]')).to_have_text("More")
    click("Edit page")
    page.get_by_label("Page path").fill("/updated")
    click("Apply page")
    expect(page.get_by_role("dialog")).to_be_hidden()
    click("Remove page")
    click("Delete page")
    expect(
        page.get_by_text("Reassign page buttons before removing their destination.")
    ).to_be_visible()
    expect(page.get_by_role("dialog")).to_be_hidden()
    expect(preview.get_by_role("link")).to_have_count(2)
    forward.click()
    expect(toggle).to_be_visible()
    forward.click()
    expect(preview.locator('[aria-current="page"]')).to_have_text("More")


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_container_canvas(page):
    page.set_default_timeout(6000)
    # Keep both ends of the native drag visible without edge scrolling.
    page.set_viewport_size({"width": 1440, "height": 1200})
    page.goto(page.url + "builder?example=blank")
    page.emulate_media(reduced_motion="reduce")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    click("Container")
    page.get_by_label("Label", exact=True).fill("Reading")
    click("Add block")
    expect(page.get_by_role("dialog")).to_be_hidden()
    card = page.locator(".builder-preview .canvas-container")
    expect(card).to_contain_text("Drop components here")
    page.get_by_role("button", name="Counter", exact=True).drag_to(
        card.locator(".canvas-empty")
    )
    expect(card.get_by_role("button", name="Increment")).to_be_visible()
    click("Action button")
    page.get_by_role("combobox", name="Place in").click()
    page.get_by_role("option", name="1 · Reading").click()
    page.get_by_label("Label", exact=True).fill("Boost")
    click("Add block")
    expect(card.locator(".nk-block")).to_have_count(2)
    card.get_by_role("button", name="Boost").click()
    expect(card).to_contain_text("Reviews: 10")
    card.get_by_text("Reading", exact=True).click()
    expect(
        page.get_by_role("button", name="Edit container", exact=True)
    ).to_be_visible()
    click("Duplicate")
    expect(card).to_have_count(2)
    card.last.get_by_role("button", name="Boost").click()
    expect(card.last).to_contain_text("Reviews: 10")
    expect(card.first).to_contain_text("Reviews: 0")
    page.locator(".builder-line").first.get_by_role("button", name="Remove").click()
    expect(card).to_have_count(1)
    expect(page.locator(".builder-preview > .nk-block")).to_have_count(3)
    click("Undo")
    expect(card).to_have_count(2)
    card.first.locator(".nk-block").first.focus()
    click("Move to page")
    expect(card.first.locator(".nk-block")).to_have_count(1)
    card.first.get_by_role("button", name="Boost").click()
    expect(
        page.locator(".builder-preview > .nk-block:not(.canvas-container)")
    ).to_contain_text("Reviews: 10")
    click("Undo")
    expect(card.first.locator(".nk-block")).to_have_count(2)


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_container_layout(page):
    page.set_viewport_size({"width": 1440, "height": 1200})
    page.goto(page.url + "builder?example=workshop")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    for i in (2, 3, 4):
        click(f"Select block {i}")
    click("Group in container")
    card = page.locator(".builder-preview .nk-responsive-card")
    grid = card.locator(".ok-grid")
    page.get_by_label("Grid gap (px)", exact=True).fill("12")
    page.get_by_label("Card padding (px)", exact=True).fill("0")
    expect(grid).to_have_css("gap", "12px")
    expect(card).to_have_css("padding", "0px")
    for device, cols in (("Tablet", "3"), ("Phone", "2")):
        page.get_by_role("combobox", name=device + " columns").click()
        page.get_by_role("option", name=cols, exact=True).click()
        expect(page.get_by_role("option")).to_have_count(0)
        click(device + " preview")
        expect(page.locator(".canvas-container.is-selected")).to_have_count(1)
        page.wait_for_function(
            "n=>getComputedStyle(document.querySelector('.canvas-container .ok-grid')).gridTemplateColumns.split(' ').length===n",
            arg=int(cols),
            timeout=5000,
        )
    click("Apply style")
    click("Desktop preview")
    expect(grid).to_have_css("gap", "12px")
    click("Undo")
    expect(page.get_by_label("Grid gap (px)", exact=True)).to_have_value("")
    expect(card).not_to_have_css("padding", "0px")


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_group_container(page):
    page.set_viewport_size({"width": 1440, "height": 1200})
    page.goto(page.url + "builder?example=workshop")
    preview = page.locator(".builder-preview")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    for i in (4, 2, 3):
        picker = page.get_by_role("button", name=f"Select block {i}", exact=True)
        picker.click()
        expect(picker).to_have_attribute("aria-pressed", "true")
    expect(preview.locator(".grouped")).to_have_count(3)
    click("Group in container")
    card = preview.locator(".canvas-container")
    expect(card.locator(".nk-block")).to_have_count(3)
    preview.get_by_role("button", name="Large group").click()
    expect(card).to_contain_text("64")
    card.focus()
    click("Ungroup")
    expect(card).to_have_count(0)
    expect(preview.locator(".grouped")).to_have_count(3)
    preview.get_by_role("button", name="Large group").click()
    expect(preview.locator('[data-uid="total"]')).to_contain_text("64")
    click("Undo")
    expect(card.locator(".nk-block")).to_have_count(3)
    click("Undo")
    expect(card).to_have_count(0)
    expect(preview.locator(".nk-block")).to_have_count(7)


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_group_clipboard(page):
    page.set_viewport_size({"width": 1440, "height": 1200})
    page.goto(page.url + "builder?example=workshop")
    preview = page.locator(".builder-preview")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    for i in range(2, 8):
        click(f"Select block {i}")
    expect(preview.locator(".grouped")).to_have_count(6)
    click("Copy selection")
    click("Deselect all")
    click("Paste blocks")
    blocks = preview.locator(".nk-block")
    expect(blocks).to_have_count(13)
    expect(preview.locator(".grouped")).to_have_count(6)
    preview.get_by_role("button", name="Large group").last.click()
    expect(blocks.nth(9)).to_contain_text("64")
    expect(blocks.nth(3)).to_contain_text("24")
    click("Undo")
    expect(blocks).to_have_count(7)
    preview.press("Control+v")
    expect(blocks).to_have_count(13)
    click("Duplicate selection")
    expect(blocks).to_have_count(19)
    click("Undo")
    expect(blocks).to_have_count(13)


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_group_selection(page):
    page.set_viewport_size({"width": 1440, "height": 1200})
    page.goto(page.url + "builder?example=workshop")
    page.set_default_timeout(7000)
    preview = page.locator(".builder-preview")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    title = preview.locator('[data-uid="title"]')
    total = preview.locator('[data-uid="total"]')
    title.click()
    expect(preview.locator(".is-selected")).to_have_attribute("data-uid", "title")
    total.click(modifiers=["Shift"])
    expect(preview.locator(".grouped")).to_have_count(2)
    click("75%")
    expect(preview.locator('.grouped[style*="75%"]')).to_have_count(2)
    click("Align right")
    expect(preview.locator('.grouped[style*="margin-left"]')).to_have_count(2)
    click("Move selection down")
    lines = page.locator(".builder-line")
    expect(lines.first).to_have_attribute("data-block", "people")
    expect(lines.nth(3)).to_have_attribute("data-block", "title")
    expect(lines.nth(4)).to_have_attribute("data-block", "total")
    click("Undo")
    expect(lines.first).to_have_attribute("data-block", "title")
    click("Deselect all")
    expect(preview.locator(".is-selected")).to_have_count(0)
    click("Select block 2")
    click("Select block 3")
    expect(preview.locator(".grouped")).to_have_count(2)
    click("Move selection up")
    expect(lines.first).to_have_attribute("data-block", "people")
    preview.locator('[data-uid="people"] .canvas-grab').drag_to(
        total, target_position={"x": 12, "y": 8}
    )
    expect(lines.first).to_have_attribute("data-block", "title")
    expect(lines.nth(1)).to_have_attribute("data-block", "people")
    expect(lines.nth(2)).to_have_attribute("data-block", "portions")
    preview.get_by_role("button", name="Large group").click()
    expect(total).to_contain_text("64")


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_device_layout(page):
    page.set_viewport_size({"width": 1440, "height": 1080})
    page.goto(page.url + "builder?example=workshop")
    preview = page.locator(".builder-preview")
    preview.get_by_role("slider").first.press("ArrowRight")
    box = preview.locator('[data-uid="total"]')
    expect(box).to_contain_text("Clay portions: 27")
    box.click()

    def click(label):
        page.get_by_role("button", name=label, exact=True).click()

    width = page.get_by_label("Width (%)", exact=True)
    click("50%")
    expect(width).to_have_value("50")
    click("Tablet preview")
    expect(page.get_by_text("Tablet · width and position")).to_be_visible()
    click("75%")
    expect(width).to_have_value("75")
    click("Phone preview")
    expect(width).to_have_value("50")
    click("100%")
    page.get_by_role("combobox", name="Block position").click()
    page.get_by_role("option", name="Right", exact=True).click()
    expect(page.get_by_role("option")).to_have_count(0)
    click("Apply style")
    expect(page.get_by_role("button", name="Undo", exact=True)).to_be_enabled()
    with page.expect_download() as downloaded:
        click("Download app.py")
    code = downloaded.value.path().read_text()
    assert (
        "tablet_width=75" in code
        and "phone_width=100" in code
        and "phone_position='right'" in code
    )
    click("Desktop preview")
    expect(width).to_have_value("50")
    click("Tablet preview")
    expect(width).to_have_value("75")
    click("Use desktop layout")
    expect(width).to_have_value("50")
    click("Discard")
    expect(width).to_have_value("75")
    expect(box).to_contain_text("Clay portions: 27")


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_size_presets_and_pending_resize(page):
    page.set_viewport_size({"width": 1440, "height": 1080})
    page.goto(page.url + "builder?example=workshop")
    box = page.locator('.builder-preview [data-uid="title"]')
    box.click()
    sizes = page.get_by_role("group", name="Quick sizing")
    half = sizes.get_by_role("button", name="50%", exact=True)
    half.click()
    expect(half).to_have_attribute("aria-pressed", "true")
    page.get_by_label("Padding (px)", exact=True).fill("12")
    expect(box).to_have_css("padding", "12px")
    grip = box.locator(".canvas-height")
    grip.hover()
    rect = grip.bounding_box()
    page.mouse.down()
    page.mouse.move(rect["x"] + 12, rect["y"] + 106, steps=6)
    page.mouse.up()
    height = page.get_by_label("Min height (px)", exact=True)
    expect(height).not_to_have_value("")
    expect(box).to_have_css("padding", "12px")
    expect(page.get_by_label("Width (%)", exact=True)).to_have_value("50")
    page.get_by_role("button", name="Apply style", exact=True).click()
    expect(page.get_by_role("button", name="Undo", exact=True)).to_be_enabled()
    sizes.get_by_role("button", name="Auto height").click()
    expect(box).to_have_css("min-height", "26px")
    page.get_by_role("button", name="Discard", exact=True).click()
    expect(height).not_to_have_value("")
    page.get_by_role("button", name="Undo", exact=True).click()
    expect(box).to_have_css("padding", "0px")
    expect(height).to_have_value("")
    expect(page.get_by_label("Width (%)", exact=True)).to_have_value("100")


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_component_exchange(page):
    page.set_viewport_size({"width": 1440, "height": 1080})
    page.goto(page.url + "builder?example=workshop")
    page.set_default_timeout(7000)

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    for i in (2, 3, 4):
        click(f"Select block {i}")
    click("My components")
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("Component name", exact=True).fill("Clay kit")
    click("Save selection")
    tile = dialog.locator(".component-tile")
    expect(tile).to_contain_text("Participants")
    search = dialog.get_by_label("Search saved components")
    search.fill("unknown")
    expect(tile).to_be_hidden()
    search.fill("PARTICIPANTS")
    expect(tile).to_be_visible()
    for option in ("Data", "Logic"):
        dialog.get_by_role("combobox", name="Category").click()
        page.get_by_role("option", name=option, exact=True).click()
        expect(page.get_by_role("option")).to_have_count(0)
        if option == "Data":
            expect(tile).to_be_hidden()
    with page.expect_download() as downloaded:
        click("Download component")
    file = downloaded.value
    expect(dialog.get_by_text("Import JSON", exact=True)).to_be_visible()
    dialog.get_by_text("Import JSON", exact=True).click()
    upload = dialog.locator(".component-upload input[type=file]")
    upload.set_input_files(
        {"name": "bad.json", "mimeType": "application/json", "buffer": b'{"blocks":[]}'}
    )
    expect(dialog.get_by_role("alert")).to_contain_text("single-page")
    upload.set_input_files(
        {
            "name": file.suggested_filename,
            "mimeType": "application/json",
            "buffer": file.path().read_bytes(),
        }
    )
    imported = dialog.get_by_label("Import as", exact=True)
    expect(imported).to_have_value("Clay-kit")
    imported.fill("Clay kit")
    click("Add to library")
    expect(dialog.get_by_role("alert")).to_contain_text("already in use")
    imported.fill("Imported")
    click("Add to library")
    expect(tile).to_have_count(2)
    tile.filter(has_text="Imported").get_by_role("button", name="Insert").click()
    expect(dialog).to_be_hidden()
    preview = page.locator(".builder-preview")
    preview.get_by_role("slider").nth(2).press("ArrowRight")
    expect(preview.locator(".nk-block").last).to_contain_text("27")
    expect(preview.locator('[data-uid="total"]')).to_contain_text("24")


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_component_library(page):
    page.set_viewport_size({"width": 1500, "height": 1200})
    url = page.url + "builder?example="
    page.goto(url + "workshop")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    click("Select block 4")
    click("My components")
    page.get_by_label("Component name", exact=True).fill("Kit")
    click("Save selection")
    expect(page.get_by_text("Also select “Participants”.")).to_be_visible()
    click("Close")
    expect(page.get_by_role("dialog")).to_be_hidden()
    for i in (2, 3, 5, 6, 7):
        click(f"Select block {i}")
    click("My components")
    page.get_by_label("Component name", exact=True).fill("Kit")
    click("Save selection")
    expect(page.get_by_text("Kit", exact=True)).to_be_visible()
    page.goto(url + "blank")
    preview = page.locator(".builder-preview")
    for count in (6, 12):
        click("My components")
        click("Insert")
        expect(page.get_by_role("dialog")).to_be_hidden()
        expect(preview.locator(".nk-block")).to_have_count(count)
    preview.get_by_role("button", name="Large group").last.click()
    expect(preview.locator(".nk-block").nth(8)).to_contain_text("64")
    expect(preview.locator(".nk-block").nth(2)).to_contain_text("24")
    click("Undo")
    expect(preview.locator(".nk-block")).to_have_count(6)


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_project_layers(page):
    page.set_viewport_size({"width": 1500, "height": 1200})
    page.goto(page.url + "builder?example=workshop")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    click("Select block 2")
    click("Select block 3")
    click("Group in container")
    expect(page.locator(".canvas-container")).to_have_count(1)
    page.get_by_text("Layers", exact=True).click()
    page.get_by_label("Layer name 3", exact=True).fill("Guests")
    click("Collapse group 2")
    expect(page.get_by_label("Layer name 3", exact=True)).to_be_hidden()
    click("Create project")
    page.get_by_label("Project name").fill("LayerDemo")
    click("Save project")
    click("Edit project")
    page.get_by_text("Layers", exact=True).click()
    expect(page.get_by_role("button", name="Collapse group 2")).to_have_attribute(
        "aria-pressed", "true"
    )
    search = page.get_by_label("Find a layer")
    search.fill("unknown layer")
    expect(page.get_by_text("No matching layers")).to_be_visible()
    search.fill("gUeSt")
    expect(page.get_by_label("Layer name 3", exact=True)).to_have_value("Guests")
    expect(page.locator(".layer-row:visible")).to_have_count(2)
    search.fill("")
    expect(page.get_by_label("Layer name 3", exact=True)).to_be_hidden()
    click("Lock layer 2")
    click("Hide layer 1")
    expect(page.get_by_text("Unsaved · v1")).to_be_visible()
    click("Save changes")
    expect(page.get_by_text("Saved · v1")).to_be_visible()
    page.reload()
    expect(page.locator(".canvas-container.layer-locked")).to_have_count(1)
    expect(
        page.locator('.builder-preview [data-uid="title"].layer-hidden')
    ).to_have_count(1)


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_editor_layers(page):
    page.set_viewport_size({"width": 1500, "height": 1200})
    page.goto(page.url + "builder?example=workshop")
    page.set_default_timeout(7000)

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def export():
        with page.expect_download() as downloaded:
            click("Download app.py")
        return downloaded.value.path().read_text()

    original = export()
    page.get_by_text("Layers", exact=True).click()
    page.get_by_label("Layer name 1", exact=True).fill("Hero")
    row = page.locator('.builder-line[data-block="title"]')
    title = page.locator('.builder-preview [data-uid="title"]')
    expect(row).to_contain_text("Hero")
    expect(title).to_contain_text("Pottery workshop")
    click("Hide layer 1")
    expect(title).to_be_hidden()
    click("Full width")
    expect(title).to_be_visible()
    click("Show editor")
    expect(title).to_be_hidden()
    click("Lock layer 1")
    row.get_by_role("button", name="Remove", exact=True).click()
    expect(
        page.get_by_text("Unlock the layer in Layers first.", exact=True)
    ).to_be_visible()
    assert export() == original
    click("Hide layer 1")
    expect(title).to_be_visible()
    title.click()
    expect(title.locator(".canvas-resize")).to_be_hidden()
    click("Lock layer 1")
    expect(title.locator(".canvas-resize")).to_be_visible()
    row.get_by_role("button", name="Move down", exact=True).click()
    expect(page.locator(".builder-line").nth(1)).to_contain_text("Hero")
    page.get_by_label("Layer name 2", exact=True).fill("")
    expect(row).to_contain_text("Pottery workshop")
    click("Select block 1")
    click("Group in container")
    card = page.locator(".builder-preview .canvas-container")
    expect(card.locator(".nk-block")).to_have_count(2)
    click("Lock layer 1")
    expect(card.locator(".nk-block.layer-locked")).to_have_count(2)
    row.get_by_role("button", name="Remove", exact=True).click()
    expect(
        page.get_by_text("Unlock the layer in Layers first.", exact=True).first
    ).to_be_visible()
    expect(card.locator(".nk-block")).to_have_count(2)


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_canvas_snap_and_gap(page):
    page.set_viewport_size({"width": 1500, "height": 1200})
    page.goto(page.url + "builder?example=workshop")
    page.emulate_media(reduced_motion="reduce")
    preview = page.locator(".builder-preview")
    box = preview.locator('[data-uid="title"]')
    box.click()
    page.get_by_text("Snap", exact=True).click()
    expect(page.locator(".builder-stage.snap-grid")).to_have_count(1)
    grip = box.locator(".canvas-resize")
    grip.hover()
    r = grip.bounding_box()
    x = r["x"] + r["width"] / 2
    y = r["y"] + r["height"] / 2
    w = box.bounding_box()["width"]
    page.mouse.down()
    page.mouse.move(x - w * 0.27, y, steps=5)
    expect(box).to_have_attribute("data-size", "75%")
    expect(box).to_have_attribute("data-guide", "width")
    page.keyboard.down("Alt")
    page.mouse.move(x - w * 0.28, y)
    expect(box).to_have_attribute("data-size", "72%")
    page.mouse.up()
    page.keyboard.up("Alt")
    expect(page.get_by_label("Width (%)", exact=True)).to_have_value("72")
    grip = box.locator(".canvas-height")
    grip.hover()
    r = grip.bounding_box()
    page.mouse.down()
    page.mouse.move(
        r["x"] + 12, r["y"] + 6 + 125 - box.bounding_box()["height"], steps=4
    )
    expect(box).to_have_attribute("data-size", "128 px")
    page.keyboard.press("Escape")
    page.mouse.up()
    expect(preview.locator("[data-guide]")).to_have_count(0)
    expect(box).to_have_css("min-height", "26px")
    # Drop in the blank space between the first two blocks.
    a = box.bounding_box()
    b = preview.locator('[data-uid="people"]').bounding_box()
    p = preview.bounding_box()
    page.get_by_role("button", name="Heading", exact=True).drag_to(
        preview,
        target_position={
            "x": a["x"] + 35 - p["x"],
            "y": (a["y"] + a["height"] + b["y"]) / 2 - p["y"],
        },
    )
    lines = page.locator(".builder-line")
    expect(lines).to_have_count(8)
    expect(lines.nth(2)).to_have_attribute("data-block", "people")


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_canvas_height(page):
    page.set_viewport_size({"width": 1440, "height": 1080})
    page.goto(page.url + "builder?example=workshop")
    box = page.locator('.builder-preview [data-uid="title"]')
    box.click()
    height = page.get_by_label("Min height (px)", exact=True)
    expect(height).to_have_value("")
    for cancel in (True, False):
        grip = box.locator(".canvas-height")
        grip.hover()
        rect = grip.bounding_box()
        page.mouse.down()
        page.mouse.move(rect["x"] + 12, rect["y"] + 106, steps=6)
        expect(box).to_have_attribute(
            "data-size", box.evaluate("el=>el.style.minHeight.replace('px',' px')")
        )
        if cancel:
            page.keyboard.press("Escape")
        page.mouse.up()
        if cancel:
            expect(box).to_have_css("min-height", "26px")
            expect(height).to_have_value("")
    expect(height).not_to_have_value("")
    assert int(height.input_value()) >= 100
    expect(box).to_have_css("min-height", height.input_value() + "px")
    page.get_by_role("button", name="Undo", exact=True).click()
    expect(box).to_have_css("min-height", "26px")


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_canvas_design(page):
    page.set_viewport_size({"width": 1500, "height": 1000})
    page.set_default_timeout(6000)
    page.locator('a[href="/builder"]').click()
    boxes = page.locator(".builder-preview .nk-block")
    # Drag coordinates depend on the final header height after icon fonts load.
    boxes.first.wait_for()
    page.evaluate(
        "async () => { await document.fonts.ready; await Promise.allSettled(document.querySelector('.ok-panel').getAnimations().map(a => a.finished)) }"
    )
    page.get_by_role("button", name="Heading", exact=True).drag_to(
        boxes.first, target_position={"x": 35, "y": 4}
    )
    expect(boxes).to_have_count(6)
    expect(boxes.first).to_have_text("Project brief")
    expect(boxes.first.locator(".canvas-grab")).to_be_visible()
    boxes.first.locator(".canvas-grab").drag_to(
        boxes.nth(2), target_position={"x": 30, "y": 3}
    )
    expect(boxes.nth(1)).to_have_text("Project brief")
    page.get_by_role("slider").press("ArrowRight")
    boxes.first.click()
    expect(page.locator(".builder-inspect")).to_contain_text("Release planner")
    page.get_by_label("Radius (px)", exact=True).fill("24")
    expect(boxes.first).to_have_css("border-radius", "24px")
    boxes.first.click()
    expect(page.get_by_label("Radius (px)", exact=True)).to_have_value("24")
    page.get_by_role("button", name="Discard", exact=True).click()
    expect(boxes.first).not_to_have_css("border-radius", "24px")
    for label, option in [
        ("Block position", "Right"),
        ("Text alignment", "Center"),
        ("Font weight", "Bold"),
    ]:
        page.get_by_role("combobox", name=label, exact=True).click()
        page.get_by_role("option", name=option, exact=True).click()
        expect(page.get_by_role("option", name=option, exact=True)).to_have_count(0)
    page.get_by_label("Border", exact=True).fill("#123ABC")
    page.get_by_label("Radius (px)", exact=True).fill("18")
    expect(boxes.first).to_have_css("border-top-color", "rgb(18, 58, 188)")
    expect(boxes.first.get_by_role("heading")).to_have_css("text-align", "center")
    expect(boxes.first.get_by_role("heading")).to_have_css("font-weight", "700")
    for label, value in [
        ("Text color", "#2443B7"),
        ("Background", "#EAF0FF"),
        ("Padding (px)", "16"),
        ("Text size (px)", "34"),
        ("Width (%)", "80"),
    ]:
        page.get_by_label(label, exact=True).fill(value)
    page.get_by_role("combobox", name="Entrance").click()
    page.get_by_role("option", name="Fade").click()
    page.get_by_label("Time (ms)").fill("450")
    expect(boxes.first).to_have_css("color", "rgb(36, 67, 183)")
    page.get_by_role("button", name="Apply style").click()
    expect(boxes.first).to_have_css("animation-name", "nk-enter-fade")
    expect(boxes.first).to_have_css("animation-duration", "0.45s")
    expect(boxes.first).to_have_css("border-radius", "18px")
    assert boxes.first.evaluate("el=>el.style.marginLeft") == "auto"
    page.emulate_media(reduced_motion="reduce")
    expect(boxes.first).to_have_css("animation-name", "none")
    page.emulate_media(reduced_motion="no-preference")
    expect(boxes.first).to_have_css("background-color", "rgb(234, 240, 255)")
    expect(boxes.first.get_by_role("heading")).to_have_css("font-size", "34px")
    grip = boxes.first.locator(".canvas-resize")
    grip.scroll_into_view_if_needed()
    expect(grip).to_be_in_viewport()
    handle = grip.bounding_box()
    x, y = handle["x"] + 4, handle["y"] + 7
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 100, y, steps=6)
    page.mouse.up()
    width = page.get_by_label("Width (%)", exact=True)
    expect(width).not_to_have_value("80")
    assert 25 <= int(width.input_value()) < 80
    page.get_by_role("button", name="Copy style", exact=True).click()
    expect(page.get_by_text("Style copied", exact=True)).to_be_visible()
    boxes.nth(1).click()
    expect(page.locator(".builder-inspect")).to_contain_text("Project brief")
    page.get_by_role("button", name="Paste style", exact=True).click()
    expect(boxes.nth(1)).to_have_css("border-radius", "18px")
    expect(boxes.nth(1)).to_have_text("Project brief")
    page.get_by_role("button", name="Undo", exact=True).click()
    expect(boxes.nth(1)).not_to_have_css("border-radius", "18px")
    expect(page.get_by_text("Progress: 66%", exact=True)).to_be_visible()
    boxes.first.click()
    expect(page.locator(".builder-inspect")).to_contain_text("Release planner")
    page.keyboard.press("Control+d")
    expect(boxes).to_have_count(7)
    expect(boxes.nth(1)).to_have_css("color", "rgb(36, 67, 183)")
    page.keyboard.press("Control+z")
    expect(boxes).to_have_count(6)
    boxes.first.click(button="right")
    page.locator(".q-menu").get_by_text("Delete block", exact=True).click()
    expect(boxes).to_have_count(5)
    expect(boxes.first).to_have_text("Project brief")


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_reopen_project(page, tmp_path):
    page.set_default_timeout(5000)

    def click(tab, text):
        tab.get_by_role("button", name=text, exact=True).last.click()

    page.locator('a[href="/builder"]').click()
    click(page, "Create project")
    page.get_by_label("Project name").fill("report")
    click(page, "Save project")
    click(page, "Edit project")
    expect(page.get_by_text("Saved · v1")).to_be_visible()
    other = page.context.new_page()
    other.goto(page.url)
    expect(other.get_by_text("Saved · v1")).to_be_visible()
    click(page, "Release planner")
    page.get_by_label("Label", exact=True).fill("Reviewed")
    click(page, "Apply")
    click(page, "Save changes")
    expect(page.get_by_text("Saved · v2")).to_be_visible()
    click(other, "Clear all")
    click(other, "Save changes")
    expect(other.get_by_text("Another tab", exact=False)).to_be_visible()
    other.close()
    page.reload()
    expect(page.get_by_role("heading", name="Reviewed")).to_be_visible()
    click(page, "History")
    page.get_by_role("combobox", name="Compare with app.py").click()
    page.get_by_role("option", name="v1 ·", exact=False).click()
    expect(page.get_by_role("dialog")).to_contain_text("Release planner")
    click(page, "Restore in preview")
    click(page, "Save changes")
    expect(page.get_by_text("Saved · v3")).to_be_visible()
    page.get_by_text("Autosave", exact=True).click()
    click(page, "Release planner")
    page.get_by_label("Label", exact=True).fill("Autosaved")
    click(page, "Apply")
    expect(page.get_by_text("Saved · v4")).to_be_visible()
    click(page, "Undo")
    expect(page.get_by_text("Saved · v5")).to_be_visible()
    path = tmp_path / "projects/report/app.py"
    path.write_text("# external edit\n")
    with page.expect_download() as downloaded:
        click(page, "Export ZIP")
    with zipfile.ZipFile(downloaded.value.path()) as archive:
        assert b"external edit" not in archive.read("app.py")
        assert b"Release planner" in archive.read("app.py")
    click(page, "Save changes")
    dialog = page.get_by_role("dialog")
    expect(dialog).to_contain_text("external edit")
    click(dialog, "Save a copy")
    page.get_by_label("Project name").fill("duplicate")
    click(page, "Save project")
    expect(page.locator(".project-line")).to_have_count(2)
    assert path.read_text() == "# external edit\n"
    assert "Release planner" in (tmp_path / "projects/duplicate/app.py").read_text()


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
@pytest.mark.parametrize("ru", [False, True])
def test_first_app_shortcuts(page, ru):
    page.set_viewport_size({"width": 375, "height": 812})
    page.goto(page.url + "builder?example=first-app&lang=" + ("ru" if ru else "en"))

    def button(en, russian):
        return page.get_by_role("button", name=russian if ru else en, exact=True)

    button("Go to counter", "К счётчику").click()
    counter = button("Increment", "Увеличить")
    expect(counter).to_be_focused()
    expect(counter).to_be_in_viewport()
    page.keyboard.press("Enter")
    expect(page.locator(".builder-preview")).to_contain_text(
        "Прочитано страниц: 1" if ru else "Pages read: 1"
    )
    back = button("Back to steps", "Вернуться к шагам")
    back.click()
    expect(button("Change heading", "Изменить заголовок")).to_be_focused()
    header = page.locator(".first-source .q-item").first
    header.click()
    expect(page.locator(".nicegui-code")).to_be_hidden()
    button("View Python", "Посмотреть код").click()
    expect(header).to_be_focused()
    expect(page.locator(".nicegui-code")).to_be_in_viewport()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    button("Open full editor", "Открыть полный редактор").click()
    expect(back).to_be_hidden()


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_save_project_retry_and_focus(page, tmp_path):
    root = page.url
    page.set_viewport_size({"width": 375, "height": 812})
    for key in ("books", "books-2"):
        page.goto(root + "builder?example=first-app&lang=ru")
        page.get_by_role("button", name="Сохранить в рабочей области").click()
        dialog = page.get_by_role("dialog")
        entry = dialog.locator("input").first
        save = dialog.get_by_role("button", name="Сохранить проект")
        if key != "books":
            entry.fill("books")
            save.click()
            expect(dialog.get_by_role("alert")).to_have_text("Это название уже занято.")
            expect(entry).to_be_focused()
            expect(entry).to_have_value("books")
        entry.fill(key)
        expect(dialog.get_by_role("alert")).to_have_text("")
        save.click()
        start = page.get_by_role("group", name=key, exact=True).get_by_role(
            "button", name="Запустить", exact=True
        )
        expect(start).to_be_focused()
        expect(start).to_be_in_viewport()
        assert (tmp_path / "projects" / key / "app.py").exists()
    page.goto(root + "?lang=ru#projects/missing")
    expect(page.locator(".project-head .section-title")).to_be_focused()


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_first_app(page, tmp_path):
    root = page.url
    page.get_by_role("link", name="Build your first app").click()
    preview = page.locator(".builder-preview")
    page.get_by_role("button", name="Change heading").click()
    page.get_by_label("Label", exact=True).fill("Book club")
    page.get_by_role("button", name="Apply", exact=True).click()
    expect(preview.get_by_role("heading", name="Book club")).to_be_visible()
    preview.get_by_role("button", name="Increment").click()
    expect(preview).to_contain_text("Pages read: 1")
    expect(page.locator(".nicegui-code")).to_contain_text("nk.title('Book club')")
    with page.expect_download() as downloaded:
        page.get_by_role("button", name="Download app.py").click()
    page.get_by_role("button", name="Save to Workspace").click()
    page.get_by_label("Project name").fill("books")
    page.get_by_role("button", name="Save project").click()
    expect(page.get_by_role("group", name="books")).to_be_visible()
    expect(page.get_by_role("button", name="Start", exact=True)).to_be_focused()
    assert (
        tmp_path / "projects/books/app.py"
    ).read_bytes() == downloaded.value.path().read_bytes()
    page.goto(root + "?lang=ru")
    page.get_by_role("link", name="Пустой холст").click()
    expect(preview).to_contain_text("Добавьте первый компонент.")


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_builder(page, tmp_path):
    page.set_default_timeout(6000)
    page.locator('a[href="/builder"]').click()

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    click("Clear all")
    expect(page.locator(".builder-preview")).to_contain_text(
        "Add a component to get started."
    )
    click("Counter")
    page.get_by_label("Label", exact=True).fill("Tasks")
    page.get_by_label("Initial count", exact=False).fill("4")
    click("Add block")
    click("Increment")
    expect(page.get_by_text("Tasks: 5")).to_be_visible()
    click("Heading")
    click("Add block")
    page.get_by_role("button", name="Move up").last.click()
    expect(page.locator(".builder-preview > *").first).to_have_text("Project brief")
    click("Project brief")
    page.get_by_label("Label", exact=True).fill("Sprint")
    click("Apply")
    expect(page.get_by_role("heading", name="Sprint")).to_be_visible()
    click("Undo")
    expect(page.get_by_role("heading", name="Project brief")).to_be_visible()
    click("Redo")
    with page.expect_download() as downloaded:
        click("Save draft")
    draft = downloaded.value.path().read_bytes()
    click("Clear all")
    click("Load draft")
    page.locator('input[type="file"]').set_input_files(
        {"name": "draft.json", "mimeType": "application/json", "buffer": draft}
    )
    expect(page.get_by_label("Paste draft JSON")).to_have_value(draft.decode())
    click("Restore draft")
    expect(page.get_by_text("Tasks: 4")).to_be_visible()
    with page.expect_download() as exported:
        click("Download app.py")
    click("Create project")
    page.get_by_label("Project name").fill("sprint")
    click("Save project")
    expect(page.locator(".project-line")).to_contain_text("sprint")
    root = tmp_path / "projects/sprint"
    assert (root / "app.py").read_bytes() == exported.value.path().read_bytes()
    assert (root / "draft.json").read_bytes() == draft
    click("Start")
    link = page.locator(".project-line a")
    expect(link).to_be_visible(timeout=10000)
    page.goto(link.get_attribute("href"))
    expect(page.get_by_role("heading", name="Sprint")).to_be_visible()
    click("Increment")
    expect(page.get_by_text("Tasks: 5")).to_be_visible()


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_financial_report_preview(page):
    page.goto(page.url + "builder?example=profit-desk")
    preview = page.locator(".builder-preview")
    preview.get_by_role("link", name="Orders", exact=True).click()
    preview.get_by_role("button", name="Expenses", exact=True).click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("button", name="Add record").click()
    dialog.get_by_label("Date", exact=True).fill("2026-03-01")
    dialog.get_by_label("Category", exact=True).fill("Rent")
    dialog.get_by_label("Amount", exact=True).fill("0")
    dialog.get_by_role("button", name="Save record").click()
    expect(dialog.last).to_contain_text("Enter a positive expense")
    dialog.get_by_label("Amount", exact=True).fill("42.50")
    dialog.get_by_role("button", name="Save record").click()
    expect(dialog.get_by_role("cell", name="Rent")).to_be_visible()
    dialog.get_by_role("button", name="Close", exact=True).click()
    expect(dialog).to_be_hidden()
    preview.get_by_role("button", name="Financial report").click()
    expect(dialog.get_by_role("cell", name="-42.50", exact=True)).to_be_visible()
    dialog.get_by_label("From", exact=True).fill("2026-03-02")
    dialog.get_by_role("button", name="Apply dates").click()
    expect(dialog).to_contain_text("No transactions")


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_order_cart(page):
    page.set_default_timeout(6000)
    page.goto(page.url + "builder?example=order-cart")
    preview = page.locator(".builder-preview")
    dialog = page.get_by_role("dialog")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def visit(name):
        preview.get_by_role("link", name=name, exact=True).click()

    def choose(label, option):
        dialog.get_by_role("combobox", name=label, exact=True).last.click()
        page.get_by_role("option", name=option).click()

    click("Add record")
    dialog.get_by_label("Name", exact=True).fill("Demo")
    dialog.get_by_label("Region").fill("West")
    click("Save record")
    expect(preview.get_by_role("cell", name="Demo")).to_be_visible()
    visit("Stock")
    for name, price in [("Kit", "0.10"), ("Book", "12.34")]:
        click("Add product")
        for key, value in [("Product", name), ("SKU", name + "-1"), ("Price", price)]:
            dialog.get_by_label(key, exact=True).fill(value)
        click("Save record")
        expect(preview.get_by_role("cell", name=name, exact=True)).to_be_visible()
        click("Receive")
        if name == "Book":
            choose("Product", name)
        dialog.get_by_label("Quantity").fill("10")
        click("Confirm")
        expect(dialog).to_have_count(0)
    visit("Orders")
    click("New order")
    choose("Customer", "Demo")
    choose("Product", "Kit")
    dialog.get_by_label("Units").fill("3")
    click("Add item")
    expect(dialog.get_by_role("combobox", name="Product", exact=True)).to_have_count(2)
    choose("Product", "Book")
    dialog.get_by_label("Units").last.fill("2")
    expect(dialog).to_contain_text("Order total: 24.98")
    dialog.get_by_label("Discount (%)").fill("10")
    expect(dialog).to_contain_text("Order total: 22.48")
    click("Post order")
    expect(preview.get_by_role("cell", name="22.48")).to_have_count(2)
    click("Details")
    dialog.get_by_text("Partial return", exact=True).click()
    qty = dialog.get_by_label("Book ·")
    qty.fill("3")
    expect(dialog).to_contain_text("Check return quantities.")
    qty.fill("1")
    expect(dialog).to_contain_text("Refund: 11.10")
    click("Confirm return")
    expect(preview.get_by_role("cell", name="Partially returned")).to_be_visible()
    expect(preview.get_by_role("cell", name="11.38")).to_be_visible()
    click("Sales dashboard")
    expect(dialog.get_by_role("cell", name="11.38", exact=True)).to_be_visible()
    expect(dialog.locator("svg")).not_to_have_count(0)
    expect(dialog.get_by_role("progressbar")).to_have_count(2)
    dialog.get_by_label("From", exact=True).fill("2100-01-01")
    click("Apply dates")
    expect(dialog).to_contain_text("No sales or returns")
    dialog.get_by_label("Through", exact=True).fill("2000-01-01")
    click("Apply dates")
    expect(dialog).to_contain_text("Check the date range.")
    click("All dates")
    expect(dialog.get_by_role("cell", name="11.38", exact=True)).to_be_visible()
    click("Close")
    click("Details")
    dialog.get_by_text("Cancel order", exact=True).click()
    click("Return all to stock")
    expect(preview.get_by_role("cell", name="Cancelled")).to_be_visible()
    visit("Stock")
    expect(preview.get_by_role("cell", name="10", exact=True)).to_have_count(2)


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_sales_desk(page):
    page.set_default_timeout(6000)
    page.goto(page.url + "builder?example=sales-desk")
    preview = page.locator(".builder-preview")
    dialog = page.get_by_role("dialog")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def visit(name):
        preview.get_by_role("link", name=name, exact=True).click()

    click("Add record")
    dialog.get_by_label("Name", exact=True).fill("Demo")
    dialog.get_by_label("Region").fill("West")
    click("Save record")
    expect(preview.get_by_role("cell", name="Demo")).to_be_visible()
    visit("Stock")
    click("Add product")
    dialog.get_by_label("Product").fill("Kit")
    dialog.get_by_label("SKU").fill("A")
    click("Save record")
    expect(preview.get_by_role("cell", name="Kit")).to_be_visible()
    click("Receive")
    dialog.get_by_label("Quantity").fill("10")
    click("Confirm")
    expect(preview.get_by_role("cell", name="10")).to_be_visible()
    visit("Orders")
    click("New order")
    for label, option in [("Customer", "Demo"), ("Products", "Kit")]:
        dialog.get_by_role("combobox", name=label).click()
        page.get_by_role("option", name=option).click()
    dialog.get_by_label("Units").fill("11")
    click("Post order")
    expect(dialog).to_contain_text("Not enough stock.")
    dialog.get_by_label("Units").fill("7")
    click("Post order")
    expect(preview.get_by_role("cell", name="Kit")).to_be_visible()
    visit("Stock")
    expect(preview.get_by_role("cell", name="3", exact=True)).to_be_visible()


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_stock_ledger(page):
    page.set_default_timeout(6000)
    page.goto(page.url + "builder?example=stock-ledger")
    preview = page.locator(".builder-preview")
    dialog = page.get_by_role("dialog")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    click("Add product")
    dialog.get_by_label("Product").fill("Demo")
    dialog.get_by_label("SKU").fill("A1")
    click("Save record")
    for action, qty, balance in (("Receive", "10", "10"), ("Sell", "7", "3")):
        click(action)
        dialog.get_by_label("Quantity").fill(qty)
        click("Confirm")
        expect(preview.get_by_role("cell", name=balance, exact=True)).to_be_visible()
    click("Sell")
    dialog.get_by_label("Quantity").fill("4")
    click("Confirm")
    expect(dialog).to_contain_text("Not enough stock.")
    click("Cancel")
    click("Movements")
    expect(dialog.get_by_role("cell", name="-7")).to_be_visible()
    expect(dialog.get_by_role("row")).to_have_count(3)


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_client_orders(page):
    page.set_default_timeout(6000)
    page.goto(page.url + "builder?example=client-orders")
    preview = page.locator(".builder-preview")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    for name in ("Demo One", "Demo Two"):
        click("Add record")
        page.get_by_label("Name", exact=True).fill(name)
        page.get_by_label("Region", exact=True).fill("East")
        click("Save record")
        expect(preview.get_by_role("cell", name=name)).to_be_visible()
    preview.get_by_role("link", name="Orders").click()
    click("Add record")
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("combobox").click()
    page.get_by_role("option", name="Demo One").click()
    dialog.get_by_label("Product").fill("Test kit")
    dialog.get_by_label("Amount").fill("42.50")
    click("Save record")
    expect(preview.get_by_role("cell", name="Demo One")).to_be_visible()
    preview.get_by_role("combobox", name="Filter by").click()
    page.get_by_role("option", name="Demo Two").click()
    expect(preview.get_by_role("cell", name="Test kit")).to_have_count(0)
    preview.get_by_role("link", name="Clients").click()
    preview.get_by_role("row").filter(has_text="Demo One").get_by_role(
        "button", name="Edit"
    ).click()
    page.get_by_text("Delete record", exact=True).click()
    click("Confirm deletion")
    expect(dialog).to_contain_text("Reassign or delete linked records first")


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_linked_pages(page):
    page.set_default_timeout(6000)
    page.goto(page.url + "builder?example=order-insights")
    preview = page.locator(".builder-preview")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def visit(name):
        preview.get_by_role("link", name=name, exact=True).click()

    click("Add record")
    for label, value in [
        ("Customer", "Demo Finch"),
        ("Region", "North"),
        ("Units", "4"),
        ("Amount", "42.50"),
    ]:
        page.get_by_label(label, exact=True).fill(value)
    click("Save record")
    expect(preview.get_by_role("cell", name="Demo Finch")).to_be_visible()
    page.locator(".builder-line").last.get_by_role("button", name="Remove").click()
    expect(page.get_by_text("Rebind or remove", exact=False)).to_be_visible()
    visit("Insights")
    expect(preview).to_contain_text("Total: 42.50")
    click("Bar chart")
    for label, option in [
        ("Data source", "Orders / 2 · Sales ledger"),
        ("Group by", "Region"),
        ("Sum column", "Amount"),
    ]:
        page.get_by_role("combobox", name=label).click()
        page.get_by_role("option", name=option, exact=True).click()
        expect(page.get_by_role("option")).to_have_count(0)
    click("Add block")
    expect(preview.get_by_text("Total: 42.50", exact=False)).to_have_count(2)
    visit("Orders")
    click("Edit")
    page.get_by_label("Amount", exact=True).fill("75.25")
    click("Save record")
    expect(preview.get_by_role("cell", name="75.25")).to_be_visible()
    visit("Insights")
    expect(preview.get_by_text("Total: 75.25", exact=False)).to_have_count(2)
    visit("Orders")
    click("Edit")
    page.get_by_text("Delete record", exact=True).click()
    click("Confirm deletion")
    expect(preview).to_contain_text("0 records")
    visit("Insights")
    expect(preview.get_by_text("Add a record on", exact=False)).to_have_count(3)


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_keyboard_pilot(page):
    page.set_default_timeout(5000)

    def tab_to(target, *, backwards=False, limit=10):
        expect(target).to_be_visible(timeout=12000)
        for _ in range(limit):
            if target.evaluate("el => el === document.activeElement"):
                return
            page.keyboard.press("Shift+Tab" if backwards else "Tab")
        expect(target).to_be_focused()

    press = page.keyboard.press
    tab_to(page.get_by_role("button", name="Templates", exact=True))
    press("Enter")
    expect(page.get_by_role("heading", name="Templates")).to_be_focused()
    tab_to(page.get_by_role("link", name="Builder layouts"), limit=1)
    press("Enter")
    tab_to(page.get_by_label("Search layouts"))
    page.keyboard.type("insights")
    tab_to(page.get_by_role("link", name="Open Order insights in Builder"))
    press("Enter")
    tab_to(page.get_by_role("button", name="Skip to preview"), limit=1)
    press("Enter")
    preview = page.locator(".builder-preview")
    expect(preview).to_be_focused()
    tab_to(preview.get_by_role("link", name="Insights"), limit=2)
    press("Enter")
    expect(preview.locator('[aria-current="page"]')).to_have_text("Insights")
    expect(preview.get_by_role("link", name="Insights")).to_be_focused()
    tab_to(page.get_by_role("button", name="Back to project actions"), backwards=True)
    press("Enter")
    tab_to(page.get_by_role("button", name="Create project"))
    press("Enter")
    expect(page.get_by_label("Project name")).to_be_focused()
    page.keyboard.type("trial")
    tab_to(page.get_by_role("button", name="Save project"))
    press("Enter")
    expect(page.get_by_role("button", name="Start", exact=True)).to_be_focused()
    press("Enter")
    link = page.get_by_role("link", name="Open app")
    expect(link).to_be_visible(timeout=15000)
    expect(page.get_by_role("button", name="Stop")).to_be_focused()
    tab_to(link, backwards=True)
    with page.expect_popup() as popup:
        press("Enter")
    app = popup.value
    app.set_default_timeout(6000)
    expect(app.get_by_role("button", name="Add record")).to_be_visible()
    for _ in range(3):
        app.keyboard.press("Tab")
    expect(app.get_by_role("button", name="Add record")).to_be_focused()
    app.keyboard.press("Enter")
    for name, value in zip(
        ("Customer", "Region", "Units", "Amount"), ("Demo Finch", "West", "4", "42.50")
    ):
        expect(app.get_by_label(name, exact=True)).to_be_focused()
        app.keyboard.type(value)
        app.keyboard.press("Tab")
    expect(app.get_by_role("button", name="Save record")).to_be_focused()
    app.keyboard.press("Enter")
    expect(app.get_by_role("cell", name="Demo Finch")).to_be_visible()
    expect(app.get_by_role("button", name="Add record")).to_be_focused()
    app.keyboard.press("Shift+Tab")
    expect(app.get_by_role("link", name="Insights")).to_be_focused()
    app.keyboard.press("Enter")
    expect(app.get_by_text("Total: 42.50", exact=False)).to_be_visible()
    app.close()
    page.bring_to_front()
    tab_to(page.get_by_role("button", name="Stop"))
    press("Enter")
    start = page.get_by_role("button", name="Start", exact=True)
    expect(start).to_be_visible(timeout=15000)
    expect(start).to_be_focused()


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_workshop_layout(page):
    page.set_default_timeout(8000)
    page.goto(page.url + "layouts?lang=ru")
    page.get_by_role("combobox", name="Возможности").click()
    page.get_by_role("option", name="Формулы").click()
    expect(page.locator(".layout-card:visible")).to_have_count(1)
    page.get_by_role("link", name="Открыть в конструкторе: Мастерская керамики").click()
    preview = page.locator(".builder-preview")
    expect(preview).to_contain_text("Всего порций глины: 24")
    preview.get_by_role("button", name="Большая группа").click()
    expect(preview).to_contain_text("Всего порций глины: 64")
    expect(page.get_by_text("Настройки группы применены", exact=True)).to_be_visible()
    preview.get_by_role("slider").first.press("ArrowRight")
    expect(
        preview.get_by_text("для группы из 17 человек.", exact=False)
    ).to_be_visible()
    expect(preview).to_contain_text("Всего порций глины: 68")
    preview.get_by_role("button", name="Сбросить настройки").click()
    expect(preview).to_contain_text("Всего порций глины: 24")
    expect(preview.get_by_text("Подготовьте фартуки", exact=False)).to_be_hidden()


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_layout_gallery(page, tmp_path):
    from neskit.builder import restore

    page.set_default_timeout(6000)
    page.get_by_role("link", name="Builder layouts").click()
    page.get_by_role("combobox", name="Features").click()
    page.get_by_role("option", name="Multi-page").click()
    expect(page.locator(".layout-card:visible")).to_have_count(8)
    field = page.get_by_label("Search layouts")
    field.fill("API")
    expect(page.get_by_text("No matches.", exact=False)).to_be_visible()
    field.fill("закупки")
    expect(page.locator(".layout-card:visible")).to_have_count(1)
    page.set_viewport_size({"width": 375, "height": 812})
    page.wait_for_function("document.documentElement.scrollWidth <= innerWidth")
    with page.expect_download() as downloaded:
        page.get_by_role("button", name="Download Inventory desk draft").click()
    draft = restore(downloaded.value.path().read_text())
    assert draft.pages[0].path == "/purchases"
    page.get_by_role("link", name="Open Inventory desk in Builder").click()
    preview = page.locator(".builder-preview")
    preview.get_by_role("link", name="Purchases").click()
    expect(preview).to_contain_text("Ordered units by supplier")
    assert not list((tmp_path / "projects").iterdir())
    page.get_by_role("button", name="Create project").click()
    page.get_by_label("Project name").fill("demo-stock")
    page.get_by_role("button", name="Save project").click()
    page.get_by_role("button", name="Edit project").click()
    expect(preview).to_contain_text("Units by location")
    expect(preview.get_by_role("link")).to_have_text(["Stock", "Purchases"])


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
@pytest.mark.parametrize("browser_locale", ["ru-RU"])
def test_workspace_languages(page, tmp_path):
    root = page.url
    page.set_default_timeout(10000)
    expect(page.get_by_role("button", name="Новый проект")).to_be_visible()
    expect(page.locator("html")).to_have_attribute("lang", "ru")
    page.get_by_role("link", name="EN", exact=True).click()
    expect(page.get_by_role("button", name="New project")).to_be_visible()
    page.goto(root)
    expect(page.get_by_role("button", name="New project")).to_be_visible()
    page.get_by_role("link", name="RU", exact=True).click()
    expect(page.locator("html")).to_have_attribute("lang", "ru")
    page.get_by_role("link", name="Макеты конструктора").click()
    page.get_by_label("Поиск макетов").fill("аналитика заказов")
    expect(page.locator(".layout-card:visible")).to_have_count(1)
    page.get_by_role("link", name="Открыть в конструкторе: Аналитика заказов").click()
    page.get_by_role("button", name="Создать проект", exact=True).click()
    page.get_by_label("Название проекта").fill("orders")
    page.get_by_role("button", name="Сохранить проект").click()
    expect(page.get_by_role("button", name="Запустить")).to_be_visible()
    design = tmp_path / "projects/orders/draft.json"
    original = design.read_bytes()
    assert json.loads(original)["language"] == "ru"
    page.get_by_role("link", name="EN", exact=True).click()
    page.get_by_role("button", name="Edit project").click()
    expect(page.locator(".builder-preview")).to_contain_text("Реестр продаж")
    assert design.read_bytes() == original
    page.get_by_role("link", name="Workspace", exact=True).click()
    page.get_by_role("button", name="Start", exact=True).click()
    link = page.get_by_role("link", name="Open app")
    expect(link).to_be_visible(timeout=15000)
    app = page.context.new_page()
    app.set_default_timeout(8000)
    app.goto(link.get_attribute("href"))
    app.get_by_role("button", name="Добавить запись").click()
    for label, value in (
        ("Клиент", "Пример"),
        ("Регион", "Запад"),
        ("Количество", "4"),
        ("Сумма", "42.50"),
    ):
        app.get_by_label(label, exact=True).fill(value)
    app.get_by_role("button", name="Сохранить запись").click()
    expect(app.get_by_role("cell", name="Пример")).to_be_visible()
    app.get_by_role("link", name="Аналитика").click()
    expect(app.get_by_text("Итого: 42.50", exact=False)).to_be_visible()
    app.close()
    page.get_by_role("button", name="Stop").click()
    expect(link).to_have_count(0)


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_workspace_backup(page, tmp_path):
    page.set_default_timeout(10000)
    page.goto(page.url + "builder?example=order-insights")
    page.get_by_role("button", name="Create project").click()
    page.get_by_label("Project name").fill("source")
    page.get_by_role("button", name="Save project").click()

    def launch(name):
        card = page.get_by_role("group", name=name, exact=True)
        card.get_by_role("button", name="Start", exact=True).click()
        link = card.get_by_role("link", name="Open app")
        expect(link).to_be_visible(timeout=15000)
        expect(card.get_by_role("button", name="Backup")).to_have_count(0)
        app = page.context.new_page()
        app.goto(link.get_attribute("href"))
        return card, app

    card, app = launch("source")
    app.get_by_role("button", name="Add record").click()
    for field, value in (
        ("Customer", "Demo"),
        ("Region", "West"),
        ("Units", "6"),
        ("Amount", "40.50"),
    ):
        app.get_by_label(field, exact=True).fill(value)
    app.get_by_role("button", name="Save record").click()
    expect(app.get_by_role("cell", name="Demo")).to_be_visible()
    app.close()
    card.get_by_role("button", name="Stop").click()
    with page.expect_download() as downloaded:
        card.get_by_role("button", name="Backup", exact=True).click()
    file = tmp_path / "source.nkbackup"
    downloaded.value.save_as(file)
    page.set_viewport_size({"width": 375, "height": 812})
    page.get_by_role("button", name="Restore backup").click()
    page.get_by_label("New project name").fill("copy")
    page.locator('input[type="file"]').set_input_files(
        {
            "name": "broken.nkbackup",
            "mimeType": "application/octet-stream",
            "buffer": b"broken",
        }
    )
    page.get_by_role("button", name="Restore as new project").click()
    expect(page.get_by_text("Invalid, damaged", exact=False)).to_be_visible()
    page.get_by_role("button", name="Choose another file").click()
    expect(page.get_by_role("button", name="Restore as new project")).to_be_disabled()
    page.locator('input[type="file"]').set_input_files(file)
    expect(
        page.get_by_text(f"{file.name} · {file.stat().st_size:,} bytes")
    ).to_be_visible()
    page.wait_for_function("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("button", name="Restore as new project").click()
    copy, app = launch("copy")
    expect(app.get_by_role("cell", name="Demo")).to_be_visible()
    app.get_by_role("link", name="Insights").click()
    expect(app.get_by_text("Total: 40.50", exact=False)).to_be_visible()
    app.close()
    copy.get_by_role("button", name="Stop").click()
    expect(copy.get_by_role("button", name="Start", exact=True)).to_be_visible()


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_starter_names(page, tmp_path):
    page.set_default_timeout(8000)
    root = tmp_path / "projects"
    (root / "counter").mkdir()
    (root / "counter-2").write_text("reserved")
    page.get_by_role("button", name="New project").click()
    name = page.get_by_label("Project name")
    expect(name).to_be_focused()
    expect(name).to_have_value("counter-3")

    def select(key):
        page.get_by_role("combobox", name="Template").click()
        page.get_by_role("option", name=key, exact=True).click()
        expect(page.get_by_role("option")).to_have_count(0)

    select("form")
    expect(name).to_have_value("form")
    name.fill("workshop")
    select("checklist")
    expect(name).to_have_value("workshop")
    (root / "workshop").mkdir()
    name.press("Enter")
    expect(page.get_by_text("That name is already in use.")).to_be_visible()
    expect(name).to_be_focused()
    expect(name).to_have_value("workshop")
    name.fill("tasks")
    name.press("Enter")
    expect(page.get_by_role("button", name="Start", exact=True)).to_be_focused()
    assert not list((root / "workshop").iterdir())
    assert (
        json.loads((root / "tasks/.neskit.json").read_text())["template"] == "checklist"
    )


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_workspace_preview(page, tmp_path):
    page.set_default_timeout(7000)
    page.locator('a[href="/preview/counter"]').click()
    expect(page.get_by_role("navigation", name="Pages")).to_have_count(0)
    page.get_by_role("button", name="Increment").click()
    expect(page.get_by_text("Count: 1")).to_be_visible()
    page.get_by_role("button", name="Reset", exact=True).click()
    expect(page.get_by_text("Count: 0")).to_be_visible()
    with page.expect_download() as download:
        page.get_by_role("button", name="Download app.py").click()
    root = tmp_path / "projects"
    assert not list(root.iterdir())
    page.get_by_role("button", name="Use template").click()
    expect(page.get_by_label("Project name")).to_have_value("counter")
    page.get_by_label("Project name").fill("demo")
    page.get_by_role("button", name="Create project").click()
    expect(page.get_by_role("button", name="Start", exact=True)).to_be_focused()
    page.get_by_role("button", name="Start", exact=True).click()
    expect(page.locator(".project-line a")).to_be_visible(timeout=10000)
    expect(page.locator(".project-line")).to_contain_text("demo")
    assert (root / "demo/app.py").read_bytes() == download.value.path().read_bytes()


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_workspace_favorites(page):
    root = page.url
    page.set_viewport_size({"width": 375, "height": 812})
    for key in ("Atlas", "Notes"):
        page.goto(root + "builder?example=first-app&lang=en")
        page.get_by_role("button", name="Save to Workspace").click()
        page.get_by_label("Project name").fill(key)
        page.get_by_role("button", name="Save project").click()
        card = page.get_by_role("group", name=key, exact=True)
        expect(card.get_by_role("button", name="Start", exact=True)).to_be_focused()
    star = page.get_by_role("button", name="Favorite: Atlas")
    star.focus()
    page.keyboard.press("Space")
    expect(star).to_have_attribute("aria-pressed", "true")
    expect(star).to_be_focused()
    page.goto(root + "builder?project=Atlas&lang=en")
    expect(page.locator(".builder-preview")).to_be_visible()
    page.goto(root + "?lang=ru")
    favorites = page.get_by_role("button", name="Избранное", exact=True)
    favorites.click()
    cards = page.locator(".project-line")
    expect(cards).to_have_count(1)
    expect(cards.first).to_have_attribute("data-project", "Atlas")
    page.get_by_role("button", name="Недавние").click()
    search = page.get_by_label("Поиск проектов")
    search.fill("atl")
    status = page.get_by_role("combobox", name="Состояние проекта")
    for option, n in (("Запущен", 0), ("Остановлен", 1)):
        status.click()
        page.get_by_role("option", name=option, exact=True).click()
        expect(page.get_by_role("option")).to_have_count(0)
        expect(cards).to_have_count(n)
    page.get_by_role("button", name="Избранное: Atlas").click()
    expect(favorites).to_be_focused()
    expect(cards).to_have_count(0)
    favorites.click()
    expect(cards).to_have_count(1)
    expect(search).to_have_value("atl")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_recent_projects(page):
    root = page.url
    page.set_viewport_size({"width": 375, "height": 812})
    page.goto(root + "?lang=ru")
    toggle = page.get_by_role("button", name="Недавние", exact=True)
    toggle.focus()
    page.keyboard.press("Enter")
    expect(toggle).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".empty")).to_contain_text("Запустите приложение")
    for key in ("Atlas", "Notes"):
        page.goto(root + "builder?example=first-app&lang=en")
        page.get_by_role("button", name="Save to Workspace").click()
        page.get_by_label("Project name").fill(key)
        page.get_by_role("button", name="Save project").click()
        expect(page.get_by_role("group", name=key, exact=True)).to_be_visible()
    page.get_by_role("group", name="Atlas").get_by_role(
        "button", name="Edit project"
    ).click()
    expect(page.locator(".builder-preview")).to_contain_text("My reading tracker")
    page.goto(root + "?lang=ru")
    toggle.click()
    cards = page.locator(".project-line")
    expect(cards).to_have_count(1)
    expect(cards.first).to_have_attribute("data-project", "Atlas")
    page.get_by_label("Поиск проектов").fill("notes")
    expect(cards).to_have_count(0)
    toggle.click()
    expect(cards.first).to_have_attribute("data-project", "Notes")
    expect(toggle).to_have_attribute("aria-pressed", "false")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("page", ["workspace-manager"], indirect=True)
def test_workspace_manager(page):
    page.set_default_timeout(6000)
    page.get_by_role("button", name="Favorites", exact=True).click()
    page.get_by_role("button", name="Recent", exact=True).click()
    page.get_by_role("combobox", name="Project status").click()
    page.get_by_role("option", name="Running", exact=True).click()
    page.get_by_role("button", name="counter", exact=True).click()
    expect(page.get_by_role("dialog")).to_be_visible()
    page.get_by_label("Project name").fill("clicks")
    page.get_by_role("button", name="Create project").click()
    expect(page.get_by_role("button", name="Favorites", exact=True)).to_have_attribute(
        "aria-pressed", "false"
    )
    page.get_by_role("button", name="Settings", exact=True).click()
    expect(page.get_by_label("Port · 0 for automatic")).to_have_value("0")
    page.get_by_role("button", name="Save settings").click()
    page.get_by_role("button", name="Start", exact=True).click()
    link = page.get_by_role("link", name="Open app", exact=False)
    expect(link).to_be_visible(timeout=15000)
    page.reload()
    expect(link).to_be_visible()
    with page.expect_popup() as popup:
        link.click()
    child = popup.value
    child.get_by_role("button", name="Increment").click(timeout=5000)
    expect(child.get_by_text("Count: 1", exact=True)).to_be_visible()
    child.close()
    page.get_by_role("button", name="Logs", exact=True).click()
    expect(page.get_by_text("Starting app.py", exact=False)).to_be_visible()
    page.get_by_role("button", name="Close", exact=True).click()
    page.get_by_role("button", name="Stop", exact=True).click()
    expect(page.get_by_text("Stopped · Auto")).to_be_visible(timeout=9000)
    page.get_by_label("Filter projects").fill("missing")
    expect(page.get_by_text("No matches")).to_be_visible()
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_function("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("page", ["gallery"], indirect=True)
def test_finance(page):
    page.get_by_role("link", name="finance", exact=True).click(timeout=5000)
    expect(page.get_by_text("9 of 9 transactions", exact=True)).to_be_visible()
    start = page.get_by_label("From", exact=True)
    end = page.get_by_label("Through", exact=True)
    start.fill("2026-02-01", timeout=4000)
    end.fill("2026-02-07")
    expect(page.get_by_text("$2,430.00", exact=True)).to_be_visible()
    page.get_by_role("combobox", name="Category").click(timeout=4000)
    page.get_by_role("option", name="Rent", exact=True).click(timeout=4000)
    expect(page.get_by_text("-$720.00", exact=True)).to_be_visible()
    with page.expect_download(timeout=4000) as response:
        page.get_by_role("button", name="Export JSON").click()
    exported = json.loads(response.value.path().read_bytes())
    assert len(exported) == 1 and exported[0]["Date"] == "2026-02-07"
    end.fill("2026-01-01")
    expect(
        page.get_by_text("From must not be later than Through.", exact=True)
    ).to_be_visible()
    page.get_by_role("button", name="Clear filters").click()
    expect(page.get_by_text("9 of 9 transactions", exact=True)).to_be_visible()
    page.get_by_text("Import transactions", exact=True).click()
    upload = page.locator('input[type="file"]')
    upload.set_input_files(
        {
            "name": "amounts.csv",
            "mimeType": "text/csv",
            "buffer": b"Date,Category,Flow,USD\n2024-02-29,Sale,Income,0.30\n2024-02-29,Train,Expense,0.10\n",
        }
    )
    expect(page.get_by_text("$0.20", exact=True)).to_be_visible()
    upload.set_input_files(
        {
            "name": "bad.json",
            "mimeType": "application/json",
            "buffer": json.dumps([{**exported[0], "Date": "2025-02-29"}]).encode(),
        }
    )
    expect(
        page.get_by_text("Previous ledger retained.", exact=False).filter(visible=True)
    ).to_be_visible()
    expect(page.get_by_text("$0.20", exact=True)).to_be_visible()
    upload.set_input_files(
        {
            "name": "good.json",
            "mimeType": "application/json",
            "buffer": json.dumps(exported).encode(),
        }
    )
    expect(page.get_by_text("-$720.00", exact=True)).to_be_visible()
    page.get_by_role("button", name="Restore sample").click()
    expect(page.get_by_text("9 of 9 transactions", exact=True)).to_be_visible()


@pytest.mark.parametrize("page", ["gallery"], indirect=True)
def test_contacts(page):
    page.get_by_role("link", name="crm", exact=True).click()
    empty = page.get_by_text("Add a deal to get started.", exact=True)
    expect(empty).to_be_visible()
    for who, amount in [("Aster", "450"), ("Nova", "200")]:
        page.get_by_role("button", name="New deal").click(timeout=4000)
        page.get_by_label("Contact", exact=True).fill(who, timeout=4000)
        page.get_by_label("Amount USD").fill(amount)
        page.get_by_role("button", name="Save deal").click()
        expect(page.get_by_role("cell", name=who)).to_be_visible()
    expect(page.get_by_text("Open USD: 650")).to_be_visible()
    page.get_by_label("Search", exact=True).fill("Aster")
    expect(page.get_by_role("cell", name="Nova")).to_have_count(0)
    page.get_by_role("button", name="Edit", exact=True).click(timeout=4000)
    expect(page.get_by_label("Contact", exact=True)).to_have_value("Aster")
    page.get_by_role("combobox", name="Stage").click(timeout=4000)
    page.get_by_role("option", name="Won").click(timeout=4000)
    page.get_by_role("button", name="Save deal").click()
    expect(page.get_by_text("Won USD: 450")).to_be_visible()
    page.get_by_role("button", name="Edit", exact=True).click()
    page.get_by_role("button", name="Delete deal").click(timeout=4000)
    expect(
        page.get_by_text("Check Confirm deletion first.", exact=True)
    ).to_be_visible()
    page.get_by_role("checkbox", name="Confirm deletion").click()
    page.get_by_role("button", name="Delete deal").click()
    expect(page.get_by_text("Deals: 1")).to_be_visible()
    page.reload()
    expect(empty).to_be_visible()


@pytest.mark.parametrize("page", ["studio"], indirect=True)
def test_studio(page):
    page.emulate_media(reduced_motion="reduce")
    preview = page.locator(".nk-preview")
    panel = preview.locator(".ok-panel")
    expect(panel).to_have_css("border-radius", "20px")
    page.get_by_role("button", name="Ink", exact=True).click(timeout=4000)
    expect(panel).to_have_css("background-color", "rgb(32, 34, 38)")
    page.get_by_role("button", name="Ocean", exact=True).click()
    expect(panel).to_have_css("border-radius", "24px")
    page.get_by_role("button", name="Review next").click()
    expect(preview.get_by_text("Completion: 70%")).to_be_visible()
    page.mouse.move(0, 0)
    capture(page, "studio")
    primary = page.get_by_label("Primary", exact=True)
    primary.fill("oops")
    export = page.get_by_role("button", name="Download JSON")
    expect(export).to_be_disabled()
    primary.fill("#ffffff")
    expect(page.get_by_text("Below 4.5:1", exact=False)).to_be_visible()
    primary.fill("#203040")
    page.get_by_label("Radius", exact=True).fill("8")
    expect(panel).to_have_css("border-radius", "8px")
    with page.expect_download(timeout=4000) as response:
        export.click()
    data = json.loads(response.value.path().read_text())
    assert data["radius"] == 8 and data["primary"] == "#203040"
    page.get_by_role("button", name="Monochrome").click()
    expect(panel).to_have_css("border-radius", "20px")
    page.get_by_text("Import theme JSON", exact=True).click()
    source = page.get_by_label("Theme JSON", exact=True)
    # The expansion moves the button until Quasar finishes opening it.
    expect(source).to_be_visible()
    source.evaluate("""el => Promise.allSettled(
        el.closest('.q-expansion-item').getAnimations({subtree:true})
          .filter(a => a.effect.getTiming().iterations !== Infinity)
          .map(a => a.finished)
    )""")
    source.fill('{"radius": -1}')
    apply = page.get_by_role("button", name="Apply JSON")
    apply.click()
    expect(page.get_by_role("alert")).to_contain_text("Invalid theme")
    source.fill(json.dumps(data))
    apply.click()
    expect(panel).to_have_css("border-radius", "8px")
    expect(preview.get_by_text("Completion: 70%")).to_be_visible()
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_function(
        "document.documentElement.scrollWidth <= innerWidth", timeout=3000
    )


@pytest.mark.parametrize("page", ["gallery"], indirect=True)
def test_new_starters(page):
    page.emulate_media(reduced_motion="reduce")
    page.get_by_role("link", name="estimate").click(timeout=4000)
    expect(page.get_by_text("$60.00 per month", exact=True)).to_be_visible()
    page.get_by_role("combobox", name="Tier").click(timeout=4000)
    page.get_by_role("option", name="Plus").click(timeout=4000)
    slider = page.get_by_role("slider", name="Seats: 5")
    slider.press("ArrowRight", timeout=4000)
    expect(page.get_by_text("$144.00 per month", exact=True)).to_be_visible()
    page.get_by_text("Annual billing · 20% off", exact=True).click(timeout=4000)
    expect(page.get_by_text("$1,382.40 per year", exact=True)).to_be_visible()
    capture(page, "estimate")
    page.get_by_role("link", name="checklist").click()
    project = page.get_by_label("Project", exact=True)
    project.fill("Release")
    page.get_by_role("checkbox", name="Check navigation").click(timeout=4000)
    expect(page.get_by_text("Release · 25%", exact=True)).to_be_visible()
    expect(page.get_by_role("progressbar", name="Completion: 25%")).to_be_visible()
    page.get_by_text("Notes", exact=True).click(timeout=4000)
    notes = page.get_by_label("Project notes", exact=True)
    notes.fill("Synthetic note")
    page.get_by_role("button", name="Start over").click()
    expect(notes).to_have_value("")
    expect(project).to_have_value("New workspace")
    expect(page.get_by_text("New workspace · 0%", exact=True)).to_be_visible()


@pytest.mark.parametrize("page", ["gallery"], indirect=True)
def test_gallery(page):
    from neskit.starters import source

    def visit(name):
        page.get_by_role("link", name=name, exact=True).click(timeout=4000)
        expect(
            page.get_by_text(f"neskit create demo -t {name}", exact=True)
        ).to_be_visible()

    page.get_by_role("button", name="Increment").click()
    expect(page.get_by_text("Count: 1")).to_be_visible()
    visit("dashboard")
    page.get_by_text("West", exact=True).click()
    expect(page.get_by_text("Units sold: 69")).to_be_visible()
    visit("table")
    page.get_by_label("Search", exact=True).fill("North")
    expect(page.get_by_text("West", exact=True)).to_have_count(0)
    capture(page, "gallery")
    page.get_by_text("Python source", exact=True).click()
    expect(page.locator("pre").first).to_contain_text("nk.table")
    with page.expect_download(timeout=4000) as response:
        page.get_by_role("button", name="Download app.py").click()
    assert response.value.path().read_text() == source("table")
    visit("form")
    page.get_by_label("Team", exact=True).fill("Demo")
    page.get_by_label("Seats", exact=True).fill("3")
    page.get_by_role("button", name="Submit").click()
    expect(page.get_by_text("Demo · 3 seats requested")).to_be_visible()
    visit("layout")
    page.get_by_role("button", name="Manage").click()
    expect(page.get_by_role("heading", name="Reset the count?")).to_be_visible()
    page.get_by_role("button", name="Close").click()
    visit("chat")
    page.get_by_label("Message").fill("hello")
    page.get_by_role("button", name="Send").click()
    expect(page.get_by_text("Demo reply: hello")).to_be_visible()
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_function(
        "document.documentElement.scrollWidth <= innerWidth", timeout=3000
    )


@pytest.mark.parametrize("page", ["model"], indirect=True)
def test_live_fixture(page, provider_server, browser):
    field = page.get_by_label("Message")
    expect(field).to_be_visible()
    assert not provider_server.payloads

    def send(text):
        field.fill(text)
        field.press("Enter")

    send("first")
    expect(page.get_by_text("8 in · 4 out")).to_be_visible()
    expect(page.locator("strong", has_text="Test")).to_be_visible()
    assert "synthetic-test-key" not in page.content()
    send("second")
    expect(page.get_by_text("Test turn 2")).to_be_visible()
    page.get_by_role("button", name="Retry").click()
    assert provider_server.third_request.wait(timeout=3)
    expect(page.get_by_text("Complete", exact=True)).to_be_visible()
    assert len(provider_server.payloads) == 3
    assert provider_server.payloads[-1] == provider_server.payloads[-2]
    page.reload()
    expect(page.get_by_text("Test turn 2")).to_be_visible()
    other = browser.new_page()
    try:
        other.goto(page.url)
        expect(other.get_by_label("Message")).to_be_visible()
        expect(other.get_by_text("Test turn 2")).to_have_count(0)
    finally:
        other.context.close()
    send("slow")
    expect(page.get_by_role("log")).to_contain_text("progress")
    page.get_by_role("button", name="Stop").click()
    expect(page.get_by_text("Stopped")).to_be_visible()
    assert provider_server.disconnected.wait(timeout=3)
    send("third")
    expect(page.get_by_text("Test turn 3")).to_be_visible()
    assert all(m["content"] != "slow" for m in provider_server.payloads[-1]["messages"])
    page.get_by_role("button", name="Clear", exact=True).click()
    expect(page.get_by_role("log")).to_be_empty()
    page.reload()
    expect(page.get_by_role("log")).to_be_empty()


@pytest.mark.parametrize("page", ["model"], indirect=True)
def test_retry_and_tab_conflict(page, provider_server):
    field = page.get_by_label("Message")
    field.fill("retry")
    field.press("Enter")
    expect(page.get_by_text("Complete", exact=True)).to_be_visible()
    retry = page.get_by_role("button", name="Retry")
    retry.click()
    expect(page.get_by_text("Provider error")).to_be_visible()
    retry.click()
    expect(page.get_by_text("Complete", exact=True)).to_be_visible()
    assert provider_server.payloads == [provider_server.payloads[0]] * 3
    sibling = page.context.new_page()
    sibling.goto(page.url)
    expect(sibling.get_by_text("Test turn 1")).to_be_visible()
    field.fill("pause for sibling")
    field.press("Enter")
    expect(page.get_by_role("log")).to_contain_text("progress")
    sibling.get_by_role("button", name="Clear", exact=True).click()
    expect(sibling.get_by_role("log")).to_be_empty()
    page.bring_to_front()
    provider_server.finish_turn.set()
    expect(page.get_by_text("Conversation changed in another tab")).to_be_visible(
        timeout=8000
    )
    expect(page.get_by_role("log")).to_be_empty()


@pytest.mark.parametrize("page", ["structured"], indirect=True)
def test_structured_fixture(page, provider_server):
    page.get_by_label("Ticket", exact=True).fill("Cannot open the demo")
    page.get_by_role("button", name="Submit").click()
    expect(page.get_by_text("technical · Demo issue")).to_be_visible()
    assert provider_server.payloads[0]["response_format"]["type"] == "json_schema"


@pytest.mark.parametrize("page", ["assistant"], indirect=True)
def test_chat_decorator(page):
    page.get_by_label("Message").fill("demo")
    page.get_by_role("button", name="Send").click()
    expect(page.get_by_text("Demo reply: demo")).to_be_visible()


@pytest.mark.parametrize("page", ["playground"], indirect=True)
def test_playground(page):
    field = page.get_by_label("Message")
    field.fill("Hello from Neskit")
    field.press("Enter")
    expect(page.locator("pre code .nb").first).to_be_visible()
    expect(page.get_by_role("link", name="Python · str.split")).to_be_visible()
    capture(page, "playground")

    def choose(name):
        page.get_by_role("combobox", name="Model").click(timeout=4000)
        page.get_by_role("option", name=name).click(timeout=4000)

    choose("Echo")
    expect(page.get_by_role("log")).to_be_empty()
    field.fill("Different conversation")
    field.press("Enter")
    expect(page.get_by_text("Demo reply: Different conversation")).to_be_visible()
    choose("Python guide")
    expect(page.get_by_role("log")).to_contain_text("3 words")
    expect(page.get_by_role("log")).not_to_contain_text("Different conversation")


@pytest.mark.parametrize("page", ["agent"], indirect=True)
def test_agent(page):
    field = page.get_by_label("Request")
    field.fill("100001")
    ask = page.get_by_role("button", name="Propose")
    ask.click()
    expect(page.get_by_text("Not permitted")).to_be_visible()
    field.fill("12 18 42")
    ask.click()
    expect(page.get_by_text("Awaiting approval")).to_be_visible()
    capture(page, "agent")
    page.get_by_role("button", name="Cancel").click()
    expect(page.get_by_text("Cancelled")).to_be_visible()
    expect(page.get_by_role("log")).to_be_empty()
    ask.click()
    page.get_by_role("button", name="Approve once").click(timeout=4000)
    expect(page.get_by_role("log")).to_contain_text("calculate_total · Completed: 72")
    expect(page.get_by_role("button", name="Approve once")).to_have_count(0)


@pytest.mark.parametrize("page", ["counter"], indirect=True)
def test_counter(page, browser):
    assert (
        page.request.get(page.url, headers={"Origin": "https://example.invalid"}).status
        == 403
    )
    other = browser.new_page()
    try:
        other.goto(page.url)
        expect(other.get_by_text("Count: 0")).to_be_visible()
        heading = page.get_by_role("heading").element_handle()
        for _ in range(3):
            page.get_by_role("button", name="Increment").click()
        expect(page.get_by_text("Count: 3")).to_be_visible()
        assert heading.evaluate("el => el.isConnected")
        expect(other.get_by_text("Count: 0")).to_be_visible()
        capture(page, "counter")
    finally:
        other.context.close()


@pytest.mark.parametrize("page", ["dashboard"], indirect=True)
def test_chart(page):
    expect(page.get_by_text("Units sold: 18")).to_be_visible()
    chart = page.locator("svg text")
    expect(chart.filter(has_text="Jan")).to_be_visible()
    page.get_by_text("West", exact=True).click()
    expect(page.get_by_text("Units sold: 8")).to_be_visible()
    expect(chart.filter(has_text="9")).to_have_count(0)
    page.wait_for_timeout(650)
    capture(page, "dashboard")


@pytest.mark.parametrize("page", ["counter"], indirect=True)
def test_keyboard_and_document_policy(page):
    page.emulate_media(reduced_motion="reduce")
    response = page.reload()
    assert response.headers["cache-control"] == "private, no-store"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    expect(page.get_by_role("heading", level=1)).to_have_text("Interactive counter")
    button = page.get_by_role("button", name="Increment")
    page.keyboard.press("Tab")
    expect(button).to_be_focused()
    assert "5px" in button.evaluate("el => getComputedStyle(el).boxShadow")
    page.keyboard.press("Enter")
    expect(page.get_by_role("status")).to_have_text("Count: 1")
    page.keyboard.press("Space")
    expect(page.get_by_role("status")).to_have_text("Count: 2")


@pytest.mark.parametrize("page", ["counter"], indirect=True)
def test_reconnect(page):
    connections = []

    def intercept(ws):
        server = ws.connect_to_server()
        connections.append((ws, server))

    page.route_web_socket("**/_nicegui_ws/**", intercept)
    page.reload()
    click = page.get_by_role("button", name="Increment")
    click.click()
    expect(page.get_by_text("Count: 1")).to_be_visible()
    for expected in range(2, 5):
        before = len(connections)
        client, server = connections[-1]
        client.close(code=1001)
        server.close(code=1001)
        deadline = time.monotonic() + 6
        while len(connections) == before and time.monotonic() < deadline:
            page.wait_for_timeout(50)
        assert len(connections) > before
        click.click()
        expect(page.get_by_text(f"Count: {expected}", exact=True)).to_be_visible()


@pytest.mark.parametrize("page", ["chat"], indirect=True)
def test_stream(page):
    field = page.get_by_label("Message")
    field.fill("Cancel this")
    # Cancel inside the browser as soon as the short demo stream starts.
    # A Playwright round trip can outlast all three chunks on a busy runner.
    page.get_by_role("button", name="Stop").evaluate("""stop => {
        const observer = new MutationObserver(() => {
            const status = document.querySelector('[role="status"]');
            if (stop.disabled || status?.textContent !== 'Streaming…') return;
            observer.disconnect();
            stop.click();
        });
        observer.observe(document.body, {subtree:true, attributes:true, childList:true, characterData:true});
    }""")
    field.press("Enter")
    expect(page.get_by_text("Stopped")).to_be_visible()
    field.fill("Hello Neskit")
    page.get_by_role("log").evaluate("""el => {
        window.changes = [];
        new MutationObserver(() => window.changes.push(el.textContent.trim()))
            .observe(el, {childList:true, characterData:true, subtree:true})
    }""")
    page.get_by_role("button", name="Send").click()
    expect(page.get_by_text("Demo reply: Hello Neskit")).to_be_visible()
    assert any(
        value.endswith("Demo reply:") for value in page.evaluate("window.changes")
    )
    capture(page, "chat")


@pytest.mark.parametrize("page", ["tests/errors.py"], indirect=True)
def test_errors(page):
    page.get_by_role("button", name="Fail", exact=True).click()
    expect(page.get_by_text("Action failed")).to_be_visible()
    page.get_by_label("Message").fill("<b>test</b>")
    page.get_by_role("button", name="Send").click()
    expect(page.get_by_text("Provider error")).to_be_visible()
    page.get_by_role("button", name="Fail work").click()
    expect(page.get_by_text("Task failed")).to_be_visible()
    expect(page.locator("b")).to_have_count(0)
    expect(page.get_by_text("private-key")).to_have_count(0)
    expect(page.get_by_role("button", name="Send")).to_be_enabled()
    page.get_by_role("link", name="next").click()
    expect(page.get_by_text("Next page")).to_be_visible()


@pytest.mark.parametrize("page", ["benchmarks/rawcsv.py", "explorer"], indirect=True)
def test_transfer(page):
    def click(label):
        page.get_by_role("button", name=label, exact=True).click()

    upload = page.locator('input[type="file"]')
    upload.set_input_files(
        {
            "name": "bad.csv",
            "mimeType": "text/csv",
            "buffer": b"region,day,minutes\nNorth,Mon,NaN\n",
        }
    )
    expect(page.get_by_text("Invalid CSV")).to_be_visible()
    upload.set_input_files("examples/deliveries.csv")
    expect(page.get_by_text("Loaded 7 rows")).to_be_visible()
    expect(page.get_by_text("1–3 of 7")).to_be_visible()
    click("Next")
    expect(page.get_by_text("4–6 of 7")).to_be_visible()
    expect(page.get_by_role("cell", name="Thu")).to_be_visible()
    click("North")
    expect(page.get_by_text("1–3 of 4")).to_be_visible()
    expect(page.get_by_role("cell", name="Thu")).to_have_count(0)
    click("Summarize")
    expect(page.get_by_text("Running ·", exact=False)).to_be_visible()
    click("Cancel")
    expect(page.get_by_text("Cancelled")).to_be_visible()
    click("Summarize")
    click("Median")
    expect(page.get_by_text("Idle", exact=True)).to_be_visible()
    expect(page.locator("svg text").filter(has_text="Mon")).to_be_visible()
    click("Summarize")
    expect(page.get_by_text("Peak: Tue · 30 min")).to_be_visible()
    if page.get_by_role("heading").count():
        capture(page, "explorer")
    click("Maximum")
    click("Summarize")
    expect(page.get_by_text("Peak: Mon · 90 min")).to_be_visible()
    upload.set_input_files(
        {
            "name": "bad.csv",
            "mimeType": "text/csv",
            "buffer": b"region,day,minutes\nNorth,Mon,-1\n",
        }
    )
    expect(page.get_by_text("Invalid CSV")).to_be_visible()
    expect(page.get_by_text("Peak: Mon · 90 min")).to_be_visible()


@pytest.mark.parametrize("page", ["explorer"], indirect=True)
def test_upload_ownership(page, browser):
    with page.expect_request(lambda r: "/upload/" in r.url) as transfer:
        page.locator('input[type="file"]').set_input_files("examples/deliveries.csv")
    expect(page.get_by_text("Loaded 7 rows")).to_be_visible()
    other = browser.new_context()
    try:
        tab = other.new_page()
        tab.goto(page.url)
        expect(tab.get_by_text("Waiting for CSV")).to_be_visible()
        response = other.request.post(
            transfer.value.url,
            headers={"Origin": page.url.rstrip("/")},
            multipart={
                "file": {
                    "name": "data.csv",
                    "mimeType": "text/csv",
                    "buffer": b"region,day,minutes\nNorth,Wed,1\n",
                }
            },
        )
        assert response.status == 403
        assert (
            page.request.post(
                transfer.value.url,
                headers={"Origin": page.url.rstrip("/")},
                data=b"x" * 600001,
            ).status
            == 413
        )
        expect(page.get_by_text("Loaded 7 rows")).to_be_visible()
    finally:
        other.close()


@pytest.mark.parametrize("page", ["forms"], indirect=True)
def test_form(page):
    send = page.get_by_role("button", name="Submit")
    send.click()
    expect(page.get_by_text("Team: Required")).to_be_visible()
    expect(page.get_by_label("Team")).to_be_focused()
    page.get_by_label("Team").fill(" Research ")
    page.get_by_label("Seats").fill("21")
    send.click()
    expect(page.get_by_text("Seats: Choose 1–20")).to_be_visible()
    expect(page.get_by_label("Seats")).to_be_focused()
    page.get_by_label("Seats").fill("3")
    page.get_by_label("Seats").press("Enter")
    expect(page.get_by_text("Requested 3 seats for Research")).to_be_visible()
    capture(page, "forms")


@pytest.mark.parametrize("page", ["pages"], indirect=True)
def test_pages(page):
    nav = page.get_by_role("navigation", name="Pages")
    expect(nav.get_by_role("link", name="Home")).to_have_attribute(
        "aria-current", "page"
    )
    page.get_by_role("link", name="activity").click()
    expect(nav.get_by_role("link", name="activity")).to_have_attribute(
        "aria-current", "page"
    )
    expect(page.get_by_text("Weekly activity")).to_be_visible()
    expect(page.locator("svg text").filter(has_text="Wed")).to_be_visible()
    page.get_by_role("link", name="Home").click()
    expect(page.get_by_text("Workspace")).to_be_visible()


@pytest.mark.parametrize("page", ["theme"], indirect=True)
def test_theme(page):
    expect(page.locator(".ok-panel")).to_have_css("background-color", "rgb(32, 34, 38)")
    page.get_by_role("button", name="Add ten").click()
    expect(page.get_by_text("Pages: 10")).to_be_visible()
    capture(page, "theme")


@pytest.mark.parametrize("page", ["task"], indirect=True)
def test_task(page):
    run = page.get_by_role("button", name="Calculate")
    run.click()
    expect(run).to_be_disabled()
    page.wait_for_function(
        """() => /Running · [1-9]\\d?%/.test(document.body.innerText)"""
    )
    page.get_by_role("button", name="Cancel").click()
    expect(page.get_by_text("Cancelled")).to_be_visible()
    run.click()
    expect(page.get_by_text("Total: 210")).to_be_visible()
    expect(run).to_be_enabled()


@pytest.mark.parametrize("page", ["hello"], indirect=True)
def test_hello(page):
    expect(page.get_by_role("heading", name="Hello, Neskit")).to_be_visible()


@pytest.mark.parametrize("page", ["workspace"], indirect=True)
def test_shared_workspace(page, browser):
    def count(tab, n):
        expect(
            tab.locator(".ok-panel").get_by_text(f"Reviewed: {n}", exact=True)
        ).to_be_visible()

    count(page, 0)
    page.get_by_role("button", name="Review next").click()
    count(page, 1)
    page.get_by_role("button", name="Session details").click()
    expect(page.get_by_text("Shared across tabs", exact=False)).to_be_visible()
    page.get_by_role("button", name="Close", exact=True).click()
    page.get_by_role("tab", name="Trend").click()
    expect(page.locator("svg text").filter(has_text="Thu")).to_be_visible()
    sibling = page.context.new_page()
    sibling.goto(page.url + "history")
    count(sibling, 1)
    sibling.get_by_role("button", name="Review next").click()
    count(page, 2)
    page.reload()
    count(page, 2)
    page.get_by_role("link", name="history").click()
    count(page, 2)
    other = browser.new_page()
    try:
        other.goto(page.url)
        count(other, 0)
        page.get_by_role("button", name="Reset").click()
        count(sibling, 0)
    finally:
        other.context.close()


@pytest.mark.parametrize("page", ["workspace"], indirect=True)
def test_table_export(page):
    page.get_by_label("Search", exact=True).fill("NORTH")
    expect(page.get_by_text("1–2 of 3")).to_be_visible()
    page.get_by_role("combobox", name="Sort by").click(timeout=4000)
    page.get_by_role("option", name="Minutes").click(timeout=4000)
    cells = page.locator("tbody tr td:last-child")
    expect(cells).to_have_text(["9", "12"])
    page.get_by_role("button", name="Ascending").click()
    expect(cells).to_have_text(["35", "12"])
    with page.expect_download(timeout=5000) as download:
        page.get_by_role("button", name="Export JSON").click()
    assert download.value.suggested_filename == "table.json"
    assert [r["Minutes"] for r in json.loads(download.value.path().read_bytes())] == [
        35,
        12,
        9,
    ]
    page.evaluate("window.scrollTo(0,0)")
    capture(page, "workspace")
    page.set_viewport_size({"width": 390, "height": 844})
    expect(page.locator(".ok-grid .ok-card").first).to_be_visible()
    page.wait_for_function(
        "document.documentElement.scrollWidth <= innerWidth", timeout=3000
    )
    page.get_by_role("button", name="Workspace").click()
    expect(page.get_by_text("Dispatch", exact=True)).to_be_in_viewport()


@pytest.mark.parametrize("page", ["imports"], indirect=True)
def test_import_export(page):
    pytest.importorskip("openpyxl")
    import neskit as nk

    upload = page.locator('input[type="file"]')
    expected = [{"region": "North", "day": "Thu", "minutes": 22}]
    upload.set_input_files(
        {
            "name": "samples.json",
            "mimeType": "application/json",
            "buffer": json.dumps(expected).encode(),
        }
    )
    expect(page.get_by_role("cell", name="Thu")).to_be_visible()
    with page.expect_download(timeout=5000) as download:
        page.get_by_role("button", name="Export XLSX").click()
    data = download.value.path().read_bytes()
    assert nk.read_xlsx(data) == expected
    page.reload()
    upload.set_input_files(
        {"name": "table.xlsx", "mimeType": "application/octet-stream", "buffer": data}
    )
    expect(page.get_by_role("cell", name="Thu")).to_be_visible()
