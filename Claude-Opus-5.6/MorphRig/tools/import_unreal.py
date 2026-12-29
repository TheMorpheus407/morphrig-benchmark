"""MORPHRIG - headless Unreal import of everything in export/ plus the metadata in docs/.

  $UE_ROOT/Engine/Binaries/Linux/UnrealEditor-Cmd unreal/MorphRig.uproject -run=pythonscript -script="tools/import_unreal.py [steps]" -unattended -nullrhi
steps (default: all): tex mat mesh prop anim sound data level links report
Writes unreal/Saved/import_report.json.  Paths are derived from this file, nothing is machine specific.
"""
import unreal, json, os, sys, traceback
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); EXP = os.path.join(ROOT, 'export'); DOC = os.path.join(ROOT, 'docs'); G = '/Game/MorphRig'; REP = os.path.join(ROOT, 'unreal', 'Saved', 'import_report.json')
STEPS = [a for a in sys.argv[1:] if not a.startswith('-')] or ['tex', 'mat', 'mesh', 'prop', 'anim', 'sound', 'data', 'level', 'links', 'report']
AT = unreal.AssetToolsHelpers.get_asset_tools(); EAL = unreal.EditorAssetLibrary; ME = unreal.MaterialEditingLibrary; LIB = unreal.MorphRigEditorLibrary
R = json.load(open(REP)) if os.path.exists(REP) else {}; R['errors'] = []
def note(k, v): R[k] = v
def load(p): return unreal.load_asset(p)
def save(p): EAL.save_asset(p, only_if_is_dirty=False)

def task(f, folder, name, options=None, factory=None):
    t = unreal.AssetImportTask()
    for k, v in dict(filename=f, destination_path=folder, destination_name=name, replace_existing=True, replace_existing_settings=True, automated=True, save=False, options=options, factory=factory).items():
        if v is not None: t.set_editor_property(k, v)
    AT.import_asset_tasks([t]); return [str(x) for x in t.get_editor_property('imported_object_paths')]

# ------------------------------------------------------------------------------------------------ textures
def textures():
    TC = unreal.TextureCompressionSettings; out = {}
    for f in sorted(os.listdir(os.path.join(EXP, 'textures'))):
        n, ext = os.path.splitext(f)
        if ext != '.png': continue
        task(os.path.join(EXP, 'textures', f), G + '/Textures', n); t = load(f'{G}/Textures/{n}'); kind = n.split('_')[-1]
        t.set_editor_property('srgb', kind == 'BaseColor'); t.set_editor_property('compression_settings', TC.TC_NORMALMAP if kind == 'Normal' else TC.TC_BC7); t.set_editor_property('lod_group', unreal.TextureGroup.TEXTUREGROUP_CHARACTER_NORMAL_MAP if kind == 'Normal' else unreal.TextureGroup.TEXTUREGROUP_CHARACTER)
        if kind == 'Normal': t.set_editor_property('flip_green_channel', True)          # painted in OpenGL convention
        t.set_editor_property('virtual_texture_streaming', False); save(f'{G}/Textures/{n}'); out[n] = [t.blueprint_get_size_x(), t.blueprint_get_size_y()]
    note('textures', out)

# ------------------------------------------------------------------------------------------------ materials
DISSOLVE = '''float2 c = floor(UV * Cells); float n = frac(sin(dot(c, float2(12.9898, 78.233))) * 43758.5453); float h = saturate((WP.z - OP.z) / 190.0 + 0.5);
float m = n * 0.55 + h * 0.45; float d = D * 1.12 - 0.06; Edge = saturate(1.0 - abs(m - d) / 0.07) * step(0.001, D) * step(D, 0.999); return D <= 0.001 ? 1.0 : (D >= 0.999 ? 0.0 : step(d, m));'''
VIEW = '''float3 o = Emis; if (V > 0.5) { float2 q = floor(UV * 32.0); float ck = fmod(abs(q.x + q.y), 2.0); o = V < 1.5 ? float3(0,0,0) : (V < 2.5 ? (NW * 0.5 + 0.5) * 0.9 : (V < 3.5 ? Base : (V < 4.5 ? ORM : lerp(float3(.05,.05,.06), float3(UV.x, UV.y, .8), ck)))); }
return o + Status * StatusA * (0.015 + 0.75 * Fres);'''

