"""Build the showcase Focke-Wulf Fw 190 A-8 Würger cockpit; see spec 0016.

Refitted directly to the Dec 8 exterior geometry (`fw190-a8_lod0.glb`:
`Canopy`, `CanopyHoodGlass`, `FuselageFront`, `FuselageCenter`, `FuselageRear`)
so the blown sliding hood glazing, angled armoured windscreen, forward cowl
deck bridge, sloped wrap-around consoles, aft head-armour/turtledeck, and lower
tub close cleanly with zero exterior skin penetration while preserving every
live node and material contract expected by `FighterCockpit.cs` (`Fit.Fw190`),
`art/aircraft/fw190-a8/cockpit_geometry.toml`, and `tools/cockpit_smoke_test.sh`.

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

# Support --gen-maps-dir under system python3 (which has Pillow/numpy) before importing bpy.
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
    from gunsight_geometry import corner_ear  # noqa: E402
    from build_bf109_cockpit import (  # noqa: E402
        LUFTWAFFE_BEZEL_CODE,
        bezel_code_ring,
        cable_loom,
        corrugated_hose,
        knurled_handwheel,
        padded_roll,
        pull_handle,
        rounded_strut,
    )


# ---------------------------------------------------------------------------
# 2048x2048 Showcase Luftwaffe Fw 190 A-8 Dial & Placard Atlas (7x7 @ 292 px)
# Calibrated 1:1 to FighterCockpit.cs Fit.Fw190 instrument sweeps.
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "fw190-a8"
ART_PX = 512

# (title, unit, marks, angles_cw_from_12, minor_divisions)
FW190_DIALS: dict[str, tuple] = {
    # FighterCockpit.cs Fit.Fw190: Linear(ias * 3.6, 0, 900, 0, 432) -> 48 deg per 100 km/h
    "Airspeed": (
        "FAHRT", "km/h",
        (0, 100, 200, 300, 400, 500, 600, 700, 750, 800, 900),
        (0, 48, 96, 144, 192, 240, 288, 336, 360, 384, 432),
        4,
    ),
    "Horizon": ("", "", (), (), 1),
    "Altitude": ("HÖHE", "100 m", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "km", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("", "", (), (), 1),
    "Climb": (
        "STEIGT/SINKT", "m/s",
        (30, 20, 10, 5, 0, 5, 10, 20, 30),
        (-139, -107, -71, -43, 0, 43, 71, 107, 139),
        2,
    ),
    # FighterCockpit.cs Fit.Fw190: Linear(rpm, 500, 3000, -135, 135)
    "Rpm": ("DREHZAHL", "U/min x100", (5, 10, 15, 20, 25, 30), (-135, -81, -27, 27, 81, 135), 5),
    # FighterCockpit.cs Fit.Fw190: Linear(ata, 0.6, 1.8, -135, 135)
    "Boost": ("LADEDRUCK", "ata", ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6", "1.8"), tuple(range(-135, 136, 45)), 4),
    # FighterCockpit.cs Fit.Fw190: Linear(oilC, 0, 130, -135, 135)
    "OilTemp": (
        "ÖLTEMPERATUR", "°C",
        (0, 20, 40, 60, 80, 100, 120, 130),
        tuple(-135.0 + 270.0 * v / 130.0 for v in (0, 20, 40, 60, 80, 100, 120, 130)),
        2,
    ),
    "Fuel": (
        "KRAFTSTOFF", "Liter",
        (0, 50, 100, 150, 200, 232),
        tuple(-135.0 + 270.0 * v / 232.0 for v in (0, 50, 100, 150, 200, 232)),
        5,
    ),
    "Pressure": ("ÖL / KRAFTST.", "kg/cm²", (0, 3, 6, 9, 12, 15), (-135, -81, -27, 27, 81, 135), 3),
    "PropPitch": ("LUFTSCHRAUBE", "12-6", tuple(range(1, 13)), tuple(range(30, 361, 30)), 2),
    "OxygenFlow": ("SAUERSTOFF FLOW", "DURCHFLUSS", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "O", 12, 15, "S", 21, 24, "W", 30, 33), tuple(range(0, 360, 30)), 3),
    "Oxygen": ("SAUERSTOFF", "kg/cm²", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "Clock": ("BORDUHR", "Bo-Uk 1", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "Homing": ("AFN 2", "PEILANZEIGER", (), (), 1),
}

FW190_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(360, 432, (196, 46, 36))],
    "Rpm": [(-27, 54, (64, 154, 72)), (54, 92, (206, 162, 52)), (92, 135, (196, 46, 36))],
    "Boost": [(23, 64, (206, 162, 52)), (64, 135, (196, 46, 36))],
    "OilTemp": [(30, 78, (64, 154, 72)), (78, 104, (206, 162, 52)), (104, 135, (196, 46, 36))],
    "Fuel": [(-135, -92, (196, 46, 36))],
    "Oxygen": [(-135, -80, (196, 46, 36)), (-45, 135, (56, 136, 186))],
}

FL_CODES: dict[str, str] = {
    "Airspeed": "Fl.22234",
    "Altitude": "Fl.22320",
    "Climb": "Fl.22382",
    "Rpm": "Fl.22266",
    "Boost": "Fl.22371",
    "OilTemp": "Fl.20345",
    "Fuel": "Fl.20723",
    "Pressure": "Fl.20512",
    "PropPitch": "Fl.20366",
    "Oxygen": "Fl.30420",
}

# Clean German Luftwaffe Fw 190 A-8 placards: (line1, line2, aspect_w_over_h, style)
FW190_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Szkk": ("SZKK 4  —  SCHUSSZÄHLER", "2× MG 131   ·   4× MG 151/20", 6.2, "dark"),
    "Sight": ("REVI 16 B", "Fl. 52955", 2.78, "dark"),
    "Power": ("KOMMANDOGERÄT", "AUF  /  ZU  ·  NOTLEISTUNG", 3.4, "dark"),
    "Gear": ("FAHRWERK", "EIN   /   AUS", 3.6, "dark"),
    "Flap": ("LANDEKLAPPEN", "EIN  ·  START  ·  LAND", 3.8, "dark"),
    "Trim": ("HÖHENFLOSSE", "KOPF   /   SCHWANZ", 3.8, "dark"),
    "Electrical": ("BORDNETZ", "SELBSTSCHALTER", 3.6, "dark"),
    "Radio": ("FuG 16 ZY", "FERN  ·  NAH  ·  Y-PEIL", 4, "dark"),
    "Iff": ("FuG 25a", "KENNUNG  EIN / AUS", 3.83, "dark"),
    "Tank": ("KRAFTSTOFF", "VORN  /  HINTEN", 2.8, "yellow"),
    "OxygenValve": ("HÖHENATEMGERÄT", "SAUERSTOFF  AUF / ZU", 3.68, "blue"),
    "Magneto": ("ZÜNDUNG", "0 · M1 · M2 · M1+2", 2.8, "dark"),
    "Switches": ("WAFFEN  /  BELEUCHTUNG", "HAUPTSCH.  ·  DUNKEL / HELL", 4.91, "dark"),
    "Latch": ("HAUBEN-NOTABWURF", "ZIEHEN  ·  GEFAHR", 4.2, "red"),
    "CanopyCrank": ("KABINENHAUBE", "AUF   /   ZU", 3.82, "dark"),
    "Annunciator": ("FAHRWERK  /  KLAPPEN", "EIN  ·  START  ·  AUS", 4.0, "dark"),
    "Brandhahn": ("BRANDHAHN", "AUF  /  ZU", 2.8, "red"),
    "Notzug": ("NOTZUG FAHRWERK", "ZIEHEN", 3.2, "red"),
    "CounterBarIn": ("250", "MG 151", 0.45, "counter_bar"),
    "CounterBarOut": ("140", "AUSSEN", 0.45, "counter_bar"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(FW190_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(FW190_PLACARDS, len(ATLAS_SLOTS))})
assert len(ATLAS_SLOTS) <= ATLAS_COLS * ATLAS_COLS, f"Too many atlas slots: {len(ATLAS_SLOTS)}"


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


def generate_fw190_atlas(path: str) -> None:
    """Paint the 2048x2048 6x6 showcase Luftwaffe Fw 190 A-8 dial & placard atlas."""
    from PIL import Image, ImageDraw

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (22, 24, 26))
    fonts = {s: _load_pil_font(s) for s in (16, 18, 20, 24, 26, 28, 32, 36, 42, 48)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(FW190_DIALS.items()):
        rng = random.Random(idx * 131 + 37)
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
        ink = (234, 228, 184)
        muted = (164, 162, 138)
        label, unit, marks, angles, divisions = spec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(52, 56, 60), width=2)

        for a0, a1, col in FW190_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=9)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 190)), fill=ink, width=7)
            fsize = 36 if len(marks) <= 8 else 28
            draw.text(dial_pt(angle, 154), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock", "PropPitch"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle:
                    for k in range(1, divisions):
                        sub = angle + (end - angle) * k / divisions
                        is_half = (divisions % 2 == 0 and k == divisions // 2)
                        r_in = 198 if is_half else 207
                        draw.line((dial_pt(sub, 223), dial_pt(sub, r_in)),
                                  fill=ink if is_half else muted, width=4 if is_half else 3)

        if name not in {"Horizon", "Direction", "Compass", "AltitudeThousands", "Homing"}:
            for sx, sy in ((c - 28, c + 50), (c + 28, c + 50)):
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(46, 50, 54), outline=(82, 86, 90), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(16, 18, 20), width=2)

        if label:
            f_lbl = fonts[24 if len(label) > 11 else 32]
            draw.text((c, 186 if name != "Homing" else 84), label, font=f_lbl, fill=ink, anchor="mm")
        if unit:
            draw.text((c, 328 if name != "Homing" else 426), unit, font=fonts[20 if len(unit) > 10 else 24],
                      fill=muted, anchor="mm")
        if name in FL_CODES and name != "Airspeed":
            draw.text((c, 392), FL_CODES[name], font=fonts[16], fill=(116, 120, 114), anchor="mm")
        elif name == "Airspeed":
            draw.text((c, 224), FL_CODES[name], font=fonts[16], fill=(116, 120, 114), anchor="mm")

        if name == "Horizon":
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                w = 6 if ang in (-30, 0, 30) else 4
                r_in = 184 if ang == 0 else 192
                draw.line((dial_pt(ang, 214), dial_pt(ang, r_in)), fill=ink, width=w)
            draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)
            # Lower slip-ball raceway under horizon ball
            draw.arc((112, 238, 400, 422), 48, 132, fill=(64, 68, 70), width=18)
            draw.arc((112, 238, 400, 422), 50, 130, fill=muted, width=5)
            for xx in (224, 288):
                draw.line((xx, 398, xx, 428), fill=ink, width=5)

        elif name == "OxygenFlow":
            draw.ellipse((c - 120, c - 120, c + 120, c + 120), fill=(26, 30, 34), outline=(88, 136, 172), width=6)
            draw.rectangle((c - 52, c - 16, c + 52, c + 16), fill=(224, 220, 192))

        elif name == "Turn":
            draw.arc((88, 168, 424, 372), 38, 142, fill=(64, 68, 70), width=20)
            draw.arc((88, 168, 424, 372), 39, 141, fill=muted, width=7)
            for xx in (214, 298):
                draw.line((xx, 332, xx, 376), fill=ink, width=6)
            for ang in (-45, -22.5, 0, 22.5, 45):
                r_in = 190 if ang in (-45, 0, 45) else 204
                draw.line((dial_pt(ang, 222), dial_pt(ang, r_in)), fill=ink, width=5)

        elif name == "Direction":
            draw.ellipse((c - 134, c - 134, c + 134, c + 134), fill=(26, 30, 34), outline=muted, width=4)
            draw.line((c, 126, c, 152), fill=ink, width=5)
            draw.polygon([(c, 108), (c - 9, 128), (c + 9, 128)], fill=ink)

        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(66, 72, 74), width=2)
            for ang in (0, 90, 180, 270):
                draw.line((dial_pt(ang, 126), dial_pt(ang, 48)), fill=(108, 114, 108), width=3)
            draw.line((dial_pt(0, 134), dial_pt(0, 42)), fill=(238, 226, 174), width=6)

        elif name == "Altitude":
            draw.rounded_rectangle((c + 56, c - 26, c + 144, c + 26), radius=8,
                                   fill=(36, 40, 42), outline=muted, width=3)
            draw.text((c + 100, c), "1013", font=fonts[20], fill=ink, anchor="mm")

        elif name == "Homing":
            # Authentic AFN 2 crossed-needle radio homing & distance indicator
            draw.ellipse((c - 128, c - 128, c + 128, c + 128), fill=(24, 28, 32), outline=muted, width=4)
            draw.ellipse((c - 30, c - 30, c + 30, c + 30), outline=ink, width=3)
            for off in (-76, -38, 38, 76):
                draw.line((c + off, c - 12, c + off, c + 12), fill=muted, width=3)
                draw.line((c - 12, c + off, c + 12, c + off), fill=muted, width=3)
            # Crossed luminous needles (vertical course needle + horizontal signal strength needle)
            draw.line((c + 8, c - 118, c + 8, c + 118), fill=ink, width=6)
            draw.line((c - 118, c - 10, c + 118, c - 10), fill=(214, 186, 110), width=5)
            # Lower red/amber beacon lamp
            draw.ellipse((c - 12, c + 94, c + 12, c + 118), fill=(122, 34, 28), outline=muted, width=2)

        elif name in {"Pressure", "PropPitch", "Oxygen", "Clock"}:
            if name == "Pressure":
                # Dual oil / fuel pressure needles (authentic Fw 190 Kombigerät)
                for ang_p, col_p in ((22.0, ink), (-38.0, (220, 186, 86))):
                    px1, py1 = dial_pt(ang_p, 174)
                    px0, py0 = dial_pt(ang_p + 180, 34)
                    draw.line((px0, py0, px1, py1), fill=col_p, width=7)
                draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 40), outline=ink, width=3)
            elif name == "PropPitch":
                # Clock-style VDM prop pitch indicator (hour + minute hands at ~10:30 cruise pitch)
                hx1, hy1 = dial_pt(308.0, 128)
                mx1, my1 = dial_pt(195.0, 174)
                draw.line((c, c, hx1, hy1), fill=ink, width=10)
                draw.line((c, c, mx1, my1), fill=ink, width=6)
                draw.ellipse((c - 15, c - 15, c + 15, c + 15), fill=(36, 38, 40), outline=ink, width=3)
            else:
                ang_park = {"Oxygen": 42.0, "Clock": 312.0}[name]
                px1, py1 = dial_pt(ang_park, 176)
                px0, py0 = dial_pt(ang_park + 180, 36)
                draw.line((px0, py0, px1, py1), fill=ink, width=8)
                draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 40), outline=ink, width=3)
                if name == "Clock":
                    mx1, my1 = dial_pt(56.0, 146)
                    draw.line((c, c, mx1, my1), fill=ink, width=6)
                    draw.ellipse((c - 56, c + 36, c + 56, c + 148), outline=muted, width=3)
                    draw.line((c, c + 92, c + 24, c + 64), fill=ink, width=4)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    # Render placards in true aspect ratio inside a virtual strip so UV mapping is 1:1 un-stretched
    from cockpit_card_audit import WIDE_STRIP_ASPECT, fit_font, letterbox_square, strip_size, wide_strip

    for name, (l1, l2, aspect, style) in FW190_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        if style == "counter_bar":
            strip = Image.new("RGB", (w_px, h_px), (20, 22, 24))
            d = ImageDraw.Draw(strip)
            d.rectangle((4, 4, w_px - 4, h_px - 4), fill=(18, 20, 22), outline=(88, 92, 96), width=3)
            # Mechanical SZKK 4 vertical white indicator bar with recessed slit scale
            slot_x0, slot_x1 = int(w_px * 0.30), int(w_px * 0.70)
            slot_y0, slot_y1 = int(h_px * 0.12), int(h_px * 0.76)
            d.rectangle((slot_x0, slot_y0, slot_x1, slot_y1), fill=(10, 12, 14), outline=(72, 76, 80), width=2)
            for t in range(5):
                ty = int(slot_y0 + (slot_y1 - slot_y0) * t / 4.0)
                d.line((int(w_px * 0.16), ty, slot_x0 - 3, ty), fill=(186, 182, 156), width=2)
            # Moving white mechanical indicator tab near full-ammo top position
            bar_y0 = int(slot_y0 + (slot_y1 - slot_y0) * 0.16)
            d.rectangle((slot_x0 + 3, bar_y0, slot_x1 - 3, slot_y1 - 3), fill=(224, 220, 194))
            d.text((w_px * 0.5, h_px * 0.89), l1, font=_load_pil_font(max(12, int(h_px * 0.11))),
                   fill=(178, 176, 156), anchor="mm")
        else:
            bg_map = {
                "dark": (32, 35, 38),
                "red": (118, 26, 22),
                "yellow": (146, 108, 26),
                "blue": (32, 66, 94),
            }
            fg_map = {
                "dark": ((214, 210, 192), (160, 162, 154), (86, 90, 94)),
                "red": ((236, 228, 216), (212, 194, 184), (176, 146, 138)),
                "yellow": ((22, 22, 20), (42, 38, 26), (72, 64, 42)),
                "blue": ((226, 232, 238), (182, 204, 220), (124, 148, 168)),
            }
            bg = bg_map[style]
            fg1, fg2, brd = fg_map[style]
            strip = Image.new("RGB", (w_px, h_px), bg)
            d = ImageDraw.Draw(strip)
            d.rounded_rectangle((8, 8, w_px - 8, h_px - 8), radius=12, outline=brd, width=5)
            for rx, ry in ((24, 24), (w_px - 24, 24), (24, h_px - 24), (w_px - 24, h_px - 24)):
                d.ellipse((rx - 7, ry - 7, rx + 7, ry + 7), fill=brd, outline=(18, 20, 22), width=2)
            f1 = fit_font(_load_pil_font, d, l1, max(20, int(h_px * 0.35)), w_px - 88)
            f2 = fit_font(_load_pil_font, d, l2, max(15, int(h_px * 0.23)), w_px - 88)
            d.text((w_px * 0.5, h_px * 0.33), l1, font=f1, fill=fg1, anchor="mm")
            d.line((40, h_px * 0.56, w_px - 40, h_px * 0.56), fill=brd, width=3)
            d.text((w_px * 0.5, h_px * 0.77), l2, font=f2, fill=fg2, anchor="mm")
        if aspect >= WIDE_STRIP_ASPECT:
            strip = wide_strip(_load_pil_font, (w_px, h_px), l1, l2, strip.getpixel((0, 0)), fg1, brd)
        paste_tile(slot, letterbox_square(strip, strip.getpixel((0, 0))))

    atlas.save(path)


def generate_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize seamless 512x512 procedural RLM 66 crinkle, metal, frame, and rubber PBR maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(1908)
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

    # 1. RLM 66 Matte Crinkle-Enamel Panel (lifted slightly so detail holds cleanly in cockpit shadow)
    crinkle_h = 0.55 * _tile_noise(160) + 0.35 * _tile_noise(96) + 0.20 * _tile_noise(32)
    crinkle_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_albedo[..., 0] = np.clip(58 + crinkle_h * 22, 34, 84)
    crinkle_albedo[..., 1] = np.clip(63 + crinkle_h * 22, 38, 88)
    crinkle_albedo[..., 2] = np.clip(68 + crinkle_h * 24, 42, 94)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.2)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(174 + crinkle_h * 30, 132, 224)
    crinkle_orm[..., 2] = 18

    # 2. RLM 66 Sprayed Aluminum Tub / Sidewalls
    metal_h = 0.24 * _tile_noise(128) + 0.46 * _tile_noise(32) + 0.30 * _tile_noise(12)
    metal_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    metal_albedo[..., 0] = np.clip(58 + metal_h * 18, 36, 84)
    metal_albedo[..., 1] = np.clip(64 + metal_h * 18, 40, 88)
    metal_albedo[..., 2] = np.clip(70 + metal_h * 20, 44, 94)
    metal_nrm = _height_to_normal(metal_h, 1.35)
    metal_orm = np.zeros((n, n, 3), dtype=np.uint8)
    metal_orm[..., 0] = 255
    metal_orm[..., 1] = np.clip(148 + metal_h * 26, 110, 196)
    metal_orm[..., 2] = 38

    # 3. RLM 66 Satin Structural Frame / Hardware (#42484e)
    frame_h = 0.22 * _tile_noise(96) + 0.40 * _tile_noise(24)
    frame_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    frame_albedo[..., 0] = np.clip(66 + frame_h * 20, 42, 94)
    frame_albedo[..., 1] = np.clip(72 + frame_h * 20, 46, 98)
    frame_albedo[..., 2] = np.clip(78 + frame_h * 22, 52, 106)
    frame_nrm = _height_to_normal(frame_h, 1.15)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(118 + frame_h * 24, 86, 166)
    frame_orm[..., 2] = 68

    # 4. Ribbed Matte Black Rubber (boot, seals, oxygen hose, crash pads)
    yy = np.linspace(0, math.tau * 32.0, n, endpoint=False, dtype=np.float32)[:, None]
    rib_wave = np.sin(yy) * np.ones((1, n), dtype=np.float32) * 0.42
    rubber_h = rib_wave + 0.32 * _tile_noise(140) + 0.16 * _tile_noise(48)
    rubber_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    rubber_albedo[..., 0] = np.clip(28 + rubber_h * 12, 14, 46)
    rubber_albedo[..., 1] = np.clip(30 + rubber_h * 12, 15, 48)
    rubber_albedo[..., 2] = np.clip(31 + rubber_h * 12, 16, 50)
    rubber_nrm = _height_to_normal(rubber_h, 2.4)
    rubber_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rubber_orm[..., 0] = 255
    rubber_orm[..., 1] = np.clip(212 + rubber_h * 18, 178, 240)
    rubber_orm[..., 2] = 4

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_albedo, crinkle_nrm, crinkle_orm),
        ("metal", metal_albedo, metal_nrm, metal_orm),
        ("frame", frame_albedo, frame_nrm, frame_orm),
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
# Exterior LOD0 BVH Extraction (Canopy, CanopyHoodGlass, FuselageFront/Center/Rear)
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import fw190-a8_lod0.glb once to extract exact BVHs for zero-clip fit."""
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
        "hood_bvh": make_bvh(("CanopyHoodGlass",)),
        "canopy_bvh": make_bvh(("Canopy", "CanopyHoodGlass")),
        "fuselage_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear")),
        "hull_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear", "Canopy", "CanopyHoodGlass")),
    }


