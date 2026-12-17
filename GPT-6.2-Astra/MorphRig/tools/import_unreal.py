"""Import the authored FBX set, build the material graphs and save the inspection room."""
import json
import math
import hashlib
import os
from pathlib import Path
import unreal as u

ROOT = Path(u.Paths.convert_relative_path_to_full(u.Paths.project_dir())).resolve().parent
ASSETS = u.AssetToolsHelpers.get_asset_tools()
LIB = u.EditorAssetLibrary
MAT = u.MaterialEditingLibrary
FOLDER = "/Game/Operative"
RAW = ROOT / "export"
REPORT = {}

def log(message):
    u.log(f"MORPH_IMPORT {message}")

def check(condition, message):
    if not condition:
        raise RuntimeError(message)

def save(asset):
    LIB.save_loaded_asset(asset, False)
    return asset

def asset(name, directory, cls, factory):
    existing = LIB.load_asset(directory+"/"+name) if LIB.does_asset_exist(directory+"/"+name) else None
    return existing or ASSETS.create_asset(name, directory, cls, factory)

def source_path(obj,path):
    data=obj.get_editor_property("asset_import_data")
    check(u.LabAssetTools.set_source_path(data,str(path)),f"Cannot resolve project-relative input {path.name}")

def import_file(path, dest, name, opts=None, replace=True):
    check(path.is_file(), f"Missing {path}")
    task = u.AssetImportTask()
    task.filename = str(path)
    task.destination_path = dest
    task.destination_name = name
    task.automated = True
    task.replace_existing = replace
    task.save = True
    if opts:
        task.options = opts
    ASSETS.import_asset_tasks([task])
    objects=[u.load_asset(p) for p in task.imported_object_paths]
    for obj in objects:
        if isinstance(obj,(u.AnimSequence,u.SkeletalMesh,u.SoundWave,u.Texture)):
            source_path(obj,path)
            save(obj)
    return objects

def options(skeleton=None):
    data = u.FbxImportUI()
    data.automated_import_should_detect_type = False
    data.import_mesh = skeleton is None
    data.import_as_skeletal = True
    data.import_animations = skeleton is not None
    data.import_materials = False
    data.import_textures = False
    data.create_physics_asset = False
    data.mesh_type_to_import = (u.FBXImportType.FBXIT_SKELETAL_MESH if skeleton is None else u.FBXImportType.FBXIT_ANIMATION)
    data.skeletal_mesh_import_data.set_editor_property("import_morph_targets",True)
    data.skeletal_mesh_import_data.set_editor_property("normal_import_method",u.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS_AND_TANGENTS)
    data.skeletal_mesh_import_data.set_editor_property("import_mesh_lo_ds",False)
    data.anim_sequence_import_data.set_editor_property("use_default_sample_rate",True)
    data.anim_sequence_import_data.set_editor_property("import_custom_attribute",True)
    if skeleton:
        data.skeleton = skeleton
    return data

def node(mat, kind, x, y, **attrs):
    expr = MAT.create_material_expression(mat,kind,x,y)
    for prop,value in attrs.items():
        expr.set_editor_property(prop,value)
    return expr

def surface(name, rgb, rough, metal=0, glow=0):
    mat = asset(name,"/Game/Room",u.Material,u.MaterialFactoryNew())
    MAT.delete_all_material_expressions(mat)
    color = node(mat,u.MaterialExpressionVectorParameter,-400,0,parameter_name="Pigment",default_value=u.LinearColor(*rgb,1))
    MAT.connect_material_property(color,"",u.MaterialProperty.MP_BASE_COLOR)
    for idx, (val, prop) in enumerate(((rough,u.MaterialProperty.MP_ROUGHNESS),(metal,u.MaterialProperty.MP_METALLIC))):
        expr=node(mat,u.MaterialExpressionConstant,-200,160+idx*100,r=val)
        MAT.connect_material_property(expr,"",prop)
    if glow:
        emiss=node(mat,u.MaterialExpressionMultiply,-160,-150,const_b=glow)
        MAT.connect_material_expressions(color,"",emiss,"A")
        MAT.connect_material_property(emiss,"",u.MaterialProperty.MP_EMISSIVE_COLOR)
    MAT.recompile_material(mat)
    return save(mat)

