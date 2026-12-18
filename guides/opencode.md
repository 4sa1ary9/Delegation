# OpenCode 本机委派

使用 `opencode-worker`，通用参数见 [本机调用](../SKILL.md#本机调用)。

- 技术调研优先考虑 `opencode-worker --scene research <工作目录> "问题和资料范围"`。先确认当前模型能访问所需资料。只读通过任务说明约束，Git 检查会报告执行期间的工作区变化。
- 默认启用 `--auto`，用 `--no-auto` 关闭自动批准。模型沿用 OpenCode 配置，`--skills` 也列出插件。
- 本地使用 OpenCode v2 交互式 CLI。新会话预分配 ID，续接前核对数据库和可用的 Vibe Island 终端记录。
- 选择题按每题一行作答，可用序号或选项文本，多选用英文逗号。通过本机 OpenCode API 核对并提交唯一匹配的表单，匹配失败时查看原标签页。
