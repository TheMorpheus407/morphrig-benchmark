"""Procedural mesh construction helpers for the MORPHRIG Operative."""
import math
from mathutils import Vector, Matrix, Euler
import bmesh

# Material slot order on the character mesh
MAT_NAMES = ['M_Skin', 'M_Suit', 'M_Armor', 'M_CyberMetal', 'M_Accent_Cyan', 'M_Hair', 'M_EyeTeeth', 'M_Mouth']
SKIN, SUIT, ARMOR, CYBER, ACCENT, HAIR, WHITE, MOUTH = range(8)


class Part:
    def __init__(self, name, verts, faces, mats, weights=None, tags=None, face_uvs=None):
        self.name = name
        self.verts = [Vector(v) for v in verts]
        self.faces = [tuple(f) for f in faces]
        self.mats = [mats] * len(faces) if isinstance(mats, int) else list(mats)
        self.tags = list(tags) if tags is not None else [set() for _ in self.verts]
        self.weights = list(weights) if weights is not None else [dict() for _ in self.verts]
        self.face_uvs = face_uvs or {}

    def __len__(self):
        return len(self.verts)

    def set_weights(self, fn, tag=None):
        if isinstance(fn, str):
            self.weights = [{fn: 1.0} for _ in self.verts]
        elif isinstance(fn, dict):
            self.weights = [normalize_weights(fn) for _ in self.verts]
        else:
            self.weights = [normalize_weights(fn(v)) for v in self.verts]
        if tag is not None:
            for t in self.tags:
                t.add(tag)
        return self

    def add_tag(self, tag):
        for t in self.tags:
            t.add(tag)
        return self

    def set_material(self, mat):
        self.mats = [mat] * len(self.faces)
        return self

    def transform(self, M):
        self.verts = [M @ v for v in self.verts]
        return self

    def translate(self, dx=0, dy=0, dz=0):
        if isinstance(dx, (tuple, list, Vector)):
            dx, dy, dz = dx
        d = Vector((dx, dy, dz))
        self.verts = [v + d for v in self.verts]
        return self

    def mirror_x(self, new_name=None, weights=None):
        vs = [Vector((-v.x, v.y, v.z)) for v in self.verts]
        fs = [tuple(reversed(f)) for f in self.faces]
        # remap face uvs handle by reversing order
        fuv = {}
        for fi, uv in self.face_uvs.items():
            fuv[fi] = list(reversed(uv))
        p = Part(new_name or (self.name + '_mir'), vs, fs, list(self.mats),
                 [dict(w) for w in self.weights], [set(t) for t in self.tags], fuv)
        for fi, m in enumerate(self.mats):
            pass
        if weights is not None:
            if callable(weights):
                p.set_weights(weights)
            elif isinstance(weights, dict):
                p.weights = [dict(weights) for _ in vs]
        return p


def normalize_weights(w, max_infl=8):
    items = [(k, float(v)) for k, v in w.items() if v > 1e-6]
    items.sort(key=lambda kv: -kv[1])
    items = items[:max_infl]
    s = sum(v for _, v in items)
    if s <= 0:
        return {}
    return {k: v / s for k, v in items}


def point_segment_dist(p, a, b):
    ab = b - a
    l2 = ab.length_squared
    if l2 < 1e-12:
        return (p - a).length
    t = max(0.0, min(1.0, (p - a).dot(ab) / l2))
    return (p - (a + ab * t)).length


def seg_weights(co, segs, power=4.0, max_infl=4, eps=0.012):
    """Distance based smooth weights for (bone, head, tail) segments."""
    ds = []
    for bone, a, b in segs:
        d = point_segment_dist(Vector(co), Vector(a), Vector(b))
        ds.append((bone, d))
    ds.sort(key=lambda x: x[1])
    ds = ds[:max_infl]
    w = {b: 1.0 / ((d + eps) ** power) for b, d in ds}
    return normalize_weights(w, max_infl)


