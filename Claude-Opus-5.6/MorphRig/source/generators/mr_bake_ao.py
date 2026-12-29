"""MORPHRIG step 2a (inside Blender): ambient occlusion of the assembled LOD0 per material set -> npz"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, numpy as np, pickle, time, mr_build_blend as BB
a = sys.argv[sys.argv.index('--') + 1:]; cache = a[0]; res = int(a[1]) if len(a) > 1 else 2048; t = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; col = bpy.data.collections.new('m'); sc.collection.children.link(col); mats = BB.simple_materials(); parts = pickle.load(open(os.path.join(cache, 'parts.pkl'), 'rb')); ob, vm = BB.make_mesh(parts, 0, 'ao', col, mats); im = {}
for k, m in mats.items(): im[k] = bpy.data.images.new('ao_' + k, res, res, float_buffer=True, is_data=True); n = m.node_tree.nodes.new('ShaderNodeTexImage'); n.image = im[k]; m.node_tree.nodes.active = n
sc.render.engine = 'CYCLES'; p = bpy.context.preferences.addons['cycles'].preferences; p.compute_device_type = 'OPTIX'; p.get_devices()
for d in p.devices: d.use = d.type == 'OPTIX'
sc.cycles.device = 'GPU'; sc.cycles.samples = 48; w = bpy.data.worlds.new('w'); sc.world = w; w.light_settings.distance = .16
ob.select_set(True); bpy.context.view_layer.objects.active = ob; bpy.ops.object.bake(type='AO', margin=8, use_clear=True); out = {}
for k, i in im.items(): b = np.empty(res * res * 4, np.float32); i.pixels.foreach_get(b); out[k] = b.reshape(res, res, 4)[::-1, :, 0].astype(np.float16)
np.savez(os.path.join(cache, 'ao.npz'), **out); print('AO baked', res, round(time.time() - t, 1), 's', {k: round(float(v.mean()), 2) for k, v in out.items()})
