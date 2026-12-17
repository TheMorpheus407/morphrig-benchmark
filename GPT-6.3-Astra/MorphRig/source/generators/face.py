"""Parametric face, coiffure, and facial acting. Modeling units here are mm above the chin.
Mesh output and pose translations are in m, Euler angles in degrees, forward along -Y.
"""
from math import sin, cos, pi, atan2, asin, sqrt, exp, copysign
from pathlib import Path
import json
from functools import lru_cache

SKIN='#B86C50'
INK='#181327'
TEAL='#13CECF'
HAIR='#181932'
SIDES=[(1,'.L'),(-1,'.R')]
def xyz(x,y,z):
    return x*.001,y*.001,(z+1554)*.001

def shift(x=0,y=0,z=0,rx=0,ry=0,rz=0):
    return (x*.001,y*.001,z*.001),(rx,ry,rz)

def sat(x): return max(0.,min(1.,x))
def sm(x):
    a=sat(x)
    return a*a*(3-2*a)

def ramp(x,a,b): return sm((x-a)/(b-a))
def mix(a,b,t): return a+(b-a)*t

def curve(nodes,z):
    if z<=nodes[0][0]:return nodes[0][1:]
    if z>=nodes[-1][0]:return nodes[-1][1:]
    for lo,hi in zip(nodes,nodes[1:]):
        if z<=hi[0]:
            return tuple(mix(a,b,(z-lo[0])/(hi[0]-lo[0])) for a,b in zip(lo[1:],hi[1:]))

def boneweights(d):
    return {k:v for k,v in d.items() if v>1e-6}

def skinweights(*pairs):
    w=boneweights(dict(pairs))
    total=sum(w.values())
    if total>1: return {k:v/total for k,v in w.items()}
    if total<1: w['head']=1-total
    return boneweights(w)

# z, width radius, forward plane, rear plane, lateral flattening exponent
PROFILE=[
(0,7,-90,-65,.53),(2,19,-95,-47,.56),(5,26,-99,-30,.58),(10,35,-101,-12,.63),
(16,43,-100,9,.62),(23,50,-98,25,.61),(30,55,-99.5,35,.54),(40,62,-100,52,.51),
(48,66,-99,61,.49),(57,70,-97,70,.46),(66,73,-94,75,.44),(78,78,-93,83,.425),
(88,81,-93,88,.42),(98,82,-93,92,.42),(108,82,-92,96,.44),(116,82,-92,98,.44),
(125,82,-94,99,.43),(136,83,-96,100,.42),(148,84,-95,100,.42),(163,84,-93,98,.43),
(178,82,-89,94,.46),(191,77,-83,88,.47),(203,69,-74,79,.49),(213,58,-62,68,.49),
(222,45,-48,55,.49),(228,29,-32,41,.49),(233,14,-14,24,.50),(235,3,1,7,.50)]
NOSE=[ # z, center, half width, alar rise
(48,0,9,0),(52,1,11,0),(55,3,10,1),(57,6,9,3),(59,10,8,6),(61,15,8,8),
(63,19,9,8),(66,22,10,6),(69,23,10,4),(73,21,10,2),(77,18,9,1),(83,15,8,0),
(92,11,7,0),(100,8,7,0),(109,5,7,0),(118,3,8,0),(130,0,10,0)]

def front(x,z):
    x=abs(x)
    w,f,b,e=curve(PROFILE,z)
    y=(f+b)/2-(b-f)/2*max(0.,1-(x/w)**2)**e
    n,a,ala=curve(NOSE,z)
    y-=n*exp(-(x/a)**2)+ala*exp(-((x-10)/5)**2)
    y-=.8*exp(-((x-4)/2.6)**2-((z-51)/5)**2)
    y-=4.3*exp(-((x-43)/19)**2-((z-84)/11)**2)
    y+=2.6*exp(-((x-31)/22)**2-((z-108)/13)**2)
    y-=3.7*exp(-((x-31)/25)**2-((z-130)/9)**2)
    y-=2.0*exp(-((x-15)/16)**2-((z-41)/13)**2)
    return y

def limb(x,z):
    side='.L' if x>=0 else '.R'
    x=abs(x)
    cheek=.64*exp(-((x-39)/18)**2-((z-71)/19)**2)
    jaw=ramp(z,61,23)*mix(1,.4,ramp(x,30,65))
    brow=.79*exp(-((x-33)/27)**4-((z-132)/9)**2)
    return skinweights(('cheek'+side,cheek),('jaw',jaw),('brow'+side,brow))

# Graft eye loops onto the face. The two edges turn around the eyeball's pivot,
# with a matching lateral falloff towards the canthi.
EX,EY,EZ,ER=34,-69,108,23.1
def aperture(x,upper):
    q=max(-1,min(1,(x-EX)/18))
    fade=(max(0.,1-q*q))**.68
    bias=.125*q
    angle=bias+(.334 if upper else -.271)*fade
    return angle,fade

