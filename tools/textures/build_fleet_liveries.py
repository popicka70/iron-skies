#!/usr/bin/env python3
"""Generate geometry-verified modular 3-layer livery.json manifests for all 52 aircraft (Specs 0179 & 0180 / ADR-0073).

Protected project-original generator (ADR-0015). All rights reserved — never label CC BY.

For the 3 Bf 109 variants (`bf109-f2`, `bf109-g6`, `bf109-k4`), preserves their handcrafted
placements and 12 bespoke 2048x2048 BC7 camouflage PNGs while appending the `original-baked`
option so all 47 aircraft share identical UX.

For the 44 remaining aircraft, measures exact aircraft-root Godot coordinates directly from each
aircraft's `model/<id>_lod0.glb` triangle vertices and `damage.json` hit volumes, handling:
  - Single-fin fighters, dive bombers, jets, and biplanes
  - Twin-fin bombers & heavy fighters (`b24j`, `b25j`, `bf110-g4`, `halifax-b3`, `lancaster-b1`,
    `p38j`, `pe2`, `tu2`)
  - Twin-boom fuselage projection (`p38j`)
  - Tailless flying wing (`ho229-v3`, wing markings only)
  - Multi-engine nacelle clearance so wing roundels/stars never overlap engine cowlings
  - Swept-wing local chord centering (`me262-a1a`, `ho229-v3`, `me163-b1a`, `c47`, `il2m3`)
"""

from __future__ import annotations

import json
import math
import pathlib
import struct
import sys
from typing import Any

import numpy as np

_THIS_DIR = pathlib.Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

from fleet_livery_camos import (
    IJA_FIGHTER_CAMOS,
    IJN_FIGHTER_CAMOS,
    ITALIAN_FIGHTER_CAMOS,
    LUFTWAFFE_CAMOS,
    RAF_BOMBER_CAMOS,
    RAF_FIGHTER_CAMOS,
    USAAF_BOMBER_CAMOS,
    USAAF_FIGHTER_CAMOS,
    VVS_CAMOS,
    WW1_CENTRAL_CAMOS,
    WW1_ENTENTE_CAMOS,
    original_baked_entry,
)
from fleet_livery_rules import HISTORICAL_RULES, apply_historical_metadata

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
AIRCRAFT_ROOT = REPO_ROOT / "game" / "assets" / "aircraft"

BF109_IDS = {"bf109-f2", "bf109-g6", "bf109-k4"}


# ---------------------------------------------------------------------------
# Per-aircraft family & default selection registry (all 49 non-Bf 109 models)
# ---------------------------------------------------------------------------