def make_room():
    les = u.get_editor_subsystem(u.LevelEditorSubsystem)
    name = "/Game/Laboratory"
    if LIB.does_asset_exist(name):
        les.load_level(name)
        return
    room = {
        "chalk":surface("Chalk",(.38,.44,.44),.69),
        "tile":surface("Slate",(.102,.147,.152),.65),
        "floor":surface("Deck",(.19,.242,.242),.72),
        "black":surface("Graphite",(.023,.043,.05),.62,.18),
        "line":surface("Inset",(.46,.53,.49),.58),
        "amber":surface("Amber",(.83,.21,.045),.4,.2,.15),
        "glow":surface("Luminous",(.27,.78,.68),.38,.2,.85),
    }
    check(les.new_level(name), "Cannot create map")
    actors=u.get_editor_subsystem(u.EditorActorSubsystem)
    def shape(label, kind, xyz, dims, key, rot=None,tag=None):
        a=actors.spawn_actor_from_class(u.StaticMeshActor,u.Vector(*xyz),rot or u.Rotator())
        a.set_actor_label(label)
        c=a.static_mesh_component
        c.set_mobility(u.ComponentMobility.MOVABLE if tag else u.ComponentMobility.STATIC)
        c.set_static_mesh(u.load_asset("/Engine/BasicShapes/"+kind))
        a.set_actor_scale3d(u.Vector(*(s/100 for s in dims)))
        c.set_material(0,room[key])
        if tag:
            a.tags=[tag]
            c.set_collision_enabled(u.CollisionEnabled.NO_COLLISION)
        return a
    def box(*args,**kwargs): return shape(args[0],"Cube",*args[1:],**kwargs)
    box("Continuous deck",(0,0,-12),(1460,1740,24),"floor")
    # Deck markings are flush and non-blocking for the capsule.
    for i in range(-6,7):
        box(f"Seam Y {i}",(i*106,0,.06),(.65,1710,.10),"tile")
    for i in range(-7,8):
        box(f"Seam X {i}",(0,i*106,.065),(1440,.65,.10),"tile")
    for side in (-1,1):
        for i in range(5):
            box(f"Pad marking {side}/{i}",(-85+i*43,side*93,.13),(29,1.9,.12),"line")
        box(f"Clearance line {side}",(0,side*690,.1),(1360,3,.15),"glow")
    box("Back wall",(-720,0,130),(22,1740,284),"black")
    for i in range(-5,6):
        box(f"Wall panel {i}",(-705,i*147,137),(6,143,252),"tile")
        box(f"Wall light {i}",(-700,i*147,173),(3,127,2),"glow")
    for side in (-1,1):
        box(f"Side plinth {side}",(-160,side*855,57),(990,24,134),"black")
        box(f"Side plinth coping {side}",(-160,side*855,126),(991,28,5),"chalk")
    # 20 degree continuous ramp from x=-110 to x=-330, beside 20 cm risers.
    box("Grade 20 degrees",(-255,-320,33),(250,168,20),"chalk",u.Rotator(roll=0,pitch=-20,yaw=0))
    box("Ramp landing",(-450,-320,39),(175,168,78),"tile")
    for i in range(4):
        h=(i+1)*20
        box(f"Riser {i+1}",(-140-i*62,-70,h/2),(62,145,h),"chalk")
        box(f"Tread marking {i+1}",(-115-i*62,-70,h+.1),(5,126,.2),"amber")
    box("Contact station",(-278,274,37),(95,125,74),"black")
    box("Contact station worktop",(-278,274,77),(105,138,6),"chalk")
    box("Contact station inset",(-278,274,80.1),(57,87,.2),"glow")
    for i in range(3):
        y=135+i*155
        box(f"Target pedestal {i}",(-480,y,22),(55,65,44),"tile")
        shape(f"Target disc {i}","Cylinder",(-480,y,119),(54,54,9),"amber",u.Rotator(roll=0,pitch=90,yaw=0),f"Target{i}")
    actors.spawn_actor_from_class(u.PlayerStart,u.Vector(0,0,96))
    for label,angle,intensity,tint,shadow in (
        ("Softbox | key",(-45,150),4.2,(255,239,221),True),
        ("Softbox | fill",(-18,12),2.45,(203,229,255),False),
        ("Softbox | rim",(-35,-85),2.25,(234,255,247),False),
    ):
        a=actors.spawn_actor_from_class(u.DirectionalLight,u.Vector(0,0,400),u.Rotator(pitch=angle[0],yaw=angle[1],roll=0))
        a.set_actor_label(label)
        c=a.get_component_by_class(u.DirectionalLightComponent)
        c.set_mobility(u.ComponentMobility.MOVABLE)
        c.set_intensity(intensity)
        c.set_light_color(u.LinearColor(*(x/255 for x in tint),1))
        c.set_cast_shadows(shadow)
        c.set_editor_property("light_source_angle",4)
    les.save_current_level()
    log("Laboratory saved")

