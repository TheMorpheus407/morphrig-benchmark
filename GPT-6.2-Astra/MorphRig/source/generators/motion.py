"""Build original, editable actions for the Operative. Run inside Blender 5.x."""
from math import sin, cos, radians, sqrt, pi
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
import bpy
from mathutils import Vector, Quaternion, Euler
from motion_catalog import clips, save_manifest
from motion_score import score, ramp, bump, TAU
from face_score import face_score, save_face_frames
from skeleton_schema import BONES, SOCKETS

V = Vector
I = Quaternion((1,0,0,0))
ORIGIN = V((0,0,0))
RADS = pi/180


def rotation(degrees):
    return Euler(tuple(a*RADS for a in degrees),'XYZ').to_quaternion()


def rz(deg):
    return Quaternion((0,0,1),deg*RADS)


def rx(deg):
    return Quaternion((1,0,0),deg*RADS)


class Skeleton:
    def __init__(self, rig):
        self.h={n:rig.data.bones[n].head_local.copy() for n in BONES}
        self.v={n:rig.data.bones[n].tail_local-self.h[n] for n in BONES}
        self.b={n:rig.data.bones[n].matrix_local.to_quaternion() for n in BONES}
        self.parent={n:b['parent'] for n,b in BONES.items()}
        self.inv={n:q.inverted() for n,q in self.b.items()}
        self.length={n:v.length for n,v in self.v.items()}


class Sample:
    """World-space two-link blocking reduced to parent-relative animation channels."""
    def __init__(self,sk):
        self.sk=sk
        self.delta={}
        self.origins={}
        self.q={}
        self.l={}

    def set(self,n,q=None,target=None):
        sk=self.sk
        parent=sk.parent[n]
        pd=self.delta.get(parent,I)
        origin=self.origins[parent]+pd@(sk.h[n]-sk.h[parent]) if parent else sk.h[n]
        self.origins[n]=origin if target is None else V(target)
        if target is not None:
            self.l[n]=sk.inv[n] @ (pd.inverted() @ (self.origins[n]-origin))
        self.delta[n]=pd if q is None else q
        if q is not None:
            self.q[n]=sk.inv[n] @ pd.inverted() @ q @ sk.b[n]

    def ready(self,n):
        if n in self.origins:return
        if self.sk.parent[n]:self.ready(self.sk.parent[n])
        self.set(n)

    def fk(self,n,angle):
        parent=self.sk.parent[n]
        self.ready(parent)
        self.set(n,self.delta[parent]@rotation(angle))

    def point(self,n,rest):
        return self.origins[n]+self.delta[n]@(V(rest)-self.sk.h[n])

    def reach(self,up,lo,target,pole,frame=I,joint_floor=None):
        self.ready(up)
        a=self.origins[up]
        line=target-a
        d=max(.0001,line.length)
        u=line/d
        upper,lower=self.sk.length[up],self.sk.length[lo]
        d=min(max(d,abs(upper-lower)+.0001),upper+lower-.0001)
        proj=(d*d+upper*upper-lower*lower)/(2*d)
        bend=pole-a
        bend-=u*bend.dot(u)
        if bend.length<.0001:bend=frame@V((0,-1,0))
        circle=a+u*proj
        radius=sqrt(max(0,upper**2-proj**2))
        direction=bend.normalized()
        elbow=circle+direction*radius
        if joint_floor is not None and elbow.z<joint_floor and radius>.0001:
            lift=V((0,0,1))-u*u.z
            if lift.length>.0001:
                lateral=u.cross(lift).normalized()
                if direction.dot(lateral)<0:lateral.negate()
                vertical=min(1,max(-1,(joint_floor-circle.z)/(radius*lift.length)))
                elbow=circle+radius*(lift.normalized()*vertical+lateral*sqrt(max(0,1-vertical**2)))
        wrist=a+u*d
        self.point_bone(up,elbow,frame)
        self.point_bone(lo,wrist,frame)

    def point_bone(self,n,target,frame):
        self.ready(n)
        # Recompute origin after the upper link moved in this pass.
        self.set(n)
        desired=frame.inverted() @ (target-self.origins[n])
        q=frame @ self.sk.v[n].rotation_difference(desired)
        self.set(n,q)


