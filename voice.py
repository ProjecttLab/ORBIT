"""Private voice worker. No audio files, network access only in explicit pack setup."""

import ctypes as c
import hashlib
import json
import os
import queue
import re
import shutil
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile
from contextlib import ExitStack
from pathlib import Path

BASE = Path(os.environ.get("LOCALAPPDATA", ".")) / "ORBIT" / "Speech"
PACK = BASE / "en-1"
MODEL = "vosk-model-small-en-us-0.15"
LIBS = ("libgcc_s_seh-1.dll", "libwinpthread-1.dll", "libstdc++-6.dll", "libvosk.dll")
DOWNLOADS = (
    (
        "https://files.pythonhosted.org/packages/c0/4c/deb0861f7da9696f8a255f1731bb73e9412cca29c4b3888a3fcb2a930a59/vosk-0.3.45-py3-none-win_amd64.whl",
        "6994ddc68556c7e5730c3b6f6bad13320e3519b13ce3ed2aa25a86724e7c10ac",
    ),
    (
        "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip",
        "30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498",
    ),
)
GRAMMAR = [
    "hey orbit",
    "hi orbit",
    "okay orbit",
    "hey robert",
    "hey or",
    "[unk]",
    "open calculator",
    "the earth is in orbit",
    "hello there",
]
PHRASES = frozenset(GRAMMAR[:3])
# Run a second small grammar for short, frequently misheard computer commands.
# A command is always just draft text.
SHORT = [
    "open calculator",
    "open notepad",
    "open downloads",
    "open settings",
    "open documents",
    "open google",
    "open youtube",
    "open chrome",
    "open paint",
    "open file explorer",
    "open bluetooth settings",
    "volume up",
    "volume down",
    "take a screenshot",
    "system status",
    "check battery",
    "open pictures",
    "open desktop",
    "open edge",
    "find my resume",
    "next track",
    "previous track",
]
RATE = 16000


def send(event, value=""):
    print(
        event
        + (
            ":" + str(value).replace("\r", " ").replace("\n", " ")
            if value != ""
            else ""
        ),
        flush=True,
    )


def download(url, digest, dest, previous):
    h = hashlib.sha256()
    with urllib.request.urlopen(url, timeout=40) as response, dest.open("xb") as f:
        if not response.geturl().startswith("https://"):
            raise ValueError("Insecure download")
        last = 0
        while block := response.read(262144):
            f.write(block)
            if f.tell() > 50_000_000:
                raise ValueError("Unexpected file size")
            h.update(block)
            mb = (previous + f.tell()) // 1_000_000
            if mb != last:
                last = mb
                send("download", mb)
    if h.hexdigest() != digest:
        raise ValueError("Voice pack checksum failed")
    return dest.stat().st_size


def install():
    # Install both pinned upstream archives in one atomic directory rename.
    BASE.mkdir(parents=True, exist_ok=True)
    if (PACK / "ready").exists():
        return
    with tempfile.TemporaryDirectory(dir=BASE, prefix="download-") as tmp:
        build = Path(tmp) / "pack"
        build.mkdir()
        size = 0
        for i, (url, digest) in enumerate(DOWNLOADS):
            archive = Path(tmp) / str(i)
            size += download(url, digest, archive, size)
            with zipfile.ZipFile(archive) as z:
                for info in z.infolist():
                    name = info.filename
                    if info.is_dir():
                        continue
                    if i == 0:
                        if name not in {"vosk/" + lib for lib in LIBS}:
                            continue
                    elif not name.startswith(MODEL + "/"):
                        continue
                    target = (build / name).resolve()
                    if not target.is_relative_to(build.resolve()):
                        raise ValueError("Invalid voice pack")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(info) as src, target.open("xb") as dest:
                        shutil.copyfileobj(src, dest)
        for lib in LIBS:
            if not (build / "vosk" / lib).is_file():
                raise ValueError("Missing library")
        if not (build / MODEL / "am" / "final.mdl").is_file():
            raise ValueError("Missing model")
        (build / "ready").write_text("1", encoding="ascii")
        build.rename(PACK)


