# Virtual-display launcher

Run `tools/run_showcase.sh --virtual-display` to open the packaged Unreal viewport on an X11 display that lacks a Vulkan presentation surface. The main launcher selects this path automatically on a virtual X framebuffer. Use `--native-window` for direct Vulkan presentation on a desktop with GPU-backed X11 or Wayland.

The virtual-display window uses the same keyboard shortcuts and clickable inspector as the direct client. Click the viewport to give it focus. Closing the window exits the standalone game. The default Unreal rendering resolution is 1280 × 720. For a larger source frame, pass `-ResX=1920 -ResY=1080` to the launcher and enlarge the viewer window.

The game renders on the GPU using `-RenderOffscreen`. An opt-in viewport callback sends the current game frame and HUD as a JPEG at up to 30 updates per second. The viewer forwards key press, release, text entry and pointer clicks to the running game's input handlers. Audio runs through Unreal's regular output device. The local window uses Python 3, Pillow and Tk. The prepared Nix host includes the matching Tk extension in its store. Direct Unreal presentation does not load this viewer.

Each launch creates a private session beneath `.work/display_fallback`. The latest frame and pending input batches share this directory. The launcher cleans it when the window closes. The standalone frame-time reports use direct offscreen rendering with the display callback disabled.
