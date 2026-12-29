"""Head: skull/face surface with eyelid and lip loops, eyeballs, mouth interior, teeth, tongue, ears, lashes.

The face is a constrained Delaunay triangulation in (azimuth, height) space with explicit concentric
loops around the eyes and the mouth, then mapped onto an analytic head surface.
"""
import math
from mathutils import Vector, Matrix
from mathutils.geometry import delaunay_2d_cdt

from mg_params import J, V, MAT, EYE_RADIUS
from mg_meshlib import Mesh, Rect, loft, fan_cap, ring_at, mix_weights, normalize_weights, smoothstep
from mg_body import torso_point, torso_weights, catmull, gauss, NECK_TOP_Z, UV_SKIN

SKIN, HAIR, EYES, MOUTH = MAT["M_Skin"], MAT["M_Hair"], MAT["M_Eyes"], MAT["M_Mouth"]

Z0 = NECK_TOP_Z
Z_TOP = 1.774
CROWN = 1.792
R_FACE = 0.085          # nominal radius used for the 2D layout

# ---------------------------------------------------------------- head surface
HEAD = [
    # z,      W,      F,      B,      cy,     eF,   eB
    (1.506, 0.0600, 0.0470, 0.0560, 0.0220, 2.0, 2.0),
    (1.530, 0.0520, 0.0445, 0.0500, 0.0205, 2.0, 2.0),
    (1.552, 0.0505, 0.0470, 0.0495, 0.0185, 2.0, 2.0),
    (1.562, 0.0465, 0.0610, 0.0500, 0.0170, 1.9, 2.0),
    (1.570, 0.0445, 0.0835, 0.0510, 0.0150, 1.75, 2.0),
    (1.580, 0.0500, 0.0888, 0.0545, 0.0135, 1.75, 2.0),
    (1.592, 0.0580, 0.0878, 0.0620, 0.0125, 1.85, 2.0),
    (1.606, 0.0645, 0.0882, 0.0700, 0.0120, 1.95, 2.0),
    (1.625, 0.0700, 0.0893, 0.0810, 0.0118, 2.05, 2.05),
    (1.646, 0.0735, 0.0880, 0.0915, 0.0118, 2.15, 2.1),
    (1.668, 0.0748, 0.0855, 0.0990, 0.0120, 2.3, 2.15),
    (1.690, 0.0758, 0.0915, 0.1020, 0.0120, 2.3, 2.2),
    (1.715, 0.0765, 0.0915, 0.1015, 0.0122, 2.2, 2.2),
    (1.740, 0.0732, 0.0855, 0.0940, 0.0125, 2.15, 2.15),
    (1.760, 0.0640, 0.0720, 0.0805, 0.0128, 2.1, 2.1),
    (1.774, 0.0505, 0.0555, 0.0630, 0.0130, 2.05, 2.05),
    (1.784, 0.0345, 0.0370, 0.0430, 0.0130, 2.0, 2.0),
    (1.790, 0.0180, 0.0190, 0.0230, 0.0130, 2.0, 2.0),
]
EYE_CX, EYE_CY, EYE_CZ = J["eye"].x, J["eye"].y, J["eye"].z
MOUTH_Z = 1.6035
LID_UP = 0.0044          # palpebral fissure: upper / lower half height
LID_LO = 0.0044
MOUTH_HW = 0.0243


def bump(x, z, cx, cz, sx, sz, amp):
    return amp * math.exp(-((x - cx) / sx) ** 2 - ((z - cz) / sz) ** 2)


def face_features(x, z):
    """Displacement toward the front (metres) as a function of frontal coordinates."""
    d = 0.0
    ax = abs(x)
    # eye sockets
    d += bump(ax, z, EYE_CX + 0.001, EYE_CZ + 0.0008, 0.0180, 0.0128, -0.0092)
    # brow ridge
    d += 0.0035 * gauss(z - 1.690, 0.0085) * (1 - smoothstep(0.045, 0.062, ax))
    d += bump(x, z, 0.0, 1.683, 0.012, 0.008, -0.002)
    # nose: bridge and tip
    pts = [(1.700, 0.000), (1.682, 0.0015), (1.668, 0.0065), (1.655, 0.0125), (1.645, 0.0185),
           (1.638, 0.0215), (1.632, 0.0165), (1.627, 0.0045), (1.622, 0.0)]
    h = 0.0
    for (za, ha), (zb, hb) in zip(pts, pts[1:]):
        if zb <= z <= za:
            t = (za - z) / (za - zb)
            h = ha + (hb - ha) * t
    sx = 0.0062 + 0.0036 * smoothstep(1.668, 1.638, z)
    d += h * math.exp(-(x / sx) ** 2)
    d += bump(ax, z, 0.0112, 1.6345, 0.0058, 0.0052, 0.0085)      # nostril wings
    d += bump(ax, z, 0.0058, 1.6272, 0.0028, 0.0022, -0.0045)     # nostrils
    d += bump(x, z, 0.0, 1.639, 0.006, 0.005, 0.003)              # tip
    # cheekbones / cheek hollow / nasolabial
    d += bump(ax, z, 0.050, 1.646, 0.018, 0.013, 0.0038)
    d += bump(ax, z, 0.040, 1.608, 0.016, 0.014, -0.0022)
    d += bump(ax, z, 0.026, 1.618, 0.0045, 0.012, -0.0014)
    # philtrum
    d += bump(x, z, 0.0, 1.6165, 0.0028, 0.006, -0.0016)
    d += bump(ax, z, 0.0048, 1.6165, 0.0024, 0.006, 0.0009)
    # muzzle area around the mouth, chin, mentolabial groove
    d += bump(x, z, 0.0, 1.605, 0.024, 0.015, 0.0030)
    d += bump(x, z, 0.0, 1.5885, 0.019, 0.0042, -0.0040)
    d += bump(x, z, 0.0, 1.5775, 0.017, 0.0090, 0.0038)
    # temples
    d += bump(ax, z, 0.070, 1.695, 0.012, 0.018, -0.0025)
    return d


