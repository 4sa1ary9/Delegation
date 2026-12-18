---
name: delegation
description: 用户要求或已授权跨 Agent 协作时，委派 Codex、Claude Code、OpenCode 或 Antigravity/Gemini 独立出方案、评估、实现、审查或调研，支持本机 worker 和远程 SSH。也用于查询、续接和回答已有委派。普通单助手任务不触发。
---

# 多 Agent 协作

当前助手担任 Lead，负责拆分目标、取舍、验证和交付。只在用户要求或授权的范围内委派。优先遵循用户指定的工具、主机和角色，不自调、不嵌套。小改动和需要频繁确认接口的工作通常由 Lead 完成。

## 选择角色

| 角色 | 本地场景 | 交给它什么 | 适合的候选 |
|---|---|---|---|
| Planner | `plan` | 原始需求、背景和约束。独立出方案时不发自己的草稿或倾向 | Gemini、Claude |
| Consultant | `consult` | 已有方案、目标用户、实际操作路径和疑问 | Claude 做 UI，Gemini 看交互与文案 |
| Implementer | `work` | 接口、允许修改的范围、验收标准 | Codex 做复杂实现，OpenCode 做独立模块 |
| Reviewer | `review` | 改动范围、目标、风险点。首次全面检查，第二轮按原编号复核 | Codex、Claude，优先选与实现方不同的助手 |
| Researcher | `research` | 待核实的问题、版本、资料范围和证据要求 | 技术调研优先考虑 OpenCode，结合当前模型、联网能力和可访问的资料选择 |

普通问答可省略场景。候选只指导选择，不锁定模型。用户点名的工具不可用时告知原因，不自行换人。只授权调研或审查时，不进入实现阶段。

## 派发和续接

只读目标对应的指南。本机按 [Codex](guides/codex.md)、[Claude Code](guides/claude.md)、[OpenCode](guides/opencode.md) 或 [Antigravity](guides/agy.md) 的指南使用交互式 worker，禁止以无头命令或内置子代理代替指定的本地 CLI。远程只读 [SSH 指南](guides/remote.md)，按其命令执行，在任务中写清角色，不套用本地参数。

给出目标和原因、必要文件、已排除的做法、任务约束与完成标准。worker 自动加上场景说明，不重复粘贴通用规则。要求交回可核实的结果、验证情况与未决事项。

- 独立任务并行，依赖上游结果的任务等上游完成。各任务单独记录工具、主机、目录、会话 ID。并行写入用独立工作目录，读写并行时明确审查基线，避免把同步编辑算到另一方名下。
- 本机启动后记下 stderr 的会话 ID，完成时 stdout 末行也有 `SESSION_ID`。追问用 `--resume <ID> <目录> "任务"`，沿用场景和启动设置。并行时按 ID 续接，避免用 `--last` 猜测。

## 选择终端

本机新任务沿用用户默认终端。明确指定时用 `--terminal ghostty` 或 `--terminal herdr`。Herdr 使用运行中的 TUI。同一仓库的任务共用 Workspace，每个任务单独一个 Tab。连接失败时先报告，避免重复派发。追问和观察沿用原终端，不为已有任务再开标签页。

## 本机委派期间持续监听

Herdr 启动后每隔几秒查看一次原任务的 stderr，直到出现 `SESSION_ID` 或进程退出。若先收到 `STATUS=BLOCKED`，保留原任务。Claude Code 同时报告 `REASON=FOLDER_TRUST` 和 `ACTION=TRUST_FOLDER` 时，调用方按 [Claude 指南](guides/claude.md) 直接确认当前目录，失败才告知用户。其他启动阻塞请用户检查 `WORKDIR` 和 `HERDR_PANE_ID`。没有会话 ID 时不能用 `--watch` 或 `--reply`，不要重新派发。

1. 启动后尽快从任务输出读取 `SESSION_ID`。主助手还要并行工作时，立即用同一个 worker 在后台执行 `--watch <ID>`，每个会话只保留一个监听任务。Claude Code 用 Bash 的 `run_in_background: true`，记下任务 ID，收到完成通知就读任务输出。不要只等原命令退出或只看 `-o` 文件。
2. 每次 `--watch` 只等一个新事件或本轮结束。看到 `NEEDS_INPUT` 或 `MESSAGE`，先接上下一次监听，再处理当前事件。按会话和事件 ID 去重。启动命令和 `--wait` 可能以 20 退出，仍要读取问题和 ID。没有后台能力时，前台分段 `--watch`，超时后接回。
3. `MESSAGE` 是提醒。遇到 `NEEDS_INPUT`，在授权范围内根据上下文直接用 `--reply <ID> --question-id <QUESTION_ID> "答案"` 回复，确需用户决定才转问。等待用户时继续监听其他问题。`REPLIED` 只确认回复已写入记录。遇到 `UNCONFIRMED` 或表单不匹配，检查原标签页，禁止盲目重发。
4. 从长命令、权限弹窗或上下文恢复后，立即对每个未结束的会话执行 `--status <ID>`，逐项核对待答问题，并补上退出的监听。遇到 `BUSY` 或 `TIMEOUT` 也这样恢复，避免重复派发。结束前核对所有委派的结果。
5. Herdr 的 `BLOCKED` 仅提示检查 `HERDR_PANE_ID` 对应的面板。用 `--status` 核对原生问题，需要本人处理的权限、信任或登录提示交给用户。解除后重新监听。不要循环重挂阻塞通知，也不要根据终端空闲判定任务完成。
6. 本轮结束就停止监听。`EXPIRED_QUESTION_ID` 只供核对，若影响结论，用 `--resume` 补充信息。`COMPLETE` 和 `CHANGED` 进入验收，缺少完整结果可用 `--wait <ID>` 取回。出错、中断或额度耗尽时报告原因，额度耗尽不重试。

## 验收与汇总

将交回的结论当作待核实的线索。对照源码、原始资料或实验数据核实重要判断。遇到分歧，比较双方的依据和适用条件，说明取舍及尚不能确定的部分。

实现者只编辑和测试，不提交或推送。Lead 检查 `git diff HEAD` 和未跟踪文件，剔除本次引入的无关改动与冗余防御，重跑关键验证。收到 `CHANGED` 时先查清修改来源。将各方结果合成一份答复，写清结论、证据、验证范围和遗留风险。
