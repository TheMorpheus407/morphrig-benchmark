#!/usr/bin/env python3
"""Generate MorphRig spoken dialogue WAV, transcript, and exact phoneme/viseme alignment."""

import json
import math
import os
import re
import struct
import subprocess
import tempfile
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AUDIO_DIR = ROOT / "source" / "audio"
VOICE_MODEL = ROOT / "scratch" / "piper_voice" / "en_US-ljspeech-medium.onnx"
VOICE_CONFIG = ROOT / "scratch" / "piper_voice" / "en_US-ljspeech-medium.onnx.json"

# Original Operative spoken performance about stabilizing a relay network and holding a lane.
# Includes a clear emotional shift: focus -> concern -> surprise/urgency -> joy/confidence.
PHRASES = [
    {
        "text": "Relay three is drifting off-phase. Hold the center lane.",
        "emotion": "focus",
        "pause_before": 0.35,
        "length_scale": 0.96,
        "gaze": "emitter_check",
        "gesture": "hold_palm",
    },
    {
        "text": "Wait, feedback spike on the north trunk!",
        "emotion": "surprise",
        "pause_before": 0.32,
        "length_scale": 0.92,
        "gaze": "look_left_alert",
        "gesture": "alert_recoil",
    },
    {
        "text": "Rerouting power through the backup conduit now.",
        "emotion": "concern_sadness",
        "pause_before": 0.28,
        "length_scale": 0.95,
        "gaze": "emitter_work",
        "gesture": "console_swipe",
    },
    {
        "text": "There! Signal locked, network stabilized.",
        "emotion": "joy_confidence",
        "pause_before": 0.32,
        "length_scale": 0.96,
        "gaze": "camera_confident",
        "gesture": "confirm_fist",
    },
    {
        "text": "This sector is ours. Push forward on my mark.",
        "emotion": "joy_confidence",
        "pause_before": 0.28,
        "length_scale": 0.96,
        "gaze": "camera_direct",
        "gesture": "forward_point",
    },
]

# Explicit IPA / eSpeak-NG phoneme -> MorphRig viseme mapping (documented in rig_usage.md & alignment JSON)
VISEME_MAP = {
    # Bilabial closure (P, B, M)
    "p": "vis_PP", "b": "vis_PP", "m": "vis_PP",
    # Labiodental (F, V)
    "f": "vis_FF", "v": "vis_FF",
    # Dental / tongue-to-teeth (TH, DH)
    "T": "vis_TH", "D": "vis_TH", "θ": "vis_TH", "ð": "vis_TH",
    # Alveolar stops & nasals/laterals (T, D, N, L)
    "t": "vis_DD", "d": "vis_DD", "n": "vis_DD", "l": "vis_DD", "ɾ": "vis_DD",
    # Velar (K, G, NG)
    "k": "vis_kk", "g": "vis_kk", "N": "vis_kk", "ŋ": "vis_kk", "h": "vis_kk",
    # Postalveolar (SH, ZH, CH, JH)
    "S": "vis_CH", "Z": "vis_CH", "tS": "vis_CH", "dZ": "vis_CH",
    "ʃ": "vis_CH", "ʒ": "vis_CH", "tʃ": "vis_CH", "dʒ": "vis_CH",
    # Sibilants (S, Z)
    "s": "vis_SS", "z": "vis_SS",
    # Rhotic / R
    "r": "vis_RR", "ɹ": "vis_RR", "ɚ": "vis_RR", "ɝ": "vis_RR", "3": "vis_RR",
    # Open vowels (AA, AE, AH, AY, AW)
    "A": "vis_AA", "a": "vis_AA", "V": "vis_AA", "@": "vis_AA", "ɑ": "vis_AA",
    "æ": "vis_AA", "ʌ": "vis_AA", "ə": "vis_AA", "ɐ": "vis_AA", "aɪ": "vis_AA", "aʊ": "vis_AA",
    # Wide vowels (EE, IH, EY, EH, Y)
    "i": "vis_EE", "I": "vis_EE", "e": "vis_EE", "E": "vis_EE", "j": "vis_EE",
    "ɪ": "vis_EE", "ɛ": "vis_EE", "eɪ": "vis_EE",
    # Rounded vowels & labiovelar (OO, OW, AO, UH, W)
    "u": "vis_OO", "U": "vis_OO", "o": "vis_OO", "O": "vis_OO", "w": "vis_OO",
    "ʊ": "vis_OO", "ɔ": "vis_OO", "oʊ": "vis_OO", "ɔɪ": "vis_OO",
}

# Relative phoneme durations (vowels hold longer than plosives)
VOWEL_VISEMES = {"vis_AA", "vis_EE", "vis_OO", "vis_RR"}


