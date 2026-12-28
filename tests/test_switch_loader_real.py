"""Host test of the portable loader core on the real Unity libunity.so and libmain.so.

The libraries are read in place from the local Unity editor and are never copied into the repo.
Each test is skipped when the file is absent. Expected numbers come from pyelftools, an independent parser.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import switch_loader_harness as harness  # noqa: E402

ANDROID_ARM64 = Path("/home/samuelcaldas/Unity/Hub/Editor/2020.3.9f1/Editor/Data/PlaybackEngines/AndroidPlayer"
                     "/Variations/il2cpp")
LIBRARIES = {
    "development_libunity": ANDROID_ARM64 / "Development/Libs/arm64-v8a/libunity.so",
    "release_libunity": ANDROID_ARM64 / "Release/Libs/arm64-v8a/libunity.so",
    "release_libmain": ANDROID_ARM64 / "Release/Libs/arm64-v8a/libmain.so",
}
RELOC_NAMES = {1027: "RELATIVE", 257: "ABS64", 1025: "GLOB_DAT", 1026: "JUMP_SLOT"}


def expected_facts(path: Path) -> dict:
    """Relocation counts, undefined non-weak names, init count and JNI_OnLoad offset, via pyelftools."""
    from elftools.elf.dynamic import DynamicSection
    from elftools.elf.elffile import ELFFile
    from elftools.elf.relocation import RelocationSection

    counts = {name: 0 for name in RELOC_NAMES.values()}
    with path.open("rb") as handle:
        elf = ELFFile(handle)
        for section in elf.iter_sections():
            if isinstance(section, RelocationSection):
                for reloc in section.iter_relocations():
                    counts[RELOC_NAMES[reloc.entry.r_info_type]] += 1
        dynsym = elf.get_section_by_name(".dynsym")
        undefined = {s.name for s in dynsym.iter_symbols() if s.name and s.entry.st_shndx == "SHN_UNDEF"
                     and s.entry.st_info.bind != "STB_WEAK"}
        jni = [s.entry.st_value for s in dynsym.get_symbol_by_name("JNI_OnLoad") or []]
        init_entries = 0
        has_init = False
        for section in elf.iter_sections():
            if isinstance(section, DynamicSection):
                for tag in section.iter_tags():
                    has_init = has_init or tag.entry.d_tag == "DT_INIT"
        array = elf.get_section_by_name(".init_array")
        if array is not None:
            data = array.data()
            init_entries = sum(1 for i in range(0, len(data), 8) if int.from_bytes(data[i:i + 8], "little") not in (0, (1 << 64) - 1))
    return {"counts": counts, "undefined": undefined, "jni": jni[0] if jni else None,
            "init": init_entries + (1 if has_init else 0)}


class RealLibraryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        harness.skip_without_compiler(cls)
        try:
            import elftools  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("pyelftools is not installed")
        cls.tmp = harness.make_temp_dir()
        cls.probe = harness.build_probe(Path(cls.tmp.name))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def check_library(self, key: str):
        path = LIBRARIES[key]
        if not path.is_file():
            self.skipTest(f"{path} is not present")
        expected = expected_facts(path)
        run = harness.run_probe(self.probe, path, "--symbol", "JNI_OnLoad")
        self.assertEqual(run.lines[0], "status=ok", run.stderr)
        self.assertEqual(run.value("bias"), hex(harness.BUFFER_RUNTIME_BASE))
        self.assertIn(f"R_AARCH64_RELATIVE={expected['counts']['RELATIVE']} "
                      f"ABS64={expected['counts']['ABS64']} GLOB_DAT={expected['counts']['GLOB_DAT']} "
                      f"JUMP_SLOT={expected['counts']['JUMP_SLOT']} RELR=0", run.stderr)
        self.assertEqual(int(run.value("init_count")), expected["init"])
        self.assertEqual(set(run.values("unresolved")), expected["undefined"])
        self.assertEqual(int(run.value("unresolved_count")), len(expected["undefined"]))
        if expected["jni"] is not None:
            self.assertEqual(run.symbol("JNI_OnLoad"), harness.BUFFER_RUNTIME_BASE + expected["jni"])
        return run

    def test_development_libunity(self):
        self.check_library("development_libunity")

    def test_release_libunity(self):
        self.check_library("release_libunity")

    def test_release_libmain(self):
        self.check_library("release_libmain")


if __name__ == "__main__":
    unittest.main()
