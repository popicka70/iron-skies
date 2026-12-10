"""Vorontsov Palace, Alupka, Crimea (spec 0010 R30a).

Edward Blore (with William Hunt on site), 1828-1848 for Count Mikhail
Vorontsov: built of local dark greenish-grey volcanic diabase, combining an
English Tudor / Scottish-Baronial north front facing Mount Ai-Petri with an
Indo-Saracenic / Moorish Alhambra south portal and tiered Lion Terrace facing
the Black Sea. Survived mid-1944 intact (hosted the British delegation during
the February 1945 Yalta Conference).

OSM anchor: pinned Ukraine extract maps the palace as individual connected
buildings without an enclosing relation. Anchored on the central Main Building
(way/270068138, Glavnyy korpus, 894.3 m2, height=14 m, envelope 35.369 x
29.378 m, long edge bearing 32.76 deg: +X ENE toward Library, +Y NNW uphill
toward Ai-Petri, -Y SSE downhill toward the Black Sea). Following playbook
section 7 (Bruges/Brussels/Matthias pattern), the model also carries the
immediately connected Blore ensemble in exact OSM coordinates -- Winter Garden
(way/270064791), Grand Dining Hall (way/270126849), Clock Tower & west arcade
(way/270117661..665, 270120099), Library & east wing (way/270068140,
way/103623194, way/270126856) and the terraced Lion Staircase down the south
slope -- with matching exclusion polygons in precincts.tres.

Slope conformance: geodetic GLO-90 terrain falls ~12 m from the Clock Tower
(+4.7 m at y=+36) through the Main Building (0.0 m at y=0, 48.85 m MSL) down
to the lower south garden terrace (-9.5 m at y=-45). Each wing and terrace
tier is seated at its exact local DEM elevation with 9 m deep dark-diabase
footings so nothing floats or buries on the coastal mountain slope.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face, pinnacle
from landmark_mesh import export, material
from london_common import clock_face
from masonry import section

SIZE = (35.369, 29.378)
SKIRT = 9.0


def add_hip_roof(m, x0, x1, y0, y1, z, peak, mat, *, hip_x=2.0, hip_y=0.0):
    xm, ym = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    base = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]
    if hip_y > 0.0:
        ra, rb = (xm, y0 + hip_y, peak), (xm, y1 - hip_y, peak)
        m.add([*base, ra, rb],
              [(0, 1, 4), (1, 2, 5, 4), (2, 3, 5), (3, 0, 4, 5)], mat)
    else:
        ra, rb = (x0 + hip_x, ym, peak), (x1 - hip_x, ym, peak)
        m.add([*base, ra, rb],
              [(0, 1, 5, 4), (1, 2, 5), (2, 3, 4, 5), (3, 0, 4)], mat)


def add_crenellations(m, x0, x1, y0, y1, z, h, mat, lod, *, pitch=2.4):
    """Crenellated parapet wall + merlons along all four sides of a rectangle."""
    t = 0.55
    w, d = x1 - x0, y1 - y0
    xm, ym = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    # Continuous base parapet
    m.block(xm, y0 + t / 2, z, w, t, h * 0.45, mat)
    m.block(xm, y1 - t / 2, z, w, t, h * 0.45, mat)
    m.block(x0 + t / 2, ym, z, t, d, h * 0.45, mat)
    m.block(x1 - t / 2, ym, z, t, d, h * 0.45, mat)
    if lod == 2:
        return
    step = pitch if lod == 0 else pitch * 1.6
    nx = max(2, int(w / step))
    for i in range(nx):
        xx = x0 + (i + 0.5) * w / nx
        for yy in (y0 + t / 2, y1 - t / 2):
            m.block(xx, yy, z + h * 0.45, step * 0.46, t * 1.05, h * 0.55, mat)
    ny = max(2, int(d / step))
    for i in range(ny):
        yy = y0 + (i + 0.5) * d / ny
        for xx in (x0 + t / 2, x1 - t / 2):
            m.block(xx, yy, z + h * 0.45, t * 1.05, step * 0.46, h * 0.55, mat)


def add_window_row(m, fx, fy, nx, ny, span, z0, wh, count, glass, trim, lod, *, pointed=False):
    """Row of tall Tudor mullioned or pointed Moorish windows on an axis face."""
    if lod == 2:
        return
    f = face(fx, fy, 0.0, nx, ny)
    ww = min(2.4, span / count * 0.58)
    for i in range(count):
        u = span * ((i + 0.5) / count - 0.5)
        if pointed:
            pts = [(-ww / 2, z0), (ww / 2, z0), (ww / 2, z0 + wh * 0.72),
                   (0.0, z0 + wh), (-ww / 2, z0 + wh * 0.72)]
        else:
            pts = [(-ww / 2, z0), (ww / 2, z0), (ww / 2, z0 + wh), (-ww / 2, z0 + wh)]
        m.add([f(u + px, pz, 0.07) for px, pz in pts], [tuple(range(len(pts)))], glass)
        if lod == 0:
            for a, b in zip(pts, pts[1:] + pts[:1]):
                m.beam(f(u + a[0], a[1], 0.14), f(u + b[0], b[1], 0.14), 0.14, trim)
            # Tudor stone mullion + transom
            m.beam(f(u, z0, 0.14), f(u, z0 + wh * 0.85, 0.14), 0.10, trim)
            m.beam(f(u - ww / 2, z0 + wh * 0.52, 0.14), f(u + ww / 2, z0 + wh * 0.52, 0.14), 0.10, trim)


def add_tudor_chimney(m, x, y, z0, h, mat, trim, lod):
    """Clustered English Tudor octagonal stone chimney stack (iconic Blore skyline!)."""
    m.block(x, y, z0, 1.95, 1.15, h * 0.52, mat)
    m.block(x, y, z0 + h * 0.48, 1.74, 0.98, 0.30, trim)
    m.block(x, y, z0 + h * 0.70, 1.88, 1.12, 0.20, trim)
    flues = [(-0.44, 0.00), (0.44, 0.00), (0.00, 0.33)]
    if lod < 2:
        flues.append((0.00, -0.33))
    for dx, dy in flues:
        section(m, x + dx, y + dy,
                [(z0 + h * 0.50, 0.27), (z0 + h * 0.88, 0.25),
                 (z0 + h * 0.94, 0.31), (z0 + h, 0.33)],
                trim, (8, 6, 4)[lod])


def add_minaret_turret(m, x, y, z0, shaft_h, r, stone, trim, lod):
    """Slender Indo-Saracenic / Moorish pinnacle turret with onion finial."""
    sides = (12, 8, 6)[lod]
    m.block(x, y, z0, r * 2.1, r * 2.1, shaft_h, stone)
    z1 = z0 + shaft_h
    m.block(x, y, z1, r * 2.5, r * 2.5, 0.45, trim)
    # Slender lantern neck + bulbous onion cap
    section(m, x, y, [
        (z1 + 0.45, r * 0.72), (z1 + 1.9, r * 0.72),
        (z1 + 2.2, r * 1.15), (z1 + 2.8, r * 1.25),
        (z1 + 3.4, r * 0.85), (z1 + 4.0, r * 0.25),
        (z1 + 4.7, 0.06),
    ], trim, sides)


def add_onion_dome_tower(m, x, y, z0, w, shaft_h, dome_h, stone, trim, roof, lod):
    """Square palace tower crowned by Blore's bulbous Indian-Moorish cupola (seen in ref_03.jpg)."""
    m.block(x, y, z0, w, w, shaft_h, stone)
    z1 = z0 + shaft_h
    m.block(x, y, z1 - 0.5, w + 0.6, w + 0.6, 0.55, trim)
    add_crenellations(m, x - w / 2, x + w / 2, y - w / 2, y + w / 2, z1, 1.1, trim, lod, pitch=1.8)
    # Corner miniature finials
    if lod < 2:
        for sx in (-1, 1):
            for sy in (-1, 1):
                pinnacle(m, x + sx * w * 0.46, y + sy * w * 0.46, z1 + 0.8, 0.55, 2.2, trim, lod)
    # Bulbous Moorish onion dome
    r = w * 0.40
    sides = (16, 12, 8)[lod]
    section(m, x, y, [
        (z1 + 0.2, r * 0.88),
        (z1 + dome_h * 0.22, r * 1.08),
        (z1 + dome_h * 0.46, r * 1.00),
        (z1 + dome_h * 0.68, r * 0.58),
        (z1 + dome_h * 0.85, r * 0.20),
        (z1 + dome_h, 0.06),
    ], roof, sides)


