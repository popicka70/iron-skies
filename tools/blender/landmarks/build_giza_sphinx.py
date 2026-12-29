"""Great Sphinx of Giza — mid-1944 (spec 0025, egypt-delta-1944).

Organically sculpted anatomical & geologically stratified colour-only PBR model
(zero textures, <= 0.43 linear RGB, verified outward normals on every loft)
anchored to way/540058405:
  * Exact 39-vertex U-shaped sunken limestone quarry floor (SPHINX_RING) grounded
    to the real sloping Giza GLO-90 escarpment (+0.62 m W -> -6.15 m E) with -14 m
    bedrock skirt and stepped western quarry rock ledges.
  * Solid outward-normal reclining lion torso (22 longitudinal stations x 20 radial
    segments at LOD0) with anatomical haunches, tapered waist, broad muscular
    shoulders & chest seamlessly rising into the neck, carved horizontal Member II
    Mokattam sedimentary wind-erosion ripples, curled feline tail on right haunch,
    and tight stepped Roman/ancient masonry repair veneer hugging the lower flanks.
  * Authentic long, low rectangular-rounded masonry-clad lion forepaws with softly
    rounded front masonry knuckle lobes (zero spikes), sandstone sanctuary court,
    and arched lunette-topped rose-granite Dream Stele of Thutmose IV.
  * Iconic royal Pharaonic head & broad flat-topped trapezoidal Nemes headdress:
    thick carved limestone neck, crisp wide flaring trapezoidal Nemes wings with
    subtle weathered horizontal pleat shading, draped chest lappets resting flush
    on the lion's chest, rear gathered queue resting on the back, and a sculpted
    regal Pharaoh face (brow ridge, uraeus, gentle shaded eye orbits, cheekbones,
    authentic broken nose bridge, sculpted lips, jaw & chin, royal ears).

Anchor: way/540058405, 86.068 x 21.673 m envelope, bearing 71.5333 deg
(+X = ENE head/paws, -X = WSW rump/tail). GRADE at (-42.5, 0.0) (29.04 m MSL).
"""

import math
import sys
from pathlib import Path

from mathutils import Vector
from mathutils.geometry import tessellate_polygon

sys.path.insert(0, str(Path(__file__).resolve().parent))
from egypt_dem import egypt_terrain_z  # noqa: E402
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


def _extrude_sloped_ring(m, ring, tz, z_bot, mat):
    """Extrude SPHINX_RING cleanly conforming to the sloping eastern Giza terrain."""
    n = len(ring)
    tris = tessellate_polygon([[Vector((x, y, 0.0)) for x, y in ring]])
    top_zs = []
    for x, y in ring:
        # Quarry floor sits near Z_FLOOR (-2.2 m) under the statue body, stepping down
        # smoothly at the far east paw tips (x > 25) to meet the -5.5 m eastern terrain.
        z_local = Z_FLOOR + 0.12 if x < 18.0 else max(tz(x, y) - 0.15, Z_FLOOR - 1.45)
        top_zs.append(z_local)
    verts = [(x, y, z_bot) for x, y in ring] + [(x, y, z) for (x, y), z in zip(ring, top_zs)]
    faces = [(c, b, a) for a, b, c in tris]
    faces.extend((n + a, n + b, n + c) for a, b, c in tris)
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, n + j, n + i))
    m.add(verts, faces, mat)


def _sphinx_materials(pal):
    """Sunlit Mokattam Formation limestone strata palette (<= 0.43 linear RGB)."""
    strata = (
        material("Sphinx sunlit caprock 0", (0.428, 0.368, 0.252), 0.91),
        material("Sphinx warm limestone 1", (0.404, 0.342, 0.230), 0.92),
        material("Sphinx honey marl 2", (0.376, 0.314, 0.206), 0.93),
        material("Sphinx ochre bed 3", (0.342, 0.280, 0.180), 0.94),
        material("Sphinx shaded marl 4", (0.304, 0.244, 0.154), 0.95),
        material("Sphinx recessed cleft 5", (0.252, 0.198, 0.122), 0.96),
    )
    repair = (
        material("Sphinx Roman repair 0", (0.418, 0.360, 0.248), 0.92),
        material("Sphinx Roman repair 1", (0.392, 0.334, 0.226), 0.93),
        material("Sphinx Roman repair 2", (0.362, 0.304, 0.202), 0.94),
    )
    return strata, repair


