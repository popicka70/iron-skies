"""Authentic Polikarpov I-16 Type 24 floor tunnel, pedals, oval-loop stick, aluminum seat & side controls.

Modularized out of `build_i16_cockpit.py` (Spec 0149) to obey the 1200-line file-size ratchet.
100% original geometry (Protected ADR-0015).

Covers:
  - CKP-06: Iconic olive-green I-16 oval-loop/spade `ControlColumn` with tapered tubular shaft,
    rectangular weapon trigger housing, twin forward steel gun triggers, red safety latch, and
    front pneumatic wheel-brake lever.
  - CKP-07: Tubular A-14 steel fuselage longerons & welded diagonal truss structure along both
    interior walls (eliminating flat tabletop console shelves, 6 table legs & fake wooden tubes).
  - CKP-08: Starboard tubular-truss olive-green manual cable landing-gear winch gearbox
    (`ЛЕБЕДКА ШАССИ` + `GearLever` folding crank + top red ratchet pawl), taut multi-strand steel
    retraction cables over twin forward cast cable pulleys, aft manual flap crank wheel, upper
    shutter quadrant, and sky-blue KPA-3 oxygen regulator + clamped 4 L aft oxygen bottle.
  - CKP-09: Port tubular-truss slender steel M-63 triple quadrant (`ThrottleLever`, `PropLever`,
    `MixtureLever`) with warm brown bakelite spherical knobs & steel push-pull rods, spoked
    `ElevatorTrimWheel`, mechanical `FlapLever`, and aft signal flare pistol + cartridge rack.
  - CKP-10: Signature raised olive-green riveted central control-stick floor tunnel + horizontal
    crossbar carrying rounded metal stirrup `RudderPedalLeft`/`RudderPedalRight` with arched steel
    toe loops and draped dark-brown leather straps.
  - CKP-11: Bare riveted duralumin parachute-well bucket seat (`Фиг. 125`) with side height-rail
    beams, curved smooth 8.5 mm armored steel backrest (zero protruding silver hex bolts), contoured
    brown stitched leather lumbar & headrest cushions, and naturally draped flat canvas harness.
"""

from __future__ import annotations

import math

from build_bf109_cockpit import cable_loom, knurled_handwheel


def _ribbon_strap(c, name: str, pts, half_w: float, thick: float, mat_key: str):
    """Build a flat, naturally draped canvas webbing strap resting cleanly on seat surfaces."""
    from mathutils import Vector

    vecs = [Vector(p) for p in pts]
    verts = []
    n = len(vecs)
    for i, p in enumerate(vecs):
        if i == 0:
            t = (vecs[1] - vecs[0]).normalized()
        elif i == n - 1:
            t = (vecs[-1] - vecs[-2]).normalized()
        else:
            t = (vecs[i + 1] - vecs[i - 1]).normalized()
        # Strap width mostly along X; thickness normal to surface
        side_v = Vector((1.0, 0.0, 0.0))
        side_v = side_v - t * side_v.dot(t)
        if side_v.length_squared < 1e-4:
            side_v = Vector((0.0, 1.0, 0.0))
            side_v = side_v - t * side_v.dot(t)
        side_v.normalize()
        nrm = t.cross(side_v).normalized()
        if nrm.y < -0.1 and nrm.z < -0.1:
            nrm = -nrm
        verts.append(tuple(p - side_v * half_w))
        verts.append(tuple(p + side_v * half_w))
        verts.append(tuple(p + side_v * half_w + nrm * thick))
        verts.append(tuple(p - side_v * half_w + nrm * thick))
    faces = []
    for i in range(n - 1):
        b = 4 * i
        for j in range(4):
            jn = (j + 1) % 4
            faces.append((b + j, b + jn, b + 4 + jn, b + 4 + j))
    faces.append((3, 2, 1, 0))
    b_end = 4 * (n - 1)
    faces.append((b_end, b_end + 1, b_end + 2, b_end + 3))
    return c.mesh(name, verts, faces, mat_key, smooth=True, split_deg=45.0)


