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

PILOT_EYE = (0.0, 3.500, 0.220)
FLOOR_Z = -0.620
AFT_BULKHEAD_Y = 2.660
CABIN_TUB_END_Y = 3.620
PANEL_Y = 4.020
BLIND_Y = 4.002
REFLECTOR_Y = 3.960

# Measured aft 18-deg cabin sill (Y <= 3.60) and forward 0-deg equatorial belt (Y > 3.60)
AFT_SILL_TABLE = (
    (2.63, -0.0407, 0.6676),
    (3.00, -0.0443, 0.6459),
    (3.30, -0.0523, 0.6287),
    (3.60, -0.0664, 0.5999),
)
FWD_BELT_TABLE = (
    (3.60, -0.3350, 0.6250),
    (3.95, -0.3275, 0.5736),
    (4.30, -0.3431, 0.4943),
    (4.60, -0.4128, 0.4079),
    (4.95, -0.4555, 0.2217),
)


def _interp_table(y: float, table) -> tuple[float, float]:
    if y <= table[0][0]:
        return table[0][1], table[0][2]
    if y >= table[-1][0]:
        return table[-1][1], table[-1][2]
    for (y0, z0, x0), (y1, z1, x1) in zip(table, table[1:]):
        if y0 <= y <= y1:
            t = (y - y0) / max(1e-6, y1 - y0)
            return z0 * (1.0 - t) + z1 * t, x0 * (1.0 - t) + x1 * t
    return table[-1][1], table[-1][2]


def sill_at(y: float) -> tuple[float, float]:
    """Return interpolated (z_sill, x_sill) along the Ar 234 glazing meridian."""
    return _interp_table(y, AFT_SILL_TABLE if y <= 3.600 else FWD_BELT_TABLE)


# ---------------------------------------------------------------------------
# 2048x2048 Showcase Luftwaffe Twin-Jumo 004B Ar 234 B-2 Dial & Placard Atlas
# Calibrated 1:1 to FighterCockpit.cs Fit.Ar234 sweeps (km/h, m, m/s, U/min, °C).
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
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
    "Homing": ("AFN 2", "FERN · NAH", (), (), 1),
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
    # Teil 9A p168: Abgastemperatur 300-900 °C on right console (FighterCockpit.cs Fit.Ar234: Linear(egtC, 300, 900)).
    "GasTempLeft": ("ABGASTEMP. L", "°C ×100", (3, 4, 5, 6, 7, 8, 9), (-135, -90, -45, 0, 45, 90, 135), 2),
    "GasTempRight": ("ABGASTEMP. R", "°C ×100", (3, 4, 5, 6, 7, 8, 9), (-135, -90, -45, 0, 45, 90, 135), 2),
    "FuelFront": ("KRAFTSTOFF", "VORN · ×100 L", (0, 4, 8, 12, 16, 18), (-135, -81, -27, 27, 81, 135), 4),
    "FuelRear": ("KRAFTSTOFF", "HINTEN · ×100 L", (0, 4, 8, 12, 16, 20), (-135, -81, -27, 27, 81, 135), 4),
    # Teil 9A p168: fuel injection pressure 0-60 atü; gas pressure 0-1 atü (right console).
    "FuelPressure": ("EINSPR.-DRUCK", "atü", (0, 10, 20, 30, 40, 50, 60), (-135, -90, -45, 0, 45, 90, 135), 2),
    "GasPressure": ("GASDRUCK", "atü", ("0", "0.2", "0.4", "0.6", "0.8", "1.0"), (-135, -81, -27, 27, 81, 135), 2),
    "OilPressure": ("ÖLDRUCK", "kg/cm²", (0, 2, 4, 6, 8), (-135, -67.5, 0, 67.5, 135), 4),
    "Oat": ("AUSSENLUFT", "°C", (-60, -40, -20, 0, 20, 40), (-135, -81, -27, 27, 81, 135), 2),
    "Oxygen": ("SAUERSTOFF", "kg/cm²", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "OxygenFlow": ("ATEMWÄCHTER", "DURCHFLUSS", (), (), 1),
    "Stabiliser": ("HÖHENTRIMM", "KOPF / SCHW", ("K", "", "0", "", "S"), (-65, -32.5, 0, 32.5, 65), 2),
    "RudderTrim": ("SEITENTRIMM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
}

AR234_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(100.0, 150.0, (202, 46, 36))],
    "GasTempLeft": [(-45.0, 22.5, (64, 156, 74)), (22.5, 45.0, (210, 166, 52)), (45.0, 135.0, (202, 46, 36))],
    "GasTempRight": [(-45.0, 22.5, (64, 156, 74)), (22.5, 45.0, (210, 166, 52)), (45.0, 135.0, (202, 46, 36))],
    "FuelFront": [(-135.0, -82.0, (202, 46, 36))],
    "FuelRear": [(-135.0, -82.0, (202, 46, 36))],
    "Oxygen": [(-135.0, -80.0, (202, 46, 36)), (-45.0, 135.0, (56, 138, 188))],
}

FL_CODES: dict[str, str] = {
    "Airspeed": "Fl.22234",
    "Homing": "Fl.22601 · AFN 2",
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
    "Oat": "Fl.20342",
    "Oxygen": "Fl.30420",
}

# Authentic Arado Ar 234 B-2 Blitz German stencils (zero swastikas): (line1, line2, aspect, style)
AR234_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Bza": ("BZA 1", "ZIELANLAGE · STURZ", 3.0, "dark"),
    "Fk38": ("FK 38", "NOTKOMPASS", 3.33, "dark"),
    "Lotfe": ("LOTFE 7 K", "ZIELSÄULE · ABWURF", 3.2, "dark"),
    "Power": ("SCHUBHEBEL JUMO 004 B", "LINKS / RECHTS", 4.62, "dark"),
    "Starter": ("ANLASSER RIEDEL", "BRANDHAHN AUF / ZU", 4.31, "yellow"),
    "Starthilfe": ("STARTHILFE HWK 500", "ZÜNDEN · NOTABWURF", 4.54, "red"),
    "Trim": ("TRIMMUNG", "HÖHE · SEITE", 4.54, "dark"),
    "Flap": ("LANDEKLAPPEN / BREMSSCHIRM", "EIN · START · LAND", 4.92, "dark"),
    "Gear": ("FAHRWERK", "EIN / AUS", 4.1, "dark"),
    "Patina": ("PATINA PDS 3-ACHS", "KURSGESTEUERT · EIN / AUS", 5.29, "dark"),
    "Radio": ("FuG 16 ZY / FuG 25 a", "FERN · NAH · KENNUNG", 5.28, "dark"),
    "Electrical": ("BORDNETZ — SELBSTSCHALTER", "TRIEBWERK · LOTFE · FUNK · LICHT", 6.54, "dark"),
    "OxygenValve": ("HÖHENATEMGERÄT", "DRUCKKABINE · O2 AUF/ZU", 3.4, "blue"),
    "Flare": ("SIGNALPATRONEN", "WEISS · ROT · GRÜN", 3.6, "dark"),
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
            draw.text((c, 194 if name in {"Stabiliser", "RudderTrim"} else 188),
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

        elif name == "Homing":
            draw.ellipse((c - 166, c - 166, c + 166, c + 166), outline=muted, width=4)
            draw.line((c - 146, c, c + 146, c), fill=muted, width=3)
            draw.line((c, c - 146, c, c + 146), fill=muted, width=3)
            draw.line((c - 6, c - 134, c + 10, c + 134), fill=ink, width=7)
            draw.line((c - 134, c + 8, c + 134, c - 6), fill=ink, width=7)
            draw.ellipse((c - 12, c - 12, c + 12, c + 12), fill=(36, 38, 40), outline=ink, width=3)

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

        elif name in {"FuelPressure", "GasPressure", "OilPressure", "Oat", "Oxygen", "Clock"}:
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
                    "FuelPressure": 26.0,
                    "GasPressure": 27.0,
                    "OilPressure": 14.0,
                    "Oat": 42.0,
                    "Oxygen": 52.0,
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
        nx, ny = -dx, dy  # OpenGL: green points up, array rows run down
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
        "hull_bvh": make_bvh(("ExteriorSkin", "ExteriorGlass")),
    }


def skin_outer_x(y: float, z: float, skin_bvh: BVHTree) -> float:
    """Measure exact exterior half-width of the Ar 234 nose fuselage/glazing at (y, z)."""
    hit, _, _, _ = skin_bvh.ray_cast(Vector((1.2, y, z)), Vector((-1.0, 0.0, 0.0)), 1.3)
    if hit is not None and abs(hit.x) > 0.01:
        return abs(hit.x)
    loc, _, _, _ = skin_bvh.find_nearest(Vector((0.35, y, z)))
    return abs(loc.x) if loc is not None else 0.45


def skin_bottom_z(y: float, skin_bvh: BVHTree) -> float:
    """Measure exact exterior fuselage/bowl belly Z at centerline (x=0, y)."""
    hit, _, _, _ = skin_bvh.ray_cast(Vector((0.0, y, -2.0)), Vector((0.0, 0.0, 1.0)), 2.2)
    if hit is not None:
        return float(hit.z)
    return -0.92