def _horseshoe_arch(r, zc, n, rscale=1.0, amp=0.0, lobes=9, ogee=0.55):
    """Alhambra horseshoe outline in (x, z); amp > 0 makes a scalloped soffit."""
    pts = []
    for i in range(n + 1):
        t = i / n
        ang = math.radians(-18.0 + 216.0 * t)
        rr = r * rscale * (1.0 + amp * math.sin(lobes * t * math.pi) ** 2)
        px = rr * math.cos(ang)
        pz = zc + rr * 1.10 * math.sin(ang)
        pz += ogee * (1.0 - abs(t - 0.5) * 2.0) ** 3
        pts.append((px, pz))
    return pts


def add_bartizan(m, x, y, z0, r, h, stone, trim, lod):
    """Corbelled round Scottish-Baronial bartizan with a crenellated crown."""
    section(m, x, y, [(z0 - r * 1.9, r * 0.42), (z0 - r * 0.35, r * 0.92),
                      (z0, r), (z0 + h * 0.62, r)], stone, (12, 8, 6)[lod])
    m.block(x, y, z0 + h * 0.62, r * 2.25, r * 2.25, 0.28, trim)
    if lod < 2:
        for k in range(8):
            a = math.tau * k / 8.0 + math.pi / 8.0
            m.block(x + r * 0.92 * math.cos(a), y + r * 0.92 * math.sin(a),
                    z0 + h * 0.90, r * 0.42, r * 0.42, h * 0.26, trim)
    m.block(x, y, z0 + h * 0.62, r * 1.55, r * 1.55, 0.30, stone,
            top=(r * 1.35, r * 1.35))


