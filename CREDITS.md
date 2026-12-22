# Credits

VIrage is free software under the [GNU General Public License, version 3 or later](LICENSE)
(GPL-3.0-or-later). Versions up to 0.7.0 were released under the MIT License, and copies
of those releases keep it. Contributions received under the MIT License, such as
Androtim's MiniXS support below, keep their credit here. It builds on the work below.

This fork is VIrage 0.7.3 by The VIrage Team, modified for Dora Bench
([CHANGES-DORA.md](CHANGES-DORA.md)).

| Project | What VIrage takes from it | How |
| --- | --- | --- |
| [ScriptHook VI](https://github.com/modpapi/scripthook-vi) and its GTA VI NativeDB (CC BY 4.0) | The addresses and argument layouts of the game's script functions (natives); how its script tick and story-mode gate work | `crates/virage/src/natives.rs` and `scout.rs` call natives at addresses from its table, and `tick.rs` / `script.rs` follow its tick rules, rewritten in Rust. VIrage used ScriptHook VI itself until 0.6; since 0.7 none of its code is built or shipped |
| [BenchFlight](https://github.com/fixafail/BenchFlight) | The idea of loading the benchmark into a port that was not built for it | The runner loading `virage.dll` into every port, and its load-time thread. Ideas only: none of its code is used |
| [GTAVI-Bench](https://github.com/Kiloutre/GTAVI-Bench) | The camera-only flight: a scripted camera flies the route, the character stays put | `motion = "camera"`. Ideas only: none of its code is used |
| [Victory](https://github.com/modpapi/scripthook-vi/blob/main/hosts/victory/load_host_dlls.patch) and Kelvaroq | The ports VIrage was built on, and their `LOAD_DLLS` support | Launched by `record.py`, like any other port |
| [Androtim](https://github.com/VIrage-bench/VIrage/pull/22) | MiniXS support: recognising the port, its `LARP_*` settings, its `play` command and its separate log | `virage/record.py`, from pull request #22 |
| [GitHub Spec Kit](https://github.com/github/spec-kit) (MIT) | Specification workflow files under `.agents/skills/speckit-*` and `.specify/` | Development tooling only; not built into `virage.dll` or `virage.exe` (notice: `packaging/spec-kit-LICENSE.txt`) |
| [windows-sys and windows-link](https://github.com/microsoft/windows-rs) (MIT) | Windows API bindings | Compiled into `virage.dll` |

If you take natives from another table, such as Menyoo DX12, credit it here and next
to the code that uses them.
