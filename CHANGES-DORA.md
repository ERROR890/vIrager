# Changes for Dora Bench

This is a modified version of [VIrage](https://github.com/VIrage-bench/VIrage) 0.7.3 by The VIrage
Team, based on upstream `dev` after 0.7.3 (including PRs #121 and #122). License:
GPL-3.0-or-later, as the original.

## 0.1.0+dora.2 (tag `v0.1.0-dora.2`), 2026-12-25

- Boot patches tolerate LMB 0.8.1 occupying the file-save helper code cave; the file-save
  worker patch is optional while the other patches stay in place.
- After launch, Windows' own `System`, `Memory Compression` and `dwm` CPU shares are left
  out of the background CPU check and logged separately in `load.jsonl`.
- New exit codes `21` (`run_invalid`) and `22` (`setup_failed`).
- New optional `virage-reference-v2` track with a seven-pass reference that splits the
  fast drive into 150 km/h and 220 km/h passes; `virage-reference` and its hash stay
  unchanged.

## 0.1.0+dora.1 (tag `v0.1.0-dora.1`), 2026-12-23

New fork baseline on top of upstream `dev` after VIrage 0.7.3:

- One script tick per presented frame, after a script call on any thread (upstream PR #121).
- Background GPU load counted only on the GPU the port renders on, with the choice recorded in
  `load.jsonl` as `render_adapter` (upstream PR #122).
- All Dora changes from `0.7.3+dora.2` are kept, with the same limits and rules: the tolerant
  default, sustained-window checks, camera recovery and adaptive camera slowdown described in the
  section below.
- Version moved to the `0.1` baseline: `build.virage_version` is `0.1.0+dora.1`,
  `build.virage_tag` is `v0.1.0-dora.1`, and `build.virage_upstream` stays `0.7.3`.
  `build.virage_commit` records the commit the package was built from.

`virage.exe` and `virage.dll` still belong together. Do not compare results of this version 1:1
with official VIrage 0.7.3, nor with `0.7.3+dora.2` / `0.7.3+dora.1`: the Dora rules are
unchanged from `0.7.3+dora.2`, but the upstream timing and GPU-load changes move the numbers.

## 0.7.3+dora.2 (tag `v0.7.3-dora.2`), 2026-12-23

A flight goes on through hitches. There is nothing to choose:

| | VIrage 0.7.3 | This version |
| --- | --- | --- |
| The game exits | the flight ends (exit 13) | the same |
| Camera off the route | the flight ends after 1 s (exit 10) | reported from 1 s, the pass is `contaminated` from 5 s in total |
| Lost camera | | switched on again after 1 s, then every 2 s; every attempt is logged |
| Hitch, or a view that falls behind | the camera jumps ahead with the clock | the camera slows down, see below |
| A quarter of a pass too long or short | the flight ends from 1 s (exit 17) | reported from 1 s, `contaminated` from 5 s |
| No new frame | the flight ends after 12 s (exit 14) | `contaminated` from 5 s, the flight ends after 20 s |
| Time a pass may take | its length + 12 s | its length + 30 s, and up to 20 s of slowdown |
| Background load over the limits | one sample marks the pass | only 5 s or more in a row mark it |
| Limits (CPU, GPU, wait for idle) | 15%, 20%, 30 s | 25%, 30%, 60 s |
| No load counters | the flight ends after 12 s (exit 19) | `contaminated` from 30 s |

The runner notices within about a second that the game has exited, even while the load counters
are slow.

**Slowdown.** In a smooth flight the camera follows the clock, exactly as in VIrage 0.7.3. It only
slows down

- in a tick longer than 0.1 s (or than three usual ticks, in a game that is always slow): it moves
  on by that much at most, instead of by the whole hitch;
- while the rendered view is more than 3 m from where the camera was placed: the pace goes down to
  10% at 6 m.

Then it returns to its normal pace within a second. It never flies faster to make up for it, so the
pass flies its whole route and takes that much longer, 20 s at most. After that the camera follows
the clock again. From 5 s in total the pass is `contaminated`.

New in `run.json`:

- `build.virage_version`, `virage_tag`, `virage_upstream` and `virage_commit`.
- `limits`: the time limits above. `max_slowdown_seconds` is only there in a version that slows
  the camera down.
- `passes[].camera_slowdown`: `count`, `added_seconds` (how much longer the pass took),
  `slowed_seconds`, `min_pace` (1 is the normal pace) and `max_route_error_m`.
- `passes[].disturbances`: a list of `cause`, `seconds` and `contaminates`. Causes:
  `camera_off_route`, `camera_slowdown`, `phase_timing`, `frame_gap`, `background_load`,
  `load_unknown`. A camera loss also has `at_seconds`, `recovery_attempts` and `recovered`.
- `passes[].camera_events`: the `disturbed` events of `virage.dll`.
- `summary.frametime_max_ms`.

`p<pass>-flight-camera.csv` has a new last column, `route_seconds`: the time along the route.

`virage.exe` and `virage.dll` belong together: the runner of VIrage 0.7.3 does not know the
`disturbed` event. Do not compare results of this fork and VIrage 0.7.3.

## 0.7.3+dora.1, 2026-12-23

Came with Dora Bench v0.2.0-rc1. It had the limits above as `--profile relaxed`, the rules of VIrage
0.7.3 as `--profile strict`, and no slowdown. Its `run.json` has `build.virage_profile`. Do not
compare its results with those of `0.7.3+dora.2`.
