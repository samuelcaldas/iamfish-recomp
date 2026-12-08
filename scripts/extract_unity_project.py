#!/usr/bin/env python3
"""Extract the full I Am Fish Unity 2020.3.9f1 project via AssetRipper 2.0.0 in Docker.

Purpose:
    Validates disk headroom and path safety, builds/uses `iamfish-extract:latest`
    in Docker context `docker-dev`, drives AssetRipper `2.0.0` (`AssetRipper.GUI.Free`
    --headless) over its local HTTP API inside the container with
    `ScriptLanguageVersion=CSharp8_0`, `ScriptContentLevel=Level2`, and
    `ScriptExportMode=Decompiled`, promotes `ExportedProject/` into
    `generated/unity_project/`, and audits the extracted Unity project layout.

Inputs / CLI Arguments:
    --original-dir PATH     Path to game root containing `IAmFish_Data/`
                            (default: `original/I Am Fish`).
    --out-dir PATH          Target Unity project directory
                            (default: `generated/unity_project`, symlinked to
                            `/mnt/svn/iamfish_unity_project` when root disk < 35 GB).
    --stage-dir PATH        Bind-mounted staging directory for AssetRipper export
                            (default: `/mnt/svn/iamfish_export_stage` if writable,
                            else `generated/.extract_stage`).
    --docker-context NAME   Docker context to run `iamfish-extract:latest`
                            (default: `docker-dev`).
    --image NAME            Docker image tag (default: `iamfish-extract:latest`).
    --port INT              Container-local AssetRipper HTTP port (default: 18080).
    --skip-extract          Skip running AssetRipper and only audit existing `--out-dir`.
    --container-driver      Internal entrypoint executed inside the Docker container.
    -h, --help              Show CLI help and exit.

Environment Variables:
    IAMFISH_ORIGINAL_DIR       Default for `--original-dir`.
    IAMFISH_UNITY_PROJECT_DIR  Default for `--out-dir` (must NOT resolve inside the
                               git repository outside `generated/`).
    IAMFISH_EXPORT_STAGE_DIR   Default for `--stage-dir`.
    IAMFISH_DOCKER_CONTEXT     Default for `--docker-context`.

Outputs:
    - `generated/unity_project/` (or symlink -> `/mnt/svn/iamfish_unity_project/`)
    - `generated/logs/extract_unity_project.log`
    - `generated/logs/assetripper.log`
    - `generated/extraction-report.json`

Example Invocation:
    python3 scripts/extract_unity_project.py
    python3 scripts/extract_unity_project.py --skip-extract
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ORIGINAL_DIR = ROOT / "original" / "I Am Fish"
DEFAULT_SYMLINK_PATH = ROOT / "generated" / "unity_project"
DEFAULT_SVN_PROJECT_DIR = Path("/mnt/svn/iamfish_unity_project")
DEFAULT_SVN_STAGE_DIR = Path("/mnt/svn/iamfish_export_stage")
DEFAULT_LOCAL_STAGE_DIR = ROOT / "generated" / ".extract_stage"
LOGS_DIR = ROOT / "generated" / "logs"
REPORT_PATH = ROOT / "generated" / "extraction-report.json"
MIN_ROOT_FREE_BYTES = 35 * 1024 * 1024 * 1024
MIN_STAGE_FREE_BYTES = 25 * 1024 * 1024 * 1024


class SettingsFormParser(HTMLParser):
    """Parse AssetRipper `/Settings/Edit` HTML form inputs and selects."""

    def __init__(self) -> None:
        super().__init__()
        self.in_settings_form = False
        self.form_fields: dict[str, str] = {}
        self.checkboxes: dict[str, bool] = {}
        self.selects: dict[str, list[tuple[str, bool]]] = {}
        self._current_select: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        if tag == "form" and attr_map.get("action") == "/Settings/Update":
            self.in_settings_form = True
            return
        if not self.in_settings_form:
            return
        if tag == "input":
            self._handle_input(attr_map)
        elif tag == "select":
            name = attr_map.get("name")
            if name and "disabled" not in attr_map:
                self._current_select = name
                self.selects[name] = []
        elif tag == "option" and self._current_select is not None:
            value = attr_map.get("value") or ""
            selected = "selected" in attr_map
            self.selects[self._current_select].append((value, selected))

    def handle_endtag(self, tag: str) -> None:
        if tag == "form" and self.in_settings_form:
            self.in_settings_form = False
        elif tag == "select":
            self._current_select = None

    def _handle_input(self, attr_map: dict[str, str | None]) -> None:
        name = attr_map.get("name")
        if not name or "disabled" in attr_map:
            return
        input_type = (attr_map.get("type") or "text").lower()
        value = attr_map.get("value") or ""
        if input_type == "submit":
            return
        if input_type == "checkbox":
            checked = "checked" in attr_map
            self.checkboxes[name] = checked
            if checked:
                self.form_fields[name] = value
            return
        self.form_fields[name] = value

    def build_payload(self) -> dict[str, str]:
        """Return complete form key/value payload preserving current defaults."""
        payload = dict(self.form_fields)
        for name, options in self.selects.items():
            if not options:
                continue
            selected = next((val for val, is_sel in options if is_sel), options[0][0])
            payload[name] = selected
        return payload


class LogBuffer:
    """Tee structured progress messages to stdout and `extract_unity_project.log`."""

    def __init__(self, log_path: Path) -> None:
        self.log_path = log_path
        self.lines: list[str] = []

    def info(self, msg: str) -> None:
        stamp = datetime.now(timezone.utc).strftime("%H:%M:%S")
        line = f"[{stamp}] {msg}"
        self.lines.append(line)
        print(line, flush=True)

    def flush(self) -> None:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.log_path.write_text("\n".join(self.lines) + "\n", encoding="utf-8")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse host and container-driver arguments."""
    parser = argparse.ArgumentParser(
        description="Extract I Am Fish Unity 2020.3.9f1 project via AssetRipper 2.0.0."
    )
    parser.add_argument(
        "--original-dir",
        type=Path,
        default=Path(os.environ.get("IAMFISH_ORIGINAL_DIR") or DEFAULT_ORIGINAL_DIR),
        help="Path to original/I Am Fish directory.",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path(os.environ.get("IAMFISH_UNITY_PROJECT_DIR") or DEFAULT_SYMLINK_PATH),
        help="Target Unity project path (default: generated/unity_project).",
    )
    parser.add_argument(
        "--stage-dir",
        type=Path,
        default=Path(os.environ.get("IAMFISH_EXPORT_STAGE_DIR"))
        if os.environ.get("IAMFISH_EXPORT_STAGE_DIR")
        else None,
        help="Bind-mounted staging directory for AssetRipper export.",
    )
    parser.add_argument(
        "--docker-context",
        default=os.environ.get("IAMFISH_DOCKER_CONTEXT") or "docker-dev",
        help="Docker context name (default: docker-dev).",
    )
    parser.add_argument(
        "--image",
        default="iamfish-extract:latest",
        help="Docker image tag (default: iamfish-extract:latest).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=18080,
        help="AssetRipper HTTP port inside container (default: 18080).",
    )
    parser.add_argument(
        "--skip-extract",
        action="store_true",
        help="Skip extraction and only audit the existing --out-dir.",
    )
    parser.add_argument(
        "--container-driver",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    parser.add_argument("--input-dir", type=Path, default=Path("/work/original"), help=argparse.SUPPRESS)
    parser.add_argument("--export-dir", type=Path, default=Path("/work/export_stage/out"), help=argparse.SUPPRESS)
    parser.add_argument("--container-logs-dir", type=Path, default=Path("/work/logs"), help=argparse.SUPPRESS)
    return parser.parse_args(argv)


def http_get_text(url: str, timeout: float | None = 30.0) -> tuple[int, str]:
    """Perform HTTP GET and return (status_code, body_text)."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        return exc.code, body


def http_post_form(url: str, fields: dict[str, str], timeout: float | None = None) -> tuple[int, str]:
    """Perform application/x-www-form-urlencoded POST and return (status_code, body_text)."""
    encoded = urllib.parse.urlencode(fields).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=encoded,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        return exc.code, body


def wait_for_server(base_url: str, proc: subprocess.Popen[bytes], max_wait_s: float = 60.0) -> None:
    """Poll AssetRipper HTTP endpoint until HTTP 200 or process exit."""
    deadline = time.monotonic() + max_wait_s
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"AssetRipper exited prematurely with code {proc.returncode}")
        try:
            status, _ = http_get_text(f"{base_url}/", timeout=2.0)
            if status == 200:
                return
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(0.5)
    raise TimeoutError(f"AssetRipper did not become ready at {base_url} within {max_wait_s}s")


def configure_assetripper_settings(base_url: str) -> dict[str, Any]:
    """Fetch `/Settings/Edit`, preserve booleans, update C# 8.0 / Decompiled settings, verify."""
    status, html_before = http_get_text(f"{base_url}/Settings/Edit", timeout=30.0)
    if status != 200:
        raise RuntimeError(f"GET /Settings/Edit returned HTTP {status}")

    parser = SettingsFormParser()
    parser.feed(html_before)
    payload = parser.build_payload()
    required_overrides = {
        "ScriptLanguageVersion": "CSharp8_0",
        "ScriptContentLevel": "Level2",
        "ScriptExportMode": "Decompiled",
    }
    for key, val in required_overrides.items():
        if key not in parser.selects:
            raise RuntimeError(f"Expected <select name='{key}'> not found on /Settings/Edit")
        available = [opt for opt, _ in parser.selects[key]]
        if val not in available:
            raise RuntimeError(f"Option {val!r} unavailable for {key}: {available}")
        payload[key] = val

    post_status, _ = http_post_form(f"{base_url}/Settings/Update", payload, timeout=60.0)
    if post_status not in (200, 302):
        raise RuntimeError(f"POST /Settings/Update returned HTTP {post_status}")

    verify_status, html_after = http_get_text(f"{base_url}/Settings/Edit", timeout=30.0)
    if verify_status != 200:
        raise RuntimeError(f"Verification GET /Settings/Edit returned HTTP {verify_status}")
    verify_parser = SettingsFormParser()
    verify_parser.feed(html_after)
    verified_payload = verify_parser.build_payload()
    for key, expected in required_overrides.items():
        actual = verified_payload.get(key)
        if actual != expected:
            raise RuntimeError(f"Settings verification failed for {key}: expected {expected}, got {actual}")

    return {
        "initial_checkboxes": parser.checkboxes,
        "verified_checkboxes": verify_parser.checkboxes,
        "submitted_payload": payload,
        "verified_settings": {k: verified_payload.get(k) for k in required_overrides},
    }


def stop_process(proc: subprocess.Popen[bytes]) -> int | None:
    """Terminate AssetRipper cleanly with SIGTERM then SIGKILL fallback."""
    if proc.poll() is not None:
        return proc.returncode
    proc.send_signal(signal.SIGTERM)
    try:
        return proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()
        return proc.wait(timeout=5)


def run_container_driver(args: argparse.Namespace) -> int:
    """Run inside `iamfish-extract:latest` to drive AssetRipper HTTP API."""
    logs_dir = args.container_logs_dir
    logs_dir.mkdir(parents=True, exist_ok=True)
    ar_log_path = logs_dir / "assetripper.log"
    ar_stdout_path = logs_dir / "assetripper_stdout.log"
    driver_result_path = logs_dir / "container_driver_result.json"
    if ar_log_path.exists():
        ar_log_path.unlink()

    home_dir = Path("/tmp/assetripper_home")
    home_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["HOME"] = str(home_dir)

    args.export_dir.parent.mkdir(parents=True, exist_ok=True)
    base_url = f"http://127.0.0.1:{args.port}"
    cmd = [
        "/opt/AssetRipper/AssetRipper.GUI.Free",
        "--headless",
        "--port",
        str(args.port),
        "--log",
        "--log-path",
        str(ar_log_path),
    ]

    result: dict[str, Any] = {
        "started_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "base_url": base_url,
        "input_dir": str(args.input_dir),
        "export_dir": str(args.export_dir),
    }

    with ar_stdout_path.open("wb") as stdout_fp:
        proc = subprocess.Popen(cmd, stdout=stdout_fp, stderr=subprocess.STDOUT, env=env)
        try:
            wait_for_server(base_url, proc)
            result["settings"] = configure_assetripper_settings(base_url)

            load_t0 = time.monotonic()
            load_status, _ = http_post_form(
                f"{base_url}/LoadFolder",
                {"Path": str(args.input_dir)},
                timeout=None,
            )
            result["load_folder"] = {
                "http_status": load_status,
                "duration_sec": round(time.monotonic() - load_t0, 2),
            }
            if load_status not in (200, 302):
                raise RuntimeError(f"POST /LoadFolder returned HTTP {load_status}")

            export_t0 = time.monotonic()
            export_status, _ = http_post_form(
                f"{base_url}/Export/UnityProject",
                {"Path": str(args.export_dir), "CreateSubfolder": "false"},
                timeout=None,
            )
            result["export_unity_project"] = {
                "http_status": export_status,
                "duration_sec": round(time.monotonic() - export_t0, 2),
            }
            if export_status not in (200, 302):
                raise RuntimeError(f"POST /Export/UnityProject returned HTTP {export_status}")

            failed_entries: dict[str, Any] = {}
            for endpoint in ("/FailedFiles/View", "/FailedFiles/StackTrace", "/FailedFiles"):
                ff_status, ff_body = http_get_text(f"{base_url}{endpoint}", timeout=30.0)
                failed_entries[endpoint] = {"http_status": ff_status, "body": ff_body[:50000]}
            result["failed_files_endpoints"] = failed_entries
        finally:
            result["assetripper_exit_code"] = stop_process(proc)

    log_text = ar_log_path.read_text(encoding="utf-8", errors="replace") if ar_log_path.is_file() else ""
    result["finished_post_export"] = "finished post-export" in log_text.lower()
    result["completed_at_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    driver_result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    if not result["finished_post_export"]:
        print("[container-driver] ERROR: AssetRipper log missing 'Finished post-export' marker", file=sys.stderr)
        return 1
    return 0


def is_within(path: Path, parent: Path) -> bool:
    """Return True if `path` resolves inside `parent` (inclusive)."""
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def validate_output_location(out_arg: Path, log: LogBuffer) -> Path:
    """Validate `--out-dir` / `IAMFISH_UNITY_PROJECT_DIR` and provision symlink if needed."""
    resolved = out_arg.resolve()
    repo_root = ROOT.resolve()
    generated_root = (ROOT / "generated").resolve()

    if is_within(resolved, repo_root) and not is_within(resolved, generated_root):
        raise ValueError(
            f"Unsafe IAMFISH_UNITY_PROJECT_DIR / --out-dir inside repository outside generated/: {resolved}"
        )

    unres_out = Path(os.path.realpath(out_arg.parent)) / out_arg.name
    unres_default = Path(os.path.realpath(DEFAULT_SYMLINK_PATH.parent)) / DEFAULT_SYMLINK_PATH.name
    is_default_target = unres_out == unres_default
    if not is_default_target:
        resolved.mkdir(parents=True, exist_ok=True)
        if not os.access(resolved, os.W_OK):
            raise PermissionError(f"Output directory is not writable: {resolved}")
        return resolved

    if DEFAULT_SYMLINK_PATH.is_symlink():
        target = DEFAULT_SYMLINK_PATH.resolve()
        if not target.is_dir() or not os.access(target, os.W_OK):
            raise PermissionError(f"Symlink target {DEFAULT_SYMLINK_PATH} -> {target} is missing or not writable")
        log.info(f"Using existing symlink {DEFAULT_SYMLINK_PATH} -> {target}")
        return target

    root_free = shutil.disk_usage(ROOT).free
    if DEFAULT_SVN_PROJECT_DIR.is_dir() and os.access(DEFAULT_SVN_PROJECT_DIR, os.W_OK):
        if DEFAULT_SYMLINK_PATH.exists():
            raise RuntimeError(
                f"{DEFAULT_SYMLINK_PATH} exists as a non-symlink while {DEFAULT_SVN_PROJECT_DIR} is provisioned."
            )
        DEFAULT_SYMLINK_PATH.parent.mkdir(parents=True, exist_ok=True)
        DEFAULT_SYMLINK_PATH.symlink_to(DEFAULT_SVN_PROJECT_DIR)
        log.info(f"Created symlink {DEFAULT_SYMLINK_PATH} -> {DEFAULT_SVN_PROJECT_DIR}")
        return DEFAULT_SVN_PROJECT_DIR

    if root_free < MIN_ROOT_FREE_BYTES:
        raise RuntimeError(
            f"Root filesystem free space ({root_free / (1024**3):.1f} GB) is below 35 GB and "
            f"{DEFAULT_SVN_PROJECT_DIR} is not writable. Provision {DEFAULT_SVN_PROJECT_DIR} owned by "
            f"{os.getuid()}:{os.getgid()} or set IAMFISH_UNITY_PROJECT_DIR to a writable external directory."
        )

    DEFAULT_SYMLINK_PATH.mkdir(parents=True, exist_ok=True)
    return DEFAULT_SYMLINK_PATH.resolve()


def resolve_stage_dir(stage_arg: Path | None, target_dir: Path, log: LogBuffer) -> Path:
    """Resolve writable staging directory outside repo root when `/mnt/svn` is available."""
    if stage_arg is not None:
        candidate = stage_arg.resolve()
        if is_within(candidate, ROOT.resolve()) and not is_within(candidate, (ROOT / "generated").resolve()):
            raise ValueError(f"Unsafe stage dir inside repo outside generated/: {candidate}")
        candidate.mkdir(parents=True, exist_ok=True)
        if not os.access(candidate, os.W_OK):
            raise PermissionError(f"Stage directory is not writable: {candidate}")
        return candidate

    if DEFAULT_SVN_STAGE_DIR.is_dir() and os.access(DEFAULT_SVN_STAGE_DIR, os.W_OK):
        return DEFAULT_SVN_STAGE_DIR

    if not is_within(target_dir, ROOT.resolve()):
        sibling_stage = target_dir.parent / f".{target_dir.name}_stage"
        if os.access(target_dir.parent, os.W_OK):
            sibling_stage.mkdir(parents=True, exist_ok=True)
            return sibling_stage

    root_free = shutil.disk_usage(ROOT).free
    if root_free < MIN_ROOT_FREE_BYTES:
        raise RuntimeError(
            f"Insufficient free space ({root_free / (1024**3):.1f} GB) on workspace disk and "
            f"{DEFAULT_SVN_STAGE_DIR} is not writable."
        )
    DEFAULT_LOCAL_STAGE_DIR.mkdir(parents=True, exist_ok=True)
    log.info(f"Using local staging dir {DEFAULT_LOCAL_STAGE_DIR}")
    return DEFAULT_LOCAL_STAGE_DIR


def check_disk_headroom(target_dir: Path, stage_dir: Path, log: LogBuffer) -> dict[str, Any]:
    """Check and log disk usage for workspace, `/var/lib/docker`, target, and stage."""
    paths_to_check: dict[str, Path] = {
        "workspace": ROOT,
        "target_dir": target_dir,
        "stage_dir": stage_dir,
    }
    docker_dir = Path("/var/lib/docker")
    if docker_dir.exists() and os.access(docker_dir, os.R_OK):
        paths_to_check["docker_storage"] = docker_dir

    metrics: dict[str, Any] = {}
    for label, path in paths_to_check.items():
        usage = shutil.disk_usage(path)
        metrics[label] = {
            "path": str(path),
            "total_gb": round(usage.total / (1024**3), 2),
            "free_gb": round(usage.free / (1024**3), 2),
        }
        log.info(f"Disk headroom [{label}] ({path}): {metrics[label]['free_gb']} GB free / {metrics[label]['total_gb']} GB total")

    if shutil.disk_usage(stage_dir).free < MIN_STAGE_FREE_BYTES:
        raise RuntimeError(f"Stage directory {stage_dir} has less than 25 GB free.")
    if shutil.disk_usage(target_dir).free < MIN_STAGE_FREE_BYTES:
        raise RuntimeError(f"Target directory {target_dir} has less than 25 GB free.")
    return metrics


def ensure_docker_image(docker_context: str, image: str, log: LogBuffer) -> None:
    """Verify `iamfish-extract:latest` exists in `docker-dev` or build it via `tools/docker_tools.py`."""
    inspect = subprocess.run(
        ["docker", "--context", docker_context, "image", "inspect", image],
        capture_output=True,
        text=True,
        check=False,
    )
    if inspect.returncode == 0:
        log.info(f"Docker image {image} ready in context {docker_context}.")
        return
    log.info(f"Docker image {image} not found in {docker_context}; building via tools/docker_tools.py extract...")
    build = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "docker_tools.py"), "extract", "--context", docker_context],
        cwd=str(ROOT),
        check=False,
    )
    if build.returncode != 0:
        raise RuntimeError(f"Failed to build {image} (exit code {build.returncode})")


