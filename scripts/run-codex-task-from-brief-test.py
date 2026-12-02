#!/usr/bin/env python3
"""Tests for scripts/run-codex-task-from-brief.py, with a fake `codex` on PATH.

A fake `gh` on PATH stands in for the commands --prefetch-github runs: it
logs its arguments and the folder it ran in and, by FAKE_GH_MODE, prints data,
fails, or sleeps.

The fake records its arguments and the prompt it reads from stdin, and, by
FAKE_CODEX_WORKTREE_WRITES, changes a
file in the -C checkout, writes commit-message.txt there, or both. A fake
scripts/run-all-test-suites.py in each test worktree stands in for the
worktree's own test-suite runner: it records its arguments and folder and, by
FAKE_TEST_SUITE_RUNNER_MODE, passes, names failing suites, or exits 2 with a
suite not run. By the
FAKE_CODEX_MODE environment variable, writes a report, writes a report file of its own with or without a final
message, fails with or without a report, writes nothing,
sleeps past the deadline with a child that may ignore SIGTERM, writes a
final message and then sleeps past the deadline, or reports how many
characters stdin held. Most cases run the real program as a process; the cases that
need a stand-in clock, or a stand-in for gh, Codex or killpg, load it as a
module and call it in this process. One case checks the test's own bound: a
program stalled after it starts Codex is stopped with every process it started.

Run: python3 scripts/run-codex-task-from-brief-test.py
Prints one line per case and exits non-zero if any case fails.
"""

import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

_git_environment_fixture_spec = importlib.util.spec_from_file_location(
    "git_redirecting_environment_removal_test_fixture",
    Path(__file__).resolve().with_name("git-redirecting-environment-removal-test-fixture.py"))
_git_environment_fixture = importlib.util.module_from_spec(_git_environment_fixture_spec)
_git_environment_fixture_spec.loader.exec_module(_git_environment_fixture)
_git_environment_fixture.remove_git_redirecting_environment_variables_from_this_process()

PROGRAM = Path(__file__).with_name("run-codex-task-from-brief.py")

FAKE_CODEX = r'''#!/usr/bin/env python3
import json, os, signal, sys, time
arguments = sys.argv[1:]
if "FAKE_CODEX_PID_FILE" in os.environ:
    open(os.environ["FAKE_CODEX_PID_FILE"], "w").write(str(os.getpid()))
with open(os.environ["FAKE_CODEX_ARGUMENTS_FILE"], "w") as record:
    json.dump(arguments, record)
# As codex exec does for a prompt of `-`: read stdin to its end before anything else.
prompt = sys.stdin.read() if arguments[-1:] == ["-"] else ""
with open(os.environ["FAKE_CODEX_ARGUMENTS_FILE"] + ".stdin", "w") as record:
    record.write(prompt)
with open(os.environ["FAKE_CODEX_ARGUMENTS_FILE"] + ".environment", "w") as record:
    json.dump({name: os.environ.get(name) for name in (
        "GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN",
        "GH_CONFIG_DIR")}, record)
report = arguments[arguments.index("-o") + 1]
mode = os.environ.get("FAKE_CODEX_MODE", "report")
checkout = arguments[arguments.index("-C") + 1]
writes = os.environ.get("FAKE_CODEX_WORKTREE_WRITES", "")
if "change" in writes.split(","):
    open(os.path.join(checkout, "changed.txt"), "w").write("Codex's change\n")
if "message" in writes.split(","):
    open(os.path.join(checkout, "commit-message.txt"), "w").write(
        "Codex's subject\n\nCodex's body.\n")
if "empty-message" in writes.split(","):
    open(os.path.join(checkout, "commit-message.txt"), "w").write("  \n")
print("fake codex trace line")
sys.stdout.flush()
if mode == "report":
    open(report, "w").write("the report\n")
elif mode == "fail":
    print("fake codex: model refused", file=sys.stderr)
    sys.exit(3)
elif mode == "report-after-gh-refused":
    print('HTTP 401: Bad credentials (https://api.github.com/graphql)')
    open(report, "w").write("the report\n")
elif mode == "report-file-then-final-message":
    # As Codex does when a brief names the -o path as the file to write its report to.
    open(os.environ["FAKE_CODEX_REPORT_FILE"], "w").write("the full report Codex wrote\n")
    open(report, "w").write("a short final message\n")
elif mode == "report-file-only":
    open(os.environ["FAKE_CODEX_REPORT_FILE"], "w").write("the full report Codex wrote\n")
elif mode == "report-then-fail":
    open(report, "w").write("a partial report\n")
    sys.exit(3)
elif mode == "undecodable-report":
    open(report, "wb").write(b"\xff")
elif mode == "no-report":
    pass
elif mode in ("sleep", "sleep-child-ignores-sigterm"):
    child = os.fork()
    if child == 0:
        if mode == "sleep-child-ignores-sigterm":
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
        open(os.environ["FAKE_CODEX_CHILD_PID_FILE"], "w").write(str(os.getpid()))
        time.sleep(600)
        os._exit(0)
    time.sleep(600)
elif mode == "final-message-then-sleep":
    open(report, "w").write("a final message before the deadline\n")
    sys.stdout.flush()
    time.sleep(600)
elif mode == "read-stdin":
    data = prompt + sys.stdin.read()
    open(report, "w").write(f"stdin held {len(data)} characters\n")
'''

FAKE_TEST_SUITE_RUNNER = r'''#!/usr/bin/env python3
import json, os, sys
with open(os.environ["FAKE_TEST_SUITE_RUNNER_CALLS"], "w") as record:
    json.dump([os.getcwd(), sys.argv[1:]], record)
mode = os.environ.get("FAKE_TEST_SUITE_RUNNER_MODE", "pass")
if mode == "pass":
    print("PASS scripts/a-test.py (1.0s)")
    print("SUMMARY: 1 passed, 0 failed")
elif mode == "fail":
    print("FAIL scripts/a-test.py exit 1 (1.0s)")
    print("PASS scripts/b-test.py (1.0s)")
    print("FAIL scripts/c-test.py exit 2 (1.0s)")
    print("")
    print("2 failed:")
    print("FAIL scripts/a-test.py exit 1 — log /logs/a-test.py.log")
    print("FAIL scripts/c-test.py exit 2 — log /logs/c-test.py.log")
    print("SUMMARY: 1 passed, 2 failed")
    sys.exit(1)
elif mode == "no-verdict":
    print("NOT RUN scripts/a-test.py did not start: bwrap failed")
    print("SUMMARY: 0 passed, 0 failed, 1 not run")
    sys.exit(2)
'''

FAKE_GH = r'''#!/usr/bin/env python3
import json, os, sys, time
with open(os.environ["FAKE_GH_LOG"], "a") as log:
    log.write(json.dumps(sys.argv[1:]) + "\n")
with open(os.environ["FAKE_GH_LOG"] + ".cwd", "a") as log:
    log.write(os.getcwd() + "\n")
mode = os.environ.get("FAKE_GH_MODE", "data")
if mode == "data":
    print("gh data for " + " ".join(sys.argv[1:]))
elif mode == "fail":
    print("HTTP 404: Not Found", file=sys.stderr)
    sys.exit(1)
elif mode == "sleep":
    time.sleep(60)
'''

failures = []


def check(case_name, condition, detail=""):
    if condition:
        print(f"PASS  {case_name}")
    else:
        print(f"FAIL  {case_name}: {detail}")
        failures.append(case_name)


