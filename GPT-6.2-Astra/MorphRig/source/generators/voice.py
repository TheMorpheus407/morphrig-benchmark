"""Generate original spoken line and sample-timed alignment with eSpeak NG."""
import ctypes as C
import ctypes.util
import json
import os
from pathlib import Path
import shutil
import wave

BASE = Path(__file__).resolve().parents[1] / 'audio'
LINE = ("Wait. The east lane just went quiet. Keep your eyes on the relay while I bring the network back. "
        "There. See that second pulse? Five clean bars. We are stable. Open the lane. I'll hold it.")


class EventID(C.Union):
    _fields_ = [('number', C.c_int), ('name', C.c_void_p), ('phone', C.c_char * 8)]


class Event(C.Structure):
    _fields_ = [('type', C.c_int), ('uid', C.c_uint), ('pos', C.c_int), ('length', C.c_int),
                ('ms', C.c_int), ('sample', C.c_int), ('data', C.c_void_p), ('id', EventID)]


def shape(phone):
    phone = phone.lstrip("',")
    if phone.startswith('_') or not phone:
        return 'rest'
    if phone in ('p','b','m'):
        return 'V_MBP'
    if phone in ('f','v'):
        return 'V_FV'
    if phone in ('D','T','t','d','n','l','L','t#','d#'):
        return 'V_TH'
    if phone in ('w','O','O:','o','oU','U','u:','u','3:','3','@U','aU','OI','U@','O2'):
        return 'V_OO'
    if phone in ('i','i:','I','I2','e','eI','e@','j','I@','i@','i@3'):
        return 'V_EE'
    if phone in ('aI@','A:','a','aI','a#','E','@','V','0','A','aa','ar','@2'):
        return 'V_AA'
    return 'V_C'


def main():
    exe = shutil.which('espeak-ng')
    if not exe and not os.environ.get('ESPEAK_LIBRARY'):
        raise SystemExit('Run voice.py in nix-shell -p espeak-ng, or set ESPEAK_LIBRARY.')
    lib = C.CDLL(os.environ.get('ESPEAK_LIBRARY') or str(Path(exe).resolve().parents[1] / 'lib/libespeak-ng.so'))
    lib.espeak_Initialize.argtypes = [C.c_int,C.c_int,C.c_char_p,C.c_int]
    rate = lib.espeak_Initialize(2, 0, None, 1)
    if rate <= 0:
        raise RuntimeError('eSpeak NG initialization failed')
    pcm, words, phones = [], [], []
    callback_type = C.CFUNCTYPE(C.c_int,C.POINTER(C.c_short),C.c_int,C.POINTER(Event))

    @callback_type
    def callback(data, count, events):
        if data and count:
            pcm.append(C.string_at(data, count*2))
        idx = 0
        while events[idx].type:
            ev = events[idx]
            if ev.type == 7:
                ph = bytes(ev.id.phone).decode('utf8')
                phones.append(dict(start_s=round(ev.ms/1000,3), phoneme=ph, viseme=shape(ph)))
            elif ev.type == 1:
                words.append(dict(start_s=round(ev.ms/1000,3), word=LINE[ev.pos-1:ev.pos-1+ev.length]))
            idx += 1
        return 0

    lib.espeak_SetSynthCallback(callback)
    if lib.espeak_SetVoiceByName(b'en-us+f3'):
        raise RuntimeError('Missing eSpeak NG en-us+f3 voice')
    for parameter, value in ((1,149),(2,88),(3,43),(4,61)):
        lib.espeak_SetParameter(parameter,value,0)
    raw = LINE.encode('utf8') + b'\0'
    if lib.espeak_Synth(raw,len(raw),0,1,0,1,None,None):
        raise RuntimeError('Synthesis failed')
    lib.espeak_Synchronize()
    lib.espeak_Terminate()
    BASE.mkdir(exist_ok=True, parents=True)
    samples = b''.join(pcm)
    duration = len(samples)/(rate*2)
    # Synchronous espeak can coalesce an unstressed article into the preceding
    # word event. Align that article to its actual voiced dental onset.
    onset=next(e['start_s'] for e in phones if e['phoneme']=='D' and
               next(w['start_s'] for w in words if w['word']=='on') < e['start_s'] <
               next(w['start_s'] for w in words if w['word']=='relay'))
    words.insert(next(i for i,w in enumerate(words) if w['word']=='relay'),dict(start_s=onset,word='the'))
    for w in words:
        if w['word']=='I' and w['start_s']>13:
            w['word']="I'll"
    for track in (phones,words):
        for i,entry in enumerate(track):
            entry['end_s'] = track[i+1]['start_s'] if i+1 < len(track) else round(duration,5)
    with wave.open(str(BASE/'dialogue.wav'),'wb') as f:
        f.setparams((1,2,rate,0,'NONE','not compressed'))
        f.writeframes(samples)
    (BASE/'dialogue.txt').write_text(LINE+'\n')
    (BASE/'dialogue_alignment.json').write_text(json.dumps(dict(voice='eSpeak NG en-us+f3', timing='Synthesis callback audio_position in milliseconds', sample_rate=rate, duration_seconds=duration, words=words, phonemes=phones),indent=2)+'\n')
    print(f'{duration:.3f} s, {len(words)} words, {len(phones)} phone events.')


if __name__ == '__main__':
    main()
