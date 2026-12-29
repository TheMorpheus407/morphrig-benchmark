"""Small mesh construction library: rings, lofts with analytic UVs, caps, slabs, sweeps, primitives.

Conventions: rings are closed vertex loops ordered counter-clockwise around the loft growth
direction (right-hand rule), which yields outward facing quads.
"""
import math
from mathutils import Vector, Matrix, Quaternion


class Mesh:
    def __init__(self):
        self.co = []
        self.w = []
        self.tags = []
        self.faces = []
        self.uvs = []
        self.mat = []
        self.part = []
        self.smooth = []

    # ------------------------------------------------------------ primitives of the container
    def v(self, co, w=None, **tags):
        self.co.append(Vector(co))
        self.w.append(dict(w) if w else {})
        self.tags.append(dict(tags))
        return len(self.co) - 1

    def f(self, idx, uv, mat, part, smooth=True):
        # drop degenerate corners
        ids, uvs = [], []
        for i, t in zip(idx, uv):
            if ids and (ids[-1] == i):
                continue
            ids.append(i)
            uvs.append((float(t[0]), float(t[1])))
        if len(ids) > 2 and ids[0] == ids[-1]:
            ids.pop()
            uvs.pop()
        if len(set(ids)) < 3:
            return
        self.faces.append(ids)
        self.uvs.append(uvs)
        self.mat.append(mat)
        self.part.append(part)
        self.smooth.append(smooth)

    def tri_count(self):
        return sum(len(f) - 2 for f in self.faces)

    def ring(self, pts, w=None, **tags):
        return [self.v(p, w, **tags) for p in pts]


# ---------------------------------------------------------------- UV rectangles
class Rect:
    def __init__(self, u0, v0, u1, v1):
        self.u0, self.v0, self.u1, self.v1 = u0, v0, u1, v1

    def at(self, s, t):
        return (self.u0 + (self.u1 - self.u0) * s, self.v0 + (self.v1 - self.v0) * t)

    def sub(self, s0, t0, s1, t1):
        a = self.at(s0, t0)
        b = self.at(s1, t1)
        return Rect(a[0], a[1], b[0], b[1])


def ring_fracs(M, ring):
    """Arc-length fraction of each ring vertex (closed loop), plus the final 1.0."""
    n = len(ring)
    d = [0.0]
    for j in range(n):
        d.append(d[-1] + (M.co[ring[(j + 1) % n]] - M.co[ring[j]]).length)
    tot = d[-1] or 1.0
    return [x / tot for x in d]


def centroid(M, ring):
    c = Vector((0, 0, 0))
    for i in ring:
        c += M.co[i]
    return c / len(ring)


def loft(M, rings, rect, mat, part, closed=True, vfracs=None, ufracs=None, smooth=True, flip=False,
         tag_uv=False):
    """Connect consecutive rings (equal vertex count) with quads."""
    n = len(rings[0])
    if vfracs is None:
        d = [0.0]
        for a, b in zip(rings, rings[1:]):
            step = sum((M.co[b[j]] - M.co[a[j]]).length for j in range(n)) / n
            d.append(d[-1] + max(step, 1e-6))
        vfracs = [x / d[-1] for x in d]
    if ufracs is None:
        acc = [0.0] * (n + 1)
        for r in rings:
            fr = ring_fracs(M, r) if closed else open_fracs(M, r)
            for j in range(len(fr)):
                acc[j] += fr[j]
        ufracs = [a / len(rings) for a in acc]
    cols = n if closed else n - 1
    for i in range(len(rings) - 1):
        a, b = rings[i], rings[i + 1]
        for j in range(cols):
            j1 = (j + 1) % n
            idx = [a[j], a[j1], b[j1], b[j]]
            uv = [rect.at(ufracs[j], vfracs[i]), rect.at(ufracs[j + 1], vfracs[i]),
                  rect.at(ufracs[j + 1], vfracs[i + 1]), rect.at(ufracs[j], vfracs[i + 1])]
            if flip:
                idx.reverse()
                uv.reverse()
            M.f(idx, uv, mat, part, smooth)


def open_fracs(M, ring):
    d = [0.0]
    for j in range(len(ring) - 1):
        d.append(d[-1] + (M.co[ring[j + 1]] - M.co[ring[j]]).length)
    tot = d[-1] or 1.0
    return [x / tot for x in d]


