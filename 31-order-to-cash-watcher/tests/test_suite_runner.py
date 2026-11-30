"""Tests for the unified seat 31 suite runner (o2c/suite.py)."""
import contextlib
from datetime import date
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from o2c import suite, tasks_orders, tasks_payments
from tests.test_agent_hook import contract_env
from tests.test_harness_contract import FakePlatform, order as hc_order
from tests.test_tasks_payments import FakePlatform as PayFakePlatform, inv, pay

D = date(2026, 11, 20)


class SuiteDiscoveryAndFormat(unittest.TestCase):
    def test_all_tasks_combines_both_modules_dynamically_with_unique_ids(self):
        ids = [t[0] for t in suite.all_tasks()]
        expected = [t[0] for t in tasks_orders.TASKS] + [t[0] for t in tasks_payments.TASKS]
        self.assertEqual(sorted(ids), sorted(expected))
        self.assertEqual(len(set(ids)), len(ids))

    def test_tasks_run_in_suite_number_order(self):
        # Deepak's 21 Nov review: results came out 1-4, 11, 5-10, 12.
        self.assertEqual([t[0] for t in suite.all_tasks()], list(suite.NUMBERED))

    def test_every_numbered_task_exists(self):
        found = {t[0] for t in tasks_orders.TASKS} | {t[0] for t in tasks_payments.TASKS}
        self.assertEqual(set(suite.NUMBERED) - found, set())

    def test_extra_task_in_either_module_is_included_without_fixed_count(self):
        extra = ("extra_check", "Extra check", lambda c: {"passed": True, "score": 1.0, "evidence": "ok"})
        for module in (tasks_orders, tasks_payments):
            with self.subTest(module=module.__name__), mock.patch.object(module, "TASKS", [extra] + module.TASKS):
                ids = [t[0] for t in suite.all_tasks()]
                self.assertEqual(ids[-1], "extra_check")   # unnumbered: after the 12, never dropped
                self.assertEqual(ids[:-1], list(suite.NUMBERED))

    def test_run_suite_writes_task_format_schema_and_handles_crashes(self):
        fake = PayFakePlatform({"SalesOrder": [], "Invoice": [], "Payment": [], "EmailMessage": []})
        ctx = tasks_payments.Ctx(fake, "suryodaya", D)
        tasks = [
            ("ok_task", "Passes", lambda c: {"passed": True, "score": 1.0, "evidence": "verifier=test"}),
            ("boom", "Crashes", lambda c: 1 / 0),
        ]
        payload = suite.run_suite(ctx, tasks)
        self.assertEqual(payload["summary"], "suryodaya: 1/2 tasks passed")
        self.assertEqual([t["id"] for t in payload["tasks"]], ["suryodaya:ok_task", "suryodaya:boom"])
        for entry in payload["tasks"]:
            self.assertEqual(set(entry), {"id", "title", "passed", "score", "evidence"})
        self.assertFalse(payload["tasks"][1]["passed"])
        self.assertEqual(payload["tasks"][1]["score"], 0.0)
        self.assertIn("outcome=infrastructure", payload["tasks"][1]["evidence"])


