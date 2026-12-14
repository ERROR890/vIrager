# Install and use VIrage

## Install a release

Download `virage-v<version>-win-x64.zip` from the
[releases page](https://github.com/VIrage-bench/VIrage/releases) and unpack it.
It needs no Python, Git or Build Tools. Run `virage.exe` with the options this
guide gives for `record.py`:

~~~powershell
.\virage.exe --track virage-reference --executable 'D:\Victory\victory.exe' `
    --game 'D:\Game\game_scarlett_master.exe'
~~~

Keep the folder together: `virage.exe` uses the `tools` and `tracks` folders next
to it. Results go in `runs\` in the current folder. The executables are not
signed, so Windows or an antivirus may warn about them. Compare the zip's
`Get-FileHash` value with `SHA256SUMS` from the release page.

## Install the Python package

`uvx virage-bench` runs VIrage from [PyPI](https://pypi.org/project/virage-bench/)
without installing it; `uv tool install virage-bench` or `pip install virage-bench`
installs the `virage` command. The options are the same as for `record.py`. The
package has the built tools and the tracks, and only exists for Windows x64.

## Install from a checkout

Install the [prerequisites](../README.md#prerequisites) first: Git, uv and Visual Studio 2022 Build Tools with **Desktop development with C++** (x64 compiler, Windows SDK, CMake), all available through winget. CMake can also come from PATH.

~~~powershell
uv sync --locked
uv run --locked python record.py --help
~~~

Build the tools: `virage.dll` (Rust), and ScriptHook VI with the C++ plugins for `--scripthook`.

~~~powershell
uv run --locked python prepare_tools.py
~~~

uv selects Python 3.12 from `.python-version`. The runner uses the Python standard library. Preparation builds `virage.dll` with `cargo`, fetches and verifies the pinned ScriptHook VI commit, and builds it and the plugins, all under `local/tools/`. It reuses an equivalent build. Use `--cmake` to select an executable explicitly.

## Record with Victory

Pass the port executable as `--executable` and the main game executable as `--game`. VIrage uses the latter’s parent directory for the game files. Both paths are required. Use a [port](../README.md#which-ports-work) and the supported title’s Xbox 1.0.2.1 files. Keep local inputs under `local/` and captures under `runs/`. Git ignores both directories.

~~~powershell
uv run --locked python record.py --track virage-reference --executable 'D:\Victory\victory.exe' `
    --game 'D:\Game\game_scarlett_master.exe'
~~~

A track file supplies the route and measurement conditions. `virage-reference`
is the common baseline (the camera flies alone over six zones); `atlantic` and
`atlantic-day-night` fly a single longer route. See [track configuration](scenarios.md).

## How long a run takes

`virage-reference` takes about 11 minutes from launch to the report: about
80 s to load, then for each zone about 20 s to get there and warm up before
its measured flight. Four zones fly 51 to 60 s each, the walk through Jason's
house 46 s and the road at 180 km/h 172 s: about 7½ minutes measured. A first
launch that still prepares shaders, a slow disk or the wait for the PC to be
idle make it longer. `record.py` prints the expected duration of the chosen
track before it starts the game.

## What a run does

1. The runner waits for the PC to be idle (`--max-background-cpu`, `--max-background-gpu`, `--idle-timeout`), creates the run folder in `runs/` and an empty data folder for the game inside it.
2. It starts the port with the game and loads `virage.dll` into it. A port that reads a DLL list (`VICTORY_LOAD_DLLS`, `KELVAROQ_LOAD_DLLS` or `--load-dlls-env`) loads the same file a little earlier; with `--mods-dir` the port loads it from its mods folder instead.
3. Once the game is in memory, `virage.dll` changes it there, never on disk, and only on build 1.0.2.1:
   - the startup screens (legal notices, profile, "press a key", setup) are never created, so no key is sent;
   - the game lists no save, so every run is a new game, even if the port provides a save;
   - the prologue scripts (opening cinematic, prison scene and its messages) never start, and script fade-outs are off;
   - the gameplay HUD (area names, status bars, radar) is not drawn.
4. `virage.dll` then flies the track: for each pass, the scripted camera is shown on the route from the first frame, the character hidden, the world streaming around the camera. It writes `scenario.jsonl`, captures every frame in `presents.csv` and writes process counters to `metrics/virage.jsonl`.
5. The runner follows `scenario.jsonl`, stops the game at the end and writes `run.json` and the summary. See the [results guide](results.md).

Set port options through its environment, `--arg=VALUE` or `--victory-arg=VALUE`. Use `--title-arg=VALUE` for title arguments and `--cache` for the derived-data cache.

## All options

| Option | Default | Use |
| --- | --- | --- |
| `--track NAME_OR_PATH` | required | A built-in track (`virage-reference`, `atlantic`, …) or a TOML file. See the [scenario guide](scenarios.md). |
| `--executable PATH` (`--victory`) | required | The port that runs the game. |
| `--game PATH` | required | The game's `game_scarlett_master.exe`; its folder holds the game files. |
| `--title-settings PATH` | none | A `<data>/<title id>` folder whose game and profile settings the run starts with (`settings.ini`, `storage/settings`, profile settings). Saves next to them are never copied. |
| `--arg VALUE` (`--victory-arg`) | none | One argument for the port. Repeat it. |
| `--title-arg VALUE` | none | One argument for the game. Repeat it. |
| `--cache PATH` | the port's | The port's derived-data (shader) cache. |
| `--tools PATH` | `local/tools` | The built tools from `prepare_tools.py`. |
| `--runs PATH` | `runs` | Where run folders go. |
| `--load-dlls-env NAME` | `VICTORY_LOAD_DLLS`, `KELVAROQ_LOAD_DLLS` | The variable the port reads its DLL list from. Repeat it. See [Other ports](#other-ports). |
| `--env-prefix PREFIX` | `VICTORY_`, `KELVAROQ_` | The prefix of the port's data, cache and key settings. Repeat it. |
| `--mods-dir PATH` | none | A folder whose DLLs the port loads by itself. |
| `--no-inject` | off | Do not load `virage.dll` into the port from the runner; rely on the port's DLL list or `--mods-dir`. (`--inject`, from 0.6, is now the default and still accepted.) |
| `--scripthook` | off | Fly with ScriptHook VI and the C++ plugins, as before 0.6. See [ScriptHook or virage.dll](#scripthook-or-viragedll). |
| `--startup-timeout SECONDS` | 300 | Time allowed to reach the first flight event. |
| `--idle-timeout SECONDS` | 30 | Time allowed for the PC to become idle before the launch. |
| `--max-background-cpu PERCENT` | 15 | Total CPU from other programs above which the run waits, or is marked `contaminated` if it happens during the capture. |
| `--max-background-gpu PERCENT` | 20 | The same for the busiest GPU engine outside the port. |
| `--wpr` | off | Record a Windows diagnostic trace (administrator terminal). See [Diagnose a flyover freeze](development.md#diagnose-a-flyover-freeze). |

## Environment variables

| Variable | Use |
| --- | --- |
| `VIRAGE_FLIGHT=0` | Same as `--scripthook`. The runner sets `VIRAGE_FLIGHT` for the port itself. |
| `BENCHMARK_*` | Set by the runner for each run (track, passes, run folder). Do not set them by hand. |


## Record with the Kelvaroq engine

`kelvaroq-engine.exe` takes the same command line as Victory. The runner also sets each `VICTORY_*` input under its `KELVAROQ_*` name, so pass the engine as `--executable` directly. `--title-settings` with the player's Kelvaroq data folder is optional: the runner then copies `settings.ini`, `storage/settings` and the profile settings into the run's data folder, never the game saves next to them.

~~~powershell
uv run --locked python record.py --track virage-reference `
    --executable 'C:\Program Files\Kelvaroq\native\kelvaroq-engine.exe' `
    --game 'D:\Game\game_scarlett_master.exe' `
    --title-settings "$env:LOCALAPPDATA\Kelvaroq\data\7952987A"
~~~

Kelvaroq's own launcher stops a run after about 30 s without a new event. That cuts the 172-second fast drive short, so run a complete `virage-reference` capture through `record.py`.

## ScriptHook or virage.dll

Since 0.6, `virage.dll` flies the route and captures the frames itself: ScriptHook VI and the C++ plugins are not loaded. `--scripthook` (or `VIRAGE_FLIGHT=0`) keeps the former way, for setups built around it. Both write the same `scenario.jsonl` and `presents.csv`; `run.json` says which one ran (`launch.rust_flight`). Only camera passes fly with `virage.dll`: stationary and input passes need `--scripthook`.

## Other ports

The runner gives the port the DLL to load (`virage.dll`; with `--scripthook`, `virage.dll` then ScriptHook's `shvi_core.dll`) in `VICTORY_LOAD_DLLS` and `KELVAROQ_LOAD_DLLS`, and its data, cache and key settings under the `VICTORY_` and `KELVAROQ_` prefixes. For another port, set what it reads:

| Option | Use |
| --- | --- |
| `--load-dlls-env NAME` | The variable the port reads its DLL list from. Repeat it for several. It replaces the two defaults. |
| `--env-prefix PREFIX` | The prefix of the port's settings, such as `OTHER_` for `OTHER_DATA_DIR`. Repeat it for several. It replaces the two defaults. |
| `--no-inject` | By default the runner loads `virage.dll` into every port itself, right after starting it, as well as giving it the DLL list: a port that reads the list loads the same file earlier. If injection fails, the run stops with `hook_not_loaded`. `--no-inject` leaves loading to the port alone. With `--mods-dir` the runner does not inject. The idea of loading into any port comes from [BenchFlight](https://github.com/fixafail/BenchFlight); none of its code is used. |
| `--mods-dir PATH` | The folder whose DLLs the port loads by itself. The runner puts `virage.dll` there for the run, and removes it at the end, whatever the outcome. There, `virage.dll` patches the game from its own thread (and, with `--scripthook`, starts ScriptHook from the run's folder). |

With `--mods-dir`, the runner never touches the files already in the folder. It lists them in `run.json` (`launch.mods_dir.present`) and warns that other mods may change the measurement. It refuses to start if a `virage*.dll` file from an earlier run is still there: delete it with the port closed. A port that calls no function of the DLLs it loads gets the startup patches from a thread of `virage.dll`; if the port loads it after the game showed its first screens, they come too late, and the run cannot reach the world.

When `virage.dll` (or, with `--scripthook`, ScriptHook) has written nothing 90 s after launch, the run stops with failure `hook_not_loaded` (code 20): the port did not load it.

~~~powershell
uv run --locked python record.py --track virage-reference `
    --executable 'D:\darner\darner.exe' `
    --game 'D:\Game\game_scarlett_master.exe' `
    --mods-dir "$env:LOCALAPPDATA\darner\mods"
~~~

The runner waits for two background-load samples below the limits. A breach during capture marks the run `contaminated`. Defaults are 15% total CPU and 20% for the busiest GPU engine outside Victory. Adjust them with `--max-background-cpu` and `--max-background-gpu`.

Use `--wpr` from an administrator terminal to [capture a Windows diagnostic trace](development.md#diagnose-a-flyover-freeze).

See the [scenario guide](scenarios.md) and [results guide](results.md).
