"""Compare the authored clip table with required_animations.csv.

    blender -b source/Operative.blend -P tools/check_inventory.py -- path/to/required_animations.csv"""
import csv
import json
import sys

import bpy

path = sys.argv[sys.argv.index("--") + 1]
table = {c["id"]: c for c in json.loads(bpy.data.texts["morphrig_clips.json"].as_string())}
rows = list(csv.DictReader(open(path)))
problems = []
for r in rows:
    c = table.get(r["id"])
    if c is None:
        problems.append("missing " + r["id"])
        continue
    if c["form"] != r["form"]:
        problems.append("%s form %s != %s" % (r["id"], c["form"], r["form"]))
    if c["root"] != r["root_movement"]:
        problems.append("%s root %s != %s" % (r["id"], c["root"], r["root_movement"]))
    if r["duration_seconds"] != "pose":
        lo, hi = [float(x) for x in r["duration_seconds"].replace("–", "-").split("-")]
        if not lo - 1e-6 <= c["duration"] <= hi + 1e-6:
            problems.append("%s duration %.3f outside %s" % (r["id"], c["duration"], r["duration_seconds"]))
    for name in (r["id"], "BAKE_" + r["id"]):
        if name not in bpy.data.actions:
            problems.append("no action " + name)
extra = sorted(set(table) - {r["id"] for r in rows})
print("required", len(rows), "authored", len(table), "extra", extra)
for p in problems:
    print("PROBLEM", p)
print("INVENTORY_OK" if not problems else "INVENTORY_FAILED")
