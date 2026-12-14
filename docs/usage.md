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

Prepare ScriptHook for Victory.

~~~powershell
uv run --locked python prepare_tools.py
~~~

uv selects Python 3.12 from `.python-version`. The runner uses the Python standard library. Preparation fetches and verifies the pinned ScriptHook VI commit and builds the runtime and plugins under `local/tools/`. It reuses an equivalent build. Use `--cmake` to select an executable explicitly.

## Record with Victory

Pass the port executable as `--executable` and the main game executable as `--game`. VIrage uses the latter’s parent directory for the game files. Both paths are required. Use a Victory-compatible port that [can load DLLs](../README.md#the-port-must-load-dlls), the supported title’s Xbox 1.0.2.1 files and optionally a local `<title-id>/saves` directory. Keep local inputs under `local/` and captures under `runs/`. Git ignores both directories.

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

Set Victory options through its environment, `--arg=VALUE` or `--victory-arg=VALUE`. Use `--title-arg=VALUE` for title arguments and `--cache` for the derived-data cache. The runner loads `virage.dll` (built by `prepare_tools.py`) before ScriptHook: it keeps the startup screens from being created, in memory, so no key is sent to reach the game. The runner always starts the game directly, with no save: an empty data folder of the run's own (and the DLL makes the game list no save, so a save the port provides anyway is ignored), the prologue kept from starting, no input at all, and the bench camera shown on the route from the first frame of each pass, the character hidden and the gameplay HUD (area names, status bars, radar) not drawn. The DLL only patches build 1.0.2.1 and leaves any other build untouched. The `--victory` shorthand remains supported.

### Record with the Kelvaroq engine

`kelvaroq-engine.exe` takes the same command line as Victory. The runner also sets each `VICTORY_*` input under its `KELVAROQ_*` name, so pass the engine as `--executable` directly. `--title-settings` with the player's Kelvaroq data folder is optional: the runner then copies `settings.ini`, `storage/settings` and the profile settings into the run's data folder, never the game saves next to them.

~~~powershell
uv run --locked python record.py --track virage-reference `
    --executable 'C:\Program Files\Kelvaroq\native\kelvaroq-engine.exe' `
    --game 'D:\Game\game_scarlett_master.exe' `
    --title-settings "$env:LOCALAPPDATA\Kelvaroq\data\7952987A"
~~~

Kelvaroq's own launcher stops a run after about 30 s without a new event. That cuts the 172-second fast drive short, so run a complete `virage-reference` capture through `record.py`.

### ScriptHook or virage.dll

Since 0.6, `virage.dll` flies the route and captures the frames itself: ScriptHook VI and the C++ plugins are not loaded. `--scripthook` (or `VIRAGE_FLIGHT=0`) keeps the former way, for setups built around it. Both write the same `scenario.jsonl` and `presents.csv`; `run.json` says which one ran (`launch.rust_flight`). Only camera passes fly with `virage.dll`: stationary and input passes need `--scripthook`.

### Other ports

The runner gives the port the DLL to load (`virage.dll`; with `--scripthook`, `virage.dll` then ScriptHook's `shvi_core.dll`) in `VICTORY_LOAD_DLLS` and `KELVAROQ_LOAD_DLLS`, and its data, cache and key settings under the `VICTORY_` and `KELVAROQ_` prefixes. For another port, set what it reads:

| Option | Use |
| --- | --- |
| `--load-dlls-env NAME` | The variable the port reads its DLL list from. Repeat it for several. It replaces the two defaults. |
| `--env-prefix PREFIX` | The prefix of the port's settings, such as `OTHER_` for `OTHER_DATA_DIR`. Repeat it for several. It replaces the two defaults. |
| `--inject` | For a port that loads no DLLs at all: the runner loads `virage.dll` into the port itself, right after starting it, and the port gets no DLL list. If that fails, the run stops with `hook_not_loaded`. Not with `--mods-dir`. The idea comes from [BenchFlight](https://github.com/fixafail/BenchFlight); none of its code is used. |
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
