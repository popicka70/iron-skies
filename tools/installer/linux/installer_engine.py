"""Automated, user-friendly Linux installer, pack manager, and uninstaller for Iron Skies.

Pure Python 3 standard-library engine designed to run either directly from the
repository checkout or bundled into a single standalone `iron-skies-setup-linux.sh`
release script via `tools/build_installers.sh`.
"""

from __future__ import annotations

import argparse
import base64
import datetime
import gzip
import hashlib
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
import tarfile
from pathlib import Path
from typing import Any

try:
    from linux_ui import InstallerUI, ProgressReporter, UserCancelledError, select_ui
    from linux_network import (
        APP_TAG_RE,
        AuthRequiredError,
        CHUNK_SIZE,
        DEFAULT_FALLBACK_TAG,
        DEFAULT_REPO,
        InsufficientDiskSpaceError,
        RECEIPT_FILENAME,
        ReleaseInfo,
        SAFETY_DISK_HEADROOM_BYTES,
        USER_AGENT,
        download_file_resumable,
        download_via_gh,
        extract_version_from_archive,
        fmt_bytes,
        fmt_duration,
        http_get_text,
        is_app_release_tag,
        load_world_manifest,
        matches_platform_archive,
        parse_sha256sums,
        platform_for_edition,
        resolve_release,
        select_packs_for_edition,
        sha256_file,
    )
except ImportError:
    # When bundled into a single standalone script, sibling symbols are already in globals().
    pass

# Populated by tools/build_installers.sh when bundling the standalone release script.
EMBEDDED_ICON_SVG_B64 = ""


def extract_tar_safely(tar_path: Path, dest_dir: Path, on_progress=None, check_cancelled=None) -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_root = dest_dir.resolve()

    with tarfile.open(tar_path, "r:*") as tf:
        members = tf.getmembers()
        # Detect single common top-level wrapper folder (e.g. iron-skies-1.0.2-linux-x86_64/).
        top_names: set[str] = set()
        has_root_file = False
        for m in members:
            clean = m.name.lstrip("./")
            if not clean:
                continue
            parts = clean.split("/")
            if len(parts) == 1 and not m.isdir():
                has_root_file = True
                break
            top_names.add(parts[0])
        common_prefix = f"{next(iter(top_names))}/" if (not has_root_file and len(top_names) == 1) else None

        # Clear old data_IronSkies.Game_* runtime dir on updates without touching packs/.
        runtime_dirs: set[str] = set()
        for m in members:
            rel = m.name.lstrip("./")
            if common_prefix and rel.startswith(common_prefix):
                rel = rel[len(common_prefix):]
            if rel and rel.split("/")[0].startswith("data_IronSkies.Game_"):
                runtime_dirs.add(rel.split("/")[0])
        for rd in runtime_dirs:
            old_rd = dest_root / rd
            if old_rd.is_dir():
                shutil.rmtree(old_rd)

        total_bytes = sum(max(0, m.size) for m in members if m.isfile()) or 1
        done_bytes = 0

        for m in members:
            if check_cancelled and check_cancelled():
                raise UserCancelledError("Cancelled by user.")

            raw_name = m.name
            if raw_name.startswith("/") or ".." in Path(raw_name).parts:
                raise ValueError(f"Unsafe tar member path: {raw_name}")

            rel = raw_name.lstrip("./")
            if common_prefix:
                if rel == common_prefix.rstrip("/"):
                    continue
                if rel.startswith(common_prefix):
                    rel = rel[len(common_prefix):]
            if not rel:
                continue

            rel_path = Path(rel)
            if rel_path.is_absolute() or ".." in rel_path.parts:
                raise ValueError(f"Unsafe tar member relative path: {rel}")

            target = (dest_root / rel_path).resolve()
            try:
                target.relative_to(dest_root)
            except ValueError as exc:
                raise ValueError(f"Archive member escapes target dir: {raw_name}") from exc

            if m.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif m.isfile():
                target.parent.mkdir(parents=True, exist_ok=True)
                src_f = tf.extractfile(m)
                if src_f is None:
                    continue
                with src_f, target.open("wb") as dst_f:
                    while True:
                        buf = src_f.read(CHUNK_SIZE)
                        if not buf:
                            break
                        dst_f.write(buf)
                        done_bytes += len(buf)
                os.chmod(target, m.mode & 0o777)
                if on_progress:
                    on_progress(min(1.0, done_bytes / total_bytes), rel)
            elif m.issym() or m.islnk():
                link_target = (target.parent / m.linkname).resolve() if m.issym() else (dest_root / m.linkname).resolve()
                try:
                    link_target.relative_to(dest_root)
                except ValueError as exc:
                    raise ValueError(f"Unsafe archive link escaping target dir: {raw_name} -> {m.linkname}") from exc
                target.parent.mkdir(parents=True, exist_ok=True)
                target.unlink(missing_ok=True)
                if m.issym():
                    os.symlink(m.linkname, target)
                else:
                    os.link(link_target, target)
            else:
                raise ValueError(f"Unsupported special tar member: {raw_name}")

    # Guarantee launchers & binaries are executable.
    for exe_name in ("iron-skies.sh", "iron-skies.x86_64", "iron-skies-server.sh", "iron-skies-server.x86_64", "install-world-packs.sh"):
        p = dest_root / exe_name
        if p.is_file():
            p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def available_disk_bytes(target_dir: Path) -> int:
    cur = target_dir.resolve()
    while not cur.exists():
        if cur.parent == cur:
            break
        cur = cur.parent
    st = os.statvfs(cur)
    return st.f_bavail * st.f_frsize


