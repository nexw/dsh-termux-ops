# CI 构建与下载安装

## 分发范围

| 内容 | 分发方式 | 原因 |
|---|---|---|
| Python、Shell wrapper、Node shim | 同一个版本的源码包 | 不需要转成机器码，便于审查 |
| fence.so | Android NDK 27.2.12479018 / arm64 / API 28 交叉编译 | 用户安装工具时无需编译器；16 KiB ELF 对齐 |
| fs-publish、flock、Koffi、node-pty 等 | 仍由 dsh-prepare 在宿主构建 | 与 DSH checkout、Node headers 和依赖版本有关 |
| DSH、Node、pnpm、业务配置 | 不随包分发 | 运维工具和业务数据分开维护 |

CI 在 Ubuntu 检查源码与隔离测试，使用固定 NDK 编译 Android bionic 库。Ubuntu 上的构建成功不代表已经在 Android 上执行过；安装器会用实际的库在临时工作区验证基本允许/拒绝行为。此验证不能证明安全隔离。

## 一行安装

在 Termux 中准备 bash、curl、Python 3.12+，并已有 DSH Git checkout 后：

~~~sh
curl -fsSL https://raw.githubusercontent.com/nexw/dsh-termux-ops/v0.1.0/install.sh | bash -s -- --source-repo "$HOME/code/deepseek-harness" --apply --disable-hooks
~~~

这是运维工具的一行安装，不包含 DSH 模型配置、业务 profile 和服务启动。--disable-hooks 表示明确选择禁用本地 Git hooks；需要 hooks 的用户省略它，并按快速开始提供可工作的 lefthook。删除 --apply 可只预览；安装不会覆盖已有 ops-home 或 bin-dir。默认命令目录是 $HOME/.local/bin/dsh-termux-ops，需加入 PATH。运行 dsh-preflight 后按 [快速开始](QUICKSTART.md) 构建 DSH。

默认下载预构建 fence。只装脚本用 --fence none；要本机编译用 --fence source（需 clang）。错误架构、过旧 Android、校验不一致、下载失败和测试失败都会停止，不会静默降级。fence 安装根不能含空白或冒号，因为 LD_PRELOAD 的格式限制；仅脚本模式仍支持带空格的路径。

安装引导固定版本，DSH_RELEASE_VERSION 可以显式选择其他 release，DSH_RELEASE_REPO 可以指向 fork 的 owner/repository。每个版本的引导脚本也能经 GitHub Release 下载。DSH_INSTALL_ASSET_DIR 仅用于明确指定本地离线资产目录，测试可用它避免网络；该目录的 SHA256SUMS 必须来自可信发行包。

更便于审查的等价方式：

~~~sh
curl -fL -o install-dsh-ops.sh https://raw.githubusercontent.com/nexw/dsh-termux-ops/v0.1.0/install.sh
less install-dsh-ops.sh
bash install-dsh-ops.sh --source-repo "$HOME/code/deepseek-harness"
bash install-dsh-ops.sh --source-repo "$HOME/code/deepseek-harness" --apply
~~~

SHA256SUMS 校验的是资产一致性；清单和文件来自同一个 GitHub Release，不是独立数字签名。安装器还检查源码与二进制对应关系、ELF 目标、Android API 和实际加载行为。不要从不受信任的镜像替换清单。

## 维护者发布

1. 修改后运行 python scripts/check.py；Termux 上额外运行 python scripts/check.py --fence。
2. 提交并推送。CI 对 main 和 PR 做检查、交叉编译、上传 artifact，不发布。
3. 创建并推送 v* 标签。CI 打包源码与元数据并创建 prerelease 草稿，不自动公开下载入口。
4. 在 Termux 下载草稿的所有资产到一个新目录，然后运行 python scripts/smoke_release.py --assets <资产目录> --source-repo <DSH checkout>。脚本核对 SHA256SUMS，并进行临时隔离安装、fence 测试和命令验证；可用 --observe-service dsh-web 只读核对原服务 PID。验收不得覆盖已有工具或业务数据。
5. 验收通过后公开草稿。不要替换已发布版本资产；修复发新标签。未来版本需同步引导默认版本、README 示例和工作流中 main 构建使用的版本。

工作流权限默认只读，只有标签发布 job 有 contents:write；第三方 Actions 固定到提交。CI 无需设备、用户凭证、profile 或私有 runner。

本机生成同结构的发布包（必须从干净提交，输出目录必须为空）：

~~~sh
CC=clang python scripts/package_release.py --version v0.1.0 --output dist
~~~

本地 clang 的 Android API 可能高于 CI 的 API 28，因此元数据必须记录真实 compiler target，不能把本地包冒充 CI 包。最终公开分发采用 CI 构建结果。二进制只放 Release，源码 Git 不纳入 .so。release.json 记录归档的源码提交；fence 元数据记录编译器、最低 API、源码和二进制 SHA-256。
