# My32Blit_C Asset Tools

A port of the official 32Blit tools to a pure-C compatible pipeline.

## Tools

- `blit_new.py`: Generate a minimal standalone C game; [usage and validation](docs/project_generator.md).
- `blit_build.py`: ELF to `.blit` packager (RELO + Metadata).
- `blit.py`: Read-only package inspection and validation, including install offsets.
- `blit_pack.py`: Simple binary to C array packer.
- `blit_assets.py`: Main asset pipeline (converts PNG, TMX, TTF via `assets.yml`).
- `blit_image.py`: Standalone image to SPRITE converter.
- `blit_map.py`: Standalone Tiled TMX to MTMX converter.
- `blit_font.py`: Standalone font converter.
- `blit_cmake.py`: CMake dependency generator.

## Requirements

Set up a virtual environment and install the pinned runtime dependencies. For the full ARM test suite use `requirements-verified.txt`:

```bash
# Create a virtual environment
python -m venv .venv

# Activate (Windows PowerShell)
.venv\Scripts\Activate.ps1

# Activate (Linux / macOS)
source .venv/bin/activate

# Install requirements
pip install -r requirements.txt
```

For detailed specifications of the image, map, and font compilers, see the **[Asset & Packing Tools Reference Manual](docs/tools_reference.md)**.


## Usage

For repeatable offline checks and fresh firmware/template builds, see
[Workspace verification](docs/verification.md). Run `verify_workspace.py` using
the tested environment in `requirements-verified.txt`; `--strict` rejects
known audit failures and, in full mode, skipped checks. See
[P2 tools](docs/phase2.md).

### New minimal game

```powershell
python blit_new.py ../my_first_game --title "My First Game" --author "Your Name"
```

Build the generated directory with its `MinSizeRel` configure/build presets. Existing directories are refused. [Generator guide](docs/project_generator.md).

### Asset Pipeline

Create an `assets.yml`:
```yaml
assets.c:
  prefix: asset_
  sprites/*.png:
    name: sprite_{filename}
    transparent: 255,0,255
  maps/level0.tmx:
    name: map_level0
    empty_tile: 255
```

Run the pipeline:
```bash
python blit_assets.py --config assets.yml --output build/
```

Each successful run also emits `asset-budget.json`: encoded payload bytes,
sprite dimensions/palette/compression and estimated sprite load allocations.
CMake builds use `<target>_asset_budget.json`. See [budget fields and limits](docs/asset_budget.md).

### Metadata Packager

```bash
python blit_build.py relocs --elf-file game.elf --bin-file game.bin --output game.blit --metadata metadata.yml
```

## Binary Formats

- **SPRITE**: Header ('SPRITE'), Type (PK/RL/RW), Dimensions, Palette, Pixels.
- **MTMX**: Header ('MTMX'), Dimensions, Layer Count, Flags, Tile Data, Transforms.
- **FONT**: Header ('FONT'), Metrics, Widths, Bitmaps.
