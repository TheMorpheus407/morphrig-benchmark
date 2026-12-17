"""Hand-shaped source meshes for Tessera's tailored undersuit and hard gear."""

from math import atan2, cos, pi, sin, tau

import bpy
from mathutils import Matrix, Vector

from rig import SIDES, bind, fingers


def mix_weights(a, b, t):
    weights = {k: v*(1-t) for k, v in a.items()}
    for name, value in b.items():
        weights[name] = weights.get(name, 0) + value*t
    return weights


class Model:
    def __init__(self, rig, materials, collection, lod):
        self.rig = rig
        self.materials = materials
        self.collection = collection
        self.lod = lod
        self.parts = []

    def mesh(self, name, vertices, faces, weights, mats, indices=None, smooth=True, detail=None):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(vertices, [], faces)
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        self.collection.objects.link(obj)
        for material in mats:
            mesh.materials.append(self.materials[material])
        for poly in mesh.polygons:
            poly.use_smooth = smooth
            if indices:
                poly.material_index = indices[poly.index]
        mesh.uv_layers.new(name='UVMap')
        fine = mesh.uv_layers.new(name='DetailUV')
        for poly in mesh.polygons:
            drop = max(range(3), key=lambda axis: abs(poly.normal[axis]))
            view = [axis for axis in range(3) if axis != drop]
            for loop_index in poly.loop_indices:
                vertex_index = mesh.loops[loop_index].vertex_index
                point = mesh.vertices[vertex_index].co
                if detail:
                    u, v = detail[vertex_index]
                    if u == 0 and any(detail[i][0] > .70 for i in poly.vertices):
                        u = 1
                    fine.uv[loop_index].vector = u, v
                else:
                    fine.uv[loop_index].vector = point[view[0]] * 1.25, point[view[1]] * 1.25
        mesh.uv_layers.active_index = 0
        mesh.uv_layers[0].active_render = True
        bind(obj, self.rig, weights)
        self.parts.append(obj)
        return obj

    def loft(self, name, rings, reference, material, weights, sides=None, select=None, cap=True):
        """Elliptical shaping rings perpendicular to the authored center line."""
        sides = sides or (28, 18, 12)[self.lod]
        mats = (material,) if isinstance(material, str) else tuple(material)
        points, faces, indices, vw, uv = [], [], [], [], []
        centers = [Vector(row[0]) for row in rings]
        distance = 0
        for i, (center, width, depth) in enumerate(rings):
            tangent = (centers[min(i+1, len(rings)-1)] - centers[max(i-1, 0)]).normalized()
            u = Vector(reference) - tangent * tangent.dot(Vector(reference))
            u.normalize()
            v = tangent.cross(u).normalized()
            if i:
                distance += (centers[i]-centers[i-1]).length
            for j in range(sides):
                angle = tau*j/sides
                points.append(centers[i] + u*(width*cos(angle)) + v*(depth*sin(angle)))
                uv.append((j/sides, distance*1.45))
                if not isinstance(weights, str):
                    vw.append(weights[i])
        for i in range(len(rings)-1):
            for j in range(sides):
                a, b = i*sides+j, i*sides+(j+1)%sides
                faces.append((a, b, b+sides, a+sides))
                indices.append(select(i, (j+.5)/sides) if select else 0)
        if cap:
            faces.extend([tuple(reversed(range(sides))), tuple(range(len(points)-sides, len(points)))])
            indices.extend([0, 0])
        return self.mesh(name, points, faces, weights if isinstance(weights, str) else vw, mats, indices, detail=uv)

    def ellipse(self, name, center, scale, bone, mat, rotation=None, sides=None):
        sides = sides or (24, 16, 10)[self.lod]
        layers = (14, 8, 6)[self.lod]
        transform = rotation or Matrix.Identity(3)
        point = Vector(center)
        verts, faces = [point + transform @ Vector((0,0,-scale[2]))], []
        for row in range(1, layers):
            angle = pi*row/layers
            for col in range(sides):
                t = tau*col/sides
                verts.append(point + transform @ Vector((scale[0]*sin(angle)*cos(t), scale[1]*sin(angle)*sin(t), -scale[2]*cos(angle))))
        verts.append(point + transform @ Vector((0,0,scale[2])))
        for n in range(sides):
            following = (n+1) % sides
            faces.append((0, following+1, n+1))
            for ring in range(layers-2):
                a = ring*sides+1
                faces.append((a+n,a+following,a+sides+following,a+sides+n))
            last = 1 + (layers-2)*sides
            faces.append((last+n,last+following,len(verts)-1))
        return self.mesh(name, verts, faces, bone, (mat,))

    def plate(self, name, polygon, normal, depth, bone, material, bevel=.004):
        """Hard inset panel with a circular two-stage bevel and a planar face."""
        normal = Vector(normal).normalized()
        corners = [Vector(corner) for corner in polygon]
        center = sum(corners, Vector())/len(corners)
        if (corners[1]-corners[0]).cross(corners[2]-corners[1]).dot(normal) < 0:
            corners.reverse()
        if self.lod == 2:
            factors = ((0, -depth), (0, 0))
        else:
            factors = ((bevel*.6, -depth), (0, -depth+bevel), (0, -bevel), (bevel, 0))
        points = []
        for inset, level in factors:
            for corner in corners:
                radial = (center-corner).normalized()
                points.append(corner + normal*level + radial*inset)
        n = len(corners)
        faces = [tuple(reversed(range(n)))]
        for layer in range(len(factors)-1):
            for i in range(n):
                a, b = layer*n+i, layer*n+(i+1)%n
                faces.append((a,b,b+n,a+n))
        faces.append(tuple(range(len(points)-n,len(points))))
        return self.mesh(name, points, faces, bone, (material,), smooth=False)

    def block(self, name, center, axes, span, material, bone, depth, chamfer=None):
        p = Vector(center)
        x, y = map(Vector, axes)
        normal = x.cross(y).normalized()
        w, h = span[0]/2, span[1]/2
        b = min(w*.38, h*.38) if chamfer is None else chamfer
        outline = [(-w+b,-h),(w-b,-h),(w,-h+b),(w,h-b),(w-b,h),(-w+b,h),(-w,h-b),(-w,-h+b)]
        return self.plate(name, [p+x*a+y*c for a,c in outline], normal, depth, bone, material, min(.004, depth*.3, b*.52))

    def line(self, name, points, radius, bone, mat):
        return self.loft(name, [(point,radius,radius) for point in points], (1,0,0), mat, bone, (9, 7, 5)[self.lod])

    def text(self, name, label, location, size, mat, bone, angle=0):
        if self.lod == 2:
            return
        curve = bpy.data.curves.new(name, 'FONT')
        curve.body, curve.size, curve.extrude, curve.resolution_u = label, size, .00013, 3
        source = bpy.data.objects.new(name, curve)
        self.collection.objects.link(source)
        source.rotation_euler = (pi/2, 0, angle)
        source.location = location
        bpy.context.view_layer.update()
        depsgraph = bpy.context.evaluated_depsgraph_get()
        mesh = bpy.data.meshes.new_from_object(source.evaluated_get(depsgraph))
        mesh.transform(source.matrix_world)
        bpy.data.objects.remove(source, do_unlink=True)
        obj = bpy.data.objects.new(name, mesh)
        self.collection.objects.link(obj)
        mesh.materials.clear()
        mesh.materials.append(self.materials[mat])
        for p in mesh.polygons:
            p.material_index = 0
        while len(mesh.uv_layers) < 2:
            mesh.uv_layers.new(name=('UVMap', 'DetailUV')[len(mesh.uv_layers)])
        mesh.uv_layers[0].name = 'UVMap'
        mesh.uv_layers[1].name = 'DetailUV'
        mesh.uv_layers.active_index = 0
        bind(obj, self.rig, bone)
        self.parts.append(obj)