class Mat:
    def __init__(s, path, **props):
        d, n = path.rsplit('/', 1)
        if EAL.does_asset_exist(path): s.m = load(path); ME.delete_all_material_expressions(s.m)
        else: s.m = AT.create_asset(n, d, unreal.Material, unreal.MaterialFactoryNew())
        s.path = path; s.y = 0
        for k, v in props.items(): s.m.set_editor_property(k, v)
    def ex(s, cls, x, y=None, **p):
        if y is None: y = s.y; s.y += 160
        e = ME.create_material_expression(s.m, getattr(unreal, 'MaterialExpression' + cls), x, y)
        for k, v in p.items(): e.set_editor_property(k, v)
        return e
    def link(s, a, ao, b, bi): ME.connect_material_expressions(a, ao, b, bi); return b
    def out(s, a, ao, prop): ME.connect_material_property(a, ao, getattr(unreal.MaterialProperty, 'MP_' + prop))
    def scalar(s, n, v, x=-1500, g='Operative'): return s.ex('ScalarParameter', x, parameter_name=n, default_value=v, group=g)
    def vector(s, n, v, x=-1500, g='Operative'): return s.ex('VectorParameter', x, parameter_name=n, default_value=unreal.LinearColor(*v), group=g)
    def tex(s, n, t, kind, x=-1500):
        T = unreal.MaterialSamplerType; st = dict(BaseColor=T.SAMPLERTYPE_COLOR, Normal=T.SAMPLERTYPE_NORMAL).get(kind, T.SAMPLERTYPE_LINEAR_COLOR)
        e = s.ex('TextureSampleParameter2D', x, parameter_name=n, texture=t, group='Operative Textures'); e.set_editor_property('sampler_type', st); s.y += 120; return e
    def custom(s, code, inputs, x, otype='CMOT_FLOAT3', extra=(), desc='', y=None):
        c = s.ex('Custom', x, y); c.set_editor_property('code', code); c.set_editor_property('output_type', getattr(unreal.CustomMaterialOutputType, otype)); c.set_editor_property('description', desc); L = []
        for n in inputs: i = unreal.CustomInput(); i.set_editor_property('input_name', n); L.append(i)
        c.set_editor_property('inputs', L); E = []
        for n, t in extra: o = unreal.CustomOutput(); o.set_editor_property('output_name', n); o.set_editor_property('output_type', getattr(unreal.CustomMaterialOutputType, t)); E.append(o)
        if E: c.set_editor_property('additional_outputs', E)
        for n, (a, ao) in inputs.items(): s.link(a, ao, c, n)
        return c
    def done(s, usage=('SKELETAL_MESH', 'MORPH_TARGETS')):
        for u in usage: ME.set_material_usage(s.m, getattr(unreal.MaterialUsage, 'MATUSAGE_' + u))
        ME.layout_material_expressions(s.m); ME.recompile_material(s.m); save(s.path); return s.m