def make_materials(mesh):
    folder=FOLDER+"/Materials"
    textures={}
    for part in ("Color","Normal","ORM"):
        name="Atlas_"+part
        item=import_file(RAW/"textures"/(name+".png"),folder,name)[0]
        if part=="Normal":
            item.set_editor_property("compression_settings",u.TextureCompressionSettings.TC_NORMALMAP)
            item.set_editor_property("flip_green_channel",True)
        elif part=="ORM":
            item.set_editor_property("compression_settings",u.TextureCompressionSettings.TC_MASKS)
        item.set_editor_property("srgb",(part=="Color"))
        save(item)
        textures[part]=item
    normalmat=asset("SurfaceNormals",folder,u.Material,u.MaterialFactoryNew())
    MAT.delete_all_material_expressions(normalmat)
    normalmat.set_editor_property("shading_model",u.MaterialShadingModel.MSM_UNLIT)
    vector=node(normalmat,u.MaterialExpressionVertexNormalWS,-800,100)
    half=node(normalmat,u.MaterialExpressionMultiply,-550,100,const_b=.5)
    bias=node(normalmat,u.MaterialExpressionAdd,-300,100,const_b=.5)
    MAT.connect_material_expressions(vector,"",half,"A")
    MAT.connect_material_expressions(half,"",bias,"A")
    MAT.connect_material_property(bias,"",u.MaterialProperty.MP_EMISSIVE_COLOR)
    normalmat.set_editor_property("used_with_skeletal_mesh",True)
    normalmat.set_editor_property("used_with_morph_targets",True)
    MAT.recompile_material(normalmat)
    save(normalmat)
    mats=mesh.get_editor_property("materials")
    REPORT["material_slots"]=[]
    for idx,slot in enumerate(mats):
        slotname=str(slot.material_slot_name)
        REPORT["material_slots"].append(slotname)
        mat=asset(slotname,folder,u.Material,u.MaterialFactoryNew())
        MAT.delete_all_material_expressions(mat)
        mat.set_editor_property("two_sided",False)
        for n,kind in enumerate(("Color","ORM","Normal")):
            sample=node(mat,u.MaterialExpressionTextureSample,-510,250*n,texture=textures[kind])
            if kind=="Normal":
                sample.set_editor_property("sampler_type",u.MaterialSamplerType.SAMPLERTYPE_NORMAL)
                flat=node(mat,u.MaterialExpressionConstant3Vector,-530,650,constant=u.LinearColor(0,0,1,1))
                softened=node(mat,u.MaterialExpressionLinearInterpolate,-160,540,const_alpha=.5)
                MAT.connect_material_expressions(flat,"",softened,"A")
                MAT.connect_material_expressions(sample,"RGB",softened,"B")
                MAT.connect_material_property(softened,"",u.MaterialProperty.MP_NORMAL)
            elif kind=="ORM":
                sample.set_editor_property("sampler_type",u.MaterialSamplerType.SAMPLERTYPE_MASKS)
                for chan,p in (("R",u.MaterialProperty.MP_AMBIENT_OCCLUSION),("G",u.MaterialProperty.MP_ROUGHNESS),("B",u.MaterialProperty.MP_METALLIC)):
                    MAT.connect_material_property(sample,chan,p)
            elif "signal" in slotname.lower():
                tint=node(mat,u.MaterialExpressionVectorParameter,-250,-60,parameter_name="TeamAccent",default_value=u.LinearColor(1,.135,.024,1))
                MAT.connect_material_property(tint,"",u.MaterialProperty.MP_BASE_COLOR)
                glow=node(mat,u.MaterialExpressionMultiply,-50,-220,const_b=.35)
                MAT.connect_material_expressions(tint,"",glow,"A")
                MAT.connect_material_property(glow,"",u.MaterialProperty.MP_EMISSIVE_COLOR)
            else:
                MAT.connect_material_property(sample,"RGB",u.MaterialProperty.MP_BASE_COLOR)
        mat.set_editor_property("used_with_skeletal_mesh",True)
        mat.set_editor_property("used_with_morph_targets",True)
        MAT.recompile_material(mat)
        slot.material_interface=save(mat)
        mats[idx]=slot
    mesh.set_editor_property("materials",mats)
    check(all(s.material_interface for s in mesh.materials),"Unassigned skeletal mesh materials")
    save(mesh)

