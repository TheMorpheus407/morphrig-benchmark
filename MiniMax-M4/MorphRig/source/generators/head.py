"""Head: face with eyelids, mouth cavity, teeth, tongue, eyeballs, ears, hair.

Conventions (see skeleton_def): metres, Z up, the character faces -Y and the
character's LEFT side is +X.

The face is an (azimuth, height) grid.  The mouth seam row is duplicated into
an upper and a lower lip edge that touch at rest, and both edges continue
into a closed oral cavity.  The eye openings are holes in the grid that are
bridged by an eyelid rim riding on the eyeball sphere, so the lid bones can
slide the lids over the eye without the eyeball poking through.

The eyeball UV layout is published in EYE_UV so the texture painter can place
the iris and the pupil without guessing.
"""
import math
import numpy as np
import skeleton_def as S
from meshlib import (loft, bridge, frame_ring, norm, lerp, smoothstep, blend_w, add_w,
                     normalize_weights, interp_table)
import uvatlas as A

# ---------------------------------------------------------------------------
# published constants (the texture painter and the rig rely on these)
# ---------------------------------------------------------------------------
EYE_C = np.array(S.EYE_C)          # eyeball centre (also the eye bone head)
EYE_R = S.EYE_R                    # eyeball radius (m)
RIM_R = EYE_R + 0.0008             # the lid margin rides 0.8 mm outside the sphere

#: Layout of the "eyeball" rectangle of the Eyes atlas.
#:
#: The rectangle is an azimuthal-equidistant (polar) map around the gaze axis:
#: "uv_radius = arc_radius_from_the_gaze_pole / polar_span_m * 0.5" and the
#: azimuth is the angle around the gaze axis.  "iris_center_uv" is the centre
#: of the iris (the gaze pole) and "iris_radius_uv" / "pupil_radius_uv" are
#: radii in the same 0..1 rectangle units, so the iris diameter is 50% of the
#: rectangle width.  Both eyeballs share the rectangle: the right eye is the
#: mirror image of the left one.
EYE_UV = {
    "iris_center_uv": (0.5, 0.5),
    "iris_radius_uv": 0.25,
    "pupil_radius_uv": 0.09,
    "polar_span_m": 0.0120,
    "sphere_radius_m": EYE_R,
    "gaze_axis": (0.0, -1.0, 0.0),
    "rect": "Eyes/eyeball",
    "note": ("polar map around the gaze axis; uv_radius = arc/polar_span_m*0.5; "
             "both eyeballs share the rect (the right eye mirrors the left)"),
}

# ---------------------------------------------------------------------------
# eye opening (almond) and lid closure
# ---------------------------------------------------------------------------
EYE_AP_HALF_W = 0.0140        # half width of the opening -> 28 mm across
EYE_AP_AU = 16.9              # deg, upper margin angle at the centre
EYE_AP_AL = 20.6              # deg, lower margin angle at the centre
EYE_AP_SHAPE = 0.55           # almond exponent (0 at the canthi, 1 at the centre)
EYE_BLINK_DEG = 39.5          # eyelid_upper rotation about +X that closes the eye
EYE_BLINK_LOW_DEG = -2.0      # eyelid_lower rotation about +X (the lid rises)

# lid blend weights: the margin follows the lid bone, the socket rim only
# partly, and the face around the eye takes the rest of the travel.
LID_MARGIN_W = 1.00
LID_RING_W = (0.86, 0.68)
LID_RIM_W = 0.52

# ---------------------------------------------------------------------------
# head profile: z, cy, a (half width), bf (front depth), bb (back depth), exp
# ---------------------------------------------------------------------------
HEAD_PROFILE = [
    (1.470, 0.020, 0.0560, 0.0550, 0.0600, 2.00),
    (1.492, 0.017, 0.0572, 0.0585, 0.0610, 2.00),
    (1.512, 0.014, 0.0592, 0.0650, 0.0625, 2.00),
    (1.530, 0.011, 0.0618, 0.0745, 0.0640, 2.06),
    (1.548, 0.009, 0.0622, 0.0800, 0.0655, 2.16),
    (1.556, 0.0085, 0.0632, 0.0825, 0.06625, 2.20),
    (1.564, 0.008, 0.0642, 0.0850, 0.0670, 2.24),
    (1.570, 0.0075, 0.0650, 0.0860, 0.06775, 2.27),
    (1.576, 0.007, 0.0658, 0.0870, 0.0685, 2.30),
    (1.586, 0.006, 0.0672, 0.0882, 0.0700, 2.34),
    (1.596, 0.005, 0.0686, 0.0894, 0.0715, 2.38),
    (1.603, 0.005, 0.0692, 0.0900, 0.0722, 2.39),
    (1.610, 0.005, 0.0699, 0.0907, 0.0734, 2.40),
    (1.615, 0.005, 0.0705, 0.0914, 0.0741, 2.41),
    (1.6175, 0.005, 0.07075, 0.09130, 0.07445, 2.415),
    (1.620, 0.005, 0.0710, 0.09120, 0.0748, 2.42),
    (1.6225, 0.005, 0.07120, 0.09130, 0.07505, 2.420),
    (1.625, 0.005, 0.0714, 0.09140, 0.0753, 2.42),
    (1.630, 0.005, 0.0717, 0.0912, 0.0762, 2.43),
    (1.636, 0.005, 0.0720, 0.0904, 0.0769, 2.44),
    (1.644, 0.005, 0.0725, 0.0899, 0.0777, 2.42),
    (1.652, 0.005, 0.0733, 0.0902, 0.0786, 2.40),
    (1.660, 0.005, 0.0740, 0.0914, 0.0795, 2.36),
    (1.668, 0.005, 0.0750, 0.0926, 0.0806, 2.32),
    (1.676, 0.005, 0.0760, 0.0931, 0.0818, 2.30),
    (1.685, 0.005, 0.0770, 0.0935, 0.0830, 2.30),
    (1.694, 0.005, 0.0775, 0.0934, 0.0843, 2.30),
    (1.702, 0.005, 0.0778, 0.0930, 0.0854, 2.31),
    (1.710, 0.006, 0.0778, 0.0923, 0.0864, 2.33),
    (1.719, 0.006, 0.0776, 0.0916, 0.0872, 2.32),
    (1.729, 0.007, 0.0772, 0.0908, 0.0878, 2.28),
    (1.737, 0.008, 0.0760, 0.0898, 0.0885, 2.22),
    (1.750, 0.010, 0.0738, 0.0870, 0.0885, 2.14),
    (1.763, 0.012, 0.0705, 0.0825, 0.0870, 2.06),
    (1.776, 0.014, 0.0655, 0.0760, 0.0835, 2.00),
    (1.788, 0.016, 0.0575, 0.0665, 0.0765, 2.00),
    (1.797, 0.017, 0.0460, 0.0530, 0.0660, 2.00),
    (1.803, 0.018, 0.0300, 0.0350, 0.0500, 2.00),
]
ROWS = [r[0] for r in HEAD_PROFILE]
SEAM_Z = 1.620
SEAM_ROW = ROWS.index(SEAM_Z)
EYE_ROWS = (1.676, 1.685, 1.694)
EYE_ROW_IDX = tuple(ROWS.index(z) for z in EYE_ROWS)
# columns of the eye openings (the grid columns are 3 deg apart on the face)
EYE_COL_L = tuple(range(32, 42))          # theta =  9 .. 36 deg (left eye)
EYE_COL_R = tuple(range(17, 27))          # theta = -36 ..  -9 deg (right eye)


