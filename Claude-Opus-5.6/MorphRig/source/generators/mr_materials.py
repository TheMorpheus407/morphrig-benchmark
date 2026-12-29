"""MORPHRIG - Blender materials (Principled) reading the painted texture sets by relative path."""
import bpy, os

def _img(path, cs):
    im = bpy.data.images.load(path, check_existing=True); im.colorspace_settings.name = cs; return im

def make(texdir, accent=(.02, .62, .78), icon='A'):
    out = {}
    for k in ('skin', 'eyes', 'hair', 'suit', 'armor'):
        K = k.capitalize(); m = bpy.data.materials.new('M_Operative_' + K); m.use_nodes = True; nt = m.node_tree; b = nt.nodes['Principled BSDF']; f = lambda s: os.path.join(texdir, f'T_Operative_{K}_{s}.png'); b.location = (300, 0); L = nt.links.new
        def tex(s, cs, y): n = nt.nodes.new('ShaderNodeTexImage'); n.image = _img(f(s), cs); n.location = (-700, y); n.label = s; return n
        def math(op, x, y, *v): n = nt.nodes.new('ShaderNodeMath'); n.operation = op; n.location = (x, y); [setattr(n.inputs[i], 'default_value', q) for i, q in enumerate(v) if q is not None]; return n
        if not os.path.exists(f('BaseColor')): b.inputs['Base Color'].default_value = (.3, .3, .3, 1); out[k] = m; continue
        c = tex('BaseColor', 'sRGB', 300); o = tex('ORM', 'Non-Color', 0); n = tex('Normal', 'Non-Color', -300); sp = nt.nodes.new('ShaderNodeSeparateColor'); sp.location = (-350, 0); L(o.outputs['Color'], sp.inputs[0]); nm = nt.nodes.new('ShaderNodeNormalMap'); nm.location = (-350, -300); L(n.outputs['Color'], nm.inputs['Color']); L(nm.outputs['Normal'], b.inputs['Normal']); L(sp.outputs[1], b.inputs['Roughness']); L(sp.outputs[2], b.inputs['Metallic'])
        ao = nt.nodes.new('ShaderNodeMix'); ao.data_type = 'RGBA'; ao.blend_type = 'MULTIPLY'; ao.location = (0, 250); ao.inputs[0].default_value = .55; L(c.outputs['Color'], ao.inputs[6]); cv = nt.nodes.new('ShaderNodeCombineColor'); cv.location = (-170, 120); [L(sp.outputs[0], cv.inputs[i]) for i in range(3)]; L(cv.outputs[0], ao.inputs[7]); src = ao.outputs[2]
        ac = nt.nodes.new('ShaderNodeRGB'); ac.name = ac.label = 'TeamAccent'; ac.outputs[0].default_value = (*accent, 1); ac.location = (-350, 520); b.inputs['Emission Strength'].default_value = 0
        if k in ('suit', 'armor'):
            mk = tex('Mask', 'Non-Color', 600); sm = nt.nodes.new('ShaderNodeSeparateColor'); sm.location = (-350, 700); L(mk.outputs['Color'], sm.inputs[0]); ico = math('MAXIMUM', -170, 700); L(sm.outputs[0], ico.inputs[0]); L(sm.outputs[2] if icon == 'A' else mk.outputs['Alpha'], ico.inputs[1]); mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.location = (130, 420); L(ico.outputs[0], mx.inputs[0]); L(src, mx.inputs[6]); L(ac.outputs[0], mx.inputs[7]); src = mx.outputs[2]; L(ac.outputs[0], b.inputs['Emission Color']); es = math('MULTIPLY', 130, 650, None, 6.0); L(sm.outputs[1], es.inputs[0]); L(es.outputs[0], b.inputs['Emission Strength'])
        elif k in ('skin', 'eyes'): L(ac.outputs[0], b.inputs['Emission Color']); es = math('MULTIPLY', 130, 650, None, 5.0 if k == 'skin' else .9); L(o.outputs['Alpha'], es.inputs[0]); L(es.outputs[0], b.inputs['Emission Strength'])
        L(src, b.inputs['Base Color'])
        if k == 'skin': b.inputs['Subsurface Weight'].default_value = .16; b.inputs['Subsurface Radius'].default_value = (.010, .0035, .0018); b.inputs['Subsurface Scale'].default_value = 1.0; b.inputs['Specular IOR Level'].default_value = .42
        if k == 'skin':          # roughness as a mask, same as in Unreal: no scattering on enamel, no highlights in the mouth cavity
            for name, y, v in (('Subsurface Weight', -120, (.22, .32, 0, .16)), ('Specular IOR Level', -420, (.86, .97, .42, 0))):
                r = nt.nodes.new('ShaderNodeMapRange'); r.interpolation_type = 'SMOOTHSTEP'; r.location = (0, y); [setattr(r.inputs[i + 1], 'default_value', q) for i, q in enumerate(v)]; L(sp.outputs[1], r.inputs[0]); L(r.outputs[0], b.inputs[name])
        if k == 'eyes': b.inputs['Coat Weight'].default_value = 1.0; b.inputs['Coat Roughness'].default_value = .03
        if k == 'hair': ct = math('GREATER_THAN', 0, 520, None, .38); L(c.outputs['Alpha'], ct.inputs[0]); L(ct.outputs[0], b.inputs['Alpha']); b.inputs['Anisotropic'].default_value = .5
        out[k] = m
    return out
