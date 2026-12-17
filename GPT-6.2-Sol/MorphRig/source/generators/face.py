"""Original parameterized head, anatomical mesh patches and facial pose assets."""

import math
from pathlib import Path
import struct
import sys
import zlib

import bpy
import bmesh
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from speech import EXPRESSIONS, FACE_BONES, individual_controls


TAU = 2 * math.pi
ROOT = Path(__file__).resolve().parents[1]
HEAD_PROFILE = (
    # Z, half-width, center Y, front depth, back depth.
    (1.516, .028, .006, .034, .035),
    (1.531, .041, .003, .054, .048),
    (1.547, .058, .003, .073, .059),
    (1.564, .068, .005, .082, .065),
    (1.587, .073, .006, .086, .069),
    (1.611, .078, .006, .083, .073),
    (1.637, .082, .006, .080, .078),
    (1.663, .080, .007, .076, .080),
    (1.682, .079, .008, .078, .080),
    (1.704, .076, .007, .078, .077),
    (1.726, .071, .006, .073, .072),
    (1.749, .061, .007, .062, .061),
    (1.768, .045, .006, .045, .047),
    (1.781, .028, .005, .027, .031),
    (1.788, .012, .004, .010, .014),
    (1.792, .003, .004, .003, .004),
)
Z_MIN, Z_MAX = HEAD_PROFILE[0][0], HEAD_PROFILE[-1][0]
SKIN_U = (.020, .650)
SKIN_V = (.035, .965)
Z_MOUTH = 1.584
Z_EYE = 1.677
X_EYE, Y_EYE = .033, -.060
EYE_RADIUS = (.0164, .014, .0129)

# Atlas islands for component meshes. The left region is reserved for the head.
ATLAS = {
    "lip": (.665, .785, .03, .125),
    "lid": (.803, .882, .03, .125),
    "mouth": (.902, .982, .03, .125),
    "tooth": (.670, .782, .145, .21),
    "tongue": (.805, .940, .145, .21),
    "sclera": (.669, .819, .230, .330),
    "iris": (.838, .983, .230, .330),
    "hair": (.669, .980, .356, .733),
    "brow": (.675, .979, .755, .80),
    "ear_l": (.669, .81, .836, .970),
    "ear_r": (.838, .982, .836, .970),
}


def lerp(a, b, t):
    return a * (1 - t) + b * t


def clamp(a, limit=1):
    return max(0, min(limit, a))


def smooth(a, b, t):
    t = clamp((t - a) / (b - a))
    return t * t * (3 - 2 * t)


def g(x, center, radius):
    return math.exp(-((x - center) / radius) ** 2)


def gauss(x, z, cx, cz, rx, rz):
    return g(x, cx, rx) * g(z, cz, rz)


def tile(zone, u, v):
    ua, ub, va, vb = ATLAS[zone]
    return lerp(ua, ub, u), lerp(va, vb, v)


def skin_uv(theta, z):
    return (
        lerp(*SKIN_U, (theta + math.pi) / TAU),
        lerp(*SKIN_V, (z - Z_MIN) / (Z_MAX - Z_MIN)),
    )


def interp_profile(z, column):
    """Monotone cubic of cross sections, free of overshoot at planar breaks."""
    for i, (before, after) in enumerate(zip(HEAD_PROFILE, HEAD_PROFILE[1:])):
        if z <= after[0]:
            left = HEAD_PROFILE[max(i - 1, 0)]
            right = HEAD_PROFILE[min(i + 2, len(HEAD_PROFILE) - 1)]
            a, b = before[column], after[column]
            dz = after[0] - before[0]
            d = (b - a) / dz
            m0 = (b - left[column]) / (after[0] - left[0])
            m1 = (right[column] - a) / (right[0] - before[0])
            m0 = math.copysign(min(abs(m0), 2.8 * abs(d)), d) if d * m0 > 0 else 0
            m1 = math.copysign(min(abs(m1), 2.8 * abs(d)), d) if d * m1 > 0 else 0
            t = clamp((z - before[0]) / dz)
            return (lerp(a, b, t * t * (3 - 2 * t))
                    + dz * t * (1 - t) * (m0 * (1 - t) - m1 * t))
    return HEAD_PROFILE[-1][column]