def clean_directory_contents(directory: Path) -> None:
    """Remove all entries inside `directory` without deleting `directory` itself."""
    if not directory.is_dir():
        directory.mkdir(parents=True, exist_ok=True)
        return
    for entry in directory.iterdir():
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry)
        else:
            entry.unlink()


def promote_exported_project(export_out: Path, target_dir: Path, log: LogBuffer) -> dict[str, Any]:
    """Promote AssetRipper's `<export_out>/ExportedProject/*` (or direct root) into `target_dir`."""
    nested_root = export_out / "ExportedProject"
    if (nested_root / "Assets").is_dir():
        source_root = nested_root
        layout_mode = "ExportedProject_nested"
    elif (export_out / "Assets").is_dir():
        source_root = export_out
        layout_mode = "direct_root"
    else:
        entries = sorted(p.name for p in export_out.iterdir()) if export_out.is_dir() else []
        raise RuntimeError(f"ExportedProject/Assets missing under {export_out} (found: {entries})")

    promoted_entries: list[str] = []
    clean_directory_contents(target_dir)
    for item in sorted(source_root.iterdir()):
        dest = target_dir / item.name
        shutil.move(str(item), str(dest))
        promoted_entries.append(item.name)

    log.info(f"Promoted {promoted_entries} ({layout_mode}) -> {target_dir}")
    return {
        "layout_mode": layout_mode,
        "source_root": str(source_root),
        "promoted_entries": promoted_entries,
    }


