import assert from 'node:assert/strict'
import fs from 'node:fs'
import { createRequire } from 'node:module'
import { pathToFileURL } from 'node:url'
import { join } from 'node:path'
import { spawnSync } from 'node:child_process'
const repo = process.env.DSH_RUNTIME_REPO
const require = createRequire(join(repo,'packages/subprocess/subprocess/package.json'))
const { tryLockExclusive } = await import('@deepseek-ai/node-addon-system/flock')
if (process.argv[2] === '--contend') {
  const fd=fs.openSync(process.argv[3],'r+')
  try { await tryLockExclusive(fd); process.exitCode=3 } catch(e) { assert.ok(['EAGAIN','EWOULDBLOCK'].includes(e.code)); console.log('contended') } finally { fs.closeSync(fd) }
} else {
  const root=process.env.DSH_FS_TEST_ROOT
  assert.ok(root)
  try { const fdRoot=fs.openSync('/', 'r'); assert.equal(typeof fdRoot,'number'); fs.closeSync(fdRoot) } catch(e) { assert.ok(['EACCES','EPERM'].includes(e.code)) }
  const fdHome=fs.openSync(process.env.HOME,'r'); assert.equal(typeof fdHome,'number'); fs.closeSync(fdHome)
  assert.ok(fs.statSync(process.env.HOME).isDirectory())
  assert.ok(fs.statSync(process.env.HOME.replace('/data/data/','/data/user/0/')).isDirectory())
  const lockPath=join(root,'lock')
  const fd=fs.openSync(lockPath,'w+')
  try {
    await tryLockExclusive(fd)
    const child=spawnSync(process.execPath,[...process.execArgv,import.meta.filename,'--contend',lockPath], {env:process.env,encoding:'utf8',timeout:10000})
    assert.equal(child.status,0,child.stderr); assert.match(child.stdout,/contended/)
  } finally { fs.closeSync(fd) }
  const fd2=fs.openSync(lockPath,'r+'); await tryLockExclusive(fd2); fs.closeSync(fd2)
  console.log('PASS filesystem API and cross-process flock contention/release')
  const src=join(root,'source'), dest=join(root,'published')
  fs.writeFileSync(src,'complete-object')
  await fs.promises.link(src,dest)
  await assert.rejects(fs.promises.link(src,dest),{code:'EEXIST'})
  assert.equal(fs.readFileSync(dest,'utf8'),'complete-object')
  const publisher=require(join(process.env.DSH_COMPAT_DIR,'native/fs-publish.node'))
  const stage=join(root,'stage')
  fs.writeFileSync(stage,'new')
  assert.equal(publisher.renameNoReplace(stage,dest),17)
  assert.equal(fs.readFileSync(dest,'utf8'),'complete-object')
  assert.equal(publisher.renameNoReplace(stage,join(root,'new-target')),0)
  console.log('PASS no-replace atomic publication')
  const { Context }=await import(pathToFileURL(require.resolve('@deepseek-ai/cordis')))
  const { default: Runtime }=await import(pathToFileURL(join(repo,'packages/subprocess/subprocess-local/lib/index.js')))
  const rt=new Runtime(new Context())
  const terminal=await rt.spawnTerminal({argv:[process.env.SHELL || '/system/bin/sh','-c','exit 0'],cwd:root,cols:80,rows:24,terminalType:'xterm-256color',env:{...process.env},graceMs:1000})
  await terminal.terminate()
  console.log('PASS PTY allocation and cleanup')
  const { default: Store }=await import(pathToFileURL(join(repo,'packages/attachment/attachment-local/lib/index.js')))
  const store=new Store(new Context(), {})
  const data=Buffer.from('DSH operations attachment probe')
  const ref=await store.saveFile({data,name:'probe.txt'})
  assert.deepEqual(fs.readFileSync(store.fileHostPath(ref)),data)
  await store.saveFile({data,name:'probe.txt'})
  console.log('PASS real attachment publication and deduplication')
}