def fan_cap(M, ring, center, rect, mat, part, flip=False, smooth=True):
    """Cap a ring with a triangle fan around `center` (vertex index). Planar UV in rect."""
    c = M.co[center]
    nrm = Vector((0, 0, 0))
    n = len(ring)
    for j in range(n):
        nrm += (M.co[ring[j]] - c).cross(M.co[ring[(j + 1) % n]] - c)
    nrm.normalize()
    ax = (M.co[ring[0]] - c)
    ax = (ax - nrm * ax.dot(nrm)).normalized()
    ay = nrm.cross(ax)
    rad = max((M.co[i] - c).length for i in ring) or 1.0

    def uv(i):
        p = M.co[i] - c
        return rect.at(0.5 + 0.49 * p.dot(ax) / rad, 0.5 + 0.49 * p.dot(ay) / rad)

    for j in range(n):
        idx = [ring[j], ring[(j + 1) % n], center]
        if flip:
            idx.reverse()
        M.f(idx, [uv(i) for i in idx], mat, part, smooth)


def dome_cap(M, ring, direction, height, rect, mat, part, steps=2, w=None, flip=False, **tags):
    """Rounded end: shrink rings toward a tip along `direction` then fan."""
    c = centroid(M, ring)
    direction = Vector(direction).normalized()
    prev = ring
    rings = [ring]
    for s in range(1, steps + 1):
        a = s / (steps + 1) * math.pi / 2
        k = math.cos(a)
        h = math.sin(a) * height
        new = [M.v(c + (M.co[i] - c) * k + direction * h, w if w is not None else M.w[i], **tags) for i in ring]
        rings.append(new)
    tip = M.v(c + direction * height, w if w is not None else M.w[ring[0]], **tags)
    # planar UVs: rings are concentric circles inside rect
    n = len(ring)
    for s in range(len(rings) - 1):
        r0 = 0.49 * (1 - s / (steps + 1))
        r1 = 0.49 * (1 - (s + 1) / (steps + 1))
        for j in range(n):
            j1 = (j + 1) % n
            a0, a1 = 2 * math.pi * j / n, 2 * math.pi * (j + 1) / n
            idx = [rings[s][j], rings[s][j1], rings[s + 1][j1], rings[s + 1][j]]
            uv = [rect.at(0.5 + r0 * math.cos(a0), 0.5 + r0 * math.sin(a0)),
                  rect.at(0.5 + r0 * math.cos(a1), 0.5 + r0 * math.sin(a1)),
                  rect.at(0.5 + r1 * math.cos(a1), 0.5 + r1 * math.sin(a1)),
                  rect.at(0.5 + r1 * math.cos(a0), 0.5 + r1 * math.sin(a0))]
            if flip:
                idx.reverse()
                uv.reverse()
            M.f(idx, uv, mat, part)
    r0 = 0.49 * (1 - steps / (steps + 1))
    for j in range(n):
        j1 = (j + 1) % n
        a0, a1 = 2 * math.pi * j / n, 2 * math.pi * (j + 1) / n
        idx = [rings[-1][j], rings[-1][j1], tip]
        uv = [rect.at(0.5 + r0 * math.cos(a0), 0.5 + r0 * math.sin(a0)),
              rect.at(0.5 + r0 * math.cos(a1), 0.5 + r0 * math.sin(a1)), rect.at(0.5, 0.5)]
        if flip:
            idx.reverse()
            uv.reverse()
        M.f(idx, uv, mat, part)
    return tip


def bridge_uneven(M, ra, rb, rect, mat, part, v0=0.0, v1=1.0, flip=False):
    """Zipper two closed rings with different vertex counts (both CCW, roughly aligned)."""
    ca, cb = centroid(M, ra), centroid(M, rb)
    # rotate rb so that rb[0] is the closest to ra[0] relative to centroids
    best = min(range(len(rb)), key=lambda k: ((M.co[rb[k]] - cb) - (M.co[ra[0]] - ca)).length)
    rb = rb[best:] + rb[:best]
    fa, fb = ring_fracs(M, ra), ring_fracs(M, rb)
    i = j = 0
    na, nb = len(ra), len(rb)
    while i < na or j < nb:
        adv_a = j >= nb or (i < na and fa[i + 1] <= fb[j + 1])
        if adv_a:
            idx = [ra[i % na], ra[(i + 1) % na], rb[j % nb]]
            uv = [rect.at(fa[i], v0), rect.at(fa[i + 1], v0), rect.at(fb[j], v1)]
            i += 1
        else:
            idx = [ra[i % na], rb[(j + 1) % nb], rb[j % nb]]
            uv = [rect.at(fa[i], v0), rect.at(fb[j + 1], v1), rect.at(fb[j], v1)]
            j += 1
        if flip:
            idx.reverse()
            uv.reverse()
        M.f(idx, uv, mat, part)


