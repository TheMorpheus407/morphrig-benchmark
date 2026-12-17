"""Motion score for the Operative. All locations are metres in character space,
angles are degrees. Normalised key times include the end of each take. Timing
specifies the number of 1/30 s intervals (one fewer than the baked sample count).
"""
from math import sin, cos, pi, tau, sqrt, radians

DIRECTION = dict(f=(0,-1), b=(0,1), l=(1,0), r=(-1,0), fl=(1,-1), fr=(-1,-1), bl=(1,1), br=(-1,1))
DIRECTION = {k:(x/sqrt(x*x+y*y),y/sqrt(x*x+y*y)) for k,(x,y) in DIRECTION.items()}

# The event list drives the marker track and the client. Integers at source
# prevent a marker moving between adjacent samples during export.
SCORE = dict(
    idle_relaxed=(114,), idle_combat=(84,), idle_wounded=(101,),
    start_f=(19,(9,'foot_R'),(18,'foot_L')), stop_f=(21,(4,'foot_L'),(13,'foot_R')),
    jump_start=(16,(11,'takeoff')), jump_air=(24,), jump_land=(19,(2,'foot_L'),(3,'foot_R')),
    fall=(24,), land_heavy=(30,(2,'foot_R'),(3,'foot_L'),(6,'brace')),
    blink_out=(12,(11,'teleport')), blink_in=(13,(2,'foot_L'),(5,'foot_R')),
    melee_1=(22,(4,'extend'),(8,'hit_open'),(12,'hit_close'),(15,'recovery')),
    melee_2=(24,(4,'extend'),(9,'hit_open'),(13,'hit_close'),(17,'recovery')),
    melee_3=(32,(6,'extend'),(13,'hit_open'),(17,'hit_close'),(23,'recovery')),
    ranged_fire=(12,(3,'muzzle'),(8,'recovery')),
    ranged_burst=(23,(3,'muzzle'),(9,'muzzle'),(15,'muzzle'),(19,'recovery')),
    reload=(65,(16,'handoff'),(26,'extract'),(44,'insert'),(49,'latch'),(55,'release')),
    cast_directional=(23,(10,'release'),(17,'recovery')), cast_ground=(30,(15,'release'),(22,'recovery')),
    cast_self=(26,(13,'release'),(19,'recovery')),
    channel_start=(17,(5,'channel_start'),(16,'channel_link')), channel_loop=(41,(20,'pulse')),
    channel_end=(18,(5,'release'),(12,'recovery')), channel_interrupt=(12,(1,'interrupt'),(8,'recovery')),
    charge_start=(23,(5,'charge_start'),(22,'charge_hold')), charge_hold=(32,(16,'pulse')),
    charge_release=(21,(7,'release'),(14,'recovery')), charge_cancel=(16,(3,'cancel'),(10,'recovery')),
    deploy=(54,(9,'attach'),(21,'unfold'),(34,'release'),(47,'recovery')),
    uplink_start=(23,(8,'uplink_start'),(22,'uplink_link')), uplink_loop=(52,(14,'confirm'),(33,'confirm')),
    uplink_end=(19,(4,'release'),(13,'recovery')), uplink_cancel=(16,(2,'cancel'),(10,'recovery')),
    stun_start=(17,(3,'stagger')), stun_loop=(57,), stun_end=(21,(10,'recovery')),
    knockback=(24,(5,'launch'),(13,'foot_R'),(18,'foot_L')),
    knockup_start=(14,(3,'launch')), knockup_air=(22,),
    knockdown_front=(32,(12,'brace'),(23,'impact')), knockdown_back=(33,(20,'impact')),
    prone_front=(70,), prone_back=(74,), getup_front=(61,(9,'brace'),(31,'foot_L'),(41,'foot_R'),(51,'recovery')),
    getup_back=(59,(13,'brace'),(26,'foot_R'),(37,'foot_L'),(48,'recovery')),
    sleep_start=(48,(21,'sink')), sleep_loop=(86,), sleep_end=(39,(16,'wake'),(31,'recovery')),
    death_back=(59,(4,'stagger'),(32,'impact'),(51,'settle')), death_front=(68,(6,'stagger'),(39,'impact'),(58,'settle')),
    respawn=(56,(7,'activate'),(25,'foot_L'),(27,'foot_R'),(46,'recovery')),
    greet=(66,(23,'wave')),victory=(85,(33,'salute')),defeat=(81,(35,'sigh')),
    dialogue=(412,(10,'wait'),(43,'warning'),(114,'relay'),(177,'three'),(196,'two'),(214,'one'),
              (245,'relief'),(275,'stable'),(327,'move_up'),(358,'hold')),
)

def timing(id):
    if id.startswith(('aim_','dead_')):
        return 0,[]
    if id.startswith(('walk_','run_','sprint_')):
        n={'walk':28,'run':18,'sprint':14}[id.split('_')[0]]
        return n,[(0.,'foot_L'),(.5,'foot_R')]
    if id.startswith(('turn_','pivot_')):
        first = 'L' if '_l' in id else 'R'
        second = 'R' if first=='L' else 'L'
        if id.startswith('turn_'):
            return 22,[(10/22,'foot_'+first),(18/22,'foot_'+second)]
        return 27,[(9/27,'foot_'+first),(17/27,'foot_'+second),(24/27,'foot_'+first)]
    if id.startswith('dash_'):
        return 16,[(2/16,'push'),(13/16,'foot_'+('L' if id[-1] in 'fl' else 'R')),(15/16,'recover')]
    if id.startswith('hit_'):
        return 13,[(2/13,'react'),(8/13,'recovery')]
    n,*markers=SCORE[id]
    return n,[(frame/n,name) for frame,name in markers]


# Scalar, vector and pose interpolation. Tangents through monotone key spans
# preserve C1 flow while keeping held contacts flat, even near overshoots.
def clamp(x):
    return min(1.,max(0.,x))
def ease(t,lo=0.,hi=1.):
    x=clamp((t-lo)/(hi-lo))
    return x*x*(3-2*x)
def pulse(t,lo,hi):
    return sin(pi*clamp((t-lo)/(hi-lo)))**2
def add(a,b):
    return tuple(i+j for i,j in zip(a,b))
def sub(a,b):
    return tuple(i-j for i,j in zip(a,b))
def mul(a,x):
    return tuple(i*x for i in a)
def lerp(a,b,t):
    return tuple(i+(j-i)*t for i,j in zip(a,b))
def turn(a,yaw):
    c=cos(radians(yaw))
    s=sin(radians(yaw))
    x,y,z=a
    return (c*x-s*y,c*y+s*x,z)
def rotate(v,e):
    a,b,c=map(radians,e)
    x,y,z=v
    y,z=y*cos(a)-z*sin(a),z*cos(a)+y*sin(a)
    x,z=x*cos(b)+z*sin(b),z*cos(b)-x*sin(b)
    return (x*cos(c)-y*sin(c),y*cos(c)+x*sin(c),z)

def tangent(a,b):
    return 2*a*b/(a+b) if a*b>1e-8 else 0
def curve(a,b,c,d,dt0,dt,dt1,u):
    if isinstance(b,(tuple,list)):
        return tuple(curve(i,j,k,l,dt0,dt,dt1,u) for i,j,k,l in zip(a,b,c,d))
    m=tangent((b-a)/dt0,(c-b)/dt)*dt
    n=tangent((c-b)/dt,(d-c)/dt1)*dt
    return b+(c-b)*u*u*(3-2*u)+m*u*(1-u)**2-n*u*u*(1-u)
def at(u,*keys):
    if u<=keys[0][0]:return dict(keys[0][1])
    if u>=keys[-1][0]:return dict(keys[-1][1])
    k=next(i for i in range(len(keys)-1) if keys[i+1][0]>=u)
    t0,A=keys[k-1] if k else (keys[k][0]-1.,keys[k][1])
    t1,B=keys[k]
    t2,C=keys[k+1]
    t3,D=keys[k+2] if k+2<len(keys) else (keys[k+1][0]+1.,keys[k+1][1])
    v=(u-t1)/(t2-t1)
    result={}
    for name in B.keys()|C.keys():
        b=B.get(name,C.get(name))
        c=C.get(name,b)
        result[name]=curve(A.get(name,b),b,c,D.get(name,c),t1-t0,t2-t1,t3-t2,v)
    return result

O=(0,0,0)
RELAX=(.16,.11,.15,.22,.33)
GRIP=(.68,.78,.85,.86,.92)
FIST=(.84,.93,.97,.98,.98)
POINT=(.74,.01,.81,.9,.95)
OPEN=(.08,.04,.05,.04,.03)

def curl(x):
    if isinstance(x,(tuple,list)):return x
    return (.8*x,x*.92,x,x,x)
def pose(base=None,*,h=None,p=None,s=None,c=None,n=None,a=None,
         L=None,R=None,eL=None,eR=None,rL=None,rR=None,gL=None,gR=None,wL=None,wR=None,
         l=None,r=None,kl=None,kr=None,al=None,ar=None,tl=None,tr=None,
         cl=None,cr=None,blade=None,root=None,cell=None,beacon=None):
    v={} if base is None else dict(base)
    values=(h,p,s,c,n,a,L,R,eL,eR,rL,rR,None if gL is None else curl(gL),None if gR is None else curl(gR),wL,wR,
            l,r,kl,kr,al,ar,tl,tr,cl,cr,blade,root,cell,beacon)
    for k,x in zip(_KEYS,values):
        if x is not None:v[k]=x
    return v
_KEYS='hip pelvis spine chest neck head hand.L hand.R elbow.L elbow.R rot.L rot.R curl.L curl.R spread.L spread.R foot.L foot.R knee.L knee.R ankle.L ankle.R toe.L toe.R clavicle.L clavicle.R blade root cell beacon'.split()

READY=pose(h=(0,.008,.9),p=(3,0,-8),s=(3,0,2),c=(2,0,13),n=(-4,0,-3),a=(-3,0,-4),
           L=(.245,-.273,1.112),R=(-.21,-.293,1.265),eL=(.53,.21,.9),eR=(-.56,.17,.93),
           rL=(-58,10,-16),rR=(-96,-14,24),gL=.27,gR=.51,wL=.06,wR=.04,
           l=(.166,-.089,.095),r=(-.154,.095,.095),kl=(.24,-.6,.46),kr=(-.26,-.55,.47),
           al=(0,0,7),ar=(0,0,-14),tl=O,tr=O,cl=O,cr=O,blade=0,root=O)
