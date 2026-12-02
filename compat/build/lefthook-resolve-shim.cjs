#!/usr/bin/env node
// Termux-only preload shim: lefthook's JS wrapper (get-exe.js) resolves its
// platform binary with `require.resolve('lefthook-<os>-<arch>/bin/lefthook')`.
// On Termux process.platform is 'android', but npm only publishes
// lefthook-linux-arm64 etc. — resolution throws MODULE_NOT_FOUND and the
// root postinstall (scripts/install-lefthook.mjs) fails the whole install.
// Build-only resolver. The installer selects a disabled stub only with --disable-hooks.
// Otherwise provide an explicit executable through DSH_LEFTHOOK_TERMUX_BIN.
'use strict'

const Module = require('node:module')

const LE_BIN = process.env.DSH_LEFTHOOK_TERMUX_BIN

// Matches every name the wrapper can ask for (os x arch x optional .exe).
const PLATFORM_BIN = /^lefthook-(?:android|linux|darwin|windows|win32|freebsd|openbsd)-(?:arm64|x64)(?:\/bin\/lefthook(?:\.exe)?)?$/

const originalResolveFilename = Module._resolveFilename
if (typeof originalResolveFilename === 'function' && !originalResolveFilename.__dshLefthookShim) {
  const patched = function (request, ...rest) {
    if (typeof request === 'string' && PLATFORM_BIN.test(request)) {
      if (!LE_BIN) throw new Error('Set DSH_LEFTHOOK_TERMUX_BIN explicitly; hooks are never disabled automatically')
      return LE_BIN
    }
    return originalResolveFilename.call(this, request, ...rest)
  }
  patched.__dshLefthookShim = true
  Module._resolveFilename = patched
}
