# Delegation · 版本记录

[简体中文](README.md) · [English](README.en.md) · [日本語](README.ja.md)

## 0.2.0 · Herdr TUI + Ghostty

- 新增 `--terminal herdr`。同一项目的交互式 CLI 可以共用 Herdr 工作区，每个任务有独立标签页。支持从 Herdr 外部发起委派。
- Herdr 在会话建立前报告阻塞时，worker 提示工作目录和面板号，并等到 `--timeout`。四个 worker 共用目录信任设置。启用后由启动进程核对并确认当前目录，失败才提醒用户。
- `--watch` 订阅面板状态。遇到权限或登录提示时可返回 `BLOCKED`，原生问题 ID 和最终回复仍以 CLI 会话记录为准。
- 续接前核实原始终端、前台进程和可用的会话标识。旧的 Ghostty 会话继续使用原标签页。
- 默认仍为 Ghostty。使用 Herdr 时先启动 TUI，已验证的版本为 0.9.5。无需安装 Herdr.app。

## 0.1.0 · Ghostty

- 四个可执行入口支持 Codex、Claude Code、OpenCode v2 和 Antigravity。
- 支持五种协作场景、会话续接、监听、按问题 ID 回复、人工接管及 Git 变化检查。
- 修复启动命令与监听器同时收尾时可能出现的 `BUSY`。
- 提供安装、卸载和打包脚本，以及简体中文、英文、日文说明。
