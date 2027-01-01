#!/usr/bin/env bash
# Download and verify modular Iron Skies world .pck packs into ./packs/ (ADR-0028).
#
# Usage:
#   ./install-world-packs.sh                     # auto-selects 'server' for server package, 'full' for client
#   ./install-world-packs.sh --profile full      # full Europe, North Africa & Solomon Islands desktop world
#   ./install-world-packs.sh --profile server    # simulation/collision packs for dedicated server
#   ./install-world-packs.sh --group <name>      # select specific pack group(s) (repeatable)
#   ./install-world-packs.sh --unpack-to <dir>   # fetch, verify, and unpack selected packs into <dir> (e.g. game/)
#   ./install-world-packs.sh --list              # list packs and sizes
#   ./install-world-packs.sh --verify            # verify SHA-256 of already-installed packs
#   ./install-world-packs.sh --source-dir <dir>  # install from local downloaded pack directory
set -euo pipefail

if command -v readlink >/dev/null 2>&1; then
  script="$(readlink -f -- "$0" 2>/dev/null || printf '%s' "$0")"
else
  script="$0"
fi
dir="$(CDPATH= cd -- "$(dirname -- "$script")" && pwd)"

if ! command -v python3 >/dev/null 2>&1; then
  echo "error: python3 is required to run install-world-packs.sh" >&2
  exit 1
fi

default_profile="full"
if [ -f "$dir/iron-skies-server.x86_64" ] && [ ! -f "$dir/iron-skies.x86_64" ]; then
  default_profile="server"
fi

exec python3 - "$dir" "$default_profile" "$@" <<'PY'
import argparse
import gzip
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

USER_AGENT = "IronSkies-PackInstaller/1.0 (open-source flight sim; contact via repo)"
CHUNK_SIZE = 4 * 1024 * 1024
PCK_MAGIC = b"GDPC"
PCK_VERSION = 4
PCK_FLAGS_REL_FILEBASE = 0x2


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(CHUNK_SIZE)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def fmt_gib(n: int) -> str:
    if n >= 1024**3:
        return f"{n / 1024**3:.2f} GiB"
    return f"{n / 1024**2:.1f} MiB"


def download_https(url: str, dest: Path, expected_size: int) -> bool:
    existing = dest.stat().st_size if dest.is_file() else 0
    if existing > expected_size:
        dest.unlink()
        existing = 0
    if existing == expected_size and expected_size > 0:
        return True

    headers = {"User-Agent": USER_AGENT}
    if existing > 0:
        headers["Range"] = f"bytes={existing}-"

    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            status = getattr(resp, "status", 200)
            mode = "ab" if (existing > 0 and status == 206) else "wb"
            done = existing if mode == "ab" else 0
            with dest.open(mode) as out:
                while True:
                    chunk = resp.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    out.write(chunk)
                    done += len(chunk)
                    pct = (done * 100.0 / expected_size) if expected_size else 100.0
                    print(f"\r    downloading {fmt_gib(done)} / {fmt_gib(expected_size)} ({pct:5.1f}%)", end="", flush=True)
            print()
            return True
    except urllib.error.HTTPError as err:
        if err.code in (401, 403, 404):
            return False
        raise


def download_gh(repo: str, tag: str, asset: str, dest: Path) -> bool:
    if shutil.which("gh") is None:
        return False
    tmp_dir = dest.parent / f".gh-{asset}"
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)
    tmp_dir.mkdir(parents=True, exist_ok=True)
    try:
        cmd = [
            "gh", "release", "download", tag,
            "--repo", repo,
            "--pattern", asset,
            "--dir", str(tmp_dir),
            "--clobber",
        ]
        res = subprocess.run(cmd, check=False)
        downloaded = tmp_dir / asset
        if res.returncode == 0 and downloaded.is_file():
            shutil.move(str(downloaded), str(dest))
            return True
        return False
    finally:
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)


