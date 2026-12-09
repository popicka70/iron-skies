"""Doge's Palace (Palazzo Ducale), Venice — mid-1944 state (spec 0010, italy-north-1944).

Venetian Gothic masterpiece (south Molo wing 1340-1410, west Piazzetta wing
1424-42, east Rio di Palazzo Renaissance wing 1483-1550) framing an open
central courtyard next to St Mark's Basilica and the Bacino di San Marco.
Features the famous inverted visual massing: two delicate pale Istrian marble
pointed-arch open loggias below (z = 0..12.2 m) carrying a massive warm
ochre-rose & cream Verona-marble diamond-diapered upper story (z = 12.2..24.2 m)
pierced by giant Gothic windows, central Istrian balconies, lacy white Gothic
roofline cresting, and low-pitched grey lead hipped roofs (z = 24.5..30.0 m).

Round 35 (Wave 35A, model-only, no bundle rebuild): the intact mid-1944
landmark is deepened. The two waterfront facades gain real open porticoes —
18 (Molo) and 17 (Piazzetta) stout circular Istrian columns with plinths and
carved capitals carrying moulded pointed arches over a shadowed gallery — and
a delicate upper loggia of paired slender colonnettes, pointed trefoil arches,
quatrefoil oculi and a continuous Istrian balustrade. The Verona marble upper
wall is a rose-and-cream diamond-diapered field pierced by seven towering
traceried Gothic lancets and the central Porta della Carta loggia balcony with
peaked aedicule pinnacles; the roofline carries crested Istrian pinnacle
merlons, the lead hipped roofs get seam ribs and the east Rio di Palazzo
Renaissance wing gains framed arched windows, string courses and a canal
cornice over a solid Lagoon-stone foundation skirt. The Bridge of Sighs is
not modelled: it lies outside the mapped way/138803915 envelope.

Mid-1944 state:
- Standing intact (Venice escaped strategic area bombing).

OSM anchor: way/138803915 in nord-est-261203.osm.pbf (5,860.0 m2, oriented
envelope 147.819 x 78.761 m, heading 335.3548 deg):
  -X = South Molo waterfront wing facing Bacino di San Marco (x = -73.9..-45.0)
  +Y = West Piazzetta wing facing Piazzetta San Marco (y = +19.5..+39.4)
  -Y = East Rio di Palazzo wing facing Bridge of Sighs / canal (y = -39.4..-13.7)
  +X = North inner wing & Porta della Carta adjoining St Mark's Basilica.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_doges_palace.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (147.819, 78.761)
BASE = -18.0  # Deep footings for Molo lagoon edge (1.1 m) to north wing (16.3 m GLO-30)


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _hip_roof(m, x0, x1, y0, y1, z0, z1, mat, *, hip_x=None, hip_y=None):
    dx, dy = x1 - x0, y1 - y0
    hx = min(dx * 0.45, dy * 0.48) if hip_x is None else hip_x
    hy = min(dy * 0.45, dx * 0.48) if hip_y is None else hip_y
    lo = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]
    if dx >= dy:
        ra = (x0 + hx, 0.5 * (y0 + y1), z1)
        rb = (x1 - hx, 0.5 * (y0 + y1), z1)
        m.add([*lo, ra, rb], [(0, 1, 5, 4), (1, 2, 5), (2, 3, 4, 5), (3, 0, 4)], mat)
    else:
        ra = (0.5 * (x0 + x1), y0 + hy, z1)
        rb = (0.5 * (x0 + x1), y1 - hy, z1)
        m.add([*lo, ra, rb], [(0, 1, 4), (1, 2, 5, 4), (2, 3, 5), (3, 0, 4, 5)], mat)


def _arch_profile(span, spring, apex, n):
    """Points of a pointed (two-centre) arch from left to right."""
    a = span * 0.5
    h = apex - spring
    r = (a * a + h * h) / (2.0 * a)
    c = r - a  # left-arc centre offset from the span centre
    theta = math.acos(max(-1.0, min(1.0, (a - r) / r)))
    pts = []
    for i in range(n + 1):
        ang = math.pi - (math.pi - theta) * (i / n)
        pts.append((c + r * math.cos(ang), spring + r * math.sin(ang)))
    right = [(-s, z) for s, z in reversed(pts[:-1])]
    return pts + right


def _ring_band(m, p0, u, n, pts, off, thick, mat, *, depth=0.30):
    """Extrude a 2-D (s,z) polyline as a band along the facade normal."""
    for (s0, z0), (s1, z1) in zip(pts, pts[1:]):
        a = (p0[0] + u[0] * s0 + n[0] * off, p0[1] + u[1] * s0 + n[1] * off, z0)
        b = (p0[0] + u[0] * s1 + n[0] * off, p0[1] + u[1] * s1 + n[1] * off, z1)
        m.beam(a, b, thick, mat, depth=depth, sides=4)


def _panel(m, p0, u, n, pts, off, mat):
    """Filled polygon in the facade plane (double-sided dark material)."""
    verts = [(p0[0] + u[0] * s + n[0] * off,
              p0[1] + u[1] * s + n[1] * off, z) for s, z in pts]
    m.add(verts, [tuple(range(len(verts)))], mat)


def _bar(m, p0, u, n, s0, s1, z0, z1, off, thick, mat):
    """Box strip along the facade (balustrade rail, string course, plinth)."""
    a = (p0[0] + u[0] * s0 + n[0] * off, p0[1] + u[1] * s0 + n[1] * off)
    b = (p0[0] + u[0] * s1 + n[0] * off, p0[1] + u[1] * s1 + n[1] * off)
    o0 = (a[0] + n[0] * thick, a[1] + n[1] * thick)
    o1 = (b[0] + n[0] * thick, b[1] + n[1] * thick)
    m.add([(a[0], a[1], z0), (b[0], b[1], z0), (o1[0], o1[1], z0), (o0[0], o0[1], z0),
           (a[0], a[1], z1), (b[0], b[1], z1), (o1[0], o1[1], z1), (o0[0], o0[1], z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7)], mat)


def _shaft(m, cx, cy, z0, z1, r, mat, n=8, phase=math.pi / 8):
    lo = [(cx + r * math.cos(phase + math.tau * i / n),
           cy + r * math.sin(phase + math.tau * i / n), z0) for i in range(n)]
    hi = [(cx + r * math.cos(phase + math.tau * i / n),
           cy + r * math.sin(phase + math.tau * i / n), z1) for i in range(n)]
    m.prism(lo, hi, mat)


def _column(m, cx, cy, z0, z1, r, stone, trim, lod, *, full=True):
    """Istrian portico column: plinth, shaft, moulded capital."""
    if full:
        m.block(cx, cy, z0, 2.30 * r, 2.30 * r, 0.34, trim)
        _shaft(m, cx, cy, z0 + 0.34, z1 - 0.42, r, stone,
               (4, 8, 12)[lod])
        m.block(cx, cy, z1 - 0.46, 2.55 * r, 2.55 * r, 0.30, trim)
        m.block(cx, cy, z1 - 0.16, 2.20 * r, 2.20 * r, 0.16, trim)
    else:
        _shaft(m, cx, cy, z0, z1, r, stone, 6 if lod else 8)


def _oculus(m, p0, u, n, s, z, r, stone, dark):
    """Stone ring with a dark centre (quatrefoil stand-in at review range)."""
    off = 0.10
    segs = 6
    for i in range(segs):
        a0 = math.tau * i / segs
        a1 = math.tau * (i + 1) / segs
        o0 = (p0[0] + u[0] * (s + r * math.cos(a0)) + n[0] * off,
              p0[1] + u[1] * (s + r * math.cos(a0)) + n[1] * off)
        o1 = (p0[0] + u[0] * (s + r * math.cos(a1)) + n[0] * off,
              p0[1] + u[1] * (s + r * math.cos(a1)) + n[1] * off)
        i0 = (p0[0] + u[0] * (s + (r - 0.16) * math.cos(a0)) + n[0] * off,
              p0[1] + u[1] * (s + (r - 0.16) * math.cos(a0)) + n[1] * off)
        i1 = (p0[0] + u[0] * (s + (r - 0.16) * math.cos(a1)) + n[0] * off,
              p0[1] + u[1] * (s + (r - 0.16) * math.cos(a1)) + n[1] * off)
        z0 = z + r * math.sin(a0)
        z1 = z + r * math.sin(a1)
        zi0 = z + (r - 0.16) * math.sin(a0)
        zi1 = z + (r - 0.16) * math.sin(a1)
        front = [(o0[0], o0[1], z0), (o1[0], o1[1], z1),
                 (i1[0], i1[1], zi1), (i0[0], i0[1], zi0)]
        back = [(p[0] + n[0] * 0.16, p[1] + n[1] * 0.16, p[2]) for p in front]
        m.add(front + back, [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4),
                             (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], stone)
    dark_pts = [(s + (r - 0.17) * math.cos(math.tau * i / segs),
                 z + (r - 0.17) * math.sin(math.tau * i / segs))
                for i in range(segs)]
    _panel(m, p0, u, n, dark_pts, off, dark)


def _gothic_facade_strip(m, p0, p1, nx, ny, lod, istrian, verona, cream, dark,
                         roof_crest, *, bays, upper_pair=True):
    """Venetian Gothic waterfront facade: open pointed-arch portico, upper
    colonnette loggia with quatrefoil oculi, diapered Verona marble wall,
    traceried lancets and a central Porta della Carta balcony/aedicule."""
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    u = (dx / L, dy / L)
    n = (nx, ny)

    # 1. Shadowed gallery wall behind the portico (recessed 2.6 m)
    _panel(m, p0, u, n, [(0.0, 0.0), (L, 0.0), (L, 12.0), (0.0, 12.0)],
           -2.55, dark)

    # 2. Portico floor slab / first-floor balcony (z 5.4..6.7)
    _bar(m, p0, u, n, 0.0, L, 5.40, 6.70, -1.70, 1.85, istrian)
    _bar(m, p0, u, n, -0.2, L + 0.2, 6.55, 6.75, -1.85, 2.05, istrian)

    # 3. Stout ground-storey columns and moulded pointed arches
    for i in range(bays):
        s = L * (i + 0.5) / bays
        cx = p0[0] + u[0] * s + n[0] * (-0.70)
        cy = p0[1] + u[1] * s + n[1] * (-0.70)
        _column(m, cx, cy, 0.0, 5.40, 0.46, istrian, istrian, 0, full=True)
        if lod < 2 and i < bays - 1:
            s0 = L * (i + 0.5) / bays
            s1 = L * (i + 1.5) / bays
            pts = _arch_profile(s1 - s0, 3.30, 5.22, 5 if lod == 0 else 3)
            pts = [(s0 + p, q) for p, q in pts]
            _ring_band(m, p0, u, n, pts, -0.45, 0.30, istrian, depth=0.46)
            cs = 0.5 * (s0 + s1)
            arch = [(cs + p, q) for p, q in
                    _arch_profile(s1 - s0 - 1.2, 3.10, 5.02, 4 if lod == 0 else 2)]
            _panel(m, p0, u, n,
                   [(cs - (s1 - s0 - 1.2) * 0.5, 0.0),
                    (cs + (s1 - s0 - 1.2) * 0.5, 0.0)] + list(reversed(arch)),
                   -1.20, dark)

    # 4. Continuous Istrian balustrade over the portico (z 6.7..7.6)
    _bar(m, p0, u, n, 0.0, L, 6.75, 6.95, -0.40, 0.55, istrian)
    if lod < 2:
        n_bal = max(10, int(L / (0.78 if lod == 0 else 1.4)))
        for i in range(n_bal):
            s = L * (i + 0.5) / n_bal
            b = (p0[0] + u[0] * s + n[0] * (-0.30),
                 p0[1] + u[1] * s + n[1] * (-0.30))
            m.add([(b[0] - u[0] * 0.075, b[1] - u[1] * 0.075, 6.95),
                   (b[0] + u[0] * 0.075, b[1] + u[1] * 0.075, 6.95),
                   (b[0] + u[0] * 0.075 + n[0] * 0.28, b[1] + u[1] * 0.075 + n[1] * 0.28, 6.95),
                   (b[0] - u[0] * 0.075 + n[0] * 0.28, b[1] - u[1] * 0.075 + n[1] * 0.28, 6.95),
                   (b[0] - u[0] * 0.09, b[1] - u[1] * 0.09, 7.42),
                   (b[0] + u[0] * 0.09, b[1] + u[1] * 0.09, 7.42),
                   (b[0] + u[0] * 0.09 + n[0] * 0.24, b[1] + u[1] * 0.09 + n[1] * 0.24, 7.42),
                   (b[0] - u[0] * 0.09 + n[0] * 0.24, b[1] - u[1] * 0.09 + n[1] * 0.24, 7.42)],
                  [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7)], istrian)
    _bar(m, p0, u, n, 0.0, L, 7.40, 7.62, -0.40, 0.55, istrian)

    # 5. Upper loggia: paired colonnettes, pointed trefoil arches, oculi
    for i in range(bays):
        s = L * (i + 0.5) / bays
        for side in (-1.0, 1.0):
            ss = s + side * (0.34 if upper_pair else 0.0)
            cx = p0[0] + u[0] * ss + n[0] * (-0.55)
            cy = p0[1] + u[1] * ss + n[1] * (-0.55)
            _shaft(m, cx, cy, 7.62, 10.30, 0.15, istrian,
                   6 if lod == 0 else 5)
            if lod == 0:
                m.block(cx, cy, 10.16, 0.34, 0.34, 0.18, istrian)
                m.block(cx, cy, 7.58, 0.36, 0.36, 0.14, istrian)
        if lod < 2 and i < bays - 1:
            s0 = L * (i + 0.5) / bays
            s1 = L * (i + 1.5) / bays
            pts = _arch_profile(s1 - s0 - 0.55, 10.02, 10.92, 5 if lod == 0 else 3)
            pts = [(s0 + 0.275 + p, q) for p, q in pts]
            _ring_band(m, p0, u, n, pts, -0.50, 0.16, istrian, depth=0.24)
            cs = 0.5 * (s0 + s1)
            arch = [(cs + p, q) for p, q in
                    _arch_profile(s1 - s0 - 0.90, 8.6, 10.80, 3)]
            _panel(m, p0, u, n,
                   [(cs - (s1 - s0 - 0.90) * 0.5, 8.0),
                    (cs + (s1 - s0 - 0.90) * 0.5, 8.0)] + list(reversed(arch)),
                   -1.05, dark)
        if lod == 0:
            _oculus(m, p0, u, n, s, 11.43, 0.50, istrian, dark)
    _bar(m, p0, u, n, 0.0, L, 11.90, 12.20, -1.55, 1.70, istrian)
    _bar(m, p0, u, n, 0.0, L, 12.10, 12.70, -0.55, 0.70, istrian)

    # 6. Verona marble diamond-diapered upper wall (z 12.7..23.9)
    if lod < 2:
        rows = 7 if lod == 0 else 2
        cols = max(10, int(L / (1.6 if lod == 0 else 3.8)))
        for r in range(rows):
            z = 13.4 + r * (10.0 / rows)
            for c in range(cols):
                s = L * (c + 0.5 + (0.5 if r % 2 else 0.0)) / cols
                if s < 1.0 or s > L - 1.0:
                    continue
                hw, hh = 0.52, 0.60
                mat = verona if (r + c) % 2 else cream
                m.add([(p0[0] + u[0] * (s - hw) + n[0] * 0.03,
                        p0[1] + u[1] * (s - hw) + n[1] * 0.03, z),
                       (p0[0] + u[0] * s + n[0] * 0.03,
                        p0[1] + u[1] * s + n[1] * 0.03, z + hh),
                       (p0[0] + u[0] * (s + hw) + n[0] * 0.03,
                        p0[1] + u[1] * (s + hw) + n[1] * 0.03, z),
                       (p0[0] + u[0] * s + n[0] * 0.03,
                        p0[1] + u[1] * s + n[1] * 0.03, z - hh)],
                      [(0, 1, 2, 3)], mat)

    # 7. Giant traceried Gothic lancets and the central balcony/aedicule
    n_win = 7 if L > 77 else 6
    for i in range(n_win):
        sm = L * ((i + 0.5) / n_win)
        is_mid = (i == n_win // 2)
        if is_mid:
            # Porta della Carta loggia balcony: deep arch, balustrade, aedicule
            _bar(m, p0, u, n, sm - 4.1, sm + 4.1, 12.6, 13.45, -0.35, 1.05, istrian)
            _bar(m, p0, u, n, sm - 4.1, sm + 4.1, 13.35, 13.75, -0.35, 1.20, istrian)
            for k in range(15 if lod == 0 else 8):
                ss = sm - 3.7 + 7.4 * k / (14 if lod == 0 else 7)
                b = (p0[0] + u[0] * ss + n[0] * (-0.15),
                     p0[1] + u[1] * ss + n[1] * (-0.15))
                m.add([(b[0] - u[0] * 0.09, b[1] - u[1] * 0.09, 13.75),
                       (b[0] + u[0] * 0.09, b[1] + u[1] * 0.09, 13.75),
                       (b[0] + u[0] * 0.09 + n[0] * 0.28, b[1] + u[1] * 0.09 + n[1] * 0.28, 13.75),
                       (b[0] - u[0] * 0.09 + n[0] * 0.28, b[1] - u[1] * 0.09 + n[1] * 0.28, 13.75),
                       (b[0] - u[0] * 0.10, b[1] - u[1] * 0.10, 14.35),
                       (b[0] + u[0] * 0.10, b[1] + u[1] * 0.10, 14.35),
                       (b[0] + u[0] * 0.08 + n[0] * 0.22, b[1] + u[1] * 0.08 + n[1] * 0.22, 14.35),
                       (b[0] - u[0] * 0.08 + n[0] * 0.22, b[1] - u[1] * 0.08 + n[1] * 0.22, 14.35)],
                      [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7)], istrian)
            pts = [(sm - 2.15, 14.35)]
            pts += [(sm + p, q) for p, q in _arch_profile(4.30, 19.4, 21.9, 5)]
            pts += [(sm + 2.15, 14.35), (sm - 2.15, 14.35)]
            _ring_band(m, p0, u, n, pts, 0.12, 0.34, istrian, depth=0.44)
            arch = [(sm + p, q) for p, q in _arch_profile(3.50, 19.3, 21.5, 4)]
            _panel(m, p0, u, n,
                   [(sm - 1.75, 14.5), (sm + 1.75, 14.5)] + list(reversed(arch)),
                   0.07, dark)
            # peaked Gothic aedicule with flanking pinnacles
            for side in (-1.0, 1.0):
                px = p0[0] + u[0] * (sm + side * 4.0) + n[0] * 0.20
                py = p0[1] + u[1] * (sm + side * 4.0) + n[1] * 0.20
                m.beam((px, py, 24.2), (px, py, 26.9), 0.72, istrian, sides=4,
                       end_width=0.14)
                m.block(px, py, 26.85, 0.26, 0.26, 0.35, istrian)
            m.beam((p0[0] + u[0] * sm + n[0] * 0.20,
                    p0[1] + u[1] * sm + n[1] * 0.20, 24.2),
                   (p0[0] + u[0] * sm + n[0] * 0.20,
                    p0[1] + u[1] * sm + n[1] * 0.20, 27.7),
                   0.95, istrian, sides=4, end_width=0.12)
            m.block(p0[0] + u[0] * sm + n[0] * 0.20,
                    p0[1] + u[1] * sm + n[1] * 0.20, 27.65, 0.30, 0.30, 0.30, istrian)
        else:
            # pointed traceried lancet: stone frame, mullion, oculus head
            pts = [(sm - 1.95, 14.25)]
            pts += [(sm + p, q) for p, q in _arch_profile(3.90, 19.8, 22.4, 4)]
            pts += [(sm + 1.95, 14.25), (sm - 1.95, 14.25)]
            _ring_band(m, p0, u, n, pts, 0.10, 0.18, istrian, depth=0.26)
            arch = [(sm + p, q) for p, q in _arch_profile(3.40, 19.6, 22.0, 3)]
            _panel(m, p0, u, n,
                   [(sm - 1.70, 14.4), (sm + 1.70, 14.4)] + list(reversed(arch)),
                   0.07, dark)
            # central mullion and transom
            m.beam((p0[0] + u[0] * sm + n[0] * 0.06,
                    p0[1] + u[1] * sm + n[1] * 0.06, 14.4),
                   (p0[0] + u[0] * sm + n[0] * 0.06,
                    p0[1] + u[1] * sm + n[1] * 0.06, 20.8),
                   0.20, istrian, sides=4)
            m.beam((p0[0] + u[0] * (sm - 1.65) + n[0] * 0.06,
                    p0[1] + u[1] * (sm - 1.65) + n[1] * 0.06, 18.3),
                   (p0[0] + u[0] * (sm + 1.65) + n[0] * 0.06,
                    p0[1] + u[1] * (sm + 1.65) + n[1] * 0.06, 18.3),
                   0.18, istrian, sides=4)
            if lod == 0:
                _oculus(m, p0, u, n, sm, 21.0, 0.38, istrian, dark)

    # 8. Istrian cornice and crested pinnacle merlons along the roofline
    _bar(m, p0, u, n, -0.4, L + 0.4, 23.75, 24.55, -0.55, 1.05, istrian)
    if lod < 2:
        n_cr = max(8, int(L / (2.55 if lod == 0 else 5.1)))
        for i in range(n_cr):
            s = L * ((i + 0.5) / n_cr)
            px = p0[0] + u[0] * s + n[0] * (-0.10)
            py = p0[1] + u[1] * s + n[1] * (-0.10)
            h = 1.55 if lod == 0 else 1.2
            m.beam((px, py, 24.45), (px, py, 24.45 + h), 0.62, roof_crest,
                   sides=4, end_width=0.10)
            if lod == 0:
                m.block(px, py, 24.45 + h, 0.16, 0.16, 0.22, roof_crest)


def _return_facade(m, p0, p1, nx, ny, lod, istrian, verona, dark, *, bays):
    """Compact Gothic return around the south Molo corner (same order, fewer
    parts than the two long waterfront strips)."""
    x0, y0 = p0
    x1, y1 = p1
    L = math.hypot(x1 - x0, y1 - y0)
    u = ((x1 - x0) / L, (y1 - y0) / L)
    n = (nx, ny)
    _panel(m, p0, u, n, [(0.0, 0.0), (L, 0.0), (L, 12.0), (0.0, 12.0)],
           -2.55, dark)
    _bar(m, p0, u, n, 0.0, L, 5.40, 6.70, -1.70, 1.85, istrian)
    _bar(m, p0, u, n, -0.2, L + 0.2, 6.55, 6.75, -1.85, 2.05, istrian)
    for i in range(bays):
        s = L * (i + 0.5) / bays
        cx = p0[0] + u[0] * s + n[0] * (-0.70)
        cy = p0[1] + u[1] * s + n[1] * (-0.70)
        _column(m, cx, cy, 0.0, 5.40, 0.46, istrian, istrian, 0, full=True)
        if lod < 2 and i < bays - 1:
            s0 = L * (i + 0.5) / bays
            s1 = L * (i + 1.5) / bays
            pts = [(s0 + p, q) for p, q in
                   _arch_profile(s1 - s0, 3.30, 5.22, 4 if lod == 0 else 2)]
            _ring_band(m, p0, u, n, pts, -0.45, 0.30, istrian, depth=0.46)
    _bar(m, p0, u, n, 0.0, L, 6.75, 7.60, -0.40, 0.55, istrian)
    if lod < 2:
        for i in range(bays):
            s = L * (i + 0.5) / bays
            for side in (-1.0, 1.0):
                cx = p0[0] + u[0] * (s + side * 0.34) + n[0] * (-0.55)
                cy = p0[1] + u[1] * (s + side * 0.34) + n[1] * (-0.55)
                _shaft(m, cx, cy, 7.62, 10.25, 0.15, istrian, 6)
    _bar(m, p0, u, n, 0.0, L, 12.10, 12.70, -0.55, 0.70, istrian)
    _bar(m, p0, u, n, 0.0, L, 23.75, 24.55, -0.55, 1.05, istrian)
    if lod < 2:
        for i in range(3):
            sm = L * ((i + 0.5) / 3)
            pts = [(sm - 1.55, 14.4)]
            pts += [(sm + p, q) for p, q in _arch_profile(3.10, 19.6, 21.8, 3)]
            pts += [(sm + 1.55, 14.4), (sm - 1.55, 14.4)]
            _ring_band(m, p0, u, n, pts, 0.10, 0.18, istrian, depth=0.26)
            arch = [(sm + p, q) for p, q in _arch_profile(2.75, 19.4, 21.4, 3)]
            _panel(m, p0, u, n,
                   [(sm - 1.35, 14.5), (sm + 1.35, 14.5)] + list(reversed(arch)),
                   0.07, dark)
        for i in range(7):
            s = L * ((i + 0.5) / 7)
            px = p0[0] + u[0] * s + n[0] * (-0.10)
            py = p0[1] + u[1] * s + n[1] * (-0.10)
            m.beam((px, py, 24.45), (px, py, 25.9), 0.55, istrian, sides=4,
                   end_width=0.10)


def _lead_roof_ribs(m, x0, x1, y0, y1, z0, z1, lead, *, ridge_axis="x"):
    """Seam ribs and eaves fascia on a lead hipped roof."""
    if ridge_axis == "x":
        yc = 0.5 * (y0 + y1)
        m.beam((x0 + 1.0, yc, z1 - 0.02), (x1 - 1.0, yc, z1 - 0.02),
               0.16, lead, sides=4, depth=0.16)
        for k in range(1, 6):
            f = k / 6.0
            xa = x0 + (x1 - x0) * f
            m.beam((xa, y0 + 0.4, z0 + 0.02), (xa, y1 - 0.4, z0 + 0.02),
                   0.10, lead, sides=4)
        _bar(m, (x0, y0), (1, 0), (0, 1), 0.0, x1 - x0, z0, z0 + 0.35, -0.15, 0.5, lead)
        _bar(m, (x0, y1), (1, 0), (0, -1), 0.0, x1 - x0, z0, z0 + 0.35, -0.15, 0.5, lead)
    else:
        xc = 0.5 * (x0 + x1)
        m.beam((xc, y0 + 1.0, z1 - 0.02), (xc, y1 - 1.0, z1 - 0.02),
               0.16, lead, sides=4, depth=0.16)
        for k in range(1, 6):
            f = k / 6.0
            ya = y0 + (y1 - y0) * f
            m.beam((x0 + 0.4, ya, z0 + 0.02), (x1 - 0.4, ya, z0 + 0.02),
                   0.10, lead, sides=4)
        _bar(m, (x0, y0), (0, 1), (1, 0), 0.0, y1 - y0, z0, z0 + 0.35, -0.15, 0.5, lead)
        _bar(m, (x1, y0), (0, 1), (-1, 0), 0.0, y1 - y0, z0, z0 + 0.35, -0.15, 0.5, lead)


def build(mesh, lod):
    # Calibrated from the 1890s PD photochrom and the Venetian Gothic palette:
    # warm Verona dusty rose-ochre marble upper facade (never neon pink),
    # crisp pale Istrian stone loggias and balconies, warm brick Renaissance
    # east canal wing, weathered grey lead hipped roofs.
    istrian = material("Venetian Istrian marble", (0.52, 0.495, 0.445), 0.84)
    istrian_hi = material("Istrian carved dressings", (0.60, 0.575, 0.52), 0.82)
    verona = material("Verona ochre-rose diaper marble", (0.38, 0.235, 0.155), 0.87)
    verona_cream = material("Verona cream diaper", (0.47, 0.40, 0.31), 0.87)
    brick_east = material("Renaissance Venetian brick wing", (0.34, 0.19, 0.13), 0.91)
    lead_roof = material("Doges Palace weathered lead roof", (0.22, 0.23, 0.24), 0.76, 0.20)
    tile_roof = material("Venetian terracotta roof", (0.26, 0.10, 0.045), 0.91)
    dark = material("Loggia and window shadow", (0.030, 0.028, 0.026), 0.97, double_sided=True)
    footing = material("Lagoon stone footings", (0.16, 0.155, 0.14), 0.98)

    # 1. South Molo Waterfront Wing (x = -73.6..-45.0, y = -38.4..+37.2)
    _box(mesh, -73.6, -45.0, -38.4, 37.2, BASE, 0.0, footing)
    _box(mesh, -71.0, -45.0, -38.4, 34.8, 0.0, 12.2, istrian)
    _box(mesh, -73.6, -45.0, -38.4, 37.2, 12.2, 24.2, verona)
    _box(mesh, -73.85, -45.0, -38.4, 37.2, -0.1, 0.85, istrian_hi)
    _hip_roof(mesh, -73.0, -45.2, -38.0, 36.8, 24.2, 30.0, lead_roof,
              hip_x=8.5, hip_y=8.5)
    _lead_roof_ribs(mesh, -73.0, -45.2, -38.0, 36.8, 24.2, 30.0, lead_roof,
                    ridge_axis="y")

    # 2. West Piazzetta Wing (x = -46.0..+5.0, y = +19.5..+39.2)
    _box(mesh, -46.0, 5.0, 19.5, 39.2, BASE, 0.0, footing)
    _box(mesh, -46.0, 5.0, 19.5, 36.6, 0.0, 12.2, istrian)
    _box(mesh, -46.0, 5.0, 19.5, 39.2, 12.2, 24.2, verona)
    _box(mesh, -46.0, 5.0, 39.2, 39.45, -0.1, 0.85, istrian_hi)
    _hip_roof(mesh, -46.5, 4.8, 19.6, 38.8, 24.2, 29.0, lead_roof,
              hip_x=7.0, hip_y=7.0)
    _lead_roof_ribs(mesh, -46.5, 4.8, 19.6, 38.8, 24.2, 29.0, lead_roof,
                    ridge_axis="x")

    # 3. East Rio di Palazzo Renaissance Wing (x = -51.0..+68.2, y = -39.2..-13.8)
    _box(mesh, -46.0, 32.6, -39.2, -13.8, BASE, 0.0, footing)
    _box(mesh, -46.0, 32.6, -39.2, -13.8, 0.0, 10.5, istrian)
    _box(mesh, -46.0, 32.6, -39.2, -13.8, 10.5, 23.6, brick_east)
    _hip_roof(mesh, -46.2, 32.6, -39.2, -13.8, 23.6, 29.0, tile_roof,
              hip_x=6.5, hip_y=6.5)
    #    NE projecting wing along Rio di Palazzo
    _box(mesh, 32.5, 68.2, -39.2, -22.6, BASE, 0.0, footing)
    _box(mesh, 32.5, 68.2, -39.2, -22.6, 0.0, 22.5, brick_east)
    _hip_roof(mesh, 32.4, 68.2, -39.2, -22.6, 22.5, 27.2, tile_roof,
              hip_x=5.0, hip_y=5.0)
    #    Narrow connector at x = +32..+40, y = -23..-13.5
    _box(mesh, 32.2, 40.2, -23.0, -13.5, BASE, 22.0, brick_east)
    _hip_roof(mesh, 32.2, 40.2, -23.0, -13.5, 22.0, 25.5, tile_roof,
              hip_x=2.5, hip_y=2.5)

    # 4. North Courtyard Wing / Arco Foscari & Porta della Carta
    _box(mesh, 4.5, 13.5, -13.8, 34.0, BASE, 0.0, footing)
    _box(mesh, 4.5, 13.5, -13.8, 34.0, 0.0, 16.5, istrian)
    _hip_roof(mesh, 4.5, 13.5, -13.8, 34.0, 16.5, 19.2, lead_roof,
              hip_x=2.5, hip_y=2.5)
    #    Small low staircase/courtyard portico wing
    _box(mesh, 23.8, 30.8, -14.0, 2.7, BASE, 12.8, istrian)
    _hip_roof(mesh, 23.8, 30.8, -14.0, 2.7, 12.8, 14.8, tile_roof,
              hip_x=2.0, hip_y=2.0)

    # 5. Open Venetian Gothic waterfront facades (Molo and Piazzetta)
    _gothic_facade_strip(mesh, (-73.6, -38.4), (-73.6, 37.2), -1.0, 0.0,
                         lod, istrian, verona, verona_cream, dark, istrian_hi, bays=18)
    _gothic_facade_strip(mesh, (-46.0, 39.2), (5.0, 39.2), 0.0, 1.0,
                         lod, istrian, verona, verona_cream, dark, istrian_hi, bays=17)
    _return_facade(mesh, (-73.6, -38.4), (-45.0, -38.4), 0.0, -1.0,
                   lod, istrian, verona, dark, bays=6)

    # 6. East Rio di Palazzo Renaissance wing: framed windows, string courses,
    #    canal cornice and plinth
    if lod < 2:
        n_win = 14 if lod == 0 else 7
        for i in range(n_win):
            wx = -42.0 + i * (104.0 / n_win)
            for za, zb in ((3.6, 8.4), (12.0, 16.8), (18.2, 21.6)):
                _box(mesh, wx - 1.25, wx + 1.25, -39.45, -39.10, za - 0.18, zb + 0.22, istrian_hi)
                _box(mesh, wx - 1.05, wx + 1.05, -39.50, -39.15, za, zb, dark)
                # pointed head above the top-tier openings
                if zb > 21.0:
                    _box(mesh, wx - 0.55, wx + 0.55, -39.50, -39.16,
                         zb, zb + 0.75, dark)
        _bar(mesh, (-46.0, -39.30), (1, 0), (0, -1), 0.0, 114.6, 10.2, 10.75,
             -0.05, 0.55, istrian_hi)
        _bar(mesh, (-46.0, -39.30), (1, 0), (0, -1), 0.0, 114.6, 22.9, 23.35,
             -0.05, 0.55, istrian_hi)
        _bar(mesh, (32.5, -39.30), (1, 0), (0, -1), 0.0, 35.7, 0.0, 0.8,
             -0.05, 0.45, istrian_hi)
    else:
        for i in range(7):
            wx = -42.0 + i * (104.0 / 7)
            for za, zb in ((4.0, 8.2), (12.0, 16.5), (18.2, 21.8)):
                _box(mesh, wx - 1.1, wx + 1.1, -39.4, -39.1, za, zb, dark)

    # Open courtyard left un-slabbed so way/138803915's C-shaped footprint matches cleanly.


if __name__ == "__main__":
    export("doges-palace", SIZE, build, grade=(-58.0, 0.0))
