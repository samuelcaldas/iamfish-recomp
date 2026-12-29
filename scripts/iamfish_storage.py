"""Host storage policy for Unity Linux. All mutating operations require the host lock."""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid

GIB = 1024 ** 3
VOLUME = Path.home() / "source"
ROOT = Path(os.environ.get("IAMFISH_STORAGE_ROOT") or VOLUME / "iamfish-runtime").expanduser()
PLAYERS = ROOT / "builds/linux"
CURRENT = PLAYERS / "current"
LINK = Path(__file__).resolve().parents[1] / "generated/builds/linux"
SLOTS = ("a", "b")
BINARY = "IAmFish.x86_64"


class StorageError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise StorageError(message)


def mounted():
    return VOLUME.is_mount() and VOLUME.stat().st_dev != Path("/").stat().st_dev


def check(path, heavy=False, extra=0):
    require(mounted(), f"Dedicated volume missing: {VOLUME}")
    require(ROOT.is_absolute() and ROOT.parent == VOLUME and ROOT.name.startswith("iamfish-runtime")
            and ROOT.resolve() == ROOT, f"Invalid managed root: {ROOT}")
    path = Path(path)
    require(path.is_relative_to(ROOT) and path.resolve() == path and not path.is_symlink(), f"Unsafe managed path: {path}")
    parent = path
    while not parent.exists():
        parent = parent.parent
    require(parent.stat().st_dev == VOLUME.stat().st_dev, f"Unexpected device: {parent}")
    if heavy:
        usage = shutil.disk_usage(parent)
        minimum = max(30, int(os.getenv("IAMFISH_MIN_FREE_GIB", "30"))) * GIB + extra
        percent = usage.used * 100 / (usage.used + usage.free)
        if percent >= 85:
            print(f"Storage warning: {parent} at {percent:.1f}%", file=sys.stderr)
        require(percent < 90 and usage.free >= minimum,
                f"Insufficient storage: {usage.free/GIB:.1f} GiB free, need {minimum/GIB:.1f} GiB and <90% used")
    return path


@contextlib.contextmanager
def locked():
    lock = check(ROOT / "locks/unity.lock")
    lock.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with lock.open("a") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise StorageError("Another Unity operation holds the storage lock") from None
        yield


def cli(main):
    if {"--help", "-h"}.intersection(sys.argv[1:]) or (
            "--container-gate-a" in sys.argv and (Path("/.dockerenv").exists() or Path("/work/unity_project").is_dir())):
        return main()
    try:
        with locked():
            return main()
    except (StorageError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"Unity storage: {exc}", file=sys.stderr)
        return 3


LINUX_TARGET = "StandaloneLinux64"
ANDROID_TARGET = "Android"


def library(project, target=LINUX_TARGET):
    """Managed Library per project and build target. Switching targets reimports everything, so each target gets its own."""
    identity = str(project.resolve())
    if target != LINUX_TARGET:
        identity += "#" + target
    key = hashlib.sha256(identity.encode()).hexdigest()[:12]
    return ROOT / "cache/unity/2020.3.9f1" / key / "Library"


EDITOR = Path.home() / "Unity/Hub/Editor/2020.3.9f1/Editor"


