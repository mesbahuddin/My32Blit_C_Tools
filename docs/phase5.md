# P5 build and release checks

The SDK has one asset helper backed by `blit_cmake.py` for both asset and metadata inputs. New manifests use absolute dependencies and CMake glob membership watches; removed matches also invalidate old generated output. Recursive `**/` patterns include zero levels as in pathlib, using a conservative CMake watcher and the exact Python-resolved dependency set.

Packages have explicit BIN/BLIT outputs and a separate `<app>_package` target. Metadata/icon/splash changes repackage without requiring C source edits/relinking. Compiler scripts/core modules are tracked. A configurable Python interpreter is shared by SDK builds and verification; no Windows-only virtualenv executable is mandatory.

The final strict host/ARM gate passes all 69 checks. All 33 examples and Doom/Prince build, yielding 35 valid packages at three offsets. Presets/CTest were executed locally. The manual self-hosted Windows CI configuration has not been dispatched. [Commands](verification.md), [contracts](tools_reference.md) and [local release matrix/device status](../../My32Blit_C/docs/15_phase5_release.md).
