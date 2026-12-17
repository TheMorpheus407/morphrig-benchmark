"""Pattern-cut runner unit. Lathed sections specify (z, half width, depth radius,
x centre, y centre). All parts are drawn here in model space, including hardware.
"""
from model import *
from rig import sides,digits
ink='#13172A'; rubber='#202238'; blue='#303750'; slate='#485572'
seam='#646C82'; white='#E4E8DE'; pearl='#A9C6CC'; dark='#0B0D1A'; tan='#B86C50'
gold='#FFA433'; orange='#F95424'; aqua='team'; navy='#14465B'; teal='#087A80'
def mix(a,b,x):
    return {a:1-x,b:x} if 0<x<1 else (a if x<=0 else b)
def signpow(v,e):return copysign(abs(v)**e,v)
def loop(x,y,z,rx,ry,n,e=1):
    return [(x+rx*signpow(sin(i*tau/n),e),y-ry*signpow(cos(i*tau/n),e),z) for i in range(n)]
def form(rows,c,w,n=20,e=1,smooth=True):
    rings=[loop(x,y,z,wid,dp,n,e) for z,wid,dp,x,y in rows]
    if callable(w):w=[w(v) for ring in rings for v in ring]
    m.grid(rings,c,w,smooth=smooth)
def cuff(p,r,h,c,w,n=16,slant=0,e=.77):
    x,y,z=p; a,b=r
    form([(z+h*i,a*k,b*k,x+h*i*slant,y) for i,k in ((-.5,.91),(-.39,1),(.39,1),(.5,.91))],c,w,n,e)
def box(p,dims,c,w,angles=(0,0,0),ch=.22):
    a,b,d=[v*.5 for v in dims]; k=min(a,d)*ch; q=rot(angles)
    ring=[(-a+k,-d),(a-k,-d),(a,-d+k),(a,d-k),(a-k,d),(-a+k,d),(-a,d-k),(-a,-d+k)]
    rings=[[V(p)+q@V((x*scale,y,z*scale)) for x,z in ring] for y,scale in [(b,.9),(b*.68,1),(-b*.68,1),(-b,.9)]]
    m.grid(rings,c,w,smooth=False)
def torus(p,a,b,r,c,w,ang=(0,0,0),n=20):
    q=rot(ang)
    m.tube([V(p)+q@V((sin(tau*i/n)*a,cos(tau*i/n)*b,0)) for i in range(n+1)],r,c,w,6)
def centerline(rows,z):
    for i in range(1,len(rows)):
        if rows[i][0]>=z:break
    last=rows[i-1]
    return tuple(a+(b-a)*max(0,min(1,(z-last[0])/(rows[i][0]-last[0]))) for a,b in zip(last,rows[i]))
def patch(rows,layout,c,w,n=8,e=1,offset=.0012):
    # Lay raised cutwork and seam tape on curved garments.
    grid=[]
    for z,a,b in layout:
        _,rx,ry,x,y=centerline(rows,z)
        grid.append([(x+(rx+offset)*signpow(sin(t),e),y-(ry+offset)*signpow(cos(t),e),z) for t in (a+(b-a)*i/n for i in range(n+1))])
    if layout[0][1]>layout[0][2]: grid=[r[::-1] for r in grid]
    if callable(w):w=[w(v) for r in grid for v in r]
    m.grid(grid,c,w,cap=False,closed=False)