def parse_unity_guid_map(target_dir: Path) -> dict[str, str]:
    """Map Unity `.meta` GUID -> relative asset path for `Assets/` and `Packages/`."""
    guid_map: dict[str, str] = {}
    guid_re = re.compile(r"^guid:\s*([0-9a-fA-F]{32})\s*$", re.MULTILINE)
    for base_name in ("Assets", "Packages"):
        base_dir = target_dir / base_name
        if not base_dir.is_dir():
            continue
        for meta_path in base_dir.rglob("*.meta"):
            try:
                text = meta_path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            match = guid_re.search(text)
            if match:
                asset_path = meta_path.with_suffix("")
                try:
                    rel = str(asset_path.relative_to(target_dir))
                except ValueError:
                    rel = str(asset_path)
                guid_map[match.group(1).lower()] = rel
    return guid_map


def scan_csharp8_markers(scripts_dir: Path) -> dict[str, Any]:
    """Scan a sample/full set of `.cs` files under `Assets/Scripts/` for C# > 8.0 syntax."""
    patterns = {
        "file_scoped_namespace": re.compile(r"^\s*namespace\s+[A-Za-z_][A-Za-z0-9_.]*\s*;\s*$", re.MULTILINE),
        "global_using": re.compile(r"^\s*global\s+using\s+", re.MULTILINE),
        "record_type": re.compile(r"\b(?:record\s+(?:class|struct)?\s*[A-Za-z_])"),
        "unsigned_right_shift": re.compile(r">>>=?"),
        "target_typed_new": re.compile(r"(?:=\s*|\breturn\s+|,\s*|\(\s*)new\s*\("),
        "raw_string_literal": re.compile(r'"""'),
    }
    counts = {key: 0 for key in patterns}
    samples: list[dict[str, Any]] = []
    cs_files = sorted(scripts_dir.rglob("*.cs")) if scripts_dir.is_dir() else []

    for cs_file in cs_files:
        try:
            text = cs_file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for key, regex in patterns.items():
            matches = regex.findall(text)
            if not matches:
                continue
            counts[key] += len(matches)
            if len(samples) < 30:
                samples.append({"pattern": key, "file": str(cs_file.relative_to(scripts_dir)), "count": len(matches)})

    return {
        "scanned_cs_files": len(cs_files),
        "counts": counts,
        "samples": samples,
    }


