// Android hard-link fallback only for DSH-owned data. All other fs APIs stay native.
'use strict'
const fs = require('node:fs')
const { resolve, join, sep } = require('node:path')
const { fileURLToPath } = require('node:url')
const { randomUUID } = require('node:crypto')
const { getSystemErrorName } = require('node:util')
if (process.platform === 'android') {
  const original = { link: fs.promises.link.bind(fs.promises), linkSync: fs.linkSync.bind(fs) }
  const root = resolve(process.env.DSH_HOME || join(process.env.HOME, '.dsh'))
  const testRoot = process.env.DSH_FS_TEST_ROOT && resolve(process.env.DSH_FS_TEST_ROOT)
  const pathOf = p => resolve(p instanceof URL ? fileURLToPath(p) : Buffer.isBuffer(p) ? p.toString() : p)
  const owns = p => [root, testRoot].filter(Boolean).some(r => pathOf(p).startsWith(r + sep))
  const allowed = (e, from, to) => ['EACCES', 'EPERM', 'ENOTSUP', 'EOPNOTSUPP'].includes(e?.code) && owns(from) && owns(to)
  let binding
  function publish(stage, to) {
    if (!process.env.DSH_COMPAT_DIR) throw new Error('DSH_COMPAT_DIR is required for atomic publication')
    binding ||= require(join(process.env.DSH_COMPAT_DIR, 'native/fs-publish.node'))
    const errno = binding.renameNoReplace(stage, pathOf(to))
    if (errno) {
      const code = getSystemErrorName(-errno)
      throw Object.assign(new Error(code + ': atomic publication failed'), { code, errno: -errno, syscall: 'renameat2', path: pathOf(to) })
    }
  }
  async function fallback(from, to) {
    const stage = pathOf(to) + '.dsh-publish-' + randomUUID()
    try {
      await fs.promises.copyFile(from, stage, fs.constants.COPYFILE_EXCL)
      const h = await fs.promises.open(stage, 'r')
      try { await h.sync() } finally { await h.close() }
      publish(stage, to)
    } finally { await fs.promises.unlink(stage).catch(e => { if (e.code !== 'ENOENT') throw e }) }
  }
  fs.promises.link = async function(from, to) {
    try { return await original.link(from, to) } catch (e) {
      if (!allowed(e, from, to)) throw e
      return fallback(from, to)
    }
  }
  fs.link = function(from, to, callback) {
    if (typeof callback !== 'function') throw new TypeError('link callback must be a function')
    fs.promises.link(from, to).then(() => callback(null), callback)
  }
  fs.linkSync = function(from, to) {
    try { return original.linkSync(from, to) } catch (e) {
      if (!allowed(e, from, to)) throw e
      const stage = pathOf(to) + '.dsh-publish-' + randomUUID()
      try {
        fs.copyFileSync(from, stage, fs.constants.COPYFILE_EXCL)
        const fd = fs.openSync(stage, 'r')
        try { fs.fsyncSync(fd) } finally { fs.closeSync(fd) }
        publish(stage, to)
      } finally { try { fs.unlinkSync(stage) } catch (error) { if (error.code !== 'ENOENT') throw error } }
    }
  }
  require('node:module').syncBuiltinESMExports()
}
