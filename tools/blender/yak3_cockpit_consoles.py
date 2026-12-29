"""Authentic 1944 Yak-3 port and starboard cockpit sidewalls & narrow control rails (Spec 0151).

Implements CKP-06 against genuine surviving wartime Yak-3 cockpit photographs
(`yak3_golovaty_santa_monica_cockpit.jpg`) and 4K Yak-3 Series 9 spatial cross-checks:
- ZERO invented Western tabletop shelves, ZERO 12-breaker box, ZERO clipping oxygen cube/hose,
  ZERO mid-sill lollipop latch cranks.
- Port Sidewall:
  * Smooth A-14 upper sheet-metal wall panel with matte-black 6-toggle electrical switchboard
    (`ОСВЕЩ`, `АНО`, `ПИТО`, `РАЦИЯ`, `ОРУЖИЕ`, `АККУМ` + sight dimmer rheostat) & aft map case.
  * Forward vertical 4-spoke black Elevator Trim Handwheel (`ElevatorTrimWheel`).
  * Narrow low matte-black throttle quadrant rail bolted directly to the port chrome-moly truss:
    yellow-grip `ThrottleLever`, blue-ball `PropLever`, yellow-ball `MixtureLever`, red
    supercharger speed knob, and aft pneumatic `FlapLever`.
- Starboard Sidewall:
  * Smooth A-14 upper sheet-metal wall panel carrying the iconic oval/teardrop Water-Radiator
    indicator & crank handle (`yak3_golovaty_santa_monica_cockpit.jpg`) & aft map pocket.
  * Narrow low matte-black starboard rail carrying red circular emergency valve wheel,
    water-radiator shutter lever, red-ball primer/emergency lever, and compact radio toggles.
  * Aft light-grey RSI-4M "Malyutka" radio receiver & control boxes mounted cleanly on the
    aft starboard wall.

100% original geometry (Protected ADR-0015).
"""

from __future__ import annotations

import math

from mathutils import Vector

from build_bf109_cockpit import cable_loom, knurled_handwheel