def install_pack(pack: dict, repo: str, packs_dir: Path, source_dir: Path | None, force: bool) -> None:
    pck_path = packs_dir / pack["pckFile"]
    if not force and pck_path.is_file() and pck_path.stat().st_size == pack["pckBytes"]:
        if sha256_file(pck_path) == pack["pckSha256"]:
            print(f"  OK (already installed): {pack['pckFile']} ({fmt_gib(pack['pckBytes'])})")
            return

    compression = pack.get("compression", "none")
    asset = pack["asset"]
    part_path = packs_dir / f".{asset}.part"

    if source_dir is not None:
        src_asset = source_dir / asset
        src_pck = source_dir / pack["pckFile"]
        if src_asset.is_file():
            shutil.copyfile(src_asset, part_path)
        elif src_pck.is_file():
            shutil.copyfile(src_pck, part_path)
            compression = "none"
            pack = dict(pack, downloadBytes=pack["pckBytes"], downloadSha256=pack["pckSha256"])
        else:
            raise FileNotFoundError(f"Pack asset not found in {source_dir}: {asset}")
    else:
        ok = False
        if not (part_path.is_file() and part_path.stat().st_size == pack["downloadBytes"] and sha256_file(part_path) == pack["downloadSha256"]):
            ok = download_https(pack["url"], part_path, pack["downloadBytes"])
            if not ok:
                print("    direct HTTPS unavailable (private release?); trying `gh release download`...")
                ok = download_gh(repo, pack["tag"], asset, part_path)
            if not ok:
                raise RuntimeError(
                    f"Failed to download {asset} from {pack['url']}. "
                    "If the repository is private, run `gh auth login` and retry."
                )

    got_dl_sha = sha256_file(part_path)
    if got_dl_sha != pack["downloadSha256"]:
        part_path.unlink(missing_ok=True)
        raise RuntimeError(f"SHA-256 mismatch for {asset}: expected {pack['downloadSha256']}, got {got_dl_sha}")

    tmp_pck = packs_dir / f".{pack['pckFile']}.tmp"
    try:
        if compression == "gzip":
            print(f"    decompressing {asset} -> {pack['pckFile']}...", flush=True)
            h = hashlib.sha256()
            with gzip.open(part_path, "rb") as src, tmp_pck.open("wb") as dst:
                while True:
                    chunk = src.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    dst.write(chunk)
                    h.update(chunk)
            part_path.unlink(missing_ok=True)
            got_pck_sha = h.hexdigest()
        elif compression == "none":
            os.replace(part_path, tmp_pck)
            got_pck_sha = got_dl_sha
        else:
            raise RuntimeError(f"Unsupported compression: {compression}")

        if got_pck_sha != pack["pckSha256"]:
            raise RuntimeError(f"Unpacked SHA-256 mismatch for {pack['pckFile']}: expected {pack['pckSha256']}, got {got_pck_sha}")
        os.replace(tmp_pck, pck_path)
        print(f"  INSTALLED: {pack['pckFile']} ({fmt_gib(pack['pckBytes'])})")
    finally:
        tmp_pck.unlink(missing_ok=True)


def _safe_unpack_dest(unpack_root: Path, rel_path: str) -> Path:
    cleaned = rel_path[6:] if rel_path.startswith("res://") else rel_path
    if not cleaned or "\x00" in cleaned or "\\" in cleaned or cleaned.startswith("/"):
        raise ValueError(f"Unsafe PCK entry path: {rel_path!r}")
    parts = cleaned.split("/")
    if ":" in parts[0]:
        raise ValueError(f"Unsafe drive-qualified PCK entry path: {rel_path!r}")
    for part in parts:
        if part in ("", ".", ".."):
            raise ValueError(f"Path traversal in PCK entry path: {rel_path!r}")

    root = unpack_root.resolve()
    cur = root
    for part in parts[:-1]:
        cur = cur / part
        if cur.is_symlink() and not cur.resolve().is_relative_to(root):
            raise ValueError(f"Symlink escape while unpacking PCK entry: {rel_path!r}")
    dest = root.joinpath(*parts)
    if dest.is_symlink():
        raise ValueError(f"Refusing to overwrite symlink while unpacking PCK entry: {rel_path!r}")
    if not dest.resolve(strict=False).is_relative_to(root):
        raise ValueError(f"PCK entry escapes target directory: {rel_path!r}")
    return dest


