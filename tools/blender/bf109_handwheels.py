"""Shared concentric stabilizer-trim and landing-flap handwheel assembly for Bf 109 F-2/G-6/K-4.

Models the authentic Messerschmitt Bf 109 port lower sidewall concentric control assembly
directly from museum photographs and factory manuals:
  - Smithsonian NASM Bf 109 G-6/R3 (untouched wartime stamped 5-spoke concentric wheels,
    smooth rolled rims with worn alloy grip edge & thin red shoulder stripe, coaxial chain runs)
  - NMUSAF Bf 109 G-10 (equal-diameter concentric wheels on one horizontal shaft, inboard
    sheet-metal support pedestal with 3-bolt bearing flange & central locknut, twin aft chain
    guide tubes, forward angled trim-indicator housing)
  - Bf 109 K-4 Flugzeug-Handbuch Teil 9A Abb. 1 (item 1 inner Höhenflossenverstellung wheel,
    item 2 outer Landeklappenverstellung wheel, item 7 forward Flossenverstellanzeige)
  - Bf 109 F-1..F-4 Flugzeug-Handbuch Abb. 21 (identical lower-port concentric wheel location
    beside the front-left corner of the seat bucket).

100% original geometry (Protected ADR-0015).
"""

from __future__ import annotations

import math
from typing import Callable

from mathutils import Vector

# Common concentric rotational axis in Blender cockpit coordinates (+X right, +Y forward, +Z up).
WHEEL_AXIS_Y = -0.040
WHEEL_AXIS_Z = 0.195

# Equal authentic outer diameter (260 mm, radius 130 mm) so the pilot can grip both rims together.
WHEEL_RADIUS = 0.130
RIM_INNER_R = 0.116
WEB_OUTER_R = 0.118
HUB_RADIUS = 0.032
BORE_RADIUS = 0.0095

# Axial offsets inward from the exterior fuselage skin along the common horizontal X shaft.
FLAP_WALL_OFFSET = 0.068   # Outer wheel (Landeklappen, item 2) mid-plane
TRIM_WALL_OFFSET = 0.106   # Inner wheel (Höhenflosse, item 1) mid-plane (38 mm spacing, ~24 mm finger gap)
FLAP_SPROCKET_OFFSET = 0.046
TRIM_SPROCKET_OFFSET = 0.087
PEDESTAL_WALL_OFFSET = 0.128  # Stationary inboard support bracket clearing the inner wheel

SPOKE_COUNT = 5


def _cutout_half_angle(r: float, r_in: float, r_out: float, fillet_in: float, fillet_out: float) -> float:
    """Half-angle (rad from spoke centerline) of the solid spoke edge at radius r.

    Produces crisp rounded-corner trapezoidal/sector cutouts matching the real stamped
    Bf 109 handwheels (NASM G-6/R3, NMUSAF G-10): straight tapered spoke flanks (23 mm
    at hub -> 16 mm at rim) joining concentric inner/outer arcs through true circular
    corner fillets rather than stretching across the entire sector width.
    """
    half_sector = math.pi / SPOKE_COUNT
    t = max(0.0, min(1.0, (r - r_in) / max(1e-6, r_out - r_in)))
    half_w = 0.0115 * (1.0 - t) + 0.0080 * t
    th_base = math.asin(min(0.95, half_w / max(1e-6, r)))

    if r < r_in + fillet_in:
        u = max(0.0, min(1.0, (r - r_in) / fillet_in))
        blend = 1.0 - math.sqrt(max(0.0, 1.0 - (1.0 - u) ** 2))
        dth_corner = min(half_sector - th_base, fillet_in / max(1e-6, r))
        return th_base + dth_corner * blend
    if r > r_out - fillet_out:
        v = max(0.0, min(1.0, (r_out - r) / fillet_out))
        blend = 1.0 - math.sqrt(max(0.0, 1.0 - (1.0 - v) ** 2))
        dth_corner = min(half_sector - th_base, fillet_out / max(1e-6, r))
        return th_base + dth_corner * blend
    return th_base


