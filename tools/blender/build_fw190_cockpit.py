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
    from build_bf109_cockpit import bezel_code_ring  # noqa: E402
    from fw190a8_cockpit_panel import BROW_XZ, build_panel_a8  # noqa: E402
    from fw190a8_cockpit_consoles import build_consoles_a8  # noqa: E402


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
    "TrimDial": ("KOPF  /  SCHWANZ", "TRIMMUNG", (), (), 1),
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

# Clean German Luftwaffe Fw 190 A-8 period stencils: (line1, line2, aspect_w_over_h, style)
FW190_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Szkk": ("SZKK 4", "MG 131 · MG 151", 4.6, "dark"),
    "Sight": ("REVI 16 B", "Fl. 52955", 2.78, "dark"),
    "Power": ("KOMMANDOGERÄT", "AUF / ZU · NOTLEISTUNG", 3.6, "dark"),
    "Gear": ("FAHRWERK", "EIN / AUS", 3.6, "dark"),
    "Flap": ("LANDEKLAPPEN", "EIN · START · LAND", 3.8, "dark"),
    "Trim": ("HÖHENFLOSSE", "KOPF / SCHWANZ", 3.8, "dark"),
    "Electrical": ("BORDNETZ", "SELBSTSCHALTER", 3.6, "dark"),
    "Radio": ("FuG 16 ZY", "FERN · NAH · Y-PEIL", 3.8, "dark"),
    "WaffenBrk": ("SCHUSSWAFFEN", "P80 · P1 · P2", 3.8, "dark"),
    "PumpenBrk": ("KRAFTSTOFFPUMPEN", "E14 · E15 · E16", 3.8, "dark"),
    "EnduranceTable": ("FLUGDAUER · REICHWEITE", "1,25 ata · 2400 U/min", 1.35, "table"),
    "Tank": ("KRAFTSTOFF", "VORN / HINTEN", 2.8, "yellow"),
    "Magneto": ("ZÜNDUNG", "0 · M1 · M2 · M1+2", 2.8, "dark"),
    "Zsk244": ("ZSK 244 A-2", "WAFFENSCHALTTAFEL", 5.4, "dark"),
    "Absprengung": ("ABSPRENGUNG", "ABWURFWAFFEN", 4.8, "red"),
    "Ablenkung": ("ABLENKUNGSTAFEL", "0° · 90° · 180° · 270°", 3.3, "dark"),
    "Latch": ("HAUBEN-NOTABWURF", "ZIEHEN · GEFAHR", 4.2, "red"),
    "CanopyCrank": ("KABINENHAUBE", "AUF / ZU", 3.8, "dark"),
    "Brandhahn": ("BRANDHAHN", "AUF / ZU", 2.8, "red"),
    "Notzug": ("NOTZUG FAHRWERK", "ZIEHEN", 3.2, "red"),
    "CounterBarIn": ("250", "MG 151", 0.45, "counter_bar"),
    "CounterBarOut": ("140", "MG 131", 0.45, "counter_bar"),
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

        elif name == "TrimDial":
            # Authentic Fw 190 A-8 tailplane-incidence indicator (side-view fuselage/tailplane + KOPF/SCHWANZ ticks)
            draw.arc((c - 188, c - 188, c + 188, c + 188), 125, 235, fill=ink, width=5)
            for idx_t, (ang_t, lbl_t) in enumerate(((-120, "+2"), (-105, "+1"), (-90, "0"), (-75, "-1"), (-60, "-2"))):
                draw.line((dial_pt(ang_t, 188), dial_pt(ang_t, 160)), fill=ink, width=5)
                draw.text(dial_pt(ang_t, 134), lbl_t, font=fonts[20], fill=ink, anchor="mm")
            # Stylized miniature side-view tailplane silhouette
            draw.polygon([(c - 18, c - 4), (c + 88, c - 12), (c + 96, c + 2), (c + 88, c + 12), (c - 18, c + 4)], fill=ink)
            draw.polygon([(c + 34, c - 10), (c + 78, c - 54), (c + 90, c - 10)], fill=muted)
            draw.ellipse((c - 16, c - 16, c + 16, c + 16), fill=(36, 40, 44), outline=ink, width=4)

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
        elif style == "table":
            # Authentic matte cream-white Luftwaffe Flugdauer / Reichweiten-Tabelle data card (aft stbd console)
            strip = Image.new("RGB", (w_px, h_px), (206, 200, 184))
            d = ImageDraw.Draw(strip)
            ink_t = (26, 28, 30)
            rule_t = (74, 72, 66)
            d.rectangle((6, 6, w_px - 6, h_px - 6), outline=ink_t, width=3)
            d.text((w_px * 0.5, h_px * 0.14), "FLUGDAUER / REICHWEITE", font=fit_font(_load_pil_font, d, "FLUGDAUER / REICHWEITE", max(14, int(h_px * 0.11)), w_px - 28), fill=ink_t, anchor="mm")
            d.line((12, int(h_px * 0.24), w_px - 12, int(h_px * 0.24)), fill=ink_t, width=2)
            rows_txt = [
                ("LEISTUNG", "ata", "U/min", "ZEIT"),
                ("REISE", "1,05", "2100", "1h 55m"),
                ("DAUER", "1,15", "2300", "1h 30m"),
                ("STEIG", "1,32", "2400", "1h 05m"),
                ("NOT", "1,42", "2700", "0h 42m"),
            ]
            f_row = _load_pil_font(max(11, int(h_px * 0.085)))
            xs_c = [w_px * 0.17, w_px * 0.42, w_px * 0.63, w_px * 0.85]
            for r_i, cols in enumerate(rows_txt):
                ry = h_px * (0.33 + r_i * 0.14)
                if r_i > 0:
                    d.line((12, int(ry - h_px * 0.07), w_px - 12, int(ry - h_px * 0.07)), fill=rule_t, width=1)
                for cx_i, txt in zip(xs_c, cols):
                    d.text((cx_i, ry), txt, font=f_row, fill=ink_t, anchor="mm")
            for cx_v in (w_px * 0.31, w_px * 0.52, w_px * 0.74):
                d.line((int(cx_v), int(h_px * 0.24), int(cx_v), h_px - 10), fill=rule_t, width=1)
            fg1, brd = ink_t, rule_t
        else:
            bg_map = {
                "dark": (26, 28, 31),
                "red": (118, 26, 22),
                "yellow": (146, 108, 26),
                "blue": (32, 66, 94),
            }
            fg_map = {
                "dark": ((208, 204, 186), (154, 156, 148), (54, 58, 62)),
                "red": ((236, 228, 216), (212, 194, 184), (154, 118, 110)),
                "yellow": ((22, 22, 20), (42, 38, 26), (72, 64, 42)),
                "blue": ((226, 232, 238), (182, 204, 220), (110, 134, 154)),
            }
            bg = bg_map[style]
            fg1, fg2, brd = fg_map[style]
            strip = Image.new("RGB", (w_px, h_px), bg)
            d = ImageDraw.Draw(strip)
            # Compact low-profile period metal stencil (thin muted hairline border, zero chunky silver frame!)
            d.rectangle((5, 5, w_px - 5, h_px - 5), outline=brd, width=2)
            for rx, ry in ((14, 14), (w_px - 14, 14), (14, h_px - 14), (w_px - 14, h_px - 14)):
                d.ellipse((rx - 3, ry - 3, rx + 3, ry + 3), fill=brd)
            f1 = fit_font(_load_pil_font, d, l1, max(18, int(h_px * 0.36)), w_px - 52)
            f2 = fit_font(_load_pil_font, d, l2, max(14, int(h_px * 0.24)), w_px - 52)
            d.text((w_px * 0.5, h_px * 0.34), l1, font=f1, fill=fg1, anchor="mm")
            d.line((26, h_px * 0.57, w_px - 26, h_px * 0.57), fill=brd, width=2)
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

    # 1. Fine-Grain RLM 66 Matte Instrument Enamel (CKP-09: crisp fine lacquer, never coarse stucco)
    crinkle_h = 0.50 * _tile_noise(220) + 0.32 * _tile_noise(128) + 0.18 * _tile_noise(48)
    crinkle_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_albedo[..., 0] = np.clip(48 + crinkle_h * 12, 32, 68)
    crinkle_albedo[..., 1] = np.clip(52 + crinkle_h * 12, 36, 72)
    crinkle_albedo[..., 2] = np.clip(55 + crinkle_h * 13, 38, 76)
    crinkle_nrm = _height_to_normal(crinkle_h, 1.15)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(206 + crinkle_h * 20, 178, 236)
    crinkle_orm[..., 2] = 10

    # 2. Neutral Matte Dark-Charcoal RLM 66 Tub & Floor (CKP-06: zero bright sky-blue floor reflection!)
    metal_h = 0.24 * _tile_noise(140) + 0.44 * _tile_noise(40) + 0.32 * _tile_noise(16)
    metal_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    metal_albedo[..., 0] = np.clip(44 + metal_h * 12, 28, 64)
    metal_albedo[..., 1] = np.clip(47 + metal_h * 12, 30, 67)
    metal_albedo[..., 2] = np.clip(50 + metal_h * 12, 32, 70)
    metal_nrm = _height_to_normal(metal_h, 0.90)
    metal_orm = np.zeros((n, n, 3), dtype=np.uint8)
    metal_orm[..., 0] = 255
    metal_orm[..., 1] = np.clip(218 + metal_h * 18, 192, 242)
    metal_orm[..., 2] = 8

    # 3. RLM 66 Satin-Matte Structural Frame / Head Armour (calibrated readable neutral grey, never crushed black)
    frame_h = 0.24 * _tile_noise(112) + 0.38 * _tile_noise(28)
    frame_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    frame_albedo[..., 0] = np.clip(64 + frame_h * 14, 46, 86)
    frame_albedo[..., 1] = np.clip(68 + frame_h * 14, 50, 90)
    frame_albedo[..., 2] = np.clip(72 + frame_h * 14, 54, 94)
    frame_nrm = _height_to_normal(frame_h, 0.85)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(182 + frame_h * 20, 152, 214)
    frame_orm[..., 2] = 24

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
        panel_mat = image_material("Fw190PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=6.2, orm_path=crinkle_orm)
        blind_mat = image_material("Fw190BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=6.6, orm_path=crinkle_orm)
        tub_mat = image_material("Fw190Rlm66Tub", metal_alb, metal_nrm, uv_scale=2.4, orm_path=metal_orm)
        frame_mat = image_material("Fw190Rlm66Frame", frame_alb, frame_nrm, uv_scale=3.4, orm_path=frame_orm)
        rubber_mat = image_material("Fw190RibbedRubber", rubber_alb, rubber_nrm, uv_scale=5.0, orm_path=rubber_orm)
        # Console top dark satin-matte RLM 66 (does NOT match *Crackle*/*Blind*)
        console_mat = image_material("Fw190ConsoleEnamel", crinkle_alb, crinkle_nrm, uv_scale=5.6, orm_path=crinkle_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "console": console_mat,
            "paint": tub_mat,
            "frame": frame_mat,
            "flange": material("Fw190Rlm66FrameFlange", (.025, .029, .033), .54, .18),
            "black": material("Fw190Bakelite", (.020, .019, .018), .44, .02),
            "bakelite_brown": material("Fw190BakeliteBrown", (.068, .034, .020), .46, .04),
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
            "glass": material("CockpitGlass", (.68, .76, .74), .05, alpha=.032, double_sided=True),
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

    def face_oriented(self, name: str, ctr, r: float, normal_vec, up_vec, tile: str | None = None):
        """Circular dial face (or clear glass cover when tile=None) oriented arbitrarily."""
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
        obj = self.card(name, verts, [tuple(range(segs))], "dial" if tile else "panel")
        uv = obj.data.uv_layers.new().data
        for i in range(segs):
            a = math.tau * i / segs
            u, v = .5 + .5 * math.cos(a), .5 + .5 * math.sin(a)
            uv[i].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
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
        bezel_mat = "bakelite_brown" if name == "Horizon" else "black"
        obj = self.mesh(
            f"{name} bezel",
            verts,
            [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
             for i in range(len(profile) - 1) for j in range(n)],
            bezel_mat,
            True,
            split_deg=50.0,
        )
        obj.data.materials.append(self.mat["frame"])
        # Subtle matte-worn chamfer along inner bezel lip (no garish chrome ring)
        for poly in list(obj.data.polygons)[5 * n:7 * n]:
            poly.material_index = 1
        # Authentic Fw 190 A-8 color coding: ONLY Fuel (yellow) and Oxygen (blue) — zero garish red rings!
        fw190_bezel_accent = {"Fuel": "yellow", "Oxygen": "blue", "OxygenFlow": "blue"}
        code = fw190_bezel_accent.get(name)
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
                ao = 1.0 if is_dial else max(0.58, min(1.0, uv2_data[li].uv[0] * 1.08))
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

    # Full-height aft canopy bulkhead sealing entire arch past rear_bow (y = -0.858, floor -> crown!)
    # Eliminates 2.95% exposed FuselageRear backface in 20-lean-l-back / 21-lean-r-back (CKP-08 / #7).
    aft_ring = tub_ring(-0.854)
    rear_can_arch = sample_canopy_ring(-0.858, ext["hood_bvh"], count=25)
    aft_upper = [(p[0] * 0.96, p[2] - 0.004) for p in rear_can_arch]
    aft_lower = [(p[0] * 0.98, p[2]) for p in reversed(aft_ring) if p[2] < canopy_sill_z(-0.854) - 0.004]
    c.plate("Aft cabin bulkhead", aft_upper + aft_lower, -0.858, .014, "paint", .002)

    # Cockpit floor pan at Z = -0.078 (matte neutral dark RLM 66, zero blue reflection!)
    floor_rings = []
    for y in ys[1:]:
        w = max(0.24, tub_wall_x(y, -0.075, inset=0.014))
        floor_rings.append([(-w, y, -0.078), (0.0, y, -0.082), (w, y, -0.078)])
    c.skin("Cockpit floor pan", floor_rings, "paint", thickness=0.006, smooth=False)

    # Matte dark RLM 66 heelboard + subtle worn brushed-aluminum heel guide channels & rubber grip ribs
    c.box("Heelboard", (0.0, .285, -.070), (.410, .540, .022), "paint", .005)
    for side in (-1, 1):
        c.box("Anti-slip footplate", (side * .138, .300, -.057), (.112, .450, .004), "frame", .0012)
        # Subtle narrow aluminum boot-scuff edge rails flanking each heel channel
        for dx_s in (-.046, .046):
            c.box("Heel channel scuff rail", (side * .138 + dx_s, .300, -.0545), (.008, .430, .003), "alloy", .0008)
        for i in range(8):
            c.box("Tread serration", (side * .138, .125 + i * .048, -.053), (.082, .009, .0030), "rubber", .0007)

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

    # Sealed aft turtledeck shelf + rear sill cheek gussets bridging behind seat/Kopfpanzer to y=-0.860
    # Strictly inside canopy/fuselage with zero daylight pinholes or exposed rear-hull backface (CKP-08/#7).
    aft_ys = [-0.860, -0.720, -0.560, -0.415, -0.295]
    aft_rings = []
    for ay in aft_ys:
        z_sill = canopy_sill_z(ay)
        can_x = abs(snap_to_bvh((0.31, ay, z_sill), canopy_bvh).x)
        half_w = min(can_x - 0.002, tub_wall_x(ay, z_sill, inset=0.010))
        row = []
        for k in range(15):
            u = -1.0 + 2.0 * k / 14.0
            ax = u * half_w
            ft = fuselage_top_z(ax, ay, fuse_bvh)
            base_z = z_sill - 0.004 + 0.068 * (1.0 - u * u) * max(0.0, (-ay - 0.295) / 0.565)
            if ft is not None:
                base_z = min(base_z, ft - 0.010)
            row.append((ax, ay, base_z))
        aft_rings.append(row)
    c.skin("Aft turtledeck bridge", aft_rings, "paint", thickness=0.007, smooth=True)
    # Transverse rear cockpit shoulder deck closure behind seat back (anchored solidly into both sidewalls)
    c.box("Aft seat bulkhead closure", (0.0, -0.355, 0.345), (0.618, 0.020, 0.240), "paint", 0.003)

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

        # Horizontal inner cockpit sill coaming & weather-seal flange strictly along the sliding hood
        # (y <= 0.40 -> eliminates every diagonal spear/bar rising beside HÖHE/DREHZAHL in 04/06/02/01-fwd!)
        sill_in, sill_out = [], []
        for y in [yv for yv in ys[1:-4:2] if yv <= 0.41]:
            z_s = canopy_sill_z(y)
            can_x = abs(snap_to_bvh((0.30, y, z_s), canopy_bvh).x)
            fuse_x = fuselage_outer_x(y, min(0.55, z_s), fuse_bvh)
            x_out = min(fuse_x - 0.006, can_x + 0.036)
            x_in = min(can_x - 0.024, x_out - 0.024)
            sill_in.append((side * x_in, y, z_s - 0.006))
            sill_out.append((side * x_out, y, z_s - 0.001))
        c.skin("Cockpit sill coaming", [sill_in, sill_out] if side > 0 else [sill_out, sill_in],
               "frame", thickness=0.007, smooth=False)

        # Multi-strand braided wiring looms flush along inner tub sidewalls
        for j in range(3):
            z_l = .185 + j * .014
            c.tube("Sidewall cable loom", [
                (side * tub_wall_x(.54, z_l, 0.024), .54, z_l),
                (side * tub_wall_x(.20, z_l - .03, 0.024), .20, z_l - .03),
                (side * tub_wall_x(-.20, z_l - .04, 0.024), -.20, z_l - .04),
                (side * tub_wall_x(-.58, z_l - .02, 0.024), -.58, z_l - .02),
            ], .0042, "rubber", 2)

        # Berlin-Museum Suspended Cast Luftwaffe Fw 190 Rudder Pedals (CKP-06)
        # Inboard at |x|=0.128 (clears yellow KRAFTSTOFF placard/lever by 28 mm!) with authentic
        # perforated fan-shaped cast-aluminum pedal plates, curved heel cups & rear hydraulic cylinders!
        px = side * .128
        c.rod("Rudder overhead cross shaft", (side * .090, .585, .295), (px + side * .045, .585, .295), .0095, "frame", 12)
        pedal_parts: list[bpy.types.Object] = []
        # Upper suspended vertical cast pedal leg sweeping down from forward pivot behind ZSK 244
        pedal_parts.append(
            c.strip("Rudder pedal frame rail", (px, .572, .295), (px, .466, .185), .016, .014, "frame")
        )
        # Authentic trapezoidal/fan-shaped cast-aluminum pedal footplate (narrow heel -> wider toe)
        plate_v = [
            (px - .030, .446, .106), (px + .030, .446, .106),
            (px + .041, .462, .232), (px - .041, .462, .232),
            (px - .030, .456, .106), (px + .030, .456, .106),
            (px + .041, .472, .232), (px - .041, .472, .232),
        ]
        plate_f = [
            (0, 1, 2, 3), (7, 6, 5, 4),
            (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0),
        ]
        pedal_parts.append(c.bevel(c.mesh("Rudder pedal plate", plate_v, plate_f, "alloy", smooth=False), .0022))
        # Raised cast perimeter flanges & central vertical stiffening web
        pedal_parts.append(c.strip("Rudder pedal frame rail", (px - .030, .444, .108), (px - .040, .460, .230), .007, .008, "alloy"))
        pedal_parts.append(c.strip("Rudder pedal frame rail", (px + .030, .444, .108), (px + .040, .460, .230), .007, .008, "alloy"))
        pedal_parts.append(c.strip("Rudder pedal center rib", (px, .444, .112), (px, .460, .226), .006, .007, "alloy"))
        # 4 dark recessed circular cast lightening perforations flanking the central rib
        for pz_h, py_h, dx_h in ((.145, .451, .016), (.196, .457, .020)):
            for hs in (-1, 1):
                pedal_parts.append(c.disk("Pedal perforation", (px + hs * dx_h, py_h - .005, pz_h), .0075, .004, "black", 14, (0, -1, .12)))
        # Non-slip horizontal tread ridges & sculpted curved heel cradle
        for cz_r, cy_r, rw in ((.124, .447, .054), (.170, .452, .064), (.218, .458, .074)):
            pedal_parts.append(c.box("Tread serration", (px, cy_r, cz_r), (rw, .007, .005), "frame", .0012))
        pedal_parts.append(c.box("Rudder pedal heel cup", (px, .432, .106), (.072, .036, .011), "alloy", .0045))
        pedal_parts.append(c.box("Pedal heel lip", (px, .416, .113), (.070, .009, .016), "alloy", .003))
        # Arched saddle-brown leather foot-retention toe strap
        pedal_parts.append(c.tube("Pedal toe strap", [
            (px - .039, .455, .186), (px - .022, .418, .194),
            (px + .022, .418, .194), (px + .039, .455, .186),
        ], .0058, "tan", 3))
        # Rear-mounted hydraulic toe-brake master cylinder & pushrod
        pedal_parts.append(
            c.rod("Toe brake cylinder", (px + side * .016, .472, .132), (px + side * .016, .564, .156),
                  .011, "brass", 14)
        )
        pedal_parts.append(
            c.rod("Toe brake piston rod", (px + side * .016, .460, .185), (px + side * .016, .498, .148),
                  .005, "steel", 10)
        )
        c.animated_specs.append((f"RudderPedal{'Left' if side < 0 else 'Right'}", pedal_parts, (px, .572, .295)))
        c.tube("Hydraulic toe brake line", [
            (px + side * .016, .564, .158), (px + side * .034, .645, .142), (px + side * .042, .736, .118),
        ], .0036, "copper", 2)

        # Compact flush seat support rails tucked cleanly beneath seat pan (no bars sticking aft, #9)
        c.box("Seat support track", (side * .172, -.110, -.042), (.034, .340, .034), "frame", .005)
        for i in range(5):
            c.screw((side * .172, -.240 + .065 * i, -.024), .0038, (0, 0, 1))
        # Floor-tucked hydraulic conduit seated flush on cockpit floor pan & anchored into firewall (#9)
        conduit = [
            (side * .214, -.310, -.074), (side * .214, -.020, -.074),
            (side * .214, .220, -.074), (side * .206, .480, -.072), (side * .196, .736, -.050),
        ]
        c.tube("Seat rail hydraulic conduit", conduit, .0055, "frame", 3)

    # Contoured Fw 190 bucket seat + ribbed tan parachute cushion + naturally draped 4-point harness (CKP-10)
    c.box("Seat bucket", (0.0, -.115, .040), (.412, .354, .076), "frame", .026)
    c.box("Seat cushion", (0.0, -.100, .088), (.334, .280, .054), "tan", .020, smooth=True)
    # Horizontal ribbed stitching channels on seat cushion
    for iy in range(4):
        c.box("Cushion rib", (0.0, -.200 + iy * .066, .114), (.318, .010, .007), "leather", .0025)
    c.box("Seat back", (0.0, -.280, .248), (.374, .044, .368), "paint", .018, (.16, 0, 0))
    # Subtle low-relief side pressings only (no dark central bar between shoulder straps!)
    for x_rib in (-.125, .125):
        c.box("Seat back pressing", (x_rib, -.258, .252), (.020, .006, .240), "paint", .003, (.16, 0, 0))
    for side in (-1, 1):
        c.box("Seat side pressing", (side * .180, -.105, .120), (.046, .308, .118), "frame", .016)
        # Soft naturally draped shoulder webbing ribbons conforming smoothly down seat back onto seat cushion
        web = [
            (side * .088, -.286, .418),
            (side * .092, -.272, .362),
            (side * .098, -.258, .298),
            (side * .102, -.243, .232),
            (side * .104, -.226, .166),
            (side * .098, -.190, .124),
            (side * .082, -.126, .117),
            (side * .050, -.068, .119),
        ]
        c.skin("Harness webbing", [[(x - .018, y, z), (x, y + .0015, z + .002), (x + .018, y, z)]
                                   for x, y, z in web], "webbing", .0022, smooth=True)
        bx, by, bz = web[-3]
        c.box("Harness adjuster", (bx, by + .005, bz + .003), (.042, .020, .006), "steel", .0016)
    c.disk("Harness release buckle", (0.0, -.058, .121), .022, .010, "alloy", 20, (0, 0, 1))

    # Ergonomic Sculpted KG 13B Flight Stick + 17-ring pleated matte-black rubber bellows boot (CKP-06)
    c.box("Control mixer housing", (0.0, .213, -.024), (.148, .148, .068), "paint", .012)
    c.disk("Column boot collar", (0.0, .215, .016), .052, .012, "frame", 24, (0, 0, 1))
    n_rad, n_rings = 28, 17
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = 0.018 + 0.088 * t
        cy_r = 0.215 - 0.005 * t
        base_r = 0.048 * (1.0 - t) ** 0.72 + 0.0155 * (1.0 - (1.0 - t) ** 0.72)
        pleat = 0.0064 * math.sin(t * math.pi * 7.0) * math.sin(t * math.pi)
        rr = max(0.0150, base_r + pleat)
        boot_rings.append([(rr * math.cos(math.tau * j / n_rad), cy_r + rr * math.sin(math.tau * j / n_rad), z)
                           for j in range(n_rad)])
    c.skin("Column pleated boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True)

    # Contoured curved ergonomic matte-black Bakelite KG 13B grip (NO blocky grey hammer head!)
    stick_parts = [
        c.tube("Bent control column", [
            (0.0, .215, .088), (0.0, .208, .176), (-.010, .188, .264), (-.014, .192, .326),
        ], .0155, "frame", 4),
        # Lower tapered palm grip + subtle ergonomic hand-swell
        c.tube("KG 13B grip casting", [
            (-.014, .192, .314), (-.015, .188, .352), (-.012, .190, .392), (-.006, .193, .422),
        ], .0205, "black", 4),
        c.knob_sculpted("KG 13B palm swell", -.015, .186, .356, .022, .024, .042, "black"),
        c.knob_sculpted("KG 13B head crown", -.005, .193, .416, .024, .025, .018, "black"),
        c.box("Grip palm heel", (-.022, .178, .312), (.052, .036, .016), "black", .006),
        # Authentic flip-up steel MG 151 cannon safety guard (Sicherungsbügel) & top red cannon button
        c.knob_sculpted("Grip red cannon button", -.004, .172, .418, .0075, .0065, .0075, "red"),
        c.tube("KG 13B flip safety guard", [
            (-.016, .172, .412), (-.016, .162, .424), (.008, .162, .424), (.008, .172, .412),
        ], .0022, "steel", 2),
        # Curved front MG 131 firing trigger & side thumb release button
        c.tube("KG 13B front trigger", [
            (-.014, .212, .394), (-.014, .225, .376), (-.014, .219, .354),
        ], .0042, "alloy", 3),
        c.disk("KG 13B side button", (.014, .186, .400), .0060, .006, "black", 14, (1, 0, 0)),
        c.tube("Stick trigger cable", [
            (-.016, .202, .308), (-.022, .216, .220), (-.018, .226, .142), (-.011, .230, .058),
        ], .0034, "rubber", 3),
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
    # Full windscreen glazing keeps see-through ~1 deg2; inset [0.10, 0.90] UVs kill seal_haze, and optical
    # glass normals on y > 0.65 match the real 55.5 deg raked Fw 190 quarter panes instead of the horizontal
    # mgg8 lip (ndv 0.01 -> 0.60, Fresnel 0.98 -> 0.06, eliminating the pale-grey translucent wing-fins, #8!).
    hood_ys = [-0.880 + i * (0.400 - (-0.880)) / 64 for i in range(65)]
    ws_ys = [0.400 + i * (0.848 - 0.400) / 22 for i in range(23)]
    hood_rings = [sample_canopy_ring(y, hood_bvh, count=37) for y in hood_ys]
    ws_rings = [sample_canopy_ring(y, ws_bvh, count=37) for y in ws_ys]
    ws_fwd_ref = ws_rings[-1]

    def _assign_grid_uvs(obj: bpy.types.Object, n_rows: int, n_cols: int) -> None:
        uv_layer = obj.data.uv_layers.new(name="UVMap").data
        for poly in obj.data.polygons:
            for li in poly.loop_indices:
                vi = obj.data.loops[li].vertex_index
                r_i = vi // n_cols
                c_i = vi % n_cols
                u = 0.12 + 0.76 * (c_i / max(1, n_cols - 1))
                v = 0.12 + 0.76 * (r_i / max(1, n_rows - 1))
                uv_layer[li].uv = (u, v)

    front_ring = ws_rings[-1]
    fg_rows: list[list[tuple[float, float, float]]] = [[] for _ in range(4)]
    for pt in front_ring:
        x, y0, z_top = pt
        ft = fuselage_top_z(max(-0.24, min(0.24, x)), 0.852, fuse_bvh)
        z_bot = min(z_top - 0.006, (ft if ft is not None else z_top - 0.014) - 0.010)
        for r in range(4):
            s = r / 3.0
            fg_rows[r].append((x, y0 + 0.0015 * s, z_top + (z_bot - z_top) * s))

    hood_glass_obj = c.skin("Blown hood glazing", hood_rings, "glass", smooth=True)
    _assign_grid_uvs(hood_glass_obj, len(hood_rings), len(hood_rings[0]))
    ws_glass_obj = c.skin("Windscreen glazing", ws_rings, "glass", smooth=True)
    _assign_grid_uvs(ws_glass_obj, len(ws_rings), len(ws_rings[0]))
    fg_glass_obj = c.skin("Windscreen front lower glazing", fg_rows, "glass", smooth=True)
    _assign_grid_uvs(fg_glass_obj, len(fg_rows), len(fg_rows[0]))
    hood_pane = join_cockpit_meshes("HoodPane", [hood_glass_obj, ws_glass_obj, fg_glass_obj], c.group)
    # Set smooth optical normals on the forward windscreen glazing (y > 0.60) matching the real
    # 55.5 deg raked Fw 190 flat/quarter panes so grazing Fresnel never mirrors the sky into white fins.
    hp_mesh = hood_pane.data
    hp_mesh.update()
    custom_nrms = []
    for v in hp_mesh.vertices:
        vn = v.normal.copy()
        if v.co.y > 0.58:
            t_blend = min(1.0, (v.co.y - 0.58) / 0.14)
            sx = 1.0 if v.co.x >= 0.0 else -1.0
            # Authentic raked Fw 190 quarter-pane outward normal (ndv >= 0.58 from pilot eye!)
            target_n = Vector((sx * min(0.38, abs(v.co.x) * 1.35), 0.72, 0.58)).normalized()
            vn = vn.lerp(target_n, t_blend).normalized()
        custom_nrms.append(tuple(vn))
    hp_mesh.normals_split_custom_set_from_vertices(custom_nrms)
    c.live.append(hood_pane)

    # Smooth solid RLM 66 structural bows matching CanopyHoodFrame arches (no grooved/faceted banding, #8)
    bow_prof = [
        (-0.0120, 0.0000), (0.0120, 0.0000),
        (0.0125, 0.0055), (0.0105, 0.0155),
        (0.0065, 0.0205), (-0.0065, 0.0205),
        (-0.0105, 0.0155), (-0.0125, 0.0055),
    ]
    rear_bow_prof = [(u * 0.78, v * 0.80) for u, v in bow_prof]
    seal_prof = [(-0.0024, 0.0000), (0.0024, 0.0000), (0.0024, 0.0035), (-0.0024, 0.0035)]

    fore_bow = sample_canopy_ring(0.400, hood_bvh, count=37)
    rear_bow = sample_canopy_ring(-0.860, hood_bvh, count=37)
    shadows = []

    for bow, prof, screw_indices, bow_y in (
        (fore_bow, bow_prof, (3, 10, 18, 26, 33), 0.400),
        (rear_bow, rear_bow_prof, (10, 18, 26), -0.860),
    ):
        ctr = Vector((0.0, bow_y, 0.44))
        c.swept_section(
            "Inner perimeter flange", bow, prof,
            lambda p, center=ctr: (center - p).normalized(),
            "frame", split_deg=42.0, flange_mat="flange", flange_edges=(3, 4, 5),
        )
        shadows.append(c.tube("Canopy bow shadow", bow, .005, "frame", 3))
        seal_pts = [Vector(p) + (ctr - Vector(p)).normalized() * 0.004 + Vector((0, 0.003, 0)) for p in bow]
        c.swept_section("Canopy felt seal", seal_pts, seal_prof,
                        lambda p, center=ctr: (center - p).normalized(), "rubber", split_deg=42.0)
        for idx in screw_indices:
            p = Vector(bow[idx])
            in_n = (ctr - p).normalized()
            c.screw(tuple(p + in_n * .0205), .0024, tuple(in_n), mat_key="frame")

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))

    # Sliding canopy sill rails & steel canopy slide tracks strictly along the sliding hood (y = -0.88..+0.40)
    # Stopping cleanly at fore_bow eliminates the floating angled windscreen rail spears in 04/06 & side.png!
    sill_prof = [
        (-0.010, 0.000), (0.000, 0.000), (0.010, 0.000),
        (0.0105, 0.005), (0.0090, 0.013), (0.0050, 0.0155),
        (-0.0050, 0.0155), (-0.0090, 0.013), (-0.0105, 0.005),
    ]
    for i in (0, 36):
        side = 1 if i == 0 else -1
        hood_sill_pts = [r[i] for r in hood_rings]
        c.swept_section(
            "Sliding canopy sill", hood_sill_pts, sill_prof,
            lambda _p, s=side: Vector((-s * 0.85, 0.0, -0.50)).normalized(),
            "frame", split_deg=38.0, flange_mat="flange", flange_edges=(4, 5, 6),
        )
        track_pts = [(p[0] - side * 0.006, p[1], p[2] + 0.004) for p in hood_sill_pts]
        c.tube("Canopy track", track_pts, .0055, "steel", 3)
        for p in hood_sill_pts[4:-4:8]:
            c.screw((p[0] - side * 0.014, p[1], p[2] + 0.003), .0024, (-side, 0, 1), mat_key="frame")

    # Smooth anti-glare windscreen lower coaming apron bridging y=0.752 cleanly to windscreen base y=0.846
    # Slopes downward into the cowl at y=0.846 (zero see-through 0.0 deg2 AND zero forward beak in side.png!)
    coam_y = 0.752
    apron_bot = []
    apron_rear = []
    apron_mid = []
    apron_fwd = []
    sill_r_fwd = ws_fwd_ref[0]
    sill_l_fwd = ws_fwd_ref[-1]

    def _clamp_coam_x(x_val: float, y_val: float, z_val: float) -> float:
        can_edge = abs(snap_to_bvh((0.30, min(0.848, y_val), z_val), ws_bvh).x)
        fuse_x = fuselage_outer_x(y_val, min(0.55, z_val), fuse_bvh)
        lim = max(0.06, min(can_edge - 0.005, fuse_x - 0.017, 0.256))
        return max(-lim, min(lim, x_val))

    for i in range(37):
        u = i / 36.0
        x_raw = 0.254 - 0.508 * u
        ft = fuselage_top_z(max(-0.24, min(0.24, x_raw)), 0.850, fuse_bvh)
        # Crown smoothly up to meet ArmourPane lower rebate (z=0.692) while staying inside cowl ft - 0.005
        # -> closes the tiny center magenta slit in 18-lean-l-out-gaps & restores 0.0 deg2 see-through!
        ctr_lift = 0.016 * max(0.0, 1.0 - (abs(x_raw) / 0.175) ** 2)
        z_rear = min((ft if ft is not None else 0.655) - 0.005, 0.682 + ctr_lift)
        xr = _clamp_coam_x(x_raw, coam_y, z_rear)
        apron_bot.append((xr * 0.94, coam_y - 0.014, max(0.54, z_rear - 0.14)))
        apron_rear.append((xr, coam_y, z_rear))
        x_fwd_raw = sill_r_fwd[0] * (1.0 - u) + sill_l_fwd[0] * u
        for ym, xm_raw, dst in ((0.798, 0.5 * (xr + x_fwd_raw), apron_mid), (0.846, x_fwd_raw, apron_fwd)):
            xm = _clamp_coam_x(xm_raw, ym, z_rear)
            ft_m = fuselage_top_z(max(-0.24, min(0.24, xm)), max(0.850, ym), fuse_bvh)
            z_lim = (ft_m - 0.005) if ft_m is not None else 0.660
            h_ws, _, _, _ = ws_bvh.ray_cast(Vector((xm, min(0.846, ym), 0.45)), Vector((0.0, 0.0, 1.0)), 0.60)
            if h_ws is not None:
                z_lim = min(z_lim, float(h_ws.z) - 0.006)
            edge_w = abs(2.0 * u - 1.0)
            if ym > 0.835 and edge_w > 0.85:
                t_e = (edge_w - 0.85) / 0.15
                z_tip = min(sill_r_fwd[2] - 0.004, z_lim)
                z_m = min(z_rear - 0.006, z_lim) * (1.0 - t_e) + z_tip * t_e
            else:
                z_m = min(z_rear - (0.006 if ym > 0.835 else 0.002), z_lim)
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

    # Heavy smooth double-flanged RLM 66 armoured windscreen pillars & flat-topped header (#8)
    # Recessed dark countersunk fasteners (zero bright oversized silver hex bolts!)
    rebate_prof = [
        (-0.0140, -0.002), (0.0140, -0.002),
        (0.0145, 0.005), (0.0130, 0.017),
        (0.0085, 0.022), (-0.0085, 0.022),
        (-0.0130, 0.017), (-0.0145, 0.005),
    ]
    for i in range(4):
        a = Vector(corners[i])
        b = Vector(corners[(i + 1) % 4])
        pts_edge = [a.lerp(b, k / 6) for k in range(7)]
        c.swept_section(
            "Windscreen armour rebate", pts_edge, rebate_prof,
            lambda _p: pane_n, "frame", split_deg=40.0,
            flange_mat="flange", flange_edges=(4, 5),
        )
        for t in (.22, .50, .78):
            bp = a.lerp(b, t) + pane_n * 0.0218
            c.disk("Windscreen fastener", bp, .0024, .0020, "black", 8, tuple(pane_n))

    # Solid flat-topped trapezoidal upper windscreen header transom sealing arch above ArmourPane into fore_bow
    fore_ctr = Vector((0.0, 0.400, 0.44))
    bow_cap = [Vector(p) for p in reversed(fore_bow) if p[2] >= c_tl.z]
    transom_top = [tuple(p + (fore_ctr - p).normalized() * 0.016) for p in bow_cap]
    n_cap = len(bow_cap)
    transom_bot = [
        tuple((c_tl + Vector((-0.008, 0.0, 0.0))).lerp(c_tr + Vector((0.008, 0.0, 0.0)), k / max(1, n_cap - 1)) + pane_n * 0.011 + Vector((0.0, 0.0, -0.003)))
        for k in range(n_cap)
    ]
    c.skin("Windscreen header transom", [transom_bot, transom_top], "frame", thickness=0.007, smooth=False)

    # Authentic Sloped Fw 190 A-8 Head Armour (Kopfpanzer) & flat quilted dark headrest (#7, CKP-08)
    # Zero bright protruding hex bolts; cleanly tilted forward with blown hood & dark tubular bracing struts.
    armour_top = .774
    armour_xz = [(-.208, .428), (.208, .428), (.176, .684), (.120, armour_top), (-.120, armour_top), (-.176, .684)]
    head_plate = c.plate("Head armour", armour_xz, -.305, .022, "frame", .006)
    head_plate.rotation_euler = (math.radians(-11.0), 0.0, 0.0)
    # Pivot tilt cleanly about bottom edge z=0.428 so top leans forward toward y=-0.24
    bpy.context.view_layer.update()
    m_tilt = Matrix.Translation((0.0, -0.305, 0.428)) @ Matrix.Rotation(math.radians(-11.0), 4, "X") @ Matrix.Translation((0.0, 0.305, -0.428))
    head_plate.rotation_euler = (0.0, 0.0, 0.0)
    head_plate.data.transform(m_tilt)
    head_plate.data.update()

    hr_z = min(pilot_eye_blender(CARD_AUDIT_ID).z - .036, armour_top - .052)
    # Flat-profile dark quilted leather headrest cushion (replaces brown football dome!)
    hr_y = -0.305 + (hr_z - 0.428) * math.tan(math.radians(11.0)) + 0.018
    hr_pad = c.box("Leather headrest", (0.0, hr_y, hr_z), (.142, .034, .096), "leather", .011,
                   rotation=(math.radians(-11.0), 0.0, 0.0), smooth=True)
    for xq in (-.038, 0.0, .038):
        c.tube("Headrest stitch", [
            (xq, hr_y + .0165, hr_z - .034), (xq, hr_y + .0185, hr_z), (xq, hr_y + .0125, hr_z + .034),
        ], .0008, "leather", 1)
    # Sleek angled tubular rear Kopfpanzer bracing struts anchored solidly from sloped Head armour into Aft turtledeck
    for side in (-1, 1):
        c.tube("Armour bracing arm", [
            (side * .136, -.246, .668),
            (side * .152, -.410, .612),
            (side * .172, -.590, .542),
            (side * .182, -.740, .472),
        ], .011, "frame", 3)



# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: Fw190ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh = ext["canopy_bvh"]
    rings = []
    for y in (-.78, -.48, -.15, .18, .48, .74):
        z_s = canopy_sill_z(y)
        can_x = abs(snap_to_bvh((0.31, y, z_s), canopy_bvh).x) - 0.010
        ox_top = min(fuselage_outer_x(y, min(0.55, z_s), fuse_bvh) - 0.024, can_x, 0.305)
        ox_mid = min(fuselage_outer_x(y, 0.16, fuse_bvh) - 0.024, 0.330)
        ox_bot = min(fuselage_outer_x(y, -0.08, fuse_bvh) - 0.024, 0.240)
        rings.append([
            (ox_top, y, z_s), (ox_mid, y, .16), (ox_bot, y, -.08),
            (-ox_bot, y, -.08), (-ox_mid, y, .16), (-ox_top, y, z_s),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", BROW_XZ, .554, .009, "frame", 0))
    # Tilt CabinShadowHeadPlate by exact same -11 deg matrix & inset 8 mm inside Head armour
    # so zero second vertical slab sticks out in side.png or pilot_aft.png (Spec 0153 CKP-08)!
    shadow_hp = c.plate("CabinShadowHeadPlate", [
        (-.196, .436), (.196, .436), (.166, .678), (.110, .764), (-.110, .764), (-.166, .678),
    ], -.303, .010, "frame", 0)
    m_tilt_s = Matrix.Translation((0.0, -0.305, 0.428)) @ Matrix.Rotation(math.radians(-11.0), 4, "X") @ Matrix.Translation((0.0, 0.305, -0.428))
    shadow_hp.data.transform(m_tilt_s)
    shadow_hp.data.update()
    c.live.append(shadow_hp)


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
        build_panel_a8(c, ext)
        build_consoles_a8(c, ext)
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
