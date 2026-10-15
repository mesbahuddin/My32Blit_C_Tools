# Tools hardening plan

The coordinated plan is [32Blit C hardening and improvement plan](../../My32Blit_C/docs/06_hardening_plan.md).

Implementation branch: `codex/32blit-hardening`. Pre-fix baseline: `db56b91`.

Tools work is concentrated in P0 (regression fixtures), P2 (sprite contracts, complete/correct relocation handling, module import cleanup, package inspection/validation), and P5 (dependency tracking, portable tool discovery, reproducible setup, and verified documentation).

Recommended follow-on features are a minimal project generator, asset RAM/flash budget reports, and deterministic package diagnostics. Coordinate format/API changes with the SDK and record compatible repository commits together.

P0 through P5 core acceptance is complete. P5 build implementation, corrected documentation, presets and all 70 strict host/ARM checks pass; all 33 examples plus Doom/Prince build/package successfully. P5 device acceptance passed: playground save/output/relaunch, corrected Doom/Prince smoke and final SD CRC/integrity checks. Broader game/example coverage remains outside this core gate. See the [current release matrix](../../My32Blit_C/docs/15_phase5_release.md), [verification](verification.md), and coordinated plan for exact evidence/limits. The CI service has not been dispatched. Generated code indexes were deleted at the user's request and remain ignored.
