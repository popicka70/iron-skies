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

    # 1. Upper-sill recessed black Electrical Switchboard (port sill, y = -0.52..-0.30, z = 0.432)
    ex, ey, ez = -.302, -.410, .430
    ewx = wall_x_fn(-1, ey, ez)
    sw_parts = [
        c.box("Port electrical board", (ex, ey, ez), (.034, .188, .054), "black", .004),
        c.rod("Electrical board mount F", (ex, ey + .065, ez), (ewx, ey + .065, ez), .006, "tubular", 8),
        c.rod("Electrical board mount A", (ex, ey - .065, ez), (ewx, ey - .065, ez), .006, "tubular", 8),
    ]
    for i in range(5):
        sy = ey + .066 - i * .030
        sw_parts.append(c.disk("Switch nut", (ex + .018, sy, ez - .007), .0048, .005, "steel", 10, (1, 0, 0)))
        sw_parts.append(c.rod("Switch toggle", (ex + .020, sy, ez - .007), (ex + .034, sy, ez + .001),
                              .0022, "red" if i == 0 else "alloy", 8))
    # Two small dimmer rheostats at aft end of switchboard
    for ry in (ey - .068, ey - .084):
        sw_parts.append(c.disk("Panel rheostat", (ex + .020, ry, ez - .005), .0075, .008, "bakelite_brown", 12, (1, 0, 0)))
    join_meshes("Port electrical switchboard", sw_parts, c.group)
    c.placard_side("Electrical", ex + .020, ey + .008, ez + .014, .092, .018, normal_x=1.0)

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

    # 5. Open-rack Klimov M-105PA Throttle / Prop / Mixture / Supercharger Quadrant (port mid-forward)
    qx, qy, qz = -.288, -.288, .312
    quad_parts = [
        c.box("Port quadrant frame", (qx, qy, qz), (.058, .165, .048), "paint", .004),
        c.rod("Quadrant wall brace F", (qx, qy + .062, qz), (wall_x_fn(-1, qy + .062, qz), qy + .062, qz), .007, "tubular", 8),
        c.rod("Quadrant wall brace A", (qx, qy - .062, qz), (wall_x_fn(-1, qy - .062, qz), qy - .062, qz), .007, "tubular", 8),
    ]
    for lx, ly_tip, lz_tip, gmat, lname, aname in (
        (-.302, -.238, .422, "black", "Throttle", "ThrottleLever"),
        (-.282, -.274, .406, "alloy", "PropPitch", "PropLever"),
        (-.264, -.306, .392, "red", "Mixture", "MixtureLever"),
    ):
        quad_parts.append(c.box("Quadrant guide slot", (lx, qy - .004, qz + .024), (.008, .112, .007), "frame", .0015))
        arm_parts = [c.tube(
            f"{lname} lever arm",
            [(lx, qy, qz), (lx, qy - .004, qz + .048), (lx, ly_tip, lz_tip)],
            .0048, "steel", 3,
        )]
        if lname == "Throttle":
            arm_parts.append(c.rod("Throttle grip", (lx - .020, ly_tip, lz_tip), (lx + .020, ly_tip, lz_tip), .0105, "rubber", 16))
            arm_parts.append(c.disk("Throttle R/T button", (lx - .022, ly_tip, lz_tip), .0048, .004, "red", 12, (1, 0, 0)))
        else:
            arm_parts.append(c.knob_sculpted(f"{lname} knob", lx, ly_tip, lz_tip, .0085, .010, .0085, gmat))
        c.animated_specs.append((aname, arm_parts, (lx, qy, qz), None))

    # 2-speed M-105PA supercharger lever mounted on forward end of quadrant
    quad_parts.append(c.strip("Supercharger lever", (-.272, -.218, .326), (-.260, -.204, .378), .006, .006, "steel"))
    quad_parts.append(c.knob_sculpted("Supercharger knob", -.258, -.202, .382, .0075, .0075, .0075, "yellow"))
    join_meshes("Port throttle quadrant", quad_parts, c.group)
    c.placard_side("Power", qx + .032, qy, qz - .002, .072, .018, normal_x=1.0)

    # 6. Authentic PORT Pneumatic Gear & Flap Selector Levers (right aft of throttle quadrant!)
    gx_p, gy_p, gz_p = -.288, -.435, .282
    join_meshes("Port pneumatic selector", [
        c.box("Pneumatic valve body", (gx_p, gy_p, gz_p), (.052, .118, .048), "paint", .004),
        c.rod("Pneumatic wall brace", (gx_p, gy_p, gz_p), (wall_x_fn(-1, gy_p, gz_p), gy_p, gz_p), .007, "tubular", 8),
    ], c.group)
    c.placard_side("Pneumatic", gx_p + .029, gy_p, gz_p - .004, .070, .018, normal_x=1.0)
    for ly, lmat, aname in ((-.405, "red", "GearLever"), (-.462, "alloy", "FlapLever")):
        arm = [
            c.strip(f"{aname} arm", (gx_p + .014, ly, gz_p + .010), (gx_p + .038, ly + .012, gz_p + .068), .006, .005, "steel"),
            c.knob_sculpted(f"{aname} knob", gx_p + .040, ly + .014, gz_p + .072, .0085, .0085, .0085, lmat),
        ]
        c.animated_specs.append((aname, arm, (gx_p + .014, ly, gz_p + .010), None))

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

    # 2. Detailed KPA-3bis Oxygen Regulator (sculpted slate-blue/steel body, silver perforated mixing wheel,
    #    twin angled oxygen dials, brass valve unions, corrugated breathing hose - NOT a bright blue cube!)
    ox_x, ox_y, ox_z = .282, -.300, .358
    ox_wx = wall_x_fn(1, ox_y, ox_z)
    kpa_parts = [
        c.box("KPA-3bis regulator body", (ox_x, ox_y, ox_z), (.046, .112, .076), "blue", .006),
        c.box("KPA-3bis top manifold", (ox_x, ox_y, ox_z + .040), (.038, .086, .016), "steel", .003),
        c.rod("KPA-3bis wall mount F", (ox_x + .010, ox_y + .038, ox_z), (ox_wx, ox_y + .038, ox_z), .007, "tubular", 8),
        c.rod("KPA-3bis wall mount A", (ox_x + .010, ox_y - .038, ox_z), (ox_wx, ox_y - .038, ox_z), .007, "tubular", 8),
        # Prominent brushed-silver perforated mixing handwheel on forward-inboard face
        c.disk("KPA-3bis mixing wheel", (ox_x - .028, ox_y + .026, ox_z - .004), .020, .009, "alloy", 20, (1, 0, 0)),
        c.disk("KPA-3bis wheel boss", (ox_x - .034, ox_y + .026, ox_z - .004), .007, .008, "steel", 12, (1, 0, 0)),
        # Brass oxygen shutoff T-valve & hose fitting
        c.disk("KPA-3bis brass union", (ox_x - .016, ox_y - .040, ox_z - .034), .010, .018, "brass", 12, (0, 0, 1)),
        c.box("KPA-3bis shutoff lever", (ox_x - .026, ox_y - .036, ox_z + .020), (.012, .024, .007), "red", .0015),
    ]
    # Small dark perforation dimples around the silver KPA-3bis mixing wheel
    for k in range(6):
        a = math.tau * k / 6.0
        kpa_parts.append(c.disk("KPA wheel hole", (ox_x - .033, ox_y + .026 + .012 * math.cos(a), ox_z - .004 + .012 * math.sin(a)),
                                .0028, .002, "black", 8, (1, 0, 0)))
    join_meshes("KPA-3bis oxygen regulator", kpa_parts, c.group)
    # Corrugated black rubber breathing hose kept separate so KPA-3bis bounding box stays on regulator body
    c.tube("Oxygen breathing hose", [
        (ox_x - .016, ox_y - .040, ox_z - .038),
        (ox_x - .024, ox_y - .095, ox_z - .092),
        (.264, -.460, .210),
        (.288, -.565, .205),
    ], .0095, "rubber", 4)
    c.placard_side("Oxygen", ox_x - .026, ox_y, ox_z + .030, .054, .014, normal_x=-1.0)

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

    # Compact aft starboard RSI-4 remote control head & map pocket / first-aid tin
    rx, ry, rz = .294, -.592, .358
    join_meshes("RSI-4 radio controller", [
        c.box("RSI-4 box", (rx, ry, rz), (.048, .112, .068), "black", .005),
        c.rod("RSI-4 wall mount", (rx, ry, rz), (wall_x_fn(1, ry, rz), ry, rz), .007, "tubular", 8),
        c.disk("RSI-4 tuning knob", (rx - .028, ry + .022, rz - .008), .010, .010, "bakelite_brown", 14, (1, 0, 0)),
        c.disk("RSI-4 volume knob", (rx - .028, ry - .022, rz - .008), .0085, .009, "black", 12, (1, 0, 0)),
    ], c.group)
    # Map pocket / first-aid case tucked on lower aft starboard wall
    c.box("Starboard map and first-aid case", (.298, -.615, .232), (.036, .125, .092), "paint", .005)
    c.rod("Map case clasp", (.279, -.615, .270), (.279, -.615, .254), .0035, "steel", 8)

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
