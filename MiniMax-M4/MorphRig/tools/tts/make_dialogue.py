#!/usr/bin/env python3
"""make_dialogue.py - build the MorphRig Operative dialogue asset from scratch.

WHAT IT DOWNLOADS (everything stays inside MorphRig/tools/tts/_vendor/)
  1. Piper TTS 2023.11.14-2, prebuilt linux x86_64 binary (engine licence: MIT).
     URL    : https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_linux_x86_64.tar.gz
     sha256 : a50cb45f355b7af1f6d758c1b360717877ba0a398cc8cbe6d2a7a3a26e225992
     The tarball also ships the espeak-ng 1.52.0.1 CLI and espeak-ng-data, i.e.
     the very phonemiser Piper uses internally.
  2. Voice en_US-ljspeech-medium (LJ Speech dataset, public domain).
     URL    : https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/ljspeech/medium/en_US-ljspeech-medium.onnx
     sha256 : 6f52a751e2349abe7a76735eb09dc1875298c77ea2342ffd2fef79ff81b87f22
     plus en_US-ljspeech-medium.onnx.json (sha256 141d612cc0a95ed7efc1ca936b845c2364967f2e9217c5dbfcf69fc4d6c65860)
     and MODEL_CARD, both fetched from the same directory.
  Files that already exist are reused; anything missing is downloaded again.

WHAT IT BUILDS
  MorphRig/source/audio/dialogue.wav              22050 Hz, 16-bit PCM, mono
  MorphRig/source/audio/dialogue.txt              transcript, one sentence per line
  MorphRig/source/audio/dialogue_alignment.json   word / phone / pause / emotion timings
  MorphRig/tools/tts/_vendor/work/                intermediate renders (sentence + word)

HOW TO RUN
  cd MorphRig/tools/tts
  python3 make_dialogue.py
  python3 make_dialogue.py --target-duration 14.2 --out-dir ../../source/audio --force

REQUIREMENTS
  python3 with numpy (pip install numpy), plus curl/tar for the one-off download.
  No root rights, no system-wide install, no network access after the download step.
  NOTE: Piper's VITS decoder draws unseeded noise (2023.11.14-2 has no --seed),
  so a re-run is not byte-identical; every timing is re-derived from the freshly
  rendered waveform, so the three deliverables always stay mutually consistent.
"""

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import dialogue_align as da  # noqa: E402

SR = 22050

# --------------------------------------------------------------------- content
# The performed line is fixed; only the prosody parameters below may change.
LINE = [
    ("Operative online.", "calm", 0.42),
    ("I'm holding the east lane.", "calm", 0.46),
    ("Keep the relay dark, and I will stabilize the network before they trace us.", "calm", 0.62),
    ("If the signal drops, fall back to my beacon.", "urgent", 0.40),
    ("Understood?", "urgent", 0.36),
    ("Good.", "urgent", 0.38),
    ("Let's move.", "urgent", 0.00),
]

# length_scale slows the phoneme durations down, pitch_factor > 1 raises the
# pitch (implemented by resampling, since Piper has no pitch control).
EMOTION = {
    "calm": {"length_scale": 1.00, "pitch_factor": 1.00},
    "urgent": {"length_scale": 0.74, "pitch_factor": 1.05},
}

LEAD_IN = 0.08      # silence before the first word
TAIL_OUT = 0.12     # silence after the last word
REF_GAP = 0.04      # silence inserted between the isolated reference words
COMMA_GAP = 0.30     # pause carried over from a comma in the source text
EMOTION_MARK_WORD = "If"

# ---------------------------------------------------------------------- vendor
VENDOR = HERE / "_vendor"
PIPER_DIR = VENDOR / "piper"
PIPER_BIN = PIPER_DIR / "piper"
PIPER_TARBALL = VENDOR / "piper_linux_x86_64.tar.gz"
PIPER_URL = ("https://github.com/rhasspy/piper/releases/download/2023.11.14-2/"
             "piper_linux_x86_64.tar.gz")
PIPER_SHA256 = "a50cb45f355b7af1f6d758c1b360717877ba0a398cc8cbe6d2a7a3a26e225992"

VOICE_DIR = VENDOR / "voices" / "en_US-ljspeech-medium"
VOICE_NAME = "en_US-ljspeech-medium"
VOICE_URL_BASE = ("https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/"
                  "ljspeech/medium")