def _build_port_sidewall(c, ext: dict, outer_x_fn, clamp_fn) -> None:
    """Port Yak-3 sidewall: 6-toggle switchboard, forward vertical trim wheel & narrow low quadrant."""
    fuse_bvh = ext["fuselage_bvh"]
    hull_bvh = ext["hull_bvh"]

    # 1. Smooth A-14 upper sheet-metal sidewall fairing tucked neatly inside port fuselage
    wall_rings = []
    for wy in (-1.04, -0.86, -0.68, -0.50, -0.32):
        row = []
        for wz in (0.195, 0.285, 0.375, 0.425):
            ox = outer_x_fn(wy, wz, fuse_bvh) - 0.022
            row.append(clamp_fn(-ox, wy, wz, hull_bvh, margin=0.016))
        wall_rings.append(row)
    c.skin("Port A-14 upper wall panel", wall_rings, "paint", thickness=0.004, smooth=False)

    # 2. Matte-black 6-Toggle Electrical Switchboard mounted on upper port A-14 wall (CKP-06)
    ex = -min(0.312, outer_x_fn(-0.58, 0.362, fuse_bvh) - 0.028)
    c.box("Port electrical switchboard", (ex, -0.58, 0.364), (0.018, 0.175, 0.076), "black", 0.003)
    c.box("Port switchboard bezel", (ex + 0.006, -0.58, 0.364), (0.008, 0.166, 0.068), "black", 0.002)
    for i in range(6):
        ty = -0.515 - i * 0.024
        c.disk("Electrical switch nut", (ex + 0.012, ty, 0.374), 0.0045, 0.004, "steel", 10, (1, 0, 0))
        c.rod("Electrical switch toggle", (ex + 0.013, ty, 0.374), (ex + 0.027, ty, 0.380), 0.0022, "alloy", 8)
    # Sight dimmer & cabin-light rotary rheostat knobs on lower switchboard edge
    for ry in (-0.535, -0.615):
        c.disk("Dimmer rheostat collar", (ex + 0.012, ry, 0.340), 0.010, 0.005, "steel", 14, (1, 0, 0))
        c.disk("Dimmer rheostat knob", (ex + 0.018, ry, 0.340), 0.0085, 0.010, "black", 14, (1, 0, 0))
    c.placard_side("Electrical", ex + 0.012, -0.58, 0.396, 0.105, 0.022, side=-1)

    # R1-07(c): Slim flush vertical black stamped-steel aft port map pocket (replaces brown floating brick!)
    mx = -min(0.312, outer_x_fn(-0.84, 0.310, fuse_bvh) - 0.024)
    c.box("Port map case pocket", (mx, -0.84, 0.312), (0.010, 0.068, 0.132), "black", 0.002)
    c.box("Port map case rim", (mx + 0.006, -0.84, 0.376), (0.006, 0.072, 0.010), "frame", 0.0015)

    # 3. R1-07(c): Slim Narrow Matte-Black Throttle Quadrant Rail bolted directly onto port chrome-moly truss
    z_rail = 0.188
    rx = -0.302
    c.box("Port narrow control rail", (rx - 0.006, -0.64, z_rail), (0.048, 0.450, 0.020), "frame", 0.003)
    c.box("VK-105PF2 quadrant housing", (rx, -0.58, z_rail + 0.018), (0.036, 0.174, 0.026), "black", 0.003)
    for qx in (rx + 0.010, rx - 0.002, rx - 0.013):
        c.box("Quadrant guide slot", (qx, -0.58, z_rail + 0.032), (0.005, 0.152, 0.005), "steel", 0.001)

    # Authentic Yak-3 Throttle (YELLOW cylindrical grip!), Prop (BLUE ball!), Mixture (YELLOW ball!)
    tx = rx + 0.010
    throttle_parts = [
        c.rod("Throttle lever arm", (tx, -0.58, z_rail + 0.020), (tx + 0.008, -0.560, z_rail + 0.098), 0.0050, "steel", 12),
        c.rod("Throttle yellow grip", (tx - 0.012, -0.560, z_rail + 0.098), (tx + 0.028, -0.560, z_rail + 0.098), 0.0092, "yellow", 18),
        c.disk("Throttle grip endcap", (tx + 0.029, -0.560, z_rail + 0.098), 0.0082, 0.004, "steel", 14, (1, 0, 0)),
    ]
    c.animated_specs.append(("ThrottleLever", throttle_parts, (tx, -0.58, z_rail + 0.018), None))

    px = rx - 0.002
    prop_parts = [
        c.rod("VISh-105SV prop lever arm", (px, -0.58, z_rail + 0.020), (px, -0.594, z_rail + 0.088), 0.0044, "steel", 10),
        c.knob_sculpted("VISh-105SV prop blue knob", px, -0.594, z_rail + 0.094, 0.010, 0.010, 0.010, "cyan"),
    ]
    c.animated_specs.append(("PropLever", prop_parts, (px, -0.58, z_rail + 0.018), None))

    mix_x = rx - 0.013
    mixture_parts = [
        c.rod("Altitude corrector arm", (mix_x, -0.58, z_rail + 0.020), (mix_x, -0.618, z_rail + 0.080), 0.0040, "steel", 10),
        c.knob_sculpted("Altitude corrector yellow knob", mix_x, -0.618, z_rail + 0.086, 0.0092, 0.0092, 0.0092, "yellow"),
    ]
    c.animated_specs.append(("MixtureLever", mixture_parts, (mix_x, -0.58, z_rail + 0.018), None))

    # Red supercharger speed lever tucked cleanly ahead of quadrant
    c.rod("Supercharger lever arm", (rx + 0.004, -0.47, z_rail + 0.010), (rx + 0.008, -0.455, z_rail + 0.064), 0.0036, "steel", 10)
    c.knob_sculpted("Supercharger red knob", rx + 0.008, -0.452, z_rail + 0.068, 0.0088, 0.0088, 0.0088, "red")

    c.disk("Quadrant friction knob", (rx + 0.021, -0.58, z_rail + 0.018), 0.011, 0.007, "black", 16, (1, 0, 0))
    c.placard_side("ThrottleQuad", rx + 0.020, -0.58, z_rail + 0.002, 0.092, 0.022, side=-1)

    # 4. R1-07(c): Forward Vertical 4-Spoke Matte-Black Elevator Trim Handwheel beside lower-left panel!
    c.box("Trim wheel mount block", (-0.288, -0.355, 0.305), (0.032, 0.044, 0.030), "frame", 0.003)
    before_etw = set(c.group.objects)
    knurled_handwheel(
        c, "ElevatorTrimWheel", (-0.264, -0.355, 0.305), (1, 0, 0),
        0.048, 0.0068, "black", teeth=40, spokes=4, spoke_mat="black", hub_r=0.011, hub_len=0.010,
    )
    etw_parts = [o for o in c.group.objects if o not in before_etw]
    c.animated_specs.append(("ElevatorTrimWheel", etw_parts, (-0.264, -0.355, 0.305), None))
    c.placard_side("Trim", -0.292, -0.355, 0.246, 0.076, 0.020, side=-1)

    # 5. Aft Pneumatic Split-Flap Selector Lever (`FlapLever` animated!)
    c.box("Flap pneumatic valve", (rx, -0.80, z_rail + 0.016), (0.044, 0.078, 0.028), "black", 0.004)
    flap_parts = [
        c.disk("Flap pivot boss", (rx + 0.006, -0.80, z_rail + 0.030), 0.010, 0.008, "steel", 14, (1, 0, 0)),
        c.rod("Flap selector arm", (rx + 0.006, -0.80, z_rail + 0.030), (rx + 0.012, -0.775, z_rail + 0.084), 0.0045, "steel", 10),
        c.knob_sculpted("Flap dark ball grip", rx + 0.012, -0.772, z_rail + 0.088, 0.0095, 0.0095, 0.0095, "black"),
    ]
    c.animated_specs.append(("FlapLever", flap_parts, (rx + 0.006, -0.80, z_rail + 0.030), None))
    c.placard_side("Flap", rx + 0.024, -0.80, z_rail + 0.004, 0.068, 0.018, side=-1)


