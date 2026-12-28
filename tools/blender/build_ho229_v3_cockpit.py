"""Build the showcase Horten Ho 229 V3 (Go 229 A-0) 3D Hero Cockpit (Spec 0016).

Standalone showcase cockpit builder conformed directly to `ho229-v3_lod0.glb`
exterior BVHs (`Canopy`, `CanopyHoodGlass`, `FuselageFront`, `FuselageCenter`,
`FuselageRear`):
- Welded RLM 02 tubular steel center-section spaceframe truss with gussets &
  clamp brackets, moulded birch plywood floor decking & side liners, bare-alloy
  Jumo 004B firewall shrouds, sealed forward firewall & glare shield.
- Semi-reclined Gotha ejection seat on twin inclined tubular steel guide rails,
  bolted rear head/back armour bulkhead, leather headrest & 4-point Luftwaffe
  harness.
- Low-slung KG 13B `ControlColumn` well below pilot sightline + cast Luftwaffe
  `RudderPedalLeft/Right` + animated twin Jumo 004B `ThrottleLever`,
  `ElevatorTrimWheel`, `RudderTrimWheel`, `FlapLever`, `GearLever`, twin Riedel
  starters, fuel cocks, braking-chute T-handle, Bordnetz breaker rack, FuG 16ZY
  radio, 2x MK 103 SZKK counter, Höhenatemgerät O2 regulator & hose.
- Stepped canted RLM 66 crinkle `Gerätebrett` with recessed `tier2_instrument`
  bezels, all 14 `Fit.Me262` live moving nodes (`3-15k RPM`, `300-900 C EGT`,
  `0-1000 km/h`, `HorizonBall`, `SlipBall`, `DirectionCard`, `Gear*` lamps).
- Sharply raked armoured windscreen (`ArmourPane` + thick green `ArmourEdge` +
  `QuarterPanes` + `HoodPane` + swept U-channel interior framing) and centered
  Revi 16B reflector gunsight (`ReflectorPane` on pilot eye line).
- 2048x2048 7x7 Luftwaffe dial/placard atlas, 6x 512x512 procedural albedo +
  normal + ORM PBR surface maps, and vertex-color `ContactAO`.

100% original geometry & procedural textures (Protected ADR-0015).
Zero external downloaded images, zero swastikas.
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
    import bpy
    from mathutils import Euler, Matrix, Vector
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
    from build_bf109_cockpit import (  # noqa: E402
        cable_loom,
        corrugated_hose,
        knurled_handwheel,
    )
    from build_me262_cockpit import (  # noqa: E402
        TIER2_BEZEL_CODE,
        hinged_sun_filter,
        node_gusset,
        rivet_polyline,
        tier2_instrument,
    )
    from gunsight_geometry import corner_ear  # noqa: E402


# ---------------------------------------------------------------------------
# 2048x2048 Showcase Horten Ho 229 V3 Twin-Jumo 004B Dial & Placard Atlas (7x7)
# Calibrated 1:1 to FighterCockpit.cs Fit.Me262 sweeps.
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "ho229-v3"
ART_PX = 512

HO229_DIALS: dict[str, tuple] = {
    "Airspeed": (
        "FAHRT", "km/h",
        (0, 100, 200, 300, 400, 500, 600, 700, 800, 900, 1000),
        (-150, -120, -90, -60, -30, 0, 30, 60, 90, 120, 150),
        2,
    ),
    "Horizon": ("", "", (), (), 1),
    "Climb": (
        "STEIGT/SINKT", "m/s",
        (30, 20, 10, 5, 0, 5, 10, 20, 30),
        (-139, -107, -71, -43, 0, 43, 71, 107, 139),
        2,
    ),
    "Altitude": ("HÖHE", "100 m", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "km", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("KURS", "", (), (), 1),
    "Compass": ("", "", ("N", 3, 6, "O", 12, 15, "S", 21, 24, "W", 30, 33), tuple(range(0, 360, 30)), 3),
    "Homing": ("AFN 2", "ZIELFLUG", (), (), 1),
    "Staurohr": ("STAUROHR", "HEIZUNG", (), (), 1),
    "Clock": ("BORDUHR", "Bo-Uk 1", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "RpmLeft": ("DREHZAHL L", "x1000 U/min", (3, 5, 7, 9, 11, 13, 15), tuple(range(-135, 136, 45)), 4),
    "RpmRight": ("DREHZAHL R", "x1000 U/min", (3, 5, 7, 9, 11, 13, 15), tuple(range(-135, 136, 45)), 4),
    "GasTempLeft": ("ABGASTEMP. L", "°C x100", (3, 4, 5, 6, 7, 8, 9), tuple(range(-135, 136, 45)), 2),
    "GasTempRight": ("ABGASTEMP. R", "°C x100", (3, 4, 5, 6, 7, 8, 9), tuple(range(-135, 136, 45)), 2),
    "FuelFront": ("KRAFTSTOFF", "VORN · x100 L", (0, 2, 4, 6, 9), (-135, -67.5, 0, 67.5, 135), 4),
    "FuelRear": ("KRAFTSTOFF", "HINTEN · x100 L", (0, 2, 4, 6, 9), (-135, -67.5, 0, 67.5, 135), 4),
    "FuelPressure": ("EINSPR.-DRUCK", "atü", (0, 15, 30, 45, 60), (-135, -67.5, 0, 67.5, 135), 3),
    "OilPressureL": ("ÖLDRUCK L", "kg/cm²", (0, 2, 4, 6, 8), (-135, -67.5, 0, 67.5, 135), 4),
    "OilPressureR": ("ÖLDRUCK R", "kg/cm²", (0, 2, 4, 6, 8), (-135, -67.5, 0, 67.5, 135), 4),
    "Stabiliser": ("HÖHENTRIMM", "KOPF / SCHWANZ", ("-6", "-3", "0", "+3", "+6"), (-65, -32.5, 0, 32.5, 65), 3),
    "RudderTrim": ("BREMSKLAPPEN", "LINKS / RECHTS", ("L", "", "0", "", "R"), (-65, -32.5, 0, 32.5, 65), 3),
    "Oxygen": ("SAUERSTOFF", "kg/cm²", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "OxygenFlow": ("ATEMWÄCHTER", "DURCHFLUSS", (), (), 1),
}

HO229_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(120, 150, (198, 46, 36))],
    "RpmLeft": [(-67.5, -6.75, (64, 154, 72)), (-6.75, 0.0, (208, 164, 52)), (0.0, 135, (198, 46, 36))],
    "RpmRight": [(-67.5, -6.75, (64, 154, 72)), (-6.75, 0.0, (208, 164, 52)), (0.0, 135, (198, 46, 36))],
    "GasTempLeft": [(-90.0, 0.0, (64, 154, 72)), (0.0, 22.5, (208, 164, 52)), (22.5, 135, (198, 46, 36))],
    "GasTempRight": [(-90.0, 0.0, (64, 154, 72)), (0.0, 22.5, (208, 164, 52)), (22.5, 135, (198, 46, 36))],
    "FuelFront": [(-135, -82, (198, 46, 36))],
    "FuelRear": [(-135, -82, (198, 46, 36))],
    "Oxygen": [(-135, -80, (198, 46, 36)), (-45, 135, (56, 136, 186))],
}

FL_CODES: dict[str, str] = {
    "Airspeed": "Fl.22234",
    "Altitude": "Fl.22320",
    "Climb": "Fl.22382",
    "RpmLeft": "Jumo 004B · Fl.20280",
    "RpmRight": "Jumo 004B · Fl.20280",
    "GasTempLeft": "Fl.20355",
    "GasTempRight": "Fl.20355",
    "FuelFront": "Fl.20723",
    "FuelRear": "Fl.20723",
    "FuelPressure": "Fl.20515",
    "OilPressureL": "Fl.20512",
    "OilPressureR": "Fl.20512",
    "Oxygen": "Fl.30420",
}

HO229_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "TypePlate": ("HORTEN Ho 229 V3 · GOTHA", "2× JUMO 004 B · VNE 972 KM/H", 4.6, "dark"),
    "Power": ("SCHUBHEBEL JUMO 004 B", "LANGSAM GAS GEBEN!", 4.5, "yellow"),
    "Starter": ("ANLASSER RIEDEL L / R", "B4 ANLASS · J2 BETRIEB", 3.6, "dark"),
    "FuelCock": ("KRAFTSTOFFHAHN", "ZU · ANL. · AUF", 3.5, "yellow"),
    "Trim": ("ELEVON-TRIMMUNG", "KOPF / SCHWANZ · BREMSKL.", 3.6, "dark"),
    "Chute": ("BREMSSCHIRM", "ZIEHEN BEI LANDUNG", 3.4, "red"),
    "Gear": ("FAHRWERK BUGRAD", "EIN / AUS", 3.8, "dark"),
    "Szkk2": ("SZKK · 2× MK 103", "30 MM · 120 SCHUSS", 3.2, "dark"),
    "Electrical": ("BORDNETZ SELBSTSCHALTER", "JUMO L/R · REVI · FuG · LICHT", 4.8, "dark"),
    "Radio": ("FuG 16 ZY", "FERN / NAH / Y / FT", 4.2, "dark"),
    "CanopyRelease": ("KABINENABWURF", "ROTEN GRIFF ZIEHEN", 3.6, "red"),
    "EjectSeat": ("SCHLEUDERSITZ GOTHA", "VOR AUSSTIEG HAUBE ABW.", 3.8, "red"),
    "OxygenPlate": ("HÖHENATEMGERÄT", "SAUERSTOFF AUF / ZU", 3.6, "blue"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(HO229_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(HO229_PLACARDS, len(ATLAS_SLOTS))})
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


def generate_ho229_atlas(path: str) -> None:
    """Paint the 2048x2048 7x7 showcase Horten Ho 229 V3 twin-jet dial & placard atlas."""
    from PIL import Image, ImageDraw
    from cockpit_card_audit import WIDE_STRIP_ASPECT, letterbox_square, strip_size, wide_strip

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (22, 24, 26))
    fonts = {s: _load_pil_font(s) for s in (16, 18, 20, 22, 24, 26, 28, 32, 34, 36)}
    c = ART_PX * 0.5

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(HO229_DIALS.items()):
        rng = random.Random(idx * 139 + 2293)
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
        ink = (238, 232, 188)
        muted = (168, 166, 142)
        label, unit, marks, angles, divisions = spec
        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(54, 58, 62), width=2)

        for a0, a1, col in HO229_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=11)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 188)), fill=ink, width=7)
            if str(mark):
                fsize = 22 if name == "Airspeed" else (34 if len(marks) <= 8 else 26)
                rad_txt = 150 if name == "Airspeed" else 154
                draw.text(dial_pt(angle, rad_txt), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle:
                    for k in range(1, divisions):
                        sub = angle + (end - angle) * k / divisions
                        is_half = divisions % 2 == 0 and k == divisions // 2
                        r_in = 197 if is_half else 207
                        draw.line(
                            (dial_pt(sub, 223), dial_pt(sub, r_in)),
                            fill=ink if is_half else muted,
                            width=4 if is_half else 3,
                        )

        if name not in {"Horizon", "Direction", "Compass", "AltitudeThousands", "OxygenFlow", "Staurohr"}:
            for sx, sy in ((c - 28, c + 48), (c + 28, c + 48)):
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(46, 50, 54), outline=(82, 86, 90), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(16, 18, 20), width=2)

        if label and name not in {"Staurohr", "OxygenFlow"}:
            f_lbl = fonts[24 if len(label) > 12 else (28 if len(label) > 9 else 32)]
            draw.text((c, 192), label, font=f_lbl, fill=ink, anchor="mm")
        if unit and name not in {"Staurohr", "OxygenFlow"}:
            draw.text((c, 326), unit, font=fonts[22], fill=muted, anchor="mm")
        if name in FL_CODES:
            draw.text((c, 392), FL_CODES[name], font=fonts[16], fill=(120, 124, 118), anchor="mm")

        if name == "Horizon":
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                draw.line((dial_pt(ang, 214), dial_pt(ang, 184 if ang == 0 else 192)),
                          fill=ink, width=6 if ang in (-30, 0, 30) else 4)
            draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)
        elif name == "Direction":
            draw.rounded_rectangle((96, 150, 416, 336), radius=18, fill=(34, 38, 42), outline=muted, width=5)
            draw.line((c, 160, c, 194), fill=ink, width=6)
        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(66, 72, 74), width=2)
            for ang in (0, 90, 180, 270):
                draw.line((dial_pt(ang, 126), dial_pt(ang, 48)), fill=(108, 114, 108), width=3)
            draw.line((dial_pt(0, 134), dial_pt(0, 42)), fill=(238, 226, 174), width=6)
        elif name == "Homing":
            draw.ellipse((c - 170, c - 170, c + 170, c + 170), outline=muted, width=4)
            draw.line((c - 150, c, c + 150, c), fill=muted, width=3)
            draw.line((c, c - 150, c, c + 150), fill=muted, width=3)
            draw.line((c - 8, c - 140, c + 12, c + 140), fill=ink, width=7)
            draw.line((c - 138, c + 14, c + 138, c - 10), fill=(214, 170, 64), width=6)
        elif name == "Altitude":
            draw.rounded_rectangle((c + 56, c - 26, c + 144, c + 26), radius=8,
                                   fill=(36, 40, 42), outline=muted, width=3)
            draw.text((c + 100, c), "1013", font=fonts[20], fill=ink, anchor="mm")
        elif name in {"OilPressureL", "OilPressureR", "FuelPressure", "Oxygen", "Clock"}:
            ang_park = {"OilPressureL": 18.0, "OilPressureR": 20.0, "FuelPressure": 30.0,
                        "Oxygen": 42.0, "Clock": 312.0}[name]
            draw.line((dial_pt(ang_park + 180, 38), dial_pt(ang_park, 176)), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 40), outline=ink, width=3)
        elif name == "Staurohr":
            draw.ellipse((c - 72, c - 72, c + 72, c + 72), fill=(26, 28, 30), outline=ink, width=5)
            draw.rectangle((c - 18, c - 52, c + 18, c + 52), fill=(234, 224, 172))
            draw.text((c, 118), "STAUROHR", font=fonts[24], fill=ink, anchor="mm")
            draw.text((c, 392), "HEIZUNG", font=fonts[20], fill=muted, anchor="mm")
        elif name == "OxygenFlow":
            draw.ellipse((c - 86, c - 86, c + 86, c + 86), fill=(26, 30, 34), outline=(88, 136, 172), width=6)
            draw.rectangle((c - 44, c - 14, c + 44, c + 14), fill=(224, 220, 192))
            draw.text((c, 118), "ATEMWÄCHTER", font=fonts[24], fill=ink, anchor="mm")
            draw.text((c, 392), "DURCHFLUSS", font=fonts[20], fill=muted, anchor="mm")

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    bg_map = {"dark": (30, 33, 36), "red": (118, 26, 22), "yellow": (136, 102, 24), "blue": (32, 66, 94)}
    fg_map = {
        "dark": ((230, 226, 206), (176, 178, 170), (144, 148, 152)),
        "red": ((244, 238, 226), (224, 204, 194), (218, 198, 188)),
        "yellow": ((24, 24, 22), (44, 40, 28), (64, 56, 36)),
        "blue": ((236, 240, 244), (192, 212, 228), (168, 194, 214)),
    }
    for name, (l1, l2, aspect, style) in HO229_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        bg = bg_map[style]
        fg1, fg2, brd = fg_map[style]
        strip = Image.new("RGB", (w_px, h_px), bg)
        d = ImageDraw.Draw(strip)
        d.rounded_rectangle((8, 8, w_px - 8, h_px - 8), radius=12, outline=brd, width=5)
        for rx, ry in ((24, 24), (w_px - 24, 24), (24, h_px - 24), (w_px - 24, h_px - 24)):
            d.ellipse((rx - 7, ry - 7, rx + 7, ry + 7), fill=brd, outline=(18, 20, 22), width=2)

        def _fit(text: str, start_px: int, max_w: float):
            sz = start_px
            while sz > 12:
                f = _load_pil_font(sz)
                bb = d.textbbox((0, 0), text, font=f)
                if (bb[2] - bb[0]) <= max_w:
                    return f
                sz -= 2
            return _load_pil_font(12)

        f1 = _fit(l1, max(18, int(h_px * 0.30)), w_px - 96)
        f2 = _fit(l2, max(14, int(h_px * 0.21)), w_px - 96)
        d.text((w_px * 0.5, h_px * 0.34), l1, font=f1, fill=fg1, anchor="mm")
        d.line((44, h_px * 0.56, w_px - 44, h_px * 0.56), fill=brd, width=2)
        d.text((w_px * 0.5, h_px * 0.76), l2, font=f2, fill=fg2, anchor="mm")
        if aspect >= WIDE_STRIP_ASPECT:
            strip = wide_strip(_load_pil_font, (w_px, h_px), l1, l2, bg, fg1, brd)
        paste_tile(slot, letterbox_square(strip, bg))

    atlas.save(path)


def generate_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize 6 seamless 512x512 PBR surface map sets (albedo + normal + ORM)."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(2293)
    n = 512
    yy, xx = np.mgrid[0:n, 0:n]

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

    def _pack(key: str, alb: np.ndarray, h: np.ndarray, nrm_s: float, r_base: float, r_amp: float, met: int):
        nrm = _height_to_normal(h, nrm_s)
        orm = np.zeros((n, n, 3), dtype=np.uint8)
        orm[..., 0] = 255
        orm[..., 1] = np.clip(r_base + h * r_amp, 50, 245)
        orm[..., 2] = met
        p_a, p_n, p_o = str(tmp_dir / f"{key}_alb.png"), str(tmp_dir / f"{key}_nrm.png"), str(tmp_dir / f"{key}_orm.png")
        Image.fromarray(alb, "RGB").save(p_a)
        Image.fromarray(nrm, "RGB").save(p_n)
        Image.fromarray(orm, "RGB").save(p_o)
        return (p_a, p_n, p_o)

    # 1. RLM 66 matte crinkle-enamel panel
    ch = 0.55 * _tile_noise(160) + 0.35 * _tile_noise(96) + 0.20 * _tile_noise(32)
    c_alb = np.stack([np.clip(46 + ch * 22, 24, 72), np.clip(51 + ch * 22, 28, 76), np.clip(56 + ch * 24, 32, 82)], -1).astype(np.uint8)

    # 2. RLM 02 welded steel-tube truss & primer (#676d5d)
    th = 0.28 * _tile_noise(128) + 0.44 * _tile_noise(32) + 0.28 * _tile_noise(12)
    t_alb = np.stack([np.clip(98 + th * 24, 64, 132), np.clip(104 + th * 24, 70, 138), np.clip(88 + th * 20, 58, 118)], -1).astype(np.uint8)

    # 3. Moulded birch plywood interior decking (varnished Horten wood grain!)
    grain = np.sin((yy * 0.14 + _tile_noise(24) * 9.0) + np.sin(xx * 0.04) * 1.4).astype(np.float32) * 0.45
    ph = grain * 0.55 + _tile_noise(64) * 0.35 + _tile_noise(16) * 0.25
    p_alb = np.stack([np.clip(124 + ph * 34, 74, 166), np.clip(102 + ph * 28, 58, 140), np.clip(74 + ph * 22, 42, 108)], -1).astype(np.uint8)

    # 4. RLM 66 satin canopy & structural frame
    fh = 0.24 * _tile_noise(96) + 0.42 * _tile_noise(24)
    f_alb = np.stack([np.clip(55 + fh * 20, 34, 82), np.clip(60 + fh * 20, 38, 86), np.clip(66 + fh * 22, 42, 92)], -1).astype(np.uint8)

    # 5. Brushed steel hardware & ejection rails
    streak = np.asarray(
        Image.fromarray(((rng.normal(0.0, 1.0, (16, 128)) + 3.0) / 6.0 * 255).clip(0, 255).astype(np.uint8))
        .resize((n, n), Image.Resampling.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5
    sh = 0.55 * streak + 0.35 * _tile_noise(128) + 0.10 * _tile_noise(24)
    s_alb = np.stack([np.clip(122 + sh * 34, 72, 168), np.clip(126 + sh * 34, 76, 172), np.clip(124 + sh * 34, 74, 170)], -1).astype(np.uint8)

    # 6. Vulcanized ribbed rubber (boot, gaskets, O2 hose)
    rh = 0.35 * np.sin(yy * (math.tau * 24.0 / n)).astype(np.float32) + 0.45 * _tile_noise(128) + 0.20 * _tile_noise(48)
    r_alb = np.stack([np.clip(30 + rh * 12, 16, 48), np.clip(32 + rh * 12, 18, 50), np.clip(33 + rh * 12, 18, 52)], -1).astype(np.uint8)

    return {
        "crinkle": _pack("crinkle", c_alb, ch, 3.2, 174, 32, 18),
        "truss": _pack("truss", t_alb, th, 1.4, 138, 26, 44),
        "plywood": _pack("plywood", p_alb, ph, 1.6, 152, 28, 6),
        "frame": _pack("frame", f_alb, fh, 1.15, 114, 26, 70),
        "steel": _pack("steel", s_alb, sh, 1.8, 92, 36, 210),
        "rubber": _pack("rubber", r_alb, rh, 2.4, 212, 20, 4),
    }


# ---------------------------------------------------------------------------
# Exterior BVH Extraction & Canopy Sampling
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    reset_scene()
    res = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in res:
        raise RuntimeError(f"Could not import {exterior_path}: {res}")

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

    return {
        "windscreen_bvh": make_bvh(("Canopy",)),
        "hood_bvh": make_bvh(("CanopyHoodGlass",)),
        "canopy_bvh": make_bvh(("Canopy", "CanopyHoodGlass")),
        "hull_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear", "Canopy", "CanopyHoodGlass")),
    }


def snap_to_bvh(pt, bvh: BVHTree) -> Vector:
    loc, _, _, _ = bvh.find_nearest(Vector(pt))
    return Vector(loc) if loc is not None else Vector(pt)


def canopy_sill_at(y: float) -> tuple[float, float]:
    """Smooth interior cockpit sill (half_w, z) along the Ho 229 V3 bay y in [1.24, 3.22]."""
    if y <= 1.78:
        t = max(0.0, (y - 1.24) / (1.78 - 1.24))
        return 0.376 + 0.036 * t, 0.742 + 0.066 * t
    if y <= 2.60:
        t = (y - 1.78) / (2.60 - 1.78)
        return 0.412 - 0.004 * t, 0.808 + 0.078 * t
    t = min(1.0, (y - 2.60) / (3.22 - 2.60))
    return 0.408 - 0.165 * (t ** 1.35), 0.886 - 0.022 * t


def _clamp_inside_hull(x: float, y: float, z: float, hull_bvh: BVHTree, margin: float = 0.012) -> tuple[float, float, float]:
    """Ensure point (x, y, z) lies strictly at least *margin* inside exterior hull_bvh."""
    sx = 1.0 if x >= 0.0 else -1.0
    hx, _, _, _ = hull_bvh.ray_cast(Vector((sx * 1.5, y, z)), Vector((-sx, 0.0, 0.0)), 1.6)
    if hx is not None and abs(x) > abs(hx.x) - margin:
        x = sx * max(0.0, abs(hx.x) - margin)
    ht, _, _, _ = hull_bvh.ray_cast(Vector((x, y, 1.8)), Vector((0.0, 0.0, -1.0)), 2.0)
    if ht is not None and z > ht.z - margin:
        z = ht.z - margin
    return (x, y, z)


def sample_canopy_ring(y: float, bvh: BVHTree, count: int = 41, inset: float = 0.0045) -> list[tuple[float, float, float]]:
    """Sample symmetric starboard-to-port interior canopy cross-section on *bvh* at *y*."""
    sx, sz = canopy_sill_at(y)
    origin = Vector((0.0, y, sz + 0.004))
    raw: list[Vector] = []
    for i in range(count):
        th = math.pi * i / (count - 1)
        d = Vector((math.cos(th), 0.0, math.sin(th))).normalized()
        hit, _, _, _ = bvh.ray_cast(origin, d, 1.0)
        if hit is not None:
            p = Vector((hit.x, y, hit.z))
        else:
            p = snap_to_bvh(origin + d * 0.36, bvh)
            p = Vector((p.x, y, p.z))
            p_near = snap_to_bvh(p, bvh)
            if (p_near - p).length > 0.004:
                p = p_near
        rad = p - origin
        if rad.length > inset * 2.0:
            p = origin + rad * ((rad.length - inset) / rad.length)
        raw.append(p)
    half = count // 2
    sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * count
    for i in range(half):
        a, b = raw[i], raw[count - 1 - i]
        x = 0.5 * (abs(a.x) + abs(b.x))
        z = 0.5 * (a.z + b.z)
        sym[i] = (x, y, z)
        sym[count - 1 - i] = (-x, y, z)
    sym[half] = (0.0, y, raw[half].z)
    return sym


# ---------------------------------------------------------------------------
# Showcase Ho 229 V3 Cockpit Builder Context
# ---------------------------------------------------------------------------


class Ho229ShowcaseCockpit:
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
        tr_a, tr_n, tr_o = surface_maps["truss"]
        pl_a, pl_n, pl_o = surface_maps["plywood"]
        fr_a, fr_n, fr_o = surface_maps["frame"]
        st_a, st_n, st_o = surface_maps["steel"]
        rb_a, rb_n, rb_o = surface_maps["rubber"]

        self.mat = {
            "panel": image_material("Ho229PanelCrackle", cr_a, cr_n, uv_scale=4.2, orm_path=cr_o),
            "blind": image_material("Ho229BlindCrackle", cr_a, cr_n, uv_scale=4.8, orm_path=cr_o),
            "paint": image_material("Ho229Rlm02Truss", tr_a, tr_n, uv_scale=2.8, orm_path=tr_o),
            "plywood": image_material("Ho229BirchPlywood", pl_a, pl_n, uv_scale=2.2, orm_path=pl_o),
            "frame": image_material("Ho229Rlm66Frame", fr_a, fr_n, uv_scale=3.0, orm_path=fr_o),
            "flange": material("Ho229Rlm66FrameFlange", (.026, .030, .034), .42, .28),
            "black": material("Ho229Bakelite", (.020, .018, .017), .36, .02),
            "steel": image_material("Ho229Steel", st_a, st_n, uv_scale=4.0, orm_path=st_o),
            "alloy": material("Ho229Alloy", (.42, .44, .42), .30, .86),
            "zinc": material("Ho229Fasteners", (.26, .27, .24), .42, .68),
            "brass": material("Ho229Brass", (.38, .24, .075), .36, .82),
            "copper": material("Ho229Copper", (.44, .19, .09), .38, .80),
            "oxide": material("Ho229BrownPrimer", (.155, .065, .042), .54, .22),
            "red": material("Ho229Red", (.42, .034, .020), .40, .05),
            "yellow": material("Ho229Yellow", (.72, .44, .028), .44, .02),
            "blue": material("Ho229SlateBlue", (.045, .085, .120), .46, .18),
            "leather": material("Ho229Leather", (.044, .031, .022), .72, .0),
            "webbing": material("Ho229Webbing", (.28, .23, .13), .88, .0, double_sided=True),
            "rubber": image_material("Ho229Rubber", rb_a, rb_n, uv_scale=6.0, orm_path=rb_o),
            "ink": material("Ho229Needle", (.84, .80, .60), .52, .04),
            "armour_edge": material("Ho229ArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "refl_edge": material("Ho229ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "sun_filter": material("Ho229SunFilterGlass", (.04, .07, .045), .08, .05, alpha=.66, double_sided=True),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("Ho229DialAtlas", atlas_path, roughness=.66, metallic=.04),
        }
        for key, mat in self.mat.items():
            if key not in {"glass", "sun_filter", "armour_edge", "refl_edge", "dial"}:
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
            kind = ("needle" if name.startswith("Needle")
                    else "rotor" if name in {"DirectionCard", "CompassCard"} else "card")
        self.cards.add(obj, facing, kind)
        return obj

    def placard_uv_map(self, slot_key: str):
        spec = HO229_PLACARDS.get(slot_key)
        return placard_uv_corners(spec[2]) if spec else ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))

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

    def strip(self, name: str, a, b, width: float, depth: float, mat_key: str):
        a_v, b_v = Vector(a), Vector(b)
        obj = self.box(name, (a_v + b_v) / 2, (width, (b_v - a_v).length, depth), mat_key, min(width, depth) * .22)
        obj.rotation_mode = "QUATERNION"
        obj.rotation_quaternion = (b_v - a_v).to_track_quat("Y", "Z")
        return obj

    def swept_section(self, name: str, points, profile_2d, inward_fn, mat_key: str, split_deg: float = 28.0,
                      flange_mat: str | None = None, flange_edges=()):
        pts = [Vector(p) for p in points]
        n_pts, n_prof = len(pts), len(profile_2d)
        verts, prev_v = [], None
        for i, p in enumerate(pts):
            t = (pts[1] - pts[0] if i == 0 else (pts[-1] - pts[-2] if i == n_pts - 1 else pts[i + 1] - pts[i - 1])).normalized()
            raw_v = Vector(inward_fn(p)).normalized()
            v = raw_v - t * raw_v.dot(t)
            v = (prev_v if prev_v is not None else Vector((0.0, 0.0, -1.0))) if v.length_squared < 1e-8 else v.normalized()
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
        ] + [tuple(range(n_prof - 1, -1, -1)), tuple((n_pts - 1) * n_prof + j for j in range(n_prof))]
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
        self.rod("Recessed slot", center - along * r * .62, center + along * r * .62, .0004, "black", 4)

    def rivet(self, name: str, p, normal, radius: float = .0022, mat_key: str = "zinc"):
        axis = Vector(normal).normalized()
        u = axis.cross(Vector((0, 1, 0)) if abs(axis.y) < .9 else Vector((1, 0, 0))).normalized()
        v = axis.cross(u)
        rings, n = [(1.0, 0.0), (.78, .35), (.32, .52)], 8
        verts = [Vector(p) + radius * (h * axis + rr * (math.cos(a) * u + math.sin(a) * v))
                 for rr, h in rings for a in (math.tau * i / n for i in range(n))]
        faces = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
                 for i in range(len(rings) - 1) for j in range(n)] + [tuple((len(rings) - 1) * n + i for i in range(n))]
        return self.mesh(name, verts, faces, mat_key, smooth=True)

    def skin(self, name: str, rings, mat_key: str, thickness: float = 0.0, smooth: bool = True):
        n = len(rings[0])
        obj = self.mesh(
            name, [v for ring in rings for v in ring],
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
        pts = [(x - hw, y + hh * st, z - hh * ct), (x + hw, y + hh * st, z - hh * ct),
               (x + hw, y - hh * st, z + hh * ct), (x - hw, y - hh * st, z + hh * ct)]
        return self.badge(key, pts)

    def placard_console(self, key: str, x: float, y: float, z: float, len_y: float, depth_x: float, side: int):
        self.box(f"{key} backing", (x, y, z - .0020), (depth_x + .004, len_y + .004, .0035), "steel", .0008)
        hy, hx = len_y * 0.5, depth_x * 0.5
        pts = ([(x + hx, y - hy, z), (x + hx, y + hy, z), (x - hx, y + hy, z), (x - hx, y - hy, z)]
               if side < 0 else
               [(x - hx, y + hy, z), (x - hx, y - hy, z), (x + hx, y - hy, z), (x + hx, y + hy, z)])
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

    def needle(self, name: str, xyz, r: float, width: float = .0015):
        outline = [(-width, -.22 * r), (width, -.22 * r), (width, .54 * r), (0, .93 * r), (-width, .54 * r)]
        obj = self.card(name, [(x, 0, z) for x, z in outline], [tuple(range(len(outline)))], "ink")
        obj.location = xyz
        self.live.append(obj)
        return obj

    def knob_sculpted(self, name: str, cx: float, cy: float, cz: float, rx: float, ry: float, rz: float, mat_key: str):
        n_u, n_v, verts = 18, 10, []
        for i in range(n_v):
            phi = -math.pi * 0.5 + math.pi * i / (n_v - 1)
            cp, sp = math.cos(phi), math.sin(phi)
            sy, cr = math.copysign(abs(sp) ** 0.72, sp), abs(cp) ** 0.72
            for j in range(n_u):
                th = math.tau * j / n_u
                verts.append((cx + rx * cr * math.cos(th), cy + ry * sy, cz + rz * cr * math.sin(th)))
        faces = [(i * n_u + j, i * n_u + (j + 1) % n_u, (i + 1) * n_u + (j + 1) % n_u, (i + 1) * n_u + j)
                 for i in range(n_v - 1) for j in range(n_u)]
        return self.mesh(name, verts, faces, mat_key, smooth=True)

    def instrument(self, name: str, x: float, y: float, z: float, r: float, action: str | None = None,
                   tile: str | None = None, flange_mat: str = "frame"):
        tier2_instrument(self, name, x, y, z, r, action, tile, flange_mat, .95,
                         TIER2_BEZEL_CODE.get(name), flange_frac=2.04)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Ho229DialAtlas"), -1)
        mw = obj.matrix_world
        for poly in mesh.polygons:
            if poly.material_index == dial_idx:
                continue
            n = poly.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for li in poly.loop_indices:
                v = mw @ mesh.vertices[mesh.loops[li].vertex_index].co
                uv_data[li].uv = (v.x, v.y) if (az >= ax and az >= ay) else ((v.y, v.z) if ax >= ay else (v.x, v.z))

    def _bake_vertex_ao(self, obj: bpy.types.Object) -> None:
        data = obj.data
        uv2 = data.uv_layers.get("ContactAO")
        if uv2 is None:
            return
        dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == "Ho229DialAtlas"), -1)
        col_attr = data.color_attributes.get("Color") or data.color_attributes.new(name="Color", type="BYTE_COLOR", domain="CORNER")
        uv2_data = uv2.data
        rgba = [1.0] * (len(data.loops) * 4)
        for poly in data.polygons:
            is_dial = poly.material_index == dial_idx
            for li in poly.loop_indices:
                ao = 1.0 if is_dial else max(0.45, min(1.0, uv2_data[li].uv[0] * 1.06))
                base = li * 4
                rgba[base : base + 4] = (ao, ao, ao, 1.0)
        col_attr.data.foreach_set("color", rgba)

    def export(self, output: Path) -> None:
        self.audit_cards()
        for obj in self.covers:
            obj.data.materials[0] = self.mat["glass"]
        gg = join_cockpit_meshes("GaugeGlazing", self.covers, self.group)
        gg.data.name = "GaugeGlazing"
        self.live.append(gg)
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
            [o for o in self.group.objects if o.type == "MESH" and o not in self.live and o not in animated_parts],
            self.group,
        )
        structure.data.name = "CockpitStructure"
        bpy.context.view_layer.objects.active = structure
        for mod in list(structure.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)
        bake_contact_ao(structure)
        self._bake_vertex_ao(structure)

        triangles = sum(len(o.data.loop_triangles) for o in self.group.objects if (o.data.calc_loop_triangles() or True))
        surfaces = sum(len(o.data.materials) for o in self.group.objects)
        print(f"Ho 229 V3 showcase cockpit: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# 1. Sealed Tub, Birch Plywood Decking, Welded Steel-Tube Truss, Ejection Seat,
#    Low-Slung KG 13B Control Column & Cast Rudder Pedals
# ---------------------------------------------------------------------------


def build_tub_and_truss(c: Ho229ShowcaseCockpit, ext: dict) -> None:
    hull_bvh = ext["hull_bvh"]
    # Sealed cockpit bathtub spanning y in [1.74, 3.07], strictly inside |x|<=0.405, z in [0.28..sill]
    ys = [1.74 + i * (3.07 - 1.74) / 28 for i in range(29)]
    shell_rings = []
    for y in ys:
        sx, sz = canopy_sill_at(y)
        w_top = min(0.398, sx - 0.008)
        w_mid = min(0.388, w_top - 0.006)
        w_bot = min(0.350, w_top - 0.042)
        fl_z = 0.295 + 0.035 * max(0.0, (y - 1.74) / (3.07 - 1.74))
        shell_rings.append([
            (-w_top, y, sz - 0.004), (-w_mid, y, (sz + fl_z) * 0.55), (-w_bot, y, fl_z),
            (0.0, y, fl_z - 0.008),
            (w_bot, y, fl_z), (w_mid, y, (sz + fl_z) * 0.55), (w_top, y, sz - 0.004),
        ])
    c.skin("Birch plywood tub liner", shell_rings, "plywood", thickness=0.008, smooth=False)

    # Forward nose firewall (y=3.062) & aft Jumo pressure bulkhead (y=1.745) sealing tub completely
    fwd_r = shell_rings[-1]
    c.plate("Forward nose firewall", [(p[0] * 0.99, p[2]) for p in fwd_r], 3.058, .012, "frame", .002)
    aft_r = shell_rings[0]
    c.plate("Aft cockpit bulkhead", [(p[0] * 0.99, p[2]) for p in aft_r], 1.742, .014, "frame", .002)

    # Sealed upper glare-shield deck seated flush at panel top (y=2.890, cleanly forward of Überrollbügel y=2.875)
    # forward to nose windscreen foot (y=3.222). Center gunsight channel (|u| <= 0.26) stays <= 0.864 m so 0 deg
    # and -2 deg borelines pass freely; outboard flanks tuck smoothly into the windscreen foot & birch tub sill
    # with zero floating overhang and 0.0 deg2 extended forward/up see-through!
    glare_ys = [2.890, 2.955, 3.030, 3.110, 3.165, 3.204, 3.222]
    glare_rings = []
    for idx_g, gy in enumerate(glare_ys):
        sx, sz = canopy_sill_at(gy)
        gx = min(0.396, sx - 0.005)
        z_ctr = 0.844 if gy <= 3.11 else (0.844 + 0.020 * (gy - 3.11) / 0.112)
        if idx_g == 0:
            z_edge = sz - 0.006
        elif idx_g >= 2:
            z_edge = sz + 0.008
        else:
            z_edge = sz + 0.001
        row = []
        for u in (-1.0, -0.82, -0.62, -0.45, -0.26, 0.0, 0.26, 0.45, 0.62, 0.82, 1.0):
            px = u * gx
            au = abs(u)
            if au <= 0.26:
                pz = z_ctr
                row.append(_clamp_inside_hull(px, gy, pz, hull_bvh, margin=0.007 if idx_g >= 5 else 0.008))
            else:
                t_fl = (au - 0.26) / 0.74
                t_sm = t_fl * t_fl * (3.0 - 2.0 * t_fl)
                # Keep outer rim (au=1.0) at sz+0.008 anchoring Inner WindscreenSillL/R tips,
                # while lifting the mid-flank (|X|=0.12..0.16 at y>=3.165) to seal the forward/up slit.
                flank_lift = 0.015 * math.sin(math.pi * min(1.0, max(0.0, (au - 0.26) / 0.64))) if (idx_g >= 4 and au < 0.90) else 0.0
                pz = z_ctr + (z_edge - z_ctr) * t_sm + flank_lift
                row.append(_clamp_inside_hull(px, gy, pz, hull_bvh, margin=0.007 if idx_g >= 5 else (0.010 if idx_g >= 3 else 0.014)))
        glare_rings.append(row)
    c.skin("Forward glare shield shroud", glare_rings, "frame", thickness=0.006, smooth=True)
    # Forward nose shadow baffle directly behind main panel sealing footwell to glare shield (0 deg2 see-through)
    c.plate("Forward instrument bay baffle", [
        (-0.340, 0.340), (0.340, 0.340), (0.375, 0.620), (0.355, 0.868),
        (0.140, 0.844), (0.0, 0.842), (-0.140, 0.844), (-0.355, 0.868), (-0.375, 0.620),
    ], 2.965, .010, "frame", .002)

    # Sealed aft equipment deck behind headrest bridging y=1.745 back to rear canopy arch y=1.245
    aft_deck_ys = [1.245, 1.40, 1.56, 1.745]
    aft_deck_rings = []
    for ay in aft_deck_ys:
        sx, sz = canopy_sill_at(ay)
        ax = min(0.390, sx - 0.008)
        aft_deck_rings.append([
            (-ax, ay, sz - 0.008), (-ax * 0.52, ay, sz + 0.010), (0.0, ay, sz + 0.016),
            (ax * 0.52, ay, sz + 0.010), (ax, ay, sz - 0.008),
        ])
    c.skin("Aft plywood dorsal deck", aft_deck_rings, "plywood", thickness=0.008, smooth=False)
    c.box("Aft FuG 16ZY receiver chassis", (0.0, 1.54, 0.835), (.26, .20, .095), "frame", .006)
    c.box("Aft receiver terminal block", (0.0, 1.54, 0.888), (.20, .14, .012), "black", .002)

    # Stiffened birch plywood cockpit floor decking + central elevon control torque-tube tunnel
    floor_rings = []
    for y in ys[1:-1]:
        fl_z = 0.315 + 0.028 * (y - 1.74) / (3.07 - 1.74)
        floor_rings.append([(-0.335, y, fl_z), (0.0, y, fl_z - 0.004), (0.335, y, fl_z)])
    c.skin("Birch plywood floor deck", floor_rings, "plywood", thickness=0.010, smooth=False)
    c.box("Elevon pushrod torque tunnel", (0.0, 2.58, 0.340), (.098, .88, .042), "paint", .006)
    for i in range(10):
        ry = 2.18 + i * 0.078
        fl_z = 0.320 + 0.028 * (ry - 1.74) / (3.07 - 1.74)
        for side in (-1, 1):
            c.box("Floor plywood cross rib", (side * .168, ry, fl_z + .005), (.165, .018, .009), "paint", .002)

    # SIGNATURE HO 229 V3 WELDED RLM 02 TUBULAR STEEL SPACEFRAME TRUSS along both sidewalls
    # Strictly outside |x| >= 0.345 so it NEVER clips any instrument dial (panel x <= 0.285)!
    truss_ys = [1.78, 2.04, 2.30, 2.56, 2.82, 3.04]
    for side in (-1, 1):
        upper_nodes, lower_nodes = [], []
        for ty in truss_ys:
            sx, sz = canopy_sill_at(ty)
            ux = side * min(0.378, sx - 0.022)
            uz = sz - 0.026
            lx = side * 0.340
            lz = 0.345 + 0.025 * (ty - 1.74) / (3.07 - 1.74)
            upper_nodes.append((ux, ty, uz))
            lower_nodes.append((lx, ty, lz))
        c.tube(f"Steel upper longeron {'R' if side > 0 else 'L'}", upper_nodes, .0115, "paint", 4)
        c.tube(f"Steel lower longeron {'R' if side > 0 else 'L'}", lower_nodes, .0115, "paint", 4)
        # Vertical posts + alternating Warren diagonal steel tubes + welded gusset plates & rivets
        for k in range(len(truss_ys)):
            c.rod(f"Truss vertical tube", lower_nodes[k], upper_nodes[k], .0095, "paint", 14)
            c.disk("Truss weld collar", upper_nodes[k], .014, .016, "steel", 12, (0, 1, 0))
            node_gusset(c, "Truss weld gusset", upper_nodes[k], (-side, 0, -0.2), (0, 1, 0), size=.028, mat_key="paint")
            if k + 1 < len(truss_ys):
                a, b = (lower_nodes[k], upper_nodes[k + 1]) if k % 2 == 0 else (upper_nodes[k], lower_nodes[k + 1])
                c.rod("Truss diagonal tube", a, b, .0085, "paint", 14)

        # Bare-alloy Jumo 004B turbine firewall shroud plates behind truss
        c.box("Jumo firewall alloy shroud", (side * .384, 2.38, 0.56), (.008, .96, .34), "alloy", .002)
        for ry in (1.96, 2.22, 2.48, 2.74):
            c.rivet("Firewall shroud rivet", (side * .378, ry, 0.68), (-side, 0, 0), .0022, "zinc")
            c.rivet("Firewall shroud rivet", (side * .378, ry, 0.44), (-side, 0, 0), .0022, "zinc")

        # Inner sill coaming ledge capping top of truss neatly up to canopy sill
        sill_in, sill_out = [], []
        for y in ys[1:-2:2]:
            sx, sz = canopy_sill_at(y)
            sill_in.append((side * (min(0.395, sx - 0.008) - 0.030), y, sz - 0.014))
            sill_out.append((side * min(0.396, sx - 0.008), y, sz - 0.005))
        c.skin("Cockpit sill inner ledge", [sill_in, sill_out] if side > 0 else [sill_out, sill_in], "frame", thickness=0.005, smooth=False)

        # Cast alloy Luftwaffe rudder pedals (live RudderPedalLeft/Right) at forward footwell (y=2.92)
        px = side * .135
        pname = "RudderPedalLeft" if side < 0 else "RudderPedalRight"
        pparts = [
            c.rod("Rudder pedal torque arm", (px, 2.865, 0.345), (px, 2.925, 0.505), .011, "steel", 14),
            c.rod("Toe brake master cylinder", (px + side * .020, 2.975, 0.405), (px + side * .020, 2.938, 0.485), .012, "brass", 14),
            c.plate("Cast alloy rudder pedal", [
                (px - .042, .420), (px + .042, .420), (px + .046, .445),
                (px + .035, .535), (px - .035, .535), (px - .046, .445),
            ], 2.922, .014, "alloy", .004),
        ]
        for i in range(5):
            pparts.append(c.box("Pedal grip rib", (px, 2.915, 0.440 + i * .018), (.064, .009, .0045), "frame", .0012))
        pparts.append(c.tube("Pedal toe stirrup", [
            (px - .038, 2.926, 0.510), (px - .032, 2.888, 0.502),
            (px + .032, 2.888, 0.502), (px + .038, 2.926, 0.510),
        ], .0046, "steel", 3))
        pparts.append(c.tube("Pedal canvas toe strap", [
            (px - .040, 2.918, 0.488), (px - .020, 2.898, 0.495),
            (px + .020, 2.898, 0.495), (px + .040, 2.918, 0.488),
        ], .0055, "webbing", 3))
        c.animated_specs.append((pname, pparts, (px, 2.922, 0.475), None))

    # SEMI-RECLINED PRIMITIVE GOTHA EJECTION SEAT ON TWIN INCLINED GUIDE RAILS
    # Pilot eye = (0, 2.50, 0.90) -> backrest at y~2.10, seat pan at y~2.28, z~0.39
    for side in (-1, 1):
        # Twin inclined tubular steel ejection-seat guide rails running floor -> aft bulkhead head crest
        c.rod(f"Ejection seat guide rail {'R' if side > 0 else 'L'}",
              (side * .138, 2.135, 0.325), (side * .138, 1.930, 0.960), .015, "steel", 16)
        c.box("Ejection rail floor shoe", (side * .138, 2.135, 0.340), (.042, .064, .036), "frame", .005)
        c.box("Ejection rail top bracket", (side * .138, 1.935, 0.942), (.044, .048, .038), "frame", .005)
        c.box("Seat carriage slide", (side * .138, 2.085, 0.495), (.046, .062, .120), "paint", .006)
        c.box("Seat side lip", (side * .172, 2.265, 0.445), (.038, .295, .095), "paint", .012)
        c.box("Ejection seat armrest", (side * .182, 2.235, 0.500), (.042, .225, .026), "leather", .008, smooth=True)
    # Crossbar & overhead red ejection firing pull-loop anchored directly onto seat armour crest & guide rails
    c.rod("Ejection rail top crossbar", (-.140, 1.935, 0.942), (.140, 1.935, 0.942), .011, "steel", 14)
    c.tube("Ejection firing pull handle", [
        (-.072, 1.932, 0.942), (-.062, 1.982, 0.985), (0.0, 2.002, 0.996),
        (.062, 1.982, 0.985), (.072, 1.932, 0.942),
    ], .0068, "red", 4)
    c.box("Pressed seat pan", (0.0, 2.265, 0.388), (.378, .310, .062), "paint", .018)
    c.box("Seat parachute cushion", (0.0, 2.275, 0.432), (.325, .265, .042), "leather", .016, smooth=True)
    c.box("Seat backrest shell", (0.0, 2.110, 0.655), (.355, .036, .445), "paint", .014, (-.28, 0, 0))
    c.box("Seat backrest leather pad", (0.0, 2.142, 0.655), (.308, .040, .395), "leather", .018, (-.28, 0, 0), smooth=True)

    # Bolted steel rear head & back armour plate (Panzerplatte) + headrest anchored flush to armour
    c.plate("Aft seat armour bulkhead", [
        (-.310, .36), (.310, .36), (.335, .74), (.215, .86), (.145, .985),
        (-.145, .985), (-.215, .86), (-.335, .74),
    ], 1.905, .016, "frame", .005)
    for bx, bz in ((-.115, .84), (.115, .84), (-.100, .96), (.100, .96)):
        c.disk("Armour plate bolt", (bx, 1.922, bz), .0052, .006, "alloy", 6, (0, 1, 0))
    c.box("Headrest mount bracket", (0.0, 1.932, 0.900), (.135, .026, .080), "frame", .004)
    c.box("Leather headrest pad", (0.0, 1.964, 0.900), (.155, .052, .088), "leather", .020, smooth=True)

    # 4-point Luftwaffe woven harness straps + quick-release buckle
    for side in (-1, 1):
        belt = [
            (side * (.102 + .022 * math.sin(math.pi * i / 18)),
             2.060 + .285 * i / 18,
             0.840 - .375 * i / 18 - .032 * math.sin(math.pi * i / 18))
            for i in range(19)
        ]
        c.skin("Harness shoulder webbing",
               [[(x - .019, y, z), (x, y + .004, z + .004), (x + .019, y, z)] for x, y, z in belt],
               "webbing", .003)
        bx, by, bz = belt[-5]
        c.box("Harness slide buckle", (bx, by + .010, bz), (.046, .018, .008), "steel", .002)
    c.skin("Harness lap webbing", [
        [(x, y - .018, z), (x, y + .018, z)]
        for x, y, z in ((-.168, 2.31, .445), (-.120, 2.33, .468), (0.0, 2.35, .472),
                        (.120, 2.33, .468), (.168, 2.31, .445))
    ], "webbing", .003)
    c.disk("Harness quick-release buckle", (0.0, 2.35, .480), .024, .012, "alloy", 20, (0, 0, 1))

    # LOW-SLUNG KG 13B CONTROL COLUMN (Z_max = 0.655 m -> 245 mm BELOW pilot eye Z = 0.900!)
    # Fixes P0 defect where old stub stick sat 1.8 cm below eyeball!
    c.box("Control column gimbal", (0.0, 2.640, 0.348), (.118, .112, .056), "frame", .008)
    c.disk("Control boot flange ring", (0.0, 2.640, 0.378), .046, .012, "steel", 24, (0, 0, 1))
    n_rad, n_rings, boot_rings = 24, 15, []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = 0.380 + 0.068 * t
        cy_r = 2.640 - 0.012 * t
        base_r = 0.044 * (1.0 - t) ** 0.72 + 0.016 * (1.0 - (1.0 - t) ** 0.72)
        pleat = 0.0056 * math.sin(t * math.pi * 6.0) * math.sin(t * math.pi)
        rr = max(0.015, base_r + pleat)
        boot_rings.append([(rr * math.cos(math.tau * j / n_rad), cy_r + rr * math.sin(math.tau * j / n_rad), z)
                           for j in range(n_rad)])
    c.skin("Control column bellows boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True)

    col_parts = [
        c.tube("KG 13B control column", [
            (0.0, 2.640, 0.385), (0.0, 2.615, 0.455), (-.005, 2.585, 0.525), (-.008, 2.565, 0.575),
        ], .0145, "paint", 4),
        c.box("KG 13B grip casting", (-.008, 2.555, 0.618), (.044, .046, .092), "black", .015, (.16, 0, -.08)),
        c.box("KG 13B palm rest", (-.015, 2.544, 0.580), (.056, .036, .020), "black", .006),
        c.box("KG 13B switch head", (-.006, 2.558, 0.658), (.048, .042, .024), "frame", .008),
        c.knob_sculpted("KG 13B cannon button", -.018, 2.536, 0.652, .0085, .0075, .0085, "red"),
        c.strip("KG 13B trigger", (-.008, 2.578, 0.635), (-.008, 2.584, 0.606), .007, .012, "alloy"),
        c.rod("KG 13B trigger guard", (.014, 2.542, 0.615), (.014, 2.542, 0.652), .004, "steel", 12),
        c.tube("KG 13B trigger cable", [
            (-.012, 2.570, 0.575), (-.018, 2.600, 0.510), (-.016, 2.625, 0.445), (-.010, 2.638, 0.388),
        ], .0032, "rubber", 3),
    ]
    c.animated_specs.append(("ControlColumn", col_parts, (0.0, 2.640, 0.348), None))


# ---------------------------------------------------------------------------
# 2. Raked Armoured Windscreen, Canopy Glazing & Swept Steel-Tube Framing
# ---------------------------------------------------------------------------


def build_canopy(c: Ho229ShowcaseCockpit, ext: dict) -> dict:
    canopy_bvh = ext["canopy_bvh"]
    wind_bvh = ext["windscreen_bvh"]
    hood_bvh = ext["hood_bvh"]

    # Stations matched to the single-sheet exterior canopy dome (y=1.245..3.220, split at y=2.735)
    y_foot = 3.210
    y_wind = 2.735
    y_mid = 1.960
    y_aft = 1.745
    y_tail = 1.250

    def _smooth_bow(pts: list[tuple[float, float, float]], passes: int = 5) -> list[tuple[float, float, float]]:
        arr = list(pts)
        for _ in range(passes):
            nxt = [arr[0]]
            for k in range(1, len(arr) - 1):
                a, b, d = arr[k - 1], arr[k], arr[k + 1]
                nxt.append((
                    0.25 * a[0] + 0.50 * b[0] + 0.25 * d[0],
                    b[1],
                    0.25 * a[2] + 0.50 * b[2] + 0.25 * d[2],
                ))
            nxt.append(arr[-1])
            arr = nxt
        return arr

    wind_bow = _smooth_bow(sample_canopy_ring(y_wind, canopy_bvh, count=41, inset=0.0045))
    mid_bow = _smooth_bow(sample_canopy_ring(y_mid, hood_bvh, count=41, inset=0.0045))
    aft_bow = _smooth_bow(sample_canopy_ring(y_aft, hood_bvh, count=41, inset=0.0045))
    tail_bow = _smooth_bow(sample_canopy_ring(y_tail, hood_bvh, count=41, inset=0.0055))

    # 1. Hood glazing (HoodPane): y in [1.250, 2.735] conforming within 4.5 mm of exterior CanopyHoodGlass
    hood_ys = [y_tail + i * (y_wind - y_tail) / 14.0 for i in range(15)]
    hood_rings = [sample_canopy_ring(yy, hood_bvh, count=41, inset=0.0045) for yy in hood_ys]
    hood_glazing = [c.skin("HoodPane main", hood_rings, "glass", smooth=True)]

    # 2. Sharply raked armoured central windscreen pane (ArmourPane + thick green ArmourEdge + Armour rebate)
    # Foot sits at (y=3.204, z=0.870) cleanly inside exterior Canopy (0 skin penetration!) while keeping
    # both 0 deg and -2 deg gunsight rays well inside ArmourPane (+55 mm margin, W 0/-2 = 1.000).
    c_bl = snap_to_bvh((-0.112, 3.204, 0.870), wind_bvh)
    c_br = Vector((abs(c_bl.x), c_bl.y, c_bl.z))
    c_bl = Vector((-abs(c_bl.x), c_bl.y, c_bl.z))
    c_tl = snap_to_bvh((-0.106, y_wind, 1.116), canopy_bvh)
    c_tr = Vector((abs(c_tl.x), c_tl.y, c_tl.z))
    c_tl = Vector((-abs(c_tl.x), c_tl.y, c_tl.z))
    outer_ws = [c_bl, c_br, c_tr, c_tl]

    pane_n = (c_br - c_bl).cross(c_tl - c_bl).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n

    # Report exact ArmourPane rake atan2(dz, dy) for C# ArmoredWindscreenOptics integration
    dy_ws = abs(c_bl.y - c_tl.y)
    dz_ws = abs(c_tl.z - c_bl.z)
    rake_horiz_deg = math.degrees(math.atan2(dz_ws, dy_ws))
    rake_vert_deg = 90.0 - rake_horiz_deg
    print(f"[ho229-armour] ArmourPane corners BL={tuple(round(v,4) for v in c_bl)} TL={tuple(round(v,4) for v in c_tl)} "
          f"atan2(dz,dy)={rake_horiz_deg:.2f} deg (rake_from_vertical={rake_vert_deg:.2f} deg)")

    ws_mid = (c_bl + c_br + c_tr + c_tl) * 0.25
    outer_trim = [p + (ws_mid - p).normalized() * 0.002 + pane_n * 0.004 for p in outer_ws]
    inner_ws = [p + pane_n * 0.014 for p in outer_trim]
    c.pane("ArmourPane", [tuple(p) for p in inner_ws])

    armour_edge_obj = c.mesh(
        "ArmourEdge",
        [tuple(p) for p in outer_trim] + [tuple(p) for p in inner_ws],
        [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)],
        "armour_edge",
        smooth=False,
    )
    c.live.append(armour_edge_obj)

    # Swept U-channel Armour rebate + bolts hugging inner armoured pane perimeter
    rebate_prof = [
        (-0.0080, 0.0000), (0.0080, 0.0000), (0.0090, 0.0030), (0.0082, 0.0105),
        (0.0055, 0.0128), (-0.0055, 0.0128), (-0.0082, 0.0105), (-0.0090, 0.0030),
    ]
    for i in range(4):
        a, b = inner_ws[i], inner_ws[(i + 1) % 4]
        c.swept_section("Armour rebate", [a.lerp(b, k / 5.0) for k in range(6)], rebate_prof,
                        lambda _p: pane_n, "frame", split_deg=24.0, flange_mat="flange", flange_edges=(4, 5, 6))
        for t in (.20, .50, .80):
            c.disk("Armour rebate bolt", a.lerp(b, t) + pane_n * 0.0128, .0026, .0032, "alloy", 6, tuple(pane_n))

    # Twin wrap-around triangular windscreen side panes (QuarterPanes)
    quarter_glazing = []
    quarter_sill_pts: dict[int, list[tuple[float, float, float]]] = {}
    wind_ys = [y_wind + i * (y_foot - y_wind) / 6.0 for i in range(7)]
    for side in (-1, 1):
        q_rings = []
        sill_edge = []
        for k, wy in enumerate(wind_ys):
            frac = k / (len(wind_ys) - 1)
            post_p = (c_tr if side > 0 else c_tl).lerp(c_br if side > 0 else c_bl, frac)
            sx, sz = canopy_sill_at(wy)
            sill_p = Vector((side * (sx - 0.006), wy, sz))
            row = []
            for m in range(7):
                u = m / 6.0
                snapped = snap_to_bvh(sill_p.lerp(post_p, u), wind_bvh)
                ctr = Vector((0.0, wy, sz - 0.05))
                rad = snapped - ctr
                if rad.length > 0.01:
                    snapped = ctr + rad * ((rad.length - 0.0045) / rad.length)
                row.append(tuple(snapped))
            sill_edge.append(row[0])
            q_rings.append(row if side > 0 else list(reversed(row)))
        quarter_sill_pts[side] = sill_edge
        quarter_glazing.append(c.skin("QuarterPanes side", q_rings, "glass", smooth=True))

    # 3. Structural swept U-channel canopy bows + rivets + rubber seals + sill rails + dorsal spine
    bow_prof = [
        (-0.0095, 0.0000), (0.0095, 0.0000), (0.0108, 0.0032), (0.0098, 0.0110),
        (0.0068, 0.0140), (0.0058, 0.0188), (0.0032, 0.0205), (-0.0032, 0.0205),
        (-0.0058, 0.0188), (-0.0068, 0.0140), (-0.0098, 0.0110), (-0.0108, 0.0032),
    ]
    light_bow = [(u * 0.78, v * 0.78) for u, v in bow_prof]
    seal_prof = [(-0.0022, 0.0000), (0.0022, 0.0000), (0.0022, 0.0034), (-0.0022, 0.0034)]
    shadows = []

    for name, bow, prof, bow_y, screws in (
        ("Inner Windscreen", wind_bow, bow_prof, y_wind, (6, 14, 20, 26, 34)),
        ("Inner MidBow", mid_bow, light_bow, y_mid, (8, 16, 20, 24, 32)),
        ("Inner AftBow", aft_bow, light_bow, y_aft, (10, 20, 30)),
        ("Inner RearArch", tail_bow, light_bow, y_tail, (12, 20, 28)),
    ):
        ctr = Vector((0.0, bow_y, 0.78))
        c.swept_section(name, bow, prof, lambda p, cc=ctr: (cc - p).normalized(),
                        "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7, 8))
        shadows.append(c.tube(f"{name} shadow", bow, .006, "frame", 3))
        if name in {"Inner Windscreen", "Inner MidBow"}:
            seal_pts = [Vector(p) + (ctr - Vector(p)).normalized() * 0.0045 for p in bow]
            c.swept_section(f"{name} seal", seal_pts, seal_prof, lambda p, cc=ctr: (cc - p).normalized(), "rubber", split_deg=35.0)
        for idx in screws:
            p = Vector(bow[idx])
            in_n = (ctr - p).normalized()
            c.screw(tuple(p + in_n * .019), .0025, tuple(in_n))
        lift = .0205 if prof is bow_prof else .0205 * .78
        rivet_polyline(c, f"{name} rivet", bow, lambda p, cc=ctr: (cc - p).normalized(), lift, every=3, radius=.0016, skip_ends=3)

    # Central dorsal spine tube joining Windscreen bow -> RearArch along canopy crown
    spine_pts = [r[len(r) // 2] for r in hood_rings]
    c.swept_section("Inner DorsalSpine", spine_pts, light_bow, lambda _p: Vector((0.0, 0.0, -1.0)),
                    "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7, 8))
    shadows.append(c.tube("DorsalSpine shadow", spine_pts, .005, "frame", 2))

    # Port & Starboard interior sill rails (hood + windscreen) with lower inboard coaming skirt
    # sealing cleanly from glazing edge down into the plywood tub / aft deck (zero sill sliver).
    def _ho229_sill_prof(side: int):
        base_prof = [
            (-0.028, 0.016), (-0.009, 0.000), (0.015, 0.000),
            (0.015, 0.004), (0.013, 0.014), (0.005, 0.016),
            (-0.005, 0.016), (-0.018, 0.018), (-0.028, 0.021),
        ]
        if side > 0:
            return base_prof
        return [(-pu, pv) for pu, pv in reversed(base_prof)]

    for seg_name, get_pts in (
        ("HoodSill", lambda s: [r[0] if s > 0 else r[-1] for r in hood_rings]),
        ("WindscreenSill", lambda s: quarter_sill_pts[s]),
    ):
        for side in (-1, 1):
            s_pts = get_pts(side)
            sfx = "R" if side > 0 else "L"
            c.swept_section(f"Inner {seg_name}{sfx}", s_pts, _ho229_sill_prof(side),
                            lambda _p, s=side: Vector((-s * 0.85, 0.0, -0.45)).normalized(),
                            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6))
            shadows.append(c.tube(f"CabinShadow {seg_name}{sfx}", s_pts, .005, "frame", 2))

    # Port canopy latch handle & starboard hinge pins
    lx = -0.372
    c.box("Canopy latch escutcheon", (lx, 2.38, 0.855), (.020, .096, .022), "frame", .004)
    c.tube("Canopy lock handle", [(lx + .004, 2.345, .860), (lx + .024, 2.365, .864),
                                  (lx + .024, 2.415, .864), (lx + .004, 2.430, .860)], .0062, "black", 3)
    c.knob_sculpted("Canopy lock red tip", lx + .024, 2.418, 0.864, .0085, .0085, .0085, "red")

    # Tubular steel instrument crash-roll hoop (Überrollbügel) hugging panel brow at y=2.875
    rb_pts = [
        (-0.365, 2.875, 0.840), (-0.310, 2.875, 0.858), (-0.180, 2.875, 0.862),
        (0.000, 2.875, 0.864), (0.180, 2.875, 0.862), (0.310, 2.875, 0.858), (0.365, 2.875, 0.840),
    ]
    c.tube("Überrollbügel", rb_pts, .0088, "frame", 4)
    c.disk("Überrollbügel Revi clamp", (0.022, 2.875, 0.864), .013, .018, "frame", 16, (1, 0, 0))

    for nm, parts in (("HoodPane", hood_glazing), ("QuarterPanes", quarter_glazing), ("CabinShadowCanopy", shadows)):
        joined = join_cockpit_meshes(nm, parts, c.group)
        joined.data.name = nm
        c.live.append(joined)
    return {"rake_horiz_deg": rake_horiz_deg, "rake_vert_deg": rake_vert_deg}


# ---------------------------------------------------------------------------
# 3. Canted Twin-Jumo 004B Gerätebrett & Centered Revi 16B Reflector Sight
# ---------------------------------------------------------------------------


def _front_fascia(c: Ho229ShowcaseCockpit, name: str, xz, y: float, mat_key: str):
    obj = c.mesh(name, [(x, y, z) for x, z in xz], [tuple(range(len(xz)))], mat_key, smooth=False)
    for poly in obj.data.polygons:
        if poly.normal.y > 0:
            poly.flip()
    return obj


def build_panel_and_gunsight(c: Ho229ShowcaseCockpit) -> None:
    panel_y = 2.890
    blind_y = 2.873
    panel_objs_before = set(c.group.objects)

    # Compact late-war twin-jet Gerätebrett strictly inside X in [-0.285, +0.285], Z in [0.565, 0.845]
    # (>= 55 mm clear of sidewall steel truss at X=+-0.340 and >= 45 mm above side consoles at Z=0.520!)
    panel_outline = [
        (-.262, .572), (.262, .572), (.285, .645), (.282, .795),
        (.248, .832), (.048, .838), (-.050, .842), (-.238, .832),
        (-.282, .795), (-.285, .645),
    ]
    c.plate("Ho 229 V3 main panel", panel_outline, panel_y, .020, "frame", .003)
    _front_fascia(c, "Main panel crinkle fascia", panel_outline, panel_y - .0006, "panel")
    # Stamped sheet-metal top glare lip
    c.tube("Panel top return lip", [(x, panel_y - .002, z + .002) for x, z in panel_outline[3:9]], .0038, "frame", 3)

    # Panel attachment brackets anchored cleanly into BOTH main board (|x|=0.28) and sidewall truss/tub wall
    for sx in (-1, 1):
        for sz, cx_s, w_s in ((.635, .312, .088), (.765, .326, .118)):
            c.box("Panel mount strut", (sx * cx_s, panel_y + .008, sz), (w_s, .020, .020), "paint", .003)
            c.screw((sx * .272, panel_y - .002, sz), .0032)

    # Shock-mounted Blind-Flying sub-panel (Geräteträger Fl 22000) — shifted slightly port so Climb stays clear of Revi housing!
    blind_outline = [
        (-.256, .668), (-.008, .668), (-.002, .695), (-.002, .824),
        (-.030, .834), (-.236, .826), (-.262, .798), (-.262, .692),
    ]
    c.plate("Blind-flight shadow gasket", [(x * .99, z) for x, z in blind_outline], blind_y + .011, .009, "rubber", .002)
    c.plate("Blind-flight board Fl 22000", blind_outline, blind_y, .015, "frame", .0025)
    _front_fascia(c, "Blind-flight crinkle fascia", blind_outline, blind_y - .0006, "blind")
    for sx, sz in ((-.248, .680), (-.248, .808), (-.014, .816), (-.014, .680)):
        c.disk("Blind-panel rubber shock mount", (sx, blind_y - .004, sz), .0075, .009, "rubber", 14)
        c.screw((sx, blind_y - .0095, sz), .0030)

    # Left/Center Blind-Flying Six-Pack (100% clear bezel spacing >= 6 mm and unobstructed by Revi!)
    for name, ix, iz, ir, action, fmat in (
        ("Airspeed", -.202, .785, .028, "needle", "black"),
        ("Horizon", -.126, .786, .031, "horizon", "frame"),
        ("Climb", -.050, .785, .027, "needle", "frame"),
        ("Altitude", -.202, .708, .028, None, "black"),
        ("Direction", -.126, .708, .029, "card", "frame"),
        ("Homing", -.050, .708, .025, None, "frame"),
        ("Staurohr", -.244, .748, .009, None, "black"),
    ):
        c.instrument(name, ix, blind_y - .003, iz, ir, action, flange_mat=fmat)

    # Dual Altimeter needles + live SlipBall
    c.face("Altitude km inset", (-.202, blind_y - .009, .698), .0095, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-.202, blind_y - .0125, .698), .0088, .00075)
    c.needle("NeedleAltitude", (-.202, blind_y - .0145, .708), .025, .0014)
    c.disk("Altimeter pivot pin", (-.202, blind_y - .016, .708), .0030, .002, "black", 14)
    c.live.append(c.disk("SlipBall", (-.126, blind_y - .017, .762), .0032, .0048, "ink", 18))

    # Starboard Twin Jumo 004B Engine Matrix (RPM 3-15k, EGT 300-900 C, Fuel Vorn/Hinten, Oil, Clock)
    for name, ix, iz, ir, action, tile_key, fmat in (
        ("RpmLeft", .080, .785, .027, "needle", "RpmLeft", "black"),
        ("RpmRight", .155, .785, .027, "needle", "RpmRight", "black"),
        ("Clock", .224, .785, .022, None, "Clock", "frame"),
        ("GasTempLeft", .072, .714, .024, "needle", "GasTempLeft", "frame"),
        ("GasTempRight", .136, .714, .024, "needle", "GasTempRight", "frame"),
        ("FuelFront", .204, .714, .024, "needle", "FuelFront", "frame"),
        ("OilPressureL", .068, .644, .021, None, "OilPressureL", "frame"),
        ("OilPressureR", .126, .644, .021, None, "OilPressureR", "frame"),
        ("FuelRear", .194, .644, .024, "needle", "FuelRear", "frame"),
        # Lower port/center trim & fuel injection pressure dials
        ("Stabiliser", -.155, .630, .022, "needle", "Stabiliser", "frame"),
        ("RudderTrim", -.092, .630, .022, "needle", "RudderTrim", "frame"),
        ("FuelPressure", -.025, .630, .021, None, "FuelPressure", "frame"),
    ):
        c.instrument(name, ix, panel_y - .003, iz, ir, action, tile=tile_key, flange_mat=fmat)

    # Tricycle Undercarriage Lamp Cluster (GearDownLeft, GearUp, GearDownRight) on lower-port panel
    c.box("Tricycle gear lamp box", (-.228, panel_y - .005, .630), (.068, .010, .048), "black", .002)
    c.placard_front("Gear", -.228, panel_y - .011, .646, .058, .015)
    for gx, gname, gmat in ((-.248, "GearDownLeft", "blue"), (-.228, "GearUp", "red"), (-.208, "GearDownRight", "blue")):
        c.disk("Gear lamp bezel", (gx, panel_y - .010, .622), .0075, .005, "steel", 16)
        c.live.append(c.disk(gname, (gx, panel_y - .013, .622), .0055, .005, gmat, 16))

    # Flush 2x MK 103 30 mm SZKK round-counter bar + Type Plate along bottom apron
    c.box("SZKK MK103 counter plate", (-.135, panel_y - .005, .586), (.092, .009, .026), "black", .0015)
    for sx in (-.162, -.144):
        c.box("MK103 round slit", (sx, panel_y - .011, .586), (.005, .003, .018), "steel", .0004)
    c.placard_front("Szkk2", -.098, panel_y - .011, .586, .052, .016)
    c.placard_front("TypePlate", .068, panel_y - .010, .586, .096, .021)

    # Ergonomic -12 deg panel tilt (face normal tilts +12 deg upward toward pilot eye -> ~12.8 deg angle!)
    bpy.context.view_layer.update()
    panel_piv = Vector((0.0, panel_y, 0.720))
    panel_rot = Matrix.Translation(panel_piv) @ Matrix.Rotation(math.radians(-12.0), 4, "X") @ Matrix.Translation(-panel_piv)
    for o in c.group.objects:
        if o not in panel_objs_before and o.type == "MESH":
            o.matrix_world = panel_rot @ o.matrix_world
    bpy.context.view_layer.update()

    # REVI 16B REFLECTOR GUNSIGHT centered strictly on pilot eye line (0.000, 2.785, 0.900)
    # Compact body sits cleanly above Climb & RpmLeft gauges with zero overlap!
    eye_z = pilot_eye_blender(CARD_AUDIT_ID).z  # 0.900
    sy = 2.785
    c.tube("Revi pedestal clamp arm", [
        (.022, 2.875, .864), (.014, 2.840, .856), (.004, 2.808, .838), (0.0, sy, .826),
    ], .0075, "frame", 4)
    c.box("Revi pivot cradle", (0.0, sy, .826), (.048, .044, .012), "frame", .003)
    c.box("Revi 16B optical housing", (0.0, sy, .848), (.048, .064, .036), "black", .007, (math.radians(-10), 0, 0))
    for rz in (.838, .847, .856):
        c.box("Revi cooling rib", (0.0, sy, rz), (.052, .048, .0028), "frame", .0008, (math.radians(-10), 0, 0))
    c.disk("Revi brightness rheostat", (-.027, sy, .848), .0075, .007, "brass", 16, (1, 0, 0))
    c.disk("Revi range drum", (.027, sy, .848), .0075, .007, "steel", 16, (1, 0, 0))
    c.disk("Collimator ferrule", (0.0, sy, .868), .019, .007, "steel", 24, (0, 0, 1))
    c.disk("Collimator lens", (0.0, sy, .872), .016, .004, "blue", 22, (0, 0, 1))

    # Open-top 45 deg ReflectorPane centered strictly at (0.000, sy, eye_z=0.900)
    reflector = [
        (-.042, sy - .018, eye_z - .026), (.042, sy - .018, eye_z - .026),
        (.042, sy + .018, eye_z + .026), (-.042, sy + .018, eye_z + .026),
    ]
    c.pane("ReflectorPane", reflector)
    rn = (Vector(reflector[1]) - Vector(reflector[0])).cross(Vector(reflector[3]) - Vector(reflector[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0036) for p in reflector]
    c.mesh("Reflector polished edge", [*reflector, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)
    for side_ear in (-1, 1):
        ev, ef = corner_ear(reflector[0], reflector[1], reflector[3], side_ear, 0.0036,
                            0.0005, 0.0038, 0.0085, 0.017, 0.0030, 0.0020, 0.0020)
        c.mesh(f"Revi corner ear {'R' if side_ear > 0 else 'L'}", ev, ef, "frame", smooth=False)
        c.disk("Revi clamp thumbscrew", (side_ear * .047, sy - .011, eye_z - .019), .0038, .0045, "steel", 12, (1, 0, 0))
    hinged_sun_filter(c, "Revi sun filter", (-.036, sy + .019, eye_z + .026), (.036, sy + .019, eye_z + .026),
                      (0.0, .024, -.018), .020)


# ---------------------------------------------------------------------------
# 4. Low-Slung Port & Starboard Side Consoles (Twin Jumo 004B Controls,
#    Riedel Starters, Braking Chute, Bordnetz, FuG 16ZY & O2 Regulator)
# ---------------------------------------------------------------------------


def _eye_facing_axes(center: tuple[float, float, float], eye: Vector):
    n = (eye - Vector(center)).normalized()
    right = Vector((0.0, 0.0, 1.0)).cross(n).normalized()
    up = n.cross(right).normalized()
    return right, up, n


def _tilted_dial(c: Ho229ShowcaseCockpit, name: str, center, r: float, eye: Vector, tile_key: str) -> None:
    right, up, n = _eye_facing_axes(center, eye)
    cp = Vector(center)
    c.disk(f"{name} rim", tuple(cp - n * 0.002), r * 1.12, .008, "black", 20, tuple(n))
    verts = [tuple(cp + n * 0.0025 + right * (r * .94 * math.cos(math.tau * k / 24)) + up * (r * .94 * math.sin(math.tau * k / 24)))
             for k in range(24)]
    d_obj = c.card(f"{name} cheek dial", verts, [tuple(range(24))], "dial")
    uv = d_obj.data.uv_layers.new().data
    for k in range(24):
        a = math.tau * k / 24
        uv[k].uv = c.uv(tile_key, .5 + .48 * math.cos(a), .5 + .48 * math.sin(a))
    c.atlas_objects.add(d_obj)


def build_consoles(c: Ho229ShowcaseCockpit) -> None:
    eye = pilot_eye_blender(CARD_AUDIT_ID)
    # Low-slung side consoles nested tightly inside truss at Z_top = 0.525, Y in [2.04, 2.80]
    # Strictly below main panel bottom (Z=0.572) and aft of panel (Y=2.890) -> ZERO dial clipping!
    z_top, z_bot = 0.525, 0.395
    ix, ox = 0.256, 0.368
    con_ys = [2.04, 2.30, 2.56, 2.80]
    for side in (-1, 1):
        top_r, front_r = [], []
        for cy in con_ys:
            if side < 0:
                top_r.append([(-ox, cy, z_top), (-ix, cy, z_top)])
                front_r.append([(-ix, cy, z_top), (-ix, cy, z_bot), (-ox, cy, z_bot)])
            else:
                top_r.append([(ix, cy, z_top), (ox, cy, z_top)])
                front_r.append([(ox, cy, z_bot), (ix, cy, z_bot), (ix, cy, z_top)])
        c.skin(f"{'Port' if side < 0 else 'Starboard'} console deck", top_r, "black", thickness=0.008, smooth=False)
        c.skin(f"{'Port' if side < 0 else 'Starboard'} console carcass", front_r, "paint", thickness=0.007, smooth=False)
        for cy in (con_ys[0], con_ys[-1]):
            c.plate("Console end bulkhead", [(side * ix, z_bot), (side * ox, z_bot), (side * ox, z_top), (side * ix, z_top)],
                    cy, .008, "frame", .001)
        for j in range(8):
            c.screw((side * .268, 2.08 + j * .096, z_top + .005), .0028, (0, 0, 1))
        cable_loom(c, f"{'Port' if side < 0 else 'Starboard'} console loom",
                   [(side * .248, 2.06, .425), (side * .248, 2.32, .428), (side * .248, 2.58, .426), (side * .248, 2.78, .422)],
                   strands=4, r=.0020)

    # PORT CONSOLE: Twin Jumo 004B ThrottleLever, Riedel Starters, Fuel Cocks, Gear/Flap Levers,
    # Elevon/Drag-Rudder Trim Wheels & Braking-Chute T-Handle
    c.box("Twin Jumo throttle quadrant", (-.310, 2.560, .548), (.098, .170, .038), "frame", .007)
    throttle_parts = []
    for tx, sfx in ((-.332, "L"), (-.292, "R")):
        c.box(f"Throttle serrated gate {sfx}", (tx, 2.560, .569), (.014, .142, .007), "steel", .002)
        for k in range(7):
            c.box("Throttle gate detent", (tx, 2.502 + k * .019, .574), (.016, .004, .003), "black", .0006)
        throttle_parts.extend([
            c.tube(f"Jumo thrust arm {sfx}", [(tx, 2.535, .564), (tx, 2.540, .596), (tx, 2.562, .622)], .0068, "steel", 3),
            c.rod(f"Jumo thrust grip {sfx}", (tx - .015, 2.562, .622), (tx + .015, 2.562, .622), .0120, "black", 22),
            c.disk(f"Thrust grip red cap {sfx}", (tx + .017, 2.562, .622), .0060, .006, "red", 16, (1, 0, 0)),
        ])
    c.animated_specs.append(("ThrottleLever", throttle_parts, (-.312, 2.560, .548), None))
    c.disk("Throttle friction wheel", (-.254, 2.560, .548), .015, .009, "black", 18, (1, 0, 0))
    c.placard_console("Power", -.272, 2.560, .570, .086, .019, side=-1)

    # Fuel shutoff cocks (B4/J2) forward of throttle
    c.box("Fuel shutoff cock block", (-.314, 2.705, .540), (.094, .070, .024), "frame", .005)
    for fx, mcol in ((-.332, "yellow"), (-.294, "red")):
        c.disk("Fuel cock boss", (fx, 2.705, .555), .010, .008, "steel", 16, (0, 0, 1))
        c.rod("Fuel cock lever", (fx, 2.705, .559), (fx, 2.720, .580), .0040, "steel", 12)
        c.knob_sculpted("Fuel cock knob", fx, 2.724, .584, .008, .008, .008, mcol)
    c.placard_console("FuelCock", -.272, 2.705, .555, .064, .018, side=-1)

    # Hydraulic GearLever & FlapLever mounted solidly in an RLM 66 quadrant housing anchored to port console & truss
    c.box("Hydraulic gear flap quadrant", (-.352, 2.718, .570), (.038, .148, .092), "frame", .005)
    gear_parts = [
        c.disk("Gear quadrant collar", (-.334, 2.755, .590), .013, .011, "steel", 16, (1, 0, 0)),
        c.rod("Gear lever arm", (-.334, 2.755, .590), (-.306, 2.775, .604), .0045, "steel", 12),
        c.knob_sculpted("Gear red ball", -.302, 2.778, .606, .010, .010, .010, "red"),
    ]
    c.animated_specs.append(("GearLever", gear_parts, (-.334, 2.755, .590), None))
    flap_parts = [
        c.disk("Flap quadrant collar", (-.334, 2.680, .585), .013, .011, "steel", 16, (1, 0, 0)),
        c.rod("Flap lever arm", (-.334, 2.680, .585), (-.306, 2.700, .598), .0042, "steel", 12),
        c.knob_sculpted("Flap yellow ball", -.302, 2.703, .600, .0095, .0095, .0095, "yellow"),
    ]
    c.animated_specs.append(("FlapLever", flap_parts, (-.334, 2.680, .585), None))

    # Twin Riedel starter pull T-handles + Tail Braking-Chute T-handle aft of throttle
    c.box("Riedel starter plate", (-.314, 2.405, .536), (.096, .086, .018), "frame", .004)
    for sx in (-.334, -.296):
        c.disk("Riedel bushing", (sx, 2.418, .548), .010, .011, "steel", 16, (0, 0, 1))
        c.rod("Riedel pull rod", (sx, 2.418, .550), (sx, 2.418, .580), .0042, "alloy", 14)
        c.rod("Riedel T-handle", (sx - .015, 2.418, .580), (sx + .015, 2.418, .580), .0060, "black", 16)
    c.placard_console("Starter", -.272, 2.405, .548, .072, .020, side=-1)

    c.box("Braking chute housing", (-.314, 2.280, .536), (.092, .074, .020), "frame", .004)
    c.rod("Braking chute rod", (-.318, 2.280, .548), (-.318, 2.280, .582), .0048, "steel", 14)
    c.rod("Braking chute T-grip", (-.338, 2.280, .582), (-.298, 2.280, .582), .0072, "red", 16)
    c.placard_console("Chute", -.272, 2.280, .549, .064, .019, side=-1)

    # Vertical knurled ElevatorTrimWheel & RudderTrimWheel along inboard port skirt
    before_etw = set(c.group.objects)
    knurled_handwheel(c, "ElevatorTrimWheel", (-.252, 2.215, .530), (1, 0, 0), .044, .0065, "black",
                      teeth=42, spokes=4, spoke_mat="steel", hub_r=.011, hub_len=.009)
    c.animated_specs.append(("ElevatorTrimWheel", [o for o in c.group.objects if o not in before_etw], (-.252, 2.215, .530), None))

    before_rtw = set(c.group.objects)
    knurled_handwheel(c, "RudderTrimWheel", (-.252, 2.115, .530), (1, 0, 0), .035, .0056, "black",
                      teeth=34, spokes=4, spoke_mat="steel", hub_r=.0095, hub_len=.008)
    c.animated_specs.append(("RudderTrimWheel", [o for o in c.group.objects if o not in before_rtw], (-.252, 2.115, .530), None))
    c.placard_console("Trim", -.314, 2.165, .536, .082, .022, side=-1)

    # STARBOARD CONSOLE: Emergency Canopy Jettison, Sloped 3-Row Bordnetz Rack, FuG 16ZY Radio & O2 Regulator
    c.box("Canopy release mount", (.314, 2.660, .540), (.096, .084, .024), "frame", .005)
    c.disk("Canopy release collar", (.296, 2.655, .556), .014, .009, "steel", 16, (0, 0, 1))
    c.tube("Canopy release lever", [(.296, 2.655, .556), (.294, 2.655, .598), (.304, 2.655, .622), (.322, 2.655, .628)],
           .0064, "red", 4)
    c.knob_sculpted("Canopy release ball", .324, 2.655, .628, .011, .011, .011, "red")
    c.placard_console("CanopyRelease", .342, 2.655, .555, .072, .020, side=1)

    # Sloped 3x6 Bordnetz circuit-breaker rack
    tilt_y = math.radians(-46)
    c.box("Bordnetz sloped chassis", (.320, 2.470, .564), (.106, .295, .024), "frame", .005, rotation=(0, tilt_y, 0))
    rn_b = Vector((math.sin(tilt_y), 0.0, math.cos(tilt_y))).normalized()
    ru_b = Vector((math.cos(tilt_y), 0.0, -math.sin(tilt_y))).normalized()
    face_ctr = Vector((.320, 2.470, .564)) + rn_b * .013
    c.box("Bordnetz Bakelite faceplate", tuple(face_ctr), (.092, .278, .007), "black", .002, rotation=(0, tilt_y, 0))
    c.placard_console("Electrical", .272, 2.470, .534, .112, .022, side=1)

    rack_ctr = face_ctr + rn_b * .003
    for col_i, u_off in enumerate((-.028, 0.0, .028)):
        for row_i in range(6):
            by = 2.585 - row_i * .046
            bpos = Vector((rack_ctr.x, by, rack_ctr.z)) + ru_b * u_off
            c.disk("Breaker collar", tuple(bpos + rn_b * .003), .0075, .005, "steel", 12, tuple(rn_b))
            c.disk("Breaker plunger", tuple(bpos + rn_b * .009), .0050, .010, "black", 12, tuple(rn_b))
            c.disk("Breaker cap", tuple(bpos + rn_b * .0145), .0038, .003, "frame" if col_i == 1 else "ink", 10, tuple(rn_b))
    for gy in (2.610, 2.518, 2.426, 2.334):
        g0 = Vector((rack_ctr.x, gy, rack_ctr.z)) - ru_b * .040 + rn_b * .002
        g1 = Vector((rack_ctr.x, gy, rack_ctr.z)) + ru_b * .040 + rn_b * .002
        c.tube("Breaker guard rail", [tuple(g0), tuple(g0 + rn_b * .018), tuple(g1 + rn_b * .018), tuple(g1)], .0018, "steel", 2)

    # FuG 16ZY radio head + Oxygen regulator + corrugated rubber breathing hose + angled O2 gauges
    c.box("FuG 16ZY radio chassis", (.314, 2.180, .545), (.100, .122, .034), "black", .007)
    c.placard_console("Radio", .348, 2.180, .565, .096, .022, side=1)
    for ry in (2.215, 2.180, 2.145):
        c.disk("FuG tuning collar", (.300, ry, .565), .013, .005, "alloy", 16, (0, 0, 1))
        c.disk("FuG tuning knob", (.300, ry, .573), .010, .013, "black", 16, (0, 0, 1))

    # Starboard forward Höhenatemgerät O2 regulator box coplanar with eye-facing O2 dials (zero clipping!)
    o2_ctr = Vector((.348, 2.758, .670))
    o2_right, o2_up, o2_n = _eye_facing_axes(tuple(o2_ctr), eye)
    # Build right-handed orthonormal rotation matrix: local (+X, +Y, +Z) = (-o2_n, -o2_right, o2_up) -> det = +1
    o2_basis = Matrix((
        (-o2_n.x, -o2_right.x, o2_up.x),
        (-o2_n.y, -o2_right.y, o2_up.y),
        (-o2_n.z, -o2_right.z, o2_up.z),
    ))
    o2_rot = tuple(o2_basis.to_euler("XYZ"))
    c.box("Oxygen regulator housing", tuple(o2_ctr), (.024, .128, .084), "blue", .005, rotation=o2_rot)
    _tilted_dial(c, "Oxygen", tuple(o2_ctr + o2_n * .016 - o2_right * .026 + o2_up * .006), .018, eye, "Oxygen")
    _tilted_dial(c, "OxygenFlow", tuple(o2_ctr + o2_n * .016 + o2_right * .026 - o2_up * .006), .015, eye, "OxygenFlow")
    c.placard_console("OxygenPlate", .276, 2.755, .534, .068, .019, side=1)
    c.placard_console("EjectSeat", .276, 2.100, .534, .072, .019, side=1)
    corrugated_hose(c, "Oxygen breathing hose", [
        (.335, 2.750, .622), (.318, 2.660, .578), (.300, 2.550, .560),
        (.295, 2.420, .570), (.305, 2.280, .595),
    ], r=.0115, mat_key="rubber", pitch=.0085)


# ---------------------------------------------------------------------------
# 5. Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: Ho229ShowcaseCockpit) -> None:
    rings = []
    for y in (1.76, 2.02, 2.28, 2.54, 2.80, 3.04):
        sx, sz = canopy_sill_at(y)
        ox = min(0.392, sx - 0.012)
        rings.append([(ox, y, sz), (ox * 0.94, y, 0.56), (ox * 0.80, y, 0.31),
                      (-ox * 0.80, y, 0.31), (-ox * 0.94, y, 0.56), (-ox, y, sz)])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-.26, .57), (.26, .57), (.28, .80), (.24, .83), (-.24, .83), (-.28, .80),
    ], 2.900, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-.30, .36), (.30, .36), (.32, .74), (.14, .98), (-.14, .98), (-.32, .74),
    ], 1.912, .012, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="ho229_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "ho229_v3_cockpit_atlas.png")
        subprocess.run(
            ["python3", __file__, "--gen-maps-dir", str(tmp_dir), "--atlas-out", atlas_path],
            check=True,
        )
        surface_maps = {
            key: (str(tmp_dir / f"{key}_alb.png"), str(tmp_dir / f"{key}_nrm.png"), str(tmp_dir / f"{key}_orm.png"))
            for key in ("crinkle", "truss", "plywood", "frame", "steel", "rubber")
        }
        c = Ho229ShowcaseCockpit(atlas_path, surface_maps)
        build_tub_and_truss(c, ext)
        build_canopy(c, ext)
        build_panel_and_gunsight(c)
        build_consoles(c)
        build_shadow_proxy(c)
        c.export(output)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_ho229_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/ho229-v3/model/ho229-v3_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/ho229-v3/model/ho229-v3_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
