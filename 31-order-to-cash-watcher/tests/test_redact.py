"""Secrets never leave the process: every output path shows *** in place of a token (playbook point 4).

Record text is third-party content and can quote a token back. These tests plant both of seat 31's
tokens in a customer name: the one the run uses (AGENTSWITCH_TOKEN) and one it doesn't (TOKEN, the
other system's), then check every place text leaves the process: stdout, stderr, the report pair,
the drafts review pair, a draft's arguments, a recording and results.json. Made-up values only.
"""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from o2c import redact as r
from o2c.client import McpError, RecordingClient, platform_failure
from o2c.drafts import DraftWriter
from o2c.output import safe_console, write_pair
from o2c.suite import write_results
from tests.test_harness_contract import TOKEN, FakePlatform, order, uuid

SEAT = Path(__file__).resolve().parent.parent
OTHER = "synthetic-other-system-token-91c2"          # set as TOKEN; this run never uses it
PLANTED = f"Larchmont {TOKEN} Pumps {OTHER} Ltd"
SECRETS_ENV = {"AGENTSWITCH_TOKEN": TOKEN, "TOKEN": OTHER}


class SecretNames(unittest.TestCase):
    def test_secret_named_variables(self):
        for name in ("TOKEN", "AGENTSWITCH_TOKEN", "AS_TOKEN", "AGENTSWITCH_KEYSTONE_TOKEN", "O2C_PASSWORD",
                     "OPENAI_API_KEY", "EA_LLM_KEY", "AWS_ACCESS_KEY", "SSH_PRIVATE_KEY", "CLIENT_SECRET",
                     "agentswitch_token"):
            self.assertTrue(r.is_secret_var(name), name)
        # Ordinary names that end like a secret: masking their values could change an order id in the answer.
        for name in ("AGENTSWITCH_BASE_URL", "AGENTSWITCH_INSTANCE", "AGENTSWITCH_RUN_ID", "O2C_DAYS", "PWD",
                     "MONKEY", "TOKENS", "KEYSTONE_URL", "PATH", "SORT_KEY", "PRIMARY_KEY", "CACHE_KEY", "KEY"):
            self.assertFalse(r.is_secret_var(name), name)

    def test_values_come_from_every_secret_variable_used_or_not(self):
        env = {**SECRETS_ENV, "AGENTSWITCH_BASE_URL": "http://x.invalid", "EMPTY_TOKEN": ""}
        self.assertEqual(r.secrets_from_env(env), {TOKEN, OTHER})


class Redact(unittest.TestCase):
    def test_every_secret_is_replaced(self):
        self.assertEqual(r.redact(f"a {TOKEN} b {OTHER} c {TOKEN}", {TOKEN, OTHER}), "a *** b *** c ***")

    def test_longest_first_so_a_secret_inside_another_is_replaced_whole(self):
        inner, outer = "abcdefgh12", "xx-abcdefgh12-yy"
        self.assertEqual(r.redact(f"{outer} {inner}", {inner, outer}), "*** ***")

    def test_a_value_with_stray_whitespace_is_also_replaced_stripped(self):
        self.assertEqual(r.redact(f"Bearer {TOKEN}", {f" {TOKEN}\n"}), "Bearer ***")

    def test_short_values_are_not_treated_as_secrets(self):
        self.assertEqual(r.redact("about ab, abcdefg", {"ab", "abcdefg"}), "about ab, abcdefg")
        self.assertEqual(r.MIN_SECRET_LENGTH, 8)

    def test_none_and_non_text(self):
        self.assertEqual(r.redact(None, {TOKEN}), "")
        self.assertEqual(r.redact(12345678, {"12345678"}), "***")

    def test_json_like_values_keys_included(self):
        value = {"a": [TOKEN, {"b": f"x{OTHER}"}], OTHER: 3, "n": 1.5, "t": True, 7: None}
        self.assertEqual(r.redact_value(value, {TOKEN, OTHER}),
                         {"a": ["***", {"b": "x***"}], "***": 3, "n": 1.5, "t": True, 7: None})

    def test_defaults_to_the_environment_read_at_each_call(self):
        with mock.patch.dict(os.environ, SECRETS_ENV):
            self.assertEqual(r.redact(PLANTED), "Larchmont *** Pumps *** Ltd")
        with mock.patch.dict(os.environ, {"AGENTSWITCH_TOKEN": "a-token-loaded-later-5e"}):
            self.assertEqual(r.redact("x a-token-loaded-later-5e"), "x ***")


