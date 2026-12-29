"""Build the showcase Lavochkin La-5FN hero 3D cockpit GLB (Spec 0011 W3-03 / Spec 0016).

Fitted directly to `la5fn_lod0.glb` exterior BVHs (`FuselageFront`, `FuselageCenter`,
`FuselageRear`, `Canopy`, `CanopyHoodGlass`, `RearCanopyGlass`) so the iconic La-5FN
55 mm laminated front armoured windscreen, blown teardrop sliding canopy, 55 mm rear
armoured headrest glass, cut-down aft turtledeck shelf, VVS A-14 steel-grey interior
with delta-drevesina structural stringers, matte crinkle instrument panel with metric
Cyrillic VVS dials (calibrated 1:1 to `FighterCockpit.cs` `Fit.VvsFighter`), PBP-1A
reflector gunsight, curved Soviet gun-grip control column, 4-lever port ASh-82FN engine
quadrant, RSI-4 radio, and suspended rudder pedals close the cabin with zero defects on
`check_cockpit_geometry.py --aircraft la5fn --strict-controls`.

100% original procedural geometry, seamless 512x512 VVS PBR surface maps (albedo, normal,
ORM) + vertex ContactAO, and 2048x2048 Soviet VVS metric dial & placard atlas (Protected,
ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_la5fn_cockpit.py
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
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from aircraft_common import (  # noqa: E402
        box,
        cylinder,
        cylinder_between,
        export_glb,
        image_material,
        join_cockpit_meshes,
        join_meshes,
        material,
        mesh_object,
        new_collection,
        reset_scene,
        tube_from_points,
    )
    from cockpit_card_audit import (  # noqa: E402
        CardRegistry,
        audit_cards,
        create_card,
        pilot_eye_blender,
        placard_uv_corners,
        set_card_uvs,
        unregistered_atlas_objects,
    )
    from build_spitfire_cockpit import bake_contact_ao  # noqa: E402
    from build_la5fn import (  # noqa: E402
        ARMOUR_HW_BOT,
        ARMOUR_HW_TOP,
        ARMOUR_Y_BOT,
        ARMOUR_Y_TOP,
        ARMOUR_Z_BOT,
        ARMOUR_Z_TOP,
        CANOPY_BOW_Y,
        CANOPY_FOOT_Y,
        CANOPY_MID_ARCH_Y,
        CANOPY_REAR_Y,
        CANOPY_SLIDE_REAR_Y,
        _interp_canopy,
        canopy_ring,
    )


# ---------------------------------------------------------------------------
# 2048x2048 VVS Lavochkin La-5FN (ASh-82FN) Metric Dial & Placard Atlas
# Calibrated 1:1 to FighterCockpit.cs Fit.VvsFighter sweeps.
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "la5fn"
ART_PX = 512

# Authoritative pilot eye datum (Blender frame: +X stbd, +Y nose, +Z up)
EYE_BLENDER = (0.000, -1.160, 0.785)

# (title, unit, marks, angles_cw_from_12, minor_divisions)
LA5_DIALS: dict[str, tuple] = {
    # FighterCockpit.cs Fit.VvsFighter: SpeedMarks 100..750 km/h -> SpeedAngles -144..+150
    "Airspeed": (
        "СКОРОСТЬ", "КМ/Ч",
        (100, 150, 200, 300, 400, 500, 600, 700, 750),
        (-144, -132, -110, -60, -8, 44, 94, 132, 150),
        5,
    ),
    "Horizon": ("", "", (), (), 1),
    # FighterCockpit.cs Fit.VvsFighter: ClimbMarks -30..+30 m/s -> ClimbAngles -139..+139
    "Climb": (
        "ВАРИОМЕТР", "М/С",
        ("30", "20", "10", "5", "0", "5", "10", "20", "30"),
        (-139, -107, -71, -43, 0, 43, 71, 107, 139),
        5,
    ),
    "Altitude": ("ВЫСОТА", "100 М", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "КМ", tuple(range(10)), tuple(range(0, 360, 36)), 2),
    "Direction": ("", "", (), (), 1),
    "Turn": ("ПОВОРОТ", "Л             П", (), (), 1),
    "Compass": (
        "", "",
        ("С", "3", "6", "В", "12", "15", "Ю", "21", "24", "З", "30", "33"),
        tuple(range(0, 360, 30)),
        3,
    ),
    # FighterCockpit.cs Fit.VvsFighter: Linear(rpm, 0, 3000, -135, 135) (ASh-82FN max 2500 RPM)
    "Rpm": (
        "ОБОРОТЫ", "ОБ/МИН x100",
        (0, 5, 10, 15, 20, 25, 30),
        tuple(-135.0 + 270.0 * v / 30.0 for v in range(0, 31, 5)),
        5,
    ),
    # FighterCockpit.cs Fit.VvsFighter: Linear(mapMmHg, 300, 1200, -135, 135) (ASh-82FN forsazh 1180)
    "Boost": (
        "НАДДУВ", "ММ РТ.СТ.",
        (300, 450, 600, 750, 900, 1050, 1200),
        tuple(range(-135, 136, 45)),
        3,
    ),
    # FighterCockpit.cs Fit.VvsFighter: Linear(oilC, 0, 120, -135, 135)
    "OilTemp": (
        "Т. МАСЛА", "°C",
        (0, 20, 40, 60, 80, 100, 120),
        tuple(range(-135, 136, 45)),
        2,
    ),
    # Static ASh-82FN radial Cylinder Head Temperature (ТЦТ-9, 0..300 °C)
    "Cht": (
        "ГОЛОВКИ", "°C",
        (0, 50, 100, 150, 200, 250, 300),
        tuple(range(-135, 136, 45)),
        5,
    ),
    # Static ASh-82FN oil pressure (ЭМ-10, 0..10 kg/cm²)
    "OilPressure": (
        "ДАВЛ. МАСЛА", "КГ/СМ²",
        (0, 2, 4, 6, 8, 10),
        (-135, -81, -27, 27, 81, 135),
        4,
    ),
    # FighterCockpit.cs Fit.VvsFighter: Linear(fuelFrac, 0, 1, -135, 135) (La-5FN 460 L total)
    "Fuel": (
        "ТОПЛИВО", "ЛИТРЫ",
        (0, 115, 230, 345, 460),
        (-135.0, -67.5, 0.0, 67.5, 135.0),
        5,
    ),
    "Undercarriage": ("ШАССИ", "УБР · · · ВЫП", (), (), 1),
    "AirPressure": (
        "ВОЗДУХ", "КГ/СМ²",
        (0, 30, 60, 90, 120, 150),
        (-135, -81, -27, 27, 81, 135),
        3,
    ),
    "Clock": ("АЧХ", "ВВС СССР", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "Oxygen": (
        "КИСЛОРОД", "КГ/СМ²",
        (0, 50, 100, 150),
        (-135, -45, 45, 135),
        5,
    ),
    "Rsi4Dial": (
        "РСИ-4Д", "ЧАСТОТА",
        (150, 165, 180, 195, 210, 225, 240),
        (-135, -90, -45, 0, 45, 90, 135),
        3,
    ),
}

LA5_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(132, 156, (206, 48, 38))],  # Vne 700+ km/h
    "Rpm": [(9.0, 72.0, (56, 156, 72)), (72.0, 90.0, (218, 168, 42)), (90.0, 135.0, (206, 48, 38))],
    "Boost": [(-30, 60, (56, 156, 72)), (60, 126, (218, 168, 42)), (126, 135, (206, 48, 38))],
    "OilTemp": [(-22, 45, (56, 156, 72)), (45, 78, (218, 168, 42)), (78, 135, (206, 48, 38))],
    "Cht": [(0, 45, (56, 156, 72)), (45, 68, (218, 168, 42)), (68, 135, (206, 48, 38))],
    "OilPressure": [(0, 68, (56, 156, 72)), (-135, -72, (206, 48, 38))],
    "Fuel": [(-135, -95, (206, 48, 38))],
    "AirPressure": [(-27, 81, (56, 156, 72))],
    "Oxygen": [(-135, -90, (206, 48, 38)), (-45, 135, (64, 146, 198))],
}

VVS_CODES: dict[str, str] = {
    "Airspeed": "УС-750",
    "Altitude": "ВД-12",
    "Climb": "ВАР-30",
    "Turn": "ПД-1",
    "Rpm": "ТЭ-22",
    "Boost": "МВ-12",
    "OilTemp": "ТМ-3",
    "Cht": "ТЦТ-9",
    "OilPressure": "ЭМ-10",
    "Fuel": "БЭ-3",
    "AirPressure": "МВ-150",
    "Oxygen": "КПА-3",
}

STATIC_POINTERS: dict[str, float] = {
    "Cht": 32.0,          # ~185 °C normal cruise ASh-82FN CHT
    "OilPressure": 28.0,  # ~6.0 kg/cm² nominal oil pressure
    "AirPressure": 35.0,  # ~95 kg/cm² compressed air bottle
    "Oxygen": 68.0,       # ~115 kg/cm² O2 reserve
}

LA5_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Power": ("ГАЗ · ШАГ · КОРРЕКТОР", "МАЛЫЙ · ПОЛНЫЙ · ФОРСАЖ", 3.4, "dark"),
    "Supercharger": ("НАГНЕТАТЕЛЬ", "1 СКОРОСТЬ  ·  2 СКОРОСТЬ", 3.2, "dark"),
    "Cooling": ("ЛОБОВЫЕ ЖАЛЮЗИ · СТВОРКИ", "ОТКР.  ·  ПОТОК  ·  ЗАКР.", 3.4, "dark"),
    "Trim": ("ТРИММЕР РУЛЯ ВЫСОТЫ", "НА КАБРИР.  ·  НА ПИКИР.", 3.4, "dark"),
    "FuelCock": ("ПОЖАРНЫЙ КРАН", "БАКИ ОТКР.  ·  ЗАКР.", 3.2, "dark"),
    "Radio": ("РСИ-4Д  УКВ РАДИО", "ПРИЕМ  ·  ПЕРЕДАЧА  ·  ВЫКЛ", 3.2, "dark"),
    "Chassis": ("ШАССИ  ·  ЩИТКИ", "УБРАНО  ·  НЕЙТР.  ·  ВЫПУЩ.", 3.2, "dark"),
    "Electrical": ("ЭЛЕКТРОЩИТОК АЗС", "ПИТО · КОД · АНО · РАЦИЯ", 3.4, "dark"),
    "OxygenPlacard": ("КИСЛОРОД КПА-3бис", "ПОДАЧА  ·  АВАР.  ·  ЗАКР.", 3.0, "dark"),
    "Jettison": ("АВАРИЙНЫЙ СБРОС ФОНАРЯ", "ПОТЯНУТЬ НА СЕБЯ", 3.4, "red"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(LA5_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(LA5_PLACARDS, len(ATLAS_SLOTS))})
assert len(ATLAS_SLOTS) <= ATLAS_COLS * ATLAS_COLS, f"Atlas overflow: {len(ATLAS_SLOTS)}"


def _load_pil_font(size: int):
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
                shade = 1.0 - 0.48 * (t * t)
            else:
                shade = 1.0 + 0.04 * (1.0 - r / 0.74)
            bezel_dir = max(0.0, (-dx * 0.35 - dy * 0.85))
            if r > 0.80:
                t2 = min(1.0, (r - 0.80) / 0.20)
                shade *= 1.0 - 0.22 * t2 * bezel_dir
            r0, g0, b0 = px[x, y]
            px[x, y] = (
                max(0, min(255, int(r0 * shade))),
                max(0, min(255, int(g0 * shade))),
                max(0, min(255, int(b0 * shade))),
            )


def generate_la5fn_atlas(path: str) -> None:
    """Paint the 2048x2048 7x7 Soviet VVS La-5FN metric dial & placard atlas."""
    from PIL import Image, ImageDraw
    from cockpit_card_audit import WIDE_STRIP_ASPECT, fit_font, letterbox_square, strip_size, wide_strip

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (18, 20, 22))
    fonts = {s: _load_pil_font(s) for s in (15, 16, 18, 20, 22, 24, 26, 28, 30, 32, 34, 36, 40)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(LA5_DIALS.items()):
        rng = random.Random(idx * 173 + 5082)
        coarse = Image.new("L", (48, 48))
        coarse.putdata([rng.randrange(16, 25) for _ in range(48 * 48)])
        fine = Image.new("L", (160, 160))
        fine.putdata([rng.randrange(0, 6) for _ in range(160 * 160)])
        base_l = coarse.resize((ART_PX, ART_PX), Image.Resampling.BICUBIC)
        fine_l = fine.resize((ART_PX, ART_PX), Image.Resampling.BILINEAR)
        tile = Image.new("RGB", (ART_PX, ART_PX))
        bpx, fpx, tpx = base_l.load(), fine_l.load(), tile.load()
        for yy in range(ART_PX):
            for xx in range(ART_PX):
                v = bpx[xx, yy] + fpx[xx, yy] - 2
                tpx[xx, yy] = (max(10, v), max(11, v + 1), max(12, v + 2))

        draw = ImageDraw.Draw(tile)
        # Authentic VVS greenish-cream phosphor numerals
        ink = (232, 238, 212)
        muted = (164, 174, 162)
        label, unit, marks, angles, divisions = spec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(52, 58, 60), width=2)
        for a0, a1, col in LA5_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=10)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 188)), fill=ink, width=8)
            fsize = 34 if len(marks) <= 7 else (28 if len(marks) <= 10 else 24)
            num_r = 148 if len(marks) <= 9 else 156
            draw.text(dial_pt(angle, num_r), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle and divisions > 1:
                    for k in range(1, divisions):
                        sub = angle + (end - angle) * k / divisions
                        is_half = (divisions % 2 == 0 and k == divisions // 2)
                        r_in = 198 if is_half else 208
                        draw.line(
                            (dial_pt(sub, 223), dial_pt(sub, r_in)),
                            fill=ink if is_half else muted,
                            width=4 if is_half else 3,
                        )

        if name not in {"Horizon", "Direction", "Compass", "AltitudeThousands"}:
            for sx, sy in ((c - 26, c + 50), (c + 26, c + 50)):
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(42, 46, 48), outline=(78, 84, 86), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(14, 16, 18), width=2)

        if label:
            f_lbl = fonts[20 if len(label) > 9 else 26]
            draw.text((c, 184), label, font=f_lbl, fill=ink, anchor="mm")
        if unit:
            draw.text((c, 326), unit, font=fonts[18 if len(unit) > 8 else 22], fill=muted, anchor="mm")
        if name in VVS_CODES:
            draw.text((c, 404 if name != "Airspeed" else 224), VVS_CODES[name],
                      font=fonts[15], fill=(124, 134, 128), anchor="mm")

        if name == "Horizon":
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                w = 6 if ang in (-30, 0, 30) else 4
                r_in = 184 if ang == 0 else 194
                draw.line((dial_pt(ang, 214), dial_pt(ang, r_in)), fill=ink, width=w)
            draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)
        elif name == "Turn":
            draw.arc((88, 174, 424, 376), 38, 142, fill=(54, 60, 62), width=22)
            draw.arc((88, 174, 424, 376), 39, 141, fill=muted, width=7)
            for xx in (216, 296):
                draw.line((xx, 336, xx, 380), fill=ink, width=6)
            for ang in (-45, -22.5, 0, 22.5, 45):
                r_in = 190 if ang in (-45, 0, 45) else 204
                draw.line((dial_pt(ang, 222), dial_pt(ang, r_in)), fill=ink, width=5)
        elif name == "Direction":
            draw.rounded_rectangle((78, 140, 434, 356), radius=18, fill=(24, 28, 30), outline=muted, width=4)
            draw.polygon([(c, 152), (c - 12, 128), (c + 12, 128)], fill=ink)
            draw.text((c, 392), "КИ-10 КОМПАС", font=fonts[20], fill=muted, anchor="mm")
        elif name == "Undercarriage":
            draw.ellipse((c - 196, c - 196, c + 196, c + 196), outline=muted, width=2)
            draw.text((c - 108, c - 60), "ЛЕВ", font=fonts[24], fill=muted, anchor="mm")
            draw.text((c + 108, c - 60), "ПРАВ", font=fonts[24], fill=muted, anchor="mm")
            draw.text((c, c - 124), "УБРАНО", font=fonts[22], fill=ink, anchor="mm")
            draw.text((c, c + 132), "ВЫПУЩЕНО", font=fonts[20], fill=ink, anchor="mm")
        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(72, 80, 78), width=3)
            for off in (-18, 18):
                draw.line((c + off, c - 122, c + off, c + 122), fill=(166, 178, 152), width=4)
            draw.line((c - 58, c, c + 58, c), fill=(116, 126, 118), width=3)
            draw.polygon([(c, c - 128), (c - 10, c - 108), (c + 10, c - 108)], fill=ink)
        elif name == "Altitude":
            draw.rounded_rectangle((c + 56, c - 24, c + 144, c + 24), radius=7,
                                   fill=(26, 30, 32), outline=muted, width=3)
            draw.text((c + 100, c), "760", font=fonts[20], fill=ink, anchor="mm")

        if name in STATIC_POINTERS:
            pa = STATIC_POINTERS[name]
            px1, py1 = dial_pt(pa, 176)
            px0, py0 = dial_pt(pa + 180, 38)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(32, 36, 38), outline=ink, width=3)
        elif name == "Clock":
            for ang, r_l, w_l in ((304.0, 120, 10), (72.0, 168, 7), (20.0, 192, 3)):
                draw.line((c, c, *dial_pt(ang, r_l)), fill=ink, width=w_l)
            draw.ellipse((c - 13, c - 13, c + 13, c + 13), fill=(32, 36, 38), outline=ink, width=3)
            draw.ellipse((c - 48, c + 44, c + 48, c + 140), outline=muted, width=3)
            draw.line((c, c + 92, c + 20, c + 68), fill=ink, width=4)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    for name, (l1, l2, aspect, style) in LA5_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        if style == "red":
            bg, fg1, fg2, brd = (118, 26, 22), (244, 240, 226), (224, 206, 188), (210, 184, 152)
        else:
            bg, fg1, fg2, brd = (22, 24, 26), (234, 236, 218), (180, 186, 178), (134, 142, 146)
        strip = Image.new("RGB", (w_px, h_px), bg)
        d = ImageDraw.Draw(strip)
        d.rounded_rectangle((8, 8, w_px - 8, h_px - 8), radius=12, outline=brd, width=5)
        for rx, ry in ((24, 24), (w_px - 24, 24), (24, h_px - 24), (w_px - 24, h_px - 24)):
            d.ellipse((rx - 7, ry - 7, rx + 7, ry + 7), fill=brd, outline=(14, 16, 18), width=2)
        f1 = fit_font(_load_pil_font, d, l1, max(20, int(h_px * 0.34)), w_px - 88)
        f2 = fit_font(_load_pil_font, d, l2, max(15, int(h_px * 0.22)), w_px - 88)
        d.text((w_px * 0.5, h_px * 0.32), l1, font=f1, fill=fg1, anchor="mm")
        d.line((34, h_px * 0.55, w_px - 34, h_px * 0.55), fill=brd, width=3)
        d.text((w_px * 0.5, h_px * 0.77), l2, font=f2, fill=fg2, anchor="mm")
        if aspect >= WIDE_STRIP_ASPECT:
            strip = wide_strip(_load_pil_font, (w_px, h_px), l1, l2, bg, fg1, brd)
        paste_tile(slot, letterbox_square(strip, bg))

    Path(path).parent.mkdir(parents=True, exist_ok=True)
    atlas.save(path)


def generate_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize seamless 512x512 Soviet VVS La-5FN PBR surface maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(50821)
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

    # 1. Authentic VVS A-14 Steel-Grey Instrument Panel Enamel (1944 manual p.5-7 & IL-2 4K refs — NOT black!)
    crinkle_h = 0.36 * _tile_noise(140) + 0.38 * _tile_noise(64) + 0.26 * _tile_noise(20)
    crinkle_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_albedo[..., 0] = np.clip(92 + crinkle_h * 14, 70, 118)
    crinkle_albedo[..., 1] = np.clip(104 + crinkle_h * 14, 80, 130)
    crinkle_albedo[..., 2] = np.clip(112 + crinkle_h * 14, 88, 138)
    crinkle_nrm = _height_to_normal(crinkle_h, 1.45)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(154 + crinkle_h * 22, 120, 194)
    crinkle_orm[..., 2] = 36

    # 2. VVS A-14 Steel-Grey Interior Enamel (#5d6870)
    a14_h = 0.24 * _tile_noise(128) + 0.46 * _tile_noise(36) + 0.30 * _tile_noise(12)
    a14_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    a14_albedo[..., 0] = np.clip(93 + a14_h * 14, 70, 120)
    a14_albedo[..., 1] = np.clip(104 + a14_h * 14, 80, 132)
    a14_albedo[..., 2] = np.clip(111 + a14_h * 14, 86, 138)
    a14_nrm = _height_to_normal(a14_h, 1.15)
    a14_orm = np.zeros((n, n, 3), dtype=np.uint8)
    a14_orm[..., 0] = 255
    a14_orm[..., 1] = np.clip(144 + a14_h * 20, 112, 182)
    a14_orm[..., 2] = 40

    # 3. Lavochkin Delta-Drevesina Plywood Sidewall painted smooth matte neutral A-14 grey (NO blue tint!)
    ply_h = 0.24 * _tile_noise(96) + 0.44 * _tile_noise(28) + 0.32 * _tile_noise(10)
    ply_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    ply_albedo[..., 0] = np.clip(74 + ply_h * 12, 54, 96)
    ply_albedo[..., 1] = np.clip(78 + ply_h * 12, 58, 100)
    ply_albedo[..., 2] = np.clip(80 + ply_h * 12, 60, 102)
    ply_nrm = _height_to_normal(ply_h, 1.05)
    ply_orm = np.zeros((n, n, 3), dtype=np.uint8)
    ply_orm[..., 0] = 255
    ply_orm[..., 1] = np.clip(220 + ply_h * 14, 192, 244)
    ply_orm[..., 2] = 0

    # 4. Authentic A-14 Medium-Dark Steel-Grey Canopy Framing & Coaming (NOT pitch-black!)
    frame_h = 0.22 * _tile_noise(96) + 0.42 * _tile_noise(24)
    frame_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    frame_albedo[..., 0] = np.clip(80 + frame_h * 14, 58, 104)
    frame_albedo[..., 1] = np.clip(90 + frame_h * 14, 68, 114)
    frame_albedo[..., 2] = np.clip(96 + frame_h * 14, 74, 120)
    frame_nrm = _height_to_normal(frame_h, 1.20)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(142 + frame_h * 22, 108, 184)
    frame_orm[..., 2] = 44

    # 5. Weathered painted birch wooden floorboards (neutral grey-wood planks with subtle seam lines)
    plank_x = np.linspace(0, 6.0, n, endpoint=False, dtype=np.float32)[None, :]
    plank_seam = np.exp(-((np.abs(plank_x - np.rint(plank_x)) / 0.03) ** 2))
    fl_h = 0.32 * _tile_noise(96) + 0.36 * _tile_noise(28) - 0.55 * plank_seam
    fl_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    fl_albedo[..., 0] = np.clip(78 + fl_h * 16 - plank_seam * 22, 40, 104)
    fl_albedo[..., 1] = np.clip(84 + fl_h * 16 - plank_seam * 22, 44, 110)
    fl_albedo[..., 2] = np.clip(86 + fl_h * 16 - plank_seam * 22, 46, 112)
    fl_nrm = _height_to_normal(fl_h, 1.8)
    fl_orm = np.zeros((n, n, 3), dtype=np.uint8)
    fl_orm[..., 0] = 255
    fl_orm[..., 1] = np.clip(208 + fl_h * 18, 174, 240)
    fl_orm[..., 2] = 10

    # 6. Ribbed Matte Black Rubber
    yy = np.linspace(0, math.tau * 32.0, n, endpoint=False, dtype=np.float32)[:, None]
    rubber_h = np.sin(yy) * np.ones((1, n), dtype=np.float32) * 0.40 + 0.28 * _tile_noise(140)
    rubber_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    rubber_albedo[..., 0] = np.clip(26 + rubber_h * 12, 14, 44)
    rubber_albedo[..., 1] = np.clip(28 + rubber_h * 12, 15, 46)
    rubber_albedo[..., 2] = np.clip(29 + rubber_h * 12, 15, 48)
    rubber_nrm = _height_to_normal(rubber_h, 2.4)
    rubber_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rubber_orm[..., 0] = 255
    rubber_orm[..., 1] = np.clip(214 + rubber_h * 18, 180, 242)
    rubber_orm[..., 2] = 4

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_albedo, crinkle_nrm, crinkle_orm),
        ("a14", a14_albedo, a14_nrm, a14_orm),
        ("plywood", ply_albedo, ply_nrm, ply_orm),
        ("frame", frame_albedo, frame_nrm, frame_orm),
        ("floor", fl_albedo, fl_nrm, fl_orm),
        ("rubber", rubber_albedo, rubber_nrm, rubber_orm),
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
# Exterior LOD0 BVH Extraction
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import la5fn_lod0.glb once to extract fuselage and canopy BVHs."""
    reset_scene()
    res = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in res:
        raise RuntimeError(f"Could not import {exterior_path}: {res}")

    required = ("Canopy", "CanopyHoodGlass", "RearCanopyGlass", "FuselageFront", "FuselageCenter", "FuselageRear")
    for name in required:
        if bpy.data.objects.get(name) is None:
            raise RuntimeError(f"Missing {name} in {exterior_path}")

    def _bvh(names: tuple[str, ...]) -> BVHTree:
        verts: list[Vector] = []
        tris: list[tuple[int, int, int]] = []
        for nm in names:
            obj = bpy.data.objects[nm]
            obj.data.calc_loop_triangles()
            off = len(verts)
            mw = obj.matrix_world
            verts.extend(mw @ v.co for v in obj.data.vertices)
            tris.extend((t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off)
                        for t in obj.data.loop_triangles)
        return BVHTree.FromPolygons(verts, tris, all_triangles=True)

    fuse_bvh = _bvh(("FuselageFront", "FuselageCenter", "FuselageRear"))
    canopy_bvh = _bvh(("Canopy", "CanopyHoodGlass", "RearCanopyGlass"))
    reset_scene()
    return {"fuselage_bvh": fuse_bvh, "canopy_bvh": canopy_bvh}


