"""Il-2M3 canopy, crew and radio mast (spec 0119, IL4 and IL5).

The shipped canopy was one round greenhouse of tubular hoops. The aeroplane has three separate pieces:
an armoured windscreen with a flat front pane and one flat pane per side, a sliding pilot's hood that
is glass ahead of the pilot's shoulder and steel plate behind it, and a lower fixed cover over the
gunner with two windows a side and an open end for the UBT gun. The outer section of the hood is the
shipped one, which matches the drawing, so the cockpit inside still fits.

Original Iron Skies artwork (Protected, ADR-0015).
"""

from __future__ import annotations

from vvs_refine import *  # noqa: F403

Pt = tuple[float, float]

# Half sections (x, z) from sill to crown, one row per line of the plating grid.
HOOD: tuple[Pt, ...] = (
    (.401, .437), (.401, .505), (.400, .600), (.395, .700), (.385, .800), (.375, .850), (.362, .900),
    (.345, .950), (.322, 1.000), (.285, 1.045), (.225, 1.072), (.150, 1.084), (.070, 1.089), (.0, 1.091))
GUNNER: tuple[Pt, ...] = (
    (.399, .437), (.398, .505), (.394, .600), (.386, .690), (.372, .765), (.360, .805), (.345, .842),
    (.324, .880), (.295, .917), (.253, .952), (.200, .978), (.140, .992), (.070, .999), (.0, 1.001))

ARCH_FRONT, ARCH_REAR = -0.462, -0.556      # fixed armoured arch behind the windscreen
HOOD_FRONT, HOOD_SPLIT, HOOD_REAR = -0.562, -0.800, -1.142
ROOF_GLASS_REAR = -0.880
COVER_FRONT, COVER_REAR_TOP, COVER_REAR_SILL = -1.128, -1.830, -2.215
PANE_X, PANE_LOW, PANE_TOP = .170, (-0.060, .757), (-0.314, 1.070)   # flat front pane (y, z)


def _plate(bm: bmesh.types.BMesh, quads: list[tuple[Vector, ...]], thickness: float) -> None:
    """Weld quads into a skin and give it thickness inwards; rims are closed."""
    part = bmesh.new()
    seen: dict[tuple[int, ...], bmesh.types.BMVert] = {}
    for q in quads:
        vs = []
        for p in q:
            key = tuple(round(c * 2e4) for c in p)
            if key not in seen:
                seen[key] = part.verts.new(p)
            if seen[key] not in vs:
                vs.append(seen[key])
        if len(vs) > 2:
            part.faces.new(vs)
    part.normal_update()
    if thickness:
        bmesh.ops.solidify(part, geom=part.faces[:], thickness=thickness)
        bmesh.ops.recalc_face_normals(part, faces=part.faces[:])
    tmp = bpy.data.meshes.new("tmp")
    part.to_mesh(tmp)
    part.free()
    bm.from_mesh(tmp)
    bpy.data.meshes.remove(tmp)


def _ring(section: tuple[Pt, ...], y: float | None = None, grow: float = 0.0,
          rake: tuple[float, float] | None = None) -> list[Vector]:
    """Starboard sill -> crown -> port sill. ``rake``: (y at crown, y at sill)."""
    half = []
    z0, z1 = section[0][1], section[-1][1]
    for i, (x, z) in enumerate(section):
        a, b = section[max(i - 1, 0)], section[min(i + 1, len(section) - 1)]
        n = Vector((b[1] - a[1], a[0] - b[0])).normalized() if i < len(section) - 1 else Vector((0, 1))
        yy = y if rake is None else rake[1] + (rake[0] - rake[1]) * ((z - z0) / (z1 - z0)) ** .8
        half.append(Vector((x + n.x * grow, yy, z + n.y * grow)))
    half[-1].x = 0.0
    return half + [Vector((-p.x, p.y, p.z)) for p in reversed(half[:-1])]


def _cells(rings: list[list[Vector]]):
    """Yield (row, column counted from the nearer sill, outward-wound quad)."""
    n = len(rings[0]) - 1
    for r, (a, b) in enumerate(zip(rings, rings[1:])):
        for c in range(n):
            yield r, min(c, n - 1 - c), (a[c], a[c + 1], b[c + 1], b[c])


