# Tools hardening plan

The coordinated plan is [32Blit C hardening and improvement plan](../../My32Blit_C/docs/06_hardening_plan.md).

Implementation branch: `codex/32blit-hardening`. Pre-fix baseline: `db56b91`.

Tools work is concentrated in P0 (regression fixtures), P2 (sprite contracts, complete/correct relocation handling, module import cleanup, package inspection/validation), and P5 (dependency tracking, portable tool discovery, reproducible setup, and verified documentation).

Recommended follow-on features are a minimal project generator, asset RAM/flash budget reports, and deterministic package diagnostics. Coordinate format/API changes with the SDK and record compatible repository commits together.

Phase 0 is complete, including committed clean-source export validation; P1–P5 fixes have not started. See [verification](verification.md) and [Phase 0 results](../../My32Blit_C/docs/08_phase0_results.md). Generated indexes and caches were deleted at the user's request and are now ignored.
