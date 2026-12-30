#!/usr/bin/env python3
"""Put the game on a console's SD card over USB (MTP) and bring its logs back.

Purpose:
    Speed can only be proved on a console (docs/specs/switch-performance/spec.md). The console must show its card
    over USB, for example with DBI ("Run MTP responder") or haze, and the desktop must have mounted it.

Usage:
    python3 scripts/switch/console_card.py --install DIR [--arguments "TEXT"]
    python3 scripts/switch/console_card.py --arguments "TEXT"
    python3 scripts/switch/console_card.py --collect

Arguments:
    --install DIR     folder made by assemble_sd.py (holds switch/iamfish). Copies the game files whose size differs,
                      always the .nro and the libraries, then compares sizes, and hashes of the .nro and libraries
    --arguments TEXT  player arguments, written to arguments.txt on the card ("" for normal play)
    --collect         copies iamfish.log and the crash, fatal and error reports that are newer than the last --install

Safety:
    Writes only inside switch/iamfish and only the names of assemble_sd.GAME_ENTRIES, iamfish.nro and arguments.txt.
    Reads outside it only atmosphere/{crash_reports,fatal_reports,erpt_reports}. Never opens keys, saves or Nintendo/.

Environment: none.

Output:
    outputs/console_card/<timestamp>/ with the logs, and report.json. The list of reports known at the last install is
    in outputs/console_card/known_reports.json. Exit 0, 1 when a copy differs, 2 when no console or input is found.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "switch"))

import assemble_sd  # noqa: E402

GAME = Path("switch/iamfish")
NRO = "iamfish.nro"
ARGUMENTS = "arguments.txt"
LOG = "iamfish.log"
REPORT_FOLDERS = ("crash_reports", "fatal_reports", "erpt_reports")
OUTPUTS = ROOT / "outputs/console_card"
KNOWN = OUTPUTS / "known_reports.json"
RESERVE_BYTES = 1 << 30


class CardError(Exception):
    """The console, its card or an input is not usable."""


def find_card(mounts: Path) -> Path:
    cards = [card for host in mounts.glob("mtp:host=Nintendo*") for card in host.glob("SD*")]
    if len(cards) != 1:
        raise CardError(f"expected one console card under {mounts}, found {len(cards)}")
    return cards[0]


def game_files(folder: Path) -> list[Path]:
    """Relative paths of the files that belong on the card. Logs, saves and caches of a used folder stay behind."""
    found = []
    for name in (*assemble_sd.GAME_ENTRIES, NRO):
        entry = folder / name
        if not entry.exists():
            raise CardError(f"missing in the package: {entry}")
        files = [entry] if entry.is_file() else sorted(path for path in entry.rglob("*") if path.is_file())
        found.extend(path.relative_to(folder) for path in files)
    return found


def always_copied(path: Path) -> bool:
    return path.name == NRO or path.suffix == ".so"


def needs_copy(source: Path, target: Path) -> bool:
    if always_copied(source) or not target.exists():
        return True
    return source.stat().st_size != target.stat().st_size


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        value = hashlib.sha256()
        while block := stream.read(1 << 20):
            value.update(block)
    return value.hexdigest()


def digest_on_card(path: Path) -> str:
    """The desktop cannot read a file of the console in place (input/output error), only copy it whole."""
    with tempfile.TemporaryDirectory() as folder:
        local = Path(folder) / path.name
        subprocess.run(["gio", "copy", str(path), str(local)], check=True)
        return digest(local)


def copy(source: Path, target: Path) -> None:
    """MTP cannot write into a file that exists, so an old one of the same name goes first."""
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        target.unlink()
    subprocess.run(["gio", "copy", str(source), str(target)], check=True)


def differences(package: Path, card_game: Path, files: list[Path]) -> list[str]:
    wrong = [str(path) for path in files if (package / path).stat().st_size != (card_game / path).stat().st_size]
    wrong += [str(path) for path in files
              if always_copied(path) and digest(package / path) != digest_on_card(card_game / path)]
    return sorted(set(wrong))


def list_reports(card: Path) -> list[str]:
    folders = [card / "atmosphere" / name for name in REPORT_FOLDERS]
    return sorted(str(path.relative_to(card)) for folder in folders if folder.is_dir()
                  for path in folder.iterdir() if path.is_file())


def write_arguments(card_game: Path, text: str) -> None:
    with tempfile.TemporaryDirectory() as folder:
        local = Path(folder) / ARGUMENTS
        local.write_text(text.strip() + "\n", encoding="utf-8")
        copy(local, card_game / ARGUMENTS)


def install(package: Path, card: Path) -> list[str]:
    source, target = package / GAME, card / GAME
    files = game_files(source)
    todo = [path for path in files if needs_copy(source / path, target / path)]
    size = sum((source / path).stat().st_size for path in todo)
    space = os.statvfs(card)
    if space.f_bavail * space.f_frsize < size + RESERVE_BYTES:
        raise CardError(f"not enough space on the card for {size >> 20} MiB")
    for path in todo:
        print(f"[console_card] {path} ({(source / path).stat().st_size >> 20} MiB)", flush=True)
        copy(source / path, target / path)
    KNOWN.parent.mkdir(parents=True, exist_ok=True)
    KNOWN.write_text(json.dumps(list_reports(card), indent=1), encoding="utf-8")
    return differences(source, target, files)


def collect(card: Path, output: Path) -> list[str]:
    known = set(json.loads(KNOWN.read_text(encoding="utf-8"))) if KNOWN.is_file() else set()
    wanted = [path for path in list_reports(card) if path not in known]
    log = GAME / LOG
    if (card / log).is_file():
        wanted.append(str(log))
    for name in wanted:
        subprocess.run(["gio", "copy", str(card / name), str(output / Path(name).name)], check=True)
    return wanted


def parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--install", type=Path, metavar="DIR")
    parser.add_argument("--arguments")
    parser.add_argument("--collect", action="store_true")
    options = parser.parse_args(argv)
    if options.install is None and options.arguments is None and not options.collect:
        parser.error("nothing to do: --install, --arguments or --collect")
    return options


def run(options: argparse.Namespace, card: Path, output: Path) -> int:
    report: dict[str, object] = {"when": output.name}
    if options.install is not None:
        report["different"] = install(options.install, card)
    if options.arguments is not None:
        write_arguments(card / GAME, options.arguments)
        report["arguments"] = options.arguments
    if options.collect:
        report["collected"] = collect(card, output)
    (output / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))
    print(f"[console_card] {output}")
    return 1 if report.get("different") else 0


def main(argv: list[str] | None = None) -> int:
    options = parse(argv)
    output = OUTPUTS / datetime.now().strftime("%Y-%m-%d_%H%M%S")
    try:
        card = find_card(Path(f"/run/user/{os.getuid()}/gvfs"))
        output.mkdir(parents=True)
        return run(options, card, output)
    except (CardError, OSError, subprocess.CalledProcessError) as error:
        print(f"[console_card] {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
