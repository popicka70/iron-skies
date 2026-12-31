#!/usr/bin/env python3
"""Name the code that allocates managed memory in a run of the game.

Small objects (below 85 KB) fill Gen0, and every 4 MB of them stop the game for a collection. The runtime
writes the call stacks itself; no extra tool is needed:

  export DOTNET_PerfMapEnabled=1 DOTNET_EnableEventPipe=1 DOTNET_EventPipeOutputStreaming=1
  export DOTNET_EventPipeConfig=Microsoft-Windows-DotNETRuntime:0x1:5 DOTNET_EventPipeOutputPath=/tmp/run.nettrace
  godot --path game ... --pacing-trace run.csv
  python3 tools/alloc_stacks.py /tmp/run.nettrace --csv run.csv

The runtime samples one allocation per 100 KB, so read a row below 0.3 MB as "about none".
"""
import argparse
import bisect
import collections
import csv
import datetime
import os
import re
import struct

RUNTIME = "Microsoft-Windows-DotNETRuntime"
GC_START, GC_RESTARTED, GC_SUSPENDED, GC_SUSPEND_BEGIN, ALLOCATION_TICK = 1, 3, 8, 9, 10


def text16(data, at):
    end = at
    while data[end:end + 2] != b"\0\0":
        end += 2
    return data[at:end].decode("utf-16-le"), end + 2


class Trace:
    """Events of a NetTrace version 4 file: (seconds since start, thread, event id, stack, payload).

    The runtime numbers the stacks anew several times in one file, so each event takes its stack while reading.
    """

    def __init__(self, data):
        if data[:8] != b"Nettrace":
            raise ValueError("not a nettrace file")
        self.names, self.stacks, self.events = {}, {}, []
        at = 12 + struct.unpack_from("<i", data, 8)[0]
        while at < len(data) and data[at] == 5:
            length = struct.unpack_from("<i", data, at + 11)[0]
            name = data[at + 15:at + 15 + length].decode()
            at += 16 + length
            if name == "Trace":
                year, month, _, day, hour, minute, second, milli = struct.unpack_from("<8H", data, at)
                self.start = datetime.datetime(year, month, day, hour, minute, second, milli * 1000,
                                               datetime.timezone.utc).timestamp()
                self.sync, self.frequency, _, self.pid = struct.unpack_from("<qqii", data, at + 16)
                at += 48
            else:
                size = struct.unpack_from("<i", data, at)[0]
                at = (at + 7) & ~3
                block = data[at:at + size]
                if len(block) < size:
                    break  # the game was stopped while it wrote
                if name == "StackBlock":
                    self._stacks(block)
                elif name in ("EventBlock", "MetadataBlock"):
                    self._events(block, name == "MetadataBlock")
                at += size
            at += 1

    def _stacks(self, block):
        first, count = struct.unpack_from("<ii", block)
        at = 8
        for i in range(first, first + count):
            size = struct.unpack_from("<i", block, at)[0]
            self.stacks[i] = struct.unpack_from(f"<{size // 8}Q", block, at + 4)
            at += 4 + size

    def _events(self, block, metadata):
        at = struct.unpack_from("<h", block)[0]
        meta = thread = stack = time = size = 0

        def number():
            nonlocal at
            value = shift = 0
            while True:
                byte = block[at]
                at += 1
                value |= (byte & 127) << shift
                shift += 7
                if byte < 128:
                    return value

        while at < len(block):
            flags = block[at]
            at += 1
            if flags & 1:
                meta = number()
            if flags & 2:
                number(), number(), number()
            if flags & 4:
                thread = number()
            if flags & 8:
                stack = number()
            time += number()
            at += 16 * bool(flags & 16) + 16 * bool(flags & 32)
            if flags & 128:
                size = number()
            payload = block[at:at + size]
            at += size
            if metadata:
                provider, end = text16(payload, 4)
                self.names[struct.unpack_from("<i", payload)[0]] = (provider, struct.unpack_from("<i", payload, end)[0])
            else:
                provider, event = self.names.get(meta & 0x7FFFFFFF, ("", 0))
                if provider == RUNTIME:
                    self.events.append(((time - self.sync) / self.frequency, thread, event, self.stacks.get(stack, ()), payload))


