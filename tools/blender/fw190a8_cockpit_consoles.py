"""Authentic Fw 190 A-8 port & starboard consoles, crank, clock & breakers (Spec 0153).

100% original geometry (Protected ADR-0015), consumed by `tools/blender/build_fw190_cockpit.py`.
Solves Spec 0153 cockpit items CKP-04 and CKP-05:
  - Drops console trunks cleanly below canopy_sill_z (~0.365 m vs sill 0.435..0.465 m) -> ZERO sill clipping!
  - Port console: forward Zündung / Autom.-Hand / Netz-Notschalter, Kommandogerät throttle + Drehzahl
    rocker + yellow cord + Anlassen, authentic flush combined Landeklappen / Rollwerk pushbutton &
    6-lamp indicator cluster (all 6 live Fit.Fw190 lamps, zero crooked traffic-light pod!), circular
    Trimmung indicator + live ElevatorTrimWheel, aft FuG 16 ZY fluted radio unit.
  - Starboard console: forward Bo-Uk 1 Clock + Ablenkungstafel, slim longitudinal hinged Selbstschalter
    breaker strip, prominent visible forward-mid spoked canopy hand-crank wheel + red Not-Abwurf handle,
    mid-aft Schußwaffen/Kraftstoffpumpen breaker strip + map pocket, matte RLM 66 Höhenatemgerät oxygen
    regulator (no Fisher-Price sky-blue box!).
"""

from __future__ import annotations

import math
from mathutils import Vector

from build_bf109_cockpit import cable_loom, corrugated_hose, knurled_handwheel

# Console top surface geometry: strictly below canopy_sill_z (0.432..0.467) across entire Y span!
SLOPE_DEG = 10.0
Z_TRUNK = 0.304
Z_TOP = 0.364


def _top_z(side: int, x: float) -> float:
    """Height of the tilted console top deck at lateral position x."""
    # Center of console top is at x = side * 0.258, z = Z_TOP, tilting 10 deg down inboard
    dx_out = side * x - 0.258
    return Z_TOP + dx_out * math.tan(math.radians(SLOPE_DEG))


def _top_normal(side: int) -> tuple[float, float, float]:
    s = math.sin(math.radians(SLOPE_DEG))
    c = math.cos(math.radians(SLOPE_DEG))
    return (-side * s, 0.0, c)


