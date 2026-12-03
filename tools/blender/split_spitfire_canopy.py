"""Split baked canopy frames out of the legacy LOD0 without rebaking paint."""

import json
import struct
import sys
from pathlib import Path


FRAME_BOUNDS = {
    # glTF coordinates: half width, bottom, top, forward and aft limits.
    "spitfire-mk9_lod0": (.45, .44, .95, -.77, .36),
    "bf109-g6_lod0": (.40, .42, .95, -.67, .62),
    "tempest-v_lod0": (.45, .54, .95, -.80, 1.07),
}


def split(path):
    raw = path.read_bytes()
    size = struct.unpack_from("<I", raw, 12)[0]
    doc = json.loads(raw[20:20+size])
    blob = bytearray(raw[28+size:])
    batch = next(n for n in doc["nodes"] if n["name"] == "ExteriorStatic")
    if any(n["name"] == "CanopyFrameLegacy" for n in doc["nodes"]):
        raise ValueError("canopy already separated")
    surface = next(p for p in doc["meshes"][batch["mesh"]]["primitives"]
                   if doc["materials"][p["material"]]["name"] == "dark")

    def unpack(index, fmt):
        a = doc["accessors"][index]
        v = doc["bufferViews"][a["bufferView"]]
        offset = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        stride = v.get("byteStride", struct.calcsize(fmt))
        return [struct.unpack_from(fmt, blob, offset+i*stride) for i in range(a["count"])]

    points = unpack(surface["attributes"]["POSITION"], "<fff")
    old = doc["accessors"][surface["indices"]]
    fmt = {5123: "<H", 5125: "<I"}[old["componentType"]]
    indices = [i for i, in unpack(surface["indices"], fmt)]
    width, bottom, top, front, rear = FRAME_BOUNDS[path.stem]
    frame, remainder = [], []
    for k in range(0, len(indices), 3):
        tri = indices[k:k+3]
        # The baked frame and rails are the only dark geometry inside this box.
        targets = [abs(x) < width and bottom < y < top and front < z < rear
                   for x,y,z in (points[i] for i in tri)]
        if any(targets) != all(targets):
            raise ValueError("legacy frame selection cuts a triangle")
        (frame if all(targets) else remainder).extend(tri)
    if not frame or not remainder:
        raise ValueError("unexpected legacy mesh")

    def append_index(values):
        blob.extend(bytes(-len(blob) % 4))
        offset = len(blob)
        blob.extend(b"".join(struct.pack(fmt, i) for i in values))
        view = len(doc["bufferViews"])
        doc["bufferViews"].append({"buffer": 0, "byteOffset": offset,
                                   "byteLength": len(blob)-offset, "target": 34963})
        doc["accessors"].append({"bufferView": view, "componentType": old["componentType"],
                                 "count": len(values), "type": "SCALAR"})
        return len(doc["accessors"])-1

    surface["indices"] = append_index(remainder)
    new_surface = {**surface, "indices": append_index(frame)}
    name = "CanopyFrameLegacy"
    doc["nodes"].append({"name": name, "mesh": len(doc["meshes"])})
    doc["meshes"].append({"name": name, "primitives": [new_surface]})
    doc["scenes"][doc.get("scene", 0)]["nodes"].append(len(doc["nodes"])-1)
    doc["buffers"][0]["byteLength"] = len(blob)
    blob.extend(bytes(-len(blob) % 4))
    data = json.dumps(doc, separators=(",", ":")).encode()
    data += b" " * (-len(data) % 4)
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 28+len(data)+len(blob))
                     + struct.pack("<I4s", len(data), b"JSON") + data
                     + struct.pack("<I4s", len(blob), b"BIN\0") + blob)
    print(f"{len(frame)//3} frame triangles; {len(remainder)//3} unrelated dark triangles preserved")


if __name__ == "__main__":
    split(Path(sys.argv[1]))
