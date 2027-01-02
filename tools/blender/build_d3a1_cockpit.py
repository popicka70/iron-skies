"""Build the showcase Aichi D3A1 Model 11 ("Val") hero 3D cockpit (Spec 0195 / Spec 0016).

Refitted directly to `d3a1_lod0.glb` exterior BVHs (`FuselageFront`, `FuselageCenter`,
`FuselageRear`, `Canopy`, `CanopyHoodGlass`, `RearCanopyGlass`) with zero exterior hull
penetration, zero floating parts, and zero open see-through seams:
- Authentic IJN Interior Green stressed-skin tandem cockpit tub with curved aluminum
  formers, longitudinal stringers, ribbed floor, forward engine firewall, and observer
  partition bulkhead.
- Multi-framed unarmoured tandem greenhouse canopy (`ArmourPane` windscreen bay +
  `HoodPane` sliding pilot hood & rear observer deck glazing) with riveted IJN Interior
  Green structural bows & sill rails conforming tightly to the exterior glazing BVH.
- Centered Type 98 / telescopic optical dive sight (`ReflectorPane` UV-mapped for
  `cockpit_gunsight.gdshader`) dead on the hero pilot eye boreline `(0.000, -0.340, 0.765)`
  with cast black optical housing, lower mounting pedestal onto the anti-glare deck,
  corner ear brackets, and dive-angle reference placard.
- 2048x2048 7x7 Imperial Japanese Navy (IJN) dial & placard atlas calibrated 1:1 to
  `FighterCockpit.cs` `Fit.IjnFighter`: knots ASI (0-350 kt), metric altimeter
  (100 m / km), +-30 m/s variometer, artificial horizon + live SlipBall & turn needle,
  Type 1 magnetic compass & direction gyro, Mitsubishi Kinsei 44 tachometer (0-3000 RPM),
  mmHg boost gauge (-400..+400 mmHg), 0-300 C CHT (driven by NeedleCoolant), 0-120 C oil
  temp, 926 L fuel contents, Type 100 clock, hydraulic dive-brake pressure, and oxygen.
- Fixed-gear layout (no retractable gear indicator lamps or gear lever): features
  dedicated dive-brake selector lever, bomb-trapeze arming switch box, pilot bucket seat
  with canvas cushion & webbing harness, IJN stick with 7.7 mm & bomb-release buttons,
  cast rudder pedals, port Kinsei 44 triple quadrant + trim wheels + flap/dive-brake
  controls, and starboard Type 96 radio / electrical switchboard / oxygen regulator.

100% original geometry & procedural textures (Protected ADR-0015).
"""

from __future__ import annotations

import argparse
import math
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
        corrugated_hose,
        knurled_handwheel,
    )
    from build_la7_cockpit import (  # noqa: E402
        _clamp_inside_hull,
        canopy_sill_point,
        extract_exterior_geometry,
        fuselage_outer_x,
        sample_canopy_ring,
        snap_to_bvh,
    )
    from build_me262_cockpit import (  # noqa: E402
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
# 2048x2048 IJN Aichi D3A1 Model 11 ("Val", Kinsei 44) Dial & Placard Atlas (7x7)
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "d3a1"
ART_PX = 512

D3A1_BEZEL_CODE: dict[str, str] = {
    "Rpm": "yellow",
    "Boost": "yellow",
    "Coolant": "green",
    "OilTemp": "oxide",
    "Fuel": "red",
    "HydroPressure": "steel",
    "Oxygen": "blue",
}

# Calibrated 1:1 with FighterCockpit.cs Fit.IjnFighter
D3A1_DIALS: dict[str, tuple] = {
    "Airspeed": (
        "SPEED", "KNOTS",
        (0, 50, 100, 150, 200, 250, 300, 350),
        (-144, -102.9, -61.7, -20.6, 20.6, 61.7, 102.9, 144),
        5,
    ),
    "Horizon": ("", "", (), (), 1),
    "Climb": (
        "CLIMB", "m/s",
        (30, 20, 10, 5, 0, 5, 10, 20, 30),
        (-139, -107, -71, -43, 0, 43, 71, 107, 139),
        2,
    ),
    "Altitude": ("ALTITUDE", "100 m", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "km", tuple(range(10)), tuple(range(0, 360, 36)), 2),
    "Direction": ("GYRO", "HDG", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "E", 12, 15, "S", 21, 24, "W", 30, 33), tuple(range(0, 360, 30)), 3),
    "Rpm": ("TACH", "RPM x100", (0, 5, 10, 15, 20, 25, 30), (-135, -90, -45, 0, 45, 90, 135), 5),
    "Boost": (
        "BOOST", "mmHg x10",
        (-40, -20, 0, "+10", "+20", "+30", "+40"),
        (-135.0, -67.5, 0.0, 33.75, 67.5, 101.25, 135.0),
        2,
    ),
    "Coolant": ("CYL HEAD", "deg C", (0, 50, 100, 150, 200, 250, 300), (-135, -90, -45, 0, 45, 90, 135), 5),
    "OilTemp": ("OIL TEMP", "deg C", (0, 20, 40, 60, 80, 100, 120), (-135, -90, -45, 0, 45, 90, 135), 2),
    "Fuel": ("FUEL", "LITERS", (0, 230, 460, 690, 926), (-135, -67.5, 0, 67.5, 135), 4),
    "Clock": ("TYPE 100", "CLOCK", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "HydroPressure": ("HYD", "kg/cm2", (0, 20, 40, 60, 80), (-135, -67.5, 0, 67.5, 135), 2),
    "Oxygen": ("OXYGEN", "kg/cm2", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "TurnBank": ("TURN", "TYPE 1", ("L", "", "0", "", "R"), (-52, -26, 0, 26, 52), 2),
}

D3A1_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(100, 144, (206, 46, 36))],
    "Rpm": [(45, 90, (64, 158, 74)), (90, 114, (214, 168, 48)), (114, 135, (206, 46, 36))],
    "Boost": [(-25, 48, (64, 158, 74)), (48, 72, (214, 168, 48)), (72, 135, (206, 46, 36))],
    "Coolant": [(0, 65, (64, 158, 74)), (65, 80, (214, 168, 48)), (80, 135, (206, 46, 36))],
    "OilTemp": [(-22, 56, (64, 158, 74)), (56, 79, (214, 168, 48)), (79, 135, (206, 46, 36))],
    "Fuel": [(-135, -98, (206, 46, 36))],
    "Oxygen": [(-135, -80, (206, 46, 36)), (-45, 135, (56, 138, 188))],
}

IJN_CODES: dict[str, str] = {
    "Airspeed": "TYPE 1",
    "Altitude": "TYPE 97",
    "Climb": "TYPE 99",
    "Rpm": "KINSEI 44",
    "Boost": "mmHg",
    "Coolant": "CHT",
    "OilTemp": "OIL",
    "Fuel": "926 L",
    "HydroPressure": "BRAKE",
    "Oxygen": "O2",
}

