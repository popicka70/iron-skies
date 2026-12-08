"""Arcul de Triumf, Bucharest — June 1944 (spec 0010, balkans-romania-1944).

The pinned Romania extract maps the monument as way/217851530 (building=
triumphal_arch, historic=monument, Q12721075): 263 m2, oriented envelope
26.61 x 9.89 m at 48.481 deg.  Petre Antonescu's stone arch replaced the 1922
concrete-and-plaster arch and was inaugurated on 1 December 1936; it is 27 m
high on a 25 x 11.5 m foundation, with sculptural groups by Ion Jalea and
Dimitrie Paciurea (en.wikipedia "Arcul de Triumf"; the 1936 date and 27 m are
also in the R17 region row).  The 1941 Staatsarchiv Freiburg photograph shows
the warm grey stone, the great arch, the panelled pylons and the attic.

June 1944 state: standing, plain stone; the 2014-16 restoration is later.  The
exterior is modelled without the royal crown relief, flags or any other
insignia (the brief's rule); the sculptural groups are shallow neutral panels.

Round 30 (wave 30A): the light-grey tone is corrected to a warm weathered
Bucharest beige-grey; composite pilaster orders with Attic bases, fluted shafts
and carved capitals frame the 11 m barrel vault; the vault gains a coffered
soffit, a recessed archivolt and a stepped keystone; the pier panels carry
high-relief neutral figure groups; the frieze/entablature gains an aniconic
inscription panel and a dentilled cornice; the attic panels carry carved
wreaths/rosettes; and a stepped stone terrace plinth reaches -7 m.

Frame: model_placement's oriented-envelope frame, origin = envelope centre,
+X bearing 48.481 deg along the 25 m façade; the road passes through along Y.
The GLO-90 height source samples 87.6-90.6 m over the site (89.1 m at the
centre); the arch is seated on a stepped plinth matching the real foundation.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import panel, figure

SIZE = (26.612, 9.893)
HALF_W = 13.3          # 26.6 m mapped width
HALF_D = 4.75          # 9.5 m mapped depth
OPEN = 5.5             # half of the 11 m arch opening
SPRING = 12.0          # arch springing
RING = 1.15            # voussoir thickness
ATTIC = 20.0           # attic base
TOP = 27.0             # parapet apex


def build(m, lod):
    stone = material("arcul_stone", (0.315, 0.268, 0.200), 0.90)
    trim = material("arcul_trim", (0.392, 0.338, 0.255), 0.86)
    shadow = material("arcul_shadow", (0.105, 0.094, 0.078), 0.95, double_sided=True)
    coffer = material("arcul_coffer", (0.145, 0.128, 0.104), 0.94, double_sided=True)

    def face_plus(cx):
        def frame(u, z, p=0.0):
            return (cx + u, HALF_D - 0.15 + p, z)
        return frame

    def face_minus(cx):
        def frame(u, z, p=0.0):
            return (cx + u, -HALF_D + 0.15 - p, z)
        return frame

    def plate(frame, u0, u1, z0, z1, p0, p1, mat):
        front = [frame(u0, z0, p0), frame(u1, z0, p0),
                 frame(u1, z1, p0), frame(u0, z1, p0)]
        back = [frame(u0, z0, p1), frame(u1, z0, p1),
                frame(u1, z1, p1), frame(u0, z1, p1)]
        m.prism(front, back, mat)

    def disc(frame, u, z, r, p0, p1, mat, sides=12):
        m.beam(frame(u, z, p0), frame(u, z, p1), 2 * r, mat,
               depth=2 * r, sides=sides)

    # ---- stepped stone terrace plinth (to -7.0 m) ------------------------
    for z, w, d in ((-7.0, 24.0, 8.2), (-5.0, 25.2, 8.8),
                    (-3.0, 26.0, 9.2), (-1.5, 26.4, 9.45)):
        m.block(0.0, 0.0, z, w, d, 2.0 if z != -1.5 else 1.5, trim,
                top=(w + 0.1, d + 0.05))
    # ---- plinth and pylons ------------------------------------------------
    m.block(0.0, 0.0, 0.0, 2 * HALF_W, 2 * HALF_D, 1.0, trim)
    pylon_cx = {}
    for sx in (-1.0, 1.0):
        cx = sx * (OPEN + (HALF_W - OPEN) / 2)
        pylon_cx[sx] = cx
        m.block(cx, 0.0, 1.0, HALF_W - OPEN, 2 * HALF_D - 0.3, ATTIC - 1.0,
                stone)
    # ---- arch ring and spandrels -----------------------------------------
    seg = (24, 16, 10)[lod]
    for i in range(seg):
        a0 = math.pi * i / seg
        a1 = math.pi * (i + 1) / seg
        inner0 = (OPEN * math.cos(a0), SPRING + OPEN * math.sin(a0))
        inner1 = (OPEN * math.cos(a1), SPRING + OPEN * math.sin(a1))
        outer0 = ((OPEN + RING) * math.cos(a0),
                  SPRING + (OPEN + RING) * math.sin(a0))
        outer1 = ((OPEN + RING) * math.cos(a1),
                  SPRING + (OPEN + RING) * math.sin(a1))
        front = [(inner0[0], -HALF_D + 0.15, inner0[1]),
                 (inner1[0], -HALF_D + 0.15, inner1[1]),
                 (outer1[0], -HALF_D + 0.15, outer1[1]),
                 (outer0[0], -HALF_D + 0.15, outer0[1])]
        back = [(x, HALF_D - 0.15, z) for x, _, z in front]
        m.prism(front, back, trim)
    # spandrel fill above the arch, in 24 horizontal steps
    steps = (24, 16, 10)[lod]
    for k in range(steps):
        z0 = SPRING + (OPEN + RING) * k / steps
        z1 = SPRING + (OPEN + RING) * (k + 1) / steps
        if z0 < SPRING:
            continue
        t = (z0 - SPRING) / OPEN
        if t >= 1.0:
            half = 0.0
        else:
            half = OPEN * math.sqrt(max(0.0, 1.0 - t * t))
        if half < OPEN:
            for sx in (-1.0, 1.0):
                w = OPEN - half
                if w > 0.05:
                    m.block(sx * (half + w / 2), 0.0, z0, w,
                            2 * HALF_D - 0.3, z1 - z0, stone)
    m.block(0.0, 0.0, SPRING + OPEN + RING, 2 * OPEN, 2 * HALF_D - 0.3,
            ATTIC - (SPRING + OPEN + RING), stone)

    # ---- outer archivolt, stepped keystone and impost cornices ----------
    if lod < 2:
        for y in (-HALF_D + 0.15, HALF_D - 0.15):
            for i in range(seg):
                a0 = math.pi * i / seg
                a1 = math.pi * (i + 1) / seg
                inner0 = ((OPEN + RING + 0.10) * math.cos(a0),
                          SPRING + (OPEN + RING + 0.10) * math.sin(a0))
                inner1 = ((OPEN + RING + 0.10) * math.cos(a1),
                          SPRING + (OPEN + RING + 0.10) * math.sin(a1))
                outer0 = ((OPEN + RING + 0.40) * math.cos(a0),
                          SPRING + (OPEN + RING + 0.40) * math.sin(a0))
                outer1 = ((OPEN + RING + 0.40) * math.cos(a1),
                          SPRING + (OPEN + RING + 0.40) * math.sin(a1))
                out = 0.14 if y > 0 else -0.14
                front = [(inner0[0], y, inner0[1]), (inner1[0], y, inner1[1]),
                         (outer1[0], y, outer1[1]), (outer0[0], y, outer0[1])]
                back = [(x, y + out, z) for x, _, z in front]
                m.prism(front, back, trim)
            # Recessed inner order on the face of the arch.
            for i in range(seg):
                a0 = math.pi * i / seg
                a1 = math.pi * (i + 1) / seg
                r0, r1 = OPEN - 0.05, OPEN + 0.02
                pts = []
                for r, a in ((r0, a0), (r0, a1), (r1, a1), (r1, a0)):
                    pts.append((r * math.cos(a), y, SPRING + r * math.sin(a)))
                out = 0.06 if y > 0 else -0.06
                m.prism(pts, [(x, y + out, z) for x, _, z in pts], stone)
        # Stepped keystone at the crown of the arch.
        m.block(0.0, -HALF_D + 0.12, SPRING + OPEN - 0.35, 1.15, 0.60, 1.55, trim,
                top=(0.80, 0.50))
        m.block(0.0, -HALF_D + 0.02, SPRING + OPEN + 0.45, 0.80, 0.52, 0.80, trim,
                top=(0.55, 0.42))
        m.block(0.0, HALF_D - 0.12, SPRING + OPEN - 0.35, 1.15, 0.60, 1.55, trim,
                top=(0.80, 0.50))
        m.block(0.0, HALF_D - 0.02, SPRING + OPEN + 0.45, 0.80, 0.52, 0.80, trim,
                top=(0.55, 0.42))
        # Impost cornices at the springing, both faces.
        for y, out in ((-HALF_D + 0.15, -1.0), (HALF_D - 0.15, 1.0)):
            for sx in (-1.0, 1.0):
                m.block(sx * (OPEN + 0.95), y + out * 0.10, SPRING - 0.30,
                        2.0, 0.24, 0.28, trim)
                m.block(sx * (OPEN + 0.95), y + out * 0.10, SPRING + 0.02,
                        1.85, 0.22, 0.20, trim)

    # ---- coffered barrel vault and radial ribs ---------------------------
    if lod < 2:
        ribs = 9
        for i in range(ribs):
            a = math.pi * (i + 0.5) / ribs
            ca, sa = math.cos(a), math.sin(a)
            t = (-sa, ca)
            rr = (ca, sa)
            w, d = 0.22, 0.16
            quad = []
            for st, sr in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)):
                quad.append((OPEN * ca + t[0] * w * st + rr[0] * d * sr,
                             SPRING + OPEN * sa + t[1] * w * st + rr[1] * d * sr))
            front = [(x, -HALF_D + 0.16, z) for x, z in quad]
            back = [(x, HALF_D - 0.16, z) for x, z in quad]
            m.prism(front, back, trim)
        # Dark recessed coffer panels between the ribs.
        for i in range(ribs - 1):
            a0 = math.pi * (i + 0.5) / ribs + 0.06
            a1 = math.pi * (i + 1.5) / ribs - 0.06
            for y0, y1 in ((-3.6, -1.2), (-1.0, 1.0), (1.2, 3.6)):
                pts = [(OPEN * math.cos(a0) * 1.0, y0, SPRING + OPEN * math.sin(a0)),
                       (OPEN * math.cos(a1), y0, SPRING + OPEN * math.sin(a1)),
                       (OPEN * math.cos(a1), y1, SPRING + OPEN * math.sin(a1)),
                       (OPEN * math.cos(a0), y1, SPRING + OPEN * math.sin(a0))]
                m.add([(x * 0.995, y, z) for x, y, z in pts], [(0, 1, 2, 3)], coffer)

    # ---- composite pilaster orders on both main faces -------------------
    def order(frame, u, z0, z1, w, out_face, lod):
        # Attic base: three receding blocks.
        for dz, ww, dd in ((0.0, w + 0.42, 0.28), (0.32, w + 0.26, 0.23),
                           (0.58, w + 0.10, 0.19)):
            plate(frame, u - ww / 2, u + ww / 2, z0 + dz, z0 + dz + 0.32,
                  0.0, dd, trim)
        # Fluted shaft.
        plate(frame, u - w / 2, u + w / 2, z0 + 0.88, z1 - 0.95, 0.0, 0.19, stone)
        if lod == 0:
            for f in (-0.32, -0.10, 0.12, 0.34):
                plate(frame, u + f * w - 0.035, u + f * w + 0.035,
                      z0 + 1.0, z1 - 1.05, 0.19, 0.225, trim)
        # Capital: bell, abacus, volutes and a small central rosette.
        plate(frame, u - (w + 0.18) / 2, u + (w + 0.18) / 2,
              z1 - 0.95, z1 - 0.62, 0.0, 0.25, stone)
        plate(frame, u - (w + 0.40) / 2, u + (w + 0.40) / 2,
              z1 - 0.62, z1 - 0.30, 0.0, 0.30, trim)
        plate(frame, u - (w + 0.30) / 2, u + (w + 0.30) / 2,
              z1 - 0.30, z1, 0.0, 0.26, trim)
        if lod == 0:
            for s in (-1.0, 1.0):
                disc(frame, u + s * (w * 0.56), z1 - 0.46, 0.20, 0.18, 0.26, trim, 8)
            disc(frame, u, z1 - 0.46, 0.18, 0.20, 0.28, trim, 10)
            disc(frame, u, z1 - 0.46, 0.09, 0.28, 0.31, shadow, 8)

    if lod < 2:
        for make, ysgn in ((face_plus, 1.0), (face_minus, -1.0)):
            for sx in (-1.0, 1.0):
                for u in (-(HALF_W - 0.55), -9.4, -(OPEN + 0.55),
                          (OPEN + 0.55), 9.4, HALF_W - 0.55):
                    order(make(0.0), u, 1.1, 18.2, 0.72, ysgn, lod)

    # ---- high-relief neutral sculptural pier panels ----------------------
    if lod == 0:
        for factory in (face_plus, face_minus):
            for sx in (-1.0, 1.0):
                cx = pylon_cx[sx]
                make = factory(cx)
                # Raised stone field inside the lower panel.
                panel(m, make, 3.9, 2.75, 8.45, stone, trim, lod, arched=False)
                for u in (-0.95, 0.95):
                    figure(m, make, u, 3.05, 2.20, stone, lod, pose=0 if u < 0 else 1, depth=-0.08)
                # Upper panel: neutral wreath-and-shield relief, no heraldry.
                panel(m, make, 3.9, 9.35, 14.65, stone, trim, lod, arched=False)
                disc(make, 0.0, 12.0, 0.95, 0.10, 0.22, trim, 14)
                disc(make, 0.0, 12.0, 0.62, 0.22, 0.28, stone, 12)
                disc(make, 0.0, 12.0, 0.28, 0.28, 0.33, trim, 10)

    # ---- entablature, frieze and dentilled cornice -----------------------
    for z, h, w, d in ((ATTIC - 1.3, 0.5, 2 * HALF_W + 0.3, 2 * HALF_D + 0.1),
                       (ATTIC + 0.2, 0.35, 2 * HALF_W + 0.5, 2 * HALF_D + 0.3)):
        m.block(0.0, 0.0, z, w, d, h, trim)
    if lod < 2:
        # Bold frieze band with a recessed aniconic inscription panel.
        for y, out in ((-HALF_D + 0.02, -1.0), (HALF_D - 0.02, 1.0)):
            m.block(0.0, y + out * 0.06, 18.35, 2 * HALF_W - 0.3, 0.28, 0.85, trim)
            m.block(0.0, y + out * 0.14, 18.48, 2 * HALF_W - 1.0, 0.16, 0.42, stone)
        # Dentil course under the main cornice.
        for y, out in ((-HALF_D + 0.02, -1.0), (HALF_D - 0.02, 1.0)):
            n = 26 if lod == 0 else 16
            for i in range(n):
                x = -HALF_W + 0.55 + i * (2 * HALF_W - 1.1) / (n - 1)
                m.block(x, y + out * 0.12, 18.86, 0.34, 0.22, 0.26, trim,
                        top=(0.26, 0.18))
    m.block(0.0, 0.0, ATTIC + 0.55, 2 * HALF_W, 2 * HALF_D - 0.3,
            25.2 - (ATTIC + 0.55), stone)
    m.block(0.0, 0.0, 25.2, 2 * HALF_W + 0.4, 2 * HALF_D + 0.2, 0.5, trim)
    m.block(0.0, 0.0, 25.7, 2 * HALF_W - 0.5, 2 * HALF_D - 0.6, 1.3, stone)

    # ---- attic panels with carved wreaths / rosettes ---------------------
    if lod < 2:
        for factory in (face_plus, face_minus):
            for u in (-8.4, 0.0, 8.4):
                make = factory(u)
                panel(m, make, 4.2, 21.2, 24.4, shadow, trim, lod, arched=False)
                # Carved laurel wreath ring and central rosette (neutral).
                for i in range(12):
                    a0 = math.tau * i / 12
                    a1 = math.tau * (i + 1) / 12
                    r = 0.78
                    p0 = make(r * math.cos(a0), 22.8 + r * math.sin(a0), 0.10)
                    p1 = make(r * math.cos(a1), 22.8 + r * math.sin(a1), 0.10)
                    m.beam(p0, p1, 0.13 if lod == 0 else 0.18, trim)
                disc(make, 0.0, 22.8, 0.34, 0.10, 0.22, trim, 10)
                disc(make, 0.0, 22.8, 0.17, 0.22, 0.28, shadow, 8)
            # Attic corner pilaster strips.
            make = factory(0.0)
            for u in (-11.2, 11.2):
                plate(make, u - 0.30, u + 0.30, 20.7, 25.0, 0.0, 0.16, stone)

    # ---- vertical pilaster strips on the pylons --------------------------
    for sx in (-1.0, 1.0):
        for frac in ((0.12, 0.88) if lod < 2 else ()):
            px = sx * (OPEN + (HALF_W - OPEN) * frac)
            for y in (-HALF_D + 0.05, HALF_D - 0.05):
                m.block(px, y, 1.4, 0.55, 0.35, 18.2, trim)
    # pedestal blocks on the plinth
    for sx in (-1.0, 1.0):
        cx = sx * (OPEN + (HALF_W - OPEN) / 2)
        m.block(cx, 0.0, 1.0, HALF_W - OPEN + 0.2, 2 * HALF_D + 0.1, 0.6, trim)


if __name__ == "__main__":
    export("arcul-de-triumf", SIZE, build, grade=(0.0, 0.0))
