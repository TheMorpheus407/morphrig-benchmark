"""An original pressure-suit operative. Dimensions and rest landmarks in Blender meters.
All surfaces are constructed from sections, shaped patches and local profiles.
"""
from pathlib import Path
from math import pi, sin, cos, exp, sqrt, atan2, ceil, floor, acos
import json
import shutil
import subprocess
import bpy
from mathutils import Vector

TAU = 2*pi
SLOTS = ["M_Skin","M_Textile","M_Ceramic","M_Alloy","M_Optics","M_Signal"]
# sRGB, roughness, metalness, procedural finish
FIN = {
    "skin":(0,"B8795F",.48,0,"skin"),"lid":(0,"B67660",.46,0,"skin"),
    "lips":(0,"965348",.40,0,"skin"),"upperlip":(0,"7D4442",.45,0,"skin"),
    "ear":(0,"9C5F53",.54,0,"skin"),"mouth":(0,"331E25",.66,0,"matte"),
    "tongue":(0,"BA6969",.36,0,"skin"),
    "knit":(1,"183539",.73,0,"weave"),"rib":(1,"233136",.7,0,"rib"),
    "suit":(1,"24464B",.62,0,"weave"),"tape":(1,"46565A",.63,.04,"weave"),
    "web":(1,"323A3B",.81,0,"belt"),"lining":(1,"986746",.59,.01,"leather"),
    "rubber":(1,"172428",.68,0,"grain"),"piping":(1,"82908B",.63,.02,"weave"),
    "shell":(2,"D5CBB3",.34,.18,"paint"),"champagne":(2,"A49D89",.44,.18,"paint"),
    "slate":(2,"3B5155",.37,.34,"paint"),"ivory":(2,"EDE3CA",.28,.20,"paint"),
    "hair":(1,"202D34",.62,.02,"hair"),"hairlit":(1,"2B3B43",.59,.02,"hair"),
    "hairdark":(1,"142329",.65,.01,"hair"),"brow":(1,"3B302D",.68,0,"hair"),
    "alloy":(3,"657778",.32,.82,"brush"),"bright":(3,"BDC3B7",.24,.83,"brush"),
    "darkmetal":(3,"324245",.36,.73,"brush"),"brass":(3,"BC926B",.39,.69,"brush"),
    "eye":(4,"C6BBA8",.27,0,"matte"),"iris":(4,"37665D",.30,.03,"iris"),
    "rim":(4,"334E4C",.32,.02,"matte"),"black":(4,"161C1D",.32,.05,"matte"),
    "tooth":(4,"E3C6A9",.33,0,"matte"),"signal":(5,"FF662B",.33,.14,"paint")
}
KEYS = [x+'_'+s for x in ['Blink','Squint','BrowUp','BrowDown','Cheek','Smile','Frown'] for s in ['L','R']]+['JawOpen','LipSeal','LipWide','Pucker','Funnel','TongueTip','V_MBP','V_FV','V_AA','V_EE','V_OO','V_TH','V_C']
def clamp(x,a=0,b=1):return min(b,max(a,x))
def lerp(a,b,t):return a+(b-a)*t
def v(a):return Vector(a)
def tup(a):return tuple(a)
def mx(a,b,k):return v(a).lerp(v(b),k)
def ga(x,c,r):return exp(-((x-c)/r)**2)
def wmix(a,b,k):
    if isinstance(a,str): a={a:1}
    if isinstance(b,str): b={b:1}
    k=clamp(k); ws={n:a.get(n,0)*(1-k)+b.get(n,0)*k for n in a.keys()|b.keys()}
    return {n:f for n,f in ws.items() if f>.00001}
def zweight(z, seq):
    if z<=seq[0][0]:return seq[0][1]
    for (p,a),(q,b) in zip(seq,seq[1:]):
        if z<=q:return wmix(a,b,(z-p)/(q-p))
    return seq[-1][1]
def profile(rows,h):
    if h<=rows[0][0]:return rows[0][1:]
    for a,b in zip(rows,rows[1:]):
        if h<=b[0]:return [lerp(a[i],b[i],(h-a[0])/(b[0]-a[0])) for i in range(1,len(a))]
    return rows[-1][1:]
class Mesh:
    def __init__(self,lod):
        self.lod=lod; self.v=[];self.w=[];self.d=[];self.faces=[];self.uv=[];self.charts={};self.mats=[]
    def n(self,x):return max(4,[x,int(x*.73),int(x*.33)][self.lod])
    def vert(self,pos,bone,delta=None):
        self.v.append(tup(pos));self.w.append(bone if isinstance(bone,dict) else {bone:1});self.d.append(delta or {})
        return len(self.v)-1
    def chart(self,name,fin,w,h):
        self.charts[name]=(fin,max(.009,w),max(.009,h))
    def face(self,inds,uvs,chart):
        self.faces.append(tuple(inds));self.uv.append((chart,uvs));self.mats.append(FIN[self.charts[chart][0]][0])
    def grid(self,name,fin,rows,w,h,closed=True,reverse=False,cap=True):
        """Rows of existing indices. Planar terminals receive independent UV charts."""
        self.chart(name,fin,w,h)
        nr=len(rows);n=len(rows[0]);nc=n if closed else n-1
        for j in range(nr-1):
            for i in range(nc):
                k=(i+1)%n
                idx=[rows[j][i],rows[j][k],rows[j+1][k],rows[j+1][i]]
                uv=[(i/nc,j/(nr-1)),((i+1)/nc,j/(nr-1)),((i+1)/nc,(j+1)/(nr-1)),(i/nc,(j+1)/(nr-1))]
                self.face(idx[::-1] if reverse else idx,uv[::-1] if reverse else uv,name)
        if not closed or not cap:return
        for j,ln in [(0,'a'),(-1,'b')]:
            cname=name+'.'+ln;self.chart(cname,fin,w/pi,w/pi)
            ids=rows[j];uv=[(.5+.47*cos(TAU*i/n),.5+.47*sin(TAU*i/n)) for i in range(n)]
            if (j==0)!=reverse:ids=ids[::-1];uv=uv[::-1]
            self.face(ids,uv,cname)
    def tube(self,name,fin,points,radii,bone,n=12,axis=(1,0,0),flat=False,phase=0,cap=True):
        """Section axes are transported along the path. First/second radii correspond to axis and binormal."""
        rows=[];n=self.n(n)
        for j,(p,r) in enumerate(zip(points,radii)):
            p=v(p);d=(v(points[min(j+1,len(points)-1)])-v(points[max(j-1,0)])).normalized()
            basis=v(axis)-d*v(axis).dot(d)
            if basis.length<.001:basis=v((0,1,0))-d*d.y
            e=basis.normalized();f=d.cross(e).normalized()
            if isinstance(r,(float,int)):r=(r,r)
            ids=[];bw=bone[j] if isinstance(bone,list) else bone
            for i in range(n):
                a=TAU*i/n+phase;pos=p+e*r[0]*cos(a)+f*r[1]*sin(a)
                ids.append(self.vert(pos,bw))
            rows.append(ids)
        radi=[max(r) if isinstance(r,(list,tuple)) else r for r in radii]
        self.grid(name,fin,rows,TAU*sum(radi)/len(radi),sum((v(a)-v(b)).length for a,b in zip(points,points[1:])),cap=cap)
        return rows
    def loopbody(self,name,fin,sections,bone,n=32,power=1):
        rows=[];n=self.n(n)
        for z,x,y,rx,ry in sections:
            ids=[];bw=bone(z) if callable(bone) else bone
            for i in range(n):
                a=TAU*i/n-pi;c=cos(a);s=sin(a)
                ids.append(self.vert((x+rx*(1 if s>=0 else -1)*abs(s)**power,y-ry*(1 if c>=0 else -1)*abs(c)**power,z),bw))
            rows.append(ids)
        self.grid(name,fin,rows,TAU*sum(max(row[3:]) for row in sections)/len(rows),sections[-1][0]-sections[0][0])
        return rows
    def ball(self,name,fin,c,r,bone,n=18,m=10):
        c=v(c);nv=self.n(n);mv=max(3,self.n(m));rows=[]
        for j in range(1,mv):
            f=pi*j/mv-pi/2
            rows.append([self.vert(c+v((r[0]*cos(f)*sin(t*TAU/nv),-r[1]*cos(f)*cos(t*TAU/nv),r[2]*sin(f))),bone) for t in range(nv)])
        self.grid(name,fin,rows,TAU*max(r[:2]),pi*r[2],cap=False)
        for j,sg in [(0,-1),(-1,1)]:
            center=self.vert(c+v((0,0,r[2]*sg)),bone);key=name+str(sg);self.chart(key,fin,r[0],r[1])
            for i in range(nv):
                k=(i+1)%nv;ids=[rows[j][i],rows[j][k],center];uv=[(.5+.47*cos(TAU*q/nv),.5+.47*sin(TAU*q/nv)) for q in (i,k)]+[(.5,.5)]
                self.face(ids if sg>0 else ids[::-1],uv if sg>0 else uv[::-1],key)
    def plate(self,name,fin,outline,depth,bone,bevel=.10):
        """Beveled planar patch. The supplied silhouette follows the surface of the garment."""
        points=[v(p) for p in outline];c=sum(points,v((0,0,0)))/len(points);d=v(depth)
        ring=[]
        for shift,scale in [(d*.47,1-bevel*.4),(d*.27,1),(d*-.26,1),(d*-.50,1-bevel)]:
            ring.append([self.vert(c+(p-c)*scale+shift,bone) for p in points])
        self.grid(name,fin,ring,sum((a-b).length for a,b in zip(points,points[1:]+points[:1])),d.length,cap=False)
        for k,suff in [(0,'under'),(-1,'face')]:
            nm=name+suff
            normal=d.normalized();e=(points[1]-points[0]).normalized();f=normal.cross(e).normalized()
            coords=[((p-c).dot(e),(p-c).dot(f)) for p in points];xx,yy=zip(*coords);w=max(xx)-min(xx);h=max(yy)-min(yy)
            self.chart(nm,fin,w,h);uv=[((x-min(xx))/max(.00001,w),(y-min(yy))/max(.00001,h)) for x,y in coords]
            ids=ring[k];self.face(ids if k==-1 else ids[::-1],uv if k==-1 else uv[::-1],nm)
    def ribbon(self,name,fin,pts,width,bone,depth=.003):
        left=[];right=[]
        for j,p in enumerate(pts):
            d=(v(pts[min(len(pts)-1,j+1)])-v(pts[max(0,j-1)])).normalized()
            across=d.cross(v((0,-1,0))).normalized()*width*.5
            left.append(v(p)+across);right.append(v(p)-across)
        for j in range(len(pts)-1):self.plate(name+str(j),fin,[left[j],left[j+1],right[j+1],right[j]],(0,depth,0),bone[j] if isinstance(bone,list) else bone,.035)

