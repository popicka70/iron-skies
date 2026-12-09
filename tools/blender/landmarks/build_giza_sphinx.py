"""Great Sphinx of Giza — mid-1944 (spec 0025, egypt-delta-1944).

Reclining limestone lion (~73 m long, ~20.2 m high) with horizontal sandstone-
banded strata, extended stepped-masonry forepaws, rose-granite Dream Stele of
Thutmose IV between the paws, flaring Pharaonic nemes headdress, and eroded
head facing ENE inside its sunken limestone quarry floor.

Anchor: way/540058405 (The Great Sphinx), 86.068 x 21.673 m envelope,
bearing 71.5333 deg (+X ENE head/paws, -X WSW rump/tail).
GRADE at West plateau rim (-42.5, 0.0 m; 29.09 m MSL); quarry floor sits at
-2.2 m relative to GRADE with a -14 m pale limestone skirt into the eastern
temple basin (22.89 m MSL) and stepped western quarry rim (+0.8 m).
"""

import sys
from pathlib import Path

from mathutils import Vector
from mathutils.geometry import tessellate_polygon

sys.path.insert(0, str(Path(__file__).resolve().parent))
from egypt_pyramids import egypt_palette  # noqa: E402
from landmark_mesh import export, material  # noqa: E402
from masonry import section  # noqa: E402

SIZE = (86.068, 21.673)
GRADE = (-42.5, 0.0)
BASE_Z = -14.0
Z_FLOOR = -2.2  # Quarry floor inside enclosure; crown reaches Z_FLOOR + 20.2 = +18.0 m

# Exact 39-vertex U-shaped footprint ring from way/540058405 (CCW, local metres)
SPHINX_RING = (
    (-11.54, 6.83), (-12.81, 10.78), (-33.33, 10.84), (-37.86, 8.26),
    (-40.78, 5.27), (-42.35, 2.70), (-43.03, -0.24), (-42.84, -3.11),
    (-40.99, -6.34), (-38.38, -9.31), (-33.74, -10.84), (-12.54, -10.84),
    (-11.79, -5.83), (10.05, -6.05), (11.79, -6.81), (12.80, -8.55),
    (13.14, -10.10), (21.49, -9.28), (41.27, -8.85), (42.62, -7.87),
    (43.03, -6.26), (42.46, -4.17), (41.40, -3.14), (25.65, -2.90),
    (24.81, -1.42), (24.80, 0.31), (24.75, 1.95), (25.68, 3.13),
    (41.16, 3.16), (42.72, 4.29), (43.00, 5.62), (42.73, 7.12),
    (41.43, 8.06), (21.89, 8.86), (12.45, 10.27), (11.60, 8.32),
    (10.13, 7.10), (8.74, 6.71), (2.94, 6.75),
)


def _extrude_ring(m, ring, z_bot, z_top, mat):
    """Triangulate a concave CCW ring and extrude a watertight solid prism."""
    n = len(ring)
    tris = tessellate_polygon([[Vector((x, y, 0.0)) for x, y in ring]])
    verts = [(x, y, z_bot) for x, y in ring] + [(x, y, z_top) for x, y in ring]
    faces = [(c, b, a) for a, b, c in tris]
    faces.extend((n + a, n + b, n + c) for a, b, c in tris)
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, n + j, n + i))
    m.add(verts, faces, mat)


def _banded_hull(m, cx, cy, z0, length, width, height, bands, mats, *, taper_l=0.88, taper_w=0.82):
    """Build a horizontally stratified limestone mass with stepped/battered strata."""
    n = len(bands)
    prev_h = 0.0
    for idx, (frac_h, scale_l, scale_w) in enumerate(bands):
        z_lo = z0 + prev_h * height
        z_hi = z0 + frac_h * height
        l_lo = length * (1.0 - prev_h * (1.0 - taper_l)) * scale_l
        w_lo = width * (1.0 - prev_h * (1.0 - taper_w)) * scale_w
        l_hi = length * (1.0 - frac_h * (1.0 - taper_l)) * scale_l
        w_hi = width * (1.0 - frac_h * (1.0 - taper_w)) * scale_w
        m.block(cx, cy, z_lo, l_lo, w_lo, (z_hi - z_lo) + 0.04,
                mats[idx % len(mats)], top=(l_hi, w_hi))
        prev_h = frac_h


