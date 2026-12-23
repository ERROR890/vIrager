"""Stands in for the port, the game and the plugin: writes what they would write.

record.py reads durations from event timestamps, so an 8 s flight is written at once.
"""

import ctypes
import json
import os
import subprocess
import sys
import time
from pathlib import Path

PASS_SECONDS = 8
FRAME_NS = 10_000_000  # 100 FPS

mode = os.environ["FAKE_PORT_MODE"]
run = Path(os.environ["BENCHMARK_RUN_DIR"])
count = int(os.environ["BENCHMARK_PASS_COUNT"])
second = 1_000_000_000


def event(kind, name, at, **more):
    line = {"event": kind, "name": name, "qpc_ticks": at, "qpc_hz": second, **more}
    if kind == "anchor":
        line["position"] = [100.0, 0.0, 10.0]
    with (run / "scenario.jsonl").open("a", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(line) + "\n")


def frames(begin, end):
    path = Path(os.environ["BENCHMARK_FRAME_FILE"])
    new = not path.exists()
    with path.open("a", encoding="ascii", newline="\n") as file:
        if new:
            file.write("qpc_ticks,qpc_hz,swap_chain\n")
        file.writelines(f"{at},{second},0001\n" for at in range(begin, end, FRAME_NS))


def wait_to_be_stopped():
    time.sleep(60)
    sys.exit("the runner did not stop the game")


if mode == "launcher":
    # The engine runs in a child process, which ends with this one: its input closes.
    engine = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
    (run / "engine.pid").write_text(str(engine.pid), encoding="utf-8")
if mode == "no_hook":
    wait_to_be_stopped()
# What virage.dll writes once it is in the game.
# A port that loads virage.dll from its list calls it at once; FAKE_PORT_CALLS=0 plays one
# that does not, so the runner has to load the DLL into it.
if os.environ.get("FAKE_PORT_CALLS") != "0":
    (run / "virage-loaded.txt").write_text("mapped-title call\n", encoding="utf-8")
if mode == "scout":
    # The player closes the game.
    assert os.environ["VIRAGE_SCOUT"] == "1"
    sys.exit(0)
if "FAKE_MODS_DIR_CHECK" in os.environ:
    # The mods folder holds the loader while the game runs.
    print("loader present:", os.environ["FAKE_MODS_DIR_CHECK"], flush=True)
    assert Path(os.environ["FAKE_MODS_DIR_CHECK"]).is_file()
if mode == "silent":
    wait_to_be_stopped()
if mode == "save_failed":
    print("xgamesave: game save dir=C:/save: access denied", flush=True)
    wait_to_be_stopped()
if secondary := os.environ.get("FAKE_PORT_LOG_FILE"):
    secondary_path = Path(secondary)
    secondary_path.parent.mkdir(parents=True, exist_ok=True)
    secondary_path.write_text("MiniXS play log\n", encoding="utf-8")
    print(f"MiniXS | Log: {secondary_path}", flush=True)

now = time.perf_counter_ns()
event("anchor", "player", now)
for index in range(1, count + 1):
    event("pass", str(index), now + 1)
    event("setup", "teleport", now + 2)
    event("phase", "warmup", now + 3)
    start = now + 4
    event("phase", "flight", start)
    if mode == "crash" and index == 2:
        sys.exit(7)
    if mode == "stall":
        wait_to_be_stopped()
    if mode == "scenario_error":
        event("error", "camera_not_on_route", start + 1)
        wait_to_be_stopped()
    if mode in {"loaded", "launcher"}:
        time.sleep(0.5)  # let the runner sample the load during the flight
    quarter = PASS_SECONDS * second // 4
    if mode in {"camera_lost", "camera_back"}:
        # Off the route from 1 s into the flight, reported a second later.
        lost = {"seconds": 1.0, "route_error_m": 80.0, "position": [1.0, 2.0, 3.0]}
        event("disturbed", "camera_off_route", start + 2 * second - 2, attempt=0, **lost)
        event("disturbed", "camera_recovery", start + 2 * second - 1, attempt=1, **lost)
    if mode == "camera_back":
        lost.update(seconds=1.5, route_error_m=0.5)
        event("disturbed", "camera_back", start + 5 * second // 2, attempt=1, **lost)
    if mode in {"slowed", "slowed_long"}:
        slow = {"route_error_m": 4.5, "slowed_seconds": 2.0, "position": [1.0, 2.0, 3.0]}
        for number in range(2 if mode == "slowed" else 4):
            event(
                "disturbed",
                "camera_slowdown",
                start + (number + 1) * second,
                seconds=1.5,
                min_pace=0.4 - number / 10,
                **slow,
            )
    if mode in {"hitch", "freeze"}:
        # A freeze over the first checkpoint, which comes late by all of it.
        gap = (3 if mode == "hitch" else 6) * second
        frames(start, start + quarter)
        frames(start + quarter + gap, start + 4 * quarter + gap)
        for step, name in enumerate(("quarter", "half", "three_quarters"), 1):
            event("checkpoint", name, start + step * quarter + gap)
        now = start + 4 * quarter + gap
        event("finish", "flyover", now)
        continue
    if mode != "no_frames":
        frames(start, start + 4 * quarter)
    skip = mode == "skipped_event"
    for step, name in enumerate(("quarter", "half", "three_quarters"), 1):
        if not (skip and name == "half"):
            event("checkpoint", name, start + step * quarter)
    now = start + 4 * quarter
    event("finish", "flyover", now)
event("finish", "session", now + 1)
if mode == "packaged":
    # For tests/check_package.py: what the game would inherit from virage.exe.
    folder = ctypes.create_unicode_buffer(32768)
    ctypes.windll.kernel32.GetDllDirectoryW(len(folder), folder)
    leaked = [name for name in os.environ if name.upper().startswith("_PYI_")]
    print(f"inherited: {folder.value!r} {leaked}", flush=True)
    sys.exit()
wait_to_be_stopped()
