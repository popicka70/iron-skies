"""Potemkin Stairs (Richelieu Steps) and Duc de Richelieu Monument, Odessa (spec 0010 R30a).

Stairs: Francesco Boffo & Avraam Melnikov, 1837-1841 (originally 200 steps;
192 steps in 10 flights and 10 wide landings after port-road widening at the
foot; 142 m horizontal run, ~24-27 m vertical rise, tapering from 12.5 m wide
at the top to 21.7 m at the bottom for the forced-perspective illusion).
Monument to Duc de Richelieu (1828, Ivan Martos): bronze statue on polished
pinkish-grey granite pedestal at the top of the stairs on Primorsky Boulevard.
Both stood intact in mid-1944 (Odessa liberated 10 April 1944).

OSM anchor: pinned Ukraine extract maps the ten flights as separate linear ways
(way/715780224..way/715780242, 139.2 m along grid bearing 26.41 deg) and the
Richelieu monument as way/837004076 (19.3 m up-axis from the top step). Because
there is no single closed polygon for the ensemble, landmarks.toml uses a
manual box derived from those verified OSM endpoints: centre (46.4885181,
30.7418989), heading 26.41 deg (+X downhill toward the port), 166.0 x 23.5 m.

Terrain conformance: geodetic GLO-90 heights sampled along the axis fall from
37.80 m MSL at Richelieu (x=-80) through 34.63 m at the top step (x=-58) and
25.03 m at the midpoint (x=0, Grade datum) to 10.54 m at the bottom step
(x=+81). The model follows that exact ~24.5 m bluff slope (~1.2 m proud of the
DEM) with Boffo's vaulted masonry substructure extending 9 m below the slope so
nothing floats or buries on the cliff face.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import figure

SIZE = (166.0, 21.8)

# Longitudinal layout (local +X runs downhill from Primorsky Boulevard to the port)
X_BACK = -83.0      # rear edge of Richelieu plaza
X_RIC = -77.3       # Duc de Richelieu monument centre (verified from way/837004076)
X_TOP = -58.0       # top of flight 1 (19.3 m down-axis from Richelieu)
X_BOT = 81.2        # foot of flight 10 (139.2 m total stair run)

# Vertical profile relative to Grade datum at midpoint (0, 0) = 25.03 m MSL
Z_PLAZA = 13.0      # boulevard crest around Richelieu (DEM +12.77 m)
Z_TOP = 11.4        # top of flight 1 (DEM +9.6 m -> +1.8 m masonry lip)
Z_BOT = -13.2       # foot of flight 10 (DEM -14.4 m -> +1.2 m above foot)

# Forced-perspective trapezoid width (clear stair tread width, excluding cheek walls)
W_TOP = 12.5        # published 12.5 m at top step
W_BOT = 21.7        # published 21.7 m at bottom step
CHEEK_W = 1.65      # massive stepped granite cheek parapet thickness each side
SKIRT_DEPTH = 9.0   # vaulted retaining substructure below stair underside


def half_width(x):
    """Half clear width of the stairs at longitudinal position x (perspective taper)."""
    t = max(0.0, min(1.0, (x - X_TOP) / (X_BOT - X_TOP)))
    return 0.5 * (W_TOP + (W_BOT - W_TOP) * t)


def add_trapezoid_slab(m, x0, x1, y_hw0, y_hw1, z_bot0, z_bot1, z_top0, z_top1, mat):
    """Trapezoidal solid prism tapering cleanly from x0 to x1 with arbitrary top/bottom slope."""
    lo = [(x0, -y_hw0, z_bot0), (x1, -y_hw1, z_bot1),
          (x1, y_hw1, z_bot1), (x0, y_hw0, z_bot0)]
    hi = [(x0, -y_hw0, z_top0), (x1, -y_hw1, z_top1),
          (x1, y_hw1, z_top1), (x0, y_hw0, z_top0)]
    m.prism(lo, hi, mat)


def add_cheek_block(m, side, x0, x1, y_in0, y_in1, w, z_bot, z_top, mat):
    """One tapered cheek-wall segment on side (-1 or +1) between x0 and x1."""
    if side > 0:
        ya0, yb0 = y_in0, y_in0 + w
        ya1, yb1 = y_in1, y_in1 + w
    else:
        ya0, yb0 = -(y_in0 + w), -y_in0
        ya1, yb1 = -(y_in1 + w), -y_in1
    lo = [(x0, ya0, z_bot), (x1, ya1, z_bot), (x1, yb1, z_bot), (x0, yb0, z_bot)]
    hi = [(x0, ya0, z_top), (x1, ya1, z_top), (x1, yb1, z_top), (x0, yb0, z_top)]
    m.prism(lo, hi, mat)


def add_lamp(m, x, y, z, iron, lantern_mat, lod):
    """Period Odessa cast-iron boulevard streetlamp on the cheek parapet."""
    if lod > 0:
        return
    m.beam((x, y, z), (x, y, z + 3.2), 0.14, iron, sides=6, end_width=0.07)
    m.block(x, y, z + 3.2, 0.36, 0.36, 0.55, lantern_mat, top=(0.44, 0.44))
    m.block(x, y, z + 3.75, 0.46, 0.46, 0.22, iron, top=(0.10, 0.10))


def build_richelieu(m, lod, paving, granite, pink_granite, bronze, sub_wall):
    """Primorsky Boulevard upper terrace + 1828 Duc de Richelieu monument."""
    # Upper terrace conforms closely to the gentle Primorsky Boulevard slope
    # (+12.9 m at x=-83 down to +11.4 m at x=-58) so no raised slab protrudes.
    w_plaza = (W_TOP + 2 * CHEEK_W) * 0.5 + 1.2  # ~9.1 m half-width
    add_trapezoid_slab(m, X_BACK, -64.0, w_plaza, w_plaza,
                       Z_PLAZA - SKIRT_DEPTH, Z_PLAZA - 1.0 - SKIRT_DEPTH,
                       Z_PLAZA, Z_PLAZA - 1.0, sub_wall)
    add_trapezoid_slab(m, X_BACK, -64.0, w_plaza, w_plaza,
                       Z_PLAZA - 0.25, Z_PLAZA - 1.25,
                       Z_PLAZA + 0.04, Z_PLAZA - 0.96, paving)
    hw_top_out = W_TOP * 0.5 + CHEEK_W
    add_trapezoid_slab(m, -64.0, X_TOP, w_plaza, hw_top_out,
                       Z_PLAZA - 1.0 - SKIRT_DEPTH, Z_TOP - SKIRT_DEPTH,
                       Z_PLAZA - 1.0, Z_TOP, sub_wall)
    add_trapezoid_slab(m, -64.0, X_TOP, w_plaza - 0.8, W_TOP * 0.5,
                       Z_PLAZA - 1.25, Z_TOP - 0.25,
                       Z_PLAZA - 0.96, Z_TOP + 0.04, paving)
    for side in (-1, 1):
        add_cheek_block(m, side, -65.0, X_TOP, w_plaza - 1.5, W_TOP * 0.5, 1.5,
                        Z_TOP - 2.0, Z_PLAZA + 0.3, granite)

    # Duc de Richelieu Monument (1828, Ivan Martos) at (X_RIC, 0, Z_PLAZA)
    z0 = Z_PLAZA - 0.22
    # 3-step square granite podium
    m.block(X_RIC, 0.0, z0, 6.2, 6.2, 0.35, granite)
    m.block(X_RIC, 0.0, z0 + 0.35, 5.2, 5.2, 0.35, granite)
    m.block(X_RIC, 0.0, z0 + 0.70, 4.2, 4.2, 0.38, granite)
    # Tall polished pinkish-grey granite pedestal + moulded cornice
    m.block(X_RIC, 0.0, z0 + 1.08, 3.0, 3.0, 0.55, pink_granite, top=(2.5, 2.5))
    m.block(X_RIC, 0.0, z0 + 1.63, 2.35, 2.35, 3.35, pink_granite, top=(2.15, 2.15))
    m.block(X_RIC, 0.0, z0 + 4.98, 2.65, 2.65, 0.45, granite)
    m.block(X_RIC, 0.0, z0 + 5.43, 1.75, 1.75, 0.40, pink_granite)
    # Bronze bas-relief plaques on the four faces of the pedestal
    if lod < 2:
        for dx, dy, bw, bd in ((1.14, 0, 0.14, 1.35), (-1.14, 0, 0.14, 1.35),
                               (0, 1.14, 1.35, 0.14), (0, -1.14, 1.35, 0.14)):
            m.block(X_RIC + dx, dy, z0 + 2.55, bw, bd, 1.35, bronze)
    # Standing bronze statue of Duc de Richelieu facing downhill (+X) toward the sea
    def ric_frame(s, z, p=0.0):
        return (X_RIC + p, s, z)

    figure(m, ric_frame, 0.0, z0 + 5.80, 3.2, bronze, lod, pose=1, depth=0.0)
    # Outstretched right arm pointing downhill toward the harbour
    m.beam((X_RIC + 0.15, -0.35, z0 + 7.95), (X_RIC + 1.15, -0.45, z0 + 8.35),
           0.18, bronze, sides=6, end_width=0.12)


def build(mesh, lod):
    # Granite & weathered limestone palette read from 1890s/1998 PD & CC BY photos:
    # Deliberately muted mid-tones (no glaring bright white slab!) with strong
    # value separation between light landings, medium treads, and dark risers so
    # the 10-band striped staircase reads unmistakably from the air.
    landing_mat = material("Potemkin granite landings", (0.57, 0.54, 0.48), 0.90)
    tread_mat = material("Potemkin step treads", (0.37, 0.36, 0.33), 0.93)
    riser_mat = material("Potemkin step risers", (0.16, 0.15, 0.14), 0.96)
    coping_mat = material("Stepped parapet coping", (0.63, 0.60, 0.54), 0.87)
    cheek_mat = material("Granite cheek wall", (0.45, 0.42, 0.37), 0.92)
    sub_wall = material("Vaulted bluff substructure", (0.34, 0.32, 0.28), 0.96)
    vault_dark = material("Substructure arch shadow", (0.08, 0.075, 0.07), 0.98, double_sided=True)
    paving = material("Boulevard granite paving", (0.31, 0.30, 0.27), 0.95)
    pink_granite = material("Richelieu pink granite", (0.49, 0.40, 0.36), 0.78)
    bronze = material("Patinated bronze statue", (0.14, 0.17, 0.15), 0.46, 0.58)
    iron = material("Cast iron lamp", (0.12, 0.13, 0.13), 0.55, 0.45)
    lantern_mat = material("Lamp glass", (0.65, 0.68, 0.65), 0.35)

    # 1. Solid vaulted masonry substructure underneath the entire 139.2 m stair wedge
    # Runs continuously from X_TOP to X_BOT, extending SKIRT_DEPTH below the stair slope
    hw0_out = half_width(X_TOP) + CHEEK_W
    hw1_out = half_width(X_BOT) + CHEEK_W
    add_trapezoid_slab(mesh, X_TOP, X_BOT, hw0_out, hw1_out,
                       Z_TOP - SKIRT_DEPTH, Z_BOT - SKIRT_DEPTH,
                       Z_TOP - 0.35, Z_BOT - 0.35, sub_wall)

    # 2. 10 flights + 10 wide horizontal landings (the defining aerial signature!)
    # Divide the 139.2 m run into 10 equal modules (13.92 m each):
    # each module has a 5.2 m flat bright landing followed by an 8.72 m stepped flight
    # (dropping 2.46 m per flight -> 24.6 m total drop across 10 flights).
    n_flights = 10
    mod_len = (X_BOT - X_TOP) / n_flights   # 13.92 m
    land_len = 5.10                         # wide flat landing band
    flight_len = mod_len - land_len         # 8.82 m stepped flight
    dz_flight = (Z_TOP - Z_BOT) / n_flights # 2.46 m drop per flight
    # Steps per flight: LOD0 = 10 bold sculpted double-steps (100 crisp treads/risers!),
    # LOD1 = 5 steps per flight (50 steps), LOD2 = 2 bold steps per flight (keeps striped bands!)
    steps_per_flight = (10, 5, 2)[lod]

    for f in range(n_flights):
        x_f0 = X_TOP + f * mod_len          # start of flight f (or landing before it)
        z_hi = Z_TOP - f * dz_flight        # elevation at top of flight f
        z_lo = Z_TOP - (f + 1) * dz_flight  # elevation at landing below flight f

        # Stepped flight runs from x_f0 to x_f0 + flight_len
        x_fl_end = x_f0 + flight_len
        step_dx = flight_len / steps_per_flight
        step_dz = dz_flight / steps_per_flight
        for s in range(steps_per_flight):
            xs0 = x_f0 + s * step_dx
            xs1 = xs0 + step_dx
            zs_top = z_hi - s * step_dz
            zs_next = zs_top - step_dz
            w0, w1 = half_width(xs0), half_width(xs1)
            # Horizontal tread top face (medium granite)
            mesh.add([(xs0, -w0, zs_top), (xs1, -w1, zs_top),
                      (xs1, w1, zs_top), (xs0, w0, zs_top)],
                     [(0, 1, 2, 3)], tread_mat)
            # Vertical riser face (dark shadowed granite -> high contrast from air!)
            mesh.add([(xs1, -w1, zs_next), (xs1, w1, zs_next),
                      (xs1, w1, zs_top), (xs1, -w1, zs_top)],
                     [(0, 1, 2, 3)], riser_mat)

        # Wide horizontal granite landing from x_fl_end to x_f0 + mod_len
        x_l0 = x_fl_end
        x_l1 = x_f0 + mod_len
        wl0, wl1 = half_width(x_l0), half_width(x_l1)
        # Bright flat landing slab + crisp pale granite front nosing strip
        mesh.add([(x_l0, -wl0, z_lo + 0.04), (x_l1, -wl1, z_lo + 0.04),
                  (x_l1, wl1, z_lo + 0.04), (x_l0, wl0, z_lo + 0.04)],
                 [(0, 1, 2, 3)], landing_mat)
        # Front nosing curb of landing
        mesh.add([(x_l1 - 0.55, -wl1, z_lo + 0.07), (x_l1, -wl1, z_lo + 0.07),
                  (x_l1, wl1, z_lo + 0.07), (x_l1 - 0.55, wl1, z_lo + 0.07)],
                 [(0, 1, 2, 3)], coping_mat)

        # 3. Massive stepped granite cheek parapets flanking BOTH sides of this module
        # Each module's parapet steps down in 3 crisp horizontal terraces (matching ref_01.jpg!)
        for side in (-1, 1):
            # Flight parapet: two stepped horizontal tiers
            xm = (x_f0 + x_fl_end) / 2.0
            for xa, xb, z_p in (
                (x_f0, xm, z_hi + 1.15),
                (xm, x_fl_end, (z_hi + z_lo) / 2.0 + 1.15),
                (x_l0, x_l1, z_lo + 1.15),
            ):
                ya, yb = half_width(xa), half_width(xb)
                add_cheek_block(mesh, side, xa, xb, ya, yb, CHEEK_W,
                                z_lo - 1.2, z_p - 0.22, cheek_mat)
                # Bright flat granite coping slab crowning the cheek wall
                add_cheek_block(mesh, side, xa - 0.08, xb + 0.08, ya - 0.08, yb - 0.08,
                                CHEEK_W + 0.16, z_p - 0.22, z_p, coping_mat)

            # Period boulevard streetlamp on alternate landing parapets
            if f in (0, 2, 4, 6, 8):
                lx = (x_l0 + x_l1) / 2.0
                ly = side * (half_width(lx) + CHEEK_W * 0.5)
                add_lamp(mesh, lx, ly, z_lo + 1.15, iron, lantern_mat, lod)

            # Recessed Boffo substructure structural arches along the outer retaining flanks
            if lod < 2:
                ax_mid = (x_f0 + x_l1) / 2.0
                z_mid = (z_hi + z_lo) / 2.0
                y_out = side * (half_width(ax_mid) + CHEEK_W + 0.06)
                # Dark arched recess panel flush with the tapered outer wall
                aw = 4.6
                ah = 4.2
                z_arch_base = z_mid - 5.2
                n_a = 8 if lod == 0 else 5
                r = aw / 2.0
                spring = z_arch_base + ah - r
                pts = [(-r, z_arch_base), (r, z_arch_base)] + [
                    (r * math.cos(i * math.pi / n_a), spring + r * math.sin(i * math.pi / n_a))
                    for i in range(n_a + 1)
                ]
                # Tapered outer face normal shifts y slightly with x
                slope_y = side * (hw1_out - hw0_out) / (X_BOT - X_TOP)
                v_pts = [(ax_mid + dx, y_out + dx * slope_y, zz) for dx, zz in pts]
                if side < 0:
                    v_pts.reverse()
                mesh.add(v_pts, [tuple(range(len(v_pts)))], vault_dark)

    # Bottom stone abutment piers flanking the foot of flight 10
    for side in (-1, 1):
        add_cheek_block(mesh, side, X_BOT, X_BOT + 1.8, half_width(X_BOT), half_width(X_BOT),
                        CHEEK_W + 0.4, Z_BOT - SKIRT_DEPTH, Z_BOT + 1.45, coping_mat)

    # 4. Primorsky Boulevard terrace + Duc de Richelieu Monument at the top
    build_richelieu(mesh, lod, paving, coping_mat, pink_granite, bronze, sub_wall)


if __name__ == "__main__":
    export("potemkin-stairs", SIZE, build, grade=(0.0, 0.0))
