# Known issues and limits

Honest list of what is weaker than it should be. Measured values come from `docs/verification/`.

## Look

* The style is stylised, procedurally built, not sculpted. Skin has no pore or wrinkle detail, the hair is solid
  sculpted locks (no strands or hair cards), and the neck reads slender.
* Facial expressions are readable but restrained, mostly because the brows are painted on a smooth surface and
  there are no wrinkle maps. Judge them in the face close-up; they cannot be read in the top-down view.
* The inside of the mouth is lit by a small emissive lift, because the real interior would render black. The
  tongue is clearly visible only in `vis_TH`, `vis_DD` and open shapes.
* LOD2 (meant for small screen sizes) has a visibly simpler face and drops small non-team details.
* At the charge hold pose the charge orb is behind the body from some front views.
* The shoulder guard is rigid and follows the upper arm. Lying on the back and at the release of the directional
  cast, part of it sinks into the shoulder.
* With the thumb held close to the hand, its base ring passes slightly into the palm and leaves a small notch at the
  thumb web, visible in a hand close-up.
* The melee trail is a simple streak effect.

## Motion

* There are walk and run start/stop only for forward running (`start_f`, `stop_f`). Starting or stopping a
  **walk**, or moving in other directions, is a 0.2 s blend; feet settle with about 2 to 3 cm of slide.
* **Stepping down** 20 cm steps: for a few frames after a foot comes down it can hover (up to about 12 cm above
  the lower tread) or dip about 5 cm. Climbing steps and the 20 degree ramp stay within about 6 cm.
* Floor poses (prone, sleep, dead, knockdown, get-up) are authored for flat ground. On the ramp or the steps
  they can float or clip; foot IK is only applied to upright states.
* Melee swings are deliberately snappy: single frames turn the sword arm up to 115 to 120 degrees. At 30 fps
  one frame of the finisher can look like a jump.
* Worst floor penetration in the authored clips is about 18 mm (`knockdown_back`), 13 mm (`death_front`),
  10 mm (walk side steps).
* Death during a jump plays the floor death while the capsule is still falling.
* Ponytail: a small spring simulation with only a head collider; it can touch the collar or back plate in
  strong bends.
* The blink distance is fixed at 400 cm (no target picking).
* Hand and forearm penetration is checked by script against the head, the torso and the legs (the legs as tapered
  capsules, so that part is approximate). What remains is a 12 to 13 mm brush against a leg in `sleep_end`,
  `death_back` and `dialogue`. Armour plates and belt items are not checked, and fingers can graze them in crouched
  and lying poses.

## Rig and pipeline

* IK/FK matching is exact for joint positions; an FK arm pose with free upper-arm roll (for example in the walk)
  changes by about 12 degrees of roll when converted to pole-vector IK.
* Event markers, travel speeds and contact spans live in the clip table inside the .blend; editing a clip's
  timing means updating that table too (see `rig_usage.md`).
* `build_operative.py` regenerates the .blend from scratch and discards hand edits.
* The animation controller is native C++ rather than an Animation Blueprint graph, so it cannot be inspected or
  tuned as a node graph in the editor.
* The import script empties the editor's "imported from" records, so that the shipped assets do not name the build
  machine's folders. **Reimport** on an asset therefore asks for the file; rebuild with
  `tools/build_linux.sh --import` instead.

* UVs: the mouth interior (about 2 % of its island) and a few texels of the head island overlap themselves. It does
  not show with the delivered textures but would matter if new detail were baked onto those spots.

## Speech

* The voice is synthetic (a public single-speaker text-to-speech model trained on public domain LibriVox
  recordings). It is intelligible but has a flat delivery; the acting is carried by the face and body.
* Lip sync uses the synthesiser's phoneme timings with 14 visemes; fast consonants blend into each other.

## Platform

* Only the Linux x86-64 client was built and run. Windows was not built or tested.
* The client was run offscreen on the reference host (RTX 5090). **No person has used it in a window**, and the
  sandbox had no display the GPU could present to. Keyboard, mouse and panel handling were checked by injecting
  key events into the player controller and pointer and text events into the panel widgets
  (`-MorphInputTest`), which covers everything above the operating system's own input layer.
* Because of that, mouse feel (orbit speed, aim dragging, focus moving between the search box and the game) has
  not been tuned by hand.
* Performance was sampled off screen on a shared, busy machine, and frame time follows CPU contention. With the
  machine about three times oversubscribed, ten instances averaged 59.5 fps and 42 % of frames took longer than
  16.7 ms (see `performance/README.md`). Frame times in a window, with a compositor and presentation, were not
  measured.