def character_material(part, cells, **props):
    M = Mat(f'{G}/Materials/M_Operative_{part}', blend_mode=unreal.BlendMode.BLEND_MASKED, two_sided=part == 'Hair', **props); T = lambda k: load(f'{G}/Textures/T_Operative_{part}_{k}')
    base = M.tex('BaseColorMap', T('BaseColor'), 'BaseColor'); orm = M.tex('ORMMap', T('ORM'), 'ORM'); nrm = M.tex('NormalMap', T('Normal'), 'Normal'); acc = M.vector('TeamColor', (.02, .62, .78, 1)); es = M.scalar('EmissiveStrength', dict(Skin=5.0, Eyes=.9).get(part, 6.0)); uv = M.ex('TextureCoordinate', -1500); view = M.scalar('ViewMode', 0, g='Inspection'); dis = M.scalar('Dissolve', 0, g='State'); sc = M.vector('StatusColor', (.2, .7, 1, 1), g='State'); sa = M.scalar('StatusAmount', 0, g='State'); wp = M.ex('WorldPosition', -1500); op = M.ex('ObjectPositionWS', -1500); cel = M.scalar('DissolveCells', cells, g='State'); fr = M.ex('Fresnel', -1500, exponent=3.0, base_reflect_fraction=.04)
    if part in ('Suit', 'Armor'):
        mask = M.tex('MaskMap', T('Mask'), 'Mask'); ti = M.scalar('TeamIcon', 0); io = M.scalar('IconOpacity', 1)
        body = M.custom('float ic = lerp(Mk.b, MkA, step(0.5, TI)) * IO; float a = saturate(max(Mk.r, ic)); Glow = Acc * Mk.g * ES; return lerp(Base, Acc, a);', dict(Base=(base, 'RGB'), Mk=(mask, 'RGB'), MkA=(mask, 'A'), TI=(ti, ''), IO=(io, ''), Acc=(acc, ''), ES=(es, '')), -900, extra=[('Glow', 'CMOT_FLOAT3')], desc='team accent + icon')
    elif part in ('Skin', 'Eyes'): body = M.custom('Glow = Acc * A * ES; return Base;', dict(Base=(base, 'RGB'), A=(orm, 'A'), Acc=(acc, ''), ES=(es, '')), -900, extra=[('Glow', 'CMOT_FLOAT3')], desc='inlay glow')
    else: body = M.custom('Glow = float3(0,0,0); return Base;', dict(Base=(base, 'RGB')), -900, extra=[('Glow', 'CMOT_FLOAT3')], desc='pass')
    ds = M.custom(DISSOLVE, dict(UV=(uv, ''), Cells=(cel, ''), D=(dis, ''), WP=(wp, ''), OP=(op, '')), -900, 'CMOT_FLOAT1', extra=[('Edge', 'CMOT_FLOAT1')], desc='cell dissolve')
    if part == 'Hair': cut = M.custom('return K * step(0.36, A);', dict(K=(ds, ''), A=(base, 'A')), -500, 'CMOT_FLOAT1', desc='strand cutout'); M.out(cut, '', 'OPACITY_MASK')
    else: M.out(ds, 'return', 'OPACITY_MASK')
    glow = M.custom('return G + Acc * Edge * 14.0;', dict(G=(body, 'Glow'), Edge=(ds, 'Edge'), Acc=(acc, '')), -500, desc='edge glow'); nw = M.ex('PixelNormalWS', -900)
    em = M.custom(VIEW, dict(Emis=(glow, ''), V=(view, ''), UV=(uv, ''), NW=(nw, ''), Base=(body, 'return'), ORM=(orm, 'RGB'), Status=(sc, ''), StatusA=(sa, ''), Fres=(fr, '')), -150, desc='inspection views + status rim'); M.out(em, '', 'EMISSIVE_COLOR')
    M.out(M.custom('return V < 0.5 ? B * lerp(1.0, AO, AS) : (V < 1.5 ? float3(.42,.42,.43) : float3(0,0,0));', dict(B=(body, 'return'), AO=(orm, 'R'), V=(view, ''), AS=(M.scalar('CavityStrength', dict(Skin=.12, Hair=.25).get(part, .35)), '')), -150, desc='albedo'), '', 'BASE_COLOR'); M.out(M.custom('return V < 0.5 ? R : 0.62;', dict(R=(orm, 'G'), V=(view, '')), -150, 'CMOT_FLOAT1', desc='roughness'), '', 'ROUGHNESS'); M.out(M.custom('return V < 0.5 ? Mt : 0.0;', dict(Mt=(orm, 'B'), V=(view, '')), -150, 'CMOT_FLOAT1', desc='metallic'), '', 'METALLIC'); M.out(M.custom('return lerp(1.0, AO, S);', dict(AO=(orm, 'R'), S=(M.scalar('OcclusionStrength', dict(Hair=.35, Skin=.8).get(part, 1.0)), '')), -150, 'CMOT_FLOAT1', desc='ao'), '', 'AMBIENT_OCCLUSION')
    M.out(M.custom('return (V > 0.5 && V < 1.5) ? float3(0,0,1) : normalize(float3(N.xy * NS, N.z));', dict(N=(nrm, 'RGB'), V=(view, ''), NS=(M.scalar('NormalStrength', dict(Hair=.45).get(part, 1.0)), '')), -150, desc='normal'), '', 'NORMAL'); spec = M.scalar('Specular', dict(Skin=.40, Hair=.35, Eyes=.6).get(part, .5), -500)
    if part == 'Skin':          # the roughness map doubles as a mask: enamel and nails scatter little light, the mouth cavity has no highlights
        spec = M.custom('return S * (1.0 - smoothstep(0.86, 0.97, R));', dict(S=(spec, ''), R=(orm, 'G')), -150, 'CMOT_FLOAT1', desc='specular'); M.out(M.custom('return S * lerp(0.3, 1.0, smoothstep(0.22, 0.32, R));', dict(S=(M.scalar('Scatter', .42, -500), ''), R=(orm, 'G')), -150, 'CMOT_FLOAT1', desc='scattering'), '', 'OPACITY')
    M.out(spec, '', 'SPECULAR')
    m = M.done()
    for team, col, icon in (('A', (.02, .62, .78, 1), 0), ('B', (.90, .28, .03, 1), 1)):
        p = f'{G}/Materials/MI_Operative_{part}_Team{team}'; mi = load(p) if EAL.does_asset_exist(p) else AT.create_asset(p.rsplit('/', 1)[1], p.rsplit('/', 1)[0], unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew()); ME.set_material_instance_parent(mi, m); ME.set_material_instance_vector_parameter_value(mi, 'TeamColor', unreal.LinearColor(*col))
        if part in ('Suit', 'Armor'): ME.set_material_instance_scalar_parameter_value(mi, 'TeamIcon', icon)
        ME.update_material_instance(mi); save(p)