EASY=pose(READY,h=(.016,0,.945),p=(0,-2,-4),s=(1,0,0),c=(-1,3,7),n=(0,0,0),a=(0,-1,-3),
          L=(.291,-.059,.89),R=(-.283,-.111,.90),eL=(.45,.32,1.),eR=(-.4,.34,1.),
          rL=(-8,-3,-9),rR=(-17,4,8),gL=RELAX,gR=.23,
          l=(.127,-.036,.095),r=(-.127,.04,.095),kl=(.18,-.56,.48),kr=(-.2,-.55,.47),ar=(0,0,-8))

def torso(base,breath=0,shift=0,nod=0,look=0,tilt=0):
    # Breath expands up the axial chain, wrists follow with smaller amplitude.
    def offset(k,delta):return add(base[k],delta)
    return pose(base,h=offset('hip',(shift*.018,0,breath*.004)),
                p=offset('pelvis',(0,-shift*1.6,0)),s=offset('spine',(-.75*breath,.6*shift,1.7*shift)),
                c=offset('chest',(-1.3*breath,1.8*shift,-1.2*shift)),n=offset('neck',(.5*breath+nod*.38,0,look*.38)),
                a=offset('head',(nod*.62+breath*.8,tilt,look*.62)),
                L=offset('hand.L',(.011*shift,.004*breath,breath*.011)),R=offset('hand.R',(.009*shift,.006*breath,breath*.013)))

def idle(id,t):
    q=t*tau
    b=sin(q)+.19*sin(2*q-.27)
    f=sin(q-.85)
    if id=='idle_relaxed':
        return torso(EASY,b,f,1.8*sin(2*q)+3*pulse(t,.47,.72),10*pulse(t,.09,.46)-14*pulse(t,.51,.88),2*f)
    if id=='idle_combat':
        return torso(READY,b,1.35*f,-2*sin(q+.9),-6*pulse(t,.12,.43)+8*pulse(t,.5,.89),f)
    v=pose(READY,h=(-.047,.048,.844),p=(10,-6,9),s=(9,1,-9),c=(6,-6,-12),n=(-4,3,5),a=(-7,4,10),
        L=(-.008,-.199,1.071),R=(-.393,-.115,.842),rL=(-70,0,-76),rR=(-12,12,8),gL=.32,gR=.26,
        l=(.177,-.156,.095),r=(-.112,.062,.095),eL=(.47,.09,.93))
    return torso(v,.8*b-.7*pulse(t,.37,.53),f*.7,-2.8*b+10*pulse(t,.39,.61),-8*pulse(t,.51,.93),3*f)

def shoulder(v,s):
    # Same chain as the rig, in rest-space axes. Endpoint construction avoids
    # clipping a reach on a rolled / elevated shoulder.
    arm=rotate((s*.157,0,-.01),v['clavicle.'+('L' if s>0 else 'R')])
    cl=rotate(add((s*.045,0,.185),arm),v['chest'])
    chest=rotate(add((0,0,.195),cl),v['spine'])
    return add(v['hip'],rotate(add((0,0,.08),chest),v['pelvis']))

def arm_arc(v,s,upper,lower,lift=0):
    # Forward construction translated into pole and wrist handles.
    k='.L' if s==1 else '.R'
    a=shoulder(v,s)
    elbow=add(a,rotate((0,0,-sqrt(.080**2+.2995**2)),upper))
    hand=add(elbow,rotate((0,0,-sqrt(.040**2+.2569**2)),lower))
    v['elbow'+k]=add(elbow,mul(sub(elbow,lerp(a,hand,.54)),2.0))
    v['hand'+k]=hand
    v['rot'+k]=add(lower,(lift,0,0))

def reach_hips(v):
    # Never lengthen an IK chain to force the nominal authored hip height.
    h=list(v['hip'])
    for side,k in ((1,'.L'),(-1,'.R')):
        x,y,z=add(h,rotate((side*.1,0,0),v['pelvis']))
        ax,ay,az=v['foot'+k]
        limit=sqrt(max(.002,.866**2-(x-ax)**2-(y-ay)**2))
        h[2]-=max(0.,z-az-limit)
    v['hip']=tuple(h)
    return v

def sole(pitch,yaw=0):
    # Offset about ball of foot when lifting heel and about heel on strike.
    pivot=(0,-.12,-.055) if pitch>=0 else (0,.05,-.095)
    d=turn(sub(pivot,rotate(pivot,(pitch,0,0))),yaw)
    return d

def gait(id,u):
    kind,dir=id.split('_')
    x,y=DIRECTION[dir]
    idx=('walk','run','sprint').index(kind)
    stance=(.535,.298,.226)[idx]
    duration=(28,18,14)[idx]/30
    speed=(1.5,4.,6.5)[idx]
    length=speed*duration
    # The apex of the COM arc occurs over the support on a walk, in the
    # flight phase on a run. Phases of all directions share the same strike.
    ph=tau*u
    drive=cos(ph+.21)
    f=-y
    sway=cos(ph-.93)
    rise=(.5-.5*cos(2*ph)) if not idx else .5+.5*cos(2*ph+1.32)
    lean=(4,13,25)[idx]
    twist=(6,10,14)[idx]
    v=pose(READY,h=((.021,.014,.009)[idx]*sway-x*.008,.009*f,(.861,.814,.815)[idx]+(.064,.102,.127)[idx]*rise),
           p=(lean*f*.44,lean*x*.48+2*sway,-twist*drive*f),
           s=(lean*f*.32+2,lean*x*.33-2*sway,twist*drive*f*.97),
           c=(lean*f*.24+1,lean*x*.19-3*sway,twist*drive*f*1.14-5*x),
           n=(-lean*f*.54-1,-lean*x*.55,-twist*drive*f*.71+2*x),
           a=(-lean*f*.43,1.9*sway-lean*x*.43,-twist*drive*f*.38+3*x))
    for sign,side in ((1,'.L'),(-1,'.R')):
        t=(u+(0 if sign==1 else .5))%1.
        liftoff=clamp((t-stance)/(1.-stance))
        flight=sin(pi*liftoff)
        if t<stance:
            travel=(stance/2-t)*length
        else:
            # Cubic swing with equal ground velocities at toe-off & strike.
            travel=(stance/2-t+ease(liftoff))*length
        # The inside leg passes behind the lead leg on a side shuffle.
        ax=sign*(.103+.042*abs(x))+travel*x
        ay=sign*(.144*x*(1 if f>=0 else -1))+travel*y
        lift=(.084,.208,.339)[idx]*flight**1.55*(1.-(.18 if idx else .06)*abs(x))
        yaw=sign*(3+5*abs(x))+x*12
        if idx:
            pitch=7*f+(51,74)[idx-1]*f*pulse(t,stance*.45,.87)
            pitch+=7*abs(x)*flight
            pitch-=6*f*pulse(t,0,stance)
        else:
            pitch=f*(26*ease(t,.365,stance)-26*ease(t,stance,.84)-10*(1-ease(t,0,.14)+ease(t,.83,1)))
        pitch=max(-21,pitch)
        # Backward running folds the knee during recovery too.
        if idx and f<0: pitch=abs(f)*(7+32*pulse(t,.23,.7)-13*pulse(t,.71,.96))
        if idx and f>0: ay+=(.10,.17)[idx-1]*pulse(t,stance,.64)
        foot=add((ax,ay,.095+lift),sole(pitch,yaw))
        v['foot'+side]=foot
        v['ankle'+side]=(pitch,0,yaw)
        v['toe'+side]=(-min(29,max(0,pitch))*(1-flight),0,0)
        v['knee'+side]=(.175*sign+.12*x,-.59+.06*sign*x,.49+.22*flight)
        v['curl'+side]=curl((.18,.56,.47)[idx])
        v['spread'+side]=.05 if idx<2 else .13
        # Upper arm lags axial counter rotation by about 1/24 of a cycle.
        phase=sign*cos(ph-.24)
        swing=phase*(f if f else .52)
        upper=(25,45,63)[idx]*swing+(-1,5,7)[idx]
        lower=(26,44,55)[idx]*swing-(22,77,93)[idx]
        arc=(9,14,17)[idx]+abs(x)*17
        arm_arc(v,sign,(upper,-sign*arc,5*x),(lower,-sign*8,-sign*(4,12,16)[idx]+x*17),3)
    return reach_hips(v)

def launch(id,u):
    # Start joins the forward run immediately before a left strike.
    start=id=='start_f'
    forward=gait('run_f',0)
    coil=pose(READY,h=(.043,.061,.803),p=(9,3,-8),s=(7,0,6),c=(7,3,14),a=(-7,-2,-6),
              L=(.239,-.436,1.29),R=(-.302,.116,.984),rL=(-124,2,-14),rR=(-31,0,0))
    lunge=pose(coil,h=(.012,.003,.836),R=(-.31,.1,.924),L=(.21,-.477,1.31),
               r=(-.12,-.23,.095),l=(.132,.21,.172),al=(33,0,4),tl=(-22,0,0))
    drive=pose(READY,h=(-.019,0,.875),p=(10,0,3),s=(7,0,-4),c=(6,0,-11),a=(-9,0,7),
               L=(.34,-.063,.99),R=(-.271,-.343,1.14),l=(.104,.02,.37),r=(-.111,.05,.106),al=(33,0,3),ar=(6,0,-3))
    if start:return reach_hips(at(u,(0,READY),(.19,coil),(.47,lunge),(.74,drive),(1,forward)))
    brake=pose(READY,h=(.045,.049,.794),p=(-7,-2,-9),s=(3,0,7),c=(5,3,13),
               L=(.362,-.13,.77),R=(-.222,-.416,1.203),rL=(-48,1,-7),
               l=(.16,-.282,.095),r=(-.133,.235,.213),ar=(42,0,-6),tr=(-24,0,0))
    settle=pose(READY,h=(.038,.052,.843),s=(9,0,4),L=(.317,-.255,1.009),R=(-.264,-.295,1.134),
                l=(.167,-.188,.095),r=(-.154,.095,.095))
    return reach_hips(at(u,(0,forward),(.19,brake),(.57,settle),(.79,pose(READY,h=(0,0,.918),l=(.17,-.109,.117))),(1,READY)))

