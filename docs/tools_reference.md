# Asset & Packaging Tools Reference Manual

This document details the software tools, executable packagers, and custom binary formats used by the `My32Blit_C` pipeline.

---

## 1. Pipeline Tools & Script Internals

The SDK assets are processed via Python scripts located in the root of the tools repository.

```mermaid
graph TD
    A[assets.yml] --> B[blit_assets.py]
    B --> C[blit_image.py: PNG -> SPRITE]
    B --> D[blit_map.py: TMX -> MTMX]
    B --> E[blit_font.py: TTF -> FONT]
    C & D & E --> F[blit_pack.py: Binary -> C Source]
    F --> G[assets.c & assets.h]
```

### 1.1 `blit_assets.py` (Asset Pipeline Orchestrator)
* **Description**: Coordinates processing of raw visual and audio files.
* **Internals**:
  1. Parses the game's config manifest `assets.yml`.
  2. Resolves file glob patterns (e.g. `sprites/*.png`).
  3. Invokes the appropriate sub-compiler (`blit_image.py`, `blit_map.py`, or `blit_font.py`) to convert assets into intermediate binary formats.
  4. Calls `blit_pack.py` to merge these binaries into standard C source files (`assets.c`) and header declarations (`assets.h`) containing static byte arrays.

### 1.2 `blit_build.py` (Executable Packager)
* **Description**: Packages ELF executables into flashable `.blit` files containing metadata and relocation lists.
* **Internals**:
  1. Reads the game's properties from `metadata.yml`.
  2. Converts the game's icon PNG into the standard 16x16 sprite mask.
  3. Prepend the 128-byte `blit_game_header_t` to the top of the binary payload.
  4. Parses the relocations section of the compiled ELF file to extract all absolute symbol address offsets.
  5. Appends the count of relocations and the array of 32-bit offsets to the end of the file.

### 1.3 `blit_cmake.py` (CMake Dependency Generator)
* **Description**: Executes at configure-time to parse the asset config file.
* **Internals**: Outputs a list of source/target dependencies into a temporary CMake file, ensuring that the asset compiler runs automatically whenever a PNG, TMX, or TTF file is modified.

---

## 2. Custom Binary Format Specifications

### 2.1 The SPRITE Format
Used for image files, tilesets, and spritesheets.

| Offset (Bytes) | Field Name | Type | Description / Value |
| :--- | :--- | :--- | :--- |
| `0 - 5` | **Magic** | `char[6]` | Identifies format. Set to `'SPRITE'`. |
| `6 - 7` | **Type** | `char[2]` | Format encoding: `'PK'` (Packed palette), `'RL'` (Run-length encoded), `'RW'` (Raw RGB565). |
| `8 - 9` | **Width** | `uint16_t` | Sprite width in pixels. |
| `10 - 11` | **Height** | `uint16_t` | Sprite height in pixels. |
| `12 - 13` | **Palette Size** | `uint16_t` | Number of entries in color palette (max 256). |
| `14 - ...` | **Palette Data** | `uint8_t[]` | Array of RGBA values (4 bytes per color entry). |
| `... - End` | **Pixel Data** | `uint8_t[]` | Encoded pixel values (4-bit indices for PK16, 8-bit for PK256, or raw colors). |

### 2.2 The MTMX Format
Used for Tiled `.tmx` maps.

| Offset (Bytes) | Field Name | Type | Description / Value |
| :--- | :--- | :--- | :--- |
| `0 - 3` | **Magic** | `char[4]` | Identifies format. Set to `'MTMX'`. |
| `4 - 5` | **Width** | `uint16_t` | Map width in tiles. |
| `6 - 7` | **Height** | `uint16_t` | Map height in tiles. |
| `8 - 9` | **Layers Count** | `uint16_t` | Number of layers (e.g. background, collision, foreground). |
| `10 - ...` | **Layers Data** | `uint8_t[]` | Flat array of 8-bit tile index values. Total size: `Width * Height * Layers`. |

### 2.3 The FONT Format
Used for custom typography assets.

| Offset (Bytes) | Field Name | Type | Description / Value |
| :--- | :--- | :--- | :--- |
| `0 - 3` | **Magic** | `char[4]` | Identifies format. Set to `'FONT'`. |
| `4` | **Height** | `uint8_t` | Row height in pixels. |
| `5` | **Ascent** | `uint8_t` | Spacing above baseline. |
| `6` | **Descent** | `uint8_t` | Spacing below baseline. |
| `7 - 262` | **Char Widths** | `uint8_t[256]`| Individual width in pixels for all 256 ASCII characters. |
| `263 - End` | **Bitmap Data** | `uint8_t[]` | Flat bitmask array indicating set/clear pixels for font characters. |
