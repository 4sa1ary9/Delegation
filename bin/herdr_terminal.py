"""Herdr TUI socket API. The native agent transcript still owns turn completion."""

import fcntl
import json
import os
import re
import sys
import select
import shlex
import shutil
import socket
import subprocess
import time
from pathlib import Path


def project_root(directory):
    path = Path(directory).resolve()
    result = subprocess.run(["git", "-C", str(path), "rev-parse", "--git-common-dir", "--show-toplevel"],
                            capture_output=True, text=True)
    if result.returncode:
        return path
    common, _, root = result.stdout.rstrip("\n").partition("\n")
    common = (path / common).resolve()
    return common.parent if common.name == ".git" else Path(root or path)


def endpoint():
    if os.getenv("HERDR_SOCKET_PATH"):
        return os.environ["HERDR_SOCKET_PATH"]
    return str(Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config") / "herdr/herdr.sock")


class NotSent(OSError):
    """The first input could not have reached the terminal."""


def request(path, method, **params):
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(5)
        try:
            conn.connect(path)
        except OSError as exc:
            raise NotSent(f"Cannot connect to Herdr TUI at {path}. Start herdr and try again.") from exc
        conn.sendall(json.dumps(dict(id="worker", method=method, params=params), ensure_ascii=False).encode() + b"\n")
        with conn.makefile("rb", buffering=0 if method == "events.subscribe" else -1) as stream:
            try:
                response = json.loads(stream.readline())
            except ValueError as exc:
                raise OSError(f"Invalid Herdr response to {method}") from exc
        if not isinstance(response, dict) or response.get("id") != "worker":
            raise OSError(f"Unexpected Herdr response to {method}")
        if "error" in response:
            raise OSError(f"Herdr {method}: {response['error']['message']}")
        if not isinstance(response.get("result"), dict):
            raise OSError(f"Missing Herdr result for {method}")
        if method == "events.subscribe":
            return conn.dup()
        return response["result"]


def start_server(path):
    """Run Herdr without a window. `herdr` can attach to this server later."""
    binary = shutil.which("herdr")
    if not binary or os.getenv("HERDR_SOCKET_PATH"):
        return False
    # Panes inherit this environment. Drop the caller's agent markers, the pane shell loads the rest.
    keep = ("HOME", "USER", "LOGNAME", "SHELL", "PATH", "LANG", "TMPDIR", "SSH_AUTH_SOCK",
            "XDG_CONFIG_HOME", "XDG_RUNTIME_DIR")
    env = {key: value for key, value in os.environ.items() if key in keep or key.startswith("LC_")}
    subprocess.Popen([binary, "server"], env=env, cwd=Path.home(), start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        time.sleep(.2)
        try:
            request(path, "pane.list")
            return True
        except NotSent:
            pass
    return False


def launch(workdir, runner, title):
    path = endpoint()
    root = project_root(workdir)
    # All four workers may be the first to open a project at the same time.
    lock = Path.home() / ".local/state/delegation/herdr.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    with lock.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            panes = request(path, "pane.list")["panes"]
        except NotSent:
            if not start_server(path):
                raise
            panes = request(path, "pane.list")["panes"]
        workspace = next((p["workspace_id"] for p in panes
                          if p.get("cwd") and project_root(p["cwd"]) == root), None)
        if workspace:
            result = request(path, "tab.create", workspace_id=workspace, cwd=workdir, label=title, focus=False)
        else:
            result = request(path, "workspace.create", cwd=workdir, label=root.name or "/", focus=False)
            request(path, "tab.rename", tab_id=result["tab"]["tab_id"], label=title)
    pane = result["root_pane"]
    address = {"socket": path, "pane": pane["pane_id"]}
    # exec keeps the shell PID and closes only this pane when its CLI exits.
    request(path, "pane.send_input", pane_id=address["pane"],
            text="exec /bin/bash " + shlex.quote(str(runner)), keys=["enter"])
    return pane["terminal_id"], address


def pane_info(state):
    address = state["herdr"]
    pane = request(address["socket"], "pane.get", pane_id=address["pane"])["pane"]
    if pane["terminal_id"] != state["terminal_id"]:
        raise OSError("Herdr pane now belongs to another terminal")
    return pane


def trust_selection(text, workdir):
    """Resolve the selected menu row, independent of which CLI drew it."""
    rows = [line.strip(" │┃") for line in text.splitlines() if line.strip(" │┃")]
    if not any(row == workdir or (row.startswith("~/") and os.path.expanduser(row) == workdir) for row in rows):
        return None
    folder = r"(?:folder|directory|workspace|project)"
    if not re.search(rf"\btrust (?:the contents of )?this {folder}\b", " ".join(rows), re.I):
        return None
    marker = r"[❯›>▶→]"
    selected = [i for i, row in enumerate(rows) if re.match(marker, row)]
    if len(selected) != 1:
        return None
    # A generic Yes or a request to trust hooks is never a folder grant.
    option = rf"(?:yes,? +)?(?:i +)?trust (?:this {folder}|and continue)"
    choices = [i for i, row in enumerate(rows)
               if re.fullmatch(rf"{marker}?\s*(?:\d+[.)]\s*)?{option}", row, re.I)]
    if len(choices) != 1 or abs(choices[0] - selected[0]) > 1:
        return None
    return choices[0] - selected[0]


class Startup:
    """Only the launching worker can act, up to the first native turn input."""
    def __init__(self):
        try:
            self.enabled = (Path.home() / ".config/delegation/folder-trust").read_bytes().strip() == b"all"
        except OSError:
            self.enabled = False
        self.next_check = 0
        self.reason = None
        self.attempted = False

    @staticmethod
    def selection(state):
        address = state["herdr"]
        screen = request(address["socket"], "pane.read", pane_id=address["pane"], source="visible")
        return trust_selection(screen["read"]["text"], state["workdir"])

    def confirm(self, state, sid, offset):
        # Re-read the selected row after moving. Never press Enter on a changed prompt.
        keys = ["enter"]
        if offset:
            keys.insert(0, "down" if offset > 0 else "up")
        for key in keys:
            pane = check_binding(state, sid)
            if (pane.get("foreground_cwd") or pane.get("cwd")) != state["workdir"] or self.selection(state) != offset:
                return False
            request(state["herdr"]["socket"], "pane.send_keys", pane_id=pane["pane_id"], keys=[key])
            if key != "enter":
                time.sleep(0.2)
                offset = 0
        return True

    def check(self, state, sid):
        if time.monotonic() < self.next_check:
            return
        self.next_check = time.monotonic() + 1
        pane_id, workdir = state["herdr"]["pane"], state["workdir"]
        reason = None
        try:
            if pane_info(state).get("agent_status") == "blocked":
                reason = "STARTUP_PROMPT"
            offset = self.selection(state) if reason or self.enabled else None
            if offset is not None:
                reason = "FOLDER_TRUST"
                if self.enabled and not self.attempted:
                    self.attempted = True
                    if self.confirm(state, sid, offset):
                        print(f"STATUS=TRUST_SUBMITTED\nHERDR_PANE_ID={pane_id}", file=sys.stderr, flush=True)
                        self.next_check = time.monotonic() + 2
                        self.reason = None
                        return
        except OSError as exc:
            reason = reason or "PANE_UNAVAILABLE"
            if reason != self.reason:
                print(exc, file=sys.stderr)
        if reason and reason != self.reason:
            print(f"STATUS=BLOCKED\nREASON={reason}\nWORKDIR={workdir}\nHERDR_PANE_ID={pane_id}\n"
                  "ACTION=ASK_USER\nCheck the original pane. Waiting for the session.", file=sys.stderr, flush=True)
        self.reason = reason


def check_binding(state, sid):
    pane = pane_info(state)
    ref = pane.get("agent_session") or {}
    if ref.get("kind") == "id" and ref.get("value") != sid:
        raise OSError("Herdr agent switched sessions")
    info = request(state["herdr"]["socket"], "pane.process_info", pane_id=pane["pane_id"])["process_info"]
    pid = state["pid"]
    if (info["foreground_process_group_id"] != os.getpgid(pid)
            or not any(p["pid"] == pid for p in info["foreground_processes"])):
        raise OSError("Herdr foreground process changed")
    return pane


def send(state, sid, text=None, keys=None, answering=False):
    address = state["herdr"]
    try:
        pane = check_binding(state, sid)
    except OSError as exc:
        raise NotSent(str(exc)) from exc
    if keys is None:
        if answering:
            # agent.prompt rejects blocked agents. The worker already matched this native question.
            request(address["socket"], "pane.send_input", pane_id=address["pane"], text=text, keys=["enter"])
        else:
            request(address["socket"], "agent.prompt", target=pane["pane_id"], text=text)
    else:
        for index, (kind, value) in enumerate(keys):
            try:
                if index:
                    check_binding(state, sid)
                if kind == "text":
                    request(address["socket"], "pane.send_text", pane_id=address["pane"], text=value)
                else:
                    key = "down" if value == "arrowDown" else value
                    request(address["socket"], "pane.send_keys", pane_id=address["pane"], keys=[key])
            except NotSent as exc:
                if index:
                    raise OSError(f"Partial input: {exc}") from exc
                raise
            time.sleep(0.5 if value == "enter" else 0.2)
    return True


def subscribe(state):
    address = state["herdr"]
    return request(address["socket"], "events.subscribe",
                   subscriptions=[{"type": "pane.agent_status_changed", "pane_id": address["pane"]}])


def changed(stream, timeout):
    if not select.select([stream], [], [], timeout)[0]:
        return False
    if not stream.recv(65536):
        raise OSError("Herdr event stream closed")
    return True
