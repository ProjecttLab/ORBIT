"""Download stable ORBIT releases via the user's GitHub CLI login."""

import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

REPO = "ProjecttLab/ORBIT"


def version(value):
    if not re.fullmatch(
        r"(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})\.(0|[1-9]\d{0,5})", value, re.ASCII
    ):
        raise ValueError("Expected a stable version such as 0.2.0.")
    return tuple(map(int, value.split(".")))


def check_key(key):
    if key and len(base64.b64decode(key, validate=True)) != 32:
        raise ValueError("Enter the publisher’s base64 public key.")


def fetch(path, limit, binary=False):
    gh = shutil.which("gh.exe" if os.name == "nt" else "gh")
    if not gh:
        raise ValueError("Install GitHub CLI, run gh auth login, then restart ORBIT.")
    cmd = [gh, "api", "--hostname", "github.com", f"repos/{REPO}/releases/{path}"]
    if binary:
        cmd += ["-H", "Accept: application/octet-stream"]
    env = {**os.environ, "GH_PROMPT_DISABLED": "1", "GH_NO_UPDATE_NOTIFIER": "1"}
    result = subprocess.run(
        cmd,
        env=env,
        capture_output=True,
        timeout=120,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode:
        raise ValueError(
            "Cannot read the private release. Run gh auth login and check access to "
            + REPO
            + " and its releases."
        )
    if len(result.stdout) > limit:
        raise ValueError("Release asset is too large.")
    return result.stdout


def release(current, key):
    check_key(key)
    meta = json.loads(fetch("latest", 1_000_000))
    tag = meta["tag_name"]
    if meta["draft"] or meta["prerelease"] or not tag.startswith("v"):
        raise ValueError("No stable ORBIT release found.")
    if version(tag[1:]) <= version(current):
        return {"available": False}, {}
    assets = {asset["name"]: asset for asset in meta["assets"]}
    if "ORBIT.exe" not in assets or (key and "ORBIT.exe.sig" not in assets):
        raise ValueError("This release is missing a required asset.")
    return dict(
        available=True, version=tag[1:], notes=(meta.get("body") or "")[:1500]
    ), assets


def download(asset, limit):
    if not 0 < asset["size"] <= limit or not isinstance(asset["id"], int):
        raise ValueError("Invalid update size or asset ID.")
    data = fetch("assets/" + str(asset["id"]), limit, True)
    digest = "sha256:" + hashlib.sha256(data).hexdigest()
    if len(data) != asset["size"] or digest != asset.get("digest"):
        raise ValueError(
            "GitHub checksum mismatch or unavailable. Your version is unchanged."
        )
    return data


def verify(launcher, public, sig, path, ver):
    return (
        subprocess.run(
            [str(launcher), "--verify", public, sig, str(path), ver],
            timeout=20,
            check=False,
        ).returncode
        == 0
    )


def install(launcher, key, current, target):
    if not launcher:
        raise ValueError("Install updates from the Windows app.")
    info, assets = release(current, key)
    if not info.get("available") or target != info.get("version"):
        raise ValueError("Release changed or is older. Check again.")
    data = download(assets["ORBIT.exe"], 100_000_000)
    if not data.startswith(b"MZ"):
        raise ValueError("Unexpected Windows app format.")
    with tempfile.TemporaryDirectory(dir=launcher.parent) as tmp:
        new = Path(tmp) / "new.exe"
        new.write_bytes(data)
        if key:
            sig = download(assets["ORBIT.exe.sig"], 256).decode("ascii").strip()
            if len(base64.b64decode(sig, validate=True)) != 64 or not verify(
                launcher, key, sig, new, target
            ):
                raise ValueError(
                    "Signature verification failed. Your current version is unchanged."
                )
        old = Path(tmp) / "old.exe"
        shutil.copyfile(launcher, old)
        os.replace(old, launcher.with_suffix(".previous.exe"))
        os.replace(new, launcher)
