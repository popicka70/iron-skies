"""Build exterior 3D pilots (and visible 2nd crew) for 19 Iron Skies aircraft.

100% original procedural Blender geometry (Protected, ADR-0015, LICENSE-ASSETS.md).
Brings exterior pilot coverage to 54/54 shipped aircraft (alongside spitfire-mk9's
separate GLB and 34 embedded exterior pilots).

Anchors every pilot to exact `[pilot] eye_m` in `art/aircraft/<id>/cockpit_geometry.toml`,
validates BVH clearance against `<id>_lod0.glb`, saves `art/aircraft/<id>/<id>_pilot.blend`,
exports `<id>_pilot.glb` (<= 8,000 tris) and `<id>_pilot_lod1.glb` (<= 2,500 tris), and
renders 2-angle Workbench diagnostic PNGs under `~/.cache/iron-skies/pilot-review/`.

Usage:
    flock -w 1800 /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_fleet_pilots.py -- --all

    flock -w 1800 /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_fleet_pilots.py -- --aircraft a6m2 fokker-dr1
"""

from __future__ import annotations

import argparse
import math
import os
import sys
import tomllib
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from aircraft_common import (  # noqa: E402
    export_glb,
    join_meshes,
    new_collection,
    reset_scene,
    uv_unwrap_all,
)
from pilot_kit import CrewSpec, bake_vertex_ao, build_crew_parts  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
MAX_LOD0_TRIS = 8000
MAX_LOD1_TRIS = 2500
REVIEW_DIR = Path.home() / ".cache" / "iron-skies" / "pilot-review"


def _read_eye(aid: str) -> tuple[float, float, float]:
    cfg = ROOT / "art" / "aircraft" / aid / "cockpit_geometry.toml"
    data = tomllib.loads(cfg.read_text(encoding="utf-8"))
    ex, ey, ez = data["pilot"]["eye_m"]
    return (float(ex), float(ey), float(ez))