def loft_rings(rings, segs, U, V, mat, weight_fn=None, tag=None, cap_start=None, cap_end=None,
               angle_range=None, close=True, face_uv_fn=None, tags=None):
    """rings: list of (center, ru, rv). U,V: axes defining cross-section plane.
    angle_range=(a0,a1) in radians for partial arcs (open)."""
    U = Vector(U).normalized(); V = Vector(V).normalized()
    if angle_range is None:
        angles = [2 * math.pi * j / segs for j in range(segs)]
    else:
        a0, a1 = angle_range
        n = segs
        angles = [a0 + (a1 - a0) * j / n for j in range(n + 1)]
        close = False
    m = len(angles)
    verts = []
    for (c, ru, rv) in rings:
        c = Vector(c)
        for a in angles:
            verts.append(c + U * (math.cos(a) * ru) + V * (math.sin(a) * rv))
    faces = []
    uv_by_face = {}
    nr = len(rings)
    for i in range(nr - 1):
        for j in range(m - 1 if not close else m):
            j2 = (j + 1) % m
            a = i * m + j; b = i * m + j2; c = (i + 1) * m + j2; d = (i + 1) * m + j
            faces.append((a, b, c, d))
    if cap_start is not None and close:
        # center fan bottom; add center vertex
        ci = len(verts)
        verts.append(Vector(rings[0][0]))
        for j in range(m):
            j2 = (j + 1) % m
            faces.append((ci, j2, j))
    if cap_end is not None and close:
        ci = len(verts)
        verts.append(Vector(rings[-1][0]))
        base = (nr - 1) * m
        for j in range(m):
            j2 = (j + 1) % m
            faces.append((ci, base + j, base + j2))
    mats = [mat] * len(faces)
    p = Part('loft', verts, faces, mats)
    if weight_fn is not None:
        p.set_weights(weight_fn, tag)
    if tags is not None:
        for i, t in enumerate(tags):
            p.tags[i] |= set(t)
    return p


def loft_frames(centers, ru, rv, segs, mat, weight_fn=None, tag=None, cap_start=True, cap_end=True,
                hint_u=(1, 0, 0), twist=0.0):
    centers = [Vector(c) for c in centers]
    n = len(centers)
    if not isinstance(ru, (list, tuple)):
        ru = [ru] * n
    if not isinstance(rv, (list, tuple)):
        rv = [rv] * n
    hint = Vector(hint_u)
    verts = []
    for i, c in enumerate(centers):
        if i == 0:
            t = centers[1] - centers[0]
        elif i == n - 1:
            t = centers[-1] - centers[-2]
        else:
            t = centers[i + 1] - centers[i - 1]
        if t.length < 1e-9:
            t = Vector((0, 0, 1))
        t.normalize()
        u = hint - t * hint.dot(t)
        if u.length < 1e-5:
            alt = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((0, 1, 0))
            u = alt - t * alt.dot(t)
        u.normalize()
        v = t.cross(u).normalized()
        ang0 = twist * i / max(1, n - 1)
        for j in range(segs):
            a = 2 * math.pi * j / segs + ang0
            verts.append(c + u * (math.cos(a) * ru[i]) + v * (math.sin(a) * rv[i]))
    faces = []
    for i in range(n - 1):
        for j in range(segs):
            j2 = (j + 1) % segs
            a = i * segs + j; b = i * segs + j2; c = (i + 1) * segs + j2; d = (i + 1) * segs + j
            faces.append((a, b, c, d))
    if cap_start:
        ci = len(verts); verts.append(centers[0].copy())
        for j in range(segs):
            j2 = (j + 1) % segs
            faces.append((ci, j2, j))
    if cap_end:
        ci = len(verts); verts.append(centers[-1].copy())
        base = (n - 1) * segs
        for j in range(segs):
            j2 = (j + 1) % segs
            faces.append((ci, base + j, base + j2))
    p = Part('loft', verts, faces, [mat] * len(faces))
    if weight_fn is not None:
        p.set_weights(weight_fn, tag)
    return p