def head_params(z):
    return [catmull(HEAD, z, c) for c in range(1, 7)]


def head_point(theta, z, features=True):
    W, F, B, cy, eF, eB = head_params(z)
    s, c = math.sin(theta), math.cos(theta)
    e = eF if c > 0 else eB
    D = F if c > 0 else B
    x = math.copysign(abs(s) ** (2 / e), s) * W
    y = -math.copysign(abs(c) ** (2 / e), c) * D
    p = Vector((x, cy + y, z))
    if features and c > 0:
        fr = smoothstep(0.0, 0.45, c)
        p.y -= face_features(x, z) * fr
        p.y = keep_over_eye(p.x, p.z, p.y)
    return p


def keep_over_eye(x, z, y, margin=0.0020):
    """Skin around the eye never sinks into the eyeball: the lids wrap the globe."""
    R = EYE_RADIUS + margin
    d = math.hypot(abs(x) - EYE_CX, z - EYE_CZ)
    if d >= R * 1.12:
        return y
    limit = EYE_CY - math.sqrt(max(0.0, R * R - min(d, R) ** 2))
    k = 0.0016
    h = max(0.0, min(1.0, 0.5 + 0.5 * (limit - y) / k))
    soft = limit * (1 - h) + y * h - k * h * (1 - h)
    fade = smoothstep(R * 1.12, R * 0.80, d)
    return y * (1 - fade) + min(y, soft) * fade


def theta_of_x(x, z):
    W, F, B, cy, eF, eB = head_params(z)
    s = min(0.999, (abs(x) / W) ** (eF / 2))
    return math.copysign(math.asin(s), x)


def face_point(x, z):
    """Point on the head surface at frontal coordinates (x, z)."""
    p = head_point(theta_of_x(x, z), z)
    p.x = x
    return p


def surface_normal(theta, z):
    du = head_point(theta + 0.02, z) - head_point(theta - 0.02, z)
    dv = head_point(theta, z + 0.001) - head_point(theta, z - 0.001)
    n = du.cross(dv)
    return n.normalized()


def uv2d(theta, z):
    return (theta * R_FACE, z)


def head_uv(theta, z):
    """Cylindrical unwrap with extra resolution for the face."""
    a = theta / math.pi
    k = 0.45
    if abs(a) <= k:
        u = 0.5 + (a / k) * 0.33
    else:
        u = 0.5 + math.copysign(0.33 + (abs(a) - k) / (1 - k) * 0.17, a)
    tbl = [(Z0, 0.0), (1.562, 0.11), (1.70, 0.74), (1.745, 0.855), (1.792, 1.0)]
    v = 0.0
    for (za, va), (zb, vb) in zip(tbl, tbl[1:]):
        if za <= z <= zb:
            v = va + (vb - va) * (z - za) / (zb - za)
    if z > tbl[-1][0]:
        v = 1.0
    return UV_SKIN["head"].at(u, v)


# ---------------------------------------------------------------- jaw / neck weights
def jaw_amount(p):
    """0..1 influence of the jaw bone for a surface point."""
    y, z, x = p.y, p.z, abs(p.x)
    zb = 1.6030 + max(0.0, y + 0.055) * 0.40 + smoothstep(0.022, 0.060, x) * 0.008
    w = smoothstep(zb + 0.011, zb - 0.013, z)
    w *= smoothstep(0.026, -0.004, y)
    front = smoothstep(-0.058, -0.074, y)
    low = smoothstep(1.548, 1.574, z)
    w *= front + (1 - front) * low
    w *= smoothstep(1.540, 1.562, z)
    return w


def head_weights(p, jaw=None):
    if p.z < 1.520:
        base = torso_weights(p)
    else:
        lift = 0.18 * max(0.0, p.y - 0.012)
        k = smoothstep(1.548, 1.596, p.z + lift)
        base = mix_weights({"neck_01": 1.0}, {"head": 1.0}, k)
        if p.z < 1.548:
            base = mix_weights(torso_weights(p), base, smoothstep(1.520, 1.548, p.z))
    j = jaw_amount(p) if jaw is None else jaw
    if j > 0:
        base = mix_weights(base, {"jaw": 1.0}, j)
    return normalize_weights(base)


# ---------------------------------------------------------------- eyelids
def eye_outline(side, alpha):
    """Frontal (x,z) of the lid margin; alpha 0 = outer corner, pi/2 = upper middle, pi = inner corner."""
    sg = 1 if side == "l" else -1
    a_half = 0.01290
    c, s = math.cos(alpha), math.sin(alpha)
    x = EYE_CX + 0.0002 + a_half * math.copysign(abs(c) ** 0.92, c)
    tilt = 0.00135 * c
    if s >= 0:
        z = EYE_CZ + LID_UP * s ** 0.85 * (1.0 + 0.10 * c)
    else:
        z = EYE_CZ - LID_LO * (-s) ** 0.85 * (1.0 - 0.06 * c)
    return sg * x, z + tilt - 0.0002


def on_eye_sphere(side, x, z, radius):
    sg = 1 if side == "l" else -1
    E = Vector((sg * EYE_CX, EYE_CY, EYE_CZ))
    dx, dz = x - E.x, z - E.z
    d2 = dx * dx + dz * dz
    if d2 > (radius * 0.985) ** 2:
        k = radius * 0.985 / math.sqrt(d2)
        dx *= k
        dz *= k
        d2 = dx * dx + dz * dz
    return Vector((x, E.y - math.sqrt(radius * radius - d2), z))


# ring definitions: (index, 2D offset from margin upper, lower, sphere radius offset, surface blend)
LID_RINGS = [
    (0, 0.0000, 0.0000, 0.0009, 0.0),
    (1, 0.0017, 0.0015, 0.0022, 0.05),
    (2, 0.0042, 0.0034, 0.0026, 0.45),
    (3, 0.0080, 0.0070, 0.0030, 1.0),
    (4, 0.0124, 0.0112, 0.0032, 1.0),
]


