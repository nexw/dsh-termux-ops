# 验证记录

## 当前分享完善阶段（2026-12-02 至 2026-12-03）

- 46 项隔离 Python 回归：原运维 14 项、安装/脱敏/社区身份 17 项、预检/首次准备 15 项。
- Python/JS 语法、ShellCheck、文档本地链接、文件系统故障模拟及源码扫描通过。
- fence 从收录的 C 源码临时编译并做基础行为测试；新增库路径拒绝测试另行覆盖动态加载器分隔符问题。
- 从本机 DSH checkout 只读建立独立共享 clone，不复用其 node_modules；在空格和中文安装路径中实际安装、预检、冻结依赖、Android 原生修复、host/client/Vite 构建、官方记录验证和真实兼容探针均通过。
- 首次 prepare --select 后只设置临时 current；未创建业务数据或 last-good，观察的原服务 PID 与原源码 worktree 注册均未变化。
- NODE_OPTIONS 的 JSON 引号、原生探针 argv、wrapper 的 PREFIX/PATH 和直接调用的安装配置均有回归。
- 该完整演练运行的是启动时的源码快照；演练期间新增的 workspace 精确 pnpm 选择优化随后由定向回归覆盖，未为此重复完整构建。
- 所有测试只保留此脱敏摘要，不提交原始输出、临时路径、进程号、访问入口或状态 JSON。

实际执行入口包括 python scripts/check.py、python scripts/check.py --fence，以及 scripts/smoke_first_install.py 的显式 --run。后者可能写依赖缓存，但不启停服务或写业务数据；默认仅展示计划。

## 历史证据

早期部署在 DSH 0.2.2-rc.5 / Node 26.3.1 / pnpm 11.28.5 / Android arm64 上做过完整实际服务切换和鉴权检查。首次脱敏候选还通过 23 项回归及临时安装/bootstrap。详细经过见 [EXPERIENCE.md](EXPERIENCE.md)。

## 不扩大解释的部分

分享完善阶段没有接管线上服务，没有做跨版本数据迁移或真实跨版本回滚。core HTTP 健康不代表全部可选插件可用。其他 DSH/Node/CPU/宿主组合仍需适配验收。

fence 的基本测试不是安全证明，也未证实早期部署二进制与本源码的对应关系。项目采用 Apache-2.0；来源与第三方通知仍按 NOTICE.md 和公开前清单核对。

源码、新 Git 历史与源码归档在交付前扫描；它们不包含编译产物、凭证、运行态、业务数据、日志、快照或环境文件。自动规则仍需人工复核。

## 2026-12-03 发布链路的本地验证

- 57 项 Python 回归通过，另有 Node fs 探针、语法、ShellCheck、文档链接与源码脱敏检查。
- 新增离线 release bootstrap 安装、校验失败、归档越界、错误 ELF 架构、旧 API、源码不匹配与 smoke 失败不发布命令的回归。
- 本机从当前 fence C 源码临时编译，真实加载后验证基本允许写、拒绝工作区外绝对路径写；这不证明安全隔离。
- CI 交叉构建与其产物的设备验收以具体 GitHub Actions / Release 记录为准。本段不把本机 clang 产物当成 NDK CI 产物。