def head_columns():
    back_lo = [-168.0 + 12.0 * i for i in range(9)]
    front = [-60.0 + 3.0 * i for i in range(41)]
    back_hi = [72.0 + 12.0 * i for i in range(9)]
    return back_lo + front + back_hi


THETAS = head_columns()
NCOL = len(THETAS)


def col_index(theta):
    return min(range(NCOL), key=lambda j: abs(THETAS[j] - theta))


def gauss(x, s):
    return math.exp(-(x / s) ** 2)


def interp_rows(table, x):
    return float(interp_table(table, x)[0])


def _clamp01(v):
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def suv(isl, s, t):
    """A UV inside the island rectangle.

    The head grid wraps around the back of the skull, so the raw seam
    parameters of the last column run past 1; the atlas packer never allows
    that, so they are clamped here.
    """
    return isl.uv(_clamp01(s), _clamp01(t))

# ---------------------------------------------------------------------------
# face shaping
# ---------------------------------------------------------------------------
# nose: z -> forward projection (m) and half width (deg)
NOSE_FWD = [(1.714, 0.0000), (1.702, 0.0034), (1.690, 0.0078), (1.678, 0.0128),
             (1.666, 0.0172), (1.656, 0.0202), (1.6480, 0.0208), (1.6420, 0.0196),
             (1.6360, 0.0168), (1.6300, 0.0118), (1.6260, 0.0052), (1.6215, 0.0000)]
NOSE_WID = [(1.714, 4.4), (1.692, 4.8), (1.672, 5.8), (1.658, 7.0), (1.6480, 8.4),
             (1.6410, 9.2), (1.6340, 7.6), (1.6240, 5.2), (1.6150, 4.2)]


def feature_offsets(th, z):
    """(radial, forward) displacement of the face surface, metres."""
    a = abs(th)
    dr = 0.0
    dy = 0.0
    # ---- nose: bridge, tip and ball ------------------------------------
    fwd = interp_rows(NOSE_FWD, z)
    if fwd > 1e-5:
        wid = interp_rows(NOSE_WID, z)
        dy -= fwd * math.exp(-(a / wid) ** 2.2)
    # the alae, the nostril slits between them and the columella
    dr += 0.0084 * gauss(a - 8.4, 3.4) * gauss(z - 1.6395, 0.0050)
    dr -= 0.0038 * gauss(a - 4.2, 2.6) * gauss(z - 1.6385, 0.0032)
    dr += 0.0032 * gauss(a, 2.0) * gauss(z - 1.6352, 0.0040)
    dr += 0.0016 * gauss(a, 2.4) * gauss(z - 1.6455, 0.0042)   # the tip
    # ---- brow ridge ------------------------------------------------------
    dr += 0.0070 * gauss(z - 1.7105, 0.0082) * (1.0 - smoothstep(34.0, 64.0, a))
    dr += 0.0030 * gauss(z - 1.7015, 0.0055) * (1.0 - smoothstep(24.0, 50.0, a))
    dr -= 0.0026 * gauss(z - 1.7225, 0.0075) * (1.0 - smoothstep(28.0, 58.0, a))
    dr -= 0.0018 * gauss(z - 1.6955, 0.0045) * (1.0 - smoothstep(20.0, 46.0, a))
    # ---- eye sockets: a shallow shelf above the eye ----------------------
    dr -= 0.0016 * gauss(a - 20.0, 13.0) * gauss(z - 1.6985, 0.0090)
    # ---- cheekbones and the hollow under them ---------------------------
    dr += 0.0048 * gauss(a - 36.0, 13.0) * gauss(z - 1.6525, 0.0130)
    dr -= 0.0026 * gauss(a - 44.0, 13.0) * gauss(z - 1.6230, 0.0125)
    # ---- temples ---------------------------------------------------------
    dr -= 0.0030 * gauss(a - 60.0, 15.0) * gauss(z - 1.7010, 0.0190)
    # ---- lips ------------------------------------------------------------
    lipw = math.exp(-(a / 17.0) ** 2)
    bow = 1.0 - 0.45 * math.exp(-(a / 4.4) ** 2)          # Cupid's bow
    # the vermilion is one soft mass with a fine crease in the middle; the
    # Cupid's bow only dips the middle of the upper lip
    mass = 0.0090 * math.exp(-((z - 1.6188) / 0.0092) ** 2)
    mass *= 1.0 + 0.16 * (bow - 1.0) * math.exp(-((z - 1.6240) / 0.0040) ** 2)
    dr += mass * lipw
    dr -= 0.0026 * gauss(z - 1.6196, 0.0016) * lipw        # the mouth line
    dr -= 0.0012 * gauss(z - 1.6292, 0.0017) * lipw        # vermilion border
    dr -= 0.0012 * gauss(z - 1.6092, 0.0017) * lipw
    dr -= 0.0016 * gauss(a, 4.2) * gauss(z - 1.6330, 0.0046)     # philtrum
    dr -= 0.0050 * gauss(z - 1.6000, 0.0060) * math.exp(-(a / 19.0) ** 2)
    # ---- nasolabial fold --------------------------------------------------
    dr -= 0.0017 * gauss(a - 15.0, 6.0) * gauss(z - 1.6290, 0.0090)
    # ---- chin and jawline ------------------------------------------------
    dr += 0.0125 * gauss(z - 1.5820, 0.0090) * math.exp(-(a / 17.0) ** 2)
    dr -= 0.0028 * gauss(a - 26.0, 12.0) * gauss(z - 1.5940, 0.0090)
    dr += 0.0022 * gauss(a - 54.0, 13.0) * gauss(z - 1.6010, 0.0155)
    dr -= 0.0016 * gauss(a - 66.0, 13.0) * gauss(z - 1.5930, 0.0140)
    # ---- the hollow in front of the ear ---------------------------------
    dr -= 0.0016 * gauss(a - 74.0, 12.0) * gauss(z - 1.6700, 0.0180)
    return dr, dy


