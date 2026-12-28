"""Build the showcase Yakovlev Yak-3 hero 3D cockpit (Spec 0011 W3-01 / Spec 0016).

Refitted directly to `yak3_lod0.glb` exterior BVHs (`FuselageFront`, `FuselageCenter`,
`FuselageRear`, `Canopy`, `CanopyHoodGlass`, `RearCanopyGlass`) with zero exterior hull
penetration and zero floating parts:
- Authentic VVS A-14 steel-grey cabin tub with exposed welded 30KhGSA chrome-moly
  tubular steel side trusses, gussets, floor ribs, torque tunnel, and forward/aft bulkheads.
- Curved frameless-style blown outer Plexiglas windscreen (`QuarterPanes` + `HoodPane`)
  enclosing the 64 mm flat internal laminated armoured glass slab (`ArmourPane` +
  translucent green `ArmourEdge` + bolted A-14 steel subframe & struts).
- Centered PBP-1A reflector gunsight on the pilot eye boreline (`ReflectorPane` UV-mapped
  for `cockpit_gunsight.gdshader`), corner-ear clips, folded sun filter, and power lead.
- 2048x2048 7x7 VVS metric VK-105PF2 dial & placard atlas (US-800 0-800 km/h, AGP-2
  horizon + slip ball, VR-30 +-30 m/s, VD-12 100m/km altimeter, KI-11 compass, TE-22
  0-3500 RPM, MV-12 300-1200 mmHg boost, TUE-48 water 0-140 C & oil 0-120 C, fuel 272 kg,
  AChS-1 clock, pneumatic air & KPA-3B oxygen gauges) calibrated 1:1 to `Fit.VvsFighter`.
- 512x512 seamless procedural PBR albedo + normal + ORM surface maps wired to
  Principled BSDF + baked vertex `ContactAO`.
- Port VK-105PF2 triple engine quadrant (`ThrottleLever`, `PropLever`, `MixtureLever`),
  spoked `ElevatorTrimWheel`, pneumatic `GearLever` & `FlapLever`, radiator shutter wheels,
  Yak-3 curved `ControlColumn` w/ twin-weapon ring grip, cast VVS `RudderPedalLeft/Right`,
  pressed A-14 bucket seat + 8.5 mm rear head armour + 4-point canvas harness, and
  starboard RSI-4M radio / electrical panel / KPA-3B oxygen regulator + corrugated hose.
- Preserves 100% of `FighterCockpit.cs` (`Fit.VvsFighter`) moving, glazing, lamp,
  control, and shadow nodes.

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
        corrugated_hose,
        knurled_handwheel,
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
# 2048x2048 VVS Yak-3 Metric Dial & Placard Atlas (7x7 @ 292 px)
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "yak3"
# Spec 0119 (Y3-2): the cockpit sits 0.525 m further forward than it was built. Everything below keeps
# the fitted stations of the *cockpit frame*; the exterior is sampled moved back by this amount, and
# export() moves the finished cockpit forward again. Same number as CANOPY_DY in refine_yak3.py.
COCKPIT_DY = 0.525
ART_PX = 512

YAK3_BEZEL_CODE: dict[str, str] = {
    "Rpm": "yellow",
    "Boost": "yellow",
    "Coolant": "green",
    "OilTemp": "oxide",
    "Fuel": "red",
    "AirPressure": "steel",
    "Oxygen": "blue",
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
    "Clock": ("ЧАСЫ", "АЧС-1", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "AirPressure": ("ВОЗДУХ", "кг/см²", (0, 10, 20, 30, 40, 50), (-135, -81, -27, 27, 81, 135), 2),
    "Oxygen": ("КИСЛОРОД", "атм", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
}

YAK3_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(120, 150, (206, 46, 36))],
    "Rpm": [(4, 65, (64, 158, 74)), (65, 74, (214, 168, 48)), (74, 135, (206, 46, 36))],
    "Boost": [(-52, 21, (64, 158, 74)), (21, 52, (214, 168, 48)), (52, 135, (206, 46, 36))],
    "Coolant": [(0, 90, (64, 158, 74)), (90, 124, (214, 168, 48)), (124, 135, (206, 46, 36))],
    "OilTemp": [(-22, 68, (64, 158, 74)), (68, 112, (214, 168, 48)), (112, 135, (206, 46, 36))],
    "Fuel": [(-135, -98, (206, 46, 36))],
    "AirPressure": [(-135, -81, (206, 46, 36)), (-27, 135, (72, 156, 84))],
    "Oxygen": [(-135, -80, (206, 46, 36)), (-45, 135, (56, 138, 188))],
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
    "Oxygen": "КПА-3Б",
}

# Aspect-true VVS Yak-3 placards: (line1, line2, aspect_w_over_h, style)
YAK3_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Type": ("ЯК-3 · ВК-105ПФ2", "Vmax 720 км/ч · ВМГ 2700 об/мин", 4.4, "dark"),
    "ThrottleQuad": ("ГАЗ · ШАГ ВИНТА · СМЕСЬ", "МАЛ.  —  ФОРСАЖ  /  ВЫС. КОРР.", 4.4, "dark"),
    "Trim": ("ТРИММЕР Р.В.", "НА ПИКИР.  /  НА КАБРИР.", 3.6, "dark"),
    "Flap": ("ЩИТКИ", "УБРАНО  ·  ВЫПУЩЕНО", 3.6, "dark"),
    "Gear": ("ШАССИ", "УБРАНО  ·  ВЫПУЩЕНО", 3.6, "dark"),
    "Radiator": ("РАДИАТОРЫ", "ВОДА  ·  МАСЛО  (ОТКР/ЗАКР)", 3.8, "dark"),
    "Weapons": ("ШВАК 20 мм · 2× УБС 12,7", "ПЕРЕЗАРЯДКА · ПРЕДОХРАНИТ.", 4.1, "red"),
    "Radio": ("РСИ-4М «МАЛЮТКА»", "ПРИЕМ  ·  ПЕРЕДАЧА", 4.0, "dark"),
    "Electrical": ("ЭЛЕКТРОЩИТОК · УФО", "МАГНЕТО 0·1·2·1+2 · АЗС", 4.6, "dark"),
    "Ignition": ("ЗАПУСК ДВИГАТЕЛЯ", "ВОЗДУХ · МАГНЕТО · ЗАЛИВКА", 3.8, "red"),
    "CanopyRelease": ("АВАРИЙНЫЙ СБРОС", "ФОНАРЯ — ТЯНУТЬ НА СЕБЯ", 3.6, "red"),
    "OxygenValve": ("КИСЛОРОД КПА-3Б", "ОТКР.  /  ЗАКР.", 3.8, "blue"),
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


def generate_yak3_atlas(path: str) -> None:
    """Paint the crisp 2048x2048 7x7 VVS Yak-3 metric dial & placard atlas."""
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

    for idx, (name, spec) in enumerate(YAK3_DIALS.items()):
        rng = random.Random(idx * 105 + 1944)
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
        # Authentic VVS luminous pale-greenish/warm-white phosphor paint on matte black dials
        ink = (232, 242, 216)
        muted = (164, 178, 158)
        label, unit, marks, angles, divisions = spec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(54, 62, 66), width=2)
        for a0, a1, col in YAK3_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=11)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 188)), fill=ink, width=8)
            if str(mark):
                if name in {"Airspeed", "Boost"}:
                    fsize, rad_txt = 26, 150
                elif name == "Fuel":
                    fsize, rad_txt = 28, 148
                elif len(marks) <= 7:
                    fsize, rad_txt = 36, 152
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
            f_lbl = fonts[24 if len(label) > 8 else 30]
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

        elif name in {"Oxygen", "AirPressure", "Clock"}:
            ang_park = {"Oxygen": 52.0, "AirPressure": 68.0, "Clock": 312.0}[name]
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

    for name, (l1, l2, aspect, style) in YAK3_PLACARDS.items():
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
    """Synthesize seamless 512x512 procedural VVS A-14 Steel-Grey, crinkle, steel & rubber PBR maps."""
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
        nx, ny = -dx, dy  # OpenGL: green points up, array rows run down
        inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
        rgb = np.stack([(nx * inv * 0.5 + 0.5), (ny * inv * 0.5 + 0.5), (nz * inv * 0.5 + 0.5)], axis=-1)
        return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)

    # 1. VVS Matte Dark-Charcoal Crinkle-Enamel Instrument Panel (#262a2e)
    crinkle_h = 0.55 * _tile_noise(160) + 0.35 * _tile_noise(96) + 0.20 * _tile_noise(32)
    crinkle_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_albedo[..., 0] = np.clip(38 + crinkle_h * 20, 20, 62)
    crinkle_albedo[..., 1] = np.clip(42 + crinkle_h * 20, 24, 66)
    crinkle_albedo[..., 2] = np.clip(46 + crinkle_h * 22, 28, 72)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.1)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(178 + crinkle_h * 30, 134, 228)
    crinkle_orm[..., 2] = 18

    # 2. VVS A-14 Steel-Grey Interior Enamel (#5d6973) for cabin sidewalls & birch/plywood backing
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

    # 3. VVS A-14 Satin Structural Tube-Truss, Canopy Frame & Armour Subframe (#4d5862)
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

    # 4. Brushed Steel Hardware
    yy, _ = np.mgrid[0:n, 0:n]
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

    # 5. Ribbed Vulcanized Rubber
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
        ("metal", metal_albedo, metal_nrm, metal_orm),
        ("frame", frame_albedo, frame_nrm, frame_orm),
        ("steel", steel_albedo, steel_nrm, steel_orm),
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


def cockpit_eye() -> Vector:
    """Pilot eye in the cockpit frame."""
    return pilot_eye_blender(CARD_AUDIT_ID) - Vector((0.0, COCKPIT_DY, 0.0))


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import yak3_lod0.glb once to extract exterior fuselage & canopy BVHs."""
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
            verts.extend(mw @ v.co - Vector((0.0, COCKPIT_DY, 0.0)) for v in obj.data.vertices)
            tris.extend(
                (t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off)
                for t in obj.data.loop_triangles
            )
            off += len(obj.data.vertices)
        return BVHTree.FromPolygons(verts, tris, all_triangles=True)

    return {
        "windscreen_bvh": make_bvh(("Canopy",)),
        "hood_bvh": make_bvh(("CanopyHoodGlass", "RearCanopyGlass")),
        "canopy_bvh": make_bvh(("Canopy", "CanopyHoodGlass", "RearCanopyGlass")),
        "fuselage_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear")),
        "hull_bvh": make_bvh((
            "FuselageFront", "FuselageCenter", "FuselageRear",
            "Canopy", "CanopyHoodGlass", "RearCanopyGlass",
        )),
    }


