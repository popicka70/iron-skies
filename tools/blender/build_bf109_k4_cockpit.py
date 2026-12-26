"""Build the showcase Messerschmitt Bf 109 K-4 Kurfürst (DB 605D/DC) Erla cockpit; see spec 0016.

Fitted directly to the photoreal exterior geometry (`bf109-k4_lod0.glb`:
`Canopy`, `CanopyHoodGlass`, `FuselageFront`, `FuselageCenter`, `FuselageRear`)
so the Erla-Haube clear-view glazing, steeper armoured windscreen, forward cowl
deck bridge, aft sloping turtledeck, Galland-Panzer head armour, and stiffened
lower tub close cleanly with zero exterior skin penetration while preserving
every live node and material contract expected by `FighterCockpit.cs`
(`Fit.Bf109K4`), `art/aircraft/bf109-k4/cockpit_geometry.toml`, and
`tools/cockpit_smoke_test.sh`.

100% original geometry & procedural textures (Protected ADR-0015, zero swastikas).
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
    from bow_brace import add_bow_braces  # noqa: E402
    from build_spitfire_cockpit import bake_contact_ao  # noqa: E402
    from build_bf109_cockpit import (  # noqa: E402
        cable_loom,
        corrugated_hose,
        hex_bolt,
        knurled_handwheel,
        pull_handle,
        smooth_path,
    )
    from build_bf109_k4 import (  # noqa: E402
        WINDSCREEN_BOW_Y,
        WINDSCREEN_FOOT,
        WINDSCREEN_ROOF_RAIL_X,
        WINDSCREEN_TOP,
        rear_fairing_ring,
    )
    from build_me262_cockpit import (  # noqa: E402
        hinged_sun_filter,
    )
    from gunsight_geometry import (  # noqa: E402
        corner_ear,
    )


# ---------------------------------------------------------------------------
# 2048x2048 Showcase Luftwaffe DB 605D/DC Dial & Placard Atlas (6x6 @ 340 px)
# Calibrated 1:1 to FighterCockpit.cs Fit.Bf109 sweeps.
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "bf109-k4"
ART_PX = 512

# (title, unit, marks, angles_cw_from_12, minor_divisions)
BF109K4_DIALS: dict[str, tuple] = {
    # K-4 Part 9A §III.1: airspeed indicator range 100-900 km/h (unlike the G-6 100-750 face).
    "Airspeed": (
        "FAHRT", "km/h",
        (100, 150, 200, 300, 400, 500, 600, 700, 800, 900),
        (-144, -132, -114, -76, -36, 4, 44, 82, 118, 150),
        2,
    ),
    "Horizon": ("", "", (), (), 1),
    "Altitude": ("HÖHE", "100 m", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "km", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("", "", (), (), 1),
    # K-4 Part 9A §III: AFN-2 homing / instrument-flight indicator on the vibration-damped flight panel.
    "Homing": ("AFN-2", "PEILANZEIGER", (), (), 1),
    "Climb": (
        "STEIGT/SINKT", "m/s",
        (30, 20, 10, 5, 0, 5, 10, 20, 30),
        (-139, -107, -71, -43, 0, 43, 71, 107, 139),
        2,
    ),
    # FighterCockpit.cs Fit.Bf109: Linear(rpm, 500, 3500, -135, 135)
    "Rpm": ("DREHZAHL", "U/min ×100", (5, 10, 15, 20, 25, 30, 35), tuple(range(-135, 136, 45)), 5),
    # FighterCockpit.cs Fit.Bf109: Linear(ata, 0.6, 1.8, -135, 135) + K-4 DB 605DC 1.98/2.0 ata MW-50 overboost tick
    "Boost": (
        "LADEDRUCK", "ata",
        ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6", "1.8", "2.0"),
        (-135, -90, -45, 0, 45, 90, 135, 158),
        4,
    ),
    # FighterCockpit.cs Fit.Bf109: Linear(coolantC, 40, 140, -135, 135)
    "Coolant": ("KÜHLSTOFF", "°C", (40, 60, 80, 100, 120, 140), tuple(range(-135, 136, 54)), 4),
    # FighterCockpit.cs Fit.Bf109: Linear(oilC, 0, 120, -135, 135)
    "OilTemp": ("SCHMIERSTOFF", "°C", (0, 20, 40, 60, 80, 100, 120), tuple(range(-135, 136, 45)), 4),
    # FighterCockpit.cs Fit.Bf109: Linear(fuelFrac, 0, 1, -135, 135)
    "Fuel": ("KRAFTSTOFF", "Liter", (0, 100, 200, 300, 400), (-135, -67.5, 0, 67.5, 135), 4),
    # K-4 Part 9A §II.4: one dual pressure gauge for oil and fuel pressure.
    "Pressure": ("ÖL / KRAFTST.", "kg/cm²", (0, 3, 6, 9, 12), (-135, -67.5, 0, 67.5, 135), 3),
    # K-4 DB 605DC MW-50 water-methanol injection feed pressure gauge
    "MW50": ("MW-50 DRUCK", "kg/cm²", ("0", "0.3", "0.6", "0.9", "1.2", "1.5"), (-135, -81, -27, 27, 81, 135), 3),
    "Compass": ("", "", ("N", 3, 6, "O", 12, 15, "S", 21, 24, "W", 30, 33), tuple(range(0, 360, 30)), 3),
    "Oxygen": ("SAUERSTOFF", "kg/cm²", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "Clock": ("BORDUHR", "Bo-Uk 1", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "PropPitch": ("LUFTSCHRAUBE", "STELLUNG", (12, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11), tuple(range(0, 360, 30)), 2),
    "OxygenFlow": ("O₂-WÄCHTER", "ATEM", (), (), 1),
}

BF109K4_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    # K-4 ASI is 100-900 km/h; no red arc was specified in the extracted Part 9A text.
    "Rpm": [(-25, 45, (64, 156, 74)), (45, 76, (210, 166, 52)), (76, 135, (202, 46, 36))],
    "Boost": [(45, 90, (210, 166, 52)), (90, 158, (202, 46, 36))],
    "Coolant": [(-27, 48, (64, 156, 74)), (48, 81, (210, 166, 52)), (81, 135, (202, 46, 36))],
    "OilTemp": [(68, 95, (210, 166, 52)), (95, 135, (202, 46, 36))],
    "Fuel": [(-135, -88, (202, 46, 36))],
    "MW50": [(-45, 27, (64, 156, 74)), (27, 81, (210, 166, 52)), (81, 135, (202, 46, 36))],
    "Oxygen": [(-135, -80, (202, 46, 36)), (-45, 135, (56, 138, 188))],
}

FL_CODES: dict[str, str] = {
    "Airspeed": "Fl.22234",
    "Altitude": "Fl.22320",
    "Climb": "Fl.22382",
    "Rpm": "Fl.22266",
    "Boost": "Fl.22371",
    "Coolant": "Fl.20342",
    "OilTemp": "Fl.20345",
    "Fuel": "Fl.20723",
    "Pressure": "Fl.20512 / 20515",
    "MW50": "Fl.20554",
    "PropPitch": "Fl.20841",
    "OxygenFlow": "Fl.30460",
    "Oxygen": "Fl.30420",
}

# Authentic Messerschmitt Bf 109 K-4 Kurfürst German placards: (line1, line2, aspect_w_over_h, style)
BF109K4_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Szkk3": ("SZKK 3", "EIN  ·  AUS", 4.50, "dark"),
    "Gear": ("FAHRWERK", "EIN   /   AUS", 4.0, "dark"),
    "Fl52955": ("REVI 16 B", "Fl. 52955", 2.4, "dark"),
    "Trim": ("HÖHENFLOSSE", "KOPF  /  SCHWANZ", 3.8, "dark"),
    "Flap": ("LANDEKLAPPEN", "AUF   /   ZU", 3.8, "dark"),
    "Power": ("GASHEBEL", "LEERLAUF  /  VOLL", 4.08, "dark"),
    "Radiator": ("KÜHLERKLAPPEN", "AUF   /   ZU", 3.82, "dark"),
    "Electrical": ("BORDNETZ", "SELBSTSCHALTER", 8.33, "dark"),
    "Radio": ("FuG 16 ZY", "FERN  /  NAH  /  Y", 6.25, "dark"),
    "FuelLine": ("KRAFTSTOFF-SCHAUGLAS", "400 LITER  C3", 5.08, "yellow"),
    "OxygenValve": ("HÖHENATEMGERÄT", "SAUERSTOFF  AUF/ZU", 4.0, "blue"),
    "Magneto": ("ZÜNDUNG", "0 · M1 · M2 · M1+2", 3.4, "dark"),
    "Zsk244": ("ZSK 244 A", "m.V. · o.V. · STURZ · WAAGR.", 4.38, "dark"),
    "Cannon": ("3 cm MK 108", "SCHUSSBEREIT", 3.38, "dark"),
    "Kabinenabwurf": ("KABINENABWURF", "HEBEL ZIEHEN", 3.6, "red"),
    "Emergency": ("NOTAUSFAHREN", "FAHRWERK / KLAPPEN", 3.82, "red"),
    "Mw50Cock": ("MW-50 ANLAGE", "SONDERNOTLEISTUNG", 4.89, "red"),
    "Counter065": ("300", "MG 131 L", 1.12, "counter"),
    "Counter300": ("300", "MG 131 R", 1.12, "counter"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(BF109K4_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(BF109K4_PLACARDS, len(ATLAS_SLOTS))})
assert len(ATLAS_SLOTS) <= ATLAS_COLS * ATLAS_COLS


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


def generate_bf109k4_atlas(path: str) -> None:
    """Paint the 2048x2048 6x6 showcase Luftwaffe DB 605D/DC dial & placard atlas."""
    from PIL import Image, ImageDraw

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (22, 24, 26))
    fonts = {s: _load_pil_font(s) for s in (16, 20, 24, 26, 28, 32, 34, 36, 42, 48, 60, 74)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(BF109K4_DIALS.items()):
        rng = random.Random(idx * 107 + 44)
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
                # Slight slate-blue RLM 66 dark dial lacquer
                tpx[xx, yy] = (max(12, v - 1), max(14, v), max(16, v + 2))

        draw = ImageDraw.Draw(tile)
        # Authentic Luftwaffe pale radium-cream / pale-yellow instrument luminous paint
        ink = (236, 230, 186)
        muted = (166, 164, 140)
        label, unit, marks, angles, divisions = spec

        # Subtle inner dial ring
        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(52, 56, 60), width=2)

        # Operational colour arcs (red/yellow/green)
        for a0, a1, col in BF109K4_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=9)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 190)), fill=ink, width=7)
            fsize = 34 if len(marks) <= 8 else (28 if len(marks) <= 10 else 26)
            draw.text(dial_pt(angle, 155), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock", "PropPitch"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle:
                    sub_divs = 2 if (name == "Boost" and j == len(angles) - 2) else divisions
                    for k in range(1, sub_divs):
                        sub = angle + (end - angle) * k / sub_divs
                        is_half = (sub_divs % 2 == 0 and k == sub_divs // 2)
                        r_in = 198 if is_half else 207
                        draw.line((dial_pt(sub, 223), dial_pt(sub, r_in)),
                                  fill=ink if is_half else muted, width=4 if is_half else 3)

        # Dial face retaining screws
        if name not in {"Horizon", "Direction", "Compass", "AltitudeThousands", "OxygenFlow"}:
            for sx, sy in ((c - 28, c + 48), (c + 28, c + 48)):
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(46, 50, 54), outline=(82, 86, 90), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(16, 18, 20), width=2)

        if label:
            draw.text((c, 188), label, font=fonts[28 if len(label) > 10 else 32], fill=ink, anchor="mm")
        if unit:
            draw.text((c, 326), unit, font=fonts[24], fill=muted, anchor="mm")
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

        elif name == "OxygenFlow":
            # O2-Wächter twin-vane blinker aperture (Part 9A item 62)
            draw.rounded_rectangle((c - 130, c - 90, c + 130, c + 90), radius=24, fill=(14, 16, 18), outline=muted, width=5)
            draw.polygon([(c - 110, c - 14), (c - 16, c - 54), (c - 16, c + 54), (c - 110, c + 14)], fill=ink)
            draw.polygon([(c + 110, c - 14), (c + 16, c - 54), (c + 16, c + 54), (c + 110, c + 14)], fill=ink)

        elif name == "Homing":
            # AFN-2 crossed-pointer homing face (parked neutral; static bars, no invented telemetry binding).
            draw.ellipse((c - 154, c - 154, c + 154, c + 154), outline=(66, 72, 74), width=3)
            draw.line((c, c - 142, c, c + 142), fill=muted, width=5)
            draw.line((c - 142, c, c + 142, c), fill=muted, width=5)
            draw.rectangle((c - 122, c - 16, c - 16, c + 16), outline=ink, width=5)
            draw.rectangle((c + 16, c - 16, c + 122, c + 16), outline=ink, width=5)
            draw.polygon([(c, c - 58), (c - 13, c - 34), (c + 13, c - 34)], fill=ink)
            draw.polygon([(c, c + 58), (c - 13, c + 34), (c + 13, c + 34)], fill=ink)

        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(66, 72, 74), width=2)
            for ang in (0, 90, 180, 270):
                draw.line((dial_pt(ang, 126), dial_pt(ang, 48)), fill=(108, 114, 108), width=3)
            draw.line((dial_pt(0, 134), dial_pt(0, 42)), fill=(238, 226, 174), width=6)

        elif name == "Altitude":
            draw.rounded_rectangle((c + 56, c - 26, c + 144, c + 26), radius=8,
                                   fill=(36, 40, 42), outline=muted, width=3)
            draw.text((c + 100, c), "1013", font=fonts[20], fill=ink, anchor="mm")

        elif name in {"Oxygen", "Clock", "PropPitch"}:
            if name == "PropPitch":
                for ang_p, rad_p, wid_p in ((308.0, 128, 10), (156.0, 178, 7)):
                    x1, y1 = dial_pt(ang_p, rad_p)
                    x0, y0 = dial_pt(ang_p + 180, 30)
                    draw.line((x0, y0, x1, y1), fill=ink, width=wid_p)
                draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 40), outline=ink, width=3)
            elif name == "Clock":
                for ang_c, rad_c, wid_c in ((300.0, 126, 10), (60.0, 174, 7)):
                    x1, y1 = dial_pt(ang_c, rad_c)
                    x0, y0 = dial_pt(ang_c + 180, 28)
                    draw.line((x0, y0, x1, y1), fill=ink, width=wid_c)
                draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 40), outline=ink, width=3)
                draw.ellipse((c - 58, c + 36, c + 58, c + 152), outline=muted, width=3)
                draw.line((c, c + 94, c + 24, c + 64), fill=ink, width=4)
            else:
                px1, py1 = dial_pt(38.0, 178)
                px0, py0 = dial_pt(218.0, 38)
                draw.line((px0, py0, px1, py1), fill=ink, width=8)
                draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 40), outline=ink, width=3)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    # Render placards in true aspect ratio inside a virtual strip, then resample to cell
    # so UV-mapping onto a wide placard quad produces crisp 1:1 un-squashed German lettering.
    from cockpit_card_audit import WIDE_STRIP_ASPECT, fit_font, letterbox_square, strip_size, wide_strip

    for name, (l1, l2, aspect, style) in BF109K4_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        if style == "counter":
            strip = Image.new("RGB", (w_px, h_px), (20, 22, 24))
            d = ImageDraw.Draw(strip)
            d.rounded_rectangle((12, 12, w_px - 12, h_px - 12), radius=14,
                                fill=(18, 20, 22), outline=(120, 124, 128), width=5)
            d.text((w_px * 0.5, h_px * 0.40), l1, font=_load_pil_font(int(h_px * 0.42)),
                   fill=(238, 236, 220), anchor="mm")
            d.text((w_px * 0.5, h_px * 0.80), l2, font=_load_pil_font(int(h_px * 0.17)),
                   fill=(166, 168, 162), anchor="mm")
        else:
            bg_map = {
                "dark": (30, 33, 36),
                "red": (118, 26, 22),
                "yellow": (132, 98, 24),
                "blue": (32, 66, 94),
            }
            fg_map = {
                "dark": ((230, 226, 206), (176, 178, 170), (144, 148, 152)),
                "red": ((244, 238, 226), (224, 204, 194), (218, 198, 188)),
                "yellow": ((24, 24, 22), (44, 40, 28), (64, 56, 36)),
                "blue": ((236, 240, 244), (192, 212, 228), (168, 194, 214)),
            }
            bg = bg_map[style]
            fg1, fg2, brd = fg_map[style]
            strip = Image.new("RGB", (w_px, h_px), bg)
            d = ImageDraw.Draw(strip)
            d.rounded_rectangle((8, 8, w_px - 8, h_px - 8), radius=12, outline=brd, width=5)
            for rx, ry in ((24, 24), (w_px - 24, 24), (24, h_px - 24), (w_px - 24, h_px - 24)):
                d.ellipse((rx - 7, ry - 7, rx + 7, ry + 7), fill=brd, outline=(18, 20, 22), width=2)
            f1 = fit_font(_load_pil_font, d, l1, max(18, int(h_px * 0.31)), w_px - 88)
            f2 = fit_font(_load_pil_font, d, l2, max(14, int(h_px * 0.22)), w_px - 88)
            d.text((w_px * 0.5, h_px * 0.34), l1, font=f1, fill=fg1, anchor="mm")
            d.line((44, h_px * 0.56, w_px - 44, h_px * 0.56), fill=brd, width=2)
            d.text((w_px * 0.5, h_px * 0.76), l2, font=f2, fill=fg2, anchor="mm")
        if aspect >= WIDE_STRIP_ASPECT:
            strip = wide_strip(_load_pil_font, (w_px, h_px), l1, l2, strip.getpixel((0, 0)), fg1, brd)
        paste_tile(slot, letterbox_square(strip, strip.getpixel((0, 0))))

    atlas.save(path)


def generate_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize seamless 512x512 100% original RLM 66, RLM 02, brushed metal & ribbed rubber PBR textures."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(1945)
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

    # 1. RLM 66 Schwarzgrau Matte Crinkle-Enamel Panel
    crinkle_h = 0.55 * _tile_noise(160) + 0.35 * _tile_noise(96) + 0.20 * _tile_noise(32)
    crinkle_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_albedo[..., 0] = np.clip(46 + crinkle_h * 22, 24, 72)
    crinkle_albedo[..., 1] = np.clip(51 + crinkle_h * 22, 28, 76)
    crinkle_albedo[..., 2] = np.clip(55 + crinkle_h * 24, 32, 82)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.2)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(174 + crinkle_h * 32, 130, 225)
    crinkle_orm[..., 2] = 18

    # 2. RLM 66 Schwarzgrau Sprayed Lacquer Sheet Metal (tub/sidewalls)
    metal_h = 0.25 * _tile_noise(128) + 0.45 * _tile_noise(32) + 0.30 * _tile_noise(12)
    metal_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    metal_albedo[..., 0] = np.clip(50 + metal_h * 18, 30, 74)
    metal_albedo[..., 1] = np.clip(55 + metal_h * 18, 34, 78)
    metal_albedo[..., 2] = np.clip(60 + metal_h * 20, 38, 84)
    metal_nrm = _height_to_normal(metal_h, 1.35)
    metal_orm = np.zeros((n, n, 3), dtype=np.uint8)
    metal_orm[..., 0] = 255
    metal_orm[..., 1] = np.clip(146 + metal_h * 28, 108, 195)
    metal_orm[..., 2] = 36

    # 3. RLM 66 Frame / Hardware Satin Painted Alloy
    frame_h = 0.22 * _tile_noise(96) + 0.40 * _tile_noise(24)
    frame_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    frame_albedo[..., 0] = np.clip(57 + frame_h * 20, 36, 84)
    frame_albedo[..., 1] = np.clip(62 + frame_h * 20, 40, 88)
    frame_albedo[..., 2] = np.clip(68 + frame_h * 22, 44, 94)
    frame_nrm = _height_to_normal(frame_h, 1.15)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(116 + frame_h * 26, 84, 165)
    frame_orm[..., 2] = 68

    # 4. RLM 02 Grau Structural Primer (floor pan, footwell firewall, stiffener pockets)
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

    # 5. Ribbed / Moulded Dark Rubber (bellows boot, tread, seals, oxygen hose)
    y_idx = np.linspace(0.0, 24.0 * math.tau, n, endpoint=False, dtype=np.float32)[:, None]
    rib_wave = np.sin(y_idx) * 0.45 + 0.35 * _tile_noise(128) + 0.20 * _tile_noise(48)
    rub_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    rub_albedo[..., 0] = np.clip(32 + rib_wave * 10, 18, 48)
    rub_albedo[..., 1] = np.clip(34 + rib_wave * 10, 20, 50)
    rub_albedo[..., 2] = np.clip(33 + rib_wave * 10, 19, 49)
    rub_nrm = _height_to_normal(rib_wave, 2.4)
    rub_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rub_orm[..., 0] = 255
    rub_orm[..., 1] = np.clip(208 - rib_wave * 20, 170, 240)
    rub_orm[..., 2] = 6

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_albedo, crinkle_nrm, crinkle_orm),
        ("metal", metal_albedo, metal_nrm, metal_orm),
        ("frame", frame_albedo, frame_nrm, frame_orm),
        ("rlm02", rlm02_albedo, rlm02_nrm, rlm02_orm),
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
# Exterior LOD0 BVH Extraction (Canopy, CanopyHoodGlass, Fuselage)
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import bf109-k4_lod0.glb once to extract BVHs & exact canopy/fuselage anchors."""
    reset_scene()
    result = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in result:
        raise RuntimeError(f"Could not import {exterior_path}: {result}")

    def make_bvh(names: tuple[str, ...], filter_galland: bool = False) -> BVHTree:
        verts, tris, off = [], [], 0
        for n in names:
            obj = bpy.data.objects.get(n)
            if obj is None or obj.type != "MESH":
                continue
            obj.data.calc_loop_triangles()
            mw = obj.matrix_world
            wverts = [mw @ v.co for v in obj.data.vertices]
            verts.extend(wverts)
            for t in obj.data.loop_triangles:
                v0, v1, v2 = wverts[t.vertices[0]], wverts[t.vertices[1]], wverts[t.vertices[2]]
                if filter_galland:
                    # Exclude internal ArmourHeadGlass quad embedded inside CanopyHoodGlass
                    # (y in [-0.470, -0.434], |x| <= 0.130, z in [0.630, 0.825])
                    if all(
                        -0.470 <= v.y <= -0.434 and abs(v.x) <= 0.130 and 0.630 <= v.z <= 0.825
                        for v in (v0, v1, v2)
                    ):
                        continue
                tris.append((t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off))
            off += len(wverts)
        return BVHTree.FromPolygons(verts, tris, all_triangles=True)

    canopy_obj = bpy.data.objects.get("Canopy")
    canopy_vs = [canopy_obj.matrix_world @ v.co for v in canopy_obj.data.vertices] if canopy_obj else []
    return {
        "windscreen_bvh": make_bvh(("Canopy",)),
        "hood_bvh": make_bvh(("CanopyHoodGlass",), filter_galland=True),
        "canopy_bvh": make_bvh(("Canopy", "CanopyHoodGlass"), filter_galland=True),
        "fuselage_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear")),
        "hull_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear", "Canopy", "CanopyHoodGlass")),
        "canopy_verts": canopy_vs,
    }


