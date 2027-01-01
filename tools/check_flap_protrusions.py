#!/usr/bin/env python3
"""Automated fleet-wide flap-protrusion gate across all flyable aircraft.

Verifies that deploying ``FlapL`` and ``FlapR`` (at 50% and 100% of each
aircraft's calibrated ``FlapMaxDeg`` from ``FleetExteriorKinematicsModel*.cs`` /
``SpitfireExteriorMotionModel.cs``) leaves zero static airframe structures
(engine nacelles, wheel-well bays, wing-root fairing slabs, static flap-track
canoes/hinge fairings, underwing radiator exits, or antennas) protruding
through or hanging inside the vacated flap bay.

Skips binary GLB geometry checks cleanly when Git LFS binaries are absent
(LFS pointer stubs), while failing loudly on any real geometric protrusion.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np

TOOLS_DIR = Path(__file__).resolve().parent
ROOT = TOOLS_DIR.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import check_flap_kinematics as cfk  # noqa: E402

# Aircraft whose flaps intentionally deploy below a fixed upper trailing edge:
# - split flaps (lower-surface door drops away from fixed upper wing skin)
# - Junkers Doppelfluegel (separate slotted airfoil suspended on hinge brackets below main wing TE)
SPLIT_FLAP: frozenset[str] = frozenset({
    "spitfire-mk9",
    "spitfire-mk14",
    "me163-b1a",
})
DOPPELFLUEGEL_FLAP: frozenset[str] = frozenset({
    "ju52-3m",
    "ju87d",
})
SPLIT_OR_EXTERNAL_FLAP: frozenset[str] = SPLIT_FLAP | DOPPELFLUEGEL_FLAP

# Animated / interior node name prefixes excluded from static airframe meshes.
_ANIM_PREFIXES: tuple[str, ...] = (
    "Aileron",
    "Elevator",
    "Rudder",
    "Prop",
    "Spinner",
    "Canopy",
    "Cockpit",
    "Interior",
    "Pilot",
    "BombBay",
    "Turret",
    "Gunner",
    "TailWheel",
    "Trim",
    "Airbrake",
    "DiveBrake",
    "Slat",
    "WingFold",
    "RadiatorFlap",
)

# Geometry tolerances (metres).
SEG_GAP_M = 0.03          # spanwise gap that separates discrete flap segments
SEG_EDGE_MARGIN_M = 0.03  # clearance at segment ends (nacelle wall / aileron gap)
ROOT_FILLET_MARGIN_M = 0.13  # inboard fuselage-wing fillet clearance at wing root
HINGE_COVE_AFT_M = 0.16   # aft of rest flap LE beyond which flap bay must be clear
PIERCE_COVE_AFT_M = 0.16  # aft of rest flap LE for direct deployed-flap piercing check
MIN_BAY_SAMPLES = 5       # minimum triangle samples in vacated flap bay to flag
MIN_PIERCE_SAMPLES = 4    # minimum triangle samples piercing deployed flap to flag


def _sample_triangles(verts: np.ndarray, tris: np.ndarray, max_edge: float = 0.05) -> np.ndarray:
    """Return dense surface samples on triangles so long faces never slip between bins."""
    if len(tris) == 0:
        return verts
    p0, p1, p2 = verts[tris[:, 0]], verts[tris[:, 1]], verts[tris[:, 2]]
    chunks = [
        verts,
        (p0 + p1 + p2) / 3.0,
        0.5 * (p0 + p1),
        0.5 * (p1 + p2),
        0.5 * (p2 + p0),
    ]
    e01 = np.linalg.norm(p1 - p0, axis=1)
    e12 = np.linalg.norm(p2 - p1, axis=1)
    e20 = np.linalg.norm(p0 - p2, axis=1)
    big = np.nonzero(np.maximum(e01, np.maximum(e12, e20)) > max_edge * 2.0)[0]
    if len(big):
        b0, b1, b2 = p0[big], p1[big], p2[big]
        for i in range(1, 5):
            for j in range(1, 5 - i):
                u = i / 5.0
                v = j / 5.0
                chunks.append(u * b0 + v * b1 + (1.0 - u - v) * b2)
        for t in (0.2, 0.4, 0.6, 0.8):
            chunks.append(b0 + t * (b1 - b0))
            chunks.append(b1 + t * (b2 - b1))
            chunks.append(b2 + t * (b0 - b2))
    return np.vstack(chunks)


def _extract_static_meshes(gltf: dict[str, Any], blob: bytes) -> list[tuple[str, np.ndarray, np.ndarray]]:
    """Return (node_name, world_verts, tris) for all non-flap static airframe meshes."""
    nodes = gltf.get("nodes", [])
    scenes = gltf.get("scenes", [])
    roots = scenes[gltf.get("scene", 0)].get("nodes", []) if scenes else list(range(len(nodes)))
    local_mats = [cfk._node_local_matrix(n)[0] for n in nodes]

    world_mats: dict[int, np.ndarray] = {}
    parents: dict[int, int | None] = {}

    def walk(nid: int, parent_world: np.ndarray, par: int | None = None) -> None:
        parents[nid] = par
        mw = parent_world @ local_mats[nid]
        world_mats[nid] = mw
        for cid in nodes[nid].get("children", []):
            walk(cid, mw, nid)

    eye4 = np.eye(4, dtype=np.float64)
    for root in roots:
        walk(root, eye4)

    flap_desc: set[int] = set()
    for nid, nd in enumerate(nodes):
        if nd.get("name", "") in ("FlapL", "FlapR"):
            stack = [nid]
            while stack:
                cur = stack.pop()
                if cur not in flap_desc:
                    flap_desc.add(cur)
                    stack.extend(nodes[cur].get("children", []))

    static_meshes: list[tuple[str, np.ndarray, np.ndarray]] = []
    for nid, nd in enumerate(nodes):
        if nid in flap_desc or "mesh" not in nd or nd["mesh"] is None:
            continue
        ancestors: list[str] = []
        cur: int | None = nid
        while cur is not None:
            ancestors.append(nodes[cur].get("name", ""))
            cur = parents.get(cur)
        if any(any(a.startswith(p) for p in _ANIM_PREFIXES) for a in ancestors):
            continue
        if any("GearBay" not in a and (a.startswith("Gear") or a.startswith("Wheel")) for a in ancestors):
            continue
        pts, tris = cfk._read_mesh_geom(gltf, blob, nd["mesh"])
        if len(pts) == 0:
            continue
        pw = cfk._transform_points(world_mats[nid], pts)
        static_meshes.append((nd.get("name", ""), pw, tris))
    return static_meshes


def _flap_segments(v_world: np.ndarray, tris: np.ndarray) -> list[tuple[float, float]]:
    """Merge triangle X extents into discrete spanwise flap segments."""
    if len(tris) == 0:
        return []
    tx_min = v_world[tris, 0].min(axis=1)
    tx_max = v_world[tris, 0].max(axis=1)
    merged: list[list[float]] = []
    for a, b in sorted(zip(tx_min.tolist(), tx_max.tolist())):
        if not merged or a > merged[-1][1] + SEG_GAP_M:
            merged.append([a, b])
        else:
            merged[-1][1] = max(merged[-1][1], b)
    return [(a, b) for a, b in merged]


def audit_aircraft_glb(
    aid: str,
    kin: dict[str, Any],
    glb_path: Path,
) -> dict[str, Any]:
    """Audit one aircraft GLB for static structures protruding through deployed flaps."""
    if kin["flap_max_deg"] <= 0.01:
        return {"aircraft": aid, "no_flaps": True, "skipped_lfs": False, "pass": True, "protrusions": []}
    if not cfk.is_binary_glb(glb_path):
        return {"aircraft": aid, "skipped_lfs": True, "pass": True, "protrusions": []}

    gltf, blob = cfk._read_glb(glb_path)
    flaps = cfk._parse_glb_flaps(glb_path)
    static_meshes = _extract_static_meshes(gltf, blob)

    protrusions: list[dict[str, Any]] = []
    max_deg = float(kin["flap_max_deg"])
    overwrites = bool(kin["overwrites_rest_basis"])
    is_split_or_ext = aid in SPLIT_OR_EXTERNAL_FLAP

    for side in ("FlapL", "FlapR"):
        if side not in flaps:
            continue
        f0 = flaps[side]
        v_loc = f0["verts_local"]
        tris = f0["tris"]
        if len(v_loc) == 0 or len(tris) == 0:
            continue
        v_world = cfk._transform_points(f0["world_mat"], v_loc)
        segs = _flap_segments(v_world, tris)
        if not segs:
            continue

        rest_basis = f0["local_mat"][:3, :3]
        rest_pos = f0["local_mat"][:3, 3]
        axis_loc = cfk.norm3(np.array(kin[side]["axis"], dtype=np.float64))
        piv_loc = np.array(kin[side]["pivot"], dtype=np.float64)

        def dep_world(frac: float) -> np.ndarray:
            rot = cfk.rodrigues(axis_loc, math.radians(frac * max_deg))
            m_dep = np.eye(4, dtype=np.float64)
            if overwrites:
                m_dep[:3, :3] = rot
                m_dep[:3, 3] = rest_pos
            else:
                m_dep[:3, :3] = rest_basis @ rot
                m_dep[:3, 3] = rest_pos + rest_basis @ (piv_loc - rot @ piv_loc) if np.any(piv_loc != 0.0) else rest_pos
            return f0["parent_world"] @ m_dep

        # World-space 2 cm X-bin envelope of the rest flap.
        x_min, x_max = float(v_world[:, 0].min()), float(v_world[:, 0].max())
        nb = max(10, int(math.ceil((x_max - x_min) / 0.02)))
        edges = np.linspace(x_min, x_max, nb + 1)
        centers = 0.5 * (edges[:-1] + edges[1:])
        s_rest = _sample_triangles(v_world, tris)
        rbi = np.clip(np.searchsorted(edges, s_rest[:, 0], side="right") - 1, 0, nb - 1)

        has_b = np.zeros(nb, dtype=bool)
        z_le = np.full(nb, np.inf)
        z_te = np.full(nb, -np.inf)
        y_lo = np.full(nb, np.inf)
        y_hi = np.full(nb, -np.inf)
        for b in range(nb):
            m = rbi == b
            if np.any(m):
                has_b[b] = True
                z_le[b] = s_rest[m, 2].min()
                z_te[b] = s_rest[m, 2].max()
                y_lo[b] = s_rest[m, 1].min()
                y_hi[b] = s_rest[m, 1].max()

        in_seg_ok = np.zeros(nb, dtype=bool)
        x_root = max(b for _, b in segs) if side == "FlapL" else min(a for a, _ in segs)
        for a, b in segs:
            m_lo = ROOT_FILLET_MARGIN_M if (side == "FlapR" and abs(a - x_root) < 0.02) else SEG_EDGE_MARGIN_M
            m_hi = ROOT_FILLET_MARGIN_M if (side == "FlapL" and abs(b - x_root) < 0.02) else SEG_EDGE_MARGIN_M
            in_seg_ok |= has_b & (centers >= a + m_lo) & (centers <= b - m_hi)

        # Flap-local slab envelope for direct piercing test at flap=0.5 and flap=1.0.
        s_loc = _sample_triangles(v_loc, tris)
        lx_min, lx_max = float(s_loc[:, 0].min()), float(s_loc[:, 0].max())
        lnb = max(10, int(math.ceil((lx_max - lx_min) / 0.02)))
        ledges = np.linspace(lx_min, lx_max, lnb + 1)
        lbi = np.clip(np.searchsorted(ledges, s_loc[:, 0], side="right") - 1, 0, lnb - 1)
        lhas = np.zeros(lnb, dtype=bool)
        lzlo = np.full(lnb, np.inf)
        lzhi = np.full(lnb, -np.inf)
        lylo = np.full(lnb, np.inf)
        lyhi = np.full(lnb, -np.inf)
        for b in range(lnb):
            m = lbi == b
            if np.any(m):
                lhas[b] = True
                lzlo[b] = s_loc[m, 2].min()
                lzhi[b] = s_loc[m, 2].max()
                lylo[b] = s_loc[m, 1].min()
                lyhi[b] = s_loc[m, 1].max()

        dep_invs = [np.linalg.inv(dep_world(0.5)), np.linalg.inv(dep_world(1.0))]
        sin_max = math.sin(math.radians(max_deg))

        for node_name, pw, st_tris in static_meshes:
            if pw[:, 0].max() < x_min or pw[:, 0].min() > x_max:
                continue
            if len(st_tris):
                tx = pw[st_tris, 0]
                tmask = (tx.max(axis=1) >= x_min) & (tx.min(axis=1) <= x_max)
                if not np.any(tmask):
                    continue
                spw = _sample_triangles(pw, st_tris[tmask])
            else:
                spw = pw

            mx = (spw[:, 0] >= x_min) & (spw[:, 0] <= x_max)
            if not np.any(mx):
                continue
            sub = spw[mx]
            bi = np.clip(np.searchsorted(edges, sub[:, 0], side="right") - 1, 0, nb - 1)
            ok = in_seg_ok[bi]
            if not np.any(ok):
                continue
            sub = sub[ok]
            bi = bi[ok]
            z_aft_w = sub[:, 2] - z_le[bi]

            # 1) Direct piercing of deployed flap strictly aft of world-space hinge cove.
            # Junkers Doppelfluegel suspension brackets attach ~20-29 cm behind the leading edge.
            pierce_cove_m = 0.30 if aid in DOPPELFLUEGEL_FLAP else PIERCE_COVE_AFT_M
            max_pierce_cm = 0.0
            pierce_count = 0
            pierce_x = (0.0, 0.0)
            aft_mask = z_aft_w > pierce_cove_m
            if np.any(aft_mask):
                sub_aft = sub[aft_mask]
                za_aft = z_aft_w[aft_mask]
                for m_inv in dep_invs:
                    sl = cfk._transform_points(m_inv, sub_aft)
                    ilx = (sl[:, 0] >= lx_min) & (sl[:, 0] <= lx_max)
                    if not np.any(ilx):
                        continue
                    s2 = sl[ilx]
                    s2_w = sub_aft[ilx]
                    za2 = za_aft[ilx]
                    lb = np.clip(np.searchsorted(ledges, s2[:, 0], side="right") - 1, 0, lnb - 1)
                    hit = (
                        lhas[lb]
                        & (s2[:, 2] > lzlo[lb] + 0.08)
                        & (s2[:, 2] < lzhi[lb] - 0.01)
                        & (s2[:, 1] > lylo[lb] - 0.005)
                        & (s2[:, 1] < lyhi[lb] + 0.005)
                    )
                    n_hit = int(np.sum(hit))
                    if n_hit >= MIN_PIERCE_SAMPLES:
                        cm = float(za2[hit].max()) * 100.0
                        if cm > max_pierce_cm:
                            max_pierce_cm = cm
                            pierce_count = n_hit
                            pierce_x = (float(s2_w[hit, 0].min()), float(s2_w[hit, 0].max()))

            # 2) Suspended static structure hanging in vacated plain/Fowler flap bay.
            max_bay_cm = 0.0
            bay_count = 0
            bay_x = (0.0, 0.0)
            if not is_split_or_ext:
                chord_b = np.maximum(0.05, z_te[bi] - z_le[bi])
                drop_b = chord_b * sin_max
                bay = (
                    (z_aft_w > HINGE_COVE_AFT_M)
                    & (sub[:, 2] <= z_te[bi] + 0.15)
                    & (sub[:, 1] >= y_lo[bi] - drop_b)
                    & (sub[:, 1] <= y_hi[bi] + 0.02)
                )
                n_bay = int(np.sum(bay))
                if n_bay >= MIN_BAY_SAMPLES:
                    max_bay_cm = float(z_aft_w[bay].max()) * 100.0
                    bay_count = n_bay
                    bay_x = (float(sub[bay, 0].min()), float(sub[bay, 0].max()))

            if max_pierce_cm > 0.0 or max_bay_cm > 0.0:
                xr = bay_x if max_bay_cm >= max_pierce_cm else pierce_x
                protrusions.append({
                    "side": side,
                    "node": node_name,
                    "pierce_aft_cm": round(max_pierce_cm, 1),
                    "pierce_samples": pierce_count,
                    "bay_aft_cm": round(max_bay_cm, 1),
                    "bay_samples": bay_count,
                    "x_range": [round(xr[0], 2), round(xr[1], 2)],
                })

    return {
        "aircraft": aid,
        "glb": glb_path.name,
        "skipped_lfs": False,
        "no_flaps": False,
        "pass": len(protrusions) == 0,
        "protrusions": protrusions,
    }


def audit_all(
    aircraft_filter: list[str] | None = None,
    all_lods: bool = False,
    repo_root: Path = ROOT,
) -> dict[str, Any]:
    """Audit all (or filtered) flyable aircraft across LOD0 (or LOD0/1/2)."""
    kin_map, global_errors = cfk.parse_csharp_kinematics(repo_root)
    ids = sorted(kin_map.keys())
    if aircraft_filter:
        wanted = set(aircraft_filter)
        unknown = sorted(wanted - set(ids))
        if unknown:
            global_errors.append(f"unknown aircraft id(s): {', '.join(unknown)}")
        ids = [a for a in ids if a in wanted]

    lods = (0, 1, 2) if all_lods else (0,)
    entries: list[dict[str, Any]] = []
    for aid in ids:
        model_dir = repo_root / "game/assets/aircraft" / aid / "model"
        combined_protrusions: list[dict[str, Any]] = []
        skipped_lfs = False
        no_flaps = False
        for lod in lods:
            res = audit_aircraft_glb(aid, kin_map[aid], model_dir / f"{aid}_lod{lod}.glb")
            if res.get("no_flaps"):
                no_flaps = True
                break
            if res.get("skipped_lfs"):
                skipped_lfs = True
                break
            for p in res["protrusions"]:
                p_with_lod = dict(p)
                p_with_lod["lod"] = lod
                combined_protrusions.append(p_with_lod)
        entries.append({
            "aircraft": aid,
            "skipped_lfs": skipped_lfs,
            "no_flaps": no_flaps,
            "pass": len(combined_protrusions) == 0,
            "protrusions": combined_protrusions,
        })

    skipped = [e["aircraft"] for e in entries if e.get("skipped_lfs")]
    failed = [e["aircraft"] for e in entries if not e["pass"]]
    return {
        "pass": len(global_errors) == 0 and len(failed) == 0,
        "total": len(entries),
        "skipped_lfs": skipped,
        "failed": failed,
        "global_errors": global_errors,
        "aircraft": entries,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--aircraft", nargs="*", help="optional aircraft id(s) to check")
    parser.add_argument("--all-lods", action="store_true", help="check LOD0, LOD1, and LOD2")
    parser.add_argument("--json", type=Path, help="optional JSON report output path")
    parser.add_argument("--quiet", action="store_true", help="only print failures and summary")
    args = parser.parse_args(argv)

    report = audit_all(args.aircraft, all_lods=args.all_lods)
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    for err in report["global_errors"]:
        print(f"GLOBAL FAIL: {err}", file=sys.stderr)

    for entry in report["aircraft"]:
        aid = entry["aircraft"]
        if entry.get("skipped_lfs"):
            if not args.quiet:
                print(f"[SKIP] {aid:14s} (LFS GLB not checked out)")
            continue
        if entry.get("no_flaps"):
            if not args.quiet:
                print(f"[PASS] {aid:14s} (no flaps)")
            continue
        if entry["pass"]:
            if not args.quiet:
                print(f"[PASS] {aid:14s} (0 flap protrusions)")
        else:
            print(f"[FAIL] {aid:14s} ({len(entry['protrusions'])} protrusion(s))")
            for p in entry["protrusions"]:
                print(
                    f"       LOD{p['lod']} {p['side']} {p['node']:28s} "
                    f"bay_aft={p['bay_aft_cm']:5.1f}cm ({p['bay_samples']} pts) "
                    f"pierce_aft={p['pierce_aft_cm']:5.1f}cm ({p['pierce_samples']} pts) "
                    f"x={p['x_range']}",
                    file=sys.stderr,
                )

    checked = report["total"] - len(report["skipped_lfs"])
    print(
        f"Flap protrusions gate: {checked}/{report['total']} aircraft checked, "
        f"{len(report['skipped_lfs'])} skipped (LFS), {len(report['failed'])} failed"
    )
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
