"""Run inside Blender on the delivered source file to check rig, LODs and clip boundaries."""
from pathlib import Path
import sys,json,math
import bpy
from mathutils import Matrix
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'source/generators'),str(ROOT/'tools')]
from skeleton_schema import BONES
from export_and_bake import neutral,set_action
import rig as factory

def inspect():
    s=bpy.context.scene
    arm=next(o for o in s.objects if o.type=='ARMATURE' and 'ik_arm_L' in o)
    cat=json.loads((ROOT/'docs/animation_manifest.json').read_text())['clips']
    result=dict(blender=bpy.app.version_string,actions=len(cat),motion_entries=sum(x['form']!='pose' for x in cat),
                static_entries=sum(x['form']=='pose' for x in cat),deform_bones=len(BONES),lods=[],loop_errors={},root_travel_m={},held_pose_errors={})
    assert len({c['id'] for c in cat})==96 and len([b for b in arm.data.bones if b.use_deform and b.parent is None])==1
    for i in range(3):
        meshes=[o for o in s.objects if o.get('operative_lod')==i]
        tris=0;error=0.;influences=0;slots=set()
        for ob in meshes:
            mesh=ob.data;mesh.calc_loop_triangles();tris+=len(mesh.loop_triangles)
            assert mesh.uv_layers.active is not None and ob.find_armature()==arm
            assert len(mesh.shape_keys.key_blocks)>22
            slots.update(m.name for m in mesh.materials)
            for v in mesh.vertices:
                w=[g.weight for g in v.groups if g.weight>1e-6 and ob.vertex_groups[g.group].name in BONES]
                error=max(error,abs(1-sum(w)));influences=max(influences,len(w))
            ob.hide_viewport=True
        assert tris<=[80000,40000,20000][i] and len(slots)<=8 and influences<=8 and error<.0001
        result['lods'].append(dict(level=i,triangles=tris,material_slots=len(slots),max_weight_sum_error=error,max_influences=influences))
    s.frame_set(1)
    src=[p for p in arm.pose.bones if p.name in BONES]
    check=factory.make_armature('Verify baked curves',scale=1,controls=False)
    peak_pos=peak_q=0
    saved={}
    def values(bones):return [(b.matrix.translation.copy(),b.matrix.to_quaternion()) for b in bones]
    def err(v,u):return max((a-b).length for (a,_),(b,_) in zip(v,u)),max(1-abs(a.dot(b)) for (_,a),(_,b) in zip(v,u))
    ex=[check.pose.bones[p.name] for p in src]
    for c in cat:
        n=c['id'];a=bpy.data.actions[n];b=bpy.data.actions['Baked • '+n]
        assert (ROOT/c['export_file']).is_file() and a.slots and b.slots
        start,end=c['frame_range'];neutral(arm);set_action(arm,a)
        set_action(check,None)
        for p in ex:p.matrix_basis=Matrix.Identity(4)
        set_action(check,b)
        boundary=[]
        for k in (start,(start+end)//2,end):
            s.frame_set(k);v=values(src);u=values(ex)
            pos,q=err(v,u);peak_pos=max(peak_pos,pos);peak_q=max(peak_q,q)
            boundary.append(v)
        if c['loop']:
            pos,q=err(boundary[0],boundary[2])
            result['loop_errors'][n]=dict(position_m=round(pos,7),quaternion_dot_error=round(q,8))
        if c['root_motion_policy']=='root_motion':
            root_index=next(i for i,p in enumerate(src) if p.name=='root')
            d=boundary[2][root_index][0]-boundary[0][root_index][0]
            result['root_travel_m'][n]=[round(v,6) for v in d]
            assert abs(d.length-2)<.01
        if n.startswith(('death_','dead_')):saved[n]=boundary[-1]
    for side in ('front','back'):
        pos,q=err(saved['death_'+side],saved['dead_'+side]);result['held_pose_errors'][side]={'max_m':pos,'max_quaternion_dot_error':q}
    result['source_to_bake_max_joint_error_m']=peak_pos;result['source_to_bake_max_quaternion_dot_error']=peak_q
    result['packed_image_count']=sum(1 for im in bpy.data.images if im.packed_file)
    assert result['packed_image_count']>=3 and peak_pos<.0002 and peak_q<.0001
    (ROOT/'docs/source_verification.json').write_text(json.dumps(result,indent=2)+'\n')
    print('SOURCE CHECK PASS',peak_pos,peak_q)
if __name__=='__main__':inspect()
