#!/usr/bin/env python3
"""Verify the shipped cockpit GLB carries no `_PART_ID` yet keeps byte-identical position/index geometry.

`before` is the reference GLB (the previously shipped cockpit, which still has
the gate-only `_PART_ID` attribute); `after` is the rebuilt player GLB. The two
must hash identically on POSITION+indices, and the player GLB must no longer
export `_PART_ID` (the geometry gate reads it from the gate-only copy under
build/cockpit_parts/ instead).
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct


TYPE_COMPONENTS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
TYPE_WIDTHS = {5121: 1, 5123: 2, 5125: 4, 5126: 4}


def geometry_hash(path: Path) -> tuple[str, set[str]]:
    data = path.read_bytes()
    if data[:4] != b"glTF":
        raise ValueError(f"{path} is not a GLB; if it is a Git LFS pointer, run `git lfs pull` "
                         "or pipe `git show <rev>:<file>` through `git lfs smudge`")
    json_length = struct.unpack_from("<I", data, 12)[0]
    document = json.loads(data[20:20 + json_length])
    binary_offset = 20 + json_length + 8
    names = {
        node["mesh"]: node.get("name", "")
        for node in document["nodes"] if "mesh" in node
    }
    digest = hashlib.sha256()
    attributes = set()
    for mesh_index, mesh in sorted(
        enumerate(document["meshes"]), key=lambda item: names.get(item[0], "")
    ):
        digest.update(names.get(mesh_index, "").encode("utf-8"))
        for primitive in mesh["primitives"]:
            attributes.update(key for key in primitive.get("attributes", {})
                              if key.startswith("_"))
            for accessor_index in (
                primitive["attributes"]["POSITION"],
                primitive["indices"],
            ):
                accessor = document["accessors"][accessor_index]
                view = document["bufferViews"][accessor["bufferView"]]
                components = TYPE_COMPONENTS[accessor["type"]]
                width = TYPE_WIDTHS[accessor["componentType"]]
                start = binary_offset + view.get("byteOffset", 0) \
                    + accessor.get("byteOffset", 0)
                digest.update(data[start:start + accessor["count"] * components * width])
    return digest.hexdigest(), attributes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    options = parser.parse_args()
    before_hash, _ = geometry_hash(options.before)
    after_hash, attributes = geometry_hash(options.after)
    sidecar = options.after.with_name(
        options.after.name.replace(".glb", "_parts.json"))
    if not sidecar.is_file():
        raise SystemExit(f"missing {sidecar}")
    registry = json.loads(sidecar.read_text(encoding="utf-8"))
    unknown = sum(value.startswith("part-")
                  for value in registry.get("parts", {}).values())
    print(f"before geometry sha256 {before_hash}")
    print(f"after  geometry sha256 {after_hash}")
    print(f"_PART_ID {'present' if '_PART_ID' in attributes else 'missing'}")
    print(f"part names {len(registry.get('parts', {}))}, unknown {unknown}")
    if before_hash != after_hash or "_PART_ID" in attributes or unknown:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
