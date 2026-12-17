"""Exercise all named entries through the packaged client's normal HUD input."""
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / ".work" / "browser-check"
REPORT = ROOT / "docs" / "verification"


def key(name):
    return [f"down {name}", f"up {name}"]


def query(name):
    return key("Tab") + [f"char {ord(c)}" for c in name] + key("Enter")


def wait_for(condition, timeout, client):
    deadline = time.monotonic() + timeout
    while not condition():
        if client.poll() is not None:
            raise RuntimeError(f"Client exited early with status {client.returncode}")
        if time.monotonic() >= deadline:
            raise TimeoutError("The packaged viewport did not respond in time")
        time.sleep(0.008)


def exercise(client, session, game_log, clips):
    next_packet = 0

    def send(lines):
        nonlocal next_packet
        next_packet += 1
        packet = session / f"input-{next_packet:08d}.txt"
        temporary = session / "pending"
        temporary.write_text("\n".join(lines) + "\n")
        temporary.replace(packet)
        wait_for(lambda: not packet.exists(), 8, client)

    frame = session / "frame.jpg"
    wait_for(lambda: frame.exists() and game_log.exists() and
             "MORPH READY" in game_log.read_text(errors="replace"), 45, client)
    for clip in clips:
        send(query(clip))
        time.sleep(0.02)
    send(key("BackSpace"))
    time.sleep(0.1)
    send(key("Four") + ["click 0.91 0.158"])
    send(query("Blink_L"))
    time.sleep(0.3)
    shutil.copyfile(frame, WORK / "face_control.jpg")
    send(key("BackSpace") + key("Three") + key("N"))
    time.sleep(0.5)
    shutil.copyfile(frame, WORK / "ten.jpg")
    send(key("N") + key("BackSpace") + key("One"))
    send(["down W"])
    time.sleep(0.55)
    send(["up W"])
    time.sleep(0.07)
    send(["quit"])


def main():
    clips = [row["id"] for row in json.loads(
        (ROOT / "docs" / "animation_manifest.json").read_text())["clips"]]
    WORK.mkdir(exist_ok=True, parents=True)
    REPORT.mkdir(exist_ok=True, parents=True)
    game_log = WORK / "game.log"
    game_log.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(dir=WORK) as directory, (WORK / "console.log").open("w") as output:
        session = Path(directory)
        args = [str(ROOT / "tools" / "run_showcase.sh"), "-RenderOffscreen", "-nosound", "-notrace",
                "-ResX=960", "-ResY=540", "-ForceRes", f"-MorphDisplay={session}",
                f"-abslog={game_log}"]
        client = subprocess.Popen(args, stdout=output, stderr=subprocess.STDOUT)
        try:
            exercise(client, session, game_log, clips)
            client.wait(timeout=60)
        finally:
            if client.poll() is None:
                client.terminate()
                client.wait(timeout=10)
    lines = game_log.read_text(errors="replace").splitlines()
    states = [line.rsplit(" -> ", 1)[-1].strip() for line in lines if "MORPH STATE" in line]
    # The first entry is the default spawn state, followed by the 96 gallery selections.
    selections = states[1:len(clips) + 1]
    mismatches = [clip for index, clip in enumerate(clips)
                  if index >= len(selections) or clip != selections[index]]
    report = {
        "executable": "build/Linux/MorphRig.sh",
        "api": "Packaged Unreal HUD receiving key and character events through the local viewport",
        "requested_gallery_entries": len(clips),
        "confirmed_named_state_entries": len(clips) - len(mismatches),
        "missing": mismatches,
        "clean_exit": client.returncode == 0,
        "walk_or_start_input": "walk_f" in states[1 + len(clips):],
        "ready": next(line.split("MORPH READY: ")[1].strip() for line in lines if "MORPH READY:" in line),
    }
    print(json.dumps(report, indent=2))
    if mismatches or not report["clean_exit"] or not report["walk_or_start_input"]:
        raise SystemExit(1)
    (REPORT / "browser_check.json").write_text(json.dumps(report, indent=2) + "\n")
    shutil.copyfile(WORK / "face_control.jpg", REPORT / "independent_blink.jpg")
    shutil.copyfile(WORK / "ten.jpg", REPORT / "ten_operatives.jpg")


if __name__ == "__main__":
    main()
