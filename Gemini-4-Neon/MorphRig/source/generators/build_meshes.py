#!/usr/bin/env python3
"""Procedural high-craft mesh, UV, material, and multi-LOD builder for MorphRig Operative (Kestrel)."""

import math
from pathlib import Path
import bpy
import bmesh
from mathutils import Matrix, Vector

from rig_schema import (
    ANKLE_L, ANKLE_R, BALL_L, BALL_R, ELBOW_L, ELBOW_R,
    EYE_CENTER_L, EYE_CENTER_R, EYE_RADIUS, HEAD_CENTER,
    HIP_L, HIP_R, JAW_PIVOT, KNEE_L, KNEE_R, MATERIAL_SLOTS,
    MOUTH_CENTER, SHOULDER_L, SHOULDER_R, TOE_L, TOE_R,
    WRIST_L, WRIST_R, _arm_basis, _lerp3, _pt_add, build_def_bone_specs,
)

ROOT = Path(__file__).resolve().parents[2]
TEX_DIR = ROOT / "source" / "textures"


# =============================================================================
# Materials (7 Slots + Team Variant B)
# =============================================================================

def _load_image(filename: str, colorspace: str = "sRGB"):
    path = TEX_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"Missing generated texture: {path}")
    img = bpy.data.images.load(str(path), check_existing=True)
    img.colorspace_settings.name = colorspace
    img.filepath = f"//textures/{filename}"
    return img