def skin_point(theta, z):
    cos = math.cos(theta)
    width, center_y, front, back = (interp_profile(z, n) for n in (1, 2, 3, 4))
    x = width * math.sin(theta)
    y = center_y - cos * (front if cos >= 0 else back)
    if cos > 0:
        a = abs(x)
        # Cheekbone, buccal hollow, eye socket, supraorbital ridge and muzzle.
        y -= .0090 * gauss(a, z, .049, 1.643, .022, .022)
        y += .0050 * gauss(a, z, .049, 1.606, .017, .024)
        y += .0033 * gauss(a, z, .032, Z_EYE, .019, .014)
        y -= .0049 * gauss(a, z, .035, 1.697, .026, .011)
        y -= .0055 * gauss(a, z, .011, 1.586, .027, .013)
        y -= .0041 * gauss(a, z, .011, 1.552, .027, .009)
        # Continuous dorsum over a rounded cartilage tip, independently defined alae.
        y -= .015 * gauss(x, z, 0, 1.650, .0115, .031)
        y -= .0295 * gauss(x, z, 0, 1.625, .0125, .014)
        y -= .012 * gauss(a, z, .0132, 1.618, .0078, .0065)
        y += .0045 * gauss(a, z, .014, 1.611, .0053, .0028)
        y += .0023 * gauss(x, z, 0, 1.593, .0057, .013)
        # Outside the tear line, the orbital skin covers the spherical globe.
        orbit = ((a - X_EYE) / EYE_RADIUS[0]) ** 2 + ((z - Z_EYE) / EYE_RADIUS[2]) ** 2
        if orbit < 1.0:
            front_eye = Y_EYE - EYE_RADIUS[1] * math.sqrt(1 - orbit) - .0031
            y = min(y, front_eye)
    return x, y, z


def bone_specs():
    specs = [("jaw", (0, -.018, 1.588), (0, -.080, 1.562), "head")]
    for side, sign in (("L", 1), ("R", -1)):
        x = X_EYE * sign
        specs += [
            (f"eye.{side}", (x, Y_EYE, Z_EYE), (x, Y_EYE - .028, Z_EYE), "head"),
            (f"lid_upper.{side}", (x, Y_EYE, Z_EYE), (x, -.089, Z_EYE), "head"),
            (f"lid_lower.{side}", (x, Y_EYE, Z_EYE), (x, -.084, Z_EYE), "head"),
            (f"brow.{side}", (x, -.066, 1.697), (x, -.090, 1.697), "head"),
            (f"cheek.{side}", (sign * .046, -.058, 1.637), (sign * .046, -.08, 1.637), "head"),
            (f"lip_corner.{side}", (sign * .028, -.070, Z_MOUTH), (sign * .028, -.093, Z_MOUTH), "head"),
        ]
    specs += [
        ("lip_upper", (0, -.073, Z_MOUTH + .003), (0, -.105, Z_MOUTH + .003), "head"),
        ("lip_lower", (0, -.073, Z_MOUTH - .003), (0, -.105, Z_MOUTH - .003), "jaw"),
        ("tongue", (0, -.031, 1.570), (0, -.085, 1.570), "jaw"),
    ]
    return specs


def png_write(path, rgb):
    height, width, channels = rgb.shape
    assert channels == 3
    signature = b"\x89PNG\r\n\x1a\n"

    def chunk(kind, payload):
        return (struct.pack(">I", len(payload)) + kind + payload
                + struct.pack(">I", zlib.crc32(kind + payload)))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    pixels = b"".join(b"\0" + row.tobytes() for row in rgb[::-1])
    path.write_bytes(signature + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(pixels, 8)) + chunk(b"IEND", b""))


