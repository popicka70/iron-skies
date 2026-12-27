"""Build the undercarriage of a finished aircraft from ``art/aircraft/<id>/gear.toml`` (spec 0136).

    flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
        --python tools/blender/build_gear.py -- <id> [--draft]

The shipped .blend is the source: old gear parts go, old openings are closed, wells and doors are cut from the skin, legs
and wheels are built, and the motion is written to ``game/assets/aircraft/<id>/gear.json``. Every run starts from the same
base scene (``base`` in the spec: Git LFS object id), so a run can be repeated. ``--draft`` writes the GLB and gear.json to
``build/gear/<id>/`` only. The spec format is described in ``docs/landing-gear.md``.
100% original builder (Protected ADR-0015).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools" / "blender")]
import gear_kinematics as gk  # noqa: E402
from gear_kit import Kit, circle  # noqa: E402
from gear_skin import NORMAL, Plane, Skin, inside, liner, shrink, thicken  # noqa: E402
from skin_lay import lay  # noqa: E402
from skin_tip import tip  # noqa: E402

COLOURS = {"wheel_well": (.16, .19, .15), "wheel_well_rib": (.24, .27, .22), "door_inner": (.24, .27, .22)}
SMOOTH_DEG = 38.0


def fail(message: str) -> None:
    raise SystemExit(f"[gear] ERROR: {message}")


# --- base scene ------------------------------------------------------------------------------------

def base_scene(aircraft: str, spec: dict) -> Path:
    """The .blend before any gear work, from the local LFS store or the cache."""
    oid = spec["base"]
    cache = Path.home() / ".cache/iron-skies/gear/base" / f"{oid}.blend"
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        common = subprocess.check_output(["git", "rev-parse", "--git-common-dir"], cwd=ROOT, text=True).strip()
        stored = (ROOT / common / "lfs/objects" / oid[:2] / oid[2:4] / oid).resolve()
        if stored.exists():
            shutil.copyfile(stored, cache)
        else:
            size = spec.get("base_size", 0)
            pointer = f"version https://git-lfs.github.com/spec/v1\noid sha256:{oid}\nsize {size}\n"
            data = subprocess.run(["git", "lfs", "smudge"], input=pointer.encode(), cwd=ROOT, capture_output=True, check=True).stdout
            if data[:7] != b"BLENDER" and data[:4] != b"\x28\xb5\x2f\xfd":
                fail(f"{aircraft}: base scene {oid[:12]} is not in the LFS store")
            cache.write_bytes(data)
    return cache


def open_base(aircraft: str, spec: dict, work: Path) -> None:
    shutil.copyfile(base_scene(aircraft, spec), work)
    bpy.ops.wm.open_mainfile(filepath=str(work))
    textures = ROOT / "game/assets/aircraft" / aircraft / "model/textures"
    for img in bpy.data.images:
        if img.source == "FILE" and not img.packed_file and not os.path.exists(bpy.path.abspath(img.filepath)):
            path = textures / os.path.basename(img.filepath)
            if not path.exists():
                fail(f"texture {path}")
            img.filepath = str(path)
            img.reload()


# --- helpers ---------------------------------------------------------------------------------------

def to_godot(p) -> list[float]:
    return [round(float(p[0]), 5), round(float(p[2]), 5), round(-float(p[1]), 5)]


def mirrored(p, side: int) -> Vector:
    return Vector((p[0] * side, p[1], p[2]))


def material(name: str, spec: dict) -> bpy.types.Material:
    mat = bpy.data.materials.get(name)
    custom = spec.get("materials", {}).get(name)
    if mat is None or custom:
        rgb = custom or COLOURS.get(name)
        if rgb is None:
            fail(f"material {name} is not in the scene and has no colour in [materials]")
        if mat is None:
            mat = bpy.data.materials.new(name)
            mat.use_nodes = True
        node = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if node is None:
            fail(f"material {name} has no principled shader")
        # Values in the spec are what the eye sees (sRGB).
        lin = [((c + .055) / 1.055) ** 2.4 if c > .04045 else c / 12.92 for c in rgb[:3]]
        node.inputs["Base Color"].default_value = (*lin, 1)
        node.inputs["Roughness"].default_value = .62
        node.inputs["Metallic"].default_value = 0.0
    mat.use_backface_culling = "airframe" in name
    return mat


def is_gear(o: bpy.types.Object) -> bool:
    while o is not None:
        if o.name.startswith(("Gear", "TailWheelDoors", "OLD_")):
            return True
        o = o.parent
    return False


def skins() -> list[bpy.types.Object]:
    out = []
    for o in bpy.data.objects:
        if o.type != "MESH" or is_gear(o) or o.name.startswith(("Prop", "Spinner", "Canopy", "Needle", "PilotLod", "ExtCap", "ExtYaw")):
            continue
        if any(c.name.upper() == "COCKPIT" for c in o.users_collection):
            continue
        if any(m and "airframe" in m.name for m in o.data.materials):
            out.append(o)
    return sorted(out, key=lambda o: o.name)


def outline_of(d: dict) -> list[tuple[float, float]]:
    """``outline`` is a list of points; an entry ``["arc", cx, cy, r, start, end]`` adds an arc."""
    out = []
    for p in d["outline"]:
        out += circle(*p[1:4], *(p[4:6] or (0, 360)), n=p[6] if len(p) > 6 else 18) if p[0] == "arc" else [tuple(p)]
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(out, [*out[1:], out[0]]))
    return out if area > 0 else out[::-1]


def keys_of(d: dict, value: float, window=(0.0, 1.0)) -> list[list[float]]:
    """Keys as (t, fraction) in the spec -> (t, value)."""
    if "keys" in d:
        return [[t, f * value] for t, f in d["keys"]]
    a, b = d.get("window", window)
    return [[a, 0.0], [b, value]]


class Leg:
    """One leg (starboard, port or centre): nodes, geometry, doors and links."""

    def __init__(self, name: str, d: dict, side: int, spec: dict) -> None:
        self.kind, self.d, self.side, self.spec = name, d, side, spec
        self.suffix = "" if name == "third" else ("R" if side > 0 else "L")
        self.root = "GearTail" if name == "third" else "GearMain" + self.suffix
        self.kit = Kit(side)
        self.movers: list[dict] = []
        self.links: list[dict] = []
        self.skin_meshes: list[tuple[str, str, bmesh.types.BMesh]] = []  # node, material, mesh in the gear-down pose
        self.static: list[tuple[str, bmesh.types.BMesh]] = []  # material, mesh fixed to the airframe

    # Names in the spec have no side; the four contract names stay as the game knows them.
    def node(self, name: str) -> str:
        if self.kind == "third":
            return {"GearMain": "GearTail", "GearWheel": self.d.get("wheel_node", "GearWheelTail")}.get(name, name)
        return name + self.suffix

    def index(self, node: str) -> int:
        for i, m in enumerate(self.movers):
            if m["node"] == node:
                return i
        fail(f"{self.root}: node {node} is not defined; have {[m['node'] for m in self.movers]}")
        return -1

    def mover(self, name: str, pivot, parent: str | None, airframe: bool = False, **motion) -> dict:
        m = {"node": self.node(name), "parent": self.index(self.node(parent)) if parent else -1,
             "pivot": to_godot(mirrored(pivot, self.side))}
        if airframe:
            m["airframe"] = True
        if motion.get("deg"):
            # A mirrored rotation: the axis is a pseudovector.
            ax = motion["axis"]
            m["axis"] = to_godot(Vector((ax[0], ax[1] * self.side, ax[2] * self.side)).normalized())
            base = motion["deg"][0][1]
            m["deg"] = [[round(t, 4), round(v - base, 4)] for t, v in motion["deg"]]
        if motion.get("move"):
            m["dir"] = to_godot(mirrored(Vector(motion["dir"]).normalized(), self.side))
            m["move"] = [[round(t, 4), round(v, 5)] for t, v in motion["move"]]
        if motion.get("oleo"):
            up = mirrored(Vector(motion["dir_oleo"]).normalized(), self.side)
            m["oleo"] = {"dir": to_godot(up), "max": motion["oleo"]}
        if motion.get("hide"):
            m["hide"] = motion["hide"]
        self.movers.append(m)
        return m

    # --- legs ---------------------------------------------------------------------------------

    def build_leg(self) -> None:
        d = self.d
        if not d.get("retracts", True):
            self.mover("GearMain", d["pivot"], None)
        else:
            axis, deg = swing(d)
            self.mover("GearMain", d["pivot"], None, axis=axis, deg=keys_of(d, deg, (0.0, 1.0)), hide=d.get("hide"))
            if "stowed" in d and self.side > 0:
                p, slide = Vector(d["pivot"]), sum(abs(n.get("move", 0)) for n in d.get("node", ()))
                have, want = (Vector(d["wheel"]) - p).length, (Vector(d["stowed"]) - p).length
                print(f"[gear] {self.root}: swing {deg:.1f} deg about ({axis.x:.3f}, {axis.y:.3f}, {axis.z:.3f}); leg {have:.3f} m, "
                      f"stowed point {want:.3f} m from the trunnion, nodes slide {slide:.3f} m"
                      + ("" if abs(have - want) < slide + .03 else "  <-- WARNING: the wheel cannot reach the stowed point"))
        self.wheel_axis = Vector(d.get("axle", (1, 0, 0))).normalized()
        parent = "GearMain"
        for n in d.get("node", ()):
            on = n.get("on", parent)
            motion = {}
            if "deg" in n:
                motion = {"axis": Vector(n["axis"]), "deg": keys_of(n, n["deg"], d.get("window", (0.0, 1.0)))}
            if "move" in n:
                motion |= {"dir": n["dir"], "move": keys_of({**n, **({"keys": n["move_keys"]} if "move_keys" in n else {})},
                                                           n["move"], d.get("window", (0.0, 1.0)))}
            if "oleo" in n:  # this node carries the wheel and slides into the leg on the ground
                motion |= {"oleo": n["oleo"], "dir_oleo": n.get("dir", Vector(d["pivot"]) - Vector(d["wheel"]))}
            self.mover(n["name"], n["pivot"], None if on == "airframe" else on, airframe=on == "airframe", **motion)
        if "wheel" in d:
            carrier = d.get("wheel_on") or (d["node"][-1]["name"] if d.get("node") and "wheel_on" not in d else "GearMain")
            self.mover("GearWheel", d["wheel"], carrier)
            t = d["tyre"]
            self.kit.wheel(self.node("GearWheel"), d["wheel"], self.wheel_axis, t["dia"], t["width"], t.get("rim"),
                           t.get("style", "disc"), t.get("tread", "smooth"), t.get("out", 1), t.get("seg", 18 if self.kind == "third" else 28))
        for p in d.get("part", ()):
            self.part(p)

    def part(self, p: dict) -> None:
        k, node, mat = p["kind"], self.node(p.get("on", "GearMain")), p.get("mat", "metal_strut")
        kit = self.kit
        if p.get("on") == "airframe":
            node = "airframe"
        elif k != "existing":
            self.index(node)
        if k == "tube":
            kit.tube(node, mat, p["a"], p["b"], p["r"], p.get("seg", 0))
        elif k == "oleo":
            kit.oleo(node, self.node(p.get("low_on", p.get("on", "GearMain"))), p["a"], p["b"], p["r"], p.get("stroke", .12), mat,
                     p.get("split", .55))
        elif k == "fork":
            kit.fork(node, mat, p["a"], p["b"], p.get("axis", self.wheel_axis), p["gap"], p["r"], p.get("sides", "both"))
        elif k == "scissor":
            kit.scissor(node, mat, p["a"], p["b"], p["knee"], p.get("width", .05), p.get("r", .008))
        elif k == "bar":
            kit.bar(node, mat, p["a"], p["b"], p["width"], p["height"], p.get("wide", (1, 0, 0)))
        elif k == "plate":
            kit.plate(node, mat, p["points"], p.get("thickness", .006))
        elif k == "mudguard":
            kit.mudguard(node, mat, p.get("centre", self.d.get("wheel")), p.get("axis", self.wheel_axis), p["radius"], p["width"],
                         p["start"], p["end"], p.get("thickness", .004))
        elif k == "hose":
            kit.hose(node, mat if "mat" in p else "dark", p["points"], p.get("r", .006))
        elif k == "lathe":
            kit.lathe(node, mat, p["centre"], p["axis"], p["profile"], p.get("seg", 20))
        elif k == "wheel":
            kit.wheel(node, p["centre"], p.get("axis", self.wheel_axis), p["dia"], p["width"], p.get("rim"), p.get("style", "disc"),
                      p.get("tread", "smooth"), p.get("out", 1), p.get("seg", 40))
        elif k == "existing":
            self.existing(p, node)
        else:
            fail(f"part kind {k}")

    def existing(self, p: dict, node: str) -> None:
        """Keep good parts of the old model: their mesh moves to the given node."""
        for name in p["objects"]:
            o = OLD.get(name.replace("{S}", self.suffix))
            if o is None:
                fail(f"existing part {name.replace('{S}', self.suffix)}; the old gear has {sorted(OLD)}")
            shift = mirrored(p.get("shift", (0, 0, 0)), self.side)
            about = mirrored(p.get("about", (0, 0, 0)), self.side)
            scale = p.get("scale", (1, 1, 1))
            scale = (scale,) * 3 if isinstance(scale, (int, float)) else scale
            m = Matrix.Translation(shift + about) @ Matrix.Diagonal((*scale, 1)) @ Matrix.Translation(-about)
            only = p.get("materials")
            for part in [o, *o.children_recursive]:
                if part.type != "MESH" or (not p.get("children", True) and part is not o):
                    continue
                KEEP.append((self, node, part, m, only))

    # --- doors and wells ----------------------------------------------------------------------

    def cut(self, skin: Skin) -> None:
        d = self.d
        for w in d.get("well", ()):
            self.well(skin, w)
        for g in d.get("door", ()):
            for s in ((1, -1) if g.get("pair") else (0,)):
                self.door(skin, g, s)
        for w in d.get("well", ()):
            for side in ((1, -1) if w.get("pair") else (0,)):
                plane = Plane(w.get("plane", "xy"), side or self.side)
                line = plane.mirror(outline_of(w))
                lo, hi = depth_range(w, skin, plane, line)
                skin.drop(skin.cut(plane, line, (lo, hi)))
                if w.get("clear", True):
                    skin.clear(plane, line, lo + .03, lo + .04 + w["depth"])
                    BAYS.append((plane, line, lo, lo + .04 + w["depth"]))

    def well(self, skin: Skin, w: dict) -> None:
        if not w.get("liner", True):
            return
        for side in ((1, -1) if w.get("pair") else (0,)):
            plane = Plane(w.get("plane", "xy"), side or self.side)
            line = plane.mirror(outline_of(w))
            joined = [(plane.mirror(outline_of(o)), o.get("roof", o["depth"])) for o in self.d["well"]
                      if o is not w and o.get("plane", "xy") == w.get("plane", "xy")]
            walls, ribs, room = liner(skin, plane, line, w["depth"], w.get("clearance", .018), ribs=w.get("ribs", .22),
                                      start=depth_range(w, skin, plane, line), under=w.get("under", ""), joined=joined, nearest=w.get("nearest", False))
            print(f"[gear] {self.root}: well {room * 1000:.0f} mm deep (middle value)")
            self.static += [("wheel_well", walls), ("wheel_well_rib", ribs)]

    def door(self, skin: Skin, g: dict, half: int) -> None:
        """Cut a door in the closed pose and turn it into the pose at t = 0."""
        side = half or self.side
        plane = Plane(g.get("plane", "xy"), side)
        line = plane.mirror(outline_of(g))  # the third leg has side +1, so its doors are drawn in place
        found = skin.cut(plane, line, depth_range(g, skin, plane, line))
        if not found:
            fail(f"{self.root}: door {g['name']}: no skin inside the outline")
        have = sum(f.calc_area() * abs(f.normal.dot(plane.into)) for fs in found.values() for f in fs)
        want = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(line, [*line[1:], line[0]]))) / 2
        if have < want * .97:
            print(f"[gear] WARNING {self.root}: door {g['name']} has skin on {have / want:.0%} of its outline: close the old hole with [[heal]]")
        bm = skin.take(found)
        shrink(bm, plane, g.get("gap", .003))
        lower = thicken(bm, g.get("thickness", .010))
        bmesh.ops.remove_doubles(lower, verts=lower.verts, dist=1e-4)
        for f in lower.faces:
            f.normal_update()
        lower = simplify(lower, bm, g.get("thickness", .010))
        name = g["name"] + ({1: "R", -1: "L"}[half] if half else "")
        if g.get("on"):
            node = self.node(g["on"])
            shut, _, _ = gk.pose(self.json(), 1.0)
            back = np.linalg.inv(shut[node] @ np.linalg.inv(REST(self, node)))
            m = godot_to_blender(back)
        else:
            a, b = (self.on_skin(skin, plane, p, half) for p in g["hinge"])
            axis = (b - a).normalized()
            middle = sum((v.co for v in bm.verts), Vector()) / len(bm.verts)
            pivot = (a + b) / 2
            # Opening moves the free side out of the aircraft.
            if axis.cross(middle - pivot).dot(plane.into) > 0:
                axis = -axis
            angle = float(g["open"])
            keys = g.get("keys") or ([[0, 0], [.12, 1], [.86, 1], [1, 0]] if g.get("shut_when_down") else [[0, 1], [.80, 1], [1, 0]])
            deg = [[t, f * angle] for t, f in keys]
            mv = {"node": self.node(name), "parent": -1, "airframe": True, "pivot": to_godot(pivot), "axis": to_godot(axis),
                  "deg": [[round(t, 4), round(v - deg[0][1], 4)] for t, v in deg]}
            self.movers.append(mv)
            node = mv["node"]
            m = Matrix.Translation(pivot) @ Matrix.Rotation(math.radians(deg[0][1]), 4, axis) @ Matrix.Translation(-pivot)
        turn_mesh(bm, m)
        lower.transform(m)
        self.skin_meshes += [(node, "airframe", bm), (node, "door_inner", lower)]

    def on_skin(self, skin: Skin, plane: Plane, p, half: int) -> Vector:
        side = half or self.side
        if len(p) == 3:
            return Vector((p[0] * side, p[1], p[2]))
        h = skin.first(plane, *plane.mirror([tuple(p)])[0])
        if h is None:
            fail(f"{self.root}: hinge point {p} is not under the skin; give it as [x, y, z]")
        return h

    # --- braces and jacks ---------------------------------------------------------------------

    def link(self, g: dict) -> None:
        a, b = mirrored(g["a"], self.side), mirrored(g["b"], self.side)
        node = self.node(g["name"] + "A"), self.node(g["name"] + "B")
        carrier = self.index(self.node(g.get("on", "GearMain")))
        u = (b - a).normalized()
        rec = {"node": node[0], "node2": node[1], "kind": g["kind"], "leg": carrier, "a": to_godot(a), "b": to_godot(b)}
        if "from" in g:  # both ends on moving parts: scissor links between leg and oleo
            rec["from"] = self.index(self.node(g["from"]))
        mat, r = g.get("mat", "metal_strut"), g["r"]
        if g["kind"] == "fold":
            bend = mirrored(g["bend"], self.side)
            hinge = u.cross(bend).normalized()
            if "knee" in g:
                k = mirrored(g["knee"], self.side)
            else:  # straight and locked with the gear down, a few millimetres over centre
                k = a.lerp(b, g.get("split", .5)) + (bend - u * bend.dot(u)).normalized() * .004
            rec |= {"k": to_godot(k), "hinge": to_godot(hinge)}
            for n, p, q in ((node[0], a, k), (node[1], k, b)):
                if "width" in g:  # torque link: a triangular frame, wide at the strut
                    wide, tip = (p, q) if n == node[0] else (q, p)
                    for s in (-.5, .5):
                        self.kit_abs(n, "tube", mat, wide + hinge * g["width"] * s, tip + hinge * g["width"] * s * .35, r)
                    self.kit_abs(n, "tube", mat, wide - hinge * g["width"] * .6, wide + hinge * g["width"] * .6, r * 1.4)
                    self.kit_abs(n, "tube", mat, tip - hinge * g["width"] * .3, tip + hinge * g["width"] * .3, r * 1.4)
                    continue
                w = min(.04, (q - p).length * .1)
                self.kit_abs(n, "tube", mat, p, q, r)
                for e in (p, q):
                    self.kit_abs(n, "tube", mat, e - hinge * w, e + hinge * w, r * 1.25)
        elif g["kind"] == "slide":
            hinge = u.cross(Vector((0, 0, 1)) if abs(u.z) < .9 else Vector((0, 1, 0))).normalized()
            rec["hinge"] = to_godot(hinge)
            self.links.append(rec)
            span = [self.link_length(rec, t / 60) for t in range(61)]
            self.links.pop()
            lo, hi = min(span), max(span)
            tube = min(lo * .93, max(hi * .52, hi - lo * .9))
            rod = min(hi - tube + .05, lo * .97)
            if tube + rod < hi - 1e-4:
                print(f"[gear] WARNING {node[0]}: jack is {lo:.3f}..{hi:.3f} m long: too much stroke for one rod; move an end")
            print(f"[gear] {node[0]}: jack {lo:.3f}..{hi:.3f} m, {'shortens' if span[-1] < span[0] else 'extends'} when the gear goes up")
            self.kit_abs(node[0], "tube", mat, a, a + u * tube, r)
            self.kit_abs(node[0], "tube", mat, a + u * (tube - r * 1.2), a + u * tube, r * 1.15)
            self.kit_abs(node[1], "tube", "chrome", b, b - u * rod, r * .55)
            for n, e in ((node[0], a), (node[1], b)):
                self.kit_abs(n, "tube", "metal_hub", e - hinge * r * 1.5, e + hinge * r * 1.5, r * 1.2)
        else:
            fail(f"link kind {g['kind']}")
        if "hide" in g:
            rec["hide"] = g["hide"]
        self.links.append(rec)

    def kit_abs(self, node: str, what: str, mat: str, a: Vector, b: Vector, r: float) -> None:
        """Kit call with coordinates that are already on the right side."""
        s = self.side
        getattr(self.kit, what)(node, mat, (a.x * s, a.y, a.z), (b.x * s, b.y, b.z), r)

    def link_length(self, rec: dict, t: float) -> float:
        poses, _, _ = gk.pose({**self.json(), "links": []}, t)
        mv = self.movers[rec["leg"]]
        end = poses[mv["node"]] @ np.append(np.subtract(rec["b"], mv["pivot"]), 1.0)
        start = np.append(rec["a"], 1.0)
        if "from" in rec:
            mv = self.movers[rec["from"]]
            start = poses[mv["node"]] @ np.append(np.subtract(rec["a"], mv["pivot"]), 1.0)
        return float(np.linalg.norm(end[:3] - start[:3]))

    def json(self) -> dict:
        out = {"id": {"third": "third"}.get(self.kind, "main" + self.suffix), "movers": self.movers, "links": self.links}
        late = self.d.get("late")
        if late:  # which side starts later, and by how much of the whole time
            which, amount = late
            out |= {"span": round(1 - amount, 4)} | ({"start": amount} if which == self.suffix else {})
        w = next((m for m in self.movers if m["node"] == self.node("GearWheel")), None)
        if w is not None:
            ax = self.wheel_axis
            out["wheel"] = {"node": w["node"], "axis": to_godot((abs(ax.x), ax.y * self.side * np.sign(ax.x), ax.z * self.side * np.sign(ax.x))),
                            "radius": round(self.d["tyre"]["dia"] / 2, 4)}
        return out


BAYS: list[tuple[Plane, list, float, float]] = []
KEEP: list[tuple[Leg, str, bpy.types.Object, Matrix, list | None]] = []
OLD: dict[str, bpy.types.Object] = {}
SWAP = np.array(((1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)), float)  # Blender -> Godot


def godot_to_blender(m: np.ndarray) -> Matrix:
    return Matrix((SWAP.T @ m @ SWAP).tolist())


def REST(leg: Leg, node: str) -> np.ndarray:
    return gk.affine(np.eye(3), leg.movers[leg.index(node)]["pivot"])


def turn_mesh(bm: bmesh.types.BMesh, m: Matrix) -> None:
    bm.transform(m)
    lay, r = bm.loops.layers.float_vector[NORMAL], m.to_3x3()
    for f in bm.faces:
        for lp in f.loops:
            lp[lay] = r @ lp[lay]


def depth_range(d: dict, skin: Skin, plane: Plane, line) -> tuple[float, float]:
    """Heights (or distances from the centre plane) between which skin belongs to this opening.

    Without ``range`` it is the outer skin over the outline: the first surface met from outside, up to the first jump.
    """
    return tuple(d["range"]) if "range" in d else skin.outer_range(plane, line)


def swing(d: dict) -> tuple[Vector, float]:
    """One axis and angle that take the wheel from ``wheel`` to ``stowed`` and the axle from ``axle`` to ``stowed_axle``.

    A canted trunnion does the same in the real aircraft: it lays the wheel flat while the leg swings.
    """
    if "swing_axis" in d:
        return Vector(d["swing_axis"]).normalized(), float(d["swing_deg"])
    p = Vector(d["pivot"])
    down, up = (Vector(d["wheel"]) - p).normalized(), (Vector(d["stowed"]) - p).normalized()
    if "stowed_axle" not in d:
        axis = down.cross(up)
        return axis.normalized(), math.degrees(down.angle(up))
    ax = Vector(d.get("axle", (1, 0, 0))).normalized()
    best = None
    for s in (1, -1):
        to = Vector(d["stowed_axle"]).normalized() * s
        frames = []
        for u, v in ((down, ax), (up, to)):
            v = (v - u * v.dot(u)).normalized()
            frames.append(Matrix((u, v, u.cross(v))).transposed())
        q: Quaternion = (frames[1] @ frames[0].transposed()).to_quaternion()
        if q.w < 0:
            q.negate()
        if best is None or q.angle < best[1]:
            best = (q.axis.copy(), q.angle)
    return best[0], math.degrees(best[1])


# --- output ----------------------------------------------------------------------------------------

def simplify(lower: bmesh.types.BMesh, outer: bmesh.types.BMesh, thickness: float) -> bmesh.types.BMesh:
    """Fewer triangles on the inner side of a door, as far as it stays inside: a flat piece must not cut through a curved outer skin."""
    skin = BVHTree.FromBMesh(outer)
    for angle in (9.0, 5.0, 3.0, 1.5, .5):
        bm = lower.copy()
        bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(angle), verts=bm.verts, edges=bm.edges)
        bmesh.ops.triangulate(bm, faces=bm.faces)
        worst = thickness
        for f in bm.faces:
            a, b, c = (v.co for v in f.verts)
            for p in ((a + b + c) / 3, (a + b) / 2, (b + c) / 2, (c + a) / 2):
                q, n, _, _ = skin.find_nearest(p)
                if abs(n.dot(f.normal)) > .8:  # not the edge of the door
                    worst = min(worst, (q - p).dot(n))
        if worst > thickness * .3 or angle == .5:
            lower.free()
            return bm
        bm.free()
    return lower


def face_outwards(bm: bmesh.types.BMesh) -> None:
    """Blender finds the outside of closed bodies. For an open shell (a hub face, a tyre) it only guesses, so those keep the winding of the kit."""
    left = set(bm.faces)
    while left:
        body, todo = set(), [left.pop()]
        while todo:
            f = todo.pop()
            body.add(f)
            for e in f.edges:
                for g in e.link_faces:
                    if g in left:
                        left.remove(g)
                        todo.append(g)
        if all(len(e.link_faces) == 2 for f in body for e in f.edges):
            bmesh.ops.recalc_face_normals(bm, faces=list(body))
    bm.normal_update()


def make_object(name: str, bm: bmesh.types.BMesh, mats: list[bpy.types.Material], parent: bpy.types.Object | None,
                pivot: Vector, weld: bool = True) -> bpy.types.Object | None:
    if not bm.faces:
        bm.free()
        return None
    lay = bm.loops.layers.float_vector.get(NORMAL)
    if weld:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        if lay is None:
            face_outwards(bm)
    bm.transform(Matrix.Translation(-pivot))
    uv = bm.loops.layers.uv.active or bm.loops.layers.uv.new("UVMap")
    if lay is None:
        for f in bm.faces:
            f.smooth = True
            n = [abs(c) for c in f.normal]
            i, j = ((1, 2), (0, 2), (0, 1))[n.index(max(n))]
            for lp in f.loops:
                lp[uv].uv = (lp.vert.co[i] % 1.0 * .5, lp.vert.co[j] % 1.0 * .5)
    normals = [Vector(lp[lay]).normalized() for f in bm.faces for lp in f.loops] if lay else None
    if lay:
        bm.loops.layers.float_vector.remove(lay)
    me = bpy.data.meshes.new(name)
    for m in mats:
        me.materials.append(m)
    bm.to_mesh(me)
    bm.free()
    if normals:
        me.normals_split_custom_set(normals)
    else:
        me.set_sharp_from_angle(angle=math.radians(SMOOTH_DEG))
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    if parent:
        o.parent = parent
    else:
        o.location = pivot
    return o


def write_nodes(leg: Leg, spec: dict) -> None:
    empties: dict[str, tuple[bpy.types.Object, Vector]] = {}

    def empty(name: str, pivot: Vector, parent: str | None) -> None:
        e = bpy.data.objects.new(name, None)
        e.empty_display_size = .1
        bpy.context.scene.collection.objects.link(e)
        if parent:
            e.parent = empties[parent][0]
            e.location = pivot - empties[parent][1]
        else:
            e.location = pivot
        empties[name] = (e, pivot)

    back = lambda g: Vector((g[0], -g[2], g[1]))
    for m in leg.movers:
        empty(m["node"], back(m["pivot"]), leg.movers[m["parent"]]["node"] if m["parent"] >= 0 else None)
    for k in leg.links:
        empty(k["node"], back(k["a"]), None)
        empty(k["node2"], back(k["k"] if k["kind"] == "fold" else k["b"]), None)
    for (node, mat), bm in leg.kit.meshes.items():
        if node == "airframe":
            leg.static.append((mat, bm))
            continue
        make_object(f"{node}_{mat}", bm, [material(mat, spec)], *empties[node])
    grouped: dict[tuple[str, str], bmesh.types.BMesh] = {}
    for node, mat, bm in leg.skin_meshes:
        make_object(f"{node}_{'skin' if mat == 'airframe' else 'lining'}{len(grouped)}", bm, [material(mat, spec)], *empties[node])
        grouped[node, f"{mat}{len(grouped)}"] = bm
    for owner, node, o, m, only in KEEP:
        if owner is not leg:
            continue
        world = m @ o.matrix_world
        me = o.data.copy()
        me.transform(world)
        if world.determinant() < 0:
            me.flip_normals()
        if only:
            keep = {i for i, x in enumerate(me.materials) if x and x.name in only}
            bm = bmesh.new()
            bm.from_mesh(me)
            bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index not in keep], context="FACES")
            bm.to_mesh(me)
            bm.free()
        me.transform(Matrix.Translation(-empties[node][1]))
        c = bpy.data.objects.new(f"{node}_{o.name.removeprefix('OLD_')}", me)
        for mod in o.modifiers:
            if mod.type == "EDGE_SPLIT":
                new = c.modifiers.new("EdgeSplit", "EDGE_SPLIT")
                new.split_angle = mod.split_angle
        bpy.context.scene.collection.objects.link(c)
        c.parent = empties[node][0]


def clean(spec: dict) -> None:
    for name in spec.get("remove", ()):
        o = bpy.data.objects.get(name)
        if o is None:
            fail(f"remove: no object {name}")
        for c in [*o.children_recursive, o]:
            bpy.data.objects.remove(c, do_unlink=True)
    for c in spec.get("clean", ()):
        o = bpy.data.objects.get(c["object"])
        if o is None:
            fail(f"clean: no object {c['object']}")
        x0, x1, y0, y1, z0, z1 = c["box"]
        mats = c.get("materials")
        gone = set()
        for f in o.data.polygons:
            p = o.matrix_world @ f.center
            x = abs(p.x) if c.get("mirror", True) else p.x
            if x0 <= x <= x1 and y0 <= p.y <= y1 and z0 <= p.z <= z1 \
                    and (not mats or o.data.materials[f.material_index].name in mats):
                gone.add(f.index)
        print(f"[gear] clean {c['object']}: {len(gone)} faces")
        delete_faces(o, gone)


def shift(spec: dict) -> None:
    """Move a group to its real place: engines, nacelles or a wing. Runs before ``[[reshape]]``.

    Named objects move with their children. Of every other mesh each loose part moves that lies completely in the box and reaches
    ``reach`` metres from the centre line. Both sides; the first number of ``delta`` is outboard.
    """
    for r in spec.get("shift", ()):
        dx, dy, dz = r["delta"]
        whole = set()
        for name in r.get("objects", ()):
            o = bpy.data.objects.get(name)
            if o is None:
                fail(f"shift: no object {name}")
            whole |= {o, *o.children_recursive}
            s = 1 if sum((o.matrix_world @ Vector(c)).x for c in o.bound_box) > 0 else -1
            if o.type == "EMPTY":
                s = 1 if o.matrix_world.translation.x > 0 else -1
            o.matrix_world = Matrix.Translation((s * dx, dy, dz)) @ o.matrix_world
        bpy.context.view_layer.update()
        x0, x1, y0, y1, z0, z1 = r.get("box", (1, 0, 0, 0, 0, 0))
        reach, count = r.get("reach", 0.0), 0
        for o in bpy.data.objects:
            if x1 < x0 or o.type != "MESH" or o in whole or is_gear(o) or o.name in r.get("keep", ()) or any(c.name.upper() == "COCKPIT" for c in o.users_collection):
                continue
            m, back = o.matrix_world.copy(), o.matrix_world.inverted()
            co = [m @ v.co for v in o.data.vertices]
            # Vertices are split at seams: join them by place.
            group, first = list(range(len(co))), {}

            def root(i: int) -> int:
                while group[i] != i:
                    group[i] = group[group[i]]
                    i = group[i]
                return i

            for i, p in enumerate(co):
                k = tuple(round(c * 5000) for c in p)
                group[root(i)] = root(first.setdefault(k, i))
            for e in o.data.edges:
                a, b = e.vertices
                group[root(a)] = root(b)
            parts: dict[int, list[int]] = {}
            for i in range(len(co)):
                parts.setdefault(root(i), []).append(i)
            for idx in parts.values():
                q = [co[i] for i in idx]
                if max(abs(p.x) for p in q) < reach or not all(x0 <= abs(p.x) <= x1 and y0 <= p.y <= y1 and z0 <= p.z <= z1 for p in q):
                    continue
                s = 1 if sum(p.x for p in q) > 0 else -1
                for i in idx:
                    o.data.vertices[i].co = back @ (co[i] + Vector((s * dx, dy, dz)))
                count += 1
                if r.get("list"):
                    print(f"[gear]   {o.name}: {len(idx)} vertices, y {min(p.y for p in q):.2f}..{max(p.y for p in q):.2f}")
            o.data.update()
        print(f"[gear] shift {r.get('name', '')}: {len(whole)} objects, {count} loose parts")


def warp(spec: dict) -> None:
    """Move skin smoothly, for example to widen a fuselage. Runs after ``[[shift]]`` and before ``[[reshape]]``.

    ``x`` (distance from the centre line), ``y`` and ``z`` are each [none, full, full, none]: the weight rises and falls smoothly between them.
    """
    def weight(v: np.ndarray, r) -> np.ndarray:
        a, b, c, d = r
        up = np.clip((v - a) / max(b - a, 1e-9), 0, 1)
        down = np.clip((d - v) / max(d - c, 1e-9), 0, 1)
        w = np.minimum(up, down)
        return w * w * (3 - 2 * w)

    for r in spec.get("warp", ()):
        most = 0.0
        for o in bpy.data.objects:
            if o.type != "MESH" or is_gear(o) or o.name in r.get("keep", ()) or any(c.name.upper() == "COCKPIT" for c in o.users_collection):
                continue
            m = np.array(o.matrix_world)
            co = np.empty(len(o.data.vertices) * 3, np.float64)
            o.data.vertices.foreach_get("co", co)
            p = co.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]
            w = weight(np.abs(p[:, 0]), r["x"]) * weight(p[:, 1], r["y"]) * weight(p[:, 2], r["z"])
            if not w.any():
                continue
            move = w[:, None] * np.array(r["delta"], float)
            move[:, 0] *= np.sign(p[:, 0])
            q = (p + move - m[:3, 3]) @ np.linalg.inv(m[:3, :3]).T
            o.data.vertices.foreach_set("co", q.ravel())
            o.data.update()
            most = max(most, float(np.linalg.norm(move, axis=1).max()))
        print(f"[gear] warp {r.get('name', '')}: up to {most * 1000:.0f} mm")


def twin(spec: dict) -> None:
    """Replace a damaged part of one side by the mirror image of the other side. ``box``: |x|, y and z of the part, ``to``: the side that is replaced."""
    for r in spec.get("twin", ()):
        x0, x1, y0, y1, z0, z1 = r["box"]
        good = -1 if r["to"] == "starboard" else 1
        for name in r["objects"]:
            o = bpy.data.objects.get(name)
            if o is None:
                fail(f"twin: no object {name}")
            me = o.data
            n = np.empty(len(me.loops) * 3, np.float32)
            me.corner_normals.foreach_get("vector", n)
            me.attributes.new("twin_n", "FLOAT_VECTOR", "CORNER").data.foreach_set("vector", n)
            bm = bmesh.new()
            bm.from_mesh(me)
            bm.transform(o.matrix_world)
            turn = o.matrix_world.to_3x3().inverted().transposed()
            for f in bm.faces:
                for lp in f.loops:
                    lay = bm.loops.layers.float_vector["twin_n"]
                    lp[lay] = (turn @ lp[lay]).normalized()

            def within(f: bmesh.types.BMFace, side: int) -> bool:
                c = f.calc_center_median()
                return x0 < c.x * side < x1 and y0 < c.y < y1 and z0 < c.z < z1

            for side in (1, -1):
                for co, no in [(Vector((x * side, 0, 0)), Vector((1, 0, 0))) for x in (x0, x1) if x > 0] + [(Vector((0, y, 0)), Vector((0, 1, 0))) for y in (y0, y1)]:
                    near = [f for f in bm.faces if x0 - 2 < f.calc_center_median().x * side < x1 + 2]
                    bmesh.ops.bisect_plane(bm, geom=list({g for f in near for g in (*f.verts, *f.edges)}) + near, dist=2e-5, plane_co=co, plane_no=no)
            old = [f for f in bm.faces if within(f, -good)]
            source = [f for f in bm.faces if within(f, good)]
            bmesh.ops.delete(bm, geom=old, context="FACES")
            lays = bm.loops.layers
            uvs, lay, verts = list(lays.uv.values()), lays.float_vector["twin_n"], {}
            for f in source:
                loops = list(reversed(f.loops))
                for lp in loops:
                    if lp.vert not in verts:
                        verts[lp.vert] = bm.verts.new((-lp.vert.co.x, lp.vert.co.y, lp.vert.co.z))
                g = bm.faces.new([verts[lp.vert] for lp in loops])
                g.smooth, g.material_index = f.smooth, f.material_index
                for new, lp in zip(g.loops, loops):
                    v = lp[lay]
                    new[lay] = Vector((-v.x, v.y, v.z))
                    for uv in uvs:
                        new[uv].uv = lp[uv].uv
            back = o.matrix_world.to_3x3().transposed()
            bm.transform(o.matrix_world.inverted())
            normals = [(back @ lp[lay]).normalized() for f in bm.faces for lp in f.loops]
            bm.to_mesh(me)
            bm.free()
            me.attributes.remove(me.attributes["twin_n"])
            me.normals_split_custom_set(normals)
            print(f"[gear] twin {name}: {len(old)} faces out, {len(source)} in")


def reshape(spec: dict) -> None:
    """Move the rings of a lofted body (a nacelle that is too short or too shallow for the real wheel) to their real places.

    Only vertices that lie on an old ring move, on every object, so the paint and the damage caps follow.
    """
    for r in spec.get("reshape", ()):
        cx = r["x"]
        old, new = np.array(r["old"], float), np.array(r["new"], float)
        if old.shape != new.shape or old.shape[1] != 4:
            fail("reshape: old and new need the same number of rings [y, centre z, half width, half height]")
        order = np.argsort(new[:, 0])
        # The body does not end at the last ring in front: the slope there is that of the next one.
        slope = [np.gradient(new[order, k], new[order, 0]) for k in (1, 2, 3)]
        moved = 0
        for o in bpy.data.objects:
            if o.type != "MESH" or is_gear(o):
                continue
            m, back = o.matrix_world.copy(), o.matrix_world.inverted()
            place: dict[int, Vector] = {}
            for v in o.data.vertices:
                p = m @ v.co
                s = 1 if p.x > 0 else -1
                for i, (y, cz, rx, rz) in enumerate(old):
                    if abs(p.y - y) < .003 and abs(math.hypot((s * p.x - cx) / rx, (p.z - cz) / rz) - 1) < max(.02, .003 / rx):
                        a, b = (s * p.x - cx) / rx, (p.z - cz) / rz
                        k = int(np.where(order == i)[0][0])
                        ny, nz, nx, nh = new[i]
                        place[v.index] = Vector((a / nx * s, -(slope[0][k] * b / nh + slope[1][k] * a * a / nx + slope[2][k] * b * b / nh), b / nh)).normalized()
                        v.co = back @ Vector((s * (cx + a * nx), ny, nz + b * nh))
                        break
            if not place:
                continue
            n = np.empty(len(o.data.loops) * 3, np.float32)
            o.data.corner_normals.foreach_get("vector", n)
            normals = [Vector(x) for x in n.reshape(-1, 3)]
            turn = m.to_3x3().transposed()
            caps = o.name.startswith("ExtCap")
            for lp in o.data.loops:
                if lp.vertex_index in place and not caps:
                    normals[lp.index] = (turn @ place[lp.vertex_index]).normalized()
            o.data.normals_split_custom_set(normals)
            o.data.update()
            moved += len(place)
        print(f"[gear] reshape {r.get('name', '')}: {moved} vertices")
        if not moved:
            fail("reshape: no vertex lies on an old ring")


def move(spec: dict) -> None:
    """Give faces in a box to another object: skin that was cut off with a panel it does not belong to."""
    for c in spec.get("move", ()):
        o, to = bpy.data.objects.get(c["object"]), bpy.data.objects.get(c["to"])
        if o is None or to is None:
            fail(f"move: no object {c['object']} or {c['to']}")
        lo, hi = c["box"][::2], c["box"][1::2]
        inner = set()
        for f in o.data.polygons:
            p = o.matrix_world @ f.center
            if all(a <= v <= b for a, v, b in zip(lo, (abs(p.x), p.y, p.z), hi)):
                inner.add(f.index)
        if not inner:
            fail(f"move: no face of {o.name} in the box")
        part = o.copy()
        part.data = o.data.copy()
        bpy.context.scene.collection.objects.link(part)
        part.parent, part.matrix_world = None, o.matrix_world.copy()
        delete_faces(part, {f.index for f in o.data.polygons} - inner)
        delete_faces(o, inner)
        bpy.context.view_layer.update()
        bpy.ops.object.select_all(action="DESELECT")
        for x in (part, to):
            x.select_set(True)
        bpy.context.view_layer.objects.active = to
        bpy.ops.object.join()
        print(f"[gear] move {c['object']} to {c['to']}: {len(inner)} faces")


def slot(spec: dict) -> None:
    """Cut a gap |x| = x0..x1 into parts that run through a nacelle, for example flaps, and close the two new ends."""
    for c in spec.get("slot", ()):
        x0, x1 = c["x"]
        for name in c["objects"]:
            o = bpy.data.objects.get(name)
            if o is None:
                fail(f"slot: no object {name}")
            m = o.matrix_world
            bm = bmesh.new()
            bm.from_mesh(o.data)
            bm.transform(m)
            s = 1 if sum(v.co.x for v in bm.verts) > 0 else -1
            for x in (x0, x1):
                bmesh.ops.bisect_plane(bm, geom=[*bm.verts, *bm.edges, *bm.faces], plane_co=(s * x, 0, 0), plane_no=(1, 0, 0), dist=1e-5)
            bmesh.ops.delete(bm, geom=[f for f in bm.faces if x0 < s * f.calc_center_median().x < x1], context="FACES")
            ends = [e for e in bm.edges if e.is_boundary and any(all(abs(s * v.co.x - x) < 1e-4 for v in e.verts) for x in (x0, x1))]
            bmesh.ops.holes_fill(bm, edges=ends, sides=0)
            bm.normal_update()
            for e in bm.edges:
                e.smooth = len(e.link_faces) == 2 and e.calc_face_angle(3.2) < math.radians(35)
            bm.transform(m.inverted())
            bm.to_mesh(o.data)
            bm.free()
            if "custom_normal" in o.data.attributes:
                o.data.attributes.remove(o.data.attributes["custom_normal"])
            o.data.update()
            print(f"[gear] slot in {name}: |x| {x0}..{x1}")


def empty_bays() -> None:
    """Old struts, wells and boxes inside a new well go: every loose part whose faces lie in the volume of a well."""
    for o in bpy.data.objects:
        if o.type != "MESH" or is_gear(o) or not o.name.startswith("Exterior") or o.name.startswith("ExteriorGearBay"):
            continue
        paint = {i for i, m in enumerate(o.data.materials) if m and "airframe" in m.name}
        gone = []
        for p in o.data.polygons:
            if p.material_index in paint:
                continue
            c = o.matrix_world @ p.center
            if any(lo + .01 < plane.depth(c) < hi and inside(line, *plane.flat(c)) for plane, line, lo, hi in BAYS):
                gone.append(p.index)
        if gone:
            print(f"[gear] {o.name}: {len(gone)} faces of old parts in the wells removed")
            delete_faces(o, set(gone))


def delete_faces(o: bpy.types.Object, gone: set[int]) -> None:
    custom = None
    if o.data.has_custom_normals:
        n = np.empty(len(o.data.loops) * 3, np.float32)
        o.data.corner_normals.foreach_get("vector", n)
        n = n.reshape(-1, 3)
        custom = [n[i] for p in o.data.polygons if p.index not in gone for i in p.loop_indices]
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.faces[i] for i in gone], context="FACES")
    bm.to_mesh(o.data)
    bm.free()
    if custom is not None and o.data.polygons:
        o.data.normals_split_custom_set(custom)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("aircraft")
    parser.add_argument("--draft", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    aircraft = args.aircraft
    spec = tomllib.loads((ROOT / "art/aircraft" / aircraft / "gear.toml").read_text(encoding="utf-8"))
    work = ROOT / "build/gear" / aircraft
    work.mkdir(parents=True, exist_ok=True)
    open_base(aircraft, spec, work / f"{aircraft}.blend")
    bpy.context.view_layer.update()
    shift(spec)
    warp(spec)
    lay(spec)
    tip(spec)
    twin(spec)
    reshape(spec)
    move(spec)
    slot(spec)
    clean(spec)
    OLD.update({o.name: o for o in bpy.data.objects if is_gear(o)})
    keep_old = set(spec.get("keep", ()))
    for name, o in OLD.items():
        if name not in keep_old:
            o.name = "OLD_" + name  # the new nodes need the contract names
    legs = []
    for kind in ("main", "third"):
        if kind in spec:
            legs += [Leg(kind, spec[kind], s, spec) for s in ((1, -1) if kind == "main" else (1,))]
    skin = Skin(skins())
    for h in spec.get("loft", ()):
        for s in ((1, -1) if h.get("mirror", True) else (1,)):
            gone, step = skin.loft(h["centre"], h["span"], h["angles"], h["reach"], h.get("donor", 0.0), h.get("steps", (.10, 10.0)), s)
            print(f"[gear] loft {h.get('name', '')} side {s:+d}: {gone} old faces, edge follows the skin by up to {step * 1000:.0f} mm")
    for h in spec.get("heal", ()):
        for s in ((1, -1) if h.get("mirror", True) else (1,)):
            plane = Plane(h.get("plane", "xy"), s)
            donor = h.get("donor", (0, 0))
            line = plane.mirror(outline_of(h))
            step = skin.heal(plane, line, depth_range(h, skin, plane, line), (donor[0] * (s if plane.level else 1), donor[1]),
                             h.get("step", .05), h.get("ring", .12), h.get("crown", 0.0))
            print(f"[gear] healed {h.get('name', '')} side {s:+d}: edge step {step * 1000:.1f} mm")
    skin.refresh()
    for leg in legs:
        leg.build_leg()
        for g in leg.d.get("link", ()):
            leg.link(g)
    for leg in legs:
        leg.cut(skin)
    skin.close()
    empty_bays()
    for leg in legs:
        write_nodes(leg, spec)
    for name, o in OLD.items():
        if name not in keep_old:
            bpy.data.objects.remove(o, do_unlink=True)
    static: dict[str, bmesh.types.BMesh] = {}
    for leg in legs:
        for mat, bm in leg.static:
            if mat in static:
                me = bpy.data.meshes.new("t")
                bm.to_mesh(me)
                static[mat].from_mesh(me)
                bpy.data.meshes.remove(me)
                bm.free()
            else:
                static[mat] = bm
    for mat, bm in static.items():
        # Well walls keep the winding they were given: they are seen from inside.
        make_object(f"ExteriorGearBay_{mat}", bm, [material(mat, spec)], None, Vector((0, 0, 0)), weld=mat not in ("wheel_well", "wheel_well_rib"))
    for o in bpy.data.objects:
        if o.type == "MESH" and "_PART_ID" in o.data.attributes:
            o.data.attributes.remove(o.data.attributes["_PART_ID"])
    if spec.get("close_skin"):  # old skin seen from behind (check_airframe_skin.py): the build starts from the base scene, so repair it here
        from skin_closure import close_skin
        close_skin()
    data = {"version": 1, "source": "art/aircraft/%s/gear.toml" % aircraft, "legs": [g.json() for g in legs]}
    for leg in data["legs"]:
        if not leg["links"]:
            del leg["links"]
    text = json.dumps(data, indent=1) + "\n"
    out_dir = work if args.draft else ROOT / "game/assets/aircraft" / aircraft
    (out_dir / "gear.json").write_text(text, encoding="utf-8")
    glb = work / f"{aircraft}_lod0.glb" if args.draft else out_dir / "model" / f"{aircraft}_lod0.glb"
    if not args.draft:
        target = ROOT / "art/aircraft" / aircraft / f"{aircraft}.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(target), relative_remap=True, compress=bpy.context.preferences.filepaths.use_file_compression)
    import aircraft_common
    objects = [o for o in bpy.data.objects if o.type in ("MESH", "EMPTY")]
    aircraft_common.select_only(objects)
    aircraft_common._export_gltf(str(glb), "EXPORT")
    tris = 0
    for o in objects:
        if o.type == "MESH":
            o.data.calc_loop_triangles()
            tris += len(o.data.loop_triangles) if o.data.polygons else 0
    gear = sum(len(o.data.loop_triangles) for o in objects if o.type == "MESH" and o.data.polygons
               and (is_gear(o) or o.name.startswith("ExteriorGearBay")))
    count: dict[str, int] = {}
    for o in objects:
        if o.type == "MESH" and o.data.polygons and (is_gear(o) or o.name.startswith("ExteriorGearBay")):
            count[o.name] = len(o.data.loop_triangles)
    top = sorted(count.items(), key=lambda k: -k[1])[:24]
    print("[gear] most triangles: " + ", ".join(f"{k} {v}" for k, v in top))
    print(f"[gear] {aircraft}: {tris} triangles ({gear} in gear and wells), wrote {glb}")


if __name__ == "__main__":
    main()
