<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/banner-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset=".github/assets/banner-light.svg">
    <img alt="Delegation: hand off tasks to another interactive agent in Ghostty" src=".github/assets/banner-light.svg" width="100%">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/4sa1ary9/Deleggation/releases"><img alt="Releases" src="https://img.shields.io/badge/GitHub-Releases-2E407D?style=flat-square&amp;logo=github"></a>
  <img alt="macOS" src="https://img.shields.io/badge/macOS-111111?style=flat-square&logo=apple&logoColor=white">
  <img alt="Ghostty" src="https://img.shields.io/badge/Ghostty-111111?style=flat-square">
  <img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white">
</p>

<p align="center">
  <a href="README.md">简体中文</a> &nbsp;·&nbsp; <b>English</b> &nbsp;·&nbsp; <a href="README.ja.md">日本語</a>
</p>

<p align="center">
  <a href="#download--install">Download &amp; install</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#real-world-scenarios">Scenarios</a> ·
  <a href="#continue--take-over">Continue &amp; take over</a> ·
  <a href="#permissions--privacy">Permissions &amp; privacy</a> ·
  <a href="#limitations">Limitations</a> ·
  <a href="#packaging--releases">Packaging &amp; releases</a>
</p>

---

Delegation is a multi-agent delegation toolkit for macOS. It launches the native interactive CLI of Codex, Claude Code, OpenCode or Antigravity inside your existing Ghostty instance, returns the final answer and questions to the lead assistant, and keeps native session history, Vibe Island monitoring and manual takeover intact.

Ask Claude Code to implement a feature, then have Codex review the diff. Open either tab at any time to inspect the session or take over.

