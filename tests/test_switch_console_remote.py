"""Sending a package to the console, with a folder that stands for the card and a small program in place of curl."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "switch" / "console_remote.sh"
CURL = '''#!/bin/bash
for last; do :; done
file="$CARD/${last#ftp://*/}"
while (($#)); do
    case "$1" in
        -T) mkdir -p "$(dirname "$file")"; head -c "${CUT:-999999}" "$2" >"$file"; echo "${last##*/}" >>"$CARD/order"; exit ;;
        -I) printf 'Content-Length: %s\\r\\n' "$(stat -c %s "$file")"; exit ;;
    esac
    shift
done
'''
NAMES = ("obb/main.obb", "lib/libunity.so", "base.apk", "manifest.json", "package.txt")


class SendPackageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.card = self.base / "card"
        self.card.mkdir()
        curl = self.base / "bin" / "curl"
        curl.parent.mkdir()
        curl.write_text(CURL, encoding="utf-8")
        curl.chmod(0o755)
        for package in ("old", "new"):
            for name in NAMES:
                path = self.base / package / "switch/iamfish" / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(name if name == "lib/libunity.so" else f"{package} {name}", encoding="utf-8")

    def send(self, **extra):
        environment = {**os.environ, "PATH": f"{self.base / 'bin'}:{os.environ['PATH']}", "CARD": str(self.card),
                       "NXDL_FTP_HOST": "card.invalid", **extra}
        return subprocess.run(["bash", str(SCRIPT), "send-package", str(self.base / "new"), str(self.base / "old")],
                              env=environment, capture_output=True, text=True, check=False)

    def test_only_changed_files_go_and_the_description_is_last(self):
        result = self.send()
        self.assertEqual(result.returncode, 0, result.stderr)
        order = (self.card / "order").read_text(encoding="utf-8").split()
        self.assertEqual(order, ["main.obb", "base.apk", "manifest.json", "package.txt"])
        self.assertEqual((self.card / "switch/iamfish/base.apk").read_text(encoding="utf-8"), "new base.apk")

    def test_a_cut_file_stops_the_copy(self):
        result = self.send(CUT="3")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not whole on the card", result.stderr)
        self.assertFalse((self.card / "switch/iamfish/package.txt").exists())


    def test_a_slow_copy_has_no_limit_on_the_whole_time(self) -> None:
        text = (Path(__file__).resolve().parents[1] / "scripts/switch/console_remote.sh").read_text(encoding="utf-8")
        self.assertNotRegex(text, r"curl [^\n]*(-m|--max-time) ")
        self.assertIn("--speed-time", text)


if __name__ == "__main__":
    unittest.main()
