"""Authentic Polikarpov I-16 Type 24 exterior geometry & open-cockpit windscreen helpers (Spec 0149).

Modularized out of `build_i16.py` to keep every builder strictly under the 1200-line
file-size ratchet (`tools/check_file_sizes.py`). 100% original geometry (Protected ADR-0015).

Covers:
  - EXT-01: 9 open recessed radial cooling shutter apertures through the front M-63 cowling
    with rolled rim collars, angled internal shutter leaves, detailed forward-positioned
    Shvetsov M-63 9-cylinder radial, 12-o'clock top carburetor intake scoop, 6-o'clock
    rectangular bottom oil-cooler scoop, and twin streamlined ShKAS upper-nose blast tubes.
  - EXT-02: Authentic mid-cowling recessed teardrop exhaust pockets (upper twin-pipe, mid
    single-pipe, lower wing-root/belly ports per side) with recessed heat-oxidized stubs
    (zero radially protruding hedgehog spikes).
  - EXT-03: Smooth horseshoe-curved riveted open-cockpit acrylic windscreen (`Canopy` +
    `WindscreenFrame`, shared 1:1 with `build_i16_cockpit.py`) and exterior-only
    `CanopyFrameLegacy` containing flush BVH-seated brown leather coaming, sculpted
    headrest cushion, and refined VVS pilot (hidden completely in hero cockpit view).
  - EXT-04: Karman wing-root trailing-edge fillet tuck (`fix_wing_root_fillet`) eliminating
    the detached hovering spike fin, plus an internal center-keel wheel-bay septum
    eliminating side-silhouette daylight slits.
  - EXT-05/06/07/11: Satin bare-metal aluminum cowl clamping strap, flush hinged cockpit
    side entry door hinges/latches, slender tapered AII-green starboard pitot probe, and
    streamlined teardrop wingtip navigation lights.
"""

from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from aircraft_common import (
    box,
    cylinder,
    cylinder_between,
    join_meshes,
    loft,
    mesh_object,
    tube_from_points,
)


# ---------------------------------------------------------------------------
# Authoritative Open-Cockpit Horseshoe Curved Windscreen (Shared with Cockpit!)
# ---------------------------------------------------------------------------
# Calibrated to MAM White 28 (`i16_mam_windscreen_close.jpg`), FHCAM Red 4
# (`i16_fhcam_entry_door_headrest.jpg`), `side_profile.toml` (front slope y=-0.82
# at z=0.75, crown z=0.845), and `measure_windscreen_geometry.py` (eye=(0,-1.340,0.765)).
WS_FOOT_Y = -0.695
WS_MID_Y = -0.960    # high front-top riveted brow crease (level visor cap behind!)
WS_AFT_Y = -1.085    # single graceful open rear windscreen arch over coaming

# Compatibility constants used by cockpit layout/windscreen checks
ARMOUR_Y_BOT = WS_FOOT_Y
ARMOUR_Z_BOT = 0.640
ARMOUR_Y_TOP = WS_MID_Y
ARMOUR_Z_TOP = 0.845
ARMOUR_HW_BOT = 0.115
ARMOUR_HW_TOP = 0.110

# (y_blender, half_width, sill_z, crown_z) along smooth horseshoe open windscreen
WS_STATIONS = [
    (-1.085, 0.228, 0.542, 0.848),  # open aft rounded windscreen arch
    (-1.022, 0.228, 0.556, 0.848),  # level overhead visor cap mid
    (-0.960, 0.226, 0.571, 0.845),  # high front-top riveted brow ridge (ZERO dome bulge above!)
    (-0.872, 0.212, 0.594, 0.802),  # forward curved windscreen upper
    (-0.785, 0.184, 0.616, 0.728),  # forward curved windscreen lower
    (-0.695, 0.125, 0.638, 0.646),  # curved horseshoe foot on cowl deck
]


def interp_windscreen(y: float) -> tuple[float, float, float]:
    """Return (half_width, sill_z, crown_z) along the smooth horseshoe I-16 windscreen."""
    if y <= WS_STATIONS[0][0]:
        return WS_STATIONS[0][1], WS_STATIONS[0][2], WS_STATIONS[0][3]
    if y >= WS_STATIONS[-1][0]:
        return WS_STATIONS[-1][1], WS_STATIONS[-1][2], WS_STATIONS[-1][3]
    for (y0, w0, s0, t0), (y1, w1, s1, t1) in zip(WS_STATIONS, WS_STATIONS[1:]):
        if y0 <= y <= y1:
            u = (y - y0) / max(1e-6, y1 - y0)
            return w0 + (w1 - w0) * u, s0 + (s1 - s0) * u, t0 + (t1 - t0) * u
    return WS_STATIONS[-1][1], WS_STATIONS[-1][2], WS_STATIONS[-1][3]


def windscreen_ring(
    y: float,
    count: int = 33,
    inflate: float = 0.0,
    flatten_front: bool = False,
) -> list[tuple[float, float, float]]:
    """Smooth elliptical horseshoe arch (starboard +X -> crown +Z -> port -X).

    Real I-16 Type 24 uses a continuous curved acrylic plexiglass windscreen with
    rounded crown and zero octagonal flat-top creases or diagonal front mullions.
    """
    w, sill_z, top_z = interp_windscreen(y)
    w = w + inflate
    top_z = top_z + inflate
    # Smooth elliptical arch (exponent ~2.05 = graceful rounded dome, never boxy!)
    exp = 2.08 if y <= WS_MID_Y else 2.02
    power = 2.0 / exp
    ring = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        c, s = math.cos(theta), math.sin(theta)
        x = w * math.copysign(abs(c) ** power, c)
        z = sill_z + (top_z - sill_z) * (abs(s) ** power)
        ring.append((x, y, z))
    return ring