def torso():
    m.mat='Fiber'
    def waist(v):
        z=v[2]
        return mix('pelvis','spine',(z-.98)/.146) if z<1.135 else mix('spine','chest',(z-1.14)/.16)
    core=[(.855,.057,.063),(.884,.138,.101),(.928,.171,.12),(.976,.167,.119),(1.015,.145,.116),(1.07,.126,.099),(1.12,.119,.09),(1.17,.126,.095),(1.215,.145,.103),(1.258,.159,.117),(1.304,.164,.135),(1.343,.165,.132),(1.384,.169,.112),(1.422,.18,.091),(1.456,.117,.075),(1.48,.065,.062)]
    co=[(z,x,y,0,.011 if z<1.015 else -.014 if 1.25<z<1.35 else 0) for z,x,y in core]
    form(co,ink,waist,36)
    for s,d in sides:
        patch(co,[(z,s*a,s*b) for z,a,b in [(.925,.42,1.67),(.976,.49,2.1),(1.015,.6,2.19),(1.07,.75,2.33),(1.12,.8,2.4),(1.17,.74,2.45),(1.215,.69,2.53),(1.258,.43,2.5)]],blue,waist,12,offset=.0022)
        for i in range(4):
            z=1.065+i*.037
            patch(co,[(z,s*.36,s*.66),(z+.009,s*.31,s*1.41),(z+.016,s*.93,s*1.43)],slate,waist,6,offset=.004)
    # Cropped storm collar, central inset and asymmetric shell yoke
    vest=[(1.194,.138,.106,0,.0),(1.205,.152,.117,0,-.002),(1.222,.156,.121,0,-.005),(1.26,.174,.14,0,-.01),(1.303,.18,.154,0,-.012),(1.344,.185,.146,0,-.012),(1.385,.199,.126,0,-.005),(1.414,.219,.109,0,0),(1.444,.196,.099,0,.004),(1.473,.094,.084,0,.002)]
    form(vest,navy,waist,36,.88)
    cuff((0,0,1.202),(.153,.117),.029,dark,waist,32,e=.91)
    torus((0,0,1.193),.154,.119,.0045,aqua,waist((0,0,1.19)),n=36)
    for s,d in sides:
        layout=[(1.212,.69,1.82),(1.222,.60,2.05),(1.26,.42,2.26),(1.303,.34,2.45),(1.344,.29,2.5),(1.385,.24,2.57),(1.414,.28,2.66),(1.444,.39,2.66),(1.473,.65,2.58)]
        patch(vest,[(z,s*a,s*b) for z,a,b in layout],white,waist,15,.88,.0028)
        patch(vest,[(z,s*(a-.087),s*(a-.027)) for z,a,b in layout],aqua if s<0 else teal,waist,3,.88,.0035)
        for i in range(3):
            z=1.248+i*.018
            patch(vest,[(z,s*(.63-i*.042),s*1.13),(z+.008,s*(.60-i*.042),s*1.1)],navy,waist,6,.88,.005)
        # rear chevron
        patch(vest,[(1.25,s*3.14,s*3.03),(1.303,s*3.14,s*2.7),(1.344,s*2.95,s*2.55),(1.385,s*2.7,s*2.5)],teal,waist,6,.88,.004)
    m.mat='Armor'
    box((0,-.17,1.349),(.062,.014,.066),ink,'chest',(13,0,0),.43)
    box((0,-.18,1.351),(.032,.009,.032),aqua,'chest',(13,45,0),.08)
    box((0,-.185,1.352),(.012,.006,.012),navy,'chest',(13,45,0))
    for j in range(3):
        box((.09+j*.013,-.136+j*.006,1.352),(.008,.01,.037-j*.006),gold if j==0 else rubber,'chest',(10,23,23))
    m.mat='Soft'
    form([(1.428,.068,.07,0,.002),(1.49,.056,.055,0,.003),(1.533,.05,.052,0,.007),(1.57,.051,.056,0,.008),(1.608,.064,.067,0,.002)],tan,['chest','neck','neck',mix('neck','head',.43),'head'],24)
    m.mat='Fiber'
    form([(1.422,.093,.092,0,0),(1.45,.117,.106,0,0),(1.485,.109,.106,0,0),(1.519,.119,.109,0,0),(1.529,.111,.099,0,0),(1.526,.086,.084,0,0),(1.484,.053,.054,0,0)],ink,'chest',28,.8)
    for i,(z,r,c) in enumerate([(1.45,.116,teal),(1.467,.115,navy),(1.487,.116,teal),(1.512,.122,aqua)]):
        pts=[(r*sin(t),-r*1.018*cos(t),z+.01*sin(t)-(.019 if i>0 else .018)*cos(t)) for t in [tau*i/36 for i in range(37)]]
        if i==3:
            pts=[(.118*signpow(sin(t),.83),-.11*signpow(cos(t),.83),1.51+.007*sin(t)-.012*cos(t)) for t in (tau*j/48 for j in range(49))]
        m.tube(pts,.0045 if i==3 else .012,c,'chest',8)
    box((-.058,-.111,1.443),(.064,.023,.041),orange,'chest',(0,-24,-20))
    for j in range(2):box((-.067+j*.017,-.124-j*.004,1.441+j*.007),(.008,.007,.022),gold,'chest',(0,-24,-20))
    # Flexible split at mid-back
    m.mat='Fiber'
    for i in (-1,1):
        m.tube([(i*.021,.108,1.46),(i*.019,.144,1.404),(i*.024,.156,1.305),(i*.028+.012,.15,1.24),(i*.026+.025,.154,1.19)], [.016,.017,.016,.014,.012],teal if i==1 else orange,['chest','tab',mix('tab','tail',.5),'tail','tail'],8)
    box((.025,.155,1.19),(.084,.028,.027),ink,'tail')
    box((.025,.171,1.19),(.042,.008,.009),aqua,'tail')
    # belt
    m.mat='Trim'
    cuff((0,.007,1.016),(.168,.131),.077,rubber,waist,32,e=.83)
    for j in [-1,1]:cuff((0,.007,1.016+j*.033),(.164,.128),.009,seam,waist,32,e=.83)
    box((0,-.132,1.016),(.114,.032,.069),slate,'pelvis')
    box((0,-.15,1.016),(.087,.014,.048),dark,'pelvis')
    for s in (-1,1):
        box((s*.022,-.159,1.016),(.013,.005,.033),aqua,'pelvis',(0,s*24,0))
        box((s*.118,-.09,1.016),(.042,.043,.091),teal,'pelvis',(0,0,s*37))
        box((s*.118,-.111,1.016),(.025,.025,.023),pearl,'pelvis',(0,0,s*37))
        box((s*.094,.11,1.008),(.076,.056,.082),blue,'pelvis',(0,0,-s*25))
        box((s*.094,.13,1.026),(.082,.036,.034),slate,'pelvis',(0,0,-s*25))
    box((-.184,.015,.962),(.067,.104,.123),navy,'pelvis',(0,-10,0))
    box((-.215,.015,.989),(.028,.115,.051),teal,'pelvis',(0,-10,0))
    box((-.23,.015,.99),(.013,.035,.021),orange,'pelvis')