def unpack_pck_v4(pck_path: Path, unpack_root: Path) -> int:
    """Verify and unpack a Godot PCK v4 archive into ``unpack_root`` with traversal guards."""
    file_size = pck_path.stat().st_size
    with pck_path.open("rb") as f:
        hdr = f.read(40)
        if len(hdr) < 40:
            raise ValueError(f"Truncated PCK header in {pck_path.name}")
        magic, ver, _maj, _min, _patch, flags, file_base, dir_base = struct.unpack(
            "<4sIIIIIQQ", hdr
        )
        if magic != PCK_MAGIC or ver != PCK_VERSION:
            raise ValueError(f"Unsupported PCK header in {pck_path.name}: magic={magic!r} ver={ver}")
        if dir_base >= file_size:
            raise ValueError(f"Invalid PCK directory offset {dir_base} in {pck_path.name}")

        f.seek(dir_base)
        count_raw = f.read(4)
        if len(count_raw) < 4:
            raise ValueError(f"Truncated PCK directory count in {pck_path.name}")
        count = struct.unpack("<I", count_raw)[0]
        entries: list[tuple[str, int, int, bytes]] = []
        for _ in range(count):
            plen = struct.unpack("<I", f.read(4))[0]
            raw_path = f.read(plen)
            rel_path = raw_path.rstrip(b"\x00").decode("utf-8")
            ofs, size = struct.unpack("<QQ", f.read(16))
            md5_bytes = f.read(16)
            _eflags = struct.unpack("<I", f.read(4))[0]
            abs_ofs = (file_base + ofs) if (flags & PCK_FLAGS_REL_FILEBASE) else ofs
            if abs_ofs < 0 or size < 0 or abs_ofs + size > file_size:
                raise ValueError(f"Out-of-bounds PCK entry {rel_path!r} in {pck_path.name}")
            entries.append((rel_path, abs_ofs, size, md5_bytes))

        unpack_root.mkdir(parents=True, exist_ok=True)
        for rel_path, abs_ofs, size, expected_md5 in entries:
            dest = _safe_unpack_dest(unpack_root, rel_path)
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp_dest = dest.parent / f".{dest.name}.pck-tmp"
            md5 = hashlib.md5()
            f.seek(abs_ofs)
            remaining = size
            try:
                with tmp_dest.open("wb") as out:
                    while remaining > 0:
                        chunk = f.read(min(CHUNK_SIZE, remaining))
                        if not chunk:
                            raise ValueError(f"Unexpected EOF reading {rel_path!r} from {pck_path.name}")
                        out.write(chunk)
                        md5.update(chunk)
                        remaining -= len(chunk)
                if expected_md5 != (b"\x00" * 16) and md5.digest() != expected_md5:
                    raise RuntimeError(f"MD5 mismatch unpacking {rel_path!r} from {pck_path.name}")
                os.replace(tmp_dest, dest)
            finally:
                tmp_dest.unlink(missing_ok=True)

    return len(entries)


