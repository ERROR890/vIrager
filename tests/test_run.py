"""Whole runs of record.py against a fake port: no game, no DLL."""

import json
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from virage import record

FAKE_PORT = Path(__file__).with_name("fake_port.py")


class FakeMonitor:
    """Background load as the test wants it, instead of the PC's own."""

    process = None
    overloaded = False
    interrupt = False
    excluded = frozenset()

    def __init__(self, log_file, errors):
        pass

    def wait_for_idle(self, args):
        pass

    def sample(self, phase, args, *exclude, wait=None):
        if self.interrupt:
            raise KeyboardInterrupt
        FakeMonitor.excluded = set(exclude)
        time.sleep(0.02)
        return {"qpc_ns": time.perf_counter_ns(), "overloaded": self.overloaded}


@pytest.fixture
def launch(tmp_path, monkeypatch, write_track):
    """Run record.py's command line; returns its exit code and run.json."""
    # The fake port is a Python script and virage.dll a text file: nothing to load into it.
    monkeypatch.setattr("virage.record.inject", lambda pid, dll: None)
    files = {
        name: tmp_path / name
        for name in (
            "port/victory.exe",
            "game/game.exe",
            "tools/virage.dll",
            "title/7952987A/settings.ini",
            "title/7952987A/saves/slot/save.dat",
            "title/7952987A/saves/u/p/SettingsProfileSettings~1",
        )
    }
    for path in files.values():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("revision\npatch\n", encoding="utf-8")
    port = files["port/victory.exe"].resolve()
    real_popen = subprocess.Popen
    games = []
    environments = []
    commands = []

    def popen(command, **options):
        commands.append(command)
        environments.append(options.get("env") or {})
        games.append(real_popen([sys.executable, FAKE_PORT, *command[1:]], **options))
        return games[-1]

    def start(mode, *extra, executable=None):
        monkeypatch.setenv("FAKE_PORT_MODE", mode)
        arguments = {
            "--executable": executable or port,
            "--game": files["game/game.exe"],
            "--tools": tmp_path / "tools",
            "--runs": tmp_path / "runs",
            "--track": write_track(),
        }
        line = [str(part) for pair in arguments.items() for part in pair]
        monkeypatch.setattr(sys, "argv", ["record.py", *line, *extra])
        code = record.main()
        [report] = (tmp_path / "runs").glob("*/run.json")
        assert all(game.poll() is not None for game in games), "the game was left running"
        return code, json.loads(report.read_text(encoding="utf-8"))

    start.environments = environments
    start.commands = commands
    monkeypatch.setattr(record, "LoadMonitor", FakeMonitor)
    monkeypatch.setattr(record.subprocess, "Popen", popen)
    return start


def speed_up_timeouts(monkeypatch, factor):
    clock = SimpleNamespace(
        monotonic=lambda: time.monotonic() * factor,
        perf_counter_ns=time.perf_counter_ns,
        sleep=time.sleep,
    )
    monkeypatch.setattr(record, "time", clock)


def test_complete_run(launch):
    code, report = launch("complete")
    assert (code, report["status"]) == (0, "complete"), report.get("reason")
    assert [entry["status"] for entry in report["passes"]] == ["complete", "complete"]
    assert report["summary"]["fps_mean"] == pytest.approx(100)
    assert report["summary"]["fps_mean_of_passes"] == pytest.approx(100)
    assert len(report["track"]["sha256"]) == 64


def test_the_engine_a_launcher_starts_is_not_background_load(launch, tmp_path):
    code, report = launch("launcher")
    assert (code, report["status"]) == (0, "complete"), report.get("reason")
    [engine] = (tmp_path / "runs").glob("*/engine.pid")
    assert int(engine.read_text(encoding="utf-8")) in FakeMonitor.excluded


def test_title_settings_without_the_save(launch, tmp_path):
    code, report = launch("complete", "--title-settings", str(tmp_path / "title/7952987A"))
    assert (code, report["status"]) == (0, "complete"), report.get("reason")
    assert len(report["title_settings_sha256"]) == 64
    [environment] = launch.environments
    title = Path(environment["VICTORY_DATA_DIR"]) / "7952987A"
    # The settings come along, never the game save next to them.
    assert (title / "settings.ini").is_file()
    assert (title / "saves/u/p/SettingsProfileSettings~1").is_file()
    assert not (title / "saves/slot").exists()


