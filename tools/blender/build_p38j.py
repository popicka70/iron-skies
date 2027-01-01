"""Loft & build the photoreal Lockheed P-38J-25-LO Lightning exterior (Protected ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \
        --python tools/blender/build_p38j.py

Fast geometry-only test (skips 4K texture bakes):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 \
        --python tools/blender/build_p38j.py

Outputs:
    game/assets/aircraft/p38j/model/p38j_lod0.glb
    art/aircraft/p38j/p38j.blend

The primary loft authority is the public-domain AN 01-75FF-2 P-38L general arrangement
(`docs/art/reference/p38j/P-38L_AN01-75FF-2_p2.png`, 1929x2362), digitised into
`art/aircraft/p38j/profiles.json`. The L airframe shares the J-25 central nacelle,
deep chin intakes, twin booms, radiator/intercooler scoops, wing and empennage.

Cockpit compatibility contract:
- Central nacelle (`Fuselage` inside `ExteriorSkin`), `Canopy`, `CanopyFrame*`,
  `CanopyRail*`, `WindscreenArmour` (`ExteriorGlass`), and `CockpitInterior` preserve
  their exact envelope fitted to `p38j_cockpit.glb` (`check_cockpit_geometry.py`
  0 defects) and all runtime cutaway/hiding hooks in `AircraftVisual.cs`.
- Detailed exterior cockpit interior & seated 1944 USAAF P-38 pilot figure live
  under `CanopyFrameLegacy`, which `AircraftVisual.cs` hides automatically in hero
  cockpit view.
- All `airframe`-material meshes pack into a single 4K UV atlas, bake 2K Cycles AO
  and 4K world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`), and synthesize
  100% original 4K PBR maps (`p38j_paint_albedo.png`, `p38j_camo_normal.png`,
  `p38j_camo_orm.png`, `p38j_camo_ao.png`) via `build_p38j_skin.py`.
"""

from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from aircraft_blueprint import Blueprint, Planform, span_stations  # noqa: E402
from aircraft_common import (  # noqa: E402
    airfoil_loop,
    attach_occlusion,
    box,
    collection_objects,
    cylinder,
    cylinder_between,
    descendants,
    export_glb,
    image_material,
    join_meshes,
    loft,
    material,
    mesh_object,
    naca_offset,
    new_collection,
    reset_scene,
    tube_from_points,
    uv_unwrap_all,
)
from hinged_surface import rebuild_trailing_surface  # noqa: E402
from aircraft_paint import (  # noqa: E402
    atlas_unwrap,
    bake_atlas_ao,
    textured_objects,
)

ID = "p38j"
SPAN = 15.85
LENGTH = 11.53

# The model origin is the real CoG. The L drawing's wing: root LE s 2.95,
# root chord 3.07 m, tip chord ~0.5 m, mean chord 1.92 m (published wing area
# 30.43 m2, AR 8.26). The station is kept at 3.70 m so the fallback eye and the
# gear fit the drawing; validation.md records the 25 % MAC check.
COG_S = 3.70
# Drawing Z of the nose-tip column centre is raw z -0.69; the boom and wing
# centre read 0 after dz, so BP.dz = +0.45 places FRL at z = -0.170 m (gear.toml).
THRUST_Z = -0.24
BP = Blueprint(ID, nose_y=COG_S, thrust_z=THRUST_Z)
# AN 01-75FF-2 p. 2 printed dimensions: Thrust Line is +5.078 in (+0.129 m) above
# FRL (-0.170 m) -> z = -0.041 m (matching aircraft.json engine Z = -0.06 m), and
# propeller plane (CL PROPELLER) is Sta 61.875 in = 1.572 m aft of nose tip (y = +2.128 m).
PROP_THRUST_Z = -0.041
PROP_PLANE_S = 1.572


def y(s: float) -> float:
    return BP.y(s)


def z(raw: float) -> float:
    return raw + BP.dz


def windows(*pairs):
    return [(y(a), y(b)) for a, b in pairs]


def anchors(points, convert=lambda value: value):
    return [(y(station), convert(value)) for station, value in points]


# ---------------------------------------------------------------------------
# Central nacelle (EXACT envelope preserved for p38j_cockpit.glb compatibility)
# ---------------------------------------------------------------------------
FUSELAGE_TOP = BP.top_curve(
    windows((2.45, 4.60)),
    anchors([
        # cockpit sill under the canopy (the canopy loft supplies the glass top)
        # values are drawing frame; z() adds dz
        (2.45, 0.040), (3.20, 0.050), (4.00, 0.050), (4.60, 0.130)], z))

FUSELAGE_BOTTOM = BP.bottom_curve()

FUSELAGE_HALF_WIDTH = BP.half_width_curve(
    windows((3.00, 5.95)),
    anchors([
        (3.00, 0.560), (3.50, 0.520), (4.00, 0.470), (4.50, 0.400),
        (5.00, 0.320), (5.50, 0.230), (5.95, 0.150)]),
    radius=2)

FUSELAGE_END_S = 5.95
FUSELAGE_SEGMENTS = 32


def section(s: float, angle: float, offset: float = 0.0):
    half = FUSELAGE_HALF_WIDTH(y(s))
    top = FUSELAGE_TOP(y(s))
    bottom = FUSELAGE_BOTTOM(y(s))
    mid = bottom + 0.48 * (top - bottom)
    n = 2.25 if math.sin(angle) >= 0.0 else 2.45
    p = 2.0 / n
    c, t = math.cos(angle), math.sin(angle)
    radius = (top - mid) if t >= 0.0 else (mid - bottom)
    return ((half + offset) * math.copysign(abs(c) ** p, c), y(s),
            mid + (radius + offset) * math.copysign(abs(t) ** p, t))


def ring(s: float, offset: float = 0.0, count: int = FUSELAGE_SEGMENTS):
    return [section(s, math.tau * i / count, offset) for i in range(count)]


# ---------------------------------------------------------------------------
# Wing / tail / fins
# ---------------------------------------------------------------------------
def wing_planform():
    """The drawing's plan outline: LE s 2.95, root chord 3.07 m, rounded tip."""
    binned: dict[float, list[tuple[float, float]]] = {}
    for x, le, te in BP.planform(y(6.1), y(2.85)):
        if x > 7.90:
            continue
        binned.setdefault(round(x * 50) / 50.0, []).append((le, te))
    out = []
    for key in sorted(binned):
        values = binned[key]
        le = sum(v[0] for v in values) / len(values)
        te = sum(v[1] for v in values) / len(values)
        out.append((key, le, te))
    out = _smooth_outer_panel(out)
    out.append((7.925, y(4.00), y(4.20)))
    return Planform(out, 0.0, SPAN / 2)


# Straight-tapered outer panel between the boom fairing and the start of the rounded tip.
OUTER_PANEL_X = (3.20, 6.85)


def _smooth_outer_panel(rows):
    """Replace the outer panel's binned edges by their least-squares lines.

    The 2 cm bins of the scanned outline carry single-bin spikes of +-15 mm; through
    the PCHIP planform they showed as a zig-zag leading and trailing edge (and a
    jagged aileron).  The AN 01-75FF-2 outer panel is straight-tapered, so the
    panel takes its fitted lines (rms 14 mm to the bins); the tip keeps the
    drawing's rounding with the spikes filtered by a 5-bin moving average, blended
    into the lines over 0.2 m.
    """
    x0, x1 = OUTER_PANEL_X
    panel = [r for r in rows if x0 <= r[0] <= x1]
    n = len(panel)
    mx = sum(r[0] for r in panel) / n

    def line(idx):
        my = sum(r[idx] for r in panel) / n
        b = sum((r[0] - mx) * (r[idx] - my) for r in panel) / sum((r[0] - mx) ** 2 for r in panel)
        return lambda xx: my + b * (xx - mx)

    le_fit, te_fit = line(1), line(2)
    tip_idx = [i for i, r in enumerate(rows) if r[0] > x1]

    def avg(i, idx):
        win = [rows[j][idx] for j in range(max(tip_idx[0], i - 2), min(len(rows), i + 3))]
        return sum(win) / len(win)

    out = []
    for i, (xx, le, te) in enumerate(rows):
        if x0 <= xx <= x1:
            le, te = le_fit(xx), te_fit(xx)
        elif xx > x1:
            w = min(1.0, (xx - x1) / 0.20)
            le = (1.0 - w) * le_fit(xx) + w * avg(i, 1)
            te = (1.0 - w) * te_fit(xx) + w * avg(i, 2)
        out.append((xx, le, te))
    return out


def tail_planform():
    """The drawing's tailplane outline: nearly constant chord to |x| 3.0, rounded tip."""
    binned: dict[float, list[tuple[float, float]]] = {}
    for x, le, te in BP.planform(y(11.65), y(9.85)):
        if x > TAIL_SPAN_HALF - 0.02:
            continue
        binned.setdefault(round(x * 50) / 50.0, []).append((le, te))
    out = []
    for key in sorted(binned):
        values = binned[key]
        le = sum(v[0] for v in values) / len(values)
        te = sum(v[1] for v in values) / len(values)
        out.append((key, le, te))
    out.append((TAIL_SPAN_HALF, y(10.40), y(10.84)))
    return Planform(out, 0.0, TAIL_SPAN_HALF)


WING = wing_planform()
WING_ROOT_Z = 0.0
WING_DIHEDRAL = math.radians(5.667)   # 5 deg 40 min (AN 01-75FF-2 note)
WING_TIP_Z = WING_ROOT_Z + math.tan(WING_DIHEDRAL) * (SPAN / 2)
WING_ROOT_THICKNESS = 0.160           # NACA 23016
WING_TIP_THICKNESS = 0.120            # NACA 4412
WING_ROOT_CAMBER = 0.020
WING_TIP_CAMBER = 0.030

TAIL_SPAN_HALF = 3.35
TAIL_ROOT_LE_S = 10.23
TAIL_ROOT_TE_S = 11.26
TAIL_TIP_LE_S = 10.40
TAIL_TIP_TE_S = 10.84
TAIL_ROOT_Z = 0.50
TAIL_THICKNESS = 0.10

FIN_X = 2.43
FIN_BASE_Z = 0.56
FIN_TOP_Z = 1.80
FIN_BASE_LE_S = 10.04
FIN_BASE_TE_S = 11.52
FIN_TOP_LE_S = 10.60
FIN_TOP_TE_S = 10.90
FIN_THICKNESS = 0.090
RUDDER_HINGE_FRACTION = 0.72

BOOM_X = 2.43
BOOM_FRONT_S = 1.10
BOOM_TAIL_S = 11.30

GROUND_Z = -2.30
MAIN_S = 4.65
MAIN_WHEEL_RADIUS = 0.457   # 36 in tyre
MAIN_WHEEL_WIDTH = 0.24
NOSE_S = 1.95
NOSE_WHEEL_RADIUS = 0.343   # 27 in tyre
NOSE_WHEEL_WIDTH = 0.18


def wing_z(x: float) -> float:
    return WING_ROOT_Z + math.tan(WING_DIHEDRAL) * abs(x)


def wing_t(x: float) -> float:
    return min(1.0, abs(x) / (SPAN / 2))


def wing_thickness(t: float) -> float:
    return WING_ROOT_THICKNESS + (WING_TIP_THICKNESS - WING_ROOT_THICKNESS) * t


def wing_camber(t: float) -> float:
    return WING_ROOT_CAMBER + (WING_TIP_CAMBER - WING_ROOT_CAMBER) * t


def _side_value(samples, s):
    target = y(s)
    pts = sorted(samples)
    if target <= pts[0][0]:
        return pts[0][1]
    if target >= pts[-1][0]:
        return pts[-1][1]
    for (y0, v0), (y1, v1) in zip(pts, pts[1:]):
        if y0 <= target <= y1:
            return v0 + (v1 - v0) * (target - y0) / max(y1 - y0, 1e-9)
    return pts[-1][1]


def side_top(s: float) -> float:
    return _side_value(BP.side_top_samples(), s)


def side_bottom(s: float) -> float:
    return _side_value(BP.side_bottom_samples(), s)


def wing_point(x: float, chord_fraction: float, upper: bool):
    le, te = WING.edges(x)
    chord = max(le - te, 0.004)
    t = wing_t(x)
    yc, yt, _ = naca_offset(wing_camber(t), 0.4, wing_thickness(t), chord_fraction)
    off = yc + yt if upper else yc - yt
    return (x, le - chord_fraction * chord, wing_z(x) + off * chord)


# ---------------------------------------------------------------------------
# Helpers: tagging, hierarchy, tubes & contoured tyres
# ---------------------------------------------------------------------------
def ensure_outward_normals(obj: bpy.types.Object) -> None:
    """Guarantee consistent outward face winding (positive signed volume on closed meshes)."""
    if obj.type != "MESH" or obj.data is None or not obj.data.polygons:
        return
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bm.calc_volume(signed=True) < 0.0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def set_part_tag(obj: bpy.types.Object, tag_id: int) -> None:
    """Stamp `part_tag` corner color attribute (R = tag_id / 10, G = 1) for 4K skin synthesis."""
    if obj.type != "MESH" or obj.data is None:
        return
    attr = obj.data.color_attributes.get("part_tag")
    if attr is None:
        attr = obj.data.color_attributes.new(name="part_tag", type="FLOAT_COLOR", domain="CORNER")
    val = tag_id / 10.0
    attr.data.foreach_set("color", [val, 1.0, 0.0, 1.0] * len(attr.data))


def _parent(child, parent):
    bpy.context.view_layer.update()
    child.parent = parent
    child.matrix_parent_inverse = parent.matrix_world.inverted()


def clean_tube(name, points, radius, collection, mat, resolution=2):
    bpy.ops.object.select_all(action="DESELECT")
    return tube_from_points(name, points, radius, collection, mat, resolution=resolution)


def build_contoured_wheel(
    name: str,
    center: tuple[float, float, float],
    radius: float,
    width: float,
    exterior,
    mats,
    rim_ratio: float = 0.46,
    n_seg: int = 32,
    bolt_count: int = 8,
) -> bpy.types.Object:
    """Build a realistic rounded-shoulder rubber tyre + recessed multi-bolt aluminum hub."""
    cx, cy, cz = center
    r_in = radius * rim_ratio
    r_out = radius
    r_mid = 0.5 * (r_in + r_out)
    r_tube = 0.5 * (r_out - r_in)
    hw = 0.5 * width
    # Cross-section profile (x_offset, radial_dist) around the tyre tread & sidewalls
    prof = [
        (hw * 0.78, r_in),
        (hw * 0.98, r_mid - 0.35 * r_tube),
        (hw * 1.00, r_mid + 0.15 * r_tube),
        (hw * 0.86, r_mid + 0.65 * r_tube),
        (hw * 0.56, r_out - 0.008),
        (0.0, r_out),
        (-hw * 0.56, r_out - 0.008),
        (-hw * 0.86, r_mid + 0.65 * r_tube),
        (-hw * 1.00, r_mid + 0.15 * r_tube),
        (-hw * 0.98, r_mid - 0.35 * r_tube),
        (-hw * 0.78, r_in),
    ]
    n_p = len(prof)
    verts = []
    for si in range(n_seg):
        ang = math.tau * si / n_seg
        ca, sa = math.cos(ang), math.sin(ang)
        for px, pr in prof:
            verts.append((cx + px, cy + pr * ca, cz + pr * sa))
    faces = []
    for si in range(n_seg):
        sn = (si + 1) % n_seg
        for pi in range(n_p - 1):
            faces.append((si * n_p + pi, sn * n_p + pi, sn * n_p + pi + 1, si * n_p + pi + 1))

    parts = [
        mesh_object(name + "_Tyre", verts, faces, exterior, mats["tyre"],
                    smooth=True, split_angle_deg=55.0),
        # Main rim barrel
        cylinder(name + "_Rim", center, r_in * 1.03, width * 0.76, exterior,
                 mats["metal_hub"], axis=(1, 0, 0), vertices=24),
        # Recessed inner wheel dish
        cylinder(name + "_Dish", center, r_in * 0.82, width * 0.62, exterior,
                 mats["metal_strut"], axis=(1, 0, 0), vertices=20),
        # Brake drum + axle cap
        cylinder(name + "_Cap", center, r_in * 0.32, width * 0.86, exterior,
                 mats["dark"], axis=(1, 0, 0), vertices=14),
    ]
    # Rim retaining bolts on both faces
    for side in (-1.0, 1.0):
        bx = cx + side * width * 0.34
        for bi in range(bolt_count):
            ang = math.tau * bi / bolt_count
            by = cy + r_in * 0.62 * math.cos(ang)
            bz = cz + r_in * 0.62 * math.sin(ang)
            parts.append(cylinder(f"{name}_Bolt_{side:+.0f}_{bi}", (bx, by, bz),
                                  0.011, 0.014, exterior, mats["chrome"],
                                  axis=(1, 0, 0), vertices=6))
    return join_meshes(name, parts, exterior)


