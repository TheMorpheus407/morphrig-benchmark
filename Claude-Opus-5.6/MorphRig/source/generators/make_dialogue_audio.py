"""MORPHRIG - dialogue audio + alignment (run outside Blender: python 3, `pip install piper-tts onnx onnxruntime numpy scipy`).

python make_dialogue_audio.py <voice.onnx> <out_dir>
Voice: rhasspy/piper-voices en_GB-vctk-medium (CSTR VCTK corpus, CC BY 4.0), anonymous speaker id p300.
Phoneme durations come from the synthesiser itself, so the alignment is exact and not estimated afterwards.
"""
import sys, os, json, wave
import numpy as np, scipy.signal as ss
from piper_tts import PiperVoice, SynthesisConfig

SPEAKER = 'p300'; SR = 48000
PHRASES = [  # text, length scale, silence before (s), emotion label
    ("Lane three is mine. I will hold it.", 1.04, .55, 'confidence'),
    ("Wait.", 1.10, .50, 'concern'),
    ("The relay is dropping packets, one after another.", 1.10, .34, 'concern'),
    ("No. Not tonight.", 1.08, .62, 'resolve'),
    ("Patch me through, keep your heads down, and watch how we bring this network home.", 1.03, .30, 'resolve')]
TAIL = .85

def main(voice, out):
    v = PiperVoice.load(voice, include_alignments=True); sid = v.config.speaker_id_map[SPEAKER]; sr = v.config.sample_rate; os.makedirs(out, exist_ok=True); audio, ph, words, segs, t = [], [], [], [], 0.0
    np.random.seed(7)
    for text, ls, gap, emo in PHRASES:
        audio.append(np.zeros(int(gap * sr), np.float32)); t += len(audio[-1]) / sr; s0 = t; toks = text.split(); wi = 0; cur = None
        for ch in v.synthesize(text, SynthesisConfig(speaker_id=sid, length_scale=ls, noise_scale=.36, noise_w_scale=.45), include_alignments=True):
            x = ch.audio_float_array.astype(np.float32); tt = t
            for a in ch.phoneme_alignments:
                d = float(a.num_samples) / ch.sample_rate; p = a.phoneme
                if p in (' ', '^', '$', '_', '.', ',', '?', '!'):
                    if cur is not None: cur['end'] = round(tt, 4); words.append(cur); cur = None
                    ph.append(dict(p='sil', start=round(tt, 4), end=round(tt + d, 4)))
                elif p in ('ˈ', 'ˌ', 'ː'):                                        # stress / length marks carry time but belong to a neighbour
                    ph.append(dict(p=p, start=round(tt, 4), end=round(tt + d, 4)))
                else:
                    if cur is None: cur = dict(word=toks[wi].strip('.,') if wi < len(toks) else '?', start=round(tt, 4), segment=len(segs)); wi += 1
                    ph.append(dict(p=p, start=round(tt, 4), end=round(tt + d, 4)))
                tt += d
            if cur is not None: cur['end'] = round(tt, 4); words.append(cur); cur = None
            audio.append(x); t += len(x) / ch.sample_rate
        segs.append(dict(text=text, start=round(s0, 4), end=round(t, 4), emotion=emo))
    audio.append(np.zeros(int(TAIL * sr), np.float32)); x = np.concatenate(audio); y = ss.resample_poly(x, SR, sr) if SR % sr == 0 else ss.resample(x, int(len(x) * SR / sr))
    # gentle clean-up: rumble filter, presence, normalise to -1.5 dBFS peak
    sos = ss.butter(2, 85, 'hp', fs=SR, output='sos'); y = ss.sosfilt(sos, y); y = np.tanh(y / np.abs(y).max() * 1.25) / np.tanh(1.25); y *= 10 ** (-1.5 / 20) / np.abs(y).max()
    with wave.open(os.path.join(out, 'dialogue.wav'), 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((y * 32767).astype('<i2').tobytes())
    # merge stress / length marks into the following / preceding phoneme
    m = []; pend = None
    for q in ph:
        if q['p'] in ('ˈ', 'ˌ'): pend = q; continue
        if q['p'] == 'ː' and m: m[-1]['end'] = q['end']; m[-1]['long'] = True; continue
        r = dict(q)
        if pend is not None: r['start'] = pend['start']; r['stress'] = 1 if pend['p'] == 'ˈ' else 2; pend = None
        if r['p'] == 'sil' and m and m[-1]['p'] == 'sil': m[-1]['end'] = r['end']; continue
        m.append(r)
    dur = len(y) / SR; open(os.path.join(out, 'dialogue.txt'), 'w').write('\n'.join(p[0] for p in PHRASES) + '\n')
    json.dump(dict(audio='dialogue.wav', sample_rate=SR, duration=round(dur, 4), fps=30, frames=int(round(dur * 30)), voice=dict(engine='piper-tts', model='en_GB-vctk-medium', speaker=SPEAKER, license='CC BY 4.0'), segments=segs, words=words, phonemes=m), open(os.path.join(out, 'dialogue_alignment.json'), 'w'), indent=1, ensure_ascii=False)
    print('duration', round(dur, 2), 's', 'words', len(words), 'phonemes', len(m)); print([(w['word'], w['start']) for w in words])

if __name__ == '__main__': main(sys.argv[1], sys.argv[2])