def sample_scene_script_bindings(target_dir: Path, guid_map: dict[str, str]) -> dict[str, Any]:
    """Inspect `m_Script` `{fileID, guid}` bindings in scenes/prefabs (especially Rewired & packages)."""
    script_re = re.compile(r"m_Script:\s*\{fileID:\s*(-?\d+),\s*guid:\s*([0-9a-fA-F]{32}),\s*type:\s*(\d+)\}")
    unity_files = sorted((target_dir / "Assets").rglob("*.unity"))
    prefab_files = sorted((target_dir / "Assets").rglob("*.prefab"))[:25]
    seen_guids: dict[str, dict[str, Any]] = {}

    for yaml_path in [*unity_files[:5], *prefab_files]:
        try:
            with yaml_path.open("r", encoding="utf-8", errors="replace") as fp:
                for line in fp:
                    match = script_re.search(line)
                    if not match:
                        continue
                    file_id, guid, asset_type = match.group(1), match.group(2).lower(), match.group(3)
                    if guid in seen_guids:
                        seen_guids[guid]["occurrences"] += 1
                        continue
                    resolved = guid_map.get(guid, "<unresolved/builtin>")
                    seen_guids[guid] = {
                        "guid": guid,
                        "sample_file_id": file_id,
                        "type": int(asset_type),
                        "resolved_asset": resolved,
                        "occurrences": 1,
                    }
        except OSError:
            continue

    rewired_bindings = [v for v in seen_guids.values() if "rewired" in v["resolved_asset"].lower()]
    dll_bindings = [v for v in seen_guids.values() if v["resolved_asset"].lower().endswith(".dll")]
    unresolved = [v for v in seen_guids.values() if v["resolved_asset"] == "<unresolved/builtin>"]
    return {
        "sampled_scenes": len(unity_files[:5]),
        "sampled_prefabs": len(prefab_files),
        "unique_script_guids": len(seen_guids),
        "rewired_bindings": rewired_bindings[:20],
        "dll_script_bindings_count": len(dll_bindings),
        "dll_script_bindings_sample": dll_bindings[:20],
        "unresolved_or_builtin_count": len(unresolved),
        "unresolved_or_builtin_sample": unresolved[:20],
    }


