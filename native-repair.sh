#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
OPS="${DSH_OPS_HOME:-$SCRIPT_DIR}"
PLATFORM_NODE_OPTIONS=$(node -e 'process.stdout.write("--require="+JSON.stringify(process.argv[1]))' "$OPS/compat/build/platform-shim.cjs")
: "${REPO:?REPO required}"
cd "$REPO"
SHARP=$(find node_modules/.pnpm -maxdepth 4 -type d -name sharp -path '*sharp@*' 2>/dev/null | head -1 || true)
if [ -n "$SHARP" ] && node -e 'require(process.argv[1]).versions.vips' "$PWD/$SHARP" >/dev/null 2>&1; then
  echo "   sharp        OK"
else
  if [ -n "$SHARP" ]; then
    echo "   sharp BROKEN — auto-repairing..."
    cd "$SHARP"
    # sharp's install/build.js require()s node-gyp AND node-addon-api as
    # modules (not PATH commands); pnpm's strict layout puts neither in sharp's
    # dependency closure, so NODE_PATH must name the directory that CONTAINS
    # each package — the package directory itself does not resolve.
    NODE_GYP_HOME="$(npm root -g 2>/dev/null || true)"
    if [ ! -d "$NODE_GYP_HOME/node-gyp" ]; then
      # <node_modules>/node-gyp/bin/node-gyp.js → three dirnames land on <node_modules>
      NODE_GYP_HOME="$(dirname "$(dirname "$(dirname "$(readlink -f "$(command -v node-gyp)")")")")"
    fi
    ADDON_API_HOME="$(dirname "$(find "$REPO/node_modules/.pnpm" -maxdepth 3 -type d -name node-addon-api -path '*node-addon-api@*' 2>/dev/null | head -1 || true)")"
    # No @img/sharp-* prebuilt exists for android and pnpm installs none, so the
    # binding has to compile against Termux's packaged libvips (pkg-config
    # vips-cpp). sharp >= 0.35 requires libvips >= its minimumLibvipsVersion
    # (8.18.7), which termux-main carries; install it instead of reporting a
    # repair failure the environment made impossible.
    VIPS_MIN=$(node -p 'require(process.argv[1]).minimumLibvipsVersion' "$REPO/$SHARP/dist/libvips.cjs" 2>/dev/null || echo 8.18.7)
    if ! pkg-config --exists vips-cpp 2>/dev/null; then
      echo "   sharp: libvips missing (needs >= $VIPS_MIN) — pkg install -y libvips"
      echo "Install libvips using host pkg before updating" >&2; exit 1
    fi
    if pkg-config --exists vips-cpp 2>/dev/null; then
      NODE_PATH="${NODE_GYP_HOME}${ADDON_API_HOME:+:$ADDON_API_HOME}" \
      SHARP_FORCE_GLOBAL_LIBVIPS=true \
      NODE_OPTIONS="$PLATFORM_NODE_OPTIONS${NODE_OPTIONS:+ $NODE_OPTIONS}" \
        node install/build.js 2>&1
      # Skip an existing sharp-android-* copy: it sorts first and would shadow the
      # binding this run just built.
      SRC_NODE=""; for candidate in src/build/Release/sharp-*.node; do [[ "$candidate" == *sharp-android-* ]] && continue; [ -f "$candidate" ] || continue; SRC_NODE="$candidate"; break; done
      # sharp names the built binding after the build-time flavor
      # (linuxnull-arm64 under platform-shim) but loads it at runtime as
      # sharp-<platform>-<arch> with platform 'android'.
      if [ -n "$SRC_NODE" ]; then
        SHARP_VER=$(node -p 'require(process.argv[1]).version' "$REPO/$SHARP/package.json" 2>/dev/null || echo unknown)
        cp "$SRC_NODE" "src/build/Release/sharp-android-$(node -p process.arch)-$SHARP_VER.node"
      fi
    else
      echo "   !! sharp: still no libvips — cannot build the Android binding"
    fi
    cd "$REPO"
    if node -e 'require(process.argv[1]).versions.vips' "$PWD/$SHARP" >/dev/null 2>&1; then
      echo "   sharp REPAIRED"
    else
      echo "   !! sharp REPAIR FAILED"
    fi
  fi