def torso(m):
    body=lambda z:zweight(z,[(.98,'pelvis'),(1.085,'spine'),(1.18,'spine'),(1.285,'chest')])
    def core(rows):return [(z,0,y,rx,ry) for z,y,rx,ry in rows]
    m.loopbody('pressure suit','suit',core([(.87,.011,.125,.079),(.9,.012,.157,.102),(.95,.006,.173,.107),(1.,.006,.170,.108),(1.055,.004,.147,.094),(1.11,.003,.132,.092),(1.16,.005,.133,.091),(1.21,.004,.146,.099),(1.263,.002,.166,.105),(1.315,-.002,.183,.111),(1.363,-.004,.193,.11),(1.408,.001,.188,.096),(1.44,.004,.17,.081),(1.456,.005,.118,.072),(1.467,.005,.076,.063)]),body,48,.91)
    m.loopbody('high mandarin collar','rib',core([(1.427,.004,.100,.079),(1.445,.004,.097,.082),(1.476,.006,.079,.069),(1.499,.008,.067,.06),(1.505,.008,.064,.058)]),lambda z:wmix('chest','neck',clamp((z-1.455)*14)),36)
    m.loopbody('throat','skin',core([(1.475,.008,.057,.049),(1.50,.009,.058,.052),(1.53,.007,.055,.052),(1.57,.004,.051,.052),(1.59,.001,.055,.051)]),lambda z:wmix('neck','head',clamp((z-1.525)*14)),36)
    # Faceted clavicle shell and flexible belly segmentation.
    for s in [-1,1]:
        def shell(name,finish,xz,d=.012,bone='chest'):
            o=[(s*x,y,z) for x,y,z in xz]
            if s==-1:o.reverse()
            m.plate(name+str(s),finish,o,(s*.001,d,0),bone)
        shell('breast foundation','slate',[(.012,-.117,1.397),(.082,-.111,1.443),(.16,-.086,1.425),(.185,-.075,1.393),(.161,-.097,1.298),(.069,-.129,1.263),(.008,-.12,1.286)],.019)
        shell('breast ceramic','shell',[(.016,-.128,1.388),(.079,-.119,1.435),(.154,-.094,1.416),(.177,-.084,1.389),(.15,-.109,1.316),(.068,-.137,1.28),(.018,-.129,1.30)],.012)
        shell('upper trapezoid bevel','ivory',[(.023,-.134,1.388),(.08,-.126,1.424),(.151,-.102,1.409),(.143,-.108,1.399),(.081,-.131,1.414)],.003)
        shell('rib side assembly','rib',[(.16,-.07,1.271),(.128,-.078,1.254),(.11,-.081,1.177),(.129,-.059,1.137),(.153,-.031,1.198)],.009,'spine')
        for k in range(3):
            zz=1.239-k*.042;xx=.121-k*.006
            shell('abdomen armor '+str(k),'slate' if k==2 else 'suit',[(.012,-.102,zz+.012),(xx,-.073,zz+.027),(xx-.006,-.081,zz-.002),(.024,-.106,zz-.019)],.011,body(zz))
        shell('back scapula','champagne',[(.015,.114,1.409),(.11,.098,1.425),(.157,.081,1.396),(.153,.089,1.326),(.071,.111,1.281),(.02,.11,1.295)],-.014)
        for j in range(4):
            z=1.365-j*.014
            m.ribbon('reverse vent'+str(s)+str(j),'darkmetal',[(s*.047,.122,z),(s*.114,.116,z+.015)],.005,'chest',-.003)
    # Reinforced asymmetric harness with two stitches along its length.
    line=[(-.143,-.077,1.445),(-.116,-.116,1.413),(-.067,-.147,1.36),(-.011,-.148,1.306),(.047,-.129,1.25),(.106,-.095,1.181),(.131,-.061,1.123),(.143,-.055,1.059)]
    ws=[body(p[2]) for p in line]
    m.ribbon('crossbody harness','web',line,.034,ws,.006)
    for off in [-.011,.011]:
        m.tube('harness saddle stitch'+str(off),'lining',[(x+off,y-.005,z+off*.8) for x,y,z in line],[.0014]*len(line),ws,7)
    m.plate('harness slider','bright',[(.018,-.15,1.295),(.037,-.145,1.313),(.059,-.139,1.289),(.04,-.143,1.273)],(0,.008,0),'chest')
    m.loopbody('utility web belt','web',core([(1.015,.006,.166,.104),(1.020,.006,.168,.110),(1.053,.006,.161,.106),(1.059,.006,.154,.102)]),'pelvis',44,.84)
    m.plate('buckle chassis','darkmetal',[(-.032,-.111,1.018),(.032,-.111,1.02),(.034,-.111,1.052),(-.033,-.111,1.055)],(0,.012,0),'pelvis')
    m.plate('split tab buckle','shell',[(-.022,-.119,1.025),(.014,-.119,1.026),(.023,-.119,1.037),(.014,-.119,1.046),(-.022,-.119,1.047)],(0,.005,0),'pelvis')
    for s in [-1,1]:
        for j in range(2):
            y=(j-.25)*.075
            m.tube('belt lug'+str((s,j)),'slate',[(s*.152,y,1.021),(s*.154,y,1.052)],[(.014,.013),(.014,.013)],'pelvis',10)
    # A compact heat sink between the shoulder blades.
    m.plate('back cartridge','darkmetal',[(-.055,.112,1.378),(.055,.112,1.378),(.069,.113,1.34),(.05,.122,1.216),(-.036,.122,1.214),(-.062,.113,1.31)],(0,-.034,0),'chest')
    for j in range(5):
        z=1.251+j*.018
        m.ribbon('spinal heat exchanger'+str(j),'alloy',[(-.039,.141,z),(.037,.141,z+.005)],.008,'chest',-.004)
    m.ribbon('spine active indicator','signal',[(-.034,.143,1.35),(-.008,.144,1.351)],.005,'chest',-.004)

