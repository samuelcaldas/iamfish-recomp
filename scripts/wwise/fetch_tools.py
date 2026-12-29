#!/usr/bin/env python3
"""Fetch and build the open tools that read the game's sound banks, at fixed commits.

Purpose:
    wwiser (ISC) parses .bnk files. ww2ogg (BSD) repacks Wwise Vorbis as Ogg without a second compression.
    Both stay outside the repository.

Usage:
    python3 scripts/wwise/fetch_tools.py

Arguments: none.

Environment:
    IAMFISH_WWISE_TOOLS   folder of the tools (default ~/source/iamfish-runtime/tools/wwise)

Output:
    The two checkouts and the ww2ogg program in that folder. Needs git, make and a C++ compiler. Exit 0 or 1.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

TOOLS = {
    "wwiser": ("https://github.com/bnnm/wwiser", "bf3025898dbd34170a4ad9be01f7305dc4395f77"),
    "ww2ogg": ("https://github.com/hcs64/ww2ogg", "14ed9b0dd62e815a38702b5f03c57006cbe2501b"),
}


def tools_folder() -> Path:
    default = Path.home() / "source/iamfish-runtime/tools/wwise"
    return Path(os.environ.get("IAMFISH_WWISE_TOOLS", default))


def git(folder: Path, *arguments: str) -> str:
    return subprocess.run(["git", "-C", str(folder), *arguments], check=True, capture_output=True, text=True).stdout


def fetch(folder: Path, url: str, commit: str) -> None:
    """Checkout exactly one commit, so the tool cannot change without a change here."""
    if not (folder / ".git").is_dir():
        folder.mkdir(parents=True, exist_ok=True)
        git(folder, "init", "-q")
        git(folder, "remote", "add", "origin", url)
    if commit not in subprocess.run(["git", "-C", str(folder), "rev-parse", "HEAD"], capture_output=True, text=True,
                                    check=False).stdout:
        git(folder, "fetch", "-q", "--depth", "1", "origin", commit)
        git(folder, "checkout", "-q", commit)


def main() -> int:
    root = tools_folder()
    try:
        for name, (url, commit) in TOOLS.items():
            fetch(root / name, url, commit)
        subprocess.run(["make", "-s", "-C", str(root / "ww2ogg")], check=True)
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"[fetch_tools] {error}", file=sys.stderr)
        return 1
    print(f"[fetch_tools] {root}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
