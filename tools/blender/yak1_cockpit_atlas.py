"""Authentic 1941-42 Yakovlev Yak-1 (Series 1-69, Klimov M-105PA) cockpit dial/placard
atlas and seamless PBR surface maps (Spec 0150, Protected ADR-0015).

Pure Python (PIL + numpy) so it runs outside Blender via ``build_yak1_cockpit.py --gen-maps-dir``.
Dial scales are calibrated 1:1 to ``FighterCockpit.cs`` ``Fit.VvsFighter`` sweeps.
"""

from __future__ import annotations

import math
import random
from pathlib import Path

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
ART_PX = 512

# (title, unit, marks, angles_cw_from_12, minor_divisions)
YAK1_DIALS: dict[str, tuple] = {
    # FighterCockpit.cs Fit.VvsFighter: US-800 50..800 km/h
    "Airspeed": (
        "СКОРОСТЬ", "KM/Ч · УС-800",
        (50, 100, 150, 200, 300, 400, 500, 600, 700, 800),
        (-144, -132, -116, -96, -54, -12, 30, 72, 112, 150),
        5,
    ),
    # Contract-parked hidden slots (real Yak-1 Series 1-69 has NO AGP-2 horizon or VR-30 VSI)
    "Horizon": ("", "", (), (), 1),
    "Climb": ("", "", (), (), 1),
    # VD-12 metric altimeter (100 m main needle + 1000 m inset sub-dial)
    "Altitude": ("ВЫСОТА", "100 М · ВД-12", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "КМ", tuple(range(10)), tuple(range(0, 360, 36)), 2),
    # KI-11 top-center magnetic compass bezel & rotating card
    "Direction": ("КОМПАС", "КИ-11", (), (), 1),
    "Compass": (
        "", "",
        ("С", "3", "6", "В", "12", "15", "Ю", "21", "24", "З", "30", "33"),
        tuple(range(0, 360, 30)),
        3,
    ),
    # UP-2 Turn & Slip indicator (center of 3x3 board)
    "Turn": ("ПОВОРОТ", "Л          П", (), (), 1),
    # TE-22 Klimov M-105PA tachometer (Linear 0..3500 RPM -> -135..+135 deg)
    "Rpm": (
        "ОБОРОТЫ", "ОБ/МИН ×100",
        (0, 5, 10, 15, 20, 25, 30, 35),
        tuple(-135.0 + 270.0 * k / 7.0 for k in range(8)),
        5,
    ),
    # MV-12 Boost gauge (Linear 300..1600 mmHg -> -135..+135 deg)
    "Boost": (
        "НАДДУВ", "ММ РТ СТ ×100",
        (3, 5, 7, 9, 11, 13, 15, 16),
        tuple(-135.0 + 270.0 * (m * 100.0 - 300.0) / 1300.0 for m in (3, 5, 7, 9, 11, 13, 15, 16)),
        2,
    ),
    # TVE-41 Coolant temp (Linear 0..120 C -> -135..+135 deg, distinct 6-mark scale from EM-3 oil temp, R1-11)
    "Coolant": (
        "Т° ВОДЫ", "°C · ТВЭ-41",
        (20, 40, 60, 80, 100, 120),
        (-90, -45, 0, 45, 90, 135),
        2,
    ),
    # EM-3 / TUE-48 Oil temp (Linear 0..120 C -> -135..+135 deg, distinct 5-mark scale + lower oil-press band, R1-11)
    "OilTemp": (
        "Т° МАСЛА", "ЭМ-3 · °C",
        (0, 30, 60, 90, 120),
        (-135, -67.5, 0, 67.5, 135),
        3,
    ),
    # Auxiliary static oil pressure (kg/cm2)
    "OilPressure": (
        "ДАВЛ МАСЛА", "КГ/СМ²",
        (0, 2, 4, 6, 8, 10),
        (-135, -81, -27, 27, 81, 135),
        2,
    ),
    # Fuel gauge (Linear 0..1 -> -135..+135 deg, 408 L total)
    "Fuel": (
        "БЕНЗИН", "Л · 408",
        (0, 100, 200, 300, 408),
        (-135.0, -68.8, -2.6, 63.5, 135.0),
        2,
    ),
    # Port sidewall pneumatic bottle pressure gauge (0..80 atm)
    "AirPressure": (
        "ВОЗДУХ", "АТМ",
        (0, 20, 40, 60, 80),
        (-135, -67.5, 0, 67.5, 135),
        4,
    ),
    # AChS-1 aviation chronograph (bottom-left of 3x3 board)
    "Clock": ("АЧС-1", "", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    # Starboard KPA-3bis twin oxygen gauges (supply pressure & altitude flow)
    "OxygenSupply": ("КИСЛОРОД", "АТМ", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "OxygenFlow": ("ВЫСОТА", "КМ · КПА", (0, 2, 4, 6, 8, 10), (-130, -78, -26, 26, 78, 130), 2),
    # PBP-1 left-side brushed silver circular range/wingspan drum scale
    "Pbp1Drum": (
        "БАЗА", "М",
        (10, 12, 15, 18, 20, 25, 30),
        (-135, -90, -45, 0, 45, 90, 135),
        2,
    ),
}

YAK1_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(102, 150, (186, 46, 36))],
    "Rpm": [(4, 62, (62, 142, 68)), (62, 73, (198, 156, 46)), (73, 135, (186, 46, 36))],
    "Boost": [(-52, 10, (62, 142, 68)), (10, 31, (198, 156, 46)), (31, 135, (186, 46, 36))],
    "Coolant": [(0, 90, (62, 142, 68)), (90, 124, (198, 156, 46)), (124, 135, (186, 46, 36))],
    "OilTemp": [(0, 68, (62, 142, 68)), (68, 102, (198, 156, 46)), (102, 135, (186, 46, 36))],
    "OilPressure": [(-27, 40, (62, 142, 68)), (-135, -65, (186, 46, 36))],
    "Fuel": [(-135, -96, (186, 46, 36))],
    "AirPressure": [(-15, 85, (62, 142, 68))],
    "OxygenSupply": [(-135, -90, (186, 46, 36)), (-45, 135, (58, 132, 174))],
    "OxygenFlow": [(-78, 78, (58, 132, 174))],
}

