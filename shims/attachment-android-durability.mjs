// Only the attachment store's ancestor-fsync operation may tolerate EACCES.
// Never replace open(), stat(), or file handles globally.
import { registerHooks } from 'node:module'
import { homedir } from 'node:os'
import { dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
const ancestors = new Set()
for (const base of [homedir(), homedir().replace('/data/data/', '/data/user/0/')]) {
  let p = dirname(dirname(base))
  while (true) { ancestors.add(p); const parent = dirname(p); if (parent === p) break; p = parent }
}
const original = 'const handle = await open(path, constants.O_RDONLY);'
const replacement = `let handle;
try { handle = await open(path, constants.O_RDONLY); }
catch (error) {
  if (process.platform === "android" && ["EACCES", "EPERM"].includes(error?.code)
      && ${JSON.stringify([...ancestors])}.includes(path)) {
    if (!globalThis[Symbol.for("dsh.termux.ancestorFsyncWarning")]) {
      globalThis[Symbol.for("dsh.termux.ancestorFsyncWarning")] = true;
      process.emitWarning("Android denies ancestor directory fsync; DSH-owned directories still fsync normally", { code: "DSH_ANDROID_ANCESTOR_FSYNC" });
    }
    return;
  }
  throw error;
}`
registerHooks({
  load(url, context, nextLoad) {
    const result = nextLoad(url, context)
    if (process.platform !== 'android' || !url.startsWith('file:')) return result
    if (!/\/packages\/attachment\/attachment-local\/lib\/[^/]+\.js$/.test(fileURLToPath(url))) return result
    const text = typeof result.source === 'string' ? result.source : Buffer.from(result.source || '').toString()
    if (!text.includes('async function syncDirectory(path)')) return result
    if (text.split(original).length !== 2) throw new Error('DSH attachment durability shim no longer matches upstream; run dsh-doctor --deep')
    return { ...result, source: text.replace(original, replacement) }
  },
})