def parse_assetripper_log_summary(ar_log_path: Path) -> dict[str, Any]:
    """Summarize AssetRipper log completion marker, warnings, and errors."""
    if not ar_log_path.is_file():
        return {"present": False, "finished_post_export": False, "warnings": [], "errors": []}

    text = ar_log_path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    warnings: list[str] = []
    errors: list[str] = []
    for line in lines:
        lower = line.lower()
        if "[error]" in lower or "fatal" in lower or "exception" in lower:
            if len(errors) < 100:
                errors.append(line[:300])
        elif "[warning]" in lower or "[warn]" in lower:
            if len(warnings) < 100:
                warnings.append(line[:300])

    return {
        "present": True,
        "line_count": len(lines),
        "finished_post_export": "finished post-export" in text.lower(),
        "tail_lines": lines[-15:],
        "warning_count_sampled": len(warnings),
        "error_count_sampled": len(errors),
        "warnings_sample": warnings[:25],
        "errors_sample": errors[:25],
    }


def parse_editor_build_settings(ebs_path: Path) -> list[dict[str, Any]]:
    """Extract scene entries from `ProjectSettings/EditorBuildSettings.asset`."""
    if not ebs_path.is_file():
        return []
    text = ebs_path.read_text(encoding="utf-8", errors="replace")
    entries: list[dict[str, Any]] = []
    block_re = re.compile(
        r"-\s+enabled:\s*(\d+)\s+path:\s*(.+?)\s+guid:\s*([0-9a-fA-F]{32})",
        re.MULTILINE,
    )
    for match in block_re.finditer(text):
        entries.append(
            {
                "enabled": match.group(1) == "1",
                "path": match.group(2).strip(),
                "guid": match.group(3).lower(),
            }
        )
    return entries


