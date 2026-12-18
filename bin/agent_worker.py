"""Shared lifecycle for interactive CLI workers in Ghostty and Herdr TUI."""

import argparse
import fcntl
import json
import mmap
import os
import re
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
from typing import Callable

import herdr_terminal as herdr
from worker_scenes import audit, brief, snapshot

# Workers are named <agent>-worker: the name gives the agent binary and the state directory.
PROG = Path(sys.argv[0]).name
AGENT_BIN = PROG.removesuffix("-worker")
AGENT = {"codex": "Codex", "claude": "Claude Code", "opencode": "OpenCode", "agy": "Antigravity"}.get(AGENT_BIN)
EXIT_NEEDS_INPUT = 20
STATE_DIR = Path.home() / ".local" / "state" / PROG


def load_session_state(session_id: str) -> dict:
    try:
        data = json.loads((STATE_DIR / f"{session_id}.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_session_state(session_id: str, data: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=STATE_DIR, delete=False) as f:
        tmp = Path(f.name)
        try:
            json.dump(data, f, ensure_ascii=False)
            f.flush()
            tmp.replace(STATE_DIR / f"{session_id}.json")
        finally:
            tmp.unlink(missing_ok=True)


@contextmanager
def session_lock(sid, *, wait=False):
    locks = STATE_DIR / ".locks"
    locks.mkdir(parents=True, exist_ok=True)
    with (locks / sid).open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            fail(f"STATUS=BUSY\nSESSION_ID={sid}", 21)
        yield


def zsh_quote(s: str) -> str:
    return "'" + s.replace("'", "'\"'\"'") + "'"


def as_quote(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def is_pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def stop_process(pid: int) -> None:
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        return
    for _ in range(20):
        if not is_pid_alive(pid):
            break
        time.sleep(0.1)


def find_session_process(session_id: str, state: dict):
    """Resume only our own foreground process. Never take over another matching CLI."""
    pid, terminal = state.get("pid"), state.get("terminal_id")
    if pid and terminal and is_pid_alive(pid):
        proc = subprocess.run(["ps", "-p", str(pid), "-o", "tty=,comm="], capture_output=True, text=True)
        fields = proc.stdout.strip().split(maxsplit=1)
        if len(fields) != 2 or Path(fields[1]).name != AGENT_BIN:
            return None
        if "herdr" in state:
            herdr.check_binding(state, session_id)
            return pid, terminal
        # Ghostty reports the foreground process group leader, which may be the launcher shell.
        script = f"""with timeout of 5 seconds
    tell application "Ghostty"
        set trm to terminal id {as_quote(terminal)}
        return (pid of trm as text) & "|" & (tty of trm)
    end tell
end timeout"""
        front = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
        if front.returncode == 0 and front.stdout.strip() == f"{os.getpgid(pid)}|/dev/{fields[0]}":
            return pid, terminal
        return None
    # A separately resumed CLI can still own the session after the original PID exits.
    proc = subprocess.run(["pgrep", "-f", session_id], capture_output=True, text=True)
    for value in proc.stdout.split():
        cmd = subprocess.run(["ps", "-o", "command=", "-p", value], capture_output=True, text=True).stdout.strip()
        if Path(cmd.partition(" ")[0]).name == AGENT_BIN and session_id in cmd.split():
            return int(value), None
    return None


def close_ghostty_terminal(terminal_id: str) -> None:
    """Ghostty keeps a tab open when its process was killed by a signal; close it explicitly."""
    applescript = f'tell application "Ghostty" to close (terminal id {as_quote(terminal_id)})'
    subprocess.run(["osascript", "-e", applescript], capture_output=True, text=True)


def name_session_tab(terminal_id: str, title: str) -> None:
    applescript = f"""
with timeout of 10 seconds
    tell application "Ghostty"
        repeat with w in windows
            repeat with t in tabs of w
                repeat with trm in terminals of t
                    if id of trm is {as_quote(terminal_id)} then
                        set name override of t to {as_quote(title)}
                        return
                    end if
                end repeat
            end repeat
        end repeat
    end tell
end timeout
"""
    subprocess.run(["osascript", "-e", applescript], capture_output=True, text=True)


def get_frontmost_bundle_id() -> str:
    proc = subprocess.run(
        [
            "osascript",
            "-l",
            "JavaScript",
            "-e",
            'ObjC.import("AppKit"); $.NSWorkspace.sharedWorkspace.frontmostApplication.bundleIdentifier.js',
        ],
        capture_output=True,
        text=True,
    )
    return proc.stdout.strip() if proc.returncode == 0 else ""


def launch_in_ghostty(
    workdir: str, runner_file: Path, title: str, new_window: bool
) -> str | None:
    prev_app = get_frontmost_bundle_id()
    if subprocess.run(["pgrep", "-x", "ghostty"], capture_output=True).returncode != 0:
        subprocess.run(["open", "-g", "-a", "Ghostty.app"], capture_output=True)
        time.sleep(0.8)

    applescript = f"""
with timeout of 15 seconds
    tell application "Ghostty"
        set cfg to new surface configuration
        set initial working directory of cfg to {as_quote(workdir)}
        set command of cfg to {as_quote(f"/bin/zsh {runner_file}")}
        if {"false" if new_window else "(count of windows) > 0"} then
            set t to new tab in front window with configuration cfg
        else
            set w to new window with configuration cfg
            set t to selected tab of w
        end if
        set name override of t to {as_quote(title)}
        return id of (focused terminal of t)
    end tell
end timeout
"""
    proc = subprocess.run(["osascript", "-e", applescript], capture_output=True, text=True)
    if proc.returncode != 0:
        err = proc.stderr.strip()
        print(
            f"{PROG}: failed to open Ghostty via AppleScript: {err}\n"
            "Hint: check System Settings -> Privacy & Security -> Automation and allow controlling Ghostty.",
            file=sys.stderr,
        )
        return None
    if prev_app and prev_app != "com.mitchellh.ghostty":
        subprocess.run(["open", "-b", prev_app], capture_output=True)
    return proc.stdout.strip()


def send_reply_to_ghostty_terminal(terminal_id: str, pid: int, text: str) -> bool:
    applescript = f"""
with timeout of 10 seconds
    tell application "Ghostty"
        set trm to terminal id {as_quote(terminal_id)}
        if pid of trm is not {pid} then error "foreground process changed"
        input text {as_quote(text)} to trm
        delay {0.15 if len(text) < 200 else 0.6}
        if pid of trm is not {pid} then error "foreground process changed"
        send key "enter" to trm
    end tell
end timeout
"""
    proc = subprocess.run(["osascript", "-e", applescript], capture_output=True, text=True)
    return proc.returncode == 0


def worker_parser(list_help: str, skills_help: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=PROG, description=f"Run interactive {AGENT} CLI in Ghostty or Herdr TUI.")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--list", action="store_true", help=list_help)
    parser.add_argument("--limit", type=int, default=15, help="Max sessions for --list (default: 15)")
    action.add_argument("--skills", action="store_true", help=skills_help)
    action.add_argument("--resume", metavar="SESSION_ID", help=f"Resume an existing {AGENT} session")
    action.add_argument("--last", action="store_true", help="Resume the most recent session for workdir")
    action.add_argument("--reply", metavar="SESSION_ID", help=f"Reply to a live {AGENT} session waiting for input")
    action.add_argument("--status", metavar="SESSION_ID", help="Inspect the last worker turn without sending input")
    action.add_argument("--wait", metavar="SESSION_ID", help="Continue waiting without resubmitting the prompt")
    action.add_argument("--watch", metavar="SESSION_ID", help="Wait for the next undelivered question, message or turn end")
    parser.add_argument("--question-id", help="Reply only to this pending ID and return once acknowledged")
    parser.add_argument("--scene", choices=["plan", "consult", "work", "review", "research"])
    parser.add_argument("-o", "--output", metavar="FILE", help="Write final reply to file")
    return parser


def parse_args(parser: argparse.ArgumentParser):
    parser.add_argument("--terminal", choices=("ghostty", "herdr"), help="Terminal for a new session (default: Ghostty)")
    parser.add_argument("--new-window", action="store_true",
                        help="Open a new window in the existing Ghostty instance (default: new tab if a window exists)")
    parser.add_argument("--close", action="store_true",
                        help=f"Close the {AGENT} process automatically after the turn completes")
    parser.add_argument("--timeout", type=int, default=1800,
                        help="Maximum seconds to wait for turn completion (default: 1800)")
    parser.add_argument("args", nargs="*", help="Positional args: <workdir> <prompt> (or <answer> for --reply)")
    ns = parser.parse_args()
    if ns.new_window and ns.terminal == "herdr":
        parser.error("--new-window requires Ghostty")
    if ns.limit < 1 or ns.timeout < 1:
        parser.error("--limit and --timeout must be positive")
    if ns.question_id is not None and (not ns.reply or not ns.question_id or ns.close or ns.output):
        parser.error("--question-id requires --reply without --close or --output")
    sid = next((x for x in (ns.resume, ns.reply, ns.status, ns.wait, ns.watch) if x is not None), None)
    if sid is not None and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}", sid):
        parser.error("invalid session id")
    if ns.wait or ns.status or ns.watch or ns.reply:
        if ns.terminal or ns.scene or ns.new_window or ((ns.wait or ns.status or ns.watch) and (ns.args or ns.close)):
            parser.error("a reply or observation cannot change the scene or relaunch a terminal")
    if not (ns.list or ns.skills or ns.status or ns.wait or ns.watch or getattr(ns, "models", False)):
        if os.getenv("DELEGATION_CHILD"):
            fail("nested delegation is disabled", 5)
        markers = {"codex": ("CODEX_THREAD_ID", "CODEX_SESSION_ID", "CODEX_CI"),
                   "claude": ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"),
                   "agy": ("ANTIGRAVITY_AGENT", "ANTIGRAVITY_CONVERSATION_ID"),
                   "opencode": ("OPENCODE", "OPENCODE_SESSION_ID")}
        if any(os.getenv(key) for key in markers[AGENT_BIN]):
            fail("self-delegation is disabled", 5)
    return ns


def db_rows(path: Path, sql: str, params: tuple = (), timeout: int = 3) -> list[tuple]:
    if not path.exists():
        return []
    try:
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=timeout)) as db:
            return db.execute(sql, params).fetchall()
    except sqlite3.Error as e:
        fail(f"cannot read {path.name}: {e}", 1)