# ---------------------------------------------------------------------------
# Wing, root fillets, Fowler flap tracks, control surfaces & dive flaps
# ---------------------------------------------------------------------------
def build_wing(exterior, mats):
    # Build port (WingL, x <= 0) and starboard (WingR, x >= 0) as separate lofts so
    # hinged_surface.rebuild_trailing_surface (which filters by abs(c.x)) never cuts
    # across into the opposite half-wing. Both join cleanly into ExteriorSkin.
    half = span_stations(SPAN / 2, 36)

    def _wing_rings(xs_list):
        out = []
        for x in xs_list:
            le, te = WING.edges(x)
            chord = max(le - te, 0.004)
            t = wing_t(x)
            out.append([(x, le - cx * chord, wing_z(x) + cz * chord)
                        for cx, cz in airfoil_loop(wing_camber(t), 0.4,
                                                   wing_thickness(t), count=28)])
        return out

    xs_l = [-x for x in reversed(half)]
    xs_r = list(half)
    wing_l = loft("WingL", _wing_rings(xs_l), exterior, mats["skin"],
                  cap_start=True, cap_end=False, split_angle_deg=32.0)
    wing_r = loft("WingR", _wing_rings(xs_r), exterior, mats["skin"],
                  cap_start=False, cap_end=True, split_angle_deg=32.0)
    set_part_tag(wing_l, 1)
    set_part_tag(wing_r, 1)
    wing_by_side = {"L": wing_l, "R": wing_r}

    # Smooth wing-to-nacelle root fairings (aft of cockpit sill & below sill, zero cockpit intrusion!)
    # Ensure |x_out| > |x_in| at every station and enforce positive outward volume (fixes inside-out shells).
    for sign, side in ((-1, "L"), (1, "R")):
        fillet_rings = []
        for fi in range(12):
            u = fi / 11.0
            s_st = 3.25 + 2.55 * u  # s 3.25..5.80 -> Y = +0.45..-2.10
            yy = y(s_st)
            hw_f = _pod_half_width(s_st)
            flare = math.sin(math.pi * u) ** 0.72
            # Blend from inside nacelle flank out onto upper/lower wing root, staying strictly below sill
            x_in_abs = max(0.03, hw_f - 0.07)
            x_out_abs = max(x_in_abs + 0.05, hw_f + 0.16 * flare)
            x_in = sign * x_in_abs
            x_out = sign * x_out_abs
            wz = wing_z(x_out_abs)
            le_w, te_w = WING.edges(x_out_abs)
            chord_w = max(le_w - te_w, 0.5)
            cf = max(0.05, min(0.95, (le_w - yy) / chord_w))
            _, yt, _ = naca_offset(WING_ROOT_CAMBER, 0.4, WING_ROOT_THICKNESS, cf)
            z_up = wz + yt * chord_w + 0.050 * flare
            z_lo = wz - yt * chord_w - 0.040 * flare
            z_mid = wz
            row = [
                (x_in, yy, z_up + 0.022 * flare),
                (x_out, yy, z_up - 0.018 * flare),
                (x_out + sign * (0.035 * flare + 0.012), yy, z_mid),
                (x_out, yy, z_lo + 0.018 * flare),
                (x_in, yy, z_lo - 0.022 * flare),
                (x_in - sign * 0.025, yy, z_mid),
            ]
            # Order CCW looking along -Y (direction of increasing fi) so normals point strictly outward
            fillet_rings.append(list(reversed(row)) if sign > 0 else row)
        fillet = loft(f"WingRootFillet{side}", fillet_rings, exterior, mats["skin"],
                      cap_start=True, cap_end=True, split_angle_deg=40.0)
        ensure_outward_normals(fillet)
        set_part_tag(fillet, 1)

    # Iconic P-38 Fowler flap track fairings ("canoes") under wing TE
    for sign, side in ((-1, "L"), (1, "R")):
        for idx, fx in enumerate((1.55, 3.25, 4.15)):
            xx = sign * fx
            le, te = WING.edges(xx)
            chord = max(le - te, 0.5)
            y_front = le - 0.62 * chord
            y_rear = te + 0.03
            z_lo = wing_point(xx, 0.78, False)[2]
            canoe_rings = []
            for k, (u, rx, rz) in enumerate((
                (0.00, 0.012, 0.012), (0.20, 0.034, 0.034), (0.50, 0.036, 0.038),
                (0.80, 0.024, 0.028), (1.00, 0.008, 0.010),
            )):
                yy = y_front + (y_rear - y_front) * u
                zz = z_lo - 0.048 - 0.010 * math.sin(math.pi * u)
                canoe_rings.append([
                    (xx + rx * math.cos(math.tau * j / 10), yy, zz + rz * math.sin(math.tau * j / 10))
                    for j in range(10)
                ])
            canoe = loft(f"FlapTrack{side}{idx}", canoe_rings, exterior, mats["skin"],
                         cap_start=True, cap_end=True, split_angle_deg=42.0)
            ensure_outward_normals(canoe)
            set_part_tag(canoe, 1)

    # Ailerons: cut out of the wing loft around a straight hinge on the 70 % chord line
    # (outer panel |x| 4.62..7.34). Each side cuts only its own half-wing (WingL/WingR).
    for sign, side in ((-1, "L"), (1, "R")):
        # AN 01-75FF-2 plan: aileron from 182 in to 289 in (|x| 4.62..7.34 m), "hinge
        # centreline at 70 % C". The nose leads the hinge axis by its radius (~3 % C).
        xa, xb, fc = 4.62, 7.34, 0.67
        hinge_y = []
        for xx in (xa, xb):
            le, te = WING.edges(sign * xx)
            hinge_y.append(le - fc * (le - te))
        w_half = wing_by_side[side]
        res = rebuild_trailing_surface(
            "Aileron" + side, float(sign), xa, xb, hinge_y[0], hinge_y[1],
            [w_half], [w_half], exterior, mats["skin"],
            cove_name="WingCove" + side, n_span=14, n_chord=10, split_angle_deg=32.0,
        )
        set_part_tag(res.obj, 5)
        set_part_tag(res.cove, 1)

    # Fowler Flaps (runtime animated nodes: FlapL/R):
    # Authentic P-38 twin-segment layout (inboard between pod and boom |x| 0.72..1.88,
    # outboard between boom fairing and aileron |x| 3.16..4.48) sharing ONE exact
    # straight hinge axis (line_is_axis=True) cut cleanly out of WingL/WingR (0% overlay!).
    flap_x0, flap_x1 = 0.72, 4.48
    le_f0, te_f0 = WING.edges(flap_x0)
    le_f1, te_f1 = WING.edges(flap_x1)
    flap_y0 = le_f0 - 0.76 * (le_f0 - te_f0)
    flap_y1 = le_f1 - 0.76 * (le_f1 - te_f1)

    def _flap_axis_y(ax: float) -> float:
        return flap_y0 + (flap_y1 - flap_y0) * (ax - flap_x0) / (flap_x1 - flap_x0)

    for sign, side in ((-1, "L"), (1, "R")):
        w_half = wing_by_side[side]
        in_res = rebuild_trailing_surface(
            f"FlapIn{side}", float(sign), 0.72, 1.88,
            _flap_axis_y(0.72), _flap_axis_y(1.88),
            [w_half], [w_half], exterior, mats["skin"],
            cove_name=f"FlapInCove{side}", n_span=8, n_chord=8,
            split_angle_deg=32.0, line_is_axis=True,
        )
        out_res = rebuild_trailing_surface(
            f"FlapOut{side}", float(sign), 3.16, 4.48,
            _flap_axis_y(3.16), _flap_axis_y(4.48),
            [w_half], [w_half], exterior, mats["skin"],
            cove_name=f"FlapOutCove{side}", n_span=8, n_chord=8,
            split_angle_deg=32.0, line_is_axis=True,
        )
        set_part_tag(in_res.cove, 1)
        set_part_tag(out_res.cove, 1)

        # Combine both segments into one FlapL/R mesh with origin on the common hinge axis.
        common_pivot = 0.5 * (in_res.pivot + out_res.pivot)
        common_axis = (in_res.pivot - out_res.pivot).normalized()
        if common_axis.x < 0.0:
            common_axis = -common_axis
        for seg in (in_res.obj, out_res.obj):
            delta = seg.location - common_pivot
            for v in seg.data.vertices:
                v.co += delta
            seg.location = common_pivot
            seg.data.update()
        flap_obj = join_meshes("Flap" + side, [in_res.obj, out_res.obj], exterior)
        set_part_tag(flap_obj, 5)
        if sign < 0:
            g_ax = (round(common_axis.x, 4), round(common_axis.z, 4), round(-common_axis.y, 4))
            print(f"[p38j] FlapL common Godot axis: {g_ax}, pivot_bl={tuple(round(c, 4) for c in common_pivot)}")
    set_part_tag(wing_l, 1)
    set_part_tag(wing_r, 1)

    # P-38J-25 Dive-Recovery Flaps under outer wings (DiveFlapL/R)
    for sign, side in ((-1, "L"), (1, "R")):
        xs2 = [sign * (4.55 + (6.45 - 4.55) * i / 8.0) for i in range(9)]
        rings = []
        for x in xs2:
            le, te = WING.edges(x)
            chord = max(le - te, 0.004)
            y0 = le - 0.30 * chord
            y1 = le - 0.62 * chord
            zz = wing_z(x) - 0.50 * wing_thickness(wing_t(x)) * chord - 0.032
            rings.append([
                (x, y0, zz + 0.011), (x, y1, zz + 0.009),
                (x, y1, zz - 0.009), (x, y0, zz - 0.011),
            ])
        df_parts = [loft(f"DiveFlapPlate{side}", rings, exterior, mats["skin"],
                         cap_start=True, cap_end=True, split_angle_deg=40.0)]
        set_part_tag(df_parts[0], 5)
        # Actuator hinge brackets
        for fx in (4.85, 5.50, 6.15):
            xx = sign * fx
            le, te = WING.edges(xx)
            chord = max(le - te, 0.004)
            yy = le - 0.36 * chord
            zz = wing_z(xx) - 0.50 * wing_thickness(wing_t(xx)) * chord - 0.015
            df_parts.append(box(f"DiveFlapHinge{side}_{fx:.2f}", (xx, yy, zz),
                                (0.024, 0.14, 0.032), exterior, mats["metal_strut"]))
        df_obj = join_meshes("DiveFlap" + side, df_parts, exterior)
        set_part_tag(df_obj, 5)


# ---------------------------------------------------------------------------
# Tailplane, Elevators, Twin Fins & cleanly separated Rudders
# ---------------------------------------------------------------------------
def build_tail(exterior, mats):
    plan = tail_planform()
    half = span_stations(TAIL_SPAN_HALF, 28)

    def _tp_rings(xs_list):
        out = []
        for x in xs_list:
            le, te = plan.edges(x)
            chord = max(le - te, 0.004)
            a = min(1.0, abs(x) / TAIL_SPAN_HALF)
            if a > 0.985:
                mid = 0.5 * (le + te)
                f = max(0.0, (1.0 - a) / 0.015)
                le = mid + (le - mid) * f
                te = mid + (te - mid) * f
                chord = max(le - te, 0.004)
            out.append([(x, le - cx * chord, TAIL_ROOT_Z + cz * chord)
                        for cx, cz in airfoil_loop(0.0, 0.4, TAIL_THICKNESS, count=20)])
        return out

    # Split port/starboard static tailplanes so ElevatorL/R cuts stay strictly on their own side.
    tp_l = loft("TailplaneL", _tp_rings([-x for x in reversed(half)]), exterior, mats["skin"],
                cap_start=True, cap_end=False, split_angle_deg=32.0)
    tp_r = loft("TailplaneR", _tp_rings(list(half)), exterior, mats["skin"],
                cap_start=False, cap_end=True, split_angle_deg=32.0)
    set_part_tag(tp_l, 4)
    set_part_tag(tp_r, 4)

    # Elevators: authentic P-38 between-the-booms elevator (|x| 0.005..1.98), cleanly
    # cut out of TailplaneL/R with sealed coves via rebuild_trailing_surface (0% overlay!).
    # Fixed outer horizontal stabilizer tips outboard of the booms remain solid.
    elev_xa, elev_xb = 0.005, 1.98
    le_e0, te_e0 = plan.edges(0.05)
    elev_axis_y = le_e0 - 0.70 * (le_e0 - te_e0)
    for sign, side, tp_half in ((-1, "L", tp_l), (1, "R", tp_r)):
        eres = rebuild_trailing_surface(
            "Elevator" + side, float(sign), elev_xa, elev_xb, elev_axis_y, elev_axis_y,
            [tp_half], [tp_half], exterior, mats["skin"],
            cove_name="TailplaneCove" + side,
            end_gap=0.006, n_span=10, n_chord=8, split_angle_deg=32.0,
            line_is_axis=True,
        )
        set_part_tag(eres.obj, 5)
        set_part_tag(eres.cove, 4)
        if sign < 0:
            g_ax = (round(eres.axis.x, 4), round(eres.axis.z, 4), round(-eres.axis.y, 4))
            print(f"[p38j] ElevatorL Godot axis: {g_ax}, pivot_bl={tuple(round(c, 4) for c in eres.pivot)}")
    set_part_tag(tp_l, 4)
    set_part_tag(tp_r, 4)

    build_fins(exterior, mats)


def _fin_outline():
    """The drawing's own fin side outline (z, leading edge y, trailing edge y).

    Smooths the small CL HINGE arrow-gap flat in profiles.json around z = 1.00..1.76
    so the upper rudder trailing edge follows the smooth elliptical AN 01-75FF-2 curve.
    """
    raw = BP.fin_outline(y(11.6), y(10.0), FIN_BASE_Z - 0.02)
    out = []
    for zv, le, te in raw:
        if 1.00 <= zv <= 1.76:
            # Smooth elliptical arc through (z=0.65, y=-7.82), (z=1.10, y=-7.76),
            # (z=1.58, y=-7.51), merging into profiles.json at z=1.76 (y=-7.25).
            u = (zv - 0.65) / 1.14
            te_ell = -7.08 - 0.74 * math.sqrt(max(0.0, 1.0 - u * u))
            te = min(te, te_ell)
        out.append((zv, le, te))
    return out


def _outline_edges(outline, z_val):
    if z_val <= outline[0][0]:
        return outline[0][1], outline[0][2]
    if z_val >= outline[-1][0]:
        return outline[-1][1], outline[-1][2]
    for (z0, le0, te0), (z1, le1, te1) in zip(outline, outline[1:]):
        if z0 <= z_val <= z1:
            f = (z_val - z0) / max(z1 - z0, 1e-9)
            return le0 + (le1 - le0) * f, te0 + (te1 - te0) * f
    return outline[-1][1], outline[-1][2]


