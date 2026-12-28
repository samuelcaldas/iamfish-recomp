#!/usr/bin/env python3
"""Automated Linux UI flow test: Menu -> Save Slot -> Map -> In-Game with screenshots & crash detection.

Purpose:
    Launches IAmFish.x86_64 on DISPLAY=:0, drives UI navigation via xdotool,
    captures screenshots to .playwright-mcp/, and monitors the process + log
    for crashes, hangs, NullReferenceException, or DllNotFoundException.
Inputs/Args:
    --binary PATH     Path to IAmFish.x86_64 (default: generated/builds/linux/IAmFish.x86_64)
    --display STR     X11 DISPLAY (default: :0)
    --report PATH     Output JSON report (default: generated/linux-ui-flow-report.json)
Env Vars:
    DISPLAY, VK_ICD_FILENAMES
Output Location:
    generated/linux-ui-flow-report.json, .playwright-mcp/flow/<run-id>/, generated/logs/linux_ui_flow.log
Example Invocation:
    python3 scripts/test_linux_ui_flow.py
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urp_evidence import frame, fingerprint

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BIN = ROOT / "generated" / "builds" / "linux" / "IAmFish.x86_64"
SCREENSHOT_DIR = ROOT / ".playwright-mcp"
LOG_PATH = ROOT / "generated" / "logs" / "linux_ui_flow.log"
DEFAULT_REPORT = ROOT / "generated" / "linux-ui-flow-report.json"
MAP_LEVEL_PANEL_OPEN_KEY = "Return"
# Rewired maps both Space and Return to ButtonA; Return is the key verified in the player.
MAP_LEVEL_START_KEY = "Return"
# Prior runs proved the StartOfLevel timeline stays active past 90 seconds;
# wait briefly for naturally short variants, then exercise the visible Skip UI.
GAMEPLAY_CUTSCENE_TIMEOUT_SECONDS = 10
GAMEPLAY_CUTSCENE_SKIP_OPEN_KEY = "Escape"
GAMEPLAY_CUTSCENE_SKIP_CONFIRM_KEY = "Return"
GAMEPLAY_CUTSCENE_SKIP_SELECTION_TRACE = r"\[CutScenePauseSelectionTrace\] selected=SKIP CUTSCENE active=True"
SAVE_PANEL_VISIBLE_TRACE = r"(?m)^\[UIPanelTrace\] show-after panel=SavesMenu\b.*activeSelf=True activeInHierarchy=True"
SAVE_SLOT_EXISTS_TRACE = r"(?m)^1 - Save exists True\s*$"


def find_window(display: str, proc: subprocess.Popen, timeout: float = 45.0) -> str | None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            return None
        res = subprocess.run(
            ["xdotool", "search", "--onlyvisible", "--pid", str(proc.pid), "--name", "IAmFish"],
            env={**os.environ, "DISPLAY": display},
            capture_output=True,
            text=True,
            timeout=5,
        )
        ids = [line.strip() for line in res.stdout.splitlines() if line.strip()]
        if ids:
            return ids[-1]
        time.sleep(1.0)
    return None


def capture(display: str, win_id: str, name: str) -> str:
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    out = SCREENSHOT_DIR / name
    subprocess.run(
        ["import", "-window", win_id, str(out)],
        env={**os.environ, "DISPLAY": display},
        check=True,
        timeout=15,
    )
    return str(out)


def focus_window(display: str, win_id: str) -> None:
    env = {**os.environ, "DISPLAY": display}
    try:
        subprocess.run(["xdotool", "windowactivate", "--sync", win_id], env=env, check=True, timeout=3)
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError):
        subprocess.run(["xdotool", "windowfocus", "--sync", win_id], env=env, check=True, timeout=3)


def move_mouse(display: str, win_id: str, x: int, y: int) -> None:
    env = {**os.environ, "DISPLAY": display}
    focus_window(display, win_id)
    # A synchronous move can hang while Unity still has a locked pointer. The
    # first movement is a wake-up signal; after Rewired switches controller,
    # the second movement from click() places the pointer on the button.
    subprocess.run(["xdotool", "mousemove", "--window", win_id, str(x), str(y)], env=env, check=True, timeout=5)
    # The pointer movement also switches Rewired out of a locked controller
    # mode. Let Unity apply that cursor-state change before pressing the UI.
    time.sleep(0.5)


def click(display: str, win_id: str, x: int, y: int) -> None:
    env = {**os.environ, "DISPLAY": display}
    move_mouse(display, win_id, x, y)
    # Give low-FPS player frames time to observe both the pointer position and
    # the button press; a near-instant XTest click can fall between frames.
    time.sleep(0.5)
    subprocess.run(["xdotool", "mousedown", "1"], env=env, check=True, timeout=5)
    try:
        time.sleep(0.5)
    finally:
        subprocess.run(["xdotool", "mouseup", "1"], env=env, check=True, timeout=5)


def press_key(display: str, win_id: str, key: str) -> None:
    env = {**os.environ, "DISPLAY": display}
    focus_window(display, win_id)
    subprocess.run(["xdotool", "keydown", key], env=env, check=True, timeout=5)
    try:
        time.sleep(0.5)
    finally:
        subprocess.run(["xdotool", "keyup", key], env=env, check=True, timeout=5)


def recognize_text(screenshot: Path) -> str | None:
    """Return visible screenshot text when Tesseract is available."""
    executable = shutil.which("tesseract")
    if executable is None:
        return None
    result = subprocess.run(
        [executable, str(screenshot), "stdout", "--psm", "6"],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if result.returncode != 0:
        return None
    return result.stdout


def has_save_slots_title(text: str | None) -> bool:
    if not text:
        return False
    normalized = " ".join(text.casefold().split())
    # AssetRipper's scene object is titled "SELECT GAME"; localization on
    # some targets resolves it to English or Brazilian Portuguese.
    return any(
        title in normalized
        for title in ("select save data", "select game", "selecionar jogo")
    )


def internal_frame_is_fresh(path: Path, previous_mtime_ns: int | None) -> bool:
    """Do not accept a save-panel PNG left behind by a previous player run."""
    if not path.is_file():
        return False
    return previous_mtime_ns is None or path.stat().st_mtime_ns > previous_mtime_ns


def has_save_panel_runtime_evidence(
    log_path: Path,
    internal_frame: Path,
    run_started_ns: int,
) -> bool:
    """Use fresh Unity panel capture and runtime traces when OCR cannot read the overlay."""
    if not internal_frame_is_fresh(internal_frame, run_started_ns) or not log_path.is_file():
        return False
    log_text = log_path.read_text(encoding="utf-8", errors="ignore")
    return bool(
        re.search(SAVE_PANEL_VISIBLE_TRACE, log_text)
        and re.search(SAVE_SLOT_EXISTS_TRACE, log_text)
    )


def ui_flow_completed(
    menu_loaded: bool,
    slots_open: bool,
    map_loaded: bool,
    gameplay_loaded: bool,
    gameplay_cutscene_completed: bool,
) -> bool:
    """Report navigation separately from whether display captures meet review dimensions."""
    return all((menu_loaded, slots_open, map_loaded, gameplay_loaded, gameplay_cutscene_completed))


def capture_evidence_complete(evidence: list[dict]) -> bool:
    return bool(evidence) and all(item["status"] == "pending_review" for item in evidence)


def collect_internal_panel_frame(
    log_path: Path,
    destination: Path,
    run_started_ns: int,
    panel_type: str = "SavesMenu",
) -> Path | None:
    """Copy this run's Unity panel capture from the instance-ID path in its log."""
    if not log_path.is_file():
        return None
    log_text = log_path.read_text(encoding="utf-8", errors="ignore")
    matches = re.findall(
        rf"(?m)^\[UIPanelCaptureTrace\] panel={re.escape(panel_type)} path=(.*?) frame=\d+\s*$",
        log_text,
    )
    for raw_path in reversed(matches):
        source = Path(raw_path)
        if not source.is_file() or source.stat().st_mtime_ns <= run_started_ns:
            continue
        if source.resolve() != destination.resolve():
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        return destination
    return None


