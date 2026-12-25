# Delegation user guide

[简体中文](guide.md) · [English](guide.en.md) · [日本語](guide.ja.md)

<p align="center">
  <a href="#download--install">Download &amp; install</a> ·
  <a href="#herdr-tui">Herdr TUI</a> ·
  <a href="../CHANGELOG.md">Changelog</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#real-world-scenarios">Scenarios</a> ·
  <a href="#continue--take-over">Continue &amp; take over</a> ·
  <a href="#permissions--privacy">Permissions &amp; privacy</a> ·
  <a href="#limitations">Limitations</a> ·
  <a href="#packaging--releases">Packaging &amp; releases</a>
</p>

> [!WARNING]
> Use trusted projects only. In the default work mode, Claude Code and Antigravity skip permission prompts and OpenCode auto-approves operations. Check [permissions](#permissions--privacy) before starting.

## Download & install

| Distribution | Requirements | Get it |
| :-- | :-- | :-- |
| **Release tarball** | macOS or Linux, Herdr TUI, Python 3.10+, Git | [Releases](https://github.com/4sa1ary9/Delegation/releases) |
| **Git clone** | Same as above | `git clone https://github.com/4sa1ary9/Delegation.git` |

> **Choose an edition** · The `main` branch uses Herdr TUI. For Ghostty without Herdr, use the classic edition on the `ghostty` branch (0.1.0). Both editions install the same commands. Uninstall the old links before switching.

- Install [Herdr TUI](https://herdr.dev/tui/). The desktop app is optional and no window has to stay open. The worker starts Herdr in the background when needed, and `herdr` shows running sessions.
- `python3 --version` reports 3.10 or later.
- The CLI you want to use (`codex`, `claude`, `opencode` v2 or `agy`) is installed, signed in, and available on `PATH` in the Herdr shell.
- `~/.local/bin` is on `PATH`. If not, add this line to `~/.zshrc` (`~/.bashrc` for bash) and open a new terminal:

  ```bash
  export PATH="$HOME/.local/bin:$PATH"
  ```

### Install

Follow the [manual install steps](../README.en.md#install-manually) for a Release, or install from Git.

```bash
git clone https://github.com/4sa1ary9/Delegation.git
cd Delegation
./scripts/install.sh --with-skill-links
```

The installer creates the symlinks below. Omit `--with-skill-links` for CLI-only use.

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
  ~/.skills/delegation/scripts/uninstall.sh
  # Run the next line from the newly extracted directory
  ./scripts/install.sh --with-skill-links
  ```

Upgrading only replaces symlinks; worker state under `~/.local/state/` is preserved.

### Uninstall

From the source directory, run `./scripts/uninstall.sh` (or `~/.skills/delegation/scripts/uninstall.sh`). It removes only install symlinks that still point to this repository or to `~/.skills/delegation`. It never deletes the repository, other files, native CLI history or the state directory; non-symlinks and symlinks pointing elsewhere are skipped.

## Quick start

Check that the commands are installed:

```bash
for w in codex claude opencode agy; do "$w-worker" --list --limit 1; done
```

Run this from the project folder. The worker prints the native session ID to stderr and waits for the turn.

```bash
codex-worker --scene plan "$PWD" "Propose two approaches for session search and compare their cost"
```

For long prompts, use `-` to read from stdin:

```bash
opencode-worker --scene work "$PWD" - <<'TASK'
Implement the agreed interface in the specified module and list the changes and verification results.
TASK
```

- While waiting, stderr reports elapsed time, the latest tool and `quiet` (seconds since the native transcript last changed) about once a minute; the last line of stdout keeps `SESSION_ID=...`.
- The launch command returns early when the worker asks a question or sends a reminder. Continue with `--watch`. `-o FILE` receives the full reply when the turn ends, even if `--watch` or `--wait` collects it, and stdout shows only the path and length.
- The default timeout is 1800 seconds (set with `--timeout`). The process stays alive on timeout. With a session ID, continue with `--watch` or `--wait`.
- Run `*-worker --help` for all flags; see [Docs](#docs) for per-worker model and permission options.

## Herdr TUI

Run the following from your repository in any terminal. Workers use the [Herdr TUI socket API](https://herdr.dev/tui/docs/socket-api/), tested on 0.9.5.

```bash
codex-worker --scene review "$PWD" "Review the diff for regressions"
```

- Subdirectories and worktrees in a Git repository share a workspace. Each task opens a tab labeled with the CLI, scene and folder. Outside Git, the resolved directory identifies the project.
- Use `HERDR_PANE_ID` to find the pane and `SESSION_ID` to resume the native conversation. Live sessions stay in their original terminal.
- Folder trust is manual by default. If you trust every directory you delegate to, write `all` to `~/.config/delegation/folder-trust`. All four workers share this Herdr setting for new tasks and resumed tasks that reopen the CLI. Removing the file disables future automatic confirmations. Trust already saved by a CLI remains in effect.
- During startup the worker verifies the foreground process, pane, working directory and visible menu. It confirms a recognized folder trust option once and does not store the screen text. `TRUST_SUBMITTED` means the keys were sent. Wait for the original task. For `ACTION=ASK_USER`, inspect the pane. Truncated paths, ambiguous menus, sign-in, hooks and tool permissions require manual handling.
- If `--watch` or `--status` returns `BLOCKED`, inspect the original pane. Reply by ID only for `NEEDS_INPUT`. Terminal status alone cannot confirm completion.

## Real-world scenarios

The lead assistant owns the goal, trade-offs and verification. Small edits, already-localized bugs, and tasks that need frequent interface checks are usually done directly. When the user names a tool, delegate to that tool. Default to the lead session's workspace root, or the existing project root when there is no workspace, without creating extra directories for parallelism. Split parallel writes across non-overlapping file scopes.

| Scene | When to use | How the lead verifies |
| :-- | :-- | :-- |
| [plan](../scenes/plan.md) | Independent proposal from the raw requirements, background and constraints | Compare disagreements against code and data |
| [consult](../scenes/consult.md) | Evaluate an existing design with concrete questions | Judge against the real usage path before adopting |
| [work](../scenes/work.md) | Implementation with clear interface, scope and acceptance criteria | Inspect edits and new files, rerun key checks yourself |
| [review](../scenes/review.md) | Read-only review: a full first pass and one focused recheck | Verify trigger paths, merge same-cause issues, max two rounds |
| [research](../scenes/research.md) | Read-only technical research, implementation comparison or paper lookup | Check primary sources, versions, applicability and evidence gaps |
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
- **Manual takeover**. Open the original tab and inspect progress. Check `--status` after a manual reply to avoid sending it twice.

New read-only scenes default Codex to read-only, omit `--permission-mode` for Claude so it uses its own default mode, and keep the other workers' launch permissions while relying on prompt instructions. Each scene compares Git HEAD, modified and untracked file state, size and mtime before and after the run. Review tasks include the changed-file list and tell the reviewer to inspect the full list when it exceeds 100 entries. Changes during a read-only run may come from manual edits or other processes. Outside Git the check is skipped, and it never recursively scans the whole directory. It cannot cover ignored files, external state, or edits reverted before the check.

### Subprojects and handoffs

To review the `app` repository from a shared `~/Projects` workspace, run

```bash
claude-worker --task app-search --target app --scene review "$HOME/Projects" "Review the search changes"
codex-worker --list --task app-search
```

- Local workers accept an absolute or workspace-relative `--target`. The directory must exist inside the workspace after resolving symlinks. The prompt names the target. Herdr grouping, the CLI working directory and permissions stay the same. Scene checks cover the entire Git repository containing the target. Check any enclosing repository separately. The first `work` turn reports pre-existing changes.
- Group related sessions with `--task`. Use 1–64 lowercase ASCII letters, digits or hyphens, starting with a letter or digit. Run `--list --task <id> [workdir]` from any worker to search all four local workers. Results omit native titles and messages and show the 15 most recently updated state files by default. Use `--limit` for more.
- `--resume` inherits both values. You can add a missing value, but cannot change an existing one. `--last` filters by any target or task ID provided. Use just the session ID to check, wait, watch or reply.
- For handoffs, the lead can record goals, evidence, acceptance decisions and next steps in `~/.local/state/delegation/tasks/<id>/HANDOFF.md`. Workers track only the latest turn per session and leave the handoff file to the lead. Check execution results using the worker and session ID from the list.

## Continue & take over

```bash
claude-worker --list "$PWD" --limit 10
claude-worker --status "$id"
claude-worker --wait "$id" --timeout 1800 -o result.md
claude-worker --watch "$id"
claude-worker --stop "$id"
claude-worker --reply "$id" --question-id "$qid" "Use the second option"
claude-worker --resume "$id" "$PWD" "Recheck the fixed issues under their original numbers"
claude-worker --last "$PWD" "Add one more edge case"
```

- New tasks and replies can read `-` from stdin. The session ID is printed to stderr right after launch; while waiting, stderr reports elapsed time and the latest tool about once a minute. The last line of stdout keeps `SESSION_ID=...`.
- `--list` shows native history. `--last` is limited to sessions managed by this worker with a matching directory. Use `--resume` when you know the ID; the working directory must match. Active sessions are not restarted or given new permissions automatically. After closing the original tab, specify new restricted flags explicitly.
- Wait in the background following the [skill's monitoring steps](../SKILL.md#本机委派期间持续监听). The launch command and each `--watch` return one undelivered question, reminder or turn end. One waiting process per turn is enough. After a question or reminder, continue with `--watch`. Delivery and send records store only IDs; bodies are read from the native session. A watcher can be reattached after it exits; there is no daemon.
- `--status` shows all pending questions and reminders, even delivered ones. `--wait` keeps waiting for the first pending question or final result. Neither consumes watch events; deduplication uses `SESSION_ID` with `QUESTION_ID` or `MESSAGE_ID`. At turn end, pending questions are marked `EXPIRED_QUESTION_ID` for reference. Each session tracks only its latest delegation.
- Running status includes `quiet`. Long commands and deep reasoning can also stay quiet for minutes. Antigravity API retries appear as `retry`. `--stop` verifies the pane and process, then exits that CLI. The waiting command reports an error, and `--resume` still works afterwards.
- With `--reply --question-id`, the command waits until that answer is confirmed and keeps the watch state. Without an ID it accepts only a single pending question and keeps the previous waiting behavior. It stops on multiple forms that cannot be selected precisely, stale questions, or a process identity mismatch. If sending is unconfirmed, inspect the original tab before retrying to avoid double submission.
- After a successful turn the worker closes its own idle CLI. The Herdr server, other tabs and native history remain available. `--resume` restores the conversation in a new tab. Existing commands with `--close` still work.
- `--watch` and `--wait` can also finish cleanup when they collect the result. `--status` only inspects. Pending questions, timeouts, failures, an identity mismatch, later input or an explicit Claude background task in this turn leave the tab open. No cleanup service runs after all observers exit. `--skills` lists local skills.
- Saved launch flags are reused for continuation and do not track options toggled inside the TUI. Old records without flags cannot safely reuse a live tab. When resuming a closed old session for the first time, pass restricted permissions explicitly.

Workers record each reply or live continuation before sending it. If the acknowledgement is lost, they check the native transcript for up to five seconds. On `UNCONFIRMED`, inspect the original tab. The worker blocks a second reply to the same question ID in this turn. Use `--wait` to collect a continuation that reached the CLI. If you confirm the input never arrived, handle it in the original tab.

Login and model errors keep `STATUS=ERROR`. On stderr, `REASON=AUTH_REQUIRED` points to CLI login and `REASON=MODEL_UNAVAILABLE` to the model name or account access.

| Exit code | Meaning and next step |
| :-- | :-- |
| 0 | Inspect STATUS: BLOCKED / RUNNING, COMPLETE, REPLIED, or NEEDS_INPUT / MESSAGE from watch |
| 1 | Execution failed, interrupted, reply unconfirmed, or QUOTA. Report quota limits to the user; do not retry the same session and settings for five minutes |
| 2 | Invalid arguments, directory, scene round or session |
| 3 | CHANGED; inspect working-tree changes first |
| 5 | Self-delegation or nested delegation blocked |
| 20 | Launch, `--wait` or `--status` hit NEEDS_INPUT; read the question and ID |
| 21 | BUSY; inspect or wait for the original task, do not resubmit |
| 124 | TIMEOUT. The process stays alive. Check `--status` if you have a session ID, otherwise inspect the original pane |

## Permissions & privacy

### System and CLI permissions

Herdr TUI uses a local Unix socket. Access to this socket allows terminal control. Keep it private. Each CLI uses its existing account and configuration.

Each worker inherits its CLI's own permission model:

| Entry point | Default permissions | Read-only scenes (plan / consult / review / research) | How to adjust |
| :-- | :-- | :-- | :-- |
| `codex-worker` | `-s workspace-write -a never` | Defaults to `read-only` | `--readonly`, `--full`, `-s`, `-a`, `-m` |
| `claude-worker` | `--permission-mode bypassPermissions` | Omits `--permission-mode` (uses Claude's default mode), relies on instructions and Git checks | `--permission-mode`, `-m` |
| `opencode-worker` | `--auto` enabled | Prompt instructions plus Git change checks, not a sandbox | `--no-auto` |
| `agy-worker` | `--dangerously-skip-permissions` | Prompt instructions plus Git change checks, not a sandbox | `--mode plan`, `-m`, `-e` |

CLI flags control permissions. In read-only scenes, Claude omits `--permission-mode` to use its own default mode while OpenCode and Antigravity keep their worker launch flags; all three rely on instructions and an after-the-fact check. Review the diff and commit history.

### Local data

- **No account, cloud service or telemetry.** Workers make no network requests and do not proxy model traffic. Prompts and replies travel directly between each CLI and the provider you configured for it, under that CLI's and provider's privacy terms.
- **Native session data is read-only.** Depending on the entry point, workers read local CLI session and config data: Codex `~/.codex/` (rollouts, `state_5.sqlite`, `config.toml`); Claude Code `~/.claude/projects/`; OpenCode `~/.local/share/opencode/opencode.db` (v2) and the local OpenCode API; Antigravity `~/.gemini/antigravity-cli/`. `--skills` reads CLI skill directories and Codex plugin config. If a Vibe Island terminal record exists (for example `~/.claude/sessions/<pid>.json`), its session ID is read to verify identity; otherwise it is skipped.
- **State and Git snapshots.** State lives in `~/.local/state/<worker>/<SESSION_ID>.json` and `.locks/` beside it, using per-session file locks and atomic replacement. It stores run metadata, launch settings, the `-o` path, event IDs, process/tab info and necessary Git state (HEAD, changed paths, size, mtime), not conversation bodies. Git state before and after scene runs is used for change checks.
- **Temporary launch files.** The prompt text and launcher script are placed in the system temporary directory during startup and removed after the session is identified. The final reply is written to a file only when `-o` is given explicitly.
- **No secrets stored.** This tool does not read or save CLI API keys or login credentials.

## Limitations

- **macOS and Linux**. On Linux, Codex, OpenCode and Antigravity were tested on Ubuntu 24.04. Claude Code has not been tested there yet. View sessions on a remote host with `herdr --remote <host>`. See the [SSH guide](../guides/remote.md) to call workers from another machine.
- **Tied to local CLI formats.** New-session discovery, history listing and question parsing read each CLI's JSONL/SQLite/log formats; CLI upgrades that change those formats may require worker updates. `--list` reads native history by default. Adding `--task` queries worker state instead.
- **Interactive sessions.** Sign-in, hooks and permissions may need attention in the Herdr pane. Check the original pane after a timeout or interruption. The CLI may still be running.
- **Watching**. The launch command and each `--watch` return one event or the current result. Start it again after an event and reconcile with `--status` after interruptions. Only the latest delegated turn is tracked.
- **Read-only checks are not a security boundary.** Git checks compare working-directory status metadata and can be defeated by concurrent edits, other processes, or edit-then-revert; they do not cover ignored files, external states or changes outside the working directory. For Claude, OpenCode and Antigravity, read-only behavior relies mainly on task instructions and after-the-fact checks (with Claude also subject to its default mode). The lead must verify results.
- **Question and reply handling has edges.** Only parseable question forms are handled. Multiple forms that cannot be selected precisely, stale questions, process/tab identity mismatches or unconfirmed replies stop the command; inspect the original tab and never blindly resend.
- **Avoid overlapping parallel writes.** Multiple writers sharing a working directory can overwrite each other if their edits touch the same files. Serialize tasks when scopes conflict or depend on one another.

## Packaging & releases

Run these commands on the release commit. Only committed files are packaged in `dist/delegation-0.3.0.tar.gz`.

```bash
python3 -B -m unittest discover -s tests
./scripts/package.sh 0.3.0 HEAD
```

Tag each edition on its own branch. Herdr starts at `v0.2.0` on `main`. The classic edition stays at `v0.1.0` on `ghostty` and has its own release cycle. On a tag push, the [release workflow](../.github/workflows/release.yml) tests the extracted package on macOS and creates a draft. Check the edition, title and asset before publishing.

## Docs

- [Delegation skill](../SKILL.md): role selection, monitoring, replies and acceptance (Chinese)
- Local workers: [Codex](../guides/codex.md) · [Claude Code](../guides/claude.md) · [OpenCode](../guides/opencode.md) · [Antigravity](../guides/agy.md) (Chinese)
- [Remote SSH guide](../guides/remote.md)
- Scenes: [plan](../scenes/plan.md) · [consult](../scenes/consult.md) · [work](../scenes/work.md) · [review](../scenes/review.md) · [research](../scenes/research.md) (Chinese)
