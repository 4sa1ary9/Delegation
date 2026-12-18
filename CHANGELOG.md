# Delegation · 版本记录

[简体中文](README.md) · [English](README.en.md) · [日本語](README.ja.md)

## 0.2.0 · Herdr TUI

- 主线统一使用 Herdr TUI，按项目分组，每个任务打开独立标签页。运行 `herdr` 后即可从任意终端发起委派。
- 四个入口共用参数解析、会话列表和技能列表。旧脚本请移除 `--terminal` 和 `--new-window` 参数。
- Herdr 在会话建立前报告阻塞时，worker 提示工作目录和面板号，并等到 `--timeout`。四个 worker 共用目录信任设置。启用后由启动进程核对并确认当前目录，失败才提醒用户。
- `--watch` 订阅面板状态。遇到权限或登录提示时可返回 `BLOCKED`，原生问题 ID 和最终回复仍以 CLI 会话记录为准。
- 续接前核实原始终端、前台进程和可用的会话标识。仅向已绑定的 Herdr 面板发送输入。
- 未安装 Herdr 的用户可使用独立的 `ghostty` 分支或 0.1.0 经典版。两版使用相同的命令名，切换前先卸载原版的链接。

## 0.1.0 · Ghostty

- 四个可执行入口支持 Codex、Claude Code、OpenCode v2 和 Antigravity。
- 支持五种协作场景、会话续接、监听、按问题 ID 回复、人工接管及 Git 变化检查。
- 修复启动命令与监听器同时收尾时可能出现的 `BUSY`。
- 提供安装、卸载和打包脚本，以及简体中文、英文、日文说明。
