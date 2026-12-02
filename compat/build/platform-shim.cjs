// Shim Termux's Android platform label to linux so node-gyp compiles
// native addons against the Termux toolchain instead of demanding an NDK.
// Termux node binaries are aarch64-linux; 'android' is only a label that
// leaks into process.config.variables.OS (which node-gyp copies verbatim
// into config.gypi, activating gyp's android branch and its required
// android_ndk_path variable).
Object.defineProperty(process, 'platform', { value: 'linux' });
if (process.config?.variables?.OS === 'android') {
  // process.config is frozen; replace it with a modified deep copy.
  const cfg = JSON.parse(JSON.stringify(process.config));
  cfg.variables.OS = 'linux';
  Object.defineProperty(process, 'config', { value: cfg });
}
