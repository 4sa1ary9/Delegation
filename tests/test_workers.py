"""Offline regressions for session ownership, bounded replay and handover."""

import argparse
import io
import json
import os
from pathlib import Path
import runpy
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

BIN = Path(__file__).resolve().parents[1] / "bin"
sys.path.insert(0, str(BIN))
import agent_worker as shared
from worker_scenes import audit, brief, snapshot

codex, claude, agy, opencode = (runpy.run_path(str(BIN / f"{name}-worker"))
                               for name in ("codex", "claude", "agy", "opencode"))


def event(kind, **fields):
    return {"type": "event_msg", "payload": dict(type=kind, **fields)}


def item(kind, **fields):
    return {"type": "response_item", "payload": dict(type=kind, **fields)}


def append(path, *rows):
    with path.open("a") as stream:
        for row in rows:
            print(json.dumps(row), file=stream)


class WorkerTests(unittest.TestCase):
    def setUp(self):
        errors = patch("sys.stderr", new_callable=io.StringIO)
        errors.start()
        self.addCleanup(errors.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.path = self.home / "history.jsonl"

    def cli(self, agent, *args):
        return subprocess.run([sys.executable, "-B", BIN / (agent + "-worker"), *args],
                              env={"HOME": str(self.home), "PATH": os.environ["PATH"], "DELEGATION_CHILD": "1"},
                              capture_output=True, text=True, timeout=5)

    def test_resume_wait_without_sending_and_ignore_later_turn(self):
        sid = "session"
        path = self.home / ".claude/projects/project/session.jsonl"
        path.parent.mkdir(parents=True)
        append(path, {"type": "user", "cwd": str(self.home), "message": {"content": "old"}})
        cursor = path.stat().st_size
        append(path, {"type": "user", "message": {"content": "new"}})
        state = self.home / ".local/state/claude-worker/session.json"
        state.parent.mkdir(parents=True)
        state.write_text(json.dumps(dict(workdir=str(self.home), pid=None, token="t", cursor=cursor,
                                         scene=None, before=None)))
        self.assertIn("STATUS=RUNNING", self.cli("claude", "--status", sid).stdout)
        timeout = self.cli("claude", "--wait", sid, "--timeout", "1")
        self.assertEqual(timeout.returncode, 124, timeout.stderr)
        for text in ("delegated", "manual"):
            append(path, {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}},
                   {"type": "system", "subtype": "stop_hook_summary"})
        result = self.cli("claude", "--wait", sid)
        self.assertEqual(result.stdout, "delegated\n\nSESSION_ID=session\n", result.stderr)
        self.assertEqual(self.cli("claude", str(self.home), "nested").returncode, 5)

    def test_busy_mismatch_and_stale_reply_never_launch(self):
        ns = argparse.Namespace(scene=None, permission_mode=None, model=None, reply=None)
        session = claude["ClaudeSession"](ns, "unused")
        session.path = self.path
        append(self.path, {"type": "user", "message": {"content": "task"}})
        session.state = dict(workdir=str(self.home), pid=123, terminal_id="tab", cursor=0,
                             settings={"permission_mode": "plan", "model": "opus"})
        with patch.object(session, "locate", return_value=str(self.home)), \
                patch.object(shared, "find_session_process", return_value=(123, "tab")) as live, \
                patch.object(session, "start") as launch, patch.object(session, "prepare_send") as send, \
                patch.object(shared, "stop_process") as stop:
            for cwd, code in ((self.home.parent, 2), (self.home, 21)):
                with self.assertRaises(SystemExit) as err:
                    session.submit(str(cwd), "task")
                self.assertEqual(err.exception.code, code)
            ns.reply = "unused"
            live.return_value = None
            with self.assertRaises(SystemExit):
                session.submit(None, "answer")
            launch.assert_not_called()
            send.assert_not_called()
            stop.assert_not_called()

    def test_codex_marker_async_question_and_turn_identity(self):
        for name, marker in (("one", "abc"), ("two", "def")):
            path = self.home / f"rollout-{name}.jsonl"
            append(path, {"type": "session_meta", "payload": dict(cwd=str(self.home), originator="codex-tui", id=name)},
                   item("message", role="user", content=marker))
        discover = codex["find_new_rollout"]
        with patch.dict(discover.__globals__, SESSIONS_DIR=self.home):
            self.assertEqual(discover(set(), str(self.home), "abc")[1], "one")
        append(self.path, event("task_started", turn_id="1"),
               item("function_call", name="request_user_input_async", call_id="q", arguments="{}"),
               item("function_call_output", call_id="q", output='{"accepted":true}'))
        turn = codex["CodexTurn"](self.path)
        self.assertEqual(turn.poll(), ("needs_input", "{}", "q"))
        append(self.path, item("message", role="user", content="<send_user_message_question_reply>"),
               event("task_complete", turn_id="2", last_agent_message="other"))
        self.assertEqual(turn.poll(), shared.WAITING)
        append(self.path, event("task_complete", turn_id="1", last_agent_message="ok"))
        self.assertEqual(turn.poll(), ("complete", "ok", None))

    def test_watch_survives_restart_and_does_not_consume_pending_questions(self):
        path = self.home / ".codex/sessions/rollout-s.jsonl"
        path.parent.mkdir(parents=True)
        append(path, {"type": "session_meta", "payload": {"cwd": str(self.home), "id": "s"}},
               event("task_started", turn_id="t"))
        state = self.home / ".local/state/codex-worker/s.json"
        state.parent.mkdir(parents=True)
        state.write_text(json.dumps(dict(workdir=str(self.home), token="turn", cursor=0, scene=None, before=None)))
        for cid in ("a", "b"):
            append(path, item("function_call", name="request_user_input_async", call_id=cid, arguments=cid),
                   item("function_call_output", call_id=cid, output='{"accepted":true}'))
        append(path, item("message", role="user", content=[dict(type="input_text", text="unrelated")],
                          internal_chat_message_metadata_passthrough={"turn_id": "t", "content_item_kinds": ["user.text"]}),
               item("function_call", name="send_message_to_user_async", call_id="m", arguments='{"message":"notice"}'),
               item("function_call_output", call_id="m", output='{"accepted":true}'))
        for key in ("QUESTION_ID=a", "QUESTION_ID=b", "MESSAGE_ID=m"):
            result = self.cli("codex", "--watch", "s", "--timeout", "1")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(key, result.stdout)
        self.assertEqual(self.cli("codex", "--watch", "s", "--timeout", "1").returncode, 124)
        status = self.cli("codex", "--status", "s")
        self.assertEqual(status.returncode, 20)
        self.assertEqual(status.stdout.count("QUESTION_ID="), 2)
        self.assertEqual(self.cli("codex", "--wait", "s").returncode, 20)
        answers = json.dumps([dict(questionItemId=json.dumps(["request_user_input_async", "b", 0]), answer="a")])
        append(path, item("message", role="user", content=[dict(type="input_text", text=
                     f"<send_user_message_question_reply>{answers}</send_user_message_question_reply>")]))
        status = self.cli("codex", "--status", "s").stdout
        self.assertIn("QUESTION_ID=a", status)
        self.assertNotIn("QUESTION_ID=b", status)
        append(path, item("function_call", name="request_user_input_async", call_id="c"),
               event("task_complete", turn_id="t", last_agent_message="done"))
        end = self.cli("codex", "--watch", "s")
        self.assertEqual(end.returncode, 0, end.stderr)
        self.assertIn("STATUS=COMPLETE", end.stdout)
        self.assertIn("EXPIRED_QUESTION_ID=c", end.stdout)
        self.assertNotIn("QUESTION_ID=a", end.stdout)
        self.assertIn("EXPIRED_QUESTION_ID=a", self.cli("codex", "--status", "s").stdout)

    def test_launch_reports_events_and_reply_file_survives_early_return(self):
        cls = codex["CodexSession"]
        reply = self.home / "out/reply.md"
        ns = argparse.Namespace(scene=None, sandbox=None, approval=None, model=None, reply=None, status=None,
                                wait=None, watch=None, timeout=2, output=str(reply))

        def observe():
            session = cls(ns, "s")
            session.path = self.path
            with patch("sys.stdout", new_callable=io.StringIO) as out:
                return session.observe(), out.getvalue()

        with patch.object(shared, "STATE_DIR", self.home), patch.object(cls, "locate"):
            session = cls(ns, None)
            with patch.object(session, "start"):
                session.submit(str(self.home), "task")
            shared.save_session_state("s", session.state)
            append(self.path, event("task_started"),
                   item("function_call", name="send_message_to_user_async", call_id="m", arguments='{"message":"notice"}'),
                   item("function_call", name="request_user_input_async", call_id="q", arguments="{}"))
            code, out = observe()
            self.assertEqual((code, "MESSAGE_ID=m" in out), (0, True))
            code, out = observe()
            self.assertEqual((code, "QUESTION_ID=q" in out), (20, True))
            # Another process without -o collects the result.
            ns.watch, ns.output = "s", None
            append(self.path, event("task_complete", last_agent_message="full answer"))
            code, out = observe()
            self.assertEqual((code, reply.read_text()), (0, "full answer"))
            self.assertIn(f"OUTPUT={reply} (11 chars)", out)
            self.assertNotIn("full answer", out)
            reply.unlink()
            reply.parent.rmdir()
            reply.parent.write_text("not a directory")
            self.assertIn("full answer", observe()[1])

    def test_running_status_shows_quiet_time_and_agy_retries(self):
        path = self.home / ".gemini/antigravity-cli/brain/s/.system_generated/logs/transcript_full.jsonl"
        path.parent.mkdir(parents=True)
        state = self.home / ".local/state/agy-worker/s.json"
        state.parent.mkdir(parents=True)
        state.write_text(json.dumps(dict(workdir=str(self.home), token="t", cursor=0, scene=None, before=None)))
        tool = {"type": "PLANNER_RESPONSE", "status": "DONE", "tool_calls": [{"name": "read_file"}]}
        append(path, {"type": "USER_INPUT"}, tool,
               {"type": "ERROR_MESSAGE", "status": "DONE", "error": "API error (attempt 2): stream idle timeout"})
        os.utime(path, (1, 1))
        status = self.cli("agy", "--status", "s").stdout
        self.assertRegex(status, r"STATUS=RUNNING last_tool=read_file quiet=\d{9,}s retry='API error \(attempt 2\)")
        append(path, tool)
        status = self.cli("agy", "--status", "s").stdout
        self.assertRegex(status, r"quiet=\ds")
        self.assertNotIn("retry=", status)

    def test_blocked_is_rechecked_before_a_launch_returns(self):
        ns = argparse.Namespace(status=None, wait=None, watch=None, output=None, timeout=5)
        question = item("function_call", name="request_user_input_async", call_id="q", arguments="{}")
        done = event("task_complete", last_agent_message="done")
        with patch.object(shared, "STATE_DIR", self.home), patch("sys.stdout", new_callable=io.StringIO) as out:
            for second, rows, code, expected in (
                    ("working", [None, done], 0, "done"),
                    ("blocked", [None], 0, "STATUS=BLOCKED"),
                    ("blocked", [question], 20, "QUESTION_ID=q")):
                shared.save_session_state("s", dict(token="t", workdir=str(self.home), cursor=0, scene=None,
                                                    before=None, herdr={"pane": "p"}))
                self.path.write_text(json.dumps(event("task_started")) + "\n")
                session = codex["CodexSession"](ns, "s")
                session.path = self.path
                steps = iter(rows)
                panes = [{"agent_status": status, "pane_id": "p"} for status in ("blocked", second)]
                with patch.object(shared.time, "sleep",
                                  side_effect=lambda _: append(self.path, *filter(None, [next(steps)]))), \
                        patch.object(shared.herdr, "subscribe", return_value=None), \
                        patch.object(shared.herdr, "pane_info", side_effect=panes):
                    self.assertEqual(session.observe(), code)
                self.assertIn(expected, out.getvalue())

    def test_npm_wrapper_counts_as_the_agent(self):
        state = dict(pid=42, herdr={"pane": "p"})
        for comm, args, expected in (("codex", "codex -s read-only", "pane"),
                                     ("MainThread", "node /n/bin/codex resume s", "pane"),
                                     ("node", "node /n/bin/other codex", None),
                                     ("vim", "vim codex", None)):
            replies = [argparse.Namespace(stdout=comm + "\n"), argparse.Namespace(stdout=args + "\n")]
            with patch.object(shared, "AGENT_BIN", "codex"), patch.object(shared.subprocess, "run", side_effect=replies), \
                    patch.object(shared.herdr, "check_binding", return_value="pane"):
                self.assertEqual(shared.bound_pane("s", state), expected)

    def test_stop_only_ends_the_bound_process(self):
        state = dict(workdir=str(self.home), pid=42, terminal_id="t", herdr={"pane": "p"})
        ns = argparse.Namespace()
        with patch.object(shared, "STATE_DIR", self.home), patch.object(shared, "stop_process") as stop, \
                patch("sys.stdout", new_callable=io.StringIO) as out:
            shared.save_session_state("s", state)
            session = codex["CodexSession"](ns, "s")
            for alive, pane in ((False, {}), (True, None)):
                with patch.object(shared, "is_pid_alive", return_value=alive), \
                        patch.object(shared, "bound_pane", return_value=pane), self.assertRaises(SystemExit):
                    session.stop()
            stop.assert_not_called()
            with patch.object(shared, "is_pid_alive", side_effect=[True, False]), \
                    patch.object(shared, "bound_pane", return_value={"pane_id": "p"}):
                self.assertEqual(session.stop(), 0)
            stop.assert_called_once_with(42)
            self.assertIn("STATUS=STOPPED", out.getvalue())
        self.assertEqual(self.cli("codex", "--stop", "s").returncode, 5)

    def test_opencode_stop_interrupts_the_service_before_closing(self):
        with patch.object(shared, "STATE_DIR", self.home), patch.object(shared, "stop_process") as stop, \
                patch.object(shared, "is_pid_alive", side_effect=[True, True, False]), \
                patch.object(shared, "bound_pane", return_value={"pane_id": "p"}), \
                patch.object(shared.Session, "binding_error", return_value=None), \
                patch.object(shared.subprocess, "run") as run, patch("sys.stdout", new_callable=io.StringIO), \
                patch("sys.stderr", new_callable=io.StringIO):
            shared.save_session_state("s", dict(workdir=str(self.home), pid=42, herdr={"pane": "p"}))
            session = opencode["OpenCodeSession"](argparse.Namespace(), "s")
            run.return_value = argparse.Namespace(returncode=1, stderr="offline")
            with self.assertRaises(SystemExit):
                session.stop()
            stop.assert_not_called()
            run.return_value = argparse.Namespace(returncode=0)
            self.assertEqual(session.stop(), 0)
            stop.assert_called_once_with(42)
            self.assertEqual(run.call_args.args[0][-1], "/api/session/s/interrupt")

    def test_addressed_reply_only_clears_its_question(self):
        cls = codex["CodexSession"]
        ns = argparse.Namespace(scene=None, reply="s", timeout=2, status=None, wait=None,
                                sandbox=None, approval=None, model=None, question_id=None)
        append(self.path, *(item("function_call", name="request_user_input_async", call_id=q) for q in ("a", "b")))

        def send(state, sid, *, text, answering):
            append(self.path, item("message", role="user", content=[dict(type="input_text", text=text)]))
            return True

        with patch.object(shared, "STATE_DIR", self.home), patch.object(shared, "find_session_process",
                return_value=(os.getpid(), "tab")), patch.object(cls, "locate", return_value=str(self.home)), \
                patch.object(shared.herdr, "send", side_effect=send) as sent, \
                patch("sys.stdout", new_callable=io.StringIO) as out:
            shared.save_session_state("s", dict(workdir=str(self.home), pid=os.getpid(), terminal_id="tab",
                                      herdr={"socket":"/original", "pane":"w1:p1"}, token="turn", settings=cls.defaults, cursor=0, delivered=["a"], sent=[]))
            session = cls(ns, "s")
            session.path = self.path
            for ns.question_id in (None, "stale"):
                with self.assertRaises(SystemExit):
                    session.submit(None, "no")
            ns.question_id = "b"
            session.submit(None, "yes")
            self.assertEqual(session.observe(), 0)
            self.assertIn("STATUS=REPLIED", out.getvalue())
            self.assertEqual(session.poller()()[2], "a")
            self.assertEqual(shared.load_session_state("s")["delivered"], ["a"])
            with self.assertRaises(SystemExit):
                session.submit(None, "again")
            append(self.path, event("task_complete", last_agent_message="done"))
            ns.question_id = "a"
            with self.assertRaises(SystemExit):
                session.submit(None, "too late")
            sent.assert_called_once()
            self.assertEqual(sent.call_args.args[0]["herdr"]["pane"], "w1:p1")
            self.assertEqual(sent.call_args.args[1], "s")
            self.assertEqual(sent.call_args.kwargs, dict(text="[delegation-reply:b] yes", answering=True))

    def test_reply_timeout_survives_restart_and_late_ack(self):
        cls = codex["CodexSession"]
        ns = argparse.Namespace(scene=None, reply="s", timeout=10, status=None, wait=None,
                                sandbox=None, approval=None, model=None, question_id=None)
        append(self.path, item("function_call", name="request_user_input_async", call_id="q"))
        with patch.object(shared, "STATE_DIR", self.home), patch.object(shared, "find_session_process",
                return_value=(42, "t")), patch.object(cls, "locate", return_value=str(self.home)), \
                patch.object(shared.herdr, "send", side_effect=[shared.herdr.NotSent(), TimeoutError()]) as send:
            old = dict(workdir=str(self.home), pid=42, terminal_id="t", herdr={}, token="old",
                       settings=cls.defaults, cursor=0, sent=[], delivered=["q"])
            shared.save_session_state("s", old)
            session = cls(ns, "s")
            session.path = self.path
            with self.assertRaises(shared.herdr.NotSent):
                session.submit(None, "yes")
            self.assertEqual(shared.load_session_state("s"), old)
            session.submit(None, "yes")
            self.assertEqual(shared.load_session_state("s"), dict(old, sent=["q"]))
            with patch.object(shared.time, "monotonic", side_effect=[0, 5]), self.assertRaises(SystemExit) as err:
                session.observe()
            self.assertEqual(err.exception.code, 1)
            retry = cls(ns, "s")
            retry.path = self.path
            with self.assertRaises(SystemExit):
                retry.submit(None, "yes")
            self.assertEqual(send.call_count, 2)
            append(self.path, item("message", role="user", content="[delegation-reply:q] yes"))
            with patch("sys.stdout", new_callable=io.StringIO) as out:
                self.assertEqual(session.observe(), 0)
                self.assertIn("STATUS=REPLIED", out.getvalue())

    def test_live_resume_lost_ack_keeps_new_cursor_until_result_collected(self):
        cls = codex["CodexSession"]
        ns = argparse.Namespace(scene=None, reply=None, timeout=10, status=None, wait=None, close=False,
                                sandbox=None, approval=None, model=None, output=None)
        append(self.path, event("task_complete", last_agent_message="old"))
        with patch.object(shared, "STATE_DIR", self.home), patch.object(shared, "find_session_process",
                return_value=(os.getpid(), "t")), patch.object(cls, "locate", return_value=str(self.home)), \
                patch.object(shared.herdr, "send", side_effect=TimeoutError()) as send:
            shared.save_session_state("s", dict(workdir=str(self.home), pid=os.getpid(), terminal_id="t",
                                      herdr={"pane": "p"}, token="old", settings=cls.defaults, cursor=0))
            session = cls(ns, "s")
            session.path = self.path
            session.submit(str(self.home), "next")
            self.assertEqual(shared.load_session_state("s")["cursor"], self.path.stat().st_size)
            with patch.object(shared.time, "monotonic", side_effect=[0, 5]), self.assertRaises(SystemExit) as err:
                session.observe()
            self.assertEqual(err.exception.code, 1)
            ns.status = "s"
            probe = cls(ns, "s")
            probe.path = self.path
            with patch("sys.stderr", new_callable=io.StringIO) as err, self.assertRaises(SystemExit):
                probe.observe()
            self.assertIn("STATUS=UNCONFIRMED", err.getvalue())
            ns.status = None
            append(self.path, event("task_started"), event("task_complete", last_agent_message="new"))
            retry = cls(ns, "s")
            retry.path = self.path
            with self.assertRaises(SystemExit) as err:
                retry.submit(str(self.home), "next")
            self.assertEqual(err.exception.code, 21)
            send.assert_called_once()
            ns.wait = "s"
            with patch("sys.stdout", new_callable=io.StringIO) as out:
                self.assertEqual(retry.observe(), 0)
                self.assertIn("new", out.getvalue())
            self.assertNotIn("pending_input", shared.load_session_state("s"))

    def test_watcher_rechecks_delivered_ids_and_turn_under_lock(self):
        with patch.object(shared, "STATE_DIR", self.home):
            shared.save_session_state("s", {"token": "current"})
            first, second = (shared.Session(None, "s") for _ in range(2))
            first.events = second.events = {"a": ("needs_input", "one"), "b": ("message", "two")}
            self.assertEqual(list(first.claim_events()), ["a"])
            self.assertEqual(list(second.claim_events()), ["b"])
            shared.save_session_state("s", {"token": "next"})
            with self.assertRaises(SystemExit) as caught:
                first.claim_events()
            self.assertEqual(caught.exception.code, 21)
            self.assertEqual(shared.load_session_state("s"), {"token": "next"})

    def test_reopen_monitors_trust_until_this_turn_starts(self):
        ns = argparse.Namespace(status=None, wait=None, timeout=3, output=None, close=False)
        append(self.path, event("task_complete", last_agent_message="earlier"))
        cursor = self.path.stat().st_size
        with patch.object(shared, "STATE_DIR", self.home), patch("sys.stdout", new_callable=io.StringIO):
            shared.save_session_state("s", dict(token="t", workdir=str(self.home), cursor=cursor, scene=None,
                                                before=None, herdr={"pane": "w1:p1", "socket": "unused"}))
            session = codex["CodexSession"](ns, "s")
            session.path = self.path
            pid = self.home / "pid"
            pid.write_text(str(os.getpid()))
            self.assertTrue(session.discover_session(pid, None))
            steps = iter([event("task_started"), event("task_complete", last_agent_message="done")])
            with patch.object(session.startup, "check") as check, \
                    patch.object(shared.time, "sleep", side_effect=lambda _: append(self.path, next(steps))):
                self.assertEqual(session.observe(), 0)
            check.assert_called_once_with(session.state, "s")
            self.assertIsNone(session.startup)
            self.assertIsNone(shared.Session(ns, "s").startup)

    def test_parallel_readers_wait_for_each_other_at_turn_end(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event

        ns = argparse.Namespace(status=None, wait="s", timeout=2, output=None, close=False)
        with patch.object(shared, "STATE_DIR", self.home), patch("sys.stdout", new_callable=io.StringIO):
            shared.save_session_state("s", dict(token="turn", cursor=0, scene="work", before={}, workdir=str(self.home)))
            session = codex["CodexSession"](ns, "s")
            ready = Event()
            with patch.object(session, "locate"), patch.object(session, "poller", return_value=lambda: ("complete", "ok", None)), \
                    patch.object(shared, "audit", side_effect=lambda *args: ready.set() or []), ThreadPoolExecutor(1) as pool:
                with shared.session_lock("s"):
                    result = pool.submit(session.observe)
                    self.assertTrue(ready.wait(2))
                    shared.save_session_state("s", dict(session.state, delivered=["earlier"]))
                self.assertEqual(result.result(timeout=2), 0)
            self.assertEqual(shared.load_session_state("s")["delivered"], ["earlier"])

    def test_only_one_observer_closes_a_completed_turn(self):
        from concurrent.futures import ThreadPoolExecutor

        cls = codex["CodexSession"]
        append(self.path, event("task_started"), event("task_complete", last_agent_message="done"))
        state = dict(workdir=str(self.home), pid=42, terminal_id="t", token="turn", cursor=0,
                     scene=None, before=None, auto_close=True, herdr={"pane": "p"})

        def observe(action):
            ns = argparse.Namespace(status=None, wait=None, watch=None, output=None, timeout=2)
            setattr(ns, action, "s")
            session = cls(ns, "s")
            session.path = self.path
            return session.observe()

        with patch.object(shared, "STATE_DIR", self.home), patch.object(cls, "locate"), \
                patch.object(shared, "bound_pane", return_value={"agent_status": "working"}), \
                patch.object(shared.herdr, "check_binding", return_value={"agent_status": "done"}) as recheck, \
                patch.object(shared, "is_pid_alive", return_value=True), patch.object(shared, "stop_process") as stop, \
                patch("sys.stdout", new_callable=io.StringIO), ThreadPoolExecutor(2) as pool:
            shared.save_session_state("s", state)
            self.assertEqual(observe("status"), 0)
            stop.assert_not_called()
            self.assertEqual(list(pool.map(observe, ("wait", "watch"))), [0, 0])
            self.assertEqual(observe("wait"), 0)
            recheck.assert_called_once()
            stop.assert_called_once_with(42)
            self.assertNotIn("auto_close", shared.load_session_state("s"))

    def test_cleanup_preserves_takeover_background_work_and_final_output(self):
        cls = claude["ClaudeSession"]
        ns = argparse.Namespace(status=None, wait=None, timeout=2, output=self.home / "answer")
        answer = {"type": "assistant", "message": {"content": [{"type": "text", "text": "delegated"}]}}
        end = {"type": "system", "subtype": "stop_hook_summary"}
        manual = {"type": "user", "message": {"content": "take over"}}
        background = {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Bash", "input": {"run_in_background": True}}]}}
        with patch.object(shared, "STATE_DIR", self.home), patch.object(shared, "is_pid_alive", return_value=True), \
                patch.object(shared, "stop_process") as stop, patch("sys.stdout", new_callable=io.StringIO):
            for case in ("takeover", "background", "switched", "offline", "blocked"):
                with self.subTest(case=case):
                    self.path.write_text("")
                    if case == "background":
                        append(self.path, background)
                    append(self.path, answer, end)
                    if case == "takeover":
                        append(self.path, manual, answer, end)
                    shared.save_session_state("s", dict(workdir=str(self.home), pid=42, terminal_id="t",
                                              token="t", cursor=0, before=None, scene=None, auto_close=True))
                    session = cls(ns, "s")
                    session.path = self.path
                    pane = {"agent_status": "blocked" if case == "blocked" else "idle"}
                    with patch.object(shared, "bound_pane", return_value=pane,
                                      side_effect=OSError("offline") if case == "offline" else None), \
                            patch.object(session, "binding_error", return_value=case == "switched"):
                        self.assertEqual(session.observe(), 0)
                    self.assertEqual(ns.output.read_text(), "delegated")
                    ns.output.unlink()
                    stop.assert_not_called()

    def test_claude_tool_result_clears_only_matching_question(self):
        append(self.path, {"type": "assistant", "message": {"content": [
            dict(type="tool_use", name="AskUserQuestion", id=q) for q in ("a", "b")]}})
        turn = claude["ClaudeTurn"](self.path)
        self.assertEqual(turn.poll()[2], "a")
        self.assertEqual(list(turn.events), ["a", "b"])
        append(self.path, {"type": "user", "message": {"content": [dict(type="tool_result", tool_use_id="a")]}})
        self.assertEqual(turn.poll()[2], "b")
        self.assertEqual(list(turn.events), ["b"])

    def test_claude_truncation(self):
        append(self.path, {"type": "assistant", "message": {"stop_reason": "max_tokens",
                          "content": [{"type": "text", "text": "About rate limits"}]}})
        self.assertEqual(claude["ClaudeTurn"](self.path).poll(), ("error", "[max_tokens] About rate limits", None))

    def test_provider_error_hints_keep_error_status(self):
        path = self.home / ".codex/sessions/rollout-s.jsonl"
        path.parent.mkdir(parents=True)
        with patch.object(shared, "STATE_DIR", self.home / ".local/state/codex-worker"):
            shared.save_session_state("s", dict(token="t", cursor=0, scene=None, before=None, workdir=str(self.home)))
        for error, reason in (("unauthorized", "AUTH_REQUIRED"), ("modelNotFound", "MODEL_UNAVAILABLE")):
            path.write_text("")
            append(path, {"type": "session_meta", "payload": {"id": "s", "cwd": str(self.home)}},
                   event("error", message="failed", codex_error_info=error))
            result = self.cli("codex", "--status", "s")
            self.assertEqual(result.returncode, 1)
            self.assertIn("STATUS=ERROR", result.stdout)
            self.assertIn(f"REASON={reason}", result.stderr)

    def test_agy_unknown_directory_and_first_completed_answer(self):
        self.assertEqual(shared.recent_sessions([("x", "", "", 0)], ".", 1), [])
        append(self.path, {"type": "USER_INPUT"}, {"type": "ERROR_MESSAGE", "error": "API error (attempt 1)"},
               {"type": "PLANNER_RESPONSE", "status": "DONE", "content": "first"},
               {"type": "USER_INPUT"}, {"type": "PLANNER_RESPONSE", "status": "DONE", "content": "second"})
        self.assertEqual(agy["AgyTurn"](self.path).poll()[1], "first")

    def test_opencode_replay_stops_at_first_idle(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
        CREATE TABLE session_message(id, session_id, seq, type, data);
        CREATE TABLE session_part(message_id, type, data, time_created, ordinal);
        INSERT INTO session_message VALUES (1,'s',1,'assistant',null),(2,'s',2,'idle','{"outcome":"succeeded"}'),
                                           (3,'s',3,'assistant',null),(4,'s',4,'idle','{"outcome":"succeeded"}');
        INSERT INTO session_part VALUES (1,'text','{"text":"first"}',0,0),(3,'text','{"text":"second"}',0,0);
        """)
        parse = opencode["parse_turn_state"]
        self.assertEqual(parse(db, "s", 0)[1], "first")
        self.assertEqual(parse(db, "s", 2)[1], "second")
        session = opencode["OpenCodeSession"](None, None)
        session.id, session.db = "s", db
        self.assertFalse(session.still_our_turn(parse(db, "s", 0)[2]))
        self.assertTrue(session.still_our_turn(parse(db, "s", 2)[2]))

    def test_opencode_keeps_all_live_forms_until_closed(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
        CREATE TABLE session_message(id, session_id, seq, type, data);
        CREATE TABLE session_part(message_id, type, data, time_created, ordinal, call_id);
        INSERT INTO session_message VALUES (1,'s',1,'assistant',null);
        INSERT INTO session_part VALUES (1,'tool','{"name":"question","state":{"status":"running"}}',0,0,'a'),
                                        (1,'tool','{"name":"question","state":{"status":"pending"}}',0,1,'b');
        """)
        events = {}
        parse = opencode["parse_turn_state"]
        self.assertEqual(parse(db, "s", 0, events)[2], "a")
        self.assertEqual(list(events), ["a", "b"])
        db.execute("DELETE FROM session_part WHERE call_id='a'")
        self.assertEqual(parse(db, "s", 0, events)[2], "b")
        self.assertEqual(list(events), ["b"])

    def test_live_session_without_herdr_binding_cannot_receive_input(self):
        state = {"pid": 102, "terminal_id": "tab"}
        ps = subprocess.CompletedProcess([], 0, "ttys001 /usr/bin/tee")
        with patch.object(shared, "AGENT_BIN", "tee"), patch.object(shared, "is_pid_alive", return_value=True), \
                patch.object(subprocess, "run", return_value=ps):
            self.assertIsNone(shared.find_session_process("s", state))

    def test_agy_last_excludes_unknown_cwd_even_when_invoked_in_target(self):
        db_path = self.home / "summaries.db"
        db = sqlite3.connect(db_path)
        db.execute("CREATE TABLE conversation_summaries(conversation_id,last_modified_time,workspace_uris,title,preview)")
        db.executemany("INSERT INTO conversation_summaries VALUES(?,?,?,?,?)", [
            ("other", "2026-12-16T10:00:00", "[]", "", ""),
            ("right", "2026-12-15T10:00:00", json.dumps([Path.cwd().as_uri()]), "", "")])
        db.commit()
        db.close()
        query = agy["query_sessions"]
        with patch.dict(query.__globals__, SUMMARIES_DB=db_path), patch.object(shared, "STATE_DIR", self.home):
            self.assertEqual(query(".", 1)[0][0], "right")

    def test_same_session_lock_and_last_only_managed_sessions(self):
        with patch.object(shared, "STATE_DIR", self.home):
            with shared.session_lock("same"), self.assertRaises(SystemExit) as error:
                with shared.session_lock("same"):
                    self.fail("concurrent sender entered")
            self.assertEqual(error.exception.code, 21)
            shared.save_session_state("wrong", {"workdir": str(self.home.parent)})
            shared.save_session_state("valid", {"workdir": str(self.home)})
            ns = argparse.Namespace(args=[str(self.home), "next"], last=True, resume=None)
            rows = [("desktop",), ("wrong",), ("valid",)]
            self.assertEqual(shared.read_request(None, ns, lambda *_: rows)[2], "valid")

    def test_target_keeps_workspace_but_audits_nested_repo_and_inherits_on_resume(self):
        repo = self.home / "nested repo"
        subprocess.run(["git", "init", "-q", repo], check=True)
        (repo / "new.py").touch()
        sub = repo / "src"
        sub.mkdir()
        cls = claude["ClaudeSession"]
        argv = ["claude-worker", "--scene", "review", "--target", "nested repo/src", "--task", "fix-1",
                str(self.home), "check"]
        with patch.object(shared, "AGENT_BIN", "claude"), patch.object(shared, "STATE_DIR", self.home / "state"), \
                patch.dict(os.environ, {}, clear=True), patch.object(sys, "argv", argv), \
                patch.object(cls, "locate", return_value=str(self.home)), patch.object(cls, "start") as start, \
                patch.object(shared, "find_session_process", return_value=None), patch("sys.stdout", new_callable=io.StringIO) as out:
            parser = shared.worker_parser()
            parser.add_argument("--permission-mode")
            parser.add_argument("--model")
            ns = shared.parse_args(parser)
            wd, prompt, _ = shared.read_request(parser, ns, None)
            session = cls(ns, None)
            session.submit(wd, prompt)
            self.assertEqual(session.workdir, str(self.home))
            for fragment in (repr(str(repo)), repr(str(sub)), "new.py"):
                self.assertIn(fragment, start.call_args.args[0])
            session.id = "s"
            session.path = self.path
            session.save()
            (repo / "changed.py").touch()
            append(self.path, {"type": "assistant", "message": {"content": [{"type": "text", "text": "ok"}]}},
                   {"type": "system", "subtype": "stop_hook_summary"})
            self.assertEqual(session.observe(), 3)
            self.assertIn("STATUS=CHANGED", out.getvalue())
            ns.target = ns.task = ns.scene = None
            session.submit(wd, "again")
            self.assertEqual(session.state["task"], "fix-1")
            self.assertEqual(session.state["target"], str(sub))
            self.assertIn("changed.py", start.call_args.args[0])
            for key, value in (("target", str(repo)), ("task", "other")):
                setattr(ns, key, value)
                with self.assertRaisesRegex(SystemExit, "2"):
                    session.submit(wd, "conflict")
                setattr(ns, key, None)

    def test_target_without_task_and_first_work_warning(self):
        repo = self.home / "app"
        subprocess.run(["git", "init", "-q", repo], check=True)
        (repo / "draft").touch()
        ns = argparse.Namespace(target="app", scene=None, reply=None, permission_mode=None, model=None)
        session = claude["ClaudeSession"](ns, None)
        with patch.object(session, "start") as start, patch("sys.stderr", new_callable=io.StringIO) as err:
            session.submit(str(self.home), "explain")
            self.assertIn(str(repo), start.call_args.args[0])
            self.assertTrue(session.state["auto_close"])
            self.assertIsNone(session.state["before"])
            self.assertNotIn("task", session.state)
            ns.scene = "work"
            session.submit(str(self.home), "edit")
            session.submit(str(self.home), "again")
            self.assertEqual(err.getvalue().count(f"Pre-existing Git changes in {str(repo)!r} (1)"), 1)

    def test_target_and_task_boundaries(self):
        (self.home / "escape").symlink_to(self.home.parent)
        for path in ("..", "escape", "missing"):
            with self.subTest(path=path), self.assertRaises(SystemExit):
                shared.resolve_target(self.home, path)
        for args in (("--task", "../x"), ("--task", "MixedCase"), ("--status", "s", "--target", "."),
                     ("--reply", "s", "--task", "x"), ("--list", "--target", ".")):
            self.assertEqual(self.cli("claude", *args).returncode, 2)

    def test_cross_worker_task_list_and_last_filter(self):
        target = self.home / "repo"
        target.mkdir()
        state = dict(workdir=str(self.home), target=str(target), task="fix-1", scene="review", title="secret prompt")
        for agent in ("codex", "claude"):
            with patch.object(shared, "STATE_DIR", self.home / f".local/state/{agent}-worker"):
                shared.save_session_state(f"{agent}-one", state)
                shared.save_session_state("other", dict(state, task="fix-2"))
                shared.save_session_state("elsewhere", dict(state, target=str(self.home)))
        result = self.cli("agy", "--list", "--task", "fix-1")
        self.assertEqual(result.returncode, 0, result.stderr)
        for agent in ("codex", "claude"):
            self.assertIn(f"{agent}-worker  {agent}-one", result.stdout)
        self.assertNotIn("secret prompt", result.stdout)
        self.assertNotIn("other", result.stdout)
        ns = argparse.Namespace(args=[str(self.home), "next"], last=True, resume=None, task="fix-1", target="repo")
        with patch.object(shared, "STATE_DIR", self.home / ".local/state/codex-worker"):
            rows = [("other",), ("elsewhere",), ("codex-one",)]
            self.assertEqual(shared.read_request(None, ns, lambda *_: rows)[2], "codex-one")

    def test_review_inherits_settings_and_stops_after_recheck(self):
        ns = argparse.Namespace(scene=None, permission_mode=None, model=None, reply=None)
        session = claude["ClaudeSession"](ns, "unused")
        session.path = self.path
        append(self.path, {"type": "system", "subtype": "stop_hook_summary"})
        session.state = dict(workdir=str(self.home), pid=None, terminal_id=None, cursor=0, scene="review", rounds=1,
                             settings={"permission_mode": "plan", "model": "opus"})
        with patch.object(session, "locate", return_value=str(self.home)), \
                patch.object(shared, "find_session_process", return_value=None), patch.object(session, "start") as start:
            session.submit(str(self.home), "check")
            self.assertIn("按原编号", start.call_args.args[0])
            self.assertEqual(start.call_args.args[1], {"permission_mode": "plan", "model": "opus"})
            with self.assertRaises(SystemExit):
                session.submit(str(self.home), "again")
            start.assert_called_once()

    def test_quota_does_not_retry(self):
        ns = argparse.Namespace(scene=None, permission_mode=None, model=None, reply=None,
                                status=None, wait="unused", timeout=2, close=False, output=None)
        settings = {"permission_mode": "plan", "model": "opus"}
        append(self.path, {"type": "assistant", "isApiErrorMessage": True, "message": {
            "content": [{"type": "text", "text": "usage limit exceeded"}]}})
        with patch.object(shared, "STATE_DIR", self.home), patch("sys.stdout", new_callable=io.StringIO) as stdout:
            shared.save_session_state("unused", dict(workdir=str(self.home), cursor=0, before=None,
                                                     settings=settings, scene=None, token="test"))
            session = claude["ClaudeSession"](ns, "unused")
            session.path = self.path
            with patch.object(session, "locate", return_value=str(self.home)), patch.object(session, "start") as launch:
                self.assertEqual(session.observe(), 1)
                self.assertIn("STATUS=QUOTA", stdout.getvalue())
                with self.assertRaises(SystemExit):
                    session.submit(str(self.home), "retry")
                launch.assert_not_called()

    def test_form_checks_question_and_submits_option_values(self):
        options = [dict(label="A", value="a"), dict(label="B", value="b")]
        form = {"fields": [dict(type="multiselect", title="pick", key="k", options=options)]}
        answer = opencode["form_answer"]
        self.assertEqual(answer(form, [{"question": "pick"}], "1,B"), {"k": ["a", "b"]})
        with self.assertRaises(SystemExit):
            answer(form, [{"question": "different"}], "1")

    def test_opencode_validates_before_recording_and_keeps_uncertain_post(self):
        cls = opencode["OpenCodeSession"]
        ns = argparse.Namespace(scene=None, reply="s", question_id="q", timeout=10, wait=None, status=None,
                                no_auto=None)
        form = dict(id="f", sessionID="s", fields=[dict(type="string", key="k", title="pick",
                    options=[dict(label="Yes", value="y")])])
        get = subprocess.CompletedProcess([], 0, json.dumps({"data": [form]}))
        body = json.dumps({"questions": [{"question": "pick"}]})
        with patch.object(shared, "STATE_DIR", self.home), patch.object(shared, "find_session_process",
                return_value=(42, "t")), patch.object(cls, "locate", return_value=str(self.home)), \
                patch.object(subprocess, "run", side_effect=[get, get, subprocess.TimeoutExpired("POST", 10)]) as api:
            old = dict(workdir=str(self.home), pid=42, terminal_id="t", herdr={}, token="old",
                       settings=cls.defaults, cursor=0, sent=[])
            shared.save_session_state("s", old)
            session = cls(ns, "s")
            session.events = {"q": ("needs_input", body)}
            session.poller = lambda: lambda: ("needs_input", body, "q")
            with self.assertRaises(SystemExit) as err:
                session.submit(None, "invalid")
            self.assertEqual(err.exception.code, 2)
            self.assertEqual(shared.load_session_state("s"), old)
            session.submit(None, "Yes")
            self.assertEqual(api.call_args.args[0][2], "POST")
            self.assertEqual(shared.load_session_state("s")["sent"], ["q"])
            with patch.object(shared.time, "monotonic", side_effect=[0, 5]), self.assertRaises(SystemExit) as err:
                session.observe()
            self.assertEqual(err.exception.code, 1)

    def test_agy_picker_and_pending_question_after_restart(self):
        question = {"options": ["A", "B"], "is_multi_select": True}
        keys = agy["answer_keys"]([question], "1,B")
        self.assertEqual(keys, [("key", k) for k in ("space", "arrowDown", "space", "enter")])
        append(self.path, {"type": "USER_INPUT"},
               {"type": "PLANNER_RESPONSE", "status": "DONE", "step_index": 4,
                "tool_calls": [{"name": "ask_question", "args": {"questions": [question]}}]})
        turn = agy["AgyTurn"](self.path)
        self.assertEqual(turn.poll()[2], 4)
        self.assertEqual(list(turn.events), ["4"])
        append(self.path, {"type": "PLANNER_RESPONSE", "status": "DONE", "content": "answer"})
        self.assertEqual(turn.poll()[1], "answer")
        self.assertFalse(turn.events)

    def test_listing_uses_native_names_and_shared_skills_without_a_server(self):
        (self.home / ".agents/skills/shared").mkdir(parents=True)
        commands = self.home / ".claude/commands"
        commands.mkdir(parents=True)
        (commands / "review.md").write_text("Review")
        self.assertIn("/review  ", self.cli("claude", "--skills").stdout)
        for agent, prefix in (("codex", "$"), ("claude", "/"), ("opencode", ""), ("agy", "")):
            with self.subTest(agent=agent):
                result = self.cli(agent, "--skills")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(prefix + "shared  ", result.stdout)
                empty = self.cli(agent, "--list", str(self.home))
                self.assertEqual(empty.returncode, 0, empty.stderr)
                self.assertIn("sessions found", empty.stdout)

    def test_shared_skill_links_keep_distinct_sources_and_aliases(self):
        a, b = self.home / "local", self.home / "shared"
        a.mkdir()
        b.mkdir()
        (a / "delegation").mkdir()
        (b / "delegation").symlink_to(a / "delegation")
        (b / "alias").symlink_to(a / "delegation")
        (a / "other").mkdir()
        (b / "other").mkdir()
        self.assertEqual(list(shared.visible_entries(a, b)),
                         [a / "delegation", a / "other", b / "alias", b / "other"])

    def test_codex_shortcuts_reach_herdr_launch(self):
        cls = codex["CodexSession"]
        for flag, sandbox in (("--readonly", "read-only"), ("--full", "danger-full-access")):
            argv = ["codex-worker", flag, str(self.home), "task"]
            with self.subTest(flag=flag), patch.object(sys, "argv", argv), \
                    patch.object(shared, "AGENT_BIN", "codex"), patch.dict(os.environ, {}, clear=True), \
                    patch.dict(cls.start.__globals__, snapshot_rollout_files=set), \
                    patch.object(cls, "launch") as launch, patch.object(cls, "observe", return_value=0):
                self.assertEqual(codex["main"](), 0)
                command = launch.call_args.args[2]
                self.assertEqual(command[:4], ["codex", "--no-daemon", "-s", sandbox])

    def test_research_reaches_each_worker_without_launching(self):
        for agent, mod, cls, expected in (
            ("opencode", opencode, "OpenCodeSession", {"no_auto": False}),
            ("codex", codex, "CodexSession", {"sandbox": "read-only"}),
            ("claude", claude, "ClaudeSession", {"permission_mode": None}),
            ("agy", agy, "AgySession", {"mode": None}),
        ):
            argv = [agent + "-worker", "--scene", "research", str(self.home), "Compare APIs"]
            with self.subTest(agent=agent), patch.object(sys, "argv", argv), \
                    patch.object(shared, "AGENT_BIN", agent), patch.dict(os.environ, {}, clear=True), \
                    patch.object(mod[cls], "start") as start, patch.object(mod[cls], "observe", return_value=0):
                self.assertEqual(mod["main"](), 0)
                prompt, settings = start.call_args.args
                self.assertEqual(prompt, brief("research", "Compare APIs", None, False))
                self.assertTrue(expected.items() <= settings.items())

    def test_claude_permission_mode_launch_commands(self):
        cls = claude["ClaudeSession"]
        for scene in ("consult", "review", "research", "plan"):
            argv = ["claude-worker", "--scene", scene, str(self.home), "Check UI"]
            with self.subTest(read_only_scene=scene), patch.object(sys, "argv", argv), \
                    patch.object(shared, "AGENT_BIN", "claude"), patch.dict(os.environ, {}, clear=True), \
                    patch.object(cls, "launch") as launch, patch.object(cls, "observe", return_value=0):
                self.assertEqual(claude["main"](), 0)
                command = launch.call_args.args[2]
                self.assertEqual(command[0], "claude")
                self.assertNotIn("--permission-mode", command)

        for extra, expected_mode in (
            (["--scene", "consult", "--permission-mode", "plan"], "plan"),
            (["--scene", "work"], "bypassPermissions"),
            ([], "bypassPermissions"),
        ):
            argv = ["claude-worker", *extra, str(self.home), "Task"]
            with self.subTest(extra=extra), patch.object(sys, "argv", argv), \
                    patch.object(shared, "AGENT_BIN", "claude"), patch.dict(os.environ, {}, clear=True), \
                    patch.object(cls, "launch") as launch, patch.object(cls, "observe", return_value=0):
                self.assertEqual(claude["main"](), 0)
                command = launch.call_args.args[2]
                self.assertEqual(command[:3], ["claude", "--permission-mode", expected_mode])

        append(self.path, {"type": "user", "cwd": str(self.home), "message": {"content": "old"}})
        for saved_mode, expected_prefix in (
            (None, ["claude", "--resume", "sid-default"]),
            ("plan", ["claude", "--permission-mode", "plan", "--resume", "sid-plan"]),
        ):
            sid = expected_prefix[-1]
            with self.subTest(saved_mode=saved_mode), patch.object(shared, "STATE_DIR", self.home), \
                    patch.object(shared, "AGENT_BIN", "claude"), patch.dict(os.environ, {}, clear=True), \
                    patch.object(sys, "argv", ["claude-worker", "--resume", sid, str(self.home), "Follow up"]), \
                    patch.dict(cls.locate.__globals__, find_jsonl_for_session=lambda _: self.path), \
                    patch.object(shared, "find_session_process", return_value=None), \
                    patch.object(cls, "launch") as launch, patch.object(cls, "observe", return_value=0):
                shared.save_session_state(sid, dict(workdir=str(self.home), cursor=0, scene="consult", rounds=1,
                                                    settings={"permission_mode": saved_mode, "model": None}))
                self.assertEqual(claude["main"](), 0)
                self.assertEqual(launch.call_args.args[2], expected_prefix)

    def test_untracked_and_already_dirty_files(self):
        subprocess.run(["git", "init", "-q", self.home], check=True)
        self.path.write_text("old")
        before = snapshot(self.home)
        self.assertIn(self.path.name, brief("review", "task", before, False))
        self.path.write_text("modified")
        (self.home / "new.py").touch()
        report = audit("review", before, self.home)
        self.assertIn(self.path.name, report[0])
        self.assertIn("new.py", report[0])
        self.assertEqual(audit("research", before, self.home), report)
        self.assertFalse(audit("work", before, self.home))


if __name__ == "__main__":
    unittest.main()
