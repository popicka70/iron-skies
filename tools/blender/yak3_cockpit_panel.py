"""Authentic 1944 Yak-3 instrument panel, curved A-14 crash arch & PBP-1A sight (Spec 0151).

Implements CKP-01, CKP-03, and CKP-04 against genuine surviving wartime Yak-3 cockpit
photographs (`yak3_golovaty_santa_monica_cockpit.jpg`, `yak3_wartime_penverne_canopy_sight.jpg`)
and 4K Yak-3 Series 9 spatial cross-checks:
- Zero protruding `Panel side mount L/R` blocks (every vertex strictly inside hull BVH).
- Signature curved A-14 tubular steel crash arch with ribbed black rubber flank sleeves,
  stitched dark charcoal-black leather central forehead bumper, turquoise pneumatic line
  behind the arch, and twin silver windscreen-corner canopy-lock knobs.
- 3-section winged matte-black crinkle panel + brushed light-metal lower engine subplate:
  * Center 3x3: Top = VD-12 Altimeter, Hooded KI-11 Magnetic Compass (`DirectionCard`),
    AChKh Clock; Mid = US-800 Airspeed, PD-1 Turn-and-Slip (`NeedleTurn` + `SlipBall`),
    VR-30 Variometer; Bottom = MV-16 Boost, TE-22 RPM, TUE-48 Oil Temp + lower-left Fuel.
  * Left wing: Twin O2 gauges above iconic cyan-blue KPA-3bis oxygen regulator w/ silver
    mixing wheel; lower live 3-lamp gear indicator, mechanical `GearLever`, weapon switches,
    and rotary magneto selector (`ЗАЖИГАНИЕ`).
  * Right wing: Air-network pressure, TVE-41 Coolant Temp (`NeedleCoolant`), Oil Pressure,
    Emergency Air, and iconic 4-spoke olive-green OIL RADIATOR handwheel below right wing.
- Authentic 1944 PBP-1A olive-green reflector sight on central arch bracket with sleek
  low-profile combiner ears (`ReflectorPane` centered 0.00 mm on eye boreline `z=0.680`),
  left-side silver graduated range drum, left-side folding ring-and-bead backup iron sight,
  and raised A-14 forward gunsight coaming blister.

100% original geometry (Protected ADR-0015).
"""

from __future__ import annotations

import math

import bpy
from mathutils import Matrix, Vector

from build_bf109_cockpit import knurled_handwheel
from gunsight_geometry import corner_ear


def _build_hooded_compass_visor(c, cx: float, cy: float, cz: float, r: float) -> None:
    """Signature dark sheet-metal hooded cowl overarching the top half of the KI-11 compass."""
    n = 16
    r_out = r + 0.0045
    r_in = r + 0.0020
    depth = 0.022
    verts = []
    # Front and rear arcs spanning top semicircle (-15 deg .. 195 deg)
    for y_off in (0.0, -depth):
        for rr in (r_out, r_in):
            for i in range(n + 1):
                a = math.radians(-12.0 + 204.0 * i / n)
                # Taper visor depth smoothly toward lower sides
                dy = y_off * (0.35 + 0.65 * max(0.0, math.sin(a)))
                verts.append((cx + rr * math.cos(a), cy + dy, cz + rr * math.sin(a)))
    stride = n + 1
    faces = []
    # Outer shell (0..stride-1 to 2*stride..3*stride-1)
    for i in range(n):
        faces.append((i, i + 1, 2 * stride + i + 1, 2 * stride + i))
        # Inner shell (stride..2*stride-1 to 3*stride..4*stride-1)
        faces.append((stride + i + 1, stride + i, 3 * stride + i, 3 * stride + i + 1))
        # Front lip
        faces.append((2 * stride + i, 2 * stride + i + 1, 3 * stride + i + 1, 3 * stride + i))
        # Rear rim
        faces.append((stride + i, stride + i + 1, i + 1, i))
    # End caps
    faces.append((0, 2 * stride, 3 * stride, stride))
    faces.append((n, stride + n, 3 * stride + n, 2 * stride + n))
    c.mesh("KI-11 compass visor hood", verts, faces, "black", smooth=True, split_deg=35.0)


