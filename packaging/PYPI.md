# vIrager

> **Modified fork, not an official VIrage release.** This is a fork of
> [VIrage](https://github.com/VIrage-bench/VIrage) **0.7.3** by The VIrage Team,
> changed for [Dora Bench](https://github.com/ERROR890/bench-rs).
> Fork version: `0.7.3+dora.2` (tag string `v0.7.3-dora.2`).
> Full list of changes: [CHANGES-DORA.md](https://github.com/ERROR890/vIrager/blob/dora/CHANGES-DORA.md).
> License: GPL-3.0-or-later, as in the original.

vIrager is the benchmark flight runner bundled with Dora Bench. It replays the
same in-game camera routes on every run so results can be compared, and writes
the raw measurements, logs, and diagnostics needed to explain a run afterwards.

For normal use, get it through [Dora Bench](https://github.com/ERROR890/bench-rs),
which bundles `virage.exe` and `virage.dll` together. Do not mix this fork's
runner or DLL with official upstream VIrage 0.7.3 files: results from this fork
are not comparable 1:1 with upstream 0.7.3 results. See the upstream
[usage documentation](https://github.com/ERROR890/vIrager/tree/dora/docs/usage.md)
and the [fork changes](https://github.com/ERROR890/vIrager/blob/dora/CHANGES-DORA.md).

You provide a port that runs the game and the game's Xbox 1.0.2.1 files. No
save is needed: every run starts a new game, straight into the world.
`virage.dll`, which flies the camera and records the frames, is included and
loaded into the port by this runner. A full run takes about 11 minutes; results
go in `runs\` in the current folder.

- [Guides](https://github.com/ERROR890/vIrager/tree/dora/docs)
- [Fork releases](https://github.com/ERROR890/vIrager/releases)
- [Building from source](https://github.com/ERROR890/vIrager/blob/dora/README.md#building-from-source)

## Licenses

vIrager's own code is under the GNU General Public License, version 3 or later
(GPL-3.0-or-later); this fork is modified from VIrage 0.7.3 by The VIrage Team.
`virage/tools/virage.dll` is built from the Rust sources with the windows-sys
and windows-link crates (MIT). Its native addresses come from ScriptHook VI's
GTA VI NativeDB (CC BY 4.0,
<https://creativecommons.org/licenses/by/4.0/>), credited in
[CREDITS.md](https://github.com/ERROR890/vIrager/blob/dora/CREDITS.md).
`virage/licenses` holds the licenses of VIrage and the libraries included.
The sources of each version are in `virage-v<version>-source.zip` on the
[fork's releases page](https://github.com/ERROR890/vIrager/releases).

vIrager is not affiliated with the game's publisher. No game files are included.