def create_atlas():
    """Derive pore, hair, iris and anatomical pigmentation into a shared UV atlas."""
    side = 1024
    axis = (np.arange(side) + .5) / side
    uu, vv = np.meshgrid(axis, axis)
    u = np.clip((uu - SKIN_U[0]) / (SKIN_U[1] - SKIN_U[0]), 0, 1)
    v = np.clip((vv - SKIN_V[0]) / (SKIN_V[1] - SKIN_V[0]), 0, 1)
    theta, z = (u - .5) * TAU, Z_MIN + v * (Z_MAX - Z_MIN)
    x = np.sin(theta) * .079
    tan = np.array([.493, .308, .235])
    bc = np.broadcast_to(tan, (side, side, 3)).copy()
    orm = np.broadcast_to([1., .51, .0], (side, side, 3)).copy()
    rng = np.random.default_rng(53104)
    grain = rng.normal(0, .0085, (side, side))
    periodic = .005 * np.sin(theta * 54.4 + z * 112) + .004 * np.sin(theta * 87.2 - z * 158)
    front = np.clip(np.cos(theta), 0, 1) ** .65

    def ng(a, center, spread):
        return np.exp(-((a - center) / spread) ** 2)

    cheek = ng(abs(x), .050, .022) * ng(z, 1.647, .017) * front
    nose = ng(x, 0, .017) * ng(z, 1.625, .018) * front
    orbit = ng(abs(x), X_EYE, .021) * ng(z, 1.673, .014) * front
    beard = ng(z, 1.558, .021) * front
    ear_shadow = ng(abs(theta), math.pi * .46, .26) * ng(z, 1.646, .065)
    bc += (grain + periodic)[..., None]
    bc += cheek[..., None] * np.array([.049, -.020, -.008])
    bc += nose[..., None] * np.array([.053, .009, .003])
    bc -= orbit[..., None] * np.array([.097, .070, .051])
    bc -= beard[..., None] * np.array([.043, .024, .008])
    bc -= ear_shadow[..., None] * np.array([.030, .023, .018])
    orm[..., 1] -= (cheek * .07 + nose * .05)
    orm[..., 1] += grain * 1.2
    for side_x, zh in ((-.013, 1.612), (.013, 1.612)):
        nostril = ng(x, side_x, .0048) * ng(z, zh, .0017) * front
        bc -= nostril[..., None] * np.array([.242, .170, .123])
    # Aged freckles, two tiny scars and mirrored natural skin asymmetry.
    for _ in range(46):
        fx = rng.choice([-1, 1]) * rng.uniform(.019, .062)
        fz = rng.uniform(1.633, 1.656)
        grain_spot = ng(x, fx, rng.uniform(.0005, .0014)) * ng(z, fz, rng.uniform(.0004, .0011)) * front
        bc -= grain_spot[..., None] * np.array([.119, .096, .070]) * rng.uniform(.20, .63)
    scar = ng(x, -.053 - (z - 1.639) * .62, .0010) * ng(z, 1.641, .010) * front
    bc += scar[..., None] * np.array([.118, .047, .026])
    port_scar = ng(x, .061 + (z - 1.665) * .38, .0011) * ng(z, 1.651, .008) * front
    bc -= port_scar[..., None] * np.array([.062, .074, .060])

    palette = {
        "lip": ((.366, .153, .123), .42), "lid": ((.164, .097, .077), .52),
        "mouth": ((.080, .020, .027), .49), "tooth": ((.842, .772, .673), .29),
        "tongue": ((.494, .183, .199), .45), "sclera": ((.815, .757, .680), .23),
        "iris": ((.11, .21, .20), .18), "hair": ((.075, .062, .066), .41),
        "brow": ((.122, .072, .061), .53), "ear_l": ((.495, .285, .226), .49),
        "ear_r": ((.499, .290, .222), .49),
    }
    for zone, (ua, ub, va, vb) in ATLAS.items():
        # Extend islands a few texels to survive bilinear filtering and mipmapping.
        ins = (uu > ua - .004) & (uu < ub + .004) & (vv > va - .004) & (vv < vb + .004)
        U = (uu[ins] - ua) / (ub - ua)
        V = (vv[ins] - va) / (vb - va)
        col, rough = palette[zone]
        col = np.broadcast_to(col, (ins.sum(), 3)).copy()
        n = grain[ins]
        if zone == "lip":
            ridges = np.sin(U * TAU * 29 + .51 * np.sin(V * 8)) * .013
            col += (ridges + n * .55)[..., None]
            col += np.sin(V * np.pi)[..., None] * [.113, .047, .032]
        elif zone == "iris":
            radius = np.hypot(U - .5, V - .5) * 2
            angle = np.arctan2(V - .5, U - .5)
            fibers = .5 + .18 * np.sin(angle * 27 + radius * 14) + .15 * np.sin(angle * 54 - radius * 4)
            amber = ng(radius, .52, .19)
            pupil = 1 / (1 + np.exp(-np.clip((radius - .36) * 91, -70, 70)))
            rim = 1 / (1 + np.exp(-np.clip((.94 - radius) * 49, -70, 70)))
            col = np.column_stack((.11 + .30 * amber, .24 + .18 * amber, .23 + .025 * amber))
            col *= (fibers * pupil * rim)[..., None]
            col += .019
        elif zone == "hair":
            blade = .042 * np.sin(U * TAU * 33 + V * 13 + np.sin(V * 9) * 1.3)
            strand = .019 * np.sin(U * TAU * 97 + (V ** 2) * 29 + np.sin(V * 12) * 2)
            sheen = .045 * ng(V, .53 + .13 * np.sin(U * TAU * 2), .24)
            col += (blade + strand + sheen + n * .4)[..., None]
            col += sheen[..., None] * [.14, .57, 1.0]
        elif zone == "brow":
            hatch = .023 * np.cos(U * TAU * 38 + V * 14)
            col += (hatch + n)[..., None]
        elif zone.startswith("ear"):
            radius = np.hypot(U - .5, V - .5) * 2
            col -= ng(radius, .27, .29)[..., None] * [.174, .135, .111]
            col += n[..., None]
        elif zone == "sclera":
            corners = np.abs(U - .5) ** 2 * 4
            col -= corners[..., None] * [.06, .112, .092]
            col += .02 * np.sin(V * np.pi)[..., None]
        else:
            col += (n * .65 + .021 * np.sin(V * math.pi))[..., None]
        bc[ins] = col
        orm[ins, 1] = rough + n * .4

    out = ROOT / "textures"
    out.mkdir(parents=True, exist_ok=True)
    for name, values in (("Face_BaseColor", bc), ("Face_ORM", orm)):
        png_write(out / f"{name}.png", np.rint(np.clip(values, 0, 1) * 255).astype(np.uint8))


