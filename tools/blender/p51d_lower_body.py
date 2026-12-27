"""The P-51D below the canopy (spec 0141): lower line, radiator scoop, exhausts, aerial mast, rudder tab, edge of the side pane.

Part of ``build_p51d_shape.py``. The upper half of this file is plain numpy and moves points of the base mesh, the lower half
builds the parts that the base mesh has only as tubes and boxes. Frame: Blender, +Y nose, +Z up, metres.

Sources: D = NAA drawing 109-00-109 (outer edge of its lines, which are 5 cm thick there), P = side view of 44-72216 in flight,
C = N357FG in flight from below, gear out. Each number is the mean of what they show; the spec says where they do not agree.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_p51d_shape import at, curve, ease  # noqa: E402

# --- lower line: [y, how far the bottom goes up]. Under the wing its lower skin is the bottom and comes along.
LIFT = curve([(5.0, 0.0), (4.06, 0.0), (3.95, 0.015), (3.90, 0.021), (3.60, 0.019), (3.40, 0.017), (3.20, 0.025), (3.00, 0.040),
              (2.80, 0.049), (2.60, 0.050), (2.40, 0.042), (2.20, 0.037), (2.00, 0.032), (1.80, 0.029), (1.60, 0.028), (1.40, 0.032),
              (1.20, 0.029), (1.00, 0.017), (0.80, 0.004), (0.60, 0.0), (-0.85, 0.0), (-1.0, 0.004), (-1.10, 0.010), (-1.20, 0.018),
              (-1.30, 0.028), (-1.40, 0.038), (-1.50, 0.048), (-1.60, 0.060), (-1.70, 0.076), (-1.80, 0.097), (-1.90, 0.119),
              (-2.00, 0.139), (-2.10, 0.146), (-2.20, 0.137), (-2.30, 0.118), (-2.40, 0.093), (-2.50, 0.068), (-2.60, 0.047),
              (-2.80, 0.023), (-3.10, 0.010), (-3.40, 0.0), (-5.3, 0.0)], 0.05)
BOTTOM = curve([(5.0, -0.42), (4.06, -0.42), (3.95, -0.63), (3.60, -0.706), (3.20, -0.786), (2.80, -0.866), (2.40, -0.904), (2.00, -0.914),
                (1.40, -0.930), (1.00, -0.926), (0.60, -0.912), (-0.90, -1.146), (-1.30, -1.062), (-1.70, -0.966), (-2.10, -0.868),
                (-2.50, -0.752), (-2.80, -0.706), (-3.10, -0.660), (-3.40, -0.610), (-5.3, -0.25)])
STILL = curve([(5.0, -0.20), (4.06, -0.20), (3.60, -0.25), (0.60, -0.30), (-0.90, -0.30), (-1.50, -0.12), (-2.20, -0.05), (-2.80, -0.20),
               (-3.40, -0.25), (-5.3, 0.0)])  # nothing above this height moves
CUTS = ((-2.58, -2.44, -2.32, -2.20, -2.08, -1.96, -1.84, -1.72, -1.60, -1.45, -1.30), (-0.84, -0.66, -0.48, -0.30))  # y and z planes through the long faces there
WING = (0.47, 0.63)        # |x| where the wing begins to stay behind, and over which width it does

# --- the inlet of the radiator scoop. The base mesh has an upright lip at y 0.608 from z -0.957 down to -1.223.
MOUTH = (0.30, 0.487)      # y: from the end of the gutter over the scoop to the inner end of the duct
LIP_Z = (-0.965, -1.160)   # upper and lower lip after the pass: the rake is one straight line between them
LIP_DY = (0.100, -0.045)   # P and C: 14 cm rake, upper lip at y 0.62 to 0.68; D 0.83. Now 0.708 and 0.563
CHIN = curve([(5.0, 0.066), (0.66, 0.066), (0.61, 0.058), (0.55, 0.045), (0.50, 0.033), (0.40, 0.013), (0.30, 0.003), (0.20, 0.0), (-5.3, 0.0)], 0.02)
CHIN_Z = (-1.04, -1.20)    # the bottom rises to the lower lip in a curve (P)

# --- lower edge of the side pane [y, z] after the pass of the canopy, and the round line of the real one (mean of D and P)
PANE = np.array([(0.915, 0.345), (0.951, 0.317), (0.988, 0.289), (1.036, 0.251), (1.068, 0.236), (1.098, 0.232), (1.127, 0.237), (1.164, 0.256),
                 (1.187, 0.272), (1.208, 0.294), (1.244, 0.353), (1.273, 0.405), (1.294, 0.449), (1.294, 0.462)])
ROUND = np.array([(0.915, 0.345), (0.951, 0.305), (0.990, 0.277), (1.034, 0.256), (1.067, 0.247), (1.097, 0.245), (1.125, 0.248), (1.162, 0.259),
                  (1.190, 0.273), (1.216, 0.290), (1.262, 0.341), (1.290, 0.396), (1.304, 0.445), (1.298, 0.461)])
PANE_REACH = (0.012, 0.085)
BOW = (0.905, 0.040)        # y: the edge along the bow stays, or the parting line of the hood opens
SKIRT_KINK = (0.834, 0.875, 0.0097)  # the lower edge of the hood falls by this much on its last 4 cm; the real one runs on straight


def lower(p: np.ndarray) -> np.ndarray:
    """How far each point of the base mesh goes: the lower line up, the lips of the scoop to their rake."""
    x, y, z = np.abs(p[:, 0]), p[:, 1], p[:, 2]
    out = np.zeros((len(p), 3))
    beside = 1.0 - ease((x - WING[0]) / WING[1])
    out[:, 2] = at(LIFT, y) * ease((at(STILL, y) - z) / (at(STILL, y) - at(BOTTOM, y))) * beside
    scoop = ease((-0.93 - z) / 0.02) * (y > MOUTH[0] - 0.2)
    out[:, 2] += scoop * at(CHIN, y) * ease((CHIN_Z[0] - z) / (CHIN_Z[0] - CHIN_Z[1]))
    down = np.clip((LIP_Z[0] - z - out[:, 2]) / (LIP_Z[0] - LIP_Z[1]), 0.0, 1.0)
    out[:, 1] = scoop * ease((y - MOUTH[0]) / (MOUTH[1] - MOUTH[0])) * (LIP_DY[0] + down * (LIP_DY[1] - LIP_DY[0]))
    return out


def pane(p: np.ndarray, width=None) -> np.ndarray:
    """Points near the lower edge of the side pane go with it to the round line and stay on the surface ``width(y, z)``."""
    out = np.array(p, float)
    y, z = p[:, 1], p[:, 2]
    a, b = PANE[:-1], PANE[1:]
    t = np.clip((((p[:, None, 1:] - a) * (b - a)).sum(2)) / ((b - a) ** 2).sum(1), 0.0, 1.0)
    gap = np.linalg.norm(p[:, None, 1:] - a - t[..., None] * (b - a), axis=2)
    k = gap.argmin(1)
    rows = np.arange(len(p))
    move = ROUND - PANE
    d = move[k] + t[rows, k, None] * (move[k + 1] - move[k])
    share = (1.0 - ease((gap[rows, k] - PANE_REACH[0]) / PANE_REACH[1])) * (np.abs(p[:, 0]) > 0.12) * ease((y - BOW[0]) / BOW[1])
    out[:, 1:] += d * share[:, None]
    if width is not None:
        out[:, 0] += np.sign(p[:, 0]) * np.clip(width(out[:, 1], out[:, 2]) - width(y, z), -0.02, 0.02)
    return out


def skirt_foot(p: np.ndarray) -> np.ndarray:
    """The lower edge of the hood runs straight to its front corner."""
    out = np.array(p, float)
    y0, y1, dz = SKIRT_KINK
    out[:, 2] += dz * np.clip((p[:, 1] - y0) / (y1 - y0), 0.0, 1.0) * (1.0 - ease((p[:, 2] - 0.20) / 0.06))
    return out


# --- shapes of the new parts, as rings of points -----------------------------------------------------

STACK_FRONT, STACK_PITCH, STACK_LENGTH = 3.665, 0.154, 0.125  # bore spacing of the Merlin 6.1 in; C 3.66 to 2.74, P 3.73 to 2.84, D 3.60 to 2.64
STACK_Z = 0.052
FAIRING = (2.700, 3.735, 0.066, 0.075)  # rear end, front end, height of the middle, half height (P, C)
MAST_FOOT, MAST_TIP = (-2.055, 0.335), (-2.074, 0.885)  # P -2.09, D -1.95
MAST_CHORD, MAST_THICK = (0.070, 0.028), (0.030, 0.020)
TAB = np.array([(-4.980, 1.162), (-4.791, 1.155), (-4.877, 0.582), (-5.080, 0.563)])  # rear top, front top, front low, rear low (D, P); past the trailing edge
SHUTTER = (-1.37, -1.96, 0.225, 0.085)  # front end, rear end, half width, how far its rear edge hangs open


def tube(path: np.ndarray, radii: np.ndarray, sides: int) -> list[np.ndarray]:
    """Rings of an elliptic tube along ``path``; ``radii`` = [height, thickness] at each point, height along z."""
    path = np.asarray(path, float)
    tangent = np.gradient(path, axis=0)
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    a = np.linspace(0.0, 2 * np.pi, sides, endpoint=False)
    rings = []
    for c, t, (high, thick) in zip(path, tangent, radii):
        side = np.cross(t, [0.0, 0.0, 1.0])
        side /= np.linalg.norm(side)
        rings.append(c + np.outer(np.cos(a) * thick, side) + np.outer(np.sin(a) * high, np.cross(side, t)))
    return rings


def stack(front: float, x: float, sign: float) -> tuple[list[np.ndarray], list[np.ndarray]]:
    """One exhaust stub: it leaves the cowl, bends aft and a little down, and is open at its end. Shell and dark bore."""
    s = np.array([0.0, 0.20, 0.50, 1.0])
    out = np.array([-0.030, 0.014, 0.041, 0.058])
    path = np.c_[sign * (x + out), front - 0.022 - s * (STACK_LENGTH - 0.022), STACK_Z - 0.020 * s]
    size = np.array([(0.030, 0.024), (0.031, 0.024), (0.030, 0.022), (0.027, 0.020)])
    shell = tube(path, size, 10)
    lip = path[-1] + (shell[-1] - path[-1]) * 0.80
    return shell + [lip], [lip, lip + 0.35 * (path[-2] - path[-1])]


def mast_rings(sides: int = 14) -> list[np.ndarray]:
    """The aerial mast is a blade: 7 cm deep at the foot, 3 cm at the rounded tip."""
    a = np.linspace(0.0, 2 * np.pi, sides, endpoint=False)
    rings = []
    for t, shrink in ((0.0, 1.0), (0.35, 1.0), (0.70, 1.0), (0.975, 1.0), (0.992, 0.75), (1.0, 0.35)):
        chord, thick = (np.interp(t, (0, 1), v) * shrink for v in (MAST_CHORD, MAST_THICK))
        y, z = (np.interp(t, (0, 1), (MAST_FOOT[i], MAST_TIP[i])) for i in (0, 1))
        rings.append(np.c_[np.sin(a) * thick / 2, y + np.cos(a) * chord / 2, np.full(sides, z)])
    return rings


def fairing_grid(skin_x, sign: float, n: int = 8, m: int = 10) -> np.ndarray:
    """Points of the fairing around the stubs, one row per station: a plate with round ends that bulges out above the stubs (P)."""
    y0, y1, zc, half = FAIRING
    round_end = half * (1.0 - np.cos(np.linspace(0.0, np.pi / 2, n)))  # the stations stand close where the outline turns
    stations = np.r_[y0 + round_end, np.linspace(y0 + half, y1 - half, 8)[1:-1], y1 - round_end[::-1]]
    grid = np.empty((len(stations), m, 3))
    for i, s in enumerate(stations):
        inside = max(half - min(s - y0, y1 - s), 0.0)
        high = max(np.sqrt(max(half ** 2 - inside ** 2, 0.0)), 0.004)
        for k, v in enumerate(np.linspace(-1.0, 1.0, m)):
            z = zc + v * high
            rim = np.clip(1.0 - np.hypot(inside, v * high) / half, 0.0, 1.0) if inside > 0 else 1.0 - abs(v)
            bulge = 0.013 * ease(np.array(rim * 5.0)) + 0.016 * ease(np.array(rim * 2.2)) * ease(np.array((v + 0.05) / 0.5))
            grid[i, k] = sign * (skin_x(s, z) - 0.003 + float(bulge)), s, z
    return grid


RAIL_ENDS = (np.array([[0.362, 0.915, 0.343]]), np.array([[0.214, 1.279, 0.479], [0.196, 1.272, 0.492]]))  # in the foot of the bow, in the front post


def pane_rail(opening: np.ndarray, steps: int = 22, sides: int = 8, radius=(0.013, 0.010)) -> list[np.ndarray]:
    """The rim under the side pane: one smooth line along the edge of the cowl skin, ``radius`` = [across, in the side view]."""
    turn = np.arctan2(opening[:, 2] - 0.42, opening[:, 1] - 1.10)
    keep = (turn > -2.72) & (turn < 0.22)
    line = opening[keep][np.argsort(turn[keep])] - [0.006, 0.0, 0.0]
    line = np.vstack([RAIL_ENDS[0], line, RAIL_ENDS[1]])
    way = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
    fine = np.linspace(0.0, way[-1], 400)
    path = np.stack([np.interp(fine, way, line[:, k]) for k in range(3)], 1)
    near = np.exp(-0.5 * ((fine[:, None] - fine) / 0.014) ** 2) * (np.minimum(fine, way[-1] - fine)[:, None] >= np.abs(fine[:, None] - fine) - 1e-9)
    path = (near @ path) / near.sum(1, keepdims=True)  # round the corners; the ends stay
    path = path[np.linspace(0, len(fine) - 1, steps).round().astype(int)]
    tangent = np.gradient(path, axis=0)
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    a = np.linspace(0.0, 2 * np.pi, sides, endpoint=False)
    rings = []
    for c, d in zip(path, tangent):
        u = np.cross(d, [1.0, 0.0, 0.0])
        u /= np.linalg.norm(u)
        rings.append(c + np.outer(np.cos(a) * radius[1], u) + np.outer(np.sin(a) * radius[0], np.cross(d, u)))
    return rings


# --- Blender -----------------------------------------------------------------------------------------

def loose_parts(bm) -> list:
    parts, seen = [], set()
    for start in bm.faces:
        if start in seen:
            continue
        part, todo = [], [start]
        seen.add(start)
        while todo:
            f = todo.pop()
            part.append(f)
            for other in (o for v in f.verts for o in v.link_faces if o not in seen):
                seen.add(other)
                todo.append(other)
        parts.append(part)
    return parts


def uv_key(face, lay) -> tuple:
    """The place of a face in the atlas. A face and its reversed twin (``skin_closure.py``) share it."""
    return tuple(sorted((round(lp[lay].uv.x, 5), round(lp[lay].uv.y, 5)) for lp in face.loops))


def refine(obj) -> int:
    """Cut the long faces of the belly behind the radiator: between their corners the steep part of ``LIFT`` left ripples of 3 mm."""
    import bmesh

    me = obj.data
    count, (ys, zs) = len(me.polygons), CUTS
    normals = np.array([c.vector for c in me.corner_normals]) if me.has_custom_normals else None
    bm = bmesh.new()
    bm.from_mesh(me)
    # Mark the reversed twins while the skin still comes before them: cuts change the order of the faces, and the
    # shadow bake then takes the inside of a face for its outside.
    lay, twin, seen = bm.loops.layers.uv.active, bm.faces.layers.int.new("twin"), set()
    for f in bm.faces:
        key = uv_key(f, lay)
        f[twin] = int(key in seen and me.materials[f.material_index].name == "airframe")
        seen.add(key)
    if normals is not None:  # the packed corner normals of Blender are not interpolated along a cut
        layer = bm.loops.layers.float_vector.new("corner")
        for f in bm.faces:
            for lp in f.loops:
                lp[layer] = normals[lp.index]
    for axis, places in ((1, ys), (2, zs)):
        for place in places:
            near = [f for f in bm.faces if (c := f.calc_center_median()).z < zs[-1] + 0.15 and ys[0] - 0.1 < c.y < ys[-1] + 0.1]
            geom = near + list({e for f in near for e in f.edges}) + list({v for f in near for v in f.verts})
            point, normal = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
            point[axis], normal[axis] = place, 1.0
            bmesh.ops.bisect_plane(bm, geom=geom, dist=2e-3, plane_co=point, plane_no=normal)
    # Triangles only: a larger face can be divided another way once it has moved, and its paint would follow the wrong corners.
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
    bm.to_mesh(me)
    bm.free()
    if normals is not None:
        data = np.empty(len(me.loops) * 3)
        me.attributes["corner"].data.foreach_get("vector", data)
        data = data.reshape(-1, 3)
        me.attributes.remove(me.attributes["corner"])
        me.normals_split_custom_set((data / np.maximum(np.linalg.norm(data, axis=1, keepdims=True), 1e-9)).tolist())
    return len(me.polygons) - count


def drop_parts(obj, unwanted) -> int:
    """Delete the loose parts for which ``unwanted(material, low corner, high corner)`` holds."""
    import bmesh

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    gone = []
    for part in loose_parts(bm):
        co = np.array([obj.matrix_world @ v.co for f in part for v in f.verts])
        if unwanted(obj.data.materials[part[0].material_index].name, co.min(0), co.max(0)):
            gone += part
    bmesh.ops.delete(bm, geom=gone, context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(obj.data)
    bm.free()
    return len(gone)


def old_part(material: str, low: np.ndarray, high: np.ndarray) -> bool:
    """Exhausts, round mast and exit flap of ``build_p51d.py`` (this file has better ones), and a strip in the inlet that no aircraft has."""
    exhaust = material in ("dark", "hot_steel", "exhaust_bore") and low[1] > 2.35 and high[1] < 3.70 and low[2] > -0.05
    mast = material == "dark" and high[2] > 0.85 and high[1] < -0.95
    outlet = material in ("exhaust_bore", "airframe") and low[1] > -1.90 and high[1] < -1.45 and high[2] < -0.75
    splitter = material == "metal_strut" and low[1] > 0.30 and high[1] < 0.75 and high[2] < -0.90
    return bool(exhaust or mast or outlet or splitter)


class Skin:
    """Surface of finished skin nodes: where it is, and the place of any point near it in the paint atlas."""

    def __init__(self, *objects) -> None:
        from mathutils.bvhtree import BVHTree

        verts, faces, self.uv, start = [], [], [], 0
        for o in objects:
            me = o.data
            me.calc_loop_triangles()
            uv = me.uv_layers.active.data
            verts += [o.matrix_world @ v.co for v in me.vertices]
            for t in me.loop_triangles:
                if me.materials[t.material_index].name == "airframe":
                    faces.append([start + v for v in t.vertices])
                    self.uv.append([uv[k].uv.copy() for k in t.loops])
            start += len(me.vertices)
        self.verts, self.faces = verts, faces
        self.tree = BVHTree.FromPolygons(verts, faces, all_triangles=True)

    def hit(self, start, way):
        return self.tree.ray_cast(start, way, 3.0)

    def side(self, sign: float):
        from mathutils import Vector

        def x(y, z):
            h = self.hit(Vector((sign * 1.5, y, z)), Vector((-sign, 0, 0)))[0]
            return abs(h.x) if h else 0.42
        return x

    def paint(self, corners, start, way, axes: tuple[int, int]) -> list:
        """Atlas places of ``corners`` on the paint of the skin triangle that a ray from ``start`` meets, seen along ``way``."""
        i = self.hit(start, way)[2]
        a, b, c = (np.array(self.verts[v])[list(axes)] for v in self.faces[i])
        m = np.linalg.inv(np.array([b - a, c - a]).T)
        ua, ub, uc = (np.array(v) for v in self.uv[i])
        return [ua + np.array([ub - ua, uc - ua]).T @ (m @ (np.array(p)[list(axes)] - a)) for p in corners]


def part(name: str, rings, material, cap=(False, False), closed: bool = True, sharp: float = 40.0):
    """Mesh object from rings of points. ``cap``: close the first and the last ring."""
    import bpy

    n = len(rings[0])
    faces = [(i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k)
             for i in range(len(rings) - 1) for k in range(n if closed else n - 1)]
    faces += [tuple(range(n - 1, -1, -1))] * cap[0] + [tuple(range((len(rings) - 1) * n, len(rings) * n))] * cap[1]
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, v)) for r in rings for v in r], [], faces)
    me.materials.append(material)
    uv = me.uv_layers.new(name="UVMap")
    for lp in me.loops:  # no picture on these materials, only a sound tangent
        x, y, z = me.vertices[lp.vertex_index].co
        uv.data[lp.index].uv = (0.5 + 0.1 * y, 0.5 + 0.1 * (x + z))
    me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), bool))
    me.set_sharp_from_angle(angle=np.radians(sharp))
    obj = bpy.data.objects.new(name, me)
    bpy.data.collections["EXTERIOR"].objects.link(obj)
    return obj


def outward(obj, centre=None) -> None:
    """Faces look away from the middle of the part, or from ``centre``."""
    import bmesh
    from mathutils import Vector

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    if centre is None:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    else:
        bmesh.ops.reverse_faces(bm, faces=[f for f in bm.faces if f.normal.dot(f.calc_center_median() - Vector(centre)) < 0])
    bm.to_mesh(obj.data)
    bm.free()


def join_to(target, parts) -> None:
    """Join ``parts`` to ``target``: it keeps its name, origin and the name of its texture coordinates."""
    import bpy

    name = target.data.uv_layers.active.name
    for o in parts:
        o.data.uv_layers.active.name = name
        for m in o.modifiers:
            o.modifiers.remove(m)
    bpy.ops.object.select_all(action="DESELECT")
    for o in (*parts, target):
        o.hide_set(False)
        o.select_set(True)
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.join()
    target.select_set(False)


def add_metal(mats: dict) -> None:
    """Exhaust stubs, mast and the actuator of the rudder tab. They stand there when the shadows are baked."""
    import bpy

    objects = bpy.data.objects
    hardware = objects["ExteriorHardware"]
    print(f"[lower] {drop_parts(hardware, old_part)} faces of the old exhausts, mast, exit flap and inlet strip go")
    skin, parts = Skin(objects["FuselageFront"]), []
    for sign in (-1.0, 1.0):
        x = skin.side(sign)
        for i in range(6):
            front = STACK_FRONT - i * STACK_PITCH
            shell, bore = stack(front, x(front - 0.03, STACK_Z) + 0.012, sign)
            parts += [part("stub", shell, mats["hot_steel"]), part("bore", bore, mats["exhaust_bore"], cap=(False, True))]
            outward(parts[-2])
            inside = bore[0].mean(0) + 3.0 * (bore[0].mean(0) - bore[1].mean(0))
            outward(parts[-1], inside)
            for f in parts[-1].data.polygons:  # seen from its open end
                f.flip()
    mast = part("mast", mast_rings(), mats["dark"], cap=(False, True), sharp=60.0)
    outward(mast)
    join_to(hardware, [*parts, mast])
    rudder = objects["Rudder"]
    rx = Skin(rudder).side(1.0)
    rod = [(rx(y, z) + out, y, z) for y, z, out in ((-4.66, 0.602, -0.004), (-4.74, 0.600, 0.010), (-4.84, 0.597, 0.017), (-4.915, 0.594, 0.017))]
    horn = [(rx(-4.915, 0.585) + out, -4.915, 0.594 + 0.004 * k) for k, out in enumerate((-0.006, 0.020))]
    rods = [part("tab rod", tube(np.array(rod), np.full((4, 2), 0.0045), 6), mats["metal_strut"], cap=(True, True)),
            part("tab horn", [np.array(h) + np.array([(0, 0.012, 0), (0, 0, 0.005), (0, -0.018, 0), (0, 0, -0.005)]) for h in horn],
                 mats["metal_strut"], cap=(True, True))]
    for o in rods:
        outward(o)
    join_to(rudder, rods)


def add_rail() -> None:
    """The rim under the side pane instead of the tube with five corners of the base mesh. The collar below the glass follows the glass."""
    import bmesh
    import bpy

    frame, cowl = bpy.data.objects["WindscreenFrame"], bpy.data.objects["FuselageCenter"]
    old = drop_parts(frame, lambda m, low, high: low[2] < 0.25 and high[2] < 0.40 and high[1] < 1.29 and low[0] * high[0] > 0)
    print(f"[lower] {old} faces of the old rail go")
    bm = bmesh.new()
    bm.from_mesh(cowl.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    edge = np.array([cowl.matrix_world @ v.co for v in {v for e in bm.edges if e.is_boundary for v in e.verts}])
    bm.free()
    edge = edge[(edge[:, 0] > 0.226) & (edge[:, 1] > 0.92) & (edge[:, 1] < 1.295) & (edge[:, 2] > 0.20) & (edge[:, 2] < 0.48)]
    # Both skins end on the seam at y 1.298; only the edge of the opening itself belongs to the rim.
    edge = edge[np.hypot((edge[:, 1] - 1.10) / 0.215, (edge[:, 2] - 0.42) / 0.19) < 1.0]
    rails = []
    for sign in (1.0, -1.0):
        rails.append(part("rail", [r * [sign, 1, 1] for r in pane_rail(edge)], frame.data.materials[0], cap=(True, True), sharp=50.0))
        outward(rails[-1])
    bm = bmesh.new()
    bm.from_mesh(frame.data)
    for faces in loose_parts(bm):
        verts = list({v for f in faces for v in f.verts})
        co = np.array([v.co for v in verts])
        if co[:, 2].min() < 0.25 and co[:, 0].min() * co[:, 0].max() < 0:
            for v, new in zip(verts, pane(co)):
                v.co = new
    bm.to_mesh(frame.data)
    bm.free()
    join_to(frame, rails)


def add_painted(mats: dict) -> None:
    """Exhaust fairings and exit shutter: they take the paint of the skin behind them, so they come after the bake."""
    import bpy
    from mathutils import Vector

    objects = bpy.data.objects
    front, rear = Skin(objects["FuselageFront"]), Skin(objects["FuselageCenter"], objects["FuselageRear"])
    parts = []
    for sign in (-1.0, 1.0):
        fairing = part("fairing", fairing_grid(front.side(sign), sign), mats["airframe"], closed=False)
        if sum(f.normal.x * sign * f.area for f in fairing.data.polygons) < 0:
            fairing.data.flip_normals()
        uv = fairing.data.uv_layers.active.data
        for f in fairing.data.polygons:
            c = f.center
            corners = [fairing.data.vertices[fairing.data.loops[k].vertex_index].co for k in f.loop_indices]
            places = front.paint(corners, Vector((sign * 1.5, c.y, c.z)), Vector((-sign, 0, 0)), (1, 2))
            for k, place in zip(f.loop_indices, places):
                uv[k].uv = place
        parts.append(fairing)
    parts += shutter(rear, mats)
    join_to(objects["ExteriorHardware"], parts)


def shutter(skin: Skin, mats: dict) -> list:
    """The exit shutter hangs open a little: a tray with side walls under the slope behind the radiator, dark inside."""
    from mathutils import Vector

    y0, y1, half, drop = SHUTTER
    up = Vector((0, 0, 1))

    def skin_z(x, y):
        return skin.hit(Vector((x, y, -2.0)), up)[0].z

    stations, across = np.linspace(y0, y1, 6), np.linspace(-half, half, 6)
    bottom = [[(x, y, skin_z(x, y) - 0.004 - drop * (y0 - y) / (y0 - y1)) for x in across] for y in stations]
    tray = part("shutter", bottom, mats["airframe"], closed=False)
    if tray.data.polygons[0].normal.z > 0:
        tray.data.flip_normals()
    walls = []
    for k in (0, -1):
        x = across[k]
        walls.append(part("cheek", [[row[k], (x, row[k][1], skin_z(x, row[k][1]) + 0.004)] for row in bottom], mats["airframe"], closed=False))
        if walls[-1].data.polygons[-1].normal.x * x < 0:
            walls[-1].data.flip_normals()
    for o in (tray, *walls):
        uv = o.data.uv_layers.active.data
        for f in o.data.polygons:
            c = f.center
            corners = [o.data.vertices[o.data.loops[k].vertex_index].co for k in f.loop_indices]
            for k, place in zip(f.loop_indices, skin.paint(corners, Vector((c.x * 0.98, c.y, -2.0)), up, (0, 1))):
                uv[k].uv = place
    inner = [[(x * 0.99, y, z + 0.005) for x, y, z in row] for row in bottom]
    roof = [[(x * 0.99, y, skin_z(x, y) - 0.004) for x in across] for y in stations[1:]]
    dark = [part("shutter inside", inner, mats["exhaust_bore"], closed=False), part("outlet", roof, mats["exhaust_bore"], closed=False)]
    if dark[0].data.polygons[0].normal.z < 0:
        dark[0].data.flip_normals()
    if dark[1].data.polygons[0].normal.z > 0:
        dark[1].data.flip_normals()
    return [tray, *walls, *dark]
