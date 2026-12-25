<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/banner-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset=".github/assets/banner-light.svg">
    <img alt="Delegation · 多 Agent 协作" src=".github/assets/banner-light.svg" width="100%">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/4sa1ary9/Delegation/releases"><img alt="Releases" src="https://img.shields.io/badge/GitHub-Releases-2E407D?style=flat-square&amp;logo=github"></a>
  <img alt="macOS" src="https://img.shields.io/badge/macOS-111111?style=flat-square&logo=apple&logoColor=white">
  <img alt="Linux" src="https://img.shields.io/badge/Linux-111111?style=flat-square&logo=linux&logoColor=white">
  <img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white">
</p>

<p align="center">
  <b>简体中文</b> &nbsp;·&nbsp; <a href="README.en.md">English</a> &nbsp;·&nbsp; <a href="README.ja.md">日本語</a>
</p>

Claude Code 写完一个功能，你想让 Codex 再看一遍，直接在原来的对话里说就行。

> 让 Codex 帮我看看这次改动。任务取消后再打开项目，还能接着做吗？

**Delegation** 会启动 Codex，把它的提问和审查结果带回 Claude Code。运行中可以接手对话。任务成功后，空闲的终端标签页会自动关闭，之后还能续接原会话。

支持 Codex、Claude Code、OpenCode 和 Antigravity。

## 安装

### 让 AI 帮你装

把下面这段复制给能操作你电脑的 AI。

```text
请按下面的安装指南帮我装好 Delegation。
https://raw.githubusercontent.com/4sa1ary9/Delegation/main/INSTALL.md
优先从 GitHub Release 安装。装好后检查 Skill 和四个命令，告诉我哪些 Agent 现在能用。
```

### 手动安装

需要 macOS 或 Linux、Python 3.10+ 和 Git。确认[运行条件](docs/guide.md#下载与安装)后，将 [delegation-0.3.0.tar.gz](https://github.com/4sa1ary9/Delegation/releases/download/v0.3.0/delegation-0.3.0.tar.gz) 保存到“下载”文件夹，再在终端运行下面的命令。

```bash
base="$HOME/.local/share/delegation"
mkdir -p "$base" &&
tar -xzkf "$HOME/Downloads/delegation-0.3.0.tar.gz" -C "$base" &&
"$base/delegation-0.3.0/scripts/install.sh" --with-skill-links
```

安装后会多一个 Skill 和四个命令。只需登录你要用的 Agent。已有旧版请看[升级说明](docs/guide.md#升级)。

## 试一下

在项目目录里运行这条命令，让 Codex 检查还没提交的改动。

```bash
~/.local/bin/codex-worker --scene review "$PWD" "检查这次改动，列出可能引入的问题和复现步骤。"
```

> [!WARNING]
> 只在可信项目里派发任务。默认工作模式下，Claude Code 和 Antigravity 会跳过权限确认，OpenCode 会自动批准操作。详见[权限说明](docs/guide.md#权限与隐私)。

[使用指南](docs/guide.md) · [会话续接](docs/guide.md#续接与接管) · [卸载](docs/guide.md#卸载) · [版本记录](CHANGELOG.md) · [MIT 许可证](LICENSE)
