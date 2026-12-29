"""Authentic Lavochkin La-7 instrument panel, PBP-1A gunsight & overhead mirror (Spec 0146).

Matches NKAP 1945 Oborongiz Technical Description Фиг. 145 (pp.162-163), Monino Kozhedub
White 27 cockpit photographs (`la7_monino_instrument_panel.jpg`, `la7_monino_pbp1a_gunsight.jpg`),
and spatial cockpit cross-checks:
- Curved tubular steel upper panel arch with twin white compass deviation chart strips.
- Twin prominent RED pneumatic gun-charging handles (`ПНЕВМОПЕРЕЗАРЯДКА`) flanking the arch
  plus twin metal manual charging T-levers.
- Authentic La-7 dial layout (preserving 100% of `FighterCockpit.cs` `Fit.VvsFighter` live
  needles, HorizonBall, SlipBall, DirectionCard & gear lamps):
    Top row:    Clock (far L), Altitude VD-12 (L-ctr), Direction KI-11 (ctr), Course/RPK (R-ctr), Horizon AGP-2 (far R)
    Mid row:    Left Switchboard + Gear Lamps + ПУСК (far L), Airspeed US-800 (L-ctr), Turn-and-Bank + SlipBall (ctr),
                Climb VR-30 (R-ctr), Fuel (far R) + dimmer rheostats
    Bot row:    Ignition ЗАЖИГАНИЕ (far L), Boost MV-16 (L-ctr), Rpm TE-22 (ctr), OilTemp EM-3 (R-ctr), CHT TCT-9 (far R)
- Lower-left angled pneumatic subpanel (Air/Brake/Hydraulic gauges + GearLever + flap indicator)
  and upper-left cast Flap Valve housing (`ЗАКРЫЛКИ`, `FlapLever`).
- Cylindrical olive-grey PBP-1A reflector sight with left-side calibrated range drum, forehead
  padded crash bolster, compact lower combiner mount (`ReflectorPane` 0.00 mm on boreline),
  and thin left-side backup iron ring sight post.

100% original geometry (Protected ADR-0015).
"""

from __future__ import annotations

import math

import bpy
from mathutils import Matrix, Vector

from cockpit_card_audit import pilot_eye_blender
from gunsight_geometry import corner_ear


