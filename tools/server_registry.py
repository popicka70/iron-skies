#!/usr/bin/env python3
"""Dependency-free HTTP/1.1 JSON Internet server registry for Iron Skies.

Endpoints:
  GET    /health
  GET    /api/v1/servers
  POST   /api/v1/servers/heartbeat
  DELETE /api/v1/servers/heartbeat

Run:
  python3 tools/server_registry.py --host 0.0.0.0 --port 8787
"""

from __future__ import annotations

import argparse
import hmac
import ipaddress
import json
import os
import re
import signal
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

PROTOCOL_VERSION = 1
CURRENT_SERVER_VERSION = "1"
DEFAULT_TTL_SECONDS = 90
DEFAULT_MAX_SERVERS = 512
MAX_BODY_BYTES = 4096

MAX_NAME_LENGTH = 48
MAX_HOST_LENGTH = 253
MAX_THEATRE_LENGTH = 32
MAX_WEATHER_LENGTH = 32
MAX_VERSION_LENGTH = 32
MAX_SECRET_LENGTH = 128
MAX_PLAYERS_LIMIT = 255

_IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_DNS_LABEL_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")


def _has_control_chars(value: str) -> bool:
    return any(ord(c) < 0x20 or ord(c) == 0x7F for c in value)


def _is_printable_no_space_ascii(value: str) -> bool:
    return all(0x21 <= ord(c) <= 0x7E for c in value)


def normalize_host(raw_host: str | None) -> str:
    if not raw_host:
        return ""
    trimmed = raw_host.strip()
    if trimmed.startswith("[") and trimmed.endswith("]") and len(trimmed) > 2:
        trimmed = trimmed[1:-1]
    try:
        ip = ipaddress.ip_address(trimmed)
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        return str(ip)
    except ValueError:
        return trimmed.lower()


def is_valid_host(host: str) -> bool:
    if not host or len(host) > MAX_HOST_LENGTH:
        return False
    if any(ord(c) <= 0x20 or ord(c) >= 0x7F or c in "/\\?#@ " for c in host):
        return False
    try:
        ip = ipaddress.ip_address(host)
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        if ip.is_unspecified:
            return False
        if isinstance(ip, ipaddress.IPv4Address) and str(ip) == "255.255.255.255":
            return False
        return True
    except ValueError:
        pass

    if ":" in host or host.startswith(".") or host.endswith("."):
        return False
    labels = host.split(".")
    return all(bool(_DNS_LABEL_RE.match(label)) for label in labels)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def validate_heartbeat(
    payload: dict[str, Any],
    peer_ip: str,
    now_ms: int,
) -> tuple[dict[str, Any] | None, str | None, str]:
    if not isinstance(payload, dict):
        return None, None, "Expected JSON object."

    raw_host = payload.get("host")
    if isinstance(raw_host, str) and raw_host.strip():
        host = normalize_host(raw_host)
    else:
        host = normalize_host(peer_ip)

    if not is_valid_host(host):
        return None, None, "Invalid or missing server host."

    port = payload.get("port")
    if not _is_int(port) or port < 1 or port > 65535:
        return None, None, "Port must be between 1 and 65535."

    raw_name = payload.get("name")
    if not isinstance(raw_name, str):
        return None, None, "Server name is required."
    name = raw_name.strip()
    if not name or len(name) > MAX_NAME_LENGTH or _has_control_chars(name):
        return None, None, f"Server name must be 1..{MAX_NAME_LENGTH} printable characters."

    raw_theatre = payload.get("theatre", "normandy-1944")
    if not isinstance(raw_theatre, str):
        return None, None, "Invalid theatre."
    theatre = raw_theatre.strip()
    if not theatre or len(theatre) > MAX_THEATRE_LENGTH or not _IDENTIFIER_RE.match(theatre):
        return None, None, f"Theatre must be 1..{MAX_THEATRE_LENGTH} identifier characters."

    raw_weather = payload.get("weatherPreset", "calm")
    if not isinstance(raw_weather, str):
        return None, None, "Invalid weatherPreset."
    weather = raw_weather.strip()
    if not weather or len(weather) > MAX_WEATHER_LENGTH or not _IDENTIFIER_RE.match(weather):
        return None, None, f"Weather preset must be 1..{MAX_WEATHER_LENGTH} identifier characters."

    raw_version = payload.get("version", CURRENT_SERVER_VERSION)
    if not isinstance(raw_version, str):
        return None, None, "Invalid version."
    version = raw_version.strip()
    if not version or len(version) > MAX_VERSION_LENGTH or not _is_printable_no_space_ascii(version):
        return None, None, f"Server version must be 1..{MAX_VERSION_LENGTH} non-whitespace ASCII characters."

    max_players = payload.get("maxPlayers", 64)
    if not _is_int(max_players) or max_players < 1 or max_players > MAX_PLAYERS_LIMIT:
        return None, None, f"maxPlayers must be between 1 and {MAX_PLAYERS_LIMIT}."

    players = payload.get("players", 0)
    if not _is_int(players) or players < 0 or players > max_players:
        return None, None, "players must be between 0 and maxPlayers."

    has_password = payload.get("hasPassword", False)
    whitelist = payload.get("whitelist", False)
    if not isinstance(has_password, bool) or not isinstance(whitelist, bool):
        return None, None, "hasPassword and whitelist must be booleans."

    secret = payload.get("secret")
    if secret is not None:
        if not isinstance(secret, str) or len(secret) > MAX_SECRET_LENGTH or _has_control_chars(secret):
            return None, None, f"Secret must be at most {MAX_SECRET_LENGTH} printable characters."
        if secret == "":
            secret = None

    entry = {
        "name": name,
        "host": host,
        "port": port,
        "theatre": theatre,
        "weatherPreset": weather,
        "players": players,
        "maxPlayers": max_players,
        "hasPassword": has_password,
        "whitelist": whitelist,
        "version": version,
        "lastSeenUtcMs": now_ms,
    }
    return entry, secret, ""