AIRCRAFT_PROFILES: dict[str, tuple[list[dict[str, Any]], str, str, str]] = {
    # WW1 Central Powers (2)
    "fokker-dr1":       (WW1_CENTRAL_CAMOS, "ww1-richthofen-crimson", "ww1-german-1917", "none"),
    "albatros-dva":     (WW1_CENTRAL_CAMOS, "ww1-albatros-plywood-mauve", "ww1-german-1917", "none"),
    # WW1 Entente (3)
    "nieuport-17":      (WW1_ENTENTE_CAMOS, "ww1-nieuport-aluminum-dope", "ww1-french-1916", "none"),
    "sopwith-triplane": (WW1_ENTENTE_CAMOS, "ww1-rfc-pc10-linen", "ww1-rfc-1917", "none"),
    "sopwith-camel":    (WW1_ENTENTE_CAMOS, "ww1-rfc-pc10-linen", "ww1-rfc-1917", "none"),
    # RAF Fighters (7)
    "spitfire-mk2a":  (RAF_FIGHTER_CAMOS, "raf-bob-temperate", "raf-1940", "raf-zd-b"),
    "spitfire-mk9":   (RAF_FIGHTER_CAMOS, "raf-day-fighter", "raf-1944", "raf-du-n-cz312"),
    "spitfire-mk14":  (RAF_FIGHTER_CAMOS, "raf-day-fighter-dday", "raf-1944", "raf-je-j"),
    "hurricane-mk2b": (RAF_FIGHTER_CAMOS, "raf-bob-temperate", "raf-1940", "raf-rf-d-pl303"),
    "typhoon-1b":     (RAF_FIGHTER_CAMOS, "raf-day-fighter-dday", "raf-1944", "raf-je-j"),
    "tempest-v":      (RAF_FIGHTER_CAMOS, "raf-day-fighter", "raf-1944", "raf-je-j"),
    "mosquito-fb6":   (RAF_FIGHTER_CAMOS, "raf-day-fighter", "raf-1944", "raf-eg-f"),
    # RAF Bombers (3)
    "lancaster-b1":   (RAF_BOMBER_CAMOS, "raf-night-bomber", "raf-1944", "raf-po-s-bomber"),
    "halifax-b3":     (RAF_BOMBER_CAMOS, "raf-night-bomber", "raf-1944", "raf-po-s-bomber"),
    "wellington-bx":  (RAF_BOMBER_CAMOS, "raf-night-bomber", "raf-1944", "raf-po-s-bomber"),
    # USAAF Fighters (5)
    "p51d-25":        (USAAF_FIGHTER_CAMOS, "usaaf-nmf-standard", "usaaf-1944", "usaaf-g4-c"),
    "p47d-25":        (USAAF_FIGHTER_CAMOS, "usaaf-nmf-standard", "usaaf-1944", "usaaf-hv-a"),
    "p47b":           (USAAF_FIGHTER_CAMOS, "usaaf-olive-drab", "usaaf-1942", "usaaf-hv-a"),
    "p38j":           (USAAF_FIGHTER_CAMOS, "usaaf-nmf-standard", "usaaf-1944", "usaaf-ki-s"),
    "p39q":           (USAAF_FIGHTER_CAMOS, "usaaf-olive-drab", "usaaf-1944", "usaaf-vf-t"),
    # USAAF Bombers & Transport (6)
    "b17g":           (USAAF_BOMBER_CAMOS, "usaaf-nmf-standard", "usaaf-1944", "usaaf-lg-w-bomber"),
    "b24j":           (USAAF_BOMBER_CAMOS, "usaaf-nmf-standard", "usaaf-1944", "usaaf-lg-w-bomber"),
    "b25j":           (USAAF_BOMBER_CAMOS, "usaaf-olive-drab", "usaaf-1944", "usaaf-lg-w-bomber"),
    "b26b":           (USAAF_BOMBER_CAMOS, "usaaf-od-dday", "usaaf-1944", "usaaf-lg-w-bomber"),
    "a20g":           (USAAF_BOMBER_CAMOS, "usaaf-olive-drab", "usaaf-1944", "usaaf-lg-w-bomber"),
    "c47":            (USAAF_BOMBER_CAMOS, "usaaf-od-dday", "usaaf-1944", "usaaf-lg-w-bomber"),
    # Luftwaffe (12 remaining besides Bf 109 F-2 / G-6 / K-4)
    "fw190-a8":       (LUFTWAFFE_CAMOS, "lw-rlm-74-75-76", "luftwaffe-1944", "lw-black-1-i"),
    "fw190-d9":       (LUFTWAFFE_CAMOS, "lw-rlm-81-82-76", "luftwaffe-1944", "lw-red-4-rv"),
    "bf110-g4":       (LUFTWAFFE_CAMOS, "lw-nachtjaeger-squiggle", "luftwaffe-1944", "lw-bomber-a1-af"),
    "me262-a1a":      (LUFTWAFFE_CAMOS, "lw-rlm-81-82-76", "luftwaffe-1944", "lw-white-1"),
    "me163-b1a":      (LUFTWAFFE_CAMOS, "lw-rlm-81-82-76", "luftwaffe-1944", "lw-white-1"),
    "ho229-v3":       (LUFTWAFFE_CAMOS, "lw-rlm-81-82-76", "luftwaffe-1944", "none"),
    "ju87d":          (LUFTWAFFE_CAMOS, "lw-rlm-70-71-65", "luftwaffe-1941", "lw-bomber-a1-af"),
    "hs129":          (LUFTWAFFE_CAMOS, "lw-rlm-70-71-65", "luftwaffe-1944", "lw-bomber-a1-af"),
    "ju88-a4":        (LUFTWAFFE_CAMOS, "lw-rlm-70-71-65", "luftwaffe-1941", "lw-bomber-a1-af"),
    "he111-h16":      (LUFTWAFFE_CAMOS, "lw-rlm-70-71-65", "luftwaffe-1941", "lw-bomber-a1-af"),
    "he177":          (LUFTWAFFE_CAMOS, "lw-maritime-72-73", "luftwaffe-1944", "lw-bomber-f8-ap"),
    "ar234-b2":       (LUFTWAFFE_CAMOS, "lw-rlm-81-82-76", "luftwaffe-1944", "lw-bomber-a1-af"),
    "ju52-3m":        (LUFTWAFFE_CAMOS, "lw-rlm-70-71-65", "luftwaffe-1941", "lw-bomber-a1-af"),
    # Soviet VVS (11)
    "yak1":           (VVS_CAMOS, "vvs-amt4-6-green-black", "vvs-1941", "vvs-white-14"),
    "yak3":           (VVS_CAMOS, "vvs-amt11-12-grey", "vvs-1943", "vvs-white-14"),
    "yak9":           (VVS_CAMOS, "vvs-amt11-12-grey", "vvs-1943", "vvs-white-14"),
    "la5fn":          (VVS_CAMOS, "vvs-amt11-12-grey", "vvs-1943", "vvs-white-14"),
    "la7":            (VVS_CAMOS, "vvs-amt11-12-grey", "vvs-1943", "vvs-red-01"),
    "i16":            (VVS_CAMOS, "vvs-a24m-solid-green", "vvs-1941", "vvs-white-14"),
    "il2m3":          (VVS_CAMOS, "vvs-nkap-3tone", "vvs-1943", "vvs-white-27"),
    "pe2":            (VVS_CAMOS, "vvs-amt4-6-green-black", "vvs-1943", "vvs-white-27"),
    "tu2":            (VVS_CAMOS, "vvs-amt4-6-green-black", "vvs-1943", "vvs-white-27"),
    "il4":            (VVS_CAMOS, "vvs-amt4-6-green-black", "vvs-1943", "vvs-white-27"),
    "po2":            (VVS_CAMOS, "vvs-night-witch", "vvs-1943", "vvs-white-27"),
    # Imperial Japanese Navy Air Service (4)
    "a6m2":           (IJN_FIGHTER_CAMOS, "ijn-j3-ameiro", "ijn-1941", "ijn-ai-101"),
    "a6m5":           (IJN_FIGHTER_CAMOS, "original-baked", "ijn-1943", "ijn-v-103"),
    "d3a1":           (IJN_FIGHTER_CAMOS, "ijn-j3-ameiro", "ijn-1941", "ijn-ai-208"),
    "g4m1":           (IJN_FIGHTER_CAMOS, "ijn-d2-mitsubishi-green", "ijn-1941", "ijn-k-310"),
    # Imperial Japanese Army Air Service (1)
    "ki43":           (IJA_FIGHTER_CAMOS, "original-baked", "ija-1942", "ija-64-sentai-1"),
    # Regia Aeronautica / ANR / ICBAF (3)
    "cr42":           (ITALIAN_FIGHTER_CAMOS, "original-baked", "ra-1940", "ra-90-4"),
    "mc202":          (ITALIAN_FIGHTER_CAMOS, "original-baked", "ra-1940", "ra-90-4"),
    "sm79":           (ITALIAN_FIGHTER_CAMOS, "original-baked", "ra-1940", "ra-278-1"),
}


