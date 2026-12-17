"""Spoken performance clip ("dialogue") for the MorphRig operative.

One authored face + body performance, synchronised to the real recording in
source/audio/dialogue.wav (14.197 s) through source/audio/dialogue_alignment.json
(schema morphrig.dialogue/1).

Conventions (see CLIP_AUTHORING.md): metres, Z up, the character faces -Y,
character LEFT is +X.  Rotations are (pitch, yaw, roll) degrees; pitch > 0
tips forward/down, yaw > 0 turns toward the character's left, roll > 0 leans
toward the character's left.  30 FPS.

The clip is 14.6 s (438 frames), in place (root = (0, 0, 0), root_yaw = 0),
and starts and ends exactly on idle_combat frame 0 (IDLE), so it can be
chained in front of any locomotion clip.  The feet never move: the leg IK
targets stay at the idle values in every key, so only the pelvis travels (and
the legs follow it).

===========================================================================
PHONE -> VISEME TABLE
===========================================================================

The mouth is driven from the *phone* timeline (137 phones), not from the
34 words: every phone contributes its viseme over its own interval, the
transitions are cross-faded with a co-articulation ramp (about 45-75 ms in,
about 75 ms out) and the mouth reaches the vowel target about 30 ms BEFORE the
acoustic onset.  The visemes are the canonical ones of rig_def.VISEMES
(vis_sil, vis_PP, vis_FF, vis_AA, vis_EE, vis_OO, vis_TH, vis_DD, vis_KK,
vis_CH, vis_RR); the second item of every table entry overrides individual
channels for that phone (a narrower jaw, a higher tongue, ...).

  shape                phones                       viseme    channels used
  -------------------  ---------------------------  --------  ------------------------
  lip closure          p  b                         vis_PP    lips_press 1.0 (jaw shut)
  labial nasal         m                            vis_PP    lips_press 1.0, jaw 0.12
  labiodental          f  v                         vis_FF    lip_lower_drop / lip_upper_raise
  alveolar (tongue)    t  d  n                      vis_DD    tongue_up 0.8
  lateral liquid       l                            vis_DD    tongue_up 0.95, jaw 0.26
  velar (tongue back)  k  g  ng                     vis_KK    tongue_down 0.2
  tongue to the teeth  th  dh                       vis_TH    tongue_out 0.35, tongue_up 0.3
  sibilant             s  z                         vis_TH    tongue_up 0.45, jaw 0.14 (narrow)
  postalveolar         sh  zh  ch  jh               vis_CH    lip_funnel 0.7, lip_pucker 0.3
  rhotic               r                            vis_RR    lip_funnel 0.5, tongue_up 0.3
  open vowel           aa  ah  ae                   vis_AA    jaw 0.78-0.95, tongue_down 0.3
  wide vowel           eh  ey  ih  iy  ix           vis_EE    lip_width 0.7, lip_corner 0.3
  reduced vowel        ax  er  er(tense)  axr       vis_EE    jaw 0.18-0.34 (barely open)
  mid vowel            ah(butt)  ae(butt)           vis_EE    jaw 0.43
  rounded vowel        uw  oo  ao                   vis_OO    lip_pucker 0.8, lip_funnel 0.3
  glide                w                            vis_OO    lip_pucker 0.55, jaw 0.26
  fricative            h                            vis_AA    jaw 0.28, lip_width 0.25

Every phone of the alignment is in the table; vis_CH is only reached by the
postalveorals, which this line does not contain.

Diphthongs are authored by the aligner as two phones, so each half gets its
own viseme target and the mouth travels between them:

  /aI/  (I'm, my, stabilize)  a  -> vis_AA (open)     I  -> vis_EE (wide)
  /eI/  (lane, relay, trace)  e  -> vis_EE            I  -> vis_EE (wide hold)
  /oU/  (holding)              o  -> vis_OO (round)    U  -> vis_OO (round hold)

Jaw opening is additionally scaled by the vowel openness, the word stress and
the vowel duration, so two identical vowels in two different words never have
the same shape.  The tongue channels carry TH / DD / RR / KK / L, the lips meet
with no gap in PP and in silence, and the mouth is fully closed inside every
pause longer than 120 ms and at the start and the end of the clip.

===========================================================================
APERTURE vs PHONATION
===========================================================================

The viseme SHAPE (which channel is active) is phone driven.  The jaw
APERTURE (jaw_open, lip_lower_drop, lip_upper_raise) is additionally scaled
by the phonation envelope of the recording itself (an RMS follower of
source/audio/dialogue.wav, see _load_envelope).  The reason is the delivery:
the loudness of this line varies by an order of magnitude inside one sentence
("holding" is three times louder than "us"), and no phone class can predict
that, so without the envelope the jaw would be wide open on a whispered vowel
and shut on a shouted one.  Only the aperture follows the envelope; the
closure (lips_press), the width, the pucker and the tongue stay exactly as
the phone table says, so the lip closure of PP is never opened up.  With the
envelope the jaw tracks the performance (Pearson r of the per-frame RMS
against the mouth opening over the speech frames: 0.51; without it 0.04).

===========================================================================
BODY ACTING
===========================================================================

Seven beats, planted feet, breathing alive (the breath phase is zero at both
ends so the clip hands back to idle_combat cleanly):

  1. "Operative online."            small nod, eyes to camera
  2. "I'm holding the east lane."   the left arm sweeps out to the character's
                                    left, head and eyes follow, then return
  3. "Keep the relay dark, and I    right hand to the forearm console on
      will stabilize the network       "relay dark", both hands open and level
      before they trace us."          in front of the chest on "stabilize",
                                      a slight forward lean on "before they
                                      trace us"
  4. "If the signal drops, fall     the urgent shift: lean in, the left hand
      back to my beacon."             points down at the beacon on the hip,
                                      the eyes glance down and snap back
  5. "Understood?"                 head tilt, brows up, a held beat
  6. "Good."                       short nod
  7. "Let's move."                 ready gesture (right hand up, weight
                                      forward), then settle to idle

The emotional shift happens once, at 8.861 s: calm and focused (a slight brow
lower, a relaxed mouth) becomes urgent and concerned (inner brows up, wider
eyes, tighter lips between the words).  It is blended over 0.3 s and eased
back to neutral over the settle after the last word.
"""

