"""Shared UV atlas, detail bakes and projected paint for the aircraft builders.

Before this module every exterior object was smart-projected on its own into the
full 0..1 UV square while sharing one albedo/normal/AO image, so the fuselage
and control surfaces showed random pieces of the wing's panel lines and AO, and
the camouflage was a tileable noise unrelated to the airframe.

Now all textured airframe meshes are unwrapped into **one** packed atlas, the
bakes run on a joined proxy of all of them, and the albedo is baked from the
vector paint scheme (`tools/textures/gen_paint_scheme.py`) projected from world
position and normal: plan views for upper/lower surfaces, side views for the
fuselage sides and fin.
"""

from __future__ import annotations

import json
import math
import os
import subprocess
from typing import Sequence

import bmesh
import bpy

try:
    from aircraft_common import bake_ao, bake_detail_normal, configure_cycles_device
except ImportError:
    from aircraft_common import bake_ao, bake_detail_normal  # type: ignore

    def configure_cycles_device(scene, device_override: str | None = None) -> str:  # type: ignore
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        return "CPU"

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def textured_objects(objects: Sequence[bpy.types.Object],
                     material_name: str = "airframe") -> list[bpy.types.Object]:
    out = []
    for obj in objects:
        if obj.type != "MESH":
            continue
        if any(slot.material and slot.material.name == material_name
               for slot in obj.material_slots):
            out.append(obj)
    return out


def split_detail(obj: bpy.types.Object, material_name: str = "panel_line") -> bpy.types.Object | None:
    """Move the faces using `material_name` into their own object (bake source only)."""
    if obj is None or not any(m and m.name == material_name for m in obj.data.materials):
        return None
    detail = obj.copy()
    detail.data = obj.data.copy()
    detail.name = f"{obj.name}Detail"
    obj.users_collection[0].objects.link(detail)
    keep = {i for i, m in enumerate(obj.data.materials) if m and m.name == material_name}
    for target, drop_detail in ((obj, True), (detail, False)):
        bm = bmesh.new()
        bm.from_mesh(target.data)
        faces = [f for f in bm.faces if (f.material_index in keep) == drop_detail]
        bmesh.ops.delete(bm, geom=faces, context="FACES")
        bm.to_mesh(target.data)
        bm.free()
    return detail


def atlas_unwrap(objects: Sequence[bpy.types.Object], margin: float = 0.003) -> None:
    """Smart-project every object, then pack all islands into one shared atlas."""
    meshes = [obj for obj in objects if obj.type == "MESH"]
    if not meshes:
        return
    if bpy.context.object is not None and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.select_all(action="DESELECT")
    for obj in meshes:
        obj.hide_set(False)
        obj.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.0,
                             area_weight=0.0, correct_aspect=True, scale_to_bounds=False)
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(rotate=True, scale=True, margin=margin,
                            margin_method="SCALED", shape_method="CONCAVE")
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.select_all(action="DESELECT")


def _proxy(objects: Sequence[bpy.types.Object], name: str) -> bpy.types.Object:
    """Join world-space copies of the objects (UVs preserved) into one mesh."""
    collection = objects[0].users_collection[0]
    copies = []
    for obj in objects:
        copy = obj.copy()
        copy.data = obj.data.copy()
        copy.parent = None
        copy.matrix_world = obj.matrix_world.copy()
        copy.hide_render = False
        collection.objects.link(copy)
        copies.append(copy)
    bpy.ops.object.select_all(action="DESELECT")
    for copy in copies:
        copy.select_set(True)
    bpy.context.view_layer.objects.active = copies[0]
    bpy.ops.object.join()
    proxy = bpy.context.view_layer.objects.active
    proxy.name = name
    proxy.hide_render = False
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return proxy


def _hidden(objects: Sequence[bpy.types.Object]):
    class _Hide:
        def __enter__(self):
            self.state = [(obj, obj.hide_render) for obj in objects]
            for obj in objects:
                obj.hide_render = True

        def __exit__(self, *exc):
            for obj, state in self.state:
                obj.hide_render = state
    return _Hide()