STATIC_POINTERS: dict[str, float] = {
    "OilPressure": 14.0,
    "AirPressure": 34.0,
    "OxygenSupply": 62.0,
    "OxygenFlow": -42.0,
}

# Authentic subtle Soviet Cyrillic stencil plates (NO fake museum plaques, NO bright white sticker borders)
YAK1_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Electrical": ("СЕТЬ · АНО · ПИТО · ПРИЦ", "ВКЛ / ВЫКЛ", 5.1, "dark"),
    "FuelCock": ("БЕНЗО-КРАН", "ОТКР · ЗАКР", 3.25, "dark"),
    "Power": ("ГАЗ · ШАГ · ВЫСОТ", "МАЛЫЙ · ФОРСАЖ", 4.0, "dark"),
    "Pneumatic": ("ШАССИ · ЩИТКИ", "УБР · НЕЙТР · ВЫП", 3.9, "dark"),
    "Trim": ("ТРИММЕР", "КАБРИР · ПИКИР", 3.6, "dark"),
    "StartAir": ("ЗАПУСК МОТОРА", "ОТКР · ЗАКР", 4.0, "dark"),
    "WaterRad": ("ВОДОРАДИАТОР", "ОТКР · ЗАКР", 4.5, "dark"),
    "OilRad": ("МАСЛОРАДИАТОР", "ОТКР · ЗАКР", 4.1, "dark"),
    "Magneto": ("МАГНЕТО", "0 · 1 · 2 · 1+2", 2.8, "dark"),
    "GearLamps": ("ШАССИ", "УБР · ВЫП", 2.93, "dark"),
    "Oxygen": ("КПА-3бис", "КИСЛОРОД", 3.86, "dark"),
    "Radio": ("РСИ-4", "ПРИЕМ · ПЕРЕД", 2.40, "dark"),
    "FirstAid": ("АПТЕЧКА", "ПЕРВАЯ ПОМОЩЬ", 2.20, "dark"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(YAK1_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(YAK1_PLACARDS, len(ATLAS_SLOTS))})
