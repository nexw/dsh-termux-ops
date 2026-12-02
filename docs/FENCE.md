# 使用 fence 前先核对边界

这是 libc 用户态近似写拦截，不能作为不受信任代码的沙箱。请先读 [SECURITY.md](../SECURITY.md)。它不会真正实现 bwrap 的挂载、网络、PID 隔离，也不防止直接 syscall、静态程序、未覆盖接口或可操纵环境等绕过。

## CI 预构建包

[一行安装](DISTRIBUTION.md) 默认使用 CI 交叉编译的 Android arm64 / bionic 库，最低 API 28，16 KiB ELF 对齐。预构建库安装在 ops-home/build/dsh-fence.so，runner 默认使用它。安装器先验证 SHA-256、源码对应关系和目标平台，再运行实际库的基本写入测试；出错停止，不会静默跳过 fence。

## 构建并验证实际要用的库

选择没有空白或冒号的绝对输出路径。LD_PRELOAD 本身把这些字符作为分隔符；给 shell 变量加引号不能改变动态加载器的解析。

~~~sh
export DSH_FENCE_SO="$HOME/.local/lib/dsh-termux-ops/dsh-fence.so"
python scripts/build_fence.py --output "$DSH_FENCE_SO"
DSH_FENCE_SO="$DSH_FENCE_SO" python test_fence.py
~~~

这条测试使用你指定的库；scripts/check.py --fence 则会另编译一个临时库，不能代替对已安装文件的检查。损坏文件、错误架构或其他加载问题仍需要排查；测试通过也不证明安全隔离。

## 独立示例

下面只在新建的临时工作区写一个示例文件：

~~~sh
WORKSPACE="$(mktemp -d)"
mkdir "$WORKSPACE/tmp"
TMPDIR="$WORKSPACE/tmp" DSH_FENCE_SO="$DSH_FENCE_SO" \
  bash fence-runner.sh --bind "$WORKSPACE" "$WORKSPACE" -- \
  /system/bin/sh -c 'printf hello > "$1/result"' probe "$WORKSPACE"
~~~

runner 要求明确的现有绝对 workspace、同路径的单个 --bind，以及 -- 后的命令。它不会沿用旧 DSH_WS。原有 preload 与 termux-exec 会保留，缺失关键参数或不适用的库路径会报错。不要把 errno=EROFS 与内核隔离能力混淆。

## 接入 DSH

本工具不会自动改动 profile。请根据所用 DSH release 的 sandbox-local 配置接口，显式将 runnerCommand 指向安装后的 dsh-fence-runner.sh，并传递 DSH_FENCE_SO。profile 合并语法和字段须以该 release 的文档及真实探针为准，不能把历史示例无条件复制到不同版本。

构建和运维操作应在正常宿主会话运行；被 fence 限制时，不通过清空 LD_PRELOAD 来“修复”它。工作区数据与快照仍由 DSH 和操作系统文件权限管理。
