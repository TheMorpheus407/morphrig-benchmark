"""Original choreography. Coordinates are metres in the standing anatomical frame.
Wrist and ankle offsets, shift and lean describe the animator's blocking in space.
"""
from math import sin, cos, pi, radians, exp
from motion_catalog import DIRECTIONS

TAU = 2*pi


def ease(x):
    x=max(0,min(1,x))
    return x*x*(3-2*x)


def ramp(t,a,b):
    return ease((t-a)/(b-a))


def bump(t,a,b,c):
    return ramp(t,a,b)*(1-ramp(t,b,c))


def union(p, values, gain=1.):
    for key,value in values.items():
        if isinstance(value,tuple):
            prev=p.get(key,(0.,0.,0.))
            p[key]=tuple(prev[i]+gain*v for i,v in enumerate(value))
        else:
            p[key]=p.get(key,0)+gain*value
    return p


def sequence(t, keys):
    """Cubic ease between distinct authored silhouette beats."""
    if t<=keys[0][0]:return keys[0][1].copy()
    for ((a,pa),(b,pb)) in zip(keys,keys[1:]):
        if t<=b:
            w=ramp(t,a,b)
            return union(union({},pa,1-w),pb,w)
    return keys[-1][1].copy()


READY={'Rw':(-.025,-.148,.109),'Lw':(.025,-.13,.105),'torso':(6,-3,8),'head':(-4,1,-6),
       'drop':.044,'Lf':(.034,-.080,0),'Rf':(-.035,.064,0),'curlL':.15,'curlR':.27}
BRACE={'Rw':(.018,-.260,.325),'Lw':(-.075,-.274,.32),'torso':(14,3,6),'head':(-7,0,-5),
       'drop':.12,'Lf':(.035,-.09,0),'Rf':(-.042,.103,0),'curlL':.20,'curlR':.37}
CHANNEL={'Rw':(.056,-.415,.445),'Lw':(-.155,-.325,.383),'torso':(7,-5,-8),'head':(-2,0,7),
         'drop':.085,'Lf':(.065,-.14,0),'Rf':(-.066,.092,0),'curlL':.14,'curlR':.12}
CHARGE={'Rw':(.08,-.193,.283),'Lw':(-.158,-.253,.365),'torso':(15,-7,-20),'head':(-7,0,17),
        'drop':.112,'Rf':(-.07,.14,0),'Lf':(.04,-.10,0),'curlR':.57,'curlL':.54}
UPLINK={'Rw':(.27,-.224,.376),'Lw':(-.20,-.235,.44),'torso':(4,2,7),'head':(22,-2,-13),
        'drop':.025,'curlL':.16,'curlR':.27}
STUN={'Rw':(-.12,-.06,.076),'Lw':(-.055,-.03,.09),'torso':(-10,-8,8),'head':(17,19,-15),
      'drop':.14,'shift':(-.045,.04,0),'curlL':.34,'curlR':.38}
SLEEP={'Rw':(.12,-.10,-.035),'Lw':(-.16,-.14,.045),'torso':(34,7,-9),'head':(28,11,-10),
       'drop':.56,'Rf':(-.035,.06,0),'Lf':(.052,-.15,0),'curlR':.32,'curlL':.28,'sleep':1}
AIR={'drop':-.012,'Rf':(-.022,.17,.14),'Lf':(.035,-.12,.16),'Rw':(-.115,-.16,.25),
     'Lw':(.10,.033,.10),'torso':(8,0,-6),'head':(-8,0,3),'curlR':.24}
FALL={'drop':-.01,'Rf':(-.094,.13,.14),'Lf':(.10,.21,.05),'Rw':(-.31,.066,.48),
      'Lw':(.35,.056,.38),'torso':(19,-4,5),'head':(15,0,-6)}
