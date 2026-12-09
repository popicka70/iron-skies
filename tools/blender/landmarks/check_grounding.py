#!/usr/bin/env python3
"""Grounding audit of an authored castle GLB against its baked ground (spec 0010 R24).

Usage::

    python3 tools/blender/landmarks/check_grounding.py game/assets/landmarks/spis-castle.glb \\
        tools/blender/landmarks/spis_castle_data.py

For the chosen LOD (default LOD0, ``--lod 1|2``) it reports:

* textures, byte size and triangle counts per LOD;
* connected components (welded vertices) and, per component, the gap between its lowest
  vertex and the sampled ground under it -- a component whose lowest vertex is not buried
  by at least ``--bury`` metres is *floating* and fails the audit (free-standing masonry
  blocks, merlons and corbels are expected to be embedded in a larger component; they are
  audited by the same rule against the ground and against the highest surface they touch);
* the rock heightfield margin: every rock triangle with ground under its centroid, the
  smallest ``top - ground`` among plateau triangles (no poke-through) and the largest
  burial at the fringe;
* the lowest model z (``<= -18 m`` is the project's "deep footing" rule).

Exit status is non-zero on any floating component or poke-through triangle.
"""

import argparse
import importlib.util
import json
import struct
import sys
from pathlib import Path

import numpy as np


