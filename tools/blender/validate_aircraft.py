"""Validate an exported aircraft GLB against the project contract.

Usage:

    blender --background --python tools/blender/validate_aircraft.py -- \
        --glb game/assets/aircraft/spitfire-mk9/model/spitfire-mk9_lod0.glb \
        --id spitfire-mk9 --span 11.23 --length 9.47

Writes <glb>.gltf_meta.json next to the asset and exits non-zero on a hard failure.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys

import bpy
from mathutils import Vector

REQUIRED_NODES = {
    "yak1": [
        "Propeller",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "a6m2": [
        "Propeller",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "a6m5": [
        "Propeller",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "d3a1": [
        "Propeller",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "g4m1": [
        "PropellerL", "PropellerR",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "mc202": [
        "Propeller",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "ki43": [
        "Propeller",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "sm79": [
        "Propeller", "PropellerL", "PropellerR",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "cr42": [
        "Propeller",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "he177": [
        "PropellerL", "PropellerR",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "yak9": [
        "Propeller",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "la5fn": [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "il2m3": [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "me163-b1a": [
        "Propeller",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "ho229-v3": [
        "PropellerL", "PropellerR",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "wellington-bx": [
        "PropellerL", "PropellerR",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "pe2": [
        "PropellerL", "PropellerR",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder", "RudderL", "RudderR",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "il4": [
        "PropellerL", "PropellerR",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "tu2": [
        "PropellerL", "PropellerR",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder", "RudderL", "RudderR",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "hurricane-mk2b": [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "spitfire-mk2a": [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "spitfire-mk9": [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "spitfire-mk14": [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "bf109-f2": [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "bf109-g6": [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "bf109-k4": [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "ju87d": [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "hs129": [
        "PropellerL", "PropellerR",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "ju88-a4": [
        "PropellerL", "PropellerR",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "DamageSmokeAnchor",
    ],
    "fw190-a8": [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "fw190-d9": [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "p47b": [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "p47d-25": [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "p51d-25": [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "typhoon-1b": [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "tempest-v": [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "b26b": [
        "PropellerL", "PropellerR",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "DamageSmokeAnchor", "FuselageCenter",
    ],
    "b17g": [
        "PropellerL1", "PropellerL2", "PropellerR1", "PropellerR2",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "DamageSmokeAnchor", "FuselageCenter",
    ],
    "b24j": [
        "PropellerL1", "PropellerL2", "PropellerR1", "PropellerR2",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder", "RudderL", "RudderR",
        "GearMainL", "GearMainR", "GearTail", "BallTurretLift",
        "DamageSmokeAnchor", "FuselageCenter",
    ],
    "b25j": [
        "PropellerL", "PropellerR",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder", "RudderL", "RudderR",
        "GearMainL", "GearMainR", "GearTail",
        "DamageSmokeAnchor", "FuselageCenter",
    ],
    "lancaster-b1": [
        "PropellerL1", "PropellerL2", "PropellerR1", "PropellerR2",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder", "RudderL", "RudderR",
        "GearMainL", "GearMainR", "GearTail",
        "DamageSmokeAnchor", "FuselageCenter",
    ],
    "halifax-b3": [
        "PropellerL1", "PropellerL2", "PropellerR1", "PropellerR2",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder", "RudderL", "RudderR",
        "GearMainL", "GearMainR", "GearTail",
        "DamageSmokeAnchor", "FuselageCenter",
    ],
    "bf110-g4": [
        "PropellerL", "PropellerR",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder", "RudderL", "RudderR",
        "GearMainL", "GearMainR", "GearTail",
        "Radar", "DamageSmokeAnchor",
    ],
    "he111-h16": [
        "PropellerL", "PropellerR",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "DamageSmokeAnchor", "FuselageCenter",
    ],
    "ju52-3m": [
        "Propeller", "PropellerL", "PropellerR",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "DamageSmokeAnchor", "FuselageCenter",
    ],
    "a20g": [
        "PropellerL", "PropellerR",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "DamageSmokeAnchor", "FuselageCenter",
    ],
    "c47": [
        "PropellerL", "PropellerR",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "DamageSmokeAnchor", "FuselageCenter",
    ],
    "mosquito-fb6": [
        "PropellerL", "PropellerR",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "ar234-b2": [
        # Jet bomber, tier B: PropellerL/R are the compressor faces (no
        # propeller), and the glazed nose carries a simple CockpitInterior.
        "PropellerL", "PropellerR",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "me262-a1a": [
        # Jet fighter, tier A with column 7 deferred: PropellerL/R are the
        # compressor faces, the canopy/fixed glazing is exterior geometry and
        # the fallback CockpitInterior is the open hero-cockpit hook.
        "PropellerL", "PropellerR",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "p38j": [
        # Twin-boom fighter, tier A with column 7 deferred: two propellers,
        # one Rudder empty for the two fin/rudder meshes (lesson 36), fallback
        # cockpit and the exterior canopy hook.
        "PropellerL", "PropellerR",
        "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder", "RudderL", "RudderR",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "p39q": [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "yak3": [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "la7": [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "i16": [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "po2": [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "fokker-dr1": [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "albatros-dva": [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "nieuport-17": [
        "Propeller", "AileronL", "AileronR", "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "sopwith-triplane": [
        "Propeller", "AileronL", "AileronR",
        "AileronMidL", "AileronMidR", "AileronLowerL", "AileronLowerR",
        "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
    "sopwith-camel": [
        "Propeller", "AileronL", "AileronR",
        "AileronLowerL", "AileronLowerR",
        "FlapL", "FlapR",
        "ElevatorL", "ElevatorR", "Rudder",
        "GearMainL", "GearMainR", "GearTail",
        "Canopy", "CockpitInterior", "DamageSmokeAnchor", "FuselageCenter",
    ],
}


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--glb", required=True)
    parser.add_argument("--id", required=True)
    parser.add_argument("--span", type=float, required=True)
    parser.add_argument("--length", type=float, required=True)
    parser.add_argument("--max-tris", type=int, default=66000)
    parser.add_argument("--tolerance", type=float, default=0.03)
    parser.add_argument("--out")
    return parser.parse_args(argv)


def main(args: argparse.Namespace) -> int:
    glb = os.path.abspath(args.glb)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=glb)

    meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    if not meshes:
        print("FAIL: no meshes imported")
        return 1

    points = []
    for obj in meshes:
        points.extend(obj.matrix_world @ vertex.co for vertex in obj.data.vertices)
    low = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    high = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    size = high - low

    triangles = 0
    uv_missing = []
    for obj in meshes:
        obj.data.calc_loop_triangles()
        triangles += len(obj.data.loop_triangles)
        if not obj.data.uv_layers:
            uv_missing.append(obj.name)

    materials = sorted({slot.material.name for obj in meshes for slot in obj.material_slots if slot.material})
    images = sorted({node.image.name for mat in bpy.data.materials if mat.use_nodes
                     for node in mat.node_tree.nodes if node.type == "TEX_IMAGE" and node.image})

    node_names = sorted(obj.name for obj in bpy.context.scene.objects)
    required = REQUIRED_NODES.get(args.id, [])
    missing_nodes = [name for name in required if name not in node_names]

    failures = []
    warnings = []

    if triangles > args.max_tris:
        failures.append(f"triangles {triangles} > budget {args.max_tris}")
    if missing_nodes:
        failures.append(f"missing contract nodes: {', '.join(missing_nodes)}")
    if uv_missing:
        failures.append(f"meshes without UVs: {', '.join(uv_missing[:8])}")

    span_error = abs(size.x - args.span) / args.span
    length_error = abs(size.y - args.length) / args.length
    if span_error > args.tolerance:
        warnings.append(f"span {size.x:.2f} m differs from {args.span:.2f} m by {span_error * 100:.1f}%")
    if length_error > args.tolerance:
        warnings.append(f"length {size.y:.2f} m differs from {args.length:.2f} m by {length_error * 100:.1f}%")

    # Origin sanity: the CoG must lie inside the bounding box.
    if not (low.x <= 0.0 <= high.x and low.y <= 0.0 <= high.y and low.z <= 0.0 <= high.z):
        failures.append("origin (CoG) is outside the model bounds")

    meta = {
        "id": args.id,
        "source": os.path.basename(glb),
        "bounds": {
            "min": [round(v, 4) for v in low],
            "max": [round(v, 4) for v in high],
            "size": [round(v, 4) for v in size],
        },
        "expected_span_m": args.span,
        "expected_length_m": args.length,
        "triangles": triangles,
        "objects": len(bpy.context.scene.objects),
        "meshes": len(meshes),
        "materials": materials,
        "images": images,
        "nodes": node_names,
        "missing_contract_nodes": missing_nodes,
        "warnings": warnings,
        "failures": failures,
    }

    out = args.out or (os.path.splitext(glb)[0] + ".gltf_meta.json")
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(meta, handle, indent=2)
        handle.write("\n")

    print(json.dumps(meta, indent=2))
    print(f"Wrote {out}")
    if failures:
        print("FAIL: " + "; ".join(failures))
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(parse_args()))
