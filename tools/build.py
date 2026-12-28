"""Bundle the Windows desktop app and per-user installer on Windows x64."""

import hashlib
import io
import json
import os
import subprocess
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = "3.14.6"
SHA = "df901e84a896ff1ee720ad03377e0c8d8c2244fda79808aeeaff6316df1cb75c"
URL = f"https://www.python.org/ftp/python/{PY}/python-{PY}-embed-amd64.zip"
APP = [
    "app.py",
    "voice.py",
    "spellings.py",
    "WHISPER-LICENSE.txt",
    "catalog.py",
    "commands.py",
    "assistant.py",
    "schedule.py",
    "computer.py",
    "deskfiles.py",
    "jobs.py",
    "brain.py",
    "answers.py",
    "study_notes.py",
    "capitals.json",
    "precision.py",
    "ordering.py",
    "store.py",
    "updates.py",
    "study.py",
    "study_checks.py",
    "lessons.py",
    "VERSION",
]
ASSETS = [
    "katex.min.js",
    "KATEX-LICENSE.txt",
    "app.js",
    "assistant.js",
    "assistant.css",
    "study.js",
    "style.css",
    "index.html",
    "icons.svg",
    "logo.svg",
    "orb.js",
    "LUCIDE-LICENSE.txt",
]


SDK = "1.0.3537.50"
SDK_SHA = "5ea526bbd728adda0da4d31219267e96460494a427e4894c4e09d9f320f4b9aa"


def windows_shell(out):
    if os.name != "nt":
        raise SystemExit(
            "Build the Windows desktop app on Windows. Use python app.py for source mode."
        )
    url = f"https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/{SDK}/microsoft.web.webview2.{SDK}.nupkg"
    cache = out / "webview.zip"
    data = (
        cache.read_bytes()
        if cache.exists()
        else urllib.request.urlopen(url, timeout=90).read()
    )
    if hashlib.sha256(data).hexdigest() != SDK_SHA:
        raise SystemExit("Unexpected WebView2 SDK digest")
    cache.write_bytes(data)
    deps = ["Microsoft.Web.WebView2.Core.dll", "Microsoft.Web.WebView2.WinForms.dll"]
    with zipfile.ZipFile(cache) as z:
        for name in deps:
            (out / name).write_bytes(z.read("lib/net462/" + name))
        (out / "WebView2Loader.dll").write_bytes(
            z.read("build/native/x64/WebView2Loader.dll")
        )
        for doc in ("NOTICE.txt", "LICENSE.txt"):
            (out / ("WebView2-" + doc)).write_bytes(z.read(doc))
    compiler = (
        Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    )
    speech = compiler.parent / "WPF/System.Speech.dll"
    if not speech.is_file():
        speech = (
            Path(os.environ["ProgramFiles(x86)"])
            / "Reference Assemblies/Microsoft/Framework/.NETFramework/v4.8/System.Speech.dll"
        )
    subprocess.run(
        [
            str(compiler),
            "/nologo",
            "/target:winexe",
            "/platform:x64",
            "/optimize+",
            "/win32icon:" + str(ROOT / "windows" / "orbit.ico"),
            "/win32manifest:" + str(ROOT / "windows" / "desktop.manifest"),
            "/out:" + str(out / "ORBIT.Desktop.exe"),
            "/r:System.Windows.Forms.dll",
            "/r:System.Drawing.dll",
            "/r:System.Web.Extensions.dll",
            "/r:" + str(speech),
            str(ROOT / "windows" / "Assistant.cs"),
            str(ROOT / "windows" / "Voice.cs"),
            str(ROOT / "windows" / "Conversation.cs"),
            *["/r:" + str(out / name) for name in deps],
            str(ROOT / "windows" / "Desktop.cs"),
        ],
        check=True,
    )
    subprocess.run(
        [
            "go",
            "run",
            "github.com/akavel/rsrc@v0.10.2",
            "-arch",
            "amd64",
            "-ico",
            "windows/orbit.ico",
            "-o",
            "launcher/rsrc_windows_amd64.syso",
        ],
        check=True,
    )
    return deps + [
        "WebView2Loader.dll",
        "ORBIT.Desktop.exe",
        "WebView2-NOTICE.txt",
        "WebView2-LICENSE.txt",
    ]


def build_launcher(out):
    env = dict(os.environ, GOOS="windows", GOARCH="amd64", CGO_ENABLED="0")
    subprocess.run(
        [
            "go",
            "build",
            "-buildvcs=false",
            "-trimpath",
            "-ldflags=-H windowsgui -s -w",
            "-o",
            str(out / "ORBIT.exe"),
            "./launcher",
        ],
        check=True,
        env=env,
    )


def build():
    os.chdir(ROOT)
    out = ROOT / "dist"
    out.mkdir(exist_ok=True)
    cache = out / "python.zip"
    data = (
        cache.read_bytes()
        if cache.exists()
        else urllib.request.urlopen(URL, timeout=90).read()
    )
    if hashlib.sha256(data).hexdigest() != SHA:
        raise SystemExit("Unexpected Python runtime digest")
    cache.write_bytes(data)
    shell = windows_shell(out)
    payload = ROOT / "launcher/payload.zip"
    with zipfile.ZipFile(payload, "w", zipfile.ZIP_DEFLATED) as z:
        with zipfile.ZipFile(io.BytesIO(data)) as rt:
            for item in rt.namelist():
                if not item.endswith("/"):
                    z.writestr(item, rt.read(item))
        for name in APP + ["web/" + item for item in ASSETS]:
            z.write(name)
        for item in shell:
            z.write(out / item, item)
        if key := os.environ.get("ORBIT_PUBLIC_KEY"):
            z.writestr("channel.json", json.dumps({"key": key}))
    # Build a compact installed launcher first. Setup contains this exact copy.
    embedded = ROOT / "launcher/setup.bin"
    embedded.write_bytes(b"")
    build_launcher(out)
    version = (ROOT / "VERSION").read_text().strip()
    installer = Path(os.environ["ProgramFiles(x86)"]) / "Inno Setup 6/ISCC.exe"
    if not installer.exists():
        import shutil

        installer = shutil.which("iscc.exe")
        if not installer:
            raise SystemExit("Install Inno Setup 6 before building.")
    subprocess.run(
        [
            str(installer),
            "/Qp",
            f"/DOrbitVersion={version}",
            str(ROOT / "windows" / "setup.iss"),
        ],
        check=True,
    )
    # Also support users of v0.1 and v0.2 who receive only ORBIT.exe.
    # Outside the registered app location this copy opens the same offline wizard.
    try:
        embedded.write_bytes((out / "ORBIT-Setup.exe").read_bytes())
        build_launcher(out)
    finally:
        embedded.write_bytes(b"")
    sums = []
    for artifact in ("ORBIT.exe", "ORBIT-Setup.exe"):
        digest = hashlib.sha256((out / artifact).read_bytes()).hexdigest()
        sums.append(f"{digest}  {artifact}\n")
    (out / "SHA256SUMS.txt").write_text("".join(sums))
    print("".join(sums))


if __name__ == "__main__":
    build()
