"""Authentic 1941-42 Yakovlev Yak-1 (Series 1-69) open-truss port & starboard sidewall controls
(Spec 0150 CKP-06, CKP-10; Protected ADR-0015).

Faithful non-swapped Yak-1 layout matching Zadorozhny museum photos & 4K spatial references:
- PORT (-X): upper-sill recessed black electrical switchboard + beaded A-14 sill cheek panels,
  forward spoked ElevatorTrimWheel, slender angled lower control rail with rotary БЕНЗО-КРАН
  fuel cock, Klimov M-105PA ThrottleLever / PropLever / MixtureLever / Supercharger levers,
  pneumatic GearLever & FlapLever, twin aft star-shaped pneumatic air valves, AirPressure dial.
- STARBOARD (+X): forward brass/olive spoked Oil-Cooler handwheel, detailed KPA-3bis twin-dial
  oxygen regulator with brushed-silver perforated mixing wheel & corrugated hose, mid-wall
  olive-green spoked Water-Radiator handwheel + red bypass lever, lower rail with star-shaped
  engine-start air valve (ЗАПУСК МОТОРА), fuel primer pump, oil-dilution injector, compact
  RSI-4 / map pocket / aft first-aid box, slender copper/steel hydraulic lines, canopy-lock lever.
"""

from __future__ import annotations

import math
from mathutils import Vector

from aircraft_common import join_meshes


def _spoked_handwheel(c, name: str, cx: float, cy: float, cz: float, radius: float,
                      rim_mat: str, spoke_mat: str, side: int,
                      wall_x_fn, animate_as: str | None = None) -> None:
    """Build a sculpted spoked Soviet fighter handwheel mounted to the sidewall truss."""
    wx_raw = wall_x_fn(side, cy, cz)
    wx = side * min(abs(wx_raw), 0.306)
    # Compact cast gear housing anchored cleanly to sidewall truss (strictly inside hull envelope)
    c.box(f"{name} gearbox", (cx + side * .018, cy, cz), (.028, .052, .048), "frame", .004)
    c.rod(f"{name} mount", (cx + side * .020, cy, cz), (wx, cy, cz), .0075, "tubular", 10)
    r_pts = [
        (cx, cy + radius * math.cos(math.tau * i / 24), cz + radius * math.sin(math.tau * i / 24))
        for i in range(25)
    ]
    parts = [
        c.tube(f"{name} rim", r_pts, .0058, rim_mat, 2),
        c.disk(f"{name} hub", (cx, cy, cz), .011, .014, spoke_mat, 14, (1, 0, 0)),
        c.rod(f"{name} axle", (cx + side * .024, cy, cz), (cx - side * .006, cy, cz), .0065, "steel", 12),
    ]
    for k in range(4):
        a = math.tau * k / 4.0 + math.pi * 0.25
        parts.append(
            c.rod(f"{name} spoke", (cx, cy, cz),
                  (cx, cy + (radius - .003) * math.cos(a), cz + (radius - .003) * math.sin(a)),
                  .0032, spoke_mat, 8)
        )
    if animate_as is not None:
        c.animated_specs.append((animate_as, parts, (cx, cy, cz), None))
    else:
        join_meshes(name, parts, c.group)


def _star_valve(c, name: str, cx: float, cy: float, cz: float, side: int,
                wall_x_fn, mat_key: str = "frame", lobes: int = 5) -> None:
    """Build an authentic scalloped/star-shaped Soviet pneumatic valve handwheel."""
    wx = wall_x_fn(side, cy, cz)
    parts = [
        c.disk(f"{name} body", (cx + side * .018, cy, cz), .014, .026, "brass", 14, (1, 0, 0)),
        c.rod(f"{name} stem", (cx - side * .004, cy, cz), (wx, cy, cz), .0055, "steel", 10),
        c.disk(f"{name} center", (cx, cy, cz), .011, .009, mat_key, 12, (1, 0, 0)),
    ]
    for k in range(lobes):
        a = math.tau * k / lobes
        ly, lz = cy + .016 * math.cos(a), cz + .016 * math.sin(a)
        parts.append(c.rod(f"{name} lobe", (cx, cy, cz), (cx, ly, lz), .0048, mat_key, 8))
        parts.append(c.disk(f"{name} knob", (cx, ly, lz), .0058, .009, mat_key, 10, (1, 0, 0)))
    join_meshes(name, parts, c.group)