# ---------------------------------------------------------------- shapes
def frame_from(axis, up=(0, 0, 1)):
    a = Vector(axis).normalized()
    up = Vector(up)
    if abs(a.dot(up.normalized())) > 0.95:
        up = Vector((0, 1, 0)) if abs(a.y) < 0.9 else Vector((1, 0, 0))
    x = up.cross(a).normalized()
    y = a.cross(x).normalized()
    return x, y, a


def superellipse(n, a, b, e=2.0, phase=0.0):
    """2D points (x,y), CCW, of |x/a|^e+|y/b|^e=1."""
    out = []
    for j in range(n):
        t = 2 * math.pi * j / n + phase
        c, s = math.cos(t), math.sin(t)
        x = math.copysign(abs(c) ** (2.0 / e), c) * a
        y = math.copysign(abs(s) ** (2.0 / e), s) * b
        out.append((x, y))
    return out


def ring_at(M, center, x, y, pts2d, w=None, **tags):
    return [M.v(Vector(center) + x * px + y * py, w, **tags) for px, py in pts2d]


def sweep(M, path, sections, rect, mat, part, up=(0, 0, 1), w=None, cap_start=True, cap_end=True,
          smooth=True, weights=None, frames=None, **tags):
    """Loft a list of 2D cross sections along a polyline path.

    `sections[i]` is a list of (x,y) at path[i]; `weights[i]` optional per-ring weights."""
    rings = []
    n = len(path)
    prev_x = None
    for i in range(n):
        if frames:
            x, y = frames[i]
        else:
            if i == 0:
                t = path[1] - path[0]
            elif i == n - 1:
                t = path[-1] - path[-2]
            else:
                t = path[i + 1] - path[i - 1]
            t.normalize()
            if prev_x is None:
                x, y, _ = frame_from(t, up)
            else:
                x = (prev_x - t * prev_x.dot(t)).normalized()
                y = t.cross(x).normalized()
            prev_x = x
        wi = weights[i] if weights else w
        rings.append(ring_at(M, path[i], x, y, sections[i], wi, **tags))
    loft(M, rings, rect.sub(0, 0.12, 1, 0.88), mat, part, smooth=smooth)
    if cap_start:
        c = M.v(centroid(M, rings[0]), M.w[rings[0][0]], **tags)
        fan_cap(M, rings[0], c, rect.sub(0, 0, 0.12, 0.11), mat, part, flip=True, smooth=smooth)
    if cap_end:
        c = M.v(centroid(M, rings[-1]), M.w[rings[-1][0]], **tags)
        fan_cap(M, rings[-1], c, rect.sub(0.5, 0.89, 0.62, 1.0), mat, part, smooth=smooth)
    return rings