def evaluate(sk, name,t,seconds):
    p=score(name,t,seconds)
    s=Sample(sk)
    yaw=p.get('yaw',0)
    heading=rz(yaw)
    pitch=p.get('tilt',0)
    stage=heading@rx(pitch)
    clearance=(.151 if pitch>=0 else .123)*abs(sin(radians(pitch)))
    travel=V(p.get('travel',(0,0,0)))
    def base(point):return travel+V((0,0,clearance))+stage@V(point)
    s.set('root',I,travel)
    shift=V(p.get('shift',(0,0,0)))
    hip=sk.h['pelvis']+shift+V((0,0,-p.get('drop',0)))
    s.set('pelvis',stage@rx(p.get('pelvisPitch',0)),base(hip))
    torso=V(p.get('torso',(0,0,0)))
    for n,part in [('spine',.55),('chest',.45)]:s.fk(n,torso*part)
    head=V(p.get('head',(0,0,0)))
    s.fk('neck',head*.43);s.fk('head',head*.57)
    chest=s.delta['chest']
    for side,sign in [('L',1),('R',-1)]:
        suf='.'+side
        goal=sk.h['foot'+suf]+V(p.get(side+'f',(0,0,0)))
        rock=p.get('roll'+side,0)
        goal.z+=max(0,.18*sin(rock*RADS))
        foot_heading=rz(p.get('footYaw'+side,yaw)-yaw)
        goal=foot_heading@goal
        knee=sk.h['thigh'+suf]+V((sign*.047,-.64,-.12))+hip-sk.h['pelvis']
        ankle=base(goal)
        extension=54*ramp(pitch,0,70)
        toe_rotation=stage@foot_heading@rx(rock+extension)
        sole_extent=min(0,(toe_rotation@V((0,-.219,-.093))).z,(toe_rotation@V((0,.07,-.09))).z)
        ankle.z=max(ankle.z,-sole_extent+.004)
        s.reach('thigh'+suf,'shin'+suf,ankle,base(knee),stage,joint_floor=.062)
        s.set('foot'+suf,stage@foot_heading@rx(rock+extension))
        s.set('toe'+suf,stage@foot_heading@rx(max(0,rock*.25)+extension))
    gaze_yaw=p.get('aimYaw',0)*-.25
    gaze_pitch=p.get('pitch',0)*.18
    if name=='dialogue':
        gaze_yaw+=(-12*bump(seconds,.58,1.0,3.1)+16*bump(seconds,3.1,3.75,5.0)
                   -16*bump(seconds,7.65,8.1,9.53)+5*bump(seconds,11.2,11.65,12.5))
        gaze_pitch+=7*bump(seconds,4.6,5.3,6.7)-5*bump(seconds,6.7,7.0,7.5)
    for side,sign in [('R',-1),('L',1)]:
        suf='.'+side
        s.fk('eye'+suf,(-gaze_pitch,0,gaze_yaw))
        wrist=V((.245*sign,-.067,.939))+V(p.get(side+'w',(0,0,0)))
        clav=V((0,0,0))
        lift=max(0,wrist.z-1.26)
        clav.y=sign*(-32*lift)
        s.fk('clavicle'+suf,clav)
        shoulder='upper_arm'+suf;forearm='forearm'+suf;hand='hand'+suf
        goal=s.point('chest',wrist)
        lying=ramp(abs(pitch),62,87)
        if lying:
            hip_world=s.origins['pelvis']
            if pitch>0:
                dest=V((.17,-.53,.082)) if side=='L' else V((-.49,-.30,.074))
            else:
                dest=V((.52,.29,.075)) if side=='L' else V((-.08,.32,.30))
            dest.y+=hip_world.y;dest.x+=hip_world.x
            goal=goal.lerp(dest,lying)
        if name.startswith('getup') and side=='R':
            planted=ramp(t,.03,.15)*(1-ramp(t,.31,.49))
            floor_goal=V((-.29, -1.20 if name.endswith('front') else 1.17,.11))+travel
            goal=goal.lerp(floor_goal,planted)
        pole=s.point('chest',V((sign*.50,.22,1.11) if name=='deploy' else (sign*.39,.26,1.09)))
        if lying:
            elbow_floor=V((sign*.51,s.origins['chest'].y,.068))
            pole=pole.lerp(elbow_floor,lying)
        s.reach(shoulder,forearm,goal,pole,chest,joint_floor=.052)
        if side=='R' and p.get('aim',0)>0:
            w=p['aim']
            yaw_rad=radians(p.get('aimYaw',0));pitch_rad=radians(p.get('pitch',0))
            ray=V((-sin(yaw_rad)*cos(pitch_rad),-cos(yaw_rad)*cos(pitch_rad),sin(pitch_rad)))
            elbow_dir=(ray*.85+V((-.16,.025,-.29-p.get('recoil',0)*4))).normalized()
            current_up=s.delta[shoulder].copy();current_lo=s.delta[forearm].copy()
            aim_up=stage@sk.v[shoulder].rotation_difference(elbow_dir)
            aim_lo=stage@sk.v[forearm].rotation_difference(ray)
            s.set(shoulder,current_up.slerp(aim_up,w))
            s.set(forearm,current_lo.slerp(aim_lo,w))
        s.set(hand)
        if lying:
            direction=V((sign*.39,-.86 if pitch>0 else .86,-.12))
            flat=sk.v[hand].rotation_difference(direction)
            s.set(hand,s.delta[hand].slerp(flat,lying*(.38 if pitch<0 and side=='R' else 1)))
        if name.startswith('getup') and side=='R':
            planted=ramp(t,.03,.15)*(1-ramp(t,.31,.49))
            hand_direction=V((-.25,-.96 if name.endswith('front') else .96,-.19))
            flat=sk.v[hand].rotation_difference(hand_direction)
            s.set(hand,s.delta[hand].slerp(flat,planted))
        if side=='L':
            contact=p.get('contact',0)
            bphase=p.get('beacon_phase')
            target=None
            if contact:
                s.ready('cell')
                target=s.point('cell',SOCKETS['cell_grip'][1]);blend=contact
            elif bphase is not None:
                s.ready('beacon')
                belt=s.point('beacon',SOCKETS['beacon_anchor'][1])
                floor=V((.19,-.41,.054))+travel
                spot=belt.lerp(floor,ramp(bphase,.26,.72))
                spot.y-=.13*bump(bphase,.26,.48,.72)
                target=spot
                blend=ramp(bphase,.05,.26)*(1-ramp(bphase,.72,.92))
            if target is not None:
                center=SOCKETS['hand_left'][1]
                for _ in range(6):
                    grab=s.point(hand,center)
                    revised=goal.lerp(s.origins[hand]+target-grab,blend)
                    s.reach(shoulder,forearm,revised,pole,chest)
                    s.set(hand)
                if contact and p.get('cell_pull',0)>.00001:
                    pivot=V(SOCKETS['cell_grip'][1])-sk.h['cell']
                    transverse=s.delta[hand]@sk.v['cell'].rotation_difference(V((0,1,0)))
                    orient=s.delta['cell'].slerp(transverse,ramp(p['cell_pull'],0,.095))
                    s.set('cell',orient,target-orient@pivot)
                if bphase is not None:
                    if bphase<=.26:goal_belt=belt
                    elif bphase<.72:goal_belt=s.point(hand,center)
                    else:goal_belt=floor
                    s.set('beacon',I,goal_belt-(V(SOCKETS['beacon_anchor'][1])-sk.h['beacon']))
        if side=='R':
            s.ready('cell')
            lift=p.get('cell_pull',0)
            if lift:
                s.set('cell',None,s.origins['cell']+chest@V((lift,-lift*.35,lift*.12)))
        for fi,finger in enumerate(('thumb','index','middle','ring','pinky')):
            curl=.09+p.get('curl'+side,0)
            if finger=='index':curl*=1-p.get('point'+side,0)
            spread=p.get('spread'+side,0)
            for seg in (1,2,3):
                n=f'{finger}.{seg:02}'+suf
                base_angle=[28,53,46][seg-1]
                if finger=='thumb':
                    angle=(-curl*base_angle*.65,sign*curl*base_angle*.23,sign*(curl*.35-spread*.25)*base_angle)
                else:angle=(spread*(fi-2.5)*(7 if seg==1 else 0),sign*curl*base_angle,0)
                s.fk(n,angle)
                if finger=='thumb' and side=='L' and name in ('reload','deploy'):
                    closure=p.get('curlL',0)
                    direction=V([(-.011,-.008,-.028),(.003,0,-.026),(.008,.002,-.017)][seg-1])
                    aspirant=s.delta[hand]@sk.v[n].rotation_difference(direction)
                    s.set(n,s.delta[n].slerp(aspirant,min(1,closure*1.2)))
    if name.startswith(('dead','death')):wave=0
    elif name.startswith('aim_'):wave=0
    else:wave=sin(t*TAU*2) if t<1 else 0
    s.fk('cable.01',(torso.x*-.25+3.2*wave,torso.y*-.17,torso.z*.16))
    s.fk('cable.02',(torso.x*-.12+4.6*wave,0,torso.z*.11))
    if name.startswith('hit_'):
        keep={'spine','chest','neck','head','cable.01','cable.02'}
        s.q={k:v for k,v in s.q.items() if k in keep}
        s.l={}
    return s

