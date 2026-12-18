"""Run from repository root with the locked benchmark environment."""

import json
import os
import re
import socket
import subprocess
import sys
import time
from importlib.metadata import requires, version
from pathlib import Path

import psutil
from packaging.requirements import Requirement
from playwright.sync_api import sync_playwright

cases = {
    "rawcounter": ("benchmarks/rawcounter.py", ""),
    "rawchat": ("benchmarks/rawchat.py", ""),
    "rawdashboard": ("benchmarks/rawdashboard.py", ""),
    "okcounter": ("examples/counter.py", ""),
    "okchat": ("examples/chat.py", ""),
    "okdashboard": ("examples/dashboard.py", ""),
    "nicegui": ("benchmarks/nice.py", ""),
    "streamlit": (
        "benchmarks/st.py",
        "-m streamlit run {} --server.headless=true --server.address=127.0.0.1 --server.port=8765 --browser.gatherUsageStats=false",
    ),
    "shiny": ("benchmarks/reactive.py", "-m shiny run --port 8765 {}"),
    "chainlit": (
        "benchmarks/chat.py",
        "-m chainlit run {} -h --host 127.0.0.1 --port 8765",
    ),
}
clock = time.perf_counter


def trial(browser, name, file, cmd):
    log = Path(".cache", name + ".log")
    args = (cmd or "{}").format(file).split()
    page = browser.new_page()
    page.set_default_timeout(12000)
    page.route(
        "**/*",
        lambda route: (
            route.continue_()
            if route.request.url.startswith("http://127.0.0.1:8765/")
            else route.abort()
        ),
    )
    frames = []
    page.on(
        "websocket", lambda ws: ws.on("framereceived", lambda _: frames.append(clock()))
    )
    start = clock()
    with log.open("w") as out:
        proc = subprocess.Popen(
            [sys.executable, *args],
            stdout=out,
            stderr=out,
            env={
                **os.environ,
                "CHAINLIT_NO_TELEMETRY": "true",
                "NESKIT_PORT": "8765",
                "PORT": "8765",
            },
        )
        try:
            while True:
                if proc.poll() is not None or clock() - start > 35:
                    raise RuntimeError(log)
                try:
                    with socket.create_connection(("127.0.0.1", 8765), timeout=0.1):
                        break
                except OSError:
                    time.sleep(0.025)
            ready = clock()
            page.goto("http://127.0.0.1:8765/", wait_until="domcontentloaded")
            chat = name.endswith("chat") or name == "chainlit"
            dashboard = name.endswith("dashboard")
            target = (
                page.locator(
                    "#chat-input,textarea,[contenteditable=true],input[type=text]"
                ).first
                if chat
                else page.get_by_text(
                    "Units sold: 18" if dashboard else "Count: 0", exact=True
                )
            )
            target.wait_for()
            first = clock()
            page.wait_for_timeout(1200)
            frames.clear()
            if dashboard:
                tick = clock()
                page.get_by_text("West", exact=True).click()
                page.get_by_text("Units sold: 8", exact=True).wait_for()
            elif chat:
                target.fill("test")
                tick = clock()
                target.press("Enter")
                page.get_by_text("Demo reply: test", exact=True).first.wait_for()
            else:
                button = page.get_by_role(
                    "button", name=re.compile("^increment$", re.I)
                )
                tick = clock()
                button.click()
                page.get_by_text("Count: 1", exact=True).wait_for()
            end = clock()
            dep = (
                "nicegui"
                if name.startswith("raw")
                else name
                if not name.startswith("ok")
                else "neskit"
            )
            row = dict(
                name=name,
                version=version(dep),
                loc=sum(bool(x.strip()) for x in Path(file).read_text().splitlines()),
                direct=sum(
                    not r.marker or r.marker.evaluate()
                    for r in map(Requirement, requires(dep) or [])
                ),
                listen_ms=round((ready - start) * 1000),
                visible_ms=round((first - start) * 1000),
                action_ms=round((end - tick) * 1000),
                received=len(frames),
                rss_MiB=round(psutil.Process(proc.pid).memory_info().rss / 2**20),
            )
            print(row, flush=True)
            if name in ("nicegui", "streamlit"):

                def click(label):
                    page.get_by_role(
                        "button", name=re.compile("^" + label + "$", re.I)
                    ).click()

                page.get_by_label("Name", exact=True).fill("Alex")
                click("Submit")
                page.get_by_text("Hello Alex").wait_for()
                page.get_by_text("West", exact=True).click()
                page.wait_for_timeout(500)
                page.get_by_label("Demo prompt", exact=True).fill("test")
                click("Send")
                page.get_by_text("Demo reply: test").wait_for()
                click("Run")
                page.wait_for_timeout(1400)
                click("Tool")
                click("Approve")
                page.get_by_text("5", exact=True).first.wait_for()
                row["flow"] = "A-E controls"
            return row
        except Exception as e:
            print(
                name, str(e)[:400], page.locator("body").inner_text()[:250], flush=True
            )
            return {"name": name, "error": str(e)[:200]}
        finally:
            page.context.close()
            proc.terminate()
            proc.wait(timeout=10)


if __name__ == "__main__":
    Path(".cache").mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", args=["--disable-gpu"])
        for name in sys.argv[1:] or cases:
            rows = [trial(browser, name, *cases[name]) for _ in range(2)]
            Path(f"benchmarks/{name}.json").write_text(
                json.dumps(rows, indent=2) + "\n"
            )