def snap_to_bvh(pt, bvh: BVHTree) -> Vector:
    loc, _, _, _ = bvh.find_nearest(Vector(pt))
    return Vector(loc) if loc is not None else Vector(pt)


def canopy_sill_z(y: float) -> float:
    """Exterior canopy bottom edge z along fuselage cutout."""
    if y <= 0.40:
        # Linear from (y=-0.88, z=0.467) to (y=+0.40, z=0.432)
        t = max(0.0, min(1.0, (y - (-0.88)) / 1.28))
        return 0.467 * (1.0 - t) + 0.432 * t
    # Windscreen sill rises smoothly from (y=0.40, z=0.432) to (y=0.84, z=0.655)
    t = max(0.0, min(1.0, (y - 0.40) / 0.44))
    return 0.432 + 0.223 * (t ** 1.25)


def sample_canopy_ring(y: float, bvh: BVHTree, count: int = 49) -> list[tuple[float, float, float]]:
    """Sample symmetric starboard-to-port cross-section on CanopyHoodGlass or Canopy."""
    z0 = canopy_sill_z(y)
    origin = Vector((0.0, y, z0 + 0.015))
    ring: list[Vector] = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        if i == 0:
            p = snap_to_bvh((0.31, y, z0 + 0.004), bvh)
            ring.append(Vector((abs(p.x), y, p.z)))
            continue
        if i == count - 1:
            p = snap_to_bvh((-0.31, y, z0 + 0.004), bvh)
            ring.append(Vector((-abs(p.x), y, p.z)))
            continue
        direction = Vector((math.cos(theta), 0.0, math.sin(theta))).normalized()
        hit, _, _, _ = bvh.ray_cast(origin, direction, 1.0)
        if hit is not None:
            ring.append(Vector((hit.x, y, hit.z)))
        else:
            p = snap_to_bvh(origin + direction * 0.30, bvh)
            ring.append(Vector((p.x, y, p.z)))

    half = count // 2
    sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * count
    for i in range(half):
        a, b = ring[i], ring[count - 1 - i]
        x = 0.5 * (abs(a.x) + abs(b.x))
        z = 0.5 * (a.z + b.z)
        p_pos = snap_to_bvh((x, y, z), bvh)
        sym[i] = (abs(p_pos.x), y, p_pos.z)
        sym[count - 1 - i] = (-abs(p_pos.x), y, p_pos.z)
    mid = snap_to_bvh((0.0, y, ring[half].z), bvh)
    sym[half] = (0.0, y, mid.z)
    return sym


