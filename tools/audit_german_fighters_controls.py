#!/usr/bin/env python3
"""Audit German fighter cockpit-control bindings, [see_through] configs, and exterior kinematics.

Pure Python (no Blender or Godot required) so CI and ``tests/python`` can catch regressions
mechanically across all 9 German fighters:
  bf109-f2, bf109-g6, bf109-k4, fw190-a8, fw190-d9, bf110-g4, me262-a1a, me163-b1a, ho229-v3.

Usage:
    python3 tools/audit_german_fighters_controls.py [--json build/german-fighters-audit.json]
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import math
from pathlib import Path
import re
import struct
import sys
import tomllib

import numpy as np

ROOT = Path(__file__).resolve().parents[1]

GERMAN_FIGHTERS = (
    "bf109-f2",
    "bf109-g6",
    "bf109-k4",
    "fw190-a8",
    "fw190-d9",
    "bf110-g4",
    "me262-a1a",
    "me163-b1a",
    "ho229-v3",
)

FIXED_TAILWHEEL_IDS = frozenset({"bf109-f2", "bf109-g6", "bf110-g4"})
GYRO_GUNSIGHT_IDS = frozenset({"fw190-d9"})
TWIN_RUDDER_IDS = frozenset({"bf110-g4"})
DRAG_RUDDER_IDS = frozenset({"ho229-v3"})
BF109_RADIATOR_IDS = frozenset({"bf109-f2", "bf109-g6", "bf109-k4"})

# Required stowed-undercarriage bay nodes across LOD0-LOD2 so empty in-flight wheel bays never regress.
REQUIRED_GEAR_STOWED: dict[str, tuple[str, ...]] = {
    "bf109-f2": ("GearStowedL", "GearStowedR"),
    "bf109-g6": ("GearStowedL", "GearStowedR"),
    "bf109-k4": ("GearStowedL", "GearStowedR", "GearStowedTail"),
    "fw190-a8": ("GearStowedL", "GearStowedR"),
    "fw190-d9": ("GearStowedL", "GearStowedR"),
    "bf110-g4": ("GearStowedL", "GearStowedR"),
    "me262-a1a": ("GearStowedL", "GearStowedR", "GearStowedTail"),
    "me163-b1a": (),
    "ho229-v3": ("GearStowedL", "GearStowedR", "GearStowedTail"),
}

# Expected C# kinematic style per German fighter for controls that exist in the cockpit GLB.
EXPECTED_FLAP_STYLES = {
    "bf109-f2": "ConcentricHandwheel",
    "bf109-g6": "ConcentricHandwheel",
    "bf109-k4": "ConcentricHandwheel",
    "bf110-g4": "ConsoleAftLever",
    "me262-a1a": "ForwardSidewallLever",
    "me163-b1a": "ConsoleForwardLever",
    "ho229-v3": "ForwardSidewallLever",
}

EXPECTED_GEAR_STYLES = {
    "bf110-g4": "DefaultConsoleLever",
    "me262-a1a": "ForwardSidewallLever",
    "me163-b1a": "DefaultConsoleLever",
    "ho229-v3": "ForwardSidewallLever",
}

FLAP_ANGLES_DEG = {
    "ConcentricHandwheel": (0.0, -720.0),
    "ForwardSidewallLever": (20.0, -35.0),
    "ConsoleAftLever": (-25.0, 20.0),
    "ConsoleForwardLever": (0.0, 50.0),
    "DefaultToggle": (0.0, 115.0),
}

GEAR_ANGLES_DEG = {
    "ForwardSidewallLever": (25.0, -25.0),
    "DefaultConsoleLever": (-25.0, 25.0),
}


def read_glb(path: Path) -> tuple[dict, bytes]:
    data = path.read_bytes()
    if len(data) < 20 or data[:4] != b"glTF":
        raise ValueError(f"not a valid GLB: {path}")
    json_len = struct.unpack_from("<I", data, 12)[0]
    gltf = json.loads(data[20:20 + json_len].decode("utf-8"))
    bin_off = 20 + json_len
    if bin_off + 8 <= len(data):
        bin_len = struct.unpack_from("<I", data, bin_off)[0]
        blob = data[bin_off + 8:bin_off + 8 + bin_len]
    else:
        blob = b""
    return gltf, blob


def glb_nodes_by_name(gltf: dict) -> dict[str, dict]:
    return {
        node["name"]: node
        for node in gltf.get("nodes", [])
        if isinstance(node.get("name"), str) and node["name"]
    }


def node_mesh_bounds(gltf: dict, node: dict) -> tuple[list[float], list[float]] | None:
    if "mesh" not in node:
        return None
    mesh = gltf["meshes"][node["mesh"]]
    mn = [math.inf, math.inf, math.inf]
    mx = [-math.inf, -math.inf, -math.inf]
    found = False
    for prim in mesh.get("primitives", []):
        pos_idx = prim.get("attributes", {}).get("POSITION")
        if pos_idx is None:
            continue
        acc = gltf["accessors"][pos_idx]
        if "min" in acc and "max" in acc:
            found = True
            for i in range(3):
                mn[i] = min(mn[i], float(acc["min"][i]))
                mx[i] = max(mx[i], float(acc["max"][i]))
    return (mn, mx) if found else None


def _quat_to_mat3(q: list[float]) -> np.ndarray:
    x, y, z, w = q
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ], dtype=np.float64)


def _node_world_matrix(gltf: dict, target_idx: int) -> np.ndarray:
    parents: dict[int, int] = {}
    for idx, node in enumerate(gltf.get("nodes", [])):
        for child in node.get("children", []):
            parents[child] = idx
    chain = []
    cur: int | None = target_idx
    while cur is not None:
        chain.append(cur)
        cur = parents.get(cur)
    mat = np.eye(4, dtype=np.float64)
    for idx in reversed(chain):
        node = gltf["nodes"][idx]
        local = np.eye(4, dtype=np.float64)
        if "matrix" in node:
            local = np.array(node["matrix"], dtype=np.float64).reshape((4, 4), order="F")
        else:
            s = node.get("scale", [1.0, 1.0, 1.0])
            r = _quat_to_mat3(node.get("rotation", [0.0, 0.0, 0.0, 1.0]))
            t = node.get("translation", [0.0, 0.0, 0.0])
            local[:3, :3] = r * np.asarray(s, dtype=np.float64)
            local[:3, 3] = np.asarray(t, dtype=np.float64)
        mat = mat @ local
    return mat


def _accessor_array(gltf: dict, blob: bytes, acc_idx: int) -> np.ndarray:
    acc = gltf["accessors"][acc_idx]
    bv = gltf["bufferViews"][acc["bufferView"]]
    offset = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    count = acc["count"]
    comp_map = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
    type_n = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[acc["type"]]
    dtype = comp_map[acc["componentType"]]
    stride = bv.get("byteStride", np.dtype(dtype).itemsize * type_n)
    if stride == np.dtype(dtype).itemsize * type_n:
        arr = np.frombuffer(blob, dtype=dtype, count=count * type_n, offset=offset)
        return arr.reshape((count, type_n)) if type_n > 1 else arr
    out = np.empty((count, type_n), dtype=dtype)
    for i in range(count):
        out[i] = np.frombuffer(blob, dtype=dtype, count=type_n, offset=offset + i * stride)
    return out if type_n > 1 else out[:, 0]


def measure_armour_pane_rake_deg(gltf: dict, blob: bytes) -> float | None:
    nodes = gltf.get("nodes", [])
    target = next((i for i, n in enumerate(nodes) if n.get("name") == "ArmourPane" and "mesh" in n), None)
    if target is None:
        return None
    world = _node_world_matrix(gltf, target)
    mesh = gltf["meshes"][nodes[target]["mesh"]]
    tris = []
    for prim in mesh.get("primitives", []):
        pos = _accessor_array(gltf, blob, prim["attributes"]["POSITION"]).astype(np.float64)
        hom = np.hstack([pos, np.ones((len(pos), 1))])
        pts = (hom @ world.T)[:, :3]
        if "indices" in prim:
            idx = _accessor_array(gltf, blob, prim["indices"]).astype(np.int64)
            pts = pts[idx]
        n_tris = len(pts) - (len(pts) % 3)
        if n_tris >= 3:
            tris.append(pts[:n_tris].reshape((-1, 3, 3)))
    if not tris:
        return None
    tri_arr = np.concatenate(tris, axis=0)
    forward = np.array([0.0, 0.0, -1.0])
    normals = np.cross(tri_arr[:, 1] - tri_arr[:, 0], tri_arr[:, 2] - tri_arr[:, 0])
    flip = (normals @ forward) < 0.0
    normals[flip] = -normals[flip]
    ref = normals.sum(axis=0)
    ref_len = float(np.linalg.norm(ref))
    if ref_len < 1e-12:
        return None
    ref /= ref_len
    areas = np.linalg.norm(normals, axis=1)
    keep = (areas > 0.0) & ((normals @ ref) >= 0.8 * areas)
    final_n = normals[keep].sum(axis=0)
    final_len = float(np.linalg.norm(final_n))
    if final_len < 1e-12:
        return None
    final_n /= final_len
    return math.degrees(math.asin(max(-1.0, min(1.0, float(final_n[1])))))


def parse_csharp_sources() -> dict:
    fighter_src = (ROOT / "game/scripts/FighterCockpit.cs").read_text(encoding="utf-8")
    motion_src = (ROOT / "game/scripts/FighterCockpitMotionModel.cs").read_text(encoding="utf-8")
    gear_src = (ROOT / "game/scripts/FleetExteriorKinematicsModel.Gear.cs").read_text(encoding="utf-8")
    fleet_src = (ROOT / "game/scripts/FleetExteriorKinematicsModel.cs").read_text(encoding="utf-8")
    gallery_src = (ROOT / "game/scripts/GalleryShowcaseModel.cs").read_text(encoding="utf-8")
    loading_src = (ROOT / "game/scripts/AircraftVisual.LoadingAndLods.cs").read_text(encoding="utf-8")
    fracture_src = (ROOT / "game/scripts/AircraftVisual.DamageFracture.cs").read_text(encoding="utf-8")
    optics_src = (ROOT / "src/IronSkies.FlightModel/Control/ArmoredWindscreenOptics.cs").read_text(encoding="utf-8")

    # Parse FighterCockpitMotionModel flap/gear switch tables.
    def _parse_style_switch(src: str, fn_name: str, enum_name: str) -> dict[str, str]:
        m = re.search(rf"{fn_name}\(string\? aircraftId\)\s*=>\s*aircraftId\s*switch\s*\{{(.*?)\}};", src, re.S)
        mapping: dict[str, str] = {}
        if not m:
            return mapping
        for line in m.group(1).splitlines():
            arm = re.search(rf"(.*)=>\s*{enum_name}\.(\w+)", line)
            if not arm:
                continue
            for aid in re.findall(r'"([a-z0-9-]+)"', arm.group(1)):
                mapping[aid] = arm.group(2)
        return mapping

    flap_styles = _parse_style_switch(motion_src, "ResolveFlapControlStyle", "FlapControlStyle")
    gear_styles = _parse_style_switch(motion_src, "ResolveGearControlStyle", "GearControlStyle")

    gyro_match = re.search(r"HasGyroGunsight\(string\? aircraftId\)\s*=>\s*aircraftId\s+is\s*(.*?);", motion_src, re.S)
    gyro_ids = set(re.findall(r'"([a-z0-9-]+)"', gyro_match.group(1))) if gyro_match else set()

    fixed_tail_match = re.search(r"HasFixedTailwheel\(string\? aircraftId\)\s*=>\s*(.*?);", gallery_src, re.S)
    fixed_tail_ids = set(re.findall(r'"([a-z0-9-]+)"', fixed_tail_match.group(1))) if fixed_tail_match else set()

    # Parse ResolveGearKinematics cases in FleetExteriorKinematicsModel.Gear.cs.
    gear_kinematics: dict[str, tuple[str, str]] = {}
    gk_match = re.search(r"ResolveGearKinematics\(string\? aircraftId\)\s*=>\s*aircraftId\s*switch\s*\{(.*?)\n\s*\};", gear_src, re.S)
    if gk_match:
        for block in re.finditer(
            r'((?:"[a-z0-9-]+"\s*(?:or\s*)?)+)=>\s*new\s+GearKinematicsSpec\((.*?)\),',
            gk_match.group(1),
            re.S,
        ):
            main_m = re.search(r"MainMode:\s*MainGearRetractMode\.(\w+)", block.group(2))
            tail_m = re.search(r"TailMode:\s*TailGearRetractMode\.(\w+)", block.group(2))
            if main_m and tail_m:
                for aid in re.findall(r'"([a-z0-9-]+)"', block.group(1)):
                    gear_kinematics[aid] = (main_m.group(1), tail_m.group(1))

    # Parse ArmoredWindscreenOptics reference rake per aircraft.
    ref_rakes: dict[str, float] = {}
    for m in re.finditer(
        r'"([a-z0-9-]+)"\s*=>\s*new\("[^"]+",\s*[^,]+,\s*[^,]+,\s*[^,]+,\s*[^,]+,\s*([0-9.]+),',
        optics_src,
    ):
        ref_rakes[m.group(1)] = float(m.group(2))

    # Parse FighterCockpit bound needle names (all quoted Needle* tokens in FighterCockpit.cs).
    bound_needles = set(re.findall(r'"(Needle[A-Za-z0-9]+)"', fighter_src))
    # Also expand twin-engine Left/Right prefixes built dynamically in UpdatePistonEngine.
    for base in ("NeedleRpm", "NeedleBoost", "NeedleCoolant", "NeedleOilTemp"):
        for suffix in ("Left", "Right"):
            bound_needles.add(base + suffix)

    # Parse ContractNodes and DamageFracture mapping for GearStowed*.
    contract_match = re.search(r"ContractNodes\s*=\s*new\(.*?\)\s*\{(.*?)\};", loading_src, re.S)
    contract_nodes = set(re.findall(r'"([A-Za-z0-9_]+)"', contract_match.group(1))) if contract_match else set()
    fracture_nodes = set(re.findall(r'"(GearStowed[A-Za-z]+)"', fracture_src))

    # Parse FleetExteriorKinematicsModel flapLeft and bf109-g6 rudderLeftOrSingle.
    profiles_flap: dict[str, list[float] | None] = {}
    profiles_rudder: dict[str, list[float] | None] = {}
    for m in re.finditer(r"KinematicsProfile (Profile\w+) = BuildProfile\((.*?)\);", fleet_src, re.S):
        body = m.group(2)
        fm = re.search(r"flapLeft:\s*H\(([^)]*)\)", body)
        rm = re.search(r"rudderLeftOrSingle:\s*H\(([^)]*)\)", body)
        profiles_flap[m.group(1)] = [float(v.strip().rstrip("f")) for v in fm.group(1).split(",")] if fm else None
        profiles_rudder[m.group(1)] = [float(v.strip().rstrip("f")) for v in rm.group(1).split(",")] if rm else None
    profile_map = {m.group(1): m.group(2) for m in re.finditer(r'"([\w-]+)" => (Profile\w+)', fleet_src)}

    return {
        "flap_styles": flap_styles,
        "gear_styles": gear_styles,
        "gyro_ids": gyro_ids,
        "fixed_tail_ids": fixed_tail_ids,
        "gear_kinematics": gear_kinematics,
        "ref_rakes": ref_rakes,
        "bound_needles": bound_needles,
        "contract_nodes": contract_nodes,
        "fracture_nodes": fracture_nodes,
        "profiles_flap": profiles_flap,
        "profiles_rudder": profiles_rudder,
        "profile_map": profile_map,
    }


def _match_any(name: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatchcase(name.lower(), p.lower()) for p in patterns)


def _lever_tip_y_after_x_rot(y: float, z: float, theta_deg: float) -> float:
    rad = math.radians(theta_deg)
    return y * math.cos(rad) - z * math.sin(rad)


def audit_all() -> dict:
    cs = parse_csharp_sources()
    global_errors: list[str] = []
    for node_name in ("GearStowedL", "GearStowedR", "GearStowedTail"):
        if node_name not in cs["contract_nodes"]:
            global_errors.append(f"AircraftVisual.LoadingAndLods.cs ContractNodes missing {node_name}")
        if node_name not in cs["fracture_nodes"]:
            global_errors.append(f"AircraftVisual.DamageFracture.cs missing {node_name} mapping")

    per_aircraft: list[dict] = []
    for aid in GERMAN_FIGHTERS:
        errors: list[str] = []
        info: dict = {"aircraft": aid}

        # 1. cockpit_geometry.toml checks.
        cfg_path = ROOT / "art/aircraft" / aid / "cockpit_geometry.toml"
        parts_path = ROOT / "game/assets/aircraft" / aid / "model" / f"{aid}_cockpit_parts.json"
        cockpit_path = ROOT / "game/assets/aircraft" / aid / "model" / f"{aid}_cockpit.glb"
        lod0_path = ROOT / "game/assets/aircraft" / aid / "model" / f"{aid}_lod0.glb"

        cfg = tomllib.loads(cfg_path.read_text(encoding="utf-8"))
        parts_raw = json.loads(parts_path.read_text(encoding="utf-8")).get("parts", {})
        part_names = sorted(str(v) for v in (parts_raw.values() if isinstance(parts_raw, dict) else parts_raw))

        deck_patterns = cfg.get("see_through", {}).get("deck_objects", [])
        if not deck_patterns:
            errors.append("cockpit_geometry.toml missing [see_through].deck_objects")
        else:
            matched_decks = [n for n in part_names if _match_any(n, deck_patterns)]
            info["see_through_decks"] = matched_decks
            if not matched_decks:
                errors.append(f"[see_through].deck_objects {deck_patterns} matches no part in {parts_path.name}")

        controls_cfg = cfg.get("controls", {})
        if not controls_cfg.get("require_control_column", False):
            errors.append("cockpit_geometry.toml missing [controls] require_control_column = true")
        if "ControlColumn" not in controls_cfg.get("column_objects", []):
            errors.append("cockpit_geometry.toml [controls].column_objects missing ControlColumn")

        glazing_patterns = cfg.get("glazing", {}).get("objects", [])
        pane_parts = [n for n in part_names if any(k in n for k in ("HoodPane", "QuarterPane", "ArmourPane"))]
        unmatched_panes = [n for n in pane_parts if not _match_any(n, glazing_patterns)]
        if unmatched_panes:
            errors.append(f"[glazing].objects {glazing_patterns} misses joined pane parts {unmatched_panes}")

        # 2. Cockpit GLB bindings, lever directions, needles, and ArmourPane rake.
        c_gltf, c_blob = read_glb(cockpit_path)
        c_nodes = glb_nodes_by_name(c_gltf)

        for req_ctrl in ("ControlColumn", "RudderPedalLeft", "RudderPedalRight", "ThrottleLever"):
            if req_ctrl not in c_nodes:
                errors.append(f"{cockpit_path.name} missing control node {req_ctrl}")
            elif node_mesh_bounds(c_gltf, c_nodes[req_ctrl]) is None:
                errors.append(f"{cockpit_path.name} control node {req_ctrl} has empty geometry")

        cockpit_needles = sorted(nm for nm in c_nodes if nm.startswith("Needle"))
        dead_needles = [nm for nm in cockpit_needles if nm not in cs["bound_needles"]]
        info["needle_count"] = len(cockpit_needles)
        if dead_needles:
            errors.append(f"unbound/dead cockpit needles in {cockpit_path.name}: {dead_needles}")

        if "FlapLever" in c_nodes:
            bounds = node_mesh_bounds(c_gltf, c_nodes["FlapLever"])
            actual_style = cs["flap_styles"].get(aid, "DefaultToggle")
            expected_style = EXPECTED_FLAP_STYLES.get(aid)
            if actual_style != expected_style:
                errors.append(f"FlapLever style mismatch: got {actual_style}, expected {expected_style}")
            if bounds is not None:
                mn, mx = bounds
                up_deg, down_deg = FLAP_ANGLES_DEG[actual_style]
                if actual_style == "ConcentricHandwheel":
                    if not (abs(mn[1] + mx[1]) < 0.01 and abs(mn[2] + mx[2]) < 0.01 and mx[1] > 0.05):
                        errors.append(f"FlapLever mapped to ConcentricHandwheel but bounds are not concentric: {mn}..{mx}")
                elif actual_style == "ForwardSidewallLever":
                    tip_up = _lever_tip_y_after_x_rot(mx[1], mn[2], up_deg)
                    tip_dn = _lever_tip_y_after_x_rot(mx[1], mn[2], down_deg)
                    if not (tip_up > tip_dn):
                        errors.append(f"ForwardSidewallLever FlapLever inverted: tip_up={tip_up:.4f} <= tip_dn={tip_dn:.4f}")
                elif actual_style in ("ConsoleAftLever", "ConsoleForwardLever"):
                    arm_z = mx[2] if abs(mx[2]) >= abs(mn[2]) else mn[2]
                    for deg in (up_deg, 0.5 * (up_deg + down_deg), down_deg):
                        tip_y = _lever_tip_y_after_x_rot(mx[1], arm_z, deg)
                        if tip_y < 0.025:
                            errors.append(f"{actual_style} FlapLever clips console at {deg} deg (tip_y={tip_y:.4f} m)")

        if "GearLever" in c_nodes:
            bounds = node_mesh_bounds(c_gltf, c_nodes["GearLever"])
            actual_style = cs["gear_styles"].get(aid, "DefaultConsoleLever")
            expected_style = EXPECTED_GEAR_STYLES.get(aid)
            if actual_style != expected_style:
                errors.append(f"GearLever style mismatch: got {actual_style}, expected {expected_style}")
            if bounds is not None and actual_style == "ForwardSidewallLever":
                mn, mx = bounds
                up_deg, down_deg = GEAR_ANGLES_DEG[actual_style]
                tip_up = _lever_tip_y_after_x_rot(mx[1], mn[2], up_deg)
                tip_dn = _lever_tip_y_after_x_rot(mx[1], mn[2], down_deg)
                if not (tip_up > tip_dn):
                    errors.append(f"ForwardSidewallLever GearLever inverted: tip_up={tip_up:.4f} <= tip_dn={tip_dn:.4f}")

        if (aid in GYRO_GUNSIGHT_IDS) != (aid in cs["gyro_ids"]):
            errors.append(f"HasGyroGunsight mismatch for {aid}")

        measured_rake = measure_armour_pane_rake_deg(c_gltf, c_blob)
        ref_rake = cs["ref_rakes"].get(aid)
        if measured_rake is None or ref_rake is None:
            errors.append(f"missing ArmourPane rake measurement or spec (measured={measured_rake}, ref={ref_rake})")
        else:
            info["armour_rake_deg"] = round(measured_rake, 2)
            info["ref_rake_deg"] = ref_rake
            if abs(measured_rake - ref_rake) > 3.0:
                errors.append(
                    f"ArmourPane rake {measured_rake:.1f} deg differs from ArmoredWindscreenOptics {ref_rake:.1f} deg by > 3 deg"
                )

        # 3. Exterior GLB gear & control-surface contracts.
        e_gltf, _ = read_glb(lod0_path)
        e_nodes = glb_nodes_by_name(e_gltf)
        req_ext = ["GearMainL", "GearMainR", "GearTail", "AileronL", "AileronR", "ElevatorL", "ElevatorR", "FlapL", "FlapR"]
        req_ext += ["RudderL", "RudderR"] if aid in TWIN_RUDDER_IDS else ["Rudder"]
        if aid in DRAG_RUDDER_IDS:
            req_ext += ["DragRudderUpperL", "DragRudderLowerL", "DragRudderUpperR", "DragRudderLowerR"]
        if aid in BF109_RADIATOR_IDS:
            req_ext += ["RadiatorFlapL", "RadiatorFlapR"]
        missing_ext = [n for n in req_ext if n not in e_nodes]
        if missing_ext:
            errors.append(f"{lod0_path.name} missing exterior contract nodes: {missing_ext}")

        req_stowed = REQUIRED_GEAR_STOWED.get(aid, ())
        info["gear_stowed_present"] = [n for n in ("GearStowedL", "GearStowedR", "GearStowedTail") if n in e_nodes]
        if req_stowed:
            for lod in (0, 1, 2):
                lod_path = lod0_path if lod == 0 else ROOT / "game/assets/aircraft" / aid / "model" / f"{aid}_lod{lod}.glb"
                if not lod_path.is_file():
                    errors.append(f"missing {lod_path.name}")
                    continue
                lod_nodes = e_nodes if lod == 0 else glb_nodes_by_name(read_glb(lod_path)[0])
                missing_stowed = [n for n in req_stowed if n not in lod_nodes]
                if missing_stowed:
                    errors.append(f"{lod_path.name} missing required stowed-bay nodes: {missing_stowed}")

        if aid not in cs["gear_kinematics"]:
            errors.append(f"FleetExteriorKinematicsModel.Gear.cs missing ResolveGearKinematics entry for {aid}")
        else:
            main_mode, tail_mode = cs["gear_kinematics"][aid]
            info["gear_modes"] = {"main": main_mode, "tail": tail_mode}
            want_fixed_tail = aid in FIXED_TAILWHEEL_IDS
            if (tail_mode == "Fixed") != want_fixed_tail:
                errors.append(f"TailMode={tail_mode} disagrees with fixed-tailwheel status ({want_fixed_tail})")
            if (aid in cs["fixed_tail_ids"]) != want_fixed_tail:
                errors.append(f"GalleryShowcaseModel.HasFixedTailwheel disagrees for {aid}")

        prof_name = cs["profile_map"].get(aid)
        if not prof_name:
            errors.append(f"FleetExteriorKinematicsModel.cs missing kinematics profile for {aid}")
        else:
            flap_h = cs["profiles_flap"].get(prof_name)
            if flap_h is None:
                errors.append(f"{aid} ({prof_name}) missing calibrated flapLeft hinge in FleetExteriorKinematicsModel.cs")
            if aid == "bf109-g6":
                rud_h = cs["profiles_rudder"].get(prof_name)
                if rud_h is None or abs(rud_h[0]) > 1e-4 or abs(rud_h[1] - 1.0) > 1e-4 or abs(rud_h[2]) > 1e-4:
                    errors.append(f"bf109-g6 rudderLeftOrSingle should be vertical (0, 1, 0), got {rud_h}")

        info["pass"] = not errors
        info["errors"] = errors
        per_aircraft.append(info)

    all_pass = (not global_errors) and all(entry["pass"] for entry in per_aircraft)
    return {
        "pass": all_pass,
        "global_errors": global_errors,
        "aircraft": per_aircraft,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", type=Path, help="optional JSON report output path")
    args = parser.parse_args()
    report = audit_all()
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    for err in report["global_errors"]:
        print(f"GLOBAL FAIL: {err}")
    for entry in report["aircraft"]:
        status = "PASS" if entry["pass"] else "FAIL"
        stowed = ",".join(entry.get("gear_stowed_present", [])) or "n/a"
        modes = entry.get("gear_modes", {})
        print(
            f"[{status}] {entry['aircraft']:10s} needles={entry.get('needle_count', 0):2d} "
            f"rake={entry.get('armour_rake_deg', 0):4.1f}/{entry.get('ref_rake_deg', 0):4.1f} "
            f"gear={modes.get('main','?')}/{modes.get('tail','?')} stowed=[{stowed}]"
        )
        for err in entry["errors"]:
            print(f"       ERROR: {err}")
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