def eyelid(x,j):
    side='.L' if x>=0 else '.R'
    x=abs(x); upper=j>0
    d=abs(j)-1
    angle,fade=aperture(x,upper)
    theta=(.420 if upper else -.185)
    z0=EZ+(1 if upper else -1)*(0,1.3,3.8,6.6,10.2,15,21)[d]
    rr=sqrt(max(1,(ER+1.7)**2-(x-EX)**2))
    t=angle+(1 if upper else -1)*[0,.084,.19,.32,.49,.70,.9][d]
    # The creases fan out away from the aperture.
    outer=ramp(abs(x-EX),18,26)
    blend=(1-outer)*[1,1,.92,.72,.44,.17,0][d]
    z=mix(z0,EZ+rr*sin(t),blend)
    y=mix(front(x,z),EY-rr*cos(t),blend)
    # Ensure sufficient clearance even at half blink and along the temple.
    envelope=ER+1.43+.64*ramp(d,0,2)+1.46*ramp(x,50,58)
    if (z-EZ)**2+(x-EX)**2<envelope**2:
        y=min(y,EY-sqrt(envelope**2-(z-EZ)**2-(x-EX)**2))
    if x>=52:
        # Round into the temples, preserving room for the lateral sclera.
        y=mix(-86.7+.027*(z-108)**2,front(x,z),max(ramp(x,52,66),ramp(d,4,6)))
    weight=sin(theta*fade)/(sin(theta*fade)+sin(theta*(1-fade)))
    weight*=[1,1,.84,.57,.24,.055,0][d]
    brow=limb(x if side=='.L' else -x,z).get('brow'+side,0)*ramp(d,2,6)
    return y,z,skinweights((('lidUp' if upper else 'lidDn')+side,weight),('brow'+side,brow))

# Sculpted lip contours, paired edge loops and vermilion roll. Two lip sides
# are separate from center and commissure for width and asymmetric motion.
def lip(x,j):
    side='.L' if x>=0 else '.R'
    x=abs(x); up=j>0
    d=abs(j)-1; q=sat(x/26)
    f=(max(0,1-q*q))**.78
    peak=exp(-((x-6)/5)**2)
    line=39+1.25*q**4+.86*peak-.7*exp(-((x-15)/5.5)**2)
    sizes=(0,1.0,3.9,6.1,8.5,11,15) if up else (0,1.2,4.0,7.2,9.3,12,16)
    z0=39+(1 if up else -1)*sizes[d]
    z=line+(1 if up else -1)*(sizes[d]*f-.18*f+(2*peak*ramp(d,1,3) if up else 0))
    c=ramp(x,26,44); merge=max(c,ramp(d,3,6))
    # Prevent collapsed end cells and leave a continuous surface at the corner.
    z=mix(z,z0,max(merge,.36*ramp(d,0,1)))
    y=front(x,z)
    rise=(4.5,6.8,6.6,3.5,1.8,.7,0) if up else (4.4,6.4,6.6,3.0,.6,.1,0)
    y-=rise[d]*f
    main='lipU' if up else 'lipD'
    wside=ramp(x,4,19)
    end=ramp(x,16,26)
    a=1-merge
    w={main:(1-wside)*(1-end)*a,main+side:wside*(1-end)*a,'corner'+side:end*a}
    for b,factor in limb(x if side=='.L' else -x,z).items():w[b]=factor*merge
    return y,z,boneweights(w)

