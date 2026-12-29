"""Tests of the bank converter with made-up data, so they need neither the game nor its tools."""
from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/wwise"))

import bank_media  # noqa: E402
import bank_xml  # noqa: E402
import convert_banks  # noqa: E402
import ogg_pages  # noqa: E402
import sound_graph  # noqa: E402

SHORT, LONG = 256, 2048
IDENTIFICATION = b"\x01vorbis" + bytes(21) + bytes([8 | 11 << 4]) + b"\x01"


def raw_ogg(audio: list[bytes]) -> bytes:
    """One page per packet and useless stamps, as ww2ogg writes."""
    writer = ogg_pages.PageWriter(1)
    for packet in [IDENTIFICATION, b"\x03vorbis", b"\x05vorbis" + b"s" * 5000, *audio]:
        writer.add(packet, 1)
        writer.flush()
    return bytes(writer.out)


class OggPagesTest(unittest.TestCase):
    AUDIO = [b"\x02" + b"a" * 300, b"\x02" + b"b" * 255, b"\x00c", b"\x02" + b"d" * 9000]
    TOTAL = LONG // 2 + (LONG + SHORT) // 4 * 2

    def test_checksum_of_a_known_page(self) -> None:
        self.assertEqual(ogg_pages.checksum(b"123456789"), 0x89A1897F)

    def test_rebuild_keeps_packets_and_sets_length(self) -> None:
        samples = self.TOTAL - 100
        out = ogg_pages.rebuild(raw_ogg(self.AUDIO), samples, 7)
        self.assertEqual(ogg_pages.packets(out)[3:], self.AUDIO)
        self.assertEqual(ogg_pages.length(out), samples)

    def test_a_page_full_of_tiny_packets_does_not_mark_the_next_as_continued(self) -> None:
        out = ogg_pages.rebuild(raw_ogg([b"\x02a"] * 600), LONG // 2 * 599, 7)
        flags, offset = [], 0
        while (offset := out.find(ogg_pages.CAPTURE, offset)) >= 0:
            flags.append(out[offset + 5] & ogg_pages.CONTINUED)
            offset += 1
        self.assertEqual(sum(flags), 0)

    def test_wrong_sample_count_is_refused(self) -> None:
        for samples in (self.TOTAL + 1, self.TOTAL - LONG):
            with self.assertRaises(ogg_pages.OggError):
                ogg_pages.rebuild(raw_ogg(self.AUDIO), samples, 7)

    def test_no_audio_is_refused(self) -> None:
        with self.assertRaises(ogg_pages.OggError):
            ogg_pages.rebuild(raw_ogg([]), 0, 7)


class BankMediaTest(unittest.TestCase):
    def test_a_loose_file_wins_over_the_part_in_a_bank(self) -> None:
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            index = struct.pack("<4sIIII", b"DIDX", 12, 5, 0, 4)
            (folder / "a.bnk").write_bytes(index + struct.pack("<4sI", b"DATA", 4) + b"part")
            self.assertEqual(bank_media.collect(folder), {5: b"part"})
            (folder / "5.wem").write_bytes(b"whole sound")
            self.assertEqual(bank_media.collect(folder), {5: b"whole sound"})

    def test_a_cut_stream_is_refused(self) -> None:
        with self.assertRaises(bank_media.MediaError):
            bank_media.read_format(b"RIFF" + struct.pack("<I", 1000) + b"WAVE")


class SoundGraphTest(unittest.TestCase):
    def test_curve_and_state_names(self) -> None:
        node = bank_xml.parse(
            '<?xml version="1.0"?><object name="RTPC"><field name="RTPCID" value="9"/><field name="rtpcType" value="0"/>'
            '<field name="rtpcAccum" value="3"/><field name="ParamID" value="13"/><field name="eScaling" value="2"/>'
            '<object name="AkRTPCGraphPoint"><field name="From" value="0"/><field name="To" value="-1"/>'
            '<field name="Interp" value="4"/></object></object>')
        self.assertEqual(sound_graph.curves(node, set()), [
            {"parameter": 9, "property": "speed", "multiply": True, "decibel": True, "x": [0.0], "y": [-1.0], "shape": [4]}])

    def test_bus_volume_adds_to_volume(self) -> None:
        self.assertEqual(sound_graph.add_properties({}, {0: -3.0, 5: -2.0, 99: 1.0}), {"volume": -5.0})


class EventCheckTest(unittest.TestCase):
    NODES = [{"id": 1, "children": [2]}, {"id": 2, "media": 50}, {"id": 3}]

    def check(self, kind: str, target: int) -> dict:
        action = {"kind": kind, "target": target, "everything": False}
        return convert_banks.check_events({"nodes": self.NODES, "events": [{"id": 8, "name": "E", "actions": [action]}]}, {50})

    def test_resolves_through_children(self) -> None:
        self.assertEqual(self.check("play", 1), {})

    def test_reports_what_is_missing(self) -> None:
        for kind, target in (("play", 3), ("play", 4), ("stop", 4), ("event", 1), ("unknown 0x9900", 1)):
            self.assertIn("E", self.check(kind, target))


if __name__ == "__main__":
    unittest.main()
