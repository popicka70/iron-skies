"""Build the Yakovlev Yak-1 (`yak1`) hero 3D cockpit GLB (Spec 0016, Protected ADR-0015).

Fitted directly to `yak1_lod0.glb` exterior BVHs (`Canopy`, `CanopyHoodGlass`,
`RearCanopyGlass`, `FuselageFront`, `FuselageCenter`, `FuselageRear`) and sharing the
exact early-war Yak-1 razorback canopy geometry contract from `build_yak1.py`:
- Early Yak-1 framed windscreen with integral 64 mm flat raked armoured glass
  (`ArmourPane`, 57.1 deg, fully enclosed in steel rebate) + curved side `QuarterPanes`
  + early Yak-1 sliding framed greenhouse `HoodPane` (with mid-hood arch frame) + aft
  razorback glazing meeting the high rear turtledeck cleanly.
- Soviet A-14 steel-grey interior enamel over welded KhMA tubular-steel Warren fuselage
  truss, ribbed alloy floor footboards, pressed bucket seat, 8 mm steel back & head
  armour plate with stitched leather headrest, and 4-strap VVS canvas harness.
- Matte crinkle-black VVS metric instrument panel (`Yak1CockpitPanelFace`) calibrated 1:1
  to `FighterCockpit.cs` `Fit.VvsFighter`: US-800 50..800 km/h ASI, AGP-2 artificial
  horizon, VR-30 +-30 m/s VSI, VD-12 metric altimeter + thousands sub-dial, GPK-45 gyro
  compass, UP-2 turn & slip ball, TE-22 Klimov M-105PA tachometer (0..3500 RPM), MV-12
  boost gauge (300..1600 mmHg), TVE-41 coolant temp (0..120 C), TUE-48 oil temp (0..120 C),
  EM-10 408 L fuel gauge, M-10 oil pressure, AChS-1 clock, KPA-3 oxygen, pneumatic air
  pressure, undercarriage lamp dial, and slung KI-11 magnetic compass.
- Early-war PBP-1 reflector sight on twin steel mounting arms centered strictly on pilot
  eye datum `(0.0, -0.520, +0.720)` with generous clearance aft of `ArmourPane` and
  unobstructed 0 deg / -2 deg boreline.
- Animated `ControlColumn` (Yak-1 curved fighter stick with ShVAK 20 mm cannon button,
  ShKAS 7.62 mm trigger & pneumatic wheel-brake lever), `RudderPedalLeft`/`RudderPedalRight`,
  port `ThrottleLever`/`PropLever`/`MixtureLever`/`ElevatorTrimWheel`/`RudderTrimWheel`,
  and starboard `GearLever`/`FlapLever`.

100% original procedural geometry, seamless 512x512 VVS PBR surface maps + vertex
ContactAO, and 2048x2048 VVS Cyrillic metric dial & placard atlas (Protected, ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_yak1_cockpit.py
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
    from build_spitfire_cockpit import bake_contact_ao  # noqa: E402
    from yak1_canopy_shape import (  # noqa: E402
        CANOPY_ARMOUR_BOT_X,
        CANOPY_ARMOUR_BOT_Z,
        CANOPY_ARMOUR_TOP_X,
        CANOPY_ARMOUR_TOP_Z,
        CANOPY_HOOD_REAR_Y,
        CANOPY_REAR_END_Y,
        CANOPY_SILL_Z_MID,
        CANOPY_WS_BOW_Y,
        CANOPY_WS_FOOT_Y,
        REAR_WINDOW,
        canopy_arch_points,
        canopy_crown_z,
        canopy_half_width,
        canopy_sill_z,
        quarter_pane,
        rear_surface,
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


# ---------------------------------------------------------------------------
# 2048x2048 VVS Metric Yak-1 (Klimov M-105PA) Dial & Placard Atlas
# Calibrated 1:1 to FighterCockpit.cs Fit.VvsFighter instrument sweeps.
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "yak1"
ART_PX = 512

# Authoritative Yak-1 hero pilot eye datum (Blender: +X stbd, +Y nose, +Z up)
# Mirrors Godot (0.000, 0.720, +0.520) in SpitfireCockpitMotionModel.GetHeroPilotEyeDatum.
EYE_BLENDER = (0.000, -0.520, 0.720)

# (title, unit, marks, angles_cw_from_12, minor_divisions)
YAK1_DIALS: dict[str, tuple] = {
    # FighterCockpit.cs Fit.VvsFighter (Spec 0115 canonical): US-800 50..800 km/h
    "Airspeed": (
        "СКОРОСТЬ", "KM/H · US-800",
        (50, 100, 150, 200, 300, 400, 500, 600, 700, 800),
        (-144, -132, -116, -96, -54, -12, 30, 72, 112, 150),
        5,
    ),
    "Horizon": ("", "", (), (), 1),
    # FighterCockpit.cs Fit.VvsFighter: ClimbMarks -30..+30 m/s -> ClimbAngles -139..+139
    "Climb": (
        "ВАРИОМЕТР", "M/S · VR-30",
        ("30", "20", "10", "5", "0", "5", "10", "20", "30"),
        (-139, -107, -71, -43, 0, 43, 71, 107, 139),
        2,
    ),
    "Altitude": ("ВЫСОТА", "100 M · VD-12", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "KM", tuple(range(10)), tuple(range(0, 360, 36)), 2),
    "Direction": ("", "", (), (), 1),
    "Turn": ("ПОВОРОТ", "Л             П", (), (), 1),
    "Compass": (
        "", "",
        ("С", "3", "6", "В", "12", "15", "Ю", "21", "24", "З", "30", "33"),
        tuple(range(0, 360, 30)),
        3,
    ),
    # FighterCockpit.cs Fit.VvsFighter (Spec 0115 canonical): Linear(rpm, 0, 3500, -135, 135)
    "Rpm": (
        "ОБОРОТЫ", "ОБ/МИН x100",
        (0, 5, 10, 15, 20, 25, 30, 35),
        tuple(-135.0 + 270.0 * k / 7.0 for k in range(8)),
        5,
    ),
    # FighterCockpit.cs Fit.VvsFighter (Spec 0115 canonical): Linear(mmHg, 300, 1600, -135, 135)
    "Boost": (
        "НАДДУВ", "ММ РТ СТ · x100",
        (3, 5, 7, 9, 11, 13, 15, 16),
        tuple(-135.0 + 270.0 * (m * 100.0 - 300.0) / 1300.0 for m in (3, 5, 7, 9, 11, 13, 15, 16)),
        2,
    ),
    # FighterCockpit.cs Fit.VvsFighter (Spec 0115 canonical): Linear(coolantC, 0, 120, -135, 135)
    "Coolant": (
        "ВОДА", "°C · TVE-41",
        (0, 20, 40, 60, 80, 100, 120),
        tuple(range(-135, 136, 45)),
        2,
    ),
    # FighterCockpit.cs Fit.VvsFighter: Linear(oilC, 0, 120, -135, 135) (M-105PA max 115 C)
    "OilTemp": (
        "МАСЛО", "°C · TUE-48",
        (0, 20, 40, 60, 80, 100, 120),
        tuple(range(-135, 136, 45)),
        2,
    ),
    # Static parked nominal M-105PA oil pressure (4-6 kg/cm2)
    "OilPressure": (
        "ДАВЛ МАСЛА", "КГ/СМ² · M-10",
        (0, 2, 4, 6, 8, 10),
        (-135, -81, -27, 27, 81, 135),
        2,
    ),
    # FighterCockpit.cs Fit.VvsFighter: Linear(fuelFrac, 0, 1, -135, 135) (Yak-1 408 L internal)
    "Fuel": (
        "ТОПЛИВО", "ЛИТРЫ · 408",
        (0, 100, 200, 300, 408),
        (-135.0, -68.8, -2.6, 63.5, 135.0),
        2,
    ),
    "Undercarriage": ("ШАССИ", "УБР · · ВЫП", (), (), 1),
    "AirPressure": (
        "ВОЗДУХ", "АТМ · ПНЕВМ",
        (0, 20, 40, 60, 80),
        (-135, -67.5, 0, 67.5, 135),
        4,
    ),
    "Clock": ("АЧС-1", "ВВС", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "OxygenSupply": ("КИСЛОРОД", "АТМ · KPA-3", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
}

YAK1_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(96, 150, (198, 46, 36))],  # Vne ~660 km/h IAS on 50..800 US-800 scale
    "Rpm": [(4, 62, (58, 152, 68)), (62, 73, (214, 166, 44)), (73, 135, (198, 46, 36))],
    "Boost": [(-52, 10, (58, 152, 68)), (10, 31, (214, 166, 44)), (31, 135, (198, 46, 36))],
    "Coolant": [(0, 90, (58, 152, 68)), (90, 124, (214, 166, 44)), (124, 135, (198, 46, 36))],
    "OilTemp": [(0, 68, (58, 152, 68)), (68, 102, (214, 166, 44)), (102, 135, (198, 46, 36))],
    "OilPressure": [(-27, 40, (58, 152, 68)), (-135, -65, (198, 46, 36))],
    "Fuel": [(-135, -96, (198, 46, 36))],
    "AirPressure": [(-15, 85, (58, 152, 68))],
    "OxygenSupply": [(-135, -90, (198, 46, 36)), (-45, 135, (56, 138, 186))],
}

STATIC_POINTERS: dict[str, float] = {
    "OilPressure": 14.0,     # ~5.5 kg/cm2 nominal M-105PA oil pressure
    "AirPressure": 34.0,     # ~50 atm pneumatic bottle reserve
    "OxygenSupply": 62.0,    # ~115 atm KPA-3 oxygen reserve
}

YAK1_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Limits": ("ЯК-1 · М-105ПА", "ШВАК 20мм · 2×ШКАС 7.62мм", 4.2, "dark"),
    "Power": ("ГАЗ · ШАГ ВИНТА · СМЕСЬ", "МАЛЫЙ · ФОРСАЖ · ВЫСОТ", 3.4, "dark"),
    "Supercharger": ("НАГНЕТАТЕЛЬ", "1 СКОРОСТЬ · 2 СКОРОСТЬ", 3.2, "dark"),
    "Radiator": ("РАДИАТОРЫ", "ВОДА · МАСЛО · ОТКР/ЗАКР", 3.4, "dark"),
    "Trim": ("ТРИММЕР РУЛЯ ВЫСОТЫ", "КАБРИР · ПИКИР", 3.4, "dark"),
    "Radio": ("РСИ-4 МАЛЮТКА", "ПРИЕМ · ПЕРЕДАЧА · ВКЛ", 3.2, "dark"),
    "Pneumatic": ("ШАССИ · ЩИТКИ", "УБРАТЬ · НЕЙТР · ВЫПУСТ", 3.2, "dark"),
    "Electrical": ("ЭЛЕКТРОЩИТОК", "АНО · ПРИБ · ПБП-1 · МАГН", 3.4, "dark"),
    "Oxygen": ("КИСЛОРОД КПА-3бис", "АВАР · НОРМ · ВЕНТИЛЬ", 2.8, "dark"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(YAK1_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(YAK1_PLACARDS, len(ATLAS_SLOTS))})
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


def generate_yak1_atlas(path: str) -> None:
    """Paint the 2048x2048 7x7 VVS Yak-1 (Klimov M-105PA) dial & placard atlas."""
    from PIL import Image, ImageDraw
    from cockpit_card_audit import WIDE_STRIP_ASPECT, fit_font, letterbox_square, strip_size, wide_strip

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (18, 20, 22))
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
        rng = random.Random(idx * 179 + 1941)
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
        ink = (232, 240, 218)
        muted = (164, 178, 162)
        label, unit, marks, angles, divisions = spec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(52, 56, 60), width=2)
        for a0, a1, col in YAK1_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=10)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 188)), fill=ink, width=8)
            fsize = 36 if len(marks) <= 7 else (28 if len(marks) <= 10 else 24)
            num_r = 150 if len(marks) <= 10 else 156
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
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(44, 48, 52), outline=(80, 84, 88), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(16, 18, 20), width=2)

        if label:
            f_lbl = fonts[22 if len(label) > 10 else 26]
            draw.text((c, 186), label, font=f_lbl, fill=ink, anchor="mm")
        if unit:
            draw.text((c, 326), unit, font=fonts[18 if len(unit) > 10 else 22], fill=muted, anchor="mm")

        if name == "Horizon":
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                w = 6 if ang in (-30, 0, 30) else 4
                r_in = 184 if ang == 0 else 194
                draw.line((dial_pt(ang, 214), dial_pt(ang, r_in)), fill=ink, width=w)
            draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)
        elif name == "Turn":
            draw.arc((88, 174, 424, 376), 38, 142, fill=(58, 62, 66), width=22)
            draw.arc((88, 174, 424, 376), 39, 141, fill=muted, width=7)
            for xx in (216, 296):
                draw.line((xx, 336, xx, 380), fill=ink, width=6)
            for ang in (-45, -22.5, 0, 22.5, 45):
                r_in = 190 if ang in (-45, 0, 45) else 204
                draw.line((dial_pt(ang, 222), dial_pt(ang, r_in)), fill=ink, width=5)
        elif name == "Direction":
            draw.rounded_rectangle((78, 140, 434, 356), radius=18, fill=(26, 28, 30), outline=muted, width=4)
            draw.polygon([(c, 152), (c - 12, 128), (c + 12, 128)], fill=ink)
            draw.text((c, 392), "ГПК-45 КУРС", font=fonts[20], fill=muted, anchor="mm")
        elif name == "Undercarriage":
            draw.ellipse((c - 196, c - 196, c + 196, c + 196), outline=muted, width=2)
            draw.text((c - 106, c - 56), "ЛЕВ", font=fonts[24], fill=muted, anchor="mm")
            draw.text((c + 106, c - 56), "ПРАВ", font=fonts[24], fill=muted, anchor="mm")
            draw.text((c, c - 124), "УБРАНО", font=fonts[22], fill=ink, anchor="mm")
            draw.text((c, c + 132), "ВЫПУЩ", font=fonts[22], fill=ink, anchor="mm")
        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(72, 78, 80), width=3)
            for off in (-18, 18):
                draw.line((c + off, c - 122, c + off, c + 122), fill=(166, 178, 158), width=4)
            draw.line((c - 58, c, c + 58, c), fill=(116, 124, 118), width=3)
            draw.polygon([(c, c - 128), (c - 10, c - 108), (c + 10, c - 108)], fill=ink)
        elif name == "Altitude":
            draw.rounded_rectangle((c + 56, c - 24, c + 144, c + 24), radius=7,
                                   fill=(28, 32, 34), outline=muted, width=3)
            draw.text((c + 100, c), "760", font=fonts[20], fill=ink, anchor="mm")

        if name in STATIC_POINTERS:
            pa = STATIC_POINTERS[name]
            px1, py1 = dial_pt(pa, 176)
            px0, py0 = dial_pt(pa + 180, 38)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(34, 38, 40), outline=ink, width=3)
        elif name == "Clock":
            for ang, r_l, w_l in ((306.0, 120, 10), (68.0, 168, 7), (18.0, 192, 3)):
                draw.line((c, c, *dial_pt(ang, r_l)), fill=ink, width=w_l)
            draw.ellipse((c - 13, c - 13, c + 13, c + 13), fill=(34, 38, 40), outline=ink, width=3)
            draw.ellipse((c - 48, c + 44, c + 48, c + 140), outline=muted, width=3)
            draw.line((c, c + 92, c + 20, c + 68), fill=ink, width=4)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    for name, (l1, l2, aspect, style) in YAK1_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        bg = (22, 24, 26)
        fg1, fg2, brd = (232, 238, 222), (178, 188, 176), (134, 144, 148)
        strip = Image.new("RGB", (w_px, h_px), bg)
        d = ImageDraw.Draw(strip)
        d.rounded_rectangle((8, 8, w_px - 8, h_px - 8), radius=12, outline=brd, width=5)
        for rx, ry in ((24, 24), (w_px - 24, 24), (24, h_px - 24), (w_px - 24, h_px - 24)):
            d.ellipse((rx - 7, ry - 7, rx + 7, ry + 7), fill=brd, outline=(14, 16, 18), width=2)
        f1 = fit_font(_load_pil_font, d, l1, max(20, int(h_px * 0.34)), w_px - 88)
        f2 = fit_font(_load_pil_font, d, l2, max(15, int(h_px * 0.23)), w_px - 88)
        d.text((w_px * 0.5, h_px * 0.32), l1, font=f1, fill=fg1, anchor="mm")
        d.line((34, h_px * 0.55, w_px - 34, h_px * 0.55), fill=brd, width=3)
        d.text((w_px * 0.5, h_px * 0.77), l2, font=f2, fill=fg2, anchor="mm")
        if aspect >= WIDE_STRIP_ASPECT:
            strip = wide_strip(_load_pil_font, (w_px, h_px), l1, l2, strip.getpixel((0, 0)), fg1, brd)
        paste_tile(slot, letterbox_square(strip, strip.getpixel((0, 0))))

    Path(path).parent.mkdir(parents=True, exist_ok=True)
    atlas.save(path)


def generate_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize seamless 512x512 Soviet VVS Yak-1 PBR surface maps (albedo, normal, ORM)."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(19411)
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

    # 1. Matte Crinkle Black Instrument Panel Enamel (#1d1f21)
    crinkle_h = 0.56 * _tile_noise(164) + 0.34 * _tile_noise(96) + 0.20 * _tile_noise(32)
    crinkle_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_albedo[..., 0] = np.clip(28 + crinkle_h * 20, 12, 52)
    crinkle_albedo[..., 1] = np.clip(31 + crinkle_h * 20, 14, 56)
    crinkle_albedo[..., 2] = np.clip(33 + crinkle_h * 20, 16, 58)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.4)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(174 + crinkle_h * 28, 134, 224)
    crinkle_orm[..., 2] = 22

    # 2. Authentic Soviet A-14 Steel-Grey / Blue-Grey Interior Enamel (#6c7680)
    a14_h = 0.24 * _tile_noise(128) + 0.46 * _tile_noise(36) + 0.30 * _tile_noise(12)
    a14_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    a14_albedo[..., 0] = np.clip(104 + a14_h * 18, 74, 136)
    a14_albedo[..., 1] = np.clip(114 + a14_h * 20, 82, 146)
    a14_albedo[..., 2] = np.clip(124 + a14_h * 20, 90, 156)
    a14_nrm = _height_to_normal(a14_h, 1.35)
    a14_orm = np.zeros((n, n, 3), dtype=np.uint8)
    a14_orm[..., 0] = 255
    a14_orm[..., 1] = np.clip(136 + a14_h * 24, 100, 178)
    a14_orm[..., 2] = 48

    # 3. Welded KhMA Tubular Steel Truss (satin A-14 steel-grey gleam)
    tube_h = 0.25 * _tile_noise(112) + 0.42 * _tile_noise(28)
    tube_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    tube_albedo[..., 0] = np.clip(106 + tube_h * 18, 76, 138)
    tube_albedo[..., 1] = np.clip(116 + tube_h * 20, 84, 148)
    tube_albedo[..., 2] = np.clip(126 + tube_h * 20, 92, 158)
    tube_nrm = _height_to_normal(tube_h, 1.15)
    tube_orm = np.zeros((n, n, 3), dtype=np.uint8)
    tube_orm[..., 0] = 255
    tube_orm[..., 1] = np.clip(112 + tube_h * 22, 80, 150)
    tube_orm[..., 2] = 78

    # 4. Matte Dark Anti-Glare Coaming & Canopy Framing (#262a2e)
    frame_h = 0.22 * _tile_noise(96) + 0.42 * _tile_noise(24)
    frame_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    frame_albedo[..., 0] = np.clip(38 + frame_h * 14, 22, 58)
    frame_albedo[..., 1] = np.clip(42 + frame_h * 15, 25, 62)
    frame_albedo[..., 2] = np.clip(46 + frame_h * 15, 28, 66)
    frame_nrm = _height_to_normal(frame_h, 1.30)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(144 + frame_h * 24, 108, 186)
    frame_orm[..., 2] = 44

    # 5. Painted Plywood & Fabric Interior Wall (A-14 over birch/linen)
    u = np.linspace(0, math.tau * 56.0, n, endpoint=False, dtype=np.float32)
    uu, vv = np.meshgrid(u, u)
    weave = 0.18 * np.sin(uu) * np.sin(vv)
    wall_h = weave + 0.42 * _tile_noise(48) + 0.25 * _tile_noise(16)
    wall_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    wall_albedo[..., 0] = np.clip(98 + wall_h * 18, 68, 130)
    wall_albedo[..., 1] = np.clip(108 + wall_h * 18, 78, 140)
    wall_albedo[..., 2] = np.clip(116 + wall_h * 18, 86, 148)
    wall_nrm = _height_to_normal(wall_h, 1.65)
    wall_orm = np.zeros((n, n, 3), dtype=np.uint8)
    wall_orm[..., 0] = 255
    wall_orm[..., 1] = np.clip(192 + wall_h * 20, 160, 228)
    wall_orm[..., 2] = 10

    # 6. Ribbed Matte Black Rubber
    yy = np.linspace(0, math.tau * 32.0, n, endpoint=False, dtype=np.float32)[:, None]
    rib_wave = np.sin(yy) * np.ones((1, n), dtype=np.float32) * 0.42
    rubber_h = rib_wave + 0.30 * _tile_noise(140) + 0.16 * _tile_noise(48)
    rubber_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    rubber_albedo[..., 0] = np.clip(27 + rubber_h * 12, 14, 44)
    rubber_albedo[..., 1] = np.clip(29 + rubber_h * 12, 15, 46)
    rubber_albedo[..., 2] = np.clip(30 + rubber_h * 12, 16, 48)
    rubber_nrm = _height_to_normal(rubber_h, 2.5)
    rubber_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rubber_orm[..., 0] = 255
    rubber_orm[..., 1] = np.clip(214 + rubber_h * 18, 180, 242)
    rubber_orm[..., 2] = 4

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_albedo, crinkle_nrm, crinkle_orm),
        ("a14", a14_albedo, a14_nrm, a14_orm),
        ("tubular", tube_albedo, tube_nrm, tube_orm),
        ("frame", frame_albedo, frame_nrm, frame_orm),
        ("wall", wall_albedo, wall_nrm, wall_orm),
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
    """Import yak1_lod0.glb once to extract its canopy and hull BVHs."""
    reset_scene()
    res = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in res:
        raise RuntimeError(f"Could not import {exterior_path}: {res}")

    required = ("Canopy", "CanopyHoodGlass", "RearCanopyGlass", "FuselageFront", "FuselageCenter", "FuselageRear")
    for name in required:
        if bpy.data.objects.get(name) is None:
            raise RuntimeError(f"Exterior {exterior_path} missing {name}")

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
        "canopy_bvh": make_bvh(("Canopy", "CanopyHoodGlass", "RearCanopyGlass")),
        "fuselage_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear")),
        "hull_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear", "Canopy", "CanopyHoodGlass", "RearCanopyGlass")),
    }


def fuselage_outer_x(y: float, z: float, fuse_bvh: BVHTree) -> float:
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((1.2, y, z)), Vector((-1.0, 0.0, 0.0)), 1.5)
    if hit is not None:
        return abs(hit.x)
    loc, _, _, _ = fuse_bvh.find_nearest(Vector((0.35, y, z)))
    return abs(loc.x) if loc is not None else 0.34


def fuselage_top_z(x: float, y: float, fuse_bvh: BVHTree) -> float | None:
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((x, y, 1.5)), Vector((0.0, 0.0, -1.0)), 1.5)
    return float(hit.z) if hit is not None else None


# ---------------------------------------------------------------------------
# Yak-1 Showcase Cockpit Builder Context
# ---------------------------------------------------------------------------


class Yak1ShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
        reset_scene()
        self.group = new_collection("HeroCockpit")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.atlas_objects: set[bpy.types.Object] = set()
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], str | None]] = []
        self.cards = CardRegistry()
        self.slots = ATLAS_SLOTS

        crinkle_alb, crinkle_nrm, crinkle_orm = surface_maps["crinkle"]
        a14_alb, a14_nrm, a14_orm = surface_maps["a14"]
        tubular_alb, tubular_nrm, tubular_orm = surface_maps["tubular"]
        frame_alb, frame_nrm, frame_orm = surface_maps["frame"]
        wall_alb, wall_nrm, wall_orm = surface_maps["wall"]
        rubber_alb, rubber_nrm, rubber_orm = surface_maps["rubber"]

        self.mat = {
            "panel_face": image_material("Yak1CockpitPanelFace", crinkle_alb, crinkle_nrm, uv_scale=4.5, orm_path=crinkle_orm),
            "panel": image_material("Yak1PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.5, orm_path=crinkle_orm),
            "blind": image_material("Yak1BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=5.2, orm_path=crinkle_orm),
            "paint": image_material("Yak1A14Paint", a14_alb, a14_nrm, uv_scale=2.4, orm_path=a14_orm),
            "tubular": image_material("Yak1A14Tubular", tubular_alb, tubular_nrm, uv_scale=3.0, orm_path=tubular_orm),
            "frame": image_material("Yak1CanopyFrame", frame_alb, frame_nrm, uv_scale=2.8, orm_path=frame_orm),
            "canopy": image_material("Yak1CanopyFramePaint", a14_alb, a14_nrm, uv_scale=2.8, orm_path=a14_orm),
            "wall": image_material("Yak1InteriorWall", wall_alb, wall_nrm, uv_scale=3.2, orm_path=wall_orm),
            "rubber": image_material("Yak1RibbedRubber", rubber_alb, rubber_nrm, uv_scale=5.2, orm_path=rubber_orm),
            "black": material("Yak1Bakelite", (.022, .022, .024), .36, .03),
            "bakelite_brown": material("Yak1BakeliteBrown", (.072, .036, .022), .42, .03),
            "steel": material("Yak1Steel", (.28, .30, .32), .34, .82),
            "alloy": material("Yak1Alloy", (.48, .50, .52), .30, .86),
            "zinc": material("Yak1Fasteners", (.30, .31, .32), .40, .68),
            "brass": material("Yak1Brass", (.42, .27, .082), .34, .84),
            "copper": material("Yak1Copper", (.46, .20, .095), .38, .80),
            "red": material("Yak1Red", (.48, .036, .020), .40, .05),
            "yellow": material("Yak1Yellow", (.74, .48, .030), .44, .02),
            "green": material("Yak1Green", (.05, .34, .12), .42, .04),
            "blue": material("Yak1OxygenBlue", (.06, .18, .42), .42, .06),
            "armour_edge": material("Yak1ArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "refl_edge": material("Yak1ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "leather": material("Yak1Leather", (.048, .030, .020), .70, .0),
            "webbing": material("Yak1Webbing", (.28, .25, .15), .88, .0, double_sided=True),
            "ink": material("Yak1Needle", (.84, .88, .72), .52, .04),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("Yak1DialAtlas", atlas_path, roughness=.66, metallic=.04),
        }
        for key, mat in self.mat.items():
            if key in {"glass", "armour_edge", "refl_edge", "dial"}:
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
        spec = YAK1_PLACARDS.get(slot_key)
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

    def slab(self, name: str, outline, thickness, mat_key: str):
        n = len(outline)
        faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
        faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
        verts = [tuple(p) for p in outline] + [tuple(p + thickness) for p in outline]
        return self.mesh(name, verts, faces, mat_key)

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
                    corner += p + q - d * (q.dot(mitre) / (denom if abs(denom) > 1e-4 else 1.0))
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
    def circle(r: float, y: float = 0.0, segments: int = 32):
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
        obj = self.card(name, corners, [(0, 1, 2, 3)], "dial", kind="card")
        corner_uvs = self.placard_uv_map(slot_key)
        set_card_uvs(obj, lambda vi: self.uv(slot_key, *corner_uvs[vi]))
        self.atlas_objects.add(obj)
        return obj

    def placard_front(self, key: str, x: float, y: float, z: float, w: float, h: float, tilt_deg: float = 0.0):
        self.box(f"{key} backing", (x, y + .0024, z), (w + .004, .0034, h + .004), "steel", .0008,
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
        self.box(f"{key} plate", (x - nx * .0022, y, z), (.0036, len_y + .004, h_z + .004), "steel", .0008)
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

    def face_oriented(self, name: str, ctr, r: float, normal_vec, up_vec, tile: str | None = None):
        n = Vector(normal_vec).normalized()
        up = Vector(up_vec)
        up = (up - n * up.dot(n)).normalized()
        right = up.cross(n).normalized()
        if right.cross(up).dot(n) < 0:
            right = -right
        c_v = Vector(ctr)
        segs = 32
        verts = [
            tuple(c_v + (right * math.cos(math.tau * i / segs) + up * math.sin(math.tau * i / segs)) * r)
            for i in range(segs)
        ]
        obj = self.card(name, verts, [tuple(range(segs))], "dial" if tile else "glass")
        uv = obj.data.uv_layers.new(name="UVMap").data
        for loop in obj.data.loops:
            a = math.tau * loop.vertex_index / segs
            u, v = .5 + .5 * math.cos(a), .5 + .5 * math.sin(a)
            uv[loop.index].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def needle(self, name: str, xyz, r: float, width: float = .0014):
        outline = [(-width, -.22 * r), (width, -.22 * r), (width, .54 * r),
                   (0, .93 * r), (-width, .54 * r)]
        obj = self.card(name, [(x, 0, z) for x, z in outline], [tuple(range(len(outline)))], "ink")
        obj.location = xyz
        self.live.append(obj)
        return obj

    def knob_sculpted(self, name: str, cx: float, cy: float, cz: float, rx: float, ry: float, rz: float, mat_key: str):
        n_u, n_v = 16, 8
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
            (1.12, .004), (1.12, -.005), (1.08, -.0092), (1.04, -.0122),
            (.99, -.0132), (.92, -.0090), (.88, -.003),
        ]
        n = 32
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
        self.covers.append(self.face(f"{name} glass", (x, y - .0140, z), .89 * r))
        for dx in (-.79, .79):
            for dz in (-.78, .78):
                self.screw((x + dx * r, y - .004, z + dz * r), .0018)
        if action == "horizon":
            self.live.append(self.face("HorizonBall", (x, y - .008, z), .77 * r))
        elif action == "card":
            self.live.append(self.face("DirectionCard", (x, y - .008, z), .78 * r, "Compass"))
            self.box("Lubber index", (x, y - .0112, z + r * .68), (.0020, .003, .008), "ink", .0004)
        elif action:
            self.needle("Needle" + name, (x, y - .010, z), .89 * r)
            self.disk("Pointer boss", (x, y - .0115, z), .0030, .0022, "black", 14)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Yak1DialAtlas"), -1)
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
        dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == "Yak1DialAtlas"), -1)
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
            for pt in parts:
                bpy.context.view_layer.objects.active = pt
                for mod in list(pt.modifiers):
                    bpy.ops.object.modifier_apply(modifier=mod.name)
                pt.data.transform(pt.matrix_world)
                pt.matrix_world.identity()
                pt.data.update()
            pivot_vec = Vector(pivot)
            joined = join_cockpit_meshes(node_name, parts, self.group)
            joined.data.name = node_name
            for v in joined.data.vertices:
                v.co = v.co - pivot_vec
            joined.data.update()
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
        print(f"[yak1-cockpit] {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Yak-1 Cockpit Tub, Welded KhMA Tubular Steel Truss, Seat, 8 mm Steel Head
# Armour Plate, Rudder Pedals & Curved Control Column
# ---------------------------------------------------------------------------

PANEL_Y = 0.015
PANEL_XZ = [
    (-.288, .260), (.288, .260), (.294, .380), (.278, .482),
    (.225, .538), (.135, .568), (-.135, .568), (-.225, .538),
    (-.278, .482), (-.294, .380),
]

SEAT_ARMOUR_Y = -0.800
ARMOUR_XZ = [
    (-.205, .210), (.205, .210), (.212, .510),
    (.132, .565), (.106, .715), (-.106, .715), (-.132, .565),
    (-.212, .510),
]


def build_tub_and_spaceframe(c: Yak1ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh = ext["canopy_bvh"]

    # Cockpit cavity spans y in [-1.245, +0.310] strictly inside fuselage hull
    ys = [-1.245 + i * (0.310 - (-1.245)) / 36 for i in range(37)]

    def quarter_sill_x(y: float) -> float:
        y_c = max(CANOPY_REAR_END_Y, min(CANOPY_WS_FOOT_Y, y))
        if y_c >= CANOPY_WS_BOW_Y:
            th = max(0.0, min(1.0, (CANOPY_WS_FOOT_Y - y_c) / (CANOPY_WS_FOOT_Y - CANOPY_WS_BOW_Y)))
            return CANOPY_ARMOUR_BOT_X + (0.348 - CANOPY_ARMOUR_BOT_X) * (th ** 0.72)
        return canopy_half_width(y_c)

    def tub_wall_x(y: float, z: float, inset: float = 0.036) -> float:
        ox = fuselage_outer_x(y, max(-0.08, min(0.49, z)), fuse_bvh)
        cw = quarter_sill_x(y)
        limit = ox - inset
        if z > 0.35:
            t_hi = min(1.0, (z - 0.35) / 0.16)
            cw_cap = cw - 0.020 * t_hi - 0.012
            limit = min(limit, cw_cap)
        if y < -0.92:
            limit = min(limit, cw - 0.018)
        return min(0.355, max(0.12, limit))

    def tub_ring(y: float) -> list[tuple[float, float, float]]:
        z_top = canopy_sill_z(max(CANOPY_REAR_END_Y, min(CANOPY_WS_FOOT_Y, y))) - 0.014
        z_bot = -0.065
        zs = [-0.045, 0.060, 0.175, 0.295, 0.400, z_top]
        sb = [(0.0, y, z_bot)]
        for z in zs:
            ins = 0.044 if (y < -1.10 or y > 0.18) else 0.036
            x = tub_wall_x(y, z, inset=ins)
            sb.append((x, y, z))
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        return port + sb

    # Continuous A-14 painted interior sidewall liner closing cabin watertight
    c.skin("Painted cockpit sidewall", [tub_ring(y) for y in ys], "wall", thickness=0.005, smooth=True)

    # Forward engine firewall (y=+0.298) & aft fuselage bulkhead (y=-1.235)
    fwd_ring = tub_ring(0.298)
    c.plate("Forward engine firewall", [(p[0] * 0.996, min(p[2], 0.515)) for p in fwd_ring], 0.298, .016, "paint", .002)
    aft_ring = tub_ring(-1.235)
    c.plate("Aft fuselage bulkhead", [(p[0] * 0.96, min(p[2], 0.500)) for p in aft_ring], -1.238, .014, "paint", .002)

    # Continuous cockpit sill coaming bridging Painted cockpit sidewall up and out into
    # Sliding rail web / Windscreen quarter sill / Rear roof side (seals sidewall-to-sill gap).
    sill_ys = [-1.220 + i * (CANOPY_WS_FOOT_Y - 0.002 - (-1.220)) / 32.0 for i in range(33)]
    for side in (-1, 1):
        s_in, s_mid, s_out = [], [], []
        for sy in sill_ys:
            z_s = canopy_sill_z(max(CANOPY_REAR_END_Y, min(CANOPY_WS_FOOT_Y, sy)))
            ins = 0.044 if (sy < -1.10 or sy > 0.18) else 0.036
            x_wall = tub_wall_x(sy, z_s - 0.014, inset=ins)
            ox_sill = fuselage_outer_x(sy, min(0.49, z_s - 0.004), fuse_bvh) - 0.007
            x_sill = min(quarter_sill_x(sy) - 0.002, ox_sill)
            x_sill = max(x_wall + 0.004, x_sill)
            s_in.append((side * (x_wall - 0.004), sy, z_s - 0.020))
            s_mid.append((side * (0.5 * (x_wall + x_sill)), sy, z_s + 0.005))
            s_out.append((side * x_sill, sy, z_s + 0.009))
        c.skin(
            "Cockpit sill coaming",
            [s_in, s_mid, s_out] if side > 0 else [s_out, s_mid, s_in],
            "paint", thickness=0.005, smooth=True,
        )

    # Dark structural belly floor liner (zero ground/light leaks)
    floor_rings = []
    for y in ys[1:-1]:
        w = max(0.22, tub_wall_x(y, -0.02, inset=0.030))
        floor_rings.append([(-w, y, -0.042), (0.0, y, -0.048), (w, y, -0.042)])
    c.skin("Belly structural liner", floor_rings, "frame", thickness=0.006, smooth=False)

    # Yak-1 welded KhMA tubular-steel floor girder & ribbed alloy heel footboards
    for fy in (-0.96, -0.70, -0.44, -0.18, 0.08, 0.26):
        fw = tub_wall_x(fy, -0.015, inset=0.034)
        c.rod("Floor tubular crossbeam", (-fw, fy, -0.018), (fw, fy, -0.018), .011, "tubular", 14)
    c.rod("Floor centre keel tube", (0.0, -0.98, -0.018), (0.0, 0.29, -0.018), .013, "tubular", 16)

    for side in (-1, 1):
        c.box("Heel trough base", (side * .128, -.120, .000), (.122, .520, .014), "paint", .003)
        for wall_s in (-1, 1):
            c.box("Heel trough lip", (side * .128 + wall_s * .058, -.120, .015), (.008, .505, .022), "paint", .002)
        for i in range(4):
            c.box("Tread serration", (side * .128 + (i - 1.5) * .024, -.120, .008), (.0045, .495, .004), "paint", .001)

    # Forward Anti-Glare Coaming Deck sealing y in [PANEL_Y+0.012, CANOPY_WS_FOOT_Y] forward to ArmourPane foot
    cowl_ys = [PANEL_Y + 0.012 + i * (CANOPY_WS_FOOT_Y - 0.002 - (PANEL_Y + 0.012)) / 14.0 for i in range(15)]
    cowl_rings = []
    for cy in cowl_ys:
        z_s = canopy_sill_z(min(CANOPY_WS_FOOT_Y, cy))
        ox_c = fuselage_outer_x(cy, 0.48, fuse_bvh) - 0.012
        w_out = min(ox_c, quarter_sill_x(cy) - 0.004)
        row = []
        for k in range(17):
            u = -1.0 + 2.0 * k / 16.0
            cx = u * w_out
            t_y = max(0.0, (cy - (PANEL_Y + 0.012)) / max(1e-4, CANOPY_WS_FOOT_Y - 0.002 - (PANEL_Y + 0.012)))
            center_z = 0.566 - 0.008 * t_y
            shoulder_drop = (abs(u) ** 1.8) * max(0.0, center_z - (z_s + 0.002))
            cz = center_z - shoulder_drop
            h_can, _, _, _ = canopy_bvh.ray_cast(Vector((cx, cy, 0.35)), Vector((0.0, 0.0, 1.0)), 1.0)
            if h_can is not None:
                cz = min(cz, h_can.z - 0.007)
            ft = fuselage_top_z(cx, cy, fuse_bvh)
            if ft is not None:
                cz = min(cz, ft - 0.010)
            cz = max(z_s - 0.002, cz)
            row.append((cx, cy, cz))
        cowl_rings.append(row)
    c.skin("Forward anti-glare cowl deck", cowl_rings, "frame", thickness=0.005, smooth=True)

    # Side forward cheek panels closing space between instrument panel (y=PANEL_Y) and curved hull wall
    # Top row reaches cleanly into Cockpit sill coaming & Forward anti-glare cowl deck without rising above the sill.
    z_sill_panel = canopy_sill_z(PANEL_Y) + 0.002
    for side in (-1, 1):
        cheek_zs = [0.060, 0.160, 0.260, 0.350, 0.420, z_sill_panel]
        pxs = [0.160, 0.210, 0.275, 0.282, 0.278, 0.260]
        c_rows = []
        for z_c, px in zip(cheek_zs, pxs):
            wx = max(px + 0.012, min(quarter_sill_x(PANEL_Y) - 0.004, fuselage_outer_x(PANEL_Y, min(z_c, 0.49), fuse_bvh) - 0.012))
            p_in = (side * px, PANEL_Y + 0.002, z_c)
            p_out = (side * wx, PANEL_Y + 0.002, z_c)
            c_rows.append([p_in, p_out] if side > 0 else [p_out, p_in])
        c.skin("Forward panel side cheek", c_rows, "paint", thickness=0.006, smooth=False)

    # Rear radio / equipment shelf behind seat (y in [-1.245, -0.770]) closing aft razorback bay
    aft_ys = [-1.245 + i * (-0.770 - (-1.245)) / 18.0 for i in range(19)]
    aft_rings = []
    for ay in aft_ys:
        z_s = canopy_sill_z(ay) - 0.002
        hw = min(tub_wall_x(ay, 0.46, inset=0.016), canopy_half_width(ay) - 0.004)
        row = []
        for k in range(9):
            u = -1.0 + 2.0 * k / 8.0
            row.append((u * hw, ay, z_s + 0.012 * (1.0 - u * u)))
        aft_rings.append(row)
    c.skin("Aft radio equipment deck", aft_rings, "paint", thickness=0.006, smooth=True)
    z_rsi_deck = canopy_sill_z(-1.02) + 0.006
    z_bat_deck = canopy_sill_z(-1.17) + 0.006
    c.box("RSI-4 radio chassis", (0.0, -1.02, z_rsi_deck + 0.042), (.22, .18, .084), "frame", .006)
    c.box("Rear battery box", (0.0, -1.17, z_bat_deck + 0.028), (.16, .11, .056), "black", .004)

    # Welded KhMA Tubular-Steel Warren Truss along both sidewalls (signature Yak-1 structure)
    truss_ys = [-0.98, -0.72, -0.46, -0.20, 0.010]

    def truss_x(y: float, z: float) -> float:
        return min(0.308, tub_wall_x(y, z, inset=0.032))

    for side in (-1, 1):
        for z_lon, rad in ((0.405, 0.0110), (0.025, 0.0125)):
            pts = [(side * truss_x(y, z_lon), y, z_lon) for y in truss_ys]
            c.tube("Yak tubular longeron", pts, rad, "tubular", 3)
            for px, py, pz in pts:
                ox = side * (tub_wall_x(py, pz, inset=0.020) - 0.002)
                c.rod("Longeron wall bracket", (px, py, pz), (ox, py, pz), .0075, "paint", 10)

        for i, y_st in enumerate(truss_ys):
            x_hi = side * truss_x(y_st, 0.405)
            x_lo = side * truss_x(y_st, 0.025)
            c.rod("Yak vertical truss strut", (x_lo, y_st, 0.025), (x_hi, y_st, 0.405), .0095, "tubular", 12)
            if i < len(truss_ys) - 1:
                y_nx = truss_ys[i + 1]
                (z0, z1) = (0.025, 0.405) if i % 2 == 0 else (0.405, 0.025)
                c.rod("Yak diagonal truss", (side * truss_x(y_st, z0), y_st, z0),
                      (side * truss_x(y_nx, z1), y_nx, z1), .0085, "tubular", 12)

        # Inner sill coaming cap capping wall to canopy sill track
        sill_in, sill_out = [], []
        for y in ys[2:-2:2]:
            z_s = canopy_sill_z(max(CANOPY_REAR_END_Y, min(CANOPY_WS_FOOT_Y, y)))
            x_out = min(tub_wall_x(y, 0.45, inset=0.032), quarter_sill_x(y) - 0.018)
            sill_in.append((side * (x_out - 0.022), y, z_s - 0.014))
            sill_out.append((side * x_out, y, z_s - 0.008))
        c.skin("Cockpit sill coaming", [sill_in, sill_out] if side > 0 else [sill_out, sill_in],
               "canopy", thickness=0.006, smooth=False)

        # Clipped pneumatic/fuel/electrical pipes along lower flank
        for j, mat_l in enumerate(("brass", "copper", "rubber")):
            z_l = 0.145 + j * 0.022
            pts_l = [(side * (tub_wall_x(yl, z_l, inset=0.028) - 0.002), yl, z_l) for yl in truss_ys]
            c.tube("Clipped fluid and wiring line", pts_l, .0038, mat_l, 2)
            for yl in (-0.72, -0.46, -0.20):
                wx_c = tub_wall_x(yl, z_l, inset=0.024)
                c.rod("Pipe wall clip", (side * (wx_c - 0.012), yl, z_l), (side * (wx_c + 0.004), yl, z_l), .0045, "steel", 8)

        # Animated VVS Cast-Alloy Rudder Pedals
        px = side * 0.128
        ped_parts = [
            c.strip("Rudder hanger arm L", (px - .034, .110, .240), (px - .034, .088, .042), .011, .012, "steel"),
            c.strip("Rudder hanger arm R", (px + .034, .110, .240), (px + .034, .088, .042), .011, .012, "steel"),
            c.box("Rudder foot plate", (px, .082, .085), (.084, .018, .095), "alloy", .004),
            c.tube("Pedal toe stirrup", [
                (px - .038, .082, .115), (px - .030, .045, .120),
                (px + .030, .045, .120), (px + .038, .082, .115),
            ], .0045, "steel", 3),
            c.rod("Rudder push rod", (px, .088, .105), (px, .305, .105), .008, "steel", 12),
        ]
        c.animated_specs.append(("RudderPedalLeft" if side < 0 else "RudderPedalRight", ped_parts, (px, .110, .240), None))

    # Overhead rudder crossbar bolted into port/stbd sidewalls
    join_meshes("Rudder crossbar assembly", [
        c.rod("Rudder overhead crossbar", (-tub_wall_x(0.110, 0.240, inset=0.032), .110, .240),
              (tub_wall_x(0.110, 0.240, inset=0.032), .110, .240), .013, "tubular", 16),
        c.rod("Rudder adjuster spindle", (0.0, .110, -.018), (0.0, .110, .244), .011, "steel", 14),
    ], c.group)

    # Pressed-alloy Early Yak-1 Seat + 8 mm Steel Back & Head Armour Plate + Leather Headrest
    y_arm = SEAT_ARMOUR_Y
    c.plate("Seat back armour", ARMOUR_XZ, y_arm, .012, "paint", .003)
    for side in (-1, 1):
        c.rod("Seat armour rear brace", (side * .175, y_arm, .480), (side * .185, -1.030, .500), .011, "tubular", 12)
        c.rod("Head armour A-brace", (side * .092, y_arm, .685), (side * .125, -1.040, .500), .010, "tubular", 12)
        c.strip("Seat armour side gusset", (side * .198, y_arm + .006, .340),
                (side * tub_wall_x(y_arm + .006, .340, inset=0.020), y_arm + .006, .340), .020, .018, "paint")
        c.rod("Seat guide rail", (side * .175, y_arm + .028, -.018), (side * .175, y_arm + .028, .500), .010, "steel", 14)

    # Stitched brown leather pilot headrest pad bolted to the 8 mm steel head armour plate
    c.box("Headrest mounting plate", (0.0, y_arm + .018, .645), (.168, .014, .115), "frame", .003)
    c.box("Headrest leather pad", (0.0, y_arm + .038, .648), (.162, .042, .108), "leather", .014, smooth=True)

    # Seat pan, parachute cushion, seat back, and 4-strap VVS canvas harness
    c.box("Seat pan", (0.0, -.595, .105), (.370, .325, .050), "paint", .020)
    c.box("Seat cushion", (0.0, -.590, .142), (.318, .275, .042), "leather", .016, smooth=True)
    c.box("Seat back", (0.0, -.745, .325), (.345, .045, .385), "paint", .018, (.11, 0, 0))
    for side in (-1, 1):
        c.box("Seat side lip", (side * .172, -.590, .165), (.030, .295, .096), "paint", .012)
        c.box("Harness slot bracket", (side * .068, y_arm + .006, .455), (.052, .028, .028), "steel", .003)
        web = [(side * .068, y, z) for y, z in
               ((-.800, .445), (-.785, .488), (-.764, .512), (-.740, .506))]
        web += [
            (side * (.070 - .042 * t), -.732 + .182 * t, .498 - .346 * t - .014 * math.sin(math.pi * t))
            for t in (i / 14 for i in range(1, 15))
        ]
        c.skin("VVS shoulder harness", [[(x - .018, y, z), (x, y + .003, z + .004), (x + .018, y, z)]
                                        for x, y, z in web], "webbing", .004)
    c.disk("Harness buckle", (0.0, -.548, .156), .024, .016, "steel", 18, (0, 0, 1))

    # Animated Yak-1 Curved Control Column (`ControlColumn`) with ShVAK + ShKAS triggers & brake lever
    join_meshes("Control column pivot fork", [
        c.box("Control column floor base", (0.0, -.330, -.005), (.140, .140, .028), "paint", .004),
        c.box("Column pivot lug L", (-.030, -.330, .016), (.018, .048, .050), "steel", .003),
        c.box("Column pivot lug R", (.030, -.330, .016), (.018, .048, .050), "steel", .003),
        c.rod("Column pivot bolt", (-.046, -.330, .020), (.046, -.330, .020), .009, "steel", 14),
    ], c.group)

    col_parts = [
        c.tube("Control column shaft", [
            (0.0, -.330, .020), (0.0, -.320, .135), (0.0, -.295, .250), (0.0, -.282, .345),
        ], .0155, "tubular", 4),
        c.tube("Yak stick handle", [
            (0.0, -.282, .335), (0.0, -.276, .395), (0.0, -.282, .455),
        ], .0185, "rubber", 4),
        c.box("Stick gun head", (0.0, -.280, .462), (.038, .042, .026), "black", .005),
        c.disk("ShVAK cannon trigger", (0.0, -.260, .468), .0075, .012, "red", 14, (0, 1, 0)),
        c.disk("ShKAS MG trigger", (.012, -.260, .448), .0065, .010, "steel", 12, (0, 1, 0)),
        c.tube("Pneumatic brake lever", [
            (0.0, -.264, .418), (.004, -.246, .392), (.002, -.248, .352), (0.0, -.266, .340),
        ], .0042, "alloy", 3),
    ]
    c.animated_specs.append(("ControlColumn", col_parts, (0.0, -.330, .020), None))


# ---------------------------------------------------------------------------
# Early Yak-1 Framed Razorback Canopy & 64 mm Armoured Windscreen
# ---------------------------------------------------------------------------


def build_canopy(c: Yak1ShowcaseCockpit) -> None:
    def glass_inward(d: Vector) -> Vector:
        return Vector((-d.z, 0.0, d.x)).normalized()

    # 1. Flat 64 mm Armoured Windscreen (`ArmourPane`), same contract as the exterior (yak1_canopy_shape.py)
    arm_bl = Vector((-CANOPY_ARMOUR_BOT_X, CANOPY_WS_FOOT_Y, CANOPY_ARMOUR_BOT_Z))
    arm_br = Vector((+CANOPY_ARMOUR_BOT_X, CANOPY_WS_FOOT_Y, CANOPY_ARMOUR_BOT_Z))
    arm_tr = Vector((+CANOPY_ARMOUR_TOP_X, CANOPY_WS_BOW_Y, CANOPY_ARMOUR_TOP_Z))
    arm_tl = Vector((-CANOPY_ARMOUR_TOP_X, CANOPY_WS_BOW_Y, CANOPY_ARMOUR_TOP_Z))
    arm_corners = [arm_bl, arm_br, arm_tr, arm_tl]
    c.pane("ArmourPane", [tuple(p) for p in arm_corners])
    pane_n = (arm_br - arm_bl).cross(arm_tr - arm_bl).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n  # points aft/inward toward pilot

    # Laminated 64 mm bulletproof glass tinted green edge surround
    arm_back = [tuple(p + pane_n * 0.018) for p in arm_corners]
    c.mesh("ArmourEdge", [*[tuple(p) for p in arm_corners], *arm_back],
           [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "armour_edge", smooth=False)

    # 2. Curved Side Quarter Panes (`QuarterPanes`) connecting armour posts to front bow
    q_objs = []
    for sign, sfx in ((-1.0, "L"), (+1.0, "R")):
        grid = [[tuple(quarter_pane(sign, h / 6, v / 8)) for v in range(9)] for h in range(7)]
        q_objs.append(c.skin(f"Windscreen quarter {sfx}", grid, "glass", smooth=True))
    c.live.append(join_meshes("QuarterPanes", q_objs, c.group))

    # 3. Sliding hood in one piece, and a D window per side in the solid rear roof
    hood_ys = [CANOPY_WS_BOW_Y + (CANOPY_HOOD_REAR_Y - CANOPY_WS_BOW_Y) * k / 10.0 for k in range(11)]
    hood_rings = [[tuple(p) for p in canopy_arch_points(y, 19)] for y in hood_ys]
    win_y, win_z = (sum(p[i] for p in REAR_WINDOW) / len(REAR_WINDOW) for i in (0, 1))
    outline = [*REAR_WINDOW, REAR_WINDOW[0]]
    dense_win = [
        (a[0] + (b[0] - a[0]) * t / 3, a[1] + (b[1] - a[1]) * t / 3)
        for a, b in zip(outline, outline[1:]) for t in range(3)
    ]
    win_ring = [*dense_win, dense_win[0]]
    live = [c.skin("Sliding hood glazing", hood_rings, "glass", smooth=True)]
    for sign, sfx in ((-1.0, "L"), (+1.0, "R")):
        live.append(c.skin(f"Rear window glazing {sfx}", [
            [tuple(rear_surface(win_y + (y - win_y) * k, win_z + (z - win_z) * k, sign)) for y, z in win_ring]
            for k in (0.0, 0.5, 1.0)], "glass", smooth=True))
    c.live.append(join_meshes("HoodPane", live, c.group))

    # Inside of the solid rear roof: a panel round each window, up to the crown strip.
    def roof_top(y: float) -> float:
        return canopy_crown_z(y) - 0.032

    def roof_edge(y: float, z: float) -> tuple[float, float]:
        """From the window centre through (y, z) to the edge of the side panel."""
        lo, hi = 1.0, 6.0
        for _ in range(24):
            k = (lo + hi) * 0.5
            yy, zz = win_y + (y - win_y) * k, win_z + (z - win_z) * k
            inside = CANOPY_REAR_END_Y < yy < CANOPY_HOOD_REAR_Y + 0.005 and (canopy_sill_z(yy) - 0.006) < zz < roof_top(yy)
            lo, hi = (k, hi) if inside else (lo, k)
        return win_y + (y - win_y) * lo, win_z + (z - win_z) * lo

    outer_pts = [roof_edge(y, z) for y, z in dense_win]
    # Snap the four closest outer boundary vertices to the panel corners so the roof is closed there,
    # while keeping the inner window perimeter strictly on REAR_WINDOW (matching Rear window glazing).
    for cy, cz in ((CANOPY_HOOD_REAR_Y + 0.005, canopy_sill_z(CANOPY_HOOD_REAR_Y) - 0.006),
                   (CANOPY_HOOD_REAR_Y + 0.005, roof_top(CANOPY_HOOD_REAR_Y)),
                   (CANOPY_REAR_END_Y, canopy_sill_z(CANOPY_REAR_END_Y) - 0.006),
                   (CANOPY_REAR_END_Y, roof_top(CANOPY_REAR_END_Y))):
        want = math.atan2(cz - win_z, cy - win_y)
        i = min(range(len(dense_win)), key=lambda k: abs(math.remainder(math.atan2(dense_win[k][1] - win_z, dense_win[k][0] - win_y) - want, math.tau)))
        outer_pts[i] = (cy, cz)
    outer_ring = [*outer_pts, outer_pts[0]]
    for sign, sfx in ((-1.0, "L"), (+1.0, "R")):
        rings = []
        for t in (0.0, 0.33, 0.66, 1.0):
            row = []
            for (y, z), (ey, ez) in zip(win_ring, outer_ring):
                q = rear_surface(y + (ey - y) * t, z + (ez - z) * t, sign)
                row.append((q.x - sign * 0.0040, q.y, q.z))
            rings.append(row)
        c.skin(f"Rear roof side {sfx}", rings, "canopy", thickness=0.003, smooth=True)
        c.mitred_bar(f"Rear window rim {sfx}", [rear_surface(y, z, sign) for y, z in dense_win],
                     [(-0.004, 0.0005), (0.010, 0.0012), (0.010, 0.007), (0.008, 0.009), (-0.002, 0.009), (-0.004, 0.007)],
                     lambda _d, n=sign: Vector((-n, 0.0, -0.35)).normalized(), "canopy",
                     closed=True, outward_from=rear_surface(win_y, win_z, sign))
    crown = []
    for k in range(9):
        y = CANOPY_HOOD_REAR_Y + (CANOPY_REAR_END_Y - CANOPY_HOOD_REAR_Y) * k / 8.0
        a, b = rear_surface(y, roof_top(y) - 0.012, -1.0), rear_surface(y, roof_top(y) - 0.012, 1.0)
        mid = [p for p in canopy_arch_points(y, 41) if a.x < p.x < b.x and p.z > a.z]
        n = 13
        pts = [a, *mid, b]
        row = []
        for j in range(n):
            u = j / (n - 1) * (len(pts) - 1)
            i = min(int(u), len(pts) - 2)
            q = pts[i].lerp(pts[i + 1], u - i)
            row.append((q.x, q.y, q.z - 0.005))
        crown.append(row)
    c.skin("Rear roof crown", crown, "canopy", thickness=0.003, smooth=True)

    # 4. Crisp Mitred Interior Canopy Frames hugging the glass (< 10 mm fit)
    def tee(flange: float, web: float, depth: float) -> list[tuple[float, float]]:
        f, w = flange * 0.5, web * 0.5
        return [
            (-f, 0.0005), (f, 0.0005), (f, 0.0028), (w + 0.0018, 0.0040),
            (w, depth - 0.0015), (w - 0.0015, depth), (-w + 0.0015, depth), (-w, depth - 0.0015),
            (-w - 0.0018, 0.0040), (-f, 0.0028),
        ]

    main_sec = tee(0.030, 0.013, 0.015)
    sill_sec = tee(0.026, 0.014, 0.013)

    shadows = []
    for b_y, b_sec, b_name in (
        (CANOPY_WS_BOW_Y, main_sec, "Hood bow front"),
        (CANOPY_HOOD_REAR_Y, main_sec, "Hood bow rear"),
    ):
        pts = list(reversed(canopy_arch_points(b_y, 19)))
        c.mitred_bar(b_name, pts, b_sec, glass_inward, "canopy")
        shadows.append(c.tube("Canopy bow shadow", [tuple(p) for p in pts], .005, "canopy", 2))

    hood_arch = [canopy_arch_points(y, 19) for y in hood_ys]
    for side_idx, s_sign, name in ((0, -1.0, "Sliding rail web L"), (18, +1.0, "Sliding rail web R")):
        inw = Vector((-s_sign, 0.0, 0.0))
        c.mitred_bar(name, [r[side_idx] for r in hood_arch], sill_sec, lambda _d, n=inw: n, "canopy")

    # Windscreen quarter sill rails
    for sign, sfx in ((-1.0, "L"), (+1.0, "R")):
        q_sill = [quarter_pane(sign, k / 6.0, 0.0) for k in range(7)]
        c.mitred_bar(f"Windscreen quarter sill {sfx}", q_sill, sill_sec,
                     lambda _d, s=sign: Vector((-s, 0.0, 0.0)), "canopy")

    # Closed mitred steel rebate frame fully enclosing the 64 mm flat armoured windscreen
    centre = sum(arm_corners, Vector()) / 4.0
    screen_sec = [
        (-0.011, 0.0005), (0.002, 0.0005), (0.002, 0.015), (0.000, 0.017),
        (-0.009, 0.017), (-0.010, 0.015), (-0.010, 0.005), (-0.011, 0.0038),
    ]
    c.mitred_bar("Windscreen frame", arm_corners, screen_sec, lambda _d: pane_n, "canopy",
                 closed=True, outward_from=centre)
    shadows.append(c.tube("Windscreen shadow", [tuple(p) for p in arm_corners + [arm_corners[0]]], .005, "canopy", 2))
    c.live.append(join_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# VVS Metric Instrument Panel, KI-11 Compass & PBP-1 Reflector Sight
# ---------------------------------------------------------------------------


def build_panel_and_sight(c: Yak1ShowcaseCockpit) -> None:
    py = PANEL_Y

    # 1. Main Instrument Panel Carrier + 1-sided Crinkle Panel Face (`Yak1CockpitPanelFace`)
    c.plate("Instrument panel carrier", PANEL_XZ, py, .020, "panel", .004)
    face_verts = [(x, py - 0.003 + (z - .260) * 0.165, z) for x, z in PANEL_XZ]
    c.mesh("Instrument panel face", face_verts, [tuple(range(len(PANEL_XZ)))], "panel_face")

    # Matte black rolled anti-glare coaming lip along top edge of instrument panel
    brow = [(x, py - .009, z + .004) for x, z in PANEL_XZ[2:]]
    c.tube("Padded rolled brow", brow, .0095, "rubber", 4)

    # Under-panel structural cross tube
    c.rod("Under-panel cross tube", (-.284, py - .020, .265), (.284, py - .020, .265), .009, "tubular", 14)

    # 2. Raised Shock-Mounted VVS 6-Pack Blind-Flying Panel
    blind_xz = [(-.132, .388), (.132, .388), (.132, .546), (.114, .560), (-.114, .560), (-.132, .546)]
    c.plate("Shock-mounted blind-flying panel", blind_xz, py - .016, .016, "blind", .004)
    for x, z in ((-.120, .398), (.120, .398), (.106, .550), (-.106, .550)):
        c.disk("Resilient mounting washer", (x, py - .019, z), .0060, .005, "rubber", 14)
        c.screw((x, py - .023, z), .0024)

    # 3. Full VVS Yak-1 / Klimov M-105PA Unobstructed 16-Gauge Metric Suite
    gauges = (
        # Center VVS 6-Pack (y = py - 0.020)
        ("Airspeed", -.086, .512, .032, "needle", "black"),
        ("Horizon", 0.000, .516, .035, "horizon", "black"),
        ("Climb", .086, .512, .032, "needle", "black"),
        ("Altitude", -.086, .432, .032, "needle", "black"),
        ("Direction", 0.000, .432, .033, "card", "black"),
        ("Turn", .086, .432, .032, "needle", "black"),
        # Port Wing: AChS-1 clock, KPA-3 oxygen, pneumatic air, 408 L fuel
        ("Clock", -.212, .446, .021, None, "black"),
        ("OxygenSupply", -.166, .400, .021, None, "black"),
        ("AirPressure", -.214, .374, .020, None, "black"),
        ("Fuel", -.156, .326, .024, "needle", "black"),
        # Starboard Wing: Klimov M-105PA RPM, Boost, Coolant, Oil Temp, Oil Pressure
        ("Rpm", .170, .484, .026, "needle", "black"),
        ("Boost", .168, .406, .026, "needle", "black"),
        ("Coolant", .216, .436, .021, "needle", "black"),
        ("OilTemp", .166, .330, .024, "needle", "black"),
        ("OilPressure", .218, .362, .021, None, "black"),
    )
    for name, x, z, r, action, bmat in gauges:
        gy = (py - .020) if (-.132 < x < .132 and z >= .388) else (py - .004)
        c.instrument(name, x, gy, z, r, action, bezel_mat=bmat)

    # Altimeter 1000-m sub-dial & live thousands needle
    c.face("Altimeter thousands inset", (-.086, py - .030, .418), .011, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-.086, py - .033, .418), .011, .0008)

    # Live SlipBall seated in UP-2 Turn & Bank curved raceway
    c.live.append(c.disk("SlipBall", (.086, py - .032, .418), .0034, .005, "ink", 16))

    # 4. Yak-1 Undercarriage Indicator Dial & Live Red/Green Lamps (gauge #16)
    ux, uy, uz = -.172, py - .004, .492
    c.instrument("Undercarriage", ux, uy, uz, .021, None, bezel_mat="black")
    for lx, lz, name, mat_k in (
        (ux - .0085, uz - .0055, "GearDownLeft", "green"),
        (ux, uz + .0075, "GearUp", "red"),
        (ux + .0085, uz - .0055, "GearDownRight", "green"),
    ):
        c.live.append(c.disk(name, (lx, uy - .008, lz), .0036, .004, mat_k, 16))
        c.disk("Gear lamp rim", (lx, uy - .006, lz), .0050, .003, "steel", 14)

    # 5. Yak-1 Limits Data Plate & Ignition Switches (lower center dash)
    c.placard_front("Limits", 0.000, py - .007, .354, .092, .022)
    c.placard_front("Oxygen", -.210, py - .007, .324, .048, .017)
    for bx in (-.092, -.072, -.052):
        c.disk("Magneto switch boss", (bx, py - .005, .322), .0055, .008, "steel", 12)
        c.rod("Magneto toggle", (bx, py - .008, .322), (bx, py - .020, .328), .0022, "alloy", 10)
    c.disk("PBP-1 rheostat", (.078, py - .008, .322), .010, .012, "black", 18)

    # 6. Slung KI-11 Magnetic Compass below center instrument panel
    ki_tilt = -math.radians(68.0)
    ki_ctr = Vector((0.0, py - .055, .240))
    ki_n = Vector((0.0, -math.cos(math.radians(68.0)), math.sin(math.radians(68.0)))).normalized()
    ki_up = Vector((0.0, math.sin(math.radians(68.0)), math.cos(math.radians(68.0)))).normalized()
    c.rod("Compass pedestal post", (0.0, py - .055, -.015), tuple(ki_ctr - ki_n * .022), .013, "tubular", 14)
    c.disk("KI-11 compass housing", tuple(ki_ctr - ki_n * .016), .044, .032, "black", 28, tuple(ki_n))
    for side in (-1, 1):
        c.rod("Compass cradle strut", tuple(ki_ctr - ki_n * .018 + Vector((side * .042, .012, 0.0))),
              (side * .042, py - .020, .265), .0048, "steel", 10)
    cc_obj = c.face("CompassCard", tuple(ki_ctr + ki_n * .003), .036, "Compass")
    cc_obj.rotation_euler = (ki_tilt, 0.0, 0.0)
    c.live.append(cc_obj)
    c.covers.append(c.face_oriented("Compass glass", tuple(ki_ctr + ki_n * .007), .037, ki_n, ki_up))

    # 7. Early-War Soviet PBP-1 Reflector Sight on Twin Steel Mounting Arms
    #    Centered strictly on hero eye datum (0.0, -0.520, +0.720) with generous clearance aft of ArmourPane!
    sy, sz = 0.010, 0.720
    for side in (-1, 1):
        c.rod("PBP-1 mount arm", (side * .038, py + .004, .565), (side * .028, sy + .018, .646), .0075, "steel", 12)
        c.box("PBP-1 mount foot", (side * .038, py + .004, .563), (.024, .032, .016), "frame", .002)
    c.box("PBP-1 lamp housing", (0.0, sy + .012, .636), (.054, .072, .042), "black", .005)
    c.disk("PBP-1 collimator barrel", (0.0, sy, .664), .024, .036, "black", 28, (0, 0, 1))
    c.box("PBP-1 head casting", (0.0, sy, .678), (.078, .054, .014), "black", .003)
    c.disk("PBP-1 projector lens", (0.0, sy, .686), .019, .004, "refl_edge", 24, (0, 0, 1))
    c.box("PBP-1 forehead pad", (0.0, sy - .034, .676), (.078, .018, .020), "leather", .005, smooth=True)
    rw = 0.042
    refl_pane = [
        (-rw, sy - .025, sz - .025), (+rw, sy - .025, sz - .025),
        (+rw, sy + .025, sz + .025), (-rw, sy + .025, sz + .025),
    ]
    c.pane("ReflectorPane", refl_pane)
    rn = (Vector(refl_pane[1]) - Vector(refl_pane[0])).cross(Vector(refl_pane[3]) - Vector(refl_pane[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0032) for p in refl_pane]
    c.mesh("Reflector glass edge", [*refl_pane, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)
    for side in (-1, 1):
        px = side * (rw + 0.0016)
        c.slab("PBP-1 reflector arm", [Vector((px - .0016, y, z)) for y, z in (
            (sy - .024, .674), (sy + .022, .674), (sy + .018, .706), (sy + .012, .722), (sy - .028, .692))],
               Vector((.0032, 0.0, 0.0)), "steel")


# ---------------------------------------------------------------------------
# Port & Starboard Authentic Yak-1 Tubular-Mounted Controls
# ---------------------------------------------------------------------------


def build_sidewall_controls(c: Yak1ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]

    def wall_x(side: int, y: float, z: float) -> float:
        ox = fuselage_outer_x(y, max(0.0, min(0.47, z)), fuse_bvh)
        return side * min(0.355, ox - 0.036)

    # ==================== PORT SIDEWALL (-X): Klimov M-105PA Quadrant, Trim & Radio ====================
    qx, qy, qz = -.288, -.280, .330
    quad_parts = [c.box("Port quadrant chassis", (qx, qy, qz), (.082, .195, .078), "paint", .006)]
    for my in (-.355, -.205):
        quad_parts.append(c.rod("Quadrant wall mount", (qx, my, qz), (wall_x(-1, my, qz), my, qz), .008, "tubular", 10))
    c.placard_side("Power", qx + .043, qy, qz + .018, .088, .026, normal_x=1.0)

    for lx, ly_tip, lz_tip, gmat, lname, aname in (
        (-.308, -.235, .455, "black", "Throttle", "ThrottleLever"),
        (-.286, -.270, .438, "alloy", "PropPitch", "PropLever"),
        (-.266, -.300, .420, "red", "Mixture", "MixtureLever"),
    ):
        quad_parts.append(c.box("Quadrant slot cheek", (lx, qy - .008, qz + .038), (.010, .120, .009), "black", .002))
        arm_parts = [c.tube(
            f"{lname} lever arm",
            [(lx, qy, qz), (lx, qy - .004, qz + .062), (lx, ly_tip, lz_tip)],
            .0056, "steel", 3,
        )]
        if lname == "Throttle":
            arm_parts.append(c.rod("Throttle grip", (lx - .022, ly_tip, lz_tip), (lx + .022, ly_tip, lz_tip), .0115, "rubber", 18))
            arm_parts.append(c.disk("Throttle R/T button", (lx - .024, ly_tip, lz_tip), .0055, .005, "red", 12, (1, 0, 0)))
        else:
            arm_parts.append(c.knob_sculpted(f"{lname} knob", lx, ly_tip, lz_tip, .009, .011, .009, gmat))
        c.animated_specs.append((aname, arm_parts, (lx, qy, qz), None))

    # 2-speed Klimov M-105PA supercharger selector ahead of throttle
    quad_parts.append(c.box("Supercharger gate", (-.286, -.145, .332), (.042, .058, .044), "frame", .004))
    quad_parts.append(c.rod("Supercharger mount", (-.286, -.145, .332), (wall_x(-1, -.145, .332), -.145, .332), .007, "tubular", 8))
    quad_parts.append(c.strip("Supercharger lever", (-.286, -.145, .352), (-.272, -.130, .418), .007, .007, "steel"))
    quad_parts.append(c.knob_sculpted("Supercharger knob", -.270, -.128, .422, .009, .009, .009, "yellow"))
    join_meshes("Port throttle quadrant", quad_parts, c.group)
    c.placard_side("Supercharger", -.264, -.145, .332, .062, .020, normal_x=1.0)

    # Animated Elevator & Rudder Trim Wheels (port hip)
    tx, ty, tz = -.288, -.505, .265
    c.box("Trim gearbox", (tx, ty, tz), (.062, .175, .074), "paint", .006)
    c.rod("Trim gearbox wall mount", (tx + .008, ty, tz), (wall_x(-1, ty, tz), ty, tz), .010, "tubular", 10)
    c.placard_side("Trim", tx + .035, ty + .048, tz + .020, .074, .022, normal_x=1.0)
    for wy, wr, wname in ((-.540, .044, "ElevatorTrimWheel"), (-.458, .028, "RudderTrimWheel")):
        wx = -.266
        r_pts = [(wx, wy + wr * math.cos(math.tau * i / 24), tz + .010 + wr * math.sin(math.tau * i / 24))
                 for i in range(25)]
        w_parts = [
            c.tube("Trim wheel rim", r_pts, .0065, "black", 2),
            c.rod("Trim wheel axle", (tx, wy, tz + .010), (wx + .008, wy, tz + .010), .0085, "steel", 12),
        ]
        for k in range(4):
            a = math.tau * k / 4.0
            w_parts.append(c.rod("Trim wheel spoke", (wx, wy, tz + .010),
                                 (wx, wy + wr * math.cos(a), tz + .010 + wr * math.sin(a)), .0035, "steel", 8))
        c.animated_specs.append((wname, w_parts, (wx, wy, tz + .010), None))

    # Port Water & Oil Radiator Shutter Handwheels + RSI-4 Radio Control Box
    c.box("Radiator shutter gearbox", (-.304, -.220, .205), (.054, .115, .052), "frame", .005)
    c.rod("Radiator gearbox mount", (-.304, -.220, .205), (wall_x(-1, -.220, .205), -.220, .205), .008, "tubular", 10)
    c.disk("Water radiator wheel", (-.270, -.245, .205), .028, .010, "black", 20, (1, 0, 0))
    c.disk("Oil radiator wheel", (-.270, -.192, .205), .024, .010, "yellow", 20, (1, 0, 0))
    c.placard_side("Radiator", -.275, -.220, .240, .086, .025, normal_x=1.0)

    rx, ry, rz = -.295, -.625, .385
    join_meshes("RSI-4 radio controller", [
        c.box("RSI-4 box", (rx, ry, rz), (.068, .126, .078), "black", .006),
        c.rod("RSI-4 wall mount", (rx, ry, rz), (wall_x(-1, ry, rz), ry, rz), .008, "tubular", 10),
        c.disk("RSI-4 tuning knob", (rx + .038, ry + .025, rz - .012), .011, .012, "bakelite_brown", 16, (1, 0, 0)),
        c.disk("RSI-4 volume knob", (rx + .038, ry - .025, rz - .012), .009, .010, "black", 14, (1, 0, 0)),
    ], c.group)
    c.placard_side("Radio", rx + .036, ry, rz + .022, .084, .026, normal_x=1.0)

    # ==================== STARBOARD SIDEWALL (+X): Pneumatic Gear/Flaps, Electrical & Oxygen ====================
    px_s, py_s, pz_s = .284, -.220, .305
    join_meshes("Starboard pneumatic valve box", [
        c.box("Pneumatic valve housing", (px_s, py_s, pz_s), (.072, .165, .084), "paint", .006),
        c.rod("Pneumatic wall mount", (px_s, py_s, pz_s), (wall_x(1, py_s, pz_s), py_s, pz_s), .008, "tubular", 10),
    ], c.group)
    c.placard_side("Pneumatic", px_s - .038, py_s, pz_s + .026, .092, .028, normal_x=-1.0)
    for ly, lmat, aname in ((-.185, "red", "GearLever"), (-.255, "alloy", "FlapLever")):
        arm = [
            c.strip(f"{aname} arm", (px_s - .024, ly, pz_s), (px_s - .058, ly + .018, pz_s + .072), .007, .006, "steel"),
            c.knob_sculpted(f"{aname} knob", px_s - .060, ly + .020, pz_s + .076, .009, .009, .009, lmat),
        ]
        c.animated_specs.append((aname, arm, (px_s - .024, ly, pz_s), None))

    # Starboard VVS Electrical Switch Panel
    ex, ey, ez = .292, -.460, .380
    c.box("Electrical switch box", (ex, ey, ez), (.068, .155, .074), "black", .006)
    c.rod("Electrical wall mount", (ex, ey, ez), (wall_x(1, ey, ez), ey, ez), .008, "tubular", 10)
    c.placard_side("Electrical", ex - .036, ey, ez + .020, .090, .026, normal_x=-1.0)
    for i in range(4):
        sy_s = ey + .046 - i * .030
        c.disk("Switch nut", (ex - .036, sy_s, ez - .014), .0058, .005, "steel", 12, (1, 0, 0))
        c.rod("Switch toggle", (ex - .038, sy_s, ez - .014), (ex - .052, sy_s, ez - .006), .0025, "red" if i == 0 else "alloy", 10)

    # Starboard KPA-3bis Oxygen Regulator (authentic Soviet sky-blue body)
    ox_x, ox_y, ox_z = .278, -.640, .325
    ox_wx = wall_x(1, ox_y, ox_z)
    c.box("KPA-3bis mount bracket", ((ox_x + 0.015 + ox_wx) * 0.5, ox_y, ox_z),
          (max(0.028, abs(ox_wx - (ox_x + 0.015)) + 0.010), .084, .056), "paint", .004)
    join_meshes("KPA-3bis oxygen regulator", [
        c.box("KPA-3bis body", (ox_x, ox_y, ox_z), (.062, .112, .082), "blue", .006),
        c.rod("KPA-3bis wall mount", (ox_x, ox_y, ox_z), (min(0.314, ox_wx), ox_y, ox_z), .010, "tubular", 10),
        c.disk("Oxygen valve wheel", (ox_x - .036, ox_y, ox_z), .016, .010, "blue", 16, (1, 0, 0)),
        c.tube("Oxygen supply hose", [
            (ox_x - .012, ox_y - .040, ox_z - .025), (ox_x - .025, ox_y - .110, ox_z - .065),
            (.225, -.700, .240),
        ], .009, "rubber", 3),
    ], c.group)


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: Yak1ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    rings = []
    for y in (-1.23, -0.82, -0.42, -0.05, 0.30):
        ox = min(0.365, fuselage_outer_x(y, 0.30, fuse_bvh) - 0.024)
        z_s = canopy_sill_z(max(CANOPY_REAR_END_Y, min(CANOPY_WS_FOOT_Y, y)))
        rings.append([
            (ox * 0.60, y, z_s), (ox, y, .26), (.65 * ox, y, -.04),
            (-.65 * ox, y, -.04), (-ox, y, .26), (-ox * 0.60, y, z_s),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", PANEL_XZ, PANEL_Y + .014, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", ARMOUR_XZ, SEAT_ARMOUR_Y - .008, .010, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    rake_deg = math.degrees(math.atan2(CANOPY_WS_FOOT_Y - CANOPY_WS_BOW_Y, CANOPY_ARMOUR_TOP_Z - CANOPY_ARMOUR_BOT_Z))
    print(f"[yak1-cockpit] ArmourPane rake {rake_deg:.2f} deg from vertical")

    with tempfile.TemporaryDirectory(prefix="yak1_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "yak1_cockpit_atlas.png")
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
            for key in ("crinkle", "a14", "tubular", "frame", "wall", "rubber")
        }

        c = Yak1ShowcaseCockpit(atlas_path, surface_maps)
        build_tub_and_spaceframe(c, ext)
        build_canopy(c)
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
        generate_yak1_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/yak1/model/yak1_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/yak1/model/yak1_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
