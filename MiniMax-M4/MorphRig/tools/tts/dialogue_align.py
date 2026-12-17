"""Alignment helpers for the MorphRig dialogue asset (numpy only, no ASR/neural nets).

Everything here derives timings from the synthesised waveform itself:

  * WAV I/O for 16-bit PCM mono audio.
  * MFCC front-end: pre-emphasis -> Hamming frames -> log-mel filterbank -> DCT-II.
  * Dynamic time warping (banded, steps (1,1)/(0,1)/(1,0)) used to map the
    boundaries of an isolated-word reference signal onto the delivered audio.
  * RMS energy envelope, valley detection and boundary snapping.
  * An independent template-matching re-localisation used only to verify the
    DTW result.

No speech recogniser, no neural model: only numpy.
"""

import wave

import numpy as np

SR = 22050
FRAME_LEN = 512          # 23.2 ms at 22 050 Hz
HOP = 220                # 10 ms
N_MELS = 26
N_MFCC = 13
PRE_EMPH = 0.97


# --------------------------------------------------------------------------- io
def read_wav(path):
    """Read a 16-bit PCM WAV file -> float32 mono samples in [-1, 1]."""
    with wave.open(str(path), "rb") as w:
        n_ch, sw, sr, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    if sw != 2:
        raise ValueError("expected 16-bit PCM, got %d-bit" % (sw * 8))
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if n_ch > 1:
        x = x.reshape(-1, n_ch).mean(axis=1)
    return x, sr


