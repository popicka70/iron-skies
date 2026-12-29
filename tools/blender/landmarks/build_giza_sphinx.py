"""Great Sphinx of Giza — mid-1944 (spec 0025, egypt-delta-1944).

Organically sculpted anatomical & geologically stratified colour-only PBR model
(zero textures, <= 0.43 linear RGB) anchored to way/540058405:
  * Exact 39-vertex U-shaped sunken limestone quarry floor (SPHINX_RING) with
    stepped Mokattam bedrock cliff walls on the western rim and -14 m skirt.
  * Smoothly lofted reclining lion body (26 longitudinal stations x 20 radial
    segments at LOD0) with realistic anatomical haunches, tapered waist, broad
    muscular shoulders, sloping chest, curled feline tail wrapping the right
    haunch, and carved horizontal Member II sedimentary wind-erosion flutes.
  * Stepped coursed ancient/Roman limestone masonry restoration veneer hugging
    the lower flanks, haunches, and extended forepaws.
  * Extended sculpted forepaws with arched feline toe pads & claws, paved inner
    sanctuary court, and rose-granite lunette-topped Dream Stele of Thutmose IV
    on a stepped altar plinth.
  * Sculpted royal Pharaonic head & flaring pleated Nemes headdress: narrow
    eroded neck, broad trapezoidal Nemes wings with carved horizontal pleat
    bands, draped front lappets, rear gathered queue/pigtail, sculpted brow &
    uraeus ridge, deep-set eye orbits, high cheekbones, authentic broken nose
    cavity, royal lips, chin scar, and flattened crown head-socket.

Anchor: way/540058405, 86.068 x 21.673 m envelope, bearing 71.5333 deg
(+X = ENE head/paws, -X = WSW rump/tail). GRADE at (-42.5, 0.0) (29.04 m MSL).
"""

import math
import sys
from pathlib import Path

from mathutils import Vector
from mathutils.geometry import tessellate_polygon

sys.path.insert(0, str(Path(__file__).resolve().parent))
from egypt_pyramids import (  # noqa: E402
    add_loft_grid,
    clamp,
    egypt_palette,
    fbm3,
    hash01,
    pick_ramp,
    vnoise3,
)
from landmark_mesh import export, material  # noqa: E402

SIZE = (86.068, 21.673)
GRADE = (-42.5, 0.0)
BASE_Z = -14.0
Z_FLOOR = -2.2  # Quarry floor; crown apex reaches Z_FLOOR + 20.2 = +18.0 m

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
    n = len(ring)
    tris = tessellate_polygon([[Vector((x, y, 0.0)) for x, y in ring]])
    verts = [(x, y, z_bot) for x, y in ring] + [(x, y, z_top) for x, y in ring]
    faces = [(c, b, a) for a, b, c in tris]
    faces.extend((n + a, n + b, n + c) for a, b, c in tris)
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, n + j, n + i))
    m.add(verts, faces, mat)


def _sphinx_materials(pal):
    """Mokattam Formation sedimentary strata palette (Member I/II/III, <= 0.42 linear)."""
    strata = (
        material("Sphinx caprock cream-buff 0", (0.405, 0.328, 0.205), 0.92),
        material("Sphinx sunlit limestone 1", (0.372, 0.296, 0.180), 0.93),
        material("Sphinx warm amber marl 2", (0.335, 0.260, 0.154), 0.94),
        material("Sphinx eroded ochre bed 3", (0.292, 0.222, 0.128), 0.95),
        material("Sphinx recessed marl flute 4", (0.242, 0.180, 0.102), 0.96),
        material("Sphinx deep shadow cleft 5", (0.182, 0.134, 0.074), 0.97),
    )
    repair = (
        material("Sphinx Roman repair stone 0", (0.390, 0.322, 0.208), 0.92),
        material("Sphinx Roman repair stone 1", (0.352, 0.285, 0.180), 0.93),
        material("Sphinx Roman repair stone 2", (0.312, 0.248, 0.154), 0.94),
    )
    return strata, repair