def bake_atlas_normal(targets: Sequence[bpy.types.Object], detail: bpy.types.Object | None,
                      output_path: str, size: int = 4096,
                      cage_extrusion: float = 0.03,
                      max_ray_distance: float = 0.05,
                      blur_px: float = 0.0,
                      downscale_to: int = 0) -> None:
    """Bake the panel-line tubes (`split_detail` output) onto the targets' atlas.

    The detail object is removed afterwards; the runtime carries the texture,
    not the tube geometry. A short cage keeps flaps, ailerons and fairings a few
    cm from the skin out of the ray (8 cm baked them in). The P-51D's control
    surfaces sit ~7 mm off the wing, so its builder tightens the cage further
    (4 mm / 12 mm) and lets the 5-6 mm panel tubes bake without catching the
    neighbouring surfaces.
    """
    if detail is None:
        return
    with _hidden(list(targets) + [detail]):
        proxy = _proxy(list(targets) + [detail], "AtlasNormalProxy")
        # Panel tubes stand ~1-2 cm proud; a short cage keeps flaps, ailerons and
        # fairings a few cm from the skin out of the ray (8 cm baked them in).
        bake_detail_normal(proxy, output_path, size=size,
                           cage_extrusion=cage_extrusion,
                           max_ray_distance=max_ray_distance,
                           blur_px=blur_px,
                           downscale_to=downscale_to)
    bpy.data.objects.remove(proxy, do_unlink=True)
    bpy.data.objects.remove(detail, do_unlink=True)


def bake_atlas_ao(targets: Sequence[bpy.types.Object], output_path: str,
                  size: int = 2048) -> None:
    """AO is low-frequency: 2K plus a light blur keeps it small in the GLB.

    At 4K with 64 samples the noise filled a 12 MB PNG once the atlas was
    actually used; 2K/128 samples blurred by ~1 px compresses to a fraction.
    """
    with _hidden(targets):
        proxy = _proxy(targets, "AtlasAOProxy")
        bake_ao(proxy, output_path, size=size, samples=128)
    bpy.data.objects.remove(proxy, do_unlink=True)
    subprocess.run(["python3", "-c",
                    "import sys; from PIL import Image, ImageFilter; p=sys.argv[1]; "
                    "Image.open(p).convert('L').filter(ImageFilter.GaussianBlur(1.0)).save(p, optimize=True)",
                    output_path], check=True)


def generate_scheme(aircraft: str) -> dict:
    out = os.path.join(ROOT, "build", "paint", aircraft)
    # System python (Pillow), not Blender's bundled interpreter.
    subprocess.run(["python3",
                    os.path.join(ROOT, "tools", "textures", "gen_paint_scheme.py"),
                    "--aircraft", aircraft, "--out", out], check=True)
    with open(os.path.join(out, "scheme.json"), encoding="utf-8") as handle:
        return json.load(handle)


def _projection(nodes, links, position, view: dict, axes: tuple[str, str]):
    """Image lookup of a scheme view at world position (u, v) = given axes."""
    sep = nodes.new("ShaderNodeSeparateXYZ")
    links.new(position, sep.inputs["Vector"])
    (u0, u1), (v0, v1) = view["u_range"], view["v_range"]
    combine = nodes.new("ShaderNodeCombineXYZ")
    for axis, (lo, hi), socket in ((axes[0], (u0, u1), "X"), (axes[1], (v0, v1), "Y")):
        sub = nodes.new("ShaderNodeMath")
        sub.operation = "SUBTRACT"
        links.new(sep.outputs[axis], sub.inputs[0])
        sub.inputs[1].default_value = lo
        div = nodes.new("ShaderNodeMath")
        div.operation = "DIVIDE"
        links.new(sub.outputs[0], div.inputs[0])
        div.inputs[1].default_value = hi - lo
        links.new(div.outputs[0], combine.inputs[socket])
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(view["file"], check_existing=False)
    tex.image.colorspace_settings.name = "sRGB"
    tex.extension = "EXTEND"
    tex.interpolation = "Linear"
    links.new(combine.outputs["Vector"], tex.inputs["Vector"])
    return tex.outputs["Color"]


def _weight(nodes, links, normal, axis: str, sign: float, lo: float, hi: float):
    sep = nodes.new("ShaderNodeSeparateXYZ")
    links.new(normal, sep.inputs["Vector"])
    scaled = nodes.new("ShaderNodeMath")
    scaled.operation = "MULTIPLY"
    links.new(sep.outputs[axis], scaled.inputs[0])
    scaled.inputs[1].default_value = sign
    ramp = nodes.new("ShaderNodeMapRange")
    ramp.interpolation_type = "SMOOTHSTEP"
    ramp.inputs["From Min"].default_value = lo
    ramp.inputs["From Max"].default_value = hi
    links.new(scaled.outputs[0], ramp.inputs["Value"])
    return ramp.outputs["Result"]


