---
name: delegation
description: 用户要求或全局规则授权跨 Agent 协作时，委派 Codex、Claude Code、OpenCode 或 Antigravity/Gemini 出方案、评估、实现、审查或调研。支持本机和 SSH，也可查进度、续接任务或回复受托方，普通单助手任务不触发。
---

# 多 Agent 协作

只在用户要求或授权范围内委派，用户本次指定的工具、主机、角色和委派范围优先。全局规则写明的本机分工可直接委派，无须再问，本机授权不延伸到远程 SSH。用户未指定时，小改动、已定位的简单问题和需频繁对齐接口的工作通常由主助手直接完成。指定工具不可用时说明原因，不自行换人。主助手不自调，受托方不转派。

## 派发

worker 会附带对应场景边界，只读任务不转实现。

- 场景可选 `plan`（只读独立出方案，不附主助手草稿）、`consult`（只读咨询）、`work`（按范围实现）、`review`（只读审查，优先换其他助手）、`research`（只读调研，技术调研可优先考虑 OpenCode）。
- 独立任务可并行。写入范围重叠或有先后依赖时串行，读写并行时说明审查基线。记录每个任务的工具、主机、目录和会话 ID。
- 远程按 [SSH 指南](guides/remote.md) 执行，任务中写明角色，跳过下列本机步骤。

## 本机调用

只读目标指南并用对应的交互式 worker。在运行中的 Herdr TUI 里，每个任务独占一个标签页，不用无头命令或内置子代理代替。

`<agent>` 取 [codex](guides/codex.md)、[claude](guides/claude.md)、[opencode](guides/opencode.md) 或 [agy](guides/agy.md)（Antigravity/Gemini）。

除非用户另有指定，传**主会话工作区根目录的绝对路径**，不随临时 `cd` 改变。没有工作区才用项目已有根目录。目标是子项目时加 `--target`，如 `--target Delegation "$HOME/Projects"`。它用于任务定位和所在仓库的 Git 检查，仍须在任务中限定可改文件。不开 Agent 专属目录。

```text
~/.local/bin/<agent>-worker [--scene 场景] [--target 目录] [--task 任务ID] <工作目录> "任务"
~/.local/bin/<agent>-worker --resume <ID> <原工作目录> "后续任务"
```

续接沿用原场景、设置、目标目录和任务 ID。用 `--list` 查会话 ID，并行时不用 `--last` 猜。长文本用 `-` 从 stdin 读。`--timeout` 默认 1800 秒，`-o 文件` 保存回复，`--skills` 列技能。

## 跨会话交接

- 多人协作或需要跨会话跟进时，同一交付目标共用 `--task <id>`（如 `facet-search`）。一次性咨询省略。
- 需要交接时，由主助手维护 `~/.local/state/delegation/tasks/<id>/HANDOFF.md`。写明目标、授权范围、验收条件和当前进展。按轮记录执行者、会话 ID、产物、验证证据、验收结论（通过、返工或阻塞）和下一步。省略对话原文和凭据。
- 恢复时读交接记录，用任一 worker 的 `--list --task <id>` 找回四种工具的会话，再用对应 worker 的 `--status` 核对。以用户授权和实际产物为准，`COMPLETE` 只代表本轮执行结束。

## 本机委派期间持续监听

1. 持续读启动命令的 stderr。目录信任由 worker 处理，`TRUST_SUBMITTED` 后等原任务。`ACTION=ASK_USER` 时告知用户 `WORKDIR`、`HERDR_PANE_ID` 和原因。连接失败先报告，勿重复派发。
2. 拿到 `SESSION_ID` 后，立即用原 worker 在后台运行 `--watch <ID>`，每会话一个监听（Claude Code 用 Bash 的 `run_in_background: true`）。无后台能力时前台分段监听。
3. `--watch` 每次只返回一个事件或本轮结果，返回 `NEEDS_INPUT` 时退出码为 0，处理以事件为准。启动、`--wait` 或 `--status` 遇到待答问题可退出 20，仍要读取问题和 ID。按会话和事件 ID 去重，终端空闲不代表完成。

| 情况 | 动作 |
|---|---|
| `MESSAGE` | 先续挂监听，再处理提醒 |
| `NEEDS_INPUT` | 先续挂监听。按已有授权直接 `--reply <ID> --question-id <QUESTION_ID> "答案"`，如仅授权审查就直接答“不修改”。未决事项才转问用户，期间继续监听 |
| `REPLIED` | 仅确认回复已记录 |
| `UNCONFIRMED` 或表单不符 | 查原标签页，不重发。续接已生效时用 `--wait` 取回结果 |
| `BLOCKED` | 看启动输出和原面板，有 ID 再查 `--status <ID>`。信任失败、权限或登录提示交用户处理。解除后再监听，不循环重挂 |
| `BUSY`、`TIMEOUT` 或从长命令、弹窗、上下文恢复 | 对未结束会话逐个用 `--status <ID>` 查待答问题，补挂中断的监听。无 ID 时查原面板 |
| `COMPLETE`、`CHANGED` | 停止监听，缺结果用 `--wait <ID>` 取回。`EXPIRED_QUESTION_ID` 不再回复，影响结论时用 `--resume` 补充 |
| 错误或中断 | 报告原因，额度耗尽不重试。`AUTH_REQUIRED` 检查登录，`MODEL_UNAVAILABLE` 核对模型和账号权限 |

## 验收

受托方不提交、不推送。主助手核实关键结论后再交付。

- 每个场景只检查 `--target` 或工作目录所在的一个仓库。到各相关仓库核对 `git diff HEAD` 和未跟踪文件，仓库外文件与派发前对照。
- 收到 `CHANGED` 先查来源，只读任务报告意外改动。实现任务只清理本次引入的无关改动，重跑关键验证。