def build(m, lod):
    pal = egypt_palette()
    sphinx_buff = material("Sphinx sandstone-banded limestone", (0.528, 0.432, 0.285), 0.94)
    sphinx_ochre = material("Sphinx eroded amber marl band", (0.455, 0.352, 0.215), 0.95)
    sphinx_dark = material("Sphinx weathered strata shadow", (0.355, 0.268, 0.162), 0.96)
    paw_repair = material("Sphinx repaired limestone paw masonry", (0.565, 0.482, 0.345), 0.92)
    strata = (sphinx_buff, sphinx_ochre, sphinx_buff, sphinx_dark)

    # 1. Exact 39-vertex U-shaped limestone quarry floor plinth (-14 m skirt -> Z_FLOOR)
    _extrude_ring(m, SPHINX_RING, BASE_Z, Z_FLOOR + 0.15, pal["plateau"])

    # Western quarry bench / haunch ledge rising just above the 29.7 m west DEM rim
    m.block(-28.0, 0.0, Z_FLOOR, 29.5, 20.8, 3.0, pal["plateau"], top=(28.0, 19.8))

    # 2. Reclining lion body (x = -41 .. +14 m, back crest reaches +7.6 m above floor)
    body_h = 9.4
    if lod < 2:
        # Rear haunches & rounded tail end (x = -41 .. -12)
        _banded_hull(m, -26.5, 0.0, Z_FLOOR + 0.1, 28.5, 18.2, body_h * 0.92,
                     ((0.28, 1.00, 1.00), (0.55, 0.95, 0.94), (0.82, 0.88, 0.84), (1.0, 0.78, 0.72)),
                     strata)
        # Curled tail wrapping around right haunch (-Y side)
        m.block(-27.0, -9.2, Z_FLOOR + 0.2, 16.0, 2.2, 3.4, sphinx_ochre, top=(14.5, 1.6))
        # Mid-torso / ribcage (slightly waisted, x = -12.5 .. +5.0)
        _banded_hull(m, -4.0, 0.0, Z_FLOOR + 0.1, 18.5, 12.6, body_h * 0.96,
                     ((0.28, 1.00, 1.00), (0.55, 0.96, 0.94), (0.82, 0.90, 0.86), (1.0, 0.80, 0.74)),
                     strata)
        # Broad muscular shoulders & chest (x = +3.5 .. +23.5)
        _banded_hull(m, 12.5, 0.0, Z_FLOOR + 0.1, 18.0, 15.8, body_h * 1.04,
                     ((0.28, 1.00, 1.00), (0.55, 0.96, 0.94), (0.82, 0.90, 0.86), (1.0, 0.82, 0.76)),
                     strata)
        # Sloped chest apron stepping down toward the Dream Stele
        m.block(20.5, 0.0, Z_FLOOR + 0.1, 8.0, 11.0, 5.2, sphinx_buff, top=(4.5, 9.2))
    else:
        m.block(-12.0, 0.0, Z_FLOOR + 0.1, 56.0, 15.0, body_h * 0.95, sphinx_buff, top=(48.0, 11.5))

    # 3. Extended stepped-masonry forepaws (x = +13 .. +42.5, open between y = -3.1 .. +3.1)
    for side in (-1.0, 1.0):
        py = side * 6.0
        # Main paw shaft
        m.block(27.5, py, Z_FLOOR + 0.1, 29.0, 5.4, 3.3, paw_repair, top=(27.8, 4.6))
        if lod < 2:
            # Upper shoulder/arm junction + rounded paw toe pad
            m.block(17.5, py, Z_FLOOR + 3.2, 9.5, 4.8, 2.2, sphinx_ochre, top=(8.0, 4.0))
            m.block(40.8, py, Z_FLOOR + 0.1, 3.8, 5.2, 2.4, paw_repair, top=(2.6, 4.2))
            if lod == 0:
                # Claw / toe ridges on front of each paw
                for ty_off in (-1.4, 0.0, 1.4):
                    m.block(42.2, py + ty_off, Z_FLOOR + 0.1, 1.5, 1.0, 1.5, sphinx_dark,
                            top=(0.9, 0.8))

    # 4. Rose-granite Dream Stele of Thutmose IV between the forepaws (x = +24.8, y = 0)
    m.block(24.8, 0.0, Z_FLOOR + 0.15, 0.95, 2.3, 3.5, pal["granite_red"], top=(0.8, 2.15))
    if lod < 2:
        m.block(24.8, 0.0, Z_FLOOR + 3.6, 0.8, 2.0, 0.55, pal["granite_pink"], top=(0.7, 1.3))

    # 5. Neck, flaring Pharaonic nemes headdress, face & crown (top = Z_FLOOR + 20.2 = +18.0 m)
    z_neck = Z_FLOOR + 9.2
    z_top = Z_FLOOR + 20.2
    # Eroded banded neck column
    m.block(15.2, 0.0, z_neck - 0.3, 8.6, 8.8, 3.4, sphinx_ochre, top=(7.8, 8.0))
    # Flaring nemes headdress lappets / wings (wide trapezoidal silhouette)
    z_nemes0 = z_neck + 2.6
    m.block(15.0, 0.0, z_nemes0, 9.6, 13.8, 4.4, sphinx_buff, top=(8.6, 11.4))
    m.block(15.2, 0.0, z_nemes0 + 4.2, 8.8, 11.4, 3.2, sphinx_ochre, top=(6.6, 7.6))
    # Front lappets hanging down onto shoulders
    if lod < 2:
        for side in (-1.0, 1.0):
            m.block(18.6, side * 4.5, z_neck + 0.2, 2.6, 2.6, 4.6, sphinx_buff, top=(2.2, 2.4))
    # Sculpted face block, brow ridge, nose stub, chin & royal crown plateau
    m.block(18.8, 0.0, z_nemes0 + 0.6, 3.6, 6.2, 5.4, sphinx_buff, top=(3.0, 5.4))
    if lod < 2:
        # Brow ridge, recessed eye sockets, broken nose & jaw
        m.block(20.4, 0.0, z_nemes0 + 4.4, 1.2, 5.2, 1.1, sphinx_buff)
        m.block(20.1, 0.0, z_nemes0 + 3.4, 0.9, 4.4, 1.0, sphinx_dark)
        m.block(20.5, 0.0, z_nemes0 + 1.4, 1.3, 4.0, 1.8, sphinx_buff, top=(1.0, 3.4))
        # Uraeus / flattened crown top reaching z_top (+18.0 m)
        section(m, 15.6, 0.0, [
            (z_nemes0 + 7.1, 4.0),
            (z_top - 0.3, 3.2),
            (z_top, 2.2),
        ], sphinx_buff, (10, 8, 6)[lod])


if __name__ == "__main__":
    export("giza-sphinx", SIZE, build, grade=GRADE)