def _build_rolled_rim(
    c,
    name: str,
    wx: float,
    yc: float,
    zc: float,
    radius: float,
    body_mat: str,
    crown_mat: str = "steel",
    stripe_mat: str | None = None,
    segments: int = 72,
):
    """Build a smooth stamped/rolled-lip handwheel rim (no sawtooth knurling).

    Profile is a closed loop in (r, x_off) with a crowned outer grip, recessed inner
    flange step matching the 4.6 mm stamped web, worn satin-steel outer crown highlight,
    and an optional flush ~1.8 mm red bevel pinstripe (Smithsonian NASM G-6/R3 detail).
    """
    r_in = radius - 0.0145  # 0.1155 m for r=0.130
    profile = [
        (r_in, -0.0023),             # 0: outboard web join
        (r_in + 0.0008, -0.0052),    # 1: outboard rolled recess step
        (r_in + 0.0040, -0.0067),    # 2: outboard flange lip
        (radius - 0.0055, -0.0070),  # 3: outboard cheek
        (radius - 0.0018, -0.0055),  # 4: outboard outer shoulder
        (radius - 0.0002, -0.0024),  # 5: outer grip crown (outboard edge)
        (radius + 0.0002,  0.0000),  # 6: outer grip crown apex
        (radius - 0.0002,  0.0024),  # 7: outer grip crown (inboard edge)
        (radius - 0.0010,  0.0045),  # 8: inboard shoulder start (thin 1.8 mm pinstripe)
        (radius - 0.0025,  0.0058),  # 9: inboard shoulder end
        (radius - 0.0055,  0.0070),  # 10: inboard cheek
        (r_in + 0.0040,  0.0067),    # 11: inboard rolled flange lip
        (r_in + 0.0008,  0.0052),    # 12: inboard rolled recess step
        (r_in,  0.0023),             # 13: inboard web join
    ]
    m = len(profile)
    verts = []
    for i in range(segments):
        a = math.tau * i / segments
        ca, sa = math.cos(a), math.sin(a)
        for rr, x_off in profile:
            verts.append((wx + x_off, yc + rr * ca, zc + rr * sa))
    faces = [
        (
            i * m + j,
            i * m + (j + 1) % m,
            ((i + 1) % segments) * m + (j + 1) % m,
            ((i + 1) % segments) * m + j,
        )
        for i in range(segments)
        for j in range(m)
    ]
    obj = c.mesh(name, verts, faces, body_mat, smooth=True, split_deg=44.0)
    obj.data.materials.append(c.mat[crown_mat])
    stripe_idx = -1
    if stripe_mat is not None:
        obj.data.materials.append(c.mat[stripe_mat])
        stripe_idx = 2
    for idx, poly in enumerate(obj.data.polygons):
        seg_j = idx % m
        if seg_j in (5, 6, 7):
            # Subtle hand-worn satin alloy outer grip crown catching cockpit skylight.
            poly.material_index = 1
        elif stripe_idx >= 0 and seg_j == 8:
            # Flush ~1.8 mm red rim shoulder pinstripe (NASM G-6/R3 detail).
            poly.material_index = stripe_idx
    return obj