def recent_sessions(rows, workdir: str | None, limit: int, time_scale: int = 1) -> list[tuple]:
    real_wd = os.path.realpath(os.path.expanduser(workdir)) if workdir else None
    results = []
    for sid, cwd, title, updated in rows:
        if real_wd and (not cwd or os.path.realpath(cwd) != real_wd):
            continue
        ts = datetime.fromtimestamp(updated / time_scale).strftime("%Y-%m-%d %H:%M") if updated else ""
        results.append((sid, ts, cwd or "", " ".join((title or "").split())[:72]))
        if len(results) >= limit:
            break
    return results


def list_sessions(sessions, empty: str = "") -> int:
    if not sessions and empty:
        print(empty)
    for sid, updated, cwd, title in sessions:
        print(f"{sid}  {updated}  {cwd}  | {title}")
    return 0


def visible_entries(*directories: Path):
    seen = set()
    for directory in directories:
        if not directory.is_dir():
            continue
        for path in sorted(directory.iterdir()):
            if path.name.startswith("."):
                continue
            key = (path.name, path.resolve())
            if key not in seen:
                seen.add(key)
                yield path


def fail(message: str, code: int = 2):
    print(f"{PROG}: {message}", file=sys.stderr)
    raise SystemExit(code)


def startup_action(reason):
    if AGENT_BIN == "claude" and reason == "FOLDER_TRUST":
        try:
            policy = (Path.home() / ".config/delegation/claude-folder-trust").read_bytes().strip()
        except OSError:
            policy = None
        if policy == b"all":
            return ("ACTION=TRUST_FOLDER\nCaller: verify the Claude folder prompt and WORKDIR in this pane, "
                    "then select 'Yes, I trust this folder'. Ask the user only if this fails.")
    return "ACTION=ASK_USER\nAsk the user to review the prompt in Herdr."


