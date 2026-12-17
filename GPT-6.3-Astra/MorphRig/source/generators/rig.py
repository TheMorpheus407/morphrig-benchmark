"""Rest landmarks and analytic two-link solver. Distances in meters."""
from mathutils import Vector as V, Euler, Quaternion as Q, Matrix as M
from math import radians, sqrt, cos, sin, pi
zero=(0,0,0)
def rot(value):
    return value if isinstance(value,Q) else Euler(tuple(map(radians,value))).to_quaternion()
def matrix(p,r=Q()):
    m=r.to_matrix().to_4x4()
    m.translation=p
    return m
def rotate(a,b):
    return V(a).normalized().rotation_difference(V(b).normalized())
bones={}
tips={}
def bone(name,parent,p,tail=None):
    bones[name]=(parent,V(p))
    if tail is not None: tips[name]=V(tail)
def pos(name):
    return bones[name][1]
for n,parent,z,end in [('root',None,0,.15),('pelvis','root',.96,1.04),('spine','pelvis',1.04,1.235),('chest','spine',1.235,1.465),('neck','chest',1.465,1.58),('head','neck',1.58,1.73)]:
    bone(n,parent,(0,0,z),(0,0,end))
sides=[(1,'.L'),(-1,'.R')]
digits=['thumb','index','middle','ring','pinky']
down=V((0,0,-1))
for s,d in sides:
    h=(s*.1,0,.96); k=(s*.105,-.035,.515); a=(s*.11,0,.095); t=(s*.11,-.12,.04)
    bone('thigh'+d,'pelvis',h,k)
    bone('shin'+d,'thigh'+d,k,a)
    bone('foot'+d,'shin'+d,a,t)
    bone('toe'+d,'foot'+d,t,(s*.11,-.195,.035))
    c=(s*.045,0,1.42); sh=(s*.202,0,1.41); e=(s*.282,0,1.1105); w=(s*.322,0,.8536)
    bone('clavicle'+d,'chest',c,sh)
    bone('arm'+d,'clavicle'+d,sh,e)
    bone('forearm'+d,'arm'+d,e,w)
    bone('hand'+d,'forearm'+d,w,V(w)+down*.088)
    for i,name in enumerate(digits):
        lens=[(.035,.028,.024),(.04,.023,.019),(.043,.027,.02),(.041,.024,.019),(.033,.019,.016)][i]
        m=V(w)+V((-.01*s if i==0 else .002*s,[-.031,-.032,-.01,.012,.033][i],[-.027,-.085,-.089,-.085,-.076][i]))
        parent='hand'+d
        for j,length in enumerate(lens):
            dx=(-s*(.55-.15*j) if i==0 else -s*(.02+j*.045))
            dy=(-.68+j*.21 if i==0 else (i-2.5)*.045)
            tip=m+V((dx,dy,-1)).normalized()*length
            b=name+str(j+1)+d
            bone(b,parent,m,tip); m=tip; parent=b
bone('emitter','forearm.R',(-.374,0,.846))
bone('blade','forearm.R',(-.381,.002,.873))
bone('blade_tip','blade',(-.381,.002,.845))
bone('cell','forearm.R',(-.366,0,.927))
bone('beacon','pelvis',(.19,0,.97))
bone('tab','chest',(0,.115,1.422),(0,.155,1.305))
bone('tail','tab',(0,.155,1.305),(.025,.153,1.19))
bone('fx','chest',(0,-.139,1.355))
def link(start,target,pole,L,K):
    axis=target-start
    dist=max(1e-6,axis.length)
    n=axis.normalized()
    d=max(abs(L-K)+.0001,min(L+K-.000001,dist))
    x=(d*d+L*L-K*K)/(2*d)
    p=pole-start
    v=(p-n*p.dot(n)).normalized()
    return start+n*x+v*sqrt(max(0,L*L-x*x)),start+d*n
