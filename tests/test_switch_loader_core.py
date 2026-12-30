"""Host tests of the portable loader core on synthetic AArch64 shared objects.

Needs a C compiler (skipped cleanly without one). The synthetic files come from switch_elf_writer.py.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import switch_elf_writer as writer  # noqa: E402
import switch_loader_harness as harness  # noqa: E402

BASE = harness.BUFFER_RUNTIME_BASE
FUNC_F, FUNC_JNI = 0x1100, 0x1200
RELATIVE, ABS64, GLOB_DAT, JUMP_SLOT = 1027, 257, 1025, 1026


class SyntheticLoaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        harness.skip_without_compiler(cls)
        cls.tmp = harness.make_temp_dir()
        cls.probe = harness.build_probe(Path(cls.tmp.name))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def load(self, spec, name="libsynth.so", data=None, slots=(), symbols=()):
        path = Path(self.tmp.name) / name
        path.write_bytes(data if data is not None else writer.build(spec))
        extra = []
        for vaddr in slots:
            extra += ["--slot", f"{vaddr:x}"]
        for symbol in symbols:
            extra += ["--symbol", symbol]
        return harness.run_probe(self.probe, path, *extra)

    def base_symbols(self):
        return [writer.Sym("f", True, FUNC_F), writer.Sym("jni", True, FUNC_JNI)]

    def test_relative_and_abs64_and_init_order(self):
        spec = writer.SoSpec(
            symbols=self.base_symbols(),
            rela=[writer.Rel(0x2100, RELATIVE, 0, FUNC_F),
                  writer.Rel(0x2108, ABS64, 1, 8)],
            init=FUNC_JNI,
            init_array=[FUNC_F],
        )
        run = self.load(spec, slots=[0x2100, 0x2108], symbols=["f"])
        self.assertEqual(run.lines[0], "status=ok")
        self.assertEqual(run.value("bias"), hex(BASE))
        self.assertEqual(run.slot(0x2100), BASE + FUNC_F)
        self.assertEqual(run.slot(0x2108), BASE + FUNC_F + 8)
        self.assertEqual([int(v, 16) for v in run.values("init")], [BASE + FUNC_JNI, BASE + FUNC_F])
        self.assertEqual(run.symbol("f"), BASE + FUNC_F)

    def test_only_code_is_flushed(self):
        """Pages between spans have no permission; a console stops with a data abort when they are flushed."""
        run = self.load(writer.SoSpec(symbols=self.base_symbols()))
        flushed = [line.split("flush ")[1] for line in run.stderr.splitlines() if "flush " in line]
        self.assertEqual(run.value("spans"), "2")
        self.assertEqual(flushed, [f"{BASE:#x} size 0x2000"])

    def test_glob_dat_and_jump_slot(self):
        spec = writer.SoSpec(
            symbols=self.base_symbols(),
            rela=[writer.Rel(0x2110, GLOB_DAT, 2, 0)],
            jmprel=[writer.Rel(0x2118, JUMP_SLOT, 1, 0)],
        )
        run = self.load(spec, slots=[0x2110, 0x2118])
        self.assertEqual(run.slot(0x2110), BASE + FUNC_JNI)
        self.assertEqual(run.slot(0x2118), BASE + FUNC_F)

    def test_symbol_lookup_gnu_and_sysv(self):
        symbols = [writer.Sym(f"sym{i}", True, 0x1100 + 0x10 * i) for i in range(6)]
        for style in ("sysv", "gnu"):
            with self.subTest(hash=style):
                names = [f"sym{i}" for i in range(6)] + ["absent"]
                run = self.load(writer.SoSpec(symbols=symbols, hash_style=style), name=f"{style}.so",
                                symbols=names)
                for i in range(6):
                    self.assertEqual(run.symbol(f"sym{i}"), BASE + 0x1100 + 0x10 * i)
                self.assertEqual(run.symbol("absent"), 0)

    def test_relr_packed_relative_relocations(self):
        # Even entry 0x2120 is an address; the odd bitmap then covers the words at +0 and +16 after it.
        bitmap = (1 << 0) | (1 << 2)
        spec = writer.SoSpec(symbols=self.base_symbols(), relr=[0x2120, (bitmap << 1) | 1])
        run = self.load(spec, slots=[0x2120, 0x2128, 0x2130, 0x2138])
        self.assertEqual(run.slot(0x2120), BASE)
        self.assertEqual(run.slot(0x2128), BASE)
        self.assertEqual(run.slot(0x2130), 0)
        self.assertEqual(run.slot(0x2138), BASE)
        self.assertIn("RELR", run.stderr)

    def test_weak_and_unresolved_symbols(self):
        symbols = [
            writer.Sym("missing_fn", False, 0, writer.STB_GLOBAL, writer.STT_FUNC),
            writer.Sym("maybe", False, 0, writer.STB_WEAK, writer.STT_FUNC),
            writer.Sym("missing_data", False, 0, writer.STB_GLOBAL, writer.STT_OBJECT),
        ]
        spec = writer.SoSpec(symbols=symbols, rela=[
            writer.Rel(0x2110, GLOB_DAT, 1, 0), writer.Rel(0x2118, GLOB_DAT, 2, 0),
            writer.Rel(0x2120, GLOB_DAT, 3, 0)])
        run = self.load(spec, slots=[0x2110, 0x2118, 0x2120])
        self.assertEqual(run.slot(0x2118), 0)
        self.assertNotEqual(run.slot(0x2120), 0)
        self.assertEqual(sorted(run.values("unresolved")), ["missing_data", "missing_fn"])

    def test_bad_inputs_are_named(self):
        good = writer.build(writer.SoSpec(symbols=self.base_symbols()))
        cases = {
            "bad_magic": (b"NOPE" + good[4:], "not an ELF file"),
            "x86_64": (writer.build(writer.SoSpec(symbols=self.base_symbols(), machine=62)),
                       "not an AArch64 library"),
            "executable": (writer.build(writer.SoSpec(symbols=self.base_symbols(), etype=2)),
                           "not a shared object"),
            "truncated": (good[:0x2010], "file read failed or file is truncated"),
            "empty": (b"", "file read failed or file is truncated"),
            "wx_segment": (writer.build(writer.SoSpec(symbols=self.base_symbols(), rwx=True)),
                           "bad program headers or segment layout"),
            "tls": (writer.build(writer.SoSpec(symbols=self.base_symbols(), tls=True)),
                    "thread-local storage (PT_TLS) is not supported"),
            "init_outside_image": (writer.build(writer.SoSpec(
                symbols=self.base_symbols(), extra_dyn=[(25, 0x90000), (27, 8)])),
                "dynamic tables are missing or point outside the file"),
            "android_packed": (writer.build(writer.SoSpec(
                symbols=self.base_symbols(), extra_dyn=[(0x60000011, 0)])),
                "unsupported dynamic tag"),
        }
        for label, (data, expected) in cases.items():
            with self.subTest(case=label):
                run = self.load(None, name=f"{label}.so", data=data)
                self.assertNotEqual(run.returncode, 0)
                self.assertIn(expected, run.lines[0])

    def test_unsupported_tls_relocation_is_named(self):
        spec = writer.SoSpec(symbols=[writer.Sym("tlsvar", False, 0, writer.STB_GLOBAL, writer.STT_OBJECT)],
                             rela=[writer.Rel(0x2110, 1030, 1, 0)])  # R_AARCH64_TLS_TPREL64
        run = self.load(spec, name="tls_reloc.so")
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("unsupported relocation type", run.lines[0])
        self.assertIn("R_AARCH64_TLS_TPREL64", run.stderr)
        self.assertIn("symbol 'tlsvar'", run.stderr)


if __name__ == "__main__":
    unittest.main()