def _torso(m):
    rows = [
        ((0,.016,.965),.145,.085), ((0,.016,1.022),.139,.083),
        ((0,.018,1.067),.133,.080), ((0,.019,1.117),.138,.083),
        ((0,.013,1.164),.151,.091), ((0,.018,1.217),.164,.105),
        ((0,.019,1.274),.181,.093), ((0,.014,1.326),.195,.092),
        ((0,.009,1.370),.211,.076), ((0,.010,1.400),.203,.065),
        ((0,.013,1.428),.153,.061), ((0,.013,1.448),.068,.051),
    ]
    weights = [
        {'pelvis':1}, {'pelvis':.78,'spine_01':.22}, {'pelvis':.31,'spine_01':.69},
        {'spine_01':.85,'spine_02':.15}, {'spine_01':.31,'spine_02':.69},
        {'spine_02':.85,'chest':.15}, {'spine_02':.48,'chest':.52},
        {'chest':.9,'spine_02':.1}, {'chest':1}, {'chest':1}, {'chest':.91,'neck':.09}, {'chest':.85,'neck':.15},
    ]
    m.loft('01 · Articulated kevlar knit / torso', rows, (1,0,0), ('fabric','rubber'), weights, (48,32,22)[m.lod], lambda r,t: int((.0<t<.12 or .40<t<.58 or .91<t<1) and r<8))
    neck = [((0,.014,1.413),.061,.053),((0,.012,1.447),.054,.049),((0,.009,1.481),.048,.045),((0,.010,1.525),.048,.042),((0,.009,1.54),.049,.043)]
    m.loft('02 · Organic neck', neck, (1,0,0), 'skin', [{'chest':.42,'neck':.58},{'neck':1},{'neck':1},{'neck':.54,'head':.46},{'head':1}])
    m.loft('03 · Collar gasket', [((0,.010,1.43),.068,.058),((0,.009,1.449),.067,.058),((0,.007,1.474),.057,.049)], (1,0,0), 'rubber', 'neck')
    m.loft('04 · Collar copper piping', [((0,.007,1.464),.060,.051),((0,.007,1.472),.058,.050)], (1,0,0), 'trim', 'neck', cap=False)