def materials():
    pp = f'{G}/Materials/SSP_Operative'
    if not EAL.does_asset_exist(pp): AT.create_asset('SSP_Operative', G + '/Materials', unreal.SubsurfaceProfile, unreal.SubsurfaceProfileFactory())
    ssp = load(pp); s = ssp.get_editor_property('settings')
    for k, v in dict(surface_albedo=unreal.LinearColor(.72, .47, .38, 1), mean_free_path_color=unreal.LinearColor(1, .42, .26, 1), mean_free_path_distance=.42, world_unit_scale=.1, enable_burley=True).items():
        try: s.set_editor_property(k, v)
        except Exception as e: R['errors'].append(f'ssp {k}: {e}')
    ssp.set_editor_property('settings', s); save(pp)
    character_material('Skin', 180, shading_model=unreal.MaterialShadingModel.MSM_SUBSURFACE_PROFILE, subsurface_profile=ssp)
    for p, c in (('Eyes', 40), ('Hair', 120), ('Suit', 200), ('Armor', 200)): character_material(p, c)
    U = unreal.MaterialShadingModel.MSM_UNLIT
    # inverted hull outline: solid line for team A, broken line for team B
    M = Mat(f'{G}/Materials/M_Outline', blend_mode=unreal.BlendMode.BLEND_MASKED, two_sided=True, shading_model=U); c = M.vector('TeamColor', (.02, .62, .78, 1)); w = M.scalar('Width', .0016); b = M.scalar('Broken', 0); n = M.ex('VertexNormalWS', -1500); wp = M.ex('WorldPosition', -1500); cp = M.ex('CameraPositionWS', -1500); sg = M.ex('TwoSidedSign', -1500); M.out(c, '', 'EMISSIVE_COLOR'); M.out(M.custom('return N * clamp(W * distance(P, C), 0.18, 2.4);', dict(N=(n, ''), W=(w, ''), P=(wp, ''), C=(cp, '')), -600, desc='hull'), '', 'WORLD_POSITION_OFFSET'); M.out(M.custom('return (S < 0.0 ? 1.0 : 0.0) * (B > 0.5 ? step(0.45, frac((P.z + P.x * .35) / 9.0)) : 1.0);', dict(S=(sg, ''), B=(b, ''), P=(wp, '')), -600, 'CMOT_FLOAT1', desc='back faces only'), '', 'OPACITY_MASK'); M.done()
    M = Mat(f'{G}/Materials/M_Wire', wireframe=True, shading_model=U, two_sided=False); c = M.vector('Color', (.05, .9, .55, 1)); n = M.ex('VertexNormalWS', -1500); M.out(c, '', 'EMISSIVE_COLOR'); M.out(M.custom('return N * 0.08;', dict(N=(n, '')), -600, desc='lift'), '', 'WORLD_POSITION_OFFSET'); M.done()
    M = Mat(f'{G}/Materials/M_Fx', blend_mode=unreal.BlendMode.BLEND_ADDITIVE, shading_model=U, two_sided=True); c = M.vector('Color', (.02, .62, .78, 1)); g = M.scalar('Gain', 6); o = M.scalar('Fade', 1); f = M.ex('Fresnel', -1500, exponent=1.6, base_reflect_fraction=.05); core = M.scalar('Core', .5); M.out(M.custom('return C * G * O * lerp(1.0 - F, F, step(Core, 0.0)) ;', dict(C=(c, ''), G=(g, ''), O=(o, ''), F=(f, ''), Core=(core, '')), -600, desc='glow'), '', 'EMISSIVE_COLOR'); M.done(usage=())
    M = Mat(f'{G}/Materials/M_FxRing', blend_mode=unreal.BlendMode.BLEND_ADDITIVE, shading_model=U, two_sided=True); c = M.vector('Color', (.02, .62, .78, 1)); g = M.scalar('Gain', 4); o = M.scalar('Fade', 1); uv = M.ex('TextureCoordinate', -1500); M.out(M.custom('float2 q = (UV - 0.5) * 2.0; float r = length(q); float a = atan2(q.y, q.x); float e = exp(-pow((r - 0.93) / 0.022, 2.0)) + 0.5 * exp(-pow((r - 0.80) / 0.012, 2.0)) * step(0.35, frac(a * 3.8197)) + 0.10 * r * r * step(r, 0.93); return C * G * O * e;', dict(UV=(uv, ''), C=(c, ''), G=(g, ''), O=(o, '')), -600, desc='ring'), '', 'EMISSIVE_COLOR'); M.done(usage=())
    M = Mat(f'{G}/Materials/M_Room'); c = M.vector('Color', (.34, .35, .37, 1), g='Room'); l = M.vector('LineColor', (.16, .17, .19, 1), g='Room'); gr = M.scalar('Grid', 1, g='Room'); ro = M.scalar('Roughness', .75, g='Room'); sc = M.vector('Scroll', (0, 0, 0, 0), g='Room'); wp = M.ex('WorldPosition', -1500); n = M.ex('VertexNormalWS', -1500); em = M.scalar('Emissive', 0, g='Room')
    k = M.custom('float3 q = P + S; float3 a = abs(N); float2 u = a.z > .6 ? q.xy : (a.x > a.y ? q.yz : q.xz); float2 w = fwidth(u) + 1e-4; float2 g1 = abs(frac(u / 100.0 - 0.5) - 0.5) * 100.0; float2 g2 = abs(frac(u / 25.0 - 0.5) - 0.5) * 25.0; float l1 = 1.0 - saturate((min(g1.x / w.x, g1.y / w.y) - 0.9)); float l2 = 1.0 - saturate((min(g2.x / w.x, g2.y / w.y) - 0.4)); return lerp(C, L, saturate(l1 + l2 * .28 * saturate(1.6 - w.x)) * G);', dict(P=(wp, ''), S=(sc, ''), N=(n, ''), C=(c, ''), L=(l, ''), G=(gr, '')), -600, desc='metre grid'); M.out(k, '', 'BASE_COLOR'); M.out(ro, '', 'ROUGHNESS'); M.out(M.custom('return C * E;', dict(C=(c, ''), E=(em, '')), -600, desc='glow'), '', 'EMISSIVE_COLOR'); M.done(usage=())
    note('materials', [str(a) for a in EAL.list_assets(G + '/Materials')])