def test_run_starts_directly_with_virage_dll(launch, monkeypatch):
    monkeypatch.setenv("VICTORY_KEYS_FILE", "left over from another session")
    code, report = launch("complete")
    assert (code, report["status"]) == (0, "complete"), report.get("reason")
    assert report["save_mode"] == "direct"
    assert len(report["boot_dll_sha256"]) == 64
    assert report["build"]["virage_dll_sha256"] == report["boot_dll_sha256"]
    assert report["frame_source"].startswith("virage.dll")
    [environment] = launch.environments
    run = Path(environment["BENCHMARK_RUN_DIR"])
    # virage.dll alone, into an empty data folder of the run's own.
    assert environment["VICTORY_LOAD_DLLS"] == str(run / "virage.dll")
    assert environment["VICTORY_DATA_DIR"] == environment["KELVAROQ_DATA_DIR"] == str(run / "data")
    assert environment["BENCHMARK_CAMERA_ONLY"] == "1"
    assert environment["VIRAGE_FLIGHT"] == "1"
    assert "VIRAGE_SCOUT" not in environment
    # No input of any kind reaches the game.
    assert environment["VICTORY_KEYS"] == environment["KELVAROQ_KEYS"] == ""
    assert "VICTORY_KEYS_FILE" not in environment and "KELVAROQ_KEYS_FILE" not in environment


def test_scout_opens_the_game_until_it_closes(launch):
    code, report = launch("scout", "--scout")
    assert (code, report["status"]) == (0, "complete"), report.get("reason")
    assert report["mode"] == "scout"
    [environment] = launch.environments
    run = Path(environment["BENCHMARK_RUN_DIR"])
    assert environment["VIRAGE_SCOUT"] == "1" and environment["VIRAGE_FLIGHT"] == "0"
    assert environment["BENCHMARK_SCOUT_DIR"] == str(run / "scout")
    assert (run / "scout").is_dir()


def test_background_load_contaminates_the_run(launch, monkeypatch):
    monkeypatch.setattr(FakeMonitor, "overloaded", True)
    monkeypatch.setitem(record.LIMITS, "sustained", 0.2)
    code, report = launch("loaded")
    assert (code, report["status"]) == (3, "contaminated"), report.get("reason")


@pytest.mark.parametrize(
    ("mode", "number", "name"),
    [
        ("scenario_error", 10, "scenario_error"),
        ("crash", 13, "game_exited"),
        ("save_failed", 15, "save_failed"),
        ("skipped_event", 17, "scenario_mismatch"),
        ("no_frames", 18, "frame_data"),
    ],
)
def test_failed_run(launch, mode, number, name):
    code, report = launch(mode)
    assert (code, report["status"]) == (number, "failed"), report.get("reason")
    assert report["failure"]["code"] == name
    if mode == "scenario_error":
        assert report["failure"]["event"] == "camera_not_on_route"
    if mode == "crash":
        # What finished before the crash stays usable.
        assert report["failure"]["game_exit_code"] == 7
        assert report["failure"]["pass"] == 2
        assert [entry["status"] for entry in report["passes"]] == ["complete", "failed"]
        assert report["passes"][0]["summary"]["fps_mean"] == pytest.approx(100)


def test_frozen_game(launch, monkeypatch):
    speed_up_timeouts(monkeypatch, 10)
    code, report = launch("stall")
    assert (code, report["failure"]["code"]) == (14, "frames_stalled"), report["reason"]
    assert "20 s" in report["reason"]


def test_the_tolerant_limits_are_built_in(launch):
    code, report = launch("complete")
    assert (code, report["status"]) == (0, "complete"), report.get("reason")
    assert "BENCHMARK_PROFILE" not in launch.environments[-1]
    build, limits = report["build"], report["limits"]
    assert (build["virage_version"], build["virage_tag"]) == ("0.7.3+dora.2", "v0.7.3-dora.2")
    assert build["virage_upstream"] == "0.7.3" and "virage_profile" not in build
    assert (limits["background_cpu_percent"], limits["background_gpu_engine_percent"]) == (25, 30)
    assert (limits["sustained_seconds"], limits["stall_seconds"]) == (5, 20)
    assert (limits["pass_margin_seconds"], limits["max_slowdown_seconds"]) == (30, 20)
    for entry in report["passes"]:
        assert entry["disturbances"] == []
        assert entry["camera_slowdown"]["count"] == entry["camera_slowdown"]["added_seconds"] == 0
        assert entry["camera_slowdown"]["min_pace"] == 1