def check_git_hygiene() -> dict[str, Any]:
    """Verify `git status -s` shows no tracked/unignored files under `generated/` or `original/`."""
    proc = subprocess.run(
        ["git", "status", "-s"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    leaks = [
        line
        for line in lines
        if any(seg in line for seg in ("generated/", "original/", ".dll", ".exe", ".ulf"))
    ]
    return {
        "returncode": proc.returncode,
        "status_lines": lines,
        "forbidden_leaks": leaks,
        "clean_of_extracted_artifacts": len(leaks) == 0,
    }


def audit_extracted_project(
    target_dir: Path,
    promotion_info: dict[str, Any] | None,
    disk_metrics: dict[str, Any] | None,
    log: LogBuffer,
) -> dict[str, Any]:
    """Audit extracted Unity project structure, scenes, scripts, plugins, and git hygiene."""
    assets_dir = target_dir / "Assets"
    packages_dir = target_dir / "Packages"
    settings_dir = target_dir / "ProjectSettings"
    if not assets_dir.is_dir() or not settings_dir.is_dir():
        raise RuntimeError(f"Extracted Unity project incomplete under {target_dir}")

    project_version_path = settings_dir / "ProjectVersion.txt"
    project_version = project_version_path.read_text(encoding="utf-8", errors="replace").strip() if project_version_path.is_file() else ""

    manifest_path = packages_dir / "manifest.json"
    manifest_data: Any = None
    if manifest_path.is_file():
        manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))

    scene_files = sorted(assets_dir.rglob("*.unity"))
    scene_list = [
        {
            "path": str(scene.relative_to(target_dir)),
            "size_bytes": scene.stat().st_size,
        }
        for scene in scene_files
    ]
    build_settings_scenes = parse_editor_build_settings(settings_dir / "EditorBuildSettings.asset")

    scripts_dir = assets_dir / "Scripts"
    script_assemblies: list[dict[str, Any]] = []
    if scripts_dir.is_dir():
        for entry in sorted(scripts_dir.iterdir()):
            if entry.is_dir():
                cs_count = sum(1 for _ in entry.rglob("*.cs"))
                asmdefs = [str(p.relative_to(scripts_dir)) for p in sorted(entry.rglob("*.asmdef"))]
                csprojs = [str(p.relative_to(scripts_dir)) for p in sorted(entry.rglob("*.csproj"))]
                script_assemblies.append(
                    {
                        "name": entry.name,
                        "cs_files": cs_count,
                        "asmdefs": asmdefs,
                        "csprojs": csprojs,
                    }
                )
            elif entry.suffix in (".cs", ".asmdef", ".csproj"):
                script_assemblies.append({"name": entry.name, "type": "file"})

    plugins_dir = assets_dir / "Plugins"
    plugin_files = [
        {
            "path": str(p.relative_to(target_dir)),
            "size_bytes": p.stat().st_size,
        }
        for p in sorted(plugins_dir.rglob("*"))
        if p.is_file() and p.suffix != ".meta"
    ] if plugins_dir.is_dir() else []

    guid_map = parse_unity_guid_map(target_dir)
    script_bindings = sample_scene_script_bindings(target_dir, guid_map)
    csharp_scan = scan_csharp8_markers(scripts_dir)

    driver_result_path = LOGS_DIR / "container_driver_result.json"
    driver_result = json.loads(driver_result_path.read_text(encoding="utf-8")) if driver_result_path.is_file() else None
    ar_log_summary = parse_assetripper_log_summary(LOGS_DIR / "assetripper.log")
    git_hygiene = check_git_hygiene()

    assets_subdirs = sorted(p.name for p in assets_dir.iterdir() if p.is_dir())
    report = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "target_dir": str(target_dir),
        "symlink_path": str(DEFAULT_SYMLINK_PATH) if DEFAULT_SYMLINK_PATH.is_symlink() else None,
        "disk_metrics": disk_metrics,
        "promotion": promotion_info,
        "project_version_txt": project_version,
        "packages_manifest": manifest_data,
        "assets_top_subdirs": assets_subdirs,
        "scenes": {
            "count": len(scene_list),
            "files": scene_list,
            "editor_build_settings": build_settings_scenes,
        },
        "scripts_layout": {
            "scripts_dir_exists": scripts_dir.is_dir(),
            "total_cs_files": sum(1 for _ in scripts_dir.rglob("*.cs")) if scripts_dir.is_dir() else 0,
            "total_asmdef_files": sum(1 for _ in assets_dir.rglob("*.asmdef")),
            "total_csproj_files": sum(1 for _ in target_dir.rglob("*.csproj")),
            "top_entries": script_assemblies,
        },
        "plugins_layout": {
            "plugins_dir_exists": plugins_dir.is_dir(),
            "file_count": len(plugin_files),
            "files": plugin_files[:100],
        },
        "csharp8_syntax_audit": csharp_scan,
        "sample_m_script_bindings": script_bindings,
        "assetripper_driver": driver_result,
        "assetripper_log_summary": ar_log_summary,
        "git_hygiene": git_hygiene,
    }
    log.info(
        f"Audit complete: scenes={len(scene_list)}, scripts={report['scripts_layout']['total_cs_files']}, "
        f"plugins={len(plugin_files)}, git_clean={git_hygiene['clean_of_extracted_artifacts']}"
    )
    return report


