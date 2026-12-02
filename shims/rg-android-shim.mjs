// Termux/Android redirect for `@vscode/ripgrep` — the packaged binary behind
// dsh's grep/glob tools (packages/fs/tool-fs-search).
//
// Why: @vscode/ripgrep ships prebuilt binaries only for linux/darwin/win32.
// On Termux process.platform is 'android', so its lib/index.js looks up
// `@vscode/ripgrep-android-arm64` (absent from optionalDependencies), throws
// "Could not find @vscode/ripgrep-android-arm64", and every grep/glob call
// fails with "grep could not start its search command (ripgrep launch failed)".
//
// Loaded via --import by the dsh launch script (dsh-run), this module
// registers an ESM resolve hook that redirects the bare specifier
// '@vscode/ripgrep' to THIS module; tool-fs-search only consumes `rgPath`,
// which we point at the bionic-native system ripgrep (Termux package
// `ripgrep`). No repo changes, fully reversible: drop the --import flag and
// delete this file to restore stock @vscode/ripgrep behavior.

import { registerHooks } from 'node:module'

const shimUrl = import.meta.url

registerHooks({
  resolve(specifier, context, nextResolve) {
    if (specifier === '@vscode/ripgrep') {
      return { url: shimUrl, shortCircuit: true }
    }
    return nextResolve(specifier, context)
  },
})

const DEFAULT_RG = '/data/data/com.termux/files/usr/bin/rg'

// Termux exports $PREFIX (e.g. /data/data/com.termux/files/usr); honor an
// explicit override first so users can point at another rg binary.
export const rgPath =
  process.env.DSH_RG_PATH ??
  (process.env.PREFIX ? `${process.env.PREFIX}/bin/rg` : DEFAULT_RG)
