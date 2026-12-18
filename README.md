# Delegation

[delegation Skill](SKILL.md) 负责角色选择、并行分工和验收。当前助手担任 Lead，其他五个角色对应下表中的场景。

在 macOS 上从主助手委派任务到 Ghostty 的交互式 CLI。保留原生会话、Vibe Island 监测和人工接管。四个本地入口共用一套命令，模型和权限参数见对应指南。

| 入口 | 指南 | 新会话识别 |
|---|---|---|
| `codex-worker` | [Codex](guides/codex.md) | 核对 `codex-tui`、工作目录和首条任务末尾的随机委派标记 |
| `claude-worker` | [Claude Code](guides/claude.md) | 用 `--session-id` 预分配 UUID |
| `opencode-worker` | [OpenCode](guides/opencode.md) | 用 `-s` 指定新 ID，核对数据库目录 |
| `agy-worker` | [Antigravity](guides/agy.md) | 从本次启动的独立 CLI 日志提取原生会话 ID |

## 选择任务

主助手负责目标、取舍和验证。小改动、已定位的问题、需要频繁往返确认接口的任务通常直接做。用户点名时按指定工具委派。两位助手并行写代码时分开工作目录，避免在同一文件里互相覆盖。

| 场景 | 什么时候用 | 主助手如何验收 |
|---|---|---|
| [plan](scenes/plan.md) | 独立出方案，只给原始需求、背景和约束 | 对比分歧，回到代码和数据核实 |
| [consult](scenes/consult.md) | 评估已有方案，附上设计和具体疑问 | 按真实使用路径判断是否采纳 |
| [work](scenes/work.md) | 有明确接口、范围和验收标准的实现 | 看改动和新增文件，自己重跑关键验证 |
| [review](scenes/review.md) | 只读检查改动，首次全面审查，第二次聚焦复核 | 核实触发路径，合并同因问题，最多两轮 |
| [research](scenes/research.md) | 只读技术调研、比较实现或查证论文，优先考虑 OpenCode | 核对原始资料、版本、适用条件和证据缺口 |
| 省略 | 普通咨询或自定义任务 | 按任务约定验收 |

```bash
claude-worker --scene plan "$PWD" "为会话检索提出两种实现，比较成本"
agy-worker --scene consult "$PWD" "评估现有侧边栏的空状态和操作路径"
opencode-worker --scene work "$PWD" - <<'TASK'
在指定模块实现已确认的接口，列出改动和验证结果。
TASK
codex-worker --scene review "$PWD" "检查当前未提交的改动，重点看取消与恢复"
opencode-worker --scene research "$PWD" "对照本机版本和官方文档，调研会话恢复的实现，附来源"
```

新开的只读场景默认给 Codex 设置 read-only，Claude 设置 plan。其他 CLI 沿用原权限，通过任务说明限制行为。场景运行前后对照 Git HEAD、已修改和未跟踪文件的状态、大小、修改时间。审查任务附带变更文件清单，超过 100 项时提示查看完整列表。只读期间的变化可能来自人工编辑或其他进程。Git 之外跳过检查，不递归扫描整个目录。检查无法覆盖被忽略文件、外部状态或先改后还原的操作。

## 续接、等待和接管

```bash
claude-worker --list "$PWD" --limit 10
claude-worker --status "$id"
claude-worker --wait "$id" --timeout 1800 -o result.md
claude-worker --watch "$id"
claude-worker --reply "$id" --question-id "$qid" "选择第二项"
claude-worker --resume "$id" "$PWD" "按原编号复核已修复的问题"
claude-worker --last "$PWD" "补充一个边界情况"
```

- 新任务和回答都可以用 `-` 从标准输入读取。启动后将 ID 立即写入 stderr，等待期间约每分钟报告耗时和最近工具名。stdout 最后一行保留 `SESSION_ID=...`。默认等待 1800 秒，发现新会话最多等 60 秒。
- `--list` 展示原生历史。`--last` 限定当前 worker 管理且目录一致的会话。明确知道 ID 时使用 `--resume`，工作目录必须匹配。活跃会话不自动重启或切换权限。关闭原标签页后可显式指定新参数。
- 按 [Skill 中的监听步骤](SKILL.md#本机委派期间持续监听) 在后台运行 `--watch`。每次返回一个尚未送达的问题、提醒或本轮结果。收到问题或提醒后立即再挂一个监听。同一轮的送达和发送记录只保存 ID，正文从原生会话读取。监听进程退出后可以重新接上，无常驻服务。
- `--status` 核对全部待答问题和提醒，即使已送达也可见。`--wait` 继续等首个待答问题或最终结果。二者和启动命令都不消耗监听事件，按 `SESSION_ID` 与 `QUESTION_ID` 或 `MESSAGE_ID` 去重。结束后待答问题标为 `EXPIRED_QUESTION_ID`，仅供核对。每个会话只跟踪最近一次委派。
- `--reply` 带 `--question-id` 时等该问题的回复确认后返回，保留原监听。省略 ID 时只允许单个待答问题，并沿用原来的等待行为。遇到多个无法精确选择的交互表单、过期问题或原进程身份不符时停止。未确认发送先检查原标签，避免重复提交。
- `--new-window` 为新启动的 CLI 打开窗口。`--close` 仅在成功完成且仍能核实原进程空闲时尝试关闭，超时、提问或忙碌时保留现场。`--skills` 查询本机技能。
- 预先记录的启动参数用于后续续接，不跟踪用户在 TUI 中临时切换的配置。旧记录没有参数时无法安全复用活动标签。首次续接已关闭的旧会话时请明确指定受限权限。

| 退出码 | 含义与下一步 |
|---|---|
| 0 | 按 STATUS 区分 RUNNING、COMPLETE、REPLIED 和监听返回的 NEEDS_INPUT、MESSAGE |
| 1 | 执行失败、中断、回复未确认或 QUOTA。遇到额度限制直接告知用户，同会话同配置暂停重试五分钟 |
| 2 | 参数、目录、场景轮数或会话不符合要求 |
| 3 | CHANGED，先核对工作区变化 |
| 5 | 拦截自调或嵌套委派 |
| 20 | 启动、--wait 或 --status 遇到 NEEDS_INPUT，读取问题和 ID |
| 21 | BUSY，查询或等待原任务，不重复提交 |
| 124 | TIMEOUT，保留原进程，核对 --status 后用 --watch 或 --wait 继续 |

## 文件与检查

- 唯一的源目录是 `~/.skills/delegation/`，原路径 `~/Projects/Delegation` 保留为兼容软链接。
- `~/.agents/skills/delegation`、`~/.claude/skills/delegation` 和 `~/.gemini/config/skills/delegation` 均链接到本目录。只维护这一份 Skill。

- `~/.local/bin/*-worker` 指向这里的 `bin/`。共享运行逻辑在 `agent_worker.py`，场景和 Git 检查在 `worker_scenes.py`。
- `~/.agents/delegation/` 指向 `guides/`。全局规则由 `~/.codex/AGENTS.md`、`~/.claude/CLAUDE.md`、`~/.gemini/GEMINI.md` 维护，OpenCode 链接到 Codex 的规则。
- 状态在 `~/.local/state/<worker>/<SESSION_ID>.json`，采用会话级文件锁和原子替换。只保存运行元数据及必要的 Git 状态，不复制对话正文。
- [SSH 远程指南](guides/remote.md) 单独维护，lab 的 tmux worker 不在这里。

```bash
python3 -B -m unittest discover -s tests
uvx -q pyflakes bin/*.py bin/*-worker tests/*.py
for w in codex claude opencode agy; do "$w-worker" --list --limit 1; done
```
