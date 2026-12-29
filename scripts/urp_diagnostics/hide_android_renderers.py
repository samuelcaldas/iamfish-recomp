"""Hide chosen renderers in the OBB already on the emulator, to find which object draws a defect.

Clears the m_Enabled byte of each renderer. Only the end of the OBB on the device is replaced
(changed level parts plus the zip index), so no build and no 2 GB upload are needed. Every run starts
from the original data, and running it without --hide restores the game. The local OBB is only read.

Args:    --obb FILE (local copy of the installed OBB) --level levelN (file name inside the build)
         --hide PATH_ID,... (empty restores) --list TEXT (print the renderers whose object name has TEXT)
Env:     none
Output:  the OBB on the emulator; outputs/hide_android_renderers/<timestamp>.json
Needs:   UnityPy (.venv) and adb with root (`adb root`)
Example: .venv/bin/python scripts/urp_diagnostics/hide_android_renderers.py --obb IAmFish.main.obb --level level7 --hide 29472
"""
import argparse
import io
import json
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

import UnityPy

ROOT = Path(__file__).resolve().parents[2]
DATA = 'assets/bin/Data/'
DEVICE_DIR = '/data/media/0/Android/obb/com.example.iamfishport/'
DEVICE_TAIL = '/data/local/tmp/obb_tail'
ENABLED_OFFSET = 12  # after the m_GameObject pointer: file id (4) and path id (8)


class TailOverlay(io.RawIOBase):
    """A file whose bytes from `start` on live in memory; the part before it is read only."""

    def __init__(self, path, start):
        self.base, self.start, self.at = open(path, 'rb'), start, 0
        self.base.seek(start)
        self.tail = io.BytesIO(self.base.read())

    def seekable(self):
        return True

    def readable(self):
        return True

    def writable(self):
        return True

    def tell(self):
        return self.at

    def seek(self, offset, whence=0):
        size = self.start + len(self.tail.getvalue())
        self.at = offset + (0, self.at, size)[whence]
        return self.at

    def read(self, size=-1):
        source, at = (self.base, self.at) if self.at < self.start else (self.tail, self.at - self.start)
        source.seek(at)
        data = source.read(size)
        self.at += len(data)
        return data

    def write(self, data):
        if self.at < self.start:
            raise ValueError('the original data must not change')
        self.tail.seek(self.at - self.start)
        self.at += self.tail.write(data)
        return len(data)

    def truncate(self, size=None):
        return self.tail.truncate((self.at if size is None else size) - self.start)


def level_parts(archive, level):
    names = [n for n in archive.namelist() if n == DATA + level or n.startswith(f'{DATA}{level}.split')]
    if not names:
        raise FileNotFoundError(f'{level} is not in the OBB')
    return sorted(names, key=lambda n: int(n.rsplit('split', 1)[1]) if '.split' in n else 0)


def disable(blocks, offsets):
    """Clear the byte at each offset of the joined blocks. Returns the indexes of the blocks that changed."""
    touched = set()
    for offset in offsets:
        index = 0
        while offset >= len(blocks[index]):
            offset -= len(blocks[index])
            index += 1
        if blocks[index][offset] != 1:
            raise ValueError('not an enabled renderer')
        blocks[index][offset] = 0
        touched.add(index)
    return touched


def replaced_tail(obb, changed):
    """Return (offset, bytes): what must follow `offset` so that the zip holds the changed entries."""
    with zipfile.ZipFile(obb) as archive:
        start = archive.start_dir
    overlay = TailOverlay(obb, start)
    if changed:
        with zipfile.ZipFile(overlay, 'a', zipfile.ZIP_DEFLATED) as archive:
            for name, data in changed.items():
                archive.filelist.remove(archive.NameToInfo.pop(name))
                archive.writestr(name, bytes(data))
    return start, overlay.tail.getvalue()


def changed_parts(obb, level, hidden):
    with zipfile.ZipFile(obb) as archive:
        parts = level_parts(archive, level)
        blocks = [bytearray(archive.read(n)) for n in parts]
    objects = {o.path_id: o for o in UnityPy.load(b''.join(blocks)).objects}
    touched = disable(blocks, [objects[i].byte_start + ENABLED_OFFSET for i in hidden])
    return {parts[i]: blocks[i] for i in touched}


def adb(*arguments):
    return subprocess.run(['adb', *arguments], capture_output=True, text=True, check=True).stdout


def install_tail(start, tail):
    names = adb('shell', f'ls {DEVICE_DIR}*.obb').split()
    if len(names) != 1:
        raise FileNotFoundError(f'expected one OBB on the device, found {names}')
    with tempfile.NamedTemporaryFile() as local:
        local.write(tail)
        local.flush()
        adb('push', local.name, DEVICE_TAIL)
    adb('shell', f'truncate -s {start} {names[0]} && cat {DEVICE_TAIL} >> {names[0]}')
    size = int(adb('shell', f'stat -c %s {names[0]}'))
    if size != start + len(tail):
        raise OSError(f'OBB on the device has {size} bytes, expected {start + len(tail)}')


def list_renderers(obb, level, text):
    with zipfile.ZipFile(obb) as archive:
        data = b''.join(archive.read(n) for n in level_parts(archive, level))
    objects = {o.path_id: o for o in UnityPy.load(data).objects}
    for path_id, item in objects.items():
        if not item.type.name.endswith('Renderer') or item.type.name == 'CanvasRenderer':
            continue
        name = objects[item.read_typetree()['m_GameObject']['m_PathID']].read_typetree()['m_Name']
        if text.lower() in name.lower():
            print(path_id, item.type.name, name)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--obb', type=Path, required=True)
    parser.add_argument('--level', required=True)
    parser.add_argument('--hide', default='')
    parser.add_argument('--list')
    options = parser.parse_args()
    if options.list is not None:
        list_renderers(options.obb, options.level, options.list)
        return 0
    hidden = [int(x) for x in options.hide.split(',') if x]
    install_tail(*replaced_tail(options.obb, changed_parts(options.obb, options.level, hidden) if hidden else {}))
    report = ROOT / 'outputs/hide_android_renderers' / f'{datetime.now():%Y-%m-%d_%H%M%S}.json'
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps({'level': options.level, 'hidden': hidden}, indent=1))
    print(report)
    return 0


if __name__ == '__main__':
    sys.exit(main())