def limbs(m):
    from skeleton_schema import BONES
    for side,s in [('L',1),('R',-1)]:
        sf='.'+side
        def name(n):return n+sf
        def q(x,y,z):return(s*x,y,z)
        def paths(p):return[q(*a) for a in p]
        def lens(n):return BONES[n+sf]['head'],BONES[n+sf]['tail']
        thigh='thigh'+sf;shin='shin'+sf;foot='foot'+sf;toe='toe'+sf
        upper='upper_arm'+sf;fore='forearm'+sf;twist='forearm_twist'+sf;hand='hand'+sf
        wt=lambda z:zweight(z,[(.11,wmix(foot,shin,.45)),(.165,shin),(.486,shin),(.537,wmix(shin,thigh,.5)),(.586,thigh),(.863,thigh),(.942,wmix(thigh,'pelvis',.4)),(.984,wmix(thigh,'pelvis',.78))])
        rows=[(.106,.112,.011,.038,.04),(.15,.112,.013,.040,.046),(.226,.113,.018,.045,.049),(.306,.114,.014,.053,.061),(.378,.114,.001,.063,.071),(.431,.113,-.007,.059,.059),(.487,.109,-.023,.051,.054),(.52,.109,-.028,.055,.057),(.544,.109,-.031,.057,.059),(.564,.108,-.028,.058,.056),(.6,.108,-.025,.061,.06),(.66,.111,-.014,.069,.073),(.731,.113,-.006,.077,.084),(.798,.112,.002,.085,.091),(.865,.107,.008,.088,.091),(.925,.102,.01,.087,.09),(.958,.097,.008,.077,.08)]
        m.loopbody(name('knit leggings'),'knit',[(z,s*x,y,rx,ry) for z,x,y,rx,ry in rows],wt,36,.95)
        for k in range(3):
            z=.51+k*.017
            m.ribbon(name('knee flex band '+str(k)),'rib',paths([(.067,-.067,z+.003),(.109,-.090,z),(.151,-.066,z+.003)]),.009,wt(z),.004)
        # Panel embroidery runs along the body contour rather than through the flex crease.
        for k,(start,end) in enumerate([(.595,.87),(.203,.475)]):
            pp=[]
            for j in range(7):
                z=lerp(start,end,j/6);x,y,rx,ry=profile(rows,z)
                pp.append(q(x+rx*.78,y-ry*.60,z))
            m.tube(name('gusset piping '+str(k)),'tape',pp,[.0026]*7,[wt(p[2]) for p in pp],8)
        def plate_local(n,fin,pp,d,b):m.plate(name(n),fin,paths(pp),d,b)
        plate_local('thigh shield','slate',[(.136,-.084,.856),(.166,-.073,.86),(.184,-.041,.815),(.171,-.041,.722),(.147,-.066,.697),(.125,-.083,.732)],(s*.005,.009,0),thigh)
        plate_local('thigh shield inset','suit',[(.138,-.089,.841),(.158,-.079,.842),(.174,-.053,.809),(.163,-.058,.741),(.145,-.073,.72),(.133,-.088,.738)],(s*.002,.004,0),thigh)
        plate_local('floating knee socket','rubber',[(.075,-.074,.576),(.11,-.093,.588),(.147,-.077,.567),(.149,-.076,.529),(.121,-.094,.503),(.084,-.084,.509),(.069,-.075,.54)],(0,.013,0),wt(.533))
        plate_local('kneecap enamel','shell',[(.081,-.086,.568),(.109,-.104,.574),(.14,-.089,.561),(.141,-.09,.535),(.119,-.105,.514),(.093,-.097,.518),(.078,-.087,.541)],(0,.009,0),wt(.535))
        plate_local('knee registration','slate',[(.109,-.109,.565),(.132,-.097,.558),(.132,-.098,.551),(.111,-.11,.556)],(0,.002,0),wt(.535))
        # High ankle, outsole and structured toe with a genuine forefoot bend.
        bootrows=[(.05,.112,.008,.051,.077),(.103,.112,.008,.052,.065),(.146,.112,.014,.049,.06),(.20,.113,.013,.047,.054),(.225,.113,.018,.047,.054)]
        m.loopbody(name('boot shaft'),'rubber',[(z,s*x,y,rx,ry) for z,x,y,rx,ry in bootrows],lambda z:wmix(foot,shin,clamp((z-.08)/.075)),30)
        for k in range(2):
            z=.177+k*.034
            m.loopbody(name('ankle collar '+str(k)),'tape' if k==0 else 'slate',[(z+dz,s*.113,.014,.05,.058) for dz in [0,.009]],shin,28)
        sizes=[(-.21,.029,.052),(-.205,.044,.060),(-.178,.051,.066),(-.132,.052,.076),(-.096,.05,.089),(-.048,.049,.118),(.015,.05,.132),(.061,.046,.108),(.070,.036,.086)]
        for obj,fin,tread in [('boot upper','slate',False),('outsole','rubber',True),('welt','champagne',2)]:
            rr=[];n=m.n(20)
            for y,rx,zh in sizes:
                ids=[];bw=wmix(toe,foot,clamp((y+.147)/.052))
                for i in range(n):
                    a=TAU*i/n;c=cos(a);sn=sin(a)
                    # Sections point toward positive Y; enforce the sole at the ground plane.
                    zlo,zhi=(.0,.023) if tread is True else ((.021,.029) if tread==2 else (.022,zh))
                    z=lerp(zlo,zhi,.5+.5*(1 if sn>0 else -1)*abs(sn)**.65)
                    ids.append(m.vert((s*.112+rx*(1.04 if tread else 1)*(1 if c>0 else -1)*abs(c)**.78,y,z),bw))
                rr.append(ids)
            m.grid(name(obj),fin,rr,.22,.28,reverse=True)
        for k in range(3):
            y=-.076+k*.029;z=.099+k*.012
            m.tube(name('boot closure '+str(k)),'tape',paths([(.075,y,z-.012),(.096,y-.003,z),(.127,y-.003,z+.001),(.148,y,z-.009)]),[.003]*4,foot,8)
        # Upper arm and fabric sleeve cap, with the organic and prosthetic arms asymmetric.
        a,b=map(v,lens('upper_arm'));c=v(BONES[fore]['tail'])
        def seg(n,fin,a,b,rows,bones,axis=(0,1,0),nrad=28):
            pp=[a.lerp(b,t) for t,_,_ in rows];rr=[(r,r2) for _,r,r2 in rows]
            m.tube(name(n),fin,pp,rr,bones,nrad,axis=axis)
        seg('sleeve','suit',a,b,[(-.105,.045,.041),(-.03,.060,.054),(.08,.066,.06),(.17,.068,.058),(.3,.059,.053),(.49,.050,.047),(.64,.046,.043)], [wmix(upper,'clavicle'+sf,k) for k in [.65,.50,.32,.12,0,0,0]])
        seg('sleeve bound edge','rib',a,b,[(.56,.049,.046),(.58,.051,.048),(.657,.047,.044),(.67,.045,.043)],upper)
        seg('upper arm organic' if s==1 else 'sealed upper arm','skin' if s==1 else 'rib',a,b,[(.60,.044,.041),(.70,.046,.042),(.8,.042,.041),(.91,.037,.035),(.97,.035,.034),(1.015,.036,.033)], [wmix(upper,fore,k) for k in [0,0,0,.06,.25,.54]])
        if s==1:
            seg('bare forearm','skin',b,c,[(-.042,.032,.031),(.0,.036,.034),(.07,.04,.038),(.17,.043,.04),(.31,.041,.038),(.50,.033,.032),(.69,.027,.026),(.87,.024,.022),(.97,.024,.020),(1.02,.023,.020)], [wmix(upper,fore,.54),wmix(upper,fore,.64),wmix(upper,fore,.9),fore,fore,wmix(fore,twist,.25),wmix(fore,twist,.50),wmix(fore,twist,.65),wmix(twist,hand,.15),wmix(twist,hand,.30)])
            seg('wrist wrap','tape',b,c,[(.785,.027,.025),(.8,.029,.027),(.88,.027,.025),(.89,.026,.024)],wmix(twist,fore,.45))
        else:
            m.ball(name('black elbow bearing'),'darkmetal',b,(.036,.043,.037),fore,22,12)
            m.tube(name('elbow pivot bolts'),'bright',[(b.x+.007,b.y-.046,b.z),(b.x+.007,b.y+.046,b.z)],[(.016,.016)]*2,fore,16)
            seg('machine carpal core','darkmetal',b,c,[(.064,.035,.035),(.14,.043,.043),(.31,.047,.045),(.75,.036,.036),(.97,.025,.024),(1.03,.024,.023)],fore,nrad=20)
            seg('porcelain vambrace','shell',b,c,[(.18,.045,.044),(.23,.050,.046),(.31,.052,.047),(.57,.044,.039),(.66,.040,.036)],fore,nrad=14)
            seg('machined cuff','alloy',b,c,[(.66,.042,.038),(.69,.042,.038),(.73,.039,.036)],fore,nrad=16)
            for k in range(3):
                t=.78+k*.065
                seg('servo ring'+str(k),'bright' if k==0 else 'alloy',b,c,[(t,.034-k*.003,.034-k*.003),(t+.018,.034-k*.003,.034-k*.003)],fore,nrad=16)
            # Emitter mounted parallel to the forearm beside the cell latch.
            emission=paths([(.399,-.060,1.086),(.408,-.061,1.058),(.448,-.060,.967),(.458,-.060,.952)])
            m.tube(name('emitter casing'),'darkmetal',emission,[(.015,.014),(.021,.022),(.016,.016),(.014,.014)],fore,12)
            m.tube(name('emitter rim'),'bright',emission[-2:],[.017,.016],fore,12)
            end=v(emission[-1]);dir=(end-v(emission[-2])).normalized()
            m.tube(name('emitter aperture'),'black',[end,end+dir*.0025],[.011,.011],fore,14)
            m.tube(name('emitter plasma'),'signal',[end+dir*.0025,end+dir*.0036],[.006,.006],fore,14)
            # The blade has a central ridge and a hard bevel connecting to a narrow point.
            A=v(BONES['blade']['head']);B=v(BONES['blade']['tail']);offset=v((-.026,.017,.003))
            blade_rows=[]
            for t,width in [(0,.008),(.13,.019),(.48,.015),(.81,.010),(1,.0008)]:
                center=A.lerp(B,t)+offset*(1-t)
                blade_rows.append([m.vert(center+v((-.88*e,.0045*f,.44*e)),'blade') for e,f in [(width,0),(0,1),(-width,0),(0,-1)]])
            m.grid('folding blade','bright',blade_rows,.05,(A-B).length)
            m.tube('blade track','slate',[A+offset*.35,A+offset,B.lerp(A,.69)+offset*.6],[.013,.015,.011],fore,10)
            A=v(BONES['cell']['head']);B=v(BONES['cell']['tail']);shift=v((0,-.026,0))
            m.tube('removable cell','brass',[A+shift,B+shift],[.012,.010],'cell',12)
            m.tube('cell luminous latch','signal',[A+shift,A.lerp(B,.16)+shift],[.0126,.0126],'cell',12)
        # Shoulder cap follows the arm and exposes the fabric flex gusset around the axilla.
        seg('ceramic shoulder base','slate',a,b,[(-.054,.055,.053),(.01,.071,.065),(.09,.073,.070),(.19,.072,.069),(.25,.068,.061)],wmix(upper,'clavicle'+sf,.18),nrad=22)
        seg('ceramic shoulder cap','shell',a,b,[(-.048,.057,.055),(.004,.071,.066),(.07,.075,.071),(.15,.075,.071),(.195,.072,.069)],wmix(upper,'clavicle'+sf,.18),nrad=22)
        seg('shoulder enamel trim','champagne',a,b,[(.172,.074,.070),(.195,.074,.070),(.203,.072,.069)],wmix(upper,'clavicle'+sf,.18),nrad=22)
        for k in range(2):
            m.ribbon(name('shoulder flash '+str(k)),'signal' if k==0 else 'darkmetal',paths([(.205+k*.012,-.068,1.427),(.218+k*.012,-.070,1.405),(.225+k*.012,-.065,1.397)]),.007,upper)
        # Flattened palm contoured along the MCP heads. Phalangeal rings use adjacent joint weights.
        A,B=map(v,lens('hand'))
        seg('articulated palm','skin' if s==1 else 'darkmetal',A,B,[(-.08,.022,.019),(.08,.025,.019),(.36,.032,.0165),(.63,.037,.0155),(.84,.036,.0155),(1.0,.034,.0135),(1.055,.030,.012)], [wmix(fore,hand,.66),wmix(fore,hand,.87),hand,hand,hand,hand,hand],nrad=24)
        if s==-1:
            m.plate(name('metacarpal cover'),'champagne',paths([(.46,-.053,.938),(.461,-.012,.938),(.487,-.005,.89),(.49,-.058,.883)]),(s*.012,0,0),hand)
        for label,r in [('thumb',.0103),('index',.0098),('middle',.0101),('ring',.0093),('pinky',.0084)]:
            names=[label+'.%02d'%i+sf for i in [1,2,3]];joints=[v(BONES[n]['head']) for n in names]+[v(BONES[names[-1]]['tail'])]
            pp=[];rr=[];ww=[]
            for j in range(3):
                old=names[j-1] if j else hand
                for t,frac in [(0,1.),(.19,1.01),(.65,.89),(.89,.91)]:
                    pp.append(joints[j].lerp(joints[j+1],t));rr.append((r*(1-j*.12)*frac,r*(1-j*.12)*frac*.92))
                    ww.append(wmix(old,names[j],.52 if t==0 else .90) if t<.2 else wmix(names[j],names[min(2,j+1)],.16 if t>.8 else 0))
            pp.extend([joints[3],joints[3]+(joints[3]-joints[2]).normalized()*.003]);rr.extend([(r*.59,r*.57),(r*.25,r*.24)]);ww.extend([names[2],names[2]])
            m.tube(name(label+' phalanges'),'skin' if s==1 else 'alloy',pp,rr,ww,14,axis=(1,0,0))
            for j in (1,2) if s==-1 else ():
                A=joints[j];B=joints[j+1];m.tube(name(label+' knuckle'+str(j)),'darkmetal',[A.lerp(B,.03),A.lerp(B,.23)],[r*(1-j*.12)*1.04]*2,names[j],12)
            A=joints[2];B=joints[3];P=A.lerp(B,.55)+v((s*r*.69,0,.001))
            m.ball(name(label+' nail'),'upperlip' if s==1 else 'champagne',P,(r*.20,r*.53,r*.64),names[2],12,6)
    # Detachable navigator and two-joint tether.
    a=v(BONES['beacon']['head']);b=v(BONES['beacon']['tail']);off=v((.009,0,0))
    m.tube('survey beacon casing','darkmetal',[a+off,a.lerp(b,.1)+off,a.lerp(b,.82)+off,b+off],[(.024,.027),(.029,.031),(.028,.031),(.023,.026)],'beacon',12)
    m.tube('survey beacon cap','shell',[b+off,b+off+v((0,0,.008))],[(.024,.027),(.019,.022)],'beacon',12)
    m.ball('survey beacon optic','signal',b+off+v((0,0,.009)),(.011,.011,.007),'beacon',14,8)
    m.tube('tether sleeve','rib',[(.115,.098,1.395),(.122,.119,1.36),(.13,.12,1.30),(.13,.131,1.262),(.12,.128,1.212)],[.006,.008,.007,.006,.004],['cable.01','cable.01',wmix('cable.01','cable.02',.5),'cable.02','cable.02'],12)
    m.tube('tether ferrule','brass',[(.121,.129,1.218),(.120,.128,1.208)],[.006,.005],'cable.02',12)

