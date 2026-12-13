#!/usr/bin/env python3
"""Official YouTube Data API v3 CLI helper for Iron Skies.

Uses Google's documented OAuth 2.0 Installed App (Desktop) loopback flow with
PKCE (S256) and YouTube's Resumable Upload API. Requires zero third-party Python
packages (pure Python 3 standard library).

Security invariant: OAuth client secrets and refresh tokens MUST stay outside the
git repository (default: ~/.config/iron-skies/youtube/). Any path resolving
inside the repository tree is rejected.

Usage examples:
    python3 tools/youtube_upload.py --check-auth
    python3 tools/youtube_upload.py --list-playlists
    python3 tools/youtube_upload.py \\
        --video build/youtube-clips/normandy-p51d-3840x2160-60fps.mp4 \\
        --title "Iron Skies Showcase #1 — 4K WW2 Flight Sim" \\
        --description-file docs/media/youtube/showcase-01.txt \\
        --tags "Iron Skies,WW2 flight simulator,Godot,6-DOF,open source" \\
        --privacy private --dry-run
"""

from __future__ import annotations

import argparse
import base64
from dataclasses import dataclass
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import mimetypes
import os
from pathlib import Path
import secrets
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

REPO_ROOT = Path(__file__).resolve().parents[1]
USER_AGENT = "IronSkies-youtube-upload/1.0 (open-source flight sim; contact via repo)"
YOUTUBE_SCOPES = (
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/youtube.force-ssl",
)
VALID_PRIVACY = ("private", "unlisted", "public")
VALID_THUMB_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_TITLE_CHARS = 100
MAX_DESC_BYTES = 5000
MAX_TAGS_CHARS = 500
MAX_THUMB_BYTES = 2 * 1024 * 1024
CHUNK_ALIGN_BYTES = 256 * 1024

DEFAULT_CONFIG_DIR = Path.home() / ".config" / "iron-skies" / "youtube"
DEFAULT_SECRETS_PATH = DEFAULT_CONFIG_DIR / "client_secrets.json"
DEFAULT_TOKEN_PATH = DEFAULT_CONFIG_DIR / "token.json"

YOUTUBE_CHANNELS_URL = "https://www.googleapis.com/youtube/v3/channels?part=snippet,statistics&mine=true"
YOUTUBE_PLAYLISTS_URL = "https://www.googleapis.com/youtube/v3/playlists?part=snippet,status&mine=true&maxResults=50"
YOUTUBE_RESUMABLE_INIT_URL = "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status"
YOUTUBE_THUMBNAIL_URL = "https://www.googleapis.com/upload/youtube/v3/thumbnails/set"
YOUTUBE_PLAYLIST_ITEMS_URL = "https://www.googleapis.com/youtube/v3/playlistItems?part=snippet"


@dataclass(frozen=True)
class UploadRequest:
    video_path: Path
    title: str
    description: str
    tags: tuple[str, ...]
    category_id: str
    privacy_status: str
    made_for_kids: bool
    thumbnail_path: Path | None
    playlist_id: str | None
    chunk_bytes: int

    def to_metadata_body(self) -> dict:
        snippet: dict = {
            "title": self.title,
            "description": self.description,
            "categoryId": self.category_id,
        }
        if self.tags:
            snippet["tags"] = list(self.tags)
        return {
            "snippet": snippet,
            "status": {
                "privacyStatus": self.privacy_status,
                "selfDeclaredMadeForKids": self.made_for_kids,
            },
        }