def character():
    mesh_path=FOLDER+"/Operative"
    imported=import_file(RAW/"Operative.fbx",FOLDER,"Operative",options())
    mesh=next(o for o in imported if isinstance(o,u.SkeletalMesh))
    check(mesh.get_path_name().split(".")[0]==mesh_path,f"Unexpected mesh {mesh.get_path_name()}")
    ext=mesh.get_bounds().box_extent
    REPORT["height_cm"]=ext.z*2
    log(f"mesh height {ext.z*2:.3f} cm, bounds {ext}")
    skel=mesh.skeleton
    probe=u.SkeletalMeshComponent()
    probe.set_skeletal_mesh_asset(mesh)
    REPORT["bone_count"]=probe.get_num_bones()
    REPORT["root_bone"]=str(probe.get_bone_name(0))
    check(REPORT["root_bone"]=="root","Unexpected root name")
    REPORT["roots"]=[str(probe.get_bone_name(i)) for i in range(probe.get_num_bones()) if str(probe.get_parent_bone(probe.get_bone_name(i)))=="None"]
    check(REPORT["roots"]==["root"],"Unexpected root hierarchy")
    subsystem=u.get_editor_subsystem(u.SkeletalMeshEditorSubsystem)
    for i in (1,2):
        got=subsystem.import_lod(mesh,i,str(RAW/f"Operative_LOD{i}.fbx"))
        check(got==i,f"LOD {i} import returned {got}")
    REPORT["lod_count"]=subsystem.get_lod_count(mesh)
    spec=json.loads((ROOT/"docs/skeleton_and_sockets.json").read_text())
    REPORT["sockets"]=[]
    for entry in spec["sockets"]:
        x,y,z=entry["position_m"]
        check(u.LabAssetTools.make_attachment(mesh,entry["name"],entry["bone"].replace(".","_"),u.Vector(x*100,-y*100,z*100)),f"Cannot create socket {entry['name']}")
        REPORT["sockets"].append(entry["name"])
    make_materials(mesh)
    table=json.loads((ROOT/"docs/animation_manifest.json").read_text())
    REPORT["source_sha256"]={}
    restrict=set(filter(None,os.environ.get("MORPH_REIMPORT_CLIPS","").split(",")))
    REPORT["clips"]={}
    REPORT["dash_translation_mesh_local_cm"]={}
    for row in table["clips"]:
        name=row["id"]
        folder=FOLDER+"/Animations"
        file=RAW/"animations"/(name+".fbx")
        pkg=folder+"/"+name
        REPORT["source_sha256"][name]=hashlib.sha256(file.read_bytes()).hexdigest()
        if restrict and name not in restrict and LIB.does_asset_exist(pkg):
            animation=LIB.load_asset(pkg)
            source_path(animation,file)
        else:
            animation=next((o for o in import_file(file,folder,name,options(skel)) if isinstance(o,u.AnimSequence)),None)
        check(animation,f"No AnimSequence for {name}")
        if animation.get_name()!=name:
            check(LIB.rename_loaded_asset(animation,folder+"/"+name),f"Rename failed {name}")
        if row["root_motion_policy"]=="root_motion":
            animation.set_editor_property("enable_root_motion",True)
        if row["events"] and (not restrict or name in restrict):
            library=u.AnimationLibrary
            track="Production markers"
            if track in [str(k) for k in library.get_animation_notify_track_names(animation)]:
                library.remove_animation_notify_track(animation,track)
            library.add_animation_notify_track(animation,track,u.LinearColor(.19,.71,.63,1))
            for mark in row["events"]:
                library.add_animation_sync_marker(animation,mark["name"],min(mark["time_seconds"],animation.get_play_length()),track)
        save(animation)
        REPORT["clips"][name]=animation.get_play_length()
        if row["root_motion_policy"]=="root_motion":
            delta=u.LabAssetTools.root_travel(animation)
            REPORT["dash_translation_mesh_local_cm"][name]=[round(v,3) for v in (delta.x,delta.y,delta.z)]
        check(abs(animation.get_play_length()-row["duration_seconds"])<=1/30+.001,f"Duration mismatch {name}")
    sound=import_file(ROOT/"source/audio/dialogue.wav",FOLDER,"DialogueVoice")
    check(any(isinstance(o,u.SoundWave) for o in sound),"Voice import failed")
    LIB.save_directory(FOLDER)
    (ROOT/"docs/unreal_import_report.json").write_text(json.dumps(REPORT,indent=2)+"\n")
    log(f"imported {len(REPORT['clips'])} animations")

