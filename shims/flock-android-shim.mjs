// Termux/Android redirect for `@deepseek-ai/node-addon-system/flock` — the
// native POSIX session write-lock behind dsh's JSONL session persistence.
//
// Why: the entry's loadBinding() gates on process.platform === 'linux' |
// 'darwin' and resolves a `node-addon-system-<platform>-<arch>` platform
// package. DeepSeek Harness publishes no android-arm64 prebuild, so on Termux
// (platform 'android') every session materializing write throws
// "flock is not supported on android-arm64" and creating a session fails.
// Android's kernel and bionic libc DO support flock(2); only the official
// binary is missing.
//
// Fix: compile native/system/packages/entry/src/flock.c (pure Node-API, no
// glibc/musl specifics) with the Termux clang against $PREFIX/include/node,
// place the .node in the selected runtime's native/system.node, then —
// loaded via --import by the dsh launch script — register an ESM resolve hook
// that redirects the bare specifier '@deepseek-ai/node-addon-system/flock' to
// THIS module. The tryLockExclusive contract below mirrors the official entry
// verbatim, so lease semantics (kernel-arbitered LOCK_EX|LOCK_NB, EAGAIN →
// SessionAlreadyOwnedError) are preserved. No repo changes, fully reversible:
// drop the --import flag and delete this file to restore stock behavior.

import { createRequire } from 'node:module'
import { getSystemErrorName } from 'node:util'
import { registerHooks } from 'node:module'

const shimUrl = import.meta.url
const NATIVE_PATH = `${process.env.DSH_COMPAT_DIR}/native/system.node`

registerHooks({
  resolve(specifier, context, nextResolve) {
    if (specifier === '@deepseek-ai/node-addon-system/flock') {
      return { url: shimUrl, shortCircuit: true }
    }
    return nextResolve(specifier, context)
  },
})

const require = createRequire(import.meta.url)
const binding = require(NATIVE_PATH)

/**
 * Attempt an exclusive, nonblocking POSIX flock on the caller's descriptor.
 * Mirror of the official entry contract: syscall runs in async work; errno 0
 * resolves, contention rejects with EAGAIN/EWOULDBLOCK, other failures reject
 * with code/errno/syscall='flock'. The binding never opens, duplicates, or
 * closes the descriptor.
 * @param fd - Open file descriptor to lock; ownership remains with the caller.
 * @returns A promise resolving to void on acquisition.
 */
export async function tryLockExclusive(fd) {
  const errno = await new Promise((resolve) => {
    binding.tryLock(fd, resolve)
  })
  if (errno === 0) return
  const code = getSystemErrorName(-errno)
  throw Object.assign(new Error(`${code}: flock failed`), {
    code,
    errno,
    syscall: 'flock',
  })
}
