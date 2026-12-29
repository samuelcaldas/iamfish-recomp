#!/usr/bin/env python3
"""Convert the game's Wwise banks into Ogg files and one description that the C# player reads.

Purpose:
    The sound of the original game without the Wwise library. Design: docs/specs/game-audio/spec.md.

Usage:
    python3 scripts/wwise/fetch_tools.py            (once)
    python3 scripts/wwise/convert_banks.py [--banks DIR] [--out DIR]

Arguments:
    --banks   folder with Init.bnk (default: the one in original/)
    --out     output folder (default generated/wwise)

Environment:
    IAMFISH_WWISE_TOOLS   folder of wwiser and ww2ogg (default ~/source/iamfish-runtime/tools/wwise)

Output:
    <out>/sounds.json, <out>/media/<id>.ogg and <out>/report.json. Game content: never commit it.
    Exit 0 when every event resolves or is on the list ABSENT_IN_GAME, 1 when one does not or a sound fails, 2 on a missing input.
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import bank_media  # noqa: E402
import bank_xml  # noqa: E402
import fetch_tools  # noqa: E402
import sound_graph  # noqa: E402

DEFAULT_BANKS = REPO / "original/I Am Fish/IAmFish_Data/StreamingAssets/Audio/GeneratedSoundBanks/Windows"
TARGETED = {"play", "stop"}
# The original banks lack this data too, so the PC game is silent here as well.
ABSENT_IN_GAME = {"IceCube_Impacts", "Roll_Glass_Default_OldPitched"}
ABSENT_MEDIA = {25508881}


def reachable_media(nodes: dict[int, dict], start: int) -> set[int]:
    """Sounds that a play of one node can choose."""
    pending, seen, found = [start], set(), set()
    while pending:
        node = nodes.get(pending.pop())
        if node is None or node["id"] in seen:
            continue
        seen.add(node["id"])
        pending += node.get("children", [])
        if node.get("media"):
            found.add(node["media"])
    return found


def problem(action: dict, nodes: dict[int, dict], events: set[int], media: set[int]) -> str | None:
    """Why an action cannot do its work, or None."""
    kind, target = action["kind"], action["target"]
    if kind.startswith("unknown"):
        return kind
    if kind == "event" and target not in events:
        return f"unknown event {target}"
    if kind in TARGETED and not action["everything"] and target not in nodes:
        return f"{kind} of an unknown node {target}"
    if kind != "play":
        return None
    wanted = reachable_media(nodes, target)
    if not wanted:
        return f"node {target} leads to no sound"
    missing = sorted(wanted - media)
    return f"sounds {missing} are missing" if missing else None


def check_events(graph: dict, media: set[int]) -> dict[str, list[str]]:
    """Event name to its problems. Empty when all is well."""
    nodes = {node["id"]: node for node in graph["nodes"]}
    events = {event["id"] for event in graph["events"]}
    found = {}
    for event in graph["events"]:
        problems = [text for text in (problem(item, nodes, events, media) for item in event["actions"]) if text]
        if problems:
            found[event["name"] or str(event["id"])] = problems
    return found


def convert_media(tools: Path, sources: dict[int, bytes], wanted: set[int], out: Path) -> tuple[list[dict], dict]:
    """Write the Ogg files. Returns their description and the failures by id."""
    out.mkdir(parents=True, exist_ok=True)
    described, failed = [], {}

    def work(identifier: int) -> None:
        try:
            data, form = bank_media.convert(tools / "ww2ogg", identifier, sources[identifier])
        except (KeyError, ValueError, OSError) as error:
            failed[identifier] = repr(error)
            return
        (out / f"{identifier}.ogg").write_bytes(data)
        described.append({"id": identifier, "channels": form.channels, "seconds": round(form.seconds, 6), "bytes": len(data)})

    with ThreadPoolExecutor() as pool:
        list(pool.map(work, sorted(wanted)))
    return sorted(described, key=lambda item: item["id"]), failed


def remove_stale(folder: Path, wanted: set[int]) -> None:
    for path in folder.glob("*.ogg"):
        if int(path.stem) not in wanted:
            path.unlink()


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--banks", type=Path, default=DEFAULT_BANKS)
    parser.add_argument("--out", type=Path, default=REPO / "generated/wwise")
    return parser.parse_args()


def main() -> int:
    options, tools = parse_arguments(), fetch_tools.tools_folder()
    needed = [options.banks / "Init.bnk", tools / "wwiser/wwiser.py", tools / "ww2ogg/ww2ogg"]
    missing = [str(path) for path in needed if not path.is_file()]
    if missing:
        print(f"[convert_banks] missing: {', '.join(missing)} (run scripts/wwise/fetch_tools.py)", file=sys.stderr)
        return 2
    options.out.mkdir(parents=True, exist_ok=True)
    root = bank_xml.parse(bank_xml.dump(tools / "wwiser", sorted(options.banks.glob("*.bnk")), (options.out / "banks").resolve()))
    graph, skipped = sound_graph.build(root, (options.banks / "Init.bnk").read_bytes())
    wanted = {node["media"] for node in graph["nodes"] if node.get("media")} - ABSENT_MEDIA
    graph["media"], failed = convert_media(tools, bank_media.collect(options.banks), wanted, options.out / "media")
    remove_stale(options.out / "media", wanted)
    problems = check_events(graph, {item["id"] for item in graph["media"]})
    absent = {name: problems.pop(name) for name in sorted(ABSENT_IN_GAME & set(problems))}
    (options.out / "sounds.json").write_text(json.dumps(graph, separators=(",", ":")), encoding="utf-8")
    report = {"events": len(graph["events"]), "nodes": len(graph["nodes"]), "media": len(graph["media"]),
              "media_bytes": sum(item["bytes"] for item in graph["media"]), "failed_media": failed,
              "unresolved_events": problems, "absent_in_original_game": absent, "unsupported": sorted(skipped)}
    (options.out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(f"[convert_banks] {report['events']} events, {len(problems)} unresolved; {report['media']} sounds, "
          f"{len(failed)} failed, {report['media_bytes'] / 1e6:.0f} MB -> {options.out / 'report.json'}")
    return 1 if problems or failed else 0


if __name__ == "__main__":
    sys.exit(main())
