"""Bounded operations on the user's four Windows known folders."""

import os
import re
import stat
import time
from collections import deque
from pathlib import Path

FOLDERS = {
    "desktop": "Desktop",
    "documents": "Documents",
    "downloads": "Downloads",
    "pictures": "Pictures",
}
CATEGORIES = {
    "Documents": "pdf doc docx ppt pptx xls xlsx odt txt md csv rtf",
    "Images": "png jpg jpeg webp gif heic bmp tif tiff",
    "Videos": "mp4 mkv webm avi mov m4v",
    "Audio": "mp3 flac aac wav ogg m4a",
    "Archives": "zip rar 7z tar gz",
}
TYPES = {
    ext: name for name, extensions in CATEGORIES.items() for ext in extensions.split()
}


def roots_for_user():
    paths = {key: Path.home() / name for key, name in FOLDERS.items()}
    if os.name == "nt":
        import winreg

        values = {
            "desktop": "Desktop",
            "documents": "Personal",
            "pictures": "My Pictures",
            "downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
        }
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
            ) as reg:
                for key, label in values.items():
                    try:
                        paths[key] = Path(
                            os.path.expandvars(winreg.QueryValueEx(reg, label)[0])
                        )
                    except OSError:
                        continue
        except OSError:
            pass
    return paths


def leaf(value):
    name = value.strip()
    if (
        not 1 <= len(name) <= 96
        or name.startswith(".")
        or name.endswith(".")
        or ".." in name
        or not re.fullmatch(r"[\w ()'.,+-]+", name)
        or re.fullmatch(
            r"(?i)(con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³])",
            name.split(".")[0].rstrip(),
        )
    ):
        raise ValueError(
            "Use a simple name up to 96 characters, without paths or reserved names."
        )
    return name


def plain(info):
    return not (
        stat.S_ISLNK(info.st_mode)
        or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def allowed_dir(path):
    if (
        not path.is_absolute()
        or path == path.parent
        or str(path).startswith(("//", "\\\\"))
    ):
        raise ValueError("Choose a local folder on this PC.")
    info = path.lstat()
    if not plain(info) or not stat.S_ISDIR(info.st_mode):
        raise ValueError("ORBIT skips redirected links and non-folders.")
    return path


def identity(path):
    s = path.lstat()
    if not plain(s) or not stat.S_ISREG(s.st_mode):
        raise ValueError("Skipped a link or non-file.")
    return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns)


def organize(root):
    """Snapshot a batch, preserving original names. Never move shortcuts or apps."""
    rows = []
    with os.scandir(allowed_dir(root)) as entries:
        for i, entry in enumerate(entries):
            if i >= 4000 or len(rows) >= 60:
                break
            source = Path(entry.path)
            group = TYPES.get(source.suffix.casefold().lstrip("."))
            if not group or entry.name.startswith((".", "~")):
                continue
            try:
                leaf(entry.name)
                sig = identity(source)
                if getattr(source.lstat(), "st_file_attributes", 0) & (
                    stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM
                ):
                    continue
                folder = root / group
                if os.path.lexists(folder):
                    allowed_dir(folder)
                if not os.path.lexists(folder / entry.name):
                    rows.append((entry.name, group, sig))
            except (ValueError, OSError):
                continue
    return tuple(sorted(rows))


def relocate(root, rows, reverse=False):
    """Recheck all inputs at execution. Windows rename fails for an existing target."""
    allowed_dir(root)
    moved = []
    for name, group, sig in rows:
        if group not in CATEGORIES or TYPES.get(Path(name).suffix.lower()[1:]) != group:
            continue
        try:
            src = root / leaf(name)
            dest = root / group / name
            if reverse:
                src, dest = dest, src
            elif not os.path.lexists(root / group):
                (root / group).mkdir()
            allowed_dir(root / group)
            if identity(src) != tuple(sig) or os.path.lexists(dest):
                continue
            if os.name == "nt":
                src.rename(dest)
            else:
                # Test and source builds also avoid Unix rename's replacement behavior.
                os.link(src, dest, follow_symlinks=False)
                src.unlink()
            moved.append((name, group, sig))
        except (OSError, ValueError):
            continue
    return moved


def write_new(path, data):
    allowed_dir(path.parent)
    leaf(path.name)
    with path.open("xb") as f:
        f.write(data)


def find(roots, term, cancel):
    term = term.casefold()
    results = []
    count = 0
    queue = deque((path, 0) for path in dict.fromkeys(roots))
    deadline = time.monotonic() + 6
    while queue:
        folder, depth = queue.popleft()
        if cancel.is_set():
            raise ValueError("Search stopped.")
        try:
            with os.scandir(allowed_dir(folder)) as entries:
                for entry in entries:
                    count += 1
                    if (
                        count > 20000
                        or len(results) >= 25
                        or time.monotonic() >= deadline
                        or cancel.is_set()
                    ):
                        return results, True
                    if entry.name.startswith(".") or entry.name.casefold() in (
                        "node_modules",
                        "__pycache__",
                        "venv",
                    ):
                        continue
                    info = entry.stat(follow_symlinks=False)
                    if not plain(info) or getattr(info, "st_file_attributes", 0) & (
                        stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM
                    ):
                        continue
                    if stat.S_ISDIR(info.st_mode) and depth < 6:
                        queue.append((Path(entry.path), depth + 1))
                    if stat.S_ISREG(info.st_mode) and term in entry.name.casefold():
                        results.append(Path(entry.path))
        except (OSError, ValueError):
            continue
    return results, False