def turn_pose(id,u):
    flip=1 if '_l' in id else -1
    pivot=id.startswith('pivot')
    total=(180 if pivot else 90)*flip
    yaw=total*ease(u,.15,.85)
    wind=pulse(u,.02,.55)-.78*pulse(u,.48,1.)
    bend=pulse(u,0,1)
    v=pose(READY,h=(flip*(.047*wind-.016*bend),.047*bend,.9-(.108 if pivot else .058)*bend),
        p=(3+6*bend,flip*4*bend,-8+flip*10*wind),s=(3,0,2+flip*12*wind),c=(2,0,13+flip*15*wind),
        n=(-4,0,-3+flip*12*wind),a=(-3,flip*4*wind,-4+flip*12*wind),
        L=(.245+flip*.125*wind,-.273+flip*.1*wind,1.112-.1*bend),R=(-.21+flip*.09*wind,-.293-flip*.1*wind,1.265-.1*bend))
    for s,k in ((1,'.L'),(-1,'.R')):
        first=s==flip
        if pivot:
            windows=[(.048,.34,.36),(.55,.89,.64)] if first else [(.25,.63,1.)]
        else:
            windows=[(.05,.46,1.)] if first else [(.37,.82,1.)]
        progress=sum(ease(u,t0,t1)*portion for t0,t1,portion in windows)
        lift=sum(pulse(u,t0,t1) for t0,t1,_ in windows)
        delta=total*progress-yaw
        v['foot'+k]=add(turn(READY['foot'+k],delta),(s*.058*lift,-.041*lift,.105*lift))
        v['ankle'+k]=(11*lift,0,READY['ankle'+k][2]+delta)
        v['knee'+k]=turn(READY['knee'+k],delta*.36)
    return reach_hips(v)

def dash(id,u):
    x,y=DIRECTION[id[-1]]
    dist=2*ease(u,.10,.863)
    push=pulse(u,0,.56)
    brake=pulse(u,.54,1.)
    wind=pulse(u,.054,.966)
    att=push-.79*brake
    v=pose(READY,h=(x*.062*att,.029+y*.047*att,.90-.115*push-.141*brake-.027*wind),
        p=(3-14*y*att,14*x*att,-8+15*x*wind),s=(3-10*y*att,10*x*att,2-5*x*wind),c=(2-8*y*att,8*x*att,13-18*x*wind),
        n=(-4+9*y*att,-11*x*att,-3+5*x*wind),a=(-3+10*y*att,-10*x*att,-4+3*x*wind),root=(x*dist,y*dist,0))
    for s,k in ((1,'.L'),(-1,'.R')):
        lead=(s==1)==(id[-1] in 'fl')
        shift=(.286 if lead else -.272)*wind
        lift=(.126 if lead else .085)*pulse(u,.08 if lead else .19,.805 if lead else .937)
        v['foot'+k]=add(v['foot'+k],(shift*x,shift*y,lift))
        v['ankle'+k]=add(v['ankle'+k],((6 if lead else 28)*wind,0,10*x*wind))
        v['hand'+k]=add(v['hand'+k],(-x*.123*wind+s*.079*wind,-y*.109*wind,(-.138 if lead else .016)*wind))
        v['rot'+k]=add(v['rot'+k],((65 if lead else 28)*wind,-12*x*wind,0))
    return reach_hips(v)

SQUAT=pose(READY,h=(.012,.154,.53),p=(16,2,-6),s=(20,-1,4),c=(16,-6,9),n=(-13,0,0),a=(-9,0,-6),
    L=(.382,-.369,.531),R=(-.349,-.25,.592),rL=(-35,1,1),rR=(-38,-9,10),
    eL=(.51,.132,.57),eR=(-.58,.093,.65),kl=(.335,-.48,.33),kr=(-.347,-.395,.35))
BRACE=pose(SQUAT,h=(.059,.133,.389),p=(24,4,-5),s=(29,-2,3),c=(29,4,-2),n=(-16,0,0),a=(-12,0,-7),
    L=(.414,-.276,.053),R=(-.453,.036,.622),rL=(-88,-88,15),rR=(21,0,-4),eL=(.55,.14,.38),
    gL=OPEN,wL=.39,kl=(.241,-.49,.288),kr=(-.39,-.377,.327))

def airborne(id,u):
    phase=tau*u
    breath=sin(phase)
    if id=='jump_air':
        return pose(READY,h=(.013,0,.941+.015*breath),p=(8,0,-12),s=(7,2,4),c=(4,0,19),n=(-8,0,-7),a=(-8+4*breath,0,-4),
            L=(.453,-.179,1.091+.035*breath),R=(-.223,-.408,1.527+.029*cos(phase)),rL=(-14,0,-4),rR=(-123,0,23),
            l=(.143,-.138,.444+.036*cos(phase)),r=(-.154,.349,.324-.034*breath),al=(17+7*breath,0,9),ar=(47,0,-5),kl=(.23,-.723,.634))
    if id=='fall':
        return pose(READY,h=(0,0,.977+.012*breath),p=(-6,0,7),s=(12,3,-7),c=(-9,4,-7),n=(12,0,6),a=(21+5*breath,3,7),
            L=(.639,-.11,1.684+.053*breath),R=(-.666,-.05,1.525-.063*breath),rL=(-130,-23,76),rR=(-111,20,-68),
            eL=(.57,.18,1.24),eR=(-.56,.16,1.27),wL=.79,wR=.67,gL=OPEN,gR=.17,
            l=(.225,.266,.287+.074*breath),r=(-.257,-.169,.239-.038*breath),al=(38,2,13),ar=(19,0,-9))
    return pose(READY,h=(-.025,.032,.978+.012*breath),p=(-18,-4,15),s=(-8,-3,-9),c=(-6,6,-14),n=(-4,0,9),a=(-6+7*breath,-9,5),
        L=(.502,-.187,1.311+.065*breath),R=(-.478,-.23,1.237-.041*breath),rL=(-63,-5,28),rR=(-77,4,-14),
        eL=(.612,.42,1.12),eR=(-.663,.38,1.04),wL=.37,wR=.22,gL=.39,gR=.53,
        l=(.205,-.271,.276+.033*cos(phase)),r=(-.152,-.199,.186+.037*breath),al=(38,0,16),ar=(37,0,-11))

def jump(id,u):
    apex=airborne('jump_air',0)
    compress=pose(SQUAT,h=(0,.137,.667),p=(13,-2,-3),s=(15,2,-4),c=(9,1,6),L=(.337,.251,.836),
           R=(-.369,.222,.826),rL=(17,-4,7),rR=(21,4,0),eR=(-.39,.31,1),eL=(.391,.29,1.02))
    takeoff=pose(READY,h=(0,-.045,1.031),p=(3,0,-8),s=(0,0,5),c=(-8,1,12),n=(-5,0,-4),a=(-2,0,-6),
        l=(.155,-.079,.176),r=(-.153,.104,.206),al=(33,0,4),ar=(47,0,-8),tl=(-23,0,0),tr=(-24,0,0),
        L=(.316,-.42,1.548),R=(-.209,-.344,1.764),rL=(-121,0,-24),rR=(-144,0,7))
    if id=='jump_start':
        return reach_hips(at(u,(0,READY),(.41,compress),(.688,takeoff),(1,apex)))
    if id=='knockup_start':
        stagger=pose(READY,h=(.015,.057,.784),p=(16,-3,6),s=(11,4,1),c=(2,0,-5),L=(.406,.067,.932),
                     R=(-.363,-.113,.906),gL=.19,gR=.32)
        return at(u,(0,READY),(.18,stagger),(.54,pose(takeoff,h=(-.064,.097,1.013),p=(-12,-6,7),s=(-13,3,0),c=(-9,0,-12),
                   l=(.163,-.061,.193),L=(.467,.075,1.086),R=(-.439,-.161,1.14),rL=(-22,-6,0),rR=(-62,-1,-17))),(1,airborne('knockup_air',0)))
    touch=pose(READY,h=(0,-.007,.945),L=(.491,-.161,1.353),R=(-.44,-.16,1.349),rR=(-86,-3,-28),
               l=(.166,-.089,.117),r=(-.154,.095,.123),al=(10,0,7),ar=(14,0,-14))
    if id=='jump_land':
        damp=pose(READY,h=(-.038,.106,.699),p=(12,-3,-6),s=(12,0,1),c=(11,0,7),n=(-8,0,0),a=(-6,0,-6),
            L=(.402,-.161,.695),R=(-.45,-.065,.72),rL=(-20,-3,5),rR=(-18,5,4))
        return reach_hips(at(u,(0,pose(touch,l=(.159,-.103,.179),r=(-.148,.109,.213))),(.12,touch),(.34,damp),(.8,pose(READY,h=(0,0,.92))),(1,READY)))
    return reach_hips(at(u,(0,pose(touch,l=(.165,-.112,.193),r=(-.154,.096,.164))),(.08,touch),(.24,BRACE),(.36,pose(BRACE,a=(-9,0,-6))),
                         (.60,SQUAT),(.89,pose(READY,h=(-.015,.021,.911))),(1,READY)))

def blink(id,u):
    coil=pose(READY,h=(.031,.076,.697),p=(13,5,-12),s=(14,0,3),c=(8,0,16),n=(-2,0,-3),a=(-8,-2,-6),
              L=(-.048,-.305,1.103),R=(.035,-.352,.932),rL=(-84,1,-61),rR=(-83,-1,67),gL=FIST,gR=FIST)
    phase=pose(READY,h=(0,-.072,.924),p=(7,-2,-6),s=(10,0,8),c=(3,0,12),n=(-9,0,-4),a=(-8,0,-5),
             L=(.507,.093,1.17),R=(-.423,.151,.981),rL=(4,-9,7),rR=(14,3,-7),wL=.41,gL=OPEN,gR=RELAX,
             l=(.151,-.099,.151),r=(-.146,.146,.221),ar=(46,0,-10),al=(24,0,7))
    if id=='blink_out':return reach_hips(at(u,(0,READY),(.53,coil),(1,phase)))
    arrival=pose(SQUAT,h=(.057,.042,.724),p=(9,5,6),s=(8,3,-3),c=(6,0,-16),L=(.491,-.147,.937),R=(-.485,-.36,1.106),
                 gL=.09,gR=.23,rR=(-75,-7,-13))
    return reach_hips(at(u,(0,phase),(.22,pose(arrival,r=(-.161,.153,.177),ar=(31,0,-11))),(.39,arrival),(.83,pose(READY,h=(0,.019,.92))),(1,READY)))