def _math(nodes, links, operation: str, a, b):
    node = nodes.new("ShaderNodeMath")
    node.operation = operation
    if hasattr(a, "links"):
        links.new(a, node.inputs[0])
    else:
        node.inputs[0].default_value = a
    if hasattr(b, "links"):
        links.new(b, node.inputs[1])
    else:
        node.inputs[1].default_value = b
    return node.outputs[0]


def _flute_sides(nodes, links, colour, position, normal, pitch_m: float, contrast: float):
    """Keep the side-skin flutes visible when the baked normal mips away."""
    coordinates = nodes.new("ShaderNodeSeparateXYZ")
    links.new(position, coordinates.inputs["Vector"])
    phase = _math(nodes, links, "MULTIPLY", coordinates.outputs["Z"], math.tau / pitch_m)
    sine = _math(nodes, links, "SINE", phase, 0.0)
    side = _math(nodes, links, "ADD",
                 _weight(nodes, links, normal, "X", 1.0, 0.55, 0.75),
                 _weight(nodes, links, normal, "X", -1.0, 0.55, 0.75))
    tagged = nodes.new("ShaderNodeAttribute")
    tagged.attribute_name = "paint_side"
    weight = _math(nodes, links, "MULTIPLY", tagged.outputs["Fac"], side)
    amplitude = _math(nodes, links, "MULTIPLY", weight, contrast)
    factor = _math(nodes, links, "ADD", 1.0, _math(nodes, links, "MULTIPLY", sine, amplitude))
    grey = nodes.new("ShaderNodeCombineColor")
    for channel in ("Red", "Green", "Blue"):
        links.new(factor, grey.inputs[channel])
    mix = nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    links.new(colour, mix.inputs["A"])
    links.new(grey.outputs["Color"], mix.inputs["B"])
    return mix.outputs["Result"]


def _mix(nodes, links, a, b, factor):
    mix = nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    links.new(factor, mix.inputs["Factor"])
    links.new(a, mix.inputs["A"])
    links.new(b, mix.inputs["B"])
    return mix.outputs["Result"]