def preflight(project, cache, context, image, local=False, target=LINUX_TARGET, support="LinuxStandaloneSupport"):
    require(cache == library(project, target), f"Use the managed Library at {library(project, target)}")
    check(cache, True, 0 if (cache / "PackageCache").is_dir() else 25 * GIB)
    check(cache.parent / "Temp")
    check(cache.parent / ".Library.initializing")
    require(project.stat().st_dev != Path("/").stat().st_dev, "Project is on root disk")
    require(shutil.disk_usage(project).free >= 12 * GIB, "Project volume has less than 12 GiB free")
    require(shutil.disk_usage("/").free >= 20 * GIB, "Root disk has less than 20 GiB free")
    if local:
        require(shutil.which("bwrap") and (EDITOR / "Unity").is_file()
                and (EDITOR / "Data/PlaybackEngines" / support).is_dir(),
                f"Local Unity 2020.3.9f1 with {support} and bwrap required")
        check(ROOT / "tmp/local").mkdir(parents=True, exist_ok=True)
        check(ROOT / "tmp/local/unity_home/.local/share/unity3d/Unity").mkdir(parents=True, exist_ok=True)
        return
    endpoint = subprocess.check_output(["docker", "context", "inspect", context, "--format",
                                        "{{.Endpoints.docker.Host}}"], text=True).strip()
    require(endpoint.startswith("unix://"), "Local Docker bind mounts required")
    result = subprocess.run(["docker", "--context", context, "image", "inspect", image],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    require(result.returncode == 0, f"Local image missing: {image}. Automatic pull disabled.")
    check(ROOT / "tmp/unity").mkdir(parents=True, exist_ok=True)


def atomic_link(link, target):
    require(link.is_symlink() or not link.exists(), f"Refusing to replace directory: {link}")
    link.parent.mkdir(parents=True, exist_ok=True)
    tmp = link.with_name("." + uuid.uuid4().hex)
    tmp.symlink_to(target)
    tmp.replace(link)


def metadata(slot):
    return check(ROOT / "manifests" / (slot.name + ".json"))


def read(slot):
    path = metadata(slot)
    if not path.exists():
        return {}
    data = json.loads(path.read_text())
    require(isinstance(data, dict) and data.get("slot") == slot.name
            and data.get("owner") == "iamfish-linux-v1", "Foreign manifest")
    return data


def save(slot, data):
    path = metadata(slot)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix("." + uuid.uuid4().hex)
    tmp.write_text(json.dumps(dict(data, slot=slot.name, owner="iamfish-linux-v1"), indent=2))
    tmp.replace(path)


def idle(slot):
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            paths = [proc / "exe", proc / "cwd", *(proc / "fd").iterdir()]
        except OSError:
            continue
        for path in paths:
            try:
                target = path.readlink()
            except OSError:
                continue
            require(not target.is_relative_to(slot), f"Player in use by {proc.name}")


def active():
    check(PLAYERS)
    if not CURRENT.is_symlink():
        require(not CURRENT.exists(), "current must be a managed link")
        return None
    slot = CURRENT.resolve()
    require(slot in [PLAYERS / name for name in SLOTS] and slot.is_dir()
            and read(slot).get("state") == "ready", "Broken current player")
    return slot


def candidate(for_cleanup=False):
    old = active()
    slot = check(PLAYERS / ("b" if old == PLAYERS / "a" else "a"), not for_cleanup)
    data = read(slot)
    require(not data.get("pinned"), "Refusing to overwrite pinned player")
    if slot.exists():
        require(data and data.get("state") in ("ready", "failed", "building") and data.get("inode") == slot.stat().st_ino, "Unmanaged build directory")
        idle(slot)
        for item in slot.rglob("*"):
            require(not item.is_symlink() and not item.is_mount() and
                    (item.is_dir() or (item.is_file() and item.stat().st_nlink == 1)),
                    f"Unexpected link or file: {item}")
            if item.parent == slot:
                require(item.name in {BINARY, "IAmFish_Data", "UnityPlayer.so", "unity.lock",
                                      "LinuxPlayer_s.debug", "UnityPlayer_s.debug"},
                        f"Archive extra output before reuse: {item}")
    return slot


def start(slot, mode):
    slot.mkdir(parents=True, exist_ok=True)
    save(slot, {"state": "building", "mode": mode, "inode": slot.stat().st_ino,
                "run": uuid.uuid4().hex, "created": time.time()})


def finish(slot, passed):
    data = read(slot)
    data["state"] = "ready" if passed else "failed"
    if passed:
        settings = slot / "IAmFish_Data/globalgamemanagers"
        if settings.is_file():
            data["settings_sha256"] = hashlib.sha256(settings.read_bytes()).hexdigest()
        data["binary_sha256"] = hashlib.sha256((slot / BINARY).read_bytes()).hexdigest()
        data["inode"] = slot.stat().st_ino
    save(slot, data)
    if passed:
        atomic_link(CURRENT, slot.name)
        atomic_link(LINK, CURRENT)


def identity(directory):
    slot = directory.resolve()
    if slot not in [PLAYERS / name for name in (*SLOTS, "baseline")]:
        return {}
    data = read(slot)
    require(data.get("state") == "ready" and data.get("inode") == slot.stat().st_ino
            and data.get("binary_sha256") == hashlib.sha256((slot / BINARY).read_bytes()).hexdigest(),
            "Player is incomplete or has changed")
    if "settings_sha256" in data:
        settings = slot / "IAmFish_Data/globalgamemanagers"
        require(hashlib.sha256(settings.read_bytes()).hexdigest() == data["settings_sha256"],
                "Player settings no longer match the published manifest")
    return data


def archive(report, logs, captures=None):
    """Keep diagnostic logs by run. Captures stay at the paths referenced by the audit."""
    run = check(ROOT / "evidence" / uuid.uuid4().hex)
    run.mkdir(parents=True)
    files = []
    for src in (report, *logs):
        if src.is_file() and not src.is_symlink():
            shutil.copy2(src, run / src.name)
            files.append(src.name)
    (run / "manifest.json").write_text(json.dumps({
        "owner": "iamfish-linux-v1", "run": run.name, "created": time.time(),
        "files": files, "captures": str(captures or ""), "pinned": False,
    }, indent=2))
    expire(apply=True)


def expire(apply=False):
    directory = check(ROOT / "evidence")
    if not directory.is_dir():
        return
    for run in directory.iterdir():
        if run.is_symlink() or not run.is_dir() or len(run.name) != 32:
            continue
        manifest = run / "manifest.json"
        if not manifest.is_file() or manifest.is_symlink():
            continue
        try:
            data = json.loads(manifest.read_text())
            if (data.get("owner") != "iamfish-linux-v1" or data.get("run") != run.name
                    or data.get("pinned") is not False or time.time() - data["created"] < 30*86400
                    or set(data["files"]) | {"manifest.json"} != {p.name for p in run.iterdir()}):
                continue
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        if any(p.is_symlink() or not p.is_file() for p in run.iterdir()):
            continue
        print("Expired diagnostic copies:", run, file=sys.stderr)
        if apply:
            check(run)
            shutil.rmtree(run)


def player_environment():
    cache = check(ROOT / "cache/player")
    temp = check(ROOT / "tmp/player")
    for path in (cache, temp):
        path.mkdir(parents=True, exist_ok=True)
    return {"XDG_CACHE_HOME": str(cache), "TMPDIR": str(temp),
            "MESA_SHADER_CACHE_DIR": str(cache / "mesa")}


def local_prefix(project, overlay, logs, license_file=None, output=None, original=None, temp="local", overrides=None, asset_copies=None):
    """Map local editor inputs to the same paths used by the Unity container.

    Editors that may run at the same time need different temp names: Unity's C# compiler
    server listens on a socket in /tmp and would serve another sandbox's project path.
    `overrides` maps a project folder name (e.g. "ProjectSettings") to a copy that is bound instead.
    `asset_copies` is a folder with changed copies of single files of Assets, shown in place of the originals.
    """
    overrides = overrides or {}
    scratch = check(ROOT / "tmp" / temp)
    (scratch / "unity_home/.local/share/unity3d/Unity").mkdir(parents=True, exist_ok=True)
    cmd = [
        "prlimit", "--core=0", "--", "bwrap", "--die-with-parent", "--unshare-pid", "--clearenv",
        "--ro-bind", "/usr", "/usr", "--ro-bind", "/etc", "/etc",
        "--ro-bind", "/sys", "/sys", "--symlink", "usr/bin", "/bin",
        "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
        "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/dev/shm",
        "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "HOME", "/tmp/unity_home",
        "--setenv", "DOTNET_SYSTEM_GLOBALIZATION_INVARIANT", "1",
        "--setenv", "LANG", "C.UTF-8", "--bind", str(scratch), "/tmp",
        "--ro-bind", str(EDITOR), "/opt/unity/Editor",
        "--ro-bind", str(Path(__file__).resolve().parent), "/src/scripts",
        "--bind", str(logs), "/src/generated/logs",
        "--bind", str(overlay), "/work/unity_project",
    ]
    # Unity 2020 Roslyn uses an older .NET runtime on hosts with OpenSSL 3.
    compat = check(ROOT / "cache/compat/focal/usr/lib/x86_64-linux-gnu")
    if (compat / "libssl.so.1.1").is_file() and (compat / "libcrypto.so.1.1").is_file():
        cmd += ["--ro-bind", str(compat), "/opt/compat", "--setenv", "LD_LIBRARY_PATH", "/opt/compat"]
    resolver = Path("/etc/resolv.conf").resolve()
    if resolver.is_relative_to("/run") and resolver.is_file():
        cmd += ["--ro-bind", str(resolver), str(resolver)]
    if license_file:
        cmd += ["--ro-bind", str(license_file), "/tmp/unity_home/.local/share/unity3d/Unity/Unity_lic.ulf"]
    if output:
        cmd += ["--bind", str(output), "/work/build_out"]
    if temp == "android":
        # Gradle signs with ~/.android/debug.keystore and Java reads the home folder from /etc/passwd.
        # A kept folder gives every build the same key, so an update installs over the last build.
        signing = check(ROOT / "android-home")
        signing.mkdir(parents=True, exist_ok=True)
        cmd += ["--bind", str(signing), str(Path.home() / ".android"), "--bind", str(signing), "/tmp/unity_home/.android"]
    if original and original.is_dir():
        cmd += ["--ro-bind", str(original), "/work/original"]
    for name in ("Assets", "Packages", "ProjectSettings", "UserSettings"):
        source = Path(overrides.get(name, project / name))
        if source.is_dir():
            cmd.extend(["--bind", str(source), f"/work/unity_project/{name}"])
    for copy in sorted(path for path in Path(asset_copies).rglob("*") if path.is_file()) if asset_copies else ():
        name = copy.relative_to(asset_copies)
        if (project / "Assets" / name).is_file():
            cmd += ["--bind", str(copy), f"/work/unity_project/Assets/{name}"]
    return cmd + ["--chdir", "/work/unity_project", "--"]