def uv_sphere(center, radii, segs=24, rings=16, mat=SKIN, weight_fn=None, tag=None):
    center = Vector(center)
    if not hasattr(radii, '__len__'):
        radii = (radii, radii, radii)
    rx, ry, rz = radii
    verts = []
    # rings excluding poles, latitudes from bottom to top
    for i in range(1, rings):
        lat = -math.pi / 2 + math.pi * i / rings
        cl = math.cos(lat); sl = math.sin(lat)
        for j in range(segs):
            a = 2 * math.pi * j / segs
            verts.append(center + Vector((rx * cl * math.cos(a), ry * cl * math.sin(a), rz * sl)))
    bottom = len(verts); verts.append(center + Vector((0, 0, -rz)))
    top = len(verts); verts.append(center + Vector((0, 0, rz)))
    faces = []
    nr = rings - 1
    for i in range(nr - 1):
        for j in range(segs):
            j2 = (j + 1) % segs
            a = i * segs + j; b = i * segs + j2; c = (i + 1) * segs + j2; d = (i + 1) * segs + j
            faces.append((a, b, c, d))
    for j in range(segs):
        j2 = (j + 1) % segs
        faces.append((bottom, j2, j))
        base = (nr - 1) * segs
        faces.append((top, base + j, base + j2))
    p = Part('sphere', verts, faces, [mat] * len(faces))
    if weight_fn is not None:
        p.set_weights(weight_fn, tag)
    return p


def ellipsoid_patch(center, radii, lon0, lon1, lat0, lat1, nu=12, nv=8, mat=ARMOR, weight_fn=None, tag=None):
    """Surface patch of ellipsoid. lon measured around Z from +X (front is lon=-pi/2).
    lat from -pi/2..pi/2. Outward normals."""
    cx, cy, cz = Vector(center)
    rx, ry, rz = radii
    verts = []
    for iv in range(nv + 1):
        lat = lat0 + (lat1 - lat0) * iv / nv
        cl = math.cos(lat); sl = math.sin(lat)
        for iu in range(nu + 1):
            lon = lon0 + (lon1 - lon0) * iu / nu
            verts.append(Vector((cx + rx * cl * math.cos(lon), cy + ry * cl * math.sin(lon), cz + rz * sl)))
    faces = []
    cols = nu + 1
    for iv in range(nv):
        for iu in range(nu):
            a = iv * cols + iu; b = iv * cols + iu + 1; c = (iv + 1) * cols + iu + 1; d = (iv + 1) * cols + iu
            faces.append((a, b, c, d))
    p = Part('patch', verts, faces, [mat] * len(faces))
    if weight_fn is not None:
        p.set_weights(weight_fn, tag)
    return p


def curved_shell(center, radii, lon0, lon1, lat0, lat1, thickness=0.012, nu=12, nv=8, mat=ARMOR,
                 weight_fn=None, tag=None):
    """Thick ellipsoid shell patch: outer + inner surfaces + rim."""
    outer = ellipsoid_patch(center, radii, lon0, lon1, lat0, lat1, nu, nv, mat)
    inner = ellipsoid_patch(center, (radii[0] - thickness, radii[1] - thickness, radii[2] - thickness),
                            lon0, lon1, lat0, lat1, nu, nv, mat)
    nv1 = nv + 1; nu1 = nu + 1
    verts = [v.copy() for v in outer.verts] + [v.copy() for v in inner.verts]
    faces = list(outer.faces)
    # inner faces reversed (inward normal for inner surface)
    off = len(outer.verts)
    for f in inner.faces:
        faces.append(tuple(reversed([i + off for i in f])))
    # rim: four edges
    def add_rim(edge_o, edge_i):
        for k in range(len(edge_o) - 1):
            a = edge_o[k]; b = edge_o[k + 1]
            c = edge_i[k + 1] + off; d = edge_i[k] + off
            faces.append((a, b, c, d))
    # indices in patch grid
    # bottom edge lat0 (iv=0): iu 0..nu
    bottom = [iu for iu in range(nu + 1)]
    top = [nv * nu1 + iu for iu in range(nu + 1)]
    left = [iv * nu1 for iv in range(nv + 1)]
    right = [iv * nu1 + nu for iv in range(nv + 1)]
    add_rim(bottom, bottom)
    add_rim(top[::-1], top[::-1])
    add_rim(right, right)
    add_rim(left[::-1], left[::-1])
    p = Part('shell', verts, faces, [mat] * len(faces))
    if weight_fn is not None:
        p.set_weights(weight_fn, tag)
    return p


