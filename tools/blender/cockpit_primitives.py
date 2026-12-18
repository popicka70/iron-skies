"""Shared showcase cockpit geometry helpers & Luftwaffe bezel conventions (ADR-0015).

Extracted from ``build_ju88_cockpit.py`` so aircraft cockpit builders
(``ju88-a4``, ``he111-h16``, ``ju52-3m``, ``a20g``, ``c47``) share a single
well-factored primitive library without cross-builder bloat.
"""

from __future__ import annotations

import math

import bmesh
from mathutils import Vector

from build_bf109_cockpit import (  # noqa: E402
    bezel_code_ring,
    cable_loom,
    corrugated_hose,
    hex_bolt,
    knurled_handwheel,
    lathe,
    padded_roll,
    rounded_strut,
    smooth_path,
    superellipse,
    sweep_closed,
)

GLAZED_LUFTWAFFE_BEZEL_CODE: dict[str, str] = {
    "RpmLeft": "red", "RpmRight": "red", "Rpm1": "red", "Rpm2": "red", "Rpm3": "red",
    "BoostLeft": "red", "BoostRight": "red", "Boost1": "red", "Boost2": "red", "Boost3": "red",
    "CoolantLeft": "green", "CoolantRight": "green", "Coolant1": "green", "Coolant2": "green", "Coolant3": "green",
    "OilTempLeft": "oxide", "OilTempRight": "oxide", "OilTemp1": "oxide", "OilTemp2": "oxide", "OilTemp3": "oxide",
    "Fuel": "yellow", "FuelQty": "yellow", "FuelQtyPort": "yellow", "FuelQtyCenter": "yellow", "FuelQtyStbd": "yellow",
    "Oxygen": "blue", "StbdOxygen": "blue",
}


def build_recessed_bezel(
    c,
    name: str,
    x: float,
    y: float,
    z: float,
    r: float,
    action: str | None = None,
    tile: str | None = None,
    flange_mat: str = "frame",
    code_mat: str | None = None,
    screw_mat: str = "fastener",
):
    """Deep 9-step sculpted bezel (10.5 mm recess), optional colour-code ring & 4 visible corner screws."""
    tile_key = tile or name
    c.box(f"{name} flange", (x, y + .0032, z), (r * 2.12, .0085, r * 2.12),
          flange_mat, min(.005, r * .14))
    profile = [
        (1.13, .004), (1.13, -.004), (1.10, -.0095), (1.065, -.0128),
        (1.00, -.0140), (.965, -.0145), (.925, -.0112), (.905, -.0060), (.89, -.002),
    ]
    n = 36
    verts = [(x + vx, yy, z + vz) for rr, off in profile for vx, yy, vz in c.circle(rr * r, y + off, n)]
    obj = c.mesh(
        f"{name} bezel",
        verts,
        [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
         for i in range(len(profile) - 1) for j in range(n)],
        "black",
        True,
        split_deg=50.0,
    )
    obj.data.materials.append(c.mat["steel"])
    for poly in list(obj.data.polygons)[5 * n:7 * n]:
        poly.material_index = 1
    if code_mat and code_mat in c.mat:
        bezel_code_ring(c, name, x, y - .0134, z, r, code_mat)
    c.face(f"{name} dial", (x, y - .004, z), .94 * r, tile_key)
    c.covers.append(c.face(f"{name} glass", (x, y - .0152, z), .89 * r))
    s_r = min(.0023, max(.0016, r * .062))
    for dx in (-.855, .855):
        for dz in (-.855, .855):
            c.screw((x + dx * r, y - .0028, z + dz * r), s_r, (0, -1, 0), screw_mat)
    if action == "horizon":
        c.live.append(c.face("HorizonBall", (x, y - .008, z), .79 * r))
    elif action == "card":
        c.live.append(c.face("DirectionCard", (x, y - .008, z), .78 * r, "Compass"))
        c.box("Lubber index", (x, y - .012, z + r * .68), (.0022, .003, .009), "ink", .0004)
    elif action:
        c.needle("Needle" + name, (x, y - .010, z), .88 * r)
        c.disk("Pointer boss", (x, y - .012, z), min(.0038, r * .11), .0024, "black", 14)