def _strata_mat(strata, x, y, z, nz=0.0):
    """Subtle Mokattam horizontal geological strata + 3D weathering."""
    h = z - Z_FLOOR
    if h > 10.6:
        # Harder paler Member III limestone forming the royal head
        t = 0.08 + 0.26 * fbm3(x, y, z, 6.5, 11.0) + (0.14 if nz < -0.25 else 0.0)
        return pick_ramp(strata, clamp(t, 0.02, 0.62))
    # Member II horizontal wind-eroded limestone/marl strata on the torso
    bed = 0.5 + 0.5 * math.sin(h * 2.25 + 0.65 * vnoise3(x, y, z, 11.0, 3.0))
    w = fbm3(x, y, z, 10.0, 19.0)
    t = 0.12 + 0.34 * bed + 0.28 * w + (0.14 if nz < -0.2 else 0.0)
    return pick_ramp(strata, clamp(t, 0.02, 0.88))


def _build_lion_body(m, strata, repair, lod):
    """Solid outward-normal anatomical reclining lion torso with sedimentary ripples."""
    # Longitudinal stations: (x, half_w_base, half_w_top, h_crest)
    # Authentic Great Sphinx proportions: rounded rear haunches (-38..-16), narrowed
    # feline waist (-12..+4), tall muscular lion shoulders & sloping chest (+8..+24.5).
    stations_hi = (
        (-39.2, 2.2, 1.0, 2.6),
        (-37.4, 5.4, 3.6, 5.4),
        (-34.2, 7.6, 5.2, 7.4),
        (-30.0, 8.6, 5.8, 8.5),
        (-25.2, 8.8, 6.0, 9.0),
        (-20.0, 8.5, 5.8, 9.1),
        (-15.0, 7.6, 5.1, 8.9),
        (-10.5, 6.1, 4.3, 8.6),
        (-6.0,  5.7, 4.1, 8.7),
        (-1.0,  5.8, 4.2, 9.0),
        (4.0,   6.2, 4.5, 9.6),
        (8.5,   7.1, 5.2, 10.3),
        (12.8,  7.9, 5.8, 10.8),
        (16.2,  8.0, 6.0, 10.9),
        (19.2,  7.4, 5.3, 10.2),
        (21.6,  6.5, 4.3, 8.4),
        (23.6,  5.4, 3.2, 6.0),
        (25.0,  4.0, 2.0, 3.4),
    )
    stations = stations_hi if lod == 0 else (stations_hi[::2] if lod == 1 else stations_hi[::4])
    n_arc = (18, 10, 6)[lod]

    rings = []
    for x, hw_b, hw_t, h_crest in stations:
        ring = []
        # Cross-section arch from -Y ground over dorsal spine to +Y ground
        for k in range(n_arc + 1):
            th = math.pi * k / n_arc
            s = math.sin(th)
            c = math.cos(th)
            h_rel = (s ** 0.74) * h_crest
            z = Z_FLOOR - 0.15 + h_rel
            hw = hw_b * (1.0 - (s ** 1.35) * (1.0 - hw_t / max(hw_b, 0.1)))
            # Subtle Member II horizontal wind-erosion ripples on mid flanks
            if lod < 2 and 1.8 < h_rel < h_crest - 1.0:
                flute = 0.22 * math.sin(h_rel * 2.4) + 0.10 * math.sin(h_rel * 5.2 + 0.8)
                erode = (0.35 + 0.65 * vnoise3(x, c * hw, z, 8.5, 7.0)) * (1.0 - abs(s - 0.50) * 1.45)
                hw = max(0.8, hw - max(0.0, erode) * (0.22 + flute))
            ring.append((x, -c * hw, z))
        ring.append((x, 0.0, Z_FLOOR - 1.2))
        rings.append(ring)

    add_loft_grid(
        m, rings,
        lambda iz, iu, x, y, z, nx, ny, nz: _strata_mat(strata, x, y, z, nz),
        closed_u=True, cap_bottom=True, cap_top=True, smooth=True, auto_outward=True,
    )

    # Curled feline tail wrapping gracefully around right rear haunch (-Y side)
    if lod < 2:
        tail_pts = (
            (-36.2, -3.2, 2.4, 1.35),
            (-37.2, -6.5, 2.1, 1.25),
            (-33.4, -8.8, 2.0, 1.20),
            (-26.0, -9.1, 1.9, 1.12),
            (-18.2, -8.5, 2.0, 1.02),
            (-14.2, -7.7, 2.6, 0.85),
        )
        n_t = 8 if lod == 0 else 5
        t_rings = [
            [(tx, ty + tr * math.cos(math.tau * k / n_t),
              Z_FLOOR + th + tr * 0.76 * math.sin(math.tau * k / n_t))
             for k in range(n_t)]
            for tx, ty, th, tr in tail_pts
        ]
        add_loft_grid(m, t_rings, lambda *a: strata[2], closed_u=True,
                      cap_bottom=True, cap_top=True, smooth=True, auto_outward=True)

    # Subtle weathered ancient/Roman limestone repair casing hugging lower flanks smoothly
    if lod < 2:
        n_courses = 3 if lod == 0 else 2
        for side in (-1.0, 1.0):
            for c_i in range(n_courses):
                zc = Z_FLOOR - 0.1 + c_i * 0.78
                # Continuous lower flank masonry veneer tapering seamlessly into haunch & ribs
                m.block(-16.0, side * (6.8 - c_i * 0.25), zc, 34.0 - c_i * 1.6, 1.5, 0.80,
                        repair[c_i % len(repair)], top=(32.8 - c_i * 1.6, 1.15))