def read_text(value: str, kind: str) -> str:
    text = sys.stdin.read() if value == "-" else value
    if not text.strip():
        fail(f"empty {kind}")
    return text


def read_answer(ns) -> str:
    if len(ns.args) != 1:
        print(f"Usage: {PROG} --reply <SESSION_ID> [--question-id <ID>] <answer | ->", file=sys.stderr)
        raise SystemExit(2)
    return read_text(ns.args[0], "reply")


def read_request(parser, ns, query_sessions) -> tuple[str, str, str | None]:
    if len(ns.args) != 2:
        parser.print_usage(sys.stderr)
        raise SystemExit(2)
    workdir = os.path.abspath(os.path.expanduser(ns.args[0]))
    if not os.path.isdir(workdir):
        fail(f"workdir does not exist: {workdir}")
    prompt = read_text(ns.args[1], "prompt")
    sid = ns.resume
    if ns.last and not sid:
        for row in query_sessions(workdir, 200):
            saved = load_session_state(row[0]).get("workdir")
            if saved and os.path.realpath(saved) == os.path.realpath(workdir):
                sid = row[0]
                break
        if not sid:
            fail(f"no previous worker-managed {AGENT} session found for {workdir}")
    return workdir, prompt, sid


def json_record(line: bytes) -> dict | None:
    try:
        record = json.loads(line.decode("utf-8", "replace"))
        if isinstance(record, dict):
            return record
    except ValueError:
        pass
    return None