D3A1_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Type": ("D3A1 MODEL 11 · KINSEI 44", "Vne 297 kt · MAX 2500 RPM · +7.5G", 4.4, "dark"),
    "ThrottleQuad": ("THROTTLE · PROP · MIXTURE", "KINSEI 44 · CONST SPEED · AUTO", 4.4, "dark"),
    "Trim": ("ELEVATOR / RUDDER TRIM", "NOSE DOWN · NEUTRAL · NOSE UP", 3.8, "dark"),
    "Flap": ("FLAP / DIVE BRAKE HYD", "FLAPS 55 · BRAKES OUT 240 kt", 3.8, "dark"),
    "BombArm": ("BOMB TRAPEZE ARM", "250 kg CENTER · 2x 60 kg WING", 3.6, "red"),
    "Weapons": ("2x 7.7 mm TYPE 97 · DIVE RELEASE", "SYNC MG SAFE/ARM · SALVO", 4.2, "red"),
    "Radio": ("TYPE 96 MK 1 RADIO", "PILOT INTERCOM · OBSERVER", 4.0, "dark"),
    "Electrical": ("ELECTRICAL SWITCHBOARD", "MAGNETO · NAV · PITOT · BATT", 4.4, "dark"),
    "OxygenValve": ("OXYGEN REGULATOR", "OPEN · SUPPLY · CLOSED", 3.8, "blue"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(D3A1_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(D3A1_PLACARDS, len(ATLAS_SLOTS))})
assert len(ATLAS_SLOTS) <= ATLAS_COLS * ATLAS_COLS

NOTO_FONT = Path(__file__).resolve().parents[2] / "game/assets/fonts/NotoSans-Regular.ttf"


def _load_pil_font(size: int):
    from PIL import ImageFont
    if NOTO_FONT.exists():
        return ImageFont.truetype(str(NOTO_FONT), size)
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
            shade = (1.0 - 0.45 * min(1.0, (r - 0.74) / 0.26) ** 2) if r > 0.74 else (1.0 + 0.05 * (1.0 - r / 0.74))
            r0, g0, b0 = px[x, y]
            px[x, y] = (
                max(0, min(255, int(r0 * shade))),
                max(0, min(255, int(g0 * shade))),
                max(0, min(255, int(b0 * shade))),
            )


