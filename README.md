# vIrager

> **Modified fork, not an official release.** This is a fork of
> [VIrage](https://github.com/VIrage-bench/VIrage) **0.7.3** by The VIrage Team,
> including upstream `dev` changes after 0.7.3 (PRs #121 and #122), changed for
> [Dora Bench](https://github.com/ERROR890/bench-rs).
> Fork version: `0.1.0+dora.2` (tag string `v0.1.0-dora.2`).
> Full list of changes: [CHANGES-DORA.md](CHANGES-DORA.md).
> License: GPL-3.0-or-later, as in the original.

vIrager is the benchmark flight runner bundled with Dora Bench. It replays the
same in-game camera routes on every run so results can be compared, and writes
the raw measurements, logs, and diagnostics needed to explain a run afterwards.

## Why this fork exists

Upstream VIrage 0.7.3 ends a flight as soon as one check trips for about a
second: the camera leaves the route, a route quarter takes too long or too
short, or a single background-load sample goes over the limit.

On a real PC those one-second trips are normal. Shader compilation, world
streaming, and other short hitches happen during ordinary flights, especially
on heavy routes such as `fast-drive`. Upstream then discards the run instead
of saving data that shows what actually happened.

This fork changes that behaviour so a run finishes and explains itself:

- Problems are judged over a sustained window, not one sample. A brief hitch
  is reported in the log; only a problem that lasts is marked against the pass.
- A lost script camera is switched back on and the flight continues, with
  every recovery attempt recorded.
- When a hitch leaves the rendered view behind the route, the camera slows
  down briefly instead of jumping ahead with the clock, so the rest of the
  flight is still flown as planned.

That keeps Dora Bench in control of its own thresholds, diagnostics, and
versioning, without changing upstream VIrage. A fork flight that was disturbed
is marked `contaminated` in its results, not silently passed and not thrown
away without a log.

## What changes compared with upstream 0.7.3

There is one tolerant default behaviour. The `--profile strict` /
`--profile relaxed` split from `0.7.3+dora.1` is gone in `dora.2` and later.

| Check | Upstream 0.7.3 | This fork (`0.1.0+dora.2`) |
| --- | --- | --- |
| Camera off route | Flight ends after 1 s | Reported from 1 s; pass contaminated from 5 s total |
| Lost camera | Flight ends | Switched on again after 1 s, then retried every 2 s; every attempt logged |
| Hitch / view behind route | Camera jumps ahead with the clock | Camera slows down (see below) |
| Quarter pass too long or short | Flight ends from 1 s | Reported from 1 s; pass contaminated from 5 s |
| No new frame | Flight ends after 12 s | Pass contaminated from 5 s; flight ends after 20 s |
| Pass time allowed | Route length + 12 s | Route length + 30 s, plus up to 20 s of camera slowdown |
| Background load over limit | One sample marks the pass | Only 5 s or more in a row mark it |
| Load limits (CPU / GPU / idle-wait) | 15 % / 20 % / 30 s | 25 % / 30 % / 60 s |
| No load counters | Flight ends after 12 s | Pass contaminated from 30 s |

The runner samples load about once a second and notices within about a second
that the game has exited, even while load counters are slow to respond. A
flight ends when the game exits or when no new frame arrives for 20 s.

This baseline also includes upstream `dev` changes after 0.7.3: one script tick
per presented frame, after a script call on any thread (PR #121), and
background GPU load counted only on the GPU the port renders on (PR #122).

### Adaptive camera slowdown

When the flight is smooth the camera follows the clock exactly as in 0.7.3.
It slows only when:

- a tick takes longer than 0.1 s (or longer than three usual ticks in an
  always-slow game), in which case it moves on by at most that much instead of
  the whole hitch; or
- the rendered view is more than 3 m behind where it was placed, in which
  case the pace drops, down to 10 % at 6 m.

Pace returns to normal within 1 s. The camera never flies faster to catch up.
A pass flies the whole route, takes at most 20 s longer because of slowdown,
and is marked `contaminated` once total slowdown reaches 5 s.

### Camera recovery

If the script camera is lost, the DLL calls `set_active` and
`render_script_cams(true)` on it: once after 1 s off route, then every 2 s.
Each attempt, and each return to the route, is sent to the runner as a
`disturbed` event and recorded in `run.json`.

## Results and versioning

Every `run.json` records what produced it, under `build`:

- `build.virage_version` — `0.1.0+dora.2`
- `build.virage_tag` — `v0.1.0-dora.2`
- `build.virage_upstream` — `0.7.3`
- `build.virage_commit` — present when the run came from a packaged build with
  a manifest

Fork results therefore cannot be confused with official upstream 0.7.3
results. The `limits` block also records the thresholds above, including
`max_slowdown_seconds`. Per pass, `run.json` adds `camera_slowdown`
(`count`, `added_seconds`, `slowed_seconds`, `min_pace`, `max_route_error_m`),
a `disturbances` list (`cause`, `seconds`, `contaminates`; causes include
`camera_off_route`, `camera_slowdown`, `phase_timing`, `frame_gap`,
`background_load`, `load_unknown`, and camera loss with `at_seconds`,
`recovery_attempts`, `recovered`), and `camera_events` (the DLL's `disturbed`
events). `summary.frametime_max_ms` is also recorded, and the last column of
`p<pass>-flight-camera.csv` is `route_seconds`.

**Results from this fork are not comparable 1:1 with official upstream 0.7.3
results**, nor with the earlier `0.7.3+dora.1` / `0.7.3+dora.2` forks: the
rules that end or contaminate a pass are different from upstream, and this
baseline picks up upstream timing and GPU-load changes.

## Using it

End users should go through **Dora Bench**
([ERROR890/bench-rs](https://github.com/ERROR890/bench-rs)), which bundles
this fork. Do not download upstream VIrage releases or the upstream PyPI
package for a Dora Bench run: they contain the upstream runner and DLL.

`virage.exe` and `virage.dll` belong together and must be used as a pair.
The fork's DLL sends `disturbed` events that the upstream 0.7.3 runner does
not know, and the fork runner expects those events. Mixing an upstream
executable with this DLL, or this executable with an upstream DLL, gives
invalid runs.

Requirements are the upstream ones: Windows 10/11 x64 and a port that runs the
game's Xbox 1.0.2.1 files (`game_scarlett_master.exe`). Do not load another
script hook or trainer in the same run. See the upstream
[usage documentation](docs/usage.md) for launch options.

## Building from source

Prerequisites:

- [Git](https://git-scm.com/)
- [uv](https://docs.astral.sh/uv/) (installs Python 3.12 and the locked
  dependencies)
- [Rust](https://rustup.rs/) for `x86_64-pc-windows-msvc` (builds
  `virage.dll`)
- Visual Studio 2022 Build Tools with **Desktop development with C++**
  (MSVC x64 linker and Windows SDK)

From the source root:

~~~powershell
uv run --locked --group release python package.py
~~~

This builds `virage.dll` (`cargo build --release --locked -p virage`, via
`prepare_tools.py`) and `virage.exe`, and writes to `dist/`. No `RUSTFLAGS`
or other Rust environment flag is set by `package.py` or `prepare_tools.py`.

- `virage-v0.1.0-dora.2-win-x64.zip` — runner, `tools\virage.dll`, tracks,
  `CHANGES-DORA.md`, `CREDITS.md`, a generated `licenses\` folder, and
  `manifest.json`
- `virage-v0.1.0-dora.2-source.zip` — the sources
- the Python wheel, and `SHA256SUMS`

Source archives are also attached to Dora Bench releases. Run
`uv run --locked python tests/check_package.py` to check a packaged build.

## Licensing and credits

This fork is modified from VIrage 0.7.3 by The VIrage Team and remains under
the **GNU General Public License v3 or later (GPL-3.0-or-later)**; see
[LICENSE](LICENSE). Upstream credits are kept in [CREDITS.md](CREDITS.md).
The packaged zip includes a generated `licenses\` folder (VIrage, Python,
windows-sys, PyInstaller, libffi texts); the source tree carries `LICENSE` and
the notices under `packaging\`.

Native addresses and layouts come from the **GTA VI NativeDB of ScriptHook VI
(CC BY 4.0)**; `windows-sys` (MIT) is compiled into `virage.dll`. The project
license expression is `GPL-3.0-or-later AND CC-BY-4.0`. VIrage used ScriptHook
VI up to 0.6; no ScriptHook VI code has been built or shipped since 0.7.

## Links

- Upstream VIrage: <https://github.com/VIrage-bench/VIrage>
- Dora Bench: <https://github.com/ERROR890/bench-rs>
- Fork changes: [CHANGES-DORA.md](CHANGES-DORA.md)
- Documentation: [docs/usage.md](docs/usage.md) ·
  [docs/development.md](docs/development.md) · [CREDITS.md](CREDITS.md)
