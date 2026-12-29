"""Procedural 2048x2048 VVS Yak-3 metric dial/placard atlas and 512x512 cockpit PBR maps (Spec 0151).

Calibrated 1:1 to `FighterCockpit.cs` (`Fit.VvsFighter`) and verified against genuine 1944
Yak-3 cockpit photographs (`yak3_golovaty_santa_monica_cockpit.jpg`,
`yak3_wartime_penverne_canopy_sight.jpg`) and 4K Yak-3 Series 9 spatial cross-checks.
100% original procedural artwork (Protected ADR-0015).
"""

from __future__ import annotations

import math
import random
from pathlib import Path

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "yak3"
# Spec 0119 (Y3-2): cockpit sits 0.525 m further forward in airframe coords.
COCKPIT_DY = 0.525
ART_PX = 512

YAK3_BEZEL_CODE: dict[str, str] = {
    "Rpm": "yellow",
    "Boost": "yellow",
    "Coolant": "green",
    "OilTemp": "oxide",
    "Fuel": "red",
    "AirPressure": "steel",
    "AirEmergency": "steel",
    "OilPressure": "oxide",
    "Oxygen": "cyan",
    "OxygenFlow": "cyan",
}

# (title, unit, marks, angles_cw_from_12, minor_divisions)
# Calibrated 1:1 with FighterCockpit.cs Fit.VvsFighter!
YAK3_DIALS: dict[str, tuple] = {
    "Airspeed": (
        "СКОРОСТЬ", "км/ч",
        (50, 100, 150, 200, 300, 400, 500, 600, 700, 800),
        (-144, -132, -116, -96, -54, -12, 30, 72, 112, 150),
        2,
    ),
    "Turn": ("ПОВОРОТ", "ПД-1", (), (), 1),
    "Climb": (
        "ВАРИОМЕТР", "м/с",
        (30, 20, 10, 5, 0, 5, 10, 20, 30),
        (-139, -107, -71, -43, 0, 43, 71, 107, 139),
        2,
    ),
    "Altitude": ("ВЫСОТА", "100 м", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "км", tuple(range(10)), tuple(range(0, 360, 36)), 2),
    "Direction": ("КУРС", "КИ-11", (), (), 1),
    "Compass": ("", "", ("С", 3, 6, "В", 12, 15, "Ю", 21, 24, "З", 30, 33), tuple(range(0, 360, 30)), 3),
    "Rpm": ("ОБОРОТЫ", "об/мин ×100", (0, 5, 10, 15, 20, 25, 30, 35), (-135, -96.4, -57.9, -19.3, 19.3, 57.9, 96.4, 135), 5),
    "Boost": (
        "НАДДУВ", "мм рт.ст.",
        (3, 4, 6, 8, 10, 12, 14, 16),
        (-135.0, -114.2, -72.7, -31.2, 10.4, 51.9, 93.5, 135.0),
        2,
    ),
    "Coolant": ("ВОДА", "°C", (0, 20, 40, 60, 80, 100, 120), (-135, -90, -45, 0, 45, 90, 135), 2),
    "OilTemp": ("МАСЛО", "°C", (0, 20, 40, 60, 80, 100, 120), (-135, -90, -45, 0, 45, 90, 135), 2),
    "Fuel": ("БЕНЗИН", "кг", (0, 68, 136, 204, 272), (-135, -67.5, 0, 67.5, 135), 4),
    "Clock": ("ЧАСЫ", "АЧХ", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "AirPressure": ("ДАВЛ. СЕТИ", "кг/см²", (0, 10, 20, 30, 40, 50), (-135, -81, -27, 27, 81, 135), 2),
    "AirEmergency": ("АВАР. ВОЗД.", "атм", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "OilPressure": ("ДАВЛ. МАСЛА", "кг/см²", (0, 2, 4, 6, 8, 10), (-135, -81, -27, 27, 81, 135), 2),
    "Oxygen": ("КИСЛОРОД", "атм", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "OxygenFlow": ("ПОТОК", "л/м", (0, 2, 4, 6), (-120, -40, 40, 120), 2),
    "RadioDial": ("РСИ-4М", "МГц", (3.7, 4.0, 4.5, 5.0, 5.5, 6.0), (-115, -70, -24, 24, 70, 115), 2),
}

YAK3_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(120, 150, (206, 46, 36))],
    "Rpm": [(4, 65, (64, 158, 74)), (65, 74, (214, 168, 48)), (74, 135, (206, 46, 36))],
    "Boost": [(-52, 21, (64, 158, 74)), (21, 52, (214, 168, 48)), (52, 135, (206, 46, 36))],
    "Coolant": [(0, 90, (64, 158, 74)), (90, 124, (214, 168, 48)), (124, 135, (206, 46, 36))],
    "OilTemp": [(-22, 68, (64, 158, 74)), (68, 112, (214, 168, 48)), (112, 135, (206, 46, 36))],
    "Fuel": [(-135, -98, (206, 46, 36))],
    "AirPressure": [(-135, -81, (206, 46, 36)), (-27, 135, (72, 156, 84))],
    "AirEmergency": [(-135, -75, (206, 46, 36)), (-15, 135, (72, 156, 84))],
    "OilPressure": [(-135, -81, (206, 46, 36)), (-27, 81, (72, 156, 84))],
    "Oxygen": [(-135, -80, (206, 46, 36)), (-45, 135, (66, 154, 198))],
}

VVS_CODES: dict[str, str] = {
    "Airspeed": "УС-800",
    "Altitude": "ВД-12",
    "Climb": "ВР-30",
    "Rpm": "ТЭ-22",
    "Boost": "МВ-16 ×100",
    "Coolant": "ТВЭ-41",
    "OilTemp": "ТУЭ-48",
    "Fuel": "272 кг",
    "AirPressure": "50 атм",
    "Oxygen": "КПА-3БИС",
}

STATIC_POINTERS: dict[str, float] = {
    "AirPressure": 64.0,
    "AirEmergency": 74.0,
    "OilPressure": 18.0,
    "Oxygen": 56.0,
    "OxygenFlow": -18.0,
    "RadioDial": -14.0,
}

# Authentic concise VVS Cyrillic stencil placards (NO fictional museum plaques or US/German legends!)
YAK3_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "ThrottleQuad": ("ГАЗ · ШАГ · СМЕСЬ", "ФОРСАЖ — МАЛЫЙ", 4.2, "dark"),
    "Trim": ("ТРИММЕР Р.В.", "ПИКИР.  —  КАБРИР.", 3.6, "dark"),
    "Flap": ("ЩИТКИ", "УБРАНО · ВЫПУЩЕНО", 3.6, "dark"),
    "Gear": ("ШАССИ", "ПОДНЯТО · ОПУЩЕНО", 3.6, "dark"),
    "OilRad": ("МАСЛОРАДИАТОР", "ОТКР.  —  ЗАКР.", 3.8, "dark"),
    "WaterRad": ("ВОДОРАДИАТОР", "ОТКР.  —  ЗАКР.", 3.8, "dark"),
    "Weapons": ("ОРУЖИЕ", "ПЕРЕЗАРЯДКА", 3.4, "dark"),
    "Radio": ("РСИ-4М", "ПРИЕМ  ·  ПЕРЕДАЧА", 3.8, "dark"),
    "Electrical": ("ЭЛЕКТРОЩИТОК", "ОСВЕЩ · АНО · ПИТО · РАЦИЯ · ОРУЖ · АКК", 4.8, "dark"),
    "Ignition": ("ЗАЖИГАНИЕ", "0 · 1 · 2 · 1+2", 3.2, "dark"),
    "OxygenValve": ("КПА-3БИС", "КИСЛОРОД", 3.0, "blue"),
    "CanopyRelease": ("СБРОС ФОНАРЯ", "ТЯНУТЬ", 3.2, "red"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(YAK3_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(YAK3_PLACARDS, len(ATLAS_SLOTS))})
assert len(ATLAS_SLOTS) <= ATLAS_COLS * ATLAS_COLS

NOTO_FONT = Path(__file__).resolve().parents[2] / "game/assets/fonts/NotoSans-Regular.ttf"


def _load_pil_font(size: int):
    from PIL import ImageFont

    if NOTO_FONT.exists():
        return ImageFont.truetype(str(NOTO_FONT), size)
    from cockpit_card_audit import load_font

    return load_font(size)


def _draw_radial_bezel_shadow(tile, c: float) -> None:
    px = tile.load()
    inv_c = 1.0 / c
    for y in range(ART_PX):
        dy = (y - c) * inv_c
        dy2 = dy * dy
        for x in range(ART_PX):
            dx = (x - c) * inv_c
            r = math.sqrt(dx * dx + dy2)
            if r > 0.74:
                t = min(1.0, (r - 0.74) / 0.26)
                shade = 1.0 - 0.44 * (t * t)
            else:
                shade = 1.0 + 0.05 * (1.0 - r / 0.74)
            bezel_dir = max(0.0, (-dx * 0.35 - dy * 0.85))
            if r > 0.80:
                t2 = min(1.0, (r - 0.80) / 0.20)
                shade *= 1.0 - 0.18 * t2 * bezel_dir
            r0, g0, b0 = px[x, y]
            px[x, y] = (
                max(0, min(255, int(r0 * shade))),
                max(0, min(255, int(g0 * shade))),
                max(0, min(255, int(b0 * shade))),
            )


def generate_yak3_atlas(path: str) -> None:
    """Paint the crisp 2048x2048 7x7 VVS Yak-3 metric dial & placard atlas."""
    from PIL import Image, ImageDraw
    from cockpit_card_audit import WIDE_STRIP_ASPECT, fit_font, letterbox_square, strip_size, wide_strip

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (18, 20, 22))
    fonts = {s: _load_pil_font(s) for s in (15, 16, 18, 20, 22, 24, 26, 28, 30, 34, 36, 38, 42)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(YAK3_DIALS.items()):
        rng = random.Random(idx * 105 + 1944)
        coarse = Image.new("L", (48, 48))
        coarse.putdata([rng.randrange(15, 24) for _ in range(48 * 48)])
        fine = Image.new("L", (160, 160))
        fine.putdata([rng.randrange(0, 5) for _ in range(160 * 160)])
        base_l = coarse.resize((ART_PX, ART_PX), Image.Resampling.BICUBIC)
        fine_l = fine.resize((ART_PX, ART_PX), Image.Resampling.BILINEAR)
        tile = Image.new("RGB", (ART_PX, ART_PX))
        bpx, fpx, tpx = base_l.load(), fine_l.load(), tile.load()
        for yy in range(ART_PX):
            for xx in range(ART_PX):
                v = bpx[xx, yy] + fpx[xx, yy] - 2
                tpx[xx, yy] = (max(10, v - 1), max(12, v + 1), max(13, v + 2))

        draw = ImageDraw.Draw(tile)
        ink = (232, 242, 216)
        muted = (164, 178, 158)
        label, unit, marks, angles, divisions = spec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(54, 62, 66), width=2)
        for a0, a1, col in YAK3_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=10)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 188)), fill=ink, width=8)
            if str(mark):
                if name in {"Airspeed", "Boost"}:
                    fsize, rad_txt = 26, 150
                elif name in {"Fuel", "AirPressure", "OilPressure"}:
                    fsize, rad_txt = 28, 148
                elif len(marks) <= 7:
                    fsize, rad_txt = 36, 150
                else:
                    fsize, rad_txt = 28, 152
                draw.text(dial_pt(angle, rad_txt), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle and divisions > 1:
                    for k in range(1, divisions):
                        sub = angle + (end - angle) * k / divisions
                        is_half = (divisions % 2 == 0 and k == divisions // 2)
                        r_in = 196 if is_half else 206
                        draw.line(
                            (dial_pt(sub, 223), dial_pt(sub, r_in)),
                            fill=ink if is_half else muted,
                            width=5 if is_half else 3,
                        )

        if name not in {"Turn", "Direction", "Compass", "AltitudeThousands"}:
            for sx, sy in ((c - 28, c + 48), (c + 28, c + 48)):
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(46, 52, 56), outline=(86, 92, 96), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(16, 18, 20), width=2)

        if label:
            f_lbl = fonts[22 if len(label) > 8 else 28]
            draw.text((c, 184 if name != "Turn" else 138), label, font=f_lbl, fill=ink, anchor="mm")
        if unit:
            draw.text((c, 326 if name != "Turn" else 202), unit, font=fonts[20], fill=muted, anchor="mm")
        if name in VVS_CODES:
            draw.text((c, 396), VVS_CODES[name], font=fonts[16], fill=(122, 134, 126), anchor="mm")

        if name == "Turn":
            # Authentic VVS ПД-1 Turn-and-Slip dial: top turn-rate indices + bottom curved glass slip tube
            draw.arc((88, 174, 424, 378), 38, 142, fill=(56, 62, 64), width=24)
            draw.arc((88, 174, 424, 378), 39, 141, fill=muted, width=7)
            for xx in (216, 296):
                draw.line((xx, 336, xx, 382), fill=ink, width=6)
            for ang in (-45, -22.5, 0, 22.5, 45):
                r_in = 186 if ang in (-45, 0, 45) else 202
                draw.line((dial_pt(ang, 222), dial_pt(ang, r_in)), fill=ink, width=6)
            draw.polygon([(c, 48), (c - 10, 68), (c + 10, 68)], fill=ink)
            # Stylized aircraft silhouette reference bar
            draw.line((c - 58, c + 12, c + 58, c + 12), fill=muted, width=5)
            draw.line((c, c - 10, c, c + 12), fill=muted, width=5)

        elif name == "Direction":
            # R1-04(b): Authentic Yak-3 hooded rectangular КИ-11 drum compass window (horizontal moving tape)
            draw.rectangle((0, 0, ART_PX, ART_PX), fill=(12, 13, 15))
            # Recessed matte-black rectangular aperture framing horizontal rotating cardinal drum
            draw.rounded_rectangle((48, 148, 464, 344), radius=14, fill=(16, 18, 20), outline=(88, 96, 98), width=6)
            # Horizontal rotating white-on-black cardinal strip markings visible inside the KI-11 drum window
            draw.rectangle((60, 184, 452, 308), fill=(20, 23, 25))
            for tx in range(76, 444, 24):
                h_t = 34 if (tx - 76) % 72 == 0 else 18
                draw.line((tx, 192, tx, 192 + h_t), fill=ink if h_t > 20 else muted, width=4 if h_t > 20 else 2)
                draw.line((tx, 300 - h_t, tx, 300), fill=muted, width=2)
            for lbl, lx in (("30", 104), ("З", 176), ("24", 256), ("Ю", 336), ("18", 408)):
                draw.text((lx, 248), lbl, font=fonts[34], fill=ink, anchor="mm")
            # Iconic vertical central lubber wire & top index triangle
            draw.line((c, 156, c, 336), fill=(224, 230, 204), width=5)
            draw.polygon([(c, 184), (c - 12, 156), (c + 12, 156)], fill=ink)
            draw.text((c, 392), "КИ-11", font=fonts[24], fill=muted, anchor="mm")

        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(66, 74, 76), width=2)
            for ang in (0, 90, 180, 270):
                draw.line((dial_pt(ang, 126), dial_pt(ang, 48)), fill=(112, 124, 116), width=3)
            draw.line((dial_pt(0, 134), dial_pt(0, 42)), fill=(232, 244, 212), width=6)

        elif name == "Altitude":
            draw.rounded_rectangle((c + 56, c - 26, c + 144, c + 26), radius=8, fill=(32, 38, 42), outline=muted, width=3)
            draw.text((c + 100, c), "760", font=fonts[20], fill=ink, anchor="mm")

        if name in STATIC_POINTERS:
            ang_park = STATIC_POINTERS[name]
            px1, py1 = dial_pt(ang_park, 174)
            px0, py0 = dial_pt(ang_park + 180, 36)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 40, 42), outline=ink, width=3)
        elif name == "Clock":
            for ang, r_l, w_l in ((306.0, 118, 10), (70.0, 166, 7), (18.0, 190, 3)):
                draw.line((c, c, *dial_pt(ang, r_l)), fill=ink, width=w_l)
            draw.ellipse((c - 13, c - 13, c + 13, c + 13), fill=(36, 40, 42), outline=ink, width=3)
            draw.ellipse((c - 50, c + 42, c + 50, c + 142), outline=muted, width=3)
            draw.line((c, c + 92, c + 20, c + 66), fill=ink, width=4)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    for name, (l1, l2, aspect, style) in YAK3_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        bg_map = {
            "dark": (24, 27, 30),
            "red": (124, 28, 22),
            "blue": (46, 102, 134),
        }
        fg_map = {
            "dark": ((234, 240, 224), (178, 188, 176), (134, 144, 150)),
            "red": ((248, 242, 232), (228, 208, 198), (220, 200, 190)),
            "blue": ((238, 244, 248), (206, 224, 236), (180, 206, 222)),
        }
        bg = bg_map[style]
        fg1, fg2, brd = fg_map[style]
        strip = Image.new("RGB", (w_px, h_px), bg)
        d = ImageDraw.Draw(strip)
        d.rounded_rectangle((8, 8, w_px - 8, h_px - 8), radius=12, outline=brd, width=5)
        for rx, ry in ((24, 24), (w_px - 24, 24), (24, h_px - 24), (w_px - 24, h_px - 24)):
            d.ellipse((rx - 7, ry - 7, rx + 7, ry + 7), fill=brd, outline=(18, 20, 22), width=2)
        f1 = fit_font(_load_pil_font, d, l1, max(18, int(h_px * 0.31)), w_px - 88)
        f2 = fit_font(_load_pil_font, d, l2, max(14, int(h_px * 0.21)), w_px - 88)
        d.text((w_px * 0.5, h_px * 0.34), l1, font=f1, fill=fg1, anchor="mm")
        d.line((44, h_px * 0.56, w_px - 44, h_px * 0.56), fill=brd, width=2)
        d.text((w_px * 0.5, h_px * 0.76), l2, font=f2, fill=fg2, anchor="mm")
        if aspect >= WIDE_STRIP_ASPECT:
            strip = wide_strip(_load_pil_font, (w_px, h_px), l1, l2, strip.getpixel((0, 0)), fg1, brd)
        paste_tile(slot, letterbox_square(strip, strip.getpixel((0, 0))))

    Path(path).parent.mkdir(parents=True, exist_ok=True)
    atlas.save(path)