def surface(m):
    # The cheek grid bends into the ear plane, then simplifies around the occiput.
    xp=[0,2.5,5,7.5,10,12,14,16,17.4,19,21,23.5,26,29,32,35,38,41,44,47,49,50.7,52,54,57,60,64]
    base=[(-q,0) for q in reversed(xp[1:])]+[(q,0) for q in xp]
    cols=base+[(64,i) for i in range(1,18)]+[(-64,i) for i in range(16,0,-1)]
    verts=[]; faces=[]; weights=[]; colors=[]
    rows=[(z,'',0) for z in [0,2,5,9,14,19]]
    rows.extend((39,'mouth',j) for j in (*range(-7,0),*range(1,8)))
    rows.extend((z,'',0) for z in [57,59,61,63,66,69,73,77,82])
    rows.extend((108,'eyes',j) for j in (*range(-7,0),*range(1,8)))
    rows.extend((z,'',0) for z in [133,138,145,154,165,176,188,198,207,215,222,228,233,235])
    prev=None
    for z,detail,j in rows:
        layer=[]
        for i,(v,k) in enumerate(cols):
            if detail=='mouth':
                y,h,w=lip(v,j)
                merge=abs(v)>=26
            elif detail=='eyes':
                y,h,w=eyelid(v,j)
                merge=abs(abs(v)-EX)>=18
            else:
                y,h,w=front(v,z),z,limb(v,z)
                merge=False
            if merge and j==1:
                layer.append(prev[i])
                continue
            rx,fy,by,e=curve(PROFILE,h)
            # Narrow the grid towards tip of chin and skull.
            x0=abs(v)*min(1,rx/72)
            x=copysign(x0,v)
            if k:
                if detail:
                    h=mix(h,z+(1 if j>0 else -1)*max(0,abs(j)-1)*(3.5 if detail=='eyes' else 2.5),ramp(k,0,5))
                    rx,fy,by,e=curve(PROFILE,h)
                a=asin(min(1,x0/rx))
                a=mix(a,pi,k/17)
                x=copysign(rx*sin(a),v)
                y=(fy+by)/2-(by-fy)/2*copysign(abs(cos(a))**(2*e if cos(a)>0 else 1),cos(a))
                w=skinweights(('jaw',ramp(k,6,0)*limb(v,h).get('jaw',0)))
            elif abs(x-v)>1e-5:
                # Match both the mouth corner and the side seam without a fold.
                x=mix(v,x,max(ramp(abs(v),26,64),ramp(h,38,19),ramp(h,192,201)))
                y+=front(x,h)-front(v,h)
            layer.append(len(verts)); verts.append(xyz(x,y,h)); weights.append(w)
        if prev:
            for i,(v,k) in enumerate(cols):
                nxt=(i+1)%len(cols)
                indices=tuple(dict.fromkeys([prev[i],prev[nxt],layer[nxt],layer[i]]))
                if len(indices)<3:continue
                a=abs(v+cols[nxt][0])*.5
                color=SKIN
                if detail=='mouth' and a<26 and not k:
                    if j==-1:color='#642039'
                    if j in (-2,-3):color='#B44450'
                    if j in (2,3,4):color='#872B40'
                if detail=='eyes' and not k and abs(a-34)<18:
                    if j==2:color=INK
                    if j==3:color='#793745'
                    if j==-1:color='#8A433C'
                if j==1 and detail:
                    continue
                faces.append(indices); colors.append(color)
        prev=layer
    size=len(cols)
    faces.extend([tuple(reversed(range(size))),tuple(prev)])
    colors.extend([SKIN,SKIN])
    m.geo(verts,faces,colors,weights)

def ell(m,pos,radii,col,bone='head',n=12,k=7,rot=(0,0,0)):
    m.ell(xyz(*pos),tuple(r*.001 for r in radii),col,bone,n=n,k=k,rot=rot)

def cord(m,pts,r,col,bone='head',n=6):
    m.tube([xyz(*p) for p in pts],[a*.001 for a in r] if isinstance(r,list) else r*.001,col,bone,n=n)

def eyes(m):
    for s,side in SIDES:
        eye='eye'+side
        ell(m,(s*EX,EY,EZ),(ER,ER,ER),'#FFF2DC',eye,n=28,k=16)
        # A spherical iris patch nested in limbal, gold and pupil rings.
        v=[]; f=[]; c=[]; N=28
        for ri,(r,col) in enumerate([(10.6,INK),(9.3,INK),(7.7,'#955028'),(5.3,'#F9B639'),(4.5,'#CC6820'),(1,INK)]):
            for i in range(N):
                a=2*pi*i/N
                v.append(xyz(s*EX+r*cos(a),EY-sqrt((ER+.14)**2-r*r),EZ+r*sin(a)))
                if ri:
                    p=(ri-1)*N+i; q=(ri-1)*N+(i+1)%N
                    f.append((p,q,q+N,p+N))
                    c.append('#B86628' if col=='#F9B639' and sin(a)>0 else col)
        f.append(tuple(range(len(v)-N,len(v)))); c.append(INK)
        m.geo(v,f,c,eye)
        for x,z,r in [(-3.9,4.65,1.69),(4.5,-4,.79)]:
            ell(m,(s*EX+x,EY-sqrt((ER+.4)**2-x*x-z*z),EZ+z),(r,.5*r,r),'#FFF8F4',eye,9,5)
        # Graphic upper lash and tapered wing. Match each point to the skinned lid.
        v=[];f=[];w=[]
        for i,x in enumerate([16,18,21,24,27,30,33,36,39,42,45,48,50,52,54,56,58,60,62]):
            lift=sm((x-48)/15)
            for d in [0,1]:
                y,z,b=eyelid(s*x,1)
                z+=d*mix(.17,1.8,ramp(x,19,41))*ramp(x,63,53)+lift*7
                v.append(xyz(s*x,y-.3-.8*d*(1-lift)-lift*1.6,z))
                w.append(b)
            if i:
                a=2*i; face=(a-2,a,a+1,a-1)
                f.append(face if s>0 else face[::-1])
        m.geo(v,f,INK,w)
        # Swept brow.
        v=[];f=[]
        for i,(x,h,t) in enumerate([(14,128,3.2),(17,128.4,5.9),(24,130,6.6),(30,131.6,6.2),(37,133,5.6),(42,133.7,5.4),(48,133.4,4.6),(52,132.5,3.6),(57,130.3,2.5),(62,127,.38)]):
            for d in (-1,1):
                z=h+t*d/2
                v.append(xyz(s*x,front(x,z)-1.65,z))
            if i:
                a=2*i; face=(a-2,a,a+1,a-1)
                f.append(face if s>0 else face[::-1])
        m.geo(v,f,INK,'brow'+side)
        for x,z,r in [(27,85,.82),(31,88,.58),(35,84.8,.61),(42,87,.82),(46,84,.58),(52,88,.68),(55,84,.67),(37,81,.5),(23,82,.48)]:
            p=(x*s,front(x,z)-.23,z)
            ell(m,p,(r,.45,r),'#80423A',limb(x*s,z),6,4)
        # Nostrils nest under the alar lobes.
        v=[]; f=[]
        for i in range(13):
            a=2*pi*i/13; x=8.1+3.1*cos(a); z=60.1+1.03*sin(a)+.21*(x-8)
            v.append(xyz(x*s,front(x,z)-.57,z))
        f=[tuple(range(13)) if s>0 else tuple(reversed(range(13)))]
        m.geo(v,f,'#663038','head')

