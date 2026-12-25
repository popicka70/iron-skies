"""Build the showcase Messerschmitt Bf 109 F-2 birdcage cockpit; see spec 0016.

Refitted directly to the CC BY 4.0 GRIP420-derived Bf 109 F-2 exterior geometry
(`bf109-f2_lod0.glb`: `Canopy`, `CanopyHoodGlass`, `FuselageFront`,
`FuselageCenter`, `FuselageRear`) with authentic 1941 Friedrich details:
- Multi-framed birdcage canopy with triangular lower windscreen quarter-lights,
  transverse mid-hood steel arch rib, and longitudinal roof-shoulder mullions
- Authentic 1941 RLM 02 Grau lower tub/floor/seat/ribs + RLM 66 Schwarzgrau
  instrument panel, coaming, birdcage framing, and solid 8 mm steel head armour
- Heavier Revi C/12D (Fl. 52950) gunsight body with vertical rear lamp cylinder,
  starboard dimming rheostat, smoked sun-filter, and centered collimated reticle
- DB 601N boost (1.42 ata redline) & RPM (2600 RPM redline) arcs, SZKK 2
  (MG 151/15 + 2x MG 17), FuG 7a radio, and 400 L C3 fuel placards.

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

# Support --gen-maps-dir under system python3 (which has Pillow) before importing bpy.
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
    from gunsight_geometry import (  # noqa: E402
        corner_ear,
    )
    from build_spitfire_cockpit import bake_contact_ao  # noqa: E402


# ---------------------------------------------------------------------------
# 2048x2048 Showcase Luftwaffe Dial & Placard Atlas (7x7 @ 292 px cells)
# Calibrated 1:1 to FighterCockpit.cs Bf109 instrument angles.
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "bf109-f2"
ART_PX = 512

# (title, unit, marks, angles_cw_from_12, minor_divisions)
BF109_DIALS: dict[str, tuple] = {
    "Airspeed": (
        "FAHRT", "km/h",
        (100, 150, 200, 300, 400, 500, 600, 700, 750),
        (-144, -132, -110, -60, -8, 44, 94, 132, 150),
        2,
    ),
    "Horizon": ("", "", (), (), 1),
    "Altitude": ("HÖHE", "100 m", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "km", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("", "", (), (), 1),
    "Homing": ("AFN-2", "PEILANZEIGER", (), (), 1),
    "Climb": (
        "STEIGT/SINKT", "m/s",
        (30, 20, 10, 5, 0, 5, 10, 20, 30),
        (-139, -107, -71, -43, 0, 43, 71, 107, 139),
        2,
    ),
    "Rpm": ("DREHZAHL", "U/min ×100", (5, 10, 15, 20, 25, 30, 35), tuple(range(-135, 136, 45)), 5),
    "Boost": ("LADEDRUCK", "ata", ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6", "1.8"), tuple(range(-135, 136, 45)), 4),
    "Coolant": ("KÜHLSTOFF", "°C", (40, 60, 80, 100, 120, 140), tuple(range(-135, 136, 54)), 4),
    "OilTemp": ("SCHMIERSTOFF", "°C", (0, 20, 40, 60, 80, 100, 120), tuple(range(-135, 136, 45)), 4),
    "Fuel": ("KRAFTSTOFF", "Liter", (0, 100, 200, 300, 400), (-135, -67.5, 0, 67.5, 135), 4),
    # Authentic G-6 dual oil/fuel Doppeldruckmesser (kg/cm2) and VDM PropPitch clock dial.
    "Pressure": ("ÖL / KRAFTST.", "kg/cm²", (0, 3, 6, 9, 12), (-135, -67.5, 0, 67.5, 135), 3),
    "PropPitch": ("LUFTSCHRAUBE", "STELLUNG", (12, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11), tuple(range(0, 360, 30)), 2),
    "Compass": ("", "", ("N", 3, 6, "O", 12, 15, "S", 21, 24, "W", 30, 33), tuple(range(0, 360, 30)), 3),
    "Oxygen": ("SAUERSTOFF", "kg/cm²", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "Clock": ("BORDUHR", "Bo-Uk 1", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "OxygenFlow": ("O₂-WÄCHTER", "ATEM", (), (), 1),
}

BF109_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(118, 150, (196, 46, 36))],
    # DB 601N: 1800-2300 RPM green cruise, 2300-2600 RPM yellow climb/combat, >2600 RPM redline
    "Rpm": [(-18, 27, (64, 154, 72)), (27, 54, (206, 162, 52)), (54, 135, (196, 46, 36))],
    # DB 601N: 1.35 ata (+34 deg) climb, 1.42 ata (+50 deg) Start-/Notleistung redline
    "Boost": [(34, 50, (206, 162, 52)), (50, 135, (196, 46, 36))],
    "Coolant": [(-27, 48, (64, 154, 72)), (48, 81, (206, 162, 52)), (81, 135, (196, 46, 36))],
    "OilTemp": [(68, 95, (206, 162, 52)), (95, 135, (196, 46, 36))],
    "Fuel": [(-135, -88, (196, 46, 36))],
    "Oxygen": [(-135, -80, (196, 46, 36)), (-45, 135, (56, 136, 186))],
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
    "PropPitch": "Fl.20841",
    "OxygenFlow": "Fl.30460",
    "Oxygen": "Fl.30420",
}

# Wide-aspect & rectangular German placards: (line1, line2, aspect_w_over_h, style)
BF109_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Szkk": ("SZKK 2", "MG 151/15 · 2× MG 17", 4.2, "dark"),
    "Gear": ("FAHRWERK", "EIN   /   AUS", 4.0, "dark"),
    "Fl52955": ("REVI C/12D", "Fl. 52950", 2.4, "dark"),
    "Trim": ("HÖHENFLOSSE", "KOPF  /  SCHWANZ", 3.8, "dark"),
    "Flap": ("LANDEKLAPPEN", "AUF   /   ZU", 3.8, "dark"),
    "Power": ("GASHEBEL", "LEERLAUF  /  VOLL", 4.08, "dark"),
    "Radiator": ("KÜHLERKLAPPEN", "AUF   /   ZU", 3.82, "dark"),
    "Electrical": ("BORDNETZ", "SELBSTSCHALTER", 8.33, "dark"),
    "Radio": ("FuG 7a", "FUNKGERÄT · E / S", 6.25, "dark"),
    "FuelLine": ("KRAFTSTOFF-SCHAUGLAS", "400 LITER  C3", 5.08, "yellow"),
    "OxygenValve": ("HÖHENATEMGERÄT", "SAUERSTOFF  AUF/ZU", 4.0, "blue"),
    "Magneto": ("ZÜNDUNG", "0 · M1 · M2 · M1+2", 3.4, "dark"),
    "Zsk244": ("ZSK 244 A", "m.V. · o.V. · STURZ · WAAGR.", 4.38, "dark"),
    "Cannon": ("BF 109 F-2 · DB 601 N", "15 mm MG 151/15", 3.17, "dark"),
    "Kabinenabwurf": ("KABINENABWURF", "HEBEL ZIEHEN", 3.9, "red"),
    "Emergency": ("NOTAUSFAHREN", "FAHRWERK / KLAPPEN", 3.82, "red"),
    "Reststand": ("RESTSTANDWARNLAMPE", "10 MIN FLUGZEIT", 3.47, "dark"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(BF109_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(BF109_PLACARDS, len(ATLAS_SLOTS))})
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


def generate_bf109_atlas(path: str) -> None:
    """Paint the 2048x2048 6x6 showcase Luftwaffe dial & placard atlas."""
    from PIL import Image, ImageDraw

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (22, 24, 26))
    fonts = {s: _load_pil_font(s) for s in (16, 20, 24, 28, 32, 36, 42, 48, 60, 74)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(BF109_DIALS.items()):
        rng = random.Random(idx * 101 + 19)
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
        ink = (234, 228, 184)
        muted = (164, 162, 138)
        label, unit, marks, angles, divisions = spec

        # Subtle inner dial ring
        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(52, 56, 60), width=2)

        # Operational colour arcs (red/yellow/green)
        for a0, a1, col in BF109_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=9)
        if name == "Boost":
            # Crisp red DB 601N 1.42 ata Start-/Notleistung limit marker tick (+49.5 deg)
            draw.line((dial_pt(49.5, 228), dial_pt(49.5, 184)), fill=(214, 52, 40), width=8)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 190)), fill=ink, width=7)
            fsize = 36 if len(marks) <= 9 else 28
            draw.text(dial_pt(angle, 156), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock", "PropPitch"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle:
                    for k in range(1, divisions):
                        sub = angle + (end - angle) * k / divisions
                        is_half = (divisions % 2 == 0 and k == divisions // 2)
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
            draw.text((c, 392), FL_CODES[name], font=fonts[16], fill=(116, 120, 114), anchor="mm")

        if name == "Horizon":
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                w = 6 if ang in (-30, 0, 30) else 4
                r_in = 184 if ang == 0 else 192
                draw.line((dial_pt(ang, 214), dial_pt(ang, r_in)), fill=ink, width=w)
            draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)

        elif name == "Direction":
            # Clean outer housing frame behind live rotating DirectionCard (no Allied rounded-rect artifact)
            draw.ellipse((c - 186, c - 186, c + 186, c + 186), fill=(18, 20, 22), outline=muted, width=4)
            draw.polygon([(c, 68), (c - 9, 86), (c + 9, 86)], fill=ink)

        elif name == "OxygenFlow":
            # O2-Wächter twin-vane blinker aperture
            draw.rounded_rectangle((c - 130, c - 90, c + 130, c + 90), radius=24, fill=(14, 16, 18), outline=muted, width=5)
            draw.polygon([(c - 110, c - 14), (c - 16, c - 54), (c - 16, c + 54), (c - 110, c + 14)], fill=ink)
            draw.polygon([(c + 110, c - 14), (c + 16, c - 54), (c + 16, c + 54), (c + 110, c + 14)], fill=ink)

        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(66, 72, 74), width=2)
            for ang in (0, 90, 180, 270):
                draw.line((dial_pt(ang, 126), dial_pt(ang, 48)), fill=(108, 114, 108), width=3)
            draw.line((dial_pt(0, 134), dial_pt(0, 42)), fill=(238, 226, 174), width=6)

        elif name == "Altitude":
            # Kollsman barometric pressure sub-window
            draw.rounded_rectangle((c + 56, c - 26, c + 144, c + 26), radius=8,
                                   fill=(36, 40, 42), outline=muted, width=3)
            draw.text((c + 100, c), "1013", font=fonts[20], fill=ink, anchor="mm")

        elif name in {"Oxygen", "Clock", "Pressure", "PropPitch"}:
            # Parked static hands for non-simulated / auxiliary gauges
            ang_park = {"Oxygen": 38.0, "Clock": 310.0, "Pressure": 16.0, "PropPitch": 285.0}[name]
            px1, py1 = dial_pt(ang_park, 178)
            px0, py0 = dial_pt(ang_park + 180, 38)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            if name == "PropPitch":
                # Hour + minute clock hands on Luftschraube Stellungsanzeiger
                mx1, my1 = dial_pt(105.0, 132)
                draw.line((c, c, mx1, my1), fill=ink, width=10)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 40), outline=ink, width=3)
            if name == "Clock":
                draw.ellipse((c - 58, c + 36, c + 58, c + 152), outline=muted, width=3)
                draw.line((c, c + 94, c + 24, c + 64), fill=ink, width=4)

        elif name == "Homing":
            # AFN-2 crossed-pointer homing face (parked neutral; static bars, no invented telemetry binding).
            draw.ellipse((c - 154, c - 154, c + 154, c + 154), outline=(66, 72, 74), width=3)
            draw.line((c, c - 142, c, c + 142), fill=muted, width=5)
            draw.line((c - 142, c, c + 142, c), fill=muted, width=5)
            draw.rectangle((c - 122, c - 16, c - 16, c + 16), outline=ink, width=5)
            draw.rectangle((c + 16, c - 16, c + 122, c + 16), outline=ink, width=5)
            draw.polygon([(c, c - 58), (c - 13, c - 34), (c + 13, c - 34)], fill=ink)
            draw.polygon([(c, c + 58), (c - 13, c + 34), (c + 13, c + 34)], fill=ink)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    # Paint each placard at its plate aspect inside a band of the square cell; badge()

    # samples only that band (placard_uv_corners), so lettering keeps 1:1 texels.
    from cockpit_card_audit import WIDE_STRIP_ASPECT, fit_font, letterbox_square, strip_size, wide_strip

    for name, (l1, l2, aspect, style) in BF109_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        if style == "counter":
            strip = Image.new("RGB", (w_px, h_px), (20, 22, 24))
            d = ImageDraw.Draw(strip)
            d.rounded_rectangle((12, 12, w_px - 12, h_px - 12), radius=14,
                                fill=(18, 20, 22), outline=(120, 124, 128), width=5)
            d.text((w_px * 0.5, h_px * 0.40), l1, font=_load_pil_font(int(h_px * 0.42)), fill=(238, 236, 220), anchor="mm")
            d.text((w_px * 0.5, h_px * 0.80), l2, font=_load_pil_font(int(h_px * 0.17)), fill=(166, 168, 162), anchor="mm")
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
    """Synthesize seamless 100% original RLM 66 crinkle & painted-metal PBR textures."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(1944)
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

    # 1. RLM 66 Matte Crinkle-Enamel Panel (#2f3438 calibrated)
    crinkle_h = 0.55 * _tile_noise(160) + 0.35 * _tile_noise(96) + 0.20 * _tile_noise(32)
    crinkle_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_albedo[..., 0] = np.clip(47 + crinkle_h * 22, 24, 72)
    crinkle_albedo[..., 1] = np.clip(52 + crinkle_h * 22, 28, 76)
    crinkle_albedo[..., 2] = np.clip(56 + crinkle_h * 24, 32, 82)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.2)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(174 + crinkle_h * 32, 130, 225)  # roughness ~0.68
    crinkle_orm[..., 2] = 18  # metallic ~0.07

    # 2. Authentic 1941 RLM 02 Grau Sprayed Lacquer Sheet Metal (lower tub, floor, sidewall ribs, seat)
    #    Distinguishes the 1941 Bf 109 F-2 RLM 02/66 transition from all-RLM-66 late-war G-6/K-4!
    metal_h = 0.25 * _tile_noise(128) + 0.45 * _tile_noise(32) + 0.30 * _tile_noise(12)
    metal_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    metal_albedo[..., 0] = np.clip(106 + metal_h * 22, 74, 138)
    metal_albedo[..., 1] = np.clip(112 + metal_h * 22, 78, 144)
    metal_albedo[..., 2] = np.clip(95 + metal_h * 20, 64, 124)
    metal_nrm = _height_to_normal(metal_h, 1.35)
    metal_orm = np.zeros((n, n, 3), dtype=np.uint8)
    metal_orm[..., 0] = 255
    metal_orm[..., 1] = np.clip(134 + metal_h * 28, 98, 182)  # satin RLM 02 roughness ~0.52
    metal_orm[..., 2] = 36  # metallic ~0.14

    # 3. RLM 66 Frame / Hardware Satin Painted Alloy (#373d42)
    frame_h = 0.22 * _tile_noise(96) + 0.40 * _tile_noise(24)
    frame_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    frame_albedo[..., 0] = np.clip(57 + frame_h * 20, 36, 84)
    frame_albedo[..., 1] = np.clip(62 + frame_h * 20, 40, 88)
    frame_albedo[..., 2] = np.clip(68 + frame_h * 22, 44, 94)
    frame_nrm = _height_to_normal(frame_h, 1.15)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(116 + frame_h * 26, 84, 165)  # roughness ~0.45
    frame_orm[..., 2] = 68  # metallic ~0.27

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_albedo, crinkle_nrm, crinkle_orm),
        ("metal", metal_albedo, metal_nrm, metal_orm),
        ("frame", frame_albedo, frame_nrm, frame_orm),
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
    """Import bf109-f2_lod0.glb once to extract BVHs & exact windscreen anchors."""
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
            tris.extend((t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off)
                        for t in obj.data.loop_triangles)
            off += len(obj.data.vertices)
        return BVHTree.FromPolygons(verts, tris, all_triangles=True)

    canopy_obj = bpy.data.objects.get("Canopy")
    canopy_vs = [canopy_obj.matrix_world @ v.co for v in canopy_obj.data.vertices] if canopy_obj else []
    return {
        "windscreen_bvh": make_bvh(("Canopy",)),
        "hood_bvh": make_bvh(("CanopyHoodGlass",)),
        "canopy_bvh": make_bvh(("Canopy", "CanopyHoodGlass")),
        "fuselage_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear")),
        "hull_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear", "Canopy", "CanopyHoodGlass")),
        "canopy_verts": canopy_vs,
    }


