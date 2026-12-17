"""Assemble rendered studio frames with synchronized action and facial inspection data."""
import argparse,json,math,subprocess,wave
from functools import lru_cache
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFont
ROOT=Path(__file__).resolve().parents[1]
PAPER='#ecece3';INK='#1c2929';MUTED='#50605c';LINE='#c7ccc3';ORANGE='#c94521';WHITE='#faf9f0'
def load(name):return json.loads(name.read_text())
@lru_cache(maxsize=100)
def font(size,kind):
    family={'display':'DejaVu Sans:style=Condensed Bold','sans':'DejaVu Sans:style=Book','mono':'DejaVu Sans Mono'}[kind]
    path=subprocess.check_output(['fc-match','-f','%{file}',family],text=True)
    return ImageFont.truetype(path,size)
def text(d,xy,s,size=16,color=INK,kind='sans',anchor=None):
    d.text(xy,s,font=font(size,kind),fill=color,anchor=anchor,stroke_width=0)
def breaker(d,s,xy,w,size=22):
    x,y=xy
    line=''
    for word in s.split():
        candidate=(line+' '+word).strip()
        if line and d.textlength(candidate,font=font(size,'sans'))>w:
            text(d,(x,y),line,size);y+=size+7;line=word
        else:line=candidate
    text(d,(x,y),line,size)
def metric(d,y,label,value):
    d.line((28,y-9,291,y-9),fill=LINE)
    text(d,(28,y),label,12,MUTED,'mono');text(d,(291,y-2),value,15,INK,'mono','ra')
def stamp(t):
    n=int(t*30+.001);return f'{n//1800:02d}:{n//30%60:02d}.{n%30:02d}'
