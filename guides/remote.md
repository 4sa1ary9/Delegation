# Calling Agents on Remote SSH Hosts

State the target agent's role in the task and review `git diff` on the remote host.

## Hosts with the workers

The host runs the same workers in its own Herdr. Follow SKILL.md from 本机调用 on and put `ssh` in front, with a workdir on the host. For example, in the background:

```text
ssh -o BatchMode=yes <host> '~/.local/bin/<agent>-worker --scene work <remote workdir> -' > reply.md <<'EOF'
task
EOF
ssh -n -o BatchMode=yes <host> '~/.local/bin/<agent>-worker --watch <SESSION_ID>' > reply.md
```

- Redirect stdout locally as above. `-o` would write the reply on the host. `SESSION_ID` and progress arrive on stderr.
- Worker exit codes pass through. 255 means the SSH connection dropped while the agent keeps running, so run `--watch <SESSION_ID>` again instead of resending the task.
- The worker starts a headless Herdr server when none is running. The user can watch or take over with `herdr --remote <host>`.

## Hosts without the workers

- OpenCode: `ssh -n -o BatchMode=yes <host> 'export PATH="$HOME/.opencode/bin:$PATH"; cd <workdir> && timeout <sec> opencode run --auto [--title "<t>" | -s <session_id>] "<prompt>" </dev/null'`. `ssh -n` plus `</dev/null` keeps it from hanging on piped stdin. `opencode session list` finds sessions to continue.
- Codex: `ssh -n -o BatchMode=yes <host> 'cd <workdir> && timeout <sec> codex exec [-s workspace-write] "<prompt>" </dev/null'`. Continue with `codex exec resume <session_id> "<prompt>" </dev/null`.

## Background jobs

Have the agent launch long-running remote jobs with `nohup ... </dev/null >> <log> 2>&1 &` so detached processes don't hold the SSH or tool pipes open.