def setup_material(material):
    if material.get("operative_atlas"):
        return
    for name in ("Face_BaseColor", "Face_ORM"):
        if not (ROOT / "textures" / f"{name}.png").is_file():
            create_atlas()
            break
    material.use_nodes = True
    nt = material.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (550, 40)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (260, 40)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Specular IOR Level"].default_value = .33
    bsdf.inputs["Subsurface Weight"].default_value = .04
    bsdf.inputs["Subsurface Radius"].default_value = (1, .36, .19)
    bsdf.inputs["Subsurface Scale"].default_value = .013
    uv = nt.nodes.new("ShaderNodeTexCoord")
    uv.location = (-650, 90)
    for index, (name, color_space) in enumerate((("Face_BaseColor", "sRGB"), ("Face_ORM", "Non-Color"))):
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(ROOT / "textures" / f"{name}.png"), check_existing=True)
        tex.image.colorspace_settings.name = color_space
        tex.image.pack()
        tex.image.filepath = f"//textures/{name}.png"
        tex.label = name
        tex.location = (-385, 100 - index * 290)
        nt.links.new(uv.outputs["UV"], tex.inputs["Vector"])
        if index == 0:
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        else:
            channels = nt.nodes.new("ShaderNodeSeparateColor")
            channels.location = (-40, -170)
            nt.links.new(tex.outputs["Color"], channels.inputs[0])
            nt.links.new(channels.outputs["Green"], bsdf.inputs["Roughness"])
            nt.links.new(channels.outputs["Blue"], bsdf.inputs["Metallic"])
    material.diffuse_color = (.215, .094, .057, 1)
    material["operative_atlas"] = True


class Mesh:
    def __init__(self):
        self.points = []
        self.uvs = []
        self.weights = []
        self.polys = []
        self.poly_uvs = []

    def point(self, xyz, uv, weights="head"):
        idx = len(self.points)
        self.points.append(xyz)
        self.uvs.append(uv)
        self.weights.append({weights: 1} if isinstance(weights, str) else weights)
        return idx

    def poly(self, polygon, uvs=None):
        self.polys.append(polygon)
        self.poly_uvs.append(uvs or [self.uvs[i] for i in polygon])

    def band(self, a, b, uv=None):
        size = len(a)
        for i in range(size):
            j = (i + 1) % size
            self.poly((a[i], a[j], b[j], b[i]), uv(i, j) if uv else None)

    def create(self, name, material, rig, collection):
        from rig import bind

        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.points, [], self.polys)
        mesh.update()
        uv = mesh.uv_layers.new(name="UVMap")
        for poly, face_uv in zip(mesh.polygons, self.poly_uvs):
            poly.use_smooth = True
            for li, coords in zip(poly.loop_indices, face_uv):
                uv.data[li].uv = coords
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(name, mesh)
        collection.objects.link(obj)
        obj.data.materials.append(material)
        bind(obj, rig, self.weights)
        return obj


def normalized(**weights):
    total = sum(weights.values())
    return {bone: value / total for bone, value in weights.items() if value > .0001}


def head_weights(point, jaw_boost=0):
    x, y, z = point
    side = "L" if x > 0 else "R"
    lower = 1 - smooth(1.553, 1.595, z)
    front = smooth(.005, -.073, y) * smooth(1.517, 1.541, z)
    jaw = clamp(.10 * lower * smooth(1.521, 1.550, z) + .85 * lower * front + jaw_boost)
    cheeks = .44 * gauss(abs(x), z, .046, 1.634, .016, .017) * smooth(.010, -.051, y)
    brows = .70 * gauss(abs(x), z, .033, 1.698, .021, .009) * smooth(.006, -.062, y)
    neck = (1 - smooth(1.522, 1.547, z)) * smooth(-.043, .016, y) * .7
    return normalized(**{"head": 1 - jaw - cheeks - brows - neck, "jaw": jaw,
                         f"cheek.{side}": cheeks, f"brow.{side}": brows, "neck": neck})


def mixed(a, b, t):
    bones = set(a) | set(b)
    return normalized(**{bone: lerp(a.get(bone, 0), b.get(bone, 0), t) for bone in bones})


def perimeter(i0, i1, j0, j1):
    return ([(i, j0) for i in range(i0, i1)] + [(i1, j) for j in range(j0, j1)]
            + [(i, j1) for i in range(i1, i0, -1)] + [(i0, j) for j in range(j1, j0, -1)])


def normalized_aperture(i, j, bounds):
    i0, i1, j0, j1 = bounds
    phi = math.atan2((j - .5 * (j0 + j1)) / (j1 - j0), (i - .5 * (i0 + i1)) / (i1 - i0))
    return math.cos(phi), math.sin(phi)


def eye_point(cx, u, s, amount):
    openness = .00615 if s >= 0 else .0038
    x = cx + u * (.0152 + .0031 * amount)
    z = Z_EYE + openness * s * (1 + .64 * amount) + (x - cx) * .10 * (1 if cx > 0 else -1)
    rx, ry, rz = EYE_RADIUS
    dot = ((x - cx) / rx) ** 2 + ((z - Z_EYE) / rz) ** 2
    y = Y_EYE - ry * math.sqrt(max(.08, 1 - dot)) - .0022 - .0018 * amount
    return x, y, z


