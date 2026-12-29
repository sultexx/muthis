# a pair of involute gears on a plate, sizes computed from teeth and module, written as one GLB with named parts
import time, math, sys
t0 = time.perf_counter()
from build123d import *
t1 = time.perf_counter()
def gear(z, m, width, bore, name, colour, pa=20):
    rp, a = m * z / 2, math.radians(pa); rb, ro, rr = rp * math.cos(a), rp + m, rp - 1.25 * m
    inv = lambda x: math.tan(x) - x
    half = math.pi / (2 * z) + inv(a)
    def flank(sign):
        pts = []
        for i in range(9):
            r = max(rb, rr) + (ro - max(rb, rr)) * i / 8; al = math.acos(min(1, rb / r)); t = sign * (half - inv(al)); pts.append((r * math.sin(t), r * math.cos(t)))
        return pts
    out = []
    for k in range(z):
        q = -2 * math.pi * k / z; rot = lambda p: (p[0] * math.cos(q) - p[1] * math.sin(q), p[0] * math.sin(q) + p[1] * math.cos(q))
        l, r = flank(-1), flank(1); th = math.atan2(*l[0]); th2 = math.atan2(*r[0])
        out += [rot((rr * math.sin(th), rr * math.cos(th)))] + [rot(p) for p in l] + [rot(p) for p in reversed(r)] + [rot((rr * math.sin(th2), rr * math.cos(th2)))]
    with BuildPart() as p:
        with BuildSketch():
            with BuildLine(): Polyline(*out, close=True)
            make_face()
        extrude(amount=width)
        with BuildSketch(p.faces().sort_by(Axis.Z)[-1]): Circle(rr * 0.78); Circle(bore * 1.9, mode=Mode.SUBTRACT)
        extrude(amount=-width * 0.3, mode=Mode.SUBTRACT)
        with Locations((0, 0, width)): Cylinder(bore, width * 3, mode=Mode.SUBTRACT)
        chamfer(p.faces().sort_by(Axis.Z)[-1].edges().filter_by(GeomType.CIRCLE), 0.25)
    s = p.part; s.label = name; s.color = Color(*colour); return s, rp
z1, z2, m = 16, 40, 2
g1, r1 = gear(z1, m, 10, 4, 'pinion', (0.95, 0.28, 0.06)); g2, r2 = gear(z2, m, 10, 6, 'wheel', (0.86, 0.66, 0.27))
d = r1 + r2; g1 = Pos(-d / 2 - (r1 - r2) / 2 * 0, 0, 0) * g1; g2 = Pos(d / 2, 0, 0) * Rot(0, 0, 180 / z2) * g2
g1.label, g2.label = 'pinion', 'wheel'; g1.color, g2.color = Color(0.95, 0.28, 0.06), Color(0.86, 0.66, 0.27)
with BuildPart() as b:
    with BuildSketch(): RectangleRounded(d + 2 * r2 * 0.75, r2 * 1.5, 10)
    extrude(amount=-6)
    fillet(b.edges().group_by(Axis.Z)[-1], 1)
    for x, r in ((-d / 2, 4), (d / 2, 6)):
        with Locations((x, 0, 5)): Cylinder(r - 0.05, 22)
base = b.part; base.label = 'base'; base.color = Color(0.05, 0.45, 0.43)
t2 = time.perf_counter(); asm = Compound(label='gearbox', children=[base, g1, g2]); export_gltf(asm, sys.argv[1], binary=True, linear_deflection=0.05, angular_deflection=0.2); t3 = time.perf_counter()
print(f'import {t1-t0:.1f}s build {t2-t1:.1f}s export {t3-t2:.1f}s ratio {z2/z1} centre distance {d} mm')