def build_fins(exterior, mats):
    outline = _fin_outline()
    base_z, top_z = outline[0][0], outline[-1][0]
    hinge_y = hinge_z = 0.0
    for sign, side in ((-1, "L"), (1, "R")):
        # Fixed Fin (0..RUDDER_HINGE_FRACTION chord cleanly truncated at hinge so
        # RudderL/R never Z-fights against FinL/R!)
        levels = [base_z + (top_z - base_z) * math.sin(
            0.5 * math.pi * i / 22.0) for i in range(23)]
        levels[-1] = top_z
        rings = []
        for level in levels:
            f = (level - base_z) / max(top_z - base_z, 1e-6)
            le, te = _outline_edges(outline, level)
            chord = max(le - te, 0.06)
            thickness = FIN_THICKNESS * (0.72 + 0.28 * f)
            max_xc = RUDDER_HINGE_FRACTION - 0.005 if f < 0.94 else 0.98
            xs = [max_xc * 0.5 * (1.0 - math.cos(math.pi * k / 16.0)) for k in range(17)]
            rings.append(
                [(sign * FIN_X + naca_offset(0.0, 0.4, thickness, xc)[1] * chord,
                  le - xc * chord, level) for xc in xs]
                + [(sign * FIN_X - naca_offset(0.0, 0.4, thickness, xc)[1] * chord,
                    le - xc * chord, level) for xc in reversed(xs[1:])])
        fin_obj = loft("Fin" + side, rings, exterior, mats["skin"], cap_start=True,
                       cap_end=True, split_angle_deg=32.0)
        set_part_tag(fin_obj, 4)

        # Ventral fin lower lobe below the boom tail (classic P-38 twin-tail look,
        # stays within the drawing's side outline)
        v_rings = []
        for vi, (vz, vle, vte, vth) in enumerate((
            (0.45, y(10.15), y(11.46), 0.042),
            (0.24, y(10.22), y(11.42), 0.036),
            (0.06, y(10.35), y(11.34), 0.026),
            (-0.04, y(10.55), y(11.18), 0.014),
        )):
            vc = max(vle - vte, 0.08)
            xs = [0.5 * (1.0 - math.cos(math.pi * k / 10.0)) for k in range(11)]
            v_rings.append(
                [(sign * FIN_X + naca_offset(0.0, 0.4, vth / max(vc, 0.2) * 2.2, xc)[1] * vc,
                  vle - xc * vc, vz) for xc in xs]
                + [(sign * FIN_X - naca_offset(0.0, 0.4, vth / max(vc, 0.2) * 2.2, xc)[1] * vc,
                    vle - xc * vc, vz) for xc in reversed(xs[1:])])
        vfin = loft(f"FinVentral{side}", v_rings, exterior, mats["skin"],
                    cap_start=True, cap_end=True, split_angle_deg=34.0)
        set_part_tag(vfin, 4)

        # Rudder: cleanly occupies RUDDER_HINGE_FRACTION..1.00 chord (zero overlap!)
        hinge_level = base_z + 0.55 * (top_z - base_z)
        hinge_le, hinge_te = _outline_edges(outline, hinge_level)
        hinge_y = hinge_le + (1.0 - RUDDER_HINGE_FRACTION) * (hinge_te - hinge_le)
        hinge_z = hinge_level
        rudder_rings = []
        for i in range(15):
            level = base_z + 0.94 * (top_z - base_z) * i / 14.0
            f = (level - base_z) / max(top_z - base_z, 1e-6)
            le, te = _outline_edges(outline, level)
            chord = max(le - te, 0.06)
            thickness = FIN_THICKNESS * (0.72 + 0.28 * f)
            xs = [RUDDER_HINGE_FRACTION + 0.004 + (1.0 - RUDDER_HINGE_FRACTION - 0.004) * k / 10.0
                  for k in range(11)]
            pts = ([(naca_offset(0.0, 0.4, thickness, xc)[1] * chord,
                     le - xc * chord - hinge_y, level - hinge_z) for xc in xs]
                   + [(-naca_offset(0.0, 0.4, thickness, xc)[1] * chord,
                       le - xc * chord - hinge_y, level - hinge_z) for xc in reversed(xs)])
            rudder_rings.append(pts)
        obj = loft("Rudder" + side, rudder_rings, exterior, mats["skin"],
                   cap_start=True, cap_end=True, split_angle_deg=32.0)
        obj.location = (sign * FIN_X, hinge_y, hinge_z)
        set_part_tag(obj, 5)

    # Lesson 36: one Rudder contract empty at the mean hinge; both meshes parented.
    rudder = bpy.data.objects.new("Rudder", None)
    exterior.objects.link(rudder)
    rudder.location = (0.0, hinge_y, hinge_z)
    for obj in list(exterior.objects):
        if obj.name in ("RudderL", "RudderR"):
            _parent(obj, rudder)


# ---------------------------------------------------------------------------
# Canopy (EXACT envelope preserved!) & Exterior Pilot / Cockpit (CanopyFrameLegacy)
# ---------------------------------------------------------------------------
CANOPY_TOP_S = [(3.20, 0.415), (3.40, 0.435), (3.60, 0.435), (3.80, 0.435),
                (4.00, 0.395), (4.20, 0.335), (4.40, 0.265), (4.60, 0.235),
                (4.80, 0.175)]
CANOPY_WIDTH = [(2.94, 0.340), (3.20, 0.40), (3.60, 0.40),
                (4.00, 0.36), (4.40, 0.28), (4.80, 0.16)]
WS_FOOT_S = 2.94
WS_BOW_S = 3.20
WS_FL = (-0.215, y(WS_FOOT_S), 0.614)
WS_FR = (+0.215, y(WS_FOOT_S), 0.614)
# Exact canopy_ring(s=3.20, count=21, exp=2.5) stations j=12 and j=8 so QuarterPanes & Armour join seamlessly
WS_BL = (-0.1563, y(WS_BOW_S), 0.8506)
WS_BR = (+0.1563, y(WS_BOW_S), 0.8506)


def _interp(table, s):
    for (s0, v0), (s1, v1) in zip(table, table[1:]):
        if s0 <= s <= s1:
            return v0 + (v1 - v0) * (s - s0) / (s1 - s0)
    return table[-1][1] if s > table[-1][0] else table[0][1]


def canopy_ring(y_value, width, top, base, count=21, exponent=2.5):
    power = 2.0 / exponent
    ring_pts = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        c, sn = math.cos(theta), math.sin(theta)
        x = width * math.copysign(abs(c) ** power, c)
        zz = base + (top - base) * (abs(sn) ** power)
        ring_pts.append((x, y_value, zz))
    return ring_pts


def build_canopy(exterior, mats):
    """Exterior canopy glass & framing envelope fitted to planar P-38J windscreen."""
    bow_y = y(WS_BOW_S)
    front_y = y(WS_FOOT_S)
    fl, fr, bl, br = WS_FL, WS_FR, WS_BL, WS_BR

    # Smooth aft teardrop canopy (s=3.20..4.80) built first so bow ring vertices are shared exactly
    ss_aft = [WS_BOW_S + (4.80 - WS_BOW_S) * i / 16.0 for i in range(17)]
    aft_rings = []
    for s in ss_aft:
        top = z(_interp(CANOPY_TOP_S, s))
        base = max(FUSELAGE_TOP(y(s)), top - 0.62)
        aft_rings.append(canopy_ring(y(s), _interp(CANOPY_WIDTH, s), top, base))

    bow_ring = aft_rings[0]  # 21 vertices: j=0 (+X sill) -> j=8 (WS_BR) -> j=10 (crown) -> j=12 (WS_BL) -> j=20 (-X sill)
    glass_verts = [fl, fr, br, bl]
    # Outward-facing flat bulletproof front quad (+Y/+Z normal)
    glass_faces = [(3, 2, 1, 0)]

    # Eyebrow triangular fan stitching straight WS_BL..WS_BR edge seamlessly to bow_ring[12..8] crown
    eb_off = len(glass_verts)
    glass_verts.extend(bow_ring[8:13])  # 0:j=8(BR), 1:j=9, 2:j=10(crown), 3:j=11, 4:j=12(BL)
    glass_faces.extend([
        (3, 2, eb_off + 1),
        (3, eb_off + 1, eb_off + 2),
        (3, eb_off + 2, eb_off + 3),
        (3, eb_off + 3, eb_off + 4),
    ])

    # Curved quarter panes seamlessly joining the flat bulletproof pane to side sills (s=2.94..3.20)
    # Use 9 cross-ribs (j=0..8) matching bow_ring[8..0] / bow_ring[12..20] exactly at t=1.0
    for s_dir in (-1.0, 1.0):
        foot_pt = Vector(fr if s_dir > 0 else fl)
        w_f = _interp(CANOPY_WIDTH, WS_FOOT_S)
        b_f = FUSELAGE_TOP(front_y)
        sill_f = Vector((s_dir * w_f, front_y, b_f))
        t0_row = [
            (
                foot_pt.x + (sill_f.x - foot_pt.x) * (math.sin(j / 8.0 * math.pi * 0.5) ** 0.85),
                front_y,
                sill_f.z + (foot_pt.z - sill_f.z) * (math.cos(j / 8.0 * math.pi * 0.5) ** 0.85),
            )
            for j in range(9)
        ]
        t1_row = [bow_ring[8 - j] if s_dir > 0 else bow_ring[12 + j] for j in range(9)]
        q_ribs = [
            [tuple(Vector(t0_row[j]).lerp(Vector(t1_row[j]), k / 8.0)) for j in range(9)]
            for k in range(9)
        ]
        base_idx = len(glass_verts)
        nr, nc = len(q_ribs), len(q_ribs[0])
        for row in q_ribs:
            glass_verts.extend(row)
        for i in range(nr - 1):
            for j in range(nc - 1):
                q = (base_idx + i * nc + j, base_idx + i * nc + j + 1,
                     base_idx + (i + 1) * nc + j + 1, base_idx + (i + 1) * nc + j)
                glass_faces.append(q[::-1] if s_dir > 0 else q)

    aft_off = len(glass_verts)
    for ring_ in aft_rings:
        glass_verts.extend(ring_)
    for i in range(len(aft_rings) - 1):
        for j in range(20):
            glass_faces.append((
                aft_off + i * 21 + j, aft_off + i * 21 + j + 1,
                aft_off + (i + 1) * 21 + j + 1, aft_off + (i + 1) * 21 + j,
            ))

    mesh_object("Canopy", glass_verts, glass_faces, exterior, mats["glass"],
                smooth=True, split_angle_deg=52.0)

    foot_ring = []
    for j in range(15):
        u = -1.0 + 2.0 * j / 14.0
        w_f = _interp(CANOPY_WIDTH, WS_FOOT_S)
        px = u * w_f
        if abs(px) <= fr[0]:
            pz = fl[2]
        else:
            frac = (abs(px) - fr[0]) / max(1e-4, w_f - fr[0])
            pz = fl[2] + (FUSELAGE_TOP(front_y) - fl[2]) * (frac ** 1.35)
        foot_ring.append((px, front_y, pz))
    tube_from_points("CanopyFrameFoot", foot_ring, 0.015, exterior, mats["frame"])

    for name, s, radius in (("Windscreen", WS_BOW_S, 0.020),
                            ("Rear", 4.40, 0.016),
                            ("RearFixed", 4.78, 0.014)):
        top = z(_interp(CANOPY_TOP_S, s))
        base = max(FUSELAGE_TOP(y(s)), top - 0.62)
        tube_from_points(f"CanopyFrame{name}",
                         canopy_ring(y(s), _interp(CANOPY_WIDTH, s) + 0.004,
                                     top + 0.004, base, count=15),
                         radius, exterior, mats["frame"])
    tube_from_points("CanopyFramePostL", [fl, bl], 0.015, exterior, mats["frame"])
    tube_from_points("CanopyFramePostR", [fr, br], 0.015, exterior, mats["frame"])
    for side in (-1.0, 1.0):
        points = [(side * (_interp(CANOPY_WIDTH, s) + 0.002), y(s),
                   max(FUSELAGE_TOP(y(s)), z(_interp(CANOPY_TOP_S, s)) - 0.62))
                  for s in [WS_FOOT_S] + ss_aft]
        tube_from_points(f"CanopyRail{'L' if side < 0 else 'R'}", points, 0.012,
                         exterior, mats["frame"])
    mesh_object("WindscreenArmour", [bl, br, fr, fl], [(0, 1, 2, 3)], exterior, mats["glass"])


