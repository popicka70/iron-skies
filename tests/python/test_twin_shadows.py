"""The baked shadows of the P-51D belong to the outside of the skin.

``skin_closure.py`` backs open skin with reversed twins, which use the paint of the face they lie on. A build step that changes
the order of the faces once made the shadow bake keep the twin: dark patches on the fuselage that no geometry check sees (spec 0141).
"""
import json
import struct
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

MODEL = Path(__file__).resolve().parents[2] / "game/assets/aircraft/p51d-25/model"
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}
DTYPE = {5123: np.uint16, 5125: np.uint32, 5126: np.float32}


def painted_triangles(glb: Path, nodes: tuple[str, ...]) -> tuple[np.ndarray, np.ndarray]:
    """Corners and texture coordinates of the painted triangles of ``nodes``."""
    raw = glb.read_bytes()
    size = struct.unpack_from("<I", raw, 12)[0]
    gltf, blob = json.loads(raw[20:20 + size]), raw[28 + size:]

    def read(i: int) -> np.ndarray:
        a = gltf["accessors"][i]
        v = gltf["bufferViews"][a["bufferView"]]
        n = WIDTH[a["type"]]
        return np.frombuffer(blob, DTYPE[a["componentType"]], a["count"] * n, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, n)

    corners, uvs = [], []
    for node in gltf["nodes"]:
        if "mesh" not in node or not node["name"].startswith(nodes):
            continue
        for prim in gltf["meshes"][node["mesh"]]["primitives"]:
            if gltf["materials"][prim["material"]]["name"].startswith("airframe"):
                index = read(prim["indices"]).reshape(-1, 3)
                corners.append(read(prim["attributes"]["POSITION"])[index] + node.get("translation", (0, 0, 0)))
                uvs.append(read(prim["attributes"]["TEXCOORD_0"])[index])
    return np.concatenate(corners), np.concatenate(uvs)


class TwinShadowTests(unittest.TestCase):
    def test_skin_with_a_reversed_twin_is_as_light_as_the_skin_round_it(self) -> None:
        p, uv = painted_triangles(MODEL / "p51d-25_lod0.glb", ("FuselageCenter", "FuselageRear"))
        shadow = np.asarray(Image.open(MODEL / "textures/p51d_camo_ao.png").convert("L")).astype(float)
        places: dict[tuple, list[int]] = {}
        for k, corners in enumerate(np.round(p, 4).tolist()):
            places.setdefault(tuple(sorted(map(tuple, corners))), []).append(k)
        large = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1) > 4e-4  # 2 cm2: smaller ones are a few texels
        twins = np.array([v[0] for v in places.values() if len(v) > 1 and large[v[0]]])
        single = np.array([v[0] for v in places.values() if len(v) == 1 and large[v[0]]])
        self.assertGreater(len(twins), 100, "the skin has twins to look at")
        x, y = np.clip((uv.mean(1) * len(shadow)).astype(int), 0, len(shadow) - 1).T
        light, middle = shadow[y, x], p.mean(1)
        apart = np.linalg.norm(middle[twins][:, None] - middle[single][None], axis=2)
        around = np.median(light[single][np.argsort(apart, axis=1)[:, :4]], axis=1)
        dark = twins[around - light[twins] > 60]
        self.assertEqual(0, len(dark), f"dark patches at {middle[dark][:5].round(2).tolist()} (x, up, back)")


if __name__ == "__main__":
    unittest.main()