def lid_point(side, alpha, ring):
    sg = 1 if side == "l" else -1
    k, off_u, off_l, rad, blend = ring
    mx_, mz_ = eye_outline(side, alpha)
    c, s = math.cos(alpha), math.sin(alpha)
    off = off_u if s >= 0 else off_l
    if abs(s) < 0.35:
        t = abs(s) / 0.35
        off = (off_u + off_l) * 0.5 * (1 - t) + off * t
    # outward direction in the frontal plane (normal of the almond)
    dx, dz = c / 0.0129, s / (LID_UP if s >= 0 else LID_LO)
    L = math.hypot(dx, dz) or 1.0
    dx, dz = dx / L, dz / L
    x = mx_ + sg * dx * off
    z = mz_ + dz * off
    sph = on_eye_sphere(side, x, z, EYE_RADIUS + rad)
    surf = face_point(x, z)
    if blend >= 1.0:
        p = surf
    else:
        p = sph.lerp(surf, blend)
        if blend > 0.3:
            p.y = min(p.y, sph.y)
    if k == 2 and s > 0.25:
        p.y += 0.0012 * smoothstep(0.25, 0.8, s)         # upper lid crease
    return p, (x, z)


# ---------------------------------------------------------------- lips
def lip_line_z(s):
    a = abs(s)
    return MOUTH_Z + 0.0011 * a ** 2.2 - 0.00045 * math.exp(-(s / 0.18) ** 2)


def cupid(s):
    a = abs(s)
    return math.exp(-((a - 0.24) / 0.15) ** 2) - 0.45 * math.exp(-(s / 0.11) ** 2)


# ring -> (protrusion upper, protrusion lower, dz upper, dz lower, corner extension)
LIP_RINGS = {
    0: (0.0028, 0.0024, -0.00036, 0.00036, 0.0000),     # contact line (edges overlap: sealed lips)
    1: (0.0042, 0.0046, 0.0036, -0.0045, 0.0012),       # fullest part
    2: (0.0017, 0.0018, 0.0071, -0.0088, 0.0026),       # vermilion border
    3: (0.0000, 0.0000, 0.0112, -0.0128, 0.0052),       # skin ring
}


def lip_point(x, s, ring, upper):
    """s in [-1,1] along the mouth, returns 3D point and 2D layout position."""
    pu, pl, du, dl, ext = LIP_RINGS[ring]
    xx = math.copysign(abs(s) * (MOUTH_HW + ext), s)
    taper = max(0.0, 1 - s * s)
    zl = lip_line_z(s)
    if upper:
        dz = du
        if ring == 1:
            dz = du * taper ** 0.62 * (1 + 0.10 * cupid(s))
        elif ring == 2:
            dz = du * taper ** 0.55 * (1 + 0.17 * cupid(s))
        elif ring == 3:
            dz = du * (0.35 + 0.65 * taper ** 0.5)
        prot = pu * taper ** 0.45
    else:
        dz = dl
        if ring == 1:
            dz = dl * taper ** 0.58
        elif ring == 2:
            dz = dl * taper ** 0.52
        elif ring == 3:
            dz = dl * (0.35 + 0.65 * taper ** 0.5)
        prot = pl * taper ** 0.45
    if ring == 0:
        dz = du if upper else dl
        if abs(s) > 0.999:
            dz = 0.0
    z = zl + dz
    base = face_point(xx, z)
    base.y -= prot
    return base, (xx, z)


def lip_profile_fix(p, ring, s):
    """Tuck the contact line a little. A deeper groove is shaded dark and closed lips then read as parted."""
    if ring == 0:
        p.y += 0.0008 * (1 - s * s) ** 0.5
    return p