def eye_patch(mesh, outer, samples, cx):
    side = "L" if cx > 0 else "R"
    rings = [outer]
    for patch, offset in enumerate((.92, .33, .0, -.11)):
        inner = []
        for outer_index, (u, s) in zip(outer, samples):
            old = mesh.points[outer_index]
            eye = eye_point(cx, u, s, offset)
            phase = (.68, .93, 1.0, 1.0)[patch]
            xyz = tuple(lerp(x, y, phase) for x, y in zip(old, eye))
            dx, zz = xyz[0] - cx, xyz[2] - Z_EYE
            rx, ry, rz = EYE_RADIUS
            orbit = (dx / rx) ** 2 + (zz / rz) ** 2
            if orbit < 1.0 and patch != 3:
                xyz = (xyz[0], min(xyz[1], Y_EYE - ry * math.sqrt(1 - orbit) - .0024), xyz[2])
            if patch == 3:
                xyz = (xyz[0], xyz[1] + .0026, xyz[2])
            influence = (.91, .98, 1.0, 1.0)[patch] * smooth(0, .50, abs(s))
            pose = mixed(head_weights(xyz), {f"lid_{'upper' if s >= 0 else 'lower'}.{side}": 1}, influence)
            eye_uv = skin_uv(math.asin(max(-1, min(1, eye[0] / .079))), eye[2])
            point_uv = tuple(lerp(a, b, phase) for a, b in zip(mesh.uvs[outer_index], eye_uv))
            inner.append(mesh.point(xyz, point_uv, pose))
        if patch < 2:
            mesh.band(rings[-1], inner)
        else:
            mesh.band(rings[-1], inner, lambda i, j: (
                tile("lid", samples[i][0] * .48 + .5, .84),
                tile("lid", samples[j][0] * .48 + .5, .84),
                tile("lid", samples[j][0] * .48 + .5, .12),
                tile("lid", samples[i][0] * .48 + .5, .12),
            ))
        rings.append(inner)
    cap = mesh.point((cx, Y_EYE + .010, Z_EYE), tile("lid", .5, .5))
    for i in range(len(rings[-1])):
        mesh.poly((rings[-1][i], rings[-1][(i + 1) % len(rings[-1])], cap),
                  [tile("lid", .17, .17), tile("lid", .75, .17), tile("lid", .5, .5)])


def lip_point(u, s, patch):
    upper = s >= 0
    cupid = .00155 * (g(abs(u), .27, .24) - .7 * g(u, 0, .19))
    if patch == 0:
        x = u * .0324
        z = Z_MOUTH + (.0072 if upper else .0070) * s + cupid * max(0, s)
        y = -.0890 + .0078 * u * u - .0012 * s
    elif patch == 1:
        x = u * .0299
        z = Z_MOUTH + (.0021 if upper else .0020) * s + cupid * max(0, s) * .64
        y = -.0987 + .0132 * u * u - .0006 * s
    elif patch == 2:
        x = u * .0295
        z = Z_MOUTH - .00023 * s + cupid * max(0, s) * .03
        y = -.0966 + .0104 * u * u
    else:
        x = u * .024
        z = Z_MOUTH + (.0085 if upper else .011) * s
        y = -.068 + .0020 * u * u
    return x, y, z


def lip_pose(u, s):
    side = "L" if u > 0 else "R"
    corner = smooth(.38, .98, abs(u))
    bone = "lip_upper" if s >= 0 else "lip_lower"
    return {bone: 1 - corner, f"lip_corner.{side}": corner}


def mouth_patch(mesh, outer, samples):
    previous = outer
    for patch in range(4):
        current = []
        for u, s in samples:
            p = lip_point(u, s, patch)
            uv = skin_uv(math.asin(p[0] / .077), p[2])
            weights = mixed(head_weights(p), lip_pose(u, s), .57 if patch == 0 else 1)
            current.append(mesh.point(p, uv, weights))
        if patch == 0:
            mesh.band(previous, current)
        else:
            zone = "lip" if patch < 3 else "mouth"
            a, b = ((.89, .55), (.55, .18), (.17, .81))[patch - 1]

            def uv(i, j):
                ui, si = samples[i]
                uj, sj = samples[j]
                li, lj = (.5 if si >= 0 else 0), (.5 if sj >= 0 else 0)
                return (tile(zone, ui * .48 + .5, li + a * .45),
                        tile(zone, uj * .48 + .5, lj + a * .45),
                        tile(zone, uj * .48 + .5, lj + b * .45),
                        tile(zone, ui * .48 + .5, li + b * .45))

            mesh.band(previous, current, uv)
        previous = current
    cap = mesh.point((0, -.051, Z_MOUTH - .002), tile("mouth", .5, .5), normalized(head=.5, jaw=.5))
    for i in range(len(previous)):
        mesh.poly((previous[i], previous[(i + 1) % len(previous)], cap),
                  [tile("mouth", .2, .2), tile("mouth", .8, .2), tile("mouth", .5, .5)])


