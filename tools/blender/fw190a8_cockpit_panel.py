"""Authentic Fw 190 A-8 3-tier instrument panel, Spant 3, ZSK 244 A-2 & Revi 16B (Spec 0153).

100% original geometry (Protected ADR-0015), consumed by `tools/blender/build_fw190_cockpit.py`.
Solves Spec 0153 cockpit items CKP-01, CKP-02, and CKP-03 while preserving every
`FighterCockpit.cs` `Fit.Fw190` live node and `measure_windscreen_geometry.py` contract.
"""

from __future__ import annotations

import math
from mathutils import Vector

from build_bf109_cockpit import knurled_handwheel, padded_roll, pull_handle
from cockpit_card_audit import pilot_eye_blender
from gunsight_geometry import corner_ear

CARD_AUDIT_ID = "fw190-a8"

# Authentic Fw 190 A-8 boomerang-arched Hauptgerätebrett silhouette:
# Central arch rises to Z = 0.480 across |X| <= 0.146 so all four Spant 3 engine
# dials (Z = 0.386, top = 0.413) are 100% unobstructed from pilot-eye view (CKP-02).
BROW_XZ = [
    (-0.296, 0.402), (-0.174, 0.402), (-0.144, 0.480),
    (0.144, 0.480), (0.174, 0.402), (0.296, 0.402),
    (0.284, 0.572), (0.206, 0.666), (0.106, 0.688),
    (0.046, 0.682), (-0.046, 0.682), (-0.106, 0.688),
    (-0.206, 0.666), (-0.284, 0.572),
]


def _build_zsk244_pedestal(c) -> None:
    """Authentic vertical ZSK 244 A-2 Waffenschalttafel center switchbox (CKP-01).

    Matches `fw190_a8_dl_waffenschalttafel_zsk244.jpg` 1:1:
      - TOP: slim ZSK 244 A-2 stencil + red flip-up Absprengung safety guard + twin toggles ONLY
      - BOTTOM: clean central 5-position bomb fuzing rotary selector (Aus / Sturz / Wagerecht / mV / oV)
    """
    c.box("ZSK 244 housing", (0.0, 0.562, 0.258), (0.114, 0.036, 0.152), "frame", 0.005)
    c.box("ZSK 244 front fascia", (0.0, 0.543, 0.258), (0.104, 0.005, 0.142), "black", 0.002)

    # TOP section: compact ZSK 244 A-2 designation + red Absprengung guard + twin toggles ONLY
    c.placard_front("Zsk244", 0.0, 0.5385, 0.320, 0.081, 0.014)
    c.box("Absprengung guard base", (0.0, 0.538, 0.298), (0.017, 0.008, 0.020), "red", 0.002)
    c.box("Absprengung flip cover", (0.0, 0.531, 0.298), (0.014, 0.013, 0.018), "red", 0.002)
    c.placard_front("Absprengung", 0.0, 0.5385, 0.268, 0.062, 0.012)
    for side in (-1, 1):
        sx = side * 0.034
        c.disk("ZSK toggle nut", (sx, 0.539, 0.295), 0.0048, 0.005, "steel", 12)
        c.rod("ZSK toggle bat", (sx, 0.537, 0.295), (sx, 0.526, 0.301), 0.0018, "alloy", 10)
        c.tube(
            "ZSK switch guard",
            [
                (sx - 0.005, 0.540, 0.287), (sx - 0.005, 0.527, 0.287),
                (sx + 0.005, 0.527, 0.303), (sx + 0.005, 0.540, 0.303),
            ],
            0.0010,
            "steel",
            2,
        )

    # BOTTOM section: clean large 5-position rotary bomb-fuze selector (Aus / Sturz / Waag. / mV / oV)
    fz_y, fz_z = 0.537, 0.232
    c.disk("ZSK fuze bezel ring", (0.0, fz_y + 0.002, fz_z), 0.024, 0.005, "steel", 24)
    c.disk("ZSK fuze detent plate", (0.0, fz_y, fz_z), 0.020, 0.004, "frame", 24)
    for deg in (-72, -36, 0, 36, 72):
        a = math.radians(deg)
        c.disk("ZSK fuze pip", (0.0168 * math.sin(a), fz_y - 0.002, fz_z + 0.0168 * math.cos(a)),
               0.0017, 0.002, "ink", 8)
    c.disk("ZSK fuze knob hub", (0.0, fz_y - 0.006, fz_z), 0.010, 0.012, "black", 18)
    c.box("ZSK fuze pointer bar", (0.0, fz_y - 0.010, fz_z + 0.002), (0.006, 0.010, 0.026), "black", 0.0015)
    c.box("ZSK fuze white stripe", (0.0, fz_y - 0.0155, fz_z + 0.008), (0.0024, 0.0015, 0.012), "ink", 0.0004)

    # Compact instrument-lighting rheostat knobs flanking the ZSK bottom corners
    for side in (-1, 1):
        c.disk("Rheostat collar", (side * 0.039, 0.540, 0.197), 0.0070, 0.004, "steel", 14)
        c.disk("Rheostat knob", (side * 0.039, 0.534, 0.197), 0.0054, 0.008, "black", 14)