def sample_nose_glass_ring(
    y: float,
    glass_bvh: BVHTree,
    count: int = 33,
    inset: float = 0.004,
    ang_min_deg: float | None = None,
    ang_max_deg: float | None = None,
    z_origin: float | None = None,
) -> list[tuple[float, float, float]]:
    """Sample symmetric starboard-to-port ExteriorGlass arc at station *y*, inset cleanly inside."""
    sz, _ = sill_at(y)
    zc = z_origin if z_origin is not None else (-0.35 if (ang_min_deg is not None and ang_min_deg < 10.0) else sz - 0.04)
    origin = Vector((0.0, y, zc))
    a0 = math.radians(18.0 if y <= 3.600 else 0.0) if ang_min_deg is None else math.radians(ang_min_deg)
    a1 = math.radians(162.0 if y <= 3.600 else 180.0) if ang_max_deg is None else math.radians(ang_max_deg)
    raw: list[Vector] = []
    for i in range(count):
        t = i / (count - 1)
        th = a0 + (a1 - a0) * t
        direction = Vector((math.cos(th), 0.0, math.sin(th))).normalized()
        hit, _, _, _ = glass_bvh.ray_cast(origin, direction, 1.4)
        if hit is not None:
            p = Vector((hit.x, y, hit.z))
        else:
            loc, _, _, _ = glass_bvh.find_nearest(origin + direction * 0.45)
            p = Vector((loc.x, y, loc.z)) if loc is not None else origin + direction * 0.40
        loc_exact, _, _, _ = glass_bvh.find_nearest(p)
        if loc_exact is not None:
            p = Vector(loc_exact)
        radial = p - origin
        if radial.length > inset * 2.0:
            p = origin + radial * ((radial.length - inset) / radial.length)
        raw.append(p)

    half = count // 2
    sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * count
    sx_sign0 = 1.0 if raw[0].x >= 0.0 else -1.0
    for i in range(half):
        a, b = raw[i], raw[count - 1 - i]
        x = 0.5 * (abs(a.x) + abs(b.x))
        ym = 0.5 * (a.y + b.y)
        z = 0.5 * (a.z + b.z)
        sym[i] = (sx_sign0 * x, ym, z)
        sym[count - 1 - i] = (-sx_sign0 * x, ym, z)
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
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], str | None]] = []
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
        obj = self.card(name, corners, [(0, 1, 2, 3)], "dial", kind="card")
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
        """Audit zero exterior skin/bowl penetration and exact pilot sightline before export."""
        skin_bvh = ext["skin_bvh"]
        hull_bvh = ext["hull_bvh"]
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
            if nm.startswith(("Inner ", "CabinShadow", "HoodPane", "ArmourPane", "ReflectorPane")):
                continue
            mw = obj.matrix_world
            for v in obj.data.vertices:
                p = mw @ v.co
                if p.y <= 3.600:
                    sz, _ = sill_at(p.y)
                    if p.z > sz - 0.006:
                        continue
                    ox = skin_outer_x(p.y, p.z, skin_bvh)
                else:
                    ox = skin_outer_x(p.y, p.z, hull_bvh)
                    bot_z = skin_bottom_z(p.y, hull_bvh)
                    if p.z < bot_z + 0.003:
                        pen_mm = (bot_z + 0.003 - p.z) * 1000.0
                        penetrations += 1
                        prev = by_obj.get(nm, (0, 0.0, ""))
                        info = f"({p.x:+.3f},{p.y:+.3f},{p.z:+.3f}) < bot={bot_z:.3f}"
                        by_obj[nm] = (prev[0] + 1, max(prev[1], pen_mm), info if pen_mm >= prev[1] else prev[2])
                        if pen_mm > max_pen_mm:
                            max_pen_mm = pen_mm
                            worst_name = f"{nm} @ {info}"
                        continue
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

        self.verify_against_exterior(ext)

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
        print(f"Ar 234 B-2 Blitz cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Pressurized Lower Nose Cabin Tub, Rear Bulkhead, Seat, Yoke, Pedals, Lotfe 7K
# ---------------------------------------------------------------------------


def build_cabin(c: Ar234ShowcaseCockpit, ext: dict) -> None:
    skin_bvh = ext["skin_bvh"]
    hull_bvh = ext["hull_bvh"]

    # 1. Pressurized Aft Cabin Tub (Y = 2.630 .. 3.602), stopping cleanly at main ring frame (Y = 3.600)
    # Forward of Y = 3.600 is the unobstructed 360-deg blown Perspex lower nose bowl.
    ys = [2.63, 2.86, 3.06, 3.26, 3.44, 3.602]
    tub_rings = []
    for y in ys:
        sz, _ = sill_at(min(y, 3.600))
        z_hi = sz + 0.008
        z_lo = max(FLOOR_Z, skin_bottom_z(y, skin_bvh) + 0.060)
        z_lo = min(z_lo, z_hi - 0.080)
        zs_side = [
            z_hi,
            z_hi * 0.72 + z_lo * 0.28,
            z_hi * 0.42 + z_lo * 0.58,
            z_hi * 0.14 + z_lo * 0.86,
            z_lo,
        ]
        right_pts = []
        for idx_z, z in enumerate(zs_side):
            ref_bvh = hull_bvh if idx_z == 0 else skin_bvh
            ox = max(0.06, skin_outer_x(y, z, ref_bvh) - 0.020)
            right_pts.append((ox, y, z))
        left_pts = [(-p[0], y, p[2]) for p in reversed(right_pts)]
        tub_rings.append(right_pts + [(0.0, y, z_lo)] + left_pts)
    c.skin("Pressurized cabin lower tub", tub_rings, "paint", thickness=0.010, smooth=True)

    # Smooth RLM 66 sill coaming lips bridging inward below AftSillL/R (Y = 2.630 .. 3.602)
    for side, sfx in ((-1, "Port"), (1, "Starboard")):
        lip_rings = []
        for y in ys:
            sz, _ = sill_at(min(y, 3.600))
            z_s = sz + 0.002
            ox = max(0.08, skin_outer_x(y, z_s, hull_bvh) - 0.014)
            ix = max(0.05, ox - 0.055)
            pts = [(side * ox, y, z_s), (side * ix, y, z_s - 0.010)]
            lip_rings.append(pts if side > 0 else list(reversed(pts)))
        c.skin(f"{sfx} glazing sill ledge", lip_rings, "frame", thickness=0.008, smooth=False)

    # Main bulkhead transition hoop lining the cabin tub edge at Y = 3.592 where lower Perspex bowl begins
    c.tube("Main frame tub collar", tub_rings[-1], .012, "frame", 2)

    # 2. RLM 02 Structural Cabin Floor Pan, Stringers & Heel Mat (Y = 2.680 .. 3.595 only)
    fl_ys = [2.68, 2.95, 3.22, 3.44, 3.595]
    fl_rings = []
    for y in fl_ys:
        zf = max(FLOOR_Z + 0.012, skin_bottom_z(y, skin_bvh) + 0.072)
        wx = max(0.18, skin_outer_x(y, zf, skin_bvh) - 0.036)
        fl_rings.append([(wx, y, zf), (0.0, y, zf), (-wx, y, zf)])
    c.skin("RLM 02 cabin floor pan", fl_rings, "rlm02", thickness=0.012, smooth=False)

    for sx in (-0.28, -0.14, 0.14, 0.28):
        c.box("Floor structural stringer", (sx, 3.135, FLOOR_Z + 0.018), (.020, .91, .018), "rlm02", .002)

    for ry in (2.88, 3.14, 3.40, 3.58):
        sz, _ = sill_at(ry)
        z_top_r = sz - 0.024
        for side in (-1, 1):
            r_pts = []
            for k in range(6):
                z = FLOOR_Z + 0.020 + (z_top_r - (FLOOR_Z + 0.020)) * (k / 5.0)
                ox = skin_outer_x(ry, z, skin_bvh) - 0.034
                r_pts.append((side * ox, ry, z))
            c.tube("Sidewall structural frame rib", r_pts, .009, "rlm02", 2)

    for frac in (.30, .62):
        for side in (-1, 1):
            s_pts = []
            for k in range(15):
                sy = 2.88 + (3.58 - 2.88) * k / 14.0
                sz, _ = sill_at(sy)
                z = FLOOR_Z + 0.020 + (sz - 0.024 - (FLOOR_Z + 0.020)) * frac
                s_pts.append((side * (skin_outer_x(sy, z, skin_bvh) - 0.031), sy, z))
            c.tube("Sidewall riveted stringer", s_pts, .0055, "rlm02", 2)
            rivet_polyline(c, "Sidewall stringer rivet", s_pts, lambda _p, sd=side: (-sd, 0.0, 0.0), .0050,
                           every=2, radius=.0016, skip_ends=1)

    # Ribbed rubber pilot heel mat ending at Y = 3.580 (leaving forward nose clear!)
    c.box("Rubber pilot heel mat", (0.0, 3.38, FLOOR_Z + 0.026), (.40, .40, .010), "rubber", .002)
    for k in range(5):
        my = 3.22 + k * 0.080
        c.box("Heel mat tread rib", (0.0, my, FLOOR_Z + 0.033), (.36, .012, .005), "rubber", .001)

    # 3. Pressurized Aft Cabin Bulkhead (Y = 2.660) — full airtight pressure dome & stiffeners
    bh_pts: list[tuple[float, float]] = []
    sz_bh, _ = sill_at(AFT_BULKHEAD_Y)
    z_bot_bh = FLOOR_Z + 0.005
    for k in range(5):
        z = z_bot_bh + (sz_bh - 0.014 - z_bot_bh) * (k / 4.0)
        ox = skin_outer_x(AFT_BULKHEAD_Y, z, skin_bvh) - 0.020
        bh_pts.append((ox, z))
    arch_bh = sample_nose_glass_ring(AFT_BULKHEAD_Y, ext["glass_bvh"], count=17, inset=0.012,
                                     ang_min_deg=0.0, ang_max_deg=180.0, z_origin=sz_bh + 0.006)
    for px, _, pz in arch_bh:
        bh_pts.append((px, pz))
    for k in range(4, -1, -1):
        z = z_bot_bh + (sz_bh - 0.014 - z_bot_bh) * (k / 4.0)
        ox = skin_outer_x(AFT_BULKHEAD_Y, z, skin_bvh) - 0.020
        bh_pts.append((-ox, z))
    c.plate("Pressurized aft cabin bulkhead", bh_pts, AFT_BULKHEAD_Y, .022, "rlm02", .003)

    for sx in (-0.28, -0.14, 0.14, 0.28):
        c.box("Bulkhead vertical stiffener", (sx, AFT_BULKHEAD_Y + 0.026, -0.18), (.024, .018, .72), "frame", .003)
    for sz_b in (-0.42, -0.18, 0.06):
        w_b = skin_outer_x(AFT_BULKHEAD_Y, sz_b, skin_bvh) * 1.72 if sz_b < sz_bh else 0.72
        c.box("Bulkhead horizontal stiffener", (0.0, AFT_BULKHEAD_Y + 0.026, sz_b), (min(0.94, w_b), .018, .022), "frame", .003)

    # Open Forward Nose Floor Tubular Truss (Y = 3.55 .. 4.18) carrying pedals, column base & Lotfe 7K
    # Leaves 360-deg lower Perspex nose bowl completely visible underfoot.
    z_rail_aft = FLOOR_Z + 0.024
    z_rail_fwd = max(-0.560, skin_bottom_z(4.18, hull_bvh) + 0.065)
    z_lotfe_floor = max(-0.555, skin_bottom_z(4.085, hull_bvh) + 0.065)
    for side in (-1, 1):
        rx = side * 0.145
        c.tube("Nose floor truss rail", [
            (rx, 3.540, z_rail_aft),
            (rx, 3.740, (z_rail_aft + z_lotfe_floor) * 0.5),
            (rx, 4.085, z_lotfe_floor),
            (rx, 4.180, z_rail_fwd),
        ], .012, "frame", 3)
        c.rod("Nose truss console strut",
              (rx, 3.740, (z_rail_aft + z_lotfe_floor) * 0.5),
              (side * 0.305, 3.740, -0.315), .010, "frame", 12)
    c.rod("Rudder torque crossbar", (-0.175, 4.170, z_rail_fwd), (0.175, 4.170, z_rail_fwd), .014, "steel", 16)
    c.rod("Lotfe floor crossbeam", (-0.145, 4.085, z_lotfe_floor), (0.145, 4.085, z_lotfe_floor), .012, "frame", 14)

    # 4. Armoured Pilot Seat, Leather Cushions, Webbing Harness & Headrest (shifted forward for eye Y = 3.500)
    seat_y = 3.160
    seat_z_pan = -0.390
    for sx in (-0.215, 0.215):
        c.rod("Seat vertical guide rail", (sx, 2.930, FLOOR_Z + 0.015), (sx, 2.930, 0.242), .012, "steel", 14)
        c.rod("Seat lower strut", (sx, 2.930, -0.405), (sx, 3.420, -0.405), .012, "steel", 14)
        c.rod("Seat front leg", (sx, 3.400, FLOOR_Z + 0.015), (sx, 3.400, -0.395), .011, "steel", 12)
        c.rod("Seat rear leg", (sx, 2.930, FLOOR_Z + 0.015), (sx, 2.930, -0.405), .011, "steel", 12)
        c.rod("Seat bulkhead lower tie", (sx, AFT_BULKHEAD_Y + 0.005, -0.420), (sx, 2.935, -0.405), .011, "steel", 12)
        c.rod("Seat bulkhead upper link", (sx, AFT_BULKHEAD_Y + 0.005, 0.085), (sx, 2.935, 0.085), .011, "steel", 12)
        c.rod("Seat headrest rail brace", (sx, 2.930, 0.085), (sx * 0.88, 3.028, 0.085), .011, "steel", 12)

    c.box("Seat bucket pan", (0.0, 3.260, seat_z_pan), (.430, .400, .024), "paint", .005)
    for sx in (-0.215, 0.215):
        c.box("Seat side bolster", (sx, 3.260, seat_z_pan + 0.080), (.022, .380, .170), "paint", .005)
    c.box("Seat armour backrest", (0.0, 3.065, -0.100), (.410, .024, .560), "frame", .006,
          rotation=(math.radians(12.0), 0, 0))
    c.box("Leather seat cushion", (0.0, 3.270, seat_z_pan + 0.037), (.388, .360, .052), "leather", .014, smooth=True)
    c.box("Leather seat backrest pad", (0.0, 3.092, -0.118), (.370, .038, .470), "leather", .012,
          rotation=(math.radians(12.0), 0, 0), smooth=True)
    c.box("Armour headrest plate", (0.0, 2.948, 0.235), (.250, .024, .180), "frame", .006)
    for sx, sfx in ((-0.095, "L"), (0.095, "R")):
        c.box(f"Headrest bulkhead strut {sfx}", (sx, 2.936, 0.235), (.024, .030, .024), "steel", .003)
    c.box("Headrest strut crossbrace", (0.0, 2.930, 0.235), (.440, .024, .024), "steel", .003)
    c.box("Leather headrest cushion", (0.0, 2.982, 0.238), (.205, .052, .130), "leather", .016, smooth=True)

    for sx in (-0.115, 0.115):
        c.strip("Shoulder harness strap", (sx, 3.040, 0.088), (sx * 0.72, 3.122, -0.335), .044, .018, "webbing")
        c.strip("Lap harness strap", (sx * 1.85, 3.260, -0.330), (sx * 0.10, 3.305, -0.320), .044, .008, "webbing")
    c.disk("Harness quick-release buckle", (0.0, 3.305, -0.320), .028, .018, "steel", 20, (0, 1, 0))
    c.disk("Harness release cap", (0.0, 3.315, -0.320), .018, .006, "alloy", 18, (0, 1, 0))

    # 5. Iconic Starboard-Mounted Cranked Arado Twin-Horn Control Column (`ControlColumn`) + `Clock` (Bo-Uk 1)
    # Mounted cleanly on the starboard nose floor truss rail & cranked inward to pilot centerline!
    col_pivot_z = -0.545
    sx_col = min(0.185, max(0.145, skin_outer_x(3.740, col_pivot_z, hull_bvh) - 0.058))
    c.box("Control column starboard socket", (sx_col, 3.740, col_pivot_z - 0.018), (.074, .074, .034), "frame", .004)
    c.rod("Control column socket tie", (0.145, 3.740, col_pivot_z - 0.025),
          (sx_col, 3.740, col_pivot_z - 0.025), .011, "frame", 12)

    col_before = len(c.group.objects)
    c.disk("Control column base flange", (sx_col, 3.740, col_pivot_z + 0.006), .046, .012, "frame", 22, (0, 0, 1))
    for k in range(4):
        rb = 0.040 - k * 0.0055
        c.disk("Control column bellows fold", (sx_col, 3.740, col_pivot_z + 0.020 + k * 0.015),
               rb, .012, "rubber", 20, (0, 0, 1))
    # Starboard vertical column stanchion -> horizontal crank arm -> central yoke hub
    c.tube("Arado cranked column arm", [
        (sx_col, 3.740, col_pivot_z + 0.068),
        (sx_col, 3.732, -0.340),
        (sx_col, 3.720, -0.240),
        (0.0, 3.720, -0.240),
    ], .0175, "steel", 3)
    c.box("Arado control yoke hub", (0.0, 3.715, -0.240), (.072, .054, .054), "frame", .008)
    # Center-hub Bo-Uk 1 clock moves directly with the yoke hub
    c.disk("Clock bezel", (0.0, 3.686, -0.240), 0.0215, 0.009, "black", 24, (0, 1, 0))
    clk = c.card("Clock", [
        (-0.0185, 3.680, -0.2585), (0.0185, 3.680, -0.2585),
        (0.0185, 3.680, -0.2215), (-0.0185, 3.680, -0.2215),
    ], [(0, 1, 2, 3)], "dial")
    set_card_uvs(clk, lambda vi: c.uv("Clock", *((0, 0), (1, 0), (1, 1), (0, 1))[vi]))
    c.atlas_objects.add(clk)
    for side in (-1, 1):
        horn_pts = [
            (side * 0.028, 3.715, -0.240),
            (side * 0.088, 3.715, -0.234),
            (side * 0.118, 3.712, -0.207),
            (side * 0.118, 3.706, -0.157),
            (side * 0.104, 3.704, -0.127),
        ]
        c.tube(f"Arado yoke horn {'R' if side > 0 else 'L'}", horn_pts, .0135, "black", 3)
        c.knob_sculpted(f"Yoke horn endcap {'R' if side > 0 else 'L'}",
                        side * 0.104, 3.704, -0.124, .015, .015, .012, "black")
    # D.(Luft) T. 2234 B-2 Teil 8B p. 144 & Abb. 80 #55/#57: electric bomb release button on LEFT horn, radio PTT on RIGHT horn.
    c.disk("Bomb release button bezel", (-0.106, 3.691, -0.147), .009, .006, "steel", 16, (0, 1, 0))
    c.disk("Bomb release thumb button", (-0.106, 3.686, -0.147), .0068, .007, "red", 16, (0, 1, 0))
    c.disk("Radio push-to-talk button", (0.106, 3.688, -0.147), .0065, .006, "yellow", 14, (0, 1, 0))
    c.animated_specs.append(("ControlColumn", list(c.group.objects)[col_before:], (0.0, 3.740, col_pivot_z), None))

    # 6. Cast Luftwaffe Rudder Pedals (animated RudderPedalLeft / RudderPedalRight on open nose truss)
    for side, node_name in ((-1, "RudderPedalLeft"), (1, "RudderPedalRight")):
        px = side * 0.145
        p_before = len(c.group.objects)
        c.box("Rudder pedal floor bracket", (px, 4.170, z_rail_fwd + 0.004), (.046, .060, .048), "frame", .004)
        c.tube("Rudder pedal arm", [
            (px, 4.170, z_rail_fwd + 0.006),
            (px, 4.140, z_rail_fwd + 0.068),
            (px, 4.112, z_rail_fwd + 0.130),
        ], .010, "steel", 2)
        c.box("Cast rudder pedal plate", (px, 4.108, z_rail_fwd + 0.112), (.080, .016, .136), "alloy", .004,
              rotation=(math.radians(-16.0), 0, 0))
        c.box("Rudder pedal heel stirrup", (px, 4.095, z_rail_fwd + 0.048), (.084, .034, .014), "steel", .002)
        c.strip("Rudder pedal toe strap", (px - 0.034, 4.093, z_rail_fwd + 0.125),
                (px + 0.034, 4.093, z_rail_fwd + 0.125), .024, .005, "leather")
        c.animated_specs.append((node_name, list(c.group.objects)[p_before:], (px, 4.170, z_rail_fwd), None))

    # 7. Iconic Centre Lotfe 7K Tachometric Bombsight Column (Y = 4.085, clearly visible above lower glass)
    ly = 4.085
    c.disk("Lotfe 7K floor flange", (0.0, ly, z_lotfe_floor + 0.006), .072, .016, "frame", 24, (0, 0, 1))
    for side in (-1, 1):
        c.rod("Lotfe 7K gimbal leg", (side * 0.048, ly + 0.018, z_lotfe_floor + 0.010),
              (side * 0.034, ly - 0.015, -0.320), .010, "steel", 14)
    c.rod("Lotfe 7K main optical barrel", (0.0, ly, z_lotfe_floor + 0.012), (0.0, ly - 0.020, -0.220), .026, "black", 24)
    c.disk("Lotfe 7K lower objective lens", (0.0, ly, z_lotfe_floor + 0.002), .022, .008, "optic", 20, (0, 0, 1))
    c.box("Lotfe 7K gyro housing", (0.0, ly - 0.018, -0.255), (.112, .120, .090), "black", .010)
    c.placard_front("Lotfe", 0.0, ly - 0.080, -0.255, .084, .025)
    for side in (-1, 1):
        c.disk("Lotfe 7K setting drum", (side * 0.065, ly - 0.018, -0.245), .022, .015, "brass", 20, (1, 0, 0))
        c.disk("Lotfe 7K Vernier knob", (side * 0.078, ly - 0.018, -0.245), .012, .013, "black", 16, (1, 0, 0))
        c.disk("Lotfe 7K drift knob", (side * 0.063, ly - 0.050, -0.282), .013, .013, "steel", 16, (1, 0, 0))
    c.tube("Lotfe 7K eyepiece neck", [
        (0.0, ly - 0.025, -0.215),
        (0.0, ly - 0.065, -0.172),
        (0.0, ly - 0.105, -0.158),
    ], .019, "black", 3)
    c.disk("Lotfe 7K eyepiece bezel", (0.0, ly - 0.112, -0.155), .022, .014, "steel", 20, (0, 1, 0.25))
    c.disk("Lotfe 7K eyepiece lens", (0.0, ly - 0.118, -0.153), .016, .006, "optic", 18, (0, 1, 0.25))
    c.box("Lotfe 7K rubber brow rest", (0.0, ly - 0.106, -0.130), (.064, .024, .016), "rubber", .005, smooth=True)


# ---------------------------------------------------------------------------
# Multi-Pane Glazed-Nose Greenhouse Framing (`Inner *`), Glazing & Overhead RF 2C
# ---------------------------------------------------------------------------


def build_canopy(c: Ar234ShowcaseCockpit, ext: dict) -> None:
    glass_bvh = ext["glass_bvh"]

    # 1. Sample ExteriorGlass cleanly across three Ar 234 glazing zones:
    #    - Aft glazed cabin (Y = 2.63 .. 3.60, 0..180 deg from true aft sill Z)
    #    - Forward blown upper dome (Y = 3.60 .. 4.96, 0..180 deg) -> ArmourPane (Y >= 4.00, 22.5..157.5 deg) + HoodPane
    #    - Forward blown lower nose bowl (Y = 3.60 .. 4.96, -180..0 deg) -> seamless 360-deg lower glazing!
    aft_ys = [2.63 + (3.60 - 2.63) * (k / 8.0) for k in range(9)]
    fwd_ys = [3.60 + (4.96 - 3.60) * (k / 12.0) for k in range(13)]
    n_arc = 33
    idx_top_r = 11
    idx_top_l = 21
    idx_arm_r = 4    # 22.5 deg
    idx_arm_l = 28   # 157.5 deg

    # Aft glazed cabin (down to true ExteriorGlass aft sill Z) & forward blown Perspex nose bowl stations
    aft_rings = [sample_nose_glass_ring(y, glass_bvh, count=n_arc, inset=0.004,
                                        ang_min_deg=0.0, ang_max_deg=180.0,
                                        z_origin=sill_at(y)[0] + 0.006) for y in aft_ys]
    fwd_up_rings = [sample_nose_glass_ring(y, glass_bvh, count=n_arc, inset=0.004,
                                           ang_min_deg=0.0, ang_max_deg=180.0,
                                           z_origin=sill_at(max(y, 3.61))[0]) for y in fwd_ys]
    fwd_lo_rings = [sample_nose_glass_ring(y, glass_bvh, count=25, inset=0.004,
                                           ang_min_deg=0.0, ang_max_deg=-180.0,
                                           z_origin=sill_at(max(y, 3.61))[0]) for y in fwd_ys]

    # ArmourPane covers the entire blown forward dome ahead of Y = 3.99 (ang 22.5..157.5 deg)
    fwd_ys[3] = 3.990
    fwd_up_rings[3] = sample_nose_glass_ring(3.990, glass_bvh, count=n_arc, inset=0.004,
                                             ang_min_deg=0.0, ang_max_deg=180.0,
                                             z_origin=sill_at(3.990)[0])
    fwd_lo_rings[3] = sample_nose_glass_ring(3.990, glass_bvh, count=25, inset=0.004,
                                             ang_min_deg=0.0, ang_max_deg=-180.0,
                                             z_origin=sill_at(3.990)[0])

    armour_rings = [r[idx_arm_r:idx_arm_l + 1] for r in fwd_up_rings[3:]]
    c.live.append(c.skin("ArmourPane", armour_rings, "glass", smooth=True))

    # HoodPane combines all remaining glazing seamlessly with zero ArmourEdge framing forward
    hood_parts = [
        c.skin("Hood aft glazing", aft_rings, "glass", smooth=True),
        c.skin("Hood mid dome", fwd_up_rings[:4], "glass", smooth=True),
        c.skin("Hood fwd lower r flank", [r[:idx_arm_r + 1] for r in fwd_up_rings[3:]], "glass", smooth=True),
        c.skin("Hood fwd lower l flank", [r[idx_arm_l:] for r in fwd_up_rings[3:]], "glass", smooth=True),
        c.skin("Hood lower bowl", fwd_lo_rings, "glass", smooth=True),
    ]
    # Close the blown Perspex hemispherical nose tip cap at Y = 4.96 (sampled directly inside NoseTipCap!)
    tip_ring = fwd_up_rings[-1][:-1] + list(reversed(fwd_lo_rings[-1]))[:-1]
    tip_ctr = Vector(sum((Vector(p) for p in tip_ring), Vector((0.0, 0.0, 0.0)))) / len(tip_ring)
    tip_hit, _, _, _ = glass_bvh.ray_cast(tip_ctr - Vector((0.0, 0.05, 0.0)), Vector((0.0, 1.0, 0.0)), 0.30)
    tip_apex = tuple(Vector((0.0, tip_hit.y - 0.004, tip_hit.z)) if tip_hit is not None else tip_ctr + Vector((0.0, 0.012, 0.0)))
    tip_verts = [tip_apex, *tip_ring]
    tip_faces = [(0, 1 + i, 1 + (i + 1) % len(tip_ring)) for i in range(len(tip_ring))]
    hood_parts.append(c.mesh("Hood nose tip cap", tip_verts, tip_faces, "glass", smooth=True))
    c.live.append(join_meshes("HoodPane", hood_parts, c.group, provenance=False))

    # 2. Minimal Authentic RLM 66 Greenhouse Framing (`Inner *`) — Zero forward bows or mullions!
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
    # Only AftBow (Y=2.63), MidBow (Y=3.115), and MainBow (Y=3.60) on the aft glazed cabin!
    for btag, r_idx, prof, screw_idxs in (
        ("AftBow", 0, bow_prof, (5, 11, 16, 21, 27)),
        ("MidBow", 4, rail_prof, (6, 16, 26)),
        ("MainBow", 8, bow_prof, (5, 11, 16, 21, 27)),
    ):
        ring_pts = aft_rings[r_idx]
        by = aft_ys[r_idx]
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
        depth = .0170 if prof is bow_prof else .0140
        rivet_polyline(c, f"Greenhouse {btag} rivet", ring_pts, lambda p, cc=ctr: (cc - p).normalized(), depth,
                       every=2, radius=.0016, skip_ends=1)
        for si in screw_idxs:
            p = Vector(ring_pts[si])
            in_n = (ctr - p).normalized()
            c.screw(tuple(p + in_n * .017), .0026, tuple(in_n))

    def _aft_inward(p: Vector) -> Vector:
        sz_p, _ = sill_at(p.y)
        return (Vector((0.0, p.y, sz_p - 0.16)) - p).normalized()

    def _fwd_inward(p: Vector) -> Vector:
        return (Vector((0.0, p.y, -0.35)) - p).normalized()

    # Longitudinal rails: AftSill & AftHatchRail along aft cabin (2 bays), plus slim NoseBelt along 0-deg seam (3 bays)
    for rtag, rpts, prof, inward_fn, splits in (
        ("AftSillR", [r[0] for r in aft_rings], sill_prof, _aft_inward, ((0, 5), (4, 9))),
        ("AftSillL", [r[-1] for r in aft_rings], sill_prof, _aft_inward, ((0, 5), (4, 9))),
        ("AftHatchRailR", [r[idx_top_r] for r in aft_rings], rail_prof, _aft_inward, ((0, 5), (4, 9))),
        ("AftHatchRailL", [r[idx_top_l] for r in aft_rings], rail_prof, _aft_inward, ((0, 5), (4, 9))),
        ("NoseBeltR", [r[0] for r in fwd_up_rings], sill_prof, _fwd_inward, ((0, 5), (4, 9), (8, 13))),
        ("NoseBeltL", [r[-1] for r in fwd_up_rings], sill_prof, _fwd_inward, ((0, 5), (4, 9), (8, 13))),
    ):
        for b, (i0, i1) in enumerate(splits):
            c.swept_section(
                f"Inner {rtag} Bay{b}", rpts[i0:i1], prof, inward_fn,
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5),
            )
        shadows.append(c.tube(f"CanopyShadow {rtag}", rpts, .0055, "frame", 2))
        rdepth = .0175 if prof is sill_prof else .0140
        rivet_polyline(c, f"Greenhouse {rtag} rivet", rpts, inward_fn, rdepth, every=2, radius=.0015, skip_ends=1)

    # Horizontal nose-tip belt closing NoseBeltR Bay2 -> NoseBeltL Bay2 around the glazed nose cap
    # (matches exterior ExteriorFrame horizontal nose seam at Y ~ 4.96..5.02, Z ~ -0.45, well below sightline)
    nb_r_end = Vector(fwd_up_rings[-1][0])
    nb_l_end = Vector(fwd_up_rings[-1][-1])
    nb_z = 0.5 * (nb_r_end.z + nb_l_end.z)
    nb_ctr = Vector((0.0, 0.5 * (nb_r_end.y + nb_l_end.y), nb_z))
    nb_front_pts = [tuple(nb_r_end)]
    for k in range(1, 12):
        th = math.pi * k / 12.0
        ray_dir = Vector((math.cos(th), math.sin(th), 0.0)).normalized()
        hit_nb, _, _, _ = glass_bvh.ray_cast(nb_ctr, ray_dir, 0.60)
        if hit_nb is not None:
            p_nb = hit_nb - ray_dir * 0.004
            nb_front_pts.append((p_nb.x, p_nb.y, nb_z))
        else:
            p_fb = nb_ctr + Vector((nb_r_end.x * math.cos(th), 0.075 * math.sin(th), 0.0))
            nb_front_pts.append((p_fb.x, p_fb.y, nb_z))
    nb_front_pts.append(tuple(nb_l_end))
    c.swept_section(
        "Inner NoseBeltFront", nb_front_pts, sill_prof,
        lambda p, cc=nb_ctr: (cc - p).normalized(),
        "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5),
    )
    shadows.append(c.tube("CanopyShadow NoseBeltFront", nb_front_pts, .0055, "frame", 2))

    # Side transition ring pillars at Y = 3.600 connecting NoseBelt (0 deg, Z=-0.335) cleanly up to AftSill / MainBow!
    def _main_trans_arc(side: int) -> list[tuple[float, float, float]]:
        p_bot = Vector(fwd_up_rings[0][0 if side > 0 else -1])
        p_top = Vector(aft_rings[-1][0 if side > 0 else -1])
        pts = [tuple(p_bot)]
        for k in range(1, 6):
            z_k = p_bot.z + (p_top.z - p_bot.z) * (k / 6.0)
            origin_k = Vector((0.0, 3.600, z_k))
            dir_k = Vector((float(side), 0.0, 0.0))
            hit_k, _, _, _ = glass_bvh.ray_cast(origin_k, dir_k, 1.0)
            if hit_k is not None:
                pts.append((hit_k.x - side * 0.004, 3.600, z_k))
            else:
                pts.append(tuple(p_bot.lerp(p_top, k / 6.0)))
        pts.append(tuple(p_top))
        return pts

    for tag, tpts in (("R", _main_trans_arc(1)), ("L", _main_trans_arc(-1))):
        c.swept_section(f"Inner MainRingSide {tag}", tpts, bow_prof, _aft_inward,
                        "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6))

    # Note: the real Ar 234 B-2 aft port side window (Y = 2.63..3.60) is unobstructed vertical
    # glass with no horizontal bar (Udvar-Hazy photos & IL-2 02-left-console.jpg).

    # Compact overhead canopy hatch locking handle tucked cleanly along port AftHatchRailL
    p_lock = Vector(aft_rings[-2][idx_top_l])
    in_lock = _aft_inward(p_lock)
    c.box("Hatch lock latch box", tuple(p_lock + in_lock * 0.018), (.018, .062, .016), "frame", .003)
    c.rod("Hatch lock red handle",
          tuple(p_lock + in_lock * 0.025 + Vector((0, -0.024, 0))),
          tuple(p_lock + in_lock * 0.025 + Vector((0, 0.036, -0.008))),
          .0052, "red", 14)

    # 3. Starboard-Offset Overhead RF 2C Periscope / Rearview Sight (X = +0.145, tucked on MainBow Y ~ 3.60..3.66)
    # Compact roof boss flush against MainBowTop (matching Udvar-Hazy & IL-2 01-forward-panel.jpg; no 25 cm plank!)
    sx_p = 0.145
    p_roof_sb = Vector(aft_rings[-1][13])
    p_roof_fwd_sb = Vector(fwd_up_rings[1][13])  # Y ~ 3.71
    rf_hit_f, _, _, _ = glass_bvh.ray_cast(Vector((sx_p, 3.665, 0.10)), Vector((0.0, 0.0, 1.0)), 0.80)
    rf_hit_a, _, _, _ = glass_bvh.ray_cast(Vector((sx_p, 3.595, 0.10)), Vector((0.0, 0.0, 1.0)), 0.80)
    z_ceil = min(rf_hit_f.z, rf_hit_a.z) if (rf_hit_f is not None and rf_hit_a is not None) else min(p_roof_sb.z, p_roof_fwd_sb.z)
    peri_z_top = z_ceil - 0.016
    c.box("RF 2C roof mounting flange", (sx_p, 3.630, peri_z_top), (.052, .072, .010), "frame", .003)
    for bx in (sx_p - 0.018, sx_p + 0.018):
        for by in (3.602, 3.658):
            c.screw((bx, by, peri_z_top - 0.006), .0022, (0, 0, -1))
    c.box("RF 2C periscope prism housing", (sx_p, 3.638, peri_z_top - 0.018), (.046, .062, .028), "black", .008,
          smooth=True)
    c.rod("RF 2C vertical turret tube", (sx_p, 3.638, peri_z_top - 0.016),
          (sx_p, 3.638, z_ceil - 0.008), .016, "frame", 20)
    c.rod("RF 2C optical barrel", (sx_p, 3.634, peri_z_top - 0.019), (sx_p, 3.596, peri_z_top - 0.023), .012, "steel", 20)
    eye_ax = Vector((0.0, -1.0, -0.10)).normalized()
    eye_o = Vector((sx_p, 3.602, peri_z_top - 0.022))
    knurl = [(.0135 + (.0010 if j % 2 else 0.0), -.008 + .016 * j / 13) for j in range(14)]
    lathe(c, "RF 2C knurled focus ring", eye_o + eye_ax * .005, eye_ax,
          [(.0120, -.008)] + knurl + [(.0120, .008)], "steel", 32, smooth=False)
    lathe(c, "RF 2C eyepiece bezel", eye_o + eye_ax * .016, eye_ax,
          [(.0100, -.003), (.0142, -.003), (.0150, .002), (.0128, .004), (.0100, .004)], "steel", 28)
    lathe(c, "RF 2C eyepiece rubber cup", eye_o + eye_ax * .020, eye_ax,
          [(.0105, .000), (.0145, .000), (.0165, .006), (.0175, .012), (.0165, .014), (.0140, .009),
           (.0110, .004)], "rubber", 28)
    c.disk("RF 2C eyepiece optic", tuple(eye_o + eye_ax * .022), .0100, .003, "optic", 22, tuple(-eye_ax))
    for side in (-1, 1):
        c.disk("RF 2C azimuth clamp knob", (sx_p + side * 0.028, 3.638, peri_z_top - 0.018), .0065, .007, "brass", 16, (1, 0, 0))

    # 4. Port Upper-Left FK 38 Emergency Compass bolted flush onto inner curve of MainBow (Y ~ 3.605)
    # Matching IL-2 01-forward-panel.jpg & Stormbirds 3D cutaway (zero long forward cantilever boom!)
    p_fk_bow = Vector(aft_rings[-1][idx_top_l])
    in_fk = _aft_inward(p_fk_bow)
    p_fk_anchor = p_fk_bow + in_fk * 0.008
    fk_pos = p_fk_bow + in_fk * 0.048 + Vector((0.0, 0.012, -0.008))
    p_fk_mount = p_fk_anchor.lerp(fk_pos, 0.56)
    c.rod("FK 38 bow flange bracket", tuple(p_fk_anchor), tuple(p_fk_mount), .0085, "frame", 12)
    c.box("FK 38 compass body", tuple(fk_pos), (.048, .040, .048), "black", .007, smooth=True)
    c.box("FK 38 placard plate", (fk_pos.x, fk_pos.y - 0.015, fk_pos.z - 0.030), (.050, .010, .018), "frame", .002)
    c.disk("Compass bezel", (fk_pos.x, fk_pos.y - 0.022, fk_pos.z), .0195, .007, "black", 22, (0, 1, 0))
    fk_face = c.face("FK 38 dial face", (fk_pos.x, fk_pos.y - 0.0265, fk_pos.z), 0.0175, "Compass")
    c.live.append(fk_face)
    c.placard_front("Fk38", fk_pos.x, fk_pos.y - 0.021, fk_pos.z - 0.030, .046, .014)

    c.live.append(join_meshes("CabinShadowCanopy", shadows, c.group, provenance=False))


# ---------------------------------------------------------------------------
# Compact Low-Slung Gerätebrett (Preserving Panoramic Glazed Nose) & Revi 16B
# ---------------------------------------------------------------------------


def build_panel(c: Ar234ShowcaseCockpit, ext: dict) -> None:
    panel_y = PANEL_Y  # 4.020
    blind_y = BLIND_Y  # 4.002

    # Compact Floating Central Gerätebrett Pedestal (X in [-0.215, +0.235], Z in [-0.145, +0.075])
    # Suspended cleanly above the open lower glazed nose bowl and Lotfe 7K!
    panel_outline = [
        (-0.215, -0.145), (0.235, -0.145),
        (0.235, 0.035), (0.205, 0.068),
        (0.065, 0.074), (-0.175, 0.074),
        (-0.210, 0.046), (-0.215, -0.020),
    ]
    c.plate("Ar 234 centre main panel backing", panel_outline, panel_y + 0.002, .018, "frame", .003)
    main_face = c.mesh(
        "Ar 234 centre main panel",
        [(x, panel_y, z) for x, z in panel_outline],
        [tuple(range(len(panel_outline)))],
        "panel",
    )
    if main_face.data.polygons and main_face.data.polygons[0].normal.y > 0:
        main_face.data.flip_normals()

    # Rear watertight housing & slim diagonal suspension struts anchoring pedestal into side consoles!
    c.box("Instrument panel rear shroud", (0.010, panel_y + 0.060, -0.036), (.420, .096, .195), "frame", .008)
    for side in (-1, 1):
        c.tube("Panel suspension strut", [
            (side * 0.165, panel_y + 0.015, -0.130),
            (side * 0.255, panel_y - 0.025, -0.155),
            (side * 0.340, 3.945, -0.185),
        ], .011, "frame", 3)

    # Slim matte anti-glare edge trim along top (zero bulky crash pad obstructing forward view)
    c.box("Panel glare top lip", (0.0, panel_y + 0.045, 0.075), (.390, .096, .010), "paint", .003)

    # Shock-mounted Blind-Flying Six-Pack (Geräteträger Fl 22000) — left/centre cluster
    blind_outline = [
        (-0.205, -0.128), (0.068, -0.128),
        (0.068, 0.042), (0.042, 0.060),
        (-0.172, 0.060), (-0.202, 0.038),
        (-0.205, -0.025),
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
    for sx, sz in ((-0.194, -0.114), (-0.190, 0.028), (0.056, 0.038), (0.054, -0.114)):
        c.disk("Blind-panel shock mount", (sx, blind_y - 0.005, sz), .0075, .009, "rubber", 14)
        c.screw((sx, blind_y - 0.010, sz), .0030)

    # Blind Six-Pack (Airspeed 0..900, Horizon+SlipBall, Climb, Altitude, Direction, AFN-2 Homing)
    flight_instruments = (
        ("Airspeed", -0.156, 0.010, 0.034, "needle", "black"),
        ("Horizon", -0.066, 0.012, 0.038, "horizon", "frame"),
        ("Climb", 0.022, 0.010, 0.033, "needle", "frame"),
        ("Altitude", -0.156, -0.078, 0.034, None, "black"),
        ("Direction", -0.066, -0.078, 0.036, "card", "frame"),
        ("Homing", 0.022, -0.078, 0.032, None, "frame"),
    )
    for name, ix, iz, ir, action, fmat in flight_instruments:
        c.instrument(name, ix, blind_y - 0.003, iz, ir, action, flange_mat=fmat)

    c.face("Altitude km inset", (-0.156, blind_y - 0.009, -0.090), 0.011, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.156, blind_y - 0.0125, -0.090), 0.010, 0.0008)
    c.needle("NeedleAltitude", (-0.156, blind_y - 0.0145, -0.078), 0.030, 0.0015)
    c.disk("Altimeter pivot pin", (-0.156, blind_y - 0.016, -0.078), 0.0032, 0.002, "black", 14)

    c.live.append(c.disk("SlipBall", (-0.066, blind_y - 0.017, -0.018), 0.0036, 0.005, "ink", 18))

    # Right Winglet on Central Pedestal: Twin Jumo 004B Tachometers + Trim Indicators + Arming Toggles
    for name, ix, iz, ir, action, tile_key, fmat in (
        ("RpmLeft", 0.118, 0.012, 0.031, "needle", "RpmLeft", "black"),
        ("RpmRight", 0.194, 0.012, 0.031, "needle", "RpmRight", "black"),
        ("Stabiliser", 0.118, -0.068, 0.022, "needle", "Stabiliser", "frame"),
        ("RudderTrim", 0.194, -0.068, 0.022, "needle", "RudderTrim", "frame"),
    ):
        c.instrument(name, ix, panel_y - 0.003, iz, ir, action, tile=tile_key, flange_mat=fmat)

    c.box("Bomb release switch box", (0.156, panel_y - 0.010, -0.118), (.112, .020, .030), "black", .003)
    for k, sx in enumerate((0.116, 0.142, 0.168, 0.194)):
        c.disk("Bomb switch nut", (sx, panel_y - 0.021, -0.118), .0050, .005, "steel", 14)
        c.rod("Bomb switch lever", (sx, panel_y - 0.023, -0.118),
              (sx, panel_y - 0.034, -0.112 if k % 2 == 0 else -0.124), .0020, "alloy", 10)

    # Compact Fold-Away Left BZA Target Sighting Vane (replaces Revi 16B!)
    c.box("BZA mount bracket", (-0.195, panel_y - 0.008, 0.072), (.052, .036, .018), "frame", .003)
    c.box("BZA placard backing", (-0.210, 3.956, 0.088), (.046, .012, .018), "frame", .002)
    c.rod("BZA pivot arm", (-0.195, panel_y - 0.018, 0.078), (-0.210, 3.960, 0.115), .0055, "steel", 12)
    bza_glass = [
        (-0.232, 3.952, 0.095), (-0.188, 3.952, 0.095),
        (-0.188, 3.968, 0.135), (-0.232, 3.968, 0.135),
    ]
    c.mesh("BZA aiming glass", bza_glass, [(0, 1, 2, 3)], "glass", smooth=False)
    for a, b in ((bza_glass[0], bza_glass[1]), (bza_glass[0], bza_glass[3]), (bza_glass[1], bza_glass[2])):
        c.strip("BZA vane frame", a, b, .0035, .004, "frame")
    c.placard_front("Bza", -0.210, 3.949, 0.088, .042, .014)

    # Exact tiny centered ReflectorPane reference datum (hidden by FighterCockpit.cs Fit.Ar234; 0.00 mm optical error)
    sx, sy, sz = 0.0, REFLECTOR_Y, PILOT_EYE[2]
    rw = 0.008
    reflector = [
        (sx - rw, sy - 0.004, sz - 0.005),
        (sx + rw, sy - 0.004, sz - 0.005),
        (sx + rw, sy + 0.004, sz + 0.005),
        (sx - rw, sy + 0.004, sz + 0.005),
    ]
    c.pane("ReflectorPane", reflector)


# ---------------------------------------------------------------------------
# Port & Starboard Side Consoles (Nested Inside Lower Glazed-Nose Sidewalls)
# ---------------------------------------------------------------------------


def build_consoles(c: Ar234ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]

    # Side consoles sit cleanly at Z_top = -0.145, Z_bot = -0.320 (above lower 0-deg glazing belt!)
    # hugging inside ExteriorSkin/NoseDomeUpper (margin >= 28 mm) and tied down to aft floor pan.
    z_top = -0.145
    z_bot = -0.320
    con_ys = [3.02, 3.34, 3.66, 3.94]
    ix = 0.295

    for side, sfx in ((-1, "Port"), (1, "Starboard")):
        top_rings, front_rings = [], []
        for cy in con_ys:
            ox_t = max(ix + 0.14, min(0.56, skin_outer_x(cy, z_top, hull_bvh) - 0.028))
            ox_b = max(ix + 0.16, min(0.60, skin_outer_x(cy, z_bot, hull_bvh) - 0.028))
            if side < 0:
                top_rings.append([(-ox_t, cy, z_top), (-ix, cy, z_top)])
                front_rings.append([(-ix, cy, z_top), (-ix, cy, z_bot), (-ox_b, cy, z_bot)])
            else:
                top_rings.append([(ix, cy, z_top), (ox_t, cy, z_top)])
                front_rings.append([(ox_b, cy, z_bot), (ix, cy, z_bot), (ix, cy, z_top)])
        c.skin(f"{sfx} console deck", top_rings, "black", thickness=0.009, smooth=False)
        c.skin(f"{sfx} console carcass", front_rings, "paint", thickness=0.009, smooth=False)
        for cy in (con_ys[0], con_ys[-1]):
            ox_t = max(ix + 0.14, min(0.56, skin_outer_x(cy, z_top, hull_bvh) - 0.028))
            ox_b = max(ix + 0.16, min(0.60, skin_outer_x(cy, z_bot, hull_bvh) - 0.028))
            c.plate(f"{sfx} console end bulkhead", [
                (side * ix, z_bot), (side * ox_b, z_bot), (side * ox_t, z_top), (side * ix, z_top),
            ], cy, .010, "frame", .0015)
        c.rod(f"{sfx} console floor stanchion",
              (side * 0.34, 3.48, z_bot), (side * 0.28, 3.48, FLOOR_Z + 0.020), .010, "frame", 12)

    # =========================================================================
    # PORT CONSOLE: Forward OAT Pod, Twin Jumo 004B Throttles (ThrottleLever),
    # Riedel/Fuel Cocks, Gear Lamps + Flap/Gear Levers, Trim Wheels, Starthilfe
    # =========================================================================

    # 1. Port Forward OAT (-60..+40 °C) Instrument Pod (Y = 3.88..3.93, vertical -Y facing eye)
    c.box("Port OAT gauge housing", (-0.365, 3.908, z_top + 0.036), (.072, .050, .068), "frame", .006)
    c.instrument("Oat", -0.365, 3.880, z_top + 0.038, 0.022, None, flange_mat="frame")

    # 2. Twin Jumo 004B Thrust Quadrant + Animated `ThrottleLever` (Y = 3.66 .. 3.87)
    c.box("Jumo 004B throttle quadrant", (-0.382, 3.765, z_top + 0.026), (.132, .210, .050), "frame", .008)
    c.box("Throttle gate top plate", (-0.382, 3.765, z_top + 0.052), (.114, .188, .008), "steel", .002)
    for tx, sfx in ((-0.408, "L"), (-0.356, "R")):
        c.box(f"Throttle gate slot {sfx}", (tx, 3.765, z_top + 0.057), (.015, .158, .006), "black", .0015)
        for k in range(6):
            c.box("Throttle detent notch", (tx, 3.700 + k * 0.026, z_top + 0.061), (.017, .004, .003), "steel", .0006)
    thr_before = len(c.group.objects)
    for tx, sfx in ((-0.408, "L"), (-0.356, "R")):
        c.tube(f"Jumo thrust arm {sfx}", [
            (tx, 3.760, z_top + 0.054),
            (tx, 3.772, z_top + 0.100),
            (tx, 3.794, z_top + 0.132),
        ], .0074, "steel", 3)
        arm_dir = Vector((0.0, 0.022, 0.032)).normalized()
        arm_top = Vector((tx, 3.794, z_top + 0.132))
        lathe(c, f"Jumo thrust lever collar {sfx}", arm_top - arm_dir * .010, arm_dir,
              [(.0050, -.006), (.0094, -.004), (.0094, .006), (.0058, .009)], "steel", 20)
        yellow_mushroom_knob(c, f"Jumo thrust grip {sfx}", arm_top + arm_dir * .020, arm_dir, .0165)
    c.animated_specs.append(("ThrottleLever", list(c.group.objects)[thr_before:], (-0.382, 3.760, z_top + 0.054), None))
    c.disk("Throttle friction wheel", (-0.315, 3.765, z_top + 0.026), .020, .012, "black", 22, (1, 0, 0))
    c.disk("Throttle friction nut", (-0.308, 3.765, z_top + 0.026), .0075, .006, "brass", 14, (1, 0, 0))
    c.placard_console("Power", -0.318, 3.765, z_top + 0.058, .112, .024, side=-1)

    # 3. Undercarriage Indicator Box & Animated GearLever / FlapLever (Y = 3.51 .. 3.66, ahead of eye!)
    c.box("Flap and gear selector box", (-0.398, 3.585, z_top + 0.022), (.142, .148, .042), "black", .006)
    c.box("Undercarriage indicator housing", (-0.382, 3.625, z_top + 0.056), (.098, .028, .042), "frame", .004)
    c.placard_front("Gear", -0.382, 3.609, z_top + 0.068, .076, .0185)
    for gx, gname, gmat in (
        (-0.408, "GearDownLeft", "green"),
        (-0.382, "GearUp", "red"),
        (-0.356, "GearDownRight", "green"),
    ):
        c.disk("Gear lamp bezel", (gx, 3.610, z_top + 0.048), .0084, .005, "steel", 16)
        c.live.append(c.disk(gname, (gx, 3.607, z_top + 0.048), .0060, .005, gmat, 16))
    c.placard_console("Flap", -0.332, 3.550, z_top + 0.045, .108, .022, side=-1)
    for sx, sname, n_name, scol, sy_pos, sy_end in (
        (-0.370, "Landeklappen lever", "FlapLever", "yellow", 3.545, 3.568),
        (-0.418, "Fahrwerk lever", "GearLever", "red", 3.545, 3.522),
    ):
        c.box(f"{sname} slot", (sx, sy_pos, z_top + 0.044), (.012, .072, .006), "steel", .001)
        l_before = len(c.group.objects)
        c.rod(f"{sname} shaft", (sx, sy_pos, z_top + 0.042), (sx, sy_end, z_top + 0.094), .0046, "steel", 12)
        c.knob_sculpted(f"{sname} grip", sx, sy_end, z_top + 0.100, .0092, .0092, .0092, scol)
        c.animated_specs.append((n_name, list(c.group.objects)[l_before:], (sx, sy_pos, z_top + 0.042), None))

    # 4. Riedel Starter T-Handles & Brandhahn Fuel Shutoff Cocks (Y = 3.34 .. 3.50)
    c.box("Starter and fuel cock block", (-0.395, 3.415, z_top + 0.020), (.142, .142, .040), "frame", .006)
    for fx, scol, sfx in ((-0.425, "yellow", "L"), (-0.372, "red", "R")):
        c.disk(f"Fuel cock boss {sfx}", (fx, 3.452, z_top + 0.042), .012, .009, "steel", 18, (0, 0, 1))
        c.rod(f"Fuel cock lever {sfx}", (fx, 3.452, z_top + 0.044), (fx, 3.468, z_top + 0.082), .0046, "steel", 12)
        c.knob_sculpted(f"Fuel cock knob {sfx}", fx, 3.472, z_top + 0.088, .0090, .0090, .0090, scol)
        c.disk(f"Riedel bushing {sfx}", (fx, 3.378, z_top + 0.042), .010, .009, "steel", 18, (0, 0, 1))
        c.rod(f"Riedel pull rod {sfx}", (fx, 3.378, z_top + 0.044), (fx, 3.378, z_top + 0.080), .0044, "alloy", 12)
        c.rod(f"Riedel T-handle {sfx}", (fx - 0.017, 3.378, z_top + 0.080),
              (fx + 0.017, 3.378, z_top + 0.080), .0065, "black", 18)
    c.placard_console("Starter", -0.326, 3.415, z_top + 0.042, .108, .025, side=-1)

    # Spoked ElevatorTrimWheel & RudderTrimWheel on Inboard Port Console Face (Y = 3.36 / 3.48)
    c.box("Port trim wheel gearbox", (-0.315, 3.420, z_top - 0.046), (.052, .190, .086), "frame", .006)
    for wy, wx, wr, wcol, wname, nname in (
        (3.465, -0.280, 0.056, "black", "Elevator", "ElevatorTrimWheel"),
        (3.345, -0.280, 0.042, "red", "Rudder", "RudderTrimWheel"),
    ):
        c.disk(f"{wname} trim hub", (wx - 0.012, wy, z_top - 0.046), .010, .022, "steel", 16, (1, 0, 0))
        w_before = len(c.group.objects)
        tw_pts = [(wx, wy + wr * math.cos(math.tau * i / 32),
                   z_top - 0.046 + wr * math.sin(math.tau * i / 32)) for i in range(33)]
        c.tube(f"{wname} trim wheel", tw_pts, .0070 if wr > 0.05 else .0054, wcol, 3)
        for idx in (0, 10, 21):
            c.rod(f"{wname} trim spoke", (wx, wy, z_top - 0.046), tw_pts[idx], .0040, "steel", 10)
        c.animated_specs.append((nname, list(c.group.objects)[w_before:], (wx, wy, z_top - 0.046), None))
    c.placard_side("Trim", -0.286, 3.420, z_top + 0.018, .112, .0246, normal_x=1.0)

    # 5. Guarded Starthilfe HWK 500 RATO Box + Aft Signal Flare Dispenser (Y = 3.04 .. 3.29)
    c.box("Starthilfe RATO box", (-0.405, 3.215, z_top + 0.022), (.138, .148, .042), "frame", .007)
    c.box("Starthilfe red warning faceplate", (-0.405, 3.215, z_top + 0.045), (.116, .126, .006), "red", .002)
    c.placard_console("Starthilfe", -0.340, 3.215, z_top + 0.052, .112, .0246, side=-1)
    for ry, rlabel in ((3.250, "Ignite"), (3.180, "Jettison")):
        c.disk(f"RATO switch collar {rlabel}", (-0.412, ry, z_top + 0.051), .0095, .006, "steel", 16, (0, 0, 1))
        c.rod(f"RATO toggle {rlabel}", (-0.412, ry, z_top + 0.053), (-0.412, ry + 0.012, z_top + 0.082), .0036, "alloy", 12)
        c.tube(f"RATO switch guard {rlabel}", [
            (-0.432, ry - 0.013, z_top + 0.048), (-0.432, ry - 0.013, z_top + 0.086),
            (-0.392, ry - 0.013, z_top + 0.086), (-0.392, ry - 0.013, z_top + 0.048),
        ], .0022, "yellow", 2)

    c.box("Flare cartridge box", (-0.415, 3.075, z_top + 0.018), (.125, .086, .034), "black", .005)
    c.placard_console("Flare", -0.355, 3.075, z_top + 0.038, .080, .022, side=-1)
    for fy in (3.095, 3.055):
        c.disk("Flare tube cap", (-0.418, fy, z_top + 0.040), .013, .008, "brass", 16, (0, 0, 1))

    # =========================================================================
    # STARBOARD CONSOLE: Forward Vertical Jumo 004B Engine/Fuel Bank (-Y),
    # Patina PDS Autopilot, FuG 16ZY/25a Radio, High Sill-Mounted Höhenatemgerät,
    # and Rear-Bulkhead Bordnetz Breaker Panel (Teil 9A)
    # =========================================================================

    # 1. Forward Starboard Jumo 004B Engine Temperatures, Fuel & Pressures Subpanel (Y = 3.856, vertical -Y)
    c.box("Starboard engine instrument box", (0.376, 3.896, z_top + 0.075), (.172, .078, .154), "frame", .007)
    for name, ix, iz, ir, action, tile_key, fmat in (
        ("GasTempLeft", 0.334, z_top + 0.125, 0.023, "needle", "GasTempLeft", "frame"),
        ("GasTempRight", 0.422, z_top + 0.125, 0.023, "needle", "GasTempRight", "frame"),
        ("FuelFront", 0.334, z_top + 0.072, 0.022, "needle", "FuelFront", "frame"),
        ("FuelRear", 0.422, z_top + 0.072, 0.022, "needle", "FuelRear", "frame"),
        ("FuelPressure", 0.318, z_top + 0.024, 0.018, None, "FuelPressure", "frame"),
        ("GasPressure", 0.376, z_top + 0.024, 0.018, None, "GasPressure", "frame"),
        ("OilPressure", 0.434, z_top + 0.024, 0.018, None, "OilPressure", "frame"),
    ):
        c.instrument(name, ix, 3.856, iz, ir, action, tile=tile_key, flange_mat=fmat)

    # 2. Patina PDS 3-Axis Autopilot Box (Y = 3.60 .. 3.81)
    c.box("Patina PDS autopilot chassis", (0.388, 3.705, z_top + 0.032), (.134, .198, .064), "frame", .008)
    c.box("Patina PDS Bakelite faceplate", (0.388, 3.705, z_top + 0.066), (.116, .178, .008), "black", .002)
    c.placard_console("Patina", 0.326, 3.705, z_top + 0.073, .138, .026, side=1)
    c.disk("Patina course setting drum", (0.402, 3.755, z_top + 0.078), .024, .015, "black", 24, (0, 0, 1))
    c.disk("Patina course drum center", (0.402, 3.755, z_top + 0.088), .0095, .005, "brass", 16, (0, 0, 1))
    for py, pcol in ((3.695, "yellow"), (3.660, "alloy"), (3.628, "red")):
        c.disk("Patina toggle collar", (0.402, py, z_top + 0.073), .0075, .005, "steel", 16, (0, 0, 1))
        c.rod("Patina axis lever", (0.402, py, z_top + 0.075), (0.402, py + 0.009, z_top + 0.106), .0034, "steel", 12)
        c.knob_sculpted("Patina lever tip", 0.402, py + 0.011, z_top + 0.110, .0068, .0068, .0068, pcol)
    c.disk("Patina engage lamp bezel", (0.358, 3.755, z_top + 0.073), .0085, .005, "steel", 16, (0, 0, 1))
    c.disk("Patina engage green lamp", (0.358, 3.755, z_top + 0.077), .0060, .005, "green", 16, (0, 0, 1))

    # 3. FuG 16ZY VHF Radio & FuG 25a IFF Transponder Unit (Y = 3.36 .. 3.57)
    c.box("FuG 16ZY radio chassis", (0.402, 3.465, z_top + 0.028), (.140, .185, .056), "black", .008)
    c.placard_console("Radio", 0.332, 3.465, z_top + 0.059, .140, .026, side=1)
    for ry in (3.520, 3.465, 3.410):
        c.disk("FuG tuning collar", (0.394, ry, z_top + 0.059), .014, .005, "alloy", 18, (0, 0, 1))
        c.disk("FuG vernier knob", (0.394, ry, z_top + 0.069), .011, .015, "black", 18, (0, 0, 1))
    c.disk("FuG 25a IFF rotary collar", (0.438, 3.490, z_top + 0.059), .013, .006, "steel", 16, (0, 0, 1))
    c.box("FuG 25a IFF pointer bar", (0.438, 3.490, z_top + 0.068), (.022, .008, .010), "yellow", .002)
    c.disk("FuG 25a zeroize button", (0.438, 3.430, z_top + 0.063), .0085, .010, "red", 16, (0, 0, 1))

    # 4. High Starboard Sill-Mounted Höhenatemgerät Oxygen Regulator (Y = 3.12 .. 3.28, Z = -0.025)
    c.box("Oxygen regulator pedestal", (0.460, 3.200, z_top + 0.050), (.092, .120, .098), "frame", .005)
    oz = -0.025
    c.box("Oxygen regulator body", (0.465, 3.200, oz), (.105, .145, .076), "blue", .009)
    c.placard_console("OxygenValve", 0.465, 3.200, oz + 0.040, .112, .032, side=1)
    c.disk("Oxygen gauge bezel", (0.410, 3.232, oz + 0.004), .022, .010, "black", 24, (1, 0, 0))
    oxy_face = c.card("Oxygen regulator dial", [
        (0.404, 3.251, oz - 0.015), (0.404, 3.213, oz - 0.015),
        (0.404, 3.213, oz + 0.023), (0.404, 3.251, oz + 0.023),
    ], [(0, 1, 2, 3)], "dial")
    set_card_uvs(oxy_face, lambda vi: c.uv("Oxygen", *((0, 0), (1, 0), (1, 1), (0, 1))[vi]))
    c.atlas_objects.add(oxy_face)

    c.disk("Oxygen blinker bezel", (0.410, 3.168, oz + 0.012), .014, .009, "black", 20, (1, 0, 0))
    flow_face = c.card("Oxygen flow dial", [
        (0.404, 3.180, oz - 0.000), (0.404, 3.156, oz - 0.000),
        (0.404, 3.156, oz + 0.024), (0.404, 3.180, oz + 0.024),
    ], [(0, 1, 2, 3)], "dial")
    set_card_uvs(flow_face, lambda vi: c.uv("OxygenFlow", *((0, 0), (1, 0), (1, 1), (0, 1))[vi]))
    c.atlas_objects.add(flow_face)

    c.disk("Oxygen shutoff handwheel", (0.406, 3.168, oz - 0.018), .015, .010, "blue", 20, (1, 0, 0))
    c.disk("Oxygen shutoff center nut", (0.399, 3.168, oz - 0.018), .005, .004, "brass", 12, (1, 0, 0))
    hose_pts = [
        (0.435, 3.145, oz - 0.025),
        (0.410, 3.070, oz - 0.045),
        (0.400, 2.980, oz - 0.025),
        (0.425, 2.880, oz + 0.015),
        (0.495, 2.790, oz + 0.035),
    ]
    c.tube("Corrugated oxygen hose", hose_pts, .010, "rubber", 4)
    for k in range(12):
        t = k / 11.0
        seg = min(len(hose_pts) - 2, int(t * (len(hose_pts) - 1)))
        lt = t * (len(hose_pts) - 1) - seg
        p0, p1 = Vector(hose_pts[seg]), Vector(hose_pts[seg + 1])
        pm = p0.lerp(p1, lt)
        c.disk("Oxygen hose corrugation", tuple(pm), .0118, .0042, "rubber", 14, tuple(p1 - p0))
    c.box("Oxygen hose wall clip", (0.530, 2.790, oz + 0.035), (.085, .024, .024), "frame", .003)

    # 5. Rear-Bulkhead Bordnetz-Selbstschalter Circuit Breaker Panel (vertical at Y = 2.705)
    by_bh = AFT_BULKHEAD_Y + 0.032
    c.box("Bordnetz breaker chassis", (0.335, by_bh, -0.145), (.175, .042, .205), "frame", .007)
    c.box("Bordnetz Bakelite face", (0.335, by_bh + 0.023, -0.145), (.154, .008, .185), "black", .002)
    hx, hz = 0.072, 0.012
    by_pl = by_bh + 0.028
    ep = c.card("Electrical", [
        (0.335 + hx, by_pl, -0.042 - hz), (0.335 - hx, by_pl, -0.042 - hz),
        (0.335 - hx, by_pl, -0.042 + hz), (0.335 + hx, by_pl, -0.042 + hz),
    ], [(0, 1, 2, 3)], "dial", facing="eye", kind="card")
    uvs = c.placard_uv_map("Electrical")
    set_card_uvs(ep, lambda vi, u=uvs: c.uv("Electrical", *u[vi]))
    c.atlas_objects.add(ep)
    for col_i, rx in enumerate((0.295, 0.335, 0.375)):
        if col_i == 0:
            c.box("Red breaker guard strip", (rx, by_pl, -0.155), (.020, .003, .148), "red", .0006)
        elif col_i == 1:
            c.box("Amber breaker guard strip", (rx, by_pl, -0.155), (.020, .003, .148), "amber", .0006)
        for row_i in range(4):
            bz = -0.095 - row_i * 0.036
            c.disk("Breaker collar", (rx, by_pl + 0.005, bz), .0078, .005, "steel", 14, (0, 1, 0))
            c.disk("Breaker plunger", (rx, by_pl + 0.012, bz), .0052, .009, "black", 12, (0, 1, 0))
            cap_mat = "red" if (col_i == 0 and row_i in (0, 1)) else ("amber" if (col_i == 1 and row_i == 0) else "ink")
            c.disk("Breaker indicator cap", (rx, by_pl + 0.017, bz), .0040, .003, cap_mat, 12, (0, 1, 0))
    for gz in (-0.072, -0.148, -0.222):
        c.tube("Breaker steel guard rail", [
            (0.280, by_pl, gz), (0.280, by_pl + 0.025, gz),
            (0.390, by_pl + 0.025, gz), (0.390, by_pl, gz),
        ], .0022, "steel", 2)


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: Ar234ShowcaseCockpit, ext: dict) -> None:
    skin_bvh = ext["skin_bvh"]
    rings = []
    for yf in (2.68, 3.00, 3.30, 3.59):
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
        (-0.21, -0.14), (0.23, -0.14), (0.22, 0.06), (-0.19, 0.06),
    ], PANEL_Y + 0.010, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-0.48, -0.56), (0.48, -0.56), (0.54, -0.05), (0.32, 0.36), (-0.32, 0.36), (-0.54, -0.05),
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