def aim(yaw=0,pitch=0):
    # Right arm is a hinged two-link construction. The forearm's distal
    # axis is parallel to the calibrated view vector at every grid sample.
    v=pose(READY,s=(-1-pitch*.19,0,5+yaw*.38),c=(-2-pitch*.24,0,8+yaw*.46),
        n=(-pitch*.25,-2,-2+yaw*.10),a=(-pitch*.32,1,-3+yaw*.06),
        cr=(0,7,-9-yaw*.06),gR=.8,rR=(-90-pitch,0,yaw),
        L=turn((.211,-.301,1.166),yaw*.62),rL=(-76,4,-14+yaw*.67),gL=.42)
    arm_arc(v,-1,(-76-pitch,5,yaw-5),(-90-pitch,0,yaw))
    return v

def fire(id,u):
    v=aim()
    events=timing(id)[1]
    knock=sum(pulse(u,t-.022,t+.2) for t,k in events if k=='muzzle')
    settle=sum(pulse(u,t+.105,t+.245) for t,k in events if k=='muzzle')
    tension=ease(u,0,.135)*(1-ease(u,.78,1.))
    v['chest']=add(v['chest'],(-2.7*knock,1.1*knock,-3*knock))
    v['head']=add(v['head'],(2.6*knock,0,1.7*knock))
    v['hand.R']=add(v['hand.R'],(-.014*knock,.072*knock,.053*knock-.009*settle))
    v['rot.R']=add(v['rot.R'],(-6*knock+2*settle,1.2*knock,-1*knock))
    v['hand.L']=add(v['hand.L'],(.042*tension,.024*knock,-.022*knock))
    v['curl.R']=curl(.8+.13*tension)
    return v

def melee(id,u):
    coil=pose(READY,h=(-.074,.095,.798),p=(6,-6,-19),s=(7,1,-11),c=(3,-7,-17),n=(-8,2,24),a=(-4,4,19),
           L=(.158,-.421,1.17),R=(-.452,.064,1.579),rL=(-79,2,-24),rR=(-132,32,-21),eR=(-.731,.39,1.235),gR=FIST,gL=.48,blade=1)
    diagonal=pose(READY,h=(.025,-.009,.832),p=(10,2,6),s=(4,0,1),c=(4,-4,8),n=(-7,0,-8),a=(-6,3,-6),
           L=(.389,.03,1.07),R=(-.092,-.637,1.284),eR=(-.448,-.512,1.322),rR=(-87,-4,31),gR=FIST,blade=1)
    cross=pose(READY,h=(.058,-.078,.79),p=(9,6,16),s=(8,-2,15),c=(7,5,24),n=(-8,-4,-27),a=(-5,-6,-24),
           L=(.354,.144,.936),R=(.334,-.472,.911),rL=(-11,-8,2),rR=(-56,-3,67),eR=(-.316,-.622,1.16),gR=FIST,gL=RELAX,blade=1)
    if id=='melee_1':
        v=at(u,(0,READY),(.25,coil),(.445,diagonal),(.61,cross),(.714,pose(cross,a=(-6,-4,-21),R=(.351,-.411,.912))),(1,READY))
    elif id=='melee_2':
        prep=pose(cross,h=(.072,.017,.771),R=(.156,-.394,.976),rR=(-67,0,83),eR=(-.351,-.511,.94),gL=.66)
        arc=pose(diagonal,h=(-.019,.029,.854),R=(-.132,-.616,1.273),rR=(-108,4,-16),eR=(-.039,-.452,1.02),gL=FIST)
        sweep=pose(coil,h=(-.066,.015,.887),p=(2,-4,-11),s=(-1,0,-12),c=(-6,-3,-16),
                   R=(-.638,-.044,1.542),eR=(-.345,.237,1.177),rR=(-114,18,-79),L=(.104,-.309,1.334),rL=(-99,0,-34))
        v=at(u,(0,READY),(.254,prep),(.453,arc),(.611,sweep),(.764,pose(sweep,R=(-.5,.105,1.319),rR=(-88,11,-52))),(1,READY))
    else:
        draw=pose(coil,h=(-.047,.062,.741),p=(15,-4,-12),s=(9,0,-13),c=(4,3,-12),R=(-.318,.086,.995),rR=(-28,6,-3),L=(.223,-.361,1.022))
        high=pose(READY,h=(-.013,.035,.92),p=(-4,0,-6),s=(-1,0,-9),c=(-7,5,5),n=(2,0,3),a=(5,0,8),
                  R=(-.213,-.089,1.913),eR=(-.597,-.213,1.717),cr=(0,18,0),rR=(-152,1,19),gR=FIST,
                  L=(.233,-.409,1.557),rL=(-119,1,-13),blade=1)
        chop=pose(diagonal,h=(.024,-.036,.842),R=(-.12,-.688,1.388),eR=(-.476,-.429,1.445),rR=(-109,3,13))
        low=pose(SQUAT,h=(.029,.021,.583),p=(18,2,12),s=(18,-3,12),c=(15,4,13),n=(-18,0,-22),a=(-9,0,-7),
                 L=(.464,.109,.827),R=(.018,-.607,.414),rR=(-35,-11,24),rL=(11,-6,-2),gR=FIST,eR=(-.27,-.63,.592),blade=1)
        v=at(u,(0,READY),(.161,draw),(.352,high),(.451,chop),(.571,low),(.694,pose(low,h=(.03,.026,.594))),(1,READY))
    v['blade']=ease(u,.094,.24)*(1-ease(u,.745,.91))
    return reach_hips(v)

# Contact constraints use the same local palm offset throughout the grasp.
# Matched entry and exit offsets avoid an attachment pop on the switch frame.
GRIP_CENTER=(-.048,0,-.091)

def reload_cell(u):
    import rig
    t=65*u
    hold=pose(READY,h=(-.008,.016,.877),p=(3,0,9),s=(6,3,7),c=(7,-2,7),n=(9,1,-17),a=(11,-1,-13),
              R=(.003,-.422,1.215),rR=(-90,90,90),eR=(-.538,-.598,1.171),gR=.47,
              L=(.083,-.368,1.364),rL=(-90,-90,-90),eL=(.539,-.169,1.118),gL=.15,wL=.17)
    lift=pose(hold,L=(.248,-.294,1.39),eL=(.541,.046,1.123),rL=(-106,-45,-29),wL=.32,
              R=(-.091,-.321,1.193),rR=(-83,45,57),eR=(-.56,-.30,1.045))
    v=at(t,(0,READY),(8,lift),(14,hold),(53,hold),(59,lift),(65,READY))
    v['twist.R']=-164*ease(t,1,14)*(1-ease(t,53,64))
    if 8<t<59:
        center=tuple(rig.cell_center(v))
        pull=ease(t,18,29)*(1-ease(t,35,44))
        # Unseat along the socket normal before crossing to the other side.
        drag=ease(t,23,32)*(1-ease(t,32,40))
        point=add(center,(.194*drag,-.029*pull+.132*drag,.145*pull+.042*drag))
        v['cell']=point
        v['head']=add(v['head'],(-12*pull,1.5*pull,19*drag))
        lock=ease(t,8,16)*(1-ease(t,53,59))
        grip=ease(t,14,18)*(1-ease(t,48,54))
        v['hand.L']=lerp(v['hand.L'],sub(point,rotate(GRIP_CENTER,v['rot.L'])),lock)
        v['curl.L']=lerp(v['curl.L'],(.58,.68,.74,.71,.67),grip)
        v['spread.L']=.18-.13*grip
    return v

def deploy(u):
    t=54*u
    gather=pose(READY,h=(-.016,.031,.883),p=(5,0,-8),s=(6,0,6),c=(3,-3,9),n=(9,0,4),a=(8,-4,11),
                L=(.276,.004,1.038),rL=O,gL=.07,eL=(.538,.227,1.071))
    unfold=pose(READY,h=(-.011,.092,.732),p=(10,1,-12),s=(15,3,3),c=(6,1,5),n=(2,0,7),a=(8,-2,13),
                L=(.408,-.275,1.095),rL=(-88,-65,-6),gL=.62,eL=(.594,.065,.97),R=(-.362,-.141,1.103))
    floor=pose(BRACE,L=(.403,-.346,.093),rL=(-90,-90,0),eL=(.551,.023,.386),gL=.61,wL=.11)
    retreat=pose(SQUAT,h=(.023,.139,.55),L=(.429,-.248,.444),rL=(-57,-39,8),gL=.09,wL=.39,R=(-.415,-.071,.688))
    v=at(t,(0,READY),(8,gather),(11,gather),(21,unfold),(32,floor),(36,floor),(44,retreat),(54,READY))
    parked=add(v['hip'],rotate((.19,0,.01),v['pelvis']))
    goal=add(floor['hand.L'],rotate(GRIP_CENTER,floor['rot.L']))
    target=at(t,(0,{'b':parked}),(11,{'b':parked}),(16,{'b':(.365,-.128,1.039)}),
        (21,{'b':(.401,-.37,1.063)}),(26,{'b':(.457,-.499,.704)}),(33,{'b':goal}))['b']
    grasp=ease(t,3,9)*(1-ease(t,35,42))
    v['hand.L']=lerp(v['hand.L'],sub(target,rotate(GRIP_CENTER,v['rot.L'])),grasp)
    grip=ease(t,7,10)*(1-ease(t,32,35))
    v['curl.L']=lerp(v['curl.L'],(.59,.62,.68,.73,.68),grip)
    if 32<t<42:v['curl.L']=lerp(v['curl.L'],RELAX,ease(t,32,35))
    v['beacon']=target
    v['beacon_rot']=lerp(v['pelvis'],O,ease(t,9,21))
    return v