def _strata_mat(strata, x, y, z, nz=0.0):
    """Realistic Mokattam horizontal geological bedding bands + 3D weathering."""
    h = z - Z_FLOOR
    # Member III harder pale limestone forms the head (h > 10.5 m)
    if h > 10.5:
        head_base = 0.18 + 0.30 * fbm3(x, y, z, 6.0, 11.0)
        return pick_ramp(strata, clamp(head_base + (0.14 if nz < -0.25 else 0.0), 0.02, 0.85))
    # Member II softer alternating marl/limestone strata across the torso (2..10.5 m)
    bed = 0.5 + 0.5 * math.sin(h * 2.45 + 0.7 * vnoise3(x, y, z, 11.0, 3.0))
    bed2 = 0.5 + 0.5 * math.sin(h * 5.8 + 1.4)
    w = fbm3(x, y, z, 10.0, 19.0)
    t = 0.16 + 0.36 * bed + 0.16 * bed2 + 0.26 * w + (0.16 if nz < -0.2 else 0.0)
    return pick_ramp(strata, clamp(t, 0.02, 0.98))


def _build_lion_body(m, strata, repair, lod):
    """Lofted anatomical reclining lion torso with sedimentary wind-erosion grooves."""
    # Longitudinal stations: (x, half_w_base, half_w_top, z_crest, shoulder_lift)
    # Anatomical profile: rounded rump (-40..-26), folded hind thighs (-28..-14),
    # waisted ribcage (-12..+4), muscular broad shoulders (+6..+19), sloping chest (+20..+24.5)
    stations_hi = (
        (-39.6, 2.2, 1.0, 2.2),
        (-38.0, 5.2, 3.4, 4.8),
        (-35.2, 7.4, 5.0, 6.8),
        (-31.5, 8.4, 5.6, 7.8),
        (-26.8, 8.6, 5.8, 8.3),
        (-21.5, 8.3, 5.6, 8.4),
        (-16.0, 7.6, 5.0, 8.2),
        (-11.5, 6.0, 4.2, 7.9),
        (-7.0,  5.6, 4.0, 8.0),
        (-2.0,  5.7, 4.1, 8.3),
        (3.0,   6.0, 4.4, 8.8),
        (7.5,   6.8, 5.0, 9.5),
        (11.5,  7.6, 5.6, 10.0),
        (15.2,  7.8, 5.8, 10.1),
        (18.5,  7.2, 5.2, 9.4),
        (21.2,  6.2, 4.0, 7.4),
        (23.2,  5.0, 2.8, 5.0),
        (24.4,  3.8, 1.8, 2.6),
    )
    stations = stations_hi if lod == 0 else (stations_hi[::2] if lod == 1 else stations_hi[::4])
    n_arc = (16, 10, 6)[lod]

    rings = []
    for x, hw_b, hw_t, h_crest in stations:
        ring = []
        # Arch cross-section from -Y ground over back crest to +Y ground (closed loop with flat base)
        for k in range(n_arc + 1):
            th = math.pi * k / n_arc  # 0 = -Y ground, pi/2 = top crest, pi = +Y ground
            s = math.sin(th)
            c = math.cos(th)
            # Organic feline back flattening & flank fullness
            h_rel = (s ** 0.78) * h_crest
            z = Z_FLOOR + 0.05 + h_rel
            # Width tapers smoothly from broad haunch base toward rounded dorsal ridge
            hw = hw_b * (1.0 - (s ** 1.35) * (1.0 - hw_t / max(hw_b, 0.1)))
            # Authentic Member II wind-erosion horizontal undercut flutes along the mid-flanks
            if lod < 2 and 1.8 < h_rel < h_crest - 0.9:
                flute = 0.24 * math.sin(h_rel * 2.55) + 0.12 * math.sin(h_rel * 5.8 + 0.9)
                erode = (0.35 + 0.65 * vnoise3(x, c * hw, z, 8.0, 7.0)) * (1.0 - abs(s - 0.52) * 1.4)
                hw = max(0.6, hw - max(0.0, erode) * (0.28 + flute))
            y = -c * hw
            ring.append((x, y, z))
        # Close bottom return cleanly under floor
        ring.append((x, 0.0, Z_FLOOR - 0.35))
        rings.append(ring)

    def body_mat(iz, iu, x, y, z, nx, ny, nz):
        return _strata_mat(strata, x, y, z, nz)

    add_loft_grid(m, rings, body_mat, closed_u=True, cap_bottom=True, cap_top=True, smooth=True)

    # Curled feline tail wrapping gracefully around right rear haunch (-Y side)
    if lod < 2:
        tail_pts = (
            (-36.5, -2.5, 2.2, 1.4),
            (-37.8, -6.2, 2.0, 1.3),
            (-34.0, -8.8, 1.9, 1.25),
            (-26.5, -9.2, 1.8, 1.15),
            (-18.5, -8.6, 1.9, 1.05),
            (-14.5, -7.8, 2.5, 0.90),
        )
        n_t = 8 if lod == 0 else 5
        t_rings = []
        for tx, ty, th, tr in tail_pts:
            t_rings.append([
                (tx, ty + tr * math.cos(math.tau * k / n_t),
                 Z_FLOOR + th + tr * 0.78 * math.sin(math.tau * k / n_t))
                for k in range(n_t)
            ])
        add_loft_grid(m, t_rings, lambda *a: strata[2], closed_u=True,
                      cap_bottom=True, cap_top=True, smooth=True)

    # Stepped Roman/ancient coursed limestone repair masonry hugging lower body flanks
    if lod < 2:
        n_courses = 4 if lod == 0 else 2
        for side in (-1.0, 1.0):
            for c_i in range(n_courses):
                zc = Z_FLOOR + 0.1 + c_i * 0.78
                # Rear haunch repair masonry wall
                w_off = (8.9 - c_i * 0.34)
                m.block(-24.5, side * w_off, zc, 22.0 - c_i * 1.4, 1.35, 0.76,
                        repair[c_i % len(repair)], top=(21.2 - c_i * 1.4, 1.05))
                # Mid-flank stepped masonry casing
                m.block(-3.0, side * (6.1 - c_i * 0.28), zc, 19.5, 1.15, 0.76,
                        repair[(c_i + 1) % len(repair)], top=(19.0, 0.92))