def snap_to_bvh(pt, bvh: BVHTree) -> Vector:
    loc, _, _, _ = bvh.find_nearest(Vector(pt))
    return Vector(loc) if loc is not None else Vector(pt)


def sample_hood_ring(y: float, hood_bvh: BVHTree, count: int = 49) -> list[tuple[float, float, float]]:
    """Sample symmetric starboard-to-port Erla cross-section on K-4 CanopyHoodGlass."""
    origin = Vector((0.0, y, 0.480))
    ring: list[Vector] = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        if i == 0:
            p = snap_to_bvh((0.365, y, 0.455), hood_bvh)
            ring.append(Vector((abs(p.x), y, p.z)))
            continue
        if i == count - 1:
            p = snap_to_bvh((-0.365, y, 0.455), hood_bvh)
            ring.append(Vector((-abs(p.x), y, p.z)))
            continue
        direction = Vector((math.cos(theta), 0.0, math.sin(theta))).normalized()
        hit, _, _, _ = hood_bvh.ray_cast(origin, direction, 1.0)
        if hit is not None:
            ring.append(Vector((hit.x, y, hit.z)))
        else:
            p = snap_to_bvh(origin + direction * 0.36, hood_bvh)
            ring.append(Vector((p.x, y, p.z)))

    half = count // 2
    sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * count
    for i in range(half):
        a, b = ring[i], ring[count - 1 - i]
        x = 0.5 * (abs(a.x) + abs(b.x))
        z = 0.5 * (a.z + b.z)
        p_pos = snap_to_bvh((x, y, z), hood_bvh)
        sym[i] = (abs(p_pos.x), y, p_pos.z)
        sym[count - 1 - i] = (-abs(p_pos.x), y, p_pos.z)
    mid = snap_to_bvh((0.0, y, ring[half].z), hood_bvh)
    sym[half] = (0.0, y, mid.z)
    return sym