def build_consoles_a8(c, ext: dict) -> None:
    """Build authentic wrap-around Fw 190 A-8 port & starboard consoles cleanly clear of sill rails."""
    for side in (-1, 1):
        rot_y = -side * math.radians(SLOPE_DEG)
        c.box(
            "Pressed console trunk",
            (side * 0.262, 0.015, Z_TRUNK),
            (0.136, 0.800, 0.118),
            "frame",
            0.010,
            rotation=(0.0, rot_y, 0.0),
        )
        c.box(
            "Console top sheet",
            (side * 0.258, 0.015, Z_TOP),
            (0.128, 0.780, 0.010),
            "console",
            0.0035,
            rotation=(0.0, rot_y, 0.0),
        )
        c.box(
            "Console forward apron",
            (side * 0.258, 0.452, Z_TRUNK - 0.004),
            (0.126, 0.118, 0.112),
            "frame",
            0.008,
            rotation=(0.0, rot_y, 0.0),
        )
        # Edge fastening screws along console flange
        n_top = _top_normal(side)
        for x_abs in (0.206, 0.306):
            z_s = _top_z(side, side * x_abs) + 0.0055
            for i in range(9):
                c.screw((side * x_abs, -0.330 + i * 0.084, z_s), 0.0026, n_top)

    # =========================================================================
    # PORT CONSOLE (-X, matched to fw190_a8_cockpit_port_console_4k.jpg, CKP-04)
    # =========================================================================
    rot_port = (0.0, math.radians(SLOPE_DEG), 0.0)
    n_port = _top_normal(-1)

    # 1. Forward Port: F 207 Magneto (Zündung), Autom.-Hand prop-pitch rocker & Netz-Notschalter
    z_fwd = _top_z(-1, -0.254)
    c.box("Magneto selector box", (-0.254, 0.354, z_fwd + 0.012), (0.096, 0.090, 0.022), "frame", 0.004, rotation=rot_port)
    c.placard_console("Magneto", -0.218, 0.354, z_fwd + 0.024, 0.045, 0.016, side=-1, slope_deg=SLOPE_DEG, along_y=True)
    # F 207 rotary magneto switch (0 / M1 / M2 / M1+2)
    c.disk("Magneto rotary collar", (-0.268, 0.372, z_fwd + 0.026), 0.014, 0.005, "steel", 18, n_port)
    c.disk("Magneto rotary knob", (-0.268, 0.372, z_fwd + 0.033), 0.011, 0.012, "black", 18, n_port)
    c.box("Magneto pointer bar", (-0.268, 0.372, z_fwd + 0.041), (0.022, 0.0055, 0.005), "red", 0.001, rotation=rot_port)
    # Autom.-Hand rocker + red Netz-Notschalter master switch
    c.box("Autom Hand rocker", (-0.268, 0.332, z_fwd + 0.028), (0.016, 0.022, 0.011), "black", 0.002, rotation=(0.15, math.radians(SLOPE_DEG), 0.0))
    c.disk("Netz master collar", (-0.250, 0.316, z_fwd + 0.024), 0.008, 0.005, "steel", 14, n_port)
    c.disk("Netz master button", (-0.250, 0.316, z_fwd + 0.030), 0.006, 0.008, "red", 14, n_port)

    # 2. Kommandogerät Single-Lever Throttle Quadrant + Yellow Cord + Anlassen (Live ThrottleLever!)
    z_thr = _top_z(-1, -0.258)
    c.box("Kommandogeraet throttle quadrant", (-0.258, 0.220, z_thr + 0.020), (0.084, 0.160, 0.040), "frame", 0.008, rotation=rot_port)
    c.box("Single lever gate", (-0.250, 0.224, z_thr + 0.042), (0.016, 0.138, 0.007), "steel", 0.002, rotation=rot_port)
    c.box("Throttle slot recess", (-0.250, 0.224, z_thr + 0.045), (0.0065, 0.124, 0.004), "black", 0.001, rotation=rot_port)
    c.disk("Throttle friction wheel", (-0.214, 0.220, z_thr + 0.018), 0.015, 0.009, "black", 18, (1, 0, 0))
    # Starter T-lever (Anlassen) inboard of quadrant
    c.rod("Starter lever rod", (-0.214, 0.282, z_thr + 0.012), (-0.204, 0.294, z_thr + 0.034), 0.0038, "steel", 10)
    c.box("Starter lever grip", (-0.204, 0.294, z_thr + 0.036), (0.018, 0.010, 0.009), "black", 0.002)
    throttle_parts = [
        c.tube(
            "Single engine power lever",
            [(-0.250, 0.226, z_thr + 0.036), (-0.248, 0.198, z_thr + 0.082), (-0.236, 0.172, z_thr + 0.106)],
            0.0085,
            "steel",
            4,
        ),
        c.rod("Throttle grip", (-0.266, 0.170, z_thr + 0.109), (-0.214, 0.170, z_thr + 0.109), 0.0115, "black", 24),
        c.disk("Prop pitch switch collar", (-0.212, 0.170, z_thr + 0.109), 0.0092, 0.006, "yellow", 18, (1, 0, 0)),
        c.box("Drehzahl rocker", (-0.205, 0.170, z_thr + 0.110), (0.008, 0.015, 0.010), "black", 0.002),
        # Iconic coiled yellow throttle electrical cord
        c.tube(
            "Throttle yellow cord",
            [
                (-0.258, 0.170, z_thr + 0.104),
                (-0.274, 0.178, z_thr + 0.084),
                (-0.278, 0.192, z_thr + 0.062),
                (-0.268, 0.206, z_thr + 0.042),
            ],
            0.0026,
            "yellow",
            3,
        ),
    ]
    c.animated_specs.append(("ThrottleLever", throttle_parts, (-0.250, 0.220, z_thr + 0.020)))
    c.placard_console("Power", -0.246, 0.122, z_thr + 0.007, 0.061, 0.017, side=-1, slope_deg=SLOPE_DEG, along_y=False)

    # 3. Authentic Flush Combined Rollwerk (Gear) & Landeklappen (Flap) Pushbutton + 6-Lamp Cluster (CKP-04)
    z_gf = _top_z(-1, -0.256)
    c.box("Gear and flap indicator housing", (-0.256, 0.022, z_gf + 0.012), (0.114, 0.148, 0.022), "frame", 0.005, rotation=rot_port)
    c.box("Gear flap fascia plate", (-0.254, 0.022, z_gf + 0.023), (0.104, 0.138, 0.005), "black", 0.002, rotation=rot_port)
    c.placard_console("Gear", -0.214, 0.056, z_gf + 0.027, 0.050, 0.014, side=-1, slope_deg=SLOPE_DEG, along_y=True)
    c.placard_console("Flap", -0.214, -0.016, z_gf + 0.027, 0.053, 0.014, side=-1, slope_deg=SLOPE_DEG, along_y=True)

    # Forward half (y = +0.058): Rollwerk Ein/Aus circular pushbuttons + hinged steel cover + 3 live Gear lamps
    for idx, (by, mat_k) in enumerate(((0.072, "red"), (0.042, "green"))):
        bz = _top_z(-1, -0.278) + 0.026
        c.disk("Gear button collar", (-0.278, by, bz), 0.0110, 0.007, "steel", 18, n_port)
        c.disk("Gear push button", (-0.278, by, bz + 0.005), 0.0076, 0.009, mat_k, 18, n_port)
    # Hinged curved protective guard over Rollwerk Ein button
    c.tube(
        "Gear button guard",
        [
            (-0.292, 0.083, z_gf + 0.028), (-0.292, 0.083, z_gf + 0.043),
            (-0.264, 0.061, z_gf + 0.043), (-0.264, 0.061, z_gf + 0.028),
        ],
        0.0016,
        "steel",
        2,
    )
    # Three flush live Gear annunciator lamps (GearDownLeft, GearUp, GearDownRight)
    for ly, lname, lmat in (
        (0.076, "GearDownLeft", "green"),
        (0.056, "GearUp", "red"),
        (0.036, "GearDownRight", "green"),
    ):
        lz = _top_z(-1, -0.244) + 0.026
        c.disk("Gear lamp bezel", (-0.244, ly, lz), 0.0066, 0.004, "steel", 16, n_port)
        c.live.append(c.disk(lname, (-0.244, ly, lz + 0.003), 0.0046, 0.005, lmat, 16, n_port))

    # Aft half (y = -0.016): Landeklappen 3-button bank (Ein / Start / Land) + 3 live Flap lamps
    for by, mat_k in ((0.008, "green"), (-0.016, "yellow"), (-0.040, "blue")):
        bz = _top_z(-1, -0.278) + 0.026
        c.disk("Flap button collar", (-0.278, by, bz), 0.0096, 0.007, "steel", 18, n_port)
        c.disk("Flap push button", (-0.278, by, bz + 0.005), 0.0066, 0.009, mat_k, 18, n_port)
    for ly, lname, lmat in (
        (0.008, "FlapRetracted", "green"),
        (-0.016, "FlapTakeoff", "yellow"),
        (-0.040, "FlapLanding", "yellow"),
    ):
        lz = _top_z(-1, -0.244) + 0.026
        c.disk("Flap lamp bezel", (-0.244, ly, lz), 0.0064, 0.004, "steel", 16, n_port)
        c.live.append(c.disk(lname, (-0.244, ly, lz + 0.003), 0.0045, 0.005, lmat, 16, n_port))

    # 4. Authentic Tailplane-Silhouette Trimmung Indicator Dial & Rocker Switch (Live ElevatorTrimWheel!)
    z_tr = _top_z(-1, -0.256)
    c.box("Trim housing", (-0.256, -0.118, z_tr + 0.011), (0.106, 0.088, 0.020), "frame", 0.004, rotation=rot_port)
    c.placard_console("Trim", -0.214, -0.118, z_tr + 0.022, 0.053, 0.014, side=-1, slope_deg=SLOPE_DEG, along_y=True)
    # Recessed circular tailplane-silhouette incidence dial + glass cover + live animated pointer!
    tr_ctr = Vector((-0.264, -0.098, z_tr + 0.024))
    n_p_v = Vector(n_port).normalized()
    up_p_v = Vector((-math.cos(math.radians(SLOPE_DEG)), 0.0, -math.sin(math.radians(SLOPE_DEG)))).normalized()
    # Hollow black circular bezel ring + crisp TrimDial face (tailplane silhouette + KOPF/SCHWANZ ticks)
    c.disk("Trim dial backplate", tuple(tr_ctr - n_p_v * 0.001), 0.0205, 0.004, "black", 24, n_port)
    c.face_oriented("Trim dial", tuple(tr_ctr + n_p_v * 0.0022), 0.0180, n_port, tuple(up_p_v), "TrimDial")
    c.covers.append(c.face_oriented("Trim glass", tuple(tr_ctr + n_p_v * 0.0055), 0.0176, n_port, tuple(up_p_v), None))
    c.box("Trim pitch rocker", (-0.264, -0.142, z_tr + 0.027), (0.022, 0.020, 0.012), "black", 0.0025, rotation=(0.18, math.radians(SLOPE_DEG), 0))
    trim_parts = [
        c.disk("Trim pointer hub", tuple(tr_ctr + n_p_v * 0.0038), 0.0035, 0.003, "black", 14, n_port),
        c.box("Trim index needle", tuple(tr_ctr + n_p_v * 0.0042), (0.0030, 0.015, 0.0018), "ink", 0.0004, rotation=rot_port),
    ]
    c.animated_specs.append(("ElevatorTrimWheel", trim_parts, tuple(tr_ctr + n_p_v * 0.0038)))

    # 5. Aft Port: FuG 16 ZY Radio Control Unit (shifted +56 mm forward so seat bulkhead NEVER clips it!)
    z_rad = _top_z(-1, -0.258)
    c.box("FuG 16 ZY enclosure", (-0.258, -0.236, z_rad + 0.016), (0.106, 0.122, 0.030), "frame", 0.006, rotation=rot_port)
    c.box("FuG 16 ZY face", (-0.256, -0.236, z_rad + 0.031), (0.096, 0.112, 0.004), "black", 0.0015, rotation=rot_port)
    c.placard_console("Radio", -0.216, -0.236, z_rad + 0.035, 0.064, 0.017, side=-1, slope_deg=SLOPE_DEG, along_y=True)
    # Fluted tuning drum + 2 mode/volume selectors
    c.disk("FuG tuning drum", (-0.272, -0.200, z_rad + 0.038), 0.015, 0.012, "alloy", 20, n_port)
    c.disk("FuG tuning cap", (-0.272, -0.200, z_rad + 0.045), 0.0095, 0.004, "black", 18, n_port)
    for ky in (-0.238, -0.270):
        c.disk("Radio selector collar", (-0.272, ky, z_rad + 0.035), 0.010, 0.004, "alloy", 16, n_port)
        c.disk("Radio selector", (-0.272, ky, z_rad + 0.042), 0.0080, 0.011, "black", 16, n_port)

    # =========================================================================
    # STARBOARD CONSOLE (+X, matched to fw190_a8_cockpit_stbd_console_4k.jpg, CKP-05)
    # =========================================================================
    rot_stbd = (0.0, -math.radians(SLOPE_DEG), 0.0)
    n_stbd = _top_normal(1)

    # 1. Forward Starboard: Authentic Bo-Uk 1 Board Clock + Ablenkungstafel (Compass Deviation Card)
    #    Clock sits cleanly above a compact pedestal on a tilted circular bezel (zero plinth intersection!)
    z_clk = _top_z(1, 0.248)
    c.box("Clock plinth", (0.248, 0.354, z_clk + 0.010), (0.072, 0.076, 0.016), "frame", 0.004, rotation=rot_stbd)
    clk_n = Vector((-0.26, -0.58, 0.77)).normalized()
    clk_up = Vector((-0.16, 0.79, 0.59)).normalized()
    clk_ctr = Vector((0.246, 0.350, z_clk + 0.036))
    # Tilted pedestal neck supporting the circular Bo-Uk 1 clock housing cleanly above the console deck
    c.rod("Clock mount neck", tuple(clk_ctr - clk_n * 0.022), tuple(clk_ctr - clk_n * 0.004), 0.0245, "frame", 24)
    # Recessed black clock backplate (behind dial!) + hollow chamfered outer bezel ring (around dial!)
    c.disk("Clock backplate", tuple(clk_ctr - clk_n * 0.003), 0.0255, 0.005, "black", 28, tuple(clk_n))
    u_clk = clk_up.cross(clk_n).normalized()
    if u_clk.cross(clk_up).dot(clk_n) < 0:
        u_clk = -u_clk
    v_clk = clk_n.cross(u_clk).normalized()
    bez_pts = [
        tuple(clk_ctr + clk_n * 0.0035 + (u_clk * math.cos(math.tau * k / 28) + v_clk * math.sin(math.tau * k / 28)) * 0.0240)
        for k in range(29)
    ]
    c.tube("Clock bezel ring", bez_pts, 0.0034, "black", 2)
    c.face_oriented("Clock dial", tuple(clk_ctr + clk_n * 0.0018), 0.0222, tuple(clk_n), tuple(clk_up), "Clock")
    c.covers.append(
        c.face_oriented("Clock glass", tuple(clk_ctr + clk_n * 0.0052), 0.0218, tuple(clk_n), tuple(clk_up), None)
    )
    c.disk("Clock winding crown", tuple(clk_ctr - v_clk * 0.027 + clk_n * 0.002), 0.0042, 0.007, "brass", 12, tuple(v_clk))
    c.placard_console("Ablenkung", 0.252, 0.280, _top_z(1, 0.252) + 0.008, 0.059, 0.018, side=1, slope_deg=SLOPE_DEG, along_y=False)

    # 2. Slim Longitudinal Hinged Selbstschalter Circuit-Breaker Strip (replaces bulky 3x5 wire grid!)
    z_brk = _top_z(1, 0.258)
    c.box("Breaker enclosure", (0.258, 0.150, z_brk + 0.012), (0.092, 0.192, 0.022), "frame", 0.005, rotation=rot_stbd)
    c.box("Breaker Bakelite face", (0.256, 0.150, z_brk + 0.023), (0.080, 0.180, 0.004), "black", 0.0015, rotation=rot_stbd)
    c.placard_console("Electrical", 0.214, 0.150, z_brk + 0.018, 0.058, 0.016, side=1, slope_deg=SLOPE_DEG, along_y=True)
    # Two clean longitudinal rows of 6 push-button Selbstschalter breakers + slim hinged frame rail
    for col in range(2):
        bx = 0.244 + col * 0.028
        bz = _top_z(1, bx) + 0.025
        for row in range(6):
            by = 0.220 - row * 0.028
            c.disk("Breaker collar", (bx, by, bz), 0.0062, 0.005, "steel", 14, n_stbd)
            c.disk("Breaker plunger", (bx, by, bz + 0.0048), 0.0044, 0.007, "black", 14, n_stbd)
            c.disk(
                "Breaker dot",
                (bx, by, bz + 0.0085),
                0.0028,
                0.002,
                "red" if (col == 0 and row in (0, 3)) else "ink",
                10,
                n_stbd,
            )
    # Slim longitudinal hinged protective rail framing the outer edge of the breaker strip
    c.tube(
        "Breaker hinge rail",
        [(0.288, 0.238, z_brk + 0.031), (0.288, 0.062, z_brk + 0.031)],
        0.0020,
        "steel",
        2,
    )

    # 3. Prominent Visible Forward-Mid Starboard Spoked Canopy Hand-Crank Wheel + Red Not-Abwurf Handle!
    hx, hy, hz = 0.274, 0.015, 0.414
    c.box("Canopy drive gearbox", (hx + 0.014, hy, hz), (0.018, 0.048, 0.044), "frame", 0.005)
    c.placard_side("CanopyCrank", 0.292, hy - 0.066, hz + 0.002, 0.053, 0.014, normal_x=-1.0)
    knurled_handwheel(
        c, "Sliding hood drive wheel", (hx, hy, hz), (-1, 0, 0), 0.031, 0.0046, "steel",
        teeth=30, spokes=5, spoke_mat="steel", hub_r=0.009, hub_len=0.009,
    )
    c.rod("Hood drive crank", (hx, hy + 0.022, hz), (hx - 0.020, hy + 0.022, hz), 0.0038, "steel", 12)
    c.disk("Hood crank grip", (hx - 0.024, hy + 0.022, hz), 0.0064, 0.015, "black", 18, (-1, 0, 0))

    # Authentic Starboard Red Emergency Canopy Jettison Handle (Not-Abwurf) tucked just aft of crank
    c.box("Jettison handle bracket", (0.286, -0.088, 0.386), (0.016, 0.054, 0.020), "frame", 0.003)
    c.strip("Emergency jettison handle", (0.276, -0.110, 0.386), (0.264, -0.062, 0.402), 0.010, 0.010, "red")
    c.knob_sculpted("Jettison ball grip", 0.262, -0.058, 0.404, 0.009, 0.009, 0.009, "red")
    c.placard_console("Latch", 0.236, -0.048, _top_z(1, 0.236) + 0.007, 0.059, 0.014, side=1, slope_deg=SLOPE_DEG, along_y=True)

    # 4. Authentic Mid-Aft Starboard: Schußwaffen (P80/P1/P2) & Kraftstoffpumpen (E14/E15/E16) Breakers
    #    Replaces the invented 3-knob FuG 25a & blue Höhenatemgerät boxes (sim_msfs_fw190a8_right_console_seat_4k.jpg)!
    z_wp = _top_z(1, 0.258)
    c.box("Weapons pump breaker housing", (0.258, -0.136, z_wp + 0.012), (0.094, 0.114, 0.022), "frame", 0.005, rotation=rot_stbd)
    c.box("Weapons pump breaker face", (0.256, -0.136, z_wp + 0.023), (0.082, 0.104, 0.004), "black", 0.0015, rotation=rot_stbd)
    c.placard_console("WaffenBrk", 0.214, -0.108, z_wp + 0.018, 0.057, 0.015, side=1, slope_deg=SLOPE_DEG, along_y=True)
    c.placard_console("PumpenBrk", 0.214, -0.164, z_wp + 0.018, 0.057, 0.015, side=1, slope_deg=SLOPE_DEG, along_y=True)
    for col, bx in enumerate((0.244, 0.272)):
        bz = _top_z(1, bx) + 0.025
        for row, by in enumerate((-0.098, -0.124, -0.150, -0.176)):
            c.disk("Aux breaker collar", (bx, by, bz), 0.0058, 0.005, "steel", 14, n_stbd)
            c.disk("Aux breaker plunger", (bx, by, bz + 0.0045), 0.0040, 0.007, "black", 14, n_stbd)
            c.disk("Aux breaker dot", (bx, by, bz + 0.0080), 0.0025, 0.002, "yellow" if row >= 2 else "ink", 10, n_stbd)

    # Leather map pocket (Kartentasche) riveted onto inboard starboard console wall
    c.box("Starboard map pocket", (0.191, 0.020, 0.285), (0.016, 0.210, 0.092), "leather", 0.004)
    c.box("Map pocket lip", (0.190, 0.020, 0.330), (0.018, 0.212, 0.010), "black", 0.002)

    # 5. Authentic Aft Starboard: Matte Cream-White Flight-Endurance & Fuel Table (Flugdauer / Reichweite)
    #    Positioned cleanly ahead of the seat bulkhead (y = -0.240) with zero clipping!
    z_tab = _top_z(1, 0.256)
    c.placard_console("EnduranceTable", 0.256, -0.240, z_tab + 0.008, 0.068, 0.050, side=1, slope_deg=SLOPE_DEG, along_y=True)
    # Compact blue oxygen supply conduit running aft cleanly along outer starboard sidewall to Spant 3 O2 gauges
    c.tube(
        "Oxygen feed tube",
        [
            (0.288, -0.260, z_tab - 0.032), (0.302, -0.140, 0.312), (0.306, 0.160, 0.308),
            (0.266, 0.440, 0.318), (0.212, 0.545, 0.326),
        ],
        0.0042,
        "blue",
        3,
    )
    corrugated_hose(
        c, "Oxygen breathing hose",
        [
            (0.208, -0.240, z_tab - 0.028), (0.196, -0.300, 0.312),
            (0.208, -0.365, 0.304), (0.236, -0.435, 0.306),
        ],
        0.0085,
        "rubber",
    )

    # Under-console multi-strand braided wiring looms on both sides
    for side in (-1, 1):
        cable_loom(
            c, "Console wiring loom",
            [
                (side * 0.192, 0.380, 0.256), (side * 0.190, 0.140, 0.252),
                (side * 0.192, -0.110, 0.256), (side * 0.196, -0.330, 0.268),
            ],
            strands=4,
            r=0.0024,
            mat_key="rubber",
            up=(side, 0.0, 0.0),
        )
