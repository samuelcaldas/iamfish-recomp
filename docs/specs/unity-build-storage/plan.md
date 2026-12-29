# Rollout

1. Inventory mount points, active paths and legacy artifacts. Preserve historical reports and references.
2. Enforce a dedicated filesystem for players, cached Library, editor home, temporary data and runtime shader caches. Run offline storage and Linux tests.
3. Run maintenance in preview mode before applying it. Never scan legacy roots for automatic deletion.
4. Validate one Linux Development Build. Reuse that player for normal and diagnostic runs. Confirm that the current manifest run ID remains unchanged.
5. Pin a baseline only after review. Keep the visual remediation queue independent of build success.

Run from the repository root.

```sh
python3 scripts/manage_unity_builds.py inventory
python3 scripts/manage_unity_builds.py cleanup --dry-run
python3 scripts/manage_unity_builds.py cleanup --apply
python3 scripts/verify_unity_compile.py --local-editor
python3 scripts/build_unity_linux.py --local-editor --development --build-only
python3 scripts/run_linux_probe.py --mode normal
python3 scripts/run_linux_probe.py --mode depth
```

The Docker path requires the image to be present. The local Linux path uses bubblewrap and the licensed Unity Hub installation. The editor may still rewrite resources in the selected slot. Do not assume scripts-only compatibility for changes to a player.

## Fast folder

`~/iamfish-fast` holds the project, the caches and temporary files ([rule](spec.md#fast-folder-on-the-nvme-drive)). Moved on 2026-12-29 with `rsync -a`, which keeps file times, so Unity did not import unchanged assets again. A check after the copy found no difference.

| Build | On the mechanical disks | On the NVMe drive |
|---|---|---|
| Android, 1,530 files imported (sound, effects), 7 scenes | not measured | 13 min (780 s) |
| Android, few files changed, 8 scenes | not measured | 5.5 to 6.5 min (331 s and 389 s) |
| Android, 8 scenes, before sound and effects | 68 min (4,095 s) | |

The two rows are not the same build, so the gain is approximate. To set the folder up again, copy the project to `~/iamfish-fast/unity_project`, the Library folders to `~/iamfish-fast/cache/unity/2020.3.9f1/{linux,android}`, and point the link `generated/unity_project` at the copy.

## Local editor prerequisites

Use the Hub installation at `~/Unity/Hub/Editor/2020.3.9f1/Editor` with Linux playback support, a local Unity license, bubblewrap and prlimit. For a cold Library the combined compile command runs the Editor before Roslyn to populate URP assemblies.

On OpenSSL 3 hosts, the bundled Roslyn runtime can require libssl.so.1.1 and libcrypto.so.1.1. This host uses Ubuntu focal-updates libssl1.1 version 1.1.1f-1ubuntu2.24, extracted with dpkg-deb into `~/iamfish-fast/cache/compat/focal`. Verify the Ubuntu InRelease signatures and the package index and package SHA-256 before extraction. The editor process receives a read-only library mount and invariant .NET globalization. The host library search path remains unchanged.
