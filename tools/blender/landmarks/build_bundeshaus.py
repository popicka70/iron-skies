"""Bundeshaus (Federal Palace of Switzerland), Bern — mid-1944 intact exterior.

Author: Iron Skies contributors
Anchor: OSM way/254958900 (Bundeshaus - Parlamentsgebaeude, OBB 85.730 x 70.797 m,
        heading 75 deg). Models the complete 312 m Neo-Renaissance three-wing
        complex across Bundesplatz and Bundesterrasse:
  - Central Parlamentsgebaeude (Hans Wilhelm Auer, 1894-1902): rusticated
    3-arch north entrance arcade, 4-column Corinthian portico with triangular
    pediment, two domed shoulder pavilions, south semicircular Nationalrat apse
    (Halbrund), tall clerestory drum, and 64 m ribbed verdigris copper dome
    with golden ribs and octagonal cupola lantern.
  - Symmetrical 2-story arcaded connecting galleries fanning into Bundeshaus
    West (way/27132721) and Bundeshaus Ost (way/219338374), with north-facing
    U-courtyards, projecting risalit pavilions, hipped slate roofs, and deep
    Bundesterrasse retaining masonry on the steep Aare bluff.
Intact neutral mid-1944 state: plain architectural exterior, no flags.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import landmark_mesh as lm  # noqa: E402

SIZE = (85.730, 70.797)
GRADE = (0.0, 20.0)
BASE_NORTH = -7.5
BASE_SOUTH = -22.5


class Frame:
    """2D rotated placement helper around local origin (ox, oy) by angle deg."""

    def __init__(self, deg: float = 0.0, ox: float = 0.0, oy: float = 0.0) -> None:
        rad = math.radians(deg)
        self.c = math.cos(rad)
        self.s = math.sin(rad)
        self.ox = ox
        self.oy = oy

    def pt(self, u: float, v: float) -> tuple[float, float]:
        return (self.ox + u * self.c - v * self.s, self.oy + u * self.s + v * self.c)

    def box(self, mesh: lm.Mesh, u0: float, u1: float, v0: float, v1: float,
            z0: float, z1: float, mat, *, inset: float = 0.0) -> None:
        lower = [
            (*self.pt(u0, v0), z0),
            (*self.pt(u1, v0), z0),
            (*self.pt(u1, v1), z0),
            (*self.pt(u0, v1), z0),
        ]
        upper = [
            (*self.pt(u0 + inset, v0 + inset), z1),
            (*self.pt(u1 - inset, v0 + inset), z1),
            (*self.pt(u1 - inset, v1 - inset), z1),
            (*self.pt(u0 + inset, v1 - inset), z1),
        ]
        mesh.prism(lower, upper, mat)

    def hip_roof(self, mesh: lm.Mesh, u0: float, u1: float, v0: float, v1: float,
                 z0: float, z1: float, mat, *, ridge_inset: float | None = None) -> None:
        du = u1 - u0
        dv = v1 - v0
        if ridge_inset is None:
            ridge_inset = 0.42 * min(du, dv)
        ru0 = u0 + min(ridge_inset, du * 0.46)
        ru1 = u1 - min(ridge_inset, du * 0.46)
        rv0 = v0 + min(ridge_inset, dv * 0.46)
        rv1 = v1 - min(ridge_inset, dv * 0.46)
        lower = [
            (*self.pt(u0, v0), z0),
            (*self.pt(u1, v0), z0),
            (*self.pt(u1, v1), z0),
            (*self.pt(u0, v1), z0),
        ]
        upper = [
            (*self.pt(ru0, rv0), z1),
            (*self.pt(ru1, rv0), z1),
            (*self.pt(ru1, rv1), z1),
            (*self.pt(ru0, rv1), z1),
        ]
        mesh.prism(lower, upper, mat)

    def gable(self, mesh: lm.Mesh, uc: float, half_w: float, v0: float, v1: float,
              z0: float, z1: float, mat) -> None:
        pts = [
            (*self.pt(uc - half_w, v0), z0),
            (*self.pt(uc + half_w, v0), z0),
            (*self.pt(uc, v0), z1),
            (*self.pt(uc - half_w, v1), z0),
            (*self.pt(uc + half_w, v1), z0),
            (*self.pt(uc, v1), z1),
        ]
        start = len(mesh.verts)
        for p in pts:
            mesh.verts.append(p)
        faces = [
            (0, 1, 2),
            (3, 5, 4),
            (0, 2, 5, 3),
            (1, 4, 5, 2),
            (0, 3, 4, 1),
        ]
        mesh.add_faces(start, faces, mat)


def _add_window_row(mesh: lm.Mesh, f: Frame, us: list[float], v_face: float,
                    normal_v: float, w: float, z0: float, z1: float,
                    mat_dark, *, depth: float = 0.25) -> None:
    v0 = v_face - depth * 0.3 if normal_v > 0 else v_face - depth
    v1 = v_face + depth if normal_v > 0 else v_face + depth * 0.3
    for u in us:
        f.box(mesh, u - w * 0.5, u + w * 0.5, v0, v1, z0, z1, mat_dark)


def _add_window_row_u(mesh: lm.Mesh, f: Frame, u_face: float, normal_u: float,
                      vs: list[float], w: float, z0: float, z1: float,
                      mat_dark, *, depth: float = 0.25) -> None:
    u0 = u_face - depth * 0.3 if normal_u > 0 else u_face - depth
    u1 = u_face + depth if normal_u > 0 else u_face + depth * 0.3
    for v in vs:
        f.box(mesh, u0, u1, v - w * 0.5, v + w * 0.5, z0, z1, mat_dark)


def _add_cylinder(mesh: lm.Mesh, cx: float, cy: float, z0: float, z1: float,
                  r0: float, r1: float, segs: int, mat) -> None:
    lower = []
    upper = []
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        ca, sa = math.cos(a), math.sin(a)
        lower.append((cx + r0 * ca, cy + r0 * sa, z0))
        upper.append((cx + r1 * ca, cy + r1 * sa, z1))
    mesh.prism(lower, upper, mat)


def _build_central_parliament(mesh: lm.Mesh, mats: dict, lod: int) -> None:
    """Central Parlamentsgebaeude (way/254958900) and 64 m ribbed copper dome."""
    f = Frame(0.0, 0.0, 0.0)
    stone = mats["stone"]
    rustic = mats["rustic"]
    trim = mats["trim"]
    copper = mats["copper"]
    brass = mats["brass"]
    slate = mats["slate"]
    dark = mats["dark"]

    # Deep south terrace retaining substructure + main block lower body.
    # North main facade at Y=+28.0, south block face at Y=-19.1, corner wing ears at Y=[-29..-19].
    f.box(mesh, -26.5, 26.4, -19.1, 28.0, BASE_SOUTH, 6.8, rustic)
    f.box(mesh, -30.4, 30.5, 13.3, 28.0, BASE_NORTH, 6.8, rustic)
    f.box(mesh, -29.0, -18.5, -29.0, -18.5, BASE_SOUTH, 6.8, rustic)
    f.box(mesh, 18.5, 28.5, -29.0, -18.5, BASE_SOUTH, 6.8, rustic)

    # Upper two principal sandstone stories (z=6.8..20.8) + entablature cornice (z=20.8..22.0).
    f.box(mesh, -26.5, 26.4, -19.1, 28.0, 6.8, 20.8, stone)
    f.box(mesh, -30.4, 30.5, 13.3, 28.0, 6.8, 20.8, stone)
    f.box(mesh, -29.0, -18.5, -29.0, -18.5, 6.8, 20.8, stone)
    f.box(mesh, 18.5, 28.5, -29.0, -18.5, 6.8, 20.8, stone)

    # Side lower portico projections (west X=-40.7..-26.5, east X=26.4..40.8 at Y=-9.6..-1.8).
    f.box(mesh, -39.9, -26.4, -9.3, -1.7, BASE_SOUTH, 15.8, rustic)
    f.box(mesh, 26.2, 39.8, -9.6, -2.1, BASE_SOUTH, 15.8, rustic)
    f.hip_roof(mesh, -40.2, -26.2, -9.6, -1.5, 15.8, 18.8, slate)
    f.hip_roof(mesh, 26.0, 40.1, -9.8, -1.9, 15.8, 18.8, slate)

    # Bundesterrasse horizontal stone datum belt along south tower retaining bases (z=-1.6..0.0).
    f.box(mesh, -29.2, -18.2, -29.2, -18.2, -1.6, 0.0, trim)
    f.box(mesh, 18.2, 28.7, -29.2, -18.2, -1.6, 0.0, trim)

    # Cornice & balustrade rim.
    f.box(mesh, -31.0, 31.1, 13.0, 28.5, 20.8, 22.0, trim)
    f.box(mesh, -27.1, 27.0, -19.6, 13.5, 20.8, 22.0, trim)
    f.box(mesh, -29.4, -18.2, -29.4, -18.2, 20.8, 22.0, trim)
    f.box(mesh, 18.2, 28.9, -29.4, -18.2, 20.8, 22.0, trim)

    # Main hipped slate roof (z=22.0..27.6).
    f.hip_roof(mesh, -30.3, 30.4, 13.4, 27.9, 22.0, 27.4, slate, ridge_inset=5.0)
    f.hip_roof(mesh, -26.4, 26.3, -19.0, 14.0, 22.0, 27.6, slate, ridge_inset=7.0)
    # South corner pavilion towers (ref4_bundesterrasse.jpg) with copper domed caps.
    for sx, tx0, tx1 in ((-1, -28.9, -18.5), (1, 18.5, 28.4)):
        f.box(mesh, tx0, tx1, -28.9, -18.5, 22.0, 26.6, trim)
        f.box(mesh, tx0 + 0.8, tx1 - 0.8, -28.1, -19.3, 26.6, 29.8, copper, inset=1.8)
        txc = 0.5 * (tx0 + tx1)
        f.box(mesh, txc - 0.6, txc + 0.6, -24.3, -23.1, 29.8, 31.8, brass, inset=0.35)

    # Flanking North Wing windows (4 bays each side).
    side_xs = [-27.6, -24.0, -20.4, -16.8, 16.8, 20.4, 24.0, 27.6]
    if lod <= 1:
        _add_window_row(mesh, f, side_xs, 28.0, 1.0, 1.5, 1.8, 4.8, dark)
        _add_window_row(mesh, f, side_xs, 28.0, 1.0, 1.8, 8.6, 13.0, dark)
        _add_window_row(mesh, f, side_xs, 28.0, 1.0, 1.6, 14.8, 18.6, dark)
        # Stringcourses
        f.box(mesh, -30.7, -14.0, 27.8, 28.4, 6.4, 7.1, trim)
        f.box(mesh, 14.0, 30.8, 27.8, 28.4, 6.4, 7.1, trim)
        f.box(mesh, -30.7, -14.0, 27.8, 28.3, 13.8, 14.3, trim)
        f.box(mesh, 14.0, 30.8, 27.8, 28.3, 13.8, 14.3, trim)

    # North Central Portico (X=[-14.1..+14.3], Y=[+28.0..+34.1]).
    # Ground rusticated 3-arch loggia + balcony terrace.
    f.box(mesh, -14.1, 14.3, 28.0, 33.9, BASE_NORTH, 7.0, rustic)
    f.box(mesh, -14.5, 14.7, 28.0, 34.3, 7.0, 8.0, trim)
    for ax in (-5.0, 0.0, 5.0):
        f.box(mesh, ax - 1.6, ax + 1.6, 33.5, 34.1, 0.2, 5.4, dark)
    # Recessed back wall behind portico columns + 3 grand arched hall windows.
    f.box(mesh, -14.0, 14.2, 28.0, 29.1, 8.0, 19.6, stone)
    for ax in (-5.05, 0.0, 5.05):
        f.box(mesh, ax - 1.3, ax + 1.3, 28.8, 29.35, 9.5, 16.4, dark)
    # Outer anta piers + 4 Corinthian columns along Y=33.0.
    f.box(mesh, -14.1, -11.4, 31.6, 34.0, 8.0, 19.4, trim)
    f.box(mesh, 11.4, 14.2, 31.6, 34.0, 8.0, 19.4, trim)
    col_segs = 10 if lod == 0 else 6
    for cx in (-7.6, -2.5, 2.5, 7.6):
        _add_cylinder(mesh, cx, 33.0, 8.0, 18.6, 0.82, 0.72, col_segs, trim)
        f.box(mesh, cx - 1.0, cx + 1.0, 32.0, 34.0, 18.6, 19.4, trim)
    # Entablature + broad classical triangular pediment + tympanum cresting.
    f.box(mesh, -14.6, 14.8, 28.0, 34.4, 19.4, 21.4, trim)
    f.gable(mesh, 0.1, 14.7, 28.0, 34.4, 21.4, 26.2, trim)
    # Plain sculptural pediment blocks (no flags).
    f.box(mesh, -1.6, 1.8, 30.8, 33.2, 26.2, 28.8, trim)
    f.box(mesh, -14.3, -12.6, 31.6, 33.2, 21.4, 23.0, trim)
    f.box(mesh, 12.6, 14.4, 31.6, 33.2, 21.4, 23.0, trim)

    # South Semicircular Nationalrat Apse (Halbrund) centered at (0.0, -18.0), R=18.8 m -> Y=-36.8.
    apse_segs = 16 if lod == 0 else (10 if lod == 1 else 8)
    apse_cx, apse_cy, apse_r = -0.3, -18.0, 18.8
    for z0, z1, r_scale, mat in (
        (BASE_SOUTH, 6.8, 1.0, rustic),
        (6.8, 20.8, 0.985, stone),
        (20.8, 22.0, 1.015, trim),
    ):
        lower = [(apse_cx - apse_r * r_scale, apse_cy, z0)]
        upper = [(apse_cx - apse_r * r_scale, apse_cy, z1)]
        for i in range(1, apse_segs):
            a = math.pi + math.pi * i / apse_segs
            x = apse_cx + apse_r * r_scale * math.cos(a)
            y = apse_cy + apse_r * r_scale * math.sin(a)
            lower.append((x, y, z0))
            upper.append((x, y, z1))
        lower.append((apse_cx + apse_r * r_scale, apse_cy, z0))
        upper.append((apse_cx + apse_r * r_scale, apse_cy, z1))
        mesh.prism(lower, upper, mat)
    # Apse conical copper/slate roof (z=22.0..27.6)
    r_base, r_top = apse_r * 0.99, 2.0
    lower = [(apse_cx - r_base, apse_cy, 22.0)]
    upper = [(apse_cx - r_top, apse_cy + 1.0, 27.6)]
    for i in range(1, apse_segs):
        a = math.pi + math.pi * i / apse_segs
        lower.append((apse_cx + r_base * math.cos(a), apse_cy + r_base * math.sin(a), 22.0))
        upper.append((apse_cx + r_top * math.cos(a), apse_cy + 1.0 + r_top * math.sin(a), 27.6))
    lower.append((apse_cx + r_base, apse_cy, 22.0))
    upper.append((apse_cx + r_top, apse_cy + 1.0, 27.6))
    mesh.prism(lower, upper, slate)
    if lod <= 1:
        for i in range(1, 8):
            a = math.pi + math.pi * i / 8.0
            ca, sa = math.cos(a), math.sin(a)
            wx = apse_cx + (apse_r - 0.15) * ca
            wy = apse_cy + (apse_r - 0.15) * sa
            wf = Frame(math.degrees(a) + 90.0, wx, wy)
            wf.box(mesh, -0.75, 0.75, -0.25, 0.22, 8.8, 13.8, dark)
            wf.box(mesh, -0.68, 0.68, -0.25, 0.22, 15.2, 18.8, dark)

    # Two flanking corner shoulder towers with small verdigris copper domes (behind N wings).
    for sx in (-21.8, 21.8):
        f.box(mesh, sx - 5.2, sx + 5.2, -3.5, 6.5, 22.0, 26.2, trim)
        f.box(mesh, sx - 4.4, sx + 4.4, -2.7, 5.7, 26.2, 28.0, copper, inset=1.2)
        f.box(mesh, sx - 3.2, sx + 3.2, -1.5, 4.5, 28.0, 30.8, copper, inset=1.8)
        f.box(mesh, sx - 0.7, sx + 0.7, 0.8, 2.2, 30.8, 32.8, brass, inset=0.35)

    # Central Crossing Drum & Iconic 64 m Ribbed Green Copper Dome (centered at (0.0, 3.5)).
    dcx, dcy = 0.0, 3.5
    # Square chamfered base plinth (z=22.0..30.0)
    f.box(mesh, dcx - 12.6, dcx + 12.6, dcy - 12.6, dcy + 12.6, 22.0, 28.5, stone)
    f.box(mesh, dcx - 13.1, dcx + 13.1, dcy - 13.1, dcy + 13.1, 28.5, 29.8, trim)
    # Clerestory drum (chamfered square / octagon-ish 21 x 21 m, z=29.8..41.0).
    c_off = 10.6
    cham = 2.6
    def chamfer_ring(r: float, ch: float, z: float) -> list[tuple[float, float, float]]:
        return [
            (dcx - r + ch, dcy - r, z),
            (dcx + r - ch, dcy - r, z),
            (dcx + r, dcy - r + ch, z),
            (dcx + r, dcy + r - ch, z),
            (dcx + r - ch, dcy + r, z),
            (dcx - r + ch, dcy + r, z),
            (dcx - r, dcy + r - ch, z),
            (dcx - r, dcy - r + ch, z),
        ]
    mesh.prism(chamfer_ring(c_off, cham, 29.8), chamfer_ring(c_off, cham, 40.2), stone)
    mesh.prism(chamfer_ring(c_off + 0.6, cham, 40.2), chamfer_ring(c_off + 0.6, cham, 41.6), trim)
    mesh.prism(chamfer_ring(c_off - 0.4, cham * 0.9, 41.6), chamfer_ring(c_off - 0.6, cham * 0.9, 43.2), trim)
    # Drum clerestory arched windows (5 per face).
    if lod <= 1:
        for wx in (-5.6, -2.8, 0.0, 2.8, 5.6):
            f.box(mesh, dcx + wx - 0.75, dcx + wx + 0.75, dcy + c_off - 0.3, dcy + c_off + 0.25, 32.0, 38.0, dark)
            f.box(mesh, dcx + wx - 0.75, dcx + wx + 0.75, dcy - c_off - 0.25, dcy - c_off + 0.3, 32.0, 38.0, dark)
        for wy in (-5.6, -2.8, 0.0, 2.8, 5.6):
            f.box(mesh, dcx + c_off - 0.3, dcx + c_off + 0.25, dcy + wy - 0.75, dcy + wy + 0.75, 32.0, 38.0, dark)
            f.box(mesh, dcx - c_off - 0.25, dcx - c_off + 0.3, dcy + wy - 0.75, dcy + wy + 0.75, 32.0, 38.0, dark)

    # Ribbed cloister-vault copper dome (z=43.2..57.6, 6 vertical curve steps).
    tiers = [
        (43.2, 10.3, 2.5),
        (45.8, 10.1, 2.6),
        (49.0, 9.4, 2.5),
        (52.2, 8.0, 2.2),
        (55.0, 5.8, 1.6),
        (57.2, 3.3, 0.9),
    ]
    if lod == 2:
        tiers = [tiers[0], tiers[2], tiers[4], tiers[5]]
    for (z_a, r_a, ch_a), (z_b, r_b, ch_b) in zip(tiers, tiers[1:]):
        mesh.prism(chamfer_ring(r_a, ch_a, z_a), chamfer_ring(r_b, ch_b, z_b), copper)

    # Gilded/bronze standing ribs on the 8 chamfer edges + 4 main axial dormers.
    if lod <= 1:
        for corner_idx in range(8):
            pts_rib = []
            for z_t, r_t, ch_t in tiers:
                px, py, _ = chamfer_ring(r_t + 0.14, ch_t, z_t)[corner_idx]
                pts_rib.append((px, py, z_t))
            for a, b in zip(pts_rib, pts_rib[1:]):
                mesh.beam(a, b, 0.34, brass, depth=0.34, sides=4)
        # 4 oval dormers on N/S/E/W dome faces
        for dx, dy in ((0.0, 9.5), (0.0, -9.5), (9.5, 0.0), (-9.5, 0.0)):
            f.box(mesh, dcx + dx - 1.1, dcx + dx + 1.1, dcy + dy - 1.1, dcy + dy + 1.1, 46.5, 50.0, trim)
            f.box(mesh, dcx + dx - 0.7, dcx + dx + 0.7, dcy + dy - 1.25, dcy + dy + 1.25, 47.0, 49.4, dark)

    # Octagonal cupola lantern + ogee copper cap + golden finial to exact 64.0 m height.
    l_segs = 8
    _add_cylinder(mesh, dcx, dcy, 57.0, 58.0, 3.2, 3.0, l_segs, trim)
    _add_cylinder(mesh, dcx, dcy, 58.0, 60.6, 2.5, 2.5, l_segs, dark)
    for i in range(8):
        a = 2.0 * math.pi * i / 8.0
        px = dcx + 2.55 * math.cos(a)
        py = dcy + 2.55 * math.sin(a)
        f.box(mesh, px - 0.32, px + 0.32, py - 0.32, py + 0.32, 58.0, 60.6, trim)
    _add_cylinder(mesh, dcx, dcy, 60.6, 61.3, 2.9, 2.8, l_segs, trim)
    _add_cylinder(mesh, dcx, dcy, 61.3, 62.6, 2.5, 1.0, l_segs, copper)
    _add_cylinder(mesh, dcx, dcy, 62.6, 64.0, 0.45, 0.08, 6, brass)


def _build_connecting_gallery(mesh: lm.Mesh, mats: dict, side: int, lod: int) -> None:
    """Two-story arcaded link gallery connecting central block to West (-1) or East (+1) wing."""
    stone = mats["stone"]
    rustic = mats["rustic"]
    trim = mats["trim"]
    slate = mats["slate"]
    dark = mats["dark"]

    if side < 0:
        # West gallery connects (-30.4, 20.6) -> (-41.5, 20.1) at ~+3 deg
        f = Frame(4.5, -36.0, 20.6)
    else:
        # East gallery connects (+30.5, 20.2) -> (+43.5, 19.6) at ~-3 deg
        f = Frame(-3.5, 37.0, 20.0)

    f.box(mesh, -8.5, 8.5, -3.1, 3.1, BASE_NORTH, 6.2, rustic)
    f.box(mesh, -8.5, 8.5, -3.0, 3.0, 6.2, 12.6, stone)
    f.box(mesh, -8.7, 8.7, -3.3, 3.3, 12.6, 13.4, trim)
    f.hip_roof(mesh, -8.5, 8.5, -3.1, 3.1, 13.4, 15.6, slate, ridge_inset=2.2)
    if lod <= 1:
        arc_xs = [-4.2, -1.4, 1.4, 4.2]
        _add_window_row(mesh, f, arc_xs, 3.0, 1.0, 1.6, 0.8, 5.2, dark)
        _add_window_row(mesh, f, arc_xs, 3.0, 1.0, 1.3, 7.6, 11.2, dark)


def _build_flanking_wing(mesh: lm.Mesh, mats: dict, side: int, lod: int) -> None:
    """Bundeshaus West (side=-1, way/27132721) or East (side=+1, way/219338374)."""
    stone = mats["stone"]
    rustic = mats["rustic"]
    trim = mats["trim"]
    copper = mats["copper"]
    slate = mats["slate"]
    dark = mats["dark"]

    if side < 0:
        # West wing aligned at +6.551 deg in Parlamentsgebaeude frame.
        f = Frame(6.551, 0.0, 0.0)
        u_outer, u_inner = -154.8, -40.7
        u_cp0, u_cp1 = -113.3, -82.1
        u_arm_o0, u_arm_o1 = -154.6, -137.3
        u_arm_i0, u_arm_i1 = -58.4, -40.8
        v_s, v_n_spine = -9.2, 7.2
        v_arm_n = 39.8
        v_cp_s, v_cp_n = -12.4, 11.0
        extra_west_bay = True
    else:
        # East wing aligned at -7.259 deg in Parlamentsgebaeude frame.
        f = Frame(-7.259, 0.0, 0.0)
        u_outer, u_inner = 149.1, 40.6
        u_cp0, u_cp1 = 79.4, 110.3
        u_arm_o0, u_arm_o1 = 133.8, 149.1
        u_arm_i0, u_arm_i1 = 40.6, 55.9
        v_s, v_n_spine = -9.0, 8.0
        v_arm_n = 28.2
        v_cp_s, v_cp_n = -12.2, 12.5
        extra_west_bay = False

    u_lo, u_hi = min(u_outer, u_inner), max(u_outer, u_inner)
    eave_h = 18.0
    ridge_h = 23.2

    # 1. South terrace spine (deep Bundesterrasse retaining base down to -22.5 m).
    f.box(mesh, u_lo, u_hi, v_s, v_n_spine, BASE_SOUTH, 6.2, rustic)
    f.box(mesh, u_lo, u_hi, v_s, v_n_spine, 6.2, eave_h, stone)
    f.box(mesh, u_lo - 0.35, u_hi + 0.35, v_s - 0.35, v_n_spine + 0.35, eave_h, eave_h + 0.9, trim)
    f.hip_roof(mesh, u_lo, u_hi, v_s, v_n_spine, eave_h + 0.9, ridge_h, slate, ridge_inset=5.8)

    # 2. Central projecting risalit pavilion (taller cornice + pitched gable/hip + small copper cupola).
    f.box(mesh, u_cp0, u_cp1, v_cp_s, v_cp_n, BASE_SOUTH, 6.2, rustic)
    f.box(mesh, u_cp0, u_cp1, v_cp_s, v_cp_n, 6.2, eave_h + 2.2, stone)
    f.box(mesh, u_cp0 - 0.4, u_cp1 + 0.4, v_cp_s - 0.4, v_cp_n + 0.4, eave_h + 2.2, eave_h + 3.2, trim)
    f.hip_roof(mesh, u_cp0, u_cp1, v_cp_s, v_cp_n, eave_h + 3.2, ridge_h + 2.6, slate, ridge_inset=6.0)
    # Central courtyard pediment & small rooftop belvedere dome
    uc = 0.5 * (u_cp0 + u_cp1)
    f.gable(mesh, uc, 8.5, v_cp_n - 3.0, v_cp_n + 0.4, eave_h + 3.2, eave_h + 6.6, trim)
    f.box(mesh, uc - 3.2, uc + 3.2, -3.0, 3.4, ridge_h + 1.0, ridge_h + 4.4, trim)
    f.box(mesh, uc - 2.6, uc + 2.6, -2.4, 2.8, ridge_h + 4.4, ridge_h + 6.8, copper, inset=1.2)

    # 3. Inner and Outer North U-courtyard arms (base -7.5 m on plaza side, overlaps south spine cleanly).
    for au0, au1 in ((u_arm_i0, u_arm_i1), (u_arm_o0, u_arm_o1)):
        f.box(mesh, au0, au1, v_n_spine - 2.0, v_arm_n, BASE_NORTH, 6.2, rustic)
        f.box(mesh, au0, au1, v_n_spine - 2.0, v_arm_n, 6.2, eave_h, stone)
        f.box(mesh, au0 - 0.35, au1 + 0.35, v_n_spine - 2.0, v_arm_n + 0.35, eave_h, eave_h + 0.9, trim)
        f.hip_roof(mesh, au0, au1, v_n_spine - 2.0, v_arm_n, eave_h + 0.9, ridge_h, slate, ridge_inset=5.2)

    # Corner south-end pavilions slightly stepped up (eave + 1.2 m).
    for pu0, pu1 in ((u_arm_i0, u_arm_i1), (u_arm_o0, u_arm_o1)):
        f.box(mesh, pu0, pu1, v_s, v_n_spine, eave_h + 0.8, eave_h + 2.0, trim)
        f.hip_roof(mesh, pu0, pu1, v_s, v_n_spine, eave_h + 2.0, ridge_h + 1.4, slate, ridge_inset=5.2)

    if extra_west_bay:
        # West wing projecting outer bay (X_w=-158.5..-154.5, Y_w=12..29)
        f.box(mesh, -158.4, -154.4, 12.0, 29.0, BASE_NORTH, 6.2, rustic)
        f.box(mesh, -158.4, -154.4, 12.0, 29.0, 6.2, eave_h, stone)
        f.hip_roof(mesh, -158.4, -154.4, 12.0, 29.0, eave_h, ridge_h - 1.5, slate, ridge_inset=2.0)

    if lod <= 1:
        # South Bundesterrasse window bays
        n_bays = 16 if lod == 0 else 9
        step = (u_hi - u_lo - 10.0) / max(1, n_bays - 1)
        south_us = [u_lo + 5.0 + i * step for i in range(n_bays)]
        _add_window_row(mesh, f, south_us, v_s, -1.0, 1.6, 1.5, 4.6, dark)
        _add_window_row(mesh, f, south_us, v_s, -1.0, 1.7, 7.6, 11.4, dark)
        _add_window_row(mesh, f, south_us, v_s, -1.0, 1.5, 13.2, 16.4, dark)
        # North courtyard window bays
        court_us = [u for u in south_us if (min(u_arm_i1, u_arm_o1) + 4.0 < u < max(u_arm_i0, u_arm_o0) - 4.0)]
        _add_window_row(mesh, f, court_us, v_n_spine, 1.0, 1.5, 7.6, 11.4, dark)
        _add_window_row(mesh, f, court_us, v_n_spine, 1.0, 1.4, 13.2, 16.4, dark)
        # Side arm outer/inner windows
        arm_vs = [v_n_spine + 5.0, v_n_spine + 11.5, v_n_spine + 18.0]
        if side < 0:
            arm_vs.append(v_n_spine + 24.5)
        for au_face, nrm in ((u_arm_o0, -1.0), (u_arm_o1, 1.0), (u_arm_i0, -1.0), (u_arm_i1, 1.0)):
            _add_window_row_u(mesh, f, au_face, nrm, arm_vs, 1.5, 7.6, 11.4, dark)
            _add_window_row_u(mesh, f, au_face, nrm, arm_vs, 1.4, 13.2, 16.4, dark)


def build(mesh: lm.Mesh, lod: int) -> None:
    mats = {
        "stone": lm.material("BernSandstone", (0.31, 0.30, 0.25), 0.88),
        "rustic": lm.material("BernRusticStone", (0.24, 0.23, 0.20), 0.92),
        "trim": lm.material("BernStoneTrim", (0.36, 0.345, 0.29), 0.84),
        "copper": lm.material("BundeshausCopper", (0.14, 0.33, 0.25), 0.58, metallic=0.15),
        "brass": lm.material("DomeRibsGold", (0.48, 0.38, 0.16), 0.42, metallic=0.65),
        "slate": lm.material("BernSlateRoof", (0.12, 0.125, 0.135), 0.78),
        "dark": lm.material("RecessWindow", (0.045, 0.045, 0.05), 0.95),
    }

    _build_central_parliament(mesh, mats, lod)
    _build_connecting_gallery(mesh, mats, -1, lod)
    _build_connecting_gallery(mesh, mats, 1, lod)
    _build_flanking_wing(mesh, mats, -1, lod)
    _build_flanking_wing(mesh, mats, 1, lod)


if __name__ == "__main__":
    lm.export("bundeshaus", SIZE, build, grade=GRADE)