def compute_pkce_pair(verifier: str | None = None) -> tuple[str, str]:
    """Return (code_verifier, S256 code_challenge) per RFC 7636."""
    raw_verifier = verifier or secrets.token_urlsafe(64)
    digest = hashlib.sha256(raw_verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return raw_verifier, challenge


def align_chunk_bytes(chunk_mb: int) -> int:
    """Convert megabytes to a positive 256 KB-aligned YouTube resumable chunk size."""
    if chunk_mb <= 0:
        raise ValueError(f"--chunk-mb must be >= 1 (got {chunk_mb})")
    raw = chunk_mb * 1024 * 1024
    return max(CHUNK_ALIGN_BYTES, (raw // CHUNK_ALIGN_BYTES) * CHUNK_ALIGN_BYTES)


def parse_tags(raw: str | None) -> tuple[str, ...]:
    if not raw:
        return ()
    cleaned: list[str] = []
    seen: set[str] = set()
    for part in raw.split(","):
        tag = part.strip()
        if tag and tag not in seen:
            cleaned.append(tag)
            seen.add(tag)
    return tuple(cleaned)


def ensure_outside_repo(path: Path, repo_root: Path = REPO_ROOT) -> Path:
    """Reject any credential/token path located inside the git repository."""
    resolved = path.expanduser().resolve()
    root_resolved = repo_root.resolve()
    try:
        resolved.relative_to(root_resolved)
        raise ValueError(
            f"Refusing credential path inside git repository ({resolved}). "
            f"Keep OAuth secrets outside the repo, e.g. {DEFAULT_CONFIG_DIR}/."
        )
    except ValueError as exc:
        if "Refusing credential path" in str(exc):
            raise
    # Also guard if path is inside any ancestor/worktree directory containing a .git marker.
    for parent in resolved.parents:
        if (parent / ".git").exists() and (
            parent.name.startswith("iron-skies") or parent == root_resolved
        ):
            raise ValueError(
                f"Refusing credential path inside repository worktree ({resolved}). "
                f"Keep OAuth secrets outside the repo, e.g. {DEFAULT_CONFIG_DIR}/."
            )
    return resolved


def validate_upload_request(
    *,
    video_path: Path,
    title: str,
    description: str,
    tags: tuple[str, ...],
    category_id: str,
    privacy_status: str,
    made_for_kids: bool,
    thumbnail_path: Path | None = None,
    playlist_id: str | None = None,
    chunk_mb: int = 8,
) -> UploadRequest:
    """Validate upload parameters against YouTube Data API v3 constraints."""
    clean_title = title.strip()
    if not clean_title:
        raise ValueError("Video title must not be empty.")
    if len(clean_title) > MAX_TITLE_CHARS:
        raise ValueError(f"Video title exceeds {MAX_TITLE_CHARS} characters ({len(clean_title)}).")

    desc_bytes = len(description.encode("utf-8"))
    if desc_bytes > MAX_DESC_BYTES:
        raise ValueError(f"Video description exceeds {MAX_DESC_BYTES} UTF-8 bytes ({desc_bytes}).")

    joined_tags = ",".join(tags)
    if len(joined_tags) > MAX_TAGS_CHARS:
        raise ValueError(f"Total tags length exceeds {MAX_TAGS_CHARS} characters ({len(joined_tags)}).")

    if privacy_status not in VALID_PRIVACY:
        raise ValueError(f"Invalid --privacy '{privacy_status}'; expected one of {VALID_PRIVACY}.")

    if not category_id.strip().isdigit():
        raise ValueError(f"Invalid --category '{category_id}'; expected numeric YouTube category ID.")

    vpath = video_path.expanduser()
    if not vpath.is_file():
        raise FileNotFoundError(f"Video file not found: {vpath}")
    if vpath.stat().st_size <= 0:
        raise ValueError(f"Video file is empty: {vpath}")

    tpath: Path | None = None
    if thumbnail_path is not None:
        tpath = thumbnail_path.expanduser()
        if not tpath.is_file():
            raise FileNotFoundError(f"Thumbnail file not found: {tpath}")
        if tpath.suffix.lower() not in VALID_THUMB_EXTS:
            raise ValueError(f"Unsupported thumbnail format '{tpath.suffix}'; use JPG, PNG, or WEBP.")
        tsize = tpath.stat().st_size
        if tsize <= 0 or tsize > MAX_THUMB_BYTES:
            raise ValueError(f"Thumbnail size must be 1..{MAX_THUMB_BYTES} bytes (got {tsize}).")

    return UploadRequest(
        video_path=vpath,
        title=clean_title,
        description=description,
        tags=tags,
        category_id=category_id.strip(),
        privacy_status=privacy_status,
        made_for_kids=made_for_kids,
        thumbnail_path=tpath,
        playlist_id=playlist_id.strip() if playlist_id else None,
        chunk_bytes=align_chunk_bytes(chunk_mb),
    )


def _http_json(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout: int = 30,
) -> tuple[int, dict[str, str], dict | str]:
    req_headers = {"User-Agent": USER_AGENT}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=body, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            text = raw.decode("utf-8", errors="replace") if raw else ""
            try:
                parsed = json.loads(text) if text else {}
            except json.JSONDecodeError:
                parsed = text
            return resp.status, resp_headers, parsed
    except urllib.error.HTTPError as err:
        raw = err.read()
        resp_headers = {k.lower(): v for k, v in err.headers.items()} if err.headers else {}
        text = raw.decode("utf-8", errors="replace") if raw else str(err)
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            parsed = text
        return err.code, resp_headers, parsed


def _load_client_secrets(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError(
            f"OAuth client secrets not found at {path}.\n"
            f"Create an OAuth 2.0 Desktop client in Google Cloud Console (YouTube Data API v3)\n"
            f"and save it to {path} (outside the git repo)."
        )
    data = json.loads(path.read_text(encoding="utf-8"))
    cfg = data.get("installed") or data.get("web")
    if not isinstance(cfg, dict) or not cfg.get("client_id"):
        raise ValueError(f"Malformed OAuth client secrets file: {path}")
    return cfg


def _save_token(path: Path, token: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(token, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)


def _refresh_access_token(cfg: dict, token: dict, token_path: Path) -> dict:
    refresh_token = token.get("refresh_token")
    if not refresh_token:
        raise RuntimeError("Stored token has no refresh_token; re-authenticate interactively.")
    token_uri = cfg.get("token_uri", "https://oauth2.googleapis.com/token")
    params = {
        "client_id": cfg["client_id"],
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }
    if cfg.get("client_secret"):
        params["client_secret"] = cfg["client_secret"]
    encoded = urllib.parse.urlencode(params).encode("ascii")
    status, _, resp = _http_json(
        token_uri,
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        body=encoded,
    )
    if status != 200 or not isinstance(resp, dict) or "access_token" not in resp:
        raise RuntimeError(f"Token refresh failed (HTTP {status}): {resp}")
    updated = dict(token)
    updated["access_token"] = resp["access_token"]
    if resp.get("refresh_token"):
        updated["refresh_token"] = resp["refresh_token"]
    updated["expires_at"] = time.time() + float(resp.get("expires_in", 3600))
    _save_token(token_path, updated)
    return updated


def _run_interactive_oauth(cfg: dict, token_path: Path) -> dict:
    verifier, challenge = compute_pkce_pair()
    state = secrets.token_urlsafe(24)
    result: dict[str, str | None] = {"code": None, "error": None}
    done = threading.Event()

    class CallbackHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            got_state = (qs.get("state") or [""])[0]
            if got_state != state:
                result["error"] = "OAuth state mismatch"
                self._respond(400, "OAuth state mismatch. You may close this window.")
            elif "error" in qs:
                result["error"] = qs["error"][0]
                self._respond(400, f"Authorization failed: {result['error']}")
            elif "code" in qs:
                result["code"] = qs["code"][0]
                self._respond(200, "Iron Skies YouTube authorization complete. You may close this tab.")
            else:
                self._respond(400, "Missing authorization code.")
            done.set()

        def _respond(self, code: int, message: str) -> None:
            body = f"<html><body><h3>{message}</h3></body></html>".encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt: str, *args: object) -> None:  # noqa: ARG002
            return

    server = HTTPServer(("127.0.0.1", 0), CallbackHandler)
    port = server.server_address[1]
    redirect_uri = f"http://127.0.0.1:{port}/callback"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        auth_uri = cfg.get("auth_uri", "https://accounts.google.com/o/oauth2/v2/auth")
        auth_params = {
            "client_id": cfg["client_id"],
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": " ".join(YOUTUBE_SCOPES),
            "access_type": "offline",
            "prompt": "consent select_account",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": state,
        }
        full_auth_url = f"{auth_uri}?{urllib.parse.urlencode(auth_params)}"
        print("Open this URL in your browser and select your Iron Skies Brand Account channel:")
        print(f"  {full_auth_url}\n")
        try:
            webbrowser.open(full_auth_url, new=1, autoraise=True)
        except Exception:
            pass

        if not done.wait(timeout=300):
            raise TimeoutError("Timed out after 300s waiting for Google OAuth consent callback.")
        if result["error"]:
            raise RuntimeError(f"Google OAuth returned error: {result['error']}")
        auth_code = result["code"]
        if not auth_code:
            raise RuntimeError("No authorization code received.")
    finally:
        server.shutdown()
        server.server_close()

    token_uri = cfg.get("token_uri", "https://oauth2.googleapis.com/token")
    exchange = {
        "code": auth_code,
        "client_id": cfg["client_id"],
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
        "code_verifier": verifier,
    }
    if cfg.get("client_secret"):
        exchange["client_secret"] = cfg["client_secret"]
    status, _, resp = _http_json(
        token_uri,
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        body=urllib.parse.urlencode(exchange).encode("ascii"),
    )
    if status != 200 or not isinstance(resp, dict) or "access_token" not in resp:
        raise RuntimeError(f"OAuth token exchange failed (HTTP {status}): {resp}")

    token = {
        "access_token": resp["access_token"],
        "refresh_token": resp.get("refresh_token", ""),
        "token_type": resp.get("token_type", "Bearer"),
        "scope": resp.get("scope", " ".join(YOUTUBE_SCOPES)),
        "expires_at": time.time() + float(resp.get("expires_in", 3600)),
    }
    _save_token(token_path, token)
    return token


def get_access_token(secrets_path: Path, token_path: Path) -> str:
    safe_secrets = ensure_outside_repo(secrets_path)
    safe_token = ensure_outside_repo(token_path)
    cfg = _load_client_secrets(safe_secrets)

    if safe_token.is_file():
        token = json.loads(safe_token.read_text(encoding="utf-8"))
        if float(token.get("expires_at", 0.0)) - 60.0 > time.time() and token.get("access_token"):
            return str(token["access_token"])
        if token.get("refresh_token"):
            try:
                refreshed = _refresh_access_token(cfg, token, safe_token)
                return str(refreshed["access_token"])
            except Exception as exc:
                print(f"Token refresh failed ({exc}); starting fresh consent flow.", file=sys.stderr)

    fresh = _run_interactive_oauth(cfg, safe_token)
    return str(fresh["access_token"])


def check_auth(access_token: str) -> int:
    status, _, body = _http_json(
        YOUTUBE_CHANNELS_URL,
        headers={"Authorization": f"Bearer {access_token}"},
    )
    if status != 200 or not isinstance(body, dict):
        print(f"Channel lookup failed (HTTP {status}): {body}", file=sys.stderr)
        return 1
    items = body.get("items") or []
    if not items:
        print("Authenticated Google account has no YouTube channel yet.")
        print("Create or select your 'Iron Skies' Brand Account at https://www.youtube.com/account")
        return 1
    for item in items:
        snip = item.get("snippet", {})
        stats = item.get("statistics", {})
        print(
            f"Authenticated channel: title={snip.get('title')!r} "
            f"handle={snip.get('customUrl', '<none>')} "
            f"id={item.get('id')} "
            f"videos={stats.get('videoCount', '?')}"
        )
    return 0


def list_playlists(access_token: str) -> int:
    status, _, body = _http_json(
        YOUTUBE_PLAYLISTS_URL,
        headers={"Authorization": f"Bearer {access_token}"},
    )
    if status != 200 or not isinstance(body, dict):
        print(f"Playlist lookup failed (HTTP {status}): {body}", file=sys.stderr)
        return 1
    items = body.get("items") or []
    if not items:
        print("No playlists found on authenticated channel.")
        return 0
    for item in items:
        snip = item.get("snippet", {})
        stat = item.get("status", {})
        print(f"{item.get('id')}  [{stat.get('privacyStatus', '?')}]  {snip.get('title', '')}")
    return 0


def upload_video(access_token: str, req: UploadRequest) -> dict:
    """Execute YouTube Resumable Upload (+ optional thumbnail & playlist insertion)."""
    total_bytes = req.video_path.stat().st_size
    mime_type = mimetypes.guess_type(req.video_path.name)[0] or "video/mp4"
    metadata_bytes = json.dumps(req.to_metadata_body()).encode("utf-8")

    init_status, init_headers, init_body = _http_json(
        YOUTUBE_RESUMABLE_INIT_URL,
        method="POST",
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Length": str(total_bytes),
            "X-Upload-Content-Type": mime_type,
        },
        body=metadata_bytes,
        timeout=60,
    )
    if init_status not in (200, 201) or "location" not in init_headers:
        raise RuntimeError(f"Resumable upload initiation failed (HTTP {init_status}): {init_body}")

    session_url = init_headers["location"]
    offset = 0
    response_body: dict | None = None

    with req.video_path.open("rb") as fh:
        while offset < total_bytes:
            fh.seek(offset)
            chunk = fh.read(req.chunk_bytes)
            end = offset + len(chunk) - 1
            headers = {
                "Authorization": f"Bearer {access_token}",
                "Content-Type": mime_type,
                "Content-Length": str(len(chunk)),
                "Content-Range": f"bytes {offset}-{end}/{total_bytes}",
            }

            attempt = 0
            while True:
                status, resp_headers, body = _http_json(
                    session_url,
                    method="PUT",
                    headers=headers,
                    body=chunk,
                    timeout=180,
                )
                if status in (200, 201):
                    response_body = body if isinstance(body, dict) else {"raw": body}
                    offset = total_bytes
                    break
                if status == 308:
                    range_hdr = resp_headers.get("range", "")
                    if range_hdr.startswith("bytes=") and "-" in range_hdr:
                        acked_end = int(range_hdr.split("-", 1)[1])
                        offset = acked_end + 1
                    else:
                        offset = end + 1
                    pct = 100.0 * offset / total_bytes
                    print(f"Uploaded {offset}/{total_bytes} bytes ({pct:.1f}%)")
                    break
                if status in (429, 500, 502, 503, 504) and attempt < 5:
                    delay = min(32, 2 ** attempt)
                    attempt += 1
                    print(f"Transient HTTP {status}; retrying chunk in {delay}s...", file=sys.stderr)
                    time.sleep(delay)
                    continue
                raise RuntimeError(f"Chunk upload failed at offset {offset} (HTTP {status}): {body}")

    if not response_body or "id" not in response_body:
        raise RuntimeError(f"Upload finished without video ID: {response_body}")

    video_id = str(response_body["id"])
    print(f"Uploaded video ID: {video_id}  https://youtu.be/{video_id}")

    if req.thumbnail_path is not None:
        thumb_mime = mimetypes.guess_type(req.thumbnail_path.name)[0] or "image/jpeg"
        thumb_url = f"{YOUTUBE_THUMBNAIL_URL}?{urllib.parse.urlencode({'videoId': video_id})}"
        t_status, _, t_body = _http_json(
            thumb_url,
            method="POST",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": thumb_mime,
            },
            body=req.thumbnail_path.read_bytes(),
            timeout=60,
        )
        if t_status not in (200, 201):
            raise RuntimeError(f"Thumbnail upload failed for {video_id} (HTTP {t_status}): {t_body}")
        print(f"Uploaded custom thumbnail: {req.thumbnail_path}")

    if req.playlist_id is not None:
        pl_body = json.dumps(
            {
                "snippet": {
                    "playlistId": req.playlist_id,
                    "resourceId": {"kind": "youtube#video", "videoId": video_id},
                }
            }
        ).encode("utf-8")
        p_status, _, p_resp = _http_json(
            YOUTUBE_PLAYLIST_ITEMS_URL,
            method="POST",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json; charset=UTF-8",
            },
            body=pl_body,
            timeout=30,
        )
        if p_status not in (200, 201):
            raise RuntimeError(f"Playlist insert failed for {video_id} (HTTP {p_status}): {p_resp}")
        print(f"Added {video_id} to playlist {req.playlist_id}")

    return response_body


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Official Iron Skies YouTube Data API v3 upload helper.")
    parser.add_argument(
        "--client-secrets",
        type=Path,
        default=Path(os.environ.get("IRON_SKIES_YT_SECRETS", str(DEFAULT_SECRETS_PATH))),
        help=f"Path to Google OAuth client_secrets.json outside repo (default: {DEFAULT_SECRETS_PATH}).",
    )
    parser.add_argument(
        "--token",
        type=Path,
        default=Path(os.environ.get("IRON_SKIES_YT_TOKEN", str(DEFAULT_TOKEN_PATH))),
        help=f"Path to cached OAuth token JSON outside repo (default: {DEFAULT_TOKEN_PATH}).",
    )
    parser.add_argument("--check-auth", action="store_true", help="Verify OAuth & print authenticated YouTube channel.")
    parser.add_argument("--list-playlists", action="store_true", help="List playlists on authenticated channel.")
    parser.add_argument("--video", type=Path, help="Video file path to upload.")
    parser.add_argument("--title", default="", help="Video title (1..100 chars).")
    parser.add_argument("--description", default="", help="Video description text.")
    parser.add_argument("--description-file", type=Path, help="UTF-8 text file containing video description.")
    parser.add_argument("--tags", default="", help="Comma-separated video tags.")
    parser.add_argument("--category", default="20", help="YouTube numeric category ID (default: 20 = Gaming).")
    parser.add_argument("--privacy", default="private", choices=VALID_PRIVACY, help="Privacy status (default: private).")
    parser.add_argument("--made-for-kids", action="store_true", help="Mark selfDeclaredMadeForKids=true.")
    parser.add_argument("--thumbnail", type=Path, help="Optional custom thumbnail (<= 2 MB JPG/PNG/WEBP).")
    parser.add_argument("--playlist-id", default=None, help="Optional target playlist ID.")
    parser.add_argument("--chunk-mb", type=int, default=8, help="Resumable upload chunk size in MB (default: 8).")
    parser.add_argument("--dry-run", action="store_true", help="Validate request & print JSON payload without uploading.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    # Always validate credential paths early so repo-local secrets are never accepted.
    try:
        ensure_outside_repo(args.client_secrets)
        ensure_outside_repo(args.token)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.check_auth:
        token = get_access_token(args.client_secrets, args.token)
        return check_auth(token)

    if args.list_playlists:
        token = get_access_token(args.client_secrets, args.token)
        return list_playlists(token)

    if args.video is None:
        parser.error("Specify --check-auth, --list-playlists, or --video <path>.")

    description = args.description
    if args.description_file is not None:
        description = args.description_file.read_text(encoding="utf-8")

    try:
        req = validate_upload_request(
            video_path=args.video,
            title=args.title,
            description=description,
            tags=parse_tags(args.tags),
            category_id=args.category,
            privacy_status=args.privacy,
            made_for_kids=args.made_for_kids,
            thumbnail_path=args.thumbnail,
            playlist_id=args.playlist_id,
            chunk_mb=args.chunk_mb,
        )
    except (ValueError, FileNotFoundError) as exc:
        print(f"Validation error: {exc}", file=sys.stderr)
        return 2

    if args.dry_run:
        payload = {
            "video": str(req.video_path),
            "sizeBytes": req.video_path.stat().st_size,
            "chunkBytes": req.chunk_bytes,
            "thumbnail": str(req.thumbnail_path) if req.thumbnail_path else None,
            "playlistId": req.playlist_id,
            "body": req.to_metadata_body(),
        }
        print(json.dumps(payload, indent=2))
        return 0

    token = get_access_token(args.client_secrets, args.token)
    upload_video(token, req)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