HEAD=[(1.551,.019,-.041,.037),(1.556,.035,-.027,.064),(1.565,.048,-.014,.080),(1.582,.06,-.004,.089),(1.603,.068,.000,.094),(1.628,.075,.005,.100),(1.65,.082,.008,.104),(1.67,.084,.010,.103),(1.685,.084,.010,.102),(1.702,.083,.009,.102),(1.731,.081,.011,.099),(1.753,.075,.014,.091),(1.77,.060,.014,.073),(1.783,.032,.014,.044),(1.787,.008,.014,.013)]
def skinpoint(t,z):
    rx,cy,ry=profile(HEAD,z);s=sin(t);c=cos(t);x=rx*s
    # Planar cheek and temple transitions with an integrated bridge, tip, alae and philtrum.
    y=cy-ry*(1 if c>=0 else -1)*abs(c)**.74
    front=clamp(c*2)
    nose= .018*ga(x,0,.012)*ga(z,1.664,.034)+.031*ga(x,0,.014)*ga(z,1.645,.012)
    wing=.015*ga(abs(x),.012,.007)*ga(z,1.640,.006)
    brow=.0065*ga(abs(x),.034,.025)*ga(z,1.704,.009)
    cheeks=.010*ga(abs(x),.044,.021)*ga(z,1.653,.016)
    socket=.0075*ga(abs(x),.034,.021)*ga(z,1.680,.011)
    muzzle=.005*ga(x,0,.032)*ga(z,1.614,.012)+.0018*ga(abs(x),.004,.0025)*ga(z,1.626,.007)
    chin=.003*ga(x,0,.030)*ga(z,1.578,.012)
    return v((x,y+front*(-nose-wing-brow-cheeks+socket-muzzle-chin),z))
def face_at(x,z):
    from math import asin
    rx=profile(HEAD,z)[0];return skinpoint(asin(clamp(x/rx,-.996,.996)),z)
