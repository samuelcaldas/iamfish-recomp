"""Correct the shader records of a finished Android build and sign its APK again.

Purpose:
    fix_shader_records.py makes Unity group its drawing on Android and Switch. It changes the APK, which voids the
    signature, so the APK is aligned and signed again with the same debug key that Unity uses. The OBB has no
    signature. build_unity_android.py calls this after the editor ends; it is not run by itself.

Files written: the APK and the OBB, in place, each only after its corrected copy is complete.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import iamfish_storage as storage

ROOT = Path(__file__).resolve().parents[1]
CORRECTOR = ROOT / "scripts/fix_shader_records.py"
VENV_PYTHON = ROOT / ".venv/bin/python"
DEBUG_KEY = storage.SIGNING / "debug.keystore"
# Android's debug key has this password on every machine; it protects nothing.
DEBUG_KEY_OPTIONS = ("--ks", str(DEBUG_KEY), "--ks-pass", "pass:android", "--ks-key-alias", "androiddebugkey")


class ShaderRecordsError(Exception):
    """The package could not be corrected or signed; the message says which step failed."""


def run(command: list[str], java: Path | None = None) -> str:
    environment = {**os.environ, "JAVA_HOME": str(java)} if java else None
    done = subprocess.run(command, capture_output=True, text=True, check=False, env=environment)
    if done.returncode:
        raise ShaderRecordsError(f"{Path(command[0]).name}: {(done.stderr or done.stdout).strip()[-400:]}")
    return done.stdout


def signer(apk: Path, tools: Path, java: Path) -> str:
    """Digest of the certificate that signs the APK. A phone only updates a game that keeps it."""
    lines = run([str(tools / "apksigner"), "verify", "--print-certs", str(apk)], java).splitlines()
    return next((line.rsplit(" ", 1)[1] for line in lines if "SHA-256 digest" in line), "")


def corrected(package: Path) -> Path:
    """A copy of the package with correct records, beside it."""
    copy = package.with_name(package.name + ".corrected")
    copy.unlink(missing_ok=True)
    print(run([str(VENV_PYTHON), "-I", str(CORRECTOR), "--package", str(package), "--out", str(copy)]).strip())
    return copy


def correct_apk(apk: Path, player: Path, build_tools: str) -> None:
    """Correct, align and sign the APK. Raises ShaderRecordsError when the certificate would change."""
    tools, java = player / "SDK/build-tools" / build_tools, player / "OpenJDK"
    before = signer(apk, tools, java)
    copy, ready = corrected(apk), apk.with_name(apk.name + ".aligned")
    try:
        run([str(tools / "zipalign"), "-f", "-p", "4", str(copy), str(ready)])
        run([str(tools / "apksigner"), "sign", "--v4-signing-enabled", "false", *DEBUG_KEY_OPTIONS, str(ready)], java)
        if signer(ready, tools, java) != before:
            raise ShaderRecordsError("the debug key is not the one that Unity signed with")
        ready.replace(apk)
    finally:
        copy.unlink(missing_ok=True)
        ready.unlink(missing_ok=True)


def correct_build(output: Path, apk_name: str, player: Path, build_tools: str) -> None:
    """Correct the APK and every OBB in the folder of a finished build."""
    for obb in sorted(output.glob("*.obb")):
        corrected(obb).replace(obb)
    correct_apk(output / apk_name, player, build_tools)
