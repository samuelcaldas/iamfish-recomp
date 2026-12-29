"""Rebuild the pages of an Ogg Vorbis file from ww2ogg. Imported by scripts/wwise/convert_banks.py.

ww2ogg writes one page for each packet and no usable time stamps, because Wwise does not store them. Players then report
a wrong length and cannot loop or seek. The stamps are computed here from the block size of each packet.
"""
from __future__ import annotations

import struct
import zlib

HEADER = struct.Struct("<4sBBqIIIB")
CAPTURE = b"OggS"
CONTINUED, FIRST, LAST = 1, 2, 4
HEADER_PACKETS = 3
PAGE_BYTES = 4096
MAX_SEGMENTS = 255
NO_PACKET_END = -1
REVERSED = bytes(int(f"{value:08b}"[::-1], 2) for value in range(256))


class OggError(ValueError):
    """The stream is not the one-stream Vorbis file that ww2ogg writes."""


def checksum(page: bytes) -> int:
    """Ogg uses the zlib polynomial with the bits in the other order and no inversion."""
    value = zlib.crc32(page.translate(REVERSED), 0xFFFFFFFF) ^ 0xFFFFFFFF
    return int(f"{value:032b}"[::-1], 2)


def packets(data: bytes) -> list[bytes]:
    """All packets of the file, joined across pages."""
    found, partial, offset = [], b"", 0
    while offset < len(data):
        if data[offset:offset + 4] != CAPTURE:
            raise OggError(f"no page at byte {offset}")
        count = data[offset + 26]
        body = offset + 27 + count
        for lacing in data[offset + 27:body]:
            partial += data[body:body + lacing]
            body += lacing
            if lacing < 255:
                found.append(partial)
                partial = b""
        offset = body
    return found


def block_sizes(identification: bytes) -> tuple[int, int]:
    return 1 << (identification[28] & 15), 1 << (identification[28] >> 4)


def time_stamps(audio: list[bytes], blocks: tuple[int, int], samples: int) -> list[int]:
    """Samples ready after each packet. Wwise streams have two modes, so bit 1 of a packet tells its block size."""
    stamps, total, previous = [], 0, 0
    for packet in audio:
        current = blocks[(packet[0] >> 1) & 1] if packet else 0
        total += (previous + current) // 4 if previous else 0
        previous = current
        stamps.append(min(total, samples))
    if not samples <= total < samples + blocks[1]:
        raise OggError(f"packets hold {total} samples, the header says {samples}")
    stamps[-1] = samples
    return stamps


def lacing(packet: bytes) -> bytes:
    return b"\xff" * (len(packet) // 255) + bytes([len(packet) % 255])


class PageWriter:
    def __init__(self, serial: int) -> None:
        self.out, self.serial, self.sequence = bytearray(), serial, 0
        self.segments, self.body, self.stamp, self.continued = b"", b"", NO_PACKET_END, False

    def add(self, packet: bytes, stamp: int) -> None:
        if len(self.segments) == MAX_SEGMENTS:
            self.flush()
        segments, offset = lacing(packet), 0
        while segments:
            room = MAX_SEGMENTS - len(self.segments)
            part, segments = segments[:room], segments[room:]
            size = sum(part)
            self.segments += part
            self.body += packet[offset:offset + size]
            offset += size
            if segments:
                self.flush()
                self.continued = True
        self.stamp = stamp

    def full(self) -> bool:
        return len(self.body) >= PAGE_BYTES

    def flush(self, last: bool = False) -> None:
        if not self.segments:
            return
        flags = CONTINUED * self.continued | FIRST * (self.sequence == 0) | LAST * last
        fields = (CAPTURE, 0, flags, self.stamp, self.serial, self.sequence)
        tail = self.segments + self.body
        blank = HEADER.pack(*fields, 0, len(self.segments)) + tail
        self.out += HEADER.pack(*fields, checksum(blank), len(self.segments)) + tail
        self.sequence += 1
        self.segments, self.body, self.stamp, self.continued = b"", b"", NO_PACKET_END, False


def rebuild(data: bytes, samples: int, serial: int) -> bytes:
    """The same packets with right time stamps, in pages of about 4 KB."""
    every = packets(data)
    heads, audio = every[:HEADER_PACKETS], every[HEADER_PACKETS:]
    if not audio:
        raise OggError("no audio packets")
    writer = PageWriter(serial)
    writer.add(heads[0], 0)
    writer.flush()
    for head in heads[1:]:
        writer.add(head, 0)
    writer.flush()
    stamps = time_stamps(audio, block_sizes(heads[0]), samples)
    for index, (packet, stamp) in enumerate(zip(audio, stamps)):
        writer.add(packet, stamp)
        if writer.full() and index + 1 < len(audio):
            writer.flush()
    writer.flush(last=True)
    return bytes(writer.out)


def length(data: bytes) -> int:
    """Samples of a finished file: the stamp of its last page."""
    return HEADER.unpack_from(data, data.rindex(CAPTURE))[3]
