"""Build the showcase Lavochkin La-7 hero 3D cockpit (Spec 0117 / Spec 0016).

Refitted directly to `la7_lod0.glb` exterior BVHs (`FuselageFront`, `FuselageCenter`,
`FuselageRear`, `Canopy`, `CanopyHoodGlass`, `RearCanopyGlass`) with zero exterior hull
penetration and zero floating parts:
- Authentic VVS A-14 steel-grey Lavochkin cabin tub with molded delta-drevesina longitudinal
  stringers, frame ribs, metal-gusseted longerons, floor ribs, torque tunnel, and bulkheads.
- Curved blown Plexiglas outer windscreen (`QuarterPanes` + `HoodPane`) enclosing the 55 mm
  flat internal laminated K-4 armoured windscreen (`ArmourPane` + translucent green
  `ArmourEdge` + full-depth bolted A-14 steel U-channel `Armour rebate` & mounting struts),
  plus 55 mm rear armoured headrest glass (`RearArmourPane`) over the steel seat armour.
- Centered PBP-1A reflector gunsight on the pilot eye boreline (`ReflectorPane` UV-mapped
  for `cockpit_gunsight.gdshader`) with twin machined steel side fork arms from the cast
  optical housing to the corner ears, folded sun filter, and coiled power lead.
- 2048x2048 7x7 VVS metric ASh-82FN Cyrillic dial & placard atlas (US-800 50-800 km/h,
  AGP-2 horizon + live SlipBall, VR-30 +-30 m/s, VD-12 100m/km altimeter, KI-11 compass,
  TE-22 0-3500 RPM, MV-16 300-1600 mmHg boost, TCT-9 0-300 C CHT driven live by
  NeedleCoolant, TUE-48 0-120 C oil temp, 0-340 kg fuel, AChS-1 clock, pneumatic air &
  KPA-3B oxygen gauges) calibrated 1:1 to `origin/main` `Fit.VvsFighter`.
- 512x512 seamless procedural PBR albedo + normal + ORM surface maps wired to
  Principled BSDF + baked vertex `ContactAO`.
- Port ASh-82FN triple engine quadrant (`ThrottleLever`, `PropLever`, `MixtureLever`),
  spoked `ElevatorTrimWheel`, pneumatic `GearLever` & `FlapLever`, cowl gill & oil cooler
  handwheels, Lavochkin `ControlColumn` with twin ShVAK triggers, cast VVS
  `RudderPedalLeft/Right`, pressed A-14 bucket seat + 4-point harness, and starboard
  RSI-4M radio / electrical panel / KPA-3B oxygen regulator + corrugated hose.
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
    from la7_cockpit_consoles import (  # noqa: E402
        build_la7_floor_stick_pedals_seat,
        build_la7_sidewalls_and_consoles,
    )
    from la7_cockpit_panel import build_la7_panel_and_sight  # noqa: E402


# ---------------------------------------------------------------------------
# 2048x2048 VVS La-7 (ASh-82FN) Metric Dial & Placard Atlas (7x7 @ 292 px)
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "la7"
ART_PX = 512

LA7_BEZEL_CODE: dict[str, str] = {
    "Rpm": "yellow",
    "Boost": "yellow",
    "Coolant": "green",
    "OilTemp": "oxide",
    "Fuel": "red",
    "AirPressure": "steel",
    "Oxygen": "blue",
}

# (title, unit, marks, angles_cw_from_12, minor_divisions)
# Calibrated 1:1 with origin/main FighterCockpit.cs Fit.VvsFighter!
# Note: la7 has coolantMaxC=215 > 140 so NeedleCoolant sweeps 0..300 C (ASh-82FN CHT)!
LA7_DIALS: dict[str, tuple] = {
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
    "Coolant": ("ГОЛОВКИ", "°C", (0, 50, 100, 150, 200, 250, 300), (-135, -90, -45, 0, 45, 90, 135), 5),
    "OilTemp": ("МАСЛО", "°C", (0, 20, 40, 60, 80, 100, 120), (-135, -90, -45, 0, 45, 90, 135), 2),
    "Fuel": ("БЕНЗИН", "кг", (0, 85, 170, 255, 340), (-135, -67.5, 0, 67.5, 135), 4),
    "Clock": ("ЧАСЫ", "АЧС-1", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "AirPressure": ("ВОЗДУХ", "кг/см²", (0, 10, 20, 30, 40, 50), (-135, -81, -27, 27, 81, 135), 2),
    "BrakePressure": ("ТОРМОЗ", "кг/см²", (0, 4, 8, 12, 16), (-135, -67.5, 0, 67.5, 135), 2),
    "HydroPressure": ("ГИДРО", "кг/см²", (0, 20, 40, 60, 80), (-135, -67.5, 0, 67.5, 135), 2),
    "Oxygen": ("КИСЛОРОД", "атм", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "TurnBank": ("ПОВОРОТ", "ПДП-4", ("Л", "", "0", "", "П"), (-52, -26, 0, 26, 52), 2),
    "CourseRpk": ("РПК-10", "КУРС", ("Л", "", "0", "", "П"), (-70, -35, 0, 35, 70), 2),
    "RangeDrum": ("БАЗА", "м", (8, 10, 12, 15, 18, 22, 26), (-135, -90, -45, 0, 45, 90, 135), 2),
}

LA7_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(124, 150, (206, 46, 36))],
    "Rpm": [(-12, 50, (64, 158, 74)), (50, 58, (214, 168, 48)), (58, 135, (206, 46, 36))],
    "Boost": [(-72, 10, (64, 158, 74)), (10, 48, (214, 168, 48)), (48, 135, (206, 46, 36))],
    "Coolant": [(-9, 45, (64, 158, 74)), (45, 59, (214, 168, 48)), (59, 135, (206, 46, 36))],
    "OilTemp": [(-22, 56, (64, 158, 74)), (56, 79, (214, 168, 48)), (79, 135, (206, 46, 36))],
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
    "Coolant": "ТЦТ-9",
    "OilTemp": "ТУЭ-48",
    "Fuel": "340 кг",
    "AirPressure": "50 атм",
    "Oxygen": "КПА-3Б",
}

# Aspect-true VVS La-7 placards: (line1, line2, aspect_w_over_h, style)
LA7_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Type": ("ЛА-7 · АШ-82ФН", "Vmax 680 км/ч · ФОРСАЖ 2500 об/мин", 4.4, "dark"),
    "ThrottleQuad": ("ГАЗ · ШАГ ВИНТА · СМЕСЬ", "ФОРСАЖ · ВИШ-105В · АВТ. СМЕСЬ", 4.4, "dark"),
    "Trim": ("ТРИММЕР Р.В.", "НА ПИКИР.  /  НА КАБРИР.", 3.6, "dark"),
    "Flap": ("ЩИТКИ", "УБРАНО  ·  ВЫПУЩЕНО 60°", 3.6, "dark"),
    "Gear": ("ШАССИ", "УБРАНО  ·  ВЫПУЩЕНО", 3.6, "dark"),
    "Radiator": ("СТВОРКИ КАПОТА · МАСЛО", "ЛОБОВЫЕ · БОКОВЫЕ · РАДИАТОР", 3.8, "dark"),
    "Weapons": ("2× ШВАК 20 мм · 400 ПАТР.", "ПЕРЕЗАРЯДКА · ПРЕДОХРАНИТ.", 4.1, "red"),
    "Radio": ("РСИ-4М «МАЛЮТКА»", "ПРИЕМ  ·  ПЕРЕДАЧА", 4.0, "dark"),
    "Electrical": ("ЭЛЕКТРОЩИТОК · УФО", "МАГНЕТО 0·1·2·1+2 · АЗС", 4.6, "dark"),
    "Ignition": ("ЗАПУСК АШ-82ФН", "ВОЗДУХ · МАГНЕТО · ЗАЛИВКА", 3.8, "red"),
    "CanopyRelease": ("АВАРИЙНЫЙ СБРОС", "ФОНАРЯ — ТЯНУТЬ НА СЕБЯ", 3.6, "red"),
    "OxygenValve": ("КИСЛОРОД КПА-3Б", "ОТКР.  /  ЗАКР.", 3.8, "blue"),
    "DeviationChart": ("ДЕВИАЦИЯ КИ-11", "0°+1  90°-1  180°0  270°+2", 4.1, "white"),
    "PneumoCharge": ("ПЕРЕЗАРЯДКА", "ШВАК 20 мм", 3.4, "dark"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(LA7_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(LA7_PLACARDS, len(ATLAS_SLOTS))})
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


def generate_la7_atlas(path: str) -> None:
    """Paint the crisp 2048x2048 7x7 VVS La-7 metric dial & placard atlas."""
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

    for idx, (name, spec) in enumerate(LA7_DIALS.items()):
        rng = random.Random(idx * 117 + 1945)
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
        ink = (232, 242, 216)
        muted = (164, 178, 158)
        label, unit, marks, angles, divisions = spec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(54, 62, 66), width=2)
        for a0, a1, col in LA7_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=11)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 188)), fill=ink, width=8)
            if str(mark):
                if name in {"Airspeed", "Boost", "Coolant"}:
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

        elif name in {"Oxygen", "AirPressure", "BrakePressure", "HydroPressure", "CourseRpk", "Clock"}:
            ang_park = {
                "Oxygen": 52.0, "AirPressure": 68.0, "BrakePressure": -42.0,
                "HydroPressure": 36.0, "CourseRpk": 0.0, "Clock": 312.0,
            }[name]
            px1, py1 = dial_pt(ang_park, 178)
            px0, py0 = dial_pt(ang_park + 180, 38)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 40, 42), outline=ink, width=3)
            if name == "Clock":
                draw.ellipse((c - 58, c + 36, c + 58, c + 152), outline=muted, width=3)
                draw.line((c, c + 94, c + 24, c + 64), fill=ink, width=4)
        elif name == "TurnBank":
            draw.arc((c - 165, c - 165, c + 165, c + 165), 215, 325, fill=ink, width=5)
            draw.rounded_rectangle((c - 108, c + 48, c + 108, c + 106), radius=14, fill=(28, 34, 36), outline=muted, width=3)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    from cockpit_card_audit import WIDE_STRIP_ASPECT, fit_font, letterbox_square, strip_size, wide_strip

    for name, (l1, l2, aspect, style) in LA7_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        bg_map = {
            "dark": (26, 30, 34),
            "red": (124, 26, 22),
            "yellow": (146, 112, 24),
            "blue": (30, 66, 98),
            "white": (222, 220, 210),
        }
        fg_map = {
            "dark": ((234, 240, 224), (178, 188, 176), (138, 148, 154)),
            "red": ((248, 242, 232), (228, 208, 198), (220, 200, 190)),
            "yellow": ((22, 22, 20), (42, 38, 26), (62, 54, 34)),
            "blue": ((236, 242, 246), (192, 212, 228), (168, 194, 214)),
            "white": ((24, 26, 28), (44, 48, 52), (76, 80, 82)),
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

    rng = np.random.default_rng(1945007)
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

    # 1. VVS Deep Matte-Black Crinkle-Enamel Instrument Panel (clean contrast vs A-14 steel blue-grey!)
    crinkle_h = 0.55 * _tile_noise(160) + 0.35 * _tile_noise(96) + 0.20 * _tile_noise(32)
    crinkle_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_albedo[..., 0] = np.clip(24 + crinkle_h * 14, 12, 42)
    crinkle_albedo[..., 1] = np.clip(26 + crinkle_h * 14, 14, 44)
    crinkle_albedo[..., 2] = np.clip(29 + crinkle_h * 16, 16, 48)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.1)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(192 + crinkle_h * 26, 152, 236)
    crinkle_orm[..., 2] = 14

    # 2. VVS Authentic A-14 Steel Blue-Grey Enamel over molded delta-drevesina cabin sidewalls
    yy, xx = np.mgrid[0:n, 0:n]
    grain = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (12, 128)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    metal_h = 0.24 * _tile_noise(128) + 0.40 * _tile_noise(32) + 0.20 * _tile_noise(12) + 0.16 * grain
    metal_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    metal_albedo[..., 0] = np.clip(106 + metal_h * 22, 76, 138)
    metal_albedo[..., 1] = np.clip(122 + metal_h * 22, 92, 154)
    metal_albedo[..., 2] = np.clip(136 + metal_h * 24, 104, 168)
    metal_nrm = _height_to_normal(metal_h, 1.25)
    metal_orm = np.zeros((n, n, 3), dtype=np.uint8)
    metal_orm[..., 0] = 255
    metal_orm[..., 1] = np.clip(146 + metal_h * 26, 112, 198)
    metal_orm[..., 2] = 28

    # 3. VVS A-14 Satin Structural Frames, Canopy Arch & Armour Subframe (distinct blue-grey!)
    frame_h = 0.22 * _tile_noise(96) + 0.40 * _tile_noise(24)
    frame_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    frame_albedo[..., 0] = np.clip(92 + frame_h * 20, 64, 122)
    frame_albedo[..., 1] = np.clip(108 + frame_h * 20, 78, 138)
    frame_albedo[..., 2] = np.clip(122 + frame_h * 22, 90, 152)
    frame_nrm = _height_to_normal(frame_h, 1.10)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(118 + frame_h * 24, 86, 164)
    frame_orm[..., 2] = 54

    # 4. Brushed Steel Hardware
    steel_h = 0.55 * grain + 0.35 * _tile_noise(128) + 0.10 * _tile_noise(24)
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

    # 6. Weathered Dark Wooden Plank Floorboards (birch/pine cockpit flooring)
    plank_seam = np.exp(-((np.mod(xx, 128) - 64) ** 2) / 10.0).astype(np.float32)
    wood_grain = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (128, 16)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    wood_h = 0.48 * wood_grain + 0.28 * _tile_noise(64) - 0.45 * plank_seam
    wood_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    wood_albedo[..., 0] = np.clip(74 + wood_h * 34 - plank_seam * 30, 24, 118)
    wood_albedo[..., 1] = np.clip(56 + wood_h * 28 - plank_seam * 24, 18, 92)
    wood_albedo[..., 2] = np.clip(38 + wood_h * 20 - plank_seam * 18, 12, 68)
    wood_nrm = _height_to_normal(wood_h, 2.2)
    wood_orm = np.zeros((n, n, 3), dtype=np.uint8)
    wood_orm[..., 0] = 255
    wood_orm[..., 1] = np.clip(208 + wood_h * 24, 168, 244)
    wood_orm[..., 2] = 4

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_albedo, crinkle_nrm, crinkle_orm),
        ("metal", metal_albedo, metal_nrm, metal_orm),
        ("frame", frame_albedo, frame_nrm, frame_orm),
        ("steel", steel_albedo, steel_nrm, steel_orm),
        ("rubber", rub_albedo, rub_nrm, rub_orm),
        ("wood_floor", wood_albedo, wood_nrm, wood_orm),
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
    """Import la7_lod0.glb once to extract exterior fuselage & canopy BVHs."""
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
    """Measure exact exterior half-width of La-7 fuselage at (y, z)."""
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((1.2, y, z)), Vector((-1.0, 0.0, 0.0)), 1.5)
    if hit is not None and 0.05 < abs(hit.x) < 0.70:
        return abs(hit.x)
    loc, _, _, _ = fuse_bvh.find_nearest(Vector((0.46, y, z)))
    return min(0.58, abs(loc.x)) if loc is not None else 0.46


def canopy_sill_point(y: float, canopy_bvh: BVHTree, fuse_bvh: BVHTree) -> tuple[float, float]:
    """Return exact exterior sill (x > 0, z) where the La-7 canopy meets the fuselage."""
    best_x, best_z = 0.32, 0.50
    for k in range(60):
        z = 0.72 - k * 0.005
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
    """Sample symmetric starboard-to-port La-7 bubble canopy cross-section on *bvh* at *y*."""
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
            p = snap_to_bvh(origin + direction * 0.36, bvh)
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
    if ht is not None and ht.z > 0.30 and z > ht.z - margin:
        z = ht.z - margin
    hb, hbn, _, _ = hull_bvh.ray_cast(Vector((x, y, -1.4)), Vector((0.0, 0.0, 1.0)), 2.2)
    if hb is not None and hbn is not None and hbn.z < -0.20 and z < hb.z + margin:
        z = hb.z + margin
    return (x, y, z)


# ---------------------------------------------------------------------------
# Showcase La-7 Cockpit Builder Context
# ---------------------------------------------------------------------------


class La7ShowcaseCockpit:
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
        wood_alb, wood_nrm, wood_orm = surface_maps["wood_floor"]

        panel_mat = image_material("La7PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("La7BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        tub_mat = image_material("La7A14Tub", metal_alb, metal_nrm, uv_scale=2.4, orm_path=metal_orm)
        frame_mat = image_material("La7A14Frame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        steel_mat = image_material("La7Steel", steel_alb, steel_nrm, uv_scale=4.0, orm_path=steel_orm)
        rubber_mat = image_material("La7Rubber", rub_alb, rub_nrm, uv_scale=6.0, orm_path=rub_orm)
        wood_mat = image_material("La7WoodFloor", wood_alb, wood_nrm, uv_scale=2.2, orm_path=wood_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "paint": tub_mat,
            "frame": frame_mat,
            "wood_floor": wood_mat,
            "flange": material("La7A14FrameFlange", (.084, .102, .118), .40, .24),
            "black": material("La7Bakelite", (.019, .019, .020), .36, .02),
            "black_leather": material("La7BlackLeather", (.024, .024, .026), .64, .02),
            "olive_cushion": material("La7OliveCushion", (.135, .148, .082), .86, .0),
            "olive_sight": material("La7SightOlive", (.088, .102, .078), .46, .24),
            "pad_canvas": material("La7PadCanvas", (.24, .21, .16), .84, .0),
            "mirror_glass": material("La7MirrorGlass", (.74, .78, .80), .06, .92),
            "steel": steel_mat,
            "alloy": material("La7Alloy", (.42, .45, .44), .30, .86),
            "zinc": material("La7Fasteners", (.26, .28, .26), .42, .68),
            "brass": material("La7Brass", (.38, .24, .075), .36, .82),
            "copper": material("La7Copper", (.44, .19, .09), .38, .80),
            "oxide": material("La7BrownPrimer", (.155, .065, .042), .54, .22),
            "green": material("La7GreenCode", (.052, .165, .062), .44, .10),
            "red": material("La7Red", (.46, .032, .020), .40, .05),
            "amber": material("La7Amber", (.64, .34, .025), .42, .04),
            "yellow": material("La7Yellow", (.74, .48, .028), .44, .02),
            "blue": material("La7OxygenBlue", (.042, .105, .165), .44, .16),
            "leather": material("La7Leather", (.052, .032, .021), .72, .0),
            "webbing": material("La7Webbing", (.29, .26, .17), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("La7Needle", (.82, .88, .74), .48, .04),
            "sight_glass": material("La7InclinometerGlass", (.58, .72, .68), .10, .0, alpha=.45, double_sided=True),
            "armour_edge": material("La7ArmourEdge", (.06, .28, .17), .10, .0, alpha=.64, double_sided=True),
            "refl_edge": material("La7ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "sun_filter": material("La7SunFilterGlass", (.04, .07, .045), .08, .05, alpha=.66, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("La7DialAtlas", atlas_path, roughness=.66, metallic=.04),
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
        spec = LA7_PLACARDS.get(slot_key)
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
                         LA7_BEZEL_CODE.get(name), flange_frac=2.04)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "La7DialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "La7DialAtlas") -> None:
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
        print(f"La-7 cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# A-14 Steel-Grey Delta-Drevesina Tub, Side Frames, Seat, Stick & Pedals
# ---------------------------------------------------------------------------


def build_tub_and_frames(c: La7ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh = ext["canopy_bvh"]
    hull_bvh = ext["hull_bvh"]

    # Cabin tub spans y in [-1.960, -0.295] (strictly ahead of FuselageRear at y=-2.020!)
    y_aft = -1.960
    y_fwd = -0.295
    ys = [y_aft + i * (y_fwd - y_aft) / 36 for i in range(37)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        sx_sill, sz_sill = canopy_sill_point(y, canopy_bvh, fuse_bvh)
        z_levels = [-0.13, -0.02, 0.10, 0.22, 0.34, min(0.44, sz_sill - 0.025), sz_sill - 0.006]
        inset = 0.018 if (y < -1.86 or y > -0.36) else 0.014
        pts = [_clamp_inside_hull(0.0, y, -0.140, hull_bvh, margin=0.022)]
        for z in z_levels:
            ox = fuselage_outer_x(y, z, fuse_bvh)
            x = max(0.05, min(ox, sx_sill + 0.10) - inset)
            pts.append(_clamp_inside_hull(x, y, z, hull_bvh, margin=inset))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)
    c.skin("Continuous La-7 delta-drevesina cabin shell", rings, "paint", thickness=0.005, smooth=True)

    # Forward ASh-82FN steel firewall bulkhead (y = -0.312)
    fwd_ring = rings[-2]
    c.plate("Forward engine firewall", [(p[0] * 0.95, p[2] - 0.004) for p in fwd_ring], -0.312, .012, "frame", .002)

    # Rear canopy closure bulkhead seals the FuselageCenter turtledeck opening at y=-1.960 (strictly inside the
    # FuselageCenter arch so zero sky is occluded above the metal spine while eliminating check_spine_slits.py gaps!)
    sx_aft, sz_aft = canopy_sill_point(-1.960, canopy_bvh, fuse_bvh)
    arch_top = [
        _clamp_inside_hull(
            sx_aft * 1.08 * math.cos(a), -1.960,
            sz_aft - 0.02 + (0.824 - (sz_aft - 0.02)) * (math.sin(a) ** 0.85),
            hull_bvh, margin=0.004,
        )
        for a in (math.pi * k / 20.0 for k in range(21))
    ]
    c.plate(
        "Rear canopy closure bulkhead",
        [(p[0], p[2]) for p in arch_top] + [(-sx_aft * 1.04, 0.25), (0.0, 0.20), (sx_aft * 1.04, 0.25)],
        -1.960, .014, "paint", .002,
    )

    # Lower aft radio-bay bulkhead (y = -1.455) stopping cleanly at the radio shelf height (no dark upper wall!)
    fw_ring = rings[11]  # around y ~ -1.45
    c.plate("Aft radio bay bulkhead", [(p[0] * 0.97, min(p[2] - 0.004, 0.495)) for p in fw_ring], -1.455, .014, "frame", .002)

    # Forward anti-glare cowl deck sealing top of tilted instrument panel (y=-0.542) to windscreen foot (y=-0.298)
    cowl_ys = [-0.544, -0.495, -0.445, -0.395, -0.346, -0.298]
    cowl_rings = []
    n_cx = 19
    for cy in cowl_ys:
        sx, sz = canopy_sill_point(cy, canopy_bvh, fuse_bvh)
        sx = max(0.12, sx - (0.004 if cy > -0.320 else 0.008))
        t = (cy - (-0.544)) / (-0.298 - (-0.544))
        zc = 0.620 * (1.0 - t) + 0.614 * t
        sz_eff = sz + (0.018 * max(0.0, (cy + 0.360) / 0.062))
        margin = 0.004 if cy > -0.320 else (0.008 if cy > -0.360 else 0.012)
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            x = u * sx
            z_prof = sz_eff + (zc - sz_eff) * (max(0.0, 1.0 - u * u) ** 0.35)
            row.append(_clamp_inside_hull(x, cy, z_prof, hull_bvh, margin=margin))
        cowl_rings.append(row)
    c.skin("Forward cowl glare deck", cowl_rings, "paint", thickness=0.005, smooth=True)

    # Aft turtledeck / RSI-4 radio equipment shelf bridging y=-1.445 back to y=-1.965 flush to canopy sills,
    # rising gently at the very back into a painted A-14 rear fairing deck meeting Rear canopy closure bulkhead.
    aft_deck_rings = []
    for ay, z_boost in ((-1.965, 0.145), (-1.860, 0.065), (-1.740, 0.015), (-1.595, 0.000), (-1.445, 0.000)):
        sx, sz = canopy_sill_point(ay, canopy_bvh, fuse_bvh)
        sx = max(0.08, sx - 0.008)
        z_s = sz - 0.002
        aft_deck_rings.append([
            _clamp_inside_hull(-sx, ay, z_s, hull_bvh, margin=0.009),
            _clamp_inside_hull(-sx * 0.58, ay, z_s + 0.012 + z_boost * 0.72, hull_bvh, margin=0.009),
            _clamp_inside_hull(0.0, ay, z_s + 0.018 + z_boost, hull_bvh, margin=0.009),
            _clamp_inside_hull(sx * 0.58, ay, z_s + 0.012 + z_boost * 0.72, hull_bvh, margin=0.009),
            _clamp_inside_hull(sx, ay, z_s, hull_bvh, margin=0.009),
        ])
    c.skin("Aft RSI-4M radio deck cover", aft_deck_rings, "paint", thickness=0.006, smooth=True)

    # =========================================================================
    # LAVOCHKIN LA-7 DELTA-DREVESINA LONGERONS, FORMERS & GUSSETED SIDEWALL RIBS
    # Derived strictly inside tub_half_ring so ZERO lower ribs poke outside the cabin shell!
    # =========================================================================
    frame_ys = (-1.43, -1.16, -0.89, -0.62, -0.36)
    for side in (-1, 1):
        sname = "Port" if side < 0 else "Starboard"
        upper_nodes = []
        lower_nodes = []
        mid_nodes = []
        for ty in frame_ys:
            sb = tub_half_ring(ty)
            # sb indices: 0=bottom(-0.14), 1=(-0.13), 2=(-0.02), 3=(0.10), 4=(0.22), 5=(0.34), 6=(upper), 7=(sill)
            p_bot = sb[2]
            p_mid = sb[4]
            p_top = sb[6]
            lower_nodes.append((side * max(0.20, abs(p_bot[0]) - 0.016), ty, p_bot[2] + 0.012))
            mid_nodes.append((side * max(0.22, abs(p_mid[0]) - 0.014), ty, p_mid[2]))
            upper_nodes.append((side * max(0.22, abs(p_top[0]) - 0.014), ty, p_top[2]))

        c.tube(f"{sname} upper longeron", upper_nodes, .0115, "frame", 3)
        c.tube(f"{sname} mid stringer", mid_nodes, .0085, "frame", 3)
        c.tube(f"{sname} lower longeron", lower_nodes, .0110, "frame", 3)

        for idx in range(len(frame_ys)):
            c.rod(f"{sname} cabin frame rib", lower_nodes[idx], upper_nodes[idx], .0105, "frame", 14)
            u_pt = Vector(upper_nodes[idx])
            l_pt = Vector(lower_nodes[idx])
            u_wall = Vector(_clamp_inside_hull(u_pt.x + side * .016, u_pt.y, u_pt.z, hull_bvh, margin=0.016))
            l_wall = Vector(_clamp_inside_hull(l_pt.x + side * .016, l_pt.y, l_pt.z, hull_bvh, margin=0.020))
            c.strip(f"{sname} upper frame gusset", tuple(u_pt), tuple(u_wall), .026, .024, "frame")
            c.strip(f"{sname} lower frame gusset", tuple(l_pt), tuple(l_wall), .026, .024, "frame")
            c.rivet("Frame gusset rivet", (u_pt.x - side * .003, u_pt.y, u_pt.z), (-side, 0, .1), .0020, "zinc")
            if idx + 1 < len(frame_ys):
                if idx % 2 == 0:
                    c.rod(f"{sname} sidewall brace", lower_nodes[idx], upper_nodes[idx + 1], .0082, "frame", 12)
                else:
                    c.rod(f"{sname} sidewall brace", upper_nodes[idx], lower_nodes[idx + 1], .0082, "frame", 12)

        # Inner sill coaming ledge seated cleanly ABOVE the leather bolsters (zero wavy clipping!)
        # and running full cabin length back to y=-1.96 to seal the aft-left sill corner pinhole!
        sill_in, sill_out = [], []
        for y in ys[0:-1:2]:
            sx, sz = canopy_sill_point(y, canopy_bvh, fuse_bvh)
            sill_in.append(_clamp_inside_hull(side * (sx - 0.032), y, sz - 0.005, hull_bvh, margin=0.009))
            sill_out.append(_clamp_inside_hull(side * (sx - 0.004), y, sz - 0.002, hull_bvh, margin=0.007))
        c.skin("Cockpit sill ledge", [sill_in, sill_out] if side > 0 else [sill_out, sill_in], "frame", thickness=0.004, smooth=False)

    # Delegate authentic wooden floorboards, armored seat + RSI-4 radio bay, stirrup pedals & R-1 stick!
    floor_ys = [y for y in ys if y >= -1.46]
    build_la7_floor_stick_pedals_seat(c, ext, _clamp_inside_hull, fuselage_outer_x, floor_ys)


# ---------------------------------------------------------------------------
# Bubble Canopy Glazing, Riveted Bows & 55 mm Flat Internal Armoured Glass
# ---------------------------------------------------------------------------


def build_canopy_and_armour(c: La7ShowcaseCockpit, ext: dict) -> dict:
    canopy_bvh = ext["canopy_bvh"]
    wind_bvh = ext["windscreen_bvh"]
    hood_bvh = ext["hood_bvh"]
    fuse_bvh = ext["fuselage_bvh"]
    hull_bvh = ext["hull_bvh"]

    y_tail = -1.965
    y_rear_hoop = -1.482
    y_bow = -0.686
    y_foot = -0.298

    def ring_at(y: float, bvh: BVHTree, count: int = 45, inset: float = 0.004):
        sx, sz = canopy_sill_point(y, canopy_bvh, fuse_bvh)
        return sample_canopy_ring(y, bvh, sz, sx, count=count, inset=inset)

    foot_bow = ring_at(y_foot, wind_bvh, count=33)
    wind_bow = ring_at(y_bow, canopy_bvh, count=49)
    rear_bow = ring_at(y_rear_hoop, hood_bvh, count=45)
    tail_bow = ring_at(y_tail, hood_bvh, count=33)

    # 1. Outer blown Plexiglas glazing (`HoodPane` sliding + rear, `QuarterPanes` forward windscreen)
    hood_ys = [y_tail + i * (y_bow - y_tail) / 16.0 for i in range(17)]
    hood_rings = [ring_at(yy, hood_bvh, count=45) for yy in hood_ys]
    hood_obj = c.skin("HoodPane", hood_rings, "glass", smooth=True)
    c.live.append(hood_obj)

    ws_ys = [y_bow + i * (y_foot - y_bow) / 9.0 for i in range(10)]
    ws_rings = [ring_at(yy, wind_bvh, count=45) for yy in ws_ys]
    q_obj = c.skin("QuarterPanes", ws_rings, "glass", smooth=True)
    c.live.append(q_obj)

    # 2. Authentic Narrower (~21.6 cm) Flat Laminated K-4 Armoured Glass Slab
    #    (`ArmourPane` + bottle-green `ArmourEdge` + riveted A-14 steel U-channel `Armour rebate`)
    #    Matches la7_monino_pbp1a_gunsight.jpg & sim_dcs_la7_pilot_eye_gunsight.jpg!
    c_bl = Vector((-0.112, -0.405, 0.640))
    c_br = Vector((+0.112, -0.405, 0.640))
    c_tr = Vector((+0.102, -0.618, 0.834))
    c_tl = Vector((-0.102, -0.618, 0.834))
    inner_ws = [c_bl, c_br, c_tr, c_tl]

    pane_n = (c_br - c_bl).cross(c_tl - c_bl).normalized()
    if pane_n.y < 0:
        pane_n = -pane_n  # outward normal (+Y forward, +Z up)

    c.pane("ArmourPane", [tuple(p) for p in inner_ws])

    # Translucent bottle-green laminated slab edges (`ArmourEdge`), strictly inset inside
    # the full-depth steel U-channel `Armour rebate` so zero unframed glass protrudes!
    slab_d = 0.022
    for p in inner_ws:
        ht, _, _, _ = wind_bvh.ray_cast(p, pane_n, 0.25)
        if ht is not None:
            slab_d = min(slab_d, max(0.014, (ht - p).length - 0.012))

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
    # the slab depth from outer glass lip (-slab_d - 0.002) to inner bolted flange (+0.0075).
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
    # Subtle arched upper steel cap hugging top of Armour rebate (matches Monino #27 rounded armoured top!)
    arch_cap_pts = []
    for k in range(9):
        u = -1.0 + 2.0 * k / 8.0
        p_base = c_tl.lerp(c_tr, k / 8.0)
        z_lift = 0.011 * (1.0 - u * u)
        arch_cap_pts.append(tuple(p_base + Vector((0.0, -0.004 * (1.0 - u * u), z_lift))))
    c.tube("Armour top arch cap", arch_cap_pts, .0070, "frame", 3)

    # Solid steel mounting brackets anchoring the internal 55 mm armour frame directly to the
    # forward glare deck (bottom) and the windscreen canopy arch (top) — zero floating gap!
    for side in (-1, 1):
        bot_c = c_br if side > 0 else c_bl
        top_c = c_tr if side > 0 else c_tl
        c.strip(
            f"Armour lower mount {'R' if side > 0 else 'L'}",
            tuple(bot_c + Vector((0, 0.004, 0.006))),
            (side * 0.124, -0.415, 0.598),
            .016, .020, "frame",
        )
        bow_anchor = min(wind_bow, key=lambda p: (Vector(p) - top_c).length)
        c.strip(
            f"Armour upper mount {'R' if side > 0 else 'L'}",
            tuple(top_c),
            tuple(Vector(bow_anchor) + (Vector((0, y_bow, 0.50)) - Vector(bow_anchor)).normalized() * 0.010),
            .015, .016, "frame",
        )

    # 3. Structural swept U-channel canopy bows, horizontal side bars & sill rails hugging exterior glass
    bow_prof = [
        (-0.010, 0.000), (0.010, 0.000),
        (0.0115, 0.0035), (0.0105, 0.012),
        (0.0070, 0.015), (0.0055, 0.019),
        (-0.0055, 0.019), (-0.0070, 0.015),
        (-0.0105, 0.012), (-0.0115, 0.0035),
    ]
    light_bow_prof = [(u * 0.78, v * 0.80) for u, v in bow_prof]
    hbar_prof = [(u * 0.72, v * 0.72) for u, v in bow_prof]
    seal_prof = [(-0.0024, 0.000), (0.0024, 0.000), (0.0024, 0.0036), (-0.0024, 0.0036)]

    shadows = []
    for name, bow, prof, bow_y, screws in (
        ("Inner Foot", foot_bow, light_bow_prof, y_foot, (8, 16, 24)),
        ("Inner Windscreen", wind_bow, bow_prof, y_bow, (6, 14, 24, 34, 42)),
        ("Inner HoodRear", rear_bow, light_bow_prof, y_rear_hoop, (8, 22, 36)),
        ("Inner HoodTail", tail_bow, light_bow_prof, y_tail, (8, 16, 24)),
    ):
        ctr = Vector((0.0, bow_y, 0.50))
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

    # Signature La-7 riveted horizontal side reinforcing bars across windscreen & sliding hood!
    # Hug exterior glass (< 4 mm) and meet Inner Windscreen / Inner HoodRear / Inner Foot cleanly (bar_ends=0!)
    z_hbar = 0.725
    for side in (-1, 1):
        sfx = "R" if side > 0 else "L"
        # Sliding hood horizontal bar (y_bow -> y_rear_hoop, terminating directly onto both bows!)
        hood_hbar = []
        for k in range(13):
            t = k / 12.0
            yh = y_bow + (y_rear_hoop - y_bow) * t
            zh = z_hbar - 0.012 * t
            h = hood_bvh.ray_cast(Vector((side * 0.9, yh, zh)), Vector((-side, 0.0, 0.0)), 1.0)[0]
            if h is not None:
                inw = Vector((-side * 0.88, 0.0, -0.25)).normalized()
                hood_hbar.append(tuple(Vector((side * abs(h.x), yh, zh)) + inw * 0.004))
        if len(hood_hbar) >= 3:
            # Snap start/end directly onto Inner Windscreen and Inner HoodRear bows!
            hood_hbar[0] = min(wind_bow, key=lambda p: (Vector(p) - Vector(hood_hbar[0])).length)
            hood_hbar[-1] = min(rear_bow, key=lambda p: (Vector(p) - Vector(hood_hbar[-1])).length)
            c.swept_section(
                f"Inner HoodHBar{sfx}", hood_hbar, hbar_prof,
                lambda _p, s=side: Vector((-s * 0.88, 0.0, -0.25)).normalized(),
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
            )
            rivet_polyline(
                c, f"Inner HoodHBar{sfx} rivet", hood_hbar,
                lambda _p, s=side: Vector((-s * 0.88, 0.0, -0.25)).normalized(),
                .014, every=2, radius=.0015, skip_ends=1,
            )

        # Windscreen side horizontal bar aligned 1:1 with exterior WindscreenFrame horizontal bar (z=0.725!)
        # Runs from front windscreen glass at z=0.725 (joining Armour rebate side post) to Inner Windscreen bow!
        ws_hbar = []
        y_hbar_fwd = -0.498
        for k in range(9):
            t = k / 8.0
            yh = y_hbar_fwd + (y_bow - y_hbar_fwd) * t
            h = wind_bvh.ray_cast(Vector((side * 0.9, yh, z_hbar)), Vector((-side, 0.0, 0.0)), 1.0)[0]
            if h is not None:
                inw = Vector((-side * 0.85, 0.0, -0.30)).normalized()
                ws_hbar.append(tuple(Vector((side * abs(h.x), yh, z_hbar)) + inw * 0.004))
        if len(ws_hbar) >= 3:
            # Anchor front end cleanly onto Armour rebate side post at z=0.725 and rear end onto Inner Windscreen bow!
            arm_t = (z_hbar - c_bl.z) / max(1e-6, c_tr.z - c_bl.z)
            arm_p = (c_br if side > 0 else c_bl).lerp(c_tr if side > 0 else c_tl, arm_t)
            ws_hbar[0] = (arm_p.x, arm_p.y, z_hbar)
            ws_hbar[-1] = min(wind_bow, key=lambda p: (Vector(p) - Vector(ws_hbar[-1])).length)
            c.swept_section(
                f"Inner WindscreenHBar{sfx}", ws_hbar, hbar_prof,
                lambda _p, s=side: Vector((-s * 0.85, 0.0, -0.30)).normalized(),
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
            )

    # Authentic La-7 Overhead Rectangular Rear-View Mirror (#68 in Фиг. 145, sim_dcs_la7_canopy_mirror_sightline.jpg)
    # Mounted cleanly on Inner Windscreen bow crown (bottom at z=0.846 > +1.65 deg boreline z=0.776!)
    bow_top = wind_bow[len(wind_bow) // 2]
    c.box("Rear mirror bow bracket", (0.0, bow_top[1] - 0.004, bow_top[2] - 0.014), (.024, .016, .016), "frame", .002)
    c.rod("Rear mirror stalk", (0.0, bow_top[1] - 0.004, bow_top[2] - 0.016), (0.0, bow_top[1] - 0.010, 0.864), .0042, "steel", 10)
    c.box("Rear mirror housing", (0.0, bow_top[1] - 0.012, 0.864), (.106, .012, .034), "frame", .003, (math.radians(-6), 0, 0))
    c.box("Rear mirror glass", (0.0, bow_top[1] - 0.018, 0.864), (.098, .003, .027), "mirror_glass", .001, (math.radians(-6), 0, 0))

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
            sfx = "R" if side > 0 else "L"
            c.swept_section(
                f"Inner {seg_name}{sfx}", s_pts, sill_prof,
                lambda _p, s=side: Vector((-s * 0.85, 0.0, -0.45)).normalized(),
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6),
            )
            shadows.append(c.tube(f"{seg_name}{sfx} shadow", sh_pts, .005, "frame", 2))

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))
    rake_deg = math.degrees(math.atan2(pane_n.z, pane_n.y))
    return {"armour_rake_deg": round(rake_deg, 2), "armour_normal": [round(v, 4) for v in pane_n], "slab_d_mm": round(slab_d * 1000, 1)}


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: La7ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh = ext["canopy_bvh"]
    rings = []
    for y in (-1.92, -1.46, -1.08, -0.72, -0.46, -0.31):
        sx, sz = canopy_sill_point(y, canopy_bvh, fuse_bvh)
        ox = min(fuselage_outer_x(y, sz, fuse_bvh), sx + 0.06) - 0.016
        ox_mid = fuselage_outer_x(y, 0.20, fuse_bvh) - 0.018
        rings.append([
            (ox, y, sz), (ox_mid, y, 0.20), (ox_mid * 0.68, y, -0.11),
            (-ox_mid * 0.68, y, -0.11), (-ox_mid, y, 0.20), (-ox, y, sz),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-.246, 0.344), (.246, 0.344), (.236, 0.566), (.176, 0.606), (-.176, 0.606), (-.236, 0.566),
    ], -0.553, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-.24, 0.34), (.24, 0.34), (.20, 0.56), (.148, 0.715), (-.148, 0.715), (-.20, 0.56),
    ], -1.337, .012, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="la7_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "la7_cockpit_atlas.png")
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
            for key in ("crinkle", "metal", "frame", "steel", "rubber", "wood_floor")
        }

        c = La7ShowcaseCockpit(atlas_path, surface_maps)
        build_tub_and_frames(c, ext)
        armour_info = build_canopy_and_armour(c, ext)
        build_la7_panel_and_sight(c, ext)
        build_la7_sidewalls_and_consoles(c, ext, _clamp_inside_hull, fuselage_outer_x, canopy_sill_point)
        build_shadow_proxy(c, ext)
        c.export(output, ext)
        print(f"[la7-cockpit] armour={armour_info}")


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_la7_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/la7/model/la7_lod0.glb"))
    parser.add_argument("--output", type=Path, default=Path("game/assets/aircraft/la7/model/la7_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
