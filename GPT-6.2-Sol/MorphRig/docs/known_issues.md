# Known issues and verification limits

- The strongest measured stance interpolation error in the authored Blender motion is 4.13 cm in `sprint_f` at frame 2. The largest measured vertical error is 3.91 cm. Heel/toe roll and runtime ground correction reduce visible drift, and the fastest starts can still show a small contact shift. [Animation validation](animation_validation.md)
- The nine Blender muzzle directions differ from their nominal grid targets by up to 2.94° in yaw and 2.55° in pitch. Runtime aim interpolates between the authored samples. [Animation validation](animation_validation.md)
- The cell and beacon contacts are authored skeletal poses and timed attachment events. The range is a visual contact and animation test with simplified prop collision.
- Windowed interaction remains unverified on the exposed Xvfb display. NVIDIA Vulkan failed during swapchain initialization. A Mesa llvmpipe retry reached swapchain creation and then crashed in the graphics pipeline compiler. The standalone smoke test, screenshots and RTX 5090 measurements used offscreen Vulkan. [Build and import instructions](build_and_import_instructions.md)
