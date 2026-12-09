"""Temple of Hephaestus (Hephaisteion / Theseion), Athens — mid-1944 state (spec 0010 R26, greece-1944).

Built c. 449-415 BC on the Agoraios Kolonos hill overlooking the Ancient Agora;
the best-preserved classical Greek Doric temple, standing essentially intact
throughout mid-1944 (converted to a church in the 7th c., museum 1834-1934).

Classical dimensions & features:
  - Hexastyle peripteral Doric temple (6 x 13 columns = 34 outer columns),
    stylobate 31.78 x 13.71 m on a 3-step crepidoma + stepped foundation
    matching OSM way/27917370 (34.95 x 16.11 m, bearing 263.40 deg).
  - Column height 5.71 m (r_base 0.51 m), Doric architrave + triglyph/metope
    frieze with guttae and mutules + projecting geison, intact East and West
    triangular pediments with raking geison (apex held at +11.01 m).
  - Complete standing ashlar cella with distyle-in-antis pronaos/opisthodomos
    columns, antae and the surviving Byzantine stone barrel vault over the naos.

Height source: europe-geodetic-1944 (Copernicus DEM GLO-90; H_c = 64.90 m,
H_ring = 64.02..65.84 m, span 1.82 m). -6.0 m limestone footing.

Round 43J (wave 43J, model-only): inside the unchanged 34.946 x 16.114 m frame,
263 deg heading and -6.0 m footing, the peristyle columns gain 16-flute shafts
with tapered echinus/abacus capitals; the entablature gains a three-fascia
architrave, real triglyph/metope friezes with guttae and mutules, and antefixes;
the cella gains antae, a framed eastern door and coffered ceiling panels; the
Byzantine barrel vault gains transverse stone ribs; and the pediments gain
recessed tympana and corner acroteria below the unchanged 11.01 m apex.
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
    # Warm honey-ochre Pentelic marble capped at <= 0.43 linear RGB so noon
    # sunlight does not clip. The weathered/shadow tones carry the relief.
    return {
        "marble": material("HephMarble", (0.36, 0.275, 0.16), 0.85),
        "marble_hi": material("HephLight", (0.42, 0.325, 0.195), 0.83),
        "marble_dk": material("HephWeathered", (0.245, 0.185, 0.108), 0.89),
        "marble_sh": material("HephShadowTone", (0.185, 0.142, 0.088), 0.91),
        "vault": material("HephVault", (0.245, 0.192, 0.122), 0.91),
        "stone": material("HephFoundation", (0.195, 0.158, 0.105), 0.94),
        "void": material("HephDoorVoid", (0.035, 0.033, 0.030), 0.98),
    }


def _fluted_shaft(m, cx, cy, z0, h, r_base, mat, lod, flutes=16):
    """Tapered Doric shaft; LOD0 carries 16 real flutes, lower LODs a clean cone."""
    if lod >= 1:
        section(m, cx, cy, [
            (z0, r_base * 1.01),
            (z0 + h * 0.42, r_base * 0.92),
            (z0 + h, r_base * 0.795),
        ], mat, (10, 7, 6)[lod])
        return
    sides = flutes * 2
    levels = [
        (z0, r_base),
        (z0 + h * 0.28, r_base * 0.965),
        (z0 + h * 0.60, r_base * 0.905),
        (z0 + h * 0.86, r_base * 0.845),
        (z0 + h, r_base * 0.80),
    ]
    rings = []
    for z, r in levels:
        ring = []
        for i in range(sides):
            a = i * math.tau / sides
            # alternate fillet/arris so the flutes read in raking light
            rr = r if i % 2 == 0 else r * 0.925
            ring.append((cx + rr * math.cos(a), cy + rr * math.sin(a), z))
        rings.append(ring)
    faces = [tuple(reversed(range(sides)))]
    for k in range(len(rings) - 1):
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((k * sides + i, k * sides + j,
                          (k + 1) * sides + j, (k + 1) * sides + i))
    faces.append(tuple(range((len(rings) - 1) * sides, len(rings) * sides)))
    m.add([p for ring in rings for p in ring], faces, mat)


def add_doric_col(m, cx, cy, z0, h, r_base, mats, lod):
    h_cap = 0.52
    h_shaft = h - h_cap
    _fluted_shaft(m, cx, cy, z0, h_shaft, r_base, mats["marble"], lod)
    # Doric echinus (flared) + abacus, with two necking rings.
    section(m, cx, cy, [
        (z0 + h_shaft - 0.06, r_base * 0.81),
        (z0 + h_shaft + 0.10, r_base * 0.94),
        (z0 + h_shaft + 0.26, r_base * 1.06),
    ], mats["marble_hi"], (16, 10, 6)[lod])
    ab = r_base * 2.16
    m.block(cx, cy, z0 + h_shaft + 0.26, ab, ab, 0.26, mats["marble_hi"])
    if lod == 0:
        # annulets at the neck, a fine dark line under the abacus
        m.block(cx, cy, z0 + h_shaft - 0.10, r_base * 1.70, r_base * 1.70, 0.07,
                mats["marble_dk"])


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


def add_pediment(m, x_face, y_half, z_base, rise, mats, lod):
    """Intact triangular pediment: recessed tympanum, raking geison, acroteria."""
    depth = 1.38
    prof = [(-y_half + 0.25, z_base), (y_half - 0.25, z_base),
            (0.0, z_base + rise - 0.10)]
    m.prism([(x_face - depth * 0.5, yy, zz) for yy, zz in prof],
            [(x_face + depth * 0.5, yy, zz) for yy, zz in prof], mats["marble_dk"])
    if lod == 0:
        # Recessed tympanum field set just behind the outward face.
        s = 1.0 if x_face > 0.0 else -1.0
        inset = [(-y_half + 0.55, z_base + 0.22), (y_half - 0.55, z_base + 0.22),
                 (0.0, z_base + rise - 0.42)]
        m.prism([(x_face + s * (depth * 0.5 + 0.02), yy, zz) for yy, zz in inset],
                [(x_face + s * (depth * 0.5 + 0.16), yy, zz) for yy, zz in inset],
                mats["marble_sh"])
    _raking_slab(m, x_face, -y_half - 0.10, z_base, 0.0, z_base + rise, 1.38, 0.36,
                 mats["marble_hi"])
    _raking_slab(m, x_face, 0.0, z_base + rise, y_half + 0.10, z_base, 1.38, 0.36,
                 mats["marble_hi"])
    if lod == 0:
        # corner acroteria sit at the eaves, clear of the unchanged ridge apex
        for sy in (-1, 1):
            m.block(x_face, sy * (y_half + 0.12), z_base - 0.10, 1.10, 0.62, 0.62,
                    mats["marble_hi"], top=(0.45, 0.32))


def add_entablature(m, x0, y0, x1, y1, z_arch, mats, lod, width=1.12):
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L < 0.5:
        return
    nx, ny = -dy / L, dx / L
    ux, uy = dx / L, dy / L
    hw = width * 0.5

    def strip(z_lo, z_hi, half_w, mat, proud=0.0):
        lo = [
            (x0 - nx * (half_w + proud), y0 - ny * (half_w + proud), z_lo),
            (x1 - nx * (half_w + proud), y1 - ny * (half_w + proud), z_lo),
            (x1 + nx * (half_w + proud), y1 + ny * (half_w + proud), z_lo),
            (x0 + nx * (half_w + proud), y0 + ny * (half_w + proud), z_lo),
        ]
        m.prism(lo, [(px, py, z_hi) for px, py, _ in lo], mat)

    # Three-fascia architrave + taenia
    strip(z_arch, z_arch + 0.50, hw, mats["marble"])
    strip(z_arch + 0.50, z_arch + 0.66, hw + 0.05, mats["marble_hi"])
    strip(z_arch + 0.66, z_arch + 0.84, hw + 0.015, mats["marble_dk"])
    # Triglyph/metope frieze band
    strip(z_arch + 0.84, z_arch + 1.67, hw * 0.96, mats["marble_dk"])
    # Cornice / geison
    strip(z_arch + 1.67, z_arch + 2.04, hw + 0.24, mats["marble_hi"])

    if lod == 0:
        n_tri = max(2, int(round(L / 1.30)))
        for k in range(n_tri):
            t = (k + 0.5) / n_tri
            tx, ty = x0 + dx * t, y0 + dy * t
            tw = 0.24
            thw = hw + 0.075
            pts = [
                (tx - ux * tw - nx * thw, ty - uy * tw - ny * thw),
                (tx + ux * tw - nx * thw, ty + uy * tw - ny * thw),
                (tx + ux * tw + nx * thw, ty + uy * tw + ny * thw),
                (tx - ux * tw + nx * thw, ty - uy * tw + ny * thw),
            ]
            # proud triglyph with two dark glyph channels
            m.prism([(p[0], p[1], z_arch + 0.86) for p in pts],
                    [(p[0], p[1], z_arch + 1.64) for p in pts], mats["marble_hi"])
            for g in (-0.075, 0.075):
                gx, gy = tx + ux * g, ty + uy * g
                gp = [
                    (gx - ux * 0.035 - nx * (hw + 0.10), gy - uy * 0.035 - ny * (hw + 0.10)),
                    (gx + ux * 0.035 - nx * (hw + 0.10), gy + uy * 0.035 - ny * (hw + 0.10)),
                    (gx + ux * 0.035 + nx * (hw + 0.10), gy + uy * 0.035 + ny * (hw + 0.10)),
                    (gx - ux * 0.035 + nx * (hw + 0.10), gy - uy * 0.035 + ny * (hw + 0.10)),
                ]
                m.prism([(p[0], p[1], z_arch + 0.90) for p in gp],
                        [(p[0], p[1], z_arch + 1.60) for p in gp], mats["marble_sh"])
            # metope field between triglyphs (slightly proud, pale)
            if k < n_tri - 1:
                mt = (k + 1.0) / n_tri
                mx, my = x0 + dx * mt - ux * 0.36, y0 + dy * mt - uy * 0.36
                mp = [
                    (mx - ux * 0.30 - nx * (hw + 0.055), my - uy * 0.30 - ny * (hw + 0.055)),
                    (mx + ux * 0.30 - nx * (hw + 0.055), my + uy * 0.30 - ny * (hw + 0.055)),
                    (mx + ux * 0.30 + nx * (hw + 0.055), my + uy * 0.30 + ny * (hw + 0.055)),
                    (mx - ux * 0.30 + nx * (hw + 0.055), my - uy * 0.30 + ny * (hw + 0.055)),
                ]
                m.prism([(p[0], p[1], z_arch + 0.91) for p in mp],
                        [(p[0], p[1], z_arch + 1.58) for p in mp], mats["marble"])
            # regula + guttae under the triglyph
            m.block(tx, ty, z_arch + 0.80, 0.56, 0.20, 0.07, mats["marble_hi"])
            for gy in (-0.16, 0.0, 0.16):
                m.block(tx + ux * gy, ty + uy * gy, z_arch + 0.72, 0.12, 0.10, 0.10,
                        mats["marble_dk"])
            # mutule blocks under the projecting geison on both faces
            for s in (-1, 1):
                mx = tx + nx * s * (hw + 0.04)
                my = ty + ny * s * (hw + 0.04)
                m.block(mx, my, z_arch + 1.62, 0.34, 0.12, 0.08, mats["marble_hi"])
    if lod == 0:
        # antefixes along the eaves, below the pediment apex
        n_fix = max(2, int(round(L / 2.6)))
        for k in range(n_fix):
            t = (k + 0.5) / n_fix
            tx, ty = x0 + dx * t, y0 + dy * t
            m.block(tx, ty, z_arch + 2.04, 0.16, 0.16, 0.20, mats["marble_hi"],
                    top=(0.05, 0.05))


def _cella_door(m, x, y0, y1, z0, z1, mats, lod):
    """Framed eastern cella doorway opening in a cross-wall."""
    hw = 1.05
    m.block(x, 0.5 * (y0 + y1), z0, 0.62, hw * 2.0, z1 - z0, mats["void"])
    if lod == 0:
        for sy in (-1, 1):
            m.block(x, sy * (hw + 0.14), z0, 0.72, 0.28, z1 - z0 + 0.18,
                    mats["marble_hi"])
        m.block(x, 0.5 * (y0 + y1), z1, 0.76, hw * 2.0 + 0.52, 0.30,
                mats["marble_hi"])
        m.block(x, 0.5 * (y0 + y1), z1 + 0.30, 0.60, hw * 2.0 + 0.20, 0.16,
                mats["marble_dk"])


def build(m, lod):
    mats = make_materials()

    # --- 1. Limestone foundation & outer paved step matching OSM way/27917370 (34.95 x 16.11 m) ---
    m.block(0.0, 0.0, BASE, 34.90, 16.08, -BASE + 0.15, mats["stone"])

    # --- 2. Three-step marble crepidoma (stylobate 31.78 x 13.71 m, z = 0.15 .. 1.15) ---
    m.block(0.0, 0.0, 0.15, 33.40, 15.10, 0.34, mats["marble_dk"])
    m.block(0.0, 0.0, 0.49, 32.58, 14.40, 0.33, mats["marble"])
    m.block(0.0, 0.0, 0.82, 31.78, 13.71, 0.33, mats["marble_hi"])
    z_sty = 1.15

    # --- 3. 6 x 13 Doric Peristyle Columns (34 columns, h = 5.71 m, 16 flutes) ---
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

    # --- 4. Continuous Doric Entablature (architrave, triglyph/metope frieze,
    #        guttae, mutules, geison) + Both Intact Triangular Pediments ---
    add_entablature(m, xs[0] - 0.55, ys[0], xs[12] + 0.55, ys[0], z_arch, mats, lod)
    add_entablature(m, xs[0] - 0.55, ys[5], xs[12] + 0.55, ys[5], z_arch, mats, lod)
    add_entablature(m, xs[0], ys[0] - 0.55, xs[0], ys[5] + 0.55, z_arch, mats, lod)
    add_entablature(m, xs[12], ys[0] - 0.55, xs[12], ys[5] + 0.55, z_arch, mats, lod)

    z_ped = z_arch + 2.04  # 8.90 m
    add_pediment(m, xs[0], ys[5] + 0.62, z_ped, 1.75, mats, lod)
    add_pediment(m, xs[12], ys[5] + 0.62, z_ped, 1.75, mats, lod)

    # --- 5. Intact Inner Cella (Naos + Pronaos + Opisthodomos) ---
    # Raised cella stylobate (22.6 x 8.0 m)
    m.block(0.0, 0.0, z_sty, 22.8, 8.2, 0.35, mats["marble_dk"])
    z_c = z_sty + 0.35
    h_c = 6.95
    # Solid cella side walls (north/south)
    m.block(0.0, +3.75, z_c, 22.4, 0.72, h_c, mats["marble"])
    m.block(0.0, -3.75, z_c, 22.4, 0.72, h_c, mats["marble"])
    # Eastern cross-wall with a framed doorway; solid western opisthodomos wall
    m.block(-7.2, 0.0, z_c, 0.72, 7.2, h_c, mats["marble_dk"])
    m.block(+6.8, +2.55, z_c, 0.72, 2.0, h_c, mats["marble_dk"])
    m.block(+6.8, -2.55, z_c, 0.72, 2.0, h_c, mats["marble_dk"])
    _cella_door(m, +6.8, -1.6, +1.6, z_c, z_c + 4.9, mats, lod)
    # solid spandrel closes the wall above the framed doorway
    m.block(+6.8, 0.0, z_c + 5.2, 0.72, 3.1, h_c - 5.2, mats["marble_dk"])
    # Corner antae (square pilasters) at the four cella corners
    for ex in (-11.05, +11.05):
        for ey in (-3.78, +3.78):
            m.block(ex, ey, z_c, 0.86, 0.86, h_c, mats["marble_hi"])
            if lod == 0:
                m.block(ex, ey, z_c + h_c - 0.24, 0.98, 0.98, 0.24, mats["marble_hi"])
    # Distyle-in-antis columns at East and West pronaos/opisthodomos fronts
    for ex in (-11.0, +11.0):
        for ey in (-1.35, +1.35):
            add_doric_col(m, ex, ey, z_c, h_col - 0.25, 0.45, mats, lod)
        m.block(ex, 0.0, z_c + h_col - 0.25, 0.85, 7.8, 1.35, mats["marble"])

    # Coffered peristyle ceiling slabs & surviving low Byzantine stone barrel vault over naos
    m.block(0.0, 0.0, z_c + h_c - 0.35, 22.6, 8.2, 0.45, mats["vault"])
    if lod == 0:
        # Coffer grid on the peristyle soffit (dark recessed panels)
        for sy in (-5.1, +5.1):
            for i in range(11):
                cx = -14.0 + i * 2.8
                m.block(cx, sy, z_arch + 1.04, 2.1, 1.9, 0.12, mats["marble_sh"])
    # Low arched Byzantine stone barrel vault peaking below the pediment ridge
    segs_v = (10, 6, 4)[lod]
    vx0, vx1 = -7.6, +7.2
    vr = 3.85
    vz0 = z_c + h_c
    arc = [(vr * math.cos(math.pi * k / segs_v), vz0 + 1.35 * math.sin(math.pi * k / segs_v))
           for k in range(segs_v + 1)]
    lo_v = [(vx0, y, z) for y, z in arc]
    hi_v = [(vx1, y, z) for y, z in arc]
    m.prism(lo_v, hi_v, mats["vault"])
    if lod == 0:
        # transverse stone ribs across the barrel vault
        for rx in (-5.6, -1.4, 2.8, 6.4):
            m.block(rx, 0.0, vz0 - 0.10, 0.34, 7.6, 1.45, mats["marble_dk"],
                    top=(0.26, 6.4))

    # Coffered marble peristyle roof strips linking cella walls to outer entablature
    if lod < 2:
        for sy in (-5.1, +5.1):
            m.block(0.0, sy, z_arch + 1.15, 30.8, 2.2, 0.35, mats["marble_dk"])


if __name__ == "__main__":
    export("temple-of-hephaestus", SIZE, build)
