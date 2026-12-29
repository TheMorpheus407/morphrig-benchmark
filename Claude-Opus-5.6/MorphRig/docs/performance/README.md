# Frame times

Measured on the reference host with the delivered packaged client (Development configuration):

| Operatives | Average | Median frame | 99th percentile | Longest frame | Frames over 16.67 ms |
|---:|---:|---:|---:|---:|---:|
| 1 | 517 fps | 1.8 ms | 4.6 ms | 8.6 ms | 0 of 10342 |
| 10 | 402 fps | 2.4 ms | 5.1 ms | 8.6 ms | 0 of 8042 |

* 1920×1080, 100 % resolution, no upscaling and no generated frames, V-Sync and frame limit off
* 8 s warm-up, then 20 s sampled. The main character runs, turns and fires. The other nine run their own programme of attacks, casts and travel.
* All characters use the full animation path (ground traces, IK, face, secondary motion) and the automatic LOD.
* Rendered offscreen (`-RenderOffscreen`), so the time to present to a monitor is not included.
* The machine was not idle: the load average was 14 just before the run, partly from the preceding tests.

Command: `MorphRig.sh -RenderOffscreen -ResX=1920 -ResY=1080 -ForceRes -windowed -MorphPerf=<folder>`

Files: `frame_times_*.csv` (every frame: total, game thread, render thread, RHI thread, GPU), `summary.json`, `host.json` (CPU, RAM, GPU, driver, texture memory).