def snap_to_bvh(pt, bvh: BVHTree) -> Vector:
    loc, _, _, _ = bvh.find_nearest(Vector(pt))
    return Vector(loc) if loc is not None else Vector(pt)


def sample_hood_ring(y: float, hood_bvh: BVHTree, count: int = 65) -> list[tuple[float, float, float]]:
    """Sample symmetric starboard-to-port Erla cross-section on CanopyHoodGlass."""
    origin = Vector((0.0, y, 0.452))
    ring: list[Vector] = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        if i == 0:
            p = snap_to_bvh((0.36, y, 0.440), hood_bvh)
            ring.append(Vector((abs(p.x), y, p.z)))
            continue
        if i == count - 1:
            p = snap_to_bvh((-0.36, y, 0.440), hood_bvh)
            ring.append(Vector((-abs(p.x), y, p.z)))
            continue
        direction = Vector((math.cos(theta), 0.0, math.sin(theta))).normalized()
        hit, _, _, _ = hood_bvh.ray_cast(origin, direction, 1.0)
        if hit is not None:
            ring.append(Vector((hit.x, y, hit.z)))
        else:
            p = snap_to_bvh(origin + direction * 0.35, hood_bvh)
            ring.append(Vector((p.x, y, p.z)))

    half = count // 2
    sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * count
    for i in range(half):
        a, b = ring[i], ring[count - 1 - i]
        x = 0.5 * (abs(a.x) + abs(b.x))
        z = 0.5 * (a.z + b.z)
        p_pos = snap_to_bvh((x, y, z), hood_bvh)
        sym[i] = (abs(p_pos.x), p_pos.y, p_pos.z)
        sym[count - 1 - i] = (-abs(p_pos.x), p_pos.y, p_pos.z)
    mid = snap_to_bvh((0.0, y, ring[half].z), hood_bvh)
    sym[half] = (0.0, mid.y, mid.z)
    return sym


def fuselage_outer_x(y: float, z: float, fuse_bvh: BVHTree) -> float:
    """Measure exact half-width of the exterior fuselage at (y, z)."""
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((1.0, y, z)), Vector((-1.0, 0.0, 0.0)), 1.5)
    if hit is not None:
        return abs(hit.x)
    loc, _, _, _ = fuse_bvh.find_nearest(Vector((0.36, y, z)))
    return abs(loc.x) if loc is not None else 0.33


def fuselage_top_z(x: float, y: float, fuse_bvh: BVHTree) -> float | None:
    """Measure exterior fuselage crown Z at (x, y) via downward raycast."""
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((x, y, 1.2)), Vector((0.0, 0.0, -1.0)), 1.6)
    return float(hit.z) if hit is not None else None


G6_BEZEL_CODE: dict[str, str] = {
    "Fuel": "yellow",
    "Oxygen": "blue",
    "Coolant": "green",
    "OilTemp": "oxide",
    "Pressure": "oxide",
}


# ---------------------------------------------------------------------------
# Showcase Cockpit Builder Context
# ---------------------------------------------------------------------------


