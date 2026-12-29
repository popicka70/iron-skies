"""Yakovlev Yak-9D (1944 M-105PF) authentic cockpit seat/harness, perforated pedals,
cord-wrapped loop spade stick, rear RSI-4 bay, and port/starboard truss consoles.

Modular helper imported by ``build_yak9_cockpit.py`` (Spec 0152: CKP-04, CKP-05,
CKP-06, CKP-07, CKP-08, CKP-09, CKP-12). Preserves every ``FighterCockpit.cs``
movable control node (`ControlColumn`, `RudderPedalLeft`, `RudderPedalRight`,
`ThrottleLever`, `PropLever`, `MixtureLever`, `ElevatorTrimWheel`,
`RudderTrimWheel`, `FlapLever`).

100% original Iron Skies artwork (Protected, ADR-0015).
"""

from __future__ import annotations

import math


def build_floor_pedals_stick_seat(c, fuse_bvh, tub_wall_x, truss_x, seat_armour_y: float, armour_xz, foot_at) -> None:
    """CKP-04/06/07/08/09: Weathered floorboards, perforated pedals, loop spade stick,
    pleated seat + draped harness, clean sub-deck rear braces & detailed RSI-4 rear bay."""
    from mathutils import Vector
    from aircraft_common import join_meshes

    # 1. Weathered dark A-14/steel floorboards + twin recessed heel troughs (sealing floor cleanly!)
    for fy in (-0.84, -0.58, -0.32, -0.06, 0.18):
        fw = tub_wall_x(fy, -0.015, inset=0.034)
        c.rod("Floor tubular crossbeam", (-fw, fy, -0.018), (fw, fy, -0.018), .011, "tubular", 14)
    c.rod("Floor centre keel tube", (0.0, -0.86, -0.018), (0.0, 0.22, -0.018), .013, "tubular", 16)
    # Matte weathered steel floorboard decking bridging across the lower fuselage keel (no pitch-black void!)
    c.box("Cockpit floorboard deck", (0.0, -0.180, -0.014), (.480, .860, .012), "frame", .003)

    for side in (-1, 1):
        c.box("Heel trough base", (side * .128, -.035, .000), (.124, .480, .014), "paint", .003)
        for wall_s in (-1, 1):
            c.box("Heel trough lip", (side * .128 + wall_s * .058, -.035, .014), (.008, .465, .020), "paint", .002)
        for i in range(4):
            c.box("Tread serration", (side * .128 + (i - 1.5) * .024, -.035, .008), (.0045, .460, .004), "steel", .001)

    # 2. CKP-08: Authentic Perforated Cast-Alloy Rudder Pedals with Curved Leather Toe Straps!
    for side in (-1, 1):
        px = side * 0.128
        ped_parts = [
            c.strip("Rudder hanger arm L", (px - .034, .180, .240), (px - .034, .158, .042), .010, .011, "steel"),
            c.strip("Rudder hanger arm R", (px + .034, .180, .240), (px + .034, .158, .042), .010, .011, "steel"),
            c.rod("Rudder pedal axle", (px - .044, .154, .085), (px + .044, .154, .085), .007, "steel", 12),
            # Rounded cast-alloy pedal perimeter frame with central lightening holes & anti-slip ribs
            c.box("Rudder foot plate", (px, .148, .085), (.082, .012, .096), "alloy", .006, smooth=True),
            c.box("Rudder foot rim top", (px, .144, .128), (.076, .014, .014), "steel", .004),
            c.box("Rudder foot rim bot", (px, .144, .042), (.076, .014, .014), "steel", .004),
            c.rod("Rudder push rod", (px, .158, .105), (px, .235, .105), .0075, "steel", 12),
            # Curved brown leather toe retention strap looping over the pedal face
            c.tube("Pedal toe stirrup", [
                (px - .040, .148, .112), (px - .034, .116, .118),
                (px, .108, .122),
                (px + .034, .116, .118), (px + .040, .148, .112),
            ], .0062, "leather", 4),
        ]
        # Three distinct cast-metal lightening holes + 2 horizontal anti-slip grip treads
        for hz in (.060, .085, .110):
            ped_parts.append(c.disk("Pedal lightening hole", (px, .141, hz), .0095, .006, "black", 14, (0, 1, 0)))
        for sx in (-.024, .024):
            ped_parts.append(c.box("Pedal grip rib", (px + sx, .141, .085), (.006, .005, .072), "steel", .001))
        c.animated_specs.append(("RudderPedalLeft" if side < 0 else "RudderPedalRight", ped_parts, (px, .180, .240), None))

    # Overhead rudder crossbar anchored cleanly to sidewalls
    join_meshes("Rudder crossbar assembly", [
        c.rod("Rudder overhead crossbar", (-tub_wall_x(0.180, 0.240, inset=0.032), .180, .240),
              (tub_wall_x(0.180, 0.240, inset=0.032), .180, .240), .0125, "tubular", 16),
        c.rod("Rudder adjuster spindle", (0.0, .180, -.018), (0.0, .180, .244), .010, "steel", 14),
    ], c.group)

    # 3. CKP-04: Authentic Wartime Yak-9 Cord-Wrapped Loop Spade Control Column + Canvas Dust Boot!
    #    Pleated canvas/leather dust boot seated solidly into floor ring & floorboard deck
    boot_rings = []
    for k, (bz, rx, ry) in enumerate((
        (-.014, .064, .068), (.006, .054, .058), (.024, .046, .050),
        (.042, .036, .038), (.058, .028, .030), (.072, .021, .022),
    )):
        pleat = 1.0 + (0.07 if k % 2 == 1 else -0.04)
        boot_rings.append([
            (rx * pleat * math.cos(math.tau * i / 18), -.210 + ry * pleat * math.sin(math.tau * i / 18), bz)
            for i in range(19)
        ])
    c.skin("Control column dust boot", boot_rings, "leather", thickness=0.003, smooth=True)
    c.box("Control column floor ring", (0.0, -.210, -.005), (.138, .142, .016), "paint", .004)

    # Sculpted Yak-9D cord-wrapped trapezoidal/oval loop spade grip (continuous closed tube, zero twist!)
    grip_y, grip_z0 = -0.158, 0.340
    loop_pts = []
    n_lp = 28
    for i in range(n_lp + 1):
        a = math.tau * i / n_lp
        # Rounded trapezoid/oval loop: wider at mid-upper hands (37 mm half-w), tapered cleanly to neck at bottom
        ca, sa = math.cos(a), math.sin(a)
        u_w = 0.036 * (0.86 + 0.16 * max(-0.5, sa))
        lx = u_w * math.copysign(abs(ca) ** 0.82, ca)
        lz = grip_z0 + 0.056 + 0.056 * math.copysign(abs(sa) ** 0.84, sa)
        ly = grip_y - 0.010 * sa
        loop_pts.append((lx, ly, lz))

    col_parts = [
        c.tube("Control column shaft", [
            (0.0, -.210, .020), (0.0, -.198, .120), (0.0, -.174, .235), (0.0, -.160, .338),
        ], .0145, "frame", 4),
        c.disk("Stick neck collar", (0.0, -.159, .342), .019, .018, "black", 18, (0, 0, 1)),
        # Cord-wrapped continuous loop spade grip
        c.tube("Yak stick handle", loop_pts, .0105, "rubber", 4),
        # Upper cast firing hub mounted cleanly at crown of spade loop (z = 0.452)
        c.box("Stick firing hub", (0.0, grip_y - .010, .454), (.042, .024, .020), "black", .004),
        # ShVAK 20 mm cannon button (red), UBS 12.7 mm MG trigger (steel) & hinged safety flip-guard
        c.disk("ShVAK cannon trigger", (-.010, grip_y - .022, .456), .0055, .009, "red", 12, (0, 1, 0)),
        c.disk("UBS MG trigger", (+.010, grip_y - .022, .456), .0055, .009, "alloy", 12, (0, 1, 0)),
        c.box("Stick trigger safety", (-.010, grip_y - .025, .467), (.014, .008, .006), "steel", .001),
        # Perforated vertical front pneumatic brake lever inside the forward face of the spade loop!
        c.strip("Brake lever blade", (0.0, grip_y + .018, .426), (0.0, grip_y + .024, .362), .012, .0045, "steel"),
        c.rod("Brake lever hinge", (-.010, grip_y + .012, .432), (.010, grip_y + .012, .432), .0045, "steel", 10),
        c.rod("Brake lever link", (0.0, grip_y + .020, .360), (0.0, grip_y + .004, .348), .0038, "steel", 8),
    ]
    for bz in (.376, .394, .412):
        col_parts.append(c.disk("Brake lever hole", (0.0, grip_y + .022, bz), .0032, .006, "black", 8, (0, 1, 0)))
    c.animated_specs.append(("ControlColumn", col_parts, (0.0, -.210, .020), None))

    # 4. CKP-06/07/09: 8 mm Seat Back Armour, Sub-Deck Rear Braces (ZERO spikes!),
    #    Sub-Shoulder Guide Rails (ZERO bright pegs!), Pressed Bucket Seat, Vertically-Pleated
    #    Leather Backrest, Contoured Headrest & Naturally Draped 4-Point Canvas Harness!
    y_arm = seat_armour_y
    c.plate("Seat back armour", armour_xz, y_arm, .012, "paint", .003)
    for side in (-1, 1):
        # CKP-07: Rear brace welded directly from Seat back armour to aft KhMA truss post (z=0.415,
        # strictly BELOW Aft radio equipment deck z~0.510 -> ZERO spikes AND 0 mm floating!)
        c.rod("Seat armour rear brace", (side * .182, y_arm, .448),
              (side * truss_x(-0.88, 0.415), -0.880, .415), .010, "tubular", 12)
        c.strip("Seat armour side gusset", (side * .200, y_arm + .006, .340),
                (side * tub_wall_x(y_arm + .006, .340, inset=0.020), y_arm + .006, .340), .018, .016, "paint")
        # CKP-06: Seat guide rail terminates strictly at z=0.445 (BELOW shoulder height z=0.520 -> ZERO bright pegs!)
        c.rod("Seat guide rail", (side * .172, y_arm + .026, -.018), (side * .172, y_arm + .026, .445), .009, "tubular", 14)

    # Contoured stitched dark leather headrest bolster on top of seat armour (NO sharp rectangular brick!)
    hr_parts = [
        c.disk("Rear armour headrest core", (0.0, y_arm + .018, .534), .028, .175, "leather", 22, (1, 0, 0)),
        c.knob_sculpted("Rear armour headrest L", -.088, y_arm + .018, .534, .022, .027, .027, "leather"),
        c.knob_sculpted("Rear armour headrest R", +.088, y_arm + .018, .534, .022, .027, .027, "leather"),
        c.box("Headrest mount plate", (0.0, y_arm - .002, .532), (.190, .012, .042), "paint", .003),
    ]
    join_meshes("Rear armour headrest pad", hr_parts, c.group)

    # Pressed A-14 aluminum bucket seat pan with rolled upturned side flanges & contoured seat cushion
    c.box("Seat pan", (0.0, -.475, .102), (.372, .328, .044), "paint", .018)
    c.box("Seat cushion", (0.0, -.468, .138), (.316, .272, .042), "leather", .016, smooth=True)
    c.box("Seat back", (0.0, -.628, .325), (.346, .036, .378), "paint", .014, (.11, 0, 0))
    # Vertically-pleated stitched dark leather backrest cushion (5 sculpted vertical bolster pleats!)
    pleat_parts = []
    for i in range(5):
        px_p = -0.118 + i * 0.059
        pleat_parts.append(c.box(
            f"Seat leather pleat {i}",
            (px_p, -.604, .324), (.054, .024, .348), "leather", .010, (.11, 0, 0), smooth=True,
        ))
    join_meshes("Seat pleated backrest", pleat_parts, c.group)

    for side in (-1, 1):
        c.box("Seat side lip", (side * .174, -.470, .162), (.028, .295, .092), "paint", .012)
        c.box("Harness slot bracket", (side * .072, y_arm + .004, .456), (.048, .022, .022), "steel", .003)
        # CKP-09: Naturally draped 4-point olive-tan webbing hugging FRONT face of pleated backrest (0 clipping!)
        web_pts = [
            (side * .072, y_arm + .012, .458),
            (side * .076, -.632, .498),
            (side * .080, -.592, .498),
            (side * .084, -.576, .452),
            (side * .086, -.570, .385),
            (side * .084, -.564, .315),
            (side * .076, -.554, .240),
            (side * .058, -.532, .178),
            (side * .038, -.482, .165),
            (side * .018, -.438, .163),
        ]
        c.skin(
            "VVS shoulder harness",
            [[(x - .017, y, z), (x, y + .002, z + .002), (x + .017, y, z)] for x, y, z in web_pts],
            "webbing", .0035, smooth=True,
        )
        # Draped lap belt halves meeting central quick-release buckle cleanly
        lap_pts = [
            (side * .158, -.500, .168),
            (side * .128, -.472, .172),
            (side * .078, -.448, .168),
            (side * .022, -.434, .164),
        ]
        c.skin(
            "VVS lap harness",
            [[(x, y - .016, z), (x, y, z + .002), (x, y + .016, z)] for x, y, z in lap_pts],
            "webbing", .0035, smooth=True,
        )
    c.disk("Harness buckle", (0.0, -.432, .164), .024, .012, "steel", 18, (0, 0, 1))
    c.disk("Harness buckle latch", (0.0, -.432, .172), .012, .006, "alloy", 14, (0, 0, 1))

    # 5. CKP-07: Detailed RSI-4 Receiver, Transmitter & Shock-Mount Frame on Rear Radio Deck!
    z_rsi = foot_at(-1.055)[1] - 0.008
    z_bat = foot_at(-1.215)[1] - 0.008
    rsi_parts = [
        # Shock-mounted steel tray
        c.box("RSI-4 shock tray", (0.0, -1.075, z_rsi + .006), (.265, .175, .012), "steel", .002),
        # Port RSI-4A receiver box + tuning dial & connector sockets
        c.box("RSI-4 receiver body", (-.062, -1.065, z_rsi + .050), (.136, .148, .078), "paint", .005),
        c.box("RSI-4 receiver bezel", (-.062, -0.990, z_rsi + .050), (.114, .008, .060), "black", .002),
        c.disk("RSI-4 receiver dial", (-.084, -0.984, z_rsi + .056), .017, .008, "alloy", 16, (0, 1, 0)),
        c.disk("RSI-4 receiver knob", (-.034, -0.984, z_rsi + .046), .010, .012, "bakelite_brown", 14, (0, 1, 0)),
        # Starboard RSI-3/4 transmitter chassis + cooling louvre top & antenna feed insulator
        c.box("RSI-4 transmitter body", (+.078, -1.080, z_rsi + .044), (.106, .132, .066), "frame", .005),
        c.box("RSI-4 transmitter bezel", (+.078, -1.012, z_rsi + .044), (.084, .008, .048), "black", .002),
        c.disk("RSI-4 antenna insulator", (+.078, -1.090, z_rsi + .084), .009, .016, "bakelite_brown", 12, (0, 0, 1)),
        # Aft RU-11AM dynamotor / battery box with braided interconnect harness
        c.box("Rear battery box", (0.0, -1.215, z_bat + .024), (.155, .084, .044), "black", .004),
        c.tube("RSI-4 interconnect cable", [
            (-.050, -1.140, z_rsi + .032), (0.0, -1.175, z_rsi + .022), (.065, -1.146, z_rsi + .032),
        ], .0055, "rubber", 3),
    ]
    join_meshes("RSI-4 radio chassis", rsi_parts, c.group)


