#!/usr/bin/env python3
"""Draws the game's original low-poly 3D logo (src/logo.svg) and the launcher icon.
Everything is built from shaded polygons by a tiny painter's-order renderer, so no image files are needed.
Usage: python3 tools/logo.py [preview.png]"""
import io, math, pathlib, random, sys
from PIL import Image, ImageDraw

ROOT = pathlib.Path(__file__).resolve().parent.parent

def rgb(h): return ((h >> 16) & 255, (h >> 8) & 255, h & 255)
def mix(a, b, t): return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))
def shade(c, k): return tuple(max(0, min(255, v * k)) for v in c)

# ---------- block letters on a 14 unit high grid (y grows downwards): outline plus holes ----------
L = {
 "K": ([(0,0),(3.8,0),(3.8,4.8),(7.2,0),(11.6,0),(6.6,6.8),(11.8,14),(7.2,14),(3.8,9),(3.8,14),(0,14)], []),
 "E": ([(0,0),(9.4,0),(9.4,3.2),(3.8,3.2),(3.8,5.4),(8.4,5.4),(8.4,8.4),(3.8,8.4),(3.8,10.8),(9.4,10.8),(9.4,14),(0,14)], []),
 "R": ([(0,0),(7.2,0),(10.4,2.8),(10.4,6.6),(8.2,8.8),(11.2,14),(6.9,14),(4.5,9.6),(3.8,9.6),(3.8,14),(0,14)], [[(3.8,3.1),(5.9,3.1),(6.6,3.9),(6.6,5.7),(5.9,6.5),(3.8,6.5)]]),
 "A": ([(0,14),(3.9,0),(8.5,0),(12.4,14),(8.5,14),(7.8,11.2),(4.6,11.2),(3.9,14)], [[(5.15,8.4),(6.2,4.2),(7.25,8.4)]]),
 "L": ([(0,0),(3.8,0),(3.8,10.6),(9.2,10.6),(9.2,14),(0,14)], []),
 "B": ([(0,0),(7.2,0),(10,2.5),(10,5.2),(8.7,6.8),(10.6,8.7),(10.6,11.4),(7.7,14),(0,14)], [[(3.8,3),(6.2,3),(6.6,3.5),(6.6,5),(6.2,5.5),(3.8,5.5)],[(3.8,8.3),(6.5,8.3),(7,8.8),(7,10.5),(6.5,11),(3.8,11)]]),
 "U": ([(0,0),(3.8,0),(3.8,9.6),(4.8,10.7),(6.2,10.7),(7.2,9.6),(7.2,0),(11,0),(11,10.6),(7.9,14),(3.1,14),(0,10.6)], []),
 "S": ([(2.8,0),(10,0),(10,3.3),(4.3,3.3),(3.8,4),(4.4,5.3),(7.6,5.3),(10.4,7.9),(10.4,11.4),(7.5,14),(0.2,14),(0.2,10.7),(6.1,10.7),(6.6,10),(6,8.7),(2.8,8.7),(0,6.1),(0,2.7)], []),
 "I": ([(0,0),(4,0),(4,14),(0,14)], []),
 "M": ([(0,0),(4.1,0),(6.6,4.9),(9.1,0),(13.2,0),(13.2,14),(9.7,14),(9.7,6.5),(7.9,10),(5.3,10),(3.5,6.5),(3.5,14),(0,14)], []),
 "O": ([(3,0),(8.4,0),(11.4,3),(11.4,11),(8.4,14),(3,14),(0,11),(0,3)], [[(4.5,3.3),(6.9,3.3),(7.6,4.1),(7.6,9.9),(6.9,10.7),(4.5,10.7),(3.8,9.9),(3.8,4.1)]]),
 "T": ([(0,0),(10.8,0),(10.8,3.4),(7.3,3.4),(7.3,14),(3.5,14),(3.5,3.4),(0,3.4)], []),
}

def area(p): return sum(p[i][0] * p[(i+1) % len(p)][1] - p[(i+1) % len(p)][0] * p[i][1] for i in range(len(p))) / 2
def cross(o, a, b): return (a[0]-o[0])*(b[1]-o[1]) - (a[1]-o[1])*(b[0]-o[0])
def inside(p, a, b, c): return cross(a,b,p) > 1e-9 and cross(b,c,p) > 1e-9 and cross(c,a,p) > 1e-9
def segments_cross(a, b, c, d): return cross(a,b,c) * cross(a,b,d) < -1e-9 and cross(c,d,a) * cross(c,d,b) < -1e-9

