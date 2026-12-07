"""Parthenon, Acropolis of Athens — mid-1944 state (spec 0010 R26, greece-1944).

Ictinus & Callicrates (under Phidias), 447-432 BC (Pentelic marble Doric
octastyle peripteral temple, 8 x 17 columns; stylobate 69.51 x 30.86 m,
column height 10.43 m, cornice 13.72 m above stylobate, pediment apex 17.3 m
above stylobate; plus 1.5 m 3-step crepidoma on a massive stepped limestone
stereobate).

Mid-1944 state (post-1687 Venetian gunpowder explosion, post-Nikolaos Balanos
1922-1933 north colonnade anastylosis, pre-1983 YSMA restoration):
  - West front (-X, facing Propylaia): all 8 outer Doric columns standing with
    full architrave, triglyph frieze, geison and intact triangular west
    pediment (slight weathered notch at apex), plus 6 inner opisthodomos
    columns behind.
  - East front (+X): all 8 outer Doric columns standing with architrave,
    triglyph frieze and geison; central pediment missing (corner stubs only).
  - North colonnade (+Y): all 17 columns standing full height following
    Balanos's 1922-1933 re-erection of the 8 central northern columns, carrying
    continuous architrave and frieze (short historic frieze gap near NE end).
  - South colonnade (-Y): preserves the iconic 1687 explosion breach — 6 west
    columns + 1 broken column, a 5-column open gap (broken low drum stubs),
    and 5 east columns standing with architrave and triglyph frieze.
  - Inner cella: roofless open nave with standing partial west cross-wall &
    portal jambs, low stepped north/south cella wall stubs and fallen marble
    blocks on the floor.

OSM anchor: way/910010406 in pinned greece-261204.osm.pbf (area 2,807.4 m2,
OBB 77.78 x 36.12 m, long edge bearing 59.84 deg: +X ENE east front, -X WSW
west front toward Propylaia, +Y NNW north flank, -Y SSE south flank).
Height source: europe-geodetic-1944 (Copernicus DEM GLO-90; H_c = 147.23 m,
H_ring = 135.19..151.87 m, span 16.69 m) -> placed with ground_fit = "max_skirt"
and a -20.0 m battered limestone stereobate foundation.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (77.78, 36.12)
BASE = -20.0


def make_materials():
    # Tuned in linear RGB from in-game noon captures: warm honey-ochre Pentelic
    # marble (stronger R/G over B to counter noon blue sky ambient) and warm
    # buff-ochre Acropolis poros limestone stereobate.
    return {
        "marble": material("PentelicMarble", (0.38, 0.285, 0.165), 0.85),
        "marble_hi": material("PentelicLight", (0.45, 0.345, 0.21), 0.83),
        "marble_dk": material("PentelicWeathered", (0.27, 0.20, 0.115), 0.89),
        "stone": material("AcropolisLimestone", (0.26, 0.20, 0.125), 0.93),
        "stone_dk": material("AcropolisFoundation", (0.20, 0.155, 0.095), 0.95),
        "dark": material("ParthenonShadow", (0.075, 0.065, 0.05), 0.95),
    }


def add_doric_column(m, cx, cy, z0, h, r_base, mats, lod, *, broken=False):
    """Fluted-feel classical Doric column (no base, tapered shaft, echinus + abacus)."""
    segs = (14, 10, 6)[lod]
    r_top = r_base * 0.77
    if broken:
        # Broken column stump (no capital)
        r_btop = r_base * (1.0 - 0.22 * (h / 10.43))
        section(m, cx, cy, [(z0, r_base), (z0 + h, r_btop)], mats["marble"], segs)
        return
    h_cap = 0.86
    h_shaft = h - h_cap
    # Slight entasis mid-shaft bulge
    r_mid = r_base * 0.91
    section(m, cx, cy, [
        (z0, r_base),
        (z0 + h_shaft * 0.42, r_mid),
        (z0 + h_shaft, r_top),
        (z0 + h_shaft + 0.46, r_base * 1.04),
    ], mats["marble"], segs)
    # Square Doric abacus
    ab = r_base * 2.16
    m.block(cx, cy, z0 + h_shaft + 0.46, ab, ab, 0.40, mats["marble_hi"])


def add_entablature_seg(m, x0, y0, x1, y1, z_arch, mats, lod, *,
                        with_frieze=True, with_cornice=True, width=1.82):
    """Architrave + triglyph frieze + projecting geison between two points."""
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L < 0.1:
        return
    nx, ny = -dy / L, dx / L
    hw = width * 0.5

    def strip(z_lo, z_hi, half_w, mat):
        lo = [
            (x0 - nx * half_w, y0 - ny * half_w, z_lo),
            (x1 - nx * half_w, y1 - ny * half_w, z_lo),
            (x1 + nx * half_w, y1 + ny * half_w, z_lo),
            (x0 + nx * half_w, y0 + ny * half_w, z_lo),
        ]
        hi = [(px, py, z_hi) for px, py, _ in lo]
        m.prism(lo, hi, mat)

    # Architrave (1.35 m)
    strip(z_arch, z_arch + 1.35, hw, mats["marble"])
    # Taenia moulding strip
    strip(z_arch + 1.28, z_arch + 1.42, hw + 0.10, mats["marble_hi"])

    if with_frieze:
        strip(z_arch + 1.42, z_arch + 2.74, hw * 0.96, mats["marble_dk"])
        # Projecting Doric triglyph blocks on LOD0
        if lod == 0:
            n_tri = max(2, int(round(L / 2.15)))
            for k in range(n_tri):
                t = (k + 0.5) / n_tri
                tx, ty = x0 + dx * t, y0 + dy * t
                # Small triglyph tablet protruding on both faces
                ux, uy = dx / L, dy / L
                tw = 0.42
                thw = hw + 0.11
                pts = [
                    (tx - ux * tw - nx * thw, ty - uy * tw - ny * thw),
                    (tx + ux * tw - nx * thw, ty + uy * tw - ny * thw),
                    (tx + ux * tw + nx * thw, ty + uy * tw + ny * thw),
                    (tx - ux * tw + nx * thw, ty - uy * tw + ny * thw),
                ]
                m.prism([(p[0], p[1], z_arch + 1.44) for p in pts],
                        [(p[0], p[1], z_arch + 2.70) for p in pts], mats["marble_hi"])

    if with_cornice:
        strip(z_arch + 2.74, z_arch + 3.29, hw + 0.36, mats["marble_hi"])


def _raking_slab(m, x_center, y0, z0, y1, z1, x_depth, z_thick, mat):
    """Untwisted raking cornice prism along Y-Z plane with exact X depth and Z thickness."""
    hx = x_depth * 0.5
    lo = [
        (x_center - hx, y0, z0),
        (x_center + hx, y0, z0),
        (x_center + hx, y1, z1),
        (x_center - hx, y1, z1),
    ]
    hi = [(px, py, pz + z_thick) for px, py, pz in lo]
    m.prism(lo, hi, mat)


def add_west_pediment(m, x_face, y_half, z_base, rise, mats, lod):
    """Intact triangular West Pediment (slight weathered notch at very apex)."""
    depth = 1.15
    notch_y = 2.2
    notch_z = z_base + rise - 0.55
    tymp_prof = [
        (-y_half + 0.4, z_base),
        (y_half - 0.4, z_base),
        (notch_y, notch_z),
        (0.0, notch_z - 0.35),
        (-notch_y, notch_z),
    ]
    lo_f = [(x_face - depth * 0.4, yy, zz) for yy, zz in tymp_prof]
    hi_f = [(x_face + depth * 0.6, yy, zz) for yy, zz in tymp_prof]
    m.prism(lo_f, hi_f, mats["marble_dk"])

    # Clean untwisted raking geison cornices along both slopes
    _raking_slab(m, x_face, -y_half - 0.35, z_base, -notch_y, notch_z, 2.25, 0.68, mats["marble_hi"])
    _raking_slab(m, x_face, notch_y, notch_z, y_half + 0.35, z_base, 2.25, 0.68, mats["marble_hi"])


def add_east_pediment_stubs(m, x_face, y_half, z_base, rise, mats):
    """East front in 1944: central pediment gone; only extreme corner raking stubs survive."""
    for sgn in (-1, 1):
        y0 = sgn * (y_half + 0.30)
        y1 = sgn * (y_half - 5.2)
        z1 = z_base + rise * (5.2 / y_half)
        if y0 < y1:
            _raking_slab(m, x_face, y0, z_base, y1, z1, 2.15, 0.66, mats["marble_hi"])
        else:
            _raking_slab(m, x_face, y1, z1, y0, z_base, 2.15, 0.66, mats["marble_hi"])
        prof = [(y0 - sgn * 0.4, z_base), (y1, z_base), (y1, z1)]
        m.prism([(x_face - 0.4, yy, zz) for yy, zz in prof],
                [(x_face + 0.45, yy, zz) for yy, zz in prof], mats["marble_dk"])


def build(m, lod):
    mats = make_materials()

    # --- 1. Massive stepped limestone stereobate foundation (matches 77.78 x 36.12 m OSM ring) ---
    # Deep battered podium (-20.0 .. -0.35) + top stone platform (-0.35 .. 0.0)
    m.block(0.0, 0.0, BASE, 77.70, 36.05, -BASE - 0.35, mats["stone_dk"], top=(77.40, 35.80))
    m.block(0.0, 0.0, -0.35, 77.40, 35.80, 0.35, mats["stone"])

    # --- 2. Three-step Pentelic marble crepidoma (z = 0.0 .. 1.50, top stylobate 69.51 x 30.86 m) ---
    m.block(0.0, 0.0, 0.0, 72.50, 33.86, 0.50, mats["marble_dk"])
    m.block(0.0, 0.0, 0.50, 71.00, 32.36, 0.50, mats["marble"])
    m.block(0.0, 0.0, 1.00, 69.51, 30.86, 0.50, mats["marble_hi"])
    z_sty = 1.50

    # Column grid: 17 along X (-33.75 .. +33.75), 8 along Y (-14.43 .. +14.43)
    # Slight Doric corner contraction on outer bays
    xs = [-33.75]
    for k in range(1, 16):
        # 14 inner bays ~4.28 m, 2 corner bays ~3.79 m
        xs.append(-33.75 + 3.79 + (k - 1) * (59.92 / 14.0))
    xs.append(33.75)

    ys = [-14.43, -10.58, -6.35, -2.12, 2.12, 6.35, 10.58, 14.43]

    h_col = 10.43
    r_col = 0.94
    z_arch = z_sty + h_col  # 11.93 m

    # --- 3. West Front (-X, i = 0): ALL 8 columns + full entablature + triangular West Pediment ---
    for j in range(8):
        add_doric_column(m, xs[0], ys[j], z_sty, h_col, r_col, mats, lod)
    add_entablature_seg(m, xs[0], ys[0] - 0.9, xs[0], ys[7] + 0.9, z_arch, mats, lod,
                        with_frieze=True, with_cornice=True)
    add_west_pediment(m, xs[0], ys[7] + 0.95, z_arch + 3.29, 3.60, mats, lod)

    # Inner West Opisthodomos colonnade (6 Doric columns standing behind West front)
    for j in range(1, 7):
        add_doric_column(m, -27.2, ys[j], z_sty + 0.35, h_col - 0.55, 0.84, mats, lod)
    add_entablature_seg(m, -27.2, ys[1] - 0.8, -27.2, ys[6] + 0.8,
                        z_sty + 0.35 + (h_col - 0.55), mats, lod,
                        with_frieze=True, with_cornice=False, width=1.55)

    # --- 4. East Front (+X, i = 16): ALL 8 columns + architrave/frieze + corner pediment stubs ---
    for j in range(8):
        add_doric_column(m, xs[16], ys[j], z_sty, h_col, r_col, mats, lod)
    add_entablature_seg(m, xs[16], ys[0] - 0.9, xs[16], ys[7] + 0.9, z_arch, mats, lod,
                        with_frieze=True, with_cornice=True)
    add_east_pediment_stubs(m, xs[16], ys[7] + 0.95, z_arch + 3.29, 3.60, mats)
    # Two surviving pronaos corner column stubs at East end
    add_doric_column(m, +27.2, ys[1], z_sty + 0.35, 3.8, 0.84, mats, lod, broken=True)
    add_doric_column(m, +27.2, ys[6], z_sty + 0.35, 5.2, 0.84, mats, lod, broken=True)

    # --- 5. North Colonnade (+Y, j = 7): Balanos 1922-1933 restoration (all 15 interior cols standing) ---
    for i in range(1, 16):
        add_doric_column(m, xs[i], ys[7], z_sty, h_col, r_col, mats, lod)
    # Full north architrave; frieze/cornice along i=0..11 and i=15..16 (short historic NE gap i=12..14)
    add_entablature_seg(m, xs[0], ys[7], xs[11] + 0.6, ys[7], z_arch, mats, lod,
                        with_frieze=True, with_cornice=True)
    add_entablature_seg(m, xs[11] + 0.6, ys[7], xs[15] - 0.4, ys[7], z_arch, mats, lod,
                        with_frieze=False, with_cornice=False)
    add_entablature_seg(m, xs[15] - 0.4, ys[7], xs[16], ys[7], z_arch, mats, lod,
                        with_frieze=True, with_cornice=True)

    # --- 6. South Colonnade (-Y, j = 0): 1687 explosion breach in the middle! ---
    # West standing group (i = 1..5 full + i = 6 broken column)
    for i in range(1, 6):
        add_doric_column(m, xs[i], ys[0], z_sty, h_col, r_col, mats, lod)
    add_doric_column(m, xs[6], ys[0], z_sty, 8.6, r_col, mats, lod, broken=True)
    add_entablature_seg(m, xs[0], ys[0], xs[5] + 0.7, ys[0], z_arch, mats, lod,
                        with_frieze=True, with_cornice=True)

    # Central 1687 breach (i = 7..11): only low broken drum stubs on the stylobate
    stub_heights = {7: 1.35, 8: 0.70, 10: 1.15, 11: 1.85}
    for i, sh in stub_heights.items():
        add_doric_column(m, xs[i], ys[0], z_sty, sh, r_col, mats, lod, broken=True)

    # East standing group (i = 12..15 full)
    for i in range(12, 16):
        add_doric_column(m, xs[i], ys[0], z_sty, h_col, r_col, mats, lod)
    add_entablature_seg(m, xs[12] - 0.7, ys[0], xs[16], ys[0], z_arch, mats, lod,
                        with_frieze=True, with_cornice=True)

    # --- 7. Ruined Inner Cella (standing partial west cross-wall + low ruined perimeter courses) ---
    # Raised inner cella floor slab (z = 1.50 .. 2.05)
    m.block(0.0, 0.0, z_sty, 53.6, 21.8, 0.55, mats["marble_dk"])
    z_fl = z_sty + 0.55

    # Partial standing West cella cross-wall (x = -21.8, framing central doorway)
    m.block(-21.8, -6.7, z_fl, 1.55, 7.6, 8.4, mats["marble"])
    m.block(-21.8, +6.7, z_fl, 1.55, 7.6, 9.2, mats["marble"])
    # Partial stepped ashlar north cella wall (west & central fragments)
    m.block(-14.0, +10.2, z_fl, 15.0, 1.35, 3.8, mats["marble_dk"])
    m.block(+6.5, +10.2, z_fl, 18.0, 1.35, 2.2, mats["marble_dk"])
    # Low ruined south cella wall stubs (heavily breached by 1687 blast)
    m.block(-16.5, -10.2, z_fl, 9.5, 1.35, 3.1, mats["marble_dk"])
    m.block(+16.0, -10.2, z_fl, 11.0, 1.35, 2.4, mats["marble_dk"])
    # Transverse partition wall stub & scattered fallen marble blocks inside the open nave (LOD0/1)
    m.block(-9.2, 0.0, z_fl, 1.3, 18.5, 1.6, mats["marble_dk"])
    if lod < 2:
        for bx, by, bw, bl, bh in [
            (-3.0, -5.5, 3.2, 2.4, 1.1),
            (4.5, 3.8, 2.8, 2.1, 0.9),
            (11.0, -4.2, 3.6, 2.5, 1.2),
            (-1.5, 6.0, 2.4, 1.9, 0.85),
            (18.5, 1.5, 2.6, 2.2, 1.0),
        ]:
            m.block(bx, by, z_fl, bw, bl, bh, mats["marble"])


if __name__ == "__main__":
    # Grade at highest GLO-90 point on footprint (9.72, 18.06 m -> 154.86 m MSL)
    # so the classical limestone stereobate meets the slope without a dark skirt.
    export("acropolis-parthenon", SIZE, build, grade=(9.72, 18.06))
