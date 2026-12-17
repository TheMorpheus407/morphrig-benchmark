"""Small poly modelling library. One object, explicit contour loops and vertex weights."""
import bpy
from math import *
from mathutils import Vector as V, Matrix, Euler
import rig
from rig import pos,rot,bone
materials={'Fiber':(.49,.12),'Armor':(.29,.57),'Soft':(.53,.0),'Lens':(.22,.15),'Trim':(.3,.36),'Team':(.26,.26),'Light':(.35,.03)}
def lin(s):
    v=[int(s.lstrip('#')[i:i+2],16)/255 for i in (0,2,4)]
    return tuple((u/12.92 if u<.04045 else ((u+.055)/1.055)**2.4) for u in v)+(1,)
def make_materials():
    out=[]
    for name,(rough,metal) in materials.items():
        mat=bpy.data.materials.new(name)
        mat.use_nodes=True
        nt=mat.node_tree
        bs=nt.nodes.get('Principled BSDF')
        bs.inputs['Metallic'].default_value=metal
        bs.inputs['Roughness'].default_value=rough
        if name=='Team':
            bs.inputs['Base Color'].default_value=lin('#2bffdc')
            bs.inputs['Emission Color'].default_value=lin('#2bffdc')
            bs.inputs['Emission Strength'].default_value=.85
        else:
            c=nt.nodes.new('ShaderNodeVertexColor');c.layer_name='Pigment';c.location=(-630,200)
            nt.links.new(c.outputs[0],bs.inputs['Base Color'])
            if name=='Light':
                nt.links.new(c.outputs[0],bs.inputs['Emission Color'])
                bs.inputs['Emission Strength'].default_value=.45
        out.append(mat)
    return out
class Mesh:
    def __init__(self):
        self.v=[];self.f=[];self.w=[];self.colors=[];self.smooth=[];self.mats=[]
        self.mat='Soft'
        self.bones=rig.bones
    def bone(self,name,parent,pos):
        bone(name,parent,pos)
    def geo(self,verts,faces,color,weight,uv=None,smooth=True):
        if not len(verts): return
        if isinstance(color,tuple): color,mat=color
        else: mat=self.mat
        if color=='team':
            mat='Team';color='#2bffdc'
        i=len(self.v)
        self.v.extend([tuple(v) for v in verts])
        self.f.extend([tuple(x+i for x in f) for f in faces])
        self.w.extend(weight if isinstance(weight,list) else [weight]*len(verts))
        self.colors.extend([lin(c) for c in color] if isinstance(color,list) else [lin(color)]*len(faces))
        self.smooth.extend([smooth]*len(faces))
        self.mats.extend([list(materials).index(mat)]*len(faces))
    def grid(self,rings,color,weight,cap=True,smooth=True,closed=True):
        n=len(rings[0]); k=len(rings)
        faces=[]
        for i in range(k-1):
            for j in range(n if closed else n-1):
                a=i*n+j;b=i*n+(j+1)%n
                faces.append((a,b,b+n,a+n))
        if cap:
            faces.extend([tuple(reversed(range(n))),tuple(range((k-1)*n,k*n))])
        if isinstance(weight,list) and len(weight)==k:weight=[w for w in weight for _ in range(n)]
        self.geo([p for r in rings for p in r],faces,color,weight,smooth=smooth)
    def ell(self,center,radii,color,weight,n=16,k=10,rot=(0,0,0)):
        q=rig.rot(rot);c=V(center);x,y,z=radii
        v=[c+q@V((0,0,-z))]; f=[]
        for j in range(1,k):
            a=pi*(j/k-.5)
            for i in range(n):
                b=2*pi*i/n
                v.append(c+q@V((x*cos(a)*cos(b),y*cos(a)*sin(b),z*sin(a))))
                u=(j-1)*n+i+1;w=(j-1)*n+(i+1)%n+1
                if j==1:f.append((0,w,u))
                else:f.append((u-n,w-n,w,u))
                if j==k-1:f.append((u,w,(k-1)*n+1))
        v.append(c+q@V((0,0,z)))
        self.geo(v,f,color,weight)
    def tube(self,points,radii,color,weight,n=8):
        if isinstance(radii,(int,float)):radii=[radii]*len(points)
        v=None;rings=[]
        for i,(p,r) in enumerate(zip(points,radii)):
            t=(V(points[min(i+1,len(points)-1)])-V(points[max(0,i-1)])).normalized()
            if v is None:v=t.orthogonal()
            w=t.cross(v).normalized();v=w.cross(t).normalized()
            rings.append([V(p)+r*(v*cos(j*tau/n)+w*sin(j*tau/n)) for j in range(n)])
        self.grid(rings,color,weight)
    def create(self,name='Operative'):
        mesh=bpy.data.meshes.new(name)
        mesh.from_pydata(self.v,[],self.f)
        mesh.update()
        ob=bpy.data.objects.new(name,mesh)
        bpy.context.collection.objects.link(ob)
        for mat in make_materials(): mesh.materials.append(mat)
        mesh.polygons.foreach_set('use_smooth',self.smooth)
        mesh.polygons.foreach_set('material_index',self.mats)
        groups={}
        assert len(self.w)==len(self.v),(len(self.w),len(self.v))
        for i,w in enumerate(self.w):
            w={w:1} if isinstance(w,str) else w
            for b,strength in w.items():
                if strength<=0:continue
                if b not in groups:groups[b]=ob.vertex_groups.new(name=b)
                groups[b].add([i],strength/sum(w.values()),'REPLACE')
        col=mesh.color_attributes.new(name='Pigment',type='BYTE_COLOR',domain='CORNER')
        col.data.foreach_set('color',[c for i,f in enumerate(self.f) for _ in f for c in self.colors[i]])
        return ob
