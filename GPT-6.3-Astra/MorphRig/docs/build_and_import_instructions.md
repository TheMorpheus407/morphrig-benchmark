# Rebuilding the Operative

Run these examples from the `MorphRig` directory. Only the standalone client is needed to play. The included sources were made procedurally and the generated Blender file and Unreal packages are already populated. Work in a copy when regenerating so that hand edits are retained.

The reference tools were Blender 5.1.1 with the bundled Python, NumPy and FBX exporter, Unreal 5.8.3 with the installed Linux SDK, its FHS launcher, FFmpeg 8 and Python 3.13. Source generation and client playback do not need a third-party rig add-on, external body, animation library or voice service. Use the wrapper specified by `environment.json`. Both Linux scripts accept an override in `UE_EXEC`.

## Shortest rebuild from the installed content

```bash
tools/build_linux.sh package
tools/build_linux.sh run
```

This compiles the editor module and game target and uses BuildCookRun for Linux Development. The archive is `build/Linux`. Launching the executable on the supplied NixOS environment requires the provided FHS wrapper. The scripts use the prepared compiler and engine. The client itself uses portable Unreal APIs. No additional platform was built.

## Full generation and import

1. The original audio and its callback alignment are in `source/audio`. Regenerate only if changing the text or synthesis. The exact local eSpeak command and timing mapping are in [face.md](face.md).
2. Generate from primitives and authored motion scores with the commands below. The first command overwrites the generated .blend, maps, FBXs and catalogs. The second runs the read-only deformation checks.

```bash
blender -b --factory-startup --python-exit-code 1 -P tools/export_and_bake.py
blender -b --factory-startup --python-exit-code 1 -P tools/check_motion.py
```

3. Close the Unreal editor while the commandlet writes the project's packages. The clean importer saves the previous Unit, Motion and Controls directories in a uniquely named backup alongside the project. Preserve any custom additions before replacing imported packages.

```bash
tools/build_linux.sh editor
tools/import_unreal.sh
tools/build_linux.sh package
tools/build_linux.sh run -MorphTest -stdout
tools/build_linux.sh run -MorphDemo -stdout
```

The importer uses the legacy FBX factory with animation detection disabled, unit conversion enabled, uniform import scale 1, imported normals and vertex colors, and 30 Hz skeletal tracks. It creates `/Game/Unit/Operative`, explicitly saves `Operative_Skeleton`, adds both custom LODs, sets the five used material slots, imports the WAV and recreates the weave and tangent normal material nodes. Each motion resolves to `/Game/Motion/<id>`. The one-frame pose entries are padded by a duplicate second sample in the interchange FBX for reliable Unreal import. The catalog duration for each of those poses is zero and the controller samples time zero. All other durations are the inclusive sample range minus one, divided by 30.

The CSV, named actions, export paths, event markers and runtime data are connected by `source/generators/catalog.py`. The two JSON catalogs must be identical. Timed events live in that catalog and in Blender action markers. Runtime C++ consumes the catalog alongside the animation sequences. The four moving root tracks are sampled directly by the controller. It applies the translation to the actor and resets the pose root so it cannot double the displacement.

## Publishing a corrected action

From the saved Blender source, use **Bake range to new action** for constrained work. Preserve the take's exact ID and sample count or update the score and catalog to match. An FBX export does not save edits back into the original Blender document.

```bash
blender -b --factory-startup --python-exit-code 1 -P tools/export_and_bake.py -- --publish --only reload
MORPH_CLIP=reload tools/import_unreal.sh
tools/build_linux.sh package
```

Omit `--only reload` to republish all meshes and clips from the saved file. Use `--source` alone to regenerate only the Blender asset, source maps and metadata from the score. The FBX pass creates a temporary deformation armature in the process, changes the copy to centimetres, multiplies rest positions, mesh vertices and translation curves by 100, preserves rotations, strips helper handles and writes each named file. No permanent source or import scaling is required. If a clip timing changes, repeat the full generation and import.

## Presentation

```bash
tools/render_videos.sh
```

The script uses Cycles with the supplied OptiX GPU for the studio lights and the same LOD0 asset. FFmpeg encodes H.264 at 30 fps. The dialogue includes AAC derived from the WAV. The clip counter uses system DejaVu Sans via Fontconfig. Frames under `presentation/frames` are reused for an interrupted render. Move that directory aside before regenerating changed shots. `motion_showcase.mp4` cuts between authored takes and includes an actor-height arc during the voluntary jump. It illustrates the animation library. F4 in the native client exercises blended gameplay combinations.

## File roles

| Source | Responsibility |
| --- | --- |
| `model.py`, `body.py`, `face.py` | Polygon builders, garment cuts, geometric props, facial surfaces, pivots, makeup, hair and facial acting |
| `rig.py`, `handles.py`, `pose_tools.py` | Bind landmarks, analytic two-link solve, volume aids, editing handles and Motion panel |
| `motion.py`, `catalog.py`, `speech.py` | Key score, markers, 30 Hz sampling, hand contacts, secondary links, dialogue synthesis |
| `finishing.py`, `stage.py`, `studio.py` | UVs, procedural maps, mesh reductions, studio lighting, action writing and FBX publication |
| `unreal/Source/MorphRig` | Game mode, animation evaluation, transitions, room, controls, overlay and test runner |
| `docs/validation` | Extracted package, import, action sampling, event and performance evidence |