def synthesize_phrase_piper(text: str, out_wav: Path, length_scale: float) -> None:
    cmd = [
        "nix-shell", "-p", "piper-tts", "--run",
        f"piper -m '{VOICE_MODEL}' -c '{VOICE_CONFIG}' --length-scale {length_scale:.3f} -f '{out_wav}'"
    ]
    proc = subprocess.run(cmd, input=text.encode("utf-8"), check=True, capture_output=True)


def get_word_phonemes_espeak(word: str) -> list[str]:
    clean = re.sub(r"[^A-Za-z']", "", word)
    if not clean:
        return []
    cmd = [
        "nix-shell", "-p", "espeak-ng", "--run",
        f"espeak-ng -v en-us -q --ipa=3 \"{clean}\""
    ]
    proc = subprocess.run(cmd, check=True, capture_output=True, text=True)
    raw = proc.stdout.strip()
    # --ipa=3 separates phonemes with underscores
    raw = raw.replace("ˈ", "").replace("ˌ", "").replace("ː", "").replace("̩", "")
    tokens = [t.strip() for t in re.split(r"[_\s]+", raw) if t.strip()]
    return tokens


def map_phoneme_to_viseme(ph: str) -> str:
    if ph in VISEME_MAP:
        return VISEME_MAP[ph]
    # Try longest prefix match
    for length in (2, 1):
        if len(ph) >= length and ph[:length] in VISEME_MAP:
            return VISEME_MAP[ph[:length]]
    return "vis_AA"


def read_wav_float(path: Path) -> tuple[list[float], int]:
    with wave.open(str(path), "rb") as wf:
        sr = wf.getframerate()
        nch = wf.getnchannels()
        sw = wf.getsampwidth()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)
    assert sw == 2, f"Expected 16-bit PCM, got {sw*8}-bit"
    samples = struct.unpack(f"<{nframes * nch}h", raw)
    if nch > 1:
        samples = samples[::nch]
    return [s / 32768.0 for s in samples], sr


def resample_linear(samples: list[float], src_sr: int, dst_sr: int) -> list[float]:
    if src_sr == dst_sr:
        return samples
    ratio = dst_sr / src_sr
    out_len = int(round(len(samples) * ratio))
    out = [0.0] * out_len
    n = len(samples)
    for i in range(out_len):
        pos = i / ratio
        idx = int(pos)
        frac = pos - idx
        if idx + 1 < n:
            out[i] = samples[idx] * (1.0 - frac) + samples[idx + 1] * frac
        else:
            out[i] = samples[n - 1]
    return out


def trim_silence(samples: list[float], sr: int, thresh: float = 0.012, pad_s: float = 0.035) -> tuple[list[float], int, int]:
    win = max(1, int(sr * 0.01))
    n = len(samples)
    first = 0
    for i in range(0, n, win):
        rms = math.sqrt(sum(x * x for x in samples[i:i + win]) / max(1, min(win, n - i)))
        if rms > thresh:
            first = max(0, i - int(sr * pad_s))
            break
    last = n
    for i in range(n - win, -1, -win):
        rms = math.sqrt(sum(x * x for x in samples[i:i + win]) / max(1, min(win, n - i)))
        if rms > thresh:
            last = min(n, i + win + int(sr * pad_s))
            break
    return samples[first:last], first, last


def compute_energy_envelope(samples: list[float], sr: int, frame_ms: float = 10.0) -> list[float]:
    step = max(1, int(sr * frame_ms / 1000.0))
    env = []
    for i in range(0, len(samples), step):
        seg = samples[i:i + step]
        if not seg:
            break
        rms = math.sqrt(sum(x * x for x in seg) / len(seg))
        env.append(rms)
    return env


