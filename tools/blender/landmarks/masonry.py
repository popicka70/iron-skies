"""Reusable architectural profiles, mouldings and relief for Paris landmarks."""

import math


def section(mesh, x, y, levels, material, sides=32, phase=0):
    rings = [[(x+r*math.cos(phase+i*math.tau/sides),
               y+r*math.sin(phase+i*math.tau/sides), z)
              for i in range(sides)] for z, r in levels]
    top = tuple(range((len(rings)-1)*sides, len(rings)*sides))
    faces = [tuple(reversed(range(sides))), top]
    for k in range(len(rings)-1):
        for i in range(sides):
            j = (i+1) % sides
            faces.append((k*sides+i, k*sides+j, (k+1)*sides+j, (k+1)*sides+i))
    mesh.add([p for ring in rings for p in ring], faces, material)


def silhouette_spire(mesh, x, y, z, apex, base_radius, crown_radius, material):
    """Close the openwork at skyline scale, retaining the taper and apex."""
    h = apex-z
    section(mesh, x, y, ((z, base_radius), (z+.32*h, base_radius*.77),
                        (z+.82*h, crown_radius), (apex, crown_radius*.42)),
            material, 8, math.pi/8)


def roof(mesh, x, y, width, length, z, height, material, *, ridge=.6):
    mesh.block(x, y, z, width, length, height, material,
               top=(width*ridge, max(.08,length*.018)))


def column(mesh, x, y, z, h, r, stone, trim, lod, *, ornate=True):
    n = (16,10,6)[lod]
    mesh.block(x,y,z,2.52*r,2.52*r,.8*r,trim)
    section(mesh,x,y,((z+.8*r,1.14*r),(z+1.25*r,r),
                      (z+h-1.6*r,.79*r),(z+h-1.0*r,1.02*r),
                      (z+h-.42*r,1.22*r)),stone,n)
    mesh.block(x,y,z+h-.42*r,2.56*r,2.56*r,.42*r,trim)
    if lod == 0 and ornate:
        for i in range(12):
            angle = i*math.tau/12
            dx,dy = math.cos(angle),math.sin(angle)
            mesh.beam((x+1.00*r*dx,y+1.00*r*dy,z+1.33*r),
                      (x+.80*r*dx,y+.80*r*dy,z+h-1.59*r),.11*r,trim,sides=5)


def panel(mesh, frame, width, bottom, top, recess, trim, lod, *, arched=True):
    r = width/2
    spring = top-r if arched else top
    n = (12,6,4)[lod]
    outline = [(-r,bottom),(r,bottom),(r,spring)]
    if arched:
        outline.extend((r*math.cos(i*math.pi/n),spring+r*math.sin(i*math.pi/n))
                       for i in range(1,n+1))
    else:
        outline.append((-r,top))
    mesh.add([frame(u,z,0) for u,z in outline], [tuple(range(len(outline)))], recess)
    for a,b in zip(outline,outline[1:]+outline[:1]):
        mesh.beam(frame(*a,.05),frame(*b,.05),.16 if lod == 0 else .22,trim)


def pediment(mesh, frame, half, z, rise, stone, trim, depth=1):
    profile = [(-half,z),(half,z),(0,z+rise)]
    mesh.prism([frame(u,h,0) for u,h in profile],
               [frame(u,h,depth) for u,h in profile], stone)
    for a,b in zip(profile,profile[1:]+profile[:1]):
        mesh.beam(frame(*a,depth),frame(*b,depth),.38,trim)


def dome(mesh, x, y, z, r, height, material, trim, lod, *, ogive=0.9, ribs=12):
    n = (18,11,7)[lod]
    ring = [(z+height*math.sin(t),max(.04,r*math.cos(t)**ogive))
            for t in (math.pi*i/(2*n) for i in range(n))]
    ring += [(z+height,.04)]
    section(mesh,x,y,ring,material,(48,32,16)[lod])
    for j in range(ribs if lod == 0 else ribs//2 if lod == 1 else 0):
        a = j*math.tau/(ribs if lod == 0 else ribs//2)
        path = [(x+rr*math.cos(a),y+rr*math.sin(a),zz) for zz,rr in ring[:-1]]
        for p,q in zip(path,path[1:]):
            mesh.beam(p,q,max(.12,r*.022),trim,depth=max(.11,r*.013))


def figure(mesh, frame, u, z, h, material, lod, pose=0, depth=0):
    # Tapered carved masses, not an image or scan of the original sculpture.
    n = (8,6,4)[lod]
    lean = (.09 if pose % 2 else -.10)*h
    s = (-1 if pose % 2 else 1)

    def at(x,y,p=0):
        return frame(u+x*h,z+y*h,depth+p*h)

    mesh.beam(at(0,.35,.035),at(lean/h,.76,.105),h*.26,material,sides=n,end_width=h*.35)
    mesh.beam(at(lean/h,.76,.10),at(lean/h,.94,.13),h*.182,material,sides=n,end_width=h*.12)
    for sign in (-1,1):
        knee = sign*(.14 if sign == s else .09)
        mesh.beam(at(sign*.06,.48,.06),at(knee,.19,.09),h*.14,material,sides=n)
        mesh.beam(at(knee,.19,.09),at(knee+sign*.055,.045,.02),h*.105,material,sides=n)
        mesh.beam(at(lean/h+sign*.13,.68,.08),
                  at(lean/h+sign*.22,.50+.32*(sign==s),.12),h*.10,material,sides=n)
        if lod < 2:
            mesh.beam(at(lean/h+sign*.22,.50+.32*(sign==s),.12),
                      at(lean/h+sign*.28,.42+.53*(sign==s),.14),h*.08,material,sides=n)
    if lod == 0:
        for fold in (-.12,-.06,.02,.08):
            mesh.beam(at(lean/h+fold,.68,.22),at(fold*1.5,.20,.14),h*.035,material,sides=5)
