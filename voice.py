"""Private voice worker. No audio files, network access only in explicit pack setup."""

import commands as phrases
import ctypes as c
import hashlib
import json
import os
import queue
import re
import shutil
import sys
import tarfile
import tempfile
import threading
import time
import urllib.request
import zipfile
from contextlib import ExitStack
from difflib import SequenceMatcher
from pathlib import Path

from spellings import Spellings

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
    "[unk]",
    "open calculator",
    "the earth is in orbit",
    "hello there",
    # Anchor the end of the wake phrase when a command follows with no pause.
    # These hints never select an executable action.
    "open brave",
    "open what sap",
    "open watts app",
    "open you tube",
    "open gmail",
    "open v s code",
]
PHRASES = frozenset(GRAMMAR[:3])
# Run a second small grammar for short, frequently misheard computer commands.
# Only the native shell can request a separate confirmation after readback.
SHORT = [
    "open calculator",
    "open notepad",
    "open downloads",
    "open settings",
    "open documents",
    "open google",
    "open youtube",
    "open chrome",
    "open brave",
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
# Extra acoustic hypotheses for short app names. A restricted pass may only
# help if the unrestricted transcript also contains a matching sound.
APP_HINTS = ["open what sap", "open watts app", "open what sack", "open brave browser", "open word"]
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


def download(url, digest, dest, previous, limit=50_000_000):
    h = hashlib.sha256()
    with urllib.request.urlopen(url, timeout=40) as response, dest.open("xb") as f:
        if not response.geturl().startswith("https://"):
            raise ValueError("Insecure download")
        last = 0
        while block := response.read(262144):
            f.write(block)
            if f.tell() > limit:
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


ENHANCED = BASE / "moonshine-en-1"
NEURAL_MODEL = "sherpa-onnx-moonshine-base-en-quantized-2026-02-27"
NEURAL_FILES = (
    "encoder_model.ort",
    "decoder_model_merged.ort",
    "tokens.txt",
    "LICENSE",
)
NEURAL_DOWNLOADS = (
    (
        "https://files.pythonhosted.org/packages/f1/4c/fe3f65b1b81153c3d986c2216cb30830baa1a1ba23546282e54937b5f57b/sherpa_onnx-2.0.4-cp314-cp314-win_amd64.whl",
        "750c9ebaddfb3de27e27dd78385d8a0dea9f8c333f4678e8aa05f959150983f5",
    ),
    (
        "https://files.pythonhosted.org/packages/17/1c/c257f40d17c228c627961f7d65fbb2aa4397c7393cb6779b99eeb32f9947/sherpa_onnx_core-2.0.4-py3-none-win_amd64.whl",
        "c4ae7a06bedc35b52f1278c2dbddd5d33758ae0573a11357bcf87577c8502574",
    ),
    (
        f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{NEURAL_MODEL}.tar.bz2",
        "43232c1d13013d37317163baec3135bd771a186a4356f28c889bab453bb0e891",
    ),
)


WHISPER = BASE / "whisper-base-en-1"
WHISPER_MODEL = "sherpa-onnx-whisper-base.en"
WHISPER_FILES = ("base.en-encoder.int8.onnx", "base.en-decoder.int8.onnx", "base.en-tokens.txt")
WHISPER_DOWNLOADS = NEURAL_DOWNLOADS[:2] + (
    (
        f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{WHISPER_MODEL}.tar.bz2",
        "475bc7052ce299c007f6d5d5407ba8601f819a2867f6eecee510ed17df581542",
    ),
)


def install_enhanced(whisper=False):
    """Fetch only on request. Validate the archives before unpacking native code."""
    install()
    root, model, files, archives = (
        (WHISPER, WHISPER_MODEL, WHISPER_FILES, WHISPER_DOWNLOADS)
        if whisper else (ENHANCED, NEURAL_MODEL, NEURAL_FILES, NEURAL_DOWNLOADS)
    )
    if (root / "ready").exists():
        return
    send("enhancing")
    with tempfile.TemporaryDirectory(dir=BASE, prefix="neural-") as temp:
        build = Path(temp) / "pack"
        build.mkdir()
        size = 0
        for i, (url, digest) in enumerate(archives):
            archive = Path(temp) / str(i)
            limit = 215_000_000 if whisper and i == 2 else 115_000_000
            size += download(url, digest, archive, size, limit)
            if i < 2:
                with zipfile.ZipFile(archive) as z:
                    for item in z.infolist():
                        if item.is_dir() or not item.filename.startswith(
                            "sherpa_onnx/"
                        ):
                            continue
                        dest = (build / item.filename).resolve()
                        if not dest.is_relative_to(build.resolve()):
                            raise ValueError("Unexpected path")
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        with z.open(item) as src, dest.open("xb") as out:
                            shutil.copyfileobj(src, out)
            else:
                with tarfile.open(archive, "r|bz2") as src:
                    for member in src:
                        if not member.name.startswith(model + "/"):
                            continue
                        name = member.name.removeprefix(model + "/")
                        if not member.isfile() or name not in files:
                            continue
                        with (
                            src.extractfile(member) as data,
                            (build / name).open("xb") as out,
                        ):
                            shutil.copyfileobj(data, out)
        required = (
            *files,
            "sherpa_onnx/lib/_sherpa_onnx.cp314-win_amd64.pyd",
            "sherpa_onnx/lib/onnxruntime.dll",
        )
        if not all((build / name).is_file() for name in required):
            raise ValueError("Incomplete neural pack")
        (build / "ready").write_text("1", encoding="ascii")
        if whisper:
            shutil.copyfile(Path(__file__).with_name("WHISPER-LICENSE.txt"), build / "LICENSE")
        build.rename(root)


class OfflinePass:
    """Process only short phrases after wake or explicit dictation."""

    @staticmethod
    def runtime(root):
        sys.path.insert(0, str(root))
        try:
            import sherpa_onnx
        finally:
            sys.path.pop(0)
        return sherpa_onnx.OfflineRecognizer

    def __call__(self, pcm):
        # Trim leading and trailing quiet frames while keeping consonants.
        blocks = [pcm[i : i + 640] for i in range(0, len(pcm), 640)]
        voiced = [i for i, b in enumerate(blocks) if len(b) >= 2 and level(b) >= 6]
        if len(voiced) < 6:
            return ""
        audio = b"".join(blocks[max(0, voiced[0] - 5) : voiced[-1] + 6])
        if len(audio) > RATE * 2 * 15:
            return ""
        stream = self.decoder.create_stream()
        stream.accept_waveform(RATE, [x / 32768 for x in memoryview(audio).cast("h")])
        self.decoder.decode_stream(stream)
        return " ".join(stream.result.text.split())[:4000]


class Moonshine(OfflinePass):
    def __init__(self, root=ENHANCED):
        self.decoder = self.runtime(root).from_moonshine_v2(
            encoder=str(root / "encoder_model.ort"),
            decoder=str(root / "decoder_model_merged.ort"),
            tokens=str(root / "tokens.txt"),
            num_threads=2,
        )


class Whisper(OfflinePass):
    def __init__(self, root=WHISPER):
        self.decoder = self.runtime(root).from_whisper(
            encoder=str(root / WHISPER_FILES[0]),
            decoder=str(root / WHISPER_FILES[1]),
            tokens=str(root / WHISPER_FILES[2]),
            language="en",
            task="transcribe",
            num_threads=2,
        )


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
        self.wake = None
        self.set_words = method("recognizer_set_words", None, ptr, num)
        self.set_partial_words = method("recognizer_set_partial_words", None, ptr, num)
        self.restart_wake()
        self.short = self.grammar(
            self.model, RATE, json.dumps(SHORT + APP_HINTS + ["[unk]"]).encode()
        )
        self.approval = self.grammar(
            self.model, RATE, json.dumps(DECISIONS + ["[unk]"]).encode()
        )
        if not self.approval:
            raise ValueError("Confirmation decoder unavailable")
        self.set_words(self.approval, 1)
        self.dictation = self.new(self.model, RATE)
        if not self.wake or not self.dictation or not self.short:
            raise ValueError("Recognizer unavailable")
        self.set_words(self.dictation, 1)
        self.confidence = 0.0

    def restart_wake(self):
        # Use a fresh decoder clock after long sessions or a change of mode.
        new = self.grammar(self.model, RATE, json.dumps(GRAMMAR).encode())
        if not new:
            raise ValueError("Wake recognizer unavailable")
        if self.wake:
            self.free(self.wake)
        self.wake = new
        self.set_words(new, 1)
        self.set_partial_words(new, 1)
        self.wake_bytes = 0
        self.tail_bytes = 0

    def decode(self, rec, block):
        if rec == self.wake:
            self.wake_bytes += len(block)
            self.tail_bytes = 0
        status = self.process(rec, block, len(block))
        if status < 0:
            raise ValueError("Recognition error")
        result = json.loads(self.result(rec) if status else self.partial(rec))
        text = result.get("text" if status else "partial", "").strip()
        if rec == self.dictation:
            words = result.get("result", [])
            self.confidence = sum(w.get("conf", 0) for w in words) / max(1, len(words))
        if rec == self.wake:
            words = result.get("result" if status else "partial_result", [])
            if len(words) > 2 and (
                status or all(w.get("conf", 0) >= 0.8 for w in words[:2])
            ):
                # Vosk times are relative to the current wake decoder. Only
                # replay samples after the two aligned wake words.
                end = round(words[1]["end"] * RATE) * 2
                self.tail_bytes = self.wake_bytes - end
        return bool(status), text

    def close(self):
        self.free(self.approval)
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
    n = NUMBERS.index(m[1].lower())
    n = n if n < 20 else (n - 18) * 10
    if m[2]:
        n += NUMBERS.index(m[2].lower())
    return str(n)


def draft(text):
    # Normalize only duration words. Avoid rewriting people's notes and general chat.
    if re.search(r"\b(remind me|timer|alert me|reminder)\b", text, re.IGNORECASE):
        text = re.sub(
            r"\b("
            + "|".join(NUMBERS)
            + r")(?: ("
            + "|".join(NUMBERS[1:10])
            + r"))?(?= (?:seconds?|minutes?|hours?|days?)\b)",
            spoken_number,
            text,
            flags=re.IGNORECASE,
        )
    text = re.sub(r"^the open (brave(?: browser)?|whatsapp)[.!?,]*$", r"open \1", text, flags=re.I)
    text = phrases.normalize(text)
    # Apply sound-alikes only to command-shaped dictation. Never correct senders.
    text = re.sub(
        r"^((?:please )?(?:open|launch|start) )(?:what['’]?s up|what sa(?:p|t|ck)|watts (?:hap|app)|whats app|whatsapp)[,.!?]*$",
        r"\1WhatsApp", text, flags=re.I,
    )
    text = re.sub(
        r"^(?:open|opened) (?:my )?(?:g ?mail|mail),? (?:and |then )?(?:search(?:ed)?(?: for)?|find) "
        r"(?:e-?mails?|messages?|(?:a )?(?:mail|meals?)s?) from (?=\S)",
        "Open Gmail and search for emails from ", text, flags=re.I,
    )
    text = re.sub(r"^(open vs code (?:and |then ))right (?=(?:a |the )?(?:\w+ )?(?:code|program|script|function)\b)",
                  r"\1write ", text, flags=re.I)
    return text.strip()[:4000]


def rescore(text, short):
    """A constrained decoder can force any phrase onto a known shortcut."""
    if text in SHORT:
        return text
    if short in APP_HINTS or short == "open brave":
        primary = text.lower().strip(".,!?")
        if re.fullmatch(r"(?:open|orbin|oh than|been|the open) brave(?: browser)?", primary):
            if short in ("open brave", "open brave browser"):
                return "open brave"
        if short.startswith(("open what", "open watts")) and re.fullmatch(
            r"(?:open|helping|been|orbin) (?:watts|what|wants|lots|whats) (?:sap|sack|sat|hap|app|have)", primary
        ):
            return "open WhatsApp"
    if short not in SHORT:
        return text
    first, other = draft(text).casefold(), short.casefold()
    if first == other:
        return short
    a, b = first.split(), other.split()
    if (not a or a[0] != b[0] or len(a) != len(b)
            or re.search(r"\b(?:not|never|no|without|except)\b|\d", first)):
        return text
    if all(SequenceMatcher(None, x, y).ratio() >= 0.83 for x, y in zip(a, b)):
        return short
    return text


def protect_original(first, other, confidence):
    """Avoid silent changes to numbers and negations or a drastic rewrite."""

    def critical(text):
        return re.findall(
            r"\b\d+(?:\.\d+)?\b|\b(?:no|never|not|without|except)\b|n't\b",
            text.casefold().replace("’", "'"),
        )

    if critical(first) != critical(other):
        return True
    if confidence < 0.85:
        return False
    words = [re.findall(r"[\w']+", t.casefold()) for t in (first, other)]
    return SequenceMatcher(None, *words).ratio() < 0.6


def command_score(text):
    """Grade the structure, without opening apps or querying the Start menu."""
    text = text.rstrip(".,?!")
    launch = re.match(r"^(?:please )?(?:open|launch|start) (?:my |the )?(.+)$", text, re.I)
    if not launch:
        return 0
    target = launch[1]
    if re.fullmatch(r"(?:whatsapp|brave(?: browser)?|calculator|notepad|chrome|settings|github|youtube|gmail|vs code)", target, re.I):
        return 3
    if re.fullmatch(r".+ launcher", target, re.I):
        return 2
    if re.match(r"^(?:draft in VS Code|search (?:gmail|youtube|google|github|wikipedia) (?:for|to play)) ", phrases.combine(text), re.I):
        return 3
    return 1


def keep_first(first, other, confidence):
    if protect_original(first, other, 0):
        return True  # Never trade away a number or a negation.
    original, revised = command_score(first), command_score(other)
    if original > revised:
        return True
    if revised >= 2 and revised > original and len(other.split()) >= len(first.split()) - 1:
        return False
    return protect_original(first, other, confidence)


class Session:
    def __init__(self, engine, wake, emit=send, refine=None, spellings=None):
        self.spellings = spellings
        self.refine = refine
        self.engine = engine
        self.emit = emit
        self.auto = wake
        self.mode = None
        self.switch("wake" if wake else "dictate")

    def switch(self, mode):
        self.mode = mode
        self.frames = 0
        self.recent = bytearray()
        self.preview = ""
        self.segments = []
        self.launch_hint = ""
        self.audio = bytearray()
        self.clips = []
        self.pause = 0
        if mode == "wake" and hasattr(self.engine, "restart_wake"):
            self.engine.restart_wake()
        else:
            self.engine.reset(self.engine.wake)
        self.engine.reset(self.engine.dictation)
        self.emit("armed" if mode == "wake" else "listen")

    def block(self, data):
        self.frames += 1
        if self.mode == "wake":
            # Keep a bounded in-memory tail so a command can follow the wake
            # words without a pause. No interim wake transcription leaves here.
            self.recent.extend(data)
            del self.recent[: -RATE * 8]
            done, text = self.engine.decode(self.engine.wake, data)
            prefix = " ".join(text.split()[:2])
            tail = getattr(self.engine, "tail_bytes", 0)
            combined = wake_match(prefix) and 0 < tail <= len(self.recent)
            if (done and wake_match(text)) or combined:
                audio = bytes(self.recent[-tail:]) if combined else b""
                self.emit("woke")
                self.switch("dictate")
                suffix = " ".join(text.split()[2:])
                if done and combined and suffix == "open calculator":
                    self.emit("dictation", suffix)
                    self.emit("idle")
                    self.switch("wake")
                elif audio:
                    if done and suffix.startswith("open "):
                        self.launch_hint = suffix
                    self.frames = max(1, len(audio) // 3200)
                    return self.transcribe(audio)
            elif self.frames >= 600 and not text:
                if hasattr(self.engine, "restart_wake"):
                    self.engine.restart_wake()
                else:
                    self.engine.reset(self.engine.wake)
                self.recent.clear()
                self.frames = 0
            return True
        return self.transcribe(data)

    def transcribe(self, data):
        if self.refine:
            self.audio.extend(data)
        if self.frames <= 50:
            self.recent.extend(data)
        done, text = self.engine.decode(self.engine.dictation, data)
        # Allow a brief pause between phrases. Partial hypotheses replace each
        # other and never become chat messages or executable commands.
        if text:
            self.pause = 0
        elif self.pause:
            self.pause -= 1
        limit = self.frames >= 600 or (
            self.frames >= 90 and not text and not self.segments
        )
        if limit:
            if not done:
                text = (
                    json.loads(self.engine.final(self.engine.dictation)).get("text", "")
                    or text
                )
            done = True
        if (
            done
            and not self.segments
            and self.frames <= 50
            and text
            and len(text.split()) <= 4
        ):
            # Limit rescoring to a short, completed utterance after activation.
            rec = self.engine.short
            self.engine.reset(rec)
            self.engine.process(rec, bytes(self.recent), len(self.recent))
            short = json.loads(self.engine.final(rec)).get("text", "")
            # The wake decoder can cut the first syllable off "open" in
            # continuous speech. Restore it only when all three agree on the
            # target and both command decoders independently heard the verb.
            if (short == self.launch_hint and short in SHORT and short.startswith("open ")
                    and text in ("in " + short[5:], short[5:])):
                text = short
            else:
                text = rescore(text, short)
        if done and text:
            self.segments.append(text)
            if self.refine:
                self.clips.append(
                    (bytes(self.audio), getattr(self.engine, "confidence", 0))
                )
                self.audio.clear()
            if not limit and text not in SHORT and (self.preview or self.frames > 5):
                self.pause = 9
        live = " ".join(self.segments + ([text] if text and not done else []))
        if live and live != self.preview and (not done or self.pause):
            self.preview = live
            self.emit("partial", draft(live))
        if limit or (self.segments and not self.pause and (done or not text)):
            if self.segments:
                self.finish()
            else:
                self.emit(
                    "notice", "No words detected. Try again closer to the microphone."
                )
            self.emit("idle")
            if not self.auto:
                return False
            self.switch("wake")
        return True

    def finish(self):
        first = draft(" ".join(self.segments))
        final = first
        other = first
        if self.refine and first not in SHORT:
            self.emit("refining")
            try:
                parts = []
                alternate = []
                for (audio, confidence), original in zip(
                    self.clips, self.segments, strict=True
                ):
                    candidate = self.refine(audio)
                    # Keep the original for empty, repetitive or wildly different lengths.
                    n = len(candidate.split())
                    baseline = len(original.split())
                    if (
                        n < max(1, baseline // 3)
                        or n > 2 * baseline + 4
                        or re.search(r"\b(.{3,32}?)\1{3,}", candidate)
                    ):
                        candidate = original
                    if keep_first(draft(original), draft(candidate), confidence):
                        parts.append(original)
                        alternate.append(candidate)
                    else:
                        parts.append(candidate)
                        alternate.append(original)
                final = draft(" ".join(parts))
                other = draft(" ".join(alternate))
            except Exception:  # noqa: BLE001 - a failed second pass must preserve the draft
                self.emit(
                    "notice",
                    "Enhanced transcription failed. Keeping the first transcript.",
                )
        if self.spellings:
            corrected = self.spellings.apply(final)
            if corrected != final:
                other, final = final, corrected
        if other != final:
            self.emit("alternate", other)
        self.emit("dictation", final)
        self.audio.clear()
        self.clips.clear()


ACCEPT = {"yes", "confirm", "yes confirm", "yes please"}
REJECT = {"no", "cancel", "stop", "no cancel", "not now", "do not"}
DECISIONS = sorted(ACCEPT | REJECT)


def decision(free, restricted, confidence, constrained):
    # A tiny vocabulary can turn unrelated audio into "yes". Require agreement
    # with unrestricted dictation, including all the words in the utterance.
    if restricted in REJECT or free in REJECT:
        return "cancel"
    if (restricted in ACCEPT and restricted == free and constrained >= 0.85
            and confidence >= (0.87 if free == "yes" else 0.65)):
        return "approve"
    return "unclear"


class Confirmation:
    def __init__(self, engine):
        self.engine = engine
        self.audio = bytearray()
        engine.reset(engine.dictation)
        engine.reset(engine.approval)

    def block(self, data):
        e = self.engine
        self.audio.extend(data)
        if len(self.audio) >= RATE * 2 * 8:
            return "timeout"
        done, text = e.decode(e.dictation, data)
        if not done:
            return None
        e.process(e.approval, bytes(self.audio), len(self.audio))
        result = json.loads(e.final(e.approval))
        score = min((w["conf"] for w in result.get("result", [])), default=0)
        return decision(text, result.get("text", ""), e.confidence, score)


def commands(q):
    for line in sys.stdin:
        q.put(line.strip())
    q.put("quit")


def run(mode, enhanced=False, whisper=False):
    control = queue.Queue()
    threading.Thread(target=commands, args=(control,), daemon=True).start()
    with ExitStack() as stack:
        engine = None
        refine = None
        if (enhanced or whisper) and mode in ("wake", "dictate"):
            try:
                refine = Whisper() if whisper else Moonshine()
            except Exception:  # noqa: BLE001 - allow the basic engine to continue
                send("fallback")
        if mode != "meter":
            try:
                engine = Vosk()
            except (OSError, ValueError, AttributeError):
                send("packError")
                return 1
            stack.callback(engine.close)
        try:
            mic = None
            def release():
                nonlocal mic
                if mic is not None:
                    mic.close()
                    mic = None

            stack.callback(release)
            mic = Microphone()
            session = (
                Session(engine, mode == "wake", refine=refine, spellings=Spellings(BASE))
                if engine else None
            )
            confirm = None
            peak = 0
            count = 0
            while True:
                if mic is None or not control.empty():
                    cmd = control.get()
                    if cmd == "quit":
                        return 0
                    if cmd == "hold":
                        release()
                        confirm = None
                        send("held")
                        continue
                    if session and cmd in ("wake", "dictate", "confirm"):
                        release()
                        confirm = Confirmation(engine) if cmd == "confirm" else None
                        mic = Microphone()
                        if confirm:
                            send("confirmReady")
                        else:
                            session.switch(cmd)
                    if mic is None:
                        continue
                data = mic.read()
                if not data:
                    continue
                count += 1
                value = level(data)
                peak = max(peak, value)
                if count % 2 == 0:
                    send("level", value)
                if confirm:
                    result = confirm.block(data)
                    if result:
                        release()
                        confirm = None
                        send("decision", result)
                elif session:
                    if not session.block(data):
                        return 0
                elif count >= 60:
                    send("tested", peak)
                    return 0
        except (OSError, ValueError):
            send("micError")
            return 1


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3) or sys.argv[1] not in (
        "wake",
        "dictate",
        "meter",
        "install",
        "enhance",
        "whisper",
    ):
        sys.exit(2)
    if sys.argv[1] in ("install", "enhance", "whisper"):
        try:
            if sys.argv[1] in ("enhance", "whisper"):
                install_enhanced(whisper=sys.argv[1] == "whisper")
                send("enhanced")
            else:
                install()
                send("installed")
        except Exception:  # noqa: BLE001 - pipe errors must never expose paths or URLs
            send("installError")
            sys.exit(1)
    else:
        sys.exit(run(sys.argv[1], sys.argv[2:] == ["--enhanced"], sys.argv[2:] == ["--whisper"]))
