"""Round Tower (Pyorea torni), Vyborg — mid-June 1944 (spec 0010 R29 companion).

Anchor: way/86924608 (building=yes, Round Tower) in the pinned north-western
federal district extract (northwestern-fed-district-261204.osm.pbf).
Oriented envelope: 21.215 x 21.224 m, +X bearing 41.1704 deg (NE), +Y NW, -Y SE
(facing Kauppatori / Market Square), Z up; placement origin H0 = 9.90 m MSL.

Mid-June 1944 state (just before Vyborg fell on 20 June 1944):
1547-50 artillery rondeel restored 1923-38 as a banquet hall/restaurant and
intact under Finnish administration until June 1944: 21.2 m rough limewashed
fieldstone cylinder with exposed granite boulder patches on the weathered SW
flank, molded eaves cornice, three tiers of arched/segmental windows, SW
brick/plaster chimney, cantilevered SE oriel turret bay, low 1-storey wartime
Market Square wooden cafe vestibule on the SE side (-Y), steep ogee red-oxide
standing-seam domed roof with grey galvanized repair patches (seen in 1941-44
photographs), circular lantern cupola, and slender spire finial (~26 m apex).
Plain architectural exterior only (no flags, banners, or regime insignia).

Ground: ring_h spans 9.27..10.53 m MSL (dz = -0.63..+0.63 m around H0).
A solid stepped masonry plinth descends to BASE = -1.8 m so no gap shows on
the low NE/N rim.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (21.215, 21.224)
BASE = -1.8


def _circle_pts(rx, ry, z, n, rot=0.0, cx=0.0, cy=0.0):
    return [
        (
            cx + rx * math.cos(rot + 2.0 * math.pi * i / n),
            cy + ry * math.sin(rot + 2.0 * math.pi * i / n),
            z,
        )
        for i in range(n)
    ]


def _ring_strip(mesh, r0, r1, mat, *, smooth=True):
    n = len(r0)
    assert len(r1) == n
    s = len(mesh.verts)
    mesh.verts.extend(r0)
    mesh.verts.extend(r1)
    faces = [
        (s + i, s + (i + 1) % n, s + n + (i + 1) % n, s + n + i)
        for i in range(n)
    ]
    mesh.add_faces(0, faces, mat, smooth=smooth)


def _cap_disc(mesh, ring, mat, *, up=True):
    n = len(ring)
    cx = sum(p[0] for p in ring) / n
    cy = sum(p[1] for p in ring) / n
    cz = sum(p[2] for p in ring) / n
    c_idx = len(mesh.verts)
    mesh.verts.append((cx, cy, cz))
    s = len(mesh.verts)
    mesh.verts.extend(ring)
    if up:
        faces = [(c_idx, s + i, s + (i + 1) % n) for i in range(n)]
    else:
        faces = [(c_idx, s + (i + 1) % n, s + i) for i in range(n)]
    mesh.add_faces(0, faces, mat, smooth=False)


def _window_recess(mesh, theta, z0, z1, width, radius, depth, wall_mat, frame_mat, glass_mat):
    """Recessed arched/segmental window box tangent to cylinder at angle theta."""
    ct, st = math.cos(theta), math.sin(theta)
    tx, ty = -st, ct
    hw = width * 0.5
    r_out = radius + 0.04
    r_in = radius - depth
    # Outer sill & lintel trim
    sill_h = 0.14
    for sz0, sz1, pr in ((z0 - sill_h, z0, 0.10), (z1, z1 + 0.10, 0.08)):
        pts = [
            ((r_out - 0.12) * ct - (hw + 0.08) * tx, (r_out - 0.12) * st - (hw + 0.08) * ty),
            ((r_out + pr) * ct - (hw + 0.08) * tx, (r_out + pr) * st - (hw + 0.08) * ty),
            ((r_out + pr) * ct + (hw + 0.08) * tx, (r_out + pr) * st + (hw + 0.08) * ty),
            ((r_out - 0.12) * ct + (hw + 0.08) * tx, (r_out - 0.12) * st + (hw + 0.08) * ty),
        ]
        mesh.prism([(x, y, sz0) for x, y in pts], [(x, y, sz1) for x, y in pts], frame_mat)

    # Dark recessed pane backing
    gpts = [
        (r_in * ct - hw * tx, r_in * st - hw * ty),
        (r_out * ct - hw * tx, r_out * st - hw * ty),
        (r_out * ct + hw * tx, r_out * st + hw * ty),
        (r_in * ct + hw * tx, r_in * st + hw * ty),
    ]
    mesh.prism([(x, y, z0) for x, y in gpts], [(x, y, z1) for x, y in gpts], glass_mat)


def _radial_box(mesh, theta, r0, r1, z0, z1, width, mat):
    ct, st = math.cos(theta), math.sin(theta)
    tx, ty = -st, ct
    hw = width * 0.5
    pts = [
        (r0 * ct - hw * tx, r0 * st - hw * ty),
        (r1 * ct - hw * tx, r1 * st - hw * ty),
        (r1 * ct + hw * tx, r1 * st + hw * ty),
        (r0 * ct + hw * tx, r0 * st + hw * ty),
    ]
    mesh.prism([(x, y, z0) for x, y in pts], [(x, y, z1) for x, y in pts], mat)


def build(mesh, lod):
    # Materials (linear PBR, dark-surface-aware albedos)
    limewash = material("limewash_stone", (0.64, 0.60, 0.54), 0.88)
    plinth_stone = material("plinth_granite", (0.34, 0.31, 0.28), 0.90)
    fieldstone = material("exposed_fieldstone", (0.38, 0.34, 0.29), 0.92)
    cornice_mat = material("eaves_cornice", (0.58, 0.55, 0.50), 0.82)
    roof_red = material("dome_iron_red", (0.20, 0.055, 0.042), 0.62, metallic=0.16)
    roof_seam = material("dome_seams", (0.15, 0.042, 0.032), 0.60, metallic=0.22)
    patch_galv = material("dome_galv_patch", (0.28, 0.30, 0.31), 0.54, metallic=0.45)
    cupola_dark = material("cupola_copper", (0.14, 0.13, 0.12), 0.48, metallic=0.42)
    annex_wall = material("annex_timber_white", (0.66, 0.63, 0.58), 0.86)
    annex_roof = material("annex_slate_roof", (0.16, 0.17, 0.14), 0.86)
    window_glass = material("window_recess", (0.04, 0.04, 0.05), 0.22, metallic=0.10)
    trim_stone = material("trim_limestone", (0.52, 0.49, 0.44), 0.84)
    chimney_mat = material("chimney_red_brick", (0.34, 0.15, 0.11), 0.86)

    segs = 24 if lod == 0 else (16 if lod == 1 else 12)

    # 1. Ground-hugging battered granite plinth + main whitewashed cylindrical drum
    # Way/86924608 has radius ~10.67 m; plinth is 10.67 m, battering slightly to 10.32 m at eaves.
    r_plinth = _circle_pts(10.67, 10.67, BASE, segs)
    r_plinth_top = _circle_pts(10.64, 10.64, 1.35, segs)
    r_mid = _circle_pts(10.50, 10.50, 5.50, segs)
    r_top = _circle_pts(10.34, 10.34, 11.20, segs)

    _cap_disc(mesh, r_plinth, plinth_stone, up=False)
    _ring_strip(mesh, r_plinth, r_plinth_top, plinth_stone, smooth=True)
    _ring_strip(mesh, r_plinth_top, r_mid, limewash, smooth=True)
    _ring_strip(mesh, r_mid, r_top, limewash, smooth=True)

    # Projecting molded stone eaves cornice (z = 11.20..11.78 m)
    r_corn_b = _circle_pts(10.42, 10.42, 11.20, segs)
    r_corn_m = _circle_pts(10.68, 10.68, 11.55, segs)
    r_corn_t = _circle_pts(10.70, 10.70, 11.78, segs)
    _ring_strip(mesh, r_corn_b, r_corn_m, cornice_mat, smooth=True)
    _ring_strip(mesh, r_corn_m, r_corn_t, cornice_mat, smooth=True)
    _cap_disc(mesh, r_corn_t, cornice_mat, up=True)

    # 2. Steep ogee/domed standing-seam sheet-metal roof (z = 11.78..18.55 m)
    dome_profile = [
        (10.74, 11.78),
        (10.22, 12.65),
        (9.35, 13.75),
        (8.12, 14.95),
        (6.55, 16.15),
        (4.70, 17.25),
        (2.85, 18.10),
        (2.15, 18.55),
    ]
    if lod == 2:
        dome_profile = [dome_profile[0], dome_profile[2], dome_profile[5], dome_profile[-1]]

    prev_ring = _circle_pts(dome_profile[0][0], dome_profile[0][0], dome_profile[0][1], segs)
    _cap_disc(mesh, prev_ring, roof_red, up=False)
    for r_d, z_d in dome_profile[1:]:
        nxt_ring = _circle_pts(r_d, r_d, z_d, segs)
        _ring_strip(mesh, prev_ring, nxt_ring, roof_red, smooth=True)
        prev_ring = nxt_ring
    _cap_disc(mesh, prev_ring, roof_red, up=True)

    # 3. Circular cupola lantern drum, bell mini-dome & slender spire (z = 18.55..26.0 m)
    cup_segs = 12 if lod <= 1 else 8
    c0 = _circle_pts(2.18, 2.18, 18.50, cup_segs)
    c1 = _circle_pts(1.96, 1.96, 18.95, cup_segs)
    c2 = _circle_pts(1.88, 1.88, 19.85, cup_segs)
    c3 = _circle_pts(1.42, 1.42, 20.65, cup_segs)
    c4 = _circle_pts(0.68, 0.68, 21.25, cup_segs)
    c5 = _circle_pts(0.45, 0.45, 21.75, cup_segs)
    _ring_strip(mesh, c0, c1, roof_red, smooth=True)
    _ring_strip(mesh, c1, c2, window_glass if lod <= 1 else cupola_dark, smooth=False)
    _ring_strip(mesh, c2, c3, cupola_dark, smooth=True)
    _ring_strip(mesh, c3, c4, cupola_dark, smooth=True)
    _ring_strip(mesh, c4, c5, cupola_dark, smooth=True)
    _cap_disc(mesh, c5, cupola_dark, up=True)

    # Tall slender spire shaft & finial ball (z = 21.75..26.0 m)
    sp_segs = 8 if lod <= 1 else 6
    sp0 = _circle_pts(0.24, 0.24, 21.70, sp_segs)
    sp1 = _circle_pts(0.11, 0.11, 23.60, sp_segs)
    sp2 = _circle_pts(0.04, 0.04, 26.00, sp_segs)
    _ring_strip(mesh, sp0, sp1, cupola_dark, smooth=True)
    _ring_strip(mesh, sp1, sp2, cupola_dark, smooth=True)
    _cap_disc(mesh, sp2, cupola_dark, up=True)

    # 4. SW brick/plaster chimney rising above the eaves/roof (seen in all photos)
    # In model frame: +X=41.2 deg (NE), +Y=NW, -Y=SE (Market Sq), -X=SW (Esplanade).
    # Chimney sits on the SW/W side (~theta = 205 deg from +X)
    ch_ang = math.radians(205.0)
    ch_r = 9.05
    ch_x, ch_y = ch_r * math.cos(ch_ang), ch_r * math.sin(ch_ang)
    mesh.block(ch_x, ch_y, 11.4, 1.25, 1.10, 4.4, chimney_mat)
    mesh.block(ch_x, ch_y, 15.8, 1.45, 1.30, 0.28, cornice_mat)

    # 5. Low 1-storey wartime Market Square wooden cafe annex on SE side (-Y)
    # Protrudes ~2.1 m outside the circular base (y = -9.6..-12.6 m, x = -4.6..+4.6 m),
    # matching Finnish_military_parade_Vyborg.jpg (1941-44). Keep footprint compact so plan_iou >= 0.92.
    mesh.block(0.0, -10.85, BASE, 9.2, 3.5, 2.8 - BASE, annex_wall)
    # Low hipped/shed dark roof sloping away from the cylinder wall
    mesh.prism(
        [(-4.8, -12.75, 2.75), (4.8, -12.75, 2.75), (4.8, -9.15, 2.75), (-4.8, -9.15, 2.75)],
        [(-4.6, -12.40, 3.10), (4.6, -12.40, 3.10), (4.6, -9.15, 3.85), (-4.6, -9.15, 3.85)],
        annex_roof,
    )
    # Small central gabled entrance portico on the Market Square face
    mesh.block(0.0, -12.55, BASE, 2.2, 0.7, 2.75 - BASE, annex_wall)
    mesh.prism(
        [(-1.25, -12.95, 2.75), (1.25, -12.95, 2.75), (1.25, -12.10, 2.75), (-1.25, -12.10, 2.75)],
        [(0.0, -12.95, 3.55), (0.0, -12.95, 3.55), (0.0, -12.10, 3.55), (0.0, -12.10, 3.55)],
        annex_roof,
    )

    if lod <= 1:
        # 6. Cantilevered semicircular stone oriel turret bay on S/SW side (theta = -112 deg)
        oriel_ang = math.radians(-112.0)
        ox, oy = 10.45 * math.cos(oriel_ang), 10.45 * math.sin(oriel_ang)
        or_segs = 10 if lod == 0 else 6
        ob0 = _circle_pts(0.55, 0.55, 4.10, or_segs, cx=ox, cy=oy)
        ob1 = _circle_pts(1.38, 1.38, 4.95, or_segs, cx=ox, cy=oy)
        ob2 = _circle_pts(1.38, 1.38, 7.75, or_segs, cx=ox, cy=oy)
        ob3 = _circle_pts(1.52, 1.52, 8.05, or_segs, cx=ox, cy=oy)
        _ring_strip(mesh, ob0, ob1, limewash, smooth=True)
        _ring_strip(mesh, ob1, ob2, limewash, smooth=True)
        _ring_strip(mesh, ob2, ob3, cornice_mat, smooth=True)
        _cap_disc(mesh, ob3, roof_red, up=True)

        # Standing-seam vertical ribs around dome
        seam_step = 1 if lod == 0 else 2
        for i in range(0, segs, seam_step):
            ang = 2.0 * math.pi * i / segs
            for idx in range(len(dome_profile) - 1):
                r_a, z_a = dome_profile[idx]
                r_b, z_b = dome_profile[idx + 1]
                ax = (r_a + 0.04) * math.cos(ang)
                ay = (r_a + 0.04) * math.sin(ang)
                bx = (r_b + 0.04) * math.cos(ang)
                by = (r_b + 0.04) * math.sin(ang)
                mesh.beam((ax, ay, z_a), (bx, by, z_b), 0.08, roof_seam, depth=0.07, sides=4)

        # Wartime galvanized repair patches on the dome (seen in Aug 1941 parade photo)
        for p_deg, r_lo, z_lo, r_hi, z_hi, span_deg in (
            (-85.0, 8.20, 14.95, 6.65, 16.15, 16.0),
            (-52.0, 9.42, 13.75, 8.20, 14.95, 14.0),
            (15.0, 8.20, 14.95, 6.65, 16.15, 14.0),
        ):
            a0 = math.radians(p_deg - span_deg * 0.5)
            a1 = math.radians(p_deg + span_deg * 0.5)
            d_off = 0.05
            mesh.prism(
                [
                    ((r_lo - 0.04) * math.cos(a0), (r_lo - 0.04) * math.sin(a0), z_lo),
                    ((r_lo - 0.04) * math.cos(a1), (r_lo - 0.04) * math.sin(a1), z_lo),
                    ((r_lo + d_off) * math.cos(a1), (r_lo + d_off) * math.sin(a1), z_lo),
                    ((r_lo + d_off) * math.cos(a0), (r_lo + d_off) * math.sin(a0), z_lo),
                ],
                [
                    ((r_hi - 0.04) * math.cos(a0), (r_hi - 0.04) * math.sin(a0), z_hi),
                    ((r_hi - 0.04) * math.cos(a1), (r_hi - 0.04) * math.sin(a1), z_hi),
                    ((r_hi + d_off) * math.cos(a1), (r_hi + d_off) * math.sin(a1), z_hi),
                    ((r_hi + d_off) * math.cos(a0), (r_hi + d_off) * math.sin(a0), z_hi),
                ],
                patch_galv,
            )

    if lod == 0:
        # 7. Three tiers of recessed windows & embrasures around the drum
        # Banquet tier (upper, z = 8.45..10.10 m) — visible on SE, E, NE, SW
        for deg in (-145, -90, -68, -46, -24, 0, 26, 56, 95, 145, 175):
            _window_recess(mesh, math.radians(deg), 8.45, 10.05, 1.35, 10.40, 0.25, limewash, trim_stone, window_glass)
        # Middle tier (z = 4.95..6.55 m)
        for deg in (-150, -78, -42, -8, 35, 85, 155):
            _window_recess(mesh, math.radians(deg), 4.95, 6.55, 1.20, 10.50, 0.25, limewash, trim_stone, window_glass)
        # Ground tier (z = 1.45..2.85 m) outside the annex
        for deg in (-162, -135, -35, 15, 70, 130, 175):
            _window_recess(mesh, math.radians(deg), 1.45, 2.85, 1.15, 10.58, 0.25, limewash, trim_stone, window_glass)
        # Annex front windows & dark central doorway along -Y facade
        mesh.block(0.0, -12.88, -0.2, 1.05, 0.16, 2.35, window_glass)
        for wx in (-3.3, -1.9, 1.9, 3.3):
            mesh.block(wx, -12.56, 0.85, 0.85, 0.16, 1.25, window_glass)

        # 8. Mottled exposed fieldstone courses on the SW/W side (away from windows)
        for deg, z0, z1, w in (
            (-128, 2.2, 3.3, 1.1),
            (-136, 4.0, 5.1, 1.0),
            (-123, 6.2, 7.3, 0.9),
            (-144, 2.8, 3.8, 1.2),
            (-156, 6.8, 8.0, 1.0),
            (184, 3.1, 4.3, 1.1),
            (168, 6.0, 7.2, 1.0),
        ):
            _radial_box(mesh, math.radians(deg), 10.24, 10.57, z0, z1, w, fieldstone)

        # 9. Small dormer/vent hoods around mid-dome
        for deg in (-90, 20, 135):
            ang = math.radians(deg)
            _radial_box(mesh, ang, 7.8, 9.1, 13.7, 14.7, 0.95, roof_seam)


export("vyborg-round-tower", SIZE, build)
