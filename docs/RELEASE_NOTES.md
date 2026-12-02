Experimental Android arm64 / Termux operations tooling, licensed under Apache-2.0.

Assets include the source bundle (wrappers, shims and scripts), Android arm64 / bionic fence library, build metadata, installer and SHA256SUMS. The fence requires Android API 28+ and uses 16 KiB ELF load alignment. It is an approximate libc write interceptor, not a security sandbox.

The installer defaults to preview. Explicit --apply installs into new isolated directories; it verifies checksums and tests the actual fence on the target device before publishing commands. It does not start services or import profiles. DeepSeek Harness, Node dependencies, credentials and device state are not included.

See README.md and docs/QUICKSTART.md for setup; docs/DISTRIBUTION.md describes CI, local builds and release validation. This draft must pass target-device validation before publication.