VOICE_SHA256 = {
    "en_US-ljspeech-medium.onnx":
        "6f52a751e2349abe7a76735eb09dc1875298c77ea2342ffd2fef79ff81b87f22",
    "en_US-ljspeech-medium.onnx.json":
        "141d612cc0a95ed7efc1ca936b845c2364967f2e9217c5dbfcf69fc4d6c65860",
}
VOICE_MODEL = VOICE_DIR / "en_US-ljspeech-medium.onnx"
VOICE_CONFIG = VOICE_DIR / "en_US-ljspeech-medium.onnx.json"
VOICE_MODEL_CARD = VOICE_DIR / "MODEL_CARD"

ENGINE = "piper 2023.11.14-2"
VOICE_LICENSE = ("Public domain - LJ Speech dataset (keithito.com/LJ-Speech-Dataset/); "
                 "voice model card states \"License: public domain\". Piper engine: MIT.")
VOICE_SOURCE_URL = VOICE_URL_BASE + "/en_US-ljspeech-medium.onnx"


def log(msg):
    print("[make_dialogue] %s" % msg, flush=True)


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url, dest, expect_sha=None):
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and expect_sha and sha256_of(dest) == expect_sha:
        log("reusing %s" % dest.name)
        return dest
    log("downloading %s" % url)
    tmp = dest.with_suffix(dest.suffix + ".part")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "morphrig-make-dialogue/1.0"})
        with urllib.request.urlopen(req, timeout=120) as resp, open(tmp, "wb") as out:
            shutil.copyfileobj(resp, out)
    except Exception as exc:                       # pragma: no cover - network fallback
        log("urllib failed (%s), retrying with curl" % exc)
        subprocess.run(["curl", "-sSL", "-o", str(tmp), url], check=True)
    if expect_sha:
        got = sha256_of(tmp)
        if got != expect_sha:
            tmp.unlink(missing_ok=True)
            raise SystemExit("sha256 mismatch for %s: got %s expected %s"
                             % (url, got, expect_sha))
    tmp.replace(dest)
    return dest


def ensure_vendor():
    """Download + unpack everything the pipeline needs (idempotent)."""
    VENDOR.mkdir(parents=True, exist_ok=True)
    if not PIPER_BIN.exists():
        download(PIPER_URL, PIPER_TARBALL, PIPER_SHA256)
        PIPER_DIR.mkdir(parents=True, exist_ok=True)
        subprocess.run(["tar", "xzf", str(PIPER_TARBALL), "-C", str(PIPER_DIR),
                        "--strip-components=1"], check=True)
    for name in ("piper", "piper_phonemize", "espeak-ng"):
        p = PIPER_DIR / name
        if p.exists():
            p.chmod(0o755)
    if not (PIPER_DIR / "espeak-ng-data").is_dir():
        raise SystemExit("espeak-ng-data missing from the Piper tarball")
    if not VOICE_MODEL.exists():
        download(VOICE_URL_BASE + "/en_US-ljspeech-medium.onnx", VOICE_MODEL,
                 VOICE_SHA256["en_US-ljspeech-medium.onnx"])
    if not VOICE_CONFIG.exists():
        download(VOICE_URL_BASE + "/en_US-ljspeech-medium.onnx.json", VOICE_CONFIG,
                 VOICE_SHA256["en_US-ljspeech-medium.onnx.json"])
    for extra in ("MODEL_CARD",):
        target = VOICE_DIR / extra
        if not target.exists():
            download(VOICE_URL_BASE + "/" + extra, target)
    log("vendor ready: %s" % PIPER_BIN)


# ------------------------------------------------------------------- synthesis
def piper_env():
    env = os.environ.copy()
    prev = env.get("LD_LIBRARY_PATH", "")
    env["LD_LIBRARY_PATH"] = str(PIPER_DIR) + ((":" + prev) if prev else "")
    env["ESPEAK_DATA_PATH"] = str(PIPER_DIR / "espeak-ng-data")
    return env


def piper_render(text, length_scale, out_wav):
    """Render one text chunk with Piper; returns the raw float samples."""
    out_wav = Path(out_wav)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    cmd = [str(PIPER_BIN), "-m", str(VOICE_MODEL), "-f", str(out_wav),
           "--sentence_silence", "0", "--length_scale", "%.4f" % length_scale,
           "--espeak_data", str(PIPER_DIR / "espeak-ng-data")]
    proc = subprocess.run(cmd, input=(text + "\n").encode("utf-8"),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          env=piper_env())
    if proc.returncode != 0:
        raise SystemExit("piper failed (%d): %s" % (proc.returncode,
                                                    proc.stderr.decode()[:400]))
    x, sr = da.read_wav(out_wav)
    if sr != SR:
        raise SystemExit("unexpected sample rate %d" % sr)
    return x