def default_log_path(graphics_api: str, input_mode: str) -> Path:
    if graphics_api == "vulkan" and input_mode == "auto":
        return LOG_PATH
    return LOG_PATH.with_name(f"linux_ui_flow_{graphics_api}_{input_mode}.log")


def wait_for_log(pattern: str, timeout: float = 45.0, offset: int = 0) -> int | None:
    deadline = time.time() + timeout
    rx = re.compile(pattern, re.MULTILINE)
    while time.time() < deadline:
        if LOG_PATH.is_file():
            txt = LOG_PATH.read_text(encoding="utf-8", errors="ignore")
            m = rx.search(txt, pos=offset)
            if m:
                return m.end()
        time.sleep(1.0)
    return None


def main() -> int:
    global LOG_PATH, SCREENSHOT_DIR
    parser = argparse.ArgumentParser(description="Automated Linux UI flow test to in-game.")
    parser.add_argument("--binary", type=Path, default=DEFAULT_BIN)
    parser.add_argument("--display", default=os.environ.get("DISPLAY", ":0"))
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--log-path", type=Path, help="Per-run player log path; defaults to an API/input-specific file.")
    parser.add_argument(
        "--internal-frame",
        type=Path,
        help="Unity ScreenCapture output for the save panel; used when the X11 Vulkan window capture is stale.",
    )
    parser.add_argument(
        "--cutscene-pause-frame",
        type=Path,
        help="Unity ScreenCapture output for the cutscene pause panel and its selected Skip button.",
    )
    parser.add_argument(
        "--input-mode",
        choices=("auto", "keyboard", "mouse"),
        default="auto",
        help="Use keyboard Submit or mouse click to open Saves; auto tries both.",
    )
    parser.add_argument(
        "--graphics-api",
        choices=("vulkan", "glcore"),
        default="vulkan",
        help="Graphics backend for this player run; glcore is a diagnostic comparison, Vulkan is the release gate.",
    )
    args = parser.parse_args()
    LOG_PATH = args.log_path or default_log_path(args.graphics_api, args.input_mode)
    capture_prefix = "flow" if args.input_mode == "auto" else "flow_" + args.input_mode

    if not args.binary.is_file():
        print(f"Binary not found: {args.binary}", file=sys.stderr)
        return 1

    import iamfish_storage
    player_manifest = iamfish_storage.identity(args.binary.parent)
    args.binary = args.binary.resolve()
    LOG_PATH = LOG_PATH.resolve()
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    if LOG_PATH.is_file():
        LOG_PATH.unlink()

    SCREENSHOT_DIR = ROOT / '.playwright-mcp' / 'flow' / str(time.time_ns())
    SCREENSHOT_DIR.mkdir(parents=True)
    args.internal_frame = args.internal_frame or SCREENSHOT_DIR / 'saves.png'
    args.cutscene_pause_frame = args.cutscene_pause_frame or SCREENSHOT_DIR / 'pause.png'
    env = {
        **os.environ,
        'IAMFISH_CAPTURE_DIR': str(SCREENSHOT_DIR),
        **iamfish_storage.player_environment(),
        "DISPLAY": args.display,
        "VK_ICD_FILENAMES": os.environ.get("VK_ICD_FILENAMES", "/usr/share/vulkan/icd.d/radeon_icd.json"),
    }
    graphics_flag = "-force-vulkan" if args.graphics_api == "vulkan" else "-force-glcore"
    proc = subprocess.Popen(
        [
            str(args.binary),
            graphics_flag,
            "-iamfish-ui-test",
            "-screen-fullscreen", "0",
            "-screen-width", "1280",
            "-screen-height", "720",
            "-logFile", str(LOG_PATH),
        ],
        env=env,
        cwd=SCREENSHOT_DIR,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    screenshots = []
    error = None
    menu_loaded = False
    gameplay_loaded = False
    slots_open = False
    save_buttons_built = False
    save_panel_text = None
    x11_save_panel_text = None
    save_panel_capture_source = None
    capture_disagreement = False
    save_panel_runtime_trace_confirmed = False
    map_loaded = False
    input_mode_switch_detected = False
    panel_trace_completed = False
    after_play_capture = None
    slot_selection_input = None
    mouse_fallback_attempted = False
    map_continue_input = None
    gameplay_cutscene_completed = False
    gameplay_cutscene_skipped = False
    cutscene_pause_selection_detected = False
    ui_loading_priority_confirmed = False
    internal_frame_mtime_before_run = None
    if args.internal_frame is not None and args.internal_frame.is_file():
        internal_frame_mtime_before_run = args.internal_frame.stat().st_mtime_ns
    cutscene_pause_frame_mtime_before_run = None
    if args.cutscene_pause_frame is not None and args.cutscene_pause_frame.is_file():
        cutscene_pause_frame_mtime_before_run = args.cutscene_pause_frame.stat().st_mtime_ns
    run_started_ns = time.time_ns()
    try:
        win_id = find_window(args.display, proc, timeout=45.0)
        if not win_id:
            raise RuntimeError("IAmFish exited before a window appeared" if proc.poll() is not None else "IAmFish window did not appear within 45s")
        probe_pos = wait_for_log(r"\[UIFlowTest\] Background loading priority=High", timeout=15.0)
        if probe_pos is None:
            raise RuntimeError("Player did not enable UI-flow loading priority")
        ui_loading_priority_confirmed = True
        pos = wait_for_log(r"Shell: current state = Ready", timeout=90.0, offset=probe_pos)
        if pos is None:
            raise RuntimeError("Shell did not reach Ready state within 90s")
        pos = wait_for_log(r"MainMenuEnvironment", timeout=45.0, offset=pos) or pos
        loaded_pos = wait_for_log(r"SceneSuccessfullyLoaded", timeout=120.0, offset=pos)
        if loaded_pos is None:
            raise RuntimeError("Main menu scene did not report SceneSuccessfullyLoaded")
        pos = loaded_pos
        menu_loaded = True
        time.sleep(5.0)
        screenshots.append(capture(args.display, win_id, capture_prefix + "_01_menu.png"))

        save_menu_pos = wait_for_log(r"1 - Save exists (?:True|False)", timeout=3.0, offset=pos)
        if save_menu_pos is None and args.input_mode != "mouse":
            press_key(args.display, win_id, "Return")
            save_menu_pos = wait_for_log(r"1 - Save exists (?:True|False)", timeout=6.0, offset=pos)
        if save_menu_pos is None and args.input_mode in ("auto", "keyboard"):
            # Try Submit while the menu's initial selectable is still active.
            # Rewired clears EventSystem selection when it switches to mouse.
            press_key(args.display, win_id, "space")
            save_menu_pos = wait_for_log(r"1 - Save exists (?:True|False)", timeout=4.0, offset=pos)
        if save_menu_pos is None and args.input_mode in ("auto", "mouse"):
            # A modifier-only key does not count as Rewired button activity on
            # some Linux backends. Switch to mouse explicitly before clicking.
            if args.input_mode == "auto":
                press_key(args.display, win_id, "F10")
            mouse_keyboard_pos = wait_for_log(r"current controller MouseKeyboard", timeout=10.0)
            input_mode_switch_detected = mouse_keyboard_pos is not None
            if input_mode_switch_detected:
                time.sleep(1.0)
            move_mouse(args.display, win_id, 250, 200)
            # Some Rewired backends switch controller only after observing
            # pointer movement. Let cursor unlocking settle before the click.
            mouse_keyboard_pos = wait_for_log(r"current controller MouseKeyboard", timeout=5.0, offset=pos)
            input_mode_switch_detected = input_mode_switch_detected or mouse_keyboard_pos is not None
            click(args.display, win_id, 250, 200)  # Play Game
            mouse_keyboard_pos = wait_for_log(r"current controller MouseKeyboard", timeout=5.0, offset=pos)
            input_mode_switch_detected = input_mode_switch_detected or mouse_keyboard_pos is not None
            time.sleep(2.0)
            after_play_capture = capture(args.display, win_id, capture_prefix + "_02_after_play_click.png")
            save_menu_pos = wait_for_log(r"1 - Save exists (?:True|False)", timeout=6.0, offset=pos)
        if save_menu_pos is None:
            if after_play_capture:
                screenshots.append(after_play_capture)
            reason = "Play did not open the save-slot panel"
            reason += (
                "; Rewired switched to MouseKeyboard but no save-slot buttons were built"
                if input_mode_switch_detected
                else "; Rewired did not report MouseKeyboard input"
            )
            raise RuntimeError(reason)
        save_buttons_built = True
        pos = save_menu_pos
        show_after_pos = wait_for_log(
            r"\[UIPanelTrace\] show-after panel=SavesMenu",
            timeout=8.0,
            offset=save_menu_pos,
        )
        if show_after_pos is not None:
            panel_trace_completed = True
            pos = show_after_pos
        time.sleep(3.0)
        slots_capture = Path(capture(args.display, win_id, capture_prefix + "_02_slots.png"))
        screenshots.append(str(slots_capture))
        x11_save_panel_text = recognize_text(slots_capture)
        save_panel_text = x11_save_panel_text
        if args.internal_frame is not None:
            deadline = time.time() + 15.0
            while time.time() < deadline:
                collect_internal_panel_frame(LOG_PATH, args.internal_frame, run_started_ns)
                if internal_frame_is_fresh(args.internal_frame, internal_frame_mtime_before_run):
                    break
                time.sleep(0.25)
            collect_internal_panel_frame(LOG_PATH, args.internal_frame, run_started_ns)
            if internal_frame_is_fresh(args.internal_frame, internal_frame_mtime_before_run):
                screenshots.append(str(args.internal_frame))
                internal_text = recognize_text(args.internal_frame)
                if has_save_slots_title(internal_text):
                    save_panel_text = internal_text
                    save_panel_capture_source = "unity_internal"
                    capture_disagreement = not has_save_slots_title(x11_save_panel_text)
                elif has_save_panel_runtime_evidence(LOG_PATH, args.internal_frame, run_started_ns):
                    save_panel_capture_source = "unity_internal_runtime_trace"
                    save_panel_runtime_trace_confirmed = True
                    capture_disagreement = not has_save_slots_title(x11_save_panel_text)
        if save_panel_capture_source is None:
            save_panel_capture_source = "x11_window"
        if save_panel_text is None and not save_panel_runtime_trace_confirmed:
            raise RuntimeError(
                "Save-slot buttons were built, but panel visibility could not be verified because Tesseract is unavailable or failed"
            )
        slots_open = has_save_slots_title(save_panel_text) or save_panel_runtime_trace_confirmed
        if not slots_open:
            raise RuntimeError(
                "Save-slot buttons were built, but the SELECT SAVE DATA panel title was not visible"
            )

        save_log = LOG_PATH.read_text(encoding="utf-8", errors="ignore")[:pos]
        if not re.search(SAVE_SLOT_EXISTS_TRACE, save_log):
            raise RuntimeError("Save slot 1 is empty; the UI flow requires an existing save")
        scene_pos = wait_for_log(
            r"^Loading scene[ \t]*:[ \t]*MapScene[ \t]*$",
            timeout=3.0,
            offset=pos,
        )
        if scene_pos is None and args.input_mode != "mouse":
            # Submit may still work when a selectable is active. Rewired can
            # switch to MouseKeyboard after the first key event and clear the
            # EventSystem selection, so do not retry the same key for minutes.
            press_key(args.display, win_id, "Return")
            scene_pos = wait_for_log(r"^Loading scene[ \t]*:[ \t]*MapScene[ \t]*$", timeout=8.0, offset=pos)
            if scene_pos is not None:
                slot_selection_input = "keyboard_submit"
        if scene_pos is None:
            # The screenshot confirms the first slot occupies this point at
            # 1280x720. This also handles Rewired clearing selection when it
            # changes from keyboard navigation to MouseKeyboard.
            mouse_fallback_attempted = True
            click(args.display, win_id, 330, 300)  # Save slot 1 card
            scene_pos = wait_for_log(
                r"^Loading scene[ \t]*:[ \t]*MapScene[ \t]*$",
                timeout=30.0,
                offset=pos,
            )
            if scene_pos is not None:
                slot_selection_input = "mouse_click"
        if scene_pos is None:
            raise RuntimeError("Selecting File 1 did not load the map scene")
        loaded_pos = wait_for_log(r"SceneSuccessfullyLoaded", timeout=120.0, offset=scene_pos)
        if loaded_pos is None:
            raise RuntimeError("Map scene did not report SceneSuccessfullyLoaded")
        pos = loaded_pos
        time.sleep(5.0)
        map_loaded = True
        screenshots.append(capture(args.display, win_id, capture_prefix + "_03_level_select.png"))

        if args.input_mode == "mouse":
            # Select the level icon. The level info panel starts with PC
            # Button A; the serialized Rewired map accepts Return.
            click(args.display, win_id, 610, 420)
            map_continue_input = "mouse_select_keyboard_button_a_return"
        else:
            press_key(args.display, win_id, MAP_LEVEL_PANEL_OPEN_KEY)
            map_continue_input = "keyboard_submit_button_a_return"
        panel_open_pos = wait_for_log(
            r"\[UIPanelTrace\] show-after panel=MapLevelInfo\b",
            timeout=8.0,
            offset=pos,
        )
        if panel_open_pos is None and args.input_mode == "mouse":
            # Vulkan's synthetic mouse position can remain at (0, 0). Keep the
            # map flow testable through the same keyboard navigation as the
            # save panel when that click does not open the level details.
            press_key(args.display, win_id, MAP_LEVEL_PANEL_OPEN_KEY)
            map_continue_input = "keyboard_submit_button_a_return"
            panel_open_pos = wait_for_log(
                r"\[UIPanelTrace\] show-after panel=MapLevelInfo\b",
                timeout=8.0,
                offset=pos,
            )
        if panel_open_pos is not None:
            pos = panel_open_pos
        else:
            # The panel trace is diagnostic-only. Allow its animation to start
            # before invoking the PC Button A action if traces are unavailable.
            time.sleep(1.0)
        time.sleep(2.0)
        press_key(args.display, win_id, MAP_LEVEL_START_KEY)
        scene_pos = wait_for_log(
            r"^Loading scene[ \t]*:[ \t]*(?!MainMenuEnvironment[ \t]*$|MapScene[ \t]*$)[^\r\n]+$",
            timeout=120.0,
            offset=pos,
        )
        if scene_pos is None:
            raise RuntimeError("UI flow did not load a gameplay scene after Continue")
        time.sleep(5.0)
        screenshots.append(capture(args.display, win_id, capture_prefix + "_04_after_level_start.png"))
        loaded_pos = wait_for_log(r"SceneSuccessfullyLoaded", timeout=300.0, offset=scene_pos)
        if loaded_pos is None:
            raise RuntimeError("Gameplay scene did not report SceneSuccessfullyLoaded")
        gameplay_loaded = True
        cutscene_end_pos = wait_for_log(
            r"\[CutSceneService\] Finished cutscene, time:",
            timeout=GAMEPLAY_CUTSCENE_TIMEOUT_SECONDS,
            offset=loaded_pos,
        )
        if cutscene_end_pos is None:
            # Escape opens cutscene pause; verify its Skip button is selected
            # before using Rewired ButtonA so the submit cannot silently miss.
            press_key(args.display, win_id, GAMEPLAY_CUTSCENE_SKIP_OPEN_KEY)
            pause_panel_pos = wait_for_log(
                r"\[UIPanelTrace\] show-after panel=CutScenePause\b",
                timeout=10.0,
                offset=loaded_pos,
            )
            if pause_panel_pos is not None:
                selection_pos = wait_for_log(
                    GAMEPLAY_CUTSCENE_SKIP_SELECTION_TRACE,
                    timeout=5.0,
                    offset=pause_panel_pos,
                )
                if selection_pos is not None:
                    cutscene_pause_selection_detected = True
                    if args.cutscene_pause_frame is not None:
                        wait_for_log(
                            r"\[UIPanelCaptureTrace\] panel=CutScenePause path=",
                            timeout=5.0,
                            offset=selection_pos,
                        )
                    time.sleep(1.0)
                    press_key(args.display, win_id, GAMEPLAY_CUTSCENE_SKIP_CONFIRM_KEY)
                    cutscene_end_pos = wait_for_log(
                        r"\[CutSceneService\] Finished cutscene, time:",
                        timeout=20.0,
                        offset=selection_pos,
                    )
                    gameplay_cutscene_skipped = cutscene_end_pos is not None
            if cutscene_end_pos is None:
                raise RuntimeError(
                    "StartOfLevel cutscene did not finish naturally or through a selected pause-screen Skip button"
                )
        gameplay_cutscene_completed = True
        pos = cutscene_end_pos
        time.sleep(5.0)
        screenshots.append(capture(args.display, win_id, capture_prefix + "_05_ingame.png"))
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        error = str(exc)
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                proc.kill()

    cutscene_pause_capture_source = None
    if args.cutscene_pause_frame is not None:
        collect_internal_panel_frame(
            LOG_PATH,
            args.cutscene_pause_frame,
            run_started_ns,
            panel_type="CutScenePause",
        )
        if internal_frame_is_fresh(args.cutscene_pause_frame, cutscene_pause_frame_mtime_before_run):
            screenshots.append(str(args.cutscene_pause_frame))
            cutscene_pause_capture_source = "unity_internal"

    log_text = LOG_PATH.read_text(encoding="utf-8", errors="ignore") if LOG_PATH.is_file() else ""
    input_mode_switch_detected = input_mode_switch_detected or bool(
        re.search(r"(?m)^current controller MouseKeyboard\s*$", log_text)
    )
    null_refs = len(re.findall(r"NullReferenceException", log_text))
    dll_not_found = len(re.findall(r"DllNotFoundException", log_text))
    segfault = bool(re.search(r"SIGSEGV|Caught fatal signal", log_text))
    process_exit_code = proc.returncode
    unexpected_exit = process_exit_code not in (None, 0, -15, -9)
    loaded_scenes = [name.strip() for name in re.findall(r"(?m)^Loading scene\s*:\s*(.+)$", log_text)]
    evidence = [frame(Path(path)) for path in screenshots]
    flow_completed = ui_flow_completed(
        menu_loaded, slots_open, map_loaded, gameplay_loaded, gameplay_cutscene_completed
    )
    captures_complete = capture_evidence_complete(evidence)

    report = {
        "crashed": segfault or unexpected_exit,
        "null_reference_exceptions": null_refs,
        "dll_not_found_exceptions": dll_not_found,
        "player_manifest": player_manifest,
        "settings_sha256": fingerprint(args.binary),
        "frames": evidence,
        "slots_open": slots_open,
        "save_buttons_built": save_buttons_built,
        "save_panel_text": save_panel_text,
        "x11_save_panel_text": x11_save_panel_text,
        "save_panel_capture_source": save_panel_capture_source,
        "save_panel_capture_disagreement": capture_disagreement,
        "save_panel_runtime_trace_confirmed": save_panel_runtime_trace_confirmed,
        "save_panel_visible": slots_open,
        "capture_evidence_complete": captures_complete,
        "internal_frame": str(args.internal_frame) if args.internal_frame else None,
        "map_loaded": map_loaded,
        "flow_completed": flow_completed,
        "menu_loaded": menu_loaded,
        "input_mode_switch_detected": input_mode_switch_detected,
        "gameplay_loaded": gameplay_loaded,
        "gameplay_cutscene_completed": gameplay_cutscene_completed,
        "gameplay_cutscene_skipped": gameplay_cutscene_skipped,
        "cutscene_pause_selection_detected": cutscene_pause_selection_detected,
        "ui_loading_priority_confirmed": ui_loading_priority_confirmed,
        "cutscene_pause_capture_source": cutscene_pause_capture_source,
        "cutscene_pause_frame": str(args.cutscene_pause_frame) if args.cutscene_pause_frame else None,
        "loaded_scenes": loaded_scenes,
        "error": error,
        "process_exit_code": process_exit_code,
        "screenshots": screenshots,
        "input_mode": args.input_mode,
        "graphics_api": args.graphics_api,
        "slot_selection_input": slot_selection_input,
        "mouse_fallback_attempted": mouse_fallback_attempted,
        "map_continue_input": map_continue_input,
        "panel_trace_completed": panel_trace_completed,
        "log_path": str(LOG_PATH),
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    iamfish_storage.archive(args.report, [LOG_PATH], SCREENSHOT_DIR)
    print(json.dumps(report, indent=2))
    return 1 if (error or report["crashed"] or null_refs > 0 or dll_not_found > 0 or not flow_completed) else 0


if __name__ == "__main__":
    import iamfish_storage
    raise SystemExit(iamfish_storage.cli(main))