def _build_forepaws_and_stele(m, pal, strata, repair, lod):
    """Authentic low masonry-clad lion forepaws with softly rounded toes & Dream Stele."""
    for side in (-1.0, 1.0):
        py = side * 5.85
        # Massive long low rectangular-rounded masonry-encased lion forelegs blending smoothly
        # back into the muscular shoulders (no abrupt vertical seam on the side flank!)
        leg_stations = (
            (9.5,  1.80, 3.0),
            (13.8, 2.75, 4.4),
            (18.5, 2.80, 4.0),
            (24.0, 2.72, 3.45),
            (30.5, 2.66, 3.20),
            (36.8, 2.70, 3.10),
            (40.2, 2.76, 2.85),
            (41.9, 2.45, 2.20),
            (42.8, 1.65, 1.25),
        )
        n_arc = (14, 8, 5)[lod]
        p_rings = []
        for lx, hw, lh in leg_stations if lod < 2 else leg_stations[::2]:
            ring = []
            for k in range(n_arc + 1):
                th = math.pi * k / n_arc
                s = math.sin(th)
                c = math.cos(th)
                # Superellipse cross-section: flat weathered top & gently battered masonry sides
                z = Z_FLOOR - 1.2 + (s ** 0.55) * (lh + 1.15)
                y = py - c * hw * (1.0 - 0.10 * (s ** 2.0))
                ring.append((lx, y, z))
            ring.append((lx, py, Z_FLOOR - 2.2))
            p_rings.append(ring)

        def paw_mat(iz, iu, x, y, z, nx, ny, nz):
            idx = int(clamp(
                0.15 + 0.72 * hash01(math.floor(x * 0.42) * 13.1 + math.floor(z * 1.2) * 7.7),
                0.0, 0.99,
            ) * len(repair))
            return repair[idx]

        add_loft_grid(m, p_rings, paw_mat, closed_u=True, cap_bottom=True, cap_top=True,
                      smooth=False, auto_outward=True)

        # Subtle low rounded horizontal masonry toe knuckles protruding slightly at paw front
        if lod == 0:
            for ti, ty_off in enumerate((-1.55, -0.52, 0.52, 1.55)):
                toe_len = 1.95 if abs(ty_off) < 1.0 else 1.55
                toe_h = 1.75 if abs(ty_off) < 1.0 else 1.50
                m.block(
                    41.3 + toe_len * 0.35, py + ty_off, Z_FLOOR - 1.1,
                    toe_len, 0.92, toe_h + 1.0,
                    repair[ti % len(repair)], top=(toe_len * 0.65, 0.72),
                )

    # Sanctuary court sandstone paving & stepped altar plinth between the forepaws
    m.block(29.5, 0.0, Z_FLOOR - 1.6, 14.0, 6.2, 1.85, pal["plateau"])
    if lod < 2:
        m.block(25.3, 0.0, Z_FLOOR + 0.20, 2.8, 4.4, 0.48, repair[0])

    # Rose-granite Dream Stele of Thutmose IV (rounded lunette top against chest)
    sx = 25.0
    m.block(sx, 0.0, Z_FLOOR + 0.60, 0.78, 2.15, 2.85, pal["granite"][1], top=(0.72, 2.10))
    if lod < 2:
        n_lun = 8 if lod == 0 else 5
        l_pts = [
            (sx - 0.36, 1.05 * math.cos(math.pi * k / n_lun),
             Z_FLOOR + 3.45 + 0.72 * math.sin(math.pi * k / n_lun))
            for k in range(n_lun + 1)
        ]
        l_pts_f = [(sx + 0.36, py, pz) for _, py, pz in l_pts]
        m.prism(l_pts, l_pts_f, pal["granite"][0])