def _fleet_specs() -> dict[str, dict]:
    """Return exact per-aircraft crew specs anchored to cockpit_geometry.toml eye_m."""
    specs: dict[str, dict] = {}

    def add(aid: str, crew: list[CrewSpec], open_cockpit: bool, diag_dist: float = 1.65) -> None:
        specs[aid] = {
            "crew": crew,
            "open_cockpit": open_cockpit,
            "diag_dist": diag_dist,
        }

    # --- WW1 Central Powers (2, open cockpit) ---
    add("fokker-dr1", [
        CrewSpec("pilot", _read_eye("fokker-dr1"), "ww1_german",
                 scale=0.98, head_offset=(0.0, -0.02, -0.02),
                 shoulder_scale=0.92, arm_spread=0.88,
                 head_yaw_deg=10.0, scarf_trail=True, scarf_dir=-1.0,
                 open_cockpit=True, leg_scale=0.90),
    ], open_cockpit=True, diag_dist=1.55)

    add("albatros-dva", [
        CrewSpec("pilot", _read_eye("albatros-dva"), "ww1_german",
                 scale=1.00, head_offset=(0.0, -0.02, -0.02),
                 shoulder_scale=0.94, arm_spread=0.90,
                 head_yaw_deg=-9.0, scarf_trail=True, scarf_dir=1.0,
                 open_cockpit=True, leg_scale=0.92),
    ], open_cockpit=True, diag_dist=1.60)

    # --- WW1 Entente (3, open cockpit) ---
    add("nieuport-17", [
        CrewSpec("pilot", _read_eye("nieuport-17"), "ww1_entente_fr",
                 scale=0.98, head_offset=(0.0, -0.02, -0.02),
                 shoulder_scale=0.92, arm_spread=0.88,
                 head_yaw_deg=11.0, scarf_trail=True, scarf_dir=-1.0,
                 open_cockpit=True, leg_scale=0.90),
    ], open_cockpit=True, diag_dist=1.55)

    add("sopwith-camel", [
        CrewSpec("pilot", _read_eye("sopwith-camel"), "ww1_entente_uk",
                 scale=0.98, head_offset=(0.0, -0.02, -0.02),
                 shoulder_scale=0.88, arm_spread=0.80,
                 head_yaw_deg=9.0, scarf_trail=True, scarf_dir=1.0,
                 open_cockpit=True, leg_scale=0.86),
    ], open_cockpit=True, diag_dist=1.55)

    add("sopwith-triplane", [
        CrewSpec("pilot", _read_eye("sopwith-triplane"), "ww1_entente_uk",
                 scale=0.96, head_offset=(0.0, -0.02, -0.02),
                 shoulder_scale=0.90, arm_spread=0.86,
                 head_yaw_deg=-10.0, scarf_trail=True, scarf_dir=-1.0,
                 open_cockpit=True, leg_scale=0.88),
    ], open_cockpit=True, diag_dist=1.55)

    # --- WW2 Luftwaffe (8, enclosed) ---
    add("bf109-f2", [
        CrewSpec("pilot", _read_eye("bf109-f2"), "ww2_luftwaffe",
                 scale=0.86, head_offset=(0.0, 0.01, -0.015),
                 shoulder_scale=0.88, arm_spread=0.82,
                 head_yaw_deg=8.0, leg_scale=0.86),
    ], open_cockpit=False, diag_dist=1.50)

    add("bf109-g6", [
        CrewSpec("pilot", _read_eye("bf109-g6"), "ww2_luftwaffe",
                 scale=0.88, head_offset=(0.0, 0.01, -0.015),
                 shoulder_scale=0.90, arm_spread=0.84,
                 head_yaw_deg=-7.0, leg_scale=0.86),
    ], open_cockpit=False, diag_dist=1.50)

    add("bf109-k4", [
        CrewSpec("pilot", _read_eye("bf109-k4"), "ww2_luftwaffe",
                 scale=0.88, head_offset=(0.0, 0.01, -0.015),
                 shoulder_scale=0.90, arm_spread=0.84,
                 head_yaw_deg=9.0, leg_scale=0.88),
    ], open_cockpit=False, diag_dist=1.50)

    add("fw190-a8", [
        CrewSpec("pilot", _read_eye("fw190-a8"), "ww2_luftwaffe",
                 scale=0.94, head_offset=(0.0, -0.01, -0.012),
                 shoulder_scale=0.92, arm_spread=0.88,
                 head_yaw_deg=10.0, leg_scale=0.92),
    ], open_cockpit=False, diag_dist=1.60)

    add("fw190-d9", [
        CrewSpec("pilot", _read_eye("fw190-d9"), "ww2_luftwaffe",
                 scale=0.95, head_offset=(0.0, -0.01, -0.012),
                 shoulder_scale=0.92, arm_spread=0.88,
                 head_yaw_deg=-8.0, leg_scale=0.92),
    ], open_cockpit=False, diag_dist=1.60)

    add("hs129", [
        CrewSpec("pilot", _read_eye("hs129"), "ww2_luftwaffe",
                 scale=0.90, head_offset=(0.0, 0.0, -0.015),
                 shoulder_scale=0.88, arm_spread=0.84,
                 head_yaw_deg=6.0, leg_scale=0.88),
    ], open_cockpit=False, diag_dist=1.55)

    add("ju87d", [
        CrewSpec("pilot", _read_eye("ju87d"), "ww2_luftwaffe",
                 scale=0.96, head_offset=(0.0, -0.01, -0.015),
                 shoulder_scale=0.94, arm_spread=0.90,
                 head_yaw_deg=8.0, leg_scale=0.92),
        # Aft-facing rear gunner at gunners.json crew [-1.82, 0, -0.50] -> Blender (0, -1.82, +0.50)
        # Eye line ~0.22 m above torso anchor -> z = 0.72, canopy ceiling = 0.914 m at y = -1.82
        CrewSpec("gunner", (0.0, -1.82, 0.72), "ww2_luftwaffe",
                 scale=0.90, head_offset=(0.0, 0.05, -0.015),
                 yaw_deg=180.0, lean_deg=4.0,
                 shoulder_scale=0.90, arm_spread=0.86,
                 pose="gunner", head_yaw_deg=-10.0, leg_scale=0.82),
    ], open_cockpit=False, diag_dist=2.65)

    add("me262-a1a", [
        CrewSpec("pilot", _read_eye("me262-a1a"), "ww2_luftwaffe",
                 scale=0.85, head_offset=(0.0, -0.01, -0.018),
                 shoulder_scale=0.88, arm_spread=0.82,
                 head_yaw_deg=8.0, include_legs=True, leg_scale=0.72),
    ], open_cockpit=False, diag_dist=1.60)

    # --- WW2 Soviet VVS (3) ---
    add("po2", [
        CrewSpec("pilot", _read_eye("po2"), "ww2_vvs",
                 scale=0.96, head_offset=(0.0, -0.01, -0.02),
                 shoulder_scale=0.92, arm_spread=0.88,
                 fur_collar=True, scarf_trail=True, scarf_dir=-1.0,
                 oxygen_mask=False, open_cockpit=True,
                 head_yaw_deg=10.0, leg_scale=0.88),
        # Open tandem rear observer/gunner at gunners.json crew [-0.82, 0, -0.48] -> Blender (0, -0.82, 0.48)
        CrewSpec("gunner", (0.0, -0.82, 0.68), "ww2_vvs",
                 scale=0.94, head_offset=(0.0, -0.01, -0.01),
                 yaw_deg=165.0, lean_deg=6.0,
                 shoulder_scale=0.90, arm_spread=0.86,
                 pose="gunner", fur_collar=True, scarf_trail=True, scarf_dir=1.0,
                 oxygen_mask=False, open_cockpit=True,
                 head_yaw_deg=-12.0, leg_scale=0.84),
    ], open_cockpit=True, diag_dist=2.20)

    add("il4", [
        CrewSpec("pilot", _read_eye("il4"), "ww2_vvs",
                 scale=0.90, head_offset=(0.0, 0.0, -0.022),
                 shoulder_scale=0.94, arm_spread=0.90,
                 fur_collar=True, oxygen_mask=False,
                 head_yaw_deg=7.0, leg_scale=0.90),
    ], open_cockpit=False, diag_dist=1.75)

    add("tu2", [
        CrewSpec("pilot", _read_eye("tu2"), "ww2_vvs",
                 scale=0.95, head_offset=(0.0, 0.0, -0.015),
                 shoulder_scale=0.94, arm_spread=0.90,
                 fur_collar=False, oxygen_mask=True,
                 head_yaw_deg=-7.0, leg_scale=0.92),
    ], open_cockpit=False, diag_dist=1.80)

    # --- WW2 British RAF (1) ---
    w_eye = _read_eye("wellington-bx")
    add("wellington-bx", [
        # Pilot offset +0.05 inboard from -0.31 -> -0.26 for generous port glass clearance
        CrewSpec("pilot", w_eye, "ww2_raf",
                 scale=0.92, head_offset=(0.05, -0.02, -0.015),
                 shoulder_scale=0.88, arm_spread=0.82,
                 head_yaw_deg=8.0, leg_scale=0.88),
        # Co-pilot/observer on stbd side symmetrically under the wide CanopyHoodGlass
        CrewSpec("copilot", (abs(w_eye[0]), w_eye[1], w_eye[2]), "ww2_raf",
                 scale=0.92, head_offset=(-0.05, -0.02, -0.015),
                 shoulder_scale=0.88, arm_spread=0.82,
                 pose="observer", head_yaw_deg=-10.0, leg_scale=0.88),
    ], open_cockpit=False, diag_dist=2.10)

    # --- WW2 IJN (4) ---
    add("a6m2", [
        CrewSpec("pilot", _read_eye("a6m2"), "ww2_ijn",
                 scale=0.95, head_offset=(0.0, -0.01, -0.012),
                 shoulder_scale=0.90, arm_spread=0.84,
                 head_yaw_deg=11.0, fur_collar=True, oxygen_mask=False,
                 scarf_trail=False, leg_scale=0.90),
    ], open_cockpit=False, diag_dist=1.60)

    add("a6m5", [
        CrewSpec("pilot", _read_eye("a6m5"), "ww2_ijn",
                 scale=0.92, head_offset=(0.0, -0.01, -0.018),
                 shoulder_scale=0.88, arm_spread=0.82,
                 head_yaw_deg=10.0, fur_collar=True, oxygen_mask=False,
                 scarf_trail=False, leg_scale=0.88),
    ], open_cockpit=False, diag_dist=1.60)

    add("d3a1", [
        CrewSpec("pilot", _read_eye("d3a1"), "ww2_ijn",
                 scale=0.90, head_offset=(0.0, -0.01, -0.028),
                 shoulder_scale=0.86, arm_spread=0.80,
                 head_yaw_deg=8.0, fur_collar=True, oxygen_mask=False,
                 scarf_trail=False, leg_scale=0.86),
        # Aft-facing rear observer/gunner at gunners.json crew [-1.26, 0, -0.52] -> Blender (0, -1.26, +0.52)
        CrewSpec("gunner", (0.0, -1.26, 0.69), "ww2_ijn",
                 scale=0.85, head_offset=(0.0, 0.04, -0.032),
                 yaw_deg=180.0, lean_deg=4.0,
                 shoulder_scale=0.84, arm_spread=0.78,
                 pose="gunner", head_yaw_deg=-10.0, fur_collar=True,
                 oxygen_mask=False, scarf_trail=False, leg_scale=0.78),
    ], open_cockpit=False, diag_dist=2.55)

    g4_eye = _read_eye("g4m1")
    add("g4m1", [
        CrewSpec("pilot", g4_eye, "ww2_ijn",
                 scale=0.95, head_offset=(0.01, -0.02, -0.015),
                 shoulder_scale=0.92, arm_spread=0.86,
                 head_yaw_deg=8.0, fur_collar=True, oxygen_mask=False,
                 scarf_trail=False, leg_scale=0.90),
        CrewSpec("copilot", (0.36, g4_eye[1], g4_eye[2]), "ww2_ijn",
                 scale=0.94, head_offset=(-0.01, -0.02, -0.015),
                 shoulder_scale=0.90, arm_spread=0.84,
                 pose="observer", head_yaw_deg=-10.0, fur_collar=True,
                 oxygen_mask=False, scarf_trail=False, leg_scale=0.90),
    ], open_cockpit=False, diag_dist=2.65)

    # --- WW2 IJA (1) ---
    add("ki43", [
        CrewSpec("pilot", _read_eye("ki43"), "ww2_ijn",
                 scale=0.86, head_offset=(0.0, -0.01, -0.024),
                 shoulder_scale=0.80, arm_spread=0.76,
                 head_yaw_deg=9.0, fur_collar=True, oxygen_mask=False,
                 scarf_trail=False, leg_scale=0.84),
    ], open_cockpit=False, diag_dist=1.55)

    # --- WW2 Luftwaffe Heavy Bomber (1, replacing pilot + observer cylinder stubs) ---
    h_eye = _read_eye("he177")
    add("he177", [
        CrewSpec("pilot", h_eye, "ww2_luftwaffe",
                 scale=0.98, head_offset=(0.02, -0.02, -0.010),
                 shoulder_scale=0.94, arm_spread=0.90,
                 head_yaw_deg=8.0, leg_scale=0.90),
        CrewSpec("observer", (0.34, h_eye[1], h_eye[2]), "ww2_luftwaffe",
                 scale=0.96, head_offset=(-0.04, -0.05, -0.015),
                 shoulder_scale=0.92, arm_spread=0.86,
                 pose="observer", head_yaw_deg=-12.0, leg_scale=0.90),
    ], open_cockpit=False, diag_dist=2.30)

    # --- WW2 Regia Aeronautica (3) ---
    add("cr42", [
        CrewSpec("pilot", _read_eye("cr42"), "ww2_luftwaffe",
                 scale=0.94, head_offset=(0.0, -0.02, -0.015),
                 shoulder_scale=0.90, arm_spread=0.84,
                 head_yaw_deg=9.0, scarf_trail=True, scarf_dir=-1.0,
                 fur_collar=True, oxygen_mask=False,
                 open_cockpit=True, leg_scale=0.88),
    ], open_cockpit=True, diag_dist=1.55)

    add("mc202", [
        CrewSpec("pilot", _read_eye("mc202"), "ww2_luftwaffe",
                 scale=0.90, head_offset=(0.0, -0.01, -0.015),
                 shoulder_scale=0.90, arm_spread=0.84,
                 head_yaw_deg=8.0, leg_scale=0.88),
    ], open_cockpit=False, diag_dist=1.55)

    sm_eye = _read_eye("sm79")
    add("sm79", [
        CrewSpec("pilot", sm_eye, "ww2_luftwaffe",
                 scale=0.80, head_offset=(+0.025, -0.02, -0.030),
                 shoulder_scale=0.76, arm_spread=0.70,
                 head_yaw_deg=7.0, leg_scale=0.76),
        CrewSpec("copilot", (-sm_eye[0], sm_eye[1], sm_eye[2]), "ww2_luftwaffe",
                 scale=0.80, head_offset=(-0.025, -0.02, -0.030),
                 shoulder_scale=0.76, arm_spread=0.70,
                 pose="observer", head_yaw_deg=-9.0, leg_scale=0.76),
    ], open_cockpit=False, diag_dist=2.20)

    return specs


