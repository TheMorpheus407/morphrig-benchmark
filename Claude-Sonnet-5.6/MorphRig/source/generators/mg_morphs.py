"""Facial morph targets (shape keys) plus the viseme / expression tables.

Lids rotate about the eye centre so they slide over the eyeball; mouth, brow and cheek shapes are
smooth displacement fields around the known landmarks of the generated face."""
import math
from mathutils import Vector, Matrix

from mg_params import J, EYE_RADIUS
from mg_meshlib import smoothstep
import mg_head

MORPHS = [
    "blink_L", "blink_R", "squint_L", "squint_R", "wide_L", "wide_R", "lidUp_L", "lidUp_R", "lidDown_L",
    "lidDown_R", "browInnerUp", "browDown_L", "browDown_R", "browOuterUp_L", "browOuterUp_R", "cheekPuff",
    "cheekRaise_L", "cheekRaise_R", "noseSneer_L", "noseSneer_R", "mouthClose", "mouthSmile_L", "mouthSmile_R",
    "mouthFrown_L", "mouthFrown_R", "mouthWide", "mouthPucker", "mouthFunnel", "mouthUpperUp", "mouthLowerDown",
    "lipBite", "mouthPress", "mouthLeft", "mouthRight", "tongueUp", "tongueOut",
]
JAW_DEGREES = 20.0      # jaw bone rotation for jawOpen = 1

VISEMES = {
    "vis_sil": {},
    "vis_PP": {"mouthPress": 1.0, "mouthClose": 0.25, "jawOpen": 0.03},
    "vis_FF": {"lipBite": 1.0, "mouthUpperUp": 0.20, "jawOpen": 0.09},
    "vis_TH": {"tongueOut": 0.45, "tongueUp": 0.20, "jawOpen": 0.20, "mouthLowerDown": 0.20, "mouthUpperUp": 0.15},
    "vis_DD": {"tongueUp": 0.90, "jawOpen": 0.20, "mouthLowerDown": 0.18, "mouthWide": 0.10},
    "vis_kk": {"jawOpen": 0.27, "mouthWide": 0.15, "tongueUp": 0.10},
    "vis_CH": {"mouthFunnel": 0.75, "mouthPucker": 0.30, "jawOpen": 0.13},
    "vis_SS": {"mouthWide": 0.45, "jawOpen": 0.07, "mouthUpperUp": 0.18, "mouthLowerDown": 0.22},
    "vis_RR": {"mouthPucker": 0.42, "mouthFunnel": 0.25, "jawOpen": 0.16, "tongueUp": 0.30},
    "vis_AA": {"jawOpen": 0.72, "mouthLowerDown": 0.22, "mouthWide": 0.08},
    "vis_E": {"jawOpen": 0.36, "mouthWide": 0.50, "mouthUpperUp": 0.16, "mouthLowerDown": 0.14},
    "vis_IH": {"jawOpen": 0.21, "mouthWide": 0.62, "mouthLowerDown": 0.12},
    "vis_OH": {"jawOpen": 0.50, "mouthFunnel": 0.68, "mouthPucker": 0.20},
    "vis_OU": {"jawOpen": 0.14, "mouthPucker": 0.95, "mouthFunnel": 0.22},
}

EXPRESSIONS = {
    "exp_neutral": {},
    "exp_joy": {"mouthSmile_L": 0.85, "mouthSmile_R": 0.95, "cheekRaise_L": 0.55, "cheekRaise_R": 0.6,
                "squint_L": 0.22, "squint_R": 0.22, "browOuterUp_R": 0.30, "browInnerUp": 0.12,
                "mouthUpperUp": 0.20, "jawOpen": 0.10},
    "exp_anger": {"browDown_L": 1.0, "browDown_R": 1.0, "noseSneer_L": 0.65, "noseSneer_R": 0.55,
                  "squint_L": 0.35, "squint_R": 0.35, "mouthFrown_L": 0.45, "mouthFrown_R": 0.45,
                  "mouthPress": 0.55, "wide_L": 0.30, "wide_R": 0.30},
    "exp_concern": {"browInnerUp": 1.0, "mouthFrown_L": 0.60, "mouthFrown_R": 0.55, "browDown_L": 0.12,
                    "browDown_R": 0.12, "mouthPress": 0.20, "lidDown_L": 0.20, "lidDown_R": 0.20},
    "exp_surprise": {"browInnerUp": 0.85, "browOuterUp_L": 1.0, "browOuterUp_R": 1.0, "wide_L": 1.0,
                     "wide_R": 1.0, "jawOpen": 0.48, "mouthFunnel": 0.28},
    "exp_pain": {"browDown_L": 0.75, "browDown_R": 0.75, "browInnerUp": 0.65, "squint_L": 0.95,
                 "squint_R": 0.80, "blink_L": 0.40, "blink_R": 0.30, "noseSneer_L": 0.75, "noseSneer_R": 0.75,
                 "mouthWide": 0.65, "mouthUpperUp": 0.55, "mouthLowerDown": 0.40, "jawOpen": 0.20},
    "exp_focus": {"browDown_L": 0.48, "browDown_R": 0.48, "squint_L": 0.42, "squint_R": 0.42,
                  "mouthPress": 0.30},
}