def _parse_bool_param(values: list[str] | None) -> bool | None:
    if not values:
        return None
    val = values[-1].strip().lower()
    if val in ("1", "true", "yes"):
        return True
    if val in ("0", "false", "no"):
        return False
    return None


class RegistryStore:
    """Thread-safe in-memory server registry matching ServerRegistryCatalog semantics."""

    def __init__(
        self,
        max_servers: int = DEFAULT_MAX_SERVERS,
        ttl_ms: int = DEFAULT_TTL_SECONDS * 1000,
        shared_token: str | None = None,
    ) -> None:
        self._lock = threading.Lock()
        self._entries: dict[tuple[str, int], tuple[dict[str, Any], str | None]] = {}
        self.max_servers = max(1, max_servers)
        self.ttl_ms = max(1000, ttl_ms)
        self.shared_token = shared_token if shared_token else None

    def _is_authorized(self, bearer_token: str | None) -> bool:
        if self.shared_token is None:
            return True
        if not bearer_token:
            return False
        return hmac.compare_digest(self.shared_token.encode("utf-8"), bearer_token.encode("utf-8"))

    def _prune_locked(self, now_ms: int) -> int:
        expired = [
            key
            for key, (entry, _secret) in self._entries.items()
            if now_ms - entry["lastSeenUtcMs"] > self.ttl_ms
        ]
        for key in expired:
            del self._entries[key]
        return len(expired)

    def upsert(
        self,
        payload: dict[str, Any],
        peer_ip: str,
        now_ms: int,
        bearer_token: str | None,
    ) -> tuple[HTTPStatus, dict[str, Any]]:
        if not self._is_authorized(bearer_token):
            return HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Unauthorized"}

        entry, secret, err = validate_heartbeat(payload, peer_ip, now_ms)
        if entry is None:
            return HTTPStatus.BAD_REQUEST, {"ok": False, "error": err}

        key = (entry["host"].lower(), entry["port"])
        with self._lock:
            self._prune_locked(now_ms)
            existing = self._entries.get(key)
            if existing is not None:
                existing_entry, existing_secret = existing
                if existing_secret is not None:
                    if secret is None or not hmac.compare_digest(
                        existing_secret.encode("utf-8"), secret.encode("utf-8")
                    ):
                        return HTTPStatus.FORBIDDEN, {
                            "ok": False,
                            "error": "Server secret does not match existing registration.",
                        }
                retained_secret = existing_secret if existing_secret is not None else secret
                self._entries[key] = (entry, retained_secret)
            else:
                if len(self._entries) >= self.max_servers:
                    return HTTPStatus.SERVICE_UNAVAILABLE, {
                        "ok": False,
                        "error": f"Registry server capacity ({self.max_servers}) reached.",
                    }
                self._entries[key] = (entry, secret)

        return HTTPStatus.OK, {
            "ok": True,
            "host": entry["host"],
            "port": entry["port"],
            "ttlMs": self.ttl_ms,
            "lastSeenUtcMs": entry["lastSeenUtcMs"],
        }

    def remove(
        self,
        host_override: str | None,
        port: int | None,
        peer_ip: str,
        secret: str | None,
        bearer_token: str | None,
        now_ms: int,
    ) -> tuple[HTTPStatus, dict[str, Any]]:
        if not self._is_authorized(bearer_token):
            return HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "Unauthorized"}

        host = normalize_host(host_override if host_override else peer_ip)
        if not is_valid_host(host) or not _is_int(port) or port < 1 or port > 65535:
            return HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid host or port."}

        key = (host.lower(), int(port))
        with self._lock:
            self._prune_locked(now_ms)
            existing = self._entries.get(key)
            if existing is None:
                return HTTPStatus.OK, {"ok": True, "removed": False}
            _existing_entry, existing_secret = existing
            if existing_secret is not None:
                if not secret or not hmac.compare_digest(
                    existing_secret.encode("utf-8"), secret.encode("utf-8")
                ):
                    return HTTPStatus.FORBIDDEN, {
                        "ok": False,
                        "error": "Server secret does not match existing registration.",
                    }
            del self._entries[key]
            return HTTPStatus.OK, {"ok": True, "removed": True}

    def query(self, params: dict[str, list[str]], now_ms: int) -> dict[str, Any]:
        with self._lock:
            self._prune_locked(now_ms)
            entries = [dict(entry) for (entry, _secret) in self._entries.values()]

        q = (params.get("q") or [""])[-1].strip().lower()
        host_filter = (params.get("host") or [""])[-1].strip().lower()
        port_raw = (params.get("port") or [""])[-1].strip()
        port_filter: int | None = int(port_raw) if port_raw.isdigit() else None
        theatre_filter = (params.get("theatre") or [""])[-1].strip().lower()
        version_filter = (params.get("version") or [""])[-1].strip()
        pw_filter = _parse_bool_param(params.get("hasPassword"))
        wl_filter = _parse_bool_param(params.get("whitelist"))
        hide_full = _parse_bool_param(params.get("hideFull")) is True
        hide_empty = _parse_bool_param(params.get("hideEmpty")) is True
        sort_mode = (params.get("sort") or ["players"])[-1].strip().lower()

        filtered: list[dict[str, Any]] = []
        for e in entries:
            if q:
                hay = (e["name"], e["host"], e["theatre"])
                if not any(q in field.lower() for field in hay):
                    continue
            if host_filter and host_filter not in e["host"].lower():
                continue
            if port_filter is not None and e["port"] != port_filter:
                continue
            if theatre_filter and e["theatre"].lower() != theatre_filter:
                continue
            if version_filter and e["version"] != version_filter:
                continue
            if pw_filter is not None and e["hasPassword"] != pw_filter:
                continue
            if wl_filter is not None and e["whitelist"] != wl_filter:
                continue
            if hide_full and e["players"] >= e["maxPlayers"]:
                continue
            if hide_empty and e["players"] <= 0:
                continue
            filtered.append(e)

        def sort_key(item: dict[str, Any]) -> tuple[Any, ...]:
            tie = (
                item["name"].lower(),
                item["name"],
                item["host"].lower(),
                item["host"],
                item["port"],
            )
            if sort_mode == "name":
                return tie
            if sort_mode == "recent":
                return (-item["lastSeenUtcMs"], *tie)
            return (-item["players"], *tie)

        filtered.sort(key=sort_key)
        return {
            "protocolVersion": PROTOCOL_VERSION,
            "serverTimeUtcMs": now_ms,
            "ttlMs": self.ttl_ms,
            "servers": filtered,
        }

    def count(self, now_ms: int) -> int:
        with self._lock:
            self._prune_locked(now_ms)
            return len(self._entries)