def build_exterior_cockpit_legacy(exterior, mats):
    """Exterior-only cockpit detail & seated 1944 USAAF P-38 pilot (`CanopyFrameLegacy`).

    `AircraftVisual.cs` hides `CanopyFrameLegacy` whenever the 3D hero cockpit is
    active, so this enriches exterior/gallery/chase views with zero cockpit-camera
    obstruction and zero impact on `check_cockpit_geometry.py`.
    """
    # P-38J cockpit span: s=3.00..4.40 -> Y=+0.70..-0.70, sill Z~0.50, canopy roof Z=0.885
    parts = [
        # Matte anti-glare coaming deck, instrument hood & N-3B reflector gunsight
        box("ExtGlareShield", (0.0, y(2.97), 0.59), (0.48, 0.14, 0.040),
            exterior, mats["cockpit_dark"], rotation=(math.radians(-6.0), 0.0, 0.0)),
        box("ExtPanelFace", (0.0, y(3.01), 0.44), (0.54, 0.04, 0.34),
            exterior, mats["cockpit_dark"], rotation=(math.radians(-4.0), 0.0, 0.0)),
        box("ExtGunsightBase", (0.0, y(3.00), 0.65), (0.090, 0.09, 0.050),
            exterior, mats["cockpit_dark"]),
        box("ExtGunsightGlass", (0.0, y(3.05), 0.72), (0.10, 0.008, 0.068),
            exterior, mats["glass"], rotation=(math.radians(32.0), 0.0, 0.0)),
        # Interior green cockpit walls, armour seat back & padded headrest
        box("ExtCockpitFloor", (0.0, y(3.55), 0.02), (0.56, 1.18, 0.04),
            exterior, mats["interior"]),
        box("ExtSidewallL", (-0.31, y(3.55), 0.28), (0.03, 1.15, 0.48),
            exterior, mats["interior"]),
        box("ExtSidewallR", (0.31, y(3.55), 0.28), (0.03, 1.15, 0.48),
            exterior, mats["interior"]),
        box("ExtRearArmour", (0.0, y(4.10), 0.36), (0.44, 0.04, 0.62),
            exterior, mats["interior"], rotation=(math.radians(8.0), 0.0, 0.0)),
        box("ExtHeadrest", (0.0, y(4.06), 0.67), (0.16, 0.07, 0.11),
            exterior, mats["leather"]),
        # P-38 control column & curved fighter yoke wheel
        cylinder_between("ExtYokeCol", (0.0, y(3.30), 0.06), (0.0, y(3.26), 0.44),
                         0.020, exterior, mats["cockpit_dark"], vertices=10),
        box("ExtYokeBar", (0.0, y(3.26), 0.44), (0.28, 0.024, 0.028),
            exterior, mats["cockpit_dark"]),
        cylinder("ExtYokeGripL", (-0.135, y(3.26), 0.48), 0.015, 0.10,
                 exterior, mats["cockpit_dark"], axis=(0, 0, 1), vertices=8),
        cylinder("ExtYokeGripR", (0.135, y(3.26), 0.48), 0.015, 0.10,
                 exterior, mats["cockpit_dark"], axis=(0, 0, 1), vertices=8),
    ]

    # Seated 1944 USAAF 8th AF Fighter Pilot (against backrest & headrest; clears +0.080 hero eye datum)
    py = y(3.90)  # -0.20 m
    parts.append(clean_tube("PilotTorso", [
        (0.0, py - 0.02, 0.14), (0.0, py - 0.01, 0.35), (0.0, py, 0.54)
    ], 0.145, exterior, mats["pilot_jacket"], resolution=1))
    parts.append(box("PilotShoulders", (0.0, py, 0.52), (0.37, 0.16, 0.12),
                     exterior, mats["pilot_jacket"]))
    parts.append(box("PilotMaeWestCollar", (0.0, py + 0.02, 0.57), (0.23, 0.17, 0.06),
                     exterior, mats["pilot_mae_west"]))
    for s in (-1.0, 1.0):
        parts.append(box(f"PilotMaeWestLobe_{s:+.0f}", (s * 0.085, py + 0.09, 0.39),
                         (0.10, 0.08, 0.23), exterior, mats["pilot_mae_west"],
                         rotation=(math.radians(-6.0), 0.0, 0.0)))
        parts.append(box(f"PilotHarness_{s:+.0f}", (s * 0.090, py + 0.12, 0.40),
                         (0.036, 0.024, 0.33), exterior, mats["harness"],
                         rotation=(math.radians(-6.0), 0.0, 0.0)))
    # Arms reaching to P-38 control yoke (right) and twin Allison throttle quadrant (left)
    parts.append(cylinder_between("PilotArmR_Up", (0.17, py + 0.02, 0.50),
                                  (0.16, py + 0.22, 0.38), 0.044, exterior,
                                  mats["pilot_jacket"], vertices=10))
    parts.append(cylinder_between("PilotArmR_Fore", (0.16, py + 0.22, 0.38),
                                  (0.13, y(3.26), 0.47), 0.038, exterior,
                                  mats["pilot_jacket"], vertices=10))
    parts.append(cylinder("PilotGloveR", (0.13, y(3.26), 0.47), 0.034, 0.065,
                          exterior, mats["leather"], axis=(0, 1, 0), vertices=10))
    parts.append(cylinder_between("PilotArmL_Up", (-0.17, py + 0.02, 0.50),
                                  (-0.22, py + 0.20, 0.39), 0.044, exterior,
                                  mats["pilot_jacket"], vertices=10))
    parts.append(cylinder_between("PilotArmL_Fore", (-0.22, py + 0.20, 0.39),
                                  (-0.26, y(3.30), 0.42), 0.038, exterior,
                                  mats["pilot_jacket"], vertices=10))
    parts.append(cylinder("PilotGloveL", (-0.26, y(3.30), 0.42), 0.034, 0.065,
                          exterior, mats["leather"], axis=(0, 1, 0), vertices=10))

    # Scarf, neck, AN-H-15 leather flight helmet, AN-6530 goggles & A-14 oxygen mask
    parts.append(cylinder("PilotScarf", (0.0, py + 0.01, 0.59), 0.078, 0.052,
                          exterior, mats["pilot_scarf"], axis=(0, 0, 1), vertices=14))
    parts.append(cylinder("PilotNeck", (0.0, py + 0.02, 0.63), 0.052, 0.062,
                          exterior, mats["pilot_skin"], axis=(0, 0, 1), vertices=12))
    head_rings = []
    for hz, rx, ry in (
        (0.620, 0.070, 0.082), (0.665, 0.092, 0.106), (0.715, 0.096, 0.112),
        (0.760, 0.084, 0.098), (0.790, 0.054, 0.064), (0.805, 0.020, 0.024),
    ):
        head_rings.append([(rx * math.cos(a), py + 0.02 + ry * math.sin(a), hz)
                           for a in (math.tau * i / 16 for i in range(16))])
    parts.append(loft("PilotHelmet", head_rings, exterior, mats["leather"],
                      cap_start=True, cap_end=True, split_angle_deg=45.0))
    for s in (-1.0, 1.0):
        parts.append(cylinder(f"PilotGoggleFrame_{s:+.0f}",
                              (s * 0.032, py + 0.122, 0.728), 0.024, 0.018,
                              exterior, mats["metal_hub"], axis=(0, 1, 0), vertices=12))
        parts.append(cylinder(f"PilotGoggleLens_{s:+.0f}",
                              (s * 0.032, py + 0.128, 0.728), 0.019, 0.014,
                              exterior, mats["cockpit_dark"], axis=(0, 1, 0), vertices=12))
    parts.append(loft("PilotOxyMask", [
        [(0.040 * math.cos(a), py + 0.120, 0.665 + 0.038 * math.sin(a))
         for a in (math.tau * i / 12 for i in range(12))],
        [(0.024 * math.cos(a), py + 0.164, 0.652 + 0.022 * math.sin(a))
         for a in (math.tau * i / 12 for i in range(12))],
    ], exterior, mats["cockpit_dark"], cap_start=True, cap_end=True, split_angle_deg=45.0))
    parts.append(clean_tube("PilotOxyHose", [
        (0.0, py + 0.160, 0.646), (0.04, py + 0.155, 0.545), (0.06, py + 0.10, 0.44)
    ], 0.011, exterior, mats["cockpit_dark"], resolution=1))

    return join_meshes("CanopyFrameLegacy", parts, exterior)


def build_cockpit(exterior, mats):
    """Fallback CockpitInterior contract node (hidden in exterior & hero views)."""
    s0, s1 = 2.25, 4.15
    bottom = FUSELAGE_BOTTOM(y(3.0)) + 0.55
    sill = FUSELAGE_TOP(y(3.0)) + 0.02
    width = 0.34

    def quad(name, a, b, c, d, mat=None):
        return mesh_object(name, [a, b, c, d], [(0, 1, 2, 3)], exterior,
                           mat or mats["cockpit"])

    tub = [
        quad("CockpitFloor",
             (width, y(s0), bottom), (-width, y(s0), bottom),
             (-width, y(s1), bottom), (width, y(s1), bottom)),
        quad("CockpitWallL",
             (-width, y(s0), bottom), (-width, y(s1), bottom),
             (-width, y(s1), sill), (-width, y(s0), sill)),
        quad("CockpitWallR",
             (width, y(s0), sill), (width, y(s1), sill),
             (width, y(s1), bottom), (width, y(s0), bottom)),
        quad("CockpitBulkhead",
             (-width, y(s1), bottom), (width, y(s1), bottom),
             (width, y(s1), sill), (-width, y(s1), sill)),
        quad("CockpitPanel",
             (-0.24, y(2.42), 0.44), (0.24, y(2.42), 0.44),
             (0.24, y(2.35), 0.58), (-0.24, y(2.35), 0.58)),
        box("CockpitCoaming", (0.0, y(2.40), 0.42), (0.50, 0.08, 0.05),
            exterior, mats["cockpit"]),
        quad("CockpitSeatBack",
             (-0.22, y(3.90), bottom), (0.22, y(3.90), bottom),
             (0.22, y(3.90), bottom + 0.48), (-0.22, y(3.90), bottom + 0.48)),
        quad("CockpitSeatPan",
             (-0.22, y(3.55), bottom + 0.02), (0.22, y(3.55), bottom + 0.02),
             (0.22, y(3.90), bottom + 0.05), (-0.22, y(3.90), bottom + 0.05)),
    ]
    cockpit = bpy.data.objects.new("CockpitInterior", None)
    exterior.objects.link(cockpit)
    cockpit.location = (0.0, 0.0, 0.0)
    for obj in tub:
        _parent(obj, cockpit)


# ---------------------------------------------------------------------------
# Twin Booms, J-25 Chin Intakes, GE B-33 Turbosuperchargers, Radiator Scoops,
# Allison Exhausts & Counter-Rotating Curtiss Electric Propellers
# ---------------------------------------------------------------------------
def boom_ring(x: float, s: float, rx: float, rz: float, zc: float, count=32):
    return [(x + rx * math.cos(math.tau * i / count), y(s),
             zc + rz * math.sin(math.tau * i / count)) for i in range(count)]


def _boom_chin_intake(x: float, sign: int, side: str, exterior, mats):
    """P-38J-25 sculpted rounded Allison chin intercooler / oil-cooler scoop & recessed throat."""
    # Fits cleanly under the forward engine cowling (s=1.68..3.32) staying strictly
    # inside the drawing's side_bottom envelope, tucked directly beneath the raised
    # spinner backplate (z_bot = -0.255 at s=1.67) for the iconic P-38J "beard" chin.
    chin_outer = [
        # (s, half_w, z_top, z_bot)
        (1.68, 0.215, -0.18, -0.70),
        (1.76, 0.258, -0.16, -0.78),
        (1.92, 0.288, -0.16, -0.84),
        (2.22, 0.302, -0.18, -0.86),
        (2.60, 0.288, -0.22, -0.82),
        (2.98, 0.245, -0.28, -0.72),
        (3.32, 0.140, -0.34, -0.58),
    ]

    def _chin_ring(s_val: float, hw: float, zt: float, zb: float) -> list[tuple[float, float, float]]:
        zb = max(zb, side_bottom(s_val) + 0.015)
        zc = 0.5 * (zt + zb)
        rz = max(0.05, 0.5 * (zt - zb))
        pts = []
        for i in range(22):
            a = math.tau * i / 22
            ca, sa = math.cos(a), math.sin(a)
            # Smooth rounded D-contour (rounder top/corners than blocky p=2/2.6)
            p = 2.0 / (2.15 if sa >= 0.0 else 2.30)
            pts.append((x + hw * math.copysign(abs(ca) ** p, ca),
                        y(s_val),
                        zc + rz * math.copysign(abs(sa) ** p, sa)))
        return pts

    # Rolled front lip: inner recessed duct -> lip rim -> outer sculpted fairing
    lip_zt, lip_zb = -0.22, max(-0.72, side_bottom(1.70) + 0.025)
    rings = [
        _chin_ring(1.90, 0.175, lip_zt - 0.03, lip_zb + 0.045),
        _chin_ring(1.74, 0.185, lip_zt - 0.02, lip_zb + 0.035),
        _chin_ring(1.675, 0.198, lip_zt - 0.005, lip_zb + 0.018),
    ] + [_chin_ring(s, hw, zt, zb) for s, hw, zt, zb in chin_outer]
    scoop = loft(f"ChinScoop{side}", rings, exterior, mats["skin"],
                 cap_start=True, cap_end=True, split_angle_deg=40.0)
    ensure_outward_normals(scoop)
    set_part_tag(scoop, 2)

    # Recessed dark radiator core, horizontal intercooler/oil-cooler splitter & vanes
    # strictly INSIDE the rolled aluminum lip (s >= 1.75)
    zb0 = max(-0.74, side_bottom(1.78) + 0.04)
    zt0 = -0.26
    zc0 = 0.5 * (zt0 + zb0)
    h0 = max(0.18, zt0 - zb0)
    box(f"ChinThroat{side}", (x, y(1.86), zc0), (0.34, 0.04, h0 * 0.84),
        exterior, mats["exhaust_bore"])
    box(f"ChinMatrix{side}", (x, y(1.82), zc0), (0.34, 0.03, h0 * 0.80),
        exterior, mats["radiator_core"])
    # Horizontal splitter vane dividing upper intercooler from lower oil cooler
    box(f"ChinSplitter{side}", (x, y(1.78), zc0 + 0.01), (0.36, 0.14, 0.016),
        exterior, mats["metal_strut"])
    for vi in (-0.10, 0.0, 0.10):
        box(f"ChinVane{side}_{vi:+.2f}", (x + vi, y(1.80), zc0), (0.010, 0.08, h0 * 0.76),
            exterior, mats["metal_strut"])
    # Hinged lower outlet cooling shutter flap at the aft lip of the chin bath
    zb_aft = max(-0.74, side_bottom(2.98) + 0.02)
    box(f"ChinShutter{side}", (x, y(3.04), zb_aft - 0.01), (0.34, 0.24, 0.016),
        exterior, mats["metal_strut"], rotation=(math.radians(-14.0), 0.0, 0.0))


def _boom_turbosupercharger(x: float, sign: int, side: str, exterior, mats):
    """Iconic boom-top General Electric Type B-33 turbosupercharger housing & wastegate."""
    # Positioned on boom upper deck aft of wing TE: s = 6.00..7.15 (Y = -2.30..-3.45)
    s_ctr = 6.58
    yc = y(s_ctr)
    z_deck = min(side_top(s_ctr), FIN_BASE_Z) - 0.015

    # Streamlined stainless heat-shield collar fairing blended onto boom spine
    shroud_rings = []
    for s_st, rx, rz in (
        (5.85, 0.12, 0.03), (6.05, 0.26, 0.07), (6.35, 0.30, 0.095),
        (6.60, 0.31, 0.10), (6.88, 0.28, 0.085), (7.18, 0.20, 0.055), (7.42, 0.08, 0.02),
    ):
        zd = min(side_top(s_st), FIN_BASE_Z) - 0.035
        ring_pts = []
        for i in range(16):
            a = math.pi * i / 15.0  # upper dome arch
            ring_pts.append((x + rx * math.cos(a), y(s_st), zd + rz * math.sin(a)))
        ring_pts.append((x - rx * 0.92, y(s_st), zd - 0.04))
        ring_pts.append((x + rx * 0.92, y(s_st), zd - 0.04))
        shroud_rings.append(ring_pts)
    shroud = loft(f"TurboShroud{side}", shroud_rings, exterior, mats["skin"],
                  cap_start=True, cap_end=True, split_angle_deg=38.0)
    set_part_tag(shroud, 7)

    # Dark recessed turbo well cavity
    cylinder(f"TurboWell{side}", (x, yc, z_deck + 0.025), 0.23, 0.055,
             exterior, mats["exhaust_bore"], axis=(0, 0, 1), vertices=24)

    # Cast heat-discolored volute / snail scroll ring around turbine wheel
    scroll_pts = []
    for i in range(21):
        ang = math.tau * i / 20.0
        r = 0.175 + 0.020 * (i / 20.0)
        scroll_pts.append((x + r * math.cos(ang), yc + r * math.sin(ang), z_deck + 0.045))
    clean_tube(f"TurboVolute{side}", scroll_pts, 0.044, exterior, mats["hot_steel"], resolution=1)

    # Exposed GE turbine impeller wheel + radial blades + central rotor cap
    cylinder(f"TurboWheelHub{side}", (x, yc, z_deck + 0.052), 0.085, 0.042,
             exterior, mats["hot_steel"], axis=(0, 0, 1), vertices=18)
    cylinder(f"TurboRotorNut{side}", (x, yc, z_deck + 0.075), 0.032, 0.024,
             exterior, mats["exhaust"], axis=(0, 0, 1), vertices=10)
    for bi in range(14):
        ang = math.tau * bi / 14.0
        bx = x + 0.115 * math.cos(ang)
        by = yc + 0.115 * math.sin(ang)
        box(f"TurboBlade{side}_{bi}", (bx, by, z_deck + 0.058),
            (0.068, 0.010, 0.022), exterior, mats["hot_steel"],
            rotation=(0.0, math.radians(18.0), ang))

    # Dual swept exhaust feed pipes entering from the forward wing/boom junction
    for sx in (-1.0, 1.0):
        clean_tube(f"TurboFeed{side}_{sx:+.0f}", [
            (x + sx * 0.22, y(5.72), z_deck - 0.04),
            (x + sx * 0.20, y(6.08), z_deck + 0.02),
            (x + sx * 0.18, y(6.42), z_deck + 0.04),
        ], 0.038, exterior, mats["hot_steel"], resolution=1)

    # Rear wastegate shroud & blackened dump nozzle
    cylinder_between(f"TurboWastegate{side}",
                     (x + sign * 0.09, yc - 0.15, z_deck + 0.04),
                     (x + sign * 0.14, yc - 0.34, z_deck + 0.065),
                     0.042, exterior, mats["exhaust"], vertices=12)
    cylinder_between(f"TurboWastegateBore{side}",
                     (x + sign * 0.135, yc - 0.32, z_deck + 0.062),
                     (x + sign * 0.144, yc - 0.352, z_deck + 0.068),
                     0.030, exterior, mats["exhaust_bore"], vertices=10)