# IPA phoneme (as produced by espeak/piper) -> viseme
PHONEME_VISEME = {}
for _vis, _ph in {
    "vis_PP": "p b m", "vis_FF": "f v", "vis_TH": "θ ð", "vis_DD": "t d n l ɾ ɫ ʔ", "vis_kk": "k ɡ g ŋ x",
    "vis_CH": "ʃ ʒ tʃ dʒ", "vis_SS": "s z", "vis_RR": "ɹ r ɻ ɚ ɜ ɝ", "vis_AA": "a ɑ æ ʌ ɐ",
    "vis_E": "e ɛ ə ᵊ", "vis_IH": "i ɪ j ᵻ", "vis_OH": "o ɔ ɒ", "vis_OU": "u ʊ w ʉ",
}.items():
    for _p in _ph.split():
        PHONEME_VISEME[_p] = _vis
PHONEME_VISEME["h"] = "vis_kk"


def combined(controls):
    """Expand direct, viseme and expression controls into morph weights + jaw."""
    out = {}
    for name, value in controls.items():
        table = VISEMES.get(name) or EXPRESSIONS.get(name)
        if table is not None:
            for k, v in table.items():
                out[k] = out.get(k, 0.0) + v * value
        else:
            out[name] = out.get(name, 0.0) + value
    return {k: max(0.0, min(1.0, v)) for k, v in out.items()}


# ---------------------------------------------------------------- displacement fields
def g(v, s):
    return math.exp(-(v / s) ** 2)


def rot_x(p, centre, a):
    r = p - centre
    c, s = math.cos(a), math.sin(a)
    return centre + Vector((r.x, r.y * c - r.z * s, r.y * s + r.z * c))


def jaw_rotate(p, degrees):
    pivot = J["jaw"]
    return rot_x(p, pivot, math.radians(degrees))


def lid_gap(side, alpha):
    """Elevation angle between upper and lower lid margin at the same x (radians)."""
    E = Vector((mg_head.EYE_CX if side == "l" else -mg_head.EYE_CX, mg_head.EYE_CY, mg_head.EYE_CZ))
    a = abs(math.atan2(math.sin(alpha), math.cos(alpha)))     # upper-lid angle for this x
    pu = mg_head.lid_point(side, a, mg_head.LID_RINGS[0])[0]
    pl = mg_head.lid_point(side, -a, mg_head.LID_RINGS[0])[0]

    def beta(p):
        return math.atan2(p.z - E.z, -(p.y - E.y))

    return max(0.0, beta(pu) - beta(pl)), E


LID_WEIGHT = {-1: 1.0, 0: 1.0, 1: 0.94, 2: 0.66, 3: 0.24, 4: 0.07}
# morph -> (upper factor, lower factor) of the gap; positive rotates downwards
LID_SHAPES = {"blink": (0.91, -0.09, 0.020), "squint": (0.17, -0.42, 0.0), "wide": (-0.30, 0.10, 0.0),
              "lidUp": (-0.24, -0.15, 0.0), "lidDown": (0.40, 0.13, 0.0)}