def run_extraction_container(
    args: argparse.Namespace,
    original_dir: Path,
    stage_dir: Path,
    log: LogBuffer,
) -> None:
    """Launch `iamfish-extract:latest` via `docker --context docker-dev run`."""
    export_parent = stage_dir / "out"
    if export_parent.exists():
        shutil.rmtree(export_parent)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    driver_result_path = LOGS_DIR / "container_driver_result.json"
    if driver_result_path.exists():
        driver_result_path.unlink()

    script_path = Path(__file__).resolve()
    uid_gid = f"{os.getuid()}:{os.getgid()}"
    docker_cmd = [
        "docker",
        "--context",
        args.docker_context,
        "run",
        "--rm",
        "--user",
        uid_gid,
        "-v",
        f"{original_dir.resolve()}:/work/original:ro",
        "-v",
        f"{stage_dir.resolve()}:/work/export_stage",
        "-v",
        f"{LOGS_DIR.resolve()}:/work/logs",
        "-v",
        f"{script_path}:/work/extract_driver.py:ro",
        args.image,
        "python3",
        "/work/extract_driver.py",
        "--container-driver",
        "--port",
        str(args.port),
        "--input-dir",
        "/work/original",
        "--export-dir",
        "/work/export_stage/out",
        "--container-logs-dir",
        "/work/logs",
    ]
    log.info(f"Running AssetRipper container ({args.image}) as {uid_gid}...")
    t0 = time.monotonic()
    proc = subprocess.run(docker_cmd, cwd=str(ROOT), check=False)
    elapsed = round(time.monotonic() - t0, 2)
    log.info(f"Container exited with code {proc.returncode} in {elapsed}s")
    if proc.returncode != 0:
        raise RuntimeError(f"AssetRipper extraction container failed with exit code {proc.returncode}")


