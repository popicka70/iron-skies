"""Authentic 1941-42 Yakovlev Yak-1 (Series 1-69) 3-wing instrument panel, curved cord-wrapped
tubular upper arch with stitched leather crash pad, and olive-khaki PBP-1 reflector sight
(Spec 0150 CKP-03, CKP-04, CKP-11; Protected ADR-0015).

Retains 100% of ``FighterCockpit.cs`` ``Fit.VvsFighter`` required animated node names cleanly:
- Visible 3x3 central board: VD-12 Altimeter (NeedleAltitude + NeedleAltitudeThousands),
  top-center KI-11 Magnetic Compass (DirectionCard), MV-12 Boost (NeedleBoost),
  US-800 ASI (NeedleAirspeed), UP-2 Turn & Slip (NeedleTurn + SlipBall), TE-22 RPM (NeedleRpm),
  AChS-1 Clock, TUE-48 Oil Temp (NeedleOilTemp), TVE-41 Coolant Temp (NeedleCoolant).
- Left wing: live Fuel gauge (NeedleFuel), rotary Magneto switch, vertical wooden gun-cocking
  handle, red pneumatic charging levers, PBP-1 dimmer rheostat.
- Right wing: vertical wooden gun-cocking handle, red pneumatic charging lever, 3 live red/green
  VVS gear status lamps (GearUp / GearDownLeft / GearDownRight), OilPressure gauge, RSI-4 jack.
- Non-Yak-1 contract-required nodes (HorizonBall, NeedleClimb) parked cleanly inside solid
  instrument panel carrier backing (zero visible AGP-2 or VR-30).
"""

from __future__ import annotations

import math
from mathutils import Vector

from aircraft_common import join_meshes

# Panel sits slightly closer under windscreen bow (y=+0.040) eliminating deep flat-black deck shelf (CKP-11)
PANEL_Y = 0.040
PANEL_XZ = [
    (-.278, .286), (.278, .286), (.292, .385), (.276, .474),
    (.220, .534), (.135, .568), (-.135, .568), (-.220, .534),
    (-.276, .474), (-.292, .385),
]


