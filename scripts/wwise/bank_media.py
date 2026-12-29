"""Sound data of the banks: where each one lies, and its conversion to Ogg. Imported by scripts/wwise/convert_banks.py."""
from __future__ import annotations

import struct
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import ogg_pages

CODEBOOKS = "packed_codebooks_aoTuV_603.bin"
FMT_SAMPLES_OFFSET = 24
CONVERT_SECONDS = 120


class MediaError(ValueError):
    """A sound that cannot be read or converted."""


@dataclass(frozen=True)
class Format:
    channels: int
    rate: int
    samples: int

    @property
    def seconds(self) -> float:
        return self.samples / self.rate


def chunks(data: bytes, offset: int = 0) -> dict[bytes, tuple[int, int]]:
    """Name to (start, size) of the chunks of a bank or a RIFF body."""
    found = {}
    while offset + 8 <= len(data):
        name, size = struct.unpack_from("<4sI", data, offset)
        found.setdefault(name, (offset + 8, size))
        offset += 8 + size
    return found


def bank_media(path: Path) -> dict[int, bytes]:
    """Sounds inside one bank, by id."""
    data = path.read_bytes()
    table = chunks(data)
    if b"DIDX" not in table:
        return {}
    start, size = table[b"DIDX"]
    base = table[b"DATA"][0]
    rows = (struct.unpack_from("<III", data, start + step) for step in range(0, size, 12))
    return {identifier: data[base + offset:base + offset + length] for identifier, offset, length in rows}


def declared(data: bytes) -> int:
    """Whole size that the RIFF header states. A stream cut short in a bank states more than the bank holds."""
    return struct.unpack_from("<I", data, 4)[0] + 8


def collect(folder: Path) -> dict[int, bytes]:
    """Every sound, whole. A loose .wem wins, because its copy in a bank may be only the beginning."""
    found: dict[int, bytes] = {}
    for bank in sorted(folder.glob("*.bnk")):
        for identifier, data in bank_media(bank).items():
            if len(data) > len(found.get(identifier, b"")):
                found[identifier] = data
    found.update({int(path.stem): path.read_bytes() for path in sorted(folder.glob("*.wem"))})
    return found


def read_format(data: bytes) -> Format:
    if data[:4] != b"RIFF" or len(data) < declared(data):
        raise MediaError("not a whole RIFF file")
    start, size = chunks(data, 12)[b"fmt "]
    if size < FMT_SAMPLES_OFFSET + 4:
        raise MediaError(f"unknown format header of {size} bytes")
    channels, rate = struct.unpack_from("<HI", data, start + 2)
    return Format(channels, rate, struct.unpack_from("<I", data, start + FMT_SAMPLES_OFFSET)[0])


def convert(tool_folder: Path, identifier: int, data: bytes) -> tuple[bytes, Format]:
    """Ogg Vorbis with the packets of the original, and its format."""
    form = read_format(data)
    with tempfile.TemporaryDirectory() as folder:
        source, target = Path(folder) / "in.wem", Path(folder) / "out.ogg"
        source.write_bytes(data)
        command = [str(tool_folder / "ww2ogg"), str(source), "-o", str(target), "--pcb", str(tool_folder / CODEBOOKS)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=CONVERT_SECONDS, check=False)
        if result.returncode or not target.is_file():
            raise MediaError(f"ww2ogg: {result.stdout.strip()[-200:]}")
        ogg = ogg_pages.rebuild(target.read_bytes(), form.samples, identifier)
    if ogg_pages.length(ogg) != form.samples:
        raise MediaError("length differs from the source")
    return ogg, form
