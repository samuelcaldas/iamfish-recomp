"""Shared URP package policy and atomic writes."""
import os
import tempfile
from pathlib import Path

HDRP = "com.unity.render-pipelines.high-definition"
URP = "com.unity.render-pipelines.universal"
VERSION = "10.5.0"


def configure_manifest(data, additions=None):
    deps = {**data.get("dependencies", {}), **(additions or {})}
    deps.pop(HDRP, None)
    deps[URP] = VERSION
    return {**data, "dependencies": dict(sorted(deps.items()))}


def write_changed(path: Path, content: str) -> bool:
    data = content.encode()
    if path.is_file() and path.read_bytes() == data:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".urp-", delete=False) as output:
        tmp = Path(output.name)
        try:
            output.write(data)
            output.flush()
            tmp.chmod(path.stat().st_mode & 0o777 if path.exists() else 0o644)
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
    return True


class Changes:
    def __init__(self, root, check):
        self.root = root
        self.check = check
        self.changed = []
        self.preserved = []
        self.pending = []
        self.details = {}

    def write(self, path, content):
        relative = str(path.relative_to(self.root))
        if path.is_file() and path.read_bytes() == content.encode():
            self.preserved.append(relative)
            return False
        if not self.check:
            write_changed(path, content)
        self.changed.append(relative)
        return True
