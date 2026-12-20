"""Optional browser QA. Install Playwright and Chromium first, then run python tests/ui_check.py."""

import os
import sys
import tempfile
import threading
import time
import http.server
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import Handler, Orbit
import brain
from test_jobs import Stall


class FakeOllama(Stall):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"models":[{"name":"qwen3:1.7b"}]}')


def run(real=False):
    with (
        tempfile.TemporaryDirectory() as folder,
        http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as httpd,
        http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama) as fake,
        sync_playwright() as pw,
    ):
        if not real:
            brain.PORT = fake.server_port
            fake.waiting = threading.Event()
            fake.closed = threading.Event()
            fake.partial = False
            threading.Thread(target=fake.serve_forever, daemon=True).start()
        httpd.app = app = Orbit(Path(folder))
        app.store.save(auto="0")
        httpd.host = "127.0.0.1:" + str(httpd.server_port)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page(viewport=dict(width=1250, height=800))
        page.set_default_timeout(10000)
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.on("console", lambda msg: print(msg.text) if msg.type == "error" else None)
        page.goto("http://" + httpd.host + "/#" + app.token)

        def click(name):
            page.locator('[data-act="' + name + '"]:visible').first.click()

        def send(text):
            page.fill("#prompt", text)
            page.press("#prompt", "Enter")

        def history_item(text):
            return page.locator("#history .history").filter(has_text=text).first

        def remove(title):
            history_item(title).locator('[data-act="edit"]').click()
            click("confirmDelete")
            click("delete")
            history_item(title).wait_for(state="hidden")

        try:
            page.wait_for_selector(".connected")
            start = time.monotonic()
            send("hello")
            page.wait_for_selector(".reply:has-text('Hello, Aman')")
            print(
                "Greeting through UI",
                round(time.monotonic() - start, 3),
                "s",
                flush=True,
            )
            click("new")
            send("List 500 planets with details")
            page.wait_for_selector(".live")
            if not real:
                assert fake.waiting.wait(2)
            page.fill("#prompt", "saved draft")
            click("settings")
            page.locator("#learn").click()
            click("close")
            click("new")
            page.wait_for_selector("#welcome")
            remove("hello")
            send("hi")
            page.wait_for_selector(".reply:has-text('Hello, Aman')")
            click("new")
            send("Waiting in queue")
            page.wait_for_selector(".live:has-text('Queued')")
            remove("Waiting in queue")
            history_item("500 planets").locator("button").first.click()
            page.wait_for_selector(".live")
            assert page.input_value("#prompt") == "saved draft"
            start = time.monotonic()
            page.click("#send")
            page.wait_for_selector(".notice:has-text('Stopped')")
            print(
                "Stop through UI", round(time.monotonic() - start, 3), "s", flush=True
            )
            assert page.input_value("#prompt") == "saved draft"
            if not real:
                assert fake.closed.wait(2)
                fake.partial = True
            send("Describe 200 galaxies")
            page.wait_for_selector("#stream:not(:empty)", timeout=55000)
            if os.getenv("QA_SCREENSHOT"):
                page.screenshot(path=os.environ["QA_SCREENSHOT"])
            remove("500 planets")
            page.wait_for_selector("#welcome")
            assert len(app.store.snapshot()["chats"]) == 1
            assert not app.jobs.items
            if not real:
                send("A second stalled question")
                page.wait_for_selector("#stream:not(:empty)")
                page.fill("#prompt", "hello, Orbit!")
                click("replace")
                page.wait_for_selector(".reply:has-text('Hello, Aman')")
                assert not app.jobs.items
                click("new")
                send("Another test of Escape")
                page.wait_for_selector(".live")
                page.keyboard.press("Escape")
                page.wait_for_selector(".notice:has-text('Stopped')")
                click("bench")
                click("run")
                page.wait_for_selector("#tasks")
                click("close")
                click("new")
                click("tasks")
                click("stop")
                page.wait_for_selector("#tasks", state="hidden")
                click("close")
            else:
                send("What is 2 + 2? Reply with one number.")
                page.wait_for_selector(".reply:has-text('4')", timeout=55000)
                print("Real model answer:", page.inner_text(".reply"))
            assert not errors, errors
            print("Passed", flush=True)
        except Exception:
            print(page.locator("body").inner_text(), errors, flush=True)
            raise
        finally:
            app.jobs.close()
            browser.close()
            httpd.shutdown()
            if not real:
                fake.shutdown()


if __name__ == "__main__":
    run("--real" in sys.argv)
