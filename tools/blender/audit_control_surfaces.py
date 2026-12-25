"""Audit the aileron geometry and runtime hinge of exported aircraft GLBs.

Usage:

    blender --background --python tools/blender/audit_control_surfaces.py -- \
        [--aircraft p38j,p51d-25] [--surface Aileron] [--json build/aileron-audit.json]

For the left surface of each aircraft (the right one is its mirror) the audit reports:

- ``overlay``: fraction of plan-view sample points inside the surface where static
  (non-moving) airframe skin lies within the surface's own thickness band. A value
  above ~0.05 means the wing was never cut: the surface is a shell laid over an
  intact wing, so the static trailing edge pokes through at neutral and stays behind
  as a duplicate when the surface deflects.
- ``hinge_bow_mm``: largest deviation of the surface's leading edge from the straight
  line through its root and tip leading edges. A rigid surface turns about one
  straight axis; a bowed leading edge dips into the wing at mid-span and lifts out at
  the ends when it deflects.
- ``axis_le_mm``: min/max distance of the runtime hinge axis (from
  ``FleetExteriorKinematicsModel.cs`` / ``SpitfireExteriorMotionModel.cs``) behind the
  leading edge, chordwise, over the span. Negative = axis in front of the surface
  (it swings out like a slotted flap); a wide min..max spread = axis skewed against
  the hinge line.
- ``axis_z_mm``: min/max vertical offset of the axis from the leading-edge nose
  centre (mid-thickness at the nose).
- ``te_step_mm``: trailing-edge step (chordwise) between the surface's root/tip and
  the static trailing edge just inboard/outboard of it.
- ``boundary``/``nonmanifold``: open or broken edges after welding.

The audit only reads GLBs; it never writes assets.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MOVING_PREFIXES = (
    "Aileron", "Flap", "Elevator", "Rudder", "Gear", "Propeller", "Prop", "Canopy",
    "Cockpit", "DiveFlap", "RadiatorFlap", "Wheel", "Blade", "Spinner", "Pilot",
)


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--aircraft", default="", help="comma-separated ids (default: all)")
    parser.add_argument("--surface", default="Aileron")
    parser.add_argument("--lod", default="lod0")
    parser.add_argument("--json", default="")
    return parser.parse_args(argv)


def runtime_hinges(surface: str = "Aileron") -> dict[str, tuple[Vector, Vector]]:
    """Left control-surface (axis, pivot) per aircraft id in Godot node-local space."""
    param_map = {
        "Aileron": ("aileronLeft", "AileronLeftAxis", False),
        "Elevator": ("elevatorLeft", "ElevatorLeftAxis", False),
        "Flap": ("flapLeft", "FlapLeftAxis", True),
    }
    if surface not in param_map:
        return {}
    fleet_param, spit_const, default_x = param_map[surface]
    out: dict[str, tuple[Vector, Vector]] = {}
    fleet = open(os.path.join(ROOT, "game/scripts/FleetExteriorKinematicsModel.cs")).read()
    wave3_path = os.path.join(ROOT, "game/scripts/FleetExteriorKinematicsModel.Wave3.cs")
    if os.path.exists(wave3_path):
        fleet += "\n" + open(wave3_path).read()
    profiles: dict[str, tuple[Vector, Vector]] = {}
    for m in re.finditer(r"KinematicsProfile (Profile\w+) = BuildProfile\((.*?)\);", fleet, re.S):
        h = re.search(rf"{fleet_param}:\s*H\(([^)]*)\)", m.group(2))
        if h:
            vals = [float(v.strip().rstrip("f")) for v in h.group(1).split(",")]
            axis = Vector(vals[:3]).normalized()
            pivot = Vector(vals[3:6]) if len(vals) >= 6 else Vector((0.0, 0.0, 0.0))
            profiles[m.group(1)] = (axis, pivot)
        elif default_x:
            profiles[m.group(1)] = (Vector((1.0, 0.0, 0.0)), Vector((0.0, 0.0, 0.0)))
    for m in re.finditer(r'"([\w-]+)" => (Profile\w+)', fleet):
        if m.group(2) in profiles:
            out[m.group(1)] = profiles[m.group(2)]
    spit = open(os.path.join(ROOT, "game/scripts/SpitfireExteriorMotionModel.cs")).read()
    a = re.search(rf"{spit_const} = new\(([^)]*)\)", spit)
    if a:
        vals = [float(v.strip().rstrip("f")) for v in a.group(1).split(",")]
        out["spitfire-mk9"] = (Vector(vals).normalized(), Vector((0.0, 0.0, 0.0)))
    return out


def g2b(v: Vector) -> Vector:
    """Godot (x right, y up, -z fwd) -> Blender (x right, y fwd, z up)."""
    return Vector((v.x, -v.z, v.y))


def world_bvh(objs: list[bpy.types.Object]) -> tuple[BVHTree | None, list[Vector]]:
    verts: list[Vector] = []
    polys: list[list[int]] = []
    dg = bpy.context.evaluated_depsgraph_get()
    for o in objs:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        base = len(verts)
        mw = o.matrix_world
        verts.extend(mw @ v.co for v in me.vertices)
        polys.extend([base + i for i in p.vertices] for p in me.polygons)
        ev.to_mesh_clear()
    if not polys:
        return None, verts
    return BVHTree.FromPolygons(verts, polys), verts


def ray_hits_z(bvh: BVHTree, x: float, y: float, z_top: float, z_bot: float) -> list[float]:
    hits: list[float] = []
    origin = Vector((x, y, z_top))
    down = Vector((0.0, 0.0, -1.0))
    for _ in range(32):
        loc, _n, _i, dist = bvh.ray_cast(origin, down, z_top - z_bot)
        if loc is None:
            break
        hits.append(loc.z)
        origin = loc + down * 1e-4
    return hits


def section_points(objs: list[bpy.types.Object], x: float) -> list[Vector]:
    pts: list[Vector] = []
    for o in objs:
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bm.transform(o.matrix_world)
        geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
        res = bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(x, 0, 0), plane_no=(1, 0, 0))
        pts.extend(v.co.copy() for v in res["geom_cut"] if isinstance(v, bmesh.types.BMVert))
        bm.free()
    return pts


def mesh_health(objs: list[bpy.types.Object]) -> tuple[int, int]:
    boundary = nonmanifold = 0
    for o in objs:
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        boundary += sum(1 for e in bm.edges if e.is_boundary)
        nonmanifold += sum(1 for e in bm.edges if not e.is_manifold and not e.is_boundary)
        bm.free()
    return boundary, nonmanifold


def audit(aircraft: str, glb: str, surface: str, hinge: tuple[Vector, Vector] | None) -> dict:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=glb)
    node = bpy.data.objects.get(f"{surface}L")
    if node is None:
        return {"aircraft": aircraft, "error": f"{surface}L missing"}
    moving = [node] + list(node.children_recursive)
    surf = [o for o in moving if o.type == "MESH"]
    if not surf:
        return {"aircraft": aircraft, "error": f"{surface}L has no mesh"}
    pts = [o.matrix_world @ v.co for o in surf for v in o.data.vertices]
    x_in = max(p.x for p in pts)   # left side: inboard = largest x (closest to 0)
    x_out = min(p.x for p in pts)
    span = x_in - x_out
    lo = Vector((x_out, min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((x_in, max(p.y for p in pts), max(p.z for p in pts)))
    static = [
        o for o in bpy.data.objects
        if o.type == "MESH" and o not in moving and not o.name.startswith(MOVING_PREFIXES)
        and not any(a.name.startswith(MOVING_PREFIXES) for a in _ancestors(o))
    ]
    static = [o for o in static if _bbox_overlaps(o, lo - Vector((0.3, 0.3, 0.3)), hi + Vector((0.3, 0.3, 0.3)))]
    sbvh, _ = world_bvh(static)
    abvh, _ = world_bvh(surf)

    stations = [x_in - span * (0.04 + 0.92 * k / 10) for k in range(11)]
    rows = []
    overlay_hits = overlay_samples = 0
    for x in stations:
        sec = section_points(surf, x)
        if len(sec) < 3:
            continue
        le = max(sec, key=lambda p: p.y)
        te = min(sec, key=lambda p: p.y)
        chord = le.y - te.y
        nose = [p for p in sec if p.y > le.y - 0.08 * chord - 0.005]
        nose_zc = 0.5 * (max(p.z for p in nose) + min(p.z for p in nose))
        rows.append({"x": x, "le_y": le.y, "te_y": te.y, "chord": chord, "nose_zc": nose_zc, "te_z": te.z})
        if sbvh is None:
            continue
        for f in (0.25, 0.4, 0.55, 0.7, 0.85):
            yy = le.y - f * chord
            az = ray_hits_z(abvh, x, yy, hi.z + 0.5, lo.z - 0.5)
            if len(az) < 2:
                continue
            band_hi, band_lo = max(az) + 0.012, min(az) - 0.012
            sz = ray_hits_z(sbvh, x, yy, hi.z + 0.5, lo.z - 0.5)
            overlay_samples += 1
            if any(band_lo <= z <= band_hi for z in sz):
                overlay_hits += 1

    result: dict = {"aircraft": aircraft, "span_m": round(span, 3)}
    if len(rows) >= 3:
        r0, r1 = rows[0], rows[-1]
        bow = 0.0
        for r in rows:
            t = (r["x"] - r0["x"]) / (r1["x"] - r0["x"])
            bow = max(bow, abs(r["le_y"] - (r0["le_y"] + t * (r1["le_y"] - r0["le_y"]))))
        result["hinge_bow_mm"] = round(bow * 1000)
        result["chord_root_tip_m"] = [round(r0["chord"], 3), round(r1["chord"], 3)]
    result["overlay"] = round(overlay_hits / overlay_samples, 3) if overlay_samples else None

    if hinge is not None and rows:
        axis_g, pivot_g = hinge
        axis = (node.matrix_world.to_3x3() @ g2b(axis_g)).normalized()
        pivot = node.matrix_world @ g2b(pivot_g)
        behind, dz = [], []
        for r in rows:
            # point on the axis at this station
            if abs(axis.x) < 1e-6:
                continue
            t = (r["x"] - pivot.x) / axis.x
            p = pivot + axis * t
            behind.append((r["le_y"] - p.y) * 1000)
            dz.append((p.z - r["nose_zc"]) * 1000)
        result["axis_le_mm"] = [round(min(behind)), round(max(behind))]
        result["axis_z_mm"] = [round(min(dz)), round(max(dz))]
        geo = Vector((rows[-1]["x"] - rows[0]["x"], rows[-1]["le_y"] - rows[0]["le_y"],
                      rows[-1]["nose_zc"] - rows[0]["nose_zc"])).normalized()
        result["axis_vs_le_deg"] = round(math.degrees(math.acos(min(1.0, abs(axis.dot(geo))))), 2)

    # Ideal hinge: straight line through the nose centres (nose radius behind the LE,
    # mid-thickness there), expressed like FleetExteriorKinematicsModel's H(axis, pivot).
    if len(rows) >= 3:
        cx, cy, cz = [], [], []
        for r in rows:
            x = r["x"]
            rad = 0.25 * r["chord"] * 0.2
            yc, zc = r["le_y"] - rad, r["nose_zc"]
            for _ in range(5):
                hits = ray_hits_z(abvh, x, r["le_y"] - rad, hi.z + 0.5, lo.z - 0.5)
                if len(hits) < 2:
                    break
                rad = 0.5 * (max(hits) - min(hits))
                yc, zc = r["le_y"] - rad, 0.5 * (max(hits) + min(hits))
            cx.append(x)
            cy.append(yc)
            cz.append(zc)
        n = len(cx)
        mx = sum(cx) / n
        sxx = sum((x - mx) ** 2 for x in cx)
        by = sum((x - mx) * (y - sum(cy) / n) for x, y in zip(cx, cy)) / sxx
        bz = sum((x - mx) * (z - sum(cz) / n) for x, z in zip(cx, cz)) / sxx
        xm = 0.5 * (x_in + x_out)
        p_w = Vector((xm, sum(cy) / n + by * (xm - mx), sum(cz) / n + bz * (xm - mx)))
        a_w = Vector((1.0, by, bz)).normalized()          # left side, +x = inboard
        inv = node.matrix_world.inverted()
        p_l = inv @ p_w
        a_l = (inv.to_3x3() @ a_w).normalized()
        a_g = (a_l.x, a_l.z, -a_l.y)
        p_g = (p_l.x, p_l.z, -p_l.y)
        result["suggest_H"] = [round(v, 4) for v in a_g] + [round(v, 3) for v in p_g]
        dev = max(abs(y - (sum(cy) / n + by * (x - mx))) for x, y in zip(cx, cy))
        result["suggest_resid_mm"] = round(dev * 1000)

    # Trailing-edge step to the static wing just beyond each end.
    if sbvh is not None and rows:
        steps = []
        for r, x in ((rows[0], x_in + 0.06), (rows[-1], x_out - 0.06)):
            sec = [p for p in section_points(static, x)
                   if abs(p.z - r["te_z"]) < 0.25 and r["te_y"] - 0.6 < p.y < r["le_y"] + 0.2]
            if sec:
                steps.append(round((min(p.y for p in sec) - r["te_y"]) * 1000))
            else:
                steps.append(None)
        result["te_step_mm"] = steps
    result["boundary"], result["nonmanifold"] = mesh_health(surf)
    result["verts"] = sum(len(o.data.vertices) for o in surf)
    return result


def _ancestors(o: bpy.types.Object):
    p = o.parent
    while p is not None:
        yield p
        p = p.parent


def _bbox_overlaps(o: bpy.types.Object, lo: Vector, hi: Vector) -> bool:
    corners = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return all(
        min(c[i] for c in corners) <= hi[i] and max(c[i] for c in corners) >= lo[i] for i in range(3)
    )


def main() -> None:
    args = parse_args()
    hinges = runtime_hinges(args.surface)
    base = os.path.join(ROOT, "game", "assets", "aircraft")
    ids = [a for a in args.aircraft.split(",") if a] or sorted(
        d for d in os.listdir(base)
        if os.path.exists(os.path.join(base, d, "model", f"{d}_{args.lod}.glb"))
    )
    results = []
    for aircraft in ids:
        glb = os.path.join(base, aircraft, "model", f"{aircraft}_{args.lod}.glb")
        res = audit(aircraft, glb, args.surface, hinges.get(aircraft))
        results.append(res)
        print("AUDIT " + json.dumps(res), flush=True)
    if args.json:
        os.makedirs(os.path.dirname(os.path.abspath(args.json)), exist_ok=True)
        with open(args.json, "w") as fh:
            json.dump(results, fh, indent=1)


if __name__ == "__main__":
    main()