# ---------------------------------------------------------------------------
# BVH Clearance Check against <id>_lod0.glb
# ---------------------------------------------------------------------------


def _build_bvh(objs: list[bpy.types.Object]) -> BVHTree | None:
    verts = []
    tris = []
    off = 0
    for o in objs:
        o.data.calc_loop_triangles()
        mw = o.matrix_world
        verts.extend([mw @ v.co for v in o.data.vertices])
        tris.extend([(t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off) for t in o.data.loop_triangles])
        off += len(o.data.vertices)
    return BVHTree.FromPolygons(verts, tris, all_triangles=True) if tris else None


def verify_clearance(
    aid: str,
    pilot_obj: bpy.types.Object,
    lod0_glb: Path,
    open_cockpit: bool,
    crew_specs: list[CrewSpec],
) -> dict:
    tmp_scene = bpy.data.scenes.new("ClearanceCheck")
    prev_scene = bpy.context.window.scene
    bpy.context.window.scene = tmp_scene
    bpy.ops.import_scene.gltf(filepath=str(lod0_glb))

    fuse_objs = [
        o for o in tmp_scene.objects
        if o.type == "MESH" and any(k in o.name for k in ("FuselageFront", "FuselageCenter", "FuselageRear"))
    ]
    can_objs = [
        o for o in tmp_scene.objects
        if o.type == "MESH"
        and any(k in o.name for k in ("Canopy", "Windscreen", "RearCanopy"))
        and "Legacy" not in o.name
        and "Kopf" not in o.name
    ]
    fbvh = _build_bvh(fuse_objs)
    cbvh = _build_bvh(can_objs)
    abvh = _build_bvh(fuse_objs + can_objs)

    pts = [pilot_obj.matrix_world @ v.co for v in pilot_obj.data.vertices]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))

    issues: list[str] = []
    min_crown_mm = 999.0
    min_lat_mm = 999.0
    outside_head_verts = 0
    outside_side_verts = 0
    belly_poke_verts = 0

    # Check per-crew-anchor rays and bounding sanity
    for cspec in crew_specs:
        anchor = Vector(cspec.eye_m) + Vector(cspec.head_offset)
        # Subset of vertices belonging to this crew member (nearest anchor in XY)
        cpts = [
            pt for pt in pts
            if min(range(len(crew_specs)), key=lambda i: (Vector(crew_specs[i].eye_m) + Vector(crew_specs[i].head_offset) - pt).xy.length) == crew_specs.index(cspec)
        ]
        if not cpts:
            continue

        head_pts = [pt for pt in cpts if pt.z > anchor.z - 0.04]
        if not open_cockpit:
            # Enclosed canopy: straight +Z ray from every head/helmet vertex MUST hit canopy/fuselage above it!
            for pt in head_pts:
                loc, nrm, _, dist = abvh.ray_cast(pt, Vector((0, 0, 1)), 1.2)
                if loc is None:
                    outside_head_verts += 1
                    continue
                min_crown_mm = min(min_crown_mm, dist * 1000.0)
                if dist < 0.008:
                    outside_head_verts += 1
                # Also check lateral rays inside canopy for head vertices
                for dx in (-1.0, 1.0):
                    lloc, _, _, ldist = abvh.ray_cast(pt, Vector((dx, 0, 0)), 2.0)
                    if lloc is None:
                        outside_side_verts += 1
                    else:
                        min_lat_mm = min(min_lat_mm, ldist * 1000.0)
                        if ldist < 0.006:
                            outside_side_verts += 1
            # Upper body/arms lateral check against enclosure
            for pt in cpts:
                if pt.z <= anchor.z - 0.04 and pt.z >= anchor.z - 0.45:
                    for dx in (-1.0, 1.0):
                        lloc, _, _, ldist = abvh.ray_cast(pt, Vector((dx, 0, 0)), 2.0)
                        if lloc is not None:
                            min_lat_mm = min(min_lat_mm, ldist * 1000.0)
                            # Check if pt lies just outside a thin fuselage side wall by comparing nearest point normal
                            near_loc, near_nrm, _, near_d = abvh.find_nearest(pt)
                            if near_loc is not None and near_d < 0.03 and (pt - near_loc).dot(near_nrm) > 0.004:
                                outside_side_verts += 1
        else:
            # Open cockpit: check vertices below cockpit rim (z < anchor.z - 0.25) stay inside fuselage side walls
            # Find rim Z from fuselage directly beneath shoulders at x = +-0.02
            for pt in cpts:
                if pt.z < anchor.z - 0.25:
                    hit_l, _, _, dl = fbvh.ray_cast(pt, Vector((-1, 0, 0)), 1.0)
                    hit_r, _, _, dr = fbvh.ray_cast(pt, Vector((+1, 0, 0)), 1.0)
                    if hit_l is None or hit_r is None:
                        # Might be inside cockpit opening edge; verify nearest wall normal
                        nl, nn, _, nd = fbvh.find_nearest(pt)
                        if nl is not None and (pt - nl).dot(nn) > 0.005:
                            outside_side_verts += 1
                    else:
                        min_lat_mm = min(min_lat_mm, dl * 1000.0, dr * 1000.0)

        # Belly poke check (for all aircraft that have a bottom hull directly below)
        low_z_pt = min(cpts, key=lambda v: v.z)
        if fbvh is not None:
            bhit, _, _, bdist = fbvh.ray_cast(low_z_pt, Vector((0, 0, -1)), 2.5)
            # Only flag if ray hits upward-facing outside hull? Check anchor down ray first:
            ahit, _, _, _ = fbvh.ray_cast(anchor, Vector((0, 0, -1)), 2.5)
            if ahit is not None and bhit is None:
                belly_poke_verts += 1

    bpy.context.window.scene = prev_scene
    bpy.data.scenes.remove(tmp_scene)

    stats = {
        "bounds_lo": [round(v, 3) for v in lo],
        "bounds_hi": [round(v, 3) for v in hi],
        "min_crown_mm": round(min_crown_mm, 1),
        "min_lat_mm": round(min_lat_mm, 1),
        "outside_head_verts": outside_head_verts,
        "outside_side_verts": outside_side_verts,
        "belly_poke_verts": belly_poke_verts,
    }
    print(f"[pilot:{aid}] clearance={stats}")
    if outside_head_verts > 0 or outside_side_verts > 0 or belly_poke_verts > 0:
        issues.append(f"{aid}: clearance failure {stats}")
    return {"stats": stats, "issues": issues}


