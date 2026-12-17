#!/usr/bin/env python3
"""Verify the MorphRig delivery against SPEC.md without Blender or Unreal.

usage:
    python3 tools/check_delivery.py [--json FILE] [--csv required_animations.csv]

Checks the delivery layout, the 96-entry inventory against required_animations.csv,
the asset limits in docs/material_and_lod_report.json, the skeleton and face
documents, the exported files, the speech assets, the presentation videos, the
third-party manifest and the absence of private absolute paths in the documents.
The Blender-side checks live in tools/check_clips.py, tools/check_geometry.py and
tools/check_uv.py; the Unreal-side checks are described in docs/ue_notes.md.
"""
import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append({"check": name, "ok": bool(ok), "detail": detail})
    print("%-4s %-52s %s" % ("PASS" if ok else "FAIL", name, detail))
    return bool(ok)


def load_json(rel):
    with open(os.path.join(ROOT, rel)) as fh:
        return json.load(fh)


def probe(path):
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                              "stream=codec_type,codec_name,width,height,r_frame_rate",
                              "-show_entries", "format=duration", "-of", "json", path],
                             capture_output=True, text=True, check=True).stdout
        return json.loads(out)
    except Exception as exc:                      # ffprobe missing or unreadable file
        return {"error": str(exc)}


def split_outside(s):
    """Split on ';' that is not inside a parenthetical note."""
    out, cur, depth = [], [], 0
    for ch in s:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        if ch == ";" and depth == 0:
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    out.append("".join(cur))
    return out


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


LAYOUT = [
    "README.md",
    "source/Operative.blend", "source/textures", "source/generators",
    "source/audio/dialogue.wav", "source/audio/dialogue.txt", "source/audio/dialogue_alignment.json",
    "export/Operative.fbx", "export/animations", "export/textures",
    "unreal/MorphRig.uproject", "unreal/Content", "unreal/Source", "unreal/Config",
    "build/Linux",
    "docs/rig_usage.md", "docs/skeleton_and_sockets.json", "docs/animation_manifest.json",
    "docs/animation_state_contract.md", "docs/material_and_lod_report.json",
    "docs/THIRD_PARTY_ASSETS.csv", "docs/build_and_import_instructions.md", "docs/known_issues.md",
    "tools/export_and_bake.py", "tools/build_linux.sh",
    "presentation/turntable.mp4", "presentation/motion_showcase.mp4", "presentation/face_performance.mp4",
]

# events every clip of a family must carry (SPEC.md sections 8 and 9)
REQUIRED_EVENTS = {
    "melee_": ("MeleeHitStart", "MeleeHitEnd", "MeleeRecovery"),
    "ranged_fire": ("Muzzle",),
    "ranged_burst": ("Muzzle",),
    "reload": ("ReloadCellOut", "ReloadCellIn"),
    "deploy": ("DeployAttach", "DeployRelease"),
    "cast_": ("CastRelease",),
    "channel_start": ("ChannelStart",),
    "channel_end": ("ChannelEnd",),
    "channel_interrupt": ("ChannelInterrupt",),
    "charge_start": ("ChargeStart",),
    "charge_release": ("ChargeRelease",),
    "charge_cancel": ("ChargeCancel",),
    "uplink_start": ("UplinkStart",),
    "uplink_end": ("UplinkEnd",),
    "uplink_cancel": ("UplinkCancel",),
    "blink_out": ("BlinkTeleport",),
    "dash_": ("DashStart", "DashEnd"),
    "jump_start": ("JumpTakeoff",),
    "jump_land": ("Land",),
    "land_heavy": ("Land",),
    "death_": ("DeathImpact",),
    "respawn": ("RespawnDone",),
    "dialogue": ("SpeechWord",),
}


