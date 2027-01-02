"""Winding-preserving cockpit cards and the fleet-wide card audit (spec 0016, IL-2 study Phase 1).

`aircraft_common.mesh_object()` runs `bmesh.ops.recalc_face_normals`, which has no
inside/outside to work with on a lone planar quad or disc and flips it arbitrarily.
Dial faces, placards and needles whose UVs are written per loop then show mirrored
art or turn their back on the pilot. Every cockpit card is therefore built with
`create_card()` (authored winding kept, UVs written per vertex) and checked by
`audit_cards()` before export, which fails the build on any card that

* faces away from the pilot eye (``facing="eye"``) or does not face up (``facing="up"``),
* has degenerate or mirrored UVs (``(dP/du x dP/dv) . n <= 0``),
* reads upside down (``dP/dv . up_ref < 0.3``), or
* stretches its art (world texel aspect off by more than ``STRETCH_TOLERANCE``).

Rectangular placards are painted into a band of the square atlas cell whose aspect
equals the plate (`placard_band`, `letterbox_square`) and the geometry samples only
that band (`placard_uv_corners`), so lettering keeps 1:1 texels on 3:1-6:1 plates.

The Pillow helpers import without Blender so the builders' ``--gen-maps-dir`` painter
pass (system python3) can use them.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

try:  # Blender-only parts; the Pillow painter pass runs under system python3.
    import bpy
    from mathutils import Vector
except ImportError:  # pragma: no cover - painter mode
    bpy = None
    Vector = None


# Godot-space hero pilot eye datum (x, y up, z aft), copied from
# SpitfireCockpitMotionModel.GetHeroPilotEyeDatum. Blender space is (x, -z, y).
PILOT_EYE_GODOT = {
    "fw190-a8": (0.0, 0.762, 0.05),
    "fw190-d9": (0.0, 0.783, 0.20),
    "spitfire-mk9": (0.0, 0.731, 0.05),
    "me163-b1a": (0.0, 0.70, -0.88),
    "ho229-v3": (0.0, 0.90, -2.50),
    "wellington-bx": (-0.310, 0.450, -5.920),
    "pe2": (0.0, 1.045, -2.080),
    "il4": (0.0, 1.380, -0.920),
    "hurricane-mk2b": (0.0, 0.920, 0.02),
    "yak9": (0.0, 0.720, 0.400),
    "yak1": (0.0, 0.720, 0.520),
    "il2m3": (0.0, 0.900, 0.740),
    "spitfire-mk2a": (0.0, 0.731, 0.05),
    "spitfire-mk14": (0.0, 0.680, -0.205),
    "p51d-25": (0.0, 0.595, -0.540),
    "p47b": (0.0, 1.015, 1.020),
    "p47d-25": (0.0, 0.305, 0.140),
    "typhoon-1b": (0.0, 0.660, -0.450),
    "tempest-v": (0.0, 0.737, -0.02),
    "me262-a1a": (0.0, 0.720, 0.44),
    "p38j": (0.0, 0.740, -0.080),
    "p39q": (0.0, 0.635, -0.160),
    "mosquito-fb6": (-0.238, 0.820, -0.905),
    "bf110-g4": (0.0, 0.905, -1.040),
    "ar234-b2": (0.0, 0.220, -3.500),
    "a20g": (0.0, 1.120, -1.900),
    "ju87d": (0.0, 0.935, 0.450),
    "ju88-a4": (-0.220, 1.815, -2.080),
    "b25j": (-0.270, 1.135, -2.550),
    "b26b": (-0.270, 0.840, -3.170),
    "he111-h16": (-0.285, 0.715, -2.260),
    "c47": (-0.340, 1.220, -4.480),
    "b17g": (-0.420, 0.345, -2.250),
    "b24j": (-0.410, 1.080, -3.400),
    "lancaster-b1": (-0.340, 1.445, -3.860),
    "halifax-b3": (-0.300, 1.120, -4.300),
    "ju52-3m": (-0.310, 1.290, -2.160),
    "la5fn": (0.0, 0.785, 1.160),
    "la7": (0.0, 0.765, 1.080),
    "yak3": (0.0, 0.680, 0.295),
    "tu2": (0.0, 0.855, -2.240),
    "i16": (0.0, 0.765, 1.340),
    "hs129": (0.0, 0.735, -0.850),
    "po2": (0.0, 0.720, 0.140),
    "fokker-dr1": (0.0, 0.720, 0.730),
    "albatros-dva": (0.0, 0.775, 0.890),
    "nieuport-17": (0.0, 0.715, 0.450),
    "sopwith-triplane": (0.0, 0.675, 0.520),
    "sopwith-camel": (0.0, 0.770, 0.460),
    "a6m2": (0.0, 0.790, 0.320),
    "a6m5": (0.0, 0.815, 0.560),
    "d3a1": (0.0, 0.765, 0.340),
    "g4m1": (-0.360, 1.360, -2.720),
    "ki43": (0.0, 0.835, 0.600),
    "mc202": (0.0, 0.855, 0.840),
    "sm79": (-0.200, 1.075, -1.040),
    "cr42": (0.0, 0.873, 1.560),
    "he177": (-0.280, 0.220, -6.980),
}
DEFAULT_EYE_GODOT = (0.0, 0.720, 0.05)  # bf109-g6/k4

EYE_DOT_MIN = 0.05        # n . to_eye must exceed this for facing="eye"
UP_DOT_MIN = 0.5          # n.z must exceed this for facing="up"
UPRIGHT_DOT_MIN = 0.3     # dP/dv . up_ref must reach this
STRETCH_TOLERANCE = 0.10  # |log(texel aspect)| beyond log(1.10) fails
NEEDLE_AXIS_WARN_DEG = 2.0


def pilot_eye_blender(aircraft_id: str):
    """Blender-space pilot eye (x, -z, y) of the Godot hero eye datum."""
    x, y, z = PILOT_EYE_GODOT.get(aircraft_id, DEFAULT_EYE_GODOT)
    return Vector((x, -z, y))


# ---------------------------------------------------------------------------
# Card construction (Blender)
# ---------------------------------------------------------------------------


def create_card(collection, name, verts, faces, mat, uv_fn=None):
    """Planar card that keeps the authored winding (never `recalc_face_normals`).

    UVs are written per ``loop.vertex_index`` so a face's art follows its vertices,
    whatever loop order Blender stores. ``uv_fn(vertex_index) -> (u, v)``.
    """
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    me.update()
    obj = bpy.data.objects.new(name, me)
    collection.objects.link(obj)
    if mat is not None:
        me.materials.append(mat)
    if uv_fn is not None:
        layer = me.uv_layers.new().data
        for loop in me.loops:
            layer[loop.index].uv = uv_fn(loop.vertex_index)
    return obj


def set_card_uvs(obj, uv_fn):
    """(Re)write a card's first UV layer per vertex index; creates the layer if needed."""
    me = obj.data
    layer = (me.uv_layers[0] if me.uv_layers else me.uv_layers.new()).data
    for loop in me.loops:
        layer[loop.index].uv = uv_fn(loop.vertex_index)
    return obj