def windscreen_brow_seam(count: int = 65, inflate: float = 0.0) -> list[tuple[float, float, float]]:
    """Curved upper-front riveted brow join band along the high visor ridge (`y = WS_MID_Y`).

    Sweeps from starboard shoulder of the aft horseshoe hoop (`theta = 20 deg`, `y = WS_AFT_Y`)
    cleanly up along the high front-top ridge (`y = -0.960`, `z = 0.845`) back to port shoulder
    (`theta = 160 deg`, `y = WS_AFT_Y`). Both endpoints land directly on `Inner AftBow`, keeping
    clear sky above the PAK-1 sight with ZERO plexiglass dome bulging above the brow bar.
    """
    pts: list[tuple[float, float, float]] = []
    th0 = math.radians(20.0)
    th1 = math.radians(160.0)
    for i in range(count):
        u = i / (count - 1)
        theta = th0 + (th1 - th0) * u
        # Broad smooth crown along high front-top visor ridge (y = -0.960, z = 0.845!)
        s_fwd = math.sin(math.pi * u) ** 0.72
        y = WS_AFT_Y + (WS_MID_Y - WS_AFT_Y) * s_fwd
        w, sill_z, top_z = interp_windscreen(y)
        w = w + inflate
        top_z = top_z + inflate
        exp = 2.08 if y <= WS_MID_Y else 2.02
        power = 2.0 / exp
        c, s = math.cos(theta), math.sin(theta)
        x = w * math.copysign(abs(c) ** power, c)
        z = sill_z + (top_z - sill_z) * (abs(s) ** power)
        pts.append((x, y, z))
    return pts


def _clean_tube(
    name: str,
    points,
    radius: float,
    collection: bpy.types.Collection,
    mat,
    resolution: int = 1,
) -> bpy.types.Object:
    bpy.ops.object.select_all(action="DESELECT")
    return tube_from_points(name, points, radius, collection, mat, resolution=resolution)


def _open_grid_mesh(
    name: str,
    rings: list[list[tuple[float, float, float]]],
    exterior: bpy.types.Collection,
    mat: bpy.types.Material,
    smooth: bool = True,
) -> bpy.types.Object:
    n_c = len(rings[0])
    verts = [v for r in rings for v in r]
    faces = []
    for i in range(len(rings) - 1):
        for j in range(n_c - 1):
            a = i * n_c + j
            b = (i + 1) * n_c + j
            c = (i + 1) * n_c + j + 1
            d = i * n_c + j + 1
            faces.append((a, b, c, d))
    obj = mesh_object(name, verts, faces, exterior, mat, smooth=smooth, split_angle_deg=55.0)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    ctr = Vector((0.0, -1.05, 0.50))
    flipped = 0
    for f in bm.faces:
        if f.normal.dot(f.calc_center_median() - ctr) < 0.0:
            f.normal_flip()
            flipped += 1
    if flipped:
        bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return obj


# ---------------------------------------------------------------------------
# EXT-01 & EXT-04: Pre-Build Raw Bucket Refinements
# ---------------------------------------------------------------------------

# Exact 9 shutter angles (degrees in XZ plane, 90 = 12 o'clock top) matching mgg8 & M-63 cylinders
SHUTTER_ANGLES_DEG = (90.0, 49.5, 11.5, -31.5, -67.5, -112.5, -148.5, 168.5, 130.5)


def carve_front_cowling_apertures(buckets: dict[str, list[dict]]) -> None:
    """Remove coarse raw `mgg8` front-cowl cap faces so `build_cowl_front_faceplate` replaces them cleanly."""
    if len(buckets["fuselage"]) < 2:
        return
    cowl = buckets["fuselage"][1]
    verts = cowl["verts"]
    kept_faces = []
    for f in cowl["faces"]:
        pts = [verts[i] for i in f]
        cy = sum(p.y for p in pts) / len(pts)
        if cy > 1.375:
            cx = sum(p.x for p in pts) / len(pts)
            cz = sum(p.z for p in pts) / len(pts)
            r = math.hypot(cx, cz)
            if 0.304 <= r <= 0.586:
                continue
        kept_faces.append(f)
    cowl["faces"] = kept_faces
    cowl["nf"] = len(kept_faces)


