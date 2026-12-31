"""The relay of the online pacing bench: it forwards both ways, delays, and drops what it is told to drop."""
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path

RELAY = Path(__file__).resolve().parents[2] / "tools" / "net_impair_proxy.py"


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class RelayTest(unittest.TestCase):
    def relay(self, *flags: str) -> tuple[socket.socket, socket.socket]:
        """Starts a relay; returns the client socket (connected to it) and the server socket behind it."""
        server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        server.bind(("127.0.0.1", 0))
        server.settimeout(0.3)
        port = free_port()
        process = subprocess.Popen(
            [sys.executable, str(RELAY), "--listen", str(port), "--target",
             f"127.0.0.1:{server.getsockname()[1]}", "--seconds", "20", *flags],
            stdout=subprocess.DEVNULL)
        client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        client.connect(("127.0.0.1", port))
        client.settimeout(2.0)
        self.addCleanup(process.wait)
        self.addCleanup(process.terminate)
        self.addCleanup(client.close)
        self.addCleanup(server.close)
        return client, server

    def deliver(self, client: socket.socket, server: socket.socket, data: bytes, timeout: float = 5.0):
        """Sends until the server gets it: the relay process needs a moment to open its port."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                client.send(data)
                return server.recvfrom(100)
            except (ConnectionRefusedError, TimeoutError):
                time.sleep(0.02)
        return None

    def test_forwards_both_ways_and_delays(self):
        client, server = self.relay("--delay", "40")
        received = self.deliver(client, server, b"up")
        self.assertIsNotNone(received)
        self.assertEqual(b"up", received[0])
        start = time.monotonic()
        server.sendto(b"down", received[1])
        self.assertEqual(b"down", client.recv(100))
        self.assertGreaterEqual(time.monotonic() - start, 0.039)

    def test_full_loss_delivers_nothing(self):
        client, server = self.relay("--loss", "100")
        self.assertIsNone(self.deliver(client, server, b"up", timeout=1.5))


if __name__ == "__main__":
    unittest.main()