> [!WARNING]
> Use trusted projects only. In the default work mode, Claude Code and Antigravity skip permission prompts and OpenCode auto-approves operations. Check [permissions](#permissions--privacy) before starting.

## Download & install

| Distribution | Requirements | Get it |
| :-- | :-- | :-- |
| **Release tarball** | macOS, Ghostty, Python 3.10+ | [Releases](https://github.com/4sa1ary9/Deleggation/releases) |
| **Git clone** | Same as above, plus Git | `git clone https://github.com/4sa1ary9/Deleggation.git` |

Before you start:

- Ghostty is installed and has been launched at least once.
- `python3 --version` reports 3.10 or later.
- The CLI you want to use (`codex`, `claude`, `opencode` v2 or `agy`) is installed, signed in, and available on `PATH` in Ghostty's shell.
- `~/.local/bin` is on `PATH`. If not, add this line to `~/.zshrc` and open a new terminal:

  ```bash
  export PATH="$HOME/.local/bin:$PATH"
  ```

### Install

Download the archive from [Releases](https://github.com/4sa1ary9/Deleggation/releases) → Assets. Use the Git instructions below if there are no releases yet. Example for 0.1.0

```bash
mkdir -p "$HOME/.skills"
tar -xzf "$HOME/Downloads/delegation-0.1.0.tar.gz" -C "$HOME/.skills"
"$HOME/.skills/delegation-0.1.0/scripts/install.sh"
```

**Git clone**:

```bash
git clone https://github.com/4sa1ary9/Deleggation.git
cd Deleggation
./scripts/install.sh
```

The installer only creates symlinks and is idempotent. To also expose the skill in the agents' skill discovery directories, pass `--with-skill-links`:

```bash
./scripts/install.sh --with-skill-links
```

| Path | Points to | Created |
| :-- | :-- | :-- |
| `~/.skills/delegation` | This repository or extracted directory | Always |
| `~/.local/bin/codex-worker` and the other three commands | `~/.skills/delegation/bin/*-worker` | Always |
| `~/.agents/skills/delegation`, `~/.claude/skills/delegation`, `~/.gemini/config/skills/delegation` | `~/.skills/delegation` | Only with `--with-skill-links` |

The installer checks for conflicting links before installation. Inspect existing files before moving them.

### Upgrade

- **Git clone**: run `git -C <repo> pull --ff-only`. The symlinks still point to the same directory, so no reinstall is needed. If you move the repository or add entry points, run `./scripts/install.sh` again.
- **Release tarball**: uninstall with the old version, then extract and install the new one:

  ```bash
  ~/.skills/delegation-0.1.0/scripts/uninstall.sh
  # after extracting delegation-<new-version>.tar.gz into ~/.skills
  ~/.skills/delegation-<new-version>/scripts/install.sh
  ```

Upgrading only replaces symlinks; worker state under `~/.local/state/` is preserved.

### Uninstall

From the source directory, run `./scripts/uninstall.sh` (or `~/.skills/delegation/scripts/uninstall.sh`). It removes only install symlinks that still point to this repository or to `~/.skills/delegation`. It never deletes the repository, other files, native CLI history or the state directory; non-symlinks and symlinks pointing elsewhere are skipped.

## Quick start

Check that the commands are installed:

```bash
for w in codex claude opencode agy; do "$w-worker" --list --limit 1; done
```

Start a task. The worker opens a new Ghostty tab (or a new window when none exists), runs the native CLI there, prints the session ID to stderr immediately, and waits for the turn to finish:

```bash
codex-worker --scene plan "$PWD" "Propose two approaches for session search and compare their cost"
```

For long prompts, use `-` to read from stdin:

```bash
opencode-worker --scene work "$PWD" - <<'TASK'
Implement the agreed interface in the specified module and list the changes and verification results.
TASK
```

- The first time AppleScript controls Ghostty, macOS asks for Automation permission. Allow it.
- While waiting, stderr reports elapsed time and the latest tool about once a minute; the last line of stdout keeps `SESSION_ID=...`.
- The default timeout is 1800 seconds (`--timeout` changes it). A timeout does not kill the original process; continue with `--watch` or `--wait` as suggested.
- Run `*-worker --help` for all flags; see [Docs](#docs) for per-worker model and permission options.

## Real-world scenarios

The lead assistant owns the goal, trade-offs and verification. Small edits, already-localized bugs, and tasks that need frequent interface checks are usually done directly. When the user names a tool, delegate to that tool. Run two writers in separate working directories so they do not overwrite each other's files.

| Scene | When to use | How the lead verifies |
| :-- | :-- | :-- |
| [plan](scenes/plan.md) | Independent proposal from the raw requirements, background and constraints | Compare disagreements against code and data |
| [consult](scenes/consult.md) | Evaluate an existing design with concrete questions | Judge against the real usage path before adopting |
| [work](scenes/work.md) | Implementation with clear interface, scope and acceptance criteria | Inspect edits and new files, rerun key checks yourself |
| [review](scenes/review.md) | Read-only review: a full first pass and one focused recheck | Verify trigger paths, merge same-cause issues, max two rounds |
| [research](scenes/research.md) | Read-only technical research, implementation comparison or paper lookup | Check primary sources, versions, applicability and evidence gaps |
| omitted | Ordinary question or custom task | Verify against the task agreement |

```bash
claude-worker --scene plan "$PWD" "Propose two approaches for session search and compare their cost"
agy-worker --scene consult "$PWD" "Evaluate the empty state and action path of the existing sidebar"
opencode-worker --scene work "$PWD" - <<'TASK'
Implement the agreed interface in the specified module and list the changes and verification results.
TASK
codex-worker --scene review "$PWD" "Review uncommitted changes, focusing on cancellation and resume"
opencode-worker --scene research "$PWD" "Compare local versions and official docs on session resume; cite sources"
```

- **Compare plans**: give the same raw requirements to different tools for independent `plan` runs, then verify the disagreements yourself.
- **Implement, then independently review**: one worker runs `work`, then another tool runs `review`, with one numbered recheck if needed.
- **Read-only research**: use `opencode-worker --scene research` for version and implementation checks and require verifiable sources.
- **Manual takeover**: sessions and tabs are right in front of you; continue directly in Ghostty. Workers resume from saved session metadata.

New read-only scenes default Codex to read-only and Claude to plan. Other CLIs keep their own permissions and rely on prompt instructions. Each scene compares Git HEAD, modified and untracked file state, size and mtime before and after the run. Review tasks include the changed-file list and tell the reviewer to inspect the full list when it exceeds 100 entries. Changes during a read-only run may come from manual edits or other processes. Outside Git the check is skipped, and it never recursively scans the whole directory. It cannot cover ignored files, external state, or edits reverted before the check.

## Continue & take over

```bash
claude-worker --list "$PWD" --limit 10
claude-worker --status "$id"
claude-worker --wait "$id" --timeout 1800 -o result.md
claude-worker --watch "$id"
claude-worker --reply "$id" --question-id "$qid" "Use the second option"
claude-worker --resume "$id" "$PWD" "Recheck the fixed issues under their original numbers"
claude-worker --last "$PWD" "Add one more edge case"
```

- New tasks and replies can read `-` from stdin. The session ID is printed to stderr right after launch; while waiting, stderr reports elapsed time and the latest tool about once a minute. The last line of stdout keeps `SESSION_ID=...`.
- `--list` shows native history. `--last` is limited to sessions managed by this worker with a matching directory. Use `--resume` when you know the ID; the working directory must match. Active sessions are not restarted or given new permissions automatically. After closing the original tab, specify new restricted flags explicitly.
- Run `--watch` in the background following the [skill's monitoring steps](SKILL.md#本机委派期间持续监听). Each call returns one undelivered question, reminder or turn end. After receiving a question or reminder, attach the next watcher immediately. Delivery and send records store only IDs; bodies are read from the native session. A watcher can be reattached after it exits; there is no daemon.
- `--status` shows all pending questions and reminders, even delivered ones. `--wait` keeps waiting for the first pending question or final result. Neither they nor task launch consume watch events; deduplication uses `SESSION_ID` with `QUESTION_ID` or `MESSAGE_ID`. At turn end, pending questions are marked `EXPIRED_QUESTION_ID` for reference. Each session tracks only its latest delegation.
- With `--reply --question-id`, the command waits until that answer is confirmed and keeps the watch state. Without an ID it accepts only a single pending question and keeps the previous waiting behavior. It stops on multiple forms that cannot be selected precisely, stale questions, or a process identity mismatch. If sending is unconfirmed, inspect the original tab before retrying to avoid double submission.
- `--new-window` opens a new window for a new CLI. `--close` closes the tab only after a successful turn when the original process is still verifiably idle; timeouts, questions and busy states keep the tab. `--skills` lists local skills.
- Saved launch flags are reused for continuation and do not track options toggled inside the TUI. Old records without flags cannot safely reuse a live tab. When resuming a closed old session for the first time, pass restricted permissions explicitly.

| Exit code | Meaning and next step |
| :-- | :-- |
| 0 | Inspect STATUS: RUNNING, COMPLETE, REPLIED, or NEEDS_INPUT / MESSAGE from watch |
| 1 | Execution failed, interrupted, reply unconfirmed, or QUOTA. Report quota limits to the user; do not retry the same session and settings for five minutes |
| 2 | Invalid arguments, directory, scene round or session |
| 3 | CHANGED; inspect working-tree changes first |
| 5 | Self-delegation or nested delegation blocked |
| 20 | Launch, `--wait` or `--status` hit NEEDS_INPUT; read the question and ID |
| 21 | BUSY; inspect or wait for the original task, do not resubmit |
| 124 | TIMEOUT; the original process is kept. Check `--status`, then continue with `--watch` or `--wait` |

## Permissions & privacy

### System and CLI permissions

Delegation drives Ghostty through `osascript`: opening a tab or window, naming tabs, typing text and keys into a terminal, verifying the foreground process, and closing an idle terminal. macOS asks whether the current terminal host may control Ghostty; allow it. You can change this later under System Settings → Privacy & Security → Automation. If the working directory or CLI data lives in protected locations such as Documents or Desktop, macOS may also ask for file access. Delegation does not use Accessibility or Screen Recording and never reads the screen.

Each worker inherits its CLI's own permission model:

| Entry point | Default permissions | Read-only scenes (plan / consult / review / research) | How to adjust |
| :-- | :-- | :-- | :-- |
| `codex-worker` | `-s workspace-write -a never` | Defaults to `read-only` | `--readonly`, `--full`, `-s`, `-a`, `-m` |
| `claude-worker` | `--permission-mode bypassPermissions` | Defaults to `plan` | `--permission-mode`, `-m` |
| `opencode-worker` | `--auto` enabled | Prompt instructions plus Git change checks, not a sandbox | `--no-auto` |
| `agy-worker` | `--dangerously-skip-permissions` | Prompt instructions plus Git change checks, not a sandbox | `--mode plan`, `-m`, `-e` |

CLI flags control permissions. Read-only scenes in OpenCode and Antigravity rely on instructions and an after-the-fact check. Review the diff and commit history.

### Local data

- **No account, cloud service or telemetry.** Workers make no network requests and do not proxy model traffic. Prompts and replies travel directly between each CLI and the provider you configured for it, under that CLI's and provider's privacy terms.
- **Native session data is read-only.** Depending on the entry point, workers read local CLI session and config data: Codex `~/.codex/` (rollouts, `state_5.sqlite`, `config.toml`); Claude Code `~/.claude/projects/`; OpenCode `~/.local/share/opencode/opencode.db` (v2) and the local OpenCode API; Antigravity `~/.gemini/antigravity-cli/`. `--skills` reads CLI skill directories and Codex plugin config. If a Vibe Island terminal record exists (for example `~/.claude/sessions/<pid>.json`), its session ID is read to verify identity; otherwise it is skipped.
- **State and Git snapshots.** State lives in `~/.local/state/<worker>/<SESSION_ID>.json` and `.locks/` beside it, using per-session file locks and atomic replacement. It stores run metadata, launch settings, event IDs, process/tab info and necessary Git state (HEAD, changed paths, size, mtime), not conversation bodies. Git state before and after scene runs is used for change checks.
- **Temporary launch files.** The prompt text and launcher script are placed in the system temporary directory during startup and removed after the session is identified. The final reply is written to a file only when `-o` is given explicitly.
- **No secrets stored.** This tool does not read or save CLI API keys or login credentials.

## Limitations

- **macOS and Ghostty only.** It relies on Ghostty's AppleScript terminal API, `osascript`, `zsh` and macOS CLI data locations. Linux desktops and local tmux-only setups are not supported. See the [SSH guide](guides/remote.md) for remote hosts.
- **Tied to local CLI formats.** New-session discovery, history listing and question parsing read each CLI's JSONL/SQLite/log formats; CLI upgrades that change those formats may require worker updates. `--list` only reflects local data the CLI already has.
- **Depends on an interactive terminal.** The CLI must be available on Ghostty's shell `PATH` and already signed in. Startup may block on CLI approval prompts, hooks, directory-trust prompts or permission dialogs that the user must handle in the Ghostty tab. Timeouts and interruptions do not kill the original process and do not guarantee tab cleanup.
- **No daemon.** `--watch` and `--wait` are foreground processes and can be reattached after exiting; there are no push notifications and no background takeover. Each session tracks only its latest delegation; live sessions cannot change permissions or models automatically; `--last` only sees worker-managed sessions; `review` allows at most two rounds.
- **Read-only checks are not a security boundary.** Git checks compare working-directory status metadata and can be defeated by concurrent edits, other processes, or edit-then-revert; they do not cover ignored files, external states or changes outside the working directory. For OpenCode and Antigravity, read-only behavior relies mainly on task instructions. The lead must verify results.
- **Question and reply handling has edges.** Only parseable question forms are handled. Multiple forms that cannot be selected precisely, stale questions, process/tab identity mismatches or unconfirmed replies stop the command; inspect the original tab and never blindly resend.
- **Isolate parallel writers.** Multiple workers writing in the same working directory can overwrite each other; run parallel writers in separate working directories.

## Packaging & releases

Run these commands on the release commit. Only committed files are packaged in `dist/delegation-0.1.0.tar.gz`.

```bash
python3 -B -m unittest discover -s tests
./scripts/package.sh 0.1.0 HEAD
```

Pushing a version tag such as `v0.1.0` triggers the [release workflow](.github/workflows/release.yml) on macOS. It tests the extracted package and prepares a draft GitHub Release with the archive attached. Review the notes and asset before publishing.

## Docs

- [Delegation skill](SKILL.md): role selection, monitoring, replies and acceptance (Chinese)
- Local workers: [Codex](guides/codex.md) · [Claude Code](guides/claude.md) · [OpenCode](guides/opencode.md) · [Antigravity](guides/agy.md) (Chinese)
- [Remote SSH guide](guides/remote.md)
- Scenes: [plan](scenes/plan.md) · [consult](scenes/consult.md) · [work](scenes/work.md) · [review](scenes/review.md) · [research](scenes/research.md) (Chinese)