def _pants(m):
    """Connect two thigh tubes at a shared sewn crotch across the pelvis ring."""
    arc, seam = ((16,5),(12,3),(8,3))[m.lod]
    rim = arc*2
    verts, weights, faces, indices = [], [], [], []
    for z, a, b, y in ((1.026,.148,.083,.023),(.989,.164,.092,.016),(.951,.173,.097,.013),(.918,.178,.095,.012)):
        for j in range(rim):
            theta = tau*j/rim
            x = a*sin(theta)
            v = y-b*cos(theta)
            verts.append((x,v,z-.013*abs(cos(theta)) if z<.925 else z))
            weight = .15*abs(sin(theta)) if z <= .918 else 0
            weights.append({'pelvis':1-weight, 'thigh.L' if x>0 else 'thigh.R':weight})
    for k in range(3):
        for j in range(rim):
            p, q = (k+1)*rim+j, (k+1)*rim+(j+1)%rim
            faces.append((p,q,q-rim,p-rim))
            indices.append(0)
    faces.append(tuple(range(rim)))
    indices.append(0)
    base = 3*rim
    middle = []
    for j in range(1, seam+1):
        a = j/(seam+1)
        middle.append(len(verts))
        verts.append((0,-.083+.190*a,.905-.075*sin(pi*a)))
        weights.append({'pelvis':.7,'thigh.L':.15,'thigh.R':.15})
    for side, sign in SIDES.items():
        if sign == 1:
            upper = list(range(base,base+arc+1)) + list(reversed(middle))
        else:
            upper = list(range(base+arc,base+rim))+[base]+middle
        n = len(upper)
        center = Vector((sign*.095,.014,.903))
        angles = [(Vector(verts[index])-center).xy for index in upper]
        angles = [atan2(vec.x, -vec.y) for vec in angles]
        thigh, shin = f'thigh.{side}', f'shin.{side}'
        dimensions = [(.864,.103,.010,.084,.083,.19,0),(.809,.108,.014,.082,.081,.05,0),(.750,.110,.012,.078,.077,0,0),(.673,.110,.004,.072,.073,0,0),(.596,.111,-.013,.061,.064,0,.02),(.551,.110,-.023,.058,.059,0,.12),(.520,.110,-.028,.056,.057,0,.35),(.490,.110,-.020,.053,.055,0,.56),(.458,.110,-.013,.054,.054,0,.82),(.424,.110,-.003,.056,.054,0,1),(.370,.110,.014,.059,.055,0,1),(.314,.111,.019,.052,.047,0,1),(.263,.111,.014,.046,.043,0,1),(.195,.112,.010,.040,.037,0,1)]
        if m.lod == 2:
            dimensions = [r for i,r in enumerate(dimensions) if i in (0,1,3,4,6,7,9,11,13)]
        for row, (z,x,y,wi,de,pel,shin_w) in enumerate(dimensions):
            lower = []
            # Correct spacing gradually from the crotch boundary toward the round knee.
            origin = angles[0]
            for j in range(n):
                target = origin+tau*j/n
                authored = (angles[j]-origin) % tau + origin
                phase = min(1, row/3)
                angle = authored*(1-phase)+target*phase
                lower.append(len(verts))
                verts.append((sign*x+wi*sin(angle), y-de*cos(angle), z))
                weights.append({'pelvis':pel, thigh:1-shin_w-pel, shin:shin_w})
            for j in range(n):
                following = (j+1)%n
                faces.append((upper[following],upper[j],lower[j],lower[following]))
                angle = origin+tau*(j+.5)/n
                indices.append(int((sign*sin(angle) > .71 and row <= 5) or (cos(angle)<-.78 and 5<=row<=8)))
            upper = lower
        faces.append(tuple(reversed(upper)))
        indices.append(0)
    m.mesh('05 · Contiguous utility trousers', verts, faces, weights, ('fabric','rubber'), indices)


