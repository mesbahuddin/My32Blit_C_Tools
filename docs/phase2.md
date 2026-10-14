# P2 tools and verification

15 October 2026. The import/padding/relocation regressions are now ordinary
passing tests. See adjacent SDK `docs/11_phase2_contracts.md` for wire formats,
ownership and the hardware acceptance record.

```powershell
.venv/Scripts/python.exe verify_workspace.py --strict
.venv/Scripts/python.exe blit.py inspect PATH/game.blit --json
.venv/Scripts/python.exe blit.py validate PATH/game.blit --offset 0x10000 --json
.venv/Scripts/python.exe blit_build.py relocs --elf-file PATH/game.elf --bin-file PATH/game.bin --output PATH/game.blit --metadata metadata.yml
```

`validate` exits nonzero for errors; `inspect` reports errors without flashing.
Offsets must be 64 KiB aligned and fit the current 8 MiB app partition. New
packages use game-image CRC32. Legacy metadata-only CRC32 is accepted with an
integrity warning. Streamed firmware accepts up to 65536 relocation entries;
older P1 firmware with a 2048-entry cap cannot install the corrected game builds.

The asset manifest pipeline sorts targets, patterns and files, validates C symbol
names, rejects collisions, missing globs, invalid builders/options and invalid
raw targets, and exits nonzero with file context. Generated pixel padding is
excluded from decoded pixel counts. Truncated or excessive runs fail safely.

Strict verification now includes ARM loader and installer fixtures, actual
packaged startup at 0/64/128 KiB offsets and an unsupported relocation rejection.
Use `requirements-verified.txt`; the ARM fixtures need the configured binutils.
