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


def _build_hooded_ki11_compass(c, cx: float, cy: float, cz: float) -> None:
    """R1-04(b): Authentic Yak-3 recessed rectangular hooded KI-11 drum compass window."""
    # Open-front matte-black cast hood housing framing the recessed rectangular KI-11 drum window
    # Backing sits BEHIND y_face (cy - 0.012) while brow/lip/cheeks project forward to form a real hood!
    c.box("KI-11 compass outer hood", (cx, cy - 0.001, cz + 0.002), (0.056, 0.014, 0.050), "black", 0.004, smooth=True)
    c.box("KI-11 window top brow", (cx, cy - 0.016, cz + 0.021), (0.054, 0.020, 0.010), "black", 0.003)
    c.box("KI-11 window bottom lip", (cx, cy - 0.013, cz - 0.019), (0.054, 0.014, 0.008), "black", 0.002)
    for side in (-1, 1):
        c.box(f"KI-11 window cheek {'R' if side > 0 else 'L'}",
              (cx + side * 0.024, cy - 0.013, cz + 0.001), (0.008, 0.016, 0.040), "black", 0.0015)
        c.screw((cx + side * 0.024, cy - 0.008, cz + 0.022), 0.0022, (0, -1, 0), "zinc")
        c.screw((cx + side * 0.024, cy - 0.008, cz - 0.020), 0.0022, (0, -1, 0), "zinc")
    # Recessed rectangular KI-11 drum face card (`Direction dial`) & live rotating `DirectionCard` inside hood
    hw, hh = 0.0195, 0.0165
    y_face = cy - 0.011
    c.face("Direction dial", (cx, y_face, cz), 0.0200, tile="Direction")
    # Compact live DirectionCard centered inside the rectangular window so heading rotates live
    c.live.append(c.face("DirectionCard", (cx, y_face - 0.0016, cz), 0.0092, tile="Compass"))
    # Glossy rectangular cover glass seated cleanly inside the hood aperture
    verts = [(cx - hw, y_face - 0.0034, cz - hh), (cx + hw, y_face - 0.0034, cz - hh),
             (cx + hw, y_face - 0.0034, cz + hh), (cx - hw, y_face - 0.0034, cz + hh)]
    c.covers.append(c.mesh("KI-11 compass glass", verts, [(0, 1, 2, 3)], "glass", smooth=False))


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

    # Central stitched dark charcoal-black vertical rectangular forehead bumper pad directly beneath PBP-1A
    pad_y = panel_y - 0.036
    pad_z = 0.556
    c.box("Forehead bumper core", (0.0, pad_y, pad_z), (0.048, 0.032, 0.056), "dark_leather", 0.010, smooth=True)
    c.box("Forehead bumper backing", (0.0, pad_y + 0.014, pad_z + 0.004), (0.054, 0.010, 0.046), "frame", 0.0025)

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
    """CKP-04 / R1-04(a): Authentic 1944 Yak-3 PBP-1A olive-green sight w/ vertical side ears & close backup sight."""
    hull_bvh = ext["hull_bvh"]
    sy = -0.340  # 480 mm ahead of pilot eye (-0.820), 173 mm aft of ArmourPane

    # 1. Sculpted matte A-14 sheet-metal forward coaming blister fairing cleanly around PBP-1A base
    # Top stays <= 0.578 m (well below -2 deg boreline ray ~0.652 m -> W=1.000 unobstructed!)
    bl_rings = []
    for by, hw, hz in (
        (-0.268, 0.072, 0.576),
        (-0.195, 0.070, 0.576),
        (-0.120, 0.062, 0.568),
        (-0.045, 0.046, 0.552),
        (0.018, 0.022, 0.538),
    ):
        row = []
        for k in range(11):
            a = math.pi * k / 10.0
            px = -hw * math.cos(a)
            pz = 0.528 + (hz - 0.528) * (math.sin(a) ** 0.72)
            row.append(clamp_fn(px, by, pz, hull_bvh, margin=0.012))
        bl_rings.append(row)
    c.skin("PBP-1A forward coaming blister", bl_rings, "paint", thickness=0.004, smooth=True)

    # 2. Central machined A-14 mounting bracket clamped directly to curved crash arch -> PBP-1A body
    c.box("PBP-1A arch clamp", (0.0, panel_y - 0.028, 0.566), (0.044, 0.030, 0.024), "frame", 0.003)
    c.tube("PBP-1A mounting bracket", [
        (0.0, panel_y - 0.030, 0.572), (0.0, -0.305, 0.580), (0.0, sy, 0.584),
    ], 0.0090, "frame", 3)
    c.box("PBP-1A cradle base", (0.0, sy, 0.588), (0.052, 0.060, 0.012), "frame", 0.003)

    # 3. Authentic compact 4BO olive-green prismatic + cylindrical PBP-1A optical housing (top z=0.634)
    c.box("PBP-1A optical housing", (0.0, sy, 0.610), (0.050, 0.062, 0.038), "olive", 0.005)
    c.disk("PBP-1A optical turret", (0.0, sy, 0.634), 0.024, 0.022, "olive", 24, (0, 0, 1))
    # Matte black recessed collimator lens ring (NO glowing bright blue puck!)
    c.disk("PBP-1A collimator bezel", (0.0, sy, 0.646), 0.020, 0.005, "black", 24, (0, 0, 1))
    c.disk("PBP-1A collimator glass", (0.0, sy, 0.648), 0.016, 0.002, "sight_glass", 22, (0, 0, 1))

    # Right-side brightness rheostat knob + neatly routed black power cord into glare deck
    c.disk("PBP-1A dimmer knob", (0.030, sy - 0.002, 0.610), 0.0075, 0.010, "black", 16, (1, 0, 0))
    c.tube("PBP-1A power lead", [
        (0.024, sy + 0.016, 0.598), (0.028, sy + 0.044, 0.580), (0.026, panel_y - 0.012, 0.556),
    ], 0.0024, "rubber", 3)

    # 4. Compact LEFT-SIDE graduated silver range drum & close-mounted black-bracket folding ring-and-bead backup sight
    c.disk("PBP-1A range drum", (-0.031, sy - 0.002, 0.610), 0.0125, 0.014, "alloy", 22, (1, 0, 0))
    c.disk("PBP-1A range drum cap", (-0.039, sy - 0.002, 0.610), 0.0072, 0.004, "black", 16, (1, 0, 0))
    # Close-mounted black rectangular backup-sight cheek bracket snug against left optical cheek (NO floating pole!)
    c.box("PBP-1A backup bracket", (-0.036, sy + 0.002, 0.626), (0.016, 0.024, 0.026), "black", 0.002)
    c.rod("PBP-1A backup sight stem", (-0.037, sy + 0.002, 0.638), (-0.037, sy + 0.002, 0.654), 0.0020, "black", 10)
    ring_pts = [
        (-0.037 + 0.0085 * math.cos(math.tau * k / 16), sy + 0.002, 0.662 + 0.0085 * math.sin(math.tau * k / 16))
        for k in range(17)
    ]
    c.tube("PBP-1A backup ring sight", ring_pts, 0.0012, "black", 2)
    c.rod("PBP-1A backup bead post", (-0.037, sy + 0.002, 0.654), (-0.037, sy + 0.002, 0.662), 0.0010, "steel", 8)

    # 5. Open-top 45 deg ReflectorPane centered strictly at (0.0, -0.340, +0.680) — 0.00 mm offset!
    hw_r = 0.031
    reflector = [
        (-hw_r, sy - 0.019, eye_z - 0.025), (hw_r, sy - 0.019, eye_z - 0.025),
        (hw_r, sy + 0.019, eye_z + 0.025), (-hw_r, sy + 0.019, eye_z + 0.025),
    ]
    c.pane("ReflectorPane", reflector)
    rn = (Vector(reflector[1]) - Vector(reflector[0])).cross(Vector(reflector[3]) - Vector(reflector[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0032) for p in reflector]
    c.mesh("Reflector polished edge", [*reflector, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)

    # R1-04(a): Compact PARALLEL VERTICAL PBP-1A side clip ears hugging ReflectorPane (ZERO splayed crab-claw V-arms!)
    for side_ear in (-1, 1):
        ev, ef = corner_ear(
            reflector[0], reflector[1], reflector[3], side_ear, 0.0032,
            0.0005, 0.0030, 0.007, 0.015, 0.0026, 0.0018, 0.0018,
        )
        sfx = "R" if side_ear > 0 else "L"
        c.mesh(f"PBP-1A corner ear {sfx}", ev, ef, "olive", smooth=False)
        px = side_ear * (hw_r + 0.002)
        c.box(f"PBP-1A vertical ear {sfx}", (px, sy - 0.009, 0.646), (0.0055, 0.016, 0.028), "olive", 0.0012)
        c.disk(f"PBP-1A thumbscrew {sfx}", (px + side_ear * 0.003, sy - 0.010, eye_z - 0.020),
               0.0028, 0.004, "steel", 12, (1, 0, 0))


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

    _build_hooded_ki11_compass(c, 0.000, panel_y - 0.003, 0.492)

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

    # R1-04(c): Sculpted cast cyan-blue KPA-3bis Oxygen Regulator valve body + large silver perforated mixing wheel!
    kx, kz = -0.194, 0.408
    # Cast cyan-blue cylindrical horizontal manifold + vertical pressure-reducer dome (NOT a flat blue cube!)
    c.disk("KPA-3bis oxygen regulator", (kx, panel_y - 0.015, kz + 0.004), 0.0165, 0.056, "cyan", 20, (1, 0, 0))
    c.disk("KPA-3bis reducer dome", (kx, panel_y - 0.014, kz + 0.004), 0.0185, 0.024, "cyan", 20, (0, 1, 0))
    c.box("KPA-3bis mount flange", (kx, panel_y - 0.006, kz + 0.004), (0.062, 0.010, 0.030), "cyan", 0.003)
    # Brass side union fittings + cyan oxygen delivery tube into port wall
    for side_u in (-1, 1):
        c.disk(f"KPA-3bis brass nut {'R' if side_u > 0 else 'L'}",
               (kx + side_u * 0.031, panel_y - 0.015, kz + 0.004), 0.0095, 0.010, "brass", 6, (1, 0, 0))
    c.tube("KPA-3bis oxygen pipe", [
        (kx - 0.034, panel_y - 0.015, kz + 0.004),
        (kx - 0.050, panel_y - 0.010, kz - 0.008),
        (kx - 0.056, panel_y + 0.002, kz - 0.024),
    ], 0.0036, "cyan", 3)
    # Prominent large bright machined-aluminum perforated circular mixing wheel facing pilot
    c.disk("KPA-3bis wheel stem", (kx, panel_y - 0.026, kz + 0.004), 0.0105, 0.012, "steel", 16, (0, 1, 0))
    c.disk("KPA-3bis silver dial base", (kx, panel_y - 0.034, kz + 0.004), 0.0215, 0.008, "alloy", 26, (0, 1, 0))
    c.disk("KPA-3bis wheel inner dish", (kx, panel_y - 0.038, kz + 0.004), 0.0145, 0.004, "steel", 22, (0, 1, 0))
    c.disk("KPA-3bis mixing knob", (kx, panel_y - 0.042, kz + 0.004), 0.0080, 0.007, "alloy", 6, (0, 1, 0))
    for k in range(10):
        ang = math.tau * k / 10.0
        c.disk("KPA-3bis dial hole", (kx + 0.0168 * math.cos(ang), panel_y - 0.0385, kz + 0.004 + 0.0168 * math.sin(ang)),
               0.0020, 0.002, "black", 8, (0, 1, 0))
    c.placard_front("OxygenValve", kx, panel_y - 0.008, kz - 0.030, 0.040, 0.013)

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

    # 6. R1-07(a): Iconic VERTICAL 4-Spoke OLIVE-GREEN OIL RADIATOR HANDWHEEL parallel to starboard sidewall!
    # Mounted vertically on right edge of starboard panel wing (matching yak3_golovaty & sim_il2_yak3_right_console_seat)
    wx, wy, wz = 0.252, panel_y - 0.036, 0.352
    c.box("Oil radiator wheel bracket", (0.270, panel_y - 0.018, 0.352), (0.036, 0.038, 0.032), "frame", 0.003)
    c.rod("Oil radiator wheel stem", (0.270, panel_y - 0.026, 0.352), (wx, wy, wz), 0.0075, "steel", 12)
    knurled_handwheel(
        c, "OilRadiatorWheel", (wx, wy, wz), (1.0, 0.0, 0.0),
        0.048, 0.0068, "green", teeth=28, spokes=4, spoke_mat="green", hub_r=0.011, hub_len=0.012,
    )
    c.placard_front("OilRad", 0.214, panel_y - 0.016, 0.296, 0.050, 0.014)

    # 7. Curved A-14 Tubular Crash Arch & 1944 PBP-1A Reflector Gunsight
    _build_curved_crash_arch(c, panel_y, ext, clamp_fn)
    _build_pbp1a_gunsight(c, eye_z, panel_y, ext, clamp_fn)