# ---------------------------------------------------------------------------
# glTF/GLB airframe vertex extraction (aircraft-root Godot space)
# ---------------------------------------------------------------------------

def _node_local_matrix(node: dict[str, Any]) -> np.ndarray:
    if "matrix" in node:
        return np.array(node["matrix"], dtype=np.float64).reshape((4, 4), order="F")
    m = np.eye(4, dtype=np.float64)
    if "scale" in node:
        sx, sy, sz = node["scale"]
        m = m @ np.diag([sx, sy, sz, 1.0])
    if "rotation" in node:
        qx, qy, qz, qw = node["rotation"]
        r = np.array([
            [1 - 2 * (qy * qy + qz * qz), 2 * (qx * qy - qz * qw), 2 * (qx * qz + qy * qw), 0.0],
            [2 * (qx * qy + qz * qw), 1 - 2 * (qx * qx + qz * qz), 2 * (qy * qz - qx * qw), 0.0],
            [2 * (qx * qz - qy * qw), 2 * (qy * qz + qx * qw), 1 - 2 * (qx * qx + qy * qy), 0.0],
            [0.0, 0.0, 0.0, 1.0],
        ], dtype=np.float64)
        m = r @ m
    if "translation" in node:
        tx, ty, tz = node["translation"]
        t = np.eye(4, dtype=np.float64)
        t[:3, 3] = [tx, ty, tz]
        m = t @ m
    return m


