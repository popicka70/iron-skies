"""Unit and HTTP integration tests for tools/server_registry.py."""

from __future__ import annotations

import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS_DIR = ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import server_registry  # noqa: E402


class ServerRegistryTests(unittest.TestCase):
    def _start_server(
        self,
        max_servers: int = 512,
        ttl_ms: int = 90_000,
        shared_token: str | None = None,
    ) -> tuple[server_registry.RegistryHttpServer, str]:
        store = server_registry.RegistryStore(
            max_servers=max_servers,
            ttl_ms=ttl_ms,
            shared_token=shared_token,
        )
        srv = server_registry.RegistryHttpServer(
            ("127.0.0.1", 0), server_registry.make_handler(store)
        )
        port = srv.server_address[1]
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close()))
        return srv, f"http://127.0.0.1:{port}"

    def _request(
        self,
        url: str,
        method: str = "GET",
        body: dict | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req_headers = dict(headers or {})
        if data is not None:
            req_headers.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            try:
                return err.code, json.loads(err.read().decode("utf-8"))
            finally:
                err.close()

    def test_register_query_and_delete_roundtrip(self) -> None:
        _, base = self._start_server()

        status, resp = self._request(
            f"{base}/api/v1/servers/heartbeat",
            method="POST",
            body={
                "name": "Channel Dogfight",
                "port": 7777,
                "theatre": "normandy-1944",
                "weatherPreset": "overcast",
                "players": 4,
                "maxPlayers": 64,
                "hasPassword": True,
                "whitelist": True,
                "version": "1",
                "secret": "my-secret",
            },
        )
        self.assertEqual(200, status)
        self.assertTrue(resp["ok"])
        self.assertEqual("127.0.0.1", resp["host"])

        status, listed = self._request(f"{base}/api/v1/servers")
        self.assertEqual(200, status)
        self.assertEqual(1, listed["protocolVersion"])
        self.assertEqual(1, len(listed["servers"]))
        entry = listed["servers"][0]
        self.assertEqual("Channel Dogfight", entry["name"])
        self.assertEqual("127.0.0.1", entry["host"])
        self.assertEqual(7777, entry["port"])
        self.assertTrue(entry["hasPassword"])
        self.assertTrue(entry["whitelist"])
        self.assertNotIn("secret", entry)

        # Spoofed overwrite/delete rejected with 403.
        status, _ = self._request(
            f"{base}/api/v1/servers/heartbeat",
            method="POST",
            body={
                "name": "Spoofed",
                "port": 7777,
                "secret": "wrong",
            },
        )
        self.assertEqual(403, status)

        status, _ = self._request(
            f"{base}/api/v1/servers/heartbeat?port=7777",
            method="DELETE",
            headers={"X-Registry-Secret": "wrong"},
        )
        self.assertEqual(403, status)

        # Valid secret delete removes server.
        status, del_resp = self._request(
            f"{base}/api/v1/servers/heartbeat?port=7777",
            method="DELETE",
            headers={"X-Registry-Secret": "my-secret"},
        )
        self.assertEqual(200, status)
        self.assertTrue(del_resp["removed"])

        status, listed = self._request(f"{base}/api/v1/servers")
        self.assertEqual(0, len(listed["servers"]))

    def test_shared_token_and_validation(self) -> None:
        _, base = self._start_server(shared_token="shared-abc")

        status, _ = self._request(
            f"{base}/api/v1/servers/heartbeat",
            method="POST",
            body={"name": "Wing", "port": 7777},
        )
        self.assertEqual(401, status)

        status, _ = self._request(
            f"{base}/api/v1/servers/heartbeat",
            method="POST",
            body={"name": "Wing", "port": 7777},
            headers={"Authorization": "Bearer shared-abc"},
        )
        self.assertEqual(200, status)

        # Over-long name rejected.
        status, _ = self._request(
            f"{base}/api/v1/servers/heartbeat",
            method="POST",
            body={"name": "x" * 49, "port": 7778},
            headers={"Authorization": "Bearer shared-abc"},
        )
        self.assertEqual(400, status)

    def test_store_ttl_and_capacity(self) -> None:
        store = server_registry.RegistryStore(max_servers=1, ttl_ms=5000)
        s1, _ = store.upsert({"name": "A", "host": "198.51.100.1", "port": 7777}, "198.51.100.1", 1000, None)
        self.assertEqual(server_registry.HTTPStatus.OK, s1)

        s2, _ = store.upsert({"name": "B", "host": "198.51.100.2", "port": 7777}, "198.51.100.2", 2000, None)
        self.assertEqual(server_registry.HTTPStatus.SERVICE_UNAVAILABLE, s2)

        # After TTL expires at 6001 ms, B is accepted.
        s3, _ = store.upsert({"name": "B", "host": "198.51.100.2", "port": 7777}, "198.51.100.2", 6001, None)
        self.assertEqual(server_registry.HTTPStatus.OK, s3)


if __name__ == "__main__":
    unittest.main()
