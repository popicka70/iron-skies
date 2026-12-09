"""Romanesque double towers ("Adam" & "Eve") behind the Baroque west front."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from czech_masonry import PragueMasonry, _open_box, _strip
from gothic import face
from landmark_mesh import export, material


SIZE = (49.790, 25.597)
GRADE = (-24.7, 1.1)


def _bifora(a, f, u, z, w, h, *, lod_bias=0):
    """Twin round-arched belfry opening with a central colonnette and hood."""
    m, lod = a.m, a.lod
    gap = w * 0.10
    half = (w - gap) / 2
    for side in (-1, 1):
        cu = u + side * (half / 2 + gap / 2)
        _round_arch_window(a, f, cu, z, half, h, lights=1)
    if lod == 2:
        return
    p0, p1 = f(0, 0, 0), f(0, 0, 1)
    n_dir = (p1[0] - p0[0], p1[1] - p0[1])
    # Central stone colonnette between the two lights.
    _strip(m, f(u, z, .04), f(u, z + h - half * .5, .04), n_dir, .075, .11,
           a.trim)
    _strip(m, f(u - .13, z, .13), f(u + .13, z, .13), n_dir, .09, .12, a.trim)
    # Shared enclosing hood mould over both arches.
    r = w / 2
    spring = z + h - r * 0.55
    pts = [(r * math.cos(math.pi * i / 4),
            spring + r * 0.55 * math.sin(math.pi * i / 4)) for i in range(5)]
    for pa, pb in zip(pts, pts[1:]):
        _strip(m, f(u + pa[0], pa[1], .035), f(u + pb[0], pb[1], .035),
               n_dir, .075, .12, a.trim)


def _oval_window(a, f, u, z, rx, rz):
    """Small Baroque oval/oculus window with a stone surround."""
    m, lod = a.m, a.lod
    n = 10 if lod == 0 else 6
    pts = [(rx * math.cos(math.tau * i / n),
            rz * math.sin(math.tau * i / n)) for i in range(n)]
    m.add([f(u + x, z + y, .035) for x, y in pts], [tuple(range(n))], a.dark)
    if lod == 2:
        return
    p0, p1 = f(0, 0, 0), f(0, 0, 1)
    n_dir = (p1[0] - p0[0], p1[1] - p0[1])
    for pa, pb in zip(pts, pts[1:] + pts[:1]):
        _strip(m, f(u + pa[0], z + pa[1], .03), f(u + pb[0], z + pb[1], .03),
               n_dir, .07, .11, a.trim)
    if lod == 0:
        # Keystone at the crown and a sill apron under the oculus.
        _strip(m, f(u, z + rz, .03), f(u, z + rz + .20, .03), n_dir, .10,
               .13, a.trim)
        _strip(m, f(u - rx * .8, z - rz - .12, .03),
               f(u + rx * .8, z - rz - .12, .03), n_dir, .07, .12, a.trim)


def _relief_panel(m, f, u, z, w, h, mat, *, blocks=4):
    """Recessed tympanum panel with a simple low-relief figure group."""
    m.add([f(u - w / 2, z, .025), f(u + w / 2, z, .025),
           f(u + w / 2, z + h, .025), f(u - w / 2, z + h, .025)],
          [(0, 1, 2, 3)], mat)
    for k in range(blocks):
        cu = u - w * .34 + w * .68 * (k / max(1, blocks - 1))
        # Low-relief standing figures as slim proud blocks in the panel plane.
        m.beam(f(cu, z + .08, .04), f(cu, z + h * .82, .04), w * .055, mat,
               depth=.06)


def _corbel_table(m, f, u0, u1, z, mat, *, step=1.1, depth=.16):
    """Lombard corbel band under an eaves line."""
    t = u0 + step * 0.5
    while t < u1:
        m.beam(f(t, z, 0), f(t, z + .24, depth), .16, mat, depth=.10)
        t += step


def _round_arch_window(a, f, u, z, w, h, *, lights=2):
    m, lod = a.m, a.lod
    r = w / 2
    spring = max(z + .2, z + h - r)
    n = (6, 4, 2)[lod]
    pts = [(-r, z), (r, z), (r, spring)]
    pts += [(r * math.cos(math.pi * i / n), spring + r * math.sin(math.pi * i / n))
            for i in range(1, n)]
    pts.append((-r, spring))
    m.add([f(u + uu, zz, .035) for uu, zz in pts], [tuple(range(len(pts)))], a.dark)
    if lod == 2:
        return
    p0, p1 = f(0, 0, 0), f(0, 0, 1)
    n_dir = (p1[0] - p0[0], p1[1] - p0[1])
    for pa, pb in zip(pts, pts[1:] + pts[:1]):
        _strip(m, f(u + pa[0], pa[1], .03), f(u + pb[0], pb[1], .03), n_dir, .08, .10, a.trim)
    if lod == 0 and lights >= 2:
        for i in range(1, lights):
            mu = u + w * (i / lights - .5)
            _strip(m, f(mu, z, .03), f(mu, spring, .03), n_dir, .065, .09, a.trim)


def _romanesque_tower(a, x, y, w, apex):
    m, lod = a.m, a.lod
    eave = 33.0
    m.block(x, y, a.base, w, w, 13.0 - a.base, a.wall)
    m.block(x, y, 13.0, w * .94, w * .94, eave - 13.0, a.wall)
    for z, span in ((7.4, w + .42), (12.8, w + .52), (18.2, w * .94 + .42),
                    (23.6, w * .94 + .42), (28.5, w * .94 + .42), (32.5, w * .94 + .62)):
        m.block(x, y, z, span, span, .44, a.trim)

    if lod < 2:
        # Corner pilaster strips (lesenes)
        tw = w * .94
        for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            f = face(x + nx * tw / 2, y + ny * tw / 2, 0, nx, ny)
            if lod == 0:
                for side in (-1, 1):
                    _open_box(m, f, side * (tw / 2 - .55), side * (tw / 2 - .05),
                              13.2, 32.5, -0.01, .11, a.trim)
            _round_arch_window(a, f, 0, 14.3, tw * .34, 3.0, lights=2)
            _round_arch_window(a, f, 0, 19.3, tw * .40, 3.4, lights=2)
            _bifora(a, f, 0, 24.8, tw * .70, 3.6)
            if lod == 0:
                _oval_window(a, f, 0, 30.2, tw * .16, tw * .18)
                # Lombard corbel table below the eaves band.
                _corbel_table(m, f, -tw * .44, tw * .44, 32.1, a.trim,
                              step=tw * .19, depth=.14)
        # Stone string courses wrapping the belfry stage.
        m.block(x, y, 24.2, tw + .34, tw + .34, .26, a.trim)
        m.block(x, y, 29.4, tw + .30, tw + .30, .24, a.trim)

    # Four small corner turrets + slender faceted octagonal stone spire
    tw = w * .94
    if lod < 2:
        for i in (-1, 1):
            for j in (-1, 1):
                tx, ty = x + i * tw * .41, y + j * tw * .41
                m.block(tx, ty, eave, w * .20, w * .20, 1.3, a.trim)
                m.block(tx, ty, eave + 1.3, w * .21, w * .21, 2.1, a.trim, top=(.08, .08))
    a.round_stage(x, y, [
        (eave, tw * .47),
        (eave + 1.4, tw * .41),
        (apex - .6, .12),
    ], a.wall, sides=(8, 6, 4)[lod], phase=math.pi / 8)
    a.cross(x, y, apex - .6, .95)


def build(m, lod):
    a = PragueMasonry(m, lod, base=-6, stone=(.420, .372, .270),
                      trim=(.428, .392, .318), roof=(.110, .096, .073))
    red = material("Baroque red ochre limewash", (.340, .092, .048), .94)
    red_light = material("Baroque sunlit ochre", (.395, .130, .070), .93)
    relief_stone = material("Pediment relief sandstone", (.405, .360, .290), .90)

    # Romanesque basilica aisles, tall clerestory nave, side chapels & apse
    a.body(-24.1, 13.5, 1.2, 15.6, 11.4)
    a.body(-23.6, 15.7, .1, 9.9, 15.2)
    a.hip_or_mansard_roof(-3.95, .1, 39.6, 10.4, 15.2, 21.0, a.tile, style="hip", dormers=2, chimneys=0)
    a.apse(13.2, .1, 10.1, 5.15, 12.6, 16.8, mat=a.wall)
    if lod < 2:
        for ang_deg in (-60, -30, 0, 30, 60):
            r = math.radians(ang_deg)
            fa = face(13.2 + 10.1 * math.cos(r), .1 + 5.15 * math.sin(r), 0,
                      math.cos(r), math.sin(r))
            _round_arch_window(a, fa, 0, 6.3, .95, 3.0, lights=1)
        if lod == 0:
            # Apse lesenes between the windows and a corbel band under the eaves.
            for ang_deg in (-75, -45, -15, 15, 45, 75):
                r = math.radians(ang_deg)
                fa = face(13.2 + 10.1 * math.cos(r), .1 + 5.15 * math.sin(r), 0,
                          math.cos(r), math.sin(r))
                _open_box(m, fa, -.24, .24, 2.4, 12.2, -0.01, .13, a.trim)
                _corbel_table(m, fa, -.52, .52, 11.9, a.trim, step=.36,
                              depth=.12)
        # Apse eaves cornice ring.
        for ang_deg in range(-70, 71, 10):
            r = math.radians(ang_deg)
            fa = face(13.2 + 10.1 * math.cos(r), .1 + 5.15 * math.sin(r), 0,
                      math.cos(r), math.sin(r))
            _open_box(m, fa, -.55, .55, 12.15, 12.55, -0.01, .22, a.trim)

    # St John of Nepomuk chapel (SW) and St Ludmila south wing (SE)
    a.palace_wing(-20.1, -8.6, 7.8, 8.3, 0, -4.0, 10.3, 13.6, a.wall,
                  roof=a.tile, basement=2.0, plinth_h=2.0, floors=2,
                  bay_pitch=3.8, sides="SW", roof_style="hip", pediments="seg", pilasters=True)
    a.palace_wing(11.75, -8.5, 17.5, 7.2, 0, -4.0, 9.4, 14.0, a.wall,
                  roof=a.tile, basement=2.0, plinth_h=2.0, floors=2,
                  bay_pitch=4.2, sides="SE", roof_style="hip", pediments="none", pilasters=True)

    # Clerestory round-arched windows + Lombard band frieze
    for x in (-18.5, -13.5, -8.5, -3.5, 1.5, 13.8):
        for sign in (-1, 1):
            f = face(x, .1 + sign * 4.95, 0, 0, sign)
            _round_arch_window(a, f, 0, 11.9, 1.12, 2.5, lights=1)
    if lod == 0:
        for sign in (-1, 1):
            f = face(-3.9, .1 + sign * 4.95, 0, 0, sign)
            for k in range(18):
                _open_box(m, f, -18.0 + k * 2.0, -17.5 + k * 2.0, 14.2, 14.7, -0.01, .14, a.trim)

    # Aisle windows, wall pilasters and a corbel table on the long north face.
    if lod < 2:
        for x in (-21.2, -16.4, -11.6, -6.8, -2.0, 2.8, 7.6, 12.2):
            f = face(x, 9.0, 0, 0, 1)
            _round_arch_window(a, f, 0, 5.4, 1.0, 2.7, lights=1)
            if lod == 0:
                for side in (-1, 1):
                    if abs(x - side * 2.3) > 13.2:
                        continue
                    _open_box(m, f, side * 2.3 - .20, side * 2.3 + .20, 1.2,
                              10.5, -0.01, .12, a.trim)
        for x in (-14.6, -10.6, -6.6, -2.6, 1.4):
            f = face(x, -6.6, 0, 0, -1)
            _round_arch_window(a, f, 0, 5.4, 1.0, 2.7, lights=1)
        if lod == 0:
            for sign in (-1, 1):
                f = face(-3.9, .1 + sign * 6.6, 0, 0, sign)
                u0, u1 = (-19.0, 6.6) if sign < 0 else (-17.0, 19.6)
                _corbel_table(m, f, u0, u1, 10.7, a.trim, step=1.3, depth=.14)

    # Twin Romanesque marlstone towers: Adam (south, broader) and Eve (north)
    _romanesque_tower(a, 9.6, -8.2, 7.3, 41.2)
    _romanesque_tower(a, 9.9, 8.9, 6.3, 40.2)

    # Baroque red-terracotta West Facade (c. 1671-80, Francesco Caratti)
    fx = -24.64
    a.body(-24.6, -22.2, 1.1, 19.1, 10.6, mat=red)
    m.block(-23.4, 1.1, a.base, 2.6, 19.5, 1.8 - a.base, a.wall)
    m.block(-23.4, 1.1, 10.1, 2.8, 19.7, .65, a.trim)
    # Upper attic central bay + Baroque volute scroll wings
    m.block(-23.4, 1.1, 10.75, 2.4, 11.6, 6.75, red)
    m.block(-23.4, 1.1, 17.0, 2.75, 12.1, .60, a.trim)
    for side in (-1, 1):
        steps = (5, 3, 1)[lod]
        for k in range(steps):
            t0, t1 = k / steps, (k + 1) / steps
            y0 = 1.1 + side * (5.8 + 3.5 * t0)
            y1 = 1.1 + side * (5.8 + 3.5 * t1)
            h_top = 10.75 + 5.6 * (1.0 - t0 * .88) * (1.0 - t0 * .4)
            m.block(-23.4, (y0 + y1) / 2, 10.75, 1.8, abs(y1 - y0) + .05, h_top - 10.75, red)
            m.block(-23.4, (y0 + y1) / 2, h_top - .18, 2.05, abs(y1 - y0) + .12, .32, a.trim)
        if lod < 2:
            # Corner stone urn/obelisk finials above lower aisle entablature
            uy = 1.1 + side * 8.4
            m.block(-24.0, uy, 10.75, .75, .75, 1.2, a.trim)
            m.block(-24.0, uy, 11.95, .60, .60, 1.3, a.trim, top=(.08, .08))

    f = face(fx, 1.1, 0, -1, 0)
    # Pediment gable + stone cross
    a.pediment_cap(f, 0, 17.55, 12.2, 5.6, .55, red, style="tri")
    if lod < 2:
        _open_box(m, f, -5.9, 5.9, 17.4, 17.85, -0.02, .68, a.trim)
        m.beam(f(-6.1, 17.55, .60), f(0, 23.15, .60), .44, a.trim)
        m.beam(f(6.1, 17.55, .60), f(0, 23.15, .60), .44, a.trim)
        a.cross(fx - .45, 1.1, 23.15, 1.4, mat=a.trim)

    # West portal, paired Baroque pilasters, niches & upper order windows
    _round_arch_window(a, f, 0, .2, 2.7, 5.3, lights=1)
    if lod < 2:
        # Deeper portal: jambs, stepped archivolt and panelled timber leaves.
        for side in (-1, 1):
            _open_box(m, f, side * 1.49, side * 1.72, .2, 5.35, -0.02, .34,
                      a.trim)
        for k in range(5):
            ang = math.pi * (k + .5) / 5
            u = 1.62 * math.cos(ang)
            z = 5.35 + 1.62 * math.sin(ang)
            _open_box(m, f, u - .22, u + .22, z - .18, z + .18, -0.02, .36,
                      a.trim)
        _open_box(m, f, -.22, .22, 6.75, 7.10, -0.02, .40, a.trim)
        # Dark double doors with raised panels and a central mullion.
        for side in (-1, 1):
            m.add([f(side * .10, .35, .10), f(side * 1.26, .35, .10),
                   f(side * 1.26, 4.95, .10), f(side * .10, 4.95, .10)],
                  [(0, 1, 2, 3)], a.timber)
            for pz in (1.45, 3.05):
                _open_box(m, f, side * .28, side * 1.06, pz, pz + 1.26, .10,
                          .16, a.iron)
        a.pediment_cap(f, 0, 5.75, 3.6, 1.25, .36, a.trim, style="tri")
        _round_arch_window(a, f, 0, 11.4, 1.7, 3.8, lights=2)
    for u in (-7.4, -4.1, 4.1, 7.4):
        _open_box(m, f, u - .36, u + .36, 1.7, 10.1, -0.01, .24, a.trim)
        if lod == 0:
            # Attic bases and moulded capitals on the giant pilasters.
            _open_box(m, f, u - .47, u + .47, 1.34, 1.70, -0.01, .31, a.trim)
            _open_box(m, f, u - .47, u + .47, 10.10, 10.52, -0.01, .33, a.trim)
            _open_box(m, f, u - .30, u + .30, 10.32, 10.42, -0.01, .40,
                      relief_stone)
        if lod < 2:
            a.recessed_window(f, u * .78, 2.6, 1.15, 2.3, pediment_kind="seg", mullions=False, pane=a.dark)
            a.recessed_window(f, u * .78, 6.4, 1.10, 1.8, pediment_kind="none", mullions=False, pane=a.dark)
    if lod == 0:
        for u in (-4.8, -2.5, 2.5, 4.8):
            _open_box(m, f, u - .30, u + .30, 10.75, 17.0, -0.01, .22, a.trim)
        for u in (-3.65, 3.65):
            a.recessed_window(f, u, 11.8, 1.05, 2.3, pediment_kind="tri", mullions=False, pane=a.dark)
        # Pediment tympanum relief and oval oculus (on the gable front plane).
        fg = lambda u, v, p=0.0: f(u, v, p + 0.57)
        _relief_panel(m, fg, 0, 18.15, 6.2, 1.25, relief_stone, blocks=5)
        _oval_window(a, fg, 0, 20.55, 1.05, 1.30)
        # Carved stone rosettes on the volute-scroll wings (wing face x = -24.30).
        fw = face(-24.30, 1.1, 0, -1, 0)
        for ctr in (-7.4, 7.4):
            n = 8
            pts = [(ctr + .52 * math.cos(math.tau * i / n),
                    14.2 + .52 * math.sin(math.tau * i / n)) for i in range(n)]
            p0, p1 = fw(0, 0, 0), fw(0, 0, 1)
            n_dir = (p1[0] - p0[0], p1[1] - p0[1])
            for pa, pb in zip(pts, pts[1:] + pts[:1]):
                _strip(m, fw(*pa, .06), fw(*pb, .06), n_dir, .10, .16, a.trim)
            _open_box(m, fw, ctr - .14, ctr + .14, 14.06, 14.34, .04, .20,
                      a.trim)
        # Small shell-headed niches between the portal and the outer bays.
        for u in (-2.55, 2.55):
            _oval_window(a, f, u, 2.2, .38, .72)
        # Warm sunlit ochre panels on the volute wings break the flat field.
        for side in (-1, 1):
            _open_box(m, fw, side * 5.65, side * 8.95, 11.0, 12.1, -0.02, .05,
                      red_light)


if __name__ == "__main__":
    export("prague-st-george", SIZE, build, grade=GRADE)
