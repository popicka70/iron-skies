"""Korela Fortress (Kakisalmi / Kexholm), Priozersk — mid-June 1944 (spec 0010 R29 companion).

Anchor: relation/1738744 (historic=castle, fortress) in the pinned north-western
federal district extract (northwestern-fed-district-261204.osm.pbf).
Oriented envelope: 147.366 x 130.918 m, +X bearing 39.5136 deg (NE), +Y NW, Z up;
placement origin H0 = 10.68 m MSL on the Vuoksi island.

Mid-June 1944 state (held by Finland until September 1944):
The star-fort island perimeter stood intact with its drystone granite boulder
retaining revetment, grassy earthen bastion ramparts, the 16th-c. Round
(Pugachevskaya) Gate Tower (fieldstone drum, steep iron-red conical standing-seam
roof, octagonal timber cupola lantern, oxidized bell-cap, ~21.5 m finial), the
fieldstone Old Arsenal with brick-arch portal and hipped iron-red roof, the
grassy Cavalier Bastion / Powder Cellar mound, the whitewashed New Arsenal, and
the Guardhouse foundation. Plain architectural exteriors only (no flags,
banners, or regime insignia).

Ground: ring_h spans 8.86..11.51 m MSL (dz = -1.82..+0.83 m from H0).
The outer granite retaining wall follows sampled ring dz on top and drops to
BASE = -2.5 m so every bastion nose seats solidly into the Vuoksi island bank.
"""

import math
import sys
from pathlib import Path

from mathutils import Vector
from mathutils.geometry import tessellate_polygon

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (147.366, 130.918)
BASE = -2.5

# Outer fortress revetment ring (relation/1738744) in model frame (x, y, dz from H0).
OUTER_RING = [
    (-70.34, 13.96, -0.40), (-71.29, 8.84, -0.52), (-70.61, 3.66, -0.58),
    (-68.35, -1.05, -0.58), (-64.76, -4.83, -0.52), (-64.79, -6.15, -0.55),
    (-66.68, -10.08, -0.71), (-66.75, -13.85, -0.80), (-65.41, -18.04, -0.86),
    (-69.00, -21.42, -1.06), (-73.29, -25.46, -1.30), (-73.68, -43.66, -1.82),
    (-57.39, -44.03, -1.44), (-52.64, -38.49, -1.16), (-26.35, -59.27, -1.22),
    (-9.78, -65.46, -1.15), (12.02, -65.46, -0.99), (18.78, -60.18, -0.83),
    (24.23, -55.36, -0.70), (32.24, -58.99, -0.72), (37.09, -59.69, -0.74),
    (46.96, -59.46, -0.78), (53.77, -57.97, -0.78), (58.33, -51.09, -0.67),
    (68.00, -52.49, -0.78), (73.68, -53.31, -0.85), (73.45, -46.13, -0.72),
    (73.05, -34.16, -0.49), (73.01, -32.86, -0.46), (72.97, -31.40, -0.43),
    (72.47, -14.60, -0.19), (72.23, -6.92, -0.18), (70.55, -1.49, -0.14),
    (69.17, 2.84, -0.12), (65.85, 5.35, -0.06), (60.00, 4.90, 0.05),
    (54.88, 2.29, 0.15), (1.05, 62.85, 0.01), (-1.27, 65.46, 0.01),
    (-48.22, 23.83, 0.83), (-49.04, 24.09, 0.79), (-54.17, 25.05, 0.54),
    (-59.35, 24.37, 0.27), (-64.07, 22.13, 0.01), (-67.85, 18.54, -0.22),
]

# Inset rampart rings (precomputed clean offsets from OUTER_RING)
CREST_OUT = [
    (-68.24, 13.22), (-66.08, 17.18), (-62.81, 20.29), (-58.72, 22.23),
    (-54.23, 22.82), (-47.69, 21.36), (-1.45, 62.36), (54.36, -0.44),
    (60.61, 2.74), (65.19, 3.09), (67.29, 1.51), (70.04, -7.29),
    (71.40, -50.76), (57.27, -48.71), (52.43, -56.01), (46.70, -57.27),
    (37.22, -57.49), (32.86, -56.86), (23.84, -52.77), (11.26, -63.26),
    (-9.38, -63.26), (-25.26, -57.33), (-52.93, -35.45), (-58.38, -41.81),
    (-71.43, -41.51), (-71.11, -26.43), (-62.89, -18.69), (-64.54, -13.53),
    (-64.49, -10.60), (-62.60, -6.68), (-62.54, -3.97), (-66.52, 0.21),
    (-68.47, 4.29), (-69.06, 8.78),
]

