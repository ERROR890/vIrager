# Credits

VIrage is under the [MIT License](LICENSE). It builds on the work below.

| Project | What VIrage takes from it | How |
| --- | --- | --- |
| [ScriptHook VI](https://github.com/modpapi/scripthook-vi) | The table of the game's script functions (natives) and their addresses; how its tick, owner tick, story-mode gate and post-physics fence work | `prepare_tools.py` builds the pinned revision for `--scripthook`. `crates/virage/src/natives.rs` uses addresses from its table, and `tick.rs` / `script.rs` follow its tick rules, rewritten in Rust |
| [BenchFlight](https://github.com/fixafail/BenchFlight) | The idea of loading the benchmark into a port that was not built for it | `--inject` and the load-time thread of `virage.dll`. Ideas only: none of its code is used |
| [GTAVI-Bench](https://github.com/Kiloutre/GTAVI-Bench) | The camera-only flight: a scripted camera flies the route, the character stays put | `motion = "camera"`. Ideas only: none of its code is used |
| [Victory](https://github.com/modpapi/scripthook-vi/blob/main/hosts/victory/load_host_dlls.patch) and Kelvaroq | The ports VIrage runs on, and their `LOAD_DLLS` support | Launched by `record.py` |

If you take natives from another table, such as Menyoo DX12, credit it here and next
to the code that uses them.