def generate_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize seamless 512x512 procedural VVS A-14 Steel-Grey, matte crinkle, steel, rubber & tread PBR maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(1944003)
    n = 512

    def _tile_noise(scale: int) -> np.ndarray:
        grid = rng.normal(0.0, 1.0, (scale, scale)).astype(np.float32)
        img = Image.fromarray(((grid - grid.min()) / max(1e-5, grid.max() - grid.min()) * 255).astype(np.uint8))
        up = np.asarray(img.resize((n, n), Image.Resampling.BICUBIC), dtype=np.float32) / 255.0
        return up - up.mean()

    def _height_to_normal(h: np.ndarray, strength: float) -> np.ndarray:
        dx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * 0.5 * strength
        dy = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) * 0.5 * strength
        nz = np.ones_like(h)
        nx, ny = -dx, dy
        inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
        rgb = np.stack([(nx * inv * 0.5 + 0.5), (ny * inv * 0.5 + 0.5), (nz * inv * 0.5 + 0.5)], axis=-1)
        return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)

    # 1. Deep Matte Charcoal-Black Crinkle Enamel (#202427) for main panel & port switchboard
    crinkle_h = 0.55 * _tile_noise(160) + 0.35 * _tile_noise(96) + 0.20 * _tile_noise(32)
    crinkle_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_albedo[..., 0] = np.clip(32 + crinkle_h * 18, 18, 54)
    crinkle_albedo[..., 1] = np.clip(35 + crinkle_h * 18, 20, 58)
    crinkle_albedo[..., 2] = np.clip(38 + crinkle_h * 20, 22, 62)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.0)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(186 + crinkle_h * 26, 146, 232)
    crinkle_orm[..., 2] = 16

    # 2. Authentic Weathered Neutral Matte VVS A-14 Steel-Grey Enamel (#62696c) for cabin tub, walls & floor (R1-08)
    metal_h = 0.24 * _tile_noise(128) + 0.44 * _tile_noise(32) + 0.32 * _tile_noise(12)
    metal_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    metal_albedo[..., 0] = np.clip(96 + metal_h * 18, 70, 126)
    metal_albedo[..., 1] = np.clip(103 + metal_h * 18, 76, 132)
    metal_albedo[..., 2] = np.clip(106 + metal_h * 19, 80, 136)
    metal_nrm = _height_to_normal(metal_h, 1.35)
    metal_orm = np.zeros((n, n, 3), dtype=np.uint8)
    metal_orm[..., 0] = 255
    metal_orm[..., 1] = np.clip(178 + metal_h * 26, 144, 224)
    metal_orm[..., 2] = 18

    # 3. Authentic VVS A-14 Satin Structural Frames, Crash Arch, Windscreen Arch & Rollover Hoop (#666e72)
    frame_h = 0.22 * _tile_noise(96) + 0.40 * _tile_noise(24)
    frame_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    frame_albedo[..., 0] = np.clip(100 + frame_h * 18, 74, 128)
    frame_albedo[..., 1] = np.clip(108 + frame_h * 18, 82, 136)
    frame_albedo[..., 2] = np.clip(112 + frame_h * 19, 86, 142)
    frame_nrm = _height_to_normal(frame_h, 1.20)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(146 + frame_h * 24, 112, 192)
    frame_orm[..., 2] = 36

    # 4. Brushed Satin Aircraft Aluminum / Steel
    yy, xx = np.mgrid[0:n, 0:n]
    streak = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (16, 128)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    steel_h = 0.55 * streak + 0.35 * _tile_noise(128) + 0.10 * _tile_noise(24)
    steel_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    steel_albedo[..., 0] = np.clip(146 + steel_h * 30, 96, 186)
    steel_albedo[..., 1] = np.clip(150 + steel_h * 30, 100, 190)
    steel_albedo[..., 2] = np.clip(148 + steel_h * 30, 98, 188)
    steel_nrm = _height_to_normal(steel_h, 1.65)
    steel_orm = np.zeros((n, n, 3), dtype=np.uint8)
    steel_orm[..., 0] = 255
    steel_orm[..., 1] = np.clip(102 + steel_h * 32, 66, 154)
    steel_orm[..., 2] = 195

    # 5. Ribbed Matte Black Rubber
    rib = 0.35 * np.sin(yy * (math.tau * 24.0 / n)).astype(np.float32)
    rub_h = rib + 0.45 * _tile_noise(128) + 0.20 * _tile_noise(48)
    rub_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    rub_albedo[..., 0] = np.clip(26 + rub_h * 12, 14, 44)
    rub_albedo[..., 1] = np.clip(28 + rub_h * 12, 16, 46)
    rub_albedo[..., 2] = np.clip(29 + rub_h * 12, 16, 48)
    rub_nrm = _height_to_normal(rub_h, 2.5)
    rub_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rub_orm[..., 0] = 255
    rub_orm[..., 1] = np.clip(214 + rub_h * 20, 184, 246)
    rub_orm[..., 2] = 4

    # 6. Diamond-Tread Non-Slip Aluminum Heel Plate (CKP-07 foot troughs)
    u_d = (xx / n * 14.0) % 1.0 - 0.5
    v_d = (yy / n * 14.0) % 1.0 - 0.5
    d1 = np.exp(-((u_d + v_d) * 5.5) ** 2 - ((u_d - v_d) * 1.9) ** 2)
    d2 = np.exp(-(((u_d + 0.5) % 1.0 - 0.5 - ((v_d + 0.5) % 1.0 - 0.5)) * 5.5) ** 2
                - (((u_d + 0.5) % 1.0 - 0.5 + ((v_d + 0.5) % 1.0 - 0.5)) * 1.9) ** 2)
    tread_h = 0.65 * np.maximum(d1, d2) + 0.25 * _tile_noise(64)
    tread_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    tread_albedo[..., 0] = np.clip(112 + tread_h * 44, 80, 174)
    tread_albedo[..., 1] = np.clip(120 + tread_h * 44, 88, 182)
    tread_albedo[..., 2] = np.clip(124 + tread_h * 44, 92, 186)
    tread_nrm = _height_to_normal(tread_h, 3.2)
    tread_orm = np.zeros((n, n, 3), dtype=np.uint8)
    tread_orm[..., 0] = 255
    tread_orm[..., 1] = np.clip(138 - tread_h * 34, 84, 176)
    tread_orm[..., 2] = np.clip(128 + tread_h * 68, 96, 210)

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_albedo, crinkle_nrm, crinkle_orm),
        ("metal", metal_albedo, metal_nrm, metal_orm),
        ("frame", frame_albedo, frame_nrm, frame_orm),
        ("steel", steel_albedo, steel_nrm, steel_orm),
        ("rubber", rub_albedo, rub_nrm, rub_orm),
        ("tread", tread_albedo, tread_nrm, tread_orm),
    ):
        p_a = str(tmp_dir / f"{key}_alb.png")
        p_n = str(tmp_dir / f"{key}_nrm.png")
        p_o = str(tmp_dir / f"{key}_orm.png")
        Image.fromarray(alb, "RGB").save(p_a)
        Image.fromarray(nrm, "RGB").save(p_n)
        Image.fromarray(orm, "RGB").save(p_o)
        out[key] = (p_a, p_n, p_o)
    return out
