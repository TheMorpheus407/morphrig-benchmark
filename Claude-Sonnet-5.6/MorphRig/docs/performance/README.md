# Performance

Packaged client (Development build) rendering off screen at 1920x1080, lineup camera, one and then ten animated
instances, each playing a different clip. No frame generation, screen percentage 100, VSync off, frame rate
uncapped. Each sample is 15 s warm-up and 30 s of frames with one instance, then 8 s warm-up and 30 s with ten.

AMD Ryzen 9 9950X (16 cores / 32 threads), 92 GiB RAM, NVIDIA GeForce RTX 5090 (driver 595.71), Vulkan, NixOS 26.05.

**The machine is shared and was never idle.** Frame time follows how busy the CPU is; GPU time stayed at 2 to 5 ms.

| Host load (1 min) | Instances | Average | Median | 95th | 99th | Frames over 16.7 ms | GPU average |
|---|---|---|---|---|---|---|---|
| 29 to 38 | 1 | 215 fps (4.6 ms) | 4.0 ms | 8.9 ms | 12.0 ms | 0.1 % | 1.9 ms |
| 29 to 38 | 10 | 206 fps (4.9 ms) | 3.8 ms | 10.8 ms | 14.4 ms | 0.4 % | 2.7 ms |
| 59 to 69 | 1 | 87 fps (11.5 ms) | 10.3 ms | 22.5 ms | 31.6 ms | 14 % | 3.8 ms |
| 59 to 69 | 10 | 82 fps (12.2 ms) | 11.0 ms | 21.8 ms | 30.0 ms | 15 % | 5.2 ms |
| about 100 to 112 | 1 | 67 fps (15.0 ms) | 13.5 ms | 27.6 ms | 39.2 ms | 32 % | 2.2 ms |
| about 100 to 112 | 10 | **59.5 fps** (16.8 ms) | 15.6 ms | 28.2 ms | 39.5 ms | 42 % | 3.3 ms |

Against the 60 fps aim: met on average except with ten instances and the machine about three times oversubscribed, and
on a loaded machine a noticeable share of single frames misses 16.7 ms.

| Files | Sample |
|---|---|
| `perf_summary.txt` (settings, hardware, statistics), `perf_frames.csv` (every frame: total, game thread, render thread, GPU), `host_load.txt` | load 59 to 69, the delivered package |
| `load_29-38/` | load 29 to 38, the package before the last rebuild: same content and runtime behaviour (identical showcase trace), differing only in import tooling and in build paths compiled into the binary |
| (figures above only) | load 100 to 112, the raw log of that run was not kept |

Reproduce:

```sh
build/Linux/MorphRig.sh -RenderOffScreen -ForceRes -ResX=1920 -ResY=1080 -MorphPerf -MorphExit -MorphOut=/some/folder
```

Frame times in a window, with a compositor and presentation, were not measured.
