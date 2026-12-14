#!/usr/bin/env python3
"""Test the Gemini launcher with fake agy and sandbox commands, without model calls.

Checks CLI forwarding, sandbox mount order and profiles, model discovery,
the task on stdin and no argument, even past Linux's 131,072-byte limit on
one argument, the refusal of a task one byte longer than agy reads whole, logging, every failure handler and process-group deadlines.
Sandbox argument tests do not claim that a host supports sandbox execution.
Run directly with Python; unittest exits nonzero on a failed assertion.
"""

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

_git_environment_fixture_spec = importlib.util.spec_from_file_location(
    "git_redirecting_environment_removal_test_fixture",
    Path(__file__).resolve().with_name("git-redirecting-environment-removal-test-fixture.py"))
_git_environment_fixture = importlib.util.module_from_spec(_git_environment_fixture_spec)
_git_environment_fixture_spec.loader.exec_module(_git_environment_fixture)
_git_environment_fixture.remove_git_redirecting_environment_variables_from_this_process()

PROGRAM = Path(__file__).with_name("run-gemini-task-from-brief.py")
spec = importlib.util.spec_from_file_location("gemini_task", PROGRAM)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)

LISTED_MODEL = "gemini-4-neon-high"
OTHER_LISTED_MODEL = "gemini-4-neon-medium"
# A strict prefix of a listed id, so a launcher that accepted prefixes would take it.
PARTIAL_MODEL = LISTED_MODEL.rsplit("-", 1)[0]

FAKE_AGY = r'''#!PYTHON
import json, os, pathlib, signal, sys, time
args = sys.argv[1:]
mode = os.environ.get("FAKE_AGY_MODE", "report")
with open(os.environ["FAKE_CALLS"], "a") as f:
    f.write(json.dumps([os.getcwd(), args, sys.stdin.read()]) + "\n")
print("agy stderr", file=sys.stderr, flush=True)
if args == ["--version"]:
    print("MEASURED_ON_AGY_VERSION", flush=True)
    sys.exit(0)
if "GEMINI_API_KEY" in os.environ:
    print("agy was given GEMINI_API_KEY", flush=True)
    sys.exit(3)
if args == ["models"]:
    if mode == "models-fail":
        sys.exit(4)
    if mode != "models-sleep":
        print("Available models:\n  @LISTED@\n  @OTHER@", flush=True)
        sys.exit(0)
if mode in ("sleep", "models-sleep"):
    child = os.fork()
    if child == 0:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        pathlib.Path(os.environ["FAKE_CHILD"]).write_text(str(os.getpid()))
        time.sleep(120)
        os._exit(0)
    time.sleep(120)
print("agy stdout", flush=True)
report = pathlib.Path(os.environ["FAKE_REPORT"])
if mode == "fail":
    report.write_text("partial output")
    sys.exit(7)
if mode == "remove-report":
    report.unlink()
elif mode != "no-report":
    report.write_text("one\ntwo\nthree\n")
'''

FAKE_SANDBOX = r'''#!PYTHON
import json, os, sys
args = sys.argv[1:]
with open(os.environ["FAKE_SANDBOX_CALLS"], "a") as f:
    f.write(json.dumps(args) + "\n")
pos = args.index("agy")
os.execvp("agy", args[pos:])
'''


class GeminiTaskTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="gemini-task-test-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.checkout = self.base / "checkout"
        self.checkout.mkdir()
        self.bin = self.base / "bin"
        self.bin.mkdir()
        self.home = self.base / "home"
        self.home.mkdir()
        for name, content in (("agy", FAKE_AGY), ("bwrap", FAKE_SANDBOX),
                              ("sandbox-exec", FAKE_SANDBOX)):
            script = self.bin / name
            script.write_text(content.replace("#!PYTHON", "#!" + sys.executable)
                              .replace("MEASURED_ON_AGY_VERSION",
                                       runner.agy_cell.AGY_USER_MESSAGE_LIMIT_MEASURED_ON_AGY_VERSION)
                              .replace("@LISTED@", LISTED_MODEL).replace("@OTHER@", OTHER_LISTED_MODEL))
            script.chmod(0o755)
        self.brief = self.base / "brief.md"
        self.brief.write_text("---\nRead README.md.\nWrite three lines.\n")
        self.report = self.checkout / "report.md"
        self.log = self.base / "output.log"
        self.calls = self.base / "calls"
        self.sandbox_calls = self.base / "sandbox-calls"
        self.child = self.base / "child"
        self.env = dict(os.environ, PATH=str(self.bin) + os.pathsep + os.environ['PATH'],
                        HOME=str(self.home), FAKE_CALLS=str(self.calls),
                        FAKE_REPORT=str(self.report), FAKE_CHILD=str(self.child),
                        FAKE_SANDBOX_CALLS=str(self.sandbox_calls))
        self.args = ["-C", str(self.checkout), "--brief", str(self.brief), "-o", str(self.report),
                     "--run-log", str(self.log)]

    def run_cli(self, mode="report", extra=(), **kwargs):
        return subprocess.run([sys.executable, str(PROGRAM), *self.args, *extra],
                              env=dict(self.env, FAKE_AGY_MODE=mode),
                              capture_output=True, text=True, timeout=25, **kwargs)

    def test_cli(self):
        first, second = self.base / "first folder", self.base / "second"
        first.mkdir()
        second.mkdir()
        result = self.run_cli(extra=("--sandbox", "workspace-write", "--writable-root", str(first),
                                    "--writable-root", str(second), "--network", "--effort", "medium",
                                    "-m", "gemini-4-neon-medium", "--deadline-minutes", "10"),
                              input="caller stdin must not reach agy")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, f"report: {self.report}\n")
        calls = [json.loads(line) for line in self.calls.read_text().splitlines()]
        self.assertEqual(calls[0], [str(self.checkout), ["models"], ""])
        cwd, args, stdin = calls[1]
        self.assertEqual(cwd, str(self.checkout))
        task = json.loads(stdin)["message"]["content"]
        self.assertTrue(task.startswith(self.brief.read_text()))
        self.assertIn(str(self.report), task)
        self.assertNotIn(self.brief.read_text(), " ".join(args))
        for flag, value in (("--model", "gemini-4-neon-medium"), ("--effort", "medium"),
                            ("--print-timeout", "600s"), ("--input-format", "stream-json"),
                            ("--output-format", "stream-json"), ("--print", "")):
            self.assertEqual(args[args.index(flag) + 1], value)
        self.assertIn("--dangerously-skip-permissions", args)
        self.assertEqual([args[i+1] for i, arg in enumerate(args) if arg == "--add-dir"],
                         list(map(str, (self.checkout, first, second))))
        self.assertIn("agy stdout", self.log.read_text())
        self.assertEqual(self.log.read_text().count("agy stderr"), 2)
        prefixes = [json.loads(line) for line in self.sandbox_calls.read_text().splitlines()]
        self.assertEqual(prefixes[0][:prefixes[0].index("agy")], prefixes[1][:prefixes[1].index("agy")])

    def test_brief_over_one_argument_limit_reaches_agy_on_stdin(self):
        # Linux refuses any one argument over 131,072 bytes (MAX_ARG_STRLEN) with E2BIG.
        self.brief.write_text("filler line of an oversize brief\n" * 4500 + "OVERSIZE TAIL MARKER\n")
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        cwd, args, stdin = json.loads(self.calls.read_text().splitlines()[1])
        task = json.loads(stdin)["message"]["content"]
        self.assertGreater(len(task.encode("utf-8")), 131072)
        self.assertIn("OVERSIZE TAIL MARKER", task)
        self.assertLess(max(len(argument.encode("utf-8")) for argument in args), 4096)

    def brief_making_the_task_this_many_bytes(self, size):
        suffix = f"\n\nWrite the task's report to this exact file: {self.report}\n"
        brief = "filler line of a brief at agy's limit\n" * (size // 38)
        brief = brief[:size - len(suffix.encode("utf-8")) - len("TAIL\n")] + "TAIL\n"
        self.brief.write_text(brief, encoding="utf-8")
        return brief + suffix

    def test_task_at_agys_limit_reaches_agy_whole(self):
        limit = runner.agy_cell.AGY_USER_MESSAGE_LONGEST_READ_WHOLE_BYTES
        task = self.brief_making_the_task_this_many_bytes(limit)
        self.assertEqual(len(task.encode("utf-8")), limit)
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        cwd, args, stdin = json.loads(self.calls.read_text().splitlines()[-1])
        self.assertEqual(json.loads(stdin)["message"]["content"], task)

    def test_task_one_byte_over_agys_limit_is_refused_before_agy_runs(self):
        limit = runner.agy_cell.AGY_USER_MESSAGE_LONGEST_READ_WHOLE_BYTES
        self.brief_making_the_task_this_many_bytes(limit + 1)
        result = self.run_cli()
        self.assertEqual(result.returncode, 64, result.stderr)
        self.assertIn(runner.agy_cell.AGY_PROMPT_TOO_LONG_FOR_AGY_TO_READ_WHOLE_REFUSAL_MARKER,
                      result.stderr.splitlines()[0])
        self.assertIn(f"is {limit + 1:,} bytes of UTF-8, over {limit:,}", result.stderr)
        self.assertIn(f"the installed agy is version {runner.agy_cell.AGY_USER_MESSAGE_LIMIT_MEASURED_ON_AGY_VERSION}.", result.stderr)
        self.assertIn("Otherwise: run scripts/run-codex-task-from-brief.py with the same -C, --brief and -o", result.stderr)
        self.assertIn("If you may edit that input and can cut it by 1 bytes or more", result.stderr)
        self.assertTrue(all(line.startswith("run-gemini-task-from-brief: ")
                            for line in result.stderr.splitlines()), result.stderr)
        calls = [json.loads(line)[1] for line in self.calls.read_text().splitlines()]
        self.assertEqual(calls, [["--version"]])
        self.assertFalse(self.log.exists())
        self.assertIn("and --outside-git-checkout, because -C is not a git checkout.", result.stderr)

    def test_oversize_refusal_in_a_git_checkout_names_no_outside_git_checkout_flag(self):
        subprocess.run(["git", "init", "-q", str(self.checkout)], check=True)
        self.brief_making_the_task_this_many_bytes(runner.agy_cell.AGY_USER_MESSAGE_LONGEST_READ_WHOLE_BYTES + 1)
        result = self.run_cli()
        self.assertEqual(result.returncode, 64, result.stderr)
        self.assertIn("giving it a codex model with -m in place of any Gemini one.", result.stderr)
        self.assertNotIn("--outside-git-checkout", result.stderr)

    def test_defaults(self):
        self.args = self.args[:-2]
        with patch.dict(os.environ, self.env), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(runner.main(self.args), 0)
        args = json.loads(self.calls.read_text().splitlines()[1])[1]
        self.assertEqual(args[args.index("--model") + 1], "gemini-4-neon-high")
        self.assertNotIn("--effort", args)
        self.assertTrue(self.report.with_name(self.report.name + ".run.log").is_file())

    def test_sandbox_mode_decides_whether_checkout_is_writable(self):
        outside_report = self.base / "log-store" / "report.md"
        self.args[self.args.index("-o") + 1] = str(outside_report)
        self.env["FAKE_REPORT"] = str(outside_report)
        for mode, writable in (("read-only", [outside_report]),
                               ("workspace-write", [outside_report, self.checkout])):
            with self.subTest(mode=mode):
                self.sandbox_calls.unlink(missing_ok=True)
                result = self.run_cli(extra=("--sandbox", mode))
                self.assertEqual(result.returncode, 0, result.stderr)
                prefix = json.loads(self.sandbox_calls.read_text().splitlines()[-1])
                if sys.platform == "darwin":
                    checkout_rule = f'(require-not (subpath {json.dumps(str(self.checkout))}))'
                    self.assertEqual(checkout_rule in prefix[1], mode == "workspace-write")
                else:
                    self.assertEqual([prefix[i + 1] for i, arg in enumerate(prefix) if arg == "--bind"],
                                     list(map(str, writable)))

    def test_inherited_gemini_api_key_is_removed_from_agy_environment(self):
        self.env["GEMINI_API_KEY"] = "test-key-from-caller"
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("test-key-from-caller", self.log.read_text())

    def test_unknown_model_stops_before_task(self):
        self.assertTrue(LISTED_MODEL.startswith(PARTIAL_MODEL) and PARTIAL_MODEL != LISTED_MODEL)
        result = self.run_cli(extra=("-m", PARTIAL_MODEL))
        self.assertEqual(result.returncode, 1)
        self.assertIn("unknown model", result.stderr)
        self.assertIn(LISTED_MODEL, result.stderr)
        self.assertIn(OTHER_LISTED_MODEL, result.stderr)
        self.assertEqual(len(self.calls.read_text().splitlines()), 1)

    def test_nonzero_exits(self):
        for mode, stage, code in (("models-fail", "listing models", 4), ("fail", "running the task", 7)):
            with self.subTest(mode=mode):
                result = self.run_cli(mode)
                self.assertEqual(result.returncode, 1)
                self.assertIn(stage, result.stderr)
                self.assertIn(f"agy exited {code}", result.stderr)
                self.assertNotIn("report:", result.stdout)

    def test_no_report_and_empty_report_do_not_accept_stale_content(self):
        for mode in ("no-report", "remove-report"):
            with self.subTest(mode=mode):
                self.report.write_text("stale report")
                result = self.run_cli(mode)
                self.assertEqual(result.returncode, 1)
                self.assertIn("wrote no report", result.stderr)
                self.assertIn(str(self.log), result.stderr)
                self.assertNotIn("report:", result.stdout)

    def test_deadline_kills_children_during_discovery_and_task(self):
        for mode in ("models-sleep", "sleep"):
            with self.subTest(mode=mode):
                result = self.run_cli(mode, extra=("--deadline-minutes", "0.03"))
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("deadline passed", result.stderr)
                self.assert_process_dies(int(self.child.read_text()))

    def assert_process_dies(self, pid, timeout=10):
        # SIGKILL takes effect asynchronously; under load the child can still be running
        # when the launcher returns. Linux can keep a dead orphan as a zombie until PID 1 reaps it.
        deadline = time.monotonic() + timeout
        last = None
        while time.monotonic() < deadline:
            if sys.platform.startswith("linux"):
                try:
                    last = Path(f"/proc/{pid}/stat").read_text().split(") ")[-1][0]
                except FileNotFoundError:
                    return
                if last == "Z":
                    return
            else:
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    return
                last = "alive"
            time.sleep(0.05)
        self.fail(f"process {pid} still not dead after {timeout}s; last state {last!r}")

    def test_bad_arguments(self):
        for extra in (("--deadline-minutes", "1e308"), ("--deadline-minutes", "nan"), ("--deadline-minutes", "0"),
                      ("--sandbox", "invalid"), ("--writable-root", str(self.base)),
                      ("-C", str(self.base / "absent")),
                      ("--run-log", str(self.brief)), ("-o", str(self.brief)),
                      ("--sandbox", "workspace-write", "--writable-root", str(self.base / "absent"))):
            with self.subTest(extra=extra):
                self.assertEqual(self.run_cli(extra=extra).returncode, 2)
        result = subprocess.run([sys.executable, str(PROGRAM), "--help"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertIn("--network", result.stdout)

    def test_file_failures(self):
        self.brief.unlink()
        self.assertIn("reading the brief", self.run_cli().stderr)
        self.brief.write_bytes(b'\xff')
        self.assertEqual(self.run_cli().returncode, 1)
        self.brief.write_text("   ")
        self.assertIn("brief is empty", self.run_cli().stderr)
        self.brief.write_text("task")
        self.log.mkdir()
        result = self.run_cli()
        self.assertEqual(result.returncode, 1)
        self.assertIn("preparing report", result.stderr)

    def test_missing_sandbox(self):
        for program in (None, "no-such-sandbox"):
            with patch.object(runner.agy_cell, "credential_sandbox_program", return_value=program), \
                    contextlib.redirect_stderr(io.StringIO()) as stderr:
                self.assertEqual(runner.main(self.args), 1)
                self.assertIn("required sandbox", stderr.getvalue())

    def test_start_failure(self):
        with patch.object(runner.agy_cell, "credential_sandbox_prefix", return_value=["/no/such/bwrap"]), \
                patch.object(runner.shutil, "which", return_value="bwrap"), \
                patch.dict(os.environ, HOME=str(self.home)), \
                contextlib.redirect_stderr(io.StringIO()) as stderr:
            self.assertEqual(runner.main(self.args), 1)
            self.assertIn("listing models", stderr.getvalue())

    def test_sandbox_arguments_and_credential_denial_order(self):
        common = runner.agy_cell.common
        with patch.object(common, "ned_box_credential_and_login_files_present",
                          return_value=["/credentials/key", "/codex/auth.json"]) as listed, \
                patch.object(common, "ned_box_hidden_folders_present", return_value=["/mnt", "/var/tmp"]):
            prefix = runner.agy_cell.credential_sandbox_prefix("linux", writable_paths=[
                (self.report, False), (self.base, True)], network=False)
            self.assertEqual(prefix, ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev",
                                     "--tmpfs", "/mnt", "--tmpfs", "/var/tmp", "--bind", str(self.report),
                                     str(self.report), "--bind", str(self.base), str(self.base),
                                     "--unshare-net", "--ro-bind", "/dev/null", "/credentials/key",
                                     "--ro-bind", "/dev/null", "/codex/auth.json"])
            listed.assert_called_with(except_program="agy")
            legacy = runner.agy_cell.credential_sandbox_prefix("linux")
            self.assertEqual(legacy[:8], ["bwrap", "--dev-bind", "/", "/", "--tmpfs", "/mnt", "--tmpfs", "/var/tmp"])
            self.assertNotIn("--unshare-net", legacy)
        prefix = runner.agy_cell.credential_sandbox_prefix("darwin", writable_paths=[
            (Path('/report"file'), False), (Path("/data"), True)], network=False)
        self.assertEqual(prefix[:2], ["sandbox-exec", "-p"])
        self.assertIn('(require-not (literal "/report\\"file"))', prefix[2])
        self.assertIn('(require-not (subpath "/data"))', prefix[2])
        self.assertIn('(deny network*)', prefix[2])
        self.assertIn('(deny file-read* file-write*', prefix[2])
        self.assertEqual(runner.agy_cell.credential_sandbox_prefix("darwin"),
                         ["sandbox-exec", "-p", runner.agy_cell.sandbox_exec_profile()])

    @unittest.skipUnless(sys.platform == "linux" and shutil.which("bwrap"), "needs Linux and bwrap")
    def test_real_sandbox_hides_a_file_in_var_tmp(self):
        with tempfile.NamedTemporaryFile("w", dir="/var/tmp", suffix="-sandbox-canary") as canary:
            canary.write("canary")
            canary.flush()
            self.assertEqual(subprocess.run(["cat", canary.name], capture_output=True, text=True).stdout, "canary")
            for writable_paths in (None, [(self.base, True)]):
                prefix = runner.agy_cell.credential_sandbox_prefix("linux", writable_paths=writable_paths)
                inside = subprocess.run([*prefix, "sh", "-c", f"cat {self.brief} && echo started && cat {canary.name}"],
                                        capture_output=True, text=True)
                self.assertIn("started", inside.stdout, inside.stderr)
                self.assertNotIn("canary", inside.stdout)
                self.assertIn("No such file", inside.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