def main(argv: list[str] | None = None) -> int:
    """Entry point for both host orchestrator and container-driver modes."""
    args = parse_args(argv)
    if args.container_driver:
        return run_container_driver(args)

    log = LogBuffer(LOGS_DIR / "extract_unity_project.log")
    try:
        original_dir = args.original_dir.resolve()
        if not (original_dir / "IAmFish_Data").is_dir():
            raise FileNotFoundError(f"IAmFish_Data not found under {original_dir}")

        target_dir = validate_output_location(args.out_dir, log)
        stage_dir = resolve_stage_dir(args.stage_dir, target_dir, log)
        disk_metrics = check_disk_headroom(target_dir, stage_dir, log)

        promotion_info: dict[str, Any] | None = None
        if not args.skip_extract:
            ensure_docker_image(args.docker_context, args.image, log)
            run_extraction_container(args, original_dir, stage_dir, log)
            promotion_info = promote_exported_project(stage_dir / "out", target_dir, log)

        report = audit_extracted_project(target_dir, promotion_info, disk_metrics, log)
        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        log.info(f"Wrote extraction report: {REPORT_PATH}")

        if not report["git_hygiene"]["clean_of_extracted_artifacts"]:
            raise RuntimeError(
                f"Git hygiene check failed: {report['git_hygiene']['forbidden_leaks']}"
            )
        if not args.skip_extract and not report["assetripper_log_summary"].get("finished_post_export"):
            raise RuntimeError("AssetRipper log missing 'Finished post-export' completion marker")
    except Exception as exc:
        log.info(f"ERROR: {exc}")
        log.flush()
        print(f"[extract_unity_project] ERROR: {exc}", file=sys.stderr)
        return 1

    log.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