def corner_gusset(
    c,
    name: str,
    corner,
    dir_a,
    dir_b,
    leg_a: float,
    leg_b: float,
    inward_n,
    mat_key: str = "frame",
    flange_mat: str = "flange",
    fastener_mat: str = "zinc",
    thickness: float = 0.0045,
    inward_shift: float = 0.011,
    add_hole: bool = True,
):
    """Riveted triangular sheet-metal glazing corner gusset with flanged lip & optional lightening hole."""
    o = Vector(corner) + Vector(inward_n).normalized() * inward_shift
    da = Vector(dir_a).normalized()
    db = Vector(dir_b).normalized()
    n = da.cross(db)
    if n.length_squared < 1e-8:
        return None
    n.normalize()
    if n.dot(Vector(inward_n)) < 0:
        n = -n
    p0 = o
    p1 = o + da * leg_a
    p2 = o + db * leg_b
    p1a = o + da * (leg_a * 0.92) + db * (leg_b * 0.08)
    p2a = o + db * (leg_b * 0.92) + da * (leg_a * 0.08)
    poly = [p0, p1, p1a, p2a, p2]
    m = len(poly)
    verts = [tuple(p - n * (thickness * 0.5)) for p in poly] + [tuple(p + n * (thickness * 0.5)) for p in poly]
    faces = [tuple(range(m - 1, -1, -1)), tuple(m + i for i in range(m))]
    faces += [(i, (i + 1) % m, m + (i + 1) % m, m + i) for i in range(m)]
    obj = c.mesh(name, verts, faces, mat_key, smooth=False, split_deg=35.0)
    c.rod(f"{name} flange bead", tuple(p1a + n * (thickness * 0.55)),
          tuple(p2a + n * (thickness * 0.55)), .0024, flange_mat, 8)
    for frac in (0.28, 0.56, 0.82):
        for dv, leg in ((da, leg_a), (db, leg_b)):
            bp = o + dv * (leg * frac) + (db if dv is da else da) * 0.009 + n * (thickness * 0.5)
            c.rivet(f"{name} rivet", tuple(bp), tuple(n), .0020, fastener_mat)
    if add_hole and min(leg_a, leg_b) >= 0.055:
        hc = o + da * (leg_a * 0.30) + db * (leg_b * 0.30) + n * (thickness * 0.5)
        hr = min(leg_a, leg_b) * 0.145
        lathe(c, f"{name} hole flange", hc, n, [
            (hr * 0.72, -.0005), (hr * 1.18, -.0005), (hr * 1.12, .0022), (hr * 0.72, .0022),
        ], flange_mat, 20, smooth=False)
        c.disk(f"{name} hole bore", tuple(hc + n * .0006), hr * 0.70, .0016, "black", 18, tuple(n))
    return obj


def rivet_frame_strip(
    c,
    name: str,
    pts,
    inward_fn,
    step: float = 0.068,
    offset: float = 0.0175,
    radius: float = 0.0018,
    mat_key: str = "zinc",
):
    """Domed rivet row marching along the inner flange face of a glazing bow or mullion."""
    vecs = [Vector(p) for p in pts]
    if len(vecs) < 2:
        return
    segs = [(vecs[i + 1] - vecs[i]).length for i in range(len(vecs) - 1)]
    total = sum(segs)
    if total < step * 1.4:
        return
    count = max(2, int(total / step))
    margin = min(0.032, total * 0.14)
    acc = [0.0]
    for s in segs:
        acc.append(acc[-1] + s)
    j = 0
    for k in range(count):
        d = margin + (total - 2.0 * margin) * k / max(1, count - 1)
        while j < len(acc) - 2 and acc[j + 1] < d:
            j += 1
        f = (d - acc[j]) / max(segs[j], 1e-9)
        p = vecs[j].lerp(vecs[j + 1], f)
        in_n = Vector(inward_fn(p)).normalized()
        c.rivet(name, tuple(p + in_n * offset), tuple(in_n), radius, mat_key)


