"""Rebuild the unit and motion libraries with UE's legacy skeletal importer."""
from pathlib import Path
import unreal as u, json, os
base=Path(u.Paths.convert_relative_path_to_full(u.Paths.project_dir())).resolve().parent
AT=u.AssetToolsHelpers.get_asset_tools()
EA=u.EditorAssetLibrary
ML=u.MaterialEditingLibrary
def setp(a,**kw):
    for k,v in kw.items():a.set_editor_property(k,v)
    return a
def import_one(path,dest,kind='generic',skeleton=None):
    task=setp(u.AssetImportTask(),automated=True,filename=str(path),destination_name=path.stem,destination_path=dest,save=True,replace_existing=True,replace_existing_settings=True)
    if kind!='generic':
        ismesh=kind=='mesh'
        typ=u.FBXImportType.FBXIT_SKELETAL_MESH if ismesh else u.FBXImportType.FBXIT_ANIMATION
        ui=setp(u.FbxImportUI(),automated_import_should_detect_type=False,original_import_type=typ,mesh_type_to_import=typ,
            import_mesh=ismesh,import_as_skeletal=True,create_physics_asset=False,import_animations=not ismesh,
            import_materials=False,import_textures=False,override_full_name=True)
        if ismesh:
            d=ui.skeletal_mesh_import_data
            setp(d,vertex_color_import_option=u.VertexColorImportOption.REPLACE,normal_import_method=u.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS)
        else:
            ui.skeleton=skeleton
            d=ui.anim_sequence_import_data
            setp(d,use_default_sample_rate=True,import_bone_tracks=True)
        setp(d,convert_scene=True,convert_scene_unit=True,force_front_x_axis=False)
        task.options=ui
        task.factory=u.FbxFactory()
    AT.import_asset_tasks([task])
    print('IMPORTED',task.imported_object_paths)
    return EA.load_asset(dest+'/'+path.stem)
def check(mesh):
    ref=mesh.skeleton.get_reference_pose()
    print('RESULT',mesh.get_bounds(),mesh.has_vertex_colors(),[str(m.material_slot_name) for m in mesh.materials])
    print('REF',dir(ref))
    print('BONES',ref.get_bone_names())
    for b in ['root','head','foot_L','hand_R','toe_L']:
        print('BIND',b,ref.get_ref_bone_pose(b,u.AnimPoseSpaces.WORLD))
UNIT='/Game/Unit'
prop=u.MaterialProperty
def connect(a,b,pin='',out=''):
    assert ML.connect_material_expressions(a,out,b,pin),(a,b,pin)
def output(a,mp,pin=''):
    assert ML.connect_material_property(a,pin,getattr(prop,'MP_'+mp)),mp
