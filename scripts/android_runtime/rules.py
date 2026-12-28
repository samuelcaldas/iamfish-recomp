"""Rule table for the Android runtime audit.

Every rule is one regex applied to source lines. `action` names what the fix
is: `replace` (change the code), `link` (keep the type with link.xml), `stub`
(managed stand-in), `decision` (needs the user), `review` (read and judge) or
`none_needed` (cannot run on Android, nothing to do).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

SEVERITY_ORDER = ("blocker", "high", "medium", "low", "info")


@dataclass(frozen=True)
class Rule:
    """One regex check over source lines."""

    rule_id: str
    category: str
    pattern: re.Pattern[str]
    severity: str
    action: str
    note: str


def _rule(rule_id: str, category: str, pattern: str, severity: str, action: str, note: str) -> Rule:
    return Rule(rule_id, category, re.compile(pattern), severity, action, note)


CODE_RULES: tuple[Rule, ...] = (
    _rule("il2cpp.dynamic_code", "il2cpp", r"Reflection\.Emit|\bDynamicMethod\b|\bILGenerator\b|CSharpCodeProvider|System\.CodeDom|Expression\.Compile\(|\bAssembly\.Load(From)?\(",
          "high", "replace", "IL2CPP cannot generate or load code at runtime."),
    _rule("il2cpp.dynamic_keyword", "il2cpp", r"\bdynamic\s+\w+\s*[=;,)]",
          "high", "replace", "C# dynamic needs the runtime binder, which IL2CPP does not provide."),
    _rule("il2cpp.binary_serializer", "il2cpp", r"\bXmlSerializer\b|BinaryFormatter|SoapFormatter|DataContractSerializer|NetDataContractSerializer",
          "high", "decision", "Needs AOT-generated serializers or a replacement serializer."),
    _rule("reflection.string_type", "reflection", r"\bType\.GetType\(|\bActivator\.CreateInstance\(|\bGetMethod\(|\bGetField\(|\bGetProperty\(|\bMakeGenericType\(|\bMakeGenericMethod\(",
          "medium", "link", "Type found by name or built by reflection; the stripper can remove it (link.xml preserve or AOT hint)."),
    _rule("reflection.json_target", "reflection", r"JsonConvert\.DeserializeObject<",
          "medium", "link", "Newtonsoft builds this type by reflection; its members must survive stripping."),
    _rule("platform.unity_editor_api", "platform", r"^\s*using UnityEditor\b|(?<![\w\"])UnityEditor\.",
          "blocker", "replace", "UnityEditor API referenced by player code; a player build fails to compile."),
    _rule("platform.runtime_platform", "platform", r"RuntimePlatform\.(Windows|WindowsPlayer|StandaloneWindows\w*|LinuxPlayer|Linux|OSXPlayer)\b|Platform\.(Windows|Linux)\b",
          "medium", "review", "Branch on a desktop platform; Android takes the other branch."),
    _rule("platform.hardcoded_windows", "platform", r"\"Windows\"|DefaultPlatformName\s*=",
          "medium", "review", "Hard-coded Windows name; wrong for Android paths and bank folders."),
    _rule("platform.process_spawn", "platform", r"new\s+Process\b|Process\.Start\(",
          "high", "replace", "Process creation is not available in an Android sandbox."),
    _rule("platform.win32_interop", "platform", r"Microsoft\.Win32|SafeHandle\b",
          "medium", "replace", "Win32 interop type in player code."),
    _rule("network.plain_http", "network", r"\"http://[^\"]+\"",
          "medium", "review", "Plain-HTTP endpoint; Android blocks cleartext traffic by default."),
    _rule("network.external_endpoint", "network", r"\"https?://(?!127\.0\.0\.1|localhost)[^\"]+\"",
          "medium", "review", "External endpoint in player code; check consent and LGPD before shipping."),
    _rule("network.debug_server", "network", r"HttpListener|TcpListener|127\.0\.0\.1",
          "high", "decision", "Opens a listening socket on the device."),
    _rule("gpu.compute", "gpu", r"\.Dispatch\(|\bComputeBuffer\b|\bGraphicsBuffer\b|SetRandomWriteTarget|CopyCounterValue|\bComputeShader\b|enableRandomWrite",
          "high", "decision", "Needs compute shaders; the Android GLES3 target has none (see the file-level guard summary)."),
    _rule("gpu.async_readback", "gpu", r"AsyncGPUReadback|supportsAsyncGPUReadback",
          "medium", "review", "Async GPU readback is not guaranteed on GLES3; verify on device."),
    _rule("io.data_path", "io", r"Application\.dataPath",
          "medium", "review", "Application.dataPath is the read-only APK path on Android."),
    _rule("io.write_outside_persistent", "io", r"\b(File|Directory)\.(Write|Create|Delete|Move|Copy|Replace)\w*\(",
          "medium", "review", "File write; confirm it targets persistentDataPath."),
)

# Rules matched on the file text as a whole, not per active line.
SHADER_RULES: tuple[Rule, ...] = (
    _rule("gpu.geometry_or_random_write_shader", "gpu", r"#pragma\s+(require\s+)?[^\n]*\b(geometry|randomwrite|tessellation|compute)\b",
          "high", "decision", "Shader needs geometry, random-write or compute features that GLES3 lacks."),
)

# P/Invoke libraries: android status and the fix each one needs.
NATIVE_LIBRARIES: dict[str, dict[str, str]] = {
    "AkSoundEngine": dict(action="stub", note="Wwise engine. No libAkSoundEngine.so exists for Android; the installer selects the managed stub by default."),
    "steam_api": dict(action="none_needed", note="Steamworks. Guarded by STEAMWORKS_GUARD, which excludes Android."),
    "steam_api64": dict(action="none_needed", note="Steamworks. Guarded by STEAMWORKS_GUARD, which excludes Android."),
    "sdkencryptedappticket64": dict(action="none_needed", note="Steamworks. Guarded by STEAMWORKS_GUARD, which excludes Android."),
    "SDL2": dict(action="fix_platform_detection", note="Rewired SDL2 input. Rewired picks SDL2 for Windows, OSX and Linux only; the game's DetectPlatform reports Windows, so Android reaches it."),
    "libSDL2-2.0.so.0": dict(action="fix_platform_detection", note="Rewired SDL2 input; same cause as SDL2."),
    "Rewired_DirectInput": dict(action="none_needed", note="Windows DirectInput; Rewired_Windows is excluded from Android by its asmdef."),
    "abci": dict(action="none_needed", note="Alembic native library; the Alembic assembly is removed by prepare."),
}
for _windows_library in ("user32.dll", "User32.dll", "User32", "kernel32.dll", "Kernel32.dll", "Kernel32",
                         "hid.dll", "setupapi.dll", "bthprops.cpl", "xinput1_1.dll", "xinput1_2.dll",
                         "xinput1_3.dll", "xinput9_1_0.dll", "xinput1_4.dll", "msvcrt.dll"):
    NATIVE_LIBRARIES[_windows_library] = dict(action="none_needed", note="Windows system library; only reachable from Rewired_Windows or PC-only code.")

DLL_IMPORT = re.compile(r"DllImport\(\s*\"([^\"]+)\"")
STREAMING_ASSETS = re.compile(r"streamingAssetsPath")
FILE_OPERATION = re.compile(r"\b(File|Directory|FileInfo|FileStream|StreamReader)\b")
FILE_GUARD = re.compile(r"\b(File|Directory)\.Exists\(")
PERSISTENT_ROOT = re.compile(r"persistentDataPath|temporaryCachePath")
COMPUTE_GUARD = re.compile(r"SystemInfo\.supportsComputeShaders")
HEADLESS_GUARD = re.compile(r"SystemInfo\.graphicsDeviceType")


def library_action(library: str) -> dict[str, str]:
    """Return the fix record for a P/Invoke library, defaulting to a decision."""
    return NATIVE_LIBRARIES.get(library, dict(action="decision", note="Unknown native library; no Android build is known."))
