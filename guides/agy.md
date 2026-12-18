# Antigravity / Gemini 本机委派

通过 `~/.local/bin/agy-worker` 在 Ghostty 或 Herdr TUI 打开完整交互式 CLI，保留原生历史和人工接管。

- 新任务用 `agy-worker [--scene 场景] <工作目录> "任务"`，长文本用 `-` 读标准输入。普通咨询省略场景。
- 场景和续接见 [delegation Skill](../SKILL.md)。`research` 只读调研，交回可核实的来源。
- `--timeout 秒数` 默认 1800，`-o 文件` 写出回复，`--new-window` 在 Ghostty 新开窗口，`--close` 完成后关闭空闲标签页，`--skills` 列出技能。
- 默认 `--dangerously-skip-permissions`。只读调研需在任务中说明范围，`--mode plan` 无法运行 shell 命令且可能要求批准计划。
- `--models` 列出模型，`-m <model>` 选择模型，`-e low|medium|high|xhigh|max` 设置推理深度。
- 选择框每题一行，填写序号或选项原文，多选用英文逗号。其他文本作为自填答案。
- 在仍打开的标签页续接多行任务时，worker 把内容编码为单行 JSON 字符串，保留换行和缩进。
