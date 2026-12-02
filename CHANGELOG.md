# 变更记录

## Unreleased — 分享准备

- 项目许可证选择 Apache-2.0，保留来源复核与上游通知。
- 增加从零安装的 prepare 与只读 preflight，首次准备不启动服务或登记健康。
- 直接调用读取安装配置，wrapper 传递自定义 PREFIX 与工具 PATH。
- 安装阶段完整暂存，命令发布失败时撤销本次新建的运维目录；拒绝已有/损坏软链目标。
- 生成完整 runit run、log/run 和 down 示例。
- 增加从零开始、兼容范围、排障和贡献说明，并扩展隔离回归。
- 保持本地候选状态，不自动发布、接管线上服务或宣称未知平台已兼容。

- NODE_OPTIONS 和原生探针支持空格/引号/中文路径；安装后优先使用 workspace 精确 pnpm，减少旧全局管理器重复切换。

- 匿名导出的提交身份约束改为显式 strict 模式，常规社区贡献不被要求改写其署名历史。

## v0.1.0 distribution

- Add fixed-NDK Android arm64 / API 28 CI builds with 16 KiB ELF alignment.
- Package scripts, shims and wrappers separately from private runtime data.
- Add pinned one-line installation with SHA-256, target/source verification and actual-library smoke before installation.
- Keep source/none modes explicit; CI creates a draft prerelease for target-device validation.