def material(name,rough=.64,metal=0.,textures=()):
    path=UNIT+'/M_'+name
    mat=EA.load_asset(path) if EA.does_asset_exist(path) else AT.create_asset('M_'+name,UNIT,u.Material,u.MaterialFactoryNew())
    ML.delete_all_material_expressions(mat)
    if name!='Room':
        setp(mat,two_sided=True)
        ML.set_material_usage(mat,u.MaterialUsage.MATUSAGE_SKELETAL_MESH)
    def node(t,x,y,**kw):
        return setp(ML.create_material_expression(mat,getattr(u,'MaterialExpression'+t),x,y),**kw)
    if name=='Room':
        color=node('VectorParameter',-840,-240,parameter_name='Tint',default_value=u.LinearColor(.2,.25,.3,1))
        glow=node('ScalarParameter',-820,15,parameter_name='Glow',default_value=0.)
        emission=node('Multiply',-420,-10);connect(color,emission,'A');connect(glow,emission,'B')
        output(emission,'EMISSIVE_COLOR')
    else:
        if name=='Team':
            color=node('VectorParameter',-1120,-640,parameter_name='Team',default_value=u.LinearColor(.024,1.,.716,1))
            emiss=node('Multiply',-300,-440,const_b=1.35);connect(color,emiss,'A');output(emiss,'EMISSIVE_COLOR')
        else:
            color=node('VertexColor',-1320,-460)
        if name=='Fiber':
            coords=node('TextureCoordinate',-1620,-90,u_tiling=9.,v_tiling=9.)
            pattern=node('TextureSample',-1310,-160,texture=textures[0],sampler_type=u.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
            normal=node('TextureSample',-1310,165,texture=textures[1],sampler_type=u.MaterialSamplerType.SAMPLERTYPE_NORMAL)
            connect(coords,pattern,'UVs');connect(coords,normal,'UVs')
            output(normal,'NORMAL')
            mix=node('Multiply',-1010,-356);connect(color,mix,'A');connect(pattern,mix,'B')
            color=mix
        debug=node('ScalarParameter',-1190,500,parameter_name='Debug',default_value=0)
        normal=node('PixelNormalWS',-1030,28)
        times=node('Multiply',-826,20,const_b=.5);connect(normal,times,'A')
        add=node('Add',-665,20,const_b=.5);connect(times,add,'A')
        val=node('Saturate',-795,278);connect(debug,val)
        first=node('LinearInterpolate',-476,-149);connect(color,first,'A');connect(add,first,'B');connect(val,first,'Alpha')
        sub=node('Subtract',-734,455,const_b=1.);connect(debug,sub,'A')
        val2=node('Saturate',-540,455);connect(sub,val2)
        color=node('LinearInterpolate',-240,-115,const_b=.77)
        connect(first,color,'A');connect(val2,color,'Alpha')
    output(color,'BASE_COLOR')
    output(node('Constant',-260,180,r=rough),'ROUGHNESS')
    output(node('Constant',-260,290,r=metal),'METALLIC')
    ML.recompile_material(mat);EA.save_loaded_asset(mat,False)
    return mat
def audio_maps():
    wav=import_one(base/'source/audio/dialogue.wav',UNIT)
    print('WAVE',wav)
    tex=[]
    for n in ('Loom','Loom_N'):
        t=import_one(base/'export/textures'/(n+'.png'),UNIT)
        setp(t,srgb=False)
        if n=='Loom_N':setp(t,compression_settings=u.TextureCompressionSettings.TC_NORMALMAP,flip_green_channel=True)
        EA.save_loaded_asset(t,False)
        tex.append(t)
    return tex
def unit():
    material('Room')
    tex=audio_maps()
    report=json.loads((base/'docs/material_and_lod_report.json').read_text())
    mats={n:material(n,*params,tex) for n,params in report['properties_roughness_metallic'].items() if n in report['lods'][0]['materials']}
    mesh=import_one(base/'export/Operative.fbx',UNIT,'mesh')
    EA.save_loaded_asset(mesh.skeleton,False)
    check(mesh)
    ss=u.get_editor_subsystem(u.SkeletalMeshEditorSubsystem)
    for i in [1,2]:
        print('LOD',i,ss.import_lod(mesh,i,str(base/f'export/Operative_LOD{i}.fbx')))
    slots=mesh.materials
    for i,slot in enumerate(slots):
        slot.material_interface=mats[str(slot.material_slot_name)]
        slots[i]=slot
    mesh.materials=slots
    EA.save_loaded_asset(mesh,False)
    print('GEOMETRY',ss.get_lod_count(mesh),mesh.has_vertex_colors(),[ss.get_num_verts(mesh,i) for i in range(ss.get_lod_count(mesh))])
    return mesh
def sequences(mesh):
    cat=json.loads((base/'docs/animation_manifest.json').read_text())
    for name in cat['controls']:
        import_one(base/'export/controls'/(name+'.fbx'),'/Game/Controls','anim',mesh.skeleton)
    for row in cat['clips']:
        a=import_one(base/row['exported_file'],'/Game/Motion','anim',mesh.skeleton)
        if abs(row['duration']-a.get_play_length())>.034:
            raise ValueError((row['id'],row['duration'],a.get_play_length()))
        print('CLIP',row['id'],a.get_play_length())
    EA.save_directory('/Game/Motion')
if os.environ.get('MORPH_CLIP'):
    name=os.environ['MORPH_CLIP']
    assert name in [r['id'] for r in json.loads((base/'docs/animation_manifest.json').read_text())['clips']]
    mesh=EA.load_asset(UNIT+'/Operative')
    import_one(base/'export/animations'/(name+'.fbx'),'/Game/Motion','anim',mesh.skeleton)
else:
    mesh=unit()
    sequences(mesh)
    EA.save_loaded_asset(mesh.skeleton,False)
