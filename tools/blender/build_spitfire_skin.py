"""IXc skin: project physical seam paths onto the final packed UV triangles."""

import math
from pathlib import Path

import numpy as np


def sample_layout(objects, wing, fuselage, half_span, output):
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    from mathutils.geometry import barycentric_transform

    vertices, triangles, coords = [], [], []
    for obj in objects:
        mesh = obj.data
        mesh.calc_loop_triangles()
        start = len(vertices)
        vertices.extend(obj.matrix_world @ v.co for v in mesh.vertices)
        for tri in mesh.loop_triangles:
            if mesh.materials[tri.material_index].name != "airframe":
                continue
            triangles.append(tuple(start + i for i in tri.vertices))
            coords.append([mesh.uv_layers.active.data[i].uv.to_3d() for i in tri.loops])
    tree = BVHTree.FromPolygons(vertices, triangles, all_triangles=True)
    samples = []

    def stamp(point, kind):
        p, _, index, distance = tree.find_nearest(Vector(point))
        if distance < .022:
            uv = barycentric_transform(p, *(vertices[v] for v in triangles[index]), *coords[index])
            samples.append((uv.x, uv.y, kind))

    def path(fn, length, kind=0, spacing=.0028):
        n = max(1, math.ceil(length/spacing))
        for i in range(n+1):
            stamp(fn(i/n), kind)

    # Eduard 8281, p.18 (IXc stencil plan); original construction in local
    # metres. Walk boundaries follow the main spar then turn aft at the root.
    for sign in (-1, 1):
        def surface(x, c):
            return wing(sign*x/half_span, c, True)

        for x in (.84, 1.16, 1.78, 2.31, 2.90, 3.64, 4.38, 4.90):
            path(lambda t: surface(x, .24+.49*t), 1.4)
            path(lambda t: surface(x+.019, .255+.46*t), 1.22, 1, .055)
        for c in (.25, .72):
            path(lambda t: surface(.62+4.46*t, c), 4.55)
        for x0,x1,c0,c1 in ((1.79,2.31,.26,.73),(2.32,2.9,.26,.49),
                             (3.01,3.21,.26,.45),(3.72,3.94,.26,.44)):
            for c in (c0,c1):
                path(lambda t: surface(x0+(x1-x0)*t,c), x1-x0)
            for x in (x0,x1):
                path(lambda t: surface(x,c0+(c1-c0)*t), 1.25)
        for x in np.linspace(.59,4.89,1600):
            # Straight black spar boundary, not a strip of exposed metal.
            lead = surface(x,0)[1]
            chord = lead-surface(x,1)[1]
            start = surface(1.16,.25)[1]
            frac = (lead-start)/chord
            if .025 < frac < .7:
                stamp(surface(x,frac),4)
        path(lambda t: surface(1.16,.25+.735*t), 1.92, 4)

    for y in (3.66, 2.40, 1.54, .66, -.36, -1.84, -2.63, -3.48, -4.18):
        path(lambda t: fuselage(y, t*math.tau, 1), 3.7)
        path(lambda t: fuselage(y-.024, t*math.tau, 1), 3.35, 2 if y < -.36 else 1, .07)
    for a in (.55, -.57, math.pi-.55, math.pi+.57):
        path(lambda t: fuselage(3.65-2.10*t,a,1), 2.12)
        path(lambda t: fuselage(3.59-1.98*t,a+.04,1), 2.0, 3, .18)
    for a in (0, math.pi):
        path(lambda t: fuselage(1.53-5.73*t,a,1), 5.80)
    np.save(output, np.asarray(samples))


def finish(directory, samples):
    from PIL import Image, ImageDraw, ImageFilter

    directory = Path(directory)
    normal = directory / "spitfire_camo_normal.png"
    ao = directory / "spitfire_camo_ao.png"
    paint = directory / "spitfire_paint_albedo.png"
    size = Image.open(normal).size
    height = Image.new("L", size, 128)
    cavity = Image.new("L", size, 255)
    h, k = ImageDraw.Draw(height), ImageDraw.Draw(cavity)
    for u,v,kind in np.load(samples):
        x,y = int(u*size[0]), int((1-v)*size[1])
        r = (1,1,1,3,2)[int(kind)]
        box = (x-r,y-r,x+r,y+r)
        h.ellipse(box, fill=(44,70,200,92,128)[int(kind)])
        k.ellipse(box, fill=(159,171,205,107,81)[int(kind)])
        if kind == 3:
            h.line((x-2,y+1,x+2,y-1), fill=25)
            k.line((x-2,y+1,x+2,y-1), fill=63)
    relief = np.asarray(height.filter(ImageFilter.GaussianBlur(.68)), np.float32)/96
    dy, dx = np.gradient(relief)
    rgb = np.asarray(Image.open(normal).convert("RGB"), np.float32)/127.5-1
    rgb[:,:,0] -= dx
    rgb[:,:,1] += dy
    rgb /= np.maximum(.001,np.linalg.norm(rgb, axis=2,keepdims=True))
    Image.fromarray(np.uint8(np.clip((rgb+1)*127.5,0,255))).save(normal)
    cavity = cavity.filter(ImageFilter.GaussianBlur(.55))
    ambient = Image.open(ao).convert("L")
    occ = np.asarray(cavity.resize(ambient.size,Image.Resampling.LANCZOS),np.float32)/255
    Image.fromarray(np.uint8(np.asarray(ambient)*occ)).save(ao)
    colour = np.array(Image.open(paint).convert("RGB"))
    # The upper and side projections feather into each other around the
    # curved shoulders. Compress only the green/grey transition, not codes,
    # roundels or the grey underside.
    green = np.array((74,82,56),np.float32)
    axis = np.array((104,110,116),np.float32)-green
    for y in range(0,size[1],128):
        c = colour[y:y+128].astype(np.float32)
        f = np.sum((c-green)*axis,axis=2)/np.dot(axis,axis)
        residual = c-green-f[:,:,None]*axis
        weight = np.clip(1-np.linalg.norm(residual,axis=2)/14,0,1)
        shift = (np.clip((f-.5)*3.2+.5,0,1)-np.clip(f,0,1))*weight
        c += shift[:,:,None]*axis
        shade = np.asarray(cavity.crop((0,y,size[0],y+c.shape[0])),np.float32)/255
        colour[y:y+128] = np.uint8(np.clip(c*shade[:,:,None],0,255))
    Image.fromarray(colour).save(paint)


if __name__ == "__main__":
    import sys
    finish(*sys.argv[1:])