CREST_IN = [
    (-64.14, 11.76), (-62.63, 14.53), (-60.35, 16.70), (-57.49, 18.06),
    (-54.35, 18.47), (-46.67, 16.52), (-1.82, 56.29), (53.36, -5.78),
    (61.79, -1.48), (63.68, -1.34), (65.76, -8.00), (66.93, -45.77),
    (55.19, -44.07), (49.81, -52.18), (46.18, -52.98), (37.48, -53.18),
    (34.08, -52.69), (23.08, -47.70), (9.78, -58.96), (-8.61, -58.96),
    (-23.12, -53.54), (-53.51, -29.52), (-60.32, -37.46), (-67.04, -37.31),
    (-66.85, -28.32), (-57.97, -19.96), (-60.23, -12.89), (-60.21, -11.62),
    (-58.32, -7.70), (-58.20, -2.30), (-62.93, 2.68), (-64.30, 5.54),
    (-64.71, 8.67),
]

COURT_RING = [
    (-57.46, 9.39), (-56.34, 10.86), (-54.54, 11.39), (-45.00, 8.65),
    (-2.40, 46.41), (51.72, -14.47), (58.85, -10.84), (59.66, -37.64),
    (51.80, -36.50), (45.35, -45.99), (36.07, -45.90), (21.84, -39.45),
    (7.37, -51.96), (-7.34, -51.96), (-19.64, -47.37), (-50.75, -22.78),
    (-49.96, -22.03), (-52.95, -12.68), (-51.36, -9.37), (-51.14, 0.43),
    (-57.10, 6.71),
]


def _ring_strip(mesh, r0, r1, mat, *, smooth=True):
    n = len(r0)
    s = len(mesh.verts)
    mesh.verts.extend(r0)
    mesh.verts.extend(r1)
    faces = [
        (s + i, s + (i + 1) % n, s + n + (i + 1) % n, s + n + i)
        for i in range(n)
    ]
    mesh.add_faces(0, faces, mat, smooth=smooth)


def _circle_pts(r, z, n, cx=0.0, cy=0.0):
    return [
        (cx + r * math.cos(2.0 * math.pi * i / n), cy + r * math.sin(2.0 * math.pi * i / n), z)
        for i in range(n)
    ]


def _cap_disc(mesh, pts, mat, *, up=True):
    n = len(pts)
    cx = sum(p[0] for p in pts) / n
    cy = sum(p[1] for p in pts) / n
    cz = sum(p[2] for p in pts) / n
    ci = len(mesh.verts)
    mesh.verts.append((cx, cy, cz))
    s = len(mesh.verts)
    mesh.verts.extend(pts)
    faces = [
        (ci, s + i, s + (i + 1) % n) if up else (ci, s + (i + 1) % n, s + i)
        for i in range(n)
    ]
    mesh.add_faces(0, faces, mat, smooth=False)


def _tessellate_band(mesh, outer_pts_3d, inner_pts_3d, mat):
    """Tessellate annular surface between outer_pts_3d and inner_pts_3d with +Z normals."""
    loops = [[Vector((x, y)) for x, y, _ in outer_pts_3d]]
    all_verts = list(outer_pts_3d)
    if inner_pts_3d is not None:
        rev_inner = list(reversed(inner_pts_3d))
        loops.append([Vector((x, y)) for x, y, _ in rev_inner])
        all_verts.extend(rev_inner)
    raw_tris = tessellate_polygon(loops)
    tris = []
    for i0, i1, i2 in raw_tris:
        ax, ay, _ = all_verts[i0]
        bx, by, _ = all_verts[i1]
        cx, cy, _ = all_verts[i2]
        if (bx - ax) * (cy - ay) - (by - ay) * (cx - ax) < 0.0:
            tris.append((i0, i2, i1))
        else:
            tris.append((i0, i1, i2))
    s = len(mesh.verts)
    mesh.verts.extend(all_verts)
    mesh.add_faces(s, tris, mat, smooth=False)


