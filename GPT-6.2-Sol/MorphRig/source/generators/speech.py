"""Build the original Operative performance and its sampled facial controls."""

import argparse
import ctypes
import ctypes.util
import json
import math
import os
from pathlib import Path
import wave


FPS = 30
LEAD = 0.38
TAIL = 0.50
TRANSCRIPT = (
    "Hold this lane. The network is dropping nodes, one by one. "
    "Breathe with me. There, the link is steady. Keep your eyes on the far gate. "
    "When I give the signal, we move together."
)
SCRIPT = (
    '<speak>Hold this lane. <break time="120ms"/>'
    'The network is dropping nodes, one by one. Breathe with me. '
    '<break time="320ms"/>There, the link is steady. Keep your eyes on the far gate. '
    'When I give the signal, we move together.</speak>'
)


def offset(x=0, z=0, forward=0):
    # Facial translation bones point anteriorly. Local +Y points toward -Y world.
    return [-x, forward, z]


def control(rotation=None, location=None):
    transform = {}
    if rotation is not None:
        transform["rotation"] = list(rotation)
    if location is not None:
        transform["location"] = list(location)
    return transform


VISEMES = {
    "rest": {},
    "closure": {
        "lip_upper": control(location=offset(z=-.0010)),
        "lip_lower": control(location=offset(z=.0018)),
    },
    "labiodental": {
        "jaw": control(rotation=(-3.5, 0, 0)),
        "lip_lower": control(location=offset(z=.0042, forward=-.002)),
        "lip_upper": control(location=offset(z=.0008)),
    },
    "open": {
        "jaw": control(rotation=(-17, 0, 0)),
        "lip_upper": control(location=offset(z=.0021)),
        "lip_lower": control(location=offset(z=-.002, forward=.001)),
        "lip_corner.L": control(location=offset(x=.001, z=-.002)),
        "lip_corner.R": control(location=offset(x=-.001, z=-.002)),
    },
    "wide": {
        "jaw": control(rotation=(-7.5, 0, 0)),
        "lip_upper": control(location=offset(z=.0019)),
        "lip_corner.L": control(location=offset(x=.0048, z=.0008)),
        "lip_corner.R": control(location=offset(x=-.0048, z=.0008)),
    },
    "round": {
        "jaw": control(rotation=(-9.0, 0, 0)),
        "lip_upper": control(location=offset(z=.0014, forward=.0042)),
        "lip_lower": control(location=offset(z=-.0006, forward=.005)),
        "lip_corner.L": control(location=offset(x=-.0043, forward=.0016)),
        "lip_corner.R": control(location=offset(x=.0043, forward=.0016)),
    },
    "tongue_teeth": {
        "jaw": control(rotation=(-7, 0, 0)),
        "tongue": control(rotation=(9, 0, 0), location=offset(z=.002, forward=.0065)),
        "lip_upper": control(location=offset(z=.0011)),
    },
    "consonant": {
        "jaw": control(rotation=(-4.5, 0, 0)),
        "lip_upper": control(location=offset(z=.0015)),
        "lip_corner.L": control(location=offset(x=.0025)),
        "lip_corner.R": control(location=offset(x=-.0025)),
    },
    "postalveolar": {
        "jaw": control(rotation=(-6, 0, 0)),
        "lip_upper": control(location=offset(forward=.002)),
        "lip_lower": control(location=offset(forward=.0028)),
        "lip_corner.L": control(location=offset(x=-.0030)),
        "lip_corner.R": control(location=offset(x=.0030)),
    },
}


def brow(z, x=0, side=1):
    return control(location=offset(x * side, z))


def corner(z, x=0, side=1, forward=0):
    return control(location=offset(x * side, z, forward))


CLOSED_EYE = {
    "lid_upper": control(rotation=(-34, 0, 0), location=offset(forward=.0014)),
    "lid_lower": control(rotation=(14, 0, 0), location=offset(forward=.0010)),
}