def _windscreen(plate: bmesh.types.BMesh, glass: bmesh.types.BMesh, sill: list[Vector]) -> None:
    def on_sill(x: float) -> Vector:
        for a, b in zip(sill, sill[1:]):
            if a.x <= x <= b.x:
                return a.lerp(b, (x - a.x) / max(b.x - a.x, 1e-9))
        return sill[-1].copy()

    arch = _ring(HOOD, ARCH_FRONT)[:len(HOOD)]          # starboard half, sill -> crown
    top = next(a.lerp(b, (a.x - PANE_X) / (a.x - b.x)) for a, b in zip(arch, arch[1:]) if b.x <= PANE_X <= a.x)
    edge = [p for p in arch if p.x > PANE_X + 1e-6 or p.z < 1.0] + [top]
    low, high = Vector((PANE_X, *PANE_LOW)), Vector((PANE_X, *PANE_TOP))

    def along(line: list[Vector], t: float) -> Vector:
        seg = [0.0]
        for a, b in zip(line, line[1:]):
            seg.append(seg[-1] + (b - a).length)
        s = t * seg[-1]
        for i in range(len(line) - 1):
            if s <= seg[i + 1] + 1e-9:
                return line[i].lerp(line[i + 1], (s - seg[i]) / (seg[i + 1] - seg[i]))
        return line[-1].copy()

    base = [on_sill(PANE_X + (.401 - PANE_X) * t) for t in (0, .2, .4, .6, .75, .88)] + [arch[0]]
    front = [base[0], low, high]
    us = [0, .075, .2, .35, .5, .65, .8, .93, 1]
    vs = [0, .10, .13, .25, .4, .55, .7, .82, .925, 1]
    grid = []
    for u in us:
        col = []
        for v in vs:
            a, b, c, d = along(front, v), along(edge, v), along(base, u), high.lerp(top, u)
            col.append(a.lerp(b, u) + c.lerp(d, v)
                       - (front[0].lerp(edge[0], u)).lerp(front[-1].lerp(edge[-1], u), v))
        grid.append(col)
    for s in (1, -1):
        m = [[Vector((p.x * s, p.y, p.z)) for p in col] for col in grid]
        frame = []
        for i in range(len(us) - 1):
            for j in range(len(vs) - 1):
                q = (m[i][j], m[i + 1][j], m[i + 1][j + 1], m[i][j + 1])
                q = q if s < 0 else tuple(reversed(q))
                clear = 0 < i < len(us) - 2 and 1 < j < len(vs) - 2
                if clear:
                    _plate(glass, [q], 0)
                else:
                    frame.append(q)
        _plate(plate, frame, .012)
    # Flat armour-glass front pane in its frame, and the plate between it and the cowl.
    xs = [-PANE_X, -PANE_X + .022, 0, PANE_X - .022, PANE_X]
    ts = [0, .07, .94, 1]
    frame = []
    for i, (xa, xb) in enumerate(zip(xs, xs[1:])):
        for j, (ta, tb) in enumerate(zip(ts, ts[1:])):
            q = tuple(Vector((x, low.y + (high.y - low.y) * t, low.z + (high.z - low.z) * t))
                      for x, t in ((xb, ta), (xa, ta), (xa, tb), (xb, tb)))
            (_plate(glass, [q], 0) if i in (1, 2) and j == 1 else frame.append(q))
        foot = [Vector((-on_sill(-x).x if x < 0 else on_sill(x).x, on_sill(abs(x)).y, on_sill(abs(x)).z))
                for x in (xa, xb)]
        frame.append((foot[1], foot[0], Vector((xa, low.y, low.z)), Vector((xb, low.y, low.z))))
    _plate(plate, frame, .012)
    # Roof plate from the top of the front pane to the arch.
    crown = [p for p in _ring(HOOD, ARCH_FRONT) if abs(p.x) < PANE_X - 1e-6]
    crown = [top] + crown + [Vector((-top.x, top.y, top.z))]
    lead = [Vector((p.x, high.y, high.z)) for p in crown]
    _plate(plate, [(a, b, d, c) for a, b, c, d in zip(lead, lead[1:], crown, crown[1:])], .012)