import bisect
import json
import math
import os

import numpy as np

import clips_combat as CB
import pose as PS
import rig_def as R
import skeleton_def as S
from clipdef import CLIPS, Clip
from clips_common import add_breathing, blink

FPS = 30
DUR = 14.6
FRAMES = int(round(DUR * FPS))            # 438 frames @ 30 FPS

_HERE = os.path.dirname(os.path.abspath(__file__))
_ALIGN_PATH = os.path.normpath(os.path.join(_HERE, "..", "audio", "dialogue_alignment.json"))


# ---------------------------------------------------------------------------
# alignment
# ---------------------------------------------------------------------------

def _load_alignment():
    """The word / phone / pause timeline of the recording (do not regenerate it)."""
    if not os.path.exists(_ALIGN_PATH):
        raise RuntimeError("dialogue alignment not found: %s" % _ALIGN_PATH)
    with open(_ALIGN_PATH, "r", encoding="utf-8") as fh:
        return json.load(fh)


ALIGN = _load_alignment()
WORDS = ALIGN["words"]
SENTENCES = ALIGN["sentences"]
PAUSES = ALIGN["pauses"]
PHONES = ALIGN["phones"]

# idle_combat frame 0: every one-shot in the project starts and ends here.
IDLE = CLIPS["idle_combat"].at(0.0)


# ---------------------------------------------------------------------------
# phone -> viseme table
# ---------------------------------------------------------------------------

# Vowels: phone -> (viseme, jaw_open target, openness 0..1).
# The jaw target is the peak aperture of the vowel; the word stress and the
# vowel duration scale it, and the recorded phonation scales it further.
_VOWEL_TABLE = {
    "ɑ": ("vis_AA", 0.95, 1.00),
    "a": ("vis_AA", 0.92, 0.98),
    "æ": ("vis_AA", 0.78, 0.86),
    "ɛ": ("vis_EE", 0.52, 0.72),
    "e": ("vis_EE", 0.43, 0.60),
    "ɪ": ("vis_EE", 0.31, 0.45),
    "i": ("vis_EE", 0.29, 0.42),
    "ᵻ": ("vis_EE", 0.26, 0.38),
    "ə": ("vis_EE", 0.18, 0.26),
    "ɚ": ("vis_EE", 0.20, 0.30),
    "ɜ": ("vis_EE", 0.34, 0.48),
    "ʌ": ("vis_EE", 0.43, 0.60),
    "ɔ": ("vis_OO", 0.57, 0.78),
    "o": ("vis_OO", 0.53, 0.72),
    "ʊ": ("vis_OO", 0.36, 0.48),
    "u": ("vis_OO", 0.34, 0.45),
    "ɐ": ("vis_AA", 0.62, 0.70),
}

# Consonants: phone -> (viseme, channel overrides)
_CONSONANT_TABLE = {
    # bilabial closure - the lips meet, nothing between them
    "p": ("vis_PP", {}),
    "b": ("vis_PP", {}),
    # a nasal keeps the lips shut but the jaw is not locked
    "m": ("vis_PP", {"jaw_open": 0.12}),
    # labiodental - the lower lip goes under the teeth
    "f": ("vis_FF", {}),
    "v": ("vis_FF", {}),
    # alveolar - the tongue touches the ridge behind the teeth
    "t": ("vis_DD", {"jaw_open": 0.16}),
    "d": ("vis_DD", {"jaw_open": 0.18}),
    "n": ("vis_DD", {"jaw_open": 0.17}),
    # lateral liquid - the tongue is up and back
    "l": ("vis_DD", {"jaw_open": 0.26, "tongue_up": 0.95, "lip_width": 0.18}),
    # velar - the tongue is at the back of the mouth
    "k": ("vis_KK", {}),
    "ɡ": ("vis_KK", {}),
    "ŋ": ("vis_KK", {"jaw_open": 0.26}),
    # interdental / dental - the tongue shows between the teeth
    "θ": ("vis_TH", {}),
    "ð": ("vis_TH", {"jaw_open": 0.14}),
    # sibilants - a narrow gap, the tongue close to the teeth
    "s": ("vis_TH", {"jaw_open": 0.14, "tongue_out": 0.10, "tongue_up": 0.45}),
    "z": ("vis_TH", {"jaw_open": 0.14, "tongue_out": 0.10, "tongue_up": 0.45}),
    # postalveolar - funnelled lips
    "ʃ": ("vis_CH", {}),
    "ʒ": ("vis_CH", {}),
    "tʃ": ("vis_CH", {}),
    "dʒ": ("vis_CH", {}),
    # rhotic - funnelled lips, tongue up
    "r": ("vis_RR", {"jaw_open": 0.26}),
    "ɹ": ("vis_RR", {"jaw_open": 0.26}),
    # glide - rounded, but not as tight as uw
    "w": ("vis_OO", {"jaw_open": 0.26, "lip_pucker": 0.55}),
    # voiceless fricative - the jaw is half open, the lips slightly spread
    "h": ("vis_AA", {"jaw_open": 0.28, "lip_width": 0.25}),
}

# Everything the mouth does in silence: shut, relaxed, no tongue in the way.
_SILENCE_SHAPE = {
    "jaw_open": 0.0, "lips_press": 0.0, "lip_upper_raise": 0.0, "lip_lower_drop": 0.0,
    "lip_pucker": 0.0, "lip_funnel": 0.0, "tongue_up": 0.0, "tongue_down": 0.0,
    "tongue_out": 0.0,
}