def align_phonemes_to_phrase_audio(
    words: list[str],
    word_phonemes: list[list[str]],
    samples: list[float],
    sr: int,
    phrase_start: float,
) -> tuple[list[dict], list[dict]]:
    """Distribute word and phoneme timestamps across the voiced audio energy of the phrase."""
    dur = len(samples) / sr
    env = compute_energy_envelope(samples, sr, frame_ms=5.0)
    # Find voiced start and end inside trimmed phrase
    thresh = 0.015
    v_start_idx = 0
    v_end_idx = len(env) - 1
    for i, e in enumerate(env):
        if e > thresh:
            v_start_idx = i
            break
    for i in range(len(env) - 1, -1, -1):
        if env[i] > thresh:
            v_end_idx = i
            break
    t0 = v_start_idx * 0.005
    t1 = min(dur, (v_end_idx + 1) * 0.005)
    active_dur = max(0.15, t1 - t0)

    # Compute cumulative acoustic activity (voiced energy + small floor) for natural pacing
    active_env = env[v_start_idx:v_end_idx + 1]
    weights_time = [max(0.03, e ** 0.65) for e in active_env]
    cum_time = [0.0]
    for w in weights_time:
        cum_time.append(cum_time[-1] + w)
    total_energy = cum_time[-1] if cum_time[-1] > 0 else 1.0

    def energy_frac_to_time(frac: float) -> float:
        target = max(0.0, min(1.0, frac)) * total_energy
        # binary search
        lo, hi = 0, len(cum_time) - 1
        while lo < hi:
            mid = (lo + hi) // 2
            if cum_time[mid] < target:
                lo = mid + 1
            else:
                hi = mid
        idx = max(0, lo - 1)
        span = max(1e-9, cum_time[idx + 1] - cum_time[idx])
        local = (target - cum_time[idx]) / span
        return t0 + (idx + local) * 0.005

    # Build weighted phoneme list with small inter-word punctuation gaps
    items = []
    for wi, (w, phs) in enumerate(zip(words, word_phonemes)):
        for ph in phs:
            vis = map_phoneme_to_viseme(ph)
            wt = 1.65 if vis in VOWEL_VISEMES else 0.85
            items.append({"type": "ph", "word_idx": wi, "word": w, "phoneme": ph, "viseme": vis, "weight": wt})
        if w.endswith((",", ";")):
            items.append({"type": "pause", "word_idx": wi, "word": "", "phoneme": "sil", "viseme": "vis_sil", "weight": 2.4})
        elif w.endswith((".", "!", "?")) and wi < len(words) - 1:
            items.append({"type": "pause", "word_idx": wi, "word": "", "phoneme": "sil", "viseme": "vis_sil", "weight": 3.0})
        elif wi < len(words) - 1:
            items.append({"type": "gap", "word_idx": wi, "word": "", "phoneme": "sil", "viseme": "vis_sil", "weight": 0.25})

    total_wt = sum(it["weight"] for it in items) or 1.0
    cur_wt = 0.0
    ph_entries = []
    word_bounds: dict[int, list[float]] = {}

    for it in items:
        s_frac = cur_wt / total_wt
        cur_wt += it["weight"]
        e_frac = cur_wt / total_wt
        ts = phrase_start + energy_frac_to_time(s_frac)
        te = phrase_start + energy_frac_to_time(e_frac)
        # Measure peak audio RMS during this phoneme for natural jaw/lip amplitude scaling
        s_samp = max(0, int((ts - phrase_start) * sr))
        e_samp = min(len(samples), max(s_samp + 1, int((te - phrase_start) * sr)))
        seg = samples[s_samp:e_samp]
        rms = math.sqrt(sum(x * x for x in seg) / len(seg)) if seg else 0.0
        amp = min(1.0, max(0.35, rms * 5.2)) if it["type"] == "ph" else 0.0

        if it["type"] in ("ph", "pause"):
            ph_entries.append({
                "phoneme": it["phoneme"],
                "viseme": it["viseme"],
                "word": it["word"],
                "start": round(ts, 4),
                "end": round(te, 4),
                "amplitude": round(amp, 3),
            })
        if it["type"] == "ph":
            wi = it["word_idx"]
            if wi not in word_bounds:
                word_bounds[wi] = [ts, te]
            else:
                word_bounds[wi][1] = te

    word_entries = []
    for wi, w in enumerate(words):
        if wi in word_bounds:
            word_entries.append({
                "word": w,
                "start": round(word_bounds[wi][0], 4),
                "end": round(word_bounds[wi][1], 4),
            })
    return word_entries, ph_entries