def _oriented_hall(mesh, cx, cy, length, width, angle_deg, z0, eaves_z, ridge_z,
                   wall_mat, roof_mat, trim_mat, window_mat, *, hip_end=0.0, windows=0):
    """Add an oriented stone/plaster hall with pitched/hipped roof."""
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)

    def pt(u, v):
        return (cx + u * ca - v * sa, cy + u * sa + v * ca)

    hl, hw = length * 0.5, width * 0.5
    foot = [pt(-hl, -hw), pt(hl, -hw), pt(hl, hw), pt(-hl, hw)]
    mesh.prism([(x, y, z0) for x, y in foot], [(x, y, eaves_z) for x, y in foot], wall_mat)

    oh = 0.35
    r_hl, r_hw = hl + oh, hw + oh
    r_base = [pt(-r_hl, -r_hw), pt(r_hl, -r_hw), pt(r_hl, r_hw), pt(-r_hl, r_hw)]
    ridge_half = max(0.2, r_hl - hip_end)
    r_top = [pt(-ridge_half, 0.0), pt(ridge_half, 0.0), pt(ridge_half, 0.0), pt(-ridge_half, 0.0)]
    mesh.prism([(x, y, eaves_z) for x, y in r_base], [(x, y, ridge_z) for x, y in r_top], roof_mat)

    if windows > 0:
        for side in (-1.0, 1.0):
            for k in range(windows):
                u = -hl * 0.72 + k * (hl * 1.44 / max(1, windows - 1))
                wx, wy = pt(u, side * (hw + 0.02))
                w_pts = [
                    (wx - 0.55 * ca - 0.14 * sa, wy - 0.55 * sa + 0.14 * ca),
                    (wx + 0.55 * ca - 0.14 * sa, wy + 0.55 * sa + 0.14 * ca),
                    (wx + 0.55 * ca + 0.14 * sa, wy + 0.55 * sa - 0.14 * ca),
                    (wx - 0.55 * ca + 0.14 * sa, wy - 0.55 * sa - 0.14 * ca),
                ]
                mesh.prism([(x, y, 1.2) for x, y in w_pts], [(x, y, 2.75) for x, y in w_pts], window_mat)


def _arch_panel(mesh, cx, cy, ux, uy, nx, ny, width, z0, z_spring,
                proj0, proj1, mat, segs=5):
    hw = 0.5 * width
    outline = [(-hw, z0), (hw, z0), (hw, z_spring)]
    for i in range(1, segs):
        a = math.pi * i / segs
        outline.append((hw * math.cos(a), z_spring + hw * math.sin(a)))
    outline.append((-hw, z_spring))
    outline.reverse()

    def layer(proj):
        return [(cx + ux * u + nx * proj, cy + uy * u + ny * proj, z)
                for u, z in outline]

    mesh.prism(layer(proj0), layer(proj1), mat)


def _face_box(mesh, cx, cy, angle_deg, u, v, w, d, z0, z1, mat):
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)

    def pt(uu, vv):
        return (cx + uu * ca - vv * sa, cy + uu * sa + vv * ca)

    u0, u1 = u - w * 0.5, u + w * 0.5
    v0, v1 = v - d * 0.5, v + d * 0.5
    pts = [pt(u0, v0), pt(u1, v0), pt(u1, v1), pt(u0, v1)]
    mesh.prism([(x, y, z0) for x, y in pts], [(x, y, z1) for x, y in pts], mat)


def _radial_box(mesh, cx, cy, theta, r0, r1, z0, z1, width, mat):
    ct, st = math.cos(theta), math.sin(theta)
    tx, ty = -st, ct
    hw = width * 0.5
    pts = [
        (cx + r0 * ct - hw * tx, cy + r0 * st - hw * ty),
        (cx + r1 * ct - hw * tx, cy + r1 * st - hw * ty),
        (cx + r1 * ct + hw * tx, cy + r1 * st + hw * ty),
        (cx + r0 * ct + hw * tx, cy + r0 * st + hw * ty),
    ]
    mesh.prism([(x, y, z0) for x, y in pts], [(x, y, z1) for x, y in pts], mat)


def _ring_shrink(ring, distance):
    cx = sum(p[0] for p in ring) / len(ring)
    cy = sum(p[1] for p in ring) / len(ring)
    out = []
    for x, y, dz in ring:
        dx, dy = x - cx, y - cy
        length = math.hypot(dx, dy) or 1.0
        out.append((x - dx / length * distance, y - dy / length * distance, dz))
    return out


def _ridge_cap(mesh, cx, cy, length, angle_deg, ridge_z, mat):
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)
    hl = length * 0.30
    mesh.beam((cx - hl * ca, cy - hl * sa, ridge_z + 0.02),
              (cx + hl * ca, cy + hl * sa, ridge_z + 0.02),
              0.26, mat, depth=0.20, sides=4)