def _build_forepaws_and_stele(m, pal, strata, repair, lod):
    """Extended masonry-repaired lion forepaws with arched feline toes & Dream Stele."""
    for side in (-1.0, 1.0):
        py = side * 5.95
        # Sculpted upper foreleg/elbow blending out of shoulder
        leg_stations = (
            (13.5, 3.0, 5.2),
            (18.0, 2.75, 4.4),
            (23.5, 2.65, 3.5),
            (30.5, 2.55, 3.25),
            (36.5, 2.55, 3.15),
            (39.8, 2.75, 2.95),
            (41.8, 2.45, 2.10),
            (42.8, 1.55, 1.05),
        )
        n_arc = (12, 8, 5)[lod]
        p_rings = []
        for lx, hw, lh in leg_stations if lod < 2 else leg_stations[::2]:
            ring = []
            for k in range(n_arc + 1):
                th = math.pi * k / n_arc
                s = math.sin(th)
                c = math.cos(th)
                # Slightly flattened architectural top with rounded shoulders (masonry veneer)
                z = Z_FLOOR + 0.05 + (s ** 0.65) * lh
                y = py - c * hw * (1.0 - 0.14 * (s ** 2.0))
                ring.append((lx, y, z))
            ring.append((lx, py, Z_FLOOR - 0.3))
            p_rings.append(ring)

        def paw_mat(iz, iu, x, y, z, nx, ny, nz):
            idx = int(clamp(0.2 + 0.7 * hash01(math.floor(x * 0.45) * 13.1 + math.floor(z * 1.3) * 7.7), 0.0, 0.99) * len(repair))
            return repair[idx]

        add_loft_grid(m, p_rings, paw_mat, closed_u=True, cap_bottom=True, cap_top=True, smooth=(lod == 0))

        # Sculpted rounded feline toe digits & shadow clefts at paw tips (x = 40.5..43.0)
        if lod < 2:
            for ti, ty_off in enumerate((-1.65, -0.55, 0.55, 1.65)):
                toe_len = 2.6 if abs(ty_off) < 1.0 else 2.2
                toe_h = 1.65 if abs(ty_off) < 1.0 else 1.40
                toe_w = 0.88
                # Arched toe ridge
                t_st = (
                    (39.8, toe_w * 0.52, toe_h * 1.05),
                    (39.8 + toe_len * 0.55, toe_w * 0.50, toe_h * 0.92),
                    (39.8 + toe_len, toe_w * 0.38, toe_h * 0.45),
                )
                trings = []
                nt = 8 if lod == 0 else 5
                for tx, tw, th in t_st:
                    r = []
                    for k in range(nt + 1):
                        ang = math.pi * k / nt
                        r.append((tx, py + ty_off - math.cos(ang) * tw,
                                  Z_FLOOR + 0.05 + math.sin(ang) * th))
                    r.append((tx, py + ty_off, Z_FLOOR - 0.1))
                    trings.append(r)
                add_loft_grid(m, trings, lambda *a, i=ti: repair[(i + 1) % len(repair)],
                              closed_u=True, cap_bottom=True, cap_top=True, smooth=True)

            # Stepped masonry restoration courses along outer & inner lower paw walls
            if lod == 0:
                for c_i in range(3):
                    zc = Z_FLOOR + 0.1 + c_i * 0.72
                    m.block(30.0, py + side * (2.68 - c_i * 0.16), zc, 21.0, 0.55, 0.68,
                            repair[c_i % len(repair)])

    # Sanctuary court paving & low stepped altar platform between the forepaws
    m.block(29.0, 0.0, Z_FLOOR - 0.2, 13.5, 6.0, 0.42, pal["plateau"])
    if lod < 2:
        m.block(25.2, 0.0, Z_FLOOR + 0.15, 2.8, 4.4, 0.48, repair[0])

    # Rose-granite Dream Stele of Thutmose IV (rounded lunette top)
    sx = 24.85
    m.block(sx, 0.0, Z_FLOOR + 0.55, 0.78, 2.15, 2.85, pal["granite"][1], top=(0.72, 2.10))
    if lod < 2:
        # Rounded arched lunette cap on Dream Stele
        n_lun = 8 if lod == 0 else 5
        l_pts = [
            (sx - 0.36, 1.05 * math.cos(math.pi * k / n_lun),
             Z_FLOOR + 3.40 + 0.72 * math.sin(math.pi * k / n_lun))
            for k in range(n_lun + 1)
        ]
        l_pts_f = [(sx + 0.36, py, pz) for _, py, pz in l_pts]
        m.prism(l_pts, l_pts_f, pal["granite"][0])
        # Subtle recessed carved inscription register on east face
        m.block(sx + 0.35, 0.0, Z_FLOOR + 1.35, 0.12, 1.65, 1.85, pal["granite"][2])


