"""Odessa National Academic Theatre of Opera and Ballet (spec 0010 R30a).

Ferdinand Fellner and Hermann Helmer, 1884-1887 (Viennese Neo-Baroque).
Standing intact in mid-1944 (Odessa was liberated on 10 April 1944; the
1925 stage fire had already been restored in 1926).

OSM anchor: way/28850133 in the pinned Ukraine extract (ukraine-261204.osm.pbf),
5,518.8 m2 footprint, oriented envelope 95.053 x 91.063 m with long edge
bearing 161.480 deg (+X SSE out the main front portico toward Theatre Square,
+Y ENE 90 deg left of +X).

Massing and heights cross-checked against the OSM building:part records
(way/423035491 flytower 37 m, way/423035492 ventilator 40.5 m, way/423035493
auditorium dome 25 m, way/423035494 lantern 31 m, way/1249731452-53 two-storey
main body 9 m / 17.5 m, way/1249731443 portico attic 24 m, way/1249731450/59
side porte-cocheres 6.5 m, way/541735443 NE 1-storey annex 5 m) and public-
domain / CC BY 2.0 / CC BY 4.0 reference photographs (see
docs/art/landmark-references.md).

Ground: central Odessa plateau is gently sloped (~50 m MSL); footings extend
5 m below grade (BASE = -5.0) with no protruding flat apron.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import column, figure

SIZE = (95.053, 91.063)
BASE = -5.0

# Symmetric building axis inside the envelope frame:
# The NE 1-storey utility annex (way/541735443) shifts the envelope's Y centre
# north-eastward, so the theatre's bilateral symmetry axis sits at (0, -4.4)
# rotated by -1.15 deg (front portico at +X).
SYM_Y = -4.40
SYM_DEG = -1.15
_CO = math.cos(math.radians(SYM_DEG))
_SI = math.sin(math.radians(SYM_DEG))


def to_world(u, v, z=None):
    x = u * _CO - v * _SI
    y = SYM_Y + u * _SI + v * _CO
    return (x, y) if z is None else (x, y, z)


def world_dir(du, dv):
    return (du * _CO - dv * _SI, du * _SI + dv * _CO)


def sym_frame(u0, v0, nu, nv):
    """Local face frame on the symmetric theatre body: (t_along, z, normal_out)."""
    wx, wy = to_world(u0, v0)
    nx, ny = world_dir(nu, nv)
    tx, ty = -ny, nx

    def at(s, z, p=0.0):
        return (wx + tx * s + nx * p, wy + ty * s + ny * p, z)

    return at


def add_sym_box(m, u, v, z, du, dv, h, mat, *, top=None):
    """Axis-aligned box in the theatre's symmetric (u, v) frame."""
    tdu, tdv = top or (du, dv)
    lo = [to_world(u + sx * du / 2, v + sy * dv / 2, z)
          for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    hi = [to_world(u + sx * tdu / 2, v + sy * tdv / 2, z + h)
          for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.prism(lo, hi, mat)


def add_sym_hip_roof(m, u0, u1, v0, v1, z, peak, mat, *, hip_u=2.5, hip_v=0.0, seam=None):
    """Pitched or hipped roof over rectangle [u0,u1] x [v0,v1]."""
    um, vm = (u0 + u1) / 2, (v0 + v1) / 2
    base = [to_world(u0, v0, z), to_world(u1, v0, z),
            to_world(u1, v1, z), to_world(u0, v1, z)]
    if hip_v > 0.0:
        ra = to_world(um, v0 + hip_v, peak)
        rb = to_world(um, v1 - hip_v, peak)
        m.add([*base, ra, rb],
              [(0, 1, 4), (1, 2, 5, 4), (2, 3, 5), (3, 0, 4, 5)], mat)
    else:
        ra = to_world(u0 + hip_u, vm, peak)
        rb = to_world(u1 - hip_u, vm, peak)
        m.add([*base, ra, rb],
              [(0, 1, 5, 4), (1, 2, 5), (2, 3, 4, 5), (3, 0, 4)], mat)
    if seam is not None:
        m.beam(ra, rb, 0.22, seam)


def add_parapet_strip(m, pts_ccw, z0, z1, thickness, mat):
    """Hollow perimeter balustrade along a CCW 2D polygon (leaves interior open for roofs)."""
    n = len(pts_ccw)
    # Compute inward offset per edge cleanly via averaged edge normals
    inner = []
    for i in range(n):
        ax, ay = pts_ccw[(i - 1) % n]
        bx, by = pts_ccw[i]
        cx, cy = pts_ccw[(i + 1) % n]
        d1x, d1y = bx - ax, by - ay
        d2x, d2y = cx - bx, cy - by
        l1 = max(1e-6, math.hypot(d1x, d1y))
        l2 = max(1e-6, math.hypot(d2x, d2y))
        # Inward normal of CCW edge (dx, dy) is (-dy, dx)
        n1x, n1y = -d1y / l1, d1x / l1
        n2x, n2y = -d2y / l2, d2x / l2
        nx, ny = n1x + n2x, n1y + n2y
        nl = math.hypot(nx, ny)
        if nl < 1e-4:
            nx, ny = n1x, n1y
            scale = thickness
        else:
            nx, ny = nx / nl, ny / nl
            dot = max(0.45, nx * n1x + ny * n1y)
            scale = min(thickness * 1.8, thickness / dot)
        inner.append((bx + nx * scale, by + ny * scale))

    verts = []
    faces = []
    for i in range(n):
        j = (i + 1) % n
        oa, ob = pts_ccw[i], pts_ccw[j]
        ia, ib = inner[i], inner[j]
        k = len(verts)
        verts.extend([
            (oa[0], oa[1], z0), (ob[0], ob[1], z0),
            (ob[0], ob[1], z1), (oa[0], oa[1], z1),
            (ia[0], ia[1], z0), (ib[0], ib[1], z0),
            (ib[0], ib[1], z1), (ia[0], ia[1], z1),
        ])
        faces.extend([
            (k + 0, k + 1, k + 2, k + 3),  # outer face
            (k + 5, k + 4, k + 7, k + 6),  # inner face
            (k + 3, k + 2, k + 6, k + 7),  # top cap
        ])
    m.add(verts, faces, mat)


def add_arched_opening(m, frame, s, z0, w, h, lod, pane, trim, *, arched=True, frame_w=0.18):
    """Arched or rectangular window/loggia opening on a face frame."""
    r = w / 2.0
    n = (8, 5, 4)[lod]
    if arched and h > r:
        spring = z0 + h - r
        pts = [(-r, z0), (r, z0)] + [
            (r * math.cos(i * math.pi / n), spring + r * math.sin(i * math.pi / n))
            for i in range(n + 1)
        ]
    else:
        pts = [(-r, z0), (r, z0), (r, z0 + h), (-r, z0 + h)]
    m.add([frame(s + x, z, 0.08) for x, z in pts], [tuple(range(len(pts)))], pane)
    if lod < 2:
        for a, b in zip(pts, pts[1:] + pts[:1]):
            m.beam(frame(s + a[0], a[1], 0.16), frame(s + b[0], b[1], 0.16), frame_w, trim)
        if lod == 0 and h > 2.4:
            m.beam(frame(s, z0, 0.14), frame(s, z0 + h - 0.15, 0.14), 0.10, trim)
            m.beam(frame(s - r, z0 + h * 0.45, 0.14), frame(s + r, z0 + h * 0.45, 0.14), 0.11, trim)


def add_elliptical_dome(m, cu, cv, z0, ru, rv, h, mat, seam, lod, *, ribs=16, power=0.86):
    """Smooth elliptical domed shell (never folds at apex) with standing seams."""
    segs = (32, 20, 12)[lod]
    rings_n = (10, 6, 4)[lod]
    levels = []
    for k in range(rings_n):
        t = (math.pi / 2.0) * (k / rings_n)
        zz = z0 + h * math.sin(t)
        scale = max(0.06, math.cos(t) ** power)
        levels.append((zz, ru * scale, rv * scale))
    levels.append((z0 + h, max(0.25, ru * 0.06), max(0.25, rv * 0.06)))

    verts = []
    for zz, a, b in levels:
        for i in range(segs):
            ang = math.tau * i / segs
            verts.append(to_world(cu + a * math.cos(ang), cv + b * math.sin(ang), zz))

    faces = []
    for k in range(len(levels) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j, (k + 1) * segs + j, (k + 1) * segs + i))
    top_start = (len(levels) - 1) * segs
    faces.append(tuple(range(top_start, top_start + segs)))
    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, faces, mat, smooth=True)

    n_ribs = ribs if lod == 0 else (ribs // 2 if lod == 1 else 0)
    for j in range(n_ribs):
        ang = math.tau * j / n_ribs
        ca, sa = math.cos(ang), math.sin(ang)
        pts = [to_world(cu + (a + 0.12) * ca, cv + (b + 0.12) * sa, zz)
               for zz, a, b in levels[:-1]]
        for p, q in zip(pts, pts[1:]):
            m.beam(p, q, 0.16, seam, depth=0.14)


def add_elliptical_drum(m, cu, cv, z0, z1, ru, rv, mat, lod, *, segs=None):
    n = segs or (32, 20, 12)[lod]
    lo = [to_world(cu + ru * math.cos(math.tau * i / n),
                   cv + rv * math.sin(math.tau * i / n), z0) for i in range(n)]
    hi = [to_world(cu + ru * math.cos(math.tau * i / n),
                   cv + rv * math.sin(math.tau * i / n), z1) for i in range(n)]
    m.prism(lo, hi, mat)


def horseshoe_outline(n_arc):
    """Clean CCW polygon matching way/28850133 main body."""
    cu, cv = 8.4, 0.0
    ru, rv = 30.2, 31.4
    pts = [(-46.8, -28.0), (-11.0, -28.0), (-11.0, -35.8), (8.6, -35.8)]
    for i in range(n_arc + 1):
        ang = -math.pi / 2.0 + math.pi * (i / n_arc)
        pts.append((cu + ru * math.cos(ang), cv + rv * math.sin(ang)))
    pts.extend([(8.6, 35.8), (-11.0, 35.8), (-11.0, 28.0), (-46.8, 28.0)])
    return pts


def add_arch_spandrel(m, u_lo, u_hi, v_lo, v_hi, z_spring, z_top, mat, lod, *, along_u=True):
    """Solid arch spandrel spanning [u_lo,u_hi] x [v_lo,v_hi] from z_spring to z_top."""
    n = (10, 6, 4)[lod]
    if along_u:
        # Arch opens across v (front portico)
        vm = (v_lo + v_hi) / 2.0
        r = (v_hi - v_lo) / 2.0
        rise = min(r, z_top - z_spring - 0.5)
        rim = [(vm + r * math.cos(math.pi * i / n), z_spring + rise * math.sin(math.pi * i / n))
               for i in range(n + 1)]
        for (va, za), (vb, zb) in zip(rim, rim[1:]):
            lo = [to_world(u_lo, vb, zb), to_world(u_hi, vb, zb),
                  to_world(u_hi, va, za), to_world(u_lo, va, za)]
            hi = [to_world(u_lo, vb, z_top), to_world(u_hi, vb, z_top),
                  to_world(u_hi, va, z_top), to_world(u_lo, va, z_top)]
            m.prism(lo, hi, mat)
    else:
        # Arch opens across u (side porte-cochere)
        um = (u_lo + u_hi) / 2.0
        r = (u_hi - u_lo) / 2.0
        rise = min(r, z_top - z_spring - 0.4)
        rim = [(um + r * math.cos(math.pi * i / n), z_spring + rise * math.sin(math.pi * i / n))
               for i in range(n + 1)]
        for (ua, za), (ub, zb) in zip(rim, rim[1:]):
            lo = [to_world(ua, v_lo, za), to_world(ub, v_lo, zb),
                  to_world(ub, v_hi, zb), to_world(ua, v_hi, za)]
            hi = [to_world(ua, v_lo, z_top), to_world(ub, v_lo, z_top),
                  to_world(ub, v_hi, z_top), to_world(ua, v_hi, z_top)]
            m.prism(lo, hi, mat)


def build_front_portico(m, lod, wall, rustic, trim, roof, glass, dark, gold):
    """Grand Viennese Baroque projecting front triumphal-arch portico + Melpomene chariot."""
    # Ground floor rusticated triumphal arch base (z = BASE..9.5)
    for sv in (-1, 1):
        add_sym_box(m, 42.2, sv * 4.75, BASE, 8.8, 3.9, 9.5 - BASE, rustic)
        # Front statue pedestals (matching OSM ring stubs at u ~ 47)
        add_sym_box(m, 47.0, sv * 5.25, BASE, 1.8, 2.2, 2.8 - BASE, trim)
        if lod < 2:
            f_ped = sym_frame(47.2, sv * 5.25, 1, 0)
            figure(m, f_ped, 0.0, 2.8, 3.4, trim, lod, pose=0 if sv < 0 else 1, depth=0.1)
    # True semicircular ground-floor entrance arch spandrel (z = 4.6..9.5)
    add_arch_spandrel(m, 37.8, 46.6, -2.8, 2.8, 4.6, 9.5, rustic, lod, along_u=True)
    # Recessed vestibule back wall + dark double entrance portal
    add_sym_box(m, 39.2, 0.0, BASE, 2.6, 13.2, 9.5 - BASE, rustic)
    f_ent = sym_frame(40.5, 0.0, 1, 0)
    add_arched_opening(m, f_ent, 0.0, 0.2, 4.4, 6.4, lod, dark, trim, arched=True, frame_w=0.20)
    # Cornice belt & loggia balustrade (z = 9.3..11.45)
    add_sym_box(m, 42.3, 0.0, 9.3, 9.4, 14.2, 0.8, trim)
    add_sym_box(m, 45.8, 0.0, 10.1, 0.65, 6.2, 1.35, trim)

    # Upper grand open loggia (z = 10.1..19.8)
    add_sym_box(m, 39.2, 0.0, 10.1, 2.8, 13.4, 9.7, wall)
    f_log = sym_frame(40.6, 0.0, 1, 0)
    add_arched_opening(m, f_log, 0.0, 10.6, 4.8, 7.6, lod, glass, trim, arched=True, frame_w=0.20)
    for sv in (-1, 1):
        add_sym_box(m, 41.2, sv * 5.2, 10.1, 3.6, 2.8, 9.7, wall)
        # Paired giant Ionic columns on the front corners (ornate fluting at LOD0)
        for dv_col in (-1.05, 1.05):
            cx, cy = to_world(45.6, sv * 4.75 + dv_col)
            column(m, cx, cy, 10.1, 9.5, 0.56, trim, trim, lod, ornate=(lod == 0))
        cx2, cy2 = to_world(43.2, sv * 5.8)
        column(m, cx2, cy2, 10.1, 9.5, 0.48, trim, trim, lod, ornate=False)
    # True grand triumphal-arch spandrel framing the upper loggia (z = 16.0..19.8)
    add_arch_spandrel(m, 40.5, 46.5, -3.1, 3.1, 15.8, 19.8, wall, lod, along_u=True)
    # Projecting entablature cornice
    add_sym_box(m, 42.4, 0.0, 19.8, 10.0, 14.8, 1.1, trim)

    # High Baroque attic story (z = 20.9..24.8) with low cap roof behind parapet
    add_sym_box(m, 42.1, 0.0, 20.9, 8.0, 12.6, 3.6, wall)
    add_sym_box(m, 42.1, 0.0, 24.4, 8.6, 13.2, 0.65, trim)
    add_sym_hip_roof(m, 38.4, 45.6, -5.8, 5.8, 24.9, 25.8, roof, hip_u=1.8)
    # Stepped plinth for Melpomene's chariot
    add_sym_box(m, 43.2, 0.0, 25.0, 4.4, 7.6, 1.1, trim)
    f_att = sym_frame(46.15, 0.0, 1, 0)
    add_arched_opening(m, f_att, 0.0, 21.6, 7.2, 2.0, lod, trim, wall, arched=False, frame_w=0.16)

    # Flanking attic corner sculptural groups
    for sv in (-1, 1):
        add_sym_box(m, 45.6, sv * 5.0, 20.9, 2.0, 2.6, 1.1, trim)
        if lod < 2:
            fg = sym_frame(45.8, sv * 5.0, 1, 0)
            figure(m, fg, 0.0, 22.0, 2.9, trim, lod, pose=0 if sv < 0 else 1, depth=0.05)

    # Crowning Melpomene in her chariot drawn by four panthers (z = 26.1..30.0)
    add_sym_box(m, 43.2, 0.0, 26.1, 2.4, 3.0, 1.2, trim)
    f_mel = sym_frame(43.8, 0.0, 1, 0)
    figure(m, f_mel, 0.0, 26.9, 3.2, trim, lod, pose=1, depth=0.1)
    tx, ty = to_world(43.9, 0.55)
    m.beam((tx, ty, 28.9), (tx, ty, 30.2), 0.16, gold, sides=6)
    if lod < 2:
        for k in range(6):
            a0 = math.pi * (k / 6.0)
            a1 = math.pi * ((k + 1) / 6.0)
            p0 = to_world(43.5, -0.3 + 1.35 * math.cos(a0), 28.3 + 1.55 * math.sin(a0))
            p1 = to_world(43.5, -0.3 + 1.35 * math.cos(a1), 28.3 + 1.55 * math.sin(a1))
            m.beam(p0, p1, 0.22, trim, sides=5)
        for pv in (-2.9, -1.6, 1.6, 2.9):
            p_base = to_world(43.8, pv, 26.2)
            p_head = to_world(44.6, pv + (0.35 if pv > 0 else -0.35), 27.7)
            m.beam(p_base, p_head, 0.55, trim, sides=6, end_width=0.38)


def build_side_pavilions(m, lod, wall, rustic, trim, roof, seam, glass, dark):
    """Symmetric SW and NE side pavilions with 3-arch carriage porches (porte-cocheres)."""
    for sv in (-1, 1):
        v_wall = sv * 35.8
        v_porch_mid = sv * 38.6
        # Ground-floor projecting 3-arch porte-cochere (u = -10.4..8.8, height 6.6 m)
        piers = (-9.6, -3.5, 2.5, 8.2)
        for u_pier in piers:
            add_sym_box(m, u_pier, sv * 40.5, BASE, 1.5, 1.8, 6.0 - BASE, rustic)
            add_sym_box(m, u_pier, sv * 38.6, 5.2, 1.4, 5.4, 0.9, rustic)
        # 3 arched spandrels along the outer face of the carriage porch!
        v_a, v_b = (39.6, 41.4) if sv > 0 else (-41.4, -39.6)
        for ua, ub in zip(piers, piers[1:]):
            add_arch_spandrel(m, ua + 0.65, ub - 0.65, v_a, v_b, 3.6, 6.0, rustic, lod, along_u=False)
        # Porte-cochere upper terrace deck + balustrade (z = 5.8..7.5)
        add_sym_box(m, -0.7, v_porch_mid, 5.8, 19.6, 5.8, 0.85, trim)
        if lod < 2:
            add_sym_box(m, -0.7, sv * 41.2, 6.65, 19.6, 0.45, 0.95, trim)
            for u_end in (-10.3, 8.9):
                add_sym_box(m, u_end, v_porch_mid, 6.65, 0.45, 5.6, 0.95, trim)
        # Recessed dark ground arches
        f_g = sym_frame(-0.7, v_wall, 0, sv)
        for s_off in (-6.0, 0.0, 6.0):
            add_arched_opening(m, f_g, s_off, 0.3, 3.8, 5.2, lod, dark, trim, arched=True)

        # Upper pavilion grand 3-bay facade (z = 9.5..18.2)
        f_u = sym_frame(-0.7, v_wall, 0, sv)
        for s_off in (-6.0, 0.0, 6.0):
            add_arched_opening(m, f_u, s_off, 10.6, 3.6, 6.0, lod, glass, trim, arched=True)
        if lod < 2:
            for u_col in (-9.4, -3.8, -3.0, 2.0, 2.8, 8.0):
                cx, cy = to_world(u_col, sv * 36.2)
                column(m, cx, cy, 9.6, 8.0, 0.36, trim, trim, lod, ornate=False)
            if lod == 0:
                for u_st in (-8.5, -3.4, 2.4, 7.6):
                    fs = sym_frame(u_st, sv * 35.8, 0, sv)
                    figure(m, fs, 0.0, 19.3, 1.9, trim, lod, pose=int(abs(u_st)) % 2)

        # Separate pitched hipped zinc roof over each side pavilion (z = 17.8..21.5)
        v_lo, v_hi = (26.5, 35.6) if sv > 0 else (-35.6, -26.5)
        add_sym_hip_roof(m, -10.8, 8.4, v_lo, v_hi, 17.8, 21.5, roof, hip_u=2.8, seam=seam)


def build_rotunda_facade(m, lod, trim, glass, dark):
    """Articulation around the curved semicircular front rotunda (columns, arches, statues)."""
    if lod == 2:
        return
    cu, cv = 8.4, 0.0
    ru, rv = 30.35, 31.55
    n_bays = 12 if lod == 0 else 6
    for i in range(n_bays):
        ang = -math.pi / 2.0 + math.pi * ((i + 0.5) / n_bays)
        if abs(ang) < math.radians(17.5):
            continue
        ca, sa = math.cos(ang), math.sin(ang)
        u_bay = cu + ru * ca
        v_bay = cv + rv * sa
        nu, nv = ca / ru, sa / rv
        nl = math.hypot(nu, nv)
        nu, nv = nu / nl, nv / nl
        f = sym_frame(u_bay, v_bay, nu, nv)
        add_arched_opening(m, f, 0.0, 1.6, 2.8, 5.4, lod, dark, trim, arched=False, frame_w=0.14)
        add_arched_opening(m, f, 0.0, 10.6, 3.0, 5.8, lod, glass, trim, arched=True, frame_w=0.16)
        if lod == 0:
            for s_off in (-2.05, 2.05):
                px, py, _ = f(s_off, 0.0, 0.45)
                column(m, px, py, 9.6, 7.9, 0.34, trim, trim, lod, ornate=False)
            if i % 2 == 0:
                figure(m, f, 0.0, 19.3, 1.8, trim, lod, pose=i % 2, depth=0.1)


def build_auditorium_dome(m, lod, wall, trim, dome_mat, seam, glass, gold):
    """Iconic ribbed elliptical auditorium cupola + glazed lantern."""
    cu, cv = 5.5, 0.0
    ru, rv = 19.5, 17.8
    # Raised elliptical collar/drum above ambulatory roof (z = 17.4..19.8)
    add_elliptical_drum(m, cu, cv, 17.4, 19.4, ru + 0.4, rv + 0.4, wall, lod)
    add_elliptical_drum(m, cu, cv, 19.2, 20.0, ru + 0.9, rv + 0.9, trim, lod)
    # Main curved ribbed elliptical dome (z = 19.8..28.2)
    add_elliptical_dome(m, cu, cv, 19.8, ru, rv, 8.4, dome_mat, seam, lod, ribs=16, power=0.86)

    # Glazed oval/round lantern cupola atop the dome (z = 27.8..33.6)
    lru, lrv = 4.4, 3.9
    add_elliptical_drum(m, cu, cv, 27.6, 28.3, lru + 0.35, lrv + 0.35, trim, lod, segs=(16, 12, 8)[lod])
    add_elliptical_drum(m, cu, cv, 28.3, 30.8, lru, lrv, glass, lod, segs=(16, 12, 8)[lod])
    if lod < 2:
        n_mull = 12 if lod == 0 else 8
        for i in range(n_mull):
            a = math.tau * i / n_mull
            px, py = to_world(cu + (lru + 0.08) * math.cos(a), cv + (lrv + 0.08) * math.sin(a))
            m.beam((px, py, 28.3), (px, py, 30.9), 0.24, trim, sides=4)
    add_elliptical_drum(m, cu, cv, 30.7, 31.2, lru + 0.3, lrv + 0.3, trim, lod, segs=(16, 12, 8)[lod])
    add_elliptical_dome(m, cu, cv, 31.1, lru, lrv, 2.3, dome_mat, seam, lod, ribs=8, power=0.90)
    fx, fy = to_world(cu, cv)
    m.beam((fx, fy, 33.3), (fx, fy, 34.7), 0.16, gold, sides=6)


def build_stagehouse_and_rear(m, lod, wall, rustic, trim, roof, seam, glass, dark):
    """Tall rectangular flytower (37 m), twin skyline chimney-obelisks, and rear wings."""
    # Stagehouse / flytower: u = -34.5..-9.8, v = -18.0..18.0 (24.7 x 36.0 m)
    add_sym_box(m, -22.15, 0.0, 17.4, 24.7, 36.0, 15.1, wall)
    add_sym_box(m, -22.15, 0.0, 24.2, 25.3, 36.6, 0.55, trim)
    add_sym_box(m, -22.15, 0.0, 32.0, 25.6, 36.9, 1.0, trim)
    # Hollow parapet around flytower roof (leaves zinc hipped roof fully visible!)
    ft_ring = [to_world(u, v) for u, v in (
        (-34.5, -18.0), (-9.8, -18.0), (-9.8, 18.0), (-34.5, 18.0)
    )]
    add_parapet_strip(m, ft_ring, 33.0, 33.9, 0.65, trim)

    # Distinct gabled/hipped zinc flytower roof (z = 32.8..37.5)
    add_sym_hip_roof(m, -34.3, -10.0, -17.8, 17.8, 32.8, 37.5, roof, hip_v=3.2, seam=seam)
    # Central stagehouse ventilation turret / skylight (way/423035492, height 40.5 m)
    add_sym_box(m, -22.2, 0.0, 36.8, 7.6, 8.2, 2.4, wall)
    add_sym_hip_roof(m, -26.0, -18.4, -4.1, 4.1, 39.2, 40.5, roof, hip_u=1.6, seam=seam)

    # Twin prominent front-corner chimney/obelisk turrets (visible behind portico in ref_04.jpg!)
    for sv in (-1, 1):
        tu, tv = -11.4, sv * 15.6
        add_sym_box(m, tu, tv, 32.5, 2.4, 2.4, 2.4, wall)
        add_sym_box(m, tu, tv, 34.9, 1.7, 1.7, 3.6, trim)
        add_sym_box(m, tu, tv, 38.5, 2.1, 2.1, 0.5, trim)
        if lod < 2:
            tx, ty = to_world(tu, tv)
            m.beam((tx, ty, 39.0), (tx, ty, 40.8), 0.14, trim, sides=4)

    # Stagehouse upper window bays on sides & rear
    if lod < 2:
        for sv in (-1, 1):
            fs = sym_frame(-22.15, sv * 18.0, 0, sv)
            for s_off in (-8.0, -2.7, 2.7, 8.0):
                add_arched_opening(m, fs, s_off, 25.6, 2.4, 4.4, lod, glass, trim, arched=False)
                add_arched_opening(m, fs, s_off, 19.2, 2.4, 3.6, lod, glass, trim, arched=False)
        fr = sym_frame(-34.5, 0.0, -1, 0)
        for s_off in (-12.0, -6.0, 0.0, 6.0, 12.0):
            add_arched_opening(m, fr, s_off, 25.6, 2.4, 4.4, lod, glass, trim, arched=False)

    # Rear backstage wing pitched zinc roofs (now fully visible above z = 17.5!)
    # Central raised backstage block (way/1249731444: u = -46.6..-34.5, v = -10.5..10.5, height 20-21.8 m)
    add_sym_box(m, -40.55, 0.0, 17.4, 12.1, 21.0, 1.6, wall)
    add_sym_hip_roof(m, -46.6, -34.5, -10.5, 10.5, 19.0, 22.0, roof, hip_v=2.2, seam=seam)
    # Flanking backstage corner roofs (v = -27.8..-10.5 and +10.5..+27.8)
    for sv in (-1, 1):
        v_lo, v_hi = (10.5, 27.6) if sv > 0 else (-27.6, -10.5)
        add_sym_hip_roof(m, -46.6, -34.5, v_lo, v_hi, 17.7, 20.8, roof, hip_v=2.2, seam=seam)
    # Side flanking wing roofs alongside flytower (u = -34.5..-10.8, v = ±18..±27.6)
    for sv in (-1, 1):
        v_lo, v_hi = (18.0, 27.6) if sv > 0 else (-27.6, -18.0)
        add_sym_hip_roof(m, -34.5, -10.8, v_lo, v_hi, 17.7, 20.8, roof, hip_u=2.4, seam=seam)

    # Backstage & flank window rows
    if lod < 2:
        for sv in (-1, 1):
            ff = sym_frame(-28.8, sv * 28.0, 0, sv)
            for s_off in (-13.0, -7.8, -2.6, 2.6, 7.8, 13.0):
                add_arched_opening(m, ff, s_off, 2.0, 1.8, 4.2, lod, dark, trim, arched=True)
                add_arched_opening(m, ff, s_off, 10.6, 1.9, 4.8, lod, glass, trim, arched=False)
        fb = sym_frame(-46.8, 0.0, -1, 0)
        for s_off in (-22.0, -15.5, -9.0, -3.0, 3.0, 9.0, 15.5, 22.0):
            add_arched_opening(m, fb, s_off, 2.0, 1.8, 4.2, lod, dark, trim, arched=True)
            add_arched_opening(m, fb, s_off, 10.6, 1.9, 4.8, lod, glass, trim, arched=False)

    # Low 1-storey NE utility annex (way/541735443, x = -47.5..-34.6, y = 26.4..45.5, height 5 m)
    m.block(-41.05, 35.95, BASE, 12.6, 19.0, 5.2 - BASE, rustic)
    m.block(-41.05, 35.95, 4.9, 13.0, 19.4, 0.45, trim)
    a_lo = [(-47.35, 26.45, 5.35), (-34.75, 26.45, 5.35),
            (-34.75, 45.45, 5.35), (-47.35, 45.45, 5.35)]
    a_ra, a_rb = (-41.05, 29.0, 6.8), (-41.05, 42.9, 6.8)
    m.add([*a_lo, a_ra, a_rb],
          [(0, 1, 4), (1, 2, 5, 4), (2, 3, 5), (3, 0, 4, 5)], roof)


def build(mesh, lod):
    # Warm Odessa limestone & patinated zinc palette tuned for Godot Forward+ noon sun
    # (PD Odessa Opera Theatre 2016 G1.jpg: warm ochre-cream walls, paler ivory trim).
    rustic = material("Odessa rusticated stone", (0.26, 0.215, 0.155), 0.93)
    wall = material("Odessa Baroque limestone", (0.35, 0.290, 0.200), 0.89)
    trim = material("Carved cream limestone", (0.44, 0.385, 0.300), 0.84)
    dome_mat = material("Patinated zinc dome", (0.24, 0.30, 0.30), 0.56, 0.24)
    seam = material("Zinc standing seams", (0.34, 0.40, 0.39), 0.60, 0.22)
    roof = material("Weathered zinc roof", (0.21, 0.24, 0.26), 0.72, 0.16)
    glass = material("Theatre glazing", (0.06, 0.08, 0.10), 0.36, 0.12, double_sided=True)
    dark = material("Loggia shadow", (0.06, 0.055, 0.05), 0.96, double_sided=True)
    gold = material("Gilded accents", (0.78, 0.60, 0.20), 0.38, 0.80)
    plinth = material("Earth footings", (0.33, 0.31, 0.27), 0.97)

    # 1. Main horseshoe + rear body prism (follows OSM way/28850133 outer plan)
    n_arc = (24, 16, 10)[lod]
    outline = horseshoe_outline(n_arc)
    w_pts = [to_world(u, v) for u, v in outline]

    # Below-grade earth-toned footings (no protruding bright slab)
    mesh.prism([(x, y, BASE) for x, y in w_pts], [(x, y, 0.0) for x, y in w_pts], plinth)
    # Rusticated ground floor (z = 0..9.0 m)
    mesh.prism([(x, y, 0.0) for x, y in w_pts], [(x, y, 9.0) for x, y in w_pts], rustic)
    cx_o = sum(x for x, _ in w_pts) / len(w_pts)
    cy_o = sum(y for _, y in w_pts) / len(w_pts)

    def expand(pts, d):
        out = []
        for x, y in pts:
            dx, dy = x - cx_o, y - cy_o
            l = max(1e-6, math.hypot(dx, dy))
            out.append((x + dx * d / l, y + dy * d / l))
        return out

    # Mid belt cornice (z = 9.0..9.65 m)
    belt = expand(w_pts, 0.35)
    mesh.prism([(x, y, 9.0) for x, y in belt], [(x, y, 9.65) for x, y in belt], trim)
    # Upper Baroque storey (z = 9.65..17.5 m) — top deck is dark zinc roof base at 17.5 m
    mesh.prism([(x, y, 9.65) for x, y in w_pts], [(x, y, 17.5) for x, y in w_pts], wall)
    # Thin zinc roof flashing over the flat inner gutters at 17.55 m
    mesh.prism([(x, y, 17.48) for x, y in w_pts], [(x, y, 17.65) for x, y in w_pts], roof)
    # Hollow perimeter cornice + rooftop balustrade (leaves sloped zinc roofs completely open!)
    add_parapet_strip(mesh, expand(w_pts, 0.45), 17.5, 18.35, 1.0, trim)
    add_parapet_strip(mesh, w_pts, 18.35, 19.35, 0.65, trim)

    # Sloped zinc ambulatory roof over the semicircular foyer (z = 17.9 at eaves -> 20.1 at dome drum)
    amb_n = (24, 16, 10)[lod]
    cu, cv = 8.4, 0.0
    a_out = [to_world(cu + 29.7 * math.cos(-math.pi / 2 + math.pi * i / amb_n),
                      cv + 30.9 * math.sin(-math.pi / 2 + math.pi * i / amb_n), 18.0)
             for i in range(amb_n + 1)]
    a_in = [to_world(5.5 + 19.3 * math.cos(-math.pi / 2 + math.pi * i / amb_n),
                     0.0 + 17.6 * math.sin(-math.pi / 2 + math.pi * i / amb_n), 20.2)
            for i in range(amb_n + 1)]
    mesh.add([*a_out, *a_in],
             [(i, i + 1, amb_n + 1 + i + 1, amb_n + 1 + i) for i in range(amb_n)], roof)
    # Radial standing seams on the curved ambulatory roof
    if lod == 0:
        for i in range(1, amb_n, 2):
            mesh.beam(a_out[i], a_in[i], 0.12, seam)

    # 2. Front triumphal-arch portico + Melpomene chariot
    build_front_portico(mesh, lod, wall, rustic, trim, roof, glass, dark, gold)

    # 3. Semicircular front rotunda articulation
    build_rotunda_facade(mesh, lod, trim, glass, dark)

    # 4. Side pavilions + 3-arch porte-cocheres
    build_side_pavilions(mesh, lod, wall, rustic, trim, roof, seam, glass, dark)

    # 5. Ribbed elliptical auditorium dome + glazed lantern
    build_auditorium_dome(mesh, lod, wall, trim, dome_mat, seam, glass, gold)

    # 6. Tall flytower (37 m) + twin obelisk chimneys + rear backstage wings & NE annex
    build_stagehouse_and_rear(mesh, lod, wall, rustic, trim, roof, seam, glass, dark)


if __name__ == "__main__":
    export("odessa-opera", SIZE, build, grade=(44.0, -4.5))