# ------------------------------------------------------------------------------------------------ meshes
def fbx_ui(kind, skeleton=None):
    ui = unreal.FbxImportUI(); K = unreal.FBXImportType
    for k, v in dict(import_mesh=kind != 'anim', import_as_skeletal=kind != 'static', import_animations=kind == 'anim', import_materials=False, import_textures=False, create_physics_asset=False, automated_import_should_detect_type=False, mesh_type_to_import=dict(skel=K.FBXIT_SKELETAL_MESH, anim=K.FBXIT_ANIMATION, static=K.FBXIT_STATIC_MESH)[kind]).items(): ui.set_editor_property(k, v)
    if skeleton: ui.set_editor_property('skeleton', skeleton)
    d = ui.get_editor_property(dict(skel='skeletal_mesh_import_data', anim='anim_sequence_import_data', static='static_mesh_import_data')[kind]); P = dict(convert_scene=True, convert_scene_unit=False, import_uniform_scale=1.0)
    if kind == 'skel': P.update(import_morph_targets=True, normal_import_method=unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS, use_t0_as_ref_pose=False, import_meshes_in_bone_hierarchy=False)
    if kind == 'static': P.update(normal_import_method=unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS, combine_meshes=True, auto_generate_collision=True)
    if kind == 'anim': P.update(animation_length=unreal.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME, use_default_sample_rate=False, custom_sample_rate=30, import_bone_tracks=True, remove_redundant_keys=False, do_not_import_curve_with_zero=True)
    for k, v in P.items(): d.set_editor_property(k, v)
    return ui