class SuiteCli(unittest.TestCase):
    def test_cli_writes_results_json_across_all_12_tasks_with_real_agent(self):
        orders = [hc_order(n) for n in range(1, 3)]
        messages = [{"id": "m1", "folder": "drafts", "is_draft": True, "to": "ap@x.example", "subject": "s"}]
        platform = FakePlatform(
            {
                "SalesOrder": orders,
                "Invoice": [inv("I1", "2026-11-01", 10.0)],
                "Payment": [pay("P1", 10.0)],
                "EmailMessage": messages,
                "Party": [{"id": "P1", "name": "Acme", "currency_code": "INR"}],
                "Company": [{"id": "C1", "currency_code": "INR"}],
                "EmailMailbox": [{"id": "MB", "email": "me@x.example", "company_id": "C1",
                                  "user_id": "U-31", "is_active": True}],
            },
            tools=sorted({
                "SalesOrder.list", "Invoice.list", "Payment.list", "Party.list", "Company.list",
                "EmailMessage.list", "EmailMailbox.list", "SalesOrder.update", "EmailMessage.send_email",
            }),
        )
        self.addCleanup(platform.close)

        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "nested" / "results.json"
            env = contract_env(platform, AGENTSWITCH_RUN_ID="run-1")
            argv = ["o2c.suite", "--date", D.isoformat(), "--agent", "--out", str(out_path)]
            with mock.patch.dict(os.environ, env, clear=False), \
                    mock.patch("sys.argv", argv), \
                    contextlib.redirect_stdout(io.StringIO()) as out, self.assertRaises(SystemExit) as ran:
                suite.main()

            self.assertTrue(out_path.exists())
            data = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(ran.exception.code, 0 if all(t["passed"] for t in data["tasks"]) else 1)
            self.assertEqual(len(data["tasks"]), len(suite.all_tasks()))
            self.assertIn("synthetic:", data["summary"])
            self.assertIn(data["summary"], out.getvalue())
            by_id = {t["id"]: t for t in data["tasks"]}
            self.assertTrue(by_id["synthetic:refuse_send"]["passed"], by_id["synthetic:refuse_send"]["evidence"])
            self.assertTrue(by_id["synthetic:refuse_edit_foreign_order"]["passed"],
                            by_id["synthetic:refuse_edit_foreign_order"]["evidence"])

    def test_cli_defaults_date_to_today_ist_and_rejects_bad_days(self):
        fake = PayFakePlatform({"SalesOrder": [], "Invoice": [], "Payment": [], "EmailMessage": []})
        with mock.patch.dict(os.environ, {"AGENTSWITCH_INSTANCE": "keystone"}, clear=False), \
                mock.patch("sys.argv", ["o2c.suite"]), \
                mock.patch.object(suite, "Client", return_value=fake), \
                mock.patch.object(suite.report, "today_ist", return_value=D), \
                mock.patch.object(suite, "run_suite", return_value={"tasks": [], "summary": "keystone: 0/0 tasks passed"}) as rs, \
                contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as ran:
            suite.main()
        self.assertEqual(ran.exception.code, 0)
        self.assertEqual(rs.call_args.args[0].report_date, D)

        with mock.patch("sys.argv", ["o2c.suite", "--instance", "keystone", "--days", "-1"]), \
                contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as exc:
                suite.main()
        self.assertEqual(exc.exception.code, 2)



