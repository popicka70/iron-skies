"""Build the showcase Douglas C-47A-15-DK Skytrain flight-deck cockpit
("THAT'S ALL, BROTHER", 3X-W, 42-92847, twin Pratt & Whitney R-1830-92 Twin Wasp, June 1944).

Fitted directly to `c47_lod0.glb` exterior BVHs (`ExteriorSkin`, `ExteriorGlass`, `ExteriorFrame`)
with genuine stepped flat-faceted Douglas V-pane windscreens & watertight hull cutout:
- Single-manifold glazing extraction (`ArmourPane`, `QuarterPanes`, `HoodPane`, `0.00 mm` shared
  mount seams, `4.5 mm` inset, straight `Inner *` U-channel frames, opaque `Flight deck roof
  headliner` hugging `CockpitRoofCap`, `~245 mm` headroom).
- Center-coaming standby magnetic compass (`Y = 5.20, Z = 1.145`), exposed lower coaming wiper
  cross-shaft & gearboxes (zero upper-header black boxes), compact wide smooth `Overhead eyebrow
  console` tucked aft behind the top header (`Y = 4.78..4.91`), and slim 20-segment dark
  olive-khaki `Overhead canvas defroster duct` hugging the port upper window header (`> 200 mm`).
- TO 1C-47-1 Fig. 1-11 & Le Bourget / NMUSAF panel (`PANEL_Y = 5.110`): prominent upper-center
  square-bezeled Sperry A-3 / C-1 Autopilot (`AutopilotDir`, `AutopilotAtt`, `AutopilotVac`)
  over dual-needle coaxial R-1830-92 row (`Boost`, `Rpm`, `OilPress`, `FuelPress`), shock-mounted
  pilot 6-pack on `PILOT_X = -0.340`, varied co-pilot instruments (`AirspeedCo`, `AltimeterCo`,
  coaxial `OilTemp`/`Coolant`, vertical `Liquidometer` `FuelQty`, `Flap`, `Engine warning`).
- Outboard cranked Douglas `ControlColumn` (`X = +-0.555 -> +-0.340`) keeping footwells and
  animated `RudderPedalLeft`/`RudderPedalRight` 100% open, compact upright TO 1C-47-1 Fig. 1-10
  pedestal (`PropLever`, `ThrottleLever`, `MixtureLever`, `ElevatorTrimWheel`, `RudderTrimWheel`,
  `GearLever`, `FlapLever`, live `-Y` trim dials), weathered dark olive-slate floorboards, and
  clean diamond-quilted sidewalls without flat side office shelves or hip-mounted radio racks.

100% original geometry & procedural textures (Protected ADR-0015, zero external images).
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
    from mathutils import Euler, Vector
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
    from build_ju88_cockpit import (  # noqa: E402
        build_recessed_bezel,
        cable_loom,
        corrugated_hose,
        fairing_gusset_web,
        gated_quadrant_deck,
        hex_bolt,
        knurled_handwheel,
        lathe,
        overhead_latch_assembly,
        padded_roll,
        quilted_diamond_panel,
        rivet_frame_strip,
        sculpted_headrest,
        sculpted_overhead_console,
    )


# ---------------------------------------------------------------------------
# Authoritative Douglas C-47A-15-DK Skytrain Coordinates (Blender Frame)
# +X starboard, +Y nose/forward, +Z up. Origin at sim CoG (SPINNER_TIP_Y = 7.00).
# ---------------------------------------------------------------------------

PILOT_X = -0.340
COPILOT_X = 0.340
PILOT_EYE = (-0.340, 4.480, 1.220)
FLOOR_Z = 0.480
PANEL_Y = 5.110
BLIND_Y = 5.092
AFT_BULKHEAD_Y = 4.045
FWD_FIREWALL_Y = 5.520

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "c47"
ART_PX = 512


# ---------------------------------------------------------------------------
# 7x7 Show-Accurate C-47A Instrument & Placard Atlas (Fit.Skytrain)
# ---------------------------------------------------------------------------

US_CLIMB_MARKS = ("6", "4", "2", "1", "0", "1", "2", "4", "6")
US_CLIMB_ANGLES = (-139, -107, -71, -43, 0, 43, 71, 107, 139)

C47_DIALS: dict[str, tuple] = {
    "Airspeed": ("AIR SPEED", "M.P.H.", (0, 50, 100, 150, 200, 250, 300),
                 tuple(-144 + 288 * i / 6 for i in range(7)), 5),
    "Horizon": ("", "", (), (), 1),
    "Climb": ("RATE OF CLIMB", "1000 FT/MIN", US_CLIMB_MARKS, US_CLIMB_ANGLES, 2),
    "Altitude": ("ALTIMETER", "FEET x100", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "x1000", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("DIR GYRO", "SPERRY", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "E", 12, 15, "S", 21, 24, "W", 30, 33),
                tuple(range(0, 360, 30)), 3),
    "TurnBank": ("TURN & BANK", "AN 5820-1", (), (), 1),
    "Clock": ("ELAPSED TIME", "8 DAYS", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "Rpm": ("TACHOMETER", "RPM x100", (0, 5, 10, 15, 20, 25, 30, 35),
            tuple(-135 + 270 * i / 7 for i in range(8)), 5),
    "Boost": ("MAN PRESS", "IN. HG", (10, 20, 30, 40, 50, 60),
              tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    "Coolant": ("CYL HEAD", "°C", (0, 50, 100, 150, 200, 250, 300),
                tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    "OilTemp": ("OIL TEMP", "°C", (0, 20, 40, 60, 80, 100, 120),
                tuple(-135 + 270 * i / 6 for i in range(7)), 2),
    "OilPress": ("OIL PRESS", "P.S.I.", (0, 25, 50, 75, 100),
                 (-135, -67.5, 0, 67.5, 135), 5),
    "FuelPress": ("FUEL PRESS", "P.S.I.", (0, 5, 10, 15, 20, 25),
                  tuple(-135 + 270 * i / 5 for i in range(6)), 5),
    "FuelQty": ("FUEL QTY", "U.S. GAL", (0, 200, 400, 600, 800),
                (-135, -67.5, 0, 67.5, 135), 4),
    "BrakePress": ("BRAKE PRESS", "P.S.I.", (0, 250, 500, 750, 1000),
                   (-135, -67.5, 0, 67.5, 135), 5),
    "FreeAir": ("FREE AIR", "°C", (-40, -20, 0, 20, 40, 60),
                (-135, -81, -27, 27, 81, 135), 5),
    "CarbAir": ("CARB AIR", "°C", (-40, -20, 0, 20, 40, 60),
                (-135, -81, -27, 27, 81, 135), 5),
    "FlapPos": ("WING FLAPS", "UP / DN", ("UP", "1/4", "1/2", "3/4", "DN"),
                (-135, -67.5, 0, 67.5, 135), 5),
    "RMI": ("", "", (), (), 1),
    "AutopilotDir": ("", "", (), (), 1),
    "AutopilotAtt": ("", "", (), (), 1),
    "AutopilotVac": ("AUTOPILOT VAC", "IN. HG", (0, 2, 4, 6, 8),
                     (-135, -67.5, 0, 67.5, 135), 4),
    "Suction": ("SUCTION", "IN. HG", (0, 2, 4, 6, 8, 10),
                tuple(-135 + 270 * i / 5 for i in range(6)), 4),
    "Hydraulic": ("HYD PRESS", "P.S.I.", (0, 500, 1000, 1500),
                  (-135, -45, 45, 135), 5),
    "PitchTrim": ("ELEV TRIM", "DN / UP", ("DN", "", "0", "", "UP"), (-65, -32.5, 0, 32.5, 65), 2),
    "RollTrim": ("AIL TRIM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "YawTrim": ("RUD TRIM", "L / R", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 2),
    "RadioDial": ("ALT LIMIT", "FEET", (50, 100, 150, 200, 250, 300),
                  tuple(-135 + 270 * i / 5 for i in range(6)), 4),
}

C47_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(-62, 43, (58, 152, 68)), (43, 101, (218, 172, 42)), (101, 144, (202, 46, 36))],
    "Rpm": [(-8, 46, (58, 152, 68)), (46, 73, (218, 172, 42)), (73, 135, (202, 46, 36))],
    "Boost": [(-59, 5, (58, 152, 68)), (5, 49, (218, 172, 42)), (49, 135, (202, 46, 36))],
    "Coolant": [(-27, 72, (58, 152, 68)), (72, 99, (218, 172, 42)), (99, 135, (202, 46, 36))],
    "OilTemp": [(-45, 45, (58, 152, 68)), (45, 79, (218, 172, 42)), (79, 135, (202, 46, 36))],
    "OilPress": [(-135, -54, (202, 46, 36)), (27, 108, (58, 152, 68))],
    "FuelPress": [(-135, -70, (202, 46, 36)), (-16, 48, (58, 152, 68))],
    "FuelQty": [(-135, -96, (202, 46, 36))],
    "BrakePress": [(-18, 63, (58, 152, 68))],
    "Hydraulic": [(-18, 45, (58, 152, 68))],
}

C47_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Limits": ("DOUGLAS C-47A-15-DK · 42-92847", "2x R-1830-92 · VNE 255 MPH · 44 IN HG", 6.20, "dark"),
    "Pedestal": ("PEDESTAL · PROP · THR · MIX", "UP / NEUTRAL / DN · GEAR & FLAPS", 4.40, "dark"),
    "Trim": ("ELEVATOR · AILERON · RUDDER TRIM", "NOSE DN / UP · WING L / R", 4.50, "dark"),
    "GearLamps": ("LANDING GEAR", "L  ·  UNSAFE  ·  R", 4.20, "dark"),
    "JumpSignal": ("PARATROOP JUMP", "RED · AMBER · GREEN", 5.80, "dark"),
    "Overhead": ("MAGNETOS · STARTER · DE-ICE · LIGHTS", "LEFT / RIGHT · ENG · PITOT · NAV · LDG", 9.60, "dark"),
    "FuelHyd": ("FUEL SELECTOR & HYD", "MAIN · AUX · CROSS-FEED · BRAKE", 3.60, "dark"),
    "Radio": ("VHF COMMAND & INTERPHONE", "CALL · VHF · INTER", 4.20, "dark"),
    "Autopilot": ("SPERRY A-3 / C-1 AUTOPILOT", "TURN · SENSITIVITY · MASTER ENGAGE", 4.80, "dark"),
    "Warning": ("FIRE · CRITICAL TEMP · DOOR", "ENG L / ENG R · CARGO DOOR", 4.40, "red"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(C47_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(C47_PLACARDS, len(ATLAS_SLOTS))})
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
            shade = 1.0 - 0.48 * min(1.0, (r - 0.74) / 0.26) ** 2 if r > 0.74 else 1.0 + 0.04 * (1.0 - r / 0.74)
            bezel_dir = max(0.0, -dx * 0.35 - dy * 0.85)
            if r > 0.80:
                shade *= 1.0 - 0.22 * min(1.0, (r - 0.80) / 0.20) * bezel_dir
            r0, g0, b0 = px[xx, yy]
            px[xx, yy] = (
                max(0, min(255, int(r0 * shade))),
                max(0, min(255, int(g0 * shade))),
                max(0, min(255, int(b0 * shade))),
            )


def generate_c47_atlas(path: str) -> None:
    from PIL import Image, ImageDraw

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (22, 24, 22))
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

    luminous_dials = {
        "Airspeed", "Horizon", "Climb", "Altitude", "AltitudeThousands",
        "Direction", "Compass", "TurnBank", "Clock",
        "Rpm", "Boost", "RMI", "AutopilotDir", "AutopilotAtt",
    }

    for idx, (name, spec) in enumerate(C47_DIALS.items()):
        rng = random.Random(idx * 211 + 4747)
        coarse = Image.new("L", (48, 48))
        coarse.putdata([rng.randrange(18, 27) for _ in range(48 * 48)])
        fine = Image.new("L", (160, 160))
        fine.putdata([rng.randrange(0, 6) for _ in range(160 * 160)])
        base_l = coarse.resize((ART_PX, ART_PX), Image.Resampling.BICUBIC)
        fine_l = fine.resize((ART_PX, ART_PX), Image.Resampling.BILINEAR)
        tile = Image.new("RGB", (ART_PX, ART_PX))
        bpx, fpx, tpx = base_l.load(), fine_l.load(), tile.load()
        white_face = name in {"Hydraulic", "BrakePress"}
        for yy in range(ART_PX):
            for xx in range(ART_PX):
                v = bpx[xx, yy] + fpx[xx, yy] - 2
                if white_face:
                    tpx[xx, yy] = (210 - v // 2, 208 - v // 2, 198 - v // 2)
                else:
                    tpx[xx, yy] = (max(12, v), max(13, v + 1), max(12, v))

        draw = ImageDraw.Draw(tile)
        if white_face:
            ink, muted = (22, 24, 22), (72, 74, 70)
        elif name in luminous_dials:
            ink, muted = (234, 238, 198), (170, 174, 146)
        else:
            ink, muted = (226, 226, 210), (162, 164, 150)

        label, unit, marks, angles, divisions = spec
        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(52, 56, 52), width=2)
        for a0, a1, col in C47_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=10)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 190)), fill=ink, width=7)
            if str(mark):
                fsize = 22 if name == "RadioDial" else (28 if len(marks) >= 8 else 32)
                draw.text(dial_pt(angle, 150), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle and divisions > 1:
                    for k in range(1, divisions):
                        sub = angle + (end - angle) * k / divisions
                        is_half = (divisions % 2 == 0 and k == divisions // 2) or (divisions == 5 and k == 2)
                        draw.line(
                            (dial_pt(sub, 223), dial_pt(sub, 198 if is_half else 208)),
                            fill=ink if is_half else muted,
                            width=4 if is_half else 3,
                        )

        if label and name not in {"TurnBank", "Clock"}:
            f_lbl = fonts[22 if len(label) > 11 else (26 if len(label) > 8 else 30)]
            draw.text((c, 190), label, font=f_lbl, fill=ink, anchor="mm")
        if unit and name not in {"TurnBank", "Clock"}:
            draw.text((c, 326), unit, font=fonts[22], fill=muted, anchor="mm")

        if name in {"Horizon", "AutopilotAtt"}:
            draw.pieslice((c - 186, c - 186, c + 186, c + 186), 180, 360, fill=(46, 62, 78))
            draw.pieslice((c - 186, c - 186, c + 186, c + 186), 0, 180, fill=(52, 42, 30))
            draw.line((c - 182, c, c + 182, c), fill=ink, width=6)
            draw.line((c - 86, c + 4, c - 26, c + 4), fill=(228, 178, 52), width=8)
            draw.line((c + 26, c + 4, c + 86, c + 4), fill=(228, 178, 52), width=8)
            draw.ellipse((c - 10, c - 6, c + 10, c + 14), fill=(228, 178, 52))
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -30, 0, 30, 60):
                draw.line((dial_pt(ang, 214), dial_pt(ang, 186)), fill=ink, width=5)
            if name == "AutopilotAtt":
                draw.text((c, 366), "AUTOPILOT ATT", font=fonts[18], fill=ink, anchor="mm")
        elif name in {"Direction", "AutopilotDir"}:
            draw.rounded_rectangle((96, 150, 416, 336), radius=18, fill=(28, 32, 32), outline=muted, width=5)
            for gx_off, glbl in ((-110, "33"), (-55, "N"), (0, "3"), (55, "6"), (110, "E")):
                draw.line((c + gx_off, 198, c + gx_off, 232), fill=ink, width=5)
                draw.text((c + gx_off, 268), glbl, font=fonts[28], fill=ink, anchor="mm")
            draw.line((c, 156, c, 196), fill=(228, 178, 52), width=6)
            if name == "AutopilotDir":
                draw.text((c, 366), "AUTOPILOT DIR", font=fonts[18], fill=ink, anchor="mm")
        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(66, 72, 68), width=2)
            draw.line((dial_pt(0, 134), dial_pt(0, 42)), fill=(238, 228, 176), width=6)
        elif name == "RMI":
            draw.ellipse((c - 170, c - 170, c + 170, c + 170), outline=(66, 72, 68), width=3)
            for ang, glbl in ((0, "N"), (90, "E"), (180, "S"), (270, "W")):
                draw.text(dial_pt(ang, 146), glbl, font=fonts[30], fill=ink, anchor="mm")
            draw.line((dial_pt(212, 34), dial_pt(32, 138)), fill=(232, 190, 64), width=7)
            draw.text((c, 366), "R.M.I.", font=fonts[18], fill=muted, anchor="mm")
        elif name == "TurnBank":
            for tx in (c - 72, c, c + 72):
                draw.rectangle((tx - 7, 68, tx + 7, 102), fill=ink)
            draw.text((c - 116, 122), "L", font=fonts[30], fill=ink, anchor="mm")
            draw.text((c + 116, 122), "R", font=fonts[30], fill=ink, anchor="mm")
            draw.text((c, 180), "TURN & BANK", font=fonts[24], fill=ink, anchor="mm")
            draw.arc((108, 228, 404, 354), 36, 144, fill=(148, 154, 140), width=24)
            draw.line((c, c + 18, c, 94), fill=ink, width=10)
        elif name == "Altitude":
            draw.rounded_rectangle((c + 54, c - 26, c + 146, c + 26), radius=8,
                                   fill=(28, 32, 30), outline=muted, width=3)
            draw.text((c + 100, c), "29.92", font=fonts[20], fill=ink, anchor="mm")
        elif name == "Clock":
            for ang_c, rad_c, wid_c in ((306.0, 124, 10), (42.0, 174, 7)):
                draw.line((*dial_pt(ang_c + 180, 26), *dial_pt(ang_c, rad_c)), fill=ink, width=wid_c)
        elif name in {"OilPress", "FuelPress", "BrakePress", "FreeAir", "CarbAir", "Suction", "Hydraulic", "AutopilotVac", "RadioDial"}:
            ang_park = {"OilPress": 56.0, "FuelPress": 22.0, "BrakePress": 42.0, "FreeAir": -12.0,
                        "CarbAir": 8.0, "Suction": -24.0, "Hydraulic": 30.0, "AutopilotVac": -18.0, "RadioDial": 15.0}[name]
            x0, y0 = dial_pt(ang_park + 180, 32)
            x1, y1 = dial_pt(ang_park, 198)
            draw.line((x0, y0, x1, y1), fill=ink, width=8)
            draw.ellipse((c - 16, c - 16, c + 16, c + 16), fill=(36, 38, 36), outline=ink, width=3)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(ATLAS_SLOTS[name], tile)

    for name, (l1, l2, aspect, style) in C47_PLACARDS.items():
        tile = Image.new("RGB", (ART_PX, ART_PX), (22, 24, 22))
        draw = ImageDraw.Draw(tile)
        band_h = max(32, min(ART_PX - 8, int(round(ART_PX / aspect))))
        y0 = (ART_PX - band_h) // 2
        y1 = y0 + band_h
        if style == "red":
            bg, fg, bd = (86, 20, 18), (242, 228, 206), (176, 132, 92)
        else:
            bg, fg, bd = (24, 26, 24), (224, 222, 204), (118, 122, 114)
        draw.rectangle((4, y0, ART_PX - 4, y1), fill=bg, outline=bd, width=max(2, band_h // 24))
        f1 = _load_pil_font(max(12, min(32, int(band_h * 0.28))))
        f2 = _load_pil_font(max(10, min(26, int(band_h * 0.22))))
        draw.text((c, y0 + band_h * 0.34), l1, font=f1, fill=fg, anchor="mm")
        draw.text((c, y0 + band_h * 0.72), l2, font=f2, fill=fg, anchor="mm")
        paste_tile(ATLAS_SLOTS[name], tile)

    atlas.save(path)


def generate_surface_maps(tmp_dir: Path, n: int = 512) -> dict[str, tuple[str, str, str]]:
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(19440606)

    def _tile_noise(grid: int) -> np.ndarray:
        arr = (rng.normal(0.0, 1.0, (grid, grid)) + 3.0) / 6.0
        img = Image.fromarray(np.clip(arr * 255.0, 0, 255).astype(np.uint8), "L")
        return np.asarray(img.resize((n, n), Image.Resampling.BICUBIC), dtype=np.float32) / 255.0 - 0.5

    def _nrm(h: np.ndarray, strength: float) -> np.ndarray:
        dx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * strength
        dy = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) * strength
        nz = np.ones_like(h)
        inv = 1.0 / np.sqrt(dx * dx + dy * dy + nz * nz)
        # OpenGL: green points up, array rows run down
        return np.clip(np.stack([-dx * inv * 0.5 + 0.5, dy * inv * 0.5 + 0.5, nz * inv * 0.5 + 0.5], axis=-1) * 255.0, 0, 255).astype(np.uint8)

    yy, _ = np.mgrid[0:n, 0:n]
    specs = {}

    cr = 0.56 * _tile_noise(168) + 0.32 * _tile_noise(96) + 0.12 * _tile_noise(32)
    specs["crinkle"] = (
        np.clip(np.stack([32 + cr * 18, 34 + cr * 18, 33 + cr * 18], axis=-1), 16, 56).astype(np.uint8),
        _nrm(cr, 3.2),
        np.clip(np.stack([np.full((n, n), 255), 180 + cr * 28, np.full((n, n), 14)], axis=-1), 0, 255).astype(np.uint8),
    )

    ig = 0.45 * _tile_noise(64) + 0.35 * _tile_noise(24) + 0.20 * _tile_noise(12)
    specs["green"] = (
        np.clip(np.stack([54 + ig * 16, 72 + ig * 18, 44 + ig * 14], axis=-1), 32, 96).astype(np.uint8),
        _nrm(ig, 1.15),
        np.clip(np.stack([np.full((n, n), 255), 168 + ig * 24, np.full((n, n), 24)], axis=-1), 0, 255).astype(np.uint8),
    )

    ddg = 0.35 * _tile_noise(96) + 0.40 * _tile_noise(28) + 0.25 * _tile_noise(12)
    specs["frame"] = (
        np.clip(np.stack([42 + ddg * 14, 58 + ddg * 16, 36 + ddg * 12], axis=-1), 24, 78).astype(np.uint8),
        _nrm(ddg, 1.10),
        np.clip(np.stack([np.full((n, n), 255), 148 + ddg * 22, np.full((n, n), 38)], axis=-1), 0, 255).astype(np.uint8),
    )

    # Weathered dark olive-slate aluminum floorboard (replaces overly bright chartreuse zinc chromate!)
    fl = 0.50 * _tile_noise(72) + 0.35 * _tile_noise(24) + 0.15 * _tile_noise(10)
    specs["floor"] = (
        np.clip(np.stack([42 + fl * 16, 50 + fl * 18, 40 + fl * 14], axis=-1), 22, 74).astype(np.uint8),
        _nrm(fl, 1.4),
        np.clip(np.stack([np.full((n, n), 255), 178 + fl * 26, np.full((n, n), 44)], axis=-1), 0, 255).astype(np.uint8),
    )

    al = 0.55 * _tile_noise(128) + 0.45 * _tile_noise(32)
    specs["alloy"] = (
        np.clip(np.stack([148 + al * 22, 152 + al * 22, 149 + al * 22], axis=-1), 108, 186).astype(np.uint8),
        _nrm(al, 1.3),
        np.clip(np.stack([np.full((n, n), 255), 96 + al * 24, np.full((n, n), 205)], axis=-1), 0, 255).astype(np.uint8),
    )

    lt = 0.55 * _tile_noise(128) + 0.30 * _tile_noise(48) + 0.15 * _tile_noise(16)
    specs["leather"] = (
        np.clip(np.stack([44 + lt * 16, 32 + lt * 12, 24 + lt * 10], axis=-1), 22, 68).astype(np.uint8),
        _nrm(lt, 2.4),
        np.clip(np.stack([np.full((n, n), 255), 184 + lt * 26, np.full((n, n), 6)], axis=-1), 0, 255).astype(np.uint8),
    )

    rb = 0.40 * np.sin(yy * (math.tau * 24.0 / n)).astype(np.float32) + 0.40 * _tile_noise(128)
    specs["rubber"] = (
        np.clip(np.stack([26 + rb * 9, 28 + rb * 9, 27 + rb * 9], axis=-1), 14, 42).astype(np.uint8),
        _nrm(rb, 2.2),
        np.clip(np.stack([np.full((n, n), 255), 214 - rb * 18, np.full((n, n), 6)], axis=-1), 0, 255).astype(np.uint8),
    )

    out = {}
    for key, (alb, nrm, orm) in specs.items():
        pa, pn, po = str(tmp_dir / f"{key}_alb.png"), str(tmp_dir / f"{key}_nrm.png"), str(tmp_dir / f"{key}_orm.png")
        Image.fromarray(alb, "RGB").save(pa)
        Image.fromarray(nrm, "RGB").save(pn)
        Image.fromarray(orm, "RGB").save(po)
        out[key] = (pa, pn, po)
    return out


# ---------------------------------------------------------------------------
# Exterior Geometry Extraction (Planar V-Pane Windscreens + Side Windows)
# ---------------------------------------------------------------------------


def _inset_pt(p: tuple[float, float, float], amount: float = 0.0045) -> tuple[float, float, float]:
    v = Vector(p)
    ctr = Vector((0.0, v.y, 0.78))
    rad = v - ctr
    if rad.length > 0.02:
        v = ctr + rad * ((rad.length - amount) / rad.length)
    return tuple(v)


def extract_exterior_geometry(exterior_path: Path) -> dict:
    reset_scene()
    result = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in result:
        raise RuntimeError(f"Could not import {exterior_path}: {result}")

    skin_obj = bpy.data.objects.get("ExteriorSkin")
    glass_obj = bpy.data.objects.get("ExteriorGlass")
    frame_obj = bpy.data.objects.get("ExteriorFrame")
    if skin_obj is None or glass_obj is None:
        raise RuntimeError(f"{exterior_path} is missing ExteriorSkin or ExteriorGlass")

    def bvh_for(objs: list[bpy.types.Object | None]) -> BVHTree:
        verts: list[Vector] = []
        tris: list[tuple[int, int, int]] = []
        off = 0
        for obj in objs:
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

    gm = glass_obj.matrix_world
    g_raw = [tuple(gm @ v.co) for v in glass_obj.data.vertices]
    g_inset = [_inset_pt(p, 0.0045) for p in g_raw]
    g_faces = [tuple(p.vertices) for p in glass_obj.data.polygons]

    # Locate key windscreen & side-window corner vertices (both exterior & -4.5 mm inset)
    def _nearest_g(tx: float, ty: float, tz: float):
        tgt = Vector((tx, ty, tz))
        best_i = min(range(len(g_raw)), key=lambda i: (Vector(g_raw[i]) - tgt).length_squared)
        return g_inset[best_i], g_raw[best_i]

    def _solve_coplanar_y(p0, p1, p2, x_val: float, z_val: float) -> float:
        n = (Vector(p1) - Vector(p0)).cross(Vector(p2) - Vector(p0))
        return (Vector(p0).dot(n) - n.x * x_val - n.z * z_val) / n.y

    p_cf_r = (0.000, 5.560, 1.050)
    p_ct_r = (0.000, 5.200, 1.455)
    p_af_r = (0.610, 5.360, 1.005)
    at_y = _solve_coplanar_y(p_cf_r, p_ct_r, p_af_r, 0.530, 1.410)
    p_at_r = (0.530, at_y, 1.410)
    p_qf_r = (0.760, 4.960, 0.955)
    qt_y = _solve_coplanar_y(p_af_r, p_at_r, p_qf_r, 0.610, 1.385)

    kp = {
        "cf": _nearest_g(0.000, 5.560, 1.050),
        "ct": _nearest_g(0.000, 5.200, 1.455),
        "af_l": _nearest_g(-0.610, 5.360, 1.005),
        "af_r": _nearest_g(0.610, 5.360, 1.005),
        "at_l": _nearest_g(-0.530, at_y, 1.410),
        "at_r": _nearest_g(0.530, at_y, 1.410),
        "qf_l": _nearest_g(-0.760, 4.960, 0.955),
        "qf_r": _nearest_g(0.760, 4.960, 0.955),
        "qt_l": _nearest_g(-0.610, qt_y, 1.385),
        "qt_r": _nearest_g(0.610, qt_y, 1.385),
        "mf_l": _nearest_g(-0.840, 4.460, 0.955),
        "mf_r": _nearest_g(0.840, 4.460, 0.955),
        "mt_l": _nearest_g(-0.625, 4.460, 1.390),
        "mt_r": _nearest_g(0.625, 4.460, 1.390),
        "rf_l": _nearest_g(-0.900, 4.040, 0.955),
        "rf_r": _nearest_g(0.900, 4.040, 0.955),
        "rt_l": _nearest_g(-0.645, 4.040, 1.395),
        "rt_r": _nearest_g(0.645, 4.040, 1.395),
    }
    assert len({v[1] for v in kp.values()}) == len(kp), "kp corner aliasing detected"

    return {
        "air_bvh": bvh_for([skin_obj]),
        "glass_bvh": bvh_for([glass_obj]),
        "hull_bvh": bvh_for([skin_obj, glass_obj]),
        "full_bvh": bvh_for([skin_obj, glass_obj, frame_obj]),
        "glass_verts": g_inset,
        "glass_faces": g_faces,
        "kp_in": {k: v[0] for k, v in kp.items()},
        "kp_ext": {k: v[1] for k, v in kp.items()},
    }


def hull_outer_x(y: float, z: float, hull_bvh: BVHTree) -> float:
    y_q = max(3.96, min(5.62, y))
    hit2, _, _, _ = hull_bvh.ray_cast(Vector((1.25, y_q, z)), Vector((-1.0, 0.0, 0.0)), 1.22)
    if hit2 is not None and 0.04 < abs(hit2.x) < 1.15:
        return abs(hit2.x)
    hit, _, _, _ = hull_bvh.ray_cast(Vector((0.02, y_q, z)), Vector((1.0, 0.0, 0.0)), 1.22)
    if hit is not None and 0.04 < abs(hit.x) < 1.15:
        return abs(hit.x)
    return 0.72


def hull_top_z(x: float, y: float, hull_bvh: BVHTree) -> float:
    y_q = max(3.96, min(5.62, y))
    hit, _, _, _ = hull_bvh.ray_cast(Vector((x, y_q, 2.20)), Vector((0.0, 0.0, -1.0)), 2.00)
    if hit is not None and hit.z > 0.50:
        return float(hit.z)
    return 1.45


def sill_xz_at(y: float, kp_ext: dict[str, tuple[float, float, float]]) -> tuple[float, float]:
    pts = [
        (kp_ext["cf"][1], 0.0, kp_ext["cf"][2]),
        (kp_ext["af_r"][1], kp_ext["af_r"][0], kp_ext["af_r"][2]),
        (kp_ext["qf_r"][1], kp_ext["qf_r"][0], kp_ext["qf_r"][2]),
        (kp_ext["mf_r"][1], kp_ext["mf_r"][0], kp_ext["mf_r"][2]),
        (kp_ext["rf_r"][1], kp_ext["rf_r"][0], kp_ext["rf_r"][2]),
    ]
    if y >= pts[0][0]:
        return pts[0][1], pts[0][2]
    if y <= pts[-1][0]:
        return pts[-1][1], pts[-1][2]
    for (y0, x0, z0), (y1, x1, z1) in zip(pts, pts[1:]):
        if y0 >= y >= y1:
            t = (y0 - y) / max(1e-6, y0 - y1)
            return x0 * (1.0 - t) + x1 * t, z0 * (1.0 - t) + z1 * t
    return 0.79, 0.955


def _clamp_inside_hull(x: float, y: float, z: float, hull_bvh: BVHTree, margin: float = 0.024) -> tuple[float, float, float]:
    sx = 1.0 if x >= 0 else -1.0
    ox = hull_outer_x(y, z, hull_bvh)
    if abs(x) > ox - margin:
        x = sx * max(0.0, ox - margin)
    return (x, y, z)


# ---------------------------------------------------------------------------
# C-47A Skytrain Builder Context
# ---------------------------------------------------------------------------


class SkytrainShowcaseCockpit:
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
        green_alb, green_nrm, green_orm = surface_maps["green"]
        frame_alb, frame_nrm, frame_orm = surface_maps["frame"]
        floor_alb, floor_nrm, floor_orm = surface_maps["floor"]
        alloy_alb, alloy_nrm, alloy_orm = surface_maps["alloy"]
        leather_alb, leather_nrm, leather_orm = surface_maps["leather"]
        rub_alb, rub_nrm, rub_orm = surface_maps["rubber"]

        self.mat = {
            "panel": image_material("C47PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm),
            "blind": image_material("C47BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm),
            "subpanel": image_material("C47SubpanelEnamel", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm),
            "paint": image_material("C47InteriorGreenTub", green_alb, green_nrm, uv_scale=2.4, orm_path=green_orm),
            "frame": image_material("C47DullGreenFrame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm),
            "flange": material("C47FrameFlange", (.038, .052, .032), .48, .22),
            "floor": image_material("C47OliveSlateFloor", floor_alb, floor_nrm, uv_scale=2.8, orm_path=floor_orm),
            "alloy": image_material("C47BrushedAlloy", alloy_alb, alloy_nrm, uv_scale=4.0, orm_path=alloy_orm),
            "steel": material("C47GunmetalSteel", (.20, .21, .20), .38, .78),
            "fastener": material("C47Fasteners", (.30, .31, .29), .38, .72),
            "black": material("C47Bakelite", (.020, .019, .018), .38, .03),
            "doorway": material("C47DoorwayDark", (.012, .014, .012), .85, .02),
            "curtain": material("C47OliveCurtain", (.105, .118, .068), .88, .02),
            "quilt": material("C47QuiltInsulation", (.040, .064, .040), .86, .02),
            "duct_canvas": material("C47CanvasDuct", (.072, .082, .052), .88, .02),
            "brass": material("C47Brass", (.42, .27, .082), .36, .80),
            "copper": material("C47Copper", (.42, .19, .088), .40, .78),
            "oxide": material("C47OxidePrimer", (.155, .068, .044), .54, .20),
            "red": material("C47Red", (.46, .038, .024), .40, .05),
            "amber": material("C47AmberLamp", (.72, .40, .035), .30, .04),
            "yellow": material("C47Yellow", (.52, .38, .05), .48, .02),
            "green": material("C47GreenLamp", (.065, .230, .085), .30, .04),
            "blue": material("C47PropBlue", (.048, .145, .320), .40, .08),
            "oxygen_blue": material("C47OxygenBlue", (.048, .095, .148), .44, .18),
            "leather": image_material("C47Leather", leather_alb, leather_nrm, uv_scale=4.5, orm_path=leather_orm),
            "webbing": material("C47Webbing", (.22, .23, .13), .88, .0, double_sided=True),
            "rubber": image_material("C47Rubber", rub_alb, rub_nrm, uv_scale=5.5, orm_path=rub_orm),
            "ink": material("C47Needle", (.86, .84, .64), .48, .04),
            "armour_edge": material("C47ArmourEdge", (.08, .26, .18), .14, .0, alpha=.52, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("C47DialAtlas", atlas_path, roughness=.64, metallic=.04),
        }
        for key, mat in self.mat.items():
            if key in {"glass", "armour_edge", "dial"}:
                continue
            self._wire_vertex_ao(mat)

    @staticmethod
    def _wire_vertex_ao(mat: bpy.types.Material) -> None:
        if not mat.use_nodes:
            return
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        bsdf = nodes.get("Principled BSDF")
        if bsdf is None:
            return
        vcol = nodes.new("ShaderNodeVertexColor")
        vcol.layer_name = "Color"
        mix = nodes.new("ShaderNodeMix")
        mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        base_in = bsdf.inputs["Base Color"]
        if base_in.is_linked:
            src = base_in.links[0].from_socket
            links.remove(base_in.links[0])
            links.new(src, mix.inputs["A"])
        else:
            mix.inputs["A"].default_value = tuple(base_in.default_value)
        links.new(vcol.outputs["Color"], mix.inputs["B"])
        links.new(mix.outputs["Result"], base_in)

    def mesh(self, name: str, verts, faces, mat_key: str, smooth: bool = False, split_deg: float = 36.0):
        return mesh_object(name, verts, faces, self.group, self.mat[mat_key], smooth=smooth, split_angle_deg=split_deg)

    def card(self, name: str, verts, faces, mat_key: str, facing: str = "eye", kind: str | None = None):
        obj = create_card(self.group, name, verts, faces, self.mat[mat_key])
        if kind is None:
            kind = ("needle" if name.startswith("Needle") else "rotor" if name == "DirectionCard" else "card")
        self.cards.add(obj, facing, kind)
        return obj

    def placard_uv_map(self, slot_key: str):
        return placard_uv_corners(C47_PLACARDS[slot_key][2])

    def bevel(self, obj: bpy.types.Object, width: float):
        if width > 0:
            mod = obj.modifiers.new("Bevel", "BEVEL")
            mod.width, mod.segments, mod.limit_method = width, 2, "ANGLE"
            mod.angle_limit = math.radians(35)
        return obj

    def box(self, name: str, xyz, size, mat_key: str, edge: float = .003, rotation=(0, 0, 0), smooth: bool = False):
        obj = self.bevel(box(name, xyz, size, self.group, self.mat[mat_key], rotation=rotation), edge)
        if smooth:
            for p in obj.data.polygons:
                p.use_smooth = True
        return obj

    def rod(self, name: str, a, b, r: float, mat_key: str, n: int = 12):
        return cylinder_between(name, a, b, r, self.group, self.mat[mat_key], vertices=n)

    def tube(self, name: str, points, r: float, mat_key: str, res: int = 4):
        return tube_from_points(name, points, r, self.group, self.mat[mat_key], resolution=res)

    def disk(self, name: str, xyz, r: float, depth: float, mat_key: str, n: int = 24, axis=(0, 1, 0)):
        return cylinder(name, xyz, r, depth, self.group, self.mat[mat_key], axis=axis, vertices=n)

    def plate(self, name: str, xz, y: float, depth: float, mat_key: str, edge: float = .0025):
        n = len(xz)
        faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
        faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
        return self.bevel(self.mesh(name, [(x, y + off, z) for off in (0, depth) for x, z in xz], faces, mat_key), edge)

    def swept_section(self, name: str, path, profile, up_fn, mat_key: str, split_deg: float = 32.0,
                      flange_mat: str | None = None, flange_edges=()):
        n_pts, n_prof = len(path), len(profile)
        verts = []
        for idx, pt in enumerate(path):
            p = Vector(pt)
            tang = ((Vector(path[1]) - p) if idx == 0 else (p - Vector(path[-2])) if idx == n_pts - 1
                    else (Vector(path[idx + 1]) - Vector(path[idx - 1]))).normalized()
            inward = Vector(up_fn(p))
            inward = (inward - tang * inward.dot(tang)).normalized()
            side = tang.cross(inward).normalized()
            verts.extend(tuple(p + side * u + inward * v) for u, v in profile)
        faces = [
            (i * n_prof + k, i * n_prof + (k + 1) % n_prof, (i + 1) * n_prof + (k + 1) % n_prof, (i + 1) * n_prof + k)
            for i in range(n_pts - 1) for k in range(n_prof)
        ] + [tuple(range(n_prof - 1, -1, -1)), tuple((n_pts - 1) * n_prof + k for k in range(n_prof))]
        obj = self.mesh(name, verts, faces, mat_key, smooth=True, split_deg=split_deg)
        if flange_mat and flange_edges:
            obj.data.materials.append(self.mat[flange_mat])
            fset, n_strip = set(flange_edges), (n_pts - 1) * n_prof
            for idx, poly in enumerate(obj.data.polygons):
                if idx < n_strip and (idx % n_prof) in fset:
                    poly.material_index = 1
        return obj

    def screw(self, p, r: float = .0030, axis=(0, -1, 0), mat_key: str = "fastener"):
        self.disk("Screw head", p, r, .0020, mat_key, 10, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.825, .38, .32))).normalized()
        center = Vector(p) + n * .0011
        self.rod("Recessed slot", center - along * r * .55, center + along * r * .55, .00040, "black", 4)

    def rivet(self, name: str, p, normal, radius: float = .0022, mat_key: str = "fastener"):
        axis = Vector(normal).normalized()
        u = axis.cross(Vector((0, 1, 0)) if abs(axis.y) < .9 else Vector((1, 0, 0))).normalized()
        v = axis.cross(u)
        rings = [(1.0, 0.0), (.78, .35), (.32, .52)]
        n = 8
        verts = [Vector(p) + radius * (h * axis + rr * (math.cos(a) * u + math.sin(a) * v))
                 for rr, h in rings for a in (math.tau * i / n for i in range(n))]
        faces = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
                 for i in range(len(rings) - 1) for j in range(n)] + [tuple((len(rings) - 1) * n + i for i in range(n))]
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
        return [(r * math.cos(math.tau * i / segments), y, r * math.sin(math.tau * i / segments)) for i in range(segments)]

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

    def placard_front(self, key: str, x: float, y: float, z: float, w: float, h: float, tilt_deg: float = 0.0, name: str | None = None):
        self.box(f"{name or key} backing", (x, y + .0024, z), (w + .004, .0035, h + .004), "steel", .0008,
                 rotation=(math.radians(tilt_deg), 0, 0))
        ct, st = math.cos(math.radians(tilt_deg)), math.sin(math.radians(tilt_deg))
        hw, hh = w * 0.5, h * 0.5
        pts = [(x - hw, y + hh * st, z - hh * ct), (x + hw, y + hh * st, z - hh * ct),
               (x + hw, y - hh * st, z + hh * ct), (x - hw, y - hh * st, z + hh * ct)]
        return self.badge(name or key, pts, key=key)

    def placard_side(self, key: str, x: float, y: float, z: float, w_y: float, h_z: float, normal_x: float, name: str | None = None):
        self.box(f"{name or key} backing", (x - normal_x * .0022, y, z), (.0035, w_y + .004, h_z + .004), "steel", .0008)
        hy, hz = w_y * 0.5, h_z * 0.5
        if normal_x > 0:
            pts = [(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
        else:
            pts = [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)]
        return self.badge(name or key, pts, key=key)

    def placard_console(self, key: str, x: float, y: float, z: float, len_y: float, depth_x: float, side: int, name: str | None = None):
        self.box(f"{name or key} backing", (x, y, z - .0022), (depth_x + .004, len_y + .004, .0035), "steel", .0008)
        hy, hx = len_y * 0.5, depth_x * 0.5
        if side < 0:
            pts = [(x + hx, y - hy, z), (x + hx, y + hy, z), (x - hx, y + hy, z), (x - hx, y - hy, z)]
        elif side > 0:
            pts = [(x - hx, y + hy, z), (x - hx, y - hy, z), (x + hx, y - hy, z), (x + hx, y + hy, z)]
        else:
            pts = [(x - hx, y - hy, z), (x + hx, y - hy, z), (x + hx, y + hy, z), (x - hx, y + hy, z)]
        return self.badge(name or key, pts, key=key)

    def pane(self, name: str, corners):
        obj = self.card(name, corners, [(0, 1, 2, 3)], "glass", facing="any", kind="pane")
        uv = obj.data.uv_layers.new().data
        for i, pt in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            uv[i].uv = pt
        self.live.append(obj)
        return obj

    def face(self, name: str, xyz, r: float, tile: str | None = None):
        verts = self.circle(r)
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "subpanel")
        obj.location = xyz
        uv = obj.data.uv_layers.new().data
        for poly in obj.data.polygons:
            for li in poly.loop_indices:
                vx, _, vz = obj.data.vertices[obj.data.loops[li].vertex_index].co
                u, v = .5 + .5 * vx / r, .5 + .5 * vz / r
                uv[li].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def needle(self, name: str, xyz, r: float, width: float = .0014):
        outline = [(-width, -.22 * r), (width, -.22 * r), (width, .54 * r), (0, .93 * r), (-width, .54 * r)]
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
            sy, cr = math.copysign(abs(sp) ** 0.72, sp), abs(cp) ** 0.72
            for j in range(n_u):
                th = math.tau * j / n_u
                verts.append((cx + rx * cr * math.cos(th), cy + ry * sy, cz + rz * cr * math.sin(th)))
        faces = [(i * n_u + j, i * n_u + (j + 1) % n_u, (i + 1) * n_u + (j + 1) % n_u, (i + 1) * n_u + j)
                 for i in range(n_v - 1) for j in range(n_u)]
        return self.mesh(name, verts, faces, mat_key, smooth=True)

    def instrument(self, name: str, x: float, y: float, z: float, r: float, action: str | None = None,
                   tile: str | None = None, flange_mat: str = "frame"):
        tile_key = tile or name
        self.box(f"{name} flange", (x, y + .007, z), (r * 2.08, .010, r * 2.08), flange_mat, min(.005, r * .16))
        profile = [(1.10, .004), (1.10, -.005), (1.06, -.009), (1.02, -.0125), (0.98, -.0135), (.91, -.009), (.87, -.003)]
        n = 28
        verts = [(x + vx, yy, z + vz) for rr, off in profile for vx, yy, vz in self.circle(rr * r, y + off, n)]
        obj = self.mesh(
            f"{name} bezel", verts,
            [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
             for i in range(len(profile) - 1) for j in range(n)],
            "black", True,
        )
        obj.data.materials.append(self.mat["steel"])
        for poly in list(obj.data.polygons)[2 * n:3 * n]:
            poly.material_index = 1
        self.face(f"{name} dial", (x, y - .004, z), .94 * r, tile_key)
        self.covers.append(self.face(f"{name} glass", (x, y - .015, z), .89 * r))
        for dx in (-.79, .79):
            for dz in (-.78, .78):
                self.screw((x + dx * r, y - .004, z + dz * r), .0018)
        if action == "horizon":
            self.live.append(self.face("HorizonBall", (x, y - .008, z), .79 * r))
        elif action == "card":
            self.live.append(self.face("DirectionCard", (x, y - .008, z), .78 * r, "Compass"))
            self.box("Lubber index", (x, y - .012, z + r * .68), (.0022, .003, .009), "ink", .0004)
        elif action == "dual":
            self.needle(f"Needle{name}Left", (x, y - .0095, z), .88 * r, .0013)
            self.needle(f"Needle{name}Right", (x, y - .0115, z), .80 * r, .0012)
            self.disk("Pointer boss", (x, y - .013, z), .0034, .0022, "black", 14)
        elif action:
            self.needle("Needle" + name, (x, y - .010, z), .88 * r)
            self.disk("Pointer boss", (x, y - .012, z), .0034, .0022, "black", 14)

    def instrument_side_x(self, name: str, x: float, y: float, z: float, r: float, tile: str, normal_x: float):
        """Dial bezel + card facing -X (or +X) on a sidewall mount."""
        hy = r
        self.box(f"{name} bezel", (x - normal_x * .004, y, z), (.014, r * 2.08, r * 2.08), "black", .004)
        if normal_x < 0:
            pts = [(x - .012, y + hy * .92, z - hy * .92), (x - .012, y - hy * .92, z - hy * .92),
                   (x - .012, y - hy * .92, z + hy * .92), (x - .012, y + hy * .92, z + hy * .92)]
        else:
            pts = [(x + .012, y - hy * .92, z - hy * .92), (x + .012, y + hy * .92, z - hy * .92),
                   (x + .012, y + hy * .92, z + hy * .92), (x + .012, y - hy * .92, z + hy * .92)]
        obj = self.card(f"{name} dial", pts, [(0, 1, 2, 3)], "dial")
        set_card_uvs(obj, lambda vi: self.uv(tile, ((0, 0), (1, 0), (1, 1), (0, 1))[vi][0], ((0, 0), (1, 0), (1, 1), (0, 1))[vi][1]))
        self.atlas_objects.add(obj)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "C47DialAtlas"), -1)
        mw = obj.matrix_world
        for poly in mesh.polygons:
            if poly.material_index == dial_idx:
                continue
            n = poly.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for li in poly.loop_indices:
                v = mw @ mesh.vertices[mesh.loops[li].vertex_index].co
                uv_data[li].uv = (v.x, v.y) if (az >= ax and az >= ay) else (v.y, v.z) if ax >= ay else (v.x, v.z)

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "C47DialAtlas") -> None:
        data = obj.data
        uv2 = data.uv_layers.get("ContactAO")
        if uv2 is None:
            return
        dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == atlas_mat_name), -1)
        col_attr = data.color_attributes.get("Color") or data.color_attributes.new(name="Color", type="BYTE_COLOR", domain="CORNER")
        uv2_data = uv2.data
        rgba = [1.0] * (len(data.loops) * 4)
        for poly in data.polygons:
            is_dial = poly.material_index == dial_idx
            for li in poly.loop_indices:
                ao = 1.0 if is_dial else max(0.46, min(1.0, uv2_data[li].uv[0] * 1.06))
                base = li * 4
                rgba[base], rgba[base + 1], rgba[base + 2], rgba[base + 3] = ao, ao, ao, 1.0
        col_attr.data.foreach_set("color", rgba)

    def audit_cards(self) -> None:
        stray = unregistered_atlas_objects(self.group, self.cards, [self.mat["dial"]])
        if stray:
            raise RuntimeError("atlas cards built outside card(): " + ", ".join(o.name for o in stray))
        audit_cards(self.cards, pilot_eye_blender(CARD_AUDIT_ID), CARD_AUDIT_ID)

    def verify_against_exterior(self, ext: dict) -> None:
        hull_bvh = ext["hull_bvh"]
        refl = bpy.data.objects.get("ReflectorPane")
        if refl is not None:
            pts = [refl.matrix_world @ v.co for v in refl.data.vertices]
            ctr = sum(pts, Vector((0, 0, 0))) / len(pts)
            print(f"ReflectorPane eye-line ref offset: lateral={abs(ctr.x - PILOT_EYE[0]) * 1000:.2f} mm, vertical={abs(ctr.z - PILOT_EYE[2]) * 1000:.2f} mm")

        penetrations, max_pen_mm, worst_name = 0, 0.0, ""
        by_obj: dict[str, tuple[int, float, str]] = {}
        for obj in self.group.objects:
            if obj.type != "MESH":
                continue
            nm = obj.name
            if nm.startswith(("Inner ", "CabinShadow", "HoodPane", "ArmourPane", "QuarterPanes", "ArmourEdge", "ReflectorPane")):
                continue
            is_roof = nm.startswith(("Flight deck roof headliner", "Ceiling "))
            mw = obj.matrix_world
            for v in obj.data.vertices:
                p = mw @ v.co
                ox = hull_outer_x(p.y, p.z, hull_bvh)
                tz = hull_top_z(p.x, p.y, hull_bvh)
                pen_mm = 0.0
                if not is_roof and abs(p.x) > ox + 0.001:
                    pen_mm = max(pen_mm, (abs(p.x) - ox) * 1000.0)
                if p.z > tz + 0.001:
                    pen_mm = max(pen_mm, (p.z - tz) * 1000.0)
                if pen_mm > 0.0:
                    penetrations += 1
                    prev = by_obj.get(nm, (0, 0.0, ""))
                    info = f"({p.x:+.3f},{p.y:+.3f},{p.z:+.3f}) ox={ox:.3f} tz={tz:.3f}"
                    by_obj[nm] = (prev[0] + 1, max(prev[1], pen_mm), info if pen_mm >= prev[1] else prev[2])
                    if pen_mm > max_pen_mm:
                        max_pen_mm, worst_name = pen_mm, f"{nm} @ {info}"
        if by_obj:
            for onm, (cnt, pmm, info) in sorted(by_obj.items(), key=lambda kv: -kv[1][1]):
                print(f"  PENETRATION {onm}: {cnt} verts, max={pmm:.2f} mm @ {info}")
        print(f"Exterior skin penetration audit: {penetrations} vertices (max={max_pen_mm:.2f} mm {worst_name})")
        if penetrations > 0:
            raise RuntimeError(f"Exterior skin penetration detected: {penetrations} verts, worst: {worst_name}")

    def export(self, output: Path, ext: dict) -> None:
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

        self.verify_against_exterior(ext)

        animated_nodes: dict[str, bpy.types.Object] = {}
        animated_pivots: dict[str, Vector] = {}
        animated_parts: set[bpy.types.Object] = set()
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
            animated_parts.add(joined)

        static_objs = [
            o for o in self.group.objects
            if o.type == "MESH" and o not in self.live and o not in animated_parts
        ]
        structure = join_cockpit_meshes("CockpitStructure", static_objs, self.group)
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
        print(f"C-47A Skytrain cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Flight-Deck Tub, Bulkheads, Stepped Planar Glazing, Roof & Defroster Duct
# ---------------------------------------------------------------------------


def build_cabin(c: SkytrainShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    kp_ext = ext["kp_ext"]

    # 1. Watertight ANA 611 flight-deck tub (Y = 4.045 .. 5.390)
    ys = [AFT_BULKHEAD_Y + i * (FWD_FIREWALL_Y - AFT_BULKHEAD_Y) / 22 for i in range(23)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        _, sill_z = sill_xz_at(y, kp_ext)
        z_hi = sill_z + 0.020
        z_levels = [FLOOR_Z - 0.022, FLOOR_Z + 0.070, 0.640, 0.760, min(0.865, z_hi - 0.035), z_hi]
        pts = [(0.0, y, FLOOR_Z - 0.026)]
        for idx_z, z in enumerate(z_levels):
            inset = 0.016 if idx_z == len(z_levels) - 1 else 0.024
            ox = hull_outer_x(y, min(sill_z - 0.004, z), hull_bvh)
            px, py, pz = _clamp_inside_hull(max(0.36, ox - inset), y, z, hull_bvh, margin=inset)
            tz = hull_top_z(px, py, hull_bvh)
            if pz > tz - 0.014:
                pz = tz - 0.014
                px, py, pz = _clamp_inside_hull(px, py, pz, hull_bvh, margin=inset)
            pts.append((px, py, pz))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        rings.append([(-x, yy, z) for x, yy, z in reversed(sb[1:])] + sb)
    c.skin("Flight deck cockpit tub shell", rings, "paint", thickness=0.006, smooth=True)

    # 2. Forward Nose Firewall Bulkhead (Y = 5.385) cleanly sealed below V-coaming
    fwd_y = FWD_FIREWALL_Y - 0.005
    _, fwd_sill_z = sill_xz_at(fwd_y, kp_ext)
    ox_f0 = min(hull_outer_x(fwd_y, FLOOR_Z, hull_bvh), hull_outer_x(fwd_y + 0.014, FLOOR_Z, hull_bvh)) - 0.024
    ox_f1 = min(hull_outer_x(fwd_y, 0.680, hull_bvh), hull_outer_x(fwd_y + 0.014, 0.680, hull_bvh)) - 0.024
    z_f2 = min(fwd_sill_z - 0.020, hull_top_z(0.0, fwd_y + 0.014, hull_bvh) - 0.030)
    ox_f2 = min(hull_outer_x(fwd_y, z_f2, hull_bvh), hull_outer_x(fwd_y + 0.014, z_f2, hull_bvh)) - 0.034
    while ox_f2 > 0.05 and hull_top_z(ox_f2, fwd_y + 0.014, hull_bvh) < z_f2 + 0.026:
        ox_f2 -= 0.015
    c.plate("Forward nose firewall bulkhead", [
        (-ox_f0, FLOOR_Z - 0.012), (ox_f0, FLOOR_Z - 0.012),
        (ox_f1, 0.680), (ox_f2, z_f2), (-ox_f2, z_f2), (-ox_f1, 0.680),
    ], fwd_y, .016, "paint", .003)

    # Compact forward anti-glare coaming (Y = PANEL_Y - 0.004 .. 5.545, seated neatly under V-windscreen base)
    cowl_rings = []
    for it in range(4):
        t = it / 3.0
        row = []
        for j in range(15):
            u = -1.0 + 2.0 * j / 14.0
            cy = (PANEL_Y - 0.004) + (5.545 - (PANEL_Y - 0.004) - 0.20 * (u * u)) * t
            ox_c = hull_outer_x(cy, 1.00, hull_bvh) - 0.024
            x = u * min(0.645, ox_c)
            z_brow = 1.072 - 0.070 * (u * u)
            z_foot = 1.048 - 0.048 * (u * u)
            tz = hull_top_z(x, cy, hull_bvh)
            z_p = min(z_brow * (1.0 - t) + z_foot * t, tz - 0.016)
            row.append(_clamp_inside_hull(x, cy, z_p, hull_bvh, margin=0.020))
        cowl_rings.append(row)
    c.skin("Forward anti-glare coaming", cowl_rings, "black", thickness=0.005, smooth=True)

    # 3. Aft Navigator / Radio Compartment Doorway Bulkhead (Y = 4.060)
    y_aft = AFT_BULKHEAD_Y + 0.015
    aft_zs = (FLOOR_Z - 0.018, 0.66, 0.88, 1.08, 1.24, 1.36)
    aft_sb = []
    for z in aft_zs:
        x_lim = max(0.18, hull_outer_x(y_aft, z, hull_bvh) - 0.044)
        z_lim = min(z, hull_top_z(x_lim, y_aft, hull_bvh) - 0.040)
        aft_sb.append((min(x_lim, hull_outer_x(y_aft, z_lim, hull_bvh) - 0.044), z_lim))
    aft_cap_x = max(0.18, aft_sb[-1][0] - 0.14)
    aft_cap_z = min(1.44, hull_top_z(0.0, y_aft, hull_bvh) - 0.042)
    aft_sb.append((aft_cap_x, min(aft_sb[-1][1] + 0.06, hull_top_z(aft_cap_x, y_aft, hull_bvh) - 0.042)))
    aft_sb.append((0.0, aft_cap_z))
    c.plate("Aft navigator bulkhead", [(-x, z) for x, z in reversed(aft_sb[:-1])] + aft_sb, y_aft, .018, "paint", .004)
    c.box("Navigator doorway frame", (0.0, y_aft + .026, 0.945), (.390, .022, .910), "frame", .006)
    c.box("Navigator doorway recess", (0.0, y_aft + .034, 0.945), (.340, .012, .855), "doorway", .003)
    curt_pts = [(-0.180 + 0.360 * k / 10, y_aft + .052, 1.372 + 0.004 * math.sin(k * 1.1)) for k in range(11)]
    c.tube("Rolled cargo curtain", curt_pts, .032, "curtain", 4)
    for bx in (-0.58, -0.42, -0.24, 0.24, 0.42, 0.58):
        z_max_s = min(1.30, hull_top_z(bx, y_aft + 0.025, hull_bvh) - 0.065)
        h_s = max(0.24, z_max_s - (FLOOR_Z + 0.02))
        if abs(bx) + 0.014 < hull_outer_x(y_aft + 0.025, z_max_s, hull_bvh) - 0.044:
            c.box("Aft bulkhead stiffener", (bx, y_aft + .024, FLOOR_Z + 0.02 + 0.5 * h_s), (.020, .016, h_s), "frame", .002)

    # 4. Diamond-Quilted Acoustic Sidewalls (No flat horizontal office shelves!) & Floor
    for side in (-1, 1):
        for yf in (4.18, 4.44, 4.70, 4.96, 5.20):
            _, z_sill = sill_xz_at(yf, kp_ext)
            z_hi = z_sill - 0.024
            rib_pts = []
            for z in (FLOOR_Z + 0.02, 0.62, 0.76, z_hi):
                if z <= z_hi + 0.001:
                    ox = hull_outer_x(yf, z, hull_bvh)
                    rib_pts.append(_clamp_inside_hull(side * max(0.48, ox - 0.030), yf, z, hull_bvh, margin=0.028))
            c.tube("Fuselage ring former", rib_pts, .0090, "frame", 3)

        # Continuous diamond-quilted acoustic sidewalls running cleanly from sill down near floor!
        q_ys = [4.14 + 0.96 * i / 18 for i in range(19)]
        q_rings = []
        for qy in q_ys:
            _, z_sill_q = sill_xz_at(qy, kp_ext)
            z_hi_q = z_sill_q - 0.024
            z_lo_q = 0.560
            row_q = []
            for j in range(11):
                zq = z_lo_q + (z_hi_q - z_lo_q) * j / 10
                ox_q = hull_outer_x(qy, zq, hull_bvh)
                row_q.append(_clamp_inside_hull(side * max(0.50, ox_q - 0.032), qy, zq, hull_bvh, margin=0.030))
            q_rings.append(row_q)
        quilted_diamond_panel(
            c, f"Quilted sidewall insulation {'R' if side > 0 else 'L'}", q_rings,
            mat_key="quilt", fastener_mat="fastener", amp=0.0040, freq_u=6.0, freq_v=3.0,
            inward_sign=-side,
        )

    # Weathered dark olive-slate metal floorboards + rubber heel mats under pedals
    floor_rings = []
    for iy in range(14):
        yf = AFT_BULKHEAD_Y + 0.01 + (FWD_FIREWALL_Y - 0.02 - AFT_BULKHEAD_Y) * iy / 13.0
        w = max(0.58, hull_outer_x(yf, FLOOR_Z, hull_bvh) - 0.030)
        floor_rings.append([( (-1.0 + 2.0 * ix / 14.0) * w, yf, FLOOR_Z - 0.003 * (1.0 - abs(-1.0 + 2.0 * ix / 14.0)) ) for ix in range(15)])
    c.skin("Olive slate flight deck floor", floor_rings, "floor", thickness=0.012, smooth=False)
    for x_rib in (-0.56, -0.34, -0.17, 0.17, 0.34, 0.56):
        c.box("Floor stiffener channel", (x_rib, 4.74, FLOOR_Z + .005), (.020, 1.32, .014), "frame", 0.0)
    c.box("Center aisle rubber mat", (0.0, 4.36, FLOOR_Z + .011), (.280, .560, .008), "rubber", .002)
    for sx_seat, sfx in ((PILOT_X, "Pilot"), (COPILOT_X, "Copilot")):
        c.box(f"{sfx} rubber heel mat", (sx_seat, 5.10, FLOOR_Z + .011), (.320, .440, .007), "rubber", .002)
        _build_skytrain_seat(c, sx_seat, 4.410, FLOOR_Z, 0.390, 0.530, sfx)

    # 5. Dual Cast-Aluminum Douglas Rudder Pedals (animated for Pilot; unobstructed by outboard yokes!)
    for sx_seat, sfx, is_pilot in ((PILOT_X, "Pilot", True), (COPILOT_X, "Copilot", False)):
        c.rod(f"{sfx} rudder torque tube", (sx_seat - 0.160, 5.34, FLOOR_Z + 0.016),
              (sx_seat + 0.160, 5.34, FLOOR_Z + 0.016), .011, "steel", 10)
        for s, lr in ((-1, "Left"), (1, "Right")):
            px = sx_seat + s * 0.118
            p_s = len(c.group.objects)
            c.rod(f"{sfx} rudder pedal tube {lr}", (px, 5.34, FLOOR_Z + 0.016), (px, 5.245, FLOOR_Z + 0.145), .010, "steel", 12)
            c.plate(f"{sfx} cast rudder pedal {lr}", [
                (px - 0.044, FLOOR_Z + 0.100), (px + 0.044, FLOOR_Z + 0.100),
                (px + 0.048, FLOOR_Z + 0.142), (px + 0.038, FLOOR_Z + 0.228),
                (px - 0.038, FLOOR_Z + 0.228), (px - 0.048, FLOOR_Z + 0.142),
            ], 5.235, .014, "alloy", .003)
            for i in range(4):
                c.box(f"{sfx} pedal rib {lr}", (px, 5.232, FLOOR_Z + 0.120 + i * .024), (.068, .010, .005), "frame", .001)
            if is_pilot:
                c.animated_specs.append((f"RudderPedal{lr}", list(c.group.objects)[p_s:], (px, 5.235, FLOOR_Z + 0.140), None))

    # 6. Outboard Cranked Douglas Ram's-Horn Control Columns (clear of pedals!)
    _build_cranked_douglas_yoke(c, PILOT_X, -0.555, 4.920, FLOOR_Z, "Pilot", animate=True)
    _build_cranked_douglas_yoke(c, COPILOT_X, +0.555, 4.920, FLOOR_Z, "Copilot", animate=False)


def _build_skytrain_seat(c: SkytrainShowcaseCockpit, x: float, y: float, floor: float,
                         width: float, back_height: float, sfx: str) -> None:
    for s in (-1, 1):
        xx = x + s * width * 0.31
        c.box(f"{sfx} seat rail", (xx, y, floor + 0.018), (.034, .42, .032), "steel", .004)
        c.box(f"{sfx} seat pedestal", (xx, y - 0.024, floor + 0.072), (.042, .24, .100), "frame", .006)
    c.box(f"{sfx} seat pan", (x, y, floor + 0.136), (width, .330, .048), "paint", .014)
    c.box(f"{sfx} seat cushion", (x, y + 0.010, floor + 0.172), (width * 0.88, .290, .040), "leather", .014, smooth=True)
    for s in (-1, 1):
        c.box(f"{sfx} seat bolster", (x + s * width * 0.44, y - 0.005, floor + 0.188), (.034, .290, .084), "frame", .010)
        c.box(f"{sfx} seat armrest", (x + s * width * 0.45, y - 0.005, floor + 0.306), (.044, .240, .036), "leather", .012, smooth=True)
    c.box(f"{sfx} seat backrest", (x, y - 0.150, floor + 0.152 + back_height * 0.5), (width, .040, back_height), "paint", .012, (0.12, 0, 0))
    c.box(f"{sfx} seat back pad", (x, y - 0.120, floor + 0.162 + back_height * 0.5), (width * 0.86, .040, back_height * 0.88), "leather", .016, (0.12, 0, 0), smooth=True)
    sculpted_headrest(c, f"{sfx} seat headrest", x, y - 0.148, floor + 0.180 + back_height, .178, .054, .102, "leather", "fastener")
    for s in (-1, 1):
        c.rod(f"{sfx} headrest post", (x + s * 0.055, y - 0.160, floor + 0.130 + back_height),
              (x + s * 0.055, y - 0.152, floor + 0.185 + back_height), .007, "steel", 10)
    c.disk(f"{sfx} harness buckle", (x, y + 0.010, floor + 0.194), .024, .014, "steel", 18, (0, 0, 1))


def _build_cranked_douglas_yoke(c: SkytrainShowcaseCockpit, hub_x: float, col_x: float, col_y: float,
                                floor: float, sfx: str, animate: bool) -> None:
    """Outboard Douglas control column beside pilot's outer knee cranking inboard to ram's-horn yoke."""
    c.disk(f"{sfx} yoke collar", (col_x, col_y, floor + 0.022), .050, .022, "frame", 20, (0, 0, 1))
    boot_rings = []
    for i in range(9):
        t = i / 8.0
        rr = 0.048 * (1.0 - t) + 0.025 * t + 0.005 * math.sin(t * math.pi * 4.0)
        bz = floor + 0.026 + 0.115 * t
        boot_rings.append([(col_x + rr * math.cos(math.tau * j / 16), col_y + rr * math.sin(math.tau * j / 16), bz) for j in range(16)])
    c.skin(f"{sfx} yoke bellows boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True)

    obj_s = len(c.group.objects)
    # Outboard vertical stanchion rising cleanly beside outer thigh (X = +-0.555 -> Z = 0.77)
    c.rod(f"{sfx} outboard stanchion", (col_x, col_y, floor + 0.115), (col_x, col_y - 0.015, 0.785), .022, "frame", 16)
    sign_in = 1.0 if hub_x > col_x else -1.0
    hub_y, hub_z = col_y - 0.035, 0.840
    arm_pts = [
        (col_x, col_y - 0.015, 0.780),
        (col_x + sign_in * 0.030, col_y - 0.020, 0.835),
        (col_x + sign_in * 0.115, col_y - 0.026, 0.855),
        (hub_x - sign_in * 0.035, hub_y, hub_z + 0.006),
        (hub_x, hub_y, hub_z),
    ]
    c.tube(f"{sfx} cranked gooseneck arm", arm_pts, .021, "frame", 4)
    c.box(f"{sfx} gooseneck bolt clamp", (col_x + sign_in * 0.024, col_y - 0.018, 0.822), (.036, .052, .050), "black", .005)

    # Ram's-horn Douglas wheel centered on hub_x = +-0.340
    lathe(c, f"{sfx} yoke hub", (hub_x, hub_y, hub_z), (0, 1, 0), [
        (.020, -.028), (.036, -.024), (.040, -.008), (.036, .018), (.022, .024),
    ], "frame", 24, smooth=True)
    c.disk(f"{sfx} yoke center cap", (hub_x, hub_y - 0.028, hub_z), .024, .008, "black", 22, (0, 1, 0))
    c.disk(f"{sfx} yoke brass ring", (hub_x, hub_y - 0.033, hub_z), .015, .004, "brass", 18, (0, 1, 0))

    horn_pts = [
        (hub_x - 0.142, hub_y - 0.010, hub_z + 0.092),
        (hub_x - 0.152, hub_y - 0.010, hub_z + 0.045),
        (hub_x - 0.144, hub_y - 0.010, hub_z - 0.010),
        (hub_x - 0.114, hub_y - 0.009, hub_z - 0.058),
        (hub_x - 0.060, hub_y - 0.008, hub_z - 0.072),
        (hub_x,         hub_y - 0.008, hub_z - 0.060),
        (hub_x + 0.060, hub_y - 0.008, hub_z - 0.072),
        (hub_x + 0.114, hub_y - 0.009, hub_z - 0.058),
        (hub_x + 0.144, hub_y - 0.010, hub_z - 0.010),
        (hub_x + 0.152, hub_y - 0.010, hub_z + 0.045),
        (hub_x + 0.142, hub_y - 0.010, hub_z + 0.092),
    ]
    c.tube(f"{sfx} rams-horn yoke rim", horn_pts, .0125, "frame", 4)
    c.rod(f"{sfx} yoke lower spoke", (hub_x, hub_y - 0.004, hub_z - 0.014), (hub_x, hub_y - 0.008, hub_z - 0.060), .011, "frame", 12)
    for side in (-1, 1):
        c.rod(f"{sfx} yoke side spoke", (hub_x + side * 0.022, hub_y - 0.005, hub_z - 0.002),
              (hub_x + side * 0.132, hub_y - 0.009, hub_z - 0.018), .010, "frame", 12)
        c.tube(f"{sfx} yoke rubber grip", horn_pts[:3] if side < 0 else horn_pts[-3:], .0155, "rubber", 4)
    ptt_tip = horn_pts[0] if hub_x < 0 else horn_pts[-1]
    c.disk(f"{sfx} intercom PTT button", (ptt_tip[0], ptt_tip[1] - 0.003, ptt_tip[2] + 0.010), .0068, .009, "yellow", 14, (0, 0, 1))
    if animate:
        c.animated_specs.append(("ControlColumn", list(c.group.objects)[obj_s:], (col_x, col_y, floor + 0.115), None))


# ---------------------------------------------------------------------------
# Stepped Planar V-Pane Glazing, Straight Framing, Roof & Defroster Duct
# ---------------------------------------------------------------------------


def build_canopy(c: SkytrainShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    glass_bvh = ext["glass_bvh"]
    verts = ext["glass_verts"]
    faces = ext["glass_faces"]
    kp_in = ext["kp_in"]
    kp_ext = ext["kp_ext"]

    armour_f, quarter_f, hood_f = [], [], []
    for f in faces:
        cy = sum(verts[i][1] for i in f) / len(f)
        cx = sum(abs(verts[i][0]) for i in f) / len(f)
        if cy > 5.00 and cx < 0.48:
            armour_f.append(f)
        elif cy > 4.78:
            quarter_f.append(f)
        else:
            hood_f.append(f)

    def _emit_pane(name: str, flist: list[tuple[int, ...]]):
        used = sorted({i for f in flist for i in f})
        remap = {old: new for new, old in enumerate(used)}
        pv = [verts[i] for i in used]
        pf = [tuple(remap[i] for i in f) for f in flist]
        obj = c.mesh(name, pv, pf, "glass", smooth=False, split_deg=42.0)
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        for face in bm.faces:
            ce = face.calc_center_median()
            out_dir = Vector((ce.x, 0.35, max(0.25, ce.z - 0.78)))
            if face.normal.dot(out_dir) < 0.0:
                face.normal_flip()
        bm.to_mesh(obj.data)
        bm.free()
        if not obj.data.uv_layers:
            obj.data.uv_layers.new(name="UVMap")
        c.live.append(obj)
        return obj

    _emit_pane("ArmourPane", armour_f)
    _emit_pane("QuarterPanes", quarter_f)
    _emit_pane("HoodPane", hood_f)

    # Opaque ANA 611 Cockpit Roof Headliner hugging CockpitRoofCap strictly <= 4.5 mm inward
    c_mid_1 = _inset_pt((0.000, 4.880, 1.500), 0.0040)
    c_mid_2 = _inset_pt((0.000, 4.460, 1.545), 0.0040)
    c_mid_3 = _inset_pt((0.000, 4.040, 1.582), 0.0040)
    roof_rows = [
        [kp_in["qt_l"], kp_in["at_l"], kp_in["ct"], kp_in["at_r"], kp_in["qt_r"]],
        [kp_in["qt_l"], _inset_pt((-0.310, 4.870, 1.465), 0.004), c_mid_1, _inset_pt((0.310, 4.870, 1.465), 0.004), kp_in["qt_r"]],
        [kp_in["mt_l"], _inset_pt((-0.330, 4.460, 1.505), 0.004), c_mid_2, _inset_pt((0.330, 4.460, 1.505), 0.004), kp_in["mt_r"]],
        [(kp_in["rt_l"][0], 4.052, kp_in["rt_l"][2] - .002), _inset_pt((-0.340, 4.052, 1.528), 0.004),
         (c_mid_3[0], 4.052, c_mid_3[2] - .002), _inset_pt((0.340, 4.052, 1.528), 0.004), (kp_in["rt_r"][0], 4.052, kp_in["rt_r"][2] - .002)],
    ]
    c.skin("Flight deck roof headliner", roof_rows, "paint", thickness=0.0014, smooth=True)
    c.tube("Ceiling roof rib", [tuple(Vector(p) + Vector((0, 0, -.002))) for p in roof_rows[2]], .0028, "frame", 3)

    # Straight Douglas U-channel structural mullions along every planar glazing joint (0 kinks!)
    bow_prof = [(-0.0095, 0.0), (0.0095, 0.0), (0.0102, 0.004), (0.0092, 0.012), (0.0052, 0.017), (-0.0052, 0.017), (-0.0092, 0.012), (-0.0102, 0.004)]
    light_prof = [(u * 0.84, v * 0.84) for u, v in bow_prof]
    shadows = []

    def _sub(p0, p1, step=0.06):
        a, b = Vector(p0), Vector(p1)
        n = max(2, math.ceil((b - a).length / step))
        return [tuple(a.lerp(b, k / n)) for k in range(n + 1)]

    # Straight mullions: center V-pillar, header/foot segments, A-pillars, corner & split side rails
    mullions = [
        ("Inner WindscreenCenterVPillar", kp_in["cf"], kp_in["ct"], (0.0, -0.5, -0.86), bow_prof),
        ("Inner WindscreenFootL", kp_in["af_l"], kp_in["cf"], (0.0, -0.4, 0.90), light_prof),
        ("Inner WindscreenFootR", kp_in["cf"], kp_in["af_r"], (0.0, -0.4, 0.90), light_prof),
        ("Inner WindscreenArchL", kp_in["at_l"], kp_in["ct"], (0.15, -0.4, -0.88), bow_prof),
        ("Inner WindscreenArchR", kp_in["ct"], kp_in["at_r"], (-0.15, -0.4, -0.88), bow_prof),
        ("Inner WindscreenQuarterArchL", kp_in["qt_l"], kp_in["at_l"], (0.65, -0.25, -0.70), bow_prof),
        ("Inner WindscreenQuarterArchR", kp_in["at_r"], kp_in["qt_r"], (-0.65, -0.25, -0.70), bow_prof),
        ("Inner WindscreenQuarterSillL", kp_in["qf_l"], kp_in["af_l"], (0.85, 0.0, 0.50), light_prof),
        ("Inner WindscreenQuarterSillR", kp_in["af_r"], kp_in["qf_r"], (-0.85, 0.0, 0.50), light_prof),
        ("Inner WindscreenCornerL", kp_in["af_l"], kp_in["at_l"], (0.78, -0.25, -0.55), bow_prof),
        ("Inner WindscreenCornerR", kp_in["af_r"], kp_in["at_r"], (-0.78, -0.25, -0.55), bow_prof),
        ("Inner WindscreenQuarterPostL", kp_in["qf_l"], kp_in["qt_l"], (0.85, 0.0, -0.50), light_prof),
        ("Inner WindscreenQuarterPostR", kp_in["qf_r"], kp_in["qt_r"], (-0.85, 0.0, -0.50), light_prof),
        ("Inner SideWindowSashL", kp_in["mf_l"], kp_in["mt_l"], (0.94, 0.0, -0.34), light_prof),
        ("Inner SideWindowSashR", kp_in["mf_r"], kp_in["mt_r"], (-0.94, 0.0, -0.34), light_prof),
        ("Inner SideAftPostL", kp_in["rf_l"], kp_in["rt_l"], (0.94, 0.0, -0.34), bow_prof),
        ("Inner SideAftPostR", kp_in["rf_r"], kp_in["rt_r"], (-0.94, 0.0, -0.34), bow_prof),
        ("Inner SideSillFwdL", kp_in["mf_l"], kp_in["qf_l"], (0.88, 0.0, 0.45), light_prof),
        ("Inner SideSillFwdR", kp_in["qf_r"], kp_in["mf_r"], (-0.88, 0.0, 0.45), light_prof),
        ("Inner SideSillAftL", kp_in["rf_l"], kp_in["mf_l"], (0.88, 0.0, 0.45), light_prof),
        ("Inner SideSillAftR", kp_in["mf_r"], kp_in["rf_r"], (-0.88, 0.0, 0.45), light_prof),
        ("Inner SideRoofEdgeFwdL", kp_in["mt_l"], kp_in["qt_l"], (0.76, 0.0, -0.65), bow_prof),
        ("Inner SideRoofEdgeFwdR", kp_in["qt_r"], kp_in["mt_r"], (-0.76, 0.0, -0.65), bow_prof),
        ("Inner SideRoofEdgeAftL", kp_in["rt_l"], kp_in["mt_l"], (0.76, 0.0, -0.65), bow_prof),
        ("Inner SideRoofEdgeAftR", kp_in["mt_r"], kp_in["rt_r"], (-0.76, 0.0, -0.65), bow_prof),
    ]
    for mname, pa, pb, in_d, prof in mullions:
        pts = _sub(pa, pb, 0.06)
        in_v = Vector(in_d).normalized()
        c.swept_section(mname, pts, prof, lambda _p, iv=in_v: iv, "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5))
        shadows.append(c.tube(f"Canopy shadow {mname}", pts, .0055, "frame", 2))

    # Tucked slim weathered-olive canvas defroster duct hugging upper port window header (> 200 mm from eye!)
    p_aft_duct = Vector(kp_in["mt_l"]).lerp(Vector(kp_in["rt_l"]), 0.45)
    duct_pts = []
    for p_raw in (kp_in["qt_l"], kp_in["mt_l"], tuple(p_aft_duct)):
        pv = Vector(p_raw) + Vector((0.038, 0.0, -0.028))
        z_cap = min(pv.z, hull_top_z(pv.x, pv.y, hull_bvh) - 0.042)
        duct_pts.append(_clamp_inside_hull(pv.x, pv.y, z_cap, hull_bvh, margin=0.044))
    corrugated_hose(c, "Overhead canvas defroster duct", duct_pts, r=.012, mat_key="duct_canvas", pitch=.013, depth=.035, per_seg=18)
    c.rod("Defroster forward bracket", duct_pts[0],
          (kp_in["qt_l"][0] + 0.012, kp_in["qt_l"][1], kp_in["qt_l"][2] - 0.014), .008, "frame", 12)
    tee_p = Vector(duct_pts[-1])
    tee_top = _clamp_inside_hull(tee_p.x, tee_p.y, min(tee_p.z + .010, hull_top_z(tee_p.x, tee_p.y, hull_bvh) - 0.040), hull_bvh, margin=0.044)
    tee_bot = _clamp_inside_hull(tee_p.x, tee_p.y, tee_p.z - .072, hull_bvh, margin=0.044)
    c.rod("Defroster tee manifold", tee_top, tee_bot, .014, "frame", 16)
    ox_duct_low = hull_outer_x(tee_p.y, FLOOR_Z + 0.04, hull_bvh)
    corrugated_hose(c, "Port vertical air supply duct", [
        _clamp_inside_hull(tee_p.x, tee_p.y, tee_p.z - .046, hull_bvh, margin=0.044),
        _clamp_inside_hull(min(tee_p.x, -ox_duct_low + 0.054), tee_p.y, 1.04, hull_bvh, margin=0.044),
        _clamp_inside_hull(min(tee_p.x, -ox_duct_low + 0.054), tee_p.y, FLOOR_Z + 0.004, hull_bvh, margin=0.044),
    ], r=.012, mat_key="duct_canvas", pitch=.013, depth=.035, per_seg=18)

    # Flush canopy sill ledges along straight stepped sills (Y = 4.04 .. 5.54)
    sill_ys = [4.05, 4.25, 4.46, 4.68, 4.92, 5.18, 5.38, 5.52]
    for side in (-1, 1):
        s_out, s_in = [], []
        for sy in sill_ys:
            cx, cz = sill_xz_at(sy, kp_ext)
            z_top = min(cz + 0.018, hull_top_z(side * max(0.32, cx - 0.016), sy, hull_bvh) - 0.014)
            ox_min = min(
                hull_outer_x(sy, min(cz - 0.004, z_top), hull_bvh),
                hull_outer_x(sy, z_top, hull_bvh),
            )
            px_o = side * min(max(0.24, cx - 0.008), ox_min - 0.016)
            z_top = min(z_top, hull_top_z(px_o, sy, hull_bvh) - 0.014)
            px_i = side * max(0.18, abs(px_o) - 0.056)
            s_out.append((px_o, sy, z_top))
            s_in.append((px_i, sy, z_top - 0.022))
        c.skin(f"Canopy sill fairing skirt {'R' if side > 0 else 'L'}", [s_out, s_in] if side > 0 else [s_in, s_out],
               "frame", thickness=0.005, smooth=False)

    # Unarmed transport: 12x12 mm hidden eye-line quad 18 mm aft of ArmourPane (0.00 mm offset, 0 skin penetration)
    hit_g, _, _, _ = glass_bvh.ray_cast(Vector(PILOT_EYE), Vector((0.0, 1.0, 0.0)), 2.0)
    y_ref = (float(hit_g.y) - 0.018) if hit_g is not None else 5.260
    rw = 0.006
    sx, sz = PILOT_EYE[0], PILOT_EYE[2]
    c.pane("ReflectorPane", [(sx - rw, y_ref, sz - rw), (sx + rw, y_ref, sz - rw), (sx + rw, y_ref, sz + rw), (sx - rw, y_ref, sz + rw)])
    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


# ---------------------------------------------------------------------------
# TO 1C-47-1 Fig. 1-11 Main Board: Central Sperry A-3/C-1 Autopilot +
# Coaxial R-1830-92 Engine Bank + Pilot 6-Pack + Compass + Wide Overhead
# ---------------------------------------------------------------------------


def build_panel(c: SkytrainShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    kp_in = ext["kp_in"]

    # 1. Arched Main Instrument Board (X in [-0.65, +0.65], PANEL_Y = 5.110)
    ox_p0 = min(0.655, hull_outer_x(PANEL_Y, 0.770, hull_bvh) - 0.032)
    ox_p1 = min(0.640, hull_outer_x(PANEL_Y, 0.890, hull_bvh) - 0.032)
    ox_p2 = min(0.600, hull_outer_x(PANEL_Y, 0.990, hull_bvh) - 0.034)
    pilot_outline = [(-ox_p0, 0.768), (-0.015, 0.768), (-0.015, 1.072), (-0.180, 1.072), (-0.470, 1.056), (-ox_p2, 0.996), (-ox_p1, 0.890)]
    c.plate("Pilot instrument board backing", pilot_outline, PANEL_Y, .020, "paint", .004)
    p_face = c.mesh("Pilot instrument board face", [(x, PANEL_Y - .002, z) for x, z in pilot_outline], [tuple(range(len(pilot_outline)))], "panel")
    if p_face.data.polygons[0].normal.y > 0:
        p_face.data.flip_normals()

    stbd_outline = [(-0.017, 0.768), (ox_p0, 0.768), (ox_p1, 0.890), (ox_p2, 0.996), (0.470, 1.056), (0.180, 1.072), (-0.017, 1.072)]
    c.plate("Co-pilot instrument board backing", stbd_outline, PANEL_Y, .020, "paint", .004)
    s_face = c.mesh("Co-pilot instrument board face", [(x, PANEL_Y - .002, z) for x, z in stbd_outline], [tuple(range(len(stbd_outline)))], "subpanel")
    if s_face.data.polygons[0].normal.y > 0:
        s_face.data.flip_normals()

    brow_pts = [(-ox_p2, 0.998), (-0.470, 1.058), (-0.280, 1.072), (0.0, 1.076), (0.280, 1.072), (0.470, 1.058), (ox_p2, 0.998)]
    c.tube("Glare shield leather brow", [(x, PANEL_Y - .022, z + .004) for x, z in brow_pts], .011, "leather", 4)
    for sx_s in (-0.510, -0.175, 0.175, 0.510):
        c.rod("Panel stanchion strut", (sx_s, PANEL_Y + .016, 0.770), (sx_s, PANEL_Y + .016, FLOOR_Z + 0.015), .011, "frame", 12)
    # Lower outboard panel side closing aprons sealing under panel corners without obstructing footwell pedals
    for side_g, stag in ((-1, "L"), (1, "R")):
        yg = PANEL_Y + 0.012
        ox_g0 = hull_outer_x(yg, FLOOR_Z + 0.03, hull_bvh) - 0.022
        ox_g1 = hull_outer_x(yg, 0.775, hull_bvh) - 0.022
        c.plate(f"Panel side closing apron {stag}", [
            (side_g * 0.440, FLOOR_Z + 0.012), (side_g * ox_g0, FLOOR_Z + 0.012),
            (side_g * ox_g1, 0.776), (side_g * 0.440, 0.776),
        ], yg, .014, "paint", .002)

    # Lower coaming windshield wiper drive cross-shaft & dual lower green wiper gearboxes seated on board/coaming
    for side_w in (-1, 1):
        c.box(f"Coaming wiper gearbox {'R' if side_w > 0 else 'L'}", (side_w * 0.250, PANEL_Y + .032, 1.064), (.054, .042, .024), "frame", .003)
        c.rod(f"Coaming wiper linkage {'R' if side_w > 0 else 'L'}", (0.0, PANEL_Y + .032, 1.064), (side_w * 0.250, PANEL_Y + .032, 1.064), .0050, "steel", 10)

    # 2. Pilot Blind-Flying 6-Pack centered on PILOT_X = -0.340
    blind_outline = [(-0.542, 0.858), (-0.138, 0.858), (-0.134, 0.885), (-0.134, 1.046), (-0.158, 1.060), (-0.520, 1.060), (-0.542, 1.032)]
    c.plate("Blind-flying rubber gasket", blind_outline, BLIND_Y + .009, .010, "rubber", .002)
    b_face = c.mesh("Blind-flying sub-panel face", [(x, BLIND_Y - .0015, z) for x, z in blind_outline], [tuple(range(len(blind_outline)))], "blind")
    if b_face.data.polygons[0].normal.y > 0:
        b_face.data.flip_normals()

    # Pilot 6-pack aligned strictly to T.O. 1C-47-1 Fig. 1-11 & NMUSAF C-47D photo:
    # Top row: #2 Airspeed, #34 Directional Indicator, #5 Attitude Indicator (Horizon)
    # Bottom row: #35 Altimeter, #33 Turn-and-Slip, #32 Vertical Velocity (Climb)
    for name, ix, iz, ir, action in (
        ("Airspeed", -0.448, 1.004, 0.038, "needle"),
        ("Direction", -0.340, 1.006, 0.039, "card"),
        ("Horizon", -0.232, 1.006, 0.042, "horizon"),
        ("Altitude", -0.448, 0.908, 0.038, None),
        ("TurnBank", -0.340, 0.908, 0.036, None),
        ("Climb", -0.232, 0.908, 0.036, "needle"),
    ):
        c.instrument(name, ix, BLIND_Y - .003, iz, ir, action, flange_mat="frame")
    c.face("Altimeter thousands inset", (-0.448, BLIND_Y - .009, 0.894), 0.0115, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.448, BLIND_Y - .0125, 0.894), 0.0105, .0008)
    c.needle("NeedleAltitude", (-0.448, BLIND_Y - .0145, 0.908), 0.034, .0015)
    c.live.append(c.disk("SlipBall", (-0.340, BLIND_Y - .017, 0.894), .0036, .005, "ink", 16))
    c.instrument("Clock", -0.530, PANEL_Y - .003, 0.946, 0.024, None, tile="Clock")
    c.instrument("RMI", -0.525, PANEL_Y - .003, 0.875, 0.025, None, tile="RMI")

    c.placard_front("Limits", -0.340, PANEL_Y - .004, 0.822, 0.160, 0.160 / 6.2)
    c.box("Main gear indicator box", (-0.485, PANEL_Y - .010, 0.808), (.092, .020, .042), "frame", .003)
    c.placard_front("GearLamps", -0.485, PANEL_Y - .022, 0.818, 0.078, 0.078 / 4.2)
    for gx, gname, gmat in ((-0.508, "GearDownLeft", "green"), (-0.485, "GearUp", "red"), (-0.462, "GearDownRight", "green")):
        c.live.append(c.disk(gname, (gx, PANEL_Y - .024, 0.798), .0054, .006, gmat, 14))

    # 3. PROMINENT UPPER-CENTER SPERRY A-3 / C-1 AUTOPILOT UNIT (X = -0.12..+0.13, Z = 0.935..1.045!)
    # Directly reproduces TO 1C-47-1 Fig. 1-11 & Le Bourget / NMUSAF real C-47 photos!
    c.box("Autopilot gyro housing", (0.005, PANEL_Y - .008, 0.992), (.255, .022, .112), "frame", .004)
    c.instrument("AutopilotDir", -0.056, PANEL_Y - .016, 1.000, 0.039, None, tile="AutopilotDir", flange_mat="black")
    c.instrument("AutopilotAtt", 0.038, PANEL_Y - .016, 1.000, 0.039, None, tile="AutopilotAtt", flange_mat="black")
    c.instrument("AutopilotVac", 0.104, PANEL_Y - .016, 1.022, 0.019, None, tile="AutopilotVac", flange_mat="black")
    for kx in (-0.072, 0.005, 0.082):
        c.disk("Autopilot sensitivity knob", (kx, PANEL_Y - .022, 0.946), .0062, .008, "black", 14)

    # Lower-Center Paired Coaxial Twin Wasp R-1830-92 Engine Bank (T.O. 1C-47-1 Fig. 1-11 #29, #28, #27, #26)
    for name, ix, tile_k, action in (
        ("Rpm", -0.088, "Rpm", "dual"),
        ("Boost", -0.022, "Boost", "dual"),
        ("OilPress", 0.044, "OilPress", None),
        ("FuelPress", 0.108, "FuelPress", None),
    ):
        c.instrument(name, ix, PANEL_Y - .002, 0.862, 0.027, action, tile=tile_k, flange_mat="frame")

    # 4. Varied Starboard Co-Pilot Bank (T.O. 1C-47-1 Fig. 1-11 #11/#14/#12 top, #25/#13/#15 middle, #24 lower-left)
    for name, ix, iz, ir, action, tile_k in (
        ("CopilotAirspeed", 0.235, 1.002, 0.034, None, "Airspeed"),
        ("CopilotAltimeter", 0.345, 1.002, 0.034, None, "Altitude"),
        ("FreeAir", 0.450, 1.002, 0.026, None, "FreeAir"),
        ("OilTemp", 0.235, 0.916, 0.028, "dual", "OilTemp"),
        ("Coolant", 0.320, 0.916, 0.028, "dual", "Coolant"),
        ("CarbAir", 0.405, 0.916, 0.026, None, "CarbAir"),
        ("Suction", 0.485, 0.916, 0.025, None, "Suction"),
        ("Fuel", 0.220, 0.835, 0.028, "needle", "FuelQty"),
        ("Flap", 0.305, 0.835, 0.026, "needle", "FlapPos"),
    ):
        c.instrument(name, ix, PANEL_Y - .002, iz, ir, action, tile=tile_k, flange_mat="frame")
    c.box("Engine warning lamp box", (0.435, PANEL_Y - .010, 0.835), (.118, .022, .046), "frame", .003)
    c.placard_front("Warning", 0.435, PANEL_Y - .022, 0.844, 0.106, 0.106 / 4.4)
    for wx, wmat in ((0.398, "red"), (0.422, "red"), (0.448, "amber"), (0.472, "yellow")):
        c.disk("Warning lamp lens", (wx, PANEL_Y - .024, 0.822), .0042, .005, wmat, 12)

    # 5. Center-Coaming Standby Magnetic Compass (seated directly above center V-coaming, ZERO web!)
    comp_y, comp_z = 5.190, 1.142
    c.box("Compass coaming bracket", (0.0, comp_y, 1.092), (.054, .046, .044), "frame", .004)
    c.box("Compass compensator box", (0.0, comp_y, 1.116), (.050, .036, .016), "brass", .003)
    c.box("Magnetic compass housing", (0.0, comp_y, comp_z), (.072, .064, .068), "black", .010)
    c.disk("Compass front bezel", (0.0, comp_y - 0.032, comp_z), .027, .008, "steel", 22, (0, 1, 0))
    c.face("Magnetic compass card", (0.0, comp_y - 0.037, comp_z), .023, "Compass")
    c.covers.append(c.face("Magnetic compass glass", (0.0, comp_y - 0.040, comp_z), .022))

    # 6. SLEEK OVERHEAD EYEBROW SWITCH / JUMP-SIGNAL CONSOLE TUCKED FLUSH IN ROOF ARCH (Y = 4.835..4.925)
    oh_y, oh_z = 4.880, 1.428
    sculpted_overhead_console(
        c, "Overhead eyebrow console", 0.0, oh_y, oh_z, .560, .090, .032,
        lambda x_q: hull_top_z(x_q, oh_y, hull_bvh) - 0.018,
        mat_body="frame", mat_face="black", fastener_mat="fastener", n_rivets=10,
    )
    c.placard_front("Overhead", -0.072, oh_y - .046, oh_z + .007, 0.175, 0.175 / 9.6)
    for mx in (-0.238, -0.200):
        c.disk("Overhead magneto knob", (mx, oh_y - .048, oh_z - 0.003), .0075, .010, "red", 16)
    for k in range(8):
        tx = -0.158 + k * 0.025
        c.rod("Overhead toggle dolly", (tx, oh_y - .046, oh_z - 0.006), (tx, oh_y - .056, oh_z - 0.011), .0020, "alloy", 10)
    jp_x = 0.175
    c.placard_front("JumpSignal", jp_x, oh_y - .046, oh_z + 0.007, 0.105, 0.105 / 5.8)
    for jx, jmat in ((jp_x - 0.026, "red"), (jp_x, "amber"), (jp_x + 0.026, "green")):
        c.disk("Paratroop jump lamp", (jx, oh_y - .048, oh_z - 0.006), .0055, .006, jmat, 14)

    # Small radio-altimeter altitude limit box tucked neatly against center V-header (kp_in["ct"])
    ct_v = Vector(kp_in["ct"])
    al_y, al_z = ct_v.y - 0.032, ct_v.z - 0.048
    c.box("Altitude limit switch box", (0.0, al_y, al_z), (.068, .052, .064), "black", .006)
    c.face("Altitude limit dial", (0.0, al_y - .027, al_z), .024, "RadioDial")
    c.disk("Altitude limit knob", (0.0, al_y - .030, al_z), .008, .008, "black", 14)


# ---------------------------------------------------------------------------
# Compact TO 1C-47-1 Fig. 1-10 Pedestal + Quilted Sidewall Hardware
# ---------------------------------------------------------------------------


def build_consoles(c: SkytrainShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]

    # 1. COMPACT UPRIGHT DOUGLAS CONTROL PEDESTAL (Y = 4.78 .. 5.10, X in [-0.105, +0.105])
    c.box("Douglas pedestal lower column", (0.0, 4.940, 0.630), (.186, .310, .280), "paint", .008)
    c.box("Douglas pedestal head housing", (0.0, 4.940, 0.800), (.204, .320, .100), "frame", .008)
    for side in (-1, 1):
        c.box(f"Pedestal floor flange {'R' if side > 0 else 'L'}", (side * 0.098, 4.940, FLOOR_Z + 0.024), (.024, .290, .032), "frame", .003)

    gated_quadrant_deck(
        c, "Engine quadrant", 0.0, 4.970, 0.858, .182, .196,
        [("PropPitch L", -0.062, .145), ("PropPitch R", -0.044, .145),
         ("Throttle L", -0.014, .158), ("Throttle R", 0.010, .158),
         ("Mixture L", 0.038, .135), ("Mixture R", 0.056, .135)],
        mat_housing="frame", mat_plate="alloy", fastener_mat="fastener", height=0.036,
    )

    prop_s = len(c.group.objects)
    for px, sfx in ((-0.062, "L"), (-0.044, "R")):
        c.tube(f"Prop lever {sfx}", [(px, 4.960, 0.880), (px, 4.972, 0.935), (px, 4.985, 0.962)], .0048, "alloy", 3)
        c.knob_sculpted(f"Prop knob {sfx}", px, 4.985, 0.970, .0090, .0090, .0100, "blue")
    c.animated_specs.append(("PropLever", list(c.group.objects)[prop_s:], (0.0, 4.960, 0.880), None))

    thr_s = len(c.group.objects)
    for tx, sfx in ((-0.014, "L"), (0.010, "R")):
        c.tube(f"Throttle lever {sfx}", [(tx, 4.975, 0.880), (tx, 4.992, 0.946), (tx, 5.010, 0.985)], .0054, "steel", 3)
        c.rod(f"Throttle grip {sfx}", (tx - 0.008, 5.010, 0.985), (tx + 0.008, 5.010, 0.985), .0115, "black", 18)
    c.animated_specs.append(("ThrottleLever", list(c.group.objects)[thr_s:], (0.0, 4.975, 0.880), None))

    mix_s = len(c.group.objects)
    for mx, sfx in ((0.038, "L"), (0.056, "R")):
        c.rod(f"Mixture lever {sfx}", (mx, 4.945, 0.880), (mx, 4.956, 0.942), .0042, "steel", 12)
        c.knob_sculpted(f"Mixture knob {sfx}", mx, 4.958, 0.950, .0088, .0088, .0095, "red")
    c.animated_specs.append(("MixtureLever", list(c.group.objects)[mix_s:], (0.0, 4.945, 0.880), None))

    c.placard_console("Pedestal", 0.0, 4.828, 0.852, 0.034, 0.150, side=0)

    # Pedestal aft/flank GearLever, FlapLever, and 3-axis Trim Controls w/ live PitchTrim/RollTrim/YawTrim
    c.placard_front("Trim", 0.0, 4.778, 0.788, 0.140, 0.140 / 4.5)
    c.instrument("PitchTrim", -0.056, 4.776, 0.718, 0.021, "needle", flange_mat="frame")
    c.instrument("RollTrim", 0.0, 4.776, 0.718, 0.021, "needle", flange_mat="frame")
    c.instrument("YawTrim", 0.056, 4.776, 0.718, 0.021, "needle", flange_mat="frame")

    elev_s = len(c.group.objects)
    knurled_handwheel(c, "Elevator trim wheel", (-0.114, 4.845, 0.770), (1, 0, 0),
                      radius=.068, rim_r=.0078, mat_key="black", teeth=36, spokes=4, spoke_mat="steel", hub_r=.013, hub_len=.012)
    c.animated_specs.append(("ElevatorTrimWheel", list(c.group.objects)[elev_s:], (-0.114, 4.845, 0.770), None))

    rud_s = len(c.group.objects)
    knurled_handwheel(c, "Rudder trim wheel", (0.0, 4.776, 0.655), (0, 1, 0),
                      radius=.042, rim_r=.0068, mat_key="black", teeth=28, spokes=4, spoke_mat="brass", hub_r=.011, hub_len=.012)
    c.animated_specs.append(("RudderTrimWheel", list(c.group.objects)[rud_s:], (0.0, 4.776, 0.655), None))

    gear_s = len(c.group.objects)
    c.rod("Landing gear lever", (-0.108, 4.960, 0.730), (-0.128, 4.990, 0.790), .0050, "steel", 12)
    c.disk("Landing gear wheel knob", (-0.130, 4.994, 0.794), .015, .010, "rubber", 20, (1, 0, 0))
    c.animated_specs.append(("GearLever", list(c.group.objects)[gear_s:], (-0.108, 4.960, 0.730), None))

    flap_s = len(c.group.objects)
    c.rod("Wing flap lever", (0.108, 4.940, 0.730), (0.128, 4.920, 0.785), .0048, "steel", 12)
    c.box("Wing flap airfoil knob", (0.130, 4.916, 0.788), (.024, .016, .008), "yellow", .002)
    c.animated_specs.append(("FlapLever", list(c.group.objects)[flap_s:], (0.108, 4.940, 0.730), None))

    # 2. CLEAN QUILTED PORT SIDEWALL BRACKETS (NO flat desk shelf! Hydraulic hand pump, fuel selector, A-12 oxygen)
    ox_p = min(hull_outer_x(yy, zz, hull_bvh) for yy in (4.50, 4.72, 4.96) for zz in (0.64, 0.72, 0.78)) - 0.042
    c.box("Port fuel selector bracket", (-ox_p + 0.022, 4.890, 0.725), (.042, .165, .085), "frame", .005)
    c.placard_side("FuelHyd", -ox_p + 0.045, 4.890, 0.748, 0.140, 0.140 / 3.6, normal_x=1.0)
    for dy, vcol in ((-0.042, "red"), (0.0, "yellow"), (0.042, "red")):
        c.disk("Port fuel selector knob", (-ox_p + 0.048, 4.890 + dy, 0.706), .015, .010, vcol, 16, (1, 0, 0))
    c.box("Port hydraulic hand pump body", (-ox_p + 0.020, 4.690, 0.695), (.038, .105, .048), "alloy", .004)
    c.rod("Port hydraulic pump handle", (-ox_p + 0.032, 4.690, 0.718), (-ox_p + 0.048, 4.655, 0.835), .0065, "steel", 12)
    c.knob_sculpted("Port hydraulic pump grip", -ox_p + 0.050, 4.650, 0.842, .010, .010, .014, "black")
    c.box("Port oxygen regulator bracket", (-ox_p + 0.022, 4.460, 0.735), (.042, .110, .072), "oxygen_blue", .006)
    c.disk("Port oxygen regulator knob", (-ox_p + 0.046, 4.460, 0.735), .015, .010, "green", 16, (1, 0, 0))

    # 3. STARBOARD QUILTED SIDEWALL HARDWARE (NO bulky hip BC-348 rack! Paired white-face Hydraulic & Brake gauges per nm_c47d photo!)
    ox_s = min(hull_outer_x(yy, zz, hull_bvh) for yy in (4.50, 4.74, 4.98) for zz in (0.68, 0.76, 0.83)) - 0.042
    c.box("Starboard hydraulic gauge box", (ox_s - 0.026, 4.845, 0.775), (.048, .215, .096), "frame", .005)
    c.instrument_side_x("StbdHydPress", ox_s - 0.044, 4.900, 0.775, 0.034, "Hydraulic", normal_x=-1.0)
    c.instrument_side_x("StbdBrakePress", ox_s - 0.044, 4.790, 0.775, 0.034, "BrakePress", normal_x=-1.0)
    c.box("Starboard command tuner box", (ox_s - 0.024, 4.620, 0.755), (.044, .145, .078), "black", .005)
    c.placard_side("Radio", ox_s - 0.048, 4.620, 0.778, 0.125, 0.125 / 4.2, normal_x=-1.0)
    for dy in (-0.038, 0.0, 0.038):
        c.disk("Starboard radio dial", (ox_s - 0.050, 4.620 + dy, 0.742), .012, .009, "frame", 14, (1, 0, 0))
    c.box("Starboard oxygen regulator", (ox_s - 0.022, 4.440, 0.735), (.042, .105, .070), "oxygen_blue", .006)
    c.disk("Starboard oxygen knob", (ox_s - 0.046, 4.440, 0.735), .015, .010, "green", 16, (1, 0, 0))


# ---------------------------------------------------------------------------
# Shadow Proxies & Main Entry
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: SkytrainShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    rings = []
    for yf in (4.06, 4.42, 4.80, 5.11, 5.37):
        ox_hi = hull_outer_x(yf, 0.90, hull_bvh) - 0.030
        ox_lo = hull_outer_x(yf, FLOOR_Z + 0.04, hull_bvh) - 0.030
        rings.append([(ox_hi, yf, 0.90), (ox_lo, yf, FLOOR_Z + 0.04), (-ox_lo, yf, FLOOR_Z + 0.04), (-ox_hi, yf, 0.90)])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [(-0.58, 0.77), (0.58, 0.77), (0.58, 1.00), (0.45, 1.06), (-0.45, 1.06), (-0.58, 1.00)], PANEL_Y + 0.012, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [(-0.68, 1.12), (-0.76, FLOOR_Z), (0.76, FLOOR_Z), (0.68, 1.12), (0.38, 1.46), (-0.38, 1.46)], AFT_BULKHEAD_Y + 0.008, .010, "frame", 0))


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="c47_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "c47_cockpit_atlas.png")
        subprocess.run(["python3", __file__, "--gen-maps-dir", str(tmp_dir), "--atlas-out", atlas_path], check=True)
        surface_maps = {
            key: (str(tmp_dir / f"{key}_alb.png"), str(tmp_dir / f"{key}_nrm.png"), str(tmp_dir / f"{key}_orm.png"))
            for key in ("crinkle", "green", "frame", "floor", "alloy", "leather", "rubber")
        }
        c = SkytrainShowcaseCockpit(atlas_path, surface_maps)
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
        generate_c47_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None)
    parser.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/c47/model/c47_lod0.glb"))
    parser.add_argument("--output", type=Path, default=Path("game/assets/aircraft/c47/model/c47_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
