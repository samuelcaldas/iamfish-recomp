# Linux PC Build Mode

## Purpose

Make the Linux Standalone PC player a useful development and validation artifact by default. Keep an explicit way to produce a non-development player when needed.

## Scope

- Applies to `StandaloneLinux64` builds made by `scripts/build_unity_linux.py` and its `IamFishLinuxBuild` Unity Editor helper.
- Does not change Android or Nintendo Switch build modes.

## Requirements

1. A PC/Linux build uses `BuildOptions.Development` by default.
2. `--release` explicitly produces a player with `BuildOptions.None`.
3. `--development` remains accepted as an explicit spelling for Development Build.
4. The Unity Editor helper uses Development Build when invoked without a mode argument and honors an explicit Release argument from the runner.
5. Every JSON build report produced records the selected mode.
6. The CLI help and Gate Linux documentation describe the default and Release opt-out.

## Acceptance

- CLI argument parsing defaults to Development Build and `--release` selects Release.
- The generated Unity helper defaults to development and can turn it off for an explicit Release invocation.
- Automated tests cover the CLI contract and helper source contract.
- Gate 0 passes.
