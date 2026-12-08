"""Kaunas Castle (Kauno pilis) — mid-1944 roofless ruin, Lithuania (spec 0010 R20a, baltics-1944).

14th-century Brick Gothic and glacial-fieldstone fortress at the confluence of the
Nemunas and Neris rivers (oldest stone castle in Lithuania). Two-thirds of the
fortress were washed away by Neris floods in the 17th century.

Mid-1944 state: ROOFLESS MEDIEVAL RUIN. Following the 1930 conservation of the
surviving SE corner, the castle stood in mid-1944 as a roofless hollow cylindrical
SE tower (~15.5 m high, fieldstone base with deep red Gothic brick drum above),
wrapped by its low 16th-century semicircular brick artillery bastion (~4.8 m,
roofless), linked via the ruined southern curtain wall (~80 m) to the broken SW
corner bastion and NW wall spur. The conical terracotta roof on the SE tower and
the wooden gallery/bastion roofs were added later (1965-67 and 2010-11) and are
deliberately NOT modelled.

Round 31 (wave 31A, model-only): battered boulder footings under every curtain
and the bastion; Flemish-bond brick courses and header blocks on the warm Gothic
brick upper masonry; recessed arched gunports/arrow slits with brick surrounds on
both wall faces; ragged broken wall heads with jagged crenellation stubs and
corbel/joist sockets; a spiral stair and floor-joist sockets inside the hollow SE
round tower; a cordoned bastion parapet with embrasures; broken SW-corner pier
stubs; rubble banks in the courtyard; and a deeper courtyard mound skirt to
z = -8.2 m.  Still roofless, colour-only PBR, 0 textures.

OSM anchor: relation/7330354 (Kauno pilis) in lithuania-261204.osm.pbf; oriented
envelope 111.066 x 37.419 m, heading 73.0391 deg (+X ENE toward SE round tower
and bastion, -X WSW toward SW ruin corner).

Height source: europe-30m-tiles-1944 (tile 54,16; H0 = 28.35 m MSL, flat confluence
terrace 26.75..28.96 m MSL). Deep -8.2 m stone/earth footings.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (111.066, 37.419)
BASE = -8.2


def make_materials():
    return {
        # Dark glacial-boulder fieldstone lower walls (linear RGB calibrated in-game)
        "fieldstone": material("KaunasFieldstone", (0.150, 0.137, 0.117), 0.96),
        "fieldstone_dark": material("KaunasFieldstoneDark", (0.101, 0.094, 0.082), 0.97),
        "fieldstone_light": material("KaunasFieldstoneLight", (0.168, 0.156, 0.133), 0.95),
        # Warm Flemish-bond Baltic Gothic red-brown brick upper drum & bastion
        "brick": material("KaunasGothicBrick", (0.203, 0.047, 0.024), 0.92),
        "brick_warm": material("KaunasGothicBrickWarm", (0.230, 0.063, 0.034), 0.92),
        "brick_dark": material("KaunasGothicBrickDark", (0.146, 0.031, 0.017), 0.93),
        # Dark weathered broken masonry crest & rubble
        "ruin_top": material("KaunasRuinCrest", (0.112, 0.080, 0.062), 0.97),
        "rubble": material("KaunasRubble", (0.118, 0.079, 0.056), 0.97),
    }


def _frame(x0, y0, x1, y1):
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L < 1e-6:
        return dx, dy, 0.0, (0.0, 0.0)
    return dx, dy, L, (-dy / L, dx / L)


def _face_at(x, y, t, n, off, u, z):
    return (x + t[0] * u + n[0] * off, y + t[1] * u + n[1] * off, z)


def _arch_outline(w, h, n_arc=6):
    """Round-arched opening outline in (u, z), CCW so the +n cap faces outward."""
    r = w * 0.5
    spring = h - r
    pts = [(-r, 0.0), (r, 0.0), (r, spring)]
    for i in range(1, n_arc):
        a = math.pi * i / n_arc
        pts.append((r * math.cos(a), spring + r * math.sin(a)))
    pts.append((-r, spring))
    return pts


def _arch_slab(m, x, y, t, n, off, z0, w, h, off0, off1, mat, n_arc=6):
    pts = _arch_outline(w, h, n_arc)
    inner = [_face_at(x, y, t, n, off + off0, u, z0 + z) for u, z in pts]
    outer = [_face_at(x, y, t, n, off + off1, u, z0 + z) for u, z in pts]
    m.prism(inner, outer, mat)


def _face_box(m, x, y, t, n, u, off, z0, z1, half_u, width, mat):
    """Wall-aligned block (beam) whose long axis follows the wall."""
    a = (x + t[0] * (u - half_u) + n[0] * off,
         y + t[1] * (u - half_u) + n[1] * off, 0.5 * (z0 + z1))
    b = (x + t[0] * (u + half_u) + n[0] * off,
         y + t[1] * (u + half_u) + n[1] * off, 0.5 * (z0 + z1))
    m.beam(a, b, width, mat, depth=z1 - z0)


def add_gunport(m, x, y, t, n, off, z0, w, h, mats, lod, *, trim_key="fieldstone_light"):
    """Recessed-looking arched gunport/arrow slit framed by pale stone dressings."""
    if lod > 1:
        return
    _arch_slab(m, x, y, t, n, off, z0, w + 0.34, h + 0.18, -0.10, 0.015,
               mats[trim_key], 5 if lod == 0 else 4)
    _arch_slab(m, x, y, t, n, off, z0, w, h, -0.10, 0.065,
               mats["dark_open"], 5 if lod == 0 else 4)
    if lod == 0:
        # Sill slab and a projecting keystone at the crown.
        _face_box(m, x, y, t, n, 0.0, off - 0.02, z0 - 0.16, z0,
                  w * 0.5 + 0.24, 0.22, mats["brick_warm"])
        _face_box(m, x, y, t, n, 0.0, off + 0.01, z0 + h - 0.10, z0 + h + 0.24,
                  0.20, 0.24, mats["ruin_top"])


def add_brick_courses(m, x0, y0, x1, y1, half, z0, z1, mats, lod, *, seed=0):
    """Flemish-bond suggestion: alternating brick courses plus staggered headers."""
    if z1 - z0 < 0.35:
        return
    dx, dy, L, n = _frame(x0, y0, x1, y1)
    if L < 1.0:
        return
    t = (dx / L, dy / L)
    step = 0.62 if lod == 0 else 1.30
    z = z0 + 0.22
    k = seed
    while z + 0.10 < z1:
        mat = (mats["brick_warm"] if (k % 3 == 0) else
               mats["brick_dark"] if (k % 3 == 1) else mats["brick"])
        for side in (-1.0, 1.0):
            a = _face_at(x0, y0, t, n, side * (half - 0.025), 0.04, z + 0.065)
            b = _face_at(x1, y1, t, n, side * (half - 0.025), -0.04, z + 0.065)
            m.beam(a, b, 0.13, mat, depth=0.13)
        z += step
        k += 1
    # Staggered header blocks every ~1.7 m on the outer face only.
    if lod == 0:
        u = 0.55
        while u < L - 0.4:
            zz = z0 + 0.52 + (((int(u * 10) + seed) % 2) * 0.62)
            if zz + 0.42 < z1:
                cx = x0 + t[0] * u
                cy = y0 + t[1] * u
                _face_box(m, cx, cy, t, n, 0.0, half + 0.005, zz, zz + 0.42,
                          0.16, 0.12, mats["brick"])
            u += 1.7


def add_footing(m, x0, y0, x1, y1, half, z_top, mats, lod, *, seed=0):
    """Battered fieldstone footing with projecting boulder courses."""
    dx, dy, L, n = _frame(x0, y0, x1, y1)
    if L < 0.6:
        return
    t = (dx / L, dy / L)
    lo = [(x0 - t[0] * 0.2 - n[0] * half,
           y0 - t[1] * 0.2 - n[1] * half, BASE),
          (x1 + t[0] * 0.2 - n[0] * half,
           y1 + t[1] * 0.2 - n[1] * half, BASE),
          (x1 + t[0] * 0.2 + n[0] * half,
           y1 + t[1] * 0.2 + n[1] * half, BASE),
          (x0 - t[0] * 0.2 + n[0] * half,
           y0 - t[1] * 0.2 + n[1] * half, BASE)]
    hi = [(x0 - n[0] * (half - 0.02), y0 - n[1] * (half - 0.02), z_top),
          (x1 - n[0] * (half - 0.02), y1 - n[1] * (half - 0.02), z_top),
          (x1 + n[0] * (half - 0.02), y1 + n[1] * (half - 0.02), z_top),
          (x0 + n[0] * (half - 0.02), y0 + n[1] * (half - 0.02), z_top)]
    m.prism(lo, hi, mats["fieldstone_dark"])
    if lod <= 1:
        step = 1.55 if lod == 0 else 2.6
        u = 0.8
        k = seed
        while u < L - 0.6:
            for side in (-1.0, 1.0):
                z = -1.45 + ((k % 2) * 1.05)
                mat = mats["fieldstone_light"] if (k % 2 == 0) else mats["fieldstone"]
                a = _face_at(x0, y0, t, n, side * (half + 0.02), u - 0.42, z)
                b = _face_at(x0, y0, t, n, side * (half + 0.02), u + 0.42, z)
                m.beam(a, b, 0.26, mat, depth=0.62)
            u += step
            k += 1


def add_buttress(m, x, y, t, n, side, half, z_stone, z_top, mats, lod, *,
                 u=0.0, half_u=0.5):
    """Projecting fieldstone-and-brick buttress stub on a curtain face."""
    if lod > 1:
        return
    off = side * half
    _face_box(m, x, y, t, n, u, off + side * 0.02, BASE, z_stone,
              half_u + 0.06, 0.22, mats["fieldstone_dark"])
    _face_box(m, x, y, t, n, u, off + side * 0.01, z_stone, z_top,
              half_u, 0.16, mats["brick"])
    if lod == 0:
        _face_box(m, x, y, t, n, u, off + side * 0.02, z_top, z_top + 0.24,
                  half_u * 0.7, 0.16, mats["ruin_top"])
        # Stepped, broken head above the brick stub.
        _face_box(m, x, y, t, n, u, off + side * 0.02, z_top + 0.24, z_top + 0.52,
                  half_u * 0.42, 0.14, mats["brick_dark"])


def add_string_course(m, x0, y0, x1, y1, half, z, mats, lod):
    if lod > 1:
        return
    dx, dy, L, n = _frame(x0, y0, x1, y1)
    if L < 1.0:
        return
    t = (dx / L, dy / L)
    for side in (-1.0, 1.0):
        a = _face_at(x0, y0, t, n, side * (half - 0.06), 0.02, z)
        b = _face_at(x1, y1, t, n, side * (half - 0.06), -0.02, z)
        m.beam(a, b, 0.22, mats["fieldstone_light"], depth=0.20)


def add_ruin_wall(m, x0, y0, x1, y1, z_stone, z_brick, thick, n_seg, mats, *,
                  lod=0, seed=0, faces=(-1.0, 1.0), gunports=True,
                  crest_side=1.0):
    """Broken roofless fieldstone-and-brick defensive curtain wall."""
    dx, dy, L, n = _frame(x0, y0, x1, y1)
    if L < 0.3:
        return
    t = (dx / L, dy / L)
    half = thick * 0.5
    hf = half

    def seg(t0, t1, za, zb, mat):
        ax, ay = x0 + dx * t0, y0 + dy * t0
        bx, by = x0 + dx * t1, y0 + dy * t1
        lo = [(ax - n[0] * hf, ay - n[1] * hf, za),
              (bx - n[0] * hf, by - n[1] * hf, za),
              (bx + n[0] * hf, by + n[1] * hf, za),
              (ax + n[0] * hf, ay + n[1] * hf, za)]
        hi = [(ax - n[0] * hf, ay - n[1] * hf, zb),
              (bx - n[0] * hf, by - n[1] * hf, zb),
              (bx + n[0] * hf, by + n[1] * hf, zb),
              (ax + n[0] * hf, ay + n[1] * hf, zb)]
        m.prism(lo, hi, mat)

    add_footing(m, x0, y0, x1, y1, half, min(z_stone, 2.4), mats, lod, seed=seed)
    seg(0.0, 1.0, BASE, z_stone, mats["fieldstone"])
    add_string_course(m, x0, y0, x1, y1, half, z_stone + 0.08, mats, lod)

    # Flemish-bond courses on the brick upper masonry.
    add_brick_courses(m, x0, y0, x1, y1, hf, z_stone, z_brick, mats, lod, seed=seed)

    # Projecting buttress stubs break up the long curtain faces.
    if lod <= 1 and L > 6.0:
        for i in range(1, n_seg):
            uu = i / n_seg * L
            add_buttress(m, x0 + t[0] * uu, y0 + t[1] * uu, t, n, crest_side,
                         half, z_stone, z_brick - 0.35, mats, lod,
                         u=0.0, half_u=0.42 if lod == 0 else 0.55)

    if lod == 2 or n_seg <= 1:
        seg(0.0, 1.0, z_stone, z_brick, mats["brick"])
        seg(0.0, 1.0, z_brick, z_brick + 0.4, mats["ruin_top"])
        return

    for i in range(n_seg):
        u0, u1 = i / n_seg, (i + 1) / n_seg
        um = 0.5 * (u0 + u1)
        dz = math.sin((i + seed) * 2.2) * 1.1 - (0.8 if (i % 3 == 1) else 0.0)
        zh = max(z_stone + 0.8, z_brick + dz)
        seg(u0, u1, z_stone, zh, mats["brick"])
        seg(u0, u1, zh, zh + 0.4, mats["ruin_top"])
        if lod == 0 and (i % 2 == 0):
            seg(u0 + 0.05 / n_seg, u0 + 0.25 / n_seg, 0.0, zh - 0.6, mats["ruin_top"])

        # Scattered large fieldstone boulders proud of the lower wall face.
        if lod == 0 and z_stone > 1.6:
            for s in range(2):
                uu = (u0 + (u1 - u0) * (0.3 + 0.4 * s)) * L
                zz = 0.35 + 0.95 * ((i + s) % 3)
                side = -1.0 if (i + s) % 2 == 0 else 1.0
                a = _face_at(x0, y0, t, n, side * (half - 0.04), uu - 0.58, zz + 0.42)
                b = _face_at(x0, y0, t, n, side * (half - 0.04), uu + 0.58, zz + 0.42)
                mat = mats["fieldstone_light"] if (i + s) % 2 == 0 else mats["fieldstone"]
                m.beam(a, b, 0.24, mat, depth=0.84)

        # Ragged outer crenellation stubs on the broken crest.
        if lod <= 1:
            n_stub = 2 if (lod == 0 and L > 8.0) else 1
            for s in range(n_stub):
                f = (s + 0.5) / n_stub
                uu = (u0 + (u1 - u0) * f) * L
                hh = 0.55 + 0.55 * abs(math.sin((i * 3 + s + seed) * 1.7))
                a = _face_at(x0, y0, t, n, crest_side * (half - 0.58), uu - 0.52,
                             zh + 0.05)
                b = _face_at(x0, y0, t, n, crest_side * (half - 0.58), uu + 0.52,
                             zh + 0.05)
                m.beam(a, b, 1.14, mats["brick_dark"], depth=hh)

        # Recessed gunports / arrow slits on both faces, staggered per segment.
        if gunports and lod <= 1 and (lod == 0 or i % 2 == 0):
            for side in faces:
                zz = z_stone + 0.45
                hh = min(1.55, zh - zz - 0.55)
                if hh < 0.75:
                    continue
                uu = (um + (0.16 if side > 0 else -0.16)) * L
                cx = x0 + t[0] * uu
                cy = y0 + t[1] * uu
                add_gunport(m, cx, cy, t, n, side * half, zz,
                            0.82, hh, mats, lod)


def add_hollow_drum(m, cx, cy, r_out, r_in, z_stone, z_brick, mats, *, lod=0,
                    seed=0, gunports=True, courses=True, inner_sockets=False,
                    stair=False):
    """Hollow roofless cylindrical fieldstone-base + Gothic brick tower drum."""
    n = 20 if lod == 0 else (14 if lod == 1 else 10)
    ro = r_out
    lo_s = [(cx + ro * math.cos(2 * math.pi * i / n),
             cy + ro * math.sin(2 * math.pi * i / n), BASE) for i in range(n)]
    hi_s = [(cx + ro * math.cos(2 * math.pi * i / n),
             cy + ro * math.sin(2 * math.pi * i / n), z_stone) for i in range(n)]
    m.prism(lo_s, hi_s, mats["fieldstone"])

    if courses and lod <= 1:
        z = z_stone + 0.45
        k = seed
        while z + 0.15 < z_brick - 0.4:
            mat = (mats["brick_warm"] if k % 3 == 0 else
                   mats["brick_dark"] if k % 3 == 1 else mats["brick"])
            add_frustum(m, cx, cy, ro + 0.025, ro + 0.025, z, z + 0.14,
                        n, mat, cap_top=False)
            z += 0.68 if lod == 0 else 1.35
            k += 1

    for i in range(n):
        a0 = 2 * math.pi * i / n
        a1 = 2 * math.pi * ((i + 1) % n) / n
        dz = math.sin((i + seed) * 1.8) * 1.1 - (1.2 if (i % 6 == 2 and lod < 2) else 0.0)
        zh = max(z_stone + 1.5, z_brick + dz)
        p0o = (cx + ro * math.cos(a0), cy + ro * math.sin(a0))
        p1o = (cx + ro * math.cos(a1), cy + ro * math.sin(a1))
        p1i = (cx + r_in * math.cos(a1), cy + r_in * math.sin(a1))
        p0i = (cx + r_in * math.cos(a0), cy + r_in * math.sin(a0))
        m.prism([(p[0], p[1], z_stone) for p in (p0o, p1o, p1i, p0i)],
                [(p[0], p[1], zh) for p in (p0o, p1o, p1i, p0i)], mats["brick"])
        m.prism([(p[0], p[1], zh) for p in (p0o, p1o, p1i, p0i)],
                [(p[0], p[1], zh + 0.45) for p in (p0o, p1o, p1i, p0i)], mats["ruin_top"])
        if lod <= 1 and (i % (2 if lod == 0 else 4) == 0):
            # Jagged brick merlon stubs on the broken tower crest.
            am = 0.5 * (a0 + a1)
            ex = cx + (ro - 0.35) * math.cos(am)
            ey = cy + (ro - 0.35) * math.sin(am)
            hh = 0.55 + 0.35 * abs(math.sin((i + seed) * 1.3))
            z_mer = min(zh, z_brick + 0.35)
            m.block(ex, ey, z_mer - 0.35, 0.75, 0.75, hh + 0.35, mats["brick_dark"])

    # Recessed arched gunports in the tall brick drum.
    if gunports and lod <= 1:
        n_g = 5 if lod == 0 else 3
        for k in range(n_g):
            a = (0.35 + k * 2 * math.pi / n_g + seed * 0.11)
            ca, sa = math.cos(a), math.sin(a)
            t = (-sa, ca)
            nrm = (ca, sa)
            zz = z_stone + 1.6
            add_gunport(m, cx, cy, t, nrm, ro, zz, 0.72, 1.55, mats, lod)

    # Arrow slits higher up.
    if lod == 0:
        for k in range(6):
            a = 0.2 + k * math.tau / 6 + seed * 0.07
            ca, sa = math.cos(a), math.sin(a)
            add_gunport(m, cx, cy, (-sa, ca), (ca, sa), ro,
                        z_brick - 2.6, 0.42, 1.05, mats, lod, trim_key="brick")

    if inner_sockets and lod == 0:
        # Floor-joist sockets and corbels on the inner face of the hollow drum.
        for level, z in enumerate((z_stone + 2.2, z_stone + 4.6, z_stone + 7.0)):
            if z > z_brick - 2.0:
                continue
            for k in range(6):
                a = (level * 0.35 + k * math.tau / 6)
                ca, sa = math.cos(a), math.sin(a)
                t = (-sa, ca)
                nrm = (-ca, -sa)  # inward
                u = 0.0
                off = r_in - 0.02
                # dark socket slab just proud of the inner face
                px = cx + ca * off
                py = cy + sa * off
                m.beam((px - t[0] * 0.28, py - t[1] * 0.28, z),
                       (px + t[0] * 0.28, py + t[1] * 0.28, z),
                       0.16, mats["ruin_top"], depth=0.34)
                m.beam((px - t[0] * 0.36, py - t[1] * 0.36, z - 0.28),
                       (px + t[0] * 0.36, py + t[1] * 0.36, z - 0.28),
                       0.30, mats["fieldstone_light"], depth=0.22)

    if stair and lod <= 1:
        # Interior spiral stair winding up the hollow SE round tower.
        steps = 30 if lod == 0 else 16
        z0 = z_stone + 0.3
        z1 = z_brick - 0.8
        add_frustum(m, cx, cy, 0.44, 0.40, z0 - 1.8, z1, 8, mats["fieldstone_light"],
                    cap_top=True)
        ri = 0.36
        ro = r_in + 0.06
        for i in range(steps):
            a0 = i * math.tau * 2.35 / steps
            a1 = a0 + math.tau * 2.35 / steps * 1.05
            z = z0 + (z1 - z0) * i / steps
            ring = [(cx + ro * math.cos(a0), cy + ro * math.sin(a0)),
                    (cx + ro * math.cos(a1), cy + ro * math.sin(a1)),
                    (cx + ri * math.cos(a1), cy + ri * math.sin(a1)),
                    (cx + ri * math.cos(a0), cy + ri * math.sin(a0))]
            m.prism([(p[0], p[1], z) for p in ring],
                    [(p[0], p[1], z + 0.22) for p in ring], mats["fieldstone"])


def add_frustum(m, cx, cy, r0, r1, z0, z1, segs, mat, cap_top=True):
    b, t = [], []
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        ca, sa = math.cos(a), math.sin(a)
        b.append((cx + ca * r0, cy + sa * r0, z0))
        t.append((cx + ca * r1, cy + sa * r1, z1))
    for i in range(segs):
        j = (i + 1) % segs
        m.add([b[i], b[j], t[j], t[i]], [(0, 1, 2, 3)], mat)
    if cap_top and r1 > 1e-4:
        c = (cx, cy, z1)
        for i in range(segs):
            j = (i + 1) % segs
            m.add([c, t[i], t[j]], [(0, 1, 2)], mat)


def add_bastion_parapet(m, cx, cy, r_out, r_in, z_top, mats, lod, *, seed=0):
    """Cordoned 16th-c. brick artillery bastion parapet with gun embrasures."""
    n = 20 if lod == 0 else (14 if lod == 1 else 8)
    ro = r_out
    # Projecting cordon band just under the parapet.
    add_frustum(m, cx, cy, ro + 0.10, ro + 0.10, z_top - 0.55,
                z_top - 0.33, n, mats["brick_warm"], cap_top=False)
    for i in range(n):
        a0 = 2 * math.pi * i / n
        a1 = 2 * math.pi * (i + 1) / n
        am = 0.5 * (a0 + a1)
        # Alternating merlons and embrasure gaps.
        if i % 3 == seed % 3:
            continue
        ca, sa = math.cos(am), math.sin(am)
        t = (-sa, ca)
        # Merlon block across the parapet thickness.
        r_mid = 0.5 * (ro + r_in)
        p = (cx + ca * r_mid, cy + sa * r_mid)
        half = (r_out - r_in) * 0.5
        hh = 0.85 + 0.18 * math.sin((i + seed) * 2.1)
        m.beam((p[0] - t[0] * half * 0.62, p[1] - t[1] * half * 0.62, z_top + hh * 0.5),
               (p[0] + t[0] * half * 0.62, p[1] + t[1] * half * 0.62, z_top + hh * 0.5),
               r_out - r_in, mats["brick"], depth=hh)
        if lod == 0 and i % 2 == 0:
            # Recessed gun embrasure between the merlons.
            r_face = ro
            t2 = t
            nrm = (ca, sa)
            add_gunport(m, cx, cy, t2, nrm, r_face, z_top - 2.9, 0.78, 1.55,
                        mats, lod)


def add_pier_stub(m, cx, cy, w, l, yaw_deg, z_top, mats, lod, *, seed=0):
    """Broken brick pier stub with a jagged, stepped head."""
    rad = math.radians(yaw_deg)
    ca, sa = math.cos(rad), math.sin(rad)

    def ring(z, sw, sl):
        return [(cx + (x * ca - y * sa), cy + (x * sa + y * ca), z)
                for x, y in ((-sw / 2, -sl / 2), (sw / 2, -sl / 2),
                             (sw / 2, sl / 2), (-sw / 2, sl / 2))]

    m.prism(ring(BASE, w + 0.7, l + 0.7), ring(2.0, w, l), mats["fieldstone_dark"])
    m.prism(ring(2.0, w, l), ring(z_top, w, l), mats["brick"])
    if lod <= 1:
        # Ragged stepped crest.
        for k in range(3):
            z = z_top - 0.9 + k * 0.55
            if k % 2 == 0:
                m.prism(ring(z, w, l), ring(z + 0.55, w * 0.72, l * 0.72),
                        mats["brick_dark"])
            else:
                m.prism(ring(z, w * 0.92, l * 0.92), ring(z + 0.55, w * 0.55, l * 0.55),
                        mats["ruin_top"])
        if lod == 0:
            # Exposed joist ends / brick teeth on the broken head.
            for k in range(4):
                x = cx + (-0.3 + 0.2 * k) * w
                m.beam((x, cy - l * 0.42, z_top + 0.2),
                       (x, cy - l * 0.42, z_top + 0.55 + 0.12 * k),
                       0.16, mats["ruin_top"], depth=0.16)


def add_rubble_bank(m, cx, cy, w, l, yaw_deg, z_top, mats, lod, *, seed=0):
    """Irregular rubble/collapse bank inside the ruined courtyard."""
    rad = math.radians(yaw_deg)
    ca, sa = math.cos(rad), math.sin(rad)

    def ring(z, sw, sl):
        return [(cx + (x * ca - y * sa), cy + (x * sa + y * ca), z)
                for x, y in ((-sw / 2, -sl / 2), (sw / 2, -sl / 2),
                             (sw / 2, sl / 2), (-sw / 2, sl / 2))]

    m.prism(ring(BASE, w, l), ring(z_top * 0.55, w * 0.82, l * 0.82), mats["rubble"])
    m.prism(ring(z_top * 0.55, w * 0.82, l * 0.82),
            ring(z_top, w * 0.48, l * 0.48), mats["ruin_top"])
    if lod == 0:
        for k in range(5):
            x = cx + (-0.3 + 0.15 * k) * w * ca - (0.1 * k) * sa
            y = cy + (-0.3 + 0.15 * k) * w * sa + (0.1 * k) * ca
            m.block(x, y, z_top - 0.15, 0.42, 0.34, 0.5, mats["ruin_top"])


def build(m, lod):
    mats = make_materials()
    mats["dark_open"] = material("KaunasGunportVoid", (0.022, 0.018, 0.016), 0.97)

    # --- 1. SE Cylindrical Tower (centre +47.3, -10.4; r=6.2 m) + Low 16th-c. Bastion Ring (r=8.25 m) ---
    add_hollow_drum(m, +47.3, -10.4, 8.25, 6.5, 1.5, 4.8, mats, lod=lod, seed=1,
                    gunports=False, courses=True)
    add_bastion_parapet(m, +47.3, -10.4, 8.25, 6.5, 4.8, mats, lod, seed=1)
    add_hollow_drum(m, +47.3, -10.4, 6.1, 4.1, 5.4, 15.5, mats, lod=lod, seed=5,
                    gunports=True, courses=True, inner_sockets=True, stair=True)
    # Interior rubble cone inside SE tower (below the spiral stair).
    n_rb = 10
    m.prism(
        [(47.3 + 4.0 * math.cos(2 * math.pi * i / n_rb),
          -10.4 + 4.0 * math.sin(2 * math.pi * i / n_rb), BASE) for i in range(n_rb)],
        [(47.3 + 2.2 * math.cos(2 * math.pi * i / n_rb),
          -10.4 + 2.2 * math.sin(2 * math.pi * i / n_rb), 4.5) for i in range(n_rb)],
        mats["rubble"],
    )

    # --- 2. East Curtain Wall Spur (+44.3, -3.5 .. +44.5, +18.7) ---
    add_ruin_wall(m, +44.3, -3.2, +44.4, +8.2, 4.2, 8.6, 3.8, 3, mats, lod=lod,
                  seed=9, faces=(-1.0, 1.0), crest_side=-1.0)
    add_ruin_wall(m, +44.8, +8.2, +44.8, +18.6, 3.2, 5.8, 3.0, 3, mats, lod=lod,
                  seed=11, faces=(-1.0, 1.0), crest_side=-1.0)

    # --- 3. South Defensive Curtain Wall (-41.0, -7.8 .. +39.6, -9.5) ---
    add_ruin_wall(m, -41.0, -6.7, +39.6, -9.6, 3.2, 5.6, 4.6, 10, mats, lod=lod,
                  seed=15, faces=(-1.0, 1.0), crest_side=-1.0)

    # --- 4. SW Ruined Corner Tower / Bastion (-55.5..-40.3, -12.2..+2.5) ---
    add_ruin_wall(m, -55.0, -11.5, -41.0, -11.5, 4.2, 8.2, 2.2, 3, mats, lod=lod,
                  seed=21, faces=(-1.0, 1.0), crest_side=-1.0)
    add_ruin_wall(m, -55.0, +1.8, -40.8, +1.8, 4.2, 7.6, 2.2, 3, mats, lod=lod,
                  seed=23, faces=(-1.0, 1.0), crest_side=1.0)
    add_ruin_wall(m, -54.8, -11.5, -54.8, +1.8, 4.2, 8.5, 2.2, 3, mats, lod=lod,
                  seed=25, faces=(-1.0, 1.0), crest_side=1.0)
    add_ruin_wall(m, -41.2, -11.5, -41.2, +1.8, 3.8, 7.2, 2.0, 2, mats, lod=lod,
                  seed=27, faces=(-1.0, 1.0), crest_side=-1.0)
    # Broken SW corner pier stubs rising out of the ruined bastion.
    add_pier_stub(m, -46.6, -9.2, 2.7, 2.4, 6.0, 9.6, mats, lod, seed=2)
    add_pier_stub(m, -50.4, -8.8, 2.2, 2.0, -4.0, 7.9, mats, lod, seed=5)
    add_pier_stub(m, -44.4, +0.2, 2.0, 2.4, 12.0, 8.6, mats, lod, seed=8)
    # Rubble fill inside roofless SW corner bastion.
    m.block(-48.0, -4.9, BASE, 13.0, 12.6, -BASE + 2.4, mats["rubble"])
    add_rubble_bank(m, -48.0, -5.2, 8.0, 6.0, 8.0, 3.0, mats, lod, seed=1)

    # --- 5. NW Broken Wall Spur (-49.5, +2.3 .. -40.7, +17.8) ---
    add_ruin_wall(m, -49.4, +2.3, -40.7, +17.8, 3.4, 6.2, 5.0, 4, mats, lod=lod,
                  seed=31, faces=(-1.0, 1.0), crest_side=1.0)

    # --- 6. Courtyard rubble banks along the south curtain ---
    add_rubble_bank(m, -20.0, -5.8, 9.0, 3.6, 2.0, 1.9, mats, lod, seed=3)
    add_rubble_bank(m, +6.0, -6.0, 7.5, 3.2, -1.0, 1.6, mats, lod, seed=4)
    add_rubble_bank(m, +27.0, -7.2, 6.0, 3.0, 3.0, 1.4, mats, lod, seed=6)


if __name__ == "__main__":
    export("kaunas-castle", SIZE, build)