def _build_revi16b(c) -> None:
    """Sleek authentic Fw 190 A-8 Revi 16B reflector gunsight (0.0 mm boreline, no billboard)."""
    eye_z = pilot_eye_blender(CARD_AUDIT_ID).z
    lift = eye_z - 0.762

    # Base mounting shoe & bolts on upper brow
    c.box("Revi mounting shoe", (0.0, 0.518, 0.646), (0.066, 0.082, 0.013), "frame", 0.0035)
    for bx in (-0.025, 0.025):
        c.disk("Revi base bolt", (bx, 0.483, 0.652), 0.0034, 0.004, "alloy", 6, (0, 0, 1))

    # Tapered dark RLM 66 cylindrical optical barrel & clamp rings
    c.tube(
        "Revi optical barrel",
        [(0.0, 0.526, 0.650 + lift), (0.0, 0.510, 0.684 + lift), (0.0, 0.498, 0.712 + lift)],
        0.0225,
        "black",
        4,
    )
    for z_ring in (0.672, 0.692):
        c.disk(
            "Revi barrel clamp",
            (0.0, 0.514 - (z_ring - 0.672) * 0.6, z_ring + lift),
            0.0245,
            0.0065,
            "frame",
            24,
            (0, 0.45, 0.89),
        )
    c.box("Revi top collimator collar", (0.0, 0.498, 0.714 + lift), (0.052, 0.054, 0.017), "frame", 0.0045)

    # Clean matte curved dark-leather forehead crash pad on aft barrel (no billboard label, CKP-04)
    c.box(
        "Revi forehead pad",
        (0.0, 0.471, 0.692 + lift),
        (0.036, 0.010, 0.030),
        "leather",
        0.0045,
        (math.radians(-18), 0, 0),
        smooth=True,
    )

    # Left brightness rheostat knob + coiled rubber power lead
    c.disk("Revi brightness knob", (-0.028, 0.506, 0.694 + lift), 0.0072, 0.008, "brass", 16, (1, 0, 0))
    c.tube(
        "Revi power coil",
        [
            (0.023 + 0.0045 * math.cos(k * math.tau / 10), 0.506 + k * 0.002, 0.694 + lift - k * 0.0042)
            for k in range(11)
        ],
        0.0019,
        "rubber",
        2,
    )

    # Collimator rim + coated blue optic lens
    c.disk("Collimator rim", (0.0, 0.498, 0.723 + lift), 0.0205, 0.007, "steel", 28, (0, 0, 1))
    c.disk("Collimator lens", (0.0, 0.498, 0.726 + lift), 0.0165, 0.004, "blue", 28, (0, 0, 1))

    # Compact 70x58 mm ReflectorPane centered strictly on pilot eye_z (0.0 mm boreline offset)
    reflector = [
        (-0.035, 0.477, 0.741 + lift), (0.035, 0.477, 0.741 + lift),
        (0.035, 0.519, 0.783 + lift), (-0.035, 0.519, 0.783 + lift),
    ]
    c.pane("ReflectorPane", reflector)
    rn = (Vector(reflector[1]) - Vector(reflector[0])).cross(Vector(reflector[3]) - Vector(reflector[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0035) for p in reflector]
    c.mesh(
        "Reflector glass edge",
        [*reflector, *refl_back],
        [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)],
        "refl_edge",
        smooth=False,
    )
    # Sleek low-profile beveled octagonal Revi 16B combiner base cradle (replaces boxy side posts!)
    casting_top = 0.720 + lift
    c.box("Revi combiner base cradle", (0.0, 0.479, 0.737 + lift), (0.072, 0.010, 0.010), "black", 0.0025)
    for side in (-1, 1):
        # Compact low-profile bottom corner spring-clip clamping ReflectorPane cleanly onto cradle
        c.box("Revi glass clip", (side * 0.036, 0.479, 0.742 + lift), (0.005, 0.010, 0.009), "black", 0.0012)
        c.rod("Revi cradle strut", (side * 0.026, 0.490, casting_top + 0.002), (side * 0.033, 0.479, 0.736 + lift), 0.0024, "black", 8)
        c.disk("Revi clamp screw", (side * 0.039, 0.479, 0.742 + lift), 0.0014, 0.0014, "frame", 10, (1, 0, 0))

    # Folded slim dark-green sun filter tucked cleanly on left pivot arm ahead of collimator
    sf_pts = [
        (-0.032, 0.512, 0.725 + lift), (0.032, 0.512, 0.725 + lift),
        (0.032, 0.542, 0.724 + lift), (-0.032, 0.542, 0.724 + lift),
    ]
    c.mesh("Revi sun filter glass", sf_pts, [(0, 1, 2, 3)], "sun_filter", smooth=False)
    c.rod("Revi sun filter side arm", (-0.032, 0.504, 0.725 + lift), (-0.032, 0.542, 0.724 + lift), 0.0015, "frame", 10)
    c.rod("Revi sun filter hinge", (-0.036, 0.504, 0.725 + lift), (-0.024, 0.504, 0.725 + lift), 0.0020, "steel", 10)


