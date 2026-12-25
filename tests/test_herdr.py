"""Exercise the TUI transport without contacting a model or the user's server."""

import argparse
import io
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

BIN = Path(__file__).resolve().parents[1] / "bin"
sys.path.insert(0, str(BIN))
import agent_worker as shared
import herdr_terminal as herdr


class HerdrTests(unittest.TestCase):
    def test_menu_selection_uses_the_visible_directory_and_target(self):
        menu = "Trust this folder? Only proceed if you trust these files.\n/project\n› 1. Trust and continue\n  2. Quit"
        self.assertEqual(herdr.trust_selection(menu, "/project"), 0)
        self.assertIsNone(herdr.trust_selection(menu, "/project-other"))
        self.assertIsNone(herdr.trust_selection(menu.replace("Trust and continue", "Trust all hooks"), "/project"))
        self.assertIsNone(herdr.trust_selection(menu.replace("Trust this folder?", "Allow this command?"), "/project"))
        self.assertIsNone(herdr.trust_selection(menu + "\n❯ Allow once", "/project"))

    def test_trust_prompt_before_session_id(self):
        session = shared.Session(argparse.Namespace(timeout=90), None)
        session.state = dict(workdir="/project", terminal_id="t1", herdr=dict(socket="/unused", pane="w1:p1"))
        pane = dict(pane_id="w1:p1", terminal_id="t1", agent_status="blocked")
        screen = {"read": {"text": "private text\n/project\n❯ No, exit\nYes, I trust this folder"}}

        def advance(seconds):
            clock.return_value += seconds

        def respond(path, method, **params):
            return {"pane.get": {"pane": pane}, "pane.read": screen}[method]

        with tempfile.TemporaryDirectory() as tmp, patch("sys.stderr", new_callable=io.StringIO) as err, \
                patch.dict(os.environ, HOME=tmp), patch.object(herdr, "request", side_effect=respond), \
                patch.object(time, "monotonic", return_value=0) as clock, patch.object(time, "sleep", advance):
            pid = Path(tmp) / "pid"
            pid.write_text(str(os.getpid()))
            self.assertTrue(session.discover_session(pid, lambda: "s" if clock() > 61 else None))
        self.assertEqual(err.getvalue().count("STATUS=BLOCKED"), 1)
        self.assertIn("REASON=FOLDER_TRUST\nWORKDIR=/project\nHERDR_PANE_ID=w1:p1\nACTION=ASK_USER", err.getvalue())
        self.assertNotIn("private text", err.getvalue())

    def test_changed_prompt_never_receives_enter_or_a_retry(self):
        state = dict(workdir="/project", terminal_id="t1", herdr=dict(socket="/unused", pane="w1:p1"))
        pane = dict(pane_id="w1:p1", cwd="/project", agent_status="blocked")
        monitor = herdr.Startup()
        monitor.enabled = True
        with patch.object(herdr, "pane_info", return_value=pane), patch.object(herdr, "check_binding", return_value=pane), \
                patch.object(monitor, "selection", side_effect=[1, 1, None, 1]), patch.object(herdr, "request") as api, \
                patch("sys.stderr", new_callable=io.StringIO) as err:
            monitor.check(state, "s")
            monitor.next_check = 0
            monitor.check(state, "s")
        api.assert_called_once_with("/unused", "pane.send_keys", pane_id="w1:p1", keys=["down"])
        self.assertEqual(err.getvalue().count("ACTION=ASK_USER"), 1)

    def test_blocked_startup_respects_timeout_without_visible_text(self):
        session = shared.Session(argparse.Namespace(timeout=1), None)
        session.state = dict(workdir="/project", terminal_id="t1", herdr=dict(socket="/unused", pane="w1:p1"))
        pane = dict(pane_id="w1:p1", terminal_id="t1", agent_status="blocked")
        with tempfile.TemporaryDirectory() as tmp, patch("sys.stderr", new_callable=io.StringIO) as err, \
                patch.object(herdr, "pane_info", return_value=pane), patch.object(herdr, "request", side_effect=OSError()):
            pid = Path(tmp) / "pid"
            pid.write_text(str(os.getpid()))
            with self.assertRaises(SystemExit) as error:
                session.discover_session(pid, lambda: None)
        self.assertEqual(error.exception.code, 124)
        self.assertIn("REASON=STARTUP_PROMPT", err.getvalue())
        self.assertIn("STATUS=TIMEOUT", err.getvalue())

    def test_reject_reused_pane_or_foreground(self):
        state = dict(terminal_id="t1", pid=os.getpid(), herdr=dict(socket="/unused", pane="w1:p1"))
        pane = dict(pane_id="w1:p1", terminal_id="t1")
        for answers in ([{"pane": dict(pane, terminal_id="t2")}],
                        [{"pane": dict(pane, agent_session={"kind": "id", "value": "another"})}],
                        [{"pane": pane}, {"process_info": dict(foreground_process_group_id=-1)}]):
            with patch.object(herdr, "request", side_effect=answers) as api, self.assertRaises(OSError):
                herdr.send(state, "s", text="never deliver", answering=True)
            self.assertFalse(any("send" in call.args[1] for call in api.call_args_list))

    def test_second_key_failure_cannot_undo_first_key(self):
        state = dict(herdr={"socket": "/unused", "pane": "p"})
        with patch.object(herdr, "check_binding", side_effect=[{}, herdr.NotSent("offline")]), \
                patch.object(herdr, "request") as api, patch.object(time, "sleep"), self.assertRaises(OSError) as err:
            herdr.send(state, "s", keys=[("key", "space"), ("key", "enter")])
        self.assertNotIsInstance(err.exception, herdr.NotSent)
        api.assert_called_once_with("/unused", "pane.send_keys", pane_id="p", keys=["space"])

    def test_resume_uses_original_pane(self):
        ns = argparse.Namespace(scene=None, reply=None)
        with tempfile.TemporaryDirectory() as folder, patch.object(shared, "STATE_DIR", Path(folder)), \
                patch("sys.stderr", new_callable=io.StringIO):
            state = dict(token="old", pid=42, terminal_id="t1", cursor=0, workdir=folder, settings={},
                         herdr={"socket": "/original", "pane": "w1:p1"})
            shared.save_session_state("s", state)
            session = shared.Session(ns, "s")
            session.defaults = {}
            session.locate = lambda: folder
            session.idle = lambda: True
            session.cursor = lambda: session.state["cursor"] + 400
            with patch.object(shared, "find_session_process", return_value=(42, "t1")), \
                    patch.object(herdr, "send", return_value=True) as send:
                session.submit(folder, "more")
                self.assertNotIn("pending_input", shared.load_session_state("s"))
                self.assertTrue(shared.load_session_state("s")["auto_close"])
                bound = send.call_args.args[0]
                for key in ("herdr", "pid", "terminal_id"):
                    self.assertEqual(bound[key], state[key])
                self.assertNotEqual(bound["token"], state["token"])
                send.assert_called_once()

    def test_unavailable_server_reports_how_to_start_it(self):
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, {
                "HOME": home, "HERDR_SOCKET_PATH": home + "/absent"}):
            with self.assertRaisesRegex(OSError, "Start herdr"):
                session = shared.Session(argparse.Namespace(), None)
                session.state = {"scene": None}
                session.launch(home, "task", ["unused"], None, "failed")

    def test_missing_server_starts_without_the_callers_markers(self):
        with patch.object(shutil, "which", return_value="/bin/herdr"), \
                patch.dict(os.environ, {"HOME": "/home/u", "LC_ALL": "C.UTF-8", "CLAUDECODE": "1", "DELEGATION_CHILD": "1"}, clear=True), \
                patch.object(herdr.subprocess, "Popen") as popen, patch.object(time, "sleep"), \
                patch.object(herdr, "request", side_effect=[herdr.NotSent(), {"panes": []}]):
            self.assertTrue(herdr.start_server("/sock"))
            self.assertEqual(popen.call_args.kwargs["env"], {"HOME": "/home/u", "LC_ALL": "C.UTF-8"})
            with patch.dict(os.environ, HERDR_SOCKET_PATH="/custom"):
                self.assertFalse(herdr.start_server("/custom"))
            popen.assert_called_once()

    @unittest.skipUnless(shutil.which("herdr"), "requires Herdr TUI")
    def test_live_tui_grouping_input_and_blocked_notification(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            home = Path(tmp).resolve()
            env = dict(HOME=str(home), ZDOTDIR=str(home), XDG_CONFIG_HOME=str(home / ".config"),
                       PATH=os.environ["PATH"], SHELL="/bin/bash", LANG="en_US.UTF-8")
            sock = home / ".config/herdr/sessions/check/herdr.sock"
            server = subprocess.Popen(["herdr", "--session", "check", "server"], env=env, cwd=home,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                for _ in range(100):
                    if sock.exists() or server.poll() is not None:
                        break
                    time.sleep(.05)
                self.assertTrue(sock.exists())
                env["HERDR_SOCKET_PATH"] = str(sock)
                with patch.dict(os.environ, env, clear=True), patch.object(shared, "STATE_DIR", home / ".local/state/codex-worker"), \
                        patch.object(shared, "AGENT_BIN", "tee"), patch("sys.stderr", new_callable=io.StringIO):
                    self.exercise_tui(home, str(sock))
            finally:
                if sock.exists():
                    subprocess.run(["herdr", "--session", "check", "server", "stop"], env=env, cwd=home,
                                   stdout=subprocess.DEVNULL, timeout=5)
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.terminate()
                    server.wait(timeout=5)

    def exercise_tui(self, home, sock):
        repo = home / "work with spaces"
        subprocess.run(["git", "init", "-q", repo], check=True)
        subdir = repo / "app"
        subdir.mkdir()
        ns = argparse.Namespace(timeout=6)
        policy = home / ".config/delegation/folder-trust"
        policy.parent.mkdir(parents=True)
        policy.write_text("all\n")
        # An unnamed CLI, no blocked event, and a directory with spaces.
        cli = r"""
printf '%s\n' "$PWD" "❯ No, exit" "  Yes, I trust this folder"
read -rsn3 move
[[ "$move" = $'\e[B' ]] || exit 1
printf '\033[2J\033[H'
printf '%s\n' "$PWD" "  No, exit" "❯ Yes, I trust this folder"
read -r answer
echo "$answer" > accepted
read -r
"""
        first = shared.Session(ns, None)
        first.state = dict(scene=None, workdir=str(repo))
        first.launch(str(repo), "task", ["/bin/bash", "-c", cli],
                     lambda: "first" if (repo / "accepted").exists() else None, "Trust not confirmed")
        self.assertEqual((repo / "accepted").read_text(), "\n")
        self.assertTrue(first.startup.attempted)

        sessions = []
        for i, path in enumerate((repo, subdir, home)):
            session = shared.Session(ns, f"s{i}")
            session.state = dict(token="t", scene="review", workdir=str(path), cursor=0, before=None, auto_close=True)
            session.launch(str(path), "received", ["/usr/bin/tee"],
                           None, "tee failed")
            sessions.append(session)
        a, b, c = (herdr.pane_info(s.state) for s in sessions)
        self.assertEqual(a["workspace_id"], b["workspace_id"])
        self.assertNotEqual(a["tab_id"], b["tab_id"])
        self.assertNotEqual(a["workspace_id"], c["workspace_id"])
        self.assertTrue(herdr.pane_info(first.state)["focused"])
        state = sessions[1].state
        self.assertEqual(shared.find_session_process("s1", state), (state["pid"], b["terminal_id"]))
        herdr.send(state, "s1", text="answer with spaces", answering=True)
        for _ in range(40):
            if (subdir / "received").stat().st_size:
                break
            time.sleep(.05)
        self.assertEqual((subdir / "received").read_text().strip(), "answer with spaces")
        self.assertFalse((repo / "received").stat().st_size)
        with herdr.subscribe(state) as events:
            herdr.request(sock, "pane.report_agent", pane_id=b["pane_id"], source="fixture", agent="test", state="blocked")
            self.assertTrue(herdr.changed(events, 2))
        log = home / ".codex/sessions/rollout-s1.jsonl"
        log.parent.mkdir(parents=True)
        log.write_text(json.dumps({"type": "session_meta", "payload": {"id": "s1", "cwd": str(subdir)}}) + "\n")
        for action in ("--status", "--watch"):
            result = subprocess.run([sys.executable, "-B", BIN / "codex-worker", action, "s1", "--timeout", "2"],
                                    capture_output=True, text=True, timeout=5)
            self.assertIn("STATUS=BLOCKED", result.stdout, result.stderr)
        with log.open("a") as stream:
            print(json.dumps({"type": "response_item", "payload": {"type": "function_call",
                              "name": "request_user_input_async", "call_id": "q1", "arguments": "{}"}}), file=stream)
        result = subprocess.run([sys.executable, "-B", BIN / "codex-worker", "--watch", "s1", "--timeout", "2"],
                                capture_output=True, text=True, timeout=5)
        self.assertIn("QUESTION_ID=q1", result.stdout, result.stderr)
        self.assertTrue(shared.load_session_state("s1")["auto_close"])
        herdr.request(sock, "pane.report_agent", pane_id=b["pane_id"], source="fixture", agent="test", state="idle")
        with log.open("a") as stream:
            print(json.dumps({"type": "event_msg", "payload": {"type": "task_complete",
                              "last_agent_message": "finished"}}), file=stream)
        cli = runpy.run_path(str(BIN / "codex-worker"))
        ns = argparse.Namespace(status=None, watch="s1", wait=None, output=None, timeout=3)
        with patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertEqual(cli["CodexSession"](ns, "s1").observe(), 0)
            self.assertIn("finished", out.getvalue())
        self.assertFalse(shared.is_pid_alive(state["pid"]))
        for _ in range(30):
            panes = herdr.request(sock, "pane.list")["panes"]
            if not any(p["pane_id"] == b["pane_id"] for p in panes):
                break
            time.sleep(.05)
        self.assertNotIn(b["pane_id"], {p["pane_id"] for p in panes})
        self.assertEqual(herdr.pane_info(sessions[0].state)["terminal_id"], a["terminal_id"])
        self.assertTrue(log.exists())
