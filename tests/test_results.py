"""Frame statistics, background load and exit codes, on fixed data."""

import csv
import io
import json
import os
import queue
import re
from argparse import Namespace

import pytest

from virage import record


def test_interval_statistics():
    summary = record.summarize_intervals({"a": [float(n) for n in range(1, 101)], "b": [500.0]})
    assert summary["swap_chain"] == "a"
    assert summary["samples"] == 100
    assert summary["fps_mean"] == pytest.approx(1000 * 100 / 5050)
    assert summary["frametime_p50_ms"] == 50
    assert summary["frametime_p95_ms"] == 95
    assert summary["frametime_p99_ms"] == 99
    assert record.summarize_intervals({}) is None


def test_only_intervals_inside_a_pass_count(tmp_path):
    raw, output = tmp_path / "presents.csv", tmp_path / "frames.csv"
    # 1 MHz clock: one frame before the passes, three in each pass, a long gap
    # between them, a line of another program and one cut short by a crash.
    ticks = [5_000, 10_000, 20_000, 40_000, 900_000, 910_000, 920_000]
    rows = [f"{tick},1000000,A" for tick in ticks] + ["garbage", "930"]
    raw.write_text("\n".join(["qpc_ticks,qpc_hz,swap_chain", *rows]), encoding="ascii")
    ms = 1_000_000
    windows = [(1, "flight_1", 10 * ms, 50 * ms), (2, "flight_1", 900 * ms, 950 * ms)]
    summary = record.capture_summary(raw, output, windows)
    assert summary["samples"] == 4
    assert summary["passes"][1]["fps_mean"] == pytest.approx(2000 / 30)
    assert summary["passes"][2]["fps_mean"] == pytest.approx(100)
    with output.open(newline="", encoding="ascii") as data:
        frames = list(csv.DictReader(data))
    assert [row["frametime_ms"] for row in frames] == ["", "10.0", "20.0", "", "10.0", "10.0"]


def test_no_frames_gives_no_summary(tmp_path):
    missing = tmp_path / "presents.csv"
    assert record.capture_summary(missing, tmp_path / "frames.csv", [(1, "x", 0, 1)]) is None


@pytest.mark.parametrize(("gpu", "overloaded"), [(15, False), (25, True)])
def test_background_load_leaves_out_the_game(gpu, overloaded):
    game = 4242
    data = {
        "cpu": [
            {"IDProcess": game, "Name": "game", "PercentProcessorTime": 100 * os.cpu_count()},
            {"IDProcess": 7, "Name": "other", "PercentProcessorTime": 5 * os.cpu_count()},
        ],
        "gpu": [
            {"Name": f"pid_{game}_engtype_3D", "UtilizationPercentage": 99},
            {"Name": "pid_7_engtype_3D", "UtilizationPercentage": gpu},
            {"Name": "pid_8_engtype_3D", "UtilizationPercentage": 10**9},
        ],
    }
    monitor = object.__new__(record.LoadMonitor)
    monitor.process = Namespace(pid=1)
    monitor.rows = queue.Queue()
    monitor.rows.put((123, json.dumps(data)))
    monitor.log_file = io.StringIO()
    limits = Namespace(max_background_cpu=15, max_background_gpu=20)
    entry = monitor.sample("capture", limits, game)
    assert entry["overloaded"] is overloaded
    assert entry["background_cpu_percent"] == pytest.approx(5)
    assert entry["background_gpu_busiest_engine_percent"] == gpu
    assert entry["invalid_gpu_counters"] == 1


def cpu_row(pid, name, share, processors):
    return {"IDProcess": pid, "Name": name, "PercentProcessorTime": share * processors}


def test_windows_cpu_noise_is_separated_after_launch():
    game, processors = 4242, os.cpu_count() or 1
    data = {
        "cpu": [
            cpu_row(game, "game", 100, processors),
            cpu_row(7, "other", 6, processors),
            cpu_row(4, "System", 10, processors),
            cpu_row(9, "Memory Compression", 5, processors),
            cpu_row(10, "dwm", 20, processors),
        ],
        "gpu": [],
    }
    monitor = object.__new__(record.LoadMonitor)
    monitor.process = Namespace(pid=1)
    monitor.rows = queue.Queue()
    monitor.log_file = io.StringIO()
    limits = Namespace(max_background_cpu=15, max_background_gpu=20)

    monitor.rows.put((123, json.dumps(data)))
    preflight = monitor.sample("preflight", limits, game)
    assert preflight["background_cpu_percent"] == pytest.approx(41)
    assert preflight["windows_system_cpu_percent"] == pytest.approx(10)
    assert preflight["windows_memory_compression_cpu_percent"] == pytest.approx(5)
    assert preflight["windows_dwm_cpu_percent"] == pytest.approx(20)
    assert preflight["overloaded"] is True

    monitor.rows.put((124, json.dumps(data)))
    capture = monitor.sample("capture", limits, game)
    assert capture["background_cpu_percent"] == pytest.approx(6)
    assert capture["windows_system_cpu_percent"] == pytest.approx(10)
    assert capture["windows_memory_compression_cpu_percent"] == pytest.approx(5)
    assert capture["windows_dwm_cpu_percent"] == pytest.approx(20)
    assert capture["overloaded"] is False