def _build_starboard_sidewall(c, ext: dict, outer_x_fn, clamp_fn) -> None:
    """Starboard Yak-3 sidewall: oval water-radiator crank, narrow low rail & aft light-grey RSI-4M."""
    fuse_bvh = ext["fuselage_bvh"]
    hull_bvh = ext["hull_bvh"]

    # 1. Smooth A-14 upper sheet-metal sidewall fairing tucked neatly inside starboard fuselage
    wall_rings = []
    for wy in (-1.04, -0.86, -0.68, -0.50, -0.32):
        row = []
        for wz in (0.195, 0.285, 0.375, 0.425):
            ox = outer_x_fn(wy, wz, fuse_bvh) - 0.022
            row.append(clamp_fn(ox, wy, wz, hull_bvh, margin=0.016))
        wall_rings.append(row)
    c.skin("Starboard A-14 upper wall panel", wall_rings, "paint", thickness=0.004, smooth=False)

    # 2. R1-07(b): Cast-Aluminum Oval/Teardrop Water-Radiator Indicator Housing & L-Crank + Flush Black Pocket!
    cx = min(0.308, outer_x_fn(-0.44, 0.340, fuse_bvh) - 0.024)
    c.box("Water radiator mount plate", (cx + 0.004, -0.44, 0.340), (0.008, 0.132, 0.088), "frame", 0.002)
    c.box("Water radiator oval housing", (cx - 0.006, -0.44, 0.340), (0.018, 0.102, 0.056), "alloy", 0.016, smooth=True)
    c.disk("Water radiator arc dial", (cx - 0.016, -0.418, 0.340), 0.021, 0.005, "black", 20, (1, 0, 0))
    c.disk("Water radiator crank hub", (cx - 0.016, -0.466, 0.336), 0.012, 0.008, "steel", 16, (1, 0, 0))
    c.rod("Water radiator crank arm", (cx - 0.020, -0.466, 0.336), (cx - 0.020, -0.496, 0.308), 0.0038, "alloy", 10)
    c.rod("Water radiator crank handle", (cx - 0.020, -0.496, 0.308), (cx - 0.044, -0.496, 0.308), 0.0052, "alloy", 12)
    c.placard_side("WaterRad", cx - 0.004, -0.44, 0.284, 0.076, 0.019, side=1)
    # Slim flush vertical black stamped-steel handbook slot behind water-radiator crank (`sim_il2_yak3_right_console_seat`)
    px_sb = min(0.312, outer_x_fn(-0.62, 0.336, fuse_bvh) - 0.023)
    c.box("Starboard chart slot", (px_sb, -0.62, 0.336), (0.009, 0.054, 0.114), "black", 0.002)

    # 3. Narrow Low Matte-Black Starboard Control Rail (red emergency valve, water shutter lever, primer)
    z_rail = 0.192
    rx = 0.298
    c.box("Starboard narrow control rail", (rx + 0.008, -0.60, z_rail), (0.064, 0.380, 0.024), "frame", 0.004)
    c.box("Starboard valve block", (rx, -0.58, z_rail + 0.018), (0.050, 0.280, 0.026), "black", 0.004)

    # Red emergency pneumatic valve handwheel (forward starboard)
    knurled_handwheel(
        c, "EmergencyAirWheel", (rx - 0.022, -0.47, z_rail + 0.036), (1, 0, 0),
        0.028, 0.0055, "red", teeth=20, spokes=3, spoke_mat="red", hub_r=0.008, hub_len=0.008,
    )

    # Water-radiator shutter selector lever (`СТВОР. ВОДОРАДИАТОРА`)
    c.disk("Water shutter boss", (rx - 0.006, -0.58, z_rail + 0.032), 0.010, 0.008, "steel", 14, (1, 0, 0))
    c.rod("Water shutter arm", (rx - 0.006, -0.58, z_rail + 0.032), (rx - 0.014, -0.562, z_rail + 0.088), 0.0044, "steel", 10)
    c.knob_sculpted("Water shutter knob", rx - 0.014, -0.560, z_rail + 0.092, 0.0095, 0.0095, 0.0095, "black")

    # Red-ball fuel primer / emergency lever + 2 compact utility toggles
    c.rod("Primer emergency arm", (rx - 0.006, -0.69, z_rail + 0.032), (rx - 0.012, -0.678, z_rail + 0.078), 0.0040, "steel", 10)
    c.knob_sculpted("Primer red ball", rx - 0.012, -0.676, z_rail + 0.082, 0.0095, 0.0095, 0.0095, "red")
    for ty in (-0.735, -0.760):
        c.disk("Starboard toggle collar", (rx - 0.004, ty, z_rail + 0.033), 0.0042, 0.004, "steel", 10, (0, 0, 1))
        c.rod("Starboard utility toggle", (rx - 0.004, ty, z_rail + 0.034), (rx - 0.004, ty + 0.004, z_rail + 0.048), 0.0020, "alloy", 8)

    # 4. R1-07(b): Detailed Light-Grey Cast RSI-4M "Malyutka" Radio Control & Receiver Boxes (NO blank cubes!)
    radio_x = min(0.296, outer_x_fn(-0.92, 0.245, fuse_bvh) - 0.036)
    # Forward sloped RSI-4M selector/transmitter box w/ round recessed selector dial & brass cable fittings
    c.box("RSI-4M radio control box", (radio_x, -0.86, 0.242), (0.058, 0.088, 0.078), "paint", 0.005)
    c.box("RSI-4M control face trim", (radio_x - 0.028, -0.86, 0.242), (0.008, 0.078, 0.068), "frame", 0.002)
    c.disk("RSI-4M mode dial bezel", (radio_x - 0.033, -0.86, 0.246), 0.019, 0.006, "black", 20, (1, 0, 0))
    c.disk("RSI-4M mode selector knob", (radio_x - 0.039, -0.86, 0.246), 0.009, 0.010, "steel", 14, (1, 0, 0))
    c.box("RSI-4M mode pointer", (radio_x - 0.044, -0.86, 0.246), (0.004, 0.022, 0.005), "black", 0.001)
    c.disk("RSI-4M cable gland", (radio_x - 0.014, -0.86, 0.198), 0.007, 0.014, "brass", 12, (0, 0, 1))
    # Aft RSI-4M receiver box w/ real readable `RadioDial` frequency meter, twin knurled knobs, toggle & placard
    c.box("RSI-4M aft receiver box", (radio_x + 0.004, -0.99, 0.242), (0.060, 0.118, 0.088), "paint", 0.005)
    c.box("RSI-4M receiver face trim", (radio_x - 0.026, -0.99, 0.242), (0.008, 0.108, 0.078), "frame", 0.002)
    # Recessed frequency meter window using real Cyrillic `RadioDial` tile from atlas!
    fx_r = radio_x - 0.032
    c.disk("RSI-4M freq bezel", (fx_r, -0.99, 0.256), 0.023, 0.007, "black", 22, (1, 0, 0))
    r_d = 0.019
    verts_rd = [
        (fx_r - 0.004, -0.99 + r_d, 0.256 - r_d), (fx_r - 0.004, -0.99 - r_d, 0.256 - r_d),
        (fx_r - 0.004, -0.99 - r_d, 0.256 + r_d), (fx_r - 0.004, -0.99 + r_d, 0.256 + r_d),
    ]
    c.badge("RadioDial", verts_rd)
    # Twin knurled bakelite tuning knobs + silver toggle + mounting stanchions down to starboard rail
    for ry in (-0.955, -1.025):
        c.disk("RSI-4M tuning collar", (fx_r, ry, 0.220), 0.010, 0.004, "steel", 16, (1, 0, 0))
        c.disk("RSI-4M tuning knob", (fx_r - 0.006, ry, 0.220), 0.0082, 0.010, "black", 16, (1, 0, 0))
    c.disk("RSI-4M band toggle nut", (fx_r, -0.99, 0.218), 0.0045, 0.004, "steel", 10, (1, 0, 0))
    c.rod("RSI-4M band toggle", (fx_r, -0.99, 0.218), (fx_r - 0.014, -0.99, 0.224), 0.0020, "alloy", 8)
    for my in (-0.86, -0.99):
        c.rod("RSI-4M mount leg", (radio_x, my, 0.200), (radio_x, my, 0.175), 0.0055, "frame", 10)
    c.placard_side("Radio", fx_r - 0.002, -0.99, 0.288, 0.076, 0.020, side=1)


