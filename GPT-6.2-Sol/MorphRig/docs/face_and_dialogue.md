# Face and dialogue

Tessera’s face is an original, bone-driven mesh built by `source/generators/face.py`. The head uses joined lip, lid and socket loops. Teeth, tongue, brows, irises, ears and swept hair are separately weighted components. The packed face atlas carries base color and roughness for all three geometry LODs.

In Blender, select `OperativeRig`, enter Pose Mode and show the **Face** bone collection. Select the controls by name in the Outliner or pose hierarchy. Set pose transforms directly in the Transform panel, or choose a `face_*` action in the Action Editor. The two frames of a face action carry the same pose. Select the `dialogue` action to see the complete performance from frame 1 through frame 412 at 30 fps. Unmute **Dialogue · unmute for playback** in the Video Sequencer to hear the packed audio at frame 1. To return to a neutral face, select the face bones and use **Clear Transform** in Pose Mode, or load `face_neutral`.

Face control actions begin with `face_`. The poses are also available as separate baked FBXs in `export/face/`. Open `face_controls.json` for their exact local transforms. Most face controls point toward the front. Their local +Y travels anteriorly, local +Z rises, and local +X travels toward Tessera’s right. The slanted jaw hinge rotates negatively on local X to lower the jaw. Each upper and lower lid rotates around its eyeball for a blink, and each eye can be posed independently.

| Control | Deformation |
| --- | --- |
| `eye.L`, `eye.R` | Independent look direction in Euler X and Z |
| `lid_upper.*`, `lid_lower.*` | Rotational closure with positional refinement. Left and right blink and squint actions exercise each eye. |
| `brow.*`, `cheek.*` | Individual lift, furrow and cheek raise. Brow furrows use local Y rotation. |
| `jaw`, `tongue` | Jaw hinge and independently movable tongue |
| `lip_upper`, `lip_lower`, `lip_corner.*` | Closure, smile, frown, spread and protrusion. Corner controls combine with rounded-vowel and funnel poses. |

The seven expression actions are neutral, confidence, anger, concern, surprise, pain and focus. Confidence and pain exercise facial asymmetry. There are separate blink, squint, brow, cheek, gaze and smile samples for each side.

## Speech

The 13.700-second English performance was synthesized locally with the bundled `en-us+f3` formant voice in eSpeak NG. The source generator requests phoneme and word callbacks during synthesis. Callback times, the same PCM waveform, 30 fps bone samples and gesture cues are written to `source/audio/`. The performance begins in alert concern, eases while reassuring a teammate, shifts to confidence at “There, the link is steady,” and looks toward the far gate before the final invitation to move together.

| Sample | Assigned phones |
| --- | --- |
| `rest` | Silence and phrase breaks |
| `closure` | M, B, P |
| `labiodental` | F, V |
| `open` | AH, AA, schwa and open vowel onsets |
| `wide` | EE, IH, EH and Y onsets |
| `round` | OO, OH and W |
| `tongue_teeth` | TH, L, N, T, D |
| `consonant` | S, Z, K, G, H and remaining consonants |
| `postalveolar` | SH, ZH, CH, J and R |

Regenerate the WAV, time alignment and control map with `python3 source/generators/speech.py` from `MorphRig/`. The generator uses the available `libespeak-ng`. You can select an alternate installation through `MORPHRIG_ESPEAK_LIBRARY` and set `MORPHRIG_ESPEAK_DATA` to the directory containing `espeak-ng-data`. Re-export the dialogue action after changing its audio or control samples.

Render the speech video with `blender -b source/Operative.blend -P tools/render_face_performance.py -- --size 1024` from `MorphRig/`. The script uses the delivered dialogue action and WAV, then adds captions timed from the alignment.