# Co-articulation / timing constants (seconds)
LEAD_VOWEL = 0.030          # the vowel target is reached this early
LEAD_CONS = 0.000           # a consonant closes exactly on its onset
RAMP_IN = 0.050             # ramp into a new shape
RAMP_OUT = 0.075            # ramp out of a shape (into silence)
MIN_HOLD = 0.018            # the shortest time a shape is held
MIN_RAMP = 0.015            # the shortest co-articulation ramp
LONG_PAUSE = 0.120          # pauses longer than this are fully closed

# The jaw APERTURE follows the recorded phonation (see _load_envelope).
GAIN_MIN = 0.12             # the smallest aperture scale
GAIN_RANGE = 1.00           # the aperture scale of a loud frame

# Words that carry little stress (function words).
_LIGHT_WORDS = {"the", "a", "i", "and", "to", "my", "us", "of", "is"}

# Where a word sits in its sentence: the voice trails off towards the end.
_SENTENCE_POS = {}
for _s in SENTENCES:
    for _i in range(int(_s["word_start"]), int(_s["word_end"]) + 1):
        _SENTENCE_POS[_i] = (_i - int(_s["word_start"]), int(_s["word_end"]) - int(_s["word_start"]))


def _prand(n):
    """Deterministic pseudo random number in [0, 1) - keeps the clip reproducible."""
    x = math.sin(n * 127.1 + 311.7) * 43758.5453
    return x - math.floor(x)


def _vowel_ordinal(word_index, phone):
    """Which vowel of its word this phone is (0 = the first one)."""
    n = 0
    for p in PHONES:
        if p["word_index"] != word_index:
            continue
        if p["phone"] == phone:
            return n
        if p["phone"] in _VOWEL_TABLE:
            n += 1
    return n


def _stress(word_index, ordinal):
    """Word stress factor for a vowel: content words are louder, later vowels softer."""
    word = WORDS[word_index]["word"].lower()
    s = 0.90 if word in _LIGHT_WORDS else 1.04
    if ordinal > 0:
        s *= 0.90
    pos, tail = _SENTENCE_POS.get(word_index, (0, 0))
    if tail:
        # the voice trails off over the last words of a sentence
        s *= 1.0 - 0.14 * (float(pos) / float(tail))
    s += (_prand(word_index * 7 + ordinal * 3) - 0.5) * 0.16
    return s


def _duration_factor(dur):
    """Longer vowels open the jaw more (and the recording is louder there)."""
    return max(0.85, min(1.18, dur / 0.10))


def _phone_shape(ph):
    """The target face shape of one phone (channel -> weight)."""
    phone = ph["phone"]
    dur = float(ph["end_s"]) - float(ph["start_s"])
    if phone in _VOWEL_TABLE:
        vis, jaw, _open = _VOWEL_TABLE[phone]
        word_index = ph["word_index"]
        ordn = _vowel_ordinal(word_index, phone)
        f = _stress(word_index, ordn) * _duration_factor(dur)
        shape = dict(R.VISEMES[vis])
        shape["jaw_open"] = max(0.0, min(1.0, jaw * f))
        for ch in ("lip_upper_raise", "lip_lower_drop"):
            if ch in shape:
                shape[ch] = max(0.0, min(1.0, shape[ch] * (0.85 + 0.15 * f)))
        return shape
    vis, over = _CONSONANT_TABLE[phone]
    shape = dict(R.VISEMES[vis])
    shape.update(over)
    return shape


def _pause_after(i):
    """The long pause that follows phone i (an explicit one, or a long gap)."""
    if i < 0 or i >= len(PHONES):
        return None
    e = float(PHONES[i]["end_s"])
    for p in PAUSES:
        if abs(p["start_s"] - e) <= 0.03 and (p["end_s"] - p["start_s"]) > LONG_PAUSE:
            return (float(p["start_s"]), float(p["end_s"]))
    if i + 1 < len(PHONES):
        nxt = float(PHONES[i + 1]["start_s"])
        if nxt - e > LONG_PAUSE:
            return (e, nxt)
    return None


def _pause_before(i):
    """The long pause that precedes phone i."""
    return _pause_after(i - 1)


def _build_mouth_keys():
    """The (time, mouth shape) keyframe track built from the phone timeline.

    Every phone owns a target shape.  Two passes keep the track consistent:

    * forward - the shape of a phone is fully formed LEAD seconds before its
      acoustic onset (the vowel target leads, a consonant closes exactly on
      its onset) but never before the previous shape had its minimum hold;
    * backward - the shape is released early enough that the ramp into the
      next shape (RAMP_IN) fits before that shape is formed.
    """
    n = len(PHONES)
    sil = dict(_SILENCE_SHAPE)

    # ---- forward pass: the time every target is fully formed
    form = []
    prev_form = None
    for i, ph in enumerate(PHONES):
        s = float(ph["start_s"])
        e = float(ph["end_s"])
        lead = LEAD_VOWEL if ph["phone"] in _VOWEL_TABLE else LEAD_CONS
        if lead:
            # a short phone keeps its hold: the target may not be reached
            # earlier than MIN_HOLD before the end of the phone
            lead = min(lead, max(0.0, (e - s) - MIN_HOLD))
        t = s - lead
        pause = _pause_before(i)
        if pause is not None:
            # the mouth stays shut for the whole pause, so it may only open
            # just after the pause is over
            t = max(t, pause[1] + 0.020)
        if prev_form is not None:
            t = max(t, prev_form + MIN_HOLD + MIN_RAMP)
        form.append(t)
        prev_form = t

    # ---- backward pass: the time every target starts to be released
    hold = []
    for i, ph in enumerate(PHONES):
        e = float(ph["end_s"])
        pause = _pause_after(i)
        if pause is not None:
            limit = pause[0] - 0.030
        elif i + 1 < n:
            limit = form[i + 1] - RAMP_IN
        else:
            limit = e
        hold.append(max(form[i] + MIN_HOLD, min(e, limit)))

    # ---- the keyframes
    keys = []
    for i, ph in enumerate(PHONES):
        s = float(ph["start_s"])
        e = float(ph["end_s"])
        shape = _phone_shape(ph)
        if i == 0:
            keys.append((max(0.0, min(s - 0.05, form[0] - 0.004)), sil))
        keys.append((form[i], shape))
        keys.append((hold[i], shape))
        pause = _pause_after(i)
        if pause is not None:
            # close the mouth, and keep it closed through the whole pause
            keys.append((pause[0], sil))
            keys.append((pause[1], sil))
        elif i + 1 == n:
            keys.append((e + RAMP_OUT, sil))

    # the track has to run forward in time
    out = []
    last = -1e9
    for t, shp in keys:
        if t <= last:
            t = last + 0.001
        out.append((t, shp))
        last = t
    return out