def add_marble_lion(m, x, y, z, side, marble, diabase, lod):
    """Sculpted white Carrara marble lion resting on a dark diabase pedestal."""
    # Dark diabase pedestal with a moulded plinth and cap (flanking the stairs)
    m.block(x, y, z - 2.1, 2.6, 3.8, 3.0, diabase)
    m.block(x, y, z - 0.2, 2.75, 3.95, 0.22, diabase)
    m.block(x, y, z + 0.9, 2.6, 3.8, 0.25, marble)
    # Reclining white marble lion: haunches, body, chest, mane, head, paws
    zl = z + 1.15
    m.block(x, y + 0.55, zl, 1.20, 1.45, 0.82, marble, top=(1.02, 1.18))
    m.block(x, y - 0.35, zl - 0.02, 1.10, 1.15, 0.90, marble, top=(0.94, 0.92))
    m.block(x, y - 0.92, zl + 0.55, 1.06, 1.00, 0.88, marble, top=(0.80, 0.78))
    if lod < 2:
        # head, muzzle, forepaws and tail
        m.block(x, y - 1.28, zl + 1.16, 0.80, 0.62, 0.62, marble, top=(0.62, 0.50))
        m.block(x, y - 1.55, zl + 1.14, 0.52, 0.30, 0.38, marble)
        for sx in (-1, 1):
            m.block(x + sx * 0.40, y - 1.28, zl + 0.14, 0.30, 1.05, 0.22, marble)
        m.block(x, y + 1.10, zl + 0.30, 0.26, 0.72, 0.72, marble)
        if lod == 0:
            # mane ridge and a raised tail
            m.block(x, y - 1.02, zl + 1.02, 0.96, 0.24, 0.72, marble)
            m.beam((x + side * 0.44, y + 0.92, zl + 0.30),
                   (x + side * 0.44, y + 0.20, zl + 0.86), 0.20, marble, sides=5)


