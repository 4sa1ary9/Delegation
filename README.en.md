<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/banner-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset=".github/assets/banner-light.svg">
    <img alt="Delegation · Interactive coding agents" src=".github/assets/banner-light.svg" width="100%">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/4sa1ary9/Delegation/releases"><img alt="Releases" src="https://img.shields.io/badge/GitHub-Releases-2E407D?style=flat-square&amp;logo=github"></a>
  <img alt="macOS" src="https://img.shields.io/badge/macOS-111111?style=flat-square&logo=apple&logoColor=white">
  <img alt="Linux" src="https://img.shields.io/badge/Linux-111111?style=flat-square&logo=linux&logoColor=white">
  <img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white">
</p>

<p align="center">
  <a href="README.md">简体中文</a> &nbsp;·&nbsp; <b>English</b> &nbsp;·&nbsp; <a href="README.ja.md">日本語</a>
</p>

After Claude Code implements a feature, you can ask it for a second opinion from Codex.

> Ask Codex to review this change. If I cancel a task and reopen the project, can I pick up where I left off?

**Delegation** opens an interactive Codex session and brings questions and review results back to Claude Code. You can take over while it runs. The idle tab closes automatically after a successful turn, and you can resume the conversation later. OpenCode and Antigravity are supported too.

## Install

### Ask your AI to install it

Copy this into an assistant that can run commands on your computer.

```text
Please follow this guide to install Delegation on my computer.
https://raw.githubusercontent.com/4sa1ary9/Delegation/main/INSTALL.md
Use the GitHub Release if available. Verify the skill and all four commands, then tell me which agents are ready to use.
```

### Install manually

You’ll need macOS or Linux, Python 3.10+ and Git. Check the [runtime requirements](docs/guide.en.md#download--install), download [delegation-0.3.0.tar.gz](https://github.com/4sa1ary9/Delegation/releases/download/v0.3.0/delegation-0.3.0.tar.gz) to your Downloads folder and run these commands in Terminal.

```bash
base="$HOME/.local/share/delegation"
mkdir -p "$base" &&
tar -xzkf "$HOME/Downloads/delegation-0.3.0.tar.gz" -C "$base" &&
"$base/delegation-0.3.0/scripts/install.sh" --with-skill-links
```

The package installs one skill and four commands. Sign in to the agents you plan to use. Already installed? See [Upgrading](docs/guide.en.md#upgrade).

## Try it

Run this from a project directory to have Codex review your uncommitted changes.

```bash
~/.local/bin/codex-worker --scene review "$PWD" "Review my changes for regressions and explain how to reproduce each issue."
```

> [!WARNING]
> Use trusted projects only. In the default work mode, Claude Code and Antigravity skip permission prompts and OpenCode auto-approves operations. See [permissions](docs/guide.en.md#permissions--privacy).

[User guide](docs/guide.en.md) · [Resume a session](docs/guide.en.md#continue--take-over) · [Uninstall](docs/guide.en.md#uninstall) · [Changelog](CHANGELOG.md) · [MIT License](LICENSE)
