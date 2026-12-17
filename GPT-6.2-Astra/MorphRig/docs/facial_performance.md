# Facial performance

The original line runs 14.787 seconds. The first word and source frame 1 both begin at 0 seconds. The 30 Hz performance extends to frame 445, the first sample boundary after the voice ends. The mono 22.05 kHz, 16-bit PCM master is in `source/audio/dialogue.wav`.

| Control | Contact or silhouette | Example from the line |
|---|---|---|
| V_MBP | Close the lips together | **b**ack, **p**ulse |
| V_FV | Raise the lower lip to the upper incisors | **f**ive |
| V_AA | Separate lips and open the jaw | b**a**ck |
| V_EE | Widen the mouth and draw back the corners | **ea**st |
| V_OO | Round and project the aperture | h**o**ld |
| V_TH | Bring the tongue toward the teeth or alveolar ridge | **th**e, **l**ane |
| V_C | Narrow the opening for frication and other consonants | **s**table |
| rest | Return the speech shapes to zero during pauses | the pause after “Wait” |

The seven `V_` controls are compound sculpted shapes. Independent `JawOpen`, `LipSeal`, `LipWide`, `Pucker`, `Funnel`, and `TongueTip` controls support direct edits. Blink, squint, brow, cheek and mouth-corner controls have separate left and right channels. Anatomical left carries suffix `_L`. Each eye has an independently rotatable bone. Expressions and speech shapes can be combined. The neutral and six expression presets are in `source/generators/expressions.json`.

The performer raises the left palm on “Wait,” scans the lane and looks toward the relay. Both hands approach the forearm console on “bring the network back.” The synthetic voice pauses after “back.” The head lifts and the brows and corners soften on “There” at 6.79 seconds. The left hand indicates the second pulse, then opens on “Five clean bars.” The final gesture opens the lane and returns to readiness.

Select the body action `dialogue` together with the mesh's shape-key action `FACE__dialogue`. The source rig's clip picker pairs them. The body action carries eye direction, head, torso, hand and secondary movement. The shape action carries speech and expression. `dialogue_alignment.json` lists word starts, phoneme symbols, the selected viseme, and intervals in audio seconds. `dialogue_face.json` gives the exact sampled weights, with omitted weights equal to zero. The shape attack leads the sound by up to 47 ms to anticipate consonants and permit coarticulation. The dental onset between “on” and “relay” identifies the unstressed “the” coalesced by the synthesizer's word events.

The speech generator uses the local eSpeak NG `en-us+f3` preset. Run `nix-shell -p espeak-ng --run 'python3 source/generators/voice.py'` from the MorphRig directory to regenerate speech and alignment. Run `python3 source/generators/face_score.py` after changing alignment or facial timing, then rebuild the Blender source and exports.