scratch = Path(tempfile.mkdtemp(prefix="run-codex-task-test-")).resolve()
try:
    bin_dir = scratch / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "codex"
    fake.write_text(FAKE_CODEX)
    fake.chmod(0o755)
    fake_gh = bin_dir / "gh"
    fake_gh.write_text(FAKE_GH)
    fake_gh.chmod(0o755)
    gh_log = scratch / "gh-calls.jsonl"
    # The runner is started from a folder other than the checkout, as an agent may start it.
    elsewhere = scratch / "elsewhere"
    elsewhere.mkdir()
    checkout = scratch / "checkout"
    checkout.mkdir()
    brief = scratch / "brief.md"
    brief.write_text("Do the task.\nSecond line.\n")
    arguments_file = scratch / "arguments.json"
    child_pid_file = scratch / "child.pid"
    codex_pid_file = scratch / "codex.pid"
    # A scratch HOME, so Codex's credential profile names paths in it, not the real home's.
    scratch_home = scratch / "home"
    scratch_home.mkdir()

    def prompt_codex_read_from_stdin():
        return Path(str(arguments_file) + ".stdin").read_text()

    def run(mode, *extra, stdin=None, timeout=60,
            start_line_timeout=600, gh_mode="data", extra_environment=None,
            checkout_folder=checkout, with_dash_o=True):
        """Run the program; return (completed, report, seconds since it said it is running Codex).

        Without with_dash_o, the program gets no -o, and report is None.

        timeout counts from that stderr line, which the program prints after building
        Codex's command line, so preparing the command line counts against no limit.
        start_line_timeout bounds the wait for that line, only so a program hung
        before it cannot hang the suite. When either runs out, the program, the processes it started
        and the fake Codex's process group are killed, and subprocess.TimeoutExpired
        is raised.
        """
        environment = dict(os.environ, PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
                           HOME=str(scratch_home), FAKE_CODEX_MODE=mode,
                           FAKE_CODEX_ARGUMENTS_FILE=str(arguments_file),
                           FAKE_CODEX_CHILD_PID_FILE=str(child_pid_file),
                           FAKE_CODEX_PID_FILE=str(codex_pid_file),
                           FAKE_GH_MODE=gh_mode, FAKE_GH_LOG=str(gh_log),
                           **(extra_environment or {}))
        report = scratch / f"report-{mode}.md" if with_dash_o else None
        codex_pid_file.unlink(missing_ok=True)
        command = [sys.executable, str(PROGRAM), "-C", str(checkout_folder), "--brief",
                   str(brief), *(["-o", str(report)] if with_dash_o else []), *extra]
        process = subprocess.Popen(command, env=environment, stdin=stdin, cwd=elsewhere,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                   start_new_session=True)
        stdout_parts, stderr_lines = [], []
        codex_started = threading.Event()
        started_at = []

        def read_stderr():
            for line in process.stderr:
                if not codex_started.is_set() and "running Codex in" in line:
                    started_at.append(time.monotonic())
                    codex_started.set()
                stderr_lines.append(line)
            codex_started.set()

        readers = [threading.Thread(target=read_stderr),
                   threading.Thread(target=lambda: stdout_parts.append(process.stdout.read()))]
        for reader in readers:
            reader.start()
        try:
            if not codex_started.wait(timeout=start_line_timeout):
                raise subprocess.TimeoutExpired(command, start_line_timeout)
            start = started_at[0] if started_at else time.monotonic()
            process.wait(timeout=max(0, timeout - (time.monotonic() - start)))
        except subprocess.TimeoutExpired:
            # The program's group holds the scan; Codex runs in a session of its own.
            group_leaders = [process.pid]
            if codex_pid_file.exists():
                group_leaders.append(int(codex_pid_file.read_text()))
            for leader in group_leaders:
                try:
                    os.killpg(leader, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            process.wait()
            for reader in readers:
                reader.join()
            raise
        for reader in readers:
            reader.join()
        elapsed = time.monotonic() - start
        completed = subprocess.CompletedProcess(command, process.returncode,
                                                "".join(stdout_parts), "".join(stderr_lines))
        return completed, report, elapsed

    completed, report, _ = run("report")
    arguments = json.loads(arguments_file.read_text())
    check("success exits 0, prints the report path, and leaves the final message only there",
          completed.returncode == 0 and completed.stdout.strip() == f"report: {report}"
          and report.read_text() == "the report\n"
          and not report.with_name(report.name + ".last-message").exists()
          and "is kept" not in completed.stderr,
          f"exit {completed.returncode}, stdout {completed.stdout!r}, stderr {completed.stderr!r}")
    received_prompt = Path(str(arguments_file) + ".stdin").read_text()
    check("the brief's whole text is the prompt, on stdin, with `-` after -- in its place",
          received_prompt == brief.read_text() and arguments[-2:] == ["--", "-"],
          repr((arguments[-2:], received_prompt[:200])))
    check("Codex runs in the checkout with its memory store off",
          arguments[:1] == ["exec"] and ["-C", str(checkout)] == arguments[
              arguments.index("-C"):arguments.index("-C") + 2]
          and "memories" in arguments, repr(arguments))
    check("the default permission profile extends read-only",
          'permissions.codex-task-no-credentials.extends=":read-only"' in arguments,
          repr(arguments))
    run_log = report.with_name(report.name + ".run.log")
    check("Codex's output goes to the run log",
          "fake codex trace line" in run_log.read_text(), run_log.read_text())

    completed, report, _ = run("report", "--sandbox", "workspace-write",
                               "-m", "model-x", "--effort", "high")
    arguments = json.loads(arguments_file.read_text())
    check("workspace-write, model and effort reach Codex",
          'permissions.codex-task-no-credentials.extends=":workspace"' in arguments
          and ["-m", "model-x"] == arguments[arguments.index("-m"):arguments.index("-m") + 2]
          and "model_reasoning_effort=high" in arguments, repr(arguments))

    completed, report, _ = run("report")
    arguments = json.loads(arguments_file.read_text())
    check("by default Codex gets the network and live web search, after exec, and no extra "
          "folder or git skip",
          "permissions.codex-task-no-credentials.network.enabled=true" in arguments
          and ["-c", 'web_search="live"'] == arguments[arguments.index('web_search="live"') - 1:
                                                       arguments.index('web_search="live"') + 1]
          and "--add-dir" not in arguments and "--skip-git-repo-check" not in arguments
          if 'web_search="live"' in arguments else False, repr(arguments))

    completed, report, _ = run("report-after-gh-refused")
    check("a gh HTTP 401 in Codex's output is reported as the read-only token refused, and the "
          "run still exits 0",
          completed.returncode == 0 and completed.stdout.strip() == f"report: {report}"
          and "run-codex-task-from-brief: read-only GitHub token refused" in completed.stderr,
          f"exit {completed.returncode}, stderr {completed.stderr!r}")
    completed, report, _ = run("report")
    check("a run without a gh HTTP 401 reports no refused token",
          "read-only GitHub token refused" not in completed.stderr, completed.stderr)

    completed, report, _ = run("report", "--no-network")
    arguments = json.loads(arguments_file.read_text())
    check("--no-network takes away the network and turns web search off, cached search included",
          completed.returncode == 0
          and not any("network" in argument for argument in arguments)
          and [argument for argument in arguments if "web_search" in argument]
          == ['web_search="disabled"']
          and arguments[arguments.index('web_search="disabled"') - 1] == "-c", repr(arguments))

    extra_root_one = scratch / "extra one"
    extra_root_two = scratch / "extra-two"
    completed, report, _ = run("report", "--sandbox", "workspace-write",
                               "--writable-root", str(extra_root_one),
                               "--writable-root", str(extra_root_two),
                               "--outside-git-checkout")
    arguments = json.loads(arguments_file.read_text())
    added_folders = [arguments[index + 1] for index, argument in enumerate(arguments)
                     if argument == "--add-dir"]
    check("each --writable-root reaches Codex as its own --add-dir, path whole",
          added_folders == [str(extra_root_one), str(extra_root_two)], repr(added_folders))
    check("--outside-git-checkout passes --skip-git-repo-check",
          "--skip-git-repo-check" in arguments, repr(arguments))
    check("the brief still reaches Codex on stdin with every option on",
          arguments[-1] == "-" and Path(str(arguments_file) + ".stdin").read_text()
          == brief.read_text(), repr(arguments[-1]))

    session_id = "019abcde-1234-7000-8000-123456789abc"
    for options in ((), ("--sandbox", "workspace-write", "--no-network",
                         "--outside-git-checkout",
                         "-m", "model-x", "--effort", "high")):
        completed, report, _ = run("report", *options)
        fresh_arguments = json.loads(arguments_file.read_text())
        resume_log = scratch / "resume.run.log"
        completed, report, _ = run("report", "--resume", session_id,
                                   "--run-log", str(resume_log), *options)
        arguments = json.loads(arguments_file.read_text())
        expected = fresh_arguments[:3] + ["resume"] + fresh_arguments[3:-1] + [
            session_id, "-"]
        check(f"--resume preserves checkout, permissions, memory, report and options {options!r}",
              completed.returncode == 0 and arguments == expected
              and arguments[:4] == ["exec", "-C", str(checkout), "resume"]
              and arguments[-3:] == ["--", session_id, "-"]
              and Path(str(arguments_file) + ".stdin").read_text() == brief.read_text()
              and completed.stdout.strip() == f"report: {report}"
              and "fake codex trace line" in resume_log.read_text(),
              f"exit {completed.returncode}, {arguments!r}, stderr {completed.stderr!r}")

    arguments_file.unlink()
    report.write_text("an existing report\n")
    completed, report, _ = run("report", "--resume", session_id,
                               "--writable-root", str(extra_root_one),
                               "--prefetch-github", "pr view 1")
    check("--resume refuses --writable-root before Codex, prefetch or report removal",
          completed.returncode == 2
          and "refused --writable-root with --resume" in completed.stderr
          and "does not accept --add-dir" in completed.stderr
          and not arguments_file.exists() and not gh_log.exists()
          and report.read_text() == "an existing report\n",
          f"exit {completed.returncode}, stderr {completed.stderr!r}")

    for options in ((), ("--sandbox", "read-only")):
        completed, report, _ = run("report", "--writable-root", str(extra_root_one),
                                   "--prefetch-github", "pr view 1", *options)
        check(f"--writable-root without --sandbox workspace-write is refused before Codex, "
              f"prefetch or report removal {options!r}",
              completed.returncode == 2
              and "--writable-root requires --sandbox workspace-write" in completed.stderr
              and not arguments_file.exists() and not gh_log.exists()
              and report.read_text() == "an existing report\n",
              f"exit {completed.returncode}, stderr {completed.stderr!r}")

    help_text = subprocess.run([sys.executable, str(PROGRAM), "--help"], capture_output=True,
                               text=True, check=False).stdout
    check("the usage line names every option",
          all(option in help_text for option in ("--no-network", "--writable-root <folder>",
                                                 "--outside-git-checkout",
                                                 "--resume <session-id>")),
          help_text)

    completed, report, _ = run("fail")
    check("a Codex failure exits 1 and names the exit code and the log",
          completed.returncode == 1 and "Codex exited 3" in completed.stderr
          and ".run.log" in completed.stderr and not report.exists(),
          f"exit {completed.returncode}, stderr {completed.stderr!r}")

    completed, report, _ = run("report-then-fail")
    check("Codex exiting nonzero after writing a report still exits 1 and prints no report line",
          completed.returncode == 1 and "Codex exited 3" in completed.stderr
          and "report:" not in completed.stdout,
          f"exit {completed.returncode}, stdout {completed.stdout!r}, stderr {completed.stderr!r}")

    dash_brief = scratch / "dash-brief.md"
    dash_brief.write_text("---\ntitle: front matter\n---\nDo the task.\n")
    environment = dict(os.environ, PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
                       HOME=str(scratch_home), FAKE_CODEX_MODE="report",
                       FAKE_CODEX_ARGUMENTS_FILE=str(arguments_file))
    completed = subprocess.run(
        [sys.executable, str(PROGRAM), "-C", str(checkout), "--brief", str(dash_brief),
         "-o", str(scratch / "dash-report.md")], env=environment, capture_output=True,
        text=True, check=False)
    arguments = json.loads(arguments_file.read_text())
    check("a brief that begins with - reaches Codex whole on stdin, never as an option",
          completed.returncode == 0 and arguments[-2:] == ["--", "-"]
          and Path(str(arguments_file) + ".stdin").read_text() == dash_brief.read_text(),
          f"exit {completed.returncode}, {arguments[-2:]!r}")

    # Linux refuses any one argument over 131,072 bytes (MAX_ARG_STRLEN) with E2BIG.
    oversize_brief = scratch / "oversize-brief.md"
    oversize_brief.write_text("filler line of an oversize brief\n" * 6000 + "OVERSIZE TAIL MARKER\n")
    completed = subprocess.run(
        [sys.executable, str(PROGRAM), "-C", str(checkout), "--brief", str(oversize_brief),
         "-o", str(scratch / "oversize-report.md")], env=environment, capture_output=True,
        text=True, check=False)
    arguments = json.loads(arguments_file.read_text())
    received_prompt = Path(str(arguments_file) + ".stdin").read_text()
    check("a brief over 131,072 bytes reaches Codex whole on stdin, in no argument",
          completed.returncode == 0 and received_prompt == oversize_brief.read_text()
          and max(len(argument.encode("utf-8")) for argument in arguments) < 4096,
          f"exit {completed.returncode}, stdin {len(received_prompt)} characters, "
          f"stderr {completed.stderr[-300:]!r}")

    own_report = scratch / "report-report-file-then-final-message.md"
    completed, report, _ = run("report-file-then-final-message",
                               extra_environment={"FAKE_CODEX_REPORT_FILE": str(own_report)})
    last_message = report.with_name(report.name + ".last-message")
    check("a report Codex wrote at the -o path is kept, and its final message goes beside it",
          completed.returncode == 0 and completed.stdout.strip() == f"report: {report}"
          and report.read_text() == "the full report Codex wrote\n"
          and last_message.exists()
          and last_message.read_text() == "a short final message\n"
          and str(last_message) in completed.stderr,
          f"exit {completed.returncode}, report {report.read_text()!r}, stderr {completed.stderr!r}")

    own_report_only = scratch / "report-report-file-only.md"
    completed, report, _ = run("report-file-only",
                               extra_environment={"FAKE_CODEX_REPORT_FILE": str(own_report_only)})
    check("a report Codex wrote with no final message is kept, with no note of a final message",
          completed.returncode == 0 and report.read_text() == "the full report Codex wrote\n"
          and "is kept" not in completed.stderr,
          f"exit {completed.returncode}, stderr {completed.stderr!r}")

    stale = scratch / "report-no-report.md"
    stale.write_text("left by an earlier run\n")
    completed, report, _ = run("no-report")
    check("no report exits 1, and an earlier run's report does not count",
          completed.returncode == 1 and "wrote no report" in completed.stderr
          and not report.exists(),
          f"exit {completed.returncode}, stderr {completed.stderr!r}")

    completed, report, _ = run("undecodable-report")
    check("an unreadable report remains available and its path is reported without a traceback",
          completed.returncode == 1 and report.read_bytes() == b"\xff"
          and str(report) in completed.stderr and "could not read" in completed.stderr
          and "Traceback" not in completed.stderr and not completed.stdout, completed.stderr)

    stale_last_message = scratch / "report-no-report.md.last-message"
    stale_last_message.write_text("an earlier run's final message\n")
    completed, report, _ = run("no-report")
    check("an earlier run's final message beside the report does not pass for this run's report",
          completed.returncode == 1 and "wrote no report" in completed.stderr
          and not report.exists() and not stale_last_message.exists(),
          f"exit {completed.returncode}, stderr {completed.stderr!r}")

    completed, report, _ = run("final-message-then-sleep", "--deadline-minutes", "0.05")
    check("a final message Codex wrote before the deadline stopped it is moved to the report path",
          completed.returncode == 1 and "deadline" in completed.stderr
          and report.is_file() and report.read_text() == "a final message before the deadline\n"
          and not report.with_name(report.name + ".last-message").exists(),
          f"exit {completed.returncode}, report exists {report.exists()}, "
          f"stderr {completed.stderr!r}")

    def check_deadline_stops_codex(case_suffix="", extra=()):
        child_pid_file.unlink(missing_ok=True)
        completed, report, elapsed = run("sleep", "--deadline-minutes", "0.05", *extra)
        child_pid = int(child_pid_file.read_text()) if child_pid_file.exists() else None
        time.sleep(0.5)
        child_alive = False
        if child_pid:
            try:
                os.kill(child_pid, 0)
                child_alive = True
            except ProcessLookupError:
                pass
        check("the deadline stops Codex, exits 1 and says so, without speaking of "
              "--prefetch-github commands the run did not have" + case_suffix,
              completed.returncode == 1 and "deadline" in completed.stderr and elapsed < 30
              and "--prefetch-github" not in completed.stderr,
              f"exit {completed.returncode}, {elapsed:.1f}s, stderr {completed.stderr!r}")
        check("the deadline also stops the processes Codex started" + case_suffix,
              child_pid is not None and not child_alive, f"child {child_pid} alive={child_alive}")

    check_deadline_stops_codex()
    check_deadline_stops_codex(", with --resume", extra=("--resume", session_id))

    child_pid_file.unlink(missing_ok=True)
    completed, report, elapsed = run("sleep-child-ignores-sigterm", "--deadline-minutes", "0.05")
    child_pid = int(child_pid_file.read_text()) if child_pid_file.exists() else None
    time.sleep(0.5)
    child_alive = False
    if child_pid:
        try:
            os.kill(child_pid, 0)
            child_alive = True
        except ProcessLookupError:
            pass
        if child_alive:
            os.kill(child_pid, 9)
    check("the deadline also kills a process Codex started that ignores SIGTERM",
          completed.returncode == 1 and child_pid is not None and not child_alive,
          f"exit {completed.returncode}, child {child_pid} alive={child_alive}, {elapsed:.1f}s")

    def check_codex_stdin_closed(case_suffix="", extra=()):
        # The caller's own stdin is an open pipe that never closes; the fake must still see EOF
        # after the brief.
        holder = subprocess.Popen(["sleep", "600"], stdout=subprocess.PIPE)
        try:
            completed, report, elapsed = run("read-stdin", *extra, stdin=holder.stdout, timeout=30)
        except subprocess.TimeoutExpired:
            completed, report = None, None
        finally:
            holder.kill()
            holder.wait()
        check("Codex's stdin holds only the brief and is then closed, even when the caller's "
              "stdin is an open pipe" + case_suffix,
              completed is not None and completed.returncode == 0
              and report.read_text().strip() == f"stdin held {len(brief.read_text())} characters",
              f"completed {completed!r}")

    check_codex_stdin_closed()
    check_codex_stdin_closed(", with --resume", extra=("--resume", session_id))

    def process_alive(pid):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        # A killed process stays a zombie until init reaps it; a zombie is not left running.
        try:
            return Path(f"/proc/{pid}/stat").read_text().split(") ")[-1][0] != "Z"
        except OSError:
            return True

    def pids_from(*pid_files):
        return [int(f.read_text()) for f in pid_files if f.exists() and f.read_text()]

    def kill_leftovers(pids):
        for pid in pids:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    child_pid_file.unlink(missing_ok=True)
    try:
        run("sleep", timeout=2)
        timed_out = False
    except subprocess.TimeoutExpired:
        timed_out = True
    time.sleep(0.5)
    started_pids = pids_from(codex_pid_file, child_pid_file)
    left = [pid for pid in started_pids if process_alive(pid)]
    kill_leftovers(left)
    check("a program stalled after it starts Codex is stopped at its timeout, "
          "with Codex and the processes Codex started",
          timed_out and len(started_pids) == 2 and not left,
          f"timed out {timed_out}, started {started_pids}, left running {left}")

    def gh_calls():
        return [json.loads(line) for line in gh_log.read_text().splitlines()] \
            if gh_log.exists() else []

    def gh_folders():
        cwd_log = Path(str(gh_log) + ".cwd")
        return cwd_log.read_text().splitlines() if cwd_log.exists() else []

    def fresh_prefetch_case():
        gh_log.unlink(missing_ok=True)
        Path(str(gh_log) + ".cwd").unlink(missing_ok=True)
        arguments_file.unlink(missing_ok=True)

    fresh_prefetch_case()
    data_folder = scratch / "report-report.md.github-data"
    data_folder.mkdir(exist_ok=True)
    (data_folder / "left-by-an-earlier-run.txt").write_text("stale\n")
    completed, report, _ = run("report", "--prefetch-github", "pr list --state merged --limit 5",
                               "--prefetch-github", "api 'repos/o/r/pulls?state=closed'")
    arguments = json.loads(arguments_file.read_text()) if arguments_file.exists() else []
    saved = sorted(data_folder.glob("*.txt"))
    check("each --prefetch-github runs gh once, before Codex, with its words split as a shell would",
          completed.returncode == 0 and gh_calls() == [
              ["pr", "list", "--state", "merged", "--limit", "5"],
              ["api", "repos/o/r/pulls?state=closed"]],
          f"exit {completed.returncode}, gh calls {gh_calls()!r}, stderr {completed.stderr!r}")
    check("each gh command runs in the -C checkout, not the folder the runner was started in, "
          "so gh without -R reads the checkout's repository",
          gh_folders() == [str(checkout.resolve())] * 2, repr(gh_folders()))
    check("each gh output is saved in <report>.github-data, and an earlier run's files are gone",
          [path.read_text() for path in saved] == [
              "gh data for pr list --state merged --limit 5\n",
              "gh data for api repos/o/r/pulls?state=closed\n"],
          repr([(path.name, path.read_text()) for path in saved]))
    received_prompt = Path(str(arguments_file) + ".stdin").read_text()
    check("the brief Codex gets is the brief file followed by the list of saved files",
          received_prompt.startswith(brief.read_text().rstrip())
          and all(str(path) in received_prompt for path in saved)
          and "`gh pr list --state merged --limit 5`" in received_prompt
          and "fetched for you before you started" in received_prompt,
          repr(received_prompt[-400:]))

    fresh_prefetch_case()
    long_endpoint = "repos/o/r/" + "x" * 400
    completed, report, _ = run("report", "--prefetch-github", f"api {long_endpoint}")
    saved = sorted(data_folder.glob("*.txt"))
    check("a gh command with a long argument is saved under a name short enough to write",
          completed.returncode == 0 and len(saved) == 1 and len(saved[0].name) < 120,
          f"exit {completed.returncode}, files {[p.name for p in saved]!r}, "
          f"stderr {completed.stderr!r}")

    for refused_arguments, reason in (
            ("pr merge 12", "is not `pr list`"),
            ("api -XPOST repos/o/r/issues", "`-XPOST` is not accepted"),
            ("api repos/o/r/issues --method=PATCH", "`--method=PATCH` is not accepted"),
            ("api repos/o/r/issues -f title=x", "`-f` is not accepted"),
            ("api repos/o/r/issues --input body.json", "`--input` is not accepted"),
            ("api -iXDELETE repos/o/r/git/refs/heads/b", "`-iXDELETE` is not accepted"),
            ("api -iFtitle=x repos/o/r/issues", "`-iFtitle=x` is not accepted"),
            ("api --jq -- -XPOST repos/o/r/issues", "`-XPOST` is not accepted"),
            ("api -q -- -XDELETE repos/o/r/git/refs/heads/b", "`-XDELETE` is not accepted"),
            ("api --template '--' -XDELETE repos/o/r/git/refs/heads/b", "`-XDELETE` is not accepted"),
            ("api -- -XPOST repos/o/r/issues", "`--` is not accepted"),
            ("api --verbose repos/o/r", "`--verbose` is not accepted"),
            ("api -R o/r repos/o/r", "`-R` is not accepted"),
            ("api repos/o/r/pulls repos/o/r/issues", "exactly one endpoint"),
            ("api repos/o/r --jq", "`--jq` has no value after it"),
            ("api repos/o/r -q", "`-q` has no value after it")):
        fresh_prefetch_case()
        completed, report, _ = run("report", "--prefetch-github", "pr view 1",
                                   "--prefetch-github", refused_arguments)
        check(f"--prefetch-github '{refused_arguments}' is refused with exit 2 before gh or "
              f"Codex runs, naming the options that are accepted",
              completed.returncode == 2 and reason in completed.stderr
              and "only commands known to read from GitHub are accepted" in completed.stderr
              and "--include/-i, --paginate and --slurp" in completed.stderr
              and "which may read any repository" in completed.stderr
              and not gh_calls() and not arguments_file.exists(),
              f"exit {completed.returncode}, gh calls {gh_calls()!r}, stderr {completed.stderr!r}")

    fresh_prefetch_case()
    completed, report, _ = run(
        "report",
        "--prefetch-github", "api -i -q .title -H 'Accept: x' repos/o/r/pulls/1",
        "--prefetch-github", "api user --template '- {{.login}}'",
        "--prefetch-github", "api --jq=.[].number --paginate --slurp --cache 1h -p x repos/o/r/pulls",
        "--prefetch-github", "api --jq -XPOST repos/o/r/pulls",
        "--prefetch-github", "api user -q=.login -t='{{.login}}' -H=Accept:x")
    check("`api` with one endpoint and only accepted options passes, a value-taking "
          "option's value is taken as its value even when it starts with \"-\", and a "
          "short option takes its value after = as gh does",
          completed.returncode == 0 and len(gh_calls()) == 5,
          f"exit {completed.returncode}, gh calls {gh_calls()!r}, stderr {completed.stderr!r}")

    fresh_prefetch_case()
    completed, report, _ = run("report", "--prefetch-github", "pr view 1",
                               "--prefetch-github", "issue view 'unclosed")
    check("arguments whose quoting cannot be read get a quoting message, not the read-only "
          "refusal, with exit 2 before gh or Codex runs",
          completed.returncode == 2 and "could not read the quoting" in completed.stderr
          and "every quotation mark closed" in completed.stderr
          and "known to read from GitHub" not in completed.stderr
          and not gh_calls() and not arguments_file.exists(),
          f"exit {completed.returncode}, gh calls {gh_calls()!r}, stderr {completed.stderr!r}")

    fresh_prefetch_case()
    completed, report, _ = run("report", "--prefetch-github", "pr view 1", gh_mode="fail")
    check("a failing gh command exits 1, names the command, its exit code and what gh said, "
          "and Codex is not started",
          completed.returncode == 1 and "`gh pr view 1` exited 1" in completed.stderr
          and "HTTP 404: Not Found" in completed.stderr and not arguments_file.exists(),
          f"exit {completed.returncode}, stderr {completed.stderr!r}")

    fresh_prefetch_case()
    completed, report, elapsed = run("report", "--prefetch-github", "pr view 1",
                                     "--deadline-minutes", "0.02", gh_mode="sleep")
    check("a gh command that passes the deadline is stopped, exits 1, and Codex is not started",
          completed.returncode == 1 and "deadline passed" in completed.stderr
          and "covers every --prefetch-github command and Codex together" in completed.stderr
          and elapsed < 30 and not arguments_file.exists(),
          f"exit {completed.returncode}, {elapsed:.1f}s, stderr {completed.stderr!r}")

    import contextlib
    import importlib.util
    import io
    import types
    spec = importlib.util.spec_from_file_location("runner_under_test", PROGRAM)
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    # In this process HOME is the real one; the cases below must not write in its log-store.
    runner.CODEX_AND_GEMINI_SHARED_WRITABLE_FOLDER = (
        scratch_home / "nedsnodes-logs" / "codex-and-gemini-sandboxed-task-runs-shared-writable-folder")
    runner.common.SANDBOXED_MODELS_READ_ONLY_GITHUB_TOKEN_FILE = (
        scratch_home / "no-read-only-github-token-here")

    # The two deadline-sharing cases run main in this process on a stand-in clock, with
    # stand-ins for gh and Codex: on a real clock a loaded machine can spend the whole
    # deadline on the first gh call, and the cases then fail, or pass without testing.
    def run_on_stand_in_clock(prefetch_commands, codex_process=None):
        """Run main with a 3-second deadline and each of prefetch_commands. The first gh
        call takes 2 s; a later one runs until its timeout stops it.
        Return (exit code, stderr, the timeout each gh call got, the commands started)."""
        clock = [1000.0]
        gh_timeouts, started = [], []

        def gh_run(command, **options):
            gh_timeouts.append(options["timeout"])
            if len(gh_timeouts) > 1:
                raise subprocess.TimeoutExpired(command, options["timeout"])
            clock[0] += 2
            return subprocess.CompletedProcess(command, 0, "gh data", "")

        def popen(command, **options):
            started.append(command)
            return codex_process
        runner.time = types.SimpleNamespace(monotonic=lambda: clock[0], sleep=time.sleep)
        runner.subprocess = types.SimpleNamespace(**{**vars(subprocess), "run": gh_run,
                                                     "Popen": popen})
        prefetch_options = [word for gh_arguments in prefetch_commands
                            for word in ("--prefetch-github", gh_arguments)]
        captured = io.StringIO()
        try:
            with contextlib.redirect_stderr(captured):
                exit_code = runner.main(
                    ["-C", str(checkout), "--brief", str(brief),
                     "-o", str(scratch / "stand-in-clock-report.md"), *prefetch_options,
                     "--deadline-minutes", "0.05"])
        finally:
            runner.time, runner.subprocess = time, subprocess
        return exit_code, captured.getvalue(), gh_timeouts, started

    fresh_prefetch_case()
    exit_code, stderr, gh_timeouts, started = run_on_stand_in_clock(["pr view 1", "pr view 2"])
    check("the deadline bounds all gh commands together: a later command gets only the time "
          "left, and Codex is not started",
          exit_code == 1 and "`gh pr view 2` was still running" in stderr
          and len(gh_timeouts) == 2 and abs(gh_timeouts[0] - 3) < 1e-6
          and abs(gh_timeouts[1] - 1) < 1e-6 and not started,
          f"exit {exit_code}, gh timeouts {gh_timeouts!r}, commands started {started!r}, "
          f"stderr {stderr!r}")

    class CodexRunningPastItsTimeout:
        pid = None

        def __init__(self):
            self.wait_timeouts = []

        def communicate(self, input=None, timeout=None):
            self.wait_timeouts.append(timeout)
            raise subprocess.TimeoutExpired("codex", timeout)
    codex_process = CodexRunningPastItsTimeout()
    stopped = []
    real_stop = runner.stop_process_group
    runner.stop_process_group = stopped.append
    fresh_prefetch_case()
    try:
        exit_code, stderr, gh_timeouts, started = run_on_stand_in_clock(["pr view 1"],
                                                                        codex_process)
    finally:
        runner.stop_process_group = real_stop
    check("Codex gets only the time the --prefetch-github commands left, and the deadline "
          "message says the commands and Codex share it",
          exit_code == 1 and len(started) == 1
          and len(codex_process.wait_timeouts) == 1
          and abs(codex_process.wait_timeouts[0] - 1) < 1e-6 and stopped == [codex_process]
          and "Codex was still running" in stderr
          and "covers every --prefetch-github command and Codex together" in stderr,
          f"exit {exit_code}, Codex wait timeouts {codex_process.wait_timeouts!r}, "
          f"stopped {stopped!r}, stderr {stderr!r}")

    fresh_prefetch_case()
    no_gh_dir = scratch / "no-gh-bin"
    no_gh_dir.mkdir()
    # Without the fake codex, a runner that went on to start Codex would fail first and
    # leave no arguments file to show it. The fake names its interpreter, since this
    # PATH holds no python3.
    codex_without_gh = no_gh_dir / "codex"
    codex_without_gh.write_text(FAKE_CODEX.replace("#!/usr/bin/env python3",
                                                   f"#!{sys.executable}", 1))
    codex_without_gh.chmod(0o755)
    completed = subprocess.run(
        [sys.executable, str(PROGRAM), "-C", str(checkout), "--brief", str(brief),
         "-o", str(scratch / "no-gh-report.md"), "--prefetch-github", "pr view 1"],
        env=dict(os.environ, PATH=str(no_gh_dir), HOME=str(scratch_home),
                 FAKE_CODEX_MODE="report", FAKE_CODEX_ARGUMENTS_FILE=str(arguments_file)),
        capture_output=True, text=True, check=False)
    check("a missing gh exits 1, says gh could not run, and Codex is not started",
          completed.returncode == 1 and "could not run `gh pr view 1`" in completed.stderr
          and not arguments_file.exists(),
          f"exit {completed.returncode}, stderr {completed.stderr!r}")

    # gh is stopped at the deadline, so a run reaches Codex with no time left only when
    # the last gh call ends just at it; a stand-in prefetch that uses up the time shows it.
    fresh_prefetch_case()
    clock = [1000.0]
    real_monotonic = time.monotonic
    runner.time.monotonic = lambda: clock[0]

    def prefetch_using_whole_deadline(commands, data_folder, checkout_folder, deadline,
                                      deadline_minutes):
        clock[0] = deadline
        return [], None
    runner.prefetch_github_data = prefetch_using_whole_deadline
    # A started fake codex would be stopped at once by a zero timeout, before it could
    # leave any trace, so the case records the runner building Codex's command instead.
    codex_commands_built = []

    def codex_command_recorded(*arguments, **options):
        codex_commands_built.append(arguments)
        return [sys.executable, "-c", ""]
    runner.codex_command = codex_command_recorded
    real_stderr, captured = sys.stderr, __import__("io").StringIO()
    sys.stderr = captured
    try:
        exit_code = runner.main(["-C", str(checkout), "--brief", str(brief),
                                 "-o", str(scratch / "no-time-report.md"),
                                 "--prefetch-github", "pr view 1", "--deadline-minutes", "1"])
    finally:
        sys.stderr = real_stderr
        runner.time.monotonic = real_monotonic
    check("when the --prefetch-github commands use the whole deadline, Codex is not started "
          "and the run exits 1 saying so",
          exit_code == 1 and "used the whole 1-minute deadline" in captured.getvalue()
          and "Codex was not started" in captured.getvalue() and not codex_commands_built,
          f"exit {exit_code}, Codex commands built {len(codex_commands_built)}, "
          f"stderr {captured.getvalue()!r}")

    # macOS answers killpg with EPERM while every process left in the group is exiting,
    # which cannot be timed from a test, so a stand-in killpg gives that answer.
    killpg_answers = []
    killpg_calls = []
    killpg_calls_before_each_poll = []
    sleeps = []

    def killpg_answering(group_id, signal_number):
        killpg_calls.append(signal_number)
        answer = killpg_answers.pop(0) if killpg_answers else ProcessLookupError()
        if answer is not None:
            raise answer

    class StoppedProcess:
        pid = 4242

        def wait(self, timeout=None):
            return -15

        def poll(self):
            killpg_calls_before_each_poll.append(len(killpg_calls))
            return -15
    real_killpg, real_sleep = runner.os.killpg, runner.time.sleep
    runner.os.killpg, runner.time.sleep = killpg_answering, sleeps.append
    try:
        killpg_answers[:] = [None, PermissionError(1, "Operation not permitted"),
                             PermissionError(1, "Operation not permitted"),
                             ProcessLookupError()]
        stop_error = None
        try:
            runner.stop_process_group(StoppedProcess())
        except OSError as error:
            stop_error = error
        check("stopping Codex at the deadline waits out macOS's EPERM from a group whose "
              "last processes are exiting, and ends when the group is gone",
              stop_error is None
              and killpg_calls == [signal.SIGTERM] + [signal.SIGKILL] * 3
              and len(sleeps) == 2,
              f"error {stop_error!r}, killpg signals {killpg_calls!r}, sleeps {sleeps!r}")
        # On Linux nothing else catches a retry that skips reaping Codex's zombie.
        check("each retry of a refused stop signal first reaps Codex if it has exited",
              killpg_calls_before_each_poll == [2, 3],
              f"killpg calls made before each poll {killpg_calls_before_each_poll!r}")

        killpg_calls.clear()
        sleeps.clear()
        killpg_answers[:] = [PermissionError(1, "Operation not permitted")
                             for _ in range(runner.EXITING_GROUP_SIGNAL_ATTEMPTS + 5)]
        stop_error = None
        try:
            runner.stop_process_group(StoppedProcess())
        except PermissionError as error:
            stop_error = error
        check("a process group that keeps refusing the stop signal raises PermissionError "
              "after a bounded number of attempts",
              stop_error is not None
              and len(killpg_calls) == runner.EXITING_GROUP_SIGNAL_ATTEMPTS,
              f"error {stop_error!r}, killpg calls {len(killpg_calls)}")
    finally:
        runner.os.killpg, runner.time.sleep = real_killpg, real_sleep

    # A Codex that exits just as the deadline passes is a zombie until reaped, alone in its
    # group; macOS answers killpg for such a group with EPERM, Linux does not.
    zombie_codex = subprocess.Popen([sys.executable, "-c", ""], start_new_session=True)
    time.sleep(0.5)
    stop_started = time.monotonic()
    stop_error = None
    try:
        runner.stop_process_group(zombie_codex)
    except OSError as error:
        stop_error = error
    stop_seconds = time.monotonic() - stop_started
    check("stopping a Codex that has exited but is not yet reaped ends at once, without "
          "an error",
          stop_error is None and stop_seconds < 2 and zombie_codex.returncode is not None,
          f"error {stop_error!r}, took {stop_seconds:.1f}s")

    # A failure to stop Codex at the deadline is not a failure to start it.
    def stop_refused(process):
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        raise PermissionError(1, "Operation not permitted")
    real_stop, real_codex_command = runner.stop_process_group, runner.codex_command
    runner.stop_process_group = stop_refused
    runner.codex_command = lambda *arguments, **options: [
        sys.executable, "-c", "import time; time.sleep(60)"]
    fresh_prefetch_case()
    real_stderr, captured = sys.stderr, __import__("io").StringIO()
    sys.stderr = captured
    main_error = main_exit = None
    try:
        main_exit = runner.main(["-C", str(checkout), "--brief", str(brief),
                                 "-o", str(scratch / "stop-refused-report.md"),
                                 "--deadline-minutes", "0.01"])
    except PermissionError as error:
        main_error = error
    finally:
        sys.stderr = real_stderr
        runner.stop_process_group, runner.codex_command = real_stop, real_codex_command
    check("a failure to stop Codex at the deadline surfaces as that error, not as "
          "\"could not start Codex\"",
          main_error is not None and "could not start Codex" not in captured.getvalue(),
          f"error {main_error!r}, exit {main_exit}, stderr {captured.getvalue()!r}")

    for invalid_deadline in ("0", "-1", "nan", "inf", "1e308"):
        existing_report = scratch / "report-report.md"
        existing_report.write_text("previous report")
        completed, _, _ = run("report", "--deadline-minutes", invalid_deadline)
        check(f"deadline {invalid_deadline} is refused before an existing report is touched",
              completed.returncode == 2 and "--deadline-minutes" in completed.stderr
              and existing_report.read_text() == "previous report", completed.stderr)

    environment_file = Path(str(arguments_file) + ".environment")
    agent_seat_tokens = {"GH_TOKEN": "agent-seat-token", "GITHUB_TOKEN": "agent-seat-token",
                         "GH_ENTERPRISE_TOKEN": "agent-seat-token",
                         "GITHUB_ENTERPRISE_TOKEN": "agent-seat-token"}
    token_folder = scratch_home / ".config" / "nedsnodes-sandboxed-models"
    token_folder.mkdir(parents=True)
    token_file = token_folder / "github-public-repositories-read-only-token"
    token_file.write_text("read-only-token\n")
    completed, report, _ = run("report", extra_environment=agent_seat_tokens)
    environment_seen = json.loads(environment_file.read_text())
    run_log = report.with_name(report.name + ".run.log")
    check("Codex gets the read-only token as GH_TOKEN, gh's config folder beside it, and "
          "none of the agent-seat's tokens",
          completed.returncode == 0 and environment_seen == {
              "GH_TOKEN": "read-only-token", "GITHUB_TOKEN": None,
              "GH_ENTERPRISE_TOKEN": None, "GITHUB_ENTERPRISE_TOKEN": None,
              "GH_CONFIG_DIR": str(token_folder)}
          and "GitHub token" not in run_log.read_text(),
          f"exit {completed.returncode}, {environment_seen!r}, log {run_log.read_text()!r}")

    token_file.write_text(" \n")
    completed, report, _ = run("report", extra_environment=agent_seat_tokens)
    environment_seen = json.loads(environment_file.read_text())
    check("an empty read-only token file: Codex runs with no GitHub token, and the run log's "
          "first line says the file is empty",
          completed.returncode == 0 and set(environment_seen.values()) == {None}
          and run_log.read_text().splitlines()[0].startswith(
              "run-codex-task-from-brief: the read-only GitHub token file ")
          and "is empty" in run_log.read_text().splitlines()[0],
          f"exit {completed.returncode}, {environment_seen!r}, log {run_log.read_text()!r}")

    token_file.chmod(0)
    completed, report, _ = run("report", extra_environment=agent_seat_tokens)
    environment_seen = json.loads(environment_file.read_text())
    token_file.chmod(0o600)
    check("an unreadable read-only token file: Codex runs with no GitHub token, and the run "
          "log's first line says why",
          completed.returncode == 0 and set(environment_seen.values()) == {None}
          and "no read-only GitHub token (" in run_log.read_text().splitlines()[0]
          and "Permission denied" in run_log.read_text().splitlines()[0],
          f"exit {completed.returncode}, {environment_seen!r}, log {run_log.read_text()!r}")

    token_file.unlink()
    completed, report, _ = run("report", extra_environment=agent_seat_tokens)
    environment_seen = json.loads(environment_file.read_text())
    check("a missing read-only token file: Codex runs with no GitHub token, and the run log's "
          "first line says so",
          completed.returncode == 0 and set(environment_seen.values()) == {None}
          and "no read-only GitHub token (" in run_log.read_text().splitlines()[0]
          and "unauthenticated" in run_log.read_text().splitlines()[0],
          f"exit {completed.returncode}, {environment_seen!r}, log {run_log.read_text()!r}")

    completed, report, _ = run("report")
    arguments = json.loads(arguments_file.read_text())
    check("without a log-store on the machine, Codex gets no shared folder",
          completed.returncode == 0
          and not any("shared-writable-folder" in argument for argument in arguments),
          repr(arguments))

    reports_folder = scratch_home / ".claude" / "codex-or-gemini-task-run-reports"
    shutil.rmtree(reports_folder, ignore_errors=True)
    seat_environment = {"CLAUDE_CODE_TASK_LIST_ID": "nedsnodes-test-seat-tasks"}
    copies = []
    for number in ("1", "2"):
        completed, report, _ = run("report", extra_environment=seat_environment)
        copies.append(reports_folder / "test-seat" / "brief" / number / "report.md")
        check(f"without a log-store on the machine, run {number} also saves a copy of its report "
              f"in test-seat/brief/{number}/ of the folder the transcript mirror copies, and "
              f"prints its path",
              completed.returncode == 0 and completed.stdout == f"report: {report}\n"
              and copies[-1].is_file() and copies[-1].read_text() == report.read_text()
              and f"a copy of the report, which goes to the log-store, is at {copies[-1]}\n"
              in completed.stderr,
              f"exit {completed.returncode}, stderr {completed.stderr!r}")
    shutil.rmtree(reports_folder)
    reports_folder.write_text("a file where the folder should be\n")
    completed, report, _ = run("report", extra_environment=seat_environment)
    check("a report copy that cannot be saved exits 1, says so, and leaves the report at -o",
          completed.returncode == 1 and completed.stdout == ""
          and "could not save the copy of the report that goes to the log-store" in completed.stderr
          and f"The report is at {report}." in completed.stderr and report.is_file(),
          f"exit {completed.returncode}, stderr {completed.stderr!r}")
    reports_folder.unlink()

    for name, run_log_path in (("the brief", brief), ("the report", scratch / "report-report.md")):
        arguments_file.unlink(missing_ok=True)
        completed, _, _ = run("report", "--run-log", str(run_log_path))
        check(f"a --run-log naming {name} exits 2 before Codex starts, and the brief is intact",
              completed.returncode == 2 and "must name different files" in completed.stderr
              and not arguments_file.exists() and brief.read_text() == "Do the task.\nSecond line.\n",
              f"exit {completed.returncode}, stderr {completed.stderr!r}")

    arguments_file.unlink(missing_ok=True)
    completed, _, _ = run("report", with_dash_o=False)
    check("without a log-store on the machine, a run without -o exits 2, says -o is required, "
          "and Codex is not started",
          completed.returncode == 2 and "-o is required on this machine" in completed.stderr
          and not arguments_file.exists(),
          f"exit {completed.returncode}, stderr {completed.stderr!r}")

    log_store = scratch_home / "nedsnodes-logs"
    log_store.mkdir()
    completed, report, _ = run("report", extra_environment=seat_environment)
    check("with the log-store on the machine, a run saves no copy of its report for the mirror",
          completed.returncode == 0 and not reports_folder.exists()
          and "a copy of the report" not in completed.stderr,
          f"exit {completed.returncode}, stderr {completed.stderr!r}")
    shutil.rmtree(log_store / "codex-and-gemini-sandboxed-task-runs-shared-writable-folder")
    shared_folder = log_store / "codex-and-gemini-sandboxed-task-runs-shared-writable-folder"
    for seat_environment, seat_folder in (
            ({"CLAUDE_CODE_TASK_LIST_ID": "nedsnodes-test-seat-tasks"}, "test-seat"),
            ({"CLAUDE_CODE_TASK_LIST_ID": ""}, "no-agent-seat-name")):
        for number in ("1", "2"):
            completed, report, _ = run("report", extra_environment=seat_environment)
            arguments = json.loads(arguments_file.read_text())
            run_folder = shared_folder / seat_folder / "brief" / number
            profile = next((argument for argument in arguments if argument.startswith(
                "permissions.codex-task-no-credentials.filesystem=")), "")
            check(f"with the log-store present, the brief's run number {number} gets the folder "
                  f"{seat_folder}/brief/{number}, created, printed, writable in the read-only "
                  f"profile, and named at the end of the brief",
                  completed.returncode == 0 and run_folder.is_dir()
                  and f"this run's folder is {run_folder}\n" in completed.stderr
                  and f'{json.dumps(str(run_folder))}="write"' in profile
                  and not any(json.dumps(str(run_folder.parent)) + "=" in argument
                              for argument in arguments)
                  and prompt_codex_read_from_stdin().startswith(brief.read_text().rstrip())
                  and prompt_codex_read_from_stdin().rstrip().endswith(str(run_folder)),
                  f"exit {completed.returncode}, {arguments!r}")

    brief_folder = shared_folder / "test-seat" / "brief"
    shutil.rmtree(brief_folder)
    seat_environment = {"CLAUDE_CODE_TASK_LIST_ID": "nedsnodes-test-seat-tasks"}
    first, _, _ = run("report", extra_environment=seat_environment, with_dash_o=False)
    second, _, _ = run("report-file-then-final-message", with_dash_o=False,
                       extra_environment={**seat_environment, "FAKE_CODEX_REPORT_FILE": str(
                           brief_folder / "2" / "report.md")})
    reports = [brief_folder / number / "report.md" for number in ("1", "2")]
    check("two runs of one brief without -o keep both reports, each in its own numbered "
          "folder with its run log beside it, and a report Codex wrote there itself is kept",
          first.returncode == 0 and second.returncode == 0
          and first.stdout == f"report: {reports[0]}\n"
          and second.stdout == f"report: {reports[1]}\n"
          and reports[0].read_text() == "the report\n"
          and reports[1].read_text() == "the full report Codex wrote\n"
          and reports[1].with_name("report.md.last-message").read_text()
          == "a short final message\n"
          and all(report.with_name("report.md.run.log").is_file() for report in reports),
          f"exits {first.returncode} and {second.returncode}, stdout {first.stdout!r} and "
          f"{second.stdout!r}, stderr {second.stderr!r}")
    shutil.rmtree(brief_folder, ignore_errors=True)
    (brief_folder / "1").mkdir(parents=True)
    (brief_folder / "notes").mkdir()
    completed, report, _ = run(
        "report", extra_environment={"CLAUDE_CODE_TASK_LIST_ID": "nedsnodes-test-seat-tasks"})
    check("a 1/ already in the brief's folder makes the run take 2/",
          completed.returncode == 0 and (brief_folder / "2").is_dir()
          and f"this run's folder is {brief_folder / '2'}\n" in completed.stderr,
          f"exit {completed.returncode}, stderr {completed.stderr!r}")

    # Another run creating a folder between this run's listing and its mkdir cannot be
    # timed from a test, so a wrapped os.mkdir creates the folder first, as that run would.
    real_mkdir = runner.os.mkdir
    runner_seat_environment = os.environ.get("CLAUDE_CODE_TASK_LIST_ID")
    os.environ["CLAUDE_CODE_TASK_LIST_ID"] = "nedsnodes-test-seat-tasks"
    shutil.rmtree(brief_folder)
    taken_first = []

    def mkdir_beaten_once_by_another_run(path, *rest, **options):
        if Path(path).parent == brief_folder and not taken_first:
            real_mkdir(path, *rest, **options)
            taken_first.append(Path(path).name)
        return real_mkdir(path, *rest, **options)

    def mkdir_always_beaten_by_another_run(path, *rest, **options):
        if Path(path).parent == brief_folder:
            raise FileExistsError(path)
        return real_mkdir(path, *rest, **options)

    try:
        runner.os.mkdir = mkdir_beaten_once_by_another_run
        run_folder = runner.codex_or_gemini_task_run_subfolder_in_shared_writable_folder_create(
            brief)
        check("a run whose number another run takes first creates the next number instead",
              taken_first == ["1"] and run_folder == brief_folder / "2" and run_folder.is_dir(),
              f"{taken_first!r}, {run_folder}")
        runner.os.mkdir = mkdir_always_beaten_by_another_run
        try:
            runner.codex_or_gemini_task_run_subfolder_in_shared_writable_folder_create(brief)
            bounded = "no error"
        except OSError as error:
            bounded = str(error)
        check("when every attempted number is taken, the attempts stop and the error says so",
              bounded.startswith(
                  f"every numbered folder from 3 to "
                  f"{2 + runner.CODEX_OR_GEMINI_TASK_RUN_NUMBERED_FOLDER_CREATE_ATTEMPTS} "
                  f"in {brief_folder}"),
              bounded)
    finally:
        runner.os.mkdir = real_mkdir
        if runner_seat_environment is None:
            os.environ.pop("CLAUDE_CODE_TASK_LIST_ID", None)
        else:
            os.environ["CLAUDE_CODE_TASK_LIST_ID"] = runner_seat_environment

    shutil.rmtree(shared_folder)
    shared_folder.write_text("a file where the shared folder belongs\n")
    arguments_file.unlink()
    completed, report, _ = run("report")
    check("when the run's folder cannot be created, the run exits 1, says so, and Codex is "
          "not started",
          completed.returncode == 1 and "could not create the run's folder in" in completed.stderr
          and not arguments_file.exists(),
          f"exit {completed.returncode}, stderr {completed.stderr!r}")
    shared_folder.unlink()
    log_store.rmdir()

    # A git worktree, so the launcher's commit step runs.
    git_identity = dict(GIT_AUTHOR_NAME="test-seat",
                        GIT_AUTHOR_EMAIL="test-seat@nedschorus.invalid",
                        GIT_COMMITTER_NAME="test-seat",
                        GIT_COMMITTER_EMAIL="test-seat@nedschorus.invalid")
    git_environment = dict(os.environ, HOME=str(scratch_home), **git_identity)
    worktree = scratch / "worktree"

    def git(*words):
        return subprocess.run(["git", "-C", str(worktree), *words], env=git_environment,
                              capture_output=True, text=True, check=True).stdout

    test_suite_runner_calls = scratch / "test-suite-runner-calls.json"

    def fresh_worktree(with_test_suite_runner=True, with_commit=True):
        shutil.rmtree(worktree, ignore_errors=True)
        test_suite_runner_calls.unlink(missing_ok=True)
        worktree.mkdir()
        git("init", "--quiet")
        (worktree / "existing.txt").write_text("before the run\n")
        git("add", "existing.txt")
        if with_test_suite_runner:
            fake_runner = worktree / "scripts" / "run-all-test-suites.py"
            fake_runner.parent.mkdir()
            fake_runner.write_text(FAKE_TEST_SUITE_RUNNER)
            fake_runner.chmod(0o755)
            git("add", "scripts")
        if not with_commit:
            return None
        git("commit", "--quiet", "-m", "start")
        return git("rev-parse", "HEAD").strip()

    def run_in_worktree(writes, *extra, mode="report", test_suite_runner_mode="pass"):
        completed, report, _ = run(mode, *extra, checkout_folder=worktree,
                                   extra_environment={
                                       **git_identity, "FAKE_CODEX_WORKTREE_WRITES": writes,
                                       "FAKE_TEST_SUITE_RUNNER_MODE": test_suite_runner_mode,
                                       "FAKE_TEST_SUITE_RUNNER_CALLS": str(test_suite_runner_calls)})
        return completed, report

    message_file = worktree / "commit-message.txt"

    start = fresh_worktree()
    completed, report = run_in_worktree("change,message", "--sandbox", "workspace-write")
    arguments = json.loads(arguments_file.read_text())
    check("a workspace-write run in a worktree is told where to write its commit message",
          f"commit message for your changes in the file {message_file}:" in prompt_codex_read_from_stdin(),
          repr(prompt_codex_read_from_stdin()))
    check("a workspace-write run that changes the worktree and writes a message is committed "
          "with that message under the caller's git identity, and the message file deleted",
          completed.returncode == 0 and completed.stdout.strip() == f"report: {report}"
          and git("rev-parse", "HEAD~1").strip() == start
          and git("log", "-1", "--format=%an|%B").strip()
          == "test-seat|Codex's subject\n\nCodex's body."
          and git("show", "--name-only", "--format=", "HEAD").split() == ["changed.txt"]
          and not message_file.exists() and git("status", "--porcelain") == ""
          and f"as {git('rev-parse', 'HEAD').strip()}" in completed.stderr,
          f"exit {completed.returncode}, stderr {completed.stderr!r}, log "
          f"{git('log', '--format=%h %an %s')!r}")
    check("after the commit, the worktree's own test-suite runner runs in the worktree on the "
          "suites whose recorded inputs changed since the run's start, leaving its records "
          "unchanged, and its output is copied to stderr",
          test_suite_runner_calls.exists()
          and json.loads(test_suite_runner_calls.read_text()) == [
              str(worktree), ["--only-suites-whose-recorded-inputs-changed-since", start,
                              "--leave-recorded-inputs-and-failure-history-unchanged"]]
          and "PASS scripts/a-test.py (1.0s)" in completed.stderr,
          f"calls {test_suite_runner_calls.read_text() if test_suite_runner_calls.exists() else None!r}")

    # The log-store is gone by here; a file stands where the reports folder should be.
    check("the worktree cases run without the log-store", not log_store.exists())
    shutil.rmtree(reports_folder, ignore_errors=True)
    reports_folder.write_text("a file where the folder should be\n")
    try:
        start = fresh_worktree()
        completed, report = run_in_worktree("change,message", "--sandbox", "workspace-write")
        # Read before the next fresh_worktree() replaces this worktree.
        report_copy_failure_commit_follows_start = git("rev-parse", "HEAD~1").strip() == start
        report_copy_failure_status = git("status", "--porcelain")
        start_for_failing_suites = fresh_worktree()
        failing_suites_completed, _ = run_in_worktree("change,message", "--sandbox", "workspace-write",
                                                      test_suite_runner_mode="fail")
    finally:
        reports_folder.unlink()
    check("a report copy that failed is reported also when the nn-test-suites fail after the commit",
          failing_suites_completed.returncode == 1
          and "failed after its commit" in failing_suites_completed.stderr
          and "could not save the copy of the report that goes to the log-store"
          in failing_suites_completed.stderr,
          f"stderr {failing_suites_completed.stderr!r}")
    check("a write run whose report copy cannot be saved still commits its changes, then exits 1 "
          "saying so",
          completed.returncode == 1 and report_copy_failure_commit_follows_start
          and report_copy_failure_status == ""
          and "could not save the copy of the report that goes to the log-store" in completed.stderr,
          f"exit {completed.returncode}, stderr {completed.stderr!r}")

    start = fresh_worktree()
    completed, report = run_in_worktree("change,message", "--sandbox", "workspace-write",
                                        test_suite_runner_mode="fail")
    check("when nn-test-suites fail after the commit, the run exits 1 naming each failing "
          "suite once, keeps the commit and prints no report line",
          completed.returncode == 1 and git("rev-parse", "HEAD~1").strip() == start
          and "failed after its commit: scripts/a-test.py, scripts/c-test.py." in completed.stderr
          and "The run's commit is kept" in completed.stderr
          and "scripts/b-test.py," not in completed.stderr
          and f"The report is at {report}." in completed.stderr
          and "report:" not in completed.stdout,
          f"exit {completed.returncode}, stderr {completed.stderr!r}")

    start = fresh_worktree()
    completed, report = run_in_worktree("change,message", "--sandbox", "workspace-write",
                                        test_suite_runner_mode="no-verdict")
    check("when the test-suite runner ends without judging every suite, the run exits 1 "
          "saying so, quoting its NOT RUN line, and keeps the commit",
          completed.returncode == 1 and git("rev-parse", "HEAD~1").strip() == start
          and "ended with exit 2 without naming a failing suite" in completed.stderr
          and "  NOT RUN scripts/a-test.py did not start: bwrap failed" in completed.stderr
          and "report:" not in completed.stdout,
          f"exit {completed.returncode}, stderr {completed.stderr!r}")

    start = fresh_worktree(with_test_suite_runner=False)
    completed, report = run_in_worktree("change,message", "--sandbox", "workspace-write")
    check("when the worktree's test-suite runner cannot be started, the run exits 1 saying no "
          "suite was run, and keeps the commit",
          completed.returncode == 1 and git("rev-parse", "HEAD~1").strip() == start
          and "could not start `scripts/run-all-test-suites.py" in completed.stderr
          and "no nn-test-suite was run on the commit" in completed.stderr
          and "report:" not in completed.stdout,
          f"exit {completed.returncode}, stderr {completed.stderr!r}")

    fresh_worktree(with_commit=False)
    arguments_file.unlink(missing_ok=True)
    completed, report = run_in_worktree("change,message", "--sandbox", "workspace-write")
    check("a workspace-write run in a worktree whose HEAD names no commit exits 1 before Codex "
          "starts",
          completed.returncode == 1 and "could not read the commit HEAD is at" in completed.stderr
          and not arguments_file.exists(),
          f"exit {completed.returncode}, stderr {completed.stderr!r}")

    for writes in ("change", "change,empty-message"):
        start = fresh_worktree()
        completed, report = run_in_worktree(writes, "--sandbox", "workspace-write")
        check(f"a workspace-write run with {writes!r} commits nothing, lists the change and "
              f"exits 1",
              completed.returncode == 1 and git("rev-parse", "HEAD").strip() == start
              and "missing or empty" in completed.stderr
              and "?? changed.txt" in completed.stderr
              and "report:" not in completed.stdout,
              f"exit {completed.returncode}, stderr {completed.stderr!r}")

    start = fresh_worktree()
    message_file.write_text("A stale subject from an earlier run\n")
    completed, report = run_in_worktree("change", "--sandbox", "workspace-write")
    check("a commit-message.txt left by an earlier run is deleted before the run, so a run "
          "that writes changes but no message commits nothing and exits 1",
          completed.returncode == 1 and git("rev-parse", "HEAD").strip() == start
          and "missing or empty" in completed.stderr and not message_file.exists(),
          f"exit {completed.returncode}, stderr {completed.stderr!r}")

    for writes in ("", "message"):
        start = fresh_worktree()
        completed, report = run_in_worktree(writes, "--sandbox", "workspace-write")
        check(f"a workspace-write run that changes nothing ({writes!r}) commits nothing, "
              f"leaves no message file, runs no nn-test-suite and exits 0",
              completed.returncode == 0 and git("rev-parse", "HEAD").strip() == start
              and not message_file.exists() and git("status", "--porcelain") == ""
              and not test_suite_runner_calls.exists(),
              f"exit {completed.returncode}, stderr {completed.stderr!r}")

    start = fresh_worktree()
    completed, report = run_in_worktree("change,message")
    arguments = json.loads(arguments_file.read_text())
    check("a read-only run in a worktree is not told to write a commit message, and nothing "
          "is committed",
          completed.returncode == 0 and "commit-message.txt" not in prompt_codex_read_from_stdin()
          and git("rev-parse", "HEAD").strip() == start and message_file.exists(),
          f"exit {completed.returncode}, {prompt_codex_read_from_stdin()!r}")

    start = fresh_worktree()
    completed, report = run_in_worktree("change,message", "--sandbox", "workspace-write",
                                        mode="fail")
    check("a run that fails commits nothing",
          completed.returncode == 1 and git("rev-parse", "HEAD").strip() == start
          and message_file.exists(), f"exit {completed.returncode}")

    start = fresh_worktree()
    hook = worktree / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\necho 'pre-commit: refused for the test' >&2\nexit 1\n")
    hook.chmod(0o755)
    completed, report = run_in_worktree("change,message", "--sandbox", "workspace-write")
    check("when git refuses the commit, the run exits 1 with git's words, and the changes and "
          "the message file are kept",
          completed.returncode == 1 and git("rev-parse", "HEAD").strip() == start
          and "could not commit the run's changes" in completed.stderr
          and "pre-commit: refused for the test" in completed.stderr
          and message_file.exists() and (worktree / "changed.txt").exists(),
          f"exit {completed.returncode}, stderr {completed.stderr!r}")

    # A later --brief or -o on the command line replaces the one run() gives.
    start = fresh_worktree()
    brief_inside = worktree / "fix-brief.md"
    brief_inside.write_text("Do the task.\n")
    report_inside = worktree / "report.md"
    report_inside.write_text("a tracked report from before\n")
    git("add", "report.md")
    git("commit", "--quiet", "-m", "a tracked report")
    start = git("rev-parse", "HEAD").strip()
    arguments_file.unlink(missing_ok=True)
    completed, _ = run_in_worktree("change,message", "--sandbox", "workspace-write",
                                   "--brief", str(brief_inside), "-o", str(report_inside))
    check("a write run whose untracked brief, tracked report, run log and last-message file "
          "lie in the worktree is refused before Codex starts, naming each, and leaves the "
          "worktree as it was",
          completed.returncode == 1 and not arguments_file.exists()
          and "refused the run before the model started" in completed.stderr
          and all(f"{what} {path}\n" in completed.stderr for what, path in (
              ("the brief", brief_inside), ("the report", report_inside),
              ("the run log", worktree / "report.md.run.log"),
              ("<report>.last-message", worktree / "report.md.last-message")))
          and "lie beside the report" in completed.stderr
          and report_inside.read_text() == "a tracked report from before\n"
          and git("rev-parse", "HEAD").strip() == start
          and git("status", "--porcelain", "--untracked-files=all") == "?? fix-brief.md\n",
          f"exit {completed.returncode}, stderr {completed.stderr!r}")

    fresh_worktree()
    (worktree / ".gitignore").write_text("report.md\nreport.md.run.log\nreport.md.last-message\n")
    git("add", ".gitignore")
    git("commit", "--quiet", "-m", "ignore the report")
    start = git("rev-parse", "HEAD").strip()
    gh_log.unlink(missing_ok=True)
    arguments_file.unlink(missing_ok=True)
    completed, _ = run_in_worktree("change,message", "--sandbox", "workspace-write",
                                   "-o", str(report_inside), "--prefetch-github", "pr view 12")
    check("with --prefetch-github, a write run whose <report>.github-data/ alone git does not "
          "ignore is refused before gh or Codex runs, naming only that folder",
          completed.returncode == 1 and not arguments_file.exists() and not gh_log.exists()
          and f"<report>.github-data/ {worktree / 'report.md.github-data'}/\n" in completed.stderr
          and "the report " not in completed.stderr and "the run log " not in completed.stderr,
          f"exit {completed.returncode}, stderr {completed.stderr!r}")
    completed, _ = run_in_worktree("change,message", "--sandbox", "workspace-write",
                                   "-o", str(report_inside))
    check("without --prefetch-github, the same run, its report, run log and last-message file "
          "ignored by git, is not refused and commits only the change",
          completed.returncode == 0 and git("rev-parse", "HEAD~1").strip() == start
          and git("show", "--name-only", "--format=", "HEAD").split() == ["changed.txt"],
          f"exit {completed.returncode}, stderr {completed.stderr!r}")

    fresh_worktree()
    brief_inside.write_text("Do the task.\n")
    git("add", "fix-brief.md")
    git("commit", "--quiet", "-m", "a tracked brief")
    start = git("rev-parse", "HEAD").strip()
    arguments_file.unlink(missing_ok=True)
    completed, _ = run_in_worktree("change,message", "--sandbox", "workspace-write",
                                   "--brief", str(brief_inside))
    check("a write run whose brief git tracks, unchanged, in the worktree is refused before "
          "Codex starts, naming only the brief, and leaves the worktree as it was",
          completed.returncode == 1 and not arguments_file.exists()
          and f"the brief {brief_inside}\n" in completed.stderr
          and "the report " not in completed.stderr
          and "lie beside the report" not in completed.stderr
          and git("rev-parse", "HEAD").strip() == start
          and git("status", "--porcelain", "--untracked-files=all") == "",
          f"exit {completed.returncode}, stderr {completed.stderr!r}")

    fresh_worktree()
    (worktree / ".gitignore").write_text("fix-brief.md\n")
    git("add", ".gitignore")
    git("commit", "--quiet", "-m", "ignore the brief")
    start = git("rev-parse", "HEAD").strip()
    brief_inside.write_text("Do the task.\n")
    completed, _ = run_in_worktree("change,message", "--sandbox", "workspace-write",
                                   "--brief", str(brief_inside))
    check("a write run whose brief git ignores in the worktree is not refused, and its commit "
          "leaves the brief out",
          completed.returncode == 0 and git("rev-parse", "HEAD~1").strip() == start
          and git("show", "--name-only", "--format=", "HEAD").split() == ["changed.txt"],
          f"exit {completed.returncode}, stderr {completed.stderr!r}")

    fresh_worktree()
    (worktree / "reports").mkdir()
    report_through_symlink_folder = scratch / "link-into-worktree"
    report_through_symlink_folder.unlink(missing_ok=True)
    report_through_symlink_folder.symlink_to(worktree / "reports")
    arguments_file.unlink(missing_ok=True)
    completed, _ = run_in_worktree("change,message", "--sandbox", "workspace-write",
                                   "-o", str(report_through_symlink_folder / "report.md"))
    report_through_symlink_folder.unlink()
    check("a report given through a symlink that leads into the worktree is refused, named by "
          "the path the symlink leads to",
          completed.returncode == 1 and not arguments_file.exists()
          and f"the report {worktree / 'reports' / 'report.md'}\n" in completed.stderr,
          f"exit {completed.returncode}, stderr {completed.stderr!r}")

    fresh_worktree()
    brief_inside.write_text("Do the task.\n")
    (worktree / ".git" / "index").write_text("not an index\n")
    arguments_file.unlink(missing_ok=True)
    completed, _ = run_in_worktree("change,message", "--sandbox", "workspace-write",
                                   "--brief", str(brief_inside))
    check("when git cannot tell whether the commit would take the brief, the run exits 1 "
          "with git's words before Codex starts",
          completed.returncode == 1 and not arguments_file.exists()
          and f"could not tell whether the run's commit would take the brief {brief_inside}"
          in completed.stderr and "index file" in completed.stderr,
          f"exit {completed.returncode}, stderr {completed.stderr!r}")

    subfolder = worktree / "subfolder"
    start = fresh_worktree()
    subfolder.mkdir()
    completed, report, _ = run("report", "--sandbox", "workspace-write",
                               checkout_folder=subfolder, extra_environment=git_identity)
    arguments = json.loads(arguments_file.read_text())
    check("a -C below a worktree's top folder is not committed in",
          completed.returncode == 0 and "commit-message.txt" not in prompt_codex_read_from_stdin(),
          repr(prompt_codex_read_from_stdin()))

    empty_brief = scratch / "empty.md"
    empty_brief.write_text("  \n")
    bad_encoding = scratch / "bad-encoding.md"
    bad_encoding.write_bytes(b"\xff")
    for directory, input_file, reason in (
        (scratch / "missing-checkout", brief, "not a directory"),
        (checkout, scratch / "missing-brief", "could not read the brief"),
        (checkout, bad_encoding, "could not read the brief"),
        (checkout, empty_brief, "is empty"),
    ):
        completed = subprocess.run(
            [sys.executable, str(PROGRAM), "-C", str(directory), "--brief", str(input_file),
             "-o", str(scratch / "r.md")], capture_output=True, text=True, check=False)
        check(f"invalid input {input_file.name} in {directory.name} exits 2 with usage and cause",
              completed.returncode == 2 and "usage:" in completed.stderr
              and reason in completed.stderr and not completed.stdout, completed.stderr)

    completed = subprocess.run(
        [sys.executable, str(PROGRAM), "--brief", str(brief), "-o", str(scratch / "r.md")],
        capture_output=True, text=True, check=False)
    check("a missing -C exits 2", completed.returncode == 2, completed.stderr)
finally:
    shutil.rmtree(scratch, ignore_errors=True)

if failures:
    print(f"{len(failures)} case(s) failed: " + ", ".join(failures))
    sys.exit(1)
print("all cases passed")
