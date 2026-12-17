"""Non-overlapping UV development, procedural micro-surface maps and LODs."""
from studio import *
from model import materials
import shutil,numpy as np
def unwrap(ob):
    active(ob)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(61),island_margin=.0014,margin_method='FRACTION',correct_aspect=False)
    bpy.ops.object.mode_set(mode='OBJECT')
def surface(ob):
    n=1024
    y,x=np.mgrid[0:n,0:n]/n*2*math.pi
    bias=np.random.default_rng(42).standard_normal((n,n))
    weave=np.sin(x*92)*np.sin(y*184)*.52+np.sin((x+y)*112)*.22+np.cos((x-y)*112)*.27+bias*.13
    def write(name,rgb):
        rgba=np.stack([*rgb,np.ones_like(x)],2).clip(0,1).astype('f')
        im=bpy.data.images.new(name,n,n,alpha=False)
        im.colorspace_settings.name='Non-Color'
        im.pixels.foreach_set(rgba.ravel())
        path=root/'source/textures'/(name+'.png')
        im.filepath_raw=str(path)
        im.file_format='PNG'; im.save()
        shutil.copy(path,root/'export/textures')
        im.pack()
        return im
    image=write('Loom',[(weave*.083+.883)]*3)
    dy,dx=np.gradient(weave)
    norm=write('Loom_N',[.5-.235*dx,.5-.235*dy,(1-(.47*dx)**2-(.47*dy)**2).clip(0,1)**.5*.5+.5])
    nt=ob.data.materials['Fiber'].node_tree
    def node(t,x,y):
        a=nt.nodes.new('ShaderNode'+t);a.location=(x,y);return a
    main=nt.nodes.get('Principled BSDF')
    vert=next(n for n in nt.nodes if n.type=='VERTEX_COLOR')
    coord=node('TexCoord',-1420,0)
    scale=node('VectorMath',-1200,0);scale.operation='SCALE';scale.inputs['Scale'].default_value=9
    nt.links.new(coord.outputs['UV'],scale.inputs[0])
    for im,y in [(image,0),(norm,-400)]:
        tex=node('TexImage',-950,y);tex.image=im
        nt.links.new(scale.outputs[0],tex.inputs[0])
        if im==image:
            mix=node('MixRGB',-320,120);mix.blend_type='MULTIPLY';mix.inputs[0].default_value=1
            nt.links.new(vert.outputs[0],mix.inputs[1]);nt.links.new(tex.outputs[0],mix.inputs[2])
            nt.links.new(mix.outputs[0],main.inputs['Base Color'])
        else:
            bump=node('NormalMap',-390,-270);bump.inputs[0].default_value=.6
            nt.links.new(tex.outputs[0],bump.inputs[1]);nt.links.new(bump.outputs[0],main.inputs['Normal'])
def tris(o):
    return sum(len(f.vertices)-2 for f in o.data.polygons)
def lods(ob):
    meshes=[ob]
    for i,cap in enumerate((38600,19100),1):
        obj=ob.copy();obj.data=ob.data.copy()
        bpy.context.collection.objects.link(obj)
        obj.name='Operative_LOD'+str(i)
        obj.data.name=obj.name
        active(obj)
        dec=obj.modifiers.new('Reduction','DECIMATE'); dec.ratio=cap/tris(obj);dec.use_collapse_triangulate=True
        bpy.ops.object.modifier_apply(modifier=dec.name)
        bpy.ops.object.vertex_group_limit_total(group_select_mode='ALL',limit=8)
        bpy.ops.object.vertex_group_normalize_all(lock_active=False)
        meshes.append(obj)
    return meshes
def report(meshes):
    import json
    a=[]
    for o in meshes:
        mesh=o.data
        used={f.material_index for f in mesh.polygons}
        a.append(dict(name=o.name,triangles=tris(o),vertices=len(mesh.vertices),
             max_influences=max(len(v.groups) for v in mesh.vertices),unweighted=sum(not v.groups for v in mesh.vertices),
             materials=[m.name for j,m in enumerate(mesh.materials) if j in used],height_m=max(v.co.z for v in mesh.vertices)-min(v.co.z for v in mesh.vertices)))
    print('MEASURE',a,flush=True)
    (root/'docs/material_and_lod_report.json').write_text(json.dumps(dict(lods=a,skeleton_bones=len(bones),
        weighted_bones=len({meshes[0].vertex_groups[g.group].name for v in meshes[0].data.vertices for g in v.groups}),
        properties_roughness_metallic=materials,base_color='Pigment corner color attribute. Team replaces marked faces using one vector parameter.',
        textures=['Loom 1024 x 1024 linear scalar weave','Loom_N 1024 x 1024 tangent normal, OpenGL +Y. Green inverted by Unreal importer.'],
        memory_estimate='2.0 MiB for BC1 + BC5 including mip chains, or 10.67 MiB RGBA8 uncompressed with mipmaps. Vertex colors stored in mesh.',
        reduction='Quadric edge collapse in bind pose with carried groups, colors and UVs. Same full hierarchy and slots.'),indent=2)+'\n')