def _build_pharaonic_head_and_nemes(m, pal, strata, lod):
    """Sculpted royal Pharaonic head & iconic wide flat-topped trapezoidal Nemes headdress."""
    z_shldr = Z_FLOOR + 8.6   # +6.4 m (anchored deep inside lion shoulders)
    z_chin = Z_FLOOR + 11.8   # +9.6 m
    z_brow = Z_FLOOR + 16.4   # +14.2 m
    z_top = Z_FLOOR + 20.2    # +18.0 m (exact historical 20.2 m height above quarry floor)

    # 1. Thick wind-eroded Mokattam limestone neck rising seamlessly out of lion shoulders
    neck_st = (
        (z_shldr - 1.2, 15.2, 5.4, 5.2),
        (z_shldr + 1.0, 15.2, 4.4, 4.2),
        (z_shldr + 3.2, 15.4, 3.8, 3.6),
        (z_shldr + 5.2, 15.6, 4.0, 3.9),
    )
    ns = (16, 10, 6)[lod]
    n_rings = [
        [(nx_c + rx * math.cos(math.tau * k / ns), ry * math.sin(math.tau * k / ns), nz)
         for k in range(ns)]
        for nz, nx_c, rx, ry in neck_st
    ]
    add_loft_grid(m, n_rings, lambda iz, iu, x, y, z, *n: _strata_mat(strata, x, y, z, n[2]),
                  closed_u=True, cap_bottom=True, cap_top=True, smooth=True, auto_outward=True)

    # 2. Iconic wide flat-topped trapezoidal Pharaonic Nemes Headdress
    #    Historical shape: crisp wide flat-topped crown arching over temples,
    #    flaring boldly OUTWARD into wide trapezoidal wing tips (~13.2 m total span!)
    #    just below ear/cheek level, then cutting cleanly inward back to the neck.
    nemes_st = (
        (z_shldr + 2.5, 14.8, 4.6, 5.2, 0.95),  # Lower wing taper above shoulders
        (z_shldr + 3.8, 14.6, 4.9, 6.65, 0.95), # Broadest flaring trapezoidal Nemes wings!
        (z_shldr + 5.6, 14.8, 5.0, 6.50, 0.94), # Wide mid-wing flanks
        (z_shldr + 7.4, 15.0, 4.9, 5.85, 0.92), # Upper angled wing shoulders
        (z_shldr + 9.0, 15.3, 4.6, 4.85, 0.90), # High temple bevel
        (z_top - 1.15,  15.5, 4.1, 3.95, 0.88), # Broad flat-ish royal crown brow
        (z_top - 0.30,  15.6, 3.3, 3.20, 0.86), # Crown upper edge
        (z_top,         15.6, 2.3, 2.25, 0.85), # Flat crown plateau
    )
    ns_n = (24, 12, 8)[lod]
    nemes_rings = []
    for nz, x_c, rx, ry, back_pull in nemes_st if lod < 2 else nemes_st[::2]:
        ring = []
        for k in range(ns_n):
            a = math.tau * k / ns_n
            ca, sa = math.cos(a), math.sin(a)
            # Slightly squared front temple plane & sharp flaring wing silhouette
            sq = 1.0 / ((abs(ca) ** 2.6 + abs(sa) ** 2.6) ** (1.0 / 2.6))
            blend_sq = 0.72 + 0.28 * sq
            x_rad = rx * (0.72 if ca > 0.0 else back_pull) * blend_sq
            y_rad = ry * blend_sq
            ring.append((x_c + x_rad * ca, y_rad * sa, nz))
        nemes_rings.append(ring)

    def nemes_mat(iz, iu, x, y, z, nx, ny, nz):
        # Subtle warm weathered Nemes pleat bands (gentle 1-step contrast, never harsh stripes)
        if lod == 0 and abs(ny) > 0.42 and z < z_top - 1.3:
            pleat = int(math.floor((z - z_shldr) * 1.45)) % 2
            return strata[0] if pleat == 0 else strata[1]
        return _strata_mat(strata, x, y, z, nz)

    add_loft_grid(m, nemes_rings, nemes_mat, closed_u=True, cap_bottom=True, cap_top=True,
                  smooth=True, auto_outward=True)

    # Front Nemes chest lappets: FLAT, broad, gently tapered cloth panels hugging flush
    # against the upper chest directly below the wide Nemes wings (NOT round tubes!).
    if lod < 2:
        for side in (-1.0, 1.0):
            lap_st = (
                (z_shldr + 4.3, 17.5, side * 4.5, 0.75, 1.65),
                (z_shldr + 2.4, 18.2, side * 4.2, 0.70, 1.55),
                (z_shldr + 0.6, 18.9, side * 3.9, 0.65, 1.40),
                (z_shldr - 1.1, 19.4, side * 3.6, 0.50, 1.15),
            )
            lr = [
                [(lx + rx * math.cos(math.tau * k / 10),
                  ly + ry * math.sin(math.tau * k / 10), lz)
                 for k in range(10)]
                for lz, lx, ly, rx, ry in lap_st
            ]
            add_loft_grid(m, lr, lambda iz, *a: strata[0 if iz % 2 == 0 else 1],
                          closed_u=True, cap_bottom=True, cap_top=True, smooth=True, auto_outward=True)

        # Rear Nemes gathered cloth queue/pigtail resting flush on lion's upper back
        q_st = (
            (z_shldr + 4.8, 10.6, 1.8, 1.7),
            (z_shldr + 2.8, 10.1, 1.5, 1.4),
            (z_shldr + 0.8, 9.5, 1.3, 1.15),
            (z_shldr - 0.6, 9.0, 1.1, 1.0),
        )
        qr = [
            [(qx + rx * math.cos(math.tau * k / 8), ry * math.sin(math.tau * k / 8), qz)
             for k in range(8)]
            for qz, qx, rx, ry in q_st
        ]
        add_loft_grid(m, qr, lambda *a: strata[1], closed_u=True, cap_bottom=True, cap_top=True,
                      smooth=True, auto_outward=True)

    # 3. Sculpted Regal Pharaonic Face (+X ENE)
    #    Serene broad royal face with balanced brow, high cheekbones, flat broken nose bridge,
    #    carved mouth/lips, and broad royal jaw (no overhanging visor brow!).
    face_st = (
        (z_chin - 0.2, 18.2, 1.55, 1.75),  # Broad squared royal chin & beard scar
        (z_chin + 0.8, 19.0, 1.85, 2.35),  # Jawline & lower lip
        (z_chin + 1.7, 19.4, 1.90, 2.65),  # Broad sculpted royal mouth / lips
        (z_chin + 2.6, 19.3, 1.85, 2.90),  # Full cheekbones & philtrum
        (z_chin + 3.5, 19.3, 1.85, 3.00),  # High cheekbones & broken nose base
        (z_chin + 4.3, 19.1, 1.78, 2.90),  # Gently recessed eye orbits
        (z_brow + 0.2, 19.4, 1.85, 2.85),  # Clean royal brow ridge (flush, not visor!)
        (z_brow + 1.1, 19.3, 1.80, 2.75),  # Forehead & Nemes headband
        (z_brow + 2.0, 18.5, 1.70, 2.40),  # Smooth crown transition
    )
    nf = (16, 10, 6)[lod]
    f_rings = []
    for fz, fx_c, frx, fry in face_st if lod < 2 else face_st[::2]:
        ring = []
        for k in range(nf):
            a = math.tau * k / nf
            ca, sa = math.cos(a), math.sin(a)
            x_off = frx * ca
            # Subtle sculpted eye orbits (shallow anatomical hollow)
            if lod < 2 and abs(fz - (z_chin + 4.3)) < 0.50 and ca > 0.35 and 0.25 < abs(sa) < 0.72:
                x_off -= 0.26 * ca
            # Authentic flat broken nose cavity in center face
            if lod < 2 and (z_chin + 2.5) < fz < (z_chin + 4.2) and ca > 0.78 and abs(sa) < 0.24:
                x_off -= 0.20
            ring.append((fx_c + x_off, fry * sa, fz))
        f_rings.append(ring)

    def face_mat(iz, iu, x, y, z, nx, ny, nz):
        if abs(z - (z_chin + 4.25)) < 0.45 and x > 19.5 and 0.55 < abs(y) < 1.85:
            return strata[2]
        if abs(z - (z_chin + 1.7)) < 0.30 and x > 19.9 and abs(y) < 1.15:
            return strata[2]
        return strata[0] if nz > -0.15 else strata[1]

    add_loft_grid(m, f_rings, face_mat, closed_u=True, cap_bottom=True, cap_top=True,
                  smooth=True, auto_outward=True)

    # Raised royal headband, broken Uraeus cobra crest & royal ears
    if lod == 0:
        m.block(20.1, 0.0, z_brow + 0.65, 0.58, 0.56, 1.15, strata[0], top=(0.42, 0.40))
        for side in (-1.0, 1.0):
            m.block(17.9, side * 3.15, z_chin + 2.6, 1.05, 0.62, 2.25, strata[1], top=(0.88, 0.50))
        m.block(15.6, 0.0, z_top - 0.16, 1.4, 1.4, 0.22, pal["recess"])