EXPRESSIONS = {
    "neutral": {},
    "confidence": {
        "brow.L": brow(.0038, -.001),
        "brow.R": brow(.001, -.0005, -1),
        "cheek.L": control(location=offset(z=.0026, forward=.0012)),
        "cheek.R": control(location=offset(z=.0018, forward=.001)),
        "lip_corner.L": corner(.0062, .0025),
        "lip_corner.R": corner(.0045, .0020, -1),
        "lid_lower.L": control(location=offset(z=.0010)),
        "lid_lower.R": control(location=offset(z=.0008)),
    },
    "anger": {
        "brow.L": control(rotation=(0, 16, 0), location=offset(x=-.003, z=-.0038)),
        "brow.R": control(rotation=(0, -16, 0), location=offset(x=.003, z=-.0044)),
        "lid_upper.L": control(location=offset(z=-.0019)),
        "lid_upper.R": control(location=offset(z=-.0023)),
        "lid_lower.L": control(location=offset(z=.0018)),
        "lid_lower.R": control(location=offset(z=.0018)),
        "lip_corner.L": corner(-.0030, .001),
        "lip_corner.R": corner(-.0043, .0015, -1),
        "lip_upper": control(location=offset(z=.0015)),
    },
    "concern": {
        "brow.L": control(rotation=(0, -18, 0), location=offset(x=-.002, z=.0045)),
        "brow.R": control(rotation=(0, 15, 0), location=offset(x=.002, z=.0035)),
        "lip_corner.L": corner(-.0042, -.001),
        "lip_corner.R": corner(-.0038, -.0015, -1),
        "lip_lower": control(location=offset(z=.0017, forward=.001)),
        "lid_upper.L": control(location=offset(z=-.0012)),
        "lid_upper.R": control(location=offset(z=-.0018)),
    },
    "surprise": {
        **VISEMES["round"],
        "jaw": control(rotation=(-18, 0, 0)),
        "brow.L": brow(.0075, .001),
        "brow.R": brow(.0075, .001, -1),
        "lid_upper.L": control(location=offset(z=.0038)),
        "lid_upper.R": control(location=offset(z=.0038)),
        "lid_lower.L": control(location=offset(z=-.0015)),
        "lid_lower.R": control(location=offset(z=-.0015)),
    },
    "pain": {
        "jaw": control(rotation=(-5, 0, 0)),
        "lid_upper.L": CLOSED_EYE["lid_upper"],
        "lid_lower.L": CLOSED_EYE["lid_lower"],
        "lid_upper.R": control(location=offset(z=-.0051)),
        "lid_lower.R": control(location=offset(z=.0020)),
        "brow.L": brow(-.003, -.002),
        "brow.R": control(rotation=(0, 13, 0), location=offset(x=.001, z=.0025)),
        "lip_corner.L": corner(.001, .0025),
        "lip_corner.R": corner(-.004, .0005, -1),
        "cheek.L": control(location=offset(z=.0032, forward=.0021)),
    },
    "focus": {
        "brow.L": control(rotation=(0, 8, 0), location=offset(x=-.001, z=-.0017)),
        "brow.R": control(rotation=(0, -8, 0), location=offset(x=.001, z=-.0021)),
        "lid_upper.L": control(location=offset(z=-.0022)),
        "lid_upper.R": control(location=offset(z=-.0022)),
        "lid_lower.L": control(location=offset(z=.0012)),
        "lid_lower.R": control(location=offset(z=.0012)),
        "lip_corner.L": corner(-.0005, .0012),
        "lip_corner.R": corner(-.0005, .0012, -1),
    },
}


FACE_BONES = (
    "jaw", "eye.L", "eye.R", "lid_upper.L", "lid_upper.R",
    "lid_lower.L", "lid_lower.R", "brow.L", "brow.R", "cheek.L", "cheek.R",
    "lip_upper", "lip_lower", "lip_corner.L", "lip_corner.R", "tongue",
)


