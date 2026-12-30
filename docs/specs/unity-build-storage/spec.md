# Linux Unity storage

Keep large writes on the mounted ~/source filesystem, under iamfish-runtime outside Git. Reject missing mounts, the root device, path escapes and unapproved targets before writing. Reserve at least 30 GiB, account for cold Library initialization, warn at 85% and refuse heavy jobs at 90%. Never pull a missing editor image automatically. Mount Unity temporary storage on the same disk as the Library. Keep project inputs separate.

## Fast folder on the NVMe drive

Approved by the user on 2026-12-29: "otimize o sistema de build e cache, reutilize cache e use o nvme". Both `~/source` and `/mnt/dados` are mechanical disks; the only fast drive holds the system.

- One folder on the system drive may hold build data: `~/iamfish-fast` (`IAMFISH_FAST_ROOT`). It holds what Unity reads and writes in small pieces: the Unity project (`unity_project/`, target of the `generated/unity_project` link), every Unity Library and other build cache (`cache/`, also the downloads of Gradle), and temporary files (`tmp/`).
- A job that needs space is refused when less than 60 GiB of the system drive would stay free, or when the drive is 90% full. The system comes first.
- Finished players, packages, evidence, locks and the Switch card stay under `~/source/iamfish-runtime`.
- The Library folder of the main project has a fixed name per target (`linux`, `android`), so moving the project does not cause a new import. Other projects keep a name made from their path. Linux and Android stay separate, because they import textures in different formats.

Acceptance: storage tests pass; after the move, a build does not import unchanged assets again; build times before and after are recorded in the [operations document](plan.md).

Use a single lock for build, compile, smoke, UI, player audit and maintenance. Publish the successful player atomically via current. Alternate two reusable directories to preserve the last successful build through failures. A pinned baseline is optional. Avoid hardlinks and unverified partial rebuilds. Runtime diagnostics must reuse the published executable. Keep evidence outside build directories and preserve approved records.

Acceptance requires offline guard and rotation tests, a dry inventory, then a controlled Development Build and smoke when a local editor image is available.

The host also has Unity Hub 2020.3.9f1 and bubblewrap. Support an explicit local editor mode with read-only editor and license mounts, the same project overlay and output paths as Docker, an isolated temporary home and no image downloads. Gate the first local build on the storage tests.