# ---------------------------------------------------------------------------
# 2-Angle Workbench Diagnostic Renders (port 3/4 + stbd 3/4)
# ---------------------------------------------------------------------------


def render_diagnostics(
    aid: str,
    lod0_glb: Path,
    crew_specs: list[CrewSpec],
    diag_dist: float,
    out_dir: Path,
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(lod0_glb))
    imported = list(set(bpy.data.objects) - before)

    # Hide/tint glazing, legacy stubs, and biplane upper wings/cabane struts so crew is 100% inspectable
    for obj in imported:
        low = obj.name.lower()
        if any(k in low for k in ("canopy", "glass", "kopfpanzer")) and "frame" not in low:
            obj.hide_render = True
        if "legacy" in low and aid in ("a6m2", "a6m5", "he177", "g4m1"):
            obj.hide_render = True
        if "canopyhoodframe" in low or "rearcanopyframe" in low:
            obj.hide_render = True
        if aid in ("cr42", "fokker-dr1", "albatros-dva", "nieuport-17", "sopwith-camel", "sopwith-triplane", "po2") and (
            "exteriorstatic" in low or "upperwing" in low or "cabane" in low or "wing" in low or "strut" in low
        ):
            obj.hide_render = True

    centers = [Vector(c.eye_m) + Vector(c.head_offset) for c in crew_specs]
    tgt = sum(centers, Vector()) / len(centers) + Vector((0.0, 0.0, -0.14))

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = 640
    scene.render.resolution_y = 420
    scene.render.image_settings.file_format = "PNG"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.display.shading.show_shadows = True
    scene.display.shading.show_cavity = True

    cam_data = bpy.data.cameras.new("DiagCam")
    cam_data.lens = 52.0
    cam = bpy.data.objects.new("DiagCam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    views = [
        (f"{aid}_port.png", tgt + Vector((-diag_dist * 0.72, diag_dist * 0.56, diag_dist * 0.28))),
        (f"{aid}_stbd.png", tgt + Vector((+diag_dist * 0.72, diag_dist * 0.56, diag_dist * 0.28))),
    ]
    for fname, loc in views:
        cam.location = loc
        cam.rotation_euler = (tgt - loc).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(out_dir / fname)
        bpy.ops.render.render(write_still=True)

    bpy.data.objects.remove(cam, do_unlink=True)
    for obj in imported:
        if obj.name in bpy.data.objects:
            bpy.data.objects.remove(obj, do_unlink=True)