def internal(m):
    # The oral lining extends above and below the visible opening.
    ell(m,(0,-79,35),(33,11,24),'#3A1025',{'head':.55,'jaw':.45},20,10)
    # Scallop each arch with alternating shallow enamel ridges.
    for jaw in (False,True):
        v=[]; f=[]; k=33
        for z,r in ([(25,0),(31,1),(35,1),(36,0)] if jaw else [(36.7,0),(37.9,.75),(43,1),(46,0)]):
            for i in range(k):
                q=(i-16)/16; x=22.5*q
                y=(-92 if jaw else -98.5)+5*q*q-r+.24*cos(x*.85+pi)
                v.append(xyz(x,y,z+.9*q*q+.15*cos(x*.85+pi)))
                p=len(v)-1
                if p>=k and i:
                    f.append((p-k-1,p-k,p,p-1))
        m.geo(v,f,'#F2DFCA','jaw' if jaw else 'head')
    ell(m,(0,-85,30),(16,11,4.2),'#CD5863','tongue',16,8)

def ears(m):
    for s,side in SIDES:
        ell(m,(79*s,.5,90),(11,17,28),SKIN,'head',16,10,(-11,s*11,0))
        ell(m,(85*s,1,92),(6.1,13,20),'#854038','head',12,8,(-11,s*11,0))
        path=[(s*x,y,z) for x,y,z in [(85,-9,100),(88,-9,107),(90,-3,112),(91,5,112),(92,12,107),(91,14,100),(89,12,90),(86,8,80),(83,2,72),(82,-5,71)]]
        cord(m,path,[1.6,2.1,2.8,3,3,3,2.7,2.6,2.4,1.3],SKIN)
        cord(m,[(s*x,y,z) for x,y,z in [(87,-8,86),(91,-1,90),(92,4,99),(91,2,103)]],[2.5,2.4,2,1.1],'#B96D51')
        m.mat='Trim'
        ell(m,(82*s,-7,68),(7,6,6),'#E2A349','head',12,7)
        ell(m,(86*s,-10,68),(4.5,3.8,4),'team','head',9,6)
        m.mat='Soft'

def joints(m):
    for s,d in SIDES:
        for name in ('eye','lidUp','lidDn'):
            m.bone(name+d,'head',xyz(EX*s,EY,EZ))
        for name,pos in [('brow',(34*s,-91,132)),('cheek',(42*s,-87,74)),
                         ('corner',(26*s,-95,40)),('lipU',(15*s,-102,43)),('lipD',(15*s,-102,36))]:
            m.bone(name+d,'head',xyz(*pos))
    for name,p in [('jaw',(0,-6,75)),('lipU',(0,-105,43)),('lipD',(0,-105,36)),('tongue',(0,-85,29))]:
        m.bone(name,'head',xyz(*p))

def build(m):
    m.mat='Soft'
    joints(m)
    surface(m)
    eyes(m)
    internal(m)
    ears(m)
    hair(m)
    augment(m)
    m.mat='Soft'