class Vosk:
    """Use the pinned C API directly, with no pip or Python ABI requirements."""

    def __init__(self, root=PACK):
        win = os.name == "nt"
        folder = (root / "vosk").resolve()
        # The model loader expects a narrow path. Keep its relative name ASCII.
        self.path = str(root.resolve())
        with ExitStack() as stack:
            if win:
                stack.enter_context(os.add_dll_directory(str(folder)))
            self.lib = c.CDLL(str(folder / ("libvosk.dll" if win else "libvosk.so")))
        ptr, txt, num = c.c_void_p, c.c_char_p, c.c_int

        def method(name, ret, *args):
            f = getattr(self.lib, "vosk_" + name)
            f.argtypes = args
            f.restype = ret
            return f

        method("set_log_level", None, num)(-1)
        self.new = method("recognizer_new", ptr, ptr, c.c_float)
        self.grammar = method("recognizer_new_grm", ptr, ptr, c.c_float, txt)
        self.process = method("recognizer_accept_waveform", num, ptr, txt, num)
        self.result = method("recognizer_result", txt, ptr)
        self.partial = method("recognizer_partial_result", txt, ptr)
        self.final = method("recognizer_final_result", txt, ptr)
        self.reset = method("recognizer_reset", None, ptr)
        self.free = method("recognizer_free", None, ptr)
        self.release = method("model_free", None, ptr)
        old = os.getcwd()
        try:
            os.chdir(self.path)
            self.model = method("model_new", ptr, txt)(MODEL.encode())
        finally:
            os.chdir(old)
        if not self.model:
            raise ValueError("Model unavailable")
        self.wake = self.grammar(self.model, RATE, json.dumps(GRAMMAR).encode())
        self.short = self.grammar(
            self.model, RATE, json.dumps(SHORT + ["[unk]"]).encode()
        )
        self.dictation = self.new(self.model, RATE)
        if not self.wake or not self.dictation or not self.short:
            raise ValueError("Recognizer unavailable")

    def decode(self, rec, block):
        status = self.process(rec, block, len(block))
        if status < 0:
            raise ValueError("Recognition error")
        if status:
            return True, json.loads(self.result(rec)).get("text", "").strip()
        return False, json.loads(self.partial(rec)).get("partial", "").strip()

    def close(self):
        self.free(self.short)
        self.free(self.dictation)
        self.free(self.wake)
        self.release(self.model)


class Format(c.Structure):
    _pack_ = 2
    _fields_ = [
        ("format", c.c_uint16),
        ("channels", c.c_uint16),
        ("rate", c.c_uint32),
        ("bytes", c.c_uint32),
        ("alignment", c.c_uint16),
        ("bits", c.c_uint16),
        ("size", c.c_uint16),
    ]


class Header(c.Structure):
    _fields_ = [
        ("data", c.c_void_p),
        ("length", c.c_uint32),
        ("recorded", c.c_uint32),
        ("user", c.c_size_t),
        ("flags", c.c_uint32),
        ("loops", c.c_uint32),
        ("next", c.c_void_p),
        ("reserved", c.c_size_t),
    ]


class Microphone:
    """Windows default input, sixteen 100 ms buffers. Polling avoids callbacks into Python."""

    def __init__(self):
        self.api = c.WinDLL("winmm")
        self.handle = c.c_void_p()
        self.buffers = []
        self.index = 0
        fmt = Format(1, 1, RATE, RATE * 2, 2, 16, 0)

        def check(code):
            if code:
                raise OSError(code, "Microphone not available")

        self.check = check
        check(self.api.waveInOpen(c.byref(self.handle), -1, c.byref(fmt), 0, 0, 0))
        try:
            for _ in range(16):
                data = c.create_string_buffer(3200)
                hdr = Header(c.addressof(data), len(data))
                check(
                    self.api.waveInPrepareHeader(
                        self.handle, c.byref(hdr), c.sizeof(hdr)
                    )
                )
                self.buffers.append((data, hdr))
                self.enqueue(hdr)
            check(self.api.waveInStart(self.handle))
            self.received = time.monotonic()
        except Exception:
            self.close()
            raise

    def enqueue(self, hdr):
        hdr.recorded = 0
        self.check(self.api.waveInAddBuffer(self.handle, c.byref(hdr), c.sizeof(hdr)))

    def read(self):
        data, hdr = self.buffers[self.index]
        if not hdr.flags & 1:
            if time.monotonic() - self.received > 5:
                raise TimeoutError("Microphone stopped sending audio")
            time.sleep(0.025)
            return b""
        self.received = time.monotonic()
        block = data.raw[: hdr.recorded]
        self.enqueue(hdr)
        self.index = (self.index + 1) % len(self.buffers)
        return block

    def close(self):
        self.api.waveInReset(self.handle)
        for _, hdr in self.buffers:
            self.api.waveInUnprepareHeader(self.handle, c.byref(hdr), c.sizeof(hdr))
        self.api.waveInClose(self.handle)