def fairing_gusset_web(
    c,
    name: str,
    p0,
    p1,
    p2,
    p3,
    thickness: float = 0.006,
    mat_key: str = "paint",
    flange_mat: str = "frame",
    fastener_mat: str = "zinc",
    holes: int = 2,
    rivets: int = 5,
    face_hint=None,
):
    """Tapered structural sheet-metal fairing web with rolled flange, swaged lightening holes & rivets."""
    vs = [Vector(p) for p in (p0, p1, p2, p3)]
    n = (vs[1] - vs[0]).cross(vs[3] - vs[0])
    if n.length_squared < 1e-8:
        return None
    n.normalize()
    if face_hint is not None and n.dot(Vector(face_hint)) < 0:
        n = -n
    verts = [tuple(v - n * (thickness * 0.5)) for v in vs] + [tuple(v + n * (thickness * 0.5)) for v in vs]
    faces = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    obj = c.mesh(name, verts, faces, mat_key, smooth=False, split_deg=35.0)
    c.rod(f"{name} flange L", tuple(vs[0] + n * (thickness * 0.45)),
          tuple(vs[3] + n * (thickness * 0.45)), .0032, flange_mat, 10)
    c.rod(f"{name} flange R", tuple(vs[1] + n * (thickness * 0.45)),
          tuple(vs[2] + n * (thickness * 0.45)), .0032, flange_mat, 10)
    if rivets >= 2:
        for k in range(rivets):
            t = 0.12 + 0.76 * k / (rivets - 1)
            pt = vs[0].lerp(vs[1], t) + n * (thickness * 0.5)
            c.rivet(f"{name} rivet", tuple(pt), tuple(n), .0020, fastener_mat)
    mid_top = vs[0].lerp(vs[1], 0.5)
    mid_bot = vs[3].lerp(vs[2], 0.5)
    span_v = (mid_bot - mid_top).length
    span_u = min((vs[1] - vs[0]).length, (vs[2] - vs[3]).length)
    for h_i in range(holes):
        tf = (h_i + 1) / (holes + 1)
        hc = mid_top.lerp(mid_bot, tf) + n * (thickness * 0.5)
        hr = min(span_u * 0.24, span_v / (holes * 2.8 + 0.6), 0.022)
        if hr >= 0.007:
            lathe(c, f"{name} hole ring {h_i}", hc, n, [
                (hr * 0.74, -.0005), (hr * 1.18, -.0005), (hr * 1.12, .0028), (hr * 0.74, .0028),
            ], flange_mat, 22, smooth=False)
            c.disk(f"{name} hole bore {h_i}", tuple(hc + n * .0006), hr * 0.72, .0020, "black", 18, tuple(n))
    return obj