def disc_uv_fn(atlas_uv_fn, slot, n):
    """Atlas UV for vertex i of an n-gon authored at angle tau*i/n (u = right, v = up)."""
    return lambda i: atlas_uv_fn(slot, .5 + .5 * math.cos(math.tau * i / n),
                                 .5 + .5 * math.sin(math.tau * i / n))


# ---------------------------------------------------------------------------
# Aspect-matched placards (Pillow + geometry)
# ---------------------------------------------------------------------------


# Liberation Sans Bold (SIL OFL) has the German umlauts, ß, ² and em dash the placards use;
# Pillow's built-in fallback font does not (tofu boxes). Fedora ships it under
# liberation-sans-fonts/, Debian under truetype/liberation/.
FONT_CANDIDATES = (
    "/usr/share/fonts/liberation-sans-fonts/LiberationSans-Bold.ttf",
    "/usr/share/fonts/liberation-sans/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)
_FONT_PATH: list[str | None] = []


def load_font(size: int):
    """Bold sans for cockpit art; falls back to fc-match, then Pillow's default (warned)."""
    import os
    import subprocess
    from PIL import ImageFont

    if not _FONT_PATH:
        path = next((p for p in FONT_CANDIDATES if os.path.exists(p)), None)
        if path is None:
            try:
                path = subprocess.run(["fc-match", "-f", "%{file}", "Liberation Sans:bold"],
                                      capture_output=True, text=True, check=True).stdout.strip() or None
            except (OSError, subprocess.CalledProcessError):
                path = None
        if path is None:
            print("WARNING: no Liberation/DejaVu Sans Bold; cockpit art lacks umlauts")
        _FONT_PATH.append(path)
    if _FONT_PATH[0]:
        try:
            return ImageFont.truetype(_FONT_PATH[0], size=size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


def placard_band(aspect: float) -> tuple[float, float, float, float]:
    """(u0, v0, u1, v1) of the band of a square tile holding art of ``aspect`` = w / h."""
    if aspect >= 1.0:
        half = .5 / aspect
        return 0.0, .5 - half, 1.0, .5 + half
    half = .5 * aspect
    return .5 - half, 0.0, .5 + half, 1.0


def placard_uv_corners(aspect: float):
    """Tile-local UVs for quad corners authored (bottom-left, bottom-right, top-right, top-left)."""
    u0, v0, u1, v1 = placard_band(aspect)
    return ((u0, v0), (u1, v0), (u1, v1), (u0, v1))


def letterbox_square(strip, background):
    """Centre an aspect-true strip in a square tile (band matches `placard_band`)."""
    from PIL import Image

    side = max(strip.size)
    square = Image.new("RGB", (side, side), background)
    square.paste(strip, ((side - strip.size[0]) // 2, (side - strip.size[1]) // 2))
    return square


def strip_size(aspect: float, long_px: int = 768) -> tuple[int, int]:
    """Pixel size of an aspect-true placard strip whose long side is ``long_px``."""
    if aspect >= 1.0:
        return long_px, max(1, int(round(long_px / aspect)))
    return max(1, int(round(long_px * aspect))), long_px


def fit_font(load_font, draw, text: str, start_px: int, max_w: float, min_px: int = 12):
    """Largest font from ``start_px`` down whose rendered ``text`` fits ``max_w`` pixels."""
    size = max(min_px, int(start_px))
    while size > min_px:
        font = load_font(size)
        if draw.textlength(str(text), font=font) <= max_w:
            return font
        size -= 2
    return load_font(min_px)


WIDE_STRIP_ASPECT = 8.0


def wide_strip(load_font, size, line1: str, line2: str, background, ink, border):
    """Plate for strips of `WIDE_STRIP_ASPECT`:1 and wider.

    A 9:1-18:1 strip is only ~20-40 atlas pixels tall, so corner rivets and rules are
    dropped and the legend is laid out as one line or two, whichever gives larger text.
    """
    from PIL import Image, ImageDraw

    w, h = size
    strip = Image.new("RGB", (w, h), background)
    draw = ImageDraw.Draw(strip)
    edge = max(2, h // 12)
    draw.rectangle((edge, edge, w - 1 - edge, h - 1 - edge), outline=border, width=max(2, edge // 2 + 1))
    max_w = w - 6 * edge
    one = f"{line1}   ·   {line2}" if line2 else line1
    single = fit_font(load_font, draw, one, int(h * .60), max_w, min_px=8)
    if line2:
        top = fit_font(load_font, draw, line1, int(h * .36), max_w, min_px=8)
        bottom = fit_font(load_font, draw, line2, int(h * .30), max_w, min_px=8)
        if min(top.size, bottom.size) > single.size:
            draw.text((w * .5, h * .31), line1, font=top, fill=ink, anchor="mm")
            draw.text((w * .5, h * .71), line2, font=bottom, fill=ink, anchor="mm")
            return strip
    draw.text((w * .5, h * .5), one, font=single, fill=ink, anchor="mm")
    return strip


# ---------------------------------------------------------------------------
# Audit (Blender)
# ---------------------------------------------------------------------------


class CardRegistry:
    """Cards registered for `audit_cards`: (obj, facing, kind, up_ref)."""

    def __init__(self):
        self.cards: list[tuple] = []

    def add(self, obj, facing: str = "eye", kind: str = "card", up_ref=None):
        self.cards.append((obj, facing, kind, up_ref))
        return obj

    def set_up_ref(self, obj, up_ref):
        """Override a card's reference "up" (e.g. aircraft-forward for a shared centre
        pedestal read from aft by both pilots, where "away from this eye" is sideways)."""
        self.cards = [(o, f, k, up_ref if o is obj else u) for o, f, k, u in self.cards]
        return obj

    def __iter__(self):
        return iter(self.cards)

    def __len__(self):
        return len(self.cards)


def _uv_frame(me, mw, poly):
    """World dP/du, dP/dv for a polygon from its first three corners, or None if degenerate."""
    loops = [me.loops[i] for i in poly.loop_indices]
    layer = me.uv_layers[0].data
    pts = [mw @ me.vertices[lp.vertex_index].co for lp in loops]
    uvs = [Vector(layer[lp.index].uv) for lp in loops]
    # Pick the corner triple with the largest UV area (fan triangles of an n-gon are thin).
    best = None
    for k in range(1, len(loops) - 1):
        d1, d2 = uvs[k] - uvs[0], uvs[k + 1] - uvs[0]
        det = d1.x * d2.y - d2.x * d1.y
        if best is None or abs(det) > abs(best[0]):
            best = (det, k)
    det, k = best
    if abs(det) < 1e-14:
        return None
    e1, e2 = pts[k] - pts[0], pts[k + 1] - pts[0]
    d1, d2 = uvs[k] - uvs[0], uvs[k + 1] - uvs[0]
    dpdu = (e1 * d2.y - e2 * d1.y) / det
    dpdv = (e2 * d1.x - e1 * d2.x) / det
    return dpdu, dpdv


def audit_cards(cards, pilot_eye, label: str, atlas_aspect: float = 1.0,
                report_dir: str | Path | None = "build/card_audit", fail: bool = True):
    """Fail the build if any registered card is back-facing, mirrored, upside down or stretched.

    ``cards``: iterable of (obj, facing[, kind[, up_ref]]). ``facing`` is "eye"
    (front toward ``pilot_eye``), "up" (horizontal, art top away from the eye) or "any"
    (orientation and art unchecked; reported only). ``kind`` "needle"/"rotor" nodes are
    also checked for a spin axis (node local -Y = Godot +Z, the axis
    FighterCockpit.SetAngle uses) that matches their face normal and points at the eye.
    ``atlas_aspect`` is the atlas width/height in pixels (1.0 for square atlases).

    Returns the report dict; raises RuntimeError on problems when ``fail``.
    """
    bpy.context.view_layer.update()
    eye = Vector(pilot_eye)
    problems: list[str] = []
    notes: list[str] = []
    entries = []
    for entry in cards:
        obj, facing = entry[0], entry[1]
        kind = entry[2] if len(entry) > 2 else "card"
        up_override = entry[3] if len(entry) > 3 else None
        me, mw = obj.data, obj.matrix_world
        record = {"name": obj.name, "facing": facing, "kind": kind}
        if not me.polygons:
            problems.append(f"{obj.name}: card has no faces")
            continue
        normal3 = mw.to_3x3()
        normal_matrix = normal3.inverted_safe().transposed()
        has_uv = bool(me.uv_layers) and facing != "any"
        for poly in me.polygons:
            n = (normal_matrix @ poly.normal).normalized()
            c = mw @ poly.center
            to_eye = (eye - c).normalized()
            ne = n.dot(to_eye)
            record.setdefault("n_dot_eye", round(ne, 3))
            record.setdefault("center", [round(v, 4) for v in c])
            record.setdefault("normal", [round(v, 4) for v in n])
            if facing == "eye" and ne <= EYE_DOT_MIN:
                problems.append(f"{obj.name}: faces away from the pilot eye (n.e={ne:+.2f})")
                break
            if facing == "up" and n.z <= UP_DOT_MIN:
                problems.append(f"{obj.name}: does not face up (n.z={n.z:+.2f})")
                break
            if not has_uv:
                continue
            frame = _uv_frame(me, mw, poly)
            if frame is None:
                problems.append(f"{obj.name}: degenerate UVs")
                break
            dpdu, dpdv = frame
            if dpdu.cross(dpdv).dot(n) <= 0.0:
                problems.append(f"{obj.name}: art is mirrored")
                break
            if up_override is not None:
                up_ref = Vector(up_override)
            elif abs(n.z) < 0.8:
                up_ref = Vector((0.0, 0.0, 1.0))
            else:
                up_ref = Vector(((c - eye).x, (c - eye).y, 0.0))
            up_ref -= n * up_ref.dot(n)
            if up_ref.length > 1e-6:
                upright = dpdv.normalized().dot(up_ref.normalized())
                record.setdefault("upright", round(upright, 3))
                if upright < UPRIGHT_DOT_MIN:
                    problems.append(f"{obj.name}: art is not upright (up.ref={upright:+.2f})")
                    break
            # World metres per atlas pixel along u and v must match (1:1 texels).
            texel = (dpdu.length / atlas_aspect) / max(dpdv.length, 1e-12)
            record.setdefault("texel_aspect", round(texel, 3))
            if abs(math.log(max(texel, 1e-9))) > math.log(1.0 + STRETCH_TOLERANCE):
                problems.append(f"{obj.name}: art is stretched (texel u/v={texel:.2f}; "
                                f"art aspect should be {texel:.2f}x the painted one)")
                break
        if kind in {"needle", "rotor"}:
            axis = (normal3 @ Vector((0.0, -1.0, 0.0))).normalized()
            poly = me.polygons[0]
            n = (normal_matrix @ poly.normal).normalized()
            off = math.degrees(math.acos(max(-1.0, min(1.0, abs(axis.dot(n))))))
            to_eye = (eye - mw @ poly.center).normalized()
            record["spin_axis_deg"] = round(off, 2)
            record["spin_axis_dot_eye"] = round(axis.dot(to_eye), 3)
            if off > NEEDLE_AXIS_WARN_DEG:
                notes.append(f"{obj.name}: spin axis (local -Y) is {off:.1f} deg off the face normal")
            if axis.dot(to_eye) <= 0.0:
                notes.append(f"{obj.name}: spin axis points away from the eye (sweep reversed)")
        entries.append(record)

    report = {"label": label, "eye": [round(v, 4) for v in eye], "cards": len(entries),
              "problems": problems, "notes": notes, "entries": entries}
    print(f"{label} card audit: {len(entries)} cards, {len(problems)} problems, {len(notes)} notes")
    for note in notes:
        print(f"  note: {note}")
    if report_dir is not None:
        out = Path(report_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{label}.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if problems and fail:
        raise RuntimeError(f"{label} cockpit card audit failed:\n  " + "\n  ".join(problems))
    return report


def unregistered_atlas_objects(collection, cards, atlas_materials):
    """Objects in ``collection`` that carry an atlas material but were never registered."""
    names = {m.name if hasattr(m, "name") else m for m in atlas_materials}
    registered = {entry[0] for entry in cards}
    return [
        obj for obj in collection.objects
        if obj.type == "MESH" and obj not in registered
        and any(m is not None and m.name in names for m in obj.data.materials)
    ]