def head_point(th, z):
    cy, a, bf, bb, e = interp_table(HEAD_PROFILE, z)
    r = math.radians(th)
    s, c = math.sin(r), math.cos(r)
    p = 2.0 / e
    b = bf if c > 0 else bb
    x = a * math.copysign(abs(s) ** p, s)
    y = cy - b * math.copysign(abs(c) ** p, c)
    dr, dy = feature_offsets(th, z)
    if abs(dr) > 1e-9:
        rad = math.hypot(x, y - cy)
        if rad > 1e-6:
            x += dr * x / rad
            y += dr * (y - cy) / rad
    y += dy
    return np.array((x, y, z))


def _theta_for_x(x, z):
    """azimuth whose head surface point has this lateral position"""
    lo, hi = -89.0, 89.0
    for _ in range(38):
        mid = 0.5 * (lo + hi)
        if head_point(mid, z)[0] < x:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def surface_at(x, z):
    """(point, azimuth) of the head surface at a lateral position and height"""
    th = _theta_for_x(x, z)
    return head_point(th, z), th


def grid_surface_y(x, z, detail=1.0):
    """y of the *coarse* face grid at a lateral position.

    The mesh is a chord between the rows and columns that survive the LOD
    filter, so on the low detail levels it cuts the corner of the analytic
    surface.  Interior parts (the mouth cavity) have to be kept behind this
    chord, not behind the analytic surface.
    """
    rows = [ROWS[i] for i in grid_rows(detail)]
    if z <= rows[0]:
        z0 = z1 = rows[0]
    elif z >= rows[-1]:
        z0 = z1 = rows[-1]
    else:
        for a, b in zip(rows, rows[1:]):
            if a <= z <= b:
                z0, z1 = a, b
                break

    def row_y(zz):
        xs, ys = [], []
        for j in grid_cols(detail):
            if abs(THETAS[j]) > 60.0:
                continue
            p = head_point(THETAS[j], zz)
            xs.append(p[0])
            ys.append(p[1])
        if x <= xs[0]:
            return ys[0]
        if x >= xs[-1]:
            return ys[-1]
        for a, b, c, d in zip(xs, xs[1:], ys, ys[1:]):
            if a <= x <= b:
                return c + (d - c) * (x - a) / (b - a)
        return ys[-1]

    y0, y1 = row_y(z0), row_y(z1)
    if z1 == z0:
        return y0
    return y0 + (y1 - y0) * (z - z0) / (z1 - z0)


def face_weights(th, z):
    """weights for a face/neck surface vertex"""
    a = abs(th)
    s = "l" if th >= 0 else "r"
    w = {}
    nh = smoothstep(1.535, 1.575, z)
    w["head"] = nh
    w["neck_01"] = (1.0 - nh)
    if z < 1.50:
        w = blend_w(w, {"spine_03": 0.35, "neck_01": 0.65}, 1.0 - smoothstep(1.47, 1.50, z))
    # jaw: everything below the mouth line, rising toward the ear
    zt = 1.620 + 0.048 * smoothstep(15.0, 62.0, a)
    jw = (1.0 - smoothstep(zt - 0.008, zt + 0.008, z)) * (1.0 - smoothstep(58.0, 104.0, a))
    jw *= smoothstep(1.532, 1.560, z)
    if jw > 0:
        w = blend_w(w, {"jaw": 1.0}, jw)
    # lips
    lw = gauss(a, 14.0)
    up = 0.78 * gauss(z - 1.6255, 0.0062) * lw * (1.0 if z >= SEAM_Z else 0.0)
    lo = 0.72 * gauss(z - 1.6145, 0.0062) * lw * (1.0 if z < SEAM_Z else 0.0)
    if up > 0.01:
        w = blend_w(w, {"lip_upper": 1.0}, up)
    if lo > 0.01:
        w = blend_w(w, {"lip_lower": 1.0}, lo)
    # mouth corners
    cw = 0.85 * gauss(a - 19.0, 7.5) * gauss(z - 1.6205, 0.0075)
    if cw > 0.01:
        w = blend_w(w, {f"lip_corner_{s}": 1.0}, cw)
    # cheeks
    ck = 0.62 * gauss(a - 38.0, 15.0) * gauss(z - 1.6500, 0.0150)
    if ck > 0.01:
        w = blend_w(w, {f"cheek_{s}": 1.0}, ck)
    # brows
    for name, tb in (("brow_inner", 10.0), ("brow_mid", 23.0), ("brow_outer", 37.0)):
        bw = 0.80 * gauss(a - tb, 7.5) * gauss(z - 1.7100, 0.0090)
        if bw > 0.01:
            w = blend_w(w, {f"{name}_{s}": 1.0}, bw)
    return normalize_weights(w)


# ---------------------------------------------------------------------------
# vertex paint channels consumed by the texture painter
# ---------------------------------------------------------------------------
def face_paint(th, z):
    """lip / brow / lash / makeup / nostril / scalp / blush / mouth channels"""
    a = abs(th)
    p = {}
    lipw = math.exp(-(a / 19.0) ** 2)
    p["lip"] = min(1.0, 1.0 * lipw * (gauss(z - 1.6245, 0.0042) + 0.95 * gauss(z - 1.6150, 0.0048)))
    p["lip"] = max(p["lip"], 0.28 * lipw * (gauss(z - 1.6300, 0.0035) + gauss(z - 1.6090, 0.0035)))
    p["brow"] = min(1.0, 1.0 * gauss(z - 1.7100, 0.0075) *
                    (gauss(a - 12.0, 7.0) + 0.95 * gauss(a - 24.0, 8.0) + 0.8 * gauss(a - 36.0, 7.0)))
    p["makeup"] = min(1.0, 0.85 * gauss(z - 1.7000, 0.0095) * gauss(a - 22.0, 15.0))
    p["nostril"] = min(1.0, 1.0 * gauss(a - 4.2, 2.2) * gauss(z - 1.6388, 0.0030))
    p["blush"] = min(1.0, 0.9 * gauss(a - 33.0, 11.0) * gauss(z - 1.6440, 0.0120))
    p["mouth"] = 0.0
    return {k: float(v) for k, v in p.items() if v > 0.002}

# ---------------------------------------------------------------------------
# grid
# ---------------------------------------------------------------------------
def grid_rows(detail):
    if detail >= 0.75:
        keep = list(range(len(ROWS)))
    elif detail >= 0.4:
        keep = list(range(0, len(ROWS), 2))
    else:
        keep = list(range(0, len(ROWS), 3))
    for i in (SEAM_ROW,) + EYE_ROW_IDX:
        if i not in keep:
            keep.append(i)
    return sorted(set(keep))