def assess_disk_space(
    target_dir: Path,
    release: ReleaseInfo | None,
    manifest: dict[str, Any] | None,
    edition: str,
    include_base_app: bool,
    safety_headroom: int = SAFETY_DISK_HEADROOM_BYTES,
) -> tuple[bool, int, int, int]:
    """Returns (has_enough, available_bytes, required_bytes, download_bytes)."""
    avail = available_disk_bytes(target_dir)
    req = safety_headroom
    dl = 0

    if include_base_app:
        archive_sz = release.archive_size if (release and release.archive_size > 0) else (130_000_000 if edition == "server" else 1_220_000_000)
        dl += archive_sz
        req += archive_sz + max(archive_sz, archive_sz + 64 * 1024 * 1024)

    packs = select_packs_for_edition(manifest, edition)
    packs_dir = target_dir / "packs"
    max_temp = 0
    for p in packs:
        existing = packs_dir / p["pckFile"]
        if existing.is_file() and existing.stat().st_size == p["pckBytes"]:
            continue
        dl += int(p["downloadBytes"])
        req += int(p["pckBytes"])
        max_temp = max(max_temp, int(p["downloadBytes"]))
    req += max_temp

    return (avail >= req, avail, req, dl)


def get_xdg_data_home() -> Path:
    val = os.environ.get("XDG_DATA_HOME", "").strip()
    if val and os.path.isabs(val):
        return Path(val)
    return Path.home() / ".local" / "share"


def get_bin_dir() -> Path:
    override = os.environ.get("IRON_SKIES_BIN_DIR", "").strip()
    if override:
        return Path(override)
    return Path.home() / ".local" / "bin"


def get_desktop_dir() -> Path | None:
    override = os.environ.get("XDG_DESKTOP_DIR", "").strip()
    if override:
        return Path(override)
    user_dirs = Path.home() / ".config" / "user-dirs.dirs"
    if user_dirs.is_file():
        for line in user_dirs.read_text("utf-8", errors="replace").splitlines():
            line = line.strip()
            if line.startswith("XDG_DESKTOP_DIR="):
                val = line.split("=", 1)[1].strip().strip('"')
                val = val.replace("$HOME", str(Path.home()))
                return Path(val)
    default = Path.home() / "Desktop"
    return default if default.is_dir() else None


def get_user_data_dir() -> Path:
    return get_xdg_data_home() / "godot" / "app_userdata" / "Iron Skies"


def default_install_dir(edition: str) -> Path:
    if edition == "server":
        return get_xdg_data_home() / "iron-skies-server"
    return get_xdg_data_home() / "iron-skies"


def inspect_existing_install(target_dir: Path) -> dict[str, Any]:
    receipt_path = target_dir / RECEIPT_FILENAME
    receipt = None
    if receipt_path.is_file():
        try:
            receipt = json.loads(receipt_path.read_text("utf-8"))
        except Exception:
            receipt = None
    has_exe = (target_dir / "iron-skies.x86_64").is_file() or (target_dir / "iron-skies-server.x86_64").is_file()
    packs_dir = target_dir / "packs"
    pack_count = len(list(packs_dir.glob("*.pck"))) if packs_dir.is_dir() else 0
    return {
        "installed": bool(receipt or has_exe),
        "has_exe": has_exe,
        "pack_count": pack_count,
        "receipt": receipt,
        "version": receipt.get("version") if receipt else None,
        "edition": receipt.get("edition") if receipt else ("full" if pack_count > 0 else ("starter" if has_exe else None)),
    }


def _desktop_exec_quote(arg: str) -> str:
    escaped = arg.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("`", "\\`")
    return f'"{escaped}"'