def _build_pharaonic_head_and_nemes(m, pal, strata, lod):
    """Sculpted Pharaonic royal head, pleated flaring Nemes headdress & eroded neck."""
    z_neck0 = Z_FLOOR + 8.6   # +6.4 m
    z_chin = Z_FLOOR + 12.0   # +9.8 m
    z_brow = Z_FLOOR + 16.6   # +14.4 m
    z_top = Z_FLOOR + 20.2    # +18.0 m (exact historical 20.2 m height above quarry floor!)

    # 1. Narrow wind-eroded limestone neck column (distinctive undercut behind Nemes wings)
    neck_st = (
        (z_neck0 - 0.8, 14.6, 4.4, 4.5),
        (z_neck0 + 1.2, 14.8, 3.8, 3.8),
        (z_neck0 + 3.4, 15.1, 3.5, 3.5),
        (z_neck0 + 5.2, 15.4, 3.6, 3.7),
    )
    n_s = (14, 10, 6)[lod]
    n_rings = [
        [(nx_c + rx * math.cos(math.tau * k / n_s),
          ry * math.sin(math.tau * k / n_s), nz)
         for k in range(n_s)]
        for nz, nx_c, rx, ry in neck_st
    ]
    add_loft_grid(m, n_rings, lambda iz, iu, x, y, z, *n: _strata_mat(strata, x, y, z, n[2]),
                  closed_u=True, cap_bottom=True, cap_top=True, smooth=True)

    # 2. Flaring trapezoidal Pharaonic Nemes Headdress (sculpted multi-station dome & wings)
    #    Widest just below cheek level (half_w = 6.9 m -> 13.8 m wide iconic silhouette!),
    #    curving smoothly inward over the temples to the flattened royal crown at z_top (+18.0 m).
    nemes_stations = (
        (z_neck0 + 2.4, 14.8, 4.8, 5.8, 1.0),
        (z_neck0 + 4.2, 14.7, 5.2, 6.85, 0.95),  # Broadest flaring wing point!
        (z_neck0 + 6.0, 14.9, 5.1, 6.55, 0.92),
        (z_neck0 + 7.8, 15.2, 4.8, 5.65, 0.88),
        (z_neck0 + 9.4, 15.4, 4.3, 4.35, 0.85),
        (z_top - 1.1,   15.5, 3.5, 3.30, 0.82),
        (z_top - 0.25,  15.6, 2.5, 2.45, 0.80),
        (z_top,         15.6, 1.7, 1.65, 0.80),
    )
    ns_n = (20, 12, 8)[lod]
    nemes_rings = []
    for nz, x_c, rx, ry, back_pull in nemes_stations if lod < 2 else nemes_stations[::2]:
        ring = []
        for k in range(ns_n):
            a = math.tau * k / ns_n
            ca, sa = math.cos(a), math.sin(a)
            # Flatten front face slightly (ca > 0) so the sculpted face projects cleanly out of Nemes
            x_rad = rx * (0.76 if ca > 0.0 else back_pull)
            # Subtle angular trapezoidal flare on side wings (sa ~ +-1)
            y_rad = ry * (1.0 + 0.06 * abs(sa) * (1.0 - abs(ca)))
            ring.append((x_c + x_rad * ca, y_rad * sa, nz))
        nemes_rings.append(ring)

    def nemes_mat(iz, iu, x, y, z, nx, ny, nz):
        # Authentic subtle horizontal Nemes headdress pleat striping on the side wings
        if lod == 0 and abs(ny) > 0.45 and z < z_top - 1.2:
            pleat = int(math.floor((z - z_neck0) * 1.65)) % 2
            return strata[0] if pleat == 0 else strata[2]
        return _strata_mat(strata, x, y, z, nz)

    add_loft_grid(m, nemes_rings, nemes_mat, closed_u=True, cap_bottom=True, cap_top=True, smooth=True)

    # Front Nemes lappets (the two broad folded cloth panels resting on the upper chest)
    if lod < 2:
        for side in (-1.0, 1.0):
            lap_st = (
                (z_neck0 + 4.4, 17.6, side * 4.7, 1.7, 1.7),
                (z_neck0 + 2.4, 18.2, side * 4.4, 1.6, 1.5),
                (z_neck0 + 0.4, 18.6, side * 4.1, 1.5, 1.35),
                (z_neck0 - 1.2, 19.0, side * 3.8, 1.2, 1.1),
            )
            lr = [
                [(lx + rx * math.cos(math.tau * k / 8),
                  ly + ry * math.sin(math.tau * k / 8), lz)
                 for k in range(8)]
                for lz, lx, ly, rx, ry in lap_st
            ]
            add_loft_grid(m, lr, lambda iz, *a: strata[0 if iz % 2 == 0 else 1],
                          closed_u=True, cap_bottom=True, cap_top=True, smooth=True)

        # Rear Nemes gathered cloth queue / pigtail resting on upper back (-X side of neck)
        q_st = (
            (z_neck0 + 4.6, 10.2, 1.5, 1.6),
            (z_neck0 + 2.4, 9.6, 1.3, 1.3),
            (z_neck0 + 0.5, 8.8, 1.1, 1.05),
        )
        qr = [
            [(qx + rx * math.cos(math.tau * k / 8), ry * math.sin(math.tau * k / 8), qz)
             for k in range(8)]
            for qz, qx, rx, ry in q_st
        ]
        add_loft_grid(m, qr, lambda *a: strata[1], closed_u=True, cap_bottom=True, cap_top=True, smooth=True)

    # 3. Sculpted Royal Pharaonic Face (+X ENE)
    #    Multi-station facial profile: chin -> lips -> broken nose cavity -> cheekbones & eye orbits -> brow -> headband
    face_st = (
        (z_chin - 0.2, 18.2, 1.4, 1.5),  # Chin & broken beard scar
        (z_chin + 0.9, 19.6, 1.8, 2.2),  # Jaw & lower lip
        (z_chin + 1.8, 19.9, 1.9, 2.5),  # Broad royal mouth / lips
        (z_chin + 2.7, 19.6, 1.8, 2.8),  # Philtrum & cheeks
        (z_chin + 3.6, 19.5, 1.7, 2.9),  # Cheekbones & broken nose base
        (z_chin + 4.4, 19.3, 1.6, 2.8),  # Recessed weathered eye orbits
        (z_brow + 0.4, 20.1, 1.9, 2.7),  # Prominent royal brow ridge
        (z_brow + 1.3, 19.7, 1.8, 2.5),  # Forehead & Nemes headband
        (z_brow + 2.1, 18.8, 1.6, 2.1),  # Crown transition
    )
    nf = (14, 10, 6)[lod]
    f_rings = []
    for fz, fx_c, frx, fry in face_st if lod < 2 else face_st[::2]:
        ring = []
        for k in range(nf):
            a = math.tau * k / nf
            ca, sa = math.cos(a), math.sin(a)
            # Only sculpt the front face arc; back anchors cleanly inside the Nemes volume
            x_off = frx * ca
            # Carve realistic orbital eye recesses (at z ~ z_chin+4.4, y ~ +-1.25)
            if lod < 2 and abs(fz - (z_chin + 4.4)) < 0.6 and ca > 0.35 and 0.22 < abs(sa) < 0.72:
                x_off -= 0.45 * ca
            # Carve authentic flat broken nose cavity at centre (ca > 0.82, |sa| < 0.28)
            if lod < 2 and (z_chin + 2.6) < fz < (z_chin + 4.3) and ca > 0.78 and abs(sa) < 0.30:
                x_off -= 0.38
            ring.append((fx_c + x_off, fry * sa, fz))
        f_rings.append(ring)

    def face_mat(iz, iu, x, y, z, nx, ny, nz):
        # Deeply shadowed eye sockets & broken nose scar read cleanly from aerial & eye views
        if abs(z - (z_chin + 4.35)) < 0.52 and x > 19.5 and 0.55 < abs(y) < 1.95:
            return strata[4]
        if (z_chin + 2.7) < z < (z_chin + 4.1) and x > 19.8 and abs(y) < 0.65:
            return strata[3]
        return strata[0] if nz > 0.1 else strata[1]

    add_loft_grid(m, f_rings, face_mat, closed_u=True, cap_bottom=True, cap_top=True, smooth=True)

    # Raised royal headband & broken Uraeus cobra crest on centre forehead + sculpted ears
    if lod == 0:
        m.block(20.6, 0.0, z_brow + 0.8, 0.85, 0.68, 1.35, strata[0], top=(0.55, 0.48))
        # Sculpted royal ears emerging at the Nemes temples
        for side in (-1.0, 1.0):
            m.block(17.9, side * 3.15, z_chin + 2.8, 1.15, 0.65, 2.25, strata[1], top=(0.95, 0.52))
        # Authentic square carved crown socket recess atop the flattened head
        m.block(15.6, 0.0, z_top - 0.18, 1.4, 1.4, 0.22, pal["recess"])


