"""Synthesise the spoken line with a local Piper voice and write audio, transcript and alignment.

    python make_dialogue.py --voice /path/en_GB-cori-high.onnx [--out ../audio]

The timing comes from the synthesis model itself (per phoneme sample counts of the generated audio),
so alignment and audio cannot drift. Requires the piper-tts package (with the onnx package)."""
import argparse
import json
import os
import wave

import numpy as np

# text, piper length_scale (>1 slower), pause after (s), emotion tag
SCRIPT = [
    ("Hold the left lane.", 1.06, 0.50, "command"),
    ("The uplink is almost stable.", 1.08, 0.62, "confident"),
    ("Wait. Something's wrong.", 1.22, 0.42, "concern"),
    ("They're jamming us!", 0.98, 0.55, "alarm"),
    ("Stay close to me. I'll reroute it by hand.", 1.02, 0.45, "resolve"),
    ("This network is not going down tonight.", 1.10, 0.0, "determined"),
]
LEAD, TAIL = 0.45, 0.75
PUNCT = set(".,!?;:…—-\"'()")
MARKS = set("ˈˌ")          # stress marks: belong to the following phoneme
TRAIL = set("ːʲʰ̩͡ ̃".replace(" ", ""))   # length and modifiers: belong to the previous phoneme


def synthesise(voice_path):
    from piper_tts import PiperVoice, SynthesisConfig
    voice = PiperVoice.load(voice_path, include_alignments=True)
    rate = voice.config.sample_rate
    audio = [np.zeros(int(LEAD * rate), np.float32)]
    t = LEAD
    sentences = []
    for text, scale, pause, mood in SCRIPT:
        chunks = list(voice.synthesize(text, SynthesisConfig(length_scale=scale, noise_scale=0.45, noise_w_scale=0.6),
                                       include_alignments=True))
        start = t
        phones = []
        for ch in chunks:
            data = np.asarray(ch.audio_float_array, np.float32)
            if ch.phoneme_alignments is None:
                raise RuntimeError("voice produced no alignments")
            total = sum(int(a.num_samples) for a in ch.phoneme_alignments)
            k = len(data) / max(total, 1)
            pos = 0.0
            for a in ch.phoneme_alignments:
                d = float(a.num_samples) * k
                phones.append((a.phoneme, t + pos / rate, t + (pos + d) / rate))
                pos += d
            audio.append(data)
            t += len(data) / rate
        sentences.append(dict(text=text, mood=mood, start=round(start, 4), end=round(t, 4), phones=phones))
        if pause:
            audio.append(np.zeros(int(pause * rate), np.float32))
            t += int(pause * rate) / rate
    audio.append(np.zeros(int(TAIL * rate), np.float32))
    y = np.concatenate(audio)
    y = y / max(1e-6, np.abs(y).max()) * 0.89
    return y, rate, sentences


def words_of(text):
    out = []
    for raw in text.split():
        w = raw.strip("".join(PUNCT - {"'"}))
        if w:
            out.append(w)
    return out


def group_words(sentence):
    """Split the phoneme stream at spaces / punctuation and attach modifiers to their phoneme."""
    groups, cur, pending = [], [], None
    for p, a, b in sentence["phones"]:
        if p in ("^", "$") or p == " " or p in PUNCT:
            if cur:
                groups.append(cur)
                cur = []
            pending = None
            continue
        if p in MARKS:
            pending = a if pending is None else pending
            continue
        if p in TRAIL and cur:
            cur[-1][2] = b
            cur[-1][0] += p
            continue
        cur.append([p, pending if pending is not None else a, b])
        pending = None
    if cur:
        groups.append(cur)
    return groups


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", required=True)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "audio"))
    args = ap.parse_args()
    y, rate, sentences = synthesise(args.voice)
    os.makedirs(args.out, exist_ok=True)
    pcm = (np.clip(y, -1, 1) * 32767).astype("<i2")
    with wave.open(os.path.join(args.out, "dialogue.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())
    with open(os.path.join(args.out, "dialogue.txt"), "w") as f:
        f.write(" ".join(s[0] for s in SCRIPT) + "\n")
    out_sentences = []
    for s in sentences:
        groups = group_words(s)
        text_words = words_of(s["text"])
        words = []
        if len(groups) == len(text_words):
            pairs = zip(text_words, groups)
        else:
            # espeak merged or split words: share the groups proportionally
            pairs = []
            n, m = len(text_words), len(groups)
            for i, word in enumerate(text_words):
                a, b = i * m // n, max(i * m // n + 1, (i + 1) * m // n)
                pairs.append((word, [ph for g in groups[a:b] for ph in g]))
        for word, g in pairs:
            if not g:
                continue
            words.append(dict(word=word, start=round(g[0][1], 4), end=round(g[-1][2], 4),
                              phonemes=[dict(p=p, start=round(a, 4), end=round(b, 4)) for p, a, b in g]))
        out_sentences.append(dict(text=s["text"], mood=s["mood"], start=s["start"], end=s["end"], words=words))
    hop = rate // 100
    env = [float(np.sqrt(np.mean(y[i:i + hop] ** 2))) for i in range(0, len(y), hop)]
    peak = max(env) or 1.0
    doc = dict(audio="dialogue.wav", sample_rate=rate, duration=round(len(y) / rate, 4),
               voice=os.path.basename(args.voice), method="per-phoneme durations reported by the Piper model",
               sentences=out_sentences, envelope_rate=100, envelope=[round(v / peak, 3) for v in env])
    with open(os.path.join(args.out, "dialogue_alignment.json"), "w") as f:
        json.dump(doc, f, indent=1, ensure_ascii=False)
    print("duration %.2f s" % doc["duration"])
    for s in out_sentences:
        print("  %.2f-%.2f %-10s %s" % (s["start"], s["end"], s["mood"],
                                       " | ".join("%s:%s" % (w["word"], "".join(p["p"] for p in w["phonemes"]))
                                                  for w in s["words"])))


if __name__ == "__main__":
    main()