def sculpted_overhead_console(
    c,
    name: str,
    cx: float,
    cy: float,
    cz: float,
    w: float,
    d: float,
    h: float,
    top_z_fn,
    mat_body: str = "frame",
    mat_face: str = "black",
    fastener_mat: str = "zinc",
    n_rivets: int = 8,
):
    """Tapered sheet-metal overhead fairing housing with side gussets, lightening holes & rivets."""
    c.box(f"{name} housing", (cx, cy, cz), (w, d, h), mat_body, .006)
    c.box(f"{name} faceplate", (cx, cy - d * 0.5 + .001, cz), (w - .016, .007, h - .008), mat_face, .002)
    tz_c = top_z_fn(cx)
    z_bot_sh = cz + h * 0.42
    if tz_c > z_bot_sh + 0.014:
        y_f0 = cy - d * 0.46
        y_f1 = cy - d * 0.22
        y_b0 = cy + d * 0.46
        y_b1 = cy + d * 0.24
        xs_bot = [cx - w * 0.48, cx - w * 0.24, cx, cx + w * 0.24, cx + w * 0.48]
        xs_top = [cx - w * 0.42, cx - w * 0.21, cx, cx + w * 0.21, cx + w * 0.42]
        row_fb = [(x, y_f0, z_bot_sh) for x in xs_bot]
        row_ft = [(x, y_f1, max(z_bot_sh + 0.010, top_z_fn(x))) for x in xs_top]
        row_bb = [(x, y_b0, z_bot_sh) for x in xs_bot]
        row_bt = [(x, y_b1, max(z_bot_sh + 0.010, top_z_fn(x))) for x in xs_top]
        c.skin(f"{name} front fairing", [row_fb, row_ft], mat_body, thickness=0.005, smooth=False)
        c.skin(f"{name} rear fairing", [row_bt, row_bb], mat_body, thickness=0.005, smooth=False)
        for side, sfx, idx_e in ((-1, "L", 0), (1, "R", -1)):
            fairing_gusset_web(
                c, f"{name} side cheek {sfx}",
                row_ft[idx_e], row_bt[idx_e], row_bb[idx_e], row_fb[idx_e],
                thickness=0.005, mat_key=mat_body, flange_mat="flange" if "flange" in c.mat else "steel",
                fastener_mat=fastener_mat, holes=1, rivets=3, face_hint=(side, 0, 0),
            )
        for k in range(n_rivets):
            t = 0.08 + 0.84 * k / max(1, n_rivets - 1)
            rx = (cx - w * 0.45) * (1.0 - t) + (cx + w * 0.45) * t
            c.rivet(f"{name} brow rivet", (rx, y_f0 - .002, z_bot_sh + .005), (0, -1, .25), .0019, fastener_mat)
    for sx in (-1, 1):
        for sz in (-1, 1):
            c.screw((cx + sx * (w * 0.48 - .004), cy - d * 0.5 - .002, cz + sz * (h * 0.36)),
                    .0018, (0, -1, 0), fastener_mat)


def overhead_latch_assembly(
    c,
    name: str,
    p,
    inward_n,
    along_t,
    mat_base: str = "steel",
    mat_handle: str = "alloy",
    mat_knob: str = "black",
):
    """Machined overhead glazing latch plate, pivot boss & curved grip handle."""
    o = Vector(p)
    n = Vector(inward_n).normalized()
    t = Vector(along_t).normalized()
    t = (t - n * t.dot(n)).normalized()
    u = n.cross(t).normalized()
    c.rod(f"{name} base bar", tuple(o - t * .022 + n * .003), tuple(o + t * .022 + n * .003), .0055, mat_base, 10)
    lathe(c, f"{name} pivot boss", o + n * .004, n, [
        (.002, 0.0), (.0075, 0.0), (.0065, .011), (.002, .011),
    ], mat_base, 14, smooth=False)
    pts = [
        tuple(o + n * .012),
        tuple(o + n * .018 + t * .022 + u * .005),
        tuple(o + n * .022 + t * .050 + u * .008),
    ]
    c.tube(f"{name} lever", pts, .0038, mat_handle, 3)
    c.knob_sculpted(f"{name} grip knob", pts[-1][0], pts[-1][1], pts[-1][2], .0065, .0065, .0065, mat_knob)