def individual_controls():
    controls = dict(VISEMES)
    for side in ("L", "R"):
        both_lids = {f"{bone}.{side}": value for bone, value in CLOSED_EYE.items()}
        controls[f"blink_{side.lower()}"] = both_lids
        controls[f"squint_{side.lower()}"] = blend([(both_lids, .46)])
        controls[f"brow_raise_{side.lower()}"] = {f"brow.{side}": brow(.006)}
        controls[f"brow_lower_{side.lower()}"] = {f"brow.{side}": brow(-.004)}
        controls[f"cheek_{side.lower()}"] = {
            f"cheek.{side}": control(location=offset(z=.0038, forward=.0025))
        }
        controls[f"eye_left_{side.lower()}"] = {f"eye.{side}": control(rotation=(0, 0, 18))}
        controls[f"eye_right_{side.lower()}"] = {f"eye.{side}": control(rotation=(0, 0, -18))}
        controls[f"eye_up_{side.lower()}"] = {f"eye.{side}": control(rotation=(12, 0, 0))}
        controls[f"eye_down_{side.lower()}"] = {f"eye.{side}": control(rotation=(-12, 0, 0))}
        controls[f"smile_{side.lower()}"] = {
            f"lip_corner.{side}": corner(.006, .002, 1 if side == "L" else -1)
        }
    controls["jaw"] = {"jaw": VISEMES["open"]["jaw"]}
    controls["pucker"] = VISEMES["round"]
    controls["funnel"] = blend([(VISEMES["round"], .90), (VISEMES["open"], .38)])
    controls["frown"] = {
        "lip_corner.L": corner(-.005, -.001),
        "lip_corner.R": corner(-.005, -.001, -1),
    }
    return controls


class EventData(ctypes.Union):
    _fields_ = [("number", ctypes.c_int), ("name", ctypes.c_char_p), ("phone", ctypes.c_char * 8)]


class Event(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int), ("identifier", ctypes.c_uint), ("text_position", ctypes.c_int),
        ("length", ctypes.c_int), ("audio_position", ctypes.c_int), ("sample", ctypes.c_int),
        ("user_data", ctypes.c_void_p), ("data", EventData),
    ]


def find_library():
    configured = os.getenv("MORPHRIG_ESPEAK_LIBRARY")
    if configured:
        return configured
    installed = ctypes.util.find_library("espeak-ng")
    if installed:
        return installed
    for root in sorted(Path("/nix/store").glob("*-espeak-ng-*")):
        candidate = root / "lib" / "libespeak-ng.so"
        if candidate.is_file():
            return str(candidate)
    raise RuntimeError("Run speech.py with espeak-ng available in the environment.")


def synthesize():
    library_path = find_library()
    lib = ctypes.CDLL(library_path)
    callback_type = ctypes.CFUNCTYPE(
        ctypes.c_int, ctypes.POINTER(ctypes.c_short), ctypes.c_int, ctypes.POINTER(Event)
    )
    blocks = []
    phone_events = []
    word_events = []
    clause_starts = []

    @callback_type
    def receive(samples, count, events):
        if samples and count:
            blocks.append(ctypes.string_at(samples, count * ctypes.sizeof(ctypes.c_short)))
        if not events:
            return 0
        index = 0
        while events[index].type != 0:
            event = events[index]
            time = event.audio_position / 1000 + LEAD
            if event.type == 7:
                phone_events.append((time, event.data.phone.decode("ascii", "replace")))
            elif event.type == 1:
                # Text positions include SSML offsets, including break tags.
                begin = event.text_position - 1
                text = SCRIPT[begin:begin + event.length]
                if text:
                    word_events.append({"start": round(time, 3), "word": text})
            elif event.type == 2:
                clause_starts.append(time)
            index += 1
        return 0

    lib.espeak_Initialize.argtypes = (ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_int)
    lib.espeak_SetVoiceByName.argtypes = (ctypes.c_char_p,)
    lib.espeak_SetSynthCallback.argtypes = (callback_type,)
    lib.espeak_Synth.argtypes = (
        ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint, ctypes.c_int, ctypes.c_uint,
        ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p,
    )
    configured_data = os.getenv("MORPHRIG_ESPEAK_DATA")
    if configured_data:
        lib_data = configured_data.encode()
    elif Path(library_path).is_absolute() and (Path(library_path).parent.parent / "share/espeak-ng-data").is_dir():
        lib_data = str(Path(library_path).parent.parent / "share").encode()
    else:
        lib_data = None
    sample_rate = lib.espeak_Initialize(2, 0, lib_data, 0x8001)
    if sample_rate < 1:
        raise RuntimeError("eSpeak NG initialization failed.")
    if lib.espeak_SetVoiceByName(b"en-us+f3") != 0:
        raise RuntimeError("Bundled English America f3 voice is unavailable.")
    lib.espeak_SetParameter(1, 147, 0)    # rate
    lib.espeak_SetParameter(2, 89, 0)     # volume
    lib.espeak_SetParameter(3, 34, 0)     # pitch
    lib.espeak_SetParameter(4, 47, 0)     # pitch range
    lib.espeak_SetSynthCallback(receive)
    ssml = SCRIPT.encode()
    if lib.espeak_Synth(ssml, len(ssml) + 1, 0, 1, 0, 0x1011, None, None) != 0:
        raise RuntimeError("eSpeak NG synthesis failed.")
    lib.espeak_Synchronize()
    lib.espeak_Terminate()
    return sample_rate, b"".join(blocks), sorted(set(phone_events)), word_events, clause_starts


