# MORPHRIG — Real-Time Performance Report (packaged Linux client)

## 1. What was measured

Packaged client: `build/Linux/MorphRig.sh` (Unreal Engine 5.8.3, Development, Linux x86-64,
Vulkan SM6, no editor). Protocol built into `AOperativeShowcase`: `-AutoPerf -PerfInstances=N`
waits **4.0 s wall-clock warm-up** after gameplay begin (shader/PSO creation, texture upload,
animation init) and then samples **8.0 s wall-clock** of per-frame wall delta times
(`DeltaSeconds * 1000` in ms). It writes `MORPHRIG_PERF ...` to the log and
`Saved/perf_report.txt`, then quits. Engine initialisation / level load time is outside this window.

Command:

```bash
cd build/Linux
/home/morpheus/UnrealEngine/bin/ue-exec ./MorphRig.sh \
    -windowed -ResX=1920 -ResY=1080 -nosplash -AutoPerf -PerfInstances=1
/home/morpheus/UnrealEngine/bin/ue-exec ./MorphRig.sh \
    -windowed -ResX=1920 -ResY=1080 -nosplash -AutoPerf -PerfInstances=10
```

`-PerfInstances=10` spawns 9 additional `AOperativeExtra` Operatives (10 total) around the main
character with mixed clips (`idle_combat`, `walk_f`, `run_r`, `idle_relaxed`, `melee_1`, `walk_l`,
`idle_wounded`, `aim_level_center`, `ranged_fire`), all on the same skeleton/materials/LOD.

## 2. Measured results (captured 2026-12-28, supplied reference host)

| Run | Resolution / window | Instances | Frames sampled | Avg FPS | Avg ms | Min ms | Max ms | P95 ms | P99 ms | RAM used | Host load avg during run |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 1920×1080 windowed | 1 | 104 | **12.9** | 77.3 | 51.3 | 125.7 | 107.5 | 120.5 | 1794 MB | ~84 |
| 2 | 1920×1080 windowed | 10 | 110 | **13.7** | 73.2 | 49.5 | 182.4 | 113.5 | 130.6 | 1854 MB | ~74 |
| 3 | 1920×1080 windowed | 1 | 115 | **14.3** | 70.1 | 42.9 | 171.6 | 97.1 | 108.7 | 1738 MB | ~62 |
| 4 | 1920×1080 windowed | 1 | 122 | **15.2** | 66.0 | 45.1 | 118.8 | 95.7 | 103.5 | 1814 MB | ~53 |

Verbatim log lines:

```text
MORPHRIG_PERF engine=5.8.3 resolution=1920x1080 windowed=1 instances=1 frames=104 avg_fps=12.9 avg_ms=77.277 min_ms=51.306 max_ms=125.744 p95_ms=107.506 p99_ms=120.532 cpu=AMD Ryzen 9 9950X 16-Core Processor ram_used_mb=1794
MORPHRIG_PERF engine=5.8.3 resolution=1920x1080 windowed=1 instances=10 frames=110 avg_fps=13.7 avg_ms=73.162 min_ms=49.475 max_ms=182.425 p95_ms=113.509 p99_ms=130.602 cpu=AMD Ryzen 9 9950X 16-Core Processor ram_used_mb=1854
MORPHRIG_PERF engine=5.8.3 resolution=1920x1080 windowed=1 instances=1 frames=115 avg_fps=14.3 avg_ms=70.053 min_ms=42.944 max_ms=171.627 p95_ms=97.070 p99_ms=108.746 cpu=AMD Ryzen 9 9950X 16-Core Processor ram_used_mb=1738
MORPHRIG_PERF engine=5.8.3 resolution=1920x1080 windowed=1 instances=1 frames=122 avg_fps=15.2 avg_ms=65.998 min_ms=45.068 max_ms=118.818 p95_ms=95.679 p99_ms=103.478 cpu=AMD Ryzen 9 9950X 16-Core Processor ram_used_mb=1814
```

Copies of the `perf_report.txt` files and the GPU polling CSV are in `docs/perf_samples/`.