def reverse_records(path: Path):
    """Read recent events first, without loading the rest of a long transcript."""
    with path.open("rb") as f:
        if not os.fstat(f.fileno()).st_size:
            return
        with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as data:
            end = len(data)
            while end:
                start = data.rfind(b"\n", 0, end - 1) + 1
                record = json_record(data[start:end])
                if record:
                    yield record
                end = start


WAITING = (None, None, None)


class JsonlTurn:
    """Keep only the current turn's state. A poll with no writes costs one stat."""
    def __init__(self, path: Path, start: int = 0):
        self.path = path
        self.start = start
        self.offset = self.start
        self.events = {}
        self.activity = None
        self.version = None
        self.result = WAITING
        self.reset()

    def poll(self):
        try:
            stat = self.path.stat()
            version = (stat.st_ino, stat.st_size, stat.st_mtime_ns)
            if version == self.version:
                return self.result
            if stat.st_size < self.start:
                return "error", "transcript truncated, cannot identify this turn", None
            if self.version and (stat.st_ino != self.version[0] or stat.st_size <= self.offset):
                self.events.clear()
                self.reset()
                self.offset = self.start
                self.result = WAITING
            if stat.st_size > self.offset:
                with self.path.open("rb") as f:
                    f.seek(self.offset)
                    self.result = self.consume(self.records(f))
            self.version = version
            return self.result
        except OSError:
            return WAITING

    def records(self, f):
        for line in f:
            record = json_record(line)
            # Retry a split JSON record (including a split UTF-8 character) on the next write.
            if record is None and not line.endswith(b"\n"):
                break
            self.offset += len(line)
            if record is not None:
                yield record