def build(m, lod):
    pal = egypt_palette()
    strata, repair = _sphinx_materials(pal)

    # 1. Exact 39-vertex U-shaped limestone quarry floor & battered -14 m plinth
    _extrude_ring(m, SPHINX_RING, BASE_Z, Z_FLOOR + 0.15, pal["plateau"])

    # Stepped western bedrock quarry cliff walls framing the rear haunches (matches +0.6 m W DEM)
    m.block(-30.0, 0.0, Z_FLOOR, 25.5, 20.6, 2.9, strata[2], top=(23.8, 19.2))
    if lod < 2:
        m.block(-36.5, 0.0, Z_FLOOR + 2.6, 12.0, 16.5, 0.85, strata[1], top=(10.5, 14.5))

    # 2. Anatomically sculpted reclining lion body + curled tail + Roman flank masonry
    _build_lion_body(m, strata, repair, lod)

    # 3. Extended sculpted forepaws with feline toes + Dream Stele of Thutmose IV
    _build_forepaws_and_stele(m, pal, strata, repair, lod)

    # 4. Sculpted Pharaonic royal head, pleated flaring Nemes headdress & eroded neck
    _build_pharaonic_head_and_nemes(m, pal, strata, lod)


if __name__ == "__main__":
    export("giza-sphinx", SIZE, build, grade=GRADE)
