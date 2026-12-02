// Mocked faults exercise paths that cannot reliably be induced on a real filesystem.
const assert = require('node:assert/strict')
const vm = require('node:vm')
const fsReal = require('node:fs')
const source = fsReal.readFileSync(__dirname+'/shims/fs-link-shim.cjs','utf8')
const makeError = code => Object.assign(new Error(code),{code})
function fixture(nativeError) {
  const files=new Map([['/fixture-user/.dsh/source','contents']])
  const counts={link:0,copy:0}
  const nativeLink=async (a,b)=>{ counts.link++; if(nativeError)throw makeError(nativeError); if(files.has(b))throw makeError('EEXIST');files.set(b,files.get(a)) }
  const fs={
    constants:fsReal.constants,
    promises:{
      link:nativeLink,copyFile:async(a,b)=>{counts.copy++;files.set(b,files.get(a))},
      open:async()=>({sync:async()=>{},close:async()=>{}}),
      unlink:async p=>{if(!files.delete(p))throw makeError('ENOENT')}
    },
    linkSync:(a,b)=>{if(nativeError)throw makeError(nativeError);if(files.has(b))throw makeError('EEXIST');files.set(b,files.get(a))},
    copyFileSync:(a,b)=>files.set(b,files.get(a)),
    openSync:()=>42,closeSync:()=>{},fsyncSync:()=>{},
    statSync:()=>({isDirectory:()=>true}),
    unlinkSync:p=>{if(!files.delete(p))throw makeError('ENOENT')}
  }
  const openSync=fs.openSync,statSync=fs.statSync
  const binding={renameNoReplace:(a,b)=>{if(files.has(b))return 17;files.set(b,files.get(a));files.delete(a);return 0}}
  const req=p=>p==='node:fs'?fs:p==='node:module'?{syncBuiltinESMExports(){}}:p.endsWith('fs-publish.node')?binding:require(p)
  vm.runInNewContext(source,{require:req,process:{platform:'android',env:{HOME:'/fixture-user',DSH_COMPAT_DIR:'/compat'}},module:{exports:{}},Buffer,URL})
  assert.equal(fs.openSync,openSync);assert.equal(fs.statSync,statSync)
  return {fs,files,counts}
}
;(async()=>{
  let f=fixture()
  await f.fs.promises.link('/fixture-user/.dsh/source','/fixture-user/.dsh/native')
  assert.equal(f.counts.copy,0)
  f=fixture('EACCES')
  await f.fs.promises.link('/fixture-user/.dsh/source','/fixture-user/.dsh/dest')
  assert.equal(f.files.get('/fixture-user/.dsh/dest'),'contents')
  assert.equal(f.counts.link,1)
  await assert.rejects(f.fs.promises.link('/fixture-user/.dsh/source','/fixture-user/.dsh/dest'),{code:'EEXIST'})
  assert.equal(f.files.get('/fixture-user/.dsh/dest'),'contents')
  assert.ok(![...f.files.keys()].some(p=>p.includes('.dsh-publish-')))
  await assert.rejects(f.fs.promises.link('/outside/source','/outside/dest'),{code:'EACCES'})
  assert.equal(f.counts.copy,2)
  f.fs.linkSync('/fixture-user/.dsh/source','/fixture-user/.dsh/sync')
  assert.throws(()=>f.fs.linkSync('/fixture-user/.dsh/source','/fixture-user/.dsh/sync'),{code:'EEXIST'})
  await new Promise((resolve,reject)=>f.fs.link('/fixture-user/.dsh/source','/fixture-user/.dsh/callback',e=>e?reject(e):resolve()))
  f=fixture('EIO')
  await assert.rejects(f.fs.promises.link('/fixture-user/.dsh/source','/fixture-user/.dsh/dest'),{code:'EIO'})
  assert.equal(f.counts.copy,0)
  console.log('PASS native-first, scoped fallback, async/sync/callback, EEXIST, EIO, temporary cleanup and unchanged fs APIs')
})().catch(e=>{console.error(e);process.exitCode=1})
