# 用 Agent 安装 Delegation

在当前用户的 Mac 上安装 Herdr 版 Delegation，注册 Skill 和四个 Worker。请用用户的语言汇报结果。项目叫 Delegation，GitHub 仓库名是 [4sa1ary9/Deleggation](https://github.com/4sa1ary9/Deleggation)。

## 1. 先看本机已有的环境

- 确认系统是 macOS，能运行 `python3 --version`（3.10 或以上）、`git --version` 和 `herdr --version`。缺少依赖时列出对应的安装方法，先完成可独立执行的步骤。[Herdr TUI 安装说明](https://herdr.dev/tui/)
- 检查 `codex`、`claude`、`opencode`（v2）、`agy` 哪些已安装。只检查可用性，缺少哪些就列出哪些。用户自行决定要安装和登录的 CLI。
- 查看 `~/.skills/delegation` 和现有的 `~/.local/bin/*-worker` 指向哪里。已有完整安装时直接验收。遇到同名文件、个人副本或其他版本，保留原状并说明冲突。用户要升级时按[升级说明](docs/guide.md#升级)操作。
- 只使用用户目录。保留全局提示词、CLI 配置、权限和目录信任设置。

## 2. 安装

确认目标解压目录还不存在，避免覆盖已有文件。从 [GitHub Releases](https://github.com/4sa1ary9/Deleggation/releases) 选择最新的稳定版（v0.2.0 或更新）。下载 Assets 中的 `delegation-<版本>.tar.gz`。下面以 `v0.2.0` 为例，下载前核对标签和附件名称。解压目录是程序的安装位置，需要长期保留。

```bash
version=0.2.0
base="$HOME/.local/share/delegation"
archive="delegation-$version.tar.gz"
mkdir -p "$base" &&
curl -fL "https://github.com/4sa1ary9/Deleggation/releases/download/v$version/$archive" -o "$base/$archive" &&
tar -xzkf "$base/$archive" -C "$base" &&
"$base/delegation-$version/scripts/install.sh" --with-skill-links
```

如果用户明确要求从源码安装，改用以下命令，并在结果里说明所用提交。两种方式选一种即可。

```bash
src="$HOME/.local/share/delegation/main"
git clone --depth 1 --branch main https://github.com/4sa1ary9/Deleggation.git "$src" &&
"$src/scripts/install.sh" --with-skill-links
```

脚本会在 `~/.skills/delegation` 建立入口，并把四个命令链接到 `~/.local/bin`。如果登录 shell 找不到命令，先检查 `PATH`。仅在缺少该目录时，将 `export PATH="$HOME/.local/bin:$PATH"` 加入用户正在使用的 shell 启动文件，保留已有内容。

## 3. 验收

从新开的 shell 检查命令的实际路径和帮助输出，核对 Skill 链接。无需派发任务或产生模型调用费用。

```bash
for worker in codex-worker claude-worker opencode-worker agy-worker; do
  command -v "$worker" && "$worker" --help >/dev/null || exit 1
  test "$(command -v "$worker")" -ef "$HOME/.skills/delegation/bin/$worker" || exit 1
done
for dir in .agents/skills .claude/skills .gemini/config/skills; do
  test "$HOME/$dir/delegation/SKILL.md" -ef "$HOME/.skills/delegation/SKILL.md" || exit 1
done
herdr status server
```

区分安装结果和运行状态。若 Herdr 尚未运行，提示用户在终端执行 `herdr` 并保持运行。最后告诉用户安装版本或提交、程序目录、检测到的 CLI 和还需本人完成的步骤。区分已安装和已登录。未实际调用的 Agent 不要声称已验证可派发。

卸载时运行 `~/.skills/delegation/scripts/uninstall.sh`。脚本只移除这份安装创建的链接，保留源码和会话记录。