def _build_stamped_five_spoke_web(
    c,
    name: str,
    wx: float,
    yc: float,
    zc: float,
    mat_key: str,
    phase_rad: float = 0.0,
):
    """Build a continuous watertight 5-spoke stamped alloy web with filleted sector cutouts.

    Uses structured radial/angular quads per spoke + continuous hub & rim annuli (no
    booleans, no n-gons) extruded with a crisp 4.6 mm stamped thickness.
    """
    r_bore = BORE_RADIUS
    r_hub = 0.038
    r_rim_cut = 0.109
    r_outer = WEB_OUTER_R
    fillet_in = 0.0085
    fillet_out = 0.0110
    half_t = 0.0023

    # Clustered radial stations across the cutout band so inner/outer corner fillets are smooth.
    r_stations = [
        r_hub,
        r_hub + 0.0008,
        r_hub + 0.0024,
        r_hub + 0.0050,
        r_hub + fillet_in,
        0.058,
        0.072,
        0.086,
        r_rim_cut - fillet_out,
        r_rim_cut - 0.0062,
        r_rim_cut - 0.0030,
        r_rim_cut - 0.0009,
        r_rim_cut,
    ]
    n_r = len(r_stations)
    # Angular samples across each solid hub/rim half-sector (aligned with spoke half-sector).
    n_ang_ring = 8

    verts: list[tuple[float, float, float]] = []

    def add_v(x: float, y: float, z: float) -> int:
        idx = len(verts)
        verts.append((x, y, z))
        return idx

    faces: list[tuple[int, ...]] = []

    def pt(r: float, ang: float, x_off: float) -> tuple[float, float, float]:
        return (wx + x_off, yc + r * math.cos(ang), zc + r * math.sin(ang))

    # 1) Hub annulus (r_bore..r_hub) and rim web ring (r_rim_cut..r_outer): 80 segments for smooth cutout arcs.
    n_ring = SPOKE_COUNT * 2 * n_ang_ring

    def add_annulus(r0: float, r1: float, x_back: float, x_front: float, cap_inner: bool, cap_outer: bool):
        ring_f0, ring_f1, ring_b0, ring_b1 = [], [], [], []
        for i in range(n_ring):
            ang = phase_rad + math.tau * i / n_ring
            ring_f0.append(add_v(*pt(r0, ang, x_front)))
            ring_f1.append(add_v(*pt(r1, ang, x_front)))
            ring_b0.append(add_v(*pt(r0, ang, x_back)))
            ring_b1.append(add_v(*pt(r1, ang, x_back)))
        for i in range(n_ring):
            ni = (i + 1) % n_ring
            faces.append((ring_f0[i], ring_f1[i], ring_f1[ni], ring_f0[ni]))
            faces.append((ring_b0[i], ring_b0[ni], ring_b1[ni], ring_b1[i]))
            if cap_inner:
                faces.append((ring_b0[i], ring_f0[i], ring_f0[ni], ring_b0[ni]))
            if cap_outer:
                faces.append((ring_f1[i], ring_b1[i], ring_b1[ni], ring_f1[ni]))

    add_annulus(r_bore, r_hub + 0.0005, -half_t, half_t, cap_inner=True, cap_outer=True)
    add_annulus(r_rim_cut - 0.0005, r_outer, -half_t, half_t, cap_inner=True, cap_outer=True)

    # 2) Five tapered, filleted stamped spokes bridging r_hub..r_rim_cut with smooth cutout walls.
    n_u = 4  # across spoke width (-1..+1)
    for k in range(SPOKE_COUNT):
        th_c = phase_rad + math.tau * k / SPOKE_COUNT
        grid_f: list[list[int]] = []
        grid_b: list[list[int]] = []
        for r in r_stations:
            dth = _cutout_half_angle(r, r_hub, r_rim_cut, fillet_in, fillet_out)
            row_f, row_b = [], []
            for j in range(n_u + 1):
                s = -1.0 + 2.0 * j / n_u
                ang = th_c + s * dth
                crown = 0.0005 * (1.0 - s * s) * math.sin(
                    math.pi * max(0.0, min(1.0, (r - r_hub) / (r_rim_cut - r_hub)))
                )
                row_f.append(add_v(*pt(r, ang, half_t + crown)))
                row_b.append(add_v(*pt(r, ang, -half_t - crown)))
            grid_f.append(row_f)
            grid_b.append(row_b)

        for i in range(n_r - 1):
            for j in range(n_u):
                faces.append((grid_f[i][j], grid_f[i + 1][j], grid_f[i + 1][j + 1], grid_f[i][j + 1]))
                faces.append((grid_b[i][j], grid_b[i][j + 1], grid_b[i + 1][j + 1], grid_b[i + 1][j]))
            faces.append((grid_b[i][0], grid_b[i + 1][0], grid_f[i + 1][0], grid_f[i][0]))
            faces.append((grid_f[i][n_u], grid_f[i + 1][n_u], grid_b[i + 1][n_u], grid_b[i][n_u]))
        for j in range(n_u):
            faces.append((grid_b[0][j], grid_f[0][j], grid_f[0][j + 1], grid_b[0][j + 1]))
            faces.append((grid_f[-1][j], grid_b[-1][j], grid_b[-1][j + 1], grid_f[-1][j + 1]))

    return c.mesh(name, verts, faces, mat_key, smooth=True, split_deg=42.0)


