"""Verify the generated static documentation in a browser after a strict build."""

import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


class StaticHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def main():
    assert Path("site/index.html").is_file(), "Build with mkdocs build --strict"
    with ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(StaticHandler, directory="site")
    ) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(
                    channel=os.getenv("BROWSER_CHANNEL", "chrome"),
                    args=["--disable-gpu"],
                )
                page = browser.new_page(viewport={"width": 1280, "height": 920})
                page.set_default_timeout(5000)
                base = f"http://127.0.0.1:{server.server_port}/"
                page.goto(base)
                expect(
                    page.get_by_role("heading", name="API reference")
                ).to_be_visible()
                import neskit as nk
                from neskit.builder import python_source, restore
                from neskit.starters import source

                page.locator("#volume").fill("84")
                expect(page.locator("output[for=volume]")).to_have_text("84%")
                expect(page.locator("#live-level")).to_have_text("84")
                page.locator("#reset-volume").click()
                expect(page.locator("#volume")).to_have_value("65")
                expect(page.locator("#live-level")).to_have_text("65")
                page.locator("#target").fill("50")
                expect(page.locator(".bars div").first).to_contain_text("100")
                settings = page.locator(".properties")
                settings.get_by_role("button", name="1", exact=True).click()
                settings.get_by_role("button", name="Ocean").click()
                with page.expect_download() as design:
                    page.locator("#design-file").click()
                draft = restore(design.value.path().read_text())
                assert (draft.columns, draft.theme) == (1, "Ocean")
                assert draft.blocks[draft.blocks[-1].source - 1].value == "50"
                compile(python_source(draft), "sales-plan.py", "exec")
                cells = page.locator(".demo-cells")
                target = cells.locator("[data-uid=target]")
                target.evaluate(
                    "el=>el.scrollIntoView({block:'center',behavior:'instant'})"
                )
                page.locator('[data-add="counter"]').hover()
                page.mouse.down()
                try:
                    # Traverse the drop zone so Chromium dispatches dragover before release.
                    area = target.bounding_box()
                    assert area
                    page.mouse.move(area["x"] + 24, area["y"] + 24, steps=12)
                    page.mouse.move(area["x"] + 32, area["y"] + 32)
                    expect(cells.locator("[data-uid=target].drop")).to_be_visible()
                finally:
                    page.mouse.up()
                cells.get_by_text("Increment").click()
                page.locator("#block-width").fill("80")
                page.locator("#block-color").fill("#ddeeff")
                page.locator('[data-add="table"]').click()
                page.locator("#earlier").click()
                page.locator("#view-plan").click()
                with page.expect_download() as app_file:
                    page.locator("#plan-file").click()
                code = app_file.value.path().read_text()
                assert code == page.locator("#plan-code pre code").text_content()
                compile(code, "app.py", "exec")
                with page.expect_download() as updated:
                    page.locator("#design-file").click()
                blocks = restore(updated.value.path().read_text()).blocks
                assert [b.kind for b in blocks[2:]] == [
                    "counter",
                    "slider",
                    "table",
                    "chart",
                ]
                assert blocks[2].value == "25"
                assert (blocks[2].style.width, blocks[2].style.background) == (
                    80,
                    "#ddeeff",
                )
                assert blocks[-1].source == 4
                page.locator("#remove-block").click()
                expect(cells.locator(".sample-head")).to_have_count(0)
                page.locator("#reset-plan").click()
                expect(cells.locator(".grip")).to_have_count(2)
                expect(page.locator("#target")).to_have_value("75")
                for app in ("table", "dashboard", "finance", "crm"):
                    with page.expect_download() as example:
                        page.locator(f'.app-files a[href="downloads/{app}.py"]').click()
                    assert example.value.path().read_text() == source(app)

                links = page.locator(".nk-entry a")
                assert sorted(links.all_text_contents()) == sorted(
                    f"nk.{name}" for name in nk.__all__
                )
                if os.getenv("CAPTURE"):
                    page.screenshot(path="research/overview.png")
                page.locator(".explore").click()
                expect(page.locator(".nk-find")).to_be_in_viewport()
                page.locator(".nk-add").click()
                expect(page.locator(".nk-demo output").first).to_have_text("1")
                page.keyboard.press("/")
                search = page.get_by_label("Filter API")
                expect(search).to_be_focused()
                search.fill("ползунок")
                expect(page.locator(".nk-entry:visible")).to_have_count(1)
                page.get_by_role("link", name="nk.slider", exact=True).click()
                expect(page.get_by_role("heading", name="nk.slider")).to_be_visible()
                page.get_by_role("slider").press("ArrowRight")
                expect(page.locator(".nk-demo output")).to_have_text("66")
                page.get_by_label("Step", exact=True).fill("10")
                expect(page.locator(".download")).to_have_attribute(
                    "aria-disabled", "true"
                )
                page.get_by_label("Start", exact=True).fill("40")
                page.get_by_label("Label", exact=True).fill('Громкость "A"')
                expect(page.get_by_role("slider")).to_have_value("40")
                with page.expect_download() as customized:
                    page.get_by_role("link", name="Download app.py").click()
                script = customized.value.path().read_text()
                compile(script, "app.py", "exec")
                assert (
                    'nk.slider("Громкость \\"A\\"", 0, 100, value=40, step=10)'
                    in script
                )
                page.get_by_role("button", name="Reset defaults").click()
                expect(page.get_by_role("slider")).to_have_value("65")
                expect(page.locator("pre").last).to_contain_text("app.run()")
                with page.expect_download() as sample:
                    page.get_by_role("link", name="Download app.py").click()
                assert (
                    sample.value.path().read_text().strip()
                    == page.locator("pre code").last.inner_text().strip()
                )
                page.goto(base)
                page.get_by_role("button", name="Data", exact=True).click()
                expect(page.locator(".nk-section:visible")).to_have_count(1)
                expect(page.get_by_role("link", name="nk.table")).to_be_visible()
                page.get_by_role("button", name="All", exact=True).click()
                page.get_by_role("button", name="AI chat").click()
                expect(
                    page.get_by_alt_text("Model playground", exact=False)
                ).to_be_visible()
                page.get_by_role("link", name="Browse templates").click()
                field = page.get_by_label("Filter starters")
                field.fill("nk.tabs")
                expect(page.locator(".ok-starter:visible")).to_have_count(1)
                page.locator(".ok-starter:visible summary").click()
                expect(page.locator(".ok-starter:visible details")).to_contain_text(
                    "nk.modal"
                )
                with page.expect_download() as downloaded:
                    page.get_by_role("link", name="Download layout.py").click()
                from neskit.starters import CATALOG

                assert downloaded.value.path().read_text() == source("layout")
                field.fill("nothing-matches-this")
                expect(page.get_by_text("No matches.", exact=False)).to_be_visible()
                field.fill("")
                expect(page.locator(".ok-starter:visible")).to_have_count(len(CATALOG))
                page.goto(base)
                page.get_by_role("link", name="Get started", exact=True).filter(
                    visible=True
                ).last.click()
                expect(
                    page.get_by_role("heading", name="First application")
                ).to_be_visible()
                expect(
                    page.get_by_role("button", name="Copy to clipboard").first
                ).to_be_attached()
                page.get_by_role("textbox", name="Search").fill("csv_upload")
                page.locator('#matches a[href*="API_SPEC"]').filter(
                    has_text="Python API"
                ).first.click()
                expect(
                    page.get_by_role("heading", name=f"Python API · {nk.__version__}")
                ).to_be_visible()
                page.goto(base + "roadmap/")
                page.locator(".locale").click()
                expect(page.locator("html")).to_have_attribute("lang", "ru")
                page.get_by_label("Все этапы").select_option("a15")
                page.locator(".map-tools button").click()
                expect(page.locator(".roadmap details[open]:visible")).to_have_count(3)
                page.locator('#F01 a[href="#D03"]').click()
                expect(page.locator("#D03[open]")).to_be_in_viewport()
                page.get_by_label("Найти задачу").fill("SQLite")
                expect(page.locator("#B05")).to_be_visible()
                page.set_viewport_size({"width": 390, "height": 844})
                page.get_by_role("link", name="English", exact=True).click()
                expect(page.locator("html")).to_have_attribute("lang", "en")
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= innerWidth"
                )
                page.goto(base)
                page.locator('.mast a[href="#reference"]').click()
                expect(page.locator(".nk-find")).to_be_in_viewport()
                page.get_by_role("button", name="Toggle color theme").click()
                expect(page.locator("html")).not_to_have_attribute("data-light", "")
                page.get_by_role("button", name="Navigation").click()
                page.get_by_role("link", name="Starter gallery", exact=True).click()
                expect(
                    page.get_by_role("heading", name="Starter gallery")
                ).to_be_visible()
                expect(page.locator("html")).not_to_have_attribute("data-light", "")
                page.goto(base)
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= innerWidth"
                )
                for path, language in (("ru", "ru"), ("builder", "en")):
                    page.goto(f"{base}{path}/#workshop")
                    demo = page.locator(".workshop")
                    expect(demo.locator("output")).to_have_text("24")
                    demo.locator("[data-group]").click()
                    expect(demo.locator("output")).to_have_text("64")
                    demo.locator("input").first.fill("10")
                    expect(demo.locator("output")).to_have_text("40")
                    expect(demo.locator("[data-note]")).to_contain_text("10")
                    assert page.evaluate(
                        "document.documentElement.scrollWidth <= innerWidth"
                    )
                    demo.locator("[data-reset]").click()
                    expect(demo.locator("[data-note]")).to_be_hidden()
                    expect(demo.locator("output")).to_have_text("24")
                    with page.expect_download() as design:
                        demo.get_by_text("draft.json", exact=False).click()
                    workshop = restore(design.value.path().read_text())
                    assert workshop.language == language
                    with page.expect_download() as script:
                        demo.get_by_text("app.py", exact=False).click()
                    assert script.value.path().read_text() == python_source(workshop)
                browser.close()
                print(
                    "Docs: SDK catalog, demos, gallery, CLI, search and mobile width OK"
                )
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
