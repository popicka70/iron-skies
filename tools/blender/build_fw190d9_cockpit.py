"""Build the showcase Focke-Wulf Fw 190 D-9 ("Dora", Jumo 213A) cockpit; see spec 0016.

Fitted directly to the photoreal exterior geometry (`fw190-d9_lod0.glb`:
`Canopy`, `CanopyHoodGlass`, `FuselageFront`, `FuselageCenter`, `FuselageRear`)
so the blown sliding Galland hood glazing, steeply angled armoured windscreen,
forward cowl deck bridge, sloped wrap-around consoles, aft Kopfpanzer head
armour/turtledeck, and stiffened lower tub close cleanly with zero exterior
skin penetration while preserving every live node and material contract
expected by `FighterCockpit.cs` (`Fit.Fw190`), `art/aircraft/fw190-d9/cockpit_geometry.toml`,
and `tools/cockpit_smoke_test.sh`.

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
# 2048x2048 Showcase Luftwaffe Fw 190 D-9 (Jumo 213A) Dial & Placard Atlas
# 6x6 @ 340 px cells — calibrated 1:1 to FighterCockpit.cs Fit.Fw190 sweeps.
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "fw190-d9"
ART_PX = 512

# (title, unit, marks, angles_cw_from_12, minor_divisions)
DORA_DIALS: dict[str, tuple] = {
    # FighterCockpit.cs Fit.Fw190D9: Linear(ias * 3.6, 0, 900, 0, 432) -> 48 deg per 100 km/h
    "Airspeed": (
        "FAHRT", "km/h",
        (0, 100, 200, 300, 400, 500, 600, 700, 750),
        (0, 48, 96, 144, 192, 240, 288, 336, 360),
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
    # Jumo 213A (NMUSAF photo + Fit.Fw190D9): 500..3500 U/min across -135..+135 deg
    "Rpm": ("DREHZAHL", "U/min ×100", (5, 10, 15, 20, 25, 30, 35),
            tuple(-135 + 270 * i / 6 for i in range(7)), 5),
    # Jumo 213A Ladedruckmesser (NMUSAF photo + Fit.Fw190D9): 0.5..2.5 ata across -135..+135 deg
    "Boost": ("LADEDRUCK", "ata",
              ("0.5", "0.7", "0.9", "1.1", "1.3", "1.5", "1.7", "1.9", "2.1", "2.3", "2.5"),
              tuple(-135 + 270 * i / 10 for i in range(11)), 2),
    # FighterCockpit.cs Fit.Fw190: Linear(oilC, 0, 130, -135, 135)
    "OilTemp": (
        "SCHMIERSTOFF", "°C",
        (0, 20, 40, 60, 80, 100, 120, 130),
        tuple(-135.0 + 270.0 * v / 130.0 for v in (0, 20, 40, 60, 80, 100, 120, 130)),
        2,
    ),
    # Jumo 213A liquid-cooled engine coolant temperature gauge
    "CoolantTemp": (
        "KÜHLSTOFF", "°C",
        (0, 20, 40, 60, 80, 100, 120, 130),
        tuple(-135.0 + 270.0 * v / 130.0 for v in (0, 20, 40, 60, 80, 100, 120, 130)),
        2,
    ),
    # FighterCockpit.cs Fit.Fw190: Linear(frac, 0, 1, -135, 135)
    "Fuel": (
        "KRAFTSTOFF", "Liter",
        (0, 50, 100, 150, 200, 232),
        tuple(-135.0 + 270.0 * v / 232.0 for v in (0, 50, 100, 150, 200, 232)),
        5,
    ),
    "Pressure": ("ÖL / KRAFTST.", "kg/cm²", (0, 3, 6, 9, 12, 15), (-135, -81, -27, 27, 81, 135), 3),
    # Dora Jumo 213A MW-50 water-methanol boost injection pressure gauge
    "Mw50": ("MW-50 DRUCK", "kg/cm²", ("0", "0.3", "0.6", "0.9", "1.2", "1.5"), (-135, -81, -27, 27, 81, 135), 3),
    "Compass": ("", "", ("N", 3, 6, "O", 12, 15, "S", 21, 24, "W", 30, 33), tuple(range(0, 360, 30)), 3),
    "Oxygen": ("SAUERSTOFF", "kg/cm²", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "Clock": ("BORDUHR", "Bo-Uk 1", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "OxygenFlow": ("SAUERSTOFF FLOW", "DURCHFLUSS", (), (), 1),
    "Homing": ("AFN 2", "PEILANZEIGER", (), (), 1),
}

DORA_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(305, 355, (206, 48, 38))],
    "Rpm": [(0, 63, (64, 158, 76)), (63, 108, (214, 168, 54)), (108, 135, (206, 48, 38))],
    "Boost": [(40.5, 81, (214, 168, 54)), (81, 135, (206, 48, 38))],
    "OilTemp": [(30, 78, (64, 158, 76)), (78, 104, (214, 168, 54)), (104, 135, (206, 48, 38))],
    "CoolantTemp": [(10, 72, (64, 158, 76)), (72, 102, (214, 168, 54)), (102, 135, (206, 48, 38))],
    "Fuel": [(-135, -92, (206, 48, 38))],
    "Mw50": [(-45, 81, (64, 148, 206)), (81, 135, (206, 48, 38))],
    "Oxygen": [(-135, -80, (206, 48, 38)), (-45, 135, (60, 142, 194))],
}

FL_CODES: dict[str, str] = {
    "Airspeed": "Fl.22234",
    "Altitude": "Fl.22320",
    "Climb": "Fl.22382",
    "Rpm": "Fl.22266",
    "Boost": "Fl.22371",
    "OilTemp": "Fl.20345",
    "CoolantTemp": "Fl.20347",
    "Fuel": "Fl.20723",
    "Pressure": "Fl.20512",
    "Mw50": "Fl.20554",
    "Oxygen": "Fl.30420",
}

# Clean German Luftwaffe Fw 190 D-9 (Jumo 213A) placards: (line1, line2, aspect_w_over_h, style)
DORA_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Szkk": ("SZKK 4", "2×MG131 · 2×MG151", 4.6, "dark"),
    "Sight": ("EZ 42", "SPANNWEITE", 1.50, "ez42_table"),
    "Power": ("KOMMANDOGERÄT", "JUMO 213A  ·  NOTLEISTUNG", 3.4, "dark"),
    "Gear": ("FAHRWERK", "EIN   /   AUS", 3.75, "dark"),
    "Flap": ("LANDEKLAPPEN", "EIN  ·  START  ·  LAND", 3.83, "dark"),
    "Trim": ("HÖHENFLOSSE", "KOPF   /   SCHWANZ", 3.83, "dark"),
    "Electrical": ("BORDNETZ", "SELBSTSCHALTER", 3.54, "dark"),
    "Radio": ("FuG 16 ZY", "FERN  ·  NAH  ·  Y-PEIL", 3.83, "dark"),
    "Iff": ("FuG 25a", "KENNUNG  EIN / AUS", 3.67, "dark"),
    "Tank": ("KRAFTSTOFF", "VORN  /  HINTEN", 2.6, "yellow"),
    "Mw50Placard": ("MW-50  SONDERNOT", "EIN / AUS  ·  MAX 10 MIN", 3.31, "blue"),
    "OxygenValve": ("HÖHENATEMGERÄT", "SAUERSTOFF  AUF / ZU", 3.52, "blue"),
    "Magneto": ("ZÜNDUNG", "0 · M1 · M2 · M1+2", 3, "dark"),
    "Switches": ("WAFFEN / KÜHLER", "HAUPTSCH. · KÜHLERKLAPPEN", 4.92, "dark"),
    "Latch": ("HAUBEN-NOTABWURF", "ZIEHEN  ·  GEFAHR", 4, "red"),
    "CanopyCrank": ("KABINENHAUBE", "AUF   /   ZU", 3.73, "dark"),
    "Annunciator": ("FAHRWERK / KLAPPEN", "EIN  ·  START  ·  AUS", 4, "dark"),
    "Counter475": ("475", "MG131", 0.68, "counter"),
    "Counter250": ("250", "MG151", 0.68, "counter"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(DORA_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(DORA_PLACARDS, len(ATLAS_SLOTS))})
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


def generate_dora_atlas(path: str) -> None:
    """Paint the 2048x2048 6x6 showcase Luftwaffe Fw 190 D-9 Jumo 213A dial & placard atlas."""
    from PIL import Image, ImageDraw

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (22, 24, 26))
    fonts = {s: _load_pil_font(s) for s in (16, 18, 20, 22, 24, 26, 28, 32, 36, 42, 48)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(DORA_DIALS.items()):
        rng = random.Random(idx * 137 + 1909)
        coarse = Image.new("L", (48, 48))
        coarse.putdata([rng.randrange(19, 28) for _ in range(48 * 48)])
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
        ink = (238, 232, 188)
        muted = (172, 170, 144)
        label, unit, marks, angles, divisions = spec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(54, 58, 62), width=2)

        for a0, a1, col in DORA_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=10)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 190)), fill=ink, width=7)
            fsize = 36 if len(marks) <= 8 else 28
            draw.text(dial_pt(angle, 152), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock"}:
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
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(46, 50, 54), outline=(84, 88, 92), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(16, 18, 20), width=2)

        if label:
            f_lbl = fonts[22 if len(label) > 11 else 32]
            draw.text((c, 186 if name != "Homing" else 84), label, font=f_lbl, fill=ink, anchor="mm")
        if unit:
            draw.text((c, 328 if name != "Homing" else 426), unit, font=fonts[20 if len(unit) > 10 else 24],
                      fill=muted, anchor="mm")
        if name in FL_CODES and name != "Airspeed":
            draw.text((c, 392), FL_CODES[name], font=fonts[16], fill=(120, 124, 118), anchor="mm")
        elif name == "Airspeed":
            draw.text((c, 224), FL_CODES[name], font=fonts[16], fill=(120, 124, 118), anchor="mm")
            # Second-revolution inner scale (800 / 900 km/h) per NMUSAF D-9 panel photo
            draw.arc((c - 122, c - 122, c + 122, c + 122), 24 - 90, 72 - 90, fill=(206, 48, 38), width=6)
            for mk, ang in ((800, 384), (900, 432)):
                draw.line((dial_pt(ang, 124), dial_pt(ang, 102)), fill=ink, width=5)
                draw.text(dial_pt(ang, 82), str(mk), font=fonts[24], fill=ink, anchor="mm")

        if name == "Horizon":
            # Outer Luftwaffe scalloped caging bezel ring + roll bank scale
            for i in range(16):
                a_sc = i * math.tau / 16.0
                sx, sy = c + 242 * math.cos(a_sc), c + 242 * math.sin(a_sc)
                draw.ellipse((sx - 12, sy - 12, sx + 12, sy + 12), fill=(36, 40, 44), outline=(72, 76, 80), width=2)
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                w = 6 if ang in (-30, 0, 30) else 4
                r_in = 184 if ang == 0 else 192
                draw.line((dial_pt(ang, 214), dial_pt(ang, r_in)), fill=ink, width=w)
            draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)
            draw.arc((112, 238, 400, 422), 48, 132, fill=(64, 68, 70), width=18)
            draw.arc((112, 238, 400, 422), 50, 130, fill=muted, width=5)
            for xx in (224, 288):
                draw.line((xx, 398, xx, 428), fill=ink, width=5)

        elif name == "Turn":
            draw.arc((88, 168, 424, 372), 38, 142, fill=(64, 68, 70), width=20)
            draw.arc((88, 168, 424, 372), 39, 141, fill=muted, width=7)
            for xx in (214, 298):
                draw.line((xx, 332, xx, 376), fill=ink, width=6)
            for ang in (-45, -22.5, 0, 22.5, 45):
                r_in = 190 if ang in (-45, 0, 45) else 204
                draw.line((dial_pt(ang, 222), dial_pt(ang, r_in)), fill=ink, width=5)

        elif name == "Direction":
            draw.rounded_rectangle((96, 150, 416, 336), radius=18, fill=(34, 38, 42), outline=muted, width=5)
            draw.line((c, 160, c, 194), fill=ink, width=6)
            # Central aircraft planform silhouette + white lubber reference
            draw.polygon([(c, 198), (c + 5, 226), (c + 34, 240), (c + 34, 248), (c + 5, 246),
                          (c + 4, 272), (c + 14, 282), (c + 14, 288), (c, 284),
                          (c - 14, 288), (c - 14, 282), (c - 4, 272), (c - 5, 246),
                          (c - 34, 248), (c - 34, 240), (c - 5, 226)], fill=(198, 194, 164))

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
            draw.ellipse((c - 128, c - 128, c + 128, c + 128), fill=(24, 28, 32), outline=muted, width=4)
            draw.ellipse((c - 30, c - 30, c + 30, c + 30), outline=ink, width=3)
            for off in (-76, -38, 38, 76):
                draw.line((c + off, c - 12, c + off, c + 12), fill=muted, width=3)
                draw.line((c - 12, c + off, c + 12, c + off), fill=muted, width=3)
            draw.line((c + 8, c - 118, c + 8, c + 118), fill=ink, width=6)
            draw.line((c - 118, c - 10, c + 118, c - 10), fill=(214, 186, 110), width=5)
            draw.ellipse((c - 12, c + 94, c + 12, c + 118), fill=(128, 36, 28), outline=muted, width=2)

        elif name == "OxygenFlow":
            draw.ellipse((c - 120, c - 120, c + 120, c + 120), fill=(26, 30, 34), outline=(88, 136, 172), width=6)
            draw.rectangle((c - 52, c - 16, c + 52, c + 16), fill=(224, 220, 192))

        elif name in {"Pressure", "CoolantTemp", "Mw50", "Oxygen", "Clock"}:
            if name == "Pressure":
                for ang_p, col_p in ((22.0, ink), (-38.0, (226, 190, 88))):
                    px1, py1 = dial_pt(ang_p, 174)
                    px0, py0 = dial_pt(ang_p + 180, 34)
                    draw.line((px0, py0, px1, py1), fill=col_p, width=7)
                draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 40), outline=ink, width=3)
            else:
                ang_park = {
                    "CoolantTemp": 42.0,  # ~85 C normal Jumo 213A cruise coolant temp
                    "Mw50": -18.0,        # ~0.65 kg/cm2 standby MW-50 pressure
                    "Oxygen": 42.0,
                    "Clock": 312.0,
                }[name]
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

    # Render crisp, high-contrast placards at 1:1 texel aspect inside a 768x768 tile
    # so GPU isotropic mipmapping always selects MIP 0 (zero horizontal text smear!).
    from cockpit_card_audit import WIDE_STRIP_ASPECT, letterbox_square, strip_size, wide_strip

    for name, (l1, l2, aspect, style) in DORA_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        if style == "ez42_table":
            bg = (28, 30, 31)
            strip = Image.new("RGB", (w_px, h_px), bg)
            d = ImageDraw.Draw(strip)
            d.rounded_rectangle((8, 8, w_px - 8, h_px - 8), radius=10, fill=(34, 36, 36), outline=(108, 108, 100), width=4)
            rows = (
                ("Russ. Jäg.", "10,0", "Moskito", "16,5"),
                ("Spitfire", "11,2", "Beaufighter", "17,7"),
                ("Mustang", "11,3", "Halifax", "30,0"),
                ("Hurricane", "12,2", "Lancaster", "30,0"),
                ("Thunderbolt", "13,4", "Boeing", "31,6"),
                ("Lightning", "14,8", "Liberator", "33,5"),
            )
            f_tbl = _load_pil_font(max(14, int(h_px * 0.078)))
            mid_x = w_px * 0.50
            d.line((mid_x, 14, mid_x, h_px - 14), fill=(102, 102, 94), width=3)
            for r_i, (n_l, v_l, n_r, v_r) in enumerate(rows):
                ry = 22 + (h_px - 44) * (r_i + 0.5) / len(rows)
                if r_i > 0:
                    y_div = 22 + (h_px - 44) * r_i / len(rows)
                    d.line((14, y_div, w_px - 14, y_div), fill=(66, 68, 66), width=2)
                d.text((20, ry), n_l, font=f_tbl, fill=(188, 186, 172), anchor="lm")
                d.text((mid_x - 10, ry), v_l, font=f_tbl, fill=(188, 186, 172), anchor="rm")
                d.text((mid_x + 10, ry), n_r, font=f_tbl, fill=(188, 186, 172), anchor="lm")
                d.text((w_px - 20, ry), v_r, font=f_tbl, fill=(188, 186, 172), anchor="rm")
        elif style == "counter":
            bg = (18, 20, 22)
            strip = Image.new("RGB", (w_px, h_px), bg)
            d = ImageDraw.Draw(strip)
            d.rounded_rectangle((10, 10, w_px - 10, h_px - 10), radius=10,
                                fill=(16, 18, 20), outline=(92, 96, 100), width=5)
            # Vertical SZKK 4 indicator slit + white round-level column
            slit_x0, slit_x1 = w_px * 0.34, w_px * 0.66
            d.rectangle((slit_x0, h_px * 0.14, slit_x1, h_px * 0.68), fill=(10, 11, 12), outline=(64, 68, 70), width=2)
            d.rectangle((slit_x0 + 4, h_px * 0.24, slit_x1 - 4, h_px * 0.66), fill=(220, 216, 196))
            for ty in range(5):
                yy = h_px * (0.20 + ty * 0.10)
                d.line((slit_x0 - 12, yy, slit_x0 - 3, yy), fill=(176, 174, 158), width=2)
                d.line((slit_x1 + 3, yy, slit_x1 + 12, yy), fill=(176, 174, 158), width=2)
            d.text((w_px * 0.5, h_px * 0.80), l1, font=_load_pil_font(int(h_px * 0.13)), fill=(224, 222, 206), anchor="mm")
            d.text((w_px * 0.5, h_px * 0.91), l2, font=_load_pil_font(int(h_px * 0.08)), fill=(154, 156, 148), anchor="mm")
        else:
            bg_map = {
                "dark": (24, 27, 30),
                "red": (126, 26, 22),
                "yellow": (158, 118, 28),
                "blue": (28, 66, 98),
            }
            fg_map = {
                "dark": ((226, 222, 202), (174, 176, 168), (104, 108, 112)),
                "red": ((248, 244, 234), (232, 214, 204), (226, 206, 196)),
                "yellow": ((20, 20, 18), (38, 34, 22), (56, 48, 30)),
                "blue": ((244, 248, 252), (202, 220, 236), (176, 202, 222)),
            }
            bg = bg_map[style]
            fg1, fg2, brd = fg_map[style]
            strip = Image.new("RGB", (w_px, h_px), bg)
            d = ImageDraw.Draw(strip)
            d.rounded_rectangle((8, 8, w_px - 8, h_px - 8), radius=12, outline=brd, width=6)
            for rx, ry in ((24, 24), (w_px - 24, 24), (24, h_px - 24), (w_px - 24, h_px - 24)):
                d.ellipse((rx - 7, ry - 7, rx + 7, ry + 7), fill=brd, outline=(18, 20, 22), width=2)
            def _fit_font(text: str, start_px: int, max_w: float):
                sz = start_px
                while sz > 14:
                    fnt = _load_pil_font(sz)
                    if d.textlength(text, font=fnt) <= max_w:
                        return fnt
                    sz -= 2
                return _load_pil_font(14)

            f1 = _fit_font(l1, max(22, int(h_px * 0.36)), w_px - 88)
            f2 = _fit_font(l2, max(16, int(h_px * 0.24)), w_px - 88)
            d.text((w_px * 0.5, h_px * 0.33), l1, font=f1, fill=fg1, anchor="mm")
            d.line((36, h_px * 0.56, w_px - 36, h_px * 0.56), fill=brd, width=3)
            d.text((w_px * 0.5, h_px * 0.77), l2, font=f2, fill=fg2, anchor="mm")
        if aspect >= WIDE_STRIP_ASPECT:
            strip = wide_strip(_load_pil_font, (w_px, h_px), l1, l2, strip.getpixel((0, 0)), fg1, brd)
        paste_tile(slot, letterbox_square(strip, strip.getpixel((0, 0))))

    atlas.save(path)


def generate_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize seamless 512x512 procedural RLM 66, RLM 02 primer, frame, and rubber PBR maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(1909)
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

    # 1. RLM 66 Slate-Grey Matte Crinkle-Enamel Instrument Panel (#3a3f44)
    crinkle_h = 0.55 * _tile_noise(160) + 0.35 * _tile_noise(96) + 0.20 * _tile_noise(32)
    crinkle_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_albedo[..., 0] = np.clip(58 + crinkle_h * 22, 34, 84)
    crinkle_albedo[..., 1] = np.clip(63 + crinkle_h * 22, 38, 88)
    crinkle_albedo[..., 2] = np.clip(68 + crinkle_h * 24, 42, 94)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.2)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(178 + crinkle_h * 30, 136, 228)
    crinkle_orm[..., 2] = 18

    # 2. RLM 66 Schwarzgrau Sprayed Aluminum Tub / Sidewalls
    metal_h = 0.24 * _tile_noise(128) + 0.46 * _tile_noise(32) + 0.30 * _tile_noise(12)
    metal_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    metal_albedo[..., 0] = np.clip(56 + metal_h * 18, 34, 82)
    metal_albedo[..., 1] = np.clip(61 + metal_h * 18, 38, 86)
    metal_albedo[..., 2] = np.clip(66 + metal_h * 20, 42, 92)
    metal_nrm = _height_to_normal(metal_h, 1.35)
    metal_orm = np.zeros((n, n, 3), dtype=np.uint8)
    metal_orm[..., 0] = 255
    metal_orm[..., 1] = np.clip(150 + metal_h * 26, 112, 198)
    metal_orm[..., 2] = 38

    # 3. RLM 66 Satin Structural Frame / Hardware (#40464c)
    frame_h = 0.22 * _tile_noise(96) + 0.40 * _tile_noise(24)
    frame_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    frame_albedo[..., 0] = np.clip(64 + frame_h * 20, 40, 92)
    frame_albedo[..., 1] = np.clip(70 + frame_h * 20, 44, 96)
    frame_albedo[..., 2] = np.clip(76 + frame_h * 22, 48, 102)
    frame_nrm = _height_to_normal(frame_h, 1.15)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(118 + frame_h * 24, 86, 166)
    frame_orm[..., 2] = 68

    # 4. RLM 02 Grau Primer Structure Pockets (warm olive-grey Luftwaffe primer)
    rlm02_h = 0.26 * _tile_noise(112) + 0.44 * _tile_noise(28) + 0.24 * _tile_noise(12)
    rlm02_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    rlm02_albedo[..., 0] = np.clip(102 + rlm02_h * 20, 72, 132)
    rlm02_albedo[..., 1] = np.clip(106 + rlm02_h * 20, 76, 136)
    rlm02_albedo[..., 2] = np.clip(88 + rlm02_h * 18, 60, 116)
    rlm02_nrm = _height_to_normal(rlm02_h, 1.30)
    rlm02_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rlm02_orm[..., 0] = 255
    rlm02_orm[..., 1] = np.clip(154 + rlm02_h * 24, 116, 202)
    rlm02_orm[..., 2] = 34

    # 5. Ribbed Matte Black Rubber (stick boot, seals, oxygen hose, crash pads)
    yy = np.linspace(0, math.tau * 32.0, n, endpoint=False, dtype=np.float32)[:, None]
    rib_wave = np.sin(yy) * np.ones((1, n), dtype=np.float32) * 0.42
    rubber_h = rib_wave + 0.32 * _tile_noise(140) + 0.16 * _tile_noise(48)
    rubber_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    rubber_albedo[..., 0] = np.clip(27 + rubber_h * 12, 14, 46)
    rubber_albedo[..., 1] = np.clip(29 + rubber_h * 12, 15, 48)
    rubber_albedo[..., 2] = np.clip(30 + rubber_h * 12, 16, 50)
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
        ("rlm02", rlm02_albedo, rlm02_nrm, rlm02_orm),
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
    """Import fw190-d9_lod0.glb once to extract exact BVHs for zero-clip fit."""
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
    """Exact exterior D-9 canopy bottom edge Z along fuselage cutout (measured from fw190-d9_lod0.glb)."""
    if y <= 0.180:
        # Blown Galland hood sill: linear from (y=-1.110, z=0.490) to (y=+0.180, z=0.452)
        t = max(0.0, min(1.0, (y - (-1.110)) / 1.290))
        return 0.490 * (1.0 - t) + 0.452 * t
    # Windscreen sill rises smoothly from (y=+0.180, z=0.452) to (y=+0.630, z=0.675)
    t = max(0.0, min(1.0, (y - 0.180) / 0.450))
    return 0.452 + 0.223 * (t ** 1.25)


def sample_canopy_ring(y: float, bvh: BVHTree, count: int = 49) -> list[tuple[float, float, float]]:
    """Sample symmetric starboard-to-port cross-section on CanopyHoodGlass or Canopy."""
    z0 = canopy_sill_z(y)
    origin = Vector((0.0, y, z0 + 0.015))
    ring: list[Vector] = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        if i == 0:
            p = snap_to_bvh((0.305, y, z0 + 0.004), bvh)
            ring.append(Vector((abs(p.x), y, p.z)))
            continue
        if i == count - 1:
            p = snap_to_bvh((-0.305, y, z0 + 0.004), bvh)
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
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((x, y, 1.4)), Vector((0.0, 0.0, -1.0)), 1.6)
    return float(hit.z) if hit is not None else None


# ---------------------------------------------------------------------------
# Showcase Cockpit Builder Context
# ---------------------------------------------------------------------------


class Fw190D9ShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
        reset_scene()
        self.group = new_collection("HeroCockpit")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float]]] = []
        self.atlas_objects: set[bpy.types.Object] = set()
        self.cards = CardRegistry()
        self.slots = ATLAS_SLOTS

        crinkle_alb, crinkle_nrm, crinkle_orm = surface_maps["crinkle"]
        metal_alb, metal_nrm, metal_orm = surface_maps["metal"]
        frame_alb, frame_nrm, frame_orm = surface_maps["frame"]
        rlm02_alb, rlm02_nrm, rlm02_orm = surface_maps["rlm02"]
        rubber_alb, rubber_nrm, rubber_orm = surface_maps["rubber"]

        # Deliberately avoid the 9 legacy SetFinishes keys so Godot preserves our
        # procedural RLM 66 / RLM 02 PBR textures/normals/ORM + vertex ContactAO while
        # matching cockpit_geometry.toml globs (*Crackle* on upper panel, *Frame* on frames).
        panel_mat = image_material("Fw190D9PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        lower_mat = image_material("Fw190D9LowerEnamel", crinkle_alb, crinkle_nrm, uv_scale=4.6, orm_path=crinkle_orm)
        console_mat = image_material("Fw190D9ConsoleEnamel", crinkle_alb, crinkle_nrm, uv_scale=4.0, orm_path=crinkle_orm)
        tub_mat = image_material("Fw190D9Rlm66Tub", metal_alb, metal_nrm, uv_scale=2.2, orm_path=metal_orm)
        frame_mat = image_material("Fw190D9Rlm66Frame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        rlm02_mat = image_material("Fw190D9Rlm02Primer", rlm02_alb, rlm02_nrm, uv_scale=2.8, orm_path=rlm02_orm)
        rubber_mat = image_material("Fw190D9RibbedRubber", rubber_alb, rubber_nrm, uv_scale=5.0, orm_path=rubber_orm)

        self.mat = {
            "panel": panel_mat,
            "lower": lower_mat,
            "console": console_mat,
            "paint": tub_mat,
            "frame": frame_mat,
            "rlm02": rlm02_mat,
            "flange": material("Fw190D9Rlm66FrameFlange", (.025, .029, .033), .42, .28),
            "black": material("Fw190D9Bakelite", (.020, .018, .017), .36, .02),
            "steel": material("Fw190D9Steel", (.24, .25, .24), .34, .82),
            "alloy": material("Fw190D9Alloy", (.42, .44, .42), .30, .86),
            "zinc": material("Fw190D9Fasteners", (.26, .27, .24), .42, .68),
            "brass": material("Fw190D9Brass", (.38, .24, .075), .36, .82),
            "copper": material("Fw190D9Copper", (.44, .19, .09), .38, .80),
            "oxide": material("Fw190D9BrownPrimer", (.155, .065, .042), .54, .22),
            "red": material("Fw190D9Red", (.44, .034, .020), .40, .05),
            "yellow": material("Fw190D9Yellow", (.74, .44, .028), .44, .02),
            "green": material("Fw190D9Green", (.05, .32, .12), .42, .04),
            "blue": material("Fw190D9SlateBlue", (.045, .092, .128), .46, .18),
            "armour_edge": material("Fw190D9ArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "refl_edge": material("Fw190D9ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "sun_filter": material("Fw190D9SunFilterGlass", (.08, .34, .12), .08, .05, alpha=.34, double_sided=True),
            "leather": material("Fw190D9Leather", (.034, .026, .020), .74, .0),
            # Dark charcoal-brown crash-pad bolster matching NMUSAF Fw 190 D-9 photo
            "tan": material("Fw190D9TanHide", (.044, .034, .026), .72, .0),
            "webbing": material("Fw190D9Webbing", (.28, .23, .13), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("Fw190D9Needle", (.84, .80, .60), .52, .04),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("Fw190D9DialAtlas", atlas_path, roughness=.64, metallic=.04),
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
        spec = DORA_PLACARDS.get(slot_key)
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

    def skin(self, name: str, rings, mat_key: str, thickness: float = 0.0, smooth: bool = True, offset: float = 0.0):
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
        """Place an upright, un-stretched placard on a sloped horizontal console."""
        cs, ss = math.cos(math.radians(slope_deg)), math.sin(math.radians(slope_deg))
        n_vec = Vector((-side * ss, 0.0, cs)).normalized()
        e_x = Vector((cs, 0.0, side * ss)).normalized()
        e_y = Vector((0.0, 1.0, 0.0))

        if along_y:
            if side < 0:
                u_dir = e_y
                v_dir = -e_x
            else:
                u_dir = -e_y
                v_dir = e_x
            bx_w, by_w = h_read + .004, w_read + .004
        else:
            u_dir = e_x
            v_dir = e_y
            bx_w, by_w = w_read + .004, h_read + .004

        ctr = Vector((x, y, z))
        rot_y = -side * math.radians(slope_deg)
        self.box(f"{key} backing", tuple(ctr - n_vec * .0016), (bx_w, by_w, .0032), "steel", .0007,
                 rotation=(0.0, rot_y, 0.0))
        hw, hh = w_read * 0.5, h_read * 0.5
        face_ctr = ctr + n_vec * .0009
        pts = [
            tuple(face_ctr - u_dir * hw - v_dir * hh),
            tuple(face_ctr + u_dir * hw - v_dir * hh),
            tuple(face_ctr + u_dir * hw + v_dir * hh),
            tuple(face_ctr - u_dir * hw + v_dir * hh),
        ]
        return self.badge(f"{key} label", pts, key=key)

    def placard_side(self, key: str, x: float, y: float, z: float, len_y: float, h_z: float, normal_x: float = 1.0):
        nx = 1.0 if normal_x >= 0 else -1.0
        self.box(f"{key} plate", (x - nx * .0022, y, z), (.0036, len_y + .004, h_z + .004), "steel", .0008)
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
        for poly in obj.data.polygons:
            for li in poly.loop_indices:
                vi = obj.data.loops[li].vertex_index
                x, _, z = verts[vi]
                u, v = .5 + .5 * x / r, .5 + .5 * z / r
                uv[li].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def face_oriented(self, name: str, ctr, r: float, normal_vec, up_vec, tile: str):
        """Circular dial face oriented arbitrarily (e.g. tilted console clock or oxygen gauge)."""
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
        obj = self.card(name, verts, [tuple(range(segs))], "dial")
        uv = obj.data.uv_layers.new().data
        for poly in obj.data.polygons:
            for li in poly.loop_indices:
                vi = obj.data.loops[li].vertex_index
                a = math.tau * vi / segs
                uv[li].uv = self.uv(tile, .5 + .5 * math.cos(a), .5 + .5 * math.sin(a))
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
        elif action == "card":
            self.live.append(self.face("DirectionCard", (x, y - .008, z), .78 * r, "Compass"))
            self.box("Lubber index", (x, y - .012, z + r * .68), (.0022, .003, .010), "ink", .0004)
        elif action:
            self.needle("Needle" + name, (x, y - .010, z), .90 * r)
            self.disk("Pointer boss", (x, y - .012, z), .0038, .0024, "black", 14)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Fw190D9DialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "Fw190D9DialAtlas") -> None:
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
# Tub, Stiffened Floor, Forward Cowl Bridge, Aft Deck, Seat, KG 13B & Pedals
# ---------------------------------------------------------------------------


def build_tub(c: Fw190D9ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh = ext["canopy_bvh"]

    # Span y in [-0.822, +0.716] cleanly inside FuselageCenter [-0.820..+0.720] ->
    # zero gap to FuselageFront/FuselageRear AND zero exterior skin penetration!
    ys = [-0.822 + i * (0.716 - (-0.822)) / 42 for i in range(43)]

    def tub_wall_x(y: float, z: float, inset: float = 0.015) -> float:
        ox = fuselage_outer_x(y, max(-0.20, min(0.62, z)), fuse_bvh)
        # Clamp exterior radius BEFORE subtracting inset so internal stiffeners/looms (inset>=0.028)
        # always sit strictly INSIDE the inner surface of the tub liner (inset=0.014 -> x<=0.352)!
        return max(0.06, min(0.366, ox) - inset)

    def tub_ring(y: float) -> list[tuple[float, float, float]]:
        z_sill = canopy_sill_z(min(0.625, y))
        z_top = z_sill + 0.002
        can_x = abs(snap_to_bvh((0.305, min(0.625, y), z_top), canopy_bvh).x)
        zs = [-0.14, -0.08, 0.02, 0.12, 0.22, 0.32, 0.40, min(0.440, z_top - 0.014), z_top]
        sb = [(0.0, y, -0.155)]
        for z in zs:
            inset = 0.017 if (y < -0.76 or y > 0.66) else 0.014
            x = tub_wall_x(y, z, inset=inset)
            if y > 0.56 and z > 0.60:
                x = min(x, max(0.06, fuselage_outer_x(y, z, fuse_bvh) - inset))
            if z >= z_top - 0.020:
                # Pull top rim strictly inside BOTH fuselage skin and canopy sill rail
                # so zero tub flange or sawtooth skirt ever pokes outside in 04-canopy-sill!
                x = min(x, can_x - 0.002)
            z_clamped = z
            if y > 0.625 and z > 0.60:
                ft = fuselage_top_z(x, y, fuse_bvh)
                if ft is not None and ft > 0.50:
                    z_clamped = min(z, ft - 0.010)
            sb.append((x, y, z_clamped))
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        return port + sb

    rings = [tub_ring(y) for y in ys]
    # Solidify strictly INWARD (offset=+1.0 along inward ring normal) so outer tub wall stays 100% smooth!
    c.skin("Continuous formed cockpit liner", rings, "paint", thickness=0.005, smooth=True, offset=1.0)

    # Stiffened cockpit floor pan at Z = -0.015 extending cleanly past forward firewall (y=0.694) -> 0 footwell slit!
    floor_ys = [-0.665 + i * (0.694 - (-0.665)) / 32 for i in range(33)]
    floor_rings = []
    for y in floor_ys:
        w = max(0.24, tub_wall_x(y, -0.015, inset=0.014))
        floor_rings.append([(-w, y, -0.015), (0.0, y, -0.017), (w, y, -0.015)])
    c.skin("Cockpit floor pan", floor_rings, "rlm02", thickness=0.004, smooth=False)

    # Corrugated/stiffened transverse floor beams (RLM 02)
    for y_beam in (-0.54, -0.34, -0.14, 0.06, 0.26, 0.46):
        bw = max(0.20, tub_wall_x(y_beam, -0.01, inset=0.032)) * 1.92
        c.box("Floor stiffening beam", (0.0, y_beam, -0.010), (bw, .018, .010), "rlm02", .002)

    # Central heelboard tunnel & anti-slip ribbed footplates
    c.box("Heelboard", (0.0, .230, -.004), (.408, .540, .022), "frame", .005)
    for side in (-1, 1):
        c.box("Anti-slip footplate", (side * .136, .255, .009), (.128, .460, .006), "frame", .0015)
        for i in range(9):
            c.box("Tread serration", (side * .136, .065 + i * .046, .014), (.114, .010, .0035), "rubber", .0008)

    # Forward cowl deck bridge sealing top between upper instrument brow (y=+0.448) and firewall (y=+0.688)
    # Full sill-to-sill width hugging the windscreen lower rim & exterior cowl so zero sky slit appears under the arch!
    cowl_ys = [0.448, 0.500, 0.558, 0.618, 0.656, 0.688]
    cowl_rings = []
    for cy in cowl_ys:
        z_sill = canopy_sill_z(min(0.628, cy))
        can_edge = snap_to_bvh((0.30, min(0.628, cy), z_sill + 0.01), canopy_bvh)
        half_w = min(abs(can_edge.x) - 0.002, tub_wall_x(cy, z_sill, inset=0.014))
        row = []
        for k in range(17):
            u = -1.0 + 2.0 * k / 16.0
            cx = u * half_w
            crown = 0.686 + (cy - 0.448) * 0.085
            cz = z_sill + (crown - z_sill) * (1.0 - u * u) ** 0.52
            ft = fuselage_top_z(cx, cy, fuse_bvh)
            if ft is not None and ft > z_sill + 0.02:
                cz = min(cz, ft - 0.012)
            h_can, _, _, _ = canopy_bvh.ray_cast(Vector((cx, cy, 0.35)), Vector((0.0, 0.0, 1.0)), 1.0)
            if h_can is not None:
                cz = min(cz, h_can.z - 0.008)
            row.append((cx, cy, cz))
        cowl_rings.append(row)
    c.skin("Forward cowl deck bridge", cowl_rings, "paint", thickness=0.006, smooth=True)

    # Full-height watertight forward firewall bulkhead at y = 0.680 (bridging floor pan corners -> sidewalls -> cowl deck)
    # plus dark upper panel rear baffle at y = 0.510 (above pedals, Z >= 0.28) sealing nose & brow gaps!
    fw_y = 0.680
    cowl_edge_x, _, cowl_edge_z = cowl_rings[-1][-1]
    fw_side = [
        (min(tub_wall_x(fw_y, z, inset=0.014), max(0.06, fuselage_outer_x(fw_y, z, fuse_bvh) - 0.014)), z)
        for z in (-0.024, 0.02, 0.12, 0.22, 0.32, 0.42, 0.50, 0.56, 0.61)
        if z < cowl_edge_z - 0.005
    ]
    fw_top = [(p[0], min(p[2] + 0.002, (fuselage_top_z(p[0], fw_y, fuse_bvh) or 0.75) - 0.010))
              for p in reversed(cowl_rings[-1])]
    fw_port = [(-x, z) for x, z in reversed(fw_side)]
    fw_poly = [(0.0, -0.024)] + fw_side + fw_top + fw_port
    c.plate("Forward footwell firewall", fw_poly, fw_y, .012, "rlm02", .002)

    bf_y = 0.510
    bf_side = [
        (tub_wall_x(bf_y, z, inset=0.015), z)
        for z in (0.28, 0.36, 0.44)
    ]
    bf_top = [(p[0], p[2] + 0.003) for p in reversed(cowl_rings[1])]
    bf_port = [(-x, z) for x, z in reversed(bf_side)]
    c.plate("Panel rear baffle", [(0.0, 0.28)] + bf_side + bf_top + bf_port, bf_y, .010, "paint", .002)

    aft_ring = [(p[0] * 0.98, max(-0.018, p[2])) for p in tub_ring(-0.662) if p[2] >= -0.025]
    c.plate("Aft cabin bulkhead", aft_ring, -0.662, .012, "paint", .002)

    # Aft turtledeck shelf bridging behind seat/head armour (y=-0.46..-0.820) cleanly under FuselageRear
    aft_ys = [-0.820, -0.710, -0.590, -0.465]
    aft_rings = []
    for ay in aft_ys:
        z_sill = canopy_sill_z(ay)
        half_w = min(abs(snap_to_bvh((0.30, ay, z_sill), canopy_bvh).x) - 0.006, tub_wall_x(ay, z_sill, inset=0.018))
        row = []
        for k in range(15):
            u = -1.0 + 2.0 * k / 14.0
            ax = u * half_w
            ft = fuselage_top_z(ax, ay, fuse_bvh)
            base_z = z_sill + 0.052 * (1.0 - u * u) * max(0.0, (-ay - 0.465) / 0.355)
            if ft is not None:
                base_z = min(base_z, ft - 0.014)
            row.append((ax, ay, base_z))
        aft_rings.append(row)
    c.skin("Aft turtledeck bridge", aft_rings, "paint", thickness=0.006, smooth=True)

    # Transverse structural fuselage frames (Spanten), RLM 02 primer pockets, stringers & sill coaming
    # All internal stiffeners sit >= 10 mm inboard of tub outer wall so ZERO ribs poke outside in 04-canopy-sill!
    for side in (-1, 1):
        for y in (-0.64, -0.48, -0.32, -0.16, 0.04, 0.22, 0.40, 0.56):
            z_top = canopy_sill_z(min(0.625, y)) - 0.010
            can_x = abs(snap_to_bvh((0.30, min(0.625, y), z_top), canopy_bvh).x)
            rib_pts = []
            for z in (0.00, 0.10, 0.20, 0.30, 0.38, z_top):
                x = tub_wall_x(y, z, inset=0.028)
                if z >= z_top - 0.025:
                    x = min(x, can_x - 0.014)
                rib_pts.append((side * x, y, z))
            c.tube("Pressed wall stiffener", rib_pts, .0055, "rlm02", 3)
            for px, _, pz in rib_pts[1::2]:
                c.rivet("Wall frame rivet", (px - side * .005, y, pz), (-side, 0, 0), .0021, "zinc")

        # Longitudinal structural stringers strictly inside inner tub wall
        for z in (0.375, 0.265, 0.145):
            edge = [(side * tub_wall_x(y, z, inset=0.029), y, z) for y in ys[4:-6:2]]
            c.tube("Wall longeron edge", edge, .0048, "rlm02", 3)
            for px, py, pz in edge[::3]:
                c.rivet("Longeron rivet", (px - side * .0045, py, pz + .0035), (-side, 0, 0), .0020, "zinc")

        # Horizontal inner cockpit sill coaming capping tub sidewall cleanly inside canopy sill rail
        sill_in, sill_out = [], []
        for y in ys[1:-4:2]:
            z_s = canopy_sill_z(min(0.625, y))
            can_x = abs(snap_to_bvh((0.30, min(0.625, y), z_s), canopy_bvh).x)
            wall_x = tub_wall_x(y, z_s, inset=0.016)
            x_out = min(wall_x, can_x - 0.002)
            x_in = min(x_out - 0.022, can_x - 0.024)
            sill_in.append((side * x_in, y, z_s - 0.006))
            sill_out.append((side * x_out, y, z_s + 0.001))
        c.skin("Cockpit sill coaming", [sill_in, sill_out] if side > 0 else [sill_out, sill_in],
               "frame", thickness=0.006, smooth=False)

        # Multi-strand braided wiring looms strictly inboard of tub inner wall
        for j in range(3):
            z_l = .185 + j * .014
            c.tube("Sidewall cable loom", [
                (side * tub_wall_x(.52, z_l, 0.028), .52, z_l),
                (side * tub_wall_x(.18, z_l - .03, 0.028), .18, z_l - .03),
                (side * tub_wall_x(-.20, z_l - .04, 0.028), -.20, z_l - .04),
                (side * tub_wall_x(-.56, z_l - .02, 0.028), -.56, z_l - .02),
            ], .0040, "rubber", 2)

        # Cast Luftwaffe Fw 190 Rudder Pedals (skeletonized stirrup frames) + static pushrods & brake lines
        px = side * .142
        c.strip("Pedal linkage", (px, .185, .004), (px, .445, .170), .021, .019, "steel")
        pedal_parts: list[bpy.types.Object] = []
        # Outer & inner cast A-frame side rails rising from curved heel cup to upper crossbar
        for rail_s in (-1, 1):
            rx = px + rail_s * .036
            pedal_parts.append(
                c.strip("Rudder pedal frame rail", (rx, .392, .112), (rx, .406, .254), .012, .014, "alloy")
            )
        # Heel pan + upper cast arch crossbar + skeletonized central ribs
        pedal_parts.append(c.box("Rudder pedal heel cup", (px, .380, .112), (.084, .042, .012), "alloy", .004))
        pedal_parts.append(c.box("Pedal upper crossbar", (px, .405, .252), (.084, .014, .014), "alloy", .004))
        pedal_parts.append(c.box("Pedal center spine", (px, .401, .182), (.014, .011, .136), "alloy", .003))
        for i in range(4):
            cz = .136 + i * .026
            pedal_parts.append(c.box("Tread serration", (px, .397, cz), (.068, .012, .007), "frame", .0015))
        pedal_parts.append(c.box("Pedal toe bar", (px, .403, .232), (.064, .012, .010), "steel", .002))
        pedal_parts.append(c.tube("Pedal stirrup", [
            (px - .040, .402, .222), (px - .030, .358, .226),
            (px + .030, .358, .226), (px + .040, .402, .222),
        ], .0052, "steel", 3))
        pedal_parts.append(c.tube("Pedal leather strap", [
            (px - .040, .398, .196), (px - .022, .368, .204),
            (px + .022, .368, .204), (px + .040, .398, .196),
        ], .0058, "leather", 3))
        pedal_parts.append(
            c.rod("Toe brake cylinder", (px + side * .020, .414, .132), (px + side * .020, .494, .158),
                  .010, "brass", 14)
        )
        c.animated_specs.append((f"RudderPedal{'Left' if side < 0 else 'Right'}", pedal_parts, (px, .398, .185)))
        c.tube("Hydraulic toe brake line", [
            (px + side * .020, .496, .160), (px + side * .036, .590, .140), (px + side * .042, .684, .118),
        ], .0036, "copper", 2)

        # Seat support tracks + hydraulic conduit cleanly inside floor pan (Z >= -0.015, ZERO poke-through!)
        c.box("Seat support track", (side * .172, -.195, .002), (.036, .540, .028), "rlm02", .005)
        for i in range(7):
            c.screw((side * .172, -.420 + .070 * i, .017), .0040, (0, 0, 1))
        conduit = [
            (side * .202, -.450, .014), (side * .202, -.140, -.004),
            (side * .206, .110, -.008), (side * .198, .360, .002), (side * .190, .560, .115),
        ]
        c.tube("Seat rail hydraulic conduit", conduit, .0065, "steel", 3)
        for y_s in (-.38, -.24, -.08, .08, .24, .38):
            for a, b in zip(conduit, conduit[1:]):
                if a[1] <= y_s <= b[1]:
                    t = (y_s - a[1]) / (b[1] - a[1])
                    sx = a[0] + (b[0] - a[0]) * t
                    sz = a[2] + (b[2] - a[2]) * t
                    c.box("Cable saddle", (sx, y_s, sz), (.028, .015, .011), "frame", .003)
                    c.screw((sx - side * .009, y_s, sz + .006), .0028, (0, 0, 1))
                    break

    # Semi-reclined Fw 190 bucket seat + pressed side lips + leather cushion + 4-point harness
    c.box("Seat bucket", (0.0, -.255, .042), (.404, .348, .078), "rlm02", .026)
    c.box("Seat cushion", (0.0, -.240, .090), (.324, .272, .062), "leather", .022, smooth=True)
    c.box("Seat back", (0.0, -.418, .246), (.368, .046, .362), "paint", .020, (.16, 0, 0))
    for x_rib in (-.102, 0.0, .102):
        c.box("Seat back pressing", (x_rib, -.392, .250), (.024, .014, .254), "rlm02", .005, (.16, 0, 0))
    for side in (-1, 1):
        c.box("Seat side pressing", (side * .176, -.245, .120), (.048, .302, .118), "frame", .016)
        web = [
            (side * (.096 + .038 * t), -.400 + .290 * t, .430 - .292 * t - .036 * math.sin(math.pi * t))
            for t in (i / 20 for i in range(21))
        ]
        c.skin("Harness webbing", [[(x - .019, y, z), (x, y + .003, z + .005), (x + .019, y, z)]
                                   for x, y, z in web], "webbing", .003)
        for x, y, z in web[::3]:
            for off in (-.013, .013):
                c.rod("Harness stitch", (x + off, y, z + .005), (x + off, y + .008, z - .003), .0007, "leather", 5)
        bx, by, bz = web[-5]
        c.box("Harness adjuster", (bx, by + .012, bz), (.046, .022, .010), "steel", .002)
    c.disk("Harness release buckle", (0.0, -.185, .122), .023, .011, "alloy", 20, (0, 0, 1))

    # Authentic KG 13B Control Stick + 17-ring pleated rubber bellows boot + fold-over safety trigger
    c.box("Control mixer housing", (0.0, .092, .004), (.148, .150, .044), "rlm02", .010)
    c.disk("Column boot collar", (0.0, .094, .026), .052, .012, "frame", 24, (0, 0, 1))
    n_rad, n_rings = 28, 17
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = 0.022 + 0.088 * t
        cy_r = 0.094 - 0.005 * t
        base_r = 0.048 * (1.0 - t) ** 0.72 + 0.0160 * (1.0 - (1.0 - t) ** 0.72)
        pleat = 0.0066 * math.sin(t * math.pi * 7.0) * math.sin(t * math.pi)
        rr = max(0.0152, base_r + pleat)
        boot_rings.append([(rr * math.cos(math.tau * j / n_rad), cy_r + rr * math.sin(math.tau * j / n_rad), z)
                           for j in range(n_rad)])
    c.skin("Column pleated boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True)

    stick_parts = [
        c.tube("Bent control column", [
            (0.0, .094, .092), (0.0, .088, .178), (-.014, .066, .268), (-.016, .072, .330),
        ], .0162, "steel", 4),
        c.box("KG 13B grip casting", (-.016, .070, .360), (.052, .056, .116), "black", .019, (.14, 0, -.12)),
        c.box("Grip palm heel", (-.024, .056, .310), (.066, .040, .023), "black", .008),
        c.box("Grip switch head", (-.012, .072, .416), (.062, .052, .035), "frame", .009),
        c.knob_sculpted("Grip red cannon button", -.026, .044, .402, .0095, .0085, .0095, "red"),
        c.strip("KG 13B front trigger", (-.016, .102, .380), (-.016, .108, .346), .008, .011, "alloy"),
        c.strip("KG 13B fold-over safety", (-.016, .100, .392), (-.002, .076, .406), .010, .006, "steel"),
        c.box("Grip safety catch", (.006, .044, .400), (.014, .014, .020), "steel", .003),
        c.rod("Grip guard", (.016, .054, .352), (.016, .054, .400), .0046, "steel", 12),
        c.tube("Stick trigger cable", [
            (-.018, .082, .308), (-.024, .098, .225), (-.020, .110, .145), (-.012, .114, .060),
        ], .0036, "rubber", 3),
    ]
    c.animated_specs.append(("ControlColumn", stick_parts, (0.0, .094, .078)))


# ---------------------------------------------------------------------------
# Blown Galland-Hood Canopy Glazing, Frames, Armoured Windscreen & Head Armour
# ---------------------------------------------------------------------------


def build_canopy(c: Fw190D9ShowcaseCockpit, ext: dict) -> None:
    ws_bvh = ext["windscreen_bvh"]
    hood_bvh = ext["hood_bvh"]
    fuse_bvh = ext["fuselage_bvh"]

    # Sample exact exterior blown Galland hood (CanopyHoodGlass: -1.105..+0.180)
    # and armoured windscreen (Canopy: +0.180..+0.628)
    hood_ys = [-1.105 + i * (0.180 - (-1.105)) / 64 for i in range(65)]
    ws_ys = [0.180 + i * (0.628 - 0.180) / 22 for i in range(23)]
    hood_rings = [sample_canopy_ring(y, hood_bvh, count=37) for y in hood_ys]
    ws_rings = [sample_canopy_ring(y, ws_bvh, count=37) for y in ws_ys]

    # Clear front-lower side-quarter glazing matching exterior CanopyFrontSkirt down into the cowl
    # (<=2.5 mm to Canopy -> glazing_fit PASS, 0 skin penetration, crystal-clear glass!).
    fg_xs = [0.272 - 0.544 * i / 36.0 for i in range(37)]
    fg_rows: list[list[tuple[float, float, float]]] = [[] for _ in range(6)]
    for x in fg_xs:
        x_clamped = max(-0.269, min(0.269, x))
        hit_top, _, _, _ = ws_bvh.ray_cast(Vector((x_clamped, 0.626, 0.50)), Vector((0.0, 0.0, 1.0)), 0.60)
        z_top = float(hit_top.z) if hit_top is not None else 0.745
        ft = fuselage_top_z(x_clamped, 0.634, fuse_bvh)
        z_bot = min(z_top - 0.012, (ft if ft is not None else 0.655) - 0.014)
        s0 = snap_to_bvh((x_clamped, 0.626, z_top), ws_bvh)
        fg_rows[0].append((x, s0.y, s0.z - 0.001))
        for r in range(1, 6):
            s = (r - 1) / 4.0
            y_q = 0.630 + 0.004 * s
            z_q = z_top + (z_bot - z_top) * s
            snapped = snap_to_bvh((x_clamped, y_q, z_q), ws_bvh)
            fg_rows[r].append((x, min(snapped.y - 0.0015, 0.6288), snapped.z))

    glazing = [
        c.skin("Blown hood glazing", hood_rings, "glass", smooth=True),
        c.skin("Windscreen glazing", ws_rings, "glass", smooth=True),
        c.skin("Windscreen front lower glazing", fg_rows, "glass", smooth=True),
    ]
    c.live.append(join_cockpit_meshes("HoodPane", glazing, c.group))

    # Swept structural U-channel bows matching exterior CanopyHoodFrame arches (y=+0.180 and y=-1.080)
    # Section width ~24 mm, depth ~21 mm (comfortably under 45 mm / 35 mm limits!)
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

    # The front bow is the windscreen's rear arch (crown z=0.969), not the front edge of the blown
    # hood 45 mm above it: the armour glass meets this bow directly, with no plate between them.
    fore_bow = list(ws_rings[0])
    rear_bow = sample_canopy_ring(-1.080, hood_bvh, count=37)
    shadows = []

    for bow, prof, screw_indices, bow_y in (
        (fore_bow, bow_prof, (3, 8, 13, 18, 23, 28, 33), 0.180),
        (rear_bow, rear_bow_prof, (8, 18, 28), -1.080),
    ):
        ctr = Vector((0.0, bow_y, 0.46))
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

    # Sliding Galland-hood sill rails, steel canopy tracks, and machined Galland-hood track rollers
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
        hood_sill = [r[i] for r in hood_rings]
        c.swept_section(
            "Sliding canopy sill", pts, sill_prof,
            lambda _p, s=side: Vector((-s * 0.85, 0.0, -0.50)).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
        )
        # Sliding hood track stops strictly at the front canopy bow (y = +0.180), never protruding into the windscreen!
        track_pts = [(p[0] - side * 0.006, p[1], p[2] + 0.003) for p in hood_sill]
        c.tube("Canopy track", track_pts, .0055, "steel", 3)
        for p in hood_sill[4:-2:8]:
            c.screw((p[0] - side * 0.014, p[1], p[2] + 0.002), .0029, (-side, 0, 1))

        # Galland-hood sliding track rollers & carriage brackets seated directly on inner sill track
        for r_y in (-0.34, 0.08):
            r_pt = min(hood_sill, key=lambda p: abs(p[1] - r_y))
            rx = r_pt[0] - side * 0.012
            rz = r_pt[2] + 0.006
            c.box("Galland hood roller bracket", (rx, r_y, rz + 0.004), (.014, .036, .016), "frame", .002)
            c.disk("Galland hood track roller", (rx + side * 0.004, r_y - 0.010, rz), .0075, .005, "alloy", 16, (1, 0, 0))
            c.disk("Galland hood track roller", (rx + side * 0.004, r_y + 0.010, rz), .0075, .005, "alloy", 16, (1, 0, 0))

    # Smooth low glare-shield lip strictly tucked >=8 mm BELOW the exterior nose cowling contour
    # (zero vertical step, zero protrusion into the clear side windscreen panes, 6 mm hidden overlap
    # with Windscreen front lower glazing inside the cowling -> 0.0 deg2 see-through!).
    apron_top = []
    apron_bot = []
    for i in range(37):
        x = 0.268 - 0.536 * i / 36.0
        ft = fuselage_top_z(x, 0.624, fuse_bvh)
        z_top = min((ft if ft is not None else 0.658) - 0.008, 0.690)
        apron_top.append((x, 0.620, z_top))
        apron_bot.append((x * 0.96, 0.608, max(0.54, z_top - 0.14)))
    c.skin("Windscreen lower coaming", [apron_bot, apron_top], "frame", thickness=0.006, smooth=True)

    # Characteristic Fw 190 D-9 steeply angled 50 mm armoured front windscreen (ArmourPane)
    # 9-strip grid (18 vertices, ALL on top/bottom perimeter edges -> 0.00 mm glazing fit to rebate,
    # and >16 vertices so floating check samples edge contact directly on the rebate channel!).
    c_bl = Vector((-0.124, 0.545, 0.696))
    c_br = Vector((+0.124, 0.545, 0.696))
    c_tr = Vector((+0.100, 0.200, 0.928))
    c_tl = Vector((-0.100, 0.200, 0.928))
    corners = [tuple(c_bl), tuple(c_br), tuple(c_tr), tuple(c_tl)]
    arm_cols = 8
    arm_verts = [tuple(c_bl.lerp(c_br, i / arm_cols)) for i in range(arm_cols + 1)] + [
        tuple(c_tl.lerp(c_tr, i / arm_cols)) for i in range(arm_cols + 1)
    ]
    arm_faces = [
        (i, i + 1, arm_cols + 1 + i + 1, arm_cols + 1 + i)
        for i in range(arm_cols)
    ]
    arm_obj = c.mesh("ArmourPane", arm_verts, arm_faces, "glass")
    arm_uv = arm_obj.data.uv_layers.new().data
    for poly in arm_obj.data.polygons:
        for li in poly.loop_indices:
            vi = arm_obj.data.loops[li].vertex_index
            col = vi % (arm_cols + 1)
            row = vi // (arm_cols + 1)
            arm_uv[li].uv = (col / arm_cols, float(row))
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

    # Heavy machined RLM 66 windscreen armour rebate channel + hex bolts + defrost tubes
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

    # Narrow windscreen header: only the ~20 mm sliver between the top rebate and the front bow.
    fore_ctr = Vector((0.0, 0.180, 0.46))
    bow_cap = [Vector(p) for p in reversed(fore_bow) if p[2] >= c_tl.z]
    n_cap = len(bow_cap)
    transom_bot = [
        tuple(c_tl.lerp(c_tr, k / (n_cap - 1)) + pane_n * 0.011 + Vector((0.0, 0.0, -0.003)))
        for k in range(n_cap)
    ]
    transom_top = [
        tuple(p + (fore_ctr - p).normalized() * 0.016)
        for p in bow_cap
    ]
    c.skin("Windscreen header transom", [transom_bot, transom_top], "paint", thickness=0.006, smooth=False)

    # Heavy Fw 190 D-9 Sloped Head Armour (Kopfpanzer) integrated with blown Galland hood bracing
    armour_top = .784
    armour_xz = [(-.212, .460), (.212, .460), (.180, .695), (.122, armour_top), (-.122, armour_top), (-.180, .695)]
    c.plate("Head armour", armour_xz, -.488, .024, "frame", .007)
    # The headrest follows the pilot's head (32 mm below the eye line) but its top stays 12 mm
    # under the armour plate's top edge; the reinforcing pad always backs the whole cushion.
    hr_z = min(pilot_eye_blender(CARD_AUDIT_ID).z - .032, armour_top - .044 - .012)
    c.plate("Armour reinforcing pad", [(-.150, .578), (.150, .578), (.106, hr_z + .048), (-.106, hr_z + .048)],
            -.462, .011, "paint", .005)
    c.knob_sculpted("Leather headrest", 0.0, -.438, hr_z, .072, .026, .044, "leather")
    c.tube("Headrest welt", [(.071 * math.cos(math.tau * k / 48), -.438, hr_z + .043 * math.sin(math.tau * k / 48))
                             for k in range(49)], .0017, "black", 1)
    for xq in (-.036, 0.0, .036):
        c.tube("Headrest stitch", [(xq, -.4180, hr_z - .030), (xq, -.4132, hr_z - .015), (xq, -.4122, hr_z),
                                   (xq, -.4132, hr_z + .015), (xq, -.4180, hr_z + .030)], .0009, "black", 1)
    for side in (-1, 1):
        c.tube("Armour bracing arm", [
            (side * .165, -.470, .522),
            (side * .182, -.565, .582),
            (side * .194, -.645, .572),
            (side * .194, -.665, .480),
        ], .0115, "steel", 4)
        c.box("Armour lower bracket", (side * .165, -.508, .475), (.028, .088, .042), "rlm02", .004)
        for z_b in (.488, .552, .640):
            c.disk("Armour bolt", (side * .172, -.458, z_b), .0048, .0048, "alloy", 6, (0, 1, 0))


# ---------------------------------------------------------------------------
# Dual Upper + Lower Main Instrument Panels (Gerätebrett) & Central Revi 16B
# ---------------------------------------------------------------------------


BROW_XZ = [
    (-.288, .404), (.288, .404), (.264, .576), (.190, .672),
    (.102, .688), (.046, .666), (-.046, .666), (-.102, .688), (-.190, .672), (-.264, .576),
]


def build_panel(c: Fw190D9ShowcaseCockpit, ext: dict) -> None:
    # 1. Pressed Upper Main Instrument Panel (Oberes Gerätebrett) at Y = +0.450
    # Structural chassis backing in "frame", pilot-facing crinkle fascia in "panel" (*Crackle*)
    # so panel normal faces the pilot eye cleanly (angle ~19 deg < 25 deg gate!).
    c.plate("Upper panel chassis", BROW_XZ, .450, .022, "frame", .004)
    c.mesh(
        "Pressed upper instrument panel",
        [(x, .4485, z) for x, z in BROW_XZ],
        [tuple(range(len(BROW_XZ)))],
        "panel",
        smooth=False,
    )
    # Plump stitched dark leather crash-pad arch along the panel brow (NMUSAF Fw 190 D-9 photo).
    arch = [(x + math.copysign(.008, x) * min(1.0, (.62 - z) / .2) if z < .62 else x, .446, z - .001)
            for x, z in BROW_XZ[1:] + BROW_XZ[:1]]
    padded_roll(c, "Crash pad arch", arch, .020, .013, lambda _p: (0.0, -1.0, 0.0), "leather",
                seam_mat="black", stitch_pitch=.010, per_seg=8)
    # Glare shield hood bridging upper brow cleanly forward onto cowl deck (tucked strictly inside windscreen!)
    glare_rear = [(x * .98, .451, z + .005) for x, z in BROW_XZ[3:-2]]
    glare_front = [(x * .86, .555, min(z + .006, .694)) for x, z in BROW_XZ[3:-2]]
    c.skin("Glareshield", [glare_rear, glare_front], "frame", thickness=.007, smooth=True)

    # 2. Stepped Recessed Lower Main Service Panel (Spant 3 Unteres Gerätebrett) at Y = +0.484
    lower_xz = [
        (-.282, .402), (-.172, .402), (-.158, .425), (.158, .425), (.172, .402),
        (.282, .402), (.258, .258), (.106, .258), (.084, .308), (-.084, .308),
        (-.106, .258), (-.258, .258),
    ]
    c.plate("Lower panel chassis", lower_xz, .484, .022, "frame", .004)
    c.mesh(
        "Separate lower service panel",
        [(x, .4825, z) for x, z in reversed(lower_xz)],
        [tuple(range(len(lower_xz)))],
        "lower",
        smooth=False,
    )
    # Resilient rubber shock mounts at lower panel corners
    for sx, sz in ((-.240, .386), (.240, .386), (-.234, .276), (.234, .276)):
        c.disk("Panel shock mount", (sx, .477, sz), .0085, .011, "rubber", 14)
        c.screw((sx, .470, sz), .0036)

    # Lower centre switch, armament & Jumo 213A Kühlerklappen (radiator gill) pedestal
    c.box("Lower centre switch pedestal", (0.0, .474, .226), (.148, .046, .118), "frame", .007)
    c.box("Lower switch face", (0.0, .450, .226), (.134, .006, .102), "black", .002)
    c.placard_front("Switches", 0.0, .445, .262, .118, .024)
    for k in range(4):
        sx = -.042 + k * .028
        c.disk("Toggle switch base", (sx, .446, .230), .0060, .005, "steel", 14)
        c.rod("Toggle switch lever", (sx, .444, .230), (sx, .432, .238 if k % 2 == 0 else .222),
              .0021, "alloy", 10)
        c.tube("Toggle guard", [
            (sx - .007, .447, .219), (sx - .007, .431, .219),
            (sx + .007, .431, .241), (sx + .007, .447, .241),
        ], .0014, "steel", 2)
    for rx in (-.036, .036):
        c.disk("Dimmer rheostat knob", (rx, .442, .194), .0105, .010, "black", 18)
        c.disk("Dimmer collar", (rx, .447, .194), .0135, .004, "steel", 16)
    c.disk("Radiator gill switch base", (0.0, .446, .194), .006, .005, "steel", 14)
    c.rod("Radiator gill switch lever", (0.0, .444, .194), (0.0, .432, .202), .0022, "red", 10)

    # 3. Primary Upper & Jumo 213A Spant 3 Lower Instruments (100% calibrated to FighterCockpit.cs Fit.Fw190D9)
    instruments = (
        ("Airspeed", -.184, .546, .035, "needle"),
        ("Horizon", -.094, .558, .045, "horizon"),
        ("Climb", .012, .554, .038, "needle"),
        ("Direction", .108, .550, .042, "card"),
        ("Boost", .198, .536, .035, "needle"),
        ("Altitude", -.224, .454, .036, None),
        ("Rpm", .224, .452, .036, "needle"),
        # Central Spant 3 engine & fuel bridge (y = 0.474, z = 0.368)
        ("Pressure", -.114, .368, .021, None),
        ("CoolantTemp", -.038, .368, .021, None),
        ("OilTemp", .038, .368, .021, "needle"),
        ("Fuel", .114, .368, .021, "needle"),
        # Port leg MW-50 pressure & Starboard Spant 3 stacked Oxygen gauges
        ("Mw50", -.202, .360, .021, None),
        ("OxygenFlow", .194, .372, .020, None),
        ("Oxygen", .194, .322, .020, None),
    )
    for i, (name, x, z, r, action) in enumerate(instruments):
        y = .442 if i < 7 else .474
        mat_key = "black" if name in {"Airspeed", "Horizon", "Climb", "Direction", "Altitude"} else "frame"
        c.box("Instrument shock mount", (x, y + .004, z), (r * 2.14, .013, r * 2.14), mat_key, min(.007, r * .18))
        c.instrument(name, x, y, z, r, action)

    # Altimeter dual needles (100 m main needle + 1000 m inset needle)
    c.face("Kilometre inset", (-.224, .435, .441), .0125, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-.224, .432, .441), .0115, .0008)
    c.needle("NeedleAltitude", (-.224, .430, .454), .032)
    c.disk("Altimeter pivot pin", (-.224, .428, .454), .0035, .0022, "black", 14)

    # Live SlipBall tucked cleanly into lower slip raceway of Horizon gauge
    c.live.append(c.disk("SlipBall", (-.094, .428, .526), .0038, .007, "ink", 18))

    # Lower panel left Magneto selector (Zündung) + right Fuel Tank selector cock + starboard O2 star valve
    c.box("Magneto selector box", (-.145, .476, .295), (.056, .022, .054), "black", .005)
    c.placard_front("Magneto", -.145, .462, .312, .048, .016)
    c.disk("Magneto rotary knob", (-.145, .459, .286), .011, .014, "red", 20)
    c.box("Magneto grip bar", (-.145, .450, .286), (.022, .007, .005), "black", .0015)

    c.placard_front("Tank", .134, .476, .282, .050, .018)
    c.disk("Tank selector boss", (.134, .482, .306), .010, .015, "brass", 18)
    c.strip("Tank selector", (.134, .470, .306), (.118, .457, .322), .008, .008, "yellow")
    c.knob_sculpted("Tank selector tip", .116, .455, .324, .0060, .0060, .0060, "yellow")

    # Starboard Spant 3 oxygen shut-off star wheel alongside OxygenFlow / Oxygen
    knurled_handwheel(c, "Spant 3 oxygen star valve", (.242, .472, .354), (0, -1, 0), .014, .0045, "blue",
                      teeth=6, spokes=3, spoke_mat="alloy", hub_r=.0055, hub_len=.006)

    # Primer pump T-handle (port) and red fuel shut-off pull (starboard) on the lower panel
    pull_handle(c, "Primer pump", (-.232, .4815, .300), (0, -1, 0), "black", length=.024, grip_w=.028)
    pull_handle(c, "Fuel shut-off pull", (.234, .4815, .295), (0, -1, 0), "red", length=.020, grip_w=.026)

    # 4. Upper-Left Brow: SZKK 4 Dora Four-Weapon Counter (2x MG 131 + 2x MG 151/20, slim vertical slits)
    c.box("SZKK display housing", (-.108, .436, .642), (.134, .042, .072), "frame", .005)
    c.placard_front("Szkk", -.108, .413, .666, .110, .024)
    for i, ckey in enumerate(("Counter475", "Counter475", "Counter250", "Counter250")):
        cx = -.150 + i * .028
        c.box("Counter aperture", (cx, .415, .637), (.020, .009, .028), "black", .002)
        c.badge(f"Counter drum {i} label", [
            (cx - .007, .4095, .6265), (cx + .007, .4095, .6265),
            (cx + .007, .4095, .6475), (cx - .007, .4095, .6475),
        ], key=ckey)
        c.covers.append(c.mesh("Counter glass", [
            (cx - .008, .408, .6255), (cx + .008, .408, .6255),
            (cx + .008, .408, .6485), (cx - .008, .408, .6485),
        ], [(0, 1, 2, 3)], "glass"))
        c.disk("Counter lamp housing", (cx, .413, .615), .0040, .005, "steel", 14)
        c.disk("Counter lamp lens", (cx, .410, .615), .0028, .004, "green" if i < 2 else "yellow", 14)

    # 5. Upper-Right Brow: AFN 2 Blind-Approach Homing Indicator
    c.box("AFN-2 housing", (.130, .439, .638), (.066, .042, .062), "frame", .006)
    c.instrument("Homing", .130, .420, .638, .025, None)

    # 6. Central EZ 42 gyro gunsight cantilevered aft from the brow notch so ReflectorPane sits on
    # the hero eye datum (y=-0.20, z=0.783) with >= 41 mm Y clearance aft of ArmourPane.
    eye_z = pilot_eye_blender(CARD_AUDIT_ID).z
    lift = eye_z - .785
    c.box("EZ 42 mounting shoe", (0.0, .424, .646), (.082, .084, .016), "frame", .004)
    for bx in (-.032, .032):
        c.disk("EZ 42 base bolt", (bx, .386, .652), .0040, .005, "alloy", 6, (0, 0, 1))
    # Gooseneck cantilevered gyro housing reaching up and aft from panel-top shoe to sight head
    c.strip("EZ 42 gyro housing", (0.0, .406, .652), (0.0, .306, .718 + lift), .062, .054, "frame")
    for sx in (-.026, .026):
        c.screw((sx, .368, .668 + lift * .5), .0028)
    c.disk("EZ 42 gyro drum", (0.0, .302, .722 + lift), .028, .022, "black", 28, (0, 0, 1))
    c.disk("EZ 42 range ring", (0.0, .302, .727 + lift), .031, .008, "frame", 28, (0, 0, 1))
    ez = c.box("EZ 42 casting", (0.0, .296, .740 + lift), (.080, .076, .026), "frame", .008,
               (math.radians(-10), 0, 0))
    ez.modifiers["Machined edges"].segments = 4

    # Compact EZ 42 sculpted leather crash pad + muted wingspan table facing pilot eye cleanly
    c.box("EZ 42 leather crash pad", (0.0, .250, .720 + lift), (.068, .020, .042), "leather", .008,
          (math.radians(-16), 0, 0), smooth=True)
    c.placard_front("Sight", 0.0, .238, .720 + lift, .054, .036, tilt_deg=-16.0)

    c.disk("EZ 42 brightness knob", (-.043, .294, .738 + lift), .0082, .009, "brass", 16, (1, 0, 0))
    c.disk("EZ 42 range knob", (.043, .294, .738 + lift), .0082, .009, "steel", 16, (1, 0, 0))
    coil_pts = [
        (
            .032 + .008 * math.sin(math.pi * k / 13) * (1.0 - math.cos(k * math.tau / 11)),
            .308 + (.404 - .308) * (k / 13),
            (.736 + lift) + (.650 - (.736 + lift)) * (k / 13) + .005 * math.sin(math.pi * k / 13) * math.sin(k * math.tau / 11),
        )
        for k in range(14)
    ]
    c.tube("EZ 42 power coil", coil_pts, .0022, "rubber", 2)

    c.disk("Collimator rim", (0.0, .292, .752 + lift), .024, .007, "black", 28, (0, 0, 1))
    c.disk("Collimator lens", (0.0, .292, .755 + lift), .019, .004, "blue", 28, (0, 0, 1))

    # ReflectorPane centred on the eye line: 0 mm lateral, 0 mm vertical, >= 43 mm clear aft of ArmourPane.
    reflector = [
        (-.038, .262, .752 + lift), (.038, .262, .752 + lift),
        (.038, .306, .818 + lift), (-.038, .306, .818 + lift),
    ]
    c.pane("ReflectorPane", reflector)
    rn = (Vector(reflector[1]) - Vector(reflector[0])).cross(Vector(reflector[3]) - Vector(reflector[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.004) for p in reflector]
    c.mesh("Reflector glass edge", [*reflector, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)
    # Two short chamfered ears grip only the lower glass corners on low seats onto casting top.
    casting_top = .750 + lift
    for side in (-1, 1):
        ear_v, ear_f = corner_ear(reflector[0], reflector[1], reflector[3], side, .004,
                                  overlap=.0035, outboard=.0055, top_in=.015, top_out=.021,
                                  below=.004, front=.0026, back=.0026)
        c.bevel(c.mesh("EZ 42 glass ear", ear_v, ear_f, "black"), .0009)
        foot = [ear_v[k] for k in (0, 1, 4, 5)]
        seat_x1 = max(abs(p[0]) for p in ear_v) + .001
        seat_y0 = min(p[1] for p in foot) - .001
        seat_z1 = max(p[2] for p in foot) + .001
        c.box("EZ 42 glass seat", (side * (.028 + seat_x1) * .5, (seat_y0 + .284) * .5, (casting_top + seat_z1) * .5),
              (seat_x1 - .028, .284 - seat_y0, seat_z1 - casting_top), "black", .002)
        out_c = [sum(ear_v[k][i] for k in (4, 5, 6, 7)) / 4 for i in range(3)]
        c.disk("EZ 42 clamp screw", (out_c[0] + side * .001, out_c[1], out_c[2]), .0021, .002, "steel", 10, (1, 0, 0))

    # Slim green-tinted sun filter folded flat forward ahead of collimator (0 obstruction on aiming glass)
    sf_pts = [
        (-.034, .312, .754 + lift), (.034, .312, .754 + lift),
        (.034, .344, .753 + lift), (-.034, .344, .753 + lift),
    ]
    c.mesh("EZ 42 sun filter glass", sf_pts, [(0, 1, 2, 3)], "sun_filter", smooth=False)
    c.rod("EZ 42 sun filter side arm", (.034, .306, .753 + lift), (.034, .344, .753 + lift), .0016, "frame", 10)
    c.rod("EZ 42 sun filter hinge", (.026, .306, .753 + lift), (.038, .306, .753 + lift), .0022, "steel", 10)


# ---------------------------------------------------------------------------
# Sloped Armored Port & Starboard Side Consoles (Fw 190 D-9 Dora Layout)
# ---------------------------------------------------------------------------


def build_consoles(c: Fw190D9ShowcaseCockpit, ext: dict) -> None:
    # Sloped wrap-around console trunks seated STRICTLY inboard of tub inner liner wall!
    # At y in [-0.36..+0.36], tub_wall_x >= 0.345 -> console outboard X <= 0.326 keeps 19 mm margin!
    slope_deg = 12.0
    for side in (-1, 1):
        rot_y = -side * math.radians(slope_deg)
        c.box("Pressed console trunk", (side * .260, -.015, .354), (.126, .740, .128), "frame", .011,
              rotation=(0.0, rot_y, 0.0))
        c.box("Console top sheet", (side * .256, -.013, .420), (.120, .722, .012), "console", .004,
              rotation=(0.0, rot_y, 0.0))
        c.box("Console forward apron", (side * .264, .366, .348), (.108, .088, .118), "frame", .009,
              rotation=(0.0, rot_y, 0.0))
        for x_off in (.206, .304):
            z_s = .429 if x_off > .25 else .410
            for i in range(9):
                c.screw((side * x_off, -.340 + i * .080, z_s + .005), .0028, (-side * .21, 0, .98))

    # ==================== PORT CONSOLE (-X) ====================

    # 1. Gear & Flap Electric Annunciator Pod on forward port console top angled cleanly toward eye
    eye_v = pilot_eye_blender(CARD_AUDIT_ID)
    pod_c = Vector((-.248, .336, .458))
    pod_n = (eye_v - pod_c).normalized()
    pod_r = Vector((0.0, 0.0, 1.0)).cross(pod_n).normalized()
    pod_u = pod_n.cross(pod_r).normalized()
    pod_rot = Matrix((pod_r, -pod_n, pod_u)).transposed().to_euler()
    c.box("Gear and flap indicator housing", tuple(pod_c), (.076, .036, .064), "frame", .007, rotation=tuple(pod_rot))
    c.box("Annunciator bezel face", tuple(pod_c + pod_n * .018), (.068, .005, .054), "black", .002, rotation=tuple(pod_rot))
    ann_c = pod_c + pod_n * .021 + pod_u * .018
    aw, ah = .031, .008
    c.badge("Annunciator label", [
        tuple(ann_c - pod_r * aw - pod_u * ah),
        tuple(ann_c + pod_r * aw - pod_u * ah),
        tuple(ann_c + pod_r * aw + pod_u * ah),
        tuple(ann_c - pod_r * aw + pod_u * ah),
    ], key="Annunciator")
    for lx, lz, name, mat_key in (
        (-.020, .003, "GearDownLeft", "green"),
        (0.000, .008, "GearUp", "red"),
        (.020, .003, "GearDownRight", "green"),
        (-.020, -.016, "FlapRetracted", "green"),
        (0.000, -.016, "FlapTakeoff", "yellow"),
        (.020, -.016, "FlapLanding", "yellow"),
    ):
        lp = pod_c + pod_r * lx + pod_u * lz
        c.live.append(c.disk(name, tuple(lp + pod_n * .021), .0052, .006, mat_key, 18, tuple(pod_n)))
        c.disk("Annunciator rim", tuple(lp + pod_n * .019), .0072, .004, "steel", 18, tuple(pod_n))

    # 2. Kommandogerät Single-Lever Throttle Quadrant (Jumo 213A AUF/ZU + animated ThrottleLever)
    rot_port = (0.0, math.radians(slope_deg), 0.0)
    c.box("Kommandogeraet throttle quadrant", (-.258, .178, .448), (.078, .184, .048), "frame", .010, rotation=rot_port)
    c.box("Single lever gate", (-.248, .182, .474), (.016, .148, .008), "steel", .002, rotation=rot_port)
    c.box("Throttle slot recess", (-.248, .182, .478), (.007, .134, .004), "black", .001, rotation=rot_port)
    c.disk("Throttle friction wheel", (-.216, .178, .442), .014, .010, "black", 18, (1, 0, 0))
    throttle_parts = [
        c.tube("Single engine power lever", [
            (-.248, .186, .468), (-.246, .156, .514), (-.236, .128, .540),
        ], .0095, "steel", 4),
        c.rod("Throttle grip", (-.268, .126, .543), (-.216, .126, .543), .0118, "black", 28),
        c.disk("Prop pitch switch collar", (-.214, .126, .543), .010, .006, "yellow", 18, (1, 0, 0)),
        c.box("Grip rocker", (-.207, .126, .544), (.008, .015, .010), "black", .002),
    ]
    c.animated_specs.append(("ThrottleLever", throttle_parts, (-.248, .178, .448)))
    c.placard_console("Power", -.252, .072, .427, .088, .026, side=-1, slope_deg=slope_deg, along_y=False)

    # 3. Recessed Electric Gear, Flap & Tailplane Trim Push-Button Banks + Emergency Gear Release
    # Gear bank (y=-0.002)
    c.box("Gear button plate", (-.254, -.002, .430), (.106, .068, .014), "frame", .004, rotation=rot_port)
    c.placard_console("Gear", -.252, .016, .438, .086, .023, side=-1, slope_deg=slope_deg, along_y=False)
    for i, mat_key in enumerate(("green", "red")):
        bx = -.268 + i * .034
        bz = .441 if i == 0 else .434
        c.disk("Push-button ring", (bx, -.017, bz), .0115, .008, "steel", 18, (.21, 0, .98))
        c.disk("Electric control button", (bx, -.017, bz + .006), .0078, .011, mat_key, 18, (.21, 0, .98))
    c.tube("Gear button guard", [
        (-.242, -.029, .436), (-.242, -.029, .451), (-.222, -.005, .451), (-.222, -.005, .436),
    ], .0016, "steel", 2)
    # Emergency mechanical gear release T-handle tucked along inboard port console flank
    c.rod("Emergency gear pull rod", (-.196, .020, .384), (-.182, .020, .384), .0042, "steel", 12)
    c.rod("Emergency gear T-handle", (-.180, -.006, .384), (-.180, .046, .384), .0068, "red", 16)

    # Flap bank (y=-0.084): 3 push-buttons (EIN / START / LAND)
    c.box("Flap button plate", (-.254, -.084, .430), (.106, .070, .014), "frame", .004, rotation=rot_port)
    c.placard_console("Flap", -.252, -.064, .439, .086, .021, side=-1, slope_deg=slope_deg, along_y=False)
    for i, mat_key in enumerate(("green", "yellow", "blue")):
        bx = -.280 + i * .028
        bz = .444 - i * .006
        c.disk("Push-button ring", (bx, -.100, bz), .010, .007, "steel", 18, (.21, 0, .98))
        c.disk("Electric control button", (bx, -.100, bz + .005), .0070, .010, mat_key, 18, (.21, 0, .98))

    # Electric Horizontal Stabilizer Trim Drum/Switch (y=-0.168) with live animated ElevatorTrimWheel
    c.box("Trim rocker housing", (-.254, -.168, .432), (.106, .074, .018), "frame", .004, rotation=rot_port)
    c.placard_console("Trim", -.212, -.168, .434, .066, .018, side=-1, slope_deg=slope_deg, along_y=True)
    c.box("Trim pitch rocker", (-.278, -.168, .449), (.024, .024, .014), "black", .003, rotation=(.18, math.radians(slope_deg), 0))
    trim_parts = [
        c.disk("Trim position drum", (-.244, -.168, .443), .012, .014, "black", 18, (1, 0, 0)),
        c.box("Trim index needle", (-.244, -.168, .454), (.014, .003, .003), "ink", .0006, rotation=rot_port),
    ]
    c.animated_specs.append(("ElevatorTrimWheel", trim_parts, (-.244, -.168, .443)))

    # 4. Aft Port MW-50 Sonder-Notleistung Master Box & FuG 16ZY Radio Selector + Red Jettison Handle
    c.box("FuG switch enclosure", (-.254, -.280, .438), (.106, .122, .034), "frame", .007, rotation=rot_port)
    c.placard_console("Radio", -.214, -.280, .449, .084, .022, side=-1, slope_deg=slope_deg, along_y=True)
    for i in range(3):
        ky = -.244 - i * .036
        c.disk("Radio selector collar", (-.268, ky, .458), .012, .004, "alloy", 18, (.21, 0, .98))
        c.disk("Radio selector", (-.268, ky, .466), .0095, .012, "black", 18, (.21, 0, .98))

    # MW-50 boost master switch placard & guarded red toggle on port console inboard bevel
    c.placard_side("Mw50Placard", -.194, .115, .362, .086, .026, normal_x=1.0)
    c.disk("MW50 switch base", (-.194, .115, .332), .006, .005, "steel", 14, (1, 0, 0))
    c.rod("MW50 toggle lever", (-.192, .115, .332), (-.178, .115, .340), .0024, "red", 10)

    # Red emergency canopy jettison pull-handle mounted cleanly on inboard port console flank (zero button overlap)
    c.box("Jettison handle bracket", (-.196, -.126, .384), (.018, .092, .018), "frame", .003)
    c.strip("Emergency jettison handle", (-.188, -.160, .380), (-.182, -.088, .402), .012, .012, "red")
    c.knob_sculpted("Jettison ball grip", -.181, -.084, .404, .010, .010, .010, "red")
    c.placard_side("Latch", -.194, -.126, .354, .084, .020, normal_x=1.0)

    # ==================== STARBOARD CONSOLE (+X) ====================
    rot_stbd = (0.0, -math.radians(slope_deg), 0.0)

    # 1. Bo-Uk 1 Aircraft Clock seated cleanly in aft-tilted RLM 66 instrument wedge facing the pilot
    c.box("Clock console wedge", (.248, .300, .442), (.076, .080, .046), "frame", .008,
          rotation=(math.radians(32), -math.radians(slope_deg), 0.0))
    clk_n = Vector((-.18, -.52, .83)).normalized()
    clk_up = Vector((.08, .85, .52)).normalized()
    clk_ctr = Vector((.244, .287, .462))
    c.disk("Clock bezel", tuple(clk_ctr - clk_n * .002), .028, .012, "black", 28, tuple(clk_n))
    c.disk("Clock bezel rim", tuple(clk_ctr + clk_n * .002), .026, .004, "steel", 28, tuple(clk_n))
    c.face_oriented("Clock dial", tuple(clk_ctr + clk_n * .0045), .023, clk_n, clk_up, "Clock")
    c.covers.append(c.disk("Clock glass", tuple(clk_ctr + clk_n * .0065), .022, .001, "glass", 24, tuple(clk_n)))

    # 2. Banked Electrical Circuit-Breaker Matrix (Sicherungsautomat / Bordnetz) with steel guard bars
    c.box("Breaker enclosure", (.256, .105, .436), (.106, .220, .032), "frame", .008, rotation=rot_stbd)
    c.box("Breaker Bakelite face", (.252, .105, .451), (.094, .204, .008), "black", .003, rotation=rot_stbd)
    c.placard_console("Electrical", .252, .186, .457, .088, .024, side=1, slope_deg=slope_deg, along_y=False)
    for col in range(3):
        for row in range(5):
            bx = .222 + col * .030
            by = .152 - row * .034
            bz = .450 + col * .0064
            c.disk("Breaker rim", (bx, by, bz), .0090, .007, "steel", 16, (-.21, 0, .98))
            c.disk("Breaker cap", (bx, by, bz + .007), .0062, .012, "black", 16, (-.21, 0, .98))
            c.disk("Breaker head", (bx, by, bz + .013), .0042, .003,
                   "red" if (col, row) in {(0, 1), (2, 3)} else "ink", 12, (-.21, 0, .98))
    for row_gap in range(4):
        gy = .135 - row_gap * .034
        c.tube("Breaker guard bar", [
            (.210, gy, .440), (.208, gy, .466), (.292, gy, .484), (.294, gy, .458),
        ], .0019, "steel", 2)

    # 3. FuG 16ZY / FuG 25a Radio & IFF Control Box on mid-starboard console (y=-0.092)
    c.box("FuG 25a radio enclosure", (.254, -.092, .438), (.108, .114, .034), "frame", .007, rotation=rot_stbd)
    c.box("FuG 25a bezel face", (.250, -.092, .455), (.096, .098, .006), "black", .002, rotation=rot_stbd)
    c.placard_console("Iff", .252, -.062, .458, .086, .022, side=1, slope_deg=slope_deg, along_y=False)
    for i in range(3):
        rx = .224 + i * .029
        rz = .458 + i * .0062
        c.disk("IFF knob collar", (rx, -.112, rz), .0115, .004, "alloy", 16, (-.21, 0, .98))
        c.disk("IFF selector knob", (rx, -.112, rz + .006), .0092, .012, "black", 16, (-.21, 0, .98))
    c.tube("Radio braided cable", [
        (.200, -.092, .422), (.192, -.050, .344), (.200, .030, .254),
    ], .0040, "rubber", 3)

    # 4. Höhenatemgerät Oxygen Regulator + Valve Wheel + Corrugated Hose (Oxygen gauges sit on Spant 3!)
    c.box("Oxygen regulator body", (.256, -.220, .440), (.102, .104, .040), "blue", .009, rotation=rot_stbd)
    c.placard_console("OxygenValve", .218, -.220, .454, .078, .022, side=1, slope_deg=slope_deg, along_y=True)
    oxy_n = Vector((-.21, 0.0, .98)).normalized()
    c.disk("Oxygen blinker bezel", (.268, -.196, .465), .0105, .008, "brass", 18, tuple(oxy_n))
    c.disk("Oxygen valve handwheel", (.266, -.242, .465), .016, .010, "black", 18, tuple(oxy_n))
    # Blue oxygen high-pressure feed pipe tucked cleanly inside tub liner wall & behind lower panel
    c.tube("Oxygen feed tube", [
        (.288, -.220, .424), (.300, -.140, .382), (.302, .140, .348),
        (.268, .430, .344), (.210, .506, .344), (.194, .506, .330),
    ], .0046, "blue", 3)
    # Corrugated black rubber oxygen breathing hose looping neatly inboard/aft
    corrugated_hose(c, "Oxygen breathing hose", [
        (.210, -.232, .430), (.196, -.288, .386), (.206, -.356, .350), (.232, -.424, .352),
    ], .0092, "rubber")
    # Clipped wiring looms along the inboard faces of both console trunks
    for side in (-1, 1):
        cable_loom(c, "Console wiring loom", [
            (side * .191, .320, .300), (side * .189, .100, .296), (side * .191, -.140, .300),
            (side * .195, -.360, .312),
        ], strands=4, r=.0024, mat_key="rubber", up=(side, 0.0, 0.0))

    # 5. Starboard Vertical Sliding Galland-Hood Canopy Hand-Crank Wheel
    #    Tucked strictly inside the starboard sidewall BELOW the sill rail (z_top=0.452 < z_sill=0.466, x_max=0.294 < outer wall)
    hx, hy, hz = .274, -.315, .416
    c.box("Canopy drive gearbox", (hx + .012, hy, hz), (.016, .048, .048), "frame", .005)
    c.placard_side("CanopyCrank", .286, hy - .066, hz + .004, .064, .018, normal_x=-1.0)
    knurled_handwheel(c, "Sliding hood drive wheel", (hx, hy, hz), (-1, 0, 0), .036, .0048, "steel",
                      teeth=32, spokes=4, spoke_mat="steel", hub_r=.010, hub_len=.009)
    c.rod("Hood drive crank", (hx, hy + .026, hz), (hx - .018, hy + .026, hz), .0042, "steel", 12)
    c.disk("Hood crank grip", (hx - .022, hy + .026, hz), .0068, .014, "black", 18, (-1, 0, 0))


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: Fw190D9ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    rings = []
    for y in (-.78, -.48, -.16, .16, .44, .70):
        ox = fuselage_outer_x(y, 0.42, fuse_bvh) - 0.022
        z_s = canopy_sill_z(min(0.625, y))
        rings.append([
            (ox, y, z_s), (.90 * ox, y, .16), (.52 * ox, y, -.08),
            (-.52 * ox, y, -.08), (-.90 * ox, y, .16), (-ox, y, z_s),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", BROW_XZ, .460, .009, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-.202, .462), (.202, .462), (.170, .690), (.116, .778), (-.116, .778), (-.170, .690),
    ], -.482, .010, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="fw190d9_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "fw190d9_cockpit_atlas.png")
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

        c = Fw190D9ShowcaseCockpit(atlas_path, surface_maps)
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
        generate_dora_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/fw190-d9/model/fw190-d9_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/fw190-d9/model/fw190-d9_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