def snap_to_bvh(pt, bvh: BVHTree) -> Vector:
    loc, _, _, _ = bvh.find_nearest(Vector(pt))
    return Vector(loc) if loc is not None else Vector(pt)


def fuselage_outer_x(y: float, z: float, fuse_bvh: BVHTree) -> float:
    """Measure exact exterior half-width of Yak-3 fuselage at (y, z)."""
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((1.2, y, z)), Vector((-1.0, 0.0, 0.0)), 1.5)
    if hit is not None and 0.05 < abs(hit.x) < 0.65:
        return abs(hit.x)
    loc, _, _, _ = fuse_bvh.find_nearest(Vector((0.40, y, z)))
    return min(0.48, abs(loc.x)) if loc is not None else 0.40


def canopy_sill_point(y: float, canopy_bvh: BVHTree, fuse_bvh: BVHTree) -> tuple[float, float]:
    """Return exact exterior sill (x > 0, z) where the Yak-3 canopy meets the fuselage."""
    best_x, best_z = 0.33, 0.42
    for k in range(55):
        z = 0.64 - k * 0.005
        h, _, _, _ = canopy_bvh.ray_cast(Vector((0.9, y, z)), Vector((-1.0, 0.0, 0.0)), 1.0)
        if h is not None and abs(h.x) > 0.05:
            best_x, best_z = abs(h.x), z
    fx = fuselage_outer_x(y, best_z - 0.02, fuse_bvh)
    return min(best_x, fx - 0.004), best_z


def sample_canopy_ring(
    y: float,
    bvh: BVHTree,
    sill_z: float,
    sill_x: float,
    count: int = 41,
    inset: float = 0.004,
) -> list[tuple[float, float, float]]:
    """Sample symmetric starboard-to-port Yak-3 bubble canopy cross-section on *bvh* at *y*."""
    origin = Vector((0.0, y, sill_z))
    ring: list[Vector] = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        if i == 0 or i == count - 1:
            sx_dir = 1.0 if i == 0 else -1.0
            base_snap = snap_to_bvh((sx_dir * sill_x, y, sill_z + 0.004), bvh)
            base_snap = Vector((sx_dir * abs(base_snap.x), y, base_snap.z))
            c_off = base_snap - origin
            if c_off.length > inset * 2.0:
                base_snap = origin + c_off * ((c_off.length - inset) / c_off.length)
            ring.append(base_snap)
            continue
        direction = Vector((math.cos(theta), 0.0, math.sin(theta))).normalized()
        hit, _, _, _ = bvh.ray_cast(origin, direction, 1.0)
        if hit is not None:
            p = Vector((hit.x, y, hit.z))
        else:
            p = snap_to_bvh(origin + direction * 0.35, bvh)
            p = Vector((p.x, y, p.z))
        radial = p - origin
        if radial.length > inset * 2.0:
            p = origin + radial * ((radial.length - inset) / radial.length)
        ring.append(p)

    half = count // 2
    sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * count
    for i in range(half):
        a, b = ring[i], ring[count - 1 - i]
        x = 0.5 * (abs(a.x) + abs(b.x))
        z = 0.5 * (a.z + b.z)
        sym[i] = (x, y, z)
        sym[count - 1 - i] = (-x, y, z)
    sym[half] = (0.0, y, ring[half].z)
    return sym


def _clamp_inside_hull(x: float, y: float, z: float, hull_bvh: BVHTree, margin: float = 0.010) -> tuple[float, float, float]:
    sx = 1.0 if x >= 0 else -1.0
    hx, _, _, _ = hull_bvh.ray_cast(Vector((sx * 1.4, y, z)), Vector((-sx, 0.0, 0.0)), 1.5)
    if hx is not None and abs(x) > abs(hx.x) - margin:
        x = sx * max(0.0, abs(hx.x) - margin)
    ht, _, _, _ = hull_bvh.ray_cast(Vector((x, y, 1.4)), Vector((0.0, 0.0, -1.0)), 2.2)
    if ht is not None and ht.z > 0.25 and z > ht.z - margin:
        z = ht.z - margin
    hb, hbn, _, _ = hull_bvh.ray_cast(Vector((x, y, -1.4)), Vector((0.0, 0.0, 1.0)), 2.2)
    if hb is not None and hbn is not None and hbn.z < -0.20 and z < hb.z + margin:
        z = hb.z + margin
    return (x, y, z)


# ---------------------------------------------------------------------------
# Showcase Yak-3 Cockpit Builder Context
# ---------------------------------------------------------------------------