KNOCKAIR={'torso':(-24,12,-23),'head':(-17,-10,13),'Rw':(-.26,-.09,.49),
          'Lw':(.21,.13,.28),'Rf':(-.07,.12,.19),'Lf':(.11,-.11,.29),'curlL':.29}
STAND={}
KNEEL={'drop':.37,'torso':(24,-3,9),'head':(16,1,-15),'Rf':(-.03,.38,.05),'Lf':(.035,-.27,0),
       'Rw':(.16,-.27,.06),'Lw':(-.04,-.32,.04),'curlR':.38}
FLOORFRONT={'tilt':89,'drop':.028,'torso':(2,-3,4),'head':(-4,5,54),'Rw':(-.23,.08,.30),
            'Lw':(-.05,-.12,.51),'Rf':(-.12,.08,.02),'Lf':(.06,0,.02),'curlL':.25,'curlR':.40}
FLOORBACK={'tilt':-90,'drop':.04,'torso':(-2,5,-7),'head':(5,-5,-35),'Rw':(.107,-.168,.318),
           'Lw':(.301,.025,.17),'Rf':(-.04,.05,.04),'Lf':(.21,-.050,.090),'curlL':.33,'curlR':.44}


def gait(family, direction, t):
    dx,dy=DIRECTIONS[direction]
    cycle,speed,stance,lift,compression={'walk':(32/30,1.5,.58,.085,.135),'run':(22/30,4.,.37,.193,.175),
                                         'sprint':(18/30,6.5,.28,.26,.205)}[family]
    p={'drop':compression*(.76+.25*cos(2*TAU*t))+.008*cos(2*TAU*t),'torso':((8 if family=='walk' else 17 if family=='run' else 28),2*sin(TAU*t),7*sin(TAU*t)),
       'head':(-4 if family=='walk' else -10,0,-5*sin(TAU*t)),
       'shift':(.020*cos(TAU*t),0,0),'curlL':.24 if family=='walk' else .52,'curlR':.28 if family=='walk' else .55}
    for side,offset,sign in [('L',0,1),('R',.5,-1)]:
        ph=(t+offset)%1
        dist=speed*cycle
        if ph<=stance:
            h=0
            forward=dist*(stance*.5-ph)
            roll=12*bump(ph/stance,0,.12,.28)-13*ramp(ph/stance,.77,1)
        else:
            q=(ph-stance)/(1-stance)
            forward=dist*(stance*(ease(q)-.5)-(1-stance)*q*(1-q)*(1-2*q))
            h=lift*(sin(pi*q)**1.5)
            roll=-13*(1-ease(q))+10*sin(pi*q)
        # Frontal-plane crossing steps lift during swing, with intermittent lateral clearance.
        p[side+'f']=(dx*forward+sign*(.022+.045*h/lift*abs(dx)),dy*forward-sign*.105*abs(dx),h)
        p['roll'+side]=roll*abs(dy)
        arm=cos(TAU*ph)
        p[side+'w']=(sign*.006+dx*.06*arm,-.075-dy*arm*(.122 if family=='walk' else .239),
                     (.018 if family=='walk' else .176)+(.021 if family=='walk' else .11)*arm)
    return p