def mouth(open=0,width=0,purse=0,lift=0,smile=0,teeth=0,tongue=0,bite=0):
    """Corner position, center lip motion and jaw pitch are separately editable."""
    o=open
    h=1.6*o+1.6*lift+.94*teeth
    low=-14.6*o-1.6*teeth+2.0*bite
    p={'jaw':shift(rx=o*8.6),
       'lipU':shift(y=-purse*4.9,z=h),
       'lipD':shift(y=o*4.8-purse*5.5+bite*3.1,z=low),
       'tongue':shift(y=5*o-6.8*tongue,z=8.1*tongue-12*o)}
    for s,d in SIDES:
        joy=smile[0 if s==1 else 1] if isinstance(smile,tuple) else smile
        wx=width*3.1-purse*4.9+joy*3.6
        cy=joy*3.6+width*2.8-purse*3.2
        cz=joy*6.8-o*3.1
        p['corner'+d]=shift(x=s*wx,y=cy,z=cz)
        p['lipU'+d]=shift(x=s*wx*.69,y=cy*.52-purse*2,z=cz*.49+h*.74)
        p['lipD'+d]=shift(x=s*wx*.69,y=cy*.52+o*3.9-purse*2+bite*2.6,z=cz*.49+low*.79)
    return p

def lids(side,blink=0,squint=0,wide=0,down=0):
    b=blink
    return {'lidUp'+side:shift(rx=mix(squint*8-wide*6+down*4,24.3,b)),
            'lidDn'+side:shift(rx=mix(-squint*6+wide*3+down*1.5,-11,b))}
def acting(upper=0,tilt=0,smile=0,squint=0,wide=0,cheek=0,open=0,width=0,blink=0):
    val=mouth(open=open,width=width,smile=smile,lift=max(0,open*.5))
    def one(a,i):
        return a[i] if isinstance(a,tuple) else a
    for i,(s,d) in enumerate(SIDES):
        val.update(lids(d,one(blink,i),one(squint,i),one(wide,i)))
        val['brow'+d]=shift(y=-.6,z=one(upper,i)*7,ry=one(tilt,i)*s*17)
        val['cheek'+d]=shift(y=-2.9*one(cheek,i),z=5*one(cheek,i))
    return val
def expression(**args):
    return {k:v for k,v in acting(**args).items() if v!=shift()}

presets={
    'joy':expression(upper=(.68,.22),tilt=(.06,-.13),smile=(1,.86),squint=(.29,.49),cheek=1,open=.29,width=.58),
    'anger':expression(upper=-.67,tilt=-.8,smile=-.56,squint=.76,cheek=.46,open=.12,width=.3),
    'concern':expression(upper=(.53,.39),tilt=(.9,.72),smile=-.77,wide=.09,open=.1),
    'surprise':expression(upper=1,tilt=.2,wide=1,open=.94,width=-.68),
    'pain':expression(upper=(.1,-.38),tilt=(.73,-.45),smile=(-.1,-.77),squint=(.67,.68),blink=(.91,.54),cheek=.58,open=.36,width=.63),
    'focus':expression(upper=(-.16,-.44),tilt=(-.39,-.45),squint=(.36,.62),smile=(.22,-.13))
}
visemes={
    'MBP':mouth(purse=.26),
    'FV':mouth(open=.2,bite=1,lift=1.3),
    'AA':mouth(open=.96,width=.06,lift=.56),
    'EE':mouth(open=.28,width=1,lift=.92),
    'OO':mouth(open=.41,purse=1,width=-.5),
    'TH':mouth(open=.29,tongue=1,lift=.84,width=.28),
    'SZ':mouth(open=.095,width=.58,teeth=.87,lift=.6),
    'L':mouth(open=.37,tongue=.85,lift=.92),
    'UH':mouth(open=.49,width=-.12,lift=.34)
}
controls={**presets,**visemes}
for s,d in SIDES:
    controls.update({
        'blink'+d:lids(d,blink=1),
        'squint'+d:lids(d,squint=1),
        'browUp'+d:{'brow'+d:shift(z=7)},
        'browDown'+d:{'brow'+d:shift(z=-5,ry=-11*s)},
        'cheek'+d:{'cheek'+d:shift(y=-2.9,z=5)},
        'lookOut'+d:{'eye'+d:shift(rz=16*s)},
        'lookIn'+d:{'eye'+d:shift(rz=-13*s)},
        'lookUp'+d:{'eye'+d:shift(rx=-11),**lids(d,down=-1)},
        'lookDown'+d:{'eye'+d:shift(rx=11),**lids(d,down=1)},
        'smile'+d:{k:v for k,v in mouth(smile=1).items() if k.endswith(d)},
        'frown'+d:{k:v for k,v in mouth(smile=-1).items() if k.endswith(d)}
    })