def load_airframe_vertices(glb_path: pathlib.Path) -> np.ndarray:
    """Return Nx3 float64 array of all 'airframe' material vertices in Godot root space."""
    raw = glb_path.read_bytes()
    json_len = struct.unpack_from("<I", raw, 12)[0]
    gltf = json.loads(raw[20:20 + json_len])
    bin_off = 20 + json_len + 8
    bin_data = memoryview(raw)[bin_off:]

    mats = gltf.get("materials", [])
    airframe_mat_idxs = {
        i for i, mt in enumerate(mats) if "airframe" in (mt.get("name", "") or "").lower()
    }

    nodes = gltf.get("nodes", [])
    children_set = {c for n in nodes for c in n.get("children", [])}
    roots = [i for i in range(len(nodes)) if i not in children_set]

    accessors = gltf.get("accessors", [])
    bvs = gltf.get("bufferViews", [])
    meshes = gltf.get("meshes", [])

    def read_vec3(acc_idx: int) -> np.ndarray:
        acc = accessors[acc_idx]
        bv = bvs[acc["bufferView"]]
        offset = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
        count = acc["count"]
        stride = bv.get("byteStride", 12)
        if stride == 12:
            arr = np.frombuffer(bin_data[offset:offset + count * 12], dtype="<f4").reshape(count, 3)
            return arr.astype(np.float64)
        out = np.empty((count, 3), dtype=np.float64)
        for i in range(count):
            o = offset + i * stride
            out[i] = struct.unpack_from("<3f", bin_data, o)
        return out

    pts_airframe: list[np.ndarray] = []
    pts_all: list[np.ndarray] = []

    def walk(idx: int, parent_m: np.ndarray) -> None:
        node = nodes[idx]
        world_m = parent_m @ _node_local_matrix(node)
        if "mesh" in node:
            mesh = meshes[node["mesh"]]
            for prim in mesh.get("primitives", []):
                pos_idx = prim.get("attributes", {}).get("POSITION")
                if pos_idx is None:
                    continue
                v = read_vec3(pos_idx)
                v_h = np.concatenate([v, np.ones((v.shape[0], 1), dtype=np.float64)], axis=1)
                vt = (v_h @ world_m.T)[:, :3]
                pts_all.append(vt)
                if not airframe_mat_idxs or prim.get("material") in airframe_mat_idxs:
                    pts_airframe.append(vt)
        for c in node.get("children", []):
            walk(c, world_m)

    ident = np.eye(4, dtype=np.float64)
    for r in roots:
        walk(r, ident)

    chosen = pts_airframe if pts_airframe else pts_all
    return np.concatenate(chosen, axis=0)


# ---------------------------------------------------------------------------
# Exact placement derivation from LOD0 vertices + damage.json
# ---------------------------------------------------------------------------

def _dmg_boxes_godot(dmg: dict[str, Any]) -> dict[str, list[tuple[float, float, float, float, float, float]]]:
    """Convert damage.json body-frame boxes into Godot (x0, x1, y0, y1, z0, z1) boxes."""
    out: dict[str, list[tuple[float, float, float, float, float, float]]] = {}
    for v in dmg.get("volumes", []):
        if "center" not in v:
            continue
        c, h = v["center"], v["halfExtents"]
        # body: X=-godotZ, Y=+godotX, Z=-godotY
        bx = (c[1] - h[1], c[1] + h[1], -c[2] - h[2], -c[2] + h[2], -c[0] - h[0], -c[0] + h[0])
        out.setdefault(v["partId"], []).append(bx)
    return out


def _union_boxes(boxes: list[tuple[float, float, float, float, float, float]]) -> tuple[float, float, float, float, float, float] | None:
    if not boxes:
        return None
    return (
        min(b[0] for b in boxes), max(b[1] for b in boxes),
        min(b[2] for b in boxes), max(b[3] for b in boxes),
        min(b[4] for b in boxes), max(b[5] for b in boxes),
    )


def _r(v: float) -> float:
    return round(float(v), 3)