def slab(M, grid, normals, thickness, rect, mat, part, w=None, inset=0.0, weights=None, closed_u=False,
         smooth=True, **tags):
    """Solid plate from a rows x cols grid of surface points with per-point normals.

    Outer face at grid + n*thickness, inner at grid. A small rim ring rounds the edge."""
    R, C = len(grid), len(grid[0])
    cc = C if closed_u else C - 1

    def W(i, j):
        if weights:
            return weights[i][j]
        return w

    def outer_pt(i, j):
        p = grid[i][j] + normals[i][j] * thickness
        return p

    outer = [[M.v(outer_pt(i, j), W(i, j), **tags) for j in range(C)] for i in range(R)]
    inner = [[M.v(grid[i][j], W(i, j), **tags) for j in range(C)] for i in range(R)]
    ro = rect.sub(0, 0.16, 1, 1.0)
    for i in range(R - 1):
        for j in range(cc):
            j1 = (j + 1) % C
            s0, s1 = j / cc, (j + 1) / cc
            t0, t1 = i / (R - 1), (i + 1) / (R - 1)
            M.f([outer[i][j], outer[i][j1], outer[i + 1][j1], outer[i + 1][j]],
                [ro.at(s0, t0), ro.at(s1, t0), ro.at(s1, t1), ro.at(s0, t1)], mat, part, smooth)
            M.f([inner[i][j], inner[i + 1][j], inner[i + 1][j1], inner[i][j1]],
                [ro.at(s0, t0), ro.at(s0, t1), ro.at(s1, t1), ro.at(s1, t0)], mat, part, smooth)
    # border walls
    border = []
    if closed_u:
        loops = [[(0, j) for j in range(C)], [(R - 1, j) for j in range(C - 1, -1, -1)]]
    else:
        loops = [[(0, j) for j in range(C)] + [(i, C - 1) for i in range(1, R)] +
                 [(R - 1, j) for j in range(C - 2, -1, -1)] + [(i, 0) for i in range(R - 2, 0, -1)]]
    edge = rect.sub(0, 0.0, 1, 0.14)
    for loop in loops:
        n = len(loop)
        for k in range(n):
            a, b = loop[k], loop[(k + 1) % n]
            M.f([inner[a[0]][a[1]], inner[b[0]][b[1]], outer[b[0]][b[1]], outer[a[0]][a[1]]],
                [edge.at(k / n, 0), edge.at((k + 1) / n, 0), edge.at((k + 1) / n, 1), edge.at(k / n, 1)],
                mat, part, False)
    return outer, inner


def rounded_box(M, center, axes, size, rect, mat, part, bevel=0.3, w=None, smooth=False, **tags):
    """Chamfered box. axes = (x,y,z) unit vectors, size = full extents."""
    ax, ay, az = [Vector(a).normalized() for a in axes]
    hx, hy, hz = [s / 2 for s in size]
    b = min(hx, hy, hz) * bevel
    center = Vector(center)

    def P(x, y, z):
        return center + ax * x + ay * y + az * z

    # profile: octagon cross-section in xy, extruded along z with chamfered ends
    prof = [(hx, -hy + b), (hx, hy - b), (hx - b, hy), (-hx + b, hy), (-hx, hy - b), (-hx, -hy + b),
            (-hx + b, -hy), (hx - b, -hy)]
    levels = [(-hz, 1.0 - b / max(hx, 1e-6)), (-hz + b, 1.0), (hz - b, 1.0), (hz, 1.0 - b / max(hx, 1e-6))]
    rings = []
    handed = 1 if ax.cross(ay).dot(az) > 0 else -1
    for z, k in levels:
        pts = prof if handed > 0 else prof[::-1]
        rings.append([M.v(P(x * k, y * (k if k == 1.0 else 1 - b / max(hy, 1e-6)), z), w, **tags) for x, y in pts])
    loft(M, rings, rect.sub(0, 0.25, 1, 0.75), mat, part, smooth=smooth)
    c0 = M.v(P(0, 0, -hz), w, **tags)
    c1 = M.v(P(0, 0, hz), w, **tags)
    fan_cap(M, rings[0], c0, rect.sub(0.02, 0.02, 0.48, 0.23), mat, part, flip=True, smooth=smooth)
    fan_cap(M, rings[-1], c1, rect.sub(0.52, 0.77, 0.98, 0.98), mat, part, smooth=smooth)
    return rings


def cylinder(M, p0, p1, r0, r1, seg, rect, mat, part, w=None, cap=True, bevel=0.0, up=(0, 0, 1), smooth=True,
             squash=1.0, **tags):
    p0, p1 = Vector(p0), Vector(p1)
    axis = (p1 - p0)
    L = axis.length
    x, y, a = frame_from(axis, up)
    levels = [(0.0, r0)]
    if bevel:
        levels = [(0.0, r0 - bevel), (bevel, r0), (L - bevel, r1), (L, r1 - bevel)]
    else:
        levels = [(0.0, r0), (L, r1)]
    rings = []
    for h, r in levels:
        rings.append(ring_at(M, p0 + a * h, x, y, superellipse(seg, r, r * squash), w, **tags))
    loft(M, rings, rect.sub(0, 0.3, 1, 1.0), mat, part, smooth=smooth)
    if cap:
        c0 = M.v(p0, w, **tags)
        c1 = M.v(p1, w, **tags)
        fan_cap(M, rings[0], c0, rect.sub(0.02, 0.02, 0.28, 0.28), mat, part, flip=True, smooth=False)
        fan_cap(M, rings[-1], c1, rect.sub(0.32, 0.02, 0.58, 0.28), mat, part, smooth=False)
    return rings


