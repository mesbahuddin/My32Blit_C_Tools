# Minimal game generator

`blit_new.py` creates a small standalone C game alongside the full playground. It uses the hardened SDK's shared callback declarations, startup/linker layout and asset/package helpers. The generated game moves an 8x8 icon with the D-pad, changes background colour with A, and exits with HOME. It has no demo tabs and writes no saves.

From the workspace root:

```powershell
& My32Blit_C_Tools/.venv/Scripts/python.exe My32Blit_C_Tools/blit_new.py my_first_game --title "My First Game" --author "Your Name"
Push-Location my_first_game
cmake --preset MinSizeRel
cmake --build --preset MinSizeRel
Pop-Location
& My32Blit_C_Tools/.venv/Scripts/python.exe My32Blit_C_Tools/blit.py validate my_first_game/build/MinSizeRel/my_first_game.blit --offset 65536
```

`my_first_game` must be a new directory. Existing directories/files are refused; there is no overwrite switch. All inputs/templates are validated and prepared before the directory is created. An OS write error can leave the newly created partial project for inspection; existing projects are never cleaned or replaced.

## Options and generated files

- `--name`: CMake target/package basename, defaults to lowercase directory name. Use 1-32 lowercase ASCII letters/digits/underscore/hyphen, beginning with a letter. Windows device and reserved build names are rejected. For a folder with spaces use an explicit name, e.g. `"My Game" --name my_game`.
- `--title`: 1-25 printable ASCII characters, defaults to the project name with spaces/title case. This matches the package metadata limit. A longer target name needs an explicit shorter title.
- `--author`: 1-17 printable ASCII characters, defaults to `Your Name`.
- `--save-id`: 1-48 ASCII letters/digits/underscore/hyphen, normalized to lowercase; defaults to the project name. Keep this stable across renames/releases and choose a different identity for an independent game. The starter sets the identity but does not save automatically.
- `--sdk`: SDK checkout, defaults to the Tools sibling `My32Blit_C`. It must include the hardened build helper, standalone toolchain, shared callback declarations and tracked heap/diagnostics headers.

The project contains `game.c`, bounded `syscalls.c`, `metadata.yml`, `assets.yml`, `assets/icon.png`, `CMakeLists.txt`, `CMakePresets.json`, `.gitignore` and a local README. No network access, Git initialization, dependency installation, firmware flashing or SD deployment occurs during generation.

The package icon and game sprite use the same small generated PNG. The asset manifest selects RW so the starter borrows embedded palette/pixel bytes without a decoded-pixel heap allocation. The sized loader's result is checked before drawing.

The preset and CMake file use a relative SDK path when possible; different Windows drives require an absolute SDK path. Move the SDK/game together to retain relative references. To relocate the SDK independently, edit both `BLIT_SDK_PATH` and `toolchainFile` in the preset, or configure a fresh build with explicit SDK/toolchain paths. Spaces are supported; CMake path delimiters (semicolon, newline, quote and dollar sign) are rejected. Python/toolchain discovery follows [P5 build setup](../../My32Blit_C/docs/01_getting_started.md).

## Verification

The maintained full strict verifier includes generator CLI/validation/no-overwrite checks, quoted metadata and literal placeholder text, an actual configure/build through both emitted presets in a directory containing spaces, package validation at offsets 0/64/128 KiB, and ARM execution of the generated `_sbrk` at grow/shrink/overflow boundaries. The generated syscalls template uses the same SDK `memory_bounds.h` contract as the accepted playground.

The generated starter has build/package/emulated heap validation. A dedicated physical-device run of this new starter is not claimed; the P5 playground and corrected games retain their separate hardware evidence. See the [optional feature execution plan](../../My32Blit_C/docs/06_hardening_plan.md).

First accepted host result (15 October 2026): all **75 strict checks pass**, zero skips/expected failures. The full report is at workspace `.audit-20261015/optional-generator-release/20261015T150022893585Z/verification.json`. `generated-project.log` records the emitted preset build and ARM heap fixture; the built starter is under `generated project/build/MinSizeRel/first_game.blit` in that run.