def build_main_building(m, lod, diabase, trim, stucco, roof, iron, glass, dark):
    """Central Main Building (way/270068138, 35.4 x 29.4 m, height 14 m)."""
    # Main body seated on grade z=0 (48.85 m MSL), footings down to -SKIRT
    m.block(0.0, 0.0, -SKIRT, 35.3, 23.6, 11.4 + SKIRT, diabase)
    # Belt string course & main cornice
    m.block(0.0, 0.0, 5.6, 35.8, 24.1, 0.45, trim)
    m.block(0.0, 0.0, 11.1, 36.0, 24.3, 0.55, trim)
    add_crenellations(m, -17.65, 17.65, -11.8, 11.8, 11.65, 1.35, trim, lod, pitch=2.5)
    # Separate pitched slate roofs over west, centre, and east main ranges
    add_hip_roof(m, -17.4, -5.8, -11.5, 11.5, 11.6, 14.3, roof, hip_y=2.2)
    add_hip_roof(m, 5.8, 17.4, -11.5, 11.5, 11.6, 14.3, roof, hip_y=2.2)
    add_hip_roof(m, -6.2, 6.2, -10.5, 11.5, 11.6, 14.8, roof, hip_x=2.0)

    # --- SOUTH FRONT (-Y): ICONIC MOORISH ALHAMBRA IWAN PORTAL + VERANDAHS ---
    # Projecting central Alhambra portal block: x = -6.0..+6.0, y = -14.7..-11.6, height 14.4 m!
    # Built as left/right flanking piers + upper spandrel + deep recessed iwan back wall
    # so the giant horseshoe arch is a REAL shadowed 3D recess (ref_00.jpg)!
    for sx in (-1, 1):
        m.block(sx * 4.9, -13.15, -SKIRT, 2.3, 3.1, 14.4 + SKIRT, diabase)
    # Recessed iwan back wall with lighter carved Moorish muqarnas stucco infill
    m.block(0.0, -12.35, -SKIRT, 7.6, 1.5, 14.4 + SKIRT, diabase)
    m.block(0.0, -13.15, 0.2, 7.4, 0.25, 10.6, stucco)
    # Upper portal attic wall above the horseshoe arch (z = 10.2..14.4)
    m.block(0.0, -13.15, 10.2, 12.1, 3.1, 4.2, diabase)
    # Carved Moorish framing pilaster borders around the front face (y = -14.7)
    for sx in (-1, 1):
        m.block(sx * 5.65, -14.62, 0.0, 0.85, 0.45, 14.4, trim)
    m.block(0.0, -14.62, 10.2, 12.1, 0.45, 0.55, trim)
    m.block(0.0, -14.62, 13.9, 12.1, 0.55, 0.55, trim)
    # Giant pointed Moorish horseshoe arch spandrel & bold archivolt framing the deep alcove!
    f_s = face(0.0, -14.75, 0.0, 0, -1)
    n_a = (18, 12, 6)[lod]
    r_arch = 3.75
    arch_pts = []
    for i in range(n_a + 1):
        ang = math.radians(-18.0 + 216.0 * (i / n_a))
        px = r_arch * math.cos(ang)
        pz = 5.4 + r_arch * 1.12 * math.sin(ang)
        # Subtle Islamic ogee point at the crown
        t_mid = 1.0 - abs(i / n_a - 0.5) * 2.0
        pz += 0.65 * (t_mid ** 3)
        arch_pts.append((px, pz))
    # Build solid carved stone spandrels filling corners between horseshoe arch and z=10.4
    for (ax, az), (bx, bz) in zip(arch_pts, arch_pts[1:]):
        if az > 4.2 or bz > 4.2:
            # Extrude spandrel strip from arch rim up to z=10.4
            lo = [(ax, -14.75, az), (bx, -14.75, bz), (bx, -13.3, bz), (ax, -13.3, az)]
            hi = [(ax, -14.75, 10.4), (bx, -14.75, 10.4), (bx, -13.3, 10.4), (ax, -13.3, 10.4)]
            m.prism(lo, hi, diabase)
        # Bold carved Moorish archivolt moulding rim around the horseshoe arch
        m.beam(f_s(ax, az, 0.14), f_s(bx, bz, 0.14), 0.34, trim)
    # Scalloped multifoil inner archivolt and the muqarnas hood of the Alhambra
    # lobby: two carved stucco orders over a lobed soffit, then corbel rows.
    if lod < 2:
        f_n = face(0.0, -13.24, 0.0, 0, -1)
        n_l = 36 if lod == 0 else 20
        inner = _horseshoe_arch(r_arch, 5.4, n_l, rscale=0.84, amp=0.06, lobes=11)
        for a, b in zip(inner, inner[1:]):
            m.beam(f_n(a[0], a[1], 0.03), f_n(b[0], b[1], 0.03), 0.18, stucco,
                   depth=0.14, sides=4)
        if lod == 0:
            # three corbelled muqarnas rows stepping up inside the niche
            for rz, rw, nrow in ((0.0, 0.62, 5), (0.95, 0.52, 4), (1.85, 0.42, 3)):
                for k in range(nrow):
                    px = (k - (nrow - 1) / 2.0) * (rw + 0.30)
                    yy = f_n(px, 6.2 + rz, 0.24)[1]
                    m.block(px, yy, 6.2 + rz, rw, 0.52, 0.42, trim,
                            top=(rw * 0.76, 0.32))
        # carved inscription band above the arch on the front face
        m.block(0.0, -14.60, 10.78, 7.0, 0.32, 0.48, stucco)
        for i in range(9):
            m.block(-3.0 + i * 0.75, -14.38, 10.90, 0.34, 0.24, 0.24, trim)
    # Deep dark arched doorway & shadowed inner vault inside the alcove (y = -13.28)
    f_in = face(0.0, -13.28, 0.0, 0, -1)
    m.add([f_in(px * 0.92, pz * 0.94, 0.04) for px, pz in [(-r_arch * 0.78, 0.0), (r_arch * 0.78, 0.0)] + arch_pts],
          [tuple(range(len(arch_pts) + 2))], dark)
    # Openwork Alhambra rooftop cresting rail across portal top (z = 14.4..16.1)
    m.block(0.0, -14.45, 14.4, 11.8, 0.55, 0.40, trim)
    m.block(0.0, -14.45, 15.85, 11.8, 0.55, 0.35, trim)
    if lod < 2:
        for i in range(9):
            xx = -5.2 + i * 1.3
            m.beam((xx, -14.45, 14.8), (xx, -14.45, 15.85), 0.18, trim, sides=4)
    # Twin tall slender Moorish minaret-turrets flanking the south portal (to z = 20.6 m!)
    for sx in (-1, 1):
        add_minaret_turret(m, sx * 5.95, -14.45, 0.0, 15.8, 0.56, diabase, trim, lod)
        if lod < 2:
            pinnacle(m, sx * 5.8, -11.9, 14.4, 0.75, 2.8, trim, lod)

    # Two-storey lacy iron verandahs flanking the south portal (x = -17.5..-6.2 and +6.2..+17.5)
    for sx in (-1, 1):
        xm = sx * 11.8
        # Lower & upper verandah decks + thin roofs projecting to y = -14.4
        m.block(xm, -13.1, 4.9, 11.2, 2.8, 0.30, iron)
        m.block(xm, -13.1, 10.6, 11.4, 3.0, 0.35, roof)
        if lod < 2:
            # Lacy railing bands + slender verandah posts
            m.block(xm, -14.35, 5.2, 11.2, 0.18, 1.05, iron)
            for dx in (-4.8, -1.6, 1.6, 4.8):
                m.beam((xm + dx, -14.3, 0.0), (xm + dx, -14.3, 10.6), 0.16, iron, sides=6)
        add_window_row(m, xm, -11.8, 0, -1, 9.6, 1.2, 3.4, 3, glass, trim, lod, pointed=True)
        add_window_row(m, xm, -11.8, 0, -1, 9.6, 6.2, 3.6, 3, glass, trim, lod, pointed=True)

    # --- NORTH FRONT (+Y): ENGLISH TUDOR / SCOTTISH-BARONIAL FACADE ---
    # Projecting central Tudor porch & flanking bay windows matching way/270068138 north ring!
    m.block(-0.7, 13.2, -SKIRT, 5.2, 3.0, 12.8 + SKIRT, diabase)
    # Stepped Tudor gable on central north bay
    m.block(-0.7, 14.2, 12.8, 5.4, 1.1, 2.2, trim, top=(2.4, 1.1))
    # Flanking projecting polygonal bay windows on north front (x = -10.2 and +9.5)
    for bx in (-10.2, 9.5):
        m.block(bx, 12.2, -SKIRT, 5.6, 1.6, 12.2 + SKIRT, diabase)
        m.block(bx, 12.2, 12.2, 5.8, 1.8, 1.4, trim, top=(2.8, 1.8))
    add_window_row(m, -10.2, 13.0, 0, 1, 4.6, 1.4, 3.6, 2, glass, trim, lod)
    add_window_row(m, -10.2, 13.0, 0, 1, 4.6, 6.5, 3.6, 2, glass, trim, lod)
    add_window_row(m, 9.5, 13.0, 0, 1, 4.6, 1.4, 3.6, 2, glass, trim, lod)
    add_window_row(m, 9.5, 13.0, 0, 1, 4.6, 6.5, 3.6, 2, glass, trim, lod)
    # Tudor arched doorway on central north projection
    add_window_row(m, -0.7, 14.7, 0, 1, 3.6, 0.3, 4.2, 1, dark, trim, lod, pointed=True)
    add_window_row(m, -0.7, 14.7, 0, 1, 3.6, 6.5, 3.8, 1, glass, trim, lod)

    # --- SKYLINE DOMINANTS ON MAIN BUILDING ---
    # Iconic bulbous Indian-Moorish onion-dome tower rising behind the west side of Main Building
    add_onion_dome_tower(m, -13.5, 5.5, 0.0, 6.8, 17.5, 6.6, diabase, trim, roof, lod)
    # Clustered Tudor Gothic chimneys breaking the roofline (signature Blore feature!)
    for cx, cy in ((-15.5, -5.0), (-8.0, 7.5), (7.8, 7.5), (14.8, -4.5), (12.0, 8.5)):
        add_tudor_chimney(m, cx, cy, 12.0, 5.2, diabase, trim, lod)
    if lod < 2:
        for px, py in ((-17.5, 11.7), (17.5, 11.7), (-17.5, -11.7), (17.5, -11.7)):
            pinnacle(m, px, py, 12.5, 0.8, 2.8, trim, lod)
        # corbelled Scottish-Baronial bartizans at the four roof corners
        for px, py in ((-16.0, -10.4), (16.0, -10.4), (-16.0, 10.4), (16.0, 10.4)):
            add_bartizan(m, px, py, 12.5, 1.05, 3.1, diabase, trim, lod)


