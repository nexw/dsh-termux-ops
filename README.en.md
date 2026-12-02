# DSH Termux Ops

Experimental operations tooling for DeepSeek Harness on Android arm64 / Termux, licensed under [Apache-2.0](LICENSE). Review [NOTICE](NOTICE.md) for source attribution and source scope.

Start with the [Chinese README](README.md), [quick start](docs/QUICKSTART.md), [compatibility scope](docs/COMPATIBILITY.md), and [security limits](SECURITY.md). Source checks use Python and Node built-ins, plus ShellCheck:

~~~sh
python scripts/check.py
python scripts/check.py --fence   # Supported Termux host only; temporary fresh build
~~~

The installer is plan-only by default. It supports separate source, installation, state, data and command directories. Applying an installation creates wrappers and disabled runit examples; it never starts a service or copies a user's profile. Hooks are disabled only after explicit opt-in.

Use dsh-preflight to check prerequisites, then dsh-prepare <ref> --select for a first isolated build. An already built checkout can instead be bootstrapped. Explicit service setup, adoption, update and data-restoring rollback are documented in the quick start.

Full historical deployment evidence is limited to DSH 0.2.2-rc.5 / Node 26.3.1 / pnpm 11.28.5. Other versions require adaptation and validation. Core authenticated HTTP health does not imply all optional plugins are active.

The LD_PRELOAD fence is approximate userspace interception, not kernel isolation and not suitable for untrusted code. Runtime directories, credentials, snapshots, binaries, logs and installed configurations are excluded from source publication. Automated privacy rules complement, but cannot replace, human review.

## Release installation

With a DSH Git checkout already available in Termux (Android arm64, API 28+, bash, curl and Python 3.12+):

~~~sh
curl -fsSL https://raw.githubusercontent.com/nexw/dsh-termux-ops/v0.1.0/install.sh | bash -s -- --source-repo "$HOME/code/deepseek-harness" --apply --disable-hooks
~~~

The bootstrap downloads a versioned source bundle and CI-built fence, verifies hashes and metadata, and tests the actual library in temporary directories before installation. It does not start a service or import profiles. Remove --apply to preview. --disable-hooks explicitly opts out of Git hooks. Add the printed command directory to PATH. Use --fence none for scripts only or --fence source for local compilation. Existing destination directories are never overwritten. See [CI and distribution](docs/DISTRIBUTION.md).