def clip_issues(row, c):
    out = []
    if c.get("form") != row["form"]:
        out.append("form %s != %s" % (c.get("form"), row["form"]))
    if c.get("root_motion") != row["root_movement"]:
        out.append("root %s != %s" % (c.get("root_motion"), row["root_movement"]))
    dur = row["duration_seconds"]
    if dur.strip().lower() == "pose":
        if int(c.get("frame_count", 0)) != 1:
            out.append("pose has %s frames" % c.get("frame_count"))
    else:
        lo, hi = (float(x) for x in re.split("[\u2013-]", dur))
        d = float(c.get("duration_s", 0.0))
        if not (lo - 1e-6 <= d <= hi + 1e-6):
            out.append("duration %.3f outside %s" % (d, dur))
    if bool(c.get("loop")) != (row["form"] == "loop"):
        out.append("loop flag %s" % c.get("loop"))
    if int(c.get("sample_rate", 0)) != 30:
        out.append("sample rate %s" % c.get("sample_rate"))
    if not c.get("source_action"):
        out.append("no source action")
    ef = c.get("export_file")
    if not ef or not os.path.isfile(os.path.join(ROOT, ef)):
        out.append("export file %s" % ef)
    if not str(c.get("unreal_asset", "")).startswith("/Game/"):
        out.append("unreal asset %s" % c.get("unreal_asset"))
    if row["id"].startswith("dash_") and abs(float(c.get("root_distance_m", 0.0)) - 2.0) > 0.02:
        out.append("dash distance %s" % c.get("root_distance_m"))
    names = [e["name"] for e in c.get("events", [])]
    for key, need in REQUIRED_EVENTS.items():
        if row["id"] == key or (key.endswith("_") and row["id"].startswith(key)):
            for n in need:
                if n not in names:
                    out.append("missing event %s" % n)
    if row["id"] == "ranged_burst" and names.count("Muzzle") != 3:
        out.append("burst has %d Muzzle markers" % names.count("Muzzle"))
    if row["id"] == "dialogue" and names.count("SpeechWord") < 20:
        out.append("dialogue has %d SpeechWord markers" % names.count("SpeechWord"))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=None)
    ap.add_argument("--csv", default=os.path.join(os.path.dirname(ROOT), "required_animations.csv"))
    a = ap.parse_args()

    # ---- layout ----------------------------------------------------------
    missing = [p for p in LAYOUT if not os.path.exists(os.path.join(ROOT, p))]
    check("layout: every SPEC.md path exists", not missing, ", ".join(missing[:6]))
    bl = os.path.join(ROOT, "build", "Linux")
    check("build/Linux holds the packaged client", os.path.isdir(bl) and
          os.path.isfile(os.path.join(bl, "MorphRig.sh")),
          "%d entries" % (len(os.listdir(bl)) if os.path.isdir(bl) else 0))

    # ---- inventory -------------------------------------------------------
    with open(a.csv, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    man = load_json("docs/animation_manifest.json")
    clips = {c["id"]: c for c in man["clips"]}
    check("inventory: 96 ids, one-to-one with the CSV",
          len(rows) == 96 and set(clips) == {r["id"] for r in rows},
          "csv %d, manifest %d, extra %s" % (len(rows), len(clips),
                                             sorted(set(clips) - {r["id"] for r in rows})))
    bad = []
    for row in rows:
        c = clips.get(row["id"])
        if c is None:
            bad.append("%s: missing" % row["id"])
            continue
        for issue in clip_issues(row, c):
            bad.append("%s: %s" % (row["id"], issue))
    check("inventory: form / root / duration / events / files", not bad,
          "%d problems %s" % (len(bad), bad[:5]))
    speeds = {k: clips[k].get("nominal_speed_cm_s") for k in ("walk_f", "run_f", "sprint_f")}
    check("nominal speeds 150 / 400 / 650 cm/s",
          speeds == {"walk_f": 150.0, "run_f": 400.0, "sprint_f": 650.0}, str(speeds))
    n_ev = sum(len(c.get("events", [])) for c in clips.values())
    n_names = len({e["name"] for c in clips.values() for e in c.get("events", [])})
    check("event markers present", n_ev > 100 and n_names >= 30,
          "%d markers, %d names" % (n_ev, n_names))
    check("additive clips reference the additive base",
          all(clips[k].get("additive_base") == "additive_base"
              for k in clips if clips[k]["form"] == "additive"), "")

    # ---- asset limits ----------------------------------------------------
    rep = load_json("docs/material_and_lod_report.json")
    for lod in rep["lods"]:
        check("LOD%d triangles within budget" % lod["level"],
              0 < lod["triangles"] <= lod["budget"],
              "%d of %d, %d verts, %d influences" % (lod["triangles"], lod["budget"],
                                                     lod["vertices"], lod["max_influences"]))
    check("material slots <= 8 (character + props)", len(rep["material_slots"]) <= 8,
          "%d: %s" % (len(rep["material_slots"]), ", ".join(rep["material_slots"])))
    try:
        from PIL import Image
        sizes = []
        tdir = os.path.join(ROOT, "source", "textures")
        for f in sorted(os.listdir(tdir)):
            if f.lower().endswith(".png"):
                with Image.open(os.path.join(tdir, f)) as im:
                    sizes.append(max(im.size))
        check("textures on disk <= 4096 px", sizes and max(sizes) <= 4096,
              "%d files, max %d px" % (len(sizes), max(sizes) if sizes else 0))
    except Exception as exc:
        check("textures on disk <= 4096 px", False, "PIL unavailable: %s" % exc)
    check("texture memory estimate reported", rep.get("texture_memory_estimate_mb", 0) > 0,
          "%.1f MB" % rep.get("texture_memory_estimate_mb", 0))

    # ---- skeleton and face -----------------------------------------------
    sk = load_json("docs/skeleton_and_sockets.json")
    cnt = sk["counts"]
    check("skeleton: 102 bones, root first, one root",
          cnt["exported_bones"] == 102 and len(sk["bones"]) == 102 and
          sk["bones"][0]["name"] == "root" and
          sum(1 for b in sk["bones"] if b["parent"] is None) == 1,
          "%d deform, %d socket, %d prop" % (cnt["deform_bones"], cnt["socket_bones"], cnt["prop_bones"]))
    check("skeleton: sockets documented", len(sk["sockets"]) == 9 and
          all(s["name"] in {b["name"] for b in sk["bones"]} for s in sk["sockets"]),
          ", ".join(s["name"] for s in sk["sockets"]))
    check("character height 1.80 m", abs(float(sk["character_height_m"]) - 1.80) < 1e-6,
          str(sk["character_height_m"]))
    fr = load_json("docs/face_rig.json")
    check("face: 31 channels, 7 presets, 11 visemes",
          len(fr["channels"]) == 31 and len(fr["presets"]) == 7 and len(fr["visemes"]) == 11,
          "%d channels, %d presets, %d visemes" % (len(fr["channels"]), len(fr["presets"]), len(fr["visemes"])))

    # ---- Unreal pose fixture ---------------------------------------------
    # tools/ue_expected_poses.json is the fixture the Unreal-side numeric animation
    # check compares the imported takes against; it must point at the same assets as
    # the manifest and cover the 31 face sweeps.
    fix_path = os.path.join(ROOT, "tools", "ue_expected_poses.json")
    if os.path.isfile(fix_path):
        fx = load_json("tools/ue_expected_poses.json")
        fb = {t["id"]: t for t in fx["takes"] if t["kind"] == "body"}
        ff = {t["id"]: t for t in fx["takes"] if t["kind"] == "face"}
        bad = [cid for cid, t in fb.items() if cid in clips and t["unreal_asset"] != clips[cid]["unreal_asset"]]
        bad += [cid for cid, t in ff.items() if t["unreal_asset"] != "/Game/Operative/Face/" + cid]
        check("Unreal pose fixture matches the manifest",
              len(fb) >= 30 and len(ff) == 31 and len(fx["bones"]) == 102 and not bad,
              "%d body takes, %d face sweeps, %d bones%s" % (
                  len(fb), len(ff), len(fx["bones"]), ("; mismatches %s" % bad[:3]) if bad else ""))
    else:
        check("Unreal pose fixture matches the manifest", False, "tools/ue_expected_poses.json missing")

    # ---- exports ---------------------------------------------------------
    adir = os.path.join(ROOT, "export", "animations")
    n_fbx = len([f for f in os.listdir(adir) if f.endswith(".fbx")]) if os.path.isdir(adir) else 0
    n_face = len([f for f in os.listdir(adir) if f.startswith("face_")]) if os.path.isdir(adir) else 0
    check("export/animations: 96 clips + 31 face sweeps + additive base",
          n_fbx == 128 and n_face == 31, "%d fbx, %d face sweeps" % (n_fbx, n_face))
    fbx = os.path.join(ROOT, "export", "Operative.fbx")
    check("export/Operative.fbx present", os.path.isfile(fbx) and os.path.getsize(fbx) > 100000,
          "%d bytes" % (os.path.getsize(fbx) if os.path.isfile(fbx) else 0))
    src_t = sorted(os.listdir(os.path.join(ROOT, "source", "textures")))
    exp_t = sorted(os.listdir(os.path.join(ROOT, "export", "textures")))
    check("export/textures matches source/textures", src_t == exp_t and len(src_t) > 0,
          "%d files" % len(exp_t))
    blend = os.path.join(ROOT, "source", "Operative.blend")
    check("source/Operative.blend present", os.path.isfile(blend) and os.path.getsize(blend) > 1000000,
          "%.1f MB" % (os.path.getsize(blend) / 1e6 if os.path.isfile(blend) else 0))

    # ---- speech ----------------------------------------------------------
    wav = os.path.join(ROOT, "source", "audio", "dialogue.wav")
    pr = probe(wav)
    dur = float(pr.get("format", {}).get("duration", 0.0)) if "error" not in pr else 0.0
    check("dialogue audio 12-18 s", 12.0 <= dur <= 18.0, "%.3f s" % dur)
    al = load_json("source/audio/dialogue_alignment.json")
    check("dialogue alignment and transcript",
          len(al.get("words", [])) >= 20 and bool(al.get("text")),
          "%d words, %d phones" % (len(al.get("words", [])), len(al.get("phones", []))))
    check("dialogue clip covers the audio",
          float(clips["dialogue"]["duration_s"]) >= dur - 0.05,
          "clip %.3f s, audio %.3f s" % (float(clips["dialogue"]["duration_s"]), dur))

    # ---- presentation ----------------------------------------------------
    for name in ("turntable.mp4", "motion_showcase.mp4", "face_performance.mp4"):
        path = os.path.join(ROOT, "presentation", name)
        pr = probe(path) if os.path.isfile(path) else {"error": "missing"}
        if "error" in pr:
            check("presentation/%s" % name, False, pr["error"][:60])
            continue
        v = [s for s in pr.get("streams", []) if s.get("codec_type") == "video"]
        au = [s for s in pr.get("streams", []) if s.get("codec_type") == "audio"]
        d = float(pr.get("format", {}).get("duration", 0.0))
        ok = bool(v) and v[0].get("codec_name") == "h264" and v[0].get("r_frame_rate") == "30/1" and d > 1.0
        if name == "face_performance.mp4":
            ok = ok and bool(au)
        check("presentation/%s" % name, ok,
              "%s %sx%s %s fps, %.1f s%s" % (v[0].get("codec_name"), v[0].get("width"), v[0].get("height"),
                                            v[0].get("r_frame_rate"), d, ", audio" if au else ""))

    # ---- third-party manifest --------------------------------------------
    with open(os.path.join(ROOT, "docs", "THIRD_PARTY_ASSETS.csv"), newline="", encoding="utf-8") as fh:
        tp = list(csv.DictReader(fh))
    missing_files, verified, unverified = [], 0, 0
    for row in tp:
        files = []
        for seg in split_outside(row.get("local_files", "")):
            seg = seg.strip()
            if not seg or seg.lower().startswith("none") or "not shipped" in seg:
                continue
            files.append(seg.split(" (")[0].strip())
        hashes = dict(re.findall(r"(\w[\w.-]*)\s+([0-9a-f]{64})", row.get("sha256", "")))
        for f in files:
            p = os.path.join(ROOT, f)
            if not os.path.exists(p):                 # rows may be relative to the workspace
                p = os.path.join(os.path.dirname(ROOT), f)
            if not os.path.exists(p):
                missing_files.append(f)
                continue
            base = os.path.basename(f)
            suf = [k for k in hashes if base.endswith(k)]
            sub = [k for k in hashes if k in base]
            label = max(suf or sub, key=len) if (suf or sub) else None
            if label is None or not os.path.isfile(p):
                unverified += 1
            elif sha256(p) == hashes[label]:
                verified += 1
            else:
                missing_files.append("%s (sha256 mismatch)" % f)
    check("third-party manifest: rows and local files",
          len(tp) >= 5 and not missing_files,
          "%d rows, %d hashes verified, %d without a hash%s"
          % (len(tp), verified, unverified, (", problems: %s" % missing_files[:3]) if missing_files else ""))

    # ---- documents -------------------------------------------------------
    docs = [os.path.join(ROOT, "README.md")] + [os.path.join(ROOT, "docs", f)
                                               for f in sorted(os.listdir(os.path.join(ROOT, "docs")))
                                               if f.endswith(".md")]
    private = []
    engine = 0
    for d in docs:
        if not os.path.isfile(d):
            continue
        with open(d, encoding="utf-8") as fh:
            txt = fh.read()
        if "/home/candidate" in txt:
            private.append(os.path.relpath(d, ROOT))
        engine += txt.count("/home/morpheus")
    check("documents: no private absolute paths", not private,
          ", ".join(private) if private else "engine path from environment.json appears %d times" % engine)

    n_fail = sum(1 for r in RESULTS if not r["ok"])
    print("\n%d checks, %d failed" % (len(RESULTS), n_fail))
    if a.json:
        with open(a.json, "w") as fh:
            json.dump({"checks": RESULTS, "failed": n_fail}, fh, indent=1)
        print("wrote", a.json)
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
