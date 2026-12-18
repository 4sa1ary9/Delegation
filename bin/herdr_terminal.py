"""Herdr TUI socket API. The native agent transcript still owns turn completion."""

import fcntl
import json
import os
import select
import shlex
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


def request(path, method, **params):
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(5)
        try:
            conn.connect(path)
        except OSError as exc:
            raise OSError(f"Cannot connect to Herdr TUI at {path}. Start herdr or use --terminal ghostty.") from exc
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


def launch(workdir, runner, title):
    path = endpoint()
    root = project_root(workdir)
    # All four workers may be the first to open a project at the same time.
    lock = Path.home() / ".local/state/delegation/herdr.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    with lock.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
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
            text="exec /bin/zsh " + shlex.quote(str(runner)), keys=["enter"])
    return pane["terminal_id"], address


def pane_info(state):
    address = state["herdr"]
    pane = request(address["socket"], "pane.get", pane_id=address["pane"])["pane"]
    if pane["terminal_id"] != state["terminal_id"]:
        raise OSError("Herdr pane now belongs to another terminal")
    return pane


def startup_block(state):
    pane = pane_info(state)
    if pane["agent_status"] != "blocked":
        return None
    if pane.get("agent") != "claude":
        return "STARTUP_PROMPT"
    try:
        screen = request(state["herdr"]["socket"], "pane.read", pane_id=pane["pane_id"], source="visible")
    except OSError:
        # The pane is blocked even when the visible text is unavailable.
        return "STARTUP_PROMPT"
    if "Yes, I trust this folder" in " ".join(screen["read"]["text"].split()):
        return "FOLDER_TRUST"
    return "STARTUP_PROMPT"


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
    if keys is None:
        pane = check_binding(state, sid)
        if answering:
            # agent.prompt rejects blocked agents. The worker already matched this native question.
            request(address["socket"], "pane.send_input", pane_id=address["pane"], text=text, keys=["enter"])
        else:
            request(address["socket"], "agent.prompt", target=pane["pane_id"], text=text)
    else:
        for kind, value in keys:
            check_binding(state, sid)
            if kind == "text":
                request(address["socket"], "pane.send_text", pane_id=address["pane"], text=value)
            else:
                key = "down" if value == "arrowDown" else value
                request(address["socket"], "pane.send_keys", pane_id=address["pane"], keys=[key])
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