def face_delta(p):
    x,y,z=p;side='L' if x>=0 else 'R';f=clamp((-y-.018)/.06);a=abs(x)
    w=f*ga(a,.030,.020)*ga(z,1.61,.027);ch=f*ga(a,.045,.026)*ga(z,1.642,.018)
    b=f*ga(a,.034,.029)*ga(z,1.702,.012)
    jaw=f*ga(x,0,.055)*clamp((1.623-z)/.022)
    return {'Smile_'+side:(.003* (1 if x>0 else -1)*w,-.001*w,.009*w),'Frown_'+side:(0,.0005*w,-.006*w),'Cheek_'+side:(0,-.003*ch,.004*ch),'BrowUp_'+side:(0,0,.012*b),'BrowDown_'+side:(0,-.001*b,-.006*b),'JawOpen':(0,.0008*jaw,-.014*jaw),'V_AA':(0,.0007*jaw,-.013*jaw),'V_OO':(0,0,-.005*jaw),'Funnel':(0,0,-.006*jaw),'V_EE':(0,0,-.003*jaw),'V_TH':(0,0,-.005*jaw),'V_C':(0,0,-.003*jaw)}
def faceweight(p):
    return wmix('head','jaw',clamp((1.62-p[2])/.059)*clamp((-p[1]-.003)/.064)*.80)
def fvert(m,p,d=None):
    return m.vert(p,faceweight(p),face_delta(p) if d is None else d)
def mixdelta(a,b,t):
    zero=v((0,0,0));return {n:tup(mx(a.get(n,zero),b.get(n,zero),t)) for n in a.keys()|b.keys()}
