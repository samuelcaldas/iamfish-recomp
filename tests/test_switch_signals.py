"""Run Unity's own garbage collector over the Switch signal layer, as AArch64 code under qemu.

Skips when the Unity editor with its Android NDK, the il2cpp sources or qemu-aarch64 are missing.
Binaries go to a temporary directory. Env: IAMFISH_UNITY_DATA (default: the Unity Hub 2020.3.9f1 folder).
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'switch/source/android'
UNITY = Path(os.environ.get('IAMFISH_UNITY_DATA', Path.home() / 'Unity/Hub/Editor/2020.3.9f1/Editor/Data'))
CLANG = UNITY / 'PlaybackEngines/AndroidPlayer/NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android24-clang'
COLLECTOR = UNITY / 'il2cpp/external/bdwgc'
DEFINES = ['GC_THREADS', 'ALL_INTERIOR_POINTERS', 'NO_EXECUTE_PERMISSION', 'GC_BUILTIN_ATOMIC']
WRAPPED = ['pthread_kill', 'pthread_self', 'sigaction', 'sigsuspend']


@unittest.skipUnless(CLANG.is_file() and COLLECTOR.is_dir() and shutil.which('qemu-aarch64'), 'needs the Unity NDK and qemu-aarch64')
class SignalLayerTest(unittest.TestCase):
    def test_collector_keeps_live_objects_of_paused_threads(self):
        with tempfile.TemporaryDirectory(prefix='iamfish-signals-') as folder:
            binary = Path(folder) / 'collector'
            command = [str(CLANG), '-static', '-O2', '-g', '-w', *[f'-D{name}' for name in DEFINES],
                       f'-I{COLLECTOR}/include', f'-I{COLLECTOR}/libatomic_ops/src', f'-I{SOURCE}',
                       str(ROOT / 'tests/test_switch_signals_gc.c'), str(SOURCE / 'android_signals.c'),
                       str(SOURCE / 'android_stack_switch.c'), str(COLLECTOR / 'extra/gc.c'),
                       *[f'-Wl,--wrap={name}' for name in WRAPPED], '-o', str(binary)]
            built = subprocess.run(command, capture_output=True, text=True, check=False)
            self.assertEqual(built.returncode, 0, built.stderr[-3000:])
            result = subprocess.run(['qemu-aarch64', str(binary)], capture_output=True, text=True, check=False, timeout=120)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('pauses=', result.stdout)
            print(result.stdout.strip())


if __name__ == '__main__':
    unittest.main()
