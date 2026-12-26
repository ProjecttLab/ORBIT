"""Optional browser QA. Install Playwright and Chromium first, then run python tests/ui_check.py."""

import http.server
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_jobs import Stall

import brain
from app import Handler, Orbit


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
            fake.stall_timeout = 90
            threading.Thread(target=fake.serve_forever, daemon=True).start()
        httpd.app = app = Orbit(Path(folder))
        app.store.save(auto="0")
        httpd.host = "127.0.0.1:" + str(httpd.server_port)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page(viewport={"width": 1250, "height": 800})
        page.set_default_timeout(15000)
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

        def study_checks():
            start = time.monotonic()
            send("I want to learn Python in 30 days, 25 minutes a day")
            page.wait_for_selector(".roadmap")
            print(
                "Guided roadmap through UI",
                round(time.monotonic() - start, 3),
                "s",
                flush=True,
            )
            assert page.locator(".unit").count() == 10
            assert "30 days · 25 min/day" in page.inner_text(".schedule")
            if os.getenv("STUDY_SCREENSHOT"):
                page.screenshot(path=os.environ["STUDY_SCREENSHOT"])
            page.click(".unit[open] .check summary")
            page.wait_for_selector(".unit[open] .check p:visible")
            page.click('.unit[open] [data-study="mark"]')
            page.wait_for_selector(".count:has-text('1 of 10')")
            page.reload()
            page.wait_for_selector(".connected")
            click("study")
            page.click("[data-resume]")
            page.wait_for_selector(".count:has-text('1 of 10')")
            assert page.locator(".unit[open]").get_attribute("data-unit") == "1"
            click("study")
            page.click('[data-topic="SQL"]')
            page.fill("#days", "12")
            page.fill("#minutes", "40")
            page.click("#builder .primary")
            page.wait_for_selector(".goal h3:has-text('SQL')")
            assert "12 days · 40 min/day" in page.inner_text(".schedule")
            assert page.locator(".unit").count() == 6
            page.click('.unit[open] [data-study="quiz"]')
            page.wait_for_selector(".live")
            page.wait_for_selector(".bubble:has-text('Quiz me')")
            page.keyboard.press("Escape")
            page.wait_for_selector(".notice:has-text('Stopped')")
            remove("12-day")
            remove("learn Python")
            assert not app.store.plans()
            page.wait_for_selector("#welcome")
            if not real:
                fake.waiting.clear()
                fake.closed.clear()

        try:
            page.wait_for_selector(".connected")
            if not real:
                study_checks()
                send("Calculate 12.5% of 640")
                page.wait_for_selector(".reply:has-text('80')")
                page.wait_for_selector("text=Local calculator")
                remove("Calculate 12")
                _, tid = app.store.begin(0, "Code sample", "qwen3:1.7b")
                code = 'print("<test>")\nlast = None\nif last > 10:\n    print(last)'
                app.store.finish(tid, "```python\n" + code + "\n```", "done")
                page.reload()
                page.wait_for_selector(".connected")
                history_item("Code sample").locator("button").first.click()
                page.wait_for_selector(".snippet")
                assert page.inner_text(".snippet code") == code
                page.wait_for_selector(".code-warning:has-text('TypeError')")
                page.context.grant_permissions(["clipboard-read", "clipboard-write"])
                click("copyCode")
                page.wait_for_function(
                    "async value => await navigator.clipboard.readText() === value",
                    arg=code,
                )
                remove("Code sample")
                _, tid = app.store.begin(0, "Math sample", "qwen3:1.7b")
                app.store.finish(
                    tid,
                    r"Check $$\frac{5}{8} \times 100$$ and $5 to $12. Keep `$x^2$` in code. $$\href{https://example.org}{link}$$",
                    "done",
                )
                page.reload()
                page.wait_for_selector(".connected")
                history_item("Math sample").locator("button").first.click()
                page.wait_for_selector(".reply math mfrac")
                assert page.locator(".reply math").count() == 1
                assert not page.locator(".reply a").count()
                assert "$5 to $12" in page.inner_text(".reply")
                assert page.inner_text(".reply code") == "$x^2$"
                remove("Math sample")
                send("Trace binary search for 6 in [1, 4, 6, 10]. Include Java code.")
                page.wait_for_selector(".local-check:has-text('index 2 = 6')")
                page.keyboard.press("Escape")
                page.wait_for_selector(".notice:has-text('Stopped')")
                remove("Trace binary")
                fake.waiting.clear()
                fake.closed.clear()
                print("Local math and code copying passed", flush=True)
            click("settings")
            page.fill("#displayName", "Aman")
            click("saveName")
            page.wait_for_selector("#profileName:has-text('Aman')")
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
                send("Which planet is known as the Red Planet? Reply with one word.")
                page.wait_for_selector(".reply:has-text('Mars')", timeout=55000)
                assert page.evaluate("turns.at(-1).model") == "qwen3:1.7b"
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