def head(m):
    # Rectangular openings in a continuous cylindrical head feed concentric mouth and lid loops.
    tc=[-pi,-1.6,-.84,-.48,-.082,0,.082,.48,.84,1.6,pi]
    th=[]
    for a,b in zip(tc,tc[1:]):
        n=max(1,round((b-a)*[15,11,8][m.lod]))
        th.extend(lerp(a,b,i/n) for i in range(n))
    th.append(pi)
    zs=[1.551,1.554,1.558,1.565,1.574,1.584,1.593,1.603,1.613,1.6225,1.628,1.633,1.637,1.641,1.645,1.65,1.656,1.661,1.667,1.675,1.683,1.691,1.698,1.703,1.710,1.718,1.733,1.748,1.76,1.771,1.78,1.787]
    holes=[('mouth',-.48,.48,1.593,1.6225),('L',.082,.84,1.661,1.698),('R',-.84,-.082,1.661,1.698)]
    holes=[(n,min(range(len(th)),key=lambda p:abs(th[p]-a)),min(range(len(th)),key=lambda p:abs(th[p]-b)),zs.index(c),zs.index(d)) for n,a,b,c,d in holes]
    nv=len(th)-1;skull_indices={};m.chart('cranium','skin',.54,.245)
    def ind(j,i):
        key=(j,i%nv)
        if key not in skull_indices:skull_indices[key]=fvert(m,skinpoint(th[i%nv],zs[j]))
        return skull_indices[key]
    for j in range(len(zs)-1):
        for i in range(nv):
            if any(ai<=i<bi and aj<=j<bj for _,ai,bi,aj,bj in holes):continue
            cc=[(j,i),(j,i+1),(j+1,i+1),(j+1,i)]
            m.face([ind(y,x) for y,x in cc],[((th[x]+pi)/TAU,(zs[y]-zs[0])/(zs[-1]-zs[0])) for y,x in cc],'cranium')
    for j in [0,len(zs)-1]:
        nm='cranium terminal'+str(j);m.chart(nm,'skin',.04,.04)
        m.face([ind(j,i) for i in range(nv)],[(.5+.46*sin(th[i]),.5+.46*cos(th[i])) for i in range(nv)],nm)
    for name,ai,bi,aj,bj in holes:
        # Perimeter order bottom, right, top, left. The polar angle of the rectangle
        # is retained for matching a shaped ellipse, with extra loops for soft tissue.
        border=[(aj,i) for i in range(ai,bi)]+[(j,bi) for j in range(aj,bj)]+[(bj,i) for i in range(bi,ai,-1)]+[(j,ai) for j in range(bj,aj,-1)]
        rings=[[ind(j,i) for j,i in border]]
        if name=='mouth':
            for k in range(1,5):
                row=[]
                for j,i in border:
                    t=atan2(2*(zs[j]-zs[aj])/(zs[bj]-zs[aj])-1,2*(th[i]-th[ai])/(th[bi]-th[ai])-1)
                    xx=cos(t);zz=sin(t);outer=skinpoint(th[i],zs[j])
                    height=(.006 if zz>=0 else .0072)
                    cupid= (.0019*ga(abs(xx),.32,.17)-.0010*ga(xx,0,.22)) if zz>0 else 0
                    baseline=1.6092+.0017*abs(xx)**1.7+.0004*ga(xx,0,.27)
                    lip=face_at(.0265*xx,baseline+height*zz+cupid);lip.y-=.0033*(1-.53*abs(xx))
                    seam=face_at(.0247*xx,baseline+zz*.00010);seam.y-=.0054*(1-abs(xx)**1.6)
                    if k==1:p=outer.lerp(lip,.63);intensity=.37
                    elif k==2:p=lip;intensity=.86
                    elif k==3:p=lip.lerp(seam,.53);p.y-=.0023*(1-abs(xx)**1.5);intensity=.99
                    else:p=seam;intensity=1
                    delta=face_delta(p)
                    lower=clamp((-zz)*3);upper=clamp(zz*3);mid=(1-abs(xx)**2)**.8;side='L' if xx>=0 else 'R';sg=1 if xx>=0 else -1
                    shape={
                        'JawOpen':(0,.002*lower,-.022*lower*mid+.0014*upper*mid),
                        'LipSeal':(0,-.002*mid,(-.0016*upper+.002*lower)*mid),
                        'LipWide':(.008*xx,-.001,0),'Pucker':(-.0115*xx,-.011*mid,.001*(lower-upper)*mid),
                        'Funnel':(-.010*xx,-.010*mid,(-.011*lower+.005*upper)*mid),
                        'Smile_'+side:(sg*.0065*abs(xx),.001*abs(xx),.010*abs(xx)**1.3),
                        'Frown_'+side:(-sg*.001*abs(xx),0,-.007*abs(xx)**1.4),
                        'V_MBP':(0,-.003*mid,(.0015*lower-.0012*upper)*mid),
                        'V_FV':(.002*xx,.0028*lower*mid,.0033*lower*mid+.003*upper*mid),
                        'V_AA':(.002*xx,.001*lower,-.020*lower*mid+.002*upper*mid),
                        'V_EE':(.008*xx,-.001*mid,(-.0065*lower+.0022*upper)*mid),
                        'V_OO':(-.012*xx,-.010*mid,(-.013*lower+.004*upper)*mid),
                        'V_TH':(0,-.002*mid,(-.009*lower+.0018*upper)*mid),
                        'V_C':(.003*xx,-.001*mid,(-.0055*lower+.001*upper)*mid)}
                    delta=mixdelta(delta,delta|shape,intensity)
                    row.append(fvert(m,p,delta))
                rings.append(row)
            for k in range(4):
                for i in range(len(border)):
                    n=(i+1)%len(border);upper= m.v[rings[k+1][i]][2]>1.611
                    nm='oral loop'+str(k)+('top' if upper else 'bottom')
                    m.chart(nm,'skin' if k<2 else ('upperlip' if upper else 'lips'),.16,.008)
                    m.face([rings[k][i],rings[k][n],rings[k+1][n],rings[k+1][i]],[(i/len(border),0),((i+1)/len(border),0),((i+1)/len(border),1),(i/len(border),1)],nm)
        else:
            sg=1 if name=='L' else -1;cx=.034*sg;cz=1.681;cy=-.073
            rx=.0235;ry=.023;rz=.020
            for k in range(1,5):
                row=[]
                for j,i in border:
                    t=atan2(2*(zs[j]-zs[aj])/(zs[bj]-zs[aj])-1,2*(th[i]-th[ai])/(th[bi]-th[ai])-1)
                    ca=cos(t);sa=sin(t);outer=skinpoint(th[i],zs[j])
                    dx=.0200*ca;upper=sa>=0
                    dz=(.0058 if upper else .0050)*sa*(.78+.22*abs(sa))+.0017*sg*ca
                    ex=cx+dx;ez=cz+dz
                    def eyelid_y(x,z):
                        e=clamp(1-((x-cx)/rx)**2-((z-cz)/rz)**2)
                        return cy-ry*sqrt(e)-.0007
                    edge=v((ex,eyelid_y(ex,ez),ez))
                    skirt=edge.copy();skirt.x+=.0015*ca;skirt.z+=(.0058 if upper else .0042)*sa
                    skirt.y=min(face_at(skirt.x,skirt.z).y-.0005,eyelid_y(skirt.x,skirt.z))
                    if k==1:p=outer.lerp(skirt,.58);gain=0.07
                    elif k==2:p=skirt;gain=.28
                    elif k==3:p=skirt.lerp(edge,.57);p.y=min(p.y,eyelid_y(p.x,p.z));gain=.65
                    else:p=edge;gain=1
                    delta=face_delta(p);closed_z=cz-.0020*(1-abs(ca))+.0017*sg*ca
                    dclose=(closed_z-ez)*gain
                    delta['Blink_'+name]=(0,min(0,eyelid_y(ex,closed_z)-eyelid_y(ex,ez))*gain-.00045*abs(sa)*gain,dclose)
                    delta['Squint_'+name]=(0,-.0007*abs(sa)*gain,dclose*(.32 if upper else .85))
                    row.append(fvert(m,p,delta))
                rings.append(row)
            for k in range(4):
                for i in range(len(border)):
                    n=(i+1)%len(border);upper=m.v[rings[-1][i]][2]>cz
                    nm='lid loop'+name+str(k)+('top' if upper else 'bottom')
                    m.chart(nm,'skin' if k<=1 else ('brow' if k==3 and upper else 'lid'),.12,.008)
                    m.face([rings[k][i],rings[k][n],rings[k+1][n],rings[k+1][i]],[(i/len(border),0),((i+1)/len(border),0),((i+1)/len(border),1),(i/len(border),1)],nm)
            # The tarsal surfaces ride over the globe even at a full blink. Sampling
            # the ellipsoid also prevents the iris breaking through between lid loops.
            for upper in [True,False]:
                cover=[];ncol=m.n(32);nrow=[10,8,6][m.lod]
                for jj in range(nrow):
                    row=[];u=jj/(nrow-1)
                    for ii in range(ncol):
                        dx=rx*1.003*(2*ii/(ncol-1)-1);rel=dx/.0200
                        depth=rz*sqrt(clamp(1-(dx/rx)**2))
                        amplitude=sqrt(clamp(1-rel**2));tilt=.0017*sg*clamp(rel,-1,1)
                        zz=(.0058 if upper else -.0050)*amplitude*(.78+.22*amplitude)+tilt
                        zz=lerp(zz,depth*(1 if upper else -1),u)
                        def cover_y(z):
                            return cy-ry*sqrt(clamp(1-(dx/rx)**2-(z/rz)**2))-.00093
                        yy=cover_y(zz);p=v((cx+dx,yy,cz+zz))
                        edge0=(.0058 if upper else -.0050)*amplitude*(.78+.22*amplitude)+tilt
                        edge1=tilt-.0020*(1-min(1,abs(rel)))
                        move=(edge1-edge0)*(1-u)
                        delta=face_delta(p)
                        for nm,gain in [('Blink_',1.),('Squint_',.32 if upper else .85)]:
                            dz=move*gain;delta[nm+name]=(0,cover_y(zz+dz)-yy-.0002*amplitude*(1-u),dz)
                        row.append(fvert(m,p,delta))
                    cover.append(row)
                m.grid('tarsus'+str(upper)+name,'lid',cover,.05,.022,closed=False)
            # Soft supratarsal fold follows the upper lid.
            crease=[]
            for j in range(12):
                rel=j/11*1.82-.91;dx=rel*.020;dz=.0115*sqrt(clamp(1-rel*rel))+.0017*sg*rel
                p=face_at(cx+dx,cz+dz);p.y=min(p.y,cy-ry*sqrt(clamp(1-(dx/rx)**2-(dz/rz)**2)))-.0010
                crease.append(p)
            m.tube('eyelid fold'+name,'lid',crease,[.00042]+[.00071]*10+[.00038],'head',7)
            m.ball('sclera'+name,'eye',(cx,cy,cz),(rx,ry,rz),'eye.'+name,48,24)
            # Curved iris and pupil lay on the rotating globe, with a limbal ring.
            for title,fin,r1,r2,shift in [('limbus','rim',.0103,.0096,.00030),('iris','iris',.0097,.00455,.00039),('pupil','black',.00465,.00011,.00048)]:
                rings=[]
                for r in [r1,r2]:
                    row=[];n=m.n(36)
                    for l in range(n):
                        t=TAU*l/n;dx=r*cos(t);dz=r*sin(t)
                        ey=cy-ry*sqrt(clamp(1-(dx/rx)**2-(dz/rz)**2))-shift
                        row.append(m.vert((cx+dx,ey,cz+dz),'eye.'+name))
                    rings.append(row)
                m.grid(name+title,fin,rings,2*pi*r1,r1-r2,cap=False)
            # Sculpted brow tapers towards the temple and supports two independent controls.
            rr=[]
            for j in range(12):
                t=j/11;x=sg*lerp(.012,.066,t);z=1.697+.007*sin(t*pi*.95)+.0018*t
                thick=.00155+.00155*sin(t*pi)-.00126*t**2;p=face_at(x,z);p.y-=.0027
                ids=[]
                for dy,dz in [(-.0004,-thick),(-.0015,0),(0,thick),(+.0018,0)]:
                    pos=p+v((0,dy,dz));d=face_delta(p)|{'BrowUp_'+name:(0,-.001,.011*(1-.32*t)),'BrowDown_'+name:(-sg*.0015*(1-t),-.001,-.006*(1-.5*t))}
                    ids.append(fvert(m,pos,d))
                rr.append(ids)
            m.grid('eyebrow'+name,'brow',rr,.014,.06)
    # Dark chamber, upper/lower dental arches and movable tongue seal the oral opening.
    m.ball('oral cavity','mouth',(0,-.078,1.604),(.033,.012,.024),'head',34,16)
    def mouth_shell(title,fin,kind):
        rr=[];n=m.n(28)
        for row in range(3):
            ids=[]
            for i in range(n):
                xx=lerp(-1,1,i/(n-1));x=.0235*xx
                if kind=='upper':z=1.6118+(.006-row*.0048)*(1-.45*abs(xx));y=-.1005+.010*xx**2
                elif kind=='lower':z=1.6035-(.004-row*.0025)*(1-.45*abs(xx));y=-.091+.011*xx**2
                else:z=1.599+.004*cos(xx*pi/2)-.002*row;y=-.100+row*.005+.009*xx**2
                d={} if kind=='upper' else {'JawOpen':(0,.002,-.017),'V_AA':(0,.002,-.016),'V_EE':(0,.001,-.0045),'V_OO':(0,.001,-.009),'Funnel':(0,.001,-.008),'V_TH':(0,-.0003,-.005),'V_C':(0,0,-.004)}
                if kind=='lower':
                    d['V_AA']=(0,.001,-.010);d['JawOpen']=(0,.001,-.011)
                if kind=='tongue':
                    d['V_AA']=(0,.001,-.0095);d['JawOpen']=(0,.001,-.0105);d['V_TH']=(0,-.010*(1-abs(xx)),.004*(1-abs(xx)));d['TongueTip']=(0,-.009*(1-abs(xx)),.007*(1-abs(xx)))
                ids.append(m.vert((x,y,z),'head' if kind=='upper' else 'jaw',d))
            rr.append(ids)
        m.grid(title,fin,rr,.052,.018,closed=False)
    mouth_shell('maxillary arch','tooth','upper');mouth_shell('mandibular arch','tooth','lower')
    # A closed, rounded tongue tip remains visible with single-sided game materials.
    rr=[];sections=[(-.099,1.6005,.0028,.0013),(-.097,1.6010,.0118,.0030),(-.092,1.6010,.0164,.0040),(-.085,1.6008,.0195,.0050),(-.073,1.6010,.0205,.0061),(-.064,1.6010,.014,.0053)]
    count=m.n(24)
    for j,(y,z,rx,rz) in enumerate(sections):
        row=[];tip=(1-j/(len(sections)-1))**.8
        for i in range(count):
            a=TAU*i/count
            p=v((rx*cos(a),y+.0075*tip,z+rz*sin(a)-.0006*max(0,sin(a))**5))
            d={'JawOpen':(0,.001,-.0105),'V_AA':(0,.001,-.0095),'V_EE':(0,.001,-.0035),'V_OO':(0,.001,-.007),'Funnel':(0,.001,-.007),'V_TH':(0,-.0183*tip,.0054*tip),'TongueTip':(0,-.0173*tip,.0062*tip),'V_C':(0,.001,-.003)}
            row.append(m.vert(p,'jaw',d))
        rr.append(row)
    m.grid('tongue blade','tongue',rr,.079,.035,reverse=True)
    for sg,sd in [(-1,'R'),(1,'L')]:
        # A conforming nostril aperture follows the underside of the sculpted ala.
        aperture=[]
        for r in [1.,.53,.04]:
            ids=[];n=m.n(18)
            for j in range(n):
                a=TAU*j/n;xx=.0105+r*.00335*cos(a);zz=1.6373+r*.00115*sin(a)+r*.0005*cos(a)
                p=face_at(sg*xx,zz);p.y-=.00038
                ids.append(m.vert(p,'head'))
            aperture.append(ids)
        m.grid('nostril pigment '+sd,'upperlip',aperture,.021,.0032,cap=False)
        # Outer helix, inner bowl and ear cuff.
        m.ball('auricle'+sd,'skin',(sg*.083,.012,1.66),(.014,.016,.028),'head',28,16)
        m.ball('concha'+sd,'ear',(sg*.093,.006,1.662),(.005,.010,.017),'head',22,12)
        pts=[(sg*.097,.004,1.647),(sg*.098,.015,1.656),(sg*.096,.016,1.671),(sg*.096,.008,1.676),(sg*.095,.002,1.669)]
        m.tube('antihelix'+sd,'skin',pts,[.0028,.0025,.003,.0028,.002],'head',9,axis=(1,0,0))
        if sg<0:
            m.ball('mastoid transceiver','darkmetal',(sg*.099,.012,1.664),(.0075,.012,.014),'head',18,12)
            for j in range(3):
                z=1.658+j*.004
                m.tube('receiver LED '+str(j),'signal' if j==1 else 'alloy',[(sg*.106,.009,z),(sg*.106,.016,z)],[.0012,.0012],'head',7)

