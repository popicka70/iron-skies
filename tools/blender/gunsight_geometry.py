"""Pure-math gunsight parts shared by the cockpit builders (no bpy, no mathutils).

Frame: the cockpit builder frame (+x pilot's right, +y forward away from the pilot,
+z up). Every function returns plain tuples so each builder keeps its own mesh and
material helpers, and the shapes are unit tested in tests/python.

* `DCushion` - the K-14A forehead crash pad: a leather cushion with a flat bottom,
  vertical sides and an arched brow, a quarter-round edge roll and a cylindrical
  camber, facing the pilot (-y). `label()` returns a stencil card that follows the
  camber a fixed gap proud of the leather, so it can neither clip nor z-fight.
* `corner_ear()` - a short chamfered clip that hugs one lower corner of a combiner
  glass (glass bare above it), as on the K-14A and G.G.S. Mk IID heads.
* `arched_combiner()` - the tall flared, crowned glass outline of the G.G.S. Mk IID.
* `paint_no_hand_hold()` - the "NO / HAND HOLD" stencil decal (RGBA) for the pad card.
"""

from __future__ import annotations

import math

Vec = tuple[float, float, float]


def _chebyshev(n: int) -> list[float]:
    """n + 1 samples on [0, 1], dense at both ends where the edge roll needs them."""
    return [0.5 - 0.5 * math.cos(math.pi * i / n) for i in range(n + 1)]


def _quarter_round(t: float) -> float:
    """Height of a quarter-round roll: 0 at the outline, 1 once `t` >= 1."""
    if t >= 1.0:
        return 1.0
    if t <= 0.0:
        return 0.0
    return math.sqrt(1.0 - (1.0 - t) * (1.0 - t))


def _sub(a: Vec, b: Vec) -> Vec:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a: Vec, b: Vec) -> Vec:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _scale(a: Vec, s: float) -> Vec:
    return (a[0] * s, a[1] * s, a[2] * s)


def _cross(a: Vec, b: Vec) -> Vec:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(a: Vec) -> Vec:
    length = math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])
    if length < 1e-12:
        raise ValueError("degenerate vector")
    return _scale(a, 1.0 / length)


class DCushion:
    """Crash pad whose back plane is y = `y_back` and whose front bulges toward -y.

    Outline (x, z): flat bottom at `z_bottom` with `corner_radius` corners, vertical
    sides up to `z_shoulder`, superelliptic brow (exponent `arch_power`) peaking at
    `z_apex`. Depth off the back plane = (thickness + camber * (1 - u^2)) times a
    quarter-round roll over `edge_radius` from the outline, u = (x - cx) / half_width.
    """

    def __init__(self, cx: float, y_back: float, z_bottom: float, z_shoulder: float,
                 z_apex: float, half_width: float, thickness: float, camber: float,
                 edge_radius: float, corner_radius: float = 0.0, arch_power: float = 2.4):
        if not z_bottom + corner_radius < z_shoulder < z_apex:
            raise ValueError("need z_bottom + corner_radius < z_shoulder < z_apex")
        if not 0.0 < corner_radius < half_width or edge_radius <= 0.0 or thickness <= 0.0:
            raise ValueError("radii and thickness must be positive and fit the width")
        self.cx, self.y_back = cx, y_back
        self.z_bottom, self.z_shoulder, self.z_apex = z_bottom, z_shoulder, z_apex
        self.half_width, self.thickness, self.camber = half_width, thickness, camber
        self.edge_radius, self.corner_radius, self.arch_power = edge_radius, corner_radius, arch_power
        self._polyline = self.outline(240)

    def z_low(self, x: float) -> float:
        """Bottom edge of the outline at `x` (rounded corners)."""
        d = abs(x - self.cx) - (self.half_width - self.corner_radius)
        if d <= 0.0:
            return self.z_bottom
        r = self.corner_radius
        return self.z_bottom + r - math.sqrt(max(0.0, r * r - d * d))

    def z_high(self, x: float) -> float:
        """Brow edge of the outline at `x`."""
        u = min(1.0, abs(x - self.cx) / self.half_width)
        p = self.arch_power
        return self.z_shoulder + (self.z_apex - self.z_shoulder) * (1.0 - u ** p) ** (1.0 / p)

    def outline(self, n: int = 64, inflate: float = 0.0) -> list[tuple[float, float]]:
        """Closed counter-clockwise (x, z) outline seen from the pilot, `n` points."""
        hw = self.half_width + inflate
        pts: list[tuple[float, float]] = []
        half = max(4, n // 2 - 1)
        for t in _chebyshev(half):  # bottom, left to right
            x = self.cx - self.half_width + 2.0 * self.half_width * t
            pts.append((self.cx + (x - self.cx) * hw / self.half_width, self.z_low(x) - inflate))
        for t in _chebyshev(half):  # brow, right to left (the vertical sides close the loop)
            x = self.cx + self.half_width - 2.0 * self.half_width * t
            pts.append((self.cx + (x - self.cx) * hw / self.half_width, self.z_high(x) + inflate))
        return pts

    def edge_distance(self, x: float, z: float) -> float:
        """Distance from an inside point to the outline."""
        best = math.inf
        pts = self._polyline
        for k in range(len(pts)):
            (ax, az), (bx, bz) = pts[k], pts[(k + 1) % len(pts)]
            dx, dz = bx - ax, bz - az
            seg = dx * dx + dz * dz
            t = 0.0 if seg < 1e-18 else max(0.0, min(1.0, ((x - ax) * dx + (z - az) * dz) / seg))
            px, pz = ax + t * dx - x, az + t * dz - z
            best = min(best, px * px + pz * pz)
        return math.sqrt(best)

    def full_depth(self, x: float) -> float:
        u = (x - self.cx) / self.half_width
        return self.thickness + self.camber * max(0.0, 1.0 - u * u)

    def front_y(self, x: float, z: float, on_outline: bool = False) -> float:
        if on_outline:
            return self.y_back
        roll = _quarter_round(self.edge_distance(x, z) / self.edge_radius)
        return self.y_back - self.full_depth(x) * roll

    def mesh(self, nx: int = 28, nz: int = 14) -> tuple[list[Vec], list[tuple[int, ...]]]:
        """Closed cushion: (nx+1) x (nz+1) front grid plus a flat back cap."""
        xs = [self.cx - self.half_width + 2.0 * self.half_width * t for t in _chebyshev(nx)]
        ts = _chebyshev(nz)
        verts: list[Vec] = []
        for i, x in enumerate(xs):
            z0, z1 = self.z_low(x), self.z_high(x)
            for j, t in enumerate(ts):
                z = z0 + (z1 - z0) * t
                edge = i in (0, nx) or j in (0, nz)
                verts.append((x, self.front_y(x, z, on_outline=edge), z))

        def vid(i: int, j: int) -> int:
            return i * (nz + 1) + j

        faces: list[tuple[int, ...]] = [
            (vid(i, j), vid(i + 1, j), vid(i + 1, j + 1), vid(i, j + 1))
            for i in range(nx) for j in range(nz)
        ]
        ring = ([vid(i, 0) for i in range(nx + 1)] + [vid(nx, j) for j in range(1, nz + 1)]
                + [vid(i, nz) for i in range(nx - 1, -1, -1)] + [vid(0, j) for j in range(nz - 1, 0, -1)])
        faces.append(tuple(reversed(ring)))
        return verts, faces

    def label(self, width: float, height: float, z_centre: float, gap: float = 0.0007,
              nx: int = 16) -> tuple[list[Vec], list[tuple[int, ...]], list[tuple[float, float]]]:
        """Stencil card on the cushion front, `gap` proud of the leather everywhere.

        Returns (verts, faces, uvs); uvs are tile-local (u right by arc length, v up)
        and the faces wind so their normal points at the pilot (-y).
        """
        x0, z0, z1 = self.cx - width * 0.5, z_centre - height * 0.5, z_centre + height * 0.5
        for fx in (0.0, 0.25, 0.5, 0.75, 1.0):
            for z in (z0, z_centre, z1):
                if self.edge_distance(x0 + width * fx, z) < self.edge_radius:
                    raise ValueError("label reaches into the cushion edge roll")
        xs = [x0 + width * i / nx for i in range(nx + 1)]
        ys = [self.y_back - self.full_depth(x) - gap for x in xs]
        arc = [0.0]
        for i in range(nx):
            arc.append(arc[-1] + math.hypot(xs[i + 1] - xs[i], ys[i + 1] - ys[i]))
        verts: list[Vec] = []
        uvs: list[tuple[float, float]] = []
        for i in range(nx + 1):
            for j, z in enumerate((z0, z1)):
                verts.append((xs[i], ys[i], z))
                uvs.append((arc[i] / arc[-1], float(j)))
        faces = [(2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1) for i in range(nx)]
        return verts, faces, uvs


def glass_frame(bl: Vec, br: Vec, tl: Vec) -> tuple[Vec, Vec, Vec, float]:
    """(e_u right, e_v up the glass, n toward the pilot, glass height) of a combiner."""
    e_u = _unit(_sub(br, bl))
    up = _sub(tl, bl)
    height = math.sqrt(up[0] * up[0] + up[1] * up[1] + up[2] * up[2])
    e_v = _unit(up)
    return e_u, e_v, _unit(_cross(e_u, e_v)), height


def corner_ear(bl: Vec, br: Vec, tl: Vec, side: int, glass_thickness: float, overlap: float,
               outboard: float, top_in: float, top_out: float, below: float,
               front: float, back: float) -> tuple[list[Vec], list[tuple[int, ...]]]:
    """Chamfered clip over one lower corner of a combiner glass.

    The glass occupies [face - n * glass_thickness, face] along its pilot-side normal n
    (`glass_frame`). The ear covers `overlap` of the glass edge inboard, stands
    `outboard` proud of it, reaches `top_in` (inboard) / `top_out` (outboard) up the
    glass so its top is chamfered down toward the glass, drops `below` under the glass
    and is `front` / `back` thicker than the glass. `side` is -1 (left) or +1 (right).
    Returns 8 vertices and 6 quads (index = 4 * outer + 2 * top + front).
    """
    if side not in (-1, 1):
        raise ValueError("side must be -1 or +1")
    if not 0.0 < top_in <= top_out:
        raise ValueError("need 0 < top_in <= top_out (chamfer slopes down inboard)")
    e_u, e_v, n, _ = glass_frame(bl, br, tl)
    corner = br if side > 0 else bl
    out = _scale(e_u, float(side))
    verts: list[Vec] = []
    for u, top in ((-overlap, top_in), (outboard, top_out)):
        for v in (-below, top):
            for w in (-(glass_thickness + back), front):
                verts.append(_add(corner, _add(_scale(out, u), _add(_scale(e_v, v), _scale(n, w)))))
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return verts, faces


def arched_combiner(half_bottom: float, half_top: float, side_height: float, crown: float,
                    crown_power: float = 3.2, bottom_sag: float = 0.001,
                    n_edge: int = 24) -> list[tuple[float, float]]:
    """Convex (u, s) outline of a tall combiner glass, counter-clockwise from the pilot.

    u runs across the glass, s up its face from the bottom edge. The sides flare from
    `half_bottom` to `half_top` over `side_height`; a superelliptic crown (exponent
    `crown_power`) rounds the top corners and arches the top edge `crown` above the
    side tops. The bottom edge (hidden in the sight head) carries as many points as the
    crown with a slight `bottom_sag`, so the vertex mean - the reticle-glass centre the
    cockpit gate measures - stays within ~1.5 mm of the area centroid.
    """
    if not (0.0 < half_bottom <= half_top and side_height > 0.0 and crown > 0.0):
        raise ValueError("need 0 < half_bottom <= half_top, positive side_height and crown")
    pts: list[tuple[float, float]] = []
    for i in range(n_edge + 1):  # bottom, left to right
        t = i / n_edge
        pts.append((-half_bottom + 2.0 * half_bottom * t, -bottom_sag * (1.0 - (2.0 * t - 1.0) ** 2)))
    for t in _chebyshev(n_edge):  # crown, right to left
        u = half_top - 2.0 * half_top * t
        k = min(1.0, abs(u) / half_top)
        pts.append((u, side_height + crown * (1.0 - k ** crown_power) ** (1.0 / crown_power)))
    return pts


def polygon_centroid(pts: list[tuple[float, float]]) -> tuple[float, float]:
    """Area centroid of a simple 2D polygon."""
    a = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        cross = x0 * y1 - x1 * y0
        a += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    return cx / (3.0 * a), cy / (3.0 * a)


PAD_STENCIL_ASPECT = 2.0  # "NO / HAND HOLD" art width / height


def paint_no_hand_hold(load_font, side: int = 768, ink: tuple[int, int, int] = (232, 228, 212),
                       seed: int = 14):
    """RGBA decal: bold off-white "NO / HAND HOLD", transparent everywhere else.

    The 2:1 art fills the centre band (v 0.25..0.75) of a square canvas, the band
    `cockpit_card_audit.placard_uv_corners(2.0)` samples, so the card keeps 1:1 texels.
    Painted on a decal instead of an opaque card, the leather finish shows between the
    letters under every light. RGB is ink everywhere so filtered edges never fringe dark.
    """
    import random

    from PIL import Image, ImageDraw

    w, h = side, int(round(side / PAD_STENCIL_ASPECT))
    mask = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(mask)
    font_px = int(h * 0.36)
    while font_px > 12:
        font = load_font(font_px)
        if draw.textlength("HAND HOLD", font=font) <= w * 0.86:
            break
        font_px -= 2
    stroke = max(1, font_px // 34)
    for text, cy in (("NO", 0.30), ("HAND HOLD", 0.72)):
        draw.text((w * 0.5, h * cy), text, font=font, fill=255, anchor="mm",
                  stroke_width=stroke, stroke_fill=255)
    px = mask.load()
    rng = random.Random(seed)
    for y in range(h):  # faint scuffing of the stencil paint
        for x in range(w):
            if px[x, y]:
                px[x, y] = int(px[x, y] * rng.uniform(0.86, 1.0))
    stencil = Image.new("RGBA", (side, side), (*ink, 0))
    art = Image.new("RGBA", (w, h), (*ink, 255))
    art.putalpha(mask)
    stencil.paste(art, (0, (side - h) // 2))
    return stencil
