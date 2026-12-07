"""Romanian Athenaeum, Bucharest — June 1944 (spec 0010, balkans-romania-1944).

The pinned Romania extract maps the concert hall as way/16291602 (amenity=
theatre, building=civic, height=41, Q755457): 3,279 m2, oriented envelope
71.71 x 53.59 m at 33.9943 deg.  Albert Galleron's Neoclassical Athenaeum was
opened in 1888 (work continued to 1897) on the foundations of a riding school,
hence the circular hall: the auditorium is 30 m in diameter with 794 seats and
the dome 29.16 m across, total height 41 m; the front is a six-column Ionic
portico with a triangular pediment (George Enescu Philharmonic official history;
citycomfort/builtconstructions dimension summaries; en.wikipedia).  Ground
floor foyer rotunda under the auditorium, marble stairs.

June 1944 state: standing, in use; the official history's WWII section records
the Athenaeum's wartime cultural role and no structural damage, and the 1992
restoration addressed decades of neglect rather than bomb damage.  The model
keeps the 1944 exterior and omits the 1992 restoration details.  Plain
exterior: the five mosaic medallions and the inscription are simplified away.

Frame: model_placement's oriented-envelope frame, origin = envelope centre,
+X bearing 33.9943 deg (away from the portico, which faces -X onto the garden).
The GLO-90 height source samples 83.9-93.2 m over a +/-60 m grid around the
centre (90.6 m at the centre), so the model carries 3 m of footings and no
podium; the stylobate steps are the real 2.2 m.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_romanian_athenaeum.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import column, dome, panel

SIZE = (71.707, 53.592)
BASE = -3.0


def build(m, lod):
    stone = material("athenaeum_stone", (0.235, 0.205, 0.155), 0.90)
    trim = material("athenaeum_trim", (0.30, 0.27, 0.205), 0.86)
    shadow = material("athenaeum_shadow", (0.10, 0.095, 0.085), 0.95)
    glass = material("athenaeum_glass", (0.055, 0.06, 0.065), 0.35, 0.1)
    lead = material("athenaeum_lead", (0.155, 0.16, 0.16), 0.78)
    dome_metal = material("athenaeum_dome", (0.075, 0.105, 0.09), 0.7, 0.2)
    dome_trim = material("athenaeum_dome_trim", (0.22, 0.25, 0.22), 0.6, 0.3)

    def front(u, z, p=0.0):
        """Front-facade frame: u along +Y, p towards -X (out of the building)."""
        return (-26.2 - p, u, z)

    def bay(centre_u):
        """Panel frame with the bay centre baked in (panel's u is local)."""
        def frame(u, z, p=0.0):
            return (-26.2 - p, centre_u + u, z)
        return frame

    # ---- footings and main block -----------------------------------------
    m.block(0.0, 0.0, BASE, 63.0, 53.6, -BASE, stone)
    # main block body, cornice band and parapet
    m.block(-0.75, 0.0, 0.0, 51.0, 53.6, 16.6, stone)
    # cornice band (four strips, not a solid slab)
    for x in (-26.2, 24.7):
        m.block(x, 0.0, 16.6, 1.4, 54.4, 0.7, trim)
    for y in (-26.9, 26.9):
        m.block(-0.75, y, 16.6, 51.8, 1.4, 0.7, trim)
    # dark lead roof strips around the auditorium drum
    m.block(-0.75, 20.6, 17.3, 51.0, 11.9, 0.22, lead)
    m.block(-0.75, -20.6, 17.3, 51.0, 11.9, 0.22, lead)
    m.block(-20.4, 0.0, 17.3, 11.4, 29.2, 0.22, lead)
    m.block(19.7, 0.0, 17.3, 9.8, 29.2, 0.22, lead)
    # parapet ring
    for x in (-26.2, 24.7):
        m.block(x, 0.0, 17.5, 0.5, 53.6, 0.9, stone)
    for y in (-26.55, 26.55):
        m.block(-0.75, y, 17.5, 51.0, 0.5, 0.9, stone)

    # ---- rear / stage annex filling the mapped north-east diagonal -------
    m.block(30.0, 17.0, 0.0, 11.8, 19.0, 11.0, stone)
    m.add([(24.1, 7.5, 11.0), (35.9, 7.5, 11.0), (35.9, 26.5, 11.0),
           (24.1, 26.5, 11.0), (30.0, 7.5, 13.6), (30.0, 26.5, 13.6)],
          [(0, 5, 4, 1), (1, 4, 5, 2), (2, 5, 3), (3, 5, 0)], lead)
    m.block(28.5, 0.0, 0.0, 7.6, 16.0, 9.4, stone)
    m.block(28.5, 0.0, 9.4, 8.2, 16.6, 0.5, trim)

    # ---- front portico ----------------------------------------------------
    # stylobate: five steps up to the portico floor at 2.2 m
    for i in range(5):
        z = i * 0.44
        m.block(-31.2, 0.0, z, 10.4 - i * 0.5, 30.4 - i * 0.5, 0.44, trim)
    m.block(-31.2, 0.0, 2.2, 10.0, 30.0, 0.5, stone)
    # six Ionic columns on the portico line
    for j in range(6):
        u = -12.5 + j * 5.0
        column(m, -33.2, u, 2.7, 11.2, 0.70, stone, trim, lod)
    # antae at the portico sides
    for u in (-14.6, 14.6):
        m.block(-31.0, u, 2.7, 8.0, 1.4, 11.2, stone)
        m.block(-31.0, u, 13.9, 8.4, 1.8, 0.6, trim)
    # entablature and pediment
    m.block(-31.2, 0.0, 13.9, 10.6, 30.2, 2.2, stone)
    m.block(-31.2, 0.0, 16.1, 11.0, 30.6, 0.6, trim)
    m.block(-31.2, 0.0, 16.7, 10.4, 30.0, 1.3, stone)
    # pediment: explicit prism so the front triangle faces the garden (-X)
    prof = [(-15.0, 18.0), (15.0, 18.0), (0.0, 22.6)]
    xf, xb = -36.3, -30.0
    front = [(xf, u, z) for u, z in reversed(prof)]
    back = [(xb, u, z) for u, z in prof]
    m.add([*front, *back],
          [(2, 1, 0), (3, 4, 5), (0, 3, 4, 1), (1, 4, 5, 2), (2, 5, 3, 0)],
          stone)
    for a, b in zip(prof, prof[1:] + prof[:1]):
        m.beam((xf - 0.1, a[0], a[1]), (xf - 0.1, b[0], b[1]), 0.4, trim,
               sides=4)
    # inscription band on the frieze (plain, no lettering)
    m.block(-36.55, 0.0, 14.6, 0.18, 20.0, 0.7, trim)

    # ---- front wall behind the portico -----------------------------------
    # three tall door bays in the recessed centre
    for u in (-4.0, 0.0, 4.0):
        panel(m, bay(u), 2.4, 2.7, 8.2, shadow, trim, lod, arched=True)
        m.block(-26.35, u, 2.7, 0.3, 2.7, 5.4, glass)
    for u in (-10.0, 10.0):
        panel(m, bay(u), 2.2, 2.7, 8.0, shadow, trim, lod, arched=True)
    # upper storey windows across the recessed centre and wings
    for u in (-12.0, -8.0, -4.0, 0.0, 4.0, 8.0, 12.0):
        panel(m, bay(u), 1.7, 10.4, 14.3, shadow, trim, lod, arched=False)
        m.block(-26.35, u, 10.4, 0.3, 1.9, 3.9, glass)
    # side wings' outer bays: the X-pattern grilles from the facade
    for side in (-1.0, 1.0):
        for u in (side * 17.0, side * 21.0):
            panel(m, bay(u), 1.9, 3.2, 7.6, shadow, trim, lod, arched=True)
            m.block(-26.35, u, 3.2, 0.3, 2.1, 4.4, glass)
            panel(m, bay(u), 1.9, 9.8, 13.6, shadow, trim, lod, arched=False)
            m.block(-26.35, u, 9.8, 0.3, 2.1, 3.8, glass)
        for u in (side * 24.4,):
            panel(m, bay(u), 2.4, 9.6, 14.0, shadow, trim, lod, arched=False)
            for sgn in (-1.0, 1.0):
                m.beam((-26.35, u - 1.0, 10.0), (-26.35, u + 1.0, 13.6),
                       0.14, trim, sides=4)
                m.beam((-26.35, u + 1.0, 10.0), (-26.35, u - 1.0, 13.6),
                       0.14, trim, sides=4)
    for u in (-14.0, -6.5, 6.5, 14.0):
        m.block(-26.32, u, 2.7, 0.55, 0.9, 13.6, trim)
    # rusticated ground-floor band and a first-floor string course
    for z in (3.6, 8.2, 16.2):
        m.block(-0.75, 0.0, z, 51.4, 54.0, 0.22, trim)

    # ---- circular auditorium drum and dome -------------------------------
    cx, cy = 0.0, 0.0
    r = 14.58
    # drum wall from inside the roof to 26.4 m
    rings = [(16.0, r), (17.6, r + 0.25), (25.4, r + 0.25), (26.4, r + 0.55)]
    verts = []
    faces = []
    n = 48
    for k, (z, rr) in enumerate(rings):
        for i in range(n):
            verts.append((cx + rr * math.cos(math.tau * i / n),
                          cy + rr * math.sin(math.tau * i / n), z))
    for k in range(len(rings) - 1):
        for i in range(n):
            j = (i + 1) % n
            faces.append((k * n + i, k * n + j, (k + 1) * n + j,
                          (k + 1) * n + i))
    faces.append(tuple(range(n - 1, -1, -1)))
    m.add(verts, faces, stone)
    # engaged columns and window bays around the drum
    for i in range(16):
        a = math.tau * i / 16.0
        px, py = cx + (r + 0.5) * math.cos(a), cy + (r + 0.5) * math.sin(a)
        if lod == 0:
            m.beam((px, py, 17.4), (px, py, 25.2), 0.75, trim, sides=6)
        ux, uy = -math.sin(a), math.cos(a)
        for off in (-1.1, 1.1):
            m.beam((px + ux * off, py + uy * off, 18.1),
                   (px + ux * off, py + uy * off, 23.6), 0.45, glass, sides=4)
    # cornice ring
    n2 = 32
    ringv = [(cx + (r + 1.1) * math.cos(math.tau * i / n2),
              cy + (r + 1.1) * math.sin(math.tau * i / n2), 26.4)
             for i in range(n2)]
    ringu = [(cx + (r + 1.1) * math.cos(math.tau * i / n2),
              cy + (r + 1.1) * math.sin(math.tau * i / n2), 27.0)
             for i in range(n2)]
    m.prism(ringv, ringu, trim)
    # main dome, lantern and finial
    dome(m, cx, cy, 27.0, r + 0.35, 9.6, dome_metal, dome_trim, lod,
         ogive=0.82, ribs=16)
    m.block(cx, cy, 36.2, 5.2, 5.2, 0.5, trim)
    m.block(cx, cy, 36.7, 3.6, 3.6, 2.2, stone)
    dome(m, cx, cy, 38.9, 2.0, 1.4, dome_metal, dome_trim, lod, ribs=6)
    # tripod finial
    for k in range(3):
        a = math.tau * k / 3.0 + 0.4
        m.beam((cx + 1.1 * math.cos(a), cy + 1.1 * math.sin(a), 40.2),
               (cx + 0.25 * math.cos(a), cy + 0.25 * math.sin(a), 41.6),
               0.16, trim, sides=4)

    # ---- rear windows and service doors ---------------------------------
    for u in (-8.0, 0.0, 8.0):
        m.block(24.85, u, 0.0, 0.2, 2.0, 4.6, shadow)


if __name__ == "__main__":
    export("romanian-athenaeum", SIZE, build, grade=(0.0, 0.0))