def build_canopy() -> None:
    """IL4: armoured windscreen, sliding hood with steel side plates, separate gunner's cover."""
    old = obj("Canopy")
    with world_bmesh(old) as bm:
        rim = [v.co.copy() for loop in boundary_loops(bm) for v in loop if v.co.x > -1e-4]
    # Lower front edge of the glazing on the cowl, centre line to the start of the straight sill.
    sill = sorted((p for p in rim if p.y > ARCH_FRONT + .01 and (p.z < .76 and p.y > -.5)
                   and p.z < .775 + .9 * (p.y + .04)), key=lambda p: p.x)
    keep = [sill[0]]
    for p in sill[1:]:
        if p.x > keep[-1].x + .004 and p.z < keep[-1].z + .002:
            keep.append(p)
    sill = [Vector((p.x, p.y, p.z - .030)) for p in keep]
    with world_bmesh(obj("FuselageCenter")) as bm:
        cut_out = [v.co.copy() for loop in boundary_loops(bm) if all(abs(v.co.x) < .39 for v in loop) for v in loop]

    plate, glass = bmesh.new(), bmesh.new()
    _windscreen(plate, glass, sill)
    arch = [_ring(HOOD, y, g) for y, g in ((ARCH_FRONT, 0.0), (ARCH_FRONT - .004, .006),
                                         (ARCH_REAR + .004, .006), (ARCH_REAR, -.014), (ARCH_REAR - .045, -.014))]
    _plate(plate, [q for _, _, q in _cells(arch)], .016)

    # Gunner's cover: lower than the hood, so the hood slides over it. Open at the back.
    ys = [COVER_FRONT, -1.200, -1.235, -1.485, -1.525]
    rings = [_ring(GUNNER, y) for y in ys]
    end = _ring(GUNNER, rake=(COVER_REAR_TOP, COVER_REAR_SILL))
    rings += [[p.lerp(q, t) for p, q in zip(rings[-1], end)] for t in (.31, .62, .93, 1)]
    solid = []
    for r, c, q in _cells(rings):
        window = 1 <= c <= 6 and (r == 2 or 4 <= r <= 6)
        _plate(glass, [q], 0) if window else solid.append(q)
    _plate(plate, solid, .010)
    lip = [_ring(GUNNER, COVER_FRONT - .004), _ring(HOOD, COVER_FRONT - .004, -.016)]
    _plate(plate, [q for _, _, q in _cells(lip)], .006)
    bow = _ring(GUNNER, rake=(COVER_REAR_TOP, COVER_REAR_SILL), grow=.004)
    add_tube(plate, bow, .011, 6)
    # Coaming round the open end, and the two rails the hood runs on.
    corner = sorted((p for p in cut_out if p.y < -2.19 and p.x > .02), key=lambda p: math.atan2(-2.19 - p.y, p.x))
    path = [Vector((.392, COVER_REAR_SILL + .01, .452))]
    for p in corner:
        if (p - path[-1]).length > .05:
            path.append(p + Vector((0, 0, .004)))
    path += [Vector((-p.x, p.y, p.z)) for p in reversed(path)]
    add_tube(plate, path, .015, 6)
    for s in (1, -1):
        add_box(plate, (s * .412, -1.150, .452), (.016, 1.300, .020))
        add_box(plate, (s * .409, -1.150, .432), (.010, 1.300, .022))

    # Sliding hood.
    hood_plate, hood_glass = bmesh.new(), bmesh.new()
    ys = [HOOD_FRONT, HOOD_FRONT - .034, HOOD_SPLIT + .016, HOOD_SPLIT - .016, ROOF_GLASS_REAR, HOOD_REAR + .030, HOOD_REAR]
    solid = []
    for r, c, q in _cells([_ring(HOOD, y, .002) for y in ys]):
        side = r == 1 and 1 <= c <= 7
        roof = 1 <= r <= 3 and c >= 10
        _plate(hood_glass, [q], 0) if side or roof else solid.append(q)
    _plate(hood_plate, solid, .010)
    for y in (HOOD_FRONT - .012, HOOD_REAR + .012):      # riveted edge strips
        strip = [_ring(HOOD, yy, g) for yy, g in ((y + .013, .0015), (y + .011, .0055), (y - .011, .0055), (y - .013, .0015))]
        _plate(hood_plate, [q for _, _, q in _cells(strip)], 0)
    for s in (1, -1):                                       # grab handle
        add_tube(hood_plate, [(s * .398, -.900, .70), (s * .425, -.915, .70), (s * .425, -1.005, .70), (s * .398, -1.020, .70)], .006, 6)

    hood = obj("CanopyHood")
    for name in ("Canopy", "CanopyHoodGlass", "WindscreenFrame", "CanopyHoodFrame"):
        bpy.data.objects.remove(obj(name), do_unlink=True)
    new_object("Canopy", glass, "glass", smooth_deg=40)
    new_object("CanopyHoodGlass", hood_glass, "glass", hood, smooth_deg=40)
    new_object("WindscreenFrame", plate, "airframe", tag=0, smooth_deg=32)
    new_object("CanopyHoodFrame", hood_plate, "airframe", hood, tag=0, smooth_deg=32)


