# MorphRig dialogue (TTS)

Rebuilds the spoken-performance asset from scratch: `source/audio/dialogue.wav`,
`source/audio/dialogue.txt` and `source/audio/dialogue_alignment.json`.

Engine: Piper TTS 2023.11.14-2 (MIT), voice `en_US-ljspeech-medium` (LJ Speech
dataset, public domain). The Piper binary, the voice model and the bundled
espeak-ng data are downloaded into `_vendor/` on first run and re-downloaded when
missing; nothing is installed system wide.

    cd MorphRig/tools/tts
    python3 make_dialogue.py      # ~2 min, needs python3 + numpy
    python3 make_dialogue.py --target-duration 14.2 --out-dir ../../source/audio

Alignment comes from the rendered audio itself (MFCC + dynamic time warp of
isolated word renders, then energy-envelope refinement); no ASR is used. Piper's
decoder is unseeded, so re-runs are not byte identical - all timings are
re-derived from the new waveform. Licences: Piper MIT, voice public domain.