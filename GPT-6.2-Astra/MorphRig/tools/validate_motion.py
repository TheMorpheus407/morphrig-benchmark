"""Run with Blender -b source/Operative.blend -P tools/validate_motion.py."""
import json,math,sys
from pathlib import Path
import bpy
from mathutils import Vector
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'source/generators'))
from rig_ui import reset
from skeleton_schema import BONES,SOCKETS
from motion_catalog import clips,DIRECTIONS
from face_score import face_score
from motion import bind_face

sc=bpy.context.scene
rig=next(o for o in sc.objects if o.type=='ARMATURE' and o.get('ik_arm_L') is not None)
for ob in sc.objects:
    if ob.type=='MESH':ob.hide_viewport=True
pb=rig.pose.bones
def pose(n,frame):
    reset(rig)
    a=bpy.data.actions[n];rig.animation_data.action=a;rig.animation_data.action_slot=a.slots[0]
    sc.frame_set(frame)
def socket(n):
    bone,p=SOCKETS[n]
    return pb[bone].matrix@pb[bone].bone.matrix_local.inverted()@Vector(p)
def measure(n,f):
    pose(n,f)
    return {k:pb[k].matrix.copy() for k in BONES}
def error(a,b):
    pos=max((m.translation-b[k].translation).length for k,m in a.items())
    max_angle=0
    for k,m in a.items():
        q=m.to_quaternion().rotation_difference(b[k].to_quaternion())
        angle=2*math.atan2(Vector((q.x,q.y,q.z)).length,abs(q.w))
        max_angle=max(max_angle,math.degrees(angle))
    return {'max_joint_origin_difference_m':round(pos,8),'max_joint_rotation_difference_deg':round(max_angle,7)}
rows=list(clips())
report={'measurement':'Blender evaluated pose matrices, unscaled source armature in metres. Every loop and held death endpoint, every handoff sample, dash endpoints and calibrated aim samples.', 'entry_counts':{},'loop_seams':{},'death_to_held':{},'root_motion':{},'aim':{},'hand_contact':{}}
for c in rows:
    n=c['id'];first,last=c['frame_range']
    report['entry_counts'][c['form']]=report['entry_counts'].get(c['form'],0)+1
    if c['loop']:report['loop_seams'][n]=error(measure(n,first),measure(n,last))
    if n.startswith('dead_'):
        death=n.replace('dead','death')
        end=next(x['frame_range'][1] for x in rows if x['id']==death)
        report['death_to_held'][n]=error(measure(n,1),measure(death,end))
    if n.startswith('dash_'):
        travel=measure(n,last)['root'].translation-measure(n,first)['root'].translation
        report['root_motion'][n]={'delta_m':[round(x,6) for x in travel],'length_m':round(travel.length,6)}
    if n.startswith('aim_'):
        pose(n,1)
        ray=(pb['forearm.R'].tail-pb['forearm.R'].head).normalized()
        report['aim'][n]={'yaw_deg':round(math.degrees(math.atan2(-ray.x,-ray.y)),3),'pitch_deg':round(math.degrees(math.asin(ray.z)),3)}
    if n in ('deploy','reload'):
        start,end=[e['frame'] for e in c['events']]
        pose(n,start)
        distances=[]
        for f in range(start,end+1):
            sc.frame_set(f)
            dist=(socket('hand_left')-socket('cell_grip' if n=='reload' else 'beacon_anchor')).length
            distances.append((f,round(dist*1000,4)))
        report['hand_contact'][n]={'frames':[start,end],'samples':len(distances),'max_grip_marker_separation_mm':max(v for _,v in distances),
                                   'peak_frame':max(distances,key=lambda kv:kv[1])[0],
                                   'release_anchor_xyz_m':[round(x,5) for x in socket('cell_grip' if n=='reload' else 'beacon_anchor')]}
report['source_file']='source/Operative.blend'
(ROOT/'docs/motion_validation.json').write_text(json.dumps(report,indent=2)+'\n')
print('MOTION VALIDATION',report['hand_contact'],report['death_to_held'])