def _arms(m):
    for side, sign in SIDES.items():
        suffix = f'.{side}'
        upper, lower, hand = (name+suffix for name in ('upper_arm','forearm','hand'))
        clavicle = 'clavicle'+suffix
        bone = m.rig.data.bones[upper]
        shoulder, elbow = bone.head_local.copy(), bone.tail_local.copy()
        wrist = m.rig.data.bones[lower].tail_local.copy()
        along = (wrist-elbow).normalized()
        frontal = Vector((0,-1,0))
        across = frontal.cross(along).normalized()
        if across.x*sign < 0:
            across.negate()
        def upper_at(t, width, depth, dy=0):
            return shoulder.lerp(elbow,t)+Vector((0,dy,0)),width,depth
        def fore_at(t, width, depth):
            return elbow.lerp(wrist,t),width,depth
        sleeve = [upper_at(-.16,.031,.041),upper_at(-.02,.060,.065),upper_at(.15,.071,.070),upper_at(.37,.065,.062),upper_at(.64,.054,.052),upper_at(.82,.045,.046),upper_at(.95,.044,.043),fore_at(.035,.045,.043),fore_at(.15,.044,.042)]
        m.loft('Sleeve · '+side,sleeve,(0,-1,0),('fabric','rubber'),[{clavicle:.71,upper:.29},{clavicle:.3,upper:.7},{upper:1},{upper:1},{upper:1},{upper:.91,lower:.09},{upper:.64,lower:.36},{upper:.39,lower:.61},{lower:1}],select=lambda r,t: int(.30<t<.70 and r>=4))
        if side == 'L':
            bare = [fore_at(.10,.040,.041),fore_at(.24,.043,.042),fore_at(.38,.042,.040),fore_at(.60,.035,.034),fore_at(.78,.030,.029),fore_at(.91,.027,.025),fore_at(1.04,.025,.024)]
            m.loft('Exposed organic flexor', bare, (0,-1,0), 'skin', [{upper:.12,lower:.88},{lower:1},{lower:1},{lower:1},{lower:1},{lower:.93,hand:.07},{lower:.52,hand:.48}])
        else:
            armature = [fore_at(.10,.041,.040),fore_at(.21,.045,.044),fore_at(.33,.049,.047),fore_at(.62,.046,.044),fore_at(.90,.038,.037),fore_at(1.08,.029,.029)]
            m.loft('Cybernetic chassis / bushing', armature, (0,-1,0), ('dark','rubber'), [{upper:.22,lower:.78},{lower:1},{lower:1},{lower:1},{lower:1},{lower:.8,hand:.2}],select=lambda r,t: int(r==0 or r==4))
            center = elbow.lerp(wrist,.55)
            yoke = center+across*.045+frontal*.016
            m.block('Cybernetic radius · ceramic shell',yoke,(Vector((0,-1,0)),along),(.093,.194),'armor',lower,.023,.018)
            m.block('Cybernetic radius · machined inlay',yoke+across*.007+along*.019,(Vector((0,-1,0)),along),(.049,.121),'dark',lower,.007,.014)
            m.line('Cybernetic radius · glass rail',[yoke+across*.012+along*a+frontal*.011 for a in (-.041,-.030,.066)],.004,lower,'accent')
            m.line('Cybernetic radius · vented rail',[yoke+across*.012+along*a-frontal*.011 for a in (-.041,-.029,.067)],.0035,lower,'trim')
            for index, a in enumerate((-.058,-.040,-.022,.068)):
                if m.lod == 2 and index % 2:
                    continue
                p = center + across*.030 + along*a - frontal*.058
                m.block('Cybernetic actuator slat %s'%index,p,(-across,along),(.024,.010),'trim',lower,.008)
            casing = elbow.lerp(wrist,.70)+frontal*.053
            m.block('Wrist emitter / carrier',casing,(across,along),(.071,.119),'dark',lower,.022,.011)
            m.block('Wrist emitter / ceramic cover',casing+frontal*.005+across*.020,(across,along),(.028,.104),'armor',lower,.011,.008)
            muzzle = m.rig.data.bones['emitter_muzzle'].head_local.copy()
            m.loft('Emitter / induction barrel',[(muzzle-along*.043,.021,.019),(muzzle-along*.008,.018,.017),(muzzle+along*.008,.019,.018)],frontal,'dark',lower)
            m.loft('Emitter / lens',[(muzzle+along*.007,.015,.014),(muzzle+along*.011,.014,.013)],frontal,'accent',lower)
            base = m.rig.data.bones['blade_base'].head_local.copy()
            point = m.rig.data.bones['blade_tip'].head_local.copy()
            m.plate('Blade / forged blade', [base+across*.006-along*.040,base+across*.037-along*.021,point+across*.014,point,base-across*.013+along*.036], (0,1,0),.009,'blade_base','armor',.003)
            m.plate('Blade / capacitor spine', [base+Vector((0,.002,0))-along*.038,base+Vector((0,.002,0))+across*.012-along*.023,point+Vector((0,.002,0))-along*.035,base+Vector((0,.002,0))-across*.010+along*.030], (0,1,0),.009,'blade_base','dark',.002)
            m.line('Blade / status stripe',[base+Vector((0,.006,0))-along*.017,base+Vector((0,.006,0))+along*.059],.003,'blade_base','accent')
        strap = [(wrist+along*a,.030+r,.028+r) for a,r in ((-.025,0),(-.021,.006),(-.003,.006),(.006,0))]
        m.loft('Wrist seal · '+side,strap,frontal,('rubber','trim'),lower,select=lambda r,t: int(r==1 and .04<t<.26))
        _hand(m,side,along)