def fuselage_outer_x(y: float, z: float, fuse_bvh: BVHTree) -> float:
    """Measure exact half-width of the exterior K-4 fuselage at (y, z)."""
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((1.0, y, z)), Vector((-1.0, 0.0, 0.0)), 1.5)
    if hit is not None:
        return abs(hit.x)
    loc, _, _, _ = fuse_bvh.find_nearest(Vector((0.36, y, z)))
    return abs(loc.x) if loc is not None else 0.33


def fuselage_top_z(x: float, y: float, fuse_bvh: BVHTree) -> float | None:
    """Measure exact top Z of exterior fuselage skin at (x, y), or None if open cutaway."""
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((x, y, 1.4)), Vector((0.0, 0.0, -1.0)), 1.8)
    if hit is not None and hit.z > 0.35:
        return float(hit.z)
    return None


# ---------------------------------------------------------------------------
# Showcase Cockpit Builder Context
# ---------------------------------------------------------------------------


class Bf109K4ShowcaseCockpit:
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
        rub_alb, rub_nrm, rub_orm = surface_maps["rubber"]

        # Material names deliberately avoid the 9 legacy SetFinishes keys
        # ("CockpitCrackle", "CockpitRlm66", etc.) so Godot preserves our custom
        # procedural RLM 66/02/rubber PBR maps while matching cockpit_geometry.toml
        # globs (*Crackle*, *Blind*, *Frame*).
        panel_mat = image_material("Bf109K4PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("Bf109K4BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        tub_mat = image_material("Bf109K4Rlm66Tub", metal_alb, metal_nrm, uv_scale=2.2, orm_path=metal_orm)
        frame_mat = image_material("Bf109K4Rlm66Frame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        rlm02_mat = image_material("Bf109K4Rlm02Primer", rlm02_alb, rlm02_nrm, uv_scale=2.6, orm_path=rlm02_orm)
        rubber_mat = image_material("Bf109K4Rubber", rub_alb, rub_nrm, uv_scale=5.0, orm_path=rub_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "paint": tub_mat,
            "frame": frame_mat,
            "rlm02": rlm02_mat,
            "flange": material("Bf109K4Rlm66FrameFlange", (.026, .030, .034), .42, .28),
            "black": material("Bf109K4Bakelite", (.020, .018, .017), .36, .02),
            "steel": material("Bf109K4Steel", (.24, .25, .24), .34, .82),
            "alloy": material("Bf109K4Alloy", (.42, .44, .42), .30, .86),
            "zinc": material("Bf109K4Fasteners", (.26, .27, .24), .42, .68),
            "brass": material("Bf109K4Brass", (.38, .24, .075), .36, .82),
            "copper": material("Bf109K4Copper", (.44, .19, .09), .38, .80),
            "oxide": material("Bf109K4BrownPrimer", (.155, .065, .042), .54, .22),
            "red": material("Bf109K4Red", (.42, .034, .020), .40, .05),
            "yellow": material("Bf109K4Yellow", (.72, .42, .028), .44, .02),
            "fuel_fluid": material("Bf109K4FuelFluid", (.86, .54, .03), .22, .0, alpha=.88, double_sided=True),
            "fuel_glass": material("Bf109K4FuelGlass", (.36, .42, .38), .08, .05, alpha=.14, double_sided=True),
            "sun_filter": material("Bf109K4SunFilterGlass", (.04, .07, .045), .08, .05, alpha=.66, double_sided=True),
            "armour_edge": material("Bf109K4ArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "refl_edge": material("Bf109K4ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "blue": material("Bf109K4SlateBlue", (.045, .085, .115), .48, .18),
            "green": material("Bf109K4CoolantGreen", (.040, .120, .052), .46, .04),
            "leather": material("Bf109K4Leather", (.042, .030, .022), .72, .0),
            "webbing": material("Bf109K4Webbing", (.28, .23, .13), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("Bf109K4Needle", (.82, .78, .58), .52, .04),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("Bf109K4DialAtlas", atlas_path, roughness=.66, metallic=.04),
        }
        # Wire vertex-color ContactAO multiplication into solid structural materials so glTF exports COLOR_0 cleanly.
        for key, mat in self.mat.items():
            if key in {"glass", "fuel_glass", "fuel_fluid", "sun_filter", "armour_edge", "refl_edge", "dial"}:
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
        spec = BF109K4_PLACARDS.get(slot_key)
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
        self.disk("Screw head", p, r, .0024, mat_key, 10, axis)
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

    def skin(
        self,
        name: str,
        rings,
        mat_key: str,
        thickness: float = 0.0,
        smooth: bool = True,
        offset: float = 0.0,
    ):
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
        self.box(f"{key} backing", (x, y + .0025, z), (w + .004, .0035, h + .004), "steel", .0008,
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

    def placard_side(self, key: str, x: float, y: float, z: float, len_y: float, h_z: float, normal_x: float = 1.0):
        """Right-way-round un-mirrored sidewall placard facing inward toward the pilot."""
        nx = 1.0 if normal_x >= 0 else -1.0
        self.box(f"{key} plate", (x - nx * .0022, y, z), (.0036, len_y + .004, h_z + .004), "steel", .0008)
        hy, hz = len_y * 0.5, h_z * 0.5
        if nx > 0:
            # Port wall (facing +X): looking port (-X), left on screen is aft (-Y), right is fwd (+Y)
            pts = [(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
        else:
            # Starboard wall (facing -X): looking stbd (+X), left on screen is fwd (+Y), right is aft (-Y)
            pts = [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)]
        return self.badge(f"{key} label", pts, key=key)

    def pane(self, name: str, corners):
        obj = self.card(name, corners, [(0, 1, 2, 3)], "glass", facing="any", kind="pane")
        uv = obj.data.uv_layers.new().data
        for i, point in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            uv[i].uv = point
        self.live.append(obj)
        return obj

    def face(self, name: str, xyz, r: float, tile: str | None = None, facing: str = "eye"):
        verts = self.circle(r)
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "frame", facing=facing)
        obj.location = xyz
        uv = obj.data.uv_layers.new().data
        for i, (x, _, z) in enumerate(verts):
            u, v = .5 + .5 * x / r, .5 + .5 * z / r
            uv[i].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def needle(self, name: str, xyz, r: float, width: float = .0018):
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
        self.face(f"{name} dial", (x, y - .004, z), .95 * r, name)
        self.covers.append(self.face(f"{name} glass", (x, y - .0155, z), .90 * r))
        # 4 flush slotted mounting screws in the square flange corners (clear of the bezel)
        for dx in (-.87, .87):
            for dz in (-.87, .87):
                self.screw((x + dx * r, y - .0036, z + dz * r), .0022)
        if action == "horizon":
            self.live.append(self.face("HorizonBall", (x, y - .008, z), .79 * r))
        elif action == "card":
            self.live.append(self.face("DirectionCard", (x, y - .008, z), .78 * r, "Compass"))
            self.box("Lubber index", (x, y - .012, z + r * .68), (.0022, .003, .010), "ink", .0004)
        elif action:
            self.needle("Needle" + name, (x, y - .010, z), .90 * r)
            self.disk("Pointer boss", (x, y - .012, z), .0040, .0024, "black", 14)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        """Assign clean world-space cubic UVs to non-atlas faces while preserving atlas UVs."""
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Bf109K4DialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "Bf109K4DialAtlas") -> None:
        """Write gentle ContactAO into vertex color COLOR_0 on structural surfaces."""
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
        gz_obj = join_cockpit_meshes("GaugeGlazing", self.covers, self.group)
        gz_obj.data.name = "GaugeGlazing"
        self.live.append(gz_obj)
        for obj in list(self.group.objects):
            bpy.context.view_layer.objects.active = obj
            for mod in list(obj.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
            if obj not in self.live:
                self._assign_cubic_uvs(obj)

        animated_parts: set[bpy.types.Object] = set()
        for node_name, parts, pivot, _ in self.animated_specs:
            pivot_vec = Vector(pivot)
            joined = join_cockpit_meshes(node_name, parts, self.group)
            joined.data.name = node_name
            mw = joined.matrix_world.copy()
            for v in joined.data.vertices:
                v.co = (mw @ v.co) - pivot_vec
            joined.matrix_world.identity()
            joined.location = pivot_vec
            self._assign_cubic_uvs(joined)
            animated_parts.add(joined)

        structure = join_cockpit_meshes(
            "CockpitStructure",
            [o for o in self.group.objects if o not in self.live and o not in animated_parts],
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
        print(f"Cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Tub, Stiffened Floor, Forward Cowl Bridge, Aft Turtledeck (Zero Clipping)
# ---------------------------------------------------------------------------


def build_tub(c: Bf109K4ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]

    # Span y in [-0.658, +0.688] cleanly inside FuselageCenter [-0.660..+0.690] ->
    # zero gap to FuselageRear (-0.660) & FuselageFront (+0.690), zero exterior penetration!
    ys = [-0.658 + i * (0.688 - (-0.658)) / 38 for i in range(39)]
    z_levels = [-0.36, -0.24, -0.12, -0.02, 0.08, 0.18, 0.28, 0.36, 0.422, 0.436]

    def tub_wall_x(y: float, z: float, inset: float = 0.009) -> float:
        ox = fuselage_outer_x(y, max(-0.35, min(0.425, z)), fuse_bvh)
        return max(0.05, ox - inset)

    def tub_ring(y: float) -> list[tuple[float, float, float]]:
        # Keep top rim slightly inset below sill (z=0.436) & inward of FuselageCenter
        # so zero flange or wall lip ever pokes outside in 04-canopy-sill!
        inset = 0.011 if (y < -0.58 or y > 0.64) else 0.0085
        sb = [(0.0, y, -0.372)]
        for z in z_levels:
            x = tub_wall_x(y, z, inset=inset)
            sb.append((x, y, z))
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        return port + sb

    rings = [tub_ring(y) for y in ys]
    # Solidify strictly INWARD (offset=+1.0 along inward ring normal) so outer tub wall stays 100% flush!
    c.skin("Continuous inner fuselage shell", rings, "paint", thickness=0.0045, smooth=True, offset=1.0)

    # Forward & aft full structural bulkheads sealing the cockpit bay completely (inset >= 18 mm!)
    # Edge lands inside the 4.5 mm tub wall: any slot here shows the engine cowl past the panel.
    fwd_ring = [(p[0] - math.copysign(0.003, p[0]) if p[0] else 0.0, max(-0.340, min(0.415, p[2]))) for p in tub_ring(0.652)]
    c.plate("Forward footwell firewall", fwd_ring, 0.652, .010, "paint", .002)
    aft_ring = [(p[0], max(-0.355, p[2])) for p in tub_ring(-0.650)]
    c.plate("Tub closure aft", aft_ring, -0.650, .012, "paint", .002)

    # Cockpit floor pan at Z = +0.010 in dark RLM 66 + transverse floor beams + ribbed footplates
    floor_rings = []
    for y in ys[1:-1]:
        w = max(0.18, tub_wall_x(y, 0.02, inset=0.018))
        floor_rings.append([(-w, y, 0.010), (0.0, y, 0.008), (w, y, 0.010)])
    c.skin("Cockpit floor pan", floor_rings, "paint", thickness=0.005, smooth=False)
    for y_beam in (-0.50, -0.32, -0.14, 0.04, 0.22, 0.40):
        bw = max(0.18, tub_wall_x(y_beam, 0.02, inset=0.024)) * 1.90
        c.box("Floor stiffening beam", (0.0, y_beam, 0.014), (bw, .016, .009), "frame", .002)

    for side in (-1, 1):
        c.box("Anti-slip footplate", (side * .135, .36, .018), (.112, .43, .006), "frame", .0015)
        for i in range(9):
            c.box("Tread serration", (side * .135, .20 + i * .042, .022), (.100, .008, .003), "rubber", .0008)

    # Low rounded central 30 mm MK 108 motor-cannon breech cover cleanly beneath ZSK 244A (z_max <= 0.160)
    c.box("Rudder heelboard", (0.0, .344, .023), (.355, .435, .024), "frame", .008)
    c.box("MK 108 breech housing", (0.0, .545, .078), (.126, .240, .132), "frame", .028, smooth=True)
    c.box("MK 108 breech top cover", (0.0, .545, .148), (.078, .218, .014), "steel", .004)
    c.box("MK 108 cocking block", (-.044, .510, .148), (.020, .070, .016), "alloy", 0.0)
    c.disk("MK 108 receiver cap", (0.0, .422, .118), .020, .014, "steel", 20, (0, 1, 0))
    c.placard_front("Cannon", 0.0, .421, .080, .076, .024)

    # Forward cowl deck bridge sealing panel brow (y = 0.585) to FuselageFront (y = 0.678) & quarter sills
    # Keeps shoulders high behind the dash arch so zero exterior sky/ground leaks past the panel sides.
    cowl_x_samples = [-0.285 + i * 0.570 / 24 for i in range(25)]
    cowl_fwd, cowl_rear = [], []
    for cx in cowl_x_samples:
        ft = fuselage_top_z(cx, 0.676, fuse_bvh)
        zf = (ft - 0.018) if ft is not None else (0.614 - 0.90 * cx * cx)
        ox_f = min(tub_wall_x(0.676, min(0.425, zf), inset=0.026), tub_wall_x(0.676, 0.36, inset=0.026))
        cowl_fwd.append((max(-ox_f, min(ox_f, cx * 0.92)), 0.678, min(zf, 0.616)))
        t_side = min(1.0, max(0.0, (abs(cx) - 0.155) / (0.285 - 0.155)))
        zr = 0.618 * (1.0 - t_side) + 0.442 * t_side
        ox_r = tub_wall_x(0.585, min(0.425, zr), inset=0.024)
        cowl_rear.append((max(-ox_r, min(ox_r, cx * 0.95)), 0.585, zr))
    c.skin("Forward cowl deck bridge", [cowl_rear, cowl_fwd], "paint", thickness=0.005, smooth=True, offset=-1.0)

    # Aft sloping turtledeck closure bridging rear bulkhead (y=-0.468) to FuselageRear cut (y=-0.658)
    # Smooth analytic arch tucked strictly inside FuselageCenter (zero sawtooth steps, zero skin penetration!).
    aft_ys = [-0.658 + i * (-0.468 - (-0.658)) / 8.0 for i in range(9)]
    aft_rings = []
    for ay in aft_ys:
        t_aft = (ay - (-0.658)) / (-0.468 - (-0.658))  # 0 at FuselageRear (-0.658), 1 at rear bow (-0.468)
        z_crown = 0.824 * (1.0 - t_aft) + 0.528 * t_aft
        ox = tub_wall_x(ay, 0.432, inset=0.014)
        row = []
        for k in range(21):
            u = -1.0 + 2.0 * k / 20.0
            ax = u * ox
            az = 0.434 + (z_crown - 0.434) * max(0.0, 1.0 - u * u) ** 0.62
            ft = fuselage_top_z(ax, ay, fuse_bvh)
            if ft is not None:
                az = min(az, ft - 0.009)
            row.append((ax, ay, az))
        aft_rings.append(row)
    c.skin("Aft turtledeck bridge", aft_rings, "paint", thickness=0.005, smooth=True, offset=1.0)

    # Internal formed transverse wall stiffeners (Spanten) + RLM 02 primer ribs + stringers
    # All kept >= 16 mm inboard of exterior skin so ZERO ribs ever poke outside in 04-canopy-sill!
    for side in (-1, 1):
        for y in (-.52, -.38, -.23, -.07, .10, .27, .43):
            rib_pts = []
            for z in (0.04, 0.12, 0.21, 0.30, 0.38, 0.422):
                x = tub_wall_x(y, z, inset=0.020)
                rib_pts.append((side * x, y, z))
            c.tube("Formed wall stiffener", rib_pts, .0060, "frame", 3)
            for px, _, pz in rib_pts[1::2]:
                c.rivet("Wall frame rivet", (px - side * .005, y, pz), (-side, 0, 0), .0022, "zinc")

        for z in (.380, .292, .178):
            edge = [(side * tub_wall_x(y, z, inset=0.022), y, z) for y in ys[3:-3:2]]
            c.tube("Wall longeron edge", edge, .0048, "frame", 3)
            for px, py, pz in edge[::3]:
                c.rivet("Longeron rivet", (px - side * .0045, py, pz + .004), (-side, 0, 0), .0020, "zinc")

        # Inner cockpit sill coaming capping tub wall strictly inside exterior fuselage skin
        sill_in, sill_out = [], []
        for y in ys[2:-2:2]:
            ox_wall = tub_wall_x(y, 0.425, inset=0.011)
            sill_in.append((side * (ox_wall - 0.016), y, 0.426))
            sill_out.append((side * ox_wall, y, 0.436))
        c.skin("Cockpit sill coaming", [sill_in, sill_out] if side > 0 else [sill_out, sill_in],
               "frame", thickness=0.005, smooth=False)

        # Live rudder pedals on low floor heel-rail tracks (no diagonal bars piercing the pedals)
        px = side * .139
        c.box("Pedal floor track", (px, .40, .026), (.038, .30, .012), "frame", .002)
        pedal_name = "RudderPedalLeft" if side < 0 else "RudderPedalRight"
        pedal_parts = [
            c.rod("Pedal floor carriage", (px, .475, .035), (px, .462, .155), .010, "steel", 12),
            c.plate("Scalloped pedal", [
                (px - .046, .139), (px + .046, .139), (px + .052, .164),
                (px + .036, .272), (px - .036, .272), (px - .052, .164),
            ], .458, .016, "alloy", .005),
            *[c.box("Pedal grip ridge", (px, .449, .162 + i * .014), (.068, .011, .005), "frame", .0015)
              for i in range(7)],
            c.tube("Pedal stirrup", [
                (px - .042, .465, .235), (px - .035, .418, .223),
                (px + .035, .418, .223), (px + .042, .465, .235),
            ], .0055, "steel", 3),
            c.tube("Pedal toe strap", [
                (px - .044, .456, .212), (px - .025, .432, .220),
                (px + .025, .432, .220), (px + .044, .456, .212),
            ], .0062, "webbing", 3),
        ]
        c.animated_specs.append((pedal_name, pedal_parts, (px, .458, .205), None))

    # Bucket seat pan, pressed side lips, backrest pressings, leather cushion & 4-point harness
    c.box("Seat bucket", (0, -.242, .134), (.392, .346, .082), "frame", .024)
    c.box("Seat cushion pad", (0, -.235, .182), (.312, .272, .034), "leather", .015)
    c.box("Seat back", (0, -.384, .272), (.366, .044, .316), "paint", .018, (.19, 0, 0))
    for x in (-.166, .166):
        c.box("Pressed seat lip", (x, -.242, .198), (.050, .312, .108), "frame", .018)
    for x_rib in (-.10, 0.0, .10):
        c.box("Seat back pressing", (x_rib, -.360, .275), (.022, .014, .230), "frame", .005, (.19, 0, 0))
    for side in (-1, 1):
        belt = [
            (side * (.107 + .027 * math.sin(math.pi * i / 24)),
             -.346 + .259 * i / 24,
             .458 - .274 * i / 24 - .040 * math.sin(math.pi * i / 24))
            for i in range(25)
        ]
        c.skin("Harness webbing", [[(x - .020, y, z), (x, y + .004, z + .005), (x + .020, y, z)]
                                   for x, y, z in belt], "webbing", .003)
        for x, y, z in belt[::3]:
            for off in (-.015, .015):
                c.rod("Harness stitch", (x + off, y, z + .005), (x + off, y + .008, z - .004),
                      .0007, "leather", 6)
        bx, by, bz = belt[-7]
        c.box("Harness adjuster", (bx, by + .012, bz), (.048, .022, .009), "steel", .002)
    c.disk("Harness release buckle", (0.0, -.12, .206), .024, .012, "alloy", 20, (0, 0, 1))

    # Articulated KG 13A control stick (sill-level grip) + pleated boot + trigger & cable (live ControlColumn)
    c.box("Column gimbal", (0, .153, .024), (.148, .128, .056), "frame", .010)
    c.disk("Column boot collar", (0, .155, .050), .054, .012, "frame", 24, (0, 0, 1))
    n_rad, n_rings = 28, 17
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = 0.048 + 0.078 * t
        cy_ring = 0.155 - 0.006 * t
        base_r = 0.050 * (1.0 - t) ** 0.72 + 0.016 * (1.0 - (1.0 - t) ** 0.72)
        pleat = 0.0068 * math.sin(t * math.pi * 7.0) * math.sin(t * math.pi)
        rr = max(0.0155, base_r + pleat)
        boot_rings.append([(rr * math.cos(math.tau * j / n_rad), cy_ring + rr * math.sin(math.tau * j / n_rad), z)
                           for j in range(n_rad)])
    c.skin("Column pleated boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True)

    col_parts = [
        c.tube("Control column", [(0, .164, .062), (0, .145, .175), (-.010, .124, .295),
                                  (-.014, .118, .362)], .0165, "frame", 4),
        c.box("KG 13 grip casting", (-.014, .112, .410), (.052, .054, .114), "black", .020, (.19, 0, -.12)),
        c.box("Grip palm heel", (-.022, .098, .362), (.066, .042, .026), "black", .009),
        c.box("Grip switch housing", (-.011, .115, .462), (.058, .048, .030), "frame", .010),
        c.knob_sculpted("Grip button cap", -.026, .088, .451, .010, .009, .010, "red"),
        c.strip("KG 13 cannon trigger", (-.014, .146, .429), (-.014, .152, .395), .008, .012, "alloy"),
        c.strip("KG 13 fold-over safety", (-.014, .144, .442), (-.002, .120, .455), .009, .006, "steel"),
        c.rod("Grip guard", (.016, .095, .406), (.016, .094, .452), .005, "steel", 12),
        c.tube("Stick trigger cable", [
            (-.018, .128, .360), (-.024, .142, .250), (-.020, .156, .140), (-.012, .162, .065),
        ], .0036, "rubber", 3),
    ]
    c.animated_specs.append(("ControlColumn", col_parts, (0.0, .153, .024), None))


# ---------------------------------------------------------------------------
# Erla-Haube Canopy Framing & Fit (Exact K-4 BVH Match, Zero Clipping)
# ---------------------------------------------------------------------------


def build_canopy(c: Bf109K4ShowcaseCockpit, ext: dict) -> None:
    hood_bvh = ext["hood_bvh"]
    ws_bvh = ext["windscreen_bvh"]
    fuse_bvh = ext["fuselage_bvh"]

    # Hood and fixed windscreen follow the exterior datums (bow, pane foot/top, roof rail)
    front_y = WINDSCREEN_BOW_Y
    rear_y = -0.470
    fore_bow = sample_hood_ring(front_y, hood_bvh, count=49)
    rear_bow = sample_hood_ring(rear_y, hood_bvh, count=49)

    mid_ys = [rear_y + i * (front_y - rear_y) / 8.0 for i in range(9)]
    hood_rings = [sample_hood_ring(yy, hood_bvh, count=49) for yy in mid_ys]
    glazing = [c.skin("HoodPane", hood_rings, "glass", smooth=True)]

    # Structural U-channel swept frame profile (Bf109K4Rlm66Frame + inner flange)
    # Slimmed Erla bow width ~19 mm, depth ~21 mm so quarter-lights open up cleanly
    bow_prof = [
        (-0.0086, 0.0000), (0.0086, 0.0000),
        (0.0096, 0.0030), (0.0090, 0.0110),
        (0.0064, 0.0135), (0.0056, 0.0190),
        (0.0034, 0.0210), (-0.0034, 0.0210),
        (-0.0056, 0.0190), (-0.0064, 0.0135),
        (-0.0090, 0.0110), (-0.0096, 0.0030),
    ]
    rear_bow_prof = [(u * 0.74, v * 0.78) for u, v in bow_prof]
    seal_prof = [(-0.0022, 0.0000), (0.0022, 0.0000), (0.0022, 0.0032), (-0.0022, 0.0032)]

    shadows = []
    for bow, prof, screw_indices, bow_y in (
        (fore_bow, bow_prof, (4, 10, 16, 24, 32, 38, 44), front_y),
        (rear_bow, rear_bow_prof, (9, 24, 39), rear_y),
    ):
        center = Vector((0.0, bow_y, 0.47))
        c.swept_section(
            "Straight Erla bow", bow, prof,
            lambda p, ctr=center: (ctr - p).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7, 8),
        )
        shadows.append(c.tube("Bow shadow", bow, .005, "frame", 3))
        seal_pts = [Vector(p) + (center - Vector(p)).normalized() * 0.004 + Vector((0, 0.003, 0)) for p in bow]
        c.swept_section("Bow seal", seal_pts, seal_prof,
                        lambda p, ctr=center: (ctr - p).normalized(), "rubber", split_deg=35.0)
        for idx in screw_indices:
            p = Vector(bow[idx])
            in_n = (center - p).normalized()
            c.screw(tuple(p + in_n * .021), .0030, tuple(in_n))

    add_bow_braces(c, fore_bow, 0.0096, 0.0210)

    # Sill rails hugging exact Erla hood lower edge
    sill_prof = [
        (-0.011, 0.000), (0.011, 0.000),
        (0.012, 0.004), (0.011, 0.015),
        (0.007, 0.018), (-0.007, 0.018),
        (-0.011, 0.015), (-0.012, 0.004),
    ]
    for i in (0, 48):
        side = 1 if i == 0 else -1
        pts = [r[i] for r in hood_rings]
        c.swept_section("Erla sill rail", pts, sill_prof,
                        lambda _p, s=side: Vector((-s * 0.85, 0.0, -0.50)).normalized(),
                        "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6))

    # Armoured pane corners from the exterior Canopy (rake 40 deg, top 0.15 m ahead of the bow)
    c_br = snap_to_bvh(WINDSCREEN_FOOT, ws_bvh)
    c_tr = snap_to_bvh(WINDSCREEN_TOP, ws_bvh)
    c_bl = Vector((-c_br.x, c_br.y, c_br.z))
    c_tl = Vector((-c_tr.x, c_tr.y, c_tr.z))
    corners = [tuple(c_bl), tuple(c_br), tuple(c_tr), tuple(c_tl)]
    c.pane("ArmourPane", corners)

    # Thick 20 mm laminated bulletproof glass bevel inside armoured windscreen
    pane_n = (c_br - c_bl).cross(c_tl - c_bl).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n
    ws_mid = (c_bl + c_br + c_tr + c_tl) * 0.25
    outer_glass = [Vector(v) + (ws_mid - Vector(v)).normalized() * 0.018 + pane_n * 0.002 for v in corners]
    inner_glass = [p + pane_n * 0.010 + (ws_mid - p).normalized() * 0.006 for p in outer_glass]
    c.mesh("Armour polished edges", [*outer_glass, *inner_glass],
           [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)], "armour_edge", smooth=False)

    # Angular RLM 66 armour-glass frame: bottom, pillars and the slim cross-bar under the roof panel
    ws_prof = [
        (-0.0130, 0.0000), (0.0130, 0.0000),
        (0.0150, 0.0040), (0.0140, 0.0145),
        (0.0100, 0.0180), (0.0090, 0.0245),
        (0.0060, 0.0275), (-0.0060, 0.0275),
        (-0.0090, 0.0245), (-0.0100, 0.0180),
        (-0.0140, 0.0145), (-0.0150, 0.0040),
    ]
    for i in range(4):
        a = Vector(corners[i])
        b = Vector(corners[(i + 1) % 4])
        n_seg = 6
        pts_edge = [a.lerp(b, k / n_seg) for k in range(n_seg + 1)]
        c.swept_section(
            "Windscreen armour channel", pts_edge, ws_prof,
            lambda _p: pane_n, "frame", split_deg=24.0,
            flange_mat="flange", flange_edges=(8, 9, 10),
        )
        for t in (.16, .38, .62, .84) if i != 2 else (.10, .50, .90):
            bp = a.lerp(b, t) + pane_n * 0.0275
            c.disk("Windscreen hex bolt", bp, .0036, .0042, "alloy", 6, tuple(pane_n))

    # Inner face of the rear fairing, hood rear bow to the fuselage opening, skirted cleanly into the tub wall
    rf_ring = rear_fairing_ring(len(rear_bow), 0.005, 0.014)
    ox_rb_skirt = fuselage_outer_x(rear_y, 0.415, fuse_bvh) - 0.018
    ox_rf_skirt = fuselage_outer_x(rf_ring[0][1], 0.415, fuse_bvh) - 0.018
    rb_skirt = [(ox_rb_skirt, rear_y, 0.414), *[tuple(p) for p in rear_bow], (-ox_rb_skirt, rear_y, 0.414)]
    rf_skirt = [(ox_rf_skirt, rf_ring[0][1], 0.414), *rf_ring, (-ox_rf_skirt, rf_ring[-1][1], 0.414)]
    c.skin("Hood rear fairing liner", [rb_skirt, rf_skirt],
           "paint", thickness=0.003, smooth=True)
    shadows.append(c.skin("Cabin shadow rear fairing", [[tuple(p) for p in rear_bow], rf_ring], "frame"))
    # Closes the crescent between the turtledeck bridge and the fairing crown (seen through the head armour glass)
    # Placed at y=-0.652 (strictly ahead of FuselageRear's y=-0.660 lip) so no exterior back-face arc shows.
    crown = [(p[0] * 0.97, p[2] - 0.004) for p in rear_fairing_ring(41, 0.006, 0.0) if p[2] > 0.415]
    c.plate("Rear fairing bulkhead", crown, -0.652, 0.006, "paint", 0)

    # Inner cheek liner covering FuselageCenter's sloping rear shoulder ahead of K-4 rear bow (y=-0.38..-0.48)
    cheek_stations = (
        (-0.384, 0.312, 0.442),
        (-0.418, 0.296, 0.484),
        (-0.448, 0.282, 0.520),
        (-0.478, 0.268, 0.556),
    )
    for side in (-1, 1):
        cheek_top, cheek_mid, cheek_bot = [], [], []
        for cy, cx, cz in cheek_stations:
            ox_lo = fuselage_outer_x(cy, 0.415, fuse_bvh) - 0.018
            cheek_top.append((side * (cx + 0.004), cy - 0.004, cz))
            cheek_mid.append((side * (cx - 0.006), cy + 0.006, max(0.440, cz - 0.004)))
            cheek_bot.append((side * ox_lo, cy + 0.006, 0.414))
        c.skin("Rear cheek liner",
               [cheek_top, cheek_mid, cheek_bot] if side > 0 else [cheek_bot, cheek_mid, cheek_top],
               "paint", thickness=0.004, smooth=True)

    # Roof panel from the cross-bar to the bow (exported with QuarterPanes)
    half = len(fore_bow) // 2
    rail_i = min(range(half), key=lambda i: abs(fore_bow[i][0] - WINDSCREEN_ROOF_RAIL_X))
    arc = fore_bow[rail_i:len(fore_bow) - rail_i]
    front_edge = [tuple(c_tr.lerp(c_tl, k / (len(arc) - 1))) for k in range(len(arc))]
    quarter_parts = [c.skin("QuarterPanes", [front_edge, arc], "glass", smooth=True)]

    rail_prof = [(-0.010, 0.000), (0.010, 0.000), (0.011, 0.012), (0.007, 0.015), (-0.007, 0.015), (-0.011, 0.012)]
    for side in (-1, 1):
        ct = c_tr if side > 0 else c_tl
        cb = c_br if side > 0 else c_bl
        bow_side = [Vector(fore_bow[i if side > 0 else -1 - i]) for i in range(rail_i + 1)]
        bow_foot, rail_end = bow_side[0], bow_side[-1]

        # One quarter-light: pillar foot, bow foot, up the bow to the roof rail, back to the pillar top
        q_verts = [tuple(cb), tuple(ct), *map(tuple, bow_side)]
        q_faces = [(0, 2 + i, 3 + i) for i in range(rail_i)] + [(0, 2 + rail_i, 1)]
        quarter_parts.append(c.mesh("QuarterPanes", q_verts, q_faces if side > 0 else [f[::-1] for f in q_faces], "glass"))

        # Its single straight lower rail, and the roof rail carrying the pillar on to the bow
        in_dir = Vector((-side * 0.80, -0.35, -0.10)).normalized()
        c.swept_section("Windscreen quarter base", [tuple(cb), tuple(bow_foot)], rail_prof,
                        lambda _p, d=in_dir: d, "frame", split_deg=28.0)
        for t in (.14, .38, .62, .86):
            c.screw(tuple(cb.lerp(bow_foot, t) + in_dir * .0155), .0030, tuple(in_dir))
        roof_in = Vector((-side * 0.35, 0.0, -0.94)).normalized()
        c.swept_section("Windscreen roof rail", [tuple(ct), tuple(rail_end)], rail_prof,
                        lambda _p, d=roof_in: d, "frame", split_deg=28.0)

        # Sheet metal below the rail, closed onto the dash arch and stepping cleanly OVER the
        # FuselageCenter (x=0.326, z=0.436) lip down inside the tub wall so zero exterior back-face shows.
        upper_knots = [Vector((side * x, cb.y - 0.006, cb.z - 0.004)) for x in (.100, .150)]
        upper_knots += [cb.lerp(bow_foot, t) + in_dir * 0.004 + Vector((0.0, 0.0, -0.006)) for t in (.0, .2, .4, .6, .8, 1.0)]
        mid_knots = [Vector((side * x, y, z)) for x, y, z in (
            (.100, .602, .600), (.150, .602, .577), (.190, .602, .549), (.250, .602, .488), (.308, .602, .440),
            (.312, .530, .440), (.312, .430, .440), (.312, front_y, .440))]
        lower_knots = [Vector((side * x, y, z)) for x, y, z in (
            (.100, .602, .592), (.150, .602, .569), (.190, .602, .541), (.250, .602, .480), (.306, .602, .414),
            (.306, .530, .414), (.306, .430, .414), (.306, front_y, .414))]
        def _dense(knots):
            return [tuple(p.lerp(q, k / 3.0)) for p, q in zip(knots, knots[1:]) for k in range(3)] + [tuple(knots[-1])]
        c.skin("Windscreen side fairing",
               [_dense(upper_knots), _dense(mid_knots), _dense(lower_knots)] if side > 0
               else [_dense(lower_knots), _dense(mid_knots), _dense(upper_knots)],
               "frame", thickness=0.004, smooth=True)

        # Hood sill cap: L-shelf stepping cleanly OVER FuselageCenter's (x=0.326, z=0.436) lip down inside tub wall
        cap_out, cap_mid, cap_in = [], [], []
        for ring in hood_rings:
            sill = Vector(ring[0] if side > 0 else ring[-1])
            cap_out.append((sill.x - side * 0.004, sill.y, sill.z + 0.003))
            wall_mid = fuselage_outer_x(sill.y, 0.425, fuse_bvh) - 0.015
            cap_mid.append((side * wall_mid, sill.y, 0.440))
            wall_in = fuselage_outer_x(sill.y, 0.415, fuse_bvh) - 0.020
            cap_in.append((side * wall_in, sill.y, 0.414))
        c.skin("Hood sill cap",
               [cap_out, cap_mid, cap_in] if side > 0 else [cap_in, cap_mid, cap_out],
               "frame", thickness=0.004, smooth=True)

        # Upper longitudinal hood rail (drawing: side glass and roof glass meet in a riveted frame)
        roof_pts = [r[rail_i if side > 0 else -1 - rail_i] for r in hood_rings]
        c.swept_section("Erla roof rail", roof_pts, [(u * 0.8, v * 0.8) for u, v in rail_prof],
                        lambda _p, d=roof_in: d, "frame", split_deg=28.0)

    hood_obj = join_cockpit_meshes("HoodPane", glazing, c.group)
    hood_obj.data.name = "HoodPane"
    c.live.append(hood_obj)
    qp_obj = join_cockpit_meshes("QuarterPanes", quarter_parts, c.group)
    qp_obj.data.name = "QuarterPanes"
    c.live.append(qp_obj)
    sh_obj = join_cockpit_meshes("CabinShadowCanopy", shadows, c.group)
    sh_obj.data.name = "CabinShadowCanopy"
    c.live.append(sh_obj)

    # Galland-Panzer rear armoured glass aligned to bf109-k4_lod0.glb (y=-0.436..-0.468)
    back = [(-.125, -.436, .637), (.125, -.436, .637),
            (.098, -.468, .822), (-.098, -.468, .822)]
    c.pane("RearArmourPane", back)
    rear_n = Vector((0.0, 0.985, 0.175)).normalized()
    rear_prof = [(-0.012, -0.002), (0.012, -0.002), (0.013, 0.012), (0.008, 0.020),
                 (-0.008, 0.020), (-0.013, 0.012)]
    for i in range(4):
        c.swept_section("Rear armour carrier", [back[i], back[(i + 1) % 4]], rear_prof,
                        lambda _p: rear_n, "frame", split_deg=26.0)
    for bx, bz in ((-.108, .654), (.108, .654), (.085, .802), (-.085, .802)):
        c.disk("Galland bolt", (bx, -.432 - (bz - .637) * .18, bz), .0038, .0048, "alloy", 6, (0, 1, 0))
    c.box("Rear armour centre mount", (0, -.446, .727), (.222, .016, .016), "frame", .002)
    c.plate("Rear head-plate", [(-.180, .378), (.180, .378), (.160, .645), (-.160, .645)],
            -.466, .026, "frame", .007)
    c.knob_sculpted("Headrest", 0.0, -.432, .614, .073, .024, .035, "leather")
    c.tube("Headrest welt", [(.072 * math.cos(math.tau * k / 48), -.432, .614 + .034 * math.sin(math.tau * k / 48))
                             for k in range(49)], .0016, "black", 1)
    for xq in (-.030, .030):
        c.tube("Headrest stitch", [(xq, -.4135, .590), (xq, -.4087, .603), (xq, -.4085, .614),
                                   (xq, -.4087, .625), (xq, -.4135, .638)], .0009, "black", 1)

    # Starboard canopy hinge bearings + port hinged side latch & red emergency jettison handle
    for y in (-.38, -.12, .14):
        hx = fuselage_outer_x(y, 0.435, fuse_bvh) - 0.010
        c.rod("Starboard hinge bearing", (hx - .010, y - .025, .445), (hx - .010, y + .025, .445),
              .010, "frame", 20)
        c.rod("Hinge pin", (hx - .010, y - .032, .445), (hx - .010, y + .032, .445), .0042, "steel", 12)

    # Forward port windscreen sill red canopy emergency jettison handle (Kabinennotzuggriff, Part 9A item 19)
    lx = -(fuselage_outer_x(0.46, 0.430, fuse_bvh) - 0.026)
    c.box("Hood latch bracket", (lx, .460, .432), (.020, .092, .020), "frame", .003)
    c.strip("Hood latch", (lx + .004, .426, .438), (lx + .018, .494, .466), .013, .015, "red")
    c.knob_sculpted("Hood latch ball", lx + .020, .498, .468, .0095, .0095, .0095, "red")
    c.placard_side("Kabinenabwurf", lx + .015, .458, .406, .082, .021, normal_x=1.0)


# ---------------------------------------------------------------------------
# Instrument Panel, SZKK 4 (30mm MK 108 + 2x MG 131), MW-50 & Revi 16B
# ---------------------------------------------------------------------------


def _front_fascia(c: Bf109K4ShowcaseCockpit, name: str, outline_xz: list[tuple[float, float]],
                  y_front: float, mat_key: str) -> bpy.types.Object:
    """Single-sided -Y front fascia polygon so panel-angle checks never see back faces."""
    verts = [(x, y_front, z) for x, z in outline_xz]
    obj = c.mesh(name, verts, [tuple(range(len(verts)))], mat_key, smooth=False)
    if obj.data.polygons[0].normal.y > 0:
        obj.data.flip_normals()
    return obj


def _eye_facing_axes(center, eye) -> tuple[Vector, Vector, Vector]:
    n = (Vector(eye) - Vector(center)).normalized()
    right = Vector((0.0, 0.0, 1.0)).cross(n).normalized()
    up = n.cross(right).normalized()
    return right, up, n


def _tilted_dial(c: Bf109K4ShowcaseCockpit, name: str, center, r: float, eye, tile_key: str) -> None:
    right, up, n = _eye_facing_axes(center, eye)
    cp = Vector(center)
    c.disk(f"{name} rim", tuple(cp - n * 0.005), r * 1.14, .007, "black", 24, tuple(n))
    n_seg = 28
    verts = [
        tuple(cp + n * 0.001 + right * (r * 0.94 * math.cos(math.tau * k / n_seg))
              + up * (r * 0.94 * math.sin(math.tau * k / n_seg)))
        for k in range(n_seg)
    ]
    d_obj = c.card(name, verts, [tuple(range(n_seg))], "dial")
    uv = d_obj.data.uv_layers.new().data
    for k in range(n_seg):
        a = math.tau * k / n_seg
        uv[k].uv = c.uv(tile_key, 0.5 + 0.48 * math.cos(a), 0.5 + 0.48 * math.sin(a))
    c.atlas_objects.add(d_obj)
    glass_verts = [
        tuple(cp + n * 0.003 + right * (r * 0.94 * math.cos(math.tau * k / n_seg))
              + up * (r * 0.94 * math.sin(math.tau * k / n_seg)))
        for k in range(n_seg)
    ]
    c.covers.append(c.mesh(f"{name} glass", glass_verts, [tuple(range(n_seg))], "glass", smooth=False))


def build_panel(c: Bf109K4ShowcaseCockpit, ext: dict) -> None:
    panel_start_objs = set(c.group.objects)
    panel_start_anim = len(c.animated_specs)

    # Main panel arch fitted strictly inside K-4 forward fuselage & lowered Canopy (zero exterior clipping)
    arch = [
        (-.304, .195), (.304, .195), (.308, .414), (.250, .488), (.180, .558),
        (.094, .602), (.020, .614), (-.092, .604), (-.180, .558), (-.250, .486), (-.308, .414),
    ]
    c.plate("Main instrument panel backing", arch, .592, .020, "frame", .003)
    _front_fascia(c, "Main instrument panel", arch, .5912, "panel")
    c.tube("Rolled panel brow", [(x * .97, .576, z) for x, z in arch[2:] + arch[:1]], .0090, "leather", 4)
    glare_rear = [(x * .98, .586, min(z + .002, .614)) for x, z in arch[2:11]]
    glare_front = [(x * .94, .634, min(z + .008, .618)) for x, z in arch[2:11]]
    c.skin("Glare shield hood", [glare_rear, glare_front], "frame", thickness=.005, smooth=True)

    # Shock-mounted Blindflugtafel six-pack sub-panel (Geräteträger)
    ft = [
        (-.192, .340), (.092, .340), (.092, .534),
        (-.095, .538), (-.192, .532),
    ]
    c.plate("FT shadow lip", [(x * .985, z) for x, z in ft], .578, .012, "rubber", .002)
    c.plate("FT instruments backing", ft, .566, .024, "frame", .0025)
    _front_fascia(c, "FT instruments carrier", ft, .5652, "blind")
    for x, z in ((-.178, .350), (-.178, .520), (.078, .522), (.078, .350)):
        c.disk("Resilient mount", (x, .558, z), .009, .013, "rubber", 16)
        c.screw((x, .548, z), .0036)

    # K-4 authentic 17-dial layout: 6 blind-flying + 8 engine/nav + clock + MW50 + PropPitch (0 overlaps)
    instruments = (
        ("Airspeed", -.142, .480, .035, "needle"),
        ("Horizon", -.045, .480, .041, "horizon"),
        ("Climb", .046, .480, .031, "needle"),
        ("Altitude", -.142, .388, .034, None),
        ("Direction", -.045, .388, .034, "card"),
        ("Homing", .046, .388, .028, None),
        ("MW50", .126, .548, .020, None),
        ("Pressure", .138, .474, .025, None),
        ("Coolant", .208, .474, .024, "needle"),
        ("Rpm", .138, .396, .032, "needle"),
        ("OilTemp", .214, .404, .024, "needle"),
        ("Boost", .138, .310, .031, "needle"),
        ("PropPitch", .214, .332, .024, None),
        ("Fuel", .206, .258, .025, "needle"),
        ("Clock", .136, .236, .024, None),
    )
    for i, (name, x, z, radius, action) in enumerate(instruments):
        y = .556 if i < 6 else .582
        c.box("Instrument square flange", (x, y + .003, z), (radius * 2.08, .011, radius * 2.08),
              "black", min(.008, radius * .19))
        c.instrument(name, x, y, z, radius, action)

    # Crisp Direction aircraft reference silhouette over compass face
    c.box("Direction aircraft spine", (-.045, .5402, .388), (.0018, .0016, .020), "ink", .0002)
    c.box("Direction aircraft wing", (-.045, .5402, .390), (.017, .0016, .0018), "ink", .0002)
    c.box("Direction aircraft tail", (-.045, .5402, .380), (.007, .0016, .0014), "ink", .0002)

    # K-4 MW-50 pressure gauge parked needle at ~0.7 kg/cm2 normal boost feed reading
    c.needle("NeedleMW50", (.126, .572, .548), .018, .0013)
    c.live[-1].rotation_euler = (0, math.radians(-18), 0)
    c.disk("MW50 pointer boss", (.126, .570, .548), .0030, .002, "black", 12)

    # K-4 dual oil/fuel pressure gauge: two parked pointers on the combined face.
    for needle_name, park_deg in (("NeedlePressureOil", 16.0), ("NeedlePressureFuel", -14.0)):
        c.needle(needle_name, (.138, .572, .474), .022, .0011)
        c.live[-1].rotation_euler = (0, math.radians(park_deg), 0)
    c.disk("Pressure pointer boss", (.138, .570, .474), .0032, .0022, "black", 12)

    # K-4 VDM propeller pitch clock dial: single boss (clock hands already rendered crisply on atlas face)
    c.disk("PropPitch pointer boss", (.214, .570, .332), .0028, .0020, "black", 12)

    # K-4 low-fuel warning light (Part 9A §II.9: ~10 minutes remaining; lamp beside Fuel contents gauge)
    c.box("LowFuelLamp housing", (.250, .578, .258), (.020, .028, .020), "frame", .003)
    low_fuel = c.disk("LowFuelLamp", (.250, .561, .258), .0060, .0060, "yellow", 20)
    c.live.append(low_fuel)
    c.disk("LowFuelLamp bezel", (.250, .564, .258), .0088, .0050, "steel", 20)

    c.face("Altimeter inner kilometre scale", (-.142, .550, .376), .011, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-.142, .546, .376), .010, .0008)
    c.needle("NeedleAltitude", (-.142, .543, .388), .031)
    c.disk("Altimeter pivot pin", (-.142, .541, .388), .0036, .002, "black", 14)

    # Integrated lower slip-ball inclinometer inside Horizon bezel (clean, zero Turn overhang)
    c.live.append(c.disk("SlipBall", (-.045, .545, .456), .0036, .005, "ink", 18))

    # Compact upper-left-center SZKK 3 (2x MG 131 round counters + selector toggle) tucked cleanly under brow
    c.box("SZKK box", (-.048, .568, .565), (.082, .026, .046), "frame", .005)
    c.placard_front("Szkk3", -.048, .554, .579, .072, .016)
    for idx, (cx, ckey) in enumerate(((-.066, "Counter065"), (-.030, "Counter300"))):
        c.box("Ammunition counter bezel", (cx, .5545, .557), (.024, .006, .022), "black", .002)
        c.badge(f"Ammunition counter drum {idx}", [
            (cx - .009, .5510, .549), (cx + .009, .5510, .549),
            (cx + .009, .5510, .565), (cx - .009, .5510, .565),
        ], key=ckey)
        c.covers.append(c.mesh("Ammunition counter glass", [
            (cx - .010, .5498, .548), (cx + .010, .5498, .548),
            (cx + .010, .5498, .566), (cx - .010, .5498, .566),
        ], [(0, 1, 2, 3)], "glass"))
    for sx in (-.083, -.013):
        c.screw((sx, .553, .566), .0024)

    # Undercarriage indicator housing (GearDownLeft, GearUp, GearDownRight)
    c.box("Undercarriage indicator housing", (-.246, .557, .358), (.078, .028, .046), "frame", .003)
    c.placard_front("Gear", -.246, .541, .370, .068, .016)
    for x, name, mat_key in (
        (-.267, "GearDownLeft", "blue"),
        (-.246, "GearUp", "red"),
        (-.225, "GearDownRight", "blue"),
    ):
        lens = c.disk(name, (x, .537, .346), .0065, .006, mat_key, 20)
        c.live.append(lens)
        c.disk("Gear lamp rim", (x, .540, .346), .0088, .004, "steel", 20)

    # Lower port Magneto selector (Zündschalter) + Primer pump T-handle + Brandhahn fuel pull
    c.box("Panel junction and magneto selector", (-.222, .576, .232), (.088, .060, .062), "black", .007)
    c.placard_front("Magneto", -.222, .544, .252, .060, .017)
    c.disk("Magneto rotary knob", (-.222, .538, .220), .015, .020, "red", 24)
    c.box("Ignition grip", (-.222, .525, .220), (.030, .010, .008), "black", .002)

    pull_handle(c, "Primer pump", (-.268, .5915, .300), (0, -1, 0), "black", length=.024, grip_w=.026)
    pull_handle(c, "Fuel shut-off pull", (.264, .5915, .300), (0, -1, 0), "red", length=.022, grip_w=.028)

    # Center-lower ZSK 244A ordnance panel & switch bank cleanly above low MK 108 breech (z_max <= 0.160)
    c.box("ZSK 244A ordnance box", (0.0, .574, .266), (.116, .024, .092), "frame", .005)
    c.box("ZSK 244A dark face", (0.0, .561, .266), (.106, .004, .082), "black", .002)
    c.placard_front("Zsk244", 0.0, .557, .295, .092, .021)
    for k in range(4):
        sx = -.036 + k * .024
        c.disk("Ordnance toggle base", (sx, .556, .262), .0055, .004, "steel", 14)
        c.rod("Ordnance toggle lever", (sx, .554, .262), (sx, .542, .269 if k % 2 == 0 else .255),
              .0020, "alloy", 10)
    c.placard_front("Cannon", -.016, .557, .236, .054, .016)
    c.disk("MW50 switch collar", (.034, .556, .236), .0068, .005, "red", 16)
    c.rod("MW50 switch lever", (.034, .554, .236), (.034, .542, .245), .0025, "red", 10)

    # Tilt entire instrument board -6 deg around X at (0, 0.585, 0.40) so dials face up toward pilot eye
    tilt_pivot = Vector((0.0, .585, .40))
    tilt_mat = (
        Matrix.Translation(tilt_pivot)
        @ Matrix.Rotation(math.radians(-6.0), 4, "X")
        @ Matrix.Translation(-tilt_pivot)
    )
    bpy.context.view_layer.update()
    for obj in list(c.group.objects):
        if obj not in panel_start_objs:
            obj.matrix_world = tilt_mat @ obj.matrix_world
    for idx_a in range(panel_start_anim, len(c.animated_specs)):
        nm, parts, piv, ax = c.animated_specs[idx_a]
        c.animated_specs[idx_a] = (nm, parts, tuple(tilt_mat @ Vector(piv)), ax)

    # Compact Lower-Clamped Revi 16B Reflector Gunsight (built AFTER tilt -> ReflectorPane 0.00 mm offset!)
    c.box("Revi coaming base", (.056, .528, .602), (.078, .084, .016), "frame", .004)
    for bx in (.028, .084):
        c.disk("Revi base bolt", (bx, .488, .606), .004, .005, "alloy", 6)
    c.placard_front("Fl52955", .056, .484, .602, .042, .016, tilt_deg=-24.0)
    c.tube("Revi Revihalterung", smooth_path([
        (.074, .512, .608), (.052, .484, .628), (.026, .456, .646), (.010, .439, .654),
    ], 5), .0125, "frame", 4)
    c.disk("Revi pivot hinge", (.052, .484, .628), .011, .022, "steel", 24, (1, 0, 0))
    knurled_handwheel(c, "Revi clamp thumbwheel", (.065, .484, .628), (1, 0, 0), .0080, .0024, "black",
                      teeth=18, spokes=0, hub_r=.0065, hub_len=.004)

    # Compact cylindrical/chamfered Revi 16B housing kept cleanly below -2 deg aim (collimator <= 0.691)
    revi = c.box("Revi 16 B casting", (0.0, .439, .656), (.062, .078, .054), "black", .012,
                 (math.radians(-16), 0, 0))
    revi.modifiers["Machined edges"].segments = 4
    for rz in (.642, .652, .662):
        c.box("Revi cooling rib", (0.0, .439, rz), (.068, .062, .0036), "frame", .001,
              (math.radians(-16), 0, 0))
    # Smooth curved leather crash pad cleanly across aft casting face
    c.box("Revi crash pad", (0.0, .398, .654), (.058, .016, .054), "leather", .008,
          (math.radians(-16), 0, 0), smooth=True)
    for sx in (-.015, .015):
        c.tube("Revi crash pad seam", [(sx, .3895, .636), (sx, .3935, .654), (sx, .3975, .672)], .0009, "black", 1)
    c.disk("Revi brightness knob", (-.036, .435, .654), .0085, .009, "brass", 16, (1, 0, 0))
    c.disk("Revi range knob", (.036, .435, .654), .0085, .009, "steel", 16, (1, 0, 0))
    coil_pts = [
        (.035 + .014 * math.cos(k * math.tau / 16), .457 + k * .0024, .640 - k * .002 + .008 * math.sin(k * math.tau / 16))
        for k in range(16)
    ]
    c.tube("Revi power coil", coil_pts, .0024, "rubber", 3)

    c.disk("Collimator rim", (0.0, .439, .684), .026, .010, "steel", 30, (0, 0, 1))
    c.disk("Collimator lens", (0.0, .439, .689), .021, .004, "blue", 28, (0, 0, 1))

    # Narrow 64 mm ReflectorPane centred at exact eye height (0.0, 0.445, 0.720 -> 0.00 mm offset, >= 35 mm aft of ArmourPane)
    reflector = [(-.032, .421, .690), (.032, .421, .690),
                 (.032, .469, .750), (-.032, .469, .750)]
    c.pane("ReflectorPane", reflector)
    rn = (Vector(reflector[1]) - Vector(reflector[0])).cross(Vector(reflector[3]) - Vector(reflector[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0036) for p in reflector]
    c.mesh("Reflector glass edge", [*reflector, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)
    for side in (-1, 1):
        ev, ef = corner_ear(
            reflector[0], reflector[1], reflector[3], side,
            glass_thickness=0.0036, overlap=0.0045, outboard=0.0065,
            top_in=0.007, top_out=0.016, below=0.005, front=0.0020, back=0.0020,
        )
        c.mesh("Revi corner clamp", ev, ef, "frame", smooth=False)

    # Hinged sun filter folded up cleanly along upper combiner edge inside lowered ArmourPane
    hinged_sun_filter(c, "Revi sun filter",
                      (-.028, .469, .750), (.028, .469, .750),
                      fold_dir=(0.0, -0.92, 0.39), depth=0.022,
                      frame_mat="frame", glass_mat="sun_filter")


# ---------------------------------------------------------------------------
# Port & Starboard Consoles, Controls, Fuel Sight Glass, Oxygen & Radio
# ---------------------------------------------------------------------------


def build_sidewalls(c: Bf109K4ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]

    # Port twin handwheels exported live as ElevatorTrimWheel & FlapLever (clear aft of Throttle quadrant)
    for anim_name, x_off, r, y, z, label, stripe_mat in (
        ("ElevatorTrimWheel", .098, .084, -.026, .258, "Trim", "red"),
        ("FlapLever", .074, .100, .008, .240, "Flap", "alloy"),
    ):
        wx = -(fuselage_outer_x(y, z, fuse_bvh) - x_off)
        points = [(wx, y + r * math.cos(math.tau * i / 64), z + r * math.sin(math.tau * i / 64)) for i in range(65)]
        wheel_parts = [
            knurled_handwheel(c, f"{label} handwheel", (wx, y, z), (1, 0, 0), r, .0088, "black",
                              teeth=int(math.tau * r / .0052), spokes=0, hub_r=0.0),
            c.tube("Handwheel index stripe", [(wx + .0075, a, b) for _, a, b in points[:16]], .0025, stripe_mat, 2),
            c.rod("Handwheel hub", (wx - .030, y, z), (wx + .016, y, z), .024, "frame", 32),
            c.disk("Handwheel hub cap", (wx + .017, y, z), .017, .004, "steel", 32, (1, 0, 0)),
        ]
        for i in range(5):
            a = math.tau * i / 5
            wheel_parts.append(
                c.strip("Pressed handwheel spoke", (wx, y, z),
                        (wx, y + r * .94 * math.cos(a), z + r * .94 * math.sin(a)), .016, .011, "steel")
            )
        c.animated_specs.append((anim_name, wheel_parts, (wx, y, z), None))

    # Central chain sprocket + endless dual roller chain descending into floor chain guard
    sx_sp = -(fuselage_outer_x(-.009, 0.248, fuse_bvh) - 0.064)
    c.disk("Trim chain sprocket", (sx_sp, -.009, .248), .028, .012, "steel", 24, (1, 0, 0))
    for k in range(12):
        ang = k * math.tau / 12
        c.box("Sprocket tooth", (sx_sp, -.009 + .029 * math.cos(ang), .248 + .029 * math.sin(ang)),
              (.008, .005, .005), "steel", .001)
    for dy_c in (-.024, .024):
        c.tube("Trim chain run", [(sx_sp, -.009 + dy_c, .242), (sx_sp - .006, -.009 + dy_c, .052)],
               .0042, "steel", 2)
    c.box("Chain guard box", (sx_sp - .004, -.009, .036), (.024, .072, .056), "frame", .004)

    # Un-mirrored Trim & Flap German stencil plates clearly above handwheels
    c.placard_side("Trim", -(fuselage_outer_x(-.150, .345, fuse_bvh) - .024), -.150, .345, .090, .023,
                   normal_x=1.0)
    px_tr = -(fuselage_outer_x(.020, .362, fuse_bvh) - .024)
    c.placard_side("Flap", px_tr, .020, .362, .090, .023, normal_x=1.0)

    # Port K-4 Throttle Quadrant + manual prop-pitch yellow/black thumb rocker + Radiator lever
    tx_q = -(fuselage_outer_x(.22, .30, fuse_bvh) - .066)
    # Lower sill-height Throttle quadrant + live ThrottleLever + MW-50 port console cock (item 25)
    c.box("Throttle quadrant casing", (tx_q, .221, .285), (.084, .196, .086), "frame", .014)
    c.box("Throttle slotted gate", (tx_q + .018, .221, .329), (.028, .170, .011), "steel", .003)
    c.placard_side("Power", tx_q + .044, .200, .285, .102, .025, normal_x=1.0)
    for y in (.165, .221, .279):
        c.screw((tx_q + .043, y, .308), .0040, (1, 0, 0))
    c.disk("Throttle friction wheel", (tx_q + .048, .276, .265), .014, .010, "black", 18, (1, 0, 0))

    thr_parts = [
        c.tube("Throttle lever", [(tx_q + .010, .221, .315), (tx_q + .016, .206, .354), (tx_q + .022, .184, .382)],
               .009, "steel", 4),
        c.rod("Throttle grip", (tx_q - .006, .184, .386), (tx_q + .050, .184, .386), .016, "black", 28),
        c.disk("Prop pitch switch collar", (tx_q + .052, .184, .386), .012, .007, "yellow", 20, (1, 0, 0)),
        c.box("Prop pitch rocker", (tx_q + .059, .184, .386), (.007, .016, .010), "black", .002),
    ]
    c.animated_specs.append(("ThrottleLever", thr_parts, (tx_q + .010, .221, .315), None))

    # Forward port console MW-50 boost cock switch (Part 9A item 25, well aft/above Radiator)
    c.box("MW50 console box", (tx_q + .012, .338, .376), (.038, .054, .032), "frame", .004)
    c.disk("MW50 console toggle base", (tx_q + .032, .338, .376), .0070, .005, "red", 16, (1, 0, 0))
    c.rod("MW50 console lever", (tx_q + .034, .338, .376), (tx_q + .052, .347, .386), .0026, "red", 10)
    c.placard_side("Mw50Cock", tx_q + .032, .338, .346, .086, .018, normal_x=1.0)

    # Manual radiator flap control lever (Kühlerklappen) + red knob (clear forward/below MW50)
    c.strip("Radiator lever", (tx_q + .005, .432, .258), (tx_q + .035, .408, .304), .016, .011, "steel")
    c.knob_sculpted("Radiator lever knob", tx_q + .042, .406, .308, .012, .012, .012, "red")
    c.placard_side("Radiator", tx_q + .040, .426, .240, .084, .022, normal_x=1.0)

    # Emergency undercarriage/flap release selector (Notausfahren)
    ex_w = -(fuselage_outer_x(.16, .16, fuse_bvh) - .046)
    c.box("Emergency release bracket", (ex_w, .160, .152), (.036, .078, .038), "frame", .004)
    c.rod("Emergency release lever", (ex_w + .014, .160, .152), (ex_w + .034, .188, .204), .0055, "steel", 12)
    c.knob_sculpted("Emergency release knob", ex_w + .038, .192, .210, .012, .012, .012, "red")
    c.placard_side("Emergency", ex_w + .020, .160, .118, .084, .022, normal_x=1.0)

    # Port wiring looms + aft sheet-metal map pocket (strictly inside tub wall)
    for i in range(2):
        cable_loom(c, "Port wiring loom", [
            (-.282, .491, .250 + i * .026), (-.288, .308, .184 + i * .026),
            (-.295, .030, .146 + i * .026), (-.282, -.43, .160 + i * .026),
        ], strands=4, r=.0025, mat_key="rubber", up=(1.0, 0.0, 0.0))
    mp_x = -(fuselage_outer_x(-.25, .20, fuse_bvh) - .036)
    c.box("Port map case", (mp_x, -.255, .205), (.040, .145, .122), "frame", .006)
    c.box("Port map case rim", (mp_x + .004, -.255, .268), (.044, .148, .010), "frame", .003)

    # Starboard Electrical Breaker Panel (Bordnetz-Selbstschalter, clean recessed Bakelite face)
    bx_w = fuselage_outer_x(.220, .276, fuse_bvh) - .052
    c.box("Electrical breaker housing", (bx_w, .220, .276), (.054, .258, .180), "frame", .011)
    c.box("Breaker Bakelite face", (bx_w - .029, .220, .276), (.014, .226, .142), "black", .006)
    c.placard_side("Electrical", bx_w - .038, .220, .334, .200, .024, normal_x=-1.0)
    for i in range(12):
        y, z = .145 + .030 * (i % 6), .240 + .050 * (i // 6)
        c.disk("Breaker collar", (bx_w - .037, y, z), .0095, .005, "steel", 18, (1, 0, 0))
        c.disk("Breaker cap", (bx_w - .041, y, z), .0065, .007, "black", 16, (1, 0, 0))
        c.disk("Breaker head", (bx_w - .045, y, z), .0044, .0025, "red" if i in (2, 7) else "ink", 14, (1, 0, 0))

    # Starboard FuG 16ZY Radio Control Box (y ~ -0.17, z ~ 0.295)
    rx_w = fuselage_outer_x(-.17, .295, fuse_bvh) - .056
    c.box("FuG control box", (rx_w, -.170, .295), (.080, .178, .104), "frame", .012)
    c.box("FuG front bezel", (rx_w - .042, -.170, .295), (.010, .158, .086), "black", .004)
    c.placard_side("Radio", rx_w - .049, -.170, .326, .150, .024, normal_x=-1.0)
    for y in (-.222, -.170, -.118):
        c.disk("Radio knob", (rx_w - .052, y, .292), .013, .013, "black", 24, (1, 0, 0))
        c.disk("Radio knob collar", (rx_w - .046, y, .292), .016, .004, "alloy", 20, (1, 0, 0))
        c.screw((rx_w - .048, y, .264), .0026, (-1, 0, 0))
    c.tube("FuG braided cable", [
        (rx_w - .030, -.110, .248), (rx_w - .025, -.055, .210), (rx_w - .010, .040, .185),
    ], .0045, "rubber", 3)

    # Starboard Painted Yellow Fuel Line with compact transparent Kraftstoff-Schauglas (item 64)
    fuel_pts = [
        (.250, .594, .376), (.292, .380, .410), (.294, .250, .416),
        (.296, .080, .400), (.296, -.040, .383), (.268, -.245, .282), (.256, -.382, .200),
    ]
    fuel_path = smooth_path(fuel_pts, 5)
    sg_i0 = max(2, len(fuel_path) // 2 - 2)
    sg_i1 = min(len(fuel_path) - 2, sg_i0 + 5)
    c.tube("Fuel feed line fore", fuel_path[:sg_i0 + 1], .0072, "yellow", 3)
    c.tube("Fuel feed line aft", fuel_path[sg_i1 - 1:], .0072, "yellow", 3)
    c.tube("Fuel fluid column", fuel_path[sg_i0:sg_i1], .0054, "fuel_fluid", 3)
    c.tube("Fuel sight glass", fuel_path[sg_i0:sg_i1], .0078, "fuel_glass", 3)
    for p in (fuel_path[sg_i0], fuel_path[sg_i1 - 1], fuel_pts[1], fuel_pts[-2]):
        c.rod("Fuel line ferrule", (p[0], p[1] - .010, p[2]), (p[0], p[1] + .010, p[2]), .0094, "brass", 18)
        c.box("Fuel line wall clip", (p[0] + .015, p[1], p[2]), (.028, .012, .012), "frame", .003)
    c.placard_side("FuelLine", bx_w - .035, .265, .362, .122, .024, normal_x=-1.0)

    # Starboard Angled Auer Oxygen Panel (O2-Druckmesser item 63 + O2-Wächter blinker item 62)
    ox_w = fuselage_outer_x(.045, .285, fuse_bvh) - .048
    eye_v = Vector((0.0, -0.05, 0.72))
    c.box("Oxygen regulator console", (ox_w + .004, .045, .285), (.054, .126, .084), "blue", .010,
          (0.0, math.radians(-38.0), 0.0))
    _tilted_dial(c, "Oxygen", (ox_w - .022, .018, .302), .022, eye_v, "Oxygen")
    _tilted_dial(c, "OxygenFlow", (ox_w - .022, .070, .302), .019, eye_v, "OxygenFlow")
    c.disk("Oxygen valve handwheel", (ox_w - .030, .074, .248), .016, .009, "blue", 20, (1, 0, 0))
    c.placard_side("OxygenValve", ox_w - .026, .045, .342, .094, .022, normal_x=-1.0)

    # Corrugated dark rubber oxygen breathing hose (ribbed rubber PBR + sweeping loop toward pilot shoulder)
    hose_pts = [
        (ox_w - .022, .074, .226), (ox_w - .036, .010, .184),
        (ox_w - .030, -.090, .158), (ox_w - .015, -.205, .176),
    ]
    corrugated_hose(c, "Oxygen breathing hose", hose_pts, .0095, "rubber")
    for i in range(3):
        c.tube("Oxygen plumbing", [
            (ox_w - .014, .045 + i * .014, .232), (ox_w - .002, .095 + i * .018, .175),
            (.225, .17 + i * .018, .105), (.205, .28 + i * .018, .084),
        ], .0045, "blue")

    for i in range(2):
        cable_loom(c, "Starboard cable loom", [
            (.268, .509, .204 + i * .030), (.276, .350, .166 + i * .022),
            (.282, .159, .129 + i * .024), (.248, -.42, .096 + i * .028),
        ], strands=5 - i, r=.0025, mat_key="rubber", up=(-1.0, 0.0, 0.0))

    # Floor conduits, conduit saddles, seat rail ribs, aft gussets & cable rollers
    for side in (-1, 1):
        cx = side * .196
        c.tube("Heelboard equipment conduit", [
            (cx, -.35, .022), (cx, .215, .022), (cx, .376, .022), (cx, .550, .088),
        ], .0085, "frame", 3)
        for y in (-.299, -.206, -.104, .020, .126, .220, .315, .411):
            c.box("Conduit saddle", (cx, y, .022), (.040, .017, .020), "steel", .004)
            for dx in (-.014, .014):
                c.screw((cx + dx, y, .034), .0036, (0, 0, 1))
            c.box("Floor cover seam", (side * .130, y, .015), (.115, .004, .006), "rubber", .001)
        for i in range(9):
            y = -.371 + i * .061
            c.box("Fluted seat rail reinforcement", (side * .206, y, .106), (.024, .042, .036), "frame", .006)
            c.screw((side * .208, y, .126), .0035, (0, 0, 1))
        plate = [
            (side * .216, -.460, .416), (side * .284, -.280, .426),
            (side * .284, -.275, .394), (side * .212, -.458, .382),
        ]
        for i in range(len(plate)):
            c.strip("Aft shoulder gusset", plate[i], plate[(i + 1) % len(plate)], .011, .011, "frame")
        for i in range(6):
            gx = side * (.220 + i * .011)
            gy = -.452 + i * .030
            c.screw((gx, gy, .416), .0032, (-side, 0, 1))
            c.screw((gx, gy, .386), .0032, (-side, 0, 1))
        for dy in (-.410, -.335):
            c.disk("Rear cable roller", (side * .238, dy, .354), .024, .016, "steel", 24, (1, 0, 0))
            c.disk("Cable roller bearing", (side * .226, dy, .354), .010, .010, "black", 18, (1, 0, 0))
            for dz in (-.020, .019):
                c.screw((side * .228, dy + .022, .354 + dz), .0034, (-side, 0, 0))

    for x in (-.062, .058):
        y = .600
        c.tube("Panel cable run", [
            (x, .602, .183), (x, .606, .120), (x, .586, .071), (x, .488, .058), (x, .348, .048),
        ], .0085, "rubber")
        for z in (.105, .127, .149, .171):
            c.disk("Cable gland", (x, y, z), .012, .012, "frame", 18, (0, 0, 1))


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: Bf109K4ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    rings = []
    for y in (-.58, -.35, -.10, .15, .41, .615):
        ox = fuselage_outer_x(y, 0.42, fuse_bvh) - 0.016
        rings.append([
            (ox, y, 0.42), (.88 * ox, y, .15), (.48 * ox, y, -.01),
            (-.48 * ox, y, -.01), (-.88 * ox, y, .15), (-ox, y, 0.42),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-.295, .195), (.295, .195), (.300, .412), (.242, .486),
        (.174, .556), (.092, .600), (.020, .612), (-.090, .602),
        (-.176, .556), (-.244, .484), (-.300, .412),
    ], .602, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-.172, .39), (.172, .39), (.152, .640), (-.152, .640),
    ], -.462, .012, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="bf109k4_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "bf109k4_cockpit_atlas.png")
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
            for key in ("crinkle", "metal", "frame", "rlm02", "rubber")
        }

        c = Bf109K4ShowcaseCockpit(atlas_path, surface_maps)
        build_tub(c, ext)
        build_canopy(c, ext)
        build_panel(c, ext)
        build_sidewalls(c, ext)
        build_shadow_proxy(c, ext)
        c.export(output)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_bf109k4_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/bf109-k4/model/bf109-k4_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/bf109-k4/model/bf109-k4_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
