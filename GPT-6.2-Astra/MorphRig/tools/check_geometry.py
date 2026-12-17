"""Forensic geometry check on saved Blender data. No changes to the scene."""
import bpy,sys,json,math,itertools
from pathlib import Path
from mathutils import Vector
from collections import defaultdict,Counter
root=Path(__file__).resolve().parents[1]
(root/'.work/geometry').mkdir(parents=True,exist_ok=True)
sys.path.insert(0,str(root/'source/generators'))
from skeleton_schema import BONES
import geometry

def sat(a,b):
    # Positive area intersection only. Isolated points and edge contacts are admissible.
    for t in [a,b]:
        for j in range(3):
            x,y=t[j];u,v=t[(j+1)%3];nx=y-v;ny=u-x
            da=[px*nx+py*ny for px,py in a];db=[px*nx+py*ny for px,py in b]
            if min(max(da),max(db))-max(min(da),min(db))<=3e-9*math.hypot(nx,ny):return False
    return True

def count_overlap(ts,lo,hi,bits=180):
    buckets=defaultdict(list);bad=Counter();examples=[]
    for j,(points,idx,chart) in enumerate(ts):
        b0=lo[j];b1=hi[j];cells=[(x,y) for x in range(math.floor(b0[0]*bits),math.floor(b1[0]*bits)+1) for y in range(math.floor(b0[1]*bits),math.floor(b1[1]*bits)+1)]
        cand={i for cell in cells for i in buckets[cell]}
        for i in cand:
            if min(hi[i][0],b1[0])-max(lo[i][0],b0[0])<1e-9 or min(hi[i][1],b1[1])-max(lo[i][1],b0[1])<1e-9:continue
            if sat(ts[i][0],points):
                pair=tuple(sorted((ts[i][2],chart)));bad[pair]+=1
                if len(examples)<5:examples.append([i,j,ts[i][1],idx,*pair])
        for cell in cells:buckets[cell].append(j)
    return sum(bad.values()),bad.most_common(11),examples

def run(obj,lod):
    me=obj.data;me.calc_loop_triangles();model=geometry.raw_model(lod)
    assert len(model.v)==len(me.vertices);assert len(model.faces)==len(me.polygons)
    seen=set();parent=list(range(len(me.vertices)))
    def find(i):
        while i!=parent[i]:parent[i]=parent[parent[i]];i=parent[i]
        return i
    for e in me.edges:
        a,b=e.vertices;pa,pb=find(a),find(b);parent[pb]=pa
    comps=defaultdict(list)
    for i in range(len(me.vertices)):comps[find(i)].append(i)
    edge=Counter();signs=Counter();nuv=ngeo=0;allts=[];lo=[];hi=[];extremes=[100,-100];invalid_norms=0
    scales=Counter();openface=defaultdict(list);meshslots={o.name for o in me.materials}
    weights=defaultdict(int);wsum=0
    for v in me.vertices:
        wt=0;n=0
        for g in v.groups:
            if g.weight<=1e-8:continue
            gr=obj.vertex_groups[g.group].name
            if gr not in BONES:weights['outside_deform_schema']+=1
            wt+=g.weight;n+=1
        weights[n]+=1;wsum=max(wsum,abs(wt-1))
        if not all(math.isfinite(q) for q in v.normal) or v.normal.length<.5:invalid_norms+=1
    for f in me.polygons:
        for key in f.edge_keys:edge[key]+=1
    for tri in me.loop_triangles:
        f=tri.polygon_index;vids=tri.vertices[:];seen.update(vids)
        rootid=find(vids[0]);pts=[me.vertices[i].co for i in vids];ref=me.vertices[comps[rootid][0]].co
        vol=(pts[0]-ref).dot((pts[1]-ref).cross(pts[2]-ref))/6
        signs[rootid]+=vol
        chart=model.uv[f][0]
        if tri.area<1e-12:ngeo+=1;scales['degenerate '+chart]+=1
        if 'tarsus' in chart or chart in ['maxillary arch','mandibular arch','tongue blade']:openface[chart].append(round(tri.normal.y,4))
        uv=[tuple(me.uv_layers.active.data[i].uv) for i in tri.loops]
        xs,ys=zip(*uv);l=min(xs),min(ys);h=max(xs),max(ys)
        extremes[0]=min(extremes[0],*l);extremes[1]=max(extremes[1],*h)
        area=abs((xs[1]-xs[0])*(ys[2]-ys[0])-(xs[2]-xs[0])*(ys[1]-ys[0]))*.5
        if area<1e-13:nuv+=1
        else:allts.append((uv,f,chart));lo.append(l);hi.append(h)
    border={find(i) for (i,j),n in edge.items() if n!=2}
    flipped=[(c,v) for c,v in signs.items() if c not in border and v< -1.e-12]
    closed=len(comps)-len(border)
    nbad,overlaps,examples=count_overlap(allts,lo,hi)
    allm={}
    for k in me.shape_keys.key_blocks[1:]:
        ds=[(p.co-q.co).length for p,q in zip(k.data,me.shape_keys.key_blocks[0].data)];allm[k.name]=round(max(ds),7)
    return {'lod':lod,'rest_coordinate_error_m':max((v.co-Vector(q)).length for v,q in zip(me.vertices,model.v)),'vertices':len(me.vertices),'triangles':len(me.loop_triangles),'isolated_vertices':len(me.vertices)-len(seen),'mesh_parts':len(comps),'closed_shells':closed,'closed_shells_inside_out':len(flipped),'nonmanifold_edges_with_more_than_two_faces':sum(1 for n in edge.values() if n>2),'degenerate_triangles_below_1e-12_m2':ngeo,'degenerate_chart_counts':scales.most_common(14),'invalid_vertex_normals':invalid_norms,'weight_histogram':dict(weights),'max_abs_weight_sum_error':wsum,'bad_deform_groups':weights['outside_deform_schema'],'uv_range':extremes,'degenerate_uv_triangles':nuv,'positive_area_uv_overlap_pairs':nbad,'uv_overlap_chart_pairs':overlaps,'overlap_examples':examples,'outward_facing_oral_and_lid_patch_percentage':{k:round(sum(i<0 for i in a)/len(a),3) for k,a in openface.items()},'shape_max_displacement_m':allm}
report=[run(bpy.data.objects['Operative_LOD'+str(i)],i) for i in range(3)]
(root/'.work/geometry/audit.json').write_text(json.dumps(report,indent=2))
for r in report: print({k:v for k,v in r.items() if k!='shape_max_displacement_m'})
