"""Shared lifecycle for interactive CLI workers in Herdr TUI."""

import argparse
import fcntl
import json
import mmap
import os
import re
import shlex
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid
from contextlib import closing, contextmanager
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Callable

import herdr_terminal as herdr
from worker_scenes import audit, brief, snapshot

# Workers are named <agent>-worker: the name gives the agent binary and the state directory.
PROG = Path(sys.argv[0]).name
AGENT_BIN = PROG.removesuffix("-worker")
AGENTS = {"codex": "Codex", "claude": "Claude Code", "opencode": "OpenCode", "agy": "Antigravity"}
AGENT = AGENTS.get(AGENT_BIN)
EXIT_NEEDS_INPUT = 20
STATE_DIR = Path.home() / ".local" / "state" / PROG
# Commands sent over SSH skip the interactive shell setup that adds these.
os.environ["PATH"] = f"{os.getenv('PATH', os.defpath)}:{Path.home()}/.local/bin:{Path.home()}/.opencode/bin"


def load_session_state(session_id: str, directory=None) -> dict:
    path = (directory or STATE_DIR) / f"{session_id}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def list_task(task, workdir, limit):
    root = os.path.realpath(os.path.expanduser(workdir)) if workdir else None
    rows = []
    for agent in AGENTS:
        directory = STATE_DIR.parent / f"{agent}-worker"
        for path in directory.glob("*.json"):
            if path.is_symlink() or not path.is_file():
                continue
            state = load_session_state(path.stem, directory)
            cwd = state.get("workdir")
            if state.get("task") != task or not cwd or (root and cwd != root):
                continue
            scene = state.get("scene") or "chat"
            target = f"  target={state['target']!r}" if state.get("target") else ""
            rows.append((path.stat().st_mtime_ns, f"{agent}-worker  {path.stem}  {scene}  {cwd!r}{target}"))
    if not rows:
        print(f"No worker sessions found for task {task}.")
    for _, line in sorted(rows, reverse=True)[:limit]:
        print(line)
    if len(rows) > limit:
        print(f"Showing {limit} of {len(rows)} sessions. Increase --limit to see more.", file=sys.stderr)


def write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(text)
            f.flush()
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def save_session_state(session_id: str, data: dict) -> None:
    write_atomic(STATE_DIR / f"{session_id}.json", json.dumps(data, ensure_ascii=False))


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
    except ProcessLookupError:
        return
    for _ in range(20):
        if not is_pid_alive(pid):
            return
        time.sleep(0.1)
    if is_pid_alive(pid):
        print(f"{AGENT} is still running after SIGTERM (pid {pid}).", file=sys.stderr)


def bound_pane(session_id, state):
    pid = state["pid"]
    if pid <= 1 or "herdr" not in state:
        return None
    comm, args = (subprocess.run(["ps", "-p", str(pid), "-o", field], capture_output=True, text=True).stdout.strip()
                  for field in ("comm=", "args="))
    # An npm install runs as `node /path/to/codex ...`.
    script = args.split()[1:2] if Path(args.partition(" ")[0]).name == "node" else []
    if AGENT_BIN not in [Path(name).name for name in (comm, *script)]:
        return None
    return herdr.check_binding(state, session_id)


def find_session_process(session_id: str, state: dict):
    """Resume only our own foreground process. Never take over another matching CLI."""
    pid, terminal = state.get("pid"), state.get("terminal_id")
    if pid and terminal and is_pid_alive(pid):
        return (pid, terminal) if bound_pane(session_id, state) else None
    # A separately resumed CLI can still own the session after the original PID exits.
    proc = subprocess.run(["pgrep", "-f", session_id], capture_output=True, text=True)
    for value in proc.stdout.split():
        cmd = subprocess.run(["ps", "-o", "command=", "-p", value], capture_output=True, text=True).stdout.strip()
        if Path(cmd.partition(" ")[0]).name == AGENT_BIN and session_id in cmd.split():
            return int(value), None
    return None


