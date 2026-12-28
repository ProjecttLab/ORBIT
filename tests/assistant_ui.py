"""Assistant UI acceptance. All files, clocks and the speech bridge are test fixtures."""

import http.server
import os
import sys
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import deskfiles
from app import Handler, Orbit


def run():
    with (
        tempfile.TemporaryDirectory() as data,
        sync_playwright() as pw,
        http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server,
        patch("brain.installed", return_value=["qwen3:1.7b"]),
        patch("computer.launch") as launch,
    ):
        root = Path(data)
        folders = {k: root / v for k, v in deskfiles.FOLDERS.items()}
        for folder in folders.values():
            folder.mkdir()
        server.app = app = Orbit(root, roots=folders)
        app.store.save(auto="0")
        (folders["downloads"] / "report.pdf").write_text("local fixture")
        server.host = f"127.0.0.1:{server.server_port}"
        threading.Thread(target=server.serve_forever, daemon=True).start()
        b = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = b.new_page(viewport={"width": 1240, "height": 820})
        page.set_default_timeout(16000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.add_init_script(
            """window.bridgeMessages=[];window.chrome.webview={postMessage:s=>window.bridgeMessages.push(s),addEventListener:(_,cb)=>{window.testVoice=s=>cb({data:s})}}"""
        )

        def snap(name):
            if os.getenv("ORBIT_UI"):
                page.screenshot(path=os.path.join(os.getenv("ORBIT_UI"), name + ".png"))

        def desk(name):
            page.locator('[data-desk="' + name + '"]:visible').first.click()

        def send(text):
            page.fill("#prompt", text)
            page.press("#prompt", "Enter")

        def wait(text):
            page.locator(".reply").filter(has_text=text).last.wait_for()

        def confirm():
            page.wait_for_selector("#review")
            desk("run")
            page.wait_for_selector("dialog", state="hidden")

        try:
            page.goto("http://" + server.host + "/#" + app.token)
            page.wait_for_selector(".shortcut", state="attached")
            snap("auto")
            page.click('[data-act="settings"]')
            desk("startup")
            assert page.evaluate("bridgeMessages.at(-1)==='startupOn'")
            page.evaluate("testVoice('options:1,1,0,0,1,1,0,1,1')")
            assert (
                page.locator('[data-desk="startup"]').get_attribute("aria-checked")
                == "true"
            )
            assert page.locator("#startupWarning").is_visible()
            desk("startupSettings")
            assert page.evaluate("bridgeMessages.at(-1)==='startupSettings'")
            page.evaluate("testVoice('options:1,1,0,0,1,1,0,1,0')")
            assert not page.locator("#startupWarning").is_visible()
            desk("startup")
            assert page.evaluate("bridgeMessages.at(-1)==='startupOff'")
            page.evaluate("testVoice('options:0,0,0,0,0,0,0,0,0')")
            page.keyboard.press("Escape")
            page.click('[data-route="assistant"]')
            page.wait_for_selector("#deskShortcuts")
            snap("assistant")
            page.click("#wakeBadge")
            page.wait_for_selector("#voiceStart")
            snap("voice")
            page.click("#mySpellings summary")
            page.fill("#wordHeard", "Ammon")
            page.fill("#wordUse", "Aman")
            desk("saveSpelling")
            page.wait_for_selector("#savedSpellings button")
            assert "ammon → Aman" in page.inner_text("#savedSpellings")
            desk("forgetSpelling")
            page.wait_for_selector("#savedSpellings button", state="detached")
            page.click("#mySpellings summary")
            desk("whisper")
            assert page.evaluate("bridgeMessages.at(-1)==='whisperOn'")
            page.evaluate("testVoice('voiceState:whisper');testVoice('download:159')")
            assert "159" in page.inner_text("#voiceInfo")
            desk("cancelVoice")
            assert page.evaluate("bridgeMessages.at(-1)==='cancelEnhance'")
            page.evaluate("testVoice('voiceState:off');testVoice('options:0,0,0,0,1,1,0,1,0,0,1,1,1,1')")
            assert page.locator("[data-desk=whisper]").get_attribute("aria-checked") == "true"
            assert page.locator("[data-desk=enhance]").get_attribute("aria-checked") == "false"
            desk("whisper")
            assert page.evaluate("bridgeMessages.at(-1)==='whisperOff'")
            page.evaluate("testVoice('options:0,0,0,0,0,0,0,0,0')")
            page.evaluate("""testVoice('speakers:{"names":["A","B"],"selected":"A"}')""")
            assert page.input_value("#orbitSpeaker") == "A"
            page.select_option("#orbitSpeaker", "B")
            assert page.evaluate("bridgeMessages.at(-1)==='speaker:B'")
            desk("sampleVoice")
            assert page.evaluate("bridgeMessages.at(-1)==='sampleVoice'")
            ask = page.locator('[data-desk="askBeforeOpening"]')
            assert ask.get_attribute("aria-checked") == "false"
            desk("askBeforeOpening")
            assert page.evaluate("bridgeMessages.at(-1)==='askBeforeOpeningOn'")
            page.evaluate("testVoice('options:0,0,1,0,1,1,0,1,0,0,0,1,0,0,1')")
            assert ask.get_attribute("aria-checked") == "true"
            desk("askBeforeOpening")
            assert page.evaluate("bridgeMessages.at(-1)==='askBeforeOpeningOff'")
            page.evaluate("testVoice('options:0,0,1,0,1,1,0,1,0,0,0,1,0,0,0');testVoice('voiceState:readback')")
            assert ask.is_disabled()
            assert "gold ring" not in page.inner_text("#voiceInfo")
            page.evaluate("testVoice('voiceState:armed')")
            desk("readBack")
            assert page.evaluate("bridgeMessages.at(-1)==='readBackOff'")
            page.evaluate("testVoice('heardText:open brave');testVoice('voiceState:confirming')")
            assert page.inner_text("#finalText") == "open brave"
            assert not page.input_value("#prompt")
            desk("cancelTurn")
            assert page.evaluate("bridgeMessages.at(-1)==='stopListening'")
            page.evaluate("testVoice('voiceState:off')")
            launch.assert_not_called()
            desk("enhance")
            assert page.evaluate("bridgeMessages.at(-1)==='enhanceOn'")
            page.evaluate("testVoice('voiceState:enhance');testVoice('download:95')")
            assert "95" in page.inner_text("#voiceInfo")
            desk("cancelVoice")
            assert page.evaluate("bridgeMessages.at(-1)==='cancelEnhance'")
            page.evaluate(
                "testVoice('voiceState:off');testVoice('options:0,0,0,0,1,1,0,1,0,1,1')"
            )
            assert (
                page.locator("[data-desk=enhance]").get_attribute("aria-checked")
                == "true"
            )
            desk("enhance")
            assert page.evaluate("bridgeMessages.at(-1)==='enhanceOff'")
            desk("testMic")
            assert page.evaluate("bridgeMessages.includes('testMic')")
            page.evaluate("testVoice('voiceState:meter');testVoice('level:72')")
            assert page.locator("#micLevel").evaluate("el=>el.value") == 72
            page.evaluate("testVoice('tested:72');testVoice('voiceState:off')")
            assert "Audio detected" in page.inner_text("#voiceStatus")
            desk("voiceStart")
            assert page.evaluate(
                "bridgeMessages.slice(-2).join(',')==='startupOn,enableWake'"
            )
            page.evaluate("testVoice('voiceState:install');testVoice('download:32')")
            assert "32" in page.inner_text("#voiceInfo")
            page.evaluate(
                "testVoice('options:1,1,1,0,1,1,0,1');testVoice('voiceState:armed');testVoice('level:48')"
            )
            assert (
                page.locator("[data-desk=startup]").get_attribute("aria-checked")
                == "true"
            )
            assert "Listening" in page.inner_text("#voiceTitle")
            snap("armed")
            page.evaluate(
                "testVoice('heardWake');testVoice('voiceState:dictating');testVoice('listen');testVoice('partial:open cal')"
            )
            assert "open cal" in page.inner_text("#voicePreview")
            assert not page.input_value("#prompt")
            page.evaluate(
                "testVoice('refining');testVoice('alternate:the calculator');testVoice('dictation:open calculator');testVoice('idle');testVoice('voiceState:armed')"
            )
            assert page.locator("#voicePreview").is_hidden()
            assert page.input_value("#prompt") == "open calculator"
            page.click("#wakeBadge")
            page.click("#firstPass summary")
            assert page.inner_text("#firstText") == "the calculator"
            desk("original")
            assert page.input_value("#prompt") == "the calculator"
            assert not page.locator("#review").count()
            launch.assert_not_called()
            page.evaluate(
                "testVoice('voiceState:fault');testVoice('voiceError:Check your microphone')"
            )
            page.click("#wakeBadge")
            assert page.inner_text("#voiceIssue") == "Check your microphone"
            desk("retryVoice")
            assert page.evaluate("bridgeMessages.includes('retryVoice')")
            desk("wake")
            desk("startup")
            assert page.evaluate(
                "bridgeMessages.slice(-2).join(',')==='disableWake,startupOff'"
            )
            page.evaluate(
                "testVoice('options:0,0,0,0,1,1,0,1');testVoice('voiceState:off')"
            )
            page.keyboard.press("Escape")
            page.fill("#prompt", "")
            desk("ai")
            page.fill("#aiRequest", "I need a text editor")

            def draft(model, messages, emit, stop, **kwargs):
                emit('{"commands":["Open Notepad"]}')

            with (
                patch("brain.installed", return_value=["qwen3:1.7b"]),
                patch("brain.stream", side_effect=draft),
            ):
                desk("suggest")
                page.wait_for_selector("#proposal")
            assert page.input_value("#proposal") == "Open Notepad"
            page.fill("#proposal", "Open Calculator")
            desk("reviewProposal")
            page.wait_for_selector("#review")
            assert "Calculator" in page.inner_text("#review")
            desk("dismiss")
            launch.assert_not_called()
            page.fill("#prompt", "")
            page.set_viewport_size({"width": 720, "height": 520})
            snap("small")
            assert page.evaluate("document.body.scrollWidth <= window.innerWidth")
            page.set_viewport_size({"width": 1240, "height": 820})
            send(
                "Open VS Code then open GitHub then remind me in 30 minutes to stretch"
            )
            page.wait_for_selector("#review")
            assert page.locator("#review li").count() == 3
            snap("review")
            page.keyboard.press("Escape")
            launch.assert_not_called()
            assert "VS Code" in page.input_value("#prompt")
            send("Open Calculator then create a Python project called First")
            confirm()
            wait("Created")
            assert (folders["desktop"] / "First" / "main.py").exists()
            launch.assert_called_once_with("app", "calculator")
            send("Find my report")
            confirm()
            wait("report.pdf")
            desk("reveal")
            assert launch.call_args.args[0] == "reveal"
            send("Organize my downloads")
            confirm()
            wait("Moved 1")
            desk("menu")
            desk("undo")
            confirm()
            wait("Restored 1")
            assert (folders["downloads"] / "report.pdf").exists()
            send("Open notepad then open Google")
            desk("save")
            page.fill("#routineName", "Office")
            desk("saveRoutine")
            desk("useRoutine")
            page.wait_for_selector("#review")
            assert launch.call_count == 2
            desk("dismiss")
            desk("timers")
            page.fill("#reminderText", "Revise")
            page.select_option("#when", "daily")
            desk("setTimer")
            confirm()
            wait("repeats daily")
            with app.store.db() as db:
                db.execute("UPDATE reminders SET due=1")
            page.evaluate("testVoice('tick')")
            page.wait_for_selector("#alertBar:visible")
            desk("snooze")
            page.wait_for_selector("#alertBar", state="hidden")
            page.click('[data-act="new"]')
            page.click('[data-route="auto"]')
            page.fill("#prompt", "")
            desk("mic")
            assert page.evaluate("bridgeMessages.includes('dictate')")
            page.evaluate(
                "testVoice('listen');testVoice('idle');testVoice('dictation:Open Notepad')"
            )
            assert page.input_value("#prompt") == "Open Notepad"
            assert launch.call_count == 2
            page.press("#prompt", "Enter")
            page.wait_for_selector("#review")
            desk("dismiss")
            page.click('[data-route="chat"]')
            desk("menu")
            page.click('dialog [data-desk="voice"]')
            desk("read")
            page.keyboard.press("Escape")
            send("hello")
            wait("Hello")
            page.wait_for_function("bridgeMessages.some(m=>m.startsWith('say:Hello'))")
            page.evaluate("bridgeMessages.length=0")
            desk("speak")
            assert page.evaluate("bridgeMessages.some(m=>m.startsWith('say:Hello'))")
            assert not errors, errors
            print(
                "Passed routes, voice bridge, previews, multi-step execution, search, undo, routines and alerts"
            )
        except Exception:
            print(errors, page.inner_text("body")[-1100:])
            snap("ui-error")
            raise
        finally:
            app.jobs.close()
            b.close()
            server.shutdown()


if __name__ == "__main__":
    run()
