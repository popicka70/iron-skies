"""Build the showcase Arado Ar 234 B-2 Blitz 3D Hero Cockpit (Protected ADR-0015).

Fitted directly to `ar234-b2_lod0.glb` exterior BVHs (`ExteriorSkin`,
`ExteriorGlass`, `ExteriorFrame`) so the pressurized glazed-nose cockpit —
curved RLM 66 lower sidewalls, RLM 02 floor pan & structural ribs, pressurized
aft bulkhead & armoured pilot seat, multi-pane nose greenhouse framing &
passive glazing, low-slung compact centre Gerätebrett, Lotfe 7K tachometric
bombsight column, overhead RF 2C periscope/rearview sight housing, twin-horn
Arado control column & rudder pedals, port twin Jumo 004B throttle/starter/
Starthilfe/trim console, and starboard Patina PDS autopilot / FuG 16ZY /
FuG 25a / guarded Bordnetz / Höhenatemgerät console — seals cleanly with zero
exterior skin penetration and zero floating parts while preserving every live
node and material contract expected by `FighterCockpit.cs` (`Fit.Ar234`).

100% original geometry & procedural textures (Protected ADR-0015).
Zero external downloaded images, zero swastikas.
"""

from __future__ import annotations

import argparse
import math
import random
import subprocess
import sys
import tempfile
from pathlib import Path

# Support --gen-maps-dir under system python3 (Pillow + numpy) before importing bpy.
_GEN_MAPS_MODE = "--gen-maps-dir" in sys.argv
if not _GEN_MAPS_MODE:
    import bmesh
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
    from build_bf109_cockpit import (  # noqa: E402
        lathe,
    )
    from build_me262_cockpit import (  # noqa: E402
        TIER2_BEZEL_CODE,
        node_gusset,
        rivet_polyline,
        tier2_instrument,
        yellow_mushroom_knob,
    )


# ---------------------------------------------------------------------------
# Authoritative Arado Ar 234 B-2 Blitz Cockpit Coordinates (Blender Frame)
# +X starboard, +Y nose/forward, +Z up. Origin at CoG.
# Godot conversion: (X_g = X_b, Y_g = Z_b, Z_g = -Y_b).
# ---------------------------------------------------------------------------

PILOT_EYE = (0.0, 3.250, 0.160)
FLOOR_Z = -0.620
AFT_BULKHEAD_Y = 2.660
PANEL_Y = 3.950
BLIND_Y = 3.930
REFLECTOR_Y = 3.875
NOSE_FLOOR_END_Y = 4.620

# Measured lower sill profile of ExteriorGlass (Blender Y -> Z_sill, |X|_sill)
GLASS_SILL_TABLE = (
    (2.63, -0.036, 0.679),
    (3.09, -0.035, 0.653),
    (3.55, -0.059, 0.621),
    (4.01, -0.044, 0.552),
    (4.47, -0.171, 0.441),
    (4.93, -0.348, 0.231),
)


def sill_at(y: float) -> tuple[float, float]:
    """Return interpolated (z_sill, x_sill) along the Ar 234 glazed-nose sill."""
    if y <= GLASS_SILL_TABLE[0][0]:
        return GLASS_SILL_TABLE[0][1], GLASS_SILL_TABLE[0][2]
    if y >= GLASS_SILL_TABLE[-1][0]:
        return GLASS_SILL_TABLE[-1][1], GLASS_SILL_TABLE[-1][2]
    for (y0, z0, x0), (y1, z1, x1) in zip(GLASS_SILL_TABLE, GLASS_SILL_TABLE[1:]):
        if y0 <= y <= y1:
            t = (y - y0) / max(1e-6, y1 - y0)
            return z0 * (1.0 - t) + z1 * t, x0 * (1.0 - t) + x1 * t
    return -0.050, 0.600


# ---------------------------------------------------------------------------
# 2048x2048 Showcase Luftwaffe Twin-Jumo 004B Ar 234 B-2 Dial & Placard Atlas
# Calibrated 1:1 to FighterCockpit.cs Fit.Ar234 sweeps (km/h, m, m/s, U/min, °C).
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 340
ATLAS_COLS = 6
CARD_AUDIT_ID = "ar234-b2"
ART_PX = 512

# Exact ClimbMarks & ClimbAngles from FighterCockpit.cs (m/s)
GER_CLIMB_MARKS = (30, 20, 10, 5, 0, 5, 10, 20, 30)
GER_CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

# (title, unit, marks, angles_cw_from_12, minor_divisions)
AR234_DIALS: dict[str, tuple] = {
    # FighterCockpit.cs Fit.Ar234: Linear(ias * 3.6, 0, 900, -150, 150)
    "Airspeed": (
        "FAHRT", "km/h",
        (0, 100, 200, 300, 400, 500, 600, 700, 800, 900),
        (-150, -116.7, -83.3, -50.0, -16.7, 16.7, 50.0, 83.3, 116.7, 150.0),
        2,
    ),
    "Mach": (
        "MACHZAHL", "Ma",
        ("0.4", "0.5", "0.6", "0.7", "0.8", "0.9"),
        (-125, -75, -25, 25, 75, 125),
        5,
    ),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("STEIGT/SINKT", "m/s", GER_CLIMB_MARKS, GER_CLIMB_ANGLES, 2),
    "Altitude": ("HÖHE", "100 m", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "km", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("TOCHTERKOMPASS", "FÜHRER", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "O", 12, 15, "S", 21, 24, "W", 30, 33), tuple(range(0, 360, 30)), 3),
    # Borduhr is mounted on the control column (Teil 9A p169), not on the centre panel.
    "Clock": ("BORDUHR", "Bo-Uk 1", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    # Teil 9A p168: Jumo 004B tachometers have two switchable ranges 400-2000 / 3000-15000 rpm.
    # High range 3-15 ×1000 rpm is the main scale; low range 0.4-2 ×1000 is noted on the face.
    "RpmLeft": ("DREHZAHL L", "×1000 U/min", (3, 6, 9, 12, 15), (-135, -81, -27, 27, 81, 135), 4),
    "RpmRight": ("DREHZAHL R", "×1000 U/min", (3, 6, 9, 12, 15), (-135, -81, -27, 27, 81, 135), 4),
    # FighterCockpit.cs Fit.Ar234: Linear(egtC, 0, 1000, -135, 135)
    "GasTempLeft": ("ABGASTEMP. L", "°C ×100", (0, 2, 4, 6, 8, 10), (-135, -81, -27, 27, 81, 135), 4),
    "GasTempRight": ("ABGASTEMP. R", "°C ×100", (0, 2, 4, 6, 8, 10), (-135, -81, -27, 27, 81, 135), 4),
    "FuelFront": ("KRAFTSTOFF", "VORN · ×100 L", (0, 4, 8, 12, 16, 18), (-135, -81, -27, 27, 81, 135), 4),
    "FuelRear": ("KRAFTSTOFF", "HINTEN · ×100 L", (0, 4, 8, 12, 16, 20), (-135, -81, -27, 27, 81, 135), 4),
    # Teil 9A p168: fuel injection pressure 0-60 atü; gas pressure 0-1 atü (right console).
    "FuelPressure": ("EINSPR.-DRUCK", "atü", (0, 10, 20, 30, 40, 50, 60), (-135, -90, -45, 0, 45, 90, 135), 2),
    "GasPressure": ("GASDRUCK", "atü", ("0", "0.2", "0.4", "0.6", "0.8", "1.0"), (-135, -81, -27, 27, 81, 135), 2),
    "OilPressure": ("ÖLDRUCK", "kg/cm²", (0, 2, 4, 6, 8), (-135, -67.5, 0, 67.5, 135), 4),
    "Oxygen": ("SAUERSTOFF", "kg/cm²", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "OxygenFlow": ("ATEMWÄCHTER", "DURCHFLUSS", (), (), 1),
    "Stabiliser": ("HÖHENTRIMM", "KOPF / SCHW", ("K", "", "0", "", "S"), (-65, -32.5, 0, 32.5, 65), 2),
    "RudderTrim": ("SEITENTRIMM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "RollTrim": ("QUERTRIMM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
}

AR234_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(100.0, 150.0, (202, 46, 36))],
    "Mach": [(75.0, 125.0, (202, 46, 36))],
    "GasTempLeft": [(-27.0, 40.5, (64, 156, 74)), (40.5, 54.0, (210, 166, 52)), (54.0, 135.0, (202, 46, 36))],
    "GasTempRight": [(-27.0, 40.5, (64, 156, 74)), (40.5, 54.0, (210, 166, 52)), (54.0, 135.0, (202, 46, 36))],
    "FuelFront": [(-135.0, -82.0, (202, 46, 36))],
    "FuelRear": [(-135.0, -82.0, (202, 46, 36))],
    "Oxygen": [(-135.0, -80.0, (202, 46, 36)), (-45.0, 135.0, (56, 138, 188))],
}

FL_CODES: dict[str, str] = {
    "Airspeed": "Fl.22234",
    "Mach": "Fl.22248",
    "Altitude": "Fl.22320",
    "Climb": "Fl.22382",
    "RpmLeft": "Jumo 004B · Fl.20280",
    "RpmRight": "Jumo 004B · Fl.20280",
    "GasTempLeft": "Fl.20355",
    "GasTempRight": "Fl.20355",
    "FuelFront": "Fl.20723",
    "FuelRear": "Fl.20723",
    "FuelPressure": "Fl.20515",
    "GasPressure": "0–1 atü · hinten",
    "OilPressure": "Fl.20512",
    "Oxygen": "Fl.30420",
}

# Authentic Arado Ar 234 B-2 Blitz German stencils (zero swastikas): (line1, line2, aspect, style)
AR234_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Sight": ("REVI 16 B / BZA", "ZIELGERÄT  ·  RF 2 C", 2.8, "dark"),
    "Lotfe": ("LOTFE 7 K", "ZIELSÄULE  ·  ABWURF", 3.2, "dark"),
    "Power": ("SCHUBHEBEL  JUMO 004 B", "LINKS   /   RECHTS", 4.62, "dark"),
    "Starter": ("ANLASSER  RIEDEL", "BRANDHAHN  AUF / ZU", 4.31, "yellow"),
    "Starthilfe": ("STARTHILFE  HWK 500", "ZÜNDEN  ·  NOTABWURF", 4.54, "red"),
    "Trim": ("TRIMMUNG", "HÖHE  ·  QUER  ·  SEITE", 4.54, "dark"),
    "Flap": ("LANDEKLAPPEN / BREMSSCHIRM", "EIN  ·  START  ·  LAND", 4.92, "dark"),
    "Gear": ("FAHRWERK", "EIN   /   AUS", 4.1, "dark"),
    "Patina": ("PATINA  PDS  3-ACHS", "KURSGESTEUERT  ·  EIN / AUS", 5.29, "dark"),
    "Radio": ("FuG 16 ZY  /  FuG 25 a", "FERN · NAH · KENNUNG", 5.28, "dark"),
    "Electrical": ("BORDNETZ — SELBSTSCHALTER", "TRIEBWERK · LOTFE · FUNK · LICHT", 6.54, "dark"),
    "OxygenValve": ("HÖHENATEMGERÄT", "DRUCKKABINE · O2 AUF/ZU", 3.4, "blue"),
    "Warning": ("AR 234 B-2  ·  Vmax 780 km/h", "2× JUMO 004 B  ·  DRUCKKABINE", 4.0, "yellow"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(AR234_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(AR234_PLACARDS, len(ATLAS_SLOTS))})
assert len(ATLAS_SLOTS) <= ATLAS_COLS * ATLAS_COLS, len(ATLAS_SLOTS)


def _load_pil_font(size: int):
    from cockpit_card_audit import load_font

    return load_font(size)


def _draw_radial_bezel_shadow(tile, c: float) -> None:
    px = tile.load()
    inv_c = 1.0 / c
    for yy in range(ART_PX):
        dy = (yy - c) * inv_c
        dy2 = dy * dy
        for xx in range(ART_PX):
            dx = (xx - c) * inv_c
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
            r0, g0, b0 = px[xx, yy]
            px[xx, yy] = (
                max(0, min(255, int(r0 * shade))),
                max(0, min(255, int(g0 * shade))),
                max(0, min(255, int(b0 * shade))),
            )


def generate_ar234_atlas(path: str) -> None:
    """Paint the 2048x2048 6x6 showcase Ar 234 B-2 twin-Jumo 004B dial & placard atlas."""
    from PIL import Image, ImageDraw

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (22, 24, 26))
    fonts = {s: _load_pil_font(s) for s in (14, 16, 18, 20, 22, 24, 26, 28, 30, 32, 34, 36)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(AR234_DIALS.items()):
        rng = random.Random(idx * 137 + 2342)
        coarse = Image.new("L", (48, 48))
        coarse.putdata([rng.randrange(20, 29) for _ in range(48 * 48)])
        fine = Image.new("L", (160, 160))
        fine.putdata([rng.randrange(0, 6) for _ in range(160 * 160)])
        base_l = coarse.resize((ART_PX, ART_PX), Image.Resampling.BICUBIC)
        fine_l = fine.resize((ART_PX, ART_PX), Image.Resampling.BILINEAR)
        tile = Image.new("RGB", (ART_PX, ART_PX))
        bpx, fpx, tpx = base_l.load(), fine_l.load(), tile.load()
        for yy in range(ART_PX):
            for xx in range(ART_PX):
                v = bpx[xx, yy] + fpx[xx, yy] - 2
                tpx[xx, yy] = (max(12, v - 1), max(14, v), max(16, v + 2))

        draw = ImageDraw.Draw(tile)
        ink = (236, 230, 186)
        muted = (166, 164, 140)
        label, unit, marks, angles, divisions = spec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(52, 56, 60), width=2)

        for a0, a1, col in AR234_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=10)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 190)), fill=ink, width=7)
            if str(mark):
                if name == "Airspeed":
                    fsize = 22
                    rad_txt = 152
                else:
                    fsize = 32 if len(marks) <= 7 else (26 if len(marks) <= 10 else 24)
                    rad_txt = 154
                draw.text(dial_pt(angle, rad_txt), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle:
                    for k in range(1, divisions):
                        sub = angle + (end - angle) * k / divisions
                        is_half = (divisions % 2 == 0 and k == divisions // 2)
                        r_in = 198 if is_half else 207
                        draw.line((dial_pt(sub, 223), dial_pt(sub, r_in)),
                                  fill=ink if is_half else muted, width=4 if is_half else 3)

        if name not in {"Horizon", "Direction", "Compass", "AltitudeThousands", "OxygenFlow"}:
            for sx, sy in ((c - 28, c + 48), (c + 28, c + 48)):
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(46, 50, 54), outline=(82, 86, 90), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(16, 18, 20), width=2)

        if label and name not in {"Clock", "OxygenFlow"}:
            f_lbl = fonts[22 if len(label) > 12 else (26 if len(label) > 9 else 30)]
            draw.text((c, 194 if name in {"Stabiliser", "RudderTrim", "RollTrim"} else 188),
                      label, font=f_lbl, fill=ink, anchor="mm")
        if unit and name not in {"Clock", "OxygenFlow"}:
            draw.text((c, 326), unit, font=fonts[22], fill=muted, anchor="mm")
        if name in {"RpmLeft", "RpmRight"}:
            draw.text((c, 360), "0.4–2 / 3–15k", font=fonts[18], fill=muted, anchor="mm")
        if name in FL_CODES:
            draw.text((c, 392), FL_CODES[name], font=fonts[16], fill=(118, 122, 116), anchor="mm")

        if name == "Horizon":
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                w = 6 if ang in (-30, 0, 30) else 4
                r_in = 184 if ang == 0 else 192
                draw.line((dial_pt(ang, 214), dial_pt(ang, r_in)), fill=ink, width=w)
            draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)

        elif name == "Direction":
            draw.rounded_rectangle((96, 150, 416, 336), radius=18, fill=(34, 38, 42), outline=muted, width=5)
            draw.line((c, 160, c, 194), fill=ink, width=6)

        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(66, 72, 74), width=2)
            for ang in (0, 90, 180, 270):
                draw.line((dial_pt(ang, 126), dial_pt(ang, 48)), fill=(108, 114, 108), width=3)
            draw.line((dial_pt(0, 134), dial_pt(0, 42)), fill=(238, 226, 174), width=6)

        elif name == "Altitude":
            draw.rounded_rectangle((c + 56, c - 26, c + 144, c + 26), radius=8,
                                   fill=(36, 40, 42), outline=muted, width=3)
            draw.text((c + 100, c), "1013", font=fonts[20], fill=ink, anchor="mm")

        elif name in {"Mach", "FuelPressure", "GasPressure", "OilPressure", "Oxygen", "RollTrim", "Clock"}:
            if name == "Clock":
                draw.text((c, 168), "Bo-Uk 1", font=fonts[20], fill=muted, anchor="mm")
                draw.ellipse((c - 52, c + 44, c + 52, c + 148), outline=muted, width=3)
                draw.line((c, c + 96, c + 22, c + 70), fill=ink, width=4)
                for ang_c, rad_c, wid_c in ((306.0, 126, 10), (72.0, 174, 7)):
                    x1, y1 = dial_pt(ang_c, rad_c)
                    x0, y0 = dial_pt(ang_c + 180, 28)
                    draw.line((x0, y0, x1, y1), fill=ink, width=wid_c)
                draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 40), outline=ink, width=3)
            else:
                ang_park = {
                    "Mach": -48.0,
                    "FuelPressure": 26.0,
                    "GasPressure": 27.0,
                    "OilPressure": 14.0,
                    "Oxygen": 52.0,
                    "RollTrim": 0.0,
                }[name]
                px1, py1 = dial_pt(ang_park, 174)
                px0, py0 = dial_pt(ang_park + 180, 36)
                draw.line((px0, py0, px1, py1), fill=ink, width=8)
                draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 40), outline=ink, width=3)

        elif name == "OxygenFlow":
            draw.ellipse((c - 86, c - 86, c + 86, c + 86), fill=(26, 30, 34), outline=(88, 136, 172), width=6)
            draw.rectangle((c - 44, c - 14, c + 44, c + 14), fill=(224, 220, 192))
            draw.text((c, 118), "ATEMWÄCHTER", font=fonts[24], fill=ink, anchor="mm")
            draw.text((c, 392), "DURCHFLUSS", font=fonts[20], fill=muted, anchor="mm")

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    # Render placards in true aspect ratio for crisp un-squashed German stencils
    from cockpit_card_audit import WIDE_STRIP_ASPECT, letterbox_square, strip_size, wide_strip

    for name, (l1, l2, aspect, style) in AR234_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        bg_map = {
            "dark": (28, 31, 34),
            "red": (122, 28, 22),
            "yellow": (152, 114, 26),
            "blue": (32, 66, 94),
        }
        fg_map = {
            "dark": ((234, 230, 210), (180, 182, 174), (144, 148, 152)),
            "red": ((244, 238, 226), (224, 204, 194), (218, 198, 188)),
            "yellow": ((22, 22, 20), (42, 38, 24), (60, 52, 30)),
            "blue": ((236, 240, 244), (192, 212, 228), (168, 194, 214)),
        }
        bg = bg_map[style]
        fg1, fg2, brd = fg_map[style]
        strip = Image.new("RGB", (w_px, h_px), bg)
        d = ImageDraw.Draw(strip)
        d.rounded_rectangle((8, 8, w_px - 8, h_px - 8), radius=12, outline=brd, width=5)
        for rx0, ry0 in ((24, 24), (w_px - 24, 24), (24, h_px - 24), (w_px - 24, h_px - 24)):
            d.ellipse((rx0 - 7, ry0 - 7, rx0 + 7, ry0 + 7), fill=brd, outline=(18, 20, 22), width=2)

        def _fit_font(text: str, start_px: int, max_w: float):
            sz = start_px
            while sz > 12:
                f = _load_pil_font(sz)
                bbox = d.textbbox((0, 0), text, font=f)
                if (bbox[2] - bbox[0]) <= max_w:
                    return f
                sz -= 2
            return _load_pil_font(12)

        f1 = _fit_font(l1, max(18, int(h_px * 0.30)), w_px - 96)
        f2 = _fit_font(l2, max(14, int(h_px * 0.21)), w_px - 96)
        d.text((w_px * 0.5, h_px * 0.34), l1, font=f1, fill=fg1, anchor="mm")
        d.line((44, h_px * 0.56, w_px - 44, h_px * 0.56), fill=brd, width=2)
        d.text((w_px * 0.5, h_px * 0.76), l2, font=f2, fill=fg2, anchor="mm")
        if aspect >= WIDE_STRIP_ASPECT:
            strip = wide_strip(_load_pil_font, (w_px, h_px), l1, l2, strip.getpixel((0, 0)), fg1, brd)
        paste_tile(slot, letterbox_square(strip, strip.getpixel((0, 0))))

    atlas.save(path)


