#!/usr/bin/env python3
"""Run a diagnostic using the last published player without invoking the editor."""
import argparse
import sys

import build_unity_linux as build
import iamfish_storage as storage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=build.PROBE_ARGS, default="normal")
    parser.add_argument("--scenes", default="MainMenuEnvironment")
    args = parser.parse_args()
    storage.require(storage.active() is not None, "No published player for probes")
    return build.main(["--smoke-only", "--output-dir", str(storage.CURRENT),
                       "--probe", args.mode, "--scenes", args.scenes,
                       "--report", str(build.ROOT / "generated" / f"probe-{args.mode}.json")])


if __name__ == "__main__":
    sys.exit(storage.cli(main))
