"""Read-only, evaluated Blender tests of the 96 named body actions at 30 Hz.
Run blender -b --factory-startup --python-exit-code 1 -P tools/check_motion.py
from MorphRig. Use an extra -- --quick to skip skinned vertex checks.
"""
from pathlib import Path
import math, sys, json, csv
import bpy
import numpy as np
from mathutils import Vector, Matrix
root = Path(__file__).resolve().parents[1]
src = root / 'source'
sys.path.insert(0, str(src / 'generators'))
import motion

bpy.ops.wm.open_mainfile(filepath=str(src / 'Operative.blend'))
scene = bpy.context.scene
arm = bpy.data.objects['Armature']
body = bpy.data.objects['Operative']
pb = arm.pose.bones
bb = arm.data.bones
clips = json.loads((root / 'docs/animation_manifest.json').read_text())['clips']
rows = {r['id']:r for r in csv.DictReader((src/'generators/required_animations.csv').open())}
deform = [b.name for b in bb if b.use_deform]
vertex_test = '--quick' not in sys.argv
assert scene.render.fps==30 and scene.render.fps_base==1
assert set(rows)=={r['id'] for r in clips} and len(clips)==96
data = np.empty((len(body.data.vertices),3), dtype=np.float32)
worst = {}
issues = []
def record(what,value):
    if what not in worst or value>worst[what][0]:
        worst[what]=(value,name,i+1)
def origin(b):
    return pb[b].matrix.translation
def state():
    return np.asarray([pb[b].matrix for b in deform],dtype=np.float64)
def activate(a):
    arm.animation_data.action=None
    for b in pb:b.matrix_basis=Matrix.Identity(4)
    arm.animation_data.action=a
    arm.animation_data.action_slot=a.slots[0]

held={}
total=0
for row in clips:
    name=row['id']
    n,markers=motion.timing(name)
    act=bpy.data.actions[row['source_action']]
    expected=rows[name]
    if expected['form']=='pose':
        assert n==0, name
    else:
        lo,hi=map(float,expected['duration_seconds'].split('–'))
        assert lo<=n/30<=hi,name
    assert row['frame_count']==n+1 and tuple(act.frame_range)==(1.,n+1.),name
    assert [m.frame for m in act.pose_markers]==[round(t*n)+1 for t,_ in markers], name
    activate(act)
    family=name.split('_')[0]
    anchors={}
    for i in range(n+1):
        scene.frame_set(i+1)
        total+=1
        if not i:first=state()
        if vertex_test:
            mesh=body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
            mesh.vertices.foreach_get('co',data.ravel())
            assert np.isfinite(data).all(),(name,i+1)
            record('floor penetration mm', max(0.,-float(data[:,2].min())*1000))
        if row['root_movement']=='in_place':
            record('in-place root drift mm',1000*origin('root').length)
        if family in ('walk','run','sprint'):
            target=motion.sample(name,i/n,i/30)
            d=Vector((*motion.DIRECTION[name.split('_')[1]],0))
            stance={'walk':.535,'run':.298,'sprint':.226}[family]
            for side,start in (('.L',0),('.R',n//2)):
                elapsed=i-start
                if elapsed<0 or elapsed>stance*n:continue
                pitch,_,yaw=target['ankle'+side]
                track=origin('foot'+side)-Vector(motion.sole(pitch,yaw))+d*(row['speed']*elapsed/3000)
                if elapsed==0:anchors[side]=track
                record('stance pivot drift XY mm',1000*(track-anchors[side]).xy.length)
        if (name=='deploy' and 9<=i<=35) or (name=='reload' and 16<=i<=53):
            hand='hand.L'
            obj='beacon' if name=='deploy' else 'cell'
            anchor=pb[hand].matrix@bb[hand].matrix_local.inverted()@(bb[hand].head_local+Vector(motion.GRIP_CENTER))
            record(obj+' grip anchor deviation mm',1000*(origin(obj)-anchor).length)
        if family=='aim':
            _,pitch,yaw=name.split('_')
            v=(origin('hand.R')-origin('forearm.R')).normalized()
            a=math.degrees(math.atan2(v.x,-v.y))
            t=math.degrees(math.asin(v.z))
            record('grid angle error degrees',max(abs(a-{'left':60,'center':0,'right':-60}[yaw]), abs(t-{'down':-35,'level':0,'up':35}[pitch])))
    if row['loop']:
        record('loop endpoint matrix difference',float(np.max(np.abs(state()-first))))
    if family=='death':held[name.replace('death','dead')]=state()
    if family=='dead':record('held endpoint matrix difference',float(np.max(np.abs(state()-held[name]))))
    if family=='dash':
        expected_end=Vector((*motion.DIRECTION[name[-1]],0))*2
        record('dash destination deviation mm',1000*(origin('root')-expected_end).length)
    print('Evaluated',name,n+1,flush=True)
limits={'floor penetration mm':6.0,'in-place root drift mm':.01,'stance pivot drift XY mm':.05,
        'cell grip anchor deviation mm':.02,'beacon grip anchor deviation mm':.02,'grid angle error degrees':.01,
        'loop endpoint matrix difference':1e-4,'held endpoint matrix difference':1e-4,'dash destination deviation mm':.05}
print('Samples',total,'actions',len(clips),'check skin',vertex_test)
for key,(value,take,frame) in sorted(worst.items()):
    print(f'{key}   {value:.8g}   {take}  frame {frame}')
    if value>limits[key]:issues.append(key)
if issues:raise ValueError('Review '+', '.join(issues))
