"""Capitole de Toulouse, the 1750-60 pink-brick Neoclassical facade.

relation/367073 in the pinned France extract (building=public, name
"Capitole", OSM height=25, wikidata Q2351013).  The 135 m pink-brick-and-stone
facade by Guillaume Cammas dates 1750-60, with eight Caunes-Minervois rose
marble columns for the eight capitouls, an open stone attic balustrade with
pilaster-aligned piers, and sculpted roofline allegorical statues and pediment
crest (PD Capitole de Toulouse 4.jpg); the 1873 Viollet-le-Duc belfry is on the
courtyard side and is not modelled.  The 1944 exterior is the standing facade.

The OSM relation's minimum rectangle is 108.37 x 56.51 m, because the mapped
outer ring covers the central block and not the two end pavilions.  The brief
and the sources give the full facade as 135 m, so the landmark uses a measured
manual box 135.0 x 56.5 m on the same centre and heading (43.604473,
1.444252; 347.907 deg); the model includes the central and end pavilions.  The
hidden yard slab fills the manual ring below grade for the plan check.

Frame: model_placement's manual-box frame (origin = box centre, +X bearing
347.91 deg roughly north along the facade, +Y west-southwest towards Place du
Capitole).  The facade is the +Y side; the rear range is -Y.  Footings 3 m.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (135.0, 56.5)
BASE = -3.0
LENGTH = 135.0
DEPTH = 56.5
FRONT = DEPTH / 2       # 28.25 m, the facade plane
CORNICE = 20.0
BALUSTRADE = 22.1
PAV_HALF = 18.0
END_HALF = 11.0
END_X = LENGTH / 2 - END_HALF


def box(m, x0, y0, x1, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


def panel(m, cx, cy, ux, uy, nx, ny, z, w, h, mat, depth=0.10):
    plan = [(cx + ux * s * w / 2 + nx * e * depth,
             cy + uy * s * w / 2 + ny * e * depth)
            for s, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.add([(x, y, z) for x, y in plan] + [(x, y, z + h) for x, y in plan],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], mat)


def arch_panel(m, cx, cy, ux, uy, nx, ny, z, w, h, mat, depth=0.10, n=5):
    r = w / 2
    spring = max(.1, h - r)
    prof = [(-r, 0), (r, 0), (r, spring)]
    prof += [(r * math.cos(math.pi * i / (2 * n)),
              spring + r * math.sin(math.pi * i / (2 * n)))
             for i in range(1, n + 1)]
    prof += [(-u, v) for u, v in reversed(prof[2:])]
    plan = [(cx + ux * u + nx * depth, cy + uy * u + ny * depth) for u, v in prof]
    m.add([(x, y, z + v) for (x, y), (_, v) in zip(plan, prof)],
          [tuple(range(len(plan)))], mat)


def statue(m, cx, cy, z0, h, w, stone_mat, dress_mat, *, arm_side=0):
    """Classical sculpted roofline statue (draped figure on carved pedestal)."""
    # Plinth
    box(m, cx - w * 0.65, cy - w * 0.55, cx + w * 0.65, cy + w * 0.55,
        z0, z0 + h * 0.20, stone_mat)
    # Lower drapery / torso
    box(m, cx - w * 0.44, cy - w * 0.36, cx + w * 0.44, cy + w * 0.36,
        z0 + h * 0.20, z0 + h * 0.56, dress_mat)
    # Upper torso / shoulders
    box(m, cx - w * 0.50, cy - w * 0.32, cx + w * 0.50, cy + w * 0.32,
        z0 + h * 0.56, z0 + h * 0.80, dress_mat)
    # Head / wreath
    box(m, cx - w * 0.24, cy - w * 0.22, cx + w * 0.24, cy + w * 0.22,
        z0 + h * 0.80, z0 + h * 0.96, dress_mat)
    # Raised allegorical arm / attribute (breaks rectangular silhouette cleanly)
    if arm_side:
        ax = cx + arm_side * w * 0.48
        box(m, ax - w * 0.16, cy - w * 0.16, ax + w * 0.16, cy + w * 0.16,
            z0 + h * 0.64, z0 + h * 1.06, dress_mat)


def urn(m, cx, cy, z0, h, w, stone_mat, dress_mat):
    """Carved stone rooftop urn / trophy finial atop a balustrade pier."""
    box(m, cx - w * 0.52, cy - w * 0.48, cx + w * 0.52, cy + w * 0.48,
        z0, z0 + h * 0.22, stone_mat)
    box(m, cx - w * 0.30, cy - w * 0.28, cx + w * 0.30, cy + w * 0.28,
        z0 + h * 0.22, z0 + h * 0.40, stone_mat)
    box(m, cx - w * 0.48, cy - w * 0.44, cx + w * 0.48, cy + w * 0.44,
        z0 + h * 0.40, z0 + h * 0.78, dress_mat)
    box(m, cx - w * 0.24, cy - w * 0.22, cx + w * 0.24, cy + w * 0.22,
        z0 + h * 0.78, z0 + h * 1.00, dress_mat)


def balustrade_bay(m, x0, x1, y, z0, z1, dress, stone, shadow, lod):
    """Open stone attic balustrade bay between two piers with dark shadow depth."""
    # Base plinth rail & heavy moulded coping rail
    box(m, x0, y - 0.34, x1, y + 0.34, z0, z0 + 0.34, stone)
    box(m, x0, y - 0.38, x1, y + 0.38, z1 - 0.36, z1, dress)
    # Recessed dark shadow slot behind the balusters so the rhythm reads at 120 m
    box(m, x0 + 0.15, y - 0.32, x1 - 0.15, y - 0.14, z0 + 0.34, z1 - 0.36, shadow)
    # Rhythmic stone balusters (LOD0 dense, LOD1 simplified)
    n_bal = max(2, int((x1 - x0) / (0.85 if lod == 0 else 1.55)))
    for i in range(n_bal):
        bx = x0 + (x1 - x0) * (i + 0.5) / n_bal
        box(m, bx - 0.14, y - 0.16, bx + 0.14, y + 0.24, z0 + 0.34, z1 - 0.36, dress)


def build(mesh, lod):
    # Noon-calibrated Toulouse salmon-terracotta brick, Caunes-Minervois rose marble
    # columns, and warm cream stone so balustrade & statues show crisp relief.
    brick = material("Capitole brick", (.22, .092, .058), .92)
    stone = material("Capitole stone", (.46, .42, .34), .90)
    dress = material("Capitole dressings", (.54, .50, .42), .87)
    marble = material("Caunes-Minervois rose marble", (.46, .34, .29), .84)
    roof = material("Capitole roof", (.22, .185, .155), .86)
    void = material("Capitole glazing", (.045, .050, .055), .98, double_sided=True)
    yard = material("Capitole yard", (.28, .26, .22), .97)
    m = mesh

    # Hidden yard slab on the manual ring.
    box(m, -LENGTH / 2, -DEPTH / 2, LENGTH / 2, DEPTH / 2, BASE, -0.10, yard)

    # Main range: ground-floor stone band, two brick storeys, projecting cornice.
    box(m, -LENGTH / 2, -DEPTH / 2, LENGTH / 2, FRONT, BASE, CORNICE, brick)
    box(m, -LENGTH / 2, FRONT - .35, LENGTH / 2, FRONT + .05, 0.0, 5.2, stone)
    box(m, -LENGTH / 2, FRONT - .25, LENGTH / 2, FRONT + .18, 5.2, 5.8, dress)
    box(m, -LENGTH / 2, FRONT - .28, LENGTH / 2, FRONT + .38,
        CORNICE - .85, CORNICE, dress)
    for z in (5.2, 11.8):
        box(m, -LENGTH / 2, FRONT - .22, LENGTH / 2, FRONT + .18, z, z + .55,
            dress)

    # Low hipped roof behind the balustrade: eave at the cornice, a ridge
    # along the long axis, and two hipped ends.
    x0, x1 = -LENGTH / 2 + .6, LENGTH / 2 - .6
    y0, y1 = -DEPTH / 2 + .6, FRONT - .2
    zr = CORNICE + 2.6
    m.add([(x0, y0, CORNICE), (x1, y0, CORNICE), (x1, y1, CORNICE),
           (x0, y1, CORNICE), (x0 + 6.0, 0.0, zr), (x1 - 6.0, 0.0, zr)],
          [(0, 1, 5, 4), (3, 2, 5, 4), (0, 4, 3), (1, 2, 5)], roof)

    # Central pavilion, eight Caunes-Minervois rose-marble columns, entablature & pediment.
    box(m, -PAV_HALF, FRONT, PAV_HALF, FRONT + 4.5, BASE, 23.6, brick)
    box(m, -PAV_HALF - .2, FRONT + 4.3, PAV_HALF + .2, FRONT + 4.8,
        0.0, 5.2, stone)
    # Eight marble columns (paired rhythm like the Capitole facade)
    for i in range(8):
        x = -14.0 + i * 4.0
        box(m, x - .65, FRONT + 4.8, x + .65, FRONT + 6.2, 5.2, 18.0, marble)
        box(m, x - .95, FRONT + 4.6, x + .95, FRONT + 6.4, 5.2, 5.8, dress)
        box(m, x - .95, FRONT + 4.6, x + .95, FRONT + 6.4, 17.4, 18.0, dress)
    # Layered entablature and pediment (triangular prism + projecting raking cornice)
    box(m, -PAV_HALF - .5, FRONT + 3.8, PAV_HALF + .5, FRONT + 6.5,
        18.0, 19.6, stone)
    box(m, -PAV_HALF - .7, FRONT + 4.2, PAV_HALF + .7, FRONT + 6.8,
        19.2, 19.7, dress)
    px0, px1, py0, py1 = -PAV_HALF - .5, PAV_HALF + .5, FRONT + 4.2, FRONT + 6.3
    m.add([(px0, py0, 19.6), (px1, py0, 19.6), (0.0, py0, 25.0),
           (px0, py1, 19.6), (px1, py1, 19.6), (0.0, py1, 25.0)],
          [(0, 1, 2), (5, 4, 3), (0, 2, 5, 3), (2, 1, 4, 5)], stone)
    # Projecting 3D raking cornice framing the pediment tympanum
    m.beam((px0 - 0.3, py1 + 0.2, 19.65), (0.0, py1 + 0.2, 25.15), 0.72, dress, depth=0.95)
    m.beam((px1 + 0.3, py1 + 0.2, 19.65), (0.0, py1 + 0.2, 25.15), 0.72, dress, depth=0.95)

    # Clock & sculpted coat-of-arms tympanum relief in the pediment
    if lod < 2:
        n = (12, 8, 6)[lod]
        cz, r = 21.8, 1.55
        m.add([(0.0 + r * math.cos(math.tau * i / n), py1 + 0.22,
                cz + r * math.sin(math.tau * i / n)) for i in range(n)],
              [tuple(range(n))], void)
        for i in range(n):
            a, b = math.tau * i / n, math.tau * (i + 1) / n
            m.beam((r * math.cos(a), py1 + 0.20, cz + r * math.sin(a)),
                   (r * math.cos(b), py1 + 0.20, cz + r * math.sin(b)),
                   .18, dress)
        # Flanking sculptural swags/reliefs inside the pediment triangle
        for sx in (-1, 1):
            box(m, sx * 2.2 - 1.6, py1, sx * 2.2 + 1.6, py1 + 0.35, 20.1, 22.1, dress)
            box(m, sx * 5.8 - 1.5, py1, sx * 5.8 + 1.5, py1 + 0.32, 20.0, 21.3, dress)

    # --- ROOFLINE STATUES & PEDIMENT CREST (PD Capitole de Toulouse 4.jpg) ---
    # Central sculptural trophy / coat-of-arms crest crowning the pediment apex
    py_st = FRONT + 5.3
    box(m, -4.4, py_st - 0.75, 4.4, py_st + 0.75, 23.6, 25.1, stone)
    box(m, -3.4, py_st - 0.65, 3.4, py_st + 0.65, 25.1, 26.5, dress)
    box(m, -1.8, py_st - 0.55, 1.8, py_st + 0.55, 26.5, 27.9, dress)
    box(m, -0.75, py_st - 0.45, 0.75, py_st + 0.45, 27.9, 28.7, dress)
    if lod < 2:
        # Flanking allegorical seated figures on the pediment slopes
        for sx in (-1, 1):
            box(m, sx * 3.1 - 0.9, py_st - 0.5, sx * 3.1 + 0.9, py_st + 0.5,
                24.2, 26.0, dress)
        # Two grand corner allegorical statues (Justice & Power) on outer pediment piers
        for sx in (-1, 1):
            px_c = sx * 14.2
            box(m, px_c - 1.35, py_st - 0.85, px_c + 1.35, py_st + 0.85,
                20.2, 22.8, stone)
            statue(m, px_c, py_st, 22.8, 3.4, 1.55, stone, dress, arm_side=sx)
            # Outer transition piers & carved trophy urns at edges of central pavilion
            px_o = sx * 18.0
            box(m, px_o - 0.85, FRONT + 3.6, px_o + 0.85, FRONT + 5.0,
                20.0, 22.6, stone)
            urn(m, px_o, FRONT + 4.3, 22.6, 2.0, 1.15, stone, dress)

    # End pavilions with curved segmental pediments, attic balustrades & corner statues
    for sx in (-1, 1):
        cx = sx * (LENGTH / 2 - END_HALF)
        box(m, cx - END_HALF, FRONT, cx + END_HALF, FRONT + 2.5,
            BASE, 23.0, brick)
        box(m, cx - END_HALF - .2, FRONT + 2.3, cx + END_HALF + .2,
            FRONT + 3.0, 0.0, 5.2, stone)
        box(m, cx - END_HALF - .25, FRONT + 2.2, cx + END_HALF + .25,
            FRONT + 2.9, 22.2, 23.0, dress)
        # Curved segmental pediment (centred symmetrically on cx) + central crest
        for i in range(5):
            u0 = -4.0 + 1.6 * i
            u1 = u0 + 1.6
            h = 1.1 + 1.5 * math.sin(math.pi * (i + .5) / 5)
            box(m, cx + u0, FRONT + 1.6, cx + u1, FRONT + 2.6,
                22.9, 22.9 + h, stone)
        if lod < 2:
            # Sculpted crest atop end-pavilion segmental pediment + flanking corner urns
            urn(m, cx, FRONT + 2.1, 25.3, 1.85, 1.25, stone, dress)
            for dx_u in (-END_HALF + 1.3, END_HALF - 1.3):
                box(m, cx + dx_u - 0.75, FRONT + 1.6, cx + dx_u + 0.75, FRONT + 2.6,
                    22.9, 24.4, stone)
                urn(m, cx + dx_u, FRONT + 2.1, 24.4, 1.75, 1.05, stone, dress)
            # Short symmetric balustrade wings flanking the segmental pediment
            balustrade_bay(m, cx - END_HALF + 2.05, cx - 4.0,
                           FRONT + 2.1, 23.0, 24.3, dress, stone, void, lod)
            balustrade_bay(m, cx + 4.0, cx + END_HALF - 2.05,
                           FRONT + 2.1, 23.0, 24.3, dress, stone, void, lod)

    # Windows on the two end pavilions (two bays per storey).
    if lod < 2:
        for sx in (-1, 1):
            cx = sx * (LENGTH / 2 - END_HALF)
            for zs, h, w in ((6.4, 5.4, 2.2), (12.6, 5.0, 2.0)):
                for dx in (-5.0, 5.0):
                    x = cx + dx
                    panel(m, x, FRONT + 2.54, 1, 0, 0, 1, zs, w, h, void)
                    if lod == 0:
                        box(m, x - w / 2 - .45, FRONT + 2.4, x + w / 2 + .45,
                            FRONT + 2.62, zs - .45, zs, dress)
                        box(m, x - w / 2 - .45, FRONT + 2.4, x - w / 2,
                            FRONT + 2.62, zs, zs + h, dress)
                        box(m, x + w / 2, FRONT + 2.4, x + w / 2 + .45,
                            FRONT + 2.62, zs, zs + h, dress)

    # Windows: two storeys, stone surrounds, 18 bays between the pavilions.
    if lod < 2:
        for row, (zs, h, w) in enumerate(((6.4, 5.4, 2.4), (12.6, 5.0, 2.2))):
            for i in range(18):
                x = -LENGTH / 2 + 7.0 + i * 7.0
                if abs(x) < PAV_HALF + 2.0 or abs(x) > LENGTH / 2 - END_HALF:
                    continue
                panel(m, x, FRONT + .04, 1, 0, 0, 1, zs, w, h, void)
                if lod == 0:
                    box(m, x - w / 2 - .5, FRONT - .02, x + w / 2 + .5,
                        FRONT + .14, zs - .5, zs, dress)
                    box(m, x - w / 2 - .5, FRONT - .02, x - w / 2,
                        FRONT + .14, zs, zs + h, dress)
                    box(m, x + w / 2, FRONT - .02, x + w / 2 + .5,
                        FRONT + .14, zs, zs + h, dress)
                    box(m, x - w / 2 - .5, FRONT - .02, x + w / 2 + .5,
                        FRONT + .14, zs + h, zs + h + .5, dress)
        # ground floor: tall arched openings on the stone band
        for i in range(14):
            x = -LENGTH / 2 + 9.0 + i * 9.0
            if abs(x) < PAV_HALF or abs(x) > LENGTH / 2 - END_HALF:
                continue
            arch_panel(m, x, FRONT + .04, 1, 0, 0, 1, 0.5, 3.6, 4.4, void)

    # --- ATTIC BALUSTRADE & ROOFLINE URNS/STATUES ALONG BOTH WINGS ---
    # Pilaster-aligned stone die piers + open rhythmic balusters + coping rail +
    # crowning classical urns/statues (LOD0 and simplified LOD1; continuous parapet at LOD2).
    wing_piers = [-55.0, -49.0, -42.0, -35.0, -28.0, -21.0,
                  21.0, 28.0, 35.0, 42.0, 49.0, 55.0]
    if lod < 2:
        for px in wing_piers:
            box(m, px - 0.62, FRONT - 0.36, px + 0.62, FRONT + 0.38,
                CORNICE, BALUSTRADE + 0.15, stone)
            box(m, px - 0.74, FRONT - 0.42, px + 0.74, FRONT + 0.44,
                BALUSTRADE + 0.05, BALUSTRADE + 0.30, dress)
            # Rooftop stone urns / allegorical statues on the wing piers
            if abs(px) in (21.0, 35.0, 49.0):
                statue(m, px, FRONT + 0.02, BALUSTRADE + 0.30, 2.35, 1.05,
                       stone, dress, arm_side=1 if px > 0 else -1)
            else:
                urn(m, px, FRONT + 0.02, BALUSTRADE + 0.30, 1.65, 0.90,
                    stone, dress)
        # Open balustrade bays connecting adjacent wing piers
        for side_piers in (wing_piers[:6], wing_piers[6:]):
            for a, b in zip(side_piers[:-1], side_piers[1:]):
                balustrade_bay(m, a + 0.62, b - 0.62, FRONT + 0.02,
                               CORNICE, BALUSTRADE, dress, stone, void, lod)
        # Short connecting bays from outer wing pier to central pavilion / end pavilion
        balustrade_bay(m, -20.38, -PAV_HALF, FRONT + 0.02,
                       CORNICE, BALUSTRADE, dress, stone, void, lod)
        balustrade_bay(m, PAV_HALF, 20.38, FRONT + 0.02,
                       CORNICE, BALUSTRADE, dress, stone, void, lod)
    else:
        # LOD2 skyline silhouette: solid continuous attic balustrade band
        box(m, -LENGTH / 2 + END_HALF * 2, FRONT - 0.3, -PAV_HALF, FRONT + 0.35,
            CORNICE, BALUSTRADE, dress)
        box(m, PAV_HALF, FRONT - 0.3, LENGTH / 2 - END_HALF * 2, FRONT + 0.35,
            CORNICE, BALUSTRADE, dress)

    # Rusticated ground-floor banding: alternating stone courses on the 5.2 m base
    if lod == 0:
        for z in (0.75, 1.75, 2.75, 3.75, 4.65):
            box(m, -LENGTH / 2, FRONT - .10, LENGTH / 2, FRONT + .10,
                z, z + .38, dress)

    # Stone pilaster bays between the window axes
    if lod < 2:
        for i in range(19):
            x = -LENGTH / 2 + 7.0 + (i - .5) * 7.0
            if abs(x) < PAV_HALF + 1.0 or abs(x) > LENGTH / 2 - END_HALF - 1.0:
                continue
            box(m, x - .35, FRONT - .02, x + .35, FRONT + .18, 5.8, 19.2,
                dress)

    # Rear range: plain brick with a few windows.
    if lod == 0:
        for i in range(10):
            x = -LENGTH / 2 + 7 + i * 12
            panel(m, x, -DEPTH / 2 - .04, 1, 0, 0, -1, 7.0, 1.8, 4.0, void)

    # Stone quoins at the corners.
    if lod < 2:
        for sx in (-1, 1):
            x = sx * (LENGTH / 2 - .4)
            for z in range(0, 20, 2):
                box(m, x - .5, FRONT - .3, x + .5, FRONT + .1, z, z + 1.0,
                    stone)


if __name__ == "__main__":
    export("capitole", SIZE, build)