def _build_sprocket(
    c,
    name: str,
    sx: float,
    yc: float,
    zc: float,
    radius: float,
    width: float = 0.008,
    teeth: int = 16,
    mat_key: str = "steel",
):
    """Build a crisp single-mesh toothed chain sprocket centered at (sx, yc, zc)."""
    n_pts = teeth * 2
    r_root = radius - 0.0030
    r_tip = radius + 0.0022
    half_w = width * 0.5
    verts: list[tuple[float, float, float]] = []
    # Inner bore ring + toothed outer ring on both -X and +X faces
    r_bore = BORE_RADIUS
    for x_off in (-half_w, half_w):
        for i in range(n_pts):
            ang = math.tau * i / n_pts
            verts.append((sx + x_off, yc + r_bore * math.cos(ang), zc + r_bore * math.sin(ang)))
        for i in range(n_pts):
            ang = math.tau * i / n_pts
            rr = r_tip if (i % 2 == 0) else r_root
            verts.append((sx + x_off, yc + rr * math.cos(ang), zc + rr * math.sin(ang)))

    faces: list[tuple[int, ...]] = []
    b_in, b_out = 0, n_pts
    f_in, f_out = 2 * n_pts, 3 * n_pts
    for i in range(n_pts):
        ni = (i + 1) % n_pts
        # Back (-X) face
        faces.append((b_in + i, b_in + ni, b_out + ni, b_out + i))
        # Front (+X) face
        faces.append((f_in + i, f_out + i, f_out + ni, f_in + ni))
        # Outer toothed rim
        faces.append((f_out + i, b_out + i, b_out + ni, f_out + ni))
        # Inner bore
        faces.append((b_in + i, f_in + i, f_in + ni, b_in + ni))
    return c.mesh(name, verts, faces, mat_key, smooth=False)


def _build_roller_chain_run(
    c,
    name: str,
    start: tuple[float, float, float],
    end: tuple[float, float, float],
    mat_key: str = "steel",
    pitch: float = 0.0075,
) -> None:
    """Build a fine dark-steel aircraft roller-chain run (side-plate bar + discrete roller links)."""
    p0, p1 = Vector(start), Vector(end)
    vec = p1 - p0
    length = vec.length
    if length < 1e-4:
        return
    # Core link-plate bar
    c.rod(name, start, end, 0.0020, "flange", 8)
    # Periodic roller-link sleeves along the chain run (kept as one clean combined mesh)
    t = vec / length
    n_links = max(2, int(length / pitch))
    n_seg = 6
    ax = Vector((1.0, 0.0, 0.0))
    perp = ax.cross(t).normalized()
    verts: list[tuple[float, float, float]] = []
    faces: list[tuple[int, ...]] = []
    r_rol = 0.0025
    hw = 0.0027
    for k in range(1, n_links):
        ctr = p0 + t * (length * k / n_links)
        base = len(verts)
        for sx_off in (-hw, hw):
            for q in range(n_seg):
                a = math.tau * q / n_seg
                p = ctr + ax * sx_off + (math.cos(a) * t + math.sin(a) * perp) * r_rol
                verts.append((p.x, p.y, p.z))
        for q in range(n_seg):
            nq = (q + 1) % n_seg
            faces.append((base + q, base + n_seg + q, base + n_seg + nq, base + nq))
        faces.append(tuple(base + q for q in range(n_seg - 1, -1, -1)))
        faces.append(tuple(base + n_seg + q for q in range(n_seg)))
    c.mesh(f"{name} rollers", verts, faces, mat_key, smooth=False)