def build_crew_and_tub() -> None:
    """IL5: pilot and gunner, the steel tub round them, the armour behind the pilot's head."""
    pilot = crew_figure("IlPilot", (0, -.865, .185), 1.0, 1.0)
    tub = bmesh.new()
    for c, size in (((0, -.66, .130), (.74, .95, .02)), ((.372, -.66, .285), (.012, .95, .31)),
                    ((-.372, -.66, .285), (.012, .95, .31)), ((0, -.225, .400), (.70, .03, .52)),
                    ((0, -.990, .400), (.44, .05, .54)), ((0, -.985, .735), (.26, .05, .15))):
        add_box(tub, c, size)
    # 12 mm rear armour, shaped to the hood.
    ring = [Vector((p.x * .955, 0, p.z - .02)) for p in _ring(HOOD, 0)]
    ring = [Vector((ring[0].x, 0, .14))] + ring + [Vector((ring[-1].x, 0, .14))]
    add_loft(tub, [[Vector((p.x, y, p.z)) for p in ring] for y in (-1.100, -1.112)])
    add_tube(tub, [(0, -.60, .14), (0, -.56, .42), (0, -.53, .52)], .013, 8)      # control column
    parts = [pilot, new_object("IlTub", tub, "cockpit_dark", smooth_deg=30)]
    for m in ("CanopyFrameLegacy",):
        if m in bpy.data.objects:
            bpy.data.objects.remove(obj(m), do_unlink=True)
    join_objects(parts, "CanopyFrameLegacy", bpy.data.collections["Exterior"])

    cap = obj("ExteriorHideCap_rear")
    gunner = crew_figure("IlGunner", (0, -1.700, .185), -1.0, .97, reach=.30, hand_z=.545)
    old = obj("RearGunnerBay")
    bpy.context.view_layer.update()
    mw = old.matrix_world.copy()
    old.parent = None
    old.matrix_world = mw
    old_bay = ((-1.60, -1.40), (-2.60, -2.50))     # plain slabs: one pierced the cover, one stood in the open
    with world_bmesh(old) as bm:
        slabs = [f for c in islands(bm) for f in c if any(
            a < min(v.co.y for g in c for v in g.verts) and max(v.co.y for g in c for v in g.verts) < b for a, b in old_bay)]
        bmesh.ops.delete(bm, geom=slabs, context="FACES")
    walls = bmesh.new()
    screen = [Vector((p.x * .93, 0, p.z - .035)) for p in _ring(GUNNER, 0)][2:-2]
    screen = [Vector((screen[0].x, 0, .22))] + screen + [Vector((screen[-1].x, 0, .22))]
    add_loft(walls, [[Vector((p.x, y, p.z)) for p in screen] for y in (-1.300, -1.312)])
    for s in (1, -1):
        add_box(walls, (s * .372, -1.80, .330), (.012, 1.05, .23))
    add_box(walls, (0, -1.80, .212), (.75, 1.06, .012))
    add_box(walls, (0, -2.325, .335), (.70, .012, .24))
    bay = join_objects([old, gunner, new_object("IlBayWalls", walls, "cockpit_dark")], "RearGunnerBay",
                       bpy.data.collections["Exterior"])
    bay.parent = cap
    bay.matrix_parent_inverse = cap.matrix_world.inverted()


def build_mast() -> None:
    """The aerial mast stands on the front of the gunner's cover (two museum aircraft), not on the
    gunner's aft field of fire. Route the aerial wire into ExteriorHardware so thin wire stays out
    of the fuselage side-profile outline."""
    with world_bmesh(obj("RadioMast")) as bm:
        fin_end = min((v.co.copy() for v in bm.verts), key=lambda p: p.y)
        bmesh.ops.delete(bm, geom=bm.verts[:], context="VERTS")
        foot, tip = Vector((0, -1.290, .990)), Vector((0, -1.355, 1.610))
        rings = []
        for t in (0, .02, .5, 1):
            c, k = foot.lerp(tip, t), (1.0 - .45 * t) * (1.5 if t == 0 else 1.0)
            rings.append([c + Vector((.010 * k * math.cos(a), .027 * k * math.sin(a), 0))
                          for a in (math.tau * i / 10 for i in range(10))])
        add_loft(bm, rings)
    with world_bmesh(obj("ExteriorHardware")) as wbm:
        add_tube(wbm, [tip + Vector((0, -.010, -.015)), Vector((0, fin_end.y, fin_end.z))], .0022, 5)