def haircut(m):
    """Tight nape with a swept, layered crown; strip edges sit against the fitted cap."""
    def hairline(t):
        c=cos(t);s=sin(t);fr=max(0,c)
        return 1.630+.094*fr**1.6+.025*abs(s)**1.3 + .019*ga(t,-1.38,.44)-.011*ga(t,.89,.36)
    def scalp(t,h):
        z=lerp(hairline(t),1.794,clamp(h))
        srcz=1.787-(1.794-z)*.958
        p=skinpoint(t,clamp(srcz,1.57,1.787));p.x+=.0048*sin(t)*(1-h)+.004*h;p.y-=.005*cos(t)*(1-h);p.z=z+.005*clamp((z-1.705)/.09)
        return p
    rr=[];nr=m.n(68);nrows=[25,18,13][m.lod]
    for j in range(nrows):rr.append([m.vert(scalp(-pi+TAU*i/nr,j/nrows),'head') for i in range(nr)])
    rr.append([m.vert((.004+.0005*sin(i*TAU/nr),.014-.0005*cos(i*TAU/nr),1.8),'head') for i in range(nr)])
    m.grid('clipped hair','hairdark',rr,.57,.18)
    # Overlapping panels of swept hair; each section has a broad crest and two tapered sides.
    for k in range(21):
        w=k/20
        start=-2.90+1.05*w
        end=-.72+3.5*w
        count=[21,16,11][m.lod];rows=[];course=[]
        for j in range(count):
            u=j/(count-1)
            t=lerp(start,end,u)+.28*sin(pi*u)
            h=clamp(.88+.09*sin(pi*u)-(.69+.13*sin(pi*w))*(u**1.50),.004,.98)
            course.append(scalp(t,h))
        for j,p in enumerate(course):
            u=j/(len(course)-1);direction=(course[min(len(course)-1,j+1)]-course[max(0,j-1)]).normalized()
            norm=v((p.x/.083,(p.y-.012)/.102,(p.z-1.687)/.102)).normalized()
            across=direction.cross(norm).normalized();width=(.003+.008*(sin(pi*u)**.70))*(1-.82*u**8)
            thick=.003+.003*sin(pi*u)
            p=p+norm*.0009
            ids=[]
            for off,raise_ in [(-1,.02),(-.65,.51),(-.20,.96),(.26,.78),(.68,.43),(1,0),(.25,-.45),(-.35,-.40)]:
                point=p+across*off*width+norm*raise_*thick
                point.z=min(1.8,point.z);ids.append(m.vert(point,'head'))
            rows.append(ids)
        m.grid('crown sweep %02d'%k,'hairlit' if k%7 in (1,2) else 'hair',rows,.028,.15)
    for k in range(9):
        # Barbered channels follow the direction of the retained short fibres.
        pp=[]
        for j in range(8):
            u=j/7;t=-2.18+u*.96
            h=.12+k*.041+.11*u
            p=scalp(t,h);d=v((sin(t),-cos(t),.15)).normalized();pp.append(p+d*.0007)
        m.tube('clipper line %02d'%k,'hair' if k%3 else 'hairlit',pp,[.0006]+[.0010]*6+[.0005],'head',7)

def insignia(m):
    # Lacquered breast mark, three tapered signal bars and a transverse rank mark.
    for k in range(3):
        x=.087+.014*k;y=-.136+.0029*k;z=1.365+.0023*k
        m.plate('tab insignia '+str(k),'signal' if k==0 else 'slate',[(x,y,z),(x+.0045,y+.001,z-.003),(x+.013,y+.0023,z+.016),(x+.01,y+.002,z+.020)],(0,.0018,0),'chest',.035)
    for k in range(3):
        z=1.652+k*.004;x=-.060-k*.003
        a=face_at(x,z);b=face_at(x-.008,z+.002);a.y-=.0012;b.y-=.0012
        m.tube('temple circuit '+str(k),'brass' if k==0 else 'darkmetal',[a,b],[.00075,.00055],'head',7)

def tailoring(m):
    # Split belt yoke anchors the medial and lateral trouser seams below the waist.
    for s,side in [(1,'L'),(-1,'R')]:
        thigh='thigh.'+side;leg='shin.'+side
        def patch(name,fin,pts,bone,depth=.004):
            m.plate(name+side,fin,[(s*x,y,z) for x,y,z in pts],(0,depth,0),bone,.060)
        patch('pelvic yoke','slate',[(.013,-.100,1.007),(.111,-.082,1.019),(.157,-.057,1.014),(.164,-.054,.985),(.118,-.082,.964),(.071,-.093,.948),(.022,-.100,.957)],'pelvis',.009)
        patch('cummerbund stitch','piping',[(.037,-.109,.966),(.105,-.088,.971),(.137,-.074,.986),(.136,-.076,.981),(.104,-.091,.966)],'pelvis',.002)
        patch('upper leg textile inset','suit',[(.077,-.081,.891),(.111,-.090,.894),(.143,-.094,.856),(.126,-.090,.771),(.113,-.082,.699),(.096,-.080,.681),(.065,-.073,.744),(.063,-.081,.828)],thigh,.007)
        patch('thigh rank chevron','champagne',[(.072,-.091,.845),(.085,-.096,.839),(.117,-.097,.850),(.12,-.097,.845),(.087,-.097,.829),(.072,-.092,.836)],thigh,.002)
        patch('lower shin reinforcement','slate',[(.088,-.064,.472),(.13,-.069,.459),(.14,-.065,.404),(.135,-.050,.307),(.118,-.050,.268),(.096,-.054,.277),(.085,-.061,.374)],leg,.007)
        patch('shin ceramic pinstripe','champagne',[(.089,-.073,.443),(.095,-.076,.438),(.102,-.073,.352),(.098,-.070,.343)],leg,.002)
        # Retroreflective bars surround the lateral calf and distinguish a running silhouette.
        for j in range(2):
            z=.247+j*.012
            m.tube('calf luminous binding '+side+str(j),'signal' if j==0 else 'tape',[(s*.125,-.033,z),(s*.151,-.013,z+.002),(s*.16,.013,z+.004),(s*.150,.043,z+.005)],[.0028]*4,leg,8)
        if s<0:
            patch('sleeve rank','signal',[(.213,-.072,1.428),(.231,-.072,1.420),(.245,-.065,1.399),(.238,-.070,1.396),(.226,-.077,1.411),(.213,-.076,1.418)],'upper_arm.R',.002)
            patch('division marker','signal',[(.075,-.134,1.379),(.085,-.131,1.381),(.112,-.123,1.400),(.103,-.127,1.397)],'chest',.002)
            for j in range(4):
                x=.087+j*.008
                patch('serial block '+str(j),'lining',[(x,-.139+j*.0023,1.353),(x+.003,-.138+j*.0023,1.354),(x+.006,-.137+j*.0023,1.364),(x+.003,-.138+j*.0023,1.363)],'chest',.002)
def raw_model(lod):
    model=Mesh(lod);torso(model);limbs(model);head(model);haircut(model);insignia(model);tailoring(model)
    return model