def make_head(rig, collection, material, lod):
    sectors = (96, 78, 54)[lod]
    elevations = (72, 60, 44)[lod]
    thetas = [(-.5 + i / sectors) * TAU for i in range(sectors + 1)]
    zs = [lerp(Z_MIN, Z_MAX, i / elevations) for i in range(elevations + 1)]
    mesh = Mesh()
    rows = []
    nearest = lambda values, target: min(range(len(values)), key=lambda i: abs(values[i] - target))
    apertures = {
        "L": (.145, .662, 1.657, 1.692),
        "R": (-.662, -.145, 1.657, 1.692),
        "mouth": (-.56, .56, 1.560, 1.610),
    }
    apertures = {
        tag: (nearest(thetas, a), nearest(thetas, b), nearest(zs, c), nearest(zs, d))
        for tag, (a, b, c, d) in apertures.items()
    }
    for j, z in enumerate(zs):
        row = []
        for i, theta in enumerate(thetas[:-1]):
            inside = any(a < i < b and c < j < d for a, b, c, d in apertures.values())
            if inside:
                row.append(None)
                continue
            xyz = skin_point(theta, z)
            row.append(mesh.point(xyz, skin_uv(theta, z), head_weights(xyz)))
        rows.append(row)
    for j in range(elevations):
        for i in range(sectors):
            if any(a <= i < b and c <= j < d for a, b, c, d in apertures.values()):
                continue
            ij = ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))
            mesh.poly(tuple(rows[k][n % sectors] for n, k in ij), [skin_uv(thetas[n], zs[k]) for n, k in ij])
    for j in (0, elevations):
        z = zs[j]
        core = mesh.point((0, .005, z), skin_uv(0, z), "neck" if j == 0 else "head")
        for i in range(sectors):
            mesh.poly((rows[j][i], rows[j][(i + 1) % sectors], core))
    for tag, bounds in apertures.items():
        border = perimeter(*bounds)
        outer = [rows[j][i] for i, j in border]
        samples = [normalized_aperture(i, j, bounds) for i, j in border]
        if tag == "mouth":
            mouth_patch(mesh, outer, samples)
        else:
            eye_patch(mesh, outer, samples, X_EYE if tag == "L" else -X_EYE)
    return mesh.create(f"Head sculpt LOD{lod}", material, rig, collection)


def ellipsoid(mesh, center, radii, zone, weights, sectors=20, rings=12, rotation=0):
    rows, cx, cy, cz = [], *center
    rx, ry, rz = radii
    bottom = mesh.point((cx, cy, cz - rz), tile(zone, .5, .0), weights)
    top = mesh.point((cx, cy, cz + rz), tile(zone, .5, 1), weights)
    for i in range(1, rings):
        phi = -math.pi / 2 + math.pi * i / rings
        row = []
        for j in range(sectors):
            theta = j / sectors * TAU + rotation
            p = (cx + rx * math.cos(theta) * math.cos(phi),
                 cy + ry * math.sin(theta) * math.cos(phi), cz + rz * math.sin(phi))
            row.append(mesh.point(p, tile(zone, j / sectors, i / rings), weights))
        if rows:
            mesh.band(rows[-1], row, lambda a, b: (
                tile(zone, a / sectors, (i - 1) / rings), tile(zone, (a + 1) / sectors, (i - 1) / rings),
                tile(zone, (a + 1) / sectors, i / rings), tile(zone, a / sectors, i / rings)))
        rows.append(row)
    for i in range(sectors):
        j = (i + 1) % sectors
        mesh.poly((bottom, rows[0][j], rows[0][i]))
        mesh.poly((top, rows[-1][i], rows[-1][j]))


def iris(mesh, x, bone, sectors, rings):
    rx, ry, rz = EYE_RADIUS
    radius = .00655
    center = mesh.point((x, Y_EYE - ry - .0005, Z_EYE), tile("iris", .5, .5), bone)
    previous = None
    for i in range(1, rings + 1):
        r = i / rings
        current = []
        for j in range(sectors):
            angle = j / sectors * TAU
            X = math.cos(angle) * r
            Z = math.sin(angle) * r
            px, pz = X * radius, Z * radius
            py = Y_EYE - ry * math.sqrt(1 - (px / rx) ** 2 - (pz / rz) ** 2) - .00046
            current.append(mesh.point((x + px, py, Z_EYE + pz), tile("iris", .5 + .48 * X, .5 + .48 * Z), bone))
        if previous:
            mesh.band(previous, current)
        else:
            for j in range(sectors):
                mesh.poly((center, current[(j + 1) % sectors], current[j]))
        previous = current


def make_eyes(rig, collection, material, lod):
    mesh = Mesh()
    for side, x in (("L", X_EYE), ("R", -X_EYE)):
        eye = f"eye.{side}"
        ellipsoid(mesh, (x, Y_EYE, Z_EYE), EYE_RADIUS, "sclera", eye,
                  (28, 22, 16)[lod], (16, 12, 9)[lod])
        iris(mesh, x, eye, (36, 24, 20)[lod], (5, 4, 3)[lod])
    return mesh.create(f"Eyeballs and irises LOD{lod}", material, rig, collection)