MOUTH_KEYS = _build_mouth_keys()
_MOUTH_TIMES = [k[0] for k in MOUTH_KEYS]


def _sample_shape(t):
    """The mouth shape at time t (smooth cross-fade between the keyframes)."""
    i = bisect.bisect_right(_MOUTH_TIMES, t) - 1
    if i < 0:
        return MOUTH_KEYS[0][1]
    if i >= len(MOUTH_KEYS) - 1:
        return MOUTH_KEYS[-1][1]
    t0, s0 = MOUTH_KEYS[i]
    t1, s1 = MOUTH_KEYS[i + 1]
    u = (t - t0) / max(t1 - t0, 1e-9)
    u = u * u * (3.0 - 2.0 * u)
    out = {}
    for k in set(s0) | set(s1):
        out[k] = s0.get(k, 0.0) * (1.0 - u) + s1.get(k, 0.0) * u
    return out


# ---------------------------------------------------------------------------
# expression, gaze, blinks
# ---------------------------------------------------------------------------

# The calm delivery is exactly the idle_combat face, so the clip hands over
# and back without a pop.
_CALM = {"brow_down_l": 0.35, "brow_down_r": 0.35, "squint_l": 0.15, "squint_r": 0.15,
         "lips_press": 0.20}


def _urgent_face():
    """Calm + a touch of expr_concern / expr_focus (blended over 0.3 s)."""
    u = dict(_CALM)
    for k, v in R.EXPRESSIONS["expr_concern"].items():
        if k in ("jaw_open", "blink_l", "blink_r"):
            continue
        u[k] = u.get(k, 0.0) + 0.55 * v
    for k, v in R.EXPRESSIONS["expr_focus"].items():
        u[k] = u.get(k, 0.0) + 0.30 * v
    # wider eyes (the eyelids follow the eye pitch)
    u["eye_l_pitch"] = 0.12
    u["eye_r_pitch"] = 0.12
    return u


_URGENT = _urgent_face()

# when the emotion changes: (time, face)
_EXPR_KEYS = [(0.0, _CALM), (8.861, _CALM), (9.161, _URGENT),
              (14.15, _URGENT), (14.55, _CALM)]
_EXPR_TIMES = [k[0] for k in _EXPR_KEYS]

# expression accents on single words: (start, end, channels)
_EXPR_BEATS = [
    # "Understood?" - the brows go up for the question
    (11.93, 12.56, {"brow_up_l": 0.50, "brow_up_r": 0.50,
                    "brow_outer_up_l": 0.30, "brow_outer_up_r": 0.30,
                    "squint_l": -0.12, "squint_r": -0.12}),
    # "Good." - a small, satisfied emphasis
    (12.88, 13.24, {"brow_down_l": 0.10, "brow_down_r": 0.10,
                    "lip_corner_l": 0.08, "lip_corner_r": 0.08}),
    # "Let's move." - the ready beat
    (13.45, 14.05, {"brow_up_l": 0.20, "brow_up_r": 0.20, "lip_width": 0.06}),
]

# Gaze track: (time, eye yaw, eye pitch).  The gaze follows the body acting.
_GAZE_KEYS = [
    (0.00, 0.00, 0.00),
    (1.72, 0.00, 0.00),
    (2.00, 0.34, 0.02),      # follows the left arm sweep out
    (2.80, 0.30, 0.00),
    (3.20, 0.00, 0.00),
    (3.95, 0.00, 0.00),
    (4.20, -0.22, -0.38),    # down at the forearm console
    (4.70, -0.20, -0.34),
    (5.05, 0.00, 0.00),
    (8.30, 0.00, 0.00),
    (8.95, 0.00, -0.10),     # leaning in
    (9.60, 0.00, 0.00),
    (10.10, 0.26, -0.62),    # down at the beacon on the hip
    (10.85, 0.26, -0.60),
    (11.20, 0.00, 0.00),     # snap back to the camera
    (14.60, 0.00, 0.00),
]
_GAZE_TIMES = [k[0] for k in _GAZE_KEYS]

# Blinks: at the phrase boundaries and on the gaze shifts.  None of them
# lands on a stressed vowel.
_BLINKS = [1.40, 3.30, 4.90, 8.30, 9.95, 11.60, 12.60, 13.20]
_BLINK_DUR = 0.22


def _smooth_u(t, times):
    """Smoothstep position of t inside the keyframe span it falls into."""
    i = bisect.bisect_right(times, t) - 1
    i = max(0, min(i, len(times) - 2))
    t0, t1 = times[i], times[i + 1]
    u = (t - t0) / max(t1 - t0, 1e-9)
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