def main() -> None:
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    target_sr = 44100
    full_samples: list[float] = []
    all_words: list[dict] = []
    all_phonemes: list[dict] = []
    phrase_timeline: list[dict] = []

    # Pre-fetch all word phonemes in ONE espeak-ng batch to be fast
    unique_words = []
    for p in PHRASES:
        for w in p["text"].split():
            clean = re.sub(r"[^A-Za-z']", "", w)
            if clean and clean not in unique_words:
                unique_words.append(clean)

    # Batch query espeak-ng with --ipa=1 (underscore-delimited phonemes)
    word_to_ph: dict[str, list[str]] = {}
    joined = "\n".join(unique_words)
    proc = subprocess.run(
        ["nix-shell", "-p", "espeak-ng", "--run", "espeak-ng -v en-us -q --ipa=1"],
        input=joined,
        text=True,
        check=True,
        capture_output=True,
    )
    lines = [ln.strip() for ln in proc.stdout.strip().splitlines()]
    assert len(lines) == len(unique_words), f"Expected {len(unique_words)} lines, got {len(lines)}"
    for w, ln in zip(unique_words, lines):
        ln_clean = ln.replace("ˈ", "").replace("ˌ", "").replace("ː", "").replace("̩", "").replace("\u200d", "")
        word_to_ph[w] = [t for t in re.split(r"[_\s]+", ln_clean) if t]

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        for idx, p in enumerate(PHRASES):
            pause_samples = [0.0] * int(round(p["pause_before"] * target_sr))
            if full_samples:
                all_phonemes.append({
                    "phoneme": "sil",
                    "viseme": "vis_sil",
                    "word": "",
                    "start": round(len(full_samples) / target_sr, 4),
                    "end": round((len(full_samples) + len(pause_samples)) / target_sr, 4),
                    "amplitude": 0.0,
                })
            else:
                all_phonemes.append({
                    "phoneme": "sil",
                    "viseme": "vis_sil",
                    "word": "",
                    "start": 0.0,
                    "end": round(len(pause_samples) / target_sr, 4),
                    "amplitude": 0.0,
                })
            full_samples.extend(pause_samples)

            raw_wav = tmp / f"phrase_{idx}.wav"
            synthesize_phrase_piper(p["text"], raw_wav, p["length_scale"])
            samples, sr = read_wav_float(raw_wav)
            samples = resample_linear(samples, sr, target_sr)
            samples, _, _ = trim_silence(samples, target_sr)

            phrase_start = len(full_samples) / target_sr
            words = p["text"].split()
            w_phs = [word_to_ph.get(re.sub(r"[^A-Za-z']", "", w), ["ə"]) for w in words]
            w_entries, ph_entries = align_phonemes_to_phrase_audio(words, w_phs, samples, target_sr, phrase_start)

            full_samples.extend(samples)
            phrase_end = len(full_samples) / target_sr
            all_words.extend(w_entries)
            all_phonemes.extend(ph_entries)
            phrase_timeline.append({
                "index": idx,
                "text": p["text"],
                "start": round(phrase_start, 4),
                "end": round(phrase_end, 4),
                "emotion": p["emotion"],
                "gaze": p["gaze"],
                "gesture": p["gesture"],
            })

    # Trailing settle silence (~0.65s so final gesture & smile settle naturally)
    tail_start = len(full_samples) / target_sr
    tail_pause = [0.0] * int(round(0.65 * target_sr))
    full_samples.extend(tail_pause)
    total_dur = len(full_samples) / target_sr
    all_phonemes.append({
        "phoneme": "sil",
        "viseme": "vis_sil",
        "word": "",
        "start": round(tail_start, 4),
        "end": round(total_dur, 4),
        "amplitude": 0.0,
    })

    # Normalize audio to -1.5 dBFS peak
    peak = max(abs(x) for x in full_samples) or 1.0
    gain = 0.84 / peak
    pcm = [max(-32767, min(32767, int(round(x * gain * 32767.0)))) for x in full_samples]

    out_wav = AUDIO_DIR / "dialogue.wav"
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(target_sr)
        wf.writeframes(struct.pack(f"<{len(pcm)}h", *pcm))

    transcript = " ".join(p["text"] for p in PHRASES)
    (AUDIO_DIR / "dialogue.txt").write_text(transcript + "\n", encoding="utf-8")

    # Compute exact 30 FPS frame count
    fps = 30
    total_frames = int(round(total_dur * fps))

    alignment = {
        "audio_file": "source/audio/dialogue.wav",
        "transcript_file": "source/audio/dialogue.txt",
        "transcript": transcript,
        "sample_rate_hz": target_sr,
        "duration_seconds": round(total_dur, 4),
        "fps": fps,
        "total_frames": total_frames,
        "voice_source": {
            "engine": "piper-tts 1.4.2",
            "model": "en_US-ljspeech-medium",
            "dataset_license": "Public Domain (LJ Speech)",
            "model_license": "MIT",
            "phonemizer": "espeak-ng 1.52.0.1 (--ipa=1) + acoustic RMS energy alignment",
        },
        "viseme_inventory": [
            "vis_sil", "vis_PP", "vis_FF", "vis_TH", "vis_DD", "vis_kk",
            "vis_CH", "vis_SS", "vis_RR", "vis_AA", "vis_EE", "vis_OO",
        ],
        "phrases": phrase_timeline,
        "words": all_words,
        "phonemes": all_phonemes,
    }
    (AUDIO_DIR / "dialogue_alignment.json").write_text(json.dumps(alignment, indent=2), encoding="utf-8")
    print(f"Generated {out_wav}: duration={total_dur:.3f}s ({total_frames} frames @ {fps}fps), words={len(all_words)}, phonemes={len(all_phonemes)}")
    for pt in phrase_timeline:
        print(f"  [{pt['start']:6.2f}s - {pt['end']:6.2f}s] ({pt['emotion']:15s} | {pt['gaze']:16s}) {pt['text']}")


if __name__ == "__main__":
    main()