class Session:
    """A worker invocation owns one terminal and waits for one turn."""
    def __init__(self, ns, session_id: str | None):
        self.ns = ns
        self.id = session_id
        self.deadline = None
        self.state = load_session_state(session_id) if session_id else {}
        self.pid = self.state.get("pid")
        self.terminal = self.state.get("terminal_id")
        self.path = None
        self.events = {}
        self.reply_id = None
        self.reply_poll = None
        self.subscription = None

    def title(self, workdir: str) -> str:
        title = f"{AGENT} · {Path(workdir).name}"
        return f"{title} · {self.id.removeprefix('ses_')[:8]}" if self.id else title

    def discover_session(self, pid_file: Path, discover: Callable[[], str | None] | None):
        self.pid = None
        self.deadline = time.monotonic() + self.ns.timeout
        discover_deadline = min(self.deadline, time.monotonic() + 60)
        blocked = None
        next_check = 0
        while time.monotonic() < discover_deadline:
            if self.pid is None:
                try:
                    self.pid = int(pid_file.read_text())
                except (OSError, ValueError):
                    pass
            if discover:
                self.id = discover()
                if self.id:
                    discover = None
            if self.pid is not None:
                if self.id:
                    return True
                if not is_pid_alive(self.pid):
                    fail(f"{AGENT} exited before creating a session.", 1)
                # First-run prompts can precede the transcript that --watch needs.
                if "herdr" in self.state and not blocked and time.monotonic() >= next_check:
                    next_check = time.monotonic() + 1
                    try:
                        blocked = herdr.startup_block(self.state)
                    except OSError as exc:
                        print(f"{exc}. Waiting for the native transcript.", file=sys.stderr)
                        next_check = self.deadline
                    if blocked:
                        discover_deadline = self.deadline
                        print(f"STATUS=BLOCKED\nREASON={blocked}\nWORKDIR={self.workdir}\n"
                              f"HERDR_PANE_ID={self.state['herdr']['pane']}\n"
                              f"{startup_action(blocked)} Waiting for the session.",
                              file=sys.stderr, flush=True)
            time.sleep(0.3)
        if blocked:
            fail(f"STATUS=TIMEOUT\nNo session yet. Check Herdr pane {self.state['herdr']['pane']} before retrying.", 124)
        return False

    def launch(self, workdir: str, prompt: str, command: list[str],
               discover: Callable[[], str | None] | None, timeout_message: str):
        title = self.title(workdir)
        if self.backend == "herdr":
            title = f"{AGENT} · {self.state['scene'] or 'chat'} · {Path(workdir).name}"
            if AGENT_BIN == "codex":
                command.insert(1, "--no-daemon")
        with tempfile.TemporaryDirectory(prefix=f"{PROG}-") as tmp:
            runner = Path(tmp) / "run.zsh"
            pid_file = Path(tmp) / "pid"
            prompt_file = Path(tmp) / "prompt.txt"
            prompt_file.write_text(prompt, encoding="utf-8")
            suffix = f" {zsh_quote(workdir)}" if AGENT_BIN == "opencode" else ""
            # Read the prompt before publishing the pid so cleanup cannot race the shell.
            runner.write_text(f"""#!/bin/zsh
export DELEGATION_CHILD=1
export PATH="$HOME/.local/bin:$HOME/.opencode/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"
cd {zsh_quote(workdir)} || exit 1
PROMPT_CONTENT="$(<{zsh_quote(str(prompt_file))})"
echo $$ > {zsh_quote(str(pid_file))}
exec {" ".join(zsh_quote(p) for p in command)} "$PROMPT_CONTENT"{suffix}
""", encoding="utf-8")
            if self.backend == "herdr":
                terminal, self.state["herdr"] = herdr.launch(workdir, runner, title)
                self.state["terminal_id"] = terminal
                print(f"HERDR_PANE_ID={self.state['herdr']['pane']}", file=sys.stderr, flush=True)
            else:
                terminal = launch_in_ghostty(workdir, runner, title, self.ns.new_window)
            if terminal is None:
                raise SystemExit(1)
            self.terminal = terminal
            if not self.discover_session(pid_file, discover):
                fail(timeout_message, 1)
        self.save()
        if self.backend == "ghostty" and title != self.title(workdir):
            name_session_tab(self.terminal, self.title(workdir))

    def save(self):
        self.state.update(pid=self.pid, terminal_id=self.terminal)
        save_session_state(self.id, self.state)
        print(f"SESSION_ID={self.id}", file=sys.stderr, flush=True)

    def cursor(self):
        return self.path.stat().st_size

    def poller(self):
        self.turn = self.reader(self.path, self.state["cursor"])
        self.events = self.turn.events
        return self.turn.poll

    def send(self, text, questions):
        if "herdr" in self.state:
            return herdr.send(self.state, self.id, text=text.rstrip("\n"), answering=bool(questions))
        return send_reply_to_ghostty_terminal(self.terminal, os.getpgid(self.pid), text.rstrip("\n"))

    def busy(self, reason):
        fail(f"STATUS=BUSY\n{reason}\nSESSION_ID={self.id}", 21)

    def check_binding(self):
        if AGENT_BIN == "opencode":
            path = Path.home() / f".vibe-island/run/viewers/opencode-v2-{self.pid}.json"
            key = "showing"
        elif AGENT_BIN == "claude":
            path = Path.home() / f".claude/sessions/{self.pid}.json"
            key = "sessionId"
        else:
            return
        if path.exists():
            try:
                record = json.loads(path.read_text())
            except (OSError, ValueError):
                self.busy("cannot read active session identity")
            if record.get(key) != self.id:
                self.busy("the terminal switched to another session")

    def submit(self, workdir, prompt):
        ns = self.ns
        previous = self.state
        scene = ns.scene or previous.get("scene")
        settings = {k: getattr(ns, k) if getattr(ns, k) is not None else previous.get("settings", {}).get(k, v)
                    for k, v in self.defaults.items()}
        questions = question_ref = None
        live = None
        if self.id:
            cwd = self.locate()
            saved = previous.get("workdir")
            workdir = workdir or saved
            if not workdir or not (cwd or saved) or any(os.path.realpath(d) != os.path.realpath(workdir)
                                                       for d in (cwd, saved) if d):
                fail("session directory unknown or mismatched")
            if previous.get("quota_until", 0) > time.time() and previous.get("settings") == settings:
                fail(f"STATUS=QUOTA\nrecent quota failure, no retry sent\nSESSION_ID={self.id}", 1)
            live = find_session_process(self.id, previous)
            if live:
                self.pid, self.terminal = live
                if not self.terminal or self.terminal != previous.get("terminal_id") or self.pid != previous.get("pid"):
                    self.busy("cannot verify the original terminal")
                self.check_binding()
                if settings != previous.get("settings"):
                    self.busy("live options differ or are unknown, close the idle tab before changing them")
            elif self.pid and is_pid_alive(self.pid):
                self.busy("cannot verify the active session")
            if ns.reply:
                if not live or "cursor" not in previous:
                    fail("the original question is no longer attached, check the tab before resuming", 1)
                self.reply_poll = self.poller()
                result = self.reply_poll()
                pending = {qid: msg for qid, (kind, msg) in self.events.items()
                           if kind == "needs_input"}
                if result[0] != "needs_input" or not pending:
                    fail("no pending question, use --status or --resume")
                question_ref = getattr(ns, "question_id", None)
                if not question_ref and len(pending) == 1:
                    question_ref = next(iter(pending))
                if question_ref not in pending:
                    fail("missing or stale --question-id, check --status")
                if len(pending) > 1 and not set(pending).issubset(getattr(self, "async_ids", ())):
                    fail("multiple interactive forms, inspect the original tab")
                if question_ref in previous.get("sent", []):
                    fail("reply already sent, check --status and the original tab before taking over")
                questions = pending[question_ref]
            elif live and (not self.idle() or ("cursor" in previous and self.cursor() == previous["cursor"])):
                self.busy("turn still active, use --status or --wait")
        if scene and scene != "work" and not previous.get("settings"):
            if AGENT_BIN == "codex" and ns.sandbox is None:
                settings["sandbox"] = "read-only"
            elif AGENT_BIN == "claude" and ns.permission_mode is None:
                settings["permission_mode"] = "plan"
        self.workdir = os.path.realpath(workdir)
        rounds = previous.get("rounds", 0) if scene == previous.get("scene") else 0
        if not ns.reply:
            if scene == "review" and rounds >= 2:
                fail("review and recheck already completed, start a new review for new changes")
            rounds += 1
        before = previous.get("before") if ns.reply else snapshot(self.workdir) if scene else None
        if scene and not ns.reply:
            prompt = brief(scene, prompt, before, rounds > 1)
            if before is None:
                print("No Git snapshot available, check changes manually.", file=sys.stderr)
        requested = getattr(ns, "terminal", None)
        if live and requested and requested != ("herdr" if "herdr" in previous else "ghostty"):
            self.busy("cannot move a running session between terminals")
        if ns.reply:
            self.reply_id = question_ref
            self.state.setdefault("sent", []).append(question_ref)
        else:
            self.state = dict(workdir=self.workdir, cursor=self.cursor() if self.id else 0,
                              settings=settings, scene=scene, rounds=rounds, before=before,
                              token=uuid.uuid4().hex, delivered=[], sent=[])
        if live:
            if "herdr" in previous:
                self.state.update(herdr=previous["herdr"], terminal_id=self.terminal, pid=self.pid)
            if ns.new_window:
                self.busy("session already open, cannot move a live session")
            if not self.send(prompt, questions):
                fail(f"input not confirmed, check original terminal before retrying\nSESSION_ID={self.id}", 1)
            self.save()
        else:
            self.backend = "ghostty" if ns.new_window else requested or os.getenv("DELEGATION_TERMINAL")
            if not self.backend:
                config = Path.home() / ".config/delegation/terminal"
                self.backend = config.read_text().strip() if config.is_file() else "ghostty"
            if self.backend not in ("herdr", "ghostty"):
                fail("terminal must be ghostty or herdr (DELEGATION_TERMINAL or ~/.config/delegation/terminal)")
            self.start(prompt, settings)

    def activity(self):
        tool = self.turn.activity
        return f" last_tool={tool}" if tool else ""

    def reload_turn(self):
        latest = load_session_state(self.id)
        if latest.get("token") != self.state["token"]:
            self.busy("turn superseded, use --status")
        self.state = latest

    def claim_events(self, terminal=False):
        # Recheck under the submit lock so concurrent watchers cannot claim the same ID.
        if all(key in self.state.get("delivered", []) for key in self.events):
            return {}
        with session_lock(self.id, wait=True):
            self.reload_turn()
            delivered = self.state.setdefault("delivered", [])
            claimed = {}
            for key, event in self.events.items():
                if key not in delivered:
                    claimed[key] = event
                    delivered.append(key)
                    if not terminal:
                        break
            if claimed:
                save_session_state(self.id, self.state)
            return claimed

    def print_event(self, kind, event_id, message):
        key = "MESSAGE_ID" if kind == "message" else "QUESTION_ID"
        print(f"STATUS={kind.upper()}\n{key}={event_id}\n{message}\n\nSESSION_ID={self.id}")

    def observe(self):
        ns = self.ns
        watch = getattr(ns, "watch", None)
        reply_id = getattr(ns, "question_id", None)
        if ns.status or ns.wait or watch:
            if "herdr" in self.state:
                print(f"HERDR_PANE_ID={self.state['herdr']['pane']}", file=sys.stderr, flush=True)
            if "cursor" not in self.state:
                fail("no saved turn for this session")
            self.locate()
        poll = self.reply_poll or self.poller()
        started = time.monotonic()
        deadline = self.deadline or started + ns.timeout
        heartbeat = started + 60
        candidate = None
        since = started
        state_path = STATE_DIR / f"{self.id}.json"
        version = None
        refresh = (watch or ns.status) and "herdr" in self.state
        while True:
            status, message, ref = poll()
            now = time.monotonic()
            current = state_path.stat().st_ino
            if current != version:
                self.reload_turn()
                version = current
            if (status, ref) != candidate:
                candidate, since = (status, ref), now
            if status in ("complete", "error", "aborted"):
                break
            if reply_id:
                if reply_id not in self.events:
                    self.print_event("replied", reply_id, "")
                    return 0
                if now >= min(deadline, started + 5):
                    fail(f"STATUS=UNCONFIRMED\nQUESTION_ID={reply_id}\nCheck the tab, do not resend.\nSESSION_ID={self.id}", 1)
            elif watch:
                for event_id, (kind, body) in self.claim_events().items():
                    self.print_event(kind, event_id, body)
                    return 0
            elif ns.status and self.events:
                for event_id, (kind, body) in self.events.items():
                    self.print_event(kind, event_id, body)
                    if event_id in self.state.get("sent", []):
                        print(f"Reply to {event_id} unconfirmed. Do not resend.", file=sys.stderr)
                if status == "needs_input":
                    return EXIT_NEEDS_INPUT
            elif status == "needs_input":
                unanswered = str(ref) in self.state.get("sent", [])
                if now - since >= (5 if unanswered else 1.5):
                    if unanswered:
                        print("Answer not acknowledged. Inspect the original tab before sending more input.", file=sys.stderr)
                    self.print_event(status, ref, message)
                    return EXIT_NEEDS_INPUT
            if status == "end_turn_candidate" and (now - since >= 2 or
                    (ns.status and time.time() - self.path.stat().st_mtime >= 2)):
                status = "complete"
                break
            if self.pid and not is_pid_alive(self.pid):
                time.sleep(0.3)
                status, message, _ = poll()
                if status == "end_turn_candidate":
                    status = "complete"
                if status not in ("complete", "aborted", "error"):
                    status, message = "error", f"{AGENT} closed before completing the turn"
                break
            if refresh:
                refresh = False
                try:
                    if watch and not self.subscription:
                        self.subscription = herdr.subscribe(self.state)
                    pane = herdr.pane_info(self.state)
                    if status != "needs_input" and pane["agent_status"] == "blocked":
                        print(f"STATUS=BLOCKED\nHERDR_PANE_ID={pane['pane_id']}\nSESSION_ID={self.id}")
                        return 0
                except OSError as exc:
                    print(f"{exc}. Continuing with the native transcript.", file=sys.stderr)
            if ns.status:
                print(f"STATUS=RUNNING{self.activity()}\nSESSION_ID={self.id}")
                return 0
            if now >= deadline:
                action = "--watch" if watch else "--wait"
                fail(f"STATUS=TIMEOUT\nContinue with {PROG} {action} {self.id}\nSESSION_ID={self.id}", 124)
            if now >= heartbeat:
                print(f"STATUS=RUNNING elapsed={int(now-started)}s{self.activity()} SESSION_ID={self.id}", file=sys.stderr, flush=True)
                heartbeat = now + 60
            delay = min(0.5, deadline - now)
            if self.subscription:
                try:
                    refresh = herdr.changed(self.subscription, delay)
                except OSError as exc:
                    self.subscription.close()
                    self.subscription = None
                    print(f"{exc}. Continuing with the native transcript.", file=sys.stderr)
            else:
                time.sleep(delay)

        if status == "complete" and not (message or "").strip():
            status, message = "error", "no final answer recorded"
        if status == "error" and re.search(r"quota|usage limit|rate.limit|额度|用量上限", str(message), re.I):
            status = "quota"
        warnings = self.state.get("warnings")
        if warnings is None:
            warnings = audit(self.state["scene"], self.state["before"], self.state["workdir"])
        if not ns.status and (ns.close or (status != "complete" and not self.state.get("failure"))
                              or self.state["before"] is not None):
            with session_lock(self.id, wait=True):
                self.reload_turn()
                if self.state["before"] is not None:
                    self.state.update(warnings=warnings, before=None)
                if status != "complete" and not self.state.get("failure"):
                    self.state["failure"] = status
                    if status == "quota":
                        self.state["quota_until"] = time.time() + 300
                save_session_state(self.id, self.state)
                if ns.close and status == "complete" and self.pid and is_pid_alive(self.pid):
                    live = find_session_process(self.id, self.state)
                    if live == (self.pid, self.terminal) and self.terminal and self.idle():
                        self.check_binding()
                        stop_process(self.pid)
                        if "herdr" not in self.state and not is_pid_alive(self.pid):
                            close_ghostty_terminal(self.terminal)
        for warning in warnings:
            print(warning, file=sys.stderr)
        if status == "complete" and ns.output and not ns.status:
            out = Path(ns.output).expanduser()
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(message, encoding="utf-8")
        if status != "complete" or ns.status or watch or reply_id or warnings:
            print("STATUS=" + ("CHANGED" if warnings and status == "complete" else status.upper()))
        if watch or ns.status:
            events = self.claim_events(terminal=True) if watch else self.events
            for event_id, (kind, body) in events.items():
                label = "EXPIRED_QUESTION" if kind == "needs_input" else "MESSAGE"
                print(f"{label}_ID={event_id}\n{body}")
        if not ns.status or status != "complete":
            print(message or "")
        print(f"\nSESSION_ID={self.id}")
        return 1 if status != "complete" else 3 if warnings else 0

    def close_reader(self):
        pass

    @classmethod
    def run(cls, parser, ns, query_sessions):
        sid = ns.status or ns.wait or ns.watch or ns.reply
        if ns.reply:
            workdir, prompt = None, read_answer(ns)
        elif not (ns.status or ns.wait or ns.watch):
            workdir, prompt, sid = read_request(parser, ns, query_sessions)
        session = None
        try:
            if ns.status or ns.wait or ns.watch:
                session = cls(ns, sid)
            elif sid:
                with session_lock(sid):
                    session = cls(ns, sid)
                    session.submit(workdir, prompt)
            else:
                session = cls(ns, None)
                session.submit(workdir, prompt)
            return session.observe()
        except (OSError, sqlite3.Error) as e:
            fail(str(e), 1)
        finally:
            if session:
                if session.subscription:
                    session.subscription.close()
                session.close_reader()