class Yak3ShowcaseCockpit:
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
        metal_alb, metal_nrm, metal_orm = surface_maps["metal"]
        frame_alb, frame_nrm, frame_orm = surface_maps["frame"]
        steel_alb, steel_nrm, steel_orm = surface_maps["steel"]
        rub_alb, rub_nrm, rub_orm = surface_maps["rubber"]

        panel_mat = image_material("Yak3PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("Yak3BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        tub_mat = image_material("Yak3A14Tub", metal_alb, metal_nrm, uv_scale=2.4, orm_path=metal_orm)
        frame_mat = image_material("Yak3A14Frame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        steel_mat = image_material("Yak3Steel", steel_alb, steel_nrm, uv_scale=4.0, orm_path=steel_orm)
        rubber_mat = image_material("Yak3Rubber", rub_alb, rub_nrm, uv_scale=6.0, orm_path=rub_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "paint": tub_mat,
            "frame": frame_mat,
            "flange": material("Yak3A14FrameFlange", (.050, .060, .070), .42, .28),
            "black": material("Yak3Bakelite", (.019, .019, .020), .36, .02),
            "steel": steel_mat,
            "alloy": material("Yak3Alloy", (.42, .45, .44), .30, .86),
            "zinc": material("Yak3Fasteners", (.26, .28, .26), .42, .68),
            "brass": material("Yak3Brass", (.38, .24, .075), .36, .82),
            "copper": material("Yak3Copper", (.44, .19, .09), .38, .80),
            "oxide": material("Yak3BrownPrimer", (.155, .065, .042), .54, .22),
            "green": material("Yak3GreenCode", (.052, .165, .062), .44, .10),
            "red": material("Yak3Red", (.46, .032, .020), .40, .05),
            "amber": material("Yak3Amber", (.64, .34, .025), .42, .04),
            "yellow": material("Yak3Yellow", (.74, .48, .028), .44, .02),
            "blue": material("Yak3OxygenBlue", (.042, .105, .165), .44, .16),
            "leather": material("Yak3Leather", (.052, .032, .021), .72, .0),
            "webbing": material("Yak3Webbing", (.29, .26, .17), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("Yak3Needle", (.82, .88, .74), .48, .04),
            "sight_glass": material("Yak3InclinometerGlass", (.58, .72, .68), .10, .0, alpha=.45, double_sided=True),
            "armour_edge": material("Yak3ArmourEdge", (.06, .28, .17), .10, .0, alpha=.64, double_sided=True),
            "refl_edge": material("Yak3ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "sun_filter": material("Yak3SunFilterGlass", (.04, .07, .045), .08, .05, alpha=.66, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("Yak3DialAtlas", atlas_path, roughness=.66, metallic=.04),
        }
        for key, mat in self.mat.items():
            if key in {"glass", "sun_filter", "armour_edge", "refl_edge", "sight_glass", "dial"}:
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
        spec = YAK3_PLACARDS.get(slot_key)
        if spec is None:
            return ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
        return placard_uv_corners(spec[2])

    def audit_cards(self) -> None:
        stray = unregistered_atlas_objects(self.group, self.cards, [self.mat["dial"]])
        if stray:
            raise RuntimeError("atlas cards built outside card(): " + ", ".join(o.name for o in stray))
        audit_cards(self.cards, cockpit_eye(), CARD_AUDIT_ID)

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
        """Beveled structural backing slab + single-sided front crinkle fascia facing -Y."""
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
                         YAK3_BEZEL_CODE.get(name), flange_frac=2.04)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Yak3DialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "Yak3DialAtlas") -> None:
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
                ao = 1.0 if is_dial else max(0.45, min(1.0, uv2_data[li].uv[0] * 1.06))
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
        print(f"Yak-3 cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        for obj in self.group.objects:  # cockpit frame -> airframe; pivots move, fixed parts keep a zero origin
            if obj.type != "MESH" or obj.location.length > 1e-6:
                obj.location.y += COCKPIT_DY
            else:
                obj.data.transform(Matrix.Translation((0.0, COCKPIT_DY, 0.0)))
                obj.data.update()
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# A-14 Steel-Grey Tub, 30KhGSA Welded Tubular Steel Trusses, Seat, Stick & Pedals
# ---------------------------------------------------------------------------


def build_tub_and_truss(c: Yak3ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh = ext["canopy_bvh"]
    hull_bvh = ext["hull_bvh"]

    # Cabin tub spans y in [-1.575, +0.035] (strictly aft of FuselageFront y=+0.060!)
    y_aft = -1.575
    y_fwd = 0.035
    ys = [y_aft + i * (y_fwd - y_aft) / 36 for i in range(37)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        sx_sill, sz_sill = canopy_sill_point(y, canopy_bvh, fuse_bvh)
        z_levels = [-0.21, -0.10, 0.02, 0.14, 0.26, min(0.36, sz_sill - 0.025), sz_sill - 0.008]
        inset = 0.016 if (y < -1.48 or y > -0.04) else 0.013
        pts = [(0.0, y, -0.22)]
        for z in z_levels:
            ox = fuselage_outer_x(y, z, fuse_bvh)
            x = max(0.05, min(ox, sx_sill + 0.09) - inset)
            pts.append(_clamp_inside_hull(x, y, z, hull_bvh, margin=inset))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)
    c.skin("Continuous Yak-3 cabin shell", rings, "paint", thickness=0.005, smooth=True)

    # Forward VK-105PF2 engine firewall bulkhead (y = +0.018, 42 mm aft of FuselageFront!)
    fwd_ring = rings[-2]
    c.plate("Forward engine firewall", [(p[0] * 0.95, p[2] - 0.004) for p in fwd_ring], 0.016, .012, "frame", .002)

    # Aft cockpit equipment bulkhead (y = -1.160) & rear canopy closure bulkhead (y = -1.555)
    aft_ring = rings[1]
    c.plate("Rear canopy closure bulkhead", [(p[0] * 0.92, min(p[2] - 0.012, 0.42)) for p in aft_ring], -1.555, .012, "frame", .002)
    fw_ring = rings[9]  # around y ~ -1.17
    c.plate("Aft radio bay bulkhead", [(p[0] * 0.95, p[2] - 0.008) for p in fw_ring], -1.160, .014, "frame", .002)

    # Forward anti-glare cowl deck sealing top of instrument panel (y=-0.250) to windscreen foot (y=+0.042)
    cowl_ys = [-0.250, -0.195, -0.140, -0.085, -0.025, 0.042]
    cowl_rings = []
    n_cx = 19
    for cy in cowl_ys:
        sx, sz = canopy_sill_point(cy, canopy_bvh, fuse_bvh)
        sx = max(0.10, sx - 0.005)
        t = (cy - (-0.250)) / (0.042 - (-0.250))
        zc = 0.534 * (1.0 - t) + 0.536 * t
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            x = u * sx
            z_prof = sz + (zc - sz) * (max(0.0, 1.0 - u * u) ** 0.72)
            row.append(_clamp_inside_hull(x, cy, z_prof, hull_bvh, margin=0.008))
        cowl_rings.append(row)
    c.skin("Forward cowl glare deck", cowl_rings, "paint", thickness=0.005, smooth=True)

    # Aft turtledeck / radio equipment shelf bridging y=-1.155 back to y=-1.565
    aft_deck_rings = []
    for ay in (-1.565, -1.430, -1.295, -1.155):
        sx, sz = canopy_sill_point(ay, canopy_bvh, fuse_bvh)
        sx = max(0.12, sx - 0.014)
        aft_deck_rings.append([
            _clamp_inside_hull(-sx, ay, sz - 0.008, hull_bvh, margin=0.012),
            _clamp_inside_hull(-sx * 0.55, ay, sz + 0.008, hull_bvh, margin=0.012),
            _clamp_inside_hull(0.0, ay, sz + 0.016, hull_bvh, margin=0.012),
            _clamp_inside_hull(sx * 0.55, ay, sz + 0.008, hull_bvh, margin=0.012),
            _clamp_inside_hull(sx, ay, sz - 0.008, hull_bvh, margin=0.012),
        ])
    c.skin("Aft RSI-4M radio deck cover", aft_deck_rings, "paint", thickness=0.006, smooth=False)

    # Stiffened floor pan (z = -0.140) + central control torque tunnel + transverse floor ribs
    floor_rings = []
    for y in ys[8:-1]:
        w = min(0.35, max(0.24, fuselage_outer_x(y, -0.140, fuse_bvh) - 0.025))
        floor_rings.append([(-w, y, -0.140), (0.0, y, -0.144), (w, y, -0.140)])
    c.skin("Cockpit floor pan", floor_rings, "paint", thickness=0.008, smooth=False)
    c.box("Control torque tunnel", (0.0, -0.58, -0.116), (.110, .92, .048), "frame", .008)
    for i in range(11):
        ry = -1.04 + i * 0.090
        for side in (-1, 1):
            c.box("Cockpit floor channel rib", (side * .158, ry, -0.132), (.180, .018, .009), "frame", .002)

    # =========================================================================
    # SIGNATURE YAK-3 WELDED 30KhGSA CHROME-MOLY TUBULAR STEEL SIDE TRUSSES
    # =========================================================================
    truss_ys = (-1.14, -0.86, -0.58, -0.30, -0.02)
    for side in (-1, 1):
        sname = "Port" if side < 0 else "Starboard"
        upper_nodes = []
        lower_nodes = []
        mid_nodes = []
        for ty in truss_ys:
            sx_sill, sz_sill = canopy_sill_point(ty, canopy_bvh, fuse_bvh)
            ox_top = min(fuselage_outer_x(ty, sz_sill - 0.028, fuse_bvh), sx_sill + 0.04)
            ox_mid = fuselage_outer_x(ty, 0.16, fuse_bvh)
            ox_bot = fuselage_outer_x(ty, -0.10, fuse_bvh)
            upper_nodes.append(_clamp_inside_hull(side * max(0.24, ox_top - 0.028), ty, sz_sill - 0.032, hull_bvh, margin=0.020))
            mid_nodes.append(_clamp_inside_hull(side * max(0.24, ox_mid - 0.026), ty, 0.16, hull_bvh, margin=0.020))
            lower_nodes.append(_clamp_inside_hull(side * max(0.22, ox_bot - 0.030), ty, -0.105, hull_bvh, margin=0.020))

        # Main welded steel longeron tubes running the full cabin length
        c.tube(f"{sname} upper chrome-moly longeron", upper_nodes, .0115, "frame", 3)
        c.tube(f"{sname} mid chrome-moly stringer", mid_nodes, .0085, "frame", 3)
        c.tube(f"{sname} lower chrome-moly longeron", lower_nodes, .0115, "frame", 3)

        # Vertical posts + N-truss diagonal bracing tubes + welded gusset collars
        for idx in range(len(truss_ys)):
            c.rod(f"{sname} truss vertical post", lower_nodes[idx], upper_nodes[idx], .0105, "frame", 14)
            # Short lateral tie bracket pinning longeron solidly into cabin sidewall
            u_pt = Vector(upper_nodes[idx])
            l_pt = Vector(lower_nodes[idx])
            c.box(f"{sname} upper truss gusset", (u_pt.x + side * .010, u_pt.y, u_pt.z), (.024, .034, .028), "frame", .003)
            c.box(f"{sname} lower truss gusset", (l_pt.x + side * .010, l_pt.y, l_pt.z), (.024, .034, .028), "frame", .003)
            c.rivet("Truss gusset rivet", (u_pt.x - side * .003, u_pt.y, u_pt.z), (-side, 0, .1), .0022, "zinc")
            if idx + 1 < len(truss_ys):
                if idx % 2 == 0:
                    c.rod(f"{sname} truss diagonal", lower_nodes[idx], upper_nodes[idx + 1], .0092, "frame", 12)
                else:
                    c.rod(f"{sname} truss diagonal", upper_nodes[idx], lower_nodes[idx + 1], .0092, "frame", 12)

        # Inner sill coaming ledge sealing sidewall to canopy sill
        sill_in, sill_out = [], []
        for y in ys[4:-2:2]:
            sx, sz = canopy_sill_point(y, canopy_bvh, fuse_bvh)
            sill_in.append(_clamp_inside_hull(side * (sx - 0.042), y, sz - 0.016, hull_bvh, margin=0.014))
            sill_out.append(_clamp_inside_hull(side * (sx - 0.012), y, sz - 0.008, hull_bvh, margin=0.012))
        c.skin("Cockpit sill ledge", [sill_in, sill_out] if side > 0 else [sill_out, sill_in], "frame", thickness=0.005, smooth=False)

        # Side console mounting shelf bolted directly onto the mid/lower longerons (y in [-1.02, -0.32])
        shelf_pts_in, shelf_pts_out = [], []
        for sy in (-1.02, -0.84, -0.66, -0.48, -0.32):
            ox = fuselage_outer_x(sy, 0.21, fuse_bvh) - 0.014
            shelf_pts_in.append((side * 0.245, sy, 0.215))
            shelf_pts_out.append(_clamp_inside_hull(side * ox, sy, 0.215, hull_bvh, margin=0.014))
        c.skin(f"{sname} console deck", [shelf_pts_in, shelf_pts_out] if side > 0 else [shelf_pts_out, shelf_pts_in], "frame", thickness=0.012, smooth=False)
        for sy in (-0.96, -0.68, -0.38):
            c.rod(f"{sname} console support strut", (side * 0.258, sy, 0.212), (side * 0.315, sy, -0.100), .0075, "frame", 10)

    # =========================================================================
    # PRESSED A-14 BUCKET SEAT, 8.5 MM REAR HEAD ARMOUR & 4-POINT HARNESS
    # =========================================================================
    c.box("Pilot seat base frame", (0.0, -0.880, -0.075), (.39, .34, .052), "frame", .008)
    for sx in (-.165, .165):
        c.rod("Seat rear leg", (sx, -0.990, -0.138), (sx, -0.950, -0.055), .010, "steel", 12)
        c.rod("Seat front leg", (sx, -0.760, -0.138), (sx, -0.780, -0.055), .010, "steel", 12)
    c.box("Pilot seat cushion", (0.0, -0.865, -0.036), (.36, .32, .042), "leather", .012, smooth=True)
    for sx in (-.192, .192):
        c.box("Seat side cheek bolster", (sx, -0.895, 0.035), (.022, .30, .145), "frame", .006)
    c.box("Seat armoured backrest", (0.0, -1.032, 0.220), (.37, .024, .47), "frame", .006, (math.radians(-11), 0, 0))
    c.box("Seat leather back pad", (0.0, -1.012, 0.210), (.32, .030, .38), "leather", .010, (math.radians(-11), 0, 0), smooth=True)

    # 8.5 mm sloped Yak-3 steel rear shoulder & head armour plate (anchored to aft bulkhead)
    c.plate("Rear 8.5mm head armour plate", [
        (-.23, 0.26), (.23, 0.26), (.19, 0.48), (.135, 0.705), (-.135, 0.705), (-.19, 0.48),
    ], -1.068, .016, "frame", .004)
    for sx in (-.15, .15):
        c.rod("Rear armour tie brace", (sx, -1.068, 0.40), (sx, -1.160, 0.34), .010, "frame", 12)
    for ax in (-.17, -.08, .08, .17):
        for az in (0.34, 0.48):
            c.disk("Head armour bolt", (ax, -1.050, az), .0055, .005, "steel", 6, (0, 1, 0))
    c.box("Leather headrest bolster", (0.0, -1.022, 0.625), (.19, .054, .112), "leather", .022, smooth=True)
    c.box("Headrest mounting bracket", (0.0, -1.048, 0.625), (.15, .022, .070), "frame", .004)

    # Recessed rear armoured vision pane flush on aft armour frame
    rear_pane = [
        (-.085, -1.050, 0.505), (.085, -1.050, 0.505),
        (.085, -1.050, 0.562), (-.085, -1.050, 0.562),
    ]
    c.pane("RearArmourPane", rear_pane)

    # 4-point Soviet canvas webbing harness + central quick-release steel buckle
    for sx in (-.115, .115):
        c.tube("Shoulder harness strap", [
            (sx * 0.78, -1.025, 0.425), (sx * 0.92, -0.990, 0.285), (sx, -0.940, 0.120), (sx * 0.45, -0.890, 0.008),
        ], .014, "webbing", 2)
        c.tube("Lap harness belt", [
            (sx * 1.48, -0.920, -0.015), (sx * 0.95, -0.875, 0.002), (sx * 0.30, -0.860, 0.008),
        ], .015, "webbing", 2)
    c.disk("Harness quick-release box", (0.0, -0.860, 0.012), .028, .014, "steel", 24, (0, 1, 0))
    c.disk("Harness release cap", (0.0, -0.852, 0.012), .016, .008, "alloy", 18, (0, 1, 0))

    # =========================================================================
    # VVS CAST RUDDER PEDALS (RudderPedalLeft / RudderPedalRight)
    # =========================================================================
    for side in (-1, 1):
        px = side * 0.145
        pname = "RudderPedalLeft" if side < 0 else "RudderPedalRight"
        pedal_parts = [
            c.rod("Rudder pedal torque arm", (px, -0.175, -0.130), (px, -0.105, 0.075), .011, "steel", 14),
            c.rod("Rudder pedal brace", (px + side * .016, -0.172, -0.135), (px + side * .016, -0.106, 0.045), .011, "steel", 14),
            c.plate("VVS cast rudder pedal", [
                (px - .044, -0.012), (px + .044, -0.012), (px + .048, 0.018),
                (px + .036, 0.122), (px - .036, 0.122), (px - .048, 0.018),
            ], -0.110, .016, "alloy", .005),
            c.tube("Rudder pedal toe strap", [
                (px - .042, -0.110, 0.022), (px - .042, -0.145, 0.036),
                (px, -0.152, 0.046), (px + .042, -0.145, 0.036), (px + .042, -0.110, 0.022),
            ], .007, "leather", 3),
        ]
        for rz in (0.012, 0.048, 0.084):
            pedal_parts.append(c.box("Pedal tread rib", (px, -0.114, rz), (.068, .006, .008), "steel", .001))
        c.animated_specs.append((pname, pedal_parts, (px, -0.110, 0.052), None))

    # =========================================================================
    # YAK-3 CURVED CONTROL COLUMN & RUBBER BELLOWS BOOT (ControlColumn)
    # =========================================================================
    boot_rings = []
    n_rad = 24
    for i in range(13):
        t = i / 12.0
        z = -0.102 + t * 0.088
        cy_r = -0.520 - t * 0.016
        base_r = 0.052 * (1.0 - t) + 0.020 * t
        pleat = 0.0065 * math.sin(t * math.pi * 6.0) * math.sin(t * math.pi)
        rr = max(0.017, base_r + pleat)
        boot_rings.append([
            (rr * math.cos(math.tau * j / n_rad), cy_r + rr * math.sin(math.tau * j / n_rad), z)
            for j in range(n_rad)
        ])
    c.skin("Control column bellows boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True)

    col_parts = [
        c.tube("Yak-3 curved control column", [
            (0.0, -0.520, -0.095), (0.0, -0.542, -0.005), (-.004, -0.570, 0.105), (-.006, -0.600, 0.190),
        ], .0160, "frame", 4),
        # Classic VVS ribbed pistol/spade grip with top ShVAK cannon button & front UBS trigger + pneumatic brake lever
        c.box("Yak-3 stick grip body", (-.006, -0.612, 0.245), (.046, .048, .112), "black", .015, (.18, 0, -.06)),
        c.box("Yak-3 stick head block", (-.006, -0.610, 0.298), (.052, .044, .028), "frame", .008),
        c.knob_sculpted("ShVAK 20mm fire button", -.016, -0.634, 0.295, .0095, .009, .0095, "red"),
        c.knob_sculpted("UBS 12.7mm fire button", .010, -0.634, 0.295, .0085, .008, .0085, "yellow"),
        c.strip("Pneumatic wheel brake lever", (-.006, -0.585, 0.270), (-.006, -0.574, 0.215), .008, .014, "alloy"),
        c.rod("Trigger guard", (.018, -0.626, 0.245), (.018, -0.626, 0.290), .0045, "steel", 12),
        c.tube("Pneumatic brake hose", [
            (-.014, -0.592, 0.190), (-.020, -0.558, 0.095), (-.018, -0.535, 0.005), (-.012, -0.520, -0.085),
        ], .0035, "rubber", 3),
    ]
    c.animated_specs.append(("ControlColumn", col_parts, (0.0, -0.520, -0.095), None))


# ---------------------------------------------------------------------------
# Bubble Canopy Glazing, Riveted Bows & 64 mm Internal Armoured Glass
# ---------------------------------------------------------------------------


def build_canopy_and_armour(c: Yak3ShowcaseCockpit, ext: dict) -> dict:
    canopy_bvh = ext["canopy_bvh"]
    wind_bvh = ext["windscreen_bvh"]
    hood_bvh = ext["hood_bvh"]
    fuse_bvh = ext["fuselage_bvh"]
    hull_bvh = ext["hull_bvh"]

    y_tail = -1.580
    y_rear_hoop = -1.005   # sliding hood ends at y -0.50 on the airframe
    y_bow = -0.360
    y_foot = 0.012

    def ring_at(y: float, bvh: BVHTree, count: int = 45, inset: float = 0.004):
        sx, sz = canopy_sill_point(y, canopy_bvh, fuse_bvh)
        return sample_canopy_ring(y, bvh, sz, sx, count=count, inset=inset)

    foot_bow = ring_at(y_foot, wind_bvh, count=33)
    wind_bow = ring_at(y_bow, canopy_bvh, count=49)
    rear_bow = ring_at(y_rear_hoop, hood_bvh, count=45)
    tail_bow = ring_at(y_tail, hood_bvh, count=25)

    # 1. Outer blown Plexiglas glazing (`HoodPane` sliding + rear, `QuarterPanes` forward windscreen)
    # Share exact `wind_bow` ring at `y_bow` so zero hairline gap opens at extended head positions.
    hood_ys = [y_tail + i * (y_bow - y_tail) / 16.0 for i in range(17)]
    hood_rings = [ring_at(yy, hood_bvh, count=45) for yy in hood_ys[:-1]] + [ring_at(y_bow, canopy_bvh, count=45)]
    hood_obj = c.skin("HoodPane", hood_rings, "glass", smooth=True)
    c.live.append(hood_obj)

    # Start on the shared `y_bow` ring, then step onto `wind_bvh` from `y_bow + 0.005` forward.
    y_glass = y_bow + 0.005
    ws_ys = [y_glass + i * (y_foot - y_glass) / 9.0 for i in range(10)]
    ws_rings = [ring_at(y_bow, canopy_bvh, count=45)] + [ring_at(yy, wind_bvh, count=45) for yy in ws_ys]
    q_obj = c.skin("QuarterPanes", ws_rings, "glass", smooth=True)
    c.live.append(q_obj)

    # 2. Separate Internal 64 mm Flat Laminated Armoured Glass Slab (`ArmourPane` + `ArmourEdge` + bolted A-14 frame)
    # Mounted cleanly INSIDE the curved blown Plexiglas windscreen ahead of PBP-1A (~51.0 deg rake!)
    c_bl = Vector((-0.128, -0.075, 0.560))
    c_br = Vector((+0.128, -0.075, 0.560))
    # Top edge under the sleek lowered crown of the real section, on the same 51.0 deg plane.
    c_tr = Vector((+0.086, -0.260, 0.710))
    c_tl = Vector((-0.086, -0.260, 0.710))
    inner_ws = [c_bl, c_br, c_tr, c_tl]

    pane_n = (c_br - c_bl).cross(c_tl - c_bl).normalized()
    if pane_n.y < 0:
        pane_n = -pane_n  # outward normal (+Y forward, +Z up)

    c.pane("ArmourPane", [tuple(p) for p in inner_ws])

    # Translucent bottle-green laminated slab edges (`ArmourEdge`), strictly inset inside the
    # steel U-channel `Armour rebate` so zero unframed glass ever protrudes past the top bar!
    slab_d = 0.024
    for p in inner_ws:
        ht, _, _, _ = wind_bvh.ray_cast(p, pane_n, 0.25)
        if ht is not None:
            slab_d = min(slab_d, max(0.016, (ht - p).length - 0.012))

    pane_ctr = sum(inner_ws, Vector((0.0, 0.0, 0.0))) * 0.25
    inner_edge_ws = [p + (pane_ctr - p).normalized() * 0.005 for p in inner_ws]
    outer_edge_ws = [p + pane_n * slab_d for p in inner_edge_ws]

    armour_edge_obj = c.mesh(
        "ArmourEdge",
        [tuple(p) for p in outer_edge_ws] + [tuple(p) for p in inner_edge_ws],
        [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)],
        "armour_edge",
        smooth=False,
    )
    c.live.append(armour_edge_obj)

    # Full-depth bolted A-14 steel U-channel subframe (`Armour rebate`) completely wrapping
    # the slab depth from outer glass lip (-slab_d - 0.002) to inner bolted flange (+0.007).
    # Total section depth <= 33 mm (< 35 mm gate), width <= 21 mm (< 45 mm gate).
    pv_out = -(slab_d + 0.002)
    rebate_prof = [
        (-0.0095, pv_out), (0.0095, pv_out),
        (0.0105, pv_out + 0.004), (0.0105, 0.004),
        (0.0065, 0.0075), (-0.0065, 0.0075),
        (-0.0105, 0.004), (-0.0105, pv_out + 0.004),
    ]
    inward_n = -pane_n
    for i in range(4):
        a, b = inner_ws[i], inner_ws[(i + 1) % 4]
        pts_e = [a.lerp(b, k / 6.0) for k in range(7)]
        c.swept_section(
            "Armour rebate", pts_e, rebate_prof, lambda _p: inward_n, "frame",
            split_deg=24.0, flange_mat="flange", flange_edges=(4, 5, 6),
        )
        for t in (0.16, 0.50, 0.84):
            bp = a.lerp(b, t) + inward_n * 0.0095
            c.disk("Armour rebate bolt", bp, .0032, .004, "alloy", 6, tuple(inward_n))

    # Solid steel mounting brackets anchoring the internal 64 mm armour frame directly to the
    # forward glare deck (bottom) and the windscreen canopy arch (top) — zero floating gap!
    for side in (-1, 1):
        bot_c = c_br if side > 0 else c_bl
        top_c = c_tr if side > 0 else c_tl
        c.strip(
            f"Armour lower mount {'R' if side > 0 else 'L'}",
            tuple(bot_c + Vector((0, 0.004, 0.006))),
            (side * 0.148, -0.065, 0.530),
            .016, .020, "frame",
        )
        bow_anchor = min(wind_bow, key=lambda p: (Vector(p) - top_c).length)
        c.strip(
            f"Armour upper mount {'R' if side > 0 else 'L'}",
            tuple(top_c),
            tuple(Vector(bow_anchor) + (Vector((0, y_bow, 0.42)) - Vector(bow_anchor)).normalized() * 0.010),
            .015, .016, "frame",
        )

    # 3. Structural swept U-channel canopy bows & sill rails hugging exterior glass (< 5 mm)
    bow_prof = [
        (-0.010, 0.000), (0.010, 0.000),
        (0.0115, 0.0035), (0.0105, 0.012),
        (0.0070, 0.015), (0.0055, 0.019),
        (-0.0055, 0.019), (-0.0070, 0.015),
        (-0.0105, 0.012), (-0.0115, 0.0035),
    ]
    light_bow_prof = [(u * 0.78, v * 0.80) for u, v in bow_prof]
    seal_prof = [(-0.0024, 0.000), (0.0024, 0.000), (0.0024, 0.0036), (-0.0024, 0.0036)]

    shadows = []
    for name, bow, prof, bow_y, screws in (
        ("Inner Foot", foot_bow, light_bow_prof, y_foot, (8, 16, 24)),
        ("Inner Windscreen", wind_bow, bow_prof, y_bow, (6, 14, 24, 34, 42)),
        ("Inner HoodRear", rear_bow, light_bow_prof, y_rear_hoop, (8, 22, 36)),
        ("Inner HoodTail", tail_bow, light_bow_prof, y_tail, ()),
    ):
        ctr = Vector((0.0, bow_y, 0.42))
        c.swept_section(
            name, bow, prof, lambda p, cc=ctr: (cc - p).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
        )
        shadows.append(c.tube(f"{name} shadow", bow, .006, "frame", 3))
        if name in {"Inner Windscreen", "Inner HoodRear"}:
            seal_pts = [Vector(p) + (ctr - Vector(p)).normalized() * 0.004 for p in bow]
            c.swept_section(f"{name} seal", seal_pts, seal_prof, lambda p, cc=ctr: (cc - p).normalized(), "rubber", split_deg=35.0)
        for idx in screws:
            p = Vector(bow[idx])
            in_n = (ctr - p).normalized()
            c.screw(tuple(p + in_n * .018), .0026, tuple(in_n))
        lift = .019 if prof is bow_prof else .019 * .80
        rivet_polyline(c, f"{name} rivet", bow, lambda p, cc=ctr: (cc - p).normalized(), lift, every=3, radius=.0016, skip_ends=3)

    sill_prof = [
        (-0.0095, 0.000), (0.0095, 0.000),
        (0.0105, 0.004), (0.0095, 0.014),
        (0.0055, 0.017), (-0.0055, 0.017),
        (-0.0095, 0.014), (-0.0105, 0.004),
    ]
    for seg_name, y0, y1, steps in (
        ("WindscreenSill", y_bow, y_foot, 8),
        ("HoodSill", y_tail, y_bow, 16),
    ):
        seg_ys = [y0 + i * (y1 - y0) / steps for i in range(steps + 1)]
        for side in (-1, 1):
            s_pts, sh_pts = [], []
            for sy in seg_ys:
                sx, sz = canopy_sill_point(sy, canopy_bvh, fuse_bvh)
                base = snap_to_bvh((side * sx, sy, sz + 0.004), canopy_bvh)
                inw = Vector((-side * 0.85, 0.0, -0.35)).normalized()
                pt = base + inw * 0.004
                s_pts.append((pt.x, sy, pt.z))
                sh_pts.append(_clamp_inside_hull(pt.x - side * 0.018, sy, pt.z - 0.012, hull_bvh, margin=0.022))
            if seg_name == "HoodSill":
                s_pts[0] = tail_bow[0] if tail_bow[0][0] * side > 0 else tail_bow[-1]
            sfx = "R" if side > 0 else "L"
            c.swept_section(
                f"Inner {seg_name}{sfx}", s_pts, sill_prof,
                lambda _p, s=side: Vector((-s * 0.85, 0.0, -0.45)).normalized(),
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6),
            )
            shadows.append(c.tube(f"{seg_name}{sfx} shadow", sh_pts, .005, "frame", 2))

    # Sliding canopy rails & manual crank/lock handles along both sill rails
    for side in (-1, 1):
        sx, sz = canopy_sill_point(-0.68, canopy_bvh, fuse_bvh)
        c.box("Canopy slide latch boss", (side * (sx - .022), -0.68, sz + .002), (.024, .052, .020), "frame", .004)
        c.rod("Canopy slide latch lever", (side * (sx - .030), -0.68, sz + .002), (side * (sx - .054), -0.71, sz - .016), .005, "steel", 12)
        c.knob_sculpted("Canopy slide latch knob", side * (sx - .056), -0.714, sz - .018, .009, .009, .009, "black")

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))
    rake_deg = math.degrees(math.atan2(pane_n.z, pane_n.y))
    return {"armour_rake_deg": round(rake_deg, 2), "armour_normal": [round(v, 4) for v in pane_n]}


# ---------------------------------------------------------------------------
# VVS Metric VK-105PF2 Instrument Panel & Centered PBP-1A Reflector Sight
# ---------------------------------------------------------------------------


def build_panel_and_sight(c: Yak3ShowcaseCockpit, ext: dict) -> None:
    panel_y = -0.250
    panel_objs_before = set(c.group.objects)

    # Authentic arched Yak-3 dark-charcoal crinkle-enamel main instrument board
    main_outline = [
        (-.248, 0.255), (.248, 0.255),
        (.260, 0.365), (.248, 0.495),
        (.185, 0.532), (-.185, 0.532),
        (-.248, 0.495), (-.260, 0.365),
    ]
    c.panel_plate("Main instrument panel", main_outline, panel_y, .016, "panel", "frame", .003)

    # Shock-mounted Blind-Flying subpanel plate (left/center flight group)
    blind_outline = [
        (-.222, 0.342), (.034, 0.342),
        (.038, 0.514), (-.218, 0.514),
    ]
    c.panel_plate("Blind-flying subpanel", blind_outline, panel_y - .005, .006, "blind", "frame", .002)

    # Padded anti-glare crash pad roll along top of instrument panel
    c.tube("Panel glare brow roll", [
        (-.238, panel_y - .008, 0.502), (-.175, panel_y - .014, 0.536),
        (0.0, panel_y - .018, 0.542), (.175, panel_y - .014, 0.536), (.238, panel_y - .008, 0.502),
    ], .012, "rubber", 4)

    # Type identification placard centered under brow
    c.placard_front("Type", 0.0, panel_y - .014, 0.520, 0.100, 0.023)

    # Side gusset mounts anchoring panel solidly into the welded fuselage longerons
    for side in (-1, 1):
        c.box(f"Panel side mount {'R' if side > 0 else 'L'}", (side * .305, panel_y + .016, 0.380), (.115, .062, .220), "frame", .005)
        for sz in (0.31, 0.39, 0.47):
            c.rivet("Panel mount rivet", (side * .246, panel_y - .001, sz), (0, -1, 0), .0022, "zinc")

    # 1. Row 1 — Flight & Primary VK-105PF2 Engine Dials (zero bezel overlaps!)
    c.instrument("Airspeed", -.174, panel_y - .006, 0.462, .028, "needle", flange_mat="frame")
    c.instrument("Horizon", -.092, panel_y - .006, 0.474, .030, "horizon", flange_mat="frame")
    # Curved glass inclinometer tube + live SlipBall directly below HorizonBall
    c.box("Slip inclinometer housing", (-.092, panel_y - .014, 0.436), (.046, .009, .012), "black", .002)
    c.rod("Slip glass tube", (-.110, panel_y - .019, 0.436), (-.074, panel_y - .019, 0.436), .0038, "sight_glass", 12)
    slip_ball = c.knob_sculpted("SlipBall", -.092, panel_y - .020, 0.436, .0038, .0038, .0038, "ink")
    c.live.append(slip_ball)

    c.instrument("Climb", -.010, panel_y - .006, 0.472, .028, "needle", flange_mat="frame")
    c.instrument("Rpm", .072, panel_y - .004, 0.472, .028, "needle", flange_mat="frame")
    c.instrument("Boost", .154, panel_y - .004, 0.462, .028, "needle", flange_mat="frame")

    # 2. Row 2 — Navigation & VK-105PF2 Temps / Fuel
    c.instrument("Altitude", -.174, panel_y - .006, 0.384, .028, "needle", flange_mat="frame")
    c.needle("NeedleAltitudeThousands", (-.174, panel_y - .018, 0.384), .028 * .58, width=.0021)
    c.instrument("Direction", -.092, panel_y - .006, 0.384, .028, "card", flange_mat="frame")
    c.instrument("Coolant", -.010, panel_y - .004, 0.388, .026, "needle", flange_mat="frame")
    c.instrument("OilTemp", .072, panel_y - .004, 0.388, .026, "needle", flange_mat="frame")
    c.instrument("Fuel", .154, panel_y - .004, 0.384, .027, "needle", flange_mat="frame")

    # 3. Row 3 — AChS-1 Clock, Undercarriage Lamps, Air Pressure, Oxygen & Weapons Arming Panel
    c.instrument("Clock", -.174, panel_y - .004, 0.304, .024, None, flange_mat="frame")

    # Pneumatic Undercarriage Indicator Box (`GearDownLeft`, `GearUp`, `GearDownRight`)
    c.box("Gear indicator housing", (-.092, panel_y - .008, 0.304), (.078, .014, .054), "black", .002)
    c.placard_front("Gear", -.092, panel_y - .016, 0.318, 0.068, 0.019)
    for gx, gname, gmat in (
        (-.114, "GearDownLeft", "green"),
        (-.092, "GearUp", "red"),
        (-.070, "GearDownRight", "green"),
    ):
        c.disk("Gear lamp bezel", (gx, panel_y - .016, 0.292), .0085, .006, "steel", 16, (0, 1, 0))
        c.live.append(c.disk(gname, (gx, panel_y - .020, 0.292), .0060, .005, gmat, 16, (0, 1, 0)))

    c.instrument("AirPressure", -.010, panel_y - .004, 0.304, .022, None, flange_mat="frame")
    c.instrument("Oxygen", .062, panel_y - .004, 0.304, .022, None, flange_mat="frame")

    # ShVAK 20 mm & Twin 12.7 mm UBS Pneumatic Cocking & Arming Box
    c.box("Weapons control plate", (.152, panel_y - .006, 0.304), (.098, .011, .062), "black", .002)
    for wx, wmat in ((.124, "red"), (.152, "yellow"), (.180, "yellow")):
        c.disk("Weapon charge collar", (wx, panel_y - .013, 0.314), .0060, .004, "steel", 14)
        c.rod("Weapon cocking toggle", (wx, panel_y - .015, 0.314), (wx, panel_y - .027, 0.321), .0024, wmat, 10)
    c.placard_front("Weapons", .152, panel_y - .014, 0.286, 0.086, 0.021)

    # Ergonomic -10 deg panel tilt (face normal aiming upward toward pilot eye)
    bpy.context.view_layer.update()
    panel_piv = Vector((0.0, panel_y, 0.400))
    panel_rot = Matrix.Translation(panel_piv) @ Matrix.Rotation(math.radians(-10.0), 4, "X") @ Matrix.Translation(-panel_piv)
    for o in c.group.objects:
        if o not in panel_objs_before and o.type == "MESH":
            o.matrix_world = panel_rot @ o.matrix_world

    # =========================================================================
    # PBP-1A VVS REFLECTOR GUNSIGHT (Centered 0.00 mm on Pilot Eye Boreline!)
    # =========================================================================
    eye = cockpit_eye()
    ez = eye.z  # 0.680 m
    sy = -0.340  # 480 mm ahead of pilot eye (-0.820), 173 mm aft of ArmourPane!

    # Steel pedestal bolted solidly to forward glare deck top (y=-0.240, z=0.542)
    c.box("PBP-1A glare deck baseplate", (0.0, -0.240, 0.542), (.074, .054, .016), "frame", .003)
    c.tube("PBP-1A tubular pedestal", [
        (0.0, -0.240, 0.548), (0.0, -0.275, 0.562), (0.0, -0.310, 0.576), (0.0, sy, 0.584),
    ], .0095, "frame", 4)
    c.box("PBP-1A cradle bracket", (0.0, sy, 0.584), (.064, .054, .015), "frame", .004)

    # PBP-1A Cast Optical Body (top at z = 0.630 -> 50 mm below boreline, 33 mm below -2 deg ray!)
    c.box("PBP-1A optical housing", (0.0, sy, 0.608), (.062, .076, .044), "black", .008, (math.radians(-8), 0, 0))
    for rz in (0.596, 0.606, 0.616):
        c.box("PBP-1A cooling rib", (0.0, sy, rz), (.066, .056, .0030), "frame", .001, (math.radians(-8), 0, 0))
    c.disk("PBP-1A rheostat knob", (-.035, sy, 0.608), .0085, .009, "brass", 16, (1, 0, 0))
    c.disk("PBP-1A dimmer collar", (.035, sy, 0.608), .0085, .009, "steel", 16, (1, 0, 0))
    coil_pts = [(.026, sy + .016, 0.596)] + [
        (.028 + .007 * math.cos(k * math.tau / 8), sy + .022 + k * .010, 0.594 - k * .005 + .004 * math.sin(k * math.tau / 8))
        for k in range(1, 9)
    ] + [(.024, -0.240, 0.546)]
    c.tube("PBP-1A power cable", coil_pts, .0024, "rubber", 3)

    # Collimator ferrule & coated lens
    c.disk("Collimator ferrule", (0.0, sy, 0.634), .023, .009, "steel", 28, (0, 0, 1))
    c.disk("Collimator lens", (0.0, sy, 0.639), .019, .004, "blue", 24, (0, 0, 1))

    # Open-top 45 deg ReflectorPane centered strictly at (0.0, -0.340, +0.680) — 0.00 mm offset!
    reflector = [
        (-.042, sy - .019, ez - .025), (.042, sy - .019, ez - .025),
        (.042, sy + .019, ez + .025), (-.042, sy + .019, ez + .025),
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
            0.0005, 0.0040, 0.009, 0.018, 0.0032, 0.0022, 0.0022,
        )
        sfx = "R" if side_ear > 0 else "L"
        c.mesh(f"PBP-1A corner ear {sfx}", ev, ef, "frame", smooth=False)
        px = side_ear * .0445
        c.disk("PBP-1A thumbscrew", (px + side_ear * .003, sy - .012, ez - .018), .0040, .005, "steel", 12, (1, 0, 0))
        # Twin machined steel side fork brackets rising solidly from PBP-1A optical housing to grip the corner ears
        c.box(f"PBP-1A fork boss {sfx}", (side_ear * .030, sy - .013, 0.618), (.012, .016, .018), "frame", .002)
        c.tube(
            f"PBP-1A reflector arm {sfx}",
            [
                (side_ear * .030, sy - .013, 0.618),
                (side_ear * .043, sy - .014, 0.638),
                (px, sy - .014, ez - .022),
            ],
            .0042, "frame", 3,
        )

    # Folded smoked sun filter ahead of combiner top edge
    hinged_sun_filter(
        c, "PBP-1A sun filter",
        (-.036, sy + .020, ez + .025), (.036, sy + .020, ez + .025),
        (0.0, .022, -.016), .019,
    )


# ---------------------------------------------------------------------------
# Port VK-105PF2 Triple Quadrant / Trim / Pneumatics & Starboard RSI-4M / KPA-3B
# ---------------------------------------------------------------------------


def build_consoles(c: Yak3ShowcaseCockpit, ext: dict) -> None:
    z_top = 0.220

    # =========================================================================
    # PORT CONSOLE:
    # 1. Triple VK-105PF2 Engine Quadrant (`ThrottleLever`, `PropLever`, `MixtureLever`)
    # 2. Spoked Pitch Trim Handwheel (`ElevatorTrimWheel`)
    # 3. Pneumatic Undercarriage Lever (`GearLever`) & Flap Lever (`FlapLever`)
    # 4. Water & Oil Radiator Shutter Handwheels
    # =========================================================================

    # 1. Triple VK-105PF2 Quadrant (Gas / Prop Pitch VISh-105SV / Altitude Corrector Mixture)
    c.box("VK-105PF2 quadrant housing", (-.308, -0.60, z_top + .022), (.096, .200, .044), "frame", .006)
    for qx in (-.284, -.308, -.332):
        c.box("Quadrant guide slot", (qx, -0.60, z_top + .046), (.012, .172, .008), "steel", .0015)

    throttle_parts = [
        c.rod("Throttle lever arm", (-.284, -0.60, z_top + .026), (-.284, -0.585, z_top + .104), .0065, "steel", 14),
        c.rod("Throttle cross grip", (-.304, -0.585, z_top + .104), (-.264, -0.585, z_top + .104), .0095, "black", 18),
        c.knob_sculpted("Throttle ball knob", -.284, -0.585, z_top + .112, .013, .013, .013, "black"),
    ]
    c.animated_specs.append(("ThrottleLever", throttle_parts, (-.284, -0.60, z_top + .024), None))

    prop_parts = [
        c.rod("VISh-105SV prop lever arm", (-.308, -0.60, z_top + .026), (-.308, -0.610, z_top + .094), .0055, "steel", 12),
        c.knob_sculpted("VISh-105SV prop knob", -.308, -0.610, z_top + .100, .011, .011, .011, "green"),
    ]
    c.animated_specs.append(("PropLever", prop_parts, (-.308, -0.60, z_top + .024), None))

    mixture_parts = [
        c.rod("Altitude corrector arm", (-.332, -0.60, z_top + .026), (-.332, -0.630, z_top + .086), .0050, "steel", 12),
        c.knob_sculpted("Altitude corrector red knob", -.332, -0.630, z_top + .092, .010, .010, .010, "red"),
    ]
    c.animated_specs.append(("MixtureLever", mixture_parts, (-.332, -0.60, z_top + .024), None))

    c.disk("Quadrant friction lock", (-.258, -0.60, z_top + .022), .015, .010, "black", 18, (1, 0, 0))
    c.placard_console("ThrottleQuad", -.268, -0.60, z_top + .047, 0.145, 0.032, side=-1)

    # 2. Spoked Pitch Trim Handwheel (`ElevatorTrimWheel`)
    c.box("Trim wheel mount block", (-.264, -0.78, z_top + .016), (.030, .112, .034), "frame", .004)
    before_etw = set(c.group.objects)
    knurled_handwheel(
        c, "ElevatorTrimWheel", (-.254, -0.78, z_top + .020), (1, 0, 0),
        .054, .0075, "black", teeth=44, spokes=4, spoke_mat="steel", hub_r=.013, hub_len=.011,
    )
    etw_parts = [o for o in c.group.objects if o not in before_etw]
    c.animated_specs.append(("ElevatorTrimWheel", etw_parts, (-.254, -0.78, z_top + .020), None))
    c.placard_console("Trim", -.304, -0.78, z_top + .016, 0.088, 0.024, side=-1)

    # 3. Pneumatic Landing Flap Valve Lever (`FlapLever`)
    c.box("Flap pneumatic valve", (-.316, -0.92, z_top + .018), (.054, .086, .034), "frame", .005)
    flap_parts = [
        c.disk("Flap pivot boss", (-.316, -0.92, z_top + .035), .012, .010, "steel", 16, (1, 0, 0)),
        c.rod("Flap selector arm", (-.316, -0.92, z_top + .035), (-.306, -0.89, z_top + .088), .0050, "steel", 12),
        c.knob_sculpted("Flap yellow ball grip", -.305, -0.886, z_top + .092, .010, .010, .010, "yellow"),
    ]
    c.animated_specs.append(("FlapLever", flap_parts, (-.316, -0.92, z_top + .035), None))
    c.placard_console("Flap", -.274, -0.94, z_top + .014, 0.082, 0.022, side=-1)

    # 4. Pneumatic Undercarriage Valve Lever (`GearLever`)
    c.box("Gear pneumatic valve block", (-.314, -0.42, z_top + .018), (.072, .092, .034), "frame", .005)
    gear_parts = [
        c.disk("Gear lever collar", (-.298, -0.41, z_top + .036), .012, .010, "steel", 16, (1, 0, 0)),
        c.rod("Gear pneumatic arm", (-.298, -0.41, z_top + .036), (-.292, -0.385, z_top + .090), .0050, "steel", 12),
        c.knob_sculpted("Gear green grip", -.291, -0.382, z_top + .094, .0105, .0105, .0105, "green"),
    ]
    c.animated_specs.append(("GearLever", gear_parts, (-.298, -0.41, z_top + .036), None))

    # 5. Water & Oil Radiator Shutter Handwheels on lower port truss
    c.box("Radiator control bracket", (-.320, -0.74, 0.125), (.038, .155, .048), "frame", .004)
    knurled_handwheel(c, "WaterRadiatorWheel", (-.296, -0.69, 0.125), (1, 0, 0), .030, .006, "black", teeth=24, spokes=3, spoke_mat="steel", hub_r=.009, hub_len=.010)
    knurled_handwheel(c, "OilRadiatorWheel", (-.296, -0.79, 0.125), (1, 0, 0), .028, .006, "oxide", teeth=24, spokes=3, spoke_mat="steel", hub_r=.009, hub_len=.010)
    c.placard_side("Radiator", -.298, -0.74, 0.168, 0.095, 0.024, side=-1)

    # =========================================================================
    # STARBOARD CONSOLE:
    # 1. Canopy Emergency Jettison Handle & Engine Ignition / Magneto Switch
    # 2. Electrical Circuit-Breaker & UV Night-Lighting Panel
    # 3. RSI-4M "Malyutka" Radio Control Head
    # 4. KPA-3B Oxygen Regulator (Blue) + Corrugated Breathing Hose
    # =========================================================================

    # 1. Red Canopy Jettison Handle & Magneto / Starter Switch
    c.box("Ignition & canopy release mount", (.306, -0.43, z_top + .018), (.090, .110, .034), "frame", .005)
    c.disk("Canopy jettison collar", (.286, -0.41, z_top + .036), .014, .010, "steel", 18, (0, 0, 1))
    c.tube("Canopy jettison red lever", [
        (.286, -0.41, z_top + .038), (.284, -0.41, z_top + .082), (.296, -0.41, z_top + .104), (.314, -0.41, z_top + .108),
    ], .0062, "red", 4)
    c.knob_sculpted("Canopy jettison red ball", .316, -0.41, z_top + .108, .011, .011, .011, "red")
    c.placard_console("CanopyRelease", .332, -0.41, z_top + .038, 0.078, 0.022, side=1)

    c.box("Magneto starter guard", (.314, -0.475, z_top + .044), (.024, .032, .022), "red", .003)
    c.rod("Magneto starter toggle", (.314, -0.475, z_top + .036), (.314, -0.465, z_top + .062), .0035, "alloy", 10)
    c.placard_console("Ignition", .278, -0.49, z_top + .038, 0.078, 0.021, side=1)

    # 2. Electrical Circuit-Breaker & UV Cockpit Lighting Panel
    c.box("Electrical switchboard chassis", (.312, -0.68, z_top + .022), (.104, .225, .038), "frame", .006)
    c.box("Electrical Bakelite face", (.312, -0.68, z_top + .042), (.090, .208, .008), "black", .002)
    for col_x in (.290, .330):
        for row_i in range(6):
            by = -0.592 - row_i * 0.035
            c.disk("Breaker collar", (col_x, by, z_top + .048), .0072, .006, "steel", 14, (0, 0, 1))
            c.disk("Breaker plunger", (col_x, by, z_top + .055), .0050, .010, "black", 12, (0, 0, 1))
            c.disk("Breaker white cap", (col_x, by, z_top + .061), .0036, .003, "ink", 10, (0, 0, 1))
    for gy in (-0.572, -0.642, -0.712, -0.782):
        c.tube("Breaker guard hoop", [
            (.274, gy, z_top + .046), (.274, gy, z_top + .066), (.346, gy, z_top + .066), (.346, gy, z_top + .046),
        ], .0020, "steel", 2)
    c.placard_console("Electrical", .262, -0.68, z_top + .046, 0.125, 0.025, side=1)

    # 3. RSI-4M "Malyutka" Radio Control Head (aft starboard)
    c.box("RSI-4M radio chassis", (.308, -0.90, z_top + .024), (.100, .128, .042), "black", .006)
    for ry in (-0.862, -0.900, -0.938):
        c.disk("RSI-4M tuning collar", (.292, ry, z_top + .046), .013, .005, "alloy", 18, (0, 0, 1))
        c.disk("RSI-4M tuning knob", (.292, ry, z_top + .056), .010, .014, "black", 18, (0, 0, 1))
    c.placard_console("Radio", .334, -0.90, z_top + .048, 0.105, 0.025, side=1)

    # 4. KPA-3B Oxygen Regulator (Blue) + Corrugated Rubber Breathing Hose
    c.box("KPA-3B oxygen regulator box", (.344, -0.64, 0.318), (.042, .092, .072), "blue", .006)
    c.disk("KPA-3B oxygen star valve", (.318, -0.64, 0.326), .018, .010, "blue", 12, (1, 0, 0))
    c.placard_side("OxygenValve", .321, -0.64, 0.288, 0.078, 0.020, side=1)
    corrugated_hose(c, "Oxygen breathing hose", [
        (.326, -0.66, 0.284), (.295, -0.72, 0.262), (.278, -0.80, 0.256), (.278, -0.88, 0.280),
    ], r=.0105, mat_key="rubber")

    # Clipped multi-strand cable looms along both lower longerons
    for side in (-1, 1):
        cable_loom(
            c, f"{'Port' if side < 0 else 'Starboard'} wall loom",
            [(side * .295, -1.04, -0.092), (side * .295, -0.74, -0.090), (side * .295, -0.44, -0.090), (side * .295, -0.14, -0.092)],
            strands=4, r=.0021,
        )


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: Yak3ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh = ext["canopy_bvh"]
    rings = []
    for y in (-1.54, -1.16, -0.80, -0.44, -0.18, 0.02):
        sx, sz = canopy_sill_point(y, canopy_bvh, fuse_bvh)
        ox = min(fuselage_outer_x(y, sz, fuse_bvh), sx + 0.04) - 0.015
        ox_mid = fuselage_outer_x(y, 0.12, fuse_bvh) - 0.015
        rings.append([
            (ox, y, sz), (ox_mid, y, 0.12), (ox_mid * 0.65, y, -0.18),
            (-ox_mid * 0.65, y, -0.18), (-ox_mid, y, 0.12), (-ox, y, sz),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-.248, 0.255), (.248, 0.255), (.248, 0.495), (.185, 0.532), (-.185, 0.532), (-.248, 0.495),
    ], -0.238, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-.23, 0.26), (.23, 0.26), (.19, 0.48), (.135, 0.705), (-.135, 0.705), (-.19, 0.48),
    ], -1.075, .012, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="yak3_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "yak3_cockpit_atlas.png")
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
            for key in ("crinkle", "metal", "frame", "steel", "rubber")
        }

        c = Yak3ShowcaseCockpit(atlas_path, surface_maps)
        build_tub_and_truss(c, ext)
        armour_info = build_canopy_and_armour(c, ext)
        build_panel_and_sight(c, ext)
        build_consoles(c, ext)
        build_shadow_proxy(c, ext)
        c.export(output, ext)
        print(f"[yak3-cockpit] armour={armour_info}")


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_yak3_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/yak3/model/yak3_lod0.glb"))
    parser.add_argument("--output", type=Path, default=Path("game/assets/aircraft/yak3/model/yak3_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