def action_with_bag(name,id_type,label,frames):
    action=bpy.data.actions.get(name)
    if action:bpy.data.actions.remove(action)
    action=bpy.data.actions.new(name)
    action.use_fake_user=True
    action.use_frame_range=True
    action.frame_start=1
    action.frame_end=frames
    slot=action.slots.new(id_type,label)
    layer=action.layers.new('Performance')
    strip=layer.strips.new(type='KEYFRAME')
    bag=strip.channelbag(slot,ensure=True)
    return action,bag


def add_curve(bag,path,axis,values):
    """Discard linearly redundant samples while retaining the measured motion."""
    keep=[0]
    def segments(first,last):
        count=last-first
        if count<=1:return
        slope=(values[last]-values[first])/count
        err=0;split=None
        for i in range(first+1,last):
            delta=abs(values[i]-(values[first]+slope*(i-first)))
            if delta>err:err=delta;split=i
        if err>0.00012:
            segments(first,split);keep.append(split);segments(split,last)
    segments(0,len(values)-1)
    keep.append(len(values)-1)
    curve=bag.fcurves.new(path,index=axis)
    keypoints=curve.keyframe_points
    keypoints.add(len(keep))
    keypoints.foreach_set('co',[v for i in keep for v in (float(i+1),float(values[i]))])
    for point in keypoints:point.interpolation='LINEAR'
    curve.update()


def body_action(rig,sk,clip):
    name=clip['id'];n=clip['frame_range'][1]-1
    action,bag=action_with_bag(name,'OBJECT',rig.name,n+1)
    sampled=[evaluate(sk,name,i/n,i/30) for i in range(n+1)]
    for n_bone in BONES:
        quats=[s.q.get(n_bone,I).copy() for s in sampled]
        for a,b in zip(quats,quats[1:]):b.make_compatible(a)
        if any(abs(q.angle)>1e-5 or q.w<0 for q in quats):
            path=f'pose.bones["{n_bone}"].rotation_quaternion'
            for i in range(4):add_curve(bag,path,i,[q[i] for q in quats])
        locs=[s.l.get(n_bone,ORIGIN) for s in sampled]
        if any(d.length>1e-6 for d in locs):
            path=f'pose.bones["{n_bone}"].location'
            for i in range(3):add_curve(bag,path,i,[d[i] for d in locs])
    for ev in clip['events']:
        marker=action.pose_markers.new(ev['name'])
        marker.frame=ev['frame']
    action['form']=clip['form'];action['loop']=clip['loop'];action['source_fps']=30
    action['root_motion']=clip['root_motion_policy'];action['performance_layer']=clip['layer']
    return action


def face_action(name,frames):
    n=frames-1
    tracks=[face_score(name,i/n,i/30) for i in range(n+1)]
    names=sorted(set().union(*tracks))
    if not names:return None
    action,bag=action_with_bag('FACE__'+name,'KEY','Facial controls',frames)
    for k in names:
        add_curve(bag,f'key_blocks["{k}"].value',0,[s.get(k,0) for s in tracks])
    return action


def bind_face(name,objects=None):
    """Assign a performance to all facial mesh LODs, clearing inactive morphs."""
    action=bpy.data.actions.get('FACE__'+name) if name else None
    visited=set()
    for obj in bpy.data.objects if objects is None else objects:
        if obj.type!='MESH':continue
        key=obj.data.shape_keys
        if not key or key in visited or 'V_AA' not in key.key_blocks:continue
        visited.add(key)
        ad=key.animation_data_create()
        ad.action=None
        for block in key.key_blocks:
            if block!=key.reference_key:block.value=0
        ad.action=action
        if action:ad.action_slot=action.slots[0]
    return action


def build_actions(rig):
    sk=Skeleton(rig)
    for n in BONES:rig.pose.bones[n].rotation_mode='QUATERNION'
    actions={}
    for clip in clips():
        name=clip['id']
        actions[name]=body_action(rig,sk,clip)
        face_action(name,clip['frame_range'][1])
    rig.animation_data_create().action=None
    bind_face(None)
    save_manifest();save_face_frames()
    return actions