def test_there_is_no_profile_to_choose(launch):
    with pytest.raises(SystemExit):
        launch("complete", "--profile", "strict")


@pytest.mark.parametrize(
    ("mode", "status", "added", "pace"),
    [("slowed", "complete", 3, 0.3), ("slowed_long", "contaminated", 6, 0.1)],
)
def test_a_slower_camera_is_recorded(launch, mode, status, added, pace):
    _, report = launch(mode)
    assert report["status"] == status, report.get("reason")
    for entry in report["passes"]:
        slowdown = entry["camera_slowdown"]
        assert slowdown["added_seconds"] == added and slowdown["slowed_seconds"] == added / 1.5 * 2
        assert slowdown["min_pace"] == pytest.approx(pace)
        assert slowdown["max_route_error_m"] == 4.5
        [found] = entry["disturbances"]
        assert (found["cause"], found["seconds"]) == ("camera_slowdown", added)


def test_the_dll_and_the_runner_agree_on_the_longest_slowdown():
    flight = (record.ROOT / "crates/virage/src/flight.rs").read_text(encoding="utf-8")
    assert f"MAX_SLOWDOWN_SECONDS: f64 = {record.LIMITS['max_slowdown']}.0;" in flight


def test_explicit_limits_win_over_the_built_in_ones(launch):
    _, report = launch("complete", "--max-background-cpu", "40")
    assert report["limits"]["background_cpu_percent"] == 40


@pytest.mark.parametrize(
    ("mode", "status", "seconds", "recovered"),
    [("camera_lost", "contaminated", 7, False), ("camera_back", "complete", 1.5, True)],
)
def test_the_flight_goes_on_without_the_camera(launch, mode, status, seconds, recovered):
    _, report = launch(mode)
    assert report["status"] == status, report.get("reason")
    for entry in report["passes"]:
        assert entry["status"] == status
        [loss] = entry["disturbances"]
        assert loss["cause"] == "camera_off_route" and loss["recovered"] is recovered
        assert loss["seconds"] == pytest.approx(seconds, abs=0.01)
        assert loss["at_seconds"] == pytest.approx(1, abs=0.01)
        assert loss["recovery_attempts"] == 1
        assert loss["contaminates"] is not recovered
    assert report["summary"]["fps_mean"] == pytest.approx(100, rel=0.01)


@pytest.mark.parametrize(
    ("mode", "status", "seconds"), [("hitch", "complete", 3), ("freeze", "contaminated", 6)]
)
def test_the_flight_goes_on_after_a_freeze(launch, mode, status, seconds):
    _, report = launch(mode)
    assert report["status"] == status, report.get("reason")
    for entry in report["passes"]:
        assert entry["status"] == status
        found = {item["cause"]: item["seconds"] for item in entry["disturbances"]}
        assert found["phase_timing"] == pytest.approx(seconds, abs=0.1)
        assert found["frame_gap"] == pytest.approx(seconds, abs=0.1)


def test_the_flight_ends_at_once_when_the_game_exits(launch):
    code, report = launch("crash")
    assert (code, report["failure"]["code"]) == (13, "game_exited"), report["reason"]
    assert [entry["status"] for entry in report["passes"]] == ["complete", "failed"]


def busy(*overloaded, step=1.4):
    """Load samples every `step` seconds from QPC 100 s on."""
    return [
        {"qpc_ns": round((100 + step * index) * 1e9), "overloaded": value}
        for index, value in enumerate(overloaded, 1)
    ]


def test_only_sustained_background_load_counts():
    begin, end = 100 * 10**9, 160 * 10**9
    longest = lambda *samples: record.longest_overload(busy(*samples), begin, end)  # noqa: E731
    assert longest(False, True, False, True, False) == 0, "single spikes"
    assert longest(False, True, True, True, False) == pytest.approx(4.2)
    assert longest(True, True, True, True) == pytest.approx(5.6)
    # One late sample is a slow counter, not a long load.
    assert record.longest_overload(busy(True, step=20), begin, end) == 0


def test_a_pass_without_load_counters_is_marked():
    entry = {"capture_start_qpc_ns": 100 * 10**9}
    found = record.pass_disturbances(entry, 160 * 10**9, 0, busy(False))
    assert [item["cause"] for item in found] == ["load_unknown"]
    assert found[0]["seconds"] == pytest.approx(58.6)