def _hand(m,side,forearm_dir):
    bone = f'hand.{side}'
    palm = m.rig.data.bones[bone]
    start, end = palm.head_local.copy(), palm.tail_local.copy()
    direction = (end-start).normalized()
    pads = [(start+direction*d,w,h) for d,w,h in ((-.008,.022,.020),(.010,.026,.021),(.025,.033,.021),(.047,.033,.017),(.063,.032,.017),(.071,.020,.012))]
    m.loft('Glove / flexible palm '+side,pads,(0,-1,0),'rubber',bone,(22,16,12)[m.lod])
    for name, points in fingers(side):
        r = {'thumb':.010,'index':.0105,'middle':.0105,'ring':.0095,'pinky':.0085}[name]
        roots = [f'{name}_{i:02d}.{side}' for i in range(1,4)]
        rows, weights = [], []
        for i in range(3):
            a, b = points[i:i+2]
            radius = r*(1-.095*i)
            if i == 0:
                rows.append((a.lerp(b,-.21),radius*.91,radius*.91))
                weights.append({bone:.33,roots[i]:.67})
            for t,d in ((.13,1),(.58,.92),(.90,.91)) if m.lod<2 else ((.20,1),(.84,.91)):
                rows.append((a.lerp(b,t),radius*d,radius*d))
                weights.append({roots[i]:1} if t<.75 or i==2 else {roots[i]:.66,roots[i+1]:.34})
        rows.append((points[-1],r*.52,r*.52))
        weights.append({roots[-1]:1})
        m.loft(f'Glove / {name} {side}', rows, (0,-1,0), ('rubber','fabric'), weights, (12,9,7)[m.lod],lambda i,t:int(.04<t<.34))
        if m.lod < 2 and name != 'thumb':
            a, b = points[:2]
            surface = Vector((1 if side=='L' else -1,0,.39)).normalized()
            u = Vector((0,1,0)) if side=='L' else Vector((0,-1,0))
            m.block('Glove / knuckle tile '+name+side,a.lerp(b,.11)+surface*r,(u, (b-a).normalized()),(.013,.016),'trim' if side=='L' else 'dark',roots[0],.004,.003)


def _boot(m,side):
    s = SIDES[side]
    x = .112*s
    ankle, toes, shin = f'foot.{side}', f'toe.{side}', f'shin.{side}'
    stations = [(.080,.027,.020,.017),(.071,.041,.057,.038),(.039,.051,.091,.074),(.002,.055,.093,.081),(-.039,.053,.067,.059),(-.077,.061,.054,.043),(-.112,.065,.048,.039),(-.146,.062,.042,.028),(-.174,.045,.031,.024),(-.188,.021,.017,.012)]
    rows = [((x,y,.017+height),width,height) for y,width,height,_ in stations]
    vw = [{ankle:1-max(0,min(1,(-y-.085)/.075)),toes:max(0,min(1,(-y-.085)/.075))} for y,*_ in stations]
    m.loft('Boot / formed upper '+side,rows,(1,0,0),('rubber','dark'),vw,(24,16,12)[m.lod],lambda i,t:int(.10<t<.40 and i>1))
    footprint = [(-.041,.077),(.035,.077),(.051,.042),(.053,-.018),(.065,-.090),(.065,-.142),(.047,-.177),(.023,-.191),(-.031,-.191),(-.055,-.162),(-.062,-.123),(-.056,-.048),(-.053,.044)]
    for z,depth,mat in ((.023,.023,'rubber'),(.035,.012,'dark')):
        obj=m.plate('Boot / outsole '+side,[(x+u,v,z) for u,v in footprint],(0,0,1),depth,ankle,mat,.005)
        # Toe crease retains a rigid sole back and articulated shell tip.
        group=obj.vertex_groups.new(name=toes)
        for vert in obj.data.vertices:
            w = max(0,min(1,(-vert.co.y-.078)/.084))
            if w:
                group.add([vert.index],w,'REPLACE')
                obj.vertex_groups[ankle].add([vert.index],1-w,'REPLACE')
    cuff = [((x,.014,z),w,d) for z,w,d in ((.072,.047,.046),(.104,.052,.048),(.157,.048,.043),(.205,.045,.042),(.240,.047,.045),(.258,.045,.043))]
    m.loft('Boot / laced tech gaiter '+side,cuff,(1,0,0),('rubber','fabric'),[{ankle:.93,shin:.07},{ankle:.63,shin:.37},{ankle:.21,shin:.79},{shin:1},{shin:1},{shin:1}], select=lambda r,t:int(.10<t<.44 or .61<t<.88))
    m.plate('Toe / ceramic knuckle '+side,[(x-.055,-.098,.085),(x+.055,-.098,.085),(x+.064,-.137,.076),(x+.045,-.170,.065),(x-.041,-.173,.063),(x-.064,-.141,.071)],(0,-.15,1),.022,toes,'armor',.007)
    m.plate('Shin / ankle guard '+side,[(x-.037,-.048,.229),(x+.038,-.048,.232),(x+.043,-.057,.193),(x+.029,-.066,.132),(x-.032,-.063,.129),(x-.046,-.051,.186)],(0,-1,0),.015,shin,'dark',.006)
    m.plate('Heel / counter '+side,[(x-.039,.071,.058),(x+.039,.071,.058),(x+.044,.077,.116),(x+.032,.074,.139),(x-.032,.074,.139),(x-.045,.077,.118)],(0,1,0),.014,ankle,'armor',.006)
    if m.lod == 0:
        for i in range(5):
            y = -.037-i*.014
            z = .153-i*.014
            m.line('Boot / lacing channel '+side,[(x-.024,y,z),(x,y-.012,z+.003),(x+.024,y,z)],.0035,ankle,'trim')
        for a in (-1,1):
            for i in range(5):
                m.block('Boot / tread edge '+side,(x+a*.044,.034-.042*i,.017),((0,1,0),(0,0,a)),(.022,.015),'dark',ankle,.008,.004)