def sculpted_reflector_sight(
    c,
    prefix: str,
    sx: float,
    sy: float,
    sz: float,
    base_y: float,
    base_z: float,
    sight_placard: str = "Sight",
    fastener_mat: str = "zinc",
    pad_mat: str = "leather",
    steel_mat: str = "steel",
    alloy_mat: str = "alloy",
    frame_mat: str = "frame",
    body_drop: float = 0.038,
):
    """Sculpted reflector sight mount with rounded casting, stitched forehead pad & slim folded sun-filter."""
    body_z = sz - body_drop
    c.box(f"{prefix} base plate", (sx, base_y, base_z), (.098, .106, .014), frame_mat, .004)
    for bx in (-0.036, 0.036):
        for by in (base_y - 0.038, base_y + 0.038):
            hex_bolt(c, f"{prefix} base bolt", (sx + bx, by, base_z + 0.007), (0, 0, 1), .0034, alloy_mat)
    ped_path = smooth_path([
        (sx, base_y + 0.008, base_z + 0.004),
        (sx, 0.5 * (base_y + sy), 0.5 * (base_z + body_z - 0.010)),
        (sx, sy + 0.002, body_z - 0.016),
    ], per_seg=5)
    sweep_closed(
        c, f"{prefix} pedestal", ped_path,
        lambda _i, s: superellipse(0.034 - 0.010 * s, 0.022 - 0.006 * s, 18, 0.45, -(0.022 - 0.006 * s)),
        lambda _p: (0.0, 1.0, 0.0), frame_mat, smooth=True,
    )
    cast_path = [(sx, sy - 0.038 + 0.076 * k / 6, body_z) for k in range(7)]
    sweep_closed(
        c, f"{prefix} optical casting", cast_path,
        lambda _i, s: superellipse(0.036 * (0.94 + 0.06 * math.sin(s * math.pi)),
                                   0.022 * (0.94 + 0.06 * math.sin(s * math.pi)), 22, 0.42, -0.022),
        lambda _p: (0.0, 0.0, 1.0), "black", smooth=True,
    )
    for rz in (body_z - 0.010, body_z, body_z + 0.010):
        c.box(f"{prefix} cooling fin", (sx, sy, rz), (.076, .056, .0026), frame_mat, .0006)
    c.placard_front(sight_placard, sx, sy - 0.041, body_z - 0.003, 0.058, 0.018)
    padded_roll(
        c, f"{prefix} forehead pad",
        [(sx - 0.038, sy - 0.040, body_z + 0.017), (sx, sy - 0.043, body_z + 0.019),
         (sx + 0.038, sy - 0.040, body_z + 0.017)],
        w=0.0105, h=0.0085, up_fn=lambda _p: (0.0, -0.6, 0.8),
        mat_key=pad_mat, seam_mat="black", stitch_pitch=0.009, per_seg=5,
    )
    knurled_handwheel(c, f"{prefix} dimmer knob", (sx - 0.040, sy, body_z), (1, 0, 0),
                      radius=.0085, rim_r=.0024, mat_key="brass", teeth=18, spokes=0, hub_r=.007, hub_len=.005)
    knurled_handwheel(c, f"{prefix} range drum", (sx + 0.041, sy, body_z), (1, 0, 0),
                      radius=.0100, rim_r=.0026, mat_key=steel_mat, teeth=22, spokes=0, hub_r=.008, hub_len=.006)
    coil_pts = [
        (sx + 0.036 + 0.009 * math.cos(k * math.tau / 12), sy + 0.016 + k * 0.005,
         body_z - 0.008 - k * 0.0022 + 0.005 * math.sin(k * math.tau / 12))
        for k in range(12)
    ]
    c.tube(f"{prefix} power cable", coil_pts, .0022, "rubber", 3)
    lathe(c, f"{prefix} collimator bezel", (sx, sy, body_z + 0.022), (0, 0, 1), [
        (.018, 0.0), (.025, 0.0), (.024, .006), (.020, .008), (.018, .005),
    ], steel_mat, 28, smooth=True)
    c.disk(f"{prefix} collimator lens", (sx, sy, body_z + 0.027), .019, .0035, "optic", 24, (0, 0, 1))

    rw = 0.044
    reflector = [
        (sx - rw, sy - 0.022, sz - 0.030),
        (sx + rw, sy - 0.022, sz - 0.030),
        (sx + rw, sy + 0.022, sz + 0.030),
        (sx - rw, sy + 0.022, sz + 0.030),
    ]
    c.pane("ReflectorPane", reflector)
    glass_mesh = c.live[-1].data
    bm = bmesh.new()
    bm.from_mesh(glass_mesh)
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=3, use_grid_fill=True)
    bm.to_mesh(glass_mesh)
    bm.free()

    rn = (Vector(reflector[1]) - Vector(reflector[0])).cross(Vector(reflector[3]) - Vector(reflector[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0032) for p in reflector]
    c.mesh("Reflector polished edge", [*reflector, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)
    for side in (-1, 1):
        px = sx + side * (rw + 0.0020)
        rounded_strut(c, f"{prefix} glass upright", (px, sy - 0.023, sz - 0.031),
                      (px, sy + 0.023, sz + 0.031), .0048, .0070, frame_mat, up=(side, 0, 0))
        knurled_handwheel(c, f"{prefix} clamp screw", (px + side * 0.0042, sy, sz), (1, 0, 0),
                          radius=.0042, rim_r=.0014, mat_key="brass", teeth=14, spokes=0, hub_r=.003, hub_len=.003)
    c.rod(f"{prefix} lower cradle bar", reflector[0], reflector[1], .0030, steel_mat, 12)

    sf_pts = [
        (sx - 0.037, sy + 0.023, sz + 0.031), (sx + 0.037, sy + 0.023, sz + 0.031),
        (sx + 0.037, sy + 0.056, sz + 0.026), (sx - 0.037, sy + 0.056, sz + 0.026),
    ]
    c.mesh(f"{prefix} sun filter glass", sf_pts, [(0, 1, 2, 3)], "sun_filter", smooth=False)
    for a, b in ((sf_pts[0], sf_pts[3]), (sf_pts[1], sf_pts[2]), (sf_pts[2], sf_pts[3])):
        c.rod(f"{prefix} sun filter frame", a, b, .0016, frame_mat, 8)
    c.rod(f"{prefix} sun filter hinge", reflector[3], reflector[2], .0018, steel_mat, 10)
    for kx in (-0.024, 0.0, 0.024):
        c.disk(f"{prefix} hinge knuckle", (sx + kx, sy + 0.022, sz + 0.030), .0028, .006, alloy_mat, 10, (1, 0, 0))


def sculpted_headrest(
    c,
    name: str,
    cx: float,
    cy: float,
    cz: float,
    w: float,
    d: float,
    h: float,
    mat_key: str = "leather",
    fastener_mat: str = "zinc",
):
    """Plump sculpted stitched leather headrest cushion with piped side welts & steel mounting bracket."""
    pts = [
        (cx - w * 0.48, cy - d * 0.08, cz),
        (cx - w * 0.22, cy + d * 0.04, cz + h * 0.04),
        (cx + w * 0.22, cy + d * 0.04, cz + h * 0.04),
        (cx + w * 0.48, cy - d * 0.08, cz),
    ]
    padded_roll(
        c, name, pts, w=h * 0.48, h=d * 0.48,
        up_fn=lambda _p: (0.0, 1.0, 0.0),
        mat_key=mat_key, seam_mat="black", stitch_pitch=0.012, per_seg=5,
    )
    c.box(f"{name} backing plate", (cx, cy - d * 0.42, cz), (w * 0.78, .010, h * 0.72), "frame", .002)
    for sx in (-1, 1):
        hex_bolt(c, f"{name} bolt", (cx + sx * w * 0.30, cy - d * 0.47, cz), (0, -1, 0), .0030, fastener_mat)


def gated_quadrant_deck(
    c,
    name: str,
    cx: float,
    cy: float,
    cz: float,
    w: float,
    length: float,
    slot_specs,
    mat_housing: str = "frame",
    mat_plate: str = "steel",
    fastener_mat: str = "zinc",
    height: float = 0.052,
):
    """Sculpted multi-engine quadrant housing with raised stepped gate cheeks, recessed slots & corner bolts."""
    c.box(f"{name} housing", (cx, cy, cz), (w, length, height), mat_housing, .008)
    z_top = cz + height * 0.5
    c.box(f"{name} gate plate", (cx, cy, z_top + .003), (w - .012, length - .016, .008), mat_plate, .002)
    for side in (-1, 1):
        c.box(f"{name} cheek {'R' if side > 0 else 'L'}",
              (cx + side * (w * 0.5 - .005), cy, z_top + .008), (.008, length - .012, .014), mat_housing, .002)
    for sx in (-1, 1):
        for sy in (-1, 1):
            hex_bolt(c, f"{name} gate bolt",
                     (cx + sx * (w * 0.5 - .014), cy + sy * (length * 0.5 - .014), z_top + .007),
                     (0, 0, 1), .0024, fastener_mat)
    for s_name, sx, s_len in slot_specs:
        c.box(f"{s_name} slot", (sx, cy, z_top + .0085), (.0065, s_len, .005), "black", .001)
        for sd in (-1, 1):
            c.box(f"{s_name} gate lip", (sx + sd * .0048, cy, z_top + .0088), (.0022, s_len + .006, .0055),
                  mat_plate, .0006)


def quilted_diamond_panel(
    c,
    name: str,
    rings,
    mat_key: str = "curtain",
    fastener_mat: str = "fastener",
    amp: float = 0.0040,
    freq_u: float = 6.0,
    freq_v: float = 4.0,
    inward_sign: float = 1.0,
):
    """3D diamond-quilted acoustic sidewall insulation pad over a parametric surface grid."""
    n_u = len(rings)
    n_v = len(rings[0])
    verts = []
    for i in range(n_u):
        u = i / max(1, n_u - 1)
        for j in range(n_v):
            v = j / max(1, n_v - 1)
            p = Vector(rings[i][j])
            p_u = Vector(rings[min(n_u - 1, i + 1)][j]) - Vector(rings[max(0, i - 1)][j])
            p_v = Vector(rings[i][min(n_v - 1, j + 1)]) - Vector(rings[i][max(0, j - 1)])
            nrm = p_u.cross(p_v)
            if nrm.length_squared > 1e-10:
                nrm.normalize()
                if nrm.x * inward_sign < 0:
                    nrm = -nrm
            else:
                nrm = Vector((inward_sign, 0.0, 0.0))
            edge = min(1.0, 6.0 * min(u, 1.0 - u, v, 1.0 - v))
            du = u * freq_u + v * freq_v
            dv = u * freq_u - v * freq_v
            pillow = abs(math.sin(math.pi * du) * math.sin(math.pi * dv)) ** 0.72
            verts.append(tuple(p + nrm * (amp * pillow * edge)))
    faces = [
        (i * n_v + j, i * n_v + j + 1, (i + 1) * n_v + j + 1, (i + 1) * n_v + j)
        for i in range(n_u - 1) for j in range(n_v - 1)
    ]
    obj = c.mesh(name, verts, faces, mat_key, smooth=True, split_deg=48.0)
    mod = obj.modifiers.new("Quilt pad gauge", "SOLIDIFY")
    mod.thickness, mod.offset = 0.003, -1.0
    for i in range(0, n_u, max(1, n_u // 6)):
        for j in (0, n_v - 1):
            c.rivet(f"{name} snap", rings[i][j], (inward_sign, 0.0, 0.0), .0024, fastener_mat)
    return obj


def corrugated_sidewall_sheet(
    c,
    name: str,
    ys,
    z_lo: float,
    z_hi_fn,
    side: int,
    x_wall_fn,
    mat_key: str = "wellblech",
    n_z: int = 33,
    amp: float = 0.0052,
):
    """3D horizontal Junkers Wellblech corrugated sidewall panel strictly inset inside the hull."""
    rings = []
    for iz in range(n_z):
        wave = amp * 0.5 * (1.0 - math.cos(iz * math.pi))
        row = []
        for y in ys:
            zh = z_hi_fn(y)
            z = z_lo + (zh - z_lo) * (iz / max(1, n_z - 1))
            x_base = x_wall_fn(y, z)
            row.append((side * (x_base - wave), y, z))
        rings.append(row if side > 0 else list(reversed(row)))
    return c.skin(name, rings, mat_key, thickness=0.003, smooth=True)
