# Linux retention

Keep two reusable output directories, a and b, and one optional pinned baseline. The current symlink selects the latest successful build. The next build reuses the other directory. Promotion via `python3 scripts/manage_unity_builds.py promote-baseline --apply` copies the published player once and refuses replacement. No mutable player shares data files with a baseline.

A failed slot is eligible for cleanup after 24 hours with archived diagnostics. Output outside the managed directories is excluded. Diagnostic copies expire after 30 days if their complete manifest still matches and they are unpinned. Captures in .playwright-mcp and approved reports are retained for review. Store no evidence inside player directories.

IAMFISH_STORAGE_ROOT may select a dedicated iamfish-runtime directory directly under the mounted ~/source. IAMFISH_MIN_FREE_GIB may increase the 30 GiB floor. A cold Library reserves a further 25 GiB. Entry points serialize editor, player, audit and maintenance operations with a nonblocking file lock.
