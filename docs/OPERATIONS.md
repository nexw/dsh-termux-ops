# 安装和运维

## 安装边界

`python install.py --source-repo <DSH-checkout>` 默认只打印计划，不写配置。用 `--apply` 才会将白名单源码复制到一个新的 ops-home 并生成 bin wrapper；目标 ops-home 已存在、命令冲突或目标是源码目录时均拒绝。源码 checkout 与目标 ops-home 不允许互相嵌套。

安装器不接管现有服务，不自动改 profile，不触碰现有 dsh-* 命令或旧 Git 分支。请使用独立 bin-dir 评估。生成的 wrapper 含本地绝对路径，属于部署产物，不能回提交源码仓库。

如果本机无法运行官方 lefthook，可在明确接受禁用该部署 Git hooks 后传 `--disable-hooks`；wrapper 会将 DSH_LEFTHOOK_TERMUX_BIN 指向有清晰标记的 exit-0 stub。默认不做这个选择，也不复制旧机器的任何执行文件。

## 初始 runtime

新用户完整命令见 [QUICKSTART.md](QUICKSTART.md)。无需已有构建时使用 dsh-prepare <ref> --select：在独立 worktree 完成安装、构建和探针，然后仅设置首个 current，不启停服务、不访问业务数据或写 last-good。已有 current 时 --select 拒绝覆盖。


安装后先选择一个已经构建且有有效官方构建记录的 DSH checkout，再显式执行：

```sh
python /path/to/installed/ops/ops.py bootstrap --source-repo /path/to/DSH
```

此命令为基线创建 repo 软链、编译当前 Node 的原生绑定、执行临时数据深度探针；不写业务 DSH_HOME，不启停服务，不将它伪标为健康上线。若 current 已存在则拒绝重复 bootstrap。

安装器写出的完整 run、log/run 和 down 示例位于安装根的 examples/generated-runit/。配置持久保存在私有 installation.json；wrapper 与直接 Python 调用共用配置，环境变量优先。需由操作者核对后接入期望的服务目录，再使用安装的 `dsh-update --adopt-current` 做停服、快照、启动和健康登记。这会涉及业务数据，不能作为普通源码测试的一部分运行。数据根若是软链，应显式设置真实目录。

## 日常命令

| 命令 | 行为 |
|---|---|
| dsh-doctor | 默认只读；检查核心健康并单列可选插件故障 |
| dsh-doctor --deep | 在临时 DSH_HOME 做真实探针，会写 probe 记录 |
| dsh-update <ref> | fetch、独立 worktree 安装与验证，再快照并切换 |
| dsh-update --offline <ref> | 仅跳过 Git fetch；不承诺依赖安装无网络 |
| dsh-rollback | 恢复已验证上一运行目录及对应升级前数据，保留回滚前目录 |
| dsh-rollback <ref> | 按升级流程安装指定 ref，不保证任意旧版可读当前数据 |
| dsh-web-url | 仅在鉴权检查通过后输出私有访问入口 |

相同提交首次迁移保留基线；已有 previous 后，同提交重建不覆盖它。只有构建、兼容探针和核心鉴权健康通过才推进成功状态。安装生命周期先暂缓，再按 allowBuilds 和本地已审阅脚本执行；未知变更要求适配，不能自动重试非冻结安装。

## Fence 和 Node

```sh
python scripts/build_fence.py --output /path/to/installed/ops/build/dsh-fence.so
```

它只编译给定文件，不安装到系统目录。Node/pnpm 入口使用显式解释器或 Node JS 入口以适配 shebang；不自动移除 fence。client 堆默认 4 GiB；host 脚本目前保留上游显式 8 GiB 上限。预留原生内存和并发进程空间，堆上限不是物理内存总用量。

定期只读 doctor，Node 升级后重新准备 runtime。锁文件不要在运行时删除。快照含凭证，不自动清理；清理 worktree、备份和失败目录前先核对 current/previous 的引用及所需恢复点。

## 工具自身更新与卸载

DSH 版本更新由 dsh-update 管理。本工具自身目前使用新目录安装方式，不自动原地替换；原有实例的运行目录、状态和 previous 引用不能直接当作新实例的状态迁移。新实例应独立验证后再由操作者切换服务入口。

卸载前先核对 installation.json、服务名、current/previous 和数据恢复点；显式停用对应服务，保留 DSH 数据和必要状态/快照。只移除本实例生成的命令及服务定义，不用通配符清理通用 bin 目录。清理运行目录前用 git worktree list 核对注册，逐一备份需要的变更并通过 Git 正常移除。工具不提供一键删除业务数据的操作。

fence 独立构建、验证和接入方法见 [FENCE.md](FENCE.md)。