class Bf109ShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
        reset_scene()
        self.group = new_collection("HeroCockpit")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.atlas_objects: set[bpy.types.Object] = set()
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], None]] = []
        self.cards = CardRegistry()
        self.slots = ATLAS_SLOTS

        crinkle_alb, crinkle_nrm, crinkle_orm = surface_maps["crinkle"]
        metal_alb, metal_nrm, metal_orm = surface_maps["metal"]
        frame_alb, frame_nrm, frame_orm = surface_maps["frame"]

        # Note: material names deliberately avoid the 9 legacy SetFinishes keys
        # ("CockpitCrackle", "CockpitRlm66", etc.) so Godot preserves our custom
        # procedural RLM 66 textures/normals/alpha while still matching
        # cockpit_geometry.toml globs (*Crackle*, *Blind*, *Frame*).
        panel_mat = image_material("Bf109PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("Bf109BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        tub_mat = image_material("Bf109Rlm02Tub", metal_alb, metal_nrm, uv_scale=2.2, orm_path=metal_orm)
        frame_mat = image_material("Bf109Rlm66Frame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "paint": tub_mat,
            "frame": frame_mat,
            "flange": material("Bf109Rlm66FrameFlange", (.026, .030, .034), .42, .28),
            "black": material("Bf109Bakelite", (.020, .018, .017), .36, .02),
            "steel": material("Bf109Steel", (.24, .25, .24), .34, .82),
            "alloy": material("Bf109Alloy", (.42, .44, .42), .30, .86),
            "zinc": material("Bf109Fasteners", (.26, .27, .24), .42, .68),
            "brass": material("Bf109Brass", (.38, .24, .075), .36, .82),
            "copper": material("Bf109Copper", (.44, .19, .09), .38, .80),
            "oxide": material("Bf109BrownPrimer", (.155, .065, .042), .54, .22),
            "red": material("Bf109Red", (.42, .034, .020), .40, .05),
            "yellow": material("Bf109Yellow", (.72, .42, .028), .44, .02),
            "fuel_fluid": material("Bf109FuelFluid", (.86, .54, .03), .22, .0, alpha=.88, double_sided=True),
            "fuel_glass": material("Bf109FuelGlass", (.36, .42, .38), .08, .05, alpha=.14, double_sided=True),
            "sun_filter": material("Bf109SunFilterGlass", (.04, .07, .045), .08, .05, alpha=.66, double_sided=True),
            "armour_edge": material("Bf109ArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "refl_edge": material("Bf109ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "blue": material("Bf109SlateBlue", (.045, .085, .115), .48, .18),
            "green": material("Bf109CoolantGreen", (.040, .120, .052), .46, .04),
            "leather": material("Bf109Leather", (.042, .030, .022), .72, .0),
            "webbing": material("Bf109Webbing", (.28, .23, .13), .88, .0, double_sided=True),
            "rubber": material("Bf109Rubber", (.018, .020, .019), .84, .0),
            "ink": material("Bf109Needle", (.82, .78, .58), .52, .04),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("Bf109DialAtlas", atlas_path, roughness=.66, metallic=.04),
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
        spec = BF109_PLACARDS.get(slot_key)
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
    def circle(r: float, y: float = 0.0, segments: int = 40):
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
        n_u, n_v = 24, 12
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
        # Sculpted bezel: back flange, rounded shoulder, flat painted face band, crest and a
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
        code = G6_BEZEL_CODE.get(name)
        if code is not None and code in self.mat:
            bezel_code_ring(self, name, x, y - .0134, z, r, code)
        self.face(f"{name} dial", (x, y - .004, z), .95 * r, name)
        self.covers.append(self.face(f"{name} glass", (x, y - .0155, z), .90 * r))
        # 4 flush slotted mounting screws in the square flange corners (clear of the bezel)
        for dx in (-.87, .87):
            for dz in (-.87, .87):
                self.screw((x + dx * r, y - .0036, z + dz * r), .0023)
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
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Bf109DialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "Bf109DialAtlas") -> None:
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
# Phase 3 polish helpers (IL-2 reference study, Axis Tier 1). Shared by the
# Bf 109 K-4 and Fw 190 A-8/D-9 builders, which import them from here. Every
# helper builds a closed manifold so mesh_object()'s normal recalculation is
# unambiguous, and takes the builder context `c` (mesh(), tube(), rod(), mat).
# ---------------------------------------------------------------------------

# Luftwaffe instrument colour code painted on the bezel face: yellow Kraftstoff,
# blue Sauerstoff, red Ladedruck/Drehzahl/Luftschraube, green Kühlstoff, brown
# Schmierstoff. Blind-flying instruments stay matte black.
LUFTWAFFE_BEZEL_CODE: dict[str, str] = {
    "Fuel": "yellow", "FuelPressure": "yellow", "FuelContents": "yellow",
    "Oxygen": "blue", "Homing": "frame",
    "Boost": "red", "Rpm": "red", "PropPitch": "red",
    "Coolant": "green", "CoolantTemp": "green",
    "OilTemp": "oxide", "OilPressure": "oxide", "Pressure": "oxide",
}


def _frame(axis) -> tuple[Vector, Vector, Vector]:
    n = Vector(axis).normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(n.z) < .9 else Vector((1.0, 0.0, 0.0))
    u = n.cross(ref).normalized()
    return n, u, n.cross(u).normalized()


def lathe(c, name: str, ctr, axis, profile, mat_key: str, n: int = 48, smooth: bool = True):
    """Revolve a closed (radius, height) polygon about `axis` through `ctr` (closed manifold)."""
    ax, u, v = _frame(axis)
    o = Vector(ctr)
    m = len(profile)
    verts = [tuple(o + ax * h + r * (math.cos(a) * u + math.sin(a) * v))
             for a in (math.tau * i / n for i in range(n)) for r, h in profile]
    faces = [(i * m + j, i * m + (j + 1) % m, ((i + 1) % n) * m + (j + 1) % m, ((i + 1) % n) * m + j)
             for i in range(n) for j in range(m)]
    return c.mesh(name, verts, faces, mat_key, smooth=smooth, split_deg=40.0)


def bezel_code_ring(c, name: str, x: float, y: float, z: float, r: float, mat_key: str):
    """Painted colour-code band standing ~1 mm proud of the bezel face band."""
    prof = [(1.005 * r, 0.0), (1.075 * r, 0.0), (1.075 * r, -.0012), (1.005 * r, -.0012)]
    return lathe(c, f"{name} colour bezel", (x, y, z), (0, 1, 0), prof, mat_key, 40, smooth=False)


def smooth_path(points, per_seg: int = 6) -> list[Vector]:
    """Uniform Catmull-Rom resample through `points` (end tangents extrapolated)."""
    p = [Vector(q) for q in points]
    if len(p) < 3:
        return [p[0].lerp(p[-1], k / (per_seg * 2)) for k in range(per_seg * 2 + 1)]
    ext = [p[0] * 2 - p[1], *p, p[-1] * 2 - p[-2]]
    out = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for k in range(per_seg):
            t = k / per_seg
            t2, t3 = t * t, t * t * t
            out.append(.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                             + (3 * p1 - p0 - 3 * p2 + p3) * t3))
    out.append(p[-1])
    return out


def sweep_closed(c, name: str, path, section_fn, up_fn, mat_key: str, smooth: bool = True):
    """Sweep a per-station closed cross-section along `path`; capped ends (closed manifold).

    section_fn(i, s) -> list of (u, v) offsets, all stations the same length; v follows
    up_fn(point) projected normal to the path tangent, u = tangent x v.
    """
    pts = [Vector(p) for p in path]
    total = sum((pts[i + 1] - pts[i]).length for i in range(len(pts) - 1)) or 1.0
    verts: list[tuple] = []
    prev = None
    arc = 0.0
    m = 0
    for i, p in enumerate(pts):
        if i:
            arc += (pts[i] - pts[i - 1]).length
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        up = Vector(up_fn(p))
        vv = up - t * up.dot(t)
        if vv.length_squared < 1e-10:
            vv = prev if prev is not None else Vector((0, 0, 1))
        vv.normalize()
        if prev is not None and vv.dot(prev) < 0:
            vv = -vv
        prev = vv
        uu = t.cross(vv).normalized()
        sec = section_fn(i, arc / total)
        m = len(sec)
        verts += [tuple(p + uu * su + vv * sv) for su, sv in sec]
    k = len(pts)
    faces = [(i * m + j, i * m + (j + 1) % m, (i + 1) * m + (j + 1) % m, (i + 1) * m + j)
             for i in range(k - 1) for j in range(m)]
    faces += [tuple(range(m - 1, -1, -1)), tuple((k - 1) * m + j for j in range(m))]
    return c.mesh(name, verts, faces, mat_key, smooth=smooth, split_deg=50.0)


def superellipse(w: float, h: float, n: int = 20, e: float = 0.55, base: float = 0.0):
    """Closed rounded-rectangle section, half width w / half height h, centred on v=base+h."""
    out = []
    for i in range(n):
        a = math.tau * i / n
        ca, sa = math.cos(a), math.sin(a)
        out.append((w * math.copysign(abs(ca) ** e, ca), base + h + h * math.copysign(abs(sa) ** e, sa)))
    return out


def padded_roll(c, name: str, points, w: float, h: float, up_fn, mat_key: str = "leather",
                seam_mat: str = "black", stitch_pitch: float = .011, per_seg: int = 6,
                seams: bool = True):
    """Stitched leather crash pad / coaming roll: soft superellipse section, side welts, stitches."""
    path = smooth_path(points, per_seg)

    def taper_at(s):  # sewn, tapered closures at both ends
        return min(1.0, 0.55 + 6.0 * min(s, 1.0 - s))

    obj = sweep_closed(c, name, path, lambda _i, s: superellipse(w * taper_at(s), h * taper_at(s), 22, .48),
                       up_fn, mat_key)
    if not seams:
        return obj
    # Welted side seams (piping) and a double row of saddle stitches along the crown.
    total = sum((path[i + 1] - path[i]).length for i in range(len(path) - 1))
    frames = []
    prev = None
    for i, p in enumerate(path):
        t = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        up = Vector(up_fn(p))
        vv = up - t * up.dot(t)
        vv = vv.normalized() if vv.length_squared > 1e-10 else (prev or Vector((0, 0, 1)))
        if prev is not None and vv.dot(prev) < 0:
            vv = -vv
        prev = vv
        frames.append((p, t, t.cross(vv).normalized(), vv))
    arcs = [0.0]
    for i in range(len(frames) - 1):
        arcs.append(arcs[-1] + (frames[i + 1][0] - frames[i][0]).length)
    for su in (-1, 1):
        welt = []
        for (p, _, uu, vv), a in zip(frames, arcs):
            tp = taper_at(a / total)
            welt.append(tuple(p + uu * su * w * tp * 1.005 + vv * h * tp))
        c.tube(f"{name} welt", welt[1:-1], .0012, seam_mat, 1)
    n_st = max(2, int(total / stitch_pitch))
    seg_len = [(frames[i + 1][0] - frames[i][0]).length for i in range(len(frames) - 1)]
    acc = [0.0]
    for s in seg_len:
        acc.append(acc[-1] + s)
    j = 0
    for k in range(2, n_st - 2):
        d = total * k / n_st
        while j < len(acc) - 2 and acc[j + 1] < d:
            j += 1
        f = (d - acc[j]) / max(seg_len[j], 1e-9)
        p = frames[j][0].lerp(frames[j + 1][0], f)
        _, t, uu, vv = frames[j]
        tp = taper_at(d / total)
        for su in (-.42, .42):
            a = p + uu * su * w * tp + vv * h * tp * 1.985
            c.rod(f"{name} stitch", tuple(a - t * .0028), tuple(a + t * .0028), .00055, seam_mat, 4)
    return obj


def corrugated_hose(c, name: str, points, r: float, mat_key: str = "rubber", pitch: float = .0075,
                    depth: float = .16, per_seg: int = 10):
    """Corrugated rubber hose: circular section whose radius ripples with arc length."""
    path = smooth_path(points, per_seg)
    total = sum((path[i + 1] - path[i]).length for i in range(len(path) - 1))
    # Resample so every corrugation gets 4 stations.
    step = pitch / 4.0
    dense = [path[0]]
    acc, j = 0.0, 0
    seg = [(path[i + 1] - path[i]).length for i in range(len(path) - 1)]
    d = step
    while d < total:
        while j < len(seg) - 1 and acc + seg[j] < d:
            acc += seg[j]
            j += 1
        dense.append(path[j].lerp(path[j + 1], (d - acc) / max(seg[j], 1e-9)))
        d += step
    dense.append(path[-1])
    n = 12
    def section(i, s):
        rr = r * (1.0 - depth * .5 + depth * .5 * math.cos(math.tau * (s * total) / pitch))
        return [(rr * math.cos(math.tau * q / n), rr * math.sin(math.tau * q / n)) for q in range(n)]
    hose = sweep_closed(c, name, dense, section, lambda _p: (0.0, 0.0, 1.0), mat_key)
    for end, nxt in ((dense[0], dense[1]), (dense[-1], dense[-2])):
        ax = (end - nxt).normalized()
        c.rod(f"{name} clamp", tuple(end - ax * .006), tuple(end + ax * .002), r * 1.18, "steel", 16)
    return hose


def knurled_handwheel(c, name: str, ctr, axis, radius: float, rim_r: float, mat_key: str = "black",
                      teeth: int = 56, spokes: int = 5, spoke_mat: str = "steel", hub_r: float = .022,
                      hub_len: float = .014):
    """Handwheel with a knurled grip rim (teeth on the outer half), pressed spokes and hub."""
    ax, u, v = _frame(axis)
    o = Vector(ctr)
    n_major, n_minor = teeth * 2, 10
    verts = []
    for i in range(n_major):
        a = math.tau * i / n_major
        radial = math.cos(a) * u + math.sin(a) * v
        bump = .32 if i % 2 == 0 else 0.0
        for j in range(n_minor):
            b = math.tau * j / n_minor
            outward = max(0.0, math.cos(b))
            rr = rim_r * (1.0 + bump * outward ** 2)
            verts.append(tuple(o + radial * (radius + rr * math.cos(b)) + ax * rr * math.sin(b)))
    faces = [(i * n_minor + j, i * n_minor + (j + 1) % n_minor,
              ((i + 1) % n_major) * n_minor + (j + 1) % n_minor, ((i + 1) % n_major) * n_minor + j)
             for i in range(n_major) for j in range(n_minor)]
    rim = c.mesh(f"{name} knurled rim", verts, faces, mat_key, smooth=True, split_deg=60.0)
    for k in range(spokes):
        a = math.tau * (k + .5) / spokes
        radial = math.cos(a) * u + math.sin(a) * v
        c.rod(f"{name} spoke", tuple(o + radial * hub_r * .8), tuple(o + radial * (radius - rim_r * .6)),
              rim_r * .55, spoke_mat, 8)
    if hub_r > 0:
        hl = hub_len
        lathe(c, f"{name} hub", o, ax, [(hub_r * .35, -hl), (hub_r, -hl * .8), (hub_r, hl * .55),
                                        (hub_r * .7, hl), (hub_r * .35, hl)], spoke_mat, 24)
    return rim


def pull_handle(c, name: str, base, direction, mat_key: str = "red", length: float = .055,
                grip_w: float = .034, shaft_r: float = .0032):
    """T-grip emergency/primer pull handle: escutcheon collar, shaft and a rounded T grip."""
    d = Vector(direction).normalized()
    b = Vector(base)
    _, u, _ = _frame(d)
    lathe(c, f"{name} escutcheon", b, d, [(shaft_r * 1.3, -.002), (shaft_r * 3.2, -.002),
                                         (shaft_r * 2.6, .003), (shaft_r * 1.3, .004)], "steel", 20)
    tip = b + d * length
    c.rod(f"{name} shaft", tuple(b), tuple(tip), shaft_r, "steel", 10)
    grip = [tip - u * grip_w * .5, tip - u * grip_w * .25 + d * .003, tip + u * grip_w * .25 + d * .003,
            tip + u * grip_w * .5]
    return sweep_closed(c, f"{name} grip", smooth_path(grip, 6),
                        lambda _i, _s: [(.0062 * math.cos(math.tau * q / 12), .0062 * math.sin(math.tau * q / 12))
                                        for q in range(12)],
                        lambda _p, dd=d: tuple(dd), mat_key)


def cable_loom(c, name: str, points, strands: int = 4, r: float = .0026, mat_key: str = "rubber",
               clip_every: int = 3, clip_mat: str = "steel", up=(0.0, 0.0, 1.0)):
    """Bundle of parallel wires along a smooth path, held by P-clips at regular stations."""
    path = smooth_path(points, 5)
    frames = []
    prev = None
    for i, p in enumerate(path):
        t = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        vv = Vector(up) - t * Vector(up).dot(t)
        vv = vv.normalized() if vv.length_squared > 1e-10 else (prev or Vector((0, 0, 1)))
        prev = vv
        frames.append((p, t, t.cross(vv).normalized(), vv))
    for s in range(strands):
        a = math.tau * s / strands
        off = (math.cos(a), math.sin(a))
        c.tube(f"{name} strand", [tuple(p + uu * off[0] * r * 1.25 + vv * off[1] * r * 1.25)
                                  for p, _, uu, vv in frames], r, mat_key if s else "black", 2)
    for p, t, _, _ in frames[2:-2:clip_every * 5]:
        lathe(c, f"{name} P-clip", p, t, [(r * 2.6, -.0035), (r * 3.4, -.0035), (r * 3.4, .0035),
                                          (r * 2.6, .0035)], clip_mat, 16, smooth=False)


def rounded_strut(c, name: str, a, b, width: float, depth: float, mat_key: str = "frame", up=(0.0, 0.0, 1.0),
                  rivets: int = 0):
    """Pressed frame member with a soft rounded-rectangle section (replaces bevelled box strips)."""
    av, bv = Vector(a), Vector(b)
    path = [av.lerp(bv, k / 8) for k in range(9)]
    obj = sweep_closed(c, name, path, lambda _i, _s: superellipse(width * .5, depth * .5, 24, .42, -depth * .5),
                       lambda _p: up, mat_key)
    if rivets:
        t = (bv - av).normalized()
        nrm = Vector(up) - t * Vector(up).dot(t)
        nrm.normalize()
        inset = (bv - av).length * .08
        domed_rivet_row(c, f"{name} rivet", av + t * inset + nrm * depth * .5, bv - t * inset + nrm * depth * .5,
                        nrm, rivets, .0019)
    return obj


def domed_rivet_row(c, name: str, a, b, normal, count: int, radius: float = .0021, mat_key: str = "zinc"):
    """Evenly spaced domed rivets from a to b (inclusive) on a surface with the given normal."""
    av, bv = Vector(a), Vector(b)
    for k in range(count):
        c.rivet(name, tuple(av.lerp(bv, k / max(1, count - 1))), normal, radius, mat_key)


def hex_bolt(c, name: str, p, normal, r: float = .0036, mat_key: str = "alloy"):
    """Hex bolt head with washer and a short chamfered crown."""
    n = Vector(normal).normalized()
    base = Vector(p)
    lathe(c, f"{name} washer", base, n, [(r * .4, 0.0), (r * 1.45, 0.0), (r * 1.45, .0009), (r * .4, .0009)],
          "steel", 16, smooth=False)
    lathe(c, name, base + n * .0009, n, [(r * .3, 0.0), (r, 0.0), (r, r * .62), (r * .82, r * .8), (r * .3, r * .8)],
          mat_key, 6, smooth=False)


# ---------------------------------------------------------------------------
# Tub, Floor, Forward Cowl Bridge, Aft Turtledeck (Zero Exterior Clipping)
# ---------------------------------------------------------------------------


def build_tub(c: Bf109ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    hood_bvh = ext["hood_bvh"]
    # Span y in [-0.658, +0.688] so cockpit meets FuselageRear (-0.660) & FuselageFront (+0.690) cleanly.
    ys = [-0.658 + i * (0.688 - (-0.658)) / 38 for i in range(39)]
    z_levels = [-0.36, -0.24, -0.12, -0.02, 0.08, 0.18, 0.28, 0.36, 0.422, 0.436]

    def tub_wall_x(y: float, z: float, inset: float = 0.009) -> float:
        ox = fuselage_outer_x(y, max(-0.35, min(0.425, z)), fuse_bvh)
        return max(0.05, ox - inset)

    def tub_ring(y: float) -> list[tuple[float, float, float]]:
        inset = 0.011 if (y < -0.58 or y > 0.64) else 0.0085
        sb = [(0.0, y, -0.372)]
        for z in z_levels:
            sb.append((tub_wall_x(y, z, inset=inset), y, z))
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        return port + sb

    rings = [tub_ring(y) for y in ys]
    c.skin("Continuous inner fuselage shell", rings, "paint", thickness=0.0045, smooth=True, offset=1.0)

    # Forward & aft full structural bulkheads sealing the cockpit bay completely
    # Edge lands inside the 4.5 mm tub wall: any slot here shows the engine cowl past the panel.
    fwd_ring = [(p[0] - math.copysign(0.003, p[0]) if p[0] else 0.0, max(-0.340, min(0.436, p[2])))
                for p in tub_ring(0.652)]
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

    # Low rounded central 2 cm MG 151/20 motor-cannon breech housing cleanly below ZSK 244A (z_max <= 0.155)
    c.box("Rudder heelboard", (0.0, .344, .023), (.355, .435, .024), "frame", .008)
    c.box("MG 151 breech tunnel", (0.0, .545, .076), (.124, .238, .128), "frame", .028, smooth=True)
    c.box("MG 151 breech top cover", (0.0, .545, .144), (.076, .216, .014), "steel", .004)
    c.disk("MG 151 receiver cap", (0.0, .424, .114), .019, .014, "steel", 20, (0, 1, 0))
    c.placard_front("Cannon", 0.0, .421, .080, .076, .024)

    # Forward cowl deck bridge & upper dash side seals closing shoulder rays behind panel arch (0 ocean/terrain leaks!)
    cowl_x_samples = [-0.295 + i * 0.590 / 24 for i in range(25)]
    cowl_fwd, cowl_rear = [], []
    for cx in cowl_x_samples:
        ft = fuselage_top_z(cx, 0.676, fuse_bvh)
        zf = (ft - 0.016) if ft is not None else (0.618 - 0.90 * cx * cx)
        ox_f = min(tub_wall_x(0.676, min(0.425, zf), inset=0.024), tub_wall_x(0.676, 0.36, inset=0.024))
        cowl_fwd.append((max(-ox_f, min(ox_f, cx * 0.94)), 0.678, min(zf, 0.618)))
        t_side = min(1.0, max(0.0, (abs(cx) - 0.190) / (0.295 - 0.190)))
        zr = 0.620 * (1.0 - t_side) + 0.448 * t_side
        ox_r = tub_wall_x(0.585, min(0.425, zr), inset=0.022)
        cowl_rear.append((max(-ox_r, min(ox_r, cx * 0.96)), 0.585, zr))
    c.skin("Forward cowl deck bridge", [cowl_rear, cowl_fwd], "paint", thickness=0.005, smooth=True, offset=-1.0)
    for side in (-1, 1):
        ox_s = tub_wall_x(0.635, 0.425, inset=0.014)
        def _cowl_z(ax: float, fallback: float) -> float:
            ft = fuselage_top_z(ax, 0.638, fuse_bvh)
            return min(fallback, (ft - 0.014) if ft is not None else fallback)
        c.plate("Upper dash side seal", [
            (side * 0.120, 0.360),
            (side * ox_s, 0.360),
            (side * ox_s, _cowl_z(side * ox_s, 0.478)),
            (side * 0.245, _cowl_z(side * 0.245, 0.538)),
            (side * 0.180, _cowl_z(side * 0.180, 0.588)),
            (side * 0.120, _cowl_z(side * 0.120, 0.612)),
        ], 0.616, .044, "paint", .002)

    # Aft turtledeck closure bridging rear birdcage bow (y=-0.590) to FuselageRear cut (y=-0.658)
    # Extends lower skirt down to z=0.414 inside the tub wall and closes the rear arch with Rear fairing bulkhead.
    raw_bow_pts = sample_hood_ring(-0.590, hood_bvh, count=33)
    bow_ctr = Vector((0.0, -0.590, 0.470))
    rear_bow_pts = []
    for px, _, pz in raw_bow_pts:
        pv = Vector((px, -0.586, min(pz, 0.848)))
        in_v = (bow_ctr - pv).normalized()
        q = pv + in_v * 0.004
        rear_bow_pts.append((q.x, -0.586, min(q.z, 0.844)))
    ox_bow_skirt = tub_wall_x(-0.586, 0.414, inset=0.012)
    rear_bow_full = [(ox_bow_skirt, -0.586, 0.414), *rear_bow_pts, (-ox_bow_skirt, -0.586, 0.414)]
    deck_end_pts = []
    for px, _, pz in rear_bow_pts:
        loc = snap_to_bvh((px * 0.98, -0.654, min(pz, 0.844)), fuse_bvh)
        in_v = (Vector((0.0, -0.654, 0.470)) - Vector((loc.x, -0.654, loc.z))).normalized()
        q = Vector((loc.x, -0.654, loc.z)) + in_v * 0.006
        deck_end_pts.append((q.x, -0.654, min(q.z, 0.842)))
    ox_end_skirt = tub_wall_x(-0.654, 0.414, inset=0.012)
    deck_end_full = [(ox_end_skirt, -0.654, 0.414), *deck_end_pts, (-ox_end_skirt, -0.654, 0.414)]
    c.skin("Aft turtledeck bridge", [deck_end_full, rear_bow_full], "paint", thickness=0.005, smooth=True)
    bulkhead_ring = [(p[0], p[2]) for p in deck_end_full]
    c.plate("Rear fairing bulkhead", bulkhead_ring, -0.654, 0.008, "paint", 0)

    # Inner cheek liner covering FuselageCenter's sloping rear shoulder (y=-0.38..-0.59, z=0.436..0.70)
    # strictly inboard/forward of the exterior skin so zero unlined hull back-faces show in rear views.
    cheek_stations = (
        (-0.384, 0.312, 0.440),
        (-0.418, 0.296, 0.484),
        (-0.448, 0.282, 0.520),
        (-0.486, 0.264, 0.568),
        (-0.526, 0.242, 0.620),
        (-0.562, 0.218, 0.666),
        (-0.592, 0.194, 0.700),
    )
    for side in (-1, 1):
        cheek_top, cheek_mid, cheek_bot = [], [], []
        for cy, cx, cz in cheek_stations:
            # Cap strictly inside exterior canopy/fuselage skin
            ox_lo = tub_wall_x(cy, 0.414, inset=0.015)
            cheek_top.append((side * (cx + 0.004), cy - 0.004, cz))
            cheek_mid.append((side * (cx - 0.006), cy + 0.006, max(0.438, cz - 0.004)))
            cheek_bot.append((side * ox_lo, cy + 0.006, 0.414))
        c.skin("Rear cheek liner",
               [cheek_top, cheek_mid, cheek_bot] if side > 0 else [cheek_bot, cheek_mid, cheek_top],
               "paint", thickness=0.004, smooth=True)

    # Internal formed transverse wall stiffeners (Spanten) + longitudinal stringers in RLM 02 (1941 F-2 transition)
    for side in (-1, 1):
        for y in (-.52, -.38, -.23, -.07, .10, .27, .43):
            rib_pts = [(side * tub_wall_x(y, z, inset=0.020), y, z)
                       for z in (0.04, 0.12, 0.21, 0.30, 0.38, 0.422)]
            c.tube("Formed wall stiffener", rib_pts, .0060, "paint", 3)
            for px, _, pz in rib_pts[1::2]:
                c.rivet("Wall frame rivet", (px - side * .005, y, pz), (-side, 0, 0), .0022, "zinc")

        for z in (.380, .292, .178):
            edge = [(side * tub_wall_x(y, z, inset=0.022), y, z) for y in ys[3:-3:2]]
            c.tube("Wall longeron edge", edge, .0048, "paint", 3)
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

        # Live rudder pedals on low floor heel-rail tracks (zero diagonal bars piercing pedals)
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

    # Bucket seat pan, pressed side lips, backrest pressings (RLM 02 on 1941 F-2), cushion & 4-point harness
    c.box("Seat bucket", (0, -.242, .134), (.392, .346, .082), "paint", .024)
    c.box("Seat cushion pad", (0, -.235, .182), (.312, .272, .034), "leather", .015)
    c.box("Seat back", (0, -.384, .272), (.366, .044, .316), "paint", .018, (.19, 0, 0))
    for x in (-.166, .166):
        c.box("Pressed seat lip", (x, -.242, .198), (.050, .312, .108), "paint", .018)
    for x_rib in (-.10, 0.0, .10):
        c.box("Seat back pressing", (x_rib, -.360, .275), (.022, .014, .230), "paint", .005, (.19, 0, 0))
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

    # Articulated sill-level KG 13B control column + pleated bellows boot (live ControlColumn)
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
# Erla Haube Canopy Framing & Fit (Zero Exterior Clipping, Exact BVH Match)
# ---------------------------------------------------------------------------


def build_canopy(c: Bf109ShowcaseCockpit, ext: dict) -> None:
    hood_bvh = ext["hood_bvh"]
    ws_bvh = ext["windscreen_bvh"]
    fuse_bvh = ext["fuselage_bvh"]

    front_y = 0.435
    mid_y = -0.055
    rear_y = -0.590
    fore_bow = sample_hood_ring(front_y, hood_bvh, count=49)
    mid_bow = sample_hood_ring(mid_y, hood_bvh, count=49)
    rear_bow = sample_hood_ring(rear_y, hood_bvh, count=49)

    mid_ys = [rear_y + i * (front_y - rear_y) / 8.0 for i in range(9)]
    hood_rings = [sample_hood_ring(yy, hood_bvh, count=49) for yy in mid_ys]
    glazing = [c.skin("HoodPane", hood_rings, "glass", smooth=True)]

    # Authentic Bf 109 F-2 birdcage steel arch bows (front, mid transverse cross-rib, rear)
    bow_prof = [
        (-0.0095, 0.0000), (0.0095, 0.0000),
        (0.0108, 0.0032), (0.0100, 0.0118),
        (0.0070, 0.0145), (0.0062, 0.0205),
        (0.0038, 0.0225), (-0.0038, 0.0225),
        (-0.0062, 0.0205), (-0.0070, 0.0145),
        (-0.0100, 0.0118), (-0.0108, 0.0032),
    ]
    mid_bow_prof = [(u * 0.90, v * 0.90) for u, v in bow_prof]
    rear_bow_prof = [(u * 0.84, v * 0.84) for u, v in bow_prof]
    rail_prof = [(u * 0.82, v * 0.82) for u, v in bow_prof]
    seal_prof = [(-0.0022, 0.0000), (0.0022, 0.0000), (0.0022, 0.0032), (-0.0022, 0.0032)]

    shadows = []
    for bow_name, bow, prof, screw_indices, bow_y in (
        ("Birdcage front bow", fore_bow, bow_prof, (4, 10, 16, 24, 32, 38, 44), front_y),
        ("Birdcage mid arch", mid_bow, mid_bow_prof, (6, 14, 24, 34, 42), mid_y),
        ("Birdcage rear bow", rear_bow, rear_bow_prof, (9, 24, 39), rear_y),
    ):
        center = Vector((0.0, bow_y, 0.47))
        c.swept_section(
            bow_name, bow, prof,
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
            c.screw(tuple(p + in_n * .020), .0030, tuple(in_n))

    # Twin longitudinal upper roof-shoulder steel birdcage mullions (port & starboard)
    half_n = 25
    corner_idx_r = min(range(half_n), key=lambda k: abs(fore_bow[k][0] - 0.56 * fore_bow[0][0]))
    corner_idx_l = 48 - corner_idx_r
    for side, c_idx in ((1, corner_idx_r), (-1, corner_idx_l)):
        rail_pts = [r[c_idx] for r in hood_rings]
        c.swept_section(
            "Birdcage roof rail", rail_pts, rail_prof,
            lambda p, s=side: Vector((-s * 0.65, 0.0, -0.76)).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7, 8),
        )
        shadows.append(c.tube("Roof rail shadow", rail_pts, .0045, "frame", 3))
        for p in rail_pts[1:-1:2]:
            in_n = Vector((-side * 0.65, 0.0, -0.76)).normalized()
            c.screw(tuple(Vector(p) + in_n * .018), .0026, tuple(in_n))

    sill_prof = [
        (-0.011, 0.000), (0.011, 0.000),
        (0.012, 0.004), (0.011, 0.015),
        (0.007, 0.018), (-0.007, 0.018),
        (-0.011, 0.015), (-0.012, 0.004),
    ]
    for i in (0, 48):
        side = 1 if i == 0 else -1
        pts = [r[i] for r in hood_rings]
        c.swept_section("Birdcage sill rail", pts, sill_prof,
                        lambda _p, s=side: Vector((-s * 0.85, 0.0, -0.50)).normalized(),
                        "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6))

    # Exact wider/raked G-6 armoured windscreen corners from Canopy in bf109-f2_lod0.glb
    c_bl = snap_to_bvh((-0.195, 0.658, 0.625), ws_bvh)
    c_br = Vector((abs(c_bl.x), c_bl.y, c_bl.z))
    c_bl = Vector((-abs(c_bl.x), c_bl.y, c_bl.z))
    c_tl = snap_to_bvh((-0.168, 0.435, 0.855), ws_bvh)
    c_tr = Vector((abs(c_tl.x), c_tl.y, c_tl.z))
    c_tl = Vector((-abs(c_tl.x), c_tl.y, c_tl.z))
    corners = [tuple(c_bl), tuple(c_br), tuple(c_tr), tuple(c_tl)]
    c.pane("ArmourPane", corners)

    pane_n = (c_br - c_bl).cross(c_tl - c_bl).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n
    ws_mid = (c_bl + c_br + c_tr + c_tl) * 0.25
    outer_glass = [Vector(v) + (ws_mid - Vector(v)).normalized() * 0.018 + pane_n * 0.002 for v in corners]
    inner_glass = [p + pane_n * 0.010 + (ws_mid - p).normalized() * 0.006 for p in outer_glass]
    c.mesh("Armour polished edges", [*outer_glass, *inner_glass],
           [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)], "armour_edge", smooth=False)

    ws_prof = [
        (-0.0130, 0.0000), (0.0130, 0.0000),
        (0.0150, 0.0040), (0.0140, 0.0145),
        (0.0100, 0.0180), (0.0090, 0.0245),
        (0.0060, 0.0275), (-0.0060, 0.0275),
        (-0.0090, 0.0245), (-0.0100, 0.0180),
        (-0.0140, 0.0145), (-0.0150, 0.0040),
    ]
    down_pane = ((c_bl + c_br) * 0.5 - (c_tl + c_tr) * 0.5).normalized()
    for i in (0, 1, 3):
        a = Vector(corners[i])
        b = Vector(corners[(i + 1) % 4])
        # Tuck upper A-pillar ends cleanly into the unified Erla header so no square end-caps protrude
        if i == 1:
            b = b + down_pane * 0.010
        elif i == 3:
            a = a + down_pane * 0.010
        n_seg = 6
        pts_edge = [a.lerp(b, k / n_seg) for k in range(n_seg + 1)]
        c.swept_section(
            "Windscreen armour channel", pts_edge, ws_prof,
            lambda _p: pane_n, "frame", split_deg=24.0,
            flange_mat="flange", flange_edges=(8, 9, 10),
        )
        for t in (.16, .38, .62, .84):
            bp = a.lerp(b, t) + pane_n * 0.0275
            c.disk("Windscreen hex bolt", bp, .0036, .0042, "alloy", 6, tuple(pane_n))

    # Unified single Erla upper windscreen header infill sealing cleanly from Straight Erla bow down to ArmourPane top
    fore_ctr = Vector((0.0, front_y, 0.47))
    bow_cap = [Vector(p) for p in fore_bow if abs(p[0]) <= abs(c_tr.x) + 0.022 and p[2] >= c_tr.z - 0.018]
    n_cap = len(bow_cap)
    hdr_top = [tuple(p + (fore_ctr - p).normalized() * 0.016) for p in bow_cap]
    hdr_r = c_tr + Vector((+0.012, 0.0, 0.0)) + down_pane * 0.013 + pane_n * 0.022
    hdr_l = c_tl + Vector((-0.012, 0.0, 0.0)) + down_pane * 0.013 + pane_n * 0.022
    hdr_bot = [tuple(hdr_r.lerp(hdr_l, k / max(1, n_cap - 1))) for k in range(n_cap)]
    c.skin("Windscreen header infill", [hdr_bot, hdr_top], "paint", thickness=0.006, smooth=False)

    quarter_parts = []
    for side in (-1, 1):
        ct = c_tr if side > 0 else c_tl
        cb = c_br if side > 0 else c_bl

        # Exact quarter glazing matching Canopy in bf109-f2_lod0.glb (exported as QuarterPanes)
        sill_fwd = snap_to_bvh((side * 0.348, 0.645, 0.485), ws_bvh)
        sill_aft = Vector(fore_bow[0] if side > 0 else fore_bow[-1])
        outer_aft = Vector(fore_bow[2] if side > 0 else fore_bow[-3])
        q_verts = [tuple(cb), tuple(sill_fwd), tuple(sill_aft), tuple(outer_aft), tuple(ct)]
        q_faces = [(0, 1, 2, 3), (0, 3, 4)] if side > 0 else [(0, 3, 2, 1), (0, 4, 3)]
        quarter_parts.append(c.mesh("QuarterPanes", q_verts, q_faces, "glass"))

        q_prof = [(-0.010, 0.000), (0.010, 0.000), (0.011, 0.012), (0.007, 0.015), (-0.007, 0.015), (-0.011, 0.012)]
        tri_prof = [(-0.0075, 0.000), (0.0075, 0.000), (0.008, 0.010), (0.005, 0.013), (-0.005, 0.013), (-0.008, 0.010)]
        in_dir = Vector((-side * 0.85, -0.15, -0.50)).normalized()
        c.swept_section("Windscreen quarter base", [tuple(cb), tuple(sill_fwd)], q_prof,
                        lambda _p, d=in_dir: d, "frame", split_deg=28.0)
        c.swept_section("Windscreen quarter base", [tuple(sill_fwd), tuple(sill_aft)], q_prof,
                        lambda _p, d=in_dir: d, "frame", split_deg=28.0)
        # Authentic Bf 109 F-2 triangular lower quarter-light divider bar & sliding vent frame bar
        tri_sill = snap_to_bvh((side * 0.348, 0.555, 0.472), ws_bvh)
        c.swept_section("Windscreen quarter tri bar", [tuple(cb), tuple(tri_sill)], tri_prof,
                        lambda _p, d=in_dir: d, "frame", split_deg=28.0)
        vent_fwd = snap_to_bvh(cb.lerp(tri_sill, 0.48), ws_bvh)
        vent_aft = snap_to_bvh((sill_aft.x * 0.94, sill_aft.y, sill_aft.z + 0.105), ws_bvh)
        c.swept_section("Windscreen vent bar", [tuple(vent_fwd), tuple(vent_aft)],
                        [(u * 0.72, v * 0.75) for u, v in tri_prof],
                        lambda _p, d=in_dir: d, "frame", split_deg=28.0)

        ox_f = fuselage_outer_x(0.645, 0.430, fuse_bvh) - 0.010
        ox_m = fuselage_outer_x(0.540, 0.425, fuse_bvh) - 0.010
        ox_a = fuselage_outer_x(front_y, 0.425, fuse_bvh) - 0.010
        p_fwd_top = sill_fwd + in_dir * 0.009 + Vector((0.0, 0.0, -0.004))
        p_aft_top = sill_aft + in_dir * 0.009 + Vector((0.0, 0.0, -0.004))
        upper_knots = [
            Vector((side * 0.100, cb.y - 0.006, cb.z - 0.006)),
            Vector((side * 0.150, cb.y - 0.006, cb.z - 0.006)),
            cb + in_dir * 0.006 + Vector((0.0, -0.004, -0.005)),
            cb.lerp(p_fwd_top, 0.5),
            p_fwd_top,
            p_fwd_top.lerp(p_aft_top, 0.5),
            p_aft_top,
        ]
        lower_knots = [
            Vector((side * 0.100, 0.602, 0.598)),
            Vector((side * 0.150, 0.602, 0.575)),
            Vector((side * 0.190, 0.602, 0.548)),
            Vector((side * 0.250, 0.602, 0.486)),
            Vector((side * min(0.304, ox_f - 0.016), 0.602, 0.414)),
            Vector((side * (ox_m - 0.016), 0.540, 0.414)),
            Vector((side * (ox_a - 0.016), front_y, 0.414)),
        ]
        def _dense(knots):
            return [tuple(p.lerp(q, k / 3.0)) for p, q in zip(knots, knots[1:]) for k in range(3)] + [tuple(knots[-1])]
        c.skin("Windscreen sill fairing",
               [_dense(upper_knots), _dense(lower_knots)] if side > 0 else [_dense(lower_knots), _dense(upper_knots)],
               "frame", thickness=0.004, smooth=True)

        # Hood sill cap bridging canopy lower rail down inside tub wall (closes side sill see-through)
        cap_out, cap_in = [], []
        for ring in hood_rings:
            sill = Vector(ring[0] if side > 0 else ring[-1])
            cap_out.append((sill.x - side * 0.004, sill.y, sill.z + 0.003))
            wall = fuselage_outer_x(sill.y, 0.415, fuse_bvh) - 0.020
            cap_in.append((side * wall, sill.y, 0.414))
        c.skin("Hood sill cap", [cap_out, cap_in] if side > 0 else [cap_in, cap_out],
               "frame", thickness=0.004, smooth=True)

    hood_obj = join_cockpit_meshes("HoodPane", glazing, c.group)
    hood_obj.data.name = "HoodPane"
    c.live.append(hood_obj)
    qp_obj = join_cockpit_meshes("QuarterPanes", quarter_parts, c.group)
    qp_obj.data.name = "QuarterPanes"
    c.live.append(qp_obj)
    sh_obj = join_cockpit_meshes("CabinShadowCanopy", shadows, c.group)
    sh_obj.data.name = "CabinShadowCanopy"
    c.live.append(sh_obj)

    # Authentic Bf 109 F-2 solid 8 mm RLM 66 curved steel head & shoulder armour plate bolted inside rear birdcage hoop
    # (NO transparent G-6 Galland Panzer glass! Keep RearArmourPane tucked flush behind the steel plate for
    # FighterCockpit.cs Fit.Bf109 contract compatibility.)
    back_stub = [(-.080, -.514, .650), (.080, -.514, .650),
                 (.068, -.532, .790), (-.068, -.532, .790)]
    c.pane("RearArmourPane", back_stub)
    # Solid curved 8 mm steel head armour shield + riveted side gussets + top lip
    armour_plate_pts = [
        (-.145, .625), (.145, .625), (.132, .725), (.106, .815),
        (0.0, .828), (-.106, .815), (-.132, .725),
    ]
    c.plate("F2 steel head armour", armour_plate_pts, -.512, .016, "frame", .005)
    c.box("F2 head armour brow lip", (0.0, -.516, .822), (.205, .042, .016), "frame", .004)
    for side in (-1, 1):
        c.box("F2 head armour flange", (side * .136, -.518, .718), (.020, .036, .185), "frame", .004)
        for bz in (.648, .720, .792):
            bx = side * (.126 if bz < .75 else .094)
            c.disk("Head armour bolt", (bx, -.494, bz), .0042, .0048, "alloy", 6, (0, 1, 0))
    c.box("Rear armour centre brace", (0, -.502, .640), (.260, .022, .020), "frame", .003)
    c.plate("Rear head-plate", [(-.180, .378), (.180, .378), (.160, .645), (-.160, .645)],
            -.520, .026, "frame", .007)
    c.knob_sculpted("Headrest", 0.0, -.482, .614, .073, .024, .035, "leather")
    c.tube("Headrest welt", [(.072 * math.cos(math.tau * k / 48), -.482, .614 + .034 * math.sin(math.tau * k / 48))
                             for k in range(49)], .0016, "black", 1)
    for xq in (-.030, .030):
        c.tube("Headrest stitch", [(xq, -.4640, .590), (xq, -.4590, .603), (xq, -.4578, .614),
                                   (xq, -.4590, .625), (xq, -.4640, .638)], .0009, "black", 1)

    for y in (-.43, -.17, .095):
        hx = fuselage_outer_x(y, 0.435, fuse_bvh) - 0.010
        c.rod("Starboard hinge bearing", (hx - .010, y - .025, .445), (hx - .010, y + .025, .445),
              .010, "frame", 20)
        c.rod("Hinge pin", (hx - .010, y - .032, .445), (hx - .010, y + .032, .445), .0042, "steel", 12)

    # Forward port windscreen sill red canopy jettison handle (Kabinenabwurf)
    lx = -(fuselage_outer_x(0.46, 0.430, fuse_bvh) - 0.026)
    c.box("Hood latch bracket", (lx, .460, .432), (.020, .092, .020), "frame", .003)
    c.strip("Hood latch", (lx + .004, .426, .438), (lx + .018, .494, .466), .013, .015, "red")
    c.knob_sculpted("Hood latch ball", lx + .020, .498, .468, .0095, .0095, .0095, "red")
    c.placard_side("Kabinenabwurf", lx + .015, .458, .406, .082, .021, normal_x=1.0)


# ---------------------------------------------------------------------------
# Instrument Panel, Vertical-Bar SZKK 3, ZSK 244A & Compact Revi 16B
# ---------------------------------------------------------------------------


def _front_fascia(c: Bf109ShowcaseCockpit, name: str, outline_xz: list[tuple[float, float]],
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


def _tilted_dial(c: Bf109ShowcaseCockpit, name: str, center, r: float, eye, tile_key: str) -> None:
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


def build_panel(c: Bf109ShowcaseCockpit, ext: dict) -> None:
    panel_start_objs = set(c.group.objects)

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

    # Shock-mounted blind-flying sub-panel (Geräteträger) kept cleanly left of Boost/Rpm
    ft = [
        (-.184, .322), (.042, .322), (.042, .540),
        (-.085, .542), (-.184, .534),
    ]
    c.plate("FT shadow lip", [(x * .985, z) for x, z in ft], .578, .012, "rubber", .002)
    c.plate("FT instruments backing", ft, .566, .024, "frame", .0025)
    _front_fascia(c, "FT instruments carrier", ft, .5652, "blind")
    for x, z in ((-.170, .332), (-.170, .522), (.030, .526), (.030, .332)):
        c.disk("Resilient mount", (x, .558, z), .009, .013, "rubber", 16)
        c.screw((x, .548, z), .0036)

    # Authentic G-6 Gerätebrett 14-dial layout: 0 overlaps, matte black Bakelite Boost/Rpm/PropPitch,
    # upper-right Clock, PropPitch clock dial, dual Oil/Fuel Pressure, AFN-2 Homing & LowFuelLamp
    instruments = (
        ("Direction", -.125, .485, .036, "card"),
        ("Horizon", -.025, .485, .042, "horizon"),
        ("Altitude", -.125, .382, .035, None),
        ("Airspeed", -.025, .382, .035, "needle"),
        ("Clock", .098, .548, .021, None),
        ("Boost", .088, .468, .034, "needle"),
        ("Climb", .174, .472, .027, "needle"),
        ("Homing", .240, .418, .021, None),
        ("Rpm", .090, .376, .034, "needle"),
        ("PropPitch", .172, .382, .025, None),
        ("Coolant", .238, .342, .023, "needle"),
        ("OilTemp", .142, .296, .024, "needle"),
        ("Fuel", .214, .274, .024, "needle"),
        ("Pressure", .156, .230, .024, None),
    )
    for i, (name, x, z, radius, action) in enumerate(instruments):
        y = .556 if i < 4 else .582
        c.box("Instrument square flange", (x, y + .003, z), (radius * 2.08, .011, radius * 2.08),
              "black", min(.008, radius * .19))
        c.instrument(name, x, y, z, radius, action)

    # Iconic G-6 white twin-wing airplane pointer over rotating DirectionCard
    c.box("Direction aircraft spine", (-.125, .5402, .485), (.0018, .0016, .022), "ink", .0002)
    c.box("Direction aircraft wing", (-.125, .5402, .487), (.018, .0016, .0018), "ink", .0002)
    c.box("Direction aircraft tail", (-.125, .5402, .476), (.007, .0016, .0014), "ink", .0002)

    # Integrated lower slip-ball inclinometer inside Horizon bezel (zero separate Turn dial)
    c.live.append(c.disk("SlipBall", (-.025, .545, .456), .0036, .005, "ink", 18))

    # G-6 Altimeter inner km dial & dual needles
    c.face("Altimeter inner kilometre scale", (-.125, .550, .370), .011, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-.125, .546, .370), .010, .0008)
    c.needle("NeedleAltitude", (-.125, .543, .382), .032)
    c.disk("Altimeter pivot pin", (-.125, .541, .382), .0036, .002, "black", 14)

    # G-6 VDM PropPitch pointer boss & dual Oil/Fuel Doppeldruckmesser needles
    c.disk("PropPitch pointer boss", (.172, .570, .382), .0028, .0020, "black", 12)
    for needle_name, park_deg in (("NeedlePressureOil", 16.0), ("NeedlePressureFuel", -14.0)):
        c.needle(needle_name, (.156, .572, .230), .021, .0011)
        c.live[-1].rotation_euler = (0, math.radians(park_deg), 0)
    c.disk("Pressure pointer boss", (.156, .570, .230), .0030, .0020, "black", 12)

    # Authentic Reststandwarnlampe (low-fuel red warning lamp + placard beside Fuel gauge)
    c.box("LowFuelLamp housing", (.262, .578, .264), (.020, .028, .020), "frame", .003)
    low_fuel = c.disk("LowFuelLamp", (.262, .561, .264), .0060, .0060, "red", 20)
    c.live.append(low_fuel)
    c.disk("LowFuelLamp bezel", (.262, .564, .264), .0088, .0050, "steel", 20)
    c.placard_front("Reststand", .258, .562, .234, .052, .015)

    # Compact vertical-bar SZKK 3 (MG 151/20 + 2x MG 131) tucked cleanly inside upper arch (0 brow clipping!)
    c.box("SZKK box", (-.075, .572, .562), (.092, .024, .044), "frame", .005)
    c.placard_front("Szkk", -.075, .558, .576, .080, .019)
    for sx_off, frac in ((-.024, .82), (0.0, .66), (.024, .82)):
        sx = -.075 + sx_off
        c.box("SZKK slit recess", (sx, .559, .554), (.011, .005, .020), "black", .001)
        c.box("SZKK counter bar", (sx, .556, .547 + frac * .009), (.0045, .002, .014 * frac), "ink", .0004)
        c.covers.append(c.mesh("Ammunition counter glass", [
            (sx - .005, .554, .545), (sx + .005, .554, .545),
            (sx + .005, .554, .563), (sx - .005, .554, .563),
        ], [(0, 1, 2, 3)], "glass"))
    for sx in (-.114, -.036):
        c.screw((sx, .559, .562), .0024)

    # Undercarriage indicator housing (GearDownLeft, GearUp, GearDownRight)
    c.box("Undercarriage indicator housing", (-.246, .557, .358), (.078, .028, .046), "frame", .003)
    c.placard_front("Gear", -.246, .541, .370, .068, .017)
    for x, name, mat_key in (
        (-.267, "GearDownLeft", "blue"),
        (-.246, "GearUp", "red"),
        (-.225, "GearDownRight", "blue"),
    ):
        lens = c.disk(name, (x, .537, .346), .0065, .006, mat_key, 20)
        c.live.append(lens)
        c.disk("Gear lamp rim", (x, .540, .346), .0088, .004, "steel", 20)

    # Lower port Magneto selector (Zündung) + Primer pump T-handle + Brandhahn fuel pull (inside arch)
    c.box("Panel junction and magneto selector", (-.222, .576, .236), (.088, .060, .062), "black", .007)
    c.placard_front("Magneto", -.222, .544, .254, .058, .017)
    c.disk("Magneto rotary knob", (-.222, .538, .222), .015, .020, "red", 24)
    c.box("Ignition grip", (-.222, .525, .222), (.030, .010, .008), "black", .002)

    pull_handle(c, "Primer pump", (-.268, .5915, .300), (0, -1, 0), "black", length=.024, grip_w=.026)
    pull_handle(c, "Fuel shut-off pull", (.264, .5915, .304), (0, -1, 0), "red", length=.022, grip_w=.028)

    # Center-lower ZSK 244A ordnance sub-panel & switch bank cleanly above low MG 151/20 breech
    c.box("ZSK 244A ordnance box", (0.0, .574, .266), (.116, .024, .092), "frame", .005)
    c.box("ZSK 244A dark face", (0.0, .561, .266), (.106, .004, .082), "black", .002)
    c.placard_front("Zsk244", 0.0, .557, .295, .092, .021)
    for k in range(4):
        sx = -.036 + k * .024
        c.disk("Ordnance toggle base", (sx, .556, .262), .0055, .004, "steel", 14)
        c.rod("Ordnance toggle lever", (sx, .554, .262), (sx, .542, .269 if k % 2 == 0 else .255),
              .0020, "alloy", 10)
    c.disk("Zündung rotary selector", (0.0, .555, .234), .013, .012, "black", 18)
    c.box("Zündung selector bar", (0.0, .547, .234), (.006, .008, .022), "frame", .001)

    # Tilt entire instrument board -6 deg around X at (0, 0.585, 0.40) BEFORE building Revi 16B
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

    # Authentic Revi C/12D (Fl. 52950) Reflector Gunsight (built AFTER tilt -> ReflectorPane 0.00 mm eye offset!)
    # Heavier cast-box optical body + vertical cylindrical rear lamp housing + starboard knurled rheostat
    c.box("Revi coaming base", (.056, .528, .602), (.078, .084, .016), "frame", .004)
    for bx in (.028, .084):
        c.disk("Revi base bolt", (bx, .488, .606), .004, .005, "alloy", 6)
    c.placard_front("Fl52955", .056, .484, .602, .042, .0175, tilt_deg=-24.0)
    c.tube("Revi Revihalterung", smooth_path([
        (.074, .512, .608), (.052, .484, .628), (.026, .456, .646), (.010, .439, .654),
    ], 5), .0125, "frame", 4)
    c.disk("Revi pivot hinge", (.052, .484, .628), .011, .022, "steel", 24, (1, 0, 0))
    knurled_handwheel(c, "Revi clamp thumbwheel", (.065, .484, .628), (1, 0, 0), .0080, .0024, "black",
                      teeth=18, spokes=0, hub_r=.0065, hub_len=.004)

    # Heavier Revi C/12D cast-box body + vertical cylindrical lamp housing + starboard dimming rheostat
    revi = c.box("Revi C12D casting", (0.0, .444, .654), (.068, .090, .062), "black", .008,
                 (math.radians(-12), 0, 0))
    revi.modifiers["Machined edges"].segments = 4
    # Characteristic Revi C/12D vertical cylindrical rear lamp housing & bayonet base cap
    c.disk("Revi C12D lamp cylinder", (0.0, .406, .646), .019, .058, "black", 24, (0, 0, 1))
    c.disk("Revi C12D lamp cap", (0.0, .406, .616), .020, .008, "steel", 24, (0, 0, 1))
    c.box("Revi C12D side cover", (-.035, .444, .654), (.006, .066, .044), "frame", .002,
          (math.radians(-12), 0, 0))
    c.box("Revi crash pad", (0.0, .392, .668), (.064, .016, .036), "leather", .008,
          (math.radians(-12), 0, 0), smooth=True)
    for sx in (-.018, .018):
        c.tube("Revi crash pad seam", [(sx, .3835, .654), (sx, .3865, .668), (sx, .3895, .682)], .0009, "black", 1)
    # Starboard knurled dimming rheostat knob + port elevation lock knob
    c.disk("Revi C12D rheostat boss", (.039, .442, .652), .011, .010, "frame", 18, (1, 0, 0))
    knurled_handwheel(c, "Revi C12D dimmer rheostat", (.047, .442, .652), (1, 0, 0), .0095, .0026, "brass",
                      teeth=16, spokes=0, hub_r=.0075, hub_len=.005)
    c.disk("Revi C12D port lock knob", (-.039, .442, .652), .0085, .009, "steel", 16, (1, 0, 0))
    coil_pts = [
        (.036 + .014 * math.cos(k * math.tau / 16), .457 + k * .0024, .636 - k * .002 + .008 * math.sin(k * math.tau / 16))
        for k in range(16)
    ]
    c.tube("Revi power coil", coil_pts, .0024, "rubber", 3)

    c.disk("Collimator rim", (0.0, .439, .684), .026, .010, "steel", 30, (0, 0, 1))
    c.disk("Collimator lens", (0.0, .439, .689), .021, .004, "blue", 28, (0, 0, 1))

    # Narrow 64 mm ReflectorPane centred at exact eye height (0.0, 0.445, 0.720 -> 0.00 mm offset!)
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

    from build_me262_cockpit import hinged_sun_filter

    hinged_sun_filter(c, "Revi sun filter",
                      (-.028, .469, .750), (.028, .469, .750),
                      fold_dir=(0.0, -0.92, 0.39), depth=0.022,
                      frame_mat="frame", glass_mat="sun_filter")


# ---------------------------------------------------------------------------
# Port & Starboard Consoles, Animated Controls, Fuel Schauglas & Auer O2
# ---------------------------------------------------------------------------


def build_sidewalls(c: Bf109ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]

    # Animated Port twin handwheels (ElevatorTrimWheel & FlapLever) clear aft of Throttle quadrant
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

    c.placard_side("Trim", -(fuselage_outer_x(-.150, .345, fuse_bvh) - .024), -.150, .345, .090, .0237, normal_x=1.0)
    px_fl = -(fuselage_outer_x(.020, .362, fuse_bvh) - .024)
    c.placard_side("Flap", px_fl, .020, .362, .090, .0237, normal_x=1.0)

    # Lower sill-height Port Throttle Quadrant + animated ThrottleLever + prop-pitch rocker + Radiator lever
    tx_q = -(fuselage_outer_x(.22, .30, fuse_bvh) - .066)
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

    c.strip("Radiator lever", (tx_q + .005, .432, .258), (tx_q + .035, .408, .304), .016, .011, "steel")
    c.knob_sculpted("Radiator lever knob", tx_q + .042, .406, .308, .012, .012, .012, "red")
    c.placard_side("Radiator", tx_q + .040, .426, .240, .084, .022, normal_x=1.0)

    ex_w = -(fuselage_outer_x(.16, .16, fuse_bvh) - .046)
    c.box("Emergency release bracket", (ex_w, .160, .152), (.036, .078, .038), "frame", .004)
    c.rod("Emergency release lever", (ex_w + .014, .160, .152), (ex_w + .034, .188, .204), .0055, "steel", 12)
    c.knob_sculpted("Emergency release knob", ex_w + .038, .192, .210, .012, .012, .012, "red")
    c.placard_side("Emergency", ex_w + .020, .160, .118, .084, .022, normal_x=1.0)

    for i in range(2):
        cable_loom(c, "Port wiring loom", [
            (-.282, .491, .250 + i * .026), (-.288, .308, .184 + i * .026),
            (-.295, .030, .146 + i * .026), (-.282, -.43, .160 + i * .026),
        ], strands=4, r=.0025, mat_key="rubber", up=(1.0, 0.0, 0.0))
    mp_x = -(fuselage_outer_x(-.25, .20, fuse_bvh) - .036)
    c.box("Port map case", (mp_x, -.255, .205), (.040, .145, .122), "paint", .006)
    c.box("Port map case rim", (mp_x + .004, -.255, .268), (.044, .148, .010), "frame", .003)

    # Starboard recessed Bordnetz Electrical Breaker Panel (no protruding steel wire guard hoops!)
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

    # Starboard Opaque Safety-Yellow Fuel Line with short ~12 cm Transparent Kraftstoff-Schauglas
    # Forward elbow seats cleanly into firewall fitting outboard of the panel brow; aft run clears top of FuG box.
    fuel_pts = [
        (.292, .592, .404), (.296, .420, .414), (.296, .250, .416),
        (.296, .080, .400), (.296, -.040, .385), (.280, -.170, .372), (.264, -.310, .358),
    ]
    c.box("Fuel firewall fitting", (.292, .598, .404), (.024, .020, .024), "steel", .003)
    fuel_path = smooth_path(fuel_pts, 5)
    sg_i0 = max(2, len(fuel_path) // 2 - 2)
    sg_i1 = min(len(fuel_path) - 2, sg_i0 + 5)
    c.tube("Fuel feed line fore", fuel_path[:sg_i0 + 1], .0072, "yellow", 3)
    c.tube("Fuel feed line aft", fuel_path[sg_i1 - 1:], .0072, "yellow", 3)
    c.tube("Fuel fluid column", fuel_path[sg_i0:sg_i1], .0054, "fuel_fluid", 3)
    c.tube("Fuel sight glass", fuel_path[sg_i0:sg_i1], .0078, "fuel_glass", 3)
    for p in (fuel_pts[0], fuel_path[sg_i0], fuel_path[sg_i1 - 1], fuel_pts[1], fuel_pts[-2]):
        c.rod("Fuel line ferrule", (p[0], p[1] - .010, p[2]), (p[0], p[1] + .010, p[2]), .0094, "brass", 18)
        if p != fuel_pts[0]:
            c.box("Fuel line wall clip", (p[0] + .015, p[1], p[2]), (.028, .012, .012), "frame", .003)
    c.placard_side("FuelLine", bx_w - .035, .265, .362, .122, .024, normal_x=-1.0)

    # Starboard Angled Auer Oxygen Panel (-38 deg canted upward toward pilot eye: Oxygen + OxygenFlow)
    ox_w = fuselage_outer_x(.045, .285, fuse_bvh) - .048
    eye_v = Vector((0.0, -0.05, 0.72))
    c.box("Oxygen regulator console", (ox_w + .004, .045, .285), (.054, .126, .084), "blue", .010,
          (0.0, math.radians(-38.0), 0.0))
    _tilted_dial(c, "Oxygen", (ox_w - .022, .018, .302), .022, eye_v, "Oxygen")
    _tilted_dial(c, "OxygenFlow", (ox_w - .022, .070, .302), .019, eye_v, "OxygenFlow")
    c.disk("Oxygen valve handwheel", (ox_w - .030, .074, .248), .016, .009, "blue", 20, (1, 0, 0))
    c.placard_side("OxygenValve", ox_w - .026, .045, .342, .092, .023, normal_x=-1.0)

    hose_pts = [
        (ox_w - .022, .074, .226), (ox_w - .036, .010, .184),
        (ox_w - .030, -.090, .158), (ox_w - .015, -.205, .176),
    ]
    corrugated_hose(c, "Oxygen breathing hose", hose_pts, .0095, "rubber")
    for i in range(3):
        c.tube("Oxygen plumbing", [
            (ox_w - .014, .045 + i * .014, .232),
            (ox_w + .004, .110 + i * .012, .182 - i * .014),
            (ox_w + .012, .240, .148 - i * .014),
            (ox_w + .006, .390, .136 - i * .014),
        ], .0042, "blue")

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
        # Flush aft shoulder stiffening web hugging inner fuselage skin (no floating hollow frame)
        gusset_top = [
            (side * (fuselage_outer_x(-.52, .42, fuse_bvh) - .016), -.520, .420),
            (side * (fuselage_outer_x(-.30, .42, fuse_bvh) - .016), -.300, .426),
        ]
        gusset_bot = [
            (side * (fuselage_outer_x(-.52, .385, fuse_bvh) - .018), -.520, .384),
            (side * (fuselage_outer_x(-.30, .392, fuse_bvh) - .018), -.300, .394),
        ]
        c.skin("Aft shoulder gusset", [gusset_top, gusset_bot] if side > 0 else [gusset_bot, gusset_top],
               "frame", thickness=0.005, smooth=False)
        for i in range(6):
            gy = -.50 + i * .036
            gx = side * (fuselage_outer_x(gy, .41, fuse_bvh) - .022)
            c.screw((gx, gy, .418), .0030, (-side, 0, 0))
            c.screw((gx, gy, .392), .0030, (-side, 0, 0))
        for dy in (-.446, -.366):
            c.disk("Rear cable roller", (side * .238, dy, .356), .025, .016, "steel", 24, (1, 0, 0))
            c.disk("Cable roller bearing", (side * .226, dy, .356), .010, .010, "black", 18, (1, 0, 0))
            for dz in (-.021, .020):
                c.screw((side * .228, dy + .023, .356 + dz), .0034, (-side, 0, 0))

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


def build_shadow_proxy(c: Bf109ShowcaseCockpit, ext: dict) -> None:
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
        (-.175, .39), (.175, .39), (.154, .640), (-.154, .640),
    ], -.51, .012, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="bf109_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "bf109_cockpit_atlas.png")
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
            for key in ("crinkle", "metal", "frame")
        }

        c = Bf109ShowcaseCockpit(atlas_path, surface_maps)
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
        generate_bf109_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/bf109-f2/model/bf109-f2_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/bf109-f2/model/bf109-f2_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