controls.update(jaw=mouth(open=1),width=mouth(width=1),pucker=mouth(purse=1),
                funnel=mouth(open=.63,purse=.81),closure=mouth(purse=.07))


def combine(*terms):
    out={}
    for level,controls_at_time in terms:
        if not level:continue
        for name,(delta,angle) in controls_at_time.items():
            previous=out.get(name,shift())
            out[name]=tuple(tuple(p+level*b for p,b in zip(a,c)) for a,c in zip(previous,(delta,angle)))
    return out

@lru_cache(maxsize=1)
def speech_timeline():
    return json.loads((Path(__file__).resolve().parents[1]/'audio'/'dialogue_alignment.json').read_text())['phonemes']

def speech(t):
    keys=speech_timeline()
    # Coarticulation advances closures, with a shorter easing time for quick consonants.
    joins=[]
    for i,k in enumerate(keys):
        if k['end']-k['start']<.005:continue
        v=k['viseme']
        emphasis=.96 if "'" in k['phone'] or v in ('MBP','FV','TH','OO') else .71
        if v=='rest':emphasis=0
        lead=.048 if v in ('MBP','OO') else .031
        joints=(k['start']-lead,k['end']-lead,v,emphasis)
        joins.append(joints)
    for i,(start,end,v,power) in enumerate(joins):
        a,b,v2,p2=joins[i+1] if i+1<len(joins) else (end,end+1,'rest',0)
        outgoing=min(.04,(end-start)*.42,(b-a)*.48)
        if t<start-.05: return {}
        if t<a+outgoing:
            blend=ramp(t,a-outgoing,a+outgoing)
            if i==0:power*=ramp(t,start-.05,start+.017)
            return combine((power*(1-blend),visemes.get(v,{})),(p2*blend,visemes.get(v2,{})))
    return {}

def track(t,nodes):
    for (a,x),(b,y) in zip(nodes,nodes[1:]):
        if t<=b:return mix(x,y,ramp(t,a,b))
    return nodes[-1][1]

def blink_at(t,*centers):
    return max(ramp(t,c-.094,c)*ramp(t,c+.134,c+.012) for c in centers)

def read(t):
    # The count pivots from concern to vigilance, then breaks into a relieved smile.
    concern=track(t,[(0,.25),(.25,.65),(1.2,.43),(1.65,.84),(2.5,.57),(3.16,.83),(3.9,.26),(5.7,.1),(6.1,0)])
    focus=track(t,[(0,0),(3.3,0),(4,.54),(5.4,.28),(5.91,.73),(7.7,.95),(8.05,0),(10.2,0),(11.3,.55),(13.5,.29)])
    surprise=track(t,[(0,0),(.09,.28),(.56,.05),(.8,0),(7.81,0),(8.22,.81),(8.83,.08),(9.46,.13),(10.2,0)])
    joy=track(t,[(0,0),(8.13,0),(8.52,.68),(9.11,.94),(10.41,.7),(11.3,.21),(12.48,.46),(13.5,.78)])
    mood=combine((concern,presets['concern']),(focus,presets['focus']),(surprise,presets['surprise']),(joy,presets['joy']))
    # Expression around the mouth is subtle during speech and strongest at punctuation.
    smile=joy*.68-concern*.48
    for name,val in mouth(smile=(smile,smile*.7)).items():mood[name]=val
    return combine((1,mood),(1,speech(t)))