def build_flat_harness_ribbon(c, name: str, pts, width: float = 0.040, thick: float = 0.004) -> None:
    """Flat draped woven canvas harness strap resting flush on backrest/seat (NO round floating tubes!)."""
    rings = []
    hw = width * 0.5
    ht = thick * 0.5
    vec_pts = [Vector(p) for p in pts]
    for i, p in enumerate(vec_pts):
        t = (vec_pts[1] - vec_pts[0]).normalized() if i == 0 else (
            (vec_pts[-1] - vec_pts[-2]).normalized() if i == len(vec_pts) - 1 else (vec_pts[i + 1] - vec_pts[i - 1]).normalized()
        )
        side_u = Vector((1.0, 0.0, 0.0))
        n = t.cross(side_u)
        if n.length_squared < 1e-6:
            n = Vector((0.0, 1.0, 0.0))
        n.normalize()
        u = n.cross(t).normalized()
        rings.append([
            tuple(p - u * hw - n * ht),
            tuple(p + u * hw - n * ht),
            tuple(p + u * hw + n * ht),
            tuple(p - u * hw + n * ht),
            tuple(p - u * hw - n * ht),
        ])
    c.skin(name, rings, "webbing", thickness=0.0, smooth=False)


def build_rear_seat_and_armour_glass(c, ext: dict) -> None:
    """CKP-05/07/11: Aluminum bucket seat, pleated dark leather backrest, transparent curved 64 mm RearArmourPane."""
    c.box("Pilot seat base frame", (0.0, -0.875, -0.088), (0.38, 0.33, 0.036), "frame", 0.006)
    for sx in (-0.162, 0.162):
        c.rod("Seat rear leg", (sx, -0.985, -0.140), (sx, -0.945, -0.072), 0.0095, "steel", 12)
        c.rod("Seat front leg", (sx, -0.755, -0.140), (sx, -0.775, -0.072), 0.0095, "steel", 12)
    c.box("Aluminum bucket seat pan", (0.0, -0.868, -0.056), (0.37, 0.33, 0.022), "alloy", 0.009, smooth=True)
    c.box("Seat pan inner well", (0.0, -0.872, -0.044), (0.31, 0.27, 0.012), "paint", 0.004)
    c.disk("Seat thigh roll lip", (0.0, -0.706, -0.046), 0.014, 0.36, "alloy", 18, axis=(1, 0, 0))
    for sx in (-0.188, 0.188):
        c.box("Seat side cheek bolster", (sx, -0.892, 0.032), (0.018, 0.31, 0.155), "alloy", 0.006)

    # Lower shoulder-height sloped steel seat armour (z = 0.00..0.445 — STOPS at shoulder height!)
    c.box("Seat armoured backrest", (0.0, -1.032, 0.220), (0.37, 0.022, 0.455), "frame", 0.006, (math.radians(-10), 0, 0))
    for sx in (-0.15, 0.15):
        c.rod("Rear armour tie brace", (sx, -1.045, 0.36), (sx, -1.160, 0.32), 0.0095, "frame", 12)

    # R1-03: Cohesive stitched charcoal-black pleated leather backrest (continuous cushion + 11 tight vertical pleats!)
    # Matches sim_il2_yak3_canopy_rear_seat_4k.jpg (ZERO separated brown bricks!)
    c.box("Backrest leather base pad", (0.0, -1.006, 0.214), (0.352, 0.022, 0.392),
          "dark_leather", 0.009, (math.radians(-10), 0, 0), smooth=True)
    for pi in range(11):
        px = -0.155 + pi * 0.031
        # Slightly taller in center, tapered gently at outer shoulders
        h_pleat = 0.382 - 0.024 * ((abs(px) / 0.155) ** 2)
        c.box(f"Pleated leather backrest {pi}", (px, -0.997, 0.212), (0.0295, 0.018, h_pleat),
              "dark_leather", 0.0085, (math.radians(-10), 0, 0), smooth=True)
    # Stitched top shoulder trim bar & flush A-14 lower glass channel seated solidly into cabin sills!
    c.box("Backrest upper trim", (0.0, -1.016, 0.414), (0.356, 0.026, 0.018), "dark_leather", 0.005, (math.radians(-10), 0, 0))
    c.box("Rear armour lower sill channel", (0.0, -1.044, 0.440), (0.580, 0.034, 0.024), "frame", 0.003)

    # R1-03: Transparent Curved-Top 64 mm Rear Armoured Glass (`RearArmourPane`) + Flush Seated A-14 Rollover Arch!
    # Anchored SOLIDLY down into Seat armoured backrest & lower sill channel (ZERO floating pipe stumps!)
    n_arc = 21
    y_gl = -1.046
    z_base = 0.448
    z_shoulder = 0.608
    z_crown = 0.758
    hw = 0.154

    # Continuous U-arch legs run all the way down inside the solid lower sill channel (z=0.395) — zero open pipe ends!
    hoop_pts = [(-hw, y_gl, 0.395), (-hw, y_gl, z_shoulder)]
    for i in range(n_arc):
        a = math.pi * (1.0 - i / (n_arc - 1))
        hoop_pts.append((hw * math.cos(a), y_gl, z_shoulder + (z_crown - z_shoulder) * math.sin(a)))
    hoop_pts.extend([(hw, y_gl, z_shoulder), (hw, y_gl, 0.395)])
    c.tube("Rear A-14 rollover hoop", hoop_pts, 0.0115, "frame", 3)

    # Side gusset collars anchoring rollover hoop cleanly into the horizontal sill channel
    for side in (-1, 1):
        c.box(f"Rollover foot bracket {'R' if side > 0 else 'L'}",
              (side * hw, y_gl, 0.446), (0.032, 0.036, 0.030), "frame", 0.003)
        c.rod(f"Rollover aft brace {'R' if side > 0 else 'L'}",
              (side * (hw - 0.004), y_gl - 0.008, 0.560),
              (side * 0.210, -1.165, 0.442), 0.0085, "frame", 12)

    # Authentic curved A-14 overhead steel brow/bumper cap hugging the rollover crown (`sim_il2_yak3_canopy_rear_seat_4k`)
    bumper_pts = [
        ((hw - 0.004) * math.cos(math.pi * (1.0 - i / 12.0)), y_gl + 0.012,
         z_shoulder + (z_crown - z_shoulder - 0.004) * math.sin(math.pi * (1.0 - i / 12.0)))
        for i in range(3, 10)
    ]
    c.tube("Upper headrest leather bumper", bumper_pts, 0.0105, "dark_leather", 3)

    # Smooth curved-top arch `RearArmourPane` & laminated `RearArmourEdge` strictly nested flush inside hoop & channel!
    hw_g = hw - 0.007
    zc_g = z_crown - 0.007
    arch_pane = [(-hw_g, y_gl + 0.004, z_base + 0.004), (hw_g, y_gl + 0.004, z_base + 0.004)]
    for i in range(n_arc):
        a = math.pi * i / (n_arc - 1)  # 0 -> pi (right to left over curved arch)
        arch_pane.append((hw_g * math.cos(a), y_gl + 0.004, z_shoulder + (zc_g - z_shoulder) * math.sin(a)))
    c.arch_pane("RearArmourPane", arch_pane)
    n_p = len(arch_pane)
    re_back = [(p[0], p[1] - 0.022, p[2]) for p in arch_pane]
    c.mesh("RearArmourEdge", [*arch_pane, *re_back],
           [(i, (i + 1) % n_p, (i + 1) % n_p + n_p, i + n_p) for i in range(n_p)], "armour_edge", smooth=False)

    # Flat draped harness straps anchored cleanly on FRONT of pleated backrest (zero poke behind armour!)
    for sx in (-0.105, 0.105):
        build_flat_harness_ribbon(c, "Shoulder harness strap", [
            (sx * 0.85, -1.008, 0.415),
            (sx * 0.90, -0.988, 0.305),
            (sx * 0.95, -0.964, 0.165),
            (sx * 0.88, -0.944, 0.045),
            (sx * 0.55, -0.900, -0.028),
        ], width=0.038, thick=0.0045)
        build_flat_harness_ribbon(c, "Lap harness belt", [
            (sx * 1.56, -0.890, -0.034),
            (sx * 1.00, -0.870, -0.032),
            (sx * 0.30, -0.858, -0.030),
        ], width=0.042, thick=0.0045)
    c.disk("Harness quick-release box", (0.0, -0.856, -0.024), 0.026, 0.012, "steel", 24, (0, 0, 1))
    c.disk("Harness release cap", (0.0, -0.856, -0.016), 0.014, 0.006, "alloy", 18, (0, 0, 1))


def build_consoles(c, ext: dict, outer_x_fn, clamp_fn) -> None:
    """Build authentic port and starboard Yak-3 sidewalls, narrow control rails, and cable looms."""
    _build_port_sidewall(c, ext, outer_x_fn, clamp_fn)
    _build_starboard_sidewall(c, ext, outer_x_fn, clamp_fn)

    # Clipped multi-strand cable looms along both lower longerons
    for side in (-1, 1):
        cable_loom(
            c, f"{'Port' if side < 0 else 'Starboard'} wall loom",
            [
                (side * 0.295, -1.04, -0.092),
                (side * 0.295, -0.74, -0.090),
                (side * 0.295, -0.44, -0.090),
                (side * 0.295, -0.14, -0.092),
            ],
            strands=4, r=0.0020,
        )