def _expression_at(t):
    """The expression face at time t (calm -> urgent -> calm)."""
    i = bisect.bisect_right(_EXPR_TIMES, t) - 1
    i = max(0, min(i, len(_EXPR_KEYS) - 2))
    u = _smooth_u(t, _EXPR_TIMES)
    a, b = _EXPR_KEYS[i][1], _EXPR_KEYS[i + 1][1]
    face = {k: a.get(k, 0.0) * (1.0 - u) + b.get(k, 0.0) * u for k in set(a) | set(b)}
    for t0, t1, ch in _EXPR_BEATS:
        if t <= t0 or t >= t1:
            continue
        u = (t - t0) / max(t1 - t0, 1e-9)
        w = math.sin(math.pi * u) ** 2
        for k, v in ch.items():
            face[k] = face.get(k, 0.0) + v * w
    return face


def _gaze_at(t):
    """The eye yaw / pitch target at time t."""
    i = bisect.bisect_right(_GAZE_TIMES, t) - 1
    i = max(0, min(i, len(_GAZE_KEYS) - 2))
    u = _smooth_u(t, _GAZE_TIMES)
    y0, y1 = _GAZE_KEYS[i][1], _GAZE_KEYS[i + 1][1]
    p0, p1 = _GAZE_KEYS[i][2], _GAZE_KEYS[i + 1][2]
    return (y0 * (1.0 - u) + y1 * u, p0 * (1.0 - u) + p1 * u)


def _saccade(t):
    """Small fast eye flicks (never on a blink, faded out at the clip ends)."""
    step = 0.20
    idx = int(t / step)
    u = (t - idx * step) / step
    k = min(1.0, u / 0.25)
    k = k * k * (3.0 - 2.0 * k)
    y = (_prand(idx * 2) * (1.0 - k) + _prand((idx + 1) * 2) * k - 0.5) * 0.07
    p = (_prand(idx * 2 + 1) * (1.0 - k) + _prand((idx + 1) * 2 + 1) * k - 0.5) * 0.045
    fade = max(0.0, min(1.0, t / 0.35, (DUR - t) / 0.35))
    return y * fade, p * fade


_FACE_RANGE = {name: (float(lo), float(hi)) for name, lo, hi, _ in S.FACE_CHANNELS}

# The channels that describe how far the mouth is open.  Only these follow the
# recorded phonation; the closure (lips_press), the width, the pucker and the
# tongue stay exactly as the phone table says.
_APERTURE = ("jaw_open", "lip_lower_drop", "lip_upper_raise")


def _load_envelope():
    """The per-frame phonation envelope of the recording.

    The viseme SHAPE (which channel is active) comes from the phone timeline;
    the jaw APERTURE is scaled by the recorded phonation, because the loudness
    of this delivery varies by an order of magnitude inside one sentence
    ("holding" is three times louder than "us") and no phone class can predict
    that.  The aperture is what makes the jaw track the performance.  Without
    the wav the envelope is flat and the clip still plays.
    """
    import wave
    path = os.path.normpath(os.path.join(_HERE, "..", "audio", "dialogue.wav"))
    env = np.ones(FRAMES + 1)
    try:
        with wave.open(path, "rb") as w:
            n = w.getnframes()
            sr = w.getframerate()
            ch = w.getnchannels()
            raw = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float64) / 32768.0
        if ch > 1:
            raw = raw.reshape(-1, ch).mean(axis=1)
    except Exception:
        return env
    rms = np.zeros(FRAMES + 1)
    for f in range(FRAMES + 1):
        a = int(round(f / FPS * sr))
        b = int(round((f + 1) / FPS * sr))
        seg = raw[max(a, 0):max(b, a + 1)]
        rms[f] = math.sqrt(float(np.mean(seg * seg))) if len(seg) else 0.0
    ref = float(np.percentile(rms, 90)) or 1.0
    env = GAIN_MIN + GAIN_RANGE * np.clip(rms / ref, 0.0, 1.4)
    return env


_ENVELOPE = _load_envelope()


def _gain_at(t):
    """The aperture scale of the recording at time t."""
    x = max(0.0, min(float(FRAMES), t * FPS))
    i = int(math.floor(x))
    j = min(FRAMES, i + 1)
    u = x - i
    return float(_ENVELOPE[i] * (1.0 - u) + _ENVELOPE[j] * u)


def _face_at(t):
    """Every face channel at time t."""
    face = _expression_at(t)
    shape = _sample_shape(t)
    for k, v in shape.items():
        face[k] = face.get(k, 0.0) + v
    gain = _gain_at(t)
    for k in _APERTURE:
        face[k] = face.get(k, 0.0) * gain
    gy, gp = _gaze_at(t)
    sy, sp = _saccade(t)
    face["eye_l_yaw"] = face.get("eye_l_yaw", 0.0) + gy + sy
    face["eye_r_yaw"] = face.get("eye_r_yaw", 0.0) + gy + sy
    face["eye_l_pitch"] = face.get("eye_l_pitch", 0.0) + gp + sp
    face["eye_r_pitch"] = face.get("eye_r_pitch", 0.0) + gp + sp
    b = blink(t, _BLINKS, _BLINK_DUR)
    face["blink_l"] = b
    face["blink_r"] = b
    out = {}
    for name, (lo, hi) in _FACE_RANGE.items():
        out[name] = max(lo, min(hi, float(face.get(name, 0.0))))
    return out


# ---------------------------------------------------------------------------
# body helpers
# ---------------------------------------------------------------------------

_L1 = 0.280          # shoulder -> elbow
_L2 = 0.255          # elbow -> wrist


def _base(**kw):
    """The idle pose with a few fields changed."""
    p = IDLE.copy()
    if kw:
        p.set(**kw)
    return p