def build_west_wings_and_clock_tower(m, lod, diabase, trim, roof, glass, dark):
    """Winter Garden (way/270064791), Grand Dining Hall (way/270126849), and Clock Tower wing."""
    # 1. Winter Garden conservatory connecting Main Building to Dining Hall:
    # x = -36.5..-17.6, y = +0.6..+11.7, z_base = -0.3 m
    zw = -0.3
    m.block(-27.05, 6.15, zw - SKIRT, 18.9, 11.1, 7.8 + SKIRT, diabase)
    m.block(-27.05, 6.15, zw + 7.6, 19.2, 11.4, 0.45, trim)
    # Glazed conservatory hip roof & tall south glass bays
    add_hip_roof(m, -36.3, -17.8, 0.8, 11.5, zw + 8.0, zw + 10.6, glass, hip_x=2.2)
    add_window_row(m, -27.05, 0.6, 0, -1, 16.5, zw + 1.4, 5.2, 5, glass, trim, lod)
    add_window_row(m, -27.05, 11.7, 0, 1, 16.5, zw + 1.4, 4.8, 5, glass, trim, lod)

    # 2. Grand Dining Hall (way/270126849): x = -57.8..-36.5, y = +0.9..+12.5, z_base = -1.1 m
    # Seen clearly on left side of ref_03.jpg: tall diabase hall, huge mullioned windows,
    # ogee-crenellated parapet and slender corner pinnacles!
    zd = -1.1
    m.block(-47.15, 6.7, zd - SKIRT, 21.3, 11.6, 11.2 + SKIRT, diabase)
    m.block(-47.15, 6.7, zd + 10.9, 21.7, 12.0, 0.50, trim)
    add_crenellations(m, -57.8, -36.5, 0.9, 12.5, zd + 11.4, 1.45, trim, lod, pitch=2.2)
    add_hip_roof(m, -57.5, -36.8, 1.2, 12.2, zd + 11.3, zd + 13.8, roof, hip_x=2.4)
    # Projecting central 3-sided bay on south face of Dining Hall (ref_03.jpg left!)
    m.block(-47.15, 0.1, zd - SKIRT, 7.2, 1.8, 11.6 + SKIRT, diabase)
    add_window_row(m, -47.15, -0.8, 0, -1, 5.8, zd + 2.2, 6.8, 2, glass, trim, lod)
    add_window_row(m, -53.8, 0.9, 0, -1, 5.6, zd + 2.2, 6.8, 2, glass, trim, lod)
    add_window_row(m, -40.5, 0.9, 0, -1, 5.6, zd + 2.2, 6.8, 2, glass, trim, lod)
    add_window_row(m, -47.15, 12.5, 0, 1, 18.0, zd + 2.2, 6.2, 5, glass, trim, lod)
    add_tudor_chimney(m, -56.2, 6.7, zd + 11.5, 4.6, diabase, trim, lod)
    if lod < 2:
        for px in (-57.6, -50.6, -43.7, -36.7):
            pinnacle(m, px, 1.0, zd + 12.5, 0.55, 2.2, trim, lod)

    # 3. North-west Courtyard Wall + Gate Arcade + Clock Tower (way/270120099..270117662)
    # Steps UP the mountain slope from y=+11.6 (dz=+1.2) to y=+44.3 (dz=+5.6)!
    # Connecting range: x = -31.6..-26.3, y = +11.6..+33.2
    zc_lo, zc_hi = 1.2, 4.2
    m.block(-28.95, 22.4, zc_lo - SKIRT, 5.3, 21.6, 8.8 + SKIRT + 2.0, diabase)
    add_crenellations(m, -31.6, -26.3, 11.6, 33.2, zc_hi + 7.2, 1.2, trim, lod, pitch=2.4)
    add_hip_roof(m, -31.4, -26.5, 11.8, 33.0, zc_hi + 7.0, zc_hi + 9.0, roof, hip_y=2.0)
    # Pointed Gothic gateway passage under the courtyard wing (ref_06.jpg centre!)
    add_window_row(m, -26.3, 22.4, 1, 0, 16.0, zc_lo + 4.8, 2.6, 4, glass, trim, lod)
    add_window_row(m, -26.3, 28.0, 1, 0, 4.4, zc_lo + 1.5, 4.4, 1, dark, trim, lod, pointed=True)

    # Clock Tower (way/270117661, x = -31.6..-22.2, y = +33.2..+40.0, dz = +4.7 m)
    zt = 4.7
    m.block(-26.9, 36.6, zt - SKIRT, 9.4, 6.8, 13.5 + SKIRT, diabase)
    m.block(-26.9, 36.6, zt + 12.8, 9.9, 7.3, 0.65, trim)
    add_crenellations(m, -31.6, -22.2, 33.2, 40.0, zt + 13.45, 1.45, trim, lod, pitch=2.0)
    # Taller corner turret on Clock Tower (way/270117662, 4 levels, seen with flagpole in ref_06.jpg!)
    m.block(-25.2, 41.6, zt + 0.6 - SKIRT, 4.8, 5.2, 16.0 + SKIRT, diabase)
    add_crenellations(m, -27.6, -22.8, 39.0, 44.2, zt + 16.6, 1.2, trim, lod, pitch=1.6)
    # Iconic white clock dial on the east courtyard face of the Clock Tower!
    clock_face(m, (-22.12, 36.6, zt + 10.6), (1, 0, 0), 1.05, trim, dark, trim, lod)
    if lod < 2:
        # Flagstaff atop the 4-storey turret
        m.beam((-25.2, 41.6, zt + 17.5), (-25.2, 41.6, zt + 23.0), 0.10, trim, sides=4)


