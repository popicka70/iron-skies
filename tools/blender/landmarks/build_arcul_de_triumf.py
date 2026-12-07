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
insignia (the brief's rule); the sculptural groups are shallow plain panels.

Frame: model_placement's oriented-envelope frame, origin = envelope centre,
+X bearing 48.481 deg along the 25 m façade; the road passes through along Y.
The GLO-90 height source samples 87.6-90.6 m over the site (89.1 m at the
centre); the arch is seated on a 1 m plinth matching the real foundation.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_arcul_de_triumf.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import panel

SIZE = (26.612, 9.893)
HALF_W = 13.3          # 26.6 m mapped width
HALF_D = 4.75          # 9.5 m mapped depth
OPEN = 5.5             # half of the 11 m arch opening
SPRING = 12.0          # arch springing
RING = 1.15            # voussoir thickness
ATTIC = 20.0           # attic base
TOP = 27.0             # parapet apex


def build(m, lod):
    stone = material("arcul_stone", (0.26, 0.235, 0.185), 0.90)
    trim = material("arcul_trim", (0.33, 0.30, 0.235), 0.86)
    shadow = material("arcul_shadow", (0.11, 0.105, 0.095), 0.95)

    def face_plus(cx):
        def frame(u, z, p=0.0):
            return (cx + u, HALF_D - 0.15 + p, z)
        return frame

    def face_minus(cx):
        def frame(u, z, p=0.0):
            return (cx + u, -HALF_D + 0.15 - p, z)
        return frame

    # ---- plinth and pylons ------------------------------------------------
    m.block(0.0, 0.0, 0.0, 2 * HALF_W, 2 * HALF_D, 1.0, trim)
    for sx in (-1.0, 1.0):
        cx = sx * (OPEN + (HALF_W - OPEN) / 2)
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

    # ---- entablature, attic and parapet ----------------------------------
    for z, h, w, d in ((ATTIC - 1.3, 0.5, 2 * HALF_W + 0.3, 2 * HALF_D + 0.1),
                       (ATTIC + 0.2, 0.35, 2 * HALF_W + 0.5, 2 * HALF_D + 0.3)):
        m.block(0.0, 0.0, z, w, d, h, trim)
    m.block(0.0, 0.0, ATTIC + 0.55, 2 * HALF_W, 2 * HALF_D - 0.3,
            25.2 - (ATTIC + 0.55), stone)
    m.block(0.0, 0.0, 25.2, 2 * HALF_W + 0.4, 2 * HALF_D + 0.2, 0.5, trim)
    m.block(0.0, 0.0, 25.7, 2 * HALF_W - 0.5, 2 * HALF_D - 0.6, 1.3, stone)

    # ---- façade panels (plain, no insignia) ------------------------------
    if lod == 0:
        for make in (face_plus, face_minus):
            for sx in (-1.0, 1.0):
                cx = sx * (OPEN + (HALF_W - OPEN) / 2)
                panel(m, make(cx), 3.4, 3.0, 8.2, shadow, trim, lod,
                      arched=False)
                panel(m, make(cx), 3.4, 9.6, 14.4, shadow, trim, lod,
                      arched=False)
            for u in (-8.4, 0.0, 8.4):
                panel(m, make(u), 4.2, 21.2, 24.4, shadow, trim, lod,
                      arched=False)
    # vertical pilaster strips on the pylons
    for sx in (-1.0, 1.0):
        for frac in ((0.12, 0.88) if lod < 2 else ()):
            px = sx * (OPEN + (HALF_W - OPEN) * frac)
            for y in (-HALF_D + 0.05, HALF_D - 0.05):
                m.block(px, y, 1.4, 0.55, 0.35, 18.2, trim)
    # frieze band under the attic cornice
    for y in (-HALF_D + 0.02, HALF_D - 0.02):
        m.block(0.0, y, 18.4, 2 * HALF_W - 0.2, 0.3, 0.8, trim)
    # pedestal blocks on the plinth
    for sx in (-1.0, 1.0):
        cx = sx * (OPEN + (HALF_W - OPEN) / 2)
        m.block(cx, 0.0, 1.0, HALF_W - OPEN + 0.2, 2 * HALF_D + 0.1, 0.6, trim)


if __name__ == "__main__":
    export("arcul-de-triumf", SIZE, build, grade=(0.0, 0.0))