def generate_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize seamless 512x512 procedural RLM 66, RLM 02, brushed steel, leather & ribbed rubber PBR maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(1944234)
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
        nx, ny = -dx, -dy
        inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
        rgb = np.stack([(nx * inv * 0.5 + 0.5), (ny * inv * 0.5 + 0.5), (nz * inv * 0.5 + 0.5)], axis=-1)
        return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)

    yy, _ = np.mgrid[0:n, 0:n]

    # 1. RLM 66 Schwarzgrau Matte Crinkle-Enamel Instrument Fascia
    crinkle_h = 0.55 * _tile_noise(160) + 0.35 * _tile_noise(96) + 0.20 * _tile_noise(32)
    crinkle_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_albedo[..., 0] = np.clip(46 + crinkle_h * 22, 24, 72)
    crinkle_albedo[..., 1] = np.clip(51 + crinkle_h * 22, 28, 76)
    crinkle_albedo[..., 2] = np.clip(55 + crinkle_h * 24, 32, 82)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.2)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(176 + crinkle_h * 30, 132, 226)
    crinkle_orm[..., 2] = 18

    # 2. RLM 66 Schwarzgrau Sprayed Matte Enamel Sheet Metal (tub/sidewalls)
    metal_h = 0.25 * _tile_noise(128) + 0.45 * _tile_noise(32) + 0.30 * _tile_noise(12)
    metal_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    metal_albedo[..., 0] = np.clip(50 + metal_h * 18, 30, 74)
    metal_albedo[..., 1] = np.clip(55 + metal_h * 18, 34, 78)
    metal_albedo[..., 2] = np.clip(60 + metal_h * 20, 38, 84)
    metal_nrm = _height_to_normal(metal_h, 1.35)
    metal_orm = np.zeros((n, n, 3), dtype=np.uint8)
    metal_orm[..., 0] = 255
    metal_orm[..., 1] = np.clip(148 + metal_h * 28, 110, 196)
    metal_orm[..., 2] = 36

    # 3. RLM 66 Satin Painted Canopy Framing & Structural Alloy
    frame_h = 0.22 * _tile_noise(96) + 0.40 * _tile_noise(24)
    frame_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    frame_albedo[..., 0] = np.clip(58 + frame_h * 20, 36, 86)
    frame_albedo[..., 1] = np.clip(63 + frame_h * 20, 40, 90)
    frame_albedo[..., 2] = np.clip(69 + frame_h * 22, 44, 96)
    frame_nrm = _height_to_normal(frame_h, 1.15)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(116 + frame_h * 26, 84, 165)
    frame_orm[..., 2] = 68

    # 4. RLM 02 Grau Structural Primer (floor pan, bulkhead stiffeners, ribs)
    rlm02_h = 0.30 * _tile_noise(128) + 0.42 * _tile_noise(32) + 0.28 * _tile_noise(16)
    rlm02_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    rlm02_albedo[..., 0] = np.clip(112 + rlm02_h * 22, 82, 142)
    rlm02_albedo[..., 1] = np.clip(116 + rlm02_h * 22, 86, 146)
    rlm02_albedo[..., 2] = np.clip(102 + rlm02_h * 20, 74, 130)
    rlm02_nrm = _height_to_normal(rlm02_h, 1.45)
    rlm02_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rlm02_orm[..., 0] = 255
    rlm02_orm[..., 1] = np.clip(154 + rlm02_h * 28, 118, 202)
    rlm02_orm[..., 2] = 32

    # 5. Brushed Steel / Machined Alloy Linkage
    streak = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (16, 128)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    steel_h = 0.55 * streak + 0.35 * _tile_noise(128) + 0.10 * _tile_noise(24)
    steel_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    steel_albedo[..., 0] = np.clip(126 + steel_h * 34, 76, 174)
    steel_albedo[..., 1] = np.clip(128 + steel_h * 34, 78, 176)
    steel_albedo[..., 2] = np.clip(125 + steel_h * 34, 74, 172)
    steel_nrm = _height_to_normal(steel_h, 1.8)
    steel_orm = np.zeros((n, n, 3), dtype=np.uint8)
    steel_orm[..., 0] = 255
    steel_orm[..., 1] = np.clip(92 + steel_h * 34, 58, 146)
    steel_orm[..., 2] = 208

    # 6. Dark Pebbled Leather (seat cushion, headrest, glare-shield brow, crash pad)
    leather_h = 0.55 * _tile_noise(128) + 0.30 * _tile_noise(48) + 0.15 * _tile_noise(16)
    leather_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    leather_albedo[..., 0] = np.clip(48 + leather_h * 18, 26, 72)
    leather_albedo[..., 1] = np.clip(36 + leather_h * 14, 18, 56)
    leather_albedo[..., 2] = np.clip(28 + leather_h * 12, 14, 46)
    leather_nrm = _height_to_normal(leather_h, 2.5)
    leather_orm = np.zeros((n, n, 3), dtype=np.uint8)
    leather_orm[..., 0] = 255
    leather_orm[..., 1] = np.clip(182 + leather_h * 28, 142, 224)
    leather_orm[..., 2] = 6

    # 7. Ribbed Vulcanized Dark Rubber (floor mat, stick boot, seals, oxygen hose)
    rib = 0.40 * np.sin(yy * (math.tau * 24.0 / n)).astype(np.float32)
    rub_h = rib + 0.40 * _tile_noise(128) + 0.20 * _tile_noise(48)
    rub_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    rub_albedo[..., 0] = np.clip(31 + rub_h * 11, 16, 48)
    rub_albedo[..., 1] = np.clip(33 + rub_h * 11, 18, 50)
    rub_albedo[..., 2] = np.clip(32 + rub_h * 11, 18, 49)
    rub_nrm = _height_to_normal(rub_h, 2.4)
    rub_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rub_orm[..., 0] = 255
    rub_orm[..., 1] = np.clip(210 - rub_h * 20, 174, 242)
    rub_orm[..., 2] = 6

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_albedo, crinkle_nrm, crinkle_orm),
        ("metal", metal_albedo, metal_nrm, metal_orm),
        ("frame", frame_albedo, frame_nrm, frame_orm),
        ("rlm02", rlm02_albedo, rlm02_nrm, rlm02_orm),
        ("steel", steel_albedo, steel_nrm, steel_orm),
        ("leather", leather_albedo, leather_nrm, leather_orm),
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
# Exterior LOD0 BVH Extraction (`ExteriorSkin`, `ExteriorGlass`, `ExteriorFrame`)
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import ar234-b2_lod0.glb once to extract exterior nose skin & glass BVHs."""
    reset_scene()
    result = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in result:
        raise RuntimeError(f"Could not import {exterior_path}: {result}")

    def make_bvh(names: tuple[str, ...]) -> BVHTree:
        verts, tris, off = [], [], 0
        for nm in names:
            obj = bpy.data.objects.get(nm)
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
        "skin_bvh": make_bvh(("ExteriorSkin",)),
        "glass_bvh": make_bvh(("ExteriorGlass",)),
        "frame_bvh": make_bvh(("ExteriorFrame",)),
        "hull_bvh": make_bvh(("ExteriorSkin", "ExteriorGlass", "ExteriorFrame")),
    }


def skin_outer_x(y: float, z: float, skin_bvh: BVHTree) -> float:
    """Measure exact exterior half-width of the Ar 234 nose fuselage at (y, z)."""
    hit, _, _, _ = skin_bvh.ray_cast(Vector((1.2, y, z)), Vector((-1.0, 0.0, 0.0)), 1.3)
    if hit is not None and abs(hit.x) > 0.02:
        return abs(hit.x)
    loc, _, _, _ = skin_bvh.find_nearest(Vector((0.40, y, z)))
    return abs(loc.x) if loc is not None else 0.45


def skin_bottom_z(y: float, skin_bvh: BVHTree) -> float:
    """Measure exact exterior fuselage belly Z at centerline (x=0, y)."""
    hit, _, _, _ = skin_bvh.ray_cast(Vector((0.0, y, -2.0)), Vector((0.0, 0.0, 1.0)), 2.2)
    if hit is not None:
        return float(hit.z)
    return -0.92


def sample_nose_glass_ring(
    y: float,
    glass_bvh: BVHTree,
    count: int = 33,
    inset: float = 0.004,
) -> list[tuple[float, float, float]]:
    """Sample symmetric starboard-to-port ExteriorGlass arch at station *y*, inset cleanly inside."""
    sz, sx = sill_at(y)
    # Ray origin slightly below the sill so rays from 18..162 deg fan smoothly through the arch
    origin = Vector((0.0, y, sz - 0.14))
    raw: list[Vector] = []
    # Sweep theta from starboard sill to port sill
    a0 = math.atan2(0.14, max(0.05, sx))
    a1 = math.pi - a0
    for i in range(count):
        t = i / (count - 1)
        if i == 0:
            pt = Vector((sx, y, sz))
            loc, _, _, _ = glass_bvh.find_nearest(pt)
            p = Vector((loc.x, y, loc.z)) if (loc is not None and abs(loc.y - y) < 0.08) else pt
        elif i == count - 1:
            pt = Vector((-sx, y, sz))
            loc, _, _, _ = glass_bvh.find_nearest(pt)
            p = Vector((loc.x, y, loc.z)) if (loc is not None and abs(loc.y - y) < 0.08) else pt
        else:
            th = a0 + (a1 - a0) * t
            direction = Vector((math.cos(th), 0.0, math.sin(th))).normalized()
            hit, _, _, _ = glass_bvh.ray_cast(origin, direction, 1.2)
            if hit is not None:
                p = Vector((hit.x, y, hit.z))
            else:
                loc, _, _, _ = glass_bvh.find_nearest(origin + direction * 0.45)
                p = Vector((loc.x, y, loc.z)) if loc is not None else origin + direction * 0.40
        # Always project onto ExteriorGlass before insetting so glazing_fit is guaranteed <= 4 mm
        loc_exact, _, _, _ = glass_bvh.find_nearest(p)
        if loc_exact is not None:
            p = Vector(loc_exact)
        radial = p - origin
        if radial.length > inset * 2.0:
            p = origin + radial * ((radial.length - inset) / radial.length)
        raw.append(p)

    # Enforce exact left/right symmetry and guarantee <= 4 mm from ExteriorGlass
    half = count // 2
    sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * count
    for i in range(half):
        a, b = raw[i], raw[count - 1 - i]
        x = 0.5 * (abs(a.x) + abs(b.x))
        ym = 0.5 * (a.y + b.y)
        z = 0.5 * (a.z + b.z)
        sym[i] = (x, ym, z)
        sym[count - 1 - i] = (-x, ym, z)
    sym[half] = (0.0, raw[half].y, raw[half].z)
    return sym


# ---------------------------------------------------------------------------
# Showcase Arado Ar 234 B-2 Cockpit Builder Context
# ---------------------------------------------------------------------------


class Ar234ShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
        reset_scene()
        self.group = new_collection("HeroCockpit")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.atlas_objects: set[bpy.types.Object] = set()
        self.cards = CardRegistry()
        self.slots = ATLAS_SLOTS

        crinkle_alb, crinkle_nrm, crinkle_orm = surface_maps["crinkle"]
        metal_alb, metal_nrm, metal_orm = surface_maps["metal"]
        frame_alb, frame_nrm, frame_orm = surface_maps["frame"]
        rlm02_alb, rlm02_nrm, rlm02_orm = surface_maps["rlm02"]
        steel_alb, steel_nrm, steel_orm = surface_maps["steel"]
        leather_alb, leather_nrm, leather_orm = surface_maps["leather"]
        rub_alb, rub_nrm, rub_orm = surface_maps["rubber"]

        # Material names avoid SpitfireCockpit.SetFinishes legacy overrides so Godot
        # preserves our procedural RLM 66 / RLM 02 / steel / leather / rubber PBR maps,
        # while matching cockpit_geometry.toml globs (*Frame*, *Crackle*, *Blind*).
        panel_mat = image_material("Ar234PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("Ar234BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        tub_mat = image_material("Ar234Rlm66Tub", metal_alb, metal_nrm, uv_scale=2.4, orm_path=metal_orm)
        frame_mat = image_material("Ar234Rlm66Frame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        rlm02_mat = image_material("Ar234Rlm02Primer", rlm02_alb, rlm02_nrm, uv_scale=2.6, orm_path=rlm02_orm)
        steel_mat = image_material("Ar234Steel", steel_alb, steel_nrm, uv_scale=4.0, orm_path=steel_orm)
        leather_mat = image_material("Ar234Leather", leather_alb, leather_nrm, uv_scale=4.5, orm_path=leather_orm)
        rubber_mat = image_material("Ar234Rubber", rub_alb, rub_nrm, uv_scale=5.5, orm_path=rub_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "paint": tub_mat,
            "frame": frame_mat,
            "flange": material("Ar234Rlm66Flange", (.030, .034, .038), .44, .26),
            "rlm02": rlm02_mat,
            "black": material("Ar234Bakelite", (.020, .019, .018), .36, .03),
            "steel": steel_mat,
            "alloy": material("Ar234Alloy", (.44, .46, .44), .30, .86),
            "zinc": material("Ar234Fasteners", (.27, .28, .26), .40, .68),
            "brass": material("Ar234Brass", (.40, .25, .078), .35, .84),
            "copper": material("Ar234Copper", (.44, .19, .09), .38, .80),
            "oxide": material("Ar234BrownPrimer", (.155, .065, .042), .54, .22),
            "red": material("Ar234Red", (.44, .036, .022), .40, .05),
            "amber": material("Ar234Amber", (.64, .34, .025), .42, .04),
            "yellow": material("Ar234Yellow", (.74, .46, .030), .44, .02),
            "green": material("Ar234GreenLamp", (.065, .210, .088), .32, .04),
            "blue": material("Ar234SlateBlue", (.048, .090, .125), .46, .18),
            "optic": material("Ar234BlueOptic", (.048, .092, .145), .16, .24),
            "leather": leather_mat,
            "webbing": material("Ar234Webbing", (.29, .24, .14), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("Ar234Needle", (.84, .80, .60), .50, .04),
            "armour_edge": material("Ar234ArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "refl_edge": material("Ar234ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "sun_filter": material("Ar234SunFilterGlass", (.04, .07, .045), .08, .05, alpha=.66, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("Ar234DialAtlas", atlas_path, roughness=.64, metallic=.04),
        }
        for key, mat in self.mat.items():
            if key in {"glass", "sun_filter", "armour_edge", "refl_edge", "dial"}:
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
        """Planar dial/placard/needle card: authored winding kept, registered for the audit.

        `mesh()` runs recalc_face_normals, which flips lone planar faces arbitrarily and
        mirrored dial art; see tools/blender/cockpit_card_audit.py.
        """
        obj = create_card(self.group, name, verts, faces, self.mat[mat_key])
        if kind is None:
            kind = ("needle" if name.startswith("Needle")
                    else "rotor" if name in {"DirectionCard", "CompassCard"} else "card")
        self.cards.add(obj, facing, kind)
        return obj

    def placard_uv_map(self, slot_key: str):
        """Tile UVs for (BL, BR, TR, TL): placards sample only their aspect-true band."""
        spec = AR234_PLACARDS.get(slot_key)
        if spec is None:
            return ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
        return placard_uv_corners(spec[2])

    def audit_cards(self) -> None:
        """Fail the build on any back-facing, mirrored, upside-down or stretched card."""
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
            (i * n_prof + j, i * n_prof + (j + 1) % n_prof,
             (i + 1) * n_prof + (j + 1) % n_prof, (i + 1) * n_prof + j)
            for i in range(n_pts - 1) for j in range(n_prof)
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

    def screw(self, p, r: float = .0032, axis=(0, -1, 0), mat_key: str = "zinc"):
        self.disk("Screw head", p, r, .0022, mat_key, 10, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.825, .38, .32))).normalized()
        center = Vector(p) + n * .0012
        self.rod("Recessed slot", center - along * r * .60, center + along * r * .60, .00040, "black", 4)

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
        self.box(f"{key} backing", (x, y + .0024, z), (w + .004, .0035, h + .004), "steel", .0008,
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

    def placard_side(self, key: str, x: float, y: float, z: float, w_y: float, h_z: float, normal_x: float):
        self.box(f"{key} backing", (x - normal_x * .0022, y, z), (.0035, w_y + .004, h_z + .004), "steel", .0008)
        hy, hz = w_y * 0.5, h_z * 0.5
        if normal_x > 0:
            pts = [(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
        else:
            pts = [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)]
        return self.badge(key, pts)

    def placard_console(self, key: str, x: float, y: float, z: float, len_y: float, depth_x: float, side: int):
        self.box(f"{key} backing", (x, y, z - .0022), (depth_x + .004, len_y + .004, .0035), "steel", .0008)
        hy, hx = len_y * 0.5, depth_x * 0.5
        if side < 0:
            pts = [(x + hx, y - hy, z), (x + hx, y + hy, z), (x - hx, y + hy, z), (x - hx, y - hy, z)]
        else:
            pts = [(x - hx, y + hy, z), (x - hx, y - hy, z), (x + hx, y - hy, z), (x + hx, y + hy, z)]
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
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "panel")
        obj.location = xyz
        uv = obj.data.uv_layers.new().data
        for poly in obj.data.polygons:
            for li in poly.loop_indices:
                vi = obj.data.loops[li].vertex_index
                vx, _, vz = obj.data.vertices[vi].co
                u, v = .5 + .5 * vx / r, .5 + .5 * vz / r
                uv[li].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def needle(self, name: str, xyz, r: float, width: float = .0015):
        outline = [(-width, -.22 * r), (width, -.22 * r), (width, .54 * r),
                   (0, .93 * r), (-width, .54 * r)]
        obj = self.card(name, [(x, 0, z) for x, z in outline], [tuple(range(len(outline)))], "ink")
        obj.location = xyz
        self.live.append(obj)
        return obj

    def knob_sculpted(self, name: str, cx: float, cy: float, cz: float, rx: float, ry: float, rz: float, mat_key: str):
        n_u, n_v = 18, 9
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

    def instrument(
        self,
        name: str,
        x: float,
        y: float,
        z: float,
        r: float,
        action: str | None = None,
        tile: str | None = None,
        flange_mat: str = "frame",
    ):
        tier2_instrument(self, name, x, y, z, r, action, tile, flange_mat, .94,
                         TIER2_BEZEL_CODE.get(name), flange_frac=2.06, screw_r=.0020)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Ar234DialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "Ar234DialAtlas") -> None:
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

    def verify_against_exterior(self, ext: dict) -> None:
        """Audit zero exterior skin penetration and exact pilot sightline before export."""
        skin_bvh = ext["skin_bvh"]
        glass_bvh = ext["glass_bvh"]

        refl = bpy.data.objects.get("ReflectorPane")
        if refl is not None:
            pts = [refl.matrix_world @ v.co for v in refl.data.vertices]
            ctr = sum(pts, Vector((0, 0, 0))) / len(pts)
            lat_mm = abs(ctr.x - PILOT_EYE[0]) * 1000.0
            ver_mm = abs(ctr.z - PILOT_EYE[2]) * 1000.0
            print(f"ReflectorPane sightline offset: lateral={lat_mm:.2f} mm, vertical={ver_mm:.2f} mm")

        penetrations = 0
        max_pen_mm = 0.0
        worst_name = ""
        by_obj: dict[str, tuple[int, float, str]] = {}
        for obj in self.group.objects:
            if obj.type != "MESH":
                continue
            nm = obj.name
            if nm.startswith(("Inner ", "CabinShadow", "HoodPane", "ArmourPane", "ArmourEdge", "ReflectorPane")):
                continue
            mw = obj.matrix_world
            for v in obj.data.vertices:
                p = mw @ v.co
                sz, _ = sill_at(p.y)
                if p.z > sz - 0.006:
                    continue
                ox = skin_outer_x(p.y, p.z, skin_bvh)
                if abs(p.x) > ox - 0.002:
                    pen_mm = (abs(p.x) - ox) * 1000.0
                    penetrations += 1
                    prev = by_obj.get(nm, (0, 0.0, ""))
                    info = f"({p.x:+.3f},{p.y:+.3f},{p.z:+.3f}) > ox={ox:.3f}"
                    by_obj[nm] = (prev[0] + 1, max(prev[1], pen_mm), info if pen_mm >= prev[1] else prev[2])
                    if pen_mm > max_pen_mm:
                        max_pen_mm = pen_mm
                        worst_name = f"{nm} @ {info}"
        if by_obj:
            for onm, (cnt, pmm, info) in sorted(by_obj.items(), key=lambda kv: -kv[1][1]):
                print(f"  PENETRATION {onm}: {cnt} verts, max={pmm:.2f} mm @ {info}")
        print(f"Exterior skin penetration audit: {penetrations} vertices (max={max_pen_mm:.2f} mm {worst_name})")
        if penetrations > 0:
            raise RuntimeError(f"Exterior skin penetration detected: {penetrations} verts, worst: {worst_name}")

        eye_v = Vector(PILOT_EYE)
        _, _, _, dist = glass_bvh.find_nearest(eye_v)
        print(f"Pilot eye nearest canopy glazing: {dist * 1000.0:.2f} mm")

    def export(self, output: Path, ext: dict) -> None:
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

        self.verify_against_exterior(ext)

        structure = join_cockpit_meshes(
            "CockpitStructure",
            [o for o in self.group.objects if o not in self.live],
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
            obj.data.calc_loop_triangles()
            triangles += len(obj.data.loop_triangles)
            surfaces += len(obj.data.materials)
        print(f"Ar 234 B-2 Blitz cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Pressurized Lower Nose Cabin Tub, Rear Bulkhead, Seat, Yoke, Pedals, Lotfe 7K
# ---------------------------------------------------------------------------


def build_cabin(c: Ar234ShowcaseCockpit, ext: dict) -> None:
    skin_bvh = ext["skin_bvh"]

    # 1. Curved watertight lower fuselage cabin tub (Y = 2.66 .. 4.27), hugging strictly inside ExteriorSkin
    # Below the glazed sill Z_sill(y) down to FLOOR_Z; forward of Y=4.27 is the clear lower nose cone.
    ys = [2.66, 2.86, 3.09, 3.32, 3.55, 3.78, 4.01, 4.14, 4.27]
    tub_rings = []
    for y in ys:
        sz, _ = sill_at(y)
        z_hi = sz - 0.012
        z_lo = max(FLOOR_Z, skin_bottom_z(y, skin_bvh) + 0.060)
        z_lo = min(z_lo, z_hi - 0.080)
        # 5 heights from starboard sill down to floor, across floor, up to port sill
        zs_side = [
            z_hi,
            z_hi * 0.72 + z_lo * 0.28,
            z_hi * 0.42 + z_lo * 0.58,
            z_hi * 0.14 + z_lo * 0.86,
            z_lo,
        ]
        right_pts = []
        for z in zs_side:
            ox = skin_outer_x(y, z, skin_bvh) - 0.022
            ox = max(0.06, ox)
            right_pts.append((ox, y, z))
        # Floor center and mirrored port wall
        left_pts = [(-p[0], y, p[2]) for p in reversed(right_pts)]
        tub_rings.append(right_pts + [(0.0, y, z_lo)] + left_pts)
    c.skin("Pressurized cabin lower tub", tub_rings, "paint", thickness=0.010, smooth=True)

    # Smooth RLM 66 sill coaming lips bridging cleanly inward from ExteriorSkin below Inner SillL/R
    for side, sfx in ((-1, "Port"), (1, "Starboard")):
        lip_rings = []
        for y in ys:
            sz, _ = sill_at(y)
            z_s = sz - 0.014
            ox = max(0.08, skin_outer_x(y, z_s, skin_bvh) - 0.020)
            ix = max(0.05, ox - 0.055)
            pts = [(side * ox, y, z_s), (side * ix, y, z_s - 0.008)]
            lip_rings.append(pts if side > 0 else list(reversed(pts)))
        c.skin(f"{sfx} glazing sill ledge", lip_rings, "frame", thickness=0.008, smooth=False)

    # 2. RLM 02 Structural Cabin Floor Pan, Longitudinal Stringers & Ribbed Rubber Heel Mat
    fl_ys = [2.68, 3.00, 3.35, 3.70, 4.00, 4.26]
    fl_rings = []
    for y in fl_ys:
        zf = max(FLOOR_Z + 0.012, skin_bottom_z(y, skin_bvh) + 0.072)
        wx = max(0.18, skin_outer_x(y, zf, skin_bvh) - 0.036)
        fl_rings.append([(wx, y, zf), (0.0, y, zf), (-wx, y, zf)])
    c.skin("RLM 02 cabin floor pan", fl_rings, "rlm02", thickness=0.012, smooth=False)

    # Structural RLM 02 floor stringer beams (embedded cleanly into floor pan)
    for sx in (-0.28, -0.14, 0.14, 0.28):
        c.box("Floor structural stringer", (sx, 3.51, FLOOR_Z + 0.018), (.020, 1.56, .018), "rlm02", .002)

    # Curved RLM 02 fuselage frame ribs lining lower cabin sidewalls
    for ry in (2.92, 3.22, 3.52, 3.82, 4.12):
        sz, _ = sill_at(ry)
        z_top_r = sz - 0.024
        for side in (-1, 1):
            r_pts = []
            for k in range(6):
                z = FLOOR_Z + 0.020 + (z_top_r - (FLOOR_Z + 0.020)) * (k / 5.0)
                ox = skin_outer_x(ry, z, skin_bvh) - 0.034
                r_pts.append((side * ox, ry, z))
            c.tube("Sidewall structural frame rib", r_pts, .009, "rlm02", 2)

    # Riveted longitudinal sidewall stringers tying the frame ribs (IL-2 ar234-b2 sidewalls).
    for frac in (.30, .62):
        for side in (-1, 1):
            s_pts = []
            for k in range(25):
                sy = 2.92 + (4.12 - 2.92) * k / 24.0
                sz, _ = sill_at(sy)
                z = FLOOR_Z + 0.020 + (sz - 0.024 - (FLOOR_Z + 0.020)) * frac
                s_pts.append((side * (skin_outer_x(sy, z, skin_bvh) - 0.031), sy, z))
            c.tube("Sidewall riveted stringer", s_pts, .0055, "rlm02", 2)
            rivet_polyline(c, "Sidewall stringer rivet", s_pts, lambda _p, sd=side: (-sd, 0.0, 0.0), .0050,
                           every=2, radius=.0016, skip_ends=1)

    # Ribbed dark vulcanized rubber pilot heel mat on floor (Y = 3.28 .. 4.18)
    c.box("Rubber pilot heel mat", (0.0, 3.74, FLOOR_Z + 0.026), (.40, .86, .010), "rubber", .002)
    for k in range(11):
        my = 3.36 + k * 0.076
        c.box("Heel mat tread rib", (0.0, my, FLOOR_Z + 0.033), (.36, .012, .005), "rubber", .001)

    # 3. Pressurized Aft Cabin Bulkhead (Y = 2.660) — full airtight pressure dome & frame
    # Sample exact contour inside ExteriorSkin + ExteriorGlass at Y = 2.660
    bh_pts: list[tuple[float, float]] = []
    sz_bh, _ = sill_at(AFT_BULKHEAD_Y)
    # Right side bottom -> sill -> arch over roof -> port sill -> bottom
    z_bot_bh = FLOOR_Z + 0.005
    for k in range(5):
        z = z_bot_bh + (sz_bh - 0.014 - z_bot_bh) * (k / 4.0)
        ox = skin_outer_x(AFT_BULKHEAD_Y, z, skin_bvh) - 0.020
        bh_pts.append((ox, z))
    arch_bh = sample_nose_glass_ring(AFT_BULKHEAD_Y, ext["glass_bvh"], count=17, inset=0.012)
    for px, _, pz in arch_bh:
        bh_pts.append((px, pz))
    for k in range(4, -1, -1):
        z = z_bot_bh + (sz_bh - 0.014 - z_bot_bh) * (k / 4.0)
        ox = skin_outer_x(AFT_BULKHEAD_Y, z, skin_bvh) - 0.020
        bh_pts.append((-ox, z))
    c.plate("Pressurized aft cabin bulkhead", bh_pts, AFT_BULKHEAD_Y, .022, "rlm02", .003)

    # Heavy circular pressure-bulkhead stiffening ring & vertical I-stiffeners
    for sx in (-0.28, -0.14, 0.14, 0.28):
        c.box("Bulkhead vertical stiffener", (sx, AFT_BULKHEAD_Y + 0.026, -0.18), (.024, .018, .72), "frame", .003)
    for sz_b in (-0.42, -0.18, 0.06):
        w_b = skin_outer_x(AFT_BULKHEAD_Y, sz_b, skin_bvh) * 1.72 if sz_b < sz_bh else 0.72
        c.box("Bulkhead horizontal stiffener", (0.0, AFT_BULKHEAD_Y + 0.026, sz_b), (min(0.94, w_b), .018, .022), "frame", .003)

    # Forward cabin footwell closeout bulkhead (Y = 4.24) + side cheek seals bridging flush to curved tub
    sz_nose, _ = sill_at(4.24)
    z_nb = max(FLOOR_Z, skin_bottom_z(4.24, skin_bvh) + 0.060)
    ox_nt_full = max(0.08, skin_outer_x(4.24, sz_nose - 0.015, skin_bvh) - 0.018)
    ox_nb_full = max(0.06, skin_outer_x(4.24, z_nb, skin_bvh) - 0.018)
    ox_nt = min(0.375, ox_nt_full)
    ox_nb = min(0.375, ox_nb_full)
    c.plate("Forward nose lower bulkhead", [
        (-ox_nb, z_nb), (ox_nb, z_nb), (ox_nt, sz_nose - 0.014), (-ox_nt, sz_nose - 0.014),
    ], 4.235, .016, "paint", .002)
    # Angled cheek closeouts sealing the footwell corners flush against the curved lower sidewalls (zero slivers!)
    for side, sfx in ((-1, "Port"), (1, "Starboard")):
        c.plate(f"{sfx} footwell cheek closeout", [
            (side * 0.360, z_nb), (side * ox_nb_full, z_nb),
            (side * ox_nt_full, sz_nose - 0.012), (side * 0.360, sz_nose - 0.012),
        ], 4.195, .018, "paint", .002)

    # 4. Armoured Pilot Seat, Leather Cushions, Webbing Harness & Headrest (Y = 2.86 .. 3.24)
    seat_y = 2.940
    # Heavy welded tubular steel seat adjustment frame anchored to floor & pressurized bulkhead
    for sx in (-0.215, 0.215):
        c.rod("Seat vertical guide rail", (sx, 2.710, FLOOR_Z + 0.015), (sx, 2.710, 0.140), .012, "steel", 14)
        c.rod("Seat lower strut", (sx, 2.710, -0.450), (sx, 3.210, -0.450), .012, "steel", 14)
        c.rod("Seat front leg", (sx, 3.190, FLOOR_Z + 0.015), (sx, 3.190, -0.440), .011, "steel", 12)
        c.rod("Seat diagonal brace", (sx, 2.710, -0.580), (sx, 3.180, -0.450), .009, "steel", 12)
        c.rod("Seat upper bulkhead link", (sx, 2.660, 0.045), (sx, 2.855, 0.030), .011, "steel", 12)

    # Bucket seat pan, side bolsters, and armoured backrest plate (reclined +12 deg backward)
    c.box("Seat bucket pan", (0.0, 3.040, -0.435), (.440, .420, .024), "paint", .005)
    for sx in (-0.220, 0.220):
        c.box("Seat side bolster", (sx, 3.040, -0.355), (.022, .400, .175), "paint", .005)
    c.box("Seat armour backrest", (0.0, 2.845, -0.145), (.420, .024, .570), "frame", .006,
          rotation=(math.radians(12.0), 0, 0))
    # Dark pebbled leather parachute-pack seat cushion & quilted lumbar pad
    c.box("Leather seat cushion", (0.0, 3.050, -0.398), (.396, .375, .054), "leather", .014, smooth=True)
    c.box("Leather seat backrest pad", (0.0, 2.872, -0.165), (.380, .038, .480), "leather", .012,
          rotation=(math.radians(12.0), 0, 0), smooth=True)
    # Padded leather headrest & armoured headplate (clear of eye: Y = 2.77 vs eye Y = 3.25 -> 480 mm!)
    c.box("Armour headrest plate", (0.0, 2.728, 0.185), (.260, .024, .185), "frame", .006)
    for sx, sfx in ((-0.095, "L"), (0.095, "R")):
        c.box(f"Headrest bulkhead strut {sfx}", (sx, 2.700, 0.185), (.024, .056, .024), "steel", .003)
    c.box("Headrest strut crossbrace", (0.0, 2.700, 0.185), (.210, .024, .024), "steel", .003)
    c.box("Leather headrest cushion", (0.0, 2.762, 0.188), (.210, .052, .135), "leather", .016, smooth=True)

    # Four-point Luftwaffe tan webbing harness + cast steel quick-release box (flush on reclined backrest!)
    for sx in (-0.115, 0.115):
        c.strip("Shoulder harness strap", (sx, 2.820, 0.042), (sx * 0.72, 2.902, -0.382), .044, .018, "webbing")
        c.strip("Lap harness strap", (sx * 1.88, 3.040, -0.375), (sx * 0.10, 3.085, -0.365), .044, .008, "webbing")
    c.disk("Harness quick-release buckle", (0.0, 3.085, -0.365), .028, .018, "steel", 20, (0, 1, 0))
    c.disk("Harness release cap", (0.0, 3.095, -0.365), .018, .006, "alloy", 18, (0, 1, 0))

    # 5. Iconic Arado Twin-Horn Control Column (Steuersäule) + Ribbed Floor Boot
    # Anchored on floor at (0.0, 3.66, FLOOR_Z + 0.025), rising cleanly to twin-horn yoke at Z = -0.220
    c.disk("Control column base flange", (0.0, 3.660, FLOOR_Z + 0.032), .068, .014, "frame", 24, (0, 0, 1))
    for k in range(5):
        rb = 0.056 - k * 0.0065
        c.disk("Control column bellows fold", (0.0, 3.660, FLOOR_Z + 0.046 + k * 0.017),
               rb, .014, "rubber", 22, (0, 0, 1))
    # Main tubular alloy shaft leaning gently aft toward pilot
    c.tube("Arado control column shaft", [
        (0.0, 3.660, FLOOR_Z + 0.095),
        (0.0, 3.635, -0.390),
        (0.0, 3.600, -0.270),
    ], .018, "steel", 3)
    # Central yoke boss + bomb-release / radio hub, carrying the column-mounted Bo-Uk 1 Borduhr
    c.box("Arado control yoke hub", (0.0, 3.595, -0.258), (.072, .054, .054), "frame", .008)
    c.instrument("Clock", 0.0, 3.560, -0.258, 0.020, None, flange_mat="black")
    # Sculpted twin-horn Arado control yoke (U-shaped cast alloy horns with wrapped black Bakelite grips!)
    for side in (-1, 1):
        horn_pts = [
            (side * 0.028, 3.595, -0.258),
            (side * 0.088, 3.595, -0.252),
            (side * 0.118, 3.592, -0.225),
            (side * 0.118, 3.586, -0.175),
            (side * 0.104, 3.584, -0.145),
        ]
        c.tube(f"Arado yoke horn {'R' if side > 0 else 'L'}", horn_pts, .0135, "black", 3)
        c.knob_sculpted(f"Yoke horn endcap {'R' if side > 0 else 'L'}",
                        side * 0.104, 3.584, -0.142, .015, .015, .012, "black")
    # Red bomb-release thumb button (Abwurfknopf) on starboard horn + R/T trigger on port horn
    c.disk("Bomb release button bezel", (0.106, 3.571, -0.165), .009, .006, "steel", 16, (0, 1, 0))
    c.disk("Bomb release thumb button", (0.106, 3.566, -0.165), .0068, .007, "red", 16, (0, 1, 0))
    c.disk("Radio push-to-talk button", (-0.106, 3.568, -0.165), .0065, .006, "yellow", 14, (0, 1, 0))

    # 6. Cast Luftwaffe Rudder Pedals (Seitensteuerpedale) on Forward Nose Floor (Y = 4.08)
    c.rod("Rudder torque crossbar", (-0.270, 4.130, FLOOR_Z + 0.044), (0.270, 4.130, FLOOR_Z + 0.044), .014, "steel", 16)
    for side in (-1, 1):
        px = side * 0.175
        c.box("Rudder pedal floor bracket", (px, 4.130, FLOOR_Z + 0.040), (.046, .064, .052), "frame", .004)
        c.tube("Rudder pedal arm", [
            (px, 4.130, FLOOR_Z + 0.044),
            (px, 4.100, -0.515),
            (px, 4.070, -0.450),
        ], .010, "steel", 2)
        c.box("Cast rudder pedal plate", (px, 4.065, -0.468), (.082, .016, .142), "alloy", .004,
              rotation=(math.radians(-16.0), 0, 0))
        c.box("Rudder pedal heel stirrup", (px, 4.052, -0.532), (.086, .036, .014), "steel", .002)
        c.strip("Rudder pedal toe strap", (px - 0.036, 4.050, -0.455), (px + 0.036, 4.050, -0.455),
                .024, .005, "leather")

    # 7. Iconic Centre Lotfe 7K Tachometric Bombsight Column (Y = 4.10 .. 4.24, forward glazed nose)
    # Bolted to forward nose floor, rising cleanly below & ahead of compact Gerätebrett
    ly = 4.185
    c.disk("Lotfe 7K floor flange", (0.0, ly, FLOOR_Z + 0.032), .078, .018, "frame", 24, (0, 0, 1))
    # Stabilized gimbal pedestal legs bolted to floor
    for side in (-1, 1):
        c.rod("Lotfe 7K gimbal leg", (side * 0.052, ly + 0.020, FLOOR_Z + 0.038),
              (side * 0.036, ly - 0.015, -0.340), .011, "steel", 14)
    c.rod("Lotfe 7K main optical barrel", (0.0, ly, FLOOR_Z + 0.042), (0.0, ly - 0.020, -0.215), .028, "black", 24)
    c.disk("Lotfe 7K lower objective lens", (0.0, ly, FLOOR_Z + 0.040), .024, .008, "optic", 20, (0, 0, 1))
    # Tachometric gyro-stabilized drive drum & brass altitude/speed/drift dials
    c.box("Lotfe 7K gyro housing", (0.0, ly - 0.018, -0.255), (.118, .128, .096), "black", .010)
    c.placard_front("Lotfe", 0.0, ly - 0.084, -0.255, .086, .026)
    for side in (-1, 1):
        c.disk("Lotfe 7K setting drum", (side * 0.068, ly - 0.018, -0.245), .024, .016, "brass", 20, (1, 0, 0))
        c.disk("Lotfe 7K Vernier knob", (side * 0.082, ly - 0.018, -0.245), .013, .014, "black", 16, (1, 0, 0))
        c.disk("Lotfe 7K drift knob", (side * 0.066, ly - 0.052, -0.285), .014, .014, "steel", 16, (1, 0, 0))
    # Upper angled eyepiece periscope head & dark rubber forehead rest
    c.tube("Lotfe 7K eyepiece neck", [
        (0.0, ly - 0.025, -0.212),
        (0.0, ly - 0.065, -0.155),
        (0.0, ly - 0.105, -0.135),
    ], .020, "black", 3)
    c.disk("Lotfe 7K eyepiece bezel", (0.0, ly - 0.112, -0.132), .024, .014, "steel", 20, (0, 1, 0.25))
    c.disk("Lotfe 7K eyepiece lens", (0.0, ly - 0.118, -0.130), .017, .006, "optic", 18, (0, 1, 0.25))
    c.box("Lotfe 7K rubber brow rest", (0.0, ly - 0.106, -0.106), (.068, .026, .018), "rubber", .006, smooth=True)


# ---------------------------------------------------------------------------
# Multi-Pane Glazed-Nose Greenhouse Framing (`Inner *`), Glazing & Overhead RF 2C
# ---------------------------------------------------------------------------


def build_canopy(c: Ar234ShowcaseCockpit, ext: dict) -> None:
    glass_bvh = ext["glass_bvh"]

    # 1. Sample exact ExteriorGlass arch rings from aft bow (Y = 2.63) to nose cap (Y = 4.93)
    # Key bow stations align directly with ExteriorGlass patch subdivisions!
    bow_ys = [2.63, 3.09, 3.55, 4.01, 4.47, 4.93]
    # Build dense smooth loft stations between every bow (4 subdivisions per bay -> 21 rings)
    ring_ys: list[float] = []
    for y0, y1 in zip(bow_ys, bow_ys[1:]):
        for k in range(4):
            ring_ys.append(y0 + (y1 - y0) * (k / 4.0))
    ring_ys.append(bow_ys[-1])

    # 33 points per arch:
    #   idx 0..10  : Starboard side glazing (18..66 deg)
    #   idx 10..22 : Top roof/windscreen glazing (66..114 deg)
    #   idx 22..32 : Port side glazing (114..162 deg)
    n_arc = 33
    idx_top_r = 10
    idx_top_l = 22
    idx_mid_r = 5
    idx_mid_l = 27
    idx_crown = 16

    rings = [sample_nose_glass_ring(y, glass_bvh, count=n_arc, inset=0.004) for y in ring_ys]

    # Separate ArmourPane (forward central windscreen bay: Y = 4.01 .. 4.47, indices 10..22)
    # from HoodPane (all surrounding bays), sharing exact boundary vertices -> 0.00 mm mount gap!
    i_wind_start = 12  # Y = 4.01
    i_wind_end = 16    # Y = 4.47

    armour_rings = [r[idx_top_r:idx_top_l + 1] for r in rings[i_wind_start:i_wind_end + 1]]
    armour_pane = c.skin("ArmourPane", armour_rings, "glass", smooth=True)
    c.live.append(armour_pane)

    # Subtle green laminated ArmourEdge ribbon around the perimeter of ArmourPane
    a_perim = (
        list(armour_rings[0])
        + [armour_rings[k][-1] for k in range(1, len(armour_rings))]
        + list(reversed(armour_rings[-1][:-1]))
        + [armour_rings[k][0] for k in range(len(armour_rings) - 2, -1, -1)]
    )
    a_in = [tuple(Vector(p) + (Vector((0.0, p[1], -0.25)) - Vector(p)).normalized() * 0.012) for p in a_perim]
    n_p = len(a_perim)
    edge_faces = [(i, (i + 1) % n_p, n_p + (i + 1) % n_p, n_p + i) for i in range(n_p - 1)]
    c.live.append(c.mesh("ArmourEdge", [*a_perim, *a_in], edge_faces, "armour_edge", smooth=False))

    # Build HoodPane from all remaining glazing bays (exact shared seams with ArmourPane)
    hood_parts = []
    # Aft top + side bays (Y = 2.63 .. 4.01)
    hood_parts.append(c.skin("Hood aft glazing", rings[:i_wind_start + 1], "glass", smooth=True))
    # Starboard & Port side bays alongside ArmourPane (Y = 4.01 .. 4.47)
    hood_parts.append(c.skin("Hood mid starboard glazing",
                             [r[:idx_top_r + 1] for r in rings[i_wind_start:i_wind_end + 1]], "glass", smooth=True))
    hood_parts.append(c.skin("Hood mid port glazing",
                             [r[idx_top_l:] for r in rings[i_wind_start:i_wind_end + 1]], "glass", smooth=True))
    # Forward nose-cone glazing bay (Y = 4.47 .. 4.93)
    hood_parts.append(c.skin("Hood forward nose glazing", rings[i_wind_end:], "glass", smooth=True))
    c.live.append(join_meshes("HoodPane", hood_parts, c.group, provenance=False))

    # 2. Structural Beveled RLM 66 Greenhouse Frames (`Inner *`) hugged 4 mm inside ExteriorGlass
    # Each transverse bow is split into starboard, top, and port pane segments and each longitudinal
    # mullion into bay segments so every multi-pane member matches real Ar 234 framing cleanly
    # (section width <= 24 mm, PCA depth <= 26 mm <= 35 mm allowance!).
    bow_prof = [
        (-0.0095, 0.0000), (0.0095, 0.0000),
        (0.0105, 0.0035), (0.0095, 0.0110),
        (0.0060, 0.0145), (0.0045, 0.0170),
        (-0.0045, 0.0170), (-0.0060, 0.0145),
        (-0.0095, 0.0110), (-0.0105, 0.0035),
    ]
    rail_prof = [
        (-0.0080, 0.0000), (0.0080, 0.0000),
        (0.0090, 0.0030), (0.0080, 0.0110),
        (0.0050, 0.0140), (-0.0050, 0.0140),
        (-0.0080, 0.0110), (-0.0090, 0.0030),
    ]
    sill_prof = [
        (-0.0105, 0.0000), (0.0105, 0.0000),
        (0.0115, 0.0040), (0.0105, 0.0145),
        (0.0065, 0.0175), (-0.0065, 0.0175),
        (-0.0105, 0.0145), (-0.0115, 0.0040),
    ]

    shadows = []
    bow_specs = (
        ("AftBow", 0, bow_prof, (4, 10, 16, 22, 28)),
        ("MidBow", 4, rail_prof, (6, 16, 26)),
        ("MainBow", 8, bow_prof, (4, 10, 16, 22, 28)),
        ("WindscreenBow", 12, bow_prof, (4, 10, 16, 22, 28)),
        ("NoseBow", 16, rail_prof, (6, 16, 26)),
        ("NoseCapBow", 20, rail_prof, (8, 16, 24)),
    )
    for btag, r_idx, prof, screw_idxs in bow_specs:
        ring_pts = rings[r_idx]
        by = ring_ys[r_idx]
        sz_b, _ = sill_at(by)
        ctr = Vector((0.0, by, sz_b - 0.16))
        for seg_sfx, seg_pts in (
            ("R", ring_pts[:idx_top_r + 1]),
            ("Top", ring_pts[idx_top_r:idx_top_l + 1]),
            ("L", ring_pts[idx_top_l:]),
        ):
            c.swept_section(
                f"Inner {btag}{seg_sfx}", seg_pts, prof,
                lambda p, cc=ctr: (cc - p).normalized(),
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6),
            )
        shadows.append(c.tube(f"CanopyShadow {btag}", ring_pts, .006, "frame", 2))
        # Domed rivets along the bow's inner flange, and node gussets where the rails cross.
        depth = .0170 if prof is bow_prof else .0140
        rivet_polyline(c, f"Greenhouse {btag} rivet", ring_pts, lambda p, cc=ctr: (cc - p).normalized(), depth,
                       every=2, radius=.0016, skip_ends=1)
        for ri in (idx_mid_r, idx_top_r, idx_top_l, idx_mid_l):
            gp = Vector(ring_pts[ri])
            gn = (ctr - gp).normalized()
            along = Vector(ring_pts[ri + 1]) - Vector(ring_pts[ri - 1])
            node_gusset(c, f"Greenhouse {btag} node gusset", gp + gn * (depth + .0004), gn, along, .028)
        for si in screw_idxs:
            p = Vector(ring_pts[si])
            in_n = (ctr - p).normalized()
            c.screw(tuple(p + in_n * .017), .0026, tuple(in_n))

    # Longitudinal greenhouse rails & mullions split into individual bay segments between bows
    def _rail_inward(p: Vector) -> Vector:
        sz_p, _ = sill_at(p.y)
        return (Vector((0.0, p.y, sz_p - 0.16)) - p).normalized()

    long_rails = (
        ("SillR", [r[0] for r in rings], sill_prof, 5),
        ("SillL", [r[-1] for r in rings], sill_prof, 5),
        ("UpperRailR", [r[idx_top_r] for r in rings], rail_prof, 5),
        ("UpperRailL", [r[idx_top_l] for r in rings], rail_prof, 5),
        ("MidRailR", [r[idx_mid_r] for r in rings], rail_prof, 5),
        ("MidRailL", [r[idx_mid_l] for r in rings], rail_prof, 5),
        ("RoofSpine", [r[idx_crown] for r in rings[:i_wind_start + 1]], rail_prof, 3),
    )
    for rtag, rpts, prof, n_bays in long_rails:
        for b in range(n_bays):
            seg = rpts[b * 4:(b + 1) * 4 + 1]
            c.swept_section(
                f"Inner {rtag} Bay{b}", seg, prof, _rail_inward,
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5),
            )
        shadows.append(c.tube(f"CanopyShadow {rtag}", rpts, .0055, "frame", 2))
        rdepth = .0175 if prof is sill_prof else .0140
        rivet_polyline(c, f"Greenhouse {rtag} rivet", rpts, _rail_inward, rdepth, every=2, radius=.0015,
                       skip_ends=1)

    # Overhead canopy hatch locking handle & starboard grab bar (mounted cleanly to Inner MainBow/UpperRail)
    p_lock = Vector(rings[8][idx_top_l])
    in_lock = _rail_inward(p_lock)
    c.box("Hatch lock latch box", tuple(p_lock + in_lock * 0.022), (.024, .082, .022), "frame", .004)
    c.rod("Hatch lock red handle",
          tuple(p_lock + in_lock * 0.032 + Vector((0, -0.030, 0))),
          tuple(p_lock + in_lock * 0.032 + Vector((0, 0.048, -0.015))),
          .0065, "red", 14)

    # 3. Iconic Overhead RF 2C Periscope / Rearview Sight Housing (Y = 3.62 .. 4.01, Z = +0.295 .. +0.365)
    # Anchored cleanly onto Inner RoofSpine & Inner WindscreenBow, well above PILOT_EYE (Z = +0.160 -> 140+ mm clear!)
    p_roof_fwd = Vector(rings[12][idx_crown])  # Y = 4.01, Z ~ 0.384
    p_roof_mid = Vector(rings[8][idx_crown])   # Y = 3.55, Z ~ 0.376
    peri_z_top = min(p_roof_fwd.z, p_roof_mid.z) - 0.014  # ~ 0.362
    c.box("RF 2C roof mounting flange", (0.0, 3.840, peri_z_top), (.110, .340, .016), "frame", .004)
    for bx in (-0.042, 0.042):
        for by in (3.700, 3.980):
            c.screw((bx, by, peri_z_top - 0.009), .0028, (0, 0, -1))
    # Horizontal periscope optical tube & cast angled rearview mirror prism box
    c.box("RF 2C periscope prism housing", (0.0, 3.860, peri_z_top - 0.032), (.082, .165, .054), "black", .016,
          smooth=True)
    c.rod("RF 2C vertical turret tube", (0.0, 3.940, peri_z_top - 0.030), (0.0, 3.940, peri_z_top + 0.008), .028, "frame", 20)
    c.rod("RF 2C optical barrel", (0.0, 3.790, peri_z_top - 0.038), (0.0, 3.680, peri_z_top - 0.056), .020, "steel", 20)
    # Sculpted eyepiece: knurled focus ring on the barrel, steel bezel and a flared rubber eyecup.
    eye_ax = Vector((0.0, -1.0, -0.16)).normalized()
    eye_o = Vector((0.0, 3.690, peri_z_top - 0.053))
    knurl = [(.0215 + (.0016 if j % 2 else 0.0), -.014 + .028 * j / 13) for j in range(14)]
    lathe(c, "RF 2C knurled focus ring", eye_o + eye_ax * .010, eye_ax,
          [(.0185, -.014)] + knurl + [(.0185, .014)], "steel", 36, smooth=False)
    lathe(c, "RF 2C eyepiece bezel", eye_o + eye_ax * .028, eye_ax,
          [(.0150, -.004), (.0225, -.004), (.0240, .002), (.0205, .006), (.0150, .006)], "steel", 32)
    lathe(c, "RF 2C eyepiece rubber cup", eye_o + eye_ax * .034, eye_ax,
          [(.0160, .000), (.0230, .000), (.0262, .010), (.0300, .019), (.0282, .023), (.0236, .016),
           (.0170, .006)], "rubber", 32)
    c.disk("RF 2C eyepiece optic", tuple(eye_o + eye_ax * .036), .0150, .004, "optic", 24, tuple(-eye_ax))
    for side in (-1, 1):
        c.disk("RF 2C azimuth clamp knob", (side * 0.048, 3.840, peri_z_top - 0.032), .010, .010, "brass", 16, (1, 0, 0))

    c.live.append(join_meshes("CabinShadowCanopy", shadows, c.group, provenance=False))


# ---------------------------------------------------------------------------
# Compact Low-Slung Gerätebrett (Preserving Panoramic Glazed Nose) & Revi 16B
# ---------------------------------------------------------------------------


def build_panel(c: Ar234ShowcaseCockpit, ext: dict) -> None:
    panel_y = PANEL_Y  # 3.950
    blind_y = BLIND_Y  # 3.930

    # Compact low-slung Ar 234 B-2 centre instrument panel (X in [-0.315, +0.315], Z in [-0.235, +0.075])
    # Leaves wide glazed nose visibility left, right, and downward around the pedestal!
    panel_outline = [
        (-0.315, -0.235), (0.315, -0.235),
        (0.315, -0.020), (0.285, 0.048),
        (0.220, 0.074), (-0.220, 0.074),
        (-0.285, 0.048), (-0.315, -0.020),
    ]
    c.plate("Ar 234 centre main panel backing", panel_outline, panel_y + 0.002, .020, "frame", .003)
    # Single-sided pilot-facing crinkle-enamel fascia (exact -Y normal toward pilot eye!)
    main_face = c.mesh(
        "Ar 234 centre main panel",
        [(x, panel_y, z) for x, z in panel_outline],
        [tuple(range(len(panel_outline)))],
        "panel",
    )
    if main_face.data.polygons and main_face.data.polygons[0].normal.y > 0:
        main_face.data.flip_normals()

    # Rear instrument enclosure shroud & tubular steel mounting legs down to floor & sidewalls
    # (watertight from all angles, zero floating gauges, zero exterior penetration!)
    c.box("Instrument panel rear shroud", (0.0, panel_y + 0.068, -0.080), (.590, .105, .280), "frame", .008)
    for side in (-1, 1):
        # Diagonal tubular pedestal legs to floor pan (keeps centre open for Lotfe 7K & pedals!)
        c.tube("Panel support pedestal leg", [
            (side * 0.255, panel_y + 0.045, -0.225),
            (side * 0.275, panel_y + 0.045, -0.430),
            (side * 0.285, panel_y + 0.035, FLOOR_Z + 0.022),
        ], .013, "frame", 3)
        # Side brace arm into curved cabin sidewall below sill
        ox_br = skin_outer_x(panel_y, -0.150, ext["skin_bvh"]) - 0.024
        c.rod("Panel lateral wall strut", (side * 0.305, panel_y + 0.035, -0.150),
              (side * ox_br, panel_y + 0.035, -0.150), .011, "frame", 12)
        c.box("Panel mount flange", (side * 0.292, panel_y + 0.012, -0.040), (.030, .026, .030), "frame", .003)
        c.screw((side * 0.292, panel_y - 0.002, -0.040), .0036)

    # Compact matte anti-glare hood & rolled dark leather brow along top of panel (Z = +0.082)
    c.box("Panel glare shield top deck", (0.0, panel_y + 0.052, 0.076), (.470, .148, .012), "paint", .003)
    brow_pts = [(x * 0.985, panel_y - 0.010, z + 0.005) for x, z in panel_outline[3:7]]
    c.tube("Rolled leather glare brow", brow_pts, .0105, "leather", 4)

    # Shock-mounted Blind-Flying Sub-Panel (Geräteträger Fl 22000) — port/centre six-pack
    blind_outline = [
        (-0.270, -0.125), (0.038, -0.125),
        (0.042, 0.048), (0.012, 0.062),
        (-0.215, 0.062), (-0.264, 0.035),
        (-0.276, -0.030),
    ]
    c.plate("Blind-flight shock gasket", [(x * 0.99, z) for x, z in blind_outline], blind_y + .012, .010, "rubber", .002)
    c.plate("Blind-flight board backing", blind_outline, blind_y + 0.002, .014, "frame", .0025)
    blind_face = c.mesh(
        "Blind-flight board Fl 22000",
        [(x, blind_y, z) for x, z in blind_outline],
        [tuple(range(len(blind_outline)))],
        "blind",
    )
    if blind_face.data.polygons and blind_face.data.polygons[0].normal.y > 0:
        blind_face.data.flip_normals()
    for sx, sz in ((-0.256, -0.110), (-0.250, 0.025), (0.028, 0.046), (0.024, -0.110)):
        c.disk("Blind-panel shock mount", (sx, blind_y - 0.005, sz), .0085, .009, "rubber", 14)
        c.screw((sx, blind_y - 0.010, sz), .0034)

    # Port / Centre Blind-Flying Six-Pack (Airspeed 0..900 km/h, Horizon + SlipBall, Climb m/s,
    # Altitude 100 m / km, Führer-Tochterkompaß, Machmeter)
    flight_instruments = (
        ("Airspeed", -0.208, 0.006, 0.036, "needle", "black"),
        ("Horizon", -0.112, 0.008, 0.042, "horizon", "frame"),
        ("Climb", -0.014, 0.006, 0.035, "needle", "frame"),
        ("Altitude", -0.208, -0.082, 0.036, None, "black"),
        ("Direction", -0.112, -0.082, 0.038, "card", "frame"),
        ("Mach", -0.014, -0.082, 0.033, None, "frame"),
    )
    for name, ix, iz, ir, action, fmat in flight_instruments:
        c.instrument(name, ix, blind_y - 0.003, iz, ir, action, flange_mat=fmat)

    # Dual-pointer Altimeter (main 100 m + inner km inset)
    c.face("Altitude km inset", (-0.208, blind_y - 0.009, -0.095), 0.012, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.208, blind_y - 0.0125, -0.095), 0.011, 0.0008)
    c.needle("NeedleAltitude", (-0.208, blind_y - 0.0145, -0.082), 0.032, 0.0016)
    c.disk("Altimeter pivot pin", (-0.208, blind_y - 0.016, -0.082), 0.0034, 0.002, "black", 14)

    # Live SlipBall tucked cleanly at lower arc of Artificial Horizon
    c.live.append(c.disk("SlipBall", (-0.112, blind_y - 0.017, -0.024), 0.0038, 0.005, "ink", 18))

    # Starboard Twin Jumo 004B Engine & Fuel Instrument Bank (on main panel)
    engine_instruments = (
        ("RpmLeft", 0.098, 0.014, 0.036, "needle", "RpmLeft", "black"),
        ("RpmRight", 0.194, 0.014, 0.036, "needle", "RpmRight", "black"),
        ("GasTempLeft", 0.098, -0.068, 0.031, "needle", "GasTempLeft", "frame"),
        ("GasTempRight", 0.194, -0.068, 0.031, "needle", "GasTempRight", "frame"),
        ("FuelFront", 0.098, -0.144, 0.028, "needle", "FuelFront", "frame"),
        ("FuelRear", 0.194, -0.144, 0.028, "needle", "FuelRear", "frame"),
        ("FuelPressure", 0.268, -0.068, 0.023, None, "FuelPressure", "frame"),
        ("GasPressure", 0.268, -0.004, 0.021, None, "GasPressure", "frame"),
        ("OilPressure", 0.268, -0.144, 0.023, None, "OilPressure", "frame"),
    )
    for name, ix, iz, ir, action, tile_key, fmat in engine_instruments:
        c.instrument(name, ix, panel_y - 0.003, iz, ir, action, tile=tile_key, flange_mat=fmat)

    # Lower Port Main Panel: Undercarriage Lamp Box (GearUp, GearDownLeft, GearDownRight)
    # (Bo-Uk 1 Borduhr is moved to the control column hub, per Teil 9A p169.)
    c.box("Undercarriage indicator housing", (-0.148, panel_y - 0.012, -0.188), (.106, .026, .052), "frame", .004)
    c.placard_front("Gear", -0.148, panel_y - 0.027, -0.173, .082, .020)
    for gx, gname, gmat in (
        (-0.176, "GearDownLeft", "green"),
        (-0.148, "GearUp", "red"),
        (-0.120, "GearDownRight", "green"),
    ):
        c.disk("Gear lamp bezel", (gx, panel_y - 0.026, -0.200), .0092, .005, "steel", 18)
        c.live.append(c.disk(gname, (gx, panel_y - 0.029, -0.200), .0066, .006, gmat, 18))

    # Lower Centre Main Panel: Ar 234 Warning Placard + Bomb-Release Master Arming Toggles
    c.placard_front("Warning", -0.012, panel_y - 0.006, -0.156, .130, .030)
    c.box("Bomb release switch box", (-0.012, panel_y - 0.012, -0.204), (.128, .024, .038), "black", .004)
    for k, sx in enumerate((-0.054, -0.026, 0.002, 0.030)):
        c.disk("Bomb switch nut", (sx, panel_y - 0.025, -0.204), .0058, .005, "steel", 14)
        c.rod("Bomb switch lever", (sx, panel_y - 0.027, -0.204),
              (sx, panel_y - 0.040, -0.197 if k % 2 == 0 else -0.211), .0022, "alloy", 10)

    # Lower Starboard Main Panel: Front-Facing 3-Axis Trim Gauge Pod (live Stabiliser + live RudderTrim + RollTrim)
    c.box("Trim indicator subpanel", (0.180, panel_y - 0.012, -0.212), (.210, .026, .048), "frame", .004)
    c.instrument("Stabiliser", 0.112, panel_y - 0.025, -0.212, 0.020, "needle", flange_mat="frame")
    c.instrument("RudderTrim", 0.178, panel_y - 0.025, -0.212, 0.020, "needle", flange_mat="frame")
    c.instrument("RollTrim", 0.244, panel_y - 0.025, -0.212, 0.020, None, flange_mat="frame")

    # Compact Dead-Centre Revi 16B / BZA Reflector Sight on Glare Shield
    # PILOT_EYE = (0.0, 3.250, +0.160). ReflectorPane centered at (0.0, 3.875, +0.160) -> 0.00 mm sightline error!
    sx = 0.0
    sy = REFLECTOR_Y  # 3.875
    sz = PILOT_EYE[2]  # +0.160
    c.box("Revi glare base plate", (sx, panel_y + 0.032, 0.085), (.092, .112, .014), "frame", .004)
    for bx in (-0.034, 0.034):
        for by in (panel_y - 0.008, panel_y + 0.072):
            c.disk("Revi base bolt", (bx, by, 0.094), .0038, .005, "alloy", 6, (0, 0, 1))
    for side in (-1, 1):
        c.tube("Revi pedestal arm", [
            (side * 0.026, panel_y + 0.036, 0.090),
            (side * 0.024, sy + 0.030, 0.098),
            (side * 0.021, sy, 0.106),
        ], .0075, "frame", 3)

    c.box("Revi 16B optical body", (sx, sy, 0.114), (.068, .078, .046), "black", .008)
    for rz in (0.104, 0.114, 0.124):
        c.box("Revi cooling rib", (sx, sy, rz), (.072, .058, .0030), "frame", .0008)
    c.placard_front("Sight", sx, sy - 0.041, 0.110, .054, .018)
    c.box("Revi leather crash pad", (sx, sy - 0.039, 0.132), (.072, .018, .016), "leather", .005, smooth=True)
    c.disk("Revi brightness rheostat", (-0.038, sy, 0.114), .0085, .009, "brass", 16, (1, 0, 0))
    c.disk("Revi range drum", (0.038, sy, 0.114), .0085, .009, "steel", 16, (1, 0, 0))
    c.disk("Collimator bezel", (sx, sy, 0.138), .022, .007, "steel", 24, (0, 0, 1))
    c.disk("Collimator lens", (sx, sy, 0.143), .017, .004, "optic", 20, (0, 0, 1))

    # Crisp ReflectorPane centered dead-on (0.0, 3.875, +0.160)
    rw = 0.040
    reflector = [
        (sx - rw, sy - 0.019, sz - 0.026),
        (sx + rw, sy - 0.019, sz - 0.026),
        (sx + rw, sy + 0.019, sz + 0.026),
        (sx - rw, sy + 0.019, sz + 0.026),
    ]
    c.pane("ReflectorPane", reflector)
    glass_mesh = c.live[-1].data
    bm = bmesh.new()
    bm.from_mesh(glass_mesh)
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=3, use_grid_fill=True)
    bm.to_mesh(glass_mesh)
    bm.free()

    rn = (Vector(reflector[1]) - Vector(reflector[0])).cross(Vector(reflector[3]) - Vector(reflector[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0034) for p in reflector]
    c.mesh("Reflector polished edge", [*reflector, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)
    for side in (-1, 1):
        px = sx + side * (rw + 0.0024)
        c.strip("Revi glass upright", (px, sy - 0.021, sz - 0.028),
                (px, sy + 0.021, sz + 0.028), .0060, .0085, "frame")
        c.disk("Revi thumbscrew", (px + side * 0.005, sy, sz), .0042, .005, "brass", 12, (1, 0, 0))
    c.rod("Revi lower cradle bar", reflector[0], reflector[1], .0034, "steel", 12)

    # Compact hinged dark sun filter tucked forward
    sf_pts = [
        (sx - 0.034, sy + 0.020, sz + 0.027), (sx + 0.034, sy + 0.020, sz + 0.027),
        (sx + 0.034, sy + 0.044, sz + 0.019), (sx - 0.034, sy + 0.044, sz + 0.019),
    ]
    c.mesh("Revi sun filter glass", sf_pts, [(0, 1, 2, 3)], "sun_filter", smooth=False)
    for a, b in ((sf_pts[0], sf_pts[3]), (sf_pts[1], sf_pts[2]), (sf_pts[2], sf_pts[3])):
        c.strip("Revi sun filter frame", a, b, .0032, .0032, "frame")
    c.rod("Revi sun filter hinge", reflector[3], reflector[2], .0022, "steel", 10)


# ---------------------------------------------------------------------------
# Port & Starboard Side Consoles (Nested Inside Lower Glazed-Nose Sidewalls)
# ---------------------------------------------------------------------------


def build_consoles(c: Ar234ShowcaseCockpit, ext: dict) -> None:
    skin_bvh = ext["skin_bvh"]

    # Both consoles sit comfortably at Z_top = -0.195 (145 mm BELOW the glazed sill Z = -0.050!)
    # and span Y = 3.05 .. 4.02, hugging strictly inside ExteriorSkin (margin >= 26 mm).
    z_top = -0.195
    z_bot = -0.420
    con_ys = [3.06, 3.38, 3.70, 4.00]
    ix = 0.345

    for side, sfx in ((-1, "Port"), (1, "Starboard")):
        top_rings, front_rings = [], []
        for cy in con_ys:
            ox_t = skin_outer_x(cy, z_top, skin_bvh) - 0.028
            ox_b = skin_outer_x(cy, z_bot, skin_bvh) - 0.028
            if side < 0:
                top_rings.append([(-ox_t, cy, z_top), (-ix, cy, z_top)])
                front_rings.append([(-ix, cy, z_top), (-ix, cy, z_bot), (-ox_b, cy, z_bot)])
            else:
                top_rings.append([(ix, cy, z_top), (ox_t, cy, z_top)])
                front_rings.append([(ox_b, cy, z_bot), (ix, cy, z_bot), (ix, cy, z_top)])
        c.skin(f"{sfx} console deck", top_rings, "black", thickness=0.009, smooth=False)
        c.skin(f"{sfx} console carcass", front_rings, "paint", thickness=0.009, smooth=False)
        for cy in (con_ys[0], con_ys[-1]):
            ox_t = skin_outer_x(cy, z_top, skin_bvh) - 0.028
            ox_b = skin_outer_x(cy, z_bot, skin_bvh) - 0.028
            c.plate(f"{sfx} console end bulkhead", [
                (side * ix, z_bot), (side * ox_b, z_bot), (side * ox_t, z_top), (side * ix, z_top),
            ], cy, .010, "frame", .0015)

    # =========================================================================
    # PORT CONSOLE: Twin Jumo 004B Throttles, Riedel Starters & Brandhahn Fuel
    # Cocks, Spoked Trim Wheels, Flap/Brake/Gear Box & Starthilfe RATO Switches
    # =========================================================================

    # 1. Twin Jumo 004B Thrust Lever Quadrant (Y = 3.68 .. 3.96 -> dead-center in 02-port-controls!)
    c.box("Jumo 004B throttle quadrant", (-0.435, 3.815, z_top + 0.028), (.142, .240, .054), "frame", .008)
    c.box("Throttle gate top plate", (-0.435, 3.815, z_top + 0.056), (.124, .216, .008), "steel", .002)
    for tx, sfx in ((-0.464, "L"), (-0.408, "R")):
        c.box(f"Throttle gate slot {sfx}", (tx, 3.815, z_top + 0.061), (.016, .178, .006), "black", .0015)
        for k in range(7):
            c.box("Throttle detent notch", (tx, 3.740 + k * 0.025, z_top + 0.065), (.018, .004, .003), "steel", .0006)
        c.tube(f"Jumo thrust arm {sfx}", [
            (tx, 3.810, z_top + 0.058),
            (tx, 3.822, z_top + 0.105),
            (tx, 3.845, z_top + 0.138),
        ], .0078, "steel", 3)
        # Yellow mushroom-cap thrust grips on a steel collar (IL-2 ar234-b2 port console).
        arm_dir = Vector((0.0, 0.023, 0.033)).normalized()
        arm_top = Vector((tx, 3.845, z_top + 0.138))
        lathe(c, f"Jumo thrust lever collar {sfx}", arm_top - arm_dir * .010, arm_dir,
              [(.0050, -.006), (.0098, -.004), (.0098, .006), (.0060, .009)], "steel", 20)
        yellow_mushroom_knob(c, f"Jumo thrust grip {sfx}", arm_top + arm_dir * .021, arm_dir, .0175)
    c.disk("Throttle friction wheel", (-0.362, 3.815, z_top + 0.028), .022, .012, "black", 22, (1, 0, 0))
    c.disk("Throttle friction nut", (-0.354, 3.815, z_top + 0.028), .008, .006, "brass", 14, (1, 0, 0))
    c.placard_console("Power", -0.372, 3.815, z_top + 0.062, .120, .026, side=-1)

    # 2. Riedel Starter T-Handles & Brandhahn Fuel Shutoff Cocks (Y = 3.52 .. 3.68)
    c.box("Starter and fuel cock block", (-0.445, 3.595, z_top + 0.022), (.152, .152, .042), "frame", .006)
    for fx, scol, sfx in ((-0.478, "yellow", "L"), (-0.422, "red", "R")):
        # Brandhahn fuel cock levers (forward half)
        c.disk(f"Fuel cock boss {sfx}", (fx, 3.635, z_top + 0.046), .013, .010, "steel", 18, (0, 0, 1))
        c.rod(f"Fuel cock lever {sfx}", (fx, 3.635, z_top + 0.048), (fx, 3.652, z_top + 0.088), .0048, "steel", 12)
        c.knob_sculpted(f"Fuel cock knob {sfx}", fx, 3.656, z_top + 0.094, .0095, .0095, .0095, scol)
        # Riedel starter pull T-handles (aft half)
        c.disk(f"Riedel bushing {sfx}", (fx, 3.555, z_top + 0.046), .011, .010, "steel", 18, (0, 0, 1))
        c.rod(f"Riedel pull rod {sfx}", (fx, 3.555, z_top + 0.048), (fx, 3.555, z_top + 0.086), .0046, "alloy", 12)
        c.rod(f"Riedel T-handle {sfx}", (fx - 0.018, 3.555, z_top + 0.086),
              (fx + 0.018, 3.555, z_top + 0.086), .0068, "black", 18)
    c.placard_console("Starter", -0.376, 3.595, z_top + 0.046, .112, .026, side=-1)

    # 3. Spoked Elevator & Rudder Trim Handwheels on Inboard Port Console Face (Y = 3.50)
    c.box("Port trim wheel gearbox", (-0.375, 3.500, z_top - 0.048), (.070, .128, .098), "frame", .006)
    for wx, wr, wcol, wname in ((-0.332, 0.068, "black", "Elevator"), (-0.312, 0.046, "red", "Rudder")):
        c.disk(f"{wname} trim hub", (wx - 0.010, 3.500, z_top - 0.048), .011, .022, "steel", 16, (1, 0, 0))
        tw_pts = [(wx, 3.500 + wr * math.cos(math.tau * i / 36),
                   z_top - 0.048 + wr * math.sin(math.tau * i / 36)) for i in range(37)]
        c.tube(f"{wname} trim wheel", tw_pts, .0076 if wr > 0.05 else .0058, wcol, 3)
        for idx in (0, 12, 24):
            c.rod(f"{wname} trim spoke", (wx, 3.500, z_top - 0.048), tw_pts[idx], .0042, "steel", 10)
    c.placard_side("Trim", -0.340, 3.500, z_top + 0.025, .118, .026, normal_x=1.0)

    # 4. Flap, Drag-Chute (Bremsschirm) & Gear Selector Box (Y = 3.34 .. 3.49)
    c.box("Flap and brake selector box", (-0.455, 3.410, z_top + 0.022), (.142, .148, .042), "black", .006)
    c.placard_console("Flap", -0.390, 3.410, z_top + 0.046, .118, .024, side=-1)
    for sx, sname, scol, sy_end in (
        (-0.435, "Landeklappen lever", "yellow", 3.435),
        (-0.482, "Fahrwerk lever", "red", 3.385),
    ):
        c.box(f"{sname} slot", (sx, 3.410, z_top + 0.044), (.012, .092, .006), "steel", .001)
        c.rod(f"{sname} shaft", (sx, 3.410, z_top + 0.042), (sx, sy_end, z_top + 0.098), .0048, "steel", 12)
        c.knob_sculpted(f"{sname} grip", sx, sy_end, z_top + 0.104, .0095, .0095, .0095, scol)

    # 5. Guarded Starthilfe HWK 500 RATO Ignition & Jettison Switch Panel (Y = 3.12 .. 3.30)
    c.box("Starthilfe RATO box", (-0.455, 3.215, z_top + 0.024), (.148, .162, .046), "frame", .007)
    c.box("Starthilfe red warning faceplate", (-0.455, 3.215, z_top + 0.049), (.126, .140, .006), "red", .002)
    c.placard_console("Starthilfe", -0.388, 3.215, z_top + 0.056, .118, .026, side=-1)
    for ry, rlabel in ((3.255, "Ignite"), (3.175, "Jettison")):
        c.disk(f"RATO switch collar {rlabel}", (-0.462, ry, z_top + 0.055), .010, .006, "steel", 16, (0, 0, 1))
        c.rod(f"RATO toggle {rlabel}", (-0.462, ry, z_top + 0.057), (-0.462, ry + 0.012, z_top + 0.088), .0038, "alloy", 12)
        c.tube(f"RATO switch guard {rlabel}", [
            (-0.482, ry - 0.014, z_top + 0.052), (-0.482, ry - 0.014, z_top + 0.092),
            (-0.442, ry - 0.014, z_top + 0.092), (-0.442, ry - 0.014, z_top + 0.052),
        ], .0024, "yellow", 2)

    # =========================================================================
    # STARBOARD CONSOLE: Patina PDS 3-Axis Autopilot, FuG 16ZY / FuG 25a Radio
    # & IFF Unit, Guarded Bordnetz Breakers & Höhenatemgerät Oxygen Regulator
    # =========================================================================

    # 1. Iconic Patina PDS 3-Axis Autopilot Box (Forward Starboard Console, Y = 3.74 .. 3.98 -> hero focal point!)
    c.box("Patina PDS autopilot chassis", (0.432, 3.860, z_top + 0.036), (.144, .220, .072), "frame", .008)
    c.box("Patina PDS Bakelite faceplate", (0.432, 3.860, z_top + 0.074), (.126, .198, .008), "black", .002)
    c.placard_console("Patina", 0.370, 3.860, z_top + 0.081, .148, .028, side=1)
    # Course-setting vernier drum, 3-axis engage levers (Kurs / Höhe / Quer), & green active lamp
    c.disk("Patina course setting drum", (0.448, 3.912, z_top + 0.086), .026, .016, "black", 24, (0, 0, 1))
    c.disk("Patina course drum center", (0.448, 3.912, z_top + 0.096), .010, .005, "brass", 16, (0, 0, 1))
    for py, pcol in ((3.848, "yellow"), (3.810, "alloy"), (3.776, "red")):
        c.disk("Patina toggle collar", (0.448, py, z_top + 0.081), .008, .005, "steel", 16, (0, 0, 1))
        c.rod("Patina axis lever", (0.448, py, z_top + 0.083), (0.448, py + 0.010, z_top + 0.114), .0036, "steel", 12)
        c.knob_sculpted("Patina lever tip", 0.448, py + 0.012, z_top + 0.118, .0072, .0072, .0072, pcol)
    c.disk("Patina engage lamp bezel", (0.404, 3.912, z_top + 0.081), .009, .005, "steel", 16, (0, 0, 1))
    c.disk("Patina engage green lamp", (0.404, 3.912, z_top + 0.085), .0065, .005, "green", 16, (0, 0, 1))

    # 2. FuG 16ZY VHF Radio & FuG 25a IFF Transponder Unit (Y = 3.51 .. 3.72)
    c.box("FuG 16ZY radio chassis", (0.446, 3.615, z_top + 0.032), (.150, .196, .062), "black", .008)
    c.placard_console("Radio", 0.376, 3.615, z_top + 0.066, .148, .028, side=1)
    for ry in (3.672, 3.615, 3.558):
        c.disk("FuG tuning collar", (0.438, ry, z_top + 0.066), .015, .005, "alloy", 18, (0, 0, 1))
        c.disk("FuG vernier knob", (0.438, ry, z_top + 0.077), .012, .016, "black", 18, (0, 0, 1))
    # FuG 25a IFF selector switch + red emergency key
    c.disk("FuG 25a IFF rotary collar", (0.484, 3.640, z_top + 0.066), .014, .006, "steel", 16, (0, 0, 1))
    c.box("FuG 25a IFF pointer bar", (0.484, 3.640, z_top + 0.075), (.024, .008, .010), "yellow", .002)
    c.disk("FuG 25a zeroize button", (0.484, 3.575, z_top + 0.070), .009, .010, "red", 16, (0, 0, 1))

    # 3. Guarded Bordnetz-Selbstschalter Circuit Breaker Panel (Y = 3.26 .. 3.49)
    c.box("Bordnetz breaker chassis", (0.454, 3.375, z_top + 0.026), (.154, .212, .050), "frame", .008)
    c.box("Bordnetz Bakelite face", (0.454, 3.375, z_top + 0.053), (.132, .190, .008), "black", .002)
    c.placard_console("Electrical", 0.382, 3.375, z_top + 0.060, .170, .026, side=1)
    for col_i, rx in enumerate((0.422, 0.458, 0.494)):
        if col_i == 0:
            c.box("Red breaker guard strip", (rx, 3.375, z_top + 0.058), (.022, .178, .003), "red", .0006)
        elif col_i == 1:
            c.box("Amber breaker guard strip", (rx, 3.375, z_top + 0.058), (.022, .178, .003), "amber", .0006)
        for row_i in range(5):
            by = 3.445 - row_i * 0.035
            c.disk("Breaker collar", (rx, by, z_top + 0.063), .0082, .005, "steel", 16, (0, 0, 1))
            c.disk("Breaker plunger", (rx, by, z_top + 0.070), .0056, .010, "black", 14, (0, 0, 1))
            cap_mat = "red" if (col_i == 0 and row_i in (0, 1)) else ("amber" if (col_i == 1 and row_i == 0) else "ink")
            c.disk("Breaker indicator cap", (rx, by, z_top + 0.076), .0042, .003, cap_mat, 12, (0, 0, 1))
    for gy in (3.468, 3.375, 3.282):
        c.tube("Breaker steel guard rail", [
            (0.410, gy, z_top + 0.056), (0.412, gy, z_top + 0.082),
            (0.506, gy, z_top + 0.082), (0.508, gy, z_top + 0.056),
        ], .0022, "steel", 2)

    # 4. Höhenatemgerät Pressurized-Cabin Oxygen Regulator + Corrugated Hose (Y = 3.08 .. 3.24)
    c.box("Oxygen regulator body", (0.456, 3.160, z_top + 0.036), (.138, .150, .072), "blue", .009)
    c.placard_console("OxygenValve", 0.456, 3.160, z_top + 0.074, .122, .034, side=1)
    # Inboard-facing Oxygen pressure gauge & blinker flow indicator (readable from pilot eye!)
    c.disk("Oxygen gauge bezel", (0.386, 3.192, z_top + 0.038), .023, .010, "black", 24, (1, 0, 0))
    oxy_face = c.card("Oxygen regulator dial", [
        (0.379, 3.212, z_top + 0.018), (0.379, 3.172, z_top + 0.018),
        (0.379, 3.172, z_top + 0.058), (0.379, 3.212, z_top + 0.058),
    ], [(0, 1, 2, 3)], "dial")
    set_card_uvs(oxy_face, lambda vi: c.uv("Oxygen", *((0, 0), (1, 0), (1, 1), (0, 1))[vi]))
    c.atlas_objects.add(oxy_face)

    c.disk("Oxygen blinker bezel", (0.386, 3.128, z_top + 0.048), .015, .009, "black", 20, (1, 0, 0))
    flow_face = c.card("Oxygen flow dial", [
        (0.380, 3.141, z_top + 0.035), (0.380, 3.115, z_top + 0.035),
        (0.380, 3.115, z_top + 0.061), (0.380, 3.141, z_top + 0.061),
    ], [(0, 1, 2, 3)], "dial")
    set_card_uvs(flow_face, lambda vi: c.uv("OxygenFlow", *((0, 0), (1, 0), (1, 1), (0, 1))[vi]))
    c.atlas_objects.add(flow_face)

    c.disk("Oxygen shutoff handwheel", (0.382, 3.128, z_top + 0.018), .016, .011, "blue", 20, (1, 0, 0))
    c.disk("Oxygen shutoff center nut", (0.375, 3.128, z_top + 0.018), .005, .004, "brass", 12, (1, 0, 0))
    # Corrugated dark rubber oxygen breathing hose looping aft cleanly to sidewall clip
    hose_pts = [
        (0.415, 3.110, z_top + 0.005),
        (0.388, 3.045, z_top - 0.025),
        (0.378, 2.960, z_top - 0.010),
        (0.392, 2.870, z_top + 0.035),
        (0.460, 2.790, z_top + 0.075),
    ]
    c.tube("Corrugated oxygen hose", hose_pts, .0105, "rubber", 4)
    for k in range(14):
        t = k / 13.0
        seg = min(len(hose_pts) - 2, int(t * (len(hose_pts) - 1)))
        lt = t * (len(hose_pts) - 1) - seg
        p0, p1 = Vector(hose_pts[seg]), Vector(hose_pts[seg + 1])
        pm = p0.lerp(p1, lt)
        c.disk("Oxygen hose corrugation", tuple(pm), .0122, .0045, "rubber", 14, tuple(p1 - p0))
    c.box("Oxygen hose wall clip", (0.515, 2.790, z_top + 0.075), (.115, .024, .026), "frame", .003)


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: Ar234ShowcaseCockpit, ext: dict) -> None:
    skin_bvh = ext["skin_bvh"]
    rings = []
    for yf in (2.68, 3.12, 3.56, 4.00, 4.44, 4.82):
        sz, _ = sill_at(yf)
        z_hi = sz - 0.015
        z_lo = max(FLOOR_Z + 0.02, skin_bottom_z(yf, skin_bvh) + 0.065)
        ox_hi = max(0.08, skin_outer_x(yf, z_hi, skin_bvh) - 0.024)
        ox_lo = max(0.06, skin_outer_x(yf, z_lo, skin_bvh) - 0.024)
        rings.append([
            (ox_hi, yf, z_hi), (ox_lo, yf, z_lo),
            (-ox_lo, yf, z_lo), (-ox_hi, yf, z_hi),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-0.30, -0.23), (0.30, -0.23), (0.28, 0.04), (0.20, 0.07), (-0.20, 0.07), (-0.28, 0.04),
    ], PANEL_Y + 0.010, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-0.48, -0.58), (0.48, -0.58), (0.54, -0.05), (0.32, 0.34), (-0.32, 0.34), (-0.54, -0.05),
    ], AFT_BULKHEAD_Y + 0.008, .010, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="ar234_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "ar234_b2_cockpit_atlas.png")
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
            for key in ("crinkle", "metal", "frame", "rlm02", "steel", "leather", "rubber")
        }

        c = Ar234ShowcaseCockpit(atlas_path, surface_maps)
        build_cabin(c, ext)
        build_canopy(c, ext)
        build_panel(c, ext)
        build_consoles(c, ext)
        build_shadow_proxy(c, ext)
        c.export(output, ext)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_ar234_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/ar234-b2/model/ar234-b2_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/ar234-b2/model/ar234-b2_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
