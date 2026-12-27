"""Struts across the upper corners of the Bf 109 windscreen bow, crossbar to side post (F to K).

Shape and place are from photos of the G-6R3 section and the NMUSAF G-10 (reference-photos/bf109-g6,
cockpit-research/bf109-k4): a round tube whose flattened ends lie on the bow and carry one bolt each.
"""

from __future__ import annotations

from mathutils import Vector

from bf109_hood import CORNER_STEPS, corner_index

INSET = 0.205  # upper bolt from the centre line / half the bow width
DROP = 0.29  # lower bolt below the bow top / bow height
TUBE_R = 0.0070
TAB = (0.030, 0.0030, 0.014)  # length along the bow, thickness, width
BEND = 0.012  # length of the bend on each side of its corner
GUSSET = 0.075  # leg of the gusset plate from the outer corner of the bow (G-6R3)
FLAT = 0.35  # height of the flattened end / tube diameter


def _crossing(bow: list[Vector], axis: int, value: float) -> tuple[Vector, Vector]:
    """Point of the starboard half of the bow at ``value`` of ``axis``, and the direction down the bow there."""
    half = sorted((p for p in bow if p.x >= 0.0), key=lambda p: -p.z)
    for a, b in zip(half, half[1:]):
        if a[axis] != b[axis] and min(a[axis], b[axis]) <= value <= max(a[axis], b[axis]):
            return a.lerp(b, (value - a[axis]) / (b[axis] - a[axis])), (b - a).normalized()
    raise ValueError(f"the bow does not cross {'xyz'[axis]} = {value:.3f}")


def add_bow_braces(c, bow_points, half_width: float, depth: float) -> None:
    """``bow_points``: outer line of the bow at one station. Its section is ``half_width`` wide to each side
    along the aircraft and ``depth`` deep towards the cockpit."""
    bow = [Vector(p) for p in bow_points]
    top, foot = max(p.z for p in bow), min(p.z for p in bow)
    upper, along_top = _crossing(bow, 0, INSET * max(p.x for p in bow))
    lower, along_side = _crossing(bow, 2, top - DROP * (top - foot))
    # Towards the cockpit is to the right of the direction down the starboard half.
    bolts = [p + Vector((along.z, 0.0, -along.x)) * depth * 0.6
             for p, along in ((upper, along_top), (lower, along_side))]
    aft_face = bow[0].y - half_width
    bends = [bolts[0] + along_top * BEND * 1.6, bolts[1] - along_side * BEND * 1.6]
    straight = (bends[1] - bends[0]).normalized()
    path = [bolts[0] + along_top * BEND * 0.5]
    for bend, before, after in ((bends[0], along_top, straight), (bends[1], straight, along_side)):
        a, b = bend - before * BEND, bend + after * BEND
        path += [a.lerp(bend, t).lerp(bend.lerp(b, t), t) for t in (0.0, 0.25, 0.5, 0.75, 1.0)]
    path.append(bolts[1] - along_side * BEND * 0.5)
    for side in (1, -1):
        def place(p: Vector, aft: float) -> tuple[float, float, float]:
            return side * p.x, aft_face - aft, p.z

        tube = c.tube("Windscreen bow brace", [place(p, TUBE_R) for p in path], TUBE_R, "frame", 3)
        ends = [Vector(place(p, TUBE_R)) for p in (path[0], path[-1])]
        for v in tube.data.vertices:  # pressed flat onto the bow at both ends, round after the bend
            round_part = min(1.0, min((v.co - end).length for end in ends) / (2.0 * BEND))
            v.co.y = aft_face - (aft_face - v.co.y) * (FLAT + (1.0 - FLAT) * round_part)
        for bolt, along in zip(bolts, (along_top, along_side)):
            half_tab = along * TAB[0] / 2
            c.strip("Windscreen bow brace tab", place(bolt - half_tab, TAB[1] / 2), place(bolt + half_tab, TAB[1] / 2),
                    TAB[1], TAB[2], "frame")
            c.disk("Windscreen bow brace bolt", place(bolt, TAB[1] + 0.0015), 0.0042, 0.0034, "alloy", 6)


def add_bow_gussets(c, bow_points, half_width: float) -> None:
    """Flat plate across the inside of each upper corner of the bow, as on the G-6R3 (the G-10 has none)."""
    corner = corner_index(len(bow_points))
    arc = range(corner - len(CORNER_STEPS) // 2, corner + len(CORNER_STEPS) // 2 + 1)
    line = [Vector(bow_points[i]) for i in arc]
    reach = GUSSET - CORNER_STEPS[-1]
    line.insert(0, line[0] + (Vector(bow_points[0]) - line[0]).normalized() * reach)
    line.append(line[-1] + (Vector(bow_points[arc[-1] + 1]) - line[-1]).normalized() * reach)
    middle = sum(line, Vector()) / len(line)
    outline = [p + (middle - p).normalized() * 0.003 for p in line]
    for side in (1, -1):
        c.plate("Windscreen bow gusset", [(side * p.x, p.z) for p in outline][::side],
                bow_points[0][1] - half_width - 0.001, 0.003, "frame", 0.0006)
