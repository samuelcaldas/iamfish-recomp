# Quality Gates — I Am Fish Port & Recompilation

Automated quality gates enforce repository integrity, C# 8.0 compatibility, Unity compilation, and runtime validation before advancing between targets (**Linux → Android → Nintendo Switch**).

## Active Gates

| Gate | Command / Hook | Scope & Pass Criteria |
|---|---|---|
| **Gate 0: Static & Repo Hygiene** | `python3 tools/check_all.py` | Platform header parity (`tools/check_platform_header.py`), no tracked binaries/generated assets. Exit `0`. |
| **Gate A: Offline Roslyn C# 8.0** | `python3 scripts/verify_unity_compile.py --gate-a-only` | Compiles `UnityEngine.UI`, `UnityEditor.UI`, all active `.asmdef`, and `Assembly-CSharp` with `-langversion:8.0` in `iamfish-unity:2020.3.9f1`. `0` errors. |
| **Gate B: Unity Editor Batchmode** | `python3 scripts/verify_unity_compile.py --license-file ~/.local/share/unity3d/Unity/Unity_lic.ulf` | Full Unity `2020.3.9f1` Editor import and script compilation in `docker-dev`. `0` C# errors. |
| **Gate Linux: Build & Vulkan Smoke** | `python3 scripts/build_unity_linux.py` (`tests/test_build_unity_linux.py`) | Builds `StandaloneLinux64` (`IAmFish.x86_64`), launches on host hardware Vulkan (`DISPLAY=:0`), verifies `LocalPlatform`, `TelemetryService`, `FallbackGraphicsSettings`, `Rewired`, and `0` `DllNotFoundException`/`NullReferenceException`. |

## Planned Gates (Android & Switch)

| Gate | Enforcement Point | Pass Criteria |
|---|---|---|
| **Gate URP/EGL** | `scripts/audit_urp_migration.py` + Unity `IPreprocessBuildWithReport` | `0` remaining `UnityEngine.Rendering.HighDefinition` C# refs, `0` `HDAdditional*` components, `0` `HDRP/*` materials, `OpenGLES3` enabled. |
| **Gate Android** | `scripts/build_unity_android.py` + `docker/Dockerfile.android` | Clean `arm64-v8a` IL2CPP `.apk` build + headless Android Emulator boot to main menu. |
| **Gate Switch** | `tools/build_switch.py` + `docker/Dockerfile.switch-emulator` | Clean `.nro` build (`devkitA64`/`libnx` + `switch-mesa` EGL) + `Ryujinx.Headless.SDL2` boot validation. |
