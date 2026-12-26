"""Networking, resumable HTTP Range download, and GitHub Release metadata for Iron Skies Linux Setup."""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    from linux_ui import UserCancelledError
except ImportError:
    # When bundled into a single standalone script, linux_ui symbols are already in globals().
    pass

USER_AGENT = "IronSkies-Setup/1.0 (open-source flight sim; contact via repo)"
DEFAULT_REPO = "popicka70/iron-skies"
DEFAULT_FALLBACK_TAG = "v1.3.2"
RECEIPT_FILENAME = ".iron-skies-install.json"
CHUNK_SIZE = 1024 * 1024  # 1 MiB
APP_TAG_RE = re.compile(r"^v\d+\.\d+(\.\d+)?([-+][0-9A-Za-z.-]+)?$")
SAFETY_DISK_HEADROOM_BYTES = 512 * 1024 * 1024

class AuthRequiredError(RuntimeError):
    """Raised when GitHub returns 401/403/404 and no working credentials are available."""


class InsufficientDiskSpaceError(RuntimeError):
    """Raised when the target filesystem lacks space for the requested edition."""


@dataclass(frozen=True)
class ReleaseInfo:
    repo: str
    tag: str
    version: str
    platform_key: str
    archive_name: str
    archive_url: str
    archive_api_url: str | None
    archive_size: int
    archive_sha256: str | None
    manifest_url: str | None
    manifest_api_url: str | None
    local_source_dir: Path | None = None


def fmt_bytes(n: int) -> str:
    n = max(0, int(n))
    if n >= 1024**3:
        return f"{n / 1024**3:.2f} GiB"
    if n >= 1024**2:
        return f"{n / 1024**2:.1f} MiB"
    if n >= 1024:
        return f"{n / 1024:.1f} KiB"
    return f"{n} B"


def fmt_duration(seconds: float | None) -> str:
    if seconds is None or seconds < 0:
        return ""
    total = int(seconds + 0.999)
    if total < 60:
        return f"{total}s"
    if total < 3600:
        return f"{total // 60}m {total % 60:02d}s"
    return f"{total // 3600}h {(total % 3600) // 60:02d}m"


def is_app_release_tag(tag: str | None) -> bool:
    return bool(tag and APP_TAG_RE.match(tag.strip()))