# ---------------------------------------------------------------- face topology (CDT)
def build_face(M, cfg, neck_ring):
    hs = cfg["head_scale"]
    eye_seg = {0: 26, 1: 18, 2: 10}
    lod = 0 if hs >= 1.0 else (1 if hs >= 0.6 else 2)
    ne = eye_seg[lod]
    nm = {0: 15, 1: 10, 2: 6}[lod]                 # segments per lip half
    lid_rings = LID_RINGS if lod == 0 else (LID_RINGS[:4] if lod == 1 else [LID_RINGS[0], LID_RINGS[1], LID_RINGS[3]])
    lip_rings = [0, 1, 2, 3] if lod < 2 else [0, 1, 2]

    pts2d = []          # layout coordinates
    pts3d = []          # target 3D (or None -> surface)
    info = []           # vertex tags
    edges = []
    holes = []

    def add(u2, p3=None, **tag):
        pts2d.append(Vector(u2))
        pts3d.append(p3)
        info.append(tag)
        return len(pts2d) - 1

    def loop_edges(ids, closed=True):
        for i in range(len(ids) - (0 if closed else 1)):
            edges.append((ids[i], ids[(i + 1) % len(ids)]))

    def layout(x, z):
        return uv2d(theta_of_x(x, z), z)

    keepout = []        # (u, z, radius) used to thin the filler points

    # ---- eyes
    eye_loops = {}
    for side in ("l", "r"):
        loops = []
        for ring in lid_rings:
            ids = []
            for i in range(ne):
                alpha = 2 * math.pi * i / ne
                p, (x, z) = lid_point(side, alpha, ring)
                ids.append(add(layout(x, z), p, lid=side, ring=ring[0], alpha=alpha))
            loops.append(ids)
            loop_edges(ids)
        eye_loops[side] = loops
        holes.append([pts2d[i] for i in loops[0]])
    # ---- mouth
    mouth_loops = []
    for ring in lip_rings:
        ids = []
        # upper lip from right corner (-1) to left corner (+1), then lower back
        for i in range(nm + 1):
            s = -1 + 2 * i / nm
            s = math.copysign(abs(s) ** 0.9, s)
            p, (x, z) = lip_point(0, s, ring, True)
            p = lip_profile_fix(p, ring, s)
            corner = i == 0 or i == nm
            if corner and ring == 0:
                p, (x, z) = lip_point(0, s, ring, True)
                p.y += 0.0012
            ids.append(add(layout(x, z), p, lip=ring, s=s, upper=True, corner=corner))
        for i in range(nm - 1, 0, -1):
            s = -1 + 2 * i / nm
            s = math.copysign(abs(s) ** 0.9, s)
            p, (x, z) = lip_point(0, s, ring, False)
            p = lip_profile_fix(p, ring, s)
            if ring == 0:
                z -= 0.0005        # separate in the layout; 3D stays coincident
            ids.append(add(layout(x, z), p, lip=ring, s=s, upper=False, corner=False))
        if ring == 0:
            for k, i in enumerate(ids):
                if info[i]["upper"] and not info[i]["corner"]:
                    pts2d[i].y += 0.0005
        mouth_loops.append(ids)
        loop_edges(ids)
    holes.append([pts2d[i] for i in mouth_loops[0]])

    def inside(poly, p):
        n, c = len(poly), False
        for i in range(n):
            a, b = poly[i], poly[(i + 1) % n]
            if (a.y > p.y) != (b.y > p.y):
                if p.x < (b.x - a.x) * (p.y - a.y) / (b.y - a.y) + a.x:
                    c = not c
        return c

    outer_polys = []
    for side in ("l", "r"):
        outer_polys.append([pts2d[i] for i in eye_loops[side][-1]])
    outer_polys.append([pts2d[i] for i in mouth_loops[-1]])

    def free(u2, r):
        p = Vector(u2)
        for poly in outer_polys:
            if inside(poly, p):
                return False
        for q in pts2d:
            if (q - p).length < r:
                return False
        return True

    # ---- nose and brow features (kept as explicit points)
    step = {0: 0.0058, 1: 0.0092, 2: 0.0170}[lod]
    nose_cols = [(0.0, [1.678, 1.668, 1.658, 1.650, 1.6435, 1.638, 1.632, 1.6265]),
                 (0.0058, [1.670, 1.656, 1.646, 1.6385, 1.632, 1.6272]),
                 (0.0112, [1.652, 1.642, 1.6345, 1.628]),
                 (0.0165, [1.638, 1.630])]
    if lod == 2:
        nose_cols = [(0.0, [1.670, 1.650, 1.638, 1.627]), (0.0112, [1.635, 1.628])]
    for x, zs in nose_cols:
        xs = [x] if x == 0 else [x, -x]
        for xx in xs:
            prev = None
            for z in zs:
                if not free(layout(xx, z), 0.0030):
                    continue
                i = add(layout(xx, z))
                if prev is not None and x == 0:
                    edges.append((prev, i))
                prev = i
    bn = {0: 9, 1: 7, 2: 4}[lod]
    for sg in (1, -1):
        for zo, arch in ((1.6865, 0.0030), (1.6950, 0.0035)):
            ids = []
            for i in range(bn):
                t = i / (bn - 1)
                x = sg * (0.0105 + 0.047 * t)
                z = zo + arch * math.sin(math.pi * min(1.0, t * 0.82)) - 0.002 * max(0, t - 0.8) / 0.2
                if not free(layout(x, z), 0.0022):
                    continue
                ids.append(add(layout(x, z), brow="l" if sg > 0 else "r"))
            loop_edges(ids, closed=False)
    # ---- neck boundary (bottom), crown boundary (top), back seam
    nn = len(neck_ring)
    neck_ids = []
    for j in range(nn + 1):
        phi = -math.pi + 2 * math.pi * j / nn
        k = int(round((phi % (2 * math.pi)) / (2 * math.pi) * nn)) % nn
        p3 = neck_ring[k]
        neck_ids.append(add((phi * R_FACE, Z0), p3, neck=k))
    loop_edges(neck_ids, closed=False)
    ntop = {0: 24, 1: 16, 2: 12}[lod]
    top_ids = []
    for j in range(ntop + 1):
        th = -math.pi + 2 * math.pi * j / ntop
        top_ids.append(add((th * R_FACE, Z_TOP), crown=j % ntop))
    loop_edges(top_ids, closed=False)
    dz = {0: 0.0105, 1: 0.0165, 2: 0.027}[lod]
    nz = int((Z_TOP - Z0) / dz)
    seam_z = [Z0 + (Z_TOP - Z0) * i / nz for i in range(1, nz)]
    seam_l, seam_r = [], []
    for z in seam_z:
        seam_l.append(add((-math.pi * R_FACE, z), seam=-1))
        seam_r.append(add((math.pi * R_FACE, z), seam=1))
    loop_edges([neck_ids[0]] + seam_l + [top_ids[0]], closed=False)
    loop_edges([neck_ids[-1]] + seam_r + [top_ids[-1]], closed=False)
    # ---- filler points
    umax = math.pi * R_FACE
    rows = seam_z
    for ri, z in enumerate(rows):
        u = -umax
        fine = 1.560 <= z <= 1.735
        # symmetric filler: generate the +x half and mirror
        cand = []
        uu = 0.0
        stagger = (ri % 2) * 0.5
        while uu < umax - 0.004:
            th = uu / R_FACE
            h = step if (abs(th) < 1.15 and fine) else step * 1.9
            cand.append(uu)
            uu += h
        for uu in cand:
            for sgn in ((1,) if uu == 0.0 else (1, -1)):
                p2 = (sgn * uu, z)
                th = sgn * uu / R_FACE
                h = step if (abs(th) < 1.15 and fine) else step * 1.9
                if free(p2, h * 0.55):
                    add(p2)
    if lod < 2:
        # denser rows on the face between the coarse rows
        zs = 1.566
        r = 0
        while zs < 1.732:
            uu = (r % 2) * step * 0.5
            while uu < 0.092:
                for sgn in ((1,) if uu == 0.0 else (1, -1)):
                    p2 = (sgn * uu, zs)
                    if free(p2, step * 0.62):
                        add(p2)
                uu += step
            zs += step * 0.9
            r += 1

    res = delaunay_2d_cdt([p.copy() for p in pts2d], edges, [], 0, 1e-7)
    verts2d, _, tris, orig_v, _, _ = res
    remap = []
    for i, ov in enumerate(orig_v):
        remap.append(ov[0] if ov else None)
    if any(r is None for r in remap):
        raise RuntimeError("constraint intersection in face layout")
    constraint = set(frozenset(e) for e in edges)
    tri_list = []
    for t in tris:
        ids = [remap[i] for i in t]
        c = Vector((0.0, 0.0))
        for i in ids:
            c += pts2d[i]
        c /= 3
        if any(inside(h, c) for h in holes):
            continue
        a, b, cc = (pts2d[i] for i in ids)
        area = (b - a).cross(cc - a)
        if abs(area) < 1e-10:
            continue
        if area < 0:
            ids.reverse()
        tri_list.append(ids)

    # ---- map to 3D
    P = []
    for i in range(len(pts2d)):
        if pts3d[i] is not None:
            P.append(pts3d[i].copy())
        else:
            th = pts2d[i].x / R_FACE
            P.append(head_point(th, pts2d[i].y))
    # merge triangles into quads (never across constraint loops)
    faces = pair_quads(tri_list, P, constraint)

    # ---- add to mesh
    ids_map = {}

    def vid(i):
        if i not in ids_map:
            p = P[i]
            tag = dict(info[i])
            tag["region"] = "head"
            if "neck" in tag:
                w = torso_weights(p)
            elif "lip" in tag:
                corner = smoothstep(0.55, 1.0, abs(tag["s"]))
                if tag["upper"]:
                    j = 0.0 + 0.45 * corner
                    if tag["lip"] == 3:
                        j = max(j, jaw_amount(p) * corner)
                else:
                    j = 1.0 - 0.55 * corner
                    if tag["lip"] == 3:
                        j = j * 0.96
                w = head_weights(p, jaw=j)
            elif "lid" in tag:
                w = {"head": 1.0}
            else:
                w = head_weights(p)
            ids_map[i] = M.v(p, w, **tag)
        return ids_map[i]

    for f in faces:
        uv = []
        for i in f:
            th = pts2d[i].x / R_FACE
            uv.append(head_uv(th, pts2d[i].y))
        M.f([vid(i) for i in f], uv, SKIN, "head")

    smooth_face(M, ids_map, info, 4 if lod < 2 else 2)

    # ---- crown cap
    top = [vid(i) for i in top_ids[:-1]]
    prev = top
    for zc in ([1.784] if lod == 2 else [1.782, 1.788]):
        ring = []
        for j in range(ntop):
            th = -math.pi + 2 * math.pi * j / ntop
            p = head_point(th, zc)
            ring.append(M.v(p, {"head": 1.0}, region="head"))
        for j in range(ntop):
            j1 = (j + 1) % ntop
            z_prev = M.co[prev[0]].z
            tha = -math.pi + 2 * math.pi * j / ntop
            thb = -math.pi + 2 * math.pi * (j + 1) / ntop
            M.f([prev[j], prev[j1], ring[j1], ring[j]],
                [head_uv(tha, z_prev), head_uv(thb, z_prev), head_uv(thb, zc), head_uv(tha, zc)], SKIN, "head")
        prev = ring
    pole = M.v((0, head_params(CROWN - 0.002)[3], CROWN), {"head": 1.0}, region="head")
    for j in range(ntop):
        tha = -math.pi + 2 * math.pi * j / ntop
        thb = -math.pi + 2 * math.pi * (j + 1) / ntop
        M.f([prev[j], prev[(j + 1) % ntop], pole],
            [head_uv(tha, M.co[prev[0]].z), head_uv(thb, M.co[prev[0]].z), head_uv((tha + thb) / 2, CROWN)],
            SKIN, "head")

    eye_vid = {s: [[vid(i) for i in loop] for loop in eye_loops[s]] for s in eye_loops}
    mouth_vid = [[vid(i) for i in loop] for loop in mouth_loops]
    return dict(eyes=eye_vid, mouth=mouth_vid, lod=lod, nm=nm, ne=ne)