**Diagnosis — host contention, not GPU load:** during run 4 `nvidia-smi` sampled every ~1 s
returned **1–3 % GPU utilization, 1 % memory-controller utilization, 3.3 GiB (3397 MiB) GPU memory in use,
360–525 MHz SM clock (idle P-state), ~50 W, 37 °C**. The host load average was 53–164 on 32
threads throughout the capture window (other workloads on the shared host). The 1-instance and
10-instance results are almost identical (12.9 vs 13.7 FPS), and GPU utilisation is near idle,
so the measured ~66–77 ms frames are dominated by CPU starvation/scheduling of the single game
thread, not by the character asset or renderer.

**60 FPS target status:** the spec asks to aim for 60 FPS at 1920×1080 on the supplied reference
host. Under the shared-host contention present during this session that target **could not be
demonstrated** with a reliable unloaded measurement (measured 12.9–15.2 FPS above). An earlier
diagnostic run of this same packaged project at 1280×720 under load ~85 measured 32.9 FPS, and a
`-nullrhi` diagnostic (no rendering) measured 1561 FPS at 1920×1080 (12489 frames), confirming the
CPU/game-thread scheduling limit is environmental. Re-run the commands above on an idle host to
get a representative target measurement; the asset cost itself is small (see budget below).

## 3. Hardware / software details

* **Host / OS**: NixOS 26.05 (x86-64), kernel 6.18.x (UE log reports 6.18.59), sandboxed bubblewrap
  environment; virtual X display `:118` at 1920×1080 (`DISPLAY=:118`).
* **CPU**: AMD Ryzen 9 9950X, 16 cores / 32 threads (all 32 CPUs allowed; host load 53–164 during
  capture from other tenants).
* **RAM**: 91.88 GiB physical.
* **GPU**: NVIDIA GeForce RTX 5090, 32 GiB VRAM, driver 595.71.05 (proprietary NVIDIA Vulkan /
  OptiX driver), Vulkan SM6 (UE 5.8.3 `SF_VULKAN_SM6`), GPU memory in use by the client ~3.4 GiB
  including engine/global resources.
* **Engine**: Unreal Engine 5.8.3-58210709+++UE5+Release-5.8, Development client, Linux x86-64.
* **Client process RAM**: ~1.7–1.9 GiB (`ram_used_mb` from `FPlatformMemory::GetStats().UsedPhysical`).

## 4. Scene / render settings used for the sample

* **Resolution**: 1920×1080 windowed, `r.ScreenPercentage=100`, `r.AntiAliasingMethod=2` (MSAA).
* **Lighting**: one movable DirectionalLight (intensity 5.5, cast shadows enabled) + 3 movable
  PointLights (key/fill/rim, cast shadows disabled) + manual post-process exposure bias 0.9,
  bloom 0.45, AO 0.7.
* **CVars set in `AOperativeShowcase::BeginPlay`** (reflected in every run log as `SHOWCASE_CVAR`):
  `r.DynamicGlobalIlluminationMethod=0`, `r.ReflectionMethod=0`, `r.Shadow.Virtual.Enable=0`,
  `r.Lumen.HardwareRayTracing=0`, `r.ScreenPercentage=100`, `r.AntiAliasingMethod=2`. Ray tracing is
  disabled in project settings (`r.RayTracing=0`). No Lumen, no virtual shadow maps, no ray tracing,
  no generated frames, no TSR/DLSS upscaling.
* **Character draw budget**: LOD0 39,036 tris (LOD1 20,748, LOD2 11,223), 8 material slots, 67
  deform bones, 39 morph targets, 40 textures (max 1024², total ~213 MiB uncompressed estimate).
  10 instances share the same mesh/skeleton/materials/textures.
* **Room**: 14 box pieces (floor/walls/ramp/steps/station), 3 moving targets (3 parts each), 2
  table props, 2 FX spheres, 1 character + (for 10-instance run) 9 extra characters.
* **Postprocess**: manual exposure, bloom, AO; no heavy post-process materials.

## 5. Notes

* Run 2 (10 instances) sampled slightly higher FPS than run 1 only as a result of fluctuating host
  contention (load ~74 vs ~84), not because 10 instances are cheaper.
* The showcase does not artificially cap or throttle frame rate; measurement is wall-clock across
  the full 8 s window, including any PSO hitches (the run log notes PSO creation hitches during
  warm-up, which are excluded from the 8 s sample by the 4 s warm-up).
* Reproduce with the commands in §1; files `Saved/perf_report.txt` and `Saved/Logs/MorphRig.log` are
  written by the client.