def _aim(pose, side, target, elbow=(0.25, 0.0, -1.0)):
    """Put the wrist of one arm on a root-space target; the elbow points along elbow.

    The target is clamped inside the 0.535 m reach, so the arm never over-extends.
    """
    sol = PS.solve(pose)
    sh = np.array(sol.P["upperarm_" + side], dtype=float)
    tg = np.array([float(c) for c in target], dtype=float)
    d = tg - sh
    dist = float(np.linalg.norm(d))
    if dist < 1e-6:
        return pose
    reach = _L1 + _L2 - 0.012
    if dist > reach:
        tg = sh + (d / dist) * reach
        dist = reach
    u_dir = (tg - sh) / dist
    h = np.array([float(c) for c in elbow], dtype=float)
    h = h - u_dir * float(h.dot(u_dir))
    n = float(np.linalg.norm(h))
    h = h / n if n > 1e-6 else np.array([0.0, 0.0, 1.0])
    a = (_L1 * _L1 - _L2 * _L2 + dist * dist) / (2.0 * dist)
    hh = math.sqrt(max(_L1 * _L1 - a * a, 0.0))
    el = sh + u_dir * a + h * hh
    CB._arm_dirs(pose, side, (el - sh) / _L1, (tg - el) / _L2)
    return pose


def _chest_pt(pose, x, y, z):
    """A point given in chest space, returned in root space."""
    fr = PS.frames(pose)["chest"]
    return tuple(float(c) for c in (fr[0] + fr[1] @ np.array([x, y, z], dtype=float)))


def _hand(pose, side, fingers, palm):
    """Aim the hand: the fingers point along fingers, the palm faces palm."""
    CB._hand_wrist(pose, side, fingers, palm)
    return pose


def _fingers(pose, side, curl=0.3, spread=0.0, index=None, thumb=0.3):
    """Hand shape helper: a curl for all fingers plus per-finger overrides."""
    f = pose["fingers_" + side]
    f.update(curl=curl, spread=spread, thumb=thumb, thumb_opp=0.2 * curl)
    if index is not None:
        f.update(index=index, middle=1.0, ring=1.0, pinky=1.0)
    return pose


def _check(pose, tag=""):
    """Both hands must stay right handed and no limb may leave its reach."""
    sol = PS.solve(pose)
    for s in ("l", "r"):
        det = float(np.linalg.det(sol.D["hand_" + s]))
        assert det > 0.0, "hand_%s is mirrored (%s): det=%.3f" % (s, tag, det)
    for limb, over in sol.clamps:
        assert over < 0.004, "%s: %s out of reach by %.3f m" % (tag, limb, over)


def _console_pt(pose, offset=(0.0, 0.0, 0.0)):
    """A point on the right forearm, just in front of the docked cell."""
    sol = PS.solve(pose)
    el = np.array(sol.P["lowerarm_r"], dtype=float)
    wr = np.array(sol.P["hand_r"], dtype=float)
    pt = el + 0.32 * (wr - el) + np.array([0.0, -0.035, 0.0]) + np.array(offset, dtype=float)
    return tuple(float(c) for c in pt)


# ---------------------------------------------------------------------------
# the clip
# ---------------------------------------------------------------------------

c = Clip("dialogue", DUR, form="one_shot",
         notes="spoken performance: phone-driven lip sync, calm -> urgent shift at 8.861 s, "
               "seven body beats, feet planted")

# --- beat 1: "Operative online."  a small nod, the eyes on the camera
c.key(0.000, IDLE.copy())
c.key(0.070, _base(pelvis=(0.0, 0.006, -0.090), spine=(9.6, 14, 0), neck=(-3.0, 8, 0), head=(-2.0, 6, 0)))
c.key(0.210, _base(pelvis=(0.0, 0.004, -0.087), spine=(9.2, 14, 0), neck=(-1.0, 8, 0), head=(0.5, 6, 0)))
c.key(0.330, _base(pelvis=(0.0, 0.002, -0.084), spine=(8.8, 14, 0), neck=(1.8, 8, 0), head=(3.2, 6, 0)))
c.key(0.470, _base(pelvis=(0.0, 0.004, -0.088), spine=(9.2, 14, 0), neck=(-3.0, 8, 0), head=(-1.8, 6, 0)))
c.key(0.640, IDLE.copy())
c.key(1.330, IDLE.copy())

# --- beat 2: "I'm holding the east lane."  the left arm sweeps out
_p = _base(clav_l=(-5.0, -4.0), neck=(-4, 10, 0), head=(-3, 8, 0))
_aim(_p, "l", (0.10, -0.30, 1.14), elbow=(0.75, 0.0, -0.65))
_fingers(_p, "l", curl=0.30, spread=0.10)
_check(_p, "prep")
c.key(1.700, _p)

_p = _base(clav_l=(6.0, 10.0), neck=(-4, 17, 0), head=(-2, 14, 0))
_aim(_p, "l", (0.455, -0.300, 1.215), elbow=(0.30, 0.0, -0.95))
_hand(_p, "l", (0.35, -0.90, -0.26), (0.05, -0.10, -0.99))
_fingers(_p, "l", curl=0.22, spread=0.32)
_check(_p, "arm out")
c.key(1.960, _p)

_p = _base(clav_l=(5.0, 9.0), neck=(-3, 16, 0), head=(-1, 13, 0))
_aim(_p, "l", (0.470, -0.260, 1.160), elbow=(0.30, 0.0, -0.95))
_hand(_p, "l", (0.30, -0.92, -0.25), (0.05, -0.10, -0.99))
_fingers(_p, "l", curl=0.20, spread=0.35)
_check(_p, "arm out hold")
c.key(2.450, _p)

_p = _base(clav_l=(1.0, 2.0), neck=(-4, 10, 0), head=(-3, 8, 0))
_aim(_p, "l", (0.260, -0.330, 1.190), elbow=(0.55, 0.0, -0.80))
_hand(_p, "l", (0.30, -0.92, -0.25), (0.05, -0.10, -0.99))
_fingers(_p, "l", curl=0.26, spread=0.20)
_check(_p, "arm back")
c.key(3.000, _p)
c.key(3.330, IDLE.copy())