def compute(M):
    """Return {morph: {vertex index: offset}} for the mesh."""
    out = {n: {} for n in MORPHS}
    gaps = {}

    def put(name, i, d):
        if d.length > 2e-5:
            cur = out[name].get(i)
            out[name][i] = d if cur is None else cur + d

    for i, p in enumerate(M.co):
        t = M.tags[i]
        region = t.get("region")
        if region not in ("head", "lash", "mouthbag", "tongue"):
            continue
        x, y, z = p.x, p.y, p.z
        ax = abs(x)
        sd = 1.0 if x >= 0 else -1.0
        if region == "tongue":
            k = smoothstep(0.30, 1.0, t.get("t", 0.0))
            put("tongueUp", i, Vector((0, -0.0025, 0.0125)) * k)
            put("tongueOut", i, Vector((0, -0.0165, 0.0030)) * smoothstep(0.15, 1.0, t.get("t", 0.0)))
            continue
        # ------------------------------------------------ eyelids (skin loops and lashes)
        if "lid" in t:
            side, ring, alpha = t["lid"], t.get("ring", 0), t.get("alpha", 0.0)
            key = (side, round(alpha, 4))
            if key not in gaps:
                gaps[key] = lid_gap(side, alpha)
            gap, E = gaps[key]
            upper = math.sin(alpha) >= 0
            corner = abs(math.sin(alpha)) < 1e-4
            w = LID_WEIGHT[ring]
            S = "_L" if side == "l" else "_R"
            for name, (fu, fl, extra) in LID_SHAPES.items():
                f = fu if upper else fl
                ang = (gap * f + (extra * min(1.0, gap / 0.25) if upper else 0.0)) * w
                if corner:
                    ang = 0.0
                put(name + S, i, rot_x(p, E, ang) - p)
        if region == "lash":
            continue
        front = y < -0.030
        lip = t.get("lip")
        upper_lip = bool(t.get("upper"))
        s = t.get("s", 0.0)
        taper = max(0.0, 1 - s * s) ** 0.6
        # ------------------------------------------------ mouth interior follows the lips partially
        bag_k = 1.0
        if region == "mouthbag":
            bag_k = max(0.0, 1.0 - t.get("depth", 0.0) / 0.034)
            front = True
            lip = 1
        if not front:
            continue
        zm = mg_head.MOUTH_Z
        is_mouth_lip = lip is not None and lip <= 2
        lower_side = (not upper_lip) if lip is not None else z < zm
        upper_side = upper_lip if lip is not None else z >= zm
        # ------------------------------------------------ mouth
        for sg, S in ((1.0, "_L"), (-1.0, "_R")):
            cx = sg * mg_head.MOUTH_HW
            d = g(x - cx, 0.0165) * g(z - zm, 0.0130) * smoothstep(-0.052, -0.068, y) * bag_k
            put("mouthSmile" + S, i, Vector((sg * 0.0048, 0.0040, 0.0060)) * d)
            put("mouthFrown" + S, i, Vector((sg * 0.0006, 0.0010, -0.0062)) * d)
            cheek = g(x - sg * 0.040, 0.019) * g(z - 1.630, 0.019) * (region == "head")
            put("mouthSmile" + S, i, Vector((sg * 0.0012, -0.0012, 0.0032)) * cheek)
            raise_ = g(x - sg * 0.036, 0.020) * g(z - 1.646, 0.013) * (region == "head")
            if "lid" not in t:
                put("cheekRaise" + S, i, Vector((0.0, -0.0018, 0.0046)) * raise_)
            elif math.sin(t.get("alpha", 0.0)) < 0 and t.get("lid") == S[1].lower():
                put("cheekRaise" + S, i, Vector((0.0, -0.0004, 0.0012)) * LID_WEIGHT[t.get("ring", 0)])
            wing = g(x - sg * 0.012, 0.0085) * g(z - 1.634, 0.010) * (region == "head")
            put("noseSneer" + S, i, Vector((sg * 0.0012, -0.0010, 0.0040)) * wing)
            lipw = g(x - sg * 0.012, 0.012) * g(z - (zm + 0.008), 0.009) * bag_k
            put("noseSneer" + S, i, Vector((0, -0.0004, 0.0028)) * lipw * (1.0 if upper_side else 0.0))
            put("mouthWide", i, Vector((sg * 0.0048, 0.0022, 0.0004)) * d)
        m = g(x, 0.030) * g(z - zm, 0.0165) * smoothstep(-0.050, -0.070, y) * bag_k
        if region == "head" or region == "mouthbag":
            zz = -0.0012 if upper_side else 0.0009
            put("mouthPucker", i, Vector((-0.40 * x, -0.0072 * taper if lip is not None else -0.0058, zz)) * m)
            fz = 0.0024 if upper_side else -0.0032
            put("mouthFunnel", i, Vector((-0.17 * x, -0.0056, fz * (taper if lip is not None else 0.7))) * m)
            put("mouthLeft", i, Vector((0.0058, 0, 0)) * m)
            put("mouthRight", i, Vector((-0.0058, 0, 0)) * m)
        lipfall = g(x, 0.022)
        if is_mouth_lip or region == "mouthbag":
            k = taper * bag_k * (1.0 if lip < 2 else 0.85)
            if upper_side:
                put("mouthUpperUp", i, Vector((0, -0.0004, 0.0042)) * k)
                put("mouthPress", i, Vector((0, 0.0011, -0.0012)) * k)
                put("mouthWide", i, Vector((0, 0, -0.0007)) * k)
                put("lipBite", i, Vector((0, 0.0004, 0.0009)) * k)
            else:
                put("mouthLowerDown", i, Vector((0, -0.0004, -0.0046)) * k)
                put("mouthPress", i, Vector((0, 0.0011, 0.0012)) * k)
                put("mouthWide", i, Vector((0, 0, 0.0007)) * k)
                # labiodental: the inner edge rolls back under the upper teeth, the fuller part rises only a little
                back, up = {0: (0.0090, -0.0014), 2: (0.0020, 0.0022)}.get(lip, (0.0040, 0.0024))
                put("lipBite", i, Vector((0, back, up)) * k)
                opened = jaw_rotate(p, JAW_DEGREES * 0.55)
                put("mouthClose", i, (p - opened) * (0.95 * max(0.0, 1 - s * s) ** 0.35) * bag_k)
        elif region == "head" and (lip == 3 or lip is None):
            near = g(x, 0.024) * g(z - zm, 0.020)
            if upper_side and z < zm + 0.024:
                put("mouthUpperUp", i, Vector((0, 0, 0.0020)) * near)
            if lower_side and z > zm - 0.026:
                put("mouthLowerDown", i, Vector((0, 0, -0.0022)) * near)
                put("lipBite", i, Vector((0, 0.0015, 0.0014)) * near)
                opened = jaw_rotate(p, JAW_DEGREES * 0.55)
                put("mouthClose", i, (p - opened) * 0.45 * near)
        if region != "head":
            continue
        # ------------------------------------------------ cheeks
        for sg in (1.0, -1.0):
            puff = g(x - sg * 0.040, 0.020) * g(z - 1.610, 0.022) * smoothstep(-0.030, -0.050, y)
            put("cheekPuff", i, Vector((sg * 0.0068, -0.0068, 0.0)) * puff)
        # ------------------------------------------------ brows and forehead
        if z > 1.672:
            fz = smoothstep(1.672, 1.688, z) * (1 - 0.65 * smoothstep(1.705, 1.740, z))
            put("browInnerUp", i, Vector((-sd * 0.0006, -0.0006, 0.0068)) * g(ax - 0.014, 0.018) * fz)
            for sg, S in ((1.0, "_L"), (-1.0, "_R")):
                if x * sg < 0:
                    continue
                whole = smoothstep(0.002, 0.016, ax) * (1 - smoothstep(0.052, 0.068, ax))
                put("browDown" + S, i, Vector((-sg * 0.0022 * g(ax - 0.015, 0.014), -0.0012, -0.0052)) * whole * fz)
                put("browOuterUp" + S, i, Vector((0, -0.0004, 0.0060)) * g(ax - 0.046, 0.017) * fz)
    return out


def apply_shape_keys(ob, M, shapes):
    """Create Blender shape keys on the object."""
    ob.shape_key_add(name="Basis", from_mix=False)
    for name in MORPHS:
        key = ob.shape_key_add(name=name, from_mix=False)
        key.value = 0.0
        for i, d in shapes[name].items():
            key.data[i].co = M.co[i] + d
    ob.data.shape_keys.use_relative = True
