# Claude Code 本机委派

通过 `~/.local/bin/claude-worker` 在 Ghostty 或 Herdr TUI 打开完整交互式 CLI，保留原生历史和人工接管。

- 新任务用 `claude-worker [--scene 场景] <工作目录> "任务"`，长文本用 `-` 读标准输入。普通咨询省略场景。
- 首次打开项目时，若 Herdr 报告 `REASON=FOLDER_TRUST`，按下方步骤处理。确认后原任务继续，收到 `SESSION_ID` 再开始监听。若已超时，先查看原面板，避免重复派发。
- 场景和续接见 [delegation Skill](../SKILL.md)。`research` 只读调研，交回可核实的来源。
- `--timeout 秒数` 默认 1800，`-o 文件` 写出回复，`--new-window` 在 Ghostty 新开窗口，`--close` 完成后关闭空闲标签页，`--skills` 列出技能。
- 默认 `--permission-mode bypassPermissions`。新建的只读场景默认 plan，也可显式指定 `--permission-mode plan`。
- `-m opus|sonnet|haiku` 选择模型，省略时沿用 Claude 设置。技能和命令用 `/name`。
- 接管后在原窗口切换会话时，worker 会核对可用的 Claude 进程会话记录。

## Herdr 目录信任

本机用户在 `~/.config/delegation/claude-folder-trust` 写入 `all` 时，授权调用方确认任意工作目录的 Claude 信任提示。仅在原 worker 同时输出 `REASON=FOLDER_TRUST` 和 `ACTION=TRUST_FOLDER` 时执行，其他提示仍由用户决定。

1. 取本次启动的 `HERDR_PANE_ID` 为 `$pane`。用 `herdr pane get "$pane"` 和 `herdr pane read "$pane" --source visible` 核对 Claude、任务目录和当前信任提示。若已进入会话，直接继续监听。
2. 确认显示的目录与任务一致。光标在 `No, exit` 且下一项是 `Yes, I trust this folder` 时，执行 `herdr pane send-keys "$pane" down enter`。已选中 Yes 时只发 `enter`。
3. 继续读取原任务输出。若无法核对、按键失败或仍卡在提示，告知用户目录、面板号及原因，不重复按键。授权不涵盖登录、工具权限或跳过权限检查。
