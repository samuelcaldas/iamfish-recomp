"""GDB script: print the call chain of every guest thread by following the frame pointers.

Run inside the emulator container by run_emulator.py, never directly:
  gdb-multiarch -batch -ex "target remote :55555" -x dump_threads.py
Output: "thread N name" lines followed by hexadecimal addresses, on stdout.
"""
import struct

import gdb

MAX_FRAMES = 40


def register(name):
    return int(gdb.parse_and_eval(f"(unsigned long)${name}")) & 0xFFFFFFFFFFFFFFFF


def frames():
    yield register("pc")
    yield register("x30")
    pointer = register("x29")
    for _ in range(MAX_FRAMES):
        if pointer == 0 or pointer % 8:
            return
        try:
            following, address = struct.unpack("<QQ", bytes(gdb.selected_inferior().read_memory(pointer, 16)))
        except gdb.MemoryError:
            return
        yield address
        if following <= pointer:
            return
        pointer = following


def main():
    for thread in sorted(gdb.selected_inferior().threads(), key=lambda item: item.num):
        thread.switch()
        print(f"thread {thread.num} {thread.name or ''}")
        for address in frames():
            print(f"  0x{address:016x}")


main()
