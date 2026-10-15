# Asset budget report

The YAML asset pipeline writes a deterministic JSON report and prints a brief
summary on each asset build. It measures the bytes actually emitted by the
encoder; it does not change the encoder, compression selection or payloads.

```powershell
python blit_assets.py --config assets.yml --output build/assets
python blit_assets.py --config assets.yml --output build/assets --report build/budget.json
```

The CLI default is `OUTPUT/asset-budget.json`. CMake `blit_assets_yaml(target ...)`
uses `OUTPUT_DIR/target_asset_budget.json` and declares it as a generated output.
Deleting the report causes the asset rule to run again. Settled no-op builds do
not rewrite it. Use separate output directories for independent manifest calls,
or give their CLI reports distinct paths. Reports are produced after successful
asset generation; a failed build can leave an older report beside the failed
outputs, so check the build result before using it.

Schema version 1 contains an ordered `assets` list and `totals`. Each entry names
its manifest target, symbol and source path relative to the manifest. There are
no timestamps or absolute workspace paths, so identical inputs produce identical
reports in different output directories.

| Field | Meaning |
|---|---|
| `source_bytes` | Input file size, including its original container/compression |
| `encoded_bytes` | Generated binary payload size, including format headers and palette |
| `encoding` | Actual RW, PK or RL sprite encoding selected by the existing encoder |
| `width`, `height` | Sprite pixel dimensions |
| `palette_entries`, `palette_bytes` | Entries in the encoded palette and their RGBA byte cost |
| `decoded_pixel_bytes` | One byte per pixel in a decoded palette sprite |
| `load_heap_bytes` | Pixel-buffer allocation made by the SDK sprite loader: zero for borrowed RW, width times height for PK/RL |
| `uncompressed_sprite_bytes` | Equivalent RW container size: 18 + palette bytes + pixel count |
| `encoded_to_uncompressed_ratio` | Encoded container / equivalent RW container, rounded to six decimal places; smaller is better |

Only assets built as images are interpreted as sprites. Raw/binary, map and font
assets retain their exact encoded byte costs; sprite-specific and load-heap
fields are `null`. A raw file beginning with SPRITE is still treated as raw.

The sprite loader borrows the palette from the encoded payload for all three
encodings. Palette bytes are therefore counted in flash, not added to the load
heap estimate. `load_heap_bytes` excludes malloc overhead/alignment, the caller's
surface object and any application copies, conversions or retained resources.

Totals sum encoded payload bytes across emitted assets, including duplicates in
different targets. `known_load_heap_bytes` sums the known sprite allocations as
if each were loaded once simultaneously; it is **not a measured runtime peak**.
`unknown_load_heap_assets` makes unmodelled assets visible. Total encoded bytes
exclude linker alignment, relocation tables, executable code, package metadata
icons/splashes and external game data absent from the manifest. Linker garbage
collection may remove unused arrays. Use the ELF/map and runtime diagnostics for
whole-program flash/RAM budgets. No arbitrary board limit is enforced by this
report.