def _make_pbr_material(
    name: str,
    base_tex: str,
    orm_tex: str | None = None,
    normal_tex: str | None = None,
    emissive_tex: str | None = None,
    emissive_strength: float = 0.0,
    normal_strength: float = 1.0,
    subsurface: float = 0.0,
    coat: float = 0.0,
    default_roughness: float = 0.5,
    default_metallic: float = 0.0,
):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (500, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (180, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    bsdf.inputs["Roughness"].default_value = default_roughness
    bsdf.inputs["Metallic"].default_value = default_metallic
    if subsurface > 0.0 and "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = subsurface
        if "Subsurface Scale" in bsdf.inputs:
            bsdf.inputs["Subsurface Scale"].default_value = 0.008
    if coat > 0.0 and "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat
        if "Coat Roughness" in bsdf.inputs:
            bsdf.inputs["Coat Roughness"].default_value = 0.05

    tex_bc = nt.nodes.new("ShaderNodeTexImage")
    tex_bc.location = (-520, 260)
    tex_bc.image = _load_image(base_tex, "sRGB")

    if orm_tex:
        tex_orm = nt.nodes.new("ShaderNodeTexImage")
        tex_orm.location = (-520, -40)
        tex_orm.image = _load_image(orm_tex, "Non-Color")
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        sep.location = (-220, -40)
        nt.links.new(tex_orm.outputs["Color"], sep.inputs["Color"])
        # Multiply AO into BaseColor gently (factor 0.45)
        mix_ao = nt.nodes.new("ShaderNodeMix")
        mix_ao.data_type = "RGBA"
        mix_ao.blend_type = "MULTIPLY"
        mix_ao.inputs["Factor"].default_value = 0.45
        mix_ao.location = (-80, 220)
        nt.links.new(tex_bc.outputs["Color"], mix_ao.inputs["A"])
        nt.links.new(sep.outputs["Red"], mix_ao.inputs["B"])
        nt.links.new(mix_ao.outputs["Result"], bsdf.inputs["Base Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    else:
        nt.links.new(tex_bc.outputs["Color"], bsdf.inputs["Base Color"])

    if normal_tex:
        tex_nrm = nt.nodes.new("ShaderNodeTexImage")
        tex_nrm.location = (-520, -340)
        tex_nrm.image = _load_image(normal_tex, "Non-Color")
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (-160, -340)
        nmap.inputs["Strength"].default_value = normal_strength
        nt.links.new(tex_nrm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    if emissive_tex and emissive_strength > 0.0:
        tex_em = nt.nodes.new("ShaderNodeTexImage")
        tex_em.location = (-520, -620)
        tex_em.image = _load_image(emissive_tex, "sRGB")
        nt.links.new(tex_em.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emissive_strength

    return mat


def create_pbr_materials() -> list:
    """Create the 7 active character materials + alternate Team B variant material."""
    mats = [
        _make_pbr_material(
            "MI_Operative_Skin",
            "T_Skin_BaseColor.png",
            orm_tex="T_Skin_ORM.png",
            normal_tex="T_Skin_Normal.png",
            normal_strength=0.65,
            subsurface=0.14,
        ),
        _make_pbr_material(
            "MI_Operative_Eyes",
            "T_Eyes_BaseColor.png",
            orm_tex="T_Eyes_ORM.png",
            coat=0.85,
        ),
        _make_pbr_material(
            "MI_Operative_Hair",
            "T_Hair_BaseColor.png",
            orm_tex="T_Hair_ORM.png",
            normal_tex="T_Hair_Normal.png",
            normal_strength=0.9,
        ),
        _make_pbr_material(
            "MI_Operative_Mouth",
            "T_Mouth_BaseColor.png",
            orm_tex="T_Mouth_ORM.png",
            coat=0.35,
        ),
        _make_pbr_material(
            "MI_Operative_Suit",
            "T_Suit_BaseColor.png",
            orm_tex="T_Suit_ORM.png",
            normal_tex="T_Suit_Normal.png",
            normal_strength=0.85,
        ),
        _make_pbr_material(
            "MI_Operative_ArmorCyber",
            "T_Armor_BaseColor.png",
            orm_tex="T_Armor_ORM.png",
            normal_tex="T_Armor_Normal.png",
            emissive_tex="T_Armor_Emissive.png",
            emissive_strength=1.4,
            normal_strength=1.0,
        ),
        _make_pbr_material(
            "MI_Operative_TeamAccent",
            "T_TeamA_BaseColor.png",
            orm_tex="T_Team_ORM.png",
            normal_tex="T_Team_Normal.png",
            emissive_tex="T_TeamA_Emissive.png",
            emissive_strength=2.6,
            normal_strength=0.5,
        ),
    ]
    # Also create Team Variant B ready for instant 1-click swap in Blender
    mat_b = _make_pbr_material(
        "MI_Operative_TeamAccent_B",
        "T_TeamB_BaseColor.png",
        orm_tex="T_Team_ORM.png",
        normal_tex="T_Team_Normal.png",
        emissive_tex="T_TeamB_Emissive.png",
        emissive_strength=2.6,
        normal_strength=0.5,
    )
    mat_b.use_fake_user = True
    return mats


# =============================================================================
# BMesh Lofting & Hard-Surface Helpers (with Clean UVs & Region Tagging)
# =============================================================================

MAT_SKIN = 0
MAT_EYES = 1
MAT_HAIR = 2
MAT_MOUTH = 3
MAT_SUIT = 4
MAT_ARMOR = 5
MAT_TEAM = 6


def _add_loft_tube(
    bm: bmesh.types.BMesh,
    uv_layer,
    part_layer,
    rings: list[list[tuple[float, float, float]]],
    mat_idx: int,
    part_id: int,
    uv_rect: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0),
    closed_u: bool = True,
    cap_start: bool = False,
    cap_end: bool = False,
    smooth: bool = True,
) -> list[list[bmesh.types.BMVert]]:
    """Create a clean quad tube from rings[r][c] with explicit UVs and part tag."""
    u0, v0, u1, v1 = uv_rect
    n_rings = len(rings)
    n_cols = len(rings[0])
    v_grid: list[list[bmesh.types.BMVert]] = []

    for r in range(n_rings):
        row = []
        for c in range(n_cols):
            v = bm.verts.new(rings[r][c])
            v[part_layer] = part_id
            row.append(v)
        v_grid.append(row)

    c_limit = n_cols if closed_u else (n_cols - 1)
    for r in range(n_rings - 1):
        va = v0 + (v1 - v0) * (r / max(1, n_rings - 1))
        vb = v0 + (v1 - v0) * ((r + 1) / max(1, n_rings - 1))
        for c in range(c_limit):
            cn = (c + 1) % n_cols
            ua = u0 + (u1 - u0) * (c / max(1, c_limit))
            ub = u0 + (u1 - u0) * ((c + 1) / max(1, c_limit))
            verts = (v_grid[r][c], v_grid[r][cn], v_grid[r + 1][cn], v_grid[r + 1][c])
            try:
                f = bm.faces.new(verts)
            except ValueError:
                continue
            f.material_index = mat_idx
            f.smooth = smooth
            uvs = ((ua, va), (ub, va), (ub, vb), (ua, vb))
            for lp, uv in zip(f.loops, uvs):
                lp[uv_layer].uv = uv

    if cap_start:
        center = Vector((0.0, 0.0, 0.0))
        for v in v_grid[0]:
            center += v.co
        center /= len(v_grid[0])
        cv = bm.verts.new(center)
        cv[part_layer] = part_id
        for c in range(n_cols):
            cn = (c + 1) % n_cols
            try:
                f = bm.faces.new((v_grid[0][cn], v_grid[0][c], cv))
                f.material_index = mat_idx
                f.smooth = smooth
                for lp in f.loops:
                    lp[uv_layer].uv = ((u0 + u1) * 0.5, v0)
            except ValueError:
                pass

    if cap_end:
        center = Vector((0.0, 0.0, 0.0))
        for v in v_grid[-1]:
            center += v.co
        center /= len(v_grid[-1])
        cv = bm.verts.new(center)
        cv[part_layer] = part_id
        for c in range(n_cols):
            cn = (c + 1) % n_cols
            try:
                f = bm.faces.new((v_grid[-1][c], v_grid[-1][cn], cv))
                f.material_index = mat_idx
                f.smooth = smooth
                for lp in f.loops:
                    lp[uv_layer].uv = ((u0 + u1) * 0.5, v1)
            except ValueError:
                pass

    return v_grid


def _add_beveled_box(
    bm: bmesh.types.BMesh,
    uv_layer,
    part_layer,
    center: tuple[float, float, float],
    size: tuple[float, float, float],
    rot_mat: Matrix,
    mat_idx: int,
    part_id: int,
    bevel: float = 0.004,
    uv_rect: tuple[float, float, float, float] = (0.0, 0.0, 0.5, 0.5),
    segments: int = 1,
):
    """Create a cleanly beveled hard-surface plate/box with box-projected UVs."""
    sx, sy, sz = size
    res = bmesh.ops.create_cube(bm, size=1.0)
    verts = res["verts"]
    for v in verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    edges = list({e for v in verts for e in v.link_edges})
    if bevel > 0.0 and segments > 0:
        b_res = bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=bevel,
            offset_type="OFFSET",
            segments=segments,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        verts = [v for v in (set(verts) | set(b_res.get("verts", []))) if v.is_valid]

    # Collect all connected faces & verts of this newly created island
    faces = list({f for v in verts if v.is_valid for f in v.link_faces if f.is_valid})
    all_verts = list({v for f in faces for v in f.verts if v.is_valid})
    c_vec = Vector(center)
    u0, v0, u1, v1 = uv_rect
    for v in all_verts:
        v.co = (rot_mat @ v.co) + c_vec
        v[part_layer] = part_id
    for f in faces:
        f.material_index = mat_idx
        f.smooth = False
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for lp in f.loops:
            p = lp.vert.co - c_vec
            if az >= ax and az >= ay:
                uu, vv = p.x / max(sx, 0.02) + 0.5, p.y / max(sy, 0.02) + 0.5
            elif ay >= ax:
                uu, vv = p.x / max(sx, 0.02) + 0.5, p.z / max(sz, 0.02) + 0.5
            else:
                uu, vv = p.y / max(sy, 0.02) + 0.5, p.z / max(sz, 0.02) + 0.5
            lp[uv_layer].uv = (
                u0 + (u1 - u0) * max(0.0, min(1.0, uu)),
                v0 + (v1 - v0) * max(0.0, min(1.0, vv)),
            )
    return all_verts


def _add_cylinder(
    bm: bmesh.types.BMesh,
    uv_layer,
    part_layer,
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    r0: float,
    r1: float,
    segs: int,
    rings_n: int,
    mat_idx: int,
    part_id: int,
    uv_rect=(0.0, 0.0, 1.0, 1.0),
    cap_start=True,
    cap_end=True,
    smooth=True,
):
    a = Vector(p0)
    b = Vector(p1)
    d = b - a
    L = d.length
    if L < 1e-6:
        return []
    z_ax = d.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(z_ax.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    x_ax = ref.cross(z_ax).normalized()
    y_ax = z_ax.cross(x_ax).normalized()

    rings = []
    for ir in range(rings_n + 1):
        t = ir / max(1, rings_n)
        c = a.lerp(b, t)
        rad = r0 * (1.0 - t) + r1 * t
        ring = []
        for ic in range(segs):
            ang = 2.0 * math.pi * ic / segs
            pt = c + x_ax * (math.cos(ang) * rad) + y_ax * (math.sin(ang) * rad)
            ring.append((pt.x, pt.y, pt.z))
        rings.append(ring)
    return _add_loft_tube(bm, uv_layer, part_layer, rings, mat_idx, part_id, uv_rect, True, cap_start, cap_end, smooth)


# Part IDs for surgical skinning & facial shape key targeting
PART_HEAD_SKIN = 10
PART_UPPER_LID_L = 11
PART_LOWER_LID_L = 12
PART_UPPER_LID_R = 13
PART_LOWER_LID_R = 14
PART_MOUTH_BAG = 15
PART_EYE_L = 16
PART_EYE_R = 17
PART_TEETH_UPPER = 18
PART_TEETH_LOWER = 19
PART_TONGUE = 20
PART_BROW_L = 21
PART_BROW_R = 22
PART_LASH_L = 23
PART_LASH_R = 24
PART_HAIR_STATIC = 25
PART_HAIR_SEC = 26

PART_TORSO_SUIT = 30
PART_LEG_L = 31
PART_LEG_R = 32
PART_BOOT_L = 33
PART_BOOT_R = 34
PART_ARM_L_SLEEVE = 35
PART_ARM_L_SKIN = 36
PART_HAND_L = 37
PART_ARM_R_SLEEVE = 38
PART_ARM_R_CYBER = 39
PART_HAND_R = 40

PART_CHEST_ARMOR = 50
PART_SHOULDER_L = 51
PART_SHOULDER_R = 52
PART_BELT = 53
PART_KNEE_L = 54
PART_KNEE_R = 55
PART_SEC_CABLE = 56

PART_PROP_EMITTER = 60
PART_PROP_BLADE = 61
PART_PROP_CELL = 62
PART_PROP_BEACON = 63


# =============================================================================
# 1. Sculpted Anatomical Head, Open Eyelids, Lips + Mouth Cavity, Eyes, Teeth, Tongue, Hair
# =============================================================================

def _head_surface_point(theta: float, v_t: float) -> tuple[float, float, float]:
    """Parametric sculpted human head & neck surface.
    theta = 0 is FRONT (-Y); theta = +pi/2 is Character Left (+X); theta = +/-pi is BACK (+Y).
    v_t in [0, 1] maps from neck base (Z = 1.488) to cranium crown (Z = 1.795).
    """
    z = 1.488 + v_t * 0.307
    sin_t = math.sin(theta)
    cos_t = math.cos(theta)  # +1 at front face, -1 at back of skull
    front = max(0.0, cos_t)

    # Base horizontal radius profile (X width vs Y depth) with proper anatomical jawline & chin below Z=1.628 lips!
    if z < 1.568:
        nt = (z - 1.488) / 0.080
        rx = 0.068 * (1.0 - nt) ** 1.5 + 0.048
        ry_f = 0.056 * (1.0 - nt) ** 1.3 + 0.048
        ry_b = 0.058 * (1.0 - nt) ** 1.3 + 0.052
        y_off = 0.004 * (1.0 - nt)
        if z > 1.545:
            jt = (z - 1.545) / 0.023
            jt = jt * jt * (3.0 - 2.0 * jt)
            ry_f = ry_f * (1.0 - jt) + 0.074 * jt
            rx = rx * (1.0 - jt) + 0.050 * jt
    else:
        # Chin (1.568) -> Jaw (1.600) -> Mouth (1.628) -> Nose (1.656) -> Eyes (1.690) -> Crown (1.795)
        ht = min(1.0, max(0.0, (z - 1.568) / 0.227))
        if ht < 0.58:
            ft = ht / 0.58
            rx = 0.036 + 0.041 * (math.sin(ft * math.pi * 0.54) ** 0.68)
            ry_f = 0.076 + 0.022 * math.sin(ft * math.pi * 0.65)
            ry_b = 0.056 + 0.042 * (ft ** 0.85)
        else:
            dt = (ht - 0.58) / 0.42
            dome = math.sqrt(max(0.0001, 1.0 - dt * dt))
            rx = 0.077 * dome
            ry_f = 0.097 * dome
            ry_b = 0.099 * dome
        if ht < 0.34:
            jaw_t = 1.0 - ht / 0.34
            rx *= (1.0 - 0.28 * jaw_t * jaw_t * (0.35 + 0.65 * front))
        y_off = -0.004

    ry = ry_f if cos_t >= 0.0 else ry_b
    x = rx * sin_t
    y = y_off - ry * cos_t  # front is -Y

    # Clean sub-chin neck carve strictly below Z=1.568
    if z < 1.568 and z > 1.522 and cos_t > 0.0:
        sub_chin = math.exp(-((z - 1.548) / 0.014) ** 2) * (front ** 1.6)
        y += 0.015 * sub_chin

    # --- Facial Anatomical Sculpting ---
    # 1. Defined sculpted chin pad & mentolabial crease beneath lower lip!
    chin_g = math.exp(-((x / 0.022) ** 2 + ((z - 1.588) / 0.016) ** 2)) * front
    mento_dip = math.exp(-((x / 0.020) ** 2 + ((z - 1.610) / 0.0065) ** 2)) * front
    y -= (0.0125 * chin_g - 0.0038 * mento_dip)

    # 2. Cheekbones (zygomatic prominence) & soft cheek planes
    for s in (-1.0, 1.0):
        ck = math.exp(-(((x - 0.046 * s) / 0.022) ** 2 + ((z - 1.662) / 0.019) ** 2)) * (front ** 0.65)
        x += 0.0042 * s * ck
        y -= 0.0072 * ck

    # 3. Recessed eye sockets (orbits) centered directly over EYE_CENTER_L/R (Z=1.690)
    for ec in (EYE_CENTER_L, EYE_CENTER_R):
        dx = x - ec[0]
        dz = z - ec[2]
        orbit = math.exp(-((dx / 0.020) ** 2 + (dz / 0.0135) ** 2)) * front
        y += 0.0135 * orbit

    # 4. Brow ridge & glabella (Z=1.714)
    brow_g = math.exp(-(((abs(x) - 0.032) / 0.026) ** 2 + ((z - 1.714) / 0.0105) ** 2)) * front
    y -= 0.0065 * brow_g

    # 5. Sculpted Nose (bridge + tip at Z=1.656 + alae + philtrum)
    nose_bridge = math.exp(-((x / 0.0088) ** 2 + ((z - 1.676) / 0.018) ** 2)) * front
    nose_tip = math.exp(-((x / 0.0098) ** 2 + ((z - 1.656) / 0.0098) ** 2)) * front
    ala_l = math.exp(-(((x - 0.0120) / 0.0070) ** 2 + ((z - 1.653) / 0.0060) ** 2)) * front
    ala_r = math.exp(-(((x + 0.0120) / 0.0070) ** 2 + ((z - 1.653) / 0.0060) ** 2)) * front
    philtrum = math.exp(-((x / 0.0058) ** 2 + ((z - 1.641) / 0.007) ** 2)) * front
    y -= (0.011 * nose_bridge + 0.021 * nose_tip + 0.0085 * (ala_l + ala_r) - 0.0028 * philtrum)
    z -= 0.0018 * nose_tip

    # 6. Sculpted Mouth Muzzle & Cupid's Bow Lips centered cleanly at Z=1.628!
    muzzle = math.exp(-((x / 0.032) ** 2 + ((z - 1.628) / 0.019) ** 2)) * front
    cupid = 0.0020 * math.cos(x / 0.009 * math.pi) * math.exp(-(x / 0.015) ** 2)
    up_lip = math.exp(-((x / 0.021) ** 2 + ((z - (1.6330 + cupid)) / 0.0046) ** 2)) * front
    lo_lip = math.exp(-((x / 0.019) ** 2 + ((z - 1.6225) / 0.0052) ** 2)) * front
    lip_seam_indent = math.exp(-((x / 0.022) ** 2 + ((z - 1.6280) / 0.0020) ** 2)) * front
    y -= (0.0055 * muzzle + 0.0080 * up_lip + 0.0082 * lo_lip - 0.0036 * lip_seam_indent)

    # 7. Subtle temporal hollowing
    temple = math.exp(-(((abs(x) - 0.069) / 0.015) ** 2 + ((z - 1.706) / 0.024) ** 2)) * max(0.0, cos_t + 0.3)
    x -= math.copysign(0.0028 * temple, x)

    return (x, y, z)


def _head_uv(theta: float, v_t: float) -> tuple[float, float]:
    """Map cylindrical head coords onto Skin texture U in [0.0, 0.55], front centered at U=0.275."""
    # theta in [-pi, pi], front = 0 -> U = 0.275
    u = 0.275 + (theta / (2.0 * math.pi)) * 0.52
    # Align v_t so eyes (z=1.682 -> v_t=0.638) map to V=0.615 and lips (z=1.613 -> v_t=0.411) map to V=0.405
    v = 0.04 + v_t * 0.90
    return (max(0.005, min(0.545, u)), max(0.005, min(0.995, v)))


def build_head_and_face(bm: bmesh.types.BMesh, uv_layer, part_layer, lod: int) -> None:
    """Build sculpted head with open almond eyelid slits, open lip slit + dark mouth cavity,
    spherical eyeballs, teeth, articulated tongue, 3D brows/lashes, ears, and cyberpunk undercut hair."""
    # Resolution per LOD (keep face clean and expressive even at LOD1/LOD2!)
    if lod == 0:
        n_cols, n_rows = 80, 56
    elif lod == 1:
        n_cols, n_rows = 56, 42
    else:
        n_cols, n_rows = 40, 30

    # Non-uniform angular spacing: concentrate resolution on the front face (|theta| < 65 deg)!
    thetas = []
    for c in range(n_cols):
        s = (c / n_cols) * 2.0 - 1.0  # [-1, 1)
        # Cubic ease concentrates samples around s=0 (front face)
        ang = math.pi * (0.52 * s + 0.48 * (s ** 3))
        thetas.append(ang)

    # Vertical samples with explicit exact lip seam row at Z = 1.628
    v_lip = (1.6280 - 1.488) / 0.307
    vs = [r / (n_rows - 1) for r in range(n_rows)]
    # Snap nearest row to exact lip seam so mouth slit is a razor-clean horizontal edge loop!
    lip_row = min(range(n_rows), key=lambda i: abs(vs[i] - v_lip))
    vs[lip_row] = v_lip

    # Create head surface vertex grid
    v_grid: list[list[bmesh.types.BMVert]] = []
    uv_grid: list[list[tuple[float, float]]] = []
    for r in range(n_rows):
        row = []
        uv_row = []
        for c in range(n_cols):
            co = _head_surface_point(thetas[c], vs[r])
            v = bm.verts.new(co)
            v[part_layer] = PART_HEAD_SKIN
            row.append(v)
            uv_row.append(_head_uv(thetas[c], vs[r]))
        v_grid.append(row)
        uv_grid.append(uv_row)

    # Duplicate lip-seam vertices for front mouth opening (|x| <= 0.0235, y < -0.060)
    # Upper lip keeps v_grid[lip_row][c]; lower lip gets lip_lower_row[c] at exact same rest position (ZERO gap!)
    mouth_cols = [
        c for c in range(n_cols)
        if abs(v_grid[lip_row][c].co.x) <= 0.0235 and v_grid[lip_row][c].co.y < -0.060
    ]
    mouth_cols_set = set(mouth_cols)
    lip_lower_verts: dict[int, bmesh.types.BMVert] = {}
    for c in mouth_cols:
        # Leave extreme corners welded so mouth corners stretch cleanly without tearing!
        is_corner = ((c - 1) % n_cols not in mouth_cols_set) or ((c + 1) % n_cols not in mouth_cols_set)
        if is_corner:
            lip_lower_verts[c] = v_grid[lip_row][c]
        else:
            lv = bm.verts.new(v_grid[lip_row][c].co.copy())
            lv[part_layer] = PART_HEAD_SKIN
            lip_lower_verts[c] = lv

    # Identify faces inside the left & right sleek almond eye openings (upper lid slightly lower for natural confident gaze!)
    def is_inside_eye(pt: Vector) -> int:
        """Return +1 if inside left eye slit, -1 if inside right eye slit, 0 otherwise."""
        if pt.y > -0.055:
            return 0
        for side, ec in [(1, EYE_CENTER_L), (-1, EYE_CENTER_R)]:
            dx = (pt.x - ec[0]) / 0.0132
            # Asymmetric almond height: upper lid rests gently over top edge of iris (+0.0040), lower lid at -0.0048
            dz_rel = pt.z - (ec[2] - 0.0006)
            dz = dz_rel / 0.0044
            if dx * dx + dz * dz < 1.0:
                return side
        return 0

    eye_hole_edges_l: list[tuple[bmesh.types.BMVert, bmesh.types.BMVert]] = []
    eye_hole_edges_r: list[tuple[bmesh.types.BMVert, bmesh.types.BMVert]] = []

    face_eye_skip: set[tuple[int, int]] = set()
    for r in range(n_rows - 1):
        for c in range(n_cols):
            cn = (c + 1) % n_cols
            center = (
                v_grid[r][c].co + v_grid[r][cn].co + v_grid[r + 1][cn].co + v_grid[r + 1][c].co
            ) * 0.25
            if is_inside_eye(center) != 0:
                face_eye_skip.add((r, c))

    # Build quad faces of the head, splitting cleanly at the lip seam and omitting eye apertures
    created_head_faces = []
    for r in range(n_rows - 1):
        for c in range(n_cols):
            if (r, c) in face_eye_skip:
                continue
            cn = (c + 1) % n_cols
            # Below lip_row uses lip_lower_verts on its top edge (r + 1 == lip_row)!
            v00 = v_grid[r][c]
            v10 = v_grid[r][cn]
            v11 = lip_lower_verts[cn] if (r + 1 == lip_row and cn in lip_lower_verts) else v_grid[r + 1][cn]
            v01 = lip_lower_verts[c] if (r + 1 == lip_row and c in lip_lower_verts) else v_grid[r + 1][c]
            try:
                f = bm.faces.new((v00, v10, v11, v01))
            except ValueError:
                continue
            f.material_index = MAT_SKIN
            f.smooth = True
            uvs = (uv_grid[r][c], uv_grid[r][cn], uv_grid[r + 1][cn], uv_grid[r + 1][c])
            for lp, uv in zip(f.loops, uvs):
                lp[uv_layer].uv = uv
            created_head_faces.append(f)

    # Cap top of cranium smoothly
    top_center = Vector((0.0, -0.004, 1.792))
    tv = bm.verts.new(top_center)
    tv[part_layer] = PART_HEAD_SKIN
    for c in range(n_cols):
        cn = (c + 1) % n_cols
        try:
            f = bm.faces.new((v_grid[-1][c], v_grid[-1][cn], tv))
            f.material_index = MAT_SKIN
            f.smooth = True
            for lp in f.loops:
                lp[uv_layer].uv = (0.275, 0.96)
        except ValueError:
            pass

    # --- Refine Eyelid Aperture Rims (conform smoothly around spherical eyeballs + inward lid thickness) ---
    for r, c in face_eye_skip:
        cn = (c + 1) % n_cols
        for v in (v_grid[r][c], v_grid[r][cn], v_grid[r + 1][cn], v_grid[r + 1][c]):
            # Only snap boundary vertices that still belong to at least one head face
            if not v.link_faces:
                continue
            side = 1 if v.co.x > 0 else -1
            ec = Vector(EYE_CENTER_L if side > 0 else EYE_CENTER_R)
            # Tag upper vs lower eyelid vertices cleanly
            if v.co.z >= ec.z - 0.0005:
                v[part_layer] = PART_UPPER_LID_L if side > 0 else PART_UPPER_LID_R
            else:
                v[part_layer] = PART_LOWER_LID_L if side > 0 else PART_LOWER_LID_R
            # Project eyelid rim cleanly just outside eyeball surface (r = EYE_RADIUS + 0.0014 m)
            rel = v.co - ec
            if rel.length > 1e-5:
                target_r = EYE_RADIUS + 0.0016
                # Smooth blend to hug eyeball cleanly
                if rel.y < 0.0:
                    v.co = ec + rel.normalized() * target_r

    # Extrude boundary edges of eye apertures inward by 3 mm so eyelids have realistic thickness
    for f_rc in face_eye_skip:
        pass
    # Find open boundary edges adjacent to eye vertices
    eye_rim_edges = []
    for e in bm.edges:
        if len(e.link_faces) == 1:
            p0 = e.verts[0][part_layer]
            p1 = e.verts[1][part_layer]
            if p0 in (PART_UPPER_LID_L, PART_LOWER_LID_L, PART_UPPER_LID_R, PART_LOWER_LID_R) and \
               p1 in (PART_UPPER_LID_L, PART_LOWER_LID_L, PART_UPPER_LID_R, PART_LOWER_LID_R):
                eye_rim_edges.append(e)

    if eye_rim_edges:
        ext = bmesh.ops.extrude_edge_only(bm, edges=eye_rim_edges)
        ext_verts = [g for g in ext["geom"] if isinstance(g, bmesh.types.BMVert)]
        ext_faces = [g for g in ext["geom"] if isinstance(g, bmesh.types.BMFace)]
        for v in ext_verts:
            v.co.y += 0.0045  # tuck eyelid thickness smoothly behind eyeball front!
        for f in ext_faces:
            f.material_index = MAT_SKIN
            f.smooth = True
            for lp in f.loops:
                lp[uv_layer].uv = (0.275, 0.615)

    # --- Build Enclosed Dark Inner Mouth Cavity (zero holes through head during speech!) ---
    if len(mouth_cols) >= 3:
        # Order mouth_cols left-to-right (decreasing X to increasing X, i.e., ascending theta)
        m_sorted = sorted(mouth_cols, key=lambda c: thetas[c])
        # Build closed lip loop: upper lip left->right, then lower lip right->left
        lip_loop = [v_grid[lip_row][c] for c in m_sorted] + [
            lip_lower_verts[c] for c in reversed(m_sorted[1:-1])
        ]
        # 4 receding depth rings forming a closed dark oral cavity behind the teeth/tongue
        depth_steps = [
            (0.010, 0.92, 0.003),
            (0.028, 0.85, 0.008),
            (0.048, 0.72, 0.008),
            (0.062, 0.35, 0.004),
        ]
        prev_ring = lip_loop
        mc = Vector(MOUTH_CENTER)
        n_lp = len(lip_loop)
        for dy, scale, z_open in depth_steps:
            new_ring = []
            for idx_v, bv in enumerate(lip_loop):
                is_upper = idx_v < len(m_sorted)
                p = Vector((
                    mc.x + (bv.co.x - mc.x) * scale,
                    bv.co.y + dy,
                    mc.z + (z_open if is_upper else -z_open) * (1.0 - abs(bv.co.x) / 0.032),
                ))
                nv = bm.verts.new(p)
                nv[part_layer] = PART_MOUTH_BAG
                new_ring.append(nv)
            for i in range(n_lp):
                inext = (i + 1) % n_lp
                try:
                    f = bm.faces.new((prev_ring[i], prev_ring[inext], new_ring[inext], new_ring[i]))
                    f.material_index = MAT_MOUTH
                    f.smooth = True
                    for lp in f.loops:
                        lp[uv_layer].uv = (0.75, 0.25)  # dark oral cavity quadrant of T_Mouth
                except ValueError:
                    pass
            prev_ring = new_ring

        # Close back of throat/mouth bag completely!
        back_c = bm.verts.new((0.0, mc.y + 0.068, mc.z))
        back_c[part_layer] = PART_MOUTH_BAG
        for i in range(n_lp):
            inext = (i + 1) % n_lp
            try:
                f = bm.faces.new((prev_ring[i], prev_ring[inext], back_c))
                f.material_index = MAT_MOUTH
                f.smooth = True
                for lp in f.loops:
                    lp[uv_layer].uv = (0.75, 0.25)
            except ValueError:
                pass

    # --- Spherical Eyeballs (skinned 100% to eye_l / eye_r) ---
    eye_segs = 24 if lod == 0 else (18 if lod == 1 else 14)
    eye_rings = 16 if lod == 0 else (12 if lod == 1 else 10)
    for side, ec, pid in [(1, EYE_CENTER_L, PART_EYE_L), (-1, EYE_CENTER_R, PART_EYE_R)]:
        res = bmesh.ops.create_uvsphere(
            bm, u_segments=eye_segs, v_segments=eye_rings, radius=EYE_RADIUS
        )
        everts = res["verts"]
        ec_v = Vector(ec)
        efaces = list({f for v in everts for f in v.link_faces})
        for v in everts:
            # Planar front iris UVs centered at (0.5, 0.5) on -Y pole!
            local = v.co.copy()
            v.co = local + ec_v
            v[part_layer] = pid
        for f in efaces:
            f.material_index = MAT_EYES
            f.smooth = True
            for lp in f.loops:
                rel = lp.vert.co - ec_v
                # Front of eyeball is -Y; project X, Z smoothly to UV circle
                u = 0.5 + (rel.x / (EYE_RADIUS * 1.65))
                vv = 0.5 + (rel.z / (EYE_RADIUS * 1.65))
                if rel.y > 0.0:
                    # Back hemisphere stays white sclera
                    u, vv = 0.95, 0.95
                lp[uv_layer].uv = (max(0.01, min(0.99, u)), max(0.01, min(0.99, vv)))

    # --- Upper & Lower Teeth Arches + Articulated Tongue (inside mouth bag!) ---
    def build_teeth_arch(z_base: float, height: float, pid: int, is_upper: bool):
        n_arc = 14 if lod == 0 else 10
        arch_r_x = 0.022
        arch_r_y = 0.024
        y_center = -0.068
        rings = []
        # 4 cross-section points (outer-gum, outer-tip, inner-tip, inner-gum)
        z_gum = z_base + (height if is_upper else -height)
        z_tip = z_base
        profile = [
            (1.00, z_gum, 0.56),
            (1.02, z_tip, 0.95),
            (0.84, z_tip, 0.95),
            (0.84, z_gum, 0.56),
        ]
        for ia in range(n_arc + 1):
            ang = -math.pi * 0.48 + (math.pi * 0.96) * (ia / n_arc)
            ring = []
            for sc, zp, _ in profile:
                px = math.sin(ang) * arch_r_x * sc
                py = y_center - math.cos(ang) * arch_r_y * sc
                ring.append((px, py, zp))
            rings.append(ring)
        # Swap order so tube runs along arch
        v_g = _add_loft_tube(
            bm, uv_layer, part_layer, rings, MAT_MOUTH, pid,
            uv_rect=(0.05, 0.55, 0.95, 0.98), closed_u=True, cap_start=True, cap_end=True, smooth=True
        )
        # Fix teeth UV V coordinate explicitly so tips are ivory white & roots are pink gums!
        for r_idx, row in enumerate(v_g):
            u_val = 0.05 + 0.90 * (r_idx / max(1, len(v_g) - 1))
            for v_idx, v in enumerate(row):
                for lp in v.link_loops:
                    if lp.face.material_index == MAT_MOUTH:
                        lp[uv_layer].uv = (u_val, profile[v_idx][2])

    build_teeth_arch(1.6292, 0.0082, PART_TEETH_UPPER, True)
    build_teeth_arch(1.6270, 0.0078, PART_TEETH_LOWER, False)

    # Articulated Tongue (from back throat y=-0.036 to tip y=-0.086, centered at Z=1.622)
    t_rings = []
    n_tlen = 8 if lod < 2 else 5
    n_tsec = 10 if lod < 2 else 8
    for il in range(n_tlen + 1):
        t = il / n_tlen
        yy = -0.038 - t * 0.046
        w = 0.0165 * math.sin(max(0.15, (1.0 - t * 0.85)) * math.pi * 0.65)
        h = 0.0062 * (1.0 - 0.55 * t)
        zc = 1.6215 + 0.0028 * math.sin(t * math.pi)
        ring = []
        for ic in range(n_tsec):
            ang = 2.0 * math.pi * ic / n_tsec
            ring.append((math.cos(ang) * w, yy, zc + math.sin(ang) * h))
        t_rings.append(ring)
    _add_loft_tube(
        bm, uv_layer, part_layer, t_rings, MAT_MOUTH, PART_TONGUE,
        uv_rect=(0.04, 0.04, 0.46, 0.46), closed_u=True, cap_start=True, cap_end=True, smooth=True
    )

    # --- Sculpted Anatomical Ears (Left & Right) ---
    for side in (1.0, -1.0):
        e_rings = []
        n_ea = 8 if lod < 2 else 6
        for ia in range(n_ea):
            t = ia / max(1, n_ea - 1)
            ang = math.radians(-65 + t * 145)
            z_e = 1.668 + math.sin(ang) * 0.028
            y_e = 0.002 + math.cos(ang) * 0.015
            x_base = 0.072 * side
            x_out = (0.084 + 0.004 * math.cos(ang)) * side
            ring = [
                (x_base, y_e - 0.005, z_e),
                (x_out, y_e - 0.003, z_e),
                (x_out, y_e + 0.006, z_e),
                (x_base, y_e + 0.005, z_e),
            ]
            e_rings.append(ring)
        _add_loft_tube(
            bm, uv_layer, part_layer, e_rings, MAT_SKIN, PART_HEAD_SKIN,
            uv_rect=(0.56, 0.04, 0.68, 0.20), closed_u=True, cap_start=True, cap_end=True, smooth=True
        )

    # --- 3D Sculpted Eyebrows & Upper Eyelash Strips (aligned cleanly to Z=1.713 & Z=1.690!) ---
    for side, b_pid, l_pid in [(1.0, PART_BROW_L, PART_LASH_L), (-1.0, PART_BROW_R, PART_LASH_R)]:
        b_rings = []
        n_b = 10 if lod < 2 else 6
        for ib in range(n_b + 1):
            t = ib / n_b
            bx = (0.013 + t * 0.039) * side
            bz = 1.711 + 0.0065 * math.sin(t * math.pi * 0.88) - 0.002 * t
            theta_est = math.atan2(bx, 0.090)
            v_est = (bz - 1.488) / 0.307
            sx, sy, sz = _head_surface_point(theta_est, v_est)
            th = 0.0026 * (1.0 - 0.50 * abs(t - 0.32))
            ring = [
                (bx, sy - 0.0014, bz - th),
                (bx, sy - 0.0028, bz),
                (bx, sy - 0.0014, bz + th),
                (bx, sy + 0.0015, bz),
            ]
            b_rings.append(ring)
        _add_loft_tube(bm, uv_layer, part_layer, b_rings, MAT_HAIR, b_pid, (0.1, 0.1, 0.9, 0.9), True, True, True, True)

        # Upper eyelash accent strip hugging sleek almond upper eyelid
        ec = EYE_CENTER_L if side > 0 else EYE_CENTER_R
        l_rings = []
        n_l = 10 if lod < 2 else 6
        for il in range(n_l + 1):
            t = il / n_l
            ang = math.radians(-52 + t * 104)
            lx = ec[0] + math.sin(ang) * 0.0130 * side
            lz = (ec[2] - 0.0005) + 0.0044 * math.cos(ang * 1.12)
            ly = ec[1] - math.sqrt(max(0.00001, (EYE_RADIUS + 0.0020) ** 2 - (lx - ec[0]) ** 2 - (lz - ec[2]) ** 2))
            ring = [
                (lx, ly + 0.0010, lz - 0.0007),
                (lx, ly - 0.0016, lz),
                (lx, ly + 0.0006, lz + 0.0011),
                (lx, ly + 0.0018, lz + 0.0002),
            ]
            l_rings.append(ring)
        _add_loft_tube(bm, uv_layer, part_layer, l_rings, MAT_HAIR, l_pid, (0.05, 0.05, 0.4, 0.4), True, True, True, True)

    # --- Stylish Cyberpunk Asymmetric Undercut Hair + Secondary Fringe ---
    # 1) Close-cropped dark undercut scalp cap across upper/back cranium
    cap_cols = 28 if lod == 0 else (20 if lod == 1 else 14)
    cap_rows = 12 if lod == 0 else (8 if lod == 1 else 6)
    cap_rings = []
    for ir in range(cap_rows):
        rt = ir / max(1, cap_rows - 1)
        ring = []
        for ic in range(cap_cols):
            ang = -math.pi + 2.0 * math.pi * ic / cap_cols
            # Lower hairline dips down at back of skull (cos(ang) < 0), sits high above forehead (cos(ang) > 0)
            cos_a = math.cos(ang)
            v_start = 0.78 if cos_a > 0.25 else (0.52 + 0.26 * max(0.0, cos_a + 0.25))
            vt = v_start + (0.995 - v_start) * rt
            hx, hy, hz = _head_surface_point(ang, vt)
            # Offset outward from skull by 3.5-6mm for crisp hair volume
            vec = Vector((hx, hy + 0.004, hz - 1.685))
            nrm = vec.normalized() if vec.length > 1e-5 else Vector((0, 0, 1))
            thick = 0.0045 + 0.005 * (1.0 - max(0.0, cos_a)) * math.sin(rt * math.pi)
            pt = Vector((hx, hy, hz)) + nrm * thick
            ring.append((pt.x, pt.y, pt.z))
        cap_rings.append(ring)
    _add_loft_tube(bm, uv_layer, part_layer, cap_rings, MAT_HAIR, PART_HAIR_STATIC, (0.0, 0.0, 1.0, 1.0), True, False, True, True)

    # 2) Sculpted layered cyberpunk hair locks sweeping asymmetrically from right-part to left crown/back
    def add_hair_lock(ctrl_pts: list[tuple[float, float, float]], w0: float, h0: float, pid: int, segs_u: int):
        rings = []
        n_p = len(ctrl_pts)
        for i, p in enumerate(ctrl_pts):
            t = i / max(1, n_p - 1)
            pv = Vector(p)
            tang = (Vector(ctrl_pts[min(n_p - 1, i + 1)]) - Vector(ctrl_pts[max(0, i - 1)])).normalized()
            out = (pv - Vector((0.0, -0.004, 1.685))).normalized()
            side_v = tang.cross(out).normalized()
            out = side_v.cross(tang).normalized()
            # Taper cleanly to sharp stylish tip!
            taper = math.sin(t * math.pi * 0.85 + 0.15) * (1.0 - 0.82 * (t ** 2.2))
            w = max(0.002, w0 * taper)
            h = max(0.0015, h0 * taper)
            # Diamond/lens cross-section for sculpted stylized hair clumps
            ring = []
            for ic in range(segs_u):
                a = 2.0 * math.pi * ic / segs_u
                pt = pv + side_v * (math.cos(a) * w) + out * (math.sin(a) * h)
                ring.append((pt.x, pt.y, pt.z))
            rings.append(ring)
        _add_loft_tube(bm, uv_layer, part_layer, rings, MAT_HAIR, pid, (0.05, 0.02, 0.95, 0.98), True, True, True, True)

    lock_u = 8 if lod == 0 else (6 if lod == 1 else 4)
    n_locks = 26 if lod == 0 else (18 if lod == 1 else 12)
    # Sweep crown & back locks asymmetrically from right-side part over top to left/back (capped at exact 1.800m!)
    for i in range(n_locks):
        frac = i / max(1, n_locks - 1)  # 0 = front-swept, 1 = back-nape
        pts = []
        for s in range(8):
            st = s / 7.0
            ang_start = math.radians(-28 - frac * 115)
            ang_end = math.radians(52 + frac * 118)
            ang = ang_start * (1.0 - st) + ang_end * st
            vt = 0.84 + 0.14 * math.sin(st * math.pi) - st * (0.28 + 0.14 * frac)
            vt = max(0.36, min(0.99, vt))
            hx, hy, hz = _head_surface_point(ang, vt)
            out = Vector((hx, hy + 0.004, hz - 1.690)).normalized()
            lift = 0.011 + 0.016 * math.sin(st * math.pi * 0.8) + 0.004 * (1.0 - frac)
            p = Vector((hx, hy, hz)) + out * lift
            p.z = min(1.800, p.z)
            pts.append((p.x, p.y, p.z))
        add_hair_lock(pts, 0.016 + 0.004 * (1.0 - frac), 0.0075, PART_HAIR_STATIC, lock_u)

    # 3) Dedicated Secondary-Motion Side-Swept Cyber Fringe (3 strands skinned to sec_hair_01..03!)
    fringe_offsets = [
        (0.000, 0.000, 0.000, 0.014, 0.007),
        (-0.008, -0.006, 0.004, 0.011, 0.006),
        (0.009, 0.007, -0.003, 0.012, 0.006),
    ]
    for ox, oy, oz, fw, fh in fringe_offsets:
        f_pts = [
            (0.032 + ox, -0.068 + oy, 1.772 + oz),
            (0.062 + ox, -0.076 + oy, 1.752 + oz),
            (0.086 + ox, -0.075 + oy, 1.720 + oz),
            (0.097 + ox, -0.069 + oy, 1.682 + oz),
            (0.096 + ox, -0.060 + oy, 1.644 + oz),
            (0.091 + ox, -0.053 + oy, 1.616 + oz),
        ]
        add_hair_lock(f_pts, fw, fh, PART_HAIR_SEC, lock_u)


# =============================================================================
# 2. Anatomical Torso, Legs, Boots, Organic Left Arm/Hand, Cybernetic Right Arm/Hand
# =============================================================================

def build_torso_and_legs(bm: bmesh.types.BMesh, uv_layer, part_layer, lod: int) -> None:
    """Build smooth athletic torso + fitted tactical legs + sculpted cyber-boots."""
    # --- Torso (Pelvis Z=0.86 -> Neck Collar Z=1.505) ---
    t_cols = 40 if lod == 0 else (28 if lod == 1 else 20)
    # Anatomical cross-section stations: (z, rx, ry_front, ry_back, y_center, chest_contour)
    stations = [
        (0.865, 0.145, 0.098, 0.110, 0.006, 0.0),   # Low pelvis / hip base
        (0.910, 0.164, 0.106, 0.122, 0.005, 0.0),   # Full hip / glute contour
        (0.960, 0.160, 0.102, 0.115, 0.002, 0.0),   # Iliac crest / belt line
        (1.015, 0.140, 0.092, 0.098, 0.000, 0.0),   # Lower waist
        (1.070, 0.128, 0.088, 0.092, 0.000, 0.0),   # Narrow athletic waist (spine_01)
        (1.135, 0.138, 0.095, 0.098, 0.002, 0.0),   # Lower ribs
        (1.205, 0.154, 0.108, 0.108, 0.004, 0.25),  # Mid-ribcage (spine_02)
        (1.275, 0.168, 0.128, 0.114, 0.004, 0.85),  # Chest / pectoral fullness
        (1.335, 0.178, 0.126, 0.116, 0.006, 0.65),  # Upper chest
        (1.390, 0.188, 0.108, 0.110, 0.008, 0.15),  # Clavicle / shoulder shelf (spine_03)
        (1.445, 0.175, 0.092, 0.096, 0.008, 0.0),   # Shoulder/trapezius blend
        (1.482, 0.102, 0.068, 0.072, 0.004, 0.0),   # Base of neck collar
        (1.505, 0.066, 0.058, 0.060, 0.002, 0.0),   # Neck blend seamlessly overlapping head neck base
    ]
    # Subdivide vertical stations for LOD0/LOD1 for silky torso bending
    sub_steps = 3 if lod == 0 else (2 if lod == 1 else 1)
    dense_stations = []
    for i in range(len(stations) - 1):
        for s in range(sub_steps):
            t = s / sub_steps
            dense_stations.append(tuple(stations[i][k]*(1.0 - t) + stations[i+1][k]*t for k in range(6)))
    dense_stations.append(stations[-1])

    torso_rings = []
    for z, rx, ryf, ryb, yc, chest in dense_stations:
        ring = []
        for ic in range(t_cols):
            ang = 2.0 * math.pi * ic / t_cols  # 0 = front (-Y), pi/2 = left (+X)
            sin_a = math.sin(ang)
            cos_a = math.cos(ang)
            ry = ryf if cos_a >= 0 else ryb
            px = rx * sin_a
            py = yc - ry * cos_a
            # Subtle sternum valley & anatomical chest shaping
            if chest > 0.0 and cos_a > 0.25:
                bust = math.exp(-((abs(sin_a) - 0.42) / 0.32) ** 2) * (cos_a ** 1.4)
                py -= 0.022 * chest * bust
            # Subtle dorsal spine valley on back
            if cos_a < -0.5 and z > 0.94 and z < 1.44:
                spine_g = math.exp(-(sin_a / 0.20) ** 2)
                py -= 0.009 * spine_g
            ring.append((px, py, z))
        torso_rings.append(ring)

    _add_loft_tube(
        bm, uv_layer, part_layer, torso_rings, MAT_SUIT, PART_TORSO_SUIT,
        uv_rect=(0.02, 0.48, 0.52, 0.98), closed_u=True, cap_start=True, cap_end=False, smooth=True
    )

    # --- Left & Right Legs + Rugged Cyber-Boots ---
    leg_cols = 28 if lod == 0 else (20 if lod == 1 else 14)
    for side, pid_leg, pid_boot, u_off in [(1.0, PART_LEG_L, PART_BOOT_L, 0.02), (-1.0, PART_LEG_R, PART_BOOT_R, 0.52)]:
        hip = Vector(HIP_L if side > 0 else HIP_R)
        knee = Vector(KNEE_L if side > 0 else KNEE_R)
        ank = Vector(ANKLE_L if side > 0 else ANKLE_R)
        # Stations along leg from upper thigh (Z=0.925) down to ankle (Z=0.090)
        # Triple rings around knee (Z=0.525, 0.495, 0.465) for crisp deformation!
        leg_profile = [
            # (t_leg_0_hip_to_1_ankle, rx, ry, y_bias)
            (0.00, 0.088, 0.094, 0.006),   # Upper hip/thigh root
            (0.10, 0.084, 0.090, 0.002),   # Upper quad
            (0.24, 0.076, 0.082, -0.004),  # Mid quad
            (0.38, 0.067, 0.072, -0.004),  # Lower quad
            (0.47, 0.059, 0.064, -0.002),  # Above knee
            (0.515, 0.057, 0.063, -0.004), # Knee center (Z=0.495)
            (0.56, 0.055, 0.060, 0.000),   # Below knee
            (0.66, 0.060, 0.066, 0.008),   # Upper calf gastrocnemius swell
            (0.76, 0.055, 0.060, 0.006),   # Mid calf
            (0.88, 0.046, 0.050, 0.002),   # Boot upper cuff
            (0.95, 0.048, 0.054, 0.000),   # Boot ankle collar
            (1.00, 0.046, 0.052, 0.000),   # Ankle joint (Z=0.090)
        ]
        # Extra sub-steps on LOD0
        if lod == 0:
            exp_prof = []
            for i in range(len(leg_profile) - 1):
                exp_prof.append(leg_profile[i])
                exp_prof.append(tuple(0.5*(leg_profile[i][k] + leg_profile[i+1][k]) for k in range(4)))
            exp_prof.append(leg_profile[-1])
            leg_profile = exp_prof

        leg_rings = []
        for t, rx, ry, yb in leg_profile:
            if t <= 0.515:
                u = t / 0.515
                c = hip.lerp(knee, u)
            else:
                u = (t - 0.515) / 0.485
                c = knee.lerp(ank, u)
            ring = []
            for ic in range(leg_cols):
                ang = 2.0 * math.pi * ic / leg_cols
                px = c.x + math.sin(ang) * rx
                py = c.y + yb - math.cos(ang) * ry
                ring.append((px, py, c.z))
            leg_rings.append(ring)

        _add_loft_tube(
            bm, uv_layer, part_layer, leg_rings, MAT_SUIT, pid_leg,
            uv_rect=(u_off, 0.04, u_off + 0.44, 0.46), closed_u=True, cap_start=True, cap_end=False, smooth=True
        )

        # --- Sculpted Cyber-Boot (flat sole at exact Z = 0.000, clear heel, ball flex, toe cap!) ---
        bx = ank.x
        boot_segs = 18 if lod == 0 else (14 if lod == 1 else 10)
        # Loft boot from back heel (+Y = +0.068) forward to toe tip (-Y = -0.205)
        # Each cross-section is a flat-bottomed athletic boot profile resting cleanly at Z=0.000!
        boot_slices = [
            # (y, half_w, z_bottom, z_top)
            (0.066,  0.036, 0.005, 0.092),  # Heel counter back
            (0.042,  0.046, 0.000, 0.098),  # Heel pad contact
            (0.010,  0.047, 0.000, 0.105),  # Ankle pivot
            (-0.035, 0.044, 0.004, 0.088),  # Mid-foot arch (slight tread arch)
            (-0.080, 0.050, 0.000, 0.072),  # Forefoot start
            (-0.120, 0.052, 0.000, 0.060),  # Ball of foot (flex joint!)
            (-0.162, 0.047, 0.000, 0.048),  # Toe box
            (-0.194, 0.035, 0.004, 0.034),  # Toe cap bevel
            (-0.208, 0.018, 0.010, 0.022),  # Toe front tip
        ]
        boot_rings = []
        for y_pos, hw, zb, zt in boot_slices:
            ring = []
            mid_z = 0.5 * (zb + zt)
            hz = 0.5 * (zt - zb)
            for ic in range(boot_segs):
                ang = 2.0 * math.pi * ic / boot_segs  # 0 = top, pi = bottom
                sx = math.sin(ang)
                cz = math.cos(ang)
                # Flatten sole bottom cleanly to zb (Z=0.000!)
                if cz < -0.35:
                    pz = zb
                    px = bx + sx * hw * 0.92
                else:
                    pz = mid_z + cz * hz
                    px = bx + sx * hw
                ring.append((px, y_pos, max(0.0, pz)))
            boot_rings.append(ring)

        _add_loft_tube(
            bm, uv_layer, part_layer, boot_rings, MAT_SUIT, pid_boot,
            uv_rect=(0.56, 0.52, 0.96, 0.94), closed_u=True, cap_start=True, cap_end=True, smooth=True
        )
        # Armored cyber boot toe-cap & ankle strap accent
        _add_beveled_box(
            bm, uv_layer, part_layer,
            (bx, -0.155, 0.036), (0.084, 0.070, 0.032), Matrix.Identity(3),
            MAT_ARMOR, pid_boot, bevel=0.005, uv_rect=(0.05, 0.05, 0.45, 0.45), segments=1 if lod < 2 else 0
        )
        _add_beveled_box(
            bm, uv_layer, part_layer,
            (bx, 0.015, 0.118), (0.098, 0.104, 0.026), Matrix.Identity(3),
            MAT_ARMOR, pid_boot, bevel=0.004, uv_rect=(0.05, 0.55, 0.45, 0.95), segments=1 if lod < 2 else 0
        )


def _build_hand_and_5_fingers(
    bm: bmesh.types.BMesh,
    uv_layer,
    part_layer,
    side: float,
    mat_idx: int,
    part_id: int,
    uv_rect: tuple[float, float, float, float],
    lod: int,
    is_cyber: bool = False,
) -> None:
    """Build sculpted palm + 5 individually articulated fingers matching exact DEF finger bone positions!"""
    sfx = "l" if side > 0 else "r"
    ax_t, dorsal_t, front_t = _arm_basis(side)
    ax = Vector(ax_t)
    dorsal = Vector(dorsal_t)
    front = Vector(front_t)
    wrist = Vector(WRIST_L if side > 0 else WRIST_R)

    # Fetch exact bone coordinates from rig_schema so geometry matches skeleton to sub-millimeter precision!
    bmap = {b["name"]: b for b in build_def_bone_specs()}

    # 1) Sculpted Palm (lofted from wrist to knuckle bridge)
    p_segs = 16 if lod == 0 else (12 if lod == 1 else 10)
    palm_slices = [
        # (along_ax, half_width_front, half_thick_dorsal, front_shift, dorsal_shift)
        (-0.008, 0.029, 0.019, 0.000,  0.000),  # Wrist junction
        (0.015,  0.035, 0.018, 0.003, -0.001),  # Carpal heel
        (0.042,  0.042, 0.016, 0.003, -0.001),  # Mid palm / thumb meat
        (0.070,  0.044, 0.014, 0.000,  0.001),  # Knuckle bridge
        (0.088,  0.041, 0.011, 0.000,  0.001),  # Finger web ridge
    ]
    palm_rings = []
    for da, hw, ht, fs, ds in palm_slices:
        c = wrist + ax * da + front * fs + dorsal * ds
        ring = []
        for ic in range(p_segs):
            ang = 2.0 * math.pi * ic / p_segs
            pt = c + front * (math.cos(ang) * hw) + dorsal * (math.sin(ang) * ht)
            ring.append((pt.x, pt.y, pt.z))
        palm_rings.append(ring)

    _add_loft_tube(
        bm, uv_layer, part_layer, palm_rings, mat_idx, part_id,
        uv_rect=uv_rect, closed_u=True, cap_start=True, cap_end=True, smooth=(not is_cyber or lod > 0)
    )

    # Dorsal cyber-hand armor plate on right hand
    if is_cyber:
        hand_rot = Matrix((ax, front, dorsal)).transposed()
        plate_c = wrist + ax * 0.048 + dorsal * 0.015
        _add_beveled_box(
            bm, uv_layer, part_layer,
            tuple(plate_c), (0.062, 0.068, 0.010), hand_rot,
            MAT_ARMOR, part_id, bevel=0.002, uv_rect=(0.05, 0.05, 0.45, 0.45), segments=1 if lod < 2 else 0
        )
        # Subtle glowing team strip across cyber knuckles
        strip_c = wrist + ax * 0.078 + dorsal * 0.017
        _add_beveled_box(
            bm, uv_layer, part_layer,
            tuple(strip_c), (0.008, 0.064, 0.005), hand_rot,
            MAT_TEAM, part_id, bevel=0.001, uv_rect=(0.1, 0.1, 0.4, 0.4), segments=0
        )

    # 2) Build ALL 5 Individually Articulated Fingers along exact phalanx bone chains!
    f_segs = 10 if lod == 0 else (8 if lod == 1 else 6)
    finger_radii = {
        "thumb":  (0.0115, 0.0095, 0.0082, 0.0068),
        "index":  (0.0092, 0.0078, 0.0068, 0.0055),
        "middle": (0.0095, 0.0082, 0.0070, 0.0056),
        "ring":   (0.0088, 0.0075, 0.0064, 0.0052),
        "pinky":  (0.0078, 0.0066, 0.0056, 0.0046),
    }
    for fname, (r0, r1, r2, r3) in finger_radii.items():
        b1 = bmap[f"{fname}_01_{sfx}"]
        b2 = bmap[f"{fname}_02_{sfx}"]
        b3 = bmap[f"{fname}_03_{sfx}"]
        pts = [
            Vector(b1["head"]),
            Vector(b1["head"]).lerp(Vector(b1["tail"]), 0.5),
            Vector(b1["tail"]),
            Vector(b2["head"]).lerp(Vector(b2["tail"]), 0.5),
            Vector(b2["tail"]),
            Vector(b3["head"]).lerp(Vector(b3["tail"]), 0.5),
            Vector(b3["tail"]),
        ]
        rads = [
            r0 * 1.05, r0 * 0.94,
            r1 * 1.04, r1 * 0.93,
            r2 * 1.02, r2 * 0.90,
            r3 * 0.72,
        ]
        f_rings = []
        for ip, (pt, rad) in enumerate(zip(pts, rads)):
            tang = (pts[min(len(pts)-1, ip+1)] - pts[max(0, ip-1)]).normalized()
            f_lat = tang.cross(dorsal)
            if f_lat.length < 1e-4:
                f_lat = tang.cross(front)
            f_lat.normalize()
            f_up = f_lat.cross(tang).normalized()
            ring = []
            for ic in range(f_segs):
                ang = 2.0 * math.pi * ic / f_segs
                # Slightly flattened palmar-dorsal oval for realistic fingers
                p = pt + f_lat * (math.cos(ang) * rad * 0.96) + f_up * (math.sin(ang) * rad * 0.88)
                ring.append((p.x, p.y, p.z))
            f_rings.append(ring)

        _add_loft_tube(
            bm, uv_layer, part_layer, f_rings, mat_idx, part_id,
            uv_rect=uv_rect, closed_u=True, cap_start=True, cap_end=True, smooth=True
        )


def build_arms_and_hands(bm: bmesh.types.BMesh, uv_layer, part_layer, lod: int) -> None:
    """Build organic Left Arm/Hand (sleeve to mid-bicep + bare organic forearm & hand)
    AND visibly Cybernetic Right Forearm/Hand (segmented titanium housing, exposed pistons, glowing telemetry!)."""
    arm_segs = 24 if lod == 0 else (18 if lod == 1 else 12)

    def build_arm_tube(p_start: Vector, p_end: Vector, profile: list[tuple[float, float, float]], mat_idx: int, pid: int, uv_rect):
        ax = (p_end - p_start).normalized()
        ref = Vector((0.0, 0.0, 1.0))
        lat = ref.cross(ax).normalized()
        up = ax.cross(lat).normalized()
        rings = []
        for t, r_lat, r_up in profile:
            c = p_start.lerp(p_end, t)
            ring = []
            for ic in range(arm_segs):
                ang = 2.0 * math.pi * ic / arm_segs
                p = c + lat * (math.cos(ang) * r_lat) + up * (math.sin(ang) * r_up)
                ring.append((p.x, p.y, p.z))
            rings.append(ring)
        _add_loft_tube(bm, uv_layer, part_layer, rings, mat_idx, pid, uv_rect, True, True, True, True)

    # --- LEFT ARM: Tactical Upper Sleeve + Bare Organic Sculpted Forearm & Organic 5-Finger Hand ---
    sh_l, el_l, wr_l = Vector(SHOULDER_L), Vector(ELBOW_L), Vector(WRIST_L)
    mid_bicep_l = sh_l.lerp(el_l, 0.62)
    # Upper tactical sleeve (deltoid -> mid-bicep)
    build_arm_tube(
        sh_l - (el_l - sh_l).normalized() * 0.035, mid_bicep_l,
        [(0.00, 0.068, 0.072), (0.25, 0.060, 0.062), (0.55, 0.052, 0.054), (0.85, 0.049, 0.050), (1.00, 0.051, 0.052)],
        MAT_SUIT, PART_ARM_L_SLEEVE, (0.04, 0.52, 0.44, 0.88)
    )
    # Bare organic lower bicep -> triple-loop elbow -> sculpted organic forearm -> slender wrist!
    ax_u_l = (el_l - sh_l).normalized()
    ax_f_l = (wr_l - el_l).normalized()
    # Continuous smooth organic path from sleeve cuff through elbow to wrist
    org_pts = [
        (mid_bicep_l - ax_u_l * 0.010, 0.045, 0.046),
        (sh_l.lerp(el_l, 0.82),        0.043, 0.044),
        (el_l - ax_u_l * 0.024,        0.042, 0.043),
        (el_l,                         0.041, 0.042),
        (el_l + ax_f_l * 0.025,        0.044, 0.043),  # Brachioradialis swell
        (el_l.lerp(wr_l, 0.25),        0.044, 0.042),
        (el_l.lerp(wr_l, 0.50),        0.038, 0.036),
        (el_l.lerp(wr_l, 0.75),        0.032, 0.030),
        (wr_l - ax_f_l * 0.015,        0.029, 0.025),
        (wr_l + ax_f_l * 0.008,        0.030, 0.023),
    ]
    ref_z = Vector((0.0, 0.0, 1.0))
    org_rings = []
    for i, (pt, rl, ru) in enumerate(org_pts):
        tang = (org_pts[min(len(org_pts)-1, i+1)][0] - org_pts[max(0, i-1)][0]).normalized()
        lat = ref_z.cross(tang).normalized()
        up = tang.cross(lat).normalized()
        ring = []
        for ic in range(arm_segs):
            ang = 2.0 * math.pi * ic / arm_segs
            p = pt + lat * (math.cos(ang) * rl) + up * (math.sin(ang) * ru)
            ring.append((p.x, p.y, p.z))
        org_rings.append(ring)
    _add_loft_tube(
        bm, uv_layer, part_layer, org_rings, MAT_SKIN, PART_ARM_L_SKIN,
        uv_rect=(0.56, 0.24, 0.80, 0.96), closed_u=True, cap_start=True, cap_end=True, smooth=True
    )
    # Sleek minimalist tactical cuff on left wrist (doesn't hide organic forearm!)
    _add_cylinder(
        bm, uv_layer, part_layer,
        tuple(el_l.lerp(wr_l, 0.80)), tuple(el_l.lerp(wr_l, 0.94)),
        0.034, 0.032, 16 if lod < 2 else 10, 2, MAT_ARMOR, PART_ARM_L_SKIN, (0.05, 0.55, 0.45, 0.95)
    )
    # Organic Left Hand (5 fingers!)
    _build_hand_and_5_fingers(bm, uv_layer, part_layer, 1.0, MAT_SKIN, PART_HAND_L, (0.81, 0.24, 0.98, 0.96), lod, is_cyber=False)

    # --- RIGHT ARM: Tactical Upper Sleeve + VISIBLY CYBERNETIC RIGHT FOREARM & BIONIC HAND ---
    sh_r, el_r, wr_r = Vector(SHOULDER_R), Vector(ELBOW_R), Vector(WRIST_R)
    # Upper arm sleeve right down to cybernetic elbow collar
    build_arm_tube(
        sh_r - (el_r - sh_r).normalized() * 0.035, el_r,
        [(0.00, 0.068, 0.072), (0.22, 0.060, 0.062), (0.50, 0.052, 0.054), (0.80, 0.047, 0.048), (0.92, 0.045, 0.046), (1.00, 0.044, 0.045)],
        MAT_SUIT, PART_ARM_R_SLEEVE, (0.54, 0.52, 0.94, 0.88)
    )

    # Cybernetic Elbow Socket Collar & Hinge Ring
    ax_r_t, dorsal_r_t, front_r_t = _arm_basis(-1.0)
    ax_r = Vector(ax_r_t)
    dorsal_r = Vector(dorsal_r_t)
    front_r = Vector(front_r_t)
    cyber_rot = Matrix((ax_r, front_r, dorsal_r)).transposed()

    _add_cylinder(
        bm, uv_layer, part_layer,
        tuple(el_r - ax_r * 0.025), tuple(el_r + ax_r * 0.032),
        0.048, 0.046, 18 if lod < 2 else 12, 2, MAT_ARMOR, PART_ARM_R_CYBER, (0.05, 0.05, 0.45, 0.45)
    )
    # Inner Dark Carbon-Titanium Cybernetic Core Chassis (slightly thinner so outer plates & pistons stand out!)
    _add_cylinder(
        bm, uv_layer, part_layer,
        tuple(el_r + ax_r * 0.025), tuple(wr_r - ax_r * 0.005),
        0.034, 0.024, 14 if lod < 2 else 10, 4, MAT_ARMOR, PART_ARM_R_CYBER, (0.55, 0.05, 0.95, 0.95)
    )
    # Exposed Metallic Hydraulic / Servo Actuator Rods along palmar-side of cyber forearm!
    for f_off in (-0.020, 0.020):
        p0 = el_r + ax_r * 0.035 + front_r * f_off - dorsal_r * 0.028
        p1 = wr_r - ax_r * 0.015 + front_r * (f_off * 0.72) - dorsal_r * 0.020
        _add_cylinder(
            bm, uv_layer, part_layer, tuple(p0), tuple(p1),
            0.0065, 0.0055, 10 if lod < 2 else 6, 2, MAT_ARMOR, PART_ARM_R_CYBER, (0.55, 0.55, 0.95, 0.95)
        )
    # Segmented Armored Outer Cybernetic Plates (3 articulated titanium cowling plates!)
    for idx_seg, (s0, s1, w_sz, d_off) in enumerate([
        (0.030, 0.105, 0.072, 0.028),
        (0.112, 0.185, 0.064, 0.025),
        (0.192, 0.242, 0.056, 0.022),
    ]):
        mid_a = 0.5 * (s0 + s1)
        length = s1 - s0
        c_top = el_r + ax_r * mid_a + dorsal_r * d_off
        _add_beveled_box(
            bm, uv_layer, part_layer,
            tuple(c_top), (length, w_sz, 0.016), cyber_rot,
            MAT_ARMOR, PART_ARM_R_CYBER, bevel=0.003, uv_rect=(0.05, 0.05, 0.45, 0.45), segments=1 if lod < 2 else 0
        )
        # Side ulnar blade-housing shroud plate
        c_side = el_r + ax_r * mid_a - front_r * (w_sz * 0.52) + dorsal_r * 0.004
        _add_beveled_box(
            bm, uv_layer, part_layer,
            tuple(c_side), (length, 0.014, 0.042), cyber_rot,
            MAT_ARMOR, PART_ARM_R_CYBER, bevel=0.0025, uv_rect=(0.05, 0.55, 0.45, 0.95), segments=1 if lod < 2 else 0
        )
    # Recessed Glowing Team-Accent Telemetry Strip along cyber forearm!
    telem_c = el_r + ax_r * 0.135 + front_r * 0.035 + dorsal_r * 0.014
    _add_beveled_box(
        bm, uv_layer, part_layer,
        tuple(telem_c), (0.165, 0.008, 0.012), cyber_rot,
        MAT_TEAM, PART_ARM_R_CYBER, bevel=0.001, uv_rect=(0.05, 0.05, 0.45, 0.45), segments=0
    )
    # Cybernetic Wrist Gimbal Ring
    _add_cylinder(
        bm, uv_layer, part_layer,
        tuple(wr_r - ax_r * 0.020), tuple(wr_r + ax_r * 0.005),
        0.032, 0.031, 14 if lod < 2 else 10, 1, MAT_ARMOR, PART_ARM_R_CYBER, (0.55, 0.05, 0.95, 0.45)
    )
    # Cybernetic Right Hand (5 individually articulated bionic fingers!)
    _build_hand_and_5_fingers(bm, uv_layer, part_layer, -1.0, MAT_ARMOR, PART_HAND_R, (0.55, 0.55, 0.95, 0.95), lod, is_cyber=True)


# =============================================================================
# 3. Cropped Cyberpunk Chest Rig, High Collar, Armor, Secondary Cable & 4 Authored Props
# =============================================================================

def build_armor_and_props(bm: bmesh.types.BMesh, uv_layer, part_layer, lod: int) -> None:
    """Build cropped tactical chest vest, high asymmetric tech-collar, compact pauldrons,
    belt, knee/shin armor, secondary neural data-cable, and all 4 authored props."""
    bev_seg = 1 if lod < 2 else 0

    # --- Sleek Form-Fitting Cropped Cyberpunk Tactical Vest (stops cleanly at Z=1.16 -> waist/hips 100% visible!) ---
    vest_cols = 32 if lod == 0 else (24 if lod == 1 else 16)
    vest_stations = [
        # (z, rx, ry_front, ry_back, y_center, chest_contour, plate_thick)
        (1.175, 0.149, 0.106, 0.106, 0.003, 0.05, 0.010),  # Cropped hem above waist
        (1.225, 0.163, 0.118, 0.115, 0.004, 0.35, 0.013),  # Lower rib wrap
        (1.285, 0.178, 0.138, 0.122, 0.004, 0.88, 0.015),  # Sculpted chest contour
        (1.345, 0.186, 0.135, 0.124, 0.006, 0.68, 0.014),  # Upper chest armor
        (1.400, 0.194, 0.118, 0.118, 0.008, 0.22, 0.013),  # Clavicle yoke
        (1.452, 0.172, 0.100, 0.104, 0.008, 0.00, 0.011),  # Shoulder collar top
    ]
    vest_outer = []
    vest_inner = []
    for z, rx, ryf, ryb, yc, chest, th in vest_stations:
        ro, ri = [], []
        for ic in range(vest_cols):
            ang = 2.0 * math.pi * ic / vest_cols
            sin_a, cos_a = math.sin(ang), math.cos(ang)
            ry = ryf if cos_a >= 0 else ryb
            # Slight tactical V-notch dip at front lower hem & V-cut collar opening at sternum top
            z_mod = z
            if z < 1.19 and cos_a > 0.3:
                z_mod -= 0.022 * (cos_a ** 2)
            px = rx * sin_a
            py = yc - ry * cos_a
            if chest > 0.0 and cos_a > 0.25:
                bust = math.exp(-((abs(sin_a) - 0.40) / 0.32) ** 2) * (cos_a ** 1.3)
                py -= 0.020 * chest * bust
            # Subtle armored sternum ridge on front center
            if cos_a > 0.72 and z > 1.24 and z < 1.39:
                ridge = math.exp(-(sin_a / 0.28) ** 2)
                py -= 0.008 * ridge
            ro.append((px, py, z_mod))
            ri.append((px * 0.90, yc + (py - yc) * 0.90, z_mod))
        vest_outer.append(ro)
        vest_inner.append(ri)

    _add_loft_tube(bm, uv_layer, part_layer, vest_outer, MAT_ARMOR, PART_CHEST_ARMOR, (0.02, 0.02, 0.48, 0.48), True, False, False, True)
    # Close bottom & top vest rims cleanly
    _add_loft_tube(bm, uv_layer, part_layer, [vest_inner[0], vest_outer[0]], MAT_ARMOR, PART_CHEST_ARMOR, (0.55, 0.05, 0.95, 0.45), True, False, False, False)
    _add_loft_tube(bm, uv_layer, part_layer, [vest_outer[-1], vest_inner[-1]], MAT_ARMOR, PART_CHEST_ARMOR, (0.55, 0.05, 0.95, 0.45), True, False, False, False)

    # Flush Angled Sternum Team-Accent Emblem Plate (sleek, contoured onto chest!)
    _add_beveled_box(
        bm, uv_layer, part_layer,
        (0.0, -0.144, 1.325), (0.064, 0.012, 0.068), Matrix.Rotation(math.radians(-6.0), 3, "X"),
        MAT_TEAM, PART_CHEST_ARMOR, bevel=0.0025, uv_rect=(0.0, 0.0, 0.25, 0.25), segments=0
    )
    # Sleek Glowing Team-Accent Collar-to-Rib Piping Bars on left & right chest!
    for side in (1.0, -1.0):
        rot_bar = Matrix.Rotation(math.radians(-22.0 * side), 3, "Z") @ Matrix.Rotation(math.radians(14.0 * side), 3, "Y")
        _add_beveled_box(
            bm, uv_layer, part_layer,
            (0.115 * side, -0.122, 1.355), (0.010, 0.008, 0.085), rot_bar,
            MAT_TEAM, PART_CHEST_ARMOR, bevel=0.001, uv_rect=(0.25, 0.0, 0.50, 0.25), segments=0
        )

    # Contoured Dorsal Spine Neural-Interface Pack + 3 Glowing Team Nodes (sleeker depth!)
    _add_beveled_box(
        bm, uv_layer, part_layer,
        (0.0, 0.132, 1.325), (0.125, 0.036, 0.215), Matrix.Rotation(math.radians(5.0), 3, "X"),
        MAT_ARMOR, PART_CHEST_ARMOR, bevel=0.007, uv_rect=(0.05, 0.05, 0.45, 0.45), segments=bev_seg
    )
    for nz in (1.260, 1.325, 1.390):
        _add_beveled_box(
            bm, uv_layer, part_layer,
            (0.0, 0.152, nz), (0.066, 0.010, 0.022), Matrix.Identity(3),
            MAT_TEAM, PART_CHEST_ARMOR, bevel=0.002, uv_rect=(0.25, 0.25, 0.50, 0.50), segments=0
        )

    # Signature High Asymmetric Cyberpunk Tech-Collar (frames head cleanly without obstructing face!)
    col_segs = 18 if lod < 2 else 12
    col_rings = []
    for ir, (rz, rad_x, rad_y, yc) in enumerate([
        (1.458, 0.106, 0.100, 0.006),
        (1.505, 0.114, 0.108, 0.008),
        (1.552, 0.118, 0.114, 0.012),
    ]):
        ring = []
        for ic in range(col_segs):
            # Open horseshoe across front chin/throat: angle from -125 deg around back to +125 deg!
            ang = math.radians(-128.0 + (256.0 * ic / max(1, col_segs - 1)))
            # Slightly taller on left side for crisp asymmetric cyberpunk design!
            asym_h = 0.016 * max(0.0, math.sin(ang)) * (ir / 2.0)
            px = math.sin(ang) * rad_x
            py = yc + math.cos(ang) * rad_y  # +Y is back!
            ring.append((px, py, rz + asym_h))
        col_rings.append(ring)
    # Give collar real wall thickness (inner + outer wall)
    outer_r = col_rings
    inner_r = [[(p[0]*0.88, p[1]*0.88, p[2]) for p in r] for r in col_rings]
    _add_loft_tube(bm, uv_layer, part_layer, outer_r, MAT_ARMOR, PART_CHEST_ARMOR, (0.05, 0.05, 0.45, 0.45), False, False, False, True)
    _add_loft_tube(bm, uv_layer, part_layer, list(reversed(inner_r)), MAT_ARMOR, PART_CHEST_ARMOR, (0.55, 0.55, 0.95, 0.95), False, False, False, True)
    # Glowing team-accent upper collar rim strip (super crisp top-down identification!)
    rim_rings = [outer_r[-1], inner_r[-1]]
    _add_loft_tube(bm, uv_layer, part_layer, rim_rings, MAT_TEAM, PART_CHEST_ARMOR, (0.0, 0.0, 1.0, 0.25), False, False, False, False)

    # Compact Sculpted Shoulder Pauldrons (mounted to upperarm_l/r cleanly; team-accent chevron/hex badges!)
    for side, pid_sh in [(1.0, PART_SHOULDER_L), (-1.0, PART_SHOULDER_R)]:
        sh = Vector(SHOULDER_L if side > 0 else SHOULDER_R)
        rot_sh = Matrix.Rotation(math.radians(-28.0 * side), 3, "Y")
        # Outer curved shoulder armor cap
        _add_beveled_box(
            bm, uv_layer, part_layer,
            (sh.x + 0.032 * side, sh.y + 0.004, sh.z + 0.034), (0.118, 0.132, 0.036), rot_sh,
            MAT_ARMOR, pid_sh, bevel=0.006, uv_rect=(0.05, 0.05, 0.45, 0.45), segments=bev_seg
        )
        # Team-accent shoulder emblem bar (high readability at 120px top-down!)
        _add_beveled_box(
            bm, uv_layer, part_layer,
            (sh.x + 0.045 * side, sh.y + 0.004, sh.z + 0.054), (0.072, 0.092, 0.010), rot_sh,
            MAT_TEAM, pid_sh, bevel=0.002, uv_rect=(0.0, 0.0, 0.25, 0.25), segments=0
        )

    # --- Slim Tactical Waist Belt + Left Hip Beacon Dock ---
    b_segs = 28 if lod < 2 else 18
    belt_rings = []
    for bz, br in [(0.935, 1.04), (0.985, 1.04), (0.985, 0.96), (0.935, 0.96)]:
        ring = []
        for ic in range(b_segs):
            ang = 2.0 * math.pi * ic / b_segs
            ring.append((math.sin(ang) * 0.162 * br, 0.002 - math.cos(ang) * 0.112 * br, bz))
        belt_rings.append(ring)
    _add_loft_tube(bm, uv_layer, part_layer, belt_rings, MAT_ARMOR, PART_BELT, (0.55, 0.05, 0.95, 0.45), True, False, False, False)
    # Front machined belt buckle
    _add_beveled_box(
        bm, uv_layer, part_layer,
        (0.0, -0.122, 0.960), (0.076, 0.022, 0.052), Matrix.Identity(3),
        MAT_ARMOR, PART_BELT, bevel=0.004, uv_rect=(0.05, 0.05, 0.45, 0.45), segments=bev_seg
    )
    # Left hip Beacon Docking Bracket (holds prop_beacon!)
    _add_beveled_box(
        bm, uv_layer, part_layer,
        (0.166, 0.010, 0.952), (0.024, 0.068, 0.044), Matrix.Identity(3),
        MAT_ARMOR, PART_BELT, bevel=0.003, uv_rect=(0.05, 0.55, 0.45, 0.95), segments=bev_seg
    )

    # --- Rigid Articulated Knee & Shin Guards (weighted 100% to calf_l/r so knees never bend armor!) ---
    for side, pid_k in [(1.0, PART_KNEE_L), (-1.0, PART_KNEE_R)]:
        kn = Vector(KNEE_L if side > 0 else KNEE_R)
        # Beveled knee cap
        _add_beveled_box(
            bm, uv_layer, part_layer,
            (kn.x, kn.y - 0.068, kn.z + 0.006), (0.092, 0.030, 0.104), Matrix.Rotation(math.radians(-6.0), 3, "X"),
            MAT_ARMOR, pid_k, bevel=0.007, uv_rect=(0.05, 0.05, 0.45, 0.45), segments=bev_seg
        )
        # Subtle glowing team strip on knee armor
        _add_beveled_box(
            bm, uv_layer, part_layer,
            (kn.x, kn.y - 0.084, kn.z + 0.008), (0.056, 0.008, 0.014), Matrix.Identity(3),
            MAT_TEAM, pid_k, bevel=0.001, uv_rect=(0.25, 0.0, 0.50, 0.25), segments=0
        )
        # Tapered upper shin plate
        _add_beveled_box(
            bm, uv_layer, part_layer,
            (kn.x, kn.y - 0.055, kn.z - 0.145), (0.082, 0.024, 0.185), Matrix.Rotation(math.radians(5.0), 3, "X"),
            MAT_ARMOR, pid_k, bevel=0.005, uv_rect=(0.05, 0.55, 0.45, 0.95), segments=bev_seg
        )

    # --- Secondary-Motion Element: Braided Neural Data-Cable / Tactical Shoulder Lanyard (sec_cable_01..04) ---
    bmap = {b["name"]: b for b in build_def_bone_specs()}
    c_pts = [
        Vector(bmap["sec_cable_01"]["head"]),
        Vector(bmap["sec_cable_01"]["tail"]),
        Vector(bmap["sec_cable_02"]["tail"]),
        Vector(bmap["sec_cable_03"]["tail"]),
        Vector(bmap["sec_cable_04"]["tail"]),
    ]
    # Interpolate smooth spline along the 4 cable bones
    cable_rings = []
    c_segs = 10 if lod < 2 else 6
    n_csteps = 16 if lod == 0 else (12 if lod == 1 else 8)
    for i in range(n_csteps + 1):
        u = i / n_csteps * (len(c_pts) - 1)
        idx = min(len(c_pts) - 2, int(u))
        f = u - idx
        pt = c_pts[idx].lerp(c_pts[idx + 1], f)
        tang = (c_pts[idx + 1] - c_pts[idx]).normalized()
        lat = Vector((1.0, 0.0, 0.0)).cross(tang)
        if lat.length < 1e-4:
            lat = Vector((0.0, 1.0, 0.0)).cross(tang)
        lat.normalize()
        up = tang.cross(lat).normalized()
        rad = 0.011 if i < n_csteps - 2 else 0.015  # weighted sensor fob at tip!
        ring = [tuple(pt + lat*(math.cos(2*math.pi*k/c_segs)*rad) + up*(math.sin(2*math.pi*k/c_segs)*rad)) for k in range(c_segs)]
        cable_rings.append(ring)
    _add_loft_tube(bm, uv_layer, part_layer, cable_rings, MAT_ARMOR, PART_SEC_CABLE, (0.55, 0.55, 0.95, 0.95), True, True, True, True)
    # Glowing team-accent sensor ring at cable tip!
    tip_p = c_pts[-1]
    _add_cylinder(
        bm, uv_layer, part_layer,
        tuple(tip_p - Vector((0, 0, -0.016))), tuple(tip_p - Vector((0, 0, 0.008))),
        0.017, 0.016, 10 if lod < 2 else 6, 1, MAT_TEAM, PART_SEC_CABLE, (0.0, 0.0, 0.25, 0.25)
    )

    # =========================================================================
    # 4 Authored Cyberpunk Props (Emitter, Forearm Blade, Power Cell, Beacon)
    # =========================================================================
    ax_r_t, dorsal_r_t, front_r_t = _arm_basis(-1.0)
    ax_r = Vector(ax_r_t)
    dorsal_r = Vector(dorsal_r_t)
    front_r = Vector(front_r_t)
    el_r = Vector(ELBOW_R)
    cyber_rot = Matrix((ax_r, front_r, dorsal_r)).transposed()

    # 1) INTEGRATED WRIST EMITTER (mounted on dorsal/radial right cybernetic forearm)
    em_base = el_r + ax_r * 0.145 + dorsal_r * 0.044 + front_r * 0.012
    # Main rail housing
    _add_beveled_box(
        bm, uv_layer, part_layer,
        tuple(em_base), (0.185, 0.040, 0.028), cyber_rot,
        MAT_ARMOR, PART_PROP_EMITTER, bevel=0.003, uv_rect=(0.05, 0.05, 0.45, 0.45), segments=bev_seg
    )
    # Twin upper focusing rails
    for f_off in (-0.013, 0.013):
        rail_c = el_r + ax_r * 0.215 + dorsal_r * 0.050 + front_r * (0.012 + f_off)
        _add_beveled_box(
            bm, uv_layer, part_layer,
            tuple(rail_c), (0.088, 0.009, 0.016), cyber_rot,
            MAT_ARMOR, PART_PROP_EMITTER, bevel=0.0015, uv_rect=(0.55, 0.05, 0.95, 0.45), segments=0
        )
    # Emitter muzzle focusing nozzle & glowing lens ring (matches socket_emitter_muzzle!)
    muz_p0 = el_r + ax_r * 0.228 + dorsal_r * 0.044 + front_r * 0.012
    muz_p1 = el_r + ax_r * 0.256 + dorsal_r * 0.044 + front_r * 0.012
    _add_cylinder(
        bm, uv_layer, part_layer, tuple(muz_p0), tuple(muz_p1),
        0.014, 0.012, 12 if lod < 2 else 8, 1, MAT_TEAM, PART_PROP_EMITTER, (0.0, 0.0, 0.25, 0.25)
    )

    # 2) RETRACTABLE FOREARM BLADE (skinned 100% to prop_blade_r on ulnar right forearm!)
    # Sculpted twin-beveled monomolecular blade with ceramic spine + glowing energy cutting edge!
    b_head = Vector(bmap["prop_blade_r"]["head"])
    # Blade spine (tang + dark ceramic rib)
    blade_stations = [
        # (along_ax, width_front, thick_dorsal)
        (0.000, 0.022, 0.008),
        (0.060, 0.028, 0.007),
        (0.160, 0.025, 0.006),
        (0.260, 0.018, 0.004),
        (0.320, 0.008, 0.002),
        (0.345, 0.001, 0.001),  # Razor point!
    ]
    # Dark ceramic blade body
    bl_rings = []
    for da, w, th in blade_stations:
        c = b_head + ax_r * da
        ring = [
            tuple(c + front_r * (w * 0.55)),          # inner spine edge
            tuple(c + dorsal_r * th),                  # dorsal ridge
            tuple(c - front_r * (w * 0.35)),           # seam to energy edge
            tuple(c - dorsal_r * th),                  # ventral ridge
        ]
        bl_rings.append(ring)
    _add_loft_tube(bm, uv_layer, part_layer, bl_rings, MAT_ARMOR, PART_PROP_BLADE, (0.05, 0.05, 0.45, 0.45), True, True, True, False)

    # Luminous Team-Accent Monomolecular Cutting Edge along outer blade profile!
    edge_rings = []
    for da, w, th in blade_stations:
        c = b_head + ax_r * da
        ring = [
            tuple(c - front_r * (w * 0.32) + dorsal_r * (th * 0.72)),
            tuple(c - front_r * (w * 1.15)),  # sharp outer glowing cutting edge!
            tuple(c - front_r * (w * 0.32) - dorsal_r * (th * 0.72)),
            tuple(c - front_r * (w * 0.20)),
        ]
        edge_rings.append(ring)
    _add_loft_tube(bm, uv_layer, part_layer, edge_rings, MAT_TEAM, PART_PROP_BLADE, (0.0, 0.0, 0.25, 0.25), True, True, True, False)

    # 3) REMOVABLE POWER CELL (skinned 100% to prop_power_cell; sits cleanly in right emitter side bay!)
    pc_head = Vector(bmap["prop_power_cell"]["head"])
    pc_tail = Vector(bmap["prop_power_cell"]["tail"])
    pc_dir = (pc_tail - pc_head).normalized()
    # Hexagonal metallic rear & front end-caps
    _add_cylinder(
        bm, uv_layer, part_layer,
        tuple(pc_head), tuple(pc_head + pc_dir * 0.022),
        0.0125, 0.0125, 6, 1, MAT_ARMOR, PART_PROP_CELL, (0.05, 0.05, 0.45, 0.45), smooth=False
    )
    _add_cylinder(
        bm, uv_layer, part_layer,
        tuple(pc_tail - pc_dir * 0.022), tuple(pc_tail),
        0.0125, 0.0115, 6, 1, MAT_ARMOR, PART_PROP_CELL, (0.05, 0.05, 0.45, 0.45), smooth=False
    )
    # Central glowing Team-Accent energy core cylinder (super readable during reload handoff!)
    _add_cylinder(
        bm, uv_layer, part_layer,
        tuple(pc_head + pc_dir * 0.020), tuple(pc_tail - pc_dir * 0.020),
        0.0108, 0.0108, 12 if lod < 2 else 8, 1, MAT_TEAM, PART_PROP_CELL, (0.0, 0.0, 0.25, 0.25), smooth=True
    )

    # 4) DEPLOYABLE RECON BEACON / MICRO-DRONE (skinned 100% to prop_beacon; docked on left hip belt!)
    bc_base = Vector(bmap["prop_beacon"]["head"])  # (0.168, 0.010, 0.955) -> Z=0 at base when deployed!
    # Lower octagonal armored chassis
    _add_cylinder(
        bm, uv_layer, part_layer,
        tuple(bc_base), tuple(bc_base + Vector((0, 0, 0.032))),
        0.044, 0.038, 8, 1, MAT_ARMOR, PART_PROP_BEACON, (0.05, 0.05, 0.45, 0.45), smooth=False
    )
    # Glowing 360-degree Team-Accent recon core ring!
    _add_cylinder(
        bm, uv_layer, part_layer,
        tuple(bc_base + Vector((0, 0, 0.032))), tuple(bc_base + Vector((0, 0, 0.056))),
        0.034, 0.034, 12 if lod < 2 else 8, 1, MAT_TEAM, PART_PROP_BEACON, (0.0, 0.0, 0.25, 0.25), smooth=True
    )
    # Top armored cap + mini sensor antenna mast
    _add_cylinder(
        bm, uv_layer, part_layer,
        tuple(bc_base + Vector((0, 0, 0.056))), tuple(bc_base + Vector((0, 0, 0.076))),
        0.038, 0.022, 8, 1, MAT_ARMOR, PART_PROP_BEACON, (0.05, 0.55, 0.45, 0.95), smooth=False
    )
    _add_cylinder(
        bm, uv_layer, part_layer,
        tuple(bc_base + Vector((0, 0, 0.074))), tuple(bc_base + Vector((0, 0, 0.105))),
        0.004, 0.0025, 6, 1, MAT_TEAM, PART_PROP_BEACON, (0.0, 0.0, 0.25, 0.25), smooth=True
    )
    # 3 angled stabilizer fins / landing struts around beacon perimeter
    for k in range(3):
        ang = math.radians(k * 120.0 + 30.0)
        fx = math.cos(ang) * 0.044
        fy = math.sin(ang) * 0.044
        rot_fin = Matrix.Rotation(ang, 3, "Z") @ Matrix.Rotation(math.radians(18.0), 3, "Y")
        _add_beveled_box(
            bm, uv_layer, part_layer,
            (bc_base.x + fx, bc_base.y + fy, bc_base.z + 0.024),
            (0.024, 0.010, 0.048), rot_fin,
            MAT_ARMOR, PART_PROP_BEACON, bevel=0.0015, uv_rect=(0.55, 0.05, 0.95, 0.45), segments=0
        )


def build_operative_mesh_lod(name: str, materials: list, lod: int) -> tuple[bpy.types.Object, list[int]]:
    """Build one complete Operative LOD mesh (lod=0, 1, or 2), returning (obj, per_vert_part_ids)."""
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    part_layer = bm.verts.layers.int.new("part_id")

    build_head_and_face(bm, uv_layer, part_layer, lod)
    build_torso_and_legs(bm, uv_layer, part_layer, lod)
    build_arms_and_hands(bm, uv_layer, part_layer, lod)
    build_armor_and_props(bm, uv_layer, part_layer, lod)

    # Guarantee consistent outward normals & clean mesh (zero loose verts / degenerate faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    loose_verts = [v for v in bm.verts if not v.link_faces]
    if loose_verts:
        bmesh.ops.delete(bm, geom=loose_verts, context="VERTS")

    # Extract per-vertex part IDs in exact final vertex order
    bm.verts.ensure_lookup_table()
    part_ids = [v[part_layer] for v in bm.verts]

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    for m in materials:
        mesh.materials.append(m)

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)

    # Store part_ids as an integer vertex attribute for downstream weight & shape-key passes
    attr = mesh.attributes.new(name="morphrig_part_id", type="INT", domain="POINT")
    attr.data.foreach_set("value", part_ids)

    # Compute actual triangle count
    tri_count = sum(max(1, len(p.vertices) - 2) for p in mesh.polygons)
    print(f"Built {name} (LOD{lod}): verts={len(mesh.vertices)}, polys={len(mesh.polygons)}, tris={tri_count}")
    return obj, part_ids


def build_standalone_beacon_mesh(materials: list) -> bpy.types.Object:
    """Build standalone deployable Recon Beacon prop mesh centered at ground origin (0,0,0) for UE world spawning."""
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    part_layer = bm.verts.layers.int.new("part_id")

    bc_base = Vector((0.0, 0.0, 0.0))
    _add_cylinder(bm, uv_layer, part_layer, tuple(bc_base), tuple(bc_base + Vector((0, 0, 0.032))), 0.044, 0.038, 12, 1, MAT_ARMOR, PART_PROP_BEACON, (0.05, 0.05, 0.45, 0.45), smooth=False)
    _add_cylinder(bm, uv_layer, part_layer, tuple(bc_base + Vector((0, 0, 0.032))), tuple(bc_base + Vector((0, 0, 0.056))), 0.034, 0.034, 16, 1, MAT_TEAM, PART_PROP_BEACON, (0.0, 0.0, 0.25, 0.25), smooth=True)
    _add_cylinder(bm, uv_layer, part_layer, tuple(bc_base + Vector((0, 0, 0.056))), tuple(bc_base + Vector((0, 0, 0.076))), 0.038, 0.022, 12, 1, MAT_ARMOR, PART_PROP_BEACON, (0.05, 0.55, 0.45, 0.95), smooth=False)
    _add_cylinder(bm, uv_layer, part_layer, tuple(bc_base + Vector((0, 0, 0.074))), tuple(bc_base + Vector((0, 0, 0.110))), 0.004, 0.0025, 8, 1, MAT_TEAM, PART_PROP_BEACON, (0.0, 0.0, 0.25, 0.25), smooth=True)
    for k in range(3):
        ang = math.radians(k * 120.0 + 30.0)
        rot_fin = Matrix.Rotation(ang, 3, "Z") @ Matrix.Rotation(math.radians(18.0), 3, "Y")
        _add_beveled_box(bm, uv_layer, part_layer, (math.cos(ang)*0.044, math.sin(ang)*0.044, 0.024), (0.024, 0.010, 0.048), rot_fin, MAT_ARMOR, PART_PROP_BEACON, bevel=0.0015, uv_rect=(0.55, 0.05, 0.95, 0.45), segments=1)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("SM_Operative_Beacon")
    bm.to_mesh(mesh)
    bm.free()
    for m in materials:
        mesh.materials.append(m)
    obj = bpy.data.objects.new("SM_Operative_Beacon", mesh)
    return obj