def test_waiting_for_the_load_counters_never_hides_the_game():
    monitor = record.LoadMonitor.__new__(record.LoadMonitor)
    monitor.process = SimpleNamespace(pid=0)
    monitor.rows = record.queue.Queue()
    monitor.started = True
    monitor.last_row = time.monotonic()
    args = SimpleNamespace()
    assert monitor.sample("capture", args, wait=0.01) is None
    # Not even when they stay silent, or end.
    monitor.last_row -= 60
    assert monitor.sample("capture", args, wait=0.01) is None
    monitor.rows.put(None)
    assert monitor.sample("capture", args, wait=0.01) is None


def test_the_version_is_the_same_everywhere():
    import tomllib

    from virage import TAG, UPSTREAM, __version__

    for file in ("pyproject.toml", "crates/virage/Cargo.toml"):
        data = tomllib.loads((record.ROOT / file).read_text(encoding="utf-8"))
        assert data.get("project", data.get("package"))["version"] == __version__
    assert TAG == "v" + __version__.replace("+", "-") and __version__.startswith(UPSTREAM + "+")


def test_game_that_never_starts_the_flight(launch):
    code, report = launch("silent", "--startup-timeout", "1")
    assert (code, report["failure"]["code"]) == (11, "startup_timeout"), report["reason"]


def test_interrupted_by_the_operator(launch, monkeypatch):
    monkeypatch.setattr(FakeMonitor, "interrupt", True)
    code, report = launch("silent")
    assert (code, report["status"]) == (4, "cancelled")


def test_default_port_settings(launch):
    code, report = launch("complete")
    assert code == 0, report.get("reason")
    [environment] = launch.environments
    assert environment["VICTORY_LOAD_DLLS"] == environment["KELVAROQ_LOAD_DLLS"]
    assert environment["VICTORY_DATA_DIR"] == environment["KELVAROQ_DATA_DIR"]
    assert report["launch"]["load_dlls_env"] == ["VICTORY_LOAD_DLLS", "KELVAROQ_LOAD_DLLS"]
    assert report["launch"]["env_prefix"] == ["VICTORY_", "KELVAROQ_"]
    assert environment["BENCHMARK_BOOT_FALLBACK"] == "1"


def test_other_port_variables(launch):
    code, report = launch("complete", "--load-dlls-env", "OTHER_DLLS", "--env-prefix", "OTHER_")
    assert code == 0, report.get("reason")
    [environment] = launch.environments
    assert [Path(dll).name for dll in environment["OTHER_DLLS"].split(";")] == ["virage.dll"]
    assert "VICTORY_LOAD_DLLS" not in environment and "KELVAROQ_LOAD_DLLS" not in environment
    assert environment["OTHER_DATA_DIR"] == environment["VICTORY_DATA_DIR"]
    assert "KELVAROQ_DATA_DIR" not in environment


@pytest.mark.parametrize(("mode", "number"), [("complete", 0), ("crash", 13)])
def test_mods_dir_holds_the_loader_for_the_run_only(launch, tmp_path, monkeypatch, mode, number):
    mods = tmp_path / "mods"
    mods.mkdir()
    (mods / "trainer.dll").write_text("theirs", encoding="utf-8")
    monkeypatch.setenv("FAKE_MODS_DIR_CHECK", str(mods / "virage.dll"))
    code, report = launch(mode, "--mods-dir", str(mods))
    assert code == number, report.get("reason")
    [environment] = launch.environments
    assert environment["BENCHMARK_BOOT_FALLBACK"] == "1"
    assert report["launch"]["mods_dir"] == {
        "path": str(mods.resolve()),
        "present": ["trainer.dll"],
        "added": ["virage.dll"],
    }
    assert sorted(path.name for path in mods.iterdir()) == ["trainer.dll"]
    assert (mods / "trainer.dll").read_text(encoding="utf-8") == "theirs"


def test_mods_dir_left_over_loader_blocks_the_run(launch, tmp_path):
    mods = tmp_path / "mods"
    mods.mkdir()
    (mods / "virage.dll").write_text("old", encoding="utf-8")
    with pytest.raises(SystemExit) as stopped:
        launch("complete", "--mods-dir", str(mods))
    assert stopped.value.code == 2
    assert (mods / "virage.dll").read_text(encoding="utf-8") == "old"


def test_port_that_never_loads_the_hook(launch, monkeypatch):
    speed_up_timeouts(monkeypatch, 100)
    code, report = launch("no_hook")
    assert (code, report["failure"]["code"]) == (20, "hook_not_loaded"), report["reason"]