def smooth_face(M, ids_map, info, iterations):
    """Taubin smoothing of the skin between the feature loops (keeps volume, removes facets)."""
    head = set(ids_map.values())
    adj = {i: set() for i in head}
    for f in M.faces:
        for k in range(len(f)):
            a, b = f[k], f[(k + 1) % len(f)]
            if a in head and b in head:
                adj[a].add(b)
                adj[b].add(a)
    fixed = set()
    for i, vi in ids_map.items():
        t = info[i]
        if ("neck" in t or "crown" in t or "seam" in t or t.get("lip") in (0, 1, 2) or t.get("lid") is not None
                and t.get("ring", 9) <= 2):
            fixed.add(vi)
    move = [v for v in head if v not in fixed and adj[v]]
    for it in range(iterations * 2):
        lam = 0.55 if it % 2 == 0 else -0.57
        new = {}
        for v in move:
            avg = Vector((0, 0, 0))
            for u in adj[v]:
                avg += M.co[u]
            avg /= len(adj[v])
            new[v] = M.co[v] + (avg - M.co[v]) * lam
        for v, p in new.items():
            M.co[v] = p
    for v in move:
        p = M.co[v]
        if p.y < 0.0:
            p.y = keep_over_eye(p.x, p.z, p.y)


def pair_quads(tris, P, constraint):
    """Greedy conversion of triangle pairs into good quads."""
    edge_t = {}
    for ti, t in enumerate(tris):
        for k in range(3):
            e = frozenset((t[k], t[(k + 1) % 3]))
            edge_t.setdefault(e, []).append(ti)
    cands = []
    for e, ts in edge_t.items():
        if len(ts) != 2 or e in constraint:
            continue
        a, b = tris[ts[0]], tris[ts[1]]
        # quad order
        for k in range(3):
            if frozenset((a[k], a[(k + 1) % 3])) == e:
                q0, q1, q2 = a[(k + 2) % 3], a[k], a[(k + 1) % 3]
        opp = [v for v in b if v not in e][0]
        quad = [q0, q1, opp, q2]
        score = 0.0
        ok = True
        normals = []
        for k in range(4):
            u = P[quad[k - 1]] - P[quad[k]]
            v = P[quad[(k + 1) % 4]] - P[quad[k]]
            if u.length < 1e-6 or v.length < 1e-6:
                ok = False
                break
            ang = u.angle(v)
            score += abs(ang - math.pi / 2)
            normals.append(v.cross(u).normalized())
        if not ok or min(n.dot(normals[0]) for n in normals) < 0.35:
            continue
        if score < 2.4:
            cands.append((score, ts[0], ts[1], quad))
    cands.sort(key=lambda c: c[0])
    used = set()
    out = []
    for score, i, j, quad in cands:
        if i in used or j in used:
            continue
        used.add(i)
        used.add(j)
        out.append(quad)
    for i, t in enumerate(tris):
        if i not in used:
            out.append(list(t))
    return out