def encode(mode,src,out,still):
    fdir=src/mode
    series=load(fdir/'timeline.json');total=len(series)
    catalog={d['id']:d for d in load(ROOT/'docs/animation_manifest.json')['clips']}
    geo=load(ROOT/'docs/material_and_lod_report.json')
    align=load(ROOT/'source/audio/dialogue_alignment.json')
    with wave.open(str(ROOT/'source/audio/dialogue.wav')) as wav:waveform=np.abs(np.frombuffer(wav.readframes(wav.getnframes()),np.int16).astype(float))
    signal=np.array([a.mean() for a in np.array_split(waveform,86)])
    signal/=max(signal)
    subtitle=[(0,'Wait. The east lane just went quiet.'),(3.175,'Keep your eyes on the relay'),(4.603,'while I bring the network back.'),(6.79,'There. See that second pulse?'),(9.529,'Five clean bars.'),(11.303,'We are stable.'),(12.533,'Open the lane.'),(13.886,"I’ll hold it.")]
    cat={'turntable':'FORM STUDY','motion_showcase':'MOTION STUDY','face_performance':'FACIAL PERFORMANCE'}[mode]
    if not still:
        out.mkdir(parents=True,exist_ok=True)
        cmd=['ffmpeg','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','1280x720','-r','30','-i','pipe:0']
        if mode=='face_performance':cmd+=['-i',str(ROOT/'source/audio/dialogue.wav'),'-c:a','aac','-b:a','160k']
        pipe=subprocess.Popen(cmd+['-c:v','libx264','-threads','4','-preset','fast','-crf','17','-pix_fmt','yuv420p','-movflags','+faststart',str(out/(mode+'.mp4'))],stdin=subprocess.PIPE)
    for i in ([0] if still else range(total)):
        name,k,view,rate=series[i]
        img=Image.new('RGB',(1280,720),PAPER);d=ImageDraw.Draw(img)
        img.paste(Image.open(fdir/f'{i:05}.jpg'),(328,54))
        d.line((28,44,1256,44),fill=INK,width=1)
        d.line((28,680,1256,680),fill=INK,width=1)
        for j in [0,1,2]:
            xx=28+j*7
            d.polygon([(xx,29),(xx+6,15),(xx+10,15),(xx+4,29)],fill=ORANGE)
        text(d,(60,11),'MORPHRIG',19,INK,'display')
        text(d,(328,18),'CHARACTER INSPECTION',12,MUTED,'mono')
        text(d,(1256,18),cat,12,MUTED,'mono','ra')
        text(d,(28,90),'OPERATIVE',41,INK,'display')
        t=(k-1)/30; item=catalog[name]
        if mode=='turntable':
            text(d,(30,157),'Full-body turntable',23)
            text(d,(29,249),'SURFACE PALETTE',12,MUTED,'mono')
            for j,c in enumerate(['#b8795f','#24464b','#d5cbb3','#657778','#ff662b']):
                d.rectangle((29+j*43,276,66+j*43,292),fill=c)
            metric(d,362,'HEIGHT','1.80 m')
            metric(d,404,'TRIANGLES',f"{geo['lods'][0]['triangles']:,}")
            metric(d,446,'MATERIALS',str(len(geo['material_slots'])))
            metric(d,488,'DETAIL','LOD 0')
            text(d,(28,570),'ORBIT',12,MUTED,'mono');text(d,(28,589),f'{360*i/total:05.1f}°',33,INK,'mono')
        elif mode=='face_performance':
            text(d,(29,157),'Speech performance',23)
            text(d,(29,244),'DIALOGUE',12,MUTED,'mono')
            line=next(txt for ts,txt in reversed(subtitle) if t>=ts)
            breaker(d,line,(29,273),260,23)
            phon=next((v for v in align['phonemes'] if v['start_s']<=t<v['end_s']),{'viseme':'rest'})
            metric(d,457,'VISEME',phon['viseme'].removeprefix('V_').upper())
            metric(d,499,'FRAME',f'{k:03d} / {total}')
            text(d,(29,574),'VOICE',12,MUTED,'mono')
            for j,h in enumerate(signal):
                a=3+int(h*19);x=29+j*3
                d.line((x,615-a,x,615+a),fill=ORANGE if j/86<t/align['duration_seconds'] else MUTED,width=2)
        else:
            group='Ground travel' if name.startswith(('idle','walk','run','sprint')) else 'Wrist emitter' if name in ['ranged_burst','reload'] else 'Blade sequence' if name.startswith('melee') else 'Sustained channel' if name.startswith('channel') else 'Beacon placement' if name=='deploy' else 'Recovery' if name.startswith(('knockdown','prone','getup')) else 'Gesture'
            text(d,(28,157),group,23)
            text(d,(29,243),'SOURCE ACTION',12,MUTED,'mono')
            text(d,(28,267),name,21,INK,'mono')
            metric(d,359,'PLAYBACK',f'{rate:.2f}×');metric(d,402,'CLIP FRAME',f"{k:03d} / {item['frame_count']:03d}")
            metric(d,445,'ROOT',item['root_motion_policy'].replace('_',' ').upper())
            events=sorted((e for e in item['events'] if e['frame']<=k),key=lambda e:e['frame'])
            text(d,(29,524),'LAST MARKER',12,MUTED,'mono')
            if events:
                e=events[-1];ev=e.get('name',e.get('event',''))
                text(d,(28,549),ev,17,INK,'mono');text(d,(29,578),f"frame {e['frame']:03d}",13,MUTED,'mono')
            else:text(d,(29,550),'—',19,MUTED)
        d.rectangle((328,675,1256,677),fill=LINE)
        d.rectangle((328,675,328+round(928*(i+1)/total),677),fill=ORANGE)
        text(d,(28,693),'BLENDER  /  LOD 0',11,MUTED,'mono')
        text(d,(328,693),{'orbit':'ORBITAL VIEW','three_quarter':'THREE-QUARTER VIEW','front':'FRONT VIEW','side':'SIDE VIEW','torso':'UPPER-BODY VIEW','close':'FACIAL CLOSE-UP'}[view],11,MUTED,'mono')
        text(d,(1256,693),stamp(i/30)+'   /   30 FPS',11,MUTED,'mono','ra')
        if still:img.save(still);return
        pipe.stdin.write(img.tobytes())
    pipe.stdin.close()
    if pipe.wait():raise RuntimeError('Video encoding failed.')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode');p.add_argument('--src',type=Path,default=ROOT/'.work/studio');p.add_argument('--out',type=Path,default=ROOT/'presentation');p.add_argument('--still',type=Path)
    a=p.parse_args();encode(a.mode,a.src,a.out,a.still)
