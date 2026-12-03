"""Face-local tracery and stonework for the London Gothic Revival landmarks."""

import math

from masonry import section


def face(x, y, z, nx, ny):
    return lambda u, v, p: (x-ny*u+nx*p, y+nx*u+ny*p, z+v)


def lancet(m, f, w, h, glass, stone, lod, *, lights=2):
    r = w/2
    spring = h-min(r*.85, h*.29)
    n = (5, 3, 2)[lod]
    profile = [(-r, 0), (r, 0), (r, spring)]
    profile += [(r*(1-t*t), spring+(h-spring)*t)
                for t in (i/n for i in range(1, n))]
    profile += [(0, h), *((-u, z) for u, z in reversed(profile[2:]))]
    m.add([f(u, z, .045) for u, z in profile],
          [tuple(range(len(profile)))], glass)
    for a, b in zip(profile, profile[1:]+profile[:1]):
        m.beam(f(*a, .12), f(*b, .12), max(.12, w*.065), stone)
    if lod < 2:
        for i in range(1, lights):
            u = w*(i/lights-.5)
            m.beam(f(u, 0, .14), f(u, h-w*.18, .14), .13, stone)
        m.beam(f(-r, h*.56, .14), f(r, h*.56, .14), .13, stone)
    if lod == 0 and lights >= 3:
        rr = w/(2.4*lights)
        for i in range(lights):
            u = w*((i+.5)/lights-.5)
            v = spring-w*.15
            for j in range(6):
                a, b = j*math.tau/6, (j+1)*math.tau/6
                m.beam(f(u+rr*math.cos(a), v+rr*math.sin(a), .15),
                       f(u+rr*math.cos(b), v+rr*math.sin(b), .15), .10, stone)


def pinnacle(m, x, y, z, w, h, stone, lod, *, ornate=True):
    m.block(x, y, z, w, w, h*.44, stone, top=(w*.76, w*.76))
    section(m, x, y, [(z+h*.44, w*.52), (z+h*.57, w*.52),
                      (z+h*.87, w*.16), (z+h*.93, w*.19), (z+h, .045)],
            stone, (8, 6, 4)[lod], math.pi/4)
    if lod == 0 and ornate:
        for k in range(4):
            a = math.tau*k/4
            u, v = math.cos(a), math.sin(a)
            for level in (.58, .69, .79):
                r = w*(1.1-level)
                m.beam((x+u*r, y+v*r, z+h*level),
                       (x+u*(r+.10), y+v*(r+.10), z+h*level+w*.28),
                       w*.16, stone, sides=5, end_width=w*.09)