# ---------------------------------------------------------------- lid inner strips, lashes
def build_lid_extras(M, cfg, info):
    for side in ("l", "r"):
        sg = 1 if side == "l" else -1
        margin = info["eyes"][side][0]
        n = len(margin)
        E = Vector((sg * EYE_CX, EYE_CY, EYE_CZ))
        inner = []
        for i, vi in enumerate(margin):
            p = M.co[vi]
            q = E + (p - E).normalized() * (EYE_RADIUS - 0.0006)
            inner.append(M.v(q, {"head": 1.0}, region="head", lid=side, ring=-1, alpha=M.tags[vi]["alpha"]))
        for i in range(n):
            j = (i + 1) % n
            a, b = margin[i], margin[j]
            uv = [head_uv(theta_of_x(M.co[v].x, M.co[v].z), M.co[v].z) for v in (a, b)]
            idx = [b, a, inner[i], inner[j]]
            fuv = [uv[1], uv[0], (uv[0][0], uv[0][1] - 0.002), (uv[1][0], uv[1][1] - 0.002)]
            if sg > 0:
                idx.reverse()
                fuv.reverse()
            M.f(idx, fuv, SKIN, "head")
        # lashes: thin curved fins on the upper margin, short ones below
        if info["lod"] >= 2:
            continue
        rect = Rect(0.02, 0.008, 0.30, 0.048)                     # dark strip in the hair atlas
        for upper, length in ((True, 0.0040), (False, 0.0014)):
            base, tip = [], []
            ids = [vi for vi in margin if (math.sin(M.tags[vi]["alpha"]) >= -0.05) == upper or
                   abs(math.sin(M.tags[vi]["alpha"])) < 0.05]
            ids.sort(key=lambda vi: M.co[vi].x * sg)
            m = len(ids)
            for k, vi in enumerate(ids):
                p = M.co[vi]
                t = k / (m - 1)
                L = length * (0.35 + 0.65 * math.sin(math.pi * min(1.0, t * 0.85 + 0.08)))
                out = (p - E).normalized()
                up = Vector((sg * 0.35 * t, 0, 0.62 if upper else -0.55))
                tipv = p + (out * 0.55 + up * 0.55 + Vector((0, -0.45, 0))).normalized() * L
                tag = dict(M.tags[vi])
                tag["lash"] = True
                tag["region"] = "lash"
                base.append(M.v(p + out * 0.0004, {"head": 1.0}, **tag))
                tip.append(M.v(tipv, {"head": 1.0}, **tag))
            for k in range(m - 1):
                uv = [rect.at(k / (m - 1), 0), rect.at((k + 1) / (m - 1), 0),
                      rect.at((k + 1) / (m - 1), 1), rect.at(k / (m - 1), 1)]
                idx = [base[k], base[k + 1], tip[k + 1], tip[k]]
                if (sg > 0) != upper:
                    idx.reverse()
                    uv.reverse()
                M.f(idx, uv, HAIR, "lash", smooth=True)


# ---------------------------------------------------------------- eyeballs
def build_eyes(M, cfg):
    seg, rings = cfg["eye"]
    for side in ("l", "r"):
        sg = 1 if side == "l" else -1
        E = Vector((sg * EYE_CX, EYE_CY, EYE_CZ))
        rect = Rect(0.005, 0.005, 0.495, 0.495) if side == "l" else Rect(0.505, 0.005, 0.995, 0.495)
        bone = {"eye_" + side: 1.0}

        def pt(phi, t):
            # phi: angle from the forward pole
            r = EYE_RADIUS
            r += 0.00085 * math.exp(-(phi / 0.42) ** 2)          # cornea
            return E + Vector((math.sin(phi) * math.cos(t) * r, -math.cos(phi) * r, math.sin(phi) * math.sin(t) * r))

        def uv(phi, t):
            rr = 0.5 * min(1.0, phi / 1.75)
            return rect.at(0.5 + sg * rr * math.cos(t), 0.5 + rr * math.sin(t))

        phis = []
        for i in range(1, rings):
            a = i / rings
            phis.append(math.pi * (a ** 1.35))
        loops = [[M.v(pt(phi, 2 * math.pi * j / seg), bone, region="eye", side=side) for j in range(seg)]
                 for phi in phis]
        front = M.v(pt(0, 0), bone, region="eye", side=side)
        back = M.v(pt(math.pi, 0), bone, region="eye", side=side)
        for j in range(seg):
            j1 = (j + 1) % seg
            t0, t1 = 2 * math.pi * j / seg, 2 * math.pi * (j + 1) / seg
            M.f([front, loops[0][j], loops[0][j1]], [uv(0, t0), uv(phis[0], t0), uv(phis[0], t1)], EYES, "eye")
            for i in range(len(loops) - 1):
                M.f([loops[i][j], loops[i + 1][j], loops[i + 1][j1], loops[i][j1]],
                    [uv(phis[i], t0), uv(phis[i + 1], t0), uv(phis[i + 1], t1), uv(phis[i], t1)], EYES, "eye")
            M.f([back, loops[-1][j1], loops[-1][j]], [uv(math.pi, t0), uv(phis[-1], t1), uv(phis[-1], t0)],
                EYES, "eye")


