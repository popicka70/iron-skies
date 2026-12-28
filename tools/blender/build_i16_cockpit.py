"""Build the showcase Polikarpov I-16 Type 24 ("Ishak") hero 3D open cockpit (Spec 0117).

Refitted directly to `i16_lod0.glb` exterior BVHs (`FuselageFront`, `FuselageCenter`,
`FuselageRear`, `Canopy`) with zero exterior hull penetration and zero floating parts:
- Authentic wooden birch-plywood monocoque (`shpon`) cabin shell with curved laminated
  wood stringer ribs, A-14 steel-grey floor pan, channel ribs, torque tunnel, forward
  firewall, aft bulkhead, and iconic padded brown leather open-cockpit coaming rim &
  headrest bolster over an 8.5 mm armoured steel seat backrest.
- Authentic open-cockpit 2-bay wrap-around windscreen (`ArmourPane` flat center pane,
  `QuarterPanes` forward side cheeks, `HoodPane` aft wrap-around slipstream bay) ending
  cleanly open ahead of the pilot's head with completely unobstructed open sky overhead,
  framed by thin swept A-14 U-channel arches & mullions hugging exterior `Canopy` < 4 mm.
- Centered PAK-1 VVS reflector gunsight on the pilot eye boreline (`ReflectorPane`
  UV-mapped for `cockpit_gunsight.gdshader`), corner-ear clips, folded sun filter, and
  clear -2.26 deg over-nose view.
- 2048x2048 7x7 VVS metric Shvetsov M-63 dial & placard atlas calibrated 1:1 to
  `FighterCockpit.cs` `Fit.VvsFighter` (US-800 50-800 km/h, AGP-2 horizon + slip ball,
  VR-30 +-30 m/s, VD-12 100m/km altimeter, KI-11 compass, TE-22 0-3500 RPM, MV-16
  300-1600 mmHg boost, live TCT-9 0-300 C radial cylinder head temp via `NeedleCoolant`,
  TUE-48 0-120 C oil temp, 0-192 kg fuel, AChS-1 clock, EM-10 oil pressure, 50 atm air).
- Iconic starboard-sidewall manual cable undercarriage hand-crank (`GearLever`), port
  M-63 triple throttle/prop/mixture quadrant, spoked `ElevatorTrimWheel`, mechanical
  `FlapLever`, radial cowl-shutter wheel, I-16 `ControlColumn`, and cast VVS pedals.
- 512x512 seamless procedural PBR albedo + normal + ORM maps (crinkle black, birch
  plywood, A-14 steel grey, brushed steel, stitched brown leather, vulcanized rubber)
  + baked vertex `ContactAO`.

100% original geometry & procedural textures (Protected ADR-0015).
"""

from __future__ import annotations

import argparse
import math
import random
import subprocess
import sys
import tempfile
from pathlib import Path

_GEN_MAPS_MODE = "--gen-maps-dir" in sys.argv
if not _GEN_MAPS_MODE:
    import bmesh
    import bpy
    from mathutils import Matrix, Vector
    from mathutils.bvhtree import BVHTree

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from aircraft_common import (  # noqa: E402
        box,
        cylinder,
        cylinder_between,
        export_glb,
        image_material,
        join_cockpit_meshes,
        material,
        mesh_object,
        new_collection,
        reset_scene,
        tube_from_points,
    )
    from build_bf109_cockpit import (  # noqa: E402
        cable_loom,
        knurled_handwheel,
    )
    from build_i16 import (  # noqa: E402
        ARMOUR_HW_BOT,
        ARMOUR_HW_TOP,
        ARMOUR_Y_BOT,
        ARMOUR_Y_TOP,
        ARMOUR_Z_BOT,
        ARMOUR_Z_TOP,
        WS_AFT_Y,
        WS_FOOT_Y,
        WS_MID_Y,
        interp_windscreen,
        windscreen_ring,
    )
    from build_me262_cockpit import (  # noqa: E402
        hinged_sun_filter,
        rivet_polyline,
        tier2_instrument,
    )
    from build_spitfire_cockpit import bake_contact_ao  # noqa: E402
    from cockpit_card_audit import (  # noqa: E402
        CardRegistry,
        audit_cards,
        create_card,
        pilot_eye_blender,
        placard_uv_corners,
        set_card_uvs,
        unregistered_atlas_objects,
    )
    from gunsight_geometry import corner_ear  # noqa: E402


# ---------------------------------------------------------------------------
# 2048x2048 VVS Polikarpov I-16 Type 24 (Shvetsov M-63) Dial & Placard Atlas
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "i16"
ART_PX = 512

I16_BEZEL_CODE: dict[str, str] = {
    "Rpm": "yellow",
    "Boost": "yellow",
    "Coolant": "oxide",
    "OilTemp": "oxide",
    "Fuel": "red",
    "OilPressure": "oxide",
    "AirPressure": "steel",
}

# (title, unit, marks, angles_cw_from_12, minor_divisions)
# Calibrated 1:1 with FighterCockpit.cs Fit.VvsFighter (with coolantMaxC=220 -> 0..300 C CHT)!
I16_DIALS: dict[str, tuple] = {
    "Airspeed": (
        "СКОРОСТЬ", "км/ч",
        (50, 100, 150, 200, 300, 400, 500, 600, 700, 800),
        (-144, -132, -116, -96, -54, -12, 30, 72, 112, 150),
        2,
    ),
    "Horizon": ("", "", (), (), 1),
    "Climb": (
        "ВАРИОМЕТР", "м/с",
        (30, 20, 10, 5, 0, 5, 10, 20, 30),
        (-139, -107, -71, -43, 0, 43, 71, 107, 139),
        2,
    ),
    "Altitude": ("ВЫСОТА", "100 м", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "км", tuple(range(10)), tuple(range(0, 360, 36)), 2),
    "Direction": ("КУРС", "", (), (), 1),
    "Compass": ("", "", ("С", 3, 6, "В", 12, 15, "Ю", 21, 24, "З", 30, 33), tuple(range(0, 360, 30)), 3),
    "Rpm": (
        "ОБОРОТЫ", "об/мин ×100",
        (0, 5, 10, 15, 20, 25, 30, 35),
        (-135, -96.4, -57.9, -19.3, 19.3, 57.9, 96.4, 135),
        5,
    ),
    "Boost": (
        "НАДДУВ", "мм рт.ст.",
        (3, 4, 6, 8, 10, 12, 14, 16),
        (-135.0, -114.2, -72.7, -31.2, 10.4, 51.9, 93.5, 135.0),
        2,
    ),
    # Live M-63 radial cylinder head temperature (TCT-9: 0..300 C mapped via NeedleCoolant!)
    "Coolant": (
        "ГОЛОВКИ", "°C",
        (0, 50, 100, 150, 200, 250, 300),
        (-135, -90, -45, 0, 45, 90, 135),
        5,
    ),
    "OilTemp": (
        "МАСЛО", "°C",
        (0, 20, 40, 60, 80, 100, 120),
        (-135, -90, -45, 0, 45, 90, 135),
        2,
    ),
    "Fuel": (
        "БЕНЗИН", "кг",
        (0, 48, 96, 144, 192),
        (-135, -67.5, 0, 67.5, 135),
        4,
    ),
    "Clock": ("ЧАСЫ", "АЧС-1", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "OilPressure": (
        "ДАВЛ.МАСЛА", "кг/см²",
        (0, 2, 4, 6, 8, 10),
        (-135, -81, -27, 27, 81, 135),
        2,
    ),
    "AirPressure": (
        "ВОЗДУХ", "кг/см²",
        (0, 10, 20, 30, 40, 50),
        (-135, -81, -27, 27, 81, 135),
        2,
    ),
}

I16_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(82, 150, (206, 46, 36))],
    "Rpm": [(-19, 34, (64, 158, 74)), (34, 44, (214, 168, 48)), (44, 135, (206, 46, 36))],
    "Boost": [(-52, 8, (64, 158, 74)), (8, 28, (214, 168, 48)), (28, 135, (206, 46, 36))],
    "Coolant": [(-27, 45, (64, 158, 74)), (45, 68, (214, 168, 48)), (68, 135, (206, 46, 36))],
    "OilTemp": [(-22, 68, (64, 158, 74)), (68, 102, (214, 168, 48)), (102, 135, (206, 46, 36))],
    "Fuel": [(-135, -96, (206, 46, 36))],
    "OilPressure": [(-135, -95, (206, 46, 36)), (-54, 40, (64, 158, 74))],
    "AirPressure": [(-135, -81, (206, 46, 36)), (-27, 135, (72, 156, 84))],
}

VVS_CODES: dict[str, str] = {
    "Airspeed": "УС-800",
    "Altitude": "ВД-12",
    "Climb": "ВР-30",
    "Rpm": "ТЭ-22",
    "Boost": "МВ-16 ×100",
    "Coolant": "ТЦТ-9",
    "OilTemp": "ТУЭ-48",
    "Fuel": "192 кг",
    "OilPressure": "ЭМ-10",
    "AirPressure": "50 атм",
}

I16_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Type": ("И-16 ТИП 24 · М-63", "Vmax 489 км/ч · 2300 об/мин", 4.4, "dark"),
    "ThrottleQuad": ("ГАЗ · ШАГ АВ-1 · ВЫС.КОРР.", "МАЛ. — ВЗЛЕТН. · ОБЕДН.", 4.4, "dark"),
    "Trim": ("ТРИММЕР Р.В.", "ПИКИР.  /  КАБРИР.", 3.6, "dark"),
    "Flap": ("ПОСАД. ЩИТКИ", "УБРАНО  ·  ВЫПУЩЕНО", 3.6, "dark"),
    "Gear": ("ШАССИ", "УБР.  ·  ВЫП.", 3.6, "dark"),
    "GearCrank": ("ЛЕБЕДКА ШАССИ", "44 ОБОРОТА · СТОПОР", 3.8, "red"),
    "CowlShutters": ("ЖАЛЮЗИ КАПОТА", "ОТКР.  /  ЗАКР. М-63", 3.8, "dark"),
    "Weapons": ("2× ШВАК 20 · 2× ШКАС · РС-82", "СБРОС · ОГОНЬ · ЗАЛП", 4.2, "red"),
    "Electrical": ("ЭЛЕКТРОЩИТОК", "МАГНЕТО 0·1·2·1+2 · АЗС", 4.4, "dark"),
    "Ignition": ("ЗАПУСК М-63", "ВОЗДУХ · МАГНЕТО · ЗАЛИВКА", 3.8, "red"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(I16_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(I16_PLACARDS, len(ATLAS_SLOTS))})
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
                shade = 1.0 - 0.46 * (t * t)
            else:
                shade = 1.0 + 0.05 * (1.0 - r / 0.74)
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