def cast(id,u):
    if id=='cast_directional':
        v=aim()
        pull=pose(v,s=(2,3,-4),c=(4,-4,-17),n=(-4,1,12),a=(-4,2,13),R=(-.415,-.102,1.367),
                  L=(.067,-.326,1.37),rR=(-119,11,-26),gR=FIST)
        push=pose(v,s=(3,0,7),c=(-1,0,15),n=(-3,0,-6),a=(-2,0,-8),gR=OPEN,wR=.64,
                  L=(.375,.024,1.119),rL=(-33,2,-4),gL=.22)
        arm_arc(push,-1,(-86,0,1),(-92,0,0))
        return at(u,(0,v),(.236,pull),(.445,push),(.592,pose(push,rR=(-103,4,0),wR=.79)),(1,v))
    if id=='cast_ground':
        scan=pose(READY,h=(.014,.042,.822),p=(5,4,-4),s=(4,0,7),c=(4,-6,9),n=(8,0,-11),a=(14,0,-4),
                  L=(.345,-.197,1.214),R=(-.361,-.22,1.531),rR=(-139,4,-11),gR=.47)
        mark=pose(SQUAT,h=(.046,.059,.645),p=(14,2,6),s=(10,3,8),c=(11,2,14),n=(-1,0,-17),a=(8,2,-14),
                  R=(-.067,-.592,.621),rR=(-42,0,17),gR=POINT,L=(.436,.052,.858),rL=(-21,-5,-4))
        return at(u,(0,READY),(.275,scan),(.506,mark),(.648,pose(mark,R=(-.055,-.594,.659),gR=.09,wR=.72)),(1,READY))
    cross=pose(READY,h=(.031,.066,.796),p=(6,-2,-6),s=(9,0,3),c=(6,0,8),n=(2,0,-3),a=(6,0,-4),
               L=(-.052,-.261,1.25),R=(.073,-.303,1.112),rL=(-117,-8,-76),rR=(-104,0,74),gL=FIST,gR=FIST)
    shine=pose(READY,h=(-.006,0,.937),p=(-2,0,-2),s=(-5,0,1),c=(-6,0,0),n=(1,3,0),a=(3,0,1),
               L=(.666,-.173,1.473),R=(-.679,-.154,1.424),rL=(-103,-32,65),rR=(-103,34,-63),
               gL=OPEN,gR=OPEN,wL=.72,wR=.67)
    return reach_hips(at(u,(0,READY),(.279,cross),(.52,shine),(.673,pose(shine,L=(.641,-.098,1.522),R=(-.616,-.091,1.51))),(1,READY)))

CHANNEL=pose(READY,h=(.031,.012,.863),p=(7,1,1),s=(1,1,7),c=(-1,-2,11),n=(-2,0,-8),a=(-4,0,-10),
             L=(-.021,-.384,1.232),R=(-.102,-.64,1.313),rL=(-102,-16,-53),rR=(-94,0,5),gL=.37,gR=.13,wR=.34,
             eL=(.444,-.056,1.00),eR=(-.428,-.48,1.11))
CHARGE=pose(READY,h=(-.055,.046,.809),p=(8,-3,-9),s=(7,0,-11),c=(2,-3,-16),n=(-7,2,14),a=(-5,1,19),
            L=(-.041,-.396,1.173),R=(-.382,-.169,1.074),rL=(-81,-18,-49),rR=(-93,-7,37),
            gL=.32,gR=.31,wL=.48,wR=.44,eL=(.323,-.236,.865),eR=(-.61,.156,.923))
UPLINK=pose(READY,h=(.012,.011,.907),p=(2,-1,-5),s=(4,3,7),c=(0,0,9),n=(13,0,-7),a=(12,-3,-7),
            L=(.088,-.307,1.398),R=(.022,-.367,1.235),rL=(-39,-17,-46),rR=(-91,63,78),gL=POINT,gR=.34,
            eL=(.44,-.037,1.132),eR=(-.57,-.49,1.16))
UPLINK['twist.R']=-152

def sustain(id,u):
    action,part=id.split('_')
    v=dict(dict(channel=CHANNEL,charge=CHARGE,uplink=UPLINK)[action])
    if part in ('loop','hold'):
        b=sin(tau*u)
        c=sin(tau*u*2)
        if action=='channel':
            v=torso(v,b,.25*b,.8*c,.55*b)
            v['hand.R']=add(v['hand.R'],(.005*c,.012*b,-.009*b))
            v['curl.R']=curl(.13+.07*b)
        if action=='charge':
            v=torso(v,.89*b,.37*c,1.7*b,-1.15*c)
            v['hand.L']=add(v['hand.L'],(-.015*b,.012*c,.012*b))
            v['hand.R']=add(v['hand.R'],(.028*b,.011*c,-.022*b))
            v['curl.L']=curl(.32+.116*b)
            v['curl.R']=curl(.31+.147*b)
        if action=='uplink':
            tap=pulse(u,.108,.423)+pulse(u,.502,.782)
            v=torso(v,.54*b,.21*b,3*tap,-3*b,1.7*c)
            v['hand.L']=add(v['hand.L'],(-.031*tap+.034*b,-.021*tap,-.038*tap))
            v['rot.L']=add(v['rot.L'],(14*tap,0,6*b))
        return v
    if part=='start':
        prepare=pose(READY,h=(-.016,.034,.839),p=(4,0,-13),s=(8,-2,4),c=(3,0,1),a=(2,3,6),
                     L=(.117,-.344,1.225),R=(-.32,-.15,1.161),gL=.47,gR=FIST)
        if action=='charge':prepare=pose(prepare,h=(.044,.023,.867),c=(6,0,21),L=(.276,-.318,1.334),R=(-.184,-.447,1.233),gR=OPEN)
        if action=='uplink':prepare=pose(READY,n=(7,0,0),a=(9,0,-4),L=(.222,-.248,1.286),R=(-.116,-.329,1.192),rR=(-87,38,53),gL=POINT)
        out=at(u,(0,READY),(.384,prepare),(1,v))
        if action=='uplink':out['twist.R']=-152*ease(u,.07,1.)
        return out
    if part in ('cancel','interrupt'):
        if action=='charge':
            collapse=pose(v,h=(-.022,.032,.799),R=(-.198,-.283,1.115),L=(-.032,-.309,1.17),gL=FIST,gR=FIST,wL=.05,wR=.04)
        elif action=='uplink':
            collapse=pose(READY,h=(.015,.042,.809),p=(9,3,-11),n=(4,0,4),a=(4,-5,9),R=(-.091,-.261,1.053),
                          L=(.324,-.319,1.337),rL=(-114,-11,-6),rR=(-78,43,46),gL=.31,wL=.52)
        else:
            collapse=pose(READY,h=(-.055,.093,.818),p=(-4,-4,-9),s=(-7,0,-8),c=(-7,0,-4),n=(0,2,11),a=(1,3,12),
                          L=(.281,-.412,1.38),R=(-.417,-.213,1.463),rL=(-104,-14,9),rR=(-112,17,-24),wL=.63,gL=.13,gR=.19)
        out=at(u,(0,v),(.314,collapse),(1,READY))
        if action=='uplink':out['twist.R']=-152*(1-ease(u,0,.74))
        return out
    if action=='charge':
        hit=pose(CHANNEL,h=(.057,-.045,.847),p=(7,3,9),s=(4,1,9),c=(2,-2,17),n=(-7,0,-18),a=(-6,0,-16),
            R=(.002,-.742,1.279),L=(.396,.065,1.000),rL=(-11,-8,3),gR=OPEN,wR=.81)
        return at(u,(0,v),(.341,hit),(.512,pose(hit,R=(.032,-.719,1.328),rR=(-99,0,7))),(1,READY))
    if action=='channel':
        fold=pose(v,h=(.011,.026,.866),s=(1,0,4),c=(-4,0,7),R=(-.171,-.514,1.38),L=(.022,-.339,1.274),gR=FIST,wR=.04,rR=(-112,0,13))
        return at(u,(0,v),(.31,fold),(1,READY))
    done=pose(v,n=(-2,0,-3),a=(-7,0,1),L=(.329,-.318,1.561),rL=(-124,1,6),gL=FIST,R=(-.043,-.283,1.152),rR=(-97,38,66))
    out=at(u,(0,v),(.41,done),(1,READY))
    out['twist.R']=-152*(1-ease(u,.13,.98))
    return out

def hit(id,u):
    x,y=DIRECTION[id[-1]]
    # Entry and exit are the exact same keyed upper-body reference.
    # No hip or lower limb channels are added to the locomotion layer.
    shock=pulse(u,0,.378)+.6*pulse(u,.11,.67)-.19*pulse(u,.491,1.)
    lag=pulse(u,.082,.577)-.24*pulse(u,.44,.974)
    v=dict(READY)
    v['spine']=add(v['spine'],(5*y*shock,-5*x*shock,3*x*shock))
    v['chest']=add(v['chest'],(9*y*shock,-9*x*shock,(-4*y+7*x)*shock))
    v['neck']=add(v['neck'],(6*y*lag,-4*x*lag,-5*x*lag))
    v['head']=add(v['head'],(7*y*lag,-7*x*lag,(5*y-6*x)*lag))
    for k,s in (('.L',1),('.R',-1)):
        v['hand'+k]=add(v['hand'+k],((-.161*x+.043*s)*lag,(-.108*y-.035)*lag,.042*s*shock))
    return v

def knocked_back(u):
    v=pose(READY,h=(-.026,.117,.834),p=(-7,-6,-2),s=(-8,0,4),c=(-9,0,8),n=(3,0,-4),a=(-4,2,-6),
           L=(.373,-.201,1.257),R=(-.372,-.184,1.475),gL=.13,gR=.17,rR=(-121,0,-6),wR=.53)
    skid=pose(v,h=(-.01,.087,.887),l=(.148,-.202,.146),r=(-.207,.286,.201),al=(-10,0,15),ar=(24,0,-13))
    catch=pose(READY,h=(-.064,.142,.713),p=(9,-5,4),s=(9,1,7),c=(7,1,5),n=(-3,0,-8),a=(-4,0,-6),
               l=(.128,-.021,.18),r=(-.224,.232,.095),L=(.399,-.221,.946),R=(-.471,-.018,.908))
    return reach_hips(at(u,(0,READY),(.19,v),(.36,skid),(.54,catch),(.75,pose(READY,h=(-.026,.06,.794))),(1,READY)))