def triangulate(outer, holes):
    """ear clipping; every hole is first joined to the outline by a bridge"""
    poly = outer[:] if area(outer) > 0 else outer[::-1]
    edges = lambda q: [(q[i], q[(i+1) % len(q)]) for i in range(len(q))]
    for h in sorted(holes, key=lambda h: -max(p[0] for p in h)):
        h = h[:] if area(h) < 0 else h[::-1]
        best = None
        for j, hp in enumerate(h):
            for i, op in enumerate(poly):
                d = math.dist(hp, op)
                if best and d >= best[0]: continue
                if any(segments_cross(hp, op, a, b) for a, b in edges(poly) + [e for k in holes for e in edges(k)]): continue
                best = (d, i, j)
        _, i, j = best
        poly = poly[:i+1] + h[j:] + h[:j+1] + poly[i:]
    idx, out, guard = list(range(len(poly))), [], 0
    while len(idx) > 3 and guard < 5000:
        guard += 1; n = len(idx); found = None
        for k in range(n):
            a, b, c = poly[idx[k-1]], poly[idx[k]], poly[idx[(k+1) % n]]
            if cross(a, b, c) <= 1e-9: continue
            if any(inside(poly[m], a, b, c) for m in idx if poly[m] not in (a, b, c)): continue
            q = abs(cross(a, b, c)) / (math.dist(a,b)**2 + math.dist(b,c)**2 + math.dist(c,a)**2)
            if not found or q > found[0]: found = (q, k, (a, b, c))
        if not found:  # only slivers left
            for k in range(n):
                a, b, c = poly[idx[k-1]], poly[idx[k]], poly[idx[(k+1) % n]]
                if abs(cross(a, b, c)) <= 1e-9: found = (0, k, None); break
        if not found: raise ValueError("cannot triangulate")
        if found[2]: out.append(found[2])
        del idx[found[1]]
    if len(idx) == 3: out.append(tuple(poly[i] for i in idx))
    return out