def grid_cols(detail):
    if detail >= 0.75:
        keep = list(range(NCOL))
    elif detail >= 0.4:
        keep = list(range(0, NCOL, 2))
    else:
        keep = list(range(0, NCOL, 3))
    for j in EYE_COL_L + EYE_COL_R:
        if j not in keep:
            keep.append(j)
    return sorted(set(keep))


def build_head_grid(geo, isl, detail=1.0):
    """returns (upper_seam, lower_seam, index map, seam column indices)"""
    idx = {}
    rows = grid_rows(detail)
    cols = grid_cols(detail)
    seam_cols = [j for j in cols if abs(THETAS[j]) <= 21.0]
    seam_set = set(seam_cols)
    for i in rows:
        for j in cols:
            th = THETAS[j]
            z = ROWS[i]
            p = head_point(th, z)
            w = face_weights(th, z)
            paint = face_paint(th, z)
            if i == SEAM_ROW and j in seam_set and 0 < seam_cols.index(j) < len(seam_cols) - 1:
                wu = blend_w(w, {"lip_upper": 0.55, "head": 0.45}, 0.85)
                wl = blend_w(w, {"lip_lower": 0.55, "jaw": 0.45}, 0.85)
                idx[(i, j, "u")] = geo.vert(p, wu, paint)
                idx[(i, j, "l")] = geo.vert(p, wl, paint)
            else:
                idx[(i, j)] = geo.vert(p, w, paint)
    us, ls = [], []
    for k, j in enumerate(seam_cols):
        if k == 0 or k == len(seam_cols) - 1:
            us.append(idx[(SEAM_ROW, j)])
            ls.append(idx[(SEAM_ROW, j)])
        else:
            us.append(idx[(SEAM_ROW, j, "u")])
            ls.append(idx[(SEAM_ROW, j, "l")])
    # the eye openings
    r0, r1, r2 = EYE_ROW_IDX
    hole = set()
    for i in range(r0, r2):
        for cs in (EYE_COL_L, EYE_COL_R):
            for j in range(cs[0], cs[-1]):
                hole.add((i, j))
    for a in range(len(rows) - 1):
        i, i2 = rows[a], rows[a + 1]
        for b in range(len(cols)):
            j, j2 = cols[b], cols[(b + 1) % len(cols)]
            if (i, j) in hole:
                continue

            def v(ii, jj, lower):
                if ii == SEAM_ROW and jj in seam_set and 0 < seam_cols.index(jj) < len(seam_cols) - 1:
                    return idx[(ii, jj, "l" if lower else "u")]
                return idx[(ii, jj)]
            a_ = v(i, j, i2 == SEAM_ROW)
            b_ = v(i, j2, i2 == SEAM_ROW)
            c_ = v(i2, j2, i == SEAM_ROW)
            d_ = v(i2, j, i == SEAM_ROW)
            t0, t1 = THETAS[j], THETAS[j] + (THETAS[j2] - THETAS[j]) % 360.0
            if j2 == 0:
                t1 = 180.0
            u0, u1 = (t0 + 180.0) / 360.0, (t1 + 180.0) / 360.0
            v0, v1 = a / (len(rows) - 1), (a + 1) / (len(rows) - 1)
            isl.face((a_, b_, c_, d_), (suv(isl, u0, v0), suv(isl, u1, v0), suv(isl, u1, v1), suv(isl, u0, v1)))
    # crown pole
    top = np.array((0.0, 0.018, 1.806))
    ci = geo.vert(top, {"head": 1.0})
    i = rows[-1]
    for b in range(len(cols)):
        j, j2 = cols[b], cols[(b + 1) % len(cols)]
        a_, b_ = idx[(i, j)], idx[(i, j2)]
        u0 = (THETAS[j] + 180.0) / 360.0
        u1 = (THETAS[j2] + 180.0) / 360.0
        if u1 < u0:
            u1 += 1.0
        isl.face((a_, b_ if False else b_, ci), (suv(isl, u0, 1.0), suv(isl, u1, 1.0), suv(isl, (u0 + u1) * 0.5, 1.0)))
    isl.param_u = [THETAS[j] for j in cols] + [180.0]
    isl.param_v = [ROWS[i] for i in rows]
    return us, ls, idx, seam_cols


# ---------------------------------------------------------------------------
# eyes
# ---------------------------------------------------------------------------
def eye_shape(u):
    """almond factor: 0 at the canthi, 1 in the middle"""
    u = min(1.0, max(-1.0, u))
    return max(0.0, 1.0 - u * u) ** EYE_AP_SHAPE


def aperture_points(m):
    """closed loop of the eye opening: (x_local, phi_deg, is_upper)"""
    pts = []
    pts.append((-EYE_AP_HALF_W, 0.0, False))                  # inner canthus
    for i in range(1, m + 1):
        u = -1.0 + 2.0 * i / (m + 1)
        pts.append((EYE_AP_HALF_W * u, -EYE_AP_AL * eye_shape(u), False))
    pts.append((EYE_AP_HALF_W, 0.0, False))                   # outer canthus
    for i in range(1, m + 1):
        u = 1.0 - 2.0 * i / (m + 1)
        pts.append((EYE_AP_HALF_W * u, EYE_AP_AU * eye_shape(u), True))
    return pts


def eye_margin_point(side, x_local, phi_deg):
    """a point of the lid margin on the eyeball sphere"""
    sign = 1.0 if side == "l" else -1.0
    c = EYE_C * np.array((sign, 1.0, 1.0))
    phi = math.radians(phi_deg)
    rho = math.sqrt(max(1e-6, RIM_R ** 2 - x_local ** 2))
    return c + np.array((sign * x_local, -rho * math.cos(phi), rho * math.sin(phi)))


