"""Fixed Windows integrations. No shell interpreter or model-supplied command line."""

import ctypes
import json
import os
import shutil
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

APPS = {
    "notepad": ("system", "notepad.exe"),
    "calculator": ("system", "calc.exe"),
    "paint": ("system", "mspaint.exe"),
    "file explorer": ("windows", "explorer.exe"),
    "vs code": ("programs", "Microsoft VS Code/Code.exe"),
    "brave": ("programs", "BraveSoftware/Brave-Browser/Application/brave.exe"),
    "chrome": ("programs", "Google/Chrome/Application/chrome.exe"),
    "edge": ("programs", "Microsoft/Edge/Application/msedge.exe"),
    "firefox": ("programs", "Mozilla Firefox/firefox.exe"),
    "word": ("programs", "Microsoft Office/root/Office16/WINWORD.EXE"),
    "excel": ("programs", "Microsoft Office/root/Office16/EXCEL.EXE"),
    "powerpoint": ("programs", "Microsoft Office/root/Office16/POWERPNT.EXE"),
}
SETTINGS = {
    "settings": "",
    "bluetooth": "bluetooth",
    "wi-fi": "network-wifi",
    "display": "display",
    "sound": "sound",
    "storage": "storagesense",
    "battery": "batterysaver",
    "windows update": "windowsupdate",
}
SITES = {
    "youtube": "https://www.youtube.com/",
    "google": "https://www.google.com/",
    "github": "https://github.com/",
    "gmail": "https://mail.google.com/",
    "wikipedia": "https://en.wikipedia.org/",
    "google drive": "https://drive.google.com/",
    "linkedin": "https://www.linkedin.com/",
    "stackoverflow": "https://stackoverflow.com/",
    "leetcode": "https://leetcode.com/",
    "whatsapp web": "https://web.whatsapp.com/",
    "chatgpt": "https://chatgpt.com/",
}
SEARCH = {
    "google": "https://www.google.com/search?q=",
    "youtube": "https://www.youtube.com/results?search_query=",
    "github": "https://github.com/search?q=",
    "wikipedia": "https://en.wikipedia.org/wiki/Special:Search?search=",
}
MEDIA = {
    "volume up": 0xAF,
    "volume down": 0xAE,
    "toggle mute": 0xAD,
    "play or pause": 0xB3,
    "next track": 0xB0,
    "previous track": 0xB1,
}


def executable(name):
    kind, rel = APPS[name]
    win = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    folders = {
        "system": [win / "System32"],
        "windows": [win],
        "programs": [
            Path(os.environ[k])
            for k in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)")
            if k in os.environ
        ],
    }
    if "LOCALAPPDATA" in os.environ:
        local = Path(os.environ["LOCALAPPDATA"])
        folders["programs"] += [local / "Programs", local]
    for folder in folders[kind]:
        path = folder / rel
        if path.is_absolute() and path.is_file():
            return path
    raise ValueError(f"Could not locate {name} in a standard installation folder.")


def launch(kind, target):
    if os.name != "nt":
        raise ValueError("This action requires ORBIT for Windows.")
    if kind == "app":
        try:
            path = executable(target)
        except ValueError:
            if target != "brave":
                raise
            import catalog

            match = catalog.lookup("brave", False) or catalog.lookup("brave browser", False)
            if not match:
                raise
            catalog.launch(match)
            return
        subprocess.Popen([str(path)], cwd=path.parent)
    elif kind in ("folder", "reveal"):
        args = [str(executable("file explorer"))]
        if kind == "reveal":
            args.append("/select,")
        subprocess.Popen([*args, str(target)])
    elif kind == "settings":
        os.startfile("ms-settings:" + SETTINGS[target])
    elif kind == "web" and target.startswith("https://"):
        os.startfile(target)
    elif kind == "media":
        user = ctypes.windll.user32
        user.keybd_event(MEDIA[target], 0, 1, 0)
        user.keybd_event(MEDIA[target], 0, 3, 0)
    else:
        raise ValueError("Unsupported Windows action.")


def screen():
    host = Path(__file__).with_name("ORBIT.Desktop.exe")
    if os.name != "nt" or not host.is_file():
        raise ValueError("Screen capture requires the installed Windows app.")
    r = subprocess.run(
        [str(host), "--capture"], capture_output=True, check=False, timeout=12
    )
    if r.returncode or not r.stdout.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Windows couldn't capture this display.")
    return r.stdout


def status():
    disk = shutil.disk_usage(Path.home())
    lines = [
        time.strftime("%A, %d %B %Y · %I:%M %p"),
        f"Free space on your user drive: {disk.free / 2**30:.1f} of {disk.total / 2**30:.1f} GB",
    ]
    if os.name == "nt":

        class Memory(ctypes.Structure):
            _fields_ = [
                ("length", ctypes.c_uint32),
                ("load", ctypes.c_uint32),
                ("total", ctypes.c_uint64),
                ("free", ctypes.c_uint64),
                ("extra", ctypes.c_uint64 * 5),
            ]

        mem = Memory()
        mem.length = ctypes.sizeof(mem)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
            lines.append(f"RAM: {mem.load}% used · {mem.free / 2**30:.1f} GB available")
        power = (ctypes.c_ubyte * 12)()
        if (
            ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(power))
            and power[2] <= 100
        ):
            lines.append(
                f"Battery: {power[2]}%" + (" · plugged in" if power[0] == 1 else "")
            )
    return "\n".join(lines)


def research(term):
    """Live excerpts from a fixed public encyclopedia endpoint. Never issue actions from results."""
    args = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": term,
        "gsrlimit": 3,
        "prop": "extracts",
        "exintro": 1,
        "explaintext": 1,
        "exchars": 600,
        "exlimit": 3,
    }
    url = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(args)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "OrbitAssistant/1.0 (https://github.com/ProjecttLab/ORBIT)"
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            data = json.loads(response.read(500000))
        if "error" in data:
            raise ValueError
        pages = data.get("query", {}).get("pages", {})
        entries = []
        for item in sorted(pages.values(), key=lambda row: row.get("index", 99))[:3]:
            if item.get("extract"):
                entries.append(
                    item["title"]
                    + "\n"
                    + item["extract"][:650]
                    + "\nhttps://en.wikipedia.org/?curid="
                    + str(int(item["pageid"]))
                )
        if entries:
            return (
                "Wikipedia · live excerpts · "
                + time.strftime("%d %b %Y")
                + "\n\n"
                + "\n\n".join(entries)
            )
        return "No matching English Wikipedia extracts. Try a different term or search the web."
    except (OSError, TypeError, KeyError, ValueError, AttributeError) as exc:
        raise ValueError(
            "Wikipedia is unavailable. Try again or use Search the web for your topic."
        ) from exc