def build_sidewall_controls(c, wall_x_fn) -> None:
    """Build authentic non-swapped Yak-1 port & starboard open-truss sidewall controls."""
    # =========================================================================
    # PORT SIDEWALL (-X): Electrical switchboard, Elevator Trim, Fuel Cock,
    # Throttle / Prop / Mixture / Supercharger, Pneumatic Gear & Flap Levers,
    # Twin Star Air Valves & Air Pressure Gauge
    # =========================================================================

    # 1. Upper-sill recessed A-14 framed Electrical Switchboard seated cleanly into sill panel (NO dangling brown box, R1-11)
    ex, ey, ez = -.308, -.410, .434
    ewx = wall_x_fn(-1, ey, ez)
    sw_parts = [
        c.box("Port electrical surround", (ex - .004, ey, ez), (.024, .210, .064), "paint", .004),
        c.box("Port electrical face", (ex + .005, ey, ez), (.014, .182, .050), "frame", .002),
        c.rod("Electrical board mount F", (ex, ey + .072, ez), (ewx, ey + .072, ez), .006, "tubular", 8),
        c.rod("Electrical board mount A", (ex, ey - .072, ez), (ewx, ey - .072, ez), .006, "tubular", 8),
    ]
    for i in range(4):
        sy = ey + .046 - i * .028
        sw_parts.append(c.disk("Switch nut", (ex + .013, sy, ez - .006), .0045, .005, "steel", 10, (1, 0, 0)))
        sw_parts.append(c.rod("Switch toggle", (ex + .015, sy, ez - .006), (ex + .029, sy, ez + .002),
                              .0020, "alloy", 8))
    # Twin rotary dimmer knobs flanking the switch cluster (Освещ & Прицел)
    for ry in (ey + .072, ey - .068):
        sw_parts.append(c.disk("Panel rheostat", (ex + .014, ry, ez - .004), .0080, .008, "black", 14, (1, 0, 0)))
        sw_parts.append(c.box("Rheostat pointer", (ex + .019, ry, ez - .004), (.003, .012, .003), "ink", .0005))
    join_meshes("Port electrical switchboard", sw_parts, c.group)
    c.placard_side("Electrical", ex + .015, ey + .004, ez + .014, .092, .018, normal_x=1.0)

    # 2. Forward Spoked Elevator Trim Handwheel (port forward wall next to left panel wing)
    _spoked_handwheel(
        c, "Elevator trim wheel", -.266, -.108, .318, .044,
        rim_mat="black", spoke_mat="steel", side=-1, wall_x_fn=wall_x_fn,
        animate_as="ElevatorTrimWheel",
    )
    c.placard_side("Trim", -.284, -.108, .372, .058, .016, normal_x=1.0)

    # 3. Slender angled Port Lower Control Rail spanning open truss (NO bulky black Lego boxes!)
    rail_pts = [(-.292, -.640, .258), (-.290, -.420, .282), (-.288, -.200, .308)]
    c.tube("Port lower control rail", rail_pts, .0085, "tubular", 3)
    for ry, rz in ((-.620, .260), (-.420, .282), (-.210, .307)):
        c.rod("Port rail bracket", (-.290, ry, rz), (wall_x_fn(-1, ry, rz), ry, rz), .0065, "paint", 8)

    # 4. Rotary Fuel Valve (БЕНЗО-КРАН) at forward port rail
    fx, fy, fz = -.276, -.188, .252
    join_meshes("Port fuel valve", [
        c.disk("Fuel valve body", (fx - .016, fy, fz), .015, .024, "brass", 14, (1, 0, 0)),
        c.rod("Fuel valve wall pipe", (fx - .022, fy, fz), (wall_x_fn(-1, fy, fz), fy, fz), .006, "copper", 8),
        c.box("Fuel cock handle", (fx + .004, fy, fz), (.008, .036, .011), "red", .002, rotation=(.35, 0, 0)),
    ], c.group)
    c.placard_side("FuelCock", fx + .006, fy, fz - .024, .052, .016, normal_x=1.0)

    # 5. Authentic Yak-1 Sleek Narrow Angled Throttle/Prop/Mixture Rail (YELLOW throttle, BLUE prop/mix discs, R1-11)
    #    Matches sim_il2_yak1_left_console_4k.jpg 1:1 (replaces generic wide 3-slot black box!)
    qx, qy, qz = -.288, -.288, .312
    quad_parts = [
        c.box("Port quadrant rail", (qx, qy, qz), (.042, .170, .026), "frame", .003, rotation=(.11, 0, 0)),
        c.rod("Quadrant wall brace F", (qx, qy + .064, qz), (wall_x_fn(-1, qy + .064, qz), qy + .064, qz), .007, "tubular", 8),
        c.rod("Quadrant wall brace A", (qx, qy - .064, qz), (wall_x_fn(-1, qy - .064, qz), qy - .064, qz), .007, "tubular", 8),
    ]
    for lx, ly_base, ly_tip, lz_tip, gmat, lname, aname in (
        (-.292, -.245, -.215, .418, "yellow", "Throttle", "ThrottleLever"),
        (-.278, -.288, -.278, .382, "blue", "PropPitch", "PropLever"),
        (-.286, -.334, -.328, .372, "blue", "Mixture", "MixtureLever"),
    ):
        quad_parts.append(c.box("Quadrant guide slot", (lx, ly_base, qz + .014), (.006, .048, .005), "black", .001))
        arm_parts = [c.tube(
            f"{lname} lever arm",
            [(lx, ly_base, qz), (lx + .004, (ly_base + ly_tip) * 0.5, (qz + lz_tip) * 0.5), (lx + .006, ly_tip, lz_tip)],
            .0044, "steel", 3,
        )]
        if lname == "Throttle":
            # Iconic Yak-1 tall angled YELLOW oval throttle grip (sim_il2_yak1_left_console_4k.jpg)
            arm_parts.append(c.rod("Throttle grip", (lx - .014, ly_tip, lz_tip), (lx + .026, ly_tip, lz_tip), .0105, "yellow", 16))
            arm_parts.append(c.disk("Throttle cap", (lx + .027, ly_tip, lz_tip), .0092, .004, "yellow", 14, (1, 0, 0)))
        else:
            # Signature flat circular BLUE/yellow-banded disc knobs for Prop Pitch & Mixture/Supercharger
            arm_parts.append(c.disk(f"{lname} disc", (lx + .006, ly_tip, lz_tip), .0115, .008, "blue", 16, (1, 0, 0)))
            arm_parts.append(c.disk(f"{lname} band", (lx + .006, ly_tip, lz_tip), .0100, .009, "yellow", 14, (1, 0, 0)))
        c.animated_specs.append((aname, arm_parts, (lx, ly_base, qz), None))

    join_meshes("Port throttle quadrant", quad_parts, c.group)
    c.placard_side("Power", qx + .024, qy, qz - .002, .072, .018, normal_x=1.0)

    # 6. Authentic PORT Pneumatic Gear & Flap Selector Levers (matte-grey cylindrical handles w/ silver top caps, R1-11)
    gx_p, gy_p, gz_p = -.288, -.435, .282
    join_meshes("Port pneumatic selector", [
        c.box("Pneumatic valve rail", (gx_p, gy_p, gz_p), (.042, .122, .028), "frame", .003, rotation=(.11, 0, 0)),
        c.rod("Pneumatic wall brace", (gx_p, gy_p, gz_p), (wall_x_fn(-1, gy_p, gz_p), gy_p, gz_p), .007, "tubular", 8),
    ], c.group)
    c.placard_side("Pneumatic", gx_p + .024, gy_p, gz_p - .004, .070, .018, normal_x=1.0)
    for ly, dz_h, aname in ((-.405, .078, "GearLever"), (-.462, .064, "FlapLever")):
        arm = [
            c.strip(f"{aname} arm", (gx_p + .010, ly, gz_p + .008), (gx_p + .026, ly + .010, gz_p + dz_h - .014), .006, .005, "steel"),
            c.rod(f"{aname} handle", (gx_p + .024, ly + .009, gz_p + dz_h - .022), (gx_p + .030, ly + .012, gz_p + dz_h), .0082, "frame", 14),
            c.disk(f"{aname} top cap", (gx_p + .030, ly + .012, gz_p + dz_h + .001), .0078, .004, "alloy", 14, (0, 0, 1)),
        ]
        c.animated_specs.append((aname, arm, (gx_p + .010, ly, gz_p + .008), None))

    # 7. Twin Aft Star-Shaped Pneumatic Air Valves & Port Air-Pressure Gauge
    _star_valve(c, "Main air bottle valve", -.272, -.552, .266, -1, wall_x_fn, mat_key="frame", lobes=5)
    _star_valve(c, "Emergency air valve", -.272, -.618, .258, -1, wall_x_fn, mat_key="olive", lobes=5)

    # Compact port pneumatic air-pressure dial angled inward & up toward pilot eye
    ap_c = Vector((-.276, -.352, .225))
    ap_n = Vector((0.86, -0.35, 0.36)).normalized()
    ap_u = Vector((0.0, 0.0, 1.0))
    c.disk("AirPressure bezel", tuple(ap_c - ap_n * .008), .023, .016, "black", 20, tuple(ap_n))
    c.rod("AirPressure mount", tuple(ap_c - ap_n * .014), (wall_x_fn(-1, ap_c.y, ap_c.z), ap_c.y, ap_c.z), .006, "tubular", 8)
    c.face_oriented("AirPressure dial", tuple(ap_c + ap_n * .001), .020, ap_n, ap_u, "AirPressure")
    c.covers.append(c.face_oriented("AirPressure glass", tuple(ap_c + ap_n * .003), .020, ap_n, ap_u))

    # =========================================================================
    # STARBOARD SIDEWALL (+X): Forward Oil-Cooler Wheel, Detailed KPA-3bis
    # Oxygen Regulator (silver wheel + twin dials + hose), Mid-wall Water-Radiator
    # Wheel + Red Bypass Lever, Engine-Start Star Valve, Primer, Map/First-Aid Box,
    # Copper/Steel Hydraulic Lines & Canopy Lock Lever
    # =========================================================================

    # 1. Forward Brass/Olive Spoked Oil-Cooler Handwheel (next to right panel wing!)
    _spoked_handwheel(
        c, "Oil radiator wheel", .266, -.124, .314, .042,
        rim_mat="olive", spoke_mat="brass", side=1, wall_x_fn=wall_x_fn,
    )
    c.placard_side("OilRad", .284, -.124, .368, .066, .016, normal_x=-1.0)

    # 2. Contoured Cast-Metal KPA-3bis Oxygen Regulator (authentic cylindrical cast valve body + gleaming silver
    #    perforated mixing wheel + twin recessed dials + corrugated hose — NO bright teal brick!, R1-11)
    ox_x, ox_y, ox_z = .282, -.300, .358
    ox_wx = wall_x_fn(1, ox_y, ox_z)
    kpa_parts = [
        # Contoured cast-metal backplate & cylindrical diaphragm drum matching sim_il2_yak1_right_console_4k.jpg
        c.box("KPA-3bis mounting bracket", (ox_x + .010, ox_y, ox_z), (.020, .096, .058), "frame", .004),
        c.disk("KPA-3bis diaphragm drum", (ox_x - .004, ox_y + .022, ox_z - .004), .028, .034, "steel", 24, (1, 0, 0)),
        c.disk("KPA-3bis gauge pod", (ox_x - .002, ox_y - .022, ox_z - .002), .026, .036, "frame", 20, (1, 0, 0)),
        c.rod("KPA-3bis top pipe", (ox_x, ox_y + .038, ox_z + .026), (ox_x, ox_y - .036, ox_z + .026), .0065, "steel", 12),
        c.rod("KPA-3bis wall mount F", (ox_x + .010, ox_y + .036, ox_z), (ox_wx, ox_y + .036, ox_z), .007, "tubular", 8),
        c.rod("KPA-3bis wall mount A", (ox_x + .010, ox_y - .036, ox_z), (ox_wx, ox_y - .036, ox_z), .007, "tubular", 8),
        # Prominent brushed-silver perforated mixing handwheel on forward-inboard face
        c.disk("KPA-3bis mixing wheel", (ox_x - .026, ox_y + .022, ox_z - .004), .021, .009, "alloy", 22, (1, 0, 0)),
        c.disk("KPA-3bis wheel boss", (ox_x - .032, ox_y + .022, ox_z - .004), .0075, .008, "steel", 12, (1, 0, 0)),
        # Brass oxygen shutoff T-valve & hose fitting
        c.disk("KPA-3bis brass union", (ox_x - .014, ox_y - .036, ox_z - .034), .010, .018, "brass", 12, (0, 0, 1)),
        c.box("KPA-3bis shutoff lever", (ox_x - .022, ox_y - .034, ox_z + .020), (.011, .022, .006), "red", .0015),
    ]
    for k in range(6):
        a = math.tau * k / 6.0
        kpa_parts.append(c.disk("KPA wheel hole", (ox_x - .031, ox_y + .022 + .013 * math.cos(a), ox_z - .004 + .013 * math.sin(a)),
                                .0028, .002, "black", 8, (1, 0, 0)))
    join_meshes("KPA-3bis oxygen regulator", kpa_parts, c.group)
    # Corrugated black rubber breathing hose kept separate so KPA-3bis bounding box stays on regulator body
    c.tube("Oxygen breathing hose", [
        (ox_x - .014, ox_y - .036, ox_z - .038),
        (ox_x - .022, ox_y - .095, ox_z - .092),
        (.264, -.460, .210),
        (.288, -.565, .205),
    ], .0095, "rubber", 4)
    c.placard_side("Oxygen", ox_x - .014, ox_y, ox_z + .036, .054, .014, normal_x=-1.0)

    # Twin small KPA-3bis dials (supply pressure & altitude flow) angled cleanly toward pilot eye
    kpa_n = Vector((-0.88, -0.34, 0.32)).normalized()
    for dname, dy_o, dz_o in (("OxygenSupply", -.016, .010), ("OxygenFlow", -.016, -.022)):
        dc = Vector((ox_x - .026, ox_y + dy_o, ox_z + dz_o))
        c.disk(f"{dname} bezel", tuple(dc - kpa_n * .004), .0145, .008, "black", 16, tuple(kpa_n))
        c.face_oriented(f"{dname} dial", tuple(dc + kpa_n * .001), .0128, kpa_n, (0, 0, 1), dname)
        c.covers.append(c.face_oriented(f"{dname} glass", tuple(dc + kpa_n * .0025), .0128, kpa_n, (0, 0, 1)))

    # 3. Mid-wall Olive-Green Spoked Water-Radiator Handwheel + Red Bypass Lever
    _spoked_handwheel(
        c, "Water radiator wheel", .268, -.462, .290, .046,
        rim_mat="green", spoke_mat="olive", side=1, wall_x_fn=wall_x_fn,
    )
    c.placard_side("WaterRad", .286, -.462, .348, .072, .016, normal_x=-1.0)
    # Red bypass valve lever anchored directly into water radiator gearbox (zero floating!)
    join_meshes("Water radiator bypass lever", [
        c.rod("Radiator bypass rod", (.286, -.446, .290), (.252, -.402, .332), .004, "steel", 10),
        c.knob_sculpted("Radiator bypass knob", .250, -.400, .336, .0075, .0075, .0075, "red"),
    ], c.group)

    # 4. Lower Starboard Rail: Star-Shaped Engine-Start Valve, Fuel Primer, Oil Injector & Aft Boxes
    _star_valve(c, "Engine start air valve", .276, -.208, .220, 1, wall_x_fn, mat_key="frame", lobes=5)
    c.placard_side("StartAir", .288, -.208, .190, .060, .015, normal_x=-1.0)

    # Fuel primer syringe pump & oil-dilution plunger mounted solidly to starboard wall
    join_meshes("Starboard primer and injector", [
        c.disk("Fuel primer barrel", (.282, -.330, .212), .011, .048, "brass", 14, (0, 1, 0)),
        c.rod("Fuel primer wall mount", (.282, -.330, .212), (wall_x_fn(1, -.330, .212), -.330, .212), .007, "tubular", 8),
        c.rod("Fuel primer stem", (.282, -.354, .212), (.282, -.382, .212), .004, "steel", 10),
        c.box("Fuel primer T-handle", (.282, -.384, .212), (.008, .008, .030), "alloy", .0015),
        c.disk("Oil injector knob", (.276, -.272, .218), .010, .016, "bakelite_brown", 12, (1, 0, 0)),
        c.rod("Oil injector wall mount", (.276, -.272, .218), (wall_x_fn(1, -.272, .218), -.272, .218), .007, "tubular", 8),
    ], c.group)

    # Compact aft starboard RSI-4 remote control head & detailed First-Aid tin (R1-12: crisp dials/stencils, no blank box!)
    rx, ry, rz = .294, -.592, .358
    join_meshes("RSI-4 radio controller", [
        c.box("RSI-4 box", (rx, ry, rz), (.046, .112, .072), "paint", .005),
        c.box("RSI-4 face bezel", (rx - .022, ry, rz), (.006, .096, .058), "frame", .002),
        c.rod("RSI-4 wall mount", (rx, ry, rz), (wall_x_fn(1, ry, rz), ry, rz), .007, "tubular", 8),
        c.disk("RSI-4 tuning dial", (rx - .027, ry + .022, rz + .004), .015, .008, "alloy", 16, (1, 0, 0)),
        c.disk("RSI-4 tuning knob", (rx - .031, ry + .022, rz + .004), .0085, .008, "black", 14, (1, 0, 0)),
        c.disk("RSI-4 volume knob", (rx - .028, ry - .024, rz - .012), .0085, .009, "bakelite_brown", 12, (1, 0, 0)),
        c.rod("RSI-4 mode toggle", (rx - .026, ry - .024, rz + .014), (rx - .036, ry - .024, rz + .018), .0020, "alloy", 8),
    ], c.group)
    c.placard_side("Radio", rx - .027, ry - .002, rz + .022, .048, .020, normal_x=-1.0)
    # Detailed aft starboard First-Aid case with crisp red-cross emblem & clasp (sim_il2_yak1_right_console_4k.jpg)
    join_meshes("Starboard map and first-aid case", [
        c.box("First-aid tin body", (.298, -.615, .232), (.036, .122, .090), "paint", .005),
        c.rod("First-aid wall mount", (.300, -.615, .232), (wall_x_fn(1, -.615, .232), -.615, .232), .006, "tubular", 8),
        c.disk("First-aid emblem oval", (.279, -.615, .226), .026, .003, "ink", 18, (1, 0, 0)),
        c.box("First-aid cross H", (.277, -.615, .226), (.003, .034, .010), "red", .0005),
        c.box("First-aid cross V", (.277, -.615, .226), (.003, .010, .034), "red", .0005),
        c.box("First-aid clasp", (.279, -.615, .268), (.006, .016, .014), "steel", .001),
    ], c.group)
    c.placard_side("FirstAid", .278, -.615, .260, .044, .020, normal_x=-1.0)

    # 5. Subtle Starboard Copper/Steel Hydraulic Lines along lower truss & Upper Canopy-Lock Lever
    pipe_ys = [-0.66, -0.44, -0.22, -0.02]
    for j, (z_l, mat_l) in enumerate(((0.138, "copper"), (0.156, "steel"))):
        pts_l = [(wall_x_fn(1, yl, z_l) - .006, yl, z_l) for yl in pipe_ys]
        c.tube("Starboard hydraulic line", pts_l, .0025, mat_l, 2)
    # Long slender canopy-lock latch lever along upper starboard sill rail
    join_meshes("Starboard canopy lock lever", [
        c.box("Canopy lock bracket", (.306, -.240, .456), (.020, .042, .020), "frame", .002),
        c.rod("Canopy lock shaft", (.302, -.240, .456), (.288, -.350, .452), .0038, "steel", 10),
        c.knob_sculpted("Canopy lock handle", .286, -.356, .452, .007, .012, .007, "black"),
    ], c.group)