class Symbols:
    def __init__(self, path):
        self.rows = []
        with open(path, errors="replace") as lines:
            for line in lines:
                start, size, name = line.rstrip("\n").split(" ", 2)
                self.rows.append((int(start, 16), int(size, 16), name))
        self.rows.sort()
        self.starts = [r[0] for r in self.rows]

    def __call__(self, address):
        i = bisect.bisect_right(self.starts, address) - 1
        if i < 0 or address >= self.rows[i][0] + self.rows[i][1]:
            return None
        name = re.sub(r"\[(Tier|Opt|Quick|Instr|PreJIT|Min|Unknown)[^\]]*\]$", "", self.rows[i][2])
        match = re.search(r"([\w.+/`<>|$]+)::([\w.<>|$]+)", name)
        return f"{match[1].rsplit('.', 1)[-1]}.{match[2]}" if match and "IronSkies" in name else None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("trace")
    parser.add_argument("--csv", help="pacing trace of the same run: count only its recording time")
    parser.add_argument("--map", help="default: /tmp/perf-<pid>.map")
    parser.add_argument("--large", action="store_true", help="arrays above 85 KB, which do not fill Gen0")
    parser.add_argument("--depth", type=int, default=3, help="callers to show")
    parser.add_argument("--top", type=int, default=25)
    options = parser.parse_args()
    with open(options.trace, "rb") as f:
        trace = Trace(f.read())
    symbols = Symbols(options.map or f"/tmp/perf-{trace.pid}.map")
    begin, end = 0.0, float("inf")
    if options.csv:
        with open(options.csv) as f:
            rows = list(csv.DictReader(line for line in f if not line.startswith("#")))
        end = os.path.getmtime(options.csv) - trace.start - 0.4
        begin = end - (float(rows[-1]["t_ms"]) - float(rows[0]["t_ms"])) / 1000.0

    sites, total = collections.Counter(), 0
    suspend, collections_seen = {}, []
    for time, _, event, stack, payload in sorted(trace.events, key=lambda e: e[0]):
        if not begin <= time <= end:
            continue
        if event == ALLOCATION_TICK:
            kind = struct.unpack_from("<I", payload, 4)[0]
            if (kind != 0) != options.large:
                continue
            amount = struct.unpack_from("<Q", payload, 10)[0]
            type_name = text16(payload, 26)[0].replace("IronSkies.", "").replace("System.Collections.Generic.", "")
            frames = []
            for name in map(symbols, stack):
                if name and (not frames or frames[-1] != name):
                    frames.append(name)
            sites[(type_name, " < ".join(frames[:options.depth]) or "(engine or framework)")] += amount
            total += amount
        elif event == GC_SUSPEND_BEGIN:
            suspend["begin"] = time
        elif event == GC_SUSPENDED:
            suspend["stopped"] = time
        elif event == GC_START:
            suspend["generation"] = struct.unpack_from("<I", payload, 4)[0]
        elif event == GC_RESTARTED and "begin" in suspend:
            if "generation" in suspend:
                stopped = suspend.get("stopped", suspend["begin"])
                collections_seen.append((time - suspend["begin"], stopped - suspend["begin"], suspend["generation"]))
            suspend = {}

    print(f"{total / 1048576:.1f} MB of {'large' if options.large else 'small'} objects"
          + (f" in {end - begin:.0f} s" if options.csv else ""))
    for (type_name, site), amount in sites.most_common(options.top):
        print(f"{amount / 1048576:6.1f} MB  {type_name}  {site}")
    print("collections: " + ", ".join(f"gen{g} {1000 * p:.1f} ms ({1000 * s:.1f} to stop the threads)"
                                      for p, s, g in collections_seen))


if __name__ == "__main__":
    main()
