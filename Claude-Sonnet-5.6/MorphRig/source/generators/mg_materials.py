"""Blender materials using the baked maps (relative paths next to the .blend)."""
import os
import bpy

from mg_params import MATERIALS, TEAM


def _image(path, noncolor):
    img = bpy.data.images.load(path, check_existing=True)
    if noncolor:
        img.colorspace_settings.name = "Non-Color"
    return img


def build(texdir, team="A"):
    for name in MATERIALS:
        m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        out.location = (600, 0)
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.location = (300, 0)
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        short = name[2:]

        def tex(fname, noncolor, y):
            node = nt.nodes.new("ShaderNodeTexImage")
            node.image = _image(os.path.join(texdir, fname), noncolor)
            node.location = (-420, y)
            return node

        if name == "M_Accent":
            base = tex("T_Accent_BaseColor_Team%s.png" % team, False, 200)
            base.name = "AccentBase"
            mask = tex("T_Accent_Mask.png", True, -150)
            nt.links.new(base.outputs["Color"], bsdf.inputs["Base Color"])
            sep = nt.nodes.new("ShaderNodeSeparateColor")
            nt.links.new(mask.outputs["Color"], sep.inputs["Color"])
            mx = nt.nodes.new("ShaderNodeMath")
            mx.operation = "MAXIMUM"
            nt.links.new(sep.outputs["Red" if team == "A" else "Green"], mx.inputs[0])
            nt.links.new(sep.outputs["Blue"], mx.inputs[1])
            mul = nt.nodes.new("ShaderNodeMath")
            mul.operation = "MULTIPLY"
            mul.inputs[1].default_value = 0.9
            nt.links.new(mx.outputs[0], mul.inputs[0])
            nt.links.new(base.outputs["Color"], bsdf.inputs["Emission Color"])
            nt.links.new(mul.outputs[0], bsdf.inputs["Emission Strength"])
            bsdf.inputs["Roughness"].default_value = 0.35
            m.diffuse_color = (*TEAM[team]["color"], 1)
            continue
        base = tex("T_%s_BaseColor.png" % short, False, 260)
        orm = tex("T_%s_ORM.png" % short, True, -20)
        nrm = tex("T_%s_Normal.png" % short, True, -300)
        nt.links.new(base.outputs["Color"], bsdf.inputs["Base Color"])
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        sep.location = (-60, -20)
        nt.links.new(orm.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (0, -300)
        nt.links.new(nrm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
        if name in ("M_Hair", "M_Skin"):
            m.use_backface_culling = False
        if name == "M_Skin":
            bsdf.inputs["Subsurface Weight"].default_value = 0.25
            bsdf.inputs["Subsurface Scale"].default_value = 0.004
    return [bpy.data.materials[n] for n in MATERIALS]