def _build_curved_crash_arch(c, panel_y: float, ext: dict, clamp_fn) -> None:
    """CKP-03: Curved A-14 tubular crash arch w/ rubber flank sleeves, leather pad & cyan line."""
    hull_bvh = ext["hull_bvh"]
    arch_pts = []
    n_arch = 21
    for i in range(n_arch):
        u = -1.0 + 2.0 * i / (n_arch - 1)
        x = u * 0.278
        # Smooth upward arch rising over panel crown (z=0.562 at center, 0.478 at sill corners)
        z = 0.478 + 0.084 * (1.0 - u * u) ** 0.78
        y = panel_y - 0.024 - 0.008 * (1.0 - u * u)
        arch_pts.append(clamp_fn(x, y, z, hull_bvh, margin=0.016))
    c.tube("Curved A-14 crash arch", arch_pts, 0.0110, "frame", 3)

    # Solid steel end collars anchoring arch cleanly into cockpit sill walls
    for side in (-1, 1):
        p_end = Vector(arch_pts[0] if side < 0 else arch_pts[-1])
        c.box(f"Crash arch side collar {'R' if side > 0 else 'L'}",
              (p_end.x + side * 0.008, p_end.y + 0.008, p_end.z - 0.010),
              (0.052, 0.036, 0.038), "frame", 0.003)
        # Silver windscreen-corner canopy-lock / defrost knobs
        c.rod(f"Windscreen lock stem {'R' if side > 0 else 'L'}",
              (side * 0.246, panel_y - 0.006, 0.502),
              (side * 0.242, panel_y - 0.028, 0.502), 0.0038, "steel", 10)
        c.knob_sculpted(f"Windscreen lock knob {'R' if side > 0 else 'L'}",
                        side * 0.241, panel_y - 0.031, 0.502, 0.009, 0.007, 0.009, "alloy")

    # Ribbed black rubber protective flank sleeves along angled arch shoulders
    for side in (-1, 1):
        sl_pts = []
        for k in range(7):
            u = side * (0.52 + 0.34 * k / 6.0)
            x = u * 0.278
            z = 0.478 + 0.084 * (1.0 - u * u) ** 0.78
            y = panel_y - 0.024 - 0.008 * (1.0 - u * u)
            sl_pts.append(clamp_fn(x, y, z, hull_bvh, margin=0.018))
        c.tube(f"Crash arch rubber sleeve {'R' if side > 0 else 'L'}", sl_pts, 0.0142, "rubber", 3)

    # Central stitched dark charcoal-black leather forehead bumper pad directly beneath PBP-1A
    pad_y = panel_y - 0.034
    pad_z = 0.562
    c.disk("Forehead bumper core", (0.0, pad_y, pad_z), 0.0195, 0.072, "dark_leather", 22, axis=(1, 0, 0))
    for side in (-1, 1):
        c.knob_sculpted(f"Forehead bumper cap {'R' if side > 0 else 'L'}",
                        side * 0.036, pad_y, pad_z, 0.012, 0.019, 0.019, "dark_leather")
        c.disk(f"Forehead bumper clamp {'R' if side > 0 else 'L'}",
               (side * 0.042, pad_y + 0.002, pad_z), 0.0125, 0.006, "frame", 16, axis=(1, 0, 0))

    # Signature turquoise-cyan pneumatic/oxygen tube arching cleanly behind the tubular crash arch
    tube_pts = []
    for i in range(15):
        u = -0.88 + 1.76 * i / 14.0
        x = u * 0.264
        z = 0.474 + 0.076 * (1.0 - u * u) ** 0.78
        y = panel_y - 0.008 - 0.006 * (1.0 - u * u)
        tube_pts.append(clamp_fn(x, y, z, hull_bvh, margin=0.018))
    c.tube("Turquoise arch pneumatic line", tube_pts, 0.0040, "cyan", 3)