def write_wav(path, x, sr=SR):
    """Write float samples as 16-bit PCM mono WAV."""
    x = np.clip(np.asarray(x, dtype=np.float32), -1.0, 1.0)
    pcm = (x * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


# ------------------------------------------------------------------- front-end
def _frame(x, frame_len=FRAME_LEN, hop=HOP):
    if len(x) < frame_len:
        x = np.pad(x, (0, frame_len - len(x)))
    n = 1 + (len(x) - frame_len) // hop
    idx = np.arange(frame_len)[None, :] + hop * np.arange(n)[:, None]
    return x[idx]


def _hz_to_mel(f):
    return 2595.0 * np.log10(1.0 + f / 700.0)


def _mel_to_hz(m):
    return 700.0 * (10.0 ** (m / 2595.0) - 1.0)


def _mel_filterbank(sr=SR, n_fft=FRAME_LEN, n_mels=N_MELS, fmin=50.0, fmax=None):
    fmax = fmax if fmax is not None else sr / 2.0
    mels = np.linspace(_hz_to_mel(fmin), _hz_to_mel(fmax), n_mels + 2)
    freqs = _mel_to_hz(mels)
    bins = np.floor((n_fft + 1) * freqs / sr).astype(int)
    bins = np.clip(bins, 0, n_fft // 2)
    fb = np.zeros((n_mels, n_fft // 2 + 1), dtype=np.float32)
    for m in range(n_mels):
        l, c, r = bins[m], bins[m + 1], bins[m + 2]
        if c <= l:
            c = min(l + 1, n_fft // 2)
        if r <= c:
            r = min(c + 1, n_fft // 2)
        if c > l:
            fb[m, l:c] = (np.arange(l, c) - l) / float(c - l)
        if r > c:
            fb[m, c:r] = (r - np.arange(c, r)) / float(r - c)
    return fb


_DCT = None


def _dct_matrix(n_mfcc=N_MFCC, n_mels=N_MELS):
    global _DCT
    if _DCT is None or _DCT.shape != (n_mfcc, n_mels):
        n = np.arange(n_mels)
        k = np.arange(n_mfcc)[:, None]
        d = np.cos(np.pi / float(n_mels) * (n + 0.5) * k)
        d[0] *= np.sqrt(1.0 / n_mels)
        d[1:] *= np.sqrt(2.0 / n_mels)
        _DCT = d.astype(np.float32)
    return _DCT


def mfcc(x, sr=SR):
    """Return (n_frames, N_MFCC) MFCC matrix and the frame centre times."""
    x = np.asarray(x, dtype=np.float32)
    x = np.append(x[0], x[1:] - PRE_EMPH * x[:-1])
    frames = _frame(x) * np.hamming(FRAME_LEN).astype(np.float32)
    spec = np.abs(np.fft.rfft(frames, axis=1)) ** 2
    fb = _mel_filterbank(sr=sr)
    mel = spec @ fb.T
    logmel = np.log(mel + 1e-10)
    out = logmel @ _dct_matrix().T
    times = (np.arange(len(out)) * HOP + FRAME_LEN / 2.0) / sr
    return out.astype(np.float32), times


def cmvn(mfccs, energy=None):
    """Cepstral mean/variance normalisation computed on voiced frames only."""
    if energy is None:
        energy = mfccs[:, 1]
    voiced = energy > (energy.min() + 0.25 * (energy.max() - energy.min()))
    ref = mfccs[voiced] if voiced.any() else mfccs
    mu = ref.mean(axis=0)
    sd = ref.std(axis=0)
    sd[sd < 1e-5] = 1e-5
    return (mfccs - mu) / sd


def rms_envelope(x, frame_len=FRAME_LEN, hop=HOP, sr=SR):
    frames = _frame(np.asarray(x, dtype=np.float32), frame_len, hop)
    rms = np.sqrt((frames ** 2).mean(axis=1) + 1e-12)
    times = (np.arange(len(rms)) * hop + frame_len / 2.0) / sr
    return rms.astype(np.float32), times


# ------------------------------------------------------------------------- dtw
def dtw(cost, band_ratio=0.25):
    """Banded DTW with steps (1,1), (0,1), (1,0). Returns the optimal path."""
    n, m = cost.shape
    inf = np.float32(1e30)
    dp = np.full((n, m), inf, dtype=np.float32)
    dp[0, 0] = cost[0, 0]
    band = max(40, int(band_ratio * max(n, m)))
    for i in range(n):
        j0 = max(0, int(i * m / n) - band)
        j1 = min(m - 1, int(i * m / n) + band)
        for j in range(j0, j1 + 1):
            if i == 0 and j == 0:
                continue
            best = inf
            if j > 0:
                best = min(best, dp[i, j - 1])        # horizontal (0, 1)
            if i > 0:
                best = min(best, dp[i - 1, j])        # vertical   (1, 0)
                if j > 0:
                    best = min(best, dp[i - 1, j - 1])  # diagonal  (1, 1)
            dp[i, j] = cost[i, j] + best
    # backtrack
    i, j = n - 1, m - 1
    path = [(i, j)]
    while i > 0 or j > 0:
        cands = []
        if j > 0:
            cands.append((dp[i, j - 1], i, j - 1))
        if i > 0:
            cands.append((dp[i - 1, j], i - 1, j))
            if j > 0:
                cands.append((dp[i - 1, j - 1], i - 1, j - 1))
        cands = [c for c in cands if c[0] < inf]
        if not cands:
            break
        cands.sort(key=lambda c: c[0])
        _, i, j = cands[0]
        path.append((i, j))
    path.reverse()
    return path


def path_to_frame_map(path, n_ref):
    """Map every reference frame to the min/max full-audio frame it aligns to."""
    big = np.iinfo(np.int64).max
    lo = np.full(n_ref, big, dtype=np.int64)
    hi = np.full(n_ref, -1, dtype=np.int64)
    for i, j in path:
        if i < 0 or i >= n_ref:
            continue
        lo[i] = min(lo[i], j)
        hi[i] = max(hi[i], j)
    last_lo, last_hi = 0, 0
    for i in range(n_ref):
        if lo[i] == big:
            lo[i], hi[i] = last_lo, last_hi
        else:
            last_lo, last_hi = lo[i], hi[i]
    return lo, hi


# ------------------------------------------------------------------- refining
def local_minima(rms):
    """Indices where the RMS envelope has a local minimum."""
    out = []
    for i in range(1, len(rms) - 1):
        if rms[i] <= rms[i - 1] and rms[i] <= rms[i + 1]:
            out.append(i)
    return np.array(out, dtype=int)


def snap_to_dip(t_target, rms, times, max_shift=0.050, min_depth_db=6.0):
    """Snap a boundary to the nearest pronounced energy dip.

    A dip qualifies when it sits at least min_depth_db below the mean level of
    its surroundings, which prevents a boundary from being dragged into the
    middle of a vowel.  Returns (snapped_time, accepted_flag).
    """
    if len(rms) == 0:
        return t_target, False
    half = int(round(0.060 * SR / HOP))
    i0 = int(np.searchsorted(times, t_target - max_shift))
    i1 = int(np.searchsorted(times, t_target + max_shift))
    i0 = max(1, min(i0, len(rms) - 2))
    i1 = max(i0 + 1, min(i1, len(rms) - 2))
    best = None
    for i in range(i0, i1 + 1):
        if not (rms[i] <= rms[i - 1] and rms[i] <= rms[i + 1]):
            continue
        around = np.concatenate((rms[max(0, i - half):i], rms[i + 1:i + half + 1]))
        if around.size == 0:
            continue
        depth_db = 20.0 * np.log10(max(rms[i], 1e-9) / max(around.mean(), 1e-9))
        if depth_db >= min_depth_db:
            d = abs(times[i] - t_target)
            if best is None or d < best[0]:
                best = (d, times[i])
    if best is None:
        return t_target, False
    return float(best[1]), True


def silence_runs(rms, times, sr=SR, thresh_rel=0.02, min_len=0.12):
    """Contiguous low-energy regions, as (start_s, end_s) tuples."""
    if len(rms) == 0:
        return []
    peak = float(rms.max())
    thr = peak * thresh_rel
    quiet = rms < thr
    runs = []
    i = 0
    while i < len(quiet):
        if quiet[i]:
            j = i
            while j < len(quiet) and quiet[j]:
                j += 1
            if (times[min(j, len(times) - 1)] - times[i]) >= min_len:
                runs.append((float(times[i]), float(times[min(j, len(times) - 1)])))
            i = j
        else:
            i += 1
    return runs


def cmvn_params(mfccs, energy=None):
    """Cepstral mean/variance statistics over the voiced frames."""
    if energy is None:
        energy = mfccs[:, 1]
    voiced = energy > (energy.min() + 0.25 * (energy.max() - energy.min()))
    ref = mfccs[voiced] if voiced.any() else mfccs
    mu = ref.mean(axis=0)
    sd = ref.std(axis=0)
    sd[sd < 1e-5] = 1e-5
    return mu, sd


def apply_cmvn(mfccs, mu, sd):
    return (mfccs - mu) / sd


def local_align(template, full_mfccs, full_times, lo_t, hi_t, band_ratio=0.4):
    """Align one word template inside a window of the delivered audio.

    Returns (start_s, end_s) of the target frames the template covers, or
    None when the window is too small.  The local time warp absorbs the
    duration difference between a word rendered in isolation and the same
    word spoken in context.
    """
    i0 = max(0, int(np.searchsorted(full_times, lo_t)))
    i1 = min(len(full_mfccs), int(np.searchsorted(full_times, hi_t)))
    if i1 - i0 < 4 or template.shape[0] < 4:
        return None
    seg = full_mfccs[i0:i1, 1:]
    tm = template[:, 1:]
    cost2 = ((tm ** 2).sum(1)[:, None] + (seg ** 2).sum(1)[None, :]
             - 2.0 * (tm @ seg.T))
    cost = np.sqrt(np.maximum(cost2, 0.0)).astype(np.float32)
    path = dtw(cost, band_ratio)
    js = [j for _i, j in path]
    if not js:
        return None
    return float(full_times[i0 + min(js)]), float(full_times[i0 + max(js)])


def template_score(template, full_mfccs, full_times, time_s, scales=None):
    """Best template match score over a set of scales at one fixed start time."""
    if template.shape[0] < 2:
        return 0.0
    if scales is None:
        scales = (0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3)
    tn = template - template.mean(axis=0)
    tn /= (np.linalg.norm(tn, axis=1, keepdims=True) + 1e-9)
    f = full_mfccs - full_mfccs.mean(axis=0)
    f /= (np.linalg.norm(f, axis=1, keepdims=True) + 1e-9)
    n_t, n_f = tn.shape[0], f.shape[0]
    start = int(np.searchsorted(full_times, time_s))
    best = -2.0
    for scale in scales:
        span = int(round(n_t * scale))
        end = start + span
        if end > n_f:
            continue
        k = min(span, n_t)
        score = float(np.sum(tn[:k] * f[start:start + k]) / n_t)
        score -= 0.20 * abs(scale - 1.0)
        best = max(best, score)
    return best


def template_match(template, full_mfccs, full_times, lo_t, hi_t,
                      scales=(0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1)):
    """Best (start_time, scale, score) for a word template inside a time window.

    Cosine similarity between the mean-normalised MFCC frames of the isolated
    word and the delivered audio; the scale compensates for the fact that a
    word rendered in isolation is longer than the same word in context.
    """
    if template.shape[0] < 2:
        return float(lo_t), 1.0, 0.0
    t = template - template.mean(axis=0)
    t /= (np.linalg.norm(t, axis=1, keepdims=True) + 1e-9)
    f = full_mfccs - full_mfccs.mean(axis=0)
    f /= (np.linalg.norm(f, axis=1, keepdims=True) + 1e-9)
    n_t, n_f = t.shape[0], f.shape[0]
    c0 = max(0, int(np.searchsorted(full_times, lo_t)))
    c1 = max(c0 + 1, min(int(np.searchsorted(full_times, hi_t)), n_f))
    best = (float(lo_t), 1.0, -2.0)
    for start in range(c0, c1):
        for scale in scales:
            span = int(round(n_t * scale))
            end = start + span
            if end > n_f:
                continue
            k = min(span, n_t)
            score = float(np.sum(t[:k] * f[start:start + k]) / n_t)
            score -= 0.20 * abs(scale - 1.0)
            if score > best[2]:
                best = (float(full_times[start]), scale, score)
    return best


def relocalise(template, full_mfccs, full_times, centre, radius=0.150):
    """Independent re-localisation of a word template inside the full audio.

    Uses cosine similarity between the (mean-normalised) MFCC frames of the
    isolated word and the delivered audio, searching a window around centre
    and a small range of length ratios.  Purely a verification aid.
    """
    if template.shape[0] < 2:
        return float(centre), 0.0
    t = template - template.mean(axis=0)
    t /= (np.linalg.norm(t, axis=1, keepdims=True) + 1e-9)
    f = full_mfccs - full_mfccs.mean(axis=0)
    f /= (np.linalg.norm(f, axis=1, keepdims=True) + 1e-9)
    n_t, n_f = t.shape[0], f.shape[0]
    c0 = int(np.searchsorted(full_times, centre - radius))
    c1 = int(np.searchsorted(full_times, centre + radius))
    c0 = max(0, min(c0, n_f - 1))
    c1 = max(c0 + 1, min(c1, n_f - 1))
    best_score, best_t = -2.0, float(centre)
    for start in range(c0, c1 + 1):
        for scale in (0.85, 0.92, 1.0, 1.08, 1.15):
            span = int(round(n_t * scale))
            end = start + span
            if end > n_f:
                continue
            seg = f[start:end]
            k = min(len(seg), n_t)
            score = float(np.sum(t[:k] * seg[:k]) / n_t)
            if score > best_score:
                best_score = score
                best_t = float(full_times[start])
    return best_t, best_score