def worker_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=PROG, description=f"Run interactive {AGENT} in Herdr TUI. "
                                     "The worker exits the idle CLI after a successful turn.")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--list", action="store_true", help=f"List recent {AGENT} sessions (optional workdir), or all workers with --task")
    parser.add_argument("--limit", type=int, default=15, help="Max sessions for --list (default: 15)")
    action.add_argument("--skills", action="store_true", help=f"List installed {AGENT} skills and extensions")
    action.add_argument("--resume", metavar="SESSION_ID", help=f"Resume an existing {AGENT} session")
    action.add_argument("--last", action="store_true", help="Resume the most recent session for workdir")
    action.add_argument("--reply", metavar="SESSION_ID", help=f"Reply to a live {AGENT} session waiting for input")
    action.add_argument("--status", metavar="SESSION_ID", help="Inspect the last worker turn without sending input")
    action.add_argument("--wait", metavar="SESSION_ID", help="Continue waiting without resubmitting the prompt")
    action.add_argument("--watch", metavar="SESSION_ID", help="Wait for the next undelivered question, message or turn end")
    action.add_argument("--stop", metavar="SESSION_ID", help="Exit the CLI of a running turn, --resume can continue it later")
    parser.add_argument("--question-id", help="Reply only to this pending ID and return once acknowledged")
    parser.add_argument("--scene", choices=["plan", "consult", "work", "review", "research"])
    parser.add_argument("--target", help="Task directory inside workdir, used for scene Git checks")
    parser.add_argument("--task", help="Group sessions by ID (1-64 lowercase letters, digits or hyphens, e.g. app-search)")
    parser.add_argument("-o", "--output", metavar="FILE", help="Write final reply to file")
    parser.add_argument("--close", action="store_true", help=argparse.SUPPRESS)  # Legacy spelling of the default.
    parser.add_argument("--timeout", type=int, default=1800,
                        help="Maximum seconds to wait for turn completion (default: 1800)")
    parser.add_argument("args", nargs="*", help="Positional args: <workdir> <prompt> (or <answer> for --reply)")
    return parser


def parse_args(parser: argparse.ArgumentParser):
    ns = parser.parse_args()
    if ns.limit < 1 or ns.timeout < 1:
        parser.error("--limit and --timeout must be positive")
    if ns.task is not None and not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", ns.task):
        parser.error("task ID must start with a lowercase letter or digit and use 1-64 lowercase letters, digits or hyphens")
    if ns.target is not None and (ns.list or not ns.target):
        parser.error("--target requires a nonempty directory on a new or resumed task")
    if (ns.target or ns.task) and (ns.reply or ns.status or ns.wait or ns.watch or ns.stop
                                   or ns.skills or getattr(ns, "models", False)):
        parser.error("--target and --task cannot change an existing turn or be used with skills or models")
    if ns.question_id is not None and (not ns.reply or not ns.question_id or ns.close or ns.output):
        parser.error("--question-id requires --reply without --close or --output")
    sid = next((x for x in (ns.resume, ns.reply, ns.status, ns.wait, ns.watch, ns.stop) if x is not None), None)
    if sid is not None and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}", sid):
        parser.error("invalid session id")
    if ns.wait or ns.status or ns.watch or ns.stop or ns.reply:
        if ns.scene or ((ns.wait or ns.status or ns.watch or ns.stop) and (ns.args or ns.close)):
            parser.error("a reply or observation cannot change the scene or relaunch a terminal")
    if not (ns.list or ns.skills or ns.status or ns.wait or ns.watch or getattr(ns, "models", False)):
        if os.getenv("DELEGATION_CHILD"):
            fail("nested delegation is disabled", 5)
        markers = {"codex": ("CODEX_THREAD_ID", "CODEX_SESSION_ID", "CODEX_CI"),
                   "claude": ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"),
                   "agy": ("ANTIGRAVITY_AGENT", "ANTIGRAVITY_CONVERSATION_ID"),
                   "opencode": ("OPENCODE", "OPENCODE_SESSION_ID")}
        if not ns.stop and any(os.getenv(key) for key in markers[AGENT_BIN]):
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