def pitch_shift(x, factor):
    """Raise/lower the pitch by resampling (factor > 1 = higher pitch, shorter)."""
    if abs(factor - 1.0) < 1e-6 or len(x) < 4:
        return x
    n_out = int(round(len(x) / factor))
    idx = np.linspace(0.0, len(x) - 1.0, n_out)
    return np.interp(idx, np.arange(len(x)), x).astype(np.float32)


def trim_silence(x, rel_db=-40.0):
    """Drop leading/trailing silence (relative to the peak frame energy)."""
    rms, times = da.rms_envelope(x)
    peak = float(rms.max())
    if peak <= 0:
        return x
    thr = peak * (10.0 ** (rel_db / 20.0))
    voiced = np.where(rms > thr)[0]
    if voiced.size == 0:
        return x
    start = int(voiced[0] * da.HOP)
    end = min(len(x), int(voiced[-1] * da.HOP) + da.FRAME_LEN)
    return x[start:end].copy()


def fade(x, ms=5.0):
    """Short cosine fades so spliced segments do not click."""
    n = int(SR * ms / 1000.0)
    if n <= 0 or len(x) < 2 * n:
        return x
    y = x.copy()
    ramp = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, n)))
    y[:n] *= ramp
    y[-n:] *= ramp[::-1]
    return y


def render_segment(text, length_scale, pitch_factor, out_wav):
    x = piper_render(text, length_scale, out_wav)
    x = pitch_shift(x, pitch_factor)
    x = trim_silence(x)
    x = fade(x)
    x = x.astype(np.float32)
    da.write_wav(out_wav, x)          # keep the processed segment on disk
    return x


def silence(seconds):
    return np.zeros(int(round(seconds * SR)), dtype=np.float32)


# ----------------------------------------------------------------------- words
def split_words(sentence):
    """Surface tokens of a sentence.

    Returns (display, render) pairs: the display form drops trailing
    punctuation, the render form keeps it so that the reference render
    reproduces the same internal pause (a comma) as the delivered audio.
    """
    out = []
    for tok in sentence.split():
        clean = tok.strip(".,!?;:\u2014-")
        clean = clean.strip("\"")
        if clean:
            out.append((clean, tok))
    return out


def phonemize(words):
    """IPA phoneme sequence per word, from Piper's own espeak-ng phonemiser."""
    cmd = [str(PIPER_DIR / "piper_phonemize"), "-l", "en-us",
           "--espeak_data", str(PIPER_DIR / "espeak-ng-data")]
    payload = "\n".join(words) + "\n"
    proc = subprocess.run(cmd, input=payload.encode("utf-8"),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          env=piper_env())
    if proc.returncode != 0:
        raise SystemExit("piper_phonemize failed: %s" % proc.stderr.decode()[:400])
    lines = proc.stdout.decode("utf-8").splitlines()
    if len(lines) != len(words):
        raise SystemExit("piper_phonemize returned %d lines for %d words"
                         % (len(lines), len(words)))
    result = {}
    for line, word in zip(lines, words):
        obj = json.loads(line)
        result[word] = obj.get("phonemes", [])
    return result


STRESS = {"\u02c8", "\u02cc"}          # primary / secondary stress
LENGTH = {"\u02d0"}                     # length mark
PUNCT = set(" .,!?;:'\"-()[]")

VOWELS = set("a\u0254\u0250\u0252\u00e6\u028c\u0259\u0258\u026a\u0268\u0282"
             "\u0283\u0279\u027e\u026f\u0256\u0250\u0288\u0294\u0264\u0269"
             "\u00f8\u0153\u0265\u028a\u028f")
SONORANTS = set("mn\u0299\u00b3\u014b\u0279\u027b\u0288\u0298\u027e\u0294\u027f"
                "\u026f\u028d\u026c\u027d\u02be\u02bf")
FRICATIVES = set("fv\u03b8\u00f0sz\u0283\u0292\u0282\u0295\u00e7x\u0263\u03c7"
                 "\u0281\u0127\u0294")
AFFRICATES = set("\u0288\u0296\u0287\u0299\u02a3\u02a5")
STOPS = set("ptkbdgq\u0294\u0261\u02a0")

PHONE_WEIGHT = {"vowel": 2.0, "sonorant": 1.2, "fricative": 0.9,
                "affricate": 0.6, "stop": 0.5}