def box_part(center, size, mat=ARMOR, rot_euler=(0, 0, 0), bevel=0.0, segments=1, weight_fn=None, tag=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    # scale
    for v in bm.verts:
        v.co.x *= size[0]; v.co.y *= size[1]; v.co.z *= size[2]
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segments, affect='EDGES',
                        profile=0.5, clamp_overlap=True)
    rot = Euler(rot_euler, 'XYZ').to_matrix().to_4x4()
    M = Matrix.Translation(Vector(center)) @ rot
    bmesh.ops.transform(bm, matrix=M, verts=list(bm.verts))
    bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
    bm.normal_update()
    if bm.calc_volume(signed=True) < 0:
        bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
    vmap = {v: i for i, v in enumerate(bm.verts)}
    verts = [v.co.copy() for v in bm.verts]
    faces = [tuple(vmap[v] for v in f.verts) for f in bm.faces]
    bm.free()
    p = Part('box', verts, faces, [mat] * len(faces))
    if weight_fn is not None:
        p.set_weights(weight_fn, tag)
    return p


def cylinder_part(p0, p1, r0, r1, segs=16, mat=ARMOR, weight_fn=None, tag=None, cap=True, rv_scale=1.0):
    p0 = Vector(p0); p1 = Vector(p1)
    p = loft_frames([p0, p1], [r0, r1], [r0 * rv_scale, r1 * rv_scale], segs, mat,
                    weight_fn=weight_fn, tag=tag, cap_start=cap, cap_end=cap)
    return p


def disc_part(center, normal, radius, segs=24, mat=WHITE, weight_fn=None, tag=None, thick=0.0):
    center = Vector(center); n = Vector(normal).normalized()
    ref = Vector((0, 0, 1)) if abs(n.z) < 0.9 else Vector((1, 0, 0))
    u = n.cross(ref).normalized()
    v = n.cross(u).normalized()
    verts = [center.copy()]
    for j in range(segs):
        a = 2 * math.pi * j / segs
        verts.append(center + u * (math.cos(a) * radius) + v * (math.sin(a) * radius))
    faces = []
    for j in range(segs):
        j2 = (j + 1) % segs
        # winding so normal faces n: check u x v =? n x u =? v = n x u; u x v = u x (n x u) = n(u.u) - u(u.n)=n
        faces.append((0, 1 + j, 1 + j2))
    # check orientation relative n
    p = Part('disc', verts, faces, [mat] * len(faces))
    # compute first face normal
    a, b, c = [p.verts[i] for i in p.faces[0]]
    fn = (b - a).cross(c - a)
    if fn.dot(n) < 0:
        p.faces = [tuple(reversed(f)) for f in p.faces]
    if weight_fn is not None:
        p.set_weights(weight_fn, tag)
    return p


def combine_parts(parts):
    """Concatenate parts into arrays for Blender mesh creation."""
    verts = []; faces = []; mats = []; weights = []; tags = []
    face_uvs = {}
    for p in parts:
        off = len(verts)
        verts.extend(p.verts)
        weights.extend(p.weights)
        tags.extend(p.tags)
        for fi, f in enumerate(p.faces):
            faces.append(tuple(i + off for i in f))
            mats.append(p.mats[fi])
            if fi in p.face_uvs:
                face_uvs[len(faces) - 1] = list(p.face_uvs[fi])
    return verts, faces, mats, weights, tags, face_uvs


def tile_uv_fn(tile_x, tile_y, x_range, z_range, margin=0.05):
    """Return a function from vertex world coords -> uv in atlas tile (2x2 tiles)."""
    tx = tile_x * 0.5; ty = tile_y * 0.5
    def f(co):
        u = tx + (0.5 * margin + (1 - 2 * margin) * 0.5 * ((co.x - x_range[0]) / (x_range[1] - x_range[0])))
        v = ty + (0.5 * margin + (1 - 2 * margin) * 0.5 * ((co.z - z_range[0]) / (z_range[1] - z_range[0])))
        return (min(max(u, tx + 0.01), tx + 0.49), min(max(v, ty + 0.01), ty + 0.49))
    return f


def apply_face_uvs(p, coords, tile_x, tile_y, x_range, z_range, margin=0.08):
    """Assign per-face UVs for a part using its vertex world coords mapped into an atlas tile."""
    fn = tile_uv_fn(tile_x, tile_y, x_range, z_range, margin)
    for fi, f in enumerate(p.faces):
        p.face_uvs[fi] = [fn(p.verts[i]) for i in f]
    return p