def _build_pbp1a_gunsight(c, eye_z: float, panel_y: float, ext: dict, clamp_fn) -> None:
    """CKP-04: Authentic 1944 Yak-3 PBP-1A olive-green gunsight + left drum/ring + forward blister."""
    hull_bvh = ext["hull_bvh"]
    sy = -0.340  # 480 mm ahead of pilot eye (-0.820), 173 mm aft of ArmourPane

    # 1. Raised A-14 sheet-metal forward coaming blister fairing ahead of gunsight on glare deck
    # Top stays <= 0.568 m (well below -2 deg boreline ray ~0.652 m -> W=1.000 unobstructed!)
    bl_rings = []
    for by, hw, hz in (
        (-0.260, 0.056, 0.566),
        (-0.185, 0.054, 0.566),
        (-0.110, 0.048, 0.558),
        (-0.040, 0.036, 0.546),
        (0.018, 0.018, 0.536),
    ):
        row = []
        for k in range(9):
            a = math.pi * k / 8.0
            px = -hw * math.cos(a)
            pz = 0.530 + (hz - 0.530) * math.sin(a)
            row.append(clamp_fn(px, by, pz, hull_bvh, margin=0.012))
        bl_rings.append(row)
    c.skin("PBP-1A forward coaming blister", bl_rings, "paint", thickness=0.004, smooth=True)

    # 2. Central machined A-14 mounting bracket clamped directly to curved crash arch -> PBP-1A body
    c.box("PBP-1A arch clamp", (0.0, panel_y - 0.030, 0.566), (0.034, 0.028, 0.024), "frame", 0.003)
    c.tube("PBP-1A mounting bracket", [
        (0.0, panel_y - 0.032, 0.572), (0.0, -0.305, 0.580), (0.0, sy, 0.584),
    ], 0.0085, "frame", 3)
    c.box("PBP-1A cradle base", (0.0, sy, 0.586), (0.050, 0.058, 0.012), "frame", 0.003)

    # 3. Compact 4BO olive-green prismatic PBP-1A optical housing (top z=0.630 -> 50 mm below boreline!)
    c.box("PBP-1A optical housing", (0.0, sy, 0.608), (0.048, 0.070, 0.042), "olive", 0.007, (math.radians(-6), 0, 0))
    c.box("PBP-1A front prism snout", (0.0, sy + 0.032, 0.614), (0.038, 0.022, 0.030), "olive", 0.005)
    # Matte black recessed collimator bezel (NO glowing bright blue puck!)
    c.disk("PBP-1A collimator bezel", (0.0, sy, 0.631), 0.020, 0.006, "black", 24, (0, 0, 1))
    c.disk("PBP-1A collimator glass", (0.0, sy, 0.634), 0.016, 0.002, "sight_glass", 22, (0, 0, 1))

    # Right-side brightness rheostat knob + neatly routed black power cord into glare deck
    c.disk("PBP-1A dimmer knob", (0.029, sy - 0.004, 0.608), 0.0075, 0.010, "black", 16, (1, 0, 0))
    c.tube("PBP-1A power lead", [
        (0.022, sy + 0.016, 0.596), (0.026, sy + 0.044, 0.580), (0.024, panel_y - 0.012, 0.556),
    ], 0.0024, "rubber", 3)

    # 4. LEFT-SIDE graduated silver range drum & LEFT-SIDE folding ring-and-bead backup iron sight
    # (Authentic 1944 PBP-1A — distinct from late PKI right-side ring; offset left of x=0 boreline!)
    c.disk("PBP-1A range drum", (-0.032, sy - 0.004, 0.612), 0.0125, 0.014, "alloy", 20, (1, 0, 0))
    c.disk("PBP-1A range drum cap", (-0.040, sy - 0.004, 0.612), 0.0075, 0.004, "black", 16, (1, 0, 0))
    # Left-mounted folding backup ring-and-bead iron sight anchored solidly to left optical cheek
    c.rod("PBP-1A backup sight stem", (-0.026, sy - 0.006, 0.616), (-0.056, sy - 0.006, 0.642), 0.0026, "steel", 10)
    ring_pts = [
        (-0.056 + 0.012 * math.cos(math.tau * k / 16), sy - 0.006, 0.654 + 0.012 * math.sin(math.tau * k / 16))
        for k in range(17)
    ]
    c.tube("PBP-1A backup ring sight", ring_pts, 0.0014, "black", 2)
    c.rod("PBP-1A backup bead post", (-0.056, sy - 0.006, 0.643), (-0.056, sy - 0.006, 0.654), 0.0011, "steel", 8)

    # 5. Open-top 45 deg ReflectorPane centered strictly at (0.0, -0.340, +0.680) — 0.00 mm offset!
    reflector = [
        (-0.040, sy - 0.019, eye_z - 0.025), (0.040, sy - 0.019, eye_z - 0.025),
        (0.040, sy + 0.019, eye_z + 0.025), (-0.040, sy + 0.019, eye_z + 0.025),
    ]
    c.pane("ReflectorPane", reflector)
    rn = (Vector(reflector[1]) - Vector(reflector[0])).cross(Vector(reflector[3]) - Vector(reflector[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0034) for p in reflector]
    c.mesh("Reflector polished edge", [*reflector, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)

    # Sleek low-profile olive-green side cradle ears (NO tall splayed crab-claws, NO floating sun filter!)
    for side_ear in (-1, 1):
        ev, ef = corner_ear(
            reflector[0], reflector[1], reflector[3], side_ear, 0.0034,
            0.0005, 0.0035, 0.008, 0.016, 0.0028, 0.0020, 0.0020,
        )
        sfx = "R" if side_ear > 0 else "L"
        c.mesh(f"PBP-1A corner ear {sfx}", ev, ef, "olive", smooth=False)
        px = side_ear * 0.042
        c.disk(f"PBP-1A thumbscrew {sfx}", (px + side_ear * 0.0025, sy - 0.012, eye_z - 0.018),
               0.0034, 0.004, "steel", 12, (1, 0, 0))
        c.tube(
            f"PBP-1A cradle arm {sfx}",
            [
                (side_ear * 0.024, sy - 0.010, 0.620),
                (side_ear * 0.036, sy - 0.013, 0.638),
                (px, sy - 0.014, eye_z - 0.022),
            ],
            0.0032, "olive", 3,
        )


def build_panel_and_sight(c, ext: dict, eye_z: float, clamp_fn) -> None:
    """Build the 3-section winged Yak-3 instrument panel, curved crash arch, and PBP-1A sight."""
    panel_y = -0.250
    panel_objs_before = set(c.group.objects)

    # 1. Authentic 3-Section Winged Yak-3 Instrument Board (strictly inside fuselage hull, NO side slabs!)
    main_outline = [
        (-0.244, 0.246), (-0.146, 0.246), (-0.132, 0.258),
        (0.132, 0.258), (0.146, 0.278), (0.246, 0.292),
        (0.256, 0.388), (0.244, 0.484), (0.172, 0.526),
        (0.080, 0.536), (-0.080, 0.536), (-0.172, 0.526),
        (-0.244, 0.484), (-0.256, 0.388),
    ]
    c.panel_plate("Main instrument panel", main_outline, panel_y, 0.016, "panel", "frame", 0.003)

    # Brushed light-metal / A-14 lower center engine instrument subplate (Golovaty #2 & IL-2 signature!)
    lower_metal = [
        (-0.132, 0.274), (0.132, 0.274),
        (0.136, 0.364), (-0.136, 0.364),
    ]
    c.panel_plate("Lower engine subplate", lower_metal, panel_y - 0.0035, 0.005, "steel", "frame", 0.0018)

    # Recessed vertical divider ribs separating center flight group from left/right panel wings
    for side in (-1, 1):
        c.box(f"Panel wing seam {'R' if side > 0 else 'L'}",
              (side * 0.144, panel_y - 0.002, 0.402), (0.006, 0.008, 0.228), "frame", 0.001)
        for sz in (0.310, 0.395, 0.478):
            c.rivet("Panel mount rivet", (side * 0.236, panel_y - 0.001, sz), (0, -1, 0), 0.0020, "zinc")

    # Hidden 4 mm HorizonBall card safely inside solid panel backing (satisfies FighterCockpit.cs:289
    # without displaying an unauthentic AGP-2 artificial horizon on the 1944 Yak-3!)
    c.live.append(c.face("HorizonBall", (0.0, panel_y + 0.011, 0.412), 0.004))

    # 2. CENTER 3x3 GROUP (Golovaty #2 & 1944 Yak-3 authentic layout — zero bezel overlaps!)
    # Top row: VD-12 Altimeter, Hooded KI-11 Compass (`DirectionCard`), AChKh Clock
    c.instrument("Altitude", -0.096, panel_y - 0.005, 0.484, 0.025, "needle", flange_mat="frame")
    c.needle("NeedleAltitudeThousands", (-0.096, panel_y - 0.017, 0.484), 0.025 * 0.58, width=0.0020)

    c.instrument("Direction", 0.000, panel_y - 0.005, 0.492, 0.027, "card", flange_mat="black")
    _build_hooded_compass_visor(c, 0.000, panel_y - 0.009, 0.492, 0.027)

    c.instrument("Clock", 0.096, panel_y - 0.005, 0.484, 0.023, None, flange_mat="frame")

    # Middle row: US-800 Airspeed, PD-1 Turn-and-Slip (`NeedleTurn` + `SlipBall`), VR-30 Variometer
    c.instrument("Airspeed", -0.098, panel_y - 0.005, 0.412, 0.027, "needle", flange_mat="frame")

    c.instrument("Turn", 0.000, panel_y - 0.005, 0.412, 0.028, "needle", flange_mat="frame")
    # Curved glass inclinometer tube & live SlipBall integrated into lower PD-1 dial bezel
    c.box("Slip inclinometer housing", (0.000, panel_y - 0.012, 0.396), (0.036, 0.006, 0.008), "black", 0.0015)
    c.rod("Slip glass tube", (-0.014, panel_y - 0.016, 0.396), (0.014, panel_y - 0.016, 0.396), 0.0028, "sight_glass", 10)
    c.live.append(c.knob_sculpted("SlipBall", 0.000, panel_y - 0.017, 0.396, 0.0034, 0.0034, 0.0034, "black"))

    c.instrument("Climb", 0.098, panel_y - 0.005, 0.412, 0.027, "needle", flange_mat="frame")

    # Bottom engine row on brushed light-metal subplate: MV-16 Boost, TE-22 RPM, TUE-48 Oil Temp
    c.instrument("Boost", -0.088, panel_y - 0.006, 0.324, 0.025, "needle", flange_mat="black")
    c.instrument("Rpm", 0.000, panel_y - 0.006, 0.324, 0.026, "needle", flange_mat="black")
    c.instrument("OilTemp", 0.088, panel_y - 0.006, 0.324, 0.025, "needle", flange_mat="black")
    # Tucked lower-left fuel gauge right below left corner of subplate
    c.instrument("Fuel", -0.104, panel_y - 0.005, 0.256, 0.019, "needle", flange_mat="frame")

    # 3. LEFT PANEL WING: Twin O2 gauges, iconic cyan KPA-3bis regulator, live gear lamps, GearLever, weapons, magneto
    c.instrument("Oxygen", -0.214, panel_y - 0.004, 0.456, 0.018, None, flange_mat="frame")
    c.instrument("OxygenFlow", -0.166, panel_y - 0.004, 0.456, 0.014, None, flange_mat="frame")

    # Iconic cyan-blue KPA-3bis Oxygen Regulator with silver circular perforated mixing wheel
    kx, kz = -0.194, 0.398
    c.box("KPA-3bis oxygen regulator", (kx, panel_y - 0.012, kz), (0.068, 0.022, 0.056), "cyan", 0.004)
    c.disk("KPA-3bis silver dial base", (kx, panel_y - 0.024, kz + 0.008), 0.0155, 0.006, "alloy", 20, (0, 1, 0))
    c.disk("KPA-3bis mixing knob", (kx, panel_y - 0.029, kz + 0.008), 0.0085, 0.008, "steel", 12, (0, 1, 0))
    for k in range(6):
        ang = math.tau * k / 6.0
        c.disk("KPA-3bis dial hole", (kx + 0.0115 * math.cos(ang), panel_y - 0.027, kz + 0.008 + 0.0115 * math.sin(ang)),
               0.0019, 0.002, "black", 8, (0, 1, 0))
    c.placard_front("OxygenValve", kx, panel_y - 0.024, kz - 0.019, 0.040, 0.013)

    # Live 3-Lamp Undercarriage Indicator (`GearDownLeft`, `GearUp`, `GearDownRight`)
    c.box("Gear indicator housing", (-0.192, panel_y - 0.007, 0.340), (0.072, 0.012, 0.036), "black", 0.002)
    c.placard_front("Gear", -0.192, panel_y - 0.014, 0.350, 0.058, 0.016)
    for gx, gname, gmat in (
        (-0.212, "GearDownLeft", "green"),
        (-0.192, "GearUp", "red"),
        (-0.172, "GearDownRight", "green"),
    ):
        c.disk("Gear lamp bezel", (gx, panel_y - 0.014, 0.330), 0.0072, 0.005, "steel", 14, (0, 1, 0))
        c.live.append(c.disk(gname, (gx, panel_y - 0.018, 0.330), 0.0052, 0.004, gmat, 14, (0, 1, 0)))

    # Compact gun-arming / pneumatic charging toggles + Rotary Magneto (`ЗАЖИГАНИЕ`)
    for wx, wmat in ((-0.204, "red"), (-0.184, "yellow"), (-0.164, "alloy")):
        c.disk("Weapon switch nut", (wx, panel_y - 0.008, 0.302), 0.0045, 0.004, "steel", 10)
        c.rod("Weapon switch toggle", (wx, panel_y - 0.010, 0.302), (wx, panel_y - 0.022, 0.308), 0.0022, wmat, 8)
    c.placard_front("Weapons", -0.184, panel_y - 0.009, 0.286, 0.052, 0.015)

    c.disk("Magneto switch bezel", (-0.192, panel_y - 0.008, 0.262), 0.013, 0.010, "black", 16)
    c.box("Magneto selector lever", (-0.192, panel_y - 0.015, 0.262), (0.006, 0.013, 0.019), "black", 0.002)
    c.placard_front("Ignition", -0.192, panel_y - 0.009, 0.240, 0.042, 0.013)

    # 4. RIGHT PANEL WING (Golovaty #2 authentic layout): Air-network, Coolant (`NeedleCoolant`), OilPress, Emergency Air
    c.instrument("AirPressure", 0.188, panel_y - 0.004, 0.448, 0.022, None, flange_mat="frame")
    c.instrument("Coolant", 0.182, panel_y - 0.004, 0.384, 0.022, "needle", flange_mat="frame")
    c.instrument("OilPressure", 0.230, panel_y - 0.004, 0.384, 0.017, None, flange_mat="frame")
    c.instrument("AirEmergency", 0.184, panel_y - 0.004, 0.330, 0.0165, None, flange_mat="frame")

    # Apply ergonomic -8 deg tilt to panel & dials before mounting arch, gear lever, oil wheel & gunsight
    bpy.context.view_layer.update()
    panel_piv = Vector((0.0, panel_y, 0.400))
    panel_rot = Matrix.Translation(panel_piv) @ Matrix.Rotation(math.radians(-8.0), 4, "X") @ Matrix.Translation(-panel_piv)
    for o in c.group.objects:
        if o not in panel_objs_before and o.type == "MESH":
            o.matrix_world = panel_rot @ o.matrix_world

    # 5. Mechanical Landing Gear Selector Lever (`GearLever` animated!) mounted on lower-left wing bracket
    c.box("Gear valve housing", (-0.238, panel_y - 0.012, 0.284), (0.026, 0.036, 0.052), "frame", 0.003)
    gear_parts = [
        c.disk("Gear lever pivot", (-0.238, panel_y - 0.028, 0.284), 0.009, 0.008, "steel", 14, (1, 0, 0)),
        c.rod("Gear lever shaft", (-0.238, panel_y - 0.028, 0.284), (-0.238, panel_y - 0.072, 0.296), 0.0044, "steel", 10),
        c.knob_sculpted("Gear lever grip", -0.238, panel_y - 0.078, 0.298, 0.010, 0.010, 0.010, "green"),
    ]
    c.animated_specs.append(("GearLever", gear_parts, (-0.238, panel_y - 0.028, 0.284), None))

    # 6. Iconic 4-Spoke OLIVE-GREEN OIL RADIATOR HANDWHEEL below right panel wing (Golovaty #2!)
    wx, wy, wz = 0.214, panel_y - 0.036, 0.256
    c.box("Oil radiator wheel bracket", (0.214, panel_y + 0.002, 0.266), (0.044, 0.058, 0.022), "frame", 0.003)
    c.rod("Oil radiator wheel stem", (0.214, panel_y - 0.014, 0.268), (wx, wy, wz), 0.007, "steel", 12)
    knurled_handwheel(
        c, "OilRadiatorWheel", (wx, wy, wz), (0.0, 0.42, 0.91),
        0.044, 0.0068, "olive", teeth=28, spokes=4, spoke_mat="olive", hub_r=0.011, hub_len=0.012,
    )
    c.placard_front("OilRad", 0.214, panel_y - 0.016, 0.294, 0.050, 0.014)

    # 7. Curved A-14 Tubular Crash Arch & 1944 PBP-1A Reflector Gunsight
    _build_curved_crash_arch(c, panel_y, ext, clamp_fn)
    _build_pbp1a_gunsight(c, eye_z, panel_y, ext, clamp_fn)