def build_bf109_concentric_handwheels(
    c,
    fuse_outer_x: Callable[[float, float], float],
    *,
    pedestal_mat: str = "frame",
    wheel_mat: str = "frame",
    red_rim_stripe: bool = False,
) -> None:
    """Build the complete concentric Bf 109 trim & flap handwheel assembly on the port sidewall.

    Exports two strictly concentric live animated nodes via `c.animated_specs`:
      - `ElevatorTrimWheel` (inner/inboard wheel, item 1 — Höhenflossenverstellung)
      - `FlapLever` (outer/outboard wheel, item 2 — Landeklappenverstellung)
    Both share exact rotational axis `(WHEEL_AXIS_Y, WHEEL_AXIS_Z)` along `+X` and spin around
    one common stationary steel shaft carried between the port wall bearing boss and the
    iconic inboard sheet-metal support pedestal.
    """
    yc, zc = WHEEL_AXIS_Y, WHEEL_AXIS_Z
    ox = fuse_outer_x(yc, zc)

    x_wall = -(ox - 0.013)  # Inner tub shell surface (~ -0.352)
    x_flap_sp = -(ox - FLAP_SPROCKET_OFFSET)   # ~ -0.319
    x_flap = -(ox - FLAP_WALL_OFFSET)          # ~ -0.297
    x_trim_sp = -(ox - TRIM_SPROCKET_OFFSET)   # ~ -0.278
    x_trim = -(ox - TRIM_WALL_OFFSET)          # ~ -0.259
    x_ped = -(ox - PEDESTAL_WALL_OFFSET)       # ~ -0.237

    # 1. Stationary common concentric shaft + port wall bearing boss (CockpitStructure)
    c.rod("Handwheel wall bearing boss", (x_wall - 0.004, yc, zc), (x_flap_sp - 0.008, yc, zc),
          0.025, pedestal_mat, 24)
    c.disk("Handwheel wall mounting flange", (x_wall + 0.002, yc, zc), 0.036, 0.005,
           pedestal_mat, 24, (1, 0, 0))
    for k in range(4):
        ang = math.radians(45.0 + 90.0 * k)
        c.disk("Handwheel wall bolt", (x_wall + 0.006, yc + 0.028 * math.cos(ang), zc + 0.028 * math.sin(ang)),
               0.0032, 0.004, "alloy", 6, (1, 0, 0))
    # One continuous steel central axle running from wall bearing through BOTH wheels and inboard pedestal!
    c.rod("Handwheel common shaft", (x_wall - 0.002, yc, zc), (x_ped + 0.014, yc, zc),
          0.0085, "steel", 24)
    # Concentric bronze/steel spacer bushing visible between the two wheels on the common shaft
    c.rod("Handwheel concentric spacer", (x_flap + 0.007, yc, zc), (x_trim - 0.007, yc, zc),
          0.0115, "steel", 20)

    # 2. Stationary Inboard Sheet-Metal Support Pedestal (NMUSAF G-10 / NASM G-6/R3 / IL-2 / DCS)
    # Anchored solidly to cockpit floor pan (z = 0.012) and braced laterally onto the port seat rail.
    ped_half_t = 0.0042
    ped_top_r = 0.023
    ped_pts_yz: list[tuple[float, float]] = [
        (yc - 0.058, 0.012),
        (yc + 0.054, 0.012),
    ]
    # Rounded crown around (yc, zc)
    for k in range(11):
        ang = math.radians(-10.0 + 200.0 * k / 10.0)
        ped_pts_yz.append((yc + ped_top_r * math.cos(ang), zc + ped_top_r * math.sin(ang)))
    n_p = len(ped_pts_yz)
    ped_verts = [
        (x_ped + sx, py, pz) for sx in (-ped_half_t, ped_half_t) for py, pz in ped_pts_yz
    ]
    ped_faces = [
        tuple(range(n_p - 1, -1, -1)),
        tuple(n_p + i for i in range(n_p)),
    ] + [
        (i, (i + 1) % n_p, n_p + (i + 1) % n_p, n_p + i) for i in range(n_p)
    ]
    c.mesh("Handwheel support pedestal", ped_verts, ped_faces, pedestal_mat, smooth=False)
    # Flanged floor footplate bridging smoothly to cockpit floor pan & port seat rail (-0.218)
    c.box("Handwheel pedestal footplate", (x_ped + 0.008, yc - 0.002, 0.016),
          (0.044, 0.124, 0.010), pedestal_mat, 0.002)
    # Stiffening vertical side flanges along the pedestal edges
    c.strip("Handwheel pedestal fore flange",
            (x_ped + 0.005, yc + 0.052, 0.018), (x_ped + 0.005, yc + ped_top_r * 0.96, zc - 0.004),
            0.010, 0.005, pedestal_mat)
    c.strip("Handwheel pedestal aft flange",
            (x_ped + 0.005, yc - 0.056, 0.018), (x_ped + 0.005, yc - ped_top_r * 0.96, zc - 0.004),
            0.010, 0.005, pedestal_mat)
    for dy_b in (-0.046, 0.042):
        for dx_b in (-0.008, 0.018):
            c.disk("Pedestal floor bolt", (x_ped + 0.008 + dx_b, yc + dy_b, 0.022),
                   0.0036, 0.0035, "alloy", 6, (0, 0, 1))
    # Machined inboard bearing housing flange + 3 bolts + hex axle locknut (NMUSAF G-10 close-up)
    c.disk("Handwheel bearing cap", (x_ped + 0.006, yc, zc), 0.020, 0.006, "steel", 24, (1, 0, 0))
    c.disk("Handwheel axle washer", (x_ped + 0.010, yc, zc), 0.012, 0.0025, "alloy", 20, (1, 0, 0))
    c.disk("Handwheel axle locknut", (x_ped + 0.013, yc, zc), 0.0095, 0.0055, "alloy", 6, (1, 0, 0))
    for k in range(3):
        ang = math.radians(30.0 + 120.0 * k)
        c.disk("Bearing flange bolt",
               (x_ped + 0.0095, yc + 0.0145 * math.cos(ang), zc + 0.0145 * math.sin(ang)),
               0.0024, 0.0035, "zinc", 6, (1, 0, 0))

    # 3. Animated Concentric Stamped 5-Spoke Handwheels (ElevatorTrimWheel inboard, FlapLever outboard)
    # Trim wheel is inboard (item 1); Flap wheel is outboard (item 2). Spokes phased by 36 deg so both
    # concentric 5-spoke wheels read cleanly against each other from the pilot's eye.
    stripe = "red" if red_rim_stripe else None
    for anim_name, wx, sx_sp, r_sp, label, phase_deg, sleeve_x0, sleeve_x1 in (
        ("ElevatorTrimWheel", x_trim, x_trim_sp, 0.026, "Trim", 18.0, x_trim_sp - 0.005, x_trim + 0.009),
        ("FlapLever", x_flap, x_flap_sp, 0.028, "Flap", 54.0, x_flap_sp - 0.005, x_flap + 0.007),
    ):
        phase_rad = math.radians(phase_deg)
        wheel_parts = [
            _build_rolled_rim(
                c, f"{label} handwheel rim", wx, yc, zc, WHEEL_RADIUS,
                body_mat=wheel_mat, crown_mat="steel", stripe_mat=stripe, segments=72,
            ),
            _build_stamped_five_spoke_web(
                c, f"{label} handwheel web", wx, yc, zc, mat_key=wheel_mat, phase_rad=phase_rad,
            ),
            # Coaxial drive sleeve & hub boss coupling wheel cleanly to its chain sprocket
            c.rod(f"{label} handwheel sleeve", (sleeve_x0, yc, zc), (sleeve_x1, yc, zc),
                  0.0155, wheel_mat, 24),
            c.disk(f"{label} handwheel hub boss", (wx, yc, zc), 0.024, 0.011,
                   wheel_mat, 24, (1, 0, 0)),
            _build_sprocket(c, f"{label} chain sprocket", sx_sp, yc, zc, r_sp,
                            width=0.0075, teeth=16, mat_key="steel"),
        ]
        # Five flush hub-flange rivets matching NASM G-6/R3 close-up
        for k in range(SPOKE_COUNT):
            ang = phase_rad + math.tau * (k + 0.5) / SPOKE_COUNT
            wheel_parts.append(
                c.disk(f"{label} hub rivet",
                       (wx + 0.006, yc + 0.020 * math.cos(ang), zc + 0.020 * math.sin(ang)),
                       0.0022, 0.0022, "steel", 8, (1, 0, 0))
            )
        c.animated_specs.append((anim_name, wheel_parts, (wx, yc, zc), None))

    # 4. Forward Stabilizer Trim Indicator Gearbox (Flossenverstellanzeige, K-4 Handbuch item 7)
    # Positioned clearly forward of wheel rim (y_max=+0.090 -> 9 mm gap), below throttle quadrant (z_min=0.242),
    # and cleanly above emergency release bracket (z_max=0.171).
    gy = 0.116
    gx_wall = -(fuse_outer_x(gy, 0.202) - 0.012)
    gx_in = x_trim_sp + 0.012  # ~ -0.266, spans cleanly across both chain planes
    gx_ctr = 0.5 * (gx_wall + gx_in)
    gx_w = max(0.045, gx_in - gx_wall)
    c.box("Trim indicator gearbox", (gx_ctr, gy, 0.202), (gx_w, 0.034, 0.056), pedestal_mat, 0.004)
    # Sloped upper inspection window with recessed trim scale drum (NMUSAF G-10 / IL-2 F detail)
    c.box("Trim indicator bezel", (gx_in + 0.001, gy, 0.206), (0.005, 0.022, 0.026), "frame", 0.0015)
    c.disk("Trim indicator drum", (gx_in + 0.003, gy, 0.206), 0.0090, 0.003, "black", 18, (1, 0, 0))
    c.box("Trim indicator mark", (gx_in + 0.0048, gy, 0.206), (0.0015, 0.012, 0.0022), "ink", 0.0003)
    for dy_r in (-0.011, 0.011):
        for dz_r in (-0.021, 0.021):
            c.rivet("Trim gearbox rivet", (gx_in + 0.001, gy + dy_r, 0.202 + dz_r), (1, 0, 0), 0.0018, "zinc")

    # 5. Aft Twin Chain Guide Sleeves / Idler Block (bolted onto lower port wall aft of wheels)
    ay_entry = -0.228
    ay_end = -0.310
    az_entry = 0.132
    az_end = 0.102
    ax_wall = -(fuse_outer_x(ay_entry, az_entry) - 0.012)
    ax_in = x_trim_sp + 0.012
    c.box("Aft chain guide bracket", (0.5 * (ax_wall + ax_in), -0.258, 0.118),
          (max(0.045, ax_in - ax_wall), 0.082, 0.052), pedestal_mat, 0.004)
    for lbl, sx_ch, z_off in (("Trim", x_trim_sp, 0.0), ("Flap", x_flap_sp, 0.006)):
        c.rod(f"{lbl} aft chain sleeve",
              (sx_ch, ay_entry, az_entry + z_off), (sx_ch - 0.004, ay_end, az_end + z_off),
              0.013, pedestal_mat, 16)
        c.disk(f"{lbl} aft chain collar",
               (sx_ch, ay_entry + 0.002, az_entry + z_off), 0.015, 0.005, "steel", 16, (0, 1, 0))

    # 6. Fore-and-Aft Dual Roller Chain Runs (tautly tangent to the two coaxial sprockets)
    # Trim chain: forward into Flossenverstellanzeige + aft into inner chain guide sleeve
    _build_roller_chain_run(c, "Trim chain fore upper",
                            (x_trim_sp, yc + 0.004, zc + 0.025), (x_trim_sp, gy - 0.014, 0.220))
    _build_roller_chain_run(c, "Trim chain fore lower",
                            (x_trim_sp, yc + 0.004, zc - 0.025), (x_trim_sp, gy - 0.014, 0.180))
    _build_roller_chain_run(c, "Trim chain aft upper",
                            (x_trim_sp, yc - 0.004, zc + 0.025), (x_trim_sp, ay_entry + 0.002, az_entry + 0.007))
    _build_roller_chain_run(c, "Trim chain aft lower",
                            (x_trim_sp, yc - 0.004, zc - 0.025), (x_trim_sp, ay_entry + 0.002, az_entry - 0.007))

    # Flap chain: aft into outer chain guide sleeve + forward to lower gearbox tensioner
    _build_roller_chain_run(c, "Flap chain aft upper",
                            (x_flap_sp, yc - 0.004, zc + 0.027), (x_flap_sp, ay_entry + 0.002, az_entry + 0.013))
    _build_roller_chain_run(c, "Flap chain aft lower",
                            (x_flap_sp, yc - 0.004, zc - 0.027), (x_flap_sp, ay_entry + 0.002, az_entry - 0.001))
    _build_roller_chain_run(c, "Flap chain fore upper",
                            (x_flap_sp, yc + 0.004, zc + 0.027), (x_flap_sp, gy - 0.014, 0.222))
    _build_roller_chain_run(c, "Flap chain fore lower",
                            (x_flap_sp, yc + 0.004, zc - 0.027), (x_flap_sp, gy - 0.014, 0.178))

    # 7. Clean German sidewall placards clearly above the concentric handwheels (z_top = 0.325)
    c.placard_side("Trim", -(fuse_outer_x(-0.125, 0.358) - 0.024), -0.125, 0.358, 0.090, 0.0237, normal_x=1.0)
    c.placard_side("Flap", -(fuse_outer_x(-0.005, 0.362) - 0.024), -0.005, 0.362, 0.090, 0.0237, normal_x=1.0)
