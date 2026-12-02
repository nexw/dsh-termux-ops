# 候选仓库验收记录

日期：2026-12-02。此记录只保存脱敏结果，不保存真实命令输出、临时路径、进程号、访问入口或部署状态 JSON。

## 本仓库实际执行

- Python / JavaScript 语法检查与 ShellCheck：通过。
- 原运维逻辑 14 项 Python 隔离回归：通过。
- 新安装器与脱敏扫描 9 项 Python 隔离回归：通过。
- 文件系统 mock 故障、async/sync/callback、无覆盖和清理检查：通过。
- 从收录的 fence C 源码编译临时 .so，并验证参数拒绝、显式工作区、继承环境修正和基本区内/区外写行为：通过。
- 在含空格的临时目录实际安装源码副本和 wrapper，再 bootstrap 一个已有构建的 DSH checkout：通过。
- bootstrap 编译自己的 flock / fs-publish 绑定，完成真实锁竞争、PTY、附件发布和去重探针：通过。
- bootstrap 未创建业务数据目录、未写 last-good，线上服务进程保持不变。
- 白名单文本源码和新 Git 历史的配置规则扫描：最终交付前执行，结果见提交与本地归档的检查输出。

## 未扩大解释的部分

本轮没有用整理后的安装器接管服务、做新的全量 DSH 安装、执行跨版本数据迁移或真实跨版本回滚。此前完整 worktree 构建和切换的历史证据见 EXPERIENCE.md，不等同于候选代码在新机器上的生产验收。

fence 基础测试不证明安全性，也未证明旧部署二进制与本源码对应。没有导出任何 .so/.node、运行态、凭证、日志、快照或旧 Git 历史；尚未选择许可证、配置远端或对外发布。

## 重复检查

```sh
python scripts/check.py
python scripts/check.py --fence
python scripts/check_publication.py --history
```

安装默认只预览；真实服务接入与业务数据操作需要操作者单独按 OPERATIONS.md 评估执行。
