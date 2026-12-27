"""Shape the lp41 P-51D mesh to the measured side outline (``art/aircraft/p51d-25/side_profile.toml``, spec 0140).

    flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
        --python tools/blender/build_p51d_shape.py -- <scene before this pass>.blend

The CC BY base mesh has the right fuselage, wing and lower line, but its canopy stands 17 cm too high and 11 cm too far
forward, its fin is 33 cm too tall and its tailplane sits 18 cm too high. This moves the points of the finished model, so
texture coordinates, node names and everything below the wing root stay as they are.

Order of the P-51D pipeline: ``build_p51d.py`` (mesh, atlas, paint buffers), this pass, ``build_gear.py`` (its ``base`` in
``gear.toml`` is the .blend that this pass writes), ``build_lods.py``. The paint is drawn again from the buffers of the first
step, moved with the mesh. ``Shape`` is plain numpy, so the tests run it without Blender.

Frame: Blender, +Y nose, +Z up, metres. 100% original pass on a CC BY 3.0 base mesh (Protected ADR-0015).
"""

from __future__ import annotations

import os
import subprocess
import sys
import tomllib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
ID = "p51d-25"
BUFFERS = Path.home() / ".cache/iron-skies/agy-p51d/skin_bake"  # written by build_p51d.py
WORK = ROOT / "build/p51d-shape"
DONE = "side_profile"  # scene property: the pass has run

GRID = np.arange(-5.3, 5.0, 0.005)
SMOOTH_M = 0.03
SMOOTH_Y = 0.08            # for the moves along the hull: a kink there is a bend in every waterline

# Lines of the base mesh and where they go: [y of the model, y of the aircraft].
TOP_Y = [(5.0, 5.0), (2.9, 2.9), (1.56, 1.385), (1.045, 0.917), (0.55, 0.47), (-0.75, -0.975), (-2.0, -2.0), (-5.3, -5.3)]
SILL_Y = [(5.0, 5.0), (2.9, 2.9), (1.56, 1.385), (1.45, 1.265), (1.25, 1.095), (1.018, 0.920), (0.55, 0.47), (-0.75, -0.975),
          (-2.0, -2.0), (-5.3, -5.3)]
# Lower edge of the canopy frames of the base mesh and how far it goes down: [y, z, dz]. Outside the canopy it is the top line.
SILL = [(1.56, 0.585, -0.095), (1.45, 0.462, -0.10), (1.35, 0.375, -0.160), (1.25, 0.364, -0.205), (1.10, 0.340, -0.175),
        (1.02, 0.311, -0.118), (0.50, 0.358, -0.113), (-0.10, 0.415, -0.118), (-0.50, 0.467, -0.100), (-0.75, 0.527, -0.077)]
FIXED_Z = [(2.9, 0.05), (1.8, -0.15), (1.4, -0.35), (0.8, -0.30), (-0.8, -0.20), (-1.5, 0.0), (-5.3, 0.0)]  # nothing below moves

FIN_Y = -3.30              # behind this the outline is the fin
FIN_BASE, FIN_BASE_NEW = 0.391, 0.430
FIN_TOP = [(-4.8, 1.706, 1.475), (-4.7, 1.747, 1.485), (-4.5, 1.794, 1.500), (-4.3, 1.845, 1.510)]  # [y, base mesh, aircraft]
FIN_ROOT = 0.15            # the fin gets shorter from its foot on, but gradually over this height: no crease in the fillet
HINGE_Y = -4.48            # the rudder hinge stays straight
FIN_EDGE = [(0.43, 0.0), (0.49, -0.045), (0.55, -0.055), (0.80, -0.050), (1.10, -0.025), (1.30, 0.0), (2.0, 0.0)]  # [new z, dy at the leading edge]
FIN_LE = [(0.42, -3.46), (0.50, -3.572), (0.60, -3.639), (0.80, -3.732), (1.00, -3.815), (1.30, -3.938), (1.60, -4.068), (1.82, -4.224)]

TAIL_Y, TAIL_Z = -4.262, 0.240      # elevator hinge of the base mesh
TAIL_DOWN = 0.180
TAIL_PITCH = np.radians(2.0)        # thrust line to reference line 1.5 deg, stabiliser 0.5 deg (metal elevators, D)

BESIDE = (0.55, 0.35)               # |x| from here on, over this width: the wing does not follow the cockpit
FALLBACK = np.array([0.0, 0.61, -0.13])  # the plain panel of --legacy-cockpit, to its place ahead of the eye

# The posts of the windscreen, foot and top (starboard, base mesh). They are layers of unequal division: only a straight
# move keeps one from cutting through the other.
POST = np.array([[0.175, 1.44, 0.578], [0.200, 1.075, 0.782]])
# The top of the body keeps its section: no change of width in the upper CROWN, all of it SHOULDER below that. Near the crown
# the wall is almost level, so 1 mm of height is 1 cm of width there and the measured width is noise.
CROWN, SHOULDER = 0.03, 0.12
WIDEN_SMOOTH = 0.03
# [y, height] the skin beside the windscreen reaches above the sill line of the table: up to here it is body, not canopy
LIP = [(0.95, 0.0), (1.05, 0.12), (1.10, 0.10), (1.20, 0.07), (1.30, 0.055), (1.38, 0.045), (1.46, 0.0)]
BULGE = [(1.00, 0.15), (1.20, 0.30)]  # [y, height] above that over which the canopy goes back to its own width
PROUD = 0.55               # the hood frame of the base mesh stands 3 cm off the body: it goes out by this share only

# Upper edge of the metal skirt of the hood (D; 44-72843 shows it in the colour of the frame); that of the base mesh is 2 to 6 cm higher: [y of the aircraft, z].
SKIRT = [(0.86, 0.332), (0.70, 0.333), (0.53, 0.341), (0.37, 0.349), (0.21, 0.361), (0.04, 0.373), (-0.12, 0.385), (-0.28, 0.405),
         (-0.45, 0.426), (-0.61, 0.446), (-0.69, 0.460), (-0.78, 0.478), (-0.86, 0.497)]
HOOD_SIDE = (-0.70, 0.76)  # between its tail piece and its bow
BOW_LEAN = 0.066           # dy/dz of the bow at the sill: what slides up on it stays on it
GLASS_TUCK = 0.008         # in the base mesh there is a slit of 3 mm between the glass and the skirt
SKIRT_END = (-0.86, 0.08)  # the tail piece of the hood is all metal