def phone_class(ph):
    if ph in VOWELS:
        return "vowel"
    if ph in AFFRICATES:
        return "affricate"
    if ph in FRICATIVES:
        return "fricative"
    if ph in SONORANTS:
        return "sonorant"
    if ph in STOPS:
        return "stop"
    return "other"


def clean_phones(phonemes):
    """Drop stress/length marks and punctuation, keep real segments."""
    return [p for p in phonemes if p not in STRESS and p not in LENGTH and p not in PUNCT]


def interpolate_phones(start_s, end_s, phones):
    """Spread the phone times inside a word using per-class duration weights."""
    if not phones:
        return []
    weights = [PHONE_WEIGHT.get(phone_class(p), 0.5) for p in phones]
    total = sum(weights) or 1.0
    span = max(0.0, end_s - start_s)
    out = []
    acc = 0.0
    for ph, w in zip(phones, weights):
        p_start = start_s + span * acc / total
        acc += w
        p_end = start_s + span * acc / total
        out.append((ph, p_start, p_end))
    return out

# ------------------------------------------------------------------- alignment
def build_reference(sentence_groups, workdir, length_scales, target_speech_s):
    """Render every word in isolation and concatenate them into a reference signal.

    The reference mirrors the pause structure of the delivered audio (lead-in,
    inter-sentence gaps, tail) so that the time warp has a matching silence
    region for every silence region of the target.  A word rendered in
    isolation is systematically longer than the same word spoken in context,
    so the reference length scale is calibrated once against the speech
    duration of the delivered audio.
    """
    def render_pass(scales, suffix):
        chunks = [silence(LEAD_IN)]
        offsets = []
        cursor = len(chunks[0])
        index = 0
        speech = 0.0
        for gi, (words, emotion, gap_after) in enumerate(sentence_groups):
            prev_token = ""
            for wi, (display, token) in enumerate(words):
                out_wav = workdir / ("ref_%02d%s.wav" % (index, suffix))
                x = render_segment(token, scales[emotion],
                                   EMOTION[emotion]["pitch_factor"], out_wav)
                if wi > 0:
                    # a comma in the source produces an audible pause inside
                    # the sentence; the reference has to carry the same pause
                    gap = silence(COMMA_GAP if prev_token.endswith(",") else REF_GAP)
                    chunks.append(gap)
                    cursor += len(gap)
                chunks.append(x)
                offsets.append((cursor, cursor + len(x)))
                cursor += len(x)
                speech += len(x) / float(SR)
                prev_token = token
                index += 1
            if gi < len(sentence_groups) - 1:
                gap = silence(gap_after)
                chunks.append(gap)
                cursor += len(gap)
        chunks.append(silence(TAIL_OUT))
        return np.concatenate(chunks).astype(np.float32), offsets, speech

    _ref, _off, speech = render_pass(length_scales, "_a")
    factor = target_speech_s / speech if speech > 0 else 1.0
    scales = {e: length_scales[e] * factor for e in length_scales}
    log("reference length scale factor %.3f (speech %.3f s -> target %.3f s)"
        % (factor, speech, target_speech_s))
    return render_pass(scales, "")


