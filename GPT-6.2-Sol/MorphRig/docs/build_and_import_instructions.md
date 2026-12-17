# Build and import

Use Blender 5.1.1 and Unreal Engine 5.8.3 from the supplied environment. Commands below run from the `MorphRig` directory on NixOS.

```bash
./tools/build_linux.sh import
./tools/build_linux.sh package
./build/Linux/Launch.sh -windowed -ResX=1920 -ResY=1080
```

The build script uses the prepared `ue-exec` wrapper. Set `UE_EXEC` to its location if the installation has moved. Import compiles the editor module and runs the Unreal editor Python commandlet. The native utility creates the documented attachment sockets on the imported skeleton. The commandlet imports the base skeletal mesh, two authored mesh LODs, shared-skeleton clips, control poses, PBR maps, original static props and voice audio. It stages the manifests and saves the Range map. The materials use face UV0, textile and ceramic detail UV1, and the packed AO/roughness/metal sets.

Packaging compiles the game and editor targets separately, runs the Linux cook commandlet with workspace-local shader cache and logs, then stages and archives the PAK with AutomationTool. Those steps also work with a read-only prepared engine installation.

The legacy UE FBX importer converts to +X forward and +Z up in centimeters using the exported scene units. Animation files use the same axis options and skeleton at 30 Hz. Blender's animation-only FBXs supply child transforms in meters. Unreal's legacy mesh importer preserves a uniform 100× root binding that maps those transforms to centimeters, while legacy animation import omits the binding on the keyed root and introduces a +90° yaw offset. The import utility restores the matching root scale and rotates both root translation and rotation keys into the bind frame on all 136 native sequences and poses. It converts the four dash root curves to a 200 cm span and configures native root extraction to account for the binding. The skeletal mesh and pawn keep unit object scale. Pose files hold a repeated sample for FBX import and the runtime library exposes them as static poses.

The supplied virtual X11 display returned a Vulkan swapchain error during windowed launch on NVIDIA. Mesa software presentation created a swapchain and crashed during graphics pipeline creation. The normal windowed launch requires a Vulkan-present-capable desktop. Offscreen validation renders on the RTX 5090.

```bash
./build/Linux/Launch.sh -MorphSmoke -MorphShots -RenderOffscreen -ForceRes -ResX=1920 -ResY=1080 -log
./build/Linux/Launch.sh -MorphBench -RenderOffscreen -ForceRes -ResX=1920 -ResY=1080 -log
```

The benchmark records 5 seconds each for one and ten animated instances, with 3 seconds of warm-up per count. It records measured frame time using the platform monotonic clock. Render scale is 100%, dynamic resolution and VSync are disabled, and the project uses Vulkan SM6 with no generated frames. Logs and screenshots are written under `.work/ue/runtime/Saved` by the launcher.

Open `unreal/MorphRig.uproject` with the same Unreal Editor to inspect mesh, materials, skeleton, LODs and individual sequences. Press Play to instantiate the native range and controller.
