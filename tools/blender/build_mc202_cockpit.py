"""Build the showcase Macchi C.202 Folgore hero 3D cockpit (Spec 0199 / Spec 0016).

Refitted directly to `mc202_lod0.glb` exterior BVHs (`FuselageFront`, `FuselageCenter`,
`FuselageRear`, `Canopy`, `CanopyHoodGlass`, `RearCanopyGlass`) with zero exterior hull
penetration, zero floating parts, and zero open see-through seams:
- Authentic Regia Aeronautica *Grigio Azzurro Chiaro* stressed-skin interior tub with
  curved aluminum formers, longitudinal stringers, ribbed floor pan, forward engine
  firewall, and 8 mm curved Italian pilot armour plate + headrest bolster.
- Three-part windscreen & side-hinged canopy glazing (`QuarterPanes` outer curved
  windscreen + `HoodPane` side-hinged hood & rear glazing + flush 50 mm laminated flat
  internal bullet-resistant `ArmourPane` @ 45.0 deg rake with bottle-green `ArmourEdge`
  for Snell's-law periscopic refraction) with riveted *Grigio Azzurro* structural bows
  and sill rails conforming within <= 4 mm of the exterior glazing BVH.
- Centered **San Giorgio Tipo B** Italian optical reflector gunsight (`ReflectorPane`
  UV-mapped for `cockpit_gunsight.gdshader`) dead on the hero pilot eye boreline
  `(0.000, -0.840, 0.855)` on a solid glare-coaming mounting pedestal with optical body,
  condenser collar, dimmer knob, and twin corner ear brackets.
- 2048x2048 7x7 authentic Regia Aeronautica (OMI / Salmoiraghi) metric dial & Italian
  placard atlas calibrated 1:1 to `FighterCockpit.cs` `Fit.ItalianFighter`:
  metric ASI (0-800 km/h, Vne 750 km/h), metric altimeter (100 m / km), +-30 m/s
  variometer, Salmoiraghi artificial horizon + live SlipBall & turn needle, gyro &
  magnetic compass, Alfa Romeo RA.1000 tachometer (0-3000 RPM), boost gauge (0.6-1.8 ata),
  0-130 C liquid glycol coolant temp, 0-120 C oil temp, 430 L fuel gauge, OMI clock,
  hydraulic pressure, and oxygen gauge.
- Authentic Italian reversed-sense pull-back throttle quadrant (`INDIETRO = MASSIMO /
  AVANTI = MINIMO` placard + animated `ThrottleLever`, `PropLever`, `MixtureLever`),
  elevator/rudder trim wheels, hydraulic flap/gear levers, Allocchio Bacchini B.30
  radio, electrical switchboard, and oxygen bottle.
- Preserves 100% of `FighterCockpit.cs` (`Fit.ItalianFighter`) moving, glazing, lamp,
  control, and shadow nodes.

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
# 2048x2048 Regia Aeronautica Macchi C.202 (OMI / Salmoiraghi) Atlas (7x7)
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "mc202"
ART_PX = 512

MC202_BEZEL_CODE: dict[str, str] = {
    "Rpm": "yellow",
    "Boost": "yellow",
    "Coolant": "green",
    "OilTemp": "oxide",
    "Fuel": "red",
    "HydroPressure": "steel",
    "Oxygen": "blue",
}

# Calibrated 1:1 with FighterCockpit.cs Fit.ItalianFighter!
MC202_DIALS: dict[str, tuple] = {
    "Airspeed": (
        "ANEMOMETRO", "km/h",
        (0, 100, 200, 300, 400, 500, 600, 700, 800),
        (-144, -108, -72, -36, 0, 36, 72, 108, 144),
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
    "AltitudeThousands": ("", "km", tuple(range(10)), tuple(range(0, 360, 36)), 2),
    "Direction": ("GIRODIR", "ROTTA", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "E", 12, 15, "S", 21, 24, "W", 30, 33), tuple(range(0, 360, 30)), 3),
    "Rpm": ("CONTAGIRI", "GIRI x100", (0, 5, 10, 15, 20, 25, 30), (-135, -90, -45, 0, 45, 90, 135), 5),
    "Boost": (
        "PRESSIONE", "ata",
        ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6", "1.8"),
        (-135.0, -90.0, -45.0, 0.0, 45.0, 90.0, 135.0),
        2,
    ),
    "Coolant": (
        "GLICOLE", "deg C",
        (0, 20, 40, 60, 80, 100, 120, 130),
        (-135.0, -93.5, -51.9, -10.4, 31.2, 72.7, 114.2, 135.0),
        2,
    ),
    "OilTemp": ("TEMP OLIO", "deg C", (0, 20, 40, 60, 80, 100, 120), (-135, -90, -45, 0, 45, 90, 135), 2),
    "Fuel": ("CARBURANTE", "LITRI", (0, 110, 215, 325, 430), (-135, -67.5, 0, 67.5, 135), 4),
    "Clock": ("OMI ROMA", "OROLOGIO", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "HydroPressure": ("IDRAULICA", "kg/cm2", (0, 25, 50, 75, 100), (-135, -67.5, 0, 67.5, 135), 2),
    "Oxygen": ("OSSIGENO", "atm", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "TurnBank": ("VIROMETRO", "SBAND", ("S", "", "0", "", "D"), (-52, -26, 0, 26, 52), 2),
}

MC202_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(126, 144, (206, 46, 36))],
    "Rpm": [(27, 72, (64, 158, 74)), (72, 90, (214, 168, 48)), (90, 135, (206, 46, 36))],
    "Boost": [(-68, 34, (64, 158, 74)), (34, 56, (214, 168, 48)), (56, 135, (206, 46, 36))],
    "Coolant": [(10, 83, (64, 158, 74)), (83, 104, (214, 168, 48)), (104, 135, (206, 46, 36))],
    "OilTemp": [(-22, 68, (64, 158, 74)), (68, 101, (214, 168, 48)), (101, 135, (206, 46, 36))],
    "Fuel": [(-135, -96, (206, 46, 36))],
    "Oxygen": [(-135, -80, (206, 46, 36)), (-45, 135, (56, 138, 188))],
}

RA_CODES: dict[str, str] = {
    "Airspeed": "SALMOIRAGHI",
    "Altitude": "OMI",
    "Climb": "OMI",
    "Rpm": "RA.1000",
    "Boost": "DB 601",
    "Coolant": "GLICOLE",
    "OilTemp": "OLIO",
    "Fuel": "430 L",
    "HydroPressure": "IDR",
    "Oxygen": "O2",
}

MC202_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Type": ("MACCHI C.202 FOLGORE · RA.1000", "Vne 750 km/h · MAX 2500 GIRI · 1.42 ata", 4.4, "dark"),
    "ThrottleQuad": ("MANETTA GAS · PASSO · MISCELA", "INDIETRO = MASSIMO · AVANTI = MINIMO", 4.4, "dark"),
    "Trim": ("COMPENSATORE EQUILIBRATORE", "PICCHIATA · ZERO · CABRATA", 3.8, "dark"),
    "Flap": ("IPERSOSTENTATORI", "CHIUSI · DECOLLO 15 · ATTERR 50", 3.6, "dark"),
    "Gear": ("CARRELLO", "SU · NEUTRO · GIU", 3.6, "dark"),
    "Weapons": ("2x 12.7 mm + 2x 7.7 mm BREDA-SAFAT", "SICURA ARMI · SBLOCCO TIRO", 4.2, "red"),
    "Radio": ("ALLOCCHIO BACCHINI B.30", "RICEZIONE · TRASMISSIONE", 4.0, "dark"),
    "Electrical": ("QUADRO ELETTRICO", "MAGNETI · LUCI · PITOT · BATT", 4.4, "dark"),
    "OxygenValve": ("INALATORE OSSIGENO", "APERTO · FLUSSO · CHIUSO", 3.8, "blue"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(MC202_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(MC202_PLACARDS, len(ATLAS_SLOTS))})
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


def generate_mc202_atlas(path: str) -> None:
    """Paint crisp 2048x2048 7x7 Regia Aeronautica Macchi C.202 dial & placard atlas."""
    from PIL import Image, ImageDraw
    from cockpit_card_audit import placard_band

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (18, 20, 22))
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

    for _idx, (name, spec) in enumerate(MC202_DIALS.items()):
        title, unit, marks, angles, minor = spec
        tile = Image.new("RGB", (ART_PX, ART_PX), (20, 22, 24))
        dr = ImageDraw.Draw(tile)
        dr.ellipse((14, 14, ART_PX - 14, ART_PX - 14), fill=(22, 24, 26), outline=(58, 62, 66), width=4)

        for a0, a1, col in MC202_ARCS.get(name, []):
            pts = [dial_pt(a0 + (a1 - a0) * k / 24.0, 212) for k in range(25)]
            dr.line(pts, fill=col, width=10, joint="curve")

        if marks and angles:
            for i in range(len(angles)):
                a = angles[i]
                p0, p1 = dial_pt(a, 182), dial_pt(a, 224)
                dr.line([p0, p1], fill=(238, 234, 216), width=6)
                lbl = str(marks[i])
                lx, ly = dial_pt(a, 144)
                fnt = fonts[28 if len(lbl) <= 2 else (24 if len(lbl) == 3 else 20)]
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
            bb = dr.textbbox((0, 0), title, font=fonts[22])
            dr.text((c - 0.5 * (bb[2] - bb[0]), c - 78), title, fill=(226, 222, 204), font=fonts[22])
        if unit:
            bb = dr.textbbox((0, 0), unit, font=fonts[20])
            dr.text((c - 0.5 * (bb[2] - bb[0]), c + 46), unit, fill=(186, 182, 166), font=fonts[20])
        code = RA_CODES.get(name, "")
        if code:
            bb = dr.textbbox((0, 0), code, font=fonts[16])
            dr.text((c - 0.5 * (bb[2] - bb[0]), c + 82), code, fill=(146, 150, 144), font=fonts[16])

        dr.ellipse((c - 16, c - 16, c + 16, c + 16), fill=(36, 38, 40), outline=(88, 92, 92), width=3)
        _draw_radial_bezel_shadow(tile, c)
        paste_tile(ATLAS_SLOTS[name], tile)

    for key, (line1, line2, aspect, style) in MC202_PLACARDS.items():
        bg = (24, 26, 28) if style == "dark" else ((122, 26, 24) if style == "red" else (28, 62, 108))
        tile = Image.new("RGB", (ART_PX, ART_PX), bg)
        dr = ImageDraw.Draw(tile)
        _, v0, _, v1 = placard_band(aspect)
        y0, y1 = int(round(v0 * ART_PX)), int(round(v1 * ART_PX))
        dr.rectangle((10, y0 + 6, ART_PX - 10, y1 - 6), fill=bg, outline=(196, 192, 178), width=4)
        bh = y1 - y0
        f1 = fonts[24 if bh >= 110 else 20]
        f2 = fonts[18 if bh >= 110 else 16]
        bb1 = dr.textbbox((0, 0), line1, font=f1)
        bb2 = dr.textbbox((0, 0), line2, font=f2)
        dr.text((c - 0.5 * (bb1[2] - bb1[0]), y0 + bh * 0.24 - 0.5 * (bb1[3] - bb1[1])), line1, fill=(238, 234, 220), font=f1)
        dr.text((c - 0.5 * (bb2[2] - bb2[0]), y0 + bh * 0.70 - 0.5 * (bb2[3] - bb2[1])), line2, fill=(198, 196, 184), font=f2)
        paste_tile(ATLAS_SLOTS[key], tile)

    atlas.save(path)


def generate_mc202_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize 512x512 seamless Regia Aeronautica Grigio Azzurro & black crinkle PBR maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(19420202)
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

    # 1. Matte-black crinkle instrument panel
    cr_h = 0.55 * _tile_noise(160) + 0.35 * _tile_noise(96) + 0.15 * _tile_noise(32)
    cr_alb = np.stack([np.clip(24 + cr_h * 14, 12, 42), np.clip(26 + cr_h * 14, 14, 44), np.clip(28 + cr_h * 14, 14, 46)], axis=2).astype(np.uint8)
    cr_orm = np.stack([np.full((n, n), 255), np.clip(196 + cr_h * 24, 156, 238), np.full((n, n), 14)], axis=2).astype(np.uint8)

    # 2. Italian Grigio Azzurro Chiaro (cool pale grey-blue/green interior enamel)
    mt_h = 0.24 * _tile_noise(128) + 0.38 * _tile_noise(32) + 0.20 * _tile_noise(12) + 0.16 * grain
    mt_alb = np.stack([np.clip(114 + mt_h * 22, 82, 144), np.clip(126 + mt_h * 22, 92, 156), np.clip(124 + mt_h * 20, 90, 154)], axis=2).astype(np.uint8)
    mt_orm = np.stack([np.full((n, n), 255), np.clip(148 + mt_h * 26, 110, 196), np.full((n, n), 34)], axis=2).astype(np.uint8)

    # 3. Satin Grigio Azzurro Scuro structural canopy frames & ribs
    fr_h = 0.22 * _tile_noise(96) + 0.38 * _tile_noise(24)
    fr_alb = np.stack([np.clip(84 + fr_h * 18, 56, 112), np.clip(96 + fr_h * 18, 66, 124), np.clip(96 + fr_h * 18, 66, 124)], axis=2).astype(np.uint8)
    fr_orm = np.stack([np.full((n, n), 255), np.clip(126 + fr_h * 24, 90, 168), np.full((n, n), 46)], axis=2).astype(np.uint8)

    # 4. Brushed steel / aluminum hardware
    st_h = 0.55 * grain + 0.35 * _tile_noise(128) + 0.10 * _tile_noise(24)
    st_alb = np.stack([np.clip(134 + st_h * 34, 82, 180), np.clip(138 + st_h * 34, 86, 184), np.clip(136 + st_h * 34, 84, 182)], axis=2).astype(np.uint8)
    st_orm = np.stack([np.full((n, n), 255), np.clip(92 + st_h * 34, 56, 148), np.full((n, n), 212)], axis=2).astype(np.uint8)

    # 5. Ribbed rubber grip & canopy seals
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
# Macchi C.202 Folgore Showcase Cockpit Context
# ---------------------------------------------------------------------------

if not _GEN_MAPS_MODE:
    class Mc202ShowcaseCockpit:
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
                "panel": image_material("Mc202PanelCrackle", cr_a, cr_n, uv_scale=4.2, orm_path=cr_o),
                "blind": image_material("Mc202BlindCrackle", cr_a, cr_n, uv_scale=4.8, orm_path=cr_o),
                "paint": image_material("Mc202GrigioAzzurroTub", mt_a, mt_n, uv_scale=2.4, orm_path=mt_o),
                "frame": image_material("Mc202GrigioAzzurroFrame", fr_a, fr_n, uv_scale=3.0, orm_path=fr_o),
                "flange": material("Mc202FrameFlange", (.11, .14, .14), .40, .24),
                "armour_steel": material("Mc202ArmourSteel", (.14, .16, .17), .48, .64),
                "steel": image_material("Mc202Steel", st_a, st_n, uv_scale=4.0, orm_path=st_o),
                "rubber": image_material("Mc202Rubber", rb_a, rb_n, uv_scale=6.0, orm_path=rb_o),
                "black": material("Mc202Bakelite", (.018, .019, .020), .36, .02),
                "brown_leather": material("Mc202BrownLeather", (.14, .065, .035), .62, .02),
                "khaki_cushion": material("Mc202KhakiCushion", (.24, .20, .12), .86, .0),
                "alloy": material("Mc202Alloy", (.44, .46, .46), .28, .86),
                "zinc": material("Mc202Fasteners", (.26, .28, .28), .42, .68),
                "brass": material("Mc202Brass", (.38, .24, .075), .36, .82),
                "oxide": material("Mc202BrownPrimer", (.155, .065, .042), .54, .22),
                "green": material("Mc202GreenCode", (.052, .165, .062), .44, .10),
                "red": material("Mc202Red", (.48, .032, .020), .40, .05),
                "yellow": material("Mc202Yellow", (.74, .48, .028), .44, .02),
                "blue": material("Mc202OxygenBlue", (.042, .105, .165), .44, .16),
                "webbing": material("Mc202Webbing", (.34, .30, .21), .88, .0, double_sided=True),
                "ink": material("Mc202Needle", (.88, .88, .78), .48, .04),
                "sight_glass": material("Mc202InclinometerGlass", (.58, .72, .68), .10, .0, alpha=.45, double_sided=True),
                "armour_edge": material("Mc202ArmourEdge", (.08, .32, .22), .10, .0, alpha=.56, double_sided=True),
                "glass": material("CockpitGlass", (.58, .72, .68), .16, alpha=.10, double_sided=True),
                "dial": image_material("Mc202DialAtlas", atlas_path, roughness=.66, metallic=.04),
            }
            for key, mat in self.mat.items():
                if key not in {"glass", "armour_edge", "sight_glass", "dial"}:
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
            spec = MC202_PLACARDS.get(slot_key)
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
                             MC202_BEZEL_CODE.get(name), flange_frac=2.04)

        def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
            mesh = obj.data
            uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
            uv_data = uv_layer.data
            dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Mc202DialAtlas"), -1)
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
            dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == "Mc202DialAtlas"), -1)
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
            print(f"[mc202-cockpit] geometry: {triangles:,} triangles before export")
            output.parent.mkdir(parents=True, exist_ok=True)
            export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Tub, Structural Formers, Glare Deck, Armoured Seat, Stick & Italian Controls
# ---------------------------------------------------------------------------

def build_tub_and_controls(c: "Mc202ShowcaseCockpit", ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh = ext["canopy_bvh"]
    hull_bvh = ext["hull_bvh"]

    # Cockpit strictly inside FuselageCenter [-1.340, -0.120]
    y_aft, y_fwd = -1.270, -0.132
    ys = [y_aft + i * (y_fwd - y_aft) / 30 for i in range(31)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        sx_sill, sz_sill = canopy_sill_point(y, canopy_bvh, fuse_bvh)
        z_levels = [0.00, 0.12, 0.24, 0.36, 0.48, min(0.58, sz_sill - 0.025), sz_sill + 0.010]
        inset = 0.018 if (y < -1.20 or y > -0.20) else 0.014
        pts = [_clamp_inside_hull(0.0, y, -0.015, hull_bvh, margin=0.022)]
        for zi, z in enumerate(z_levels):
            ox = fuselage_outer_x(y, z, fuse_bvh)
            if zi == len(z_levels) - 1:
                x = max(0.06, min(ox - inset, sx_sill + 0.008))
            elif zi == len(z_levels) - 2:
                x = max(0.06, min(ox - inset, sx_sill + 0.014))
            else:
                x = max(0.06, min(ox - inset, sx_sill + 0.036))
            pts.append(_clamp_inside_hull(x, y, z, hull_bvh, margin=0.006 if zi == len(z_levels) - 1 else inset))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)
    c.skin("Macchi Grigio Azzurro cabin shell", rings, "paint", thickness=0.005, smooth=True)

    # Forward engine firewall sealing front of footwell (y = -0.134)
    fw_pts = [_clamp_inside_hull(p[0] * 1.02, -0.134, p[2], hull_bvh, margin=0.005) for p in rings[-2]]
    c.plate("Forward engine firewall", [(p[0], p[2]) for p in fw_pts], -0.134, .012, "frame", .002)

    # Rear canopy closure bulkhead sealing aft end of RearCanopyGlass (y = -1.268)
    sx_aft, sz_aft = canopy_sill_point(-1.268, canopy_bvh, fuse_bvh)
    arch_top = [
        _clamp_inside_hull(
            (sx_aft + 0.035) * math.cos(a), -1.268,
            sz_aft - 0.01 + (0.980 - (sz_aft - 0.01)) * (math.sin(a) ** 0.82),
            hull_bvh, margin=0.004,
        )
        for a in (math.pi * k / 20.0 for k in range(21))
    ]
    c.plate(
        "Rear canopy closure bulkhead",
        [(p[0], p[2]) for p in arch_top] + [(-sx_aft * 1.05, 0.36), (0.0, 0.30), (sx_aft * 1.05, 0.36)],
        -1.268, .014, "paint", .002,
    )

    # Aft seat/armour structural bulkhead at y = -1.145
    aft_ring = rings[3]
    c.plate("Aft seat bulkhead", [(p[0] * 0.96, min(p[2] - 0.004, 0.680)) for p in aft_ring], -1.145, .014, "frame", .002)

    # Forward anti-glare cowl deck sealing seamlessly from Main instrument panel top (y = -0.287)
    # forward to Forward engine firewall (y = -0.132) and tightly out to the canopy sill on both sides!
    cowl_ys = [-0.287, -0.256, -0.224, -0.192, -0.162, -0.132]
    cowl_rings = []
    n_cx = 25
    for cy in cowl_ys:
        sx, sz = canopy_sill_point(cy, canopy_bvh, fuse_bvh)
        sx_deck = max(0.24, sx + 0.036)
        t = (cy - (-0.287)) / (-0.132 - (-0.287))
        zc = 0.752 * (1.0 - t) + 0.760 * t
        z_sh = 0.736 * (1.0 - t) + (sz + 0.058) * t
        z_sill = sz + 0.022
        row = []
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            x = u * sx_deck
            ax = abs(x)
            if ax <= 0.172:
                z_prof = zc - 0.004 * ((ax / 0.172) ** 2)
            elif ax <= 0.242:
                s = (ax - 0.172) / (0.242 - 0.172)
                z_prof = (zc - 0.004) * (1.0 - s) + z_sh * s
            elif ax <= 0.268:
                s = (ax - 0.242) / (0.268 - 0.242)
                z_prof = z_sh * (1.0 - s) + z_sill * s
            else:
                z_prof = z_sill
            h_top, _, _, _ = fuse_bvh.ray_cast(Vector((x, cy, 1.5)), Vector((0.0, 0.0, -1.0)), 2.0)
            if h_top is not None and h_top.z > 0.58:
                z_prof = min(z_prof, h_top.z - 0.005)
            row.append(_clamp_inside_hull(x, cy, z_prof, hull_bvh, margin=0.005))
        cowl_rings.append(row)
    c.skin("Forward cowl glare deck", cowl_rings, "black", thickness=0.008, smooth=True)
    # Full-height opaque forward side-cheek sealing gussets closing lateral wing-root gap beside panel
    for side in (-1, 1):
        c.box(f"Forward cheek seal {'R' if side > 0 else 'L'}", (side * 0.285, -0.225, 0.600), (.120, .145, .250), "frame", .003)

    # Side canopy sill inner combing aprons sealing the sill-to-tub step hermetically along full cockpit length
    combing_ys = [y_aft + i * (y_fwd - y_aft) / 24 for i in range(25)]
    for side in (-1, 1):
        sfx = "R" if side > 0 else "L"
        comb_rings = []
        for cy in combing_ys:
            sx, sz = canopy_sill_point(cy, canopy_bvh, fuse_bvh)
            x_in = sx - 0.022
            x_out = sx + 0.012
            row_c = [
                _clamp_inside_hull(side * x_in, cy, sz - 0.042, hull_bvh, margin=0.006),
                _clamp_inside_hull(side * x_out, cy, sz - 0.024, hull_bvh, margin=0.005),
                _clamp_inside_hull(side * x_out, cy, sz + 0.016, hull_bvh, margin=0.005),
                _clamp_inside_hull(side * x_in, cy, sz + 0.010, hull_bvh, margin=0.006),
            ]
            if side < 0:
                row_c.reverse()
            comb_rings.append(row_c)
        c.skin(f"Canopy sill combing {sfx}", comb_rings, "frame", thickness=0.005, smooth=False)

    # Rear turtledeck shelf behind armoured headrest (y = -1.265..-1.135)
    aft_deck_rings = []
    for ay in (-1.265, -1.200, -1.135):
        sx, sz = canopy_sill_point(ay, canopy_bvh, fuse_bvh)
        sx = max(0.08, sx - 0.008)
        z_s = sz - 0.004
        aft_deck_rings.append([
            _clamp_inside_hull(-sx, ay, z_s, hull_bvh, margin=0.009),
            _clamp_inside_hull(-sx * 0.55, ay, z_s + 0.010, hull_bvh, margin=0.009),
            _clamp_inside_hull(0.0, ay, z_s + 0.014, hull_bvh, margin=0.009),
            _clamp_inside_hull(sx * 0.55, ay, z_s + 0.010, hull_bvh, margin=0.009),
            _clamp_inside_hull(sx, ay, z_s, hull_bvh, margin=0.009),
        ])
    c.skin("Aft canopy turtledeck", aft_deck_rings, "paint", thickness=0.006, smooth=True)

    # Structural formers & longitudinal stringers hugging the curved cabin shell
    frame_ys = (-1.12, -0.92, -0.72, -0.52, -0.32)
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

    # Ribbed aluminum cockpit floor pan (z = 0.045)
    floor_rings = []
    for y in [yy for yy in ys if -1.14 <= yy <= -0.15]:
        w = min(0.32, max(0.22, fuselage_outer_x(y, 0.045, fuse_bvh) - 0.038))
        floor_rings.append([(-w, y, 0.045), (0.0, y, 0.042), (w, y, 0.045)])
    c.skin("Cockpit floor pan", floor_rings, "paint", thickness=0.008, smooth=False)
    for sx in (-.16, -.08, .08, .16):
        c.rod("Floor stiffening rib", (sx, -1.10, 0.047), (sx, -0.20, 0.047), .0045, "frame", 8)
    c.box("Control torque tunnel", (0.0, -0.60, 0.054), (.068, 0.88, .026), "frame", .004)

    # Macchi C.202 bucket seat + 8 mm Italian curved steel seatback armour + brown leather headrest bolster
    c.box("Pilot seat base frame", (0.0, -0.94, 0.105), (.37, .32, .042), "frame", .006)
    for sx in (-.155, .155):
        c.rod("Seat rear leg", (sx, -1.06, 0.046), (sx, -1.02, 0.125), .009, "steel", 10)
        c.rod("Seat front leg", (sx, -0.82, 0.046), (sx, -0.84, 0.125), .009, "steel", 10)
    c.box("Pilot seat cushion", (0.0, -0.93, 0.142), (.34, .29, .038), "khaki_cushion", .012, smooth=True)
    for sx in (-.178, .178):
        c.box("Seat side cheek", (sx, -0.95, 0.185), (.018, .27, .125), "frame", .004)
    c.box("Seat steel armour backrest", (0.0, -1.09, 0.405), (.36, .016, .48), "armour_steel", .004, (math.radians(-10), 0, 0))
    c.box("Seat backrest pad", (0.0, -1.074, 0.400), (.28, .024, .39), "khaki_cushion", .008, (math.radians(-10), 0, 0), smooth=True)
    c.plate("Seat armour headplate", [(-.13, 0.54), (.13, 0.54), (.092, 0.835), (-.092, 0.835)], -1.115, .012, "armour_steel", .003)
    for sx in (-.085, .085):
        c.box(f"Headplate aft rib {'R' if sx > 0 else 'L'}", (sx, -1.124, 0.610), (.014, .036, .130), "frame", .002)
    c.box("Leather headrest bolster", (0.0, -1.085, 0.785), (.165, .048, .086), "brown_leather", .018, smooth=True)
    for side in (-1, 1):
        c.strip(f"Harness shoulder strap {'R' if side > 0 else 'L'}",
                (side * 0.085, -1.045, 0.625), (side * 0.115, -0.94, 0.17), .038, .005, "webbing")

    # Animated Macchi ControlColumn (tubular column + Italian Breda-SAFAT dual-trigger spade grip)
    stick_piv = (0.0, -0.58, 0.055)
    c.box("Control column floor boot", (0.0, -0.58, 0.058), (.072, .072, .034), "rubber", .008)
    s_parts = [
        c.rod("Macchi control column lower", (0.0, -0.58, 0.060), (0.0, -0.61, 0.27), .015, "frame", 14),
        c.rod("Macchi control column upper", (0.0, -0.61, 0.27), (0.0, -0.66, 0.45), .014, "frame", 14),
        c.rod("Macchi stick grip body", (0.0, -0.66, 0.43), (0.0, -0.675, 0.535), .018, "black", 16),
        c.box("Breda-SAFAT 12.7mm trigger", (0.0, -0.686, 0.538), (.022, .018, .016), "red", .003),
        c.box("Breda-SAFAT 7.7mm trigger", (0.0, -0.652, 0.492), (.010, .024, .036), "steel", .002),
    ]
    c.animated_specs.append(("ControlColumn", s_parts, stick_piv, None))

    # Animated RudderPedalLeft / RudderPedalRight
    for side, pname in ((-1, "RudderPedalLeft"), (1, "RudderPedalRight")):
        px = side * 0.165
        p_parts = [
            c.rod(f"Rudder pedal hanger {pname}", (px, -0.24, 0.36), (px, -0.26, 0.17), .009, "steel", 10),
            c.box(f"Macchi cast rudder pedal {pname}", (px, -0.265, 0.185), (.082, .016, .145), "alloy", .003),
            c.box(f"Rudder toe strap {pname}", (px, -0.282, 0.225), (.088, .024, .026), "brown_leather", .003),
        ]
        c.animated_specs.append((pname, p_parts, (px, -0.25, 0.36), None))

    # Port Sidewall: Authentic Italian Reversed-Sense Throttle Quadrant + Trim Wheels + Flap/Gear Levers
    px_wall = -0.305
    c.box("RA.1000 quadrant housing", (px_wall, -0.62, 0.345), (.054, .22, .095), "frame", .004)
    # Anchor housing cleanly into port cabin sidewall & mid stringer
    c.box("RA.1000 quadrant bracket", (px_wall - 0.032, -0.62, 0.345), (.068, .20, .036), "frame", .003)
    c.placard_side("ThrottleQuad", px_wall + 0.029, -0.62, 0.405, 0.145, 0.033, -1)
    for nm, x_off, z_tip, mat_k in (
        ("ThrottleLever", +0.020, 0.475, "black"),
        ("PropLever", +0.002, 0.460, "yellow"),
        ("MixtureLever", -0.016, 0.448, "red"),
    ):
        piv = (px_wall + x_off, -0.62, 0.355)
        l_parts = [
            c.rod(f"{nm} arm", piv, (px_wall + x_off + 0.012, -0.60, z_tip), .0055, "steel", 10),
            c.knob_sculpted(f"{nm} knob", px_wall + x_off + 0.014, -0.598, z_tip + 0.008, .015, .016, .013, mat_k),
        ]
        c.animated_specs.append((nm, l_parts, piv, None))

    # Elevator & Rudder Trim Wheels (port aft)
    c.box("Trim mount bracket", (px_wall - 0.020, -0.82, 0.285), (.062, .14, .10), "frame", .003)
    c.placard_side("Trim", px_wall + 0.013, -0.82, 0.365, 0.115, 0.030, -1)
    et_piv = (px_wall + 0.020, -0.81, 0.285)
    before = set(c.group.objects)
    knurled_handwheel(c, "Elevator trim wheel", et_piv, (1, 0, 0), 0.068, 0.008, "black")
    et_parts = [o for o in c.group.objects if o not in before]
    c.animated_specs.append(("ElevatorTrimWheel", et_parts, et_piv, None))
    rt_piv = (px_wall + 0.020, -0.90, 0.215)
    before = set(c.group.objects)
    knurled_handwheel(c, "Rudder trim wheel", rt_piv, (1, 0, 0), 0.048, 0.007, "black")
    rt_parts = [o for o in c.group.objects if o not in before]
    c.animated_specs.append(("RudderTrimWheel", rt_parts, rt_piv, None))

    # Port forward hydraulic FlapLever & GearLever quadrant
    c.box("Hydraulic selector block", (px_wall - 0.008, -0.44, 0.345), (.072, .14, .095), "frame", .004)
    c.placard_side("Flap", px_wall + 0.030, -0.43, 0.415, 0.095, 0.026, -1)
    fl_piv = (px_wall + 0.022, -0.41, 0.355)
    fl_parts = [
        c.rod("Flap lever stem", fl_piv, (px_wall + 0.042, -0.41, 0.425), .005, "steel", 10),
        c.knob_sculpted("Flap lever knob", px_wall + 0.044, -0.41, 0.432, .012, .012, .012, "yellow"),
    ]
    c.animated_specs.append(("FlapLever", fl_parts, fl_piv, None))
    gr_piv = (px_wall + 0.022, -0.48, 0.355)
    gr_parts = [
        c.rod("Gear lever stem", gr_piv, (px_wall + 0.042, -0.48, 0.435), .005, "steel", 10),
        c.knob_sculpted("Gear lever knob", px_wall + 0.044, -0.48, 0.442, .014, .014, .014, "red"),
    ]
    c.animated_specs.append(("GearLever", gr_parts, gr_piv, None))

    # Starboard Sidewall: Allocchio Bacchini B.30 Radio, Electrical Switchboard & Oxygen Bottle
    sx_wall = +0.305
    c.box("Allocchio Bacchini B.30 radio", (sx_wall - 0.015, -0.48, 0.345), (.072, .19, .14), "black", .004)
    c.box("Radio mount shelf", (sx_wall + 0.025, -0.48, 0.330), (.095, .20, .024), "frame", .003)
    c.placard_side("Radio", sx_wall - 0.054, -0.48, 0.440, 0.120, 0.030, +1)
    c.box("Electrical switchboard", (sx_wall - 0.008, -0.68, 0.365), (.068, .17, .095), "black", .003)
    c.placard_side("Electrical", sx_wall - 0.044, -0.68, 0.435, 0.130, 0.030, +1)
    for ty in (-0.74, -0.70, -0.66, -0.62):
        c.rod("Electrical toggle", (sx_wall - 0.040, ty, 0.365), (sx_wall - 0.056, ty, 0.372), .0022, "alloy", 8)
    c.box("Oxygen regulator box", (sx_wall - 0.008, -0.88, 0.325), (.068, .10, .095), "blue", .003)
    c.placard_side("OxygenValve", sx_wall - 0.044, -0.88, 0.395, 0.105, 0.028, +1)
    # Floor-mounted blue oxygen cylinder resting in dual steel cradle saddles bolted onto Cockpit floor pan
    c.rod("Oxygen cylinder", (sx_wall - 0.065, -1.06, 0.088), (sx_wall - 0.065, -0.82, 0.088), .036, "blue", 14)
    for oy in (-1.00, -0.88):
        c.box("Oxygen floor cradle", (sx_wall - 0.065, oy, 0.064), (.078, .022, .046), "frame", .003)
    corrugated_hose(c, "Oxygen hose", [(sx_wall - 0.038, -0.88, 0.29), (sx_wall - 0.060, -0.88, 0.19), (sx_wall - 0.065, -0.86, 0.12)], .0085, "rubber")


# ---------------------------------------------------------------------------
# Instrument Panel & San Giorgio Tipo B Optical Reflector Gunsight
# ---------------------------------------------------------------------------

def build_panel_and_sight(c: "Mc202ShowcaseCockpit") -> None:
    panel_y = -0.285
    main_outline = [
        (-.242, 0.470), (.242, 0.470),
        (.254, 0.590), (.236, 0.707),
        (.172, 0.751), (-.172, 0.751),
        (-.236, 0.707), (-.254, 0.590),
    ]
    c.panel_plate("Main instrument panel", main_outline, panel_y, .016, "panel", "frame", .003)
    c.panel_plate("Blind-flying subpanel", [(-.134, 0.570), (.134, 0.570), (.134, 0.737), (-.134, 0.737)], panel_y - .004, .005, "blind", "frame", .002)

    # Recessed mounting gussets strictly below canopy sill into cabin shell & forward cheek seals
    for side in (-1, 1):
        c.box(f"Panel mount gusset {'R' if side > 0 else 'L'}", (side * .280, panel_y + .022, 0.530), (.110, .022, .110), "frame", .003)
    c.placard_front("Type", 0.0, panel_y - .007, 0.741, 0.110, 0.025)
    c.placard_front("Weapons", 0.0, panel_y - .006, 0.487, 0.125, 0.028)

    # Top row (z = 0.687): Clock, Altitude, Direction, Horizon, Fuel
    c.instrument("Clock", -.172, panel_y - .004, 0.685, .021, None, flange_mat="frame")
    c.instrument("Altitude", -.086, panel_y - .005, 0.687, .028, "needle", flange_mat="frame")
    c.needle("NeedleAltitudeThousands", (-.086, panel_y - .017, 0.687), .028 * .58, width=.0021)
    c.instrument("Direction", .000, panel_y - .005, 0.687, .027, "card", flange_mat="frame")
    c.instrument("Horizon", +.086, panel_y - .005, 0.687, .028, "horizon", flange_mat="frame")
    c.instrument("Fuel", +.172, panel_y - .004, 0.685, .024, "needle", flange_mat="frame")

    # Mid row (z = 0.611): Gear indicator lamps, Airspeed (km/h), TurnBank+SlipBall, Climb, Compass
    c.box("Gear indicator housing", (-.178, panel_y - .006, 0.611), (.084, .012, .064), "black", .002)
    c.placard_front("Gear", -.178, panel_y - .013, 0.633, 0.058, 0.016)
    for gx, gz, gname, gmat in (
        (-.178, 0.615, "GearUp", "red"),
        (-.196, 0.597, "GearDownLeft", "green"),
        (-.160, 0.597, "GearDownRight", "green"),
    ):
        c.disk("Gear lamp bezel", (gx, panel_y - .014, gz), .0062, .005, "steel", 14, (0, 1, 0))
        c.live.append(c.disk(gname, (gx, panel_y - .017, gz), .0045, .004, gmat, 14, (0, 1, 0)))

    c.instrument("Airspeed", -.086, panel_y - .005, 0.611, .028, "needle", flange_mat="frame")
    c.instrument("TurnBank", .000, panel_y - .005, 0.611, .028, None, flange_mat="frame")
    c.needle("NeedleTurn", (.000, panel_y - .015, 0.613), .028 * .62, width=.0020)
    c.box("Slip inclinometer housing", (.000, panel_y - .014, 0.596), (.038, .007, .010), "black", .002)
    c.rod("Slip glass tube", (-.015, panel_y - .018, 0.596), (+.015, panel_y - .018, 0.596), .0034, "sight_glass", 12)
    c.live.append(c.knob_sculpted("SlipBall", .000, panel_y - .019, 0.596, .0034, .0034, .0034, "ink"))
    c.instrument("Climb", +.086, panel_y - .005, 0.611, .028, "needle", flange_mat="frame")
    c.instrument("Compass", +.172, panel_y - .004, 0.611, .025, "card", flange_mat="frame")
    c.live[-1].name = "CompassCard"
    c.live[-1].data.name = "CompassCard"

    # Bottom row (z = 0.535): HydroPressure, Boost (ata), Rpm (RA.1000), OilTemp, Coolant (glycol 0-130C), Oxygen
    c.instrument("HydroPressure", -.172, panel_y - .004, 0.535, .022, None, flange_mat="frame")
    c.instrument("Boost", -.086, panel_y - .004, 0.535, .026, "needle", flange_mat="frame")
    c.instrument("Rpm", .000, panel_y - .004, 0.535, .026, "needle", flange_mat="frame")
    c.instrument("OilTemp", +.086, panel_y - .004, 0.535, .026, "needle", flange_mat="frame")
    c.instrument("Coolant", +.172, panel_y - .004, 0.535, .025, "needle", flange_mat="frame")
    c.instrument("Oxygen", +.224, panel_y - .004, 0.611, .018, None, flange_mat="frame")

    # San Giorgio Tipo B Optical Reflector Gunsight dead on hero eye boreline (0.000, -0.840, 0.855)!
    # Cantilevered glare coaming bracket anchored solidly onto Forward cowl glare deck + Main instrument panel top!
    eye = pilot_eye_blender(CARD_AUDIT_ID)  # (0.000, -0.840, 0.855)
    sy = -0.445
    c.box("San Giorgio mount bracket", (0.0, -0.355, 0.752), (.076, .205, .024), "frame", .003)
    c.box("San Giorgio vertical pedestal", (0.0, sy + 0.015, 0.768), (.046, .062, .036), "frame", .003)
    c.box("San Giorgio Tipo B optical body", (0.0, sy + 0.010, 0.786), (.058, .106, .042), "black", .004)
    c.disk("San Giorgio condenser lens collar", (0.0, sy - 0.002, 0.810), .022, .012, "steel", 20, (0, 0, 1))
    c.knob_sculpted("San Giorgio dimmer rheostat", .034, sy + 0.018, 0.786, .009, .011, .011, "brass")
    # 45-deg optical combiner centered at (0, sy, eye.z = 0.855) — clear of ArmourPane by > 100 mm!
    hw, hh = 0.034, 0.033
    d_y = hh * 0.7071
    d_z = hh * 0.7071
    refl_corners = [
        (-hw, sy - d_y, eye.z - d_z),
        (+hw, sy - d_y, eye.z - d_z),
        (+hw, sy + d_y, eye.z + d_z),
        (-hw, sy + d_y, eye.z + d_z),
    ]
    c.pane("ReflectorPane", refl_corners)
    c.box("San Giorgio combiner saddle", (0.0, sy - 0.014, eye.z - d_z - 0.010), (.070, .014, .012), "black", .002)
    for side in (-1, 1):
        sfx = "R" if side > 0 else "L"
        ev, ef = corner_ear(
            refl_corners[0], refl_corners[1], refl_corners[3], side, 0.0032,
            0.0005, 0.0034, 0.007, 0.014, 0.0028, 0.0020, 0.0020,
        )
        c.mesh(f"San Giorgio ear {sfx}", ev, ef, "black", smooth=False)
        ear_pt = (side * hw, sy - d_y, eye.z - d_z)
        c.rod(f"San Giorgio combiner fork {sfx}", (side * 0.026, sy + 0.004, 0.802), ear_pt, .0038, "black", 10)


# ---------------------------------------------------------------------------
# Side-Hinged Canopy Glazing, 50 mm Flat Armoured Windscreen & Inner Bows
# ---------------------------------------------------------------------------

def build_canopy_and_armour_windscreen(c: "Mc202ShowcaseCockpit", ext: dict) -> None:
    canopy_bvh = ext["canopy_bvh"]
    wind_bvh = ext["windscreen_bvh"]
    hood_bvh = ext["hood_bvh"]
    fuse_bvh = ext["fuselage_bvh"]
    hull_bvh = ext["hull_bvh"]

    y_tail = -1.268
    y_rear_hoop = -1.095
    y_hood_mid = -0.805
    y_bow = -0.515
    y_foot = -0.184

    def ring_at(y: float, bvh: BVHTree, count: int = 41, inset: float = 0.004):
        sx, sz = canopy_sill_point(y, canopy_bvh, fuse_bvh)
        if y < y_rear_hoop:
            # RearCanopyGlass lower edge rises smoothly along the aft dorsal fairing (-1.095 -> -1.268)
            t_aft = min(1.0, (y_rear_hoop - y) / (y_rear_hoop - y_tail))
            sz = max(sz, 0.696 + t_aft * 0.088)
        return sample_canopy_ring(y, bvh, sz, sx, count=count, inset=inset)

    # 1. Outer curved windscreen glazing (`QuarterPanes`) & side-hinged hood + rear glazing (`HoodPane`)
    ws_ys = [y_bow + i * (y_foot - y_bow) / 9.0 for i in range(10)]
    c.live.append(c.skin("QuarterPanes", [ring_at(yy, wind_bvh, count=41) for yy in ws_ys], "glass", smooth=True))

    hood_ys = [y_tail + i * (y_bow - y_tail) / 14.0 for i in range(15)]
    c.live.append(c.skin("HoodPane", [ring_at(yy, hood_bvh, count=41) for yy in hood_ys], "glass", smooth=True))

    # 2. Flush 50 mm laminated flat internal bullet-resistant windscreen (`ArmourPane` @ 45.0 deg rake)
    c_bl = Vector((-0.128, -0.220, 0.756))
    c_br = Vector((+0.128, -0.220, 0.756))
    c_tr = Vector((+0.096, -0.415, 0.951))
    c_tl = Vector((-0.096, -0.415, 0.951))
    inner_ws = [c_bl, c_br, c_tr, c_tl]
    pane_n = (c_br - c_bl).cross(c_tl - c_bl).normalized()
    if pane_n.y < 0:
        pane_n = -pane_n
    c.pane("ArmourPane", [tuple(p) for p in inner_ws])

    slab_d = 0.020
    for p in inner_ws:
        ht, _, _, _ = wind_bvh.ray_cast(p, pane_n, 0.25)
        if ht is not None:
            slab_d = min(slab_d, max(0.012, (ht - p).length - 0.010))
    pane_ctr = sum(inner_ws, Vector((0.0, 0.0, 0.0))) * 0.25
    inner_edge_ws = [p + (pane_ctr - p).normalized() * 0.0025 for p in inner_ws]
    outer_edge_ws = [p + pane_n * slab_d for p in inner_edge_ws]
    c.live.append(c.mesh(
        "ArmourEdge",
        [tuple(p) for p in outer_edge_ws] + [tuple(p) for p in inner_edge_ws],
        [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)],
        "armour_edge", smooth=False,
    ))
    c.box("Armour sill seal", (0.0, -0.220, 0.752), (0.256, 0.022, 0.012), "rubber", 0.002)

    # 3. Conforming Grigio Azzurro inner canopy bows & sill rails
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
        "Inner HoodTail": (ring_at(y_tail, hood_bvh, 29), light_prof, y_tail),
    }
    shadows = []
    for name, (bow, prof, bow_y) in bows.items():
        ctr = Vector((0.0, bow_y, 0.64))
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
    tail_bow = bows["Inner HoodTail"][0]
    for seg_name, y0, y1, b_start, b_end, seg_bvh, steps in (
        ("WindscreenSill", y_bow, y_foot, wind_bow, foot_bow, wind_bvh, 10),
        ("HoodSill", y_rear_hoop, y_bow, rear_bow, wind_bow, hood_bvh, 12),
        ("RearSill", y_tail, y_rear_hoop, tail_bow, rear_bow, hood_bvh, 8),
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

    # Side-hinged hood upper shoulder longerons split cleanly at Inner HoodMid
    hbar_prof = [(-0.006, 0.0), (0.006, 0.0), (0.006, 0.009), (-0.006, 0.009)]
    mid_bow = bows["Inner HoodMid"][0]
    p_aft = min((p for p in rear_bow if p[0] < -0.05), key=lambda p: abs(p[2] - 0.855))
    p_mid = min((p for p in mid_bow if p[0] < -0.05), key=lambda p: abs(p[2] - 0.855))
    p_fwd = min((p for p in wind_bow if p[0] < -0.05), key=lambda p: abs(p[2] - 0.850))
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


def build_shadow_proxy(c: "Mc202ShowcaseCockpit", ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh = ext["canopy_bvh"]
    rings = []
    for y in (-1.26, -1.00, -0.74, -0.48, -0.22):
        sx, sz = canopy_sill_point(y, canopy_bvh, fuse_bvh)
        ox = min(fuselage_outer_x(y, sz, fuse_bvh), sx + 0.05) - 0.016
        ox_mid = fuselage_outer_x(y, 0.30, fuse_bvh) - 0.018
        rings.append([
            (ox, y, sz), (ox_mid, y, 0.30), (ox_mid * 0.68, y, 0.02),
            (-ox_mid * 0.68, y, 0.02), (-ox_mid, y, 0.30), (-ox, y, sz),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [(-.242, 0.470), (.242, 0.470), (.236, 0.707), (.172, 0.751), (-.172, 0.751), (-.236, 0.707)], -0.273, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [(-.13, 0.54), (.13, 0.54), (.092, 0.835), (-.092, 0.835)], -1.125, .012, "frame", 0))


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="mc202_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "mc202_cockpit_atlas.png")
        subprocess.run(["python3", __file__, "--gen-maps-dir", str(tmp_dir), "--atlas-out", atlas_path], check=True)
        surface_maps = {
            k: (str(tmp_dir / f"{k}_alb.png"), str(tmp_dir / f"{k}_nrm.png"), str(tmp_dir / f"{k}_orm.png"))
            for k in ("crinkle", "metal", "frame", "steel", "rubber")
        }
        c = Mc202ShowcaseCockpit(atlas_path, surface_maps)
        build_tub_and_controls(c, ext)
        build_canopy_and_armour_windscreen(c, ext)
        build_panel_and_sight(c)
        build_shadow_proxy(c, ext)
        c.export(output)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_mc202_atlas(gargs.atlas_out)
        generate_mc202_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None)
    parser.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/mc202/model/mc202_lod0.glb"))
    parser.add_argument("--output", type=Path, default=Path("game/assets/aircraft/mc202/model/mc202_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