def ellipsoid(M, center, axes, radii, seg_u, seg_v, rect, mat, part, w=None, **tags):
    """Full ellipsoid with pole on axes[2]."""
    ax, ay, az = [Vector(a).normalized() for a in axes]
    rx, ry, rz = radii
    center = Vector(center)
    rings = []
    for i in range(1, seg_v):
        phi = -math.pi / 2 + math.pi * i / seg_v
        cz, cr = math.sin(phi) * rz, math.cos(phi)
        rings.append([M.v(center + ax * (math.cos(2 * math.pi * j / seg_u) * rx * cr)
                          + ay * (math.sin(2 * math.pi * j / seg_u) * ry * cr) + az * cz, w, **tags)
                      for j in range(seg_u)])
    loft(M, rings, rect.sub(0, 0.0, 1, 1), mat, part,
         vfracs=[i / seg_v for i in range(1, seg_v)], ufracs=[j / seg_u for j in range(seg_u + 1)])
    for end, ring, flip in ((-1, rings[0], True), (1, rings[-1], False)):
        pole = M.v(center + az * (rz * end), w, **tags)
        vf = 1 / seg_v if end < 0 else 1 - 1 / seg_v
        for j in range(seg_u):
            idx = [ring[j], ring[(j + 1) % seg_u], pole]
            uv = [rect.at(j / seg_u, vf), rect.at((j + 1) / seg_u, vf), rect.at((j + 0.5) / seg_u, 0 if end < 0 else 1)]
            if flip:
                idx.reverse()
                uv.reverse()
            M.f(idx, uv, mat, part)
    return rings


# ---------------------------------------------------------------- weights
def smoothstep(a, b, x):
    if b == a:
        return 0.0 if x < a else 1.0
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def mix_weights(a, b, t):
    out = {}
    for k, v in a.items():
        out[k] = out.get(k, 0) + v * (1 - t)
    for k, v in b.items():
        out[k] = out.get(k, 0) + v * t
    return {k: v for k, v in out.items() if v > 1e-4}


def normalize_weights(w, limit=8):
    items = sorted(((v, k) for k, v in w.items() if v > 1e-4), reverse=True)[:limit]
    tot = sum(v for v, _ in items) or 1.0
    return {k: v / tot for v, k in items}


def adjacency(M):
    adj = [set() for _ in M.co]
    for f in M.faces:
        for i in range(len(f)):
            a, b = f[i], f[(i + 1) % len(f)]
            adj[a].add(b)
            adj[b].add(a)
    return adj


def smooth_weights(M, verts, iterations=3, factor=0.5, adj=None):
    adj = adj or adjacency(M)
    for _ in range(iterations):
        new = {}
        for i in verts:
            if not adj[i]:
                continue
            avg = {}
            for j in adj[i]:
                for k, v in M.w[j].items():
                    avg[k] = avg.get(k, 0) + v / len(adj[i])
            new[i] = normalize_weights(mix_weights(M.w[i], avg, factor))
        for i, w in new.items():
            M.w[i] = w


def weld(M, dist=1e-5):
    """Merge coincident vertices (keeps the first one's weights/tags)."""
    key = {}
    remap = list(range(len(M.co)))
    inv = 1.0 / dist
    for i, p in enumerate(M.co):
        k = (round(p.x * inv), round(p.y * inv), round(p.z * inv))
        if k in key:
            remap[i] = key[k]
        else:
            key[k] = i
    faces, uvs, mats, parts, smooth = [], [], [], [], []
    for f, uv, m, p, s in zip(M.faces, M.uvs, M.mat, M.part, M.smooth):
        ids, us = [], []
        for i, t in zip(f, uv):
            r = remap[i]
            if r not in ids:
                ids.append(r)
                us.append(t)
        if len(ids) >= 3:
            faces.append(ids)
            uvs.append(us)
            mats.append(m)
            parts.append(p)
            smooth.append(s)
    M.faces, M.uvs, M.mat, M.part, M.smooth = faces, uvs, mats, parts, smooth
    compact(M)


def compact(M):
    used = sorted(set(i for f in M.faces for i in f))
    new = {o: n for n, o in enumerate(used)}
    M.co = [M.co[i] for i in used]
    M.w = [M.w[i] for i in used]
    M.tags = [M.tags[i] for i in used]
    M.faces = [[new[i] for i in f] for f in M.faces]