def build_east_library_wing(m, lod, diabase, trim, roof, glass):
    """Wardrobe passage (way/270068140) and Library Wing (way/103623194 + way/270126856)."""
    # Wardrobe connecting wing: x = +17.7..+41.6, y = +7.0..+16.9, dz = +1.7 m
    zw = 1.7
    m.block(29.65, 11.95, zw - SKIRT, 23.9, 9.9, 9.4 + SKIRT, diabase)
    add_crenellations(m, 17.7, 41.6, 7.0, 16.9, zw + 9.4, 1.2, trim, lod, pitch=2.6)
    add_hip_roof(m, 18.0, 41.3, 7.3, 16.6, zw + 9.2, zw + 11.6, roof, hip_x=2.2)
    add_window_row(m, 29.65, 7.0, 0, -1, 20.0, zw + 1.5, 3.2, 5, glass, trim, lod)
    add_window_row(m, 29.65, 7.0, 0, -1, 20.0, zw + 5.6, 3.0, 5, glass, trim, lod)
    add_window_row(m, 29.65, 16.9, 0, 1, 20.0, zw + 5.2, 3.2, 5, glass, trim, lod)

    # Library Wing (way/103623194 + 270126856): x = +41.6..+69.5, y = -17.4..+16.9, dz = -1.7 m
    zl = -1.7
    m.block(55.5, -0.25, zl - SKIRT, 27.9, 34.0, 10.6 + SKIRT, diabase)
    m.block(55.5, -0.25, zl + 10.3, 28.4, 34.5, 0.50, trim)
    add_crenellations(m, 41.6, 69.4, -17.2, 16.7, zl + 10.8, 1.35, trim, lod, pitch=2.8)
    # Two separate pitched wings forming the L/T roof of the Library block
    add_hip_roof(m, 41.9, 69.1, -16.9, 3.0, zl + 10.7, zl + 13.8, roof, hip_x=2.8)
    add_hip_roof(m, 41.9, 66.5, 3.0, 16.4, zl + 10.7, zl + 13.4, roof, hip_x=2.5)
    add_window_row(m, 55.5, -17.25, 0, -1, 23.0, zl + 1.8, 3.4, 6, glass, trim, lod)
    add_window_row(m, 55.5, -17.25, 0, -1, 23.0, zl + 6.0, 3.4, 6, glass, trim, lod)
    add_window_row(m, 69.45, -0.25, 1, 0, 28.0, zl + 6.0, 3.4, 7, glass, trim, lod)
    add_tudor_chimney(m, 55.5, -6.0, zl + 11.2, 4.8, diabase, trim, lod)
    add_tudor_chimney(m, 55.5, 9.5, zl + 11.2, 4.5, diabase, trim, lod)


