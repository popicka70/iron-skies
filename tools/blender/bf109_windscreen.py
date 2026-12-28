"""Fixed windscreen of the Bf 109 F to K: armour pane, glazed roof, one quarter-light per side.

One shape for all three aircraft. The 3-views of the G-5 (404 px/m) and the K-4 (405 px/m) draw it alike: glass foot
0.34 m and glass top 0.14 to 0.16 m ahead of the bow, glass 0.22 m high, one straight rail from the foot of the pillar to
the foot of the bow. The museum G-6R3 shows the roof pane between the slim cross-bar and the bow from the inside.
Each builder passes its own datums; the exterior and the cockpit of one aircraft must use the same ones.
"""

from __future__ import annotations

from dataclasses import dataclass

import bpy
from mathutils import Vector

from aircraft_common import cylinder_between, mesh_object, tube_from_points
from bf109_hood import arc_fractions

SIDES = (-1, 1)


@dataclass(frozen=True)
class Datums:
    """Blender frame, starboard half: ``foot`` and ``top`` of the armour pane, half-width of the roof at the bow."""

    bow_y: float
    foot: tuple[float, float, float]
    top: tuple[float, float, float]
    roof_rail_x: float

    def corners(self) -> list[tuple[float, float, float]]:
        """Foot port, foot starboard, top starboard, top port."""
        (fx, fy, fz), (tx, ty, tz) = self.foot, self.top
        return [(-fx, fy, fz), (fx, fy, fz), (tx, ty, tz), (-tx, ty, tz)]

    def rail_index(self, bow) -> int:
        """Point of the starboard-to-port bow line where the roof rail ends."""
        return min(range(len(bow) // 2), key=lambda i: abs(bow[i][0] - self.roof_rail_x))


# All three Bf 109 variants share the same flush canopy roof height (0.863 m at the bow); K-4 keeps its 39.9 deg rake.
F_G = Datums(bow_y=0.330, foot=(0.195, 0.658, 0.625), top=(0.168, 0.481, 0.845), roof_rail_x=0.175)
K = Datums(bow_y=0.330, foot=(0.195, 0.658, 0.625), top=(0.168, 0.474, 0.845), roof_rail_x=0.175)


def _starboard(side: int, corners):
    """Pane foot and pane top on one side."""
    return (corners[1], corners[2]) if side > 0 else (corners[0], corners[3])


def side_of_bow(side: int, bow, rail_i: int) -> list:
    """Bow line of one side, from the sill up to the roof rail."""
    return [bow[i if side > 0 else len(bow) - 1 - i] for i in range(rail_i + 1)]


# --- exterior --------------------------------------------------------------------------------------

def glass(datums: Datums, bow, sill_front=None):
    """Vertices and faces of the outside glass. ``sill_front`` (starboard) adds the pane below the quarter-light (F)."""
    corners = datums.corners()
    rail_i = datums.rail_index(bow)
    count = len(bow)
    tx, ty, tz = datums.top
    verts, faces = list(corners), [(0, 1, 2, 3)]
    arc = bow[rail_i:count - rail_i]
    n = len(arc)
    base = len(verts)
    verts.extend((tx * (1.0 - 2.0 * t), ty, tz) for t in arc_fractions(arc))
    verts.extend(arc)
    faces.extend((base + i, base + n + i, base + n + i + 1, base + i + 1) for i in range(n - 1))
    for side in SIDES:
        foot, shoulder = _starboard(side, corners)
        base = len(verts)
        verts.extend([foot, shoulder, *side_of_bow(side, bow, rail_i)])
        faces.extend((base, base + 2 + i, base + 3 + i) for i in range(rail_i))
        faces.append((base, base + 2 + rail_i, base + 1))
        if sill_front is not None:
            base = len(verts)
            verts.extend([foot, (side * sill_front[0], *sill_front[1:]), bow[0 if side > 0 else -1]])
            faces.append((base, base + 1, base + 2) if side > 0 else (base, base + 2, base + 1))
    return verts, faces


def bars(datums: Datums, bow, exterior, mat, pane_r: float, bow_r: float, roof_r: float) -> list:
    """Outside bars of the pane, the bow, the quarter-light and the roof."""
    corners = datums.corners()
    rail_i = datums.rail_index(bow)
    parts = [cylinder_between(f"WindFrame_{i}", corners[i], corners[(i + 1) % 4], pane_r, exterior, mat, vertices=10)
             for i in range(4)]
    bpy.ops.object.select_all(action="DESELECT")
    parts.append(tube_from_points("WindRearBow", [(x, y + 0.016, z) for x, y, z in bow], bow_r, exterior, mat, resolution=1))
    for side in SIDES:
        foot, shoulder = _starboard(side, corners)
        edge = side_of_bow(side, bow, rail_i)
        parts.append(cylinder_between(f"WindQuarterRail_{side:+.0f}", foot, edge[0], pane_r, exterior, mat, vertices=10))
        parts.append(cylinder_between(f"WindRoofRail_{side:+.0f}", shoulder, edge[-1], roof_r, exterior, mat, vertices=10))
    return parts


def sheet(name: str, upper, lower, exterior, mat):
    """Open sheet-metal strip between two polylines of equal length."""
    n = len(upper)
    faces = [(i, i + 1, n + i + 1, n + i) for i in range(n - 1)]
    return mesh_object(name, [*upper, *lower], faces, exterior, mat, smooth=True, split_angle_deg=40.0)


def _cowl_z(cowl_bvh, x: float) -> float:
    hit, _, _, _ = cowl_bvh.ray_cast(Vector((x, 0.690, 1.2)), Vector((0.0, 0.0, -1.0)), 1.2)
    return hit.z if hit is not None else 0.42


def _pane_foot_skirt(datums: Datums, cowl_bvh, exterior, mat):
    fx, fy, fz = datums.foot
    xs = [fx * (1.0 - 2.0 * i / 12.0) for i in range(13)]
    return sheet("WindCowlSkirt", [(x, fy, fz - 0.004) for x in xs],
                 [(x, 0.690, min(_cowl_z(cowl_bvh, x) - 0.004, fz)) for x in xs], exterior, mat)


def glazed_triangle_skirts(datums: Datums, bow, sill_front, cowl_bvh, exterior, mat) -> list:
    """Sheet metal round the pane below the quarter-light (F): pane foot and front bar to the cowl, sill bar to the sill."""
    parts = [_pane_foot_skirt(datums, cowl_bvh, exterior, mat)]
    for side in SIDES:
        foot, _ = _starboard(side, datums.corners())
        front = Vector((side * sill_front[0], *sill_front[1:]))
        sill = Vector(bow[0 if side > 0 else -1])
        upper, lower = [], []
        for i in range(13):
            if i <= 6:
                p = Vector(foot).lerp(front, i / 6.0)
                x = abs(foot[0]) + (0.312 - abs(foot[0])) * i / 6.0
                lower.append((side * x, 0.690, _cowl_z(cowl_bvh, x) - 0.004))
            else:
                p = front.lerp(sill, (i - 6) / 6.0)
                lower.append((side * 0.314, 0.690 + (sill.y - 0.690) * (i - 6) / 6.0, 0.436))
            upper.append(tuple(p))
        parts.append(sheet(f"WindTriangleSkirt_{side:+.0f}", upper if side > 0 else lower, lower if side > 0 else upper, exterior, mat))
    return parts


def metal_skirts(datums: Datums, bow, cowl_bvh, exterior, mat, edge_x=(0.314, 0.314)) -> list:
    """Sheet metal from the pane foot to the cowl, and under each quarter-light rail to cowl edge and sill (G, K).
    ``edge_x``: half-width of its lower edge at the cowl and along the sill."""
    fx = datums.foot[0]
    parts = [_pane_foot_skirt(datums, cowl_bvh, exterior, mat)]
    for side in SIDES:
        foot, _ = _starboard(side, datums.corners())
        sill = bow[0 if side > 0 else -1]
        upper, lower = [], []
        for i in range(13):
            upper.append(tuple(Vector(foot).lerp(Vector(sill), i / 12.0)))
            if i <= 6:
                x = fx + (edge_x[0] - fx) * i / 6.0
                lower.append((side * x, 0.690, _cowl_z(cowl_bvh, x) - 0.004))
            else:
                lower.append((side * edge_x[1], 0.690 + (sill[1] - 0.690) * (i - 6) / 6.0, 0.436))
        parts.append(sheet(f"WindQuarterFairing_{side:+.0f}", upper if side > 0 else lower, lower if side > 0 else upper, exterior, mat))
    return parts


# --- cockpit ---------------------------------------------------------------------------------------

PANE_PROFILE = [
    (-0.0130, 0.0000), (0.0130, 0.0000), (0.0150, 0.0040), (0.0140, 0.0145), (0.0100, 0.0180), (0.0090, 0.0245),
    (0.0060, 0.0275), (-0.0060, 0.0275), (-0.0090, 0.0245), (-0.0100, 0.0180), (-0.0140, 0.0145), (-0.0150, 0.0040),
]
RAIL_PROFILE = [(-0.010, 0.000), (0.010, 0.000), (0.011, 0.012), (0.007, 0.015), (-0.007, 0.015), (-0.011, 0.012)]


def rail_direction(side: int) -> Vector:
    """From the quarter-light rail into the cockpit."""
    return Vector((-side * 0.80, -0.35, -0.10)).normalized()


def add_armour_pane(c, corners: list[Vector]) -> None:
    """Flat laminated pane with polished edges and its bolted frame: bottom, pillars, slim cross-bar under the roof."""
    c_bl, c_br, _, c_tl = corners
    c.pane("ArmourPane", [tuple(p) for p in corners])
    pane_n = (c_br - c_bl).cross(c_tl - c_bl).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n
    middle = sum(corners, Vector()) * 0.25
    outer = [p + (middle - p).normalized() * 0.018 + pane_n * 0.002 for p in corners]
    inner = [p + pane_n * 0.010 + (middle - p).normalized() * 0.006 for p in outer]
    c.mesh("Armour polished edges", [*outer, *inner],
           [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)], "armour_edge", smooth=False)
    for i in range(4):
        a, b = corners[i], corners[(i + 1) % 4]
        c.swept_section("Windscreen armour channel", [a.lerp(b, k / 6) for k in range(7)], PANE_PROFILE,
                        lambda _p: pane_n, "frame", split_deg=24.0, flange_mat="flange", flange_edges=(8, 9, 10))
        for t in (.16, .38, .62, .84) if i != 2 else (.10, .50, .90):
            c.disk("Windscreen hex bolt", a.lerp(b, t) + pane_n * 0.0275, .0036, .0042, "alloy", 6, tuple(pane_n))
    add_post_bolts(c, corners, pane_n)


def add_post_bolts(c, corners: list[Vector], pane_n: Vector) -> None:
    """One large hex bolt on an end plate at the top of each pillar and a smaller one at its foot (both photos)."""
    for side in SIDES:
        foot, top = _starboard(side, corners)
        up = (top - foot).normalized()
        inboard = Vector((-side * 0.0018, 0.0, 0.0))
        for end, along, reach, radius in ((top, -up, 0.014, 0.0066), (foot, up, 0.016, 0.0050)):
            c.strip("Windscreen post end plate", end + along * 0.006 + pane_n * 0.0280 + inboard,
                    end + along * reach * 2.2 + pane_n * 0.0280 + inboard,
                    0.0166, 0.0030, "frame")
            at = end + along * reach + pane_n * 0.0295 + inboard
            c.disk("Windscreen post washer", at + pane_n * 0.0006, radius * 1.35, 0.0014, "steel", 20, tuple(pane_n))
            c.disk("Windscreen post bolt", at + pane_n * 0.0034, radius, 0.0050, "alloy", 6, tuple(pane_n))


def add_roof_pane(c, corners: list[Vector], bow, rail_i: int):
    """Glass from the cross-bar to the bow (joined into QuarterPanes by the caller)."""
    arc = bow[rail_i:len(bow) - rail_i]
    front = [tuple(corners[2].lerp(corners[3], t)) for t in arc_fractions(arc)]
    return c.skin("QuarterPanes", [front, arc], "glass", smooth=True)


def add_quarter_light(c, side: int, corners: list[Vector], bow, rail_i: int):
    """One side pane with its straight lower rail, and the roof rail that carries the pillar on to the bow."""
    foot, shoulder = _starboard(side, corners)
    edge = [Vector(p) for p in side_of_bow(side, bow, rail_i)]
    faces = [(0, 2 + i, 3 + i) for i in range(rail_i)] + [(0, 2 + rail_i, 1)]
    pane = c.mesh("QuarterPanes", [tuple(foot), tuple(shoulder), *map(tuple, edge)],
                  faces if side > 0 else [f[::-1] for f in faces], "glass")
    inward = rail_direction(side)
    c.swept_section("Windscreen quarter base", [tuple(foot), tuple(edge[0])], RAIL_PROFILE,
                    lambda _p: inward, "frame", split_deg=28.0)
    for t in (.14, .38, .62, .86):
        c.screw(tuple(foot.lerp(edge[0], t) + inward * .0155), .0030, tuple(inward))
    down = roof_rail_direction(side)
    c.swept_section("Windscreen roof rail", [tuple(shoulder), tuple(edge[-1])], RAIL_PROFILE,
                    lambda _p: down, "frame", split_deg=28.0)
    return pane


def roof_rail_direction(side: int) -> Vector:
    return Vector((-side * 0.35, 0.0, -0.94)).normalized()


def add_side_fairing(c, side: int, foot: Vector, bow_foot: Vector) -> None:
    """Sheet metal below the quarter-light rail (G, K), closed onto the dash arch and narrowed
    0.59 m sill shoulder down inside the tub wall, so that no back face of the skin shows."""
    inward, y_bow = rail_direction(side), bow_foot.y
    bx = abs(bow_foot.x) - 0.006
    bz = bow_foot.z - 0.004
    upper = [Vector((side * x, foot.y - 0.006, foot.z - 0.004)) for x in (.100, .150)]
    upper += [foot.lerp(bow_foot, t) + inward * 0.004 + Vector((0.0, 0.0, -0.006)) for t in (.0, .2, .4, .6, .8, 1.0)]
    middle = [Vector((side * x, y, z)) for x, y, z in (
        (.100, .602, .600), (.150, .602, .577), (.190, .602, .549), (.250, .602, .488), (bx - 0.004, .602, bz),
        (bx, .530, bz), (bx, .430, bz), (bx, y_bow, bz))]
    lower = [Vector((side * x, y, z)) for x, y, z in (
        (.100, .602, .592), (.150, .602, .569), (.190, .602, .541), (.250, .602, .480), (.300, .602, .414),
        (.300, .530, .414), (.300, .430, .414), (.300, y_bow, .414))]
    rows = [dense(row) for row in (upper, middle, lower)]
    c.skin("Windscreen side fairing", rows if side > 0 else rows[::-1], "frame", thickness=0.004, smooth=True)


def dense(knots) -> list[tuple[float, float, float]]:
    """Three pieces per span."""
    return [tuple(p.lerp(q, k / 3.0)) for p, q in zip(knots, knots[1:]) for k in range(3)] + [tuple(knots[-1])]
