# Calling Agents on Remote SSH Hosts

## Remote OpenCode

- Run it non-interactively with closed stdin and an explicit `PATH`: `ssh -n -o BatchMode=yes <host> 'export PATH="$HOME/.opencode/bin:$PATH"; cd <workdir> && timeout <sec> opencode run --auto [--title "<t>" | -s <session_id>] "<prompt>" </dev/null'` (`ssh -n` plus `</dev/null` keeps `opencode run` from hanging on piped stdin).
- Find sessions to continue with `opencode session list`, then pass `-s <session_id>`.

## Remote Codex

- On a remote host where `~/.local/bin/codex-worker` is installed with `tmux`, prefer it over bare `codex exec`: sessions stay interactive, show up in `codex resume`, and can be watched live with `ssh -t <host> "tmux attach -t <TMUX_SESSION>"`.
  - Start: `ssh -o BatchMode=yes <host> '$HOME/.local/bin/codex-worker <workdir> -' <<'EOF' ... EOF` (or an inline prompt with `ssh -n ... </dev/null`).
  - Continue, inspect or reply: `--resume <SESSION_ID> <workdir> "<prompt>"`, `--last <workdir> "<prompt>"`, `--list [workdir]`, `--skills`, `--reply <SESSION_ID> "<answer>"` (on `STATUS=NEEDS_INPUT`), plus `--full`, `--readonly` and `--close`.
- On hosts without `codex-worker`, run `ssh -n -o BatchMode=yes <host> 'cd <workdir> && timeout <sec> codex exec [-s workspace-write] "<prompt>" </dev/null'`; continue with `codex exec resume <session_id> "<prompt>" </dev/null`.
- Invoke Codex skills as `$name`. Review `git diff` on the remote host.

## Background Jobs Over SSH

- For long-running remote jobs, have the agent launch them with `nohup ... </dev/null >> <log> 2>&1 &` so detached processes don't hold the SSH or tool pipes open.
