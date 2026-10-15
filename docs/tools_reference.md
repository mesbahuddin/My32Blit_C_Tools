# Asset and packaging tools

Use the pinned [verification environment](verification.md). All paths in manifests are relative to the manifest, not the current shell directory.

| Script | Purpose |
|---|---|
| `blit_assets.py --config assets.yml --output build/assets` | Build manifest targets, images/maps/fonts/raw data and C headers |
| `blit_image.py` | Standalone SPRITE image conversion; use `--help` for palette/transparency flags |
| `blit_map.py` | CSV-encoded TMX tile layers to MTMX |
| `blit_font.py` | Image/TrueType fonts to FONT; TTF requires height |
| `blit_pack.py` | Binary C-array utility |
| `blit_build.py relocs --elf-file game.elf --bin-file game.bin --output game.blit --metadata metadata.yml` | Relocations and metadata package |
| `blit.py inspect game.blit` / `validate game.blit --offset 65536` | Read-only structural/CRC/relocation validation |
| `blit_cmake.py` | Configure-time dependency/output description for assets or metadata |

```yaml
assets.c:
  prefix: asset_
  "sprites/*.png":
    name: "sprite_{filename}"
  maps/level.tmx:
    name: level
    empty_tile: 255
  fonts/tiny.ttf:
    builder: font
    name: tiny_font
    height: 8
```

Each output target maps patterns to options. Patterns are sorted and matches sorted; duplicate/invalid symbols, missing matches and escaped output targets fail. A target may set `type: raw` to emit a single built asset directly. `builder` selects image/map/font/raw/binary; use `builder: font` for image font sheets rather than inferring from a compound `.font.png` suffix. Keep generated outputs outside the input patterns. Do not use semicolons or newlines in CMake paths.

There is one SDK `blit_assets_yaml` implementation; the master helper only includes it. It tracks absolute image/map/font/palette and YAML dependencies, tool Python scripts/core modules, output membership and pattern additions/removals with CMake configure globs. CMake and asset conversion use the same manifest-root matching rules. External TMX tilesets/images are not read by the map converter, so list image inputs separately. A configure-time scan failure is fatal rather than reusing an old dependency file.

The `.bin` and `.blit` are explicit build outputs. Metadata YAML/icon/splash edits repackage without relinking an unchanged executable. Compiler/formatter edits rebuild assets. Default builds include `<app>_package`; requesting only `<app>` builds the ELF. Output directories can be set with `blit_assets_yaml(app assets.yml OUTPUT_DIR path)`; they must not overlap another asset invocation's outputs.

See the source-verified [package/asset layouts and ownership rules](../../My32Blit_C/docs/04_blit_format_and_loader.md). Package metadata currently includes build time, so reproducible workflow means reproducible validation/contracts, not identical whole-package hashes across time.
