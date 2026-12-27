"""Local Windows Start menu lookup. No command text is passed to a shell."""
import json
import os
import re
import subprocess
import threading
import time
from difflib import get_close_matches
from pathlib import Path

_lock = threading.Lock()
_cache = ()
_expires = 0
_QUERY = (
    "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;"
    "Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress"
)
_BLOCK = re.compile(
    r"\b(?:cmd|powershell|pwsh|terminal|shell|command prompt|wscript|cscript|"
    r"uninstall\w*|install\w*|setup|update\w*|remove|repair|reset|shutdown|"
    r"restart|regedit|registry|admin\w*|run|console|prompt|script|bash|"
    r"delete|format|wipe|cleanup|recovery|control panel|task manager|"
    r"task scheduler|services|management|configuration|debugger|wsl)\b",
    re.I,
)


def friendly(name):
    return (
        isinstance(name, str) and name.isprintable()
        and re.fullmatch(r"[\w][\w '’()+&.,-]{0,89}", name)
        and not re.search(r"\.\.|[.](?:exe|bat|cmd|lnk|ps1|msi|url|vbs)\b", name, re.I)
        and not _BLOCK.search(name)
    )


def key(name):
    return re.sub(r"[\s'’.,-]", "", name.casefold())


def entries(rows):
    for item in rows if isinstance(rows, list) else [rows]:
        if not isinstance(item, dict):
            continue
        name, ident = item.get("Name"), item.get("AppID")
        if (friendly(name) and isinstance(ident, str)
                and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.!+-]{1,200}", ident)
                and ".." not in ident and not _BLOCK.search(ident)):
            yield (name, "start", ident)


def steam_games():
    # Some Steam games are Internet shortcuts, absent from Get-StartApps.
    # Never follow a shortcut. Only take a numeric app ID from a Steam link.
    for var in ("APPDATA", "ProgramData"):
        if not os.environ.get(var):
            continue
        root = Path(os.environ[var]) / "Microsoft/Windows/Start Menu/Programs/Steam"
        if not root.is_absolute() or root.is_symlink():
            continue
        for file in root.glob("*.url"):
            if file.is_symlink() or not friendly(file.stem):
                continue
            try:
                with file.open("rb") as f:
                    data = f.read(8192)
            except OSError:
                continue
            match = re.search(rb"(?im)^URL=steam://rungameid/([0-9]{1,10})\r?$", data)
            if match:
                yield (file.stem, "steam", match[1].decode("ascii"))


def installed():
    global _cache, _expires
    if os.name != "nt":
        return ()
    with _lock:
        if time.monotonic() < _expires:
            return _cache
        found = set()
        shell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / (
            "System32/WindowsPowerShell/v1.0/powershell.exe"
        )
        try:
            result = subprocess.run(
                [str(shell), "-NoProfile", "-NonInteractive", "-Command", _QUERY],
                stdin=subprocess.DEVNULL, capture_output=True, timeout=5, check=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            found.update(entries(json.loads(result.stdout)))
        except (ValueError, OSError, subprocess.SubprocessError):
            pass
        try:
            found.update(steam_games())
        except OSError:
            pass
        _cache = tuple(sorted(found))
        _expires = time.monotonic() + (300 if found else 30)
        return _cache


def lookup(name, suggest=True):
    if not friendly(name):
        return None
    wanted = key(name)
    index = {}
    for row in installed():
        index.setdefault(key(row[0]), []).append(row)
    matches = index.get(wanted, [])
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        raise ValueError("Several apps have that name. Choose one in Windows Start.")
    if suggest and len(wanted) >= 5:
        near = get_close_matches(wanted, index, n=3, cutoff=0.82)
        if near:
            names = ", ".join(index[k][0][0] for k in near)
            raise ValueError("Did you mean " + names + "? Try Open and the exact name.")
    return None


def launch(row):
    if row not in installed():
        raise ValueError("The app list changed. Please preview the command again.")
    _, kind, ident = row
    if kind == "steam":
        os.startfile("steam://rungameid/" + ident)
    else:
        explorer = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "explorer.exe"
        subprocess.Popen([str(explorer), "shell:AppsFolder\\" + ident])