def _hall_details(mesh, cx, cy, length, width, angle_deg, z_bot, eaves_z, ridge_z,
                  plinth_mat, trim_mat, brick_mat, window_mat, *, arcade=3):
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)

    def pt(u, v):
        return (cx + u * ca - v * sa, cy + u * sa + v * ca)

    hl, hw = length * 0.5, width * 0.5
    # Stepped plinth.
    p = 0.18
    foot = [pt(-hl - p, -hw - p), pt(hl + p, -hw - p),
            pt(hl + p, hw + p), pt(-hl - p, hw + p)]
    mesh.prism([(x, y, z_bot) for x, y in foot],
               [(x, y, z_bot + 0.85) for x, y in foot], plinth_mat)
    # Projecting cornice.
    c = 0.22
    foot = [pt(-hl - c, -hw - c), pt(hl + c, -hw - c),
            pt(hl + c, hw + c), pt(-hl - c, hw + c)]
    mesh.prism([(x, y, eaves_z - 0.38) for x, y in foot],
               [(x, y, eaves_z) for x, y in foot], trim_mat)
    # Wall pilasters and deeply recessed arched bays on both long faces.
    n = max(3, int(length / 4.0))
    for k in range(n + 1):
        u = -hl * 0.94 + k * (hl * 1.88 / n)
        for side in (-1.0, 1.0):
            _face_box(mesh, cx, cy, angle_deg, u, side * (hw + 0.05),
                      0.52, 0.20, z_bot + 0.85, eaves_z - 0.42, trim_mat)
    if arcade > 0:
        for side in (-1.0, 1.0):
            nx, ny = -side * sa, side * ca
            for k in range(arcade):
                u = -hl * 0.68 + k * (hl * 1.36 / max(1, arcade - 1))
                ex, ey = pt(u, side * (hw + 0.01))
                _arch_panel(mesh, ex, ey, ca, sa, nx, ny, 1.75,
                            1.05, 3.05, 0.0, 0.035, window_mat, 6)
                for s in (-1.0, 1.0):
                    _face_box(mesh, cx, cy, angle_deg,
                              u + s * 1.02, side * (hw + 0.06),
                              0.22, 0.14, 0.9, 3.25, brick_mat)
                _face_box(mesh, cx, cy, angle_deg, u, side * (hw + 0.06),
                          2.25, 0.14, 0.82, 0.96, brick_mat)
                # voussoir head blocks
                for j in range(5):
                    phi = math.pi * (j + 0.5) / 5
                    du = 0.88 * math.cos(phi)
                    dzz = 3.05 + 0.88 * math.sin(phi)
                    _face_box(mesh, cx, cy, angle_deg, u + du,
                              side * (hw + 0.06), 0.24, 0.14,
                              dzz - 0.09, dzz + 0.09, brick_mat)
    # Upper-floor multi-pane windows with cross mullions and stone sills.
    for side in (-1.0, 1.0):
        for k in range(3):
            u = -hl * 0.62 + k * (hl * 1.24 / 2)
            _face_box(mesh, cx, cy, angle_deg, u, side * (hw + 0.02),
                      0.9, 0.10, 3.55, 4.15, window_mat)
            _face_box(mesh, cx, cy, angle_deg, u, side * (hw + 0.05),
                      0.06, 0.12, 3.55, 4.15, trim_mat)
            _face_box(mesh, cx, cy, angle_deg, u, side * (hw + 0.05),
                      0.9, 0.12, 3.82, 3.88, trim_mat)
            _face_box(mesh, cx, cy, angle_deg, u, side * (hw + 0.03),
                      1.02, 0.20, 3.42, 3.54, plinth_mat)
    # Dressed corner quoins.
    for u in (-hl + 0.35, hl - 0.35):
        for side in (-1.0, 1.0):
            for j in range(6):
                zz = z_bot + 0.9 + j * 0.9
                if zz > eaves_z - 0.4:
                    break
                _face_box(mesh, cx, cy, angle_deg, u, side * (hw + 0.04),
                          0.7 if j % 2 == 0 else 0.55, 0.16, zz, zz + 0.82,
                          trim_mat)
    # Chimney stacks above the ridge.
    for u in (-hl * 0.35, hl * 0.35):
        _face_box(mesh, cx, cy, angle_deg, u, 0.0, 1.05, 1.05,
                  eaves_z + 0.2, ridge_z + 1.9, brick_mat)
        _face_box(mesh, cx, cy, angle_deg, u, 0.0, 1.30, 1.30,
                  ridge_z + 1.9, ridge_z + 2.18, trim_mat)


