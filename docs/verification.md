# Workspace verification

The SDK, Tools and Boilerplate must be adjacent checkouts named `My32Blit_C`, `My32Blit_C_Tools`, and `My32Blit_C_Boilerplate`. Paths are resolved relative to the script. Full verification runs offline after dependencies are installed; it does not flash hardware or modify the SD card.

## Setup and commands

The verified host is Windows, Python 3.14.3, CMake 4.3.1, Ninja 1.13.2, GNU Tools for STM32 GCC 14.3.1. Python scripts require 3.12+ and CMake requires 3.22+, but minimum versions and other OS workflows are not certified. Put CMake, Ninja and ARM binutils/GCC on PATH; CMake also retains CubeCLT discovery.

From the workspace root:

```powershell
python -m venv My32Blit_C_Tools/.venv
& My32Blit_C_Tools/.venv/Scripts/python.exe -m pip install -r My32Blit_C_Tools/requirements-verified.txt
& My32Blit_C_Tools/.venv/Scripts/python.exe -B My32Blit_C_Tools/verify_workspace.py --strict
```

`requirements.txt` now pins the verified runtime packages, including TrueType support; `requirements-verified.txt` also pins Unicorn for test-only ARM execution. Update deliberately and record a complete passing run. No dependency upgrade was made in P5.

Each invocation creates a fresh timestamped build below `My32Blit_C/build/verification/` or `--build-root <directory>`. Logs contain versions, configure/build output including warnings, linked memory/sprite evidence, individual test results and `verification.json`. Compiler/OS startup errors fail the run. On this Codex host ARM executable startup requires the approved external execution path because the sandbox reports an Illegal System DLL Relocation error.

Strict full verification fails on ordinary failures, remaining expected failures or skipped checks. The current P5 run has 70 passing checks and no expected failures/skips. Historical P0 reports deliberately reproduced four failures; those baseline reports do not describe current release status.

`--tools-only` intentionally omits ARM artifacts/emulation/incremental build checks and reports skipped tests. `--tools-only --strict` still rejects failures/expected failures but allows those explicit skips; it is a fast subset, never the full release gate.

The SDK also exposes the same full strict gate through CTest:

```powershell
Push-Location My32Blit_C
cmake --preset MinSizeRel
cmake --build --preset MinSizeRel
ctest --preset MinSizeRel
Pop-Location
```

CTest starts fresh verification sub-builds; it is not merely a check of cached ELF files. Template configure/build presets are provided too. [Tool selection and package targets](../../My32Blit_C/docs/01_getting_started.md).

## Coverage

The suite covers actual compiled heap/startup behavior, dirty-memory relaunch, RAM ownership/oversize rejection, RW/PK/RL bounded decoding and pixel round trips, maps/fonts, executable relocations at multiple offsets, package/installer malformed input and failure injection, QSPI cache records, file append/save recovery and negotiated API/output cleanup. Peripheral behavior is simulated where ARM fixtures run under Unicorn; device acceptance remains separate.

The P5 incremental check copies template inputs and tool scripts into a disposable build (including paths with spaces). It verifies a settled no-op build, image and palette changes, YAML edits, glob additions/removals, Python formatter changes, metadata-only repackaging, dictionary icon/string splash paths, and recreation of missing `.bin`/`.blit`. It validates emitted packages at a nonzero install offset. User source and assets are never altered by that check.

The 33 examples and Doom/Prince are additional consumers. Use `verify_consumers.py --build-root <new-dir>` with those adjacent folders present. It records per-project build logs and validates every package at offsets 0/64/128 KiB. These projects and game data are not downloaded by the main suite. A package build/validation is not a hardware gameplay test.

## CI

The Tools workflow is manual and targets a self-hosted Windows runner labelled `32blit`, using the same installed compiler/CMake/Ninja/Python versions. It checks out explicit SDK/Boilerplate refs into adjacent folders and installs pinned Python dependencies before the strict gate. No hosted Linux/macOS build is claimed. Provision the runner before dispatching and use the reviewed commit refs after they are pushed. The CI service itself has not been executed from this local session; local Windows preset/strict results are the evidence here. Test/release operations do not publish packages.

## First optional feature: minimal generator

The generator milestone passed **75 checks**, adding five generator checks to the accepted 70-check P5 baseline. These validate metadata/paths/identities, preservation of an existing destination, invalid-input rejection, CLI behavior, and an actual generated project's preset build/package/ARM heap boundaries. The generated package validates at three install offsets. [Generator commands and evidence](project_generator.md). A physical run of the new starter remains unperformed; P5 hardware results are unchanged.

## Optional memory/audio diagnostics

The current strict gate passes **82 checks**, including compiled heap tracking, allocator failure classification, PCM capacity/drop/empty/reset counters, bounded snapshot buffers and API 1.1/1.2 compatibility. A generator check also rejects SDK revisions without the tracked-heap header. All 35 consumers still build/package and validate at three offsets. [Diagnostic contracts and device status](../../My32Blit_C/docs/16_optional_memory_audio_diagnostics.md).

## Optional asset budget report

The budget milestone passes **85 checks**, with no skips or expected failures.
Three new tests cover RW/PK/RL and 1/3/256-entry palettes, unknown raw costs,
deterministic mixed manifests, custom report paths and output-collision rejection.
The existing ARM incremental build test additionally checks report creation,
no-op stability and regeneration after deletion. The feature adds build reports
without changing firmware or asset encoding. [Fields and limits](asset_budget.md).

## Optional installer feedback

The current full strict gate passes **90 checks** with no skips/expected failures.
Five additional ARM tests observe actual installer/cache callbacks to verify
bounded progress, stage order, error classification/first-cause retention,
read-only checksum rejection and retry, and cache-hit/refresh behavior.
[Host results and pending physical UI gates](../../My32Blit_C/docs/18_optional_installer_feedback.md).