def compute_placement(aircraft_id: str, aircraft_dir: pathlib.Path) -> dict[str, Any]:
    dmg = json.loads((aircraft_dir / "damage.json").read_text())
    boxes = _dmg_boxes_godot(dmg)
    verts = load_airframe_vertices(aircraft_dir / "model" / f"{aircraft_id}_lod0.glb")

    vx, vy, vz = verts[:, 0], verts[:, 1], verts[:, 2]
    ax = np.abs(vx)

    half_span = float(np.max(ax))
    nose_z = float(np.min(vz))
    tail_z = float(np.max(vz))
    body_len = max(4.0, tail_z - nose_z)

    # Engine & propeller configuration
    engine_keys = [k for k in boxes if k.startswith("Engine")]
    prop_keys = [k for k in boxes if k.startswith("Propeller")]
    eng_abs_xs = [abs(0.5 * (b[0] + b[1])) for k in engine_keys for b in boxes[k]]
    max_eng_x = max(eng_abs_xs) if eng_abs_xs else 0.0
    is_single_prop = (len(engine_keys) == 1 and len(prop_keys) == 1)
    has_outboard_engines = (len(engine_keys) > 1 and max_eng_x > 0.60)

    # Wing vertical reference & outer-wing box
    wing_boxes = boxes.get("WingInnerR", []) + boxes.get("WingOuterR", [])
    wing_u = _union_boxes(wing_boxes)
    wing_y = 0.5 * (wing_u[2] + wing_u[3]) if wing_u else 0.0

    # Wing marking spanwise center cleanly outboard of engine nacelles & inboard of wingtip
    if has_outboard_engines:
        # Multi-engine: place cleanly outboard of the outermost engine nacelle
        outboard_start = max_eng_x + max(0.85, half_span * 0.08)
        outboard_end = half_span * 0.89
        wing_abs_x = 0.5 * (outboard_start + outboard_end)
        wing_abs_x = max(outboard_start + 0.35, min(wing_abs_x, half_span * 0.80))
    else:
        # Single-engine fighter / rocket / biplane
        wing_abs_x = half_span * 0.64

    # Sample actual wing vertices in a tight spanwise band around wing_abs_x to get exact chord
    band_hw = max(0.30, half_span * 0.055)
    wing_slice_mask = (np.abs(ax - wing_abs_x) <= band_hw)
    if wing_u is not None:
        wing_slice_mask &= (vz >= wing_u[4] - 0.6) & (vz <= wing_u[5] + 0.6)
    # For biplanes & triplanes, isolate the top wing chord (top half of wing Y range)
    if aircraft_id in ("cr42", "po2", "fokker-dr1", "albatros-dva", "nieuport-17", "sopwith-triplane", "sopwith-camel") and wing_u is not None:
        wing_slice_mask &= (vy >= wing_y)
    wing_slice = verts[wing_slice_mask]
    if wing_slice.shape[0] >= 12:
        z_le = float(np.percentile(wing_slice[:, 2], 0.5))
        z_te = float(np.percentile(wing_slice[:, 2], 99.5))
    elif wing_u is not None:
        z_le, z_te = wing_u[4], wing_u[5]
    else:
        z_le, z_te = -1.5, 0.5

    chord = max(0.85, z_te - z_le)
    wing_z = 0.5 * (z_le + z_te) - 0.04 * chord
    wing_size = max(0.76, min(chord * 0.64, half_span * 0.22, 2.35))
    if aircraft_id == "ho229-v3":
        wing_size = min(wing_size, 1.45)

    wing_x_min = max(max_eng_x + 0.45 if has_outboard_engines else half_span * 0.28, wing_abs_x - wing_size * 0.78)
    wing_x_max = min(half_span - 0.12, wing_abs_x + wing_size * 0.78)
    wing_z_min = z_le - 0.18
    wing_z_max = z_te + 0.18

    # Topology flags: flying wing, twin-boom, twin-fin
    allow_fuse = aircraft_id != "ho229-v3"
    allow_fin = aircraft_id != "ho229-v3"
    fuse_x_center = 2.42 if aircraft_id == "p38j" else 0.0

    fin_boxes = boxes.get("Fin", []) + boxes.get("Rudder", [])
    fin_centers = [abs(0.5 * (b[0] + b[1])) for b in fin_boxes]
    twin_fin_vals = [x for x in fin_centers if x > 0.60]
    fin_x_center = float(np.mean(twin_fin_vals)) if (twin_fin_vals and allow_fin) else 0.0

    # Tailplane & fin Z limits (used to keep rear fuselage band/immat ahead of tailplane)
    tp_u = _union_boxes(boxes.get("TailplaneR", []) + boxes.get("TailplaneL", []))
    fin_u = _union_boxes(fin_boxes) if allow_fin else None
    cockpit_u = _union_boxes(boxes.get("Cockpit", []))
    fuse_r_u = _union_boxes(boxes.get("FuselageRear", []))

    # Fin box refined from actual fin vertices
    if allow_fin and fin_u is not None:
        fin_mask = (
            (np.abs(ax - fin_x_center) <= 0.45)
            & (vz >= fin_u[4] - 0.15) & (vz <= fin_u[5] + 0.15)
            & (vy >= fin_u[2] - 0.10) & (vy <= fin_u[3] + 0.15)
        )
        fin_pts = verts[fin_mask]
        if fin_pts.shape[0] >= 12:
            fz0 = float(np.percentile(fin_pts[:, 2], 4))
            fz1 = float(np.percentile(fin_pts[:, 2], 98))
            fy0 = float(np.percentile(fin_pts[:, 1], 4))
            fy1 = float(np.percentile(fin_pts[:, 1], 98))
            fx_hw = float(np.percentile(np.abs(np.abs(fin_pts[:, 0]) - fin_x_center), 96))
        else:
            fz0, fz1, fy0, fy1 = fin_u[4], fin_u[5], fin_u[2], fin_u[3]
            fx_hw = 0.14
        fin_dz = max(0.45, fz1 - fz0)
        fin_dy = max(0.55, fy1 - fy0)
        # Keep fin flash cleanly inside vertical tail fin/rudder silhouette
        fin_z_min = fz0 + 0.30 * fin_dz
        fin_z_max = fz1 - 0.08 * fin_dz
        fin_y_min = fy0 + 0.16 * fin_dy
        fin_y_max = fy1 - 0.14 * fin_dy
        fin_abs_x_max = max(0.22, fx_hw + 0.14)
        fin_ser_z_min = fz0 + 0.14 * fin_dz
        fin_ser_z_max = fz0 + 0.68 * fin_dz
        fin_ser_y_min = fy0 + 0.62 * fin_dy
        fin_ser_y_max = fy0 + 0.82 * fin_dy
    else:
        fin_z_min, fin_z_max = tail_z - 0.9, tail_z - 0.1
        fin_y_min, fin_y_max = 0.2, 1.2
        fin_abs_x_max = 0.18
        fin_ser_z_min, fin_ser_z_max = tail_z - 1.2, tail_z - 0.7
        fin_ser_y_min, fin_ser_y_max = 0.8, 1.1

    # Rear fuselage clean corridor between cockpit/wing TE and tailplane/fin LE
    if allow_fuse:
        z_after_wing = (wing_u[5] + 0.12) if wing_u is not None else (nose_z + 0.42 * body_len)
        z_after_cockpit = (cockpit_u[5] + 0.18) if cockpit_u is not None else (nose_z + 0.42 * body_len)
        z_before_tp = (tp_u[4] - 0.15) if tp_u is not None else (tail_z - 0.16 * body_len)
        z_before_fin = (fin_u[4] - 0.12) if (fin_u is not None and fin_x_center < 0.5) else z_before_tp

        if aircraft_id == "p38j":
            # Twin-boom corridor aft of wing trailing edge and ahead of tailplane
            rear_z0 = max(z_after_wing + 0.35, 2.05)
            rear_z1 = min(z_before_tp - 0.10, 6.25)
        elif aircraft_id == "me163-b1a":
            # Compact tailless rocket fuselage: side flank between wing root and fin
            rear_z0 = 0.40
            rear_z1 = 1.95
        elif aircraft_id == "i16":
            # Short stubby barrel fuselage
            rear_z0 = 0.95
            rear_z1 = 3.05
        elif aircraft_id == "cr42":
            # Keep squadriglia code & white Mediterranean band cleanly on the rear
            # fuselage flank aft of the open cockpit (Godot Z = 1.28..1.85) and ahead
            # of the horizontal tailplane leading edge (Z = 4.45).
            rear_z0 = 2.05
            rear_z1 = 4.25
        elif aircraft_id == "sm79":
            # Place Italian 278-1 squadriglia code cleanly on the solid fuselage flank
            # ahead of the open waist gun hatches (Godot Z = 5.42..6.48), keeping the
            # white Mediterranean recognition band aft of the hatches (Z = 6.90..7.70).
            rear_z0 = 2.25
            rear_z1 = 5.20
        else:
            rear_z0 = max(z_after_cockpit, fuse_r_u[4] + 0.15 if fuse_r_u else z_after_cockpit)
            rear_z1 = min(z_before_tp, z_before_fin)
            if rear_z1 - rear_z0 < max(1.35, body_len * 0.18):
                # Pull forward slightly toward wing TE if cockpit box extends far aft (e.g. bombers with dorsal turret)
                rear_z0 = min(rear_z0, max(z_after_wing, rear_z1 - max(1.85, body_len * 0.28)))

        rear_span = max(1.10, rear_z1 - rear_z0)
        fuse_z = rear_z0 + 0.50 * rear_span

        # Measure actual fuselage skin height & width right at z = fuse_z
        f_slice = verts[(np.abs(vz - fuse_z) <= max(0.32, rear_span * 0.12)) & (np.abs(ax - fuse_x_center) <= (0.65 if fuse_x_center > 0.1 else 1.55))]
        if f_slice.shape[0] >= 12:
            fy_bot = float(np.percentile(f_slice[:, 1], 4))
            fy_top = float(np.percentile(f_slice[:, 1], 96))
            fx_max = float(np.percentile(np.abs(np.abs(f_slice[:, 0]) - fuse_x_center), 96))
        elif fuse_r_u is not None:
            fy_bot, fy_top, fx_max = fuse_r_u[2], fuse_r_u[3], max(abs(fuse_r_u[0]), abs(fuse_r_u[1]))
        else:
            fy_bot, fy_top, fx_max = -0.5, 0.6, 0.45

        fuse_h = max(0.55, fy_top - fy_bot)
        fuse_y = fy_bot + 0.50 * fuse_h
        fuse_size = max(0.46, min(fuse_h * 0.64, rear_span * 0.28, 1.55))
        if aircraft_id == "p38j":
            fuse_size = min(fuse_size, 0.58)
        fuse_abs_x_max = max(0.34, fx_max + 0.14)

        immat_z_min = rear_z0
        immat_z_max = rear_z1
        immat_y_min = fuse_y - fuse_size * 0.62
        immat_y_max = fuse_y + fuse_size * 0.62

        # Rear recognition band cleanly aft of trailing immat text (u > 0.80) and ahead of tailplane
        band_w = max(0.34, min(rear_span * 0.15, 0.85))
        band_z_min = max(immat_z_min + 0.80 * rear_span, fuse_z + fuse_size * 0.68)
        band_z_max = min(z_before_tp + 0.05, band_z_min + band_w)
        if band_z_max < band_z_min + 0.24:
            band_z_min = band_z_max - 0.30
        if aircraft_id == "sm79":
            band_z_min, band_z_max = 6.90, 7.70
    else:
        fuse_z, fuse_y, fuse_size, fuse_abs_x_max = 0.0, 0.0, 0.60, 0.50
        immat_z_min, immat_z_max = 0.0, 1.0
        immat_y_min, immat_y_max = -0.3, 0.3
        band_z_min, band_z_max = 0.6, 0.9

    # Nose cowl & single-engine spinner
    fuse_f_u = _union_boxes(boxes.get("FuselageFront", []))
    if is_single_prop:
        prop_b = boxes[prop_keys[0]][0]
        prop_z = 0.5 * (prop_b[4] + prop_b[5])
        prop_y = 0.5 * (prop_b[2] + prop_b[3])
        spinner_z_tip = nose_z
        cowl_front_z = fuse_f_u[4] if fuse_f_u is not None else (prop_z + 0.08)
        spinner_z_back = max(nose_z + 0.22, min(cowl_front_z, nose_z + 0.78))
        spinner_center_y = prop_y
        nose_z_min = spinner_z_back
        nose_z_max = spinner_z_back + max(0.85, min(body_len * 0.16, 1.85))
        nose_lower_y_max = prop_y - 0.02
    else:
        # Multi-engine & jet aircraft: disable single-nose spinner paint (spinnerZBack == spinnerZTip)
        spinner_z_tip = 0.0
        spinner_z_back = 0.0
        spinner_center_y = 0.0
        nose_z_min = nose_z
        nose_z_max = nose_z + max(0.65, min(body_len * 0.08, 1.50))
        nose_lower_y_max = fuse_y - 0.10

    return {
        "wingAbsX": _r(wing_abs_x),
        "wingZ": _r(wing_z),
        "wingUpperSize": _r(wing_size),
        "wingLowerSize": _r(wing_size),
        "wingAbsXMin": _r(wing_x_min),
        "wingAbsXMax": _r(wing_x_max),
        "wingZMin": _r(wing_z_min),
        "wingZMax": _r(wing_z_max),
        "fuseZ": _r(fuse_z),
        "fuseY": _r(fuse_y),
        "fuseSize": _r(fuse_size),
        "fuseAbsXMax": _r(fuse_abs_x_max),
        "finZMin": _r(fin_z_min),
        "finZMax": _r(fin_z_max),
        "finYMin": _r(fin_y_min),
        "finYMax": _r(fin_y_max),
        "finAbsXMax": _r(fin_abs_x_max),
        "immatZMin": _r(immat_z_min),
        "immatZMax": _r(immat_z_max),
        "immatYMin": _r(immat_y_min),
        "immatYMax": _r(immat_y_max),
        "finSerialZMin": _r(fin_ser_z_min),
        "finSerialZMax": _r(fin_ser_z_max),
        "finSerialYMin": _r(fin_ser_y_min),
        "finSerialYMax": _r(fin_ser_y_max),
        "bandZMin": _r(band_z_min),
        "bandZMax": _r(band_z_max),
        "noseZMin": _r(nose_z_min),
        "noseZMax": _r(nose_z_max),
        "noseLowerYMax": _r(nose_lower_y_max),
        "spinnerZTip": _r(spinner_z_tip),
        "spinnerZBack": _r(spinner_z_back),
        "spinnerCenterY": _r(spinner_center_y),
        "finAbsXCenter": _r(fin_x_center),
        "fuseAbsXCenter": _r(fuse_x_center),
        "allowFuselageMarkings": allow_fuse,
        "allowFinMarkings": allow_fin,
        "airframeHalfSpan": _r(half_span),
        "airframeNoseZ": _r(nose_z),
        "airframeTailZ": _r(tail_z),
        "airframeWingY": _r(wing_y),
        "isMultiWing": aircraft_id in ("cr42", "po2", "fokker-dr1", "albatros-dva", "nieuport-17", "sopwith-triplane", "sopwith-camel"),
    }