# ---------------------------------------------------------------- mouth interior
def build_mouth(M, cfg, info):
    lod = info["lod"]
    contact = info["mouth"][0]
    n = len(contact)
    rect = Rect(0.005, 0.505, 0.495, 0.995)
    nm = info["nm"]
    # loop order: indices 0..nm upper (right->left), then lower (left->right)

    def is_upper(i):
        return M.tags[contact[i]]["upper"]

    def lw(i, depth):
        t = M.tags[contact[i]]
        c = smoothstep(0.55, 1.0, abs(t["s"]))
        j = 0.45 * c if t["upper"] else 1.0 - 0.55 * c
        return normalize_weights(mix_weights({"head": 1.0}, {"jaw": 1.0}, j))

    levels = [(0.0045, 1.00, 0.0006), (0.012, 1.14, 0.0085), (0.024, 1.18, 0.0150), (0.036, 0.90, 0.0125)]
    if lod >= 2:
        levels = [(0.006, 1.02, 0.002), (0.030, 0.95, 0.012)]
    loops = [list(contact)]
    center = Vector((0, M.co[contact[nm // 2]].y, MOUTH_Z))
    for li, (depth, wscale, open_h) in enumerate(levels):
        ring = []
        for i, vi in enumerate(contact):
            p = M.co[vi]
            s = M.tags[vi]["s"]
            up = M.tags[vi]["upper"]
            taper = max(0.0, 1 - s * s) ** 0.5
            corner = abs(s) > 0.999
            q = Vector((p.x * wscale, p.y + depth, p.z))
            h = open_h * taper
            if corner:
                q.z = MOUTH_Z + 0.001
                q.x = p.x * wscale * 0.93
            else:
                q.z += h if up else -h * 1.25
            ring.append(M.v(q, lw(i, depth), region="mouthbag", upper=up, s=s, depth=depth, corner=corner))
        loops.append(ring)
    for li in range(len(loops) - 1):
        for i in range(n):
            j = (i + 1) % n
            a, b, c, d = loops[li][i], loops[li][j], loops[li + 1][j], loops[li + 1][i]
            u0, u1 = i / n, (i + 1) / n
            v0, v1 = li / len(levels), (li + 1) / len(levels)
            # the face looks into the cavity
            M.f([b, a, d, c], [rect.at(u1, v0), rect.at(u0, v0), rect.at(u0, v1), rect.at(u1, v1)], MOUTH,
                "mouthbag")
    back = M.v(Vector((0, M.co[loops[-1][nm // 2]].y + 0.006, MOUTH_Z - 0.002)),
               {"head": 0.5, "jaw": 0.5}, region="mouthbag")
    last = loops[-1]
    for i in range(n):
        j = (i + 1) % n
        M.f([last[j], last[i], back], [rect.at((i + 1) / n, 1.0), rect.at(i / n, 1.0), rect.at((i + 0.5) / n, 0.9)],
            MOUTH, "mouthbag")

    # ---- teeth: curved dental arches with individual crowns
    ntooth = {0: 14, 1: 12, 2: 8}[lod]
    sub = {0: 2, 1: 1, 2: 1}[lod]
    lip_y = M.co[contact[nm // 2]].y + 0.0024   # dental arches and tongue sit this far behind the sealed lips
    for upper in (True, False):
        bone = {"head": 1.0} if upper else {"jaw": 1.0}
        urect = Rect(0.505, 0.755, 0.995, 0.995) if upper else Rect(0.505, 0.505, 0.995, 0.745)
        cols = ntooth * sub
        front, back_, tipf, tipb = [], [], [], []
        for c in range(cols + 1):
            t = c / cols
            a = (t - 0.5) * 2.15
            x = 0.0232 * math.sin(a)
            y = lip_y + 0.0066 + 0.0205 * (1 - math.cos(a))
            tooth_phase = (c % sub) / sub if sub > 1 else 0.5
            gap = 0.0007 if (c % sub) == 0 else 0.0
            if upper:
                root_z, tip_z = MOUTH_Z + 0.0095, MOUTH_Z - 0.0022 + gap      # shows below the upper lip when open
            else:
                root_z, tip_z = MOUTH_Z - 0.0120, MOUTH_Z - 0.0025 - gap
                y += 0.0026
                x *= 0.95
            nrm = Vector((math.sin(a), -math.cos(a), 0))
            front.append(M.v(Vector((x, y, root_z)), bone, region="teeth", gum=1.0, upper=upper))
            tipf.append(M.v(Vector((x, y, tip_z)) + nrm * 0.0006, bone, region="teeth", gum=0.0, upper=upper))
            tipb.append(M.v(Vector((x, y, tip_z)) - nrm * 0.0028, bone, region="teeth", gum=0.0, upper=upper))
            back_.append(M.v(Vector((x, y, root_z)) - nrm * 0.0042, bone, region="teeth", gum=1.0, upper=upper))
        for c in range(cols):
            u0, u1 = c / cols, (c + 1) / cols
            rows = [(front, tipf, 1.0, 0.45), (tipf, tipb, 0.45, 0.25), (tipb, back_, 0.25, 0.0)]
            for a_, b_, va, vb in rows:
                idx = [a_[c], a_[c + 1], b_[c + 1], b_[c]]
                uv = [urect.at(u0, va), urect.at(u1, va), urect.at(u1, vb), urect.at(u0, vb)]
                if upper:
                    idx.reverse()
                    uv.reverse()
                M.f(idx, uv, MOUTH, "teeth", smooth=False)
        for c, flip in ((0, True), (cols, False)):
            idx = [front[c], tipf[c], tipb[c], back_[c]]
            uv = [urect.at(0.0, 0.0), urect.at(0.02, 0.0), urect.at(0.02, 0.1), urect.at(0.0, 0.1)]
            if flip == upper:
                idx.reverse()
                uv.reverse()
            M.f(idx, uv, MOUTH, "teeth", smooth=False)

    # ---- tongue
    seg = {0: 12, 1: 8, 2: 6}[lod]
    rows = {0: 9, 1: 6, 2: 4}[lod]
    trect = Rect(0.505, 0.005, 0.995, 0.495)
    y0, y1 = lip_y + 0.040, lip_y + 0.0105
    rings = []
    for i in range(rows):
        t = i / (rows - 1)
        y = y0 + (y1 - y0) * t
        w = 0.0165 * math.sin(math.pi * (0.18 + 0.74 * t)) ** 0.6 * (1 - 0.35 * t ** 3)
        h = 0.0055 * math.sin(math.pi * (0.2 + 0.7 * t)) ** 0.5 * (1 - 0.45 * t ** 2)
        zc = MOUTH_Z - 0.0115 + 0.0030 * t
        bone = normalize_weights(mix_weights({"jaw": 1.0}, {"tongue_01": 1.0}, smoothstep(0.25, 0.75, t)))
        ring = []
        for j in range(seg):
            a = 2 * math.pi * j / seg
            ca, sa = math.cos(a), math.sin(a)
            z = zc + sa * h * (1.0 if sa > 0 else 0.6)
            if sa > 0.6:
                z -= 0.0012 * math.exp(-(ca / 0.3) ** 2)           # median groove
            ring.append(M.v(Vector((ca * w, y, z)), bone, region="tongue", t=t))
        rings.append(ring)
    loft(M, rings, trect.sub(0, 0.1, 1, 0.9), MOUTH, "tongue")
    c0 = M.v(Vector((0, y0 + 0.002, M.co[rings[0][0]].z)), {"jaw": 1.0}, region="tongue", t=0.0)
    fan_cap(M, rings[0], c0, trect.sub(0.4, 0.0, 0.6, 0.1), MOUTH, "tongue", flip=True)
    c1 = M.v(Vector((0, y1 - 0.0028, MOUTH_Z - 0.0090)), {"tongue_01": 1.0}, region="tongue", t=1.0)
    fan_cap(M, rings[-1], c1, trect.sub(0.4, 0.9, 0.6, 1.0), MOUTH, "tongue")


# ---------------------------------------------------------------- ears
def build_ears(M, cfg):
    seg = {0: 20, 1: 12, 2: 8}
    lod = 0 if cfg["head_scale"] >= 1.0 else (1 if cfg["head_scale"] >= 0.6 else 2)
    n = seg[lod]
    for side in ("l", "r"):
        sg = 1 if side == "l" else -1
        rect = UV_SKIN["ear_l" if side == "l" else "ear_r"]
        base_x = head_point(math.pi / 2, 1.660).x
        c = Vector((sg * (base_x - 0.0035), 0.0225, 1.6565))
        out = Vector((sg * 0.97, 0.24, 0)).normalized()
        back = Vector((-sg * 0.24, 0.97, 0)).normalized()
        up = Vector((0, 0.18, 1)).normalized()

        def outline(a, k):
            # k: 0 outer rim .. 1 canal
            ca, sa = math.cos(a), math.sin(a)
            h = 0.0285 if sa > 0 else 0.0265
            w = 0.0150 * (1.0 if sa > -0.3 else 1.0 - 0.45 * min(1.0, (-sa - 0.3) / 0.7))
            return back * (ca * w * (1 - k) + 0.002 * k) + up * (sa * h * (1 - k) - 0.004 * k)

        layers = [(0.00, -0.0015), (0.00, 0.0085), (0.10, 0.0122), (0.24, 0.0098), (0.36, 0.0058),
                  (0.55, 0.0075), (0.80, 0.0042), (0.97, 0.0015)]
        if lod == 1:
            layers = [(0.00, -0.0015), (0.00, 0.0090), (0.14, 0.0118), (0.36, 0.0058), (0.62, 0.0072),
                      (0.97, 0.0018)]
        if lod == 2:
            layers = [(0.00, -0.0015), (0.02, 0.0105), (0.45, 0.0062), (0.95, 0.0022)]
        rings = []
        for k, d in layers:
            ring = []
            for j in range(n):
                a = 2 * math.pi * j / n
                off = outline(a, k)
                # ear stands away from the head more at the back
                lean = 0.45 * max(0.0, off.dot(back)) * (1 - k)
                ring.append(M.v(c + off + out * (d + lean * 0.5), {"head": 1.0}, region="ear"))
            rings.append(ring)
        if sg < 0:
            rings = [r[::-1] for r in rings]
        loft(M, rings, rect, SKIN, "ear", vfracs=[i / (len(layers) - 1) * 0.85 for i in range(len(layers))])
        cap = M.v(c + up * -0.004 + back * 0.002 + out * 0.0012, {"head": 1.0}, region="ear")
        fan_cap(M, rings[-1], cap, rect.sub(0.4, 0.86, 0.6, 1.0), SKIN, "ear")


def build_head(M, cfg, neck_ring):
    info = build_face(M, cfg, neck_ring)
    build_lid_extras(M, cfg, info)
    build_eyes(M, cfg)
    build_mouth(M, cfg, info)
    build_ears(M, cfg)
    return info
