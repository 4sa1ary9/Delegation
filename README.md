<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/banner-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset=".github/assets/banner-light.svg">
    <img alt="Delegation · 在 Ghostty 和 Herdr TUI 中委派编程任务" src=".github/assets/banner-light.svg" width="100%">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/4sa1ary9/Deleggation/releases"><img alt="Releases" src="https://img.shields.io/badge/GitHub-Releases-2E407D?style=flat-square&amp;logo=github"></a>
  <img alt="macOS" src="https://img.shields.io/badge/macOS-111111?style=flat-square&logo=apple&logoColor=white">
  <img alt="Ghostty" src="https://img.shields.io/badge/Ghostty-111111?style=flat-square">
  <a href="#herdr-tui"><img alt="Herdr TUI" src="https://img.shields.io/badge/Herdr-TUI-087F78?style=flat-square"></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white">
</p>

<p align="center">
  <b>简体中文</b> &nbsp;·&nbsp; <a href="README.en.md">English</a> &nbsp;·&nbsp; <a href="README.ja.md">日本語</a>
</p>

<p align="center">
  <a href="#下载与安装">下载与安装</a> ·
  <a href="#herdr-tui">Herdr TUI</a> ·
  <a href="CHANGELOG.md">版本记录</a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="#实际场景">实际场景</a> ·
  <a href="#续接与接管">续接与接管</a> ·
  <a href="#权限与隐私">权限与隐私</a> ·
  <a href="#限制">限制</a> ·
  <a href="#打包与发版">打包与发版</a>
</p>

---

**Delegation** 让一个编程助手把任务交给另一个。Codex、Claude Code、OpenCode 和 Antigravity 都在真实终端里运行。主助手可以收取问题和最终答复，你也能随时打开原会话。

例如，让 Claude Code 实现一个功能，再请 Codex 审查同一份改动。你随时可以打开对应的标签页，查看过程或直接接手。