def _body_gear(m):
    front = (0,-1,0)
    back = (0,1,0)
    horizontal = ((1,0,0),(0,0,1))
    m.plate('Chest / bridge cuirass', [(-.165,-.065,1.356),(-.100,-.086,1.403),(.090,-.084,1.398),(.153,-.068,1.353),(.129,-.080,1.297),(.066,-.097,1.268),(-.077,-.094,1.272),(-.145,-.075,1.300)],front,.020,'chest','dark',.010)
    m.plate('Chest / ceramic left tile',[(-.147,-.072,1.355),(-.106,-.088,1.382),(-.020,-.094,1.382),(-.008,-.099,1.354),(-.040,-.101,1.293),(-.103,-.092,1.301),(-.134,-.080,1.322)],front,.016,'chest','armor',.007)
    m.plate('Chest / ceramic right tile',[(.005,-.099,1.355),(.031,-.094,1.387),(.097,-.088,1.378),(.138,-.075,1.343),(.111,-.087,1.319),(.060,-.098,1.307),(.024,-.102,1.319)],front,.015,'chest','armor',.006)
    m.plate('Chest / vent bridge',[(-.030,-.101,1.304),(-.013,-.106,1.346),(.004,-.108,1.342),(.026,-.107,1.308),(.013,-.110,1.287),(-.022,-.108,1.286)],front,.014,'chest','trim',.004)
    m.plate('Chest / signature signal',[(.022,-.106,1.322),(.113,-.091,1.353),(.129,-.088,1.344),(.079,-.101,1.321),(.039,-.108,1.310)],front,.009,'chest','accent',.003)
    m.text('Chest / station ID','TESSERA',(-.133,-.098,1.346),.011,'dark','chest')
    m.text('Chest / unit number','07',(-.121,-.100,1.313),.032,'dark','chest')
    for x, z in ((-.074, 1.329),(-.062, 1.333),(-.050,1.337)):
        m.plate('Chest / hash index',[(x,-.103,z),(x+.004,-.103,z+.010),(x+.011,-.104,z+.012),(x+.007,-.104,z+.002)],front,.002,'chest','trim',.0009)
    for side, sign in SIDES.items():
        clavicle = f'clavicle.{side}'
        upper = f'upper_arm.{side}'
        x = .227*sign
        outer = .290 if side=='R' else .268
        m.plate('Shoulder / articulated cap '+side,[(.150*sign,-.050,1.421),(.181*sign,-.044,1.466),(.239*sign,-.041,1.472),(outer*sign,-.025,1.431),((outer+.012)*sign,-.042,1.390),(.228*sign,-.068,1.383),(.176*sign,-.069,1.402)],(sign*.22,-1,.3),.046,clavicle,'armor' if side=='R' else 'dark',.013)
        m.plate('Shoulder / contrast outline '+side,[(.170*sign,-.061,1.430),(.204*sign,-.064,1.454),(.244*sign,-.052,1.450),(.257*sign,-.048,1.424),(.241*sign,-.053,1.417),(.230*sign,-.060,1.432),(.202*sign,-.069,1.434),(.187*sign,-.071,1.420)],(sign*.15,-1,.3),.009,clavicle,'accent' if side=='R' else 'trim',.003)
        m.plate('Bicep / bonded laminate '+side,[(.244*sign,-.063,1.401),(.291*sign,-.057,1.372),(.322*sign,-.050,1.327),(.297*sign,-.058,1.303),(.260*sign,-.066,1.318),(.235*sign,-.070,1.360)],(sign*.20,-1,0),.013,upper,'dark',.007)
        if side=='L':
            m.plate('Bicep / rank tab',[(.248,-.071,1.365),(.283,-.063,1.354),(.296,-.058,1.329),(.268,-.066,1.332)],front,.006,upper,'trim',.003)
            m.text('Bicep / two-bar stamp','II',(.262,-.073,1.341),.015,'armor',upper)
        x = .11*sign
        knee = f'shin.{side}'
        m.plate('Knee / kneepad housing '+side,[(x-.047,-.071,.571),(x+.042,-.071,.573),(x+.059,-.087,.533),(x+.047,-.092,.471),(x+.021,-.090,.441),(x-.045,-.086,.470),(x-.061,-.089,.527)],front,.022,knee,'rubber',.008)
        m.plate('Knee / ceramic skid '+side,[(x-.032,-.090,.554),(x+.028,-.090,.555),(x+.050,-.099,.527),(x+.038,-.102,.491),(x+.003,-.102,.466),(x-.034,-.100,.487),(x-.050,-.100,.527)],front,.016,knee,'armor' if side=='R' else 'dark',.007)
        m.plate('Knee / abrasion stripe '+side,[(x-.030,-.103,.515),(x+.031,-.105,.518),(x+.031,-.107,.501),(x-.029,-.107,.498)],front,.005,knee,'dark' if side=='R' else 'accent',.002)
        if m.lod < 2:
            thigh=f'thigh.{side}'
            p=((.151*sign,-.056,.855),(.182*sign,-.031,.821),(.174*sign,-.034,.718),(.135*sign,-.063,.674),(.113*sign,-.078,.697),(.120*sign,-.075,.831))
            m.plate('Thigh / bonded pocket '+side,p,(sign*.5,-1,0),.013,thigh,'dark',.007)
            m.line('Thigh / pocket welt '+side,[(.135*sign,-.081,.805),(.153*sign,-.073,.789),(.165*sign,-.058,.767)],.004,thigh,'trim')
            m.line('Thigh / reflective stitch '+side,[(.158*sign,-.051,.736),(.151*sign,-.063,.711),(.137*sign,-.071,.699)],.003,thigh,'armor')
    for i in range((3,2,2)[m.lod]):
        z = 1.11+.043*i
        bone = 'spine_02' if i==2 else 'spine_01'
        for sign in (1,-1):
            m.plate('Core / floating rib',[(.053*sign,-.066,z+.016),(.102*sign,-.058,z+.022),(.140*sign,-.033,z+.009),(.142*sign,-.034,z-.009),(.095*sign,-.063,z-.015),(.061*sign,-.072,z-.007)],front,.010,bone,'trim' if i==2 else 'dark',.004)
    m.plate('Back / dorsal dock', [(-.114,.088,1.377),(.103,.087,1.377),(.143,.090,1.310),(.096,.107,1.202),(-.091,.109,1.204),(-.140,.093,1.296)],back,.037,'chest','dark',.010)
    m.plate('Back / shielded pack', [(-.089,.102,1.356),(.077,.103,1.356),(.109,.105,1.309),(.073,.120,1.220),(-.067,.122,1.229),(-.110,.104,1.302)],back,.023,'chest','armor',.008)
    m.plate('Back / registration inlay',[(-.022,.124,1.241),(.028,.124,1.241),(.036,.121,1.275),(.018,.114,1.339),(-.019,.114,1.339),(-.035,.121,1.277)],back,.013,'chest','dark',.005)
    for i in range((5,3,2)[m.lod]):
        z=1.260+.015*i
        m.block('Back / signal ladder',(.001,.126-.0026*i,z),((0,0,1),(1,0,0)),(.005,.039),'accent' if i%2==0 else 'trim','chest',.004)
    cable_nodes=[(.069,.110,1.234),(.108,.099,1.188),(.144,.065,1.137),(.165,.084,1.103),(.194,.089,1.074),(.205,.096,1.018),(.192,.075,.978)]
    cable_weights=[{'chest':1},{'chest':.31,'spine_02':.69},{'spine_02':.42,'cable_01':.58},{'cable_01':1},{'cable_01':.5,'cable_02':.5},{'cable_02':1},{'cable_02':1}]
    m.loft('Back / flexible fiber umbilical',[(point,.009,.009) for point in cable_nodes],(1,0,0),('rubber','trim'),cable_weights,(14,10,7)[m.lod],lambda i,t:int(.58<t<.71))
    m.ellipse('Back / umbilical stop',cable_nodes[-1],(.018,.015,.021),'cable_02','trim')
    belt=[((0,.015,z),a,b) for z,a,b in ((.962,.165,.097),(.974,.168,.100),(1.014,.158,.097),(1.027,.151,.091))]
    m.loft('Belt / flexible utility yoke',belt,(1,0,0),('dark','rubber'),'pelvis',(48,32,22)[m.lod],lambda i,t:int(i!=1))
    m.block('Belt / ceramic buckle',(0,-.091,.991),horizontal,(.085,.052),'armor','pelvis',.022,.014)
    m.block('Belt / locking window',(0,-.094,.991),horizontal,(.061,.027),'dark','pelvis',.009,.009)
    for i in range(3):
        m.block('Belt / status tick',(-.014+.014*i,-.099,.991),horizontal,(.006,.011),'accent','pelvis',.004,.002)
    for side, sign in SIDES.items():
        x=sign*(.137 if side=='L' else .130)
        m.block('Belt / sealed cargo pouch '+side,(x,-.053,.979),((.84,sign*.54,0),(0,0,1)),(.066,.088),'rubber','pelvis',.039,.014)
        m.block('Belt / cargo latch '+side,(x,-.057,.997),((.84,sign*.54,0),(0,0,1)),(.044,.034),'trim','pelvis',.021,.011)
        if m.lod != 2:
            m.block('Belt / cargo key '+side,(x,-.060,.995),((.84,sign*.54,0),(0,0,1)),(.009,.017),'armor','pelvis',.006,.003)