def make_handler(store: RegistryStore) -> type[BaseHTTPRequestHandler]:
    class RegistryHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:
            # Keep stdout clean and quiet unless errors occur.
            return

        def _bearer_token(self) -> str | None:
            auth = self.headers.get("Authorization", "")
            if auth.lower().startswith("bearer "):
                return auth[7:].strip()
            return None

        def _read_json_body(self) -> tuple[dict[str, Any] | None, tuple[HTTPStatus, dict[str, Any]] | None]:
            raw_len = self.headers.get("Content-Length")
            if raw_len is None or raw_len.strip() == "0":
                return None, None
            try:
                length = int(raw_len)
            except ValueError:
                return None, (HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid Content-Length."})
            if length < 0 or length > MAX_BODY_BYTES:
                return None, (HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"ok": False, "error": "Payload too large."})
            body = self.rfile.read(length)
            try:
                decoded = json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                return None, (HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Malformed JSON."})
            if not isinstance(decoded, dict):
                return None, (HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Expected JSON object."})
            return decoded, None

        def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            now_ms = int(time.time() * 1000)
            if parsed.path == "/health":
                self._send_json(HTTPStatus.OK, {"ok": True, "servers": store.count(now_ms)})
                return
            if parsed.path == "/api/v1/servers":
                params = parse_qs(parsed.query, keep_blank_values=False)
                self._send_json(HTTPStatus.OK, store.query(params, now_ms))
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Not found"})

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path != "/api/v1/servers/heartbeat":
                self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Not found"})
                return
            payload, err_resp = self._read_json_body()
            if err_resp is not None:
                self._send_json(*err_resp)
                return
            if payload is None:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Missing JSON body."})
                return
            now_ms = int(time.time() * 1000)
            status, body = store.upsert(payload, self.client_address[0], now_ms, self._bearer_token())
            self._send_json(status, body)

        def do_DELETE(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path != "/api/v1/servers/heartbeat":
                self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "Not found"})
                return
            params = parse_qs(parsed.query, keep_blank_values=False)
            payload, err_resp = self._read_json_body()
            if err_resp is not None:
                self._send_json(*err_resp)
                return

            host_override = (params.get("host") or [None])[-1]
            port_param = (params.get("port") or [None])[-1]
            port: int | None = int(port_param) if port_param and port_param.isdigit() else None
            secret = self.headers.get("X-Registry-Secret") or (params.get("secret") or [None])[-1]

            if payload is not None:
                if host_override is None and isinstance(payload.get("host"), str):
                    host_override = payload.get("host")
                if port is None and _is_int(payload.get("port")):
                    port = payload.get("port")
                if secret is None and isinstance(payload.get("secret"), str):
                    secret = payload.get("secret")

            now_ms = int(time.time() * 1000)
            status, body = store.remove(
                host_override,
                port,
                self.client_address[0],
                secret,
                self._bearer_token(),
                now_ms,
            )
            self._send_json(status, body)

    return RegistryHandler


class RegistryHttpServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Iron Skies Internet server registry")
    parser.add_argument("--host", default="0.0.0.0", help="Bind host (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8787, help="Bind port, 0 for ephemeral (default: 8787)")
    parser.add_argument("--ttl", type=int, default=DEFAULT_TTL_SECONDS, help="Entry TTL seconds (default: 90)")
    parser.add_argument("--max-servers", type=int, default=DEFAULT_MAX_SERVERS, help="Max registered servers (default: 512)")
    parser.add_argument(
        "--token",
        default=os.environ.get("IRON_SKIES_REGISTRY_TOKEN", ""),
        help="Optional shared bearer token (or set IRON_SKIES_REGISTRY_TOKEN)",
    )
    parser.add_argument("--port-file", default="", help="Optional file to write the bound port into")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    store = RegistryStore(
        max_servers=args.max_servers,
        ttl_ms=max(1, args.ttl) * 1000,
        shared_token=args.token or None,
    )
    server = RegistryHttpServer((args.host, args.port), make_handler(store))
    actual_port = int(server.server_address[1])

    if args.port_file:
        port_path = Path(args.port_file)
        port_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = port_path.with_suffix(".tmp")
        tmp.write_text(f"{actual_port}\n", encoding="utf-8")
        tmp.replace(port_path)

    def _handle_signal(_signum: int, _frame: Any) -> None:
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    display_host = "127.0.0.1" if args.host == "0.0.0.0" else args.host
    print(
        f"[registry] listening on http://{display_host}:{actual_port} "
        f"ttl={args.ttl}s max_servers={args.max_servers}",
        flush=True,
    )
    try:
        server.serve_forever(poll_interval=0.25)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