def update_bf109_manifest(aid: str) -> None:
    """Preserve Bf 109 bespoke 2048² PNGs, append Spec 0181 field-mod procedural camos & Spec 0180 rules."""
    path = AIRCRAFT_ROOT / aid / "livery.json"
    data = json.loads(path.read_text())
    existing = [c for c in data.get("camouflages", []) if c.get("id") not in (
        "original-baked", "lw-checker-nose-jg1", "lw-late-field-patchwork",
        "lw-late-rlm82-83-mottle", "lw-reich-defense-high-vis",
    )]
    lw_by_id = {c["id"]: c for c in LUFTWAFFE_CAMOS}
    for extra_id in (
        "lw-checker-nose-jg1",
        "lw-late-field-patchwork",
        "lw-late-rlm82-83-mottle",
        "lw-reich-defense-high-vis",
    ):
        existing.append(dict(lw_by_id[extra_id]))
    existing.append(original_baked_entry())
    role, allowed_markings, annotated_camos = apply_historical_metadata(aid, existing)
    data["schemaVersion"] = 2
    data["aircraftRole"] = role
    data["allowedMarkings"] = allowed_markings
    data["camouflages"] = annotated_camos
    # Ensure airframe bounds are populated for consistency
    pl = data.setdefault("placement", {})
    pl.setdefault("finAbsXCenter", 0.0)
    pl.setdefault("fuseAbsXCenter", 0.0)
    pl.setdefault("allowFuselageMarkings", True)
    pl.setdefault("allowFinMarkings", True)
    pl.setdefault("airframeHalfSpan", 4.96)
    pl.setdefault("airframeNoseZ", -3.60)
    pl.setdefault("airframeTailZ", 5.38)
    pl.setdefault("airframeWingY", -0.10)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def main() -> None:
    dirs = sorted(p for p in AIRCRAFT_ROOT.iterdir() if p.is_dir() and (p / "damage.json").exists())
    found_ids = {p.name for p in dirs}
    expected_ids = BF109_IDS | set(AIRCRAFT_PROFILES.keys())
    if found_ids != expected_ids:
        missing = sorted(found_ids - expected_ids)
        extra = sorted(expected_ids - found_ids)
        raise SystemExit(f"Fleet mismatch! missing_profiles={missing} extra_profiles={extra}")
    if set(HISTORICAL_RULES.keys()) != expected_ids:
        raise SystemExit(f"HISTORICAL_RULES mismatch: {sorted(expected_ids ^ set(HISTORICAL_RULES.keys()))}")

    for aid in sorted(BF109_IDS):
        update_bf109_manifest(aid)
        print(f"  [bf109] {aid:16s} preserved 12 bespoke BC7 PNGs + original-baked + historical metadata")

    for aid in sorted(AIRCRAFT_PROFILES.keys()):
        camos, def_camo, def_mark, def_immat = AIRCRAFT_PROFILES[aid]
        role, allowed_markings, annotated_camos = apply_historical_metadata(aid, camos)
        placement = compute_placement(aid, AIRCRAFT_ROOT / aid)
        manifest = {
            "schemaVersion": 2,
            "aircraftId": aid,
            "aircraftRole": role,
            "defaultCamouflage": def_camo,
            "defaultMarkings": def_mark,
            "defaultImmatriculation": def_immat,
            "allowedMarkings": allowed_markings,
            "camouflages": annotated_camos,
            "placement": placement,
        }
        out_path = AIRCRAFT_ROOT / aid / "livery.json"
        out_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
        print(
            f"  [fleet] {aid:16s} role={role:13s} marks={len(allowed_markings):2d} camos={len(annotated_camos):2d} "
            f"wing=({placement['wingAbsX']:.2f},{placement['wingZ']:.2f},sz={placement['wingUpperSize']:.2f}) "
            f"fuse=({placement['fuseZ']:.2f},y={placement['fuseY']:.2f},sz={placement['fuseSize']:.2f})"
        )

    print(f"DONE: Generated/updated {len(dirs)}/{len(expected_ids)} aircraft livery.json manifests.")


if __name__ == "__main__":
    main()
