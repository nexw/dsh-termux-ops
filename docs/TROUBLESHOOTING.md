# 排障与反馈

先运行 dsh-preflight，再看 dsh-doctor。前者只检查宿主与源码准备条件；后者要求已选中的 runtime 和已配置的服务。准备日志保存在私有状态目录 runs/，默认不会对外导出。

| 现象 | 检查与处理 |
|---|---|
| npm 不存在 | Termux Node 与 npm 可能分包；核对 QUICKSTART 和预检，不直接清空 PATH |
| node / headers 路径错误 | 确认安装时 --prefix 和实际 PREFIX；wrapper 会传递 PREFIX/PATH，直接 Python 调用读取 installation.json |
| hooks 未配置 | 提供可执行 DSH_LEFTHOOK_TERMUX_BIN，或重新在新目录显式选择 --disable-hooks；不要静默置换真实 hooks |
| current 不存在 | 首次用 dsh-prepare <ref> --select，或对已有官方构建 bootstrap |
| bootstrap 说缺构建记录 | 它只接纳已构建的 checkout；从零安装请用 prepare |
| host-platform 不通过 | 当前运行适配仅支持 Android arm64，Linux 源码检查不是运行适配 |
| packageManager 不支持 | 目标须精确声明 pnpm；不要把 npm/yarn 声明当成 pnpm 继续执行 |
| client OOM / exit 134 | 检查 dsh-preflight 的内存提示与 NODE_OPTIONS，按可用内存设置 DSH_BUILD_HEAP_MB；保留并发/原生空间 |
| bad interpreter / env 找不到 | 使用正常 Termux 会话并保留 termux-exec 预载；包管理入口由 Node 直调，不自动清空 fence 限制 |
| 原生首次安装失败 | 保留冻结锁和完整日志，检查阶段、libvips 和已审阅 Android 修复；不要全局假装 Linux |
| 生命周期审阅失败 | 目标 release 的脚本或 allowBuilds 变了，需要代码适配，不是网络重试能解决 |
| 服务 up 但 doctor 失败 | 核对选中 runtime、端口、日志权限、Cookie 交换以及是否仍运行旧进程；不要把任意 HTTP 响应当作健康 |
| sv: unable to open supervise/ok | termux-services 守护进程可能没启动，按官方说明重开 shell；服务目录须包含可执行 run |
| 日志没有输出 | 安装器现生成 log/run 与 LOGDIR；确认已复制完整示例，应用 run 中保留 exec 2>&1 |
| 可选插件 failed to import | 核对插件 peer API 和当前 DSH，核心鉴权通过不代表该插件工作；不要伪造缺失导出 |
| shim 匹配失败或 Node ABI 改变 | 重新准备新 runtime，检查源码匹配与真实探针，不在运行目录手改绑定 |
| fence 返回 EROFS | 确认明确 workspace 与目标范围；不要通过清空 LD_PRELOAD 绕过限制，维护应在宿主执行 |

## 提交反馈前

先阅读 CONTRIBUTING.md。说明工具提交、DSH/Node/Python/pnpm 版本、CPU、失败阶段、是否全新安装与最小复现。不要附完整 profile、环境文件、备份、会话、token 或未经处理的运行日志。把个人路径替换为 $HOME / $PREFIX 等占位符。

源码脱敏检查只检测配置规则，不能自动证明一份诊断日志可公开。日志不属于源代码发布范围。