def viseme_for(phone):
    phone = phone.lstrip("',")
    if not phone or phone.startswith("_"):
        return "rest"
    if phone in {"m", "p", "b", "m-"}:
        return "closure"
    if phone in {"f", "v"}:
        return "labiodental"
    if phone in {"T", "D", "l", "l/", "n", "t", "d"}:
        return "tongue_teeth"
    if phone.startswith(("i", "I", "e", "E", "j")):
        return "wide"
    if phone.startswith(("o", "O", "u", "U", "w")):
        return "round"
    if phone.startswith(("a", "A", "V", "@", "3", "0")):
        return "open"
    if phone.startswith(("S", "Z", "tS", "dZ", "r")):
        return "postalveolar"
    return "consonant"


def blend(weighted_poses):
    combined = {}
    for pose, weight in weighted_poses:
        if abs(weight) < .00001:
            continue
        for bone, channels in pose.items():
            values = combined.setdefault(bone, {})
            for key, xyz in channels.items():
                old = values.get(key, (0, 0, 0))
                values[key] = [round(a + b * weight, 6) for a, b in zip(old, xyz)]
    return combined


def smooth(a, b, t):
    v = max(0, min(1, (t - a) / (b - a)))
    return v * v * (3 - 2 * v)


def find_word(words, word, fallback):
    return next((w["start"] for w in words if w["word"].lower() == word), fallback)


def schedule(phones, words, duration):
    focus_to_relief = find_word(words, "there", duration * .48)
    gate = find_word(words, "gate", duration * .77)
    together = find_word(words, "together", duration * .91)
    dropping = find_word(words, "dropping", duration * .23)
    breathe = find_word(words, "breathe", duration * .39)
    beats = {
        "brace": find_word(words, "hold", .42),
        "scan": dropping,
        "reassure": breathe,
        "relief": focus_to_relief,
        "point_gate": gate - .33,
        "resolve": together - .12,
    }
    timed = [(0, "rest")] + [(t, viseme_for(phone)) for t, phone in phones] + [(duration, "rest")]
    timed.sort()
    samples = []
    phone_index = 0
    for frame in range(round(duration * FPS) + 1):
        t = frame / FPS
        while phone_index + 1 < len(timed) - 1 and timed[phone_index + 1][0] <= t + .028:
            phone_index += 1
        onset, active = timed[phone_index]
        previous = timed[max(0, phone_index - 1)][1]
        release = smooth(onset - .028, onset + .027, t)
        articulation = .81 if active in ("wide", "open") else .88
        concern = smooth(.4, 1.15, t) * (1 - smooth(focus_to_relief - .2, focus_to_relief + .28, t))
        confidence = smooth(focus_to_relief - .18, focus_to_relief + .42, t)
        focus = (1 - confidence) * .40
        expression_lip = .30 if active == "closure" else 1
        expression = blend(
            [(EXPRESSIONS["concern"], .61 * concern),
             (EXPRESSIONS["confidence"], .86 * confidence),
             (EXPRESSIONS["focus"], focus)]
        )
        for channel_name in ("lip_corner.L", "lip_corner.R", "lip_lower"):
            if channel_name in expression:
                expression[channel_name] = blend([({channel_name: expression[channel_name]}, expression_lip)]).get(channel_name, {})
        blink_amount = 0
        for blink in (.28, dropping + .41, breathe - .25, focus_to_relief + .43, gate + .28, duration - .20):
            blink_amount = max(blink_amount,
                               smooth(blink - .085, blink, t) * (1 - smooth(blink, blink + .135, t)))
        for side in ("L", "R"):
            for bone in ("lid_upper", "lid_lower"):
                name = f"{bone}.{side}"
                if name in expression:
                    expression[name] = blend([({name: expression[name]}, 1 - blink_amount)]).get(name, {})
        blink_pose = {f"{name}.{side}": value for name, value in CLOSED_EYE.items() for side in ("L", "R")}
        scan = smooth(dropping - .20, dropping + .02, t) * (1 - smooth(breathe - .19, breathe + .1, t))
        point = smooth(gate - .65, gate - .34, t) * (1 - smooth(gate + .47, gate + .77, t))
        yaw = 14 * scan - 15 * point
        pitch = -3.7 * scan + 2.3 * point + .55 * math.sin(t * .88)
        eyes = {
            "eye.L": control(rotation=(pitch, 0, yaw + 1.8)),
            "eye.R": control(rotation=(pitch, 0, yaw - 1.8)),
        }
        pose = blend([(VISEMES[previous], (1 - release) * articulation),
                      (VISEMES[active], release * articulation), (expression, 1),
                      (blink_pose, blink_amount), (eyes, 1)])
        samples.append({"frame": frame, "bones": pose})
    return samples, {name: round(time, 3) for name, time in beats.items()}