def parse_sha256sums(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            continue
        digest = parts[0].strip().lower()
        name = parts[1].strip().lstrip("*")
        if len(digest) == 64 and name:
            out[name] = digest
    return out


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(CHUNK_SIZE)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


class _CrossHostSafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Strip Authorization and Accept headers when redirecting to a different host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new_req = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new_req is None:
            return None
        old_host = urllib.parse.urlparse(req.full_url).netloc.lower()
        new_host = urllib.parse.urlparse(new_req.full_url).netloc.lower()
        if old_host != new_host:
            for hdr in list(new_req.headers.keys()):
                if hdr.lower() in ("authorization", "accept"):
                    del new_req.headers[hdr]
            for hdr in list(new_req.unredirected_hdrs.keys()):
                if hdr.lower() in ("authorization", "accept"):
                    del new_req.unredirected_hdrs[hdr]
        return new_req


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_HTTP_OPENER = urllib.request.build_opener(_CrossHostSafeRedirectHandler)
_NO_REDIRECT_OPENER = urllib.request.build_opener(_NoRedirectHandler)


def http_get_text(url: str, token: str | None = None, accept: str | None = None, timeout: int = 30) -> str | None:
    headers = {"User-Agent": USER_AGENT}
    if token:
        headers["Authorization"] = f"Bearer {token.strip()}"
    if accept:
        headers["Accept"] = accept
    req = urllib.request.Request(url, headers=headers)
    try:
        with _HTTP_OPENER.open(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as err:
        if err.code in (401, 403, 404):
            return None
        raise


def http_resolve_redirect(url: str, timeout: int = 20) -> str | None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with _NO_REDIRECT_OPENER.open(req, timeout=timeout) as resp:
            return resp.geturl()
    except urllib.error.HTTPError as err:
        if err.code in (301, 302, 303, 307, 308):
            loc = err.headers.get("Location")
            return urllib.parse.urljoin(url, loc) if loc else None
        if err.code in (401, 403, 404):
            return None
        raise


def run_gh_command(args: list[str]) -> tuple[bool, str]:
    if shutil.which("gh") is None:
        return False, ""
    res = subprocess.run(["gh", *args], text=True, capture_output=True, check=False)
    return res.returncode == 0, res.stdout


def download_via_gh(repo: str, tag: str, asset_name: str, dest: Path) -> bool:
    if shutil.which("gh") is None:
        return False
    tmp_dir = dest.parent / f".gh-{os.getpid()}-{asset_name}"
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir, ignore_errors=True)
    tmp_dir.mkdir(parents=True, exist_ok=True)
    try:
        ok, _ = run_gh_command([
            "release", "download", tag,
            "--repo", repo,
            "--pattern", asset_name,
            "--dir", str(tmp_dir),
            "--clobber",
        ])
        downloaded = tmp_dir / asset_name
        if ok and downloaded.is_file():
            os.replace(downloaded, dest)
            return True
        return False
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def download_file_resumable(
    url: str,
    dest: Path,
    expected_size: int = 0,
    token: str | None = None,
    api_asset_url: str | None = None,
    repo: str | None = None,
    tag: str | None = None,
    asset_name: str | None = None,
    on_progress=None,
    check_cancelled=None,
    max_attempts: int = 4,
) -> bool:
    dest.parent.mkdir(parents=True, exist_ok=True)
    use_api = bool(token and api_asset_url)
    primary_url = api_asset_url if use_api else url
    primary_accept = "application/octet-stream" if use_api else None

    if _download_http_retries(
        primary_url, dest, expected_size, token, primary_accept, on_progress, check_cancelled, max_attempts
    ):
        return True

    if not use_api and token and api_asset_url:
        if _download_http_retries(
            api_asset_url, dest, expected_size, token, "application/octet-stream", on_progress, check_cancelled, max_attempts
        ):
            return True

    if repo and tag and asset_name:
        if download_via_gh(repo, tag, asset_name, dest):
            size = dest.stat().st_size
            if on_progress:
                on_progress(size, expected_size or size, 0.0, 0.0)
            return True

    return False


def _download_http_retries(
    url: str,
    dest: Path,
    expected_size: int,
    token: str | None,
    accept: str | None,
    on_progress,
    check_cancelled,
    max_attempts: int,
) -> bool:
    last_err: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        if check_cancelled and check_cancelled():
            raise UserCancelledError("Cancelled by user.")

        existing = dest.stat().st_size if dest.is_file() else 0
        if expected_size > 0 and existing > expected_size:
            dest.unlink()
            existing = 0
        if expected_size > 0 and existing == expected_size:
            if on_progress:
                on_progress(existing, expected_size, 0.0, 0.0)
            return True

        headers = {"User-Agent": USER_AGENT}
        if token:
            headers["Authorization"] = f"Bearer {token.strip()}"
        if accept:
            headers["Accept"] = accept
        # Avoid sending Range on api.github.com asset endpoint (sent after redirect or on direct download).
        parsed = urllib.parse.urlparse(url)
        is_gh_api_asset = parsed.netloc.lower() == "api.github.com" and "/releases/assets/" in parsed.path
        if existing > 0 and not is_gh_api_asset:
            headers["Range"] = f"bytes={existing}-"

        req = urllib.request.Request(url, headers=headers)
        try:
            with _HTTP_OPENER.open(req, timeout=120) as resp:
                status = getattr(resp, "status", 200)
                resuming = existing > 0 and status == 206
                content_len_hdr = resp.headers.get("Content-Length")
                content_len = int(content_len_hdr) if (content_len_hdr and content_len_hdr.isdigit()) else 0
                total = expected_size if expected_size > 0 else (existing + content_len if resuming else content_len)
                mode = "ab" if resuming else "wb"
                done = existing if resuming else 0
                session_bytes = 0
                t0 = time.monotonic()
                last_rep = t0
                smooth_bps = 0.0

                with dest.open(mode) as out:
                    while True:
                        if check_cancelled and check_cancelled():
                            raise UserCancelledError("Cancelled by user.")
                        chunk = resp.read(CHUNK_SIZE)
                        if not chunk:
                            break
                        out.write(chunk)
                        done += len(chunk)
                        session_bytes += len(chunk)
                        now = time.monotonic()
                        if on_progress and (now - last_rep >= 0.15 or (total and done >= total)):
                            elapsed = max(0.001, now - t0)
                            inst_bps = session_bytes / elapsed
                            smooth_bps = inst_bps if smooth_bps <= 0 else (smooth_bps * 0.7 + inst_bps * 0.3)
                            eta = ((total - done) / smooth_bps) if (total > done and smooth_bps > 1024) else None
                            on_progress(done, total, smooth_bps, eta)
                            last_rep = now
                if on_progress:
                    on_progress(done, total or done, smooth_bps, 0.0)
                return True
        except urllib.error.HTTPError as err:
            if err.code in (401, 403, 404):
                return False
            if err.code == 416:
                dest.unlink(missing_ok=True)
                continue
            if err.code in (408, 429) or err.code >= 500:
                last_err = err
                time.sleep(min(20, attempt * 3))
                continue
            raise
        except (urllib.error.URLError, http.client.HTTPException, OSError) as err:
            last_err = err
            if attempt == max_attempts:
                break
            time.sleep(min(20, attempt * 3))

    if last_err is not None:
        raise RuntimeError(f"Download failed after {max_attempts} attempts: {last_err}") from last_err
    return False


def platform_for_edition(edition: str) -> str:
    return "server-linux-x86_64" if edition == "server" else "linux-x86_64"


def matches_platform_archive(name: str, platform_key: str) -> bool:
    prefix = "iron-skies-"
    suffix = f"-{platform_key}.tar.gz"
    if not (name.startswith(prefix) and name.endswith(suffix)):
        return False
    if platform_key == "linux-x86_64" and name.endswith("-server-linux-x86_64.tar.gz"):
        return False
    return True


def extract_version_from_archive(name: str, platform_key: str) -> str | None:
    if not matches_platform_archive(name, platform_key):
        return None
    prefix = "iron-skies-"
    suffix = f"-{platform_key}.tar.gz"
    ver = name[len(prefix):-len(suffix)]
    return ver or None


def resolve_release(
    repo: str,
    edition: str,
    explicit_tag: str | None = None,
    source_dir: Path | None = None,
    token: str | None = None,
) -> ReleaseInfo:
    plat = platform_for_edition(edition)
    suffix = f"-{plat}.tar.gz"

    if source_dir is not None:
        src = source_dir.resolve()
        if not src.is_dir():
            raise FileNotFoundError(f"Release source directory not found: {src}")
        matches = sorted(
            (p for p in src.glob(f"iron-skies-*{suffix}") if matches_platform_archive(p.name, plat)),
            reverse=True,
        )
        if not matches:
            raise FileNotFoundError(f"No archive matching iron-skies-*{suffix} in {src}")
        archive = matches[0]
        ver = extract_version_from_archive(archive.name, plat) or "1.0.0"
        tag = explicit_tag or f"v{ver}"
        sums = parse_sha256sums((src / "SHA256SUMS").read_text("utf-8")) if (src / "SHA256SUMS").is_file() else {}
        manifest_path = src / "world-packs.json"
        return ReleaseInfo(
            repo=repo,
            tag=tag,
            version=ver,
            platform_key=plat,
            archive_name=archive.name,
            archive_url=archive.as_uri(),
            archive_api_url=None,
            archive_size=archive.stat().st_size,
            archive_sha256=sums.get(archive.name),
            manifest_url=manifest_path.as_uri() if manifest_path.is_file() else None,
            manifest_api_url=None,
            local_source_dir=src,
        )

    # 1. Authenticated GitHub API if token provided.
    if token:
        info = _resolve_via_github_api(repo, plat, explicit_tag, token)
        if info is not None:
            return _enrich_sums(info, token)

    # 2. Public zero-auth redirect check (consumes zero GitHub API quota).
    tag = explicit_tag
    if tag is None:
        loc = http_resolve_redirect(f"https://github.com/{repo}/releases/latest")
        if loc and "/releases/tag/" in loc:
            cand = urllib.parse.unquote(loc.rsplit("/releases/tag/", 1)[1].strip("/"))
            if is_app_release_tag(cand):
                tag = cand

    if tag:
        sums_text = http_get_text(f"https://github.com/{repo}/releases/download/{tag}/SHA256SUMS")
        if sums_text:
            sums = parse_sha256sums(sums_text)
            asset_name = next((k for k in sums if matches_platform_archive(k, plat)), None)
            ver = tag.lstrip("vV")
            if asset_name:
                ver = extract_version_from_archive(asset_name, plat) or ver
            else:
                asset_name = f"iron-skies-{ver}-{plat}.tar.gz"
            return ReleaseInfo(
                repo=repo,
                tag=tag,
                version=ver,
                platform_key=plat,
                archive_name=asset_name,
                archive_url=f"https://github.com/{repo}/releases/download/{tag}/{asset_name}",
                archive_api_url=None,
                archive_size=0,
                archive_sha256=sums.get(asset_name),
                manifest_url=f"https://github.com/{repo}/releases/download/{tag}/world-packs.json",
                manifest_api_url=None,
            )

    # 3. Public GitHub API (handles case where latest release is world-pck-*).
    if not token:
        info = _resolve_via_github_api(repo, plat, explicit_tag, None)
        if info is not None:
            return _enrich_sums(info, None)

    # 4. `gh` CLI fallback (seamless for private repositories when `gh auth login` is active).
    gh_info = _resolve_via_gh_cli(repo, plat, explicit_tag)
    if gh_info is not None:
        return _enrich_sums(gh_info, token)

    raise AuthRequiredError(
        f"Could not access releases for '{repo}'. If this repository is private, "
        "provide a GitHub personal access token (read-only Contents permission) or run `gh auth login`."
    )


def _resolve_via_github_api(repo: str, plat: str, explicit_tag: str | None, token: str | None) -> ReleaseInfo | None:
    suffix = f"-{plat}.tar.gz"
    if explicit_tag:
        raw = http_get_text(
            f"https://api.github.com/repos/{repo}/releases/tags/{explicit_tag}",
            token=token,
            accept="application/vnd.github+json",
        )
        if not raw:
            return None
        return _release_from_api_obj(repo, plat, suffix, json.loads(raw))

    raw = http_get_text(
        f"https://api.github.com/repos/{repo}/releases?per_page=20",
        token=token,
        accept="application/vnd.github+json",
    )
    if not raw:
        return None
    for rel in json.loads(raw):
        if rel.get("draft") or rel.get("prerelease"):
            continue
        if not is_app_release_tag(rel.get("tag_name")):
            continue
        info = _release_from_api_obj(repo, plat, suffix, rel)
        if info is not None:
            return info
    return None


def _release_from_api_obj(repo: str, plat: str, suffix: str, rel: dict[str, Any]) -> ReleaseInfo | None:
    tag = rel.get("tag_name") or ""
    assets = {a["name"]: a for a in rel.get("assets", []) if "name" in a}
    archive = next((a for name, a in assets.items() if matches_platform_archive(name, plat)), None)
    if archive is None:
        return None
    ver = extract_version_from_archive(archive["name"], plat) or tag.lstrip("vV")
    manifest_asset = assets.get("world-packs.json")
    return ReleaseInfo(
        repo=repo,
        tag=tag,
        version=ver,
        platform_key=plat,
        archive_name=archive["name"],
        archive_url=archive.get("browser_download_url", ""),
        archive_api_url=archive.get("url"),
        archive_size=int(archive.get("size", 0)),
        archive_sha256=None,
        manifest_url=manifest_asset.get("browser_download_url") if manifest_asset else None,
        manifest_api_url=manifest_asset.get("url") if manifest_asset else None,
    )


def _resolve_via_gh_cli(repo: str, plat: str, explicit_tag: str | None) -> ReleaseInfo | None:
    tag = explicit_tag
    if tag is None:
        ok, out = run_gh_command(["release", "list", "--repo", repo, "--limit", "20", "--json", "tagName,isDraft,isPrerelease"])
        if not ok or not out.strip():
            return None
        for item in json.loads(out):
            if item.get("isDraft") or item.get("isPrerelease"):
                continue
            cand = item.get("tagName")
            if is_app_release_tag(cand):
                tag = cand
                break
    if not tag:
        return None

    ok, out = run_gh_command(["release", "view", tag, "--repo", repo, "--json", "tagName,assets"])
    if not ok or not out.strip():
        return None
    data = json.loads(out)
    suffix = f"-{plat}.tar.gz"
    assets = {a["name"]: a for a in data.get("assets", []) if "name" in a}
    archive = next((a for name, a in assets.items() if matches_platform_archive(name, plat)), None)
    if archive is None:
        return None
    ver = extract_version_from_archive(archive["name"], plat) or tag.lstrip("vV")
    manifest_asset = assets.get("world-packs.json")
    return ReleaseInfo(
        repo=repo,
        tag=tag,
        version=ver,
        platform_key=plat,
        archive_name=archive["name"],
        archive_url=archive.get("url", f"https://github.com/{repo}/releases/download/{tag}/{archive['name']}"),
        archive_api_url=archive.get("apiUrl"),
        archive_size=int(archive.get("size", 0)),
        archive_sha256=None,
        manifest_url=manifest_asset.get("url") if manifest_asset else None,
        manifest_api_url=manifest_asset.get("apiUrl") if manifest_asset else None,
    )


def _enrich_sums(info: ReleaseInfo, token: str | None) -> ReleaseInfo:
    if info.archive_sha256:
        return info
    sums_text = None
    if token:
        raw = http_get_text(
            f"https://api.github.com/repos/{info.repo}/releases/tags/{info.tag}",
            token=token,
            accept="application/vnd.github+json",
        )
        if raw:
            assets = {a["name"]: a for a in json.loads(raw).get("assets", []) if "name" in a}
            if "SHA256SUMS" in assets and assets["SHA256SUMS"].get("url"):
                sums_text = http_get_text(assets["SHA256SUMS"]["url"], token=token, accept="application/octet-stream")
    if sums_text is None:
        sums_text = http_get_text(f"https://github.com/{info.repo}/releases/download/{info.tag}/SHA256SUMS")
    if sums_text is None:
        with tempfile.TemporaryDirectory(prefix="iron-skies-sums-") as td:
            dest = Path(td) / "SHA256SUMS"
            if download_via_gh(info.repo, info.tag, "SHA256SUMS", dest):
                sums_text = dest.read_text("utf-8", errors="replace")
    if not sums_text:
        return info
    sums = parse_sha256sums(sums_text)
    return ReleaseInfo(
        repo=info.repo,
        tag=info.tag,
        version=info.version,
        platform_key=info.platform_key,
        archive_name=info.archive_name,
        archive_url=info.archive_url,
        archive_api_url=info.archive_api_url,
        archive_size=info.archive_size,
        archive_sha256=sums.get(info.archive_name),
        manifest_url=info.manifest_url,
        manifest_api_url=info.manifest_api_url,
        local_source_dir=info.local_source_dir,
    )


def load_world_manifest(
    release: ReleaseInfo | None,
    world_source_dir: Path | None,
    installed_fallback: Path | None,
    token: str | None,
) -> dict[str, Any] | None:
    if world_source_dir and (world_source_dir / "world-packs.json").is_file():
        return json.loads((world_source_dir / "world-packs.json").read_text("utf-8"))
    if release and release.local_source_dir and (release.local_source_dir / "world-packs.json").is_file():
        return json.loads((release.local_source_dir / "world-packs.json").read_text("utf-8"))
    raw = None
    if release:
        if token and release.manifest_api_url:
            raw = http_get_text(release.manifest_api_url, token=token, accept="application/octet-stream")
        if raw is None and release.manifest_url:
            raw = http_get_text(release.manifest_url)
        if raw is None:
            with tempfile.TemporaryDirectory(prefix="iron-skies-man-") as td:
                dest = Path(td) / "world-packs.json"
                if download_via_gh(release.repo, release.tag, "world-packs.json", dest):
                    raw = dest.read_text("utf-8")
    if raw:
        return json.loads(raw)
    if installed_fallback and installed_fallback.is_file():
        return json.loads(installed_fallback.read_text("utf-8"))
    return None


def select_packs_for_edition(manifest: dict[str, Any] | None, edition: str) -> list[dict[str, Any]]:
    if not manifest or edition == "starter":
        return []
    profile_key = "server" if edition == "server" else "full"
    profiles = manifest.get("profiles", {})
    if profile_key not in profiles:
        return []
    roles = set(profiles[profile_key].get("roles", []))
    return [p for p in manifest.get("packs", []) if p.get("role") in roles]