def generate_d3a1_atlas(path: str) -> None:
    """Paint crisp 2048x2048 7x7 IJN D3A1 Model 11 dial & placard atlas."""
    from PIL import Image, ImageDraw
    from cockpit_card_audit import placard_band

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (18, 21, 20))
    fonts = {s: _load_pil_font(s) for s in (16, 18, 20, 22, 24, 26, 28, 30, 34, 38)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for name, spec in D3A1_DIALS.items():
        title, unit, marks, angles, minor = spec
        tile = Image.new("RGB", (ART_PX, ART_PX), (20, 22, 22))
        dr = ImageDraw.Draw(tile)
        dr.ellipse((14, 14, ART_PX - 14, ART_PX - 14), fill=(22, 24, 24), outline=(58, 62, 60), width=4)

        for a0, a1, col in D3A1_ARCS.get(name, []):
            pts = [dial_pt(a0 + (a1 - a0) * k / 24.0, 212) for k in range(25)]
            dr.line(pts, fill=col, width=10, joint="curve")

        if marks and angles:
            for i in range(len(angles)):
                a = angles[i]
                p0, p1 = dial_pt(a, 182), dial_pt(a, 224)
                dr.line([p0, p1], fill=(236, 232, 212), width=6)
                lbl = str(marks[i])
                lx, ly = dial_pt(a, 144)
                fnt = fonts[28 if len(lbl) <= 2 else (24 if len(lbl) == 3 else 20)]
                bb = dr.textbbox((0, 0), lbl, font=fnt)
                dr.text((lx - 0.5 * (bb[2] - bb[0]), ly - 0.5 * (bb[3] - bb[1])), lbl, fill=(236, 232, 212), font=fnt)
                if i + 1 < len(angles) and minor > 1:
                    for m in range(1, minor):
                        am = a + (angles[i + 1] - a) * m / minor
                        dr.line([dial_pt(am, 198), dial_pt(am, 222)], fill=(198, 194, 178), width=3)

        if name == "Horizon":
            dr.rectangle((0, 0, ART_PX, int(c)), fill=(58, 102, 142))
            dr.rectangle((0, int(c), ART_PX, ART_PX), fill=(52, 40, 30))
            dr.line([(36, c), (ART_PX - 36, c)], fill=(238, 234, 214), width=5)
            for dy in (-64, -32, 32, 64):
                dr.line([(c - 44, c + dy), (c + 44, c + dy)], fill=(212, 208, 188), width=3)

        if title:
            bb = dr.textbbox((0, 0), title, font=fonts[24])
            dr.text((c - 0.5 * (bb[2] - bb[0]), c - 78), title, fill=(224, 220, 200), font=fonts[24])
        if unit:
            bb = dr.textbbox((0, 0), unit, font=fonts[20])
            dr.text((c - 0.5 * (bb[2] - bb[0]), c + 46), unit, fill=(184, 180, 162), font=fonts[20])
        code = IJN_CODES.get(name, "")
        if code:
            bb = dr.textbbox((0, 0), code, font=fonts[16])
            dr.text((c - 0.5 * (bb[2] - bb[0]), c + 82), code, fill=(144, 146, 134), font=fonts[16])

        dr.ellipse((c - 16, c - 16, c + 16, c + 16), fill=(36, 38, 38), outline=(88, 92, 86), width=3)
        _draw_radial_bezel_shadow(tile, c)
        paste_tile(ATLAS_SLOTS[name], tile)

    for key, (line1, line2, aspect, style) in D3A1_PLACARDS.items():
        bg = (24, 26, 24) if style == "dark" else ((122, 26, 24) if style == "red" else (28, 62, 108))
        tile = Image.new("RGB", (ART_PX, ART_PX), bg)
        dr = ImageDraw.Draw(tile)
        _, v0, _, v1 = placard_band(aspect)
        y0, y1 = int(round(v0 * ART_PX)), int(round(v1 * ART_PX))
        dr.rectangle((10, y0 + 6, ART_PX - 10, y1 - 6), fill=bg, outline=(194, 190, 174), width=4)
        bh = y1 - y0
        f1 = fonts[28 if bh >= 110 else 22]
        f2 = fonts[20 if bh >= 110 else 16]
        bb1 = dr.textbbox((0, 0), line1, font=f1)
        bb2 = dr.textbbox((0, 0), line2, font=f2)
        dr.text((c - 0.5 * (bb1[2] - bb1[0]), y0 + bh * 0.22 - 0.5 * (bb1[3] - bb1[1])), line1, fill=(238, 234, 218), font=f1)
        dr.text((c - 0.5 * (bb2[2] - bb2[0]), y0 + bh * 0.68 - 0.5 * (bb2[3] - bb2[1])), line2, fill=(196, 194, 180), font=f2)
        paste_tile(ATLAS_SLOTS[key], tile)

    atlas.save(path)


def generate_d3a1_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize 512x512 seamless IJN Interior Green & black crinkle PBR maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(1941208)
    n = 512

    def _tile_noise(scale: int) -> np.ndarray:
        grid = rng.normal(0.0, 1.0, (scale, scale))
        im = Image.fromarray(((grid + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        return np.asarray(im.resize((n, n), Image.Resampling.BICUBIC), dtype=np.float32) / 255.0 - 0.5

    def _height_to_normal(h: np.ndarray, strength: float) -> np.ndarray:
        dx = np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)
        dy = np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)
        nx, ny = -dx * strength, dy * strength
        nz = np.sqrt(np.maximum(0.05, 1.0 - np.clip(nx * nx + ny * ny, 0.0, 0.95)))
        return np.clip((np.stack([nx, ny, nz], axis=2) * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)

    yy, _ = np.mgrid[0:n, 0:n]
    grain = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (12, 128)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5

    cr_h = 0.55 * _tile_noise(160) + 0.35 * _tile_noise(96) + 0.15 * _tile_noise(32)
    cr_alb = np.stack([np.clip(24 + cr_h * 14, 12, 42), np.clip(26 + cr_h * 14, 14, 44), np.clip(26 + cr_h * 14, 14, 44)], axis=2).astype(np.uint8)
    cr_orm = np.stack([np.full((n, n), 255), np.clip(196 + cr_h * 24, 156, 238), np.full((n, n), 14)], axis=2).astype(np.uint8)

    mt_h = 0.24 * _tile_noise(128) + 0.38 * _tile_noise(32) + 0.20 * _tile_noise(12) + 0.16 * grain
    mt_alb = np.stack([np.clip(82 + mt_h * 22, 56, 112), np.clip(110 + mt_h * 24, 80, 142), np.clip(74 + mt_h * 18, 50, 102)], axis=2).astype(np.uint8)
    mt_orm = np.stack([np.full((n, n), 255), np.clip(144 + mt_h * 26, 108, 192), np.full((n, n), 34)], axis=2).astype(np.uint8)

    fr_h = 0.22 * _tile_noise(96) + 0.38 * _tile_noise(24)
    fr_alb = np.stack([np.clip(70 + fr_h * 18, 46, 96), np.clip(96 + fr_h * 20, 68, 126), np.clip(64 + fr_h * 16, 42, 90)], axis=2).astype(np.uint8)
    fr_orm = np.stack([np.full((n, n), 255), np.clip(122 + fr_h * 24, 88, 166), np.full((n, n), 48)], axis=2).astype(np.uint8)

    st_h = 0.55 * grain + 0.35 * _tile_noise(128) + 0.10 * _tile_noise(24)
    st_alb = np.stack([np.clip(134 + st_h * 34, 82, 180), np.clip(138 + st_h * 34, 86, 184), np.clip(134 + st_h * 34, 82, 180)], axis=2).astype(np.uint8)
    st_orm = np.stack([np.full((n, n), 255), np.clip(92 + st_h * 34, 56, 148), np.full((n, n), 212)], axis=2).astype(np.uint8)

    rb_h = 0.35 * np.sin(yy * (math.tau * 24.0 / n)).astype(np.float32) + 0.45 * _tile_noise(128)
    rb_alb = np.stack([np.clip(28 + rb_h * 12, 16, 46), np.clip(30 + rb_h * 12, 18, 48), np.clip(29 + rb_h * 12, 18, 48)], axis=2).astype(np.uint8)
    rb_orm = np.stack([np.full((n, n), 255), np.clip(212 + rb_h * 20, 180, 244), np.full((n, n), 4)], axis=2).astype(np.uint8)

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", cr_alb, _height_to_normal(cr_h, 3.0), cr_orm),
        ("metal", mt_alb, _height_to_normal(mt_h, 1.25), mt_orm),
        ("frame", fr_alb, _height_to_normal(fr_h, 1.10), fr_orm),
        ("steel", st_alb, _height_to_normal(st_h, 1.8), st_orm),
        ("rubber", rb_alb, _height_to_normal(rb_h, 2.4), rb_orm),
    ):
        pa, pn, po = str(tmp_dir / f"{key}_alb.png"), str(tmp_dir / f"{key}_nrm.png"), str(tmp_dir / f"{key}_orm.png")
        Image.fromarray(alb, "RGB").save(pa)
        Image.fromarray(nrm, "RGB").save(pn)
        Image.fromarray(orm, "RGB").save(po)
        out[key] = (pa, pn, po)
    return out


# ---------------------------------------------------------------------------
# D3A1 Showcase Cockpit Context
# ---------------------------------------------------------------------------

if not _GEN_MAPS_MODE:
    class D3a1ShowcaseCockpit:
        def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
            reset_scene()
            self.group = new_collection("HeroCockpit")
            self.live: list[bpy.types.Object] = []
            self.covers: list[bpy.types.Object] = []
            self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], str | None]] = []
            self.atlas_objects: set[bpy.types.Object] = set()
            self.cards = CardRegistry()
            self.slots = ATLAS_SLOTS

            cr_a, cr_n, cr_o = surface_maps["crinkle"]
            mt_a, mt_n, mt_o = surface_maps["metal"]
            fr_a, fr_n, fr_o = surface_maps["frame"]
            st_a, st_n, st_o = surface_maps["steel"]
            rb_a, rb_n, rb_o = surface_maps["rubber"]

            self.mat = {
                "panel": image_material("D3a1PanelCrackle", cr_a, cr_n, uv_scale=4.2, orm_path=cr_o),
                "blind": image_material("D3a1BlindCrackle", cr_a, cr_n, uv_scale=4.8, orm_path=cr_o),
                "paint": image_material("D3a1InteriorGreenTub", mt_a, mt_n, uv_scale=2.4, orm_path=mt_o),
                "frame": image_material("D3a1InteriorGreenFrame", fr_a, fr_n, uv_scale=3.0, orm_path=fr_o),
                "flange": material("D3a1GreenFrameFlange", (.070, .110, .066), .40, .24),
                "steel": image_material("D3a1Steel", st_a, st_n, uv_scale=4.0, orm_path=st_o),
                "rubber": image_material("D3a1Rubber", rb_a, rb_n, uv_scale=6.0, orm_path=rb_o),
                "black": material("D3a1Bakelite", (.018, .019, .019), .36, .02),
                "black_leather": material("D3a1BlackLeather", (.028, .024, .022), .66, .02),
                "olive_cushion": material("D3a1OliveCushion", (.16, .15, .09), .86, .0),
                "alloy": material("D3a1Alloy", (.44, .46, .44), .28, .86),
                "zinc": material("D3a1Fasteners", (.26, .28, .26), .42, .68),
                "brass": material("D3a1Brass", (.38, .24, .075), .36, .82),
                "oxide": material("D3a1BrownPrimer", (.155, .065, .042), .54, .22),
                "green": material("D3a1GreenCode", (.052, .165, .062), .44, .10),
                "red": material("D3a1Red", (.48, .032, .020), .40, .05),
                "yellow": material("D3a1Yellow", (.74, .48, .028), .44, .02),
                "blue": material("D3a1OxygenBlue", (.042, .105, .165), .44, .16),
                "webbing": material("D3a1Webbing", (.32, .29, .20), .88, .0, double_sided=True),
                "ink": material("D3a1Needle", (.86, .88, .76), .48, .04),
                "sight_glass": material("D3a1InclinometerGlass", (.58, .72, .68), .10, .0, alpha=.45, double_sided=True),
                "glass": material("CockpitGlass", (.58, .72, .68), .16, alpha=.10, double_sided=True),
                "dial": image_material("D3a1DialAtlas", atlas_path, roughness=.66, metallic=.04),
            }
            for key, mat in self.mat.items():
                if key not in {"glass", "sight_glass", "dial"}:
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
                kind = "needle" if name.startswith("Needle") else ("rotor" if name in {"DirectionCard", "CompassCard"} else "card")
            self.cards.add(obj, facing, kind)
            return obj

        def placard_uv_map(self, slot_key: str):
            spec = D3A1_PLACARDS.get(slot_key)
            return ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)) if spec is None else placard_uv_corners(spec[2])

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
            self.plate(f"{name} backing", xz, y + 0.0006, depth, back_mat_key, edge=edge)
            n = len(xz)
            obj = create_card(self.group, name, [(x, y, z) for x, z in xz], [tuple(range(n))], self.mat[front_mat_key])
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

        def swept_section(self, name: str, points, profile_2d, inward_fn, mat_key: str,
                          split_deg: float = 28.0, flange_mat: str | None = None, flange_edges=()):
            pts = [Vector(p) for p in points]
            n_pts, n_prof = len(pts), len(profile_2d)
            verts = []
            prev_v = None
            for i, p in enumerate(pts):
                t = (pts[1] - pts[0]).normalized() if i == 0 else ((pts[-1] - pts[-2]).normalized() if i == n_pts - 1 else (pts[i + 1] - pts[i - 1]).normalized())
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

        def screw(self, p, r: float = .0030, axis=(0, -1, 0), mat_key: str = "zinc"):
            self.disk("Screw head", p, r, .0022, mat_key, 10, axis)

        def rivet(self, name: str, p, normal, radius: float = .0020, mat_key: str = "zinc"):
            self.disk(name, p, radius, .0016, mat_key, 8, normal)

        def skin(self, name: str, rings, mat_key: str, thickness: float = 0.0, smooth: bool = True):
            n = len(rings[0])
            obj = self.mesh(
                name,
                [v for ring in rings for v in ring],
                [(i * n + j, i * n + j + 1, (i + 1) * n + j + 1, (i + 1) * n + j)
                 for i in range(len(rings) - 1) for j in range(n - 1)],
                mat_key, smooth,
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

        def placard_front(self, key: str, x: float, y: float, z: float, w: float, h: float):
            self.box(f"{key} backing", (x, y + .0022, z), (w + .004, .0035, h + .004), "steel", .0008)
            hw, hh = w * 0.5, h * 0.5
            pts = [(x - hw, y, z - hh), (x + hw, y, z - hh), (x + hw, y, z + hh), (x - hw, y, z + hh)]
            return self.badge(key, pts)

        def placard_side(self, key: str, x: float, y: float, z: float, len_y: float, h_z: float, side: int):
            self.box(f"{key} backing", (x + side * .0022, y, z), (.0035, len_y + .004, h_z + .004), "steel", .0008)
            hy, hz = len_y * 0.5, h_z * 0.5
            pts = (
                [(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
                if side < 0 else
                [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)]
            )
            return self.badge(key, pts)

        def pane(self, name: str, corners):
            obj = self.card(name, corners, [(0, 1, 2, 3)], "glass", facing="any", kind="pane")
            uv = obj.data.uv_layers.new().data
            for i, pt in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
                uv[i].uv = pt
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
            n_u, n_v = 18, 8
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
                             D3A1_BEZEL_CODE.get(name), flange_frac=2.04)

        def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
            mesh = obj.data
            uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
            uv_data = uv_layer.data
            dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "D3a1DialAtlas"), -1)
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
            dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == "D3a1DialAtlas"), -1)
            col_attr = data.color_attributes.get("Color") or data.color_attributes.new(name="Color", type="BYTE_COLOR", domain="CORNER")
            uv2_data = uv2.data
            rgba = [1.0] * (len(data.loops) * 4)
            for poly in data.polygons:
                is_dial = poly.material_index == dial_idx
                for li in poly.loop_indices:
                    ao = 1.0 if is_dial else max(0.45, min(1.0, uv2_data[li].uv[0] * 1.06))
                    base = li * 4
                    rgba[base:base + 4] = [ao, ao, ao, 1.0]
            col_attr.data.foreach_set("color", rgba)

        def export(self, output: Path) -> None:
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

            triangles = sum(len(o.data.loop_triangles) for o in self.group.objects if o.type == "MESH" and (o.data.calc_loop_triangles() or True))
            print(f"[d3a1-cockpit] geometry: {triangles:,} triangles before export")
            output.parent.mkdir(parents=True, exist_ok=True)
            export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Tub, Structural Formers, Glare Deck, Seat, Stick & Pedals
