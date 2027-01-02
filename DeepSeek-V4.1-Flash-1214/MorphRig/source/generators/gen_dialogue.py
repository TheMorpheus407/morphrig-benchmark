#!/usr/bin/env python3
"""Synthesize the original dialogue line with eSpeak NG (local, GPLv3'ed output permitted)
and write dialogue.wav, dialogue.txt and dialogue_alignment.json.
The voice is a synthetic formant voice; no identifiable person is cloned.
"""
import os, sys, re, json, math, wave, subprocess, tempfile
import numpy as np

import shutil
ESPEAK = os.environ.get("ESPEAK_NG") or shutil.which("espeak-ng")
if not ESPEAK or not os.path.exists(ESPEAK):
    ESPEAK = ""
    for p in ["/run/current-system/sw/bin/espeak-ng", "/usr/bin/espeak-ng",
              "/nix/store/90f8wx8czb6kxg9diz9q80y73lppvqic-espeak-ng-1.52.0.1-unstable-2025-09-09/bin/espeak-ng"]:
        if os.path.exists(p):
            ESPEAK = p
            break
if not ESPEAK:
    raise SystemExit("espeak-ng not found; install it (nix-shell -p espeak-ng) or set ESPEAK_NG")

TEXT = ("Operative Vex Seven online. I am holding this lane. "
        "Grid traffic is unstable, but I have the relay locked. "
        "Rerouting power, now. Network stabilized. Nothing gets through me.")

PHRASES = [
    ("Operative Vex Seven online.", ["Operative", "Vex", "Seven", "online"], 0.30),
    ("I am holding this lane.", ["I", "am", "holding", "this", "lane"], 0.34),
    ("Grid traffic is unstable, but I have the relay locked.", ["Grid", "traffic", "is", "unstable", "but", "I", "have", "the", "relay", "locked"], 0.36),
    ("Rerouting power, now.", ["Rerouting", "power", "now"], 0.48),
    ("Network stabilized.", ["Network", "stabilized"], 0.42),
    ("Nothing gets through me.", ["Nothing", "gets", "through", "me"], 0.0),
]

VOICE = "en-us+f3"
SPEED = 132
PITCH = 46

def synth(text, path, speed=SPEED):
    cmd = [ESPEAK, "-v", VOICE, "-s", str(speed), "-p", str(PITCH), "-a", "165", "-w", path, text]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def read_wav(path):
    with wave.open(path, 'rb') as w:
        sr = w.getframerate(); ch = w.getnchannels(); sw = w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if sw != 2:
        raise RuntimeError("expected 16-bit")
    arr = np.frombuffer(raw, dtype='<i2').astype(np.float32) / 32768.0
    if ch > 1:
        arr = arr.reshape(-1, ch).mean(axis=1)
    return arr, sr

