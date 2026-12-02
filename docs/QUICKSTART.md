# 从零开始（Android arm64 / Termux）

这是可分享的实验性运维工具，不是通用 Linux 安装器。完整历史验收组合只有 DSH 0.2.2-rc.5 / Node 26.3.1 / pnpm 11.28.5；其他版本请先看 [兼容范围](COMPATIBILITY.md)。以下命令供操作者核对后执行，不会在阅读或检查仓库时自动运行。

先选择 [一行下载安装](DISTRIBUTION.md) 或下述源码安装；两种路径都需要准备宿主依赖，工具安装不等于完成 DSH 构建。

## 1. 准备工具与 DSH 源码

从项目维护者提供的仓库获取本工具；从 DSH 上游获取一个 Git checkout。DSH checkout 可以尚未安装依赖或构建：

~~~sh
export SOURCE="$HOME/code/deepseek-harness"
export OPS="$HOME/.local/share/dsh-termux-ops"
export BIN="$HOME/.local/bin/dsh-termux-ops"
export SERVICE=dsh-web
~~~

下面是 Termux 包安装示例；会更改本机软件，请先核对已有 Node 与包管理器选择：

~~~sh
pkg install git python nodejs-lts npm clang make cmake pkg-config libvips ripgrep termux-services
~~~

npm 在当前 Termux 包定义中是独立包，不能仅凭 Node 已安装就假定 npm 可用：[Node 包定义](https://github.com/termux/termux-packages/blob/master/packages/nodejs-lts/build.sh)、[npm 包定义](https://github.com/termux/termux-packages/blob/master/packages/npm/build.sh)。不同镜像/旧版本可能仍捆绑 npm；以预检结果为准，不固定“最新版”版本号。

为目标 checkout 安装精确 pnpm 和 node-gyp：

~~~sh
PNPM_VERSION="$(node -p 'JSON.parse(require("fs").readFileSync(process.argv[1],"utf8")).packageManager.replace(/^pnpm@/,"").split("+")[0]' "$SOURCE/package.json")"
npm install --global "pnpm@$PNPM_VERSION" node-gyp
~~~

安装 termux-services 后按 [官方说明](https://github.com/termux/termux-services/blob/master/README.md) 重开 shell，使服务守护进程启动。此时不必启动 DSH。

## 2. 预览，再显式安装运维副本

在本工具源码目录运行：

~~~sh
python install.py --source-repo "$SOURCE" --ops-home "$OPS" --bin-dir "$BIN"
~~~

确认计划后加 --apply。下面显式选择禁用这个部署的 Git hooks，适用于无法运行官方 lefthook 的设备；如果需要 hooks，省略 --disable-hooks，并设置可执行的 DSH_LEFTHOOK_TERMUX_BIN。

~~~sh
python install.py --source-repo "$SOURCE" --ops-home "$OPS" --bin-dir "$BIN" \
  --service "$SERVICE" --disable-hooks --apply
export PATH="$BIN:$PATH"
dsh-preflight
~~~

安装器不覆盖已有目录/命令，不接管服务。支持 --prefix、--state-home、--data-home；完整设置保存在私有 installation.json，wrapper 与直接 Python 调用均可读取，环境变量优先。

## 3. 首次构建，不启动服务

选择目标 ref；以下采用已有历史验收的 ref，并不声称它是上游最新版：

~~~sh
dsh-prepare dsh-v0.2.2-rc.5 --select
~~~

它会 fetch、创建独立 worktree、安装精确依赖、修复原生模块、构建并执行真实兼容探针。--select 仅在 current 不存在时设置首个运行目录，不启动服务、不快照业务数据、不登记 last-good。已有 current 时不会替换它。

若已有完整官方构建，可跳过重建，显式运行：

~~~sh
python "$OPS/ops.py" bootstrap --source-repo "$SOURCE"
~~~

prepare 不带 --select 时只准备候选目录。首次启动前确保 current 已通过 --select 或 bootstrap 设置。--offline 仅跳过 Git fetch，依赖安装仍可能联网。

## 4. 先前台试运行

~~~sh
dsh-run web --no-open
~~~

核对启动信息、所需模型配置和可选插件。访问 URL 是凭证，不要贴到 issue。前台验证后 Ctrl-C 退出，再接入 runit，避免端口冲突。没有模型密钥不代表运维工具应该替用户生成或复制密钥。

## 5. 接入 runit（手工、显式）

安装器已生成 run、log/run 和 down。选择没有被占用的服务名；不要覆盖其他部署。先准备完整的停用目录，再移入服务根：

~~~sh
test ! -e "$PREFIX/var/service/$SERVICE" || { echo "service already exists"; exit 1; }
STAGE="$(mktemp -d "$PREFIX/tmp/dsh-service.XXXXXX")"
cp -R "$OPS/examples/generated-runit/." "$STAGE/"
chmod 700 "$STAGE/run" "$STAGE/log/run"
mv -T -n "$STAGE" "$PREFIX/var/service/$SERVICE"
test ! -e "$STAGE" || { echo "service destination was not installed"; exit 1; }
~~~

down 文件使服务初始保持停用。接下来由操作者显式启动，再登记健康状态：

~~~sh
sv up "$SERVICE"
dsh-update --adopt-current
dsh-doctor
~~~

adopt-current 会短暂停服、备份业务数据并做启动/鉴权验证。如果执行前服务处于 down，完成后也会恢复 down；因此上面先显式 sv up。

若希望后续自动启动，可按 Termux 官方方式使用 sv-enable；如只想临时运行则保留 down，使用 sv up。日志位于 $PREFIX/var/log/sv/<service>/current，由生成的 log/run 设置 LOGDIR。模型和插件仍由 DSH 自己管理。

## 6. 后续更新与恢复

~~~sh
dsh-update <ref>
dsh-doctor
# 回到上一已验证运行目录，并恢复对应升级前数据：
dsh-rollback
~~~

回滚会保留回滚前数据目录，但当前数据视图会回到快照。完整语义见 [运维手册](OPERATIONS.md)。未知上游版本、其他架构和不同数据格式不作自动兼容承诺。