def curve(knots, smooth: float = SMOOTH_M) -> np.ndarray:
    """Knots on the grid, corners rounded over a few centimetres."""
    k = np.array(sorted((a, b) for a, b in knots))
    line = np.interp(GRID, k[:, 0], k[:, 1])
    n = int(3 * smooth / 0.005)
    kernel = np.exp(-0.5 * (np.arange(-n, n + 1) * 0.005 / smooth) ** 2)
    return np.convolve(np.pad(line, n, mode="reflect", reflect_type="odd"), kernel / kernel.sum(), "valid")


def soft(line: np.ndarray, n: int) -> np.ndarray:
    return np.convolve(np.pad(line, n // 2, mode="edge"), np.ones(n) / n, "valid")


def at(line: np.ndarray, y: np.ndarray) -> np.ndarray:
    return np.interp(y, GRID, line)


def ease(t: np.ndarray) -> np.ndarray:
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


class Field:
    """A smooth function of y and z on a grid of 2 cm, cubic between the stations: normals come from the slope of it."""

    STEP = 0.02

    def __init__(self, y: np.ndarray, z: np.ndarray, grid: np.ndarray, smooth: float) -> None:
        self.y, self.z = y, z
        n = int(3 * smooth / self.STEP)
        kernel = np.exp(-0.5 * (np.arange(-n, n + 1) * self.STEP / smooth) ** 2)
        for axis in (0, 1):
            pad = [(n, n) if a == axis else (0, 0) for a in (0, 1)]
            grid = np.apply_along_axis(np.convolve, axis, np.pad(grid, pad, mode="reflect", reflect_type="odd"), kernel / kernel.sum(), "valid")
        self.grid = grid

    def __call__(self, y: np.ndarray, z: np.ndarray) -> np.ndarray:
        out, weights = 0.0, []
        for value, line in ((y, self.y), (z, self.z)):
            f = np.clip((np.asarray(value, float) - line[0]) / self.STEP, 1.0, len(line) - 2.001)
            i = f.astype(int)
            t = f - i
            weights.append((i, (-0.5 * t + t * t - 0.5 * t ** 3, 1 - 2.5 * t * t + 1.5 * t ** 3,
                                0.5 * t + 2 * t * t - 1.5 * t ** 3, -0.5 * t * t + 0.5 * t ** 3)))
        (i, wy), (k, wz) = weights
        for a in range(4):
            for b in range(4):
                out = out + wy[a] * wz[b] * self.grid[i + a - 1, k + b - 1]
        return out


class Width(Field):
    """Half width of a skin, measured by rays across it.

    ``valid(y, z)`` says where the rays count; the other heights continue the last slope of their station.
    """

    def __init__(self, tri: np.ndarray, valid, y=(-4.0, 3.0), z=(-0.45, 1.0), smooth: float = 0.03) -> None:
        self.y, self.z = np.arange(*y, self.STEP), np.arange(*z, self.STEP)
        grid = np.full((len(self.y), len(self.z)), np.nan)
        for a, b, c in tri:
            (y0, z0), (y1, z1) = np.minimum(np.minimum(a, b), c)[1:], np.maximum(np.maximum(a, b), c)[1:]
            i, k = np.arange(*np.searchsorted(self.y, (y0, y1))), np.arange(*np.searchsorted(self.z, (z0, z1)))
            area = (b[1] - a[1]) * (c[2] - a[2]) - (c[1] - a[1]) * (b[2] - a[2])
            if not len(i) or not len(k) or abs(area) < 1e-10:
                continue
            u, v = self.y[i][:, None] - a[1], self.z[k][None] - a[2]
            s = (u * (c[2] - a[2]) - (c[1] - a[1]) * v) / area
            t = ((b[1] - a[1]) * v - u * (b[2] - a[2])) / area
            x = np.where((s >= -1e-6) & (t >= -1e-6) & (s + t <= 1 + 1e-6), np.abs(a[0] + s * (b[0] - a[0]) + t * (c[0] - a[0])), np.nan)
            grid[i[0]:i[-1] + 1, k[0]:k[-1] + 1] = np.fmax(grid[i[0]:i[-1] + 1, k[0]:k[-1] + 1], x)
        grid[~valid(*np.meshgrid(self.y, self.z, indexing="ij"))] = np.nan
        full = [i for i in range(len(self.y)) if (~np.isnan(grid[i])).sum() > 6]
        for i in full:
            k = np.flatnonzero(~np.isnan(grid[i]))
            line = np.interp(self.z, self.z[k], grid[i][k])
            for edge, inner, out in ((k[0], k[4], self.z < self.z[k[0]]), (k[-1], k[-5], self.z > self.z[k[-1]])):
                slope = (line[edge] - line[inner]) / (self.z[edge] - self.z[inner])
                line[out] = line[edge] + slope * (self.z[out] - self.z[edge])
            grid[i] = np.maximum(line, 0.02)
        near = np.array(full)[np.abs(np.arange(len(self.y))[:, None] - np.array(full)[None]).argmin(1)]
        super().__init__(self.y, self.z, grid[near], smooth)


class Shape:
    """Point maps for the parts of the model. ``top`` = outline of the base mesh, ``[[y, z], ...]``; ``hull`` = triangles of its
    fuselage. With them the body keeps its width at every height; without them points only move along and up or down."""

    def __init__(self, spec: dict, top: np.ndarray, hull: np.ndarray | None = None) -> None:
        target = np.array(sorted((y, z) for y, z in spec["top"] if y > FIN_Y - 0.01))
        self.top = np.interp(GRID, *np.array(sorted(map(tuple, top))).T)
        self.top_y, self.sill_y = curve(TOP_Y, SMOOTH_Y), curve(SILL_Y, SMOOTH_Y)
        wanted = np.interp(self.top_y, target[:, 0], target[:, 1])
        drop = wanted - self.top
        front, rear = target[-1, 0], FIN_Y
        drop = np.where(GRID > front, 0.0, np.where(GRID < rear, FIN_BASE_NEW - FIN_BASE, drop))
        hood = ease((GRID + 0.85) / 0.25) * ease((0.92 - GRID) / 0.15)  # one long curve, no trace of the measured points
        spine = ease((-0.95 - GRID) / 0.15) * ease((GRID + 3.15) / 0.25)
        self.top_dz = soft(drop, 9) * (1.0 - hood - spine) + soft(drop, 51) * hood + soft(soft(drop, 61), 31) * spine
        s = np.array(SILL)[::-1]
        inside = (GRID <= s[-1, 0]) & (GRID >= s[0, 0])
        self.sill = np.where(inside, np.minimum(np.interp(GRID, s[:, 0], s[:, 1]), self.top - 1e-3), self.top)
        self.sill_dz = np.where(inside, np.interp(GRID, s[:, 0], s[:, 2]), self.top_dz)
        fin = GRID < FIN_Y  # there the body ends at the foot of the fin
        self.sill = np.where(fin, np.minimum(FIN_BASE, self.top), self.sill)
        self.sill_dz = soft(self.sill_dz, 41)
        # Where the sill runs out into the top line both must move alike, or there is a step across the cowl.
        apart = np.where(fin, 1.0, ease((self.top - self.sill) / 0.10))
        self.sill_dz = self.top_dz + (self.sill_dz - self.top_dz) * apart
        self.sill_y = self.top_y + (self.sill_y - self.top_y) * apart
        self.fixed = curve(FIXED_Z)
        self.fin_le, self.fin_edge = curve(FIN_LE), curve(FIN_EDGE)
        self.top_new = np.interp(GRID, target[:, 0], target[:, 1])
        self.lip = curve(LIP)
        self.wider = None if hull is None else self.widening(Width(hull, lambda y, z: z < self.rim(y) - 0.012))
        self.hood = None

    def rim(self, y: np.ndarray) -> np.ndarray:
        """Height up to which the hull is body."""
        return at(self.sill, y) + at(self.lip, y)

    def shift(self, y: np.ndarray, z: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Move along and down the hull: none at ``fixed``, all of it from the sill on, there blending into that of the top line."""
        sill, top, fixed = at(self.sill, y), at(self.top, y), at(self.fixed, y)
        up = ease((z - fixed) / np.maximum(sill - fixed, 1e-3))
        part = np.clip((z - sill) / np.maximum(top - sill, 0.02), 0.0, 1.0) * (sill < top - 2e-3)
        part += (ease(part) - part) * ease((y - 1.30) / 0.10)  # the cowl beside the windscreen has skin on both sides of the sill
        dy_sill, dy_top = at(self.sill_y, y) - y, at(self.top_y, y) - y
        dz_sill, dz_top = at(self.sill_dz, y), at(self.top_dz, y)
        return np.where(y < FIN_Y, 0.0, up * (dy_sill + part * (dy_top - dy_sill))), up * (dz_sill + part * (dz_top - dz_sill))

    def widening(self, width: Width) -> Field:
        """Share by which the body grows at a point: one that goes down a leaning side must go out too, or it cuts a dent."""
        y, z = np.meshgrid(width.y, width.z, indexing="ij")
        dy, dz = self.shift(y, z)
        was = width(y, z)
        more = width(y + dy, z + dz) - was
        more *= ease((np.where(y < FIN_Y, at(self.sill, y), at(self.top, y)) - np.minimum(z, self.rim(y)) - CROWN) / SHOULDER)
        return Field(width.y, width.z, more / np.maximum(was, 0.05), WIDEN_SMOOTH)

    def skin(self, p: np.ndarray, share: float = 1.0) -> np.ndarray:
        """Fuselage, canopy, frames, fin and rudder; the windscreen posts stay straight. ``share`` of the change of width."""
        out = self.bend(p, share)
        y, z, x = p[:, 1], p[:, 2], np.abs(p[:, 0])
        foot, head = POST
        t = np.clip((y - foot[1]) / (head[1] - foot[1]), 0.0, 1.0)
        line = foot + t[:, None] * (head - foot)
        ends = self.bend(POST) - POST
        near = 1.0 - ease((np.maximum(x - line[:, 0], 0.0) - 0.04) / 0.06)
        near *= 1.0 - ease((np.abs(z - line[:, 2]) - 0.09) / 0.08)
        off = (ends[0] + t[:, None] * (ends[1] - ends[0]) - (self.bend(line) - line)) * near[:, None]
        off[:, 0] *= np.clip(p[:, 0] / line[:, 0], -1.0, 1.0)
        return out + off

    def bend(self, p: np.ndarray, part_of_width: float = 1.0) -> np.ndarray:
        out = np.array(p, float)
        y, z = out[:, 1].copy(), out[:, 2].copy()
        beside = 1.0 - ease((np.abs(out[:, 0]) - BESIDE[0]) / BESIDE[1])
        fin = y < FIN_Y
        dy, dz = self.shift(y, z)
        out[:, 1] += beside * dy
        out[:, 2] += beside * dz
        if self.wider is not None:
            rim = self.rim(y)
            back = 1.0 - ease((z - rim) / np.interp(y, *np.array(BULGE).T))
            out[:, 0] *= 1.0 + self.wider(y, np.minimum(z, rim)) * back * beside * part_of_width
        high = fin & (z > FIN_BASE)
        tops = np.array(FIN_TOP).T
        tall = np.interp(y, tops[0], tops[1]) - FIN_BASE
        lost = (np.interp(y, tops[0], tops[2]) - FIN_BASE_NEW - tall) / (tall - FIN_ROOT / 2)
        u = np.maximum(z - FIN_BASE, 0.0)
        new_z = FIN_BASE_NEW + u + lost * np.where(u < FIN_ROOT, u * u / (2 * FIN_ROOT), u - FIN_ROOT / 2)
        out[high, 2] = new_z[high]
        edge = at(self.fin_le, z)
        shift = at(self.fin_edge, new_z) * np.clip((y - HINGE_Y) / (edge - HINGE_Y), 0.0, 1.3)
        out[high, 1] += shift[high]
        return out

    @staticmethod
    def edges(frame: np.ndarray, glass: np.ndarray) -> list:
        """Lower edge of the hood frame and of its glass, as lines on the grid."""
        out = []
        for t in (frame, glass):
            line = outline(t * [1, 1, -1]) * [1, -1]
            line = line[line[:, 0] > HOOD_SIDE[0]]
            if t is glass:  # it runs up the bow, so its line goes straight on from there
                line = line[line[:, 0] < HOOD_SIDE[1]]
                slope, start = np.polyfit(*line[-30:].T, 1)
            else:  # to the foot of the bow
                line = line[(line[:, 0] < HOOD_SIDE[1]) | (line[:, 1] < line[:, 1].min() + 0.04)]
                slope, start = 0.0, line[-1, 1]
            (y0, a) = np.polyfit(*line[:30].T, 1)
            ends = [(-5.3, y0 * -5.3 + a), *line, (5.0, slope * 5.0 + start)]
            out.append(soft(np.interp(GRID, *np.array(ends).T), 21 if t is glass else 5))
        return out

    def set_hood(self, frame: np.ndarray, glass: np.ndarray) -> None:
        """Measure the hood of the base mesh: the strip of metal under the glass, and the bulge of the glass after ``skin``."""
        self.strip_was = self.edges(frame, glass)
        frame, glass = (self.hood_skin(t.reshape(-1, 3)).reshape(-1, 3, 3) for t in (frame, glass))
        self.strip = self.edges(frame, glass)
        self.skirt_z = curve(SKIRT)
        self.hood = Width(np.concatenate([frame, glass]), lambda y, z: z > at(self.strip[1], y) + 0.012 - 0.05 * (y < HOOD_SIDE[0]),
                          y=(-1.0, 0.84), z=(0.15, 0.80))

    def hood_skin(self, p: np.ndarray) -> np.ndarray:
        """``skin`` for frame and glass of the hood: from the lower edge to the glass the frame loses the extra it stands proud."""
        low, edge = (at(v, p[:, 1]) for v in self.strip_was)
        return self.skin(p, PROUD + (1.0 - PROUD) * ease((p[:, 2] - low) / np.maximum(edge - low, 0.01)))

    def skirt(self, p: np.ndarray, tuck: float = 0.0) -> np.ndarray:
        """Hood after ``hood_skin``: the skirt gets the depth of the real one, what is above it moves along the glass. Frame and
        glass both go through this, or their common edge opens. ``tuck`` = how far the glass goes in behind the metal."""
        out = np.array(p, float)
        y, z = p[:, 1], p[:, 2]
        low, edge, high, top = (at(v, y) for v in (*self.strip, self.skirt_z, self.top_new))
        end = np.maximum(np.minimum(high + 0.12, top - 0.005), high + 0.01)
        new = np.where(z < edge, z + (high - edge) * ease((z - low) / np.maximum(edge - low, 0.01)),
                       high + (z - edge) * (end - high) / np.maximum(end - edge, 0.01))
        rise = np.where((z < low) | (z > end), 0.0, new - z) * ease((y - SKIRT_END[0]) / SKIRT_END[1])
        rise *= ease((np.abs(p[:, 0]) - 0.08) / 0.12)  # nothing slides on the level part of the roof
        rise -= tuck * (1.0 - ease((z - edge) / 0.05))
        out[:, 2] += rise
        out[:, 1] += rise * BOW_LEAN * ease((y - HOOD_SIDE[1]) / 0.06)
        out[:, 0] += np.sign(p[:, 0]) * (self.hood(y, z + rise) - self.hood(y, z)) * np.clip(np.abs(p[:, 0]) / 0.05, 0.0, 1.0)
        return out

    @staticmethod
    def tail(p: np.ndarray, extra_width=None) -> np.ndarray:
        """Stabiliser, its fillets and the elevators as one stiff group; ``extra_width(y, z, new z)`` keeps the root on the skin."""
        out = np.array(p, float)
        y, z = out[:, 1] - TAIL_Y, out[:, 2] - TAIL_Z
        c, s = np.cos(TAIL_PITCH), np.sin(TAIL_PITCH)
        out[:, 1] = TAIL_Y + y * c - z * s
        out[:, 2] = TAIL_Z - TAIL_DOWN + y * s + z * c
        if extra_width is not None:
            x = np.abs(p[:, 0])
            root = np.clip(x / 0.05, 0.0, 1.0) * (1.0 - ease((x - 0.20) / 0.30))
            out[:, 0] += np.sign(p[:, 0]) * root * extra_width(p[:, 1], p[:, 2], out[:, 2])
        return out


def half_width(skin: np.ndarray):
    """Half width of the rear fuselage as a function of y and z, from points ``skin`` on its surface."""
    ys, zs = np.arange(-4.6, -2.4, 0.05), np.arange(-0.3, 0.5, 0.04)
    grid = np.zeros((len(ys), len(zs)))
    i = np.round((skin[:, 1] - ys[0]) / 0.05).astype(int)
    k = np.round((skin[:, 2] - zs[0]) / 0.04).astype(int)
    ok = (i >= 0) & (i < len(ys)) & (k >= 0) & (k < len(zs))
    np.maximum.at(grid, (i[ok], k[ok]), np.abs(skin[ok, 0]))

    def width(y, z):
        a, b = np.clip((y - ys[0]) / 0.05, 0, len(ys) - 1.001), np.clip((z - zs[0]) / 0.04, 0, len(zs) - 1.001)
        m, n = a.astype(int), b.astype(int)
        a, b = a - m, b - n
        return ((grid[m, n] * (1 - b) + grid[m, n + 1] * b) * (1 - a) + (grid[m + 1, n] * (1 - b) + grid[m + 1, n + 1] * b) * a)

    return width


def turn_normals(move, p: np.ndarray, n: np.ndarray, h: float = 1e-4) -> np.ndarray:
    """Normals after ``move``: transposed inverse of its local derivative."""
    j = np.stack([(move(p + d) - move(p - d)) / (2 * h) for d in np.eye(3) * h], -1)
    flat = np.abs(np.linalg.det(j)) < 1e-3
    j[flat] = np.eye(3)
    out = np.linalg.solve(np.swapaxes(j, 1, 2), n[:, :, None])[:, :, 0]
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-9)


def repair_normals(p: np.ndarray, face: np.ndarray, normal: np.ndarray, area: np.ndarray, corner: np.ndarray) -> np.ndarray:
    """Corner normals that lean more than 60 degrees from their face take the mean of the faces around that point.

    The base mesh carries the normal of the closing strip on the sides of the fin, which drew bright and dark lenses
    along the rudder hinge. ``p`` = point of each corner, ``face`` = its face, ``normal`` and ``area`` per face.
    """
    out = corner.copy()
    bad = np.flatnonzero((corner * normal[face]).sum(1) < 0.5)
    _, point = np.unique(np.round(p, 4), axis=0, return_inverse=True)
    order = np.argsort(point.ravel(), kind="stable")
    first = np.searchsorted(point.ravel()[order], np.arange(point.max() + 2))
    for k in bad:
        around = np.unique(face[order[first[point.ravel()[k]]:first[point.ravel()[k] + 1]]])
        same = around[normal[around] @ normal[face[k]] > 0.75]
        n = (normal[same] * area[same, None]).sum(0) if len(same) else normal[face[k]]
        out[k] = n / max(np.linalg.norm(n), 1e-9)
    return out


# --- the pass in Blender ---------------------------------------------------------------------------

SKIN = ("FuselageFront", "FuselageCenter", "FuselageRear", "Canopy", "CanopyHoodFrame", "CanopyHoodGlass",
        "WindscreenFrame", "Rudder")


def world(obj) -> np.ndarray:
    co = np.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("co", co)
    m = np.array(obj.matrix_world)
    return co.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]


def corner_normals(me) -> np.ndarray:
    n = np.empty(len(me.loops) * 3, np.float32)
    me.corner_normals.foreach_get("vector", n)
    return n.reshape(-1, 3).astype(float)


def outline(tri: np.ndarray) -> np.ndarray:
    """Upper outline of triangles ``(n, 3, xyz)`` on the grid. The points on an edge stand closer than the grid, however long
    it is: with a fixed number a long edge of the crown had gaps, the line fell to the next edge below and the skin got streaks."""
    a, b = tri[:, :, 1:].reshape(-1, 2), np.roll(tri[:, :, 1:], -1, axis=1).reshape(-1, 2)
    count = np.ceil(np.linalg.norm(b - a, axis=1) / 0.002).astype(int) + 1
    edge = np.repeat(np.arange(len(a)), count)
    part = (np.arange(len(edge)) - np.repeat(np.cumsum(count) - count, count)) / np.maximum(count[edge] - 1, 1)
    p = a[edge] + (b - a)[edge] * part[:, None]
    i = np.round((p[:, 0] - GRID[0]) / 0.005).astype(int)
    top = np.full(len(GRID), -9.0)
    ok = (i >= 0) & (i < len(top))
    np.maximum.at(top, i[ok], p[ok, 1])
    return np.c_[GRID[top > -8], top[top > -8]]


def triangles(obj) -> tuple[np.ndarray, np.ndarray]:
    """Corner index and vertex index of the triangles."""
    me = obj.data
    me.calc_loop_triangles()
    loops, verts = np.empty(len(me.loop_triangles) * 3, int), np.empty(len(me.loop_triangles) * 3, int)
    me.loop_triangles.foreach_get("loops", loops)
    me.loop_triangles.foreach_get("vertices", verts)
    return loops.reshape(-1, 3), verts.reshape(-1, 3)


def painted_uv(obj, loops: np.ndarray, seen: set) -> tuple[np.ndarray, np.ndarray]:
    """Texture coordinates of the triangles, and which of them own their place (reversed twins of close_skin do not)."""
    me = obj.data
    uv = np.empty(len(me.loops) * 2, np.float32)
    me.uv_layers.active.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)[loops]
    airframe = {i for i, m in enumerate(me.materials) if m and m.name == "airframe"}
    own, twin = np.zeros(len(loops), bool), me.attributes.get("twin")  # the mark of p51d_lower_body.refine
    for k, t in enumerate(me.loop_triangles):
        if t.material_index not in airframe or (twin and twin.data[t.polygon_index].value):
            continue
        key = tuple(sorted(map(tuple, np.round(uv[k], 5).tolist())))
        if key not in seen:
            seen.add(key)
            own[k] = True
    return uv, own


def move(obj, fn) -> None:
    """Move every vertex and the origin; authored corner normals turn with the surface."""
    from mathutils import Vector

    me = obj.data
    p = world(obj)
    normals = None
    if me.has_custom_normals:
        vert = np.empty(len(me.loops), int)
        me.loops.foreach_get("vertex_index", vert)
        count = np.array([f.loop_total for f in me.polygons])
        face = np.repeat(np.arange(len(count)), count)
        flat = np.array([f.normal for f in me.polygons]), np.array([f.area for f in me.polygons])
        normals = turn_normals(fn, p[vert], repair_normals(p[vert], face, *flat, corner_normals(me)))
    origin = np.array(obj.matrix_world.translation)
    new = fn(origin[None])[0] if np.abs(origin).max() > 1e-6 else origin
    q = fn(p)
    linear = np.array(obj.matrix_world)[:3, :3]
    m = obj.matrix_world.copy()
    m.translation = Vector(new)
    obj.matrix_world = m
    me.vertices.foreach_set("co", ((q - new) @ np.linalg.inv(linear).T).ravel())
    me.update()
    if normals is not None:
        me.normals_split_custom_set(normals.tolist())


def rejoin_skirt(frame, glass) -> int:
    """Undo ``trim_hood_frame_skirt`` of build_p51d.py: the loose strips in the hood glass are the metal skirt of the base mesh.

    They still have their places in the atlas and the paint buffers, which are older than the trimming.
    """
    import bmesh
    import bpy

    g = bmesh.new()
    g.from_mesh(glass.data)
    g.transform(glass.matrix_world)
    parts, seen = [], set()
    for start in g.faces:
        if start in seen:
            continue
        part, todo = [], [start]
        seen.add(start)
        while todo:
            f = todo.pop()
            part.append(f)
            for other in (o for v in f.verts for o in v.link_faces if o not in seen):
                seen.add(other)
                todo.append(other)
        parts.append(part)
    parts.sort(key=lambda part: sum(f.calc_area() for f in part))
    strips = {f for part in parts[:-1] for f in part}
    for f in g.faces:
        f.tag = f in strips
    bubble = g.copy()
    for bm, keep in ((g, True), (bubble, False)):
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.tag != keep], context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bubble.transform(glass.matrix_world.inverted())
    bubble.to_mesh(glass.data)
    g.transform(frame.matrix_world.inverted())
    metal = bpy.data.meshes.new("skirt")
    g.to_mesh(metal)
    whole = bmesh.new()
    whole.from_mesh(frame.data)
    whole.from_mesh(metal)
    bmesh.ops.remove_doubles(whole, verts=whole.verts, dist=1e-4)
    whole.to_mesh(frame.data)
    for bm in (g, bubble, whole):
        bm.free()
    bpy.data.meshes.remove(metal)
    frame.data.set_sharp_from_angle(angle=np.radians(35.0))
    return len(strips)


def move_scene(spec: dict) -> dict:
    """Shape the open scene. Returns what the paint needs: triangles in the atlas and how far their corners went."""
    import bpy

    import build_p51d
    import p51d_lower_body as low

    objects = bpy.data.objects
    exterior = bpy.data.collections["EXTERIOR"]
    print(f"[shape] {rejoin_skirt(objects['CanopyHoodFrame'], objects['CanopyHoodGlass'])} faces of the skirt go back to the hood frame")
    for name in ("FuselageCenter", "FuselageRear"):
        print(f"[lower] {low.refine(objects[name])} more faces in {name}")
    painted = [o for o in objects if o.type == "MESH" and any(s.material and s.material.name == "airframe" for s in o.material_slots)]
    hull = []
    for name in (*SKIN, "ExteriorStatic"):
        hull.append(world(objects[name])[triangles(objects[name])[1]])
    shape = Shape(spec, outline(np.concatenate(hull)), np.concatenate(hull[:3]))
    rear = hull[SKIN.index("FuselageRear")]
    a, b = np.random.default_rng(1).random((2, len(rear), 40, 1))
    a, b = np.where(a + b > 1, 1 - a, a), np.where(a + b > 1, 1 - b, b)
    width = half_width((rear[:, None, 0] * (1 - a - b) + rear[:, None, 1] * a + rear[:, None, 2] * b).reshape(-1, 3))

    def wider(y, z, new_z):
        return np.clip(width(y, new_z) - width(y, z), 0.0, 0.06)

    def tail(p):
        return shape.tail(p, wider)

    def static(p):
        return np.where(p[:, 1:2] < -2.5, tail(p), shape.skin(p)) + low.lower(p)

    def body(p):
        return shape.skin(p) + low.lower(p)

    # Widths of the skin under the side pane and of the pane, each without the other: they stand 1 cm apart.
    def part_width(names, fn, valid):
        tri = np.concatenate([hull[SKIN.index(n)] for n in names])
        return Width(fn(tri.reshape(-1, 3)).reshape(-1, 3, 3), valid, y=(0.80, 1.45), z=(0.05, 0.62))

    def edge(y):
        return np.interp(y, *low.PANE[:-1].T, right=0.50)

    cowl_width = part_width(("FuselageFront", "FuselageCenter"), body, lambda y, z: z < edge(y) - 0.012)
    pane_width = part_width(("Canopy",), shape.skin, lambda y, z: (z > edge(y) + 0.005) & (y > 0.92) & (y < 1.28))

    before, seen = {}, set()
    for o in painted:
        loops, verts = triangles(o)
        uv, own = painted_uv(o, loops, seen)
        before[o.name] = uv[own], world(o)[verts[own]], corner_normals(o.data)[loops[own]]
        o["twin_free"] = own.tolist()
    moves = {**{n: shape.skin for n in SKIN}, "ExteriorStatic": static, "ExteriorHardware": lambda p: p + low.lower(p),
             "FuselageRear": body, "ElevatorL": tail, "ElevatorR": tail}
    for name in ("FuselageFront", "FuselageCenter"):
        moves[name] = lambda p: low.pane(body(p), cowl_width)
    moves["Canopy"] = lambda p: low.pane(shape.skin(p), pane_width)
    shape.set_hood(*(hull[SKIN.index(n)] for n in ("CanopyHoodFrame", "CanopyHoodGlass")))
    moves["CanopyHoodFrame"] = lambda p: low.skirt_foot(shape.skirt(shape.hood_skin(p)))
    moves["CanopyHoodGlass"] = lambda p: shape.skirt(shape.hood_skin(p), GLASS_TUCK)
    for name, fn in moves.items():
        move(objects[name], fn)
        print(f"[shape] moved {name}")
    for child in objects["CockpitInterior"].children:
        child.location = [c + d for c, d in zip(child.location, FALLBACK)]
    old = objects["CanopyFrameLegacy"]
    bpy.data.objects.remove(old, do_unlink=True)
    pilot = build_p51d.join_meshes("CanopyFrameLegacy", build_p51d.build_exterior_cockpit_legacy(
        {m.name: m for m in bpy.data.materials}, exterior), exterior)
    build_p51d.uv_unwrap_all([pilot])
    bpy.context.view_layer.update()

    uvs, dp, dn = [], [], []
    for o in painted:
        uv, p, n = before[o.name]
        loops, verts = triangles(o)
        own = np.array(o["twin_free"], bool)
        del o["twin_free"]
        uvs.append(uv)
        dp.append(world(o)[verts[own]] - p)
        dn.append(corner_normals(o.data)[loops[own]] - n)
    return {"uv": np.concatenate(uvs), "dp": np.concatenate(dp), "dn": np.concatenate(dn)}


def _twin_free_copies(exterior) -> tuple[list[tuple[str, object]], list]:
    """Twin-free copies of every airframe-painted object in *exterior*, keeping world transforms and corner normals."""
    import bmesh
    from aircraft_common import collection_objects
    from aircraft_paint import textured_objects
    from p51d_lower_body import uv_key

    painted = textured_objects(collection_objects(exterior), "airframe")
    pairs, seen = [], set()
    for o in painted:
        c = o.copy()
        c.data = o.data.copy()
        c.parent = None
        c.matrix_world = o.matrix_world.copy()
        c.hide_render = False
        exterior.objects.link(c)
        cn = corner_normals(c.data)
        bm = bmesh.new()
        bm.from_mesh(c.data)
        lay, marked, drop = bm.loops.layers.uv.active, bm.faces.layers.int.get("twin"), []
        cn_lay = bm.loops.layers.float_vector.new("cn")
        for f in bm.faces:
            for lp in f.loops:
                lp[cn_lay] = cn[lp.index]
        for f in bm.faces:
            key = uv_key(f, lay)
            if f[marked] if marked else (key in seen and c.data.materials[f.material_index].name == "airframe"):
                drop.append(f)
            seen.add(key)
        print(f"[shape] bake copy: {o.name} without {len(drop)} reversed twins")
        bmesh.ops.delete(bm, geom=drop, context="FACES")
        kept_cn = [tuple(lp[cn_lay]) for f in bm.faces for lp in f.loops]
        bm.loops.layers.float_vector.remove(cn_lay)
        bm.to_mesh(c.data)
        bm.free()
        if kept_cn:
            c.data.normals_split_custom_set(kept_cn)
        pairs.append((o.name, c))
    return pairs, painted


def bake_geometry_from_copies(pairs: list[tuple[str, object]], out_dir: Path, size: int = 4096) -> None:
    """Bake 4K UV-space world Position, Normal and PartTag buffers directly from the moved, twin-free scene."""
    import bmesh
    import bpy

    exterior = bpy.data.collections["EXTERIOR"]
    bake_objs = []
    for orig_name, src in pairs:
        airframe_slots = {i for i, m in enumerate(src.data.materials) if m and m.name == "airframe"}
        if not airframe_slots:
            continue
        copy = src.copy()
        copy.data = src.data.copy()
        copy.parent = None
        copy.matrix_world = src.matrix_world.copy()
        copy.hide_render = False
        exterior.objects.link(copy)

        cn = corner_normals(copy.data)
        bm = bmesh.new()
        bm.from_mesh(copy.data)
        cn_lay = bm.loops.layers.float_vector.new("cn")
        for f in bm.faces:
            for lp in f.loops:
                lp[cn_lay] = cn[lp.index]
        drop = [f for f in bm.faces if f.material_index not in airframe_slots]
        if drop:
            bmesh.ops.delete(bm, geom=drop, context="FACES")
        kept_cn = [tuple(lp[cn_lay]) for f in bm.faces for lp in f.loops]
        bm.loops.layers.float_vector.remove(cn_lay)
        bm.to_mesh(copy.data)
        bm.free()
        if kept_cn:
            copy.data.normals_split_custom_set(kept_cn)

        if orig_name.startswith("Fuselage"):
            base_tag = 0
        elif orig_name in ("Rudder", "ElevatorL", "ElevatorR", "FlapL", "FlapR", "AileronL", "AileronR"):
            base_tag = 5
        elif orig_name.startswith("Canopy"):
            base_tag = 4
        elif orig_name.startswith(("Gear", "TailDoors", "RadiatorExitFlap")):
            base_tag = 6
        else:
            base_tag = 1

        col_attr = copy.data.color_attributes.new(name="part_tag", type="FLOAT_COLOR", domain="CORNER")
        mw = copy.matrix_world
        for poly in copy.data.polygons:
            ctr = mw @ poly.center
            t = base_tag
            if base_tag == 1:
                if ctr.y > 4.05:
                    t = 3
                elif ctr.y < -3.0:
                    t = 2
            elif base_tag == 0 and ctr.y < -3.60 and ctr.z > 0.35:
                t = 2
            val = (t / 10.0, 1.0, 0.0, 1.0)
            for li in poly.loop_indices:
                col_attr.data[li].color = val
        bake_objs.append(copy)

    bpy.ops.object.select_all(action="DESELECT")
    for c in bake_objs:
        c.select_set(True)
    bpy.context.view_layer.objects.active = bake_objs[0]
    bpy.ops.object.join()
    proxy = bpy.context.view_layer.objects.active
    proxy.name = "ShapeSkinBakeProxy"
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    scene = bpy.context.scene
    prev_engine = scene.render.engine
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.render.bake.margin = 16
    scene.render.bake.margin_type = "EXTEND"
    scene.render.bake.use_clear = True

    hidden_state = [(o, o.hide_render) for o in bpy.data.objects if o is not proxy]
    for o, _ in hidden_state:
        o.hide_render = True
    proxy.hide_render = False

    def run_emit_bake(mat_name: str, setup_fn, out_npy: Path, channels: int = 3) -> None:
        mat = bpy.data.materials.new(mat_name)
        mat.use_nodes = True
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        nodes.clear()
        out_node = nodes.new("ShaderNodeOutputMaterial")
        emit = nodes.new("ShaderNodeEmission")
        links.new(emit.outputs["Emission"], out_node.inputs["Surface"])
        setup_fn(nodes, links, emit)

        img = bpy.data.images.new(f"Bake_{mat_name}", width=size, height=size, alpha=False, float_buffer=True)
        img.colorspace_settings.name = "Non-Color"
        tex_node = nodes.new("ShaderNodeTexImage")
        tex_node.image = img
        nodes.active = tex_node

        proxy.data.materials.clear()
        proxy.data.materials.append(mat)
        bpy.ops.object.select_all(action="DESELECT")
        proxy.select_set(True)
        bpy.context.view_layer.objects.active = proxy
        bpy.ops.object.bake(type="EMIT")

        buf = np.empty(size * size * 4, dtype=np.float32)
        img.pixels.foreach_get(buf)
        arr = buf.reshape((size, size, 4))[::-1, :, :channels].copy()
        np.save(out_npy, arr)
        bpy.data.images.remove(img)
        bpy.data.materials.remove(mat)
        print(f"[shape] baked {out_npy} ({arr.shape})")

    def setup_pos(nodes, links, emit):
        geom = nodes.new("ShaderNodeNewGeometry")
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        add.inputs[1].default_value = (10.0, 10.0, 10.0)
        links.new(geom.outputs["Position"], add.inputs[0])
        links.new(add.outputs["Vector"], emit.inputs["Color"])

    def setup_nrm(nodes, links, emit):
        geom = nodes.new("ShaderNodeNewGeometry")
        scale = nodes.new("ShaderNodeVectorMath")
        scale.operation = "SCALE"
        scale.inputs["Scale"].default_value = 0.5
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        add.inputs[1].default_value = (0.5, 0.5, 0.5)
        links.new(geom.outputs["Normal"], scale.inputs[0])
        links.new(scale.outputs["Vector"], add.inputs[0])
        links.new(add.outputs["Vector"], emit.inputs["Color"])

    def setup_tag(nodes, links, emit):
        attr = nodes.new("ShaderNodeAttribute")
        attr.attribute_name = "part_tag"
        links.new(attr.outputs["Color"], emit.inputs["Color"])

    run_emit_bake("ShapeBakePos", setup_pos, out_dir / "pos.npy", channels=3)
    run_emit_bake("ShapeBakeNrm", setup_nrm, out_dir / "nrm.npy", channels=3)
    run_emit_bake("ShapeBakeTag", setup_tag, out_dir / "tag.npy", channels=2)

    for o, prev in hidden_state:
        o.hide_render = prev
    bpy.data.objects.remove(proxy, do_unlink=True)
    scene.render.engine = prev_engine


def bake_shadows_and_buffers(work: Path) -> None:
    """Bake 2K AO (without old lp41 gear shadows) and 4K pos/nrm/tag buffers directly from the moved scene."""
    import bpy
    from aircraft_common import collection_objects
    from aircraft_paint import bake_atlas_ao

    exterior = bpy.data.collections["EXTERIOR"]
    old_gear = [o for o in collection_objects(exterior) if o.name.startswith("Gear")]
    pairs, painted = _twin_free_copies(exterior)
    ao_copies = [c for name, c in pairs if not name.startswith("Gear")]
    hidden = [(o, o.hide_render) for o in (*painted, *old_gear, *(c for name, c in pairs if name.startswith("Gear")))]
    for o, _ in hidden:
        o.hide_render = True
    bake_atlas_ao(ao_copies, str(work / "ao_raw.png"), size=2048)
    for o, state in hidden:
        o.hide_render = state
    bake_geometry_from_copies(pairs, work, size=4096)
    for _, c in pairs:
        bpy.data.objects.remove(c, do_unlink=True)
    for o in painted:
        if mark := o.data.attributes.get("twin"):
            o.data.attributes.remove(mark)


def main(base: str) -> None:
    import bpy

    sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools/blender")]
    import p51d_lower_body as low
    from skin_closure import close_skin

    blend = ROOT / f"art/aircraft/{ID}/{ID}.blend"
    textures = ROOT / f"game/assets/aircraft/{ID}/model/textures"
    bpy.ops.wm.open_mainfile(filepath=base)
    if bpy.context.scene.get(DONE):
        raise SystemExit("[shape] ERROR: this scene has the measured outline already")
    if blend.exists():
        blend.unlink()  # may be a hard link into the LFS store
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(blend))  # from here the texture paths of the scene are right
    spec = tomllib.loads((ROOT / f"art/aircraft/{ID}/side_profile.toml").read_text())
    WORK.mkdir(parents=True, exist_ok=True)
    move_scene(spec)
    mats = {m.name: m for m in bpy.data.materials}
    low.add_rail()
    low.add_metal(mats)
    bake_shadows_and_buffers(WORK)
    low.add_painted(mats)
    low.split_elevators(mats)
    subprocess.run(["python3", str(ROOT / "tools/blender/build_p51d_skin.py"), str(WORK), str(textures)], check=True)
    for img in bpy.data.images:
        path = textures / os.path.basename(img.filepath)
        if img.filepath and path.exists():
            if img.packed_file:
                img.unpack(method="REMOVE")
            img.filepath = bpy.path.relpath(str(path))
            img.reload()
            img.pack()
    bpy.context.scene[DONE] = "specs 0140 and 0141"
    close_skin()
    bpy.ops.wm.save_as_mainfile(filepath=str(blend))
    print(f"[shape] wrote {blend}")


# --- the paint buffers, moved with the mesh (system Python) ----------------------------------------

def spread(uv: np.ndarray, values: np.ndarray, size: int, margin: int = 17) -> np.ndarray:
    """Corner values drawn into the atlas (row 0 = top), carried ``margin`` pixels past the edge of each island."""
    out = np.zeros((size, size, values.shape[2]), np.float32)
    done = np.zeros((size, size), bool)
    px = np.stack([uv[..., 0] * size - 0.5, (1.0 - uv[..., 1]) * size - 0.5], -1).astype(float)
    for t, v in zip(px, values):
        x0, y0 = np.maximum(np.floor(t.min(0)).astype(int), 0)
        x1, y1 = np.minimum(np.ceil(t.max(0)).astype(int) + 1, size)
        x, y = np.meshgrid(np.arange(x0, x1), np.arange(y0, y1))
        e1, e2 = t[1] - t[0], t[2] - t[0]
        area = e1[0] * e2[1] - e1[1] * e2[0]
        if abs(area) < 1e-9:
            continue
        b = ((x - t[0, 0]) * e2[1] - (y - t[0, 1]) * e2[0]) / area
        c = ((y - t[0, 1]) * e1[0] - (x - t[0, 0]) * e1[1]) / area
        ok = (b >= -1e-3) & (c >= -1e-3) & (b + c <= 1.001)
        out[y[ok], x[ok]] = v[0] + b[ok, None] * (v[1] - v[0]) + c[ok, None] * (v[2] - v[0])
        done[y[ok], x[ok]] = True
    for _ in range(margin):
        for axis, step in ((0, 1), (0, -1), (1, 1), (1, -1)):
            ready, value = np.roll(done, step, axis), np.roll(out, step, axis)
            new = ready & ~done
            out[new] = value[new]
            done |= new
    return out


def move_buffers(work: Path) -> None:
    moved = np.load(work / "moved.npz")
    keep = (np.abs(moved["dp"]).max((1, 2)) > 1e-5) | (np.abs(moved["dn"]).max((1, 2)) > 1e-3)
    # Still islands take part with zero, so that no margin runs into them.
    dp, dn = np.where(keep[:, None, None], moved["dp"], 0.0), np.where(keep[:, None, None], moved["dn"], 0.0)
    pos, nrm = np.load(BUFFERS / "pos.npy"), np.load(BUFFERS / "nrm.npy")
    delta = spread(moved["uv"], np.concatenate([dp, dn], -1), len(pos))
    turned = np.abs(delta[..., 3:]).max(-1) > 0
    n = nrm * 2.0 - 1.0 + delta[..., 3:]
    n = (n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-6)) * 0.5 + 0.5
    np.save(work / "pos.npy", (pos + delta[..., :3]).astype(pos.dtype))
    np.save(work / "nrm.npy", np.where(turned[..., None], n, nrm).astype(nrm.dtype))
    np.save(work / "tag.npy", np.load(BUFFERS / "tag.npy"))
    print(f"[shape] paint buffers: {keep.sum()} of {len(keep)} triangles moved")


if __name__ == "__main__":
    if "--buffers" in sys.argv:
        move_buffers(Path(sys.argv[sys.argv.index("--buffers") + 1]))
    else:
        main(sys.argv[sys.argv.index("--") + 1])