def pose(id,u,seconds):
    """Sample by ID at normalized u and elapsed time in seconds."""
    t=seconds; theta=2*pi*u; swell=sin(pi*u)**2
    blink=0; gaze=0; down=0; p={}
    if id=='dialogue':
        p=read(t)
        gaze=track(t,[(0,-1),(.18,-.9),(.32,.23),(.72,.1),(.82,-.79),(1.5,-.87),(1.66,.08),
                      (2.53,.1),(2.68,.74),(3.33,.75),(3.47,0),(4.59,0),(4.71,-.25),(5.2,.08),
                      (5.62,.08),(5.75,-.67),(7.56,-.52),(7.69,.29),(8.1,.04),(9.37,.1),
                      (9.5,-.29),(9.93,-.33),(10.07,.06),(10.72,.1),(10.87,.78),(11.48,.76),(11.65,.1),(13.7,0)])
        down=track(t,[(0,.35),(.24,0),(.7,0),(.86,.67),(1.65,.13),(3.25,.04),(3.55,0),(5.58,0),(5.78,.74),
                      (7.5,.62),(7.73,-.22),(8.38,.05),(10.68,0),(11,-.33),(11.62,0)])
        blink=blink_at(t,.82,3.54,5.63,7.86,9.03,11.67,13.41)
    elif id.startswith(('sleep','death','dead','respawn')):
        blink=1
        if id.startswith('death'):blink=ramp(u,.39,.66)
        if id=='sleep_start':blink=ramp(u,.15,.57)
        if id=='sleep_end':blink=ramp(u,.57,.13)
        if id=='respawn':blink=ramp(u,.4,.18)
        p=combine((.35*blink,presets['concern']))
    elif id.startswith(('prone','knock','hit','getup','land_heavy','stun','idle_wounded')):
        v=.69+.13*sin(theta) if id.startswith(('prone','stun','idle_wounded','knockup_air')) else swell
        if id.endswith('_start'):v=ramp(u,0,.32)
        if id.endswith('_end') or id.startswith('getup'):v=1-ramp(u,.1,.76)
        p=combine((v,presets['pain']))
        down=.52*v
    elif id.startswith(('idle_relaxed','walk','greet','victory','defeat')):
        v=1 if id.startswith(('idle','walk')) else swell
        if id.startswith('idle'):
            blink=blink_at(u*3,1.52)
            gaze=.44*sin(theta)
        if id in ('greet','victory'):p=combine((v,presets['joy']))
        if id=='defeat':p=combine((v,presets['concern'])); down=.85*v
    else:
        if id.startswith(('melee','charge','sprint')):
            v=.8 if id in ('charge_hold','sprint_f') else swell
            p=combine((.64*v,presets['anger']),(.7*(1-v),presets['focus']))
        else:
            p=combine((.57,presets['focus']))
        if id=='idle_combat':blink=blink_at(u*3,1.95)
        if id.startswith(('reload','deploy','uplink','cast_ground')):down=.7*(1 if id=='uplink_loop' else swell)
        if id.startswith('aim'):
            gaze=.27 if id.endswith('left') else -.27 if id.endswith('right') else 0
            down=.31 if 'down' in id else -.31 if 'up' in id else 0
    for s,side in SIDES:
        p['eye'+side]=shift(rx=11*down,rz=14*gaze)
        follow=lids(side,down=down)
        for bone,target in lids(side,blink=1).items():
            value=p.get(bone,shift())[1][0]+follow[bone][1][0]
            p[bone]=shift(rx=mix(value,target[1][0],blink))
    return p

def lock(m,path,col,depth=.46,n=9,steps=4,axis=(0,-1,0)):
    """Tapered, elliptical ribbon. The broad face follows the scalp tangent."""
    from mathutils import Vector
    P=[Vector(p) for p in path]
    samples=[]
    for i in range(len(P)-1):
        a,b,c,d=P[max(i-1,0)],P[i],P[i+1],P[min(i+2,len(P)-1)]
        for j in range(steps):
            t=j/steps
            samples.append(b+.5*t*(c-a+t*(2*a-5*b+4*c-d+t*(3*(b-c)+d-a))))
    samples.append(P[-1])
    v=[];f=[];prev=None
    for i,p in enumerate(samples):
        tangent=(samples[min(len(samples)-1,i+1)].xyz-samples[max(0,i-1)].xyz).normalized()
        out=(p.xyz-Vector((0,0,143))).normalized()
        out=(out+Vector(axis)*.48).normalized()
        broad=tangent.cross(out).normalized()
        if prev is not None and broad.dot(prev)<0:broad.negate()
        prev=broad
        radial=broad.cross(tangent).normalized()
        for j in range(n):
            angle=2*pi*j/n
            q=p.xyz+max(.24,p.w)*(broad*sin(angle)+radial*depth*cos(angle))
            q.z=min(q.z,245.84)
            v.append(xyz(*q))
            if i:
                a=(i-1)*n+j;b=(i-1)*n+(j+1)%n
                f.append((a,b,b+n,a+n))
    f.extend([tuple(reversed(range(n))),tuple(range(len(v)-n,len(v)))])
    m.geo(v,f,col,'head')

