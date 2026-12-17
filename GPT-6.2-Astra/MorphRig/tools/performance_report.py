"""Summarize completed frame-time samples from the packaged client."""
from pathlib import Path
import csv
import hashlib
import json
import platform
import statistics
import subprocess
import sys

out=Path(sys.argv[1])
def field(path,prefix):
    line=next(s for s in Path(path).read_text().splitlines() if s.startswith(prefix))
    return line.split(":",1)[1].strip()

gpu=subprocess.run(["nvidia-smi","--query-gpu=name,driver_version,memory.total",
                    "--format=csv,noheader,nounits"],text=True,capture_output=True)
binary=Path(__file__).resolve().parents[1]/"build/Linux/MorphRig/Binaries/Linux/MorphRig"
with binary.open("rb") as handle: executable_sha256=hashlib.file_digest(handle,"sha256").hexdigest()
report={
    "executable_sha256":executable_sha256,
    "runtime":"Unreal Engine 5.8.3 packaged Linux Development client, Vulkan SM6",
    "host":{"os":platform.freedesktop_os_release().get("PRETTY_NAME",platform.system()),"kernel":platform.release(),"cpu":field("/proc/cpuinfo","model name"),
            "logical_processors":sum(l.startswith("processor") for l in Path("/proc/cpuinfo").read_text().splitlines()),
            "system_ram_gib":round(int(field("/proc/meminfo","MemTotal").split()[0])/1024**2,2),
            "gpu_name_driver_vram_mib":gpu.stdout.strip()},
    "view":"Front inspection; copies independently evaluate different authored loops",
    "settings":{"resolution":[1920,1080],"screen_percentage":100,"virtual_shadow_maps":False,
                "dynamic_global_illumination":False,"anti_aliasing":"TAA",
                "dynamic_resolution":False,"vsync":False,"frame_generation":False,
                "render_offscreen":True,"warmup_seconds_per_count":4,"sample_seconds_per_count":8},
    "samples":[]
}
for count in (1,10):
    file=out/f"frametimes_{count}.csv"
    with file.open() as f: times=[float(s["frame_ms"]) for s in csv.DictReader(f)]
    ordered=sorted(times)
    def pct(n): return ordered[round(n*(len(ordered)-1))]
    report["samples"].append({
        "instances":count,"file":file.name,"frames":len(times),"measured_seconds":round(sum(times)/1000,4),
        "mean_ms":round(statistics.mean(times),3),"fps":round(1000/statistics.mean(times),2),
        "median_ms":round(statistics.median(times),3),"p95_ms":round(pct(.95),3),
        "p99_ms":round(pct(.99),3),"max_ms":round(max(times),3)
    })
(out/"performance.json").write_text(json.dumps(report,indent=2)+"\n")