def _install_icon(install_dir: Path, xdg_data: Path) -> Path | None:
    icons_dir = install_dir / "icons"
    icons_dir.mkdir(parents=True, exist_ok=True)
    svg_dest = icons_dir / "iron-skies.svg"

    if not svg_dest.is_file():
        # 1. Embedded icon payload (bundled standalone release script)
        if EMBEDDED_ICON_SVG_B64:
            svg_dest.write_bytes(base64.b64decode(EMBEDDED_ICON_SVG_B64))
        else:
            # 2. Checkout fallback
            repo_svg = Path(__file__).resolve().parents[3] / "game" / "assets" / "ui" / "icon" / "iron-skies.svg"
            if repo_svg.is_file():
                shutil.copyfile(repo_svg, svg_dest)

    if svg_dest.is_file():
        hicolor_svg = xdg_data / "icons" / "hicolor" / "scalable" / "apps" / "iron-skies.svg"
        hicolor_svg.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(svg_dest, hicolor_svg)

    # Also copy any bundled PNG icons into hicolor size dirs.
    for size in (48, 128, 256, 512):
        png_src = icons_dir / f"iron-skies-{size}.png"
        if png_src.is_file():
            dst = xdg_data / "icons" / "hicolor" / f"{size}x{size}" / "apps" / "iron-skies.png"
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(png_src, dst)

    return svg_dest if svg_dest.is_file() else None