def build_floor_pedals_stick_and_seat(c, ext: dict, clamp_fn, outer_x_fn) -> None:
    """Build olive-green floor tunnel, stirrup pedals, oval-loop stick & Фиг. 125 aluminum seat."""
    fuse_bvh = ext["fuselage_bvh"]
    hull_bvh = ext["hull_bvh"]

    # =========================================================================
    # 1. A-14 LOWER FLOOR PAN + ICONIC RAISED OLIVE-GREEN RIVETED FLOOR TUNNEL
    # =========================================================================
    floor_rings = []
    for y in [-1.620 + i * (-0.735 - (-1.620)) / 20 for i in range(21)]:
        w = min(0.32, max(0.22, outer_x_fn(y, -0.222, fuse_bvh) - 0.026))
        floor_rings.append([(-w, y, -0.222), (0.0, y, -0.226), (w, y, -0.222)])
    c.skin("Cockpit floor pan", floor_rings, "floor", thickness=0.008, smooth=False)

    # Raised wide flat-topped olive-green central control-stick floor tunnel (i16_airworthy34_full_interior.jpg)
    c.box("Olive floor tunnel deck", (0.0, -1.165, -0.172), (.226, .660, .062), "olive", .006)
    for tx in (-.104, -.042, .042, .104):
        c.box("Floor tunnel bead channel", (tx, -1.165, -0.139), (.012, .635, .007), "olive", .0015)
    for ry in (-1.45, -1.32, -1.19, -1.06, -0.93):
        for rx in (-.108, .108):
            c.rivet("Tunnel deck rivet", (rx, ry, -0.140), (0, 0, 1), .0022, "zinc")
    # Forward transverse floor cross-frame & rudder crossbar support pedestal (stands solidly on floor & tunnel!)
    c.box("Rudder crossbar bracket", (0.0, -0.865, -0.160), (.056, .048, .128), "olive", .003)
    c.rod("Rudder horizontal crossbar", (-0.215, -0.868, -0.106), (0.215, -0.868, -0.106), .010, "olive", 16)

    # =========================================================================
    # 2. STIRRUP RUDDER PEDALS (`RudderPedalLeft` / `RudderPedalRight`, CKP-10)
    # =========================================================================
    for side in (-1, 1):
        px = side * 0.132
        pname = "RudderPedalLeft" if side < 0 else "RudderPedalRight"
        pedal_parts = [
            # Pivot collar & twin side arms rising from horizontal crossbar
            c.disk("Rudder crossbar collar", (px, -0.868, -0.106), .015, .048, "olive", 14, (1, 0, 0)),
            c.rod("Rudder stirrup arm L", (px - .034, -0.868, -0.106), (px - .034, -0.876, -0.025), .0065, "olive", 10),
            c.rod("Rudder stirrup arm R", (px + .034, -0.868, -0.106), (px + .034, -0.876, -0.025), .0065, "olive", 10),
            # Rounded stamped metal stirrup footplate
            c.box("VVS cast rudder pedal", (px, -0.878, -0.048), (.084, .012, .062), "olive", .006),
            # Signature arched upper steel toe stirrup loop
            c.tube("Rudder steel toe loop", [
                (px - .038, -0.876, -0.020),
                (px - .034, -0.880, 0.014),
                (px, -0.882, 0.026),
                (px + .034, -0.880, 0.014),
                (px + .038, -0.876, -0.020),
            ], .0048, "steel", 4),
            # Draped dark-brown leather heel/toe strap
            c.tube("Rudder pedal toe strap", [
                (px - .040, -0.880, -0.068),
                (px - .036, -0.908, -0.056),
                (px, -0.916, -0.048),
                (px + .036, -0.908, -0.056),
                (px + .040, -0.880, -0.068),
            ], .0058, "leather", 3),
        ]
        for rz in (-0.068, -0.048, -0.028):
            pedal_parts.append(c.box("Pedal tread rib", (px, -0.885, rz), (.066, .004, .006), "steel", .001))
        c.animated_specs.append((pname, pedal_parts, (px, -0.868, -0.106), None))

    # =========================================================================
    # 3. ICONIC OLIVE-GREEN OVAL-LOOP I-16 CONTROL STICK (`ControlColumn`, CKP-06)
    # =========================================================================
    # Sleek leather/rubber gimbal gaiter boot seated flush on olive-green floor tunnel
    boot_rings = []
    n_rad = 20
    for i in range(11):
        t = i / 10.0
        z = -0.152 + t * 0.078
        cy_r = -1.115 - t * 0.012
        base_r = 0.042 * (1.0 - t) + 0.018 * t
        pleat = 0.0045 * math.sin(t * math.pi * 5.0) * math.sin(t * math.pi)
        rr = max(0.015, base_r + pleat)
        boot_rings.append([
            (rr * math.cos(math.tau * j / n_rad), cy_r + rr * math.sin(math.tau * j / n_rad), z)
            for j in range(n_rad)
        ])
    c.skin("Control column bellows boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True)

    # Tapered olive-green column + rectangular trigger box + iconic oval spade/loop grip!
    loop_pts = []
    n_lp = 24
    # Smooth closed oval loop centered at (-0.004, -1.192, 0.236), tilted gently aft
    for k in range(n_lp + 1):
        ang = math.tau * k / n_lp
        lx = -0.004 + 0.042 * math.sin(ang)
        # Slightly fuller shoulders near top of loop like real I-16 spade handle
        lz_rel = -0.048 * math.cos(ang)
        if lz_rel > 0:
            lx = -0.004 + 0.045 * math.sin(ang)
        ly = -1.188 - 0.014 * (lz_rel / 0.048)
        lz = 0.238 + lz_rel
        loop_pts.append((lx, ly, lz))

    col_parts = [
        c.tube("I-16 control column shaft", [
            (0.0, -1.115, -0.165),
            (0.0, -1.132, -0.065),
            (-0.002, -1.156, 0.045),
            (-0.004, -1.178, 0.148),
        ], .0145, "olive", 4),
        # Rectangular olive-green upper firing-mechanism housing right below the loop
        c.box("I-16 stick grip body", (-0.004, -1.182, 0.174), (.038, .036, .062), "olive", .005, (math.radians(10), 0, 0)),
        # Iconic olive-green oval loop / spade handle
        c.tube("I-16 oval loop grip", loop_pts, .0105, "olive", 4),
        # Twin brushed-steel forward gun triggers (ShVAK + ShKAS) & red safety flip guard
        c.box("ShVAK cannon trigger", (-0.014, -1.164, 0.208), (.011, .016, .022), "steel", .002),
        c.box("ShKAS MG trigger", (0.006, -1.164, 0.208), (.011, .016, .022), "steel", .002),
        c.box("Trigger safety flap", (-0.004, -1.172, 0.222), (.024, .014, .009), "red", .002),
        # Front curved aluminum wheel-brake squeeze lever
        c.strip("Wheel brake lever", (-0.004, -1.158, 0.194), (-0.004, -1.148, 0.132), .007, .011, "alloy"),
        c.rod("Brake link rod", (-0.004, -1.164, 0.138), (-0.004, -1.144, -0.020), .0024, "steel", 8),
    ]
    c.animated_specs.append(("ControlColumn", col_parts, (0.0, -1.115, -0.165), None))

    # =========================================================================
    # 4. BARE RIVETED ALUMINUM PARACHUTE-WELL BUCKET SEAT (Фиг. 125, CKP-11)
    # =========================================================================
    # Deep recessed bare-aluminum parachute pan + rolled cheek walls + height rails!
    c.box("Pilot seat base frame", (0.0, -1.402, -0.166), (.348, .310, .024), "alloy", .006)
    c.box("Seat front lip roll", (0.0, -1.250, -0.138), (.348, .022, .052), "alloy", .008)
    for sx in (-.172, .172):
        # Curved bare-aluminum bucket cheek walls
        c.box("Seat side cheek wall", (sx, -1.405, -0.072), (.012, .305, .178), "alloy", .004)
        # Side height-adjustment rail beam (Фиг. 125 left duralumin / right steel notched sector)
        c.box("Seat height rail", (sx + (0.012 if sx > 0 else -0.012), -1.415, -0.168), (.016, .340, .036), "steel" if sx > 0 else "alloy", .003)
        c.rod("Seat rear leg", (sx, -1.515, -0.220), (sx, -1.480, -0.155), .009, "steel", 12)
        c.rod("Seat front leg", (sx, -1.295, -0.220), (sx, -1.310, -0.155), .009, "steel", 12)
    # Right-side seat height-adjustment lever handle (Фиг. 125 item 3)
    c.rod("Seat height lever", (0.188, -1.460, -0.152), (0.194, -1.360, -0.075), .0055, "steel", 10)
    c.knob_sculpted("Seat height knob", 0.194, -1.356, -0.070, .009, .009, .009, "black")
    # Dark canvas/rubberized anti-slip parachute pan insert inside well
    c.box("Pilot seat cushion", (0.0, -1.392, -0.138), (.316, .275, .028), "black", .008, smooth=True)

    # Riveted bare-aluminum lower seat backrest shell reclined naturally (+8 deg aft toward armour!)
    c.box("Seat aluminum backrest", (0.0, -1.536, 0.105), (.338, .016, .405), "alloy", .005, (math.radians(8), 0, 0))
    # Contoured brown stitched leather lower lumbar back pad seated cleanly on backrest front face
    c.box("Seat leather back pad", (0.0, -1.519, 0.125), (.286, .024, .310), "leather", .011, (math.radians(8), 0, 0), smooth=True)

    # Smooth curved 8.5 mm Soviet Type 24 armoured steel backrest & rounded headrest shield (ZERO protruding bolts!)
    armour_pts = [(-.200, 0.150), (.200, 0.150), (.172, 0.435)]
    for k_a in range(11):
        th_a = math.pi * k_a / 10.0  # 0 (+X) -> pi/2 (top) -> pi (-X)
        armour_pts.append((0.148 * math.cos(th_a), 0.565 + 0.152 * math.sin(th_a)))
    armour_pts.append((-.172, 0.435))
    c.plate("Rear 8.5mm armour plate", armour_pts, -1.578, .014, "olive", .004)
    for sx in (-.125, .125):
        c.rod("Rear armour tie brace", (sx, -1.578, 0.34), (sx, -1.645, 0.30), .009, "frame", 12)
        c.box("Harness anchor lug", (sx, -1.570, 0.365), (.014, .018, .024), "steel", .002)
    # Bolted steel shoulder-harness anchor crossbar on rear armour plate (ZERO floating strap ends!)
    c.rod("Harness anchor crossbar", (-0.128, -1.564, 0.365), (0.128, -1.564, 0.365), .0065, "steel", 12)

    # Sculpted rounded stitched chestnut-brown leather headrest cushion nestled smoothly inside headrest arch
    c.knob_sculpted("Leather headrest bolster", 0.0, -1.546, 0.632, .086, .034, .068, "leather")
    c.box("Headrest backing plate", (0.0, -1.568, 0.632), (.135, .016, .078), "olive", .004)

    # Naturally draped FLAT 4-point tan canvas webbing harness anchored around steel crossbar &
    # passing smoothly OVER the top rim of the aluminum backrest (ZERO piercing through seat metal!)
    for sx in (-.095, .095):
        _ribbon_strap(c, "Shoulder harness strap", [
            (sx * 0.78, -1.562, 0.366),
            (sx * 0.80, -1.552, 0.340),
            (sx * 0.84, -1.536, 0.314),
            (sx * 0.88, -1.514, 0.240),
            (sx * 0.92, -1.496, 0.120),
            (sx * 0.84, -1.472, -0.020),
            (sx * 0.56, -1.425, -0.112),
            (sx * 0.26, -1.392, -0.118),
        ], half_w=0.017, thick=0.0045, mat_key="webbing")
        _ribbon_strap(c, "Lap harness belt", [
            (sx * 1.65, -1.430, -0.115),
            (sx * 1.20, -1.402, -0.116),
            (sx * 0.65, -1.388, -0.117),
            (sx * 0.24, -1.382, -0.117),
        ], half_w=0.018, thick=0.0045, mat_key="webbing")
    c.disk("Harness quick-release box", (0.0, -1.382, -0.114), .024, .010, "steel", 24, (0, 0, 1))
    c.disk("Harness release cap", (0.0, -1.382, -0.107), .014, .006, "alloy", 18, (0, 0, 1))

    # =========================================================================
    # 5. TUBULAR A-14 STEEL FUSELAGE LONGERONS & WELDED TRUSS (CKP-07)
    # Replaces fake flat tabletop console shelves & 6 table legs!
    # =========================================================================
    truss_ys = (-1.62, -1.46, -1.28, -1.10, -0.92, -0.75)
    for side in (-1, 1):
        sname = "Port" if side < 0 else "Starboard"
        # Three longitudinal steel longeron tubes following fuselage curve
        long_pts: dict[str, list[tuple[float, float, float]]] = {}
        for lname, lz in (("lower", -0.155), ("mid", 0.145), ("upper", 0.345)):
            pts = []
            for ty in truss_ys:
                ox = outer_x_fn(ty, lz, fuse_bvh)
                px = min(ox - 0.030, 0.325)
                if lz >= 0.30:
                    px = min(px, 0.285)
                pts.append(clamp_fn(side * max(0.20, px), ty, lz, hull_bvh, margin=0.022))
            long_pts[lname] = pts
            c.tube(f"{sname} {lname} longeron", pts, .0085, "frame", 3)

        # Diagonal welded tubular truss struts connecting lower -> mid -> upper longerons
        for k in range(len(truss_ys) - 1):
            p_lo0, p_lo1 = long_pts["lower"][k], long_pts["lower"][k + 1]
            p_md0, p_md1 = long_pts["mid"][k], long_pts["mid"][k + 1]
            p_up0, p_up1 = long_pts["upper"][k], long_pts["upper"][k + 1]
            # Vertical post at station k
            c.rod(f"{sname} truss post {k}", p_lo0, p_md0, .0068, "frame", 10)
            c.rod(f"{sname} upper truss post {k}", p_md0, p_up0, .0062, "frame", 10)
            # Alternating welded diagonal brace
            if k % 2 == 0:
                c.rod(f"{sname} truss diag {k}", p_lo0, p_md1, .0058, "frame", 10)
            else:
                c.rod(f"{sname} truss diag {k}", p_md0, p_lo1, .0058, "frame", 10)
            if k in (1, 3):
                c.rod(f"{sname} upper diag {k}", p_md0, p_up1, .0052, "frame", 10)


def build_consoles(c, ext: dict, clamp_fn, outer_x_fn) -> None:
    """Build authentic tubular-truss port controls & starboard gear winch + KPA-3 oxygen (CKP-08/09)."""
    # =========================================================================
    # PORT TUBULAR-TRUSS WALL (CKP-09):
    # 1. Slender steel M-63 Triple Quadrant (`ThrottleLever`, `PropLever`, `MixtureLever`)
    # 2. Spoked Pitch Trim Handwheel (`ElevatorTrimWheel`)
    # 3. Mechanical Flap Sector & Lever (`FlapLever`)
    # 4. Aft Signal Flare Pistol & 4-Cartridge Rack + Neatly Clipped Wire Looms
    # =========================================================================

    # 1. Slender Steel Triple Quadrant clamped directly to port upper-mid truss (`x = -0.258, y = -1.10`)
    qx, qy, qz = -0.258, -1.105, 0.218
    c.box("M-63 quadrant housing", (qx - .012, qy, qz), (.024, .148, .062), "steel", .004)
    # Curved notched steel sector arcs
    for q_off in (-0.016, 0.0, 0.016):
        c.disk("Quadrant steel sector", (qx + q_off, qy, qz + .008), .056, .004, "steel", 20, (1, 0, 0))
    # Twin horizontal mounting clamps into port longerons
    c.rod("Quadrant rear clamp", (qx - .022, qy - .055, qz - .022), (-0.295, qy - .055, 0.148), .006, "frame", 10)
    c.rod("Quadrant fwd clamp", (qx - .022, qy + .055, qz - .022), (-0.295, qy + .055, 0.148), .006, "frame", 10)

    # Throttle (`ГАЗ`, inboard, longest slender arm + warm brown bakelite sphere knob)
    throttle_parts = [
        c.rod("Throttle lever arm", (qx + .018, qy, qz + .008), (qx + .022, qy + .032, qz + .108), .0045, "steel", 12),
        c.knob_sculpted("Throttle ball knob", qx + .026, qy + .034, qz + .118, .0135, .0135, .0135, "bakelite_brown"),
    ]
    c.animated_specs.append(("ThrottleLever", throttle_parts, (qx + .018, qy, qz + .008), None))

    # Prop Pitch (`ШАГ`, middle lever + medium brown bakelite knob)
    prop_parts = [
        c.rod("AV-1 prop lever arm", (qx, qy, qz + .008), (qx + .002, qy + .004, qz + .096), .0040, "steel", 12),
        c.knob_sculpted("AV-1 prop knob", qx + .004, qy + .004, qz + .104, .0110, .0110, .0110, "bakelite_brown"),
    ]
    c.animated_specs.append(("PropLever", prop_parts, (qx, qy, qz + .008), None))

    # Altitude Corrector / Mixture (`ВЫС.КОРР.`, outboard lever + slightly smaller red-brown knob)
    mixture_parts = [
        c.rod("Altitude corrector arm", (qx - .016, qy, qz + .008), (qx - .014, qy - .026, qz + .088), .0038, "steel", 12),
        c.knob_sculpted("Altitude corrector red knob", qx - .012, qy - .028, qz + .096, .0102, .0102, .0102, "oxide"),
    ]
    c.animated_specs.append(("MixtureLever", mixture_parts, (qx - .016, qy, qz + .008), None))

    c.disk("Quadrant friction lock", (qx + .028, qy, qz + .008), .013, .009, "black", 16, (1, 0, 0))
    # Authentic steel push-pull control rods anchored inside quadrant housing and running into firewall
    for r_i, (rx_o, rz_o) in enumerate(((qx + .004, qz - .014), (qx - .006, qz - .020), (qx - .014, qz - .026))):
        c.rod(f"Engine push-pull rod {r_i + 1}", (rx_o, qy, rz_o), (rx_o + .012, -0.718, rz_o - .024), .0028, "steel", 8)

    # 2. Spoked Pitch Trim Handwheel (`ElevatorTrimWheel`) clamped solidly onto port mid-longeron & wall
    tx, ty, tz = -0.254, -1.295, 0.168
    c.box("Trim wheel mount block", (tx - .026, ty, tz), (.046, .064, .048), "frame", .004)
    c.rod("Trim mount truss clamp", (tx - .028, ty, tz), (-0.296, ty, 0.146), .007, "frame", 10)
    before_etw = set(c.group.objects)
    knurled_handwheel(
        c, "ElevatorTrimWheel", (tx + .004, ty, tz), (1, 0, 0),
        .048, .0068, "black", teeth=36, spokes=4, spoke_mat="steel", hub_r=.011, hub_len=.010,
    )
    # Small brown bakelite turning peg on trim wheel rim (i16_airworthy34_full_interior.jpg)
    c.knob_sculpted("Trim wheel turning knob", tx + .018, ty + .034, tz + .024, .009, .009, .009, "bakelite_brown")
    etw_parts = [o for o in c.group.objects if o not in before_etw]
    c.animated_specs.append(("ElevatorTrimWheel", etw_parts, (tx + .004, ty, tz), None))

    # 3. Mechanical Flap Sector & Lever (`FlapLever`) mounted aft on port longeron
    fx, fy, fz = -0.268, -1.415, 0.178
    c.box("Flap sector quadrant", (fx - .012, fy, fz), (.024, .076, .044), "frame", .004)
    flap_parts = [
        c.disk("Flap pivot boss", (fx + .004, fy, fz + .008), .010, .010, "steel", 16, (1, 0, 0)),
        c.rod("Flap selector arm", (fx + .006, fy, fz + .008), (fx + .014, fy + .026, fz + .072), .0042, "steel", 12),
        c.knob_sculpted("Flap yellow ball grip", fx + .016, fy + .028, fz + .078, .010, .010, .010, "bakelite_brown"),
    ]
    c.animated_specs.append(("FlapLever", flap_parts, (fx + .006, fy, fz + .008), None))

    # 4. Aft Port Signal Flare Pistol Holster & 4-Cartridge Rack (authentic VVS fighter fitting)
    c.box("Flare rack bracket", (-0.278, -1.475, -0.015), (.022, .128, .062), "frame", .003)
    for k_f in range(4):
        fy_c = -1.430 - k_f * 0.028
        c.disk("Flare cartridge body", (-0.262, fy_c, -0.012), .009, .052, "red" if k_f < 2 else "green", 12, (0, 0, 1))
        c.disk("Flare brass rim", (-0.262, fy_c, 0.015), .010, .006, "brass", 12, (0, 0, 1))

    # =========================================================================
    # STARBOARD TUBULAR-TRUSS WALL (CKP-08):
    # 1. Iconic Olive-Green Vertical Manual Cable Landing-Gear Winch (`GearLever`)
    # 2. Taut Multi-Strand Steel Retraction Cables over Twin Forward Cast Pulleys
    # 3. Aft Manual Flap Handwheel Box + High-Forward Shutter Quadrant
    # 4. Sky-Blue KPA-3 Oxygen Regulator (`КИСЛОРОД`) + Clamped 4 L Aft O2 Bottle
    # =========================================================================

    # 1. Large Vertical Olive-Green Manual Cable Undercarriage Winch (`ЛЕБЕДКА ШАССИ`)
    wx, wy, wz = 0.258, -1.215, 0.095
    # Clamped vertically onto starboard lower/mid steel longerons (zero tabletop shelf!)
    c.box("Gear winch mounting plate", (wx + .022, wy, wz), (.020, .178, .175), "olive", .005)
    # Semicircular stamped olive-green gearbox drum housing (`i16_airworthy34_full_interior.jpg`)
    c.disk("Gear winch cable drum", (wx + .002, wy, wz + .006), .068, .036, "olive", 28, (1, 0, 0))
    c.disk("Gear winch side flange", (wx - .016, wy, wz + .006), .060, .008, "olive", 28, (1, 0, 0))
    c.disk("Gear winch ratchet wheel", (wx - .024, wy, wz + .006), .044, .010, "steel", 24, (1, 0, 0))
    # Top red spring ratchet pawl lever (`ВЫПУСК / ПОДЪЕМ`)
    c.box("Gear ratchet lock lever", (wx - .010, wy + .038, wz + .078), (.016, .048, .018), "red", .003, (math.radians(18), 0, 0))
    c.placard_side("GearWinchLbl", wx - .002, wy, wz + .108, 0.094, 0.022, side=1)

    # Animated folding crank arm + turned wooden/black turning grip (`GearLever`, famous 44 turns!)
    gear_crank_parts = [
        c.disk("Gear crank hub", (wx - .030, wy, wz + .006), .016, .014, "steel", 18, (1, 0, 0)),
        c.strip("Gear crank steel arm", (wx - .034, wy, wz + .006), (wx - .038, wy + .072, wz + .056), .014, .009, "steel"),
        c.rod("Gear crank handle spindle", (wx - .038, wy + .072, wz + .056), (wx - .094, wy + .072, wz + .056), .0055, "steel", 12),
        c.disk("Gear crank grip sleeve", (wx - .068, wy + .072, wz + .056), .0125, .048, "black", 18, (1, 0, 0)),
        c.knob_sculpted("Gear crank grip cap", wx - .094, wy + .072, wz + .056, .012, .012, .012, "black"),
    ]
    c.animated_specs.append(("GearLever", gear_crank_parts, (wx - .030, wy, wz + .006), None))

    # 2. Taut Multi-Strand Steel Retraction Cables running forward over Twin Cast Pulley Sheaves!
    pulley_x, pulley_y, pulley_z = 0.210, -0.965, -0.055
    c.box("Cable pulley bracket", (pulley_x + .018, pulley_y, pulley_z), (.042, .056, .052), "frame", .004)
    for py_off in (-0.016, 0.016):
        c.disk("Gear cable pulley", (pulley_x, pulley_y + py_off, pulley_z), .024, .009, "steel", 20, (1, 0, 0))
    for k_c, z_src in enumerate((wz - .038, wz - .018, wz + .012, wz + .034)):
        c.rod(
            f"Gear steel cable {k_c + 1}",
            (wx - .004, wy + .056, z_src),
            (pulley_x - .004 + (k_c % 2) * .008, pulley_y, pulley_z + .016 - k_c * .008),
            .0022, "steel", 8,
        )
        # Continuing cable dive into center-wing floor pulley box
        c.rod(
            f"Gear cable drop {k_c + 1}",
            (pulley_x - .004 + (k_c % 2) * .008, pulley_y, pulley_z - .012),
            (pulley_x - .012, -0.820, -0.175),
            .0022, "steel", 8,
        )

    # 3. Aft Manual Flap Crank Drum (`i16_airworthy34_full_interior.jpg` bottom-right corner)
    c.disk("Aft flap crank drum", (0.258, -1.355, 0.005), .040, .024, "olive", 22, (1, 0, 0))
    c.disk("Aft flap crank rim", (0.242, -1.355, 0.005), .034, .006, "steel", 20, (1, 0, 0))
    c.rod("Aft flap cable", (0.250, -1.335, 0.028), (0.245, -1.240, -0.140), .0020, "steel", 8)

    # High-forward Starboard Cowl Shutter & Oil-Cooler Lever Quadrant (`i16_airworthy34_full_interior.jpg`)
    sh_x, sh_y, sh_z = 0.246, -1.035, 0.265
    c.box("Cowl shutter bracket", (sh_x + .016, sh_y, sh_z), (.024, .092, .054), "olive", .004)
    for k_s, y_o in enumerate((-0.018, 0.018)):
        c.disk("Shutter quadrant disc", (sh_x - .004 + k_s * .008, sh_y + y_o, sh_z), .034, .004, "steel", 18, (1, 0, 0))
        c.rod("Shutter lever arm", (sh_x - .006 + k_s * .008, sh_y + y_o, sh_z), (sh_x - .028, sh_y + y_o - .020, sh_z - .048), .0038, "steel", 10)
        c.knob_sculpted("Shutter lever knob", sh_x - .030, sh_y + y_o - .022, sh_z - .052, .010, .010, .010, "bakelite_brown")
    # Small black spherical emergency release pull-knob on upper starboard wall (`i16_airworthy34_full_interior.jpg`)
    c.rod("Starboard release stem", (0.282, -1.165, 0.262), (0.252, -1.165, 0.262), .0038, "steel", 10)
    c.knob_sculpted("Starboard release knob", 0.248, -1.165, 0.262, .012, .012, .012, "black")

    # 4. Sky-Blue Soviet KPA-3 Oxygen Regulator (`КИСЛОРОД`) + Clamped 4 L Aft Oxygen Bottle (`Фиг. 125` text!)
    # High-forward right of panel: KPA-3 twin-gauge regulator block
    ox_x, ox_y, ox_z = 0.246, -1.035, 0.142
    c.box("KPA-3 oxygen regulator", (ox_x + .012, ox_y, ox_z), (.042, .086, .064), "o2_blue", .006)
    c.disk("KPA-3 pressure dial bezel", (ox_x - .011, ox_y - .018, ox_z + .008), .017, .008, "black", 18, (1, 0, 0))
    c.disk("KPA-3 flow dial bezel", (ox_x - .011, ox_y + .020, ox_z + .008), .017, .008, "black", 18, (1, 0, 0))
    c.disk("KPA-3 valve handwheel", (ox_x - .014, ox_y, ox_z - .026), .012, .010, "black", 16, (1, 0, 0))
    # Sky-blue copper oxygen line running aft along starboard wall to 4 L compressed O2 bottle
    c.tube("Oxygen supply pipe", [
        (ox_x + .008, ox_y - .038, ox_z - .012),
        (0.268, -1.160, 0.012),
        (0.258, -1.320, -0.048),
        (0.246, -1.375, -0.068),
    ], .0042, "o2_blue", 3)
    # 4-liter sky-blue cylindrical compressed oxygen bottle clamped aft right of seat (`Фиг. 125` text!)
    c.rod("4L oxygen bottle body", (0.244, -1.555, -0.102), (0.244, -1.385, -0.072), .036, "o2_blue", 20)
    c.knob_sculpted("4L oxygen bottle dome", 0.244, -1.385, -0.072, .036, .026, .036, "o2_blue")
    c.disk("4L oxygen bottle valve", (0.244, -1.356, -0.066), .012, .018, "brass", 14, (0, 1, 0))
    for cy_b in (-1.505, -1.420):
        c.disk("O2 bottle clamp strap", (0.244, cy_b, -0.094 + (cy_b + 1.555) * 0.17), .0385, .012, "steel", 20, (0, 1, 0))

    # Tidy cloth-wrapped wiring looms clipped cleanly along lower port & starboard walls
    for side in (-1, 1):
        cable_loom(
            c, f"{'Port' if side < 0 else 'Starboard'} wall loom",
            [(side * .268, -1.54, -0.155), (side * .268, -1.30, -0.155), (side * .268, -1.06, -0.155), (side * .262, -0.84, -0.150)],
            strands=3, r=.0020,
        )