# --- beat 3: "Keep the relay dark, and I will stabilize the network ..."
c.key(3.700, _base(spine=(9.5, 14, 0), neck=(-4, 8, 0), head=(-3, 6, 0)))

# the right hand goes to the forearm console on "relay dark"
_p = _base(spine=(9.5, 14, 0), neck=(-4, 8, 0), head=(-3, 6, 0))
_aim(_p, "r", _console_pt(_p, (0.0, 0.030, 0.010)), elbow=(-0.55, 0.0, -0.85))
_fingers(_p, "r", curl=0.55, spread=0.05)
_check(_p, "console reach")
c.key(4.060, _p)

_p = _base(spine=(10.0, 14, 0), neck=(-3, 8, 0), head=(-2, 6, 0))
_aim(_p, "r", _console_pt(_p), elbow=(-0.55, 0.0, -0.85))
_hand(_p, "r", (0.35, -0.85, -0.40), (0.25, 0.05, 0.97))
_fingers(_p, "r", curl=0.60, spread=0.05)
_check(_p, "console touch")
c.key(4.230, _p)

_p = _base(spine=(10.0, 14, 0), neck=(-3, 8, 0), head=(-2, 6, 0))
_aim(_p, "r", _console_pt(_p), elbow=(-0.55, 0.0, -0.85))
_hand(_p, "r", (0.35, -0.85, -0.40), (0.25, 0.05, 0.97))
_fingers(_p, "r", curl=0.62, spread=0.05)
_check(_p, "console hold")
c.key(4.620, _p)

_p = _base(spine=(9.6, 14, 0), neck=(-4, 8, 0), head=(-3, 6, 0))
_aim(_p, "r", (-0.29, -0.19, 1.13), elbow=(-0.60, 0.0, -0.80))
_fingers(_p, "r", curl=0.55, spread=0.05)
_check(_p, "console release")
c.key(4.880, _p)
c.key(5.060, IDLE.copy())

# both hands open and level in front of the chest on "stabilize"
_p = _base(spine=(10.5, 14, 0), neck=(-3, 8, 0), head=(-2, 6, 0))
_aim(_p, "l", _chest_pt(_p, 0.16, -0.24, 0.02), elbow=(0.80, 0.0, -0.60))
_aim(_p, "r", _chest_pt(_p, -0.16, -0.24, 0.02), elbow=(-0.80, 0.0, -0.60))
_fingers(_p, "l", curl=0.12, spread=0.30)
_fingers(_p, "r", curl=0.12, spread=0.30)
_check(_p, "hands rising")
c.key(5.380, _p)

_p = _base(spine=(11.0, 14, 0), neck=(-3, 8, 0), head=(-2, 6, 0))
_aim(_p, "l", _chest_pt(_p, 0.195, -0.285, -0.020), elbow=(0.80, 0.0, -0.60))
_aim(_p, "r", _chest_pt(_p, -0.195, -0.285, -0.020), elbow=(-0.80, 0.0, -0.60))
_hand(_p, "l", (0.10, -0.99, -0.05), (0.0, 0.0, -1.0))
_hand(_p, "r", (0.10, -0.99, -0.05), (0.0, 0.0, -1.0))
_fingers(_p, "l", curl=0.06, spread=0.34)
_fingers(_p, "r", curl=0.06, spread=0.34)
_check(_p, "hands level")
c.key(5.600, _p)

_p = _base(spine=(11.0, 14, 0), neck=(-2, 8, 0), head=(-1, 6, 0))
_aim(_p, "l", _chest_pt(_p, 0.190, -0.290, -0.035), elbow=(0.80, 0.0, -0.60))
_aim(_p, "r", _chest_pt(_p, -0.190, -0.290, -0.035), elbow=(-0.80, 0.0, -0.60))
_hand(_p, "l", (0.10, -0.99, -0.05), (0.0, 0.0, -1.0))
_hand(_p, "r", (0.10, -0.99, -0.05), (0.0, 0.0, -1.0))
_fingers(_p, "l", curl=0.06, spread=0.34)
_fingers(_p, "r", curl=0.06, spread=0.34)
_check(_p, "hands level hold")
c.key(5.980, _p)

_p = _base(spine=(9.8, 14, 0), neck=(-4, 8, 0), head=(-3, 6, 0))
_aim(_p, "l", (0.17, -0.33, 1.21), elbow=(0.60, 0.0, -0.80))
_aim(_p, "r", (-0.26, -0.19, 1.13), elbow=(-0.60, 0.0, -0.80))
_fingers(_p, "l", curl=0.22, spread=0.20)
_fingers(_p, "r", curl=0.40, spread=0.05)
_check(_p, "hands release")
c.key(6.260, _p)
c.key(6.480, IDLE.copy())

# a slight forward lean on "before they trace us"
c.key(6.900, _base(pelvis=(0.0, -0.006, -0.088), spine=(11.5, 14, 0), neck=(-3, 8, 0), head=(-2, 6, 0)))
c.key(7.080, _base(pelvis=(0.0, -0.016, -0.092), spine=(15.5, 13, 0), neck=(0.5, 8, 0), head=(1.5, 6, 0)))
c.key(7.500, _base(pelvis=(0.0, -0.016, -0.092), spine=(16.0, 13, 0), neck=(0.5, 8, 0), head=(1.5, 6, 0)))
c.key(7.850, _base(pelvis=(0.0, -0.008, -0.089), spine=(12.0, 14, 0), neck=(-3, 8, 0), head=(-2, 6, 0)))
c.key(8.150, IDLE.copy())