# ---------------------------------------------------------------------------

def build_tub_and_controls(c: "D3a1ShowcaseCockpit", ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh = ext["canopy_bvh"]
    hull_bvh = ext["hull_bvh"]

    # Tandem cockpit spans y in [-2.020, +0.495] strictly inside FuselageCenter [-2.140, +0.560]
    y_aft, y_fwd = -2.020, 0.495
    ys = [y_aft + i * (y_fwd - y_aft) / 36 for i in range(37)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        sx_sill, sz_sill = canopy_sill_point(y, canopy_bvh, fuse_bvh)
        z_levels = [-0.14, -0.02, 0.10, 0.22, 0.34, min(0.41, sz_sill - 0.025), sz_sill - 0.004]
        inset = 0.018 if (y < -1.90 or y > 0.42) else 0.014
        pts = [_clamp_inside_hull(0.0, y, -0.150, hull_bvh, margin=0.024)]
        for zi, z in enumerate(z_levels):
            ox = fuselage_outer_x(y, z, fuse_bvh)
            if zi == len(z_levels) - 1:
                x = max(0.06, min(ox - inset, sx_sill - 0.004))
            elif zi == len(z_levels) - 2:
                x = max(0.06, min(ox - inset, sx_sill + 0.012))
            else:
                x = max(0.06, min(ox - inset, sx_sill + 0.028))
            pts.append(_clamp_inside_hull(x, y, z, hull_bvh, margin=0.007 if zi == len(z_levels) - 1 else inset))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)
    c.skin("Aichi D3A1 interior green cabin shell", rings, "paint", thickness=0.005, smooth=True)

    # Forward firewall bulkhead (y = +0.480..0.496, anchored cleanly into cabin shell and floor, tucked below glare deck)
    fw_pts = [(p[0], min(p[2], 0.572)) for p in rings[-2]]
    c.plate("Forward engine firewall", fw_pts, 0.480, .016, "frame", .002)

    # Rear greenhouse closure bulkhead sealing aft end at y = -2.015
    sx_aft, sz_aft = canopy_sill_point(-2.015, canopy_bvh, fuse_bvh)
    arch_top = [
        _clamp_inside_hull(
            sx_aft * 0.98 * math.cos(a), -2.015,
            sz_aft - 0.01 + (0.620 - (sz_aft - 0.01)) * (math.sin(a) ** 0.85),
            hull_bvh, margin=0.006,
        )
        for a in (math.pi * k / 16.0 for k in range(17))
    ]
    c.plate(
        "Rear canopy closure bulkhead",
        [(p[0], p[2]) for p in arch_top] + [(-sx_aft * 0.95, 0.22), (0.0, 0.18), (sx_aft * 0.95, 0.22)],
        -2.015, .012, "paint", .002,
    )

    # Pilot/observer partition bulkhead at y = -0.820
    part_idx = min(range(len(ys)), key=lambda i: abs(ys[i] - (-0.820)))
    c.plate("Observer partition bulkhead", [(p[0] * 0.95, min(p[2] - 0.004, 0.460)) for p in rings[part_idx]], -0.820, .012, "frame", .002)

    # Forward anti-glare cowl deck sealing top of instrument panel (y=+0.302) to windscreen foot (y=+0.495)
    cowl_ys = [0.302, 0.340, 0.380, 0.420, 0.458, 0.495]
    cowl_rings = []
    n_cx = 25
    for cy in cowl_ys:
        sx, sz = canopy_sill_point(cy, canopy_bvh, fuse_bvh)
        sx_deck = max(0.18, sx - 0.006)
        t = (cy - 0.302) / (0.495 - 0.302)
        zc = 0.598 * (1.0 - t) + 0.580 * t
        z_sh = 0.554 * (1.0 - t) + (sz + 0.025) * t
        z_sill = sz - 0.010
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            x = u * sx_deck
            ax = abs(x)
            if ax <= 0.172:
                z_prof = zc - 0.006 * ((ax / 0.172) ** 2)
            elif ax <= 0.236:
                s = (ax - 0.172) / (0.236 - 0.172)
                z_prof = (zc - 0.006) * (1.0 - s) + z_sh * s
            elif ax <= 0.256:
                s = (ax - 0.236) / (0.256 - 0.236)
                z_prof = z_sh * (1.0 - s) + z_sill * s
            else:
                edge_t = min(1.0, (ax - 0.256) / max(0.02, sx_deck - 0.256))
                z_prof = z_sill - 0.018 * edge_t
            h_top, _, _, _ = fuse_bvh.ray_cast(Vector((x, cy, 1.5)), Vector((0.0, 0.0, -1.0)), 2.0)
            if h_top is not None and h_top.z > 0.45:
                z_prof = min(z_prof, h_top.z - 0.004)
            row.append(_clamp_inside_hull(x, cy, z_prof, hull_bvh, margin=0.006))
        cowl_rings.append(row)
    c.skin("Forward cowl glare deck", cowl_rings, "black", thickness=0.006, smooth=True)

    # Rear observer compartment shelf (y = -2.010..-0.818, cleanly anchored to partition bulkhead & cabin shell)
    aft_deck_rings = []
    for ay, z_boost in ((-2.012, 0.025), (-1.650, 0.012), (-1.250, 0.005), (-0.818, 0.000)):
        sx, sz = canopy_sill_point(ay, canopy_bvh, fuse_bvh)
        sx = max(0.08, sx - 0.003)
        z_s = sz - 0.006
        aft_deck_rings.append([
            _clamp_inside_hull(-sx, ay, z_s, hull_bvh, margin=0.006),
            _clamp_inside_hull(-sx * 0.55, ay, z_s + 0.010 + z_boost * 0.7, hull_bvh, margin=0.006),
            _clamp_inside_hull(0.0, ay, z_s + 0.014 + z_boost, hull_bvh, margin=0.006),
            _clamp_inside_hull(sx * 0.55, ay, z_s + 0.010 + z_boost * 0.7, hull_bvh, margin=0.006),
            _clamp_inside_hull(sx, ay, z_s, hull_bvh, margin=0.006),
        ])
    c.skin("Aft observer radio deck", aft_deck_rings, "paint", thickness=0.008, smooth=True)

    # Observer Type 96 radio unit & stowed rear gun ring silhouette behind pilot seat (visible looking aft)
    c.box("Observer radio cabinet", (0.0, -1.04, 0.455), (.24, .16, .14), "black", .004)
    c.box("Observer radio mount plinth", (0.0, -1.04, 0.415), (.22, .14, .06), "frame", .003)
    c.disk("Observer D/F loop housing", (0.0, -1.42, 0.62), 0.115, 0.016, "black", 22, (0, 1, 0))
    c.disk("Observer D/F loop core", (0.0, -1.42, 0.62), 0.095, 0.020, "paint", 22, (0, 1, 0))

    # Structural formers & longitudinal stringers hugging the curved cabin shell
    frame_ys = (-0.80, -0.52, -0.22, +0.08, +0.34)
    for side in (-1, 1):
        sname = "Port" if side < 0 else "Starboard"
        u_nodes, m_nodes, l_nodes = [], [], []
        for ty in frame_ys:
            sb = tub_half_ring(ty)
            l_nodes.append((side * max(0.18, abs(sb[2][0]) - 0.014), ty, sb[2][2] + 0.010))
            m_nodes.append((side * max(0.20, abs(sb[4][0]) - 0.012), ty, sb[4][2]))
            u_nodes.append((side * max(0.20, abs(sb[6][0]) - 0.010), ty, sb[6][2]))
        c.tube(f"{sname} upper longeron", u_nodes, .010, "frame", 3)
        c.tube(f"{sname} mid stringer", m_nodes, .0075, "frame", 3)
        c.tube(f"{sname} lower longeron", l_nodes, .010, "frame", 3)
        for idx in range(len(frame_ys)):
            c.rod(f"{sname} cabin former", l_nodes[idx], u_nodes[idx], .0095, "frame", 12)

    # Ribbed aluminum cockpit floor pan (z = -0.068)
    floor_rings = []
    for y in [yy for yy in ys if -0.82 <= yy <= 0.48]:
        w = min(0.32, max(0.22, fuselage_outer_x(y, -0.068, fuse_bvh) - 0.036))
        floor_rings.append([(-w, y, -0.068), (0.0, y, -0.071), (w, y, -0.068)])
    c.skin("Cockpit floor pan", floor_rings, "paint", thickness=0.008, smooth=False)
    for sx in (-.16, -.08, .08, .16):
        c.rod("Floor stiffening rib", (sx, -0.78, -0.065), (sx, 0.42, -0.065), .0045, "frame", 8)
    c.box("Control torque tunnel", (0.0, -0.10, -0.058), (.068, 0.96, .026), "frame", .004)

    # Pilot aluminum bucket seat + canvas cushion + headrest + webbing harness
    c.box("Pilot seat base frame", (0.0, -0.46, -0.008), (.37, .33, .042), "frame", .006)
    for sx in (-.155, .155):
        c.rod("Seat rear leg", (sx, -0.58, -0.067), (sx, -0.54, 0.012), .009, "steel", 10)
        c.rod("Seat front leg", (sx, -0.34, -0.067), (sx, -0.36, 0.012), .009, "steel", 10)
    c.box("Pilot seat cushion", (0.0, -0.45, 0.029), (.34, .30, .038), "olive_cushion", .012, smooth=True)
    for sx in (-.178, .178):
        c.box("Seat side cheek", (sx, -0.47, 0.072), (.018, .28, .125), "frame", .004)
    c.box("Seat aluminum backrest", (0.0, -0.61, 0.292), (.35, .016, .48), "frame", .004, (math.radians(-11), 0, 0))
    c.box("Seat backrest pad", (0.0, -0.595, 0.287), (.28, .024, .40), "olive_cushion", .008, (math.radians(-11), 0, 0), smooth=True)
    c.plate("Seat headrest pylon", [(-.12, 0.42), (.12, 0.42), (.085, 0.71), (-.085, 0.71)], -0.645, .014, "frame", .003)
    for sx in (-.08, .08):
        c.rod("Headrest aft brace", (sx, -0.645, 0.56), (sx, -0.815, 0.44), .009, "frame", 10)
    c.box("Leather headrest bolster", (0.0, -0.615, 0.665), (.16, .046, .082), "black_leather", .018, smooth=True)
    for side in (-1, 1):
        c.strip(f"Harness shoulder strap {'R' if side > 0 else 'L'}",
                (side * 0.085, -0.565, 0.512), (side * 0.115, -0.46, 0.055), .038, .005, "webbing")

    # Animated IJN ControlColumn (curved tubular stick + Type 97 MG & dive-bomb release triggers)
    stick_piv = (0.0, -0.08, -0.058)
    c.box("Control column floor boot", (0.0, -0.08, -0.055), (.072, .072, .034), "rubber", .008)
    s_parts = [
        c.rod("IJN control column lower", (0.0, -0.08, -0.053), (0.0, -0.11, 0.155), .015, "frame", 14),
        c.rod("IJN control column upper", (0.0, -0.11, 0.155), (0.0, -0.17, 0.335), .014, "frame", 14),
        c.rod("IJN stick grip body", (0.0, -0.17, 0.315), (0.0, -0.185, 0.420), .018, "black", 16),
        c.box("Bomb release thumb button", (0.0, -0.195, 0.423), (.022, .018, .016), "red", .003),
        c.box("IJN MG trigger lever", (0.0, -0.162, 0.378), (.010, .024, .036), "steel", .002),
    ]
    c.animated_specs.append(("ControlColumn", s_parts, stick_piv, None))

    # Animated RudderPedalLeft / RudderPedalRight
    for side, pname in ((-1, "RudderPedalLeft"), (1, "RudderPedalRight")):
        px = side * 0.165
        p_parts = [
            c.rod(f"Rudder pedal hanger {pname}", (px, 0.38, 0.24), (px, 0.36, 0.055), .009, "steel", 10),
            c.box(f"IJN cast rudder pedal {pname}", (px, 0.355, 0.070), (.082, .016, .145), "alloy", .003),
            c.box(f"Rudder toe strap {pname}", (px, 0.338, 0.110), (.088, .024, .026), "black_leather", .003),
        ]
        c.animated_specs.append((pname, p_parts, (px, 0.37, 0.24), None))

    # Port Sidewall: Mitsubishi Kinsei 44 Triple Quadrant + Trim Wheels + Flap & Dive-Brake Hydraulic Valves
    px_wall = -0.275
    c.box("Kinsei 44 quadrant housing", (px_wall, -0.08, 0.232), (.052, .22, .095), "frame", .004)
    c.placard_side("ThrottleQuad", px_wall + 0.028, -0.08, 0.292, 0.135, 0.032, -1)
    for nm, x_off, z_tip, mat_k in (
        ("ThrottleLever", +0.020, 0.362, "black"),
        ("PropLever", +0.002, 0.348, "yellow"),
        ("MixtureLever", -0.016, 0.335, "red"),
    ):
        piv = (px_wall + x_off, -0.08, 0.242)
        l_parts = [
            c.rod(f"{nm} arm", piv, (px_wall + x_off + 0.012, -0.06, z_tip), .0055, "steel", 10),
            c.knob_sculpted(f"{nm} knob", px_wall + x_off + 0.014, -0.058, z_tip + 0.008, .015, .016, .013, mat_k),
        ]
        c.animated_specs.append((nm, l_parts, piv, None))

    # Elevator & Rudder Trim Wheels
    c.box("Trim mount bracket", (px_wall - 0.012, -0.28, 0.172), (.040, .14, .10), "frame", .003)
    c.placard_side("Trim", px_wall + 0.012, -0.28, 0.252, 0.115, 0.030, -1)
    et_piv = (px_wall + 0.020, -0.27, 0.172)
    before = set(c.group.objects)
    knurled_handwheel(c, "Elevator trim wheel", et_piv, (1, 0, 0), 0.068, 0.008, "black")
    et_parts = [o for o in c.group.objects if o not in before]
    c.animated_specs.append(("ElevatorTrimWheel", et_parts, et_piv, None))
    rt_piv = (px_wall + 0.020, -0.36, 0.102)
    before = set(c.group.objects)
    knurled_handwheel(c, "Rudder trim wheel", rt_piv, (1, 0, 0), 0.048, 0.007, "black")
    rt_parts = [o for o in c.group.objects if o not in before]
    c.animated_specs.append(("RudderTrimWheel", rt_parts, rt_piv, None))

    # Port forward hydraulic FlapLever + Dive-Brake Selector Lever (no GearLever — fixed spatted gear!)
    c.box("Hydraulic flap & dive-brake block", (px_wall + 0.005, 0.12, 0.232), (.046, .15, .095), "frame", .004)
    c.placard_side("Flap", px_wall + 0.030, 0.12, 0.302, 0.110, 0.028, -1)
    fl_piv = (px_wall + 0.022, 0.15, 0.242)
    fl_parts = [
        c.rod("Flap lever stem", fl_piv, (px_wall + 0.042, 0.15, 0.312), .005, "steel", 10),
        c.knob_sculpted("Flap lever knob", px_wall + 0.044, 0.15, 0.320, .012, .012, .012, "yellow"),
    ]
    c.animated_specs.append(("FlapLever", fl_parts, fl_piv, None))
    # Static dive-brake selector lever next to flap valve (fixed gear aircraft!)
    c.rod("Dive brake lever stem", (px_wall + 0.022, 0.08, 0.242), (px_wall + 0.044, 0.08, 0.324), .0055, "steel", 10)
    c.knob_sculpted("Dive brake lever knob", px_wall + 0.046, 0.08, 0.332, .014, .014, .014, "red")

    # Starboard Sidewall: Type 96 Radio Intercom, Electrical Switchboard & Oxygen Bottle
    sx_wall = +0.275
    c.box("Type 96 intercom receiver", (sx_wall - 0.015, 0.04, 0.232), (.072, .19, .14), "black", .004)
    c.box("Type 96 radio mount shelf", (sx_wall + 0.025, 0.04, 0.217), (.095, .20, .024), "frame", .003)
    c.placard_side("Radio", sx_wall - 0.054, 0.04, 0.327, 0.120, 0.030, +1)
    c.box("Electrical switchboard", (sx_wall - 0.010, -0.16, 0.252), (.045, .18, .095), "black", .003)
    c.placard_side("Electrical", sx_wall - 0.035, -0.16, 0.322, 0.130, 0.030, +1)
    for ty in (-0.22, -0.18, -0.14, -0.10):
        c.rod("Electrical toggle", (sx_wall - 0.032, ty, 0.252), (sx_wall - 0.048, ty, 0.259), .0022, "alloy", 8)
    c.box("Oxygen regulator box", (sx_wall - 0.010, -0.36, 0.212), (.048, .10, .095), "blue", .003)
    c.placard_side("OxygenValve", sx_wall - 0.036, -0.36, 0.282, 0.105, 0.028, +1)
    c.rod("Oxygen cylinder", (sx_wall - 0.055, -0.66, -0.025), (sx_wall - 0.055, -0.40, -0.025), .036, "green", 14)
    for oy in (-0.60, -0.46):
        c.box("Oxygen floor cradle", (sx_wall - 0.055, oy, -0.049), (.078, .022, .046), "frame", .003)
    corrugated_hose(c, "Oxygen hose", [(sx_wall - 0.030, -0.36, 0.178), (sx_wall - 0.050, -0.40, 0.078), (sx_wall - 0.055, -0.42, 0.008)], .0085, "rubber")


# ---------------------------------------------------------------------------
# Instrument Panel & Type 98 / Telescopic Optical Dive Sight
# ---------------------------------------------------------------------------

def build_panel_and_sight(c: "D3a1ShowcaseCockpit", ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh = ext["canopy_bvh"]
    panel_y = 0.300
    main_outline = [
        (-.242, 0.312), (.242, 0.312),
        (.254, 0.432), (.236, 0.548),
        (.172, 0.592), (-.172, 0.592),
        (-.236, 0.548), (-.254, 0.432),
    ]
    c.panel_plate("Main instrument panel", main_outline, panel_y, .016, "panel", "frame", .003)
    c.panel_plate("Blind-flying subpanel", [(-.134, 0.412), (.134, 0.412), (.134, 0.578), (-.134, 0.578)], panel_y - .004, .005, "blind", "frame", .002)

    sx_sill, _ = canopy_sill_point(panel_y + 0.012, canopy_bvh, fuse_bvh)
    wall_x = min(fuselage_outer_x(panel_y + 0.012, 0.368, fuse_bvh) - 0.016, sx_sill + 0.016)
    gusset_x0 = 0.215
    gusset_w = max(0.05, wall_x - gusset_x0)
    gusset_cx = 0.5 * (gusset_x0 + wall_x)
    for side in (-1, 1):
        c.box(f"Panel mount gusset {'R' if side > 0 else 'L'}", (side * gusset_cx, panel_y + .012, 0.368), (gusset_w, .024, .064), "frame", .003)
    c.placard_front("Type", 0.0, panel_y - .007, 0.574, 0.110, 0.025)
    c.placard_front("Weapons", 0.0, panel_y - .006, 0.328, 0.125, 0.028)

    # Top row (z = 0.528): Clock, Altitude, Direction, Horizon, Fuel
    c.instrument("Clock", -.172, panel_y - .004, 0.526, .021, None, flange_mat="frame")
    c.instrument("Altitude", -.086, panel_y - .005, 0.528, .028, "needle", flange_mat="frame")
    c.needle("NeedleAltitudeThousands", (-.086, panel_y - .017, 0.528), .028 * .58, width=.0021)
    c.instrument("Direction", .000, panel_y - .005, 0.528, .027, "card", flange_mat="frame")
    c.instrument("Horizon", +.086, panel_y - .005, 0.528, .028, "horizon", flange_mat="frame")
    c.instrument("Fuel", +.172, panel_y - .004, 0.526, .024, "needle", flange_mat="frame")

    # Mid row (z = 0.452): Bomb Trapeze Arming Box (fixed gear!), Airspeed (knots), TurnBank+SlipBall, Climb, Compass
    c.box("Bomb arming switch box", (-.178, panel_y - .006, 0.452), (.084, .012, .064), "black", .002)
    c.placard_front("BombArm", -.178, panel_y - .013, 0.472, 0.062, 0.017)
    for bx in (-.198, -.178, -.158):
        c.rod("Bomb arm toggle", (bx, panel_y - .012, 0.438), (bx, panel_y - .024, 0.444), .0026, "alloy", 8)

    c.instrument("Airspeed", -.086, panel_y - .005, 0.452, .028, "needle", flange_mat="frame")
    c.instrument("TurnBank", .000, panel_y - .005, 0.452, .028, None, flange_mat="frame")
    c.needle("NeedleTurn", (.000, panel_y - .015, 0.454), .028 * .62, width=.0020)
    c.box("Slip inclinometer housing", (.000, panel_y - .014, 0.437), (.038, .007, .010), "black", .002)
    c.rod("Slip glass tube", (-.015, panel_y - .018, 0.437), (+.015, panel_y - .018, 0.437), .0034, "sight_glass", 12)
    c.live.append(c.knob_sculpted("SlipBall", .000, panel_y - .019, 0.437, .0034, .0034, .0034, "ink"))
    c.instrument("Climb", +.086, panel_y - .005, 0.452, .028, "needle", flange_mat="frame")
    c.instrument("Compass", +.172, panel_y - .004, 0.452, .025, "card", flange_mat="frame")
    c.live[-1].name = "CompassCard"
    c.live[-1].data.name = "CompassCard"

    # Bottom row (z = 0.376): HydroPressure (dive brake pressure), Boost, Rpm (Kinsei 44), OilTemp, Coolant (CHT), Oxygen
    c.instrument("HydroPressure", -.172, panel_y - .004, 0.376, .022, None, flange_mat="frame")
    c.instrument("Boost", -.086, panel_y - .004, 0.376, .026, "needle", flange_mat="frame")
    c.instrument("Rpm", .000, panel_y - .004, 0.376, .026, "needle", flange_mat="frame")
    c.instrument("OilTemp", +.086, panel_y - .004, 0.376, .026, "needle", flange_mat="frame")
    c.instrument("Coolant", +.172, panel_y - .004, 0.376, .025, "needle", flange_mat="frame")
    c.instrument("Oxygen", +.224, panel_y - .004, 0.452, .018, None, flange_mat="frame")

    # Type 98 / Telescopic Optical Dive Sight dead on eye boreline z = 0.765
    eye = pilot_eye_blender(CARD_AUDIT_ID)  # (0.000, -0.340, 0.765)
    sy = 0.205
    c.box("Type 98 sight base mount", (0.0, sy + 0.095, 0.614), (.064, .115, .036), "frame", .003)
    c.box("Type 98 mount pedestal", (0.0, sy + 0.048, 0.644), (.048, .062, .052), "frame", .003)
    c.box("Type 98 optical housing", (0.0, sy + 0.015, 0.678), (.062, .118, .052), "black", .004)
    c.disk("Type 98 condenser lens collar", (0.0, sy - 0.002, 0.706), .024, .014, "steel", 20, (0, 0, 1))
    c.knob_sculpted("Type 98 dimmer rheostat", .036, sy + 0.025, 0.678, .009, .011, .011, "brass")
    hw, hh = 0.035, 0.034
    d_y = hh * 0.7071
    d_z = hh * 0.7071
    refl_corners = [
        (-hw, sy - d_y, eye.z - d_z),
        (+hw, sy - d_y, eye.z - d_z),
        (+hw, sy + d_y, eye.z + d_z),
        (-hw, sy + d_y, eye.z + d_z),
    ]
    c.pane("ReflectorPane", refl_corners)
    c.box("Type 98 combiner saddle", (0.0, sy - 0.014, eye.z - d_z - 0.010), (.072, .014, .012), "black", .002)
    for side in (-1, 1):
        sfx = "R" if side > 0 else "L"
        ev, ef = corner_ear(
            refl_corners[0], refl_corners[1], refl_corners[3], side, 0.0032,
            0.0005, 0.0034, 0.007, 0.014, 0.0028, 0.0020, 0.0020,
        )
        c.mesh(f"Type 98 ear {sfx}", ev, ef, "black", smooth=False)
        ear_pt = (side * hw, sy - d_y, eye.z - d_z)
        c.rod(f"Type 98 combiner fork {sfx}", (side * 0.028, sy + 0.005, 0.700), ear_pt, .0038, "black", 10)


# ---------------------------------------------------------------------------
# Multi-Framed Tandem Greenhouse Canopy Glazing & Conforming Inner Bows
# ---------------------------------------------------------------------------

def build_greenhouse_canopy(c: "D3a1ShowcaseCockpit", ext: dict) -> None:
    canopy_bvh = ext["canopy_bvh"]
    wind_bvh = ext["windscreen_bvh"]
    hood_bvh = ext["hood_bvh"]
    fuse_bvh = ext["fuselage_bvh"]
    hull_bvh = ext["hull_bvh"]

    y_tail = -2.010
    y_rear2 = -1.560
    y_rear1 = -1.120
    y_rear_hoop = -0.692
    y_hood_mid = -0.260
    y_bow = 0.168
    y_foot = 0.490

    def ring_at(y: float, bvh: BVHTree, count: int = 41, inset: float = 0.004):
        sx, sz = canopy_sill_point(y, canopy_bvh, fuse_bvh)
        return sample_canopy_ring(y, bvh, sz, sx, count=count, inset=inset)

    ws_ys = [y_bow + i * (y_foot - y_bow) / 9.0 for i in range(10)]
    c.live.append(c.skin("ArmourPane", [ring_at(yy, wind_bvh, count=41) for yy in ws_ys], "glass", smooth=True))

    hood_ys = [y_tail + i * (y_bow - y_tail) / 18.0 for i in range(19)]
    c.live.append(c.skin("HoodPane", [ring_at(yy, hood_bvh, count=41) for yy in hood_ys], "glass", smooth=True))

    bow_prof = [
        (-0.009, 0.000), (0.009, 0.000),
        (0.010, 0.0035), (0.009, 0.011),
        (0.0055, 0.015), (-0.0055, 0.015),
        (-0.009, 0.011), (-0.010, 0.0035),
    ]
    light_prof = [(u * 0.78, v * 0.78) for u, v in bow_prof]

    bows = {
        "Inner Foot": (ring_at(y_foot, wind_bvh, 33), light_prof, y_foot),
        "Inner Windscreen": (ring_at(y_bow, canopy_bvh, 45), bow_prof, y_bow),
        "Inner HoodMid": (ring_at(y_hood_mid, hood_bvh, 41), light_prof, y_hood_mid),
        "Inner HoodRear": (ring_at(y_rear_hoop, hood_bvh, 45), bow_prof, y_rear_hoop),
        "Inner Rear1": (ring_at(y_rear1, hood_bvh, 37), light_prof, y_rear1),
        "Inner Rear2": (ring_at(y_rear2, hood_bvh, 33), light_prof, y_rear2),
        "Inner HoodTail": (ring_at(y_tail, hood_bvh, 29), light_prof, y_tail),
    }
    shadows = []
    for name, (bow, prof, bow_y) in bows.items():
        ctr = Vector((0.0, bow_y, 0.48))
        c.swept_section(
            name, bow, prof, lambda p, cc=ctr: (cc - p).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6),
        )
        shadows.append(c.tube(f"{name} shadow", bow, .0055, "frame", 3))
        if name in {"Inner Windscreen", "Inner HoodRear"}:
            rivet_polyline(c, f"{name} rivet", bow, lambda p, cc=ctr: (cc - p).normalized(), .015, every=4, radius=.0015, skip_ends=3)

    sill_prof = [
        (-0.0065, 0.000), (0.0065, 0.000), (0.0070, 0.003), (0.0065, 0.009),
        (0.0040, 0.011), (-0.0040, 0.011), (-0.0065, 0.009), (-0.0070, 0.003),
    ]
    foot_bow = bows["Inner Foot"][0]
    wind_bow = bows["Inner Windscreen"][0]
    rear_bow = bows["Inner HoodRear"][0]
    rear2_bow = bows["Inner Rear2"][0]
    tail_bow = bows["Inner HoodTail"][0]
    for seg_name, y0, y1, b_start, b_end, seg_bvh, steps in (
        ("WindscreenSill", y_bow, y_foot, wind_bow, foot_bow, wind_bvh, 10),
        ("HoodSill", y_rear_hoop, y_bow, rear_bow, wind_bow, hood_bvh, 12),
        ("RearSillFwd", y_rear2, y_rear_hoop, rear2_bow, rear_bow, hood_bvh, 12),
        ("RearSillAft", y_tail, y_rear2, tail_bow, rear2_bow, hood_bvh, 10),
    ):
        seg_ys = [y0 + i * (y1 - y0) / steps for i in range(steps + 1)]
        for side in (-1, 1):
            s_pts, sh_pts = [], []
            for sy in seg_ys:
                sx, sz = canopy_sill_point(sy, canopy_bvh, fuse_bvh)
                base = snap_to_bvh((side * sx, sy, sz + 0.004), seg_bvh)
                inw = Vector((-side * 0.85, 0.0, -0.35)).normalized()
                pt = base + inw * 0.003
                s_pts.append((pt.x, sy, pt.z))
                sh_pts.append(_clamp_inside_hull(pt.x - side * 0.018, sy, pt.z - 0.012, hull_bvh, margin=0.022))
            s_pts[0] = b_start[0 if side > 0 else -1]
            s_pts[-1] = b_end[0 if side > 0 else -1]
            sfx = "R" if side > 0 else "L"
            c.swept_section(
                f"Inner {seg_name}{sfx}", s_pts, sill_prof,
                lambda _p, s=side: Vector((-s * 0.85, 0.0, -0.45)).normalized(),
                "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6),
            )
            shadows.append(c.tube(f"{seg_name}{sfx} shadow", sh_pts, .005, "frame", 2))

    # Longitudinal sliding-hood side reinforcing bars split cleanly at Inner HoodMid
    hbar_prof = [(-0.006, 0.0), (0.006, 0.0), (0.006, 0.009), (-0.006, 0.009)]
    mid_bow = bows["Inner HoodMid"][0]
    p_aft = min((p for p in rear_bow if p[0] < -0.05), key=lambda p: abs(p[2] - 0.720))
    p_mid = min((p for p in mid_bow if p[0] < -0.05), key=lambda p: abs(p[2] - 0.715))
    p_fwd = min((p for p in wind_bow if p[0] < -0.05), key=lambda p: abs(p[2] - 0.708))
    for seg_tag, y0, y1, pa, pb in (
        ("HoodShoulderAft", y_rear_hoop, y_hood_mid, p_aft, p_mid),
        ("HoodShoulderFwd", y_hood_mid, y_bow, p_mid, p_fwd),
    ):
        pts_left = [pa]
        for k in range(1, 7):
            t = k / 7.0
            yh = y0 + (y1 - y0) * t
            zh = pa[2] * (1.0 - t) + pb[2] * t
            h = hood_bvh.ray_cast(Vector((-0.9, yh, zh)), Vector((1.0, 0.0, 0.0)), 1.0)[0]
            if h is not None:
                inw = Vector((0.88, 0.0, -0.25)).normalized()
                pts_left.append(tuple(Vector((-abs(h.x), yh, zh)) + inw * 0.003))
        pts_left.append(pb)
        if len(pts_left) >= 3:
            pts_right = [(-p[0], p[1], p[2]) for p in pts_left]
            for side, sfx, pts_h in ((-1, "L", pts_left), (+1, "R", pts_right)):
                c.swept_section(
                    f"Inner {seg_tag}{sfx}", pts_h, hbar_prof,
                    lambda _p, s=side: Vector((-s * 0.88, 0.0, -0.25)).normalized(),
                    "frame", split_deg=26.0, flange_mat="flange", flange_edges=(1, 2),
                )

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


def build_shadow_proxy(c: "D3a1ShowcaseCockpit", ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh = ext["canopy_bvh"]
    rings = []
    for y in (-2.00, -1.40, -0.75, -0.18, 0.24, 0.48):
        sx, sz = canopy_sill_point(y, canopy_bvh, fuse_bvh)
        ox = min(fuselage_outer_x(y, sz, fuse_bvh), sx + 0.05) - 0.016
        ox_mid = fuselage_outer_x(y, 0.18, fuse_bvh) - 0.018
        rings.append([
            (ox, y, sz), (ox_mid, y, 0.18), (ox_mid * 0.68, y, -0.12),
            (-ox_mid * 0.68, y, -0.12), (-ox_mid, y, 0.18), (-ox, y, sz),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [(-.242, 0.312), (.242, 0.312), (.236, 0.548), (.172, 0.592), (-.172, 0.592), (-.236, 0.548)], 0.312, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [(-.12, 0.42), (.12, 0.42), (.085, 0.71), (-.085, 0.71)], -0.655, .012, "frame", 0))


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="d3a1_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "d3a1_cockpit_atlas.png")
        subprocess.run(["python3", __file__, "--gen-maps-dir", str(tmp_dir), "--atlas-out", atlas_path], check=True)
        surface_maps = {
            k: (str(tmp_dir / f"{k}_alb.png"), str(tmp_dir / f"{k}_nrm.png"), str(tmp_dir / f"{k}_orm.png"))
            for k in ("crinkle", "metal", "frame", "steel", "rubber")
        }
        c = D3a1ShowcaseCockpit(atlas_path, surface_maps)
        build_tub_and_controls(c, ext)
        build_greenhouse_canopy(c, ext)
        build_panel_and_sight(c, ext)
        build_shadow_proxy(c, ext)
        c.export(output)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_d3a1_atlas(gargs.atlas_out)
        generate_d3a1_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None)
    parser.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/d3a1/model/d3a1_lod0.glb"))
    parser.add_argument("--output", type=Path, default=Path("game/assets/aircraft/d3a1/model/d3a1_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