assert len(ATLAS_SLOTS) <= ATLAS_COLS * ATLAS_COLS, f"Atlas overflow: {len(ATLAS_SLOTS)}"


def _load_pil_font(size: int):
    from cockpit_card_audit import load_font
    return load_font(size)


def _draw_radial_bezel_shadow(tile, c: float, dark_bg: bool = True) -> None:
    px = tile.load()
    inv_c = 1.0 / c
    for y in range(ART_PX):
        dy = (y - c) * inv_c
        dy2 = dy * dy
        for x in range(ART_PX):
            dx = (x - c) * inv_c
            r = math.sqrt(dx * dx + dy2)
            if r > 0.76:
                t = min(1.0, (r - 0.76) / 0.24)
                shade = 1.0 - (0.46 if dark_bg else 0.30) * (t * t)
            else:
                shade = 1.0 + 0.03 * (1.0 - r / 0.76)
            bezel_dir = max(0.0, (-dx * 0.35 - dy * 0.85))
            if r > 0.80:
                t2 = min(1.0, (r - 0.80) / 0.20)
                shade *= 1.0 - 0.20 * t2 * bezel_dir
            r0, g0, b0 = px[x, y]
            px[x, y] = (
                max(0, min(255, int(r0 * shade))),
                max(0, min(255, int(g0 * shade))),
                max(0, min(255, int(b0 * shade))),
            )