def hair(m):
    m.mat='Fiber'
    # Tapered undercut follows the entire scalp, including the nape.
    N=46
    v=[];f=[];cols=[]
    for j in range(17):
        for i in range(N):
            a=2*pi*i/N
            line=176-13*abs(sin(a))-42*ramp(cos(a),.73,.19)-52*ramp(cos(a),0,-.66)-5*sin(a*2)
            z=mix(line,234,j/16)
            rx,fy,by,e=curve(PROFILE,z)
            r=4 if j else -1
            q=cos(a)
            x=(rx+r)*sin(a)
            y=(fy+by)/2-((by-fy)/2+r)*copysign(abs(q)**(2*e if q>0 else 1),q)
            v.append(xyz(x,y,z+ramp(j,7,17)*4))
            if j:
                p=(j-1)*N+i;s=(j-1)*N+(i+1)%N
                f.append((p,s,s+N,p+N))
                cols.append(('#212240' if i%2 else '#20213F') if j<9 else HAIR)
    f.append(tuple(range(len(v)-N,len(v))));cols.append(HAIR)
    m.geo(v,f,cols,'head')
    # Crown volume with a crest exactly 1.80 m above the ground.
    ell(m,(9,3,199),(70,83,47),HAIR,n=26,k=16)
    # Large swept groups flow back over the crown.
    for j in range(6):
        x=-51+20*j; edge=abs(j-2.5)/2.5
        lock(m,[(x-13,-51,170,7),(x-4,-67+21*edge,203-19*edge,19),
                (x+10,-12,237-28*edge,21),(x+18,51,218-31*edge,19),
                (x+13,94-19*edge,174-24*edge,15),(x-4,106-16*edge,122,10),(x-12,96-19*edge,78+22*edge,.5)],
             ['#242848','#2C3156',HAIR,'#26294F','#1D2543','#242847'][j],.38,8)
    # Chiseled underside of the side part.
    lock(m,[(-65,-42,158,4),(-72,-37,173,10),(-81,-11,181,9),(-84,24,164,9),(-67,66,119,1)],'#303257')
    lock(m,[(-62,-54,162,4),(-69,-39,188,12),(-76,3,196,16),(-74,47,181,14),(-47,92,134,1)],'#191935')
    # Fringe. Leading locks project forward and frame the left cheek.
    lock(m,[(-56,-55,175,4),(-37,-83,198,20),(11,-91,199,28),(57,-75,177,27),
            (81,-52,147,19),(86,-32,102,12),(74,-27,62,1)],'#222449',.61,11)
    lock(m,[(-42,-65,183,5),(-10,-94,210,21),(32,-83,224,22),(74,-41,201,23),
            (90,3,159,12),(87,26,95,1)],'#30345C',.54)
    lock(m,[(-52,-64,177,3),(-17,-98,168,12),(27,-105,162,20),(63,-88,137,19),
            (80,-67,99,10),(80,-60,60,1)],'#171735',.55,11)
    lock(m,[(-28,-87,175,1),(3,-109,157,8),(33,-109,148,7),(54,-101,133,.4)],'#272647',.38,7)
    lock(m,[(-54,-61,177,3),(-23,-102,182,14),(21,-110,181,18),(67,-83,157,21),
            (91,-52,115,13),(89,-31,75,1)],'#30335D',.59,11)
    lock(m,[(-36,-80,188,3),(-13,-97,205,12),(32,-91,208,16),(70,-73,188,17),
            (92,-37,166,10),(99,-8,140,.6)],'#1B203D',.57)
    # Turquoise dyed panel, ink roots and a light-reflecting edge.
    lock(m,[(-36,-104,184,.2),(-12,-116,186,7),(21,-121,187,10),(64,-100,169,11),
            (90,-74,143,9),(99,-57,113,4),(94,-37,91,.3)],'#058990',.51,9)
    lock(m,[(-27,-108,186,.25),(-10,-120.4,187,3),(23,-126.5,190,4),(59,-108,177,4),
            (86,-84,152,3),(98,-63,122,.3)],'#21D5CA',.44,7)
    lock(m,[(-29,-106,172,.2),(19,-123,171,1.3),(58,-104,157,1.6),(77,-82,134,.25)],'#65648A',.54,6)
    lock(m,[(-52,-68,179,.2),(-48,-81,167,2),(-30,-97,157,2.4),(-4,-102,151,.15)],'#27294A',.43,7)
    # Short sideburn and layered back point.
    lock(m,[(-57,-53,164,3),(-72,-46,147,8),(-76,-35,124,5),(-75,-35,98,.3)],HAIR,.54,8)
    for s,_ in SIDES:
        lock(m,[(s*75,36,148,2),(s*77,50,128,11),(s*65,65,87,9),(s*35,70,53,.4)],'#232746',.53,7)
    m.mat='Soft'

def augment(m):
    # Flexible temple trace and uplink dots on the right cheek.
    path=[(79,125),(74,115),(69,101),(65,92),(57,80),(45,75),(39,68)]
    pts=[]; weights=[]
    for x,z in path:
        y=(eyelid(-x,-5)[0] if x==65 else front(x,z))
        pts.append((-x-.8,y-.9,z))
        weights.append(limb(-x,z))
    m.mat='Trim'
    cord(m,pts,[2,2,2,2,1.8,1.5,1.3],'#312039',weights,7)
    cord(m,[(x-.4,y-1.6,z+.1) for x,y,z in pts[2:-1]],.72,'team',weights[2:-1],6)
    for i in (0,-1):
        p=pts[i]
        ell(m,p,(4,4,4),'#E3A244',weights[i],11,6)
        ell(m,(p[0]-1,p[1]-2,p[2]),(2.5,2.5,2.5),'team',weights[i],9,5)
    m.mat='Soft'