def _props(m):
    cell=m.rig.data.bones['prop_cell'].head_local.copy()
    beacon=m.rig.data.bones['prop_beacon'].head_local.copy()
    xz = ((1,0,0),(0,0,1))
    m.block('Cell / R2 replaceable cartridge',cell+Vector((0,-.012,0)),xz,(.053,.066),'dark','prop_cell',.026,.013)
    m.block('Cell / contact saddle',cell+Vector((0,-.015,0)),xz,(.037,.052),'armor','prop_cell',.015,.011)
    m.block('Cell / charge indicator',cell+Vector((0,-.018,0)),xz,(.020,.032),'accent','prop_cell',.006,.005)
    for a in (-.015,.015):
        m.block('Cell / copper rails',cell+Vector((a,-.018,0)),xz,(.004,.041),'trim','prop_cell',.006,.0014)
    m.block('Beacon / deployable shell',beacon+Vector((0,.030,0)),((0,0,1),(1,0,0)),(.073,.090),'dark','prop_beacon',.065,.018)
    m.block('Beacon / ceramic plate',beacon+Vector((0,.034,0)),((0,0,1),(1,0,0)),(.060,.076),'armor','prop_beacon',.018,.014)
    m.block('Beacon / beacon optic',beacon+Vector((0,.038,.007)),((0,0,1),(1,0,0)),(.027,.044),'accent','prop_beacon',.027,.011)
    for a in (-.034,.034):
        p=beacon+Vector((a,.005,0))
        m.loft('Beacon / foldable ground outrigger',[(p+Vector((0,b,z)),r,r) for b,z,r in ((.01,.015,.009),(.016,-.009,.008),(-.003,-.026,.007),(-.019,-.029,.006))],(1,0,0),'trim','prop_beacon')


def make_body(rig, materials, collection, lod):
    model = Model(rig, materials, collection, lod)
    _torso(model)
    _pants(model)
    _arms(model)
    for side in SIDES:
        _boot(model,side)
    _body_gear(model)
    _props(model)
    if lod < 2:
        # A distinctive physical markings option independent of palette.
        for i in range(3):
            p=Vector((.074+.012*i,-.105,1.335+.004*i))
            obj = model.plate('TEAM_B · triple registration bars',[p,p+Vector((.002,0,.010)),p+Vector((.008,0,.011)),p+Vector((.006,0,.001))],(0,-1,0),.003,'chest','dark',.001)
            obj['team_icon'] = 'B'
            obj.hide_render = True
            obj.hide_set(True)
    return model.parts


def unwrap_body(parts):
    """Pack edit/rebake UV islands across body meshes. Detail UVs are independent."""
    visible = [obj for obj in parts if not obj.hide_get()]
    bpy.ops.object.select_all(action='DESELECT')
    for obj in visible:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = visible[0]
    for obj in visible:
        obj.data.uv_layers.active_index=0
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=.99, island_margin=.0014, correct_aspect=False, scale_to_bounds=True, margin_method='FRACTION')
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