def generate_yak1_atlas(path: str) -> None:
    """Paint the 2048x2048 7x7 VVS Yak-1 Series 1-69 dial & stencil placard atlas."""
    from PIL import Image, ImageDraw
    from cockpit_card_audit import WIDE_STRIP_ASPECT, fit_font, letterbox_square, strip_size, wide_strip

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (16, 18, 20))
    fonts = {s: _load_pil_font(s) for s in (15, 16, 18, 20, 22, 24, 26, 28, 30, 32, 34, 36, 42)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(YAK1_DIALS.items()):
        is_silver = name == "Pbp1Drum"
        rng = random.Random(idx * 179 + 1941)
        coarse = Image.new("L", (48, 48))
        coarse.putdata([rng.randrange(188, 212) if is_silver else rng.randrange(14, 22) for _ in range(48 * 48)])
        fine = Image.new("L", (160, 160))
        fine.putdata([rng.randrange(0, 12) if is_silver else rng.randrange(0, 5) for _ in range(160 * 160)])
        base_l = coarse.resize((ART_PX, ART_PX), Image.Resampling.BICUBIC)
        fine_l = fine.resize((ART_PX, ART_PX), Image.Resampling.BILINEAR)
        tile = Image.new("RGB", (ART_PX, ART_PX))
        bpx, fpx, tpx = base_l.load(), fine_l.load(), tile.load()
        for yy in range(ART_PX):
            for xx in range(ART_PX):
                v = bpx[xx, yy] + fpx[xx, yy] - (6 if is_silver else 2)
                if is_silver:
                    tpx[xx, yy] = (max(140, min(230, v)), max(142, min(232, v + 1)), max(140, min(228, v - 2)))
                else:
                    tpx[xx, yy] = (max(9, v), max(10, v + 1), max(11, v + 2))

        draw = ImageDraw.Draw(tile)
        ink = (28, 30, 32) if is_silver else (228, 236, 212)
        muted = (84, 88, 90) if is_silver else (154, 168, 152)
        label, unit, marks, angles, divisions = spec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(110, 114, 116) if is_silver else (48, 52, 56), width=2)
        for a0, a1, col in YAK1_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=10)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 186)), fill=ink, width=8)
            fsize = 36 if len(marks) <= 7 else (28 if len(marks) <= 10 else 24)
            num_r = 148 if len(marks) <= 10 else 156
            draw.text(dial_pt(angle, num_r), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle and divisions > 1:
                    for k in range(1, divisions):
                        sub = angle + (end - angle) * k / divisions
                        is_half = (divisions % 2 == 0 and k == divisions // 2)
                        r_in = 196 if is_half else 208
                        draw.line(
                            (dial_pt(sub, 223), dial_pt(sub, r_in)),
                            fill=ink if is_half else muted,
                            width=4 if is_half else 3,
                        )

        if name not in {"Horizon", "Climb", "Direction", "Compass", "AltitudeThousands", "Pbp1Drum"}:
            for sx, sy in ((c - 26, c + 52), (c + 26, c + 52)):
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(42, 46, 50), outline=(76, 80, 84), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(14, 16, 18), width=2)

        if label:
            f_lbl = fonts[22 if len(label) > 10 else 26]
            draw.text((c, 186), label, font=f_lbl, fill=ink, anchor="mm")
        if unit:
            draw.text((c, 326), unit, font=fonts[18 if len(unit) > 10 else 22], fill=muted, anchor="mm")

        if name == "Turn":
            # Authentic Soviet UP-2 turn-and-slip: miniature aircraft bar + curved glass ball raceway
            draw.arc((88, 178, 424, 382), 38, 142, fill=(54, 58, 62), width=24)
            draw.arc((88, 178, 424, 382), 39, 141, fill=muted, width=7)
            for xx in (216, 296):
                draw.line((xx, 340, xx, 386), fill=ink, width=6)
            for ang in (-45, -22.5, 0, 22.5, 45):
                r_in = 188 if ang in (-45, 0, 45) else 204
                draw.line((dial_pt(ang, 222), dial_pt(ang, r_in)), fill=ink, width=5)
            # Stylized horizon wing silhouette
            draw.line((c - 86, c + 4, c + 86, c + 4), fill=muted, width=4)
        elif name == "Direction":
            # KI-11 top-center compass drum-window housing (authentic rectangular reading cutout, R1-11)
            draw.rounded_rectangle((c - 135, c - 90, c + 135, c + 22), radius=14,
                                   fill=(14, 16, 18), outline=muted, width=4)
            draw.line((c, c - 86, c, c + 18), fill=(224, 180, 56), width=5)
            draw.text((c, c + 78), "КИ-11", font=fonts[24], fill=muted, anchor="mm")
        elif name == "OilTemp":
            # Distinct lower EM-3 triple-engine gauge decorative sub-bar (visually distinct from TVE-41 water temp)
            draw.arc((c - 138, c - 138, c + 138, c + 138), 35, 145, fill=(140, 146, 138), width=5)
            draw.text((c, c + 126), "ДАВЛ", font=fonts[16], fill=muted, anchor="mm")
        elif name == "Compass":
            draw.ellipse((c - 124, c - 124, c + 124, c + 124), outline=(72, 78, 80), width=3)
            for off in (-18, 18):
                draw.line((c + off, c - 120, c + off, c + 120), fill=(166, 178, 158), width=4)
            draw.line((c - 56, c, c + 56, c), fill=(116, 124, 118), width=3)
            draw.polygon([(c, c - 126), (c - 10, c - 106), (c + 10, c - 106)], fill=ink)
        elif name == "Altitude":
            draw.rounded_rectangle((c + 56, c - 24, c + 144, c + 24), radius=7,
                                   fill=(26, 30, 32), outline=muted, width=3)
            draw.text((c + 100, c), "760", font=fonts[20], fill=ink, anchor="mm")
        elif name == "Pbp1Drum":
            draw.ellipse((c - 72, c - 72, c + 72, c + 72), fill=(68, 72, 74), outline=(34, 36, 38), width=4)
            draw.ellipse((c - 32, c - 32, c + 32, c + 32), fill=(158, 162, 164), outline=(42, 44, 46), width=3)

        if name in STATIC_POINTERS:
            pa = STATIC_POINTERS[name]
            px1, py1 = dial_pt(pa, 176)
            px0, py0 = dial_pt(pa + 180, 38)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(32, 36, 38), outline=ink, width=3)
        elif name == "Clock":
            for ang, r_l, w_l in ((306.0, 120, 10), (68.0, 168, 7), (18.0, 192, 3)):
                draw.line((c, c, *dial_pt(ang, r_l)), fill=ink, width=w_l)
            draw.ellipse((c - 13, c - 13, c + 13, c + 13), fill=(32, 36, 38), outline=ink, width=3)
            draw.ellipse((c - 48, c + 44, c + 48, c + 140), outline=muted, width=3)
            draw.line((c, c + 92, c + 20, c + 68), fill=ink, width=4)

        _draw_radial_bezel_shadow(tile, c, dark_bg=not is_silver)
        paste_tile(idx, tile)

    # Subtle authentic stamped dark anodized Cyrillic plates (NO thick bright white sticker frames)
    for name, (l1, l2, aspect, _style) in YAK1_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        bg = (22, 24, 26)
        fg1, fg2, brd = (214, 218, 206), (154, 162, 152), (72, 78, 82)
        strip = Image.new("RGB", (w_px, h_px), bg)
        d = ImageDraw.Draw(strip)
        d.rounded_rectangle((6, 6, w_px - 6, h_px - 6), radius=8, outline=brd, width=3)
        for rx, ry in ((20, 20), (w_px - 20, 20), (20, h_px - 20), (w_px - 20, h_px - 20)):
            d.ellipse((rx - 5, ry - 5, rx + 5, ry + 5), fill=(88, 92, 96), outline=(14, 16, 18), width=2)
        f1 = fit_font(_load_pil_font, d, l1, max(19, int(h_px * 0.34)), w_px - 76)
        f2 = fit_font(_load_pil_font, d, l2, max(14, int(h_px * 0.22)), w_px - 76)
        d.text((w_px * 0.5, h_px * 0.34), l1, font=f1, fill=fg1, anchor="mm")
        d.line((28, h_px * 0.56, w_px - 28, h_px * 0.56), fill=(58, 62, 66), width=2)
        d.text((w_px * 0.5, h_px * 0.77), l2, font=f2, fill=fg2, anchor="mm")
        if aspect >= WIDE_STRIP_ASPECT:
            strip = wide_strip(_load_pil_font, (w_px, h_px), l1, l2, strip.getpixel((0, 0)), fg1, brd)
        paste_tile(slot, letterbox_square(strip, strip.getpixel((0, 0))))

    Path(path).parent.mkdir(parents=True, exist_ok=True)
    atlas.save(path)


