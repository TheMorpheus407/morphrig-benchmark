# Verification records

All produced by the delivered packaged client or the delivered `.blend`, on the reference host.

| File | What it is | How to reproduce |
|---|---|---|
| `selftest.txt` | behaviour self-test of the packaged client: inventory, states, interrupts, priorities, exactly-once markers, root motion, ground contact on flat floor, 20 deg ramp and 20 cm steps, aim accuracy, LODs | `build/Linux/MorphRig.sh -RenderOffScreen -benchmark -fps=60 -MorphTest -MorphExit` |
| `inputtest.txt` | injected key presses and panel clicks, including channel interrupt, aiming and firing while moving, reset, speech, searching and stepping through all 96 entries | same with `-MorphInputTest` |
| `showcase_trace.txt` | state and event trace of the deterministic showcase sequence | `-MorphShowcase -MorphExit` |
| `animation_checks.txt` | inventory, clip validation (slip, floor, seams, twist) and hand/body penetration from Blender | `tools/check_inventory.py`, `validate_animations.py`, `check_penetration.py` |
| `clean_rebuild.txt` | the project rebuilt from source inputs alone, and what matched | the steps in `../build_and_import_instructions.md` |

The performance sample is in `../performance/`.
