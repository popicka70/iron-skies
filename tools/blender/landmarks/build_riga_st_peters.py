"""St Peter's Church (Svetas Petera baznica) — Riga, Latvia, mid-1944 burnt ruin (spec 0010 R20a, baltics-1944).

13th-15th century Baltic Brick Gothic three-aisled basilica with ambulatory
chevet and late-17th-century Gotland sandstone west portals (88.8 x 43.7 m;
nave vault originally 30 m; Bindenschu's Baroque timber spire stood 123 m).

Mid-1944 state: ROOFLESS BURNT RUIN WITHOUT SPIRE. On 29 June 1941, German
artillery fire during the capture of Riga ignited the timber spire, which
collapsed and gutted the church, collapsing the nave vaults and destroying
all roofs. The church stood as an open, soot-blackened red-brick shell topped
only by the hollow ~51 m octagonal brick tower stump throughout 1941-1945 (verified
against the CC BY 4.0 wartime photograph of Riga Old Town and St Peter's Church,
1939-1945); reconstruction did not begin until 1967-1973.

Round 38 (wave 38A, model-only polish): fire-darkened Baltic brick, deeply recessed
limestone West Portal mouldings with gablets, blind trefoil/pointed arcading, stepped
flying buttresses with weatherings and pinnacles, empty shattered Gothic lancet
tracery along the nave/choir clerestory, soot-stained upper brick parapets, exposed
interior pier stubs, vault springers, fallen brick rubble heaps, and a solid -10 m
limestone plinth skirt. Footprint, origin, heading, the spireless stump and the
51.6 m apex are unchanged.

OSM anchor: way/45069779 in latvia-261204.osm.pbf; oriented envelope
88.812 x 43.674 m, long-edge bearing 61.2397 deg (+X ENE toward east chevet,
-X WSW west facade and tower).

Height source: europe-30m-tiles-1944 (tile 53,12; H0 = 11.27 m MSL, ring
range 10.02..12.90 m MSL). Deep -10.0 m limestone footings, grounded at west
portal (-43.0, -3.0).
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (88.812, 43.674)
BASE = -10.0
CY = -3.0  # Main nave & tower centerline inside way/45069779
FLOOR = 0.45


def make_materials():
    return {
        # Deep aged Baltic red-brown brick (linear RGB calibrated from in-game noon capture)
        "brick": material("RigaPeterBrick", (0.185, 0.036, 0.018), 0.92),
        # Fire-sooted upper brick walls & hollow octagonal tower stump
        "brick_soot": material("RigaPeterSootBrick", (0.078, 0.030, 0.020), 0.96),
        # Fractured brick core / heat-reddened inner faces
        "brick_core": material("RigaPeterCoreBrick", (0.255, 0.075, 0.042), 0.95),
        "plinth": material("RigaPeterPlinth", (0.155, 0.140, 0.118), 0.96),
        # Pale weathered Gotland sandstone (Baroque west portals & cornices)
        "sandstone": material("RigaPeterSandstone", (0.350, 0.310, 0.240), 0.89),
        # Fallen vault rubble and charred timber debris inside the gutted shell
        "rubble": material("RigaPeterRubble", (0.105, 0.052, 0.036), 0.97),
        "char": material("RigaPeterCharred", (0.038, 0.034, 0.032), 0.96),
        "void": material("RigaPeterVoid", (0.030, 0.025, 0.022), 0.98, double_sided=True),
    }


def _pt(cx, cy, ang_deg, u, v=0.0):
    r = math.radians(ang_deg)
    return (cx + u * math.cos(r) - v * math.sin(r), cy + u * math.sin(r) + v * math.cos(r))


def rb(m, cx, cy, ang_deg, length, thick, z0, z1, mat):
    hl, hw = length * 0.5, thick * 0.5
    corners = [(-hl, -hw), (hl, -hw), (hl, hw), (-hl, hw)]
    lo = [(*_pt(cx, cy, ang_deg, lx, ly), z0) for lx, ly in corners]
    hi = [(*_pt(cx, cy, ang_deg, lx, ly), z1) for lx, ly in corners]
    m.prism(lo, hi, mat)


def stone_seg(m, a, b, normal, width, depth, mat):
    ax, ay, az = a
    bx, by, bz = b
    axis = (bx - ax, by - ay, bz - az)
    L = math.sqrt(sum(c * c for c in axis))
    if L < 1e-4:
        return
    axis = tuple(c / L for c in axis)
    nx, ny, nz = normal
    px = ny * axis[2] - nz * axis[1]
    py = nz * axis[0] - nx * axis[2]
    pz = nx * axis[1] - ny * axis[0]
    pl = math.sqrt(px * px + py * py + pz * pz) or 1.0
    px, py, pz = px / pl, py / pl, pz / pl
    hw, hd = width * 0.5, depth * 0.5
    lo, hi = [], []
    for s in (-1, 1):
        for t in (-1, 1):
            ox, oy, oz = nx * hd * t + px * hw * s, ny * hd * t + py * hw * s, nz * hd * t + pz * hw * s
            lo.append((ax + ox, ay + oy, az + oz))
            hi.append((bx + ox, by + oy, bz + oz))
    m.prism([lo[0], lo[1], lo[3], lo[2]], [hi[0], hi[1], hi[3], hi[2]], mat)


def pointed_outline(uh, z0, spring, *, n=7):
    apex = spring + math.sqrt(3.0) * uh
    pts = [(-uh, z0), (uh, z0), (uh, spring)]
    for k in range(1, n + 1):
        a = math.radians(60.0) * k / n
        pts.append((-uh + 2 * uh * math.cos(a), spring + 2 * uh * math.sin(a)))
    for k in range(1, n):
        a = math.radians(120.0 + 60.0 * k / n)
        pts.append((uh + 2 * uh * math.cos(a), spring + 2 * uh * math.sin(a)))
    pts.append((-uh, spring))
    return pts, apex


def face_panel(m, cx, cy, ang_deg, side, thick, outline, mat):
    r = math.radians(ang_deg)
    ca, sa = math.cos(r), math.sin(r)
    nx, ny = -sa * side, ca * side
    off = abs(thick) * 0.5 + 0.03 if thick else 0.03
    ox, oy = cx + nx * off, cy + ny * off
    verts = [(ox + ca * u, oy + sa * u, z) for u, z in outline]
    cu = sum(u for u, _ in outline) / len(outline)
    cz = sum(z for _, z in outline) / len(outline)
    verts.append((ox + ca * cu, oy + sa * cu, cz))
    c = len(verts) - 1
    faces = [(c, i, (i + 1) % (len(verts) - 1)) for i in range(len(verts) - 1)]
    m.add(verts, faces, mat)


def pointed_ring(m, cx, cy, ang_deg, side, thick, uh, z0, spring, mat, *, lodge=0.16, n=7):
    r = math.radians(ang_deg)
    ca, sa = math.cos(r), math.sin(r)
    nx, ny = -sa * side, ca * side
    ox, oy = cx + nx * (abs(thick) * 0.5 + lodge * 0.5), cy + ny * (abs(thick) * 0.5 + lodge * 0.5)
    outline, _ = pointed_outline(uh, z0, spring, n=n)
    pts = [(ox + ca * u, oy + sa * u, z) for u, z in outline[:3]]
    for k in range(1, n + 1):
        a = math.radians(60.0) * k / n
        pts.append((ox + ca * (-uh + 2 * uh * math.cos(a)),
                    oy + sa * (-uh + 2 * uh * math.cos(a)),
                    spring + 2 * uh * math.sin(a)))
    for k in range(1, n):
        a = math.radians(120.0 + 60.0 * k / n)
        pts.append((ox + ca * (uh + 2 * uh * math.cos(a)),
                    oy + sa * (uh + 2 * uh * math.cos(a)),
                    spring + 2 * uh * math.sin(a)))
    pts.append((ox + ca * -uh, oy + sa * -uh, z0))
    pts.append((ox + ca * uh, oy + sa * uh, z0))
    normal = (nx, ny, 0.0)
    for a, b in zip(pts, pts[1:]):
        stone_seg(m, a, b, normal, 0.58, 0.36, mat)


def lancet(m, cx, cy, ang_deg, side, thick, uh, z0, spring, mats, *,
           mullion=True, transom=False, shattered=False, sill=True):
    outline, apex = pointed_outline(uh, z0, spring)
    face_panel(m, cx, cy, ang_deg, side, thick, outline, mats["void"])
    pointed_ring(m, cx, cy, ang_deg, side, thick, uh, z0, spring, mats["sandstone"])
    if sill:
        fx, fy = _pt(cx, cy, ang_deg, 0.0, 0.0)
        r = math.radians(ang_deg)
        nx, ny = -math.sin(r) * side, math.cos(r) * side
        rb(m, cx + nx * (abs(thick) * 0.5 + 0.10), cy + ny * (abs(thick) * 0.5 + 0.10),
           ang_deg, 2 * uh + 0.7, 0.34, z0 - 0.24, z0, mats["sandstone"])
    if mullion:
        r = math.radians(ang_deg)
        ca, sa = math.cos(r), math.sin(r)
        nx, ny = -sa * side, ca * side
        h = (apex - z0) * (0.62 if shattered else 0.92)
        rb(m, cx + nx * (abs(thick) * 0.5 + 0.10), cy + ny * (abs(thick) * 0.5 + 0.10),
           ang_deg, 0.28, 0.26, z0, z0 + h, mats["sandstone"])
        if transom and not shattered:
            rb(m, cx + nx * (abs(thick) * 0.5 + 0.10), cy + ny * (abs(thick) * 0.5 + 0.10),
               ang_deg, 2 * uh, 0.24, z0 + (apex - z0) * 0.52, z0 + (apex - z0) * 0.52 + 0.24,
               mats["sandstone"])


def gablet(m, cx, cy, ang_deg, side, thick, uh, z0, rise, mat):
    r = math.radians(ang_deg)
    ca, sa = math.cos(r), math.sin(r)
    nx, ny = -sa * side, ca * side
    off = abs(thick) * 0.5
    profile = [(-uh, z0), (uh, z0), (0.0, z0 + rise)]
    lo = [(cx + nx * (off - 0.05) + ca * u, cy + ny * (off - 0.05) + sa * u, z) for u, z in profile]
    hi = [(cx + nx * (off + 0.42) + ca * u, cy + ny * (off + 0.42) + sa * u, z) for u, z in profile]
    m.prism(lo, hi, mat)
    # crockets and finial
    for k in (0.22, 0.48, 0.72):
        for s in (-1, 1):
            u = s * uh * (1.0 - k)
            z = z0 + rise * k
            px = cx + nx * (off + 0.30) + ca * u
            py = cy + ny * (off + 0.30) + sa * u
            m.block(px, py, z - 0.18, 0.34, 0.34, 0.36, mat)
    m.block(cx + nx * (off + 0.18), cy + ny * (off + 0.18), z0 + rise - 0.15,
            0.36, 0.36, 1.05, mat, top=(0.10, 0.10))


def stepped_buttress(m, cx, cy, ang_deg, side, thick, z0, z1, mats):
    r = math.radians(ang_deg)
    nx, ny = -math.sin(r) * side, math.cos(r) * side
    fx, fy = cx + nx * abs(thick) * 0.5, cy + ny * abs(thick) * 0.5
    stages = ((0.20, 1.25, 2.3), (0.42, 1.00, 1.8), (0.60, 0.80, 1.25))
    for k, (off, depth, width) in enumerate(stages):
        za = z0 + (z1 - z0) * (0.0 if k == 0 else 0.25 + 0.18 * (k - 1))
        zb = z0 + (z1 - z0) * (0.52 + 0.24 * k)
        rb(m, fx + nx * off, fy + ny * off, ang_deg, width, depth, za, zb, mats["brick"])
        # weathered sloping weathering cap
        rb(m, fx + nx * (off + 0.10), fy + ny * (off + 0.10), ang_deg, width + 0.15, depth + 0.18,
           zb, zb + 0.42, mats["sandstone"])
    # crocketed pinnacle above the outer stage
    px, py = fx + nx * 0.60, fy + ny * 0.60
    zb = z0 + (z1 - z0) * 0.95
    m.block(px, py, zb, 0.95, 0.95, 1.5, mats["sandstone"], top=(0.55, 0.55))
    m.block(px, py, zb + 1.5, 0.62, 0.62, 2.0, mats["sandstone"], top=(0.08, 0.08))


def pierced_wall(m, x0, y0, x1, y1, z0, z1, thick, mats, *, bays=5, seed=0,
                 lancet_uh=0.95, spring_frac=0.66, shattered=False, buttress=False,
                 out_side=1, lod=0):
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L < 0.5:
        return
    ang = math.degrees(math.atan2(dy, dx))
    r = math.radians(ang)
    ca, sa = math.cos(r), math.sin(r)
    if lod == 2:
        m.prism(
            [(x0 - sa * thick * 0.5, y0 + ca * thick * 0.5, z0),
             (x1 - sa * thick * 0.5, y1 + ca * thick * 0.5, z0),
             (x1 + sa * thick * 0.5, y1 - ca * thick * 0.5, z0),
             (x0 + sa * thick * 0.5, y0 - ca * thick * 0.5, z0)],
            [(x0 - sa * thick * 0.5, y0 + ca * thick * 0.5, z1),
             (x1 - sa * thick * 0.5, y1 + ca * thick * 0.5, z1),
             (x1 + sa * thick * 0.5, y1 - ca * thick * 0.5, z1),
             (x0 + sa * thick * 0.5, y0 - ca * thick * 0.5, z1)],
            mats["brick"])
        return
    # continuous body up to the sill band
    sill = z0 + (z1 - z0) * 0.30
    m.prism(
        [(x0 - sa * thick * 0.5, y0 + ca * thick * 0.5, z0),
         (x1 - sa * thick * 0.5, y1 + ca * thick * 0.5, z0),
         (x1 + sa * thick * 0.5, y1 - ca * thick * 0.5, z0),
         (x0 + sa * thick * 0.5, y0 - ca * thick * 0.5, z0)],
        [(x0 - sa * thick * 0.5, y0 + ca * thick * 0.5, sill),
         (x1 - sa * thick * 0.5, y1 + ca * thick * 0.5, sill),
         (x1 + sa * thick * 0.5, y1 - ca * thick * 0.5, sill),
         (x0 + sa * thick * 0.5, y0 - ca * thick * 0.5, sill)],
        mats["brick"])
    # piers between tall empty lancet bays + a fractured soot crest per bay
    pw = 0.055
    for b in range(bays):
        u0, u1 = b / bays, (b + 1) / bays
        for ua, ub in ((u0, u0 + pw), (u1 - pw, u1)):
            ax, ay = x0 + dx * ua, y0 + dy * ua
            bx, by = x0 + dx * ub, y0 + dy * ub
            crest = z1 + 0.65 * math.sin((b + seed) * 2.1) - (1.1 if (b + seed) % 4 == 1 else 0.0)
            m.prism(
                [(ax - sa * thick * 0.5, ay + ca * thick * 0.5, sill),
                 (bx - sa * thick * 0.5, by + ca * thick * 0.5, sill),
                 (bx + sa * thick * 0.5, by - ca * thick * 0.5, sill),
                 (ax + sa * thick * 0.5, ay - ca * thick * 0.5, sill)],
                [(ax - sa * thick * 0.5, ay + ca * thick * 0.5, crest),
                 (bx - sa * thick * 0.5, by + ca * thick * 0.5, crest),
                 (bx + sa * thick * 0.5, by - ca * thick * 0.5, crest),
                 (ax + sa * thick * 0.5, ay - ca * thick * 0.5, crest)],
                mats["brick"])
        ua, ub = u0 + pw, u1 - pw
        mx, my = x0 + dx * 0.5 * (ua + ub), y0 + dy * 0.5 * (ua + ub)
        # sill band under each window bay
        rb(m, mx, my, ang, (ub - ua) * L, thick + 0.12, sill - 0.34, sill, mats["sandstone"])
        if L > 6.0 and lod == 0:
            for s in (-1, 1):
                lancet(m, mx, my, ang, s, thick, min(lancet_uh, (ub - ua) * L * 0.30),
                       sill + 0.3, sill + 0.3 + (z1 - sill) * spring_frac, mats,
                       mullion=True, shattered=shattered)
        if lod == 0:
            # soot-darkened head / parapet above the empty tracery
            crest = z1 + 0.65 * math.sin((b + seed) * 2.1)
            rb(m, mx, my, ang, (ub - ua) * L + 0.2, thick + 0.14, z1 - 1.2, crest,
               mats["brick_soot"])
    if buttress and lod == 0:
        for b in range(bays + 1):
            u = b / bays
            px, py = x0 + dx * u, y0 + dy * u
            stepped_buttress(m, px, py, ang, out_side, thick, z0, z1 + 0.5, mats)
    elif buttress and lod == 1:
        for b in range(0, bays + 1, 2):
            px, py = x0 + dx * (b / bays), y0 + dy * (b / bays)
            rb(m, px, py, ang, 1.6, thick + 1.2, z0, z1 + 0.4, mats["brick"])


def hollow_ring(m, pts, z0, z1, thick, mats, *, jagged=True, seed=0, lancets=0, lod=0):
    for idx, ((x0, y0), (x1, y1)) in enumerate(zip(pts, pts[1:])):
        dx, dy = x1 - x0, y1 - y0
        L = math.hypot(dx, dy)
        if L < 0.2:
            continue
        ang = math.degrees(math.atan2(dy, dx))
        r = math.radians(ang)
        ca, sa = math.cos(r), math.sin(r)
        if lod == 2:
            m.prism(
                [(x0 - sa * thick * 0.5, y0 + ca * thick * 0.5, z0),
                 (x1 - sa * thick * 0.5, y1 + ca * thick * 0.5, z0),
                 (x1 + sa * thick * 0.5, y1 - ca * thick * 0.5, z0),
                 (x0 + sa * thick * 0.5, y0 - ca * thick * 0.5, z0)],
                [(x0 - sa * thick * 0.5, y0 + ca * thick * 0.5, z1),
                 (x1 - sa * thick * 0.5, y1 + ca * thick * 0.5, z1),
                 (x1 + sa * thick * 0.5, y1 - ca * thick * 0.5, z1),
                 (x0 + sa * thick * 0.5, y0 - ca * thick * 0.5, z1)],
                mats["brick"])
            continue
        dz = (math.sin((idx + seed) * 2.3) * 0.9) if jagged else 0.0
        zt = z1 + dz
        m.prism(
            [(x0 - sa * thick * 0.5, y0 + ca * thick * 0.5, z0),
             (x1 - sa * thick * 0.5, y1 + ca * thick * 0.5, z0),
             (x1 + sa * thick * 0.5, y1 - ca * thick * 0.5, z0),
             (x0 + sa * thick * 0.5, y0 - ca * thick * 0.5, z0)],
            [(x0 - sa * thick * 0.5, y0 + ca * thick * 0.5, zt),
             (x1 - sa * thick * 0.5, y1 + ca * thick * 0.5, zt),
             (x1 + sa * thick * 0.5, y1 - ca * thick * 0.5, zt),
             (x0 + sa * thick * 0.5, y0 - ca * thick * 0.5, zt)],
            mats["brick"])
        # soot crest coping
        ct = thick + 0.14
        m.prism(
            [(x0 - sa * ct * 0.5, y0 + ca * ct * 0.5, zt),
             (x1 - sa * ct * 0.5, y1 + ca * ct * 0.5, zt),
             (x1 + sa * ct * 0.5, y1 - ca * ct * 0.5, zt),
             (x0 + sa * ct * 0.5, y0 - ca * ct * 0.5, zt)],
            [(x0 - sa * ct * 0.5, y0 + ca * ct * 0.5, zt + 0.4),
             (x1 - sa * ct * 0.5, y1 + ca * ct * 0.5, zt + 0.4),
             (x1 + sa * ct * 0.5, y1 - ca * ct * 0.5, zt + 0.4),
             (x0 + sa * ct * 0.5, y0 - ca * ct * 0.5, zt + 0.4)],
            mats["brick_soot"])
        if lancets and idx < lancets:
            mx, my = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
            mxo, myo = mx - (mx - 23.5) * 0.06, my - (my - CY) * 0.06
            nx, ny = -sa, ca
            side = 1 if nx * (mxo - 23.5) + ny * (myo - CY) > 0 else -1
            lancet(m, mx, my, ang, side, thick, min(0.9, L * 0.28),
                   z0 + 2.6, z0 + (z1 - z0) * 0.72, mats)


def add_hollow_octagon(m, cx, cy, z0, z1, r_out, r_in, mats, *, lod=0):
    n = 8
    ph = math.pi / 8.0
    out_pts = [(cx + r_out * math.cos(ph + math.tau * i / n),
                cy + r_out * math.sin(ph + math.tau * i / n)) for i in range(n)]
    in_pts = [(cx + r_in * math.cos(ph + math.tau * i / n),
               cy + r_in * math.sin(ph + math.tau * i / n)) for i in range(n)]

    def lerp(a, b, t):
        return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)

    for i in range(n):
        j = (i + 1) % n
        if lod < 2:
            for t0, t1, za, zb in [
                (0.0, 0.26, z0, z1),
                (0.74, 1.0, z0, z1),
                (0.26, 0.74, z0, z0 + 2.4),
                (0.26, 0.74, z0 + 7.6, z0 + 10.0),
                (0.26, 0.74, z1 - 2.6, z1),
            ]:
                p0, p1 = lerp(out_pts[i], out_pts[j], t0), lerp(out_pts[i], out_pts[j], t1)
                q0, q1 = lerp(in_pts[i], in_pts[j], t0), lerp(in_pts[i], in_pts[j], t1)
                lo = [(p0[0], p0[1], za), (p1[0], p1[1], za), (q1[0], q1[1], za), (q0[0], q0[1], za)]
                hi = [(p0[0], p0[1], zb), (p1[0], p1[1], zb), (q1[0], q1[1], zb), (q0[0], q0[1], zb)]
                m.prism(lo, hi, mats["brick"])
        else:
            p0, p1 = out_pts[i], out_pts[j]
            q0, q1 = in_pts[i], in_pts[j]
            m.prism([(p0[0], p0[1], z0), (p1[0], p1[1], z0), (q1[0], q1[1], z0), (q0[0], q0[1], z0)],
                    [(p0[0], p0[1], z1), (p1[0], p1[1], z1), (q1[0], q1[1], z1), (q0[0], q0[1], z1)],
                    mats["brick"])
        # soot-darkened coping cornice ring at the broken top (NO spire)
        p0, p1 = out_pts[i], out_pts[j]
        q0, q1 = in_pts[i], in_pts[j]
        m.prism([(p0[0], p0[1], z1), (p1[0], p1[1], z1), (q1[0], q1[1], z1), (q0[0], q0[1], z1)],
                [(p0[0], p0[1], z1 + 0.8), (p1[0], p1[1], z1 + 0.8),
                 (q1[0], q1[1], z1 + 0.8), (q0[0], q0[1], z1 + 0.8)],
                mats["brick_soot"])
        # pale limestone lesene on each octagon corner
        px, py = out_pts[i]
        rb(m, px + (cx - px) * 0.04, py + (cy - py) * 0.04,
           math.degrees(math.atan2(py - cy, px - cx)) + 90.0,
           0.55, 0.35, z0 + 0.5, z1, mats["sandstone"])


def heap(m, x, y, w, l, h, mat, *, seed=0):
    m.block(x, y, FLOOR - 0.1, w, l, h, mat, top=(w * 0.62, l * 0.58))
    m.block(x + w * 0.16, y - l * 0.12, FLOOR - 0.05, w * 0.52, l * 0.46, h * 0.6, mat,
            top=(w * 0.28, l * 0.26))
    for k in range(4):
        ox = math.sin(seed + k * 2.3) * 0.55 * w
        oy = math.cos(seed + k * 1.9) * 0.55 * l
        m.block(x + ox, y + oy, FLOOR - 0.05, 1.2 + 0.35 * k, 0.9 + 0.3 * k, 0.5, mat,
                top=(0.6, 0.45))


def build(m, lod):
    mats = make_materials()

    # --- 1. Solid limestone plinth skirt (-10.0 .. 0.8 m) ---
    # Tower and nave podium first, then the chevet hemicycle; every upper shell starts on it.
    m.block(-36.8, CY, BASE, 15.7, 16.5, 10.0 + 1.4, mats["plinth"], top=(15.2, 16.0))
    m.block(-2.25, CY - 0.75, BASE, 54.5, 36.7, 10.0 + 0.9, mats["plinth"], top=(53.6, 35.8))
    m.block(-2.5, +18.3, BASE, 24.0, 5.8, 10.0 + 0.9, mats["plinth"], top=(23.4, 5.2))
    if lod == 0:
        # weathered limestone course bands around the podium
        for zz in (-7.8, -4.6, -1.4):
            rb(m, -36.8, CY, 90.0, 15.8, 16.6, zz, zz + 0.32, mats["sandstone"])
            rb(m, -2.25, CY - 0.75, 0.0, 54.6, 36.8, zz, zz + 0.26, mats["sandstone"])
            rb(m, -2.5, +18.3, 0.0, 24.1, 5.9, zz, zz + 0.26, mats["sandstone"])

    # --- 2. Massive Square Brick West Front & Tower Base (x = -44.2..-29.0) ---
    tx, ty = -36.8, CY
    m.block(tx, ty, 0.8, 15.2, 16.0, 1.7, mats["plinth"], top=(14.9, 15.7))
    m.block(tx, ty, 0.8, 15.2, 16.0, 1.6, mats["brick"], top=(14.4, 15.2))
    m.block(tx, ty, 2.4, 14.4, 15.2, 27.1, mats["brick"])
    # dressed corner buttresses and string courses on the square shaft
    if lod < 2:
        for s in (-1, 1):
            for u in (-1, 1):
                px, py = _pt(tx, ty, 90.0, u * 7.0, s * 7.4)
                rb(m, px, py, 90.0, 2.0, 1.4, 2.4, 30.2, mats["brick"])
                rb(m, px, py, 90.0, 2.2, 1.6, 2.4, 3.3, mats["sandstone"])
                for zz in (12.0, 20.0, 27.8):
                    rb(m, px, py, 90.0, 2.3, 1.7, zz, zz + 0.38, mats["sandstone"])
        for zz in (6.4, 13.6, 21.2, 28.6):
            rb(m, tx, ty, 90.0, 15.2, 16.0, zz, zz + 0.34, mats["sandstone"])
    # Flanking west aisle wings with sloping triangular shoulders
    for sy in (-1, 1):
        wy = CY + sy * 13.0
        m.block(-36.5, wy, 0.7, 14.8, 10.6, 16.2, mats["brick"])
        m.block(-36.5, CY + sy * 11.2, 16.9, 14.2, 7.0, 9.5, mats["brick"], top=(13.8, 1.8))
        if lod < 2:
            for zz in (5.0, 11.4, 15.2):
                rb(m, -36.5, wy, 90.0, 14.9, 10.7, zz, zz + 0.32, mats["sandstone"])

    # --- 3. Deep Gotland sandstone West Portal mouldings & gablets (1692) ---
    if lod == 0:
        portals = [(CY, 2.55, 6.4, 5.0), (CY - 12.8, 1.85, 4.6, 3.4), (CY + 12.8, 1.85, 4.6, 3.4)]
        for py_p, half, zpring, gz in portals:
            outline, apex = pointed_outline(half, 0.8, zpring)
            face_panel(m, tx, py_p, 90.0, 1, 15.2, outline, mats["void"])
            pointed_ring(m, tx, py_p, 90.0, 1, 15.2, half, 0.8, zpring, mats["sandstone"], n=6)
            # second inner order
            pointed_ring(m, tx, py_p, 90.0, 1, 15.2, half * 0.78, 1.2, zpring * 0.95,
                         mats["sandstone"], lodge=0.02, n=6)
            # iron-bound timber leaves recessed in the opening
            rb(m, tx - 7.6 + 0.02, py_p, 90.0, half * 1.45, 0.3, 0.8, zpring + 1.8, mats["char"])
            gablet(m, tx, py_p, 90.0, 1, 15.2, half + 0.55, zpring + half * 1.732,
                   max(2.0, gz - 2.0), mats["sandstone"])
        # large traceried west window above the main portal
        lancet(m, tx, CY, 90.0, 1, 15.2, 2.5, 16.6, 24.4, mats,
               mullion=True, transom=True, shattered=True)
        # two tiers of blind pointed arcading on the tower's outer faces
        for ang, cyy, thick in ((90.0, CY, 15.2), (0.0, CY, 16.0)):
            for side in (-1, 1):
                for tier, (z0, sp) in enumerate(((5.4, 8.4), (9.6, 12.4))):
                    n_arc = 4 if ang == 0.0 else 3
                    for k in range(n_arc):
                        u = (k - (n_arc - 1) * 0.5) * 2.6
                        if ang == 90.0:
                            cx0, cy0 = tx, cyy + u
                        else:
                            cx0, cy0 = tx + u, CY
                        outline, _ = pointed_outline(1.0, z0, sp)
                        face_panel(m, cx0, cy0, ang, side, thick, outline, mats["void"])
                        pointed_ring(m, cx0, cy0, ang, side, thick, 1.0, z0, sp,
                                     mats["sandstone"], n=5)
        # scorched upper rim above the tower base
        rb(m, tx, ty, 90.0, 15.2, 16.0, 29.5, 30.6, mats["brick_soot"])

    # --- 4. Hollow Burnt Octagonal Belfry Stump (z = 33.0..51.55 m; NO SPIRE IN 1944) ---
    m.block(tx, ty, 29.5, 15.2, 16.0, 3.5, mats["brick"])
    m.block(tx, ty, 31.8, 15.6, 16.4, 1.2, mats["sandstone"], top=(15.0, 15.8))
    add_hollow_octagon(m, tx, ty, 33.0, 50.75, 6.85, 5.15, mats, lod=lod)
    m.block(tx, ty, 33.0, 9.6, 9.6, 1.0, mats["char"])

    # --- 5. Gutted, Roofless Triple-Aisled Brick Gothic Basilica ---
    pierced_wall(m, -29.5, -21.3, +25.0, -21.3, BASE, 15.8, 1.5, mats,
                 bays=6, seed=1, lancet_uh=1.15, spring_frac=0.62, buttress=(lod == 0),
                 out_side=-1, lod=lod)
    pierced_wall(m, -29.5, +15.4, +21.0, +15.4, BASE, 15.8, 1.5, mats,
                 bays=5, seed=3, lancet_uh=1.05, spring_frac=0.62, buttress=(lod == 0),
                 out_side=1, lod=lod)
    # north projecting vestry/chapel block matching the OSM bump
    pierced_wall(m, -14.5, +21.2, +9.5, +21.2, BASE, 13.5, 1.4, mats,
                 bays=3, seed=5, lancet_uh=0.95, spring_frac=0.60, lod=lod)
    hollow_ring(m, [(-14.5, +15.4), (-14.5, +21.2)], BASE, 13.5, 1.4, mats, seed=5, lod=lod)
    hollow_ring(m, [(+9.5, +15.4), (+9.5, +21.2)], BASE, 13.5, 1.4, mats, seed=6, lod=lod)

    # Tall standing central nave clerestory walls (hollow & roofless, z = 0..26.5)
    pierced_wall(m, -29.5, -11.4, +23.0, -11.4, BASE, 26.5, 1.6, mats,
                 bays=6, seed=7, lancet_uh=1.05, spring_frac=0.66, shattered=True, lod=lod)
    pierced_wall(m, -29.5, +5.4, +23.0, +5.4, BASE, 26.5, 1.6, mats,
                 bays=6, seed=11, lancet_uh=1.05, spring_frac=0.66, shattered=True, lod=lod)

    # Stepped exterior buttresses & flying buttress arches bridging aisles to clerestory
    if lod < 2:
        for xb in (-22.0, -13.5, -5.0, +3.5, +12.0, +20.5):
            stepped_buttress(m, xb, -21.3, 0.0, -1, 1.5, BASE, 15.8, mats)
            m.beam((xb, -21.3, 15.0), (xb, -11.5, 22.8), 1.0, mats["brick"], depth=1.25, sides=4)
            if lod == 0:
                m.beam((xb, -21.4, 13.1), (xb, -11.6, 19.4), 0.55, mats["brick"], depth=0.8, sides=4)
            stepped_buttress(m, xb, +16.1, 0.0, 1, 1.5, BASE, 15.8, mats)
            m.beam((xb, +16.1, 15.0), (xb, +5.5, 22.8), 1.0, mats["brick"], depth=1.25, sides=4)
            if lod == 0:
                m.beam((xb, +16.2, 13.1), (xb, +5.6, 19.4), 0.55, mats["brick"], depth=0.8, sides=4)
            # broken interior nave arcade piers & vault springers
            if lod == 0:
                for yy in (-10.8, +4.8):
                    m.block(xb, yy, FLOOR, 1.7, 1.7, 14.2, mats["brick_core"],
                            top=(1.25, 1.25))
                    m.block(xb, yy, 14.2, 2.1, 2.1, 0.9, mats["sandstone"])
                    m.beam((xb, yy, 15.0), (xb, yy + (3.4 if yy < 0 else -3.4), 19.6),
                           0.55, mats["brick"], depth=0.7, sides=4)

    # --- 6. Polygonal East Ambulatory Choir / Chevet (roofless brick shell) ---
    amb_pts = []
    for k in range(8):
        a = -math.pi * 0.52 + math.pi * 1.04 * (k / 7.0)
        amb_pts.append((23.5 + 19.2 * math.cos(a), CY + 18.2 * math.sin(a)))
    hollow_ring(m, amb_pts, BASE, 15.6, 1.55, mats, seed=13, lancets=6, lod=lod)
    choir_pts = []
    for k in range(7):
        a = -math.pi * 0.5 + math.pi * (k / 6.0)
        choir_pts.append((23.0 + 10.5 * math.cos(a), CY + 8.4 * math.sin(a)))
    hollow_ring(m, choir_pts, BASE, 26.2, 1.5, mats, seed=17, lancets=5, lod=lod)
    # chevet plinth following the ambulatory
    if lod < 2:
        outer_plinth = [(23.5 + (x - 23.5) * 1.00, CY + (y - CY) * 1.00) for x, y in amb_pts]
        m.prism([(x, y, BASE) for x, y in outer_plinth],
                [(x, y, 0.85) for x, y in outer_plinth], mats["plinth"])
        for k in range(1, 6):
            a = -math.pi * 0.45 + math.pi * 0.90 * (k / 6.0)
            ca, sa = math.cos(a), math.sin(a)
            rb(m, 23.5 + 19.75 * ca, CY + 18.75 * sa,
               math.degrees(a) + 90.0, 1.55, 1.25, BASE, 15.4, mats["brick"])
            rb(m, 23.5 + 19.75 * ca, CY + 18.75 * sa,
               math.degrees(a) + 90.0, 1.75, 1.45, 13.9, 14.3, mats["sandstone"])
            if lod == 0:
                m.block(23.5 + 19.75 * ca, CY + 18.75 * sa, 15.4,
                        0.85, 0.85, 1.3, mats["sandstone"], top=(0.50, 0.50))
                m.block(23.5 + 19.75 * ca, CY + 18.75 * sa, 16.7,
                        0.55, 0.55, 1.8, mats["sandstone"], top=(0.08, 0.08))
            m.beam((23.5 + 18.8 * ca, CY + 17.8 * sa, 14.5),
                   (23.0 + 10.5 * ca, CY + 8.4 * sa, 22.5), 1.0, mats["brick"], depth=1.3, sides=4)

    # --- 7. Gutted Interior Floor & Collapsed Brick Vault Rubble ---
    m.block(-2.0, CY, BASE, 54.0, 35.4, -BASE + FLOOR, mats["char"])
    chevet_poly = [(23.5, CY - 17.5), *amb_pts, (23.5, CY + 17.5)]
    m.prism([(x, y, BASE) for x, y in chevet_poly],
            [(x, y, FLOOR) for x, y in chevet_poly], mats["char"])
    if lod == 0:
        heaps = [
            (-18.0, CY - 2.0, 12.0, 9.0, 3.4),
            (-4.0, CY + 3.0, 13.5, 9.5, 3.9),
            (+10.0, CY - 3.5, 12.5, 8.5, 3.5),
            (+24.0, CY + 0.5, 10.5, 10.0, 3.0),
            (-12.0, CY - 14.0, 14.0, 6.0, 2.5),
            (+6.0, CY + 10.0, 13.0, 5.5, 2.3),
        ]
        for i, (rx, ry, rw, rl, rh) in enumerate(heaps):
            heap(m, rx, ry, rw, rl, rh, mats["rubble"], seed=i * 3)
        # charred roof truss / fallen timber fragments across the open nave
        for i in range(6):
            x = -22.0 + i * 8.0
            m.beam((x, CY - 8.5, FLOOR + 0.35), (x + 4.5, CY + 5.0, FLOOR + 0.55),
                   0.34, mats["char"], sides=4)
        # broken vault springers along the aisle walls
        for x in (-24.0, -16.0, -8.0, 0.0, 8.0, 16.0):
            for yy, s in ((-12.0, 1), (+6.0, -1)):
                m.beam((x, yy, 18.0), (x, yy + s * 3.0, 22.5), 0.5, mats["brick_core"],
                       depth=0.6, sides=4)


if __name__ == "__main__":
    export("riga-st-peters", SIZE, build, grade=(-43.0, CY))