def mesh():
    p = G + '/Character/SK_Operative'; task(os.path.join(EXP, 'Operative.fbx'), G + '/Character', 'SK_Operative', fbx_ui('skel')); sm = load(p); sub = unreal.get_editor_subsystem(unreal.SkeletalMeshEditorSubsystem)
    for i in (1, 2): note(f'lod{i}_import', sub.import_lod(sm, i, os.path.join(EXP, f'Operative_LOD{i}.fbx')))
    slots = []; mats = []
    for m in sm.materials:
        n = str(m.material_slot_name); part = next(k for k in ('Skin', 'Eyes', 'Hair', 'Suit', 'Armor') if k in n); q = unreal.SkeletalMaterial(); q.set_editor_property('material_interface', load(f'{G}/Materials/MI_Operative_{part}_TeamA')); q.set_editor_property('material_slot_name', part); slots.append(part); mats.append(q)
    sm.set_editor_property('materials', mats); LIB.set_lod_screen_sizes(sm, [1.0, .32, .13]); shapes = json.load(open(os.path.join(DOC, 'face_map.json')))['shapes']; LIB.flag_morph_curves(sm, shapes)
    note('sockets', [str(x) for x in LIB.build_sockets(sm, os.path.join(DOC, 'skeleton_and_sockets.json'))]); note('material_slots', slots); note('morph_targets', len(sm.get_editor_property('morph_targets')))
    b = sm.get_bounds(); note('bounds', dict(origin=[b.origin.x, b.origin.y, b.origin.z], extent=[b.box_extent.x, b.box_extent.y, b.box_extent.z])); note('lods', [str(x) for x in LIB.describe_lods(sm)]); note('skeleton', [str(x) for x in LIB.describe_skeleton(sm)]); save(p); save(sm.skeleton.get_path_name())

def props():
    for n in ('SM_Operative_Beacon', 'SM_Operative_Cell'): task(os.path.join(EXP, n + '.fbx'), G + '/Props', n, fbx_ui('static')); s = load(f'{G}/Props/{n}'); s.set_material(0, load(f'{G}/Materials/MI_Operative_Armor_TeamA')); b = s.get_bounds(); note(n, [b.box_extent.x, b.box_extent.y, b.box_extent.z]); save(f'{G}/Props/{n}')