def build_eye(geo, isl_skin, isl_eye, side, idx, detail=1.0):
    sign = 1.0 if side == "l" else -1.0
    c = EYE_C * np.array((sign, 1.0, 1.0))
    r0, r1, r2 = EYE_ROW_IDX
    cols = list(EYE_COL_L) if side == "l" else list(reversed(EYE_COL_R))
    m = len(cols)
    # --- the boundary of the hole in the face grid ------------------------
    rim_loop = [idx[(r0, j)] for j in cols]
    rim_loop.append(idx[(r1, cols[-1])])
    rim_loop += [idx[(r2, j)] for j in reversed(cols)]
    rim_loop.append(idx[(r1, cols[0])])
    n = len(rim_loop)
    # --- the opening ------------------------------------------------------
    ap = aperture_points(m)
    if len(ap) != n:
        raise RuntimeError("eye loop mismatch %d %d" % (len(ap), n))
    margin = [eye_margin_point(side, x, phi) for (x, phi, _) in ap]
    upper = [p[2] for p in ap]
    lid_u, lid_l = "eyelid_upper_%s" % side, "eyelid_lower_%s" % side
    # the closure ramp: the margin rotates with the lid bone, but the canthi
    # stay put, so the lids meet along the whole opening.
    ramp = [eye_shape(ap[k][0] / EYE_AP_HALF_W) for k in range(n)]

    # --- the eyelid shell -------------------------------------------------
    # The hole in the face grid is rectangular; pulling its boundary onto an
    # oval centred on the eye turns it into a believable eye socket.
    a_ell, b_ell = 0.0162, 0.0088
    for k, vi in enumerate(rim_loop):
        if k < m:
            psi = math.radians(197.0 + k * (151.0 / (m - 1)))
        elif k == m:
            psi = 0.0
        elif k < 2 * m + 1:
            psi = math.radians(372.0 + (k - m - 1) * (151.0 / (m - 1)))
        else:
            psi = math.pi
        ex = sign * (EYE_C[0] + a_ell * math.cos(psi))
        ez = EYE_C[2] + b_ell * math.sin(psi)
        p, th = surface_at(ex, ez)
        geo.verts[vi] = p
        geo.weights[vi] = face_weights(th, ez)
        geo.paints[vi] = face_paint(th, ez)
    rim_pts = [geo.verts[i] for i in rim_loop]
    dirs, radii = [], []
    for p in rim_pts:
        d = p - c
        ln = float(np.linalg.norm(d))
        radii.append(ln)
        dirs.append(d / max(1e-9, ln))
    # ring 0 is the socket rim (shared with the face grid), the last ring is
    # the lid margin on the eyeball sphere.
    positions = [rim_pts]
    ring_w = [LID_RIM_W]
    ring_t = [0.0]
    for k, wr in enumerate(LID_RING_W):
        t = 1.0 - (k + 1) / (len(LID_RING_W) + 1.0)
        ring = []
        for i in range(n):
            r = radii[i] + (RIM_R - radii[i]) * (1.0 - t)
            ring.append(c + dirs[i] * r)
        positions.append(ring)
        ring_w.append(wr)
        ring_t.append((k + 1) / (len(LID_RING_W) + 1.0))      # rings are evenly spaced radially
    positions.append(list(margin))
    ring_w.append(None)
    ring_t.append(1.0)

    def ring_weights(k, i):
        """weights for the vertices of ring k"""
        lid = lid_u if upper[i] else lid_l
        if k == 0:
            amt = LID_RIM_W * (0.30 + 0.70 * ramp[i])
            return blend_w(dict(geo.weights[rim_loop[i]]), {lid: amt}, 1.0)
        if k == len(positions) - 1:
            amt = LID_MARGIN_W * ramp[i]
            return {lid: amt, "head": 1.0 - amt}
        amt = ring_w[k] * (0.35 + 0.65 * ramp[i])
        return {lid: amt, "head": 1.0 - amt}

    uv_s = [k / float(n) for k in range(n + 1)]
    ring_idx = rim_loop
    for k in range(len(positions) - 1):
        wts = [[{"head": 1.0} for _ in range(n)], [ring_weights(k + 1, i) for i in range(n)]]
        out = loft(isl_skin, [positions[k], positions[k + 1]], weights=wts,
                   flip=(side == "r"), ring0_idx=ring_idx,
                   uv_s=uv_s, uv_t=[ring_t[k], ring_t[k + 1]])
        ring_idx = out[1]
    # the margin carries the lash line paint
    for i in range(n):
        geo.paints[ring_idx[i]]["lash"] = 1.0 if upper[i] else 0.75

    # --- the eyeball ------------------------------------------------------
    if detail >= 0.75:
        nseg, nring = 28, 16
    elif detail >= 0.4:
        nseg, nring = 18, 10
    else:
        nseg, nring = 12, 7
    rings_e = []
    for i in range(nring):
        phi = math.pi * i / (nring - 1)
        ring = []
        for k in range(nseg):
            psi = 2.0 * math.pi * k / nseg
            x = EYE_R * math.sin(phi) * math.cos(psi)
            y = -EYE_R * math.cos(phi)
            z = EYE_R * math.sin(phi) * math.sin(psi)
            ring.append(c + np.array((sign * x, y, z)))
        rings_e.append(ring)
    f0 = len(isl_eye.faces)
    loft(isl_eye, rings_e, weights=[[{"eye_%s" % side: 1.0}] * nseg for _ in rings_e],
         flip=True, cap_start="fan",
         uv_s=[k / float(nseg) for k in range(nseg + 1)],
         uv_t=[i / float(nring - 1) for i in range(nring)])
    # polar UV layout around the gaze axis
    span = EYE_UV["polar_span_m"]
    u0, v0, u1, v1 = isl_eye.uv_rect
    for fi in range(f0, len(isl_eye.faces)):
        new = []
        for vi in isl_eye.faces[fi]:
            p = geo.verts[vi] - c
            arc = math.acos(max(-1.0, min(1.0, -p[1] / EYE_R))) * EYE_R
            az = math.atan2(p[2], sign * p[0])
            rr = min(1.0, arc / span) * 0.5
            new.append((u0 + (u1 - u0) * (0.5 + rr * math.cos(az)),
                        v0 + (v1 - v0) * (0.5 + rr * math.sin(az))))
        isl_eye.uvs[fi] = tuple(new)
    return rim_loop

