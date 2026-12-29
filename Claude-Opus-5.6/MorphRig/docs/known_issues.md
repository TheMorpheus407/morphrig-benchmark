# Known issues

## Not verified on this machine

* **Window on a monitor.** All tests ran the packaged client offscreen, because the virtual display of the build environment cannot present Vulkan images. Clicks, keys, mouse drag and wheel were tested as real interface events. A visible window, full screen and a physical mouse were not.
* **Audible sound.** No audio device was available. With a null output device the voice plays, stops on interruption and stays within 0.02 s of the lips.
* **Other machines.** Only an RTX 5090 with driver 595.71 was tested. Vulkan Shader Model 6 is required. Windows was not built. The code uses no Linux-only function.

## Self-test

All 748 cases pass (`self_test_report.txt`). What the limits allow, and what therefore remains visible if you look for it:

* On the 20 cm steps the sole of a planted foot stays within 1.6 cm of the tread, the toe tip reaches at most 0.1 cm into a riser. On the 20° ramp the largest gap is 2.8 cm. The sole goes at most 1.6 cm below the ground, and a planted foot slides at most 0.4 cm per frame there. On flat ground it does not slide.
* Running down the steps, the foot stamps onto the next tread within two frames. That is the fastest leg movement of the character.

## Animation

* Floor clips (falls, get-ups, sleep, deaths) are played without foot IK. In a few transition frames a finger dips into the floor by about 1 cm (`death_back`, `getup_front`, `prone_front`). Nothing else goes more than 8 mm below the floor.
* Hand, elbow and finger contacts with the own thigh of 1 to 3 cm remain for one to three frames in `getup_front`, `getup_back`, `sleep_end`, `deploy` and `respawn`.
* Planted hands in `getup_front` and `deploy` bend the wrist to about 100°, slightly more than a relaxed wrist allows.
* `turn_*` contains exactly 90°. For other angles (50° to 120°) the actor turns by the needed amount and the planted foot is corrected by the foot lock.
* A knock-up always lands on the back. Face-down landings come from `knockdown_front`.
* In `pivot_*` and `turn_*` the baked feet move by up to 2.3 cm per frame. In Unreal the foot lock removes this, in Blender it is visible.
* On stairs the character slows to 62 % and shortens its stride, otherwise a step would be longer than the leg can reach.

## Model and rendering

* Hair consists of solid strand strips. Very close up, the edges of the strips and the lashes look hard.
* LOD 2 simplifies fingers, ears and lids. It is meant for gameplay distance, not for the face camera.
* Skin pores and fabric are painted into textures. There is no separate high-resolution sculpt.
* The voice is synthetic. Its quality is that of the free voice model.
* The packaged client is a Development build. Its program file contains the source folder of the build machine in assertion texts. Nothing reads that path. A Shipping build still contains two of these texts.

## Scope

* The blade hit test and the target flashes only demonstrate the markers. Damage, authority and networking are left to the game.
* Opening the Unreal project the first time compiles the C++ modules and shaders.
