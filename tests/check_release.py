"""Online integration check. Run explicitly without signing in for access to ProjecttLab/ORBIT."""

import json
import tempfile
import unittest
from pathlib import Path

import updates


class ReleaseCheck(unittest.TestCase):
    def test_latest_public_release(self):
        current = Path("VERSION").read_text().strip()
        self.assertFalse(updates.release(current, "")[0]["available"])
        previous = "1.1.0"
        release, assets = updates.release(previous, "")
        self.assertEqual(release["version"], current)
        installer = updates.download(assets["ORBIT-Setup.exe"], 100_000_000)
        self.assertTrue(installer.startswith(b"MZ"))
        old = json.loads(updates.fetch("tags/v" + previous, 1_000_000))
        old_asset = next(a for a in old["assets"] if a["name"] == "ORBIT.exe")
        previous_bytes = updates.download(old_asset, 100_000_000)
        # Exercise real assets in an isolated folder without launching them.
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / "ORBIT.exe"
            exe.write_bytes(previous_bytes)
            updates.install(exe, "", previous, current)
            self.assertGreater(exe.stat().st_size, 1_000_000)
            self.assertEqual(
                exe.with_suffix(".previous.exe").read_bytes(), previous_bytes
            )
            print(
                f"Verified Windows download, checksum, replacement and backup for v{current}"
            )
