"""Online integration check. Run explicitly with read access to ProjecttLab/ORBIT."""

import tempfile
import unittest
from pathlib import Path

import updates


class ReleaseCheck(unittest.TestCase):
    def test_latest_private_release(self):
        current = Path("VERSION").read_text().strip()
        self.assertFalse(updates.release(current, "")[0]["available"])
        release, _ = updates.release("0.0.0", "")
        self.assertEqual(release["version"], current)
        # Use a stand-in for the old executable. Never launch the downloaded artifact.
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / "ORBIT.exe"
            exe.write_bytes(b"old version")
            updates.install(exe, "", "0.0.0", current)
            self.assertGreater(exe.stat().st_size, 1_000_000)
            self.assertEqual(
                exe.with_suffix(".previous.exe").read_bytes(), b"old version"
            )
            print(
                f"Verified Windows download, checksum, replacement and backup for v{current}"
            )
