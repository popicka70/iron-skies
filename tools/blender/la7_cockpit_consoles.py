"""Authentic Lavochkin La-7 sidewalls, controls, wooden floor, R-1 stick, seat & RSI-4 radio bay (Spec 0146).

Replaces the invented flat horizontal tabletop shelves and fake 12-breaker panel with
authentic sidewall-mounted La-7 assemblies directly matching 1945 Oborongiz Фиг. 145/117/82-83,
Monino White 27 photos (`la7_monino_rear_canopy_radio.jpg`), and spatial references:
- Padded leather/canvas coaming bolsters along both cockpit sills + exposed canopy jettison cables & springs.
- Port wall:
    * Upper-forward cast Flap Valve housing (`ЗАКРЫЛКИ`, live `FlapLever`).
    * Lower-forward angled pneumatic gauge & gear-selector panel (Air/Brake/Hydraulic dials + live `GearLever`).
    * Cylindrical-drum ASh-82FN Throttle/VISh-105V Prop/Cutoff quadrant (`ThrottleLever`, `PropLever`, `MixtureLever`).
    * Aft 2-speed supercharger & oil-cooler flap quadrant (Фиг. 117) + twin spoked Elevator/Rudder trim wheels.
- Starboard wall:
    * Red-handled Emergency Canopy Jettison lever (`АВАРИЙНЫЙ СБРАСЫВАТЕЛЬ ФОНАРЯ`) + diagonal sill linkage.
    * Prominent bright red tubular fire-extinguisher piping + red shutoff T-valve.
    * Oxygen pressure dial (`Oxygen`), KPA-3bis regulator valve & cleanly routed corrugated hose.
    * Large 4-spoke metallic Side Cowl Flap Handwheel (#57), PN-1 brass primer pump (#55),
      front cowl shutter lever (#56), 4-cartridge signal flare rack (#58), & lower RSI-4M radio control unit.
- Floor, R-1 stick, pedals, seat & rear radio shelf:
    * Weathered dark wooden plank floorboards + circular floor fuel selector valve.
    * Authentic R-1 curved control stick with vertical front pneumatic brake lever & flip-up silver safety guard.
    * Armored bucket seat with quilted charcoal backrest pad, olive-drab seat cushion & flat-draped harness.
    * Sealed aft radio shelf populated with authentic RSI-4 receiver & transmitter boxes (`la7_monino_rear_canopy_radio.jpg`).

100% original geometry (Protected ADR-0015).
"""

from __future__ import annotations

import math

from build_bf109_cockpit import cable_loom, corrugated_hose, knurled_handwheel