def skill_entries(directory: Path, *extra: Path, prefix="", directories_only=False):
    roots = (directory, Path.home() / ".agents/skills", *extra)
    return [f"{prefix}{p.stem if prefix == '/' and p.is_file() else p.name}  ({p.parent})"
            for p in visible_entries(*roots) if not directories_only or p.is_dir() or p.is_symlink()]


def fail(message: str, code: int = 2):
    print(f"{PROG}: {message}", file=sys.stderr)
    raise SystemExit(code)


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


def resolve_target(workdir, target):
    root = Path(workdir).resolve()
    try:
        path = (root / os.path.expanduser(target)).resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        fail(f"cannot resolve --target: {exc}")
    if not path.is_relative_to(root) or not path.is_dir():
        fail("--target must be an existing directory inside workdir")
    return str(path)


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
        if getattr(ns, "target", None):
            ns.target = resolve_target(workdir, ns.target)
        for row in query_sessions(workdir, 200):
            state = load_session_state(row[0])
            if any(getattr(ns, key, None) and getattr(ns, key) != state.get(key) for key in ("task", "target")):
                continue
            saved = state.get("workdir")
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


def api_error(message, code=None):
    """Only classify provider errors. A truncated assistant reply can discuss the same terms."""
    text = str(message)
    reason = None
    if code == "unauthorized" or re.search(
            r"\b(?:unauthorized|not logged in|authentication required|invalid api key)\b|未登录|登录已过期", text, re.I):
        reason = "AUTH_REQUIRED"
    elif code == "modelNotFound" or re.search(
            r"\b(?:model_not_found|unsupported model|model (?:not found|is not supported))\b|模型不存在", text, re.I):
        reason = "MODEL_UNAVAILABLE"
    elif code in ("usageLimitExceeded", "rateLimitExceeded") or re.search(
            r"quota|usage limit|rate.limit|额度|用量上限", text, re.I):
        reason = "QUOTA"
    return "error", text, reason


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
        self.uncertain = False
        self.subscription = None
        self.startup = None

    def discover_session(self, pid_file: Path, discover: Callable[[], str | None] | None):
        self.pid = None
        self.deadline = time.monotonic() + self.ns.timeout
        discover_deadline = min(self.deadline, time.monotonic() + 60)
        self.startup = herdr.Startup()
        while time.monotonic() < discover_deadline:
            if self.pid is None:
                try:
                    self.pid = int(pid_file.read_text())
                    self.state["pid"] = self.pid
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
                self.startup.check(self.state, self.id)
                if self.startup.reason or self.startup.attempted:
                    discover_deadline = self.deadline
            time.sleep(0.3)
        if self.startup.reason or self.startup.attempted:
            fail(f"STATUS=TIMEOUT\nNo session yet. Check Herdr pane {self.state['herdr']['pane']} before retrying.", 124)
        return False

    def launch(self, workdir: str, prompt: str, command: list[str],
               discover: Callable[[], str | None] | None, timeout_message: str):
        title = f"{AGENT} · {self.state['scene'] or 'chat'} · {Path(workdir).name}"
        with tempfile.TemporaryDirectory(prefix=f"{PROG}-") as tmp:
            runner = Path(tmp) / "run.sh"
            pid_file = Path(tmp) / "pid"
            prompt_file = Path(tmp) / "prompt.txt"
            prompt_file.write_text(prompt, encoding="utf-8")
            suffix = f" {shlex.quote(workdir)}" if AGENT_BIN == "opencode" else ""
            # Read the prompt before publishing the pid so cleanup cannot race the shell.
            runner.write_text(f"""#!/bin/bash
export DELEGATION_CHILD=1
export PATH="$HOME/.local/bin:$HOME/.opencode/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"
cd {shlex.quote(workdir)} || exit 1
PROMPT_CONTENT="$(<{shlex.quote(str(prompt_file))})"
echo $$ > {shlex.quote(str(pid_file))}
exec {shlex.join(command)} "$PROMPT_CONTENT"{suffix}
""", encoding="utf-8")
            self.terminal, self.state["herdr"] = herdr.launch(workdir, runner, title)
            self.state["terminal_id"] = self.terminal
            print(f"HERDR_PANE_ID={self.state['herdr']['pane']}", file=sys.stderr, flush=True)
            if not self.discover_session(pid_file, discover):
                fail(timeout_message, 1)
        self.save()

    def save(self):
        save_session_state(self.id, self.state)
        print(f"SESSION_ID={self.id}", file=sys.stderr, flush=True)

    def cursor(self):
        return self.path.stat().st_size

    def poller(self):
        self.turn = self.reader(self.path, self.state["cursor"])
        self.events = self.turn.events
        return self.turn.poll

    def prepare_send(self, text, questions):
        return partial(herdr.send, self.state, self.id, text=text.rstrip("\n"), answering=bool(questions))

    def send_live(self, prompt, questions, previous):
        self.state.update(herdr=previous["herdr"], terminal_id=self.terminal, pid=self.pid)
        send = self.prepare_send(prompt, questions)
        if self.reply_id:
            self.state["sent"] = [*previous.get("sent", []), self.reply_id]
        else:
            self.state["pending_input"] = True
        # Record the attempt under the session lock before the first external write.
        save_session_state(self.id, self.state)
        try:
            self.uncertain = not send()
        except herdr.NotSent:
            self.state = previous
            save_session_state(self.id, previous)
            raise
        except (OSError, subprocess.TimeoutExpired) as exc:
            self.uncertain = True
            # TimeoutExpired includes the entire form answer in its command.
            detail = str(exc) if isinstance(exc, OSError) else "form submission timed out"
            print(f"Input unconfirmed ({detail or type(exc).__name__}). Checking the transcript.", file=sys.stderr)
        if not self.reply_id and not self.uncertain:
            del self.state["pending_input"]
            save_session_state(self.id, self.state)
        print(f"SESSION_ID={self.id}", file=sys.stderr, flush=True)

    def busy(self, reason):
        fail(f"STATUS=BUSY\n{reason}\nSESSION_ID={self.id}", 21)

    def binding_error(self):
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
                return "cannot read active session identity"
            if not isinstance(record, dict) or record.get(key) != self.id:
                return "the terminal switched to another session"

    def still_our_turn(self, ref):
        if not self.idle():
            return False
        # A human may have finished a later turn before --wait found our result.
        tail = self.reader(self.path, self.turn.offset)
        tail.poll()
        return not tail.has_input and tail.offset == self.cursor()

    def close_if_idle(self, ref):
        if not self.pid or not self.terminal or not is_pid_alive(self.pid):
            return
        if (self.pid, self.terminal) != (self.state.get("pid"), self.state.get("terminal_id")):
            return
        try:
            pane = bound_pane(self.id, self.state)
            # Herdr may still show working briefly after the native result is written.
            for _ in range(10):
                if not pane or pane.get("agent_status") != "working":
                    break
                time.sleep(.2)
                pane = herdr.check_binding(self.state, self.id)
            if not pane or pane.get("agent_status") in ("blocked", "working"):
                return
            if self.binding_error() or not self.still_our_turn(ref):
                return
            stop_process(self.pid)
        except (OSError, sqlite3.Error, KeyError, ValueError) as exc:
            print(f"Could not close {AGENT} safely: {exc}", file=sys.stderr)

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
                if error := self.binding_error():
                    self.busy(error)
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
                    fail("reply already attempted, check --status and the original tab before taking over")
                questions = pending[question_ref]
            elif live:
                if previous.get("pending_input"):
                    self.busy("previous input unconfirmed, use --wait or inspect the original tab")
                if not self.idle() or ("cursor" in previous and self.cursor() == previous["cursor"]):
                    self.busy("turn still active, use --status or --wait")
        if scene and scene != "work" and not previous.get("settings"):
            if AGENT_BIN == "codex" and ns.sandbox is None:
                settings["sandbox"] = "read-only"
            elif AGENT_BIN == "claude" and ns.permission_mode is None:
                settings["permission_mode"] = None
        self.workdir = os.path.realpath(workdir)
        rounds = previous.get("rounds", 0) if scene == previous.get("scene") else 0
        if ns.reply:
            self.reply_id = question_ref
            self.state = previous.copy()
        else:
            target = getattr(ns, "target", None) or previous.get("target")
            task = getattr(ns, "task", None) or previous.get("task")
            if target:
                target = resolve_target(self.workdir, target)
                if previous.get("target", target) != target:
                    fail("session target mismatch")
                print(f"TARGET={target!r}", file=sys.stderr)
            if previous.get("task", task) != task:
                fail("session task mismatch")
            if scene == "review" and rounds >= 2:
                fail("review and recheck already completed, start a new review for new changes")
            rounds += 1
            before = snapshot(target or self.workdir) if scene else None
            if scene:
                prompt = brief(scene, prompt, before, rounds > 1)
                if before is None:
                    print("No Git snapshot available, check changes manually.", file=sys.stderr)
                elif scene == "work" and rounds == 1 and before["changes"]:
                    print(f"Pre-existing Git changes in {before['root']!r} ({len(before['changes'])})", file=sys.stderr)
            if target:
                prompt = f"任务目录 {target!r}，仅用于定位，不改变授权范围。\n\n{prompt}"
            self.state = dict(workdir=self.workdir, cursor=self.cursor() if self.id else 0,
                              settings=settings, scene=scene, rounds=rounds, before=before,
                              token=uuid.uuid4().hex, delivered=[], sent=[], auto_close=True)
            if target:
                self.state["target"] = target
            if task:
                self.state["task"] = task
            if getattr(ns, "output", None):
                self.state["output"] = os.path.abspath(os.path.expanduser(ns.output))
        if live:
            self.send_live(prompt, questions, previous)
        else:
            self.start(prompt, settings)

    def turn_started(self):
        return self.turn.has_input

    def activity(self):
        tool = self.turn.activity
        quiet = max(0, int(time.time() - self.path.stat().st_mtime))
        return (f" last_tool={tool}" if tool else "") + f" quiet={quiet}s"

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
        # A launch reports events like --watch, so each turn needs one waiting process.
        watching = getattr(ns, "watch", None)
        watch = watching or not (ns.status or ns.wait or getattr(ns, "reply", None))
        reply_id = self.reply_id if self.uncertain else getattr(ns, "question_id", None)
        if ns.status or ns.wait or watching:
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
            if (self.uncertain and not reply_id) or (ns.status and self.state.get("pending_input")):
                if status or self.events or self.turn_started():
                    self.uncertain = False
                elif ns.status or now >= min(deadline, started + 5):
                    fail(f"STATUS=UNCONFIRMED\nCheck the tab, do not resend.\nSESSION_ID={self.id}", 1)
            if self.startup:
                if status or self.events or self.turn_started():
                    self.startup = None
                else:
                    self.startup.check(self.state, self.id)
            if reply_id:
                if reply_id not in self.events:
                    self.print_event("replied", reply_id, "")
                    return 0
                if now >= min(deadline, started + 5):
                    fail(f"STATUS=UNCONFIRMED\nQUESTION_ID={reply_id}\nCheck the tab, do not resend.\nSESSION_ID={self.id}", 1)
            elif watch:
                for event_id, (kind, body) in self.claim_events().items():
                    self.print_event(kind, event_id, body)
                    return 0 if watching or kind == "message" else EXIT_NEEDS_INPUT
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
                status, message, ref = poll()
                if status == "end_turn_candidate":
                    status = "complete"
                if status not in ("complete", "aborted", "error"):
                    status, message, ref = "error", f"{AGENT} closed before completing the turn", None
                break
            if refresh and not self.startup:
                refresh = False
                try:
                    if watch and not self.subscription:
                        self.subscription = herdr.subscribe(self.state)
                    pane = herdr.pane_info(self.state)
                    if status != "needs_input" and pane["agent_status"] == "blocked":
                        # Herdr can lag behind an answered prompt, or run ahead of a question in the transcript.
                        time.sleep(2)
                        status, message, ref = poll()
                        if status:
                            continue
                        pane = herdr.pane_info(self.state)
                        if pane["agent_status"] == "blocked":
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
        if status == "error":
            if ref == "QUOTA":
                status = "quota"
            elif ref == "AUTH_REQUIRED":
                print("REASON=AUTH_REQUIRED\nCheck the CLI login before retrying.", file=sys.stderr)
            elif ref == "MODEL_UNAVAILABLE":
                print("REASON=MODEL_UNAVAILABLE\nCheck the configured model and account access.", file=sys.stderr)
        warnings = self.state.get("warnings")
        if warnings is None:
            warnings = audit(self.state["scene"], self.state["before"], self.state.get("target") or self.state["workdir"])
        if not ns.status and (self.state.get("auto_close") or self.state.get("pending_input")
                              or self.state["before"] is not None or (status != "complete" and not self.state.get("failure"))):
            with session_lock(self.id, wait=True):
                self.reload_turn()
                # Launch, reply and watch can all observe the same completion.
                close = self.state.pop("auto_close", False)
                self.state.pop("pending_input", None)
                if self.state["before"] is not None:
                    self.state.update(warnings=warnings, before=None)
                if status != "complete" and not self.state.get("failure"):
                    self.state["failure"] = status
                    if status == "quota":
                        self.state["quota_until"] = time.time() + 300
                save_session_state(self.id, self.state)
                if close and status == "complete":
                    self.close_if_idle(ref)
        for warning in warnings:
            print(warning, file=sys.stderr)
        output = ns.output or self.state.get("output")
        if status == "complete" and output and not ns.status:
            out = Path(output).expanduser()
            try:
                write_atomic(out, message)
                message = f"OUTPUT={out} ({len(message)} chars)"
            except OSError as exc:
                print(f"Could not write the reply file: {exc}", file=sys.stderr)
        if status != "complete" or ns.status or watching or reply_id or warnings:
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

    def interrupt(self):
        pass

    def stop(self):
        if not self.pid or not is_pid_alive(self.pid) or not bound_pane(self.id, self.state):
            fail(f"no running {AGENT} for this session")
        if error := self.binding_error():
            self.busy(error)
        self.interrupt()
        stop_process(self.pid)
        if is_pid_alive(self.pid):
            return 1
        print(f"STATUS=STOPPED\nSESSION_ID={self.id}")
        return 0

    def close_reader(self):
        pass

    @classmethod
    def run(cls, parser, query_sessions, skills):
        ns = parse_args(parser)
        if ns.skills:
            print("\n".join(skills()) or f"No {AGENT} skills found.")
            return 0
        if ns.list:
            if ns.task:
                if len(ns.args) > 1:
                    parser.error("--list --task accepts at most one workdir")
                list_task(ns.task, ns.args[0] if ns.args else None, ns.limit)
                return 0
            rows = query_sessions(ns.args[0] if ns.args else None, ns.limit)
            if not rows:
                print(f"No {AGENT} sessions found.")
            for sid, updated, cwd, title in rows:
                print(f"{sid}  {updated}  {cwd}  | {title}")
            return 0
        if getattr(ns, "models", False):
            return subprocess.run([AGENT_BIN, "models"]).returncode
        sid = ns.status or ns.wait or ns.watch or ns.reply
        if ns.reply:
            workdir, prompt = None, read_answer(ns)
        elif not (ns.status or ns.wait or ns.watch or ns.stop):
            workdir, prompt, sid = read_request(parser, ns, query_sessions)
        session = None
        try:
            if ns.stop:
                return cls(ns, ns.stop).stop()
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