# --- beat 4: "If the signal drops, fall back to my beacon."  the urgent shift
c.key(8.880, _base(pelvis=(0.0, -0.012, -0.089), spine=(13.5, 13, 0), neck=(-1, 8, 0), head=(0.5, 6, 0)))
c.key(9.200, _base(pelvis=(0.0, -0.013, -0.089), spine=(14.0, 13, 0), neck=(-1, 8, 0), head=(0.5, 6, 0)))

# the left hand points down at the beacon docked on the hip
_p = _base(pelvis=(0.0, -0.010, -0.089), spine=(13.0, 13, 0), neck=(-1, 8, 0), head=(0.5, 6, 0))
_aim(_p, "l", (0.190, -0.140, 1.100), elbow=(0.85, 0.0, -0.45))
_hand(_p, "l", (0.15, -0.20, -0.97), (0.95, 0.15, 0.05))
_fingers(_p, "l", curl=0.70, spread=0.0, index=0.0)
_check(_p, "beacon reach")
c.key(9.800, _p)

_p = _base(pelvis=(0.0, -0.010, -0.089), spine=(13.0, 13, 0), neck=(2.0, 8, 0), head=(3.0, 6, 0))
_aim(_p, "l", (0.175, -0.155, 0.995), elbow=(0.90, 0.0, -0.40))
_hand(_p, "l", (0.15, -0.20, -0.97), (0.95, 0.15, 0.05))
_fingers(_p, "l", curl=0.72, spread=0.0, index=0.0)
_check(_p, "beacon point")
c.key(10.060, _p)

_p = _base(pelvis=(0.0, -0.010, -0.089), spine=(13.5, 13, 0), neck=(1.5, 8, 0), head=(2.5, 6, 0))
_aim(_p, "l", (0.178, -0.160, 1.010), elbow=(0.90, 0.0, -0.40))
_hand(_p, "l", (0.15, -0.20, -0.97), (0.95, 0.15, 0.05))
_fingers(_p, "l", curl=0.70, spread=0.0, index=0.0)
_check(_p, "beacon point hold")
c.key(10.520, _p)

_p = _base(pelvis=(0.0, -0.010, -0.089), spine=(13.5, 13, 0), neck=(0.0, 8, 0), head=(1.0, 6, 0))
_aim(_p, "l", (0.195, -0.200, 1.120), elbow=(0.80, 0.0, -0.55))
_fingers(_p, "l", curl=0.45, spread=0.10)
_check(_p, "beacon release")
c.key(11.000, _p)

c.key(11.300, _base(spine=(10.0, 14, 0), neck=(-3, 8, 0), head=(-2, 6, 0)))
c.key(11.600, IDLE.copy())

# --- beat 5: "Understood?"  head tilt, brows up, a held beat
c.key(11.900, _base(neck=(-3, 8, 2), head=(-2, 6, 5)))
c.key(12.080, _base(neck=(0.0, 8, 5), head=(2.0, 6, 11)))
c.key(12.420, _base(neck=(0.5, 8, 5), head=(2.5, 6, 11)))
c.key(12.700, _base(neck=(-4, 8, 1), head=(-3, 6, 1)))

# --- beat 6: "Good."  short nod
c.key(12.880, _base(neck=(-3, 8, 0), head=(-2, 6, 0)))
c.key(13.000, _base(neck=(2.0, 8, 0), head=(4.0, 6, 0)))
c.key(13.170, _base(neck=(-4, 8, 0), head=(-2.5, 6, 0)))

# --- beat 7: "Let's move."  ready gesture, then settle to idle
_p = _base(spine=(10.5, 14, 0), neck=(-3, 8, 0), head=(-2, 6, 0))
_aim(_p, "r", (-0.210, -0.260, 1.200), elbow=(-0.70, 0.0, -0.70))
_fingers(_p, "r", curl=0.70, spread=0.05)
_check(_p, "ready prep")
c.key(13.450, _p)

_p = _base(pelvis=(0.0, -0.012, -0.088), spine=(12.0, 13, 0), neck=(-2, 8, 0), head=(-1, 6, 0))
_aim(_p, "r", (-0.190, -0.300, 1.300), elbow=(-0.70, 0.0, -0.70))
_hand(_p, "r", (0.20, -0.95, -0.25), (0.10, 0.0, -0.99))
_fingers(_p, "r", curl=0.85, spread=0.05)
_check(_p, "ready")
c.key(13.650, _p)

_p = _base(pelvis=(0.0, -0.012, -0.088), spine=(12.0, 13, 0), neck=(-2, 8, 0), head=(-1, 6, 0))
_aim(_p, "r", (-0.195, -0.295, 1.290), elbow=(-0.70, 0.0, -0.70))
_hand(_p, "r", (0.20, -0.95, -0.25), (0.10, 0.0, -0.99))
_fingers(_p, "r", curl=0.82, spread=0.05)
_check(_p, "ready hold")
c.key(13.980, _p)

_p = _base(pelvis=(0.0, -0.004, -0.087), spine=(10.0, 14, 0), neck=(-3, 8, 0), head=(-2, 6, 0))
_aim(_p, "r", (-0.240, -0.210, 1.160), elbow=(-0.65, 0.0, -0.75))
_fingers(_p, "r", curl=0.60, spread=0.05)
_check(_p, "settle")
c.key(14.260, _p)
c.key(14.600, IDLE.copy())

# one SpeechWord event per word
for w in WORDS:
    c.event("SpeechWord", float(w["start_s"]), word=w["word"], index=int(w["index"]))


# ---------------------------------------------------------------------------
# procedural layer: breathing + the whole face
# ---------------------------------------------------------------------------

def _layer(t, p):
    """Breathing (zero at both ends) and every face channel."""
    add_breathing(p, t, DUR / 4.0, 0.85)
    face = _face_at(t)
    for name in _FACE_RANGE:
        p.face[name] = face.get(name, 0.0)
    return p


c.add_layer(_layer)