# ------------------------------------------------------------------------------------------------ animation
def animations():
    man = json.load(open(os.path.join(DOC, 'animation_manifest.json'))); sk = load(G + '/Character/SK_Operative').skeleton; AL = unreal.AnimationLibrary; info = {}; ui = fbx_ui('anim', sk); L = man['clips'] + man['extra_deformation_tests']; T = []
    for c in L:
        t = unreal.AssetImportTask()
        for k, v in dict(filename=os.path.join(ROOT, c['export_file']), destination_path=G + '/Animations', destination_name='A_' + c['id'], replace_existing=True, replace_existing_settings=True, automated=True, save=False, options=ui).items(): t.set_editor_property(k, v)
        T.append(t)
    AT.import_asset_tasks(T)
    for c in L:
        n = c['id']; p = f'{G}/Animations/A_{n}'; a = load(p)
        if not a: R['errors'].append('missing ' + n); continue
        AL.remove_all_animation_notify_tracks(a); AL.add_animation_notify_track(a, 'Events', unreal.LinearColor(.1, .7, .9, 1)); a.set_editor_property('enable_root_motion', c['root_motion'] == 'root_motion'); a.set_editor_property('loop', bool(c['loop']))
        for e in c['events']:
            q = AL.add_animation_notify_event(a, 'Events', min(e['time'], a.get_play_length()), unreal.OperativeEventNotify); q.set_editor_property('event_name', e['name']); q.set_editor_property('socket', e.get('socket', '')); q.set_editor_property('id', int(e.get('id', 0) or 0))
        if c['additive']: LIB.set_local_additive(a)
        info[n] = [AL.get_num_frames(a), round(a.get_play_length(), 4), len(c['events'])]; save(p)
    note('animations', info)

def sound():
    task(os.path.join(ROOT, 'source', 'audio', 'dialogue.wav'), G + '/Audio', 'S_dialogue'); s = load(G + '/Audio/S_dialogue'); note('dialogue_seconds', s.get_editor_property('duration')); save(G + '/Audio/S_dialogue')

def data():
    p = G + '/Data/DA_OperativeClips'
    if not EAL.does_asset_exist(p): f = unreal.DataAssetFactory(); f.set_editor_property('data_asset_class', unreal.OperativeClipSet); AT.create_asset('DA_OperativeClips', G + '/Data', unreal.OperativeClipSet, f)
    s = load(p); note('clip_set', LIB.build_clip_set(s, os.path.join(DOC, 'animation_manifest.json'), os.path.join(DOC, 'face_map.json'), G + '/Animations')); save(p)

def level():
    p = G + '/Maps/L_Showcase'; LS = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem); EA = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    if EAL.does_asset_exist(p):
        if not LS.load_level(p): raise RuntimeError('cannot open ' + p)
        for a in [a for a in EA.get_all_level_actors() if isinstance(a, (unreal.OperativeRoom, unreal.PlayerStart))]: EA.destroy_actor(a)
    elif not LS.new_level(p): raise RuntimeError('cannot create ' + p)
    room = EA.spawn_actor_from_class(unreal.OperativeRoom, unreal.Vector(0, 0, 0)); room.set_actor_label('OperativeRoom'); EA.spawn_actor_from_class(unreal.PlayerStart, unreal.Vector(0, 0, 92)); note('level_actors', [str(x.get_name()) for x in EA.get_all_level_actors()])
    if not LS.save_current_level(): raise RuntimeError('cannot save ' + p)

def links():
    """source file links relative to the assets: no machine paths in the project, reimport keeps working after moving the folder"""
    n = 0
    for a in EAL.list_assets(G):
        o = load(a); k = LIB.make_import_paths_relative(o) if o else 0
        if k: n += k; save(a.split('.')[0])
    note('relative_links', n)

def report():
    tx = {}; tot = 0
    for a in EAL.list_assets(G + '/Textures'): t = load(a); b = LIB.texture_bytes(t); tx[t.get_name()] = dict(size=[t.blueprint_get_size_x(), t.blueprint_get_size_y()], format=str(t.get_editor_property('compression_settings')), gpu_bytes=b); tot += b
    note('texture_memory', dict(total_bytes=tot, textures=tx)); note('assets', len(EAL.list_assets(G)))

for s, f in dict(tex=textures, mat=materials, mesh=mesh, prop=props, anim=animations, sound=sound, data=data, level=level, links=links, report=report).items():
    if s in STEPS:
        try: f(); unreal.log_warning('MORPHRIG import step done: ' + s)
        except Exception: R['errors'].append(s + ': ' + traceback.format_exc()); unreal.log_error(s + ' failed\n' + traceback.format_exc())
os.makedirs(os.path.dirname(REP), exist_ok=True); json.dump(R, open(REP, 'w'), indent=1)
