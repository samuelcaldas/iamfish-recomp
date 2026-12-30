"""Tests of the shader record corrector: std140 places, one correction, and refusal of a record it does not know."""
from __future__ import annotations

import collections
import struct
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

try:
    import fix_shader_records as records
except ImportError:  # lz4 and UnityPy live in .venv
    records = None

BODY = b"""
	UNITY_UNIFORM vec4 hlslcc_mtx4x4unity_ObjectToWorld[4];
	UNITY_UNIFORM vec4 hlslcc_mtx4x4unity_WorldToObject[4];
	UNITY_UNIFORM vec4 unity_LODFade;
	UNITY_UNIFORM mediump vec4 unity_LightIndices[2];
	UNITY_UNIFORM mediump vec4 unity_SpecCube0_HDR;
	UNITY_UNIFORM vec4 unity_LightmapIndex;"""
WRONG = {b"unity_ObjectToWorld": 0, b"unity_WorldToObject": 16, b"unity_LODFade": 32, b"unity_LightIndices": 48,
         b"unity_SpecCube0_HDR": 80, b"unity_LightmapIndex": 96}


def stored(name: bytes) -> bytes:
    return struct.pack("<i", len(name)) + name + bytes(-len(name) % 4)


def program(size: int, places: dict[bytes, int]) -> bytearray:
    """A piece of a shader: its text, then the record of its block."""
    entries = b"".join(stored(name) + struct.pack("<6i", 0, 1, 4, 0, 0, place) for name, place in places.items())
    text = b"#version 300 es\nuniform UnityPerDraw {\n#endif" + BODY + b"\n};\nvoid main(){}"
    return bytearray(text + stored(b"UnityPerDraw") + struct.pack("<2i", size, len(places)) + entries)


def entry(data: bytearray, name: bytes) -> tuple[int, ...]:
    return struct.unpack_from("<6i", data, data.rindex(stored(name)) + len(stored(name)))


@unittest.skipIf(records is None, "needs .venv")
class ShaderRecordTests(unittest.TestCase):
    def test_corrects_matrices_and_moves_what_follows(self) -> None:
        data, counts = program(112, WRONG), collections.Counter()
        length = len(data)
        self.assertTrue(records.fix_programs(data, counts))
        self.assertEqual(len(data), length)
        self.assertEqual(entry(data, b"unity_WorldToObject"), (0, 4, 4, 1, 0, 64))
        self.assertEqual(entry(data, b"unity_LODFade"), (0, 1, 4, 0, 0, 128))
        self.assertEqual(entry(data, b"unity_SpecCube0_HDR"), (0, 1, 4, 0, 0, 176))
        self.assertNotIn(stored(b"unity_LightmapIndex"), data)
        self.assertFalse(records.fix_programs(data, counts))

    def test_refuses_a_record_of_another_form(self) -> None:
        for data in (program(96, WRONG), program(112, {**WRONG, b"unity_LODFade": 40})):
            with self.assertRaises(records.RecordError):
                records.fix_programs(data, collections.Counter())

    def test_small_members_share_a_vector(self) -> None:
        places, size = records.layout(b"\n\tvec3 a;\n\tfloat b;\n\tfloat c;\n\tvec2 d;\n", collapsed=False)
        self.assertEqual([place for place, _ in places.values()], [0, 12, 16, 24])
        self.assertEqual(size, 32)


if __name__ == "__main__":
    unittest.main()
