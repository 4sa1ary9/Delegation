# Claude Code 本机委派

使用 `claude-worker`，通用参数见 [本机调用](../SKILL.md#本机调用)。

- `work` 与无场景默认 `--permission-mode bypassPermissions`。新建的只读场景不传 `--permission-mode`，沿用 Claude Code 自身默认模式，需要时可显式指定 `--permission-mode`。
- `-m opus|sonnet|haiku` 选择模型，省略时沿用 Claude 设置。技能和命令用 `/name`。
- 接管后在原窗口切换会话时，worker 会核对可用的 Claude 进程会话记录。