def light_and_frame_room():
    actors=u.get_editor_subsystem(u.EditorActorSubsystem)
    all_actors=actors.get_all_level_actors()
    if not any(a.get_actor_label()=="Exterior apron" for a in all_actors):
        apron=actors.spawn_actor_from_class(u.StaticMeshActor,u.Vector(0,0,-37))
        apron.set_actor_label("Exterior apron")
        apron.static_mesh_component.set_static_mesh(u.load_asset("/Engine/BasicShapes/Cube"))
        apron.set_actor_scale3d(u.Vector(50,50,.2))
        apron.static_mesh_component.set_material(0,LIB.load_asset("/Game/Room/Graphite"))
    if not any(a.get_actor_label()=="Stair landing" for a in all_actors):
        pad=actors.spawn_actor_from_class(u.StaticMeshActor,u.Vector(-456,-212,40))
        pad.set_actor_label("Stair landing")
        pad.static_mesh_component.set_static_mesh(u.load_asset("/Engine/BasicShapes/Cube"))
        pad.set_actor_scale3d(u.Vector(1.99,1.45,.80))
        pad.static_mesh_component.set_material(0,LIB.load_asset("/Game/Room/Slate"))
    sky=next((a for a in all_actors if a.get_actor_label()=="Neutral bounce"),None)
    if sky is None:
        sky=actors.spawn_actor_from_class(u.SkyLight,u.Vector(0,0,400))
        sky.set_actor_label("Neutral bounce")
    sc=sky.get_component_by_class(u.SkyLightComponent)
    sc.set_mobility(u.ComponentMobility.MOVABLE)
    sc.set_editor_property("source_type",u.SkyLightSourceType.SLS_SPECIFIED_CUBEMAP)
    sc.set_cubemap(u.load_asset("/Engine/EngineResources/GrayLightTextureCube"))
    sc.set_editor_property("lower_hemisphere_is_black",False)
    sc.set_cast_shadows(False)
    sc.set_intensity(.13)
    for a in all_actors:
        label=a.get_actor_label()
        xyz=a.get_actor_location()
        if label.startswith("Softbox | "):
            c=a.get_component_by_class(u.DirectionalLightComponent)
            key=label.split(" | ")[-1]
            c.set_editor_property("forward_shading_priority", {"key":3,"fill":2,"rim":1}[key])
            c.set_intensity({"key":2.4,"fill":1.6,"rim":1.0}[key])
            pitch,yaw={"key":(-31,153),"fill":(7,-155),"rim":(-37,-5)}[key]
            a.set_actor_rotation(u.Rotator(pitch=pitch,yaw=yaw,roll=0),False)
        if label.startswith(("Riser ","Tread marking ")):
            a.set_actor_location(u.Vector(xyz.x,-212,xyz.z),False,True)
        if label.startswith("Grade "):
            a.set_actor_location(u.Vector(xyz.x,-450,xyz.z),False,True)
        if label=="Ramp landing":
            a.set_actor_location(u.Vector(-461,-450,42.55),False,True)
            a.set_actor_scale3d(u.Vector(1.85,1.68,.851))
        if label.startswith(("Target pedestal ","Target disc ")):
            i=int(label.split()[-1])
            a.set_actor_location(u.Vector(xyz.x,310+140*i,xyz.z),False,True)
    u.get_editor_subsystem(u.LevelEditorSubsystem).save_current_level()

make_room()
light_and_frame_room()
if os.environ.get("MORPH_ROOM_ONLY")!="1":
    if os.environ.get("MORPH_TEXTURE_PATHS_ONLY")=="1":
        for part in ("Color","ORM","Normal"):
            name="Atlas_"+part
            item=LIB.load_asset(FOLDER+"/Materials/"+name)
            source_path(item,RAW/"textures"/(name+".png"))
            save(item)
    elif os.environ.get("MORPH_SURFACES_ONLY")=="1":
        make_materials(LIB.load_asset(FOLDER+"/Operative"))
    else:
        character()
log("DONE")