def _boom_radiator_scoops(x: float, sign: int, side: str, exterior, mats):
    """Twin boom-side coolant radiator / intercooler scoops (inboard & outboard per boom)."""
    # Positioned right on the boom's drawn radiator bulge (s = 6.30..7.85, Y = -2.60..-4.15)
    # Kept flush within the boom's drawn outer half-width so top IoU is preserved!
    for s_side, lbl in ((-1.0, "In"), (1.0, "Out")):
        sx = sign * s_side  # +sign is outboard, -sign is inboard
        # Outboard boom already bulges to 0.56 m; keep scoop flush with the bulge
        base_x = x + sx * (0.43 if s_side > 0 else 0.38)
        scoop_rings = []
        for s_st, dx_out, hz in (
            (6.28, 0.09, 0.17),
            (6.42, 0.14, 0.22),
            (6.75, 0.15, 0.24),
            (7.18, 0.14, 0.23),
            (7.55, 0.10, 0.19),
            (7.85, 0.04, 0.13),
        ):
            zc = 0.5 * (min(side_top(s_st), FIN_BASE_Z) + side_bottom(s_st)) - 0.02
            ring_pts = []
            for i in range(14):
                a = -0.5 * math.pi + math.pi * i / 13.0
                ox = base_x + sx * dx_out * (max(0.0, math.cos(a)) ** 0.75)
                oz = zc + hz * math.sin(a)
                ring_pts.append((ox, y(s_st), oz))
            ring_pts.append((base_x - sx * 0.06, y(s_st), zc + hz * 0.90))
            ring_pts.append((base_x - sx * 0.06, y(s_st), zc - hz * 0.90))
            scoop_rings.append(ring_pts)
        scoop = loft(f"BoomRadScoop{side}{lbl}", scoop_rings, exterior, mats["skin"],
                     cap_start=True, cap_end=True, split_angle_deg=38.0)
        set_part_tag(scoop, 2)

        # Recessed dark radiator mouth, radiator core matrix & splitter plate at front lip
        s_front = 6.32
        zc_f = 0.5 * (min(side_top(s_front), FIN_BASE_Z) + side_bottom(s_front)) - 0.02
        mx = base_x + sx * 0.065
        box(f"BoomRadThroat{side}{lbl}", (mx, y(s_front), zc_f),
            (0.11, 0.07, 0.34), exterior, mats["exhaust_bore"])
        box(f"BoomRadCore{side}{lbl}", (mx, y(s_front + 0.06), zc_f),
            (0.10, 0.04, 0.32), exterior, mats["radiator_core"])
        box(f"BoomRadSplitter{side}{lbl}", (base_x + sx * 0.015, y(s_front - 0.04), zc_f),
            (0.012, 0.18, 0.36), exterior, mats["metal_strut"])
        # Aft articulated radiator exit shutter flap
        s_aft = 7.72
        zc_a = 0.5 * (min(side_top(s_aft), FIN_BASE_Z) + side_bottom(s_aft)) - 0.02
        flap = box(f"BoomRadFlap{side}{lbl}", (base_x + sx * 0.09, y(s_aft), zc_a),
                   (0.016, 0.24, 0.28), exterior, mats["skin"],
                   rotation=(0.0, 0.0, -sx * math.radians(14.0)))
        set_part_tag(flap, 2)


def build_booms(exterior, mats):
    for sign, side in ((-1, "L"), (1, "R")):
        x = sign * BOOM_X
        # Forward Allison V-1710 engine cowling aligned to AN 01-75FF-2 Thrust Line
        # (PROP_THRUST_Z = -0.041 m) right behind spinner backplate (s = 1.66), smoothly
        # blending into existing main-boom station at s = 4.20 (well ahead of gear bay).
        profile = [
            (1.66, 0.21, 0.21, PROP_THRUST_Z, 2.43),
            (1.78, 0.34, 0.29, -0.04, 2.43),
            (2.00, 0.46, 0.36, -0.06, 2.43),
            (2.35, 0.52, 0.43, -0.10, 2.42),
            (2.80, 0.55, 0.47, -0.14, 2.43),
            (3.30, 0.57, 0.49, -0.17, 2.40),
            (4.20, 0.55, 0.47, -0.20, 2.42),
        ]
        aft = [
            (4.6, 0.52, 2.42), (5.0, 0.50, 2.42), (5.5, 0.47, 2.40),
            (6.0, 0.47, 2.40), (6.5, 0.50, 2.41), (7.0, 0.56, 2.48),
            (7.5, 0.58, 2.50), (8.0, 0.46, 2.37), (8.5, 0.42, 2.33),
            (9.0, 0.40, 2.31), (9.5, 0.39, 2.30), (10.0, 0.38, 2.29),
            (10.5, 0.30, 2.29), (11.0, 0.16, 2.30), (11.3, 0.06, 2.30),
        ]
        for s, rx, xc in aft:
            top = min(side_top(s), FIN_BASE_Z)
            bot = side_bottom(s)
            # Keep aft boom-to-ventral-fin transition crisp on AN 01-75FF-2 (avoid early droop at s=10.5)
            if 10.35 <= s <= 10.65:
                bot = max(bot, -0.165)
            profile.append((s, rx, 0.5 * (top - bot), 0.5 * (top + bot), xc))
        rings = [boom_ring(sign * xc, s, rx, rz, zc, count=24)
                 for s, rx, rz, zc, xc in profile]
        boom_obj = loft("Boom" + side, rings, exterior, mats["skin"], cap_start=True,
                        cap_end=True, split_angle_deg=36.0)
        set_part_tag(boom_obj, 2)

        # Deep Allison chin radiator / oil-cooler scoop + splitter + shutter
        _boom_chin_intake(x, sign, side, exterior, mats)
        # Boom-top GE B-33 turbosupercharger + impeller + wastegate
        _boom_turbosupercharger(x, sign, side, exterior, mats)
        # Boom-side twin coolant radiator scoops (inboard + outboard)
        _boom_radiator_scoops(x, sign, side, exterior, mats)

        # Allison V-1710 exhaust collector shrouds & 6 stubs on both sides of cowling
        for bank_sign in (-1.0, 1.0):
            # Streamlined exhaust manifold collector tube leading aft toward turbo
            bx_out = x + bank_sign * 0.525
            clean_tube(f"ExhaustCollector{side}_{bank_sign:+.0f}", [
                (x + bank_sign * 0.48, y(2.12), -0.01),
                (bx_out, y(2.45), -0.02),
                (bx_out, y(2.95), -0.03),
                (x + bank_sign * 0.44, y(3.32), -0.02),
            ], 0.036, exterior, mats["hot_steel"], resolution=1)
            for k in range(6):
                s = 2.18 + 0.18 * k
                p0 = (x + bank_sign * 0.45, y(s), 0.01)
                p1 = (x + bank_sign * 0.545, y(s + 0.04), -0.04)
                cylinder_between(f"Exhaust{side}_{bank_sign:+.0f}_{k}", p0, p1,
                                 0.028, exterior, mats["exhaust"], vertices=10)
                cylinder_between(f"ExhaustBore{side}_{bank_sign:+.0f}_{k}",
                                 (p1[0] - bank_sign * 0.01, p1[1] - 0.01, p1[2] + 0.005),
                                 (p1[0] + bank_sign * 0.004, p1[1] + 0.004, p1[2] - 0.002),
                                 0.019, exterior, mats["exhaust_bore"], vertices=8)

        # Sleek streamlined carburetor air intake scoop flush on upper engine cowling
        carb_rings = []
        for cs, crx, crz in (
            (2.05, 0.055, 0.022), (2.17, 0.068, 0.032), (2.37, 0.064, 0.030),
            (2.60, 0.044, 0.020), (2.78, 0.014, 0.008),
        ):
            cz0 = 0.312
            carb_rings.append([
                (x + crx * math.cos(math.pi * j / 9.0), y(cs), cz0 + crz * math.sin(math.pi * j / 9.0))
                for j in range(10)
            ] + [(x - crx * 0.9, y(cs), cz0 - 0.015), (x + crx * 0.9, y(cs), cz0 - 0.015)])
        carb_scoop = loft(f"CarbScoop{side}", carb_rings, exterior, mats["skin"],
                          cap_start=True, cap_end=True, split_angle_deg=40.0)
        set_part_tag(carb_scoop, 2)
        box(f"CarbMouth{side}", (x, y(2.055), 0.323), (0.088, 0.030, 0.026),
            exterior, mats["exhaust_bore"])

        build_engine_prop(x, sign, side, exterior, mats)


def build_engine_prop(x, sign, side, exterior, mats):
    """Parabolic Alclad spinner, 3 airfoil Curtiss Electric blades with yellow tips,
    and the PropellerL/R contract empty.
    """
    hub = bpy.data.objects.new("Propeller" + side, None)
    exterior.objects.link(hub)
    hub.location = (x, y(PROP_PLANE_S), PROP_THRUST_Z)

    # Smooth parabolic spinner cone on AN 01-75FF-2 Thrust Line (z = -0.041 m, s = 1.07..1.67)
    rings = []
    for s, r in (
        (1.07, 0.012), (1.13, 0.052), (1.21, 0.100), (1.31, 0.146),
        (1.43, 0.184), (1.55, 0.208), (1.67, 0.215),
    ):
        rings.append([(x + r * math.cos(math.tau * i / 32), y(s),
                       PROP_THRUST_Z + r * math.sin(math.tau * i / 32)) for i in range(32)])
    spinner = loft("Spinner" + side, rings, exterior, mats["skin"],
                   cap_start=True, cap_end=True, split_angle_deg=44.0)
    set_part_tag(spinner, 3)
    _parent(spinner, hub)

    # Dark backplate collar behind spinner
    backplate = cylinder(f"SpinnerBackplate{side}", (x, y(1.685), PROP_THRUST_Z),
                         0.212, 0.030, exterior, mats["dark"], axis=(0, 1, 0), vertices=28)
    _parent(backplate, hub)

    # 3 counter-rotating twisted airfoil Curtiss Electric blades at Sta 61.875 in (y = +2.128 m)
    yy = y(PROP_PLANE_S)
    for k in range(3):
        theta = math.radians(90.0 + 120.0 * k) * (1 if sign < 0 else -1)
        rx, rz = math.cos(theta), math.sin(theta)
        tx, tz = -rz, rx
        # Mirror blade chord twist cleanly for counter-rotating L vs R
        twist_sign = 1.0 if sign < 0 else -1.0
        rings = []
        # 10 spanwise stations from Curtiss Electric root cuff to rounded blade tip
        stations = (
            (0.18, 0.125, 0.62, 0.072),
            (0.28, 0.165, 0.56, 0.062),
            (0.45, 0.205, 0.50, 0.050),
            (0.75, 0.232, 0.43, 0.042),
            (1.05, 0.228, 0.37, 0.036),
            (1.32, 0.204, 0.32, 0.030),
            (1.54, 0.168, 0.28, 0.024),
            (1.66, 0.130, 0.25, 0.019),
            (1.72, 0.082, 0.23, 0.015),
            (1.755, 0.024, 0.22, 0.010),
        )
        # 10-point streamlined airfoil loop around each blade cross-section
        blade_sec = (
            (-0.50, 0.00), (-0.36, 0.38), (-0.12, 0.50), (0.18, 0.42), (0.42, 0.18),
            (0.50, 0.00), (0.42, -0.14), (0.15, -0.34), (-0.15, -0.40), (-0.38, -0.32),
        )
        for r, chord, pitch, thick in stations:
            cx = x + rx * r
            cz = PROP_THRUST_Z + rz * r
            p_ang = pitch * twist_sign
            cdir = (tx * math.cos(p_ang), math.sin(p_ang), tz * math.cos(p_ang))
            hdir = (-tx * math.sin(p_ang), math.cos(p_ang), -tz * math.sin(p_ang))
            ring_ = []
            for sc, sh in blade_sec:
                ring_.append((cx + cdir[0] * chord * sc + hdir[0] * thick * sh,
                              yy + cdir[1] * chord * sc + hdir[1] * thick * sh,
                              cz + cdir[2] * chord * sc + hdir[2] * thick * sh))
            rings.append(ring_)
        blade = loft(f"PropBlades{side}{k}", rings, exterior, mats["prop_blade"],
                     cap_start=True, cap_end=True, split_angle_deg=48.0)
        # Assign crisp 4-inch USAAF yellow tip stripes on outer r > 1.60 m
        blade.data.materials.append(mats["yellow_tip"])
        for poly in blade.data.polygons:
            pc = poly.center
            if math.hypot(pc.x - x, pc.z - PROP_THRUST_Z) > 1.60:
                poly.material_index = 1
        _parent(blade, hub)

        # Machined root collar cuff on spinner
        cuff = cylinder_between(
            f"PropBladesCuff{side}{k}",
            (x + rx * 0.16, yy, PROP_THRUST_Z + rz * 0.16),
            (x + rx * 0.26, yy, PROP_THRUST_Z + rz * 0.26),
            0.052, exterior, mats["metal_hub"], vertices=12,
        )
        _parent(cuff, hub)


# ---------------------------------------------------------------------------
# Articulated Tricycle Landing Gear (Exact GROUND_Z = -2.30 preserved!)
# ---------------------------------------------------------------------------
def boom_bottom_z(s: float) -> float:
    return -0.62


def _carve_belly_bay(
    target_obj: bpy.types.Object,
    x_min: float,
    x_max: float,
    y_min: float,
    y_max: float,
    z_cut_max: float,
) -> None:
    """Cleanly bisect and remove belly skin faces over a recessed wheel-bay opening."""
    bm = bmesh.new()
    bm.from_mesh(target_obj.data)
    mw = target_obj.matrix_world
    mwi = mw.inverted()
    bm.transform(mw)
    for plane_co, plane_no in (
        ((x_min, 0.0, 0.0), (1.0, 0.0, 0.0)),
        ((x_max, 0.0, 0.0), (1.0, 0.0, 0.0)),
        ((0.0, y_min, 0.0), (0.0, 1.0, 0.0)),
        ((0.0, y_max, 0.0), (0.0, 1.0, 0.0)),
    ):
        bmesh.ops.bisect_plane(
            bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
            plane_co=plane_co, plane_no=plane_no,
        )
    drop = [
        f for f in bm.faces
        if (x_min - 1e-4 <= f.calc_center_median().x <= x_max + 1e-4
            and y_min - 1e-4 <= f.calc_center_median().y <= y_max + 1e-4
            and f.calc_center_median().z <= z_cut_max)
    ]
    if drop:
        bmesh.ops.delete(bm, geom=drop, context="FACES")
    bm.transform(mwi)
    bm.to_mesh(target_obj.data)
    bm.free()
    target_obj.data.update()


