"""Temple of Hephaestus (Hephaisteion / Theseion), Athens — mid-1944 state (spec 0010 R26, greece-1944).

Built c. 449-415 BC on the Agoraios Kolonos hill overlooking the Ancient Agora;
the best-preserved classical Greek Doric temple, standing essentially intact
throughout mid-1944 (converted to a church in the 7th c., museum 1834-1934).

Classical dimensions & features:
  - Hexastyle peripteral Doric temple (6 x 13 columns = 34 outer columns),
    stylobate 31.78 x 13.71 m on a 3-step crepidoma + stepped foundation
    matching OSM way/27917370 (34.95 x 16.11 m, bearing 263.40 deg).
  - Column height 5.71 m (r_base 0.51 m), Doric architrave + triglyph frieze +
    projecting geison (2.02 m), intact East and West triangular pediments
    (rising +1.75 m to ~10.6 m apex above ground).
  - Complete standing ashlar cella with distyle-in-antis pronaos/opisthodomos
    columns and the surviving Byzantine stone barrel vault over the naos.

Height source: europe-geodetic-1944 (Copernicus DEM GLO-90; H_c = 64.90 m,
H_ring = 64.02..65.84 m, span 1.82 m). -6.0 m limestone footing.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (34.946, 16.114)
BASE = -6.0


def make_materials():
    return {
        "marble": material("HephMarble", (0.37, 0.28, 0.16), 0.85),
        "marble_hi": material("HephLight", (0.44, 0.34, 0.205), 0.83),
        "marble_dk": material("HephWeathered", (0.26, 0.195, 0.115), 0.89),
        "vault": material("HephVault", (0.25, 0.195, 0.125), 0.91),
        "stone": material("HephFoundation", (0.21, 0.165, 0.105), 0.94),
    }


def add_doric_col(m, cx, cy, z0, h, r_base, mats, lod):
    segs = (12, 8, 6)[lod]
    h_cap = 0.52
    h_shaft = h - h_cap
    section(m, cx, cy, [
        (z0, r_base),
        (z0 + h_shaft * 0.42, r_base * 0.91),
        (z0 + h_shaft, r_base * 0.77),
        (z0 + h_shaft + 0.28, r_base * 1.05),
    ], mats["marble"], segs)
    ab = r_base * 2.18
    m.block(cx, cy, z0 + h_shaft + 0.28, ab, ab, 0.24, mats["marble_hi"])


def _raking_slab(m, x_center, y0, z0, y1, z1, x_depth, z_thick, mat):
    hx = x_depth * 0.5
    lo = [
        (x_center - hx, y0, z0),
        (x_center + hx, y0, z0),
        (x_center + hx, y1, z1),
        (x_center - hx, y1, z1),
    ]
    hi = [(px, py, pz + z_thick) for px, py, pz in lo]
    m.prism(lo, hi, mat)


def add_pediment(m, x_face, y_half, z_base, rise, mats):
    """Complete intact classical triangular pediment (tympanum + raking cornices)."""
    depth = 0.75
    prof = [(-y_half + 0.25, z_base), (y_half - 0.25, z_base), (0.0, z_base + rise - 0.10)]
    m.prism([(x_face - depth * 0.5, yy, zz) for yy, zz in prof],
            [(x_face + depth * 0.5, yy, zz) for yy, zz in prof], mats["marble_dk"])
    _raking_slab(m, x_face, -y_half - 0.22, z_base, 0.0, z_base + rise, 1.38, 0.36, mats["marble_hi"])
    _raking_slab(m, x_face, 0.0, z_base + rise, y_half + 0.22, z_base, 1.38, 0.36, mats["marble_hi"])


def add_entablature(m, x0, y0, x1, y1, z_arch, mats, lod, width=1.12):
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    nx, ny = -dy / L, dx / L
    ux, uy = dx / L, dy / L
    hw = width * 0.5

    def strip(z_lo, z_hi, half_w, mat):
        lo = [
            (x0 - nx * half_w, y0 - ny * half_w, z_lo),
            (x1 - nx * half_w, y1 - ny * half_w, z_lo),
            (x1 + nx * half_w, y1 + ny * half_w, z_lo),
            (x0 + nx * half_w, y0 + ny * half_w, z_lo),
        ]
        m.prism(lo, [(px, py, z_hi) for px, py, _ in lo], mat)

    strip(z_arch, z_arch + 0.84, hw, mats["marble"])
    strip(z_arch + 0.84, z_arch + 1.67, hw * 0.96, mats["marble_dk"])
    if lod == 0:
        n_tri = max(2, int(round(L / 1.30)))
        for k in range(n_tri):
            t = (k + 0.5) / n_tri
            tx, ty = x0 + dx * t, y0 + dy * t
            tw = 0.24
            thw = hw + 0.07
            pts = [
                (tx - ux * tw - nx * thw, ty - uy * tw - ny * thw),
                (tx + ux * tw - nx * thw, ty + uy * tw - ny * thw),
                (tx + ux * tw + nx * thw, ty + uy * tw + ny * thw),
                (tx - ux * tw + nx * thw, ty - uy * tw + ny * thw),
            ]
            m.prism([(p[0], p[1], z_arch + 0.86) for p in pts],
                    [(p[0], p[1], z_arch + 1.64) for p in pts], mats["marble_hi"])
    strip(z_arch + 1.67, z_arch + 2.04, hw + 0.24, mats["marble_hi"])


def build(m, lod):
    mats = make_materials()

    # --- 1. Limestone foundation & outer paved step matching OSM way/27917370 (34.95 x 16.11 m) ---
    m.block(0.0, 0.0, BASE, 34.90, 16.08, -BASE + 0.15, mats["stone"])

    # --- 2. Three-step marble crepidoma (stylobate 31.78 x 13.71 m, z = 0.15 .. 1.15) ---
    m.block(0.0, 0.0, 0.15, 33.40, 15.10, 0.34, mats["marble_dk"])
    m.block(0.0, 0.0, 0.49, 32.58, 14.40, 0.33, mats["marble"])
    m.block(0.0, 0.0, 0.82, 31.78, 13.71, 0.33, mats["marble_hi"])
    z_sty = 1.15

    # --- 3. 6 x 13 Doric Peristyle Columns (34 columns, h = 5.71 m) ---
    xs = [-15.22 + i * (30.44 / 12.0) for i in range(13)]
    ys = [-6.22 + j * (12.44 / 5.0) for j in range(6)]
    h_col = 5.71
    r_col = 0.51
    z_arch = z_sty + h_col  # 6.86 m

    for i in range(13):
        add_doric_col(m, xs[i], ys[0], z_sty, h_col, r_col, mats, lod)
        add_doric_col(m, xs[i], ys[5], z_sty, h_col, r_col, mats, lod)
    for j in range(1, 5):
        add_doric_col(m, xs[0], ys[j], z_sty, h_col, r_col, mats, lod)
        add_doric_col(m, xs[12], ys[j], z_sty, h_col, r_col, mats, lod)

    # --- 4. Continuous Doric Entablature + Both Intact Triangular Pediments ---
    add_entablature(m, xs[0] - 0.55, ys[0], xs[12] + 0.55, ys[0], z_arch, mats, lod)
    add_entablature(m, xs[0] - 0.55, ys[5], xs[12] + 0.55, ys[5], z_arch, mats, lod)
    add_entablature(m, xs[0], ys[0] - 0.55, xs[0], ys[5] + 0.55, z_arch, mats, lod)
    add_entablature(m, xs[12], ys[0] - 0.55, xs[12], ys[5] + 0.55, z_arch, mats, lod)

    z_ped = z_arch + 2.04  # 8.90 m
    add_pediment(m, xs[0], ys[5] + 0.62, z_ped, 1.75, mats)
    add_pediment(m, xs[12], ys[5] + 0.62, z_ped, 1.75, mats)

    # --- 5. Intact Inner Cella (Naos + Pronaos + Opisthodomos) & Surviving Barrel Vault ---
    # Raised cella stylobate (22.6 x 8.0 m)
    m.block(0.0, 0.0, z_sty, 22.8, 8.2, 0.35, mats["marble_dk"])
    z_c = z_sty + 0.35
    h_c = 6.95
    # Solid cella side walls (north/south) and cross-walls
    m.block(0.0, +3.75, z_c, 22.4, 0.72, h_c, mats["marble"])
    m.block(0.0, -3.75, z_c, 22.4, 0.72, h_c, mats["marble"])
    m.block(-7.2, 0.0, z_c, 0.72, 7.2, h_c, mats["marble_dk"])
    m.block(+6.8, 0.0, z_c, 0.72, 7.2, h_c, mats["marble_dk"])
    # Distyle-in-antis columns at East and West pronaos/opisthodomos fronts
    for ex in (-11.0, +11.0):
        for ey in (-1.35, +1.35):
            add_doric_col(m, ex, ey, z_c, h_col - 0.25, 0.45, mats, lod)
        m.block(ex, 0.0, z_c + h_col - 0.25, 0.85, 7.8, 1.35, mats["marble"])

    # Coffered peristyle ceiling slabs along E/W porticos & surviving low Byzantine stone vault over naos
    m.block(0.0, 0.0, z_c + h_c - 0.35, 22.6, 8.2, 0.45, mats["vault"])
    # Low arched Byzantine stone barrel vault peaking cleanly below the pediment ridge (z = 8.5..9.95 m)
    segs_v = (10, 6, 4)[lod]
    vx0, vx1 = -7.6, +7.2
    vr = 3.85
    vz0 = z_c + h_c
    arc = [(vr * math.cos(math.pi * k / segs_v), vz0 + 1.35 * math.sin(math.pi * k / segs_v))
           for k in range(segs_v + 1)]
    lo_v = [(vx0, y, z) for y, z in arc]
    hi_v = [(vx1, y, z) for y, z in arc]
    m.prism(lo_v, hi_v, mats["vault"])

    # Coffered marble peristyle roof strips linking cella walls to outer entablature
    if lod < 2:
        for sy in (-5.1, +5.1):
            m.block(0.0, sy, z_arch + 1.15, 30.8, 2.2, 0.35, mats["marble_dk"])


if __name__ == "__main__":
    export("temple-of-hephaestus", SIZE, build)