def generate_i16_atlas(path: str) -> None:
    """Paint the crisp 2048x2048 7x7 VVS I-16 Type 24 metric dial & placard atlas."""
    from PIL import Image, ImageDraw

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (18, 21, 24))
    fonts = {s: _load_pil_font(s) for s in (16, 18, 20, 22, 24, 26, 28, 30, 34, 36, 38, 42)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(I16_DIALS.items()):
        rng = random.Random(idx * 116 + 1941)
        coarse = Image.new("L", (48, 48))
        coarse.putdata([rng.randrange(16, 25) for _ in range(48 * 48)])
        fine = Image.new("L", (160, 160))
        fine.putdata([rng.randrange(0, 5) for _ in range(160 * 160)])
        base_l = coarse.resize((ART_PX, ART_PX), Image.Resampling.BICUBIC)
        fine_l = fine.resize((ART_PX, ART_PX), Image.Resampling.BILINEAR)
        tile = Image.new("RGB", (ART_PX, ART_PX))
        bpx, fpx, tpx = base_l.load(), fine_l.load(), tile.load()
        for yy in range(ART_PX):
            for xx in range(ART_PX):
                v = bpx[xx, yy] + fpx[xx, yy] - 2
                tpx[xx, yy] = (max(10, v - 1), max(12, v + 1), max(14, v + 2))

        draw = ImageDraw.Draw(tile)
        ink = (232, 242, 214)
        muted = (166, 178, 156)
        label, unit, marks, angles, divisions = spec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(54, 62, 66), width=2)
        for a0, a1, col in I16_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=11)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 188)), fill=ink, width=8)
            if str(mark):
                if name in {"Airspeed", "Boost", "Coolant"}:
                    fsize, rad_txt = 26, 150
                elif name == "Fuel":
                    fsize, rad_txt = 28, 148
                elif len(marks) <= 7:
                    fsize, rad_txt = 34, 152
                else:
                    fsize, rad_txt = 28, 152
                draw.text(dial_pt(angle, rad_txt), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle:
                    for k in range(1, divisions):
                        sub = angle + (end - angle) * k / divisions
                        is_half = (divisions % 2 == 0 and k == divisions // 2)
                        r_in = 196 if is_half else 206
                        draw.line(
                            (dial_pt(sub, 223), dial_pt(sub, r_in)),
                            fill=ink if is_half else muted,
                            width=5 if is_half else 3,
                        )

        if name not in {"Horizon", "Direction", "Compass", "AltitudeThousands"}:
            for sx, sy in ((c - 28, c + 48), (c + 28, c + 48)):
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(46, 52, 56), outline=(86, 92, 96), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(16, 18, 20), width=2)

        if label:
            f_lbl = fonts[22 if len(label) > 8 else 28]
            draw.text((c, 188), label, font=f_lbl, fill=ink, anchor="mm")
        if unit:
            draw.text((c, 326), unit, font=fonts[22], fill=muted, anchor="mm")
        if name in VVS_CODES:
            draw.text((c, 392), VVS_CODES[name], font=fonts[16], fill=(122, 134, 126), anchor="mm")

        if name == "Horizon":
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                w_l = 6 if ang in (-30, 0, 30) else 4
                r_in = 184 if ang == 0 else 192
                draw.line((dial_pt(ang, 214), dial_pt(ang, r_in)), fill=ink, width=w_l)
            draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)

        elif name == "Direction":
            draw.ellipse((c - 186, c - 186, c + 186, c + 186), fill=(16, 20, 22), outline=muted, width=4)
            draw.polygon([(c, 68), (c - 9, 86), (c + 9, 86)], fill=ink)

        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(66, 74, 76), width=2)
            for ang in (0, 90, 180, 270):
                draw.line((dial_pt(ang, 126), dial_pt(ang, 48)), fill=(112, 124, 116), width=3)
            draw.line((dial_pt(0, 134), dial_pt(0, 42)), fill=(232, 244, 212), width=6)

        elif name == "Altitude":
            draw.rounded_rectangle((c + 56, c - 26, c + 144, c + 26), radius=8, fill=(32, 38, 42), outline=muted, width=3)
            draw.text((c + 100, c), "760", font=fonts[20], fill=ink, anchor="mm")

        elif name in {"OilPressure", "AirPressure", "Clock"}:
            ang_park = {"OilPressure": 12.0, "AirPressure": 68.0, "Clock": 312.0}[name]
            px1, py1 = dial_pt(ang_park, 178)
            px0, py0 = dial_pt(ang_park + 180, 38)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 40, 42), outline=ink, width=3)
            if name == "Clock":
                draw.ellipse((c - 58, c + 36, c + 58, c + 152), outline=muted, width=3)
                draw.line((c, c + 94, c + 24, c + 64), fill=ink, width=4)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    from cockpit_card_audit import WIDE_STRIP_ASPECT, fit_font, letterbox_square, strip_size, wide_strip

    for name, (l1, l2, aspect, style) in I16_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        bg_map = {
            "dark": (26, 30, 34),
            "red": (124, 26, 22),
            "yellow": (146, 112, 24),
            "blue": (30, 66, 98),
        }
        fg_map = {
            "dark": ((234, 240, 224), (178, 188, 176), (138, 148, 154)),
            "red": ((248, 242, 232), (228, 208, 198), (220, 200, 190)),
            "yellow": ((22, 22, 20), (42, 38, 26), (62, 54, 34)),
            "blue": ((236, 242, 246), (192, 212, 228), (168, 194, 214)),
        }
        bg = bg_map[style]
        fg1, fg2, brd = fg_map[style]
        strip = Image.new("RGB", (w_px, h_px), bg)
        d = ImageDraw.Draw(strip)
        d.rounded_rectangle((8, 8, w_px - 8, h_px - 8), radius=12, outline=brd, width=5)
        for rx, ry in ((24, 24), (w_px - 24, 24), (24, h_px - 24), (w_px - 24, h_px - 24)):
            d.ellipse((rx - 7, ry - 7, rx + 7, ry + 7), fill=brd, outline=(18, 20, 22), width=2)
        f1 = fit_font(_load_pil_font, d, l1, max(18, int(h_px * 0.30)), w_px - 88)
        f2 = fit_font(_load_pil_font, d, l2, max(14, int(h_px * 0.21)), w_px - 88)
        d.text((w_px * 0.5, h_px * 0.34), l1, font=f1, fill=fg1, anchor="mm")
        d.line((44, h_px * 0.56, w_px - 44, h_px * 0.56), fill=brd, width=2)
        d.text((w_px * 0.5, h_px * 0.76), l2, font=f2, fill=fg2, anchor="mm")
        if aspect >= WIDE_STRIP_ASPECT:
            strip = wide_strip(_load_pil_font, (w_px, h_px), l1, l2, strip.getpixel((0, 0)), fg1, brd)
        paste_tile(slot, letterbox_square(strip, strip.getpixel((0, 0))))

    atlas.save(path)