def _build_recessed_wheel_bay(
    prefix: str,
    xc: float,
    y_rear: float,
    y_front: float,
    half_w: float,
    z_lip: float,
    z_roof: float,
    exterior,
    mats,
    rim_tag: int,
) -> None:
    """Build a fixed recessed wheel bay + structural ribs + lip collar (NOT parented to Gear*)."""
    yc = 0.5 * (y_rear + y_front)
    length = y_front - y_rear
    height = max(0.14, z_roof - z_lip)
    z_mid = 0.5 * (z_lip + z_roof)
    wall_t = 0.018

    # Recessed 5-sided bay liner (open bottom) -> stays in static ExteriorHardware
    bay_parts = [
        # Roof
        box(f"{prefix}BayRoof", (xc, yc, z_roof), (half_w * 2.0 + wall_t, length + wall_t, wall_t),
            exterior, mats["wheel_well"]),
        # Port & starboard side bulkheads
        box(f"{prefix}BayWallL", (xc - half_w, yc, z_mid), (wall_t, length + wall_t, height),
            exterior, mats["wheel_well"]),
        box(f"{prefix}BayWallR", (xc + half_w, yc, z_mid), (wall_t, length + wall_t, height),
            exterior, mats["wheel_well"]),
        # Front & rear bulkheads
        box(f"{prefix}BayWallF", (xc, y_front, z_mid), (half_w * 2.0 + wall_t, wall_t, height),
            exterior, mats["wheel_well"]),
        box(f"{prefix}BayWallA", (xc, y_rear, z_mid), (half_w * 2.0 + wall_t, wall_t, height),
            exterior, mats["wheel_well"]),
    ]
    # Transverse structural former ribs along roof and sidewalls
    for k in range(3):
        ry = y_rear + length * (0.25 + 0.25 * k)
        bay_parts.append(box(f"{prefix}RibRoof{k}", (xc, ry, z_roof - 0.022),
                             (half_w * 1.92, 0.022, 0.032), exterior, mats["metal_strut"]))
        for sx in (-1.0, 1.0):
            bay_parts.append(box(f"{prefix}RibSide{k}_{sx:+.0f}",
                                 (xc + sx * (half_w - 0.018), ry, z_mid + 0.02),
                                 (0.020, 0.022, height * 0.78), exterior, mats["metal_strut"]))
    # Longitudinal hydraulic manifold pipe along upper bay wall
    bay_parts.append(cylinder_between(
        f"{prefix}HydPipe",
        (xc - half_w * 0.72, y_rear + 0.08, z_roof - 0.045),
        (xc - half_w * 0.72, y_front - 0.08, z_roof - 0.045),
        0.012, exterior, mats["dark"], vertices=8,
    ))
    join_meshes(f"{prefix}WheelBay", bay_parts, exterior)

    # Flush aluminum bay lip framing (tagged as airframe skin -> ExteriorSkin)
    flange_w = 0.024
    flange_h = 0.018
    rim_parts = [
        box(f"{prefix}RimL", (xc - half_w - 0.004, yc, z_lip + 0.008),
            (flange_w, length + 0.04, flange_h), exterior, mats["skin"]),
        box(f"{prefix}RimR", (xc + half_w + 0.004, yc, z_lip + 0.008),
            (flange_w, length + 0.04, flange_h), exterior, mats["skin"]),
        box(f"{prefix}RimF", (xc, y_front + 0.004, z_lip + 0.008),
            (half_w * 2.0 + 0.04, flange_w, flange_h), exterior, mats["skin"]),
        box(f"{prefix}RimA", (xc, y_rear - 0.004, z_lip + 0.008),
            (half_w * 2.0 + 0.04, flange_w, flange_h), exterior, mats["skin"]),
    ]
    rim = join_meshes(f"{prefix}WheelBayRim", rim_parts, exterior)
    set_part_tag(rim, rim_tag)


def _build_curved_clamshell_door(
    name: str,
    hinge_x: float,
    y_rear: float,
    y_front: float,
    hinge_z: float,
    d_side: float,
    drop_h: float,
    curve_bow: float,
    cant_rad: float,
    exterior,
    mats,
) -> list[bpy.types.Object]:
    """Loft a sleek curved clamshell landing-gear door with stiffener ribs & hinge arms."""
    # d_side: -1 = port door (curves outward to -X), +1 = starboard door (curves outward to +X)
    thickness = 0.014
    n_y = 4
    n_v = 5
    outer_rings = []
    inner_rings = []

    for iy in range(n_y):
        ty = iy / (n_y - 1)
        yy = y_rear + (y_front - y_rear) * ty
        # Subtle aerodynamic taper near leading & trailing edges
        taper = 0.88 + 0.12 * math.sin(math.pi * ty) ** 0.35
        h_local = drop_h * taper
        bow_local = curve_bow * taper

        # Cross-section closed ring: outer face top->bottom, inner face bottom->top
        out_pts = []
        in_pts = []
        for iv in range(n_v):
            tv = iv / (n_v - 1)  # 0 at hinge, 1 at bottom edge
            # Curved shell arcing gently outward along d_side, then tucking slightly inward at bottom
            local_out = d_side * (math.sin(tv * math.pi) * bow_local + tv * h_local * math.sin(cant_rad))
            local_down = -tv * h_local * math.cos(cant_rad)
            px = hinge_x + local_out
            pz = hinge_z + local_down
            # Normal along +d_side (outward)
            nx = d_side * math.cos(cant_rad)
            nz = math.sin(cant_rad)
            out_pts.append((px + nx * 0.5 * thickness, yy, pz + nz * 0.5 * thickness))
            in_pts.append((px - nx * 0.5 * thickness, yy, pz - nz * 0.5 * thickness))

        ring_pts = out_pts + list(reversed(in_pts))
        outer_rings.append(ring_pts if d_side < 0 else list(reversed(ring_pts)))

        # Slightly recessed inner zinc-chromate panel (inset from edges by 2.5 cm)
        if 0 < iy < n_y - 1:
            p_in = []
            for iv in range(1, n_v - 1):
                tv = iv / (n_v - 1)
                local_out = d_side * (math.sin(tv * math.pi) * bow_local + tv * h_local * math.sin(cant_rad))
                local_down = -tv * h_local * math.cos(cant_rad)
                nx = d_side * math.cos(cant_rad)
                nz = math.sin(cant_rad)
                p_in.append((hinge_x + local_out - nx * (0.5 * thickness + 0.002),
                             yy,
                             hinge_z + local_down - nz * (0.5 * thickness + 0.002)))
            p_back = [(p[0] + d_side * 0.004, p[1], p[2]) for p in p_in]
            in_ring = p_in + list(reversed(p_back))
            inner_rings.append(in_ring if d_side < 0 else list(reversed(in_ring)))

    door_outer = loft(name, outer_rings, exterior, mats["skin"],
                      cap_start=True, cap_end=True, split_angle_deg=36.0)
    ensure_outward_normals(door_outer)
    set_part_tag(door_outer, 6)

    door_inner = loft(name + "In", inner_rings, exterior, mats["wheel_well"],
                      cap_start=True, cap_end=True, split_angle_deg=45.0)
    ensure_outward_normals(door_inner)

    # Twin door hinge brackets & diagonal actuator links tying door cleanly into bay rim
    parts = [door_outer, door_inner]
    for hi, ty in enumerate((0.18, 0.82)):
        yy = y_rear + (y_front - y_rear) * ty
        parts.append(cylinder_between(
            f"{name}Hinge{hi}",
            (hinge_x - d_side * 0.025, yy, hinge_z + 0.03),
            (hinge_x + d_side * 0.015, yy, hinge_z - 0.02),
            0.011, exterior, mats["metal_strut"], vertices=8,
        ))
        # Diagonal door-retract strut from mid-door inner face up into bay roof
        mid_x = hinge_x + d_side * (0.5 * drop_h * math.sin(cant_rad) + 0.65 * curve_bow - 0.014)
        mid_z = hinge_z - 0.50 * drop_h * math.cos(cant_rad)
        parts.append(cylinder_between(
            f"{name}Actuator{hi}",
            (mid_x, yy, mid_z),
            (hinge_x - d_side * 0.09, yy, hinge_z + 0.10),
            0.009, exterior, mats["metal_strut"], vertices=8,
        ))
    return parts


def build_gear(exterior, mats):
    # Main tricycle gear (port & starboard booms)
    for sign, side in ((-1, "L"), (1, "R")):
        x = sign * BOOM_X
        ym = y(MAIN_S)
        axle_z = GROUND_Z + MAIN_WHEEL_RADIUS  # -1.843 m -> bottom exactly -2.300 m
        top_z = boom_bottom_z(MAIN_S) + 0.08
        top = (x, ym, top_z)
        mid_z = top_z - 0.68  # oleo cylinder bottom / chrome piston collar

        # Carve recessed main wheel bay in BoomL/R and build fixed static bay liner/rim
        bay_hw = 0.255
        bay_y_front = ym + 0.18
        bay_y_rear = ym - 0.82
        bay_lip_z = -0.585
        bay_roof_z = -0.16
        boom_obj = bpy.data.objects.get("Boom" + side)
        if boom_obj is not None:
            _carve_belly_bay(boom_obj, x - bay_hw, x + bay_hw, bay_y_rear, bay_y_front, -0.36)
        _build_recessed_wheel_bay(
            f"Main{side}", x, bay_y_rear, bay_y_front, bay_hw,
            bay_lip_z, bay_roof_z, exterior, mats, rim_tag=2,
        )

        node = bpy.data.objects.new("GearMain" + side, None)
        exterior.objects.link(node)
        node.location = top

        parts = [
            # Heavy upper oleo cylinder housing (anchored up inside recessed bay)
            cylinder_between("GearLeg" + side, (x, ym, bay_roof_z - 0.02), (x, ym, mid_z),
                             0.072, exterior, mats["metal_strut"], vertices=16),
            # Upper mounting trunnion & seal gland collar
            cylinder(f"GearCollar{side}", (x, ym, mid_z), 0.086, 0.075,
                     exterior, mats["dark"], axis=(0, 0, 1), vertices=16),
            # Gleaming lower chrome oleo piston down to axle knuckle
            cylinder_between(f"GearOleoPiston{side}", (x, ym, mid_z + 0.03),
                             (x, ym, axle_z), 0.052, exterior, mats["chrome"], vertices=16),
            # Offset fork & horizontal wheel axle
            cylinder_between("GearAxle" + side, (x - 0.21, ym, axle_z),
                             (x + 0.21, ym, axle_z), 0.048, exterior,
                             mats["metal_strut"], vertices=14),
            # Articulated torque scissor links (rear of oleo)
            cylinder_between(f"GearScissorUp{side}", (x, ym - 0.065, mid_z + 0.04),
                             (x, ym - 0.24, 0.5 * (mid_z + axle_z) + 0.05),
                             0.020, exterior, mats["metal_strut"], vertices=10),
            cylinder_between(f"GearScissorLo{side}", (x, ym - 0.24, 0.5 * (mid_z + axle_z) + 0.05),
                             (x, ym - 0.055, axle_z + 0.14),
                             0.020, exterior, mats["metal_strut"], vertices=10),
            cylinder(f"GearScissorPin{side}", (x, ym - 0.24, 0.5 * (mid_z + axle_z) + 0.05),
                     0.026, 0.055, exterior, mats["chrome"], axis=(1, 0, 0), vertices=10),
            # Diagonal aft folding drag strut + hydraulic retraction jack (tucked into bay)
            cylinder_between(f"GearDragStrut{side}", (x, ym - 0.04, mid_z + 0.18),
                             (x, ym - 0.72, bay_roof_z - 0.04), 0.032, exterior,
                             mats["metal_strut"], vertices=10),
            cylinder_between(f"GearRetractJack{side}", (x + sign * 0.09, ym - 0.02, mid_z + 0.28),
                             (x + sign * 0.14, ym - 0.50, bay_roof_z - 0.04), 0.024, exterior,
                             mats["chrome"], vertices=8),
            # Flexible black hydraulic brake hose clipped down the strut
            clean_tube(f"GearBrakeLine{side}", [
                (x - sign * 0.08, ym - 0.04, top_z + 0.10),
                (x - sign * 0.095, ym - 0.07, mid_z),
                (x - sign * 0.11, ym - 0.13, 0.5 * (mid_z + axle_z)),
                (x - sign * 0.13, ym - 0.03, axle_z + 0.04),
            ], 0.011, exterior, mats["dark"], resolution=1),
            # Contoured 36-inch tyre + multi-bolt cast aluminum wheel hub
            build_contoured_wheel("GearWheel" + side, (x, ym, axle_z),
                                  MAIN_WHEEL_RADIUS, MAIN_WHEEL_WIDTH,
                                  exterior, mats, rim_ratio=0.44, n_seg=32, bolt_count=8),
        ]

        # Curved clamshell twin main gear doors hinged cleanly at the bay rim
        for d_side, dlbl in ((-1.0, "In"), (1.0, "Out")):
            parts.extend(_build_curved_clamshell_door(
                f"GearMainDoor{side}{dlbl}",
                hinge_x=x + d_side * (bay_hw + 0.005),
                y_rear=bay_y_rear + 0.015,
                y_front=bay_y_front - 0.015,
                hinge_z=bay_lip_z + 0.015,
                d_side=d_side,
                drop_h=0.33,
                curve_bow=0.055,
                cant_rad=math.radians(8.0),
                exterior=exterior,
                mats=mats,
            ))

        for part in parts:
            _parent(part, node)

    # Nose gear (contract empty MUST stay named `GearTail` for AircraftVisual.cs!)
    yn = y(NOSE_S)
    axle_z = GROUND_Z + NOSE_WHEEL_RADIUS  # -1.957 m -> bottom exactly -2.300 m
    top_z = FUSELAGE_BOTTOM(yn) + 0.02
    top = (0.0, yn, top_z)
    mid_z = top_z - 0.56

    # Carve recessed nose wheel bay in central nacelle belly (s=1.78..2.66, well ahead of cockpit)
    nbay_hw = 0.205
    nbay_y_front = yn + 0.16
    nbay_y_rear = yn - 0.72
    nbay_lip_z = FUSELAGE_BOTTOM(yn - 0.25) + 0.035
    nbay_roof_z = nbay_lip_z + 0.34
    fuse_obj = bpy.data.objects.get("Fuselage")
    if fuse_obj is not None:
        _carve_belly_bay(fuse_obj, -nbay_hw, nbay_hw, nbay_y_rear, nbay_y_front, nbay_lip_z + 0.14)
    _build_recessed_wheel_bay(
        "Nose", 0.0, nbay_y_rear, nbay_y_front, nbay_hw,
        nbay_lip_z, nbay_roof_z, exterior, mats, rim_tag=0,
    )

    nose = bpy.data.objects.new("GearTail", None)
    exterior.objects.link(nose)
    nose.location = top

    parts = [
        # Upper nose oleo housing anchored inside recessed nose bay + steering shimmy-damper
        cylinder_between("GearNoseLeg", (0.0, yn, nbay_roof_z - 0.02), (0.0, yn, mid_z), 0.058,
                         exterior, mats["metal_strut"], vertices=16),
        cylinder("GearNoseDamper", (0.0, yn + 0.04, mid_z + 0.06), 0.068, 0.08,
                 exterior, mats["dark"], axis=(0, 0, 1), vertices=14),
        # Lower chrome oleo piston + single-sided forged fork arm (authentic P-38!)
        cylinder_between("GearNosePiston", (0.0, yn, mid_z + 0.02),
                         (0.0, yn, axle_z + 0.14), 0.042, exterior, mats["chrome"], vertices=14),
        cylinder_between("GearNoseFork", (0.0, yn, axle_z + 0.16),
                         (0.11, yn, axle_z), 0.036, exterior, mats["metal_strut"], vertices=12),
        cylinder_between("GearNoseAxle", (-0.12, yn, axle_z),
                         (0.13, yn, axle_z), 0.038, exterior, mats["metal_strut"], vertices=12),
        # Nose gear torque scissor links (forward of leg)
        cylinder_between("GearNoseScissorUp", (0.0, yn + 0.055, mid_z + 0.02),
                         (0.0, yn + 0.19, 0.5 * (mid_z + axle_z) + 0.08),
                         0.016, exterior, mats["metal_strut"], vertices=8),
        cylinder_between("GearNoseScissorLo", (0.0, yn + 0.19, 0.5 * (mid_z + axle_z) + 0.08),
                         (0.0, yn + 0.045, axle_z + 0.18),
                         0.016, exterior, mats["metal_strut"], vertices=8),
        # Aft A-frame drag brace strut into recessed nose bay
        cylinder_between("GearNoseDragL", (-0.04, yn - 0.03, mid_z + 0.16),
                         (-0.14, yn - 0.56, nbay_roof_z - 0.04), 0.024, exterior,
                         mats["metal_strut"], vertices=8),
        cylinder_between("GearNoseDragR", (0.04, yn - 0.03, mid_z + 0.16),
                         (0.14, yn - 0.56, nbay_roof_z - 0.04), 0.024, exterior,
                         mats["metal_strut"], vertices=8),
        # Contoured 27-inch nose tyre + cast hub
        build_contoured_wheel("GearNoseWheel", (0.0, yn, axle_z),
                              NOSE_WHEEL_RADIUS, NOSE_WHEEL_WIDTH,
                              exterior, mats, rim_ratio=0.46, n_seg=28, bolt_count=6),
    ]
    # Twin sleek curved clamshell nose-gear doors hinged at the bay rim
    for d_side, dlbl in ((-1.0, "L"), (1.0, "R")):
        parts.extend(_build_curved_clamshell_door(
            f"GearNoseDoor{dlbl}",
            hinge_x=d_side * (nbay_hw + 0.004),
            y_rear=nbay_y_rear + 0.015,
            y_front=nbay_y_front - 0.015,
            hinge_z=nbay_lip_z + 0.015,
            d_side=d_side,
            drop_h=0.26,
            curve_bow=0.048,
            cant_rad=math.radians(10.0),
            exterior=exterior,
            mats=mats,
        ))

    for part in parts:
        _parent(part, nose)


