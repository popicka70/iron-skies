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
            _round_arch_window(a, f, 0, 24.8, tw * .48, 3.2, lights=3)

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
    a = PragueMasonry(m, lod, base=-6, stone=(.432, .381, .278),
                      trim=(.566, .489, .351), roof=(.110, .096, .073))
    red = material("Baroque red ochre limewash", (.355, .095, .048), .94)

    # Romanesque basilica aisles, tall clerestory nave, side chapels & apse
    a.body(-24.1, 13.5, 1.2, 15.6, 11.4)
    a.body(-23.6, 15.7, .1, 9.9, 15.2)
    a.hip_or_mansard_roof(-3.95, .1, 39.6, 10.4, 15.2, 21.0, a.tile, style="hip", chimneys=0)
    a.apse(13.2, .1, 10.1, 5.15, 12.6, 16.8, mat=a.wall)
    if lod < 2:
        for ang_deg in (-48, 0, 48):
            r = math.radians(ang_deg)
            fa = face(13.2 + 10.1 * math.cos(r), .1 + 5.15 * math.sin(r), 0,
                      math.cos(r), math.sin(r))
            _round_arch_window(a, fa, 0, 6.8, 1.05, 2.8, lights=1)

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
        a.pediment_cap(f, 0, 5.75, 3.6, 1.25, .36, a.trim, style="tri")
        _round_arch_window(a, f, 0, 11.4, 1.7, 3.8, lights=2)
    for u in (-7.4, -4.1, 4.1, 7.4):
        _open_box(m, f, u - .36, u + .36, 1.7, 10.1, -0.01, .24, a.trim)
        if lod < 2:
            a.recessed_window(f, u * .78, 2.6, 1.15, 2.3, pediment_kind="seg", mullions=False, pane=a.dark)
            a.recessed_window(f, u * .78, 6.4, 1.10, 1.8, pediment_kind="none", mullions=False, pane=a.dark)
    if lod == 0:
        for u in (-4.8, -2.5, 2.5, 4.8):
            _open_box(m, f, u - .30, u + .30, 10.75, 17.0, -0.01, .22, a.trim)
        for u in (-3.65, 3.65):
            a.recessed_window(f, u, 11.8, 1.05, 2.3, pediment_kind="tri", mullions=False, pane=a.dark)


if __name__ == "__main__":
    export("prague-st-george", SIZE, build, grade=GRADE)
