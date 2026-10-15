# P3 storage verification

The maintained verifier now executes production ARM installer/cache logic with
fault injection, the real write-context guard, and the QSPI driver with actual
HAL headers and simulated hardware responses. All 52 strict tests and fresh
firmware/template builds pass. Device acceptance and final SD cleanup are
complete: both games passed first/repeat launches, nine controlled recovery
checks passed on hardware, and physical SD removal/reinsert recovery was
confirmed. See adjacent
SDK `docs/13_phase3_storage.md` for exact contracts, report and remaining checks.

P3 firmware requires a current image CRC32 in BLITMETA. Rebuild old binaries with
current Tools. `blit.py inspect/validate` retain legacy format diagnostics with
warnings; legacy/no-checksum warnings do not imply acceptance by P3 firmware.
Corrected P2 Doom/Prince packages are compatible. Asset bytes/addresses are
unchanged; the first P3 launch recaches assets to establish versioned records.

Run `python verify_workspace.py --strict --build-root <audit-directory>` from the
pinned environment. Tests include partial-install invalidation and recovery,
corrupt input before erase, complete cache identity despite unchanged headers,
failed I/O/validity-record handling, and unaligned QSPI page writes.