def build(m, lod):
    pal = egypt_palette()
    strata, repair = _sphinx_materials(pal)
    tz = egypt_terrain_z("giza-sphinx")

    # 1. Exact 39-vertex U-shaped limestone quarry floor conforming to Giza GLO-90 slope
    _extrude_sloped_ring(m, SPHINX_RING, tz, BASE_Z, pal["sand"][1])

    # Stepped western Mokattam bedrock quarry ledges framing the rear haunches
    m.block(-30.5, 0.0, Z_FLOOR - 1.2, 25.0, 20.4, 3.6, strata[2], top=(23.2, 18.8))
    if lod < 2:
        m.block(-36.5, 0.0, Z_FLOOR + 2.2, 12.0, 16.4, 0.85, strata[1], top=(10.5, 14.4))

    # 2. Solid anatomically sculpted reclining lion body + curled tail + Roman flank masonry
    _build_lion_body(m, strata, repair, lod)

    # 3. Authentic low masonry-clad lion forepaws + Dream Stele of Thutmose IV
    _build_forepaws_and_stele(m, pal, strata, repair, lod)

    # 4. Sculpted royal Pharaonic head & broad trapezoidal Nemes headdress
    _build_pharaonic_head_and_nemes(m, pal, strata, lod)


if __name__ == "__main__":
    export("giza-sphinx", SIZE, build, grade=GRADE)
