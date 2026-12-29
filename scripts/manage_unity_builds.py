#!/usr/bin/env python3
"""Inventory and maintain only managed players. Legacy roots are read-only."""
import argparse
import json
from pathlib import Path
import shutil
import time

import iamfish_storage as s


def inventory():
    for path in (Path("/mnt/svn/svn/iamfish_builds"), Path("/mnt/dados/svn/iamfish_builds"),
                 Path.home() / "iamfish-builds", Path.home() / ".cache/iamfish", s.PLAYERS):
        print(path, sorted(p.name for p in path.iterdir()) if path.is_dir() else "absent")
    for name in (*s.SLOTS, "baseline"):
        print(name, json.dumps(s.read(s.PLAYERS / name)))
    print("Free GiB", round(shutil.disk_usage(s.VOLUME).free / s.GIB, 2))
    if s.FAST.is_dir():
        print("Free GiB, fast folder", round(shutil.disk_usage(s.FAST).free / s.GIB, 2))


def promote():
    current = s.active()
    s.require(current is not None, "No published player")
    data = s.identity(current)
    baseline = s.check(s.PLAYERS / "baseline", True, 12*s.GIB)
    s.require(not baseline.exists() and not s.metadata(baseline).exists(), "Baseline already pinned")
    s.idle(current)
    s.require(not any(p.is_symlink() or p.is_mount() for p in current.rglob("*")), "Nested links")
    staging = s.check(s.PLAYERS / ".promoting")
    shutil.copytree(current, staging)
    staging.rename(baseline)
    s.save(baseline, dict(data, pinned=True, inode=baseline.stat().st_ino))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("inventory", "cleanup", "promote-baseline"))
    flags = parser.add_mutually_exclusive_group()
    flags.add_argument("--apply", action="store_true")
    flags.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.action == "inventory":
        inventory()
    elif args.action == "promote-baseline":
        s.require(args.apply, "Use --apply to pin the current player")
        promote()
    else:
        s.expire(args.apply)
        slot = s.candidate(for_cleanup=True)
        data = s.read(slot)
        if (slot.exists() and data.get("state") == "failed"
                and time.time() - data["created"] >= 86400 and data.get("archived")):
            size = sum(p.stat().st_blocks * 512 for p in slot.rglob("*"))
            print(f"Expired failed build {slot}, {size / s.GIB:.2f} GiB")
            if args.apply:
                shutil.rmtree(slot)
                s.metadata(slot).unlink()
        else:
            print("No expired failed player eligible")
    return 0


if __name__ == "__main__":
    raise SystemExit(s.cli(main))