def main():
    parser = argparse.ArgumentParser()
    default = Path(__file__).resolve().parents[1] / "audio"
    parser.add_argument("--output", type=Path, default=default)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    sample_rate, raw, phones, words, clauses = synthesize()
    actual = len(raw) / (2 * sample_rate)
    frame_intervals = math.ceil((LEAD + actual + TAIL) * FPS)
    duration = frame_intervals / FPS
    if not 12 <= duration <= 18:
        raise RuntimeError(f"Spoken performance out of range ({duration:.3f} s)")
    samples, beats = schedule(phones, words, duration)
    silence = b"\0\0"
    lead_samples = round(LEAD * sample_rate)
    tail_samples = round(duration * sample_rate) - lead_samples - len(raw) // 2
    with wave.open(str(args.output / "dialogue.wav"), "wb") as output:
        output.setparams((1, 2, sample_rate, 0, "NONE", "not compressed"))
        output.writeframes(silence * lead_samples + raw + silence * tail_samples)
    (args.output / "dialogue.txt").write_text(TRANSCRIPT + "\n", encoding="utf-8")
    alignment = {
        "duration_seconds": duration,
        "sample_rate_hz": sample_rate,
        "frame_rate": FPS,
        "frame_origin": 0,
        "voice": "eSpeak NG formant synthesis, en-us+f3",
        "alignment": "Phoneme and word callbacks from the same synthesis pass that wrote the WAV.",
        "lead_in_seconds": LEAD,
        "rotation": "Degrees, rest-local XYZ Euler",
        "location": "Meters, rest-local XYZ",
        "text": TRANSCRIPT,
        "clause_starts": clauses,
        "word_starts": words,
        "phonemes": [
            {"start": round(time, 3),
             "end": round(phones[index + 1][0] if index + 1 < len(phones) else LEAD + actual, 3),
             "symbol": symbol,
             "viseme": viseme_for(symbol)}
            for index, (time, symbol) in enumerate(phones)
        ],
        "performance_beats": beats,
    }
    # One row per line keeps samples available for editorial diff and inspection.
    partial = json.dumps(alignment, indent=2, ensure_ascii=False)
    frame_lines = ",\n".join("    " + json.dumps(frame, ensure_ascii=False) for frame in samples)
    (args.output / "dialogue_alignment.json").write_text(
        partial[:-2] + ',\n  "frames": [\n' + frame_lines + '\n  ]\n}\n', encoding="utf-8"
    )
    controls = {
        "transform_units": {"rotation": "rest-local XYZ Euler degrees", "location": "rest-local XYZ meters"},
        "expressions": EXPRESSIONS,
        "individual": individual_controls(),
        "viseme_map": {
            "rest": "Silence and phrase breaks",
            "closure": "M, B, P",
            "labiodental": "F, V",
            "open": "AH, AA, schwa and open vowel onsets",
            "wide": "EE, IH, EH and Y onsets",
            "round": "OO, OH and W",
            "tongue_teeth": "TH, L, N, T, D",
            "consonant": "S, Z, K, G, H and remaining consonants",
            "postalveolar": "SH, ZH, CH, J, and R",
        },
    }
    docs = args.output.parent.parent / "docs"
    docs.mkdir(parents=True, exist_ok=True)
    (docs / "face_controls.json").write_text(json.dumps(controls, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Dialogue: {duration:.3f}s, {frame_intervals + 1} poses, {len(phones)} phoneme events")
    print(json.dumps(beats, indent=2))


if __name__ == "__main__":
    main()
