# OpenCode 本机委派

通过 `~/.local/bin/opencode-worker` 在 Ghostty 或 Herdr TUI 打开完整交互式 CLI，保留原生历史和人工接管。

- 新任务用 `opencode-worker [--scene 场景] <工作目录> "任务"`，长文本用 `-` 读标准输入。普通咨询省略场景。
- 技术调研优先考虑 `opencode-worker --scene research <工作目录> "问题和资料范围"`。先确认当前模型能访问所需资料。只读通过任务说明约束，Git 检查会报告执行期间的工作区变化。
- `--timeout 秒数` 默认 1800，`-o 文件` 写出回复，`--new-window` 在 Ghostty 新开窗口，`--close` 完成后关闭空闲标签页，`--skills` 列出技能。
- 默认启用 `--auto`，用 `--no-auto` 关闭自动批准。模型沿用 OpenCode 配置，`--skills` 也列出插件。
- 本地使用 OpenCode v2 交互式 CLI。新会话预分配 ID，续接前核对数据库和可用的 Vibe Island 终端记录。
- 选择题按每题一行作答，可用序号或选项文本，多选用英文逗号。通过本机 OpenCode API 核对并提交唯一匹配的表单，匹配失败时查看原标签页。