def solve(p):
    """Absolute pivot frames, identity basis at rest. Apply root only at the end."""
    out={}
    def point(b):
        par,v=bones[b]
        return out[par]@(v-pos(par))
    def q(b):
        return out[b].to_quaternion()
    def r(b):
        return rot(p.get(b,zero))
    def add(b,rotation=None,location=None):
        out[b]=matrix(point(b) if location is None else location,q(bones[b][0])@r(b) if rotation is None else rotation)
    out['root']=M.Identity(4)
    add('pelvis',location=p.get('hip',pos('pelvis')))
    for b in ('spine','chest','neck','head','tab','tail','fx'):
        add(b)
    for s,d in sides:
        cl='clavicle'+d
        add(cl)
        for arm in (True,False):
            b,j,f=[nm+d for nm in (('arm','forearm','hand') if arm else ('thigh','shin','foot'))]
            a=point(b); A=pos(j)-pos(b); B=pos(f)-pos(j)
            if arm and f not in p:
                add(b,r(b)@rotate(A,down) if b in p else None)
                add(j,r(j)@rotate(B,down) if j in p else None)
            else:
                pole=('elbow' if arm else 'knee')+d
                pv=V(p.get(pole,(s*.54,.47,1.02) if arm else (s*.19,-.68,.46)))
                mid,end=link(a,V(p.get(f,pos(f))),pv,A.length,B.length)
                add(b,rotate(A,mid-a))
                add(j,rotate(B,end-mid))
            if arm:
                if 'twist'+d in p:
                    add(j,q(j)@Q(B.normalized(),radians(p['twist'+d])))
                add(f,r('rot'+d) if 'rot'+d in p else q(j)@rotate(down,B))
            else:
                add(f,r('ankle'+d)); add('toe'+d)
        for i,name in enumerate(digits):
            c=p.get('curl'+d,0.)
            curl=c if isinstance(c,(int,float)) else c[i]
            spread=p.get('spread'+d,0.)
            for k in range(3):
                b=name+str(k+1)+d
                x=(curl*(30,40,44)[k]+spread*(-24 if k==0 else 0)) if not i else ((i-2.5)*12*spread if k==0 else 0)
                y=s*curl*((8,18,22) if i==0 else (63,82,48))[k]
                add(b,q(bones[b][0])@rot((x,y,0))@r(b))
    add('emitter')
    add('blade',q('forearm.R'),point('blade')+q('forearm.R')@V((0,0,-.182*p.get('blade',0))))
    add('blade_tip')
    for b in ('beacon','cell'):
        add(b,r(b+'_rot') if b+'_rot' in p else q(bones[b][0]),p.get(b))
    for name,(a,b) in helpers.items():
        # The shortest arc is undefined at 180 degrees. Fade its contribution
        # on extreme twists, preserving left/right continuity across the wrap.
        dot=abs(q(a).dot(q(b)))
        u=min(1.,dot/.56)
        add(name,q(a).slerp(q(b),.5*u*u*(3-2*u)))
    if 'root' in p:
        for b in out:
            out[b].translation+=V(p['root'])
    return out
def cell_center(p):
    return solve(p)['cell'].translation

# Intermediate frames preserve the rounded silhouettes at joints even when the
# angle between neighbouring segment transforms approaches a right angle.
helpers={}
for s,side in sides:
    for label,par,child in [('delt','clavicle','arm'),('elbowFold','arm','forearm'),
                            ('wristRoll','forearm','hand'),('hipFold','pelvis','thigh')]:
        name=label+side
        parent=par if par=='pelvis' else par+side
        helpers[name]=(parent,child+side)
        bone(name,parent,pos(child+side))
def preserve_volume(mesh):
    for name,(a,b) in helpers.items():
        for i,w in enumerate(mesh.w):
            if isinstance(w,str) or not w.get(a) or not w.get(b):continue
            blend=.64*min(w[a],w[b])
            mesh.w[i]={**w,a:w[a]-blend,b:w[b]-blend,name:blend*2}