def build_la7_floor_stick_pedals_seat(c, ext: dict, clamp_fn, fuse_outer_x_fn, ys: list[float]) -> None:
    """Build weathered wooden floorboards, R-1 stick, VVS pedals, armored seat & RSI-4 radio bay."""
    fuse_bvh = ext["fuselage_bvh"]
    hull_bvh = ext["hull_bvh"]

    # 1. Weathered dark wooden plank floorboards (z = -0.055) + low pedal tracks + floor fuel valve
    floor_rings = []
    for y in ys[:-1]:
        w = min(0.36, max(0.26, fuse_outer_x_fn(y, -0.055, fuse_bvh) - 0.036))
        floor_rings.append([(-w, y, -0.055), (0.0, y, -0.057), (w, y, -0.055)])
    c.skin("Cockpit floor pan", floor_rings, "wood_floor", thickness=0.009, smooth=False)
    # Subtle longitudinal floorboard plank trim strips & low central linkage cover (seated flush in floor!)
    for sx in (-.19, -.095, .095, .19):
        c.rod("Floorboard cleat strip", (sx, -1.28, -0.054), (sx, -0.38, -0.054), .0045, "steel", 8)
    c.box("Control torque tunnel", (0.0, -0.83, -0.046), (.072, .82, .026), "frame", .005)
    # Circular yellow-handled floor fuel tank selector valve (sim_dcs_la7_right_console_floor.jpg)
    c.disk("Floor fuel selector base", (.092, -0.845, -0.047), .028, .008, "black", 20, (0, 0, 1))
    c.disk("Floor fuel selector ring", (.092, -0.845, -0.042), .022, .004, "steel", 20, (0, 0, 1))
    c.box("Floor fuel selector pointer", (.092, -0.845, -0.038), (.006, .034, .005), "yellow", .001, (0, 0, math.radians(-22)))

    # 2. Pressed A-14 Armored Bucket Seat with quilted charcoal backrest + olive-drab cushion + flat harness
    c.box("Pilot seat base frame", (0.0, -1.140, 0.010), (.39, .34, .046), "frame", .008)
    for sx in (-.168, .168):
        c.rod("Seat rear leg", (sx, -1.250, -0.053), (sx, -1.210, 0.028), .0095, "steel", 12)
        c.rod("Seat front leg", (sx, -1.020, -0.053), (sx, -1.040, 0.028), .0095, "steel", 12)
    # Olive-drab stitched canvas seat cushion (sim_dcs_la7_rear_interior_seat_consoles.jpg)
    c.box("Pilot seat cushion", (0.0, -1.125, 0.046), (.35, .31, .040), "olive_cushion", .014, smooth=True)
    for sx in (-.188, .188):
        c.box("Seat side cheek bolster", (sx, -1.150, 0.088), (.020, .29, .132), "frame", .005)
    # Tall angled A-14 armored backrest + quilted black leather back pad (note: -11 deg X-rot tilts +Z toward +Y!)
    c.box("Seat armoured backrest", (0.0, -1.292, 0.305), (.37, .022, .47), "frame", .005, (math.radians(-11), 0, 0))
    c.box("Seat leather back pad", (0.0, -1.274, 0.300), (.30, .028, .42), "black_leather", .010, (math.radians(-11), 0, 0), smooth=True)
    for rz in (0.17, 0.23, 0.29, 0.35, 0.41, 0.47):
        ry = -1.264 + (rz - 0.30) * math.tan(math.radians(11.0))
        c.rod("Seat quilt rib", (-.132, ry, rz), (.132, ry, rz), .0095, "black_leather", 10)

    # 10 mm Lavochkin steel rear shoulder & back armour plate (stops cleanly at z=0.715; no floating bolts!)
    c.plate(
        "Rear 10mm seat armour plate",
        [(-.24, 0.34), (.24, 0.34), (.20, 0.56), (.148, 0.715), (-.148, 0.715), (-.20, 0.56)],
        -1.330, .016, "frame", .004,
    )
    for sx in (-.148, .148):
        c.rod("Rear armour tie brace", (sx, -1.330, 0.48), (sx, -1.455, 0.42), .010, "frame", 12)
    c.box("Leather headrest bolster", (0.0, -1.292, 0.652), (.18, .048, .088), "black_leather", .020, smooth=True)
    c.box("Headrest mounting bracket", (0.0, -1.314, 0.652), (.14, .020, .054), "frame", .004)

    # Contoured 55 mm laminated rear armoured headrest glass (`RearArmourPane`) strictly INSIDE hood glass
    # with chamfered/arched upper steel surround frame following the canopy contour (no sharp boxy corners!).
    from mathutils import Matrix, Vector
    hood_bvh = ext["hood_bvh"]
    h_top, _, _, _ = hood_bvh.ray_cast(Vector((0.8, -1.320, 0.816)), Vector((-1.0, 0.0, 0.0)), 1.0)
    top_hw = min(0.072, max(0.056, (abs(h_top.x) - 0.042) if h_top is not None else 0.066))
    h_bot, _, _, _ = hood_bvh.ray_cast(Vector((0.8, -1.320, 0.718)), Vector((-1.0, 0.0, 0.0)), 1.0)
    bot_hw = min(0.100, max(0.078, (abs(h_bot.x) - 0.038) if h_bot is not None else 0.094))
    h_crn, _, _, _ = hood_bvh.ray_cast(Vector((0.0, -1.320, 1.20)), Vector((0.0, 0.0, -1.0)), 1.0)
    top_z = min(0.818, (h_crn.z - 0.044) if h_crn is not None else 0.814)
    rear_pane = [
        (-bot_hw, -1.320, 0.718), (+bot_hw, -1.320, 0.718),
        (+top_hw, -1.320, top_z), (-top_hw, -1.320, top_z),
    ]
    c.pane("RearArmourPane", rear_pane)
    # 6-point chamfered arched surround frame (zero boxy sharp upper corners!)
    sh_z = top_z - 0.024
    sh_hw = bot_hw + (top_hw - bot_hw) * ((sh_z - 0.718) / max(1e-4, top_z - 0.718))
    cr_hw = top_hw * 0.64
    c.box("Rear armour glass frame B", (0.0, -1.324, 0.716), (bot_hw * 2.0 + 0.014, .022, .014), "frame", .003)
    c.box("Rear armour glass frame T", (0.0, -1.324, top_z + 0.002), (cr_hw * 2.0 + 0.010, .022, .013), "frame", .003)
    for side in (-1, 1):
        sfx = "R" if side > 0 else "L"
        c.strip(
            f"Rear armour glass frame {sfx}",
            (side * bot_hw, -1.324, 0.716),
            (side * sh_hw, -1.324, sh_z),
            .013, .022, "frame",
        )
        c.strip(
            f"Rear armour chamfer {sfx}",
            (side * sh_hw, -1.324, sh_z),
            (side * cr_hw, -1.324, top_z + 0.002),
            .013, .022, "frame",
        )
    rear_back = [(p[0], p[1] - 0.020, p[2]) for p in rear_pane]
    c.mesh(
        "RearArmourEdge",
        [*rear_pane, *rear_back],
        [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)],
        "armour_edge",
        smooth=False,
    )

    # Naturally draped FLAT woven canvas 4-point harness ribbons following the EXACT rotated backrest & seat cushion!
    # Anchored into steel backrest harness slots at top (ZERO floating sticks, ZERO open pipe ends!)
    rot_back = Matrix.Rotation(math.radians(-11.0), 4, "X")
    back_ctr = Vector((0.0, -1.274, 0.300))

    def _back_pt(x: float, dz: float, dy_off: float = 0.019) -> tuple[float, float, float]:
        p = back_ctr + rot_back @ Vector((x, dy_off, dz))
        return (p.x, p.y, p.z)

    for side in (-1, 1):
        sx = side * 0.092
        sfx = "R" if side > 0 else "L"
        # Steel anchor slot lip at top of backrest where strap enters armour plate
        top_a = _back_pt(sx * 0.86, 0.205, 0.014)
        c.box(f"Harness shoulder slot {sfx}", top_a, (.048, .010, .012), "steel", .002, (math.radians(-11), 0, 0))
        # Flat 38 mm-wide canvas shoulder strap draped flush down quilted backrest & across cushion to buckle!
        spine_pts = [
            _back_pt(sx * 0.86, 0.205, 0.015),
            _back_pt(sx * 0.88, 0.125, 0.022),
            _back_pt(sx * 0.90, 0.035, 0.022),
            _back_pt(sx * 0.92, -0.055, 0.022),
            _back_pt(sx * 0.94, -0.145, 0.022),
            (sx * 0.85, -1.255, 0.070),
            (sx * 0.62, -1.175, 0.068),
            (sx * 0.22, -1.095, 0.068),
        ]
        hw_b = 0.018
        belt_rings = [
            [(p[0] - hw_b, p[1], p[2]), (p[0] + hw_b, p[1], p[2])]
            for p in spine_pts
        ]
        c.skin(f"Shoulder harness strap {sfx}", belt_rings, "webbing", thickness=0.004, smooth=True)

        # Flat draped lap belt across olive seat cushion from cheek bolster into quick-release buckle
        lap_pts = [
            (side * 0.175, -1.150, 0.068),
            (side * 0.110, -1.115, 0.068),
            (side * 0.020, -1.095, 0.068),
        ]
        lap_rings = [
            [(p[0], p[1] - 0.018, p[2]), (p[0], p[1] + 0.018, p[2])]
            for p in lap_pts
        ]
        c.skin(f"Lap harness belt {sfx}", lap_rings, "webbing", thickness=0.004, smooth=True)
    c.disk("Harness quick-release box", (0.0, -1.095, 0.070), .024, .012, "steel", 24, (0, 0, 1))

    # 3. Authentic RSI-4 Radio Bay mounted on raised A-14 shock tray cleanly visible through RearArmourPane!
    #    Matches la7_monino_rear_canopy_radio.jpg (silver-alloy receiver + matte-black transmitter, tidy cable!)
    c.box("RSI-4 radio shock tray", (0.0, -1.630, 0.562), (.310, .250, .026), "frame", .004)
    c.box("RSI-4 tray pedestal", (0.0, -1.620, 0.517), (.240, .240, .088), "frame", .004)
    c.box("RSI-4 rear receiver chassis", (-.078, -1.610, 0.638), (.132, .195, .135), "alloy", .005)
    c.box("RSI-4 rear transmitter chassis", (.072, -1.640, 0.642), (.148, .205, .145), "black", .005)
    for rx in (-.098, -.058):
        c.disk("RSI-4 receiver dial", (rx, -1.510, 0.646), .016, .008, "black", 16, (0, 1, 0))
    c.disk("RSI-4 transmitter dial", (.060, -1.534, 0.648), .022, .010, "steel", 18, (0, 1, 0))
    # Tidy antenna feed routed cleanly DOWN from transmitter back into the rear deck shelf (no stray hook!)
    c.tube(
        "RSI-4 antenna feed cable",
        [(.065, -1.735, 0.640), (.055, -1.765, 0.595), (.045, -1.780, 0.545)],
        .004, "rubber", 3,
    )

    # 4. Lavochkin Tubular Cross-Bar & Perforated Rectangular Metal Stirrup Rudder Pedals (Фиг. 145 #66)
    # Central transverse tubular rudder bar anchored solidly to the floorboard pedestal
    c.rod("Rudder cross-bar tube", (-.175, -0.455, 0.092), (.175, -0.455, 0.092), .0115, "frame", 14)
    c.disk("Rudder bar central pivot", (0.0, -0.455, 0.092), .018, .036, "steel", 16, (0, 0, 1))
    c.rod("Rudder bar floor post", (0.0, -0.455, -0.062), (0.0, -0.455, 0.100), .013, "frame", 14)
    for side in (-1, 1):
        px = side * 0.155
        pname = "RudderPedalLeft" if side < 0 else "RudderPedalRight"
        pedal_parts = [
            # Tubular steel swing arms & clevis pivot
            c.rod("Rudder pedal torque arm", (px, -0.455, 0.092), (px, -0.415, 0.145), .010, "steel", 12),
            c.rod("Rudder pedal lower guide", (px, -0.460, -0.048), (px, -0.422, 0.072), .0085, "steel", 12),
            # Rectangular perforated-style steel stirrup frame (top/bottom/sides + heel cup + cross ribs)
            c.box("VVS cast rudder pedal", (px, -0.410, 0.140), (.092, .012, .132), "steel", .003),
            c.box("Pedal stirrup heel rest", (px, -0.432, 0.078), (.094, .048, .010), "steel", .002),
            c.box("Pedal stirrup side L", (px - .044, -0.418, 0.140), (.008, .024, .132), "frame", .002),
            c.box("Pedal stirrup side R", (px + .044, -0.418, 0.140), (.008, .024, .132), "frame", .002),
            # Dark leather instep/heel retaining strap
            c.tube(
                "Rudder pedal toe strap",
                [
                    (px - .044, -0.416, 0.106), (px - .044, -0.454, 0.118),
                    (px, -0.462, 0.126), (px + .044, -0.454, 0.118), (px + .044, -0.416, 0.106),
                ],
                .0075, "black_leather", 3,
            ),
        ]
        # Perforated lightening recesses & horizontal anti-slip steel tread bars
        for rz in (0.096, 0.124, 0.152, 0.180):
            pedal_parts.append(c.box("Pedal tread rib", (px, -0.417, rz), (.078, .005, .008), "alloy", .001))
        for rx in (px - .020, px + .020):
            for rz in (0.110, 0.138, 0.166):
                pedal_parts.append(c.disk("Pedal cutout recess", (rx, -0.416, rz), .0085, .003, "black", 12, (0, 1, 0)))
        c.animated_specs.append((pname, pedal_parts, (px, -0.410, 0.137), None))

    # 5. Authentic Lavochkin R-1 Control Column with front pneumatic brake lever & flip-up silver trigger guard!
    #    Matches la7_1945_manual_controls_p098.jpg & sim_dcs_la7_right_console_floor.jpg
    boot_rings = []
    n_rad = 24
    for i in range(13):
        t = i / 12.0
        z = -0.044 + t * 0.092
        cy_r = -0.785 - t * 0.015
        base_r = 0.046 * (1.0 - t) + 0.018 * t
        pleat = 0.0055 * math.sin(t * math.pi * 6.0) * math.sin(t * math.pi)
        rr = max(0.016, base_r + pleat)
        boot_rings.append([
            (rr * math.cos(math.tau * j / n_rad), cy_r + rr * math.sin(math.tau * j / n_rad), z)
            for j in range(n_rad)
        ])
    c.skin("Control column bellows boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True)

    col_parts = [
        # Slender curved dark steel column shaft
        c.tube(
            "La-7 curved control column",
            [(0.0, -0.785, -0.040), (0.0, -0.805, 0.065), (0.0, -0.835, 0.180), (0.0, -0.862, 0.265)],
            .0145, "frame", 4,
        ),
        # Lower grip collar & brake pivot bracket
        c.disk("R-1 grip lower collar", (0.0, -0.864, 0.268), .020, .018, "steel", 18, (0, 0, 1)),
        # Tapered cylindrical R-1 bakelite/weathered-steel grip (NO cartoonish square head!)
        c.rod("La-7 stick grip body", (0.0, -0.864, 0.272), (0.0, -0.880, 0.376), .0175, "black_leather", 18),
        c.disk("R-1 stick top cap", (0.0, -0.880, 0.378), .019, .014, "steel", 18, (0, 0, 1)),
        # Signature hinged silver flip-up firing safety cover on top of R-1 grip
        c.box("R-1 flip safety guard", (0.0, -0.876, 0.391), (.014, .034, .006), "alloy", .002, (math.radians(-18), 0, 0)),
        c.knob_sculpted("ShVAK 20mm cannon button", 0.0, -0.892, 0.382, .0065, .006, .0065, "black"),
        # Signature long vertical hinged front pneumatic wheel-brake lever (тормозной рычаг)
        c.box("R-1 brake hinge clevis", (0.0, -0.848, 0.268), (.014, .022, .016), "steel", .002),
        c.tube(
            "Pneumatic wheel brake lever",
            [(0.0, -0.844, 0.272), (0.0, -0.834, 0.320), (0.0, -0.840, 0.365)],
            .0060, "steel", 4,
        ),
        c.tube(
            "Pneumatic brake hose",
            [(-.014, -0.855, 0.258), (-.020, -0.822, 0.170), (-.018, -0.800, 0.080), (-.012, -0.785, -0.025)],
            .0032, "rubber", 3,
        ),
    ]
    c.animated_specs.append(("ControlColumn", col_parts, (0.0, -0.785, -0.040), None))


def build_la7_sidewalls_and_consoles(c, ext: dict, clamp_fn, fuse_outer_x_fn, canopy_sill_fn) -> None:
    """Build authentic sidewall-mounted La-7 controls (NO fake horizontal tabletop shelves!)."""
    fuse_bvh = ext["fuselage_bvh"]
    canopy_bvh = ext["canopy_bvh"]
    hull_bvh = ext["hull_bvh"]

    # 1. Padded dark-leather/canvas coaming sill bolsters + exposed silver canopy jettison cables & springs
    #    Seated smoothly INBOARD & directly below Cockpit sill ledge so zero grey flange weaves/clips!
    for side in (-1, 1):
        sname = "Port" if side < 0 else "Starboard"
        sx_f, sz_f = canopy_sill_fn(-0.69, canopy_bvh, fuse_bvh)
        sx_a, sz_a = canopy_sill_fn(-1.46, canopy_bvh, fuse_bvh)
        bolster_pts = []
        cable_pts = []
        for k in range(11):
            t = k / 10.0
            sy = -0.69 + (-1.46 - (-0.69)) * t
            sx = sx_f * (1.0 - t) + sx_a * t
            sz = sz_f * (1.0 - t) + sz_a * t
            bolster_pts.append(clamp_fn(side * (sx - 0.036), sy, sz - 0.026, hull_bvh, margin=0.018))
            cable_pts.append(clamp_fn(side * (sx - 0.038), sy, sz - 0.052, hull_bvh, margin=0.018))
        c.tube(f"{sname} coaming bolster pad", bolster_pts, .0165, "black_leather", 4)
        c.tube(f"{sname} jettison release cable", cable_pts, .0024, "alloy", 2)
        # Coiled silver tension spring on forward sill underside
        spring_y0 = -0.82
        t0 = (-0.82 - (-0.69)) / (-1.46 - (-0.69))
        sx0 = sx_f * (1.0 - t0) + sx_a * t0
        sz0 = sz_f * (1.0 - t0) + sz_a * t0
        c.rod(
            f"{sname} jettison tension spring",
            clamp_fn(side * (sx0 - 0.038), spring_y0 + 0.045, sz0 - 0.052, hull_bvh, margin=0.018),
            clamp_fn(side * (sx0 - 0.038), spring_y0 - 0.045, sz0 - 0.052, hull_bvh, margin=0.018),
            .0068, "alloy", 12,
        )

    # =========================================================================
    # PORT SIDEWALL (sim_dcs_la7_left_console.jpg + 1945 Manual Фиг. 117 / 145)
    # =========================================================================

    # 1a. Prominent upper-forward cast Flap Valve Housing (`ЗАКРЫЛКИ`, live `FlapLever`)
    c.box("Flap pneumatic valve", (-.276, -0.665, 0.450), (.068, .102, .056), "frame", .006)
    c.placard_side("Flap", -.241, -0.665, 0.464, 0.068, 0.019, side=-1)
    flap_parts = [
        c.disk("Flap pivot boss", (-.254, -0.665, 0.436), .012, .014, "steel", 16, (1, 0, 0)),
        c.rod("Flap selector arm", (-.254, -0.665, 0.436), (-.215, -0.695, 0.425), .0055, "alloy", 12),
        c.rod("Flap knurled grip", (-.215, -0.695, 0.425), (-.196, -0.710, 0.420), .0095, "black", 14),
    ]
    c.animated_specs.append(("FlapLever", flap_parts, (-.254, -0.665, 0.436), None))
    # Hydraulic plumbing risers behind flap valve
    for py in (-0.618, -0.635):
        c.rod("Flap hydraulic line", (-.284, py, 0.340), (-.284, py, 0.470), .0055, "alloy", 10)

    # 1b. Lower-forward angled pneumatic gauge & gear selector subpanel (Air/Brake/Hydro + GearLever)
    # Use "black" material so La7PanelCrackle face-normal check measures only the main front instrument panel!
    c.box("Gear pneumatic valve block", (-.282, -0.640, 0.315), (.042, .125, .135), "black", .004, (0, 0, math.radians(-18)))
    c.instrument("AirPressure", -.266, -0.618, 0.358, .019, None, flange_mat="frame")
    c.instrument("BrakePressure", -.266, -0.618, 0.312, .018, None, flange_mat="frame")
    c.instrument("HydroPressure", -.266, -0.618, 0.268, .018, None, flange_mat="frame")
    gear_parts = [
        c.disk("Gear lever collar", (-.258, -0.676, 0.305), .011, .012, "steel", 16, (1, 0, 0)),
        c.rod("Gear pneumatic arm", (-.258, -0.676, 0.305), (-.222, -0.702, 0.314), .0050, "steel", 12),
        c.knob_sculpted("Gear grip knob", -.216, -0.706, 0.316, .0095, .0095, .0095, "black"),
    ]
    c.animated_specs.append(("GearLever", gear_parts, (-.258, -0.676, 0.305), None))

    # 1c. Authentic Cylindrical-Drum ASh-82FN Throttle / VISh-105V Prop / Cutoff Quadrant (Фиг. 114)
    #     Mounted mid-low directly on port sidewall (sim_dcs_la7_left_console.jpg!)
    qx, qy, qz = -.312, -0.845, 0.235
    c.disk("ASh-82FN quadrant housing", (qx, qy, qz), .054, .092, "black", 24, (1, 0, 0))
    c.box("Quadrant wall mount", (-.355, qy, qz), (.042, .120, .082), "frame", .004)
    # Star-shaped friction lock wheel on inboard face of drum
    c.disk("Quadrant friction lock", (qx + .050, qy, qz), .026, .014, "steel", 12, (1, 0, 0))
    c.placard_side("ThrottleQuad", -.326, -0.845, 0.355, 0.115, 0.026, side=-1)

    throttle_parts = [
        c.rod("Throttle lever arm", (qx + .018, qy, qz), (qx + .028, qy + .062, qz + .088), .0060, "steel", 14),
        c.rod("Throttle cross grip", (qx + .008, qy + .062, qz + .088), (qx + .052, qy + .062, qz + .088), .0105, "olive_cushion", 16),
        c.knob_sculpted("Throttle radio button", qx + .054, qy + .062, qz + .088, .0065, .0065, .0065, "black"),
    ]
    c.animated_specs.append(("ThrottleLever", throttle_parts, (qx + .018, qy, qz), None))

    prop_parts = [
        c.rod("VISh-105V prop lever arm", (qx - .006, qy, qz), (qx + .004, qy + .046, qz + .078), .0052, "alloy", 12),
        c.box("VISh-105V prop T-grip", (qx + .004, qy + .046, qz + .082), (.024, .012, .010), "alloy", .003),
    ]
    c.animated_specs.append(("PropLever", prop_parts, (qx - .006, qy, qz), None))

    mixture_parts = [
        c.rod("Direct-injection mixture arm", (qx - .026, qy, qz), (qx - .020, qy - .030, qz + .068), .0045, "steel", 12),
        c.knob_sculpted("Mixture red knob", qx - .020, qy - .034, qz + .074, .0095, .0095, .0095, "red"),
    ]
    c.animated_specs.append(("MixtureLever", mixture_parts, (qx - .026, qy, qz), None))

    # 1d. Aft Supercharger 2-speed & Oil-Cooler Flap Quadrant (Фиг. 117) + Twin Spoked Trim Handwheels
    c.box("Cowl & oil cooler control bracket", (-.336, -1.035, 0.215), (.038, .120, .062), "frame", .004)
    c.rod("Supercharger gear lever", (-.322, -1.015, 0.215), (-.296, -0.990, 0.278), .0045, "steel", 10)
    c.knob_sculpted("Supercharger knob", -.294, -0.986, 0.282, .0085, .0085, .0085, "black")
    c.rod("Oil cooler flap lever", (-.322, -1.055, 0.215), (-.296, -1.068, 0.272), .0045, "steel", 10)
    c.knob_sculpted("Oil cooler knob", -.294, -1.070, 0.276, .0085, .0085, .0085, "oxide")

    # Twin spoked metallic Elevator & Rudder Trim Handwheels (bolted solidly into port cabin wall!)
    c.box("Trim wheel mount block", (-.342, -1.035, 0.135), (.082, .118, .042), "frame", .004)
    before_etw = set(c.group.objects)
    knurled_handwheel(
        c, "ElevatorTrimWheel", (-.286, -1.035, 0.135), (1, 0, 0),
        .054, .0065, "alloy", teeth=32, spokes=4, spoke_mat="alloy", hub_r=.012, hub_len=.012,
    )
    etw_parts = [o for o in c.group.objects if o not in before_etw]
    c.animated_specs.append(("ElevatorTrimWheel", etw_parts, (-.286, -1.035, 0.135), None))
    c.rod("Rudder trim axle shaft", (-.370, -1.145, 0.185), (-.298, -1.145, 0.185), .007, "steel", 10)
    knurled_handwheel(
        c, "RudderTrimWheel", (-.298, -1.145, 0.185), (1, 0, 0),
        .038, .0055, "alloy", teeth=24, spokes=3, spoke_mat="alloy", hub_r=.010, hub_len=.010,
    )
    c.placard_side("Trim", -.326, -1.035, 0.295, 0.079, 0.022, side=-1)

    # =========================================================================
    # STARBOARD SIDEWALL (sim_dcs_la7_right_console_floor.jpg + Фиг. 145)
    # =========================================================================

    # 2a. Iconic Red Emergency Canopy Jettison Handle (АВАРИЙНЫЙ СБРАСЫВАТЕЛЬ ФОНАРЯ)
    #     Mounted cleanly UPPER-FORWARD strictly ABOVE the red fire-extinguisher pipe (ZERO intersection!)
    c.box("Canopy jettison bracket", (.314, -0.745, 0.400), (.042, .084, .040), "black", .004)
    c.placard_side("CanopyRelease", .291, -0.745, 0.402, 0.074, 0.020, side=1)
    c.tube(
        "Canopy jettison red lever",
        [(.298, -0.745, 0.394), (.280, -0.728, 0.372), (.272, -0.714, 0.354)],
        .0078, "red", 4,
    )
    # Diagonal steel pull rod up to canopy rail release mechanism
    c.rod("Canopy jettison upper rod", (.306, -0.745, 0.416), (.316, -0.865, 0.436), .0050, "alloy", 10)

    # 2b. Iconic Bright RED Fire-Extinguisher Piping & T-Valve routed cleanly BELOW jettison box & ABOVE oxygen hose!
    c.tube(
        "Fire extinguisher main pipe",
        [
            (.332, -0.580, 0.284), (.332, -0.760, 0.282), (.332, -0.960, 0.280),
            (.332, -1.160, 0.284), (.318, -1.320, 0.294),
        ],
        .0088, "red", 4,
    )
    c.tube(
        "Fire extinguisher lower branch",
        [(.332, -0.960, 0.280), (.332, -0.960, 0.210), (.330, -1.240, 0.205)],
        .0062, "red", 3,
    )
    c.disk("Fire valve brass tee", (.328, -0.960, 0.280), .014, .020, "brass", 14, (0, 1, 0))
    c.rod("Fire valve red T-handle", (.320, -0.960, 0.280), (.298, -0.952, 0.262), .0045, "red", 10)

    # 2c. Oxygen Pressure Dial (`Oxygen`), KPA-3bis Regulator Valve & Clean Corrugated Breathing Hose
    #     Hose routes strictly INBOARD & BELOW the red fire pipe (ZERO overlap!)
    c.box("KPA-3B oxygen regulator box", (.338, -0.840, 0.230), (.088, .125, .054), "frame", .005)
    c.instrument("Oxygen", .290, -0.820, 0.236, .020, None, flange_mat="frame")
    c.disk("KPA-3B oxygen valve", (.292, -0.885, 0.220), .014, .010, "blue", 12, (1, 0, 0))
    c.rod("Oxygen shutoff stem", (.312, -0.885, 0.220), (.292, -0.885, 0.182), .0055, "brass", 10)
    c.disk("Oxygen shutoff red wheel", (.286, -0.885, 0.182), .014, .008, "red", 12, (1, 0, 0))
    c.placard_side("OxygenValve", .300, -0.850, 0.260, 0.068, 0.017, side=1)
    corrugated_hose(
        c, "Oxygen breathing hose",
        [(.296, -0.900, 0.216), (.298, -1.030, 0.222), (.300, -1.160, 0.232), (.294, -1.290, 0.246)],
        r=.0095, mat_key="rubber",
    )

    # 2d. Large 4-Spoke Side Cowl Flap Handwheel (#57), PN-1 Primer Pump (#55) & 4-Cartridge Flare Rack (#58)
    c.box("Cowl wheel wall hub", (.344, -1.020, 0.135), (.088, .065, .052), "frame", .004)
    c.rod("Cowl wheel axle shaft", (.344, -1.020, 0.135), (.268, -1.020, 0.135), .0075, "steel", 12)
    knurled_handwheel(
        c, "SideCowlFlapWheel", (.268, -1.020, 0.135), (1, 0, 0),
        .072, .0065, "alloy", teeth=24, spokes=4, spoke_mat="alloy", hub_r=.013, hub_len=.014,
    )
    # PN-1 Brass/Alloy Fuel Primer Pump mounted on lower starboard floor/wall (#55)
    c.disk("PN-1 primer cylinder", (.256, -0.905, 0.125), .016, .082, "alloy", 16, (0, 1, 0))
    c.rod("PN-1 primer plunger", (.256, -0.864, 0.125), (.256, -0.822, 0.145), .0055, "brass", 10)
    c.knob_sculpted("PN-1 primer handle", .256, -0.818, 0.148, .014, .008, .008, "brass")
    # Signal flare cartridge rack with 4 vertical brass/green cartridges (#58)
    c.box("Signal flare rack", (.316, -1.145, 0.155), (.036, .128, .042), "frame", .003)
    for fi in range(4):
        fy = -1.098 - fi * 0.030
        c.disk("Flare cartridge body", (.306, fy, 0.175), .0105, .048, "olive_cushion", 14, (0, 0, 1))
        c.disk("Flare cartridge brass cap", (.306, fy, 0.200), .0108, .006, "brass", 14, (0, 0, 1))

    # 2e. Compact RSI-4M Radio Control Head on lower-right dash side (Фиг. 145 #47)
    c.box("RSI-4M radio chassis", (.252, -0.615, 0.295), (.056, .062, .064), "black", .004)
    for rz in (0.310, 0.280):
        c.disk("RSI-4M tuning knob", (.236, -0.646, rz), .0095, .010, "oxide", 14, (0, 1, 0))
    c.placard_front("Radio", .252, -0.648, 0.334, 0.056, 0.015)

    # 3. Clipped multi-strand cable looms along both lower longerons
    for side in (-1, 1):
        cable_loom(
            c, f"{'Port' if side < 0 else 'Starboard'} wall loom",
            [(side * .322, -1.32, -0.008), (side * .322, -1.02, -0.006), (side * .322, -0.74, -0.006), (side * .322, -0.46, -0.008)],
            strands=4, r=.0021,
        )