def make_ear(mesh, side, lod):
    sign = 1 if side == "L" else -1
    zone = "ear_l" if sign == 1 else "ear_r"
    cy, cz = .006, 1.644
    sectors, rings = (28, 20, 16)[lod], (6, 5, 4)[lod]
    tip = mesh.point((sign * .087, cy, cz), tile(zone, .5, .5))
    previous = None
    for i in range(1, rings + 1):
        r = i / rings
        current = []
        for j in range(sectors):
            a = j / sectors * TAU
            y = cy + r * (.0145 * math.cos(a) + .0056 * math.sin(a))
            z = cz + r * (.0245 * math.sin(a) - .002 * math.cos(a))
            helix = .0101 * g(r, .83, .16) * (.75 + .25 * math.sin(a))
            anti = .0049 * g(r, .53, .14) * g(math.cos(a), .11, .59)
            x = sign * (.086 + helix + anti - .0085 * r ** 3 + .004 * math.sin(a) * r)
            current.append(mesh.point((x, y, z), tile(zone, .5 + .48 * r * math.cos(a), .5 + .48 * r * math.sin(a))))
        if previous:
            mesh.band(previous, current)
        else:
            for j in range(sectors):
                mesh.poly((tip, current[j], current[(j + 1) % sectors]))
        previous = current
    back = mesh.point((sign * .0725, cy + .001, cz), tile(zone, .51, .52))
    for j in range(sectors):
        mesh.poly((back, previous[(j + 1) % sectors], previous[j]))
    ellipsoid(mesh, (sign * .087, -.005, 1.639), (.0045, .0045, .0075), zone, "head", 10, 6)


def make_mouth_details(rig, collection, material, lod):
    mesh = Mesh()
    for lower in (False, True):
        z = Z_MOUTH + (.0023 if not lower else -.0045)
        bone = "head" if not lower else "jaw"
        for i in range(-4, 4):
            t = i + .5
            x = t * .0051
            y = -.0838 + abs(t) ** 1.9 * .00082
            # Front incisors have flatter crowns, canine tips taper gradually.
            ellipsoid(mesh, (x, y, z + abs(t) * .00024),
                      (.0027 if abs(t) < 2 else .00255, .0023, .0036 if abs(t) < 2.6 else .003),
                      "tooth", bone, (13, 10, 8)[lod], (7, 5, 4)[lod])
    ellipsoid(mesh, (0, -.0619, 1.5730), (.0149, .0180, .0038), "tongue", "tongue",
              (18, 14, 10)[lod], (9, 7, 5)[lod])
    return mesh.create(f"Dentition and tongue LOD{lod}", material, rig, collection)


def make_brows(rig, collection, material, lod):
    mesh = Mesh()
    count = (19, 15, 12)[lod]
    for side, sign in (("L", 1), ("R", -1)):
        previous = None
        for n in range(count + 1):
            t = n / count
            x = sign * lerp(.013, .057, t)
            z = 1.6985 + .0060 * math.sin(t * math.pi * 1.16) - .0015 * t
            thickness = .0039 * (math.sin(math.pi * clamp(t * .87 + .10)) ** .74) * (1 - t * .52)
            shape = []
            for row in range(4):
                v = row / 3
                pz = z + (v - .36) * thickness
                theta = math.asin(x / interp_profile(pz, 1))
                px, py, pz = skin_point(theta, pz)
                shape.append(mesh.point((px, py - .0008 - .0002 * math.sin(v * math.pi), pz),
                                        tile("brow", t, v), f"brow.{side}"))
            if previous:
                for row in range(3):
                    mesh.poly((previous[row], shape[row], shape[row + 1], previous[row + 1]))
            previous = shape
    return mesh.create(f"Natural eyebrows LOD{lod}", material, rig, collection)


def surface_hair(theta, t):
    front = max(0, math.cos(theta))
    back = max(0, -math.cos(theta))
    asymmetric = .014 * g(theta, -.88, .40) - .010 * g(theta, .5, .31)
    line = 1.693 + .052 * front ** 1.8 - .045 * back ** .72 + asymmetric
    swept = .56 * math.sin(math.pi * t * .92) * (t + .26) * (1 if theta > -1.3 else -.37)
    lock = .0015 * math.sin(theta * 13 + t * 8.5) * max(0, math.cos(theta * .60)) * math.sin(math.pi * t)
    h = lerp(line, 1.790, t)
    x, y, _ = skin_point(theta + swept, h)
    scale = 1.023 + math.sin(math.pi * t) * .026
    extra_x = math.sin(theta + swept) * lock
    extra_y = -math.cos(theta + swept) * lock
    z = min(1.7993, h + .0035 + .0058 * t)
    return x * scale + extra_x, (y - .005) * scale + .005 + extra_y, z


