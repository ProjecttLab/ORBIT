"""Build ORBIT.exe on Windows or cross-compile it on Linux."""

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
APP = ["app.py", "brain.py", "store.py", "updates.py", "VERSION"]
ASSETS = [
    "app.js",
    "style.css",
    "index.html",
    "icons.svg",
    "logo.svg",
    "orb.js",
    "LUCIDE-LICENSE.txt",
]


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
    payload = ROOT / "launcher/payload.zip"
    with zipfile.ZipFile(payload, "w", zipfile.ZIP_DEFLATED) as z:
        with zipfile.ZipFile(io.BytesIO(data)) as rt:
            for item in rt.namelist():
                if not item.endswith("/") and item != "python.exe":
                    z.writestr(item, rt.read(item))
        for name in APP + ["web/" + item for item in ASSETS]:
            z.write(name)
        if key := os.environ.get("ORBIT_PUBLIC_KEY"):
            z.writestr("channel.json", json.dumps({"key": key}))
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
    digest = hashlib.sha256((out / "ORBIT.exe").read_bytes()).hexdigest()
    (out / "SHA256SUMS.txt").write_text(digest + "  ORBIT.exe\n")
    print("Built ORBIT.exe", digest)


if __name__ == "__main__":
    build()