def score(name,t,seconds):
    fam,_,v=name.partition('_')
    w=sin(TAU*t)
    if fam in ('walk','run','sprint'):return gait(fam,v,t)
    if fam=='idle':
        p={'relaxed':{},'combat':READY,'wounded':{'drop':.106,'torso':(18,10,-8),'head':(-9,-7,13),'Rw':(.228,-.103,.24),
                'Lw':(-.008,-.1,.015),'curlR':.61,'curlL':.41,'Lf':(.025,-.112,0),'shift':(-.045,0,0)}}[v].copy()
        return union(p,{'shift':(.019*w,.007*cos(TAU*t),0),'torso':(1.5*w,.6*w,1.8*w),'head':(-.8*w,.7*w,2.1*w),
                        'Lw':(.01*w,-.012*w,.012*w),'Rw':(-.007*w,.007*w,.008*w),'drop':.01-.007*w})
    if fam in ('start','stop'):
        g=gait('walk','f',(t*.83+.14)%1)
        p=union({},g,ramp(t,.08,.83) if fam=='start' else 1-ramp(t,.15,.91))
        return union(p,{'torso':(14 if fam=='start' else -13,3,5),'drop':.09,'shift':(.045,0,0)},bump(t,0,.28,.8))
    if fam in ('turn','pivot'):
        mag=90 if fam=='turn' else 180
        sign=1 if v[0]=='l' else -1
        return {'yaw':sign*mag*ease(t),'footYawL':sign*mag*ramp(t,.03,.42),'footYawR':sign*mag*ramp(t,.43,.90),
                'Lf':(.025,0,.10*bump(t,0,.22,.43)),'Rf':(-.02,0,.11*bump(t,.4,.66,.92)),
                'torso':(5,sign*3*w,sign*17*sin(pi*2*t)),'head':(0,0,sign*23*sin(2*pi*t)),
                'drop':.045*sin(pi*t),'Rw':(-.04,-.11,.14*sin(pi*t)),'Lw':(.02,-.13,.14*sin(pi*t))}
    if fam in ('jump','fall','land'):
        if v=='start':return sequence(t,[(0,{}),(.53,{'drop':.275,'torso':(24,0,0),'Rw':(-.04,.14,.07),'Lw':(.04,.14,.07)}),(.84,{'drop':.003,'Rw':(-.09,-.20,.41),'Lw':(.11,-.21,.41)}),(1,AIR)])
        if v in ('air','') and fam in ('jump','fall'):
            return union((AIR if fam=='jump' else FALL).copy(),{'Lw':(.02*w,-.019*w,.026*w),'Rf':(0,.025*w,.035*w),'torso':(2*w,1.5*w,-w)})
        depth=.322 if fam=='land' else .197
        return sequence(t,[(0,FALL if fam=='land' else AIR),(.14,{'drop':depth*.58,'torso':(18,0,4),'Rw':(-.15,-.12,.24),'Lw':(.14,-.11,.21)}),(.32,{'drop':depth,'torso':(33,2,-7),'Rw':(.07,-.23,.12),'Lw':(-.062,-.21,.12)}),(1,READY if fam=='land' else {})])
    if fam=='dash':
        dx,dy=DIRECTIONS[v]
        p=sequence(t,[(0,READY),(.15,BRACE),(.44,{'drop':.205,'torso':(-24*dy,dx*16,-13),'Rw':(-.14,.18,.19),'Lw':(-.08,-.33,.32),'Rf':(-dx*.30,-dy*.30,.12),'Lf':(dx*.29,dy*.29,.02)}),(.78,{'drop':.17,'torso':(12*dy,-dx*9,8),'Lf':(dx*.20,dy*.20,.01),'Rw':(-.11,-.13,.11)}),(1,READY)])
        p['travel']=(dx*2*ramp(t,.1,.9),dy*2*ramp(t,.1,.9),0)
        return p
    if fam=='blink':
        tuck={'drop':.26,'torso':(27,3,-14),'head':(11,0,14),'Rw':(.19,-.15,.38),'Lw':(-.12,-.18,.31)}
        return sequence(t,[(0,READY),(.23,{'torso':(-7,0,5),'head':(-5,0,-3)}),(1,tuck)] if v=='out' else [(0,tuck),(.45,BRACE),(1,READY)])
    if fam=='melee':
        wind={'1':{'Rw':(-.26,.11,.51),'Lw':(-.14,-.20,.24),'torso':(7,10,-37),'drop':.10},
              '2':{'Rw':(.39,-.22,.36),'Lw':(-.03,-.15,.24),'torso':(9,-7,35),'drop':.13},
              '3':{'Rw':(-.15,.015,.86),'Lw':(-.14,-.21,.45),'torso':(-12,-11,-15),'drop':.05}}[v]
        impact={'1':{'Rw':(.30,-.43,.25),'torso':(21,-9,34),'Lf':(.04,-.19,0)},
                '2':{'Rw':(-.35,-.29,.42),'torso':(6,8,-38),'Rf':(-.04,-.13,0)},
                '3':{'Rw':(.16,-.43,.09),'Lw':(.15,.09,.21),'torso':(37,-9,23),'drop':.224,'Lf':(.045,-.23,0)}}[v]
        follow=union(impact.copy(),{'Rw':(.06 if v=='1' else -.035,.08,-.107),'drop':.045})
        return sequence(t,[(0,READY),(.27 if v!='3' else .38,wind),(.55 if v!='3' else .63,impact),(.73,follow),(1,READY)])
    if fam in ('ranged','aim'):
        if fam=='aim':
            pitch,yaw=v.split('_')
            chest_yaw={'left':30,'center':0,'right':-30}[yaw]
            chest_pitch={'up':-5,'level':0,'down':7}[pitch]
            return {'aim':1,'pitch':{'up':35,'level':0,'down':-35}[pitch],'aimYaw':{'left':-60,'center':0,'right':60}[yaw],
                    'torso':(chest_pitch,0,chest_yaw),'head':(chest_pitch,0,chest_yaw*.6),'curlR':.47,'Lw':(-.06,-.16,.21)}
        peaks=[.37] if v=='fire' else [.23,.49,.73]
        kick=sum(bump(t,x-.035,x+.07,x+.23) for x in peaks)
        return {'aim':.86+.14*bump(t,0,.2,.89),'pitch':3+10*kick,'recoil':.055*kick,'torso':(-6*kick,0,3*kick),'head':(3*kick,0,0),'curlR':.52}
    if fam=='reload':
        p=sequence(t,[(0,READY),(.25,{'Rw':(.20,-.20,.37),'head':(21,0,13),'torso':(7,0,-5)}),(.79,{'Rw':(.21,-.194,.325),'head':(19,0,11),'torso':(9,0,-5)}),(1,READY)])
        p.update(contact=ramp(t,.04,.34)*(1-ramp(t,.8,.98)),cell_pull=.115*bump(t,.35,.54,.78),curlL=.98*ramp(t,.23,.35)*(1-ramp(t,.78,.87)))
        return p
    if fam=='cast':
        styles={'directional':{'aim':1,'pitch':8,'Lw':(.15,.04,.30),'torso':(9,-4,-12)},
                'ground':{'Rw':(.07,-.37,-.01),'Lw':(.13,.01,.19),'torso':(35,-7,12),'head':(17,-2,-6),'drop':.20,'Lf':(.06,-.13,0)},
                'self':{'Rw':(-.27,-.08,.44),'Lw':(.27,-.08,.44),'torso':(-10,0,0),'head':(-11,0,0),'drop':.06}}
        return sequence(t,[(0,READY),(.27,CHARGE if v!='self' else UPLINK),({'ground':.66,'directional':.48,'self':.57}[v],styles[v]),(.75,styles[v]),(1,READY)])
    if fam in ('channel','charge','uplink','stun','sleep'):
        held={'channel':CHANNEL,'charge':CHARGE,'uplink':UPLINK,'stun':STUN,'sleep':SLEEP}[fam]
        if v=='start':return sequence(t,[(0,READY),(.28,BRACE if fam in ('charge','channel') else {}),(1,held)])
        if v in ('loop','hold'):
            amp=1 if fam=='stun' else .35 if fam=='sleep' else .65
            return union(held.copy(),{'Rw':(.012*w,.009*w,.011*w),'Lw':(.009*w,.011*w,-.012*w),
                                     'head':(3*w,3.8*w,4*w),'torso':(1.9*w,w,1.5*w),'drop':.008*w},amp)
        if v in ('interrupt','cancel'):
            recoil={'Rw':(-.085,.008,.25),'Lw':(.12,.03,.28),'torso':(-19,8,15),'head':(10,-6,-12),'drop':.13}
            return sequence(t,[(0,held),(.26,recoil),(1,READY)])
        if fam=='charge':
            return sequence(t,[(0,held),(.22,union(held.copy(),{'drop':.06})),(.42,{'aim':1,'Lw':(.25,.05,.27),'torso':(16,-8,24),'drop':.13}),(.68,CHANNEL),(1,READY)])
        if fam=='sleep':return sequence(t,[(0,held),(.19,union(held.copy(),{'head':(-23,0,24)})),(.58,KNEEL),(1,READY)])
        return sequence(t,[(0,held),(.38,{'Rw':(-.05,-.22,.42),'Lw':(.08,-.17,.35),'torso':(-3,1,-9),'head':(-5,0,8)}),(1,READY)])
    if fam=='deploy':
        p=sequence(t,[(0,READY),(.28,{'drop':.09,'torso':(14,1,11),'head':(23,0,-8)}),(.70,union(KNEEL.copy(),{'drop':.14,'torso':(29,0,0),'pelvisPitch':48})),(.80,union(KNEEL.copy(),{'drop':.14,'torso':(29,0,0),'pelvisPitch':48})),(1,READY)])
        p['beacon_phase']=t
        p['curlL']=.78*ramp(t,.17,.26)*(1-ramp(t,.69,.76))
        return p
    if fam=='hit':
        hit=bump(t,0,.23,1)
        dx,dy=DIRECTIONS[v]
        return {'torso':(16*dy*hit,-15*dx*hit,6*(dx+dy)*hit),'head':(12*dy*hit,-12*dx*hit,4*dx*hit)}
    if fam=='knockback':
        return sequence(t,[(0,READY),(.23,KNOCKAIR),(.63,{'Rf':(-.05,.35,.11),'Lf':(.04,-.13,0),'torso':(-19,8,-12),'drop':.18,'Rw':(-.21,-.11,.43),'Lw':(.15,-.09,.34)}),(1,READY)])
    if fam=='knockup':
        if v=='start':return sequence(t,[(0,READY),(.18,BRACE),(.5,{'head':(-23,3,-12),'torso':(-19,7,-12),'Lw':(.24,.06,.4),'Rw':(-.21,.07,.47)}),(1,KNOCKAIR)])
        return union(KNOCKAIR.copy(),{'head':(-3*w,2*w,3*w),'Rf':(0,.052*w,.04*w),'Lw':(.01*w,.032*w,.02*w)})
    if fam in ('knockdown','prone','getup','death','dead'):
        floor=FLOORFRONT if v=='front' else FLOORBACK
        if fam in ('death','dead'):
            floor=union(floor.copy(),{'head':(3,-4,12),'Rw':(-.04,.015,.01),'curlL':-.14})
        if fam=='dead':return floor
        if fam=='prone':return union(floor.copy(),{'torso':(.7*w,0,0),'head':(1*w,0,1.3*w)})
        side=1 if v=='front' else -1
        brace={'drop':.23,'tilt':side*24,'torso':(12*side,-5,12),'Rw':(-.16,-.25,.35),'Lw':(.11,-.22,.31),'head':(-10*side,0,-16)}
        contact=union(floor.copy(),{'tilt':-side*5,'Rf':(.01,.16,.15),'head':(-8,0,5)})
        if fam=='getup':
            support={'tilt':side*56,'drop':.255,'torso':(-side*17,6,-11),'Rw':(-.025,-.227,.18),'Lw':(.07,-.22,.19),
                     'Rf':(-.06,.28,.13),'Lf':(.05,-.11,.14),'head':(-11*side,0,15),'support':1}
            return sequence(t,[(0,floor),(.23,contact),(.42,support),(.63,KNEEL),(.84,BRACE),(1,READY)])
        if fam=='death':
            stagger={'drop':.16,'torso':(-side*21,9,side*17),'head':(-17,12,-19),'Rw':(.12,-.16,.28),'Lw':(-.04,-.20,.32),'Rf':(-.10,.20,.03)}
            return sequence(t,[(0,READY),(.12,stagger),(.35,brace),(.78,contact),(.94,floor),(1,floor)])
        return sequence(t,[(0,READY),(.25,brace),(.79,contact),(1,floor)])
    if fam=='respawn':
        return sequence(t,[(0,KNEEL),(.27,union(KNEEL.copy(),{'head':(-20,0,20),'Lw':(.06,0,.15)})),(.63,{'Rw':(-.19,-.12,.57),'Lw':(.19,-.12,.47),'head':(-8,0,-12),'drop':.03}),(.82,BRACE),(1,READY)])
    if fam=='greet':
        hello={'Lw':(.16,-.16,.73),'Rw':(.01,-.06,.04),'torso':(1,-3,-9),'head':(-2,4,8),'spreadL':.6}
        p=sequence(t,[(0,{}),(.21,hello),(.71,hello),(1,{})])
        p['Lw']=tuple(a+b for a,b in zip(p.get('Lw',(0,0,0)),(.068*sin(TAU*t*3)*bump(t,.18,.29,.77),0,0)))
        return p
    if fam=='victory':
        high={'Rw':(-.10,-.07,.95),'Lw':(-.04,-.15,.12),'torso':(-8,7,-14),'head':(-12,-4,9),'curlR':.91,'shift':(-.04,0,0)}
        return sequence(t,[(0,READY),(.14,CHARGE),(.35,high),(.55,union(high.copy(),{'Rw':(.08,0,-.18),'torso':(7,0,4)})),(.69,high),(1,READY)])
    if fam=='defeat':
        bowed={'torso':(25,5,0),'head':(24,8,-12),'Rw':(.033,.05,.00),'Lw':(-.018,.025,-.01),'drop':.085}
        return sequence(t,[(0,READY),(.22,{'Rw':(.12,-.12,.67),'torso':(-3,-3,5),'head':(-4,-7,-12)}),(.55,bowed),(.82,bowed),(1,{'torso':(9,0,0),'head':(13,3,0),'drop':.02})])
    if fam=='dialogue':
        beats=[(0,{}),(.22,{'Lw':(.04,-.31,.42),'head':(-3,2,4),'spreadL':.66}),(.89,{'Lw':(.04,-.27,.38),'head':(1,1,-17)}),
               (2.20,{'Lw':(.02,-.26,.27),'Rw':(.06,-.17,.16),'head':(6,2,-24),'torso':(6,0,-6)}),
               (3.16,{'Lw':(-.02,-.15,.20),'Rw':(-.04,-.27,.35),'head':(-3,0,2)}),
               (4.60,{'Rw':(-.13,-.32,.38),'head':(5,-2,14),'torso':(5,-1,8),'pointR':.8}),
               (5.58,UPLINK),(6.59,UPLINK),(6.79,{'Rw':(.01,-.23,.31),'Lw':(.03,-.23,.29),'head':(-7,0,-7)}),
               (8.17,{'Lw':(.05,-.34,.39),'head':(-3,-4,-14),'pointL':1}),(9.52,{'Lw':(.10,-.23,.44),'head':(3,2,-8),'spreadL':.9}),
               (11.27,{'Lw':(.05,-.12,.22),'torso':(-3,0,2),'head':(-5,0,4)}),(12.52,{'Rw':(.18,-.16,.30),'Lw':(.03,-.14,.13),'head':(3,1,1)}),
               (13.2,{'Rw':(-.20,-.30,.40),'head':(-2,1,-13),'torso':(3,0,-7)}),(14.05,READY),(14.8,READY)]
        return sequence(seconds,beats)
    raise ValueError(name)