def bake_paint(targets: Sequence[bpy.types.Object], aircraft: str, output_path: str,
               size: int = 4096, side_fluting: tuple[float, float] | None = None) -> str:
    """Bake the projected paint scheme into the shared atlas as the albedo."""
    scheme = generate_scheme(aircraft)
    views = scheme["views"]
    with _hidden(targets):
        proxy = _proxy(targets, "AtlasPaintProxy")
    mat = bpy.data.materials.new("PaintBake")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    geometry = nodes.new("ShaderNodeNewGeometry")
    position, normal = geometry.outputs["Position"], geometry.outputs["Normal"]

    side_s = _projection(nodes, links, position, views["side_starboard"], ("Y", "Z"))
    side_p = _projection(nodes, links, position, views["side_port"], ("Y", "Z"))
    upper = _projection(nodes, links, position, views["plan_upper"], ("X", "Y"))
    lower = _projection(nodes, links, position, views["plan_lower"], ("X", "Y"))

    port = _weight(nodes, links, normal, "X", -1.0, -0.05, 0.05)
    side = _mix(nodes, links, side_s, side_p, port)
    top = _weight(nodes, links, normal, "Z", 1.0, 0.30, 0.62)
    bottom = _weight(nodes, links, normal, "Z", -1.0, 0.30, 0.62)

    # A side projection is two-dimensional in (y, z): a fuselage star, code or
    # stripe also lands on every outboard surface at the same (y, z), which is
    # how the B-26's star-and-bar bled onto the nacelle shoulders. A scheme can
    # opt in to keeping side markings on the fuselage/fin only; outboard
    # side-facing faces then take the plan-view base colour split at the NG
    # demarcation line (the plan views still carry their own stripes/insignia).
    rule = scheme.get("side_outboard")
    if rule:
        sep = nodes.new("ShaderNodeSeparateXYZ")
        links.new(position, sep.inputs["Vector"])
        feather = float(rule.get("feather_m", 0.06))
        attribute = rule.get("attribute")
        if attribute:
            # Per-mesh tag: 1 on the fuselage and fin, 0 on wings, nacelles and
            # tail surfaces. This is the only reliable separator where the wing
            # root overlaps the fuselage in |x|.
            attr = nodes.new("ShaderNodeAttribute")
            attr.attribute_name = attribute
            outboard = nodes.new("ShaderNodeMath")
            outboard.operation = "SUBTRACT"
            outboard.inputs[0].default_value = 1.0
            links.new(attr.outputs["Fac"], outboard.inputs[1])
            outboard_socket = outboard.outputs[0]
        else:
            abs_x = nodes.new("ShaderNodeMath")
            abs_x.operation = "ABSOLUTE"
            links.new(sep.outputs["X"], abs_x.inputs[0])
            outboard = nodes.new("ShaderNodeMapRange")
            outboard.interpolation_type = "SMOOTHSTEP"
            outboard.inputs["From Min"].default_value = float(rule["max_abs_x_m"]) - 0.5 * feather
            outboard.inputs["From Max"].default_value = float(rule["max_abs_x_m"]) + 0.5 * feather
            links.new(abs_x.outputs[0], outboard.inputs["Value"])
            outboard_socket = outboard.outputs["Result"]
        demarc = float(rule["demarc_z_m"])
        above = nodes.new("ShaderNodeMapRange")
        above.interpolation_type = "SMOOTHSTEP"
        above.inputs["From Min"].default_value = demarc - 0.5 * feather
        above.inputs["From Max"].default_value = demarc + 0.5 * feather
        links.new(sep.outputs["Z"], above.inputs["Value"])
        below = nodes.new("ShaderNodeMath")
        below.operation = "SUBTRACT"
        below.inputs[0].default_value = 1.0
        links.new(above.outputs["Result"], below.inputs[1])
        plain = _mix(nodes, links, upper, lower, below.outputs[0])
        side = _mix(nodes, links, side, plain, outboard_socket)
    colour = _mix(nodes, links, side, upper, top)
    colour = _mix(nodes, links, colour, lower, bottom)
    if "fin_outer" in views:
        # A twin fin's inboard and outboard faces can carry different markings.
        fin_outer = _projection(nodes, links, position, views["fin_outer"], ("Y", "Z"))
        fin_starboard = _projection(nodes, links, position, views["fin_inner_starboard"], ("Y", "Z"))
        fin_port = _projection(nodes, links, position, views["fin_inner_port"], ("Y", "Z"))
        inner = _mix(nodes, links, fin_starboard, fin_port, port)
        coordinates = nodes.new("ShaderNodeSeparateXYZ")
        links.new(position, coordinates.inputs["Vector"])
        positive_x = _math(nodes, links, "GREATER_THAN", coordinates.outputs["X"], 0.0)
        facing_out = _mix(nodes, links, port,
                          _math(nodes, links, "SUBTRACT", 1.0, port), positive_x)
        fin = nodes.new("ShaderNodeAttribute")
        fin.attribute_name = "paint_fin"
        colour = _mix(nodes, links, colour, _mix(nodes, links, inner, fin_outer, facing_out),
                      fin.outputs["Fac"])
    if side_fluting is not None:
        colour = _flute_sides(nodes, links, colour, position, normal, *side_fluting)

    emission = nodes.new("ShaderNodeEmission")
    links.new(colour, emission.inputs["Color"])
    output = nodes.new("ShaderNodeOutputMaterial")
    links.new(emission.outputs["Emission"], output.inputs["Surface"])

    image = bpy.data.images.new(f"{aircraft}_paint", size, size, alpha=False)
    image.colorspace_settings.name = "sRGB"
    bake_node = nodes.new("ShaderNodeTexImage")
    bake_node.image = image
    nodes.active = bake_node

    proxy.data.materials.clear()
    proxy.data.materials.append(mat)
    for polygon in proxy.data.polygons:
        polygon.material_index = 0
    bpy.ops.object.select_all(action="DESELECT")
    proxy.select_set(True)
    bpy.context.view_layer.objects.active = proxy
    scene = bpy.context.scene
    configure_cycles_device(scene)
    scene.cycles.samples = 1
    scene.render.bake.margin = 8
    with _hidden([o for o in bpy.context.scene.objects if o is not proxy]):
        bpy.ops.object.bake(type="EMIT", use_clear=True)
    image.filepath_raw = output_path
    image.file_format = "PNG"
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    image.save()
    bpy.data.objects.remove(proxy, do_unlink=True)
    bpy.data.materials.remove(mat)
    bpy.data.images.remove(image)
    print(f"paint: {output_path} {size}² from {len(views)} scheme views")
    return output_path


def weather(albedo_path: str, seed: int = 7) -> None:
    """Restrained, deterministic paint variation on top of the baked scheme."""
    script = os.path.join(ROOT, "tools", "textures", "weather_albedo.py")
    if os.path.exists(script):
        subprocess.run(["python3", script, albedo_path, "--seed", str(seed)], check=True)