def test_missing_windows_cpu_rows_are_logged_as_null():
    game, processors = 4242, os.cpu_count() or 1
    data = {"cpu": [cpu_row(7, "other", 6, processors)], "gpu": []}
    monitor = object.__new__(record.LoadMonitor)
    monitor.process = Namespace(pid=1)
    monitor.rows = queue.Queue()
    monitor.log_file = io.StringIO()
    monitor.rows.put((123, json.dumps(data)))
    limits = Namespace(max_background_cpu=15, max_background_gpu=20)
    entry = monitor.sample("capture", limits, game)
    assert entry["background_cpu_percent"] == pytest.approx(6)
    assert entry["windows_system_cpu_percent"] is None
    assert entry["windows_memory_compression_cpu_percent"] is None
    assert entry["windows_dwm_cpu_percent"] is None


RTX = "luid_0x00000000_0x000142db"
IGPU = "luid_0x00000000_0x00013df6"


def load_monitor():
    monitor = object.__new__(record.LoadMonitor)
    monitor.process = Namespace(pid=1)
    monitor.rows = queue.Queue()
    monitor.log_file = io.StringIO()
    return monitor


def hybrid_sample(gpu_rows, *exclude, monitor=None):
    monitor = monitor or load_monitor()
    monitor.rows.put((123, json.dumps({"cpu": [], "gpu": gpu_rows})))
    limits = Namespace(max_background_cpu=15, max_background_gpu=20)
    return monitor.sample("capture", limits, *exclude)


def gpu_row(pid, adapter, percent, engine_type="3D"):
    prefix = f"{adapter}_" if adapter else ""
    return {
        "Name": f"pid_{pid}_{prefix}phys_0_eng_0_engtype_{engine_type}",
        "UtilizationPercentage": percent,
    }


@pytest.mark.parametrize(
    ("dwm_adapter", "overloaded", "counted", "other"),
    [(IGPU, False, 0, 30), (RTX, True, 30, 0)],
)
def test_background_gpu_counts_only_the_game_s_gpu(dwm_adapter, overloaded, counted, other):
    game = 4242
    entry = hybrid_sample(
        [
            {"Name": f"pid_{game}_{RTX}_phys_0_eng_0_engtype_3D", "UtilizationPercentage": 99},
            # The game's own present copy on the display GPU does not make that its GPU.
            {"Name": f"pid_{game}_{IGPU}_phys_0_eng_0_engtype_3D", "UtilizationPercentage": 5},
            {
                "Name": f"pid_2116_{dwm_adapter}_phys_0_eng_0_engtype_3D",
                "UtilizationPercentage": 30,
            },
        ],
        game,
    )
    assert entry["overloaded"] is overloaded
    assert entry["background_gpu_busiest_engine_percent"] == counted
    assert entry["background_gpu_other_adapters_percent"] == other


def test_background_gpu_counts_every_gpu_until_the_game_uses_one():
    entry = hybrid_sample(
        [{"Name": f"pid_2116_{IGPU}_phys_0_eng_0_engtype_3D", "UtilizationPercentage": 30}], 4242
    )
    assert entry["overloaded"] is True
    assert entry["background_gpu_busiest_engine_percent"] == 30
    assert entry["background_gpu_other_adapters_percent"] == 0


@pytest.mark.parametrize(
    ("game_adapter", "background_adapter"),
    [(RTX, ""), ("", RTX)],
    ids=["background-without-luid", "game-without-luid"],
)
def test_background_gpu_without_a_known_gpu_still_counts(game_adapter, background_adapter):
    game = 4242
    entry = hybrid_sample(
        [gpu_row(game, game_adapter, 99), gpu_row(2116, background_adapter, 45)], game
    )
    assert entry["overloaded"] is True
    assert entry["background_gpu_busiest_engine_percent"] == 45
    assert entry["background_gpu_other_adapters_percent"] == 0


