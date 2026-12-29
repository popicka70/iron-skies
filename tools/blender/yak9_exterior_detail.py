"""Modular Yak-9D (1944 M-105PF) exterior fidelity helpers for Spec 0152.

Called by ``refine_yak9.py`` to fix EXT-01..EXT-15 cleanly while keeping every
Python source file well beneath the 1,200-line ``check_file_sizes.py`` ratchet:
- EXT-01: 4 sleek tucked Klimov M-105PF grouped ``1-2-2-1`` exhaust outlets per
  side aligned with ``FleetExhaustAndPropModel.Wave3.cs`` (no oversized flared
  megaphones).
- EXT-02: Recessed dark honeycomb cores, baffles & duct liners for chin oil
  cooler and ventral water radiator bath.
- EXT-03: Slender tapered port-wing pitot probe & refined glossy wingtip lenses.
- EXT-04: Tapered airfoil dorsal mast, compact 18 mm fin-crest lug, single main
  aerial wire + aft fuselage lead-in drop (no double parallel fin wires).
- EXT-05: Hollow 38 mm circular spinner aperture with barely-proud 20 mm ShVAK
  cannon crown (no protruding needle peg).
- EXT-07: Authentic wartime VVS all-black satin VISh-105SV propeller blades.
- EXT-09: Closed rudder hinge daylight slit, faired lower rudder heel & compact
  flush teardrop rudder tail lamp.
- EXT-10: Slim bottom/top-clamped rear armoured glass & detailed RSI-4 radio
  chassis inside exterior ``CanopyFrameLegacy``.
- EXT-11/14: Tightened flap/aileron end-gaps (2.5 mm shadow seam, zero daylight
  slits), smooth rounded horizontal stabilizer tips, and clean welded normals.
- EXT-12: Flush recessed port-only 12.7 mm UBS blast fairing & small oval
  wing-root leading-edge carburetor air scoops.
- EXT-13: Smoothly flushed boxy rectangular cowl-flank pocket behind exhausts.
- EXT-15: Sealed spinner-to-cowl collar joint eliminating pale glowing gap ring.

100% original Iron Skies artwork (Protected, ADR-0015).
"""

from __future__ import annotations

import math
from typing import Sequence

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from vvs_refine import (
    add_ball,
    add_box,
    add_loft,
    add_tube,
    delete_faces,
    islands,
    new_object,
    obj,
    world_bmesh,
)
from yak9_canopy_shape import rear_armour_corners, rear_foot_curve


def _bvh_of(*names: str) -> BVHTree:
    verts, polys = [], []
    for name in names:
        o = obj(name)
        base = len(verts)
        verts += [o.matrix_world @ v.co for v in o.data.vertices]
        polys += [[base + i for i in p.vertices] for p in o.data.polygons]
    return BVHTree.FromPolygons(verts, polys)


def _merge_into(name: str, parts: list[bpy.types.Object]) -> None:
    target = obj(name)
    with bpy.context.temp_override(
        active_object=target,
        object=target,
        selected_objects=[target, *parts],
        selected_editable_objects=[target, *parts],
    ):
        bpy.ops.object.join()


def _smoothstep(a: float, b: float, v: float) -> float:
    t = max(0.0, min(1.0, (v - a) / (b - a)))
    return t * t * (3.0 - 2.0 * t)


def _set_bsdf_color(mat_name: str, rgb: tuple[float, float, float],
                    rough: float, metal: float) -> None:
    mat = bpy.data.materials.get(mat_name)
    if mat is None or not mat.use_nodes:
        return
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        return
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal


def _set_glass_lens(mat_name: str, rgb: tuple[float, float, float],
                    rough: float = 0.06, alpha: float = 0.30) -> None:
    """Configure translucent glossy glass wingtip fairing (R1-03: clear lens over recessed bulb)."""
    mat = bpy.data.materials.get(mat_name)
    if mat is None or not mat.use_nodes:
        return
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        return
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = 0.02
    if "Alpha" in bsdf.inputs:
        bsdf.inputs["Alpha"].default_value = alpha
    if hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"


def _ensure_solid_mat(name: str, rgb: tuple[float, float, float], rough: float, metal: float) -> bpy.types.Material:
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metal
    return mat


# --- EXT-01: 4 sleek tucked grouped 1-2-2-1 Klimov M-105PF exhaust outlets per side ---------------

SLOT_Z, SLOT_H = 0.2055, 0.035
SLOT_AFT_Y, SLOT_FRONT_Y = 1.035, 2.315
# Authentic M-105PF 1-2-2-1 grouped outlets (exit_y, front_y, half_h, half_d)
# Exit Y stations match FleetExhaustAndPropModel.Wave3.cs:297-313 (aft = 0.783, 1.132, 1.480, 1.731 m)!
OUTLETS_1221 = (
    (2.085, 2.185, 0.0205, 0.0145),  # cyl 1 (narrow)
    (1.736, 1.985, 0.0235, 0.0175),  # cyl 2+3 (wide grouped)
    (1.388, 1.638, 0.0235, 0.0175),  # cyl 4+5 (wide grouped)
    (1.137, 1.285, 0.0205, 0.0145),  # cyl 6 (narrow)
)


def _slot_polygon(grow: float = 0.0) -> list[tuple[float, float]]:
    h = SLOT_H + grow
    yc = SLOT_FRONT_Y + grow - h
    arc = [
        (yc + h * math.cos(t), SLOT_Z + h * math.sin(t))
        for t in (math.pi / 2.0 - math.pi * i / 8.0 for i in range(9))
    ]
    return [(SLOT_AFT_Y, SLOT_Z + h), *arc, (SLOT_AFT_Y, SLOT_Z - h)]


