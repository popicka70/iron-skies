"""Step Pyramid of Djoser at Saqqara — mid-1944 (spec 0025, egypt-delta-1944).

62.5 m high, 6-stepped rectangular pale limestone mastaba pyramid (109 m N-S
x 121 m E-W core; 123.0 x 133.4 m OSM footprint with north mortuary temple &
Serdab court stub), battered stepped masonry courses in weathered Saqqara /
Tura limestone.

Anchor: way/33909574 (Pyramid of Djoser), 122.999 x 133.398 m envelope,
bearing 345.1515 deg. GRADE at NW rim (30.7, 66.7 m; 59.66 m MSL).
"""

import sys
from pathlib import Path

from mathutils import Vector
from mathutils.geometry import tessellate_polygon

sys.path.insert(0, str(Path(__file__).resolve().parent))
from egypt_pyramids import egypt_palette  # noqa: E402
from landmark_mesh import export, material  # noqa: E402

SIZE = (122.999, 133.398)
GRADE = (30.7, 66.7)
BASE_Z = -10.0
Z_GRADE = 0.0

# 13-vertex CCW base ring from way/33909574 (local metres)
DJOSER_RING = (
    (59.45, 66.69), (-61.50, 66.70), (-61.45, -1.39), (-61.42, -66.70),
    (-9.61, -66.69), (12.03, -66.70), (53.44, -66.70), (53.40, -26.33),
    (59.51, -26.34), (61.50, -26.34), (61.49, -11.60), (59.51, -11.61),
    (59.48, 23.74),
)

# 6 authentic stepped mastaba tiers: (z_bot, z_top, x_bot, y_bot, x_top, y_top)
TIERS = (
    (0.4, 11.2, 111.0, 123.0, 106.5, 118.5),
    (11.0, 21.8, 93.0, 105.0, 88.5, 100.5),
    (21.6, 32.4, 75.5, 86.5, 71.0, 82.0),
    (32.2, 43.0, 58.0, 68.5, 54.0, 64.5),
    (42.8, 53.0, 41.5, 51.0, 38.0, 47.5),
    (52.8, 62.5, 25.5, 34.0, 21.5, 29.5),
)


def _extrude_ring(m, ring, z_bot, z_top, mat):
    n = len(ring)
    tris = tessellate_polygon([[Vector((x, y, 0.0)) for x, y in ring]])
    verts = [(x, y, z_bot) for x, y in ring] + [(x, y, z_top) for x, y in ring]
    faces = [(c, b, a) for a, b, c in tris]
    faces.extend((n + a, n + b, n + c) for a, b, c in tris)
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, n + j, n + i))
    m.add(verts, faces, mat)


def build(m, lod):
    pal = egypt_palette()
    saqqara_pale = material("Saqqara pale cream limestone", (0.605, 0.528, 0.382), 0.91)
    saqqara_buff = material("Saqqara weathered buff masonry", (0.525, 0.442, 0.305), 0.93)
    saqqara_step = material("Saqqara shaded step riser", (0.428, 0.352, 0.232), 0.94)

    # 1. Exact 13-vertex Saqqara limestone terrace socket & -10 m skirt
    _extrude_ring(m, DJOSER_RING, BASE_Z, Z_GRADE + 0.45, pal["plateau"])

    # 2. Six monumental battered stepped tiers (LOD0 subdivides each tier into 3 courses)
    cx, cy = -3.0, 0.0
    sub = (3, 2, 1)[lod]
    for idx, (zb, zt, xb, yb, xt, yt) in enumerate(TIERS):
        if lod == 2:
            mat = saqqara_pale if idx % 2 == 0 else saqqara_buff
            m.block(cx, cy, zb, xb, yb, (zt - zb) + 0.05, mat, top=(xt, yt))
        else:
            dz = (zt - zb) / sub
            for s in range(sub):
                f0 = s / sub
                f1 = (s + 1) / sub
                wx0 = xb * (1.0 - f0) + xt * f0
                wy0 = yb * (1.0 - f0) + yt * f0
                wx1 = xb * (1.0 - f1) + xt * f1
                wy1 = yb * (1.0 - f1) + yt * f1
                mat = (saqqara_pale, saqqara_buff, saqqara_step)[(idx + s) % 3]
                m.block(cx, cy, zb + s * dz, wx0, wy0, dz + 0.05, mat, top=(wx1, wy1))
            # Eroded horizontal step terrace cap
            m.block(cx, cy, zt - 0.15, xt + 0.4, yt + 0.4, 0.25, saqqara_pale)

    # 3. North-side (+X) Serdab shrine & Mortuary Temple courtyard stub + South court wall
    if lod < 2:
        m.block(56.5, -18.5, Z_GRADE + 0.4, 7.5, 13.0, 3.2, saqqara_buff, top=(7.0, 12.2))
        m.block(56.0, 12.0, Z_GRADE + 0.4, 7.0, 34.0, 1.8, saqqara_step)
        # Serdab niche opening facing north
        m.block(59.8, -18.5, Z_GRADE + 0.9, 1.2, 3.2, 2.2, pal["recess"])


if __name__ == "__main__":
    export("saqqara-step-pyramid", SIZE, build, grade=GRADE)