def build_one(aid: str, cfg: dict, do_render: bool) -> dict:
    crew_specs: list[CrewSpec] = cfg["crew"]
    open_cockpit: bool = cfg["open_cockpit"]
    diag_dist: float = cfg["diag_dist"]
    seg_scale = 0.72 if len(crew_specs) >= 2 else 0.96

    source_dir = ROOT / "art" / "aircraft" / aid
    model_dir = ROOT / "game" / "assets" / "aircraft" / aid / "model"
    lod0_glb = model_dir / f"{aid}_lod0.glb"

    reset_scene()
    col = new_collection("PILOT")
    parts = []
    for idx, cspec in enumerate(crew_specs):
        tag = f"Crew{idx}_{cspec.role.capitalize()}"
        parts.extend(build_crew_parts(cspec, col, seg_scale=seg_scale, tag=tag))

    pilot = join_meshes("Pilot", parts, col)
    pilot.data.name = "Pilot"
    # Clear any modifier created by join_meshes (e.g. EdgeSplit) before UV/AO/export.
    bpy.context.view_layer.objects.active = pilot
    for m in list(pilot.modifiers):
        bpy.ops.object.modifier_apply(modifier=m.name)
    pilot.data.validate(verbose=False)
    uv_unwrap_all([pilot])
    bake_vertex_ao(pilot)

    pilot.data.calc_loop_triangles()
    lod0_tris = len(pilot.data.loop_triangles)
    if lod0_tris > MAX_LOD0_TRIS:
        mod0 = pilot.modifiers.new("PilotLod0Cap", "DECIMATE")
        mod0.ratio = (MAX_LOD0_TRIS - 120) / max(1, lod0_tris)
        mod0.use_collapse_triangulate = True
        bpy.context.view_layer.objects.active = pilot
        bpy.ops.object.modifier_apply(modifier=mod0.name)
        pilot.data.validate(verbose=False)
        pilot.data.calc_loop_triangles()
        lod0_tris = len(pilot.data.loop_triangles)

    print(f"[pilot:{aid}] crew={len(crew_specs)} LOD0 tris={lod0_tris} (budget <= {MAX_LOD0_TRIS})")
    clr = verify_clearance(aid, pilot, lod0_glb, open_cockpit, crew_specs)

    bpy.context.scene["aircraft_id"] = aid
    bpy.context.scene["asset_role"] = "exterior_pilot"
    bpy.context.preferences.filepaths.save_version = 0
    blend_path = source_dir / f"{aid}_pilot.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))

    out_lod0 = model_dir / f"{aid}_pilot.glb"
    export_glb(str(out_lod0), [pilot])

    if do_render:
        render_diagnostics(aid, lod0_glb, crew_specs, diag_dist, REVIEW_DIR)

    mod1 = pilot.modifiers.new("PilotLod1", "DECIMATE")
    mod1.ratio = min(0.38, (MAX_LOD1_TRIS - 180) / max(1, lod0_tris))
    mod1.use_collapse_triangulate = True
    bpy.context.view_layer.objects.active = pilot
    bpy.ops.object.modifier_apply(modifier=mod1.name)
    pilot.data.validate(verbose=False)
    pilot.data.calc_loop_triangles()
    lod1_tris = len(pilot.data.loop_triangles)
    out_lod1 = model_dir / f"{aid}_pilot_lod1.glb"
    export_glb(str(out_lod1), [pilot])
    print(
        f"[pilot:{aid}] wrote {out_lod0.name} ({lod0_tris} tris, {out_lod0.stat().st_size // 1024} KB), "
        f"{out_lod1.name} ({lod1_tris} tris, {out_lod1.stat().st_size // 1024} KB)"
    )

    issues = list(clr["issues"])
    if lod0_tris > MAX_LOD0_TRIS:
        issues.append(f"{aid}: LOD0 tris {lod0_tris} > {MAX_LOD0_TRIS}")
    if lod1_tris > MAX_LOD1_TRIS:
        issues.append(f"{aid}: LOD1 tris {lod1_tris} > {MAX_LOD1_TRIS}")
    return {
        "aircraft": aid,
        "crew_count": len(crew_specs),
        "lod0_tris": lod0_tris,
        "lod1_tris": lod1_tris,
        "clearance": clr["stats"],
        "issues": issues,
    }


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--aircraft", nargs="+", default=[])
    parser.add_argument("--no-render", action="store_true")
    args = parser.parse_args(argv)

    specs = _fleet_specs()
    targets = list(specs.keys()) if args.all else args.aircraft
    if not targets:
        raise SystemExit("Pass --all or --aircraft <id>...")

    results = []
    all_issues = []
    for aid in targets:
        if aid not in specs:
            raise SystemExit(f"Unknown pilot target: {aid}")
        res = build_one(aid, specs[aid], do_render=not args.no_render)
        results.append(res)
        all_issues.extend(res["issues"])

    print("\n=== FLEET PILOT SUMMARY ===")
    for r in results:
        c = r["clearance"]
        print(
            f"  {r['aircraft']:16s} crew={r['crew_count']} lod0={r['lod0_tris']:4d} lod1={r['lod1_tris']:4d} "
            f"crown={c['min_crown_mm']:5.1f}mm lat={c['min_lat_mm']:5.1f}mm "
            f"outH={c['outside_head_verts']} outS={c['outside_side_verts']} belly={c['belly_poke_verts']}"
        )
    if all_issues:
        print("\n=== CLEARANCE / BUDGET ISSUES ===")
        for iss in all_issues:
            print("  ISSUE:", iss)
        # Write summary JSON even if issues exist so caller can tune specs cleanly
    import json
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    (REVIEW_DIR / "summary.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