# ---------------------------------------------------------------------------
# mouth, teeth, tongue
# ---------------------------------------------------------------------------
def build_mouth(geo, isl, us, ls, detail=1.0):
    n = len(us)
    seam = [np.array(geo.verts[i], dtype=float) for i in us]
    t = [((i - (n - 1) / 2.0) / ((n - 1) / 2.0)) for i in range(n)]
    # (back, up, corner pull, width shrink) relative to the seam line
    UP = [(0.0040, 0.0012, 0.0120, 1.000), (0.0100, 0.0076, 0.0140, 0.960),
          (0.0200, 0.0116, 0.0150, 0.895), (0.0320, 0.0130, 0.0150, 0.790),
          (0.0450, 0.0100, 0.0130, 0.600)]
    LO = [(0.0040, -0.0012, 0.0120, 1.000), (0.0080, -0.0086, 0.0135, 0.960),
          (0.0165, -0.0140, 0.0145, 0.895), (0.0270, -0.0155, 0.0140, 0.790),
          (0.0400, -0.0110, 0.0120, 0.600)]
    if detail < 0.75:
        UP = [UP[0], UP[2], UP[4]]
        LO = [LO[0], LO[2], LO[4]]

    def ring(spec, jaw, jw):
        """One ring of the oral cavity.

        The front of the cavity has to follow the lips (the lower lip edge
        travels with the jaw), the back travels with the jaw itself, so the
        cavity stretches smoothly instead of tearing through the skin.
        """
        back, dz, dep, shrink = spec
        idx = []
        for i in range(n):
            p0 = seam[i]
            tt = t[i]
            p = np.array((p0[0] * shrink,
                          p0[1] + back + dep * tt * tt,
                          p0[2] + dz))
            if jaw:
                ww = {"jaw": jw, "lip_lower": 1.0 - jw}
            else:
                ww = {"head": 1.0}
            if i in (0, n - 1):
                s = "l" if i == 0 else "r"
                ww = blend_w(ww, {f"lip_corner_{s}": 0.45, "head": 0.25}, 0.6)
            # the cavity always stays behind the skin: on the coarse LODs the
            # lip rows are sparse and the front ring would break through
            sy = grid_surface_y(float(p[0]), float(p[2]), detail)
            if p[1] < sy + 0.0025:
                p[1] = sy + 0.0025
            idx.append(geo.vert(p, ww, {"mouth": 1.0}))
        return idx

    U = [ring(s, False, 0.0) for s in UP]
    L = []
    for k, s in enumerate(LO):
        jw = 0.46 + 0.54 * (k / float(len(LO) - 1))
        L.append(ring(s, True, jw))

    def uvf(i, v):
        return suv(isl, 0.5 + 0.5 * t[i], v)

    k = len(U)
    for i in range(n - 1):
        isl.face((us[i], U[0][i], U[0][i + 1], us[i + 1]),
                 (uvf(i, 0.0), uvf(i, 0.1), uvf(i + 1, 0.1), uvf(i + 1, 0.0)))
        isl.face((ls[i], ls[i + 1], L[0][i + 1], L[0][i]),
                 (uvf(i, 0.0), uvf(i + 1, 0.0), uvf(i + 1, 0.1), uvf(i, 0.1)))
    isl.face((us[0], L[0][0], U[0][0]), (uvf(0, 0.0), uvf(0, 0.1), uvf(0, 0.1)))
    isl.face((us[-1], U[0][-1], L[0][-1]), (uvf(n - 1, 0.0), uvf(n - 1, 0.1), uvf(n - 1, 0.1)))
    for r in range(k - 1):
        v0, v1 = 0.1 + 0.8 * r / (k - 1), 0.1 + 0.8 * (r + 1) / (k - 1)
        for i in range(n - 1):
            isl.face((U[r][i], U[r + 1][i], U[r + 1][i + 1], U[r][i + 1]),
                     (uvf(i, v0), uvf(i, v1), uvf(i + 1, v1), uvf(i + 1, v0)))
            isl.face((L[r][i], L[r][i + 1], L[r + 1][i + 1], L[r + 1][i]),
                     (uvf(i, v0), uvf(i + 1, v0), uvf(i + 1, v1), uvf(i, v1)))
        isl.face((U[r][0], L[r][0], L[r + 1][0], U[r + 1][0]),
                 (uvf(0, v0), uvf(0, v0), uvf(0, v1), uvf(0, v1)))
        isl.face((L[r][-1], U[r][-1], U[r + 1][-1], L[r + 1][-1]),
                 (uvf(n - 1, v0), uvf(n - 1, v0), uvf(n - 1, v1), uvf(n - 1, v1)))
    for i in range(n - 1):
        isl.face((U[-1][i], L[-1][i], L[-1][i + 1], U[-1][i + 1]),
                 (uvf(i, 0.95), uvf(i, 1.0), uvf(i + 1, 1.0), uvf(i + 1, 0.95)))


def build_teeth(geo, isl_up, isl_low, detail=1.0):
    nseg = 14 if detail >= 0.75 else 8
    for isl, zgum, zedge, yoff, bone in ((isl_up, 1.6355, 1.6218, 0.0040, "head"),
                                          (isl_low, 1.6050, 1.6192, 0.0050, "jaw")):
        rows = []
        for (dy, z) in ((0.0, zgum), (0.0006, (zgum + zedge) * 0.5), (0.0012, zedge),
                        (0.0042, (zgum + zedge) * 0.5 + 0.0005), (0.0058, zgum)):
            ring = []
            for k in range(nseg + 1):
                al = math.radians(-78.0 + 156.0 * k / nseg)
                x = 0.0235 * math.sin(al)
                y = -0.0525 - 0.0300 * math.cos(al) + dy + yoff
                ring.append(np.array((x, y, z)))
            rows.append(ring)
        w = [[{bone: 1.0} for _ in range(nseg + 1)] for _ in rows]
        # the dental arch stays behind the lips
        for ring in rows:
            for i, p in enumerate(ring):
                s, _th = surface_at(float(p[0]), float(p[2]))
                if p[1] < s[1] + 0.0025:
                    p[1] = s[1] + 0.0025
        loft(isl, rows, weights=w, closed=False, flip=True,
             uv_s=[k / float(nseg) for k in range(nseg + 1)], uv_t=[i / 4.0 for i in range(5)])


def build_tongue(geo, isl, detail=1.0):
    # The skeleton tongue points sit below the lower gum line, i.e. inside the
    # jaw bone, so the blade is lifted onto the dental arch and pulled back
    # until it stays behind the lips.
    pts = [np.array(p) for p in (S.TONGUE1, S.TONGUE2, S.TONGUE3, S.TONGUE_TIP)]
    for p, (dz, dy) in zip(pts, ((0.0120, 0.0020), (0.0120, 0.0025),
                                 (0.0120, 0.0040), (0.0120, 0.0070))):
        p[2] += dz
        p[1] += dy
    marks = [(-0.012, 1.0, "tongue_01"), (0.0, 1.0, "tongue_01"), (0.5, 0.95, "tongue_01"),
             (1.0, 0.92, "tongue_02"), (1.5, 0.85, "tongue_02"), (2.0, 0.80, "tongue_03"),
             (2.6, 0.70, "tongue_03"), (3.0, 0.45, "tongue_03")]
    if detail < 0.75:
        marks = [marks[i] for i in (0, 1, 3, 5, 7)]
    rings, wts = [], []
    for (s, rr, bone) in marks:
        if s <= 1.0:
            p = lerp(pts[0], pts[1], max(0.0, s)); d = norm(pts[1] - pts[0])
        elif s <= 2.0:
            p = lerp(pts[1], pts[2], s - 1.0); d = norm(pts[2] - pts[1])
        else:
            p = lerp(pts[2], pts[3], min(1.0, s - 2.0)); d = norm(pts[3] - pts[2])
        if s < 0:
            p = pts[0] + d * s
        rings.append(frame_ring(p, np.array((1.0, 0.0, 0.0)), np.array((0.0, 0.0, 1.0)), 8,
                                0.0165 * rr, 0.0062 * rr, 2.2))
        wts.append([{bone: 1.0} for _ in range(8)])
    # the blade must never break through the skin of the chin
    for ring in rings:
        for p in ring:
            s, _th = surface_at(float(p[0]), float(p[2]))
            if p[1] < s[1] + 0.0030:
                p[1] = s[1] + 0.0030
    for i in range(1, len(wts) - 1):
        b = marks[i][2]
        for j in range(8):
            wts[i][j] = {b: 0.7, marks[i - 1][2]: 0.15, marks[i + 1][2]: 0.15}
    loft(isl, rings, weights=wts, flip=False, cap_end="fan",
         uv_s=[k / 8.0 for k in range(9)], uv_t=[i / float(len(rings) - 1) for i in range(len(rings))])