def generate_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize clean seamless 512x512 Soviet VVS Yak-1 PBR surface maps (albedo, normal, ORM).

    Eliminates diagonal corduroy wall moire (CKP-07) and harsh striped rubber maps, adding
    authentic stitched brown leather, braided olive grip cord, olive-khaki metal, and wood grain.
    """
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(19412)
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

    def _pack(alb_rgb: tuple[float, float, float], h: np.ndarray, amp: float,
              nrm_s: float, rough_base: float, rough_amp: float, met: int,
              lo: int = 12, hi: int = 230):
        alb = np.zeros((n, n, 3), dtype=np.uint8)
        for ch in range(3):
            alb[..., ch] = np.clip(alb_rgb[ch] + h * amp, lo, hi)
        orm = np.zeros((n, n, 3), dtype=np.uint8)
        orm[..., 0] = 255
        orm[..., 1] = np.clip(rough_base + h * rough_amp, 70, 245)
        orm[..., 2] = met
        return alb, _height_to_normal(h, nrm_s), orm

    # 1. Matte Crinkle Black Instrument Panel (#1b1d1f)
    crinkle_h = 0.52 * _tile_noise(140) + 0.32 * _tile_noise(72) + 0.16 * _tile_noise(24)
    crinkle = _pack((26, 28, 30), crinkle_h, 16.0, 2.4, 184, 24, 18, 12, 52)

    # 2. Matte Weathered Soviet A-14 Steel Grey-Blue (#666c70, neutral steel-grey, NOT royal blue, R1-10)
    a14_h = 0.34 * _tile_noise(96) + 0.40 * _tile_noise(32) + 0.26 * _tile_noise(12)
    a14 = _pack((102, 108, 112), a14_h, 14.0, 1.35, 168, 18, 28, 70, 148)

    # 3. Welded KhMA Tubular Steel Truss (weathered satin A-14 painted steel tubes)
    tube_h = 0.34 * _tile_noise(96) + 0.40 * _tile_noise(28) + 0.26 * _tile_noise(10)
    tubular = _pack((108, 114, 118), tube_h, 14.0, 1.35, 144, 16, 48, 74, 156)

    # 4. Matte Dark Anti-Glare Forward Cowl Hood (#24282b)
    frame_h = 0.36 * _tile_noise(96) + 0.38 * _tile_noise(32) + 0.26 * _tile_noise(12)
    frame = _pack((36, 40, 44), frame_h, 12.0, 1.35, 174, 18, 24, 20, 64)

    # 5. Clean Smooth Matte A-14 Interior Sidewall Backing (NO corduroy moire, neutral A-14 steel grey!)
    wall_h = 0.34 * _tile_noise(96) + 0.40 * _tile_noise(28) + 0.26 * _tile_noise(10)
    wall = _pack((94, 100, 104), wall_h, 12.0, 1.30, 194, 16, 10, 66, 136)

    # 6. Authentic Olive-Khaki Painted Metal (PBP-1 reflector body, radiator valves)
    olive_h = 0.36 * _tile_noise(96) + 0.38 * _tile_noise(32) + 0.26 * _tile_noise(12)
    olive = _pack((78, 86, 60), olive_h, 14.0, 1.35, 156, 20, 34, 46, 118)

    # 7. Warm Chestnut/Saddle-Brown Stitched Leather (bright enough so quilted seatback ribs read cleanly in shadow, R1-12)
    lth_h = 0.34 * _tile_noise(84) + 0.42 * _tile_noise(28) + 0.24 * _tile_noise(10)
    leather = _pack((108, 69, 46), lth_h, 20.0, 1.50, 164, 22, 4, 48, 152)

    # 8. Braided Olive-Drab Grip Cord Wrap (spade control stick & curved panel arch grips)
    yy = np.linspace(0, math.tau * 22.0, n, endpoint=False, dtype=np.float32)[:, None]
    xx = np.linspace(0, math.tau * 6.0, n, endpoint=False, dtype=np.float32)[None, :]
    cord_h = 0.48 * np.sin(yy + 0.35 * np.sin(xx)) + 0.26 * _tile_noise(64) + 0.16 * _tile_noise(20)
    cord = _pack((76, 80, 62), cord_h, 16.0, 1.9, 212, 16, 4, 42, 114)

    # 9. Lacquered Birch/Walnut Wood (mechanical gun-cocking handles)
    grain = np.sin(np.linspace(0, math.tau * 10.0, n, endpoint=False, dtype=np.float32)[None, :] + 3.0 * _tile_noise(12))
    wood_h = 0.35 * grain + 0.40 * _tile_noise(96) + 0.25 * _tile_noise(24)
    wood = _pack((118, 76, 44), wood_h, 22.0, 1.40, 136, 18, 2, 64, 164)

    # 10. Fine Matte Black Rubber (boot, grommets, throttle grip)
    rub_h = 0.38 * _tile_noise(96) + 0.40 * _tile_noise(32) + 0.22 * _tile_noise(12)
    rubber = _pack((28, 30, 32), rub_h, 12.0, 1.2, 206, 18, 4, 14, 48)

    maps = {
        "crinkle": crinkle, "a14": a14, "tubular": tubular, "frame": frame,
        "wall": wall, "olive": olive, "leather": leather, "cord": cord,
        "wood": wood, "rubber": rubber,
    }
    out = {}
    for key, (alb, nrm, orm) in maps.items():
        p_a = str(tmp_dir / f"{key}_alb.png")
        p_n = str(tmp_dir / f"{key}_nrm.png")
        p_o = str(tmp_dir / f"{key}_orm.png")
        Image.fromarray(alb, "RGB").save(p_a)
        Image.fromarray(nrm, "RGB").save(p_n)
        Image.fromarray(orm, "RGB").save(p_o)
        out[key] = (p_a, p_n, p_o)
    return out