def build_sidewall_controls(c, ext: dict, fuselage_outer_x) -> None:
    """CKP-05/06: Authentic 1944 Yak-9D port & starboard controls mounted directly to KhMA truss.

    Port (-X): Forward spoked ElevatorTrimWheel (#22), slender sloped Yak-9 engine quadrant
               (yellow ThrottleLever #43, PropLever #42, blue MixtureLever #45, supercharger #41,
               red fire shutoff #40), aft FlapLever (#49), upper-port electrical switches (#36),
               and aft 5-cartridge flare rack (#51).
    Starboard (+X): Forward large brass/yellow spoked Oil Radiator wheel (#31), mid-lower angled
               steel rail with green spoked Water Radiator wheel, red emergency gear valve (#58),
               black Fuel Primer pump (#74), plus mid-aft RPK tuning crank (#66), PRD/PRM switch
               box (#64), and aft RPK unit (#65).
    """
    from aircraft_common import join_meshes

    fuse_bvh = ext["fuselage_bvh"]

    def wall_x(side: int, y: float, z: float) -> float:
        ox = fuselage_outer_x(y, max(0.0, min(0.48, z)), fuse_bvh)
        return side * min(0.352, ox - 0.036)

    # ==================== PORT SIDEWALL (-X, 1947 Manual p.140 & IL-2 Left Console) ====================
    # 1. Forward-Left Large Spoked Elevator Trim Wheel (#22) beside lower-left panel!
    tx, ty, tz = -0.286, -0.055, 0.258
    c.box("Trim gearbox", (tx, ty, tz), (.046, .092, .062), "paint", .005)
    c.rod("Trim gearbox wall mount", (tx, ty, tz), (wall_x(-1, ty, tz), ty, tz), .009, "tubular", 10)
    c.placard_side("Trim", tx + .026, ty, tz + .046, .068, .018, normal_x=1.0)
    wr = 0.054
    wx = tx + 0.032
    r_pts = [(wx, ty + wr * math.cos(math.tau * i / 26), tz + wr * math.sin(math.tau * i / 26)) for i in range(27)]
    w_parts = [
        c.tube("Trim wheel rim", r_pts, .0065, "black", 2),
        c.rod("Trim wheel axle", (tx, ty, tz), (wx + .008, ty, tz), .0085, "steel", 12),
    ]
    for k in range(4):
        a = math.tau * k / 4.0
        w_parts.append(c.rod("Trim wheel spoke", (wx, ty, tz),
                             (wx, ty + wr * math.cos(a), tz + wr * math.sin(a)), .0036, "steel", 8))
    c.animated_specs.append(("ElevatorTrimWheel", w_parts, (wx, ty, tz), None))

    # Compact secondary RudderTrimWheel coaxially aft on lower port truss (keeps FighterCockpit.cs node live)
    rty, rtz, rtr = -0.165, 0.205, 0.028
    rtx = -0.278
    c.box("Rudder trim bracket", (rtx - .022, rty, rtz), (.038, .042, .036), "paint", .004)
    c.rod("Rudder trim wall mount", (rtx - .020, rty, rtz), (wall_x(-1, rty, rtz) - .020, rty, rtz), .008, "tubular", 10)
    rt_pts = [(rtx, rty + rtr * math.cos(math.tau * i / 20), rtz + rtr * math.sin(math.tau * i / 20)) for i in range(21)]
    rt_parts = [
        c.tube("Rudder trim rim", rt_pts, .0050, "steel", 2),
        c.rod("Rudder trim axle", (rtx - .030, rty, rtz), (rtx + .006, rty, rtz), .0065, "steel", 10),
    ]
    c.animated_specs.append(("RudderTrimWheel", rt_parts, (rtx, rty, rtz), None))

    # 2. Slender Sloped Yak-9 Engine Quadrant (yellow throttle #43, prop #42, blue mixture #45,
    #    supercharger #41 & red fire shutoff #40) — NO oversized Western 3-slot black brick!
    qx, qy, qz = -0.292, -0.245, 0.348
    quad_parts = [
        # Slender sloped cast-metal quadrant rail mounted cleanly onto port upper longeron
        c.box("Port quadrant rail", (qx, qy, qz), (.046, .205, .042), "paint", .004, (.12, 0, 0)),
        c.box("Port quadrant slot plate", (qx + .004, qy, qz + .022), (.040, .178, .008), "steel", .0015, (.12, 0, 0)),
        c.rod("Quadrant wall mount fwd", (qx, qy + .075, qz), (wall_x(-1, qy + .075, qz), qy + .075, qz), .008, "tubular", 10),
        c.rod("Quadrant wall mount aft", (qx, qy - .075, qz), (wall_x(-1, qy - .075, qz), qy - .075, qz), .008, "tubular", 10),
        c.disk("Quadrant friction wheel", (qx + .028, qy, qz), .015, .009, "bakelite_brown", 16, (1, 0, 0)),
        # 2-speed supercharger lever (#41) at forward end of quadrant rail
        c.strip("Supercharger lever", (qx + .012, qy + .082, qz + .012), (qx + .024, qy + .104, qz + .074), .0055, .0055, "steel"),
        c.knob_sculpted("Supercharger knob", qx + .025, qy + .106, qz + .078, .008, .008, .008, "black"),
        # Red emergency fire-shutoff cock lever (#40) tucked below forward quadrant
        c.strip("Fire shutoff lever", (qx + .014, qy + .072, qz - .022), (qx + .034, qy + .088, qz - .052), .005, .005, "steel"),
        c.knob_sculpted("Fire shutoff knob", qx + .036, qy + .090, qz - .055, .008, .008, .008, "red"),
    ]
    join_meshes("Port throttle quadrant", quad_parts, c.group)
    c.placard_side("Power", qx + .026, qy - .005, qz - .030, .078, .019, normal_x=1.0)

    # Authentic Yak-9 color-coded levers: YELLOW throttle grip, grey/yellow prop, BLUE mixture!
    for lx, ly_piv, ly_tip, lz_tip, gmat, lname, aname in (
        (qx + .014, qy + .030, qy + .062, qz + .102, "yellow", "Throttle", "ThrottleLever"),
        (qx + .000, qy - .008, qy + .012, qz + .088, "yellow", "PropPitch", "PropLever"),
        (qx - .014, qy - .046, qy - .034, qz + .078, "blue", "Mixture", "MixtureLever"),
    ):
        arm_parts = [c.tube(
            f"{lname} lever arm",
            [(lx, ly_piv, qz), (lx, ly_piv + .006, qz + .048), (lx, ly_tip, lz_tip)],
            .0048, "steel", 3,
        )]
        if lname == "Throttle":
            # Authentic Yak-9 yellow horizontal grip handle + red R/T button!
            arm_parts.append(c.rod("Throttle grip", (lx - .014, ly_tip, lz_tip), (lx + .026, ly_tip, lz_tip), .0105, "yellow", 18))
            arm_parts.append(c.disk("Throttle R/T button", (lx + .028, ly_tip, lz_tip), .0050, .005, "red", 12, (1, 0, 0)))
        else:
            arm_parts.append(c.knob_sculpted(f"{lname} knob", lx, ly_tip, lz_tip, .0085, .0095, .0085, gmat))
        c.animated_specs.append((aname, arm_parts, (lx, ly_piv, qz), None))

    # 3. Aft Port Flap Pneumatic Valve Lever (#49) + Pneumatic Supply Lines (#52/#53)!
    fx, fy, fz = -0.288, -0.455, 0.305
    c.box("Flap pneumatic valve box", (fx, fy, fz), (.042, .078, .054), "paint", .004)
    c.rod("Flap valve wall mount", (fx, fy, fz), (wall_x(-1, fy, fz), fy, fz), .008, "tubular", 10)
    c.placard_side("Flaps", fx + .024, fy, fz + .038, .058, .017, normal_x=1.0)
    flap_arm = [
        c.strip("FlapLever arm", (fx + .018, fy, fz), (fx + .044, fy + .016, fz + .056), .0055, .0055, "steel"),
        c.knob_sculpted("FlapLever knob", fx + .046, fy + .018, fz + .060, .0085, .0085, .0085, "alloy"),
    ]
    c.animated_specs.append(("FlapLever", flap_arm, (fx + .018, fy, fz), None))

    # 4. Upper-Port Electrical Switch Panel (#36, ЭЛЕКТРОЩИТОК)
    ex, ey, ez = -0.296, -0.445, 0.422
    c.box("Electrical switch box", (ex, ey, ez), (.044, .136, .058), "black", .004)
    c.rod("Electrical wall mount", (ex, ey, ez), (wall_x(-1, ey, ez), ey, ez), .008, "tubular", 10)
    c.placard_side("Electrical", ex + .024, ey, ez + .016, .076, .018, normal_x=1.0)
    for i in range(4):
        sy_s = ey + .042 - i * .028
        c.disk("Switch nut", (ex + .024, sy_s, ez - .012), .0048, .004, "steel", 12, (1, 0, 0))
        c.rod("Switch toggle", (ex + .025, sy_s, ez - .012), (ex + .039, sy_s, ez - .005), .0022, "red" if i == 0 else "alloy", 10)

    # 5. Aft Port 5-Cartridge Signal Flare Rack (#51) anchored solidly to sidewall & upper longeron
    rk_x, rk_y, rk_z = -0.292, -0.585, 0.355
    rack_parts = [
        c.box("Flare rack frame", (rk_x, rk_y, rk_z), (.032, .132, .064), "paint", .003),
        c.rod("Flare rack mount", (rk_x, rk_y, rk_z), (wall_x(-1, rk_y, rk_z) - .028, rk_y, rk_z), .008, "tubular", 10),
        c.rod("Flare rack upper strap", (rk_x, rk_y, rk_z + .028), (-0.308, rk_y, 0.415), .007, "paint", 10),
    ]
    for i in range(5):
        cy_f = rk_y - .048 + i * .024
        rack_parts.append(c.disk("Flare cartridge tube", (rk_x + .010, cy_f, rk_z), .0095, .058, "alloy", 12, (0, 0, 1)))
        cap_m = "red" if i in (0, 3) else ("green" if i in (1, 4) else "ink")
        rack_parts.append(c.disk("Flare cartridge cap", (rk_x + .010, cy_f, rk_z + .031), .0095, .005, cap_m, 12, (0, 0, 1)))
    join_meshes("Port signal flare rack", rack_parts, c.group)

    # ==================== STARBOARD SIDEWALL (+X, 1947 Manual p.140 & IL-2 Right Console) ====================
    # 1. Forward-Right Large Brass/Yellow Spoked Oil Radiator Handwheel (#31)!
    orx, ory, orz = 0.286, -0.055, 0.258
    c.box("Oil radiator gearbox", (orx, ory, orz), (.046, .088, .062), "paint", .005)
    c.rod("Oil radiator mount", (orx, ory, orz), (wall_x(1, ory, orz), ory, orz), .009, "tubular", 10)
    c.placard_side("RadiatorOil", orx - .026, ory, orz + .046, .072, .018, normal_x=-1.0)
    owr, owx = 0.054, orx - 0.032
    ow_pts = [(owx, ory + owr * math.cos(math.tau * i / 26), orz + owr * math.sin(math.tau * i / 26)) for i in range(27)]
    ow_parts = [
        c.tube("Oil radiator wheel rim", ow_pts, .0065, "brass", 2),
        c.rod("Oil radiator axle", (orx, ory, orz), (owx - .008, ory, orz), .0085, "steel", 12),
    ]
    for k in range(4):
        a = math.tau * k / 4.0
        ow_parts.append(c.rod("Oil radiator spoke", (owx, ory, orz),
                              (owx, ory + owr * math.cos(a), orz + owr * math.sin(a)), .0036, "brass", 8))
    join_meshes("Oil radiator wheel", ow_parts, c.group)

    # 2. Mid-Lower Starboard Angled Steel Support Rail with Green Spoked Water Radiator Wheel!
    wrx, wry, wrz = 0.290, -0.240, 0.242
    c.rod("Starboard angled control rail", (0.295, -0.04, 0.205), (0.295, -0.44, 0.305), .009, "tubular", 12)
    c.box("Water radiator gearbox", (wrx, wry, wrz), (.044, .084, .056), "paint", .005)
    c.rod("Water radiator mount", (wrx, wry, wrz), (wall_x(1, wry, wrz), wry, wrz), .008, "tubular", 10)
    c.placard_side("RadiatorWater", wrx - .025, wry, wrz + .044, .072, .018, normal_x=-1.0)
    wwr, wwx = 0.048, wrx - 0.030
    ww_pts = [(wwx, wry + wwr * math.cos(math.tau * i / 24), wrz + wwr * math.sin(math.tau * i / 24)) for i in range(25)]
    ww_parts = [
        c.tube("Water radiator wheel rim", ww_pts, .0062, "green", 2),
        c.rod("Water radiator axle", (wrx, wry, wrz), (wwx - .008, wry, wrz), .008, "steel", 12),
    ]
    for k in range(4):
        a = math.tau * k / 4.0
        ww_parts.append(c.rod("Water radiator spoke", (wwx, wry, wrz),
                              (wwx, wry + wwr * math.cos(a), wrz + wwr * math.sin(a)), .0034, "steel", 8))
    join_meshes("Water radiator wheel", ww_parts, c.group)

    # 3. Black Fuel Primer Hand Pump (#74) mounted cleanly on lower-forward starboard truss!
    prx, pry, prz = 0.278, -0.155, 0.145
    primer_parts = [
        c.disk("Primer pump barrel", (prx, pry, prz), .015, .086, "black", 16, (0, 0, 1)),
        c.rod("Primer pump mount", (prx, pry, prz), (wall_x(1, pry, prz), pry, prz), .008, "tubular", 10),
        c.rod("Primer plunger rod", (prx, pry, prz + .040), (prx, pry, prz + .064), .0055, "steel", 10),
        c.box("Primer T-handle", (prx - .002, pry, prz + .068), (.014, .056, .012), "black", .003),
    ]
    join_meshes("Fuel primer pump", primer_parts, c.group)

    # 4. Red Emergency Undercarriage Valve (#58) on mid-starboard rail
    emx, emy, emz = 0.286, -0.355, 0.292
    em_parts = [
        c.box("Emergency gear valve body", (emx, emy, emz), (.036, .054, .048), "steel", .003),
        c.rod("Emergency valve mount", (emx, emy, emz), (wall_x(1, emy, emz), emy, emz), .007, "tubular", 10),
        c.strip("Emergency valve arm", (emx - .016, emy, emz), (emx - .036, emy + .012, emz + .044), .0055, .0055, "red"),
        c.box("Emergency valve T-bar", (emx - .038, emy + .014, emz + .048), (.014, .040, .011), "red", .003),
    ]
    join_meshes("Emergency gear valve", em_parts, c.group)

    # 5. Mid-Aft Starboard Truss Radio Group: RPK Tuning Crank (#66), PRD/PRM Switch Box (#64) & Aft RPK Unit (#65)
    rpk_x, rpk_y, rpk_z = 0.294, -0.390, 0.392
    rpk_crank = [
        c.box("RPK crank gearbox", (rpk_x, rpk_y, rpk_z), (.038, .056, .052), "black", .004),
        c.rod("RPK crank mount", (rpk_x, rpk_y, rpk_z), (wall_x(1, rpk_y, rpk_z), rpk_y, rpk_z), .007, "tubular", 10),
        c.rod("RPK crank shaft", (rpk_x - .018, rpk_y, rpk_z), (rpk_x - .036, rpk_y, rpk_z), .005, "steel", 10),
        c.strip("RPK crank arm", (rpk_x - .036, rpk_y, rpk_z), (rpk_x - .036, rpk_y + .028, rpk_z + .014), .005, .005, "alloy"),
        c.rod("RPK crank handle", (rpk_x - .036, rpk_y + .028, rpk_z + .014), (rpk_x - .054, rpk_y + .028, rpk_z + .014), .0055, "bakelite_brown", 12),
    ]
    join_meshes("RPK tuning crank", rpk_crank, c.group)

    swx, swy, swz = 0.294, -0.482, 0.412
    c.box("PRD/PRM switch box", (swx, swy, swz), (.042, .086, .054), "black", .004)
    c.rod("PRD/PRM wall mount", (swx, swy, swz), (wall_x(1, swy, swz), swy, swz), .007, "tubular", 10)
    c.placard_side("RadioMode", swx - .024, swy, swz + .014, .056, .016, normal_x=-1.0)
    c.disk("PRD/PRM switch collar", (swx - .023, swy, swz - .012), .009, .008, "steel", 14, (1, 0, 0))
    c.rod("PRD/PRM toggle", (swx - .026, swy, swz - .012), (swx - .040, swy + .006, swz - .006), .0028, "alloy", 10)

    ax, ay, az = 0.292, -0.578, 0.352
    join_meshes("Aft RPK control unit", [
        c.box("RPK aft unit body", (ax, ay, az), (.048, .102, .068), "black", .005),
        c.rod("RPK aft mount", (ax, ay, az), (wall_x(1, ay, az), ay, az), .008, "tubular", 10),
        c.disk("RPK aft tuning knob", (ax - .026, ay + .022, az - .008), .010, .010, "bakelite_brown", 14, (1, 0, 0)),
        c.disk("RPK aft volume knob", (ax - .026, ay - .022, az - .008), .0085, .008, "black", 14, (1, 0, 0)),
    ], c.group)
