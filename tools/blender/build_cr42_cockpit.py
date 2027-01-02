"""Build the showcase Fiat CR.42 Falco hero 3D open cockpit (Spec 0201 / Spec 0016).

Refitted directly to `cr42_lod0.glb` exterior BVHs (`FuselageFront`, `FuselageCenter`,
`FuselageRear`, `Canopy`, `WindscreenFrame`) with zero exterior hull penetration, zero
floating parts, zero glare-deck gauge clipping, and watertight forward cowl closure:
- Authentic Regia Aeronautica *Grigio Azzurro Chiaro* interior cabin shell with Fiat
  welded chrome-molybdenum steel-tube Warren-truss sidewall framing, ribbed aluminum
  floor pan, forward A.74 engine firewall, 8 mm steel pilot seatback armour plate,
  and padded chestnut-brown leather horseshoe open-cockpit coaming rim.
- Conforming wraparound open-cockpit windscreen (`ArmourPane` offset 2.2 mm inward from
  exterior `Canopy`) with riveted *Grigio Azzurro Scuro* perimeter bow and sill frames
  (`glazing_fit` <= 3 mm, `frames_hug_glass` <= 3 mm, `bar_ends = 0`).
- Centered **San Giorgio Tipo B** Italian optical reflector gunsight (`ReflectorPane`
  UV-mapped for `cockpit_gunsight.gdshader`) dead on the hero pilot eye boreline
  `(0.000, -1.560, 0.873)` on a glare-deck mounting pedestal with optical body,
  condenser collar, dimmer knob, and twin corner ear brackets.
- 2048x2048 7x7 authentic Regia Aeronautica (OMI / Salmoiraghi) metric dial & Italian
  placard atlas calibrated 1:1 to `FighterCockpit.cs` `Fit.ItalianFighter`:
  metric ASI (0-800 km/h, Vne 550 km/h), metric altimeter (100 m / km), +-30 m/s
  variometer, Salmoiraghi artificial horizon + live SlipBall & turn needle, gyro &
  magnetic compass, Fiat A.74 RC.38 tachometer (0-3000 RPM), boost gauge (0.6-1.8 ata),
  0-300 C air-cooled radial cylinder head temperature, 0-120 C oil temp, 460 L fuel
  gauge, OMI clock, and oxygen gauge.
- Authentic Italian reversed-sense pull-back throttle quadrant (`INDIETRO = MASSIMO /
  AVANTI = MINIMO` placard + animated `ThrottleLever`, `PropLever`, `MixtureLever`),
  knurled `ElevatorTrimWheel`, Italian dual-trigger `ControlColumn`, suspended
  `RudderPedalLeft/Right`, Allocchio Bacchini B.30 radio, electrical switchboard, and
  floor-cradled oxygen bottle (no flap or gear levers on fixed-gear flapless CR.42).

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
# 2048x2048 Regia Aeronautica Fiat CR.42 (OMI / Salmoiraghi) Atlas (7x7)
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "cr42"
ART_PX = 512

CR42_BEZEL_CODE: dict[str, str] = {
    "Rpm": "yellow",
    "Boost": "yellow",
    "Coolant": "green",
    "OilTemp": "oxide",
    "Fuel": "red",
    "Oxygen": "blue",
}

# Calibrated 1:1 with FighterCockpit.cs Fit.ItalianFighter (CHT 0-300 C for air-cooled A.74 radial)
CR42_DIALS: dict[str, tuple] = {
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
        "TESTE CIL.", "deg C",
        (0, 50, 100, 150, 200, 250, 300),
        (-135, -90, -45, 0, 45, 90, 135),
        2,
    ),
    "OilTemp": ("TEMP OLIO", "deg C", (0, 20, 40, 60, 80, 100, 120), (-135, -90, -45, 0, 45, 90, 135), 2),
    "Fuel": ("CARBURANTE", "LITRI", (0, 115, 230, 345, 460), (-135, -67.5, 0, 67.5, 135), 4),
    "Clock": ("OMI ROMA", "OROLOGIO", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "Oxygen": ("OSSIGENO", "atm", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "TurnBank": ("VIROMETRO", "SBAND", ("S", "", "0", "", "D"), (-52, -26, 0, 26, 52), 2),
}

CR42_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(54, 144, (206, 46, 36))],  # Vne 550 km/h
    "Rpm": [(45, 81, (64, 158, 74)), (81, 95, (214, 168, 48)), (95, 135, (206, 46, 36))],
    "Boost": [(-68, 12, (64, 158, 74)), (12, 36, (214, 168, 48)), (36, 135, (206, 46, 36))],
    "Coolant": [(-27, 58, (64, 158, 74)), (58, 77, (214, 168, 48)), (77, 135, (206, 46, 36))],
    "OilTemp": [(-22, 68, (64, 158, 74)), (68, 95, (214, 168, 48)), (95, 135, (206, 46, 36))],
    "Fuel": [(-135, -96, (206, 46, 36))],
    "Oxygen": [(-135, -80, (206, 46, 36)), (-45, 135, (56, 138, 188))],
}

RA_CODES: dict[str, str] = {
    "Airspeed": "SALMOIRAGHI",
    "Altitude": "OMI",
    "Climb": "OMI",
    "Rpm": "FIAT A.74",
    "Boost": "A.74 RC.38",
    "Coolant": "CHT",
    "OilTemp": "OLIO",
    "Fuel": "460 L",
    "Oxygen": "O2",
}

CR42_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Type": ("FIAT CR.42 FALCO · A.74 RC.38", "Vne 550 km/h · MAX 2520 GIRI · 1.24 ata", 4.4, "dark"),
    "ThrottleQuad": ("MANETTA GAS · PASSO · MISCELA", "INDIETRO = MASSIMO · AVANTI = MINIMO", 4.4, "dark"),
    "Trim": ("COMPENSATORE EQUILIBRATORE", "PICCHIATA · ZERO · CABRATA", 3.8, "dark"),
    "Weapons": ("2x 12.7 mm BREDA-SAFAT · 800 COLPI", "SICURA ARMI · SBLOCCO TIRO", 4.2, "red"),
    "Radio": ("ALLOCCHIO BACCHINI B.30", "RICEZIONE · TRASMISSIONE", 4.0, "dark"),
    "Electrical": ("QUADRO ELETTRICO", "MAGNETI · LUCI · PITOT · BATT", 4.4, "dark"),
    "OxygenValve": ("INALATORE OSSIGENO", "APERTO · FLUSSO · CHIUSO", 3.8, "blue"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(CR42_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(CR42_PLACARDS, len(ATLAS_SLOTS))})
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


def generate_cr42_atlas(path: str) -> None:
    """Paint crisp 2048x2048 7x7 Regia Aeronautica Fiat CR.42 dial & placard atlas."""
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

    for _idx, (name, spec) in enumerate(CR42_DIALS.items()):
        title, unit, marks, angles, minor = spec
        tile = Image.new("RGB", (ART_PX, ART_PX), (20, 22, 24))
        dr = ImageDraw.Draw(tile)
        dr.ellipse((14, 14, ART_PX - 14, ART_PX - 14), fill=(22, 24, 26), outline=(58, 62, 66), width=4)

        for a0, a1, col in CR42_ARCS.get(name, []):
            pts = [dial_pt(a0 + (a1 - a0) * k / 24.0, 212) for k in range(25)]
            dr.line(pts, fill=col, width=10, joint="curve")

        if marks and angles:
            for i in range(len(angles)):
                a = angles[i]
                dr.line([dial_pt(a, 182), dial_pt(a, 224)], fill=(238, 234, 216), width=6)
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

    for key, (line1, line2, aspect, style) in CR42_PLACARDS.items():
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


def generate_cr42_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize 512x512 seamless Grigio Azzurro, crinkle enamel, steel & leather PBR maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(19400042)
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
    mt_alb = np.stack([np.clip(114 + mt_h * 22, 82, 144), np.clip(126 + mt_h * 22, 92, 156), np.clip(124 + mt_h * 20, 90, 154)], axis=2).astype(np.uint8)
    mt_orm = np.stack([np.full((n, n), 255), np.clip(148 + mt_h * 26, 110, 196), np.full((n, n), 34)], axis=2).astype(np.uint8)

    fr_h = 0.22 * _tile_noise(96) + 0.38 * _tile_noise(24)
    fr_alb = np.stack([np.clip(84 + fr_h * 18, 56, 112), np.clip(96 + fr_h * 18, 66, 124), np.clip(96 + fr_h * 18, 66, 124)], axis=2).astype(np.uint8)
    fr_orm = np.stack([np.full((n, n), 255), np.clip(126 + fr_h * 24, 90, 168), np.full((n, n), 46)], axis=2).astype(np.uint8)

    st_h = 0.55 * grain + 0.35 * _tile_noise(128) + 0.10 * _tile_noise(24)
    st_alb = np.stack([np.clip(134 + st_h * 34, 82, 180), np.clip(138 + st_h * 34, 86, 184), np.clip(136 + st_h * 34, 84, 182)], axis=2).astype(np.uint8)
    st_orm = np.stack([np.full((n, n), 255), np.clip(92 + st_h * 34, 56, 148), np.full((n, n), 212)], axis=2).astype(np.uint8)

    lt_h = 0.50 * _tile_noise(96) + 0.35 * _tile_noise(40) + 0.15 * _tile_noise(16)
    lt_alb = np.stack([np.clip(94 + lt_h * 24, 56, 130), np.clip(54 + lt_h * 18, 30, 82), np.clip(32 + lt_h * 12, 16, 52)], axis=2).astype(np.uint8)
    lt_orm = np.stack([np.full((n, n), 255), np.clip(150 + lt_h * 26, 114, 198), np.full((n, n), 4)], axis=2).astype(np.uint8)

    rb_h = 0.35 * np.sin(yy * (math.tau * 24.0 / n)).astype(np.float32) + 0.45 * _tile_noise(128)
    rb_alb = np.stack([np.clip(28 + rb_h * 12, 16, 46), np.clip(30 + rb_h * 12, 18, 48), np.clip(30 + rb_h * 12, 18, 48)], axis=2).astype(np.uint8)
    rb_orm = np.stack([np.full((n, n), 255), np.clip(212 + rb_h * 20, 180, 244), np.full((n, n), 4)], axis=2).astype(np.uint8)

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", cr_alb, _height_to_normal(cr_h, 3.0), cr_orm),
        ("metal", mt_alb, _height_to_normal(mt_h, 1.25), mt_orm),
        ("frame", fr_alb, _height_to_normal(fr_h, 1.10), fr_orm),
        ("steel", st_alb, _height_to_normal(st_h, 1.8), st_orm),
        ("leather", lt_alb, _height_to_normal(lt_h, 2.2), lt_orm),
        ("rubber", rb_alb, _height_to_normal(rb_h, 2.4), rb_orm),
    ):
        pa, pn, po = str(tmp_dir / f"{key}_alb.png"), str(tmp_dir / f"{key}_nrm.png"), str(tmp_dir / f"{key}_orm.png")
        Image.fromarray(alb, "RGB").save(pa)
        Image.fromarray(nrm, "RGB").save(pn)
        Image.fromarray(orm, "RGB").save(po)
        out[key] = (pa, pn, po)
    return out


# ---------------------------------------------------------------------------
# Exterior BVH Extraction & Hull Conform Helpers
# ---------------------------------------------------------------------------

if not _GEN_MAPS_MODE:
    def extract_exterior_geometry(exterior_path: Path) -> dict:
        reset_scene()
        res = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
        if "FINISHED" not in res:
            raise RuntimeError(f"Could not import {exterior_path}: {res}")

        def make_bvh(names: tuple[str, ...]) -> BVHTree:
            verts, tris, off = [], [], 0
            for n in names:
                o = bpy.data.objects.get(n)
                if o is None or o.type != "MESH":
                    continue
                o.data.calc_loop_triangles()
                mw = o.matrix_world
                verts.extend(mw @ v.co for v in o.data.vertices)
                tris.extend((t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off) for t in o.data.loop_triangles)
                off += len(o.data.vertices)
            return BVHTree.FromPolygons(verts, tris, all_triangles=True)

        ws_obj = bpy.data.objects["Canopy"]
        ws_mw = ws_obj.matrix_world
        ws_verts = [ws_mw @ v.co for v in ws_obj.data.vertices]
        ws_faces = [tuple(p.vertices) for p in ws_obj.data.polygons]

        return {
            "canopy_bvh": make_bvh(("Canopy",)),
            "fuselage_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear")),
            "hull_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear", "Canopy", "WindscreenFrame")),
            "ws_verts": ws_verts,
            "ws_faces": ws_faces,
        }

    def fuselage_outer_x(y: float, z: float, fuse_bvh: BVHTree) -> float:
        h = fuse_bvh.ray_cast(Vector((1.2, y, z)), Vector((-1.0, 0.0, 0.0)), 1.5)[0]
        if h is not None and 0.08 < abs(h.x) < 0.72:
            return abs(h.x)
        loc = fuse_bvh.find_nearest(Vector((0.50, y, z)))[0]
        return min(0.56, abs(loc.x)) if loc is not None else 0.48

    def cockpit_rim_half_w_and_z(y: float) -> tuple[float, float]:
        """Smooth measured open-cockpit oval cutout rim from `cr42_lod0.glb`."""
        # Measured rim spans y in [-1.850, -1.280]; forward cowl y > -1.280 closed!
        tbl = (
            (-1.890, 0.140, 0.735),
            (-1.845, 0.170, 0.718),
            (-1.780, 0.232, 0.694),
            (-1.700, 0.268, 0.672),
            (-1.600, 0.286, 0.660),
            (-1.500, 0.284, 0.665),
            (-1.400, 0.245, 0.688),
            (-1.320, 0.185, 0.718),
            (-1.275, 0.220, 0.704),
            (-1.120, 0.228, 0.704),
            (-0.950, 0.240, 0.704),
        )
        if y <= tbl[0][0]:
            return tbl[0][1], tbl[0][2]
        if y >= tbl[-1][0]:
            return tbl[-1][1], tbl[-1][2]
        for (y0, w0, z0), (y1, w1, z1) in zip(tbl, tbl[1:]):
            if y0 <= y <= y1:
                u = (y - y0) / max(1e-6, y1 - y0)
                return w0 + (w1 - w0) * u, z0 + (z1 - z0) * u
        return 0.25, 0.68

    def _clamp_inside_hull(x: float, y: float, z: float, hull_bvh: BVHTree, margin: float = 0.015) -> tuple[float, float, float]:
        sx = 1.0 if x >= 0 else -1.0
        hx = hull_bvh.ray_cast(Vector((sx * 1.4, y, z)), Vector((-sx, 0.0, 0.0)), 1.5)[0]
        if hx is not None and abs(x) > abs(hx.x) - margin:
            x = sx * max(0.0, abs(hx.x) - margin)
        hb, hbn, _, _ = hull_bvh.ray_cast(Vector((x, y, -1.4)), Vector((0.0, 0.0, 1.0)), 2.2)
        if hb is not None and hbn is not None and hbn.z < -0.20 and z < hb.z + margin:
            z = hb.z + margin
        ht, htn, _, _ = hull_bvh.ray_cast(Vector((x, y, 1.5)), Vector((0.0, 0.0, -1.0)), 2.2)
        if ht is not None and htn is not None and htn.z > 0.20 and z > ht.z - margin:
            z = ht.z - margin
        return (x, y, z)


# ---------------------------------------------------------------------------
# Fiat CR.42 Showcase Cockpit Context
# ---------------------------------------------------------------------------

if not _GEN_MAPS_MODE:
    class Cr42ShowcaseCockpit:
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
            lt_a, lt_n, lt_o = surface_maps["leather"]
            rb_a, rb_n, rb_o = surface_maps["rubber"]

            self.mat = {
                "panel": image_material("Cr42PanelCrackle", cr_a, cr_n, uv_scale=4.2, orm_path=cr_o),
                "blind": image_material("Cr42BlindCrackle", cr_a, cr_n, uv_scale=4.8, orm_path=cr_o),
                "paint": image_material("Cr42GrigioAzzurroTub", mt_a, mt_n, uv_scale=2.4, orm_path=mt_o),
                "frame": image_material("Cr42GrigioAzzurroFrame", fr_a, fr_n, uv_scale=3.0, orm_path=fr_o),
                "flange": material("Cr42FrameFlange", (.11, .14, .14), .40, .24),
                "armour_steel": material("Cr42ArmourSteel", (.14, .16, .17), .48, .64),
                "steel": image_material("Cr42Steel", st_a, st_n, uv_scale=4.0, orm_path=st_o),
                "leather": image_material("Cr42CoamingLeather", lt_a, lt_n, uv_scale=3.6, orm_path=lt_o),
                "rubber": image_material("Cr42Rubber", rb_a, rb_n, uv_scale=6.0, orm_path=rb_o),
                "black": material("Cr42Bakelite", (.018, .019, .020), .36, .02),
                "khaki_cushion": material("Cr42KhakiCushion", (.24, .20, .12), .86, .0),
                "alloy": material("Cr42Alloy", (.44, .46, .46), .28, .86),
                "zinc": material("Cr42Fasteners", (.26, .28, .28), .42, .68),
                "brass": material("Cr42Brass", (.38, .24, .075), .36, .82),
                "oxide": material("Cr42BrownPrimer", (.155, .065, .042), .54, .22),
                "green": material("Cr42GreenCode", (.052, .165, .062), .44, .10),
                "red": material("Cr42Red", (.48, .032, .020), .40, .05),
                "yellow": material("Cr42Yellow", (.74, .48, .028), .44, .02),
                "blue": material("Cr42OxygenBlue", (.042, .105, .165), .44, .16),
                "webbing": material("Cr42Webbing", (.34, .30, .21), .88, .0, double_sided=True),
                "ink": material("Cr42Needle", (.88, .88, .78), .48, .04),
                "sight_glass": material("Cr42InclinometerGlass", (.58, .72, .68), .10, .0, alpha=.45, double_sided=True),
                "glass": material("CockpitGlass", (.58, .72, .68), .15, alpha=.09, double_sided=True),
                "dial": image_material("Cr42DialAtlas", atlas_path, roughness=.66, metallic=.04),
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
            spec = CR42_PLACARDS.get(slot_key)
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

        def rivet(self, name: str, p, normal, radius: float = .0018, mat_key: str = "zinc"):
            self.disk(name, p, radius, .0015, mat_key, 8, normal)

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
            self.box(f"{key} backing", (x, y + .0020, z), (w + .004, .0032, h + .004), "steel", .0008)
            hw, hh = w * 0.5, h * 0.5
            pts = [(x - hw, y, z - hh), (x + hw, y, z - hh), (x + hw, y, z + hh), (x - hw, y, z + hh)]
            return self.badge(key, pts)

        def placard_side(self, key: str, x: float, y: float, z: float, len_y: float, h_z: float, side: int):
            self.box(f"{key} backing", (x + side * .0020, y, z), (.0032, len_y + .004, h_z + .004), "steel", .0008)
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
                             CR42_BEZEL_CODE.get(name), flange_frac=2.02)

        def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
            mesh = obj.data
            uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
            uv_data = uv_layer.data
            dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Cr42DialAtlas"), -1)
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
            dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == "Cr42DialAtlas"), -1)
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
            print(f"[cr42-cockpit] geometry: {triangles:,} triangles before export")
            output.parent.mkdir(parents=True, exist_ok=True)
            export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Open Cockpit Tub, Fiat Steel-Tube Warren Truss, Glare Deck, Seat & Controls
# ---------------------------------------------------------------------------

def build_tub_and_controls(c: "Cr42ShowcaseCockpit", ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    hull_bvh = ext["hull_bvh"]

    # Cockpit strictly inside FuselageCenter [-1.920, -0.920]
    y_aft, y_fwd = -1.906, -0.942
    ys = [y_aft + i * (y_fwd - y_aft) / 30 for i in range(31)]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        sx_rim, sz_rim = cockpit_rim_half_w_and_z(y)
        z_top = min(0.675, sz_rim - 0.008)
        z_levels = [-0.24, -0.10, 0.08, 0.26, 0.44, 0.57, z_top]
        inset = 0.010 if (y < -1.85 or y > -0.99) else 0.009
        pts = [_clamp_inside_hull(0.0, y, -0.26, hull_bvh, margin=0.016)]
        for zi, z in enumerate(z_levels):
            ox = fuselage_outer_x(y, z, fuse_bvh)
            if zi == len(z_levels) - 1:
                x = max(0.08, min(ox - inset, sx_rim + 0.018))
            elif zi == len(z_levels) - 2:
                x = max(0.14, min(ox - inset, sx_rim + 0.065))
            else:
                x = max(0.16, min(ox - inset, 0.450))
            pts.append(_clamp_inside_hull(x, y, z, hull_bvh, margin=inset))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)
    c.skin("Fiat Grigio Azzurro cabin shell", rings, "paint", thickness=0.006, smooth=True)

    # Forward A.74 engine firewall (y = -0.946, crowned up to cowl underside) & aft bulkheads
    fw_base = [_clamp_inside_hull(p[0] * 0.995, -0.946, p[2], hull_bvh, margin=0.006) for p in rings[-1]]
    fw_crown = []
    for k in range(13):
        u = 1.0 - 2.0 * k / 12.0  # +1 (stbd) -> -1 (port)
        fx = u * 0.295
        ht = fuse_bvh.ray_cast(Vector((fx, -0.946, 1.5)), Vector((0.0, 0.0, -1.0)), 2.0)[0]
        fz = (ht.z - 0.005) if (ht is not None and ht.z > 0.65) else (0.748 - 0.068 * u * u)
        fw_crown.append(_clamp_inside_hull(fx, -0.946, fz, hull_bvh, margin=0.005))
    fw_outline = [(p[0], p[2]) for p in fw_base] + [(p[0], p[2]) for p in fw_crown]
    c.plate("Forward A.74 firewall", fw_outline, -0.946, .012, "frame", .002)
    aft_pts = [_clamp_inside_hull(p[0] * 0.995, -1.904, p[2], hull_bvh, margin=0.006) for p in rings[0]]
    c.plate("Rear fuselage bulkhead", [(p[0], p[2]) for p in aft_pts], -1.904, .014, "paint", .002)
    seat_bk = [_clamp_inside_hull(p[0] * 0.995, -1.808, min(p[2], 0.695), hull_bvh, margin=0.006) for p in rings[3]]
    c.plate("Aft seat bulkhead", [(p[0], p[2]) for p in seat_bk], -1.808, .014, "frame", .002)

    # Smooth curved interior headrest fairing liner (`y = -1.808 .. -1.906`):
    # - Starts flush on Aft seat bulkhead (y = -1.808, z = 0.65) and curves cleanly beneath the
    #   continuous rear brown leather bolster (y = -1.825) so ZERO lower-aft wedge gap exists;
    # - Behind y = -1.845, conforms 2.5 mm inside the trimmed central dome (|x| < 0.135 -> zero
    #   crest sliver at z = 0.890!) while stepping cleanly 8 mm inside the untrimmed exterior camo
    #   cheeks (|x| >= 0.145 -> zero exterior poke-through on 10-l145/11-r145!).
    hr_ys = (-1.808, -1.826, -1.842, -1.852, -1.862, -1.873, -1.884, -1.896, -1.908)
    hr_rings = []
    n_hr = 33
    for hy in hr_ys:
        ox_base = max(0.25, fuselage_outer_x(hy, 0.620, fuse_bvh) - 0.006)
        row_hr = []
        row_hr.append(_clamp_inside_hull(-ox_base, hy, 0.590, hull_bvh, margin=0.005))
        for j in range(n_hr):
            u = -1.0 + 2.0 * j / (n_hr - 1)
            x = u * ox_base
            ax = abs(x)
            if hy >= -1.830:
                # Deck tucked cleanly underneath rear leather bolster (joining Aft seat bulkhead)
                z = 0.696 - 0.050 * (u * u)
                row_hr.append(_clamp_inside_hull(x, hy, z, hull_bvh, margin=0.006))
            else:
                ht = fuse_bvh.ray_cast(Vector((x, hy, 1.5)), Vector((0.0, 0.0, -1.0)), 2.0)[0]
                # Tight 1.2 mm inset across trimmed central dome (|x| < 0.088 -> zero crest hairline),
                # stepping cleanly to 9.5 mm inset across untrimmed painted outer cheeks (zero z-fight!).
                cheek_blend = max(0.0, min(1.0, (ax - 0.082) / 0.022))
                dome_inset = 0.0012 * (1.0 - cheek_blend) + 0.0095 * cheek_blend
                if ht is not None and ht.z > 0.64:
                    z = ht.z - dome_inset
                else:
                    z = 0.720 - 0.068 * (u * u)
                z = max(0.605, z)
                row_hr.append(_clamp_inside_hull(x, hy, z, hull_bvh, margin=0.0012 if ax < 0.088 else 0.007))
        row_hr.append(_clamp_inside_hull(+ox_base, hy, 0.590, hull_bvh, margin=0.005))
        hr_rings.append(row_hr)
    c.skin("Aft headrest fairing liner", hr_rings, "paint", thickness=0.002, smooth=True)
    # Close the aft end of the headrest dome at y = -1.908 (strictly inside FuselageCenter > -1.920)
    hr_cap_pts = [(p[0], p[2]) for p in hr_rings[-1]]
    c.plate("Aft headrest closure bulkhead", hr_cap_pts, -1.908, .010, "paint", .002)

    # Forward anti-glare cowl deck:
    # - Aft eyebrow sits at y = -1.135 (10 mm aft of Main instrument panel, keeping ALL 14 dials clear)
    # - Ramps smoothly upward forward of y = -1.110 to hug 4.5 mm beneath the trimmed exterior nose
    #   cowl lip (h_top.z - 0.0045 ~ 0.750 at y = -1.000..-0.938), sealing 100% of the forward slot!
    cowl_ys = [-1.135, -1.112, -1.080, -1.040, -1.000, -0.968, -0.938]
    cowl_rings = []
    n_cx = 25
    for cy in cowl_ys:
        t_ramp = max(0.0, min(1.0, (cy - (-1.135)) / ((-1.000) - (-1.135))))
        t_smooth = t_ramp * t_ramp * (3.0 - 2.0 * t_ramp)
        sx_deck = max(0.24, fuselage_outer_x(cy, 0.640, fuse_bvh) - 0.006)
        row = []
        row.append(_clamp_inside_hull(-sx_deck, cy, 0.630, hull_bvh, margin=0.006))
        for j in range(n_cx):
            u = -1.0 + 2.0 * j / (n_cx - 1)
            x = u * sx_deck
            h_top = fuse_bvh.ray_cast(Vector((x, cy, 1.5)), Vector((0.0, 0.0, -1.0)), 2.0)[0]
            z_eyebrow = 0.724 - 0.044 * (u * u)
            z_cowl = (h_top.z - 0.0045) if (h_top is not None and h_top.z > 0.64) else (0.749 - 0.072 * (u * u))
            z_arch = z_eyebrow * (1.0 - t_smooth) + z_cowl * t_smooth
            if h_top is not None and h_top.z > 0.64:
                z_arch = min(z_arch, h_top.z - 0.0045)
            z_arch = max(0.645, z_arch)
            row.append(_clamp_inside_hull(x, cy, z_arch, hull_bvh, margin=0.0045))
        row.append(_clamp_inside_hull(+sx_deck, cy, 0.630, hull_bvh, margin=0.006))
        cowl_rings.append(row)
    c.skin("Forward cowl glare deck", cowl_rings, "black", thickness=0.005, smooth=True)

    # Hull-clamped internal lateral panel surround cheeks closing gap between panel edge and inner tub
    # (strictly inside fuselage skin — zero exterior protrusion!).
    for side in (-1, 1):
        sfx = "R" if side > 0 else "L"
        ck_rings = []
        for cy in (-1.132, -1.080, -1.015, -0.946):
            row_ck = []
            for z in (0.435, 0.520, 0.610, 0.688):
                ox = max(0.248, fuselage_outer_x(cy, z, fuse_bvh) - 0.007)
                x_in = min(0.240, ox - 0.012)
                row_ck.append(_clamp_inside_hull(side * x_in, cy, z, hull_bvh, margin=0.006))
            for z in (0.688, 0.610, 0.520, 0.435):
                ox = max(0.248, fuselage_outer_x(cy, z, fuse_bvh) - 0.007)
                row_ck.append(_clamp_inside_hull(side * ox, cy, z, hull_bvh, margin=0.006))
            if side < 0:
                row_ck.reverse()
            ck_rings.append(row_ck)
        c.skin(f"Forward cheek seal {sfx}", ck_rings, "frame", thickness=0.005, smooth=True)

    # Smooth curved open-cockpit sill combing aprons sealing continuously from inner tub wall
    # right underneath the padded leather coaming rim out to 3.5 mm beneath the outer hull shoulder
    # (eliminates BOTH faceted sawtooth triangles AND outer-rim magenta slivers on 01-fwd/02-fwd-down/06-09!).
    combing_ys = [y_aft + i * (y_fwd - y_aft) / 32 for i in range(33)]
    for side in (-1, 1):
        sfx = "R" if side > 0 else "L"
        comb_rings = []
        for cy in combing_ys:
            sx, sz = cockpit_rim_half_w_and_z(cy)
            ox = fuselage_outer_x(cy, sz - 0.030, fuse_bvh)
            x_in = max(0.14, sx - 0.018)
            x_mid = max(x_in + 0.012, min(ox - 0.012, sx + 0.025))
            x_out = max(x_mid + 0.010, ox - 0.004)
            ht_mid = fuse_bvh.ray_cast(Vector((side * x_mid, cy, 1.5)), Vector((0.0, 0.0, -1.0)), 2.0)[0]
            ht_out = fuse_bvh.ray_cast(Vector((side * x_out, cy, 1.5)), Vector((0.0, 0.0, -1.0)), 2.0)[0]
            z_in_top = sz - 0.008
            z_mid_top = (ht_mid.z - 0.004) if (ht_mid is not None and ht_mid.z > 0.58) else (sz - 0.005)
            z_out_top = (ht_out.z - 0.004) if (ht_out is not None and ht_out.z > 0.55) else (sz - 0.008)
            row_c = [
                _clamp_inside_hull(side * x_in, cy, sz - 0.056, hull_bvh, margin=0.005),
                _clamp_inside_hull(side * x_out, cy, sz - 0.048, hull_bvh, margin=0.005),
                _clamp_inside_hull(side * x_out, cy, z_out_top, hull_bvh, margin=0.004),
                _clamp_inside_hull(side * x_mid, cy, z_mid_top, hull_bvh, margin=0.004),
                _clamp_inside_hull(side * x_in, cy, z_in_top, hull_bvh, margin=0.005),
            ]
            if side < 0:
                row_c.reverse()
            comb_rings.append(row_c)
        c.skin(f"Cockpit sill combing {sfx}", comb_rings, "frame", thickness=0.004, smooth=True)

    # Padded Chestnut-Brown Leather Horseshoe Coaming Rim wrapping continuously around the open
    # cockpit lip strictly in front of the curved aft headrest fairing (cy >= -1.825 -> unbroken pad!).
    coam_pts = []
    side_ys = [-1.290, -1.340, -1.400, -1.480, -1.560, -1.640, -1.720, -1.775]
    for cy in side_ys:
        sx, sz = cockpit_rim_half_w_and_z(cy)
        coam_pts.append(_clamp_inside_hull(-(sx - 0.002), cy, sz + 0.001, hull_bvh, margin=0.005))
    for k in range(1, 24):
        ang = math.pi * k / 24.0
        cx = -0.224 * math.cos(ang)
        cy = -1.775 - 0.048 * math.sin(ang)
        cz = 0.696 + 0.030 * math.sin(ang)
        coam_pts.append(_clamp_inside_hull(cx, cy, cz, hull_bvh, margin=0.005))
    for cy in reversed(side_ys):
        sx, sz = cockpit_rim_half_w_and_z(cy)
        coam_pts.append(_clamp_inside_hull(+(sx - 0.002), cy, sz + 0.001, hull_bvh, margin=0.005))
    c.tube("Padded leather cockpit coaming rim", coam_pts, .018, "leather", 4)
    for ep in (coam_pts[0], coam_pts[-1]):
        c.knob_sculpted("Coaming end cap", ep[0], ep[1], ep[2], .0175, .0175, .0175, "leather")

    # Authentic Fiat Welded Steel-Tube Warren-Truss Sidewall Framing (anchored onto cabin shell!)
    truss_ys = (-1.80, -1.56, -1.32, -1.04)
    for side in (-1, 1):
        sname = "Port" if side < 0 else "Starboard"
        u_nodes, m_nodes, l_nodes = [], [], []
        for ty in truss_ys:
            sb = tub_half_ring(ty)
            l_nodes.append((side * max(0.24, abs(sb[2][0]) - 0.014), ty, sb[2][2] + 0.015))
            m_nodes.append((side * max(0.24, abs(sb[4][0]) - 0.012), ty, sb[4][2]))
            u_nodes.append((side * max(0.20, abs(sb[6][0]) - 0.012), ty, sb[6][2]))
        c.tube(f"{sname} upper longeron", u_nodes, .010, "frame", 3)
        c.tube(f"{sname} mid stringer", m_nodes, .008, "frame", 3)
        c.tube(f"{sname} lower longeron", l_nodes, .010, "frame", 3)
        for idx in range(len(truss_ys)):
            c.rod(f"{sname} vertical truss tube", l_nodes[idx], u_nodes[idx], .0095, "frame", 10)
            if idx + 1 < len(truss_ys):
                # Classic Fiat Warren-truss diagonal bracing tubes
                a_pt = l_nodes[idx] if idx % 2 == 0 else u_nodes[idx]
                b_pt = u_nodes[idx + 1] if idx % 2 == 0 else l_nodes[idx + 1]
                c.rod(f"{sname} Warren diagonal", a_pt, b_pt, .0085, "frame", 10)

    # Ribbed aluminum cockpit floor pan (z = -0.180)
    floor_rings = []
    for y in [yy for yy in ys if -1.81 <= yy <= -0.96]:
        w = min(0.36, max(0.26, fuselage_outer_x(y, -0.180, fuse_bvh) - 0.048))
        floor_rings.append([(-w, y, -0.180), (0.0, y, -0.184), (w, y, -0.180)])
    c.skin("Cockpit floor pan", floor_rings, "paint", thickness=0.008, smooth=False)
    for sx in (-.18, -.09, .09, .18):
        c.rod("Floor stiffening rib", (sx, -1.78, -0.178), (sx, -1.00, -0.178), .0045, "frame", 8)
    c.box("Control torque tunnel", (0.0, -1.36, -0.170), (.072, 0.78, .028), "frame", .004)

    # Fiat CR.42 bucket seat + 8 mm steel seatback armour + brown leather headrest bolster
    c.box("Pilot seat base frame", (0.0, -1.62, -0.115), (.38, .33, .042), "frame", .006)
    for sx in (-.160, .160):
        c.rod("Seat rear leg", (sx, -1.74, -0.180), (sx, -1.70, -0.095), .009, "steel", 10)
        c.rod("Seat front leg", (sx, -1.50, -0.180), (sx, -1.52, -0.095), .009, "steel", 10)
    c.box("Pilot seat cushion", (0.0, -1.61, -0.078), (.35, .30, .038), "khaki_cushion", .012, smooth=True)
    for sx in (-.182, .182):
        c.box("Seat side cheek", (sx, -1.63, -0.030), (.018, .28, .130), "frame", .004)
    c.box("Seat steel armour backrest", (0.0, -1.77, 0.220), (.37, .016, .52), "armour_steel", .004, (math.radians(-10), 0, 0))
    c.box("Seat backrest pad", (0.0, -1.754, 0.215), (.29, .024, .42), "khaki_cushion", .008, (math.radians(-10), 0, 0), smooth=True)
    c.plate("Seat armour headplate", [(-.135, 0.42), (.135, 0.42), (.095, 0.715), (-.095, 0.715)], -1.795, .012, "armour_steel", .003)
    for sx in (-.085, .085):
        c.box(f"Headplate aft rib {'R' if sx > 0 else 'L'}", (sx, -1.805, 0.520), (.014, .036, .140), "frame", .002)
    c.box("Leather headrest bolster", (0.0, -1.775, 0.700), (.165, .052, .088), "leather", .018, smooth=True)
    for side in (-1, 1):
        c.strip(f"Harness shoulder strap {'R' if side > 0 else 'L'}",
                (side * 0.088, -1.725, 0.475), (side * 0.118, -1.62, -0.05), .038, .005, "webbing")

    # Animated Fiat ControlColumn (tubular column + Italian Breda-SAFAT dual-trigger grip)
    stick_piv = (0.0, -1.35, -0.165)
    c.box("Control column floor boot", (0.0, -1.35, -0.160), (.074, .074, .034), "rubber", .008)
    s_parts = [
        c.rod("Fiat control column lower", (0.0, -1.35, -0.160), (0.0, -1.38, 0.08), .015, "frame", 14),
        c.rod("Fiat control column upper", (0.0, -1.38, 0.08), (0.0, -1.43, 0.28), .014, "frame", 14),
        c.rod("Fiat stick grip body", (0.0, -1.43, 0.26), (0.0, -1.445, 0.365), .018, "black", 16),
        c.box("Breda-SAFAT L trigger", (-0.008, -1.456, 0.366), (.014, .018, .016), "red", .003),
        c.box("Breda-SAFAT R trigger", (+0.008, -1.456, 0.366), (.014, .018, .016), "red", .003),
    ]
    c.animated_specs.append(("ControlColumn", s_parts, stick_piv, None))

    # Animated Suspended RudderPedalLeft / RudderPedalRight
    c.rod("Rudder cross tube", (-0.34, -1.045, 0.205), (+0.34, -1.045, 0.205), .012, "steel", 12)
    for side, pname in ((-1, "RudderPedalLeft"), (1, "RudderPedalRight")):
        px = side * 0.165
        p_parts = [
            c.rod(f"Rudder pedal hanger {pname}", (px, -1.045, 0.205), (px, -1.065, 0.015), .009, "steel", 10),
            c.box(f"Fiat cast rudder pedal {pname}", (px, -1.070, 0.030), (.082, .016, .145), "alloy", .003),
            c.box(f"Rudder toe strap {pname}", (px, -1.086, 0.068), (.088, .024, .026), "leather", .003),
        ]
        c.animated_specs.append((pname, p_parts, (px, -1.045, 0.205), None))

    # Port Sidewall: Reversed-Sense Italian Fiat A.74 Throttle Quadrant + Elevator Trim Wheel
    px_wall = -0.355
    c.box("A.74 quadrant housing", (px_wall, -1.36, 0.275), (.056, .22, .095), "frame", .004)
    c.box("A.74 quadrant bracket", (px_wall - 0.065, -1.36, 0.275), (.135, .20, .038), "frame", .003)
    c.placard_side("ThrottleQuad", px_wall + 0.030, -1.36, 0.335, 0.145, 0.033, -1)
    for nm, x_off, z_tip, mat_k in (
        ("ThrottleLever", +0.020, 0.405, "black"),
        ("PropLever", +0.002, 0.390, "yellow"),
        ("MixtureLever", -0.016, 0.378, "red"),
    ):
        piv = (px_wall + x_off, -1.36, 0.285)
        l_parts = [
            c.rod(f"{nm} arm", piv, (px_wall + x_off + 0.012, -1.34, z_tip), .0055, "steel", 10),
            c.knob_sculpted(f"{nm} knob", px_wall + x_off + 0.014, -1.338, z_tip + 0.008, .015, .016, .013, mat_k),
        ]
        c.animated_specs.append((nm, l_parts, piv, None))

    # Elevator Trim Wheel (port aft — anchored into port mid stringer/cabin shell!)
    c.box("Trim mount bracket", (px_wall - 0.055, -1.56, 0.215), (.125, .14, .10), "frame", .003)
    c.placard_side("Trim", px_wall + 0.012, -1.56, 0.295, 0.115, 0.030, -1)
    et_piv = (px_wall + 0.018, -1.55, 0.215)
    before = set(c.group.objects)
    knurled_handwheel(c, "Elevator trim wheel", et_piv, (1, 0, 0), 0.068, 0.008, "black")
    et_parts = [o for o in c.group.objects if o not in before]
    c.animated_specs.append(("ElevatorTrimWheel", et_parts, et_piv, None))

    # Starboard Sidewall: Allocchio Bacchini B.30 Radio, Electrical Switchboard & Oxygen System
    sx_wall = +0.355
    c.box("Allocchio Bacchini B.30 radio", (sx_wall - 0.015, -1.24, 0.275), (.072, .19, .14), "black", .004)
    c.box("Radio mount shelf", (sx_wall + 0.055, -1.24, 0.260), (.155, .20, .026), "frame", .003)
    c.placard_side("Radio", sx_wall - 0.054, -1.24, 0.370, 0.120, 0.030, +1)
    c.box("Electrical switchboard", (sx_wall - 0.008, -1.44, 0.295), (.068, .17, .095), "black", .003)
    c.box("Electrical mount bracket", (sx_wall + 0.045, -1.44, 0.295), (.110, .15, .040), "frame", .003)
    c.rod("Electrical upper hanger", (sx_wall + 0.015, -1.44, 0.335), (sx_wall + 0.065, -1.44, 0.450), .008, "frame", 10)
    c.placard_side("Electrical", sx_wall - 0.044, -1.44, 0.365, 0.130, 0.030, +1)
    for ty in (-1.50, -1.46, -1.42, -1.38):
        c.rod("Electrical toggle", (sx_wall - 0.040, ty, 0.295), (sx_wall - 0.056, ty, 0.302), .0022, "alloy", 8)
    c.box("Oxygen regulator box", (sx_wall - 0.008, -1.62, 0.255), (.068, .10, .095), "blue", .003)
    c.box("Oxygen mount bracket", (sx_wall + 0.045, -1.62, 0.255), (.110, .09, .040), "frame", .003)
    c.placard_side("OxygenValve", sx_wall - 0.044, -1.62, 0.325, 0.105, 0.028, +1)
    # Floor-mounted blue oxygen cylinder resting in dual steel cradles bolted onto Cockpit floor pan
    c.rod("Oxygen cylinder", (sx_wall - 0.095, -1.72, -0.146), (sx_wall - 0.095, -1.46, -0.146), .036, "blue", 14)
    for oy in (-1.66, -1.52):
        c.box("Oxygen floor cradle", (sx_wall - 0.095, oy, -0.164), (.084, .026, .056), "frame", .003)
    corrugated_hose(c, "Oxygen hose", [(sx_wall - 0.038, -1.62, 0.22), (sx_wall - 0.075, -1.60, 0.04), (sx_wall - 0.095, -1.58, -0.11)], .0085, "rubber")


# ---------------------------------------------------------------------------
# Instrument Panel & San Giorgio Tipo B Optical Reflector Gunsight
# ---------------------------------------------------------------------------

def build_panel_and_sight(c: "Cr42ShowcaseCockpit") -> None:
    panel_y = -1.125
    # Positioned right under the aft glare-deck eyebrow lip (y = -1.135) so ALL 14 dials across
    # all 3 rows are 100% unobstructed from hero pilot eye (0.000, -1.560, 0.873)!
    main_outline = [
        (-.242, 0.448), (.242, 0.448),
        (.254, 0.560), (.238, 0.668),
        (.176, 0.708), (-.176, 0.708),
        (-.238, 0.668), (-.254, 0.560),
    ]
    c.panel_plate("Main instrument panel", main_outline, panel_y, .016, "panel", "frame", .003)
    c.panel_plate("Blind-flying subpanel", [(-.132, 0.544), (.132, 0.544), (.132, 0.698), (-.132, 0.698)], panel_y - .004, .005, "blind", "frame", .002)

    for side in (-1, 1):
        c.box(f"Panel mount gusset {'R' if side > 0 else 'L'}", (side * .225, -1.035, 0.545), (.028, .175, .048), "frame", .003)
    c.placard_front("Type", 0.0, panel_y - .007, 0.699, 0.088, 0.020)
    c.placard_front("Weapons", 0.0, panel_y - .006, 0.463, 0.111, 0.025)

    # Top row (z = 0.656): Clock, Altitude, Direction, Horizon, Fuel (460 L) — 100% visible below eyebrow lip!
    c.instrument("Clock", -.172, panel_y - .004, 0.654, .021, None, flange_mat="frame")
    c.instrument("Altitude", -.086, panel_y - .005, 0.656, .027, "needle", flange_mat="frame")
    c.needle("NeedleAltitudeThousands", (-.086, panel_y - .017, 0.656), .027 * .58, width=.0021)
    c.instrument("Direction", .000, panel_y - .005, 0.656, .026, "card", flange_mat="frame")
    c.instrument("Horizon", +.086, panel_y - .005, 0.656, .027, "horizon", flange_mat="frame")
    c.instrument("Fuel", +.172, panel_y - .004, 0.654, .023, "needle", flange_mat="frame")

    # Mid row (z = 0.584): Oxygen, Airspeed (km/h), TurnBank+SlipBall, Climb, Compass
    c.instrument("Oxygen", -.172, panel_y - .004, 0.584, .022, None, flange_mat="frame")
    c.instrument("Airspeed", -.086, panel_y - .005, 0.584, .027, "needle", flange_mat="frame")
    c.instrument("TurnBank", .000, panel_y - .005, 0.584, .027, None, flange_mat="frame")
    c.needle("NeedleTurn", (.000, panel_y - .015, 0.586), .027 * .62, width=.0020)
    c.box("Slip inclinometer housing", (.000, panel_y - .014, 0.569), (.038, .007, .010), "black", .002)
    c.rod("Slip glass tube", (-.015, panel_y - .018, 0.569), (+.015, panel_y - .018, 0.569), .0034, "sight_glass", 12)
    c.live.append(c.knob_sculpted("SlipBall", .000, panel_y - .019, 0.569, .0034, .0034, .0034, "ink"))
    c.instrument("Climb", +.086, panel_y - .005, 0.584, .027, "needle", flange_mat="frame")
    c.instrument("Compass", +.172, panel_y - .004, 0.584, .024, "card", flange_mat="frame")
    c.live[-1].name = "CompassCard"
    c.live[-1].data.name = "CompassCard"

    # Bottom row (z = 0.512): Boost (ata), Rpm (Fiat A.74), OilTemp, Coolant (CHT 0-300 C)
    c.instrument("Boost", -.129, panel_y - .004, 0.512, .025, "needle", flange_mat="frame")
    c.instrument("Rpm", -.043, panel_y - .004, 0.512, .025, "needle", flange_mat="frame")
    c.instrument("OilTemp", +.043, panel_y - .004, 0.512, .025, "needle", flange_mat="frame")
    c.instrument("Coolant", +.129, panel_y - .004, 0.512, .025, "needle", flange_mat="frame")

    # San Giorgio Tipo B Optical Reflector Gunsight centered dead on hero eye boreline (0.000, -1.560, 0.873)!
    # Cantilever bracket bolted cleanly onto Forward cowl glare deck (y = -1.105, z = 0.722) sweeping aft
    # to sy = -1.218 above the panel sightline (zero obstruction of the top row of gauges!).
    eye = pilot_eye_blender(CARD_AUDIT_ID)  # (0.000, -1.560, 0.873)
    sy = -1.218
    c.box("San Giorgio mount bracket", (0.0, -1.095, 0.734), (.068, .085, .022), "frame", .003)
    c.rod("San Giorgio cantilever arm", (0.0, -1.095, 0.738), (0.0, sy + 0.014, 0.785), .016, "frame", 12)
    c.box("San Giorgio Tipo B optical body", (0.0, sy + 0.010, 0.804), (.058, .106, .042), "black", .004)
    c.disk("San Giorgio condenser lens collar", (0.0, sy - 0.002, 0.828), .022, .012, "steel", 20, (0, 0, 1))
    c.knob_sculpted("San Giorgio dimmer rheostat", .034, sy + 0.018, 0.804, .009, .011, .011, "brass")

    hw, hh = 0.034, 0.032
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
        c.rod(f"San Giorgio combiner fork {sfx}", (side * 0.026, sy + 0.004, 0.820), ear_pt, .0038, "black", 10)


# ---------------------------------------------------------------------------
# Conforming Open-Cockpit Wraparound Windscreen (`ArmourPane`) & Inner Frames
# ---------------------------------------------------------------------------

def build_open_windscreen(c: "Cr42ShowcaseCockpit", ext: dict) -> None:
    """Conform `ArmourPane` and riveted `Inner *` frames directly to exterior `Canopy`."""
    canopy_bvh = ext["canopy_bvh"]
    ws_verts = ext["ws_verts"]
    ws_faces = ext["ws_faces"]

    # 1. Exact inset copy of exterior `Canopy` mesh (2.2 mm inward toward cockpit centerline)
    bm = bmesh.new()
    bverts = [bm.verts.new(v) for v in ws_verts]
    bm.verts.ensure_lookup_table()
    for f in ws_faces:
        try:
            bm.faces.new([bverts[i] for i in f])
        except ValueError:
            pass
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.001)
    bm.normal_update()
    # Ensure normals point outward (+Y / +Z / away from cockpit) before insetting inward
    avg_ny = sum(f.normal.y for f in bm.faces) / max(1, len(bm.faces))
    if avg_ny < 0.0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
        bm.normal_update()
    bm.verts.index_update()
    bm.edges.index_update()
    bm.faces.index_update()

    # Inset every vertex 2.2 mm inward along its outward vertex normal
    inset_verts = [tuple(v.co - v.normal * 0.0022) for v in bm.verts]
    inset_faces = [tuple(v.index for v in f.verts) for f in bm.faces]

    # Collect ordered boundary loop of `Canopy` (pick longest connected boundary loop)
    bnd_edges = [e for e in bm.edges if len(e.link_faces) == 1]
    adj: dict[int, list[int]] = {}
    for e in bnd_edges:
        a, b = e.verts[0].index, e.verts[1].index
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    bm.free()

    # Split inset windscreen cleanly into front center (`ArmourPane`) and port/starboard
    # wraparound cheek panes (`HoodPane`) so FighterCockpit's glazing contract finds both
    # exterior panes with 0.0 mm seam gap along the split boundary.
    armour_faces: list[tuple[int, ...]] = []
    hood_faces: list[tuple[int, ...]] = []
    for f in inset_faces:
        cx = sum(inset_verts[i][0] for i in f) / len(f)
        if abs(cx) < 0.145:
            armour_faces.append(f)
        else:
            hood_faces.append(f)
    if not armour_faces or not hood_faces:
        # Fallback: split by median |x| so both meshes are always non-empty
        ordered = sorted(inset_faces, key=lambda f: abs(sum(inset_verts[i][0] for i in f) / len(f)))
        mid = max(1, len(ordered) // 2)
        armour_faces, hood_faces = ordered[:mid], ordered[mid:]

    def _compact(vlist: list[tuple[float, float, float]], flist: list[tuple[int, ...]]):
        used = sorted({i for f in flist for i in f})
        remap = {old: new for new, old in enumerate(used)}
        return [vlist[i] for i in used], [tuple(remap[i] for i in f) for f in flist]

    av, af = _compact(inset_verts, armour_faces)
    hv, hf = _compact(inset_verts, hood_faces)
    armour_obj = c.mesh("ArmourPane", av, af, "glass", smooth=True, split_deg=42.0)
    hood_obj = c.mesh("HoodPane", hv, hf, "glass", smooth=True, split_deg=42.0)
    c.live.append(armour_obj)
    c.live.append(hood_obj)

    # Walk all boundary loops and pick the longest perimeter loop
    visited_bnd: set[int] = set()
    best_loop: list[int] = []
    for start in sorted(adj.keys()):
        if start in visited_bnd:
            continue
        cur, prev = start, -1
        loop_cur: list[int] = []
        for _ in range(len(adj) + 2):
            loop_cur.append(cur)
            visited_bnd.add(cur)
            nbrs = [n for n in adj[cur] if n != prev]
            if not nbrs:
                break
            nxt = nbrs[0]
            if nxt == start:
                break
            prev, cur = cur, nxt
        if len(loop_cur) > len(best_loop):
            best_loop = loop_cur
    loop_idx = best_loop
    print(f"[cr42-cockpit] windscreen boundary loop: {len(loop_idx)} verts (from {len(bnd_edges)} bnd edges)")

    loop_pts = [Vector(inset_verts[i]) for i in loop_idx]
    # Split closed loop cleanly at the two aft-sill corners (port: x < -0.15, y < -1.20, z < 0.72;
    # stbd: x > +0.15, y < -1.20, z < 0.72) into:
    #   (a) Inner AftBow: high aft arched rim connecting port sill corner -> top crown -> stbd sill corner
    #   (b) Inner WindscreenBase: lower sill + curved forward cowl lip connecting stbd sill corner -> nose -> port sill corner
    # Both bars share exact corner vertices AND both anchor onto Forward cowl glare deck -> 0 bar_ends!
    idx_port_aft = min(range(len(loop_pts)), key=lambda i: (loop_pts[i].x + 0.22) ** 2 + (loop_pts[i].y + 1.24) ** 2 + (loop_pts[i].z - 0.705) ** 2)
    idx_stbd_aft = min(range(len(loop_pts)), key=lambda i: (loop_pts[i].x - 0.22) ** 2 + (loop_pts[i].y + 1.24) ** 2 + (loop_pts[i].z - 0.705) ** 2)

    def _arc(i0: int, i1: int) -> list[Vector]:
        n = len(loop_pts)
        out = [loop_pts[i0]]
        cur = i0
        while cur != i1:
            cur = (cur + 1) % n
            out.append(loop_pts[cur])
        return out

    arc_a = _arc(idx_port_aft, idx_stbd_aft)
    arc_b = _arc(idx_stbd_aft, idx_port_aft)
    if max(p.z for p in arc_a) >= max(p.z for p in arc_b):
        aft_bow_pts, base_rim_pts = arc_a, arc_b
    else:
        aft_bow_pts, base_rim_pts = arc_b, arc_a

    # Split base_rim_pts cleanly at the forward nose tip (max y) into port & starboard sill/lip halves
    idx_fwd = max(range(len(base_rim_pts)), key=lambda i: base_rim_pts[i].y)
    sill_seg1 = base_rim_pts[:idx_fwd + 1]
    sill_seg2 = base_rim_pts[idx_fwd:]

    bow_prof = [
        (-0.0065, 0.000), (0.0065, 0.000),
        (0.0072, 0.0025), (0.0062, 0.0085),
        (0.0038, 0.0110), (-0.0038, 0.0110),
        (-0.0062, 0.0085), (-0.0072, 0.0025),
    ]
    sill_prof = [(u * 0.88, v * 0.88) for u, v in bow_prof]

    def _inward_ws(p: Vector) -> Vector:
        ctr = Vector((0.0, -1.24, 0.68))
        d = ctr - p
        return d.normalized() if d.length > 1e-4 else Vector((0.0, -0.5, -0.86))

    shadows = []
    aft_bow_tuples = [tuple(p) for p in aft_bow_pts]
    c.swept_section("Inner AftBow", aft_bow_tuples, bow_prof, _inward_ws,
                    "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6))
    shadows.append(c.tube("AftBow shadow", aft_bow_tuples, .0050, "frame", 3))
    rivet_polyline(c, "Inner AftBow rivet", aft_bow_tuples, _inward_ws, .011, every=3, radius=.0014, skip_ends=2)

    for seg_name, sh_name, seg_pts in (
        ("Inner WindscreenSillA", "WindscreenSillA shadow", sill_seg1),
        ("Inner WindscreenSillB", "WindscreenSillB shadow", sill_seg2),
    ):
        if len(seg_pts) < 2:
            continue
        tups = [tuple(p) for p in seg_pts]
        c.swept_section(seg_name, tups, sill_prof, _inward_ws,
                        "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6))
        shadows.append(c.tube(sh_name, tups, .0045, "frame", 2))

    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))


def build_shadow_proxy(c: "Cr42ShowcaseCockpit", ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    rings = []
    for y in (-1.88, -1.64, -1.40, -1.16, -0.96):
        sx, sz = cockpit_rim_half_w_and_z(y)
        ox = min(fuselage_outer_x(y, sz - 0.02, fuse_bvh), sx + 0.04) - 0.018
        ox_mid = fuselage_outer_x(y, 0.15, fuse_bvh) - 0.022
        rings.append([
            (ox, y, sz - 0.01), (ox_mid, y, 0.15), (ox_mid * 0.68, y, -0.18),
            (-ox_mid * 0.68, y, -0.18), (-ox_mid, y, 0.15), (-ox, y, sz - 0.01),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [(-.242, 0.448), (.242, 0.448), (.238, 0.668), (.176, 0.708), (-.176, 0.708), (-.238, 0.668)], -1.115, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [(-.135, 0.42), (.135, 0.42), (.095, 0.715), (-.095, 0.715)], -1.805, .012, "frame", 0))


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="cr42_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "cr42_cockpit_atlas.png")
        subprocess.run(["python3", __file__, "--gen-maps-dir", str(tmp_dir), "--atlas-out", atlas_path], check=True)
        surface_maps = {
            k: (str(tmp_dir / f"{k}_alb.png"), str(tmp_dir / f"{k}_nrm.png"), str(tmp_dir / f"{k}_orm.png"))
            for k in ("crinkle", "metal", "frame", "steel", "leather", "rubber")
        }
        c = Cr42ShowcaseCockpit(atlas_path, surface_maps)
        build_tub_and_controls(c, ext)
        build_open_windscreen(c, ext)
        build_panel_and_sight(c)
        build_shadow_proxy(c, ext)
        c.export(output)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_cr42_atlas(gargs.atlas_out)
        generate_cr42_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None)
    parser.add_argument("--exterior", type=Path, default=Path("game/assets/aircraft/cr42/model/cr42_lod0.glb"))
    parser.add_argument("--output", type=Path, default=Path("game/assets/aircraft/cr42/model/cr42_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
