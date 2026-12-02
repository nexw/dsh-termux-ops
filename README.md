# DSH Termux Ops

[English overview](README.en.md)

面向 Android arm64 / Termux 的 DeepSeek Harness 运维工具，覆盖独立版本准备、原生兼容、诊断、升级和数据恢复。项目采用 [Apache-2.0](LICENSE)，来源及上游通知见 [NOTICE](NOTICE.md)。

**当前为实验性版本。** 完整历史实机验收组合只有 DSH 0.2.2-rc.5 / Node 26.3.1 / pnpm 11.28.5；其他上游版本不自动视为兼容。fence 是用户态近似拦截，不能当作安全沙箱。

## 第一次使用

已有 DSH checkout 时，可以一行安装运维工具与 CI 构建的 Android arm64 fence：

~~~sh
curl -fsSL https://raw.githubusercontent.com/nexw/dsh-termux-ops/v0.1.0/install.sh | bash -s -- --source-repo "$HOME/code/deepseek-harness" --apply --disable-hooks
~~~

需 Termux、Android API 28+、bash、curl、Python 3.12+。安装前校验 SHA-256，并在临时目录测试实际的 fence。--disable-hooks 是显式禁用 Git hooks；其他选择及仅预览、本机编译、离线安装见 [CI 与分发](docs/DISTRIBUTION.md)。不会启动服务或导入业务配置。把输出的命令目录加入 PATH 后继续准备 DSH。

从零安装请按 [快速开始](docs/QUICKSTART.md) 走完整路径，DSH checkout 可以尚未构建：

1. 准备 Termux 工具、Node、单独的 npm 和精确 pnpm。
2. python install.py --source-repo <checkout> 预览，确认后显式 --apply。
3. dsh-preflight 检查宿主，再 dsh-prepare <ref> --select 首次构建。
4. 前台验证后，手工接入生成的停用 runit 示例。
5. 显式启动并 adopt-current，之后用 doctor 验证。

安装默认不写配置、不覆盖现有目录、不启动服务、不复制 profile。已构建 checkout 仍可用 bootstrap。目录、PREFIX、服务名和数据根均可配置；直接 Python 调用读取私有安装配置，环境变量优先。

## 常用入口

| 命令 | 用途 |
|---|---|
| dsh-preflight / --json | 只读检查平台、工具、headers、pnpm、libvips 和 hooks 选择 |
| dsh-prepare <ref> --select | 首次准备并选中版本，不启动服务或登记 last-good |
| dsh-update <ref> | 独立目录准备，验证后快照、切换和健康检查 |
| dsh-doctor / --deep | 核心健康、可选插件与真实兼容探针 |
| dsh-rollback | 恢复上一验证目录及对应升级前数据，另存回滚前数据 |

## 文档

- [快速开始](docs/QUICKSTART.md) · [运维与恢复](docs/OPERATIONS.md)
- [兼容范围](docs/COMPATIBILITY.md) · [排障](docs/TROUBLESHOOTING.md)
- [结构与环境变量](docs/ARCHITECTURE.md) · [经验复盘](docs/EXPERIENCE.md)
- [Fence 使用](docs/FENCE.md) · [安全限制](SECURITY.md) · [脱敏](docs/PRIVACY.md) · [公开前复核](docs/OPEN_SOURCE_REVIEW.md)
- [CI 与分发](docs/DISTRIBUTION.md) · [贡献](CONTRIBUTING.md) · [变更记录](CHANGELOG.md) · [验证范围](docs/VALIDATION.md)

## 开发检查

需要 Python 3.12+、Node 和 ShellCheck。普通检查不需要 DSH 业务数据：

~~~sh
python scripts/check.py
python scripts/check.py --fence
python scripts/check_publication.py --history
~~~

仓库包含 wrapper、Node preload、ESM hooks、平台/lefthook 构建 shim、pnpm 入口、fs 原子发布与 fence C 源码。运行目录、配置、凭证、日志、备份和二进制不属于公开源码。源码扫描通过仍需人工复核发布归档与来源；源代码整理不会替换本机正在运行的运维实现。
