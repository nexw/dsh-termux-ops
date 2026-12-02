# 兼容范围与适配

## 支持目标与证据

| 项目 | 当前范围 |
|---|---|
| 运行平台 | Android arm64 / Termux；非 Android 或其他架构的预检会拒绝运行适配 |
| Node | 代码要求至少 24.9；完整历史验收为 26.3.1 |
| Python | 至少 3.12；本机验收为 3.13 |
| DSH | 完整历史验收只有 0.2.2-rc.5 |
| pnpm | 从目标 checkout 的 packageManager 精确读取；支持带完整性后缀的声明 |
| 路径 | 支持自定义 PREFIX、安装/状态/源码/数据目录；空格/中文安装目录已做完整准备演练 |
| 服务 | Termux runit；默认安装不启用服务 |
| 源码测试 | 可脱离业务数据执行；其他宿主尚无本项目的实机验收承诺 |

平台常量不是个人路径。通用化目前指配置、安装和诊断，不意味着兼容所有 Android 包名、CPU、Linux 发行版或任意 DSH 上游版本。

## 新版本适配前检查

1. preflight 会报告源码布局、Node/平台、工具、headers、libvips、pnpm 与 hooks 选择。它不下载依赖、不访问 npm、不启动服务。
2. 未验证 DSH 版本会有明确警告。此警告不能替代对 scripts、allowBuilds 和各源码补丁匹配的审阅。
3. 生命周期许可、根目录/workspace postinstall、原生加载与构建记录接口的变化会使准备阶段停止；不要删除检查来强行通过。
4. 在新的独立候选目录执行全新安装和真实探针，再验收服务与数据。不要把温热 node_modules 的成功当作全新安装证据。
5. 更新本文件及 docs/VALIDATION.md，保留实际命令和结果的脱敏摘要。

当前修复包含 Koffi 源码条件、平台构建伪装、require-builtin 内部接口及上游打包字符串匹配；它们仍是版本敏感的适配。数据格式兼容不能由语义版本大小推断。fence 的能力限制见 SECURITY.md。

fence 库的 LD_PRELOAD 路径必须是没有空白或冒号的绝对路径；这与 shell/Node 路径引用是不同约束。详情见 FENCE.md。