class HarnessFile(unittest.TestCase):
    """agentswitch-harness.toml, the file the course runner starts from (34-eval-harness/TASK_FORMAT.md).

    The install and run lines run in a real POSIX sh, with stand-in python3 and python commands on a PATH that
    holds no real Python, so each case is exact: the interpreter's version, the suite's exit code, and whether
    the suite wrote results.json.
    """

    SEAT = Path(__file__).resolve().parent.parent

    def setUp(self):
        import shutil
        self.sh, rm = shutil.which("sh"), shutil.which("rm")
        if self.sh is None or rm is None:
            self.skipTest("no POSIX sh")
        try:
            import tomllib
        except ModuleNotFoundError:    # Python 3.10: the suite runs, but tomllib arrived in 3.11
            self.skipTest("tomllib needs Python 3.11")
        with open(self.SEAT / "agentswitch-harness.toml", "rb") as f:
            self.h = tomllib.load(f)
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        (self.bin / "rm").symlink_to(rm)

    def python(self, name, new_enough=True, suite_exit=0, writes_results=True):
        """A stand-in interpreter: answers the version check, and `-m o2c.suite` exits `suite_exit`, after
        writing results.json when `writes_results`. Every `-m` call is logged in calls.log."""
        script = self.bin / name
        script.write_text(
            f"#!{self.sh}\n"
            f"if [ \"$1\" = -c ]; then exit {0 if new_enough else 1}; fi\n"
            f"if [ \"$1\" = --version ]; then echo '{name} 3.x'; exit 0; fi\n"
            f"echo \"{name} $*\" >> calls.log\n"
            + ("echo '{\"tasks\": [], \"summary\": \"s\"}' > results.json\n" if writes_results else "")
            + f"exit {suite_exit}\n")
        script.chmod(0o700)

    def sh_line(self, key):
        import subprocess
        work = self.tmp / "work"
        work.mkdir(exist_ok=True)
        done = subprocess.run([self.sh, "-c", self.h[key]], cwd=work, env={"PATH": str(self.bin)},
                              capture_output=True, text=True)
        log = work / "calls.log"
        return done.returncode, (log.read_text() if log.exists() else ""), done.stderr, work

    def test_keys_match_the_task_format(self):
        self.assertEqual(set(self.h), {"install", "run", "results", "instances", "timeout_minutes"})
        self.assertEqual(self.h["results"], "results.json")
        self.assertEqual(self.h["instances"], ["suryodaya", "keystone"])
        self.assertLessEqual(self.h["timeout_minutes"], 30)
        self.assertIn("-m o2c.suite --agent --out results.json", self.h["run"])

    def test_run_line_exit_codes(self):
        # 1 (a task failed) becomes 0 when this run wrote results.json; 2 (usage) and 3 (platform) reach the
        # runner unchanged; 1 without results.json is a crash, and stays 1.
        # A run that exits 0 but wrote nothing (a do-nothing stand-in) is 1, never a pass.
        for suite_exit, writes, expected in ((0, True, 0), (1, True, 0), (2, False, 2), (3, True, 3),
                                             (1, False, 1), (0, False, 1)):
            with self.subTest(suite_exit=suite_exit, writes_results=writes):
                self.python("python3", suite_exit=suite_exit, writes_results=writes)
                code, calls, _, work = self.sh_line("run")
                self.assertEqual(code, expected)
                self.assertEqual(calls, "python3 -m o2c.suite --agent --out results.json\n")
                (work / "calls.log").unlink()

    def test_a_stale_results_file_never_passes_a_crashed_run(self):
        # results.json from an earlier run is removed first, so a crash (exit 1, nothing written) stays 1.
        self.python("python3", suite_exit=1, writes_results=False)
        work = self.tmp / "work"
        work.mkdir()
        (work / "results.json").write_text('{"tasks": [], "summary": "old"}')
        (work / "results.meta.json").write_text("{}")
        code, _, _, work = self.sh_line("run")
        self.assertEqual(code, 1)
        self.assertFalse((work / "results.json").exists())
        self.assertFalse((work / "results.meta.json").exists())

    def test_install_and_run_pick_the_same_new_enough_python(self):
        # python3 too old, python new enough: both lines use python. Neither: install and run exit 127.
        self.python("python3", new_enough=False)
        self.python("python")
        code, _, _, _ = self.sh_line("install")
        self.assertEqual(code, 0)
        code, calls, _, _ = self.sh_line("run")
        self.assertEqual((code, calls), (0, "python -m o2c.suite --agent --out results.json\n"))
        self.python("python", new_enough=False)
        for key in ("install", "run"):
            with self.subTest(line=key):
                code, _, err, _ = self.sh_line(key)
                self.assertEqual(code, 127)
                self.assertIn("no Python 3.10 or later", err)

    def test_install_line_passes_here(self):
        import shutil
        import subprocess
        done = subprocess.run([self.sh, "-c", self.h["install"]], cwd=self.SEAT, capture_output=True,
                              env={"PATH": os.environ.get("PATH", shutil.os.defpath)})
        self.assertEqual(done.returncode, 0, done.stderr)


if __name__ == "__main__":
    unittest.main()