def leg(s,d):
    t,k,f,j=[b+d for b in ('thigh','shin','foot','toe')]
    def wt(v):
        z=v[2]
        if z>.84:return mix(t,'pelvis',(z-.85)/.146)
        if z<.18:return mix(f,k,(z-.056)/.104)
        return mix(k,t,(z-.444)/.14)
    m.mat='Fiber'
    rows=[(.071,.044,.053,.11,.0),(.103,.04,.05,.11,.0),(.16,.041,.046,.11,.0),
          (.204,.042,.049,.11,.0),(.27,.05,.058,.111,.008),(.342,.064,.073,.11,.014),
          (.383,.066,.074,.11,.007),(.422,.061,.065,.11,-.006),(.463,.055,.057,.108,-.023),
          (.496,.059,.059,.106,-.034),(.515,.063,.064,.105,-.035),(.543,.064,.067,.105,-.03),
          (.575,.064,.071,.105,-.024),(.63,.074,.082,.107,-.015),(.711,.085,.098,.104,-.01),
          (.787,.093,.104,.099,.0),(.859,.096,.112,.094,.009),(.908,.096,.109,.089,.009),
          (.948,.089,.107,.087,.013),(.986,.07,.092,.086,.011),(1.004,.05,.074,.086,.011)]
    rows=[(z,a,b,s*x,y) for z,a,b,x,y in rows]
    form(rows,rubber,wt,24)
    def line(lo,hi,profile,col,off=.002):
        patch(rows,[(z,s*(lo+a),s*(hi+a)) for z,a in profile],col,wt,9,offset=off)
    side=[(.575,.3),(.63,.1),(.711,-.15),(.787,-.26),(.859,-.35),(.908,-.22),(.948,-.12)]
    line(.65,2.38,side,blue)
    line(.85,.96,side,teal,.004)
    line(1.05,1.145,side,slate,.0045)
    line(1.95,2.03,side,ink,.004)
    line(.14,.28,[(.27,.1),(.342,.3),(.383,.5),(.422,.83),(.463,1.04),(.496,1.05),(.515,1.05)],teal)
    if s==1:
        for i in range(3):
            z=.72+i*.029
            patch(rows,[(z,s*.52,s*.67),(z+.018,s*.465,s*1.52),(z+.027,s*1.28,s*1.53)],gold if i==0 else pearl,wt,6,offset=.005)
    else:
        for z,dp in [(.775,.05),(.699,.025)]:
            _,rx,ry,x,y=centerline(rows,z)
            cuff((x,y,z),(rx+.007,ry+.006),dp,ink,t,24,e=.91)
            box((-.183,-.062,z),(.042,.027,dp*.95),slate,t,(0,-5,-45))
        box((-.194,.007,.739),(.047,.132,.137),blue,t,(0,-4,0))
        box((-.217,.007,.74),(.025,.114,.11),navy,t,(0,-4,0))
        box((-.233,.006,.764),(.008,.085,.017),aqua,t)
    m.mat='Armor'
    cuff((.105*s,-.029,.514),(.067,.07),.077,ink,wt,16)
    box((.105*s,-.092,.519),(.103,.059,.127),slate,k,(-5,0,0),.59)
    box((.105*s,-.121,.523),(.082,.019,.106),white if s==-1 else navy,k,(-5,0,0),.62)
    box((.105*s,-.133,.533),(.054,.01,.012),orange if s<0 else aqua,k,(-5,0,0))
    box((.109*s,-.053,.341),(.088,.04,.208),navy,k,(4,0,0),.66)
    box((.109*s,-.074,.34),(.061,.016,.185),slate if s==1 else pearl,k,(4,0,0),.74)
    for i in range(3):
        box((s*.109,-.081-i*.0015,.353+i*.022),(.041,.006,.006),ink,k,(4,0,0))
    # Articulated ankle and segmented outsole with rolled front
    m.mat='Fiber'
    cuff((.11*s,.001,.20),(.059,.069),.091,blue,k,20)
    cuff((.11*s,.001,.236),(.059,.07),.021,white,k,20)
    cuff((.11*s,.001,.212),(.061,.072),.012,aqua,k,20)
    cuff((.11*s,0,.146),(.057,.062),.054,ink,wt,20)
    def bootw(v):return mix(f,j,(-v[1]-.083)/.072)
    x=s*.11
    for z,b,ma in [(.0,.017,dark),(.017,.015,pearl),(.032,.009,navy)]:
        cuff((x,-.065,z+b/2),(.065,.14),b,ma,bootw,24,e=.53)
    boot=[(.034,.064,.139,-.065),(.051,.064,.14,-.066),(.068,.063,.136,-.066),(.081,.061,.116,-.052),(.104,.056,.084,-.023),(.13,.053,.066,-.004),(.171,.052,.059,.001)]
    form([(z,a,b,x,y) for z,a,b,y in boot],ink,bootw,24,.65)
    box((x,-.166,.068),(.112,.09,.028),navy,j,(6,0,0))
    box((x,-.19,.075),(.081,.03,.021),pearl,j,(6,0,0))
    for i in range(3):
        box((x,-.123+i*.023,.097+i*.015),(.103,.031,.014),white if i==2 else slate,f,(27,0,s*7))
    m.mat='Trim'
    for side in (-1,1):
        m.ell((x+side*.053,0,.115),(.012,.036,.034),teal,f,12,6)
        m.ell((x+side*.062,0,.115),(.007,.019,.019),gold,f,10,5)
    box((x,.065,.11),(.063,.022,.104),navy,f)
    box((x,.078,.115),(.041,.008,.027),aqua,f)
