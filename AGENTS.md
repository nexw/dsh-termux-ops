# Repository maintenance

This is a source-only local publication candidate. Runtime directories, DSH profiles, credentials, logs, snapshots, binaries and deployment Git history must stay out of this repository and its archives.

Run `python scripts/check.py` after code changes. Use `--fence` only for the real temporary build/smoke on a supported Termux host. No test may modify the user's installed commands, service, DSH checkout or data.

The installer defaults to a plan and must not silently deploy or restart services. Keep path examples synthetic or environment-derived. Preserve the explicit distinction between historical deployment evidence and tests of this export.

Treat the LD_PRELOAD fence as an approximate userspace restriction. Do not claim kernel isolation or conceal failures behind compatibility shims. A project license and source provenance still need owner review before publication.
