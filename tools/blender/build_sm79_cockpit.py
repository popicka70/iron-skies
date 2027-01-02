"""Build the showcase Savoia-Marchetti SM.79 Sparviero hero 3D tri-motor cockpit (Spec 0200).

Refitted directly to `sm79_lod0.glb` exterior BVHs (`FuselageFront`, `FuselageCenter`,
`Canopy`, `WindscreenFrame`) with zero exterior hull penetration, zero floating parts,
and zero open see-through seams:
- Authentic Regia Aeronautica side-by-side tri-motor flight deck in *Grigio Azzurro Chiaro*
  with welded SIAI tubular-steel truss framing, ribbed floor pan, opaque aft flight-deck
  bulkhead (sealing the cabin cleanly from the rear dorsal *gobbo* gunner bay), forward
  engine firewall, and twin 8 mm steel-armoured pilot & co-pilot bucket seats.
- Conforming multi-pane windscreen (`ArmourPane` forward V-windscreen + `HoodPane` port
  and starboard flight-deck side windows) snapped directly to the exterior `Canopy` BVH
  with *Grigio Azzurro* inner window bows & sill rails.
- Pilot-side optical aiming sight (`ReflectorPane` UV-mapped for `cockpit_gunsight.gdshader`)
  aligned dead on the hero pilot eye boreline `(-0.200, 1.080, 1.095)` for the fixed forward
  dorsal 12.7 mm Breda-SAFAT and low-level *Aerosilurante* torpedo aiming.
- 2048x2048 7x7 Regia Aeronautica (OMI / Salmoiraghi) metric tri-motor dial & Italian
  placard atlas calibrated 1:1 to `FighterCockpit.cs` `Fit.ItalianTrimotor`:
  metric ASI (0-550 km/h, Vne 530 km/h), metric altimeter (100 m / km), +-30 m/s variometer,
  Salmoiraghi artificial horizon + live SlipBall, gyro compass (`DirectionCard`),
  3x Alfa Romeo 126 RC.34 tachometers (`NeedleRpm1/2/3`), 3x manifold boost gauges
  (`NeedleBoost1/2/3`, 0.6-1.8 ata), 3x oil thermometers (`NeedleOilTemp1/2/3`),
  3,450 L fuel gauge (`NeedleFuel`), flap indicator (`NeedleFlap`), 3-axis trim indicators
  (`NeedlePitchTrim/RollTrim/YawTrim`), gear lamps (`GearUp`, `GearDownLeft`, `GearDownRight`),
  clock, compass, and hydraulic pressure.
- Central tri-motor power pedestal with reversed-sense pull-back 3-engine throttle quadrant
  (`ThrottleLever`, `PropLever`, `MixtureLever`), hydraulic `FlapLever` & `GearLever`,
  `ElevatorTrimWheel` & `RudderTrimWheel`, dual SIAI control yokes (`ControlColumn` animated),
  and animated pilot rudder pedals (`RudderPedalLeft`, `RudderPedalRight`).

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
        extract_exterior_geometry,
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
# 2048x2048 Regia Aeronautica SM.79 Tri-Motor (OMI / Salmoiraghi) Atlas (7x7)
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "sm79"
ART_PX = 512

SM79_BEZEL_CODE: dict[str, str] = {
    "Rpm1": "yellow", "Rpm2": "yellow", "Rpm3": "yellow",
    "Boost1": "yellow", "Boost2": "yellow", "Boost3": "yellow",
    "OilTemp1": "oxide", "OilTemp2": "oxide", "OilTemp3": "oxide",
    "Fuel": "red",
    "Flap": "green",
    "HydroPressure": "steel",
}

# Calibrated 1:1 with FighterCockpit.cs Fit.ItalianTrimotor!
SM79_DIALS: dict[str, tuple] = {
    "Airspeed": (
        "ANEMOMETRO", "km/h",
        (0, 100, 200, 300, 400, 500, 550),
        (-144, -91.6, -39.3, 13.1, 65.5, 117.8, 144),
        4,
    ),
    "Horizon": ("", "", (), (), 1),
    "Climb": (
        "VARIOMETRO", "m/s",
        (30, 20, 10, 5, 0, 5, 10, 20, 30),
        (-139, -107, -71, -43, 0, 43, 71, 107, 139),
        2,
    ),
    "Altitude": ("ALTIMETRO", "100 m", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "Direction": ("GIRODIR", "ROTTA", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "E", 12, 15, "S", 21, 24, "W", 30, 33), tuple(range(0, 360, 30)), 3),
    "TurnBank": ("VIROMETRO", "SBAND", ("S", "", "0", "", "D"), (-52, -26, 0, 26, 52), 2),
    "Rpm1": ("GIRI MOT C", "x100", (0, 5, 10, 15, 20, 25, 30), (-135, -90, -45, 0, 45, 90, 135), 5),
    "Rpm2": ("GIRI MOT S", "x100", (0, 5, 10, 15, 20, 25, 30), (-135, -90, -45, 0, 45, 90, 135), 5),
    "Rpm3": ("GIRI MOT D", "x100", (0, 5, 10, 15, 20, 25, 30), (-135, -90, -45, 0, 45, 90, 135), 5),
    "Boost1": ("PRESS C", "ata", ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6", "1.8"), (-135, -90, -45, 0, 45, 90, 135), 2),
    "Boost2": ("PRESS S", "ata", ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6", "1.8"), (-135, -90, -45, 0, 45, 90, 135), 2),
    "Boost3": ("PRESS D", "ata", ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6", "1.8"), (-135, -90, -45, 0, 45, 90, 135), 2),
    "OilTemp1": ("OLIO C", "deg C", (0, 30, 60, 90, 120), (-135, -67.5, 0, 67.5, 135), 3),
    "OilTemp2": ("OLIO S", "deg C", (0, 30, 60, 90, 120), (-135, -67.5, 0, 67.5, 135), 3),
    "OilTemp3": ("OLIO D", "deg C", (0, 30, 60, 90, 120), (-135, -67.5, 0, 67.5, 135), 3),
    "Fuel": ("CARBURANTE", "LITRI", (0, 860, 1725, 2590, 3450), (-135, -67.5, 0, 67.5, 135), 4),
    "Flap": ("IPERSOST", "GRADI", (0, 15, 30, 45), (-135, -45, 45, 135), 3),
    "PitchTrim": ("EQUILIBR", "COMP", ("P", "0", "C"), (-65, 0, 65), 2),
    "RollTrim": ("ALETTONI", "COMP", ("S", "0", "D"), (-65, 0, 65), 2),
    "YawTrim": ("TIMONE", "COMP", ("S", "0", "D"), (-65, 0, 65), 2),
    "Clock": ("OMI ROMA", "OROLOGIO", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "HydroPressure": ("IDRAULICA", "kg/cm2", (0, 25, 50, 75, 100), (-135, -67.5, 0, 67.5, 135), 2),
}

SM79_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(122, 144, (206, 46, 36))],
    "Rpm1": [(18, 63, (64, 158, 74)), (63, 76, (214, 168, 48)), (76, 135, (206, 46, 36))],
    "Rpm2": [(18, 63, (64, 158, 74)), (63, 76, (214, 168, 48)), (76, 135, (206, 46, 36))],
    "Rpm3": [(18, 63, (64, 158, 74)), (63, 76, (214, 168, 48)), (76, 135, (206, 46, 36))],
    "Boost1": [(-68, 22, (64, 158, 74)), (22, 48, (214, 168, 48)), (48, 135, (206, 46, 36))],
    "Boost2": [(-68, 22, (64, 158, 74)), (22, 48, (214, 168, 48)), (48, 135, (206, 46, 36))],
    "Boost3": [(-68, 22, (64, 158, 74)), (22, 48, (214, 168, 48)), (48, 135, (206, 46, 36))],
    "OilTemp1": [(-22, 68, (64, 158, 74)), (68, 100, (214, 168, 48)), (100, 135, (206, 46, 36))],
    "OilTemp2": [(-22, 68, (64, 158, 74)), (68, 100, (214, 168, 48)), (100, 135, (206, 46, 36))],
    "OilTemp3": [(-22, 68, (64, 158, 74)), (68, 100, (214, 168, 48)), (100, 135, (206, 46, 36))],
    "Fuel": [(-135, -96, (206, 46, 36))],
}

RA_CODES: dict[str, str] = {
    "Airspeed": "SALMOIRAGHI",
    "Altitude": "OMI",
    "Climb": "OMI",
    "Rpm1": "AR 126 C",
    "Rpm2": "AR 126 S",
    "Rpm3": "AR 126 D",
    "Boost1": "RC.34",
    "Boost2": "RC.34",
    "Boost3": "RC.34",
    "Fuel": "3450 L",
}

SM79_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Type": ("S.I.A.I. SM.79 SPARVIERO · 3x AR.126 RC.34", "Vne 500 km/h · MAX 2300 GIRI · SILURANTE", 6.79, "dark"),
    "ThrottleQuad": ("MANETTE 3 MOTORI · PASSO · MISCELA", "INDIETRO = MASSIMO · AVANTI = MINIMO", 4.14, "dark"),
    "Trim": ("COMPENSATORI VOLO", "EQUILIBR · TIMONE · ALETTONI", 3.75, "dark"),
    "Gear": ("CARRELLO", "SU · GIU", 3.47, "dark"),
    "Torpedo": ("SGANCIO SILURI F200 / BOMBE", "SICURA · ARMATO · LANCIO", 4.29, "red"),
    "Radio": ("RADIO A.R.8 / R.G.M. 37", "RICEZIONE · TRASMISSIONE", 4.33, "dark"),
    "Electrical": ("QUADRO MAGNETI 3 MOTORI", "M1 · M2 · M3 · ESTINTORE CO2", 4.50, "dark"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(SM79_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(SM79_PLACARDS, len(ATLAS_SLOTS))})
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


def generate_sm79_atlas(path: str) -> None:
    """Paint crisp 2048x2048 7x7 Regia Aeronautica SM.79 tri-motor dial & placard atlas."""
    from PIL import Image, ImageDraw
    from cockpit_card_audit import placard_band

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (18, 20, 22))
    fonts = {s: _load_pil_font(s) for s in (16, 18, 20, 22, 24, 26, 28, 30, 34)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for name, spec in SM79_DIALS.items():
        title, unit, marks, angles, minor = spec
        tile = Image.new("RGB", (ART_PX, ART_PX), (20, 22, 24))
        dr = ImageDraw.Draw(tile)
        dr.ellipse((14, 14, ART_PX - 14, ART_PX - 14), fill=(22, 24, 26), outline=(58, 62, 66), width=4)

        for a0, a1, col in SM79_ARCS.get(name, []):
            pts = [dial_pt(a0 + (a1 - a0) * k / 24.0, 212) for k in range(25)]
            dr.line(pts, fill=col, width=10, joint="curve")

        if marks and angles:
            for i in range(len(angles)):
                a = angles[i]
                dr.line([dial_pt(a, 182), dial_pt(a, 224)], fill=(238, 234, 216), width=6)
                lbl = str(marks[i])
                lx, ly = dial_pt(a, 144)
                fnt = fonts[28 if len(lbl) <= 2 else (24 if len(lbl) == 3 else 18)]
                bb = dr.textbbox((0, 0), lbl, font=fnt)
                dr.text((lx - 0.5 * (bb[2] - bb[0]), ly - 0.5 * (bb[3] - bb[1])), lbl, fill=(238, 234, 216), font=fnt)
                if i + 1 < len(angles) and minor > 1:
                    for m in range(1, minor):
                        am = a + (angles[i + 1] - a) * m / minor
                        dr.line([dial_pt(am, 198), dial_pt(am, 222)], fill=(198, 196, 182), width=3)

        if name == "Horizon":
            dr.rectangle((0, 0, ART_PX, int(c)), fill=(58, 104, 144))
            dr.rectangle((0, int(c), ART_PX, ART_PX), fill=(54, 42, 32))
            dr.line([(36, c), (ART_PX - 36, c)], fill=(238, 234, 214), width=5)
            for dy in (-64, -32, 32, 64):
                dr.line([(c - 44, c + dy), (c + 44, c + dy)], fill=(214, 210, 192), width=3)

        if title:
            bb = dr.textbbox((0, 0), title, font=fonts[20])
            dr.text((c - 0.5 * (bb[2] - bb[0]), c - 76), title, fill=(226, 222, 204), font=fonts[20])
        if unit:
            bb = dr.textbbox((0, 0), unit, font=fonts[18])
            dr.text((c - 0.5 * (bb[2] - bb[0]), c + 46), unit, fill=(186, 182, 166), font=fonts[18])
        code = RA_CODES.get(name, "")
        if code:
            bb = dr.textbbox((0, 0), code, font=fonts[16])
            dr.text((c - 0.5 * (bb[2] - bb[0]), c + 82), code, fill=(146, 150, 144), font=fonts[16])

        dr.ellipse((c - 16, c - 16, c + 16, c + 16), fill=(36, 38, 40), outline=(88, 92, 92), width=3)
        _draw_radial_bezel_shadow(tile, c)
        paste_tile(ATLAS_SLOTS[name], tile)

    for key, (line1, line2, aspect, style) in SM79_PLACARDS.items():
        bg = (24, 26, 28) if style == "dark" else ((122, 26, 24) if style == "red" else (28, 62, 108))
        tile = Image.new("RGB", (ART_PX, ART_PX), bg)
        dr = ImageDraw.Draw(tile)
        _, v0, _, v1 = placard_band(aspect)
        y0, y1 = int(round(v0 * ART_PX)), int(round(v1 * ART_PX))
        dr.rectangle((10, y0 + 6, ART_PX - 10, y1 - 6), fill=bg, outline=(196, 192, 178), width=4)
        bh = y1 - y0
        f1 = fonts[22 if bh >= 110 else 18]
        f2 = fonts[18 if bh >= 110 else 16]
        bb1 = dr.textbbox((0, 0), line1, font=f1)
        bb2 = dr.textbbox((0, 0), line2, font=f2)
        dr.text((c - 0.5 * (bb1[2] - bb1[0]), y0 + bh * 0.26 - 0.5 * (bb1[3] - bb1[1])), line1, fill=(238, 234, 220), font=f1)
        dr.text((c - 0.5 * (bb2[2] - bb2[0]), y0 + bh * 0.72 - 0.5 * (bb2[3] - bb2[1])), line2, fill=(198, 196, 184), font=f2)
        paste_tile(ATLAS_SLOTS[key], tile)

    atlas.save(path)


def generate_sm79_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize 512x512 seamless Regia Aeronautica Grigio Azzurro & crinkle PBR maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(19400079)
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
    cr_alb = np.stack([np.clip(24 + cr_h * 14, 12, 42), np.clip(26 + cr_h * 14, 14, 44), np.clip(28 + cr_h * 14, 14, 46)], axis=2).astype(np.uint8)
    cr_orm = np.stack([np.full((n, n), 255), np.clip(196 + cr_h * 24, 156, 238), np.full((n, n), 14)], axis=2).astype(np.uint8)

    mt_h = 0.24 * _tile_noise(128) + 0.38 * _tile_noise(32) + 0.20 * _tile_noise(12) + 0.16 * grain
    mt_alb = np.stack([np.clip(108 + mt_h * 20, 78, 138), np.clip(122 + mt_h * 20, 88, 152), np.clip(120 + mt_h * 18, 86, 150)], axis=2).astype(np.uint8)
    mt_orm = np.stack([np.full((n, n), 255), np.clip(154 + mt_h * 24, 114, 200), np.full((n, n), 28)], axis=2).astype(np.uint8)

    fr_h = 0.22 * _tile_noise(96) + 0.38 * _tile_noise(24)
    fr_alb = np.stack([np.clip(78 + fr_h * 18, 52, 108), np.clip(90 + fr_h * 18, 62, 118), np.clip(90 + fr_h * 18, 62, 118)], axis=2).astype(np.uint8)
    fr_orm = np.stack([np.full((n, n), 255), np.clip(130 + fr_h * 24, 92, 172), np.full((n, n), 44)], axis=2).astype(np.uint8)

    st_h = 0.55 * grain + 0.35 * _tile_noise(128) + 0.10 * _tile_noise(24)
    st_alb = np.stack([np.clip(134 + st_h * 34, 82, 180), np.clip(138 + st_h * 34, 86, 184), np.clip(136 + st_h * 34, 84, 182)], axis=2).astype(np.uint8)
    st_orm = np.stack([np.full((n, n), 255), np.clip(92 + st_h * 34, 56, 148), np.full((n, n), 212)], axis=2).astype(np.uint8)

    rb_h = 0.35 * np.sin(yy * (math.tau * 24.0 / n)).astype(np.float32) + 0.45 * _tile_noise(128)
    rb_alb = np.stack([np.clip(28 + rb_h * 12, 16, 46), np.clip(30 + rb_h * 12, 18, 48), np.clip(30 + rb_h * 12, 18, 48)], axis=2).astype(np.uint8)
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
# Savoia-Marchetti SM.79 Sparviero Showcase Cockpit Context
# ---------------------------------------------------------------------------

if not _GEN_MAPS_MODE:
    class Sm79ShowcaseCockpit:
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
                "panel": image_material("Sm79PanelCrackle", cr_a, cr_n, uv_scale=4.2, orm_path=cr_o),
                "panel_stbd": image_material("Sm79StbdMattePanel", cr_a, cr_n, uv_scale=4.2, orm_path=cr_o),
                "blind": image_material("Sm79BlindMatte", cr_a, cr_n, uv_scale=4.8, orm_path=cr_o),
                "paint": image_material("Sm79GrigioAzzurroTub", mt_a, mt_n, uv_scale=2.2, orm_path=mt_o),
                "frame": image_material("Sm79GrigioAzzurroFrame", fr_a, fr_n, uv_scale=2.8, orm_path=fr_o),
                "flange": material("Sm79FrameFlange", (.11, .14, .14), .40, .24),
                "armour_steel": material("Sm79ArmourSteel", (.14, .16, .17), .48, .64),
                "steel": image_material("Sm79Steel", st_a, st_n, uv_scale=4.0, orm_path=st_o),
                "rubber": image_material("Sm79Rubber", rb_a, rb_n, uv_scale=6.0, orm_path=rb_o),
                "black": material("Sm79Bakelite", (.018, .019, .020), .36, .02),
                "brown_leather": material("Sm79BrownLeather", (.14, .065, .035), .62, .02),
                "khaki_cushion": material("Sm79KhakiCushion", (.24, .20, .12), .86, .0),
                "alloy": material("Sm79Alloy", (.44, .46, .46), .28, .86),
                "zinc": material("Sm79Fasteners", (.26, .28, .28), .42, .68),
                "brass": material("Sm79Brass", (.38, .24, .075), .36, .82),
                "oxide": material("Sm79BrownPrimer", (.155, .065, .042), .54, .22),
                "green": material("Sm79GreenCode", (.052, .165, .062), .44, .10),
                "red": material("Sm79Red", (.48, .032, .020), .40, .05),
                "yellow": material("Sm79Yellow", (.74, .48, .028), .44, .02),
                "blue": material("Sm79OxygenBlue", (.042, .105, .165), .44, .16),
                "webbing": material("Sm79Webbing", (.34, .30, .21), .88, .0, double_sided=True),
                "ink": material("Sm79Needle", (.88, .88, .78), .48, .04),
                "sight_glass": material("Sm79InclinometerGlass", (.58, .72, .68), .10, .0, alpha=.45, double_sided=True),
                "glass": material("CockpitGlass", (.58, .72, .68), .16, alpha=.10, double_sided=True),
                "dial": image_material("Sm79DialAtlas", atlas_path, roughness=.66, metallic=.04),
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
            spec = SM79_PLACARDS.get(slot_key)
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

        def screw(self, p, r: float = .0028, axis=(0, -1, 0), mat_key: str = "zinc"):
            self.disk("Screw head", p, r, .0020, mat_key, 10, axis)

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
            n_u, n_v = 16, 8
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
                             SM79_BEZEL_CODE.get(name), flange_frac=2.04)

        def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
            mesh = obj.data
            uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
            uv_data = uv_layer.data
            dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Sm79DialAtlas"), -1)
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
            dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == "Sm79DialAtlas"), -1)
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
            print(f"[sm79-cockpit] geometry: {triangles:,} triangles before export")
            output.parent.mkdir(parents=True, exist_ok=True)
            export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Flight Deck Shell, Twin Armoured Seats, Dual Yokes & Tri-Motor Pedestal
# ---------------------------------------------------------------------------

def _clamp_box_in_hull(x: float, y: float, z: float, hull_bvh: BVHTree, margin: float = 0.012) -> tuple[float, float, float]:
    return _clamp_inside_hull(x, y, z, hull_bvh, margin=margin)


def _hull_x_limit(y: float, z: float, side: int, hull_bvh: BVHTree, margin: float = 0.022, fallback: float = 0.44) -> float:
    hit, _, _, dist = hull_bvh.ray_cast(Vector((0.0, y, z)), Vector((float(side), 0.0, 0.0)), 1.2)
    if hit is not None and dist > 0.08:
        return max(0.05, min(fallback, dist - margin))
    return fallback


def _hull_z_top(x: float, y: float, hull_bvh: BVHTree, margin: float = 0.020, fallback: float = 1.32) -> float:
    hit, _, _, _ = hull_bvh.ray_cast(Vector((x, y, 0.85)), Vector((0.0, 0.0, 1.0)), 1.2)
    if hit is not None and hit.z > 0.90:
        return min(fallback, hit.z - margin)
    return fallback


def build_flight_deck_and_controls(c: "Sm79ShowcaseCockpit", ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    fuse_bvh = ext["fuselage_bvh"]

    z_floor = 0.36

    # 1. Ribbed Grigio Azzurro flight-deck floor pan (Z = 0.36, extending full cabin width & length so zero floor slits)
    c.box("Cockpit floor pan", (0.0, 1.12, z_floor), (1.06, 1.54, 0.022), "paint", .003)
    for sx in (-0.36, -0.20, 0.0, 0.20, 0.36):
        c.rod("Floor stiffening rib", (sx, 0.38, z_floor + 0.013), (sx, 1.87, z_floor + 0.013), .0045, "frame", 8)

    # 2. Form-fitting hull-clamped lower cabin walls & aft upper cheeks (0.0 mm external poke, zero under-sill see-through!)
    for side in (-1, 1):
        sname = "Port" if side < 0 else "Starboard"
        # Lower sill sidewall full length overlapping cleanly ABOVE HoodPane sill (Z = 0.905 aft / 0.815 cheek)
        # and strictly inside hull (<= 0.390 at sill!) so zero see-through slits AND zero external poke!
        lo_rings = []
        for ly in (0.36, 0.65, 0.94, 1.12, 1.24, 1.30, 1.44, 1.60, 1.86):
            z_top_sill = 0.910 if ly <= 1.25 else (0.815 if ly <= 1.58 else 0.915)
            row = []
            for lz in (0.355, 0.52, 0.66, 0.78, z_top_sill):
                xlim = _hull_x_limit(ly, lz, side, hull_bvh, margin=0.032, fallback=0.45)
                if lz >= 0.76:
                    xlim = min(xlim, 0.395 if ly <= 1.25 else (0.365 if ly <= 1.58 else 0.300))
                row.append((side * xlim, ly, lz))
            lo_rings.append(row)
        c.skin(f"{sname} lower cabin wall", lo_rings, "paint", thickness=0.012, smooth=False)

        # Tapered upper solid cheek wall behind side windows (Y = 0.36..0.955, Z = 0.77..1.24, strictly inside hull!)
        up_rings = []
        for ly in (0.36, 0.56, 0.76, 0.948):
            row = []
            for lz in (0.77, 0.92, 1.05, 1.16, 1.23):
                xlim = _hull_x_limit(ly, lz, side, hull_bvh, margin=0.042, fallback=0.36)
                if lz >= 1.14:
                    xlim = min(xlim, 0.320)
                zcap = min(lz, _hull_z_top(side * min(xlim, 0.24), ly, hull_bvh, margin=0.032, fallback=1.25))
                row.append((side * xlim, ly, zcap))
            up_rings.append(row)
        c.skin(f"{sname} aft upper cheek", up_rings, "paint", thickness=0.012, smooth=True)

        # Sill shelf stepping inward from lower cabin wall to window sill line (ends at panel Y=1.50 -> 0 nose poke!)
        xsill = min(0.375, _hull_x_limit(1.16, 0.785, side, hull_bvh, margin=0.042, fallback=0.37))
        c.box(f"{sname} window sill shelf", (side * (xsill - 0.035), 0.96, 0.782), (0.070, 1.08, 0.022), "frame", .003)
        # Welded SIAI steel truss longerons & verticals strictly inside lower cabin walls & welded to floor + upper longeron
        xlo = min(0.435, _hull_x_limit(1.15, 0.42, side, hull_bvh, margin=0.048, fallback=0.43))
        xhi = min(0.385, _hull_x_limit(1.15, 0.74, side, hull_bvh, margin=0.048, fallback=0.38))
        c.rod(f"{sname} lower longeron", (side * xlo, 0.39, 0.42), (side * xlo, 1.82, 0.42), .010, "frame", 10)
        c.rod(f"{sname} upper longeron", (side * xhi, 0.39, 0.74), (side * xhi, 1.54, 0.74), .010, "frame", 10)
        for ty in (0.48, 0.88, 1.24, 1.50):
            tx_lo = min(xlo, _hull_x_limit(ty, 0.42, side, hull_bvh, margin=0.048, fallback=xlo))
            tx_hi = min(xhi, _hull_x_limit(ty, 0.74, side, hull_bvh, margin=0.048, fallback=xhi))
            c.rod(f"{sname} vertical truss", (side * tx_lo, ty, 0.365), (side * tx_hi, ty, 0.765), .009, "frame", 10)

    # 3. Form-Fitting Opaque Aft Flight-Deck Bulkhead (Y = 0.36) — seals cabin from dorsal gobbo opening (0.0 deg2 spine slits, 0 mm poke!)
    bk_y = 0.365
    bk_rings = []
    for bz in (0.355, 0.52, 0.70, 0.88, 1.04, 1.18, 1.30, 1.40):
        xl = -_hull_x_limit(bk_y, bz, -1, hull_bvh, margin=0.028, fallback=0.46)
        xr = +_hull_x_limit(bk_y, bz, +1, hull_bvh, margin=0.028, fallback=0.46)
        row = []
        for k in range(7):
            x = xl + (xr - xl) * (k / 6.0)
            z = min(bz, _hull_z_top(x, bk_y, hull_bvh, margin=0.024, fallback=1.42))
            row.append((x, bk_y, z))
        bk_rings.append(row)
    c.skin("Aft flight deck bulkhead", bk_rings, "paint", thickness=0.014, smooth=False)
    for sx in (-0.24, 0.0, 0.24):
        zt = _hull_z_top(sx, bk_y + 0.012, hull_bvh, margin=0.04, fallback=1.32)
        c.rod("Aft bulkhead stiffener", (sx, bk_y + 0.014, 0.38), (sx, bk_y + 0.014, zt), .009, "frame", 8)

    # 4. Opaque Overhead *Gobbo* Cabin Ceiling (Y = 0.36..1.54, conforming cleanly under FuselageCenter top!)
    roof_rings = []
    for ry, rx_max, rz_side in (
        (0.36, 0.36, 1.24),
        (0.68, 0.37, 1.24),
        (0.94, 0.28, 1.24),
        (1.16, 0.24, 1.25),
        (1.36, 0.20, 1.24),
        (1.52, 0.14, 1.20),
    ):
        row = []
        for k in range(9):
            u = -1.0 + 2.0 * (k / 8.0)
            px = u * rx_max
            side_s = -1 if px < 0 else 1
            if abs(px) > 0.05:
                px = side_s * min(abs(px), _hull_x_limit(ry, rz_side, side_s, hull_bvh, margin=0.024, fallback=rx_max))
            pz = _hull_z_top(px, ry, hull_bvh, margin=0.022, fallback=1.34)
            row.append((px, ry, pz))
        roof_rings.append(row)
    c.skin("Gobbo overhead cabin roof", roof_rings, "paint", thickness=0.010, smooth=True)

    # 5. Forward Engine Firewall (Y = 1.88) & Forward Anti-Glare Coaming Deck (Y = 1.54..1.88)
    fw_y = 1.88
    fw_rings = []
    for bz in (0.355, 0.50, 0.65, 0.80, 0.90):
        xl = -_hull_x_limit(fw_y, bz, -1, hull_bvh, margin=0.028, fallback=0.45)
        xr = +_hull_x_limit(fw_y, bz, +1, hull_bvh, margin=0.028, fallback=0.45)
        fw_rings.append([(xl + (xr - xl) * (k / 4.0), fw_y, bz) for k in range(5)])
    c.skin("Forward engine firewall", fw_rings, "frame", thickness=0.014, smooth=False)

    # Anti-glare deck cleanly forward of Main instrument panel (panel_y=1.545, rear=1.554) and above top bezel row
    # (cy >= 1.560, zs >= 0.916) so ZERO glare-deck geometry clips through the crinkle panel face!
    cowl_rings = []
    for cy, cw_max, zc, zs in (
        (1.560, 0.310, 0.934, 0.916),
        (1.630, 0.292, 0.940, 0.918),
        (1.705, 0.265, 0.944, 0.918),
        (1.790, 0.235, 0.946, 0.918),
        (1.865, 0.205, 0.942, 0.916),
    ):
        cw = min(cw_max, _hull_x_limit(cy, zs, 1, hull_bvh, margin=0.025, fallback=cw_max))
        row = []
        for k in range(11):
            u = -1.0 + 2.0 * k / 10.0
            x = u * cw
            z = zc - (zc - zs) * (abs(u) ** 2.2)
            h_top, _, _, _ = fuse_bvh.ray_cast(Vector((x, cy, 1.8)), Vector((0.0, 0.0, -1.0)), 2.2)
            if h_top is not None and h_top.z > 0.72:
                z = min(z, h_top.z - 0.014)
            row.append(_clamp_box_in_hull(x, cy, z, hull_bvh, margin=0.016))
        cowl_rings.append(row)
    c.skin("Forward cowl glare deck", cowl_rings, "black", thickness=0.008, smooth=True)
    # Opaque footwell ceiling shelf behind main instrument panel (Z=0.665, Y=1.54..1.87) + side closing skirts
    # Kept strictly inside inside_boxes (|X| <= 0.335, Z <= 0.72) so 0 mm skin_penetration & 0 under-deck slits!
    c.box("Footwell upper shroud", (0.0, 1.705, 0.668), (0.62, 0.32, 0.016), "frame", .002)
    for side in (-1, 1):
        c.box(f"Forward cheek baffle {'R' if side > 0 else 'L'}", (side * 0.255, 1.66, 0.54), (0.075, 0.26, 0.34), "frame", .003)
        c.box(f"Panel side closing skirt {'R' if side > 0 else 'L'}", (side * 0.312, 1.552, 0.59), (0.048, 0.024, 0.44), "frame", .002)

    # 6. Side-by-Side Pilot (X=-0.200) & Co-Pilot (X=+0.200) Armoured Bucket Seats
    for tag, sx in (("Pilot", -0.200), ("CoPilot", +0.200)):
        c.box(f"{tag} seat base frame", (sx, 0.96, 0.445), (0.31, 0.30, 0.036), "frame", .005)
        for lx in (sx - 0.12, sx + 0.12):
            c.rod(f"{tag} seat leg front", (lx, 1.07, 0.365), (lx, 1.05, 0.445), .009, "steel", 8)
            c.rod(f"{tag} seat leg rear", (lx, 0.85, 0.365), (lx, 0.87, 0.445), .009, "steel", 8)
        c.box(f"{tag} seat cushion", (sx, 0.97, 0.478), (0.29, 0.27, 0.036), "khaki_cushion", .010, smooth=True)
        c.box(f"{tag} seat armour backrest", (sx, 0.825, 0.755), (0.30, 0.016, 0.56), "armour_steel", .004, (math.radians(-7), 0, 0))
        c.box(f"{tag} seat backrest pad", (sx, 0.842, 0.745), (0.24, 0.022, 0.46), "khaki_cushion", .008, (math.radians(-7), 0, 0), smooth=True)
        c.box(f"{tag} headrest bolster", (sx, 0.858, 1.028), (0.145, 0.048, 0.078), "brown_leather", .014, smooth=True)
        for hs in (-1, 1):
            c.strip(f"{tag} harness strap {'R' if hs > 0 else 'L'}",
                    (sx + hs * 0.070, 0.855, 0.955), (sx + hs * 0.095, 0.96, 0.495), .032, .004, "webbing")

    # 7. Animated Pilot ControlColumn (X=-0.200) & Static Co-Pilot SIAI D-Wheel Yoke (X=+0.200)
    def _build_yoke_parts(prefix: str, cx: float) -> list[bpy.types.Object]:
        parts = [
            c.rod(f"{prefix} column lower", (cx, 1.32, 0.38), (cx, 1.29, 0.68), .017, "frame", 14),
            c.rod(f"{prefix} column tee", (cx, 1.29, 0.68), (cx, 1.24, 0.73), .016, "steel", 12),
            c.box(f"{prefix} yoke hub", (cx, 1.23, 0.74), (0.068, 0.032, 0.044), "black", .004),
            c.rod(f"{prefix} yoke spoke L", (cx, 1.23, 0.74), (cx - 0.125, 1.23, 0.74), .008, "alloy", 10),
            c.rod(f"{prefix} yoke spoke R", (cx, 1.23, 0.74), (cx + 0.125, 1.23, 0.74), .008, "alloy", 10),
            c.rod(f"{prefix} yoke spoke B", (cx, 1.23, 0.74), (cx, 1.23, 0.64), .008, "alloy", 10),
        ]
        # SIAI sculpted wheel rim
        rim_pts = [
            (cx + 0.128 * math.cos(math.tau * i / 20), 1.23, 0.74 + 0.105 * math.sin(math.tau * i / 20))
            for i in range(21)
        ]
        parts.append(c.tube(f"{prefix} SIAI wheel rim", rim_pts, .011, "black", 3))
        if prefix == "Pilot":
            parts.append(c.box("Breda-SAFAT 12.7mm trigger", (cx + 0.118, 1.218, 0.775), (.018, .016, .018), "red", .003))
        return parts

    c.box("Control column floor boot", (-0.200, 1.32, 0.368), (.072, .072, .036), "rubber", .002)
    c.box("CoPilot column floor boot", (+0.200, 1.32, 0.368), (.072, .072, .036), "rubber", .002)
    pilot_yoke = _build_yoke_parts("Pilot", -0.200)
    c.animated_specs.append(("ControlColumn", pilot_yoke, (-0.200, 1.32, 0.375), None))
    _build_yoke_parts("CoPilot", +0.200)

    # 8. Animated Pilot Rudder Pedals (`RudderPedalLeft`, `RudderPedalRight`) + Static Co-Pilot Pedals
    for side, pname, px in ((-1, "RudderPedalLeft", -0.310), (+1, "RudderPedalRight", -0.095)):
        p_parts = [
            c.rod(f"Rudder hanger {pname}", (px, 1.62, 0.62), (px, 1.60, 0.44), .009, "steel", 10),
            c.box(f"SIAI rudder pedal {pname}", (px, 1.595, 0.455), (.078, .016, .135), "alloy", .003),
            c.box(f"Rudder toe strap {pname}", (px, 1.580, 0.492), (.082, .022, .024), "brown_leather", .003),
        ]
        c.animated_specs.append((pname, p_parts, (px, 1.61, 0.62), None))
    for px in (+0.095, +0.310):
        c.rod("CoPilot rudder hanger", (px, 1.62, 0.62), (px, 1.60, 0.44), .008, "steel", 8)
        c.box("CoPilot rudder pedal", (px, 1.595, 0.455), (.076, .015, .130), "alloy", .003)

    # 9. Central Tri-Motor Control Pedestal (X = 0.000, Y = 1.24..1.48, Z = 0.37..0.72)
    c.box("SM79 central pedestal", (0.0, 1.36, 0.54), (0.125, 0.25, 0.35), "frame", .004)
    c.box("SM79 quadrant top plate", (0.0, 1.36, 0.720), (0.132, 0.22, 0.022), "black", .003)
    c.placard_front("ThrottleQuad", 0.0, 1.232, 0.675, 0.116, 0.028)

    # Animated 3-engine ganged ThrottleLever (3 yellow/black Italian balls: Left/Center/Right!), PropLever, MixtureLever
    th_piv = (0.0, 1.39, 0.710)
    th_parts = []
    for ox in (-0.036, 0.0, +0.036):
        th_parts.append(c.rod(f"Throttle arm {ox:+.3f}", (ox, 1.39, 0.710), (ox, 1.37, 0.805), .0045, "steel", 8))
        th_parts.append(c.knob_sculpted(f"Throttle knob {ox:+.3f}", ox, 1.368, 0.812, .012, .013, .011, "black"))
    c.animated_specs.append(("ThrottleLever", th_parts, th_piv, None))

    pr_piv = (0.0, 1.33, 0.710)
    pr_parts = []
    for ox in (-0.032, 0.0, +0.032):
        pr_parts.append(c.rod(f"Prop arm {ox:+.3f}", (ox, 1.33, 0.710), (ox, 1.32, 0.788), .0040, "steel", 8))
        pr_parts.append(c.knob_sculpted(f"Prop knob {ox:+.3f}", ox, 1.318, 0.794, .010, .010, .010, "yellow"))
    c.animated_specs.append(("PropLever", pr_parts, pr_piv, None))

    mx_piv = (0.0, 1.28, 0.710)
    mx_parts = []
    for ox in (-0.030, 0.0, +0.030):
        mx_parts.append(c.rod(f"Mix arm {ox:+.3f}", (ox, 1.28, 0.710), (ox, 1.27, 0.775), .0038, "steel", 8))
        mx_parts.append(c.knob_sculpted(f"Mix knob {ox:+.3f}", ox, 1.268, 0.780, .009, .009, .009, "red"))
    c.animated_specs.append(("MixtureLever", mx_parts, mx_piv, None))

    # Pedestal port flank: ElevatorTrimWheel, RudderTrimWheel, FlapLever & GearLever
    # side=+1 faces -X toward the port pilot seat (X = -0.200).
    c.placard_side("Trim", -0.065, 1.34, 0.645, 0.105, 0.028, +1)
    et_piv = (-0.068, 1.30, 0.565)
    before = set(c.group.objects)
    knurled_handwheel(c, "Elevator trim wheel", et_piv, (1, 0, 0), 0.058, 0.008, "black")
    c.animated_specs.append(("ElevatorTrimWheel", [o for o in c.group.objects if o not in before], et_piv, None))

    rt_piv = (-0.068, 1.39, 0.485)
    before = set(c.group.objects)
    knurled_handwheel(c, "Rudder trim wheel", rt_piv, (1, 0, 0), 0.044, 0.007, "black")
    c.animated_specs.append(("RudderTrimWheel", [o for o in c.group.objects if o not in before], rt_piv, None))

    fl_piv = (+0.068, 1.32, 0.585)
    fl_parts = [
        c.rod("Flap lever stem", fl_piv, (+0.088, 1.32, 0.665), .0048, "steel", 8),
        c.knob_sculpted("Flap lever knob", +0.090, 1.32, 0.672, .012, .012, .012, "green"),
    ]
    c.animated_specs.append(("FlapLever", fl_parts, fl_piv, None))

    gr_piv = (+0.068, 1.40, 0.585)
    gr_parts = [
        c.rod("Gear lever stem", gr_piv, (+0.088, 1.40, 0.675), .0050, "steel", 8),
        c.knob_sculpted("Gear lever knob", +0.090, 1.40, 0.682, .014, .014, .014, "red"),
    ]
    c.animated_specs.append(("GearLever", gr_parts, gr_piv, None))

    # 10. Port & Starboard Sidewall Consoles (Magneto Switches, AR.8 Radio, Torpedo Release, CO2 Fire Bottle)
    c.box("Port magneto switchboard", (-0.390, 1.12, 0.640), (0.048, 0.22, 0.11), "black", .003)
    c.placard_side("Electrical", -0.364, 1.12, 0.715, 0.135, 0.030, -1)
    for ty in (1.04, 1.08, 1.12, 1.16, 1.20):
        c.rod("Magneto toggle", (-0.364, ty, 0.640), (-0.348, ty, 0.647), .0022, "alloy", 8)

    c.box("Torpedo release control box", (-0.365, 1.34, 0.640), (0.046, 0.15, 0.095), "frame", .003)
    c.placard_side("Torpedo", -0.340, 1.34, 0.708, 0.120, 0.028, -1)
    c.knob_sculpted("Torpedo arming switch", -0.335, 1.34, 0.640, .010, .010, .010, "red")

    c.box("Starboard AR8 radio box", (+0.390, 1.12, 0.640), (0.048, 0.22, 0.13), "black", .003)
    c.placard_side("Radio", +0.364, 1.12, 0.725, 0.130, 0.030, +1)
    c.rod("CO2 fire bottle", (+0.420, 0.62, 0.42), (+0.420, 0.88, 0.42), .036, "red", 14)
    for oy in (0.68, 0.82):
        c.box("CO2 bottle saddle", (+0.420, oy, 0.390), (.078, .022, .052), "frame", .003)
    corrugated_hose(c, "CO2 manifold hose", [(+0.420, 0.88, 0.42), (+0.440, 0.96, 0.56), (+0.450, 1.06, 0.64)], .008, "rubber")


# ---------------------------------------------------------------------------
# Tri-Motor Instrument Panel & Pilot Optical Aiming Sight
# ---------------------------------------------------------------------------

def build_panel_and_sight(c: "Sm79ShowcaseCockpit") -> None:
    panel_y = 1.545
    # Sized strictly inside FuselageCenter cross-section at Y=1.545 (|X|<=0.333@Z=0.66, <=0.371@Z=0.84, <=0.358@Z=0.92)
    main_outline = [
        (-0.315, 0.665), (+0.315, 0.665),
        (+0.340, 0.835), (+0.315, 0.930),
        (-0.315, 0.930), (-0.340, 0.835),
    ]
    c.panel_plate("Main instrument panel", main_outline, panel_y, .018, "panel_stbd", "frame", .003)
    # Pilot blind-flying instrument board face (matches *Crackle* panel_materials -> facing pilot eye <= 24 deg!)
    c.panel_plate("Pilot instrument board face", [(-0.323, 0.778), (-0.108, 0.778), (-0.108, 0.928), (-0.308, 0.928), (-0.323, 0.858)],
                  panel_y - .003, .004, "panel", "frame", .002)
    c.placard_front("Type", 0.0, panel_y - .007, 0.916, 0.190, 0.028)

    # Anchor panel cleanly down to the cockpit floor pan with twin inboard stanchion legs
    for side in (-1, 1):
        c.rod(f"Panel floor stanchion {'R' if side > 0 else 'L'}", (side * 0.280, panel_y + .012, 0.365), (side * 0.280, panel_y + .012, 0.675), .010, "frame", 10)

    # --- Port Pilot Flight Group (centered around X = -0.200) ---
    # Row 1 (Z = 0.888): Airspeed (0-550 km/h), Horizon, Climb
    c.instrument("Airspeed", -0.296, panel_y - .005, 0.888, .023, "needle", flange_mat="frame")
    c.instrument("Horizon", -0.222, panel_y - .005, 0.888, .024, "horizon", flange_mat="frame")
    c.instrument("Climb", -0.148, panel_y - .005, 0.888, .023, "needle", flange_mat="frame")

    # Row 2 (Z = 0.818): Altitude + AltitudeThousands, Direction (gyro), TurnBank + SlipBall
    c.instrument("Altitude", -0.296, panel_y - .005, 0.818, .023, "needle", flange_mat="frame")
    c.needle("NeedleAltitudeThousands", (-0.296, panel_y - .017, 0.818), .023 * .58, width=.0018)
    c.instrument("Direction", -0.222, panel_y - .005, 0.818, .023, "card", flange_mat="frame")
    c.instrument("TurnBank", -0.148, panel_y - .005, 0.818, .023, None, flange_mat="frame")
    c.needle("NeedleTurn", (-0.148, panel_y - .015, 0.820), .023 * .60, width=.0018)
    c.box("Slip inclinometer housing", (-0.148, panel_y - .014, 0.803), (.034, .007, .010), "black", .002)
    c.rod("Slip glass tube", (-0.161, panel_y - .018, 0.803), (-0.135, panel_y - .018, 0.803), .0030, "sight_glass", 12)
    c.live.append(c.knob_sculpted("SlipBall", -0.148, panel_y - .019, 0.803, .0030, .0030, .0030, "ink"))

    # Row 3 (Z = 0.742): Gear Lamps, Flap indicator, Fuel (3,450 L)
    c.box("Gear indicator housing", (-0.294, panel_y - .006, 0.742), (.066, .012, .054), "black", .002)
    c.placard_front("Gear", -0.294, panel_y - .013, 0.760, 0.052, 0.015)
    for gx, gz, gname, gmat in (
        (-0.294, 0.744, "GearUp", "red"),
        (-0.310, 0.728, "GearDownLeft", "green"),
        (-0.278, 0.728, "GearDownRight", "green"),
    ):
        c.disk("Gear lamp bezel", (gx, panel_y - .014, gz), .0054, .005, "steel", 12, (0, 1, 0))
        c.live.append(c.disk(gname, (gx, panel_y - .017, gz), .0040, .004, gmat, 12, (0, 1, 0)))
    c.instrument("Flap", -0.222, panel_y - .005, 0.742, .022, "needle", flange_mat="frame")
    c.instrument("Fuel", -0.148, panel_y - .005, 0.742, .022, "needle", flange_mat="frame")

    # --- Central 3x Alfa Romeo 126 RC.34 Engine Matrix (1=Centre, 2=Left, 3=Right) ---
    for idx, ex in ((1, -0.058), (2, +0.010), (3, +0.078)):
        c.instrument(f"Rpm{idx}", ex, panel_y - .005, 0.876, .022, "needle", flange_mat="frame")
        c.instrument(f"Boost{idx}", ex, panel_y - .005, 0.812, .022, "needle", flange_mat="frame")
        c.instrument(f"OilTemp{idx}", ex, panel_y - .005, 0.746, .022, "needle", flange_mat="frame")

    # --- Starboard Co-Pilot, Clock, Compass & 3-Axis Trim Bank ---
    c.instrument("Clock", +0.172, panel_y - .004, 0.876, .021, None, flange_mat="frame")
    c.instrument("Compass", +0.252, panel_y - .004, 0.876, .023, "card", flange_mat="frame")
    c.live[-1].name = "CompassCard"
    c.live[-1].data.name = "CompassCard"
    c.instrument("PitchTrim", +0.172, panel_y - .004, 0.812, .021, "needle", flange_mat="frame")
    c.instrument("RollTrim", +0.252, panel_y - .004, 0.812, .021, "needle", flange_mat="frame")
    c.instrument("YawTrim", +0.172, panel_y - .004, 0.746, .021, "needle", flange_mat="frame")
    c.instrument("HydroPressure", +0.252, panel_y - .004, 0.746, .021, None, flange_mat="frame")

    # --- Pilot Optical Forward Aiming Sight (for fixed 12.7 mm dorsal gun & torpedo aiming) ---
    eye = pilot_eye_blender(CARD_AUDIT_ID)  # (-0.200, 1.040, 1.075)
    sx = eye.x
    sy = 1.472
    c.box("San Giorgio sight base", (sx, 1.532, 0.946), (.058, .112, .016), "frame", .003)
    c.box("San Giorgio sight column", (sx, sy + 0.015, 0.988), (.036, .048, .088), "frame", .003)
    c.box("San Giorgio optical body", (sx, sy + 0.010, 1.018), (.054, .092, .036), "black", .004)
    c.disk("San Giorgio lens collar", (sx, sy - 0.002, 1.038), .020, .010, "steel", 18, (0, 0, 1))
    hw, hh = 0.032, 0.028
    d_y = hh * 0.7071
    d_z = hh * 0.7071
    refl_corners = [
        (sx - hw, sy - d_y, eye.z - d_z),
        (sx + hw, sy - d_y, eye.z - d_z),
        (sx + hw, sy + d_y, eye.z + d_z),
        (sx - hw, sy + d_y, eye.z + d_z),
    ]
    c.pane("ReflectorPane", refl_corners)
    c.box("San Giorgio combiner saddle", (sx, sy - 0.012, eye.z - d_z - 0.010), (.066, .014, .012), "black", .002)
    for side in (-1, 1):
        sfx = "R" if side > 0 else "L"
        ev, ef = corner_ear(
            refl_corners[0], refl_corners[1], refl_corners[3], side, 0.0030,
            0.0005, 0.0032, 0.006, 0.013, 0.0026, 0.0020, 0.0020,
        )
        c.mesh(f"San Giorgio ear {sfx}", ev, ef, "black", smooth=False)
        ear_pt = (sx + side * hw, sy - d_y, eye.z - d_z)
        c.rod(f"San Giorgio fork {sfx}", (sx + side * 0.024, sy + 0.004, 1.034), ear_pt, .0036, "black", 10)


# ---------------------------------------------------------------------------
# Conforming Multi-Pane Flight-Deck Glazing & Inner Structural Window Frames
# ---------------------------------------------------------------------------

def _extract_canopy_glazing_mesh(exterior: Path) -> tuple[list, list, list, list, list, list, list]:
    """Extract exact exterior `Canopy` triangles (ArmourPane/HoodPane), exact per-pane boundary loops,
    and opaque `FuselageCenter` flight-deck surround liner (NEVER copying opaque WindscreenFrame caps!)."""
    from collections import Counter, deque
    import bmesh
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=str(exterior.resolve()))
    can_obj = bpy.data.objects.get("Canopy")
    if can_obj is None:
        raise RuntimeError(f"Missing Canopy mesh in {exterior}")
    can_obj.data.calc_loop_triangles()
    mw = can_obj.matrix_world
    verts = [mw @ v.co for v in can_obj.data.vertices]
    tris = [tuple(t.vertices) for t in can_obj.data.loop_triangles]

    # Weld vertices by quantized millimetres so per-pane connected components & closed boundary loops are exact
    qmap: dict[tuple[int, int, int], int] = {}
    qverts: list[Vector] = []
    v_to_q: list[int] = []
    for v in verts:
        key = (round(v.x * 1000), round(v.y * 1000), round(v.z * 1000))
        qi = qmap.get(key)
        if qi is None:
            qi = len(qverts)
            qmap[key] = qi
            qverts.append(v.copy())
        v_to_q.append(qi)
    qtris = [(v_to_q[a], v_to_q[b], v_to_q[d]) for a, b, d in tris]

    adj: list[list[int]] = [[] for _ in range(len(qverts))]
    for a, b, d in qtris:
        adj[a].extend([b, d]); adj[b].extend([a, d]); adj[d].extend([a, b])
    vis = [False] * len(qverts)
    is_armour_q = [False] * len(qverts)
    pane_loops: list[tuple[str, list[Vector]]] = []
    for i in range(len(qverts)):
        if vis[i]:
            continue
        q = deque([i]); vis[i] = True; comp = set()
        while q:
            u = q.popleft(); comp.add(u)
            for w in adj[u]:
                if not vis[w]:
                    vis[w] = True; q.append(w)
        cpts = [qverts[u] for u in comp]
        min_z = min(p.z for p in cpts)
        mean_x = sum(p.x for p in cpts) / len(cpts)
        mean_y = sum(p.y for p in cpts) / len(cpts)
        sfx = "R" if mean_x > 0 else "L"
        if min_z > 0.94:
            for u in comp:
                is_armour_q[u] = True
            label = f"Ws{sfx}"
        elif mean_y > 1.27:
            label = f"Cheek{sfx}"
        else:
            label = f"Side{sfx}"

        # Trace exact closed boundary loop of this pane
        ec: Counter[tuple[int, int]] = Counter()
        for a, b, d in qtris:
            if a in comp:
                for u, v in ((a, b), (b, d), (d, a)):
                    ec[(min(u, v), max(u, v))] += 1
        badj: dict[int, list[int]] = {}
        for (u, v), cnt in ec.items():
            if cnt == 1:
                badj.setdefault(u, []).append(v)
                badj.setdefault(v, []).append(u)
        if badj:
            start = min(badj.keys(), key=lambda u: qverts[u].z)
            loop_ids = [start]
            cur = start
            prev = -1
            while True:
                nxts = [w for w in badj.get(cur, []) if w != prev]
                if not nxts:
                    break
                nxt = nxts[0]
                if nxt == start:
                    break
                loop_ids.append(nxt)
                prev, cur = cur, nxt
            pane_loops.append((label, [qverts[u] for u in loop_ids]))

    def _pack(want_armour: bool):
        vmap: dict[int, int] = {}
        out_v: list[tuple[float, float, float]] = []
        out_f: list[tuple[int, int, int]] = []
        center = Vector((0.0, 1.15, 0.92))
        for tri in tris:
            if is_armour_q[v_to_q[tri[0]]] != want_armour:
                continue
            fidx = []
            for vi in tri:
                ni = vmap.get(vi)
                if ni is None:
                    ni = len(out_v)
                    vmap[vi] = ni
                    p = verts[vi]
                    inw = (center - p).normalized()
                    out_v.append(tuple(p + inw * 0.0040))
                fidx.append(ni)
            out_f.append(tuple(fidx))
        return out_v, out_f

    av, af = _pack(True)
    hv, hf = _pack(False)

    # Extract ONLY flight-deck FuselageCenter window-surround skin inset 5.5 mm inward,
    # plane-bisected cleanly along y=0.86..1.84 and z>=0.84, AND trimmed strictly outside
    # all 6 Canopy glass panes so ZERO raw sawtooth triangles ever jut into any window aperture!
    lv: list[tuple[float, float, float]] = []
    lf: list[tuple[int, int, int]] = []
    center = Vector((0.0, 1.15, 0.92))
    bm_can = bmesh.new()
    bm_can.from_mesh(can_obj.data)
    bm_can.transform(can_obj.matrix_world)
    can_bvh = BVHTree.FromBMesh(bm_can)
    bm_can.free()

    o = bpy.data.objects.get("FuselageCenter")
    if o is not None:
        bm_l = bmesh.new()
        bm_l.from_mesh(o.data)
        bm_l.transform(o.matrix_world)
        for p_co, p_no in (
            ((0.0, 0.86, 0.0), (0.0, -1.0, 0.0)),   # drop aft of y=0.86 (covered by smooth aft cheeks & roof)
            ((0.0, 1.84, 0.0), (0.0, +1.0, 0.0)),   # drop fwd of y=1.84 (covered by forward glare deck)
            ((0.0, 0.0, 0.84), (0.0, 0.0, -1.0)),   # drop below z=0.84 (covered by smooth lower cabin walls)
            ((0.0, 0.0, 1.38), (0.0, 0.0, +1.0)),   # drop above z=1.38 (covered by gobbo roof)
        ):
            geom = bm_l.verts[:] + bm_l.edges[:] + bm_l.faces[:]
            if geom:
                bmesh.ops.bisect_plane(
                    bm_l, geom=geom, plane_co=p_co, plane_no=p_no,
                    clear_outer=True, clear_inner=False,
                )
        # Plane-bisect center windscreen spine cleanly along x = +-0.082 (matching Inner WsL/R inner rails)
        # so the central mullion has razor-straight edges with ZERO triangular notches!
        for px in (-0.082, +0.082):
            sp_faces = [
                f for f in bm_l.faces
                if 1.32 <= f.calc_center_median().y <= 1.84
                and abs(f.calc_center_median().x) < 0.24
                and 0.90 <= f.calc_center_median().z <= 1.28
            ]
            if sp_faces:
                sp_verts = list({v for f in sp_faces for v in f.verts})
                sp_edges = list({e for f in sp_faces for e in f.edges})
                bmesh.ops.bisect_plane(
                    bm_l, geom=sp_faces + sp_edges + sp_verts,
                    plane_co=(px, 0.0, 0.0), plane_no=(1.0, 0.0, 0.0),
                    clear_outer=False, clear_inner=False,
                )
        # Drop any raw FuselageCenter triangle whose centroid encroaches into the glass pane openings!
        near_glass = []
        for f in bm_l.faces:
            c3 = f.calc_center_median()
            loc, _, _, dist = can_bvh.find_nearest(c3, 0.012)
            if loc is not None and dist < 0.012:
                near_glass.append(f)
        if near_glass:
            bmesh.ops.delete(bm_l, geom=near_glass, context="FACES")
            bmesh.ops.delete(bm_l, geom=[v for v in bm_l.verts if not v.link_faces], context="VERTS")
        bmesh.ops.triangulate(bm_l, faces=bm_l.faces[:])
        bm_l.verts.index_update()
        for v in bm_l.verts:
            p = v.co
            inw = (center - p).normalized()
            lv.append(tuple(p + inw * 0.0055))
        for f in bm_l.faces:
            if len(f.verts) == 3:
                lf.append((f.verts[0].index, f.verts[1].index, f.verts[2].index))
        bm_l.free()
    return av, af, hv, hf, lv, lf, pane_loops


def build_windscreen_and_frames(c: "Sm79ShowcaseCockpit", ext: dict, canopy_data: tuple) -> None:
    av, af, hv, hf, lv, lf, pane_loops = canopy_data

    # 1. Exact conforming interior glazing inset 4.0 mm inside exterior `Canopy` (<= 4.5 mm glazing_fit!)
    for name, verts, faces in (("ArmourPane", av, af), ("HoodPane", hv, hf)):
        obj = c.mesh(name, verts, faces, "glass", smooth=False)
        uv = obj.data.uv_layers.new().data
        for li in range(len(uv)):
            uv[li].uv = (float(li % 2), float((li // 2) % 2))
        c.live.append(obj)

    # 1b. Exact plane-bisected opaque interior window-surround liner from hollow FuselageCenter +
    # smooth center spine backing strip strictly between Inner WsL/R rails (closes every spine notch cleanly!).
    if lv and lf:
        liner_obj = c.mesh("Window surround cabin liner", lv, lf, "paint", smooth=True, split_deg=42.0)
        mod = liner_obj.modifiers.new("LinerDepth", "SOLIDIFY")
        mod.thickness, mod.offset = 0.0025, -1.0

    # Narrow backing strip spanning |X| <= 0.086 directly behind Inner WsL/R inner rails (0 mm exterior poke!)
    hull_bvh = ext["hull_bvh"]
    spine_rings = []
    for sy, sz, hw in (
        (1.825, 0.962, 0.092),
        (1.780, 1.014, 0.086),
        (1.700, 1.088, 0.084),
        (1.600, 1.162, 0.086),
        (1.520, 1.210, 0.096),
        (1.460, 1.242, 0.118),
    ):
        row = []
        for k in range(5):
            u = -1.0 + 2.0 * k / 4.0
            px = u * hw
            pz = sz - 0.004 * (1.0 - u * u)
            row.append(_clamp_box_in_hull(px, sy, pz, hull_bvh, margin=0.006))
        spine_rings.append(row)
    c.skin("Center windscreen spine backing", spine_rings, "paint", thickness=0.004, smooth=True)

    # 2. Inner structural Grigio Azzurro frames traced strictly along each of the 6 real Canopy pane boundary loops!
    bar_prof = [
        (-0.010, 0.000), (0.010, 0.000),
        (0.011, 0.003), (0.010, 0.011),
        (0.006, 0.013), (-0.006, 0.013),
        (-0.010, 0.011), (-0.011, 0.003),
    ]
    light_prof = [(u * 0.85, v * 0.85) for u, v in bar_prof]
    center = Vector((0.0, 1.15, 0.92))

    def _split_pca_halves(pts_in: list[tuple[float, float, float]]) -> tuple[list, list]:
        import numpy as np
        arr = np.asarray(pts_in, dtype=np.float64)
        c0 = arr - arr.mean(axis=0)
        axis = np.linalg.eigh(c0.T @ c0)[1][:, 2]
        along = c0 @ axis
        i0 = int(np.argmin(along))
        rot = pts_in[i0:] + pts_in[:i0]
        arr_r = np.asarray(rot, dtype=np.float64)
        along_r = (arr_r - arr_r.mean(axis=0)) @ axis
        i1 = int(np.argmax(along_r))
        return rot[:i1 + 1], rot[i1:] + [rot[0]]

    # Pre-compute inset loops keyed by label so CheekL/R can join cleanly onto WsL/R outer border
    inset_by_label: dict[str, list[Vector]] = {}
    for label, loop_pts in pane_loops:
        if len(loop_pts) >= 6:
            inset_by_label[label] = [p + (center - p).normalized() * 0.0055 for p in loop_pts]

    shadows = []
    bars = []
    for label, inset_vecs in inset_by_label.items():
        pane_ctr = sum(inset_vecs, Vector((0, 0, 0))) / len(inset_vecs)
        inw_dir = (center - pane_ctr).normalized()
        if label.startswith("Cheek"):
            # Trim buried upper-inboard Cheek flange (|x| < 0.295) tucked behind Ws so zero bar crosses pilot sightline;
            # anchor both cut ends cleanly onto the adjacent Ws outer perimeter frame!
            sfx = label[-1]
            ws_vecs = inset_by_label.get(f"Ws{sfx}", [])
            n = len(inset_vecs)
            keep = [abs(p.x) >= 0.295 for p in inset_vecs]
            # Find longest contiguous True run around the cyclic loop
            best_run: list[int] = []
            for start_i in range(n):
                if keep[start_i] and not keep[(start_i - 1) % n]:
                    run = []
                    cur = start_i
                    while keep[cur] and len(run) < n:
                        run.append(cur)
                        cur = (cur + 1) % n
                    if len(run) > len(best_run):
                        best_run = run
            if best_run and ws_vecs:
                arc = [inset_vecs[k] for k in best_run]
                p_start = min(ws_vecs, key=lambda q: (q - arc[0]).length_squared)
                p_end = min(ws_vecs, key=lambda q: (q - arc[-1]).length_squared)
                full_arc = [tuple(p_start)] + [tuple(p) for p in arc] + [tuple(p_end)]
                # Split into 2 segments meeting at midpoint so bar_ends checks both ends against Ws & sibling
                mid = len(full_arc) // 2
                bars.append((f"Inner {label}Aft", full_arc[:mid + 1], light_prof, inw_dir))
                bars.append((f"Inner {label}Fwd", full_arc[mid:], light_prof, inw_dir))
            continue

        pts_t = [tuple(p) for p in inset_vecs]
        half_a, half_b = _split_pca_halves(pts_t)
        prof = bar_prof if label.startswith("Ws") else light_prof
        bars.append((f"Inner {label}Upper", half_a, prof, inw_dir))
        bars.append((f"Inner {label}Lower", half_b, prof, inw_dir))

    for name, pts, prof, inw_dir in bars:
        c.swept_section(
            name, pts, prof, lambda _p, d=inw_dir: d,
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6),
        )
        shadows.append(c.tube(f"{name} shadow", pts, .0042, "frame", 3))
        if "Ws" in name:
            rivet_polyline(c, f"{name} rivet", pts, lambda _p, d=inw_dir: d, .012, every=4, radius=.0013, skip_ends=1)

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


def build_shadow_proxy(c: "Sm79ShowcaseCockpit") -> None:
    rings = []
    for y in (0.38, 0.88, 1.38, 1.84):
        rings.append([
            (0.42, y, 0.78), (0.44, y, 0.56), (0.42, y, 0.36),
            (-0.42, y, 0.36), (-0.44, y, 0.56), (-0.42, y, 0.78),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [(-0.40, 0.660), (+0.40, 0.660), (+0.34, 0.930), (-0.34, 0.930)], 1.556, .012, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [(-0.38, 0.36), (+0.38, 0.36), (+0.32, 1.24), (-0.32, 1.24)], 0.360, .014, "frame", 0))


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    canopy_data = _extract_canopy_glazing_mesh(exterior)
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="sm79_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "sm79_cockpit_atlas.png")
        subprocess.run(["python3", __file__, "--gen-maps-dir", str(tmp_dir), "--atlas-out", atlas_path], check=True)
        surface_maps = {
            k: (str(tmp_dir / f"{k}_alb.png"), str(tmp_dir / f"{k}_nrm.png"), str(tmp_dir / f"{k}_orm.png"))
            for k in ("crinkle", "metal", "frame", "steel", "rubber")
        }
        c = Sm79ShowcaseCockpit(atlas_path, surface_maps)
        build_flight_deck_and_controls(c, ext)
        build_windscreen_and_frames(c, ext, canopy_data)
        build_panel_and_sight(c)
        build_shadow_proxy(c)
        c.export(output)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_sm79_atlas(gargs.atlas_out)
        generate_sm79_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None)
    parser.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/sm79/model/sm79_lod0.glb"))
    parser.add_argument("--output", type=Path, default=Path("game/assets/aircraft/sm79/model/sm79_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
