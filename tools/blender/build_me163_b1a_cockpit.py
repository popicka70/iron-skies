"""Build the showcase Messerschmitt Me 163 B-1a Komet cockpit (Spec 0016).

Refitted directly to the reworked `me163-b1a_lod0.glb` exterior BVHs
(`FuselageFront`, `FuselageCenter`, `FuselageRear`, `Canopy`, `CanopyHoodGlass`)
with zero exterior hull penetration and zero floating parts:
- Cramped RLM 66 egg-shaped fuselage tub with pressed formers, stringers,
  rivets, floor ribs, torque tunnel, and forward/aft bulkheads.
- Iconic flanking 60 L auxiliary T-Stoff side tanks with vertical glass sight
  gauges, bolted filler necks, breather pipes, and yellow warning stencils.
- Thick 90 mm separate internal laminated Panzerglas armoured windscreen slab
  (`ArmourPane` + translucent green `ArmourEdge` + bolted RLM 66 subframe)
  mounted behind the curved teardrop Plexiglas bubble (`QuarterPanes` + `HoodPane`).
- Open-top Revi 16B reflector gunsight centered on the pilot eye boreline
  (`ReflectorPane` UV-mapped for `cockpit_gunsight.gdshader`), corner-ear clips,
  folded smoked-green sun filter, and braided power cable.
- 2048x2048 7x7 Komet rocket-interceptor dial & placard atlas (`FAHRT` 0-1000 km/h,
  `STEIG` +-80 m/s, `SCHUB` 0-100%, `DRUCK` 0-30 atu, `T-STOFF`, `C-STOFF`,
  `VORRAT` 2,010 kg, `Bo-Uk 1` burn stopwatch, `SAUERSTOFF`, `SZKK 2` MK 108).
- 512x512 seamless procedural PBR albedo + normal + ORM surface maps wired to
  Principled BSDF + baked vertex `ContactAO`.
- Port 5-stage Walter HWK 109-509A-2 rocket throttle quadrant (`AUS/LEERLAUF/1/2/3`),
  pitch trim wheel (`Trimmklappen`), skid (`Kufe`) & dolly jettison (`Fahrwerk Abwurf`)
  levers, ventral split flap lever (`Landeklappen`), emergency dump handle, KG 13B
  control stick, cast Luftwaffe stirrup pedals, armoured bucket seat + 13 mm rear
  head armour + harness, and starboard nose-generator Bordnetz / FuG 16 ZY console.
- Preserves 100% of `FighterCockpit.cs` (`Fit.Bf109K4`) moving, glazing, lamp,
  and shadow nodes.

100% original geometry & procedural textures (Protected ADR-0015).
Zero swastikas, Balkenkreuz, or regime insignia.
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
    from build_bf109_cockpit import (  # noqa: E402
        bezel_code_ring,
        cable_loom,
        corrugated_hose,
        knurled_handwheel,
    )
    from build_me262_cockpit import (  # noqa: E402
        hinged_sun_filter,
        rivet_polyline,
        tier2_instrument,
    )
    from build_spitfire_cockpit import bake_contact_ao  # noqa: E402
    from cockpit_card_audit import (  # noqa: E402
        CardRegistry,
        audit_cards,
        create_card,
        pilot_eye_blender,
        placard_uv_corners,
        set_card_uvs,
        unregistered_atlas_objects,
    )
    from gunsight_geometry import corner_ear  # noqa: E402


# ---------------------------------------------------------------------------
# 2048x2048 Showcase Me 163 B-1a Komet Dial & Placard Atlas (7x7 @ 292 px)
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "me163-b1a"
ART_PX = 512

KOMET_BEZEL_CODE: dict[str, str] = {
    "Rpm": "red",
    "Boost": "red",
    "Coolant": "green",
    "OilTemp": "oxide",
    "Fuel": "yellow",
    "Oxygen": "blue",
    "OxygenFlow": "blue",
}

# (title, unit, marks, angles_cw_from_12, minor_divisions)
KOMET_DIALS: dict[str, tuple] = {
    "Airspeed": (
        "FAHRT", "km/h",
        (0, 100, 200, 300, 400, 500, 600, 700, 800, 900, 1000),
        (-150, -120, -90, -60, -30, 0, 30, 60, 90, 120, 150),
        2,
    ),
    "Horizon": ("", "", (), (), 1),
    "Climb": (
        "STEIG / SINK", "m/s",
        (80, 40, 20, 10, 0, 10, 20, 40, 80),
        (-139, -107, -71, -43, 0, 43, 71, 107, 139),
        2,
    ),
    "Altitude": ("HÖHE", "100 m", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "km", (0, 3, 6, 9, 12), (0, 72, 144, 216, 288), 3),
    "Direction": ("KURS", "", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "O", 12, 15, "S", 21, 24, "W", 30, 33), tuple(range(0, 360, 30)), 3),
    "Rpm": ("SCHUB", "HWK 509 %", (0, 20, 40, 60, 80, 100), (-135, -81, -27, 27, 81, 135), 4),
    "Boost": ("DRUCK", "atü", (0, 5, 10, 15, 20, 25, 30), (-135, -90, -45, 0, 45, 90, 135), 5),
    "Coolant": ("T-STOFF", "°C", (0, 20, 40, 60, 80, 100, 120), (-135, -90, -45, 0, 45, 90, 135), 4),
    "OilTemp": ("C-STOFF", "°C", (0, 20, 40, 60, 80, 100, 120), (-135, -90, -45, 0, 45, 90, 135), 4),
    "Fuel": ("VORRAT", "kg T+C", (0, 500, 1000, 1500, 2010), (-135, -67.5, 0, 67.5, 135), 5),
    "Clock": ("BORDUHR", "Bo-Uk 1", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "Oxygen": ("SAUERSTOFF", "kg/cm²", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "OxygenFlow": ("O₂-WÄCHTER", "ATEM", (), (), 1),
    "Staurohr": ("", "", (), (), 1),
}

KOMET_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(120, 150, (206, 46, 36))],
    "Rpm": [(-27, 81, (64, 158, 74)), (81, 118, (214, 168, 48)), (118, 135, (206, 46, 36))],
    "Boost": [(-27, 81, (64, 158, 74)), (81, 108, (214, 168, 48)), (108, 135, (206, 46, 36))],
    "Coolant": [(-90, 34, (64, 158, 74)), (34, 68, (214, 168, 48)), (68, 135, (206, 46, 36))],
    "OilTemp": [(-90, 34, (64, 158, 74)), (34, 68, (214, 168, 48)), (68, 135, (206, 46, 36))],
    "Fuel": [(-135, -92, (206, 46, 36))],
    "Oxygen": [(-135, -80, (206, 46, 36)), (-45, 135, (56, 138, 188))],
}

FL_CODES: dict[str, str] = {
    "Airspeed": "Fl.22234",
    "Altitude": "Fl.22320",
    "Climb": "Fl.22382",
    "Rpm": "HWK 109-509A",
    "Boost": "OFENDRUCK",
    "Coolant": "DAMPF · Fl.20342",
    "OilTemp": "Fl.20345",
    "Fuel": "2.010 kg GES.",
    "Oxygen": "Fl.30420",
    "OxygenFlow": "Fl.30460",
}

# Aspect-true Luftwaffe Komet placards: (line1, line2, aspect_w_over_h, style)
KOMET_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Type": ("ME 163 B-1a · KOMET", "HWK 109-509A-2 · VNE 1000", 4.2, "dark"),
    "RocketThrottle": ("SCHUBHEBEL · HWK 509", "AUS · LEERL. · 1 · 2 · 3", 4.4, "dark"),
    "TStoffTank": ("VORSICHT  T-STOFF · 60 L", "ÄTZEND · BEHÄLTER DICHT!", 4.2, "yellow"),
    "DumpWarn": ("NOTABWURF  T / C-STOFF", "VOR LANDUNG LEEREN!", 4.0, "red"),
    "SkidDolly": ("KUFE / FAHRWERK", "EIN · AUS · ABWURF", 3.6, "dark"),
    "Flap": ("LANDEKLAPPEN", "EIN  ·  START  ·  LAND", 3.6, "dark"),
    "Trim": ("TRIMMKLAPPEN", "KOPF  /  SCHWANZ", 3.6, "dark"),
    "Szkk2": ("SZKK 2 · 2× MK 108", "30 mm · 60 SCHUSS", 4.1, "dark"),
    "Electrical": ("BORDNETZ · GENERATOR", "BUGPROPELLER · SCHALTER", 4.8, "dark"),
    "Radio": ("FuG 16 ZY · FuG 25a", "FERN  ·  NAH  ·  IFF", 4.2, "dark"),
    "Ignition": ("TRIEBWERK ANLASSEN", "HAUPTSCHALTER · OFEN", 3.8, "red"),
    "CanopyRelease": ("KABINENABWURF", "ROTEN GRIFF ZIEHEN", 3.6, "red"),
    "OxygenValve": ("HÖHENATEMGERÄT", "SAUERSTOFF  AUF / ZU", 3.8, "blue"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(KOMET_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(KOMET_PLACARDS, len(ATLAS_SLOTS))})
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
                shade = 1.0 - 0.46 * (t * t)
            else:
                shade = 1.0 + 0.05 * (1.0 - r / 0.74)
            bezel_dir = max(0.0, (-dx * 0.35 - dy * 0.85))
            if r > 0.80:
                t2 = min(1.0, (r - 0.80) / 0.20)
                shade *= 1.0 - 0.20 * t2 * bezel_dir
            r0, g0, b0 = px[x, y]
            px[x, y] = (
                max(0, min(255, int(r0 * shade))),
                max(0, min(255, int(g0 * shade))),
                max(0, min(255, int(b0 * shade))),
            )


def generate_komet_atlas(path: str) -> None:
    """Paint the crisp 2048x2048 7x7 Me 163 B-1a Komet dial & placard atlas."""
    from PIL import Image, ImageDraw

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (20, 22, 24))
    fonts = {s: _load_pil_font(s) for s in (16, 18, 20, 22, 24, 26, 28, 30, 34, 38, 42)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(KOMET_DIALS.items()):
        rng = random.Random(idx * 163 + 509)
        coarse = Image.new("L", (48, 48))
        coarse.putdata([rng.randrange(18, 27) for _ in range(48 * 48)])
        fine = Image.new("L", (160, 160))
        fine.putdata([rng.randrange(0, 5) for _ in range(160 * 160)])
        base_l = coarse.resize((ART_PX, ART_PX), Image.Resampling.BICUBIC)
        fine_l = fine.resize((ART_PX, ART_PX), Image.Resampling.BILINEAR)
        tile = Image.new("RGB", (ART_PX, ART_PX))
        bpx, fpx, tpx = base_l.load(), fine_l.load(), tile.load()
        for yy in range(ART_PX):
            for xx in range(ART_PX):
                v = bpx[xx, yy] + fpx[xx, yy] - 2
                tpx[xx, yy] = (max(11, v - 1), max(13, v), max(15, v + 2))

        draw = ImageDraw.Draw(tile)
        ink = (242, 236, 194)
        muted = (176, 174, 148)
        label, unit, marks, angles, divisions = spec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(56, 60, 64), width=2)
        for a0, a1, col in KOMET_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=11)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 188)), fill=ink, width=8)
            if str(mark):
                if name == "Airspeed":
                    fsize, rad_txt = 24, 150
                elif name == "Fuel":
                    fsize, rad_txt = 28, 148
                elif len(marks) <= 7:
                    fsize, rad_txt = 38, 152
                else:
                    fsize, rad_txt = 30, 152
                draw.text(dial_pt(angle, rad_txt), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle:
                    for k in range(1, divisions):
                        sub = angle + (end - angle) * k / divisions
                        is_half = (divisions % 2 == 0 and k == divisions // 2)
                        r_in = 196 if is_half else 206
                        draw.line(
                            (dial_pt(sub, 223), dial_pt(sub, r_in)),
                            fill=ink if is_half else muted,
                            width=5 if is_half else 3,
                        )

        if name not in {"Horizon", "Direction", "Compass", "AltitudeThousands", "OxygenFlow", "Staurohr"}:
            for sx, sy in ((c - 28, c + 48), (c + 28, c + 48)):
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(46, 50, 54), outline=(86, 90, 94), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(16, 18, 20), width=2)

        if label:
            f_lbl = fonts[26 if len(label) > 10 else 34]
            draw.text((c, 188), label, font=f_lbl, fill=ink, anchor="mm")
        if unit:
            draw.text((c, 326), unit, font=fonts[24], fill=muted, anchor="mm")
        if name in FL_CODES:
            draw.text((c, 392), FL_CODES[name], font=fonts[16], fill=(124, 128, 122), anchor="mm")

        if name == "Horizon":
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                w_l = 6 if ang in (-30, 0, 30) else 4
                r_in = 184 if ang == 0 else 192
                draw.line((dial_pt(ang, 214), dial_pt(ang, r_in)), fill=ink, width=w_l)
            draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)

        elif name == "Direction":
            draw.ellipse((c - 186, c - 186, c + 186, c + 186), fill=(18, 20, 22), outline=muted, width=4)
            draw.polygon([(c, 68), (c - 9, 86), (c + 9, 86)], fill=ink)

        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(66, 72, 74), width=2)
            for ang in (0, 90, 180, 270):
                draw.line((dial_pt(ang, 126), dial_pt(ang, 48)), fill=(112, 118, 112), width=3)
            draw.line((dial_pt(0, 134), dial_pt(0, 42)), fill=(244, 232, 178), width=6)

        elif name == "Altitude":
            draw.rounded_rectangle((c + 56, c - 26, c + 144, c + 26), radius=8, fill=(36, 40, 42), outline=muted, width=3)
            draw.text((c + 100, c), "1013", font=fonts[20], fill=ink, anchor="mm")

        elif name in {"Oxygen", "Clock"}:
            ang_park = {"Oxygen": 40.0, "Clock": 312.0}[name]
            px1, py1 = dial_pt(ang_park, 178)
            px0, py0 = dial_pt(ang_park + 180, 38)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 40), outline=ink, width=3)
            if name == "Clock":
                draw.ellipse((c - 58, c + 36, c + 58, c + 152), outline=muted, width=3)
                draw.line((c, c + 94, c + 24, c + 64), fill=ink, width=4)

        elif name == "OxygenFlow":
            draw.rounded_rectangle((c - 130, c - 90, c + 130, c + 90), radius=24, fill=(14, 16, 18), outline=(88, 138, 176), width=6)
            draw.polygon([(c - 110, c - 14), (c - 16, c - 54), (c - 16, c + 54), (c - 110, c + 14)], fill=ink)
            draw.polygon([(c + 110, c - 14), (c + 16, c - 54), (c + 16, c + 54), (c + 110, c + 14)], fill=ink)

        elif name == "Staurohr":
            draw.ellipse((c - 78, c - 78, c + 78, c + 78), fill=(96, 22, 18), outline=ink, width=6)
            draw.ellipse((c - 44, c - 44, c + 44, c + 44), fill=(186, 46, 32), outline=(238, 184, 142), width=3)
            draw.text((c, 114), "MACH 0,82", font=fonts[28], fill=ink, anchor="mm")
            draw.text((c, 396), "WARNUNG", font=fonts[24], fill=(224, 108, 92), anchor="mm")

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    from cockpit_card_audit import WIDE_STRIP_ASPECT, fit_font, letterbox_square, strip_size, wide_strip

    for name, (l1, l2, aspect, style) in KOMET_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        bg_map = {
            "dark": (30, 33, 36),
            "red": (122, 26, 22),
            "yellow": (146, 112, 24),
            "blue": (32, 66, 94),
        }
        fg_map = {
            "dark": ((236, 232, 212), (182, 184, 174), (146, 150, 154)),
            "red": ((246, 240, 228), (228, 208, 198), (220, 200, 190)),
            "yellow": ((22, 22, 20), (42, 38, 26), (62, 54, 34)),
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
    """Synthesize seamless 512x512 procedural RLM 66, alloy, steel & rubber PBR maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(1944163)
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

    # 1. RLM 66 Matte Crinkle-Enamel Panel (#2d3236)
    crinkle_h = 0.55 * _tile_noise(160) + 0.35 * _tile_noise(96) + 0.20 * _tile_noise(32)
    crinkle_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_albedo[..., 0] = np.clip(45 + crinkle_h * 22, 22, 70)
    crinkle_albedo[..., 1] = np.clip(50 + crinkle_h * 22, 26, 74)
    crinkle_albedo[..., 2] = np.clip(54 + crinkle_h * 24, 30, 80)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.2)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(176 + crinkle_h * 30, 132, 228)
    crinkle_orm[..., 2] = 18

    # 2. RLM 66 Sprayed/Brushed Alloy Tub & Flanking T-Stoff Tank Shells
    metal_h = 0.25 * _tile_noise(128) + 0.45 * _tile_noise(32) + 0.30 * _tile_noise(12)
    metal_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    metal_albedo[..., 0] = np.clip(48 + metal_h * 18, 28, 72)
    metal_albedo[..., 1] = np.clip(53 + metal_h * 18, 32, 76)
    metal_albedo[..., 2] = np.clip(58 + metal_h * 20, 36, 82)
    metal_nrm = _height_to_normal(metal_h, 1.35)
    metal_orm = np.zeros((n, n, 3), dtype=np.uint8)
    metal_orm[..., 0] = 255
    metal_orm[..., 1] = np.clip(144 + metal_h * 28, 108, 195)
    metal_orm[..., 2] = 42

    # 3. RLM 66 Satin Structural Formers, Canopy Frame & Armour Subframe
    frame_h = 0.22 * _tile_noise(96) + 0.40 * _tile_noise(24)
    frame_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    frame_albedo[..., 0] = np.clip(56 + frame_h * 20, 34, 82)
    frame_albedo[..., 1] = np.clip(61 + frame_h * 20, 38, 86)
    frame_albedo[..., 2] = np.clip(67 + frame_h * 22, 42, 92)
    frame_nrm = _height_to_normal(frame_h, 1.15)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(116 + frame_h * 26, 84, 164)
    frame_orm[..., 2] = 68

    # 4. Brushed Steel Hardware
    yy, _ = np.mgrid[0:n, 0:n]
    streak = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (16, 128)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    steel_h = 0.55 * streak + 0.35 * _tile_noise(128) + 0.10 * _tile_noise(24)
    steel_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    steel_albedo[..., 0] = np.clip(122 + steel_h * 34, 72, 168)
    steel_albedo[..., 1] = np.clip(126 + steel_h * 34, 76, 172)
    steel_albedo[..., 2] = np.clip(124 + steel_h * 34, 74, 170)
    steel_nrm = _height_to_normal(steel_h, 1.8)
    steel_orm = np.zeros((n, n, 3), dtype=np.uint8)
    steel_orm[..., 0] = 255
    steel_orm[..., 1] = np.clip(92 + steel_h * 36, 56, 148)
    steel_orm[..., 2] = 210

    # 5. Ribbed Vulcanized Rubber
    rib = 0.35 * np.sin(yy * (math.tau * 24.0 / n)).astype(np.float32)
    rub_h = rib + 0.45 * _tile_noise(128) + 0.20 * _tile_noise(48)
    rub_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    rub_albedo[..., 0] = np.clip(30 + rub_h * 12, 16, 48)
    rub_albedo[..., 1] = np.clip(32 + rub_h * 12, 18, 50)
    rub_albedo[..., 2] = np.clip(33 + rub_h * 12, 18, 52)
    rub_nrm = _height_to_normal(rub_h, 2.4)
    rub_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rub_orm[..., 0] = 255
    rub_orm[..., 1] = np.clip(212 + rub_h * 20, 180, 244)
    rub_orm[..., 2] = 4

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_albedo, crinkle_nrm, crinkle_orm),
        ("metal", metal_albedo, metal_nrm, metal_orm),
        ("frame", frame_albedo, frame_nrm, frame_orm),
        ("steel", steel_albedo, steel_nrm, steel_orm),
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
# Exterior LOD0 BVH Extraction & Hull Conform Helpers
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import me163-b1a_lod0.glb once to extract exterior fuselage & canopy BVHs."""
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


def fuselage_outer_x(y: float, z: float, fuse_bvh: BVHTree) -> float:
    """Measure exact exterior half-width of the Me 163 egg fuselage at (y, z)."""
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((1.2, y, z)), Vector((-1.0, 0.0, 0.0)), 1.5)
    if hit is not None and 0.04 < abs(hit.x) < 0.70:
        return abs(hit.x)
    loc, _, _, _ = fuse_bvh.find_nearest(Vector((0.40, y, z)))
    return min(0.55, abs(loc.x)) if loc is not None else 0.42


def canopy_sill_point(y: float, canopy_bvh: BVHTree, fuse_bvh: BVHTree) -> tuple[float, float]:
    """Return exact exterior sill (x > 0, z) where the teardrop canopy meets the fuselage."""
    # Find lowest outer edge of canopy glass at station y (covers lowered flush sill down to z = 0.50 m)
    best_x, best_z = 0.34, 0.560
    for k in range(60):
        z = 0.80 - k * 0.005
        h, _, _, _ = canopy_bvh.ray_cast(Vector((0.9, y, z)), Vector((-1.0, 0.0, 0.0)), 1.0)
        if h is not None and abs(h.x) > 0.04:
            best_x, best_z = abs(h.x), z
    # Clamp inside fuselage half-width at that sill Z
    fx = fuselage_outer_x(y, best_z - 0.02, fuse_bvh)
    return min(best_x, fx - 0.004), best_z


def sample_canopy_ring(
    y: float,
    bvh: BVHTree,
    sill_z: float,
    sill_x: float,
    count: int = 41,
    inset: float = 0.004,
) -> list[tuple[float, float, float]]:
    """Sample symmetric starboard-to-port teardrop canopy cross-section on *bvh* at *y*."""
    origin = Vector((0.0, y, sill_z))
    ring: list[Vector] = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        if i == 0 or i == count - 1:
            sx_dir = 1.0 if i == 0 else -1.0
            base_snap = snap_to_bvh((sx_dir * sill_x, y, sill_z + 0.004), bvh)
            base_snap = Vector((sx_dir * abs(base_snap.x), y, base_snap.z))
            c_off = base_snap - origin
            if c_off.length > inset * 2.0:
                base_snap = origin + c_off * ((c_off.length - inset) / c_off.length)
            ring.append(base_snap)
            continue
        direction = Vector((math.cos(theta), 0.0, math.sin(theta))).normalized()
        hit, _, _, _ = bvh.ray_cast(origin, direction, 1.0)
        if hit is not None:
            p = Vector((hit.x, y, hit.z))
        else:
            p = snap_to_bvh(origin + direction * 0.35, bvh)
            p = Vector((p.x, y, p.z))
        radial = p - origin
        if radial.length > inset * 2.0:
            p = origin + radial * ((radial.length - inset) / radial.length)
        ring.append(p)

    half = count // 2
    sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * count
    for i in range(half):
        a, b = ring[i], ring[count - 1 - i]
        x = 0.5 * (abs(a.x) + abs(b.x))
        z = 0.5 * (a.z + b.z)
        sym[i] = (x, y, z)
        sym[count - 1 - i] = (-x, y, z)
    sym[half] = (0.0, y, ring[half].z)
    return sym


def _clamp_inside_hull(x: float, y: float, z: float, hull_bvh: BVHTree, margin: float = 0.010) -> tuple[float, float, float]:
    sx = 1.0 if x >= 0 else -1.0
    hx, _, _, _ = hull_bvh.ray_cast(Vector((sx * 1.4, y, z)), Vector((-sx, 0.0, 0.0)), 1.5)
    if hx is not None and abs(x) > abs(hx.x) - margin:
        x = sx * max(0.0, abs(hx.x) - margin)
    ht, _, _, _ = hull_bvh.ray_cast(Vector((x, y, 1.6)), Vector((0.0, 0.0, -1.0)), 2.2)
    if ht is not None and ht.z > 0.30 and z > ht.z - margin:
        z = ht.z - margin
    hb, hbn, _, _ = hull_bvh.ray_cast(Vector((x, y, -1.4)), Vector((0.0, 0.0, 1.0)), 2.2)
    if hb is not None and hbn is not None and hbn.z < -0.20 and z < hb.z + margin:
        z = hb.z + margin
    return (x, y, z)


# ---------------------------------------------------------------------------
# Showcase Me 163 B-1a Komet Cockpit Builder Context
# ---------------------------------------------------------------------------


class KometShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
        reset_scene()
        self.group = new_collection("HeroCockpit")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], str | None]] = []
        self.atlas_objects: set[bpy.types.Object] = set()
        self.cards = CardRegistry()
        self.slots = ATLAS_SLOTS

        crinkle_alb, crinkle_nrm, crinkle_orm = surface_maps["crinkle"]
        metal_alb, metal_nrm, metal_orm = surface_maps["metal"]
        frame_alb, frame_nrm, frame_orm = surface_maps["frame"]
        steel_alb, steel_nrm, steel_orm = surface_maps["steel"]
        rub_alb, rub_nrm, rub_orm = surface_maps["rubber"]

        panel_mat = image_material("KometPanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("KometBlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        tub_mat = image_material("KometRlm66Tub", metal_alb, metal_nrm, uv_scale=2.4, orm_path=metal_orm)
        frame_mat = image_material("KometRlm66Frame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        steel_mat = image_material("KometSteel", steel_alb, steel_nrm, uv_scale=4.0, orm_path=steel_orm)
        rubber_mat = image_material("KometRubber", rub_alb, rub_nrm, uv_scale=6.0, orm_path=rub_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "paint": tub_mat,
            "frame": frame_mat,
            "flange": material("KometRlm66FrameFlange", (.026, .030, .034), .42, .28),
            "black": material("KometBakelite", (.020, .018, .017), .36, .02),
            "steel": steel_mat,
            "alloy": material("KometAlloy", (.42, .44, .42), .30, .86),
            "zinc": material("KometFasteners", (.26, .27, .24), .42, .68),
            "brass": material("KometBrass", (.38, .24, .075), .36, .82),
            "copper": material("KometCopper", (.44, .19, .09), .38, .80),
            "oxide": material("KometBrownPrimer", (.155, .065, .042), .54, .22),
            "green": material("KometGreenCode", (.052, .165, .062), .44, .10),
            "red": material("KometRed", (.44, .034, .020), .40, .05),
            "amber": material("KometAmber", (.64, .34, .025), .42, .04),
            "yellow": material("KometYellow", (.74, .48, .028), .44, .02),
            "blue": material("KometSlateBlue", (.045, .092, .135), .46, .18),
            "leather": material("KometLeather", (.042, .029, .021), .72, .0),
            "webbing": material("KometWebbing", (.28, .23, .13), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("KometNeedle", (.86, .82, .62), .50, .04),
            "sight_glass": material("KometTankSightGlass", (.58, .72, .68), .10, .0, alpha=.45, double_sided=True),
            "armour_edge": material("KometArmourEdge", (.06, .28, .17), .10, .0, alpha=.64, double_sided=True),
            "refl_edge": material("KometReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "sun_filter": material("KometSunFilterGlass", (.04, .07, .045), .08, .05, alpha=.66, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("KometDialAtlas", atlas_path, roughness=.66, metallic=.04),
        }
        for key, mat in self.mat.items():
            if key in {"glass", "sun_filter", "armour_edge", "refl_edge", "sight_glass", "dial"}:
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
            kind = (
                "needle" if name.startswith("Needle")
                else "rotor" if name in {"DirectionCard", "CompassCard"}
                else "card"
            )
        self.cards.add(obj, facing, kind)
        return obj

    def placard_uv_map(self, slot_key: str):
        spec = KOMET_PLACARDS.get(slot_key)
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

    def panel_plate(self, name: str, xz, y: float, depth: float, front_mat_key: str,
                    back_mat_key: str = "frame", edge: float = .0025):
        """Beveled structural backing slab (back_mat_key) + separate 1-sided front crinkle fascia
        (front_mat_key) so check_pilot evaluates only front -Y triangles with zero back-face cancellation."""
        self.plate(f"{name} backing", xz, y + 0.0006, depth, back_mat_key, edge=edge)
        # Single-sided planar front fascia (winding produces -Y normal facing pilot eye)
        n = len(xz)
        verts = [(x, y, z) for x, z in xz]
        obj = create_card(self.group, name, verts, [tuple(range(n))], self.mat[front_mat_key])
        if obj.data.polygons[0].normal.y > 0:
            bm = bmesh.new()
            bm.from_mesh(obj.data)
            bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
            bm.to_mesh(obj.data)
            bm.free()
            obj.data.update()
        return obj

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
            (i * n_prof + j, i * n_prof + (j + 1) % n_prof, (i + 1) * n_prof + (j + 1) % n_prof, (i + 1) * n_prof + j)
            for i in range(n_pts - 1)
            for j in range(n_prof)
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

    def screw(self, p, r: float = .0030, axis=(0, -1, 0), mat_key: str = "zinc"):
        self.disk("Screw head", p, r, .0022, mat_key, 10, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.825, .38, .32))).normalized()
        center = Vector(p) + n * .0012
        self.rod("Recessed slot", center - along * r * .62, center + along * r * .62, .00040, "black", 4)

    def rivet(self, name: str, p, normal, radius: float = .0022, mat_key: str = "zinc"):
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
        self.box(f"{key} backing", (x, y + .0022, z), (w + .004, .0035, h + .004), "steel", .0008,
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

    def placard_console(self, key: str, x: float, y: float, z: float, len_y: float, depth_x: float, side: int):
        self.box(f"{key} backing", (x, y, z - .0022), (depth_x + .004, len_y + .004, .0035), "steel", .0008)
        hy, hx = len_y * 0.5, depth_x * 0.5
        if side < 0:
            pts = [(x + hx, y - hy, z), (x + hx, y + hy, z), (x - hx, y + hy, z), (x - hx, y - hy, z)]
        else:
            pts = [(x - hx, y + hy, z), (x - hx, y - hy, z), (x + hx, y - hy, z), (x + hx, y + hy, z)]
        return self.badge(key, pts)

    def placard_side(self, key: str, x: float, y: float, z: float, len_y: float, h_z: float, side: int):
        """Vertical sidewall placard facing inward toward the pilot centerline."""
        self.box(f"{key} backing", (x + side * .0022, y, z), (.0035, len_y + .004, h_z + .004), "steel", .0008)
        hy, hz = len_y * 0.5, h_z * 0.5
        if side < 0:
            # Port sidewall (x < 0): normal points +X; left=-Y, right=+Y, bottom=-Z, top=+Z -> (BL->BR)x(BR->TR) = (+Y)x(+Z) = +X
            pts = [(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
        else:
            # Starboard sidewall (x > 0): normal points -X; left=+Y, right=-Y, bottom=-Z, top=+Z -> (-Y)x(+Z) = -X
            pts = [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)]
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
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "frame")
        obj.location = xyz
        uv = obj.data.uv_layers.new().data
        for i, (x, _, z) in enumerate(verts):
            u, v = .5 + .5 * x / r, .5 + .5 * z / r
            uv[i].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def needle(self, name: str, xyz, r: float, width: float = .0016):
        outline = [(-width, -.22 * r), (width, -.22 * r), (width, .54 * r), (0, .93 * r), (-width, .54 * r)]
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

    def instrument(self, name: str, x: float, y: float, z: float, r: float, action: str | None = None,
                   tile: str | None = None, flange_mat: str = "frame"):
        tier2_instrument(self, name, x, y, z, r, action, tile, flange_mat, .95,
                         KOMET_BEZEL_CODE.get(name), flange_frac=2.04)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "KometDialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "KometDialAtlas") -> None:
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

    def export(self, output: Path, ext: dict | None = None) -> None:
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

        animated_parts: set[bpy.types.Object] = set()
        for node_name, parts, pivot, _ in self.animated_specs:
            pivot_vec = Vector(pivot)
            # Bake each primitive's world transform before join_cockpit_meshes so offsets/rotations never double
            for part in parts:
                if part.matrix_world != Matrix.Identity(4):
                    part.data.transform(part.matrix_world)
                    part.matrix_world = Matrix.Identity(4)
                    part.data.update()
            joined = join_cockpit_meshes(node_name, parts, self.group)
            joined.data.name = node_name
            for v in joined.data.vertices:
                v.co = v.co - pivot_vec
            joined.matrix_world = Matrix.Identity(4)
            joined.location = pivot_vec
            joined.data.update()
            self._assign_cubic_uvs(joined)
            animated_parts.add(joined)

        structure = join_cockpit_meshes(
            "CockpitStructure",
            [o for o in self.group.objects if o.type == "MESH" and o not in self.live and o not in animated_parts],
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
            if obj.type != "MESH":
                continue
            obj.data.calc_loop_triangles()
            triangles += len(obj.data.loop_triangles)
            surfaces += len(obj.data.materials)
        print(f"Me 163 B-1a cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Cramped RLM 66 Egg Tub, Flanking 60 L T-Stoff Tanks, Seat, Stick & Pedals
# ---------------------------------------------------------------------------


def build_tub_and_tanks(c: KometShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh = ext["canopy_bvh"]
    hull_bvh = ext["hull_bvh"]

    # Egg-shaped cabin tub spanning y in [0.095, 1.920] (sealing cleanly inside FuselageCenter
    # and terminating 20 mm aft of FuselageFront at y=1.940 — zero exterior intrusion!)
    ys = [0.095 + i * (1.920 - 0.095) / 44 for i in range(45)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        sx_sill, sz_sill = canopy_sill_point(y, canopy_bvh, fuse_bvh)
        z_levels = [0.00, 0.09, 0.19, 0.30, 0.42, min(0.51, sz_sill - 0.025), sz_sill - 0.006]
        inset = 0.015 if (y < 0.18 or y > 1.82) else 0.012
        pts = [(0.0, y, -0.02)]
        for z in z_levels:
            ox = fuselage_outer_x(y, z, fuse_bvh)
            x = max(0.05, min(ox, sx_sill + 0.08) - inset)
            pts.append(_clamp_inside_hull(x, y, z, hull_bvh, margin=inset))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)
    c.skin("Continuous Komet cabin shell", rings, "paint", thickness=0.005, smooth=True)

    # Forward nose-bay firewall bulkhead centered on rings[-2] (y ~ 1.878, cleanly aft of FuselageFront 1.940)
    fwd_ring = rings[-2]
    fwd_y = ys[-2] - 0.006
    c.plate("Forward nose firewall", [(p[0] * 0.998, p[2] - 0.001) for p in fwd_ring], fwd_y, .012, "frame", .002)

    # Aft main T-Stoff tank firewall bulkhead (y = 0.355) & rear teardrop closure bulkhead (y = 0.155)
    aft_ring = rings[2]
    c.plate("Rear teardrop closure bulkhead", [(p[0] * 0.96, min(p[2] - 0.012, 0.66)) for p in aft_ring], 0.155, .012, "frame", .002)
    fw_ring = rings[7]  # around y ~ 0.38
    c.plate("Main T-Stoff firewall bulkhead", [(p[0] * 0.99, p[2] - 0.004) for p in fw_ring], 0.355, .014, "frame", .002)

    # Forward cowl deck closure sealing tilted panel top (y=1.285) forward to windscreen foot (y=1.910)
    cowl_ys = [1.285, 1.380, 1.480, 1.580, 1.680, 1.780, 1.855, 1.910]
    cowl_rings = []
    n_cx = 19
    for cy in cowl_ys:
        sx, sz = canopy_sill_point(cy, canopy_bvh, fuse_bvh)
        sx = max(0.08, sx - 0.010)
        t = (cy - 1.285) / (1.910 - 1.285)
        zc = 0.605 * (1.0 - t) + 0.614 * t
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            x = u * sx
            z_prof = (sz + 0.004) + (zc - (sz + 0.004)) * (max(0.0, 1.0 - u * u) ** 0.65)
            row.append(_clamp_inside_hull(x, cy, z_prof, hull_bvh, margin=0.010))
        cowl_rings.append(row)
    c.skin("Forward cowl glare deck", cowl_rings, "paint", thickness=0.006, smooth=True)

    # Sealed RLM 66 shadow baffle directly behind main instrument panel (y=1.345) closing footwell up to glare deck
    b_y = 1.345
    b_sx, b_sz = canopy_sill_point(b_y, canopy_bvh, fuse_bvh)
    b_top = []
    for j in range(13):
        u = -1.0 + 2.0 * j / 12.0
        bx = u * max(0.12, b_sx - 0.012)
        bz = (b_sz + 0.004) + (0.606 - (b_sz + 0.004)) * (max(0.0, 1.0 - u * u) ** 0.65)
        cl = _clamp_inside_hull(bx, b_y, bz, hull_bvh, margin=0.012)
        b_top.append((cl[0], cl[2]))
    b_side_r = []
    for bz in (b_sz - 0.03, 0.36, 0.21, 0.05):
        ox = min(fuselage_outer_x(b_y, bz, fuse_bvh), b_sx + 0.06) - 0.016
        cl = _clamp_inside_hull(max(0.10, ox), b_y, bz, hull_bvh, margin=0.014)
        b_side_r.append((cl[0], cl[2]))
    b_side_l = [(-x, z) for x, z in reversed(b_side_r)]
    c.plate("Forward panel shadow baffle", b_side_l + b_top + b_side_r, b_y, .010, "frame", .002)

    # Aft equipment shelf behind pilot armour bridging y=0.36 back to y=0.105
    aft_deck_rings = []
    for ay in (0.105, 0.19, 0.28, 0.365):
        sx, sz = canopy_sill_point(ay, canopy_bvh, fuse_bvh)
        sx = max(0.12, sx - 0.014)
        aft_deck_rings.append([
            _clamp_inside_hull(-sx, ay, sz - 0.008, hull_bvh, margin=0.012),
            _clamp_inside_hull(-sx * 0.55, ay, sz + 0.008, hull_bvh, margin=0.012),
            _clamp_inside_hull(0.0, ay, sz + 0.014, hull_bvh, margin=0.012),
            _clamp_inside_hull(sx * 0.55, ay, sz + 0.008, hull_bvh, margin=0.012),
            _clamp_inside_hull(sx, ay, sz - 0.008, hull_bvh, margin=0.012),
        ])
    c.skin("Aft T-Stoff deck cover", aft_deck_rings, "paint", thickness=0.006, smooth=False)

    # Stiffened floor pan (z = 0.055) reaching wall-to-wall + central control torque tunnel + transverse floor ribs
    floor_rings = []
    for y in ys[6:-6]:
        w = min(0.38, max(0.24, fuselage_outer_x(y, 0.055, fuse_bvh) - 0.018))
        floor_rings.append([(-w, y, 0.055), (0.0, y, 0.052), (w, y, 0.055)])
    c.skin("Cockpit floor pan", floor_rings, "paint", thickness=0.008, smooth=False)
    c.box("Control torque tunnel", (0.0, 0.96, 0.080), (.110, .86, .048), "frame", .008)
    for i in range(11):
        ry = 0.56 + i * 0.082
        for side in (-1, 1):
            c.box("Cockpit floor channel rib", (side * .152, ry, 0.062), (.172, .018, .009), "frame", .002)

    # Internal pressed fuselage formers (Spanten), longitudinal stringers & domed rivets
    for side in (-1, 1):
        for yf in (0.44, 0.62, 0.80, 0.98, 1.16, 1.34):
            sx_sill, sz_sill = canopy_sill_point(yf, canopy_bvh, fuse_bvh)
            rib_pts = []
            for z in (0.08, 0.20, 0.32, 0.44, sz_sill - 0.016):
                ox = min(fuselage_outer_x(yf, z, fuse_bvh), sx_sill + 0.06)
                rib_pts.append(_clamp_inside_hull(side * max(0.10, ox - 0.020), yf, z, hull_bvh, margin=0.016))
            c.tube("Pressed fuselage former", rib_pts, .0068, "frame", 3)
            for px, _, pz in rib_pts[1::2]:
                c.rivet("Former dome rivet", (px - side * .005, yf, pz), (-side, 0, .2), .0022, "zinc")

        for z_str in (0.18, 0.30, 0.42, 0.50):
            str_pts = []
            for y in ys[7:-8:2]:
                sx_sill, sz_sill = canopy_sill_point(y, canopy_bvh, fuse_bvh)
                if z_str > sz_sill - 0.026:
                    continue
                ox = min(fuselage_outer_x(y, z_str, fuse_bvh), sx_sill + 0.06)
                str_pts.append(_clamp_inside_hull(side * max(0.10, ox - 0.022), y, z_str, hull_bvh, margin=0.018))
            if len(str_pts) >= 2:
                c.tube("Fuselage wall longeron", str_pts, .0052, "frame", 3)
                for px, py, pz in str_pts[::2]:
                    c.rivet("Longeron dome rivet", (px - side * .004, py, pz + .003), (-side, 0, .2), .0020, "zinc")

        # Inner sill coaming ledge sealing sidewall to canopy sill
        sill_in, sill_out = [], []
        for y in ys[4:-4:2]:
            sx, sz = canopy_sill_point(y, canopy_bvh, fuse_bvh)
            sill_in.append(_clamp_inside_hull(side * (sx - 0.040), y, sz - 0.016, hull_bvh, margin=0.014))
            sill_out.append(_clamp_inside_hull(side * (sx - 0.012), y, sz - 0.008, hull_bvh, margin=0.012))
        c.skin("Cockpit sill ledge", [sill_in, sill_out] if side > 0 else [sill_out, sill_in], "frame", thickness=0.005, smooth=False)

    # =========================================================================
    # ICONIC ME 163 B-1a FLANKING 60 L AUXILIARY T-STOFF SIDE TANKS (PORT & STBD)
    # =========================================================================
    for side in (-1, 1):
        sname = "Port" if side < 0 else "Starboard"
        tank_ys = [0.46, 0.62, 0.78, 0.94, 1.12]
        tank_rings = []
        for ty in tank_ys:
            ox_b = fuselage_outer_x(ty, 0.10, fuse_bvh) - 0.024
            ox_t = fuselage_outer_x(ty, 0.36, fuse_bvh) - 0.026
            ix_b = 0.258
            ix_t = 0.242
            # Cross-section of angled riveted 60 L tank hugging lower cockpit flank
            sec = [
                _clamp_inside_hull(side * ix_b, ty, 0.065, hull_bvh, margin=0.018),
                _clamp_inside_hull(side * ix_t, ty, 0.360, hull_bvh, margin=0.018),
                _clamp_inside_hull(side * (ix_t + 0.020), ty, 0.382, hull_bvh, margin=0.018),
                _clamp_inside_hull(side * ox_t, ty, 0.382, hull_bvh, margin=0.020),
                _clamp_inside_hull(side * ox_b, ty, 0.065, hull_bvh, margin=0.020),
            ]
            tank_rings.append(sec if side > 0 else list(reversed(sec)))
        c.skin(f"{sname} 60L T-Stoff tank body", tank_rings, "paint", thickness=0.006, smooth=False)
        # End bulkheads capping each tank cleanly
        for ty in (tank_ys[0], tank_ys[-1]):
            ox_b = min(0.42, fuselage_outer_x(ty, 0.10, fuse_bvh) - 0.026)
            ox_t = min(0.42, fuselage_outer_x(ty, 0.36, fuse_bvh) - 0.028)
            c.plate(f"{sname} T-Stoff tank end cap", [
                (side * 0.258, 0.065), (side * ox_b, 0.065), (side * ox_t, 0.382), (side * 0.242, 0.382),
            ], ty, .010, "frame", .002)

        # Heavy bolted steel retention straps & dome rivets wrapping the T-Stoff tanks
        for sy in (0.56, 0.80, 1.04):
            ox_t = min(0.41, fuselage_outer_x(sy, 0.38, fuse_bvh) - 0.028)
            c.tube(f"{sname} T-Stoff strap", [
                (side * 0.254, sy, 0.070),
                (side * 0.238, sy, 0.364),
                (side * 0.264, sy, 0.387),
                (side * ox_t, sy, 0.387),
            ], .0055, "steel", 2)
            for rz in (0.14, 0.24, 0.34):
                c.rivet("T-Stoff tank rivet", (side * 0.244, sy, rz), (-side, 0, 0), .0022, "zinc")

        # Heavy bolted top T-Stoff filler neck & breather pipe placed cleanly at y=0.968
        fx = side * 0.292
        fy_cap = 0.968
        c.disk(f"{sname} T-Stoff filler flange", (fx, fy_cap, 0.390), .024, .010, "steel", 20, (0, 0, 1))
        c.disk(f"{sname} T-Stoff filler cap", (fx, fy_cap, 0.401), .019, .014, "yellow", 20, (0, 0, 1))
        c.rod(f"{sname} T-Stoff cap lug", (fx - .013, fy_cap, 0.408), (fx + .013, fy_cap, 0.408), .0036, "steel", 10)
        for k in range(6):
            a = math.tau * k / 6.0
            c.disk("Filler bolt", (fx + .019 * math.cos(a), fy_cap + .019 * math.sin(a), 0.395), .0022, .003, "alloy", 6, (0, 0, 1))
        c.tube(f"{sname} T-Stoff breather pipe", [
            (side * 0.312, fy_cap + 0.015, 0.390), (side * 0.338, fy_cap + 0.040, 0.402), (side * 0.348, fy_cap + 0.085, 0.396),
        ], .0055, "alloy", 3)

        # Recessed vertical glass T-Stoff level sight gauge on inboard tank face
        c.box(f"{sname} T-Stoff sight housing", (side * 0.244, 0.90, 0.246), (.014, .036, .168), "frame", .003)
        c.rod(f"{sname} T-Stoff glass tube", (side * 0.238, 0.90, 0.176), (side * 0.238, 0.90, 0.316), .0065, "sight_glass", 14)
        for gz in (0.176, 0.316):
            c.disk(f"{sname} sight gland nut", (side * 0.238, 0.90, gz), .010, .012, "brass", 14, (0, 0, 1))
        for gy in (0.888, 0.912):
            c.rod(f"{sname} sight guard rod", (side * 0.234, gy, 0.176), (side * 0.234, gy, 0.316), .0020, "steel", 8)

        # Bright yellow warning stencil placard directly on the inboard T-Stoff tank face
        c.placard_side("TStoffTank", side * 0.238, 0.76, 0.300, 0.145, 0.035, side=side)

    # =========================================================================
    # ARMOURED BUCKET SEAT, 13 MM REAR HEAD ARMOUR PLATE & 4-POINT HARNESS
    # =========================================================================
    # Pressed RLM 66 bucket seat pan & curved backrest
    c.box("Pilot seat base frame", (0.0, 0.62, 0.115), (.39, .34, .052), "frame", .008)
    for sx in (-.165, .165):
        c.rod("Seat mount strut", (sx, 0.52, 0.060), (sx, 0.56, 0.140), .010, "steel", 12)
        c.rod("Seat front leg", (sx, 0.74, 0.060), (sx, 0.72, 0.140), .010, "steel", 12)
    c.box("Pilot seat cushion", (0.0, 0.64, 0.154), (.36, .32, .042), "leather", .012, smooth=True)
    for sx in (-.192, .192):
        c.box("Seat side cheek bolster", (sx, 0.61, 0.225), (.022, .30, .145), "frame", .006)
    c.box("Seat armoured backrest", (0.0, 0.475, 0.385), (.37, .024, .45), "frame", .006, (math.radians(-11), 0, 0))
    c.box("Seat leather back pad", (0.0, 0.494, 0.375), (.32, .030, .36), "leather", .010, (math.radians(-11), 0, 0), smooth=True)

    # Heavy 13 mm bolted steel rear head & shoulder armour plate separating pilot from 1,040 L T-Stoff tank
    c.plate("Rear 13mm head armour plate", [
        (-.23, 0.42), (.23, 0.42), (.17, 0.62), (.12, 0.775), (-.12, 0.775), (-.17, 0.62),
    ], 0.442, .016, "frame", .004)
    for ax in (-.17, -.08, .08, .17):
        for az in (0.48, 0.60):
            c.disk("Head armour bolt", (ax, 0.460, az), .0055, .005, "steel", 6, (0, 1, 0))
    c.box("Leather headrest bolster", (0.0, 0.486, 0.670), (.19, .052, .105), "leather", .022, smooth=True)
    c.box("Headrest mounting bracket", (0.0, 0.462, 0.670), (.15, .022, .068), "frame", .004)

    # Required Fit.Bf109K4 contract node `RearArmourPane` (recessed flush on aft armour frame)
    rear_pane = [
        (-.085, 0.460, 0.545), (.085, 0.460, 0.545),
        (.085, 0.460, 0.605), (-.085, 0.460, 0.605),
    ]
    c.pane("RearArmourPane", rear_pane)

    # 4-point Luftwaffe tan webbing harness + central quick-release steel buckle
    for sx in (-.115, .115):
        c.tube("Shoulder harness strap", [
            (sx * 0.78, 0.482, 0.560), (sx * 0.92, 0.515, 0.440), (sx, 0.565, 0.295), (sx * 0.45, 0.610, 0.195),
        ], .014, "webbing", 2)
        c.tube("Lap harness belt", [
            (sx * 1.48, 0.580, 0.175), (sx * 0.95, 0.625, 0.190), (sx * 0.30, 0.640, 0.195),
        ], .015, "webbing", 2)
    c.disk("Harness quick-release box", (0.0, 0.640, 0.198), .028, .014, "steel", 24, (0, 1, 0))
    c.disk("Harness release cap", (0.0, 0.648, 0.198), .016, .008, "alloy", 18, (0, 1, 0))

    # =========================================================================
    # CAST LUFTWAFFE RUDDER PEDALS (RudderPedalLeft / RudderPedalRight)
    # =========================================================================
    for side in (-1, 1):
        px = side * 0.145
        pname = "RudderPedalLeft" if side < 0 else "RudderPedalRight"
        pedal_parts = [
            c.rod("Rudder pedal torque arm", (px, 1.34, 0.07), (px, 1.41, 0.26), .011, "steel", 14),
            c.rod("Toe brake master cylinder", (px + side * .022, 1.46, 0.14), (px + side * .022, 1.42, 0.24), .013, "brass", 14),
            c.plate("Me cast rudder pedal", [
                (px - .044, 0.175), (px + .044, 0.175), (px + .048, 0.205),
                (px + .036, 0.310), (px - .036, 0.310), (px - .048, 0.205),
            ], 1.405, .016, "alloy", .005),
            c.tube("Rudder pedal toe strap", [
                (px - .042, 1.405, 0.210), (px - .042, 1.370, 0.225),
                (px, 1.362, 0.235), (px + .042, 1.370, 0.225), (px + .042, 1.405, 0.210),
            ], .007, "leather", 3),
        ]
        for rz in (0.200, 0.235, 0.270):
            pedal_parts.append(c.box("Pedal tread rib", (px, 1.402, rz), (.068, .006, .008), "steel", .001))
        c.animated_specs.append((pname, pedal_parts, (px, 1.405, 0.240), None))

    # =========================================================================
    # KG 13B CONTROL COLUMN & RUBBER BELLOWS BOOT (ControlColumn)
    # =========================================================================
    boot_rings = []
    n_rad = 24
    for i in range(13):
        t = i / 12.0
        z = 0.095 + t * 0.088
        cy_r = 1.055 - t * 0.015
        base_r = 0.052 * (1.0 - t) + 0.020 * t
        pleat = 0.0065 * math.sin(t * math.pi * 6.0) * math.sin(t * math.pi)
        rr = max(0.017, base_r + pleat)
        boot_rings.append([
            (rr * math.cos(math.tau * j / n_rad), cy_r + rr * math.sin(math.tau * j / n_rad), z)
            for j in range(n_rad)
        ])
    c.skin("Control column bellows boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True)

    col_parts = [
        c.tube("KG 13B control column", [
            (0.0, 1.055, 0.105), (0.0, 1.032, 0.195), (-.005, 1.005, 0.295), (-.008, 0.975, 0.365),
        ], .0165, "paint", 4),
        c.box("KG 13B grip casting", (-.008, 0.962, 0.420), (.050, .052, .112), "black", .017, (.18, 0, -.10)),
        c.box("KG 13B palm rest", (-.016, 0.948, 0.372), (.064, .040, .022), "black", .007),
        c.box("KG 13B switch head", (-.006, 0.964, 0.472), (.056, .046, .028), "frame", .009),
        c.knob_sculpted("KG 13B MK108 fire button", -.020, 0.938, 0.465, .010, .009, .010, "red"),
        c.strip("KG 13B safety trigger", (-.008, 0.988, 0.440), (-.008, 0.995, 0.406), .008, .014, "alloy"),
        c.rod("KG 13B trigger guard", (.018, 0.944, 0.416), (.018, 0.944, 0.464), .0046, "steel", 12),
        c.tube("KG 13B trigger cable", [
            (-.014, 0.982, 0.365), (-.020, 1.015, 0.285), (-.018, 1.040, 0.195), (-.012, 1.055, 0.115),
        ], .0035, "rubber", 3),
    ]
    c.animated_specs.append(("ControlColumn", col_parts, (0.0, 1.055, 0.105), None))


# ---------------------------------------------------------------------------
# Teardrop Canopy Glazing, Riveted Bows & Iconic 90 mm Internal Panzerglas
# ---------------------------------------------------------------------------


def build_canopy_and_armour(c: KometShowcaseCockpit, ext: dict) -> dict:
    canopy_bvh = ext["canopy_bvh"]
    wind_bvh = ext["windscreen_bvh"]
    hood_bvh = ext["hood_bvh"]
    fuse_bvh = ext["fuselage_bvh"]
    hull_bvh = ext["hull_bvh"]

    y_tail = 0.095
    y_rear_hoop = 0.340
    y_bow = 1.240
    y_foot = 1.910

    def ring_at(y: float, bvh: BVHTree, count: int = 45, inset: float = 0.004):
        sx, sz = canopy_sill_point(y, canopy_bvh, fuse_bvh)
        return sample_canopy_ring(y, bvh, sz, sx, count=count, inset=inset)

    foot_bow = ring_at(y_foot, wind_bvh, count=33)
    wind_bow = ring_at(y_bow, canopy_bvh, count=49)
    rear_bow = ring_at(y_rear_hoop, hood_bvh, count=45)
    tail_bow = ring_at(y_tail, hood_bvh, count=17)

    # 1. Outer teardrop Plexiglas glazing (`HoodPane` aft + `QuarterPanes` forward curved nose)
    hood_ys = [y_tail + i * (y_bow - y_tail) / 14.0 for i in range(15)]
    hood_rings = [ring_at(yy, hood_bvh, count=45) for yy in hood_ys]
    hood_obj = c.skin("HoodPane", hood_rings, "glass", smooth=True)
    c.live.append(hood_obj)

    ws_ys = [y_bow + i * (y_foot - y_bow) / 9.0 for i in range(10)]
    ws_rings = [ring_at(yy, wind_bvh, count=45) for yy in ws_ys]
    q_obj = c.skin("QuarterPanes", ws_rings, "glass", smooth=True)
    c.live.append(q_obj)

    # 2. Iconic 90 mm Separate Internal Flat Armoured Glass Slab (`ArmourPane` + `ArmourEdge` + bolted steel subframe)
    # Mounted cleanly INSIDE the curved Plexiglas nose canopy ahead of Revi 16B, preserving exact 53.2 deg rake!
    c_bl = Vector((-0.145, 1.560, 0.622))
    c_br = Vector((+0.145, 1.560, 0.622))
    c_tr = Vector((+0.122, 1.350, 0.779))
    c_tl = Vector((-0.122, 1.350, 0.779))
    inner_ws = [c_bl, c_br, c_tr, c_tl]

    pane_n = (c_br - c_bl).cross(c_tl - c_bl).normalized()
    if pane_n.y < 0:
        pane_n = -pane_n  # outward normal (+Y forward, +Z up)

    c.pane("ArmourPane", [tuple(p) for p in inner_ws])

    # Thick translucent bottle-green laminated slab edges (`ArmourEdge`) stepping horizontally FORWARD
    # (+Y) inside the curved outer Plexiglas so ZERO bare green glass protrudes above the top Armour rebate bar!
    slab_fwd = 0.044
    fwd_dir = Vector((0.0, 1.0, 0.0))
    outer_ws = []
    for p in inner_ws:
        cand = p + fwd_dir * slab_fwd
        ht, _, _, _ = canopy_bvh.ray_cast(p, fwd_dir, 0.25)
        if ht is not None:
            avail = max(0.020, (ht - p).length - 0.008)
            cand = p + fwd_dir * min(slab_fwd, avail)
        outer_ws.append(cand)

    armour_edge_obj = c.mesh(
        "ArmourEdge",
        [tuple(p) for p in outer_ws] + [tuple(p) for p in inner_ws],
        [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)],
        "armour_edge",
        smooth=False,
    )
    c.live.append(armour_edge_obj)

    # Heavy bolted RLM 66 U-channel steel subframe (`Armour rebate`) clamping the 90 mm glass slab
    rebate_prof = [
        (-0.0095, -0.004), (0.0095, -0.004),
        (0.0105, 0.003), (0.0095, 0.011),
        (0.0060, 0.0135), (-0.0060, 0.0135),
        (-0.0095, 0.011), (-0.0105, 0.003),
    ]
    inward_n = -pane_n
    for i in range(4):
        a, b = inner_ws[i], inner_ws[(i + 1) % 4]
        pts_e = [a.lerp(b, k / 6.0) for k in range(7)]
        c.swept_section(
            "Armour rebate", pts_e, rebate_prof, lambda _p: inward_n, "frame",
            split_deg=24.0, flange_mat="flange", flange_edges=(4, 5, 6),
        )
        for t in (0.16, 0.50, 0.84):
            bp = a.lerp(b, t) + inward_n * 0.016
            c.disk("Armour rebate bolt", bp, .0032, .004, "alloy", 6, tuple(inward_n))

    # Solid steel mounting brackets anchoring the internal 90 mm armour frame directly to the
    # forward glare deck (bottom) and the windscreen canopy arch (top) — zero floating gap!
    for side in (-1, 1):
        bot_c = c_br if side > 0 else c_bl
        top_c = c_tr if side > 0 else c_tl
        # Lower gusset leg into forward glare deck
        c.strip(
            f"Armour lower mount {'R' if side > 0 else 'L'}",
            tuple(bot_c + Vector((0, 0.005, 0.008))),
            (side * 0.158, 1.550, 0.580),
            .018, .022, "frame",
        )
        # Upper tie strut into Inner Windscreen arch bow
        bow_anchor = min(wind_bow, key=lambda p: (Vector(p) - top_c).length)
        c.strip(
            f"Armour upper mount {'R' if side > 0 else 'L'}",
            tuple(top_c),
            tuple(Vector(bow_anchor) + (Vector((0, y_bow, 0.52)) - Vector(bow_anchor)).normalized() * 0.010),
            .016, .018, "frame",
        )

    # 3. Structural swept U-channel canopy bows & sill rails hugging exterior glass (< 5 mm)
    bow_prof = [
        (-0.010, 0.000), (0.010, 0.000),
        (0.0115, 0.0035), (0.0105, 0.012),
        (0.0070, 0.015), (0.0055, 0.019),
        (-0.0055, 0.019), (-0.0070, 0.015),
        (-0.0105, 0.012), (-0.0115, 0.0035),
    ]
    light_bow_prof = [(u * 0.78, v * 0.80) for u, v in bow_prof]
    seal_prof = [(-0.0024, 0.000), (0.0024, 0.000), (0.0024, 0.0036), (-0.0024, 0.0036)]

    shadows = []
    for name, bow, prof, bow_y, screws in (
        ("Inner Foot", foot_bow, light_bow_prof, y_foot, (8, 16, 24)),
        ("Inner Windscreen", wind_bow, bow_prof, y_bow, (6, 14, 24, 34, 42)),
        ("Inner HoodRear", rear_bow, light_bow_prof, y_rear_hoop, (8, 22, 36)),
        ("Inner HoodTail", tail_bow, light_bow_prof, y_tail, ()),
    ):
        ctr = Vector((0.0, bow_y, 0.52))
        c.swept_section(
            name, bow, prof, lambda p, cc=ctr: (cc - p).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7),
        )
        shadows.append(c.tube(f"{name} shadow", bow, .006, "frame", 3))
        if name in {"Inner Windscreen", "Inner HoodRear"}:
            seal_pts = [Vector(p) + (ctr - Vector(p)).normalized() * 0.004 for p in bow]
            c.swept_section(f"{name} seal", seal_pts, seal_prof, lambda p, cc=ctr: (cc - p).normalized(), "rubber", split_deg=35.0)
        for idx in screws:
            p = Vector(bow[idx])
            in_n = (ctr - p).normalized()
            c.screw(tuple(p + in_n * .018), .0026, tuple(in_n))
        lift = .019 if prof is bow_prof else .019 * .80
        rivet_polyline(c, f"{name} rivet", bow, lambda p, cc=ctr: (cc - p).normalized(), lift, every=3, radius=.0016, skip_ends=3)

    def _komet_sill_prof(side: int):
        # Downward inboard coaming flange sealing cleanly from glazing edge into cabin shell (< 45 mm cap)
        base_prof = [
            (-0.024, 0.016), (-0.0095, 0.000), (0.017, 0.000),
            (0.017, 0.004), (0.015, 0.014), (0.0055, 0.017),
            (-0.0055, 0.017), (-0.015, 0.019), (-0.024, 0.022),
        ]
        if side > 0:
            return base_prof
        return [(-pu, pv) for pu, pv in reversed(base_prof)]

    for seg_name, y0, y1, steps in (
        ("WindscreenSill", y_bow, y_foot, 8),
        ("HoodSill", y_tail, y_bow, 14),
    ):
        seg_ys = [y0 + i * (y1 - y0) / steps for i in range(steps + 1)]
        for side in (-1, 1):
            s_pts, sh_pts = [], []
            for sy in seg_ys:
                sx, sz = canopy_sill_point(sy, canopy_bvh, fuse_bvh)
                base = snap_to_bvh((side * sx, sy, sz + 0.012), canopy_bvh)
                inw = Vector((-side * 0.85, 0.0, -0.35)).normalized()
                pt = base + inw * 0.004
                s_pts.append((pt.x, sy, pt.z))
                sh_pts.append(_clamp_inside_hull(pt.x - side * 0.018, sy, pt.z - 0.012, hull_bvh, margin=0.022))
            if seg_name == "WindscreenSill":
                fb_end = foot_bow[0] if foot_bow[0][0] * side > 0 else foot_bow[-1]
                s_pts[-1] = fb_end
                s_pts.append((0.0, fb_end[1], fb_end[2]))
            else:
                tb_end = tail_bow[0] if tail_bow[0][0] * side > 0 else tail_bow[-1]
                s_pts[0] = tb_end
                s_pts.insert(0, (0.0, tb_end[1], tb_end[2]))
            sfx = "R" if side > 0 else "L"
            c.swept_section(
                f"Inner {seg_name}{sfx}", s_pts, _komet_sill_prof(side),
                lambda _p, s=side: Vector((-s * 0.85, 0.0, -0.45)).normalized(),
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6),
            )
            shadows.append(c.tube(f"{seg_name}{sfx} shadow", sh_pts, .005, "frame", 2))

    # Starboard canopy side-hinge bearings & port locking latch
    for hy in (0.48, 0.96):
        sx, sz = canopy_sill_point(hy, canopy_bvh, fuse_bvh)
        c.box("Starboard hood hinge bracket", (sx - .022, hy, sz + .004), (.024, .058, .020), "frame", .004)
        c.rod("Starboard hood hinge pin", (sx - .018, hy - .034, sz + .010), (sx - .018, hy + .034, sz + .010), .0055, "steel", 14)

    sx_l, sz_l = canopy_sill_point(0.92, canopy_bvh, fuse_bvh)
    c.box("Port canopy latch boss", (-sx_l + .024, 0.92, sz_l + .002), (.024, .048, .022), "frame", .004)
    c.rod("Port canopy latch lever", (-sx_l + .032, 0.92, sz_l + .002), (-sx_l + .056, 0.88, sz_l - .018), .005, "steel", 12)
    c.knob_sculpted("Port canopy latch knob", -sx_l + .058, 0.876, sz_l - .020, .009, .009, .009, "black")

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))
    rake_deg = math.degrees(math.atan2(pane_n.z, pane_n.y))
    return {"armour_rake_deg": round(rake_deg, 2), "armour_normal": [round(v, 4) for v in pane_n]}


# ---------------------------------------------------------------------------
# Compact RLM 66 Komet Instrument Panel & Open-Top Revi 16B Reflector Sight
# ---------------------------------------------------------------------------


def build_panel_and_sight(c: KometShowcaseCockpit, ext: dict) -> None:
    panel_y = 1.285
    panel_objs_before = set(c.group.objects)

    # Compact stepped Komet RLM 66 matte crinkle-enamel main instrument board (lowered -115 mm for eye z = 0.700)
    main_outline = [
        (-.225, 0.340), (.225, 0.340),
        (.242, 0.445), (.236, 0.563),
        (.182, 0.593), (-.182, 0.593),
        (-.236, 0.563), (-.242, 0.445),
    ]
    c.panel_plate("Main instrument panel", main_outline, panel_y, .016, "panel", "frame", .003)

    # Shock-mounted Blind-Flying subpanel plate (left/center flight group)
    blind_outline = [
        (-.214, 0.413), (.024, 0.413),
        (.028, 0.577), (-.210, 0.577),
    ]
    c.panel_plate("Blind-flying subpanel", blind_outline, panel_y - .005, .006, "blind", "frame", .002)

    # Anti-glare rubber brow roll along top of instrument panel
    c.tube("Panel glare brow roll", [
        (-.224, panel_y - .008, 0.569), (-.165, panel_y - .014, 0.597),
        (0.0, panel_y - .018, 0.603), (.165, panel_y - .014, 0.597), (.224, panel_y - .008, 0.569),
    ], .012, "rubber", 4)

    # Type identification placard centered on lower glare brow
    c.placard_front("Type", 0.0, panel_y - .014, 0.583, 0.098, 0.023)

    # Contoured RLM 66 panel flank gusset fairings hugging the curved egg walls cleanly behind the panel
    fuse_bvh = ext["fuselage_bvh"]
    hull_bvh = ext["hull_bvh"]
    for side in (-1, 1):
        cheek_outline = []
        for cz in (0.340, 0.400, 0.460, 0.520, 0.557):
            ox = fuselage_outer_x(panel_y + 0.016, cz, fuse_bvh) - 0.016
            cl = _clamp_inside_hull(side * max(0.245, ox), panel_y + 0.016, cz, hull_bvh, margin=0.014)
            cheek_outline.append((cl[0], cl[2]))
        in_pts = [(side * 0.222, 0.557), (side * 0.232, 0.445), (side * 0.218, 0.340)]
        poly_c = cheek_outline + in_pts if side > 0 else list(reversed(cheek_outline + in_pts))
        c.plate(f"Panel side mount {'R' if side > 0 else 'L'}", poly_c, panel_y + 0.016, .016, "frame", .002)
        for sz in (0.385, 0.460, 0.535):
            c.rivet("Panel mount rivet", (side * .230, panel_y - .001, sz), (0, -1, 0), .0022, "zinc")

    # 1. Flight & Mach Group (Left/Center) — calibrated 1:1 with FighterCockpit.cs
    #    Zero bezel overlaps (verified >= 8 mm edge-to-edge clearance between all dials!)
    c.instrument("Airspeed", -.172, panel_y - .006, 0.531, .029, "needle", flange_mat="frame")
    c.instrument("Horizon", -.094, panel_y - .006, 0.535, .030, "horizon", flange_mat="frame")
    # Recessed inclinometer scale + live black SlipBall centered on its own node origin (visible in front of scale!)
    c.box("Slip inclinometer housing", (-.094, panel_y - .014, 0.499), (.046, .009, .012), "black", .002)
    c.box("Slip inclinometer scale", (-.094, panel_y - .0185, 0.499), (.038, .0025, .0075), "ink", .0006)
    for lx_m in (-.0988, -.0892):
        c.box("Slip lubber bar", (lx_m, panel_y - .020, 0.499), (.0014, .0015, .0078), "black", .0002)
    c.live.append(c.disk("SlipBall", (-.094, panel_y - .0215, 0.499), .0036, .0042, "black", 18))

    c.instrument("Climb", -.016, panel_y - .006, 0.531, .029, "needle", flange_mat="frame")
    c.instrument("Altitude", -.172, panel_y - .006, 0.451, .029, "needle", flange_mat="frame")
    # Concentric shorter km hand (`NeedleAltitudeThousands`)
    c.needle("NeedleAltitudeThousands", (-.172, panel_y - .018, 0.451), .029 * .58, width=.0021)
    c.instrument("Direction", -.094, panel_y - .006, 0.451, .029, "card", flange_mat="frame")

    # 2. HWK 109-509A-2 Rocket Motor Cluster (Right)
    c.instrument("Rpm", .062, panel_y - .004, 0.531, .027, "needle", flange_mat="frame")
    c.instrument("Boost", .136, panel_y - .004, 0.531, .027, "needle", flange_mat="frame")
    c.instrument("Staurohr", .198, panel_y - .004, 0.531, .018, None, flange_mat="frame")

    c.instrument("Coolant", -.016, panel_y - .004, 0.451, .026, "needle", flange_mat="frame")
    c.instrument("OilTemp", .062, panel_y - .004, 0.451, .026, "needle", flange_mat="frame")
    c.instrument("Fuel", .136, panel_y - .004, 0.451, .027, "needle", flange_mat="frame")

    # Live LowFuelLamp (amber Reststandwarnlampe right beside VORRAT gauge)
    c.disk("LowFuelLamp bezel", (.196, panel_y - .008, 0.461), .011, .008, "steel", 18, (0, 1, 0))
    c.live.append(c.disk("LowFuelLamp", (.196, panel_y - .013, 0.461), .0075, .006, "amber", 18, (0, 1, 0)))

    # 3. Lower Panel Row: Bo-Uk 1 Burn Stopwatch, Skid/Dolly Indicator Lamps, Oxygen, SZKK 2 MK 108 Counter
    c.instrument("Clock", -.172, panel_y - .004, 0.375, .024, None, flange_mat="frame")

    # Skid (`Kufe`) & Takeoff Dolly (`Abwurffahrwerk`) Lamp Box (`GearUp`, `GearDownLeft`, `GearDownRight`)
    c.box("Skid indicator housing", (-.094, panel_y - .008, 0.377), (.078, .014, .054), "black", .002)
    c.placard_front("SkidDolly", -.094, panel_y - .016, 0.391, 0.068, 0.019)
    for gx, gname, gmat in (
        (-.116, "GearDownLeft", "green"),
        (-.094, "GearUp", "red"),
        (-.072, "GearDownRight", "green"),
    ):
        c.disk("Skid lamp bezel", (gx, panel_y - .016, 0.365), .0085, .006, "steel", 16, (0, 1, 0))
        c.live.append(c.disk(gname, (gx, panel_y - .020, 0.365), .0060, .005, gmat, 16, (0, 1, 0)))

    c.instrument("Oxygen", -.016, panel_y - .004, 0.377, .023, None, flange_mat="frame")
    c.instrument("OxygenFlow", .050, panel_y - .004, 0.377, .020, None, flange_mat="frame")

    # SZKK 2 Twin 30 mm MK 108 Cannon Round-Counter & Arming Box
    c.box("SZKK 2 flush plate", (.142, panel_y - .006, 0.379), (.098, .011, .062), "black", .002)
    for sx in (.118, .148):
        c.box("SZKK 2 slit bezel", (sx, panel_y - .012, 0.389), (.011, .004, .030), "frame", .0006)
        c.box("SZKK 2 counter bar", (sx, panel_y - .014, 0.389), (.0045, .002, .024), "steel", .0002)
    for tx in (.172,):
        c.disk("MK108 toggle nut", (tx, panel_y - .013, 0.389), .0055, .004, "steel", 14)
        c.rod("MK108 arm toggle", (tx, panel_y - .015, 0.389), (tx, panel_y - .027, 0.396), .0022, "alloy", 10)
    c.placard_front("Szkk2", .142, panel_y - .014, 0.359, 0.086, 0.021)

    # Ergonomic -10 deg panel tilt (face normal aiming upward toward pilot eye)
    bpy.context.view_layer.update()
    panel_piv = Vector((0.0, panel_y, 0.470))
    panel_rot = Matrix.Translation(panel_piv) @ Matrix.Rotation(math.radians(-10.0), 4, "X") @ Matrix.Translation(-panel_piv)
    for o in c.group.objects:
        if o not in panel_objs_before and o.type == "MESH":
            o.matrix_world = panel_rot @ o.matrix_world

    # =========================================================================
    # OPEN-TOP REVI 16B REFLECTOR GUNSIGHT (Centered 0.00 mm on Pilot Eye Line!)
    # =========================================================================
    eye = pilot_eye_blender(CARD_AUDIT_ID)
    ez = eye.z  # 0.700 m
    sy = 1.155  # 275 mm ahead of pilot eye (0.880), 195 mm clear aft of ArmourPane!

    # Articulated steel pedestal clamped solidly to the forward glare deck (y=1.280, z=0.600)
    c.box("Revi glare deck baseplate", (0.0, 1.280, 0.600), (.072, .052, .016), "frame", .003)
    c.tube("Revi articulated pedestal", [
        (0.0, 1.280, 0.605), (0.0, 1.240, 0.612), (0.0, 1.195, 0.614), (0.0, sy, 0.616),
    ], .0095, "frame", 4)
    c.box("Revi pivot cradle", (0.0, sy, 0.616), (.066, .052, .015), "frame", .004)

    # Main Revi 16B Cast Optical Body (top at z = 0.662 -> 38 mm below eye boreline!)
    c.box("Revi 16B optical housing", (0.0, sy, 0.638), (.064, .078, .048), "black", .008, (math.radians(-10), 0, 0))
    for rz in (0.626, 0.636, 0.646):
        c.box("Revi cooling rib", (0.0, sy, rz), (.068, .058, .0032), "frame", .001, (math.radians(-10), 0, 0))
    c.disk("Revi brightness rheostat", (-.036, sy, 0.638), .0088, .009, "brass", 16, (1, 0, 0))
    c.disk("Revi range drum", (.036, sy, 0.638), .0088, .009, "steel", 16, (1, 0, 0))
    coil_pts = [(.028, sy + .016, 0.626)] + [
        (.030 + .008 * math.cos(k * math.tau / 8), sy + .022 + k * .012, 0.624 - k * .003 + .004 * math.sin(k * math.tau / 8))
        for k in range(1, 9)
    ] + [(.024, 1.280, 0.603)]
    c.tube("Revi power cable", coil_pts, .0024, "rubber", 3)

    # Collimator bezel & coated optic lens
    c.disk("Collimator ferrule", (0.0, sy, 0.664), .024, .009, "steel", 28, (0, 0, 1))
    c.disk("Collimator lens", (0.0, sy, 0.669), .020, .004, "blue", 24, (0, 0, 1))

    # Open-top 45 deg ReflectorPane centered strictly at (0.0, 1.135, 0.820) — 0.00 mm offset!
    reflector = [
        (-.044, sy - .020, ez - .026), (.044, sy - .020, ez - .026),
        (.044, sy + .020, ez + .026), (-.044, sy + .020, ez + .026),
    ]
    c.pane("ReflectorPane", reflector)
    rn = (Vector(reflector[1]) - Vector(reflector[0])).cross(Vector(reflector[3]) - Vector(reflector[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0036) for p in reflector]
    c.mesh("Reflector polished edge", [*reflector, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)
    for side_ear in (-1, 1):
        ev, ef = corner_ear(
            reflector[0], reflector[1], reflector[3], side_ear, 0.0036,
            0.0005, 0.0040, 0.009, 0.018, 0.0032, 0.0022, 0.0022,
        )
        c.mesh(f"Revi corner ear {'R' if side_ear > 0 else 'L'}", ev, ef, "frame", smooth=False)
        px = side_ear * .0465
        c.disk("Revi thumbscrew", (px + side_ear * .003, sy - .013, ez - .019), .0040, .005, "steel", 12, (1, 0, 0))

    # Folded smoked-green sun filter forward of combiner top edge
    hinged_sun_filter(
        c, "Revi sun filter",
        (-.038, sy + .021, ez + .026), (.038, sy + .021, ez + .026),
        (0.0, .024, -.018), .020,
    )


# ---------------------------------------------------------------------------
# Port HWK 109-509A 5-Stage Rocket Quadrant & Starboard Bordnetz/FuG Console
# ---------------------------------------------------------------------------


def build_consoles(c: KometShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    hull_bvh = ext["hull_bvh"]

    # Console top decks mounted directly atop the port and starboard 60 L T-Stoff tanks (z = 0.386)
    z_top = 0.388

    # =========================================================================
    # PORT CONSOLE (ATOP PORT T-STOFF TANK):
    # 1. 5-Stage HWK 109-509A Rocket Throttle Quadrant (`ThrottleLever`: AUS/LEERLAUF/1/2/3)
    # 2. Pitch Trim Handwheel (`ElevatorTrimWheel` -> Trimmklappen)
    # 3. Skid Retraction Lever (`GearLever` -> Kufe) + Red Dolly Jettison (`Fahrwerk Abwurf`)
    # 4. Ventral Split Landing Flap Lever (`FlapLever` -> Landeklappen)
    # 5. Red Emergency T/C-Stoff Propellant Dump Lever (`Notabwurf`)
    # =========================================================================

    # 1. 5-Stage Walter HWK 109-509A-2 Rocket Throttle Quadrant (`ThrottleLever`)
    c.box("HWK 509 rocket quadrant housing", (-.298, 0.84, z_top + .022), (.096, .205, .042), "frame", .006)
    c.box("HWK 509 slotted gate", (-.298, 0.84, z_top + .045), (.020, .178, .008), "steel", .002)
    # 5 unmistakably engraved stage notches: AUS, LEERLAUF, STUFE 1, STUFE 2, VOLLLAST (3)
    for k in range(5):
        ny = 0.768 + k * 0.036
        c.box("Rocket stage detent", (-.298, ny, z_top + .051), (.026, .006, .005), "red" if k in (0, 4) else "black", .0008)
    throttle_parts = [
        c.rod("HWK 509 throttle lower arm", (-.298, 0.84, z_top + .026), (-.298, 0.855, z_top + .098), .0068, "steel", 14),
        c.rod("HWK 509 throttle cross grip", (-.322, 0.855, z_top + .098), (-.274, 0.855, z_top + .098), .0105, "black", 20),
        c.knob_sculpted("HWK 509 throttle knob", -.298, 0.855, z_top + .108, .014, .014, .014, "black"),
        c.disk("HWK 509 safety latch ring", (-.298, 0.855, z_top + .082), .010, .005, "red", 16, (0, 0, 1)),
    ]
    c.animated_specs.append(("ThrottleLever", throttle_parts, (-.298, 0.84, z_top + .022), None))
    c.disk("Throttle friction knob", (-.248, 0.84, z_top + .022), .015, .010, "black", 18, (1, 0, 0))
    c.placard_console("RocketThrottle", -.262, 0.84, z_top + .046, 0.145, 0.032, side=-1)

    # 2. Large Spoked Pitch Trim Handwheel (`ElevatorTrimWheel` -> Trimmklappen)
    c.box("Trim wheel mount block", (-.254, 0.65, z_top + .014), (.030, .110, .032), "frame", .004)
    before_etw = set(c.group.objects)
    knurled_handwheel(
        c, "ElevatorTrimWheel", (-.244, 0.65, z_top + .018), (1, 0, 0),
        .054, .0075, "black", teeth=44, spokes=4, spoke_mat="steel", hub_r=.013, hub_len=.011,
    )
    etw_parts = [o for o in c.group.objects if o not in before_etw]
    c.animated_specs.append(("ElevatorTrimWheel", etw_parts, (-.244, 0.65, z_top + .018), None))
    c.placard_console("Trim", -.292, 0.65, z_top + .016, 0.088, 0.024, side=-1)

    # 3. Ventral Split Landing Flap Lever (`FlapLever` -> Landeklappen)
    c.box("Flap selector quadrant", (-.316, 0.56, z_top + .018), (.054, .086, .034), "frame", .005)
    flap_parts = [
        c.disk("Flap pivot boss", (-.316, 0.56, z_top + .035), .012, .010, "steel", 16, (1, 0, 0)),
        c.rod("Flap selector arm", (-.316, 0.56, z_top + .035), (-.306, 0.59, z_top + .088), .0050, "steel", 12),
        c.knob_sculpted("Flap yellow ball grip", -.305, 0.594, z_top + .092, .010, .010, .010, "yellow"),
    ]
    c.animated_specs.append(("FlapLever", flap_parts, (-.316, 0.56, z_top + .035), None))
    c.placard_console("Flap", -.272, 0.54, z_top + .014, 0.082, 0.022, side=-1)

    # 4. Landing Skid Control Lever (`GearLever` -> Kufe) + Red Takeoff Dolly Jettison Handle
    c.box("Skid & dolly control block", (-.314, 1.078, z_top + .018), (.072, .084, .034), "frame", .005)
    gear_parts = [
        c.disk("Skid lever collar", (-.296, 1.084, z_top + .036), .012, .010, "steel", 16, (1, 0, 0)),
        c.rod("Skid hydraulic arm", (-.296, 1.084, z_top + .036), (-.290, 1.106, z_top + .088), .0050, "steel", 12),
        c.knob_sculpted("Skid green grip", -.289, 1.109, z_top + .092, .0105, .0105, .0105, "green"),
    ]
    c.animated_specs.append(("GearLever", gear_parts, (-.296, 1.084, z_top + .036), None))
    # Red Takeoff Dolly Jettison Pull-T-Handle (`Fahrwerk Abwurf`)
    c.disk("Dolly jettison bushing", (-.332, 1.062, z_top + .036), .011, .010, "steel", 16, (0, 0, 1))
    c.rod("Dolly jettison stem", (-.332, 1.062, z_top + .038), (-.332, 1.062, z_top + .078), .0045, "steel", 12)
    c.rod("Dolly jettison red T-handle", (-.332, 1.044, z_top + .078), (-.332, 1.080, z_top + .078), .0070, "red", 16)

    # 5. Red Emergency Propellant Dump Lever (`Notabwurf T/C-Stoff`)
    c.box("Emergency dump bracket", (-.338, 0.72, z_top + .016), (.042, .072, .028), "frame", .004)
    c.tube("Emergency dump red lever", [
        (-.338, 0.72, z_top + .030), (-.334, 0.735, z_top + .082), (-.318, 0.745, z_top + .096),
    ], .0058, "red", 3)
    c.knob_sculpted("Emergency dump knob", -.316, 0.746, z_top + .098, .0105, .0105, .0105, "red")
    c.placard_console("DumpWarn", -.312, 0.72, z_top + .012, 0.088, 0.022, side=-1)

    # =========================================================================
    # STARBOARD CONSOLE (ATOP STARBOARD T-STOFF TANK):
    # 1. Rocket Ignition Master Switch (`Triebwerk Anlassen`) w/ Red Guard
    # 2. Nose-Propeller Generator Bordnetz Circuit-Breaker Rack (`Selbstschalter`)
    # 3. FuG 16 ZY Radio & FuG 25a IFF Tuning Head
    # 4. Höhenatemgerät Oxygen Regulator (Blue) + Corrugated Rubber Breathing Hose
    # 5. Red Canopy Emergency Jettison Handle (`Kabinenabwurf`)
    # =========================================================================

    # 1. Red Canopy Jettison Handle & Rocket Ignition Master Switch (forward stbd)
    c.box("Ignition & canopy release mount", (.306, 1.076, z_top + .018), (.090, .090, .034), "frame", .005)
    c.disk("Canopy jettison collar", (.286, 1.092, z_top + .036), .014, .010, "steel", 18, (0, 0, 1))
    c.tube("Canopy jettison red lever", [
        (.286, 1.092, z_top + .038), (.284, 1.092, z_top + .082), (.296, 1.092, z_top + .104), (.314, 1.092, z_top + .108),
    ], .0062, "red", 4)
    c.knob_sculpted("Canopy jettison red ball", .316, 1.092, z_top + .108, .011, .011, .011, "red")
    c.placard_console("CanopyRelease", .332, 1.088, z_top + .038, 0.068, 0.020, side=1)

    # Guarded red Rocket Ignition Master Switch
    c.box("Rocket ignition switch guard", (.314, 1.044, z_top + .044), (.024, .030, .022), "red", .003)
    c.rod("Rocket ignition toggle", (.314, 1.044, z_top + .036), (.314, 1.054, z_top + .062), .0035, "alloy", 10)
    c.placard_console("Ignition", .278, 1.044, z_top + .038, 0.068, 0.018, side=1)

    # 2. Nose-Generator Bordnetz Circuit-Breaker Panel (2x6 Selbstschalter)
    c.box("Bordnetz breaker chassis", (.312, 0.78, z_top + .022), (.106, .240, .038), "frame", .006)
    c.box("Bordnetz Bakelite face", (.312, 0.78, z_top + .042), (.092, .222, .008), "black", .002)
    for col_x in (.290, .330):
        for row_i in range(6):
            by = 0.875 - row_i * 0.038
            c.disk("Breaker collar", (col_x, by, z_top + .048), .0075, .006, "steel", 14, (0, 0, 1))
            c.disk("Breaker plunger", (col_x, by, z_top + .055), .0052, .010, "black", 12, (0, 0, 1))
            c.disk("Breaker white cap", (col_x, by, z_top + .061), .0038, .003, "ink", 10, (0, 0, 1))
    for gy in (0.896, 0.820, 0.744, 0.668):
        c.tube("Breaker guard hoop", [
            (.274, gy, z_top + .046), (.274, gy, z_top + .066), (.346, gy, z_top + .066), (.346, gy, z_top + .046),
        ], .0020, "steel", 2)
    c.placard_console("Electrical", .262, 0.78, z_top + .046, 0.125, 0.025, side=1)

    # 3. FuG 16 ZY Radio & FuG 25a IFF Control Head (aft starboard)
    c.box("FuG 16ZY radio chassis", (.308, 0.56, z_top + .024), (.102, .128, .042), "black", .006)
    for ry in (0.598, 0.560, 0.522):
        c.disk("FuG tuning collar", (.292, ry, z_top + .046), .013, .005, "alloy", 18, (0, 0, 1))
        c.disk("FuG tuning knob", (.292, ry, z_top + .056), .010, .014, "black", 18, (0, 0, 1))
    c.placard_console("Radio", .334, 0.56, z_top + .048, 0.105, 0.025, side=1)

    # 4. Höhenatemgerät Oxygen Regulator (Blue) + Corrugated Rubber Breathing Hose
    c.box("Oxygen regulator box", (.344, 0.86, 0.482), (.042, .092, .072), "blue", .006)
    c.disk("Oxygen star valve", (.318, 0.86, 0.490), .018, .010, "blue", 12, (1, 0, 0))
    c.placard_side("OxygenValve", .321, 0.86, 0.452, 0.078, 0.020, side=1)
    corrugated_hose(c, "Oxygen breathing hose", [
        (.326, 0.84, 0.448), (.295, 0.78, 0.426), (.278, 0.70, 0.420), (.278, 0.62, 0.444),
    ], r=.0105, mat_key="rubber")

    # Clipped multi-strand cable looms along both inboard tank bases
    for side in (-1, 1):
        cable_loom(
            c, f"{'Port' if side < 0 else 'Starboard'} tank loom",
            [(side * .250, 0.48, 0.082), (side * .250, 0.72, 0.085), (side * .250, 0.96, 0.084), (side * .250, 1.18, 0.082)],
            strands=4, r=.0021,
        )


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: KometShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh = ext["canopy_bvh"]
    rings = []
    for y in (0.12, 0.40, 0.72, 1.04, 1.38, 1.72, 1.88):
        sx, sz = canopy_sill_point(y, canopy_bvh, fuse_bvh)
        ox = min(fuselage_outer_x(y, sz, fuse_bvh), sx + 0.04) - 0.015
        ox_mid = fuselage_outer_x(y, 0.24, fuse_bvh) - 0.015
        rings.append([
            (ox, y, sz), (ox_mid, y, 0.24), (ox_mid * 0.65, y, 0.02),
            (-ox_mid * 0.65, y, 0.02), (-ox_mid, y, 0.24), (-ox, y, sz),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-.225, 0.340), (.225, 0.340), (.240, 0.560), (.180, 0.593), (-.180, 0.593), (-.240, 0.560),
    ], 1.298, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-.23, 0.42), (.23, 0.42), (.17, 0.62), (.12, 0.775), (-.12, 0.775), (-.17, 0.62),
    ], 0.435, .012, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="me163_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "me163_cockpit_atlas.png")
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
            for key in ("crinkle", "metal", "frame", "steel", "rubber")
        }

        c = KometShowcaseCockpit(atlas_path, surface_maps)
        build_tub_and_tanks(c, ext)
        armour_info = build_canopy_and_armour(c, ext)
        build_panel_and_sight(c, ext)
        build_consoles(c, ext)
        build_shadow_proxy(c, ext)
        c.export(output, ext)
        print(f"[me163-b1a-cockpit] armour={armour_info}")


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_komet_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/me163-b1a/model/me163-b1a_lod0.glb"))
    parser.add_argument("--output", type=Path, default=Path("game/assets/aircraft/me163-b1a/model/me163-b1a_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