@pytest.mark.parametrize("game_load", [0, 5], ids=["idle", "tie"])
def test_background_gpu_counts_every_gpu_while_the_game_s_gpu_is_unclear(game_load):
    game = 4242
    entry = hybrid_sample(
        [
            gpu_row(game, IGPU, game_load),
            gpu_row(game, RTX, game_load),
            gpu_row(2116, RTX, 30),
        ],
        game,
    )
    assert entry["render_adapter"] is None
    assert entry["overloaded"] is True
    assert entry["background_gpu_busiest_engine_percent"] == 30


def test_the_game_s_gpu_survives_a_quiet_second_and_light_display_work():
    game, monitor = 4242, load_monitor()
    first = hybrid_sample([gpu_row(game, RTX, 95)], game, monitor=monitor)
    # The RTX idles for a second while the game's present copy shows on the display GPU.
    quiet = hybrid_sample(
        [gpu_row(game, RTX, 0), gpu_row(game, IGPU, 2), gpu_row(2116, RTX, 30)],
        game,
        monitor=monitor,
    )
    tie = hybrid_sample(
        [gpu_row(game, RTX, 5), gpu_row(game, IGPU, 5), gpu_row(2116, IGPU, 30)],
        game,
        monitor=monitor,
    )
    assert first["render_adapter"] == quiet["render_adapter"] == tie["render_adapter"] == RTX
    assert quiet["overloaded"] is True
    assert tie["overloaded"] is False
    assert tie["background_gpu_other_adapters_percent"] == 30


def test_the_game_s_3d_engine_decides_its_gpu():
    game = 4242
    entry = hybrid_sample(
        [
            gpu_row(game, IGPU, 40, engine_type="Copy"),
            gpu_row(game, RTX, 20),
            gpu_row(2116, IGPU, 30),
        ],
        game,
    )
    assert entry["render_adapter"] == RTX
    assert entry["overloaded"] is False


def test_the_game_s_gpu_changes_when_another_carries_its_load():
    game, monitor = 4242, load_monitor()
    hybrid_sample([gpu_row(game, IGPU, 3)], game, monitor=monitor)
    entry = hybrid_sample([gpu_row(game, RTX, 60)], game, monitor=monitor)
    assert entry["render_adapter"] == RTX


def test_slow_counters_are_awaited_once(monkeypatch):
    waits = []

    class Rows:
        def get(self, timeout):
            waits.append(timeout)
            if len(waits) == 3:
                raise queue.Empty
            return (1, '{"cpu": [], "gpu": []}')

    monitor = object.__new__(record.LoadMonitor)
    monitor.process, monitor.rows, monitor.log_file = Namespace(pid=1), Rows(), io.StringIO()
    limits = Namespace(max_background_cpu=15, max_background_gpu=20, idle_timeout=30)
    monitor.wait_for_idle(limits)
    with pytest.raises(record.RunFailure, match="stopped responding"):
        monitor.sample("capture", limits)
    assert waits == [60, 30, 30]


def test_counters_get_longer_while_the_game_starts():
    waits = []

    class Rows:
        def get(self, timeout):
            waits.append(timeout)
            return (1, '{"cpu": [], "gpu": []}')

    monitor = object.__new__(record.LoadMonitor)
    monitor.process, monitor.rows, monitor.log_file = Namespace(pid=1), Rows(), io.StringIO()
    limits = Namespace(max_background_cpu=15, max_background_gpu=20)
    monitor.sample("startup", limits)
    monitor.sample("capture", limits)
    assert waits == [300, 30]


def test_exit_codes_match_the_documentation():
    text = (record.ROOT / "docs/failures.md").read_text(encoding="utf-8")
    documented = {name: int(code) for code, name in re.findall(r"^\| (\d+) \| `(\w+)`", text, re.M)}
    # The one code documented by its status instead of a failure.code.
    assert documented | {"contaminated": 3} == record.EXIT_CODES
    for code, number in record.EXIT_CODES.items():
        assert record.exit_code({"status": "failed", "failure": {"code": code}}) == number
    assert record.exit_code({"status": "complete"}) == 0
    assert record.exit_code({"status": "contaminated"}) == 3
    assert record.exit_code({"status": "cancelled"}) == 4
    assert record.EXIT_CODES["run_invalid"] == 21
    assert record.EXIT_CODES["setup_failed"] == 22
    assert record.exit_code({"status": "failed", "failure": {"code": "run_invalid"}}) == 21
    assert record.exit_code({"status": "failed", "failure": {"code": "setup_failed"}}) == 22


def test_unwritable_report_is_run_invalid(tmp_path):
    target = tmp_path / "run.json"
    target.mkdir()
    with pytest.raises(record.RunFailure) as raised:
        record.save_report(target, {"status": "complete"})
    assert raised.value.failure["code"] == "run_invalid"
