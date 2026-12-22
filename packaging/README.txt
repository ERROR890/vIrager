VIrage @VERSION@ for Windows 10/11 x64

THIS IS A MODIFIED VERSION of VIrage @UPSTREAM@, changed for Dora Bench from
2026-12-23 on. It is not an official VIrage release: report problems with it to
https://github.com/ERROR890/vIrager, not to the VIrage team. CHANGES-DORA.md lists
the changes. The original is at https://github.com/VIrage-bench/VIrage.

Reproducible in-game benchmarks. Nothing to install: no Python, Git or Visual
Studio. You provide a port that runs the game and your own game files (Xbox
1.0.2.1). No save is needed: every run starts a new game.

In PowerShell, from this folder:

  .\virage.exe --track virage-reference `
      --executable 'D:\Victory\victory.exe' `
      --game 'D:\Game\game_scarlett_master.exe'

A full run takes about 11 minutes. Results go in runs\ in the current folder.
.\virage.exe --help lists every option.

Guides:  https://github.com/ERROR890/vIrager/tree/@TAG@/docs
Sources: virage-@TAG@-source.zip, on the same release page:
         https://github.com/ERROR890/vIrager/releases/tag/@TAG@

LICENSES

VIrage's own code is under the GNU General Public License, version 3 or later
(GPL-3.0-or-later, licenses\VIrage.txt).
tools\virage.dll is built from VIrage's Rust sources with the windows-sys and
windows-link crates (MIT, licenses\windows-sys.txt). Its native addresses come
from ScriptHook VI's GTA VI NativeDB (https://github.com/modpapi/scripthook-vi,
CC BY 4.0, https://creativecommons.org/licenses/by/4.0/,
licenses\CC-BY-4.0.txt).
licenses\ also holds the licenses of Python and the libraries included.

VIrage is not affiliated with the game's publisher. No game files are included.

The high-speed challenge: the last pass of virage-reference, fast-drive, crosses
the map at 220 km/h. Some ports cannot stream the world that fast yet. The camera
then slows down for a moment, and the pass is marked contaminated when that lasts
5 seconds or more. That is the port's limit, not a broken run. See https://github.com/VIrage-bench/VIrage/issues/85