def build_panel_a8(c, ext: dict) -> None:
    """Build authentic Fw 190 A-8 boomerang Hauptgerätebrett, Spant 3, ZSK 244 A-2 & Revi 16B."""
    # 1. Boomerang-arched Pressed Upper Main Instrument Panel (Hauptgerätebrett) at Y = 0.541
    c.plate("Upper panel chassis", BROW_XZ, 0.543, 0.022, "frame", 0.004)
    c.mesh(
        "Pressed upper instrument panel",
        [(x, 0.5415, z) for x, z in BROW_XZ],
        [tuple(range(len(BROW_XZ)))],
        "panel",
        smooth=False,
    )
    # Side shoulder infill wings bridging BROW_XZ cleanly onto console shoulders
    for side in (-1, 1):
        c.plate(
            "Upper panel wing cheek",
            [
                (side * 0.280, 0.398), (side * 0.334, 0.398),
                (side * 0.322, 0.512), (side * 0.276, 0.572),
            ],
            0.544,
            0.018,
            "frame",
            0.004,
        )

    # Crisp flat-topped angled trapezoidal dark-leather crash pad (Polster: / — \, CKP-04/#8)
    # No dashed bright stitching; clean matte dark hide running straight down to console shoulders.
    arch = [
        (-0.294, 0.535, 0.402), (-0.284, 0.536, 0.566), (-0.214, 0.537, 0.672),
        (-0.118, 0.537, 0.692), (0.0, 0.537, 0.692), (0.118, 0.537, 0.692),
        (0.214, 0.537, 0.672), (0.284, 0.536, 0.566), (0.294, 0.535, 0.402),
    ]
    padded_roll(
        c, "Crash pad arch", arch, 0.0145, 0.0110,
        lambda _p: (0.0, -1.0, 0.0), "leather",
        seam_mat="leather", stitch_pitch=0.045, per_seg=6,
    )
    # Glare shield hood bridging upper brow forward onto cowl deck
    glare_rear = [(x * 0.99, 0.544, z + 0.004) for x, z in BROW_XZ[6:-1]]
    glare_front = [(x * 0.95, 0.670, min(z + 0.009, 0.692)) for x, z in BROW_XZ[6:-1]]
    c.skin("Glareshield", [glare_rear, glare_front], "frame", thickness=0.007, smooth=True)

    # 2. Recessed Inverted-U Spant 3 Lower Service Panel (Y = 0.578, central engine bridge fully exposed!)
    lower_xz = [
        (-0.292, 0.404), (-0.168, 0.404), (-0.146, 0.424), (0.146, 0.424), (0.168, 0.404),
        (0.292, 0.404), (0.268, 0.224), (0.116, 0.224), (0.106, 0.342), (-0.106, 0.342),
        (-0.116, 0.224), (-0.268, 0.224),
    ]
    c.plate("Lower panel chassis", lower_xz, 0.579, 0.022, "frame", 0.004)
    c.mesh(
        "Separate lower service panel",
        [(x, 0.5775, z) for x, z in reversed(lower_xz)],
        [tuple(range(len(lower_xz)))],
        "blind",
        smooth=False,
    )
    # Resilient rubber shock mounts at lower Spant 3 corners
    for sx, sz in ((-0.252, 0.386), (0.252, 0.386), (-0.244, 0.240), (0.244, 0.240)):
        c.disk("Panel shock mount", (sx, 0.572, sz), 0.0085, 0.011, "rubber", 14)
        c.screw((sx, 0.564, sz), 0.0036)

    # Vertical ZSK 244 A-2 Waffenschalttafel center switchbox suspended cleanly between Spant 3 legs
    _build_zsk244_pedestal(c)

    # 3. Authentic Fw 190 A-8 Instruments (CKP-02 & CKP-03)
    #    Top row: Airspeed | Horizon | Climb (VSI) | Direction (Führertochterkompass) | Boost
    #    Wings:   Altitude (port) | Rpm (stbd)
    #    Brow:    SZKK 4 (port) | Revi 16B (center) | AFN-2 Homing (stbd)
    #             (Bo-Uk 1 Clock lives authentically on the forward starboard console!)
    #    Spant 3: Pressure | OilTemp | Fuel | PropPitch (100% visible under boomerang arch!) + OxygenFlow / Oxygen
    instruments = (
        ("Airspeed", -0.184, 0.548, 0.035, "needle"),
        ("Horizon", -0.094, 0.554, 0.042, "horizon"),
        ("Climb", 0.010, 0.554, 0.035, "needle"),
        ("Direction", 0.106, 0.554, 0.040, "card"),
        ("Boost", 0.198, 0.544, 0.035, "needle"),
        ("Altitude", -0.230, 0.452, 0.035, None),
        ("Rpm", 0.230, 0.452, 0.035, "needle"),
        # Upper-right brow: AFN-2 radio homing indicator
        ("Homing", 0.138, 0.628, 0.027, None),
        # Lower recessed Spant 3 engine & oxygen panel (y = 0.569)
        ("Pressure", -0.102, 0.388, 0.024, None),
        ("OilTemp", -0.034, 0.388, 0.024, "needle"),
        ("Fuel", 0.034, 0.388, 0.024, "needle"),
        ("PropPitch", 0.102, 0.388, 0.024, None),
        ("OxygenFlow", 0.175, 0.380, 0.020, None),
        ("Oxygen", 0.175, 0.326, 0.020, None),
    )
    for i, (name, x, z, r, action) in enumerate(instruments):
        y = 0.535 if i < 7 else (0.520 if i == 7 else 0.569)
        mat_key = "black" if name in {"Airspeed", "Horizon", "Climb", "Direction", "Altitude"} else "frame"
        c.box("Instrument shock mount", (x, y + 0.004, z), (r * 2.10, 0.012, r * 2.10), mat_key, min(0.0055, r * 0.16))
        c.instrument(name, x, y, z, r, action)

    # Altimeter dual live needles (100 m main needle + 1000 m inset needle)
    c.face("Kilometre inset", (-0.230, 0.528, 0.439), 0.0125, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-0.230, 0.525, 0.439), 0.0115, 0.0008)
    c.needle("NeedleAltitude", (-0.230, 0.523, 0.452), 0.031)
    c.disk("Altimeter pivot pin", (-0.230, 0.521, 0.452), 0.0035, 0.0022, "black", 14)

    # Live SlipBall tucked cleanly into lower slip raceway of Horizon gauge
    c.live.append(c.disk("SlipBall", (-0.094, 0.521, 0.523), 0.0038, 0.007, "ink", 18))

    # 4. Port Spant 3 Wing (aligned to fw190_a8_dl_spant3_panel_plate.jpg, CKP-03)
    #    Vertical Brandhahn slot (outer left), prominent round red Notzug Fahrwerk, lower primer/Bürstenabhebung
    c.box("Brandhahn slot bezel", (-0.220, 0.573, 0.362), (0.024, 0.010, 0.058), "frame", 0.002)
    c.box("Brandhahn slot recess", (-0.220, 0.568, 0.362), (0.008, 0.005, 0.046), "black", 0.001)
    c.strip("Brandhahn cock lever", (-0.220, 0.566, 0.362), (-0.220, 0.546, 0.378), 0.007, 0.007, "red")
    c.knob_sculpted("Brandhahn ball", -0.220, 0.544, 0.380, 0.0065, 0.0065, 0.0065, "red")
    c.placard_front("Brandhahn", -0.214, 0.567, 0.324, 0.042, 0.015)

    # Prominent round red Notzug Fahrwerk (Emergency Gear Release) pull ring
    c.placard_front("Notzug", -0.162, 0.567, 0.360, 0.045, 0.014)
    c.disk("Notzug boss", (-0.162, 0.570, 0.326), 0.011, 0.012, "frame", 16)
    c.rod("Notzug stem", (-0.162, 0.565, 0.326), (-0.162, 0.545, 0.326), 0.0042, "steel", 12)
    c.disk("Notzug red pull ring", (-0.162, 0.541, 0.326), 0.014, 0.008, "red", 20)

    # Lower Port Spant 3: Primer pump & Bürstenabhebung (starter/brush-lift) pull
    pull_handle(c, "Primer pump", (-0.218, 0.575, 0.254), (0, -1, 0), "black", length=0.022, grip_w=0.026)
    pull_handle(c, "Buerstenabhebung pull", (-0.156, 0.575, 0.256), (0, -1, 0), "alloy", length=0.020, grip_w=0.024)

    # 5. Starboard Spant 3 Wing: Oxygen gauges (above), Fuel Tank Selector (clear of stbd console & pedal!), Oxygen Valve & Jettison Pull
    c.placard_front("Tank", 0.186, 0.567, 0.256, 0.038, 0.014)
    c.disk("Tank selector boss", (0.186, 0.573, 0.286), 0.010, 0.015, "brass", 18)
    c.strip("Tank selector", (0.186, 0.562, 0.286), (0.172, 0.548, 0.305), 0.008, 0.008, "yellow")
    c.knob_sculpted("Tank selector tip", 0.170, 0.546, 0.307, 0.006, 0.006, 0.006, "yellow")

    knurled_handwheel(
        c, "Spant 3 oxygen star valve", (0.232, 0.564, 0.354), (0, -1, 0), 0.0135, 0.0045, "blue",
        teeth=6, spokes=3, spoke_mat="alloy", hub_r=0.0052, hub_len=0.006,
    )
    pull_handle(c, "Stores jettison pull", (0.250, 0.575, 0.286), (0, -1, 0), "red", length=0.018, grip_w=0.022)

    # 6. Upper-Left Brow: Compact Authentic 4-Channel SZKK 4 (NO oversized modern title banner!) + MG 131 Lamps
    c.box("SZKK display housing", (-0.104, 0.534, 0.626), (0.118, 0.036, 0.048), "frame", 0.0045)
    c.placard_front("Szkk", -0.104, 0.513, 0.643, 0.046, 0.010)
    # Twin MG 131 ready/firing lamps tucked on lower-left shoulder (authentic Fw 190 A-8 SZKK 4)
    for j in range(2):
        lx = -0.148 + j * 0.014
        c.disk("MG131 armed housing", (lx, 0.514, 0.616), 0.0044, 0.006, "black", 14)
        c.disk("MG131 armed lamp", (lx, 0.511, 0.616), 0.0031, 0.004, "red", 14)
    for i, ckey in enumerate(("CounterBarOut", "CounterBarIn", "CounterBarIn", "CounterBarOut")):
        cx = -0.112 + i * 0.019
        c.box("Counter aperture", (cx, 0.514, 0.621), (0.015, 0.008, 0.031), "black", 0.0015)
        c.badge(
            f"Counter slot {i} label",
            [
                (cx - 0.0062, 0.5095, 0.6072), (cx + 0.0062, 0.5095, 0.6072),
                (cx + 0.0062, 0.5095, 0.6348), (cx - 0.0062, 0.5095, 0.6348),
            ],
            key=ckey,
        )
        c.covers.append(
            c.mesh(
                "Counter glass",
                [
                    (cx - 0.0066, 0.508, 0.6062), (cx + 0.0066, 0.508, 0.6062),
                    (cx + 0.0066, 0.508, 0.6358), (cx - 0.0066, 0.508, 0.6358),
                ],
                [(0, 1, 2, 3)],
                "glass",
            )
        )

    # 7. Upper-Right Brow Hood framing AFN-2 Homing cleanly
    c.box("Starboard brow instrument fairing", (0.138, 0.542, 0.628), (0.082, 0.028, 0.068), "frame", 0.006)

    # 8. Sleek Revi 16B Reflector Gunsight
    _build_revi16b(c)
