"""Cross-check source metadata, FBX inventory, cooked test receipts and presentation."""
from pathlib import Path
import math, json, csv, re, subprocess, wave, os, hashlib
base=Path(__file__).resolve().parents[1]
def read(s):return (base/s).read_text()
def load(s):return json.loads(read(s))
def require(s):
    f=base/s
    assert f.is_file() and f.stat().st_size>100, s
    return f
c=load('docs/animation_manifest.json')
assert c==load('unreal/Content/Catalog/animation_manifest.json')
inventory=list(csv.DictReader(read('source/generators/required_animations.csv').splitlines()))
assert len(c['clips'])==len(inventory)==96
assert len(set(e['id'] for e in c['clips']))==96
assert sum(r['form']=='pose' for r in c['clips'])==11
assert sum(r['frame_count'] for r in c['clips'])==3254
def fbx(f):
    with require(f).open('rb') as stream:
        assert stream.read(18)==b'Kaydara FBX Binary'
def uasset(path):
    with require('unreal/Content/'+path+'.uasset').open('rb') as stream:
        assert stream.read(4)==b'\xc1\x83\x2a\x9e'
for obj in ('Operative','Operative_Skeleton','M_Room','M_Fiber','M_Team','Loom','Loom_N','dialogue'):uasset('Unit/'+obj)
for i,mesh in enumerate(load('docs/material_and_lod_report.json')['lods']):
    assert mesh['triangles']<=[80000,40000,20000][i] and mesh['max_influences']<=8 and len(mesh['materials'])<=8
    assert mesh['unweighted']==0 and abs(mesh['height_m']-1.8)<.0001
    fbx('export/'+mesh['name']+'.fbx')
s=load('docs/skeleton_and_sockets.json')
names={b['name'] for b in s['bones']}
assert len(names)==88 and sum(b['parent'] is None for b in s['bones'])==1
assert set(s['sockets'].values())<={b['unreal'] for b in s['bones']}
assert all(b['parent'] in names|{None} for b in s['bones'])
for field in c['controls']:
    fbx('export/controls/'+field+'.fbx')
    uasset('Controls/'+field)
print('Verified all three LOD exports, source skeleton and',len(c['controls']),'paired facial examples.')
trace=read('docs/validation/motion_check.log')
for spec,row in zip(inventory,c['clips']):
    name=row['id']
    assert spec['id']==name==row['source_action'] and row['unreal_asset']=='/Game/Motion/'+name+'.'+name
    assert all(row[k]==spec[k] for k in ('form','root_movement'))
    assert row['frame_range']==[1,row['frame_count']] and row['fps']==30
    assert math.isclose((row['frame_count']-1)/30,row['duration'])
    assert row['loop']==(spec['form']=='loop')
    if spec['form']=='pose':assert row['duration']==0
    else:
        lo,hi=map(float,spec['duration_seconds'].split('–'))
        assert lo<=row['duration']<=hi
    assert all(math.isclose((e['frame']-1)/30,e['time']) and 0<=e['time']<=row['duration'] for e in row['events'])
    fbx(row['exported_file']);uasset('Motion/'+name)
    line=next(t for t in trace.splitlines() if t.startswith('TEST '+name+' VALID '))
    assert 'frames='+str(row['frame_count'])+' ' in line
    assert abs(float(line.split('root_cm=')[1])-(200 if name.startswith('dash_') else 0))<.01
print('Verified all 96 named FBX and Unreal assets, timings, markers and packaged sampler results.')
align=load('source/audio/dialogue_alignment.json')
with wave.open(str(base/'source/audio/dialogue.wav')) as w:
    assert math.isclose(w.getnframes()/w.getframerate(),align['duration'],abs_tol=.001)
for name,n in [('turntable',228),('motion_showcase',1204),('face_performance',412)]:
    path=require('presentation/'+name+'.mp4')
    streams=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(path)]))['streams']
    video=next(x for x in streams if x['codec_type']=='video')
    assert int(video['nb_frames'])==n and video['r_frame_rate']=='30/1'
    if name=='face_performance':
        audio=next(x for x in streams if x['codec_type']=='audio')
        assert abs(float(audio['duration'])-align['duration'])<.01
    print(name,n,'frames',video['width'],'x',video['height'])
for f in ['README.md','source/Operative.blend','unreal/MorphRig.uproject','docs/THIRD_PARTY_ASSETS.csv','docs/rig_usage.md',
          'docs/animation_state_contract.md','docs/build_and_import_instructions.md','docs/known_issues.md']:require(f)
for f in ['build/Linux/MorphRig.sh','build/Linux/MorphRig/Binaries/Linux/MorphRig']:
    assert os.access(require(f),os.X_OK)
print('Verified source, documentation and executable locations.')

trace=read('docs/validation/demonstration.log')
for change in ('walk_f + ranged_burst','walk_f + hit_r','run_r + cast_directional','channel_loop > channel_interrupt','charge_hold > charge_release',
               'uplink_loop > uplink_cancel','jump_air > death_front','death_front > dead_front','dead_front > respawn','stun_start > stun_loop',
               'stun_loop > stun_end','knockdown_back > prone_back','prone_back > getup_back','cast_ground > death_back','death_back > dead_back',
               'dead_back > respawn','idle_relaxed > victory','END studio demonstration'):
    assert trace.count(change)==1,change
for marker in ('muzzle','hit_open','hit_close'):
    assert trace.count('  '+marker)==3,marker
for kind in ['windowed','tuned','offscreen']:
    entries=list(csv.DictReader(read('docs/validation/frame_times_'+kind+'.csv').splitlines()))
    for n in ('1','10'):
        samples=[float(i['frame_ms']) for i in entries if i['instances']==n]
        assert len(samples)>0 and all(x>0 for x in samples)
        print(kind,n,'units',len(samples),'frames',round(1000*len(samples)/sum(samples),2),'FPS')
checks=re.findall(r'^([0-9a-f]{64})  (.+)$',read('docs/validation/package.log'),re.M)
assert len(checks)>=9
for digest,name in checks:
    with require(name).open('rb') as binary:
        assert hashlib.file_digest(binary,'sha256').hexdigest()==digest,name
for path in [base/'README.md',*base.glob('docs/*.md')]:
    for link in re.findall(r'\]\(([^)]+)\)',path.read_text()):
        assert (path.parent/link).exists(),(path,link)
print('Verified combined state and event counts, benchmark samples, 9 package hashes and documentation links.')
