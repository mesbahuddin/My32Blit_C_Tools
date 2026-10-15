# @NAME@

A minimal standalone 32Blit C game. D-pad moves the icon, A changes the background colour, and HOME exits through the firmware. `init`, integer-returning `update` and `render` are the user callbacks. Return zero from update to continue.

From this directory, using CMake/Ninja/ARM GCC and the SDK Tools Python environment:

```powershell
cmake --preset MinSizeRel
cmake --build --preset MinSizeRel
```

The package is `build/MinSizeRel/@NAME@.blit`. Default builds include packaging; `@NAME@_package` is the explicit package target. Validate it with the SDK Tools `blit.py validate` command before copying it to the handheld's `/games` directory.

`game.c` contains the game; `assets.yml` builds the icon, `metadata.yml` controls the launcher title/icon, and `syscalls.c` supplies the bounded newlib heap. Keep `_sbrk` bounded by `__heap_start`/`__heap_end`. The SDK supplies startup, callbacks, drawing and the linker script.

The stable save identity is `@SAVE_ID@`. Keep it when renaming the package, and use a different ID for an independent game. The starter selects the identity but does not write any saves. Hardware acceptance is separate from build/package validation.

The presets/CMake file reference the SDK selected during generation, using a relative path when possible. Move the SDK and game together to preserve that relationship. If relocating the SDK independently, update `BLIT_SDK_PATH` and the preset's `toolchainFile`, or configure a fresh directory with both `-DBLIT_SDK_PATH=...` and `-DCMAKE_TOOLCHAIN_FILE=...`. `-DPython3_EXECUTABLE=...` selects another configured Python environment.