def arm(s,d):
    a,e,f,cl=[x+d for x in ('arm','forearm','hand','clavicle')]
    def w(v):
        z=v[2]
        if z>1.3:return mix(a,cl,(z-1.339)*4.7+(.205-s*v[0])*2.4)
        if z<.957:return mix(f,e,(z-.826)/.073)
        return mix(e,a,(z-1.055)/.116)
    rows=[(.834,.025,.031,.324),(.865,.029,.035,.32),(.899,.032,.037,.315),(.956,.038,.045,.304),(1.021,.048,.052,.296),(1.057,.046,.049,.291),(1.088,.04,.044,.285),(1.11,.041,.045,.282),(1.129,.043,.045,.277),(1.161,.046,.049,.268),(1.214,.052,.059,.255),(1.266,.055,.063,.24),(1.31,.058,.064,.23),(1.348,.064,.072,.219),(1.393,.069,.076,.209),(1.427,.057,.064,.206),(1.45,.026,.037,.202)]
    rows=[(z,x,y,s*cx,0) for z,x,y,cx in rows]
    m.mat='Soft' if s==1 else 'Fiber'
    form(rows,tan if s==1 else rubber,w,20)
    # Technical raglan sleeve with shoulder pad, ID stripes
    m.mat='Fiber'
    sleeve=[(1.209 if s==1 else 1.18,.06,.067,.253),(1.235,.065,.074,.249),(1.277,.067,.077,.242),(1.305,.071,.077,.235),(1.344,.08,.084,.226),(1.39,.084,.093,.211),(1.422,.079,.089,.207),(1.448,.064,.077,.197),(1.466,.043,.054,.193),(1.47,.014,.026,.18)]
    sleeve=[(z,x,y,cx*s,0) for z,x,y,cx in sleeve]
    form(sleeve,navy,w,24)
    patch(sleeve,[(z,s*a,s*b) for z,a,b in [(1.277,1.3,1.74),(1.305,.47,2.2),(1.344,-.1,2.5),(1.39,-.55,2.83),(1.422,-.5,2.8),(1.448,-.3,2.9),(1.466,-.28,3.0)]],white,w,18,offset=.0058)
    cuff((s*.251,0,1.221),(.069,.075),.037,dark,a,20,-s*.28)
    cuff((s*.252,0,1.213),(.07,.077),.013,orange if s==1 else aqua,a,20,-s*.28)
    m.mat='Trim'
    m.ell((s*.289,0,1.382),(.014,.059,.06),teal,w((s*.29,0,1.382)),16,7,(0,s*12,0))
    for i in range(2):
        box((s*.304,0,1.371+i*.021),(.013,.072-i*.019,.01),aqua if i else white,w((s*.29,0,1.382)),(19,s*12,0))
    if s==1:
        m.mat='Fiber'
        cuff((.313,0,.91),(.041,.045),.061,navy,e,20,-.16)
        cuff((.317,0,.884),(.042,.046),.014,gold,e,20,-.16)
        for i in range(3):
            box((.353,-.007,.905+i*.011),(.009,.027,.005),aqua if i==2 else pearl,e,(0,-7,0))
    else:
        m.mat='Armor'
        sleeve=[(.848,.041,.047,-.322,0),(.865,.049,.05,-.321,0),(.942,.058,.057,-.31,0),(1.028,.063,.069,-.296,0),(1.071,.053,.056,-.287,0)]
        form(sleeve,slate,e,16,.68)
        patch(sleeve,[(z,-2.32,-.4) for z,*_ in sleeve],pearl,e,12,.68,.003)
        for i in range(3):
            cuff((-.285-i*.002,0,1.075-i*.018),(.057+i*.004,.061+i*.004),.012,ink,e,16,.146)
        m.ell((-.319,0,1.111),(.019,.046,.045),ink,w((-.319,0,1.111)),16,8)
        m.ell((-.332,0,1.111),(.013,.032,.031),pearl,w((-.319,0,1.111)),14,7)
        m.ell((-.342,0,1.111),(.006,.019,.019),aqua,w((-.319,0,1.111)),12,6)
        for i in range(3):box((-.307+i*.005,-.065,.975+i*.021),(.058,.018,.01),aqua if i==0 else dark,e,(0,9,0))
        cuff((-.322,0,.868),(.05,.058),.044,dark,e,16)
        cuff((-.322,0,.854),(.051,.059),.011,aqua,e,16)
        box((-.375,.0,.894),(.042,.063,.116),navy,e,(0,5,0))
        box((-.379,.0,.845),(.041,.044,.021),aqua,'emitter')
        # Recessed graphic light fin, keyed by its own carrier bone.
        form([(.845,.002,.003,-.381,0),(.905,.006,.022,-.381,0),(.953,.007,.021,-.379,0),(1.012,.007,.014,-.369,0),(1.033,.003,.006,-.362,0)],aqua,'blade',6,.58,False)
        box((-.386,0,.92),(.01,.012,.121),teal,'blade')
    m.mat='Fiber'
    m.ell((s*.322,0,.852),(.029,.033,.031),ink,'wristRoll'+d,16,8)
    palm=[(.755,.014,.036),(.77,.021,.047),(.794,.025,.05),(.821,.024,.044),(.841,.026,.036),(.865,.027,.033)]
    form([(z,x,y,s*.322,0) for z,x,y in palm],ink,w,16,.8)
    box((s*.344,.001,.806),(.013,.065,.056),slate if s>0 else pearl,f,(0,0,0),.5)
    box((s*.352,.001,.808),(.005,.028,.012),aqua,f)
    for i,name in enumerate(digits):
        kn=[name+str(k)+d for k in (1,2,3)]
        joints=[pos(b) for b in kn]+[rig.tips[kn[-1]]]
        r=[.014,.011,.0115,.0105,.0095][i]
        pts=[joints[0].lerp(joints[1],-.26)]
        weights=[f]
        radii=[r]
        for j,b in enumerate(kn):
            for u,rad in [(0,.98),(.33,.91),(.83,.85)]:
                pts.append(joints[j].lerp(joints[j+1],u))
                weights.append(mix(kn[j-1] if j else f,b,.57) if not u else b)
                radii.append(r*rad*(1-.07*j))
        pts.append(joints[-1]);weights.append(kn[-1]);radii.append(.47*r)
        m.tube(pts,radii,tan if s==1 else blue,weights,9)
        m.tube(pts[:4],[r*1.08,r*1.14,r*1.09,r],navy if s==1 else slate,weights[:4],9)
        if s<0:m.ell(joints[1]+V((s*r*.77,0,0)),(.003,.007,.007),pearl,kn[1],8,5)
def props():
    m.mat='Trim'
    for b,col in [('cell',gold),('beacon',teal)]:
        x,y,z=pos(b)
        m.ell((x,y,z),(.031,.039,.037),ink,b,16,10)
        cuff((x,y,z),(.035,.042),.037,col,b,12)
        for side in [-1,1]:
            cuff((x,y,z+side*.019),(.035,.041),.007,pearl,b,12)
        m.ell((x+.03*(1 if x>0 else -1),y,z),(.011,.023,.023),navy,b,12,6)
        m.ell((x+.038*(1 if x>0 else -1),y,z),(.006,.013,.013),aqua,b,10,6)
        if b=='beacon':
            cuff((x,y,z-.03),(.04,.04),.014,rubber,b,12)
            cuff((x,y,z+.031),(.021,.021),.016,aqua,b,12)
def build(mesh):
    global m
    m=mesh
    torso()
    for s,d in sides:
        leg(s,d);arm(s,d)
    props()
    m.mat='Soft'
