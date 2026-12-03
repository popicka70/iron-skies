"""Reusable original geometry helpers for the authored London landmarks."""

import math


def gable_roof(mesh, x1, x2, y, half_width, eave, ridge, material):
    lower = [(x1, y-half_width, eave), (x1, y+half_width, eave),
             (x1, y, ridge)]
    upper = [(x2, y-half_width, eave), (x2, y+half_width, eave),
             (x2, y, ridge)]
    mesh.prism(lower, upper, material)


def hip_roof(mesh, x, y, z, width, length, rise, material, *, inset=.18):
    lower = [(x-width/2, y-length/2, z), (x+width/2, y-length/2, z),
             (x+width/2, y+length/2, z), (x-width/2, y+length/2, z)]
    upper = [(x-width*(.5-inset), y-length*(.5-inset), z+rise),
             (x+width*(.5-inset), y-length*(.5-inset), z+rise),
             (x+width*(.5-inset), y+length*(.5-inset), z+rise),
             (x-width*(.5-inset), y+length*(.5-inset), z+rise)]
    mesh.prism(lower, upper, material)


def dome(mesh, x, y, z0, radius, height, material, lod, *, vertical=.0):
    steps = (32, 20, 12)[lod]
    bands = (10, 6, 4)[lod]
    rings = []
    for i in range(1, bands+1):
        t = i/bands
        angle = math.pi*.5*t
        r = radius*math.cos(angle)
        z = z0 + vertical + height*math.sin(angle)**.82
        rings.append([(x+r*math.cos(math.tau*j/steps),
                       y+r*math.sin(math.tau*j/steps), z)
                      for j in range(steps)])
    base = [(x+radius*math.cos(math.tau*j/steps),
             y+radius*math.sin(math.tau*j/steps), z0+vertical)
            for j in range(steps)]
    faces = []
    verts = list(base)
    previous = 0
    for ring in rings:
        current = len(verts)
        verts.extend(ring)
        faces.extend((previous+j, previous+(j+1)%steps,
                      current+(j+1)%steps, current+j) for j in range(steps))
        previous = current
    faces.append(tuple(previous+j for j in range(steps)))
    mesh.add(verts, faces, material)


def pointed_arch(mesh, frame, width, height, glass, mould, lod):
    """Add a dark pointed opening plus its projecting stone mould."""
    sides = (7, 4, 2)[lod]
    shoulder = height*.66
    right = [(width/2*(1-t*t), shoulder+(height-shoulder)*t)
             for t in (i/sides for i in range(sides))]
    outline = [(-width/2, 0), (width/2, 0), *right, (0, height),
               *((-u, v) for u, v in reversed(right))]
    points = [frame(u, z, .08) for u, z in outline]
    mesh.add(points, [tuple(range(len(points)))], glass)
    if mould is not None:
        thickness = max(.13, width*.055)
        for a, b in zip(outline, outline[1:]+outline[:1]):
            mesh.beam(frame(*a, .17), frame(*b, .17), thickness, mould)


def clock_face(mesh, centre, normal, radius, face, rim, hands, lod):
    """Add a round clock disk facing normal; all coordinates are metres."""
    cx, cy, cz = centre
    nx, ny, nz = normal
    depth = .18
    mesh.beam((cx-nx*depth, cy-ny*depth, cz-nz*depth),
              (cx, cy, cz), radius*2, face, sides=(28, 18, 12)[lod])
    mesh.beam((cx, cy, cz), (cx+nx*.12, cy+ny*.12, cz+nz*.12),
              radius*2.15, rim, sides=(28, 18, 12)[lod])
    u = (ny, -nx, 0)
    length = math.hypot(u[0], u[1]) or 1
    u = (u[0]/length, u[1]/length, u[2])
    v = (nx*u[1]-ny*u[0], 0, 0)
    v = (0, 0, 1)
    for fraction, angle in ((.66, .95), (.48, 3.45)):
        ex = cx+u[0]*math.sin(angle)*radius*.15 + v[0]*math.cos(angle)*radius*fraction
        ey = cy+u[1]*math.sin(angle)*radius*.15 + v[1]*math.cos(angle)*radius*fraction
        ez = cz+u[2]*math.sin(angle)*radius*.15 + v[2]*math.cos(angle)*radius*fraction
        mesh.beam((cx+nx*.18, cy+ny*.18, cz+nz*.18),
                  (ex+nx*.18, ey+ny*.18, ez+nz*.18), .11, hands, sides=4)
