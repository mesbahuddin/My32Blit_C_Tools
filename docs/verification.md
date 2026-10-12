# Workspace verification (Phase 0 and Phase 1)

The SDK, Tools, and Boilerplate must be adjacent checkouts named `My32Blit_C`, `My32Blit_C_Tools`, and `My32Blit_C_Boilerplate`. Verification resolves them relative to this script, so the working directory and drive letter do not matter.

## Setup

The complete build workflow is currently tested on Windows. Install CMake, Ninja, Git, and ARM GCC and put their executables on PATH. The toolchain also supports its existing STM32CubeCLT discovery logic. The asset CMake helper still expects the Tools `.venv/Scripts/python.exe`; portable Python discovery is P5 work.

For a new checkout, run from the workspace root:

```powershell
python -m venv My32Blit_C_Tools/.venv
& My32Blit_C_Tools/.venv/Scripts/python.exe -m pip install -r My32Blit_C_Tools/requirements-verified.txt
```

The tested environment is Python 3.14.3, CMake 4.3.1, Ninja 1.13.2, and GNU Tools for STM32 GCC 14.3.1. The existing Python scripts require Python 3.12 or newer; other versions/platforms have not been certified by this phase. Installing requirements may need network access; verification itself requires no downloads or game assets.

`requirements-verified.txt` pins the direct/transitive packages used by verification, including TTF support. The unrelated `tibs` package present in the developer environment is not required. Keep `requirements.txt` as the existing broad dependency specification until the deliberate packaging update in P5. Update pins only after running full verification and recording the new tested environment.

## One verification command

```powershell
& My32Blit_C_Tools/.venv/Scripts/python.exe -B My32Blit_C_Tools/verify_workspace.py
```

This command checks pinned dependency versions, records repository commits and tool versions, configures fresh MinSizeRel firmware and boilerplate builds, runs offline format tests, and checks the newly generated ELF/package artifacts. It records all compiler output, warnings, errors, test details, and a machine-readable summary under:

```text
My32Blit_C/build/verification/<UTC timestamp>/
  verification.json
  tests.log
  memory-layout.json
  sprite-contract.json
  *-version.log
  *-configure.log
  *-build.log
  firmware/...
  boilerplate/...
```

Use `--build-root <directory>` to place these timestamped outputs elsewhere. Existing build trees are never reused or deleted, and nothing is flashed or copied to an SD card.

## Interpreting results

The P0 baseline intentionally reproduces defects before fixing them. Named `unittest.expectedFailure` cases identify the asset-module import defect and both relocation defects. P0 also found PK padding bits being returned as extra pixels; that case is reserved for P2. An expected failure is a reproduced defect, not a pass or a silent skip. If the defect begins passing, verification fails with an unexpected success until the marker is removed and the correction reviewed.

Normal mode exits zero only when regular tests/builds pass and expected defects are reproduced. Its JSON status is explicitly `baseline_reproduced_with_known_failures`. It must not be used as release approval.

For a release gate, use:

```powershell
& My32Blit_C_Tools/.venv/Scripts/python.exe -B My32Blit_C_Tools/verify_workspace.py --strict
```

Strict mode exits nonzero while any known failure remains. After each fix, remove its expected-failure marker, retaining the regression assertion. Unexpected failures, dependency mismatches, compiler startup failures, and build failures always exit nonzero.

Fast tools-only verification:

```powershell
& My32Blit_C_Tools/.venv/Scripts/python.exe -B My32Blit_C_Tools/verify_workspace.py --tools-only
```

This explicitly skips ARM artifact checks and cannot verify firmware/template compatibility. It still runs package/sprite/map/font fixtures and tools regressions. `--tools-only --strict` demonstrates that the release gate rejects the current defective baseline without rebuilding.

## Coverage and remaining work

See [Phase 0 results](../../My32Blit_C/docs/08_phase0_results.md) for the verified three-repository commit combination. Both fresh working-checkout builds and committed Git-archive exports ran all 14 checks: 10 passed, four expected failures, zero skipped. The exported sources used the already verified Python environment; dependency installation from scratch was not retested.

Fixtures cover RW/PK/RL encoding/decoding, a legacy RELO/BLIT parser sample, map layers/empty tiles/transforms/16-bit indices, and a two-glyph font. Fresh package checks compare the complete packaged executable with the emitted `.bin` and inspect actual ELF relocation values. Memory and sprite reports capture the actual linked heap budget, HOT_DATA section type, and compressed pixel-storage sizes.

These reports are diagnostic evidence, not runtime C-loader/allocator tests. Executable C boundary tests, failure injection, and device checks are required in P1–P4. P0 does not claim all 12 audit findings are covered or corrected. Hardware remains untested.

Phase 1 adds pinned Unicorn CPU emulation and builds three small ARM fixtures from the production heap/startup sources. The full command now runs 18 tests, with 14 passing and four P2 expected failures. It also verifies two oversized custom-section fixtures are rejected by the linker; those intentional compiler errors are labeled `expected_rejection` in the command records. Actual heap and startup instructions are executed offline, including dirty-memory relaunch and retained-log checks. Peripheral initialization is bypassed in the reset-memory test. Device validation remains pending; see [P1 results and compatibility limits](../../My32Blit_C/docs/09_phase1_memory.md).

On this Codex host, the Windows sandbox prevents ARM GCC from starting with an Illegal System DLL Relocation error. Running the command through the approved external execution path worked. A compiler startup failure is an environment failure, not an expected regression.