def fuselage_outer_x(y: float, z: float, fuse_bvh: BVHTree) -> float:
    """Measure exact half-width of the exterior fuselage at (y, z)."""
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((1.2, y, z)), Vector((-1.0, 0.0, 0.0)), 1.6)
    if hit is not None:
        return abs(hit.x)
    loc, _, _, _ = fuse_bvh.find_nearest(Vector((0.40, y, z)))
    return abs(loc.x) if loc is not None else 0.36


def fuselage_top_z(x: float, y: float, fuse_bvh: BVHTree) -> float | None:
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((x, y, 1.2)), Vector((0.0, 0.0, -1.0)), 1.4)
    return float(hit.z) if hit is not None else None


# ---------------------------------------------------------------------------
# Showcase Cockpit Builder Context
# ---------------------------------------------------------------------------


class Fw190ShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
        reset_scene()
        self.group = new_collection("HeroCockpit")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.atlas_objects: set[bpy.types.Object] = set()
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float]]] = []
        self.cards = CardRegistry()
        self.slots = ATLAS_SLOTS

        crinkle_alb, crinkle_nrm, crinkle_orm = surface_maps["crinkle"]
        metal_alb, metal_nrm, metal_orm = surface_maps["metal"]
        frame_alb, frame_nrm, frame_orm = surface_maps["frame"]
        rubber_alb, rubber_nrm, rubber_orm = surface_maps["rubber"]

        # Deliberately avoid the 9 legacy SetFinishes keys so Godot preserves our
        # procedural RLM 66 textures/normals/ORM + vertex ContactAO while matching
        # cockpit_geometry.toml globs (*Crackle*, *Blind*, *Frame*).
        panel_mat = image_material("Fw190PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("Fw190BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        tub_mat = image_material("Fw190Rlm66Tub", metal_alb, metal_nrm, uv_scale=2.2, orm_path=metal_orm)
        frame_mat = image_material("Fw190Rlm66Frame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        rubber_mat = image_material("Fw190RibbedRubber", rubber_alb, rubber_nrm, uv_scale=5.0, orm_path=rubber_orm)
        # Console top dark satin RLM 66 (does NOT match *Crackle*/*Blind* so panel normal check stays purely on main panels!)
        console_mat = image_material("Fw190ConsoleEnamel", crinkle_alb, crinkle_nrm, uv_scale=4.0, orm_path=crinkle_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "console": console_mat,
            "paint": tub_mat,
            "frame": frame_mat,
            "flange": material("Fw190Rlm66FrameFlange", (.025, .029, .033), .42, .28),
            "black": material("Fw190Bakelite", (.020, .018, .017), .36, .02),
            "steel": material("Fw190Steel", (.24, .25, .24), .34, .82),
            "alloy": material("Fw190Alloy", (.42, .44, .42), .30, .86),
            "zinc": material("Fw190Fasteners", (.26, .27, .24), .42, .68),
            "brass": material("Fw190Brass", (.38, .24, .075), .36, .82),
            "copper": material("Fw190Copper", (.44, .19, .09), .38, .80),
            "oxide": material("Fw190BrownPrimer", (.155, .065, .042), .54, .22),
            "red": material("Fw190Red", (.42, .034, .020), .40, .05),
            "yellow": material("Fw190Yellow", (.72, .42, .028), .44, .02),
            "green": material("Fw190Green", (.05, .30, .12), .42, .04),
            "blue": material("Fw190SlateBlue", (.045, .085, .115), .48, .18),
            "armour_edge": material("Fw190ArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "refl_edge": material("Fw190ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "sun_filter": material("Fw190SunFilterGlass", (.08, .34, .12), .08, .05, alpha=.34, double_sided=True),
            "leather": material("Fw190Leather", (.048, .034, .024), .76, .0),
            # Matte dark saddle-brown crash-pad hide (avoids glossy bright orange).
            "tan": material("Fw190CrashPadHide", (.112, .064, .034), .82, .0),
            "webbing": material("Fw190Webbing", (.28, .23, .13), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("Fw190Needle", (.82, .78, .58), .52, .04),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("Fw190DialAtlas", atlas_path, roughness=.66, metallic=.04),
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
        spec = FW190_PLACARDS.get(slot_key)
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

    def screw(self, p, r: float = .0034, axis=(0, -1, 0), mat_key: str = "zinc"):
        self.disk("Screw head", p, r, .0024, mat_key, 8, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.825, .38, .32))).normalized()
        center = Vector(p) + n * .0013
        self.rod("Recessed slot", center - along * r * .62, center + along * r * .62, .00042, "black", 4)

    def rivet(self, name: str, p, normal, radius: float = .0024, mat_key: str = "zinc"):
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

    def skin(self, name: str, rings, mat_key: str, thickness: float = 0.0, smooth: bool = True,
             offset: float = 0.0):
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
            mod.thickness, mod.offset = thickness, offset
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
        self.box(f"{key} backing", (x, y + .0025, z), (w + .003, .0035, h + .003), "frame", .0008,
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

    def placard_console(
        self,
        key: str,
        x: float,
        y: float,
        z: float,
        w_read: float,
        h_read: float,
        side: int,
        slope_deg: float = 0.0,
        along_y: bool = False,
    ):
        """Place an upright, un-stretched placard on a sloped horizontal console.

        If `along_y=False`: text reads across the console width (X axis, facing pilot seated aft).
        If `along_y=True`: text reads along the console length (Y axis), upright when looking
        down at the port (`side=-1`) or starboard (`side=+1`) console from the pilot eye.
        """
        cs, ss = math.cos(math.radians(slope_deg)), math.sin(math.radians(slope_deg))
        # Local surface normal tilts inward toward pilot (-side in X, +Z)
        n_vec = Vector((-side * ss, 0.0, cs)).normalized()
        # Local X-across vector (pointing outboard -> inboard or left -> right)
        e_x = Vector((cs, 0.0, side * ss)).normalized()
        e_y = Vector((0.0, 1.0, 0.0))

        if along_y:
            if side < 0:
                # Port console viewed from +X looking toward -X: right=+Y, up=-X(outboard)
                u_dir = e_y
                v_dir = -e_x
            else:
                # Starboard console viewed from -X looking toward +X: right=-Y, up=+X(outboard)
                u_dir = -e_y
                v_dir = e_x
            bx_w, by_w = h_read + .004, w_read + .004
        else:
            # Reading left-to-right along +X, bottom-to-top along +Y
            u_dir = e_x
            v_dir = e_y
            bx_w, by_w = w_read + .004, h_read + .004

        ctr = Vector((x, y, z))
        # Painted RLM 66 backing plate tucked right underneath badge
        rot_y = -side * math.radians(slope_deg)
        self.box(f"{key} backing", tuple(ctr - n_vec * .0016), (bx_w, by_w, .0032), "frame", .0007,
                 rotation=(0.0, rot_y, 0.0))
        hw, hh = w_read * 0.5, h_read * 0.5
        face_ctr = ctr + n_vec * .0008
        pts = [
            tuple(face_ctr - u_dir * hw - v_dir * hh),
            tuple(face_ctr + u_dir * hw - v_dir * hh),
            tuple(face_ctr + u_dir * hw + v_dir * hh),
            tuple(face_ctr - u_dir * hw + v_dir * hh),
        ]
        return self.badge(f"{key} label", pts, key=key)

    def placard_side(self, key: str, x: float, y: float, z: float, len_y: float, h_z: float, normal_x: float = 1.0):
        nx = 1.0 if normal_x >= 0 else -1.0
        self.box(f"{key} plate", (x - nx * .0022, y, z), (.0036, len_y + .003, h_z + .003), "frame", .0008)
        hy, hz = len_y * 0.5, h_z * 0.5
        if nx > 0:
            # Port wall (facing +X): looking port (-X), screen right is forward (+Y)
            pts = [(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
        else:
            # Starboard wall (facing -X): looking starboard (+X), screen right is aft (-Y)
            pts = [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)]
        return self.badge(f"{key} label", pts, key=key)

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
        for i, (x, _, z) in enumerate(verts):
            u, v = .5 + .5 * x / r, .5 + .5 * z / r
            uv[i].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def face_oriented(self, name: str, ctr, r: float, normal_vec, up_vec, tile: str):
        """Circular dial face oriented arbitrarily (e.g. tilted console clock or oxygen gauge)."""
        n = Vector(normal_vec).normalized()
        up = Vector(up_vec)
        up = (up - n * up.dot(n)).normalized()
        right = up.cross(n).normalized()
        # Ensure +right is clockwise right when looking against n
        if right.cross(up).dot(n) < 0:
            right = -right
        c_v = Vector(ctr)
        segs = 32
        verts = [
            tuple(c_v + (right * math.cos(math.tau * i / segs) + up * math.sin(math.tau * i / segs)) * r)
            for i in range(segs)
        ]
        obj = self.card(name, verts, [tuple(range(segs))], "dial")
        uv = obj.data.uv_layers.new().data
        for i in range(segs):
            a = math.tau * i / segs
            uv[i].uv = self.uv(tile, .5 + .5 * math.cos(a), .5 + .5 * math.sin(a))
        self.atlas_objects.add(obj)
        return obj

    def needle(self, name: str, xyz, r: float, width: float = .0017):
        outline = [(-width, -.22 * r), (width, -.22 * r), (width, .54 * r),
                   (0, .93 * r), (-width, .54 * r)]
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

    def instrument(self, name: str, x: float, y: float, z: float, r: float, action: str | None = None):
        # Sculpted bezel: back flange, rounded shoulder, painted face band, crest and a
        # chamfered inner lip stepping 10.5 mm down to the dial (IL-2 study Pillar 2).
        profile = [
            (1.14, .004), (1.14, -.004), (1.11, -.0095), (1.075, -.0128),
            (1.00, -.0140), (.965, -.0145), (.925, -.0112), (.905, -.0060), (.89, -.002),
        ]
        n = 40
        verts = [(x + vx, yy, z + vz) for rr, off in profile for vx, yy, vz in self.circle(rr * r, y + off, n)]
        obj = self.mesh(
            f"{name} bezel",
            verts,
            [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
             for i in range(len(profile) - 1) for j in range(n)],
            "black",
            True,
            split_deg=50.0,
        )
        obj.data.materials.append(self.mat["steel"])
        # Worn bright edge on the crest and the chamfered inner lip only.
        for poly in list(obj.data.polygons)[5 * n:7 * n]:
            poly.material_index = 1
        code = LUFTWAFFE_BEZEL_CODE.get(name)
        if code is not None and code in self.mat:
            bezel_code_ring(self, name, x, y - .0134, z, r, code)
        self.face(f"{name} dial", (x, y - .004, z), .95 * r, name)
        self.covers.append(self.face(f"{name} glass", (x, y - .0155, z), .90 * r))
        # 4 flush slotted mounting screws in the square flange corners (clear of the bezel)
        for dx in (-.87, .87):
            for dz in (-.87, .87):
                self.screw((x + dx * r, y - .0036, z + dz * r), .0022)
        if action == "horizon":
            self.live.append(self.face("HorizonBall", (x, y - .008, z), .77 * r))
            # Scalloped Luftwaffe horizon caging tabs & bottom-right pull caging knob
            for a_tab in (45, 135, 225, 315):
                ra = math.radians(a_tab)
                self.box("Horizon bezel tab", (x + math.cos(ra) * 1.03 * r, y - .011, z + math.sin(ra) * 1.03 * r),
                         (.0065, .005, .0065), "frame", .0012, rotation=(0.0, ra, 0.0))
            self.disk("Horizon caging knob", (x + .84 * r, y - .012, z - .84 * r), .0052, .007, "black", 14)
        elif action == "card":
            self.live.append(self.face("DirectionCard", (x, y - .008, z), .78 * r, "Compass"))
            self.box("Lubber index", (x, y - .012, z + r * .68), (.0022, .003, .010), "ink", .0004)
            # Centered white twin-wing airplane lubber silhouette over rotating compass card
            ly = y - .0115
            self.box("Direction aircraft fuselage", (x, ly, z + .001), (.0028, .0018, .024 * r / .042), "ink", .0003)
            self.box("Direction aircraft wings", (x, ly, z + .003), (.024 * r / .042, .0018, .0032), "ink", .0003)
            self.box("Direction aircraft tail", (x, ly, z - .008), (.011 * r / .042, .0018, .0024), "ink", .0003)
        elif action:
            self.needle("Needle" + name, (x, y - .010, z), .90 * r)
            self.disk("Pointer boss", (x, y - .012, z), .0038, .0024, "black", 14)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Fw190DialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "Fw190DialAtlas") -> None:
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

        animated_nodes: list[bpy.types.Object] = []
        for node_name, parts, pivot in self.animated_specs:
            pivot_vec = Vector(pivot)
            for p_obj in parts:
                if not p_obj.matrix_world.is_identity:
                    p_obj.data.transform(p_obj.matrix_world)
                    p_obj.matrix_world = Matrix.Identity(4)
            joined = join_cockpit_meshes(node_name, parts, self.group)
            joined.data.name = node_name
            bpy.context.view_layer.objects.active = joined
            for mod in list(joined.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
            mw = joined.matrix_world.copy()
            for v in joined.data.vertices:
                v.co = (mw @ v.co) - pivot_vec
            joined.matrix_world.identity()
            joined.location = pivot_vec
            self._assign_cubic_uvs(joined)
            self.live.append(joined)
            animated_nodes.append(joined)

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
        for anim_obj in animated_nodes:
            bake_contact_ao(anim_obj)
            self._bake_vertex_ao(anim_obj)

        triangles = 0
        surfaces = 0
        for obj in self.group.objects:
            obj.data.calc_loop_triangles()
            triangles += len(obj.data.loop_triangles)
            surfaces += len(obj.data.materials)
        print(f"Cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Tub, Floor, Forward Cowl Bridge, Aft Deck, Seat, KG 13B Stick & Fw Pedals
# ---------------------------------------------------------------------------


def build_tub(c: Fw190ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh = ext["canopy_bvh"]

    # Span y in [-0.855, +0.752] strictly inside FuselageCenter & cockpit bay -> 0 skin penetration!
    ys = [-0.855 + i * (0.752 - (-0.855)) / 42 for i in range(43)]

    def tub_wall_x(y: float, z: float, inset: float = 0.015) -> float:
        ox = fuselage_outer_x(y, max(-0.20, min(0.55, z)), fuse_bvh)
        # Clamp exterior radius BEFORE subtracting inset so internal ribs/looms stay strictly inside liner
        return max(0.06, min(0.360, ox) - inset)

    def tub_ring(y: float) -> list[tuple[float, float, float]]:
        z_top = canopy_sill_z(y) + 0.004
        # Keep top edge tucked inside both fuselage and canopy sill
        zs = [-0.14, -0.08, 0.02, 0.12, 0.22, 0.31, 0.38, min(0.425, z_top - 0.012), z_top]
        sb = [(0.0, y, -0.155)]
        for z in zs:
            inset = 0.016 if (y < -0.78 or y > 0.68) else 0.014
            x = tub_wall_x(y, z, inset=inset)
            if z >= z_top - 0.016:
                # Pull top lip cleanly under the canopy sill rail (~0.300..0.310)
                can_x = abs(snap_to_bvh((0.31, y, z_top), canopy_bvh).x)
                x = min(x, can_x + 0.004)
            sb.append((x, y, z))
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        return port + sb

    rings = [tub_ring(y) for y in ys]
    c.skin("Continuous formed cockpit liner", rings, "paint", thickness=0.005, smooth=True)

    # Aft fuselage bulkhead sealing rear of cockpit bay (forward firewall built full-height below cowl deck)
    aft_ring = tub_ring(-0.850)
    c.plate("Aft cabin bulkhead", [(p[0] * 0.98, p[2]) for p in aft_ring], -0.850, .014, "paint", .002)

    # Cockpit floor pan at Z = -0.075 extending cleanly past forward firewall (y=0.752) -> 0 footwell slit!
    floor_rings = []
    for y in ys[1:]:
        w = max(0.24, tub_wall_x(y, -0.075, inset=0.014))
        floor_rings.append([(-w, y, -0.078), (0.0, y, -0.082), (w, y, -0.078)])
    c.skin("Cockpit floor pan", floor_rings, "paint", thickness=0.006, smooth=False)

    # Central heelboard tunnel & anti-slip ribbed footplates
    c.box("Heelboard", (0.0, .285, -.068), (.420, .560, .026), "frame", .006)
    for side in (-1, 1):
        c.box("Anti-slip footplate", (side * .138, .310, -.052), (.132, .480, .006), "frame", .0015)
        for i in range(9):
            c.box("Tread serration", (side * .138, .110 + i * .048, -.047), (.118, .010, .0035), "rubber", .0008)

    # Forward cowl deck bridge sealing top between instrument brow (y=0.532) and forward bay (y=0.752)
    # Stays strictly inside intrusion_box (y <= 0.752) and strictly below the exterior nose cowling contour!
    cowl_ys = [0.532, 0.586, 0.640, 0.695, 0.752]
    cowl_rings = []
    for cy in cowl_ys:
        z_sill = canopy_sill_z(cy)
        can_edge = snap_to_bvh((0.30, cy, z_sill + 0.01), canopy_bvh)
        half_w = min(abs(can_edge.x) - 0.004, tub_wall_x(cy, z_sill, inset=0.015))
        row = []
        for k in range(17):
            u = -1.0 + 2.0 * k / 16.0
            cx = u * half_w
            crown = min(0.686, 0.678 + (cy - 0.532) * 0.036)
            cz = z_sill + (crown - z_sill) * (1.0 - u * u) ** 0.52
            ft = fuselage_top_z(cx, 0.844, fuse_bvh)
            if ft is not None and ft > 0.50:
                cz = min(cz, ft - 0.006)
            h_can, _, _, _ = canopy_bvh.ray_cast(Vector((cx, cy, 0.35)), Vector((0.0, 0.0, 1.0)), 1.0)
            if h_can is not None:
                cz = min(cz, h_can.z - 0.008)
            row.append((cx, cy, cz))
        cowl_rings.append(row)
    c.skin("Forward cowl deck bridge", cowl_rings, "paint", thickness=0.006, smooth=True)

    # Full-height watertight forward firewall bulkhead at y = 0.736 (floor pan -> sidewalls -> cowl deck)
    fw_y = 0.736
    fw_side = [
        (tub_wall_x(fw_y, z, inset=0.014), z)
        for z in (-0.088, 0.02, 0.14, 0.26, 0.36, canopy_sill_z(fw_y) + 0.002)
    ]
    fw_top = [(p[0], p[2] + 0.004) for p in reversed(cowl_rings[-1])]
    fw_port = [(-x, z) for x, z in reversed(fw_side)]
    c.plate("Forward footwell firewall", [(0.0, -0.088)] + fw_side + fw_top + fw_port, fw_y, .016, "frame", .002)

    # Upper structural bulkhead baffle behind panel/Spant 3 (y=0.592, Z >= 0.24 clear of pedals) sealing brow voids
    bf_y = 0.592
    bf_side = [
        (tub_wall_x(bf_y, z, inset=0.014), z)
        for z in (0.24, 0.34, canopy_sill_z(bf_y) + 0.002)
    ]
    bf_top = [(p[0], p[2] + 0.003) for p in reversed(cowl_rings[1])]
    bf_port = [(-x, z) for x, z in reversed(bf_side)]
    c.plate("Panel rear baffle", [(0.0, 0.24)] + bf_side + bf_top + bf_port, bf_y, .010, "paint", .002)

    # Aft turtledeck shelf bridging behind shifted seat/head armour (y=-0.30..-0.855) cleanly under FuselageRear
    aft_ys = [-0.855, -0.715, -0.560, -0.415, -0.300]
    aft_rings = []
    for ay in aft_ys:
        z_sill = canopy_sill_z(ay)
        half_w = min(abs(snap_to_bvh((0.30, ay, z_sill), canopy_bvh).x) - 0.004, tub_wall_x(ay, z_sill, inset=0.014))
        row = []
        for k in range(15):
            u = -1.0 + 2.0 * k / 14.0
            ax = u * half_w
            ft = fuselage_top_z(ax, ay, fuse_bvh)
            base_z = z_sill + 0.055 * (1.0 - u * u) * max(0.0, (-ay - 0.300) / 0.555)
            if ft is not None:
                base_z = min(base_z, ft - 0.012)
            row.append((ax, ay, base_z))
        aft_rings.append(row)
    c.skin("Aft turtledeck bridge", aft_rings, "paint", thickness=0.006, smooth=True)

    # Transverse structural fuselage frames (Spanten), longitudinal stringers, sill coaming & cable looms
    for side in (-1, 1):
        for y in (-0.72, -0.54, -0.36, -0.18, 0.02, 0.22, 0.42, 0.58):
            z_top = canopy_sill_z(y) - 0.006
            rib_pts = []
            for z in (0.00, 0.10, 0.20, 0.30, 0.38, z_top):
                x = tub_wall_x(y, z, inset=0.024)
                if z >= z_top - 0.02:
                    x = min(x, abs(snap_to_bvh((0.30, y, z_top), canopy_bvh).x) - 0.010)
                rib_pts.append((side * x, y, z))
            c.tube("Pressed wall stiffener", rib_pts, .0065, "frame", 3)
            for px, _, pz in rib_pts[1::2]:
                c.rivet("Wall frame rivet", (px - side * .0055, y, pz), (-side, 0, 0), .0022, "zinc")

        # Longitudinal structural stringers strictly inboard of tub liner
        for z in (0.375, 0.265, 0.145):
            edge = [(side * tub_wall_x(y, z, inset=0.025), y, z) for y in ys[4:-6:2]]
            c.tube("Wall longeron edge", edge, .0052, "frame", 3)
            for px, py, pz in edge[::3]:
                c.rivet("Longeron rivet", (px - side * .0045, py, pz + .004), (-side, 0, 0), .0021, "zinc")

        # Horizontal inner cockpit sill coaming capping tub sidewall up to canopy sill rail
        sill_in, sill_out = [], []
        for y in ys[1:-4:2]:
            z_s = canopy_sill_z(y)
            can_x = abs(snap_to_bvh((0.30, y, z_s), canopy_bvh).x)
            wall_x = tub_wall_x(y, z_s, inset=0.014)
            x_out = min(wall_x, can_x + 0.002)
            x_in = min(x_out - 0.024, can_x - 0.022)
            sill_in.append((side * x_in, y, z_s - 0.006))
            sill_out.append((side * x_out, y, z_s + 0.002))
        c.skin("Cockpit sill coaming", [sill_in, sill_out] if side > 0 else [sill_out, sill_in],
               "frame", thickness=0.006, smooth=False)

        # Multi-strand braided wiring looms flush along inner tub sidewalls
        for j in range(3):
            z_l = .185 + j * .014
            c.tube("Sidewall cable loom", [
                (side * tub_wall_x(.54, z_l, 0.024), .54, z_l),
                (side * tub_wall_x(.20, z_l - .03, 0.024), .20, z_l - .03),
                (side * tub_wall_x(-.20, z_l - .04, 0.024), -.20, z_l - .04),
                (side * tub_wall_x(-.58, z_l - .02, 0.024), -.58, z_l - .02),
            ], .0042, "rubber", 2)

        # Cast skeletonized Luftwaffe Fw 190 Rudder Pedals + animated pushrods/stirrups & brake lines
        px = side * .142
        c.strip("Pedal linkage", (px, .225, -.055), (px, .505, .175), .022, .020, "steel")
        pedal_parts: list[bpy.types.Object] = []
        for rail_s in (-1, 1):
            rx = px + rail_s * .036
            pedal_parts.append(
                c.strip("Rudder pedal frame rail", (rx, .450, .112), (rx, .464, .254), .012, .014, "alloy")
            )
        pedal_parts.append(c.box("Rudder pedal heel cup", (px, .438, .112), (.084, .042, .012), "alloy", .004))
        pedal_parts.append(c.box("Pedal upper crossbar", (px, .463, .252), (.084, .014, .014), "alloy", .004))
        pedal_parts.append(c.box("Pedal center spine", (px, .459, .182), (.014, .011, .136), "alloy", .003))
        for i in range(4):
            cz = .136 + i * .026
            pedal_parts.append(c.box("Tread serration", (px, .455, cz), (.068, .012, .007), "frame", .0015))
        pedal_parts.append(c.box("Pedal toe bar", (px, .461, .232), (.064, .012, .010), "steel", .002))
        pedal_parts.append(c.tube("Pedal stirrup", [
            (px - .040, .460, .222), (px - .030, .416, .226),
            (px + .030, .416, .226), (px + .040, .460, .222),
        ], .0052, "steel", 3))
        pedal_parts.append(c.tube("Pedal toe strap", [
            (px - .040, .456, .196), (px - .022, .426, .204),
            (px + .022, .426, .204), (px + .040, .456, .196),
        ], .0058, "leather", 3))
        pedal_parts.append(
            c.rod("Toe brake cylinder", (px + side * .020, .472, .132), (px + side * .020, .552, .158),
                  .010, "brass", 14)
        )
        c.animated_specs.append((f"RudderPedal{'Left' if side < 0 else 'Right'}", pedal_parts, (px, .455, .175)))
        c.tube("Hydraulic toe brake line", [
            (px + side * .020, .552, .160), (px + side * .038, .640, .145), (px + side * .045, .736, .120),
        ], .0038, "copper", 2)

        # Seat support tracks + hydraulic conduit along floor edge (shifted forward ~0.12 m with seat)
        c.box("Seat support track", (side * .176, -.055, -.036), (.038, .540, .042), "frame", .006)
        for i in range(7):
            c.screw((side * .176, -.280 + .072 * i, -.013), .0042, (0, 0, 1))
        conduit = [
            (side * .206, -.330, .010), (side * .206, -.020, -.024),
            (side * .210, .200, -.042), (side * .202, .440, -.018), (side * .194, .610, .125),
        ]
        c.tube("Seat rail hydraulic conduit", conduit, .007, "steel", 3)
        for y_s in (-.26, -.12, .04, .18, .32, .44):
            for a, b in zip(conduit, conduit[1:]):
                if a[1] <= y_s <= b[1]:
                    t = (y_s - a[1]) / (b[1] - a[1])
                    sx = a[0] + (b[0] - a[0]) * t
                    sz = a[2] + (b[2] - a[2]) * t
                    c.box("Cable saddle", (sx, y_s, sz), (.030, .016, .012), "frame", .003)
                    c.screw((sx - side * .010, y_s, sz + .007), .003, (0, 0, 1))
                    break

    # Semi-reclined Fw 190 bucket seat + pressed side lips + leather cushion + 4-point harness (shifted ~0.11 m fwd)
    c.box("Seat bucket", (0.0, -.115, .042), (.412, .354, .080), "frame", .028)
    c.box("Seat cushion", (0.0, -.100, .092), (.330, .276, .064), "leather", .024, smooth=True)
    c.box("Seat back", (0.0, -.280, .248), (.374, .048, .368), "paint", .020, (.16, 0, 0))
    for x_rib in (-.105, 0.0, .105):
        c.box("Seat back pressing", (x_rib, -.254, .252), (.024, .014, .260), "frame", .005, (.16, 0, 0))
    for side in (-1, 1):
        c.box("Seat side pressing", (side * .180, -.105, .122), (.050, .308, .122), "frame", .018)
        web = [
            (side * (.098 + .040 * t), -.262 + .295 * t, .432 - .295 * t - .038 * math.sin(math.pi * t))
            for t in (i / 20 for i in range(21))
        ]
        c.skin("Harness webbing", [[(x - .020, y, z), (x, y + .003, z + .005), (x + .020, y, z)]
                                   for x, y, z in web], "webbing", .003)
        for x, y, z in web[::3]:
            for off in (-.014, .014):
                c.rod("Harness stitch", (x + off, y, z + .005), (x + off, y + .008, z - .003), .0007, "leather", 5)
        bx, by, bz = web[-5]
        c.box("Harness adjuster", (bx, by + .012, bz), (.048, .024, .010), "steel", .002)
    c.disk("Harness release buckle", (0.0, -.045, .124), .024, .012, "alloy", 20, (0, 0, 1))

    # Animated KG 13B Flight Stick + 17-ring sculpted pleated rubber bellows boot at y = +0.215 (visible in 02-panel-low)
    c.box("Control mixer housing", (0.0, .213, -.020), (.152, .154, .076), "frame", .014)
    c.disk("Column boot collar", (0.0, .215, .022), .054, .012, "frame", 24, (0, 0, 1))
    n_rad, n_rings = 28, 17
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = 0.022 + 0.088 * t
        cy_r = 0.215 - 0.005 * t
        base_r = 0.050 * (1.0 - t) ** 0.72 + 0.0165 * (1.0 - (1.0 - t) ** 0.72)
        pleat = 0.0068 * math.sin(t * math.pi * 7.0) * math.sin(t * math.pi)
        rr = max(0.0155, base_r + pleat)
        boot_rings.append([(rr * math.cos(math.tau * j / n_rad), cy_r + rr * math.sin(math.tau * j / n_rad), z)
                           for j in range(n_rad)])
    c.skin("Column pleated boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True)

    stick_parts = [
        c.tube("Bent control column", [
            (0.0, .215, .092), (0.0, .209, .178), (-.014, .185, .270), (-.016, .191, .332),
        ], .0165, "steel", 4),
        c.box("KG 13B grip casting", (-.016, .189, .362), (.054, .058, .118), "black", .020, (.14, 0, -.12)),
        c.box("Grip palm heel", (-.024, .175, .312), (.068, .042, .024), "black", .008),
        c.box("Grip switch head", (-.012, .191, .418), (.064, .054, .036), "frame", .009),
        c.knob_sculpted("Grip red cannon button", -.026, .163, .404, .010, .009, .010, "red"),
        c.strip("KG 13B front trigger", (-.016, .221, .382), (-.016, .227, .348), .008, .011, "alloy"),
        c.box("Grip safety catch", (.006, .163, .402), (.014, .014, .020), "steel", .003),
        c.rod("Grip guard", (.016, .173, .354), (.016, .173, .402), .0048, "steel", 12),
        c.tube("Stick trigger cable", [
            (-.018, .201, .310), (-.024, .217, .225), (-.020, .229, .145), (-.012, .233, .060),
        ], .0038, "rubber", 3),
    ]
    c.animated_specs.append(("ControlColumn", stick_parts, (0.0, .215, .078)))


# ---------------------------------------------------------------------------
# Blown Sliding Canopy Glazing, Frames, Armoured Windscreen & Head Armour
# ---------------------------------------------------------------------------


def build_canopy(c: Fw190ShowcaseCockpit, ext: dict) -> None:
    ws_bvh = ext["windscreen_bvh"]
    hood_bvh = ext["hood_bvh"]
    canopy_bvh = ext["canopy_bvh"]
    fuse_bvh = ext["fuselage_bvh"]

    # Sample exact exterior blown hood (CanopyHoodGlass: -0.88..+0.40) and windscreen (Canopy: +0.40..+0.848)
    # Use ~24 mm longitudinal spacing so swept sill rail edge lengths stay well under 35 mm section gate!
    hood_ys = [-0.880 + i * (0.400 - (-0.880)) / 64 for i in range(65)]
    ws_ys = [0.400 + i * (0.848 - 0.400) / 22 for i in range(23)]
    hood_rings = [sample_canopy_ring(y, hood_bvh, count=37) for y in hood_ys]
    ws_rings = [sample_canopy_ring(y, ws_bvh, count=37) for y in ws_ys]

    # Clear front-lower side-quarter glazing matching exterior CanopyFrontSkirt down into the cowl
    # (1.5 mm inset inside Canopy -> <=2 mm glazing_fit, 0 skin penetration, crystal-clear glass!).
    fg_xs = [0.271 - 0.542 * i / 36.0 for i in range(37)]
    fg_rows: list[list[tuple[float, float, float]]] = [[] for _ in range(6)]
    for x in fg_xs:
        hit_top, _, _, _ = ws_bvh.ray_cast(Vector((x, 0.846, 0.48)), Vector((0.0, 0.0, 1.0)), 0.60)
        z_top = float(hit_top.z) if hit_top is not None else 0.725
        ft = fuselage_top_z(x, 0.854, fuse_bvh)
        z_bot = min(z_top - 0.012, (ft if ft is not None else 0.635) - 0.014)
        # Row 0 overlaps ws_rings[-1] (y=0.848) by 2 mm so no hairline seam opens at the top corner
        s0 = snap_to_bvh((x, 0.846, z_top), ws_bvh)
        fg_rows[0].append((s0.x, s0.y, s0.z - 0.001))
        for r in range(1, 6):
            s = (r - 1) / 4.0
            y_q = 0.850 + 0.004 * s
            z_q = z_top + (z_bot - z_top) * s
            snapped = snap_to_bvh((x, y_q, z_q), ws_bvh)
            fg_rows[r].append((snapped.x, snapped.y - 0.0015, snapped.z))

    glazing = [
        c.skin("Blown hood glazing", hood_rings, "glass", smooth=True),
        c.skin("Windscreen glazing", ws_rings, "glass", smooth=True),
        c.skin("Windscreen front lower glazing", fg_rows, "glass", smooth=True),
    ]
    c.live.append(join_cockpit_meshes("HoodPane", glazing, c.group))

    # Swept structural U-channel bows matching exterior CanopyHoodFrame arches (y=+0.40 and y=-0.86)
    # Section width ~24 mm, depth ~20 mm (comfortably under 45 mm / 35 mm limits!)
    bow_prof = [
        (-0.0115, 0.0000), (0.0115, 0.0000),
        (0.0125, 0.0035), (0.0115, 0.0115),
        (0.0080, 0.0145), (0.0070, 0.0195),
        (0.0040, 0.0215), (-0.0040, 0.0215),
        (-0.0070, 0.0195), (-0.0080, 0.0145),
        (-0.0115, 0.0115), (-0.0125, 0.0035),
    ]
    rear_bow_prof = [(u * 0.78, v * 0.80) for u, v in bow_prof]
    seal_prof = [(-0.0024, 0.0000), (0.0024, 0.0000), (0.0024, 0.0035), (-0.0024, 0.0035)]

    fore_bow = sample_canopy_ring(0.400, hood_bvh, count=37)
    rear_bow = sample_canopy_ring(-0.860, hood_bvh, count=37)
    shadows = []

    for bow, prof, screw_indices, bow_y in (
        (fore_bow, bow_prof, (3, 8, 13, 18, 23, 28, 33), 0.400),
        (rear_bow, rear_bow_prof, (8, 18, 28), -0.860),
    ):
        ctr = Vector((0.0, bow_y, 0.44))
        c.swept_section(
            "Inner perimeter flange", bow, prof,
            lambda p, center=ctr: (center - p).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7, 8),
        )
        shadows.append(c.tube("Canopy bow shadow", bow, .005, "frame", 3))
        seal_pts = [Vector(p) + (ctr - Vector(p)).normalized() * 0.004 + Vector((0, 0.003, 0)) for p in bow]
        c.swept_section("Canopy felt seal", seal_pts, seal_prof,
                        lambda p, center=ctr: (center - p).normalized(), "rubber", split_deg=35.0)
        for idx in screw_indices:
            p = Vector(bow[idx])
            in_n = (ctr - p).normalized()
            c.screw(tuple(p + in_n * .021), .0029, tuple(in_n))

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))

    # Sliding canopy sill rails & steel canopy slide tracks hugging exact Hood + Windscreen sill edges
    sill_prof = [
        (-0.010, 0.000), (0.000, 0.000), (0.010, 0.000),
        (0.011, 0.004), (0.010, 0.013), (0.006, 0.016),
        (0.000, 0.016), (-0.006, 0.016), (-0.010, 0.013),
        (-0.011, 0.004),
    ]
    all_rings = hood_rings + ws_rings[1:]
    for i in (0, 36):
        side = 1 if i == 0 else -1
        pts = [r[i] for r in all_rings]
        c.swept_section(
            "Sliding canopy sill", pts, sill_prof,
            lambda _p, s=side: Vector((-s * 0.85, 0.0, -0.50)).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
        )
        # Sliding canopy track runs strictly aft of the windscreen bow along the sliding hood sill.
        hood_sill_pts = [r[i] for r in hood_rings]
        track_pts = [(p[0] - side * 0.006, p[1], p[2] + 0.004) for p in hood_sill_pts]
        c.tube("Canopy track", track_pts, .006, "steel", 3)
        for p in hood_sill_pts[4:-4:8]:
            c.screw((p[0] - side * 0.014, p[1], p[2] + 0.003), .0030, (-side, 0, 1))

    # Smooth anti-glare windscreen lower coaming apron bridging y=0.752 forward to y=0.852
    # (meeting Windscreen front lower glazing and anchoring both Sliding canopy sill front tips,
    # strictly tucked beneath FuselageFront & Canopy -> 0.0 deg2 extended see-through & 0 free bar ends!).
    coam_y = 0.752
    apron_bot = []
    apron_rear = []
    apron_mid = []
    apron_fwd = []
    sill_r_fwd = ws_rings[-1][0]
    sill_l_fwd = ws_rings[-1][-1]
    for i in range(37):
        u = i / 36.0
        x = 0.272 - 0.544 * u
        ft = fuselage_top_z(max(-0.27, min(0.27, x * 1.06)), 0.850, fuse_bvh)
        z_rear = min((ft if ft is not None else 0.635) - 0.004, 0.686)
        apron_bot.append((x * 0.95, coam_y - 0.014, max(0.54, z_rear - 0.14)))
        apron_rear.append((x, coam_y, z_rear))
        # Forward deck rows at y=0.802 and y=0.852 staying >= 6 mm below exterior skin & glazing
        x_fwd = sill_r_fwd[0] * (1.0 - u) + sill_l_fwd[0] * u
        for ym, xm, dst in ((0.802, 0.5 * (x + x_fwd), apron_mid), (0.852, x_fwd, apron_fwd)):
            ft_m = fuselage_top_z(max(-0.26, min(0.26, xm * 1.04)), max(0.852, ym), fuse_bvh)
            z_lim = (ft_m - 0.006) if ft_m is not None else 0.648
            h_ws, _, _, _ = ws_bvh.ray_cast(Vector((xm, min(0.848, ym), 0.45)), Vector((0.0, 0.0, 1.0)), 0.60)
            if h_ws is not None:
                z_lim = min(z_lim, float(h_ws.z) - 0.006)
            # Outer tips meet Sliding canopy sill ends at (+-0.265, 0.852, 0.648) cleanly
            edge_w = abs(2.0 * u - 1.0)
            z_edge = sill_r_fwd[2] if i == 0 else (sill_l_fwd[2] if i == 36 else min(z_rear, z_lim))
            if ym > 0.84 and edge_w > 0.88:
                t_e = (edge_w - 0.88) / 0.12
                z_m = min(z_rear, z_lim) * (1.0 - t_e) + sill_r_fwd[2] * t_e
            else:
                z_m = min(z_rear, z_lim)
            dst.append((xm, ym, z_m))
    c.skin("Windscreen lower coaming", [apron_bot, apron_rear, apron_mid, apron_fwd], "frame", thickness=0.006, smooth=True)

    # Characteristic Fw 190 A-8 steeply angled 50 mm armoured front windscreen (ArmourPane)
    # Tucked cleanly inside exterior Canopy glazing with zero skin penetration (55.5 deg rake)!
    c_bl = Vector((-0.130, 0.728, 0.692))
    c_br = Vector((+0.130, 0.728, 0.692))
    c_tr = Vector((+0.112, 0.408, 0.912))
    c_tl = Vector((-0.112, 0.408, 0.912))
    corners = [tuple(c_bl), tuple(c_br), tuple(c_tr), tuple(c_tl)]
    arm_cols = 8
    arm_verts = [tuple(c_bl.lerp(c_br, i / arm_cols)) for i in range(arm_cols + 1)] + [
        tuple(c_tl.lerp(c_tr, i / arm_cols)) for i in range(arm_cols + 1)
    ]
    arm_faces = [(i, i + 1, arm_cols + 1 + i + 1, arm_cols + 1 + i) for i in range(arm_cols)]
    arm_obj = c.mesh("ArmourPane", arm_verts, arm_faces, "glass")
    arm_uv = arm_obj.data.uv_layers.new().data
    for poly in arm_obj.data.polygons:
        for li in poly.loop_indices:
            vi = arm_obj.data.loops[li].vertex_index
            arm_uv[li].uv = ((vi % (arm_cols + 1)) / arm_cols, float(vi // (arm_cols + 1)))
    c.live.append(arm_obj)

    pane_n = (c_br - c_bl).cross(c_tl - c_bl).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n
    ws_mid = (c_bl + c_br + c_tr + c_tl) * 0.25

    # Thick laminated green-tinted armoured glass edges seated flush against the rebate channel
    outer_glass = [Vector(v) + (ws_mid - Vector(v)).normalized() * 0.004 + pane_n * 0.001 for v in corners]
    inner_glass = [p + pane_n * 0.018 + (ws_mid - p).normalized() * 0.003 for p in outer_glass]
    edge_verts, edge_faces = [], []
    for i in range(4):
        o0, o1 = outer_glass[i], outer_glass[(i + 1) % 4]
        i0, i1 = inner_glass[i], inner_glass[(i + 1) % 4]
        base = len(edge_verts)
        for s in range(5):
            t = s / 4.0
            edge_verts.append(tuple(o0.lerp(o1, t)))
            edge_verts.append(tuple(i0.lerp(i1, t)))
        for s in range(4):
            a = base + s * 2
            edge_faces.append((a, a + 2, a + 3, a + 1))
    c.mesh("Armour polished edges", edge_verts, edge_faces, "armour_edge", smooth=False)

    # Heavy machined RLM 66 windscreen armour rebate channel + hex bolts + integrated A-pillars/transom
    rebate_prof = [
        (-0.0115, -0.002), (0.0115, -0.002),
        (0.0130, 0.004), (0.0120, 0.014),
        (0.0080, 0.019), (0.0052, 0.022),
        (-0.0052, 0.022), (-0.0080, 0.019),
        (-0.0120, 0.014), (-0.0130, 0.004),
    ]
    for i in range(4):
        a = Vector(corners[i])
        b = Vector(corners[(i + 1) % 4])
        pts_edge = [a.lerp(b, k / 6) for k in range(7)]
        c.swept_section(
            "Windscreen armour rebate", pts_edge, rebate_prof,
            lambda _p: pane_n, "frame", split_deg=24.0,
            flange_mat="flange", flange_edges=(6, 7, 8),
        )
        for t in (.18, .50, .82):
            bp = a.lerp(b, t) + pane_n * 0.022
            c.disk("Windscreen hex bolt", bp, .0034, .0040, "alloy", 6, tuple(pane_n))

    # Solid painted upper windscreen header transom sealing the entire arch above ArmourPane cleanly into fore_bow
    fore_ctr = Vector((0.0, 0.400, 0.44))
    bow_cap = [Vector(p) for p in reversed(fore_bow) if p[2] >= c_tl.z]
    transom_top = [tuple(p + (fore_ctr - p).normalized() * 0.016) for p in bow_cap]
    n_cap = len(bow_cap)
    transom_bot = [
        tuple(c_tl.lerp(c_tr, k / max(1, n_cap - 1)) + pane_n * 0.011 + Vector((0.0, 0.0, -0.003)))
        for k in range(n_cap)
    ]
    c.skin("Windscreen header transom", [transom_bot, transom_top], "paint", thickness=0.006, smooth=False)

    # Heavy Fw 190 A-8 Sloped Head Armour (Kopfpanzer) shifted forward ergonomically (y=-0.295)
    armour_top = .774
    armour_xz = [(-.215, .426), (.215, .426), (.182, .685), (.124, armour_top), (-.124, armour_top), (-.182, .685)]
    c.plate("Head armour", armour_xz, -.295, .024, "frame", .007)
    hr_z = min(pilot_eye_blender(CARD_AUDIT_ID).z - .032, armour_top - .044 - .012)
    c.plate("Armour reinforcing pad", [(-.152, .565), (.152, .565), (.108, hr_z + .048), (-.108, hr_z + .048)],
            -.269, .011, "paint", .005)
    c.knob_sculpted("Leather headrest", 0.0, -.245, hr_z, .073, .026, .044, "leather")
    c.tube("Headrest welt", [(.072 * math.cos(math.tau * k / 48), -.245, hr_z + .043 * math.sin(math.tau * k / 48))
                             for k in range(49)], .0017, "black", 1)
    for xq in (-.036, 0.0, .036):
        c.tube("Headrest stitch", [(xq, -.2250, hr_z - .030), (xq, -.2202, hr_z - .015), (xq, -.2192, hr_z),
                                   (xq, -.2202, hr_z + .015), (xq, -.2250, hr_z + .030)], .0009, "black", 1)
    for side in (-1, 1):
        c.tube("Armour bracing arm", [
            (side * .168, -.284, .510),
            (side * .170, -.296, .516),
            (side * .186, -.420, .575),
            (side * .200, -.565, .605),
            (side * .202, -.665, .480),
        ], .012, "steel", 4)
        c.box("Armour lower bracket", (side * .168, -.315, .448), (.028, .090, .056), "frame", .004)
        for z_b in (.472, .538, .628):
            c.disk("Armour bolt", (side * .174, -.265, z_b), .005, .005, "alloy", 6, (0, 1, 0))


# ---------------------------------------------------------------------------
# Dual Upper + Lower Main Instrument Panels (Gerätebrett) & Central Revi 16B
# ---------------------------------------------------------------------------


BROW_XZ = [
    (-.304, .404), (.304, .404), (.284, .572), (.206, .668),
    (.106, .690), (.046, .684), (-.046, .684), (-.106, .690), (-.206, .668), (-.284, .572),
]


def build_panel(c: Fw190ShowcaseCockpit, ext: dict) -> None:
    # 1. Wide Pressed Winged Upper Main Instrument Panel (Hauptgerätebrett) at Y = 0.541
    # Structural chassis backing in "frame", pilot-facing crinkle fascia in "panel".
    c.plate("Upper panel chassis", BROW_XZ, .543, .023, "frame", .004)
    c.mesh(
        "Pressed upper instrument panel",
        [(x, .5415, z) for x, z in BROW_XZ],
        [tuple(range(len(BROW_XZ)))],
        "panel",
        smooth=False,
    )
    # Side shoulder infill wings bridging BROW_XZ cleanly onto console shoulders (0 black side voids)
    for side in (-1, 1):
        c.plate("Upper panel wing cheek", [
            (side * .282, .402), (side * .334, .402), (side * .322, .512), (side * .276, .572)
        ], .544, .018, "frame", .004)

    # Plump stitched dark leather crash-pad arch sweeping continuously over brow to console aprons
    arch = [
        (-.298, .534, .406), (-.282, .535, .568), (-.214, .536, .668),
        (-.112, .536, .694), (0.0, .535, .696), (.112, .536, .694),
        (.214, .536, .668), (.282, .535, .568), (.298, .534, .406),
    ]
    padded_roll(c, "Crash pad arch", arch, .020, .014, lambda _p: (0.0, -1.0, 0.0), "leather",
                seam_mat="black", stitch_pitch=.010, per_seg=8)
    # Glare shield hood bridging upper brow cleanly forward onto cowl deck (uses "frame" not *Crackle*)
    glare_rear = [(x * .99, .544, z + .005) for x, z in BROW_XZ[2:-1]]
    glare_front = [(x * .95, .670, min(z + .010, .694)) for x, z in BROW_XZ[2:-1]]
    c.skin("Glareshield", [glare_rear, glare_front], "frame", thickness=.007, smooth=True)

    # 2. Inverted-U Spant 3 Horseshoe Lower Service Panel (central engine bridge + port/stbd legs)
    lower_xz = [
        (-.292, .402), (-.170, .402), (-.126, .414), (.126, .414), (.170, .402),
        (.292, .402), (.268, .228), (.118, .228), (.106, .340), (-.106, .340),
        (-.118, .228), (-.268, .228),
    ]
    c.plate("Lower panel chassis", lower_xz, .579, .023, "frame", .004)
    c.mesh(
        "Separate lower service panel",
        [(x, .5775, z) for x, z in reversed(lower_xz)],
        [tuple(range(len(lower_xz)))],
        "blind",
        smooth=False,
    )
    # Resilient rubber shock mounts at lower Spant 3 corners
    for sx, sz in ((-.252, .386), (.252, .386), (-.244, .244), (.244, .244)):
        c.disk("Panel shock mount", (sx, .572, sz), .009, .012, "rubber", 14)
        c.screw((sx, .564, sz), .0038)

    # Compact lower centre ordnance/lighting switch sub-panel tucked between Spant 3 legs (clears pedals!)
    c.box("Lower centre switch pedestal", (0.0, .566, .258), (.134, .042, .122), "frame", .006)
    c.box("Lower switch face", (0.0, .544, .258), (.122, .006, .108), "black", .002)
    c.placard_front("Switches", 0.0, .539, .298, .112, .023)
    for k in range(4):
        sx = -.039 + k * .026
        c.disk("Toggle switch base", (sx, .540, .268), .0058, .005, "steel", 14)
        c.rod("Toggle switch lever", (sx, .538, .268), (sx, .526, .275 if k % 2 == 0 else .260),
              .0021, "alloy", 10)
        c.tube("Toggle guard", [
            (sx - .0065, .541, .258), (sx - .0065, .525, .258),
            (sx + .0065, .525, .278), (sx + .0065, .541, .278),
        ], .0013, "steel", 2)
    # Lower row: twin rotary dimmer rheostats + cabin ventilation slide knob (Belüftungsklappe)
    for rx in (-.036, .036):
        c.disk("Dimmer rheostat knob", (rx, .536, .222), .010, .010, "black", 18)
        c.disk("Dimmer collar", (rx, .541, .222), .013, .004, "steel", 16)
    c.box("Ventilation slide bracket", (0.0, .539, .326), (.038, .010, .014), "frame", .002)
    c.knob_sculpted("Ventilation lever knob", -.008, .530, .326, .0065, .0065, .0065, "black")

    # 3. Authentic Fw 190 A-8 Upper & Spant 3 Lower Instruments (M6203 8-190.000-6203 & NMUSAF layout, 0 overlap)
    instruments = (
        ("Airspeed", -.184, .548, .035, "needle"),
        ("Horizon", -.094, .554, .042, "horizon"),
        ("Direction", .014, .554, .040, "card"),
        ("Climb", .108, .552, .035, "needle"),
        ("Boost", .198, .544, .035, "needle"),
        ("Altitude", -.230, .452, .035, None),
        ("Rpm", .230, .452, .035, "needle"),
        # Upper-right brow: Bo-Uk 1 Clock (#23) + AFN 2 Homing
        ("Clock", .106, .638, .024, None),
        ("Homing", .174, .622, .024, None),
        # Lower recessed Spant 3 engine & oxygen panel (y = 0.569)
        ("Pressure", -.102, .386, .024, None),
        ("OilTemp", -.034, .386, .024, "needle"),
        ("Fuel", .034, .386, .024, "needle"),
        ("PropPitch", .102, .386, .024, None),
        ("OxygenFlow", .175, .380, .020, None),
        ("Oxygen", .175, .326, .020, None),
    )
    for i, (name, x, z, r, action) in enumerate(instruments):
        y = .535 if i < 7 else (.520 if i < 9 else .569)
        mat_key = "black" if name in {"Airspeed", "Horizon", "Climb", "Direction", "Altitude"} else "frame"
        c.box("Instrument shock mount", (x, y + .004, z), (r * 2.12, .013, r * 2.12), mat_key, min(.006, r * .17))
        c.instrument(name, x, y, z, r, action)

    # Altimeter dual needles (100 m main needle + 1000 m inset needle)
    c.face("Kilometre inset", (-.230, .528, .439), .0125, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-.230, .525, .439), .0115, .0008)
    c.needle("NeedleAltitude", (-.230, .523, .452), .031)
    c.disk("Altimeter pivot pin", (-.230, .521, .452), .0035, .0022, "black", 14)

    # Live SlipBall tucked cleanly into lower slip raceway of Horizon gauge
    c.live.append(c.disk("SlipBall", (-.094, .521, .523), .0038, .007, "ink", 18))

    # Port Spant 3 leg: F 207 Magneto (Zündung), Primer pump, Notzug Fahrwerk, red Brandhahn
    c.box("Magneto selector box", (-.196, .568, .354), (.054, .022, .054), "black", .005)
    c.placard_front("Magneto", -.196, .553, .372, .045, .016)
    c.disk("Magneto rotary knob", (-.196, .550, .344), .012, .015, "red", 20)
    c.box("Magneto grip bar", (-.196, .540, .344), (.024, .007, .005), "black", .0015)

    pull_handle(c, "Primer pump", (-.226, .5765, .290), (0, -1, 0), "black", length=.022, grip_w=.026)
    c.placard_front("Notzug", -.156, .568, .314, .048, .015)
    pull_handle(c, "Notzug Fahrwerk handle", (-.156, .5755, .292), (0, -1, 0), "red", length=.022, grip_w=.028)

    c.placard_front("Brandhahn", -.192, .568, .248, .045, .016)
    c.disk("Brandhahn valve boss", (-.148, .572, .248), .009, .014, "brass", 16)
    c.strip("Brandhahn cock lever", (-.148, .562, .248), (-.164, .552, .268), .007, .007, "red")

    # Starboard Spant 3 leg: Fuel Tank selector (Vorn/Hinten), blue oxygen star valve & fuel shut-off
    c.placard_front("Tank", .164, .568, .258, .048, .017)
    c.disk("Tank selector boss", (.164, .574, .288), .011, .016, "brass", 18)
    c.strip("Tank selector", (.164, .562, .288), (.146, .548, .310), .0085, .0085, "yellow")
    c.knob_sculpted("Tank selector tip", .144, .546, .312, .0065, .0065, .0065, "yellow")

    knurled_handwheel(c, "Spant 3 oxygen star valve", (.234, .564, .354), (0, -1, 0), .014, .0045, "blue",
                      teeth=6, spokes=3, spoke_mat="alloy", hub_r=.0055, hub_len=.006)
    pull_handle(c, "Fuel shut-off pull", (.238, .5765, .296), (0, -1, 0), "red", length=.018, grip_w=.024)

    # 4. Upper-Left Brow: Authentic SZKK 4 (tucked cleanly clear of Horizon bezel below and Crash pad arch above)
    c.box("SZKK display housing", (-.094, .534, .634), (.124, .040, .052), "frame", .005)
    c.placard_front("Szkk", -.094, .511, .651, .112, .017)
    for j in range(2):
        lx = -.144 + j * .014
        c.disk("MG131 armed housing", (lx, .512, .627), .0050, .006, "black", 14)
        c.disk("MG131 armed lamp", (lx, .509, .627), .0036, .004, "red", 14)
    for i, ckey in enumerate(("CounterBarOut", "CounterBarIn", "CounterBarIn", "CounterBarOut")):
        cx = -.106 + i * .020
        c.box("Counter aperture", (cx, .512, .626), (.016, .008, .029), "black", .0015)
        c.badge(f"Counter slot {i} label", [
            (cx - .0066, .5075, .6125), (cx + .0066, .5075, .6125),
            (cx + .0066, .5075, .6395), (cx - .0066, .5075, .6395),
        ], key=ckey)
        c.covers.append(c.mesh("Counter glass", [
            (cx - .0070, .506, .6115), (cx + .0070, .506, .6115),
            (cx + .0070, .506, .6405), (cx - .0070, .506, .6405),
        ], [(0, 1, 2, 3)], "glass"))

    # 5. Upper-Right Brow Hood framing Bo-Uk 1 Clock & AFN 2 Homing (recessed behind y=0.520 bezels!)
    c.box("Starboard brow instrument fairing", (.140, .542, .628), (.128, .030, .060), "frame", .006)

    # 6. Compact Authentic Tapered Cylindrical Revi 16 B Reflector Gunsight
    # ReflectorPane is compact (70x58 mm), centered strictly on eye_z (0.762 m, 0 mm offset, >= 160 mm clear of ArmourPane).
    eye_z = pilot_eye_blender(CARD_AUDIT_ID).z
    lift = eye_z - .762
    c.box("Revi mounting shoe", (0.0, .518, .646), (.068, .084, .014), "frame", .004)
    for bx in (-.026, .026):
        c.disk("Revi base bolt", (bx, .482, .652), .0036, .004, "alloy", 6, (0, 0, 1))
    # Angled cylindrical optical tube anchored solidly from shoe up into collimator housing
    c.tube("Revi optical barrel", [
        (0.0, .526, .650 + lift), (0.0, .510, .684 + lift), (0.0, .498, .712 + lift),
    ], .024, "black", 4)
    for z_ring in (.672, .692):
        c.disk("Revi barrel clamp", (0.0, .514 - (z_ring - .672) * .6, z_ring + lift), .026, .007, "frame", 24, (0, .45, .89))
    c.box("Revi top collimator collar", (0.0, .498, .714 + lift), (.054, .056, .018), "frame", .005)
    # Compact slim vertical matte crash pad flush on aft face of optical barrel (no large pill box)
    c.box("Revi forehead pad", (0.0, .469, .692 + lift), (.038, .010, .032), "leather", .004,
          (math.radians(-18), 0, 0), smooth=True)
    c.placard_front("Sight", 0.0, .463, .692 + lift, .032, .0115, tilt_deg=-18.0)
    # Side brightness rheostat & power lead cleanly routed down into mounting shoe
    c.disk("Revi brightness knob", (-.029, .506, .694 + lift), .0075, .008, "brass", 16, (1, 0, 0))
    c.tube("Revi power coil", [
        (.024 + .005 * math.cos(k * math.tau / 10), .506 + k * .002, .694 + lift - k * .0042)
        for k in range(11)
    ], .0020, "rubber", 2)

    # Collimator rim + coated blue optic lens (top ~39 mm below eye datum -> clear -2 deg aim)
    c.disk("Collimator rim", (0.0, .498, .723 + lift), .021, .007, "steel", 28, (0, 0, 1))
    c.disk("Collimator lens", (0.0, .498, .726 + lift), .017, .004, "blue", 28, (0, 0, 1))

    # Compact 70x58 mm ReflectorPane centered strictly on the eye datum (0 mm lateral, 0 mm vertical)
    reflector = [
        (-.035, .477, .741 + lift), (.035, .477, .741 + lift),
        (.035, .519, .783 + lift), (-.035, .519, .783 + lift),
    ]
    c.pane("ReflectorPane", reflector)
    rn = (Vector(reflector[1]) - Vector(reflector[0])).cross(Vector(reflector[3]) - Vector(reflector[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0035) for p in reflector]
    c.mesh("Reflector glass edge", [*reflector, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)
    casting_top = .720 + lift
    for side in (-1, 1):
        ear_v, ear_f = corner_ear(reflector[0], reflector[1], reflector[3], side, .0035,
                                  overlap=.0030, outboard=.0040, top_in=.010, top_out=.013,
                                  below=.004, front=.0022, back=.0022)
        c.bevel(c.mesh("Revi glass ear", ear_v, ear_f, "black"), .0008)
        foot = [ear_v[k] for k in (0, 1, 4, 5)]
        seat_x1 = max(abs(p[0]) for p in ear_v) + .001
        seat_y0 = min(p[1] for p in foot) - .001
        seat_z1 = max(p[2] for p in foot) + .001
        c.box("Revi glass seat", (side * (.026 + seat_x1) * .5, (seat_y0 + .496) * .5, (casting_top + seat_z1) * .5),
              (seat_x1 - .026, .496 - seat_y0, seat_z1 - casting_top), "black", .0016)
        out_c = [sum(ear_v[k][i] for k in (4, 5, 6, 7)) / 4 for i in range(3)]
        c.disk("Revi clamp screw", (out_c[0] + side * .001, out_c[1], out_c[2]), .0018, .002, "steel", 10, (1, 0, 0))

    # Slim green-tinted sun filter folded flat forward ahead of collimator (0 obstruction on aiming glass!)
    sf_pts = [
        (-.032, .512, .724 + lift), (.032, .512, .724 + lift),
        (.032, .542, .723 + lift), (-.032, .542, .723 + lift),
    ]
    c.mesh("Revi sun filter glass", sf_pts, [(0, 1, 2, 3)], "sun_filter", smooth=False)
    c.rod("Revi sun filter side arm", (.032, .506, .723 + lift), (.032, .542, .723 + lift), .0015, "frame", 10)
    c.rod("Revi sun filter hinge", (.024, .506, .723 + lift), (.036, .506, .723 + lift), .0020, "steel", 10)


# ---------------------------------------------------------------------------
# Sloped Armored Port & Starboard Side Consoles (Fw 190 A-8 Wrap-Around Layout)
# ---------------------------------------------------------------------------


def build_consoles(c: Fw190ShowcaseCockpit, ext: dict) -> None:
    slope_deg = 12.0
    for side in (-1, 1):
        rot_y = -side * math.radians(slope_deg)
        c.box("Pressed console trunk", (side * .266, .010, .348), (.138, .770, .132), "frame", .012,
              rotation=(0.0, rot_y, 0.0))
        c.box("Console top sheet", (side * .262, .012, .416), (.130, .750, .012), "console", .004,
              rotation=(0.0, rot_y, 0.0))
        c.box("Console forward apron", (side * .262, .446, .344), (.128, .128, .126), "frame", .010,
              rotation=(0.0, rot_y, 0.0))
        for x_off in (.210, .310):
            z_s = .425 if x_off > .26 else .406
            for i in range(9):
                c.screw((side * x_off, -.320 + i * .082, z_s + .005), .0028, (-side * .21, 0, .98))

    # ==================== PORT CONSOLE (-X) ====================

    # 1. Kommandogerät Single-Lever Throttle Quadrant (scaled grip + animated ThrottleLever)
    rot_port = (0.0, math.radians(slope_deg), 0.0)
    c.box("Kommandogeraet throttle quadrant", (-.262, .220, .446), (.076, .182, .046), "frame", .010, rotation=rot_port)
    c.box("Single lever gate", (-.252, .224, .471), (.015, .148, .008), "steel", .002, rotation=rot_port)
    c.box("Throttle slot recess", (-.252, .224, .475), (.0065, .134, .004), "black", .001, rotation=rot_port)
    c.disk("Throttle friction wheel", (-.218, .220, .440), .014, .009, "black", 18, (1, 0, 0))
    throttle_parts = [
        c.tube("Single engine power lever", [
            (-.252, .228, .465), (-.250, .200, .510), (-.238, .172, .536),
        ], .0088, "steel", 4),
        c.rod("Throttle grip", (-.268, .170, .539), (-.216, .170, .539), .0115, "black", 28),
        c.disk("Prop pitch switch collar", (-.214, .170, .539), .0095, .006, "yellow", 18, (1, 0, 0)),
        c.box("Grip rocker", (-.207, .170, .540), (.008, .014, .010), "black", .002),
    ]
    c.animated_specs.append(("ThrottleLever", throttle_parts, (-.252, .220, .446)))
    c.placard_console("Power", -.242, .106, .4195, .078, .023, side=-1, slope_deg=slope_deg, along_y=False)

    # 2. Flush Bevelled 6-Lamp Gear & Flap Annunciator Cluster on Port Console behind Throttle (all 6 Fit.Fw190 lamps)
    eye_v = pilot_eye_blender(CARD_AUDIT_ID)
    pod_c = Vector((-.252, .042, .432))
    pod_n = (eye_v - pod_c).normalized()
    pod_r = Vector((0.0, 0.0, 1.0)).cross(pod_n).normalized()
    pod_u = pod_n.cross(pod_r).normalized()
    pod_rot = Matrix((pod_r, -pod_n, pod_u)).transposed().to_euler()
    c.box("Gear and flap indicator housing", tuple(pod_c), (.072, .022, .052), "frame", .006, rotation=tuple(pod_rot))
    c.box("Annunciator bezel face", tuple(pod_c + pod_n * .011), (.066, .004, .046), "black", .002, rotation=tuple(pod_rot))
    ann_c = pod_c + pod_n * .0135 + pod_u * .0155
    aw, ah = .030, .0075
    c.badge("Annunciator label", [
        tuple(ann_c - pod_r * aw - pod_u * ah),
        tuple(ann_c + pod_r * aw - pod_u * ah),
        tuple(ann_c + pod_r * aw + pod_u * ah),
        tuple(ann_c - pod_r * aw + pod_u * ah),
    ], key="Annunciator")
    for lx, lz, name, mat_key in (
        (-.019, .002, "GearDownLeft", "green"),
        (0.000, .006, "GearUp", "red"),
        (.019, .002, "GearDownRight", "green"),
        (-.019, -.014, "FlapRetracted", "green"),
        (0.000, -.014, "FlapTakeoff", "yellow"),
        (.019, -.014, "FlapLanding", "yellow"),
    ):
        lp = pod_c + pod_r * lx + pod_u * lz
        c.live.append(c.disk(name, tuple(lp + pod_n * .014), .0048, .005, mat_key, 18, tuple(pod_n)))
        c.disk("Annunciator rim", tuple(lp + pod_n * .012), .0068, .0035, "steel", 18, tuple(pod_n))

    # 3. Recessed Electric Gear, Flap & Tailplane Trim Push-Button Banks (clean inboard along-Y placards clear of buttons & box edges)
    c.box("Gear button plate", (-.254, -.044, .426), (.112, .072, .014), "frame", .004, rotation=rot_port)
    c.placard_console("Gear", -.212, -.044, .4265, .064, .018, side=-1, slope_deg=slope_deg, along_y=True)
    for i, mat_key in enumerate(("green", "red")):
        bx = -.280 + i * .032
        bz = .439 if i == 0 else .432
        c.disk("Push-button ring", (bx, -.044, bz), .0110, .008, "steel", 18, (.21, 0, .98))
        c.disk("Electric control button", (bx, -.044, bz + .006), .0074, .010, mat_key, 18, (.21, 0, .98))
    c.tube("Gear button guard", [
        (-.258, -.056, .434), (-.258, -.056, .450), (-.238, -.032, .450), (-.238, -.032, .434),
    ], .0016, "steel", 2)

    c.box("Flap button plate", (-.254, -.126, .426), (.112, .074, .014), "frame", .004, rotation=rot_port)
    c.placard_console("Flap", -.212, -.126, .4265, .066, .018, side=-1, slope_deg=slope_deg, along_y=True)
    for i, mat_key in enumerate(("green", "yellow", "blue")):
        bx = -.288 + i * .024
        bz = .442 - i * .005
        c.disk("Push-button ring", (bx, -.126, bz), .0095, .007, "steel", 18, (.21, 0, .98))
        c.disk("Electric control button", (bx, -.126, bz + .005), .0064, .010, mat_key, 18, (.21, 0, .98))

    c.box("Trim rocker housing", (-.254, -.210, .428), (.112, .074, .018), "frame", .004, rotation=rot_port)
    c.placard_console("Trim", -.212, -.210, .4305, .066, .018, side=-1, slope_deg=slope_deg, along_y=True)
    c.box("Trim pitch rocker", (-.278, -.210, .445), (.024, .024, .014), "black", .003, rotation=(.18, math.radians(slope_deg), 0))
    trim_parts = [
        c.disk("Trim position drum", (-.244, -.210, .439), .012, .014, "black", 18, (1, 0, 0)),
        c.box("Trim index needle", (-.244, -.210, .450), (.014, .003, .003), "ink", .0006, rotation=rot_port),
    ]
    c.animated_specs.append(("ElevatorTrimWheel", trim_parts, (-.244, -.210, .439)))

    # 4. Aft Port FuG 16ZY Radio Switch Box & Red Emergency Canopy Jettison Handle (NOTABWURF)
    c.box("FuG switch enclosure", (-.258, -.314, .434), (.108, .112, .032), "frame", .007, rotation=rot_port)
    c.placard_console("Radio", -.218, -.314, .4445, .086, .021, side=-1, slope_deg=slope_deg, along_y=True)
    for i in range(3):
        ky = -.280 - i * .034
        c.disk("Radio selector collar", (-.272, ky, .453), .012, .004, "alloy", 18, (.21, 0, .98))
        c.disk("Radio selector", (-.272, ky, .461), .0095, .012, "black", 18, (.21, 0, .98))

    # Red emergency canopy jettison pull-handle mounted cleanly on inboard port console flank (zero button overlap)
    c.box("Jettison handle bracket", (-.196, -.126, .382), (.018, .092, .018), "frame", .003)
    c.strip("Emergency jettison handle", (-.188, -.160, .378), (-.182, -.088, .400), .012, .012, "red")
    c.knob_sculpted("Jettison ball grip", -.181, -.084, .402, .010, .010, .010, "red")
    c.placard_side("Latch", -.194, -.126, .352, .084, .020, normal_x=1.0)

    # ==================== STARBOARD CONSOLE (+X) ====================
    rot_stbd = (0.0, -math.radians(slope_deg), 0.0)

    # 1. Compact Banked Electrical Circuit-Breaker Matrix (Bordnetz — Selbstschalter)
    c.box("Breaker enclosure", (.258, .148, .432), (.104, .210, .030), "frame", .008, rotation=rot_stbd)
    c.box("Breaker Bakelite face", (.254, .148, .447), (.092, .192, .007), "black", .003, rotation=rot_stbd)
    c.placard_console("Electrical", .256, .222, .453, .086, .024, side=1, slope_deg=slope_deg, along_y=False)
    for col in range(3):
        for row in range(5):
            bx = .226 + col * .028
            by = .188 - row * .032
            bz = .446 + col * .0060
            c.disk("Breaker rim", (bx, by, bz), .0075, .006, "steel", 16, (-.21, 0, .98))
            c.disk("Breaker cap", (bx, by, bz + .0055), .0052, .009, "black", 16, (-.21, 0, .98))
            c.disk("Breaker head", (bx, by, bz + .010), .0035, .0025,
                   "red" if (col, row) in {(0, 1), (2, 3)} else "ink", 12, (-.21, 0, .98))
    for row_gap in range(4):
        gy = .172 - row_gap * .032
        c.tube("Breaker guard bar", [
            (.214, gy, .446), (.212, gy, .459), (.294, gy, .476), (.296, gy, .463),
        ], .0016, "steel", 2)

    # 2. FuG 16ZY / FuG 25a IFF Radio Box on mid-starboard console (y=-0.065)
    c.box("FuG 25a radio enclosure", (.258, -.065, .434), (.108, .112, .034), "frame", .007, rotation=rot_stbd)
    c.box("FuG 25a bezel face", (.254, -.065, .451), (.096, .096, .006), "black", .002, rotation=rot_stbd)
    c.placard_console("Iff", .218, -.065, .448, .084, .021, side=1, slope_deg=slope_deg, along_y=True)
    for i in range(3):
        ry = -.031 - i * .034
        c.disk("IFF knob collar", (.272, ry, .458), .011, .004, "alloy", 16, (-.21, 0, .98))
        c.disk("IFF selector knob", (.272, ry, .464), .0088, .011, "black", 16, (-.21, 0, .98))
    c.tube("Radio braided cable", [
        (.204, -.065, .418), (.196, -.020, .340), (.205, .060, .250),
    ], .0040, "rubber", 3)

    # 3. Höhenatemgerät Oxygen Regulator + Valve Wheel + Corrugated Hose (Oxygen gauges sit on Spant 3!)
    c.box("Oxygen regulator body", (.258, -.215, .436), (.102, .102, .040), "blue", .009, rotation=rot_stbd)
    c.placard_console("OxygenValve", .220, -.215, .4505, .082, .021, side=1, slope_deg=slope_deg, along_y=True)
    oxy_n = Vector((-.21, 0.0, .98)).normalized()
    c.disk("Oxygen blinker bezel", (.270, -.190, .461), .010, .008, "brass", 18, tuple(oxy_n))
    c.disk("Oxygen valve handwheel", (.268, -.238, .461), .015, .010, "black", 18, tuple(oxy_n))
    c.tube("Oxygen feed tube", [
        (.292, -.215, .420), (.308, -.140, .382), (.312, .160, .352),
        (.268, .440, .344), (.212, .545, .332),
    ], .0046, "blue", 3)
    corrugated_hose(c, "Oxygen breathing hose", [
        (.212, -.228, .426), (.198, -.285, .382), (.208, -.355, .346), (.234, -.415, .348),
    ], .0092, "rubber")
    for side in (-1, 1):
        cable_loom(c, "Console wiring loom", [
            (side * .192, .380, .300), (side * .190, .150, .296), (side * .192, -.100, .300),
            (side * .196, -.330, .312),
        ], strands=4, r=.0024, mat_key="rubber", up=(side, 0.0, 0.0))

    # 4. Starboard Vertical Wall-Mounted Canopy Crank Wheel
    #    Tucked strictly inside starboard sidewall BELOW the sill rail (z_top=0.450 < sill, x_max=0.294 < outer wall)
    hx, hy, hz = .274, -.290, .414
    c.box("Canopy drive gearbox", (hx + .012, hy, hz), (.016, .048, .048), "frame", .005)
    c.placard_side("CanopyCrank", .286, hy - .066, hz + .004, .064, .018, normal_x=-1.0)
    knurled_handwheel(c, "Sliding hood drive wheel", (hx, hy, hz), (-1, 0, 0), .036, .0048, "steel",
                      teeth=32, spokes=4, spoke_mat="steel", hub_r=.010, hub_len=.009)
    c.rod("Hood drive crank", (hx, hy + .026, hz), (hx - .018, hy + .026, hz), .0042, "steel", 12)
    c.disk("Hood crank grip", (hx - .022, hy + .026, hz), .0068, .014, "black", 18, (-1, 0, 0))


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: Fw190ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    rings = []
    for y in (-.78, -.48, -.15, .18, .48, .74):
        ox = fuselage_outer_x(y, 0.42, fuse_bvh) - 0.020
        z_s = canopy_sill_z(y)
        rings.append([
            (ox, y, z_s), (.90 * ox, y, .16), (.52 * ox, y, -.08),
            (-.52 * ox, y, -.08), (-.90 * ox, y, .16), (-ox, y, z_s),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", BROW_XZ, .554, .009, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-.205, .448), (.205, .448), (.172, .680), (.118, .768), (-.118, .768), (-.172, .680),
    ], -.289, .010, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="fw190_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "fw190_cockpit_atlas.png")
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
            for key in ("crinkle", "metal", "frame", "rubber")
        }

        c = Fw190ShowcaseCockpit(atlas_path, surface_maps)
        build_tub(c, ext)
        build_canopy(c, ext)
        build_panel(c, ext)
        build_consoles(c, ext)
        build_shadow_proxy(c, ext)
        c.export(output)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_fw190_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/fw190-a8/model/fw190-a8_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/fw190-a8/model/fw190-a8_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