def make_hair(rig, collection, material, lod):
    mesh = Mesh()
    segments, strips = (78, 54, 36)[lod], (22, 16, 10)[lod]
    previous = None
    for i in range(strips + 1):
        t = i / strips
        row = []
        for j in range(segments):
            u = j / segments
            a = -math.pi + TAU * u
            row.append(mesh.point(surface_hair(a, t), tile("hair", u, t)))
        if previous:
            mesh.band(previous, row, lambda a, b: (
                tile("hair", a / segments, (i - 1) / strips), tile("hair", (a + 1) / segments, (i - 1) / strips),
                tile("hair", (a + 1) / segments, t), tile("hair", a / segments, t)))
        else:
            inner = []
            for j, coord in enumerate(row):
                x, y, z = mesh.points[coord]
                inner.append(mesh.point((x * .963, y * .952 + .0004, z + .003), tile("hair", j / segments, .002)))
            mesh.band(inner, row)
        previous = row
    cap = mesh.point((0, .004, 1.800), tile("hair", .51, .992))
    for j in range(segments):
        mesh.poly((previous[j], previous[(j + 1) % segments], cap))
    # Low relief broken quiff ridges share the scalp material and silhouette.
    for line in range((12, 8, 5)[lod]):
        t0 = .026 + .014 * (line % 3)
        theta = -.78 + line / max(1, (12, 8, 5)[lod] - 1) * 1.77
        if line == (12, 8, 5)[lod] // 2:
            continue
        old = None
        for i in range(20 if lod == 0 else 13):
            p = i / (19 if lod == 0 else 12)
            t = lerp(t0, .68 - .15 * (line % 4) / 3, p)
            ridge = math.sin(math.pi * p) ** .82
            width = .038 * (.22 + .78 * ridge)
            cur = []
            for j in range(5):
                s = j / 4
                a = theta + (s - .5) * width + .26 * p
                x, y, z = surface_hair(a, t)
                bend = .0027 * math.sin(math.pi * s) * ridge
                x += bend * math.sin(a)
                y -= bend * math.cos(a)
                z += bend * .75
                cur.append(mesh.point((x, y, z), tile("hair", (a + math.pi) / TAU, t)))
            if old:
                for j in range(4):
                    mesh.poly((old[j], old[j + 1], cur[j + 1], cur[j]))
            old = cur
    return mesh.create(f"Swept hair LOD{lod}", material, rig, collection)


def make_implant(rig, collection, materials, lod):
    parts = []
    for category, segment in [
        ("trim", [(1.659, .000, .0058), (1.650, -.002, .0040), (1.643, -.003, .0030)]),
        ("accent", [(1.659, -.001, .0033), (1.650, -.003, .0023), (1.643, -.004, .0019)]),
    ]:
        mesh = Mesh()
        for z, y, radius in segment:
            x = .096 if category == "trim" else .099
            ellipsoid(mesh, (x, y, z), (.0028, radius, .0031 if category == "trim" else .0018),
                      "tooth", "head", 14 if lod == 0 else 10, 7 if lod == 0 else 5)
        parts.append(mesh.create(f"Temple interface {category} LOD{lod}", materials[category], rig, collection))
    return parts


def build_face(rig, materials, collection, lod):
    material = materials["face"]
    setup_material(material)
    ears = Mesh()
    for side in ("L", "R"):
        make_ear(ears, side, lod)
    assets = [
        make_head(rig, collection, material, lod),
        make_eyes(rig, collection, material, lod),
        make_mouth_details(rig, collection, material, lod),
        make_brows(rig, collection, material, lod),
        make_hair(rig, collection, material, lod),
        ears.create(f"Ears LOD{lod}", material, rig, collection),
    ]
    assets.extend(make_implant(rig, collection, materials, lod))
    return assets


def build_face_actions(rig):
    """Store reusable facial controls as editable two-sample pose actions."""
    initial = rig.animation_data.action if rig.animation_data else None
    animation = rig.animation_data_create()
    actions = []
    poses = {**EXPRESSIONS, **individual_controls()}
    for name, transforms in poses.items():
        action = bpy.data.actions.new(f"face_{name}")
        action.use_fake_user = True
        animation.action = action
        for bone in rig.pose.bones:
            # Explicit neutral transforms keep each exported pose independent.
            if bone.name not in FACE_BONES:
                continue
            data = transforms.get(bone.name, {})
            bone.rotation_mode = "XYZ"
            bone.location = data.get("location", (0, 0, 0))
            bone.rotation_euler = tuple(math.radians(v) for v in data.get("rotation", (0, 0, 0)))
            for frame in (1, 2):
                bone.keyframe_insert(data_path="location", frame=frame, group=bone.name)
                bone.keyframe_insert(data_path="rotation_euler", frame=frame, group=bone.name)
        action["face_control"] = name
        action["role"] = "facial pose"
        action.asset_mark()
        action.asset_data.description = f"Tessera facial pose: {name.replace('_', ' ')}"
        actions.append(action)
    for bone_name in FACE_BONES:
        bone = rig.pose.bones.get(bone_name)
        if bone:
            bone.location = (0, 0, 0)
            bone.rotation_euler = (0, 0, 0)
    animation.action = initial
    return actions


if __name__ == "__main__":
    create_atlas()