def build_lion_terrace(m, lod, diabase, trim, marble, terrace_stone, garden_green):
    """Grand south terraced gardens & Lion Staircase stepping down the Black Sea slope!

    Follows the exact GLO-90 slope from y=-14.7 (dz=-2.8 m) down to y=-46.0 (dz=-9.6 m):
    three dark-diabase garden terraces flanking the wide central stone staircase with
    three pairs of gleaming white Carrara marble lions (ref_00.jpg).
    """
    # Upper terrace immediately outside the Moorish south portal (y = -21.5..-14.7, z = -0.3 m)
    m.block(0.0, -18.1, -10.0, 36.0, 6.8, 9.7, terrace_stone)
    # Stone parapet along upper terrace edge (leaving central 11 m opening for Lion Staircase)
    for sx in (-1, 1):
        m.block(sx * 11.8, -21.2, -0.3, 12.4, 0.7, 1.05, trim)

    # Central Grand Lion Staircase descending from y=-21.5 (z=-0.3) to y=-43.5 (z=-8.5)
    n_tiers = (12, 6, 3)[lod]
    y_s0, y_s1 = -21.5, -43.5
    z_s0, z_s1 = -0.3, -8.5
    dy = (y_s1 - y_s0) / n_tiers
    dz = (z_s1 - z_s0) / n_tiers
    for i in range(n_tiers):
        ya = y_s0 + i * dy
        yb = ya + dy
        zt = z_s0 + i * dz
        m.block(0.0, (ya + yb) / 2.0, zt - 6.0, 11.2, abs(dy) + 0.05, 6.0, terrace_stone)
        # Subtle pale granite step nosing edge
        if lod < 2:
            m.block(0.0, yb + 0.12, zt - 0.12, 11.2, 0.25, 0.14, trim)

    # Three stepped dark-diabase terraced garden platforms flanking BOTH sides of the stairs
    for y0, y1, z_t in ((-29.0, -21.5, -3.2), (-36.5, -29.0, -5.9), (-44.5, -36.5, -8.6)):
        ym, yl = (y0 + y1) / 2.0, y1 - y0
        for sx in (-1, 1):
            # Retaining wall + terrace floor
            m.block(sx * 14.8, ym, z_t - 6.5, 16.5, yl, 6.5, diabase)
            m.block(sx * 14.8, y0 + 0.35, z_t, 16.5, 0.70, 0.85, trim)
            # Dark Mediterranean garden parterre lawn/hedge inset on each terrace
            m.block(sx * 15.2, ym + 0.3, z_t + 0.02, 13.5, yl - 1.8, 0.35, garden_green)

    # Stepped balustraded cheeks and newel urns flanking the Grand Staircase
    if lod < 2:
        for sx in (-1, 1):
            for i in range(n_tiers):
                ya = y_s0 + i * dy
                yb = ya + dy
                zt = z_s0 + i * dz
                m.block(sx * 6.45, (ya + yb) / 2.0, zt - 0.1, 0.62, abs(dy) + 0.02,
                        1.02, trim)
            for yy, zz in ((y_s0 + 0.5, z_s0 + 1.0), (y_s1 - 0.5, z_s1 + 1.0)):
                m.block(sx * 6.45, yy, zz - 1.3, 0.92, 0.92, 2.2, trim,
                        top=(0.70, 0.70))
                section(m, sx * 6.45, yy, [(zz + 0.9, 0.16), (zz + 1.25, 0.34),
                                          (zz + 1.85, 0.12)], trim, (8, 6, 4)[lod])
    # Retaining-wall pilasters and copings on the stepped garden terraces
    for y0, y1, z_t in ((-29.0, -21.5, -3.2), (-36.5, -29.0, -5.9), (-44.5, -36.5, -8.6)):
        for sx in (-1, 1):
            if lod < 2:
                for yy in (y0 + 1.2, (y0 + y1) / 2.0, y1 - 1.2):
                    m.block(sx * 23.05, yy, z_t - 5.2, 0.55, 0.75, 5.2, trim)
                m.block(sx * 23.0, (y0 + y1) / 2.0, z_t - 0.55, 0.85, y1 - y0, 0.42, trim)

    # Three pairs of iconic white Carrara marble lions flanking the Grand Staircase!
    # (Upper sitting/roaring pair, middle waking pair, lower sleeping pair — ref_00.jpg)
    for y_lion, z_lion in ((-22.8, -1.4), (-31.5, -4.5), (-40.2, -7.6)):
        for sx in (-1, 1):
            add_marble_lion(m, sx * 6.9, y_lion, z_lion, sx, marble, diabase, lod)


