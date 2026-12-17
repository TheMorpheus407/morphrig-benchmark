"""Small procedural mesh toolkit used by the MorphRig generators.

Geometry is accumulated as *islands*: a named group of faces that shares one
material, one UV rectangle and one shading mode.  Vertices are global so that
connected parts (torso/arms/legs, palm/fingers, head/eyelids) can share
boundary vertices.  Islands are grouped into Blender objects and joined into
the LOD meshes.
"""
import math
import numpy as np


def v3(*a):
    return np.array(a, dtype=float)


def norm(v):
    v = np.asarray(v, dtype=float)
    n = np.linalg.norm(v)
    return v / n if n > 1e-12 else v


def lerp(a, b, t):
    return a + (b - a) * t


def smoothstep(e0, e1, x):
    if e0 == e1:
        return 1.0 if x >= e1 else 0.0
    t = min(1.0, max(0.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def sstep(e0, e1, x):
    t = np.clip((np.asarray(x, dtype=float) - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def interp_table(table, x, smooth=True):
    """Lookup in a table of rows whose first column is the ascending key."""
    xs = [r[0] for r in table]
    if x <= xs[0]:
        return np.array(table[0][1:], dtype=float)
    if x >= xs[-1]:
        return np.array(table[-1][1:], dtype=float)
    for i in range(len(xs) - 1):
        if xs[i] <= x <= xs[i + 1]:
            t = (x - xs[i]) / (xs[i + 1] - xs[i])
            if smooth:
                t = t * t * (3 - 2 * t)
            a = np.array(table[i][1:], dtype=float)
            b = np.array(table[i + 1][1:], dtype=float)
            return a + (b - a) * t
    return np.array(table[-1][1:], dtype=float)


class Island:
    def __init__(self, geo, name, material, obj, uv_rect, smooth=True, sharp_angle=None):
        self.geo = geo
        self.name = name
        self.material = material
        self.obj = obj
        self.uv_rect = uv_rect
        self.smooth = smooth
        self.sharp_angle = sharp_angle
        self.faces = []
        self.uvs = []
        self.tags = []            # per-face paint tag (same length as faces)
        self.param_u = None
        self.param_v = None
        self.paint = None            # optional painter tag used by textures.py
        self.main_cell = (0.0, 0.0, 1.0, 1.0)   # cell of the largest UV layer (deoverlap_island)
        self.uv_cells = None

    def vert(self, p, w=None, paint=None):
        return self.geo.vert(p, w, paint)

    def face(self, idx, uvs, tag=None):
        self.faces.append(tuple(int(i) for i in idx))
        self.uvs.append(tuple(uvs))
        self.tags.append(tag)

    def uv(self, s, t):
        u0, v0, u1, v1 = self.uv_rect
        return (u0 + (u1 - u0) * s, v0 + (v1 - v0) * t)

    def tri_count(self):
        return sum(len(f) - 2 for f in self.faces)


class Geo:
    def __init__(self):
        self.verts = []
        self.weights = []
        self.paints = []           # per-vertex paint dict (float channels, see textures.py)
        self.islands = []

    def vert(self, p, w=None, paint=None):
        self.verts.append(np.asarray(p, dtype=float))
        self.weights.append(w if w is not None else {})
        self.paints.append(dict(paint) if paint else {})
        return len(self.verts) - 1

    def island(self, name, material, obj, uv_rect, smooth=True, sharp_angle=None):
        isl = Island(self, name, material, obj, uv_rect, smooth, sharp_angle)
        self.islands.append(isl)
        return isl

    def tri_count(self, obj=None):
        return sum(i.tri_count() for i in self.islands if obj is None or i.obj == obj)

    def report(self):
        by_obj = {}
        for i in self.islands:
            d = by_obj.setdefault(i.obj, {"tris": 0, "islands": 0, "materials": set()})
            d["tris"] += i.tri_count()
            d["islands"] += 1
            d["materials"].add(i.material)
        return {k: {"tris": v["tris"], "islands": v["islands"], "materials": sorted(v["materials"])}
                for k, v in by_obj.items()}


# ---------------------------------------------------------------------------
# lofting helpers
# ---------------------------------------------------------------------------
def loft(isl, rings, weights=None, closed=True, flip=False, cap_start=None, cap_end=None,
         uv_s=None, uv_t=None, ring0_idx=None, skip=None, param_u=None, param_v=None, uv_seam=None,
         paints=None, face_tag=None):
    """Connect consecutive rings of equal vertex count.

    weights  : None | list (per ring) of list (per vertex) of dict | callable(i, j, p)
    ring0_idx: existing vertex indices to reuse for ring 0
    skip     : set of (i, j) quads to leave open
    """
    m = len(rings)
    n = len(rings[0])
    idx = []
    for i, ring in enumerate(rings):
        row = []
        for j, p in enumerate(ring):
            if i == 0 and ring0_idx is not None:
                row.append(ring0_idx[j])
                continue
            if callable(weights):
                w = weights(i, j, p)
            elif weights is not None:
                w = weights[i][j]
            else:
                w = {}
            row.append(isl.vert(p, w, paints(i, j, p) if callable(paints) else (paints[i][j] if paints is not None else None)))
        idx.append(row)
    if uv_t is None:
        uv_t = [i / (m - 1) for i in range(m)] if m > 1 else [0.0]
    if uv_s is None:
        uv_s = [j / n for j in range(n + 1)]
    if uv_seam is not None:
        uv_s = [((j - uv_seam) % n) / n for j in range(n)] + [1.0]
    isl.param_u = param_u
    isl.param_v = param_v
    nj = n if closed else n - 1
    skip = skip or set()

    def us(j, j2):
        if uv_seam is not None:
            # uv_s is periodic with the seam at uv_seam; only the face that
            # arrives at the seam ends at 1.0.  Using uv_s[n] (= 1.0) for the
            # wrap-around face would stretch it across the whole rectangle.
            return 1.0 if j2 == uv_seam else uv_s[j2]
        return uv_s[j + 1] if j + 1 <= n else 1.0

    for i in range(m - 1):
        for j in range(nj):
            if (i, j) in skip:
                continue
            j2 = (j + 1) % n
            a, b, c, d = idx[i][j], idx[i][j2], idx[i + 1][j2], idx[i + 1][j]
            ua, ub = isl.uv(uv_s[j], uv_t[i]), isl.uv(us(j, j2), uv_t[i])
            uc, ud = isl.uv(us(j, j2), uv_t[i + 1]), isl.uv(uv_s[j], uv_t[i + 1])
            if flip:
                isl.face((a, d, c, b), (ua, ud, uc, ub), face_tag)
            else:
                isl.face((a, b, c, d), (ua, ub, uc, ud), face_tag)
    for which, cap in (("start", cap_start), ("end", cap_end)):
        if cap is None:
            continue
        i = 0 if which == "start" else m - 1
        ring = rings[i]
        c = np.mean(np.array(ring), axis=0)
        t = uv_t[i]
        if callable(weights):
            w = weights(i, 0, c)
        elif weights is not None:
            w = weights[i][0]
        else:
            w = {}
        if cap == "fan":
            ci = isl.vert(c, w, paints(i, 0, c) if callable(paints) else (paints[i][0] if paints is not None else None))
            for j in range(n):
                j2 = (j + 1) % n
                a, b = idx[i][j], idx[i][j2]
                ua, ub = isl.uv(uv_s[j], t), isl.uv(uv_s[j + 1], t)
                um = isl.uv((uv_s[j] + uv_s[j + 1]) * 0.5, t)
                if (which == "start") != flip:
                    isl.face((a, ci, b), (ua, um, ub), face_tag)
                else:
                    isl.face((a, b, ci), (ua, ub, um), face_tag)
        elif cap == "grid" and n == 4:
            a, b, c2, d = idx[i]
            uvs = (isl.uv(0.2, t), isl.uv(0.8, t), isl.uv(0.8, t), isl.uv(0.2, t))
            if (which == "start") != flip:
                isl.face((a, d, c2, b), (uvs[0], uvs[3], uvs[2], uvs[1]), face_tag)
            else:
                isl.face((a, b, c2, d), uvs, face_tag)
    return idx


def bridge(isl, loop_a, loop_b, uv_a, uv_b, closed=True, flip=False, face_tag=None):
    """Quads between two vertex loops of equal length."""
    n = len(loop_a)
    nj = n if closed else n - 1
    for j in range(nj):
        j2 = (j + 1) % n
        a, b, c, d = loop_a[j], loop_a[j2], loop_b[j2], loop_b[j]
        if flip:
            isl.face((a, d, c, b), (uv_a[j], uv_b[j], uv_b[j2], uv_a[j2]), face_tag)
        else:
            isl.face((a, b, c, d), (uv_a[j], uv_a[j2], uv_b[j2], uv_b[j]), face_tag)


def superellipse(n, a, bf, bb, exp=2.0, phase=0.0, cy=0.0):
    """Closed ring in the local XY plane (x lateral, y back).
    Angle 0 at +x, increasing counter-clockwise seen from +z."""
    pts = []
    for k in range(n):
        th = phase + 2.0 * math.pi * k / n
        c, s = math.cos(th), math.sin(th)
        e = 2.0 / exp
        x = a * math.copysign(abs(c) ** e, c)
        b = bb if s >= 0 else bf
        y = cy + b * math.copysign(abs(s) ** e, s)
        pts.append((x, y))
    return pts


def frame_ring(center, axis_x, axis_y, n, rx, ry, exp=2.0, phase=0.0):
    ax = norm(axis_x)
    ay = norm(axis_y)
    pts = []
    for k in range(n):
        th = phase + 2.0 * math.pi * k / n
        c, s = math.cos(th), math.sin(th)
        e = 2.0 / exp
        px = rx * math.copysign(abs(c) ** e, c)
        py = ry * math.copysign(abs(s) ** e, s)
        pts.append(np.asarray(center) + ax * px + ay * py)
    return pts


def normalize_weights(w, max_inf=8):
    items = [(k, v) for k, v in w.items() if v > 1e-4]
    items.sort(key=lambda kv: -kv[1])
    items = items[:max_inf]
    s = sum(v for _, v in items)
    if s <= 0:
        return {}
    return {k: v / s for k, v in items}


def _uv_layers(isl):
    """Group the faces of an island into UV layers.

    Two faces belong to the same layer when they share a UV edge of non-zero
    length and have the same UV winding.  One generator call normally
    produces one layer, so stacked layers are easy to locate."""
    parent = list(range(len(isl.faces)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    edges = {}
    sign = []
    area = []
    world = []
    V = isl.geo.verts
    for fi, (f, uv) in enumerate(zip(isl.faces, isl.uvs)):
        sa = 0.0
        for k in range(1, len(uv) - 1):
            sa += ((uv[k][0] - uv[0][0]) * (uv[k + 1][1] - uv[0][1])
                   - (uv[k + 1][0] - uv[0][0]) * (uv[k][1] - uv[0][1]))
        sign.append(1 if sa >= 0.0 else -1)
        area.append(abs(sa) * 0.5)
        p0 = np.asarray(V[f[0]], dtype=float)
        wa = 0.0
        for k in range(1, len(f) - 1):
            wa += 0.5 * float(np.linalg.norm(np.cross(np.asarray(V[f[k]], dtype=float) - p0,
                                                     np.asarray(V[f[k + 1]], dtype=float) - p0)))
        world.append(wa)
        n = len(uv)
        for k in range(n):
            va, vb = f[k], f[(k + 1) % n]
            a, b = uv[k], uv[(k + 1) % n]
            if abs(b[0] - a[0]) + abs(b[1] - a[1]) < 1e-9:
                continue
            if va < vb:
                key = (sign[fi], va, vb, round(a[0], 6), round(a[1], 6), round(b[0], 6), round(b[1], 6))
            else:
                key = (sign[fi], vb, va, round(b[0], 6), round(b[1], 6), round(a[0], 6), round(a[1], 6))
            edges.setdefault(key, []).append(fi)
    for faces in edges.values():
        r0 = find(faces[0])
        for f in faces[1:]:
            r = find(f)
            if r != r0:
                parent[r] = r0
    groups = {}
    for fi in range(len(isl.faces)):
        groups.setdefault(find(fi), []).append(fi)
    out = []
    for faces in groups.values():
        us = [isl.uvs[f][k][0] for f in faces for k in range(len(isl.uvs[f]))]
        vs = [isl.uvs[f][k][1] for f in faces for k in range(len(isl.uvs[f]))]
        out.append(dict(faces=faces, winding=sign[faces[0]], area=sum(area[f] for f in faces),
                        world=sum(world[f] for f in faces),
                        box=(min(us), min(vs), max(us), max(vs))))
    return out, area


def uv_parts(isl, layers=None):
    """Group the UV layers of an island into parts.

    A part is one layer, or the two sides of one thin part (same box, same
    face count, opposite winding) which are allowed to share texels."""
    if layers is None:
        layers, _ = _uv_layers(isl)
    solid = [l for l in layers if l["area"] > 1e-12]
    order = sorted(solid, key=lambda d: -d["world"])
    parts = []
    used = set()
    for i, l in enumerate(order):
        if i in used:
            continue
        group = [l]
        for j in range(i + 1, len(order)):
            if j in used:
                continue
            m = order[j]
            if (m["winding"] == -l["winding"] and len(m["faces"]) == len(l["faces"])
                    and all(abs(m["box"][k] - l["box"][k]) < 1e-4 for k in range(4))):
                group.append(m)
                used.add(j)
                break
        used.add(i)
        parts.append(dict(layers=group, area=l["area"], world=l["world"], box=l["box"]))
    return parts


def deoverlap_island(isl, margin=0.03, main_frac=0.64):
    """Give every unrelated UV layer of an island its own cell.

    Layers that are the two sides of one thin part (same box, same face count,
    opposite winding) stay stacked: that is mirroring, which the asset contract
    allows.  Everything else is moved into its own cell of the island
    rectangle, so no unrelated faces share texels.  Returns the number of moved
    faces (0 when the island was already clean)."""
    u0, v0, u1, v1 = isl.uv_rect
    rw, rh = u1 - u0, v1 - v0
    layers, area = _uv_layers(isl)
    if sum(area) <= rw * rh * 1.05:
        return 0
    parts = uv_parts(isl, layers)
    if len(parts) < 2:
        return 0
    rest = parts[1:]
    n = len(rest)
    rows = 1 if n <= 4 else (2 if n <= 12 else 3)
    cols = int(math.ceil(n / float(rows)))
    rest_h = 1.0 - main_frac
    cells = [(0.0, rest_h, 1.0, 1.0)]
    wmax = math.sqrt(max(rest[0]["world"], 1e-12))
    for r in range(rows):
        row = rest[r * cols:(r + 1) * cols]
        if not row:
            break
        wts = [max(math.sqrt(p["world"]), 0.25 * wmax) for p in row]
        tot = float(sum(wts))
        x = 0.0
        for p, w in zip(row, wts):
            cells.append((x, (rows - 1 - r) * rest_h / rows, x + w / tot, (rows - r) * rest_h / rows))
            x += w / tot
    owner = {}
    for pi, part in enumerate(parts):
        for l in part["layers"]:
            for f in l["faces"]:
                owner[f] = pi
    last = 0
    for fi in range(len(isl.faces)):
        if fi in owner:
            last = owner[fi]
        else:
            owner[fi] = last
    moved = 0
    for pi, part in enumerate(parts):
        c0, c1, c2, c3 = cells[pi]
        cs0, ct0 = c0 + (c2 - c0) * margin, c1 + (c3 - c1) * margin
        cs1, ct1 = c2 - (c2 - c0) * margin, c3 - (c3 - c1) * margin
        b0, b1, b2, b3 = part["box"]
        wide = (b2 - b0) > 1e-9
        tall = (b3 - b1) > 1e-9
        bw = (b2 - b0) if wide else rw
        bh = (b3 - b1) if tall else rh
        bs = b0 if wide else u0
        bt = b1 if tall else v0
        for f in [f for f, o in owner.items() if o == pi]:
            new = []
            for (u, v) in isl.uvs[f]:
                s = min(1.0, max(0.0, (u - bs) / bw))
                t = min(1.0, max(0.0, (v - bt) / bh))
                new.append((u0 + (cs0 + s * (cs1 - cs0)) * rw, v0 + (ct0 + t * (ct1 - ct0)) * rh))
            isl.uvs[f] = tuple(new)
            moved += 1
    isl.main_cell = cells[0]
    isl.uv_cells = cells
    return moved


def deoverlap(geo, allow=()):
    """Run deoverlap_island on every island that is not allow-listed."""
    total = 0
    for isl in geo.islands:
        if isl.name in allow:
            continue
        total += deoverlap_island(isl)
    return total


def blend_w(a, b, t):
    out = {}
    for k, v in a.items():
        out[k] = out.get(k, 0.0) + v * (1.0 - t)
    for k, v in b.items():
        out[k] = out.get(k, 0.0) + v * t
    return out


def add_w(a, b, scale=1.0):
    out = dict(a)
    for k, v in b.items():
        out[k] = out.get(k, 0.0) + v * scale
    return out


def scale_w(a, s):
    return {k: v * s for k, v in a.items()}