def build_cowl_front_faceplate(
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> bpy.types.Object:
    """Build razor-sharp 108-sector front cowl faceplate (`airframe` mat, post-decimate) with 9 exact apertures."""
    def _cowl_dome_y(r: float) -> float:
        t = max(0.0, min(1.0, (r - 0.30) / 0.32))
        return 1.486 - 0.088 * (t * t)

    n_ang = 108  # 12 sectors per 40 deg cylinder bay -> 6 open, 6 solid spoke
    radii = (0.294, 0.338, 0.556, 0.602)
    verts = []
    for r in radii:
        yy = _cowl_dome_y(r)
        for j in range(n_ang):
            ang = math.radians(90.0 - 20.0 + j * (360.0 / n_ang))
            verts.append((r * math.cos(ang), yy, r * math.sin(ang)))

    faces = []
    for ri in range(len(radii) - 1):
        for j in range(n_ang):
            jn = (j + 1) % n_ang
            if ri == 1 and 3 <= (j % 12) <= 8:
                continue
            a = ri * n_ang + j
            b = ri * n_ang + jn
            c = (ri + 1) * n_ang + jn
            d = (ri + 1) * n_ang + j
            # Outward normal points +Y (forward)
            faces.append((a, d, c, b))
    return mesh_object("CowlFrontFaceplate", verts, faces, exterior, mats["airframe"], smooth=True, split_angle_deg=55.0)


def clean_cowl_firewall_joint(buckets: dict[str, list[dict]]) -> None:
    """Eliminate coplanar `fus[0]`/`fus[1]` overlap z-fighting & jagged chevron seam at `y ~ 0.36..0.50`.

    Raw `mgg8` `fus[0]` (body, up to y=0.498) and `fus[1]` (cowl barrel, down to y=0.305)
    overlap coplanarly at r=0.672..0.673 with hidden flat internal end-cap disks. We strip
    both internal end-caps, cleanly tuck `fus[0]`'s forward rim 12 mm radially inside the
    rear cowl lip, and gently flare `fus[1]`'s rear edge ring (+4 mm) for an authentic,
    razor-clean circular M-63 cowling-to-fuselage lap joint (FHCAM/MAM).
    """
    if len(buckets["fuselage"]) < 2:
        return

    def _sstep(a: float, b: float, v: float) -> float:
        t = max(0.0, min(1.0, (v - a) / (b - a)))
        return t * t * (3.0 - 2.0 * t)

    # 1. Fuselage body (`fus[0]`): strip hidden internal front cap disk (y > 0.44 or r < 0.56 at y > 0.34),
    # and smoothly tuck outer forward rim (y in [0.30, 0.44]) radially inward -11 mm beneath cowling!
    fus0 = buckets["fuselage"][0]
    v0 = fus0["verts"]
    kept0 = []
    for f in fus0["faces"]:
        pts = [v0[i] for i in f]
        cy = sum(p.y for p in pts) / len(pts)
        cr = sum(math.hypot(p.x, p.z) for p in pts) / len(pts)
        if cy > 0.445 or (cy > 0.34 and cr < 0.58):
            continue
        kept0.append(f)
    fus0["faces"] = kept0
    fus0["nf"] = len(kept0)
    new_v0 = []
    for v in v0:
        x, y, z = v.x, v.y, v.z
        if y > 0.28:
            r = math.hypot(x, z)
            if r > 0.55:
                tuck = 0.012 * _sstep(0.28, 0.40, y)
                s = (r - tuck) / r
                x *= s
                z *= s
        new_v0.append(Vector((x, y, z)))
    fus0["verts"] = new_v0

    # 2. Cowling barrel (`fus[1]`): strip hidden rear end-cap disk (y < 0.360 or r < 0.59 at y < 0.40),
    # and smoothly fair rear cowling lip (y in [0.36, 0.62]) +4 mm proud for a crisp circular overlap!
    fus1 = buckets["fuselage"][1]
    v1 = fus1["verts"]
    kept1 = []
    for f in fus1["faces"]:
        pts = [v1[i] for i in f]
        cy = sum(p.y for p in pts) / len(pts)
        cr = sum(math.hypot(p.x, p.z) for p in pts) / len(pts)
        if cy < 0.360 or (cy < 0.42 and cr < 0.60):
            continue
        kept1.append(f)
    fus1["faces"] = kept1
    fus1["nf"] = len(kept1)
    new_v1 = []
    for v in v1:
        x, y, z = v.x, v.y, v.z
        if 0.34 < y < 0.66:
            r = math.hypot(x, z)
            if r > 0.58:
                flare = 0.0045 * (1.0 - _sstep(0.40, 0.66, y))
                s = (r + flare) / r
                x *= s
                z *= s
        new_v1.append(Vector((x, y, z)))
    fus1["verts"] = new_v1


def fix_wing_root_fillet(buckets: dict[str, list[dict]]) -> None:
    """Tuck the detached Karman wing-root trailing-edge fillet spike (`wing_l/r[2]`) cleanly into `fus[0]`.

    Because `reshape_i16_buckets` lifted and narrowed the rear fuselage belly (`y < -1.10`),
    the un-deformed Karman fillet trailing edge extended back to `y=-1.80` at `|x|=0.66, z=-0.45`,
    hovering in mid-air as a detached sharp fin. We lift, retract aft overhang cleanly, and pull
    inner fillet vertices flush inside the fuselage side flank.
    """
    fus0 = buckets["fuselage"][0]
    fus_bvh = BVHTree.FromPolygons(fus0["verts"], fus0["faces"], all_triangles=False)

    for key, sgn in (("wing_l", -1.0), ("wing_r", +1.0)):
        if len(buckets[key]) < 3:
            continue
        fillet = buckets[key][2]
        new_verts = []
        for v in fillet["verts"]:
            x, y, z = v.x, v.y, v.z
            ax = abs(x)
            # Lift fillet gently as it runs aft/inboard so it matches lifted belly contour
            t_y = max(0.0, min(1.0, (-0.95 - y) / 0.85))
            t_in = max(0.0, min(1.0, (1.15 - ax) / 0.50))
            # Pull excessive aft spike (y < -1.32) forward cleanly to realistic TE junction (y ~ -1.38)
            if y < -1.22:
                over = -1.22 - y
                y = -1.22 - over * 0.34
            # Lift aft fillet edge to follow lifted lower fuselage contour
            z += (0.085 * t_y + 0.030 * t_y * t_y) * (0.35 + 0.65 * t_in)
            # Tuck inboard fillet edge smoothly inside fuselage skin so zero daylight/gap shows
            if ax < 0.88 and y < -0.95:
                hit, _, _, _ = fus_bvh.ray_cast(Vector((sgn * 1.4, y, z + 0.03)), Vector((-sgn, 0.0, 0.0)), 1.5)
                if hit is not None:
                    target_x = abs(hit.x) - 0.015
                    blend = max(0.0, min(1.0, (0.88 - ax) / 0.22)) * max(0.0, min(1.0, (-0.95 - y) / 0.35))
                    ax = ax * (1.0 - blend) + min(ax, target_x) * blend
                    x = sgn * ax
            new_verts.append(Vector((x, y, z)))
        fillet["verts"] = new_verts


# ---------------------------------------------------------------------------
# EXT-01 / EXT-02 / EXT-04 / EXT-05: Cowling, Shutters, Scoops, M-63, Exhausts
# ---------------------------------------------------------------------------


def _aperture_frame_and_shutter(
    idx: int,
    a_deg: float,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> list[bpy.types.Object]:
    """Build crisp rolled inner lip collar + angled cooling shutter vane for one front aperture."""
    out: list[bpy.types.Object] = []
    a_rad = math.radians(a_deg)
    r_in, r_out = 0.338, 0.556
    ha = math.radians(10.0)  # matches exact 6-sector opening (6 * 3.333 deg = 20 deg total!)

    def _cowl_y(r: float) -> float:
        t = max(0.0, min(1.0, (r - 0.30) / 0.32))
        return 1.486 - 0.088 * (t * t)

    # 1. Clean rolled collar lining the exact 9-aperture opening
    pts_rim = [
        (r_in * math.cos(a_rad - ha), _cowl_y(r_in) + 0.001, r_in * math.sin(a_rad - ha)),
        (r_in * math.cos(a_rad), _cowl_y(r_in) + 0.001, r_in * math.sin(a_rad)),
        (r_in * math.cos(a_rad + ha), _cowl_y(r_in) + 0.001, r_in * math.sin(a_rad + ha)),
        (r_out * math.cos(a_rad + ha), _cowl_y(r_out) + 0.001, r_out * math.sin(a_rad + ha)),
        (r_out * math.cos(a_rad), _cowl_y(r_out) + 0.001, r_out * math.sin(a_rad)),
        (r_out * math.cos(a_rad - ha), _cowl_y(r_out) + 0.001, r_out * math.sin(a_rad - ha)),
    ]
    n_p = len(pts_rim)
    rim_verts = list(pts_rim) + [(p[0] * 0.992, p[1] - 0.028, p[2] * 0.992) for p in pts_rim]
    rim_faces = [(i, (i + 1) % n_p, n_p + (i + 1) % n_p, n_p + i) for i in range(n_p)]
    out.append(mesh_object(f"CowlApertureRim_{idx}", rim_verts, rim_faces, exterior, mats["cowl_rim"], smooth=False))

    # 2. Partially-open angled internal cooling shutter vane tucked inside each aperture
    a0 = a_rad + ha * 0.12
    a1 = a_rad + ha * 0.95
    y_front = _cowl_y(0.45) - 0.018
    y_back = y_front - 0.024
    v_sh = [
        (r_in * math.cos(a0), y_back, r_in * math.sin(a0)),
        (r_in * math.cos(a1), y_front, r_in * math.sin(a1)),
        (r_out * math.cos(a1), y_front - 0.012, r_out * math.sin(a1)),
        (r_out * math.cos(a0), y_back - 0.012, r_out * math.sin(a0)),
        (r_in * math.cos(a0), y_back - 0.005, r_in * math.sin(a0)),
        (r_in * math.cos(a1), y_front - 0.005, r_in * math.sin(a1)),
        (r_out * math.cos(a1), y_front - 0.017, r_out * math.sin(a1)),
        (r_out * math.cos(a0), y_back - 0.017, r_out * math.sin(a0)),
    ]
    f_sh = [
        (0, 1, 2, 3), (7, 6, 5, 4),
        (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0),
    ]
    out.append(mesh_object(f"CowlShutterVane_{idx}", v_sh, f_sh, exterior, mats["cowl_shutter_inner"], smooth=False))
    return out


def _teardrop_exhaust_pocket(
    name: str,
    ang_deg: float,
    y_center: float,
    twin: bool,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> list[bpy.types.Object]:
    """Build one flush-faired mid-cowling teardrop recessed exhaust pocket + stubs (EXT-02).

    Positioned on the exact `r = 0.688 m` M-63 cowling barrel (`i16_fh_port_gear_cockpit_door.jpg`,
    `i16_mam_side_right.jpg`) with a sleek raised green teardrop lip surround, crisp matte-black
    recessed oval opening, and hollow heat-oxidized recessed exhaust stub pipe(s).
    """
    out: list[bpy.types.Object] = []
    ang = math.radians(ang_deg)
    rx = math.cos(ang)
    rz = math.sin(ang)
    tx = -rz
    tz = rx
    r_cowl = 0.688

    hw_ang = 0.064 if twin else 0.048
    hl_y = 0.112 if twin else 0.092
    ring_outer = []
    ring_lip = []
    ring_cav = []
    n_seg = 14
    for i in range(n_seg):
        ph = math.tau * i / n_seg
        u_y = math.cos(ph)
        u_t = math.sin(ph) * (1.0 + 0.22 * u_y)
        yy = y_center + u_y * hl_y
        tt = u_t * hw_ang
        # Outer green aerodynamic flange blends flush into cowling skin; inner lip rises 5 mm
        ang_out = ang + (tt * 1.24) / r_cowl
        yy_out = y_center + u_y * hl_y * 1.18
        ang_in = ang + tt / r_cowl
        ring_outer.append(((r_cowl - 0.004) * math.cos(ang_out), yy_out, (r_cowl - 0.004) * math.sin(ang_out)))
        ring_lip.append(((r_cowl + 0.007) * math.cos(ang_in), yy, (r_cowl + 0.007) * math.sin(ang_in)))
        ring_cav.append(((r_cowl + 0.002) * math.cos(ang_in * 0.999 + ang * 0.001), yy, (r_cowl + 0.002) * math.sin(ang_in * 0.999 + ang * 0.001)))

    # Green-painted flush aerodynamic surround collar
    v_col = ring_outer + ring_lip
    f_col = [(i, (i + 1) % n_seg, n_seg + (i + 1) % n_seg, n_seg + i) for i in range(n_seg)]
    out.append(mesh_object(f"{name}_Collar", v_col, f_col, exterior, mats["frame_amt4"], smooth=True))

    # Crisp dark recessed oval cavity plate proud 3 mm on skin so it never Z-fights cowling
    ctr_pt = ((r_cowl + 0.001) * rx, y_center, (r_cowl + 0.001) * rz)
    v_cav = ring_lip + [ctr_pt]
    f_cav = [(n_seg, i, (i + 1) % n_seg) for i in range(n_seg)]
    out.append(mesh_object(f"{name}_Cavity", v_cav, f_cav, exterior, mats["exhaust_bore"], smooth=False))

    # Short aft-angled heat-oxidized hollow exhaust stub(s) nestled right inside the dark pocket
    offsets = ((-0.024, 0.018), (+0.024, -0.020)) if twin else ((0.0, 0.0),)
    for k, (dt, dy) in enumerate(offsets):
        p_in = (
            (r_cowl - 0.026) * rx + dt * tx,
            y_center + dy + 0.036,
            (r_cowl - 0.026) * rz + dt * tz,
        )
        p_out = (
            (r_cowl + 0.014) * rx + dt * tx,
            y_center + dy - 0.026,
            (r_cowl + 0.014) * rz + dt * tz,
        )
        p_bore = (
            (r_cowl + 0.016) * rx + dt * tx,
            y_center + dy - 0.030,
            (r_cowl + 0.016) * rz + dt * tz,
        )
        out.append(cylinder_between(f"{name}_Stub{k}", p_in, p_out, 0.019, exterior, mats["hot_steel"], vertices=8))
        out.append(cylinder_between(f"{name}_Bore{k}", p_out, p_bore, 0.014, exterior, mats["exhaust_bore"], vertices=8))
    return out


def build_cowl_shutters_scoops_and_exhausts(
    buckets: dict[str, list[dict]],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
    build_mesh_obj,
    merge_islands,
) -> list[bpy.types.Object]:
    """Build authentic I-16 Type 24 nose details: 9 open shutter apertures, aluminum clamping strap,
    forward-visible M-63 9-cylinder radial, 12h carb scoop, 6h oil scoop, twin ShKAS nose ports,
    recessed mid-cowling teardrop exhaust pockets, and wheel-bay center keel bulkhead.
    """
    hw_parts: list[bpy.types.Object] = []

    # 1. Bare-metal aluminum cowl clamping strap (bezel[0], y=[1.109, 1.186]) + dark inner shroud (bezel[1])
    if buckets["cowl_bezel"]:
        strap_isls = [i for i in buckets["cowl_bezel"] if i["bbox"][3] < 1.24]
        shroud_isls = [i for i in buckets["cowl_bezel"] if i["bbox"][3] >= 1.24]
        if strap_isls:
            sv, sf = merge_islands(strap_isls)
            hw_parts.append(build_mesh_obj("CowlAluminumStrap", sv, sf, exterior, mats["cowl_strap"], split_angle_deg=44.0))
        if shroud_isls:
            bv, bf = merge_islands(shroud_isls)
            hw_parts.append(build_mesh_obj("CowlInnerShroud", bv, bf, exterior, mats["engine_iron"], split_angle_deg=44.0))

    # 2. 9 Open Front Cowling Shutter Aperture Frames & Partially-Open Metallic Vanes (EXT-01)
    for idx, a_deg in enumerate(SHUTTER_ANGLES_DEG):
        hw_parts.extend(_aperture_frame_and_shutter(idx, a_deg, mats, exterior))

    # 3. Shvetsov M-63 9-Cylinder Radial Engine positioned right behind the 9 open apertures!
    hw_parts.append(cylinder(
        "M63Crankcase", (0.0, 1.28, 0.0), 0.24, 0.34,
        exterior, mats["engine_grey"], axis=(0.0, 1.0, 0.0), vertices=20,
    ))
    hw_parts.append(cylinder(
        "M63RearBaffle", (0.0, 0.96, 0.0), 0.61, 0.03,
        exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=24,
    ))
    ring_pts = [(0.265 * math.cos(math.tau * i / 18), 1.38, 0.265 * math.sin(math.tau * i / 18)) for i in range(19)]
    hw_parts.append(_clean_tube("M63IgnitionRing", ring_pts, 0.011, exterior, mats["hydraulic_brass"], resolution=1))

    for k, a_deg in enumerate(SHUTTER_ANGLES_DEG):
        ang = math.radians(a_deg)
        dx, dz = math.cos(ang), math.sin(ang)
        # Position finned cylinder barrels & light-alloy rocker boxes right behind each aperture!
        p_base = (0.22 * dx, 1.24, 0.22 * dz)
        p_head = (0.48 * dx, 1.24, 0.48 * dz)
        p_rocker = (0.55 * dx, 1.24, 0.55 * dz)
        hw_parts.append(cylinder_between(f"M63Cyl_{k}", p_base, p_head, 0.068, exterior, mats["engine_iron"], vertices=8))
        hw_parts.append(cylinder_between(f"M63Head_{k}", p_head, p_rocker, 0.062, exterior, mats["engine_grey"], vertices=8))
        for rf in (0.33, 0.42):
            hw_parts.append(cylinder(
                f"M63Fin_{k}_{rf:.2f}", (rf * dx, 1.24, rf * dz), 0.078, 0.012,
                exterior, mats["metal_strut"], axis=(dx, 0.0, dz), vertices=8,
            ))
        for off_a in (-0.09, 0.09):
            px, pz = math.cos(ang + off_a), math.sin(ang + off_a)
            hw_parts.append(cylinder_between(
                f"M63Pushrod_{k}_{off_a:+.2f}",
                (0.24 * px, 1.31, 0.24 * pz),
                (0.51 * px, 1.30, 0.51 * pz),
                0.0085, exterior, mats["cowl_strap"], vertices=5,
            ))

    # 4. 12-o'clock Top Oval Carburetor Air Intake Scoop (EXT-01, i16_fh_front_3q_right.jpg)
    carb_rings = [
        [(0.068 * math.cos(a), 1.445, 0.638 + 0.036 * math.sin(a)) for a in (math.tau * i / 14 for i in range(14))],
        [(0.072 * math.cos(a), 1.360, 0.648 + 0.036 * math.sin(a)) for a in (math.tau * i / 14 for i in range(14))],
        [(0.062 * math.cos(a), 1.220, 0.654 + 0.028 * math.sin(a)) for a in (math.tau * i / 14 for i in range(14))],
        [(0.038 * math.cos(a), 1.060, 0.652 + 0.014 * math.sin(a)) for a in (math.tau * i / 14 for i in range(14))],
    ]
    hw_parts.append(loft("CarbIntakeScoop", carb_rings, exterior, mats["frame_amt4"], cap_start=False, cap_end=True, split_angle_deg=45.0))
    hw_parts.append(cylinder(
        "CarbIntakeThroat", (0.0, 1.430, 0.638), 0.048, 0.035,
        exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=12,
    ))

    # 5. 6-o'clock Bottom Rectangular Oil-Cooler Intake Scoop (EXT-01, i16_fh_front_3q_right.jpg)
    oil_rings = [
        [(-0.064, 1.462, -0.605), (0.064, 1.462, -0.605), (0.056, 1.462, -0.688), (-0.056, 1.462, -0.688)],
        [(-0.072, 1.360, -0.610), (0.072, 1.360, -0.610), (0.062, 1.360, -0.694), (-0.062, 1.360, -0.694)],
        [(-0.068, 1.180, -0.620), (0.068, 1.180, -0.620), (0.054, 1.180, -0.682), (-0.054, 1.180, -0.682)],
        [(-0.042, 0.980, -0.635), (0.042, 0.980, -0.635), (0.034, 0.980, -0.665), (-0.034, 0.980, -0.665)],
    ]
    hw_parts.append(loft("LowerOilScoop", oil_rings, exterior, mats["frame_amt4"], cap_start=False, cap_end=True, split_angle_deg=35.0))
    hw_parts.append(box("LowerOilScoopCore", (0.0, 1.448, -0.648), (0.104, 0.030, 0.064), exterior, mats["exhaust_bore"]))

    # 6. Authentic Recessed Mid-Cowling Teardrop Exhaust Pockets (EXT-02 — ZERO hedgehog spikes!)
    # Upper twin-pipe teardrop pocket, mid single-pipe pocket, lower flank & lower cheek ports per side
    for sgn, sfx in ((-1.0, "L"), (+1.0, "R")):
        ang_upper = 44.0 if sgn > 0 else 136.0
        ang_mid = 4.0 if sgn > 0 else 176.0
        ang_low = -36.0 if sgn > 0 else -144.0
        ang_belly = -72.0 if sgn > 0 else -108.0
        hw_parts.extend(_teardrop_exhaust_pocket(f"ExhaustUpper_{sfx}", ang_upper, 0.80, True, mats, exterior))
        hw_parts.extend(_teardrop_exhaust_pocket(f"ExhaustMid_{sfx}", ang_mid, 0.78, False, mats, exterior))
        hw_parts.extend(_teardrop_exhaust_pocket(f"ExhaustLow_{sfx}", ang_low, 0.74, False, mats, exterior))
        hw_parts.extend(_teardrop_exhaust_pocket(f"ExhaustBelly_{sfx}", ang_belly, 0.70, False, mats, exterior))

    # 7. Internal Center-Keel Wheel-Bay Septum (EXT-04: prevents daylight shining across wheel bays!)
    hw_parts.append(box("WheelBayKeelSeptum", (0.0, 0.05, -0.34), (0.024, 1.32, 0.36), exterior, mats["exhaust_bore"]))

    return hw_parts


# ---------------------------------------------------------------------------
# EXT-01 / EXT-06 / EXT-07 / EXT-11: Guns, Pitot, Entry Doors & Nav Lights
# ---------------------------------------------------------------------------


def build_wing_guns_pitot_doors_and_lights(
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
    shvak_muzzle_stbd: tuple[float, float, float],
    shkas_muzzle_stbd: tuple[float, float, float],
) -> list[bpy.types.Object]:
    """Build cleanly faired ShVAK/ShKAS barrels, slender AII-green pitot, exterior entry-door latches & nav lights."""
    extra_hw: list[bpy.types.Object] = []

    for side in (-1.0, 1.0):
        # 20 mm ShVAK wing cannon streamlined fairing + gun barrel + bore (exact aircraft.json muzzle!)
        sx, sy, sz = side * shvak_muzzle_stbd[0], shvak_muzzle_stbd[1], shvak_muzzle_stbd[2]
        fair_rings = [
            [(sx + 0.032 * math.cos(a), sy - 0.34, sz + 0.028 * math.sin(a)) for a in (math.tau * i / 12 for i in range(12))],
            [(sx + 0.028 * math.cos(a), sy - 0.22, sz + 0.025 * math.sin(a)) for a in (math.tau * i / 12 for i in range(12))],
            [(sx + 0.020 * math.cos(a), sy - 0.13, sz + 0.019 * math.sin(a)) for a in (math.tau * i / 12 for i in range(12))],
        ]
        extra_hw.append(loft(f"ShVAKFairing_{side:+.0f}", fair_rings, exterior, mats["frame_amt4"], cap_start=True, cap_end=True, split_angle_deg=45.0))
        extra_hw.append(cylinder_between(
            f"ShVAKBarrel_{side:+.0f}", (sx, sy - 0.15, sz), (sx, sy, sz),
            0.015, exterior, mats["gun_metal"], vertices=12,
        ))
        extra_hw.append(cylinder(
            f"ShVAKBore_{side:+.0f}", (sx, sy + 0.002, sz), 0.010, 0.012,
            exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=10,
        ))

        # 7.62 mm ShKAS upper-cowl streamlined teardrop blast tube flanking 12h carb scoop (EXT-01)
        # Keeps exact aircraft.json muzzle (x=+-0.170, y=1.000, z=0.652) + realistic forward cowling port!
        kx, ky, kz = side * shkas_muzzle_stbd[0], shkas_muzzle_stbd[1], shkas_muzzle_stbd[2]
        tube_rings = [
            [(kx + 0.022 * math.cos(a), 1.395, kz - 0.002 + 0.016 * math.sin(a)) for a in (math.tau * i / 10 for i in range(10))],
            [(kx + 0.026 * math.cos(a), 1.240, kz + 0.004 + 0.020 * math.sin(a)) for a in (math.tau * i / 10 for i in range(10))],
            [(kx + 0.025 * math.cos(a), 1.010, kz + 0.002 + 0.019 * math.sin(a)) for a in (math.tau * i / 10 for i in range(10))],
            [(kx + 0.018 * math.cos(a), 0.720, kz - 0.008 + 0.012 * math.sin(a)) for a in (math.tau * i / 10 for i in range(10))],
        ]
        extra_hw.append(loft(f"ShKASFairing_{side:+.0f}", tube_rings, exterior, mats["frame_amt4"], cap_start=False, cap_end=True, split_angle_deg=45.0))
        extra_hw.append(cylinder(
            f"ShKASPortMouth_{side:+.0f}", (kx, 1.388, kz - 0.002), 0.015, 0.024,
            exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=10,
        ))
        extra_hw.append(cylinder_between(
            f"ShKASBarrel_{side:+.0f}", (kx, ky - 0.14, kz), (kx, ky, kz),
            0.009, exterior, mats["gun_metal"], vertices=8,
        ))

    # Slender tapered starboard wing pitot tube (EXT-07 — replaces oversized bright chrome bat!)
    extra_hw.append(cylinder_between(
        "PitotBase", (2.66, 0.57, -0.355), (2.66, 0.90, -0.355),
        0.0068, exterior, mats["frame_amt4"], vertices=10,
    ))
    extra_hw.append(cylinder_between(
        "PitotTip", (2.66, 0.89, -0.355), (2.66, 1.01, -0.355),
        0.0042, exterior, mats["metal_strut"], vertices=8,
    ))

    # Streamlined teardrop wingtip navigation lights (EXT-11, i16_mam_rear_3q_right.jpg)
    for side, lmat, sfx in ((-1.0, mats["port_lens"], "L"), (+1.0, mats["starboard_lens"], "R")):
        extra_hw.append(cylinder_between(
            f"NavLightBase_{sfx}", (side * 4.465, -0.055, -0.320), (side * 4.486, 0.015, -0.320),
            0.014, exterior, mats["frame_amt4"], vertices=10,
        ))
        extra_hw.append(cylinder(
            f"NavLight{sfx}", (side * 4.492, 0.012, -0.320), 0.013, 0.028,
            exterior, lmat, axis=(0.0, 1.0, 0.0), vertices=10,
        ))

    return extra_hw


# ---------------------------------------------------------------------------
# EXT-03: Authentic Horseshoe Windscreen + Exterior-Only Legacy Coaming/Pilot
# ---------------------------------------------------------------------------


def build_horseshoe_windscreen_and_legacy(
    fus_bvh: BVHTree,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
    empty_fn,
    parent_keep_fn,
) -> list[bpy.types.Object]:
    """Build smooth curved horseshoe riveted windscreen (`Canopy` + `WindscreenFrame`) and
    move ALL exterior-only coaming, headrest cushion & pilot strictly into `CanopyFrameLegacy`
    (so ZERO exterior coaming/headrest leaks into hero cockpit view!).
    """
    count = 65
    ws_ys = [WS_AFT_Y + (WS_FOOT_Y - WS_AFT_Y) * i / 14.0 for i in range(15)]
    ws_rings = [windscreen_ring(y, count=count, inflate=0.0) for y in ws_ys]
    _open_grid_mesh("Canopy", ws_rings, exterior, mats["glass"], smooth=True)

    # Slender riveted satin light-frame horseshoe windscreen (ONE rear hoop + high visor brow join!)
    # Matches i16_mam_windscreen_close.jpg, i16_fhcam_entry_door_headrest.jpg, sim_dcs_i16_pilot_eye_windscreen_gunsight.jpg
    ws_frame_parts = [
        _clean_tube("WindAftArch", windscreen_ring(WS_AFT_Y + 0.002, count=count, inflate=0.003), 0.0072, exterior, mats["ws_frame"], resolution=1),
        _clean_tube("WindBrowSeam", windscreen_brow_seam(count=count, inflate=0.003), 0.0062, exterior, mats["ws_frame"], resolution=1),
        _clean_tube("WindFootArch", windscreen_ring(WS_FOOT_Y + 0.002, count=33, inflate=0.003), 0.0068, exterior, mats["ws_frame"], resolution=1),
    ]
    for side in (-1.0, 1.0):
        idx_s = 0 if side > 0 else (count - 1)
        sill_pts = [windscreen_ring(y, count=count, inflate=0.003)[idx_s] for y in ws_ys[::2]]
        ws_frame_parts.append(_clean_tube(f"WindSillRail_{side:+.0f}", sill_pts, 0.0075, exterior, mats["ws_frame"], resolution=1))
    join_meshes("WindscreenFrame", ws_frame_parts, exterior)

    # Exterior-Only `CanopyFrameLegacy` (HIDDEN automatically by AircraftVisual in hero cockpit view!)
    legacy = empty_fn("CanopyFrameLegacy", (0.0, 0.0, 0.0), exterior)

    # 1. Flush BVH-seated brown leather open-cockpit rim coaming (ZERO floating banana!)
    # Forward arch over panel (y = -1.085) + side lips hugging actual fuselage cutout (z ~ 0.49..0.54)
    fwd_coam_pts = []
    for k in range(17):
        ang = math.pi * k / 16.0
        cx = 0.228 * math.cos(ang)
        cz = 0.538 + 0.056 * math.sin(ang)
        fwd_coam_pts.append((cx, WS_AFT_Y - 0.008, cz))

    side_coam_parts = [
        _clean_tube("ExtFwdLeatherCoaming", fwd_coam_pts, 0.016, exterior, mats["leather"], resolution=1),
    ]
    for side in (-1.0, 1.0):
        pts = []
        for k in range(10):
            cy = WS_AFT_Y - k * (WS_AFT_Y - (-1.49)) / 9.0
            # Sample actual fuselage cutout lip height
            hit, _, _, _ = fus_bvh.ray_cast(Vector((side * 0.255, cy, 0.72)), Vector((0.0, 0.0, -1.0)), 0.45)
            cz = (hit.z + 0.006) if (hit is not None and 0.42 < hit.z < 0.62) else (0.535 - 0.035 * (k / 9.0))
            pts.append((side * 0.238, cy, cz))
        side_coam_parts.append(_clean_tube(f"ExtSideCoaming_{side:+.0f}", pts, 0.015, exterior, mats["leather"], resolution=1))

    # 2. Smoothly rounded brown leather headrest cushion nested INSIDE the headrest fairing (z <= 0.765!)
    hr_rings = [
        [(0.072 * math.cos(a), -1.530 + 0.018 * math.sin(a), 0.560) for a in (math.tau * i / 14 for i in range(14))],
        [(0.078 * math.cos(a), -1.525 + 0.028 * math.sin(a), 0.635) for a in (math.tau * i / 14 for i in range(14))],
        [(0.068 * math.cos(a), -1.535 + 0.028 * math.sin(a), 0.715) for a in (math.tau * i / 14 for i in range(14))],
        [(0.042 * math.cos(a), -1.550 + 0.020 * math.sin(a), 0.762) for a in (math.tau * i / 14 for i in range(14))],
        [(0.015 * math.cos(a), -1.560 + 0.010 * math.sin(a), 0.774) for a in (math.tau * i / 14 for i in range(14))],
    ]
    side_coam_parts.append(loft("ExtHeadrestPad", hr_rings, exterior, mats["leather"], cap_start=True, cap_end=True, split_angle_deg=50.0))

    # 3. Open cockpit tub + PAK-1 + green loop stick + VVS pilot (visible ONLY in exterior views!)
    tub_parts = [
        box("ExtTubFloor", (0.0, -1.24, -0.30), (0.46, 0.80, 0.03), exterior, mats["interior"]),
        box("ExtTubWallL", (-0.255, -1.24, 0.08), (0.025, 0.78, 0.74), exterior, mats["interior"]),
        box("ExtTubWallR", (+0.255, -1.24, 0.08), (0.025, 0.78, 0.74), exterior, mats["interior"]),
        box("ExtTubFront", (0.0, -0.84, 0.14), (0.48, 0.035, 0.80), exterior, mats["interior"]),
        box("ExtTubRear", (0.0, -1.54, 0.18), (0.46, 0.035, 0.80), exterior, mats["interior"]),
        box("ExtInstPanel", (0.0, -0.95, 0.42), (0.40, 0.030, 0.26), exterior, mats["cockpit_dark"]),
        cylinder("ExtPAK1Body", (0.0, -1.01, 0.67), 0.026, 0.085, exterior, mats["cockpit_dark"], axis=(0.0, 0.0, 1.0), vertices=12),
        box("ExtPAK1Glass", (0.0, -1.03, 0.745), (0.068, 0.006, 0.060), exterior, mats["glass"], rotation=(math.radians(-45.0), 0.0, 0.0)),
        cylinder_between("ExtStick", (0.0, -1.12, -0.26), (0.0, -1.14, 0.34), 0.014, exterior, mats["frame_amt4"], vertices=8),
    ]

    # Seated 1941 VVS Pilot (open cockpit: smooth leather shlemofon, goggles, flight jacket)
    py = -1.38
    sz = 0.23
    pilot_parts = [
        loft("ExtPilotTorso", [
            [(0.14 * math.cos(a), py - 0.02 + 0.09 * math.sin(a), sz + 0.02) for a in (math.tau * i / 14 for i in range(14))],
            [(0.16 * math.cos(a), py - 0.02 + 0.10 * math.sin(a), sz + 0.18) for a in (math.tau * i / 14 for i in range(14))],
            [(0.15 * math.cos(a), py - 0.03 + 0.08 * math.sin(a), sz + 0.31) for a in (math.tau * i / 14 for i in range(14))],
            [(0.06 * math.cos(a), py - 0.01 + 0.06 * math.sin(a), sz + 0.36) for a in (math.tau * i / 14 for i in range(14))],
        ], exterior, mats["pilot_tunic"], cap_start=True, cap_end=True, split_angle_deg=50.0),
        cylinder_between("ExtPilotArmL", (-0.15, py - 0.01, sz + 0.26), (-0.19, py + 0.20, sz + 0.14), 0.042, exterior, mats["pilot_tunic"], vertices=10),
        cylinder_between("ExtPilotArmR", (+0.15, py - 0.01, sz + 0.26), (+0.05, py + 0.22, sz + 0.14), 0.042, exterior, mats["pilot_tunic"], vertices=10),
        cylinder("ExtPilotNeck", (0.0, py - 0.01, sz + 0.37), 0.048, 0.065, exterior, mats["pilot_skin"], axis=(0, 0, 1), vertices=12),
        cylinder("ExtPilotFace", (0.0, py + 0.014, sz + 0.445), 0.068, 0.092, exterior, mats["pilot_skin"], axis=(0, 0, 1), vertices=14),
        box("ExtPilotGoggles", (0.0, py + 0.086, sz + 0.472), (0.094, 0.020, 0.030), exterior, mats["cockpit_dark"]),
    ]
    head_rings = [
        [(rx * math.cos(a), py + 0.002 + ry * math.sin(a), sz + dz) for a in (math.tau * i / 14 for i in range(14))]
        for dz, rx, ry in (
            (0.390, 0.056, 0.066),
            (0.445, 0.084, 0.092),
            (0.498, 0.078, 0.086),
            (0.532, 0.038, 0.042),
        )
    ]
    pilot_parts.append(loft("ExtPilotShlemofon", head_rings, exterior, mats["leather"], cap_start=True, cap_end=True, split_angle_deg=50.0))

    legacy_joined = join_meshes("ExtCanopyAndPilot", side_coam_parts + tub_parts + pilot_parts, exterior)
    parent_keep_fn(legacy_joined, legacy)
    return []  # ZERO exterior coaming/headrest stays in ExteriorHardware!
