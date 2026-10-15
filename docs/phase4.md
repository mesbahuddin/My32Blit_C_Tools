# P4 verification

The verifier builds and executes the actual firmware save/file implementation,
standalone API bridge and audio lifecycle code in bounded ARM fixtures. Tests
cover independent app/slot namespaces, corrupt/truncated records, backup recovery,
failed/short writes and commits, append without truncation, pool cleanup,
negotiated ABI extension access, output ownership and callback/PCM reset.

All 66 strict checks and fresh firmware/template builds pass. Device validation
remains pending. See adjacent SDK `docs/14_phase4_api_saves_outputs.md` and
Boilerplate `diagnostics/P4.md` for the exact contracts, artifacts and device gate.
Run using the pinned environment and `verify_workspace.py --strict`.