def build_panel_and_sight(c) -> None:
    """Build authentic 3-wing Yak-1 matte-black panel, curved arch bar & olive-khaki PBP-1."""
    py = PANEL_Y

    # 1. Main Matte-Black 3-Wing Instrument Board (NO museum nameplate, NO towel bar, NO rubber sausage)
    c.plate("Instrument panel carrier", PANEL_XZ, py, .022, "panel", .004)
    # 1-sided panel face (Yak1CockpitPanelFace) required by cockpit_geometry.toml [pilot]
    face_verts = [(x, py - 0.002 + (z - .286) * 0.06, z) for x, z in PANEL_XZ]
    c.mesh("Instrument panel face", face_verts, [tuple(range(len(PANEL_XZ)))], "panel_face")

    # Subtle recessed border dividing the central 3x3 board from left/right wings (no protruding thick block)
    center_xz = [(-.132, .308), (.132, .308), (.132, .548), (.112, .562), (-.112, .562), (-.132, .548)]
    c.plate("Central instrument board", center_xz, py - .007, .009, "blind", .002)
    for x, z in ((-.124, .318), (.124, .318), (.106, .553), (-.106, .553)):
        c.screw((x, py - .010, z), .0024)

    # 2. Curved A-14 Tubular Upper Arch Bar + Braided Olive Cord Grips + Stitched Brown Leather Crash Pad
    arch_pts = []
    for i in range(21):
        u = -1.0 + 2.0 * i / 20.0
        ax = u * 0.278
        az = 0.578 - 0.095 * (u * u) - 0.015 * (u ** 4)
        ay = py - 0.012 + 0.024 * (u * u)
        arch_pts.append((ax, ay, az))
    c.tube("Panel upper tubular arch", arch_pts, .0115, "tubular", 4)
    # Braided olive-drab grip cord wraps on both upper outer shoulders (sim_il2_yak1_s69_cockpit_straight_4k.jpg)
    for sl in (slice(1, 7), slice(14, 20)):
        c.tube("Arch cord grip wrap", arch_pts[sl], .0142, "cord", 4)
    # Central stitched dark-brown leather forehead crash pad mounted cleanly onto arch crown
    pad_pts = []
    for i in range(11):
        u = -1.0 + 2.0 * i / 10.0
        px = u * 0.072
        pz = 0.596 - 0.008 * (u * u)
        pad_pts.append((px, py - 0.018 + 0.006 * (u * u), pz))
    c.tube("Panel forehead crash pad", pad_pts, .020, "leather", 4)
    for sx in (-0.068, 0.068):
        c.disk("Crash pad end collar", (sx, py - 0.013, 0.588), .017, .006, "steel", 14, (1, 0, 0))

    # 3. Authentic Yak-1 Series 1-69 3x3 Central Instrument Panel
    #    Top: VD-12 Altimeter, KI-11 Magnetic Compass, MV-12 Boost
    #    Mid: US-800 Airspeed, UP-2 Turn & Slip, TE-22 RPM
    #    Bot: AChS-1 Clock, TUE-48 Oil Temp, TVE-41 Coolant Temp
    gy_c = py - .011
    central_gauges = (
        ("Altitude", -.086, .510, .031, "needle"),
        ("Direction", 0.000, .512, .033, "card"),
        ("Boost", .086, .510, .031, "needle"),
        ("Airspeed", -.086, .432, .032, "needle"),
        ("Turn", 0.000, .432, .032, "needle"),
        ("Rpm", .086, .432, .032, "needle"),
        ("Clock", -.086, .354, .028, None),
        ("OilTemp", 0.000, .354, .029, "needle"),
        ("Coolant", .086, .354, .029, "needle"),
    )
    for name, x, z, r, action in central_gauges:
        c.instrument(name, x, gy_c, z, r, action, bezel_mat="black")

    # KI-11 top-center compass hooded rectangular drum-window bezel framing live DirectionCard (R1-11)
    join_meshes("KI-11 compass hood", [
        c.box("KI-11 drum hood top", (0.000, gy_c - .016, .534), (.058, .012, .015), "black", .002),
        c.box("KI-11 drum hood bot", (0.000, gy_c - .015, .490), (.058, .010, .015), "black", .002),
        c.box("KI-11 drum side L", (-.027, gy_c - .015, .512), (.008, .010, .052), "black", .0015),
        c.box("KI-11 drum side R", (.027, gy_c - .015, .512), (.008, .010, .052), "black", .0015),
        c.rod("KI-11 lubber wire", (0.000, gy_c - .016, .492), (0.000, gy_c - .016, .532), .0010, "yellow", 8),
    ], c.group)

    # VD-12 Altimeter 1000-m sub-dial & live thousands needle
    c.face("Altimeter thousands inset", (-.086, gy_c - .009, .497), .0105, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-.086, gy_c - .012, .497), .0105, .0008)

    # Live SlipBall seated inside UP-2 Turn & Slip bottom curved glass raceway (center of 3x3 board)
    c.live.append(c.disk("SlipBall", (0.000, gy_c - .012, .418), .0034, .005, "ink", 16))
    # AChS-1 chronograph winding/set crown knob
    c.disk("Clock winding crown", (-.110, gy_c - .011, .332), .0048, .010, "steel", 12, (0, 1, 0))

    # 4. Left & Right Panel Wings: authentic Yak-1 mechanical & electrical fittings
    gy_w = py - .004
    # Twin vertical lacquered wooden mechanical gun-cocking handles along outer shoulders of 3x3 board
    for side in (-1, 1):
        hx = side * 0.146
        c.rod("Gun cocking guide rod", (hx, gy_w - .004, .415), (hx, gy_w - .004, .528), .0040, "steel", 10)
        c.box("Gun cocking mount block", (hx, gy_w - .002, .416), (.020, .016, .018), "frame", .002)
        c.box("Gun cocking mount top", (hx, gy_w - .002, .524), (.020, .016, .016), "frame", .002)
        c.rod("Wooden gun cocking handle", (hx, gy_w - .014, .448), (hx, gy_w - .014, .506), .0092, "wood", 14)
        c.disk("Gun handle ferrule top", (hx, gy_w - .014, .507), .0096, .005, "steel", 12, (0, 0, 1))
        c.disk("Gun handle ferrule bot", (hx, gy_w - .014, .447), .0096, .005, "steel", 12, (0, 0, 1))

    # Three authentic flat red horizontal pneumatic gun-charging paddles BELOW the wooden grips (R1-11):
    # 1 below LEFT wooden charging grip, 2 below RIGHT wooden charging grip (sim_il2_yak1_panel_controls_4k.jpg)
    for lx, lz in ((-.166, .392), (.166, .392), (.220, .392)):
        c.box("Pneumatic charger base", (lx, gy_w - .003, lz), (.020, .012, .016), "frame", .002)
        c.disk("Pneumatic charger pivot", (lx, gy_w - .010, lz), .0055, .008, "steel", 10, (0, 1, 0))
        c.box("Pneumatic charger paddle", (lx, gy_w - .014, lz), (.030, .007, .009), "red", .002)

    # Left lower wing: live Fuel gauge (NeedleFuel), rotary Magneto switch (0-1-2-1+2), PBP-1 rheostat
    c.instrument("Fuel", -.186, gy_w, .348, .024, "needle", bezel_mat="black")
    mx, mz = -.224, .414
    c.disk("Magneto switch bezel", (mx, gy_w - .004, mz), .017, .008, "black", 18)
    c.box("Magneto rotary pointer", (mx, gy_w - .011, mz), (.024, .008, .006), "bakelite_brown", .0015, rotation=(0, .45, 0))
    c.placard_front("Magneto", mx, gy_w - .005, mz - .025, .042, .015)
    c.disk("PBP-1 dimmer rheostat", (-.242, gy_w - .006, .348), .011, .012, "black", 16)
    c.disk("PBP-1 rheostat cap", (-.242, gy_w - .013, .348), .005, .004, "steel", 12)

    # Right lower wing: authentic VVS hooded 3-lamp Landing Gear Status Indicator (GearUp / GearDownLeft / GearDownRight)
    gx, gz = .194, .426
    c.box("Gear lamp bezel housing", (gx, gy_w - .005, gz), (.058, .016, .030), "black", .003)
    c.box("Gear lamp anti-glare hood", (gx, gy_w - .014, gz + .013), (.056, .018, .004), "frame", .001)
    for lx, lz, lname, mat_k in (
        (gx - .017, gz - .003, "GearDownLeft", "green"),
        (gx, gz + .005, "GearUp", "red"),
        (gx + .017, gz - .003, "GearDownRight", "green"),
    ):
        c.live.append(c.disk(lname, (lx, gy_w - .014, lz), .0046, .005, mat_k, 16))
        c.disk("Gear lamp rim", (lx, gy_w - .012, lz), .0062, .003, "steel", 14)
    c.placard_front("GearLamps", gx, gy_w - .005, gz - .024, .044, .015)

    # Auxiliary Oil Pressure gauge & lower-right RSI-4 intercom jack / toggle switch
    c.instrument("OilPressure", .192, gy_w, .338, .023, None, bezel_mat="black")
    c.disk("Starter push button", (.242, gy_w - .006, .372), .0085, .010, "steel", 14)
    c.disk("Starter button cap", (.242, gy_w - .012, .372), .0060, .006, "black", 12)

    # 5. Contract-parked hidden nodes (FighterCockpit.cs Fit.VvsFighter requires HorizonBall & NeedleClimb;
    #    real Yak-1 Series 1-69 has neither AGP-2 nor VR-30 -> park cleanly inside solid panel carrier!)
    park_y = py + 0.011  # strictly inside solid 22 mm Instrument panel carrier (y in [py, py+0.022])
    c.live.append(c.face("HorizonBall", (0.000, park_y, .432), .003, None))
    c.needle("NeedleClimb", (0.000, park_y, .432), .003, .0006)

    # 6. Authentic Olive-Khaki PBP-1 Reflector Sight (CKP-04 & CKP-11)
    #    Mounted tightly onto the curved upper panel arch directly above forehead crash pad,
    #    with prominent brushed-silver left range/wingspan drum dial & twin thin iron backup sights!
    #    ReflectorPane strictly centered on eye boreline (0.000, 0.010, 0.720) -> 0.0 mm delta!
    sy, sz = 0.010, 0.720
    # Cast olive-khaki pedestal bracket tucked cleanly behind/above forehead crash pad (smooth leather front!)
    c.box("PBP-1 arch clamp", (0.0, py + .012, .608), (.036, .026, .020), "olive", .003)
    for side in (-1, 1):
        c.rod("PBP-1 support strut", (side * .014, py + .006, .612), (side * .014, sy + .016, .646), .0050, "olive", 12)

    # Cylindrical olive-khaki lamp & collimator body (authentic slim PBP-1 silhouette, NOT blocky black box!)
    c.disk("PBP-1 lower lamp drum", (0.0, sy + .010, .636), .024, .052, "olive", 24, (0, 1, 0))
    c.disk("PBP-1 lamp cap aft", (0.0, sy - .015, .636), .020, .012, "olive", 24, (0, 1, 0))
    c.disk("PBP-1 bulb cap screw", (0.0, sy - .022, .636), .007, .005, "steel", 12, (0, 1, 0))
    c.disk("PBP-1 collimator barrel", (0.0, sy, .664), .021, .034, "olive", 28, (0, 0, 1))
    c.box("PBP-1 head casting", (0.0, sy, .678), (.072, .048, .014), "olive", .003)
    c.disk("PBP-1 projector lens", (0.0, sy, .686), .017, .004, "refl_edge", 24, (0, 0, 1))

    # Signature LEFT-SIDE brushed-silver circular calibrated range/wingspan drum + knurled thumbwheel
    # Angled aft toward pilot eye so pilot reads the white wingspan marks cleanly (sim_il2_yak1_s69_pilot_eye_gunsight_4k.jpg)
    dx_drum, dy_drum, dz_drum = -.035, sy - .012, .658
    c.disk("PBP-1 range drum housing", (dx_drum, dy_drum, dz_drum), .0185, .012, "alloy", 24, (0, 1, 0))
    c.face_oriented("PBP-1 range drum scale", (dx_drum, dy_drum - .0065, dz_drum), .0170, (0, -1, 0), (0, 0, 1), "Pbp1Drum")
    c.disk("PBP-1 range knob", (dx_drum - .016, dy_drum + .002, dz_drum), .0070, .012, "black", 14, (1, 0, 0))
    # Right-side sun-filter flip knob
    c.disk("PBP-1 filter knob", (.036, sy + .004, .666), .0065, .010, "black", 14, (1, 0, 0))

    # Authentic SINGLE LEFT-SIDE compact ring-and-bead backup sight mounted directly onto PBP-1 housing (R1-04)
    # (NO duplicate right ring, NO tall vertical poles running down to the glare deck!)
    bx = -0.044
    join_meshes("Backup sight assembly", [
        c.box("Backup sight bracket", (bx + .008, sy - .004, .678), (.022, .036, .008), "olive", .0015),
        c.rod("Backup sight rear stalk", (bx, sy - .016, .678), (bx, sy - .016, .712), .0018, "frame", 8),
        c.tube("Backup sight iron ring", [
            (bx + .0072 * math.cos(math.tau * i / 16), sy - .016, .719 + .0072 * math.sin(math.tau * i / 16))
            for i in range(17)
        ], .0013, "frame", 2),
        c.rod("Backup sight fwd arm", (bx, sy - .004, .678), (bx, sy + .046, .678), .0024, "olive", 8),
        c.rod("Backup sight front pin", (bx, sy + .046, .678), (bx, sy + .046, .719), .0015, "frame", 8),
    ], c.group)

    # Rounded-top combiner glass (`ReflectorPane`) with exact vertex centroid on (0.0, 0.010, 0.720)
    # Matching 7 evenly spaced bottom vertices against 7 curved top-arch vertices keeps Δz = 0.0 mm!
    rw = 0.041
    bot_edge = [
        (-rw * (1.0 - 2.0 * i / 6.0), sy - .0255, sz - .0255)
        for i in range(7)
    ]
    top_arch = [
        (+rw, sy + .012, sz + .012),
        (+rw * 0.76, sy + .022, sz + .022),
        (+rw * 0.38, sy + .027, sz + .027),
        (0.0, sy + .029, sz + .029),
        (-rw * 0.38, sy + .027, sz + .027),
        (-rw * 0.76, sy + .022, sz + .022),
        (-rw, sy + .012, sz + .012),
    ]
    # Shift by tiny mean offset so exact vertex average is literally (0.0, sy, sz)
    all_pts = bot_edge + top_arch
    dz_err = sum(p[2] for p in all_pts) / len(all_pts) - sz
    refl_pts = [(x, y - dz_err, z - dz_err) for x, y, z in all_pts]
    c.pane("ReflectorPane", refl_pts)
    rn = Vector((0.0, -1.0, 1.0)).normalized()
    refl_back = [tuple(Vector(p) - rn * 0.0030) for p in refl_pts]
    n_rp = len(refl_pts)
    # Only draw green-tinted glass thickness edge along right side (6->7), top arch (7..13) & left side (13->0),
    # leaving bottom edge (0..6) cleanly embedded without an asymmetric ribbon across the combiner glass.
    edge_faces = [(i, (i + 1) % n_rp, n_rp + (i + 1) % n_rp, n_rp + i) for i in range(6, n_rp)]
    c.mesh("Reflector glass edge", [*refl_pts, *refl_back], edge_faces, "refl_edge", smooth=False)

    # Slim sculpted olive-khaki side reflector forks cradling the combiner glass
    for side in (-1, 1):
        px = side * (rw + 0.0018)
        c.slab("PBP-1 reflector fork", [Vector((px - .0016, y, z)) for y, z in (
            (sy - .024, .676), (sy + .018, .676), (sy + .016, .704), (sy + .010, .718), (sy - .026, .696))],
               Vector((.0032, 0.0, 0.0)), "olive")
