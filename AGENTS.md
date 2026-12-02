# Repository maintenance

This repository contains source only; CI distributes generated native libraries as Release assets. Runtime directories, DSH profiles, credentials, logs, snapshots, binaries and deployment Git history must stay out of this repository and its archives.

Run `python scripts/check.py` after code changes. Use `--fence` only for the real temporary build/smoke on a supported Termux host. No test may modify the user's installed commands, service, DSH checkout or data.

The installer defaults to a plan and must not silently deploy or restart services. Keep path examples synthetic or environment-derived. Preserve the explicit distinction between historical deployment evidence and tests of this export.

Treat the LD_PRELOAD fence as an approximate userspace restriction. Do not claim kernel isolation or conceal failures behind compatibility shims. The project uses Apache-2.0. Source provenance and third-party notices still need owner review before publication.