class Streams(unittest.TestCase):
    def test_safe_console_wraps_stdout_and_stderr_once(self):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, SECRETS_ENV), mock.patch.object(sys, "stdout", out), \
                mock.patch.object(sys, "stderr", err):
            safe_console()
            safe_console()   # a second call doesn't wrap twice
            self.assertIsInstance(sys.stdout, r.RedactingStream)
            self.assertNotIsInstance(sys.stdout._stream, r.RedactingStream)
            print("name:", PLANTED, TOKEN, sep=" ")
            print(f"error: {OTHER}", file=sys.stderr, flush=True)
            self.assertEqual(sys.stdout.write(TOKEN), len(TOKEN))   # a text stream returns the length given
            self.assertIs(sys.stdout.getvalue.__self__, out)         # everything else is the stream's
        self.assertEqual(out.getvalue(), "name: Larchmont *** Pumps *** Ltd ***\n***")
        self.assertEqual(err.getvalue(), "error: ***\n")

    def test_20000_lines_stay_fast(self):
        # Latency guard (playbook 20): the wrapper reads the secrets once, not at every write.
        sink = io.StringIO()
        with mock.patch.dict(os.environ, SECRETS_ENV):
            stream = r.RedactingStream(sink)
            started = time.perf_counter()
            for i in range(20000):
                print(uuid(i), file=stream)
            elapsed = time.perf_counter() - started
        self.assertLess(elapsed, 1.0)
        self.assertEqual(len(sink.getvalue().splitlines()), 20000)

    def test_the_stream_checks_fail_when_redaction_is_off(self):
        # Fault injection: with no secrets found, each stream check must fail.
        for test in (self.test_safe_console_wraps_stdout_and_stderr_once,
                     self.test_a_platform_failure_line_quoting_a_token_is_masked):
            with self.subTest(test=test.__name__), mock.patch.object(r, "secrets_from_env", lambda env=None: set()):
                with self.assertRaises(AssertionError):
                    test()

    def test_a_platform_failure_line_quoting_a_token_is_masked(self):
        err = io.StringIO()
        with mock.patch.dict(os.environ, SECRETS_ENV), mock.patch.object(sys, "stderr", err), \
                mock.patch.object(sys, "stdout", io.StringIO()):
            safe_console()
            with self.assertRaises(SystemExit):
                platform_failure("o2c", McpError(f"Invoice.list: server said token {TOKEN} is for {OTHER}"))
        self.assertIn("server said token *** is for ***", err.getvalue())
        self.assertNotIn(TOKEN, err.getvalue())


class Files(unittest.TestCase):
    """In-process: each file and write path, one by one. The fault-injection test switches redaction off."""

    def setUp(self):
        patcher = mock.patch.dict(os.environ, SECRETS_ENV)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def assert_clean(self, text, where):
        self.assertNotIn(TOKEN, text, where)
        self.assertNotIn(OTHER, text, where)
        self.assertIn("***", text, where)

    def test_report_and_review_pairs(self):
        write_pair(self.dir, "t-2026-11-15", json.dumps({"customer": PLANTED}), f"| {PLANTED} |")
        self.assert_clean((self.dir / "t-2026-11-15.md").read_text(encoding="utf-8"), "markdown")
        text = (self.dir / "t-2026-11-15.json").read_text(encoding="utf-8")
        self.assert_clean(text, "json")
        self.assertEqual(json.loads(text), {"customer": "Larchmont *** Pumps *** Ltd"})

    def test_results_json(self):
        path = self.dir / "results.json"
        write_results(path, {"tasks": [{"id": "t5", "evidence": f"customer {PLANTED}"}]})
        self.assert_clean(path.read_text(encoding="utf-8"), "results.json")

    def test_draft_arguments(self):
        sent = []

        class Stub:
            def _rpc(self, method, params):
                sent.append(params)
                return {"structuredContent": {"id": "m1"}}

        writer = DraftWriter(Stub(), {"id": "mb", "email": "ar@seat31.invalid", "company_id": "CO"})
        writer.create({"to": "ap@larchmont.invalid", "subject": f"Overdue: {PLANTED}",
                       "body_text": f"Dear {PLANTED},\n"})
        self.assert_clean(json.dumps(sent), "EmailMessage.create arguments")

    def test_recording(self):
        platform = FakePlatform({"SalesOrder": [order(1, _party_id_display=PLANTED)]})
        self.addCleanup(platform.close)
        client = RecordingClient(self.dir / "rec", base_url=platform.url, token=TOKEN)
        client.list_all("SalesOrder")
        text = (self.dir / "rec" / "calls.jsonl").read_text(encoding="utf-8")
        self.assert_clean(text, "calls.jsonl")
        for line in text.splitlines():
            json.loads(line)   # still valid JSON lines

    def run_task_command(self, module):
        """A task command's main() with --out, its tasks replaced by one result quoting both tokens."""
        path = self.dir / f"{module.__name__}.json"
        result = [{"id": "t5", "passed": True, "score": 1.0, "evidence": f"customer {PLANTED}"}]
        out = io.StringIO()
        argv = [module.__name__, "--instance", "synthetic", "--date", "2026-11-15", "--out", str(path)]
        with mock.patch.object(sys, "argv", argv), mock.patch.object(module, "Client", lambda: object()), \
                mock.patch.object(module, "run", lambda *a, **k: result), mock.patch.object(sys, "stdout", out), \
                mock.patch.object(sys, "stderr", io.StringIO()), self.assertRaises(SystemExit):
            module.main()
        self.assert_clean(path.read_text(encoding="utf-8"), f"{module.__name__} --out")
        self.assert_clean(out.getvalue(), f"{module.__name__} stdout")

    def test_task_commands_out_files(self):
        from o2c import tasks_orders, tasks_payments
        for module in (tasks_orders, tasks_payments):   # no subTest: the fault-injection test needs a raise
            self.run_task_command(module)

    def test_the_file_checks_fail_when_redaction_is_off(self):
        # Fault injection: with no secrets found, every check above must fail.
        for test in (self.test_report_and_review_pairs, self.test_results_json, self.test_draft_arguments,
                     self.test_recording, self.test_task_commands_out_files):
            with self.subTest(test=test.__name__), mock.patch.object(r, "secrets_from_env", lambda env=None: set()):
                with self.assertRaises(AssertionError):
                    test()