def write_wav(path, samples, sr):
    samples = np.clip(samples, -1.0, 1.0)
    data = (samples * 32767.0).astype('<i2').tobytes()
    with wave.open(path, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(data)

def phonemes_for(word):
    r = subprocess.run([ESPEAK, "-v", VOICE, "-s", str(SPEED), "-q", "-x", word],
                       capture_output=True, text=True, check=True)
    return r.stdout.strip().split('\n')[0]

# coarse phoneme -> viseme mapping (eSpeak mnemonics)
VOWELS = {
    '0': 'viseme_OH', 'O': 'viseme_OH', 'o': 'viseme_OH',
    'a': 'viseme_AE', '@': 'viseme_UH', 'V': 'viseme_UH', 'A': 'viseme_AA',
    'E': 'viseme_AE', 'I': 'viseme_IH', 'i': 'viseme_EE', 'u': 'viseme_OO',
    'U': 'viseme_UH', '3': 'viseme_RR', 'e': 'viseme_AE', '1': 'viseme_EE', '2': 'viseme_AE',
    '6': 'viseme_UH', 'I2': 'viseme_EE', 'eI': 'viseme_AE', 'aI': 'viseme_AA', 'aU': 'viseme_AA', 'OI': 'viseme_OO',
}

def map_phoneme(p):
    # strip stress marks and length marks; handle multi-char diphthongs crudely
    p = p.replace("'", "").replace(",", "").replace(":", "").replace(";", "")
    if not p:
        return None
    if p in ('p', 'b'):
        return 'viseme_PP'
    if p == 'm':
        return 'viseme_MM'
    if p in ('f', 'v'):
        return 'viseme_FF'
    if p in ('T', 'D'):
        return 'viseme_TH'
    if p in ('s', 'z'):
        return 'viseme_SS'
    if p in ('S', 'Z', 'tS', 'dZ'):
        return 'viseme_CH'
    if p in ('t', 'd', 'n', 'N', 'l', 'L'):
        return 'viseme_NN' if p in ('t', 'd', 'n', 'N') else 'viseme_LL'
    if p in ('k', 'g', 'h'):
        return 'viseme_CH' if p in ('k', 'g') else 'viseme_AA'
    if p == 'r' or p.startswith('r'):
        return 'viseme_RR'
    if p in ('w',):
        return 'viseme_OO'
    if p in ('j',):
        return 'viseme_EE'
    if p in VOWELS:
        return VOWELS[p]
    # handle diphthong-looking strings
    if len(p) >= 2:
        first = p[0]
        if first in VOWELS:
            return VOWELS[first]
    return 'viseme_UH'

def visemes_from_phonemes(ph_str):
    # split eSpeak phoneme string into tokens (letters/symbols, apostrophes stripped)
    # multi-character phonemes in espeak output include @, 3, aI, etc; treat char-wise with common pairs
    s = ph_str.replace("'", "")
    tokens = []
    i = 0
    multi = ['aI', 'aU', 'eI', 'OI', 'dZ', 'tS', 'I2', 'i:', 'u:', '3:']
    while i < len(s):
        matched = False
        for m in multi:
            if s.startswith(m, i):
                tokens.append(m); i += len(m); matched = True; break
        if matched:
            continue
        ch = s[i]; i += 1
        if ch in (' ', '_', '|'):
            continue
        tokens.append(ch)
    vis = []
    for tok in tokens:
        v = map_phoneme(tok)
        if v:
            vis.append(v)
    return vis

def main(out_audio_dir):
    os.makedirs(out_audio_dir, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix='morphrig_dlg_')
    full = []
    sr_out = None
    words_json = []
    viseme_events = []
    t_cursor = 0.0
    phrase_spans = []
    for pi, (phrase_text, words, pause_after) in enumerate(PHRASES):
        p_path = os.path.join(tmp, f'phrase_{pi}.wav')
        synth(phrase_text, p_path, speed=SPEED)
        p_audio, sr = read_wav(p_path)
        sr_out = sr
        # trim leading/trailing silence a bit
        nz = np.where(np.abs(p_audio) > 0.005)[0]
        if len(nz):
            a = max(0, nz[0] - int(0.01 * sr)); b = min(len(p_audio), nz[-1] + int(0.05 * sr))
            p_audio = p_audio[a:b]
        p_start = t_cursor
        p_dur = len(p_audio) / sr
        # word relative durations from individual synthesis
        w_weights = []
        w_phon = []
        for wtext in words:
            w_path = os.path.join(tmp, f'w_{pi}_{len(w_weights)}.wav')
            synth(wtext, w_path, speed=SPEED)
            wa, _ = read_wav(w_path)
            wnz = np.where(np.abs(wa) > 0.005)[0]
            wd = (len(wa) / sr) if not len(wnz) else ((wnz[-1] - wnz[0]) / sr + 0.03)
            w_weights.append(max(0.05, wd))
            ph = phonemes_for(wtext)
            w_phon.append(ph)
        total_w = sum(w_weights)
        # available duration minus small gaps between words
        lead = 0.0
        gap = 0.012
        available = max(0.2, p_dur - 0.02 - gap * (len(words) - 1))
        wc = t_cursor + 0.01
        for wi, (wtext, wt, ph) in enumerate(zip(words, w_weights, w_phon)):
            wd = available * (wt / total_w)
            w_start = wc; w_end = wc + wd
            vis_list = visemes_from_phonemes(ph)
            if not vis_list:
                vis_list = ['viseme_UH']
            # distribute visemes across word; insert short closure/silence before plosives etc.
            weights = []
            for v in vis_list:
                if v in ('viseme_PP', 'viseme_MM'):
                    weights.append(0.65)
                elif v in ('viseme_AA', 'viseme_AE', 'viseme_OH', 'viseme_OO', 'viseme_EE'):
                    weights.append(1.35)
                elif v in ('viseme_FF', 'viseme_TH', 'viseme_SS', 'viseme_CH', 'viseme_RR', 'viseme_LL'):
                    weights.append(1.05)
                else:
                    weights.append(0.9)
            tot = sum(weights)
            vt = w_start
            for v, wv in zip(vis_list, weights):
                vd = wd * (wv / tot)
                viseme_events.append({'start': round(vt, 3), 'end': round(vt + vd, 3), 'viseme': v})
                vt += vd
            words_json.append({'word': wtext, 'start': round(w_start, 3), 'end': round(w_end, 3),
                               'phonemes': ph, 'visemes': vis_list})
            wc = w_end + gap
        # append phrase audio
        full.append(p_audio)
        t_cursor += p_dur
        if pause_after > 0:
            sil = np.zeros(int(pause_after * sr), dtype=np.float32)
            full.append(sil)
            t_cursor += pause_after
        phrase_spans.append({'text': phrase_text, 'start': round(p_start, 3), 'end': round(p_start + p_dur, 3)})
    audio = np.concatenate(full)
    # normalize to -1 dBFS
    peak = np.max(np.abs(audio)) or 1.0
    audio = audio * (0.89 / peak)
    wav_tmp = os.path.join(tmp, 'dialogue_raw.wav')
    write_wav(wav_tmp, audio, sr_out)
    out_wav = os.path.join(out_audio_dir, 'dialogue.wav')
    # convert to 48 kHz mono PCM16 for engine friendliness
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', wav_tmp, '-ar', '48000', '-ac', '1', '-c:a', 'pcm_s16le', out_wav], check=True)
    duration = round(len(audio) / sr_out, 3)
    with open(os.path.join(out_audio_dir, 'dialogue.txt'), 'w') as f:
        f.write(TEXT + '\n')
    # expression/gesture cue plan (seconds)
    alignment = {
        'audio': 'dialogue.wav',
        'text': TEXT,
        'sample_rate': 48000,
        'source_sample_rate': sr_out,
        'duration_s': duration,
        'fps': 30,
        'voice': {'engine': 'eSpeak NG 1.52', 'voice': VOICE, 'speed_wpm': SPEED, 'pitch': PITCH,
                  'license_note': 'Synthetic formant speech generated locally; no human voice clone.'},
        'words': words_json,
        'visemes': viseme_events,
        'phrases': phrase_spans,
        'performance_cues': [
            {'time': 0.0, 'type': 'expression', 'preset': 'focus', 'blend': 0.3},
            {'time': 0.0, 'type': 'gaze', 'target': 'camera', 'blend': 0.3},
            {'time': round(phrase_spans[2]['start'], 3), 'type': 'expression', 'preset': 'concern_sadness', 'blend': 0.35},
            {'time': round(phrase_spans[2]['start'] + 1.2, 3), 'type': 'gaze', 'target': 'console_left', 'blend': 0.25},
            {'time': round(phrase_spans[3]['start'], 3), 'type': 'expression', 'preset': 'anger', 'blend': 0.3},
            {'time': round(phrase_spans[3]['start'], 3), 'type': 'gesture', 'name': 'reach_console', 'blend': 0.35},
            {'time': round(phrase_spans[4]['start'], 3), 'type': 'expression', 'preset': 'joy_confidence', 'blend': 0.45},
            {'time': round(phrase_spans[4]['start'], 3), 'type': 'gaze', 'target': 'camera', 'blend': 0.3},
            {'time': round(phrase_spans[5]['start'], 3), 'type': 'expression', 'preset': 'focus', 'blend': 0.3},
            {'time': round(phrase_spans[5]['start'] + 0.5, 3), 'type': 'gesture', 'name': 'open_palm_guard', 'blend': 0.35},
            {'time': round(max(0.1, duration - 0.8), 3), 'type': 'expression', 'preset': 'joy_confidence', 'blend': 0.4},
        ],
    }
    with open(os.path.join(out_audio_dir, 'dialogue_alignment.json'), 'w') as f:
        json.dump(alignment, f, indent=2)
    print('DIALOGUE_DONE duration=%.3fs words=%d visemes=%d' % (duration, len(words_json), len(viseme_events)))
    print('phrase spans:', phrase_spans)

if __name__ == '__main__':
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), '..', 'audio')
    main(os.path.abspath(out))