STUN=pose(READY,h=(-.032,.073,.787),p=(9,-4,4),s=(9,-3,6),c=(8,0,-11),n=(7,1,9),a=(11,-8,2),
          L=(.268,-.434,1.304),R=(-.426,-.109,.833),rL=(-125,-3,-5),rR=(-21,5,0),eL=(.486,-.092,.948),gL=.31,gR=.26,wL=.39)
SLEEP=pose(SQUAT,h=(-.017,.204,.474),p=(13,-2,0),s=(9,-6,-8),c=(7,-4,-11),n=(19,1,8),a=(16,9,7),
           L=(.019,-.176,.72),R=(-.136,-.135,.613),rL=(-79,4,-66),rR=(-49,-3,58),gL=.19,gR=.16,
           l=(.17,-.05,.095),r=(-.198,.362,.207),ar=(71,0,-15),tr=(-33,0,0),kl=(.199,-.519,.413),kr=(-.26,-.286,.011))

def disable(id,u):
    which,part=id.split('_')
    stun=which=='stun'
    v=STUN if stun else SLEEP
    if part=='loop':
        b=sin(tau*u)
        lag=sin(tau*u*2)
        if stun:
            v=torso(v,b,1.45*b,6*lag,13*b,7*b)
            v['hand.L']=add(v['hand.L'],(.067*b,-.031*lag,.033*lag))
            v['hand.R']=add(v['hand.R'],(.048*b,-.053*b,-.027*lag))
            return v
        v=torso(v,.69*b,.092*b,1.9*b,1.4*lag,.48*b)
        return v
    if stun:
        shock=pose(READY,h=(-.024,.049,.836),p=(-7,-4,-1),s=(-10,0,4),c=(-8,-5,9),n=(1,3,-7),a=(-5,4,-8),
               L=(.457,-.202,1.354),R=(-.439,-.287,1.204),wL=.69,wR=.56,gL=.07,gR=.12)
        clear=pose(READY,h=(-.018,.048,.813),p=(6,-2,-6),s=(8,0,-7),c=(-3,0,3),n=(-7,2,6),a=(-7,4,10),
               L=(.283,-.281,1.383),R=(-.409,-.22,.954),rL=(-122,4,7),gR=.31)
        if part=='start':return at(u,(0,READY),(.235,shock),(.75,pose(v,a=(17,-13,4),h=(-.067,.083,.73))),(1,v))
        return at(u,(0,v),(.375,clear),(.75,pose(READY,a=(-3,2,-13),h=(.031,0,.885))),(1,READY))
    bow=pose(SQUAT,h=(-.012,.108,.697),p=(10,1,1),s=(10,-4,-5),c=(6,-2,-4),n=(16,0,2),a=(15,5,5),
           L=(.176,-.237,.981),R=(-.267,-.221,.766),rL=(-76,0,-52),rR=(-24,1,14),
           r=(-.19,.208,.172),ar=(33,0,-14),tr=(-27,0,0))
    if part=='start':
        return at(u,(0,READY),(.22,pose(READY,a=(14,7,-4),n=(15,0,-2),R=(-.269,-.18,.97))),(.52,bow),(.79,pose(v,a=(20,9,7))),(1,v))
    return at(u,(0,v),(.217,pose(v,n=(4,0,8),a=(3,3,16),L=(.111,-.221,.777))),(.53,bow),(.82,pose(READY,a=(-4,-2,-18))),(1,READY))

# Floor vocabulary. Explicit pole and ankle trajectories carry the knees and
# calves around the hip instead of linearly rotating the entire character.
FRONT=pose(READY,h=(0,0,.175),p=(89,0,0),s=(-5,0,0),c=(7,0,0),n=(13,0,27),a=(-8,3,39),
           L=(.291,-.768,.055),R=(-.437,-.268,.079),eL=(.718,-.384,.024),eR=(-.671,-.689,.106),
           rL=(-89,-89,-39),rR=(-89,89,-103),gL=.18,gR=.32,wL=.1,wR=.08,
           l=(.188,.846,.221),r=(-.284,.808,.219),kl=(.404,.438,-.3),kr=(-.521,.352,-.173),
           al=(76,0,12),ar=(74,0,-18),tl=(-4,0,0),tr=(-6,0,0))
BACK=pose(READY,h=(0,0,.162),p=(-87,0,0),s=(4,0,0),c=(-8,0,0),n=(-15,0,-14),a=(12,-3,-19),
          L=(.595,.202,.085),R=(-.295,.882,.109),eL=(.603,.638,.03),eR=(-.636,.474,.136),
          rL=(92,-72,34),rR=(86,72,8),gL=.22,gR=.3,wL=.08,wR=.11,
          l=(.276,-.819,.096),r=(-.198,-.842,.1),kl=(.393,-.551,.654),kr=(-.237,-.574,.711),
          al=(-76,16,15),ar=(-78,-9,-18),tl=O,tr=O)

def ground(front,dead=False):
    if front:
        return pose(FRONT,n=(12,0,22),a=(-9,3,32),L=(.372,-.779,.056),R=(-.47,-.136,.081),rR=(-92,86,-117),
                    gL=.23,gR=.19,r=(-.245,.835,.219),kr=(-.387,.404,-.242)) if dead else FRONT
    return pose(BACK,n=(-15,0,16),a=(10,4,25),R=(-.616,.307,.083),rR=(91,66,21),L=(.506,.095,.086),gR=.16,
                r=(-.313,-.801,.094),ar=(-74,-14,-21),kl=(.29,-.512,.614)) if dead else BACK

KNEEL=pose(SQUAT,h=(.012,.15,.533),p=(11,2,0),s=(14,0,2),c=(13,0,2),n=(3,0,1),a=(5,3,-5),
           l=(.171,.329,.218),r=(-.178,.4,.221),kl=(.223,-.419,.029),kr=(-.214,-.45,.013),
           al=(72,0,8),ar=(78,0,-7),tl=(-13,0,0),tr=(-14,0,0),
           L=(.32,-.384,.591),R=(-.348,-.349,.635),rL=(-49,-23,3),rR=(-58,26,-6))
LOW=pose(KNEEL,h=(0,.049,.544),p=(64,0,0),s=(26,0,2),c=(15,-1,0),n=(-11,0,1),a=(1,0,-5),
         L=(.334,-.481,.052),R=(-.356,-.507,.069),rL=(-90,-90,-7),rR=(-90,90,8),gL=OPEN,gR=OPEN,wL=.33,wR=.29,
         l=(.171,.619,.225),r=(-.178,.633,.226),kl=(.243,-.13,-.166),kr=(-.296,-.143,-.167),
         eL=(.604,.026,.354),eR=(-.638,.012,.327))
SIT=pose(READY,h=(.012,.206,.229),p=(-20,-2,0),s=(-12,4,0),c=(8,0,-7),n=(11,0,0),a=(6,0,9),
         L=(.341,.477,.194),R=(-.327,.467,.19),rL=(82,-69,1),rR=(79,63,-7),eL=(.583,.669,.44),eR=(-.595,.797,.455),
         l=(.168,-.309,.112),r=(-.217,-.23,.109),kl=(.219,-.422,.573),kr=(-.295,-.464,.633),
         al=(-18,0,9),ar=(-13,0,-13),gL=.16,gR=.21)
RECLINE=pose(SIT,h=(.016,.111,.157),p=(-62,0,1),s=(-4,0,-2),c=(11,0,-6),n=(7,0,0),a=(13,0,-5),
             L=(.372,.346,.067),R=(-.38,.435,.076),rL=(84,-87,27),rR=(88,88,-12),eL=(.541,.724,.201),eR=(-.534,.732,.161),
             l=(.212,-.573,.13),r=(-.209,-.49,.129),al=(-29,5,11),ar=(-25,-5,-11))