# ---------------------------------------------------------------------------
# Nose Armament (20 mm Hispano AN/M2 + 4x .50 cal M2) & Exterior Hardware
# ---------------------------------------------------------------------------
def build_weapons(exterior, mats):
    """Concentrated nose battery: 1x 20 mm Hispano AN/M2 + 4x staggered .50 cal M2 Brownings."""
    cannon_z = -0.245
    # 20 mm Hispano AN/M2 cannon barrel extending prominently ~26 cm proud of nose cone (s=0.02),
    # while passing directly through aircraft.json muzzle datum (s=-0.055) for Spec 0091 parity.
    hisp_parts = [
        cylinder_between("HispanoBarrel", (0.0, y(-0.24), cannon_z),
                         (0.0, y(1.10), cannon_z), 0.028, exterior,
                         mats["gun_metal"], vertices=12),
        cylinder_between("HispanoFlashTube", (0.0, y(-0.24), cannon_z),
                         (0.0, y(-0.12), cannon_z), 0.032, exterior,
                         mats["dark"], vertices=12),
        cylinder_between("HispanoCollar", (0.0, y(-0.02), cannon_z),
                         (0.0, y(0.45), cannon_z), 0.046, exterior,
                         mats["dark"], vertices=12),
        cylinder_between("HispanoBore", (0.0, y(-0.245), cannon_z),
                         (0.0, y(-0.20), cannon_z), 0.020, exterior,
                         mats["exhaust_bore"], vertices=10),
    ]
    join_meshes("HispanoMuzzle", hisp_parts, exterior)

    # 4x .50 cal M2 Browning machine guns (authentic staggered projection proud of nose cone,
    # passing right through aircraft.json muzzles at s=0.14..0.26).
    muzzles = [
        (-0.22, -0.14, -0.14),
        (0.22, -0.14, -0.09),
        (-0.22, -0.34, -0.05),
        (0.22, -0.34, -0.11),
    ]
    for k, (dx, dz, s_tip) in enumerate(muzzles):
        m2_parts = [
            cylinder_between(f"M2Barrel{k}", (dx, y(s_tip), dz),
                             (dx, y(1.15), dz), 0.017, exterior,
                             mats["gun_metal"], vertices=10),
            cylinder_between(f"M2Jacket{k}", (dx, y(s_tip + 0.14), dz),
                             (dx, y(0.68), dz), 0.026, exterior,
                             mats["dark"], vertices=10),
            cylinder_between(f"M2Fairing{k}", (dx, y(0.18), dz),
                             (dx, y(0.55), dz), 0.033, exterior,
                             mats["metal_strut"], vertices=10),
            cylinder_between(f"M2Bore{k}", (dx, y(s_tip - 0.004), dz),
                             (dx, y(s_tip + 0.03), dz), 0.011, exterior,
                             mats["exhaust_bore"], vertices=8),
        ]
        join_meshes(f"M2Muzzle{k}", m2_parts, exterior)

    # Recessed brass/link ejection chutes on the nose belly
    for k, dx in enumerate((-0.24, 0.24)):
        s_belly = 1.00
        chute_parts = [
            box(f"EjectionChuteFrame{k}", (dx, y(s_belly), side_bottom(s_belly) + 0.012),
                (0.11, 0.30, 0.028), exterior, mats["metal_strut"]),
            box(f"EjectionChuteSlot{k}", (dx, y(s_belly), side_bottom(s_belly) + 0.004),
                (0.075, 0.25, 0.020), exterior, mats["exhaust_bore"]),
        ]
        join_meshes(f"EjectionChute{k}", chute_parts, exterior)

    # Nose lower gun-bay blast/ventilation louvers
    for dx in (-0.24, 0.24):
        s_mouth = 0.70
        box(f"ChinMouth{dx:+.0f}", (dx, y(s_mouth), side_bottom(s_mouth) + 0.008),
            (0.18, 0.26, 0.024), exterior, mats["exhaust_bore"])


def build_details(exterior, mats):
    """Pitot boom, dorsal mast + twin aerial wires, under-nacelle DF loop, nav lights,
    fuel caps, and required contract empties.
    """
    # Chrome nose/port-wing Pitot tube (kept inside nose/wing bounds)
    cylinder_between("NosePitot", (0.0, y(0.02), z(-0.62)),
                     (0.0, y(0.30), z(-0.62)), 0.013, exterior,
                     mats["chrome"], vertices=8)
    # Port wingtip Pitot L-mast under outer wing (|X| = 6.20)
    px = -6.20
    ple, _ = WING.edges(px)
    pz = wing_point(px, 0.12, False)[2]
    cylinder_between("WingPitotMast", (px, ple - 0.12, pz + 0.01),
                     (px, ple - 0.12, pz - 0.13), 0.011, exterior,
                     mats["chrome"], vertices=8)
    cylinder_between("WingPitotTube", (px, ple - 0.12, pz - 0.13),
                     (px, ple + 0.26, pz - 0.13), 0.009, exterior,
                     mats["chrome"], vertices=8)

    # Dorsal radio mast behind canopy + twin taut aerial wires to BOTH vertical fins!
    mast_top = (0.0, y(4.62), FUSELAGE_TOP(y(4.62)) + 0.24)
    cylinder_between("AntennaMast", (0.0, y(4.55), FUSELAGE_TOP(y(4.55)) - 0.02),
                     mast_top, 0.014, exterior, mats["dark"], vertices=8)
    for sign, side in ((-1, "L"), (1, "R")):
        cylinder_between(f"AerialWire{side}", mast_top,
                         (sign * FIN_X, y(10.68), FIN_TOP_Z - 0.14),
                         0.0035, exterior, mats["dark"], vertices=6)

    # Under-nacelle DF radio loop antenna (classic P-38 belly loop tucked inside side silhouette)
    df_y = y(4.25)
    df_z = FUSELAGE_BOTTOM(df_y) - 0.06
    df_pts = [(0.0, df_y + 0.095 * math.cos(math.tau * i / 16),
               df_z + 0.095 * math.sin(math.tau * i / 16)) for i in range(17)]
    clean_tube("DFLoopRing", df_pts, 0.011, exterior, mats["dark"], resolution=1)
    cylinder_between("DFLoopPost", (0.0, df_y, FUSELAGE_BOTTOM(df_y) + 0.02),
                     (0.0, df_y, df_z + 0.09), 0.018, exterior, mats["dark"], vertices=8)

    # Wingtip navigation lights (port red, starboard green) + tail navigation lights (white)
    # Strictly inside SPAN/2 = 7.925 m so span stays exact!
    for sign, side, lmat in ((-1.0, "L", mats["port_lens"]), (1.0, "R", mats["starboard_lens"])):
        tx = sign * 7.86
        tle, _ = WING.edges(tx)
        tz = wing_z(tx)
        cylinder(f"NavLight{side}", (tx, tle - 0.06, tz), 0.024, 0.050,
                 exterior, lmat, axis=(0, 1, 0), vertices=10)
    for sign, side in ((-1.0, "L"), (1.0, "R")):
        cylinder(f"TailLight{side}", (sign * FIN_X, y(11.44), 0.85), 0.016, 0.028,
                 exterior, mats["tail_lens"], axis=(0, 1, 0), vertices=8)

    # Flush aluminum fuel-filler caps on inner wing & boom tanks
    for sign, side in ((-1.0, "L"), (1.0, "R")):
        for fx, cf in ((1.35, 0.34), (3.40, 0.32)):
            p_cap = wing_point(sign * fx, cf, True)
            cylinder(f"FuelCap{side}_{fx:.1f}", (p_cap[0], p_cap[1], p_cap[2] + 0.003),
                     0.046, 0.010, exterior, mats["metal_hub"], axis=(0, 0, 1), vertices=14)

    # Required contract empties
    smoke = bpy.data.objects.new("DamageSmokeAnchor", None)
    exterior.objects.link(smoke)
    smoke.location = (0.0, y(5.6), z(0.0))
    centre = bpy.data.objects.new("FuselageCenter", None)
    exterior.objects.link(centre)
    centre.location = (0.0, 0.0, 0.0)


# ---------------------------------------------------------------------------
# Central Nacelle Loft (EXACT original contour for cockpit compatibility)
# ---------------------------------------------------------------------------
def _pod_half_width(s: float) -> float:
    """Central pod half-width with smooth teardrop rear fairing aft of cockpit (s > 4.85)."""
    hw = FUSELAGE_HALF_WIDTH(y(s))
    if s <= 4.85:
        return hw
    t = min(1.0, (s - 4.85) / (FUSELAGE_END_S - 4.85))
    # Smooth cubic taper down to a narrow aerodynamic fairing at the center wing TE
    ease = 1.0 - (3.0 * t * t - 2.0 * t * t * t)
    return max(0.018, hw * (0.12 + 0.88 * ease) * (1.0 - 0.85 * (t ** 2.2)))


def _pod_section(s: float, angle: float, offset: float = 0.0):
    """Central pod cross-section: IDENTICAL to section() for s <= 4.85 (cockpit contract),
    then smoothly tapers top/bottom/width into the center wing trailing edge (no flat rear cliff!).
    """
    if s <= 4.85:
        return section(s, angle, offset)
    yy = y(s)
    t = min(1.0, (s - 4.85) / (FUSELAGE_END_S - 4.85))
    smooth = t * t * (3.0 - 2.0 * t)
    # Anchor seamlessly to exact s=4.85 contour, then converge smoothly to center wing TE (z=0.02)
    top_raw = FUSELAGE_TOP(y(4.85))
    bot_raw = FUSELAGE_BOTTOM(y(4.85))
    top = top_raw * (1.0 - smooth) + 0.045 * smooth
    bottom = bot_raw * (1.0 - smooth) + (-0.015) * smooth
    half = _pod_half_width(s)
    mid = bottom + 0.48 * (top - bottom)
    n = 2.25 if math.sin(angle) >= 0.0 else 2.45
    p = 2.0 / n
    c, sn = math.cos(angle), math.sin(angle)
    radius = (top - mid) if sn >= 0.0 else (mid - bottom)
    return ((half + offset) * math.copysign(abs(c) ** p, c), yy,
            mid + (radius + offset) * math.copysign(abs(sn) ** p, sn))


def build_fuselage(exterior, mats):
    stations = sorted({0.02 + i * (FUSELAGE_END_S - 0.02) / 76 for i in range(77)}
                      | {0.5, 0.8, 1.2, 1.8, 2.2, 2.8, 3.4, 4.0, 4.5, 4.85, 5.2, 5.6, 5.85, FUSELAGE_END_S})
    pod_rings = [[_pod_section(s, math.tau * i / FUSELAGE_SEGMENTS)
                  for i in range(FUSELAGE_SEGMENTS)] for s in stations]
    fuse = loft("Fuselage", pod_rings, exterior, mats["skin"],
                cap_start=True, cap_end=True, split_angle_deg=32.0)
    ensure_outward_normals(fuse)
    set_part_tag(fuse, 0)

    # Opaque P-38J nose anti-glare top cowling bridging fuselage crown up to flat windscreen base (s=2.45..2.94)
    # Parameterized identically to QuarterPanes (sin(a)^0.85, cos(a)^0.85) so zero secant gap can occur at the cheek corners.
    cowl_rings = []
    w_foot = _interp(CANOPY_WIDTH, WS_FOOT_S) + 0.008
    b_foot = FUSELAGE_TOP(y(WS_FOOT_S)) - 0.010
    n_flank = 8
    for k in range(10):
        t = k / 9.0
        s_k = 2.45 + (WS_FOOT_S - 2.45) * t
        yy = y(s_k)
        w_max = 0.24 + (w_foot - 0.24) * (t ** 0.70)
        z_ctr = FUSELAGE_TOP(yy) + (WS_FL[2] + 0.005 - FUSELAGE_TOP(yy)) * (t ** 1.15)
        z_edge = FUSELAGE_TOP(yy) - 0.015
        x_flat = WS_FR[0] * t + 0.015 * (1.0 - t)
        b_row = b_foot * t + z_edge * (1.0 - t)
        row = []
        # Port flank: sill (a=pi/2) up to -x_flat (a=0)
        for j in range(n_flank, 0, -1):
            a = (j / n_flank) * (math.pi * 0.5)
            px = -(x_flat + (w_max - x_flat) * (math.sin(a) ** 0.85))
            pz = b_row + (z_ctr - b_row) * (math.cos(a) ** 0.85)
            row.append((px, yy, pz))
        # Center flat section across [-x_flat .. +x_flat]
        for j in range(5):
            u = -1.0 + 2.0 * j / 4.0
            row.append((u * x_flat, yy, z_ctr))
        # Starboard flank: +x_flat (a=0) down to sill (a=pi/2)
        for j in range(1, n_flank + 1):
            a = (j / n_flank) * (math.pi * 0.5)
            px = x_flat + (w_max - x_flat) * (math.sin(a) ** 0.85)
            pz = b_row + (z_ctr - b_row) * (math.cos(a) ** 0.85)
            row.append((px, yy, pz))
        cowl_rings.append(row)
    # Seal rear rim down cleanly into Fuselage below sill (y = 0.735, z = 0.360)
    rear_rim = [(px * 0.94, y(WS_FOOT_S) - 0.025, 0.360) for px, _, _ in cowl_rings[-1]]
    cowl_rings.append(rear_rim)
    cowl = loft("NoseCowlFairing", cowl_rings, exterior, mats["skin"],
                cap_start=True, cap_end=True, split_angle_deg=34.0)
    set_part_tag(cowl, 0)

    # Opaque ExteriorSkin canopy sill skirts sealing the shoulder gap between Fuselage (z~0.405) and CanopyRail (z=0.505)
    # Kept strictly below z=0.515 and outside cockpit interior (|x|>=0.355 along cockpit bay) so exterior_intrusions=0!
    skirt_ss = [2.92 + (4.80 - 2.92) * i / 22.0 for i in range(23)]
    for s_dir, lbl in ((-1.0, "L"), (1.0, "R")):
        skirt_rings = []
        for sk in skirt_ss:
            yy = y(sk)
            top_f = FUSELAGE_TOP(yy)
            bot_f = FUSELAGE_BOTTOM(yy)
            mid_f = bot_f + 0.48 * (top_f - bot_f)
            w_f = FUSELAGE_HALF_WIDTH(yy)
            w_rail = _interp(CANOPY_WIDTH, sk) + 0.005
            z_rail = max(top_f, z(_interp(CANOPY_TOP_S, sk)) - 0.62) + 0.008
            # Shoulder embedded deeply inside Fuselage, outer cheek rising to CanopyRail, inner lip staying outside interior tub
            x_shld = min(w_f * 0.92, max(0.14, w_f * 0.85))
            z_shld = max(mid_f + 0.04, top_f - 0.14)
            x_in = s_dir * min(w_rail - 0.016, max(0.10, w_rail - 0.016))
            row = [
                (s_dir * x_shld, yy, z_shld),
                (s_dir * max(w_rail, x_shld + 0.01), yy, z_rail - 0.025),
                (s_dir * w_rail, yy, z_rail),
                (x_in, yy, z_rail - 0.008),
                (s_dir * max(0.12, w_rail - 0.028), yy, z_shld),
            ]
            skirt_rings.append(row if s_dir > 0 else list(reversed(row)))
        skirt = loft(f"SillFairing{lbl}", skirt_rings, exterior, mats["skin"],
                     cap_start=True, cap_end=True, split_angle_deg=34.0)
        set_part_tag(skirt, 0)


