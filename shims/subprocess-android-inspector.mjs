// Adapt the one inspector dispatch; fail visibly if the upstream dispatch changes.
import { registerHooks } from 'node:module'
registerHooks({
  load(url, context, nextLoad) {
    const result = nextLoad(url, context)
    if (process.platform !== 'android' || !/\/packages\/subprocess\/subprocess-local\/lib\/[^/]+\.js$/.test(url)) return result
    const text = typeof result.source === 'string' ? result.source : Buffer.from(result.source || '').toString()
    if (!text.includes('function createProcessInspector(')) return result
    const original = 'if (platform === "linux") return new LinuxProcessInspector(arch, internals);'
    if (text.includes(original)) return { ...result, source: text.replace(original, 'if (platform === "linux" || platform === "android") return new LinuxProcessInspector(arch, internals);') }
    if (text.includes('platform === "android"')) return result
    throw new Error('DSH terminal inspector shim no longer matches upstream; run dsh-doctor --deep')
  },
})
