// Termux/Android redirect for `node-addon-require-builtin-android-arm64`.
//
// The loader behind node-addon-require-builtin resolves a per-platform package
// by name; npm publishes none for android-arm64, so the bare specifier is
// answered here with the JavaScript binding in
// the runtime's native directory. Loaded via --import by the dsh-web
// runit run script and by dsh-run; see that binding for the full rationale.

import { registerHooks } from 'node:module'

const PLATFORM_PACKAGE = 'node-addon-require-builtin-android-arm64'
const BINDING_URL = new URL(
  '../native/require-builtin.cjs',
  import.meta.url,
).href

registerHooks({
  resolve(specifier, context, nextResolve) {
    if (specifier !== PLATFORM_PACKAGE) return nextResolve(specifier, context)
    try {
      // A real prebuild wins, so this shim retires itself once upstream
      // publishes an android-arm64 package.
      return nextResolve(specifier, context)
    } catch {
      return { url: BINDING_URL, format: 'commonjs', shortCircuit: true }
    }
  },
})