def down(id,u):
    kind,d=id.split('_')
    front=(d=='front') != kind.startswith('dea')
    v=ground(front,kind.startswith('dea'))
    if kind=='dead':return dict(v)
    if kind=='prone':
        b=sin(tau*u)
        return pose(v,h=add(v['hip'],(0,0,.002*b)),s=add(v['spine'],(-.84*b,0,0)),
                    c=add(v['chest'],(.79*b,0,0)),a=add(v['head'],(-.81*b,0,1.29*b)))
    if kind=='getup':
        if front:
            hands=pose(LOW,h=(0,.011,.307),p=(81,0,0),s=(-7,0,1),c=(-9,0,1),
                l=(.188,.826,.224),r=(-.257,.789,.224),kl=(.35,.27,-.226),kr=(-.417,.28,-.339),
                eL=(.571,.012,.236),eR=(-.566,-.006,.225))
            drive=pose(LOW,h=(.03,.076,.53),p=(61,4,0),s=(31,0,-6),c=(19,1,-7),
                    L=(.397,-.412,.231),R=(-.356,-.507,.069),l=(.268,-.113,.095),al=(0,0,11),tl=O,
                    kl=(.434,-.563,.416),kr=(-.238,-.366,.031),r=(-.163,.407,.22))
            push=pose(SQUAT,h=(.051,.095,.641),p=(15,1,-6),s=(20,0,1),c=(14,2,7),
                  l=(.217,-.108,.095),L=(.312,-.283,.603),R=(-.357,-.281,.578))
            return at(u,(0,v),(.147,hands),(.322,LOW),(.51,drive),(.686,push),(.913,pose(READY,h=(.011,.016,.917))),(1,READY))
        seat=pose(SIT,h=(.011,.16,.179),p=(-8,0,3),s=(8,0,9),c=(7,0,4),
            L=(.334,.282,.088),R=(-.268,-.171,.587),rL=(88,-89,13),rR=(-82,1,5),r=(-.198,-.106,.095),ar=(0,0,-17))
        rock=pose(SQUAT,h=(-.037,.181,.422),p=(21,-3,-7),s=(23,0,-8),c=(15,1,-7),
            L=(.403,-.141,.272),R=(-.308,-.402,.816),rL=(-46,-18,-3),rR=(-91,-1,-21),
            l=(.181,-.059,.095),r=(-.198,-.106,.095),ar=(0,0,-17))
        return at(u,(0,v),(.216,RECLINE),(.438,seat),(.622,rock),(.791,pose(SQUAT,h=(-.012,.107,.702),L=(.36,-.31,.685),R=(-.277,-.336,1.081))),(1,READY))
    dying=kind=='death'
    if front:
        # A back impact sends the body towards the floor, face down.
        stagger=pose(READY,h=(.061,-.027,.822),p=(14,3,-7),s=(9,3,7),c=(-11,0,14),n=(-11,0,-6),a=(-13,5,-8),
                    L=(.381,.147,1.047),R=(-.41,.138,1.049),rL=(12,-7,7),rR=(9,6,-6),wR=.52,gR=RELAX)
        tip=pose(KNEEL,h=(.018,.097,.565),p=(24,0,2),s=(10,0,2),c=(12,0,-1),n=(-3,0,1),a=(4,0,-5))
        bump=pose(v,h=(0,.017,.19),p=(83,0,0),c=(4,0,0),n=(7,0,22),l=(.19,.812,.284),r=(-.207,.801,.305))
        if dying:
            return at(u,(0,READY),(.106,stagger),(.317,tip),(.448,LOW),(.542,v),(.611,bump),(.748,pose(v,a=(-8,1,29))),(1,v))
        return at(u,(0,READY),(.139,stagger),(.311,tip),(.467,LOW),(.719,v),(.806,bump),(1,v))
    flinch=pose(READY,h=(-.019,.087,.818),p=(-5,-5,-7),s=(-14,-3,11),c=(-11,0,11),n=(-6,2,-5),a=(-9,4,-5),
                L=(.413,-.144,1.369),R=(-.413,-.247,1.226),rL=(-115,2,23),rR=(-104,0,17),gL=.34,gR=.21,wR=.42)
    slide=pose(SIT,h=(-.031,.235,.293),L=(.399,-.091,.772),R=(-.492,.086,.588),rL=(-113,-11,11),rR=(-74,14,-21),
               eL=(.536,.273,.44),eR=(-.611,.435,.342))
    bump=pose(v,h=(.017,.017,.171),p=(-82,0,1),s=(0,0,-1),c=(-4,0,0),n=(-3,0,-9),a=(4,0,-12),
              l=(.253,-.789,.189),r=(-.239,-.796,.148),L=add(v['hand.L'],(0,0,.045)),R=add(v['hand.R'],(0,0,.062)))
    if dying:
        return at(u,(0,READY),(.111,flinch),(.254,pose(flinch,h=(-.046,.137,.727),L=(.421,.028,1.316),a=(7,3,9))),
                  (.394,slide),(.483,RECLINE),(.573,v),(.626,bump),(.779,pose(v,n=(-15,0,5))),(1,v))
    return at(u,(0,READY),(.162,flinch),(.311,slide),(.443,RECLINE),(.606,v),(.731,bump),(1,v))

def social(id,u):
    if id=='respawn':
        wake=pose(BRACE,h=(.042,.118,.41),L=(.401,-.291,.057),R=(-.307,-.193,.438),rR=(-52,0,9),gR=.71)
        rise=pose(READY,h=(.026,.018,.769),p=(10,1,1),s=(9,0,1),c=(2,0,1),n=(-2,0,-1),a=(21,0,-1),
                  L=(.017,-.212,1.091),R=(-.048,-.271,1.208),rL=(-102,0,-48),rR=(-119,1,35),gL=FIST,gR=FIST,
                  l=(.162,-.106,.151),r=(-.154,.12,.188),al=(24,0,8),ar=(41,0,-9),tl=(-21,0,0),tr=(-24,0,0))
        flash=pose(READY,h=(0,0,.94),p=(-2,0,-1),s=(-5,0,0),c=(-9,0,2),n=(-2,0,0),a=(1,3,-1),
                  L=(.581,-.115,1.648),R=(-.62,-.097,1.611),rL=(-124,-18,53),rR=(-118,13,-57),wL=.79,wR=.63,gL=OPEN,gR=OPEN)
        return reach_hips(at(u,(0,wake),(.138,pose(wake,a=(-23,0,3))),(.361,rise),(.484,flash),(.736,pose(EASY,l=READY['foot.L'],r=READY['foot.R'])),(1,READY)))
    if id=='greet':
        wave=pose(EASY,h=(-.024,.012,.934),p=(1,2,-5),s=(-1,0,-5),c=(-2,-3,-9),n=(3,0,8),a=(-4,-4,9),
                  L=(.394,-.216,1.626),eL=(.638,.032,1.244),rL=(-167,-8,54),gL=OPEN,wL=.39,cl=(0,-6,9))
        x=sin(4.5*tau*(u-.3))*pulse(u,.23,.799)
        wave['hand.L']=add(wave['hand.L'],(.112*x,.03*x,-.027*x))
        wave['rot.L']=add(wave['rot.L'],(5*x,-26*x,14*x))
        wave['head']=add(wave['head'],(7*pulse(u,.25,.49),2*x,-2*x))
        bring=pose(EASY,L=(.368,-.221,1.212),rL=(-84,-8,19),gL=.28,wL=.15,a=(3,-2,7))
        return at(u,(0,EASY),(.135,bring),(.314,wave),(.684,wave),(.854,bring),(1,EASY))
    if id=='victory':
        load=pose(READY,h=(.044,.067,.789),p=(13,4,7),s=(9,0,7),c=(6,0,12),n=(4,0,-14),a=(8,3,-12),
                  R=(-.084,-.346,1.125),rR=(-96,-2,29),gR=FIST,L=(.33,.038,.915),rL=(-27,-6,5),gL=FIST)
        peak=pose(READY,h=(.036,-.007,.929),p=(-5,3,-8),s=(-1,2,-4),c=(-5,7,1),n=(-4,0,-1),a=(-11,-3,3),
                  R=(-.292,-.093,1.944),eR=(-.476,-.039,1.639),rR=(-163,9,-14),cr=(0,19,-7),gR=FIST,
                  L=(.338,-.14,1.107),rL=(-76,-6,-29),eL=(.581,.32,.94),gL=FIST)
        pump=pose(peak,h=(.009,.014,.865),p=(1,0,1),s=(3,1,2),c=(4,1,8),a=(4,-2,-11),R=(-.314,-.234,1.507),eR=(-.59,.069,1.08),rR=(-143,3,7),cr=(0,6,0))
        return reach_hips(at(u,(0,READY),(.19,load),(.383,peak),(.535,pose(peak,a=(-4,-1,8),R=(-.307,-.091,1.941))),
                          (.652,pump),(.744,pose(pump,h=(.024,.041,.904),a=(-11,-5,-19))),(1,READY)))
    slump=pose(EASY,h=(-.037,.041,.875),p=(7,-4,8),s=(9,-5,2),c=(8,3,-7),n=(11,0,4),a=(14,6,-6),
               L=(.209,-.253,1.242),R=(-.423,-.118,.816),rL=(-113,1,-22),rR=(-12,2,6),gL=.4,gR=.13)
    drop=pose(slump,h=(-.024,.057,.844),n=(15,0,-8),a=(13,-4,-11),L=(.247,-.281,.811),rL=(-14,3,-14),gL=.13)
    return at(u,(0,EASY),(.164,pose(EASY,a=(-12,1,6),L=(.323,-.217,1.113),rL=(-69,-4,8))),
        (.344,slump),(.495,drop),(.663,pose(drop,a=(12,-3,14),n=(9,0,6),L=(.226,-.229,.792))),(.772,pose(drop,a=(7,2,-7))), (1,EASY))

