# DSH Termux Ops

用于 DeepSeek Harness 在 Android/Termux 上的升级、运行、诊断与兼容性适配。

**状态：本地开源评估候选，尚未发布，尚未选择项目许可证。** 先阅读 [开源评估清单](docs/OPEN_SOURCE_REVIEW.md)、[脱敏说明](docs/PRIVACY.md) 和 [安全限制](SECURITY.md)。本仓库未导入原部署的 Git 历史或运行数据，也不会在检查或默认安装预览中变更现有服务。

## 包含什么

- 独立 worktree 准备、冻结安装、原生修复、官方构建、数据快照、原子切换和失败恢复。
- 单一 CLI / runit 启动定义，版本专属 shim 与原生绑定快照。
- Node preload、ESM resolve/load hooks、平台与包管理器 wrapper。
- LD_PRELOAD fence 的 C 源码、构建脚本、runner 和基础行为测试。
- 带 Cookie 的鉴权健康检查、默认只读 doctor、显式深度探针。
- 隔离回归测试、源码/历史脱敏扫描，以及 [本次经验复盘](docs/EXPERIENCE.md)。

组件与变量详见 [结构说明](docs/ARCHITECTURE.md) 和 [运维手册](docs/OPERATIONS.md)。

## 先检查，再安装

需要 Python 3.12+（实际部署验证为 3.13）、Node 24.9+、Bash、Git；代码检查还需 ShellCheck。原生编译需 Termux clang、Node headers、node-gyp、pkg-config 与 libvips。pnpm 使用目标 DSH checkout 的精确 packageManager 版本。

```sh
python scripts/check.py
# Android/Termux 下从本仓库 C 源码编译临时 fence 并做基础检查：
python scripts/check.py --fence
```

这些测试只在临时目录写入，不更新 DSH、安装命令或重启服务。深度 DSH 探针需要实际已构建的 DSH checkout，未包含在通用检查中。

安装默认仅展示计划：

```sh
python install.py --source-repo "$HOME/code/deepseek-harness"
```

实际安装须显式追加 `--apply`，默认目标是一个新的运维目录。已有命令发生冲突时拒绝覆盖。该安装器生成 wrapper 和 runit 示例，不启用或重启 runit，不重命名分支，不修改 profile，不替换现有运维环境。

```sh
python install.py --source-repo "$HOME/code/deepseek-harness" \
  --ops-home "$HOME/.local/share/dsh-termux-ops-review" \
  --bin-dir "$HOME/.local/bin/dsh-termux-ops-review" --apply
```

初始版本准备、显式禁用 Git hooks 的选择、服务接入和回滚语义见 [运维手册](docs/OPERATIONS.md)。不要直接将仓库当作已部署运行目录。

## 验证范围

原部署在 DSH 0.2.2-rc.5 / Android arm64 / Node v26.3.1 / pnpm 11.28.5 上完成过新 worktree 安装、host/client/Vite 构建、真实 flock/PTY/附件探针和服务切换。它是一个历史验证组合，不代表其他版本已获得兼容性保证。

本仓库对路径、安装方式和默认目录进行了整理，必须以本仓库检查结果为准；整理期间未替换线上实现。fence 基础测试不证明安全隔离，也不证明旧部署二进制与这里的源码相同。

本地运行时可有可选插件导入失败；核心 HTTP 健康并不代表所有插件已激活。doctor 将此类情况单独列出。
