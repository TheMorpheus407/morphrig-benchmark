"""Generate the Operative's voice read and alignment together from the local eSpeak NG library.
Run from a shell containing espeak-ng, or pass its libespeak-ng.so path as argument 1.
"""
import ctypes as C
import sys, os, shutil, wave, json, math
from pathlib import Path
from array import array

target = Path(__file__).resolve().parents[1] / 'audio'
target.mkdir(exist_ok=True)
READ = [
    ("Wait.", 132, 49, 55, .16),
    ("We're losing the signal on the west lane.", 167, 47, 46, .06),
    ("Keep that relay open for me.", 160, 51, 45, .09),
    ("Three, two, one.", 143, 45, 37, .16),
    ("There!", 142, 60, 60, .01),
    ("The network's stable.", 152, 55, 55, .09),
    ("Move up. I'll hold this lane.", 153, 48, 47, .12)
]
class Event(C.Structure):
    _fields_=[('kind',C.c_int),('message',C.c_uint),('pos',C.c_int),('length',C.c_int),
              ('ms',C.c_int),('sample',C.c_int),('data',C.c_void_p),('id',C.c_char*8)]
lib = (Path(sys.argv[1]) if len(sys.argv)>1 else
       Path(shutil.which('espeak-ng')).resolve().parent.parent/'lib'/'libespeak-ng.so')
voice = C.CDLL(str(lib))
rate = voice.espeak_Initialize(2, 60, None, 1)
assert rate>0 and voice.espeak_SetVoiceByName(b'en-us+f3')==0
frames = array('h', [0]*int(rate*.32))
words=[]; sounds=[]; beats=[]
@C.CFUNCTYPE(C.c_int,C.c_void_p,C.c_int,C.POINTER(Event))
def capture(buffer,n,events):
    if n: frames.frombytes(C.string_at(buffer,n*2))
    i=0
    while events[i].kind:
        e=events[i]; i+=1
        sec = round(offset+e.ms*.001, 4)
        if e.kind==1:
            words.append(dict(word=text[e.pos-1:].split()[0].strip(".,!?"), start=sec))
        elif e.kind==7:
            sounds.append(dict(phone=e.id.decode('utf-8'),start=sec))
    return 0
voice.espeak_SetSynthCallback(capture)
for text,speed,pitch,inflection,pause in READ:
    offset=len(frames)/rate
    beats.append({'sentence':text,'start':round(offset,4)})
    for k,v in [(1,speed),(3,pitch),(4,inflection)]:
        assert voice.espeak_SetParameter(k,v,0)==0
    assert voice.espeak_Synth(text.encode(),len(text)+1,0,1,0,0x1001,None,None)==0
    frames.extend([0]*round(rate*pause))
voice.espeak_Terminate()
nframes = math.ceil(len(frames)*30/rate)
frames.extend([0]*(nframes*(rate//30)-len(frames)))
duration=nframes/30
for entries in [words,sounds,beats]:
    for e,n in zip(entries,entries[1:]+[dict(start=round(duration,4))]):
        e['end']=n['start']
# The abbreviated visemes are local to this rig and are documented in docs/face.md.
keys={}
for key,phones in {
    'rest':'_ _:', 'MBP':'m b p', 'FV':'f v', 'TH':'T D', 'L':'l n t d',
    'SZ':'s z', 'OO':'w oU u: O2 O@ r', 'AA':'V a aI E e@',
    'EE':'I eI i: i@3', 'UH':'3: @ @2 @L N g k h'
}.items():
    for ph in phones.split():keys[ph]=key
for e in sounds:
    e['viseme']=keys[e['phone'].lstrip("',")]
print(rate, duration, nframes)
print([(e['word'],e['start']) for e in words])
print(sorted(set(s['phone'] for s in sounds)))
# Keep the comms read clear with soft compression and two subtle room reflections.
dry = [math.tanh(s/17200) for s in frames]
for i,s in enumerate(dry):
    sample=s + .053*dry[i-int(rate*.054)] + .032*dry[i-int(rate*.097)]
    frames[i] = round(28600*sample)
with wave.open(str(target/'dialogue.wav'),'wb') as wav:
    wav.setparams((1,2,rate,len(frames),'NONE','PCM'))
    wav.writeframes(frames.tobytes())
(target/'dialogue.txt').write_text(' '.join(t[0] for t in READ)+'\n')
(target/'dialogue_alignment.json').write_text(json.dumps(dict(
    sample_rate=rate,duration=duration,fps=30,intervals=nframes,time_unit='seconds',
    alignment='eSpeak NG audio callback events. Word and segment spans extend to next onset including pauses.',
    sentences=beats,words=words,phonemes=sounds),indent=2)+'\n')
