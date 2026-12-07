"""St Peter's Church (Svetas Petera baznica) — Riga, Latvia, mid-1944 burnt ruin (spec 0010 R20a, baltics-1944).

13th-15th century Baltic Brick Gothic three-aisled basilica with ambulatory
chevet and late-17th-century Gotland sandstone west portals (78.8 x 34.9 m;
nave vault originally 30 m; Bindenschu's Baroque timber spire stood 123 m).

Mid-1944 state: ROOFLESS BURNT RUIN WITHOUT SPIRE. On 29 June 1941, German
artillery fire during the capture of Riga ignited the timber spire, which
collapsed and gutted the church, collapsing the nave vaults and destroying
all roofs. The church stood as an open, soot-blackened red-brick shell topped
only by the hollow ~51 m octagonal brick tower stump throughout 1941-1945 (verified
against the CC BY 4.0 wartime photograph of Riga Old Town and St Peter's Church,
1939-1945); reconstruction did not begin until 1967-1973.

OSM anchor: way/45069779 in latvia-261204.osm.pbf; oriented envelope
88.812 x 43.674 m, long-edge bearing 61.2397 deg (+X ENE toward east chevet,
-X WSW west facade and tower).

Height source: europe-30m-tiles-1944 (tile 53,12; H0 = 11.27 m MSL, ring
range 10.02..12.90 m MSL). Deep -6.0 m brick footings, grounded at west
portal (-43.0, -3.0).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (88.812, 43.674)
BASE = -6.0
CY = -3.0  # Main nave & tower centerline inside way/45069779


def make_materials():
    return {
        # Deep aged Baltic red-brown brick (linear RGB calibrated from in-game noon capture)
        "brick": material("RigaPeterBrick", (0.185, 0.036, 0.018), 0.92),
        # Fire-sooted upper brick walls & hollow octagonal tower stump
        "brick_soot": material("RigaPeterSootBrick", (0.085, 0.032, 0.020), 0.96),
        "plinth": material("RigaPeterPlinth", (0.105, 0.090, 0.075), 0.96),
        # Pale weathered Gotland sandstone (Baroque west portals & cornices)
        "sandstone": material("RigaPeterSandstone", (0.34, 0.30, 0.235), 0.89),
        # Fallen vault rubble and charred timber debris inside the gutted shell
        "rubble": material("RigaPeterRubble", (0.11, 0.055, 0.038), 0.97),
        "char": material("RigaPeterCharred", (0.040, 0.036, 0.034), 0.96),
    }


def add_hollow_wall_ring(m, pts, z0, z1, thick, mat, top_mat, *, jagged=False, seed=0):
    """Build a standing hollow masonry wall following a 2D polyline (open or closed)."""
    for idx, ((x0, y0), (x1, y1)) in enumerate(zip(pts, pts[1:])):
        dx, dy = x1 - x0, y1 - y0
        L = math.hypot(dx, dy)
        if L < 0.2:
            continue
        nx, ny = -dy / L * (thick / 2.0), dx / L * (thick / 2.0)
        dz0 = (math.sin((idx + seed) * 2.3) * 1.1) if jagged else 0.0
        dz1 = (math.sin((idx + 1 + seed) * 2.3) * 1.1) if jagged else 0.0
        lo = [(x0 - nx, y0 - ny, z0), (x1 - nx, y1 - ny, z0),
              (x1 + nx, y1 + ny, z0), (x0 + nx, y0 + ny, z0)]
        hi = [(x0 - nx, y0 - ny, z1 + dz0), (x1 - nx, y1 - ny, z1 + dz1),
              (x1 + nx, y1 + ny, z1 + dz1), (x0 + nx, y0 + ny, z1 + dz0)]
        m.prism(lo, hi, mat)
        if top_mat is not None:
            t_hi = [(p[0], p[1], p[2] + 0.55) for p in hi]
            m.prism(hi, t_hi, top_mat)


def add_hollow_octagon(m, cx, cy, z0, z1, r_out, r_in, mat, top_mat, *, openings=True, lod=0):
    """Hollow burnt octagonal brick belfry drum (exact match to 1941-45 photo)."""
    n = 8
    ph = math.pi / 8.0
    out_pts = [(cx + r_out * math.cos(ph + math.tau * i / n),
                cy + r_out * math.sin(ph + math.tau * i / n)) for i in range(n)]
    in_pts = [(cx + r_in * math.cos(ph + math.tau * i / n),
               cy + r_in * math.sin(ph + math.tau * i / n)) for i in range(n)]
    # 8 corner masonry piers from z0 to z1
    for i in range(n):
        j = (i + 1) % n
        if openings and lod < 2:
            # Split face into left pier, right pier, lower sill, mid spandrel, upper lintel
            # leaving two open burnt-out arched windows per face (visible in WW2 photo!)
            def lerp(a, b, t):
                return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
            for t0, t1, za, zb in [
                (0.0, 0.28, z0, z1),
                (0.72, 1.0, z0, z1),
                (0.28, 0.72, z0, z0 + 2.2),
                (0.28, 0.72, z0 + 7.2, z0 + 9.4),
                (0.28, 0.72, z1 - 2.4, z1),
            ]:
                p0, p1 = lerp(out_pts[i], out_pts[j], t0), lerp(out_pts[i], out_pts[j], t1)
                q0, q1 = lerp(in_pts[i], in_pts[j], t0), lerp(in_pts[i], in_pts[j], t1)
                lo = [(p0[0], p0[1], za), (p1[0], p1[1], za), (q1[0], q1[1], za), (q0[0], q0[1], za)]
                hi = [(p0[0], p0[1], zb), (p1[0], p1[1], zb), (q1[0], q1[1], zb), (q0[0], q0[1], zb)]
                m.prism(lo, hi, mat)
        else:
            p0, p1 = out_pts[i], out_pts[j]
            q0, q1 = in_pts[i], in_pts[j]
            lo = [(p0[0], p0[1], z0), (p1[0], p1[1], z0), (q1[0], q1[1], z0), (q0[0], q0[1], z0)]
            hi = [(p0[0], p0[1], z1), (p1[0], p1[1], z1), (q1[0], q1[1], z1), (q0[0], q0[1], z1)]
            m.prism(lo, hi, mat)
        # Soot-darkened coping cornice ring at top of broken drum (NO spire!)
        p0, p1 = out_pts[i], out_pts[j]
        q0, q1 = in_pts[i], in_pts[j]
        c_lo = [(p0[0], p0[1], z1), (p1[0], p1[1], z1), (q1[0], q1[1], z1), (q0[0], q0[1], z1)]
        c_hi = [(p0[0], p0[1], z1 + 0.85), (p1[0], p1[1], z1 + 0.85),
                (q1[0], q1[1], z1 + 0.85), (q0[0], q0[1], z1 + 0.85)]
        m.prism(c_lo, c_hi, top_mat)


def add_pierced_wall(m, x0, y0, x1, y1, z0, z1, thick, n_bays, mat, soot_mat, *, lod=0, seed=0):
    """Standing burnt masonry wall with tall empty Gothic lancet openings."""
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L < 0.5:
        return
    nx, ny = -dy / L * (thick / 2.0), dx / L * (thick / 2.0)

    def seg_box(t0, t1, za, zb, m_use):
        ax, ay = x0 + dx * t0, y0 + dy * t0
        bx, by = x0 + dx * t1, y0 + dy * t1
        lo = [(ax - nx, ay - ny, za), (bx - nx, by - ny, za),
              (bx + nx, by + ny, za), (ax + nx, ay + ny, za)]
        hi = [(ax - nx, ay - ny, zb), (bx - nx, by - ny, zb),
              (bx + nx, by + ny, zb), (ax + nx, ay + ny, zb)]
        m.prism(lo, hi, m_use)

    if lod == 2 or n_bays <= 0:
        seg_box(0.0, 1.0, z0, z1, mat)
        return

    # Base dado wall below window sills
    sill_z = max(2.8, z1 * 0.25)
    head_z = z1 - 2.6
    seg_box(0.0, 1.0, z0, sill_z, mat)
    for b in range(n_bays):
        u0 = b / n_bays
        u1 = (b + 1) / n_bays
        p_w = 0.26 / n_bays
        # Left and right wall piers framing the hollow burnt window opening
        seg_box(u0, u0 + p_w, sill_z, z1, mat)
        seg_box(u1 - p_w, u1, sill_z, z1, mat)
        # Jagged soot-darkened upper spandrel / ruined parapet
        dz = 0.75 * math.sin((b + seed) * 2.1)
        seg_box(u0, u1, head_z, z1 + dz, soot_mat)
        # Exterior buttress between bays
        bx, by = x0 + dx * u0, y0 + dy * u0
        ux, uy = dx / L, dy / L
        # Place buttress on outer side (handled by caller for cleaner sign)


def build(m, lod):
    mats = make_materials()
    brick = mats["brick"]
    soot = mats["brick_soot"]
    plinth = mats["plinth"]
    stone = mats["sandstone"]
    rubble = mats["rubble"]
    char = mats["char"]

    # --- 1. Massive Square Brick West Front & Tower Base (x = -44.2..-29.0, y = -21.5..+15.6) ---
    # Central square tower shaft (x = -44.2..-29.4, y = -10.8..+4.8, z = BASE..32.5 m)
    tx, ty = -36.8, CY
    m.block(tx, ty, BASE, 15.2, 16.0, -BASE + 2.5, plinth)
    m.block(tx, ty, 2.5, 14.8, 15.6, 29.5, brick)
    # Cornice transition from square shaft to octagonal belfry drum (z = 31.8..33.0 m)
    m.block(tx, ty, 31.8, 15.6, 16.4, 1.2, stone)
    # Flanking west aisle wings with sloping triangular shoulders (matches WW2 photo!)
    for sy in (-1, 1):
        wy = CY + sy * 13.0
        m.block(-36.5, wy, BASE, 14.8, 10.6, -BASE + 16.5, brick)
        # Sloping brick gable shoulder rising up against the tower side
        m.block(-36.5, CY + sy * 11.2, 16.5, 14.2, 7.0, 9.5, brick, top=(13.8, 1.8))
    # Three pale Gotland sandstone Baroque west portals on -X facade (1692)
    if lod < 2:
        for py_p, pw, ph in [(CY, 5.2, 11.2), (CY - 12.8, 3.8, 8.2), (CY + 12.8, 3.8, 8.2)]:
            m.block(-44.35, py_p, 0.0, 0.9, pw + 1.2, ph, stone)
            m.block(-44.65, py_p, 0.0, 0.5, pw * 0.55, ph * 0.72, char)
            # Broken Baroque pediment over portal
            m.block(-44.45, py_p, ph, 1.1, pw + 1.6, 1.8, stone, top=(0.9, pw * 0.45))
        # Twin arched mid-windows & upper blind arches on west tower face (seen in WW2 photo!)
        for dy_w in (-2.4, +2.4):
            m.block(-44.25, ty + dy_w, 17.5, 0.45, 2.1, 4.4, char)
            m.block(-44.25, ty + dy_w, 25.0, 0.55, 2.6, 5.2, char)
        # Scorched upper rim above tower base
        m.block(tx, ty, 30.8, 15.0, 15.8, 1.0, soot)

    # --- 2. Hollow Burnt Octagonal Belfry Stump (z = 33.0..51.0 m; NO SPIRE IN 1944!) ---
    add_hollow_octagon(m, tx, ty, 33.0, 50.8, 6.85, 5.15, brick, soot, openings=True, lod=lod)
    # Dark scorched inner floor inside hollow tower drum at z = 34 m
    m.block(tx, ty, 33.0, 9.6, 9.6, 1.0, char)

    # --- 3. Gutted, Roofless Triple-Aisled Brick Gothic Basilica (x = -29.5..+25.0) ---
    # South outer aisle wall (y = -21.4, x = -29.5..+25.0) & North outer aisle wall (y = +15.5)
    add_pierced_wall(m, -29.5, -21.3, +25.0, -21.3, BASE, 15.8, 1.5, 6, brick, soot, lod=lod, seed=1)
    add_pierced_wall(m, -29.5, +15.4, +21.0, +15.4, BASE, 15.8, 1.5, 5, brick, soot, lod=lod, seed=3)
    # North projecting vestry/chapel block matching OSM bump at (-2.3, +21.7)
    add_pierced_wall(m, -14.5, +21.2, +9.5, +21.2, BASE, 13.5, 1.4, 3, brick, soot, lod=lod, seed=5)
    add_hollow_wall_ring(m, [(-14.5, +15.4), (-14.5, +21.2)], BASE, 13.5, 1.4, brick, soot, jagged=True)
    add_hollow_wall_ring(m, [(+9.5, +15.4), (+9.5, +21.2)], BASE, 13.5, 1.4, brick, soot, jagged=True)

    # Tall standing central nave clerestory walls (hollow & roofless, z = 0..26.5 m)
    add_pierced_wall(m, -29.5, -11.4, +23.0, -11.4, 0.0, 26.5, 1.6, 6, brick, soot, lod=lod, seed=7)
    add_pierced_wall(m, -29.5, +5.4, +23.0, +5.4, 0.0, 26.5, 1.6, 6, brick, soot, lod=lod, seed=11)

    # Exterior stepped brick buttresses & flying buttress arches bridging aisles to clerestory
    if lod < 2:
        for xb in (-22.0, -13.5, -5.0, +3.5, +12.0, +20.5):
            # South outer buttress + flying arch
            m.block(xb, -22.0, BASE, 1.45, 1.7, -BASE + 16.5, brick, top=(1.2, 1.1))
            m.beam((xb, -21.3, 15.0), (xb, -11.5, 22.8), 1.05, brick, depth=1.35, sides=4)
            # North outer buttress + flying arch
            m.block(xb, +16.1, BASE, 1.45, 1.7, -BASE + 16.5, brick, top=(1.2, 1.1))
            m.beam((xb, +15.4, 15.0), (xb, +5.5, 22.8), 1.05, brick, depth=1.35, sides=4)
            # Broken interior nave arcade piers & transverse rubble stubs
            if lod == 0:
                m.block(xb, -10.8, 0.0, 1.8, 1.8, 16.0, soot)
                m.block(xb, +4.8, 0.0, 1.8, 1.8, 16.0, soot)

    # --- 4. Polygonal East Ambulatory Choir / Chevet (roofless brick shell, x = +20..+43 m) ---
    # Outer ambulatory ring (r = 18.2 m around (24.0, CY))
    amb_pts = []
    for k in range(8):
        a = -math.pi * 0.52 + math.pi * 1.04 * (k / 7.0)
        amb_pts.append((23.5 + 19.2 * math.cos(a), CY + 18.2 * math.sin(a)))
    add_hollow_wall_ring(m, amb_pts, BASE, 15.6, 1.55, brick, soot, jagged=True, seed=13)
    # Inner tall choir apse clerestory ring (r = 9.2 m around (23.5, CY), z = 0..26.0 m)
    choir_pts = []
    for k in range(7):
        a = -math.pi * 0.5 + math.pi * (k / 6.0)
        choir_pts.append((23.0 + 10.5 * math.cos(a), CY + 8.4 * math.sin(a)))
    add_hollow_wall_ring(m, choir_pts, 0.0, 26.2, 1.5, brick, soot, jagged=True, seed=17)
    # Ambulatory radial flying buttresses
    if lod < 2:
        for k in range(1, 6):
            a = -math.pi * 0.45 + math.pi * 0.90 * (k / 6.0)
            ca, sa = math.cos(a), math.sin(a)
            m.beam((23.5 + 18.8 * ca, CY + 17.8 * sa, 14.5),
                   (23.0 + 10.5 * ca, CY + 8.4 * sa, 22.5), 1.0, brick, depth=1.3, sides=4)

    # --- 5. Gutted Interior Floor & Collapsed Brick Vault Rubble Mounds ---
    # Ground-level scorched nave floor + polygonal chevet floor (no protruding corners!)
    m.block(-2.0, CY, BASE, 54.0, 35.4, -BASE + 0.5, char)
    chevet_poly = [(23.5, CY - 17.5), *amb_pts, (23.5, CY + 17.5)]
    m.prism([(x, y, BASE) for x, y in chevet_poly],
            [(x, y, 0.5) for x, y in chevet_poly], char)
    if lod < 2:
        for rx, ry, rw, rl, rh in [
            (-18.0, CY - 2.0, 12.0, 9.5, 3.2),
            (-4.0, CY + 3.0, 14.0, 10.0, 3.8),
            (+10.0, CY - 3.5, 13.0, 9.0, 3.4),
            (+24.0, CY + 0.5, 11.0, 11.0, 2.9),
            (-12.0, CY - 15.0, 15.0, 6.5, 2.4),
            (+6.0, CY + 10.5, 14.0, 6.0, 2.2),
        ]:
            m.block(rx, ry, 0.3, rw, rl, rh, rubble, top=(rw * 0.42, rl * 0.38))


if __name__ == "__main__":
    export("riga-st-peters", SIZE, build, grade=(-43.0, CY))