def fuselage_outer_x(y: float, z: float, fuse_bvh: BVHTree) -> float:
    hit_p, _, _, _ = fuse_bvh.ray_cast(Vector((1.2, y, z)), Vector((-1.0, 0.0, 0.0)), 1.4)
    hit_m, _, _, _ = fuse_bvh.ray_cast(Vector((-1.2, y, z)), Vector((1.0, 0.0, 0.0)), 1.4)
    xs = []
    if hit_p is not None:
        xs.append(abs(hit_p.x))
    if hit_m is not None:
        xs.append(abs(hit_m.x))
    if xs:
        return min(xs)
    return 0.42


# ---------------------------------------------------------------------------
# Hero Cockpit Builder Harness
# ---------------------------------------------------------------------------


class La5fnShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]) -> None:
        self.group = new_collection("CockpitInteriorHero")
        self.slots = ATLAS_SLOTS
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], str | None]] = []
        self.cards = CardRegistry()
        self.atlas_objects: set[bpy.types.Object] = set()

        def _pbr(name: str, key: str, uv_scale: float = 4.0) -> bpy.types.Material:
            alb, nrm, orm = surface_maps[key]
            m = image_material(name, alb, normal_path=nrm, orm_path=orm, roughness=1.0, metallic=1.0, uv_scale=uv_scale)
            return m

        self.mat: dict[str, bpy.types.Material] = {
            "panel": _pbr("La5PanelCrinkle", "crinkle", 5.0),
            "panel_face": _pbr("La5CockpitPanelFace", "crinkle", 5.0),
            "paint": _pbr("La5PaintA14", "a14", 3.6),
            "plywood": _pbr("La5PlywoodA14", "plywood", 3.2),
            "floor": _pbr("La5FloorAntiSlip", "floor", 4.0),
            "frame": _pbr("La5FrameDark", "frame", 4.0),
            "canopy": _pbr("La5CockpitFrame", "frame", 4.0),
            "rubber": _pbr("La5Rubber", "rubber", 6.0),
            "black": material("La5Black", (.025, .027, .029), .48, .12),
            "steel": material("La5Steel", (.28, .30, .32), .36, .84),
            "alloy": material("La5Alloy", (.58, .60, .62), .30, .86),
            "zinc": material("La5Zinc", (.44, .46, .48), .40, .78),
            "brass": material("La5Brass", (.44, .29, .09), .34, .84),
            "copper": material("La5Copper", (.46, .20, .095), .38, .80),
            "red": material("La5Red", (.48, .035, .020), .38, .06),
            "yellow": material("La5Yellow", (.74, .46, .030), .42, .04),
            "blue": material("La5BlueKnob", (.12, .24, .38), .38, .08),
            "green": material("La5Green", (.05, .34, .12), .40, .04),
            "sight_body": material("La5SightOlive", (.12, .135, .095), .48, .28),
            "armour_edge": material("La5ArmourEdge", (.08, .32, .26), .12, .0, alpha=.46, double_sided=True),
            "leather": material("La5Leather", (.052, .034, .024), .72, .0),
            "sill_leather": material("La5SillLeather", (.040, .034, .028), .74, .0),
            "cord": material("La5CordWrap", (.060, .038, .022), .86, .0),
            "webbing": material("La5Webbing", (.34, .28, .16), .88, .0, double_sided=True),
            "bakelite": material("La5Bakelite", (.11, .052, .032), .34, .02),
            "ink": material("La5Needle", (.86, .88, .72), .50, .04),
            "glass": material("CockpitGlass", (.55, .72, .67), .16, alpha=.10, double_sided=True),
            "dial": image_material("La5DialAtlas", atlas_path, roughness=.66, metallic=.04),
        }
        for key, mat in self.mat.items():
            if key in {"glass", "armour_edge", "dial"}:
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
            kind = ("needle" if name.startswith("Needle")
                    else "rotor" if name in {"DirectionCard", "CompassCard"} else "card")
        self.cards.add(obj, facing, kind)
        return obj

    def placard_uv_map(self, slot_key: str):
        spec = LA5_PLACARDS.get(slot_key)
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

    def box(self, name: str, xyz, size, mat_key: str, edge: float = .0022, rotation=(0, 0, 0), smooth: bool = False):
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

    def strip(self, name: str, a, b, width: float, depth: float, mat_key: str):
        a_v, b_v = Vector(a), Vector(b)
        obj = self.box(name, (a_v + b_v) / 2, (width, (b_v - a_v).length, depth), mat_key, min(width, depth) * .22)
        obj.rotation_mode = "QUATERNION"
        obj.rotation_quaternion = (b_v - a_v).to_track_quat("Y", "Z")
        return obj

    def mitred_bar(self, name: str, points, section, inward_fn, mat_key: str,
                   closed: bool = False, outward_from: Vector | None = None):
        pts = [Vector(p) for p in points]
        n_pts, n_sec = len(pts), len(section)
        segs = []
        for i in range(n_pts if closed else n_pts - 1):
            a, b = pts[i], pts[(i + 1) % n_pts]
            d = (b - a).normalized()
            n = Vector(inward_fn(d))
            n = (n - d * n.dot(d)).normalized()
            w = d.cross(n)
            if outward_from is not None and w.dot((a + b) * 0.5 - outward_from) < 0.0:
                w = -w
            segs.append((d, n, w))
        verts = []
        for i, p in enumerate(pts):
            near = (segs[i - 1], segs[i]) if closed else (segs[max(0, i - 1)], segs[min(i, n_pts - 2)])
            mitre = (near[0][0] + near[1][0]).normalized()
            for u, v in section:
                corner = Vector()
                for d, n, w in near:
                    q = w * u + n * v
                    denom = d.dot(mitre)
                    corner += p + q - d * (q.dot(mitre) / (denom if abs(denom) > 1e-5 else 1.0))
                verts.append(tuple(corner * 0.5))
        faces = [
            (i * n_sec + j, i * n_sec + (j + 1) % n_sec,
             ((i + 1) % n_pts) * n_sec + (j + 1) % n_sec, ((i + 1) % n_pts) * n_sec + j)
            for i in range(len(segs)) for j in range(n_sec)
        ]
        if not closed:
            faces.append(tuple(range(n_sec - 1, -1, -1)))
            faces.append(tuple((n_pts - 1) * n_sec + j for j in range(n_sec)))
        return self.mesh(name, verts, faces, mat_key, smooth=True, split_deg=28.0)

    def screw(self, p, r: float = .0028, axis=(0, -1, 0), mat_key: str = "zinc"):
        self.disk("Screw head", p, r, .0020, mat_key, 8, axis)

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
        self.box(f"{key} backing", (x, y + .0022, z), (w + .004, .0032, h + .004), "steel", .0008,
                 rotation=(math.radians(tilt_deg), 0, 0))
        ct, st = math.cos(math.radians(tilt_deg)), math.sin(math.radians(tilt_deg))
        hw, hh = w * 0.5, h * 0.5
        pts = [
            (x - hw, y + hh * st, z - hh * ct),
            (x + hw, y + hh * st, z - hh * ct),
            (x + hw, y - hh * st, z + hh * ct),
            (x - hw, y - hh * st, z + hh * ct),
        ]
        return self.badge(f"{key} label", pts, key=key)

    def placard_side(self, key: str, x: float, y: float, z: float, len_y: float, h_z: float, normal_x: float = 1.0):
        nx = 1.0 if normal_x >= 0 else -1.0
        self.box(f"{key} plate", (x - nx * .0022, y, z), (.0034, len_y + .004, h_z + .004), "steel", .0008)
        hy, hz = len_y * 0.5, h_z * 0.5
        if nx > 0:
            pts = [(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
        else:
            pts = [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)]
        return self.badge(f"{key} label", pts, key=key)

    def pane(self, name: str, corners):
        obj = self.card(name, corners, [tuple(range(len(corners)))], "glass", facing="any", kind="pane")
        uv = obj.data.uv_layers.new(name="UVMap").data
        if len(corners) == 4:
            corner_uvs = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
        else:
            xs, zs = [p[0] for p in corners], [p[2] for p in corners]
            corner_uvs = [((x - min(xs)) / max(1e-5, max(xs) - min(xs)),
                           (z - min(zs)) / max(1e-5, max(zs) - min(zs)))
                          for x, z in zip(xs, zs)]
        for loop in obj.data.loops:
            uv[loop.index].uv = corner_uvs[loop.vertex_index]
        self.live.append(obj)
        return obj

    def face(self, name: str, xyz, r: float, tile: str | None = None):
        verts = self.circle(r)
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "panel")
        obj.location = xyz
        uv = obj.data.uv_layers.new(name="UVMap").data
        for loop in obj.data.loops:
            vx, _, vz = verts[loop.vertex_index]
            u, v = .5 + .5 * vx / r, .5 + .5 * vz / r
            uv[loop.index].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def needle(self, name: str, xyz, r: float, width: float = .0015):
        outline = [(-width, -.22 * r), (width, -.22 * r), (width, .54 * r),
                   (0, .92 * r), (-width, .54 * r)]
        obj = self.card(name, [(x, 0, z) for x, z in outline], [tuple(range(len(outline)))], "ink")
        obj.location = xyz
        self.live.append(obj)
        return obj

    def knob_sculpted(self, name: str, cx: float, cy: float, cz: float, rx: float, ry: float, rz: float, mat_key: str):
        n_u, n_v = 16, 9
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
                   bezel_mat: str = "black"):
        profile = [
            (1.12, .004), (1.12, -.005), (1.08, -.0095), (1.03, -.0125),
            (.98, -.0135), (.92, -.0095), (.88, -.003),
        ]
        n = 30
        verts = [(x + vx, yy, z + vz) for rr, off in profile for vx, yy, vz in self.circle(rr * r, y + off, n)]
        obj = self.mesh(
            f"{name} bezel",
            verts,
            [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
             for i in range(len(profile) - 1) for j in range(n)],
            bezel_mat,
            True,
        )
        obj.data.materials.append(self.mat["steel"])
        for poly in list(obj.data.polygons)[2 * n:3 * n]:
            poly.material_index = 1
        self.face(f"{name} dial", (x, y - .004, z), .94 * r, name)
        self.covers.append(self.face(f"{name} glass", (x, y - .0142, z), .89 * r))
        for dx in (-.79, .79):
            for dz in (-.78, .78):
                self.screw((x + dx * r, y - .004, z + dz * r), .0019)
        if action == "horizon":
            self.live.append(self.face("HorizonBall", (x, y - .008, z), .77 * r))
        elif action == "card":
            self.live.append(self.face("DirectionCard", (x, y - .008, z), .78 * r, "Compass"))
            self.box("Lubber index", (x, y - .0112, z + r * .68), (.0020, .003, .009), "ink", .0004)
        elif action:
            self.needle("Needle" + name, (x, y - .010, z), .88 * r)
            self.disk("Pointer boss", (x, y - .0118, z), .0032, .0022, "black", 14)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "La5DialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object) -> None:
        data = obj.data
        uv2 = data.uv_layers.get("ContactAO")
        if uv2 is None:
            return
        dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == "La5DialAtlas"), -1)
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

    def export(self, output: Path) -> None:
        self.audit_cards()
        for obj in self.covers:
            obj.data.materials[0] = self.mat["glass"]
        self.live.append(join_cockpit_meshes("GaugeGlazing", self.covers, self.group))
        for obj in list(self.group.objects):
            bpy.context.view_layer.objects.active = obj
            for mod in list(obj.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
            if obj not in self.live:
                self._assign_cubic_uvs(obj)

        animated_nodes: dict[str, bpy.types.Object] = {}
        animated_pivots: dict[str, Vector] = {}
        for node_name, parts, pivot, parent_name in self.animated_specs:
            pivot_vec = Vector(pivot)
            joined = join_cockpit_meshes(node_name, parts, self.group)
            joined.data.name = node_name
            bpy.context.view_layer.objects.active = joined
            for mod in list(joined.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
            mw = joined.matrix_world.copy()
            for v in joined.data.vertices:
                v.co = (mw @ v.co) - pivot_vec
            joined.matrix_world.identity()
            if parent_name is not None:
                joined.parent = animated_nodes[parent_name]
                joined.location = pivot_vec - animated_pivots[parent_name]
            else:
                joined.location = pivot_vec
            self._assign_cubic_uvs(joined)
            animated_nodes[node_name] = joined
            animated_pivots[node_name] = pivot_vec
            self.live.append(joined)

        structure = join_cockpit_meshes(
            "CockpitStructure",
            [o for o in self.group.objects if o not in self.live],
            self.group,
        )
        bpy.context.view_layer.objects.active = structure
        for mod in list(structure.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)
        bpy.context.view_layer.update()

        ao_targets = [structure, *animated_nodes.values()]
        bvh_verts, bvh_tris = [], []
        vert_offset = 0
        for ao_obj in ao_targets:
            ao_data = ao_obj.data
            ao_data.calc_loop_triangles()
            mw = ao_obj.matrix_world
            bvh_verts.extend(mw @ v.co for v in ao_data.vertices)
            bvh_tris.extend(tuple(idx + vert_offset for idx in t.vertices) for t in ao_data.loop_triangles)
            vert_offset += len(ao_data.vertices)
        combined_bvh = BVHTree.FromPolygons(bvh_verts, bvh_tris, all_triangles=True)
        for ao_obj in ao_targets:
            bake_contact_ao(ao_obj, combined_bvh)
            self._bake_vertex_ao(ao_obj)

        triangles = 0
        surfaces = 0
        for obj in self.group.objects:
            obj.data.calc_loop_triangles()
            triangles += len(obj.data.loop_triangles)
            surfaces += len(obj.data.materials)
        print(f"[la5fn-cockpit] {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Lavochkin La-5FN Tub, Delta-Drevesina Stringers, Seat, Armour, Stick, Pedals
# ---------------------------------------------------------------------------

# Main instrument panel contour at y = -0.625 (top strictly <= 0.665 -> well below eye 0.785!)
PANEL_XZ = [
    (-.305, .285), (.305, .285), (.328, .385), (.312, .500),
    (.265, .585), (.188, .640), (.110, .662), (-.110, .662),
    (-.188, .640), (-.265, .585), (-.312, .500), (-.328, .385),
]
PANEL_Y = -0.625
FLOOR_Z = -0.140
SEAT_ARMOUR_Y = -1.440


def build_tub_and_interior(c: La5fnShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]

    # Cockpit tub spans Y in [-1.620, -0.390], staying strictly inside exterior fuselage BVH!
    ys = [-1.620 + i * (-0.390 - (-1.620)) / 32 for i in range(33)]

    def tub_wall_x(y: float, z: float, inset: float = 0.032) -> float:
        ox = fuselage_outer_x(y, max(-0.20, min(0.56, z)), fuse_bvh)
        return min(0.415, max(0.14, ox - inset))

    def tub_ring(y: float) -> list[tuple[float, float, float]]:
        w_can, z_sill, _ = _interp_canopy(y)
        # CKP-07: extend tub wall lip cleanly up to z_sill + 0.005 so zero horizontal slit shows under rail!
        z_top = z_sill + 0.005
        zs = [FLOOR_Z + 0.02, 0.02, 0.16, 0.30, 0.42, z_top]
        sb = [(0.0, y, FLOOR_Z)]
        for z in zs:
            x = tub_wall_x(y, z, inset=0.034 if (y < -1.52 or y > -0.45) else 0.030)
            if z >= z_sill - 0.04:
                x = min(x, w_can - 0.008)
            sb.append((x, y, z))
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        return port + sb

    c.skin("Lavochkin plywood cockpit wall", [tub_ring(y) for y in ys], "plywood", thickness=0.005, smooth=True)

    # Forward engine firewall bulkhead (y=-0.398) & aft fuselage bulkhead (y=-1.615, full-width seal!)
    fwd_ring = tub_ring(-0.398)
    c.plate("Forward engine firewall", [(p[0] * 0.996, p[2]) for p in fwd_ring], -0.402, .016, "paint", .002)
    aft_ring = tub_ring(-1.612)
    c.plate("Aft cockpit bulkhead", [(p[0] * 0.998, p[2]) for p in aft_ring], -1.618, .018, "paint", .002)

    # Cut-down rear deck shelf visible through transparent rear teardrop glazing (sealed tightly at sides!)
    deck_rings = []
    for k in range(13):
        yk = CANOPY_REAR_Y + 0.025 + (CANOPY_SLIDE_REAR_Y + 0.03 - (CANOPY_REAR_Y + 0.025)) * k / 12.0
        wk, sk, _ = _interp_canopy(yk)
        w_use = max(0.08, wk - 0.005)
        deck_rings.append([
            (-w_use, yk, sk - 0.048),
            (-w_use, yk, sk - 0.004),
            (-w_use * 0.55, yk, sk - 0.003),
            (0.0, yk, sk - 0.002),
            (w_use * 0.55, yk, sk - 0.003),
            (w_use, yk, sk - 0.004),
            (w_use, yk, sk - 0.048),
        ])
    c.skin("Cut-down rear deck shelf", deck_rings, "paint", thickness=0.008, smooth=True)
    # Seal forward face of rear deck down behind seat shoulder so zero daylight pinhole shows on port/stbd
    w_rd, s_rd, _ = _interp_canopy(CANOPY_SLIDE_REAR_Y)
    c.box("Rear deck front apron", (0.0, CANOPY_SLIDE_REAR_Y - 0.010, s_rd - 0.085), ((w_rd - 0.010) * 2.0, 0.016, 0.170), "paint", .002)
    w_tip, s_tip, _ = _interp_canopy(CANOPY_REAR_Y + 0.025)
    c.box("Rear deck bulkhead cap", (0.0, CANOPY_REAR_Y + 0.032, s_tip - 0.002), (w_tip * 1.1, 0.014, 0.030), "paint", .002)

    # Weathered painted wooden floorboards extending cleanly to sidewalls (no bright blue flank strips!)
    c.box("Cockpit floor deck", (0.0, -1.005, FLOOR_Z + 0.008), (.610, 1.180, .016), "floor", .003)
    for side in (-1, 1):
        # Twin narrow recessed heel/rudder guide channels (like IL-2 wide & 1944 manual p.5)
        c.box("Floor heel track", (side * .120, -.760, FLOOR_Z + 0.016), (.018, .660, .005), "black", .001)
        c.box("Floor rail trim", (side * .142, -.760, FLOOR_Z + 0.017), (.012, .660, .004), "steel", .001)
        # Delta-drevesina longitudinal stringers & vertical fuselage frames along cockpit walls
        for z_str in (0.06, 0.24, 0.42):
            pts = [(side * (tub_wall_x(y, z_str, inset=0.035) - 0.003), y, z_str) for y in (-1.58, -1.28, -0.96, -0.66, -0.43)]
            c.tube("Fuselage longitudinal stringer", pts, .0095, "paint", 2)
        for y_rib in (-1.45, -1.16, -0.88, -0.64):
            r_pts = [(side * (tub_wall_x(y_rib, z, inset=0.035) - 0.003), y_rib, z) for z in (-0.08, 0.08, 0.24, 0.40, 0.50)]
            c.tube("Fuselage bulkhead frame", r_pts, .0100, "paint", 2)

        # CKP-07: Iconic La-5FN flattened riveted dark leather cockpit sill armrests meeting rear deck cleanly
        pad_rings = []
        for yk in (-1.438, -1.32, -1.18, -1.04, -0.90, -0.78, -0.702):
            wk, sk, _ = _interp_canopy(yk)
            cx_p, cz_p = side * (wk - 0.018), sk - 0.012
            rx_p, rz_p = 0.0155, 0.0105
            ring = []
            for j in range(12):
                a = math.tau * j / 12.0
                ring.append((cx_p + rx_p * math.cos(a), yk, cz_p + rz_p * math.sin(a)))
            pad_rings.append(ring)
        # Build closed oval bolster tube with end caps
        b_verts, b_faces = [], []
        n_s = 12
        for ring in pad_rings:
            b_verts.extend(ring)
        for i in range(len(pad_rings) - 1):
            for j in range(n_s):
                jn = (j + 1) % n_s
                a0, b0 = i * n_s + j, i * n_s + jn
                a1, b1 = (i + 1) * n_s + j, (i + 1) * n_s + jn
                b_faces.append((a0, b0, b1, a1) if side > 0 else (a0, a1, b1, b0))
        b_faces.append(tuple(range(n_s)) if side < 0 else tuple(reversed(range(n_s))))
        off_e = (len(pad_rings) - 1) * n_s
        b_faces.append(tuple(range(off_e, off_e + n_s)) if side > 0 else tuple(reversed(range(off_e, off_e + n_s))))
        c.mesh("Sill leather armrest", b_verts, b_faces, "sill_leather", smooth=True)
        for y_riv in (-1.40, -1.28, -1.16, -1.04, -0.92, -0.80, -0.72):
            wk, sk, _ = _interp_canopy(y_riv)
            c.disk("Sill armrest rivet", (side * (wk - 0.012), y_riv, sk - 0.002), .0030, .003, "alloy", 8, (0, 0, 1))

        # Forward windscreen-corner sill gusset strictly along outer sill rim (y>=-0.620 behind panel face
        # at front, hugging outer sill wall |x|>=w-0.010 so CHT dial at x=+0.278 is 100% unobstructed!)
        w_p, s_p, _ = _interp_canopy(-0.618)
        w_b, s_b, _ = _interp_canopy(CANOPY_BOW_Y)
        cheek_rings = [
            [(side * (w_p - 0.014), -0.616, s_p - 0.032), (side * (w_p - 0.004), -0.616, s_p + 0.008)],
            [(side * (w_b - 0.012), CANOPY_BOW_Y - 0.004, s_b - 0.032), (side * (w_b - 0.004), CANOPY_BOW_Y - 0.004, s_b + 0.008)],
        ]
        c.skin("Forward sill cheek closure", cheek_rings if side > 0 else [list(reversed(r)) for r in cheek_rings], "frame", thickness=0.005, smooth=False)

    # Clean A-14 steel-grey arched instrument coaming from panel carrier rear (Y=-0.620) forward to windscreen foot
    coam_rings = []
    y_coam_end = ARMOUR_Y_BOT - 0.008
    for k in range(11):
        t_c = k / 10.0
        yk = -0.620 + (y_coam_end - (-0.620)) * t_c
        wk, sk, _ = _interp_canopy(yk)
        z_mid = 0.663 - 0.014 * t_c
        w_in = max(0.11, wk - 0.003)
        coam_rings.append([
            (-w_in, yk, sk - 0.032),
            (-w_in, yk, sk + 0.002),
            (-w_in * 0.68, yk, max(sk, z_mid - 0.010)),
            (0.0, yk, z_mid),
            (w_in * 0.68, yk, max(sk, z_mid - 0.010)),
            (w_in, yk, sk + 0.002),
            (w_in, yk, sk - 0.032),
        ])
    c.skin("Anti-glare instrument coaming", coam_rings, "frame", thickness=0.007, smooth=True)

    # CKP-11: Authentic Soviet horizontal cross-bar & perforated rounded aluminum rudder pedals with leather straps
    c.rod("Rudder cross linkage upper", (-.240, -.495, .048), (.240, -.495, .048), .010, "paint", 14)
    c.rod("Rudder cross linkage lower", (-.240, -.495, -.005), (.240, -.495, -.005), .009, "paint", 14)
    c.disk("Rudder center pivot hub", (0.0, -.495, FLOOR_Z + .026), .038, .042, "paint", 18, (0, 0, 1))
    c.rod("Rudder center post", (0.0, -.495, FLOOR_Z + .008), (0.0, -.495, .055), .013, "paint", 14)
    for side in (-1, 1):
        px = side * 0.165
        ped_parts = [
            c.rod("Rudder arm", (side * .018, -.495, -.005), (px, -.515, -.045), .011, "paint", 12),
            c.rod("Rudder upper link", (side * .018, -.495, .048), (px, -.512, .012), .008, "steel", 10),
            c.box("Rudder pedal plate", (px, -.528, -.042), (.106, .014, .062), "alloy", .005, smooth=True),
            c.box("Rudder pedal heel lip", (px, -.536, -.068), (.106, .018, .010), "alloy", .003),
            # Curved brown leather toe strap around Soviet rudder pedal (IL-2 right console & 1944 manual p.5)
            c.tube("Rudder toe strap", [
                (px - .048, -.528, -.035), (px - .042, -.572, -.026),
                (px, -.582, -.022),
                (px + .042, -.572, -.026), (px + .048, -.528, -.035),
            ], .0065, "leather", 4),
            c.rod("Rudder push rod", (px, -.515, -.020), (px, -.400, -.020), .008, "steel", 10),
        ]
        for k in range(4):
            ped_parts.append(c.disk("Tread serration", (px - .033 + k * .022, -.536, -.042), .0055, .004, "black", 8))
        c.animated_specs.append(("RudderPedalLeft" if side < 0 else "RudderPedalRight", ped_parts, (px, -.510, .020), None))

    # 8.5 mm Steel Seat Back Armour, Pressed VVS Bucket Seat, Headrest & Naturally Draped 4-Point Harness
    armour_xz = [(-.215, .080), (.215, .080), (.220, .545), (.160, .650), (-.160, .650), (-.220, .545)]
    c.plate("Seat steel armour", armour_xz, SEAT_ARMOUR_Y, .012, "paint", .003)
    for side in (-1, 1):
        c.rod("Armour brace", (side * .185, SEAT_ARMOUR_Y - .006, .480), (side * .195, -1.615, .480), .011, "steel", 12)
        c.rod("Seat vertical guide", (side * .175, SEAT_ARMOUR_Y + .026, FLOOR_Z + .016), (side * .175, SEAT_ARMOUR_Y + .026, .510), .010, "steel", 12)
        c.box("Seat rail foot", (side * .175, SEAT_ARMOUR_Y + .050, FLOOR_Z + .026), (.038, .084, .036), "paint", .004)
    c.box("Seat pan", (0.0, -1.225, .072), (.384, .340, .044), "paint", .016)
    c.box("Seat cushion", (0.0, -1.220, .106), (.334, .282, .038), "leather", .014, smooth=True)
    c.box("Seat back", (0.0, -1.385, .305), (.356, .040, .410), "paint", .016, (.10, 0, 0))
    # Contoured dark leather headrest bolster integrated cleanly onto top of seat armour (sim_il2 rear view)
    c.box("Leather headrest pad", (0.0, -1.425, .615), (.235, .040, .082), "sill_leather", .018, smooth=True)
    for side in (-1, 1):
        c.box("Seat side cheek", (side * .178, -1.225, .132), (.028, .300, .088), "paint", .012)
        # CKP-14: Drape shoulder harness strictly flush (<=3 mm) along tilted Seat back & Seat cushion!
        def _sb_y(z_val: float) -> float:
            return -1.364 - (z_val - 0.305) * math.sin(0.10) + 0.002

        web = [
            (side * .078, SEAT_ARMOUR_Y + .004, .500),
            (side * .080, -1.412, .513),
            (side * .084, _sb_y(.490), .490),
            (side * .088, _sb_y(.390), .390),
            (side * .090, _sb_y(.290), .290),
            (side * .090, _sb_y(.190), .190),
            (side * .082, -1.335, .130),
            (side * .054, -1.245, .127),
            (side * .016, -1.160, .127),
        ]
        c.skin("VVS shoulder harness", [[(x - .017, y, z), (x, y + .001, z + .002), (x + .017, y, z)]
                                        for x, y, z in web], "webbing", .003)
        bx, by, bz = web[-3]
        c.box("Harness buckle", (bx, by, bz + .003), (.038, .014, .008), "steel", .002)
    c.disk("Harness centre clasp", (0.0, -1.160, .132), .022, .014, "steel", 18, (0, 0, 1))

    # CKP-06: Animated Iconic Lavochkin Cord-Wrapped Ring-Loop Spade Grip (`ControlColumn`)
    fork_parts = [
        c.box("Control column floor base", (0.0, -.890, FLOOR_Z + .022), (.132, .132, .028), "paint", .004),
        c.box("Column fork L", (-.028, -.890, FLOOR_Z + .042), (.016, .044, .048), "steel", .003),
        c.box("Column fork R", (.028, -.890, FLOOR_Z + .042), (.016, .044, .048), "steel", .003),
        c.rod("Column pivot pin", (-.044, -.890, FLOOR_Z + .044), (.044, -.890, FLOOR_Z + .044), .009, "steel", 14),
    ]
    join_meshes("Control column base", fork_parts, c.group)

    # Analytical closed toroidal oval spade-grip ring (ZERO twist/pinch seam, subtle cord-wrap ribs!)
    n_ring, n_sec = 36, 14
    rx_l, rz_l, base_r = 0.043, 0.064, 0.0096
    sp_verts, sp_faces = [], []
    tilt_y = -0.014 / (2.0 * rz_l)
    for i in range(n_ring):
        th = -math.pi * 0.5 + math.tau * i / n_ring
        cx = rx_l * math.cos(th)
        cz = 0.376 + rz_l * math.sin(th)
        cy = -0.865 + (cz - 0.312) * tilt_y
        # Analytical tangent & outward radial normal in the loop plane (zero Frenet flip!)
        tx = -rx_l * math.sin(th)
        tz = rz_l * math.cos(th)
        ty = tz * tilt_y
        t_vec = Vector((tx, ty, tz)).normalized()
        plane_n = Vector((0.0, 1.0, -tilt_y)).normalized()
        out_n = t_vec.cross(plane_n).normalized()
        # Subtle cord-wrap rib modulation along the gripping flanks (not buried in top/bottom hubs)
        rib = 1.0 + (0.045 * math.sin(i * math.pi) if abs(math.cos(th)) > 0.25 else 0.0)
        r_loc = base_r * rib
        ctr = Vector((cx, cy, cz))
        for j in range(n_sec):
            phi = math.tau * j / n_sec
            pt = ctr + (out_n * math.cos(phi) + plane_n * math.sin(phi)) * r_loc
            sp_verts.append((pt.x, pt.y, pt.z))
    for i in range(n_ring):
        in_ = (i + 1) % n_ring
        for j in range(n_sec):
            jn = (j + 1) % n_sec
            sp_faces.append((i * n_sec + j, in_ * n_sec + j, in_ * n_sec + jn, i * n_sec + jn))

    col_parts = [
        c.tube("Control column shaft", [
            (0.0, -.890, FLOOR_Z + .044), (0.0, -.885, .040), (0.0, -.872, .185), (0.0, -.864, .282),
        ], .0155, "paint", 4),
        c.box("Stick lower grip housing", (0.0, -.865, .298), (.034, .034, .046), "paint", .005),
        c.mesh("Soviet loop spade grip", sp_verts, sp_faces, "cord", smooth=True),
        # Upper metallic firing-button hub on top of ring loop
        c.disk("Stick trigger hub", (0.0, -.879, .440), .016, .022, "alloy", 16, (0, 1, 0)),
        c.disk("ShVAK cannon button", (0.0, -.892, .442), .0075, .010, "black", 14),
        c.disk("ShVAK safety ring", (0.0, -.888, .442), .0105, .004, "steel", 14),
        # Front vertical pneumatic brake lever rising inside the loop
        c.rod("Pneumatic brake stem", (0.0, -.850, .312), (0.0, -.846, .392), .0045, "steel", 10),
        c.box("Pneumatic brake paddle", (0.0, -.846, .394), (.018, .010, .028), "steel", .002),
        c.tube("Column pneumatic pipe", [
            (.014, -.864, .300), (.020, -.876, .180), (.020, -.882, .020), (.018, -.886, FLOOR_Z + .055),
        ], .0026, "copper", 3),
        c.tube("Column trigger cable", [
            (-.014, -.866, .300), (-.022, -.878, .175), (-.022, -.884, .020), (-.018, -.886, FLOOR_Z + .055),
        ], .0038, "rubber", 3),
    ]
    c.animated_specs.append(("ControlColumn", col_parts, (0.0, -.890, FLOOR_Z + .044), None))


# ---------------------------------------------------------------------------
# Lavochkin La-5FN Teardrop Canopy, 55 mm Front & Rear Armoured Glass
# ---------------------------------------------------------------------------


def build_canopy(c: La5fnShowcaseCockpit, ext: dict) -> None:
    canopy_bvh = ext["canopy_bvh"]

    def arch_ring(y: float, n: int = 33, inset: float = 0.005) -> list[Vector]:
        return [Vector(p) for p in canopy_ring(y, count=n, inflate=-inset)]

    def glass_inward(d: Vector) -> Vector:
        return Vector((-d.z, 0.0, d.x)).normalized()

    # 1. Flat 55 mm Integral Armoured Windscreen (`ArmourPane`) + thick green laminated `ArmourEdge`
    t_bot, t_top = 0.03, 0.91
    y_bot = ARMOUR_Y_BOT + (ARMOUR_Y_TOP - ARMOUR_Y_BOT) * t_bot
    z_bot = ARMOUR_Z_BOT + (ARMOUR_Z_TOP - ARMOUR_Z_BOT) * t_bot
    y_top = ARMOUR_Y_BOT + (ARMOUR_Y_TOP - ARMOUR_Y_BOT) * t_top
    z_top = ARMOUR_Z_BOT + (ARMOUR_Z_TOP - ARMOUR_Z_BOT) * t_top
    hw_bot = ARMOUR_HW_BOT - 0.010
    hw_top = ARMOUR_HW_TOP - 0.010

    raw_armour = [
        Vector((-hw_bot, y_bot, z_bot)),
        Vector((hw_bot, y_bot, z_bot)),
        Vector((hw_top, y_top, z_top)),
        Vector((-hw_top, y_top, z_top)),
    ]
    pane_n = (raw_armour[1] - raw_armour[0]).cross(raw_armour[2] - raw_armour[0]).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n
    armour_pts = [p + pane_n * 0.004 for p in raw_armour]
    c.pane("ArmourPane", [tuple(p) for p in armour_pts])

    # Thick 55 mm green-tinted laminated armor glass surround bevel (`ArmourEdge`, FighterCockpit.cs:309)
    a_ctr = sum(armour_pts, Vector()) / len(armour_pts)
    ae_front = [p + (a_ctr - p).normalized() * 0.005 for p in armour_pts]
    ae_back = [p + pane_n * 0.036 + (a_ctr - p).normalized() * 0.010 for p in armour_pts]
    ae_verts = [tuple(p) for p in ae_front] + [tuple(p) for p in ae_back]
    ae_faces = [(i, (i + 1) % 4, 4 + (i + 1) % 4, 4 + i) for i in range(4)]
    c.live.append(c.mesh("ArmourEdge", ae_verts, ae_faces, "armour_edge", smooth=False))

    # 2. Fixed Curved Side Quarter Panes (`QuarterPanes`) joining ArmourPane side edges to main bow!
    bow_fwd = arch_ring(CANOPY_BOW_Y, n=33, inset=0.005)
    ctr_ref = Vector((0.0, -0.58, 0.56))
    q_parts = []
    for side in (-1.0, 1.0):
        q_rings = []
        n_v = 11
        for k in range(n_v):
            t = k / (n_v - 1)
            p0 = armour_pts[1] if side > 0 else armour_pts[0]
            p1 = armour_pts[2] if side > 0 else armour_pts[3]
            p_front = p0.lerp(p1, t)
            idx_b = int(round(t * 0.875 * 16))
            p_aft = bow_fwd[idx_b] if side > 0 else bow_fwd[32 - idx_b]
            p_guess = p_front.lerp(p_aft, 0.50)
            p_guess.x *= 1.12
            loc, _, _, _ = canopy_bvh.find_nearest(p_guess)
            if loc is not None:
                in_dir = (ctr_ref - loc).normalized()
                p_mid = loc + in_dir * 0.004
            else:
                p_mid = p_front.lerp(p_aft, 0.50)
            q_rings.append([tuple(p_front), tuple(p_mid), tuple(p_aft)] if side > 0 else [tuple(p_aft), tuple(p_mid), tuple(p_front)])
        q_parts.append(c.skin(f"Windscreen quarter glazing {side:+.0f}", q_rings, "glass", smooth=True))
    c.live.append(join_meshes("QuarterPanes", q_parts, c.group))

    # 3. Blown Teardrop Sliding Hood & Fixed Rear Glazing (`HoodPane`)
    hood_ys = [
        CANOPY_BOW_Y, -0.760, -0.980, -1.160, -1.300, CANOPY_SLIDE_REAR_Y,
        -1.630, CANOPY_MID_ARCH_Y, -1.950, -2.000, -2.050, -2.100, -2.150, -2.200, CANOPY_REAR_Y + 0.015,
    ]
    hood_rings = [[tuple(p) for p in arch_ring(y, n=33, inset=0.005)] for y in hood_ys]
    c.live.append(c.skin("HoodPane", hood_rings, "glass", smooth=True))

    # 4. CKP-10: Iconic La-5FN Arched-Top 55 mm Rear Armoured Headrest Glass (`RearArmourPane`)!
    rear_armour_pts = [
        Vector((-0.175, -1.458, 0.648)),
        Vector((0.175, -1.458, 0.648)),
        Vector((0.165, -1.468, 0.745)),
        Vector((0.118, -1.484, 0.835)),
        Vector((0.055, -1.492, 0.870)),
        Vector((-0.055, -1.492, 0.870)),
        Vector((-0.118, -1.484, 0.835)),
        Vector((-0.165, -1.468, 0.745)),
    ]
    c.pane("RearArmourPane", [tuple(p) for p in reversed(rear_armour_pts)])
    # Thick green-tinted 55 mm laminated armor edge visible through rear glass (sim_il2 rear view)
    ra_n = Vector((0.0, 0.99, -0.14)).normalized()
    ra_ctr = sum(rear_armour_pts, Vector()) / len(rear_armour_pts)
    n_ra = len(rear_armour_pts)
    ra_front = [p + (ra_ctr - p).normalized() * 0.006 for p in rear_armour_pts]
    ra_back = [p - ra_n * 0.048 + (ra_ctr - p).normalized() * 0.010 for p in rear_armour_pts]
    ra_edge_v = [tuple(p) for p in ra_front] + [tuple(p) for p in ra_back]
    ra_edge_f = [(i, (i + 1) % n_ra, n_ra + (i + 1) % n_ra, n_ra + i) for i in range(n_ra)]
    ra_edge_mesh = c.mesh("Rear armour laminated edge", ra_edge_v, ra_edge_f, "armour_edge", smooth=False)
    # Central vertical laminated seam seated cleanly inside Rear armour frame thickness
    ra_seam_mesh = c.strip("Rear armour center seam", (0.0, -1.468, 0.652), (0.0, -1.500, 0.866), 0.004, 0.016, "armour_edge")
    join_meshes("Rear armour laminated edge", [ra_edge_mesh, ra_seam_mesh], c.group)

    # 5. Mitred Canopy Framing Bows, Side Rails & Armoured Glass Surrounds (authentic A-14 steel-grey!)
    def tee(flange: float, web: float, depth: float) -> list[tuple[float, float]]:
        f, w = flange * 0.5, web * 0.5
        return [
            (-f, 0.0005), (f, 0.0005), (f, 0.0028), (w + 0.0018, 0.0038),
            (w, depth - 0.0014), (w - 0.0014, depth), (-w + 0.0014, depth), (-w, depth - 0.0014),
            (-w - 0.0018, 0.0038), (-f, 0.0028),
        ]

    main_sec = tee(0.024, 0.010, 0.013)
    rear_sec = tee(0.022, 0.009, 0.011)
    rail_sec = tee(0.022, 0.010, 0.012)
    screen_sec = [
        (-0.013, 0.0005), (0.013, 0.0005), (0.013, 0.015), (0.010, 0.018),
        (-0.007, 0.018), (-0.009, 0.015), (-0.009, 0.0055), (-0.013, 0.0040),
    ]

    shadows = []

    def add_shadow(name: str, pts, r: float) -> None:
        shadows.append(c.tube(name, [tuple(p) for p in pts], r, "canopy", 2))

    # Front windscreen main arch, sliding hood rear bow, and aft rear-canopy bow
    for bname, y_bow, sec in (
        ("Hood bow main", CANOPY_BOW_Y, main_sec),
        ("Hood bow rear", CANOPY_SLIDE_REAR_Y, main_sec),
        ("Rear canopy bow", CANOPY_MID_ARCH_Y, rear_sec),
    ):
        pts = arch_ring(y_bow, n=33, inset=0.005)
        c.mitred_bar(bname, pts, sec, glass_inward, "canopy")
        add_shadow(f"{bname} shadow", pts, 0.0055)
        # Authentic Soviet perforated lightening-hole details along inner bow flange (IL-2 4K windscreen/rear)
        if bname in ("Hood bow main", "Hood bow rear"):
            for k in range(3, 30, 3):
                p = pts[k]
                p_next = pts[min(32, k + 1)]
                p_prev = pts[max(0, k - 1)]
                d = (p_next - p_prev).normalized()
                in_n = glass_inward(d)
                hp = p + in_n * 0.0085
                c.disk(f"{bname} rivet", tuple(hp), 0.0038, 0.0025, "black", 8, (0, 1, 0))

    # Continuous arched frame around 55 mm front ArmourPane + authentic upper header strut to Hood bow main
    armour_frame_pts = [
        armour_pts[0],
        armour_pts[1],
        armour_pts[2],
        Vector((hw_top * 0.50, y_top - 0.003, z_top + 0.005)),
        Vector((0.0, y_top - 0.004, z_top + 0.007)),
        Vector((-hw_top * 0.50, y_top - 0.003, z_top + 0.005)),
        armour_pts[3],
    ]
    c.mitred_bar("Windscreen frame", armour_frame_pts, screen_sec, lambda _d: pane_n, "canopy", closed=True, outward_from=a_ctr)
    add_shadow("Windscreen shadow", armour_frame_pts, 0.006)

    # Compact overhead rear-view mirror mounted solely to top of Hood bow main (clear sky above windscreen arch!)
    c.box("Rear view mirror stalk", (0.0, CANOPY_BOW_Y + 0.004, 0.908), (.014, .014, .016), "canopy", .002)
    c.box("Rear view mirror housing", (0.0, CANOPY_BOW_Y + 0.010, 0.896), (.076, .014, .024), "canopy", .003)
    c.box("Rear view mirror glass", (0.0, CANOPY_BOW_Y + 0.002, 0.896), (.068, .003, .018), "alloy", .001)

    # Continuous arched frame around 55 mm RearArmourPane + vertical bracing posts anchored to outer corners
    c.mitred_bar("Rear armour frame", rear_armour_pts, screen_sec, lambda _d: ra_n, "canopy", closed=True, outward_from=ra_ctr)
    for side in (-1.0, 1.0):
        c.rod("Rear armour post", (side * 0.184, -1.452, 0.642), (side * 0.180, SEAT_ARMOUR_Y + 0.004, 0.545), 0.012, "canopy", 12)

    # Canopy sill tracks, windscreen quarter sills, iconic horizontal windscreen divider bars,
    # AND matching interior sliding-hood horizontal side rails!
    bow_rear = arch_ring(CANOPY_SLIDE_REAR_Y, n=33, inset=0.005)
    for side, idx_rail in ((1.0, 10), (-1.0, 22)):
        n_in = Vector((-side * 0.92, 0.0, 0.39)).normalized()
        sill_pts = []
        for yk in (CANOPY_BOW_Y, -0.760, -1.000, -1.300, -1.520, CANOPY_MID_ARCH_Y, -1.950, -2.000, -2.100, -2.200, CANOPY_REAR_Y + 0.025):
            wk, sk, _ = _interp_canopy(yk)
            sill_pts.append(Vector((side * (wk - 0.006), yk, sk)))
        c.mitred_bar("Sliding rail web", sill_pts, rail_sec, lambda _d, n=n_in: n, "canopy")
        add_shadow("Sliding rail shadow", sill_pts, 0.0045)

        q_sill = [Vector((side * (ARMOUR_HW_BOT + 0.005), ARMOUR_Y_BOT, ARMOUR_Z_BOT))]
        for yk in (-0.360, -0.450, -0.575, -0.650, CANOPY_BOW_Y):
            wk, sk, _ = _interp_canopy(yk)
            q_sill.append(Vector((side * (wk - 0.006), yk, sk)))
        c.mitred_bar("Windscreen quarter sill", q_sill, rail_sec, lambda _d, n=n_in: n, "canopy")
        add_shadow("Quarter sill shadow", q_sill, 0.0045)

        # CKP-04: Iconic La-5FN horizontal side-pane divider bar (replaces boxy upper oblique rail!)
        # Anchored into Windscreen frame at front and Hood bow main at rear (`bar_ends = 0`)
        p_q_aft = bow_fwd[idx_rail]
        z_bar = p_q_aft.z
        u_b = min(1.0, max(0.0, (z_bar - z_bot) / (z_top - z_bot)))
        p0 = armour_pts[1] if side > 0 else armour_pts[0]
        p1 = armour_pts[2] if side > 0 else armour_pts[3]
        p_q_front = p0.lerp(p1, u_b)
        p_q_guess = p_q_front.lerp(p_q_aft, 0.50)
        p_q_guess.x *= 1.12
        loc_q, _, _, _ = canopy_bvh.find_nearest(p_q_guess)
        p_q_mid = (loc_q + (ctr_ref - loc_q).normalized() * 0.005) if loc_q is not None else p_q_front.lerp(p_q_aft, 0.50)
        n_qbar = Vector((-side * 0.88, -0.15, -0.45)).normalized()
        c.mitred_bar("Quarter panel rail", [p_q_front, p_q_mid, p_q_aft], rail_sec, lambda _d, n=n_qbar: n, "canopy")
        add_shadow("Quarter panel rail shadow", [p_q_front, p_q_mid, p_q_aft], 0.0045)

        # CKP-14: Matching interior sliding-hood horizontal side rail (Hood bow main -> Hood bow rear)
        hood_rail_pts = [arch_ring(yk, n=33, inset=0.005)[idx_rail]
                         for yk in (CANOPY_BOW_Y, -0.880, -1.060, -1.250, CANOPY_SLIDE_REAR_Y)]
        c.mitred_bar("Hood side rail", hood_rail_pts, rail_sec, lambda _d, n=n_qbar: n, "canopy")
        add_shadow("Hood side rail shadow", hood_rail_pts, 0.0040)

    c.live.append(join_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# Lavochkin La-5FN Main Instrument Panel (A-14 Grey), RSI-4D & PBP-1A Gunsight
# ---------------------------------------------------------------------------


def build_panel_and_sight(c: La5fnShowcaseCockpit) -> None:
    py = PANEL_Y

    # CKP-02/03: Authentic VVS A-14 Steel-Grey main instrument panel (vertical, NO fake black crinkle,
    # NO coiled black sausage roll, NO invented museum plaques, NO floating bottom chrome towel bar!)
    c.plate("Instrument panel carrier", PANEL_XZ, py, .022, "panel", .004)
    face_verts = [(x, py - 0.002, z) for x, z in PANEL_XZ]
    create_card(c.group, "Instrument panel face", face_verts, [tuple(range(len(PANEL_XZ)))], c.mat["panel_face"])

    # Recessed lower center sub-panel strip + left/right wing cheeks (1944 manual p.5 & IL-2 panel closeup)
    c.box("Lower center sub-panel", (0.0, py + .004, .302), (.420, .016, .048), "paint", .003)
    c.box("Lower left sub-panel", (-.252, py + .004, .348), (.110, .016, .165), "paint", .003)
    c.box("Lower right sub-panel", (.248, py + .004, .282), (.120, .016, .148), "paint", .003)

    # Hidden 4 mm HorizonBall card strictly inside solid panel carrier (satisfies FighterCockpit.cs:289
    # without displaying an unauthentic AGP-2 artificial horizon on the day-fighter La-5FN!)
    c.live.append(c.face("HorizonBall", (0.0, py + .010, .450), 0.004))

    # --- Authentic 1944 LVVA KA Manual & IL-2 4K Panel Layout ---
    # Upper Row under coaming arch: Clock (АЧХ), Airspeed (УС-750), Tachometer (ТЭ-22)
    c.instrument("Clock", -0.175, py - .004, 0.580, 0.032, action=None)
    c.instrument("Airspeed", -0.082, py - .004, 0.576, 0.042, action="needle")
    c.instrument("Rpm", 0.115, py - .004, 0.580, 0.034, action="needle")

    # Middle Row: Fuel (БЭ-3), RSI-4D Radio Receiver Box, Magnetic Compass (КИ-11), Altimeter (ВД-12),
    # Combined Oil Temp (ТМ-3), and CHT (ТЦТ-9) cleanly inset from starboard wall
    c.instrument("Fuel", -0.232, py - .004, 0.484, 0.036, action="needle")

    # Iconic RSI-4D Radio Receiver Box mounted RIGHT ON the main instrument panel (1944 manual p.5 #36)
    rx, rz = -0.100, 0.440
    c.box("RSI-4D panel housing", (rx, py - .008, rz), (.142, .014, .106), "paint", .003)
    c.instrument("Rsi4Dial", rx, py - .014, rz + .010, 0.030, action=None, bezel_mat="black")
    c.box("RSI-4D tuning pointer", (rx, py - .030, rz + .010), (.010, .012, .026), "bakelite", .002)
    c.disk("RSI-4D volume knob", (rx - .044, py - .022, rz - .032), .011, .014, "bakelite", 16)
    c.disk("RSI-4D fine knob", (rx + .002, py - .022, rz - .032), .013, .014, "bakelite", 16)
    c.box("RSI-4D phone jack", (rx + .046, py - .018, rz - .032), (.030, .008, .014), "black", .002)
    for dx in (-.058, .058):
        for dz in (-.042, .042):
            c.screw((rx + dx, py - .016, rz + dz), .0024)

    c.instrument("Direction", 0.025, py - .004, 0.492, 0.037, action="card")
    c.instrument("Altitude", 0.114, py - .004, 0.486, 0.037, action="needle")
    c.needle("NeedleAltitudeThousands", (0.114, py - .0155, 0.486), 0.037 * 0.62, width=.0020)
    c.instrument("OilTemp", 0.200, py - .004, 0.482, 0.035, action="needle")
    c.instrument("Cht", 0.278, py - .004, 0.478, 0.030, action=None)

    # Lower Main Row: Turn & Slip (ПД-1), Oil Pressure (ЭМ-10), Variometer (ВАР-30), Boost (МВ-12)
    c.instrument("Turn", 0.025, py - .004, 0.394, 0.037, action="needle")
    c.live.append(c.disk("SlipBall", (0.025, py - .015, 0.374), 0.0056, 0.005, "black", 16))
    c.instrument("OilPressure", 0.114, py - .004, 0.394, 0.034, action=None)
    c.instrument("Climb", 0.196, py - .004, 0.390, 0.035, action="needle")
    c.instrument("Boost", 0.274, py - .004, 0.388, 0.032, action="needle")

    # Left Sub-Panel Cheek: Pneumatic Air Pressure (ВОЗДУХ), Starter Button (ПУСК), Magneto Selector (ПМ-1)
    c.instrument("AirPressure", -0.254, py - .004, 0.382, 0.028, action=None)
    c.disk("Starter button bezel", (-0.185, py - .008, 0.304), 0.011, 0.010, "steel", 14)
    c.disk("Starter button cap", (-0.185, py - .016, 0.304), 0.007, 0.008, "black", 12)
    c.disk("Magneto switch bezel", (-0.130, py - .008, 0.304), 0.020, 0.014, "black", 18)
    c.box("Magneto lever", (-0.130, py - .015, 0.304), (0.009, 0.018, 0.028), "bakelite", .002)

    # Recessed Center Lower Strip: Live 3-Lamp Undercarriage Indicator (GearUp / GearDownLeft / GearDownRight)
    # + 3 Electrical Toggle Switches + 2 Bomb Release Push-Knobs (IL-2 panel closeup & 1944 manual p.5)
    c.box("Gear lamp bezel bar", (0.000, py - .007, 0.304), (0.072, 0.012, 0.024), "black", .002)
    c.live.append(c.disk("GearUp", (0.000, py - .015, 0.308), 0.0068, 0.006, "red", 16))
    c.live.append(c.disk("GearDownLeft", (-0.022, py - .015, 0.300), 0.0068, 0.006, "green", 16))
    c.live.append(c.disk("GearDownRight", (0.022, py - .015, 0.300), 0.0068, 0.006, "green", 16))
    for idx in range(3):
        tx = 0.068 + idx * 0.022
        c.disk("Lower switch nut", (tx, py - .008, 0.304), 0.0045, 0.005, "steel", 10)
        c.rod("Lower switch toggle", (tx, py - .010, 0.304), (tx, py - .022, 0.310), 0.0022, "alloy", 8)
    for bx in (0.148, 0.172):
        c.disk("Bomb release knob", (bx, py - .012, 0.304), 0.0085, 0.012, "bakelite", 14)

    # Lower-Right Electrical Switch & Dimmer Sub-Panel (ПИТО, КОД, АНО, РАЦИЯ + КАБИНА/ПРИЦЕЛ dimmers)
    for idx in range(4):
        sx = 0.205 + idx * 0.024
        c.disk("AZS switch nut", (sx, py - .008, 0.318), 0.0048, 0.005, "steel", 10)
        c.rod("AZS switch toggle", (sx, py - .010, 0.318), (sx, py - .022, 0.324), 0.0022, "alloy", 8)
    for dx, dz in ((0.222, 0.278), (0.268, 0.278)):
        c.disk("Dimmer rheostat knob", (dx, py - .012, dz), 0.012, 0.014, "bakelite", 16)
        c.box("Dimmer pointer bar", (dx, py - .020, dz), (0.004, 0.004, 0.018), "ink", .0008)
    c.box("Right lower access cover", (0.245, py - .006, 0.232), (0.072, 0.008, 0.042), "paint", .002)

    # --- CKP-05: Authentic Upper Coaming Fittings (1944 manual p.5 #47-49, p.12, IL-2 4K pilot eye) ---
    # 1. Central contoured stitched dark leather forehead crash bolster directly beneath PBP-1A gunsight
    pad_parts = [
        c.disk("Forehead crash pad core", (0.0, py - .006, 0.654), 0.023, 0.056, "sill_leather", 24, axis=(1, 0, 0)),
        c.knob_sculpted("Forehead crash pad L", -.028, py - .006, 0.654, 0.014, 0.023, 0.023, "sill_leather"),
        c.knob_sculpted("Forehead crash pad R", .028, py - .006, 0.654, 0.014, 0.023, 0.023, "sill_leather"),
    ]
    join_meshes("Forehead crash pad", pad_parts, c.group)
    # 2. Twin hinged downward-pointing pneumatic ShVAK recharging trigger levers flanking crash pad (#48)
    for side in (-1.0, 1.0):
        c.box("Pneumatic recharge bracket", (side * .058, py - .004, 0.656), (.014, .016, .015), "paint", .002)
        c.strip(
            "Pneumatic recharge lever",
            (side * .058, py - .011, 0.656),
            (side * .056, py - .017, 0.616),
            .0065, .008, "alloy",
        )
    # 3. Twin angled tubular oval-loop manual ShVAK cannon charging handles tucked in upper corners (#47)
    for side in (-1.0, 1.0):
        c.rod("Cannon charger shaft", (side * .235, py + .004, 0.602), (side * .218, py - .020, 0.608), .007, "steel", 12)
        handle_pts = []
        for i in range(13):
            a = math.tau * i / 12.0
            u_h = 0.042 * math.cos(a)
            v_h = 0.015 * math.sin(a)
            # Angled 36 deg along coaming arch
            ca, sa = math.cos(math.radians(-side * 36.0)), math.sin(math.radians(-side * 36.0))
            hx = side * .218 + u_h * ca - v_h * sa
            hz = 0.608 + u_h * sa + v_h * ca
            handle_pts.append((hx, py - .024, hz))
        c.tube("Manual cannon charger loop", handle_pts, .0055, "steel", 3)

    # --- CKP-05: Sculpted Olive-Grey PBP-1A Soviet Reflector Gunsight (Centered on EYE_BLENDER Z=0.785!) ---
    sy = -0.585
    sight_parts = [
        c.box("PBP-1A mount pedestal", (0.0, sy + .018, .678), (.072, .088, .034), "frame", .004),
        c.box("PBP-1A optical body", (0.0, sy + .010, .718), (.066, .084, .052), "sight_body", .005),
        c.disk("PBP-1A condenser lens rim", (0.0, sy, .745), .024, .007, "steel", 24, axis=(0, 0, 1)),
        # Iconic left-mounted circular range/wingspan drum dial with engraved ticks + knurled knob (P2 #1)
        c.disk("PBP-1A range drum rim", (-.040, sy - .003, .718), .0255, .014, "black", 24, axis=(0, 1, 0)),
        c.disk("PBP-1A range drum face", (-.040, sy - .006, .718), .0235, .012, "alloy", 24, axis=(0, 1, 0)),
        c.disk("PBP-1A range knob collar", (-.040, sy - .013, .718), .0125, .010, "black", 18, axis=(0, 1, 0)),
        c.disk("PBP-1A range knob", (-.040, sy - .017, .718), .0095, .008, "sight_body", 18, axis=(0, 1, 0)),
        c.box("PBP-1A range index pointer", (-.040, sy - .014, .742), (.003, .004, .007), "black", .0005),
        c.disk("PBP-1A dimmer rheostat", (.040, sy + .004, .714), .010, .014, "bakelite", 16, axis=(1, 0, 0)),
        c.disk("PBP-1A lamp housing", (0.0, sy + .056, .714), .016, .032, "sight_body", 18, axis=(0, 1, 0)),
        # Backup mechanical ring-and-bead sight beside left side of PBP-1A (IL-2 4K windscreen shot)
        c.rod("PBP-1A backup stem", (-.046, sy + .008, .736), (-.046, sy + .008, .774), .0028, "steel", 8),
        c.tube("PBP-1A backup ring", [
            (-.046 + .007 * math.cos(math.tau * i / 12), sy + .008, .781 + .007 * math.sin(math.tau * i / 12))
            for i in range(13)
        ], .0016, "steel", 2),
        # Low-profile curved reflector glass saddle (replaces tall rabbit-ear sticks!)
        c.box("PBP-1A reflector saddle", (0.0, sy - .014, .748), (.078, .014, .012), "sight_body", .002),
    ]
    for side in (-1.0, 1.0):
        sight_parts.append(c.strip(
            "PBP-1A glass clip",
            (side * .038, sy - .016, .748),
            (side * .038, sy + .002, .774),
            .006, .007, "sight_body",
        ))
    for k in range(12):
        ang_t = math.tau * k / 12.0
        sight_parts.append(c.box(
            "PBP-1A range tick",
            (-.040 + .0185 * math.cos(ang_t), sy - .0125, .718 + .0185 * math.sin(ang_t)),
            (.0016, .002, .0055 if k % 3 == 0 else .0038),
            "black", 0, (0, ang_t - math.pi * 0.5, 0),
        ))
    join_meshes("PBP-1A reflector sight", sight_parts, c.group)

    # Collimator combiner glass centered at (0.0, -0.585, 0.785), raked 45 deg!
    hw, hh = 0.038, 0.034
    d_tilt = hh * 0.7071
    refl_corners = [
        (-hw, sy - d_tilt, EYE_BLENDER[2] - d_tilt),
        (hw, sy - d_tilt, EYE_BLENDER[2] - d_tilt),
        (hw, sy + d_tilt, EYE_BLENDER[2] + d_tilt),
        (-hw, sy + d_tilt, EYE_BLENDER[2] + d_tilt),
    ]
    c.pane("ReflectorPane", refl_corners)


# ---------------------------------------------------------------------------
# Port & Starboard Sidewall Controls (1944 LVVA KA Manual p.6 & p.7)
# ---------------------------------------------------------------------------


def build_sidewall_controls(c: La5fnShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]

    def wall_x(side: int, y: float, z: float) -> float:
        return side * (fuselage_outer_x(y, max(-0.10, min(0.50, z)), fuse_bvh) - 0.034)

    # ==================== PORT SIDEWALL (-X, 1944 Manual p.6) ====================
    # 1. Upper-Forward 3-Lever Pneumatic Flap & Gear Valve Block below port windscreen sill
    cx, cy, cz = -0.320, -0.715, 0.415
    c.box("Pneumatic valve manifold", (cx, cy, cz), (.054, .096, .052), "paint", .005)
    c.rod("Valve manifold mount", (cx, cy, cz), (wall_x(-1, cy, cz), cy, cz), .010, "steel", 10)
    # Three pneumatic pipes descending cleanly from valve block into floor/bulkhead
    for k, dy_p in enumerate((-.018, 0.0, .018)):
        c.tube("Pneumatic valve pipe", [
            (cx + .004, cy + dy_p, cz - .022),
            (cx - .008, cy + dy_p - .040, .280),
            (cx - .006, cy + dy_p - .065, .060),
        ], .0042, "copper" if k == 1 else "steel", 3)
    for dy, kmat, aname in ((.024, "black", "GearLever"), (-.024, "alloy", "FlapLever")):
        arm = [
            c.strip(f"{aname} arm", (cx + .022, cy + dy, cz), (cx + .062, cy + dy, cz - .022), .006, .006, "steel"),
            c.knob_sculpted(f"{aname} knob", cx + .066, cy + dy, cz - .026, .010, .010, .010, kmat),
        ]
        c.animated_specs.append((aname, arm, (cx + .022, cy + dy, cz), None))
    c.placard_side("Chassis", cx + .030, cy - .085, cz - .015, .084, .024, normal_x=1.0)

    # 2. Iconic Cylindrical Drum ASh-82FN Engine Quadrant (Throttle, Prop Pitch, Mixture + Supercharger gate)
    qx, qy, qz = -0.320, -0.885, 0.275
    quad_parts = [
        c.disk("ASh-82FN quadrant drum", (qx + .010, qy, qz), .054, .072, "black", 24, axis=(1, 0, 0)),
        c.disk("Quadrant friction nut", (qx + .048, qy, qz), .020, .014, "alloy", 16, axis=(1, 0, 0)),
        c.rod("Quadrant wall mount", (qx, qy, qz), (wall_x(-1, qy, qz), qy, qz), .012, "steel", 12),
        # Curved supercharger gear slot sector just aft/below drum
        c.box("Supercharger gate sector", (qx - .014, qy - .072, qz - .030), (.024, .052, .084), "paint", .004),
    ]
    for lx, l_len, ang_fwd, grip_mat, anim_name in (
        (qx + .032, .112, .034, "bakelite", "ThrottleLever"),
        (qx + .014, .100, .018, "black", "PropLever"),
        (qx - .004, .090, .002, "red", "MixtureLever"),
    ):
        arm = [
            c.strip(f"{anim_name} arm", (lx, qy, qz), (lx, qy + ang_fwd, qz + l_len), .007, .010, "steel"),
            c.knob_sculpted(f"{anim_name} knob", lx, qy + ang_fwd + .004, qz + l_len + .006, .013, .015, .013, grip_mat),
        ]
        c.animated_specs.append((anim_name, arm, (lx, qy, qz), None))
    # Lower curved supercharger 1/2 gear lever
    quad_parts.append(c.strip("Supercharger lever arm", (qx + .002, qy - .072, qz - .030), (qx + .026, qy - .040, qz - .095), .006, .009, "steel"))
    quad_parts.append(c.knob_sculpted("Supercharger knob", qx + .028, qy - .038, qz - .100, .010, .011, .010, "bakelite"))
    join_meshes("Port engine quadrant", quad_parts, c.group)
    c.placard_side("Power", qx - .010, qy - .120, qz + .085, .092, .026, normal_x=1.0)

    # 3. Lower-Aft Spoked Elevator & Rudder Trim Handwheels + Gearbox (1944 manual p.6, IL-2 wide)
    tx, ty, tz = -0.320, -1.140, 0.165
    c.box("Trim gearbox", (tx, ty, tz), (.062, .155, .068), "paint", .006)
    c.rod("Trim mount", (tx, ty, tz), (wall_x(-1, ty, tz), ty, tz), .010, "steel", 10)
    c.placard_side("Trim", tx + .034, ty, tz + .055, .086, .024, normal_x=1.0)
    wr = 0.060
    wx = tx + 0.040
    ring_pts = [(wx, ty + .035 + wr * math.cos(math.tau * i / 28), tz + wr * math.sin(math.tau * i / 28)) for i in range(29)]
    w_parts = [
        c.tube("Elevator trim rim", ring_pts, .0070, "bakelite", 2),
        c.rod("Elevator trim axle", (tx, ty + .035, tz), (wx + .008, ty + .035, tz), .009, "steel", 14),
    ]
    for k in range(4):
        a = math.tau * k / 4.0
        w_parts.append(c.rod("Trim spoke", (wx, ty + .035, tz), (wx, ty + .035 + wr * math.cos(a), tz + wr * math.sin(a)), .0038, "steel", 8))
    c.animated_specs.append(("ElevatorTrimWheel", w_parts, (wx, ty + .035, tz), None))
    # Secondary aft spoked rudder trim wheel & mechanical lever (1944 manual p.6)
    rt_x = wx - 0.008
    ring2_pts = [(rt_x, ty - .052 + .046 * math.cos(math.tau * i / 24), tz + .046 * math.sin(math.tau * i / 24)) for i in range(25)]
    rt_parts = [
        c.tube("Rudder trim wheel", ring2_pts, .006, "steel", 2),
        c.rod("Rudder trim axle", (tx - .036, ty - .052, tz), (rt_x + .006, ty - .052, tz), .008, "steel", 12),
    ]
    for k in range(4):
        a = math.tau * k / 4.0
        rt_parts.append(c.rod("Rudder trim spoke", (rt_x, ty - .052, tz), (rt_x, ty - .052 + .046 * math.cos(a), tz + .046 * math.sin(a)), .0035, "steel", 8))
    join_meshes("Rudder trim assembly", rt_parts, c.group)
    c.placard_side("FuelCock", -0.312, -1.270, 0.290, .078, .024, normal_x=1.0)

    # ==================== STARBOARD SIDEWALL (+X, 1944 Manual p.7 & IL-2 Right Console) ====================
    # 1. Horizontal Air/Oxygen Manifold Pipe routed cleanly BELOW jettison lever/placard, branch aft of KPA-3bis
    pipe_x = 0.332
    c.tube("Starboard manifold pipe", [
        (pipe_x, -0.660, 0.365), (pipe_x, -0.920, 0.365), (pipe_x, -1.180, 0.365), (pipe_x, -1.420, 0.365),
    ], .0060, "alloy", 3)
    c.disk("Manifold T-valve body", (pipe_x - .006, -1.180, 0.365), .013, .020, "steel", 14, (1, 0, 0))
    c.tube("Manifold branch downpipe", [
        (pipe_x - .004, -1.180, 0.362), (pipe_x - .006, -1.185, 0.240), (pipe_x - .004, -1.190, 0.080),
    ], .0055, "alloy", 3)

    # 2. Iconic KPA-3bis Twin-Gauge Oxygen Regulator (1944 manual p.7 & IL-2 4K right console!)
    ox, oy, oz = 0.326, -0.920, 0.275
    c.box("KPA-3bis oxygen regulator", (ox, oy, oz), (.046, .128, .076), "paint", .005)
    c.rod("Oxygen mount", (ox, oy, oz), (wall_x(1, oy, oz), oy, oz), .009, "steel", 10)
    # Twin round black KPA-3bis gauges facing inward (-X) with REAL Oxygen dial tiles!
    for dy_g, gname in ((.034, "KPA3 pressure gauge"), (-.034, "KPA3 flow gauge")):
        c.disk(f"{gname} body", (ox - .028, oy + dy_g, oz + .034), .026, .026, "black", 20, (1, 0, 0))
        # Dial face facing inward (-X)
        g_verts = [
            (ox - .042, oy + dy_g + .022, oz + .012),
            (ox - .042, oy + dy_g - .022, oz + .012),
            (ox - .042, oy + dy_g - .022, oz + .056),
            (ox - .042, oy + dy_g + .022, oz + .056),
        ]
        c.badge(f"{gname} face", g_verts, key="Oxygen")
    # Perforated aluminum KPA-3bis mixing wheel & valve knob below twin gauges
    c.disk("KPA3 mixing wheel", (ox - .034, oy + .004, oz - .026), .028, .016, "alloy", 20, (1, 0, 0))
    c.disk("KPA3 valve knob", (ox - .046, oy + .042, oz - .048), .014, .012, "steel", 16, (1, 0, 0))
    # Centered cleanly above KPA-3bis body, well clear above horizontal manifold pipe from every viewing angle
    c.placard_side("OxygenPlacard", ox - .016, oy - .002, oz + .162, .072, .024, normal_x=-1.0)

    # 3. Signal Flare Pistol in Perforated Metal Holster + Yellow T-Handle Fuel Primer Pump (fwd lower right)
    fx, fy, fz = 0.282, -0.760, 0.140
    fx_wall = min(0.415, max(0.14, fuselage_outer_x(fy, fz, fuse_bvh) - 0.028))
    flare_parts = [
        c.disk("Flare holster tube", (fx, fy, fz), .018, .092, "steel", 16, (0, 0, 1)),
        c.rod("Flare holster bracket", (fx, fy, fz), (fx_wall, fy, fz), .010, "paint", 10),
        c.box("Flare pistol grip", (fx - .004, fy - .016, fz + .046), (.018, .052, .024), "bakelite", .004, (0.3, 0, 0)),
    ]
    join_meshes("Flare pistol holster", flare_parts, c.group)
    # Yellow T-handle fuel primer / starter pump directly beside holster (IL-2 right console & manual p.7)
    px_p, py_p, pz_p = 0.302, -0.835, 0.125
    px_wall = min(0.415, max(0.14, fuselage_outer_x(py_p, pz_p, fuse_bvh) - 0.028))
    primer_parts = [
        c.disk("Primer pump body", (px_p, py_p, pz_p), .018, .090, "paint", 16, (0, 0, 1)),
        c.rod("Primer pump mount", (px_p, py_p, pz_p), (px_wall, py_p, pz_p), .010, "steel", 10),
        c.box("Primer yellow T-handle", (px_p - .004, py_p, pz_p + .056), (.018, .072, .012), "yellow", .003),
    ]
    join_meshes("Fuel primer pump", primer_parts, c.group)

    # 4. Large Lower Spoked Cowling-Shutter / Oil-Cooler Handwheel (1944 manual p.7 #61)
    gx, gy, gz = 0.320, -1.080, 0.130
    c.box("Cooling shutter gearbox", (gx, gy, gz), (.054, .110, .062), "paint", .005)
    c.rod("Cooling gearbox mount", (gx, gy, gz), (wall_x(1, gy, gz), gy, gz), .010, "steel", 10)
    c.placard_side("Cooling", gx - .030, gy, gz + .062, .088, .024, normal_x=-1.0)
    cwr = 0.068
    cwx = gx - 0.038
    cw_pts = [(cwx, gy + cwr * math.cos(math.tau * i / 28), gz + cwr * math.sin(math.tau * i / 28)) for i in range(29)]
    c.tube("Cooling handwheel rim", cw_pts, .0075, "steel", 2)
    c.rod("Cooling handwheel axle", (gx, gy, gz), (cwx - .008, gy, gz), .009, "steel", 14)
    for k in range(4):
        a = math.tau * k / 4.0
        c.rod("Cooling spoke", (cwx, gy, gz), (cwx, gy + cwr * math.cos(a), gz + cwr * math.sin(a)), .004, "steel", 8)

    # 5. Aft 5-Tube Signal Flare Cartridge Rack (1944 manual p.7 #59)
    rk_x, rk_y, rk_z = 0.325, -1.300, 0.190
    c.box("Flare rack frame", (rk_x, rk_y, rk_z), (.036, .155, .078), "paint", .004)
    c.rod("Flare rack mount", (rk_x, rk_y, rk_z), (wall_x(1, rk_y, rk_z), rk_y, rk_z), .008, "steel", 10)
    for idx in range(5):
        cy_f = rk_y - .056 + idx * .028
        c.disk("Flare cartridge tube", (rk_x - .012, cy_f, rk_z), .011, .072, "alloy", 12, (0, 0, 1))
        c.disk("Flare cartridge cap", (rk_x - .012, cy_f, rk_z + .038), .011, .006, "red" if idx % 2 == 0 else "green", 12, (0, 0, 1))

    # 6. Compact Authentic Red Canopy Jettison Handle (starboard upper-forward, cleanly ABOVE manifold pipe!)
    jx, jy, jz = 0.312, -0.765, 0.464
    c.box("Jettison bracket", (jx, jy, jz), (.024, .052, .022), "paint", .003)
    c.rod("Jettison mount", (jx, jy, jz), (wall_x(1, jy, jz), jy, jz), .008, "steel", 10)
    c.strip("Jettison red lever", (jx - .014, jy, jz), (jx - .022, jy - .022, jz - .036), .008, .009, "red")
    c.placard_side("Jettison", jx - .010, jy - .072, jz - .004, .076, .022, normal_x=-1.0)


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: La5fnShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    rings = []
    for y in (-1.60, -1.30, -1.00, -0.70, -0.42):
        ox = min(0.410, fuselage_outer_x(y, 0.25, fuse_bvh) - 0.028)
        _, z_s, _ = _interp_canopy(y)
        rings.append([
            (ox * 0.68, y, z_s), (ox, y, 0.22), (0.65 * ox, y, FLOOR_Z),
            (-0.65 * ox, y, FLOOR_Z), (-ox, y, 0.22), (-ox * 0.68, y, z_s),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", PANEL_XZ, PANEL_Y + .012, .010, "frame", 0))
    head_xz = [(-.180, .120), (.180, .120), (.160, .640), (-.160, .640)]
    c.live.append(c.plate("CabinShadowHeadPlate", head_xz, SEAT_ARMOUR_Y - .012, .010, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    rake = math.degrees(math.atan2(ARMOUR_Y_BOT - ARMOUR_Y_TOP, ARMOUR_Z_TOP - ARMOUR_Z_BOT))
    print(f"[la5fn-cockpit] ArmourPane rake {rake:.2f} deg from vertical")

    with tempfile.TemporaryDirectory(prefix="la5fn_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "la5fn_cockpit_atlas.png")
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
            for key in ("crinkle", "a14", "plywood", "frame", "floor", "rubber")
        }

        c = La5fnShowcaseCockpit(atlas_path, surface_maps)
        build_tub_and_interior(c, ext)
        build_canopy(c, ext)
        build_panel_and_sight(c)
        build_sidewall_controls(c, ext)
        build_shadow_proxy(c, ext)
        c.export(output)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_la5fn_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/la5fn/model/la5fn_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/la5fn/model/la5fn_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