# ---------------------------------------------------------------------------
# 4K Geometry Buffer Baking (Position, Normal, PartTag) via Cycles EMIT
# ---------------------------------------------------------------------------
def bake_geometry_buffers(objects: list[bpy.types.Object], out_dir: str, size: int = 4096) -> None:
    """Bake 4K UV-space world Position, Normal, and PartTag buffers via Cycles EMIT."""
    import numpy as np

    collection = objects[0].users_collection[0]
    copies = []
    for obj in objects:
        airframe_slots = {i for i, m in enumerate(obj.data.materials) if m and m.name == "airframe"}
        if not airframe_slots:
            continue
        copy = obj.copy()
        copy.data = obj.data.copy()
        copy.parent = None
        copy.matrix_world = obj.matrix_world.copy()
        copy.hide_render = False
        collection.objects.link(copy)

        bm = bmesh.new()
        bm.from_mesh(copy.data)
        drop = [f for f in bm.faces if f.material_index not in airframe_slots]
        if drop:
            bmesh.ops.delete(bm, geom=drop, context="FACES")
        bm.to_mesh(copy.data)
        bm.free()

        if not copy.data.color_attributes.get("part_tag"):
            set_part_tag(copy, 1)
        copies.append(copy)

    bpy.ops.object.select_all(action="DESELECT")
    for c in copies:
        c.select_set(True)
    bpy.context.view_layer.objects.active = copies[0]
    bpy.ops.object.join()
    proxy = bpy.context.view_layer.objects.active
    proxy.name = "SkinBakeProxy"
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    scene = bpy.context.scene
    prev_engine = scene.render.engine
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.render.bake.margin = 14
    scene.render.bake.margin_type = "EXTEND"
    scene.render.bake.use_clear = True

    hidden_state = [(o, o.hide_render) for o in bpy.data.objects if o is not proxy]
    for o, _ in hidden_state:
        o.hide_render = True
    proxy.hide_render = False

    def run_emit_bake(mat_name: str, setup_fn, out_npy: str, channels: int = 3):
        mat = bpy.data.materials.new(mat_name)
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        out_node = nodes.new("ShaderNodeOutputMaterial")
        emit = nodes.new("ShaderNodeEmission")
        links.new(emit.outputs["Emission"], out_node.inputs["Surface"])
        setup_fn(nodes, links, emit)

        img = bpy.data.images.new(f"Bake_{mat_name}", width=size, height=size,
                                  alpha=False, float_buffer=True)
        img.colorspace_settings.name = "Non-Color"
        tex_node = nodes.new("ShaderNodeTexImage")
        tex_node.image = img
        nodes.active = tex_node

        proxy.data.materials.clear()
        proxy.data.materials.append(mat)
        bpy.ops.object.select_all(action="DESELECT")
        proxy.select_set(True)
        bpy.context.view_layer.objects.active = proxy
        bpy.ops.object.bake(type="EMIT")

        buf = np.empty(size * size * 4, dtype=np.float32)
        img.pixels.foreach_get(buf)
        arr = buf.reshape((size, size, 4))[::-1, :, :channels].copy()
        np.save(out_npy, arr)
        bpy.data.images.remove(img)
        bpy.data.materials.remove(mat)
        print(f"[p38j] baked {out_npy} ({arr.shape})")

    def setup_pos(nodes, links, emit):
        geom = nodes.new("ShaderNodeNewGeometry")
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        add.inputs[1].default_value = (10.0, 10.0, 10.0)
        links.new(geom.outputs["Position"], add.inputs[0])
        links.new(add.outputs["Vector"], emit.inputs["Color"])

    def setup_nrm(nodes, links, emit):
        geom = nodes.new("ShaderNodeNewGeometry")
        scale = nodes.new("ShaderNodeVectorMath")
        scale.operation = "SCALE"
        scale.inputs["Scale"].default_value = 0.5
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        add.inputs[1].default_value = (0.5, 0.5, 0.5)
        links.new(geom.outputs["Normal"], scale.inputs[0])
        links.new(scale.outputs["Vector"], add.inputs[0])
        links.new(add.outputs["Vector"], emit.inputs["Color"])

    def setup_tag(nodes, links, emit):
        attr = nodes.new("ShaderNodeAttribute")
        attr.attribute_name = "part_tag"
        links.new(attr.outputs["Color"], emit.inputs["Color"])

    run_emit_bake("BakePos", setup_pos, os.path.join(out_dir, "pos.npy"), channels=3)
    run_emit_bake("BakeNrm", setup_nrm, os.path.join(out_dir, "nrm.npy"), channels=3)
    run_emit_bake("BakeTag", setup_tag, os.path.join(out_dir, "tag.npy"), channels=2)

    for o, prev in hidden_state:
        o.hide_render = prev
    bpy.data.objects.remove(proxy, do_unlink=True)
    scene.render.engine = prev_engine


# ---------------------------------------------------------------------------
# Consolidation & Materials
# ---------------------------------------------------------------------------
def create_materials(texture_dir: Path, fast: bool) -> dict[str, bpy.types.Material]:
    paint_path = str(texture_dir / "p38j_paint_albedo.png")
    normal_path = str(texture_dir / "p38j_camo_normal.png")
    orm_path = str(texture_dir / "p38j_camo_orm.png")

    if not fast:
        for path, rgba in (
            (paint_path, [0.72, 0.74, 0.76, 1.0]),
            (normal_path, [0.5, 0.5, 1.0, 1.0]),
            (orm_path, [1.0, 0.30, 0.85, 1.0]),
        ):
            if not os.path.exists(path):
                img = bpy.data.images.new(os.path.basename(path), 8, 8)
                img.pixels = rgba * 64
                img.filepath_raw = path
                img.file_format = "PNG"
                img.save()

    skin_mat = (
        material("airframe", (0.72, 0.74, 0.76), roughness=0.30, metallic=0.84)
        if fast
        else image_material(
            "airframe",
            paint_path,
            normal_path,
            roughness=1.0,
            metallic=1.0,
            uv_scale=1.0,
            orm_path=orm_path,
        )
    )
    if not fast:
        for node in skin_mat.node_tree.nodes:
            if node.type == "NORMAL_MAP":
                node.inputs["Strength"].default_value = 0.85

    return {
        "skin": skin_mat,
        "metal": material("metal", (0.64, 0.66, 0.68), roughness=0.32, metallic=0.82),
        "metal_strut": material("metal_strut", (0.28, 0.30, 0.31), roughness=0.44, metallic=0.58),
        "metal_hub": material("metal_hub", (0.48, 0.50, 0.52), roughness=0.34, metallic=0.76),
        "chrome": material("chrome", (0.82, 0.84, 0.86), roughness=0.11, metallic=0.96),
        "hot_steel": material("hot_steel", (0.145, 0.105, 0.088), roughness=0.42, metallic=0.84),
        "exhaust": material("exhaust", (0.10, 0.072, 0.058), roughness=0.62, metallic=0.55),
        "exhaust_bore": material("exhaust_bore", (0.008, 0.008, 0.009), roughness=0.95, metallic=0.0),
        "radiator_core": material("radiator_core", (0.045, 0.048, 0.046), roughness=0.68, metallic=0.45),
        "gun_metal": material("gun_metal", (0.068, 0.072, 0.078), roughness=0.34, metallic=0.84),
        "prop_blade": material("prop_blade", (0.022, 0.024, 0.026), roughness=0.38, metallic=0.16),
        "yellow_tip": material("yellow_tip", (0.78, 0.60, 0.12), roughness=0.42, metallic=0.04),
        "frame": material("frame", (0.14, 0.16, 0.14), roughness=0.48, metallic=0.42),
        "dark": material("dark", (0.025, 0.026, 0.028), roughness=0.72, metallic=0.18),
        "tyre": material("tyre", (0.030, 0.030, 0.031), roughness=0.86, metallic=0.0),
        "wheel_well": material("wheel_well", (0.10, 0.13, 0.055), roughness=0.72, metallic=0.14, double_sided=True),
        "glass": material("perspex", (0.42, 0.56, 0.60), roughness=0.05, metallic=0.06,
                          alpha=0.22, double_sided=True),
        "cockpit": material("cockpit", (0.03, 0.03, 0.03), roughness=0.82, metallic=0.10,
                            double_sided=True),
        "interior": material("interior", (0.085, 0.105, 0.065), roughness=0.74, metallic=0.08),
        "cockpit_dark": material("cockpit_dark", (0.018, 0.019, 0.020), roughness=0.78, metallic=0.08),
        "leather": material("leather", (0.095, 0.042, 0.022), roughness=0.64, metallic=0.02),
        "harness": material("harness", (0.24, 0.21, 0.13), roughness=0.90, metallic=0.0),
        "pilot_jacket": material("pilot_jacket", (0.115, 0.062, 0.036), roughness=0.72, metallic=0.0),
        "pilot_mae_west": material("pilot_mae_west", (0.62, 0.46, 0.11), roughness=0.76, metallic=0.0),
        "pilot_skin": material("pilot_skin", (0.44, 0.28, 0.20), roughness=0.62, metallic=0.0),
        "pilot_scarf": material("pilot_scarf", (0.72, 0.70, 0.62), roughness=0.72, metallic=0.0),
        "port_lens": material("port_lens", (0.45, 0.015, 0.012), roughness=0.12, metallic=0.15),
        "starboard_lens": material("starboard_lens", (0.014, 0.32, 0.10), roughness=0.12, metallic=0.15),
        "tail_lens": material("tail_lens", (0.86, 0.85, 0.78), roughness=0.12, metallic=0.10),
    }


def consolidate(exterior, mats):
    """Consolidate static airframe into `ExteriorSkin` (exact contract name!) and
    group non-animated exterior hardware cleanly without touching animated/cockpit nodes.
    """
    objects = collection_objects(exterior)
    protected = {
        part for obj in objects if obj.name.startswith(
            ("Propeller", "Gear", "FlapL", "FlapR", "Aileron", "Rudder", "Elevator",
             "DiveFlap", "CockpitInterior", "Canopy", "M2", "Hispano", "ChinMouth",
             "Ejection")
        )
        for part in descendants(obj)
    }

    # 1. Static `airframe` meshes -> MUST be named `ExteriorSkin` (AircraftVisual.cs + cockpit_geometry.toml)
    skin_parts = [
        obj for obj in collection_objects(exterior)
        if obj.type == "MESH" and obj not in protected
        and len(obj.material_slots) == 1
        and obj.material_slots[0].material == mats["skin"]
    ]
    if skin_parts:
        join_meshes("ExteriorSkin", skin_parts, exterior)

    # 2. WindscreenArmour glass -> MUST be named `ExteriorGlass` (hidden in hero cockpit view by AircraftVisual.cs)
    glass_parts = [
        obj for obj in collection_objects(exterior)
        if obj.type == "MESH" and obj not in protected
        and len(obj.material_slots) == 1
        and obj.material_slots[0].material == mats["glass"]
    ]
    if glass_parts:
        join_meshes("ExteriorGlass", glass_parts, exterior)

    # 3. Remaining non-protected exterior hardware (turbo impellers, exhausts, intakes, aerials, lights)
    hw_parts = [
        obj for obj in collection_objects(exterior)
        if obj.type == "MESH" and obj not in protected
        and obj.name not in ("ExteriorSkin", "ExteriorGlass")
    ]
    if hw_parts:
        join_meshes("ExteriorHardware", hw_parts, exterior)


def print_bounds(exterior):
    bpy.context.view_layer.update()
    for obj in collection_objects(exterior):
        if obj.type != "MESH" or not obj.name.startswith(
                ("Fuselage", "Wing", "Tailplane", "Fin", "Rudder", "Boom",
                 "Turbo", "BoomRad", "GearWheel", "GearNoseWheel",
                 "Canopy", "Chin", "DiveFlap")):
            continue
        coords = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
        print(f"BOUNDS {obj.name} XYZ: " + " / ".join(
            f"{min(p[i] for p in coords):.3f}..{max(p[i] for p in coords):.3f}"
            for i in range(3)))


def main():
    root = Path(__file__).resolve().parents[2]
    model = root / "game/assets/aircraft" / ID / "model"
    textures = model / "textures"
    textures.mkdir(parents=True, exist_ok=True)
    reset_scene()
    exterior = new_collection("EXTERIOR")
    fast = os.getenv("AIRCRAFT_FAST") == "1"
    mats = create_materials(textures, fast)

    build_fuselage(exterior, mats)
    build_canopy(exterior, mats)
    build_exterior_cockpit_legacy(exterior, mats)
    build_cockpit(exterior, mats)
    build_booms(exterior, mats)
    build_wing(exterior, mats)
    build_tail(exterior, mats)
    build_gear(exterior, mats)
    build_weapons(exterior, mats)
    build_details(exterior, mats)

    if os.getenv("P38J_BOUNDS") == "1":
        print_bounds(exterior)

    consolidate(exterior, mats)
    objects = collection_objects(exterior)

    # Single 4K non-overlapping UV atlas for all `airframe` meshes + standard UVs for hardware
    painted = textured_objects(objects, "airframe")
    if not fast:
        atlas_unwrap(painted, margin=0.0040)
        others = [obj for obj in objects if obj.type == "MESH" and obj not in painted]
        uv_unwrap_all(others)

        ao_path = str(textures / "p38j_camo_ao.png")
        cache_dir = os.path.expanduser("~/.cache/iron-skies/p38j-exterior-pbr/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)

        bake_atlas_ao(painted, ao_path, size=2048)
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
        bake_geometry_buffers(painted, cache_dir, size=4096)

        subprocess.run(
            [
                "python3",
                str(Path(__file__).resolve().parent / "build_p38j_skin.py"),
                cache_dir,
                str(textures),
            ],
            check=True,
        )

        if os.path.exists(ao_path):
            attach_occlusion(mats["skin"], ao_path)
        for img in list(bpy.data.images):
            if img.filepath and os.path.exists(bpy.path.abspath(img.filepath)):
                try:
                    img.unpack(method="REMOVE")
                except RuntimeError:
                    pass
                img.reload()
                img.pack()
    else:
        uv_unwrap_all([obj for obj in objects if obj.type == "MESH"])

    for obj in objects:
        if obj.type == "MESH" and (attr := obj.data.color_attributes.get("part_tag")):
            obj.data.color_attributes.remove(attr)

    bpy.context.scene["aircraft_id"] = ID
    bpy.context.scene["display_name"] = "Lockheed P-38J-25-LO Lightning"
    bpy.context.scene["model_variant"] = (
        "P-38J-25-LO 42-68131 (KI-V, 55th FS / 20th FG, June 1944, Protected ADR-0015)"
    )
    from fix_flap_protrusions import repair_scene as repair_flap_protrusions  # noqa: E402
    repair_flap_protrusions(ID)
    bpy.context.preferences.filepaths.save_version = 0
    blend_path = str(root / "art/aircraft" / ID / f"{ID}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    glb_path = str(model / f"{ID}_lod0.glb")
    export_glb(glb_path, objects)

    total_tris = 0
    for obj in objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            total_tris += len(obj.data.loop_triangles)
    print(f"Wrote {glb_path} ({total_tris:,} tris)")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
