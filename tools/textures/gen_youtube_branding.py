#!/usr/bin/env python3
"""Generate YouTube channel branding assets for Iron Skies.

Writes under ``docs/media/youtube/`` (or ``--out-dir``):
  * ``avatar-800x800.png`` — 800x800 channel profile picture (deep twilight backdrop + official Gunsight Emblem)
  * ``banner-2560x1440.jpg`` — 2560x1440 channel banner built from an in-game 4K hero frame, framed inside YouTube's 1546x423 all-device safe zone
  * ``watermark-150x150.png`` — 150x150 transparent RGBA video branding watermark
  * ``banner-safezone-preview.jpg`` — 1280x720 verification overlay showing TV, Desktop, and Safe Zone bounds

Protected asset generator per ADR-0015 (see ``tools/textures/LICENSE`` and
``LICENSE-ASSETS.md``). Uses project-original vector/raster art and fonts
(``BlackOpsOne-Regular.ttf``, SIL OFL 1.1).

Run from the repository root:
    python3 tools/textures/gen_youtube_branding.py [--backdrop <path>] [--out-dir <dir>]
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ICON_SVG = ROOT / "game" / "assets" / "ui" / "icon" / "iron-skies.svg"
DEFAULT_BACKDROP = ROOT / "docs" / "media" / "readme" / "01-hero-p51d-normandy.jpg"
DEFAULT_OUT_DIR = ROOT / "docs" / "media" / "youtube"
FONT_TITLE = ROOT / "game" / "assets" / "fonts" / "BlackOpsOne-Regular.ttf"

AVATAR_SIZE = (800, 800)
BANNER_SIZE = (2560, 1440)
WATERMARK_SIZE = (150, 150)
PREVIEW_SIZE = (1280, 720)

# YouTube channel banner crop geometry inside 2560x1440.
SAFE_W, SAFE_H = 1546, 423
SAFE_X0 = (BANNER_SIZE[0] - SAFE_W) // 2  # 507
SAFE_Y0 = (BANNER_SIZE[1] - SAFE_H) // 2  # 508
SAFE_X1 = SAFE_X0 + SAFE_W                # 2053
SAFE_Y1 = SAFE_Y0 + SAFE_H                # 931

MAX_AVATAR_BYTES = 4 * 1024 * 1024
MAX_BANNER_BYTES = 6 * 1024 * 1024
MAX_WATERMARK_BYTES = 1 * 1024 * 1024


def _load_sans_font(bold: bool, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "/usr/share/fonts/julietaula-montserrat-fonts/Montserrat-Bold.otf",
            "/usr/share/fonts/google-noto/NotoSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/julietaula-montserrat-fonts/Montserrat-SemiBold.otf",
            "/usr/share/fonts/google-noto/NotoSans-Medium.ttf",
            "/usr/share/fonts/google-noto/NotoSans-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf",
        ]
    )
    for path in candidates:
        if Path(path).is_file():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _load_title_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if FONT_TITLE.is_file():
        return ImageFont.truetype(str(FONT_TITLE), size)
    return _load_sans_font(True, size)


def _rasterize_with_librsvg(svg_path: Path, png_path: Path, size_px: int) -> bool:
    """Render through the librsvg library, the engine of ``rsvg-convert``; False when it is not installed."""
    try:
        import cairo
        import gi

        gi.require_version("Rsvg", "2.0")
        from gi.repository import Rsvg
    except (ImportError, ValueError):
        return False
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, size_px, size_px)
    viewport = Rsvg.Rectangle()
    viewport.x = viewport.y = 0.0
    viewport.width = viewport.height = float(size_px)
    Rsvg.Handle.new_from_file(str(svg_path)).render_document(cairo.Context(surface), viewport)
    surface.write_to_png(str(png_path))
    return True


def rasterize_svg(svg_path: Path, master_px: int) -> Image.Image:
    """Rasterize an SVG file to an 8-bit RGBA Pillow Image at ``master_px``."""
    svg_text = svg_path.read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        tmp_svg = Path(tmp) / "emblem.svg"
        tmp_png = Path(tmp) / "emblem.png"
        tmp_svg.write_text(svg_text, encoding="utf-8")

        if shutil.which("rsvg-convert"):
            subprocess.run(
                ["rsvg-convert", "-w", str(master_px), "-h", str(master_px), str(tmp_svg), "-o", str(tmp_png)],
                check=True,
            )
            return Image.open(tmp_png).convert("RGBA")

        if shutil.which("magick"):
            density = int(round(96 * master_px / 512))
            subprocess.run(
                [
                    "magick",
                    "-background", "none",
                    "-density", str(density),
                    str(tmp_svg),
                    "-resize", f"{master_px}x{master_px}",
                    "-depth", "8",
                    f"PNG32:{tmp_png}",
                ],
                check=True,
            )
            return Image.open(tmp_png).convert("RGBA")

        if _rasterize_with_librsvg(tmp_svg, tmp_png, master_px):
            return Image.open(tmp_png).convert("RGBA")

        import cairosvg  # type: ignore
        cairosvg.svg2png(
            bytestring=svg_text.encode("utf-8"),
            write_to=str(tmp_png),
            output_width=master_px,
            output_height=master_px,
        )
        return Image.open(tmp_png).convert("RGBA")


def downsample_premul(img: Image.Image, size: int) -> Image.Image:
    """Premultiplied-alpha Lanczos downsample for crisp, halo-free transparent edges."""
    if img.size == (size, size):
        return img.copy()
    arr = np.asarray(img.convert("RGBA"), dtype=np.float32) / 255.0
    alpha = arr[..., 3:4]
    rgb_pre = arr[..., :3] * alpha
    out = np.zeros((size, size, 4), dtype=np.float32)
    for c in range(3):
        ch = Image.fromarray(rgb_pre[..., c], mode="F").resize((size, size), Image.Resampling.LANCZOS)
        out[..., c] = np.asarray(ch, dtype=np.float32)
    ch_a = Image.fromarray(alpha[..., 0], mode="F").resize((size, size), Image.Resampling.LANCZOS)
    out[..., 3] = np.clip(np.asarray(ch_a, dtype=np.float32), 0.0, 1.0)
    mask = out[..., 3] > 1e-4
    safe_a = np.where(mask, out[..., 3], 1.0)
    for c in range(3):
        out[..., c] = np.where(mask, np.clip(out[..., c] / safe_a, 0.0, 1.0), 0.0)
    return Image.fromarray((np.clip(out, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8), mode="RGBA")


def fallback_dusk_backdrop(width: int, height: int) -> Image.Image:
    """Render a deterministic Iron Skies dusk gradient if no image backdrop is provided."""
    y = np.linspace(0.0, 1.0, height)[:, None]
    x = np.linspace(0.0, 1.0, width)[None, :]
    stops = [
        (0.00, (0.045, 0.068, 0.110)),
        (0.42, (0.110, 0.165, 0.235)),
        (0.62, (0.340, 0.310, 0.300)),
        (0.74, (0.760, 0.490, 0.270)),
        (0.84, (0.130, 0.140, 0.175)),
        (1.00, (0.055, 0.065, 0.085)),
    ]
    img = np.zeros((height, width, 3), dtype=np.float64)
    for c in range(3):
        img[..., c] = np.interp(y[:, 0], [s[0] for s in stops], [s[1][c] for s in stops])[:, None]
    d = np.sqrt(((x - 0.72) * width / height) ** 2 + (y - 0.68) ** 2)
    glow = np.exp(-(d / 0.14) ** 2) * 0.45 + np.exp(-(d / 0.42) ** 2) * 0.20
    img += glow[..., None] * np.array([1.0, 0.72, 0.42])
    return Image.fromarray((np.clip(img, 0.0, 1.0) * 255.0).astype(np.uint8), mode="RGB")


def frame_backdrop(
    img: Image.Image,
    target_w: int,
    target_h: int,
    crop_box: tuple[int, int, int, int] | None = None,
) -> Image.Image:
    """Crop (optional) and aspect-fill ``img`` to ``target_w x target_h``."""
    src = img.convert("RGB")
    if crop_box is not None:
        x0, y0, x1, y1 = crop_box
        src = src.crop((max(0, x0), max(0, y0), min(src.width, x1), min(src.height, y1)))
    sw, sh = src.size
    if (sw, sh) == (target_w, target_h):
        return src
    scale = max(target_w / sw, target_h / sh)
    nw = max(target_w, int(round(sw * scale)))
    nh = max(target_h, int(round(sh * scale)))
    resized = src.resize((nw, nh), Image.Resampling.LANCZOS)
    cx0 = (nw - target_w) // 2
    cy0 = (nh - target_h) // 2
    return resized.crop((cx0, cy0, cx0 + target_w, cy0 + target_h))


def _tracked_text_width(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, spacing: int) -> float:
    if not text:
        return 0.0
    widths = [draw.textlength(ch, font=font) for ch in text]
    return sum(widths) + spacing * max(0, len(text) - 1)


def _draw_tracked_text(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    text: str,
    font: ImageFont.ImageFont,
    spacing: int,
    fill: tuple[int, int, int] | tuple[int, int, int, int],
) -> None:
    cx = x
    for ch in text:
        draw.text((cx, y), ch, font=font, fill=fill)
        cx += draw.textlength(ch, font=font) + spacing


def build_avatar(emblem_master: Image.Image, out_path: Path) -> None:
    """Build 800x800 PNG profile avatar framed cleanly for YouTube's circular crop."""
    w, h = AVATAR_SIZE
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w * 0.5) / (w * 0.5)
    ny = (yy - h * 0.5) / (h * 0.5)
    r = np.sqrt(nx * nx + ny * ny)

    # Twilight navy radial background with soft warm brass halo around center.
    bg = np.zeros((h, w, 3), dtype=np.float32)
    c_in = np.array([28.0, 40.0, 58.0], dtype=np.float32)
    c_out = np.array([11.0, 16.0, 25.0], dtype=np.float32)
    t = np.clip(r / 1.15, 0.0, 1.0)[..., None]
    bg[:] = c_in * (1.0 - t) + c_out * t
    warm_halo = np.exp(-((r - 0.72) / 0.24) ** 2)[..., None]
    bg += warm_halo * np.array([34.0, 23.0, 12.0], dtype=np.float32)

    base = Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")

    emblem_px = 684
    emblem = downsample_premul(emblem_master, emblem_px)

    # Soft dark drop shadow beneath emblem.
    shadow_alpha = emblem.getchannel("A").point(lambda v: int(v * 0.65))
    shadow = Image.new("RGBA", AVATAR_SIZE, (0, 0, 0, 0))
    shadow_paste = Image.new("RGBA", (emblem_px, emblem_px), (6, 8, 12, 255))
    shadow_paste.putalpha(shadow_alpha)
    offset = ((w - emblem_px) // 2, (h - emblem_px) // 2 + 8)
    shadow.paste(shadow_paste, offset)
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=18))

    out = Image.alpha_composite(base, shadow)
    fg = Image.new("RGBA", AVATAR_SIZE, (0, 0, 0, 0))
    fg.paste(emblem, ((w - emblem_px) // 2, (h - emblem_px) // 2), emblem)
    out = Image.alpha_composite(out, fg).convert("RGB")
    out.save(out_path, format="PNG", optimize=True)


def build_watermark(emblem_master: Image.Image, out_path: Path) -> None:
    """Build 150x150 transparent RGBA video branding watermark."""
    w, h = WATERMARK_SIZE
    emblem_px = 140
    emblem = downsample_premul(emblem_master, emblem_px)
    arr = np.asarray(emblem, dtype=np.float32)
    arr[..., 3] *= 0.88
    emblem_soft = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGBA")
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    canvas.paste(emblem_soft, ((w - emblem_px) // 2, (h - emblem_px) // 2), emblem_soft)
    canvas.save(out_path, format="PNG", optimize=True)


def build_banner(
    backdrop_path: Path | None,
    emblem_master: Image.Image,
    out_banner: Path,
    out_preview: Path,
    quality: int = 94,
    backdrop_crop: tuple[int, int, int, int] | None = None,
    lockup_align: str = "center",
) -> None:
    """Build 2560x1440 channel banner framed inside YouTube's 1546x423 safe zone."""
    w, h = BANNER_SIZE
    if backdrop_path is not None and backdrop_path.is_file():
        with Image.open(backdrop_path) as raw:
            bg = frame_backdrop(raw, w, h, crop_box=backdrop_crop)
    else:
        bg = fallback_dusk_backdrop(w, h)

    # Subtle contrast and saturation polish so aerial scenery stays crisp behind scrim.
    bg = ImageEnhance.Contrast(bg).enhance(1.06)
    bg = ImageEnhance.Color(bg).enhance(1.05)
    bg_rgba = bg.convert("RGBA")

    # Lockup strictly inside [SAFE_X0 + 36, SAFE_X1 - 36] x [SAFE_Y0 + 42, SAFE_Y1 - 42].
    compact = lockup_align == "left"
    pad_x = 36 if compact else 52
    safe_inner_x0 = SAFE_X0 + pad_x
    safe_inner_x1 = SAFE_X1 - pad_x
    safe_center_y = (SAFE_Y0 + SAFE_Y1) // 2  # 719

    emblem_px = 152 if compact else 212
    emblem = downsample_premul(emblem_master, emblem_px)

    font_title = _load_title_font(74 if compact else 104)
    font_sub = _load_sans_font(True, 20 if compact else 26)
    font_feat = _load_sans_font(False, 14 if compact else 19)

    title_text = "IRON SKIES"
    sub_text = "WW2 COMBAT FLIGHT SIMULATOR"
    feat_text = (
        "26 AIRCRAFT  \u2022  6-DOF  \u2022  EUROPE 1944  \u2022  OPEN CODE"
        if compact
        else "26 FLYABLE AIRCRAFT   \u2022   240 HZ 6-DOF   \u2022   EUROPE & NORTH AFRICA 1944   \u2022   OPEN CODE"
    )

    title_sp = 6 if compact else 10
    sub_sp = 3 if compact else 5
    feat_sp = 1 if compact else 2

    scratch_draw = ImageDraw.Draw(bg_rgba)
    title_w = _tracked_text_width(scratch_draw, title_text, font_title, title_sp)
    sub_w = _tracked_text_width(scratch_draw, sub_text, font_sub, sub_sp)
    feat_w = _tracked_text_width(scratch_draw, feat_text, font_feat, feat_sp)
    text_block_w = max(title_w, sub_w, feat_w)

    emblem_gap = 24 if compact else 42
    total_lockup_w = emblem_px + emblem_gap + text_block_w
    max_inner_w = safe_inner_x1 - safe_inner_x0
    if total_lockup_w > max_inner_w:
        font_feat = _load_sans_font(False, 13)
        feat_w = _tracked_text_width(scratch_draw, feat_text, font_feat, 1)
        text_block_w = max(title_w, sub_w, feat_w)
        total_lockup_w = emblem_px + emblem_gap + text_block_w

    if lockup_align == "left":
        emblem_x = safe_inner_x0
    else:
        lockup_x0 = int(round((w - total_lockup_w) / 2.0))
        emblem_x = max(safe_inner_x0, lockup_x0)
    emblem_y = safe_center_y - emblem_px // 2
    text_x = emblem_x + emblem_px + emblem_gap

    # Apply a soft cinematic dark scrim hugging the text lockup so outer aircraft/scenery stay bright,
    # plus a subtle top/bottom TV vignette.
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    scrim_cx = emblem_x + total_lockup_w * 0.50
    cy = h * 0.50
    scrim_rx = max(360.0, total_lockup_w * 0.65)
    scrim_ry = SAFE_H * 0.52
    ell = np.sqrt(((xx - scrim_cx) / scrim_rx) ** 2 + ((yy - cy) / scrim_ry) ** 2)
    center_scrim = np.exp(-np.clip(ell, 0.0, 2.5) ** 2.1) * 0.60

    vert_dist = np.abs(yy - cy) / (h * 0.5)
    edge_vignette = np.clip((vert_dist - 0.36) / 0.64, 0.0, 1.0) ** 1.4 * 0.36
    dark_alpha = np.clip(np.maximum(center_scrim, edge_vignette), 0.0, 0.72)

    scrim = np.zeros((h, w, 4), dtype=np.uint8)
    scrim[..., 0] = 10
    scrim[..., 1] = 15
    scrim[..., 2] = 24
    scrim[..., 3] = (dark_alpha * 255.0).astype(np.uint8)
    composed = Image.alpha_composite(bg_rgba, Image.fromarray(scrim, mode="RGBA"))

    # Vertical stack centered symmetrically around safe_center_y.
    if compact:
        title_y = safe_center_y - 78
        rule_y = title_y + 84
        sub_y = rule_y + 12
        feat_y = sub_y + 32
    else:
        title_y = safe_center_y - 108
        rule_y = title_y + 114
        sub_y = rule_y + 16
        feat_y = sub_y + 44

    # Soft shadow layer for emblem + text + rule.
    shadow_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    emblem_shadow = Image.new("RGBA", (emblem_px, emblem_px), (6, 8, 12, 255))
    emblem_shadow.putalpha(emblem.getchannel("A").point(lambda v: int(v * 0.70)))
    shadow_layer.paste(emblem_shadow, (emblem_x + 3, emblem_y + 6))

    sd = ImageDraw.Draw(shadow_layer)
    _draw_tracked_text(sd, text_x + 3, title_y + 5, title_text, font_title, title_sp, (0, 0, 0, 220))
    _draw_tracked_text(sd, text_x + 2, sub_y + 3, sub_text, font_sub, sub_sp, (0, 0, 0, 210))
    _draw_tracked_text(sd, text_x + 2, feat_y + 2, feat_text, font_feat, feat_sp, (0, 0, 0, 200))
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=9))
    composed = Image.alpha_composite(composed, shadow_layer)

    # Crisp foreground emblem + text + machined-brass rule.
    fg_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    fg_layer.paste(emblem, (emblem_x, emblem_y), emblem)
    fd = ImageDraw.Draw(fg_layer)
    _draw_tracked_text(fd, text_x, title_y, title_text, font_title, title_sp, (238, 241, 232, 255))
    fd.rectangle([text_x, rule_y, text_x + min(text_block_w, max(title_w, sub_w)), rule_y + 3], fill=(208, 162, 98, 245))
    _draw_tracked_text(fd, text_x, sub_y, sub_text, font_sub, sub_sp, (230, 236, 224, 255))
    _draw_tracked_text(fd, text_x, feat_y, feat_text, font_feat, feat_sp, (206, 218, 202, 242))

    final_banner = Image.alpha_composite(composed, fg_layer).convert("RGB")

    # Save JPEG within YouTube's 6 MB banner cap.
    q = quality
    while q >= 78:
        final_banner.save(out_banner, format="JPEG", quality=q, optimize=True, subsampling=1)
        if out_banner.stat().st_size <= MAX_BANNER_BYTES:
            break
        q -= 4

    # Generate 1280x720 safe-zone verification preview.
    preview = final_banner.resize(PREVIEW_SIZE, Image.Resampling.LANCZOS).convert("RGBA")
    overlay = Image.new("RGBA", PREVIEW_SIZE, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    sx = PREVIEW_SIZE[0] / w
    sy = PREVIEW_SIZE[1] / h

    # Desktop strip bounds: (0, 508) -> (2560, 931)
    dx0, dy0, dx1, dy1 = 0, int(round(SAFE_Y0 * sy)), PREVIEW_SIZE[0] - 1, int(round(SAFE_Y1 * sy))
    od.rectangle([dx0, dy0, dx1, dy1], outline=(110, 195, 255, 220), width=2)

    # Mobile/All-device safe zone: (507, 508) -> (2053, 931)
    rx0 = int(round(SAFE_X0 * sx))
    ry0 = int(round(SAFE_Y0 * sy))
    rx1 = int(round(SAFE_X1 * sx))
    ry1 = int(round(SAFE_Y1 * sy))
    od.rectangle([rx0, ry0, rx1, ry1], outline=(245, 195, 92, 245), width=3)

    label_font = _load_sans_font(True, 16)
    od.rectangle([14, 14, 340, 44], fill=(12, 16, 24, 200))
    od.text((22, 19), "TV FULL BLEED (2560x1440)", font=label_font, fill=(225, 232, 240, 255))

    od.rectangle([14, dy0 + 8, 315, dy0 + 38], fill=(12, 16, 24, 200))
    od.text((22, dy0 + 13), "DESKTOP CROP (2560x423)", font=label_font, fill=(130, 205, 255, 255))

    od.rectangle([rx0 + 10, ry0 + 8, rx0 + 385, ry0 + 38], fill=(12, 16, 24, 215))
    od.text((rx0 + 18, ry0 + 13), "ALL-DEVICE SAFE ZONE (1546x423)", font=label_font, fill=(245, 195, 92, 255))

    preview_out = Image.alpha_composite(preview, overlay).convert("RGB")
    preview_out.save(out_preview, format="JPEG", quality=88, optimize=True)


def parse_crop_box(raw: str | None) -> tuple[int, int, int, int] | None:
    if not raw:
        return None
    parts = [int(p.strip()) for p in raw.split(",")]
    if len(parts) != 4:
        raise ValueError(f"--backdrop-crop requires x0,y0,x1,y1 (got '{raw}')")
    return parts[0], parts[1], parts[2], parts[3]


def generate_youtube_branding(
    out_dir: Path = DEFAULT_OUT_DIR,
    backdrop: Path | None = None,
    icon_svg: Path = DEFAULT_ICON_SVG,
    banner_quality: int = 94,
    backdrop_crop: tuple[int, int, int, int] | None = None,
    lockup_align: str = "center",
) -> dict[str, Path]:
    """Generate all four YouTube branding images in ``out_dir`` and return their paths."""
    if not icon_svg.is_file():
        raise FileNotFoundError(f"Missing emblem SVG: {icon_svg}")

    out_dir.mkdir(parents=True, exist_ok=True)
    emblem_master = rasterize_svg(icon_svg, 1600)

    resolved_backdrop = backdrop
    if resolved_backdrop is None and DEFAULT_BACKDROP.is_file():
        resolved_backdrop = DEFAULT_BACKDROP

    avatar_path = out_dir / "avatar-800x800.png"
    banner_path = out_dir / "banner-2560x1440.jpg"
    watermark_path = out_dir / "watermark-150x150.png"
    preview_path = out_dir / "banner-safezone-preview.jpg"

    build_avatar(emblem_master, avatar_path)
    build_banner(
        resolved_backdrop,
        emblem_master,
        banner_path,
        preview_path,
        quality=banner_quality,
        backdrop_crop=backdrop_crop,
        lockup_align=lockup_align,
    )
    build_watermark(emblem_master, watermark_path)

    for label, path, limit in [
        ("avatar", avatar_path, MAX_AVATAR_BYTES),
        ("banner", banner_path, MAX_BANNER_BYTES),
        ("watermark", watermark_path, MAX_WATERMARK_BYTES),
    ]:
        size = path.stat().st_size
        if size > limit:
            raise RuntimeError(f"{label} exceeded YouTube size cap: {size} > {limit} bytes ({path})")

    return {
        "avatar": avatar_path,
        "banner": banner_path,
        "watermark": watermark_path,
        "preview": preview_path,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Iron Skies YouTube channel branding assets.")
    parser.add_argument("--backdrop", type=Path, default=None, help="Path to 4K/HD hero frame for banner background.")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, help="Output directory (default: docs/media/youtube).")
    parser.add_argument("--icon-svg", type=Path, default=DEFAULT_ICON_SVG, help="Path to iron-skies.svg emblem.")
    parser.add_argument("--banner-quality", type=int, default=94, help="Initial JPEG quality for banner (default: 94).")
    parser.add_argument("--backdrop-crop", type=str, default=None, help="Optional x0,y0,x1,y1 crop before scaling backdrop.")
    parser.add_argument("--lockup-align", choices=("center", "left"), default="center", help="Title lockup alignment inside safe zone.")
    args = parser.parse_args()

    outputs = generate_youtube_branding(
        out_dir=args.out_dir,
        backdrop=args.backdrop,
        icon_svg=args.icon_svg,
        banner_quality=args.banner_quality,
        backdrop_crop=parse_crop_box(args.backdrop_crop),
        lockup_align=args.lockup_align,
    )
    for key, path in outputs.items():
        kb = path.stat().st_size / 1024.0
        with Image.open(path) as im:
            dims = f"{im.size[0]}x{im.size[1]}"
        print(f"{key:10s} {dims:10s} {kb:7.1f} KB  {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