def apply_linux_integration(
    install_dir: Path,
    edition: str,
    create_desktop_shortcut: bool,
    self_script: Path | None,
) -> None:
    xdg_data = get_xdg_data_home()
    bin_dir = get_bin_dir()
    bin_dir.mkdir(parents=True, exist_ok=True)

    # Copy the setup script into install_dir so Manage World Packs & Uninstall work offline.
    installed_setup = install_dir / "iron-skies-setup.sh"
    if self_script and self_script.is_file() and self_script.resolve() != installed_setup.resolve():
        shutil.copyfile(self_script, installed_setup)
        installed_setup.chmod(0o755)

    # Install ~/.local/bin command wrappers.
    if edition == "server":
        server_wrapper = bin_dir / "iron-skies-server"
        server_wrapper.write_text(
            f"#!/usr/bin/env sh\nexec {_desktop_exec_quote(str(install_dir / 'iron-skies-server.sh'))} \"$@\"\n",
            encoding="utf-8",
        )
        server_wrapper.chmod(0o755)
    else:
        game_wrapper = bin_dir / "iron-skies"
        game_wrapper.write_text(
            f"#!/usr/bin/env sh\nexec {_desktop_exec_quote(str(install_dir / 'iron-skies.sh'))} \"$@\"\n",
            encoding="utf-8",
        )
        game_wrapper.chmod(0o755)

    if installed_setup.is_file():
        setup_wrapper = bin_dir / "iron-skies-setup"
        setup_wrapper.write_text(
            f"#!/usr/bin/env sh\nexec {_desktop_exec_quote(str(installed_setup))} --dir {_desktop_exec_quote(str(install_dir))} \"$@\"\n",
            encoding="utf-8",
        )
        setup_wrapper.chmod(0o755)

    if edition == "server":
        return

    _install_icon(install_dir, xdg_data)

    apps_dir = xdg_data / "applications"
    apps_dir.mkdir(parents=True, exist_ok=True)

    game_desktop = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Version=1.0\n"
        "Name=Iron Skies\n"
        "GenericName=WW2 Combat Flight Simulator\n"
        "Comment=Fly 26 WW2 aircraft across Europe and North Africa\n"
        f"Exec={_desktop_exec_quote(str(install_dir / 'iron-skies.sh'))}\n"
        "Icon=iron-skies\n"
        "Terminal=false\n"
        "Categories=Game;Simulation;\n"
        "Keywords=flight;simulator;ww2;aircraft;aviation;\n"
        "StartupWMClass=Iron Skies\n"
    )
    (apps_dir / "iron-skies.desktop").write_text(game_desktop, encoding="utf-8")

    if installed_setup.is_file():
        setup_desktop = (
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Version=1.0\n"
            "Name=Iron Skies Setup & World Packs\n"
            "GenericName=Game Installer and Pack Manager\n"
            "Comment=Update Iron Skies, install Europe & North Africa world packs, or uninstall\n"
            f"Exec={_desktop_exec_quote(str(installed_setup))} --dir {_desktop_exec_quote(str(install_dir))}\n"
            "Icon=iron-skies\n"
            "Terminal=false\n"
            "Categories=Utility;\n"
            "StartupNotify=true\n"
        )
        (apps_dir / "iron-skies-setup.desktop").write_text(setup_desktop, encoding="utf-8")

    if create_desktop_shortcut:
        desktop_dir = get_desktop_dir()
        if desktop_dir and desktop_dir.is_dir():
            dt_file = desktop_dir / "iron-skies.desktop"
            dt_file.write_text(game_desktop, encoding="utf-8")
            dt_file.chmod(0o755)
            if shutil.which("gio"):
                subprocess.run(
                    ["gio", "set", str(dt_file), "metadata::trusted", "true"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )

    # Best-effort desktop/icon cache refresh.
    if shutil.which("update-desktop-database"):
        subprocess.run(["update-desktop-database", str(apps_dir)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    hicolor_dir = xdg_data / "icons" / "hicolor"
    if shutil.which("gtk-update-icon-cache") and (hicolor_dir / "index.theme").is_file():
        subprocess.run(["gtk-update-icon-cache", "-q", "-t", "-f", str(hicolor_dir)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)


def remove_linux_integration(install_dir: Path, remove_user_data: bool) -> None:
    xdg_data = get_xdg_data_home()
    bin_dir = get_bin_dir()

    for name in ("iron-skies.desktop", "iron-skies-setup.desktop"):
        (xdg_data / "applications" / name).unlink(missing_ok=True)

    desktop_dir = get_desktop_dir()
    if desktop_dir:
        (desktop_dir / "iron-skies.desktop").unlink(missing_ok=True)

    (xdg_data / "icons" / "hicolor" / "scalable" / "apps" / "iron-skies.svg").unlink(missing_ok=True)
    for size in (48, 128, 256, 512):
        (xdg_data / "icons" / "hicolor" / f"{size}x{size}" / "apps" / "iron-skies.png").unlink(missing_ok=True)

    for cmd in ("iron-skies", "iron-skies-setup", "iron-skies-server"):
        (bin_dir / cmd).unlink(missing_ok=True)

    if install_dir.exists():
        shutil.rmtree(install_dir)

    if remove_user_data:
        ud = get_user_data_dir()
        if ud.exists():
            shutil.rmtree(ud)


def install_world_packs(
    manifest: dict[str, Any],
    edition: str,
    packs_dir: Path,
    world_source_dir: Path | None,
    token: str | None,
    force: bool,
    reporter: ProgressReporter,
    overall_start: float,
    overall_span: float,
) -> tuple[int, int]:
    selected = select_packs_for_edition(manifest, edition)
    if not selected:
        return 0, 0

    packs_dir.mkdir(parents=True, exist_ok=True)
    world_repo = manifest.get("release", {}).get("repo", DEFAULT_REPO)

    # Pre-resolve API asset URLs per world tag when token is supplied.
    api_assets_by_tag: dict[str, dict[str, str]] = {}
    if token and world_source_dir is None:
        tags = {p.get("tag", "") for p in selected if p.get("tag")}
        for wtag in tags:
            raw = http_get_text(
                f"https://api.github.com/repos/{world_repo}/releases/tags/{wtag}",
                token=token,
                accept="application/vnd.github+json",
            )
            if raw:
                api_assets_by_tag[wtag] = {
                    a["name"]: a["url"] for a in json.loads(raw).get("assets", []) if "name" in a and "url" in a
                }

    total_bytes = sum(max(1, int(p["downloadBytes"])) for p in selected) or 1
    done_bytes = 0
    installed = 0
    skipped = 0

    for idx, pack in enumerate(selected, 1):
        reporter.check_cancelled()
        pck_path = packs_dir / pack["pckFile"]
        if not force and pck_path.is_file() and pck_path.stat().st_size == int(pack["pckBytes"]):
            if sha256_file(pck_path) == pack["pckSha256"]:
                skipped += 1
                done_bytes += max(1, int(pack["downloadBytes"]))
                reporter.update(
                    overall_start + overall_span * (done_bytes / total_bytes),
                    f"World pack {idx}/{len(selected)} already up to date",
                    pack["pckFile"],
                )
                continue

        compression = pack.get("compression", "none")
        asset = pack["asset"]
        expected_dl_sha = pack["downloadSha256"]
        expected_dl_bytes = int(pack["downloadBytes"])
        part_path = packs_dir / f".{asset}.part"

        if world_source_dir is not None:
            src_asset = world_source_dir / asset
            src_pck = world_source_dir / pack["pckFile"]
            if src_asset.is_file():
                shutil.copyfile(src_asset, part_path)
            elif src_pck.is_file():
                shutil.copyfile(src_pck, part_path)
                compression = "none"
                expected_dl_sha = pack["pckSha256"]
                expected_dl_bytes = int(pack["pckBytes"])
            else:
                raise FileNotFoundError(f"Pack asset '{asset}' not found in {world_source_dir}")
        else:
            already_dl = (
                part_path.is_file()
                and part_path.stat().st_size == expected_dl_bytes
                and sha256_file(part_path) == expected_dl_sha
            )
            if not already_dl:
                wtag = pack.get("tag") or manifest.get("release", {}).get("tag", "")
                api_url = api_assets_by_tag.get(wtag, {}).get(asset)

                def on_dl(dl_done: int, dl_total: int, bps: float, _eta: float | None) -> None:
                    frac = (dl_done / dl_total) if dl_total else 0.0
                    overall = overall_start + overall_span * ((done_bytes + frac * expected_dl_bytes) / total_bytes)
                    speed_txt = f" ({fmt_bytes(int(bps))}/s)" if bps > 1024 else ""
                    eta_all = ((total_bytes - done_bytes - dl_done) / bps) if bps > 1024 else None
                    eta_txt = f" ETA {fmt_duration(eta_all)}" if eta_all else ""
                    reporter.update(
                        overall,
                        f"Downloading world pack {idx}/{len(selected)}",
                        f"{pack['pckFile']} {fmt_bytes(dl_done)}/{fmt_bytes(dl_total)}{speed_txt}{eta_txt}",
                    )

                ok = download_file_resumable(
                    pack["url"],
                    part_path,
                    expected_size=expected_dl_bytes,
                    token=token,
                    api_asset_url=api_url,
                    repo=world_repo,
                    tag=wtag,
                    asset_name=asset,
                    on_progress=on_dl,
                    check_cancelled=reporter.check_cancelled,
                )
                if not ok:
                    raise AuthRequiredError(
                        f"Failed to download world pack '{asset}'. If the repository is private, provide a GitHub token or run `gh auth login`."
                    )

        got_dl_sha = sha256_file(part_path)
        if got_dl_sha != expected_dl_sha:
            part_path.unlink(missing_ok=True)
            raise RuntimeError(f"Checksum mismatch for {asset}: expected {expected_dl_sha}, got {got_dl_sha}")

        tmp_pck = packs_dir / f".{pack['pckFile']}.tmp"
        try:
            if compression == "gzip":
                reporter.update(
                    overall_start + overall_span * ((done_bytes + expected_dl_bytes * 0.92) / total_bytes),
                    f"Unpacking world pack {idx}/{len(selected)}",
                    pack["pckFile"],
                )
                h = hashlib.sha256()
                with gzip.open(part_path, "rb") as src, tmp_pck.open("wb") as dst:
                    while True:
                        reporter.check_cancelled()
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
                raise RuntimeError(f"Unsupported compression '{compression}' for {asset}")

            if got_pck_sha != pack["pckSha256"]:
                raise RuntimeError(f"Unpacked checksum mismatch for {pack['pckFile']}: expected {pack['pckSha256']}, got {got_pck_sha}")

            os.replace(tmp_pck, pck_path)
            installed += 1
        finally:
            tmp_pck.unlink(missing_ok=True)

        done_bytes += max(1, expected_dl_bytes)
        reporter.update(
            overall_start + overall_span * (done_bytes / total_bytes),
            f"Installed world pack {idx}/{len(selected)}",
            pack["pckFile"],
        )

    return installed, skipped


def verify_installation(install_dir: Path, edition_override: str | None = None) -> tuple[bool, str]:
    state = inspect_existing_install(install_dir)
    lines = [f"Install folder: {install_dir}", f"Executable present: {state['has_exe']}"]
    ok = bool(state["has_exe"])

    manifest_path = install_dir / "world-packs.json"
    edition = edition_override or state.get("edition") or "full"
    if edition != "starter" and manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text("utf-8"))
        selected = select_packs_for_edition(manifest, edition)
        packs_dir = install_dir / "packs"
        good = 0
        for p in selected:
            fp = packs_dir / p["pckFile"]
            if not fp.is_file():
                lines.append(f"  MISSING: {p['pckFile']}")
                ok = False
            elif fp.stat().st_size != int(p["pckBytes"]) or sha256_file(fp) != p["pckSha256"]:
                lines.append(f"  CORRUPT: {p['pckFile']}")
                ok = False
            else:
                good += 1
        lines.append(f"Verified world packs: {good}/{len(selected)}")
    return ok, "\n".join(lines)


def _check_vulkan_hint() -> str | None:
    if shutil.which("vulkaninfo"):
        return None
    for candidate in ("/usr/lib/x86_64-linux-gnu/libvulkan.so.1", "/usr/lib64/libvulkan.so.1", "/usr/lib/libvulkan.so.1"):
        if os.path.exists(candidate):
            return None
    return (
        "Note: Vulkan runtime (libvulkan.so.1) was not detected in standard paths. "
        "If the game fails to open a 3D window, install your GPU's Vulkan driver (e.g. `mesa-vulkan-drivers` or NVIDIA driver)."
    )


def run_install_flow(
    install_dir: Path,
    edition: str,
    action: str,
    repo: str,
    tag: str | None,
    source_dir: Path | None,
    world_source_dir: Path | None,
    token: str | None,
    create_desktop: bool,
    force_packs: bool,
    self_script: Path | None,
    reporter: ProgressReporter,
) -> dict[str, Any]:
    install_dir.mkdir(parents=True, exist_ok=True)
    reporter.update(0.02, "Checking Iron Skies release...", repo)

    existing = inspect_existing_install(install_dir)
    skip_base = action == "manage-packs" and existing["has_exe"] and (install_dir / "world-packs.json").is_file()

    release = None
    if not skip_base or world_source_dir is None:
        release = resolve_release(repo, edition, explicit_tag=tag, source_dir=source_dir, token=token)

    manifest = load_world_manifest(release, world_source_dir, install_dir / "world-packs.json", token)

    has_space, avail, req, _dl = assess_disk_space(install_dir, release, manifest, edition, include_base_app=not skip_base)
    if not has_space:
        raise InsufficientDiskSpaceError(
            f"Not enough free disk space in {install_dir}: need {fmt_bytes(req)}, only {fmt_bytes(avail)} free."
        )

    packs = select_packs_for_edition(manifest, edition)
    has_packs = bool(packs)
    app_span = 0.0 if skip_base else (0.15 if has_packs else 0.88)
    packs_start = 0.04 + app_span
    packs_span = (0.93 - packs_start) if has_packs else 0.0

    version = release.version if release else (existing.get("version") or "1.4.0")
    resolved_tag = release.tag if release else (existing.get("receipt", {}) or {}).get("tag", DEFAULT_FALLBACK_TAG)

    if not skip_base and release is not None:
        staging = install_dir / ".installer-cache"
        staging.mkdir(parents=True, exist_ok=True)
        part_file = staging / f"{release.archive_name}.part"
        try:
            if release.local_source_dir is not None:
                reporter.update(0.06, f"Reading {release.archive_name}...", str(release.local_source_dir))
                shutil.copyfile(release.local_source_dir / release.archive_name, part_file)
            else:
                def on_app_dl(done: int, total: int, bps: float, eta: float | None) -> None:
                    frac = (done / total) if total else 0.0
                    speed = f" ({fmt_bytes(int(bps))}/s)" if bps > 1024 else ""
                    eta_s = f" ETA {fmt_duration(eta)}" if eta else ""
                    reporter.update(
                        0.04 + app_span * 0.65 * frac,
                        f"Downloading Iron Skies {release.version}...",
                        f"{fmt_bytes(done)}/{fmt_bytes(total)}{speed}{eta_s}",
                    )

                ok = download_file_resumable(
                    release.archive_url,
                    part_file,
                    expected_size=release.archive_size,
                    token=token,
                    api_asset_url=release.archive_api_url,
                    repo=release.repo,
                    tag=release.tag,
                    asset_name=release.archive_name,
                    on_progress=on_app_dl,
                    check_cancelled=reporter.check_cancelled,
                )
                if not ok:
                    raise AuthRequiredError(
                        f"Failed to download {release.archive_name}. If the repository is private, provide a GitHub token or run `gh auth login`."
                    )

            if release.archive_sha256:
                reporter.update(0.04 + app_span * 0.72, "Verifying SHA-256 checksum...", release.archive_name)
                got_sha = sha256_file(part_file)
                if got_sha != release.archive_sha256:
                    part_file.unlink(missing_ok=True)
                    raise RuntimeError(
                        f"Checksum mismatch for {release.archive_name}: expected {release.archive_sha256}, got {got_sha}"
                    )

            reporter.update(0.04 + app_span * 0.78, f"Extracting Iron Skies {release.version}...", str(install_dir))
            extract_tar_safely(
                part_file,
                install_dir,
                on_progress=lambda f, rel: reporter.update(
                    0.04 + app_span * (0.78 + 0.22 * f),
                    f"Extracting Iron Skies {release.version}...",
                    rel,
                ),
                check_cancelled=reporter.check_cancelled,
            )

            if manifest is None and (install_dir / "world-packs.json").is_file():
                manifest = json.loads((install_dir / "world-packs.json").read_text("utf-8"))
            part_file.unlink(missing_ok=True)
        finally:
            if staging.is_dir() and not any(staging.iterdir()):
                staging.rmdir()

    packs_installed = 0
    packs_skipped = 0
    if edition != "starter" and manifest is not None:
        packs_installed, packs_skipped = install_world_packs(
            manifest,
            edition,
            install_dir / "packs",
            world_source_dir,
            token,
            force_packs,
            reporter,
            packs_start,
            packs_span if packs_span > 0 else 0.75,
        )

    installed_pcks = sorted(p.name for p in (install_dir / "packs").glob("*.pck")) if (install_dir / "packs").is_dir() else []
    full_count = len(select_packs_for_edition(manifest, "full")) if manifest else 0
    effective_edition = "full" if (edition != "server" and full_count > 0 and len(installed_pcks) >= full_count) else edition

    receipt = {
        "schemaVersion": 1,
        "version": version,
        "tag": resolved_tag,
        "platform": platform_for_edition(effective_edition),
        "edition": effective_edition,
        "installedUtc": datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z"),
        "worldPackTag": (manifest.get("release", {}) or {}).get("tag") if manifest else None,
        "installedPacks": installed_pcks,
        "desktopShortcut": create_desktop,
    }
    tmp_receipt = install_dir / f"{RECEIPT_FILENAME}.tmp"
    tmp_receipt.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp_receipt, install_dir / RECEIPT_FILENAME)

    reporter.update(0.96, "Setting up desktop shortcuts and menu entries...", str(install_dir))
    apply_linux_integration(install_dir, effective_edition, create_desktop, self_script)
    reporter.update(1.0, f"Iron Skies {version} is ready!", str(install_dir))

    return {
        "install_dir": str(install_dir),
        "version": version,
        "tag": resolved_tag,
        "edition": effective_edition,
        "packs_installed": packs_installed,
        "packs_skipped": packs_skipped,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="iron-skies-setup-linux.sh",
        description="Automated graphical & CLI installer for Iron Skies on Linux (x86-64).",
    )
    parser.add_argument("--yes", "-y", "--non-interactive", action="store_true", dest="non_interactive", help="Run non-interactively")
    parser.add_argument("--cli", action="store_true", help="Force terminal wizard instead of GUI dialogs")
    parser.add_argument("--edition", choices=["full", "starter", "server"], default=None, help="Edition to install (default: full)")
    parser.add_argument("--dir", type=Path, default=None, help="Installation directory (default: ~/.local/share/iron-skies)")
    parser.add_argument("--tag", default=None, help="Specific GitHub release tag (e.g. v1.4.0)")
    parser.add_argument("--repo", default=DEFAULT_REPO, help=f"GitHub repo (default: {DEFAULT_REPO})")
    parser.add_argument("--source-dir", type=Path, default=None, help="Offline app release archive directory")
    parser.add_argument("--world-source-dir", type=Path, default=None, help="Offline world .pck packs directory")
    parser.add_argument("--token", default=None, help="GitHub personal access token (or set GITHUB_TOKEN)")
    parser.add_argument("--manage-packs", action="store_true", help="Install or repair world packs for an existing install")
    parser.add_argument("--verify", action="store_true", help="Verify installed executable and world-pack SHA-256 checksums")
    parser.add_argument("--uninstall", action="store_true", help="Uninstall Iron Skies")
    parser.add_argument("--remove-user-data", action="store_true", help="Also delete saved settings and replays on --uninstall")
    parser.add_argument("--no-desktop", action="store_true", help="Do not create a Desktop shortcut")
    parser.add_argument("--force-packs", action="store_true", help="Re-download/re-install world packs even if already valid")
    args = parser.parse_args(argv)

    # Architecture check (warn/stop cleanly on non-x86_64 unless verifying/uninstalling).
    arch = platform.machine().lower()
    if arch not in ("x86_64", "amd64") and not args.uninstall and not args.verify:
        print(f"error: Iron Skies Linux releases require x86-64 (detected: {arch}).", file=sys.stderr)
        return 1

    self_script_env = os.environ.get("IRON_SKIES_SELF_SCRIPT", "").strip()
    self_script = Path(self_script_env).resolve() if self_script_env and Path(self_script_env).is_file() else None

    edition = args.edition or "full"
    install_dir = (args.dir or default_install_dir(edition)).expanduser().resolve()

    if args.verify:
        ok, report = verify_installation(install_dir, args.edition)
        print(report)
        return 0 if ok else 1

    ui: InstallerUI = select_ui(force_cli=args.cli, non_interactive=args.non_interactive)
    token = args.token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")

    try:
        action = "uninstall" if args.uninstall else ("manage-packs" if args.manage_packs else "install")
        create_desktop = not args.no_desktop

        if ui.interactive:
            existing = inspect_existing_install(install_dir)
            if action == "install" and existing["installed"]:
                ver = existing.get("version") or "installed"
                ed = existing.get("edition") or "starter"
                action = ui.choose_one(
                    "Iron Skies Setup",
                    f"Iron Skies ({ver}, {ed}) is already installed in:\n{install_dir}\n\nWhat would you like to do?",
                    [
                        ("install", "Update / Reinstall Iron Skies", "Updates game files while keeping existing world packs and settings"),
                        ("manage-packs", "Add or Repair World Packs", "Download or verify Europe & North Africa world packs"),
                        ("uninstall", "Uninstall Iron Skies", "Remove Iron Skies and shortcuts (keeps your settings by default)"),
                    ],
                    default_key="manage-packs" if ed == "starter" else "install",
                )

            if action == "uninstall":
                if not ui.confirm(
                    "Uninstall Iron Skies",
                    f"Remove Iron Skies from:\n{install_dir}\n\nYour saved graphics settings, HOTAS bindings, and replays will be kept unless you delete them next.",
                    default=False,
                ):
                    return 0
                remove_ud = args.remove_user_data
                if not remove_ud and get_user_data_dir().exists():
                    remove_ud = ui.confirm(
                        "Delete Saved Player Data?",
                        f"Also permanently delete your saved settings, HOTAS bindings, and replays in:\n{get_user_data_dir()}?\n\nChoose No to keep your settings.",
                        default=False,
                    )
                ui.run_with_progress(
                    "Uninstalling Iron Skies",
                    lambda r: (r.update(0.4, "Removing Iron Skies files and shortcuts...", str(install_dir)), remove_linux_integration(install_dir, remove_ud), r.update(1.0, "Uninstall complete.")),
                )
                ui.info("Iron Skies Uninstalled", "Iron Skies has been removed from your system.")
                return 0

            if args.edition is None:
                edition = ui.choose_one(
                    "Choose Iron Skies Edition",
                    "Select which edition of Iron Skies to install (no sudo required):",
                    [
                        ("full", "Full Europe & North Africa (Recommended)", "~32.8 GiB download / ~38.2 GiB disk · All 49 regions, 297 landmarks, globe mode"),
                        ("starter", "Normandy Starter (Quick Download)", "~1.2 GiB download / ~2.6 GiB disk · All 26 aircraft & Normandy; upgrade anytime"),
                        ("server", "Dedicated Server (Headless Linux)", "~18.3 GiB download / ~20 GiB disk · Simulation packs only for hosting multiplayer"),
                    ],
                    default_key="full",
                )
                if args.dir is None:
                    install_dir = default_install_dir(edition)

            if args.dir is None and action != "manage-packs":
                if ui.confirm(
                    "Installation Folder",
                    f"Install Iron Skies into the default folder?\n\n{install_dir}\n\n(Choose No to pick a different folder or drive.)",
                    default=True,
                ):
                    pass
                else:
                    install_dir = Path(ui.choose_directory("Select Install Folder for Iron Skies", str(install_dir))).expanduser().resolve()

            if edition != "server" and not args.no_desktop and action != "manage-packs":
                desktop_dir = get_desktop_dir()
                if desktop_dir and desktop_dir.is_dir():
                    create_desktop = ui.confirm(
                        "Desktop Shortcut",
                        "Also create an Iron Skies shortcut on your Desktop?\n(An application menu entry is always created.)",
                        default=True,
                    )
        else:
            if action == "uninstall":
                remove_linux_integration(install_dir, args.remove_user_data)
                print(f"Uninstalled Iron Skies from {install_dir}.")
                return 0

        # Run install (retrying once if private-repo auth token is entered interactively).
        while True:
            try:
                result = ui.run_with_progress(
                    "Installing Iron Skies",
                    lambda rep: run_install_flow(
                        install_dir=install_dir,
                        edition=edition,
                        action=action,
                        repo=args.repo,
                        tag=args.tag,
                        source_dir=args.source_dir,
                        world_source_dir=args.world_source_dir,
                        token=token,
                        create_desktop=create_desktop,
                        force_packs=args.force_packs,
                        self_script=self_script,
                        reporter=rep,
                    ),
                )
                assert isinstance(result, dict)
                break
            except AuthRequiredError as auth_err:
                if not ui.interactive:
                    ui.error("Authentication Required", str(auth_err))
                    return 1
                entered = ui.prompt_secret(
                    "GitHub Access Required",
                    f"{auth_err}\n\nPaste a GitHub personal access token (never saved to disk) or click Cancel:",
                )
                if not entered:
                    return 1
                token = entered

        ed_label = {
            "full": "Full Europe & North Africa",
            "starter": "Normandy Starter",
            "server": "Dedicated Server",
        }.get(result["edition"], result["edition"])

        summary = (
            f"Iron Skies {result['version']} ({ed_label}) is installed!\n\n"
            f"Location: {result['install_dir']}\n"
            f"World packs verified: {result['packs_installed'] + result['packs_skipped']}"
        )
        if result["edition"] == "starter":
            summary += "\n\nTip: Run 'Iron Skies Setup & World Packs' from your app menu anytime to add the rest of Europe & North Africa."
        elif result["edition"] == "server":
            summary += f"\n\nStart the server with:\n  {get_bin_dir() / 'iron-skies-server'} --headless -- --server --port 7777"

        if result["edition"] != "server":
            vk_hint = _check_vulkan_hint()
            if vk_hint:
                summary += f"\n\n{vk_hint}"

        if ui.interactive and result["edition"] != "server":
            if ui.confirm("Setup Complete — Ready to Fly!", summary + "\n\nLaunch Iron Skies now?", default=True):
                subprocess.Popen(
                    [str(Path(result["install_dir"]) / "iron-skies.sh")],
                    cwd=result["install_dir"],
                    start_new_session=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
        else:
            ui.info("Setup Complete", summary)

        return 0

    except UserCancelledError:
        if ui.interactive:
            ui.info(
                "Setup Paused",
                "Setup was cancelled before finishing.\n\nAlready-downloaded files were kept — run Iron Skies Setup again anytime to resume.",
            )
        else:
            print("Setup cancelled.", file=sys.stderr)
        return 1
    except Exception as exc:
        ui.error("Iron Skies Setup Failed", str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
