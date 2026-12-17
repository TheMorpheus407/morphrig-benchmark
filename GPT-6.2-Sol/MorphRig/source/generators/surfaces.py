"""Original textile and ceramic skin shaders shared by the three silhouettes."""

import math
import shutil
from pathlib import Path

import bpy
import numpy as np

# Display-referred design palette, converted to linear before shading.
PALETTE = {
    'skin': ((.49, .29, .216), .53, 0),
    'fabric': ((.207, .181, .211), .80, .025),
    'armor': ((.765, .707, .594), .43, .22),
    'trim': ((.355, .217, .142), .38, .68),
    'accent': ((.140, .772, .692), .34, .24),
    'dark': ((.078, .098, .117), .36, .52),
    'face': ((.49, .29, .216), .54, 0),
    'rubber': ((.100, .100, .122), .72, .035),
}
TEAM_B = (.94, .455, .191)
TEXTURES = (
    'Fabric_BaseColor.png', 'Fabric_ORM.png', 'Fabric_Normal.png',
    'Armor_BaseColor.png', 'Armor_ORM.png', 'Armor_Normal.png',
)


def linear(value):
    return value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4


def _save_image(destination, pixels, color=False):
    dimension = pixels.shape[0]
    img = bpy.data.images.new(destination.stem, width=dimension, height=dimension, alpha=False, float_buffer=False)
    if not color:
        img.colorspace_settings.name = 'Non-Color'
    rgba = np.dstack((pixels.clip(0, 1), np.ones((dimension, dimension), dtype=np.float32)))
    img.pixels.foreach_set(np.ascontiguousarray(rgba, dtype=np.float32).ravel())
    img.filepath_raw = str(destination)
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)


def generate_maps(project):
    destination = project / 'source/textures'
    destination.mkdir(parents=True, exist_ok=True)
    n = 512
    u, v = np.meshgrid(np.arange(n)/n, np.arange(n)/n)
    rng = np.random.default_rng(724)
    rand = rng.standard_normal((n, n))
    s, t = 2*math.pi*u, 2*math.pi*v
    diagonal = .5 + .5*np.cos(32*s + 32*t)
    threads = .50*np.cos(64*s)*np.cos(64*t) + .20*np.sin(32*s+32*t) + .10*np.cos(128*t)
    armor_grain = .25*np.cos(24*s + 16*t) + .22*np.cos(55*s - 38*t) + .13*np.cos(98*s+19*t)
    profiles = (
        ('Fabric', .86 + .047*threads + .022*diagonal + .012*rand, .78 + .055*threads, .03, .055*threads + .009*rand),
        ('Armor', .94 + .028*armor_grain + .013*rand, .42 + .038*armor_grain + .016*rand, .26, .030*armor_grain + .010*rand),
    )
    for name, macro, roughness, metal, height in profiles:
        color = np.stack([macro]*3, axis=-1)
        orm = np.stack([.93+.06*height, roughness, np.full_like(u, metal)], axis=-1)
        du = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 1.45
        dv = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 1.45
        length = np.sqrt(1 + du**2 + dv**2)
        normal = np.stack([.5-.5*du/length, .5-.5*dv/length, .5+.5/length], axis=-1)
        _save_image(destination / f'{name}_BaseColor.png', color, True)
        _save_image(destination / f'{name}_ORM.png', orm)
        _save_image(destination / f'{name}_Normal.png', normal)
    for name in TEXTURES:
        shutil.copy2(destination / name, project / 'export/textures' / name)


def build_materials(project):
    mats = {}
    for name, (rgb, rough, metal) in PALETTE.items():
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        mat.diffuse_color = (*map(linear, rgb), 1.0)
        mat.roughness = rough
        mat.metallic = metal
        shader = mat.node_tree.nodes.get('Principled BSDF')
        shader.inputs['Base Color'].default_value = mat.diffuse_color
        shader.inputs['Roughness'].default_value = rough
        shader.inputs['Metallic'].default_value = metal
        if name == 'skin':
            shader.inputs['Subsurface Weight'].default_value = .065
            shader.inputs['Subsurface Radius'].default_value = (1.0, .35, .2)
            shader.inputs['Subsurface Scale'].default_value = .016
        elif name == 'accent':
            shader.inputs['Emission Color'].default_value = mat.diffuse_color
            shader.inputs['Emission Strength'].default_value = .31
            mat['team_1_srgb'] = list(rgb)
            mat['team_2_srgb'] = list(TEAM_B)
        elif name in ('fabric', 'armor'):
            label = name.title()
            tree = mat.node_tree
            uv = tree.nodes.new('ShaderNodeUVMap')
            uv.uv_map = 'DetailUV'
            uv.location = (-660, 80)
            maps = []
            for index, channel in enumerate(('BaseColor', 'ORM', 'Normal')):
                node = tree.nodes.new('ShaderNodeTexImage')
                image = bpy.data.images.load(str(project / 'source/textures' / f'{label}_{channel}.png'), check_existing=True)
                image.colorspace_settings.name = 'sRGB' if index == 0 else 'Non-Color'
                image.pack()
                image.filepath = f'//textures/{label}_{channel}.png'
                node.image = image
                node.location = (-435, 290 - index*305)
                tree.links.new(uv.outputs['UV'], node.inputs['Vector'])
                maps.append(node)
            modulate = tree.nodes.new('ShaderNodeMixRGB')
            modulate.blend_type = 'MULTIPLY'
            modulate.inputs[0].default_value = 1.0
            modulate.inputs[2].default_value = mat.diffuse_color
            modulate.location = (-85, 275)
            tree.links.new(maps[0].outputs['Color'], modulate.inputs[1])
            tree.links.new(modulate.outputs[0], shader.inputs['Base Color'])
            split = tree.nodes.new('ShaderNodeSeparateColor')
            split.location = (-115, -10)
            tree.links.new(maps[1].outputs['Color'], split.inputs[0])
            tree.links.new(split.outputs[1], shader.inputs['Roughness'])
            tree.links.new(split.outputs[2], shader.inputs['Metallic'])
            normal = tree.nodes.new('ShaderNodeNormalMap')
            normal.uv_map = 'DetailUV'
            normal.inputs['Strength'].default_value = .22 if name == 'armor' else .42
            normal.location = (-100, -319)
            tree.links.new(maps[2].outputs['Color'], normal.inputs['Color'])
            tree.links.new(normal.outputs[0], shader.inputs['Normal'])
        mats[name] = mat
    return mats
