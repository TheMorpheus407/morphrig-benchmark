# Facial performance

The face uses 20 deform bones under `head`. The neutral position is the rest pose. All eye directions, expressions and speech are skeletal, with the same pivots at every LOD. Use LOD0 for close inspection. In Blender, the suffix `.L` is the character's left, positive X when facing down −Y. The exported control names use `_L` and `_R`.

## Posing

In the showcase press **F3**, select a tile, then drag the percentage bar to blend from the current clip into the selected expression. Use **Next Page** to reach the second set of controls. **Clear** removes the preview. Press **I** for the spoken performance.

The 42 examples in `export/controls` include six expressions, nine visemes, eleven individual offsets for each side, and five paired mouth controls. The examples correspond to the functions and dictionaries in `source/generators/face.py`. Use the examples as target poses with neutral at zero influence. Each example is an absolute offset from rest. To animate by hand, key the corresponding bones in Pose Mode. Reset selected facial bones with Alt-G and Alt-R before changing to a different absolute pose.

| Control group | Bones and suggested range |
| --- | --- |
| Eyes | Rotate `eye.L` or `eye.R` around local Z to scan to either side, within about 15°. Local X pitches down for positive values. For an 11° downward pitch, accompany it with 4° on `lidUp` and 1.5° on `lidDn` on that side. The up and down look poses include this follow. |
| Lids | For a full blink, rotate `lidUp` +24.3° and `lidDn` −11° about X from rest. The two edges meet over the eyeball. A squint narrows the opening by +8° and −6°. Use the closed pose as the final target when blinking from a squint. |
| Brows and cheeks | Raise or lower `brow` about 5–7 mm along Z. Rotate about Y for inner versus outer brow emphasis. Raising `cheek` by 5 mm and moving it forward 3 mm lifts the soft tissue, freckles and temple trace. |
| Jaw and tongue | An 8.6° pitch on `jaw` gives the open-vowel lower dental arc. Coordinate it with downward travel of `lipD` of up to 14.6 mm. The independent `tongue` moves forward and up for the dental consonants. |
| Lips | The `lipU` and `lipD` bones shape the center. Their left and right counterparts carry the sides. Move `corner.L` and `corner.R` outward and up for a smile, easing each adjacent side toward the same shift. The paired `jaw`, `width`, `pucker`, `funnel` and `closure` examples include the coordinated offsets. |

The presets are `joy` (confident asymmetric smile), `anger`, `concern`, `surprise`, `pain` and `focus`. In speech, preserve the emotional brow, cheek and eyelid pose, soften the corner offsets, and replace the center lip and jaw positions with the target viseme. Stacking several full-strength speech poses can take the lips outside the modeled range.

## Speech keys

| Key | Shape | Reference in the line |
| --- | --- | --- |
| MBP | Lip seal with slight pressure | **m**e, o**p**en |
| FV | Lower lip tucked under upper incisors | **f**or, mo**v**e |
| AA | Open vowel | **o**ne, **I**'ll |
| EE | Wide vowel | k**ee**p, m**e** |
| OO | Rounded vowel and glide | t**wo**, **w**ait |
| TH | Tongue against upper incisors | **th**ree, **th**ere |
| SZ | Narrow dental gap | **s**ignal |
| L | Tongue raised for lateral and related consonants | **l**ane, o**n**e |
| UH | Relaxed central vowel and transitions | unstressed syllables in stabl**e** |

`source/audio/dialogue.wav` is mono, 16-bit PCM at 22,050 Hz. Its 302,820 samples span 412 intervals at 30 fps. In the action, frame 1 is time zero and frame 413 is the endpoint. The transcript and alignment sit alongside the WAV. The alignment JSON records seconds, word onsets, eSpeak phone codes and local viseme names. Word spans run to the next onset. Phone tags `_` and `_:` indicate pauses.

The performance opens with an off-axis glance, grows concerned around “west lane,” refocuses on the countdown at 5.92 s, blinks in the pause, then lifts into relief at “There!” around 8.18 s. The last line adds a small, confident smile. The generator anticipates rounded and bilabial phones by 48 ms and other phones by 31 ms, crossfading according to phone duration. `read(t)` shapes the emotional arc and `pose(...)` controls saccades and blinks.

## Rebuilding the read

With eSpeak NG available in PATH, run the following command from the MorphRig directory.

```sh
nix-shell -p espeak-ng --run 'python3 source/generators/speech.py'
```

Alternatively, pass the path of a local `libespeak-ng.so` to `speech.py`. The script renders the original English text with the built-in `en-us+f3` voice, receives word and phone events in the same synthesis pass and writes all three audio files. No cloned voice, recorded performance, model download or cloud service is required. The exact read uses eSpeak NG 1.52.0.1. If changing text or synthesis parameters, review the new duration, adjust the body and gaze beats, and rebake the dialogue action before reimporting.
