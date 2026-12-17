"""Editable rig studies stored separately from the 96 runtime actions."""
import math
import bpy
from mathutils import Quaternion,Vector,Matrix,Euler
from rig_ui import reset

def create(r):
    update=bpy.context.view_layer.update
    def move(n,offset):
        bone=r.pose.bones[n]
        m=bone.matrix.copy();m.translation+=Vector(offset)
        bone.matrix=m;update()
    def aim(n,tgt):
        p=r.pose.bones[n]
        q=(p.tail-p.head).rotation_difference(Vector(tgt)-p.head)
        m=(q@p.matrix.to_quaternion()).to_matrix().to_4x4();m.translation=p.head
        p.matrix=m;update()
    def limb(side,kind,target,pole):
        first,second,end=('upper_arm','forearm','hand') if kind=='arm' else ('thigh','shin','foot')
        first,second,end=[n+'.'+side for n in (first,second,end)]
        a=r.pose.bones[first].head.copy()
        x=Vector(target)-a;d=x.length;x.normalize()
        l=r.data.bones[first].length;m=r.data.bones[second].length
        d=min(d,l+m-.0001);h=(l*l-m*m+d*d)/(2*d)
        pole=Vector(pole)-a;pole-=x*pole.dot(x)
        radius=math.sqrt(max(0,l*l-h*h))
        circle=a+x*h
        bend=pole.normalized()
        b=circle+bend*radius
        if kind=='leg' and b.z<.072 and radius>.0001:
            axis=Vector((0,0,1))-x*x.z
            if axis.length>.0001:
                side=x.cross(axis).normalized()
                if side.dot(bend)<0:side.negate()
                height=min(1,max(-1,(.072-circle.z)/(radius*axis.length)))
                b=circle+radius*(axis.normalized()*height+side*math.sqrt(max(0,1-height*height)))
        aim(first,b);aim(second,a+x*d)
        if kind=='leg':
            q=r.pose.bones[end];mat=q.bone.matrix_local.copy();mat.translation=q.head;q.matrix=mat;update()
    def arms(L,R,lp=(.48,.07,1.25),rp=(-.48,.07,1.25)):
        limb('L','arm',L,lp);limb('R','arm',R,rp)
    def legs(l=(.112,.013,.098),rgt=(-.112,.013,.098)):
        limb('L','leg',l,(.13,-.4,.45));limb('R','leg',rgt,(-.13,-.4,.45))
    def rot(n,rx=0,ry=0,rz=0):
        r.pose.bones[n].rotation_quaternion=Euler(tuple(map(math.radians,(rx,ry,rz)))).to_quaternion()
        update()
    for name in ['Overhead reach','Deep squat','Cross-body reach','Axial twist','One knee','Palm support','Closed grip']:
        reset(r)
        if name=='Overhead reach':
            arms((.22,-.10,1.92),(-.17,-.12,1.91),(.42,-.04,1.64),(-.41,-.03,1.68))
        elif name=='Deep squat':
            move('pelvis',(0,.10,-.49));rot('spine',23);legs()
            arms((.16,-.38,.89),(-.16,-.38,.89))
        elif name=='Cross-body reach':
            rot('chest',0,18);arms((-.18,-.12,1.40),(.14,-.14,1.29),(.33,-.3,1.17),(-.32,-.28,1.07))
        elif name=='Axial twist':
            rot('spine',0,26);rot('chest',0,26);rot('head',0,19)
            arms((-.17,-.39,1.43),(-.30,.27,1.12))
        elif name=='One knee':
            move('pelvis',(0,.02,-.48))
            limb('L','leg',(.115,-.30,.098),(.15,-.56,.40))
            limb('R','leg',(-.14,.39,.098),(-.12,-.05,.065))
            arms((.16,-.30,.64),(-.19,-.12,.79))
        elif name=='Palm support':
            move('pelvis',(0,.07,-.53));rot('pelvis',56);rot('spine',32)
            limb('L','leg',(.15,-.18,.098),(.17,-.47,.39))
            limb('R','leg',(-.14,.41,.098),(-.21,-.04,.075))
            arms((.22,-.39,.0412),(-.25,-.30,.24))
            # Orient the organic palm flat, fingers forward, while preserving the solved wrist.
            hand=r.pose.bones['hand.L']
            def basis(direction,normal):
                y=Vector(direction).normalized()
                x=y.cross(Vector(normal)).normalized()
                return Matrix((x,y,x.cross(y))).transposed()
            a=basis(hand.bone.tail_local-hand.bone.head_local,(-1,0,0))
            b=basis((.08,-1,-.025),(0,0,-1))
            mat=(b@a.inverted()@hand.bone.matrix_local.to_3x3()).to_4x4()
            mat.translation=hand.head;hand.matrix=mat;update()
        elif name=='Closed grip':
            from motion import Skeleton,evaluate
            grip=evaluate(Skeleton(r),'reload',.54,.54*2.2)
            for key,value in grip.q.items():r.pose.bones[key].rotation_quaternion=value
            for key,value in grip.l.items():r.pose.bones[key].location=value
            update()
            cell=r.pose.bones['cell'];held=cell.matrix.copy()
            limb('R','arm',(-.30,-.17,1.02),(-.37,.18,1.17))
            cell.matrix=held;update()
        a=bpy.data.actions.new('Study • '+name);a.use_fake_user=True
        r.animation_data_create().action=a
        for k in ('curl_L','curl_R'):r.keyframe_insert(data_path=f'["{k}"]',frame=1)
        for p in r.pose.bones:
            if p.bone.use_deform:
                p.keyframe_insert(data_path='rotation_quaternion',frame=1,group=p.name)
                if p.name in ('pelvis','cell'):p.keyframe_insert(data_path='location',frame=1,group=p.name)
        a.asset_mark();a.asset_data.description='Deformation study / '+name
    reset(r)