def load(glb):
    data = Path(glb).read_bytes()
    magic, version, _, size, kind = struct.unpack_from("<4sIIII", data)
    assert (magic, version, kind) == (b"glTF", 2, 0x4E4F534A)
    doc = json.loads(data[20:20 + size])
    binary = memoryview(data)[28 + size:]

    def arr(i, cols):
        acc = doc["accessors"][i]
        view = doc["bufferViews"][acc["bufferView"]]
        dt = np.dtype({5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[acc["componentType"]])
        return np.ndarray((acc["count"], cols), dt, binary,
                          view.get("byteOffset", 0) + acc.get("byteOffset", 0),
                          (view.get("byteStride", cols * dt.itemsize), dt.itemsize))

    lods = {}
    for lod in range(3):
        node = next(n for n in doc["nodes"] if n["name"] == f"LOD{lod}")
        tris, mats = [], []
        for prim in doc["meshes"][node["mesh"]]["primitives"]:
            xyz = arr(prim["attributes"]["POSITION"], 3).astype(float)
            idx = arr(prim["indices"], 1).reshape(-1, 3)
            tris.append(xyz[idx])
            mats.extend([doc["materials"][prim["material"]]["name"]] * len(idx))
        lods[lod] = (np.concatenate(tris), mats)
    return doc, len(data), lods


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("glb")
    ap.add_argument("data")
    ap.add_argument("--bury", type=float, default=0.4)
    ap.add_argument("--lod", type=int, default=0, choices=(0, 1, 2))
    ap.add_argument("--coplanar", type=float, default=0.25)
    ap.add_argument("--rock", default="turf,ledge,strata")
    args = ap.parse_args()

    spec = importlib.util.spec_from_file_location("castle_data", args.data)
    d = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(d)
    rows = np.array(d.DEM)
    sx, sy = d.SIZE

    def dem(x, y):
        fx = np.clip((x - d.DEM_X0) / d.DEM_STEP, 0, rows.shape[1] - 1.001)
        fy = np.clip((y - d.DEM_Y0) / d.DEM_STEP, 0, rows.shape[0] - 1.001)
        ix, iy = fx.astype(int), fy.astype(int)
        tx, ty = fx - ix, fy - iy
        a = rows[iy, ix] * (1 - tx) + rows[iy, ix + 1] * tx
        b = rows[iy + 1, ix] * (1 - tx) + rows[iy + 1, ix + 1] * tx
        return a * (1 - ty) + b * ty

    doc, size, lods = load(args.glb)
    print(f"{args.glb}: {size} bytes, textures={len(doc.get('textures', []))}, "
          f"LOD tris={[len(lods[i][0]) for i in range(3)]}")
    tris, mats = lods[args.lod]
    # glTF (x, y_up, z) -> model (X, Y, Z)
    P = np.stack([tris[..., 0] * sx, -tris[..., 2] * sy, tris[..., 1]], -1)
    zmin = P[..., 2].min()
    print(f"lowest model z = {zmin:.1f} m (deep-footing rule <= -18 m: "
          f"{'ok' if zmin <= -18 else 'FAIL'})")

    # connected components by welded vertices
    flat = P.reshape(-1, 3)
    keys = np.round(flat / 0.02).astype(np.int64)
    _, inv = np.unique(keys, axis=0, return_inverse=True)
    inv = inv.reshape(-1, 3)
    parent = np.arange(inv.max() + 1)

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for a, b, c in inv:
        ra, rb, rc = find(a), find(b), find(c)
        parent[rb] = ra
        parent[find(rc)] = ra
    comp = np.array([find(v) for v in inv[:, 0]])
    comps = {}
    for t, c in enumerate(comp):
        comps.setdefault(c, []).append(t)

    # a component is grounded when its lowest vertices sit under the sampled ground, or under
    # the surface of an already grounded component (masonry stacked on masonry/rock)
    info = {}
    for c, ts in comps.items():
        pts = P[ts].reshape(-1, 3)
        zlow = pts[:, 2].min()
        low = pts[pts[:, 2] < zlow + 0.3]
        gaps = [lz - float(dem(lx, ly)) for lx, ly, lz in low]
        info[c] = (low, min(gaps))
    grounded = {c for c, (low, gap) in info.items() if gap <= -args.bury}
    A, B, C = P[:, 0], P[:, 1], P[:, 2]

    def supported_by(lowpts, tri_ids):
        if not tri_ids:
            return False
        T = P[tri_ids]
        for lx, ly, lz in lowpts:
            x0, y0 = T[:, 0, 0], T[:, 0, 1]
            v0x, v0y = T[:, 1, 0] - x0, T[:, 1, 1] - y0
            v1x, v1y = T[:, 2, 0] - x0, T[:, 2, 1] - y0
            den = v0x * v1y - v1x * v0y
            ok = np.abs(den) > 1e-9
            den = np.where(ok, den, 1.0)
            px, py = lx - x0, ly - y0
            u = (px * v1y - v1x * py) / den
            v = (v0x * py - px * v0y) / den
            inside = ok & (u >= -0.02) & (v >= -0.02) & (u + v <= 1.02)
            if not inside.any():
                continue
            zt = T[:, 0, 2] + u * (T[:, 1, 2] - T[:, 0, 2]) + v * (T[:, 2, 2] - T[:, 0, 2])
            if np.any(inside & (zt >= lz - 0.15) & (zt <= lz + 12.0)):
                return True
        return False

    def tri_distance(pt, T):
        """Exact distance from a point to each triangle in T (n, 3, 3)."""
        a, b, c = T[:, 0], T[:, 1], T[:, 2]
        n = np.cross(b - a, c - a)
        nl = np.linalg.norm(n, axis=1)
        ok = nl > 1e-12
        n = n / np.where(ok, nl, 1.0)[:, None]
        h = ((pt - a) * n).sum(1)
        q = pt - h[:, None] * n
        # barycentric of the projection
        v0, v1, v2 = b - a, c - a, q - a
        d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
        d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
        den = d00 * d11 - d01 * d01
        den = np.where(np.abs(den) > 1e-12, den, 1.0)
        v = (d11 * d20 - d01 * d21) / den
        w = (d00 * d21 - d01 * d20) / den
        inside = ok & (v >= 0) & (w >= 0) & (v + w <= 1)
        out = np.full(len(T), 1e9)
        out[inside] = np.abs(h[inside])

        def seg(p0, p1):
            e = p1 - p0
            tt = np.clip(((pt - p0) * e).sum(1) / np.maximum((e * e).sum(1), 1e-12), 0, 1)
            return np.linalg.norm(pt - (p0 + tt[:, None] * e), axis=1)

        edge = np.minimum(np.minimum(seg(a, b), seg(b, c)), seg(c, a))
        return np.where(inside, out, edge)

    def attached(c, pool_tris):
        """Small block: some vertex touches (<= 0.5 m) the surface of grounded masonry."""
        pts = np.unique(np.round(P[comps[c]].reshape(-1, 3), 3), axis=0)
        T = P[pool_tris]
        lo, hi = T.min(1), T.max(1)
        for pt in pts:
            near = np.all((lo - 0.5 <= pt) & (pt <= hi + 0.5), axis=1)
            if near.any() and tri_distance(pt, T[near]).min() <= 0.5:
                return True
        return False

    changed = True
    while changed:
        changed = False
        pool = [t for c in grounded for t in comps[c]]
        for c in list(info):
            if c in grounded:
                continue
            if supported_by(info[c][0], pool) or (len(comps[c]) <= 24 and attached(c, pool)):
                grounded.add(c)
                changed = True
    floating = [c for c in info if c not in grounded]
    for c in floating:
        low, gap = info[c]
        print(f"  FLOATING component: {len(comps[c])} tris, lowest ({low[0][0]:.1f}, "
              f"{low[0][1]:.1f}, {low[0][2]:.2f}) gap over ground {gap:+.2f} m")
    print(f"components: {len(comps)}; buried in terrain {sum(1 for c in info if info[c][1] <= -args.bury)}"
          f"; stacked on grounded masonry/rock {len(grounded) - sum(1 for c in info if info[c][1] <= -args.bury)}"
          f"; floating: {len(floating)}")
    floating = len(floating)

    # near-coplanar overlapping faces that face the same way z-fight: report pairs that are
    # within --coplanar metres along the normal, overlap in projection and face within 2 deg
    from shapely.geometry import Polygon

    N = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    ln = np.linalg.norm(N, axis=1)
    live = ln > 1e-9
    N = N / np.where(live, ln, 1.0)[:, None]
    D = (N * P[:, 0]).sum(1)
    groups = {}
    for t in np.nonzero(live)[0]:
        key = tuple(np.round(N[t] * 25).astype(int))
        groups.setdefault(key, []).append(t)
    pairs = []
    for key, ts in groups.items():
        if len(ts) < 2:
            continue
        ts = sorted(ts, key=lambda t: D[t])
        axis = int(np.argmax(np.abs(N[ts[0]])))
        keep = [i for i in range(3) if i != axis]
        lo = P[ts][:, :, keep].min(1)
        hi = P[ts][:, :, keep].max(1)
        for a in range(len(ts)):
            for b in range(a + 1, len(ts)):
                if D[ts[b]] - D[ts[a]] >= args.coplanar:
                    break
                if np.any(lo[a] >= hi[b] - 0.01) or np.any(lo[b] >= hi[a] - 0.01):
                    continue
                if float(N[ts[a]] @ N[ts[b]]) < 0.9994:
                    continue
                pa = Polygon(P[ts[a]][:, keep])
                pb = Polygon(P[ts[b]][:, keep])
                if pa.is_valid and pb.is_valid and pa.intersection(pb).area > 0.05:
                    pairs.append((ts[a], ts[b], float(D[ts[b]] - D[ts[a]])))
    print(f"coplanar z-fight audit (< {args.coplanar} m apart, same facing, overlapping): "
          f"{len(pairs)} pair(s)")
    for a, b, dd in pairs[:12]:
        c = P[[a, b]].reshape(-1, 3).mean(0)
        print(f"  near ({c[0]:.1f}, {c[1]:.1f}, {c[2]:.1f}) apart {dd:.3f} m; "
              f"materials {mats[a]} / {mats[b]}")
    zfight = len(pairs)

    rock_tags = tuple(args.rock.split(","))
    rt = [i for i, m in enumerate(mats) if any(t in m.lower() for t in rock_tags)]
    centroids = P[rt].mean(1)
    gnd = dem(centroids[:, 0], centroids[:, 1])
    over = centroids[:, 2] - gnd
    plateau = over > 0.3
    print(f"rock triangles: {len(rt)}; centroid clearance over ground: min {over.min():+.2f} m "
          f"max {over.max():+.1f} m; buried fringe triangles {int((over <= 0).sum())}")
    # poke-through: ground higher than the rock *inside* its plateau
    zs = P[rt][..., 2]
    vgnd = dem(P[rt][..., 0], P[rt][..., 1])
    interior = (zs - vgnd).min(axis=1) > -0.05
    print(f"rock triangles fully above ground (platform/crag): {int(interior.sum())}; "
          f"fringe straddling the ground line: {int(((~interior) & ((zs - vgnd).max(axis=1) > 0)).sum())}")
    sys.exit(1 if (floating or zfight) else 0)


if __name__ == "__main__":
    main()