fi
NPTY=$(find node_modules/.pnpm -maxdepth 4 -type d -path '*node-pty@*' 2>/dev/null | head -1 || true)
if [ -n "$NPTY" ] && node -e 'require(process.argv[1]).native' "$PWD/$NPTY/node_modules/node-pty/lib" >/dev/null 2>&1; then
  echo "   node-pty     OK"
else
  if [ -n "$NPTY" ]; then
    echo "   node-pty BROKEN — auto-repairing..."
    cd "$NPTY/node_modules/node-pty"
    NODE_OPTIONS="$PLATFORM_NODE_OPTIONS${NODE_OPTIONS:+ $NODE_OPTIONS}" node-gyp rebuild 2>&1
    cd "$REPO"
    if node -e 'require(process.argv[1]).native' "$PWD/$NPTY/node_modules/node-pty/lib" >/dev/null 2>&1; then
      echo "   node-pty REPAIRED"
    else
      echo "   !! node-pty REPAIR FAILED"
    fi
  fi
fi
KOFFI=$(find node_modules/.pnpm -maxdepth 4 -type d -name koffi -path '*koffi@*' 2>/dev/null | head -1 || true)
if [ -n "$KOFFI" ] && node -e 'require(process.argv[1]).version' "$PWD/$KOFFI/index.cjs" >/dev/null 2>&1; then
  echo "   koffi        OK"
else
  if [ -n "$KOFFI" ]; then
    echo "   koffi BROKEN — auto-repairing..."
    cd "$KOFFI"
    if ! grep -q '!defined(__ANDROID__)' lib/native/base/base.cc 2>/dev/null; then
      sed -i 's/#if defined(__linux__)/#if defined(__linux__) \&\& !defined(__ANDROID__)/' lib/native/base/base.cc 2>/dev/null || true
    fi
    # bionic gaps beyond statx: SYS_getrandom is a glibc alias bionic lacks
    # (use __NR_getrandom), and <sys/syscall.h> is only included for
    # non-android linux in upstream base.cc — add it for __ANDROID__ too.
    if ! grep -q 'syscall(__NR_getrandom' lib/native/base/base.cc 2>/dev/null; then
      sed -i 's/syscall(SYS_getrandom/syscall(__NR_getrandom/' lib/native/base/base.cc 2>/dev/null || true
    fi
    if ! grep -q 'bionic syscall numbers' lib/native/base/base.cc 2>/dev/null; then
      awk '/^#if defined\(__linux__\) && !defined\(__ANDROID__\)$/ && !done {
        print "// bionic syscall numbers (__NR_*) live in <sys/syscall.h>"
        print "#if defined(__ANDROID__)"
        print "    #include <sys/syscall.h>"
        print "#endif"
        done=1
      } { print }' lib/native/base/base.cc > lib/native/base/base.cc.new && mv lib/native/base/base.cc.new lib/native/base/base.cc
    fi
    NODE_OPTIONS="$PLATFORM_NODE_OPTIONS${NODE_OPTIONS:+ $NODE_OPTIONS}" node ./cnoke.cjs -P . -D src/koffi --prebuild --release 2>&1
    mkdir -p build/koffi/android_arm64
    cp build/koffi/linux_arm64/*/Release/Output/koffi.node build/koffi/android_arm64/ 2>/dev/null || true
    cd "$REPO"
    if node -e 'require(process.argv[1]).version' "$PWD/$KOFFI/index.cjs" >/dev/null 2>&1; then
      echo "   koffi REPAIRED"
    else
      echo "   !! koffi REPAIR FAILED"
    fi
  fi
fi
