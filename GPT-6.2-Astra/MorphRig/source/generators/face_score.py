"""Expression and speech performance curves shared by Blender and runtime."""
from pathlib import Path
from math import sin, pi
import json
from motion_catalog import ALIGN, ROOT, DURATIONS
from motion_score import ramp,bump
PRESETS=json.loads((Path(__file__).with_name('expressions.json')).read_text())


def face_score(name,t,sec):
    out={}
    def mix(preset,gain):
        for k,v in PRESETS[preset].items():out[k]=out.get(k,0)+v*gain
    def blink(strength):
        for k,v in [('Blink_L',strength),('Blink_R',strength*.96)]:
            out[k]=max(out.get(k,0),v)
    if name=='dialogue':
        turn=ramp(sec,6.63,7.15)
        mix('concern_sadness',.39*(1-turn))
        mix('focus',.35*bump(sec,.4,2.0,6.7))
        mix('joy_confidence',.54*turn*(1-.50*ramp(sec,12.4,14.2)))
        for center in (.62,3.08,6.52,7.39,11.12,13.50):
            blink(bump(sec,center-.083,center,center+.12))
        # Cross-fade adjacent phones by 1-2 video samples. Tighter MBP closure
        # preserves plosives even when the phoneme is shorter than a video frame.
        for ph in ALIGN['phonemes']:
            a,b=ph['start_s'],ph['end_s']; label=ph['viseme']
            if label=='rest' or b<=a:continue
            attack=.034 if label=='V_MBP' else .047
            release=.026
            weight=ramp(sec,a-attack,a+.008)*(1-ramp(sec,max(a+.009,b-.012),b+release))
            if weight>.001:
                out[label]=max(out.get(label,0),weight*{'V_MBP':1,'V_C':.56,'V_AA':.86,'V_EE':.83,'V_TH':.83,'V_FV':.91,'V_OO':.85}[label])
        closure=out.get('V_MBP',0)
        for k in ('V_AA','V_EE','V_OO','V_TH','V_C'): 
            if k in out:out[k]*=1-closure
        out.pop('LipSeal',None)
    elif name.startswith('sleep') or name.startswith('death') or name.startswith('dead'):
        level=(ramp(t,.17,.85) if name.endswith('start') or name.startswith('death') else
               1-ramp(t,.1,.45) if name.endswith('end') else 1)
        blink(level)
    elif name=='victory':mix('joy_confidence',.8*bump(t,0,.35,1))
    elif name=='defeat':mix('concern_sadness',.85*bump(t,0,.54,1))
    elif name=='greet':mix('joy_confidence',.70*bump(t,0,.35,1))
    elif name.startswith('hit_'):mix('pain',.8*bump(t,0,.23,1))
    elif name=='idle_wounded':mix('pain',.42+.08*sin(2*pi*t));blink(bump(t,.59,.623,.669))
    elif name.startswith('idle'):blink(bump(t,.64,.673,.708))
    elif name.startswith(('melee','cast','charge','channel','ranged','uplink','reload','deploy')):
        mix('focus',.32 if 'loop' in name or 'hold' in name else .40*bump(t,0,.32,1))
    return {k:round(min(1,max(0,v)),4) for k,v in out.items() if v>.001}


def save_face_frames():
    n=DURATIONS['dialogue']
    doc={'fps':30,'frames':[face_score('dialogue',i/n,i/30) for i in range(n+1)]}
    (ROOT/'source/audio/dialogue_face.json').write_text(json.dumps(doc,separators=(',',':'))+'\n')


if __name__=='__main__':save_face_frames()