def test_unknown_track_is_a_usage_error():
    result = subprocess.run(
        [sys.executable, record.ROOT / "record.py", "--executable", "x", "--game", "x"]
        + ["--track", "no-such-track"],
        capture_output=True,
    )
    assert result.returncode == 2


def test_inject_loads_virage_dll_when_the_port_does_not(launch, monkeypatch, tmp_path):
    calls = []

    def inject(pid, dll):
        calls.append((pid, dll))
        (Path(dll).parent / "virage-loaded.txt").write_text("load-time thread\n")

    monkeypatch.setenv("FAKE_PORT_CALLS", "0")
    monkeypatch.setattr("virage.record.inject", inject)
    monkeypatch.setattr("virage.record.title_code_running", lambda pid, identity: True)
    code, report = launch("complete")
    assert code == 0, report.get("reason")
    [environment] = launch.environments
    # By default the runner loads virage.dll itself, the same file as in the port's list.
    assert environment["VICTORY_LOAD_DLLS"].endswith("virage.dll")
    assert environment["BENCHMARK_BOOT_FALLBACK"] == "1"
    assert report["launch"]["inject"] == "injected"
    [(pid, dll)] = calls
    assert pid > 0 and dll == environment["VICTORY_LOAD_DLLS"]


def test_no_inject_leaves_loading_to_the_port(launch, monkeypatch):
    calls = []
    monkeypatch.setattr("virage.record.inject", lambda pid, dll: calls.append(pid))
    code, report = launch("complete", "--no-inject")
    assert code == 0, report.get("reason")
    assert calls == [] and report["launch"]["inject"] is False


def test_port_that_loads_the_dll_is_not_injected(launch, monkeypatch):
    calls = []
    monkeypatch.setattr("virage.record.inject", lambda pid, dll: calls.append(pid))
    monkeypatch.setattr("virage.record.title_code_running", lambda pid, identity: False)
    code, report = launch("complete")
    assert code == 0, report.get("reason")
    assert calls == [] and report["launch"]["inject"] == "port"


def test_failed_injection_is_hook_not_loaded(launch, monkeypatch):
    def refuse(pid, dll):
        raise OSError("refused")

    monkeypatch.setenv("FAKE_PORT_CALLS", "0")
    monkeypatch.setattr("virage.record.inject", refuse)
    monkeypatch.setattr("virage.record.title_code_running", lambda pid, identity: True)
    code, report = launch("complete")
    assert report["failure"]["code"] == "hook_not_loaded"


# MiniXS support comes from Androtim's pull request #22.
def test_minixs_takes_larp_settings_and_the_run_command(launch, tmp_path, monkeypatch):
    minixs = (tmp_path / "port/MiniXS.exe").resolve()
    minixs.write_text("exe", encoding="utf-8")
    monkeypatch.setenv("LARP_INPUT_SCRIPT", "leftover.txt")
    code, report = launch("complete", executable=minixs)
    assert code == 0, report.get("reason")
    [command] = launch.commands
    [environment] = launch.environments
    assert command[:4] == [minixs, "run", (tmp_path / "game/game.exe").resolve(), "--execute"]
    assert report["launch"]["subcommand"] == "run"
    assert report["launch"]["env_prefix"] == ["LARP_", "VICTORY_"]
    assert environment["LARP_DATA_DIR"] == environment["VICTORY_DATA_DIR"]
    assert (environment["LARP_CONTROLS"], environment["LARP_KEYS"]) == ("keyboard", "")
    assert "LARP_INPUT_SCRIPT" not in environment


def test_minixs_play_command_and_its_log(launch, tmp_path, monkeypatch):
    minixs = (tmp_path / "port/MiniXS.exe").resolve()
    minixs.write_text("exe", encoding="utf-8")
    external_log = tmp_path / "logs/minixs-play.log"
    monkeypatch.setenv("FAKE_PORT_LOG_FILE", str(external_log))
    code, report = launch(
        "complete", "--arg=--res", "--arg=1080p", "--title-arg=-x", executable=minixs
    )
    assert code == 0, report.get("reason")
    [command] = launch.commands
    game = (tmp_path / "game/game.exe").resolve()
    assert command == [minixs, "play", game, "--res", "1080p", "--", "-x"]
    assert report["launch"]["port_log"] == external_log.name
    run = Path(launch.environments[0]["BENCHMARK_RUN_DIR"])
    assert (run / external_log.name).is_file()
