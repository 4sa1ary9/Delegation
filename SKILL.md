---
name: delegation
description: 用户要求或全局规则授权跨 Agent 协作时，委派 Codex、Claude Code、OpenCode 或 Antigravity/Gemini 出方案、评估、实现、审查或调研。支持本机和 SSH，也可查进度、续接任务或回复受托方，普通单助手任务不触发。
---

# 多 Agent 协作

只在用户要求或授权范围内委派，用户本次指定的工具、主机、角色和委派范围优先。全局规则写明的本机分工可直接委派，本机授权不延伸到远程 SSH。用户未指定时，小改动、已定位的简单问题和需频繁对齐接口的工作通常由主助手直接完成。指定工具不可用时说明原因，不自行换人。

## 派发

- 场景可选 `plan`（只读独立出方案，不附主助手草稿）、`consult`（只读咨询）、`work`（按范围实现）、`review`（只读审查，优先换其他助手）、`research`（只读调研，技术调研可优先考虑 OpenCode）。worker 会附上场景边界，任务里只写增量，只读任务不转实现。
- 独立任务可并行。写入范围重叠或有先后依赖时串行，读写并行时说明审查基线。
- 远程先读 [SSH 指南](guides/remote.md)。装了 worker 的主机沿用下面的命令和监听步骤，前面加 `ssh`。

## 本机调用

用 Herdr TUI 里的交互式 worker，不用无头命令或内置子代理代替。`<agent>` 取 [codex](guides/codex.md)、[claude](guides/claude.md)、[opencode](guides/opencode.md) 或 [agy](guides/agy.md)（Antigravity/Gemini），派发前读目标指南。需要的参数都在指南和下面的写法里，不用再跑 `--help`。

```text
~/.local/bin/<agent>-worker [--scene 场景] [--target 目录] [--task 任务ID] [-o 回复文件] <工作目录> "任务"
~/.local/bin/<agent>-worker --resume <ID> [-o 回复文件] <原工作目录> "后续任务"
~/.local/bin/<agent>-worker --reply <ID> --question-id <QUESTION_ID> "答案"
~/.local/bin/<agent>-worker --watch <ID>    # 接着等事件或结果，同样写法的还有 --status <ID>、--stop <ID>
~/.local/bin/<agent>-worker --list [--task 任务ID] [工作目录]
```

- 工作目录传**主会话工作区根目录的绝对路径**，不随临时 `cd` 改变，用户另有指定除外。没有工作区才用项目已有根目录，不开 Agent 专属目录。
- 目标是子项目时加 `--target`，如 `--target Delegation "$HOME/Projects"`。仍须在任务中限定可改文件。
- 长任务用 `-` 从 stdin 读。`-o` 把回复写进文件，stdout 只留路径和字数。`-m` 选模型（OpenCode 沿用自身配置），`--skills` 列技能。
- 续接沿用原场景、设置、目标目录和任务 ID。用 `--list` 查会话 ID，并行时不用 `--last` 猜。

## 跨会话交接

- 多人协作或需要跨会话跟进时，同一交付目标共用 `--task <id>`（如 `facet-search`）。一次性咨询省略。
- 需要交接时，由主助手维护 `~/.local/state/delegation/tasks/<id>/HANDOFF.md`。写明目标、授权范围、验收条件和当前进展。按轮记录执行者、会话 ID、产物、验证证据、验收结论（通过、返工或阻塞）和下一步。省略对话原文和凭据。
- 恢复时读交接记录，用任一 worker 的 `--list --task <id>` 找回四种工具的会话，再用对应 worker 的 `--status` 核对。以用户授权和实际产物为准，`COMPLETE` 只代表本轮执行结束。

## 本机委派期间持续监听

1. 派发和续接命令直接放后台运行（Claude Code 用 Bash 的 `run_in_background: true`），每轮只需这一个进程。启动约 10 秒后读一次输出，记下 `SESSION_ID`。目录信任由 worker 处理，出现 `ACTION=ASK_USER` 时告知用户 `WORKDIR`、`HERDR_PANE_ID` 和原因，连接失败先报告。
2. 进程退出表示有新事件或本轮结束，等后台通知再处理。遇到 `NEEDS_INPUT` 或 `MESSAGE`，先在后台续挂 `--watch <ID>`，再处理。
3. 只在怀疑卡住或会话恢复后查一次 `--status <ID>`。`quiet` 是距上次写入会话记录的秒数，长命令和深度推理会安静几分钟。`retry` 表示 API 正在重试。确认卡住就用 `--stop <ID>` 结束进程，之后可续接或缩小任务重派。

| 输出 | 动作 |
|---|---|
| `NEEDS_INPUT`（退出码 0 或 20） | 按已有授权直接 `--reply`，如仅授权审查就答“不修改”。未决事项才转问用户 |
| `MESSAGE` | 处理提醒 |
| `BLOCKED` | 看原面板。信任、权限或登录提示交用户处理，解除后才能再挂 `--watch` |
| `UNCONFIRMED` 或表单不符 | 查原标签页，不重发 |
| `BUSY`、`TIMEOUT` | 用 `--status` 查待答问题，再 `--watch` |
| 回复正文、`OUTPUT`、`COMPLETE`、`CHANGED` | 进入验收。`EXPIRED_QUESTION_ID` 影响结论时用 `--resume` 补充 |
| 错误或中断 | 报告原因，额度耗尽不重试。`AUTH_REQUIRED` 检查登录，`MODEL_UNAVAILABLE` 核对模型和账号权限 |

## 验收

受托方不提交、不推送。主助手核实关键结论后再交付。

- 每个场景只检查 `--target` 或工作目录所在的一个仓库。到各相关仓库核对 `git diff HEAD` 和未跟踪文件，仓库外文件与派发前对照。
- 收到 `CHANGED` 先查来源，只读任务报告意外改动。实现任务只清理本次引入的无关改动，重跑关键验证。