def build(mesh, lod):
    # Palette capped at <= 0.420 linear RGB (wave 43V cap 0.43): olive-grey
    # Crimean diabase ashlar, pale ochre-cream plasterwork, slate/lead roofs.
    diabase = material("Alupka olive-grey diabase", (0.150, 0.168, 0.132), 0.93)
    trim = material("Carved diabase dressings", (0.238, 0.258, 0.212), 0.87)
    stucco = material("Moorish iwan pale ochre plaster", (0.408, 0.392, 0.318), 0.84)
    roof = material("Weathered slate-lead roof", (0.118, 0.138, 0.146), 0.70, 0.18)
    iron = material("Verandah cast iron", (0.402, 0.416, 0.402), 0.56, 0.30)
    marble = material("Carrara marble lions", (0.420, 0.406, 0.372), 0.58)
    terrace_stone = material("Diabase terrace steps", (0.205, 0.222, 0.178), 0.94)
    garden_green = material("Alupka terraced greenery", (0.108, 0.178, 0.088), 0.95)
    glass = material("Palace glazing", (0.06, 0.08, 0.09), 0.34, 0.14, double_sided=True)
    dark = material("Iwan and arch shadow", (0.04, 0.045, 0.04), 0.97, double_sided=True)

    build_main_building(mesh, lod, diabase, trim, stucco, roof, iron, glass, dark)
    build_west_wings_and_clock_tower(mesh, lod, diabase, trim, roof, glass, dark)
    build_east_library_wing(mesh, lod, diabase, trim, roof, glass)
    build_lion_terrace(mesh, lod, diabase, trim, marble, terrace_stone, garden_green)


if __name__ == "__main__":
    export("vorontsov-palace", SIZE, build, grade=(0.0, 0.0))