def align_words(full_x, ref_x, ref_offsets, sent_spans, sentence_words):
    """Map the reference word boundaries onto the delivered audio.

    Stage 1 is a banded dynamic time warp of the whole reference onto the
    whole delivery; stage 2 re-localises every word inside its DTW window and
    its sentence, sequentially and with a duration-scale search, because a
    word rendered in isolation is systematically longer than the same word
    spoken in context.
    """
    full_mfcc, full_times = da.mfcc(full_x)
    ref_mfcc, _ = da.mfcc(ref_x)
    mu, sd = da.cmvn_params(full_mfcc)
    full_mfcc = da.apply_cmvn(full_mfcc, mu, sd)
    ref_mfcc = da.apply_cmvn(ref_mfcc, mu, sd)
    # squared euclidean distance via the gram trick (no 3-D broadcast).
    # c0 (frame energy) is excluded so that silence frames of one signal can
    # match silence frames of the other one cheaply.
    ref_c = ref_mfcc[:, 1:]
    full_c = full_mfcc[:, 1:]
    cost2 = ((ref_c ** 2).sum(1)[:, None] + (full_c ** 2).sum(1)[None, :]
             - 2.0 * (ref_c @ full_c.T))
    cost = np.sqrt(np.maximum(cost2, 0.0)).astype(np.float32)
    log("DTW cost matrix %dx%d" % cost.shape)
    path = da.dtw(cost)
    lo, hi = da.path_to_frame_map(path, len(ref_mfcc))

    raw_starts, raw_ends = [], []
    for (s0, s1) in ref_offsets:
        f0 = int(min(len(lo) - 1, s0 // da.HOP))
        f1 = int(min(len(hi) - 1, (s1 - 1) // da.HOP))
        raw_starts.append(float(full_times[lo[f0]]))
        raw_ends.append(float(full_times[hi[f1]]))

    # The DTW onsets are the boundary estimates; they are refined against
    # the energy envelope in refine_with_energy().  The assembly knows where
    # every sentence sits in the delivery, so an onset that fell outside its
    # sentence (e.g. inside the pause in front of it) is clamped back.
    for s_idx, (first, last) in enumerate(sentence_words):
        s_start, s_end = sent_spans[s_idx]
        for i in range(first, last + 1):
            raw_starts[i] = min(max(raw_starts[i], s_start), max(s_start, s_end - 0.02))
            raw_ends[i] = min(max(raw_ends[i], raw_starts[i]), s_end)
    cand_starts = list(raw_starts)
    cand_ends = list(raw_ends)
    return raw_starts, raw_ends, cand_starts, cand_ends, full_mfcc, full_times


def refine_with_energy(dtw_starts, rms, rms_times, rel_db=-35.0):
    """Turn the DTW onsets into acoustic word boundaries.

    A word starts at the first voiced frame at or after its DTW onset and ends
    at the end of the voiced run it belongs to, clipped to the onset of the
    next word: a word that runs into its neighbour stays contiguous, while a
    real pause closes the word before the pause starts.
    """
    n = len(dtw_starts)
    thr = float(rms.max()) * (10.0 ** (rel_db / 20.0))
    voiced = rms > thr
    run_end = np.arange(len(rms), dtype=int)
    idx = np.where(voiced)[0]
    if len(idx):
        breaks = np.where(np.diff(idx) > 1)[0]
        for group in np.split(idx, breaks + 1):
            run_end[group[0]:group[-1] + 1] = group[-1]
    starts = []
    onsets = []
    for k in range(n):
        i = int(np.searchsorted(rms_times, dtw_starts[k]))
        i = min(max(i, 0), len(rms) - 1)
        j = i
        limit = min(len(rms), i + 12)          # up to ~120 ms of search
        while j < limit and not voiced[j]:
            j += 1
        if j < len(rms) and voiced[j]:
            onsets.append(j)
            starts.append(float(rms_times[j]))
        else:
            onsets.append(i)
            starts.append(float(dtw_starts[k]))
    ends = []
    frame_s = da.HOP / float(SR)
    for k in range(n):
        f = onsets[k]
        e = float(rms_times[run_end[f]]) if voiced[f] else float(starts[k])
        if k + 1 < n:
            e = min(e, starts[k + 1] - frame_s)
        ends.append(e)
    # no word may be shorter than MIN_WORD_S; a too short word pushes the
    # following one forward instead of collapsing.
    min_word = 0.04
    for k in range(n):
        if ends[k] < starts[k]:
            ends[k] = starts[k]
        if ends[k] - starts[k] < min_word:
            ends[k] = starts[k] + min_word
            if k + 1 < n and starts[k + 1] < ends[k]:
                shift = ends[k] - starts[k + 1]
                starts[k + 1] += shift
                ends[k + 1] += shift
    return starts, ends


def energy_rise_check(starts, rms, rms_times, window=0.050, min_db=6.0):
    """Check every word onset against a nearby energy rise (articulatory event)."""
    devs = []
    hits = 0
    for t in starts:
        i0 = max(1, int(np.searchsorted(rms_times, t - window)))
        i1 = min(len(rms) - 1, int(np.searchsorted(rms_times, t + window)))
        best = None
        for i in range(i0, i1 + 1):
            if rms[i] >= rms[i - 1] * (10.0 ** (min_db / 20.0)):
                if best is None or abs(rms_times[i] - t) < abs(rms_times[best] - t):
                    best = i
        if best is None:
            devs.append(float("nan"))
        else:
            devs.append(abs(float(rms_times[best]) - t))
            hits += 1
    return devs, hits


def verify(words, sentences, duration, pauses=None, rms=None, rms_times=None):
    """Sanity checks on the produced alignment."""
    problems = []
    pauses = pauses or []
    for w in words:
        if not (0.0 <= w["start_s"] <= w["end_s"] <= duration + 1e-6):
            problems.append("word %s outside the audio" % w["word"])
    for a, b in zip(words, words[1:]):
        if b["start_s"] < a["start_s"] - 1e-9:
            problems.append("non monotonic start at %s" % b["word"])
        if b["end_s"] < a["end_s"] - 1e-9:
            problems.append("non monotonic end at %s" % b["word"])
    sent_of = {}
    for s in sentences:
        for i in range(s["word_start"], s["word_end"] + 1):
            sent_of[i] = s["index"]
    gaps = []
    for i in range(len(words) - 1):
        gap = words[i + 1]["start_s"] - words[i]["end_s"]
        if sent_of.get(i) == sent_of.get(i + 1):
            gaps.append((i, words[i]["word"], words[i + 1]["word"], gap))
    max_gap = max((g for _, _, _, g in gaps), default=0.0)
    max_plain_gap = 0.0
    thr = float(rms.max()) * (10.0 ** (-35.0 / 20.0)) if rms is not None else None
    # a gap is acceptable when it is short or when the audio inside it is
    # really silent (a pause); anything else is a broken boundary
    for i, a, b, gap in gaps:
        if gap <= 0.060:
            continue
        quiet = 0.0
        if rms is not None and rms_times is not None:
            f0 = int(np.searchsorted(rms_times, words[i]["end_s"]))
            f1 = int(np.searchsorted(rms_times, words[i + 1]["start_s"]))
            if f1 > f0:
                quiet = float(np.mean(rms[f0:f1] <= thr))
        if quiet < 0.5:
            problems.append("intra-sentence gap %s->%s of %.3f s is only %.0f%% silent"
                            % (a, b, gap, 100.0 * quiet))
        else:
            max_plain_gap = max(max_plain_gap, gap)
    return problems, max_gap, gaps, max_plain_gap


# ------------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--target-duration", type=float, default=14.2,
                    help="target length of dialogue.wav in seconds")
    ap.add_argument("--out-dir", default=str(HERE.parent.parent / "source" / "audio"))
    ap.add_argument("--force", action="store_true", help="re-render everything")
    args = ap.parse_args()

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    workdir = VENDOR / "work"
    if args.force and workdir.exists():
        for f in workdir.iterdir():
            f.unlink()
    workdir.mkdir(parents=True, exist_ok=True)

    ensure_vendor()
    t0 = time.time()

    # ---- word inventory -----------------------------------------------------
    word_specs = []          # (display word, emotion, render token)
    sentence_words = []      # (first_word_index, last_word_index)
    sentence_groups = []     # (words, emotion, gap_after) for the reference
    for text, emotion, gap in LINE:
        toks = split_words(text)
        first = len(word_specs)
        for display, token in toks:
            word_specs.append((display, emotion, token))
        sentence_words.append((first, len(word_specs) - 1))
        sentence_groups.append((toks, emotion, gap))
    log("%d words in %d sentences" % (len(word_specs), len(LINE)))

    # ---- prosody calibration ------------------------------------------------
    gaps = [g for _t, _e, g in LINE]
    fixed = LEAD_IN + TAIL_OUT + sum(gaps)
    g = 1.0
    best = None
    hist = []
    for it in range(8):
        ls = {e: EMOTION[e]["length_scale"] * g for e in EMOTION}
        segs = []
        for i, (text, emotion, _gap) in enumerate(LINE):
            segs.append(render_segment(text, ls[emotion],
                                       EMOTION[emotion]["pitch_factor"],
                                       workdir / ("sent_%02d.wav" % i)))
        speech = sum(len(s) for s in segs) / float(SR)
        total = fixed + speech
        err = abs(total - args.target_duration)
        log("iter %d: g=%.4f speech=%.3f s total=%.3f s" % (it, g, speech, total))
        if best is None or err < best[0]:
            best = (err, segs, g, total)
        if err < 0.05:
            break
        hist.append((g, speech))
        if len(hist) >= 2 and abs(hist[-1][0] - hist[-2][0]) > 1e-6:
            (g1, s1), (g2, s2) = hist[-2], hist[-1]
            slope = (s2 - s1) / (g2 - g1)
            offset = s1 - slope * g1
            if slope > 0:
                g = (args.target_duration - fixed - offset) / slope
                g = min(max(g, 0.5), 2.0)
        else:
            g *= (args.target_duration - fixed) / speech
    segments = best[1]
    g = best[2]
    length_scales = {e: EMOTION[e]["length_scale"] * g for e in EMOTION}
    log("final length_scale: %s" % {k: round(v, 4) for k, v in length_scales.items()})

    # ---- assemble the deliverable ------------------------------------------
    parts = [silence(LEAD_IN)]
    sent_spans = []
    cursor = LEAD_IN
    for i, seg in enumerate(segments):
        parts.append(seg)
        sent_spans.append((cursor, cursor + len(seg) / float(SR)))
        cursor += len(seg) / float(SR)
        if i < len(gaps) and gaps[i] > 0:
            parts.append(silence(gaps[i]))
            cursor += gaps[i]
    parts.append(silence(TAIL_OUT))
    audio = np.concatenate(parts).astype(np.float32)
    # normalise to -1 dBFS so that no sample clips in the 16-bit conversion
    peak = float(np.abs(audio).max())
    if peak > 0:
        audio = (audio * ((10.0 ** (-1.0 / 20.0)) / peak)).astype(np.float32)
    wav_path = out_dir / "dialogue.wav"
    da.write_wav(wav_path, audio)
    duration = len(audio) / float(SR)
    log("wrote %s (%.3f s)" % (wav_path, duration))

    # ---- transcript ---------------------------------------------------------
    txt_path = out_dir / "dialogue.txt"
    txt_path.write_text("\n".join(t for t, _e, _g in LINE) + "\n", encoding="utf-8")
    log("wrote %s" % txt_path)

    # ---- alignment ----------------------------------------------------------
    target_speech = sum(len(s) for s in segments) / float(SR)
    ref_x, ref_offsets, _ref_speech = build_reference(sentence_groups, workdir,
                                                 length_scales, target_speech)
    (raw_starts, raw_ends, cand_starts, cand_ends,
     full_mfcc, full_times) = align_words(audio, ref_x, ref_offsets,
                                          sent_spans, sentence_words)
    rms, rms_times = da.rms_envelope(audio)
    starts, ends = refine_with_energy(cand_starts, rms, rms_times)

    # ---- phonemes -----------------------------------------------------------
    phone_map = phonemize([w for w, _e, _t in word_specs])
    log("phonemised %d words" % len(phone_map))

    # ---- assemble the JSON --------------------------------------------------
    words_json = []
    phones_json = []
    for i, (word, emotion, _token) in enumerate(word_specs):
        phs = clean_phones(phone_map.get(word, []))
        rs = round(starts[i], 3)
        re = round(ends[i], 3)
        words_json.append({
            "index": i,
            "word": word,
            "start_s": rs,
            "end_s": re,
            "phonemes": phs,
            "emotion": emotion,
        })
        for ph, p0, p1 in interpolate_phones(rs, re, phs):
            phones_json.append({
                "word_index": i,
                "phone": ph,
                "start_s": round(p0, 3),
                "end_s": round(p1, 3),
            })

    sentences_json = []
    for idx, (text, emotion, _gap) in enumerate(LINE):
        f, l = sentence_words[idx]
        sentences_json.append({
            "index": idx,
            "text": text,
            "start_s": round(starts[f], 3),
            "end_s": round(ends[l], 3),
            "emotion": emotion,
            "word_start": f,
            "word_end": l,
        })

    # the pause detection uses the same relative threshold as the voicing
    # test, so a gap between two words is always covered by a detected pause
    silence_runs = da.silence_runs(rms, rms_times, thresh_rel=10.0 ** (-35.0 / 20.0),
                                  min_len=0.06)
    pauses_json = [{"start_s": round(a, 3), "end_s": round(b, 3)}
                   for a, b in silence_runs]

    if_index = next(i for i, (w, _e, _t) in enumerate(word_specs)
                    if w == EMOTION_MARK_WORD)
    shift = starts[if_index]
    emotion_marks = [
        {"label": "calm", "start_s": 0.0, "end_s": round(shift, 3)},
        {"label": "urgent", "start_s": round(shift, 3), "end_s": round(duration, 3)},
    ]

    method = (
        "Timings are derived from the synthesised waveform itself; no ASR and no "
        "neural model is involved. Each of the %d words was rendered in isolation "
        "with the same length_scale and pitch treatment as its sentence group. The "
        "isolated renders were concatenated into a reference signal that mirrors "
        "the pause structure of the delivered audio (lead-in, %d ms between words, "
        "the comma pause of the source text, the inter-sentence gaps, tail), and "
        "the reference length scale was calibrated once so that the reference "
        "speech duration matches the speech duration of the delivered audio "
        "(a word rendered in isolation is longer than the same word in context). "
        "13-coefficient MFCCs (23.2 ms frames, 10 ms hop, 26 log-mel bands, "
        "pre-emphasis 0.97, cepstral mean/variance normalisation over voiced "
        "frames, frame energy excluded from the distance) were computed for the "
        "reference and for the delivered audio, and a banded dynamic time warp "
        "(steps (1,1)/(0,1)/(1,0), band 25%%) mapped the reference frame "
        "boundaries onto the delivered audio. Each word onset was then refined "
        "against the RMS energy envelope: it is placed on the first voiced frame "
        "at or after the warped onset, and a word ends on the last voiced frame "
        "before the next word starts, so words that run together stay contiguous "
        "while a real pause opens a gap (35 dB relative voicing threshold, "
        "23.2 ms analysis resolution). Pauses are the silent runs of the same "
        "energy envelope. Phone times inside a word are interpolated "
        "proportionally to per-phoneme class duration weights (vowel 2.0, "
        "sonorant 1.2, fricative 0.9, affricate 0.6, stop 0.5); stress marks and "
        "the length mark are dropped from the phone list."
    ) % (len(word_specs), int(REF_GAP * 1000))

    # ---- verification metrics (also stored in the JSON) -------------------
    problems, max_gap, gaps_detail, max_plain_gap = verify(
        words_json, sentences_json, duration, pauses_json, rms, rms_times)
    onset_dev = np.array([abs(starts[i] - raw_starts[i]) for i in range(len(starts))])
    rise_dev, rise_hits = energy_rise_check(starts, rms, rms_times)
    rise_dev = np.array([d for d in rise_dev if np.isfinite(d)])
    inside = sum(1 for w in words_json
                 if 0.0 <= w["start_s"] <= w["end_s"] <= duration + 1e-6)
    verification = {
        "duration_s": round(duration, 3),
        "sentences": len(LINE),
        "words": len(word_specs),
        "words_aligned": len(words_json),
        "words_inside_audio": inside,
        "phones": len(phones_json),
        "pauses": len(pauses_json),
        "max_intra_sentence_gap_s": round(max_gap, 3),
        "max_non_pause_intra_sentence_gap_s": round(max_plain_gap, 3),
        "dtw_to_acoustic_onset_dev_mean_s": round(float(onset_dev.mean()), 4),
        "dtw_to_acoustic_onset_dev_max_s": round(float(onset_dev.max()), 4),
        "onset_vs_energy_rise_mean_s": round(float(rise_dev.mean()), 4)
            if rise_dev.size else None,
        "onset_vs_energy_rise_max_s": round(float(rise_dev.max()), 4)
            if rise_dev.size else None,
        "onsets_matching_energy_rise": rise_hits,
        "problems": problems,
    }

    data = {
        "schema": "morphrig.dialogue/1",
        "audio": "source/audio/dialogue.wav",
        "sample_rate": SR,
        "channels": 1,
        "duration_s": round(duration, 3),
        "text": " ".join(t for t, _e, _g in LINE),
        "sentences": sentences_json,
        "words": words_json,
        "phones": phones_json,
        "pauses": pauses_json,
        "emotion_marks": emotion_marks,
        "method": method,
        "verification": verification,
        "tts": {
            "engine": ENGINE,
            "voice": VOICE_NAME,
            "voice_license": VOICE_LICENSE,
            "voice_source_url": VOICE_SOURCE_URL,
        },
    }
    json_path = out_dir / "dialogue_alignment.json"
    json_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    log("wrote %s" % json_path)

    # ---- verification report ------------------------------------------------
    print("")
    print("================ VERIFICATION ================")
    print("duration            : %.3f s (target %.2f s, budget 13.5-15.5 s)"
          % (duration, args.target_duration))
    print("sentences / words   : %d / %d" % (len(LINE), len(word_specs)))
    print("aligned words       : %d / %d (inside audio: %d)"
          % (len(words_json), len(word_specs), inside))
    print("phones              : %d" % len(phones_json))
    print("pauses detected     : %d" % len(pauses_json))
    print("max intra-sentence gap   : %.4f s (of which %.4f s is a detected pause, "
          "limit 0.060 s for a non-pause)" % (max_gap, max_plain_gap))
    print("DTW -> acoustic onset dev : mean %.4f s, max %.4f s"
          % (float(onset_dev.mean()), float(onset_dev.max())))
    print("onset vs energy rise      : mean %.4f s, max %.4f s, %d/%d onsets matched"
          % (float(rise_dev.mean()) if rise_dev.size else 0.0,
             float(rise_dev.max()) if rise_dev.size else 0.0,
             rise_hits, len(starts)))
    print("emotion shift at    : %.3f s (start of \"%s\")" % (shift, EMOTION_MARK_WORD))
    print("problems            : %s" % (problems if problems else "none"))
    print("elapsed             : %.1f s" % (time.time() - t0))
    print("=============================================")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())

