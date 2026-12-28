# Linux Unity storage

Keep large writes on the mounted ~/source filesystem, under iamfish-runtime outside Git. Reject missing mounts, the root device, path escapes and unapproved targets before writing. Reserve at least 30 GiB, account for cold Library initialization, warn at 85% and refuse heavy jobs at 90%. Never pull a missing editor image automatically. Mount Unity temporary storage on the same disk as the Library. Keep project inputs separate.

Use a single lock for build, compile, smoke, UI, player audit and maintenance. Publish the successful player atomically via current. Alternate two reusable directories to preserve the last successful build through failures. A pinned baseline is optional. Avoid hardlinks and unverified partial rebuilds. Runtime diagnostics must reuse the published executable. Keep evidence outside build directories and preserve approved records.

Acceptance requires offline guard and rotation tests, a dry inventory, then a controlled Development Build and smoke when a local editor image is available.

The host also has Unity Hub 2020.3.9f1 and bubblewrap. Support an explicit local editor mode with read-only editor and license mounts, the same project overlay and output paths as Docker, an isolated temporary home and no image downloads. Gate the first local build on the storage tests.