def main() -> int:
    base_dir = Path(sys.argv[1])
    default_profile = sys.argv[2]
    parser = argparse.ArgumentParser(prog="install-world-packs.sh")
    parser.add_argument("--manifest", type=Path, default=base_dir / "world-packs.json")
    parser.add_argument("--packs-dir", type=Path, default=None)
    parser.add_argument("--profile", default=None)
    parser.add_argument("--group", action="append", default=[], dest="groups")
    parser.add_argument("--unpack-to", type=Path, default=None)
    parser.add_argument("--source-dir", type=Path, default=None)
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(sys.argv[3:])

    if not args.manifest.is_file():
        print(f"error: manifest not found: {args.manifest}", file=sys.stderr)
        return 1

    if args.verify and args.unpack_to is not None:
        print("error: --verify checks installed .pck files in --packs-dir and cannot be combined with --unpack-to", file=sys.stderr)
        return 2

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    all_packs = manifest.get("packs", [])
    profiles = manifest.get("profiles", {})

    requested_groups: list[str] = []
    for raw in args.groups:
        for item in raw.split(","):
            name = item.strip()
            if name:
                requested_groups.append(name)

    available_groups = sorted({p["group"] for p in all_packs if "group" in p})
    if requested_groups:
        unknown = sorted(set(requested_groups) - set(available_groups))
        if unknown:
            print(
                f"error: unknown group(s) '{', '.join(unknown)}' (available: {', '.join(available_groups)})",
                file=sys.stderr,
            )
            return 2

    selected = list(all_packs)
    profile_label = args.profile
    if args.profile is not None or not requested_groups:
        profile_name = args.profile if args.profile is not None else default_profile
        if profile_name not in profiles:
            print(f"error: unknown profile '{profile_name}' (available: {', '.join(profiles)})", file=sys.stderr)
            return 2
        roles = set(profiles[profile_name]["roles"])
        selected = [p for p in selected if p.get("role") in roles]
        profile_label = profile_name

    if requested_groups:
        group_set = set(requested_groups)
        selected = [p for p in selected if p.get("group") in group_set]

    selection_desc = (
        f"profile={profile_label}, groups={','.join(requested_groups)}"
        if (profile_label and requested_groups)
        else (f"groups={','.join(requested_groups)}" if requested_groups else f"profile={profile_label}")
    )

    if args.list:
        dl_total = sum(p["downloadBytes"] for p in selected)
        pck_total = sum(p["pckBytes"] for p in selected)
        print(f"Selection ({selection_desc}): {len(selected)} pack(s), download {fmt_gib(dl_total)}, installed {fmt_gib(pck_total)}")
        for p in selected:
            print(
                f"  {p['pckFile']:42s} group={p.get('group', ''):20s} role={p['role']:6s} "
                f"dl={fmt_gib(p['downloadBytes']):>9s} pck={fmt_gib(p['pckBytes']):>9s}"
            )
        return 0

    packs_dir = args.packs_dir if args.packs_dir is not None else (base_dir / "packs")

    if args.verify:
        bad = 0
        for p in selected:
            path = packs_dir / p["pckFile"]
            if not path.is_file():
                print(f"  MISSING: {p['pckFile']}")
                bad += 1
            elif path.stat().st_size != p["pckBytes"] or sha256_file(path) != p["pckSha256"]:
                print(f"  CORRUPT: {p['pckFile']}")
                bad += 1
            else:
                print(f"  OK: {p['pckFile']}")
        print(f"Verified {len(selected) - bad}/{len(selected)} pack(s).")
        return 1 if bad else 0

    repo = manifest.get("release", {}).get("repo", "popicka70/iron-skies")
    dl_total = sum(p["downloadBytes"] for p in selected)
    pck_total = sum(p["pckBytes"] for p in selected)

    tmp_ctx = None
    if args.unpack_to is not None and args.packs_dir is None:
        tmp_ctx = tempfile.TemporaryDirectory(prefix="iron-skies-pck-")
        active_packs_dir = Path(tmp_ctx.name)
    else:
        active_packs_dir = packs_dir
        active_packs_dir.mkdir(parents=True, exist_ok=True)

    try:
        dest_desc = f"unpack -> {args.unpack_to}" if args.unpack_to is not None else f"-> {active_packs_dir}"
        print(
            f"Installing Iron Skies world packs ({selection_desc}, {len(selected)} pack(s), "
            f"download {fmt_gib(dl_total)}, disk {fmt_gib(pck_total)}) {dest_desc}"
        )

        unpacked_files = 0
        for idx, pack in enumerate(selected, 1):
            print(f"[{idx}/{len(selected)}] {pack['id']}")
            install_pack(pack, repo, active_packs_dir, args.source_dir, args.force)
            if args.unpack_to is not None:
                pck_path = active_packs_dir / pack["pckFile"]
                n_files = unpack_pck_v4(pck_path, args.unpack_to)
                unpacked_files += n_files
                print(f"  UNPACKED: {pack['pckFile']} ({n_files:,} file(s) -> {args.unpack_to})")
    finally:
        if tmp_ctx is not None:
            tmp_ctx.cleanup()

    if args.unpack_to is not None:
        print(f"All selected world packs verified and unpacked ({unpacked_files:,} file(s) -> {args.unpack_to}).")
    else:
        print("All world packs installed and verified. Launch Iron Skies normally to fly across Europe, North Africa & Solomon Islands.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
PY
