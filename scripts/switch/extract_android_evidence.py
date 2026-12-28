#!/usr/bin/env python3
"""Evidence for the Android layer: what libunity.so and libmain.so import, look up and register.

Reads (never runs) the Unity Android IL2CPP libraries and writes one JSON file with:
  - imports grouped by origin (libc, libm, libdl, liblog, libandroid, EGL, ...)
  - JNI lookups (FindClass, Get[Static]MethodID, Get[Static]FieldID) and the natives
    registered with RegisterNatives, resolved from constant arguments
  - constant arguments of selected imports (sysconf, mmap, syscall, clocks, ...)
  - start-up lookups: the same JNI calls, limited to JNI_OnLoad and the natives it registers

Inputs:
  --libs-dir DIR      Unity variation root with <variant>/Libs/arm64-v8a (or env IAMFISH_ANDROID_LIBS_DIR)
  --variants NAMES    default Release,Development
  --out FILE          default generated/switch-android-evidence.json

Output: JSON (path printed at the end). Example:
  IAMFISH_ANDROID_LIBS_DIR=~/Unity/.../il2cpp python3 scripts/switch/extract_android_evidence.py
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

from android_arm64_flow import CallSite, FlowWalker  # noqa: E402
from android_elf_image import ElfImage, open_image  # noqa: E402
from android_imports import read_library  # noqa: E402

LIBRARIES = ("libunity.so", "libmain.so")
JNI_SLOTS_DEF = ROOT / "switch" / "source" / "android" / "jni_slots.def"
JNI_SLOT = re.compile(r"JNI_SLOT\((\d+),\s*(\w+)\)")
LOOKUP_SLOTS = {
    "FindClass", "GetMethodID", "GetStaticMethodID", "GetFieldID", "GetStaticFieldID",
    "RegisterNatives", "NewStringUTF", "GetJavaVM", "NewGlobalRef",
}
INTEREST = {
    "sysconf", "mmap", "munmap", "mprotect", "madvise", "syscall", "clock_gettime",
    "pthread_condattr_setclock", "fcntl", "prctl", "sched_getaffinity", "sched_setaffinity",
    "setpriority", "getpriority", "ioctl", "__system_property_get", "__system_property_find",
    "__system_property_read", "dlopen", "dlsym", "setlocale", "newlocale", "uselocale",
    "__android_log_print", "__android_log_write", "__android_log_vprint", "getrusage",
    "sigaction", "sigaltstack", "pthread_create", "pthread_setname_np", "gettid",
    "pthread_getspecific", "pthread_key_create", "lseek64", "open", "stat", "statfs",
}
CAPTURE_LIMIT = 12
MAX_CALLEES = 300
STARTUP_DEPTH = 2
STARTUP_NATIVES = frozenset({
    "initJni", "nativeRecreateGfxState", "nativeSendSurfaceChangedEvent",
    "nativeResume", "nativeFocusChanged", "nativeRender",
})


def load_slot_names(path: Path = JNI_SLOTS_DEF) -> dict[int, str]:
    """Read the JNINativeInterface slot names from jni_slots.def."""
    return {int(index): name for index, name in JNI_SLOT.findall(path.read_text(encoding="utf-8"))}


def describe_arg(image: ElfImage, value) -> object:
    """Render one captured argument: a hex int, a C string, or a memory slot."""
    if value is None:
        return None
    if isinstance(value, tuple):
        return {"memory": f"[{value[1]} + 0x{value[2]:x}]"}
    text = image.cstring(value) if image.file_offset(value) is not None else None
    if text and len(text) >= 2 and text.isprintable():
        return {"string": text}
    return f"0x{value:x}"


def describe_site(image: ElfImage, site: CallSite) -> dict:
    return {
        "address": f"0x{site.address:x}",
        "args": [describe_arg(image, value) for value in site.args],
    }


def read_natives(image: ElfImage, array: int, count: int) -> list[dict]:
    """Read JNINativeMethod {name, signature, fnPtr} entries from a relocated table."""
    natives = []
    for index in range(count):
        base = array + 24 * index
        natives.append({
            "name": image.cstring(image.pointer(base)),
            "signature": image.cstring(image.pointer(base + 8)),
            "function": f"0x{image.pointer(base + 16):x}",
        })
    return natives


def jni_lookups(image: ElfImage, sites: list[CallSite], names: dict[int, str]) -> list[dict]:
    """JNI calls that look up classes, members or natives, with their resolved arguments."""
    found = []
    for site in sites:
        if site.kind != "indirect" or site.slot is None or site.slot not in names:
            continue
        name = names[site.slot]
        if name not in LOOKUP_SLOTS:
            continue
        entry = describe_site(image, site)
        entry["jni"] = name
        found.append(entry)
    return found


def imports_by_origin(path: Path) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = defaultdict(list)
    for item in read_library(path).imports:
        grouped[item.origin].append(item.name)
    return {origin: sorted(names) for origin, names in sorted(grouped.items())}


def import_calls(image: ElfImage, sites: list[CallSite]) -> dict[str, list[dict]]:
    """Distinct constant argument sets for selected imported functions."""
    seen: dict[str, Counter] = defaultdict(Counter)
    for site in sites:
        if site.kind != "plt" or site.name not in INTEREST:
            continue
        key = json.dumps(describe_site(image, site)["args"])
        seen[site.name][key] += 1
    return {name: [{"args": json.loads(key), "count": count} for key, count in counts.most_common(CAPTURE_LIMIT)]
            for name, counts in sorted(seen.items())}


def walk_with_callees(walker: FlowWalker, entry: int, depth: int, seen: set[int]) -> list[CallSite]:
    """Call sites of entry and of its direct callees, down to depth levels."""
    if entry in seen:
        return []
    seen.add(entry)
    sites, callees = walker.walk(entry)
    if depth == 0:
        return sites
    for callee in sorted(callees)[:MAX_CALLEES]:
        sites += walk_with_callees(walker, callee, depth - 1, seen)
    return sites


def startup_entries(image: ElfImage, natives: list[dict]) -> dict[str, int]:
    """Entry points the Java side calls during start-up, by name."""
    entries = {}
    if "JNI_OnLoad" in image.exports:
        entries["JNI_OnLoad"] = image.exports["JNI_OnLoad"]
    for native in natives:
        if native["name"] in STARTUP_NATIVES and native["function"] != "0x0":
            entries[native["name"]] = int(native["function"], 16)
    return entries


def startup_lookups(image: ElfImage, walker: FlowWalker, names: dict[int, str],
                    natives: list[dict]) -> dict[str, list[dict]]:
    """JNI lookups reached from each start-up entry, within two call levels."""
    result: dict[str, list[dict]] = {}
    for name, entry in startup_entries(image, natives).items():
        sites = walk_with_callees(walker, entry, STARTUP_DEPTH, set())
        result[name] = jni_lookups(image, sites, names)
    return result


def analyse_library(path: Path, names: dict[int, str]) -> dict:
    image = open_image(path)
    walker = FlowWalker(image)
    sites = walker.sweep()
    natives: list[dict] = []
    for site in sites:
        if site.kind == "indirect" and site.slot == 215 and isinstance(site.args[2], int):
            natives += read_natives(image, site.args[2], site.args[3] if isinstance(site.args[3], int) else 0)
    return {
        "needed": read_library(path).needed,
        "imports_by_origin": imports_by_origin(path),
        "natives_registered": natives,
        "jni_lookups": jni_lookups(image, sites, names),
        "import_calls": import_calls(image, sites),
        "startup_lookups": startup_lookups(image, walker, names, natives),
        "call_sites": len(sites),
    }


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--libs-dir", default=os.environ.get("IAMFISH_ANDROID_LIBS_DIR", ""))
    parser.add_argument("--variants", default="Release,Development")
    parser.add_argument("--out", default=str(ROOT / "generated" / "switch-android-evidence.json"))
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if not args.libs_dir:
        print("[extract_android_evidence] --libs-dir or IAMFISH_ANDROID_LIBS_DIR is required", file=sys.stderr)
        return 2
    libs = Path(args.libs_dir).expanduser()
    variants = [v.strip() for v in args.variants.split(",") if v.strip()]
    names = load_slot_names()
    report = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "variants": {}}
    for variant in variants:
        report["variants"][variant] = {}
        for library in LIBRARIES:
            path = libs / variant / "Libs" / "arm64-v8a" / library
            if not path.is_file():
                print(f"[extract_android_evidence] missing library: {path}", file=sys.stderr)
                return 2
            report["variants"][variant][library] = analyse_library(path, names)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"[extract_android_evidence] report: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