def exhausts_1221_tucked(cut_polygon_fn) -> None:
    """EXT-01: four sleek tucked M-105PF 1-2-2-1 grouped outlets per side in a recessed trough."""
    with world_bmesh(obj("ExteriorStatic")) as bm:
        shells = {
            f for comp in islands(bm) if len(comp) == 114 for f in comp
            if 0.78 < f.calc_center_median().y < 2.32 and 0.28 < abs(f.calc_center_median().x) < 0.45
        }
        n_shell = len(shells)
        bmesh.ops.delete(bm, geom=list(shells), context="FACES")

    hot = [i for i, m in enumerate(obj("ExteriorHardware").data.materials)
           if m.name in ("hot_steel", "exhaust_bore")]
    n_stub = delete_faces(
        obj("ExteriorHardware"),
        lambda f: f.material_index in hot and 0.98 < f.calc_center_median().y < 2.15
        and abs(f.calc_center_median().x) > 0.30,
    )

    # Flatten raised base-mesh exhaust band back onto smooth cowling curve
    skin = _bvh_of("FuselageFront")

    def side_x(bvh: BVHTree, s: int, y: float, z: float) -> float | None:
        h = bvh.ray_cast(Vector((s * 1.2, y, z)), Vector((-s, 0.0, 0.0)), 1.2)[0]
        return abs(h.x) if h else None

    fits: dict[tuple[int, int], list[float]] = {}

    def curve(s: int, y: float, z: float) -> float:
        key = (s, round(y * 200))
        if key not in fits:
            zs = (0.345, 0.325, 0.305, 0.045, 0.025, 0.005)
            xs = [side_x(skin, s, key[1] / 200.0, q) for q in zs]
            pts = [(q - 0.175, x) for q, x in zip(zs, xs) if x is not None]
            fits[key] = list(np.polyfit([p[0] for p in pts], [p[1] for p in pts], 3))
        c = fits[key]
        d = z - 0.175
        return ((c[0] * d + c[1]) * d + c[2]) * d + c[3]

    with world_bmesh(obj("FuselageFront")) as bm:
        for v in bm.verts:
            x, y, z = v.co
            if abs(x) < 0.25 or not (0.03 < z < 0.32 and 0.86 < y < 2.42):
                continue
            s = 1 if x > 0 else -1
            w = (
                _smoothstep(0.03, 0.055, z) * (1.0 - _smoothstep(0.285, 0.32, z))
                * _smoothstep(0.86, 1.00, y) * (1.0 - _smoothstep(2.30, 2.42, y))
            )
            t = curve(s, y, z)
            v.co.x = s * (abs(x) + (t - abs(x)) * w)

    clean = _bvh_of("FuselageFront")
    with world_bmesh(obj("FuselageFront")) as bm:
        cut = sum(
            cut_polygon_fn(
                bm, _slot_polygon(), (1, 2),
                lambda f, s=s: f.calc_center_median().x * s > 0.25 and f.normal.x * s > 0.3,
            )
            for s in (-1, 1)
        )

    _set_bsdf_color("hot_steel", (0.048, 0.038, 0.033), rough=0.64, metal=0.52)

    recess, rails, pipes, bores = bmesh.new(), bmesh.new(), bmesh.new(), bmesh.new()
    for s in (-1, 1):
        def on_skin(y: float, z: float, off: float = 0.0) -> Vector:
            sx = side_x(clean, s, y, z)
            if sx is None:
                sx = curve(s, y, z)
            return Vector((s * (sx + off), y, z))

        def dense(poly: list[tuple[float, float]]) -> list[tuple[float, float]]:
            aft_top, front, aft_bot = poly[0], poly[1:-1], poly[-1]
            top = [(aft_top[0] + (front[0][0] - aft_top[0]) * i / 14, aft_top[1]) for i in range(14)]
            bot = [(front[-1][0] + (aft_bot[0] - front[-1][0]) * i / 14, aft_bot[1]) for i in range(1, 15)]
            return [*top, *front, *bot]

        ring = dense(_slot_polygon())
        outer = [recess.verts.new(on_skin(y, z, 0.001)) for y, z in ring]
        inner = [recess.verts.new(on_skin(y, z, -0.052)) for y, z in ring]
        n = len(ring)
        for i in range(n):
            k = (i + 1) % n
            f = recess.faces.new((outer[i], outer[k], inner[k], inner[i]))
            f.normal_update()
            c = f.calc_center_median()
            if f.normal.dot(Vector((0.0, max(1.06, min(2.26, c.y)) - c.y, SLOT_Z - c.z))) < 0:
                f.normal_flip()
        for i in range(n // 2):
            q = list(dict.fromkeys([inner[i], inner[i + 1], inner[n - 2 - i], inner[n - 1 - i]]))
            if len(q) > 2:
                f = recess.faces.new(q)
                f.normal_update()
                if f.normal.x * s < 0:
                    f.normal_flip()

        # Sleek low-profile aerodynamic frame rail + subtle upper eyebrow deflector hugging cowling skin
        a, b = dense(_slot_polygon()), dense(_slot_polygon(0.015))
        rail_rings = []
        for (y0, z0), (y1, z1) in zip(a, b):
            # Slightly prouder upper eyebrow lip (8 mm) than lower sill (5 mm) matching wartime Yak-9D photos
            eyebrow = 0.0085 if z0 > SLOT_Z + 0.01 else 0.0050
            rail_rings.append([
                on_skin(y0, z0, -0.004),
                on_skin(y0, z0, 0.003),
                on_skin((y0 + y1) * 0.5, (z0 + z1) * 0.5, eyebrow),
                on_skin(y1, z1, 0.0025),
                on_skin(y1, z1, -0.004),
            ])
        add_loft(rails, rail_rings)

        # 4 sleek compact grouped 1-2-2-1 rearward-swept outlets tucked tightly inside the trough
        for y_exit, y_front, hh, hd in OUTLETS_1221:
            x0 = side_x(clean, s, (y_exit + y_front) * 0.5, SLOT_Z) or curve(s, y_front, SLOT_Z)
            x1 = side_x(clean, s, y_exit, SLOT_Z) or curve(s, y_exit, SLOT_Z)
            steps = 8
            path = []
            for i in range(steps):
                t = i / (steps - 1)
                # Emerge from -32 mm inside trough to only +15 mm proud of outer skin (zero flared megaphones!)
                ex = (x0 - 0.032) * (1.0 - t) + (x1 - 0.032) * t + 0.047 * (t ** 1.15)
                path.append(Vector((s * ex, y_front + (y_exit - y_front) * t, SLOT_Z)))
            rings = []
            for i, p in enumerate(path):
                d = (path[min(i + 1, steps - 1)] - path[max(i - 1, 0)]).normalized()
                side = Vector((0.0, 0.0, 1.0)).cross(d).normalized()
                g = 0.65 + 0.35 * _smoothstep(0.0, 0.55, i / (steps - 1))
                rings.append([
                    p
                    + side * hd * g * math.copysign(abs(math.cos(ang)) ** 0.78, math.cos(ang))
                    + Vector((0.0, 0.0, 1.0)) * hh * g * math.copysign(abs(math.sin(ang)) ** 0.78, math.sin(ang))
                    for ang in (math.tau * j / 16 for j in range(16))
                ])
            last, d = rings[-1], (path[-1] - path[-2]).normalized()
            c = path[-1]
            # Crisp thin-walled chamfered exit lip (NO 1.10x flared trumpet!)
            collar = [
                [c + (q - c) * k + d * o for q in last]
                for k, o in ((1.0, -0.014), (1.02, -0.004), (1.01, 0.0), (0.83, 0.0), (0.76, -0.045))
            ]
            add_loft(pipes, [*rings[:-1], *collar], cap_end=False)
            f = bores.faces.new([bores.verts.new(c + (q - c) * 0.76 + d * -0.042) for q in last])
            f.normal_update()
            if f.normal.dot(d) < 0:
                f.normal_flip()

    _merge_into(
        "ExteriorHardware",
        [
            new_object("ExhaustSlot", recess, "exhaust_bore", smooth_deg=30),
            new_object("ExhaustPipes", pipes, "hot_steel", smooth_deg=40),
            new_object("ExhaustBores", bores, "exhaust_bore", smooth_deg=30),
        ],
    )
    _merge_into("ExteriorStatic", [new_object("ExhaustRails", rails, "airframe", tag=0, smooth_deg=50)])
    print(f"[yak9] EXT-01: 4 grouped 1-2-2-1 tucked exhausts built (old shells={n_shell}, stubs={n_stub}, slot={cut})")


# --- EXT-13: Smooth flush cowl-flank pocket behind exhausts ---------------------------------------

def smooth_cowl_flank_pocket() -> None:
    """EXT-13: eliminate boxy 24 mm indented rectangular pocket on both flanks behind exhausts."""
    ff = obj("FuselageFront")
    moved = 0
    with world_bmesh(ff) as bm:
        for s in (-1, 1):
            # Fit smooth linear surface |x|(y, z) from intact surrounding cowling flank
            ref_pts = [
                v.co for v in bm.verts
                if v.co.x * s > 0.435
                and -0.135 < v.co.z < 0.080
                and ((0.67 < v.co.y < 0.772) or (0.848 < v.co.y < 0.94))
            ]
            if len(ref_pts) < 4:
                continue
            A = np.array([[1.0, p.y, p.z, p.z * p.z] for p in ref_pts])
            b = np.array([abs(p.x) for p in ref_pts])
            coef, *_ = np.linalg.lstsq(A, b, rcond=None)
            for v in bm.verts:
                p = v.co
                if p.x * s > 0.40 and 0.778 < p.y < 0.842 and -0.108 < p.z < 0.052:
                    target_x = float(coef[0] + coef[1] * p.y + coef[2] * p.z + coef[3] * p.z * p.z)
                    if abs(p.x) < target_x - 0.001:
                        v.co.x = s * target_x
                        moved += 1
    print(f"[yak9] EXT-13: smoothed {moved} indented cowl-flank pocket vertices flush to cowling")


# --- EXT-15: Seal glowing spinner-to-cowl collar gap ----------------------------------------------

def seal_spinner_collar() -> None:
    """EXT-15: close bright step gap between spinner back edge and FuselageFront cowling lip."""
    sp = obj("PropellerRoot")
    ff = obj("FuselageFront")
    # Sample FuselageFront forward cowling ring radius at y ~ 2.660..2.669 as a function of angle
    with world_bmesh(ff) as bm_f:
        cowl_ring = [
            (math.atan2(v.co.z - 0.120, v.co.x), math.hypot(v.co.x, v.co.z - 0.120), v.co.y)
            for v in bm_f.verts
            if 2.654 < v.co.y < 2.675 and math.hypot(v.co.x, v.co.z - 0.120) > 0.255
        ]
    if not cowl_ring:
        return

    def cowl_r(ang: float) -> float:
        near = sorted(cowl_ring, key=lambda t: abs(math.atan2(math.sin(t[0] - ang), math.cos(t[0] - ang))))[:6]
        return max(t[1] for t in near)

    # Pull PropellerRoot rear edge forward-to-aft from y=2.695 to y=2.672 (leaving crisp 4 mm shadow gap)
    # and match outer lip cleanly to cowling radius so no bright forward-facing bulkhead collar peeks out!
    moved = 0
    with world_bmesh(sp) as bm_s:
        for v in bm_s.verts:
            if v.co.y < 2.702:
                r = math.hypot(v.co.x, v.co.z - 0.120)
                ang = math.atan2(v.co.z - 0.120, v.co.x)
                v.co.y = 2.672
                if r > 0.258:
                    target_r = cowl_r(ang) - 0.002
                    if target_r > r:
                        scale = target_r / max(r, 1e-5)
                        v.co.x *= scale
                        v.co.z = 0.120 + (v.co.z - 0.120) * scale
                moved += 1
    print(f"[yak9] EXT-15: sealed spinner-to-cowl collar joint ({moved} rear spinner rim verts seated)")


# --- EXT-14 / R1-03: Smoothly rounded horizontal stabilizer & elevator outer tips -----------------

def round_hstab_tips() -> None:
    """EXT-14 / R1-03: round BOTH HStab and Elevator outer tips into smooth Yak-9 elliptic bows
    and close the thin horizontal elevator hinge daylight slit in ortho top silhouettes."""
    y_mid = -4.490
    half_chord = 0.305
    moved = 0

    def _round_tail_obj(name: str, is_elev: bool) -> int:
        cnt = 0
        o = obj(name)
        with world_bmesh(o) as bm:
            for v in bm.verts:
                p = v.co
                ax = abs(p.x)
                if not (0.20 < p.z < 0.48 and -4.90 < p.y < -4.05):
                    continue
                # Close horizontal hinge slit between HStab TE (-4.505) and Elevator LE
                if is_elev and p.y > -4.525 and ax < 1.62:
                    v.co.y += 0.008 * _smoothstep(-4.525, -4.475, p.y)
                if ax > 1.34:
                    # Smooth continuous elliptic tip bow across BOTH HStab (y > y_mid) & Elevator (y < y_mid)
                    dy_norm = min(1.0, abs(p.y - y_mid) / half_chord)
                    # Elliptic max half-span drops cleanly from 1.634 at y_mid to ~1.43 at LE/TE
                    t_x = _smoothstep(1.34, 1.634, ax)
                    bow_in = 0.175 * (dy_norm ** 1.85) * (t_x ** 1.15)
                    v.co.x -= math.copysign(bow_in, p.x)
                    # Gently pull leading/trailing outer tip corners toward y_mid for smooth tangent arc
                    y_pull = 0.048 * (t_x ** 1.8) * (dy_norm ** 0.9)
                    v.co.y += (-y_pull if p.y > y_mid else y_pull * 0.70)
                    cnt += 1
        return cnt

    moved += _round_tail_obj("ExteriorStatic", is_elev=False)
    moved += _round_tail_obj("ElevatorL", is_elev=True)
    moved += _round_tail_obj("ElevatorR", is_elev=True)
    print(f"[yak9] EXT-14/R1-03: rounded HStab & Elevator outer tips into smooth Yak-9 bows ({moved} verts)")


# --- EXT-02 & EXT-12: Chin oil cooler, ventral water radiator & wing-root carb intakes ------------

def cooler_cores_and_intakes() -> None:
    """EXT-02/12: recessed dark honeycomb radiator cores, guide vanes & small oval carb scoops."""
    hw = obj("ExteriorHardware")
    dark_idx = [i for i, m in enumerate(hw.data.materials) if m.name == "dark"]
    n_old = delete_faces(
        hw,
        lambda f: f.material_index in dark_idx
        and abs(f.calc_center_median().x) < 0.36
        and f.calc_center_median().z < -0.40,
    )

    _set_bsdf_color("dark", (0.028, 0.030, 0.033), rough=0.82, metal=0.18)

    bm_dark = bmesh.new()
    bm_metal = bmesh.new()
    bm_lip = bmesh.new()

    # 1. Under-nose Chin Oil Cooler (y ~ 2.04..2.22, x in [-0.140, 0.140], z in [-0.635, -0.470])
    #    Sample FuselageFront cavity so the recessed sleeve & honeycomb core fit snugly inside the chin lip!
    ff = _bvh_of("FuselageFront")

    def chin_ring(y: float, inset: float) -> list[Vector]:
        # U-shaped chin opening profile (flat top under cowling, rounded bottom arch)
        pts = []
        n_arc = 14
        hw_x = 0.132 - inset
        z_top = -0.478 - inset * 0.6
        z_bot = -0.632 + inset
        # Top edge starboard -> port
        for i in range(5):
            u = 1.0 - 2.0 * i / 4.0
            pts.append(Vector((u * hw_x * 0.92, y, z_top)))
        # Rounded U-bottom port -> starboard
        for i in range(1, n_arc):
            a = math.pi * i / n_arc
            x = -hw_x * math.cos(a)
            z = z_top - (z_top - z_bot) * (math.sin(a) ** 0.82)
            # Clamp gently inside outer chin skin so zero poke-through
            h, _, _, _ = ff.ray_cast(Vector((0.0, y, -0.54)), Vector((x, 0.0, z + 0.54)).normalized(), 0.40)
            if h is not None:
                p = Vector((x, y, z))
                c = Vector((0.0, y, -0.54))
                max_d = max(0.02, (h - c).length - 0.008)
                if (p - c).length > max_d:
                    p = c + (p - c).normalized() * max_d
                pts.append(p)
            else:
                pts.append(Vector((x, y, z)))
        return pts

    # Recessed dark chin duct tunnel + honeycomb core plate + 3 horizontal baffle vanes
    add_loft(bm_dark, [chin_ring(2.225, 0.004), chin_ring(2.140, 0.005), chin_ring(2.055, 0.006)],
             closed=True, cap_start=False, cap_end=True)
    # Recessed dark honeycomb backing & ribbed fin array inside chin throat
    add_box(bm_dark, (0.0, 2.085, -0.555), (0.240, 0.028, 0.145))
    for k in range(11):
        vx = -0.105 + k * 0.021
        add_box(bm_metal, (vx, 2.112, -0.555), (0.0035, 0.018, 0.125))
    for vz in (-0.515, -0.555, -0.595):
        add_box(bm_metal, (0.0, 2.126, vz), (0.228, 0.022, 0.0045))

    # 2. Deep Ventral Water Radiator Bath (y ~ -0.05..+0.12, x in [-0.30, 0.30], z in [-0.895, -0.680])
    fc = _bvh_of("FuselageCenter")

    def rad_ring(y: float, inset: float) -> list[Vector]:
        hw_x = 0.295 - inset
        z_top = -0.688 - inset * 0.5
        z_bot = -0.890 + inset
        pts = []
        for i in range(6):
            u = 1.0 - 2.0 * i / 5.0
            pts.append(Vector((u * hw_x * 0.94, y, z_top)))
        n_arc = 16
        for i in range(1, n_arc):
            a = math.pi * i / n_arc
            x = -hw_x * math.cos(a)
            z = z_top - (z_top - z_bot) * (math.sin(a) ** 0.72)
            h, _, _, _ = fc.ray_cast(Vector((0.0, y, -0.76)), Vector((x, 0.0, z + 0.76)).normalized(), 0.55)
            if h is not None:
                p = Vector((x, y, z))
                c = Vector((0.0, y, -0.76))
                max_d = max(0.04, (h - c).length - 0.009)
                if (p - c).length > max_d:
                    p = c + (p - c).normalized() * max_d
                pts.append(p)
            else:
                pts.append(Vector((x, y, z)))
        return pts

    add_loft(bm_dark, [rad_ring(0.115, 0.005), rad_ring(0.020, 0.006), rad_ring(-0.080, 0.008)],
             closed=True, cap_start=False, cap_end=True)
    # Recessed water radiator honeycomb fins + vertical center splitter + horizontal louver bars
    add_box(bm_dark, (0.0, -0.055, -0.785), (0.540, 0.032, 0.185))
    for k in range(17):
        vx = -0.240 + k * 0.030
        add_box(bm_metal, (vx, -0.022, -0.785), (0.0040, 0.022, 0.165))
    for vz in (-0.730, -0.785, -0.840):
        add_box(bm_metal, (0.0, 0.005, vz), (0.510, 0.026, 0.005))
    # Central vertical splitter pillar inside ventral water radiator mouth
    add_box(bm_metal, (0.0, 0.055, -0.785), (0.016, 0.105, 0.175))
    # Aft exit duct dark core behind RadiatorFlap so rear-low views see deep radiator exit
    add_box(bm_dark, (0.0, -0.875, -0.780), (0.470, 0.045, 0.140))

    # 3. EXT-12: Authentic small oval Yak-9D wing-root carburetor air intakes (compact, NOT Yak-9U square coolers!)
    wing_bvh = _bvh_of("ExteriorStatic", "FuselageFront")
    for s in (-1, 1):
        cx = s * 0.675
        hit_le, _, _, _ = wing_bvh.ray_cast(Vector((cx, 1.50, -0.530)), Vector((0.0, -1.0, 0.0)), 0.80)
        cy = (hit_le.y if hit_le else 1.215) + 0.012
        cz = (hit_le.z if hit_le else -0.535) - 0.005
        n_ov = 16
        rx_o, rz_o = 0.056, 0.022
        rx_i, rz_i = 0.046, 0.015
        lip_rings = []
        for dy, rx, rz in ((-0.048, rx_o * 1.05, rz_o * 1.06), (0.006, rx_o, rz_o), (0.012, rx_i, rz_i), (-0.036, rx_i * 0.90, rz_i * 0.88)):
            lip_rings.append([
                Vector((cx + rx * math.cos(math.tau * i / n_ov), cy + dy, cz + rz * math.sin(math.tau * i / n_ov)))
                for i in range(n_ov)
            ])
        add_loft(bm_lip, lip_rings, closed=True, cap_start=False, cap_end=False)
        # Dark recessed throat backing & thin central vertical vane
        add_box(bm_dark, (cx, cy - 0.022, cz), (rx_i * 1.7, 0.016, rz_i * 1.6))
        add_box(bm_metal, (cx, cy - 0.006, cz), (0.005, 0.028, rz_i * 1.8))

    _merge_into(
        "ExteriorHardware",
        [
            new_object("CoolerDuctDark", bm_dark, "exhaust_bore", smooth_deg=25),
            new_object("CoolerCoreMatrix", bm_metal, "dark", smooth_deg=25),
        ],
    )
    _merge_into("ExteriorStatic", [new_object("WingRootCarbLips", bm_lip, "airframe", tag=1, smooth_deg=45)])
    print(f"[yak9] EXT-02/12: chin & ventral radiator cores + oval wing-root carb scoops built (old={n_old})")


# --- EXT-05 & EXT-12: Hollow spinner aperture, flush 20 mm ShVAK crown & sleek port UBS trough ----

def spinner_aperture_and_guns() -> None:
    """EXT-05/12: open circular hollow spinner nose with flush 20 mm ShVAK & sleek port UBS fairing."""
    # 1. Open hollow circular aperture at PropellerRoot nose tip (y ~ 3.165 m, r = 21 mm)
    sp = obj("PropellerRoot")
    with world_bmesh(sp) as bm:
        tip_faces = [
            f for f in bm.faces
            if f.calc_center_median().y > 3.152
            and math.hypot(f.calc_center_median().x, f.calc_center_median().z - 0.120) < 0.024
        ]
        bmesh.ops.delete(bm, geom=tip_faces, context="FACES")
        # Snap boundary loop around nose opening to clean circle r = 0.021 m at y = 3.162 m and extrude inner bevel funnel
        rim = [
            v for v in bm.verts
            if v.is_boundary and v.co.y > 3.145
            and math.hypot(v.co.x, v.co.z - 0.120) < 0.042
        ]
        rim.sort(key=lambda v: math.atan2(v.co.z - 0.120, v.co.x))
        if len(rim) >= 6:
            r_lip = 0.0215
            for v in rim:
                ang = math.atan2(v.co.z - 0.120, v.co.x)
                v.co = Vector((r_lip * math.cos(ang), 3.163, 0.120 + r_lip * math.sin(ang)))
            # Extrude inner lip cleanly backward into spinner nose
            ring1 = [bm.verts.new(Vector((v.co.x * 0.84, 3.160, 0.120 + (v.co.z - 0.120) * 0.84))) for v in rim]
            ring2 = [bm.verts.new(Vector((v.co.x * 0.78, 3.112, 0.120 + (v.co.z - 0.120) * 0.78))) for v in rim]
            n = len(rim)
            for i in range(n):
                k = (i + 1) % n
                for quad in ((rim[i], rim[k], ring1[k], ring1[i]), (ring1[i], ring1[k], ring2[k], ring2[i])):
                    f = bm.faces.new(quad)
                    f.normal_update()
                    if f.normal.dot(Vector((0.0, 3.15, 0.120)) - f.calc_center_median()) < 0:
                        f.normal_flip()

    # 2. Delete old protruding ShVAK needle peg & crude UBS cylinders from ExteriorHardware
    hw = obj("ExteriorHardware")
    gm_idx = [i for i, m in enumerate(hw.data.materials) if m.name in ("gun_metal", "exhaust_bore", "cockpit_dark")]
    n_shvak = delete_faces(
        hw,
        lambda f: f.material_index in gm_idx and f.calc_center_median().y > 3.10 and abs(f.calc_center_median().x) < 0.05,
    )
    n_ubs = delete_faces(
        hw,
        lambda f: f.material_index in gm_idx
        and -0.22 < f.calc_center_median().x < -0.10
        and 1.75 < f.calc_center_median().y < 2.28
        and f.calc_center_median().z > 0.39,
    )

    # Build authentic recessed 20 mm ShVAK barrel crown (y = 3.105..3.184 m -> 41 mm from aircraft.json 3.225 m!)
    bm_gun = bmesh.new()
    bm_bore = bmesh.new()
    n_seg = 18
    barrel_rings = []
    for y, r in ((3.105, 0.0145), (3.182, 0.0145), (3.184, 0.0130), (3.184, 0.0095), (3.115, 0.0095)):
        barrel_rings.append([
            Vector((r * math.cos(math.tau * i / n_seg), y, 0.120 + r * math.sin(math.tau * i / n_seg)))
            for i in range(n_seg)
        ])
    add_loft(bm_gun, barrel_rings, closed=True, cap_start=False, cap_end=False)
    f_cap = bm_bore.faces.new([
        bm_bore.verts.new(Vector((0.0095 * math.cos(math.tau * i / n_seg), 3.130, 0.120 + 0.0095 * math.sin(math.tau * i / n_seg))))
        for i in range(n_seg)
    ])
    f_cap.normal_update()
    if f_cap.normal.y < 0:
        f_cap.normal_flip()

    # Build sleek recessed port-only 12.7 mm UBS blast fairing & recessed gun barrel (aircraft.json: [-0.1592, 1.9811, 0.4444])
    ux, uy, uz = -0.1592, 1.9811, 0.4444
    ubs_rings = []
    for y, r in ((uy - 0.14, 0.0105), (uy - 0.002, 0.0105), (uy, 0.0092), (uy, 0.0064), (uy - 0.06, 0.0064)):
        ubs_rings.append([
            Vector((ux + r * math.cos(math.tau * i / 12), y, uz + r * math.sin(math.tau * i / 12)))
            for i in range(12)
        ])
    add_loft(bm_gun, ubs_rings, closed=True, cap_start=False, cap_end=False)
    # Recessed dark blast channel seated cleanly along upper-port cowl slope
    trough_pts = [
        (uy - 0.15, 0.014, 0.006),
        (uy - 0.04, 0.016, 0.009),
        (uy + 0.08, 0.013, 0.007),
        (uy + 0.22, 0.007, 0.003),
    ]
    t_rings = []
    for ty, hw_t, hh_t in trough_pts:
        cz_t = uz - 0.010 - (ty - uy) * 0.055
        t_rings.append([
            Vector((ux - hw_t, ty, cz_t + hh_t)),
            Vector((ux + hw_t, ty, cz_t + hh_t)),
            Vector((ux + hw_t * 0.75, ty, cz_t - hh_t)),
            Vector((ux - hw_t * 0.75, ty, cz_t - hh_t)),
        ])
    add_loft(bm_bore, t_rings, closed=True, cap_start=True, cap_end=True)

    _merge_into(
        "ExteriorHardware",
        [
            new_object("ShvakUbsBarrels", bm_gun, "gun_metal", smooth_deg=35),
            new_object("ShvakUbsBores", bm_bore, "exhaust_bore", smooth_deg=25),
        ],
    )
    print(f"[yak9] EXT-05/12: hollow spinner aperture + flush ShVAK & port UBS built (old shvak={n_shvak}, ubs={n_ubs})")


# --- EXT-03: Slender tapered port-wing pitot probe & glossy tinted wingtip lenses -----------------

def slender_pitot_and_lenses() -> None:
    """EXT-03: replace 67 mm bazooka pitot with authentic slender tapered Yak-9D pitot tube."""
    hw = obj("ExteriorHardware")
    ms_idx = [i for i, m in enumerate(hw.data.materials) if m.name == "metal_strut"]
    n_old = delete_faces(
        hw,
        lambda f: f.material_index in ms_idx and f.calc_center_median().x < -3.0,
    )

    wing_bvh = _bvh_of("ExteriorStatic")
    px = -3.56
    hit, _, _, _ = wing_bvh.ray_cast(Vector((px, 0.56, -0.60)), Vector((0.0, 0.0, 1.0)), 0.80)
    z_wing = hit.z if hit else -0.258
    z_boom = z_wing - 0.036

    bm_mast = bmesh.new()
    # Streamlined mounting strut pylon connecting underwing to boom
    pylon_rings = []
    for z, ry, rx in ((z_wing + 0.012, 0.032, 0.0045), (z_boom + 0.006, 0.024, 0.0042), (z_boom, 0.016, 0.0040)):
        pylon_rings.append([
            Vector((px + rx * math.sin(math.tau * i / 10), 0.62 + ry * math.cos(math.tau * i / 10), z))
            for i in range(10)
        ])
    add_loft(bm_mast, pylon_rings, closed=True)
    # Tapered painted/dark main pitot fairing boom
    add_tube(bm_mast, [(px, 0.59, z_boom), (px, 0.72, z_boom), (px, 0.91, z_boom)], [0.0065, 0.0062, 0.0044], 10)

    bm_tip = bmesh.new()
    # Slender gun-metal static probe needle with recessed opening
    add_tube(bm_tip, [(px, 0.905, z_boom), (px, 1.045, z_boom), (px, 1.085, z_boom)], [0.0040, 0.0030, 0.0024], 10)

    _merge_into("ExteriorStatic", [new_object("PitotBoomPainted", bm_mast, "airframe", tag=1, smooth_deg=45)])
    _merge_into("ExteriorHardware", [new_object("PitotStaticTip", bm_tip, "gun_metal", smooth_deg=45)])

    # R1-03: Clear glossy wingtip glass covers over recessed dark housings & tiny colored bulbs
    # (replaces solid opaque dark-red/green triangular plastic wedges!)
    _set_glass_lens("port_lens.001", (0.76, 0.78, 0.80), rough=0.06, alpha=0.28)
    _set_glass_lens("starboard_lens.001", (0.76, 0.78, 0.80), rough=0.06, alpha=0.28)
    _ensure_solid_mat("nav_bulb_red", (0.55, 0.035, 0.028), rough=0.14, metal=0.05)
    _ensure_solid_mat("nav_bulb_green", (0.028, 0.44, 0.12), rough=0.14, metal=0.05)

    lens_mats = {
        -1: [i for i, m in enumerate(hw.data.materials) if m.name == "port_lens.001"],
        +1: [i for i, m in enumerate(hw.data.materials) if m.name == "starboard_lens.001"],
    }
    bulb_parts = []
    for s in (-1, 1):
        idxs = lens_mats[s]
        pts = [
            hw.matrix_world @ hw.data.vertices[vi].co
            for p in hw.data.polygons if p.material_index in idxs
            for vi in p.vertices
        ]
        if not pts:
            continue
        cx = sum(p.x for p in pts) / len(pts)
        cy = sum(p.y for p in pts) / len(pts)
        cz = sum(p.z for p in pts) / len(pts)
        # Recessed dark lamp bay backing plate + chrome parabolic reflector + tiny colored bulb
        bm_bay = bmesh.new()
        add_box(bm_bay, (cx - s * 0.020, cy - 0.018, cz), (0.024, 0.030, 0.022))
        bulb_parts.append(new_object(f"NavLampBay{s}", bm_bay, "dark", smooth_deg=35))
        bm_ref = bmesh.new()
        add_ball(bm_ref, Vector((cx - s * 0.010, cy - 0.008, cz)), (0.010, 0.012, 0.008), 10, 6)
        bulb_parts.append(new_object(f"NavLampReflector{s}", bm_ref, "chrome", smooth_deg=50))
        bm_b = bmesh.new()
        add_ball(bm_b, Vector((cx - s * 0.004, cy + 0.002, cz)), (0.0065, 0.0085, 0.0060), 10, 8)
        bulb_parts.append(new_object(f"NavLampBulb{s}", bm_b, "nav_bulb_red" if s < 0 else "nav_bulb_green", smooth_deg=50))
    if bulb_parts:
        _merge_into("ExteriorHardware", bulb_parts)
    print(f"[yak9] EXT-03/R1-03: slender port pitot (removed {n_old} faces) & clear wingtip glass over recessed bulbs")


# --- EXT-04: Tapered airfoil dorsal mast, compact 18 mm fin lug & single tensioned aerial wire ----

def aerial_mast_single_wire() -> None:
    """EXT-04: tapered airfoil dorsal mast, compact 18 mm fin crest lug, single wire + aft lead-in."""
    n = delete_faces(
        obj("ExteriorStatic"),
        lambda f: -3.10 < f.calc_center_median().y < -2.60
        and abs(f.calc_center_median().x) < 0.05
        and f.calc_center_median().z > 0.565,
    )

    deck, fin = _bvh_of("FuselageRear", "FuselageCenter"), _bvh_of("Fin")
    y0 = -1.425
    z0 = deck.ray_cast(Vector((0.0, y0, 1.5)), Vector((0.0, 0.0, -1.0)))[0].z
    # Match side_profile.toml [[part]] "aerial mast" at_z.high = 1.295 (+-0.035 m)
    top_z = 1.295
    top = Vector((0.0, y0 + 0.006, top_z))

    def airfoil_sec(z: float, chord: float, thick: float, y: float) -> list[tuple[float, float, float]]:
        pts = []
        for i in range(14):
            a = math.tau * i / 14
            # Subtle symmetric streamline (blunter LE +Y, sharper TE -Y)
            cy = math.cos(a)
            sx = math.sin(a) * (0.85 + 0.15 * cy)
            pts.append((thick * 0.5 * sx, y + chord * 0.5 * cy, z))
        return pts

    bm = bmesh.new()
    add_loft(
        bm,
        [
            airfoil_sec(z0 - 0.022, 0.088, 0.044, y0),
            airfoil_sec(z0 + 0.008, 0.074, 0.036, y0),
            airfoil_sec(z0 + 0.040, 0.048, 0.022, y0 + 0.001),
            airfoil_sec(z0 + 0.250, 0.038, 0.017, y0 + 0.003),
            airfoil_sec(top_z - 0.015, 0.022, 0.010, top.y),
            airfoil_sec(top_z, 0.016, 0.008, top.y),
        ],
    )
    _merge_into("ExteriorStatic", [new_object("AerialMast", bm, "airframe", tag=7, smooth_deg=50)])

    fin_top = fin.ray_cast(Vector((0.0, -4.52, 2.0)), Vector((0.0, 0.0, -1.0)))[0]
    lead_in_hit = deck.ray_cast(Vector((0.0, -1.74, 1.5)), Vector((0.0, 0.0, -1.0)))[0]
    bm_w = bmesh.new()
    # Compact 18 mm fin-crest insulator lug (NO 75 mm needle spike!)
    lug_tip = fin_top + Vector((0.0, 0.0, 0.018))
    add_tube(bm_w, [fin_top - Vector((0.0, 0.0, 0.015)), lug_tip], [0.006, 0.004], 8)

    # Single authentic tensioned aerial wire from mast tip to fin crest with ceramic insulator bead
    a = top - Vector((0.0, 0.006, 0.010))
    end = lug_tip - Vector((0.0, 0.0, 0.003))
    d = (end - a).normalized()
    sag = [a.lerp(end, t) - Vector((0.0, 0.0, 0.018 * 4.0 * t * (1.0 - t))) for t in (0.0, 0.25, 0.5, 0.75, 1.0)]
    add_tube(bm_w, sag, 0.0018, 5)
    rot = d.to_track_quat("Z", "Y").to_matrix()
    add_ball(bm_w, end - d * 0.24, (0.007, 0.007, 0.015), 8, 6, rot)

    # Authentic slender angled RSI-4 lead-in drop wire from main wire down into dorsal spine bushing
    tap = a.lerp(end, 0.08)
    bushing = lead_in_hit + Vector((0.0, 0.0, 0.006))
    add_tube(bm_w, [tap, bushing], 0.0014, 5)
    add_ball(bm_w, bushing, (0.008, 0.008, 0.008), 8, 6)

    _merge_into("ExteriorHardware", [new_object("AerialWire", bm_w, "dark", smooth_deg=60)])
    print(f"[yak9] EXT-04: tapered mast (z={z0:.3f}..{top_z:.3f}) + single wire + lead-in (removed {n} old faces)")


# --- EXT-07: Authentic wartime VVS all-black VISh-105SV propeller blades --------------------------

def propeller_all_black() -> None:
    """EXT-07: wartime 1944 Yak-9D VISh-105SV blades are satin black with zero chalk-white tips."""
    o = obj("PropellerBlades")
    black = next(i for i, m in enumerate(o.data.materials) if m.name == "prop_blade")
    for poly in o.data.polygons:
        poly.material_index = black
    _set_bsdf_color("prop_blade", (0.020, 0.021, 0.024), rough=0.38, metal=0.18)
    print("[yak9] EXT-07: VISh-105SV blades set to authentic wartime satin black")


# --- EXT-09 / R1-01: Rudder heel fairing, tailpost sweep, hinge closure & flush teardrop lamp ----

def rudder_heel_and_tail_lamp() -> None:
    """EXT-09/R1-01: eliminate drooping square FuselageRear tailpost tooth, close rudder/fin
    hinge daylight slits, fair rudder heel & replace protruding lamp with flush teardrop lens."""
    # 1. Sweep drooping lower FuselageRear tailpost (y in [-4.81, -4.55], z < -0.10) smoothly up
    #    from -0.235 at y=-4.55 through -0.184 at y=-4.68 (inside side_profile.toml [-4.68, -0.220+-0.04]!)
    #    to -0.145 at y=-4.80 so it flows seamlessly into Rudder's lower heel with ZERO hanging tooth!
    fr = obj("FuselageRear")
    lifted = 0
    with world_bmesh(fr) as bm:
        for v in bm.verts:
            p = v.co
            if p.y < -4.55 and p.z < -0.095:
                t_y = _smoothstep(-4.55, -4.805, p.y)
                z_floor = -0.238 + 0.093 * t_y
                if p.z < z_floor:
                    v.co.z = z_floor
                    lifted += 1

    # 2. Tuck Rudder leading edge smoothly forward inside FuselageRear tailpost & Fin shroud
    #    across the FULL height (z=-0.16..+1.55) so ZERO white daylight slits appear!
    rudder = obj("Rudder")
    with world_bmesh(rudder) as bm:
        for v in bm.verts:
            p = v.co
            if p.z < 0.08 and p.y > -4.87:
                # Lower rudder heel LE (starts at y=-4.814): pull smoothly forward +22 mm into tailpost!
                t_lo = _smoothstep(-4.87, -4.79, p.y)
                v.co.y += 0.022 * t_lo
            else:
                y_h = -4.765 + 0.112 * max(0.0, p.z + 0.10)
                if p.y > y_h - 0.045:
                    t_le = _smoothstep(y_h - 0.045, y_h + 0.005, p.y)
                    pull = 0.014 if p.z > 1.25 else 0.011
                    v.co.y += pull * t_le
            # Smoothly blend lower rudder heel corner
            if p.z < -0.08 and p.y > -4.98:
                wt = _smoothstep(-4.98, -4.80, p.y) * _smoothstep(-0.08, -0.155, p.z)
                v.co.z += 0.020 * wt

    # Replace protruding glowing toothpick RudderTailLamp with compact flush teardrop glass lens
    lamp_obj = bpy.data.objects.get("RudderTailLamp")
    if lamp_obj is not None:
        pts = [lamp_obj.matrix_world @ v.co for v in lamp_obj.data.vertices]
        cz = sum(p.z for p in pts) / max(len(pts), 1)
        cy = max(p.y for p in pts)  # forward face against rudder TE
        bm_l = bmesh.new()
        add_ball(bm_l, Vector((0.0, cy - 0.008, cz)), (0.009, 0.016, 0.011), 10, 8)
        tmp = new_object("RudderTailLamp_new", bm_l, "tail_lens", smooth_deg=45)
        tmp.data.transform(lamp_obj.matrix_world.inverted())
        lamp_obj.data = tmp.data
        bpy.data.objects.remove(tmp)
        _set_bsdf_color("tail_lens", (0.76, 0.78, 0.80), rough=0.14, metal=0.05)
    print(f"[yak9] EXT-09/R1-01: swept {lifted} tailpost tooth verts, sealed rudder hinge & built flush tail lamp")


# --- EXT-10: Slim clamped rear bulletproof glass & detailed RSI-4 radio in CanopyFrameLegacy ------

def rear_bay_authentic() -> None:
    """EXT-10: authentic slim bottom/top-clamped green rear armour glass & detailed RSI-4 radio."""
    o = obj("CanopyFrameLegacy")
    glass_idx = [i for i, m in enumerate(o.data.materials) if m.name == "glass"]
    with world_bmesh(o) as bm:
        old = [f for f in bm.faces if f.material_index in glass_idx]
        bmesh.ops.delete(bm, geom=old, context="FACES")

    c = rear_armour_corners()
    n = (c[1] - c[0]).cross(c[3] - c[0]).normalized()
    n = n if n.y < 0 else -n  # aft
    parts = []

    # Thick 64 mm green-tinted laminated rear bulletproof glass slab (no heavy 4-sided black box!)
    bm_g = bmesh.new()
    add_loft(bm_g, [c, [p + n * 0.052 for p in c]])
    parts.append(new_object("RearArmourSlab", bm_g, "glass", smooth_deg=18))

    # Authentic bottom clamping brackets + curved top crown clamp (matching sim_il2_yak9t_canopy_rear_radio.jpg)
    bm_cl = bmesh.new()
    (bl, br, tr, tl) = c
    mid_b = (bl + br) * 0.5 + n * 0.026
    mid_t = (tl + tr) * 0.5 + n * 0.026
    add_box(bm_cl, mid_b - Vector((0.0, 0.0, 0.008)), ((br.x - bl.x) * 0.92, 0.068, 0.018))
    add_box(bm_cl, mid_t + Vector((0.0, 0.0, 0.006)), ((tr.x - tl.x) * 0.80, 0.062, 0.016))
    for sx in (-0.095, 0.095):
        add_box(bm_cl, Vector((sx, mid_b.y, mid_b.z - 0.016)), (0.022, 0.072, 0.022))
    parts.append(new_object("RearArmourClamps", bm_cl, "interior", smooth_deg=25))

    # Rear radio equipment shelf
    foot = list(rear_foot_curve())
    bm_sh = bmesh.new()
    shelf = [
        bm_sh.verts.new((p.x * 0.97, -0.70 + (p.y + 0.70) * 0.985, 0.512 + 0.06 * max(0.0, (-1.05 - p.y) / 0.30)))
        for p in foot
    ]
    k = len(shelf)
    for i in range(k // 2):
        q = list(dict.fromkeys([shelf[i], shelf[i + 1], shelf[k - 2 - i], shelf[k - 1 - i]]))
        if len(q) > 2:
            f = bm_sh.faces.new(q)
            f.normal_update()
            if f.normal.z < 0:
                f.normal_flip()
    add_box(bm_sh, (0.0, -0.70, 0.40), (0.62, 0.012, 0.22))
    parts.append(new_object("RearShelf", bm_sh, "interior", smooth_deg=20))

    # Detailed RSI-4 transceiver + transmitter + shock frame behind glass (NOT a featureless black cube!)
    bm_rad = bmesh.new()
    add_box(bm_rad, (-0.055, -1.060, 0.562), (0.145, 0.145, 0.082))
    add_box(bm_rad, (0.082, -1.075, 0.556), (0.105, 0.130, 0.070))
    add_box(bm_rad, (0.0, -1.215, 0.556), (0.155, 0.075, 0.044))
    parts.append(new_object("RadioSetBody", bm_rad, "interior", smooth_deg=20))

    bm_rd = bmesh.new()
    add_box(bm_rd, (-0.055, -0.984, 0.562), (0.118, 0.010, 0.062))
    add_box(bm_rd, (0.082, -1.007, 0.556), (0.084, 0.010, 0.052))
    add_ball(bm_rd, Vector((-0.075, -0.978, 0.566)), (0.016, 0.008, 0.016), 10, 6)
    add_ball(bm_rd, Vector((0.065, -1.001, 0.558)), (0.014, 0.008, 0.014), 10, 6)
    parts.append(new_object("RadioSetFace", bm_rd, "cockpit_dark", smooth_deg=20))

    _merge_into("CanopyFrameLegacy", parts)
    print(f"[yak9] EXT-10: slim clamped rear armour glass + RSI-4 radio bay built (old glass={len(old)})")


# --- EXT-11 / R1-01 / R1-08: Seal flap/aileron daylight slits & flush upper flap nose -------------

def tighten_control_end_gaps() -> None:
    """EXT-11/R1-01/R1-08: seat flap & aileron end-caps flush inside wing rib walls (0 ortho daylight
    slits) and pull upper flap leading edge flush so no double-line crease shows from cockpit."""
    for name in ("FlapL", "FlapR", "AileronL", "AileronR"):
        o = obj(name)
        is_flap = name.startswith("Flap")
        with world_bmesh(o) as bm:
            xs = [v.co.x for v in bm.verts]
            x_lo, x_hi = min(xs), max(xs)
            # Seat outer 20 mm end-cap vertices 13.5 mm outward (~1 mm tucked inside wing cutout rib ->
            # ZERO white vertical daylight slits in 90 px/m top ortho silhouette!)
            for v in bm.verts:
                if v.co.x < x_lo + 0.020:
                    v.co.x -= 0.0135 * _smoothstep(x_lo + 0.020, x_lo, v.co.x)
                elif v.co.x > x_hi - 0.020:
                    v.co.x += 0.0135 * _smoothstep(x_hi - 0.020, x_hi, v.co.x)
            # R1-08: Flush upper flap leading-edge seam (removes double-line dark trench in cockpit-down view)
            if is_flap:
                # Flap hinge line sweeps linearly along |x| from y=-0.77 at |x|=0.60 to y=-0.44 at |x|=2.52
                for v in bm.verts:
                    ax = abs(v.co.x)
                    y_hinge = -0.772 + (ax - 0.60) * ((-0.442 - (-0.772)) / (2.52 - 0.60))
                    z_mid = -0.46 + (ax - 0.60) * 0.09
                    if v.co.y > y_hinge - 0.045 and v.co.z > z_mid:
                        v.co.y += 0.008 * _smoothstep(y_hinge - 0.045, y_hinge, v.co.y)
            bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-4)
    print("[yak9] EXT-11/R1-01/R1-08: flap & aileron end-slits sealed and upper flap hinge flushed")