class Art:
    """a list of filled polygons in painting order"""
    def __init__(self): self.p = []
    def add(self, pts, col): self.p.append(([(float(x), float(y)) for x, y in pts], tuple(int(round(v)) for v in col)))

    def word(self, text, x, y, k, depth, top, bottom, side, gap=1.3, space=5.5, seed=3, rim=None):
        """extruded block lettering centred on x with its top edge at y"""
        r = random.Random(seed)
        widths = [space if c == " " else max(p[0] for p in L[c][0]) for c in text]
        total = sum(widths) + gap * (len(text) - 1)
        cur, items = x - total * k / 2, []
        for c, w in zip(text, widths):
            if c != " ": items.append((c, cur))
            cur += (w + gap) * k
        # letters far from the middle first, so nearer sides overlap them
        for c, lx in sorted(items, key=lambda it: -abs(it[1] + 5 * k - x)):
            outer, holes = L[c]
            place = lambda p: (lx + p[0] * k, y + p[1] * k)
            mid = lx + max(p[0] for p in outer) * k / 2
            d = (-(mid - x) / (total * k / 2) * depth * .55, depth)
            loops = [outer if area(outer) > 0 else outer[::-1]] + [h if area(h) < 0 else h[::-1] for h in holes]
            if rim:
                for loop in loops[:1]:
                    q = [place(p) for p in loop]
                    for ox, oy in ((-1,-1),(0,-1.2),(1,-1),(-1.2,0),(1.2,0),(-1,1),(0,1.2),(1,1)):
                        self.add([(a + ox * rim[0] + d[0], b + oy * rim[0] + d[1]) for a, b in q], rim[1])
                        self.add([(a + ox * rim[0], b + oy * rim[0]) for a, b in q], rim[1])
            sides = []
            for loop in loops:
                q = [place(p) for p in loop]
                for i in range(len(q)):
                    a, b = q[i], q[(i+1) % len(q)]
                    nx, ny = b[1] - a[1], -(b[0] - a[0]); l = math.hypot(nx, ny) or 1; nx /= l; ny /= l
                    if nx * d[0] + ny * d[1] <= 1e-6: continue
                    key = (a[0] + b[0]) / 2 * d[0] + (a[1] + b[1]) / 2 * d[1]
                    sides.append((key, [a, b, (b[0] + d[0], b[1] + d[1]), (a[0] + d[0], a[1] + d[1])], shade(side, .78 + .34 * abs(nx) + (.08 if nx < 0 else 0))))
            for _, q, col in sorted(sides, key=lambda s: s[0]): self.add(q, col)
            for tri in triangulate(outer, holes):
                cy = sum(p[1] for p in tri) / 3 / 14
                col = shade(mix(top, bottom, min(1, max(0, cy))), 1 + r.uniform(-.075, .075))
                self.add([place(p) for p in tri], col)
            # a bright bevel along the top edges
            for loop in loops:
                q = [place(p) for p in loop]
                for i in range(len(q)):
                    a, b = q[i], q[(i+1) % len(q)]
                    if b[0] - a[0] > .05 and abs(b[1] - a[1]) < (b[0] - a[0]) * .6:
                        self.add([a, b, (b[0] - .35 * k, b[1] + .6 * k), (a[0] + .35 * k, a[1] + .6 * k)], mix(top, (255,255,255), .55))

    # ---------- true 3D boxes for the little bus ----------
    def bus(self, cx, cy, s, yaw=-34, pitch=12, body=0xd23a2a, trim=0xf4e4bd):
        ya, pa = math.radians(yaw), math.radians(pitch)
        def view(p):
            x, y, z = p
            x, z = x * math.cos(ya) + z * math.sin(ya), -x * math.sin(ya) + z * math.cos(ya)
            y, z = y * math.cos(pa) - z * math.sin(pa), y * math.sin(pa) + z * math.cos(pa)
            return x, y, z
        def proj(p):
            x, y, z = view(p); f = 70 / (70 - z)
            return cx + x * f * s, cy - y * f * s
        light = (-.35, .72, .6)
        def lit(n, col):
            v = view(n); d = max(0, sum(v[i] * light[i] for i in range(3)))
            return shade(col, .55 + .62 * d)
        def faces(x0, x1, y0, y1, z0, z1):
            return [((0,0,1), [(x0,y0,z1),(x1,y0,z1),(x1,y1,z1),(x0,y1,z1)]), ((0,0,-1), [(x1,y0,z0),(x0,y0,z0),(x0,y1,z0),(x1,y1,z0)]),
                    ((1,0,0), [(x1,y0,z1),(x1,y0,z0),(x1,y1,z0),(x1,y1,z1)]), ((-1,0,0), [(x0,y0,z0),(x0,y0,z1),(x0,y1,z1),(x0,y1,z0)]),
                    ((0,1,0), [(x0,y1,z1),(x1,y1,z1),(x1,y1,z0),(x0,y1,z0)])]
        seen = lambda n, q: sum(view(n)[i] * (-(view(q[0])[i]) if i < 2 else 70 - view(q[0])[2]) for i in range(3)) > 0
        def box(x0, x1, y0, y1, z0, z1, col):
            for n, q in faces(x0, x1, y0, y1, z0, z1):
                if seen(n, q): self.add([proj(p) for p in q], lit(n, rgb(col)))
        def flat(n, q, col, glow=False):
            if seen(n, q): self.add([proj(p) for p in q], rgb(col) if glow else lit(n, rgb(col)))
        def wheel(x, z, r=1.25):
            side = 1 if x > 0 else -1
            for rr, dx, col in ((r, 0, 0x14151a), (r * .52, .06, 0xc3c9ce), (r * .2, .1, 0x55595f)):
                pts = [(x + side * dx, 1.15 + math.sin(i / 10 * 6.2832) * rr, z + math.cos(i / 10 * 6.2832) * rr) for i in range(10)]
                self.add([proj(p) for p in pts], rgb(col))
        W, F, B = 3.1, 7.0, -7.0
        far = -1 if view((1,0,0))[2] > 0 else 1
        for z in (F - 2.6, B + 2.8): wheel(far * (W - .2), z)
        box(-W, W, 1.5, 7.4, B, F, body)
        box(-W + .15, W - .15, 7.4, 7.95, B + .15, F - .25, 0xf1ede4)
        box(-2.1, 2.1, 7.95, 8.5, B + 2, 2.2, 0xd5d0c6)
        for sx in (-1, 1):
            x = sx * (W + .02); n = (sx, 0, 0)
            flat(n, [(x,3.3,F-.1),(x,3.3,B+.1),(x,3.85,B+.1),(x,3.85,F-.1)] if sx > 0 else [(x,3.3,B+.1),(x,3.3,F-.1),(x,3.85,F-.1),(x,3.85,B+.1)], trim)
            for i in range(5):
                a, b = B + .5 + i * 2.55, B + .5 + i * 2.55 + 2.1
                q = [(x,4.35,b),(x,4.35,a),(x,6.5,a),(x,6.5,b)] if sx > 0 else [(x,4.35,a),(x,4.35,b),(x,6.5,b),(x,6.5,a)]
                flat(n, q, 0x7fc4e0)
                if seen(n, q): self.add([proj(p) for p in (q[3], q[2], (x, 5.2, (a + b) / 2))], rgb(0xaee0f2))
        zf = F + .02; n = (0, 0, 1)
        flat(n, [(-2.75,4.1,zf),(-.12,4.1,zf),(-.12,6.45,zf),(-2.75,6.45,zf)], 0x8fd0ea)
        flat(n, [(.12,4.1,zf),(2.75,4.1,zf),(2.75,6.45,zf),(.12,6.45,zf)], 0x8fd0ea)
        flat(n, [(-2.75,6.45,zf),(-1.2,6.45,zf),(-2.75,4.9,zf)], 0xc5ecf8, True)
        flat(n, [(-2.4,6.65,zf),(2.4,6.65,zf),(2.4,7.2,zf),(-2.4,7.2,zf)], 0x17181e)
        for i in range(6):
            x = -1.85 + i * .68
            flat(n, [(x,6.8,zf+.02),(x+.4,6.8,zf+.02),(x+.4,7.06,zf+.02),(x,7.06,zf+.02)], 0xffd23f, True)
        flat(n, [(-W,3.3,zf),(W,3.3,zf),(W,3.85,zf),(-W,3.85,zf)], trim)
        flat(n, [(-1.1,2.15,zf),(1.1,2.15,zf),(1.1,2.9,zf),(-1.1,2.9,zf)], 0x26262c)
        for x in (-2.3, 2.3):
            flat(n, [(x + math.cos(i / 8 * 6.2832) * .48, 2.55 + math.sin(i / 8 * 6.2832) * .48, zf + .03) for i in range(8)], 0xfff3b8, True)
        box(-W - .1, W + .1, 1.35, 1.95, F - .1, F + .35, 0x33343b)
        flat(n, [(-1,1.45,F+.37),(1,1.45,F+.37),(1,1.88,F+.37),(-1,1.88,F+.37)], 0xffd400, True)
        for z in (F - 2.6, B + 2.8): wheel(-far * (W + .08), z)

    def sun(self, x, y, r, n=18):
        for i in range(n):
            a, b = math.pi + i / n * math.pi, math.pi + (i + 1) / n * math.pi
            col = mix(rgb(0xffe36b), rgb(0xff8a1f), (i % 3) / 3 + (.1 if i % 2 else 0))
            self.add([(x, y), (x + math.cos(a) * r, y + math.sin(a) * r), (x + math.cos(b) * r, y + math.sin(b) * r)], col)
            a2 = a + math.pi / n * .5
            self.add([(x + math.cos(a2 - .045) * r * 1.1, y + math.sin(a2 - .045) * r * 1.1), (x + math.cos(a2) * r * (1.34 if i % 2 else 1.22), y + math.sin(a2) * r * (1.34 if i % 2 else 1.22)), (x + math.cos(a2 + .045) * r * 1.1, y + math.sin(a2 + .045) * r * 1.1)], rgb(0xffb52e))

    def hill(self, x, base, w, h, col, seed):
        r = random.Random(seed); c = rgb(col)
        peak = (x + r.uniform(-.08, .08) * w, base - h)
        left = [(x - w / 2, base), (x - w * .3, base - h * r.uniform(.42, .56)), peak]
        right = [peak, (x + w * .27, base - h * r.uniform(.48, .62)), (x + w / 2, base)]
        mid = (x + r.uniform(-.1, .1) * w, base - h * .42)
        ring = left + right[1:]
        for i in range(len(ring) - 1): self.add([ring[i], ring[i+1], mid], shade(c, 1.22 - i * .16))
        self.add([ring[0], mid, ring[-1]], shade(c, .72))

    def palm(self, x, base, h, lean, flip=1):
        top = (x + lean, base - h)
        for i in range(5):
            t0, t1 = i / 5, (i + 1) / 5
            p = lambda t: (x + lean * t * t, base - h * t)
            a, b = p(t0), p(t1); w0, w1 = h * .055 * (1 - t0 * .45), h * .055 * (1 - t1 * .45)
            self.add([(a[0] - w0, a[1]), (a[0], a[1]), (b[0], b[1]), (b[0] - w1, b[1])], rgb(0x9a6f42 if i % 2 else 0x87603a))
            self.add([(a[0], a[1]), (a[0] + w0, a[1]), (b[0] + w1, b[1]), (b[0], b[1])], rgb(0x6f4b2c if i % 2 else 0x61412a))
        for i, (ang, ln) in enumerate(((-178, .62), (-142, .66), (-100, .5), (-58, .64), (-14, .66), (22, .52), (158, .5))):
            a = math.radians(ang * 1 if flip > 0 else 180 - ang); dx, dy = math.cos(a), math.sin(a); L_ = h * ln
            mid = (top[0] + dx * L_ * .55, top[1] + dy * L_ * .55 - h * .1)
            end = (top[0] + dx * L_, top[1] + dy * L_ + h * .13)
            nx, ny = -dy * h * .085, dx * h * .085
            self.add([top, (mid[0] + nx, mid[1] + ny), end, mid], rgb(0x2f9440 if i % 2 else 0x3cab4b))
            self.add([top, mid, end, (mid[0] - nx, mid[1] - ny)], rgb(0x1f7434 if i % 2 else 0x278a3b))
        for dx, dy in ((-.05, .03), (.05, .05), (0, .09)):
            self.add([(top[0] + dx * h + math.cos(i / 6 * 6.2832) * h * .045, top[1] + dy * h + math.sin(i / 6 * 6.2832) * h * .045) for i in range(6)], rgb(0x8a9a2a))

    def bounds(self):
        xs = [x for q, _ in self.p for x, _ in q]; ys = [y for q, _ in self.p for _, y in q]
        return min(xs), min(ys), max(xs), max(ys)

    def svg(self, pad=1.2):
        x0, y0, x1, y1 = self.bounds(); x0 -= pad; y0 -= pad; x1 += pad; y1 += pad
        num = lambda v: "%d" % round(v)
        scale = 10  # coordinates are stored ten times larger so that whole numbers are precise enough
        paths, last, d = [], None, ""
        for q, c in self.p:
            col = "#%02x%02x%02x" % c
            if col != last and d: paths.append((last, d)); d = ""
            last = col; d += "M" + "L".join(num((x - x0) * scale) + " " + num((y - y0) * scale) for x, y in q) + "Z"
        paths.append((last, d))
        body = "".join('<path fill="%s" stroke="%s" d="%s"/>' % (c, c, d) for c, d in paths)
        return '<symbol id="logo" viewBox="0 0 %s %s"><g stroke-width="1.2" stroke-linejoin="round">%s</g></symbol>' % (num((x1 - x0) * scale), num((y1 - y0) * scale), body)

    def image(self, width, pad=1.2):
        x0, y0, x1, y1 = self.bounds(); x0 -= pad; y0 -= pad; x1 += pad; y1 += pad
        k = width * 3 / (x1 - x0); im = Image.new("RGBA", (width * 3, int((y1 - y0) * k)), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        for q, c in self.p: d.polygon([((x - x0) * k, (y - y0) * k) for x, y in q], fill=c + (255,))
        return im.resize((width, im.height // 3), Image.LANCZOS)

def logo():
    a = Art()
    a.sun(44, 17.5, 13.5)
    a.hill(17, 19.5, 34, 11.5, 0x2f8a52, 5); a.hill(72, 19.5, 36, 13, 0x2b7f5c, 9); a.hill(30, 19.5, 24, 7.5, 0x4aa24c, 2); a.hill(59, 19.5, 22, 7, 0x58ac47, 4)
    a.palm(10, 21, 17, -2.6, -1); a.palm(78.5, 21, 15.5, 3, 1)
    a.bus(44, 17.3, 1.38, yaw=-36, pitch=13)
    a.word("KERALA", 44, 18.6, 1.12, 3.8, rgb(0xfff27a), rgb(0xf59b12), rgb(0x9c3716), rim=(.75, rgb(0x3d140c)))
    # a faceted ribbon behind the second line
    y = 38.6
    for q, c in (([(2.5, y - .4), (10, y - .4), (10, y + 10.4), (2.5, y + 10.4), (6.5, y + 5)], 0x0b4a37), ([(85.5, y - .4), (78, y - .4), (78, y + 10.4), (85.5, y + 10.4), (81.5, y + 5)], 0x0b4a37),
                 ([(8, y - 1.6), (44, y - 1.6), (41, y + 4.6), (8, y + 9.4)], 0x16825a), ([(44, y - 1.6), (80, y - 1.6), (80, y + 9.4), (41, y + 4.6)], 0x127350),
                 ([(8, y + 9.4), (41, y + 4.6), (80, y + 9.4)], 0x0f6446), ([(8, y + 9.4), (80, y + 9.4), (78.5, y + 11), (9.5, y + 11)], 0x082f24)):
        a.add(q, rgb(c))
    a.word("BUS SIMULATOR", 44, y + .6, .49, 1.7, rgb(0xffffff), rgb(0xc9eadf), rgb(0x06392b), gap=1.5, space=5.2, seed=8)
    return a

def icon_png(size=192):
    S = 768; im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    bg = Image.new("RGBA", (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(bg); r = random.Random(12)
    n = 5; pts = [[(i * S / n + (r.uniform(-45, 45) if 0 < i < n else 0), j * S / n + (r.uniform(-45, 45) if 0 < j < n else 0)) for i in range(n + 1)] for j in range(n + 1)]
    for j in range(n):
        for i in range(n):
            a, b, c, e = pts[j][i], pts[j][i+1], pts[j+1][i+1], pts[j+1][i]
            for tri in ((a, b, c), (a, c, e)):
                t = sum(p[1] for p in tri) / 3 / S
                col = shade(mix(rgb(0x145c86), rgb(0x2bb39a), t), 1 + r.uniform(-.08, .08))
                d.polygon(tri, fill=tuple(int(v) for v in col) + (255,))
    mask = Image.new("L", (S, S), 0); ImageDraw.Draw(mask).rounded_rectangle([12, 12, S - 12, S - 12], 170, fill=255)
    im.paste(bg, (0, 0), mask)
    a = Art(); a.sun(50, 52, 31); a.hill(22, 74, 58, 33, 0x2f8a52, 5); a.hill(80, 74, 60, 38, 0x25785a, 9)
    a.add([(2, 72), (98, 72), (98, 99), (2, 99)], rgb(0x41454e)); a.add([(2, 72), (98, 72), (98, 74.6), (2, 74.6)], rgb(0x57ad45))
    for x in (4, 26, 48, 70, 92): a.add([(x, 90.5), (x + 11, 90.5), (x + 10, 93), (x - 1, 93)], rgb(0xf2c230))
    a.palm(13, 78, 46, -3, -1)
    a.bus(53, 85, 5.1, yaw=-32, pitch=11)
    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(layer)
    for q, c in a.p: d.polygon([(x * S / 100, y * S / 100) for x, y in q], fill=c + (255,))
    clip = Image.new("RGBA", (S, S), (0, 0, 0, 0)); clip.paste(layer, (0, 0), mask); im.alpha_composite(clip)
    out = io.BytesIO(); im.resize((size, size), Image.LANCZOS).save(out, "PNG", optimize=True); return out.getvalue()

if __name__ == "__main__":
    a = logo()
    s = a.svg()
    (ROOT / "src/logo.svg").write_text(s + "\n")
    print("src/logo.svg", len(s), "bytes,", len(a.p), "polygons")
    if len(sys.argv) > 1:
        back = Image.new("RGBA", (1100, 900), (13, 40, 36, 255))
        im = a.image(1000); back.alpha_composite(im, (50, 20))
        ic = Image.open(io.BytesIO(icon_png(256))); back.alpha_composite(ic, (420, 620))
        back.save(sys.argv[1])