def build(mesh, lod):
    # Materials (linear PBR)
    granite_wall = material("korela_granite_boulder", (0.31, 0.28, 0.25), 0.92)
    granite_light = material("korela_dressed_granite", (0.40, 0.37, 0.33), 0.88)
    coping_stone = material("korela_coping_stone", (0.36, 0.34, 0.30), 0.86)
    earth_turf = material("rampart_turf", (0.095, 0.145, 0.058), 0.94)
    court_turf = material("courtyard_grass", (0.105, 0.158, 0.065), 0.94)
    roof_iron_red = material("roof_iron_red", (0.22, 0.06, 0.045), 0.62, metallic=0.16)
    roof_seam = material("roof_seam_dark", (0.16, 0.045, 0.035), 0.60, metallic=0.22)
    cupola_timber = material("cupola_weathered_timber", (0.24, 0.19, 0.15), 0.86)
    cupola_cap = material("cupola_oxidized_iron", (0.13, 0.14, 0.14), 0.48, metallic=0.45)
    arsenal_white = material("new_arsenal_plaster", (0.54, 0.515, 0.465), 0.87)
    brick_trim = material("brick_embrasure", (0.38, 0.16, 0.11), 0.88)
    window_dark = material("window_dark", (0.04, 0.04, 0.05), 0.30, metallic=0.10)

    # 1. Outer granite retaining revetment wall along OUTER_RING (BASE .. dz+1.9 m)
    # Check signed area of OUTER_RING so normals point strictly outward.
    area2 = sum(
        OUTER_RING[i][0] * OUTER_RING[(i + 1) % len(OUTER_RING)][1]
        - OUTER_RING[(i + 1) % len(OUTER_RING)][0] * OUTER_RING[i][1]
        for i in range(len(OUTER_RING))
    )
    ring_ordered = list(OUTER_RING) if area2 > 0 else list(reversed(OUTER_RING))
    revet_top = [(x, y, dz + 1.95) for x, y, dz in ring_ordered]
    # Stepped masonry courses: each band steps slightly inward, then the top
    # coping course steps back out to the original ring so the turf lip seats.
    fracs = (0.0, 0.22, 0.45, 0.68, 0.86, 1.0)
    insets = (0.0, 0.03, 0.06, 0.09, 0.12, 0.0)
    prev_ring = None
    for k, (frac, inset) in enumerate(zip(fracs, insets)):
        ring = [(x - (x - 0.0) / max(1e-6, math.hypot(x, y)) * inset,
                 y - y / max(1e-6, math.hypot(x, y)) * inset,
                 BASE + (dz + 1.95 - BASE) * frac)
                for x, y, dz in ring_ordered]
        if prev_ring is not None:
            mat = (granite_light if k % 2 == 0 else granite_wall)
            if k == len(fracs) - 1:
                mat = coping_stone
            _ring_strip(mesh, prev_ring, ring, mat, smooth=False)
        prev_ring = ring
    # Battered boulder relief on the lower revetment courses (LOD0).
    if lod == 0:
        for i in range(len(ring_ordered)):
            x0, y0, dz0 = ring_ordered[i]
            x1, y1, dz1 = ring_ordered[(i + 1) % len(ring_ordered)]
            dx, dy = x1 - x0, y1 - y0
            seg = math.hypot(dx, dy)
            if seg < 2.4:
                continue
            ang = math.degrees(math.atan2(dy, dx))
            n = int(seg // 2.6)
            for k in range(n):
                t = (k + 0.5) / n
                px, py = x0 + dx * t, y0 + dy * t
                l = math.hypot(px, py) or 1.0
                ox, oy = px / l, py / l
                for zr, hh in ((-1.55, 0.70), (-0.55, 0.62), (0.45, 0.66)):
                    _face_box(mesh, px + ox * 0.12, py + oy * 0.12, ang, 0.0, 0.0,
                              0.95, 0.22, zr - hh * 0.5, zr + hh * 0.5,
                              granite_light if (i + k) % 2 else granite_wall)
    # Stone curb and low turf parapet along the outer rampart crest.
    if lod < 2:
        for i in range(len(CREST_OUT)):
            x0, y0 = CREST_OUT[i]
            x1, y1 = CREST_OUT[(i + 1) % len(CREST_OUT)]
            seg = math.hypot(x1 - x0, y1 - y0)
            if seg < 1.2:
                continue
            mesh.beam((x0, y0, 3.92), (x1, y1, 3.92), 0.36,
                      coping_stone, depth=0.26, sides=4)
        _tessellate_band(mesh, [(x, y, 3.85) for x, y in CREST_OUT],
                         [(x - x / max(1e-6, math.hypot(x, y)) * 0.18,
                           y - y / max(1e-6, math.hypot(x, y)) * 0.18, 4.30)
                          for x, y in CREST_OUT], earth_turf)

    # Salient corner quoining: stacked dressed blocks on the bastion noses.
    for idx in (0, 1, 11, 14, 26, 39):
        x, y, dz = ring_ordered[idx]
        length = math.hypot(x, y) or 1.0
        qx = x - x / length * 0.62
        qy = y - y / length * 0.62
        top = dz + 1.95
        steps = 5
        for s in range(steps):
            z0 = BASE + (top - BASE) * s / steps
            z1 = BASE + (top - BASE) * (s + 1) / steps
            w = 1.15 if s % 2 == 0 else 0.95
            mesh.block(qx, qy, z0, w, w, z1 - z0, granite_light)

    # 2. Star-fort earthen bastion ramparts + flat parade courtyard floor
    crest_out_3d = [(x, y, 3.85) for x, y in CREST_OUT]
    crest_in_3d = [(x, y, 3.85) for x, y in CREST_IN]
    court_3d = [(x, y, 0.35) for x, y in COURT_RING]

    if lod <= 1:
        _tessellate_band(mesh, revet_top, crest_out_3d, earth_turf)
        _tessellate_band(mesh, crest_out_3d, crest_in_3d, earth_turf)
        _tessellate_band(mesh, crest_in_3d, court_3d, earth_turf)
        _tessellate_band(mesh, court_3d, None, court_turf)
    else:
        # LOD2 direct turf slope from revet_top to crest_in + courtyard
        _tessellate_band(mesh, revet_top, crest_in_3d, earth_turf)
        _tessellate_band(mesh, crest_in_3d, None, court_turf)

    # 3. Round / Pugachevskaya Gate Tower (way/39863011: cx=-35.39, cy=32.24, r=9.48 m)
    tx, ty = -35.39, 32.24
    t_segs = 20 if lod == 0 else (14 if lod == 1 else 10)
    t_b = _circle_pts(9.48, -0.8, t_segs, cx=tx, cy=ty)
    t_t = _circle_pts(9.28, 5.6, t_segs, cx=tx, cy=ty)
    _ring_strip(mesh, t_b, t_t, granite_wall, smooth=True)
    _cap_disc(mesh, t_t, granite_wall, up=True)

    if lod == 0:
        # Rubble-masonry relief: protruding weathered fieldstones on the drum.
        for band, (zc, rr) in enumerate(((0.4, 9.44), (1.8, 9.40), (3.2, 9.32))):
            for k in range(t_segs):
                ang = math.tau * (k + 0.5) / t_segs
                cx0 = tx + rr * math.cos(ang)
                cy0 = ty + rr * math.sin(ang)
                _radial_box(mesh, tx, ty, ang, rr - 0.10, rr + 0.16,
                            zc - 0.24, zc + 0.24, 0.78,
                            granite_light if (k + band) % 3 else granite_wall)
        # Timber overhang gallery carried on radial brackets under the eaves.
        for k in range(12):
            ang = math.tau * k / 12
            _radial_box(mesh, tx, ty, ang, 9.30, 10.28, 3.55, 5.30, 0.30,
                        cupola_timber)
        _ring_strip(mesh, _circle_pts(9.24, 5.14, 24, cx=tx, cy=ty),
                    _circle_pts(10.18, 5.14, 24, cx=tx, cy=ty),
                    cupola_timber, smooth=False)
        _ring_strip(mesh, _circle_pts(9.24, 5.34, 24, cx=tx, cy=ty),
                    _circle_pts(10.18, 5.34, 24, cx=tx, cy=ty),
                    cupola_timber, smooth=False)
        for k in range(12):
            ang = math.tau * k / 12
            _radial_box(mesh, tx, ty, ang, 10.02, 10.16, 5.34, 6.55, 0.16,
                        cupola_timber)
        for zz in (5.75, 6.35):
            _ring_strip(mesh, _circle_pts(10.12, zz, 24, cx=tx, cy=ty),
                        _circle_pts(10.16, zz + 0.10, 24, cx=tx, cy=ty),
                        cupola_timber, smooth=False)

    # Steep conical standing-seam iron-red roof (z = 5.55 .. 12.85 m)
    r_b = _circle_pts(9.65, 5.55, t_segs, cx=tx, cy=ty)
    r_m = _circle_pts(5.75, 9.20, t_segs, cx=tx, cy=ty)
    r_t = _circle_pts(1.85, 12.85, t_segs, cx=tx, cy=ty)
    _cap_disc(mesh, r_b, roof_iron_red, up=False)
    _ring_strip(mesh, r_b, r_m, roof_iron_red, smooth=True)
    _ring_strip(mesh, r_m, r_t, roof_iron_red, smooth=True)
    _cap_disc(mesh, r_t, roof_iron_red, up=True)
    if lod == 0:
        # standing-seam bands and horizontal iron collars
        for zz, rr in ((6.4, 9.02), (8.6, 6.55), (10.8, 3.9)):
            _ring_strip(mesh, _circle_pts(rr + 0.05, zz, t_segs, cx=tx, cy=ty),
                        _circle_pts(rr + 0.10, zz + 0.18, t_segs, cx=tx, cy=ty),
                        roof_seam, smooth=True)

    # Octagonal timber lantern cupola, oxidized iron cap & slender finial (z = 12.8..21.5 m)
    c_segs = 8
    cb0 = _circle_pts(1.78, 12.75, c_segs, cx=tx, cy=ty)
    cb1 = _circle_pts(1.68, 13.90, c_segs, cx=tx, cy=ty)
    cb2 = _circle_pts(1.66, 15.05, c_segs, cx=tx, cy=ty)
    cb3 = _circle_pts(1.84, 15.25, c_segs, cx=tx, cy=ty)
    cb4 = _circle_pts(1.42, 16.35, c_segs, cx=tx, cy=ty)
    cb5 = _circle_pts(0.65, 17.10, c_segs, cx=tx, cy=ty)
    _ring_strip(mesh, cb0, cb1, cupola_timber, smooth=False)
    _ring_strip(mesh, cb1, cb2, window_dark if lod <= 1 else cupola_timber, smooth=False)
    _ring_strip(mesh, cb2, cb3, cupola_cap, smooth=False)
    _ring_strip(mesh, cb3, cb4, cupola_cap, smooth=True)
    _ring_strip(mesh, cb4, cb5, cupola_cap, smooth=True)
    _cap_disc(mesh, cb5, cupola_cap, up=True)
    mesh.beam((tx, ty, 17.05), (tx, ty, 21.50), 0.14, cupola_cap, depth=0.14, sides=4)

    if lod == 0:
        # Timber lantern posts and rails round the open cupola stage.
        for k in range(8):
            ang = math.tau * k / 8
            _radial_box(mesh, tx, ty, ang, 1.72, 1.84, 12.80, 15.10, 0.15,
                        cupola_timber)
        for zz0, zz1 in ((12.95, 13.10), (14.95, 15.10)):
            _ring_strip(mesh, _circle_pts(1.84, zz0, c_segs, cx=tx, cy=ty),
                        _circle_pts(1.86, zz1, c_segs, cx=tx, cy=ty),
                        cupola_timber, smooth=False)
        # Corbel table carrying the eaves of the conical roof.
        for k in range(t_segs):
            ang = math.tau * k / t_segs
            mat = brick_trim if k % 3 == 0 else granite_light
            _radial_box(mesh, tx, ty, ang, 9.40, 9.66, 5.02, 5.56, 1.05, mat)
        # Recessed arched gate portal on the courtyard side.
        pg = math.radians(-47.0)
        gx, gy = tx + 9.47 * math.cos(pg), ty + 9.47 * math.sin(pg)
        tgx, tgy = -math.sin(pg), math.cos(pg)
        nrgx, nrgy = math.cos(pg), math.sin(pg)
        _arch_panel(mesh, gx, gy, tgx, tgy, nrgx, nrgy, 3.35, -0.45, 3.35,
                    0.0, 0.035, window_dark, 7)
        for s in (-1.0, 1.0):
            _radial_box(mesh, tx, ty, pg + s * 1.92 / 9.45, 9.42, 9.62,
                        -0.35, 3.75, 0.42, brick_trim)
        for j in range(7):
            phi = math.pi * (j + 0.5) / 7
            du = 1.70 * math.cos(phi)
            dzz = 3.35 + 1.70 * math.sin(phi)
            _radial_box(mesh, tx, ty, pg + du / 9.45, 9.42, 9.62,
                        dzz - 0.11, dzz + 0.11, 0.42, brick_trim)
        _radial_box(mesh, tx, ty, pg, 9.20, 9.62, -0.55, -0.38, 4.5,
                    granite_light)
        # Narrow gun-slit embrasures around the drum.
        for deg in (-35, 15, 70, 130, 185, 240):
            ang = math.radians(deg)
            ex, ey = tx + 9.47 * math.cos(ang), ty + 9.47 * math.sin(ang)
            n_x, n_y = math.cos(ang), math.sin(ang)
            _arch_panel(mesh, ex, ey, -n_y, n_x, n_x, n_y, 0.62,
                        2.35, 3.25, 0.0, 0.03, window_dark, 5)
            for s in (-1.0, 1.0):
                _radial_box(mesh, tx, ty, ang + s * 0.42 / 9.45, 9.44, 9.60,
                            2.25, 3.40, 0.16, brick_trim)
            _radial_box(mesh, tx, ty, ang, 9.44, 9.60, 3.26, 3.42, 0.96,
                        brick_trim)

    # 4. Old Arsenal (rel/1738743: fieldstone hall with steep hipped red roof)
    # Long axis runs from (-23.8, 13.3) to (1.5, 19.7) -> angle ~ +14.3 deg, len ~ 27.5, wid ~ 12.2
    _oriented_hall(
        mesh, -11.4, 16.5, 27.0, 12.2, 14.3, -0.5, 4.35, 9.25,
        granite_wall, roof_iron_red, brick_trim, window_dark,
        hip_end=3.8, windows=4 if lod == 0 else 0,
    )
    if lod < 2:
        _ridge_cap(mesh, -11.4, 16.5, 27.0, 14.3, 9.25, roof_seam)
    if lod == 0:
        _hall_details(mesh, -11.4, 16.5, 27.0, 12.2, 14.3, -0.5, 4.35,
                      9.25, granite_wall, granite_light, brick_trim,
                      window_dark, arcade=3)

    # 5. Cavalier Bastion / Powder Cellar mound (rel/1738742: cx=9.5, cy=29.8)
    m_segs = 14 if lod <= 1 else 8
    m0 = _circle_pts(13.0, -0.4, m_segs, cx=9.5, cy=29.8)
    m1 = _circle_pts(9.5, 2.8, m_segs, cx=9.5, cy=29.8)
    m2 = _circle_pts(5.0, 5.1, m_segs, cx=9.5, cy=29.8)
    _ring_strip(mesh, m0, m1, earth_turf, smooth=True)
    _ring_strip(mesh, m1, m2, earth_turf, smooth=True)
    _cap_disc(mesh, m2, earth_turf, up=True)
    # Stone powder-magazine portal facing the courtyard (-Y)
    mesh.block(5.2, 18.8, -0.4, 5.4, 2.8, 3.3, granite_wall)
    mesh.block(5.2, 17.35, -0.2, 2.2, 0.3, 2.4, window_dark)
    if lod == 0:
        _arch_panel(mesh, 5.2, 17.50, 1.0, 0.0, 0.0, -1.0, 2.5,
                    -0.25, 2.35, 0.0, 0.04, window_dark, 6)
        for s in (-1.0, 1.0):
            mesh.block(5.2 + s * 1.48, 17.36, -0.4, 0.42, 0.6, 3.15,
                       granite_light)
        mesh.block(5.2, 17.30, 3.0, 3.6, 0.6, 0.45, granite_light)
        mesh.block(5.2, 17.15, -0.55, 4.0, 1.1, 0.35, coping_stone)

    # 6. New Arsenal (way/173090543: whitewashed L-shaped barrack/museum in east courtyard)
    # Main bar: cx=17.5, cy=2.5, 26.8 x 9.0 m, rotated -75.5 deg (runs roughly NNW-SSE in model space)
    _oriented_hall(
        mesh, 17.5, 2.5, 26.8, 9.0, -75.5, -0.5, 4.65, 8.35,
        arsenal_white, roof_iron_red, brick_trim, window_dark,
        hip_end=2.0, windows=5 if lod == 0 else 0,
    )
    if lod < 2:
        _ridge_cap(mesh, 17.5, 2.5, 26.8, -75.5, 8.35, roof_seam)
    # Short east wing of New Arsenal
    _oriented_hall(
        mesh, 23.4, -3.2, 10.6, 8.6, 14.5, -0.5, 4.65, 8.15,
        arsenal_white, roof_iron_red, brick_trim, window_dark,
        hip_end=1.8, windows=2 if lod == 0 else 0,
    )
    if lod < 2:
        _ridge_cap(mesh, 23.4, -3.2, 10.6, 14.5, 8.15, roof_seam)
    if lod == 0:
        _hall_details(mesh, 17.5, 2.5, 26.8, 9.0, -75.5, -0.5, 4.65,
                      8.35, brick_trim, arsenal_white, brick_trim,
                      window_dark, arcade=3)
        _hall_details(mesh, 23.4, -3.2, 10.6, 8.6, 14.5, -0.5, 4.65,
                      8.15, brick_trim, arsenal_white, brick_trim,
                      window_dark, arcade=2)

    # 7. Guardhouse Ruin Foundation (way/252237331: cx=-7.8, cy=-3.4, 14.6 x 8.5 m)
    if lod <= 1:
        _oriented_hall(
            mesh, -7.8, -3.4, 14.6, 8.5, -74.5, -0.5, 1.15, 1.25,
            granite_wall, granite_wall, granite_wall, window_dark,
            hip_end=0.0, windows=0,
        )

    # 8. LOD0 fine details on Round Tower (gatehouse buttress, dormer, standing seams, brick embrasures)
    if lod == 0:
        # Gatehouse stone buttresses flanking SE portal facing Old Arsenal
        mesh.block(tx + 7.6, ty - 5.4, -0.5, 3.4, 3.2, 4.3, granite_wall)
        mesh.block(tx + 6.4, ty - 6.8, -0.5, 1.8, 1.0, 2.8, window_dark)
        # Gabled dormer on conical roof
        mesh.block(tx + 5.1, ty - 2.0, 8.6, 1.5, 1.5, 1.4, cupola_timber)
        mesh.prism(
            [(tx + 4.2, ty - 2.9, 10.0), (tx + 6.0, ty - 2.9, 10.0),
             (tx + 6.0, ty - 1.1, 10.0), (tx + 4.2, ty - 1.1, 10.0)],
            [(tx + 4.2, ty - 2.0, 10.8), (tx + 6.0, ty - 2.0, 10.8),
             (tx + 6.0, ty - 2.0, 10.8), (tx + 4.2, ty - 2.0, 10.8)],
            roof_seam,
        )
        # Standing seam ribs on the conical roof.
        for i in range(0, t_segs, 2):
            ang = 2.0 * math.pi * i / t_segs
            ax, ay = tx + 9.65 * math.cos(ang), ty + 9.65 * math.sin(ang)
            bx, by = tx + 1.88 * math.cos(ang), ty + 1.88 * math.sin(ang)
            mesh.beam((ax, ay, 5.58), (bx, by, 12.88), 0.08, roof_seam, depth=0.07, sides=4)


export("korela-fortress", SIZE, build)