class EndToEnd(unittest.TestCase):
    """The real commands in a subprocess against the fake platform, both tokens in the environment."""

    def setUp(self):
        self.platform = FakePlatform({"SalesOrder": [order(1, _party_id_display=PLANTED), order(2)],
                                      "Invoice": [], "Payment": [], "Party": [], "Company": []})
        self.addCleanup(self.platform.close)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def run_seat(self, module, *args, env_extra=None):
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": os.environ.get("HOME", "/tmp"),
               "AGENTSWITCH_BASE_URL": self.platform.url, "AGENTSWITCH_INSTANCE": "synthetic",
               "PYTHONPATH": str(SEAT), **SECRETS_ENV, **(env_extra or {})}
        p = subprocess.run([sys.executable, "-m", module, "--date", "2026-11-15", *args], cwd=SEAT, env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")

    def assert_clean(self, text, where):
        self.assertNotIn(TOKEN, text, where)
        self.assertNotIn(OTHER, text, where)

    def test_report_markdown_on_stdout(self):
        code, out, err = self.run_seat("o2c", "--markdown")
        self.assertEqual(code, 0, err)
        self.assertIn("Larchmont *** Pumps *** Ltd", out)
        self.assert_clean(out + err, "stdout and stderr")

    def test_report_files_and_the_id_list(self):
        out_dir = Path(self.tmp.name) / "reports"
        code, out, err = self.run_seat("o2c", "--out", str(out_dir), "--prompt", "")
        self.assertEqual(code, 0, err)
        self.assertIn(uuid(1), out)                 # the answer is unchanged
        self.assertIn("AGENT_RESULT ", out)
        files = sorted(out_dir.glob("synthetic-*"))
        self.assertEqual([f.suffix for f in files], [".json", ".md"])
        for f in files:
            text = f.read_text(encoding="utf-8")
            self.assert_clean(text, f.name)
            self.assertIn("Larchmont *** Pumps *** Ltd", text)
        json.loads(files[0].read_text(encoding="utf-8"))

    def test_ordinary_variables_never_change_the_answer(self):
        # Silent wrong answer (playbook 6): a variable that only ends like a secret, holding an order id,
        # must not mask that id in the ID list or the AGENT_RESULT answer the harness grades.
        code, out, err = self.run_seat("o2c", "--prompt", "",
                                       env_extra={"SORT_KEY": uuid(1), "PRIMARY_KEY": uuid(2)})
        self.assertEqual(code, 0, err)
        lines = out.splitlines()
        self.assertEqual(lines[:2], [uuid(1), uuid(2)])
        result = json.loads(lines[-1][len("AGENT_RESULT "):])
        self.assertEqual(result["answer"]["orders_not_invoiced"], [uuid(1), uuid(2)])
        self.assert_clean(out + err, "stdout and stderr")

    def test_drafts_review_files(self):
        out_dir = Path(self.tmp.name) / "drafts"
        code, out, err = self.run_seat("o2c.drafts", "--out", str(out_dir), "--accounts-email", "ar@seat31.invalid")
        self.assertEqual(code, 0, err)
        self.assert_clean(out + err, "stdout and stderr")
        files = sorted(out_dir.glob("synthetic-*"))
        self.assertTrue(files)
        for f in files:
            text = f.read_text(encoding="utf-8")
            self.assert_clean(text, f.name)
            self.assertIn("***", text)


if __name__ == "__main__":
    unittest.main()