# ---------------------------------------------------------------------------
# ears
# ---------------------------------------------------------------------------
def build_ear(geo, isl, side, detail=1.0):
    sign = 1.0 if side == "l" else -1.0
    out = norm(np.array((sign * 0.906, -0.423, 0.0)))
    u = norm(np.array((sign * 0.423, 0.906, 0.0)))
    v = np.array((0.0, 0.0, 1.0))
    # the ear centre sits on the side of the head, a little inside it so
    # that the rim of the shell is buried in the skin
    c = np.array((sign * 0.0725, 0.0110, 1.6660)) - out * 0.0045
    nseg = 14 if detail >= 0.75 else 9
    spec = [(1.00, 0.0000), (0.92, 0.0042), (0.78, 0.0072), (0.58, 0.0086),
            (0.36, 0.0082), (0.18, 0.0062)]
    if detail < 0.75:
        spec = [spec[0], spec[2], spec[4], spec[5]]
    rings = []
    for (r, h) in spec:
        ring = []
        for k in range(nseg):
            psi = 2.0 * math.pi * k / nseg
            cv, sv = math.cos(psi), math.sin(psi)
            w = 0.0158 * (1.0 - 0.34 * max(0.0, -sv))
            ring.append(c + u * (w * r * cv) + v * (0.0272 * r * sv) + out * h)
        rings.append(ring)
    w = [[{"head": 1.0} for _ in range(nseg)] for _ in rings]
    loft(isl, rings, weights=w, flip=(side == "r"), cap_end="fan",
         uv_s=[k / float(nseg) for k in range(nseg + 1)],
         uv_t=[i / float(len(spec) - 1) for i in range(len(spec))])
    return geo

# ---------------------------------------------------------------------------
# hair
# ---------------------------------------------------------------------------
HAIRLINE = [(-180.0, 1.6060), (-150.0, 1.6155), (-128.0, 1.6330),
            (-110.0, 1.6545), (-95.0, 1.6690), (-82.0, 1.6870), (-70.0, 1.7040),
            (-58.0, 1.7205), (-44.0, 1.7350), (-30.0, 1.7445), (-16.0, 1.7470),
            (0.0, 1.7445), (16.0, 1.7400), (30.0, 1.7330), (44.0, 1.7240),
            (58.0, 1.7110), (70.0, 1.7000), (82.0, 1.6870), (95.0, 1.6690),
            (110.0, 1.6545), (128.0, 1.6330), (150.0, 1.6155), (180.0, 1.6060)]


def hairline(th):
    """the hair line: a diagonal sweep across the forehead with a small peak"""
    a = abs(th)
    z = interp_rows(HAIRLINE, th)
    if th > 0.0:
        z = interp_rows([(0.0, 1.7445), (16.0, 1.7400), (30.0, 1.7330),
                         (44.0, 1.7240), (58.0, 1.7110), (70.0, 1.7000),
                         (82.0, 1.6870), (95.0, 1.6690)], th)
    z += 0.0045 * math.exp(-(th / 5.5) ** 2)      # a small widow's peak
    return z