> [!WARNING]
> 仅在可信项目中运行。默认工作模式下，Claude Code 和 Antigravity 会跳过权限确认，OpenCode 会自动批准操作。使用前请查看[权限说明](#权限与隐私)。

## 下载与安装

| 方式 | 要求 | 获取 |
| :-- | :-- | :-- |
| **Release 压缩包** | macOS、Ghostty 或 Herdr TUI、Python 3.10+ | [Releases](https://github.com/4sa1ary9/Deleggation/releases) |
| **Git 克隆** | 同上，另需 Git | `git clone https://github.com/4sa1ary9/Deleggation.git` |

开始前确认：

- 默认使用 [Ghostty](https://ghostty.org/)。也可以只安装 [Herdr TUI](https://herdr.dev/tui/) 并启动服务，详见下方说明。
- 终端里的 `python3 --version` 为 3.10 或更高。
- 要用的 CLI（`codex`、`claude`、`opencode` v2、`agy`）已安装并完成登录，在 所选终端 的 shell `PATH` 中可用。
- `~/.local/bin` 已加入 `PATH`；还没有的话，把下面一行加入 `~/.zshrc` 后重开终端：

  ```bash
  export PATH="$HOME/.local/bin:$PATH"
  ```

### 安装

从 [Releases](https://github.com/4sa1ary9/Deleggation/releases) 的 Assets 下载对应版本的压缩包。尚未发版时请用下方的 Git 安装方式。以下以 0.2.0 为例。

```bash
mkdir -p "$HOME/.skills"
tar -xzf "$HOME/Downloads/delegation-0.2.0.tar.gz" -C "$HOME/.skills"
"$HOME/.skills/delegation-0.2.0/scripts/install.sh"
```

**Git 克隆**：

```bash
git clone https://github.com/4sa1ary9/Deleggation.git
cd Deleggation
./scripts/install.sh
```

安装脚本只创建软链接，重复执行是幂等的。需要同时把 Skill 暴露给各 Agent 的发现目录时，加上 `--with-skill-links`：

```bash
./scripts/install.sh --with-skill-links
```

| 路径 | 指向 | 何时创建 |
| :-- | :-- | :-- |
| `~/.skills/delegation` | 本仓库或解压目录 | 始终 |
| `~/.local/bin/codex-worker` 等四个命令 | `~/.skills/delegation/bin/*-worker` | 始终 |
| `~/.agents/skills/delegation`、`~/.claude/skills/delegation`、`~/.gemini/config/skills/delegation` | `~/.skills/delegation` | 仅 `--with-skill-links` |

安装前会检查链接冲突。遇到其他文件或安装目录，请先核对来源。

### 升级

- **Git 克隆**：`git -C <仓库目录> pull --ff-only`。软链接仍指向同一目录，无需重装；目录移动或新增入口时重新运行 `./scripts/install.sh`。
- **Release 压缩包**：先用旧版本的脚本卸载，再解压新版本并安装：

  ```bash
  ~/.skills/delegation/scripts/uninstall.sh
  # 在已解压的新版本目录中执行下一行
  ./scripts/install.sh --with-skill-links
  ```

升级只替换软链接，`~/.local/state/` 里的会话跟踪状态会保留。

### 卸载

在源码目录执行 `./scripts/uninstall.sh`（也可以运行 `~/.skills/delegation/scripts/uninstall.sh`）。脚本只删除仍指向本仓库或 `~/.skills/delegation` 的安装软链接，不会删除仓库、其他文件、各 CLI 的原生会话历史或状态目录；遇到非软链接或指向别处的链接会跳过。

## 快速开始

确认安装和入口可用：

```bash
for w in codex claude opencode agy; do "$w-worker" --list --limit 1; done
```

在项目目录里运行下面的命令。启动后，worker 会把原生会话 ID 写到 stderr，随后等待本轮结束。

```bash
codex-worker --scene plan "$PWD" "为会话检索提出两种实现，比较成本"
```

长任务用 `-` 从标准输入读取：

```bash
opencode-worker --scene work "$PWD" - <<'TASK'
在指定模块实现已确认的接口，列出改动和验证结果。
TASK
```

- 首次通过 AppleScript 控制 Ghostty 时，macOS 会请求自动化权限，按提示允许。
- 等待期间约每分钟在 stderr 报告耗时和最近工具名；stdout 最后一行保留 `SESSION_ID=...`。
- 默认最多等待 1800 秒（`--timeout` 可改）。超时会保留原进程，有会话 ID 时可用 `--watch` 或 `--wait` 继续。
- 运行 `*-worker --help` 查看全部参数；各入口的模型、权限选项见[文档](#文档)。

## Herdr TUI

先运行 `herdr`，让它保持运行。在项目目录里从任意终端执行以下命令。这里用的是 [Herdr TUI 的 Socket API](https://herdr.dev/tui/docs/socket-api/)，已在 0.9.5 上测试，无需安装 Herdr.app 或 hc。

```bash
codex-worker --terminal herdr --scene review "$PWD" "检查当前改动，列出回归风险"
```

- **一个项目一个工作区**。同一 Git 仓库的子目录和 worktree 复用同一 Workspace，各任务新建 Tab。非 Git 项目按实际路径分组。标签显示 CLI、场景和目录。
- **终端和对话分开管理**。`HERDR_PANE_ID` 用来定位面板，`SESSION_ID` 用于续接原生对话。运行中的会话始终使用原终端。`--new-window` 仅适用于 Ghostty。
- **目录信任**默认手动确认。若你信任所有派发任务的目录，在 `~/.config/delegation/folder-trust` 写入 `all`。四个 worker 在 Herdr 中共用这个设置，适用于新任务和需要重新启动 CLI 的续接。删除该文件可关闭后续自动确认，已被 CLI 记住的信任记录仍然有效。
- **启动期间**，worker 核对本次启动的前台进程、面板、工作目录和可见菜单，仅对能识别的目录信任选项按一次确认。面板文字不会保存。收到 `TRUST_SUBMITTED` 表示已发送按键，继续等待原任务。遇到 `ACTION=ASK_USER` 时检查原面板。路径被截断、选项不明确、登录、Hooks 或工具授权都需要人工处理。Ghostty 单独运行时仍由用户确认。
- **会话建立后**，`--watch` 或 `--status` 可能返回 `BLOCKED`。先查看原面板。收到 `NEEDS_INPUT` 再按问题 ID 回复。Herdr 的状态不能证明任务已经完成。
- 新会话默认使用 Ghostty。可设置 `DELEGATION_TERMINAL=herdr`，或在 `~/.config/delegation/terminal` 写入一行 `herdr`。单次 `--terminal` 优先。无法连接时不会改派到另一个终端。

## 实际场景

主助手负责目标、取舍和验收。小改动、已定位的问题、需要频繁往返确认接口的任务通常直接做。用户点名时按指定工具委派；两位助手并行写代码时分开工作目录，避免在同一文件里互相覆盖。

| 场景 | 什么时候用 | 主助手如何验收 |
| :-- | :-- | :-- |
| [plan](scenes/plan.md) | 独立出方案，只给原始需求、背景和约束 | 对比分歧，回到代码和数据核实 |
| [consult](scenes/consult.md) | 评估已有方案，附上设计和具体疑问 | 按真实使用路径判断是否采纳 |
| [work](scenes/work.md) | 有明确接口、范围和验收标准的实现 | 看改动和新增文件，自己重跑关键验证 |
| [review](scenes/review.md) | 只读检查改动，首次全面审查，第二次聚焦复核 | 核实触发路径，合并同因问题，最多两轮 |
| [research](scenes/research.md) | 只读技术调研、比较实现或查证论文 | 核对原始资料、版本、适用条件和证据缺口 |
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

- **方案对照**：把同一份原始需求交给不同工具独立做 `plan`，再由主助手核实分歧。
- **实现加独立审查**：一个 worker 做 `work`，完成后换另一个工具做 `review`，必要时按原编号复核一轮。
- **只读调研**：用 `opencode-worker --scene research` 查证版本与实现，要求附可复查的来源。
- **人工接管**。打开原来的标签页，核对正在执行的操作。人工回答问题后，先用 `--status` 检查，避免重复发送。

新开的只读场景默认给 Codex 设置 read-only，Claude 设置 plan。其他 CLI 沿用原权限，通过任务说明限制行为。场景运行前后对照 Git HEAD、已修改和未跟踪文件的状态、大小、修改时间；审查任务附带变更文件清单，超过 100 项时提示查看完整列表。只读期间的变化可能来自人工编辑或其他进程。Git 之外跳过检查，不递归扫描整个目录。检查无法覆盖被忽略文件、外部状态或先改后还原的操作。

## 续接与接管

```bash
claude-worker --list "$PWD" --limit 10
claude-worker --status "$id"
claude-worker --wait "$id" --timeout 1800 -o result.md
claude-worker --watch "$id"
claude-worker --reply "$id" --question-id "$qid" "选择第二项"
claude-worker --resume "$id" "$PWD" "按原编号复核已修复的问题"
claude-worker --last "$PWD" "补充一个边界情况"
```

- 新任务和回答都可以用 `-` 从标准输入读取。启动后将 ID 立即写入 stderr，等待期间约每分钟报告耗时和最近工具名。stdout 最后一行保留 `SESSION_ID=...`。
- `--list` 展示原生历史。`--last` 限定当前 worker 管理且目录一致的会话。明确知道 ID 时使用 `--resume`，工作目录必须匹配。活跃会话不自动重启或切换权限。关闭原标签页后可显式指定新参数。
- 按 [Skill 中的监听步骤](SKILL.md#本机委派期间持续监听) 在后台运行 `--watch`。每次返回一个尚未送达的问题、提醒或本轮结果。收到问题或提醒后立即再挂一个监听。同一轮的送达和发送记录只保存 ID，正文从原生会话读取。监听进程退出后可以重新接上，无常驻服务。
- `--status` 核对全部待答问题和提醒，即使已送达也可见。`--wait` 继续等首个待答问题或最终结果。二者与启动命令都不消耗监听事件，按 `SESSION_ID` 与 `QUESTION_ID` 或 `MESSAGE_ID` 去重。结束后待答问题标为 `EXPIRED_QUESTION_ID`，仅供核对。每个会话只跟踪最近一次委派。
- `--reply` 带 `--question-id` 时等该问题的回复确认后返回，保留原监听。省略 ID 时只允许单个待答问题，并沿用原来的等待行为。遇到多个无法精确选择的交互表单、过期问题或原进程身份不符时停止。未确认发送先检查原标签，避免重复提交。
- `--new-window` 为新启动的 CLI 打开窗口。`--close` 仅在成功完成且仍能核实原进程空闲时尝试关闭，超时、提问或忙碌时保留现场。`--skills` 查询本机技能。
- 预先记录的启动参数用于后续续接，不跟踪用户在 TUI 中临时切换的配置。旧记录没有参数时无法安全复用活动标签。首次续接已关闭的旧会话时请明确指定受限权限。

| 退出码 | 含义与下一步 |
| :-- | :-- |
| 0 | 按 STATUS 区分 BLOCKED / RUNNING、COMPLETE、REPLIED 和监听返回的 NEEDS_INPUT、MESSAGE |
| 1 | 执行失败、中断、回复未确认或 QUOTA。遇到额度限制直接告知用户，同会话同配置暂停重试五分钟 |
| 2 | 参数、目录、场景轮数或会话不符合要求 |
| 3 | CHANGED，先核对工作区变化 |
| 5 | 拦截自调或嵌套委派 |
| 20 | 启动、--wait 或 --status 遇到 NEEDS_INPUT，读取问题和 ID |
| 21 | BUSY，查询或等待原任务，不重复提交 |
| 124 | TIMEOUT，保留原进程。有会话 ID 时先核对 `--status`，否则查看原面板 |

## 权限与隐私

### 系统与 CLI 权限

Ghostty 通过 macOS 自动化接口接收命令，首次使用可能要求授权。Herdr TUI 使用本机 Unix socket。能访问此 socket 的进程可以控制终端，请勿公开或转发它。两种方式都沿用所选 CLI 的账号和配置。

各 worker 沿用对应 CLI 自己的权限模型：

| 入口 | 默认权限 | 只读场景（plan / consult / review / research） | 调整方式 |
| :-- | :-- | :-- | :-- |
| `codex-worker` | `-s workspace-write -a never` | 默认 `read-only` | `--readonly`、`--full`、`-s`、`-a`、`-m` |
| `claude-worker` | `--permission-mode bypassPermissions` | 默认 `plan` | `--permission-mode`、`-m` |
| `opencode-worker` | 启用 `--auto` | 通过任务说明约束并报告 Git 变化，不是沙箱 | `--no-auto` |
| `agy-worker` | `--dangerously-skip-permissions` | 通过任务说明约束并报告 Git 变化，不是沙箱 | `--mode plan`、`-m`、`-e` |

授权范围由各 CLI 及其启动参数决定。OpenCode 和 Antigravity 的只读场景依靠任务说明和事后检查。请自行核对改动和提交记录。

### 本机数据

- **没有账号、云端服务或遥测。** worker 自身不访问网络，也不代理模型请求；提示词和模型回复由各 CLI 直接发送给你为它配置的服务商，适用该 CLI 与服务商的隐私条款。
- **只读原生会话数据。** 按入口读取本机 CLI 的会话与配置：Codex 的 `~/.codex/`（rollout、`state_5.sqlite`、`config.toml`），Claude Code 的 `~/.claude/projects/`，OpenCode 的 `~/.local/share/opencode/opencode.db`（v2）以及本机 OpenCode API，Antigravity 的 `~/.gemini/antigravity-cli/`。`--skills` 会读取各 CLI 的技能目录和 Codex 插件配置。若存在 Vibe Island 的终端记录（如 `~/.claude/sessions/<pid>.json`），会读取其中的会话 ID 用来核对身份；不存在时跳过。
- **状态与 Git 快照。** 状态写在 `~/.local/state/<worker>/<SESSION_ID>.json` 及同目录 `.locks/`，采用会话级文件锁和原子替换；只保存运行元数据、启动设置、事件 ID、进程/标签信息以及必要的 Git 状态（HEAD、变更路径、大小、修改时间），不复制对话正文。场景任务开始前与结束后的工作目录 Git 状态会用于变化检查。
- **临时启动文件。** 启动阶段会把任务文本和启动脚本放进系统临时目录，会话识别完成后清理。只有显式传入 `-o` 才会把最终回复写入指定文件。
- **不保存密钥。** 本工具不读取或保存各 CLI 的 API Key 与登录凭据。

## 限制

- **本机支持 macOS**。依赖 zsh 和各 CLI 在 macOS 的数据目录。远程环境见 [SSH 指南](guides/remote.md)。
- **跟随 CLI 本机格式。** 新会话识别、历史列表和提问解析读取各 CLI 的 JSONL/SQLite/日志格式；CLI 升级改变格式后可能需要更新 worker。`--list` 只反映对应 CLI 已有的本机数据。
- **依赖交互式终端。** CLI 必须在 所选终端 的 shell `PATH` 中可用并已完成登录；首次启动可能被 CLI 的审批、Hook、信任目录提示或权限弹窗挡住，需要用户在 所选终端 标签页里处理。worker 超时或中断不会杀死原进程，也不保证自动回收标签页。
- **监听时限**。每次 `--watch` 交付一个事件或本轮结果。主助手要主动续接监听，恢复后用 `--status` 补查。每个会话只追踪最近一轮。
- **只读与检查不是安全边界。** Git 检查只对比工作目录的状态元数据，可能被并发编辑、其他进程或先改后还原绕过，也不覆盖被忽略文件、子模块外部状态或工作目录之外的变化；对 OpenCode 和 Antigravity，只读主要靠任务说明。结果需要主助手核实。
- **问答接管有边界。** 只识别各 CLI 中可解析的提问形式；遇到多个无法精确选择的表单、过期问题、pid/标签身份不符或回复未确认时会停止，要求回原标签页核对，不要盲目重发。
- **并行写入要隔离目录。** 同一工作目录同时运行多个会写文件的 worker 可能互相覆盖；只在独立工作目录并行写入。

## 打包与发版

在准备发版的 Git 提交上运行以下命令。打包脚本只包含已提交的文件，输出到 `dist/delegation-0.2.0.tar.gz`。

```bash
python3 -B -m unittest discover -s tests
./scripts/package.sh 0.2.0 HEAD
```

维护者推送 `v0.2.0` 这样的版本标签后，[发布工作流](.github/workflows/release.yml) 会在 macOS 上重新打包、解压并运行测试。全部通过后生成附带压缩包的 GitHub Release 草稿，维护者核对说明和附件后再公开。

## 文档

- [delegation Skill](SKILL.md)：角色选择、监听、回复与验收流程
- 本机入口：[Codex](guides/codex.md) · [Claude Code](guides/claude.md) · [OpenCode](guides/opencode.md) · [Antigravity](guides/agy.md)
- [SSH 远程指南](guides/remote.md)
- 场景说明：[plan](scenes/plan.md) · [consult](scenes/consult.md) · [work](scenes/work.md) · [review](scenes/review.md) · [research](scenes/research.md)
