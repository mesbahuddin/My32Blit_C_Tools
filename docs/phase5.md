# P5 build and release checks

The SDK has one asset helper backed by `blit_cmake.py` for both asset and metadata inputs. New manifests use absolute dependencies and CMake glob membership watches; removed matches also invalidate old generated output. Recursive `**/` patterns include zero levels as in pathlib, using a conservative CMake watcher and the exact Python-resolved dependency set.

Packages have explicit BIN/BLIT outputs and a separate `<app>_package` target. Metadata/icon/splash changes repackage without requiring C source edits/relinking. Compiler scripts/core modules are tracked. A configurable Python interpreter is shared by SDK builds and verification; no Windows-only virtualenv executable is mandatory.

The final strict host/ARM gate passes all 70 checks. All 33 examples and Doom/Prince build, yielding 35 valid packages at three offsets. Presets/CTest were executed locally. The manual self-hosted Windows CI configuration has not been dispatched. [Commands](verification.md), [contracts](tools_reference.md) and [local release matrix/device status](../../My32Blit_C/docs/15_phase5_release.md).

Core device acceptance is complete. A rebuilt-game callback mismatch found during Doom's first launch was fixed in SDK declarations and both game consumers, with a negative compiler regression. The corrected Doom/Prince builds run successfully per user testing. Final SD inspection verifies distinct playground values (slot 0 = 1100, slot 1 = 1200), an unchanged slot-1 record after saving slot 0, all 10 primary/backup save CRCs, 22 matching file comparisons and preserved append-log content. The release matrix retains exact commits, hashes and unperformed-test limits.
