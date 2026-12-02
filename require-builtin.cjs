// Android binding for `node-addon-require-builtin` — the native addon DeepSeek
// Harness >= 0.1.6 requires while booting profile resolution.
//
// Why this exists: the published package ships native sources only in its own
// repository and publishes prebuilds for darwin/linux-gnu/win32. On Termux
// (process.platform 'android') its loader finds neither a
// `node-addon-require-builtin-android-arm64` package nor a local build, so every
// dsh boot aborts with "No usable native binding found for
// node-addon-require-builtin-android-arm64".
//
// What the native binding returns is Node's own internal modules. The
// JavaScript equivalent is require() of the internal id, which Node permits
// while --expose-internals is in effect — and both dsh launch entrypoints on
// this device pass it (the dsh-web runit run script and dsh-run).
//
// require-builtin-android-shim.mjs redirects the platform-package specifier
// here, because the loader resolves that specifier by name. Fully reversible:
// drop the --import flag and delete both files.

const EXPOSE_INTERNALS_HINT =
  'node-addon-require-builtin: the Android binding needs --expose-internals '
  + '(no android-arm64 prebuild is published)'

/**
 * Return one of Node's internal modules by id.
 * @param moduleId - Internal module id, e.g. `internal/modules/esm/loader`.
 * @returns The internal module namespace.
 */
function requireBuiltin(moduleId) {
  try {
    return require(moduleId)
  } catch (error) {
    throw new Error(`${EXPOSE_INTERNALS_HINT}; cannot load ${moduleId}`, { cause: error })
  }
}

/**
 * Report whether an internal module id may be reached. The unrestricted variant
 * this binding stands in for forwards every id.
 * @param _moduleId - Internal module id.
 * @returns Always true.
 */
function isAllowedInternalId(_moduleId) {
  return true
}

/**
 * Describe this binding to the loader, which validates backend and ABI tags.
 * `product` is the *short* addon family the loader derives for
 * `node-addon-<product>` packages (see productForPackage in
 * node-addon-native-custom-loader) - not the full package name; anything
 * else is rejected with "native binding product mismatch".
 * @returns Binding metadata; `mode` names this JavaScript stand-in.
 */
function getNativeBindingInfo() {
  return {
    mode: 'js-shim',
    product: 'require-builtin',
    backend: 'napi',
    abi: 'napi-v9',
  }
}

module.exports = { requireBuiltin, isAllowedInternalId, getNativeBindingInfo }
