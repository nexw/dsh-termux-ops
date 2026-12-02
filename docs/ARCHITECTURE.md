# 结构与作用域

| 路径 | 作用 |
|---|---|
| preflight.py | 只读宿主检查与精确 pnpm pin 解析 |
| ops.py | 升级、健康检查、状态、快照和恢复编排 |
| launch.sh / bin/dsh-run | 单一 Node 启动参数定义 |
| build.sh / native-repair.sh | 官方构建与受限的 Android 原生修复 |
| shims/ | fs、ripgrep、flock、require-builtin、terminal inspector、附件祖先 fsync 兼容 |
| compat/build/ | 仅限构建进程的 platform 和 lefthook resolve shim |
| compat/wrappers/pnpm | 通过 Node 直调 pnpm，保留 LD_PRELOAD |
| require-builtin.cjs | Node 内部模块读取适配，要求 --expose-internals |
| native/fs-publish.c | renameat2(RENAME_NOREPLACE) 无覆盖发布 |
| native/fence/dsh-fence.c | 近似用户态写围栏源码 |
| fence-runner.sh | 参数校验、显式工作区及 preload 组合 |
| scripts/build_fence.py | 在指定输出路径编译 fence，不安装系统二进制 |
| install.py | 默认预览的独立安装器，生成命令和 runit 示例 |
| test* / scripts/check.py | 隔离测试、静态检查与可选 fence 编译检查 |

## 运行链

runit → dsh-run wrapper → launch.sh → 选中 runtime 的 shims/native → DSH built CLI。升级在候选 worktree 中完成依赖和构建，探针通过后停服、快照、切换 current、启动、带 Cookie 检查；失败时恢复旧入口与数据。

状态、日志、运行目录均属于私有部署产物。源码仓库中的模板不自动替换已经运行的 shim 快照。

## 关键变量

| 变量 | 用途 |
|---|---|
| DSH_OPS_HOME | 已安装运维根目录；源码直接调用默认其自身目录 |
| DSH_OPS_STATE | 私有运行状态与日志目录 |
| DSH_SOURCE_REPO | 只作为 fetch/worktree 来源的 DSH checkout |
| DSH_HOME | 受保护的 DSH 数据根 |
| DSH_RUNTIME_DIR | 指定已准备运行目录，通常为 current 软链 |
| DSH_WEB_SVC | runit 服务名 |
| DSH_BUILD_HEAP_MB | client 等进程的默认 Node 堆上限，默认 4096 MiB |
| DSH_FENCE_SO | 显式指定自行编译的 fence，默认安装根的 build/ |
| DSH_RG_PATH | 系统 ripgrep 替代路径 |
| DSH_LEFTHOOK_TERMUX_BIN | 明确指定可执行 lefthook；不得隐式禁用 hooks |
| PREFIX | 标准 Termux 前缀，不是个人目录 |

flock.c 在准备 runtime 时从用户所选的 DSH checkout 编译，不在本仓库复制上游 C 源码。构建平台伪装只用于单个原生模块修复，不应全局覆盖 Android 平台标签。
