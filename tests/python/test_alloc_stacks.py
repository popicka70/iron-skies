import contextlib
import io
import os
import struct
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools"))
import alloc_stacks  # noqa: E402

CODE = 0x7F0000001000


def number(value):
    out = bytearray()
    while value > 127:
        out.append(value & 127 | 128)
        value >>= 7
    return bytes(out + bytes([value]))


def text(value):
    return value.encode("utf-16-le") + b"\0\0"


class File:
    """Writes the parts of a NetTrace file that the reader needs."""

    def __init__(self):
        self.data = b"Nettrace" + struct.pack("<i", 20) + b"!FastSerialization.1"
        self.begin("Trace")
        self.data += struct.pack("<8Hqqiiii", 2026, 1, 4, 1, 0, 0, 0, 0, 0, 1000, 8, 4242, 1, 0) + b"\x06"

    def begin(self, name):
        self.data += b"\x05\x05\x01" + struct.pack("<iii", 4, 4, len(name)) + name.encode() + b"\x06"

    def block(self, name, body):
        self.begin(name)
        self.data += struct.pack("<i", len(body))
        self.data += b"\0" * (-len(self.data) % 4) + body + b"\x06"

    def stacks(self, first, *addresses):
        body = struct.pack("<ii", first, len(addresses))
        self.block("StackBlock", body + b"".join(struct.pack("<iQ", 8, a) for a in addresses))

    def events(self, name, *events):
        body = struct.pack("<hh", 4, 1)
        for meta, stack, time, payload in events:
            body += bytes([1 | 8 | 128]) + number(meta) + number(stack) + number(time) + number(len(payload)) + payload
        self.block(name, body)


def allocation(type_name, amount, large=0):
    return struct.pack("<IIHQQ", amount, large, 1, amount, 0) + text(type_name) + struct.pack("<IQQ", 0, 0, 24)


class AllocStacksTest(unittest.TestCase):
    def run_tool(self, file, *arguments):
        with tempfile.TemporaryDirectory() as folder:
            trace, symbols = os.path.join(folder, "run.nettrace"), os.path.join(folder, "perf.map")
            with open(trace, "wb") as f:
                f.write(file.data)
            with open(symbols, "w") as f:
                f.write(f"{CODE:x} 100 void [Game] IronSkies.Game.Loader::Load(int32)[OptimizedTier1]\n")
                f.write(f"{CODE + 0x100:x} 100 void [Game] IronSkies.Game.Painter::Paint()[QuickJitted]\n")
            output = io.StringIO()
            with mock.patch.object(sys, "argv", ["alloc_stacks", trace, "--map", symbols, *arguments]):
                with contextlib.redirect_stdout(output):
                    alloc_stacks.main()
            return output.getvalue()

    def sample(self):
        file = File()
        file.events("MetadataBlock", (0, 0, 0, struct.pack("<i", 1) + text(alloc_stacks.RUNTIME)
                                      + struct.pack("<i", alloc_stacks.ALLOCATION_TICK) + text("")))
        return file

    def test_names_type_and_code(self):
        file = self.sample()
        file.stacks(1, CODE + 8)
        file.events("EventBlock", (1, 1, 5, allocation("System.Int32[]", 3 << 20)),
                    (1, 1, 5, allocation("System.Byte[]", 5 << 20, large=1)))
        report = self.run_tool(file)
        self.assertIn("3.0 MB of small objects", report)
        self.assertIn("System.Int32[]  Loader.Load", report)
        self.assertNotIn("System.Byte[]", report)
        self.assertIn("5.0 MB  System.Byte[]  Loader.Load", self.run_tool(file, "--large"))

    def test_stack_numbers_that_start_again_keep_their_events_apart(self):
        file = self.sample()
        file.stacks(1, CODE)
        file.events("EventBlock", (1, 1, 5, allocation("A", 1 << 20)))
        file.stacks(1, CODE + 0x100)
        file.events("EventBlock", (1, 1, 5, allocation("B", 1 << 20)))
        report = self.run_tool(file)
        self.assertIn("A  Loader.Load", report)
        self.assertIn("B  Painter.Paint", report)


if __name__ == "__main__":
    unittest.main()