def level(block):
    # 0-100 peak with a compressed scale so a quiet microphone is visible.
    samples = memoryview(block).cast("h")
    return min(100, int((max(abs(min(samples)), max(samples)) / 16384) ** 0.5 * 100))


def wake_match(text):
    return text in PHRASES


NUMBERS = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
]
NUMBERS += [
    "twenty",
    "thirty",
    "forty",
    "fifty",
    "sixty",
    "seventy",
    "eighty",
    "ninety",
]


def spoken_number(m):
    n = NUMBERS.index(m[1])
    n = n if n < 20 else (n - 18) * 10
    if m[2]:
        n += NUMBERS.index(m[2])
    return str(n)


def draft(text):
    # Normalize only duration words. Avoid rewriting people's notes and general chat.
    if re.search(r"\b(remind me|timer|alert me|reminder)\b", text):
        text = re.sub(
            r"\b("
            + "|".join(NUMBERS)
            + r")(?: ("
            + "|".join(NUMBERS[1:10])
            + r"))?(?= (?:seconds?|minutes?|hours?|days?)\b)",
            spoken_number,
            text,
        )
    return text.strip()[:4000]


class Session:
    def __init__(self, engine, wake, emit=send):
        self.engine = engine
        self.emit = emit
        self.auto = wake
        self.mode = None
        self.switch("wake" if wake else "dictate")

    def switch(self, mode):
        self.mode = mode
        self.frames = 0
        self.recent = bytearray()
        self.engine.reset(self.engine.wake)
        self.engine.reset(self.engine.dictation)
        self.emit("armed" if mode == "wake" else "listen")

    def block(self, data):
        self.frames += 1
        if self.mode == "wake":
            done, text = self.engine.decode(self.engine.wake, data)
            if done and wake_match(text):
                self.emit("woke")
                self.switch("dictate")
            else:
                if self.frames >= 600 and not text:
                    self.engine.reset(self.engine.wake)
                    self.frames = 0
            return True
        if self.frames <= 50:
            self.recent.extend(data)
        done, text = self.engine.decode(self.engine.dictation, data)
        if self.frames >= 200 or (self.frames >= 90 and not text):
            if not done:
                text = (
                    json.loads(self.engine.final(self.engine.dictation)).get("text", "")
                    or text
                )
            done = True
        if done and self.frames <= 50 and text and len(text.split()) <= 4:
            # Limit rescoring to a short, completed utterance after activation.
            rec = self.engine.short
            self.engine.reset(rec)
            self.engine.process(rec, bytes(self.recent), len(self.recent))
            short = json.loads(self.engine.final(rec)).get("text", "")
            if short in SHORT:
                text = short
        if done and (text or self.frames >= 90):
            if text:
                self.emit("dictation", draft(text))
            else:
                self.emit(
                    "notice", "No words detected. Try again closer to the microphone."
                )
            self.emit("idle")
            if not self.auto:
                return False
            self.switch("wake")
        return True


def commands(q):
    for line in sys.stdin:
        q.put(line.strip())
    q.put("quit")


def run(mode):
    control = queue.Queue()
    threading.Thread(target=commands, args=(control,), daemon=True).start()
    with ExitStack() as stack:
        engine = None
        if mode != "meter":
            try:
                engine = Vosk()
            except (OSError, ValueError, AttributeError):
                send("packError")
                return 1
            stack.callback(engine.close)
        try:
            mic = Microphone()
            stack.callback(mic.close)
            session = Session(engine, mode == "wake") if engine else None
            peak = 0
            count = 0
            while True:
                if not control.empty():
                    cmd = control.get()
                    if cmd == "quit":
                        return 0
                    if session and cmd in ("wake", "dictate"):
                        session.switch(cmd)
                data = mic.read()
                if not data:
                    continue
                count += 1
                value = level(data)
                peak = max(peak, value)
                if count % 2 == 0:
                    send("level", value)
                if session:
                    if not session.block(data):
                        return 0
                elif count >= 60:
                    send("tested", peak)
                    return 0
        except (OSError, ValueError):
            send("micError")
            return 1


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("wake", "dictate", "meter", "install"):
        sys.exit(2)
    if sys.argv[1] == "install":
        try:
            install()
            send("installed")
        except Exception:  # noqa: BLE001 - pipe errors must never expose paths or URLs
            send("installError")
            sys.exit(1)
    else:
        sys.exit(run(sys.argv[1]))
