"""Measure an undercarriage while it moves, and draw a contact sheet (spec 0136).

    flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
        --python tools/blender/audit_gear.py -- <id> [<id> ...] [--draft] [--sheet] [--json <file>]

Reads the shipped GLB and gear.json (or the draft of build_gear.py in build/gear/<id>/) and moves the legs with the same
mathematics as the game. The sheet goes to build/gear/<id>/sheet.png: columns are gear positions, rows are views. Gear is
orange, doors are green, braces and jacks blue, wells dark.

Checks (limits in LIMITS):
  poke      points of gear that come out of the upper skin of the wing, nacelle or fuselage, over the whole travel
  side      points of a nose or tail leg that come out of the side of the fuselage
  clash     pairs of triangles where wheel or leg cut through the skin (more than 15 cm from the trunnion) or through a door
  exposed   share of the wheel that is seen from below with the gear up, against "stowed" of gear_reference.toml
  open_cm2  area of the wells seen from below with the gear up
  link_mm   distance by which a brace cannot follow the leg
  contact   wheel against the contact point in aircraft.json; track, wheelbase and tyres against gear_reference.toml
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import tomllib
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools" / "blender")]
import gear_kinematics as gk  # noqa: E402

STEPS = 25
UP, DOWN = Vector((0, 0, 1)), Vector((0, 0, -1))
SKY = [UP] + [Vector((x, y, 1)).normalized() for x in (-1, 0, 1) for y in (-1, 0, 1) if x or y] + [Vector((x, y, .4)).normalized() for x, y in ((1, 0), (-1, 0), (0, 1), (0, -1))]
SWAP = np.array(((1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)), float)
LIMITS = {"poke": 0, "side": 0, "clash_wheel": 0, "clash_leg": 6, "clash_door": 10, "bay_out": 250, "bay_top_cm2": 25, "hollow_cm2": 150, "link_mm": 1.0, "contact_mm": 20.0,
          "track_pct": 4.0, "wheelbase_pct": 4.0, "tyre_pct": 6.0, "third_tyre_pct": 8.0}
EXPOSED = {"flush": (0.0, 0.02), "partly-exposed": (0.03, 0.85), "exposed": (0.05, 1.0)}


def to_blender(m: np.ndarray) -> Matrix:
    return Matrix((SWAP.T @ m @ SWAP).tolist())


def world_tris(o: bpy.types.Object) -> np.ndarray:
    me = o.data
    me.calc_loop_triangles()
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    idx = np.empty(len(me.loop_triangles) * 3, int)
    me.loop_triangles.foreach_get("vertices", idx)
    m = np.array(o.matrix_world)
    return (co.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3])[idx].reshape(-1, 3, 3)


def tree(tris: np.ndarray) -> BVHTree:
    return BVHTree.FromPolygons([tuple(p) for p in tris.reshape(-1, 3)], [(i, i + 1, i + 2) for i in range(0, 3 * len(tris), 3)])


def crossing(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """A point on the line where two triangles cut each other (centre of the smaller one if they only touch)."""
    pts = []
    for s, t in ((a, b), (b, a)):
        n = np.cross(t[1] - t[0], t[2] - t[0])
        d = (s - t[0]) @ n
        for i in range(3):
            j = (i + 1) % 3
            if d[i] * d[j] < 0:
                q = s[i] + (s[j] - s[i]) * d[i] / (d[i] - d[j])
                side = [np.cross(t[(k + 1) % 3] - t[k], q - t[k]) @ n for k in range(3)]
                if min(side) >= 0:
                    pts.append(q)
    if pts:
        return np.mean(pts, axis=0)
    size = [np.linalg.norm(np.cross(t[1] - t[0], t[2] - t[0])) for t in (a, b)]
    return (a if size[0] <= size[1] else b).mean(0)


def samples(tris: np.ndarray, step: float = .03) -> tuple[np.ndarray, np.ndarray]:
    """Points on the triangles and the area each one stands for."""
    pts, area = [], []
    size = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1) / 2
    for t, a in zip(tris, size):
        n = max(1, min(40, int(math.ceil(a / step ** 2))))
        k = np.arange(n) + .5
        r1, r2 = np.sqrt(k / n), (k * .61803398875) % 1.0
        pts.append((1 - r1)[:, None] * t[0] + (r1 * (1 - r2))[:, None] * t[1] + (r1 * r2)[:, None] * t[2])
        area.append(np.full(n, a / n))
    return np.concatenate(pts), np.concatenate(area)


def fall(cover: BVHTree, p: Vector) -> float | None:
    """Distance to the skin below; a second ray 8 mm away, because the first can fall through the seam of a door."""
    d = cover.ray_cast(p, DOWN)[3]
    return d if d is not None else cover.ray_cast(p + Vector((.008, .006, 0)), DOWN)[3]


class Aircraft:
    def __init__(self, aircraft: str, draft: bool) -> None:
        self.id = aircraft
        base = ROOT / "game/assets/aircraft" / aircraft
        work = ROOT / "build/gear" / aircraft
        glb = work / f"{aircraft}_lod0.glb" if draft else base / "model" / f"{aircraft}_lod0.glb"
        self.gear = gk.load((work if draft else base) / "gear.json")
        self.spec = json.loads((base / "aircraft.json").read_text(encoding="utf-8"))
        ref = ROOT / "art/aircraft" / aircraft / "gear_reference.toml"
        self.ref = tomllib.loads(ref.read_text(encoding="utf-8")) if ref.exists() else {}
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(glb))
        bpy.context.view_layer.update()
        self.names = {}
        for i, leg in enumerate(self.gear["legs"]):
            for m in leg["movers"]:
                self.names[m["node"]] = (i, "door" if m.get("airframe") else "leg")
            for k in leg.get("links", ()):
                self.names[k["node"]] = self.names[k["node2"]] = (i, "link")
        self.parts = {}  # node -> [(object, kind)]
        self.skin_objects, self.bays, self.rest = [], [], []
        for o in [o for o in bpy.data.objects if o.type == "MESH" and o.data.polygons]:
            node = o
            while node is not None and node.name not in self.names:
                node = node.parent
            if node is not None:
                kind = self.names[node.name][1]
                if kind == "leg" and ("_skin" in o.name or "_lining" in o.name):
                    kind = "door"
                if "Wheel" in node.name:
                    kind = "wheel"
                self.parts.setdefault(node.name, []).append((o, kind))
            elif o.name.startswith("ExteriorGearBay"):
                self.bays.append(o)
            elif any(m and "airframe" in m.name for m in o.data.materials):
                self.skin_objects.append(o)
            else:
                self.rest.append(o)
        missing = [n for n in self.names if n not in bpy.data.objects]
        if missing:
            raise SystemExit(f"[audit] {aircraft}: nodes of gear.json are missing in the GLB: {missing}")
        self.skin_tris = np.concatenate([world_tris(o) for o in self.skin_objects])
        self.skin = tree(self.skin_tris)
        self.zero = {}
        poses = {}
        for leg in self.gear["legs"]:
            poses.update(gk.pose(leg, 0.0)[0])
        for node, items in self.parts.items():
            inv = np.linalg.inv(np.array(to_blender(poses[node])))
            for o, kind in items:
                t = world_tris(o)
                self.zero[o.name] = (np.c_[t.reshape(-1, 3), np.ones(3 * len(t))] @ inv.T)[:, :3]

    def posed(self, t: float) -> tuple[dict[str, tuple[np.ndarray, str, int]], float]:
        """Triangles in the world for every visible gear mesh: name -> (tris, kind, leg index)."""
        out, worst = {}, 0.0
        for i, leg in enumerate(self.gear["legs"]):
            poses, shown, error = gk.pose(leg, t)
            worst = max(worst, error)
            for node, m in poses.items():
                if not shown[node]:
                    continue
                w = np.array(to_blender(m))
                for o, kind in self.parts.get(node, ()):
                    p = self.zero[o.name]
                    out[o.name] = ((p @ w[:3, :3].T + w[:3, 3]).reshape(-1, 3, 3), kind, i)
        return out, worst

    # --- numbers ------------------------------------------------------------------------------

    def measure(self) -> dict:
        r = {"id": self.id, "poke": 0, "side": 0, "clash_wheel": 0, "clash_leg": 0, "clash_door": 0, "link_mm": 0.0, "where": {}}
        legs = self.gear["legs"]
        pivots = [Vector((*np.array(to_blender(gk.affine(np.eye(3), g["movers"][0]["pivot"])))[:3, 3],)) for g in legs]
        moving = [any("deg" in m or "move" in m for m in g["movers"]) for g in legs]

        def note(key: str, n: int, t: float, what: str, at) -> None:
            if n > r[key]:
                r[key] = n
                r["where"][key] = f"t={t:.2f} {what} at ({at[0]:.2f}, {at[1]:.2f}, {at[2]:.2f})"

        for step in range(STEPS):
            t = step / (STEPS - 1)
            parts, error = self.posed(t)
            r["link_mm"] = max(r["link_mm"], error * 1000)
            doors = {}
            for name, (tris, kind, i) in parts.items():
                if kind == "door":
                    doors.setdefault(i, []).append(tris)
            door_tris = {i: np.concatenate(v) for i, v in doors.items()}
            door_trees = {i: tree(v) for i, v in door_tris.items()}
            for name, (tris, kind, i) in parts.items():
                if not moving[i]:
                    continue
                pts, _ = samples(tris)
                bad = [p for p in pts if self.skin.ray_cast(Vector(p) + UP * .002, UP)[0] is None
                       and (h := self.skin.ray_cast(Vector(p), DOWN))[0] is not None and h[3] > .004 and (Vector(p) - pivots[i]).length > .02]
                if bad:
                    note("poke", len(bad), t, name, bad[len(bad) // 2])
                if legs[i]["id"] == "third" and kind != "door":
                    out = []
                    for p in pts:
                        if abs(p[0]) < .01 or (Vector(p) - pivots[i]).length < .1:
                            continue
                        belly = self.skin.ray_cast(Vector((0, p[1], -30)), UP)[0]
                        if belly is None or p[2] < belly.z + .03:
                            continue
                        h = self.skin.ray_cast(Vector(p), Vector((-math.copysign(1, p[0]), 0, 0)), abs(p[0]))
                        if h[0] is not None and h[1].x * p[0] > 0:
                            out.append(p)
                    if out:
                        note("side", len(out), t, name, out[0])
                if kind == "door":
                    continue
                own = tree(tris)
                key = "clash_wheel" if kind == "wheel" else "clash_leg"
                hits = [crossing(tris[a], self.skin_tris[b]) for a, b in own.overlap(self.skin)]
                hits = [h for h in hits if (Vector(h) - pivots[i]).length > .15]
                if hits:
                    note(key, len(hits), t, f"{name} through the skin", hits[len(hits) // 2])
                if i in door_trees:
                    hits = [crossing(tris[a], door_tris[i][b]) for a, b in own.overlap(door_trees[i])]
                    hits = [h for h in hits if (Vector(h) - pivots[i]).length > .15]
                    carried = kind != "wheel" and any("_skin" in n and n.split("_")[0] in name for n in parts)
                    if hits and not carried:
                        note("clash_door", len(hits), t, f"{name} through a door", hits[len(hits) // 2])
        r["hollow_cm2"] = self._hollow(r)
        self._stowed(r)
        self._reference(r)
        r["fail"] = self._verdict(r)
        return r

    def _hollow(self, r: dict) -> int:
        """Area whose back can be seen with the gear down: the game does not draw backs, so there you look through the part."""
        parts, _ = self.posed(0.0)
        solid = tree(np.concatenate([t for t, _, _ in parts.values()] + [world_tris(o) for o in (*self.skin_objects, *self.bays, *self.rest)]))
        total, worst = 0.0, (0.0, "", None)
        for name, (tris, kind, _) in parts.items():
            seen, at = 0.0, None
            for tri in tris:
                n = np.cross(tri[1] - tri[0], tri[2] - tri[0])
                size = np.linalg.norm(n)
                if size < 2e-7:
                    continue
                p, back = Vector(tri.mean(0)), Vector(-n / size)
                if solid.ray_cast(p + back * .001, back, 6.0)[0] is None:
                    seen, at = seen + size / 2, p
            total += seen
            if seen > worst[0]:
                worst = seen, name, at
        if worst[1]:
            r["where"]["hollow"] = f"{worst[0] * 1e4:.0f} cm2 of {worst[1]}, for example at ({worst[2].x:.2f}, {worst[2].y:.2f}, {worst[2].z:.2f})"
        return round(total * 1e4)

    def _stowed(self, r: dict) -> None:
        parts, _ = self.posed(1.0)
        all_tris = [t for t, _, _ in parts.values()] + [world_tris(o) for o in self.skin_objects]
        cover = tree(np.concatenate(all_tris))
        full, _ = self.posed(0.0)
        r["exposed"], r["struts"], r["open_cm2"] = {}, {}, 0.0
        for i, leg in enumerate(self.gear["legs"]):
            total = seen = 0.0
            for name, (tris, kind, k) in full.items():
                if k != i or kind != "wheel":
                    continue
                total += samples(tris)[1].sum() / 2
                if name in parts:
                    pts, area = samples(parts[name][0])
                    seen += sum(a for p, a in zip(pts, area) if fall(cover, Vector(p) + DOWN * .002) is None)
            r["exposed"][leg["id"]] = round(seen / total, 3) if total else 0.0
            # Struts and braces that come out through closed doors, also through a door on the same leg.
            struts, spot = 0.0, None
            for name, (tris, kind, k) in parts.items():
                if k == i and kind in ("leg", "link"):
                    for p, a in zip(*samples(tris)):
                        if fall(cover, Vector(p) + DOWN * .002) is None:
                            struts, spot = struts + a, (name, p)
            r["struts"][leg["id"]] = round(struts * 1e4)
            if spot and struts > 3e-3:
                r["where"][f"struts {leg['id']}"] = "%s seen from below with the gear up at (%.2f, %.2f, %.2f)" % (spot[0], *spot[1])
        for o in self.bays:
            tris = world_tris(o)
            n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
            # Only roofs: a wall stands in the seam of the door, and a ray along it always finds the way out.
            tris = tris[np.abs(n[:, 2]) > .5 * np.maximum(np.linalg.norm(n, axis=1), 1e-12)]
            if not len(tris):
                continue
            pts, area = samples(tris)
            r["open_cm2"] += 1e4 * sum(a for p, a in zip(pts, area) if fall(cover, Vector(p) + DOWN * .002) is None)
        r["open_cm2"] = round(r["open_cm2"])
        # Walls and roofs of a well that hang below the closed skin.
        shut = tree(np.concatenate([t for t, kind, _ in parts.values() if kind == "door"] + [world_tris(o) for o in self.skin_objects]))
        r["bay_out"] = 0
        walls = [world_tris(o) for o in self.bays if "wheel_well" in o.name]
        roofs = None
        if walls:
            t = np.concatenate(walls)
            n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
            t = t[np.abs(n[:, 2]) > .5 * np.maximum(np.linalg.norm(n, axis=1), 1e-12)]
            roofs = tree(t) if len(t) else None
        for o in self.bays:
            if "wheel_well" not in o.name:  # a turbocharger or a fairing belongs outside
                continue
            for p in samples(world_tris(o))[0]:
                q = Vector(p)
                up = shut.ray_cast(q, UP, .12)
                # Close under a skin that looks down, and open below: rays beside it too, because walls stand in the seams of the doors.
                roof = roofs.ray_cast(q + UP * .002, UP, .12)[3] if roofs else None
                if up[0] is not None and up[1].z < -.3 and up[3] > .004 and (roof is None or roof > up[3]) and all(
                        shut.ray_cast(q + Vector((dx, dy, 0)), DOWN)[0] is None for dx, dy in ((0, 0), (.015, 0), (-.015, 0), (0, .015), (0, -.015))):
                    # Inside an open bay the walls of the nacelle or fuselage stand on both sides.
                    sides = [(h, d) for d in (Vector((1, 0, 0)), Vector((-1, 0, 0))) if (h := shut.ray_cast(q, d, 1.5))[0] is not None]
                    if len(sides) == 2 and all(h[1].dot(d) > 0 for h, d in sides):
                        continue
                    r["bay_out"] += 1
                    r["where"]["bay_out"] = f"{o.name} below the closed skin at ({p[0]:.2f}, {p[1]:.2f}, {p[2]:.2f})"
        # Walls and roofs that come out of the top or the side of the aircraft: a point that sees the sky.
        r["bay_top_cm2"], spots = 0.0, {}
        solid = [o for o in self.rest if not any(k in o.name for k in ("Canopy", "Glass", "Prop", "Pane")) and not any(m and "glass" in m.name.lower() for m in o.data.materials)]
        shut_all = tree(np.concatenate([t for t, kind, _ in parts.values() if kind == "door"] + [world_tris(o) for o in self.skin_objects + self.bays + solid]))
        for o in self.bays:
            if "wheel_well" not in o.name:
                continue
            pts, area = samples(world_tris(o), .02)
            for p, a in zip(pts, area):
                q = Vector(p)
                free = [d for d in SKY if shut_all.ray_cast(q + d * .003, d)[0] is None]
                if len(free) >= 4:  # one or two free rays find their way out through a cockpit or a radiator duct
                    r["bay_top_cm2"] += a * 1e4
                    spots.setdefault((round(p[0] * 2), round(p[1] * 2)), []).append((a * 1e4, p, free[0]))
        for spot in sorted(spots.values(), key=lambda v: -sum(x[0] for x in v))[:4]:
            _, p, d = spot[len(spot) // 2]
            r["where"]["bay_top_cm2"] = r["where"].get("bay_top_cm2", "wells seen from above or beside:") + (
                f" {sum(x[0] for x in spot):.0f} cm2 at ({p[0]:.2f}, {p[1]:.2f}, {p[2]:.2f}) towards ({d.x:.1f}, {d.y:.1f}, {d.z:.1f});")
        r["bay_top_cm2"] = round(r["bay_top_cm2"])
        # Room of the stowed parts to the closed skin below and above: what to change when something sticks out.
        r["room"] = {}
        shell = tree(np.concatenate([t for t, kind, _ in parts.values() if kind == "door"] + [world_tris(o) for o in self.skin_objects]))
        for name, (tris, kind, i) in parts.items():
            if kind == "door":
                continue
            low = high = 9.0
            out, where = 0.0, None
            for p in samples(tris)[0]:
                q = Vector(p)
                down, up = fall(shell, q), shell.ray_cast(q, UP)[3]
                if down is None:
                    if up is not None and up > out:
                        out, where = up, p
                    continue
                low, high = min(low, down), min(high, up if up is not None else 9.0)
            text = f"below {low * 1000:.0f} mm, above {high * 1000:.0f} mm"
            if where is not None:
                text += f", OUT of the lower skin by {out * 1000:.0f} mm at ({where[0]:.2f}, {where[1]:.2f}, {where[2]:.2f})"
            r["room"][name] = text

    def fit(self, reach: float = .04, tries: int = 40000) -> str:
        """Best place for a main wheel that lies flat: the most room between the skin above and the doors below."""
        parts, _ = self.posed(1.0)
        legs = [g["id"] for g in self.gear["legs"]]
        wheel = [t for n, (t, kind, i) in parts.items() if kind == "wheel" and legs[i] == "mainR"]
        if not wheel:
            return "no stowed starboard wheel"
        pts = np.unique(np.concatenate(wheel).reshape(-1, 3).round(4), axis=0)
        hub = (pts.min(0) + pts.max(0)) / 2
        flat = np.linalg.svd(pts - pts.mean(0), full_matrices=False)[2][2]
        flat *= math.copysign(1, flat[2])
        if flat[2] < .8:
            return "the stowed wheel stands upright: nothing to fit between two skins"
        shell = tree(np.concatenate([t for t, kind, _ in parts.values() if kind == "door"] + [world_tris(o) for o in self.skin_objects]))
        size, cell = pts.max(0) - pts.min(0), .02
        xs = np.arange(hub[0] - size[0] / 2 - 2 * reach, hub[0] + size[0] / 2 + 2 * reach, cell)
        ys = np.arange(hub[1] - size[1] / 2 - 2 * reach, hub[1] + size[1] / 2 + 2 * reach, cell)
        room = np.full((len(xs), len(ys), 2), np.nan)
        for i, x in enumerate(xs):
            for j, y in enumerate(ys):
                q = Vector((x, y, hub[2] - ((x - hub[0]) * flat[0] + (y - hub[1]) * flat[1]) / flat[2]))
                for k, way in enumerate((DOWN, UP)):
                    if (h := shell.ray_cast(q, way)[0]) is not None:
                        room[i, j, k] = h.z
        rng, local = np.random.default_rng(1), pts - hub

        def clearance(v: np.ndarray) -> float:
            """v = shift x, y, z and tilt of the wheel."""
            c, s1, s2 = np.eye(3), v[3], v[4]
            c = np.array([[1, 0, s2], [0, 1, -s1], [-s2, s1, 1]]) / math.sqrt(1 + s1 * s1 + s2 * s2)
            q = local @ c.T + hub + v[:3]
            i = np.clip(((q[:, 0] - xs[0]) / cell).round().astype(int), 0, len(xs) - 1)
            j = np.clip(((q[:, 1] - ys[0]) / cell).round().astype(int), 0, len(ys) - 1)
            return float(min(np.nanmin(q[:, 2] - room[i, j, 0]), np.nanmin(room[i, j, 1] - q[:, 2])))

        span = np.array([reach, reach, .05, .12, .12])
        best, v = (now := clearance(np.zeros(5))), np.zeros(5)
        for n in range(tries):
            w = v + rng.normal(size=5) * span * (.5 * (1 - n / tries) + .02)
            w[:2] = np.clip(w[:2], -reach, reach)
            if (c := clearance(w)) > best:
                best, v = c, w
        axle = np.array([[1, 0, v[4]], [0, 1, -v[3]], [-v[4], v[3], 1]]) @ flat
        axle /= axle[2]
        p = hub + v[:3]
        return (f"room {now * 1000:.0f} mm now, {best * 1000:.0f} mm with stowed = [{p[0]:.3f}, {p[1]:.3f}, {p[2]:.3f}], "
                f"stowed_axle = [{axle[0]:.3f}, {axle[1]:.3f}, 1.0] (hub now at [{hub[0]:.3f}, {hub[1]:.3f}, {hub[2]:.3f}])")

    def _reference(self, r: dict) -> None:
        parts, _ = self.posed(0.0)
        wheels = {}
        for i, leg in enumerate(self.gear["legs"]):
            node = leg.get("wheel", {}).get("node")
            tris = [t for n, (t, kind, k) in parts.items() if k == i and kind == "wheel" and self._node(n) == node]
            if tris:
                p = np.concatenate(tris).reshape(-1, 3)
                pivot = next(m["pivot"] for m in leg["movers"] if m["node"] == node)
                hub = np.array(to_blender(gk.affine(np.eye(3), pivot)))[:3, 3]
                ax = np.array((leg["wheel"]["axis"][0], -leg["wheel"]["axis"][2], leg["wheel"]["axis"][1]))
                d = p - hub
                along = d @ ax
                radius = np.linalg.norm(d - along[:, None] * ax, axis=1)
                tyre = radius > radius.max() * .6
                wheels[leg["id"]] = {"hub": hub, "dia": 2 * radius.max(), "width": np.ptp(along[tyre]), "low": p[:, 2].min()}
        contacts = [c["contact"] for c in self.spec["gear"]]
        worst = 0.0
        if "mainR" in wheels and "third" in wheels:
            # The origin of the model is not always the centre of gravity, so a contact point may lie ahead of or behind the
            # wheel that is drawn. What counts: the ground line through both contacts carries both wheels, and the track.
            m, k = wheels["mainR"], wheels["third"]
            slope = (k["low"] - m["low"]) / (k["hub"][1] - m["hub"][1])
            want = []
            for leg, c in (("mainL", contacts[0]), ("mainR", contacts[1]), ("third", contacts[2])):
                w = wheels[leg]
                x = w["hub"][1] if abs(w["hub"][1] - c[0]) < .15 else c[0]
                z = -(m["low"] + slope * (x - m["hub"][1]))
                want.append([round(float(v), 3) for v in (x, w["hub"][0], z)])
                worst = max(worst, 1000 * abs(z - c[2]), 1000 * abs(w["hub"][0] - c[1]))
                r["where"][f"contact {leg}"] = (f"wheel [{w['hub'][1]:.3f}, {w['hub'][0]:.3f}, {-w['low']:.3f}], aircraft.json "
                                                 f"[{c[0]:.3f}, {c[1]:.3f}, {c[2]:.3f}], should be {want[-1]}")
            r["contacts"] = want
            r["ground_deg"] = round(math.degrees(math.atan(slope)), 1) * (-1 if k["hub"][1] < m["hub"][1] else 1)
        r["contact_mm"] = round(worst, 1)
        r["size"] = {k: {"dia": round(float(v["dia"]), 3), "width": round(float(v["width"]), 3)} for k, v in wheels.items()}
        if "mainL" in wheels and "mainR" in wheels:
            r["track"] = round(float(wheels["mainR"]["hub"][0] - wheels["mainL"]["hub"][0]), 3)
            if "third" in wheels:
                r["wheelbase"] = round(float(abs(wheels["mainR"]["hub"][1] - wheels["third"]["hub"][1])), 3)
        main, third = self.ref.get("main", {}), self.ref.get("third", {})

        def pct(have, want) -> float:
            return round(100 * abs(have - want) / want, 1) if have and want else 0.0

        r["track_pct"] = pct(r.get("track"), main.get("track_m"))
        r["wheelbase_pct"] = pct(r.get("wheelbase"), third.get("wheelbase_m"))
        r["tyre_pct"] = max(pct(wheels.get("mainR", {}).get("dia"), main.get("tyre_diameter_m")),
                            pct(wheels.get("mainR", {}).get("width"), main.get("tyre_width_m")) / 3)
        r["third_tyre_pct"] = max(pct(wheels.get("third", {}).get("dia"), third.get("tyre_diameter_m")),
                                  pct(wheels.get("third", {}).get("width"), third.get("tyre_width_m")) / 3)

    def _node(self, mesh: str) -> str | None:
        return next((n for n, items in self.parts.items() if any(o.name == mesh for o, _ in items)), None)

    def _verdict(self, r: dict) -> list[str]:
        accept = self.ref.get("accept", {})
        out = [f"{k} {r[k]} > {v}" for k, v in LIMITS.items() if r.get(k, 0) > accept.get(k, v)]
        for leg, share in r["exposed"].items():
            want = self.ref.get("third" if leg == "third" else "main", {})
            if not want.get("retracts", True) or "stowed" not in want:
                continue
            lo, hi = EXPOSED.get(want["stowed"], (0, 1))
            if not lo <= share <= hi:
                out.append(f"exposed {leg} {share:.0%}, reference says {want['stowed']}")
            if want["stowed"] == "flush" and r["struts"][leg] > accept.get("struts_cm2", 30):
                out.append(f"struts of {leg} show {r['struts'][leg]} cm2 with the gear up")
        if self.ref.get("main", {}).get("stowed") == "flush" and self.ref.get("third", {}).get("stowed", "flush") == "flush" and r["open_cm2"] > 150:
            out.append(f"open wells {r['open_cm2']} cm2 with the gear up")
        if any(x["id"].startswith("main") for x in self.gear["legs"]):
            moves = {x["id"]: any("deg" in m or "move" in m for m in x["movers"]) for x in self.gear["legs"]}
            for leg, m in moves.items():
                want = self.ref.get("third" if leg == "third" else "main", {}).get("retracts")
                if want is not None and want != m and not accept.get("third_fixed" if leg == "third" else "main_motion"):
                    out.append(f"{leg} {'moves' if m else 'is fixed'}, reference says {'retracts' if want else 'fixed'}")
        return out

    # --- pictures -----------------------------------------------------------------------------

    def sheet(self, path: Path, columns=(0.0, .3, .6, .85, 1.0), size=(230, 190), zoom: float = 1.0, only: str = "",
              at: tuple[float, float, float, float] | None = None) -> None:
        sc = bpy.context.scene
        colours = {"wheel": (.85, .25, .05, 1), "leg": (1, .45, .1, 1), "door": (.35, .75, .35, 1), "link": (.15, .45, .95, 1)}
        for o in [*self.skin_objects, *self.rest]:
            low = o.name.lower()
            o.color = (.72, .74, .76, 1)
            o.hide_render = any(s in low for s in ("glass", "propdisc", "cockpitinterior", "canopy"))
        for o in self.bays:
            o.color = (.30, .30, .20, 1)
        for items in self.parts.values():
            for o, kind in items:
                o.color = colours[kind]
        sc.render.engine = "BLENDER_WORKBENCH"
        sh = sc.display.shading
        sh.light, sh.color_type, sh.show_cavity, sh.show_backface_culling = "STUDIO", "OBJECT", True, False
        sc.world = bpy.data.worlds.new("w")
        sc.world.color = (.93, .95, .98)
        sc.view_settings.view_transform = "Standard"
        sc.render.resolution_x, sc.render.resolution_y = size
        cam = bpy.data.cameras.new("c")
        cam.type, cam.clip_end = "ORTHO", 500
        co = bpy.data.objects.new("c", cam)
        sc.collection.objects.link(co)
        sc.camera = co
        full, _ = self.posed(0.0)
        main = np.concatenate([t.reshape(-1, 3) for n, (t, k, i) in full.items() if self.gear["legs"][i]["id"] != "third"])
        star = main[main[:, 0] < 0]
        third = [t.reshape(-1, 3) for n, (t, k, i) in full.items() if self.gear["legs"][i]["id"] == "third"]
        third = np.concatenate(third) if third else np.zeros((1, 3))
        cm, cl, ct = (Vector((p.min(0) + p.max(0)) / 2) for p in (main, star, third))
        wide, tall = np.ptp(main[:, 0]), np.ptp(main[:, 2])
        nose = ct.y > cm.y
        reach = max(np.ptp(third[:, 1]), np.ptp(third[:, 2]), .5)
        views = (("front", Vector((0, 1, -.05)), Vector((0, cm.y, cm.z + tall * .25)), wide * 1.3),
                 ("below", Vector((.5, .6, -.62)), Vector((0, cm.y, cm.z + tall * .35)), wide * 1.35),
                 ("side", Vector((-1, 0, 0)), Vector((cl.x, cl.y, cl.z + tall * .2)), tall * 2.1),
                 ("above", Vector((-.25, -.4, .88)), Vector((0, cm.y, main[:, 2].max())), wide * 1.4),
                 ("third", Vector((-.8, .4 if nose else -.4, -.35)), ct + Vector((0, 0, reach * .15)), reach * 2.2))
        views = tuple(v for v in views if only in ("", v[0]))
        if at:
            views = tuple((n, d, Vector(at[:3]), at[3]) for n, d, _, _ in views)
        w, h = size
        out = np.ones((h * len(views), w * len(columns), 4), np.float32)
        tmp = path.parent / "_view.png"
        for c, t in enumerate(columns):
            for leg in self.gear["legs"]:
                poses, shown, _ = gk.pose(leg, t)
                for node, m in poses.items():
                    bm = to_blender(m)
                    for o, _k in self.parts.get(node, ()):
                        o.hide_render = not shown[node]
                        o.matrix_world = bm @ self.base(node, o)
            for v, (_, d, target, scale) in enumerate(views):
                d = d.normalized()
                cam.ortho_scale = scale / zoom
                co.matrix_world = Matrix.Translation(target + d * 60) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4()
                sc.render.filepath = str(tmp)
                bpy.ops.render.render(write_still=True)
                img = bpy.data.images.load(str(tmp))
                px = np.array(img.pixels[:], np.float32).reshape(h, w, 4)
                bpy.data.images.remove(img)
                row = len(views) - 1 - v
                out[row * h:(row + 1) * h, c * w:(c + 1) * w] = px
        tmp.unlink(missing_ok=True)
        out[:, w - 1::w, :3] = out[h - 1::h, :, :3] = .55
        img = bpy.data.images.new("sheet", out.shape[1], out.shape[0])
        img.pixels = out.ravel()
        img.filepath_raw, img.file_format = str(path), "PNG"
        img.save()

    def base(self, node: str, o: bpy.types.Object) -> Matrix:
        if not hasattr(self, "_base"):
            poses = {}
            for leg in self.gear["legs"]:
                poses.update(gk.pose(leg, 0.0)[0])
            self._base = {x.name: to_blender(poses[n]).inverted() @ x.matrix_world.copy() for n, items in self.parts.items() for x, _ in items}
        return self._base[o.name]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("aircraft", nargs="+")
    parser.add_argument("--draft", action="store_true")
    parser.add_argument("--sheet", action="store_true")
    parser.add_argument("--zoom", type=float, default=1.0)
    parser.add_argument("--view", nargs=2, metavar=("VIEW", "T"), help="one large picture (front, below, side, above, third) at one position")
    parser.add_argument("--at", nargs=4, type=float, metavar=("X", "Y", "Z", "WIDTH"), help="centre and width in metres of the --view picture")
    parser.add_argument("--json", type=Path)
    parser.add_argument("--fit", action="store_true", help="search the best stowed place of a wheel that lies flat in the wing")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    results = []
    for aircraft in args.aircraft:
        a = Aircraft(aircraft, args.draft)
        r = a.measure()
        results.append(r)
        print(f"[audit] {aircraft}: {'PASS' if not r['fail'] else 'FAIL'} " + ", ".join(
            f"{k}={r[k]}" for k in ("poke", "side", "clash_wheel", "clash_leg", "clash_door", "bay_out", "bay_top_cm2", "hollow_cm2", "open_cm2", "contact_mm", "track_pct",
                                    "wheelbase_pct", "tyre_pct", "third_tyre_pct")) + f", exposed={r['exposed']}, struts={r['struts']}")
        for f in r["fail"]:
            print(f"[audit]   FAIL {f}")
        for k, v in r["where"].items():
            print(f"[audit]   {k}: {v}")
        for k, v in r["room"].items():
            if "MainL" not in k and not k.split("_")[0].endswith("L"):
                print(f"[audit]   stowed {k}: {v}")
        print(f"[audit]   sizes {r['size']} track {r.get('track')} wheelbase {r.get('wheelbase')} ground angle {r.get('ground_deg')}")
        if args.fit:
            print(f"[audit]   fit {a.fit()}")
        if args.view:
            out = ROOT / "build/gear" / aircraft / f"view_{args.view[0]}.png"
            a.sheet(out, (float(args.view[1]),), (1000, 800), args.zoom, args.view[0], args.at)
            print(f"[audit]   view {out}")
        if args.sheet:
            out = ROOT / "build/gear" / aircraft / "sheet.png"
            out.parent.mkdir(parents=True, exist_ok=True)
            a.sheet(out, zoom=args.zoom)
            print(f"[audit]   sheet {out}")
    if args.json:
        args.json.write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")
    if any(r["fail"] for r in results):
        sys.exit(1)


if __name__ == "__main__":
    main()