def dialogue(sec):
    # Marked stressed syllables come from dialogue_alignment.json.
    glance=pose(EASY,h=(.012,.012,.937),p=(1,-1,0),s=(2,2,1),c=(4,1,6),n=(8,0,-11),a=(11,-1,-15),
                R=(-.132,-.311,1.131),rR=(-95,24,52),gR=.34)
    wait=pose(EASY,h=(-.032,.04,.913),p=(1,-2,-7),s=(3,0,-3),c=(3,-2,2),n=(-4,1,8),a=(-4,0,10),
              L=(.241,-.475,1.428),rL=(-142,-7,65),eL=(.431,-.21,1.082),wL=.49,gL=OPEN,
              R=(-.211,-.239,1.047),rR=(-52,8,24))
    warn=pose(EASY,h=(-.019,.016,.934),s=(1,2,5),c=(3,1,12),n=(1,0,-11),a=(1,-3,-7),
              L=(.149,-.312,1.21),rL=(-84,-17,-32),gL=.26,R=(-.211,-.211,1.066),rR=(-77,1,21),gR=.43)
    west=pose(warn,h=(.022,.032,.919),p=(3,0,-6),s=(2,0,-4),c=(1,0,-11),n=(1,2,1),a=(-4,0,-5),
             L=(.212,-.247,1.203),R=(-.399,-.394,1.391),rR=(-96,0,-32),gR=POINT,wR=.08)
    relay=pose(warn,h=(.032,.003,.917),p=(2,-1,-7),s=(2,2,1),c=(3,5,-4),n=(-1,0,13),a=(1,4,17),
               L=(.316,-.373,1.376),rL=(-105,7,24),gL=POINT,wL=.15,R=(-.254,-.134,.927),rR=(-46,7,29))
    please=pose(relay,L=(.144,-.273,1.33),rL=(-113,8,-51),gL=.25,wL=.09,n=(2,1,11),a=(2,-2,9))
    count=pose(UPLINK,h=(0,.016,.924),p=(1,0,0),s=(4,0,5),c=(1,0,6),n=(7,0,-6),a=(12,-2,-8),
               L=(.218,-.285,1.455),rL=(-146,0,63),eL=(.426,-.03,1.118),gL=(.7,.04,.053,.08,.92),wL=.28,
               l=EASY['foot.L'],r=EASY['foot.R'],al=EASY['ankle.L'],ar=EASY['ankle.R'],kl=EASY['knee.L'],kr=EASY['knee.R'])
    count.pop('twist.R')
    two=pose(count,gL=(.76,.04,.08,.9,.95),a=(14,-2,-8))
    one=pose(count,gL=POINT,a=(15,-3,-7))
    link=pose(count,L=(.084,-.302,1.414),rL=(-44,-14,-44),gL=POINT,n=(11,0,-6),a=(14,0,-7))
    relief=pose(warn,h=(0,0,.938),p=(-2,0,-2),s=(-2,0,-2),c=(-3,1,0),n=(-3,0,3),a=(-1,-2,5),
                L=(.348,-.208,1.385),rL=(-107,-17,4),gL=.11,wL=.47,R=(-.227,-.251,1.202),rR=(-91,-11,24),gR=.24)
    stable=pose(EASY,h=(.019,0,.94),s=(-1,1,2),c=(-2,3,4),n=(3,0,3),a=(-1,3,4),
                L=(.29,-.238,1.171),rL=(-90,-21,14),gL=.13,wL=.24,
                R=(-.281,-.229,1.178),rR=(-91,23,-12),gR=.16,wR=.28)
    order=pose(relay,h=(-.017,0,.931),p=(-1,-2,-3),s=(2,-1,-4),c=(3,-2,-6),n=(-4,0,7),a=(-4,3,14),
               L=(.355,-.395,1.506),rL=(-118,4,24),gL=(.7,.01,.05,.85,.96),wL=.11)
    own=pose(EASY,h=(-.008,0,.944),p=(1,-1,1),s=(-1,-2,4),c=(-2,-1,3),n=(2,0,-3),a=(2,-3,-7),
             L=(.113,-.203,1.381),rL=(-105,4,-68),gL=FIST,wL=.03)
    v=at(sec,(0,glance),(.28,pose(glance,a=(8,0,-17))),(.55,wait),(.92,pose(wait,L=(.217,-.453,1.422),a=(-1,3,7))),
         (1.45,warn),(1.89,pose(warn,a=(5,-2,-6),L=(.176,-.335,1.336))),(2.31,pose(warn,a=(-4,-1,-14))),
         (2.65,pose(warn,a=(2,-3,-17),n=(0,0,-15))),(3.05,west),(3.31,pose(west,a=(-1,3,12),n=(1,0,8))),
         (3.77,relay),(4.29,pose(relay,a=(4,1,16),L=(.308,-.427,1.428))),(4.77,pose(relay,gL=.12,wL=.39,rL=(-121,-7,53))),
         (5.23,please),(5.48,pose(please,a=(5,0,1),n=(9,0,-2))),(5.93,count),(6.26,pose(count,L=(.232,-.287,1.41))),
         (6.56,two),(6.87,pose(two,L=(.203,-.276,1.407))),(7.16,one),(7.46,link),
         (7.77,pose(link,L=(.094,-.337,1.348),a=(17,0,-8))),(8.036,pose(link,n=(-1,0,-3),a=(-5,0,-4))),
         (8.311,relief),(8.68,pose(relief,a=(5,-3,8),n=(3,0,7))),(9.23,stable),
         (9.67,pose(stable,L=(.344,-.265,1.296),R=(-.331,-.293,1.251),a=(-2,2,6))),
         (10.13,pose(stable,a=(4,2,6))),(10.61,pose(EASY,a=(-3,1,18),n=(-1,0,9),L=(.316,-.172,1.138),rL=(-74,1,22))),
         (10.967,order),(11.28,pose(order,L=(.411,-.442,1.428),rL=(-94,0,29),a=(3,3,16))),
         (11.64,pose(order,L=(.312,-.211,1.377),rL=(-121,0,-7),gL=.54,a=(-4,-2,6))),
         (12.066,own),(12.47,pose(own,a=(-6,-3,-5),n=(-1,0,-1))),(12.91,pose(own,a=(3,-3,-5))),
         (13.733333,EASY))
    v['twist.R']=-149*ease(sec,5.23,5.99)*(1-ease(sec,7.88,8.35))
    return reach_hips(torso(v,.57*sin(1.9*sec),.26*sin(2.6*sec)))

def _score(id,u,seconds):
    """Sample in [0,1] with elapsed time in seconds. No mutable pose state."""
    u=clamp(u)
    group=id.split('_')[0]
    if group=='idle':return idle(id,u)
    if group in ('walk','run','sprint'):return gait(id,u)
    if group in ('start','stop'):return launch(id,u)
    if group in ('turn','pivot'):return turn_pose(id,u)
    if id in ('jump_air','fall','knockup_air'):return airborne(id,u)
    if group in ('jump','land','knockup'):return jump(id,u)
    if group=='dash':return dash(id,u)
    if group=='blink':return blink(id,u)
    if group=='aim':
        _,pitch,yaw=id.split('_')
        return aim({'left':60,'center':0,'right':-60}[yaw],{'up':35,'level':0,'down':-35}[pitch])
    if group=='ranged':return fire(id,u)
    if group=='melee':return melee(id,u)
    if group=='reload':return reload_cell(u)
    if group=='deploy':return deploy(u)
    if group=='cast':return cast(id,u)
    if group in ('charge','channel','uplink'):return sustain(id,u)
    if group=='hit':return hit(id,u)
    if group=='knockback':return knocked_back(u)
    if group in ('stun','sleep'):return disable(id,u)
    if group in ('knockdown','prone','dead','death','getup'):return down(id,u)
    if group=='dialogue':return dialogue(u*412/30)
    if id in ('greet','victory','defeat','respawn'):return social(id,u)
    raise ValueError('Unscored action '+id)

def sole_limits(v,side):
    # The boot toe bends about a joint 55 mm below the ankle. Test the
    # heel, ball and toe extremities in the rolled position.
    ankle=v['ankle'+side]
    if ankle==O or (not ankle[0] and not ankle[1]): return .095
    toe=v['toe'+side]
    low=.0
    for s in (-1,1):
        for point in ((.04*s,.073,-.095),(.064*s,-.11,-.095),
                      add((0,-.12,-.055),rotate((.051*s,-.083,-.04),toe))):
            low=min(low,rotate(point,ankle)[2])
    return -low

def knee_limit(v,side):
    # Keep knee guards above the contact plane when a folded leg passes
    # beneath the pelvis. Changing the pole preserves both ankle and hip.
    from rig import V,link
    s=1 if side=='.L' else -1
    hip=V(add(v['hip'],rotate((s*.1,0,0),v['pelvis'])))
    foot=V(v['foot'+side])
    knee,_=link(hip,foot,V(v['knee'+side]),.4464,.4215)
    h=.112
    if knee.z>=h:return
    axis=(foot-hip).normalized()
    center=hip+(knee-hip).dot(axis)*axis
    radial=(knee-center).length
    lateral=axis.cross(V((0,0,s))).normalized()
    if lateral.x*s<0:lateral.negate()
    up=(V((0,0,1))-axis*axis.z).normalized()
    if up.z<.01:return
    height=(h-center.z)/up.z
    offset=sqrt(max(0,radial**2-height**2))
    v['knee'+side]=tuple(center+lateral*offset+up*height)

def contacts(id,u,seconds):
    v=_score(id,u,seconds).copy()
    for side in ('.L','.R'):
        x,y,z=v['foot'+side]
        v['foot'+side]=(x,y,max(z,sole_limits(v,side)))
        if v['hip'][2]<.59 and y>.16:
            knee_limit(v,side)
    return v

# These sweeps move the wrist very close to the elbow pole or shoulder. A
# short pass in joint space bridges the singularities, then reconstructs the
# equivalent IK targets. Keep the start and end frames, planted hands, taps,
# precision reaches and interactions exactly on the authored path.
_ARCS={
    'start_f':'LR','jump_start':'LR','land_heavy':'R','dash_f':'LR',
    'dash_b':'LR','dash_l':'LR','dash_r':'LR','blink_out':'LR','blink_in':'LR',
    'melee_1':'L','melee_2':'LR','melee_3':'LR','cast_directional':'LR',
    'cast_self':'LR','cast_ground':'L','charge_release':'L','deploy':'R',
    'knockback':'R','knockup_start':'LR','knockdown_front':'LR',
    'death_back':'LR','respawn':'LR','victory':'R',
}
from functools import lru_cache

@lru_cache(maxsize=32)
def arm_tracks(id):
    import rig
    n=timing(id)[0]
    solved=[rig.solve(contacts(id,i/n,i/30)) for i in range(n+1)]
    tracks={}
    for s in _ARCS[id]:
        side='.'+s
        freeze=n if id not in ('knockdown_front','death_back') else round(n*.42)
        begin=0 if id!='respawn' else 12
        for bone in ('arm','forearm'):
            key=bone+side
            data=[b[key].to_quaternion() for b in solved]
            for q in data:
                if q.w<0:q.negate()
            def gap(a,b):
                return 1-abs(a.dot(b))
            mask=[0.]*(n+1)
            for i in range(begin+1,freeze+1):
                speed=gap(data[i],data[i-1])
                strength=ease(speed,.028,.102)
                for k in range(max(begin+1,i-4),min(freeze,i+4)):
                    mask[k]=max(mask[k],strength*(1-ease(abs(k-i+.5),1.6,4.)))
            for _ in range(14):
                data=[(q*(1-.58*mask[i])+(data[i-1]+data[i+1])*(.29*mask[i])).normalized() if mask[i] else q for i,q in enumerate(data)]
            tracks[key]=data
    return tracks

def sample(id,u,seconds):
    """Sample the complete planted motion, ready to solve and key."""
    v=contacts(id,u,seconds)
    if id in _ARCS and 0<u<1:
        import rig
        from math import atan2,degrees
        tracks=arm_tracks(id)
        f=u*timing(id)[0]
        i=int(f)
        def rotation(k):
            a=tracks[k]
            return a[i].slerp(a[i+1],f-i)
        for side in _ARCS[id]:
            d='.'+side
            a=rig.V(shoulder(v,1 if side=='L' else -1))
            A=rig.pos('forearm'+d)-rig.pos('arm'+d)
            B=rig.pos('hand'+d)-rig.pos('forearm'+d)
            elbow=a+rotation('arm'+d)@A
            q=rotation('forearm'+d)
            hand=elbow+q@B
            v['hand'+d]=tuple(hand)
            v['elbow'+d]=tuple(elbow)
            local=rig.rotate(B,hand-elbow).inverted()@q
            v['twist'+d]=(degrees(2*atan2(rig.V(local[1:]).dot(B.normalized()),local.w))+180)%360-180
    return v
