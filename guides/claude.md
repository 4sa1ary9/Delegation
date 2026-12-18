# Claude Code 本机委派

通过 `~/.local/bin/claude-worker` 在 Ghostty 或 Herdr TUI 打开完整交互式 CLI，保留原生历史和人工接管。

- 新任务用 `claude-worker [--scene 场景] <工作目录> "任务"`，长文本用 `-` 读标准输入。普通咨询省略场景。
- 首次打开项目时，Herdr 可能先报告 `REASON=FOLDER_TRUST`。请用户核对目录后自行决定是否信任。确认后原任务继续，收到 `SESSION_ID` 再开始监听。若已超时，先查看原面板，避免重复派发。
- 场景和续接见 [delegation Skill](../SKILL.md)。`research` 只读调研，交回可核实的来源。
- `--timeout 秒数` 默认 1800，`-o 文件` 写出回复，`--new-window` 在 Ghostty 新开窗口，`--close` 完成后关闭空闲标签页，`--skills` 列出技能。
- 默认 `--permission-mode bypassPermissions`。新建的只读场景默认 plan，也可显式指定 `--permission-mode plan`。
- `-m opus|sonnet|haiku` 选择模型，省略时沿用 Claude 设置。技能和命令用 `/name`。
- 接管后在原窗口切换会话时，worker 会核对可用的 Claude 进程会话记录。