def build_la7_panel_and_sight(c, ext: dict) -> None:
    """Build authentic Monino/1945-manual La-7 instrument panel, charging levers & PBP-1A sight."""
    panel_y = -0.565
    panel_objs_before = set(c.group.objects)

    # 1. Authentic compact trapezoidal La-7 matte-black crinkle-enamel main instrument panel
    #    Strictly inside fuselage inner walls (|x| <= 0.258 m) — ZERO protruding side blocks!
    main_outline = [
        (-.246, 0.344), (.246, 0.344),
        (.254, 0.455), (.236, 0.566),
        (.176, 0.606), (-.176, 0.606),
        (-.236, 0.566), (-.254, 0.455),
    ]
    c.panel_plate("Main instrument panel", main_outline, panel_y, .016, "panel", "frame", .003)

    # Shock-mounted central flight-instrument subpanel plate (VD-12, KI-11, US-800, Turn-Bank, VR-30)
    blind_outline = [
        (-.132, 0.432), (.132, 0.432),
        (.132, 0.594), (-.132, 0.594),
    ]
    c.panel_plate("Blind-flying subpanel", blind_outline, panel_y - .004, .005, "blind", "frame", .002)

    # Curved tubular A-14 steel structural arch framing top of panel (replaces generic rubber brow!)
    arch_pts = [
        (-.262, panel_y - .014, 0.548),
        (-.210, panel_y - .015, 0.584),
        (-.132, panel_y - .016, 0.614),
        (-.052, panel_y - .017, 0.625),
        (+.052, panel_y - .017, 0.625),
        (+.132, panel_y - .016, 0.614),
        (+.210, panel_y - .015, 0.584),
        (+.262, panel_y - .014, 0.548),
    ]
    c.tube("Panel tubular upper arch", arch_pts, .0115, "steel", 4)
    # Compact inner panel side brackets strictly inside fuselage wall (|x| <= 0.295 m)
    for side in (-1, 1):
        c.box(
            f"Panel inner bracket {'R' if side > 0 else 'L'}",
            (side * .268, panel_y + .018, 0.460),
            (.046, .048, .180),
            "frame", .004,
        )
        for sz in (0.39, 0.47, 0.54):
            c.rivet("Panel mount rivet", (side * .240, panel_y - .001, sz), (0, -1, 0), .0020, "zinc")

    # Twin white compass deviation calibration chart strips tucked under the curved arch
    for side, sfx in ((-1, "L"), (1, "R")):
        c.box(f"Deviation chart backing {sfx}", (side * .098, panel_y + .001, 0.598), (.078, .005, .022), "steel", .001)
        c.placard_front("DeviationChart", side * .098, panel_y - .004, 0.598, 0.074, 0.018)

    # Twin iconic RED pneumatic gun-charging handles (ПНЕВМОПЕРЕЗАРЯДКА) + manual T-levers!
    # Matches la7_monino_instrument_panel.jpg & sim_dcs_la7_panel_straight.jpg
    for side, sfx in ((-1, "L"), (1, "R")):
        # Cast grey mounting bracket clamped to curved arch
        c.box(f"Gun charge bracket {sfx}", (side * .206, panel_y - .018, 0.562), (.028, .024, .030), "frame", .003)
        c.disk(f"Gun charge pivot {sfx}", (side * .206, panel_y - .026, 0.562), .010, .010, "steel", 14, (0, 1, 0))
        # Prominent angled RED handle rising/curving outward beside upper panel corners
        c.tube(
            f"Pneumatic charge red lever {sfx}",
            [
                (side * .206, panel_y - .024, 0.562),
                (side * .216, panel_y - .030, 0.530),
                (side * .220, panel_y - .034, 0.500),
            ],
            .0075, "red", 4,
        )
        c.knob_sculpted(f"Pneumatic charge handle top {sfx}", side * .202, panel_y - .032, 0.588, .009, .008, .016, "red")
        c.rod(f"Pneumatic charge stem {sfx}", (side * .206, panel_y - .026, 0.562), (side * .202, panel_y - .031, 0.582), .0055, "red", 12)
        # Compact manual charging safety lever angled inward from bracket
        c.rod(f"Manual charge lever {sfx}", (side * .206, panel_y - .024, 0.562), (side * .162, panel_y - .024, 0.578), .0042, "steel", 10)
        # Upper arch pneumatic charge tap levers flanking the crash pad
        c.box(f"Arch charge valve {sfx}", (side * .058, panel_y - .018, 0.618), (.018, .022, .020), "steel", .002)
        c.rod(f"Arch charge arm {sfx}", (side * .058, panel_y - .024, 0.616), (side * .066, panel_y - .026, 0.582), .0038, "steel", 10)
        c.placard_front("PneumoCharge", side * .124, panel_y - .021, 0.612, 0.048, 0.014)

    # =========================================================================
    # AUTHENTIC LA-7 DIAL LAYOUT (Фиг. 145 + Monino #27, zero bezel overlaps!)
    # =========================================================================
    # Top row (z = 0.550): Clock, Altitude VD-12, Direction KI-11, Course/RPK, Horizon AGP-2
    c.instrument("Clock", -.168, panel_y - .004, 0.550, .021, None, flange_mat="frame")
    c.instrument("Altitude", -.086, panel_y - .005, 0.550, .028, "needle", flange_mat="frame")
    c.needle("NeedleAltitudeThousands", (-.086, panel_y - .017, 0.550), .028 * .58, width=.0021)
    c.instrument("Direction", .000, panel_y - .005, 0.550, .027, "card", flange_mat="frame")
    # Hooded visor over KI-11 drum compass
    c.box("KI-11 compass hood", (.000, panel_y - .016, 0.572), (.042, .016, .010), "black", .002)
    c.instrument("CourseRpk", +.086, panel_y - .005, 0.550, .026, None, flange_mat="frame")
    c.instrument("Horizon", +.168, panel_y - .004, 0.550, .028, "horizon", flange_mat="frame")

    # Middle row (z = 0.474): Left Switchboard & Gear Lamps, Airspeed US-800, Turn-Bank + SlipBall, Climb VR-30, Fuel
    # Left Electrical & Undercarriage Switchboard Subpanel (matches sim_dcs_la7_left_console.jpg!)
    c.box("Gear indicator housing", (-.178, panel_y - .006, 0.476), (.092, .012, .072), "black", .002)
    c.placard_front("Gear", -.178, panel_y - .013, 0.502, 0.064, 0.018)
    # 5-lamp VVS landing gear indicator cluster (live GearDownLeft / GearUp / GearDownRight + 2 static bezels)
    for gx, gz, gname, gmat, is_live in (
        (-.168, 0.484, "GearUp", "red", True),
        (-.148, 0.484, "GearUpRightLamp", "red", False),
        (-.176, 0.468, "GearDownLeft", "green", True),
        (-.160, 0.468, "GearDownTailLamp", "green", False),
        (-.144, 0.468, "GearDownRight", "green", True),
    ):
        c.disk("Gear lamp bezel", (gx, panel_y - .014, gz), .0062, .005, "steel", 14, (0, 1, 0))
        lamp = c.disk(gname, (gx, panel_y - .017, gz), .0045, .004, gmat, 14, (0, 1, 0))
        if is_live:
            c.live.append(lamp)
    # 6 electrical toggle switches (Pitot, Nav, Radio, UV, Battery, Landing light) + ПУСК starter bar
    for row_z in (0.484, 0.464):
        for col_x in (-.212, -.198, -.186):
            c.disk("Toggle nut", (col_x, panel_y - .013, row_z), .0035, .003, "steel", 10, (0, 1, 0))
            c.rod("Toggle bat", (col_x, panel_y - .014, row_z), (col_x, panel_y - .022, row_z + .004), .0016, "alloy", 8)
    c.box("Pusk starter guard", (-.156, panel_y - .015, 0.450), (.036, .009, .011), "steel", .002)

    c.instrument("Airspeed", -.086, panel_y - .005, 0.474, .028, "needle", flange_mat="frame")
    # Center Turn-and-Bank Indicator (live NeedleTurn + live SlipBall directly below!)
    c.instrument("TurnBank", .000, panel_y - .005, 0.474, .028, None, flange_mat="frame")
    c.needle("NeedleTurn", (.000, panel_y - .015, 0.476), .028 * .62, width=.0020)
    c.box("Slip inclinometer housing", (.000, panel_y - .014, 0.459), (.038, .007, .010), "black", .002)
    c.rod("Slip glass tube", (-.015, panel_y - .018, 0.459), (+.015, panel_y - .018, 0.459), .0034, "sight_glass", 12)
    slip_ball = c.knob_sculpted("SlipBall", .000, panel_y - .019, 0.459, .0034, .0034, .0034, "ink")
    c.live.append(slip_ball)

    c.instrument("Climb", +.086, panel_y - .005, 0.474, .028, "needle", flange_mat="frame")
    c.instrument("Fuel", +.168, panel_y - .004, 0.474, .025, "needle", flange_mat="frame")
    # Starboard dimmer rheostat knobs & fuel switch beside Fuel gauge (Фиг. 145 #39/#40/#41)
    for rz in (0.488, 0.460):
        c.disk("Rheostat base", (.214, panel_y - .008, rz), .0095, .008, "black", 14, (0, 1, 0))
        c.disk("Rheostat knob", (.214, panel_y - .016, rz), .0075, .010, "black", 14, (0, 1, 0))

    # Bottom row (z = 0.398): Magneto Ignition Switch, Boost MV-16, Rpm TE-22, OilTemp EM-3, CHT TCT-9
    # Authentic rotary ЗАЖИГАНИЕ magneto switch (0 / 1 / 2 / 1+2) at bottom-left
    c.disk("Magneto switch bezel", (-.168, panel_y - .008, 0.398), .022, .010, "black", 20, (0, 1, 0))
    c.box("Magneto switch wing", (-.168, panel_y - .013, 0.398), (.008, .012, .028), "steel", .002, (0, math.radians(28), 0))
    c.placard_front("Ignition", -.168, panel_y - .009, 0.365, 0.064, 0.016)

    c.instrument("Boost", -.086, panel_y - .004, 0.398, .027, "needle", flange_mat="frame")
    c.instrument("Rpm", .000, panel_y - .004, 0.398, .027, "needle", flange_mat="frame")
    c.instrument("OilTemp", +.086, panel_y - .004, 0.398, .026, "needle", flange_mat="frame")
    c.instrument("Coolant", +.168, panel_y - .004, 0.398, .023, "needle", flange_mat="frame")

    # Starboard lower-panel radio & lighting switch extension tab (matches sim_dcs_la7_panel_straight.jpg)
    # Use "frame" material so La7PanelCrackle face-normal audit measures strictly the instrument board plane!
    c.box("Lower right switch tab", (.216, panel_y - .003, 0.368), (.046, .012, .052), "frame", .002)
    for sz in (0.382, 0.356):
        c.disk("Right dimmer knob", (.216, panel_y - .013, sz), .0085, .011, "oxide", 14, (0, 1, 0))

    # Ergonomic -10 deg panel tilt (face normal aiming upward toward pilot eye)
    bpy.context.view_layer.update()
    panel_piv = Vector((0.0, panel_y, 0.485))
    panel_rot = Matrix.Translation(panel_piv) @ Matrix.Rotation(math.radians(-10.0), 4, "X") @ Matrix.Translation(-panel_piv)
    for o in c.group.objects:
        if o not in panel_objs_before and o.type == "MESH":
            o.matrix_world = panel_rot @ o.matrix_world

    # =========================================================================
    # AUTHENTIC CYLINDRICAL PBP-1A REFLECTOR GUNSIGHT + CRASH PAD + RANGE DRUM
    # Centered 0.00 mm on pilot eye boreline (la7_monino_pbp1a_gunsight.jpg!)
    # =========================================================================
    eye = pilot_eye_blender("la7")
    ez = eye.z    # 0.765 m
    sy = -0.655   # 425 mm ahead of pilot eye (-1.080), cleanly behind ArmourPane!

    # Cast grey-green mounting bridge bolted solidly onto glare deck top & panel arch
    c.box("PBP-1A glare deck baseplate", (0.0, -0.520, 0.620), (.076, .056, .016), "frame", .003)
    c.tube(
        "PBP-1A tubular pedestal",
        [(0.0, -0.520, 0.626), (0.0, -0.575, 0.636), (0.0, -0.625, 0.642), (0.0, sy, 0.648)],
        .0110, "frame", 4,
    )
    c.disk("PBP-1A cast collar", (0.0, sy, 0.654), .030, .016, "frame", 24, (0, 0, 1))

    # Cylindrical olive-grey/matte optical tube body (top at z = 0.718 -> 47 mm below boreline!)
    c.disk("PBP-1A optical housing", (0.0, sy, 0.686), .027, .058, "olive_sight", 28, (0, 0, 1))
    c.disk("PBP-1A upper ring", (0.0, sy, 0.716), .029, .010, "olive_sight", 28, (0, 0, 1))
    c.disk("Collimator ferrule", (0.0, sy, 0.722), .023, .008, "steel", 28, (0, 0, 1))
    c.disk("Collimator lens", (0.0, sy, 0.726), .019, .004, "blue", 24, (0, 0, 1))

    # Iconic forehead padded leather/canvas cylindrical crash pad directly behind sight base!
    c.disk("PBP-1A crash pad", (0.0, sy - .022, 0.646), .023, .086, "pad_canvas", 24, (1, 0, 0))
    c.box("PBP-1A crash pad bracket", (0.0, sy - .008, 0.646), (.054, .020, .020), "frame", .003)

    # Iconic left-side knurled circular range/wingspan calibration drum with engraved scale dial!
    c.disk("PBP-1A range drum collar", (-.034, sy + .004, 0.696), .019, .012, "steel", 24, (0, 1, 0))
    c.disk("PBP-1A range drum body", (-.038, sy - .002, 0.696), .017, .006, "black", 24, (0, 1, 0))
    c.face("PBP-1A range drum dial", (-.038, sy - .006, 0.696), .016, tile="RangeDrum")
    c.disk("PBP-1A range knob", (-.038, sy - .011, 0.696), .0065, .010, "black", 20, (0, 1, 0))
    c.disk("PBP-1A right dimmer knob", (.030, sy, 0.688), .008, .010, "black", 16, (1, 0, 0))

    # Slender left-side iron backup ring sight post (sim_dcs_la7_pilot_eye_gunsight.jpg)
    c.rod("PBP-1A backup sight stem", (-.036, sy + .028, 0.696), (-.044, sy + .034, 0.742), .0022, "black", 10)
    c.disk("PBP-1A backup bead", (-.044, sy + .034, 0.744), .0045, .003, "black", 14, (0, 1, 0))

    # Coiled power lead into glare deck
    coil_pts = [(.024, sy + .018, 0.674)] + [
        (.026 + .005 * math.cos(k * math.tau / 6), sy + .024 + k * .014, 0.670 - k * .006)
        for k in range(1, 7)
    ] + [(.024, -0.520, 0.624)]
    c.tube("PBP-1A power cable", coil_pts, .0022, "rubber", 3)

    # Compact beveled 45-deg ReflectorPane centered strictly at (0.0, -0.655, +0.765) — 0.00 mm offset!
    reflector = [
        (-.036, sy - .018, ez - .024), (.036, sy - .018, ez - .024),
        (.036, sy + .018, ez + .024), (-.036, sy + .018, ez + .024),
    ]
    c.pane("ReflectorPane", reflector)
    rn = (Vector(reflector[1]) - Vector(reflector[0])).cross(Vector(reflector[3]) - Vector(reflector[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0032) for p in reflector]
    c.mesh(
        "Reflector polished edge",
        [*reflector, *refl_back],
        [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)],
        "refl_edge",
        smooth=False,
    )
    # Compact lower cradle clips gripping ReflectorPane cleanly (NO clunky crab-claw arms!)
    c.box("PBP-1A combiner saddle", (0.0, sy - .014, 0.728), (.074, .014, .012), "olive_sight", .002)
    for side_ear in (-1, 1):
        ev, ef = corner_ear(
            reflector[0], reflector[1], reflector[3], side_ear, 0.0032,
            0.0005, 0.0034, 0.007, 0.014, 0.0028, 0.0020, 0.0020,
        )
        sfx = "R" if side_ear > 0 else "L"
        c.mesh(f"PBP-1A corner ear {sfx}", ev, ef, "olive_sight", smooth=False)
        px = side_ear * .038
        c.disk("PBP-1A thumbscrew", (px + side_ear * .002, sy - .013, ez - .020), .0034, .004, "steel", 12, (1, 0, 0))
        c.rod(
            f"PBP-1A combiner strut {sfx}",
            (side_ear * .026, sy - .012, 0.716),
            (px, sy - .013, ez - .022),
            .0035, "olive_sight", 10,
        )