def build_hair(geo, detail=1.0):
    isl = geo.island("hair_cap", "Hair", "Hair", A.rect("Hair", "hair_cap"))
    isl.paint = "hair"
    K = 9 if detail >= 0.75 else 5
    stride = 1 if detail >= 0.75 else (2 if detail >= 0.4 else 3)
    hcols = list(range(0, NCOL, stride))
    if NCOL - 1 not in hcols:
        hcols.append(NCOL - 1)
    rings = []
    for k in range(K):
        t = k / (K - 1)
        ring = []
        for j in hcols:
            th = THETAS[j]
            # a slightly irregular edge: the cap must not read as a ruled line
            zh = hairline(th) + 0.0012 * math.sin(th * 0.9) + 0.0008 * math.sin(th * 2.3 + 1.0)
            z = zh + (1.800 - zh) * (t ** 0.85)
            p = head_point(th, z)
            cy = interp_table(HEAD_PROFILE, z)[0]
            rad = norm(np.array((p[0], p[1] - cy, 0.0)))
            vol = 0.0022 + 0.0138 * smoothstep(0.0, 0.40, t)
            # a parting groove and a few clumps so the cap is not a helmet
            vol -= 0.0042 * gauss(th - 18.0, 13.0) * smoothstep(0.05, 0.55, t)
            vol += 0.0026 * math.sin(th * 0.42 + 1.1) * smoothstep(0.15, 0.70, t)
            # this term has a ~2 column period, so it must not reach the edge
            vol += 0.0016 * math.sin(th * 0.95 + k * 0.9) * smoothstep(0.0, 0.30, t)
            ring.append(p + rad * vol + np.array((0.0, 0.0, 0.004 * t)))
        rings.append(ring)
    ring = []
    for j in hcols:
        th = THETAS[j]
        zh = hairline(th)
        p = head_point(th, zh - 0.007)
        cy = interp_table(HEAD_PROFILE, zh)[0]
        rad = norm(np.array((p[0], p[1] - cy, 0.0)))
        # the cap starts just inside the scalp, so its edge intersects the skin
        # instead of showing a floating rim and a dark underside
        ring.append(p - rad * 0.0022)
    rings.insert(0, ring)
    nh = len(hcols)
    w = [[{"head": 1.0} for _ in range(nh)] for _ in rings]
    idx = loft(isl, rings, weights=w, flip=False,
               uv_s=[(THETAS[j] + 180.0) / 360.0 for j in hcols] + [1.0],
               uv_t=[i / float(len(rings) - 1) for i in range(len(rings))])
    top = np.array((0.0, 0.018, 1.812))
    ci = geo.vert(top, {"head": 1.0})
    i = len(rings) - 1
    for k in range(nh):
        k2 = (k + 1) % nh
        a, b = idx[i][k], idx[i][k2]
        u0 = (THETAS[hcols[k]] + 180.0) / 360.0
        u1 = (THETAS[hcols[k2]] + 180.0) / 360.0
        if u1 <= u0:
            u1 += 1.0
        isl.face((a, b, ci), (suv(isl, u0, 1.0), suv(isl, u1, 1.0), suv(isl, (u0 + u1) * 0.5, 1.0)))
    isl.param_u = [THETAS[j] for j in hcols] + [180.0]
    isl.param_v = [i / float(len(rings) - 1) for i in range(len(rings))]

    # ---- the side swept fringe ------------------------------------------
    NS, NR = 11, 7
    centers = []
    for s in range(NS):
        t = s / (NS - 1)
        th = 76.0 - 34.0 * t                     # a lock over the left temple
        z = 1.7190 - 0.0050 * math.sin(math.pi * t) + 0.0100 * t
        p = head_point(th, z)
        cy = interp_table(HEAD_PROFILE, z)[0]
        rad = norm(np.array((p[0], p[1] - cy, 0.0)))
        centers.append(p + rad * (0.0030 + 0.0020 * math.sin(math.pi * t)))
    strands = []
    for s in range(NS):
        if s == 0:
            d = norm(centers[1] - centers[0])
        elif s == NS - 1:
            d = norm(centers[-1] - centers[-2])
        else:
            d = norm(centers[s + 1] - centers[s - 1])
        ax = norm(np.cross(d, np.array((0.0, 0.0, 1.0))))
        ay = np.cross(d, ax)
        t = s / (NS - 1)
        r = 0.0075 * (1.0 - 0.70 * t * t)
        strands.append(frame_ring(centers[s], ax, ay, NR, r, r * 0.66, 2.0))
    wts = [[{"head": 1.0} for _ in range(NR)] for _ in strands]
    loft(isl, strands, weights=wts, flip=False, cap_start="fan", cap_end="fan",
         uv_s=[k / float(NR) for k in range(NR + 1)],
         uv_t=[i / float(NS - 1) for i in range(NS)])

    # ---- the ponytail and its tie ---------------------------------------
    isl2 = geo.island("ponytail", "Hair", "Hair", A.rect("Hair", "ponytail"))
    isl2.paint = "hair"
    pts = [np.array(p) for p in (S.HAIR1, S.HAIR2, S.HAIR3, S.HAIR4)]
    rad = [0.028, 0.024, 0.018, 0.009]
    bones = ["hair_01", "hair_02", "hair_03"]
    nseg = 12 if detail >= 0.75 else 7
    rings, wts = [], []
    steps = 3 if detail >= 0.75 else 2
    for s in range(3):
        for q in range(steps):
            t = q / steps
            p = lerp(pts[s], pts[s + 1], t)
            r = lerp(rad[s], rad[s + 1], t)
            d = norm(pts[s + 1] - pts[s])
            ax = norm(np.cross(d, np.array((1.0, 0.0, 0.0))))
            ay = np.cross(d, ax)
            rings.append(frame_ring(p, ax, ay, nseg, r, r * 0.82, 2.0))
            if q == 0:
                ww = {bones[s]: 0.6, (bones[s - 1] if s > 0 else "head"): 0.4}
            else:
                ww = {bones[s]: 1.0}
            wts.append([ww for _ in range(nseg)])
    p = pts[3]
    d = norm(pts[3] - pts[2])
    ax = norm(np.cross(d, np.array((1.0, 0.0, 0.0))))
    rings.append(frame_ring(p, ax, np.cross(d, ax), nseg, rad[3], rad[3] * 0.82, 2.0))
    wts.append([{"hair_03": 1.0} for _ in range(nseg)])
    loft(isl2, rings, weights=wts, cap_start="fan", cap_end="fan",
         uv_s=[k / float(nseg) for k in range(nseg + 1)],
         uv_t=[i / float(len(rings) - 1) for i in range(len(rings))])
    tie = []
    d = norm(pts[1] - pts[0])
    ax = norm(np.cross(d, np.array((1.0, 0.0, 0.0))))
    ay = np.cross(d, ax)
    c = pts[0] + d * 0.006
    for s in (-0.007, 0.0, 0.007):
        tie.append(frame_ring(c + d * s, ax, ay, nseg, 0.0190, 0.0190 * 0.82, 2.0))
    loft(isl2, tie, weights=[[{"hair_01": 1.0} for _ in range(nseg)] for _ in tie],
         cap_start="fan", cap_end="fan",
         uv_s=[k / float(nseg) for k in range(nseg + 1)], uv_t=[0.0, 0.5, 1.0])
    return geo


# ---------------------------------------------------------------------------
def build_head(geo, detail=1.0):
    isl = geo.island("head", "Skin", "Skin", A.rect("Skin", "head"))
    isl.paint = "face"
    us, ls, idx, seam_cols = build_head_grid(geo, isl, detail)
    isl_eye = geo.island("eyeball", "Eyes", "Eyes", A.rect("Eyes", "eyeball"))
    isl_eye.paint = "eye"
    for side in ("l", "r"):
        build_eye(geo, isl, isl_eye, side, idx, detail)
    isl_m = geo.island("mouth_in", "Eyes", "Eyes", A.rect("Eyes", "mouth_in"))
    isl_m.paint = "mouth"
    build_mouth(geo, isl_m, us, ls, detail)
    isl_tu = geo.island("teeth_up", "Eyes", "Eyes", A.rect("Eyes", "teeth_up"))
    isl_tu.paint = "teeth"
    isl_tl = geo.island("teeth_low", "Eyes", "Eyes", A.rect("Eyes", "teeth_low"))
    isl_tl.paint = "teeth"
    build_teeth(geo, isl_tu, isl_tl, detail)
    isl_tg = geo.island("tongue", "Eyes", "Eyes", A.rect("Eyes", "tongue"))
    isl_tg.paint = "tongue"
    build_tongue(geo, isl_tg, detail)
    isl_ear = geo.island("ear", "Skin", "Skin", A.rect("Skin", "ear"))
    isl_ear.paint = "ear"
    for side in ("l", "r"):
        build_ear(geo, isl_ear, side, detail)
    build_hair(geo, detail)
    return geo
