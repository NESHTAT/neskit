"""Local SDK baseline: wall clock through browser, not a server-only benchmark."""

import json
import os
import platform
import signal
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path
from statistics import median, quantiles

import psutil
from playwright.sync_api import expect, sync_playwright

clock = time.perf_counter


@contextmanager
def serve(name, *, script=None, env=None):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    start = clock()
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "neskit",
            "run",
            script or f"examples/{name}.py",
            "--port",
            str(port),
        ],
        env=env,
    )
    try:
        while True:
            assert proc.poll() is None and clock() - start < 20
            try:
                with socket.create_connection(("127.0.0.1", port), 0.1):
                    break
            except OSError:
                time.sleep(0.025)
        yield f"http://127.0.0.1:{port}/", psutil.Process(proc.pid), start
    finally:
        proc.send_signal(signal.SIGINT)
        assert proc.wait(timeout=10) == 0


def counter(browser):
    with serve("counter") as (url, process, start):
        listen_ms = round((clock() - start) * 1000)
        page = browser.new_page()
        connections = []
        frames = []

        def intercept(ws):
            server = ws.connect_to_server()
            connections.append((ws, server))

            def forward(data):
                frames.append(len(data.encode() if isinstance(data, str) else data))
                ws.send(data)

            server.on_message(forward)

        page.route_web_socket("**/_nicegui_ws/**", intercept)
        page.goto(url)
        expect(page.get_by_text("Count: 0")).to_be_visible()
        visible_ms = round((clock() - start) * 1000)
        page.wait_for_function("document.querySelector('.q-btn') !== null")
        resources = page.evaluate("""performance.getEntriesByType('resource')
            .filter(r => /\\.(m?js|css)(\\?|$)/.test(r.name))
            .map(r => ({encoded:r.encodedBodySize, decoded:r.decodedBodySize}))""")
        rss_one = process.memory_info().rss
        others = [browser.new_page() for _ in range(7)]
        for other in others:
            other.goto(url)
            expect(other.get_by_text("Count: 0")).to_be_visible()
        rss_eight = process.memory_info().rss
        button = page.get_by_role("button", name="Increment")
        samples = []
        for i in range(1, 31):
            frames.clear()
            tick = clock()
            button.click()
            page.get_by_text(f"Count: {i}", exact=True).wait_for()
            samples.append(
                {
                    "ms": round((clock() - tick) * 1000, 1),
                    "frames": len(frames),
                    "bytes": sum(frames),
                }
            )
        for other in others:
            expect(other.get_by_text("Count: 0")).to_be_visible()
        tick = clock()
        client, server = connections[0]
        client.close(code=1001)
        server.close(code=1001)
        while len(connections) < 2:
            assert clock() - tick < 8
            page.wait_for_timeout(25)
        button.click()
        page.get_by_text("Count: 31").wait_for(timeout=5000)
        restored = round((clock() - tick) * 1000)
        for tab in [page, *others]:
            tab.context.close()
        times = [s["ms"] for s in samples]
        return {
            "listen_ms": listen_ms,
            "visible_ms": visible_ms,
            "js_css_encoded_bytes": sum(r["encoded"] for r in resources),
            "js_css_decoded_bytes": sum(r["decoded"] for r in resources),
            "rss_1_bytes": rss_one,
            "rss_8_bytes": rss_eight,
            "click_median_ms": median(times),
            "click_p95_inclusive_ms": round(
                quantiles(times, n=100, method="inclusive")[94], 1
            ),
            "reconnect_and_click_ms": restored,
            "samples": samples,
        }


def stream(browser):
    with serve("chat") as (url, _, _start):
        page = browser.new_page()
        page.goto(url)
        samples = []
        for i in range(5):
            prompt = f"trial-{i}"
            page.get_by_label("Message").fill(prompt)
            page.get_by_role("log").evaluate("""el => {
                window.first=null; window.done=null;
                const observer=new MutationObserver(()=>{
                    const answer=el.lastElementChild?.lastElementChild?.textContent || "";
                    if(answer.startsWith("Demo ") && window.first===null)
                        window.first=performance.now()-window.t0;
                    if(answer.startsWith("Demo reply: trial-")) {
                        window.done=performance.now()-window.t0;
                        observer.disconnect();
                    }
                });
                observer.observe(el,{childList:true,characterData:true,subtree:true});
                window.addEventListener("keydown",()=>window.t0=performance.now(),{once:true,capture:true})
            }""")
            page.get_by_label("Message").press("Enter")
            page.get_by_text(f"Demo reply: {prompt}", exact=True).wait_for()
            page.wait_for_function(
                "window.first > 0 && window.done > window.first", timeout=3000
            )
            samples.append(
                page.evaluate(
                    "({first_ms:Math.round(window.first),end_ms:Math.round(window.done)})"
                )
            )
        page.context.close()
        return samples


if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel=os.getenv("BROWSER_CHANNEL", "chrome"), args=["--disable-gpu"]
        )
        report = {
            "sdk": version("neskit"),
            "python": platform.python_version(),
            "chrome": browser.version,
            "machine": platform.machine(),
            "counter": [counter(browser) for _ in range(2)],
            "chat": stream(browser),
        }
        browser.close()
    destination = Path("benchmarks") / f"local-{report['sdk']}.json"
    destination.write_text(json.dumps(report, indent=2) + "\n")
    print(destination)