def generate_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize seamless 512x512 procedural PBR maps for the wooden-monocoque I-16 open cockpit."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(1941016)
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
        nx, ny = -dx, dy  # OpenGL: green points up, array rows run down
        inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
        rgb = np.stack([(nx * inv * 0.5 + 0.5), (ny * inv * 0.5 + 0.5), (nz * inv * 0.5 + 0.5)], axis=-1)
        return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)

    yy, xx = np.mgrid[0:n, 0:n]

    # 1. VVS Matte Dark-Charcoal Crinkle-Enamel Instrument Panel (#262a2e)
    crinkle_h = 0.55 * _tile_noise(160) + 0.35 * _tile_noise(96) + 0.20 * _tile_noise(32)
    crinkle_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_albedo[..., 0] = np.clip(36 + crinkle_h * 20, 18, 60)
    crinkle_albedo[..., 1] = np.clip(40 + crinkle_h * 20, 22, 64)
    crinkle_albedo[..., 2] = np.clip(44 + crinkle_h * 22, 26, 70)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.1)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(178 + crinkle_h * 30, 134, 228)
    crinkle_orm[..., 2] = 18

    # 2. Iconic Polikarpov Varnished Birch-Plywood Monocoque (`shpon`, warm amber-grey over-varnish)
    grain_raw = rng.normal(0.0, 1.0, (20, 128)).astype(np.float32)
    grain = np.asarray(
        Image.fromarray(((grain_raw + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    ring_wave = 0.28 * np.sin((yy * 0.085 + _tile_noise(16) * 8.0) * math.tau / 4.0).astype(np.float32)
    ply_h = 0.50 * grain + 0.32 * ring_wave + 0.18 * _tile_noise(64)
    ply_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    ply_albedo[..., 0] = np.clip(124 + ply_h * 36, 74, 168)
    ply_albedo[..., 1] = np.clip(98 + ply_h * 30, 58, 138)
    ply_albedo[..., 2] = np.clip(68 + ply_h * 22, 38, 102)
    ply_nrm = _height_to_normal(ply_h, 1.45)
    ply_orm = np.zeros((n, n, 3), dtype=np.uint8)
    ply_orm[..., 0] = 255
    ply_orm[..., 1] = np.clip(138 + ply_h * 26, 98, 192)
    ply_orm[..., 2] = 6

    # 3. VVS A-14 Steel-Grey Interior Enamel (#5d6973) for floor, firewall & metal brackets
    metal_h = 0.25 * _tile_noise(128) + 0.45 * _tile_noise(32) + 0.30 * _tile_noise(12)
    metal_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    metal_albedo[..., 0] = np.clip(90 + metal_h * 22, 62, 118)
    metal_albedo[..., 1] = np.clip(102 + metal_h * 22, 74, 130)
    metal_albedo[..., 2] = np.clip(112 + metal_h * 24, 84, 142)
    metal_nrm = _height_to_normal(metal_h, 1.35)
    metal_orm = np.zeros((n, n, 3), dtype=np.uint8)
    metal_orm[..., 0] = 255
    metal_orm[..., 1] = np.clip(146 + metal_h * 28, 108, 198)
    metal_orm[..., 2] = 36

    # 4. VVS A-14 Satin Structural Windscreen & Seat Frame (#4d5862)
    frame_h = 0.22 * _tile_noise(96) + 0.40 * _tile_noise(24)
    frame_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    frame_albedo[..., 0] = np.clip(74 + frame_h * 20, 48, 102)
    frame_albedo[..., 1] = np.clip(85 + frame_h * 20, 58, 114)
    frame_albedo[..., 2] = np.clip(94 + frame_h * 22, 66, 124)
    frame_nrm = _height_to_normal(frame_h, 1.15)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(114 + frame_h * 26, 82, 162)
    frame_orm[..., 2] = 68

    # 5. Brushed Steel Hardware
    streak = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (16, 128)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    steel_h = 0.55 * streak + 0.35 * _tile_noise(128) + 0.10 * _tile_noise(24)
    steel_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    steel_albedo[..., 0] = np.clip(124 + steel_h * 34, 74, 170)
    steel_albedo[..., 1] = np.clip(128 + steel_h * 34, 78, 174)
    steel_albedo[..., 2] = np.clip(126 + steel_h * 34, 76, 172)
    steel_nrm = _height_to_normal(steel_h, 1.8)
    steel_orm = np.zeros((n, n, 3), dtype=np.uint8)
    steel_orm[..., 0] = 255
    steel_orm[..., 1] = np.clip(92 + steel_h * 36, 56, 148)
    steel_orm[..., 2] = 210

    # 6. Weathered Brown Open-Cockpit Coaming Leather (#593722)
    lth_h = 0.50 * _tile_noise(96) + 0.35 * _tile_noise(40) + 0.15 * _tile_noise(16)
    lth_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    lth_albedo[..., 0] = np.clip(88 + lth_h * 26, 52, 122)
    lth_albedo[..., 1] = np.clip(54 + lth_h * 18, 30, 82)
    lth_albedo[..., 2] = np.clip(34 + lth_h * 14, 18, 56)
    lth_nrm = _height_to_normal(lth_h, 2.2)
    lth_orm = np.zeros((n, n, 3), dtype=np.uint8)
    lth_orm[..., 0] = 255
    lth_orm[..., 1] = np.clip(154 + lth_h * 26, 118, 206)
    lth_orm[..., 2] = 4

    # 7. Ribbed Vulcanized Rubber
    rib = 0.35 * np.sin(yy * (math.tau * 24.0 / n)).astype(np.float32)
    rub_h = rib + 0.45 * _tile_noise(128) + 0.20 * _tile_noise(48)
    rub_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    rub_albedo[..., 0] = np.clip(28 + rub_h * 12, 16, 46)
    rub_albedo[..., 1] = np.clip(30 + rub_h * 12, 18, 48)
    rub_albedo[..., 2] = np.clip(31 + rub_h * 12, 18, 50)
    rub_nrm = _height_to_normal(rub_h, 2.4)
    rub_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rub_orm[..., 0] = 255
    rub_orm[..., 1] = np.clip(212 + rub_h * 20, 180, 244)
    rub_orm[..., 2] = 4

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_albedo, crinkle_nrm, crinkle_orm),
        ("plywood", ply_albedo, ply_nrm, ply_orm),
        ("metal", metal_albedo, metal_nrm, metal_orm),
        ("frame", frame_albedo, frame_nrm, frame_orm),
        ("steel", steel_albedo, steel_nrm, steel_orm),
        ("leather", lth_albedo, lth_nrm, lth_orm),
        ("rubber", rub_albedo, rub_nrm, rub_orm),
    ):
        p_a = str(tmp_dir / f"{key}_alb.png")
        p_n = str(tmp_dir / f"{key}_nrm.png")
        p_o = str(tmp_dir / f"{key}_orm.png")
        Image.fromarray(alb, "RGB").save(p_a)
        Image.fromarray(nrm, "RGB").save(p_n)
        Image.fromarray(orm, "RGB").save(p_o)
        out[key] = (p_a, p_n, p_o)
    return out


# ---------------------------------------------------------------------------
# Exterior LOD0 BVH Extraction & Hull Conform Helpers
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import i16_lod0.glb once to extract exterior fuselage & windscreen BVHs."""
    reset_scene()
    result = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in result:
        raise RuntimeError(f"Could not import {exterior_path}: {result}")

    def make_bvh(names: tuple[str, ...]) -> BVHTree:
        verts, tris, off = [], [], 0
        for n in names:
            obj = bpy.data.objects.get(n)
            if obj is None or obj.type != "MESH":
                continue
            obj.data.calc_loop_triangles()
            mw = obj.matrix_world
            verts.extend(mw @ v.co for v in obj.data.vertices)
            tris.extend(
                (t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off)
                for t in obj.data.loop_triangles
            )
            off += len(obj.data.vertices)
        return BVHTree.FromPolygons(verts, tris, all_triangles=True)

    return {
        "canopy_bvh": make_bvh(("Canopy",)),
        "fuselage_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear")),
        "hull_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear", "Canopy")),
    }


def fuselage_outer_x(y: float, z: float, fuse_bvh: BVHTree) -> float:
    """Measure exact exterior half-width of the stubby barrel I-16 fuselage at (y, z)."""
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((1.2, y, z)), Vector((-1.0, 0.0, 0.0)), 1.5)
    if hit is not None and 0.06 < abs(hit.x) < 0.72:
        return abs(hit.x)
    loc, _, _, _ = fuse_bvh.find_nearest(Vector((0.45, y, z)))
    return min(0.54, abs(loc.x)) if loc is not None else 0.44


def fuselage_sill_point(y: float, fuse_bvh: BVHTree) -> tuple[float, float]:
    """Return (half_width, sill_z) of the open cockpit cutout lip at station y."""
    if WS_AFT_Y <= y <= WS_FOOT_Y:
        w, sz, _ = interp_windscreen(y)
        fx = fuselage_outer_x(y, sz - 0.02, fuse_bvh)
        return min(w, fx - 0.008), sz
    # Aft of windscreen: tapered oval open cockpit cutout lip back to headrest deck (y=-1.68)
    if y < WS_AFT_Y:
        t = min(1.0, max(0.0, (WS_AFT_Y - y) / max(0.10, WS_AFT_Y - (-1.68))))
        w = 0.228 * (1.0 - 0.35 * (t * t))
        sz = 0.562 - 0.032 * t
        fx = fuselage_outer_x(y, sz - 0.02, fuse_bvh)
        return min(w, fx - 0.012), sz
    return 0.18, 0.638


def _clamp_inside_hull(x: float, y: float, z: float, hull_bvh: BVHTree, margin: float = 0.014) -> tuple[float, float, float]:
    sx = 1.0 if x >= 0 else -1.0
    hx, _, _, _ = hull_bvh.ray_cast(Vector((sx * 1.4, y, z)), Vector((-sx, 0.0, 0.0)), 1.5)
    if hx is not None and abs(x) > abs(hx.x) - margin:
        x = sx * max(0.0, abs(hx.x) - margin)
    hb, hbn, _, _ = hull_bvh.ray_cast(Vector((x, y, -1.4)), Vector((0.0, 0.0, 1.0)), 2.2)
    if hb is not None and hbn is not None and hbn.z < -0.20 and z < hb.z + margin:
        z = hb.z + margin
    return (x, y, z)


# ---------------------------------------------------------------------------
# Showcase I-16 Open Cockpit Builder Context
# ---------------------------------------------------------------------------


class I16ShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
        reset_scene()
        self.group = new_collection("HeroCockpit")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], str | None]] = []
        self.atlas_objects: set[bpy.types.Object] = set()
        self.cards = CardRegistry()
        self.slots = ATLAS_SLOTS

        crinkle_alb, crinkle_nrm, crinkle_orm = surface_maps["crinkle"]
        ply_alb, ply_nrm, ply_orm = surface_maps["plywood"]
        metal_alb, metal_nrm, metal_orm = surface_maps["metal"]
        frame_alb, frame_nrm, frame_orm = surface_maps["frame"]
        steel_alb, steel_nrm, steel_orm = surface_maps["steel"]
        lth_alb, lth_nrm, lth_orm = surface_maps["leather"]
        rub_alb, rub_nrm, rub_orm = surface_maps["rubber"]

        panel_mat = image_material("I16PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("I16BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        ply_mat = image_material("I16BirchPlywood", ply_alb, ply_nrm, uv_scale=2.2, orm_path=ply_orm)
        tub_mat = image_material("I16A14Metal", metal_alb, metal_nrm, uv_scale=2.4, orm_path=metal_orm)
        frame_mat = image_material("I16A14Frame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        steel_mat = image_material("I16Steel", steel_alb, steel_nrm, uv_scale=4.0, orm_path=steel_orm)
        leather_mat = image_material("I16CoamingLeather", lth_alb, lth_nrm, uv_scale=3.8, orm_path=lth_orm)
        rubber_mat = image_material("I16Rubber", rub_alb, rub_nrm, uv_scale=6.0, orm_path=rub_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "plywood": ply_mat,
            "paint": tub_mat,
            "frame": frame_mat,
            "flange": material("I16A14FrameFlange", (.050, .060, .070), .42, .28),
            "black": material("I16Bakelite", (.019, .019, .020), .36, .02),
            "steel": steel_mat,
            "alloy": material("I16Alloy", (.42, .45, .44), .30, .86),
            "zinc": material("I16Fasteners", (.26, .28, .26), .42, .68),
            "brass": material("I16Brass", (.38, .24, .075), .36, .82),
            "copper": material("I16Copper", (.44, .19, .09), .38, .80),
            "oxide": material("I16BrownPrimer", (.155, .065, .042), .54, .22),
            "green": material("I16GreenCode", (.052, .165, .062), .44, .10),
            "red": material("I16Red", (.46, .032, .020), .40, .05),
            "amber": material("I16Amber", (.64, .34, .025), .42, .04),
            "yellow": material("I16Yellow", (.74, .48, .028), .44, .02),
            "blue": material("I16Blue", (.042, .105, .165), .44, .16),
            "leather": leather_mat,
            "webbing": material("I16Webbing", (.29, .26, .17), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("I16Needle", (.82, .88, .74), .48, .04),
            "sight_glass": material("I16InclinometerGlass", (.58, .72, .68), .10, .0, alpha=.45, double_sided=True),
            "refl_edge": material("I16ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "sun_filter": material("I16SunFilterGlass", (.04, .07, .045), .08, .05, alpha=.66, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("I16DialAtlas", atlas_path, roughness=.66, metallic=.04),
        }
        for key, mat in self.mat.items():
            if key in {"glass", "sun_filter", "refl_edge", "sight_glass", "dial"}:
                continue
            self._wire_vertex_ao(mat)

    @staticmethod
    def _wire_vertex_ao(mat: bpy.types.Material) -> None:
        if not mat.use_nodes:
            return
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        bsdf = nodes.get("Principled BSDF")
        if bsdf is None:
            return
        vcol = nodes.new("ShaderNodeVertexColor")
        vcol.layer_name = "Color"
        mix = nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        base_in = bsdf.inputs["Base Color"]
        if base_in.is_linked:
            src = base_in.links[0].from_socket
            links.remove(base_in.links[0])
            links.new(src, mix.inputs["A"])
        else:
            mix.inputs["A"].default_value = base_in.default_value
        links.new(vcol.outputs["Color"], mix.inputs["B"])
        links.new(mix.outputs["Result"], base_in)

    def mesh(self, name: str, verts, faces, mat_key: str, smooth: bool = False, split_deg: float = 36.0):
        return mesh_object(name, verts, faces, self.group, self.mat[mat_key], smooth=smooth, split_angle_deg=split_deg)

    def card(self, name: str, verts, faces, mat_key: str, facing: str = "eye", kind: str | None = None):
        obj = create_card(self.group, name, verts, faces, self.mat[mat_key])
        if kind is None:
            kind = (
                "needle" if name.startswith("Needle")
                else "rotor" if name in {"DirectionCard", "CompassCard"}
                else "card"
            )
        self.cards.add(obj, facing, kind)
        return obj

    def placard_uv_map(self, slot_key: str):
        spec = I16_PLACARDS.get(slot_key)
        if spec is None:
            return ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
        return placard_uv_corners(spec[2])

    def audit_cards(self) -> None:
        stray = unregistered_atlas_objects(self.group, self.cards, [self.mat["dial"]])
        if stray:
            raise RuntimeError("atlas cards built outside card(): " + ", ".join(o.name for o in stray))
        audit_cards(self.cards, pilot_eye_blender(CARD_AUDIT_ID), CARD_AUDIT_ID)

    @staticmethod
    def bevel(obj, width: float, segments: int = 2):
        if width > 0:
            mod = obj.modifiers.new("Machined edges", "BEVEL")
            mod.width, mod.segments = width, segments
        return obj

    def box(self, name: str, xyz, size, mat_key: str, edge: float = .0025, rotation=(0, 0, 0), smooth: bool = False):
        obj = self.bevel(box(name, xyz, size, self.group, self.mat[mat_key], rotation), edge)
        if smooth:
            for p in obj.data.polygons:
                p.use_smooth = True
        return obj

    def tube(self, name: str, points, radius: float, mat_key: str, resolution: int = 2):
        return tube_from_points(name, points, radius, self.group, self.mat[mat_key], resolution)

    def rod(self, name: str, start, end, r: float, mat_key: str, n: int = 16):
        return cylinder_between(name, start, end, r, self.group, self.mat[mat_key], vertices=n)

    def disk(self, name: str, xyz, r: float, depth: float, mat_key: str, n: int = 24, axis=(0, 1, 0)):
        return cylinder(name, xyz, r, depth, self.group, self.mat[mat_key], axis=axis, vertices=n)

    def plate(self, name: str, xz, y: float, depth: float, mat_key: str, edge: float = .0025):
        n = len(xz)
        faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
        faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
        return self.bevel(
            self.mesh(name, [(x, y + off, z) for off in (0, depth) for x, z in xz], faces, mat_key),
            edge,
        )

    def panel_plate(self, name: str, xz, y: float, depth: float, front_mat_key: str,
                    back_mat_key: str = "frame", edge: float = .0025):
        self.plate(f"{name} backing", xz, y + 0.0006, depth, back_mat_key, edge=edge)
        n = len(xz)
        verts = [(x, y, z) for x, z in xz]
        obj = create_card(self.group, name, verts, [tuple(range(n))], self.mat[front_mat_key])
        if obj.data.polygons[0].normal.y > 0:
            bm = bmesh.new()
            bm.from_mesh(obj.data)
            bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
            bm.to_mesh(obj.data)
            bm.free()
            obj.data.update()
        return obj

    def strip(self, name: str, a, b, width: float, depth: float, mat_key: str):
        a_v, b_v = Vector(a), Vector(b)
        obj = self.box(name, (a_v + b_v) / 2, (width, (b_v - a_v).length, depth), mat_key, min(width, depth) * .22)
        obj.rotation_mode = "QUATERNION"
        obj.rotation_quaternion = (b_v - a_v).to_track_quat("Y", "Z")
        return obj

    def swept_section(
        self,
        name: str,
        points,
        profile_2d,
        inward_fn,
        mat_key: str,
        split_deg: float = 28.0,
        flange_mat: str | None = None,
        flange_edges=(),
    ):
        pts = [Vector(p) for p in points]
        n_pts = len(pts)
        n_prof = len(profile_2d)
        verts = []
        prev_v = None
        for i, p in enumerate(pts):
            if i == 0:
                t = (pts[1] - pts[0]).normalized()
            elif i == n_pts - 1:
                t = (pts[-1] - pts[-2]).normalized()
            else:
                t = (pts[i + 1] - pts[i - 1]).normalized()
            raw_v = Vector(inward_fn(p)).normalized()
            v = raw_v - t * raw_v.dot(t)
            if v.length_squared < 1e-8:
                v = prev_v if prev_v is not None else Vector((0.0, 0.0, -1.0))
            else:
                v.normalize()
            if prev_v is not None and v.dot(prev_v) < 0.0:
                v = -v
            prev_v = v
            u = t.cross(v).normalized()
            v = u.cross(t).normalized()
            for pu, pv in profile_2d:
                verts.append(tuple(p + u * pu + v * pv))
        faces = [
            (i * n_prof + j, i * n_prof + (j + 1) % n_prof, (i + 1) * n_prof + (j + 1) % n_prof, (i + 1) * n_prof + j)
            for i in range(n_pts - 1)
            for j in range(n_prof)
        ]
        faces.append(tuple(range(n_prof - 1, -1, -1)))
        base_last = (n_pts - 1) * n_prof
        faces.append(tuple(base_last + j for j in range(n_prof)))
        obj = self.mesh(name, verts, faces, mat_key, smooth=True, split_deg=split_deg)
        if flange_mat is not None and flange_edges:
            obj.data.materials.append(self.mat[flange_mat])
            flange_set = set(flange_edges)
            n_strip = (n_pts - 1) * n_prof
            for idx, poly in enumerate(obj.data.polygons):
                if idx < n_strip and (idx % n_prof) in flange_set:
                    poly.material_index = 1
        return obj

    def screw(self, p, r: float = .0030, axis=(0, -1, 0), mat_key: str = "zinc"):
        self.disk("Screw head", p, r, .0022, mat_key, 10, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.825, .38, .32))).normalized()
        center = Vector(p) + n * .0012
        self.rod("Recessed slot", center - along * r * .62, center + along * r * .62, .00040, "black", 4)

    def rivet(self, name: str, p, normal, radius: float = .0022, mat_key: str = "zinc"):
        axis = Vector(normal).normalized()
        u = axis.cross(Vector((0, 1, 0)) if abs(axis.y) < .9 else Vector((1, 0, 0))).normalized()
        v = axis.cross(u)
        rings = [(1.0, 0.0), (.78, .35), (.32, .52)]
        n = 8
        verts = [
            Vector(p) + radius * (h * axis + rr * (math.cos(a) * u + math.sin(a) * v))
            for rr, h in rings for a in (math.tau * i / n for i in range(n))
        ]
        faces = [
            (i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
            for i in range(len(rings) - 1) for j in range(n)
        ] + [tuple((len(rings) - 1) * n + i for i in range(n))]
        return self.mesh(name, verts, faces, mat_key, smooth=True)

    def skin(self, name: str, rings, mat_key: str, thickness: float = 0.0, smooth: bool = True):
        n = len(rings[0])
        obj = self.mesh(
            name,
            [v for ring in rings for v in ring],
            [(i * n + j, i * n + j + 1, (i + 1) * n + j + 1, (i + 1) * n + j)
             for i in range(len(rings) - 1) for j in range(n - 1)],
            mat_key,
            smooth,
        )
        if thickness:
            mod = obj.modifiers.new("Skin gauge", "SOLIDIFY")
            mod.thickness, mod.offset = thickness, 0
        return obj

    @staticmethod
    def circle(r: float, y: float = 0.0, segments: int = 36):
        return [(r * math.cos(math.tau * i / segments), y, r * math.sin(math.tau * i / segments))
                for i in range(segments)]

    def uv(self, name: str, u: float, v: float):
        i = self.slots[name]
        return (
            ((i % ATLAS_COLS) * ATLAS_CELL + 2 + (ATLAS_CELL - 4) * u) / ATLAS_SIZE,
            1.0 - ((i // ATLAS_COLS) * ATLAS_CELL + 2 + (ATLAS_CELL - 4) * (1.0 - v)) / ATLAS_SIZE,
        )

    def badge(self, name: str, corners, key: str | None = None):
        slot_key = key or name
        obj = self.card(name, corners, [(0, 1, 2, 3)], "dial")
        corner_uvs = self.placard_uv_map(slot_key)
        set_card_uvs(obj, lambda vi: self.uv(slot_key, *corner_uvs[vi]))
        self.atlas_objects.add(obj)
        return obj

    def placard_front(self, key: str, x: float, y: float, z: float, w: float, h: float, tilt_deg: float = 0.0):
        self.box(f"{key} backing", (x, y + .0022, z), (w + .004, .0035, h + .004), "steel", .0008,
                 rotation=(math.radians(tilt_deg), 0, 0))
        ct, st = math.cos(math.radians(tilt_deg)), math.sin(math.radians(tilt_deg))
        hw, hh = w * 0.5, h * 0.5
        pts = [
            (x - hw, y + hh * st, z - hh * ct),
            (x + hw, y + hh * st, z - hh * ct),
            (x + hw, y - hh * st, z + hh * ct),
            (x - hw, y - hh * st, z + hh * ct),
        ]
        return self.badge(key, pts)

    def placard_console(self, key: str, x: float, y: float, z: float, len_y: float, depth_x: float, side: int):
        self.box(f"{key} backing", (x, y, z - .0022), (depth_x + .004, len_y + .004, .0035), "steel", .0008)
        hy, hx = len_y * 0.5, depth_x * 0.5
        if side < 0:
            pts = [(x + hx, y - hy, z), (x + hx, y + hy, z), (x - hx, y + hy, z), (x - hx, y - hy, z)]
        else:
            pts = [(x - hx, y + hy, z), (x - hx, y - hy, z), (x + hx, y - hy, z), (x + hx, y + hy, z)]
        return self.badge(key, pts)

    def placard_side(self, key: str, x: float, y: float, z: float, len_y: float, h_z: float, side: int):
        self.box(f"{key} backing", (x + side * .0022, y, z), (.0035, len_y + .004, h_z + .004), "steel", .0008)
        hy, hz = len_y * 0.5, h_z * 0.5
        if side < 0:
            pts = [(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
        else:
            pts = [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)]
        return self.badge(key, pts)

    def pane(self, name: str, corners):
        obj = self.card(name, corners, [(0, 1, 2, 3)], "glass", facing="any", kind="pane")
        uv = obj.data.uv_layers.new().data
        for i, point in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            uv[i].uv = point
        self.live.append(obj)
        return obj

    def face(self, name: str, xyz, r: float, tile: str | None = None):
        verts = self.circle(r)
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "frame")
        obj.location = xyz
        uv = obj.data.uv_layers.new().data
        for i, (x, _, z) in enumerate(verts):
            u, v = .5 + .5 * x / r, .5 + .5 * z / r
            uv[i].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def needle(self, name: str, xyz, r: float, width: float = .0016):
        outline = [(-width, -.22 * r), (width, -.22 * r), (width, .54 * r), (0, .93 * r), (-width, .54 * r)]
        obj = self.card(name, [(x, 0, z) for x, z in outline], [tuple(range(len(outline)))], "ink")
        obj.location = xyz
        self.live.append(obj)
        return obj

    def knob_sculpted(self, name: str, cx: float, cy: float, cz: float, rx: float, ry: float, rz: float, mat_key: str):
        n_u, n_v = 20, 10
        verts = []
        for i in range(n_v):
            phi = -math.pi * 0.5 + math.pi * i / (n_v - 1)
            cp, sp = math.cos(phi), math.sin(phi)
            sy = math.copysign(abs(sp) ** 0.72, sp)
            cr = abs(cp) ** 0.72
            for j in range(n_u):
                th = math.tau * j / n_u
                verts.append((cx + rx * cr * math.cos(th), cy + ry * sy, cz + rz * cr * math.sin(th)))
        faces = [
            (i * n_u + j, i * n_u + (j + 1) % n_u, (i + 1) * n_u + (j + 1) % n_u, (i + 1) * n_u + j)
            for i in range(n_v - 1) for j in range(n_u)
        ]
        return self.mesh(name, verts, faces, mat_key, smooth=True)

    def instrument(self, name: str, x: float, y: float, z: float, r: float, action: str | None = None,
                   tile: str | None = None, flange_mat: str = "frame"):
        tier2_instrument(self, name, x, y, z, r, action, tile, flange_mat, .95,
                         I16_BEZEL_CODE.get(name), flange_frac=2.04)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "I16DialAtlas"), -1)
        mw = obj.matrix_world
        for poly in mesh.polygons:
            if poly.material_index == dial_idx:
                continue
            n = poly.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for li in poly.loop_indices:
                v = mw @ mesh.vertices[mesh.loops[li].vertex_index].co
                if az >= ax and az >= ay:
                    uv_data[li].uv = (v.x, v.y)
                elif ax >= ay:
                    uv_data[li].uv = (v.y, v.z)
                else:
                    uv_data[li].uv = (v.x, v.z)

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "I16DialAtlas") -> None:
        data = obj.data
        uv2 = data.uv_layers.get("ContactAO")
        if uv2 is None:
            return
        dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == atlas_mat_name), -1)
        col_attr = data.color_attributes.get("Color")
        if col_attr is None:
            col_attr = data.color_attributes.new(name="Color", type="BYTE_COLOR", domain="CORNER")
        uv2_data = uv2.data
        rgba = [1.0] * (len(data.loops) * 4)
        for poly in data.polygons:
            is_dial = poly.material_index == dial_idx
            for li in poly.loop_indices:
                ao = 1.0 if is_dial else max(0.46, min(1.0, uv2_data[li].uv[0] * 1.06))
                base = li * 4
                rgba[base] = ao
                rgba[base + 1] = ao
                rgba[base + 2] = ao
                rgba[base + 3] = 1.0
        col_attr.data.foreach_set("color", rgba)

    def export(self, output: Path, ext: dict | None = None) -> None:
        self.audit_cards()
        for obj in self.covers:
            obj.data.materials[0] = self.mat["glass"]
        self.live.append(join_cockpit_meshes("GaugeGlazing", self.covers, self.group))
        for obj in list(self.group.objects):
            if obj.type != "MESH":
                continue
            bpy.context.view_layer.objects.active = obj
            for mod in list(obj.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
            if obj not in self.live:
                self._assign_cubic_uvs(obj)

        animated_parts: set[bpy.types.Object] = set()
        for node_name, parts, pivot, _ in self.animated_specs:
            pivot_vec = Vector(pivot)
            for part in parts:
                if part.matrix_world != Matrix.Identity(4):
                    part.data.transform(part.matrix_world)
                    part.matrix_world = Matrix.Identity(4)
                    part.data.update()
            joined = join_cockpit_meshes(node_name, parts, self.group)
            joined.data.name = node_name
            for v in joined.data.vertices:
                v.co = v.co - pivot_vec
            joined.matrix_world = Matrix.Identity(4)
            joined.location = pivot_vec
            joined.data.update()
            self._assign_cubic_uvs(joined)
            animated_parts.add(joined)

        structure = join_cockpit_meshes(
            "CockpitStructure",
            [o for o in self.group.objects if o.type == "MESH" and o not in self.live and o not in animated_parts],
            self.group,
        )
        bpy.context.view_layer.objects.active = structure
        for mod in list(structure.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)
        bake_contact_ao(structure)
        self._bake_vertex_ao(structure)

        triangles = 0
        surfaces = 0
        for obj in self.group.objects:
            if obj.type != "MESH":
                continue
            obj.data.calc_loop_triangles()
            triangles += len(obj.data.loop_triangles)
            surfaces += len(obj.data.materials)
        print(f"I-16 cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Wooden Birch-Plywood Monocoque Tub, Rib Stringers, Leather Coaming, Seat & Controls
# ---------------------------------------------------------------------------


def build_tub_and_woodwork(c: I16ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    hull_bvh = ext["hull_bvh"]

    # Monocoque wooden cabin tub spans y in [-1.755, -0.715] (strictly inside FuselageCenter [-1.78, -0.70]!)
    y_aft = -1.755
    y_fwd = -0.715
    ys = [y_aft + i * (y_fwd - y_aft) / 32 for i in range(33)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        sx_sill, sz_sill = fuselage_sill_point(y, fuse_bvh)
        z_levels = [-0.28, -0.16, -0.02, 0.14, 0.30, 0.44, sz_sill - 0.012]
        inset = 0.020 if (y < -1.78 or y > -0.76) else 0.016
        pts = [(0.0, y, -0.30)]
        for z in z_levels:
            ox = fuselage_outer_x(y, z, fuse_bvh)
            x = max(0.06, min(ox, sx_sill + 0.14) - inset)
            if z >= 0.44:
                x = min(x, sx_sill + 0.025)
            pts.append(_clamp_inside_hull(x, y, z, hull_bvh, margin=inset))
        return pts

    def tub_full_ring(y: float) -> list[tuple[float, float, float]]:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        return port + sb

    rings = [tub_full_ring(y) for y in ys]
    c.skin("I-16 birch-plywood monocoque cabin shell", rings, "plywood", thickness=0.006, smooth=True)

    # Forward M-63 firewall bulkhead (y = -0.730) & aft monocoque frame bulkheads
    fwd_ring = tub_full_ring(-0.730)
    c.plate("Forward M-63 firewall", [(p[0] * 0.94, p[2] - 0.006) for p in fwd_ring], -0.730, .012, "paint", .002)
    aft_ring = tub_full_ring(-1.745)
    c.plate("Rear turtledeck closure bulkhead", [(p[0] * 0.90, min(p[2] - 0.010, 0.46)) for p in aft_ring], -1.745, .012, "plywood", .002)
    seat_bh_ring = tub_full_ring(-1.640)
    c.plate("Aft cockpit bulkhead", [(p[0] * 0.94, p[2] - 0.008) for p in seat_bh_ring], -1.640, .014, "plywood", .002)

    # Forward anti-glare cowl deck sealing top of instrument panel (y=-0.945) to windscreen foot (y=-0.715)
    cowl_ys = [-0.945, -0.888, -0.830, -0.772, -0.715]
    cowl_rings = []
    n_cx = 17
    for cy in cowl_ys:
        sx, sz = fuselage_sill_point(cy, fuse_bvh)
        sx = max(0.11, sx - 0.012)
        t = (cy - (-0.945)) / (-0.715 - (-0.945))
        zc = 0.586 * (1.0 - t) + 0.634 * t
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            x = u * sx
            z_prof = sz + (zc - sz) * (max(0.0, 1.0 - u * u) ** 0.72)
            row.append(_clamp_inside_hull(x, cy, z_prof, hull_bvh, margin=0.014))
        cowl_rings.append(row)
    c.skin("Forward cowl glare deck", cowl_rings, "paint", thickness=0.006, smooth=True)

    # Aft headrest fairing deck behind pilot seat (y=-1.640..-1.750)
    aft_deck_rings = []
    for ay in (-1.750, -1.715, -1.678, -1.640):
        sx, sz = fuselage_sill_point(ay, fuse_bvh)
        sx = max(0.11, sx - 0.014)
        aft_deck_rings.append([
            _clamp_inside_hull(-sx, ay, sz - 0.006, hull_bvh, margin=0.014),
            _clamp_inside_hull(-sx * 0.55, ay, sz + 0.022, hull_bvh, margin=0.014),
            _clamp_inside_hull(0.0, ay, sz + 0.044, hull_bvh, margin=0.014),
            _clamp_inside_hull(sx * 0.55, ay, sz + 0.022, hull_bvh, margin=0.014),
            _clamp_inside_hull(sx, ay, sz - 0.006, hull_bvh, margin=0.014),
        ])
    c.skin("Aft headrest turtledeck", aft_deck_rings, "paint", thickness=0.006, smooth=True)

    # A-14 Steel-Grey Stiffened Floor Pan (z = -0.220) + central control torque tunnel + floor ribs
    floor_rings = []
    for y in [-1.571 + i * (-0.740 - (-1.571)) / 20 for i in range(21)]:
        w = min(0.32, max(0.22, fuselage_outer_x(y, -0.220, fuse_bvh) - 0.028))
        floor_rings.append([(-w, y, -0.220), (0.0, y, -0.224), (w, y, -0.220)])
    c.skin("Cockpit floor pan", floor_rings, "paint", thickness=0.008, smooth=False)
    c.box("Control torque tunnel", (0.0, -1.24, -0.194), (.104, .76, .048), "frame", .008)
    for i in range(8):
        ry = -1.53 + i * 0.085
        for side in (-1, 1):
            c.box("Cockpit floor channel rib", (side * .142, ry, -0.214), (.155, .016, .010), "frame", .002)

    # =========================================================================
    # ICONIC I-16 LAMINATED BIRCH-PLYWOOD MONOCOQUE STRINGERS & RING FRAMES
    # =========================================================================
    rib_ys = (-1.62, -1.44, -1.26, -1.08, -0.90, -0.76)
    for side in (-1, 1):
        sname = "Port" if side < 0 else "Starboard"
        # Longitudinal birch stringer rails along the curved monocoque wall
        for s_idx, sz_lvl in enumerate((-0.10, 0.08, 0.26, 0.42)):
            s_pts = []
            for ty in rib_ys:
                ox = fuselage_outer_x(ty, sz_lvl, fuse_bvh)
                sx_sill, _ = fuselage_sill_point(ty, fuse_bvh)
                x = min(ox, sx_sill + 0.12) - 0.024
                if sz_lvl >= 0.40:
                    x = min(x, sx_sill + 0.010)
                s_pts.append(_clamp_inside_hull(side * max(0.18, x), ty, sz_lvl, hull_bvh, margin=0.020))
            c.tube(f"{sname} birch stringer {s_idx + 1}", s_pts, .0095, "plywood", 3)

        # Curved transverse laminated wooden ring frames tying stringers into floor & sill
        for r_idx, ty in enumerate(rib_ys):
            sx_sill, sz_sill = fuselage_sill_point(ty, fuse_bvh)
            f_pts = []
            for fz in (-0.21, -0.10, 0.04, 0.18, 0.32, 0.44, sz_sill - 0.018):
                ox = fuselage_outer_x(ty, fz, fuse_bvh)
                x = min(ox, sx_sill + 0.12) - 0.022
                if fz >= 0.42:
                    x = min(x, sx_sill + 0.008)
                f_pts.append(_clamp_inside_hull(side * max(0.18, x), ty, fz, hull_bvh, margin=0.018))
            c.tube(f"{sname} monocoque ring frame {r_idx + 1}", f_pts, .0115, "plywood", 3)

        # Inner sill coaming shelf along the open cockpit lip
        sill_in, sill_out = [], []
        for y in ys[5:-2:2]:
            sx, sz = fuselage_sill_point(y, fuse_bvh)
            sill_in.append(_clamp_inside_hull(side * (sx - 0.036), y, sz - 0.018, hull_bvh, margin=0.016))
            sill_out.append(_clamp_inside_hull(side * (sx - 0.008), y, sz - 0.010, hull_bvh, margin=0.014))
        c.skin(f"{sname} cockpit sill ledge", [sill_in, sill_out] if side > 0 else [sill_out, sill_in], "frame", thickness=0.005, smooth=False)

        # Side console mounting shelf bolted into the birch stringers (y in [-1.52, -0.96])
        shelf_in, shelf_out = [], []
        for sy in (-1.52, -1.38, -1.24, -1.10, -0.96):
            ox = min(fuselage_outer_x(sy, 0.19, fuse_bvh) - 0.032, 0.345)
            shelf_in.append((side * 0.215, sy, 0.195))
            shelf_out.append(_clamp_inside_hull(side * ox, sy, 0.195, hull_bvh, margin=0.028))
        c.skin(f"{sname} console deck", [shelf_in, shelf_out] if side > 0 else [shelf_out, shelf_in], "frame", thickness=0.010, smooth=False)
        for sy in (-1.46, -1.24, -1.02):
            c.rod(f"{sname} console strut", (side * 0.228, sy, 0.196), (side * 0.228, sy, -0.224), .0070, "frame", 10)

    # =========================================================================
    # ICONIC PADDED BROWN LEATHER OPEN-COCKPIT COAMING RIM
    # Wraps cleanly around the open cockpit sill aft of the windscreen (y=-1.285..-1.655)!
    # =========================================================================
    coaming_pts = []
    # Port sill (fwd -> aft)
    for k in range(10):
        cy = WS_AFT_Y - k * (WS_AFT_Y - (-1.635)) / 9.0
        sx, sz = fuselage_sill_point(cy, fuse_bvh)
        coaming_pts.append(_clamp_inside_hull(-(sx - 0.016), cy, sz - 0.002, hull_bvh, margin=0.016))
    # Curved rear coaming arc behind pilot head/shoulders
    for k in range(1, 12):
        ang = math.pi * k / 12.0  # pi/12 .. 11*pi/12 (-X -> aft center -> +X)
        cx = -0.155 * math.cos(ang)
        cy = -1.635 - 0.048 * math.sin(ang)
        cz = 0.538 + 0.014 * math.sin(ang)
        coaming_pts.append(_clamp_inside_hull(cx, cy, cz, hull_bvh, margin=0.016))
    # Starboard sill (aft -> fwd)
    for k in range(10):
        cy = -1.635 + k * (WS_AFT_Y - (-1.635)) / 9.0
        sx, sz = fuselage_sill_point(cy, fuse_bvh)
        coaming_pts.append(_clamp_inside_hull(+(sx - 0.016), cy, sz - 0.002, hull_bvh, margin=0.016))
    c.tube("Padded leather cockpit coaming rim", coaming_pts, .015, "leather", 4)

    # =========================================================================
    # PRESSED A-14 BUCKET SEAT, 8.5 MM BACKREST ARMOUR, HEADREST & 4-PT HARNESS
    # =========================================================================
    c.box("Pilot seat base frame", (0.0, -1.400, -0.145), (.36, .32, .050), "frame", .008)
    for sx in (-.150, .150):
        c.rod("Seat rear leg", (sx, -1.500, -0.218), (sx, -1.470, -0.125), .010, "steel", 12)
        c.rod("Seat front leg", (sx, -1.290, -0.218), (sx, -1.310, -0.125), .010, "steel", 12)
    c.box("Pilot seat cushion", (0.0, -1.388, -0.106), (.33, .30, .042), "leather", .012, smooth=True)
    for sx in (-.176, .176):
        c.box("Seat side cheek bolster", (sx, -1.415, -0.035), (.020, .28, .140), "frame", .006)
    c.box("Seat armoured backrest", (0.0, -1.552, 0.160), (.35, .024, .48), "frame", .006, (math.radians(-11), 0, 0))
    c.box("Seat leather back pad", (0.0, -1.532, 0.150), (.30, .030, .38), "leather", .010, (math.radians(-11), 0, 0), smooth=True)

    # 8.5 mm Soviet Type 24 armoured steel backplate & headrest support anchored into aft bulkhead
    c.plate("Rear 8.5mm armour plate", [
        (-.21, 0.18), (.21, 0.18), (.17, 0.46), (.115, 0.670), (-.115, 0.670), (-.17, 0.46),
    ], -1.586, .016, "frame", .004)
    for sx in (-.13, .13):
        c.rod("Rear armour tie brace", (sx, -1.586, 0.34), (sx, -1.650, 0.30), .010, "frame", 12)
    for ax in (-.15, -.07, .07, .15):
        for az in (0.28, 0.44):
            c.disk("Head armour bolt", (ax, -1.568, az), .0052, .005, "steel", 6, (0, 1, 0))
    c.box("Leather headrest bolster", (0.0, -1.545, 0.618), (.18, .054, .110), "leather", .022, smooth=True)
    c.box("Headrest mounting bracket", (0.0, -1.570, 0.618), (.14, .022, .068), "frame", .004)

    # 4-point Soviet canvas webbing harness + central quick-release buckle
    for sx in (-.105, .105):
        c.tube("Shoulder harness strap", [
            (sx * 0.78, -1.540, 0.375), (sx * 0.92, -1.505, 0.220), (sx, -1.455, 0.055), (sx * 0.45, -1.405, -0.062),
        ], .014, "webbing", 2)
        c.tube("Lap harness belt", [
            (sx * 1.45, -1.435, -0.085), (sx * 0.92, -1.392, -0.068), (sx * 0.28, -1.380, -0.062),
        ], .015, "webbing", 2)
    c.disk("Harness quick-release box", (0.0, -1.380, -0.058), .028, .014, "steel", 24, (0, 1, 0))
    c.disk("Harness release cap", (0.0, -1.372, -0.058), .016, .008, "alloy", 18, (0, 1, 0))

    # =========================================================================
    # VVS CAST RUDDER PEDALS (`RudderPedalLeft` / `RudderPedalRight`)
    # =========================================================================
    for side in (-1, 1):
        px = side * 0.132
        pname = "RudderPedalLeft" if side < 0 else "RudderPedalRight"
        pedal_parts = [
            c.rod("Rudder pedal torque arm", (px, -0.915, -0.210), (px, -0.875, -0.005), .010, "steel", 14),
            c.rod("Rudder pedal brace", (px + side * .016, -0.912, -0.212), (px + side * .016, -0.876, -0.035), .010, "steel", 14),
            c.plate("VVS cast rudder pedal", [
                (px - .040, -0.088), (px + .040, -0.088), (px + .044, -0.058),
                (px + .034, 0.044), (px - .034, 0.044), (px - .044, -0.058),
            ], -0.880, .016, "alloy", .005),
            c.tube("Rudder pedal toe strap", [
                (px - .038, -0.880, -0.055), (px - .038, -0.912, -0.040),
                (px, -0.918, -0.032), (px + .038, -0.912, -0.040), (px + .038, -0.880, -0.055),
            ], .0065, "leather", 3),
        ]
        for rz in (-0.062, -0.026, 0.010):
            pedal_parts.append(c.box("Pedal tread rib", (px, -0.884, rz), (.062, .006, .008), "steel", .001))
        c.animated_specs.append((pname, pedal_parts, (px, -0.880, -0.022), None))

    # =========================================================================
    # I-16 CONTROL COLUMN & RUBBER BELLOWS BOOT (`ControlColumn`)
    # =========================================================================
    boot_rings = []
    n_rad = 24
    for i in range(13):
        t = i / 12.0
        z = -0.180 + t * 0.086
        cy_r = -1.115 - t * 0.014
        base_r = 0.048 * (1.0 - t) + 0.019 * t
        pleat = 0.006 * math.sin(t * math.pi * 6.0) * math.sin(t * math.pi)
        rr = max(0.016, base_r + pleat)
        boot_rings.append([
            (rr * math.cos(math.tau * j / n_rad), cy_r + rr * math.sin(math.tau * j / n_rad), z)
            for j in range(n_rad)
        ])
    c.skin("Control column bellows boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True)

    col_parts = [
        c.tube("I-16 control column shaft", [
            (0.0, -1.115, -0.172), (0.0, -1.132, -0.070), (-.004, -1.155, 0.045), (-.006, -1.178, 0.140),
        ], .0155, "frame", 4),
        c.box("I-16 stick grip body", (-.006, -1.188, 0.195), (.044, .046, .110), "black", .015, (.18, 0, -.06)),
        c.box("I-16 stick weapon head", (-.006, -1.186, 0.246), (.050, .042, .028), "frame", .008),
        c.knob_sculpted("ShVAK 20mm fire button", -.015, -1.210, 0.244, .0095, .009, .0095, "red"),
        c.knob_sculpted("ShKAS 7.62mm fire button", .010, -1.210, 0.244, .0085, .008, .0085, "yellow"),
        c.strip("Wheel brake lever", (-.006, -1.162, 0.218), (-.006, -1.152, 0.164), .008, .014, "alloy"),
        c.rod("Trigger guard", (.016, -1.202, 0.194), (.016, -1.202, 0.238), .0042, "steel", 12),
    ]
    c.animated_specs.append(("ControlColumn", col_parts, (0.0, -1.115, -0.172), None))


# ---------------------------------------------------------------------------
# Open-Cockpit 2-Bay Wrap-Around Windscreen & Swept A-14 Frames
# ---------------------------------------------------------------------------


def build_open_windscreen(c: I16ShowcaseCockpit, ext: dict) -> dict:
    """Build exact open-cockpit windscreen glazing + frames sampled from `build_i16.windscreen_ring`."""
    inset = -0.0022  # 2.2 mm inside exterior `Canopy` (< 6 mm frame / < 8 mm glazing gates!)

    # 1. Flat central front windscreen pane (`ArmourPane`) snapped strictly inside exterior `Canopy` (< 3 mm!)
    canopy_bvh = ext["canopy_bvh"]

    def _canopy_z_at(x: float, y: float, z_fallback: float) -> float:
        h, _, _, _ = canopy_bvh.ray_cast(Vector((x, y, 1.3)), Vector((0.0, 0.0, -1.0)), 1.5)
        return h.z if h is not None else z_fallback

    z_bot_ext = 0.5 * (_canopy_z_at(-ARMOUR_HW_BOT + 0.004, ARMOUR_Y_BOT - 0.002, ARMOUR_Z_BOT) +
                       _canopy_z_at(+ARMOUR_HW_BOT - 0.004, ARMOUR_Y_BOT - 0.002, ARMOUR_Z_BOT))
    z_top_ext = 0.5 * (_canopy_z_at(-ARMOUR_HW_TOP + 0.004, ARMOUR_Y_TOP + 0.002, ARMOUR_Z_TOP) +
                       _canopy_z_at(+ARMOUR_HW_TOP - 0.004, ARMOUR_Y_TOP + 0.002, ARMOUR_Z_TOP))
    raw_bl = Vector((-ARMOUR_HW_BOT + 0.004, ARMOUR_Y_BOT - 0.002, z_bot_ext))
    raw_br = Vector((+ARMOUR_HW_BOT - 0.004, ARMOUR_Y_BOT - 0.002, z_bot_ext))
    raw_tr = Vector((+ARMOUR_HW_TOP - 0.004, ARMOUR_Y_TOP + 0.002, z_top_ext))
    raw_tl = Vector((-ARMOUR_HW_TOP + 0.004, ARMOUR_Y_TOP + 0.002, z_top_ext))
    pane_n = (raw_br - raw_bl).cross(raw_tl - raw_bl).normalized()
    if pane_n.y < 0:
        pane_n = -pane_n  # outward normal (+Y forward, +Z up)
    c_bl = raw_bl - pane_n * 0.0025
    c_br = raw_br - pane_n * 0.0025
    c_tr = raw_tr - pane_n * 0.0025
    c_tl = raw_tl - pane_n * 0.0025
    c.pane("ArmourPane", [tuple(c_bl), tuple(c_br), tuple(c_tr), tuple(c_tl)])

    # 2. Forward curved side cheeks (`QuarterPanes` — left & right outside the flat center!)
    q_ys = [WS_MID_Y + i * (WS_FOOT_Y - WS_MID_Y) / 8.0 for i in range(9)]
    q_objs = []
    for side in (-1, 1):
        side_rings = []
        for qy in q_ys:
            full = windscreen_ring(qy, count=33, inflate=inset, flatten_front=True)
            u = (qy - ARMOUR_Y_TOP) / max(1e-6, ARMOUR_Y_BOT - ARMOUR_Y_TOP)
            hw = ARMOUR_HW_TOP + (ARMOUR_HW_BOT - ARMOUR_HW_TOP) * u
            # Extract starboard (indices 0..10) or port (indices 22..32) cheek strictly outside flat center
            if side > 0:
                cheek = [p for p in full[:17] if p[0] >= hw - 0.005]
                # Ensure constant vertex count by resampling along arc from sill to flat-pane edge
                edge_pt = (hw, qy, ARMOUR_Z_TOP + (ARMOUR_Z_BOT - ARMOUR_Z_TOP) * u + inset)
            else:
                cheek = [p for p in reversed(full[16:]) if p[0] <= -(hw - 0.005)]
                edge_pt = (-hw, qy, ARMOUR_Z_TOP + (ARMOUR_Z_BOT - ARMOUR_Z_TOP) * u + inset)
            if not cheek:
                cheek = [full[0] if side > 0 else full[-1]]
            sill_pt = cheek[0]
            row = []
            for k in range(9):
                t = k / 8.0
                # Sample smooth superellipse from sill up to flat pane seam
                src_idx = min(len(cheek) - 1, int(round(t * (len(cheek) - 1))))
                if k == 0:
                    row.append(sill_pt)
                elif k == 8:
                    row.append(edge_pt)
                else:
                    # Interpolate smoothly along cheek points
                    pos = t * len(cheek)
                    i0 = min(len(cheek) - 1, int(pos))
                    i1 = min(len(cheek) - 1, i0 + 1)
                    f = pos - i0
                    p0 = Vector(cheek[i0])
                    p1 = Vector(cheek[i1]) if i1 < len(cheek) else Vector(edge_pt)
                    if i0 == len(cheek) - 1:
                        p1 = Vector(edge_pt)
                    row.append(tuple(p0.lerp(p1, f)))
            # Snap every cheek vertex cleanly onto exterior Canopy and inset 2.5 mm inward
            # (matching ArmourPane/HoodPane) so QuarterCheek_L/R never protrudes outside Canopy.
            snapped_row = []
            ctr_q = Vector((0.0, qy, 0.54))
            for pt in row:
                loc, _, _, _ = canopy_bvh.find_nearest(Vector(pt))
                if loc is not None:
                    rad = loc - ctr_q
                    if rad.length > 0.02:
                        snapped_row.append(tuple(ctr_q + rad * ((rad.length - 0.0025) / rad.length)))
                        continue
                snapped_row.append(pt)
            if side < 0:
                snapped_row = list(reversed(snapped_row))
            side_rings.append(snapped_row)
        q_objs.append(c.skin(f"QuarterCheek_{'R' if side > 0 else 'L'}", side_rings, "glass", smooth=True))
    q_joined = join_cockpit_meshes("QuarterPanes", q_objs, c.group)
    c.live.append(q_joined)

    # 3. Aft wrap-around slipstream deflector bay (`HoodPane`, y = WS_MID_Y..WS_AFT_Y, OPEN behind!)
    hood_ys = [WS_AFT_Y + i * (WS_MID_Y - WS_AFT_Y) / 10.0 for i in range(11)]
    hood_rings = []
    for yy in hood_ys:
        raw_ring = windscreen_ring(yy, count=33, inflate=inset, flatten_front=True)
        ctr_h = Vector((0.0, yy, 0.54))
        snapped_ring = []
        for pt in raw_ring:
            loc, _, _, _ = canopy_bvh.find_nearest(Vector(pt))
            if loc is not None:
                rad = loc - ctr_h
                if rad.length > 0.02:
                    snapped_ring.append(tuple(ctr_h + rad * ((rad.length - 0.0030) / rad.length)))
                    continue
            snapped_ring.append(pt)
        hood_rings.append(snapped_ring)
    hood_obj = c.skin("HoodPane", hood_rings, "glass", smooth=True)
    c.live.append(hood_obj)

    # 4. Thin swept U-channel windscreen arches, mullions & sill rails hugging exterior `Canopy` (< 4 mm!)
    # Section width <= 19 mm (<< 45 mm gate), depth <= 17 mm (<< 35 mm gate).
    bow_prof = [
        (-0.0085, 0.000), (0.0085, 0.000),
        (0.0095, 0.003), (0.0085, 0.011),
        (0.0055, 0.014), (0.0045, 0.0165),
        (-0.0045, 0.0165), (-0.0055, 0.014),
        (-0.0085, 0.011), (-0.0095, 0.003),
    ]
    light_prof = [(u * 0.80, v * 0.82) for u, v in bow_prof]

    foot_bow = windscreen_ring(WS_FOOT_Y, count=33, inflate=inset, flatten_front=True)
    mid_bow = windscreen_ring(WS_MID_Y, count=33, inflate=inset, flatten_front=True)
    aft_bow = windscreen_ring(WS_AFT_Y, count=33, inflate=inset, flatten_front=False)

    shadows = []
    for name, bow, prof, bow_y, screws in (
        ("Inner Foot", foot_bow, light_prof, WS_FOOT_Y, (6, 16, 26)),
        ("Inner Windscreen", mid_bow, bow_prof, WS_MID_Y, (4, 10, 16, 22, 28)),
        ("Inner AftBow", aft_bow, light_prof, WS_AFT_Y, (6, 16, 26)),
    ):
        ctr = Vector((0.0, bow_y, 0.45))
        c.swept_section(
            name, bow, prof, lambda p, cc=ctr: (cc - p).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
        )
        shadows.append(c.tube(f"{name} shadow", bow, .005, "frame", 3))
        for idx in screws:
            p = Vector(bow[idx])
            in_n = (ctr - p).normalized()
            c.screw(tuple(p + in_n * .014), .0024, tuple(in_n))
        lift = .0165 if prof is bow_prof else .0165 * .82
        rivet_polyline(c, f"{name} rivet", bow, lambda p, cc=ctr: (cc - p).normalized(), lift, every=4, radius=.0015, skip_ends=3)

    # Diagonal windscreen corner mullions framing the flat front pane (strictly anchored into foot_bow & mid_bow!)
    for side in (-1, 1):
        sfx = "R" if side > 0 else "L"
        p_bot = Vector((side * ARMOUR_HW_BOT, ARMOUR_Y_BOT, ARMOUR_Z_BOT + inset))
        p_top = Vector((side * ARMOUR_HW_TOP, ARMOUR_Y_TOP, ARMOUR_Z_TOP + inset))
        m_pts = [tuple(p_bot.lerp(p_top, k / 6.0)) for k in range(7)]
        c.swept_section(
            f"Inner Mullion{sfx}", m_pts, light_prof,
            lambda _p, s=side: Vector((-s * 0.28, -0.78, -0.56)).normalized(),
            "frame", split_deg=24.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
        )
        shadows.append(c.tube(f"Mullion{sfx} shadow", m_pts, .0045, "frame", 2))

    # Port & starboard windscreen sill rails running continuously along the glazing base
    sill_prof = [
        (-0.0080, 0.000), (0.0080, 0.000),
        (0.0090, 0.003), (0.0080, 0.012),
        (0.0048, 0.015), (-0.0048, 0.015),
        (-0.0080, 0.012), (-0.0090, 0.003),
    ]
    for side in (-1, 1):
        sfx = "R" if side > 0 else "L"
        s_pts = []
        for k in range(13):
            sy = WS_AFT_Y + k * (WS_FOOT_Y - WS_AFT_Y) / 12.0
            ring = windscreen_ring(sy, count=33, inflate=inset, flatten_front=True)
            s_pts.append(ring[0] if side > 0 else ring[-1])
        c.swept_section(
            f"Inner WindscreenSill{sfx}", s_pts, sill_prof,
            lambda _p, s=side: Vector((-s * 0.85, 0.0, -0.45)).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6),
        )
        shadows.append(c.tube(f"WindscreenSill{sfx} shadow", s_pts, .0045, "frame", 2))

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))
    rake_deg = math.degrees(math.atan2(pane_n.z, pane_n.y))
    return {"windscreen_rake_deg": round(rake_deg, 2), "windscreen_normal": [round(v, 4) for v in pane_n]}


# ---------------------------------------------------------------------------
# VVS Metric Shvetsov M-63 Instrument Panel & Centered PAK-1 Reflector Sight
# ---------------------------------------------------------------------------


def build_panel_and_sight(c: I16ShowcaseCockpit, ext: dict) -> None:
    panel_y = -0.945
    panel_objs_before = set(c.group.objects)

    # Compact arched Polikarpov I-16 dark-charcoal crinkle-enamel main instrument board
    main_outline = [
        (-.236, 0.285), (.236, 0.285),
        (.248, 0.405), (.232, 0.540),
        (.168, 0.574), (-.168, 0.574),
        (-.232, 0.540), (-.248, 0.405),
    ]
    c.panel_plate("Main instrument panel", main_outline, panel_y, .016, "panel", "frame", .003)

    # Shock-mounted Blind-Flying subpanel plate (left/center flight group)
    blind_outline = [
        (-.210, 0.376), (.036, 0.376),
        (.040, 0.556), (-.206, 0.556),
    ]
    c.panel_plate("Blind-flying subpanel", blind_outline, panel_y - .005, .006, "blind", "frame", .002)

    # Padded brown-leather anti-glare crash pad roll along top arch of panel
    c.tube("Panel glare brow roll", [
        (-.226, panel_y - .008, 0.546), (-.162, panel_y - .014, 0.576),
        (0.0, panel_y - .018, 0.582), (.162, panel_y - .014, 0.576), (.226, panel_y - .008, 0.546),
    ], .012, "leather", 4)

    # Type identification placard centered under brow
    c.placard_front("Type", 0.0, panel_y - .014, 0.560, 0.098, 0.022)

    # Side gusset brackets anchoring panel solidly into the wooden monocoque ring frames
    for side in (-1, 1):
        c.box(f"Panel side mount {'R' if side > 0 else 'L'}", (side * .228, panel_y + .018, 0.415), (.048, .052, .180), "frame", .005)
        for sz in (0.34, 0.42, 0.50):
            c.rivet("Panel mount rivet", (side * .234, panel_y - .001, sz), (0, -1, 0), .0022, "zinc")

    # 1. Row 1 — Flight & Primary M-63 Engine Dials (clean spacing, zero overlaps!)
    c.instrument("Airspeed", -.164, panel_y - .006, 0.502, .027, "needle", flange_mat="frame")
    c.instrument("Horizon", -.086, panel_y - .006, 0.514, .028, "horizon", flange_mat="frame")
    # Curved glass inclinometer tube + live SlipBall directly below HorizonBall
    c.box("Slip inclinometer housing", (-.086, panel_y - .014, 0.478), (.044, .009, .012), "black", .002)
    c.rod("Slip glass tube", (-.103, panel_y - .019, 0.478), (-.069, panel_y - .019, 0.478), .0036, "sight_glass", 12)
    slip_ball = c.knob_sculpted("SlipBall", -.086, panel_y - .020, 0.478, .0036, .0036, .0036, "ink")
    c.live.append(slip_ball)

    c.instrument("Climb", -.008, panel_y - .006, 0.512, .027, "needle", flange_mat="frame")
    c.instrument("Rpm", .070, panel_y - .004, 0.512, .027, "needle", flange_mat="frame")
    c.instrument("Boost", .148, panel_y - .004, 0.502, .027, "needle", flange_mat="frame")

    # 2. Row 2 — Navigation & M-63 CHT / Oil Temp / Fuel
    c.instrument("Altitude", -.164, panel_y - .006, 0.426, .027, "needle", flange_mat="frame")
    c.needle("NeedleAltitudeThousands", (-.164, panel_y - .018, 0.426), .027 * .58, width=.0020)
    c.instrument("Direction", -.086, panel_y - .006, 0.426, .027, "card", flange_mat="frame")
    # Live M-63 radial cylinder head temperature (0..300 C driven by NeedleCoolant!)
    c.instrument("Coolant", -.008, panel_y - .004, 0.430, .026, "needle", flange_mat="frame")
    c.instrument("OilTemp", .070, panel_y - .004, 0.430, .026, "needle", flange_mat="frame")
    c.instrument("Fuel", .148, panel_y - .004, 0.426, .026, "needle", flange_mat="frame")

    # 3. Row 3 — AChS-1 Clock, Undercarriage Indicator, Oil Pressure, Air Pressure & Weapons Arming
    c.instrument("Clock", -.164, panel_y - .004, 0.344, .023, None, flange_mat="frame")

    # Mechanical / Lamp Undercarriage Indicator (`GearDownLeft`, `GearUp`, `GearDownRight`)
    c.box("Gear indicator housing", (-.086, panel_y - .008, 0.344), (.074, .014, .052), "black", .002)
    c.placard_front("Gear", -.086, panel_y - .016, 0.358, 0.064, 0.018)
    for gx, gname, gmat in (
        (-.106, "GearDownLeft", "green"),
        (-.086, "GearUp", "red"),
        (-.066, "GearDownRight", "green"),
    ):
        c.disk("Gear lamp bezel", (gx, panel_y - .016, 0.332), .0080, .006, "steel", 16, (0, 1, 0))
        c.live.append(c.disk(gname, (gx, panel_y - .020, 0.332), .0058, .005, gmat, 16, (0, 1, 0)))

    c.instrument("OilPressure", -.008, panel_y - .004, 0.344, .022, None, flange_mat="frame")
    c.instrument("AirPressure", .062, panel_y - .004, 0.344, .022, None, flange_mat="frame")

    # 2x ShVAK 20 mm, 2x ShKAS 7.62 mm & 6x RS-82 ESBR-3 Salvo Arming Box
    c.box("Weapons control plate", (.146, panel_y - .006, 0.344), (.094, .011, .060), "black", .002)
    for wx, wmat in ((.118, "red"), (.146, "yellow"), (.174, "amber")):
        c.disk("Weapon arming collar", (wx, panel_y - .013, 0.354), .0058, .004, "steel", 14)
        c.rod("Weapon arming toggle", (wx, panel_y - .015, 0.354), (wx, panel_y - .026, 0.360), .0024, wmat, 10)
    c.placard_front("Weapons", .146, panel_y - .014, 0.326, 0.084, 0.020)

    # Ergonomic -16 deg panel tilt (normal aimed right up toward open-cockpit pilot eye!)
    bpy.context.view_layer.update()
    panel_piv = Vector((0.0, panel_y, 0.435))
    panel_rot = Matrix.Translation(panel_piv) @ Matrix.Rotation(math.radians(-16.0), 4, "X") @ Matrix.Translation(-panel_piv)
    for o in c.group.objects:
        if o not in panel_objs_before and o.type == "MESH":
            o.matrix_world = panel_rot @ o.matrix_world

    # =========================================================================
    # PAK-1 VVS REFLECTOR GUNSIGHT (Centered 0.00 mm on Pilot Eye Boreline!)
    # =========================================================================
    eye = pilot_eye_blender(CARD_AUDIT_ID)
    ez = eye.z  # 0.765 m
    sy = -1.070  # 270 mm ahead of pilot eye (-1.340), >= 66 mm aft of flat windscreen!

    # Steel pedestal bolted solidly to forward glare deck (y=-0.920, z=0.591)
    c.box("PAK-1 glare deck baseplate", (0.0, -0.920, 0.591), (.072, .052, .016), "frame", .003)
    c.tube("PAK-1 tubular pedestal", [
        (0.0, -0.920, 0.597), (0.0, -0.970, 0.627), (0.0, -1.025, 0.653), (0.0, sy, 0.672),
    ], .0092, "frame", 4)
    c.box("PAK-1 cradle bracket", (0.0, sy, 0.672), (.060, .050, .014), "frame", .004)

    # PAK-1 Cast Optical Housing (top at z = 0.715 -> 50 mm below eye boreline, well below reticle ring!)
    c.box("PAK-1 optical housing", (0.0, sy, 0.694), (.058, .068, .042), "black", .007, (math.radians(-8), 0, 0))
    for rz in (0.684, 0.694, 0.704):
        c.box("PAK-1 cooling rib", (0.0, sy, rz), (.062, .052, .0028), "frame", .001, (math.radians(-8), 0, 0))
    c.disk("PAK-1 rheostat knob", (-.033, sy, 0.694), .0080, .009, "brass", 16, (1, 0, 0))
    c.disk("PAK-1 dimmer collar", (.033, sy, 0.694), .0080, .009, "steel", 16, (1, 0, 0))
    coil_pts = [(.024, sy + .016, 0.684)] + [
        (.026 + .006 * math.cos(k * math.tau / 8), sy + .022 + k * .014, 0.678 - k * .010 + .003 * math.sin(k * math.tau / 8))
        for k in range(1, 9)
    ] + [(.022, -0.920, 0.592)]
    c.tube("PAK-1 power cable", coil_pts, .0022, "rubber", 3)

    # Collimator ferrule & coated lens
    c.disk("Collimator ferrule", (0.0, sy, 0.718), .022, .009, "steel", 28, (0, 0, 1))
    c.disk("Collimator lens", (0.0, sy, 0.723), .018, .004, "blue", 24, (0, 0, 1))

    # Open-top 45 deg ReflectorPane centered strictly at (0.0, -1.070, +0.765) — 0.00 mm offset!
    reflector = [
        (-.040, sy - .017, ez - .023), (.040, sy - .017, ez - .023),
        (.040, sy + .017, ez + .023), (-.040, sy + .017, ez + .023),
    ]
    c.pane("ReflectorPane", reflector)
    rn = (Vector(reflector[1]) - Vector(reflector[0])).cross(Vector(reflector[3]) - Vector(reflector[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0036) for p in reflector]
    c.mesh("Reflector polished edge", [*reflector, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)
    for side_ear in (-1, 1):
        ev, ef = corner_ear(
            reflector[0], reflector[1], reflector[3], side_ear, 0.0036,
            0.0005, 0.0038, 0.009, 0.017, 0.0032, 0.0022, 0.0022,
        )
        sfx = "R" if side_ear > 0 else "L"
        c.mesh(f"PAK-1 corner ear {sfx}", ev, ef, "frame", smooth=False)
        px = side_ear * .0425
        c.disk("PAK-1 thumbscrew", (px + side_ear * .003, sy - .011, ez - .016), .0038, .005, "steel", 12, (1, 0, 0))
        c.box(f"PAK-1 fork boss {sfx}", (side_ear * .028, sy - .012, 0.704), (.012, .016, .018), "frame", .002)
        c.tube(
            f"PAK-1 reflector arm {sfx}",
            [
                (side_ear * .028, sy - .012, 0.704),
                (side_ear * .041, sy - .013, 0.724),
                (px, sy - .013, ez - .020),
            ],
            .0040, "frame", 3,
        )

    # Folded smoked sun filter ahead of combiner top edge (still >= 50 mm aft of windscreen!)
    hinged_sun_filter(
        c, "PAK-1 sun filter",
        (-.034, sy + .018, ez + .023), (.034, sy + .018, ez + .023),
        (0.0, .020, -.015), .017,
    )


# ---------------------------------------------------------------------------
# Port M-63 Quadrant & Cowl Shutters; Starboard Manual Cable Gear Hand-Crank!
# ---------------------------------------------------------------------------


def build_consoles(c: I16ShowcaseCockpit, ext: dict) -> None:
    z_top = 0.200

    # =========================================================================
    # PORT CONSOLE:
    # 1. Triple M-63 Quadrant (`ThrottleLever`, `PropLever`, `MixtureLever`)
    # 2. Spoked Pitch Trim Handwheel (`ElevatorTrimWheel`)
    # 3. Mechanical Flap Lever (`FlapLever`)
    # 4. M-63 Frontal Cowling Shutter Handwheel (`CowlShutters`)
    # =========================================================================

    # 1. Triple M-63 Quadrant (Throttle / AV-1 Prop Pitch / Altitude Corrector)
    c.box("M-63 quadrant housing", (-.275, -1.16, z_top + .022), (.088, .185, .042), "frame", .006)
    for qx in (-.253, -.275, -.297):
        c.box("Quadrant guide slot", (qx, -1.16, z_top + .044), (.011, .158, .008), "steel", .0015)

    throttle_parts = [
        c.rod("Throttle lever arm", (-.253, -1.16, z_top + .026), (-.253, -1.145, z_top + .100), .0062, "steel", 14),
        c.rod("Throttle cross grip", (-.271, -1.145, z_top + .100), (-.235, -1.145, z_top + .100), .0092, "black", 18),
        c.knob_sculpted("Throttle ball knob", -.253, -1.145, z_top + .108, .012, .012, .012, "black"),
    ]
    c.animated_specs.append(("ThrottleLever", throttle_parts, (-.253, -1.16, z_top + .024), None))

    prop_parts = [
        c.rod("AV-1 prop lever arm", (-.275, -1.16, z_top + .026), (-.275, -1.170, z_top + .090), .0052, "steel", 12),
        c.knob_sculpted("AV-1 prop knob", -.275, -1.170, z_top + .096, .0105, .0105, .0105, "green"),
    ]
    c.animated_specs.append(("PropLever", prop_parts, (-.275, -1.16, z_top + .024), None))

    mixture_parts = [
        c.rod("Altitude corrector arm", (-.297, -1.16, z_top + .026), (-.297, -1.188, z_top + .082), .0048, "steel", 12),
        c.knob_sculpted("Altitude corrector red knob", -.297, -1.188, z_top + .088, .0098, .0098, .0098, "red"),
    ]
    c.animated_specs.append(("MixtureLever", mixture_parts, (-.297, -1.16, z_top + .024), None))

    c.disk("Quadrant friction lock", (-.228, -1.16, z_top + .022), .014, .010, "black", 18, (1, 0, 0))
    c.placard_console("ThrottleQuad", -.238, -1.16, z_top + .046, 0.135, 0.030, side=-1)

    # 2. Spoked Pitch Trim Handwheel (`ElevatorTrimWheel`)
    c.box("Trim wheel mount block", (-.234, -1.33, z_top + .016), (.028, .105, .032), "frame", .004)
    before_etw = set(c.group.objects)
    knurled_handwheel(
        c, "ElevatorTrimWheel", (-.224, -1.33, z_top + .020), (1, 0, 0),
        .050, .0072, "black", teeth=40, spokes=4, spoke_mat="steel", hub_r=.012, hub_len=.010,
    )
    etw_parts = [o for o in c.group.objects if o not in before_etw]
    c.animated_specs.append(("ElevatorTrimWheel", etw_parts, (-.224, -1.33, z_top + .020), None))
    c.placard_console("Trim", -.274, -1.33, z_top + .016, 0.084, 0.023, side=-1)

    # 3. Mechanical Landing Flap Lever (`FlapLever`)
    c.box("Flap sector quadrant", (-.284, -1.45, z_top + .018), (.050, .082, .034), "frame", .005)
    flap_parts = [
        c.disk("Flap pivot boss", (-.284, -1.45, z_top + .035), .011, .010, "steel", 16, (1, 0, 0)),
        c.rod("Flap selector arm", (-.284, -1.45, z_top + .035), (-.274, -1.425, z_top + .088), .0048, "steel", 12),
        c.knob_sculpted("Flap yellow ball grip", -.273, -1.422, z_top + .092, .010, .010, .010, "yellow"),
    ]
    c.animated_specs.append(("FlapLever", flap_parts, (-.284, -1.45, z_top + .035), None))
    c.placard_console("Flap", -.246, -1.45, z_top + .014, 0.078, 0.021, side=-1)

    # 4. M-63 Frontal Cowling Shutter Handwheel on lower port wall
    c.box("Cowl shutter drive bracket", (-.290, -1.26, 0.090), (.034, .095, .044), "frame", .004)
    knurled_handwheel(c, "CowlShutterWheel", (-.268, -1.26, 0.090), (1, 0, 0), .032, .006, "black", teeth=24, spokes=3, spoke_mat="steel", hub_r=.009, hub_len=.010)
    c.placard_side("CowlShutters", -.268, -1.26, 0.138, 0.092, 0.024, side=-1)

    # =========================================================================
    # STARBOARD CONSOLE — ICONIC I-16 MANUAL CABLE LANDING-GEAR HAND-CRANK!
    # Famously required 44 vigorous turns by the pilot's right hand to retract/lower!
    # =========================================================================

    # 1. Manual Cable Undercarriage Winch & Folding Hand-Crank (`GearLever`)
    winch_x = 0.278
    winch_y = -1.220
    winch_z = z_top + 0.068
    c.box("Gear winch mounting plate", (winch_x + .018, winch_y, winch_z), (.026, .148, .125), "frame", .005)
    c.disk("Gear winch cable drum", (winch_x - .002, winch_y, winch_z), .050, .032, "frame", 28, (1, 0, 0))
    c.disk("Gear winch ratchet wheel", (winch_x - .018, winch_y, winch_z), .040, .010, "steel", 24, (1, 0, 0))
    # Twin retraction steel cables diving from winch drum down to the center-wing pulley box
    for cy_off in (-.028, .028):
        c.rod("Gear retraction steel cable", (winch_x - .002, winch_y + cy_off, winch_z - .038), (winch_x - .010, winch_y + cy_off, -0.185), .0032, "steel", 8)
    # Ratchet release dog & red stop-pawl
    c.box("Gear ratchet lock lever", (winch_x - .018, winch_y + .046, winch_z + .038), (.014, .038, .016), "red", .003)

    # Animated crank arm + wooden/Bakelite turning handle (`GearLever`)
    gear_crank_parts = [
        c.disk("Gear crank hub", (winch_x - .026, winch_y, winch_z), .016, .014, "steel", 18, (1, 0, 0)),
        c.strip("Gear crank steel arm", (winch_x - .032, winch_y, winch_z), (winch_x - .036, winch_y + .068, winch_z + .062), .014, .010, "steel"),
        c.rod("Gear crank handle spindle", (winch_x - .036, winch_y + .068, winch_z + .062), (winch_x - .088, winch_y + .068, winch_z + .062), .0058, "steel", 12),
        c.disk("Gear crank grip sleeve", (winch_x - .066, winch_y + .068, winch_z + .062), .0125, .044, "oxide", 18, (1, 0, 0)),
        c.knob_sculpted("Gear crank grip cap", winch_x - .088, winch_y + .068, winch_z + .062, .012, .012, .012, "black"),
    ]
    c.animated_specs.append(("GearLever", gear_crank_parts, (winch_x - .026, winch_y, winch_z), None))
    c.placard_side("GearCrank", winch_x - .008, winch_y, winch_z + .088, 0.112, 0.028, side=1)

    # 2. Starboard Engine Ignition, Magneto & Primer Controls (forward of winch)
    c.box("Ignition control block", (.272, -1.03, z_top + .018), (.082, .100, .034), "frame", .005)
    c.disk("Magneto switch bezel", (.256, -1.01, z_top + .038), .016, .008, "steel", 18, (0, 0, 1))
    c.box("Magneto key lever", (.256, -1.01, z_top + .046), (.024, .008, .016), "black", .002)
    c.box("Starter button guard", (.286, -1.05, z_top + .042), (.024, .028, .020), "red", .003)
    c.rod("Starter air toggle", (.286, -1.05, z_top + .034), (.286, -1.042, z_top + .058), .0032, "alloy", 10)
    c.placard_console("Ignition", .254, -1.07, z_top + .038, 0.084, 0.022, side=1)

    # 3. Aft Starboard Electrical Switchboard & Circuit Breakers (aft of winch)
    c.box("Electrical switchboard chassis", (.276, -1.43, z_top + .020), (.092, .180, .036), "frame", .006)
    c.box("Electrical Bakelite face", (.276, -1.43, z_top + .040), (.080, .164, .008), "black", .002)
    for col_x in (.258, .292):
        for row_i in range(5):
            by = -1.362 - row_i * 0.034
            c.disk("Breaker collar", (col_x, by, z_top + .046), .0068, .006, "steel", 14, (0, 0, 1))
            c.disk("Breaker plunger", (col_x, by, z_top + .053), .0048, .010, "black", 12, (0, 0, 1))
            c.disk("Breaker white cap", (col_x, by, z_top + .059), .0034, .003, "ink", 10, (0, 0, 1))
    for gy in (-1.348, -1.416, -1.484):
        c.tube("Breaker guard hoop", [
            (.244, gy, z_top + .044), (.244, gy, z_top + .062), (.306, gy, z_top + .062), (.306, gy, z_top + .044),
        ], .0019, "steel", 2)
    c.placard_console("Electrical", .234, -1.43, z_top + .044, 0.106, 0.024, side=1)

    # Clipped multi-strand cable looms along both lower cockpit walls
    for side in (-1, 1):
        cable_loom(
            c, f"{'Port' if side < 0 else 'Starboard'} wall loom",
            [(side * .265, -1.56, -0.155), (side * .265, -1.32, -0.152), (side * .265, -1.08, -0.152), (side * .265, -0.88, -0.155)],
            strands=4, r=.0020,
        )


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: I16ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    rings = []
    for y in (-1.75, -1.58, -1.38, -1.14, -0.94, -0.72):
        sx, sz = fuselage_sill_point(y, fuse_bvh)
        ox = min(fuselage_outer_x(y, sz, fuse_bvh), sx + 0.03) - 0.016
        ox_mid = fuselage_outer_x(y, 0.12, fuse_bvh) - 0.016
        rings.append([
            (ox, y, sz), (ox_mid, y, 0.12), (ox_mid * 0.65, y, -0.24),
            (-ox_mid * 0.65, y, -0.24), (-ox_mid, y, 0.12), (-ox, y, sz),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-.236, 0.285), (.236, 0.285), (.236, 0.540), (.168, 0.574), (-.168, 0.574), (-.236, 0.540),
    ], -0.935, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-.21, 0.18), (.21, 0.18), (.17, 0.46), (.115, 0.670), (-.115, 0.670), (-.17, 0.46),
    ], -1.592, .012, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="i16_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "i16_cockpit_atlas.png")
        subprocess.run(
            ["python3", __file__, "--gen-maps-dir", str(tmp_dir), "--atlas-out", atlas_path],
            check=True,
        )
        surface_maps = {
            key: (
                str(tmp_dir / f"{key}_alb.png"),
                str(tmp_dir / f"{key}_nrm.png"),
                str(tmp_dir / f"{key}_orm.png"),
            )
            for key in ("crinkle", "plywood", "metal", "frame", "steel", "leather", "rubber")
        }

        c = I16ShowcaseCockpit(atlas_path, surface_maps)
        build_tub_and_woodwork(c, ext)
        ws_info = build_open_windscreen(c, ext)
        build_panel_and_sight(c, ext)
        build_consoles(c, ext)
        build_shadow_proxy(c, ext)
        c.export(output, ext)
        print(f"[i16-cockpit] windscreen={ws_info}")


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_i16_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/i16/model/i16_lod0.glb"))
    parser.add_argument("--output", type=Path, default=Path("game/assets/aircraft/i16/model/i16_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
