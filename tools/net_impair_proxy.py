#!/usr/bin/env python3
"""UDP relay that makes a local server look like a remote one, for measuring online smoothness.

    tools/net_impair_proxy.py --listen 7901 --target 127.0.0.1:7900 --delay 35 --jitter 12 --loss 1 [--burst-every 5 --burst-ms 150]

Every client address gets its own socket to the server, so several clients can share one relay.
--delay and --jitter are one-way milliseconds (jitter is a half-normal extra delay, so packets can arrive out
of order), --loss is a percentage for each direction, --burst-every/--burst-ms hold all packets to the client
for a while and then release them together (Wi-Fi or router stall). Prints packet and byte counts per second
of the direction server to client at the end.
"""
import argparse
import heapq
import itertools
import random
import select
import signal
import socket
import sys
import time


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--listen", type=int, required=True)
    p.add_argument("--target", required=True)
    p.add_argument("--delay", type=float, default=0.0)
    p.add_argument("--jitter", type=float, default=0.0)
    p.add_argument("--loss", type=float, default=0.0)
    p.add_argument("--burst-every", type=float, default=0.0)
    p.add_argument("--burst-ms", type=float, default=0.0)
    p.add_argument("--seconds", type=float, default=0.0, help="stop after this time (0: until a signal)")
    p.add_argument("--seed", type=int, default=1)
    a = p.parse_args()
    host, port = a.target.rsplit(":", 1)
    target = (host, int(port))
    rng = random.Random(a.seed)
    front = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    front.bind(("127.0.0.1", a.listen))
    front.setblocking(False)
    upstream: dict[tuple, socket.socket] = {}
    client_of: dict[int, tuple] = {}
    queue: list = []
    order = itertools.count()
    stats = {"down": [0, 0, 0], "up": [0, 0, 0]}
    running = True

    def stop(*_):
        nonlocal running
        running = False
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    start = time.monotonic()
    print(f"relay 127.0.0.1:{a.listen} -> {a.target} delay={a.delay} jitter={a.jitter} loss={a.loss}%", flush=True)

    def push(direction: str, data: bytes, out: socket.socket, addr) -> None:
        s = stats[direction]
        s[0] += 1
        s[1] += len(data)
        if rng.random() * 100.0 < a.loss:
            s[2] += 1
            return
        now = time.monotonic()
        due = now + (a.delay + abs(rng.gauss(0.0, a.jitter))) / 1000.0
        if direction == "down" and a.burst_every > 0.0:
            phase = (now - start) % a.burst_every
            if phase < a.burst_ms / 1000.0:
                due = max(due, now - phase + a.burst_ms / 1000.0)
        heapq.heappush(queue, (due, next(order), data, out, addr))

    while running and (a.seconds <= 0 or time.monotonic() - start < a.seconds):
        wait = 0.05 if not queue else max(0.0, min(0.05, queue[0][0] - time.monotonic()))
        ready, _, _ = select.select([front, *upstream.values()], [], [], wait)
        for sock in ready:
            while True:
                try:
                    data, addr = sock.recvfrom(65535)
                except (BlockingIOError, ConnectionRefusedError):
                    break
                if sock is front:
                    if addr not in upstream:
                        up = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                        up.bind(("127.0.0.1", 0))
                        up.setblocking(False)
                        upstream[addr] = up
                        client_of[up.fileno()] = addr
                    push("up", data, upstream[addr], target)
                else:
                    push("down", data, front, client_of[sock.fileno()])
        now = time.monotonic()
        while queue and queue[0][0] <= now:
            _, _, data, out, addr = heapq.heappop(queue)
            try:
                out.sendto(data, addr)
            except OSError:
                pass
    span = max(1e-3, time.monotonic() - start)
    for name, (n, size, lost) in stats.items():
        print(f"{name}: {n} packets ({n / span:.0f}/s), {size / span / 1024.0:.1f} KB/s, {lost} dropped", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
