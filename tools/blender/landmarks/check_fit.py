#!/usr/bin/env python3
"""Measure a GLB's fitted LOD0 plan (union of projected triangles) vs its OSM ring."""

import argparse
import json
import math
import struct
from pathlib import Path

import numpy as np
from shapely import affinity
from shapely.geometry import Polygon
from shapely.ops import unary_union


def measure(glb, entry):
    data = glb.read_bytes()
    magic, version, _, size, kind = struct.unpack_from("<4sIIII", data)
    if (magic, version, kind) != (b"glTF", 2, 0x4E4F534A):
        raise ValueError(f"{glb}: expected glTF 2.0 binary")
    doc = json.loads(data[20:20+size])
    binary = memoryview(data)[28+size:]

    def array(index):
        acc = doc["accessors"][index]
        view = doc["bufferViews"][acc["bufferView"]]
        dtype = np.dtype({5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
                         [acc["componentType"]])
        cols = {"VEC3": 3, "SCALAR": 1}[acc["type"]]
        return np.ndarray((acc["count"], cols), dtype, binary,
                          view.get("byteOffset", 0)+acc.get("byteOffset", 0),
                          (view.get("byteStride", cols*dtype.itemsize), dtype.itemsize))

    def mesh(lod):
        node = next(node for node in doc["nodes"] if node["name"] == f"LOD{lod}")
        return doc["meshes"][node["mesh"]]["primitives"]

    tris = [sum(array(p["indices"]).size//3 for p in mesh(lod)) for lod in range(3)]
    plan = []
    low, high = math.inf, -math.inf
    for primitive in mesh(0):
        xyz = array(primitive["attributes"]["POSITION"])
        low, high = min(low, xyz[:, 1].min()), max(high, xyz[:, 1].max())
        xy = xyz[:, (0, 2)] * (1, -1)  # glTF +Y up, -Z is Blender +Y.
        for vertices in xy[array(primitive["indices"]).reshape(-1, 3)]:
            face = Polygon(vertices)
            if face.area > 1e-10:
                plan.append(face)

    placement = entry["model"]
    plan = affinity.scale(unary_union(plan), *placement["size_m"], origin=(0, 0))
    plan = affinity.rotate(plan, 90-placement["heading_deg"], origin=(0, 0))
    plan = affinity.translate(plan, *[x+y for x, y in zip(entry["centre"],
                                                         placement["offset_m"])])
    osm = Polygon(entry["ring"])
    return {
        "triangles": tris,
        "size_bytes": len(data),
        "textures": len(doc.get("textures", [])),
        "base_to_apex_m": [float(low), float(high)],
        "placement": placement,
        "plan_iou": round(plan.intersection(osm).area / plan.union(osm).area, 4),
        "centroid_delta_m": [round(plan.centroid.x-osm.centroid.x, 3),
                             round(plan.centroid.y-osm.centroid.y, 3)],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("landmarks_json", type=Path)
    parser.add_argument("assets", type=Path)
    args = parser.parse_args()
    entries = json.loads(args.landmarks_json.read_text())["landmarks"]
    results = {a["id"]: measure(args.assets / f"{a['model']['id']}.glb", a)
               for a in entries if "model" in a}
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