def pack(charts,sz):
    pad=4
    def place(scale):
        items=[]
        for name,(fin,w,h) in charts.items():
            # Every surface, including buried end caps, has a non-overlapping atlas island.
            w=max(4,min(sz-2*pad,ceil(w*scale)));h=max(4,min(sz-2*pad,ceil(h*scale)))
            items.append((h+2*pad,w+2*pad,name))
        items.sort(reverse=True);x=y=height=0;out={}
        for ah,aw,name in items:
            if x+aw>sz:x=0;y+=height;height=0
            if y+ah>sz:return None
            out[name]=(x+pad,y+pad,aw-2*pad,ah-2*pad)
            x+=aw;height=max(height,ah)
        return out
    lo=2.;hi=8192.
    for _ in range(19):
        mid=(lo+hi)*.5
        if place(mid):lo=mid
        else:hi=mid
    return place(lo)
def create_materials(root):
    images={}
    for ch in ['Color','Normal','ORM']:
        p=root/'source/textures'/('Atlas_'+ch+'.png')
        img=bpy.data.images.load(str(p),check_existing=True)
        if ch!='Color':img.colorspace_settings.name='Non-Color'
        img.pack();img.filepath='//textures/'+p.name
        images[ch]=img
    mats=[]
    for i,name in enumerate(SLOTS):
        mat=bpy.data.materials.get(name) or bpy.data.materials.new(name);mat.use_nodes=True;mat.use_fake_user=True
        tree=mat.node_tree;bs=tree.nodes.get('Principled BSDF')
        mat.diffuse_color=(*[(.64,.38,.27),(.055,.13,.14),(.77,.70,.54),(.30,.35,.36),(.42,.55,.50),(1,.16,.025)][i],1)
        def tex(ch,x,y):
            node=tree.nodes.new('ShaderNodeTexImage');node.image=images[ch];node.location=(x,y);node.label='Shared authored '+ch
            return node
        color=tex('Color',-650,400);norm=tex('Normal',-650,-200);orm=tex('ORM',-650,60)
        tree.links.new(color.outputs['Color'],bs.inputs['Base Color'])
        sep=tree.nodes.new('ShaderNodeSeparateColor');sep.location=(-370,90);tree.links.new(orm.outputs['Color'],sep.inputs[0])
        tree.links.new(sep.outputs['Green'],bs.inputs['Roughness']);tree.links.new(sep.outputs['Blue'],bs.inputs['Metallic'])
        normal=tree.nodes.new('ShaderNodeNormalMap');normal.location=(-370,-175);normal.inputs['Strength'].default_value=.50
        tree.links.new(norm.outputs['Color'],normal.inputs['Color']);tree.links.new(normal.outputs['Normal'],bs.inputs['Normal'])
        if i==0:bs.inputs['Subsurface Weight'].default_value=.052;bs.inputs['Subsurface Radius'].default_value=(.016,.007,.004)
        if i==5:
            hue=tree.nodes.new('ShaderNodeRGB');hue.name='Team';hue.label='Team accent / linear RGB';hue.location=(-150,400);hue.outputs[0].default_value=(1,.135,.024,1)
            tree.links.new(hue.outputs[0],bs.inputs['Base Color']);tree.links.new(hue.outputs[0],bs.inputs['Emission Color'])
            bs.inputs['Emission Strength'].default_value=.35
        mats.append(mat)
    alt=mats[-1].copy();alt.name='M_Signal_Aquamarine';alt.use_fake_user=True;alt.node_tree.nodes['Team'].outputs[0].default_value=(.030,.76,.74,1);alt.diffuse_color=(.030,.76,.74,1)
    return mats
def materialize(m,rig,mats,layout,res,collection):
    import bmesh
    nm='Operative_LOD'+str(m.lod);mesh=bpy.data.meshes.new(nm);mesh.from_pydata(m.v,[],m.faces);mesh.update()
    ob=bpy.data.objects.new(nm,mesh);collection.objects.link(ob)
    for mat in mats:ob.data.materials.append(mat)
    layer=mesh.uv_layers.new(name='Operative Atlas')
    coords=[]
    for (nm,uv) in m.uv:
        x,y,w,h=layout[nm];coords.extend(a for u,v_ in uv for a in ((x+.5+u*(w-1))/res,(y+.5+v_*(h-1))/res))
    layer.data.foreach_set('uv',coords)
    for poly,mi,(nm,_) in zip(mesh.polygons,m.mats,m.uv):
        poly.material_index=mi;poly.use_smooth=len(poly.vertices)<=4 and not ('face' in nm or 'under' in nm or 'blade' in nm or 'tab insignia' in nm)
    bm=bmesh.new();bm.from_mesh(mesh);bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));bm.to_mesh(mesh);bm.free()
    mesh.update()
    vg={n:ob.vertex_groups.new(name=n) for n in sorted(set(k for ws in m.w for k in ws))}
    for i,ws in enumerate(m.w):
        for n,w in ws.items():vg[n].add([i],w,'REPLACE')
    ob.shape_key_add(name='Basis',from_mix=False)
    # Expanding only affected points leaves all unaffected vertices identical to the Basis.
    for name in KEYS:
        key=ob.shape_key_add(name=name,from_mix=False);key.value=0.0
        for i,d in enumerate(m.d):
            if name in d and any(abs(f)>.00000001 for f in d[name]):key.data[i].co=v(m.v[i])+v(d[name])
    mod=ob.modifiers.new('Operative skin','ARMATURE');mod.object=rig;mod.use_deform_preserve_volume=True
    ob.parent=rig;ob['LOD']=m.lod;ob['meter_height']=1.8
    return ob

def build(rig,project_root):
    root=Path(project_root).resolve();models=[raw_model(i) for i in range(3)]
    allcharts=dict(models[0].charts)
    for model in models[1:]:
        for n,desc in model.charts.items():allcharts.setdefault(n,desc)
    res=2048;layout=pack(allcharts,res)
    tex=root/'source/textures';tex.mkdir(parents=True,exist_ok=True)
    recipe=dict(resolution=res,finishes=FIN,charts={k:{'rect':layout[k],'finish':desc[0]} for k,desc in allcharts.items()})
    recipe_path=tex/'atlas_layout.json';recipe_path.write_text(json.dumps(recipe,separators=(',',':')))
    subprocess.run(['python3',str(root/'source/generators/paint_atlas.py'),str(recipe_path)],check=True)
    (root/'export/textures').mkdir(parents=True,exist_ok=True)
    for ch in ['Color','Normal','ORM']:shutil.copyfile(tex/('Atlas_'+ch+'.png'),root/'export/textures'/('Atlas_'+ch+'.png'))
    mats=create_materials(root);result={};stats=[]
    for model in models:
        name='CHARACTER' if model.lod==0 else 'LOD '+str(model.lod)
        col=bpy.data.collections.get(name)
        if col is None:col=bpy.data.collections.new(name);bpy.context.scene.collection.children.link(col)
        obj=materialize(model,rig,mats,layout,res,col)
        obj.hide_render=model.lod!=0;obj.hide_set(model.lod!=0)
        result[model.lod]=[obj]
        obj.data.calc_loop_triangles();ntri=len(obj.data.loop_triangles)
        stats.append(dict(lod=model.lod,mesh=obj.name,triangles=ntri,vertices=len(obj.data.vertices),max_influences=max(len(x) for x in model.w),morphs=len(KEYS),materials=len(mats),height_m=round(max(v[2] for v in model.v)-min(v[2] for v in model.v),6)))
    deform=sum(1 for b in rig.data.bones if b.use_deform)
    report={'standing_height_m':stats[0]['height_m'],'scale_convention':'Blender meters, +Z up, -Y forward, +X anatomical left. Mesh and armature object transforms are identity.','lods':stats,'material_slots':SLOTS,'material_inputs':{'base_color':'Atlas_Color.png','packed_non_color_R_AO_G_roughness_B_metalness':'Atlas_ORM.png','tangent_space_OpenGL_normal':'Atlas_Normal.png'},'texture_resolution':[res,res],'texture_memory_estimate':{'basis':'Three 2048-square texture images. Source RGB8 texels, 36 MiB excluding mipmaps. Estimated BC7 color, BC5 normal and BC1 masks with full mip chains at 4/3 base size.','source_uncompressed_mib':36,'estimated_runtime_compressed_mib':13.3333},'deform_bones':deform,'accent_variants':['M_Signal','M_Signal_Aquamarine'],'atlas_chart_count':len(layout)}
    (root/'docs').mkdir(parents=True,exist_ok=True)
    (root/'docs/material_and_lod_report.json').write_text(json.dumps(report,indent=2)+'\n')
    return result
