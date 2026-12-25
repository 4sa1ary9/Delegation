# Antigravity / Gemini 本机委派

使用 `agy-worker`，通用参数见 [本机调用](../SKILL.md#本机调用)。

- 默认 `--dangerously-skip-permissions`。只读调研需在任务中说明范围，`--mode plan` 无法运行 shell 命令且可能要求批准计划。
- `--models` 列出模型，`-m <model>` 选择模型，`-e low|medium|high|xhigh|max` 设置推理深度。
- 选择框每题一行，填写序号或选项原文，多选用英文逗号。其他文本作为自填答案。
- 在仍打开的标签页续接多行任务时，worker 把内容编码为单行 JSON 字符串，保留换行和缩进。
- API 无响应满 5 分钟才会自动重试，期间 `quiet` 持续增长，`last_tool` 停在上一个工具。`retry` 显示 attempt 1 时多数能自行恢复，继续等。
