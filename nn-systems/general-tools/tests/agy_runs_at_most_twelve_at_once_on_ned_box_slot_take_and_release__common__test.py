#!/usr/bin/env python3
"""Tests for nn-systems/general-tools/agy_runs_at_most_twelve_at_once_on_ned_box_slot_take_and_release__common.py
and its use by the three programs that start agy.

Run: python3 nn-systems/general-tools/tests/agy_runs_at_most_twelve_at_once_on_ned_box_slot_take_and_release__common__test.py

No case runs the real agy or the real bwrap, and each runs with HOME in a scratch
directory, so the machine's own slot files are never touched.

  - 13 agy runs started at once: 12 start agy and the last waits, saying so. Killing one
    program with SIGKILL while its agy lives on leaves its slot taken; once that agy is
    killed too, the waiting run starts.
  - A run waiting for a slot that is killed leaves no slot taken, and starts no agy.
  - A run that ends frees its slot although a process it left behind holds the descriptor.
  - A Gemini task's wait, longer than its deadline, does not use the deadline up.
  - A cold-read-cell's wait, longer than its limit, does not use the limit up, and a cell
    sent SIGTERM while it waits ends without starting agy.
  - Each of the three programs, when the slot files cannot be made, fails and starts no agy.
  - A slot file whose lock fails once it is open: the error comes out and the file is closed.
  - Off Linux no slot is taken and no directory made.

Linux only, as the limit is. Prints one line per case and exits non-zero if any fails.
"""

import contextlib
import errno
import fcntl
import importlib.util
import os
import pathlib
import signal
import subprocess
import sys
import tempfile
import time
from unittest import mock

GENERAL_TOOLS = pathlib.Path(__file__).resolve().parents[1]
COLD_READ = GENERAL_TOOLS.parent / "cold-read"
ROOT = GENERAL_TOOLS.parents[1]
PRINT_PROGRAM = GENERAL_TOOLS / "agy-print-prompt-run-in-empty-home-sandbox.py"
GEMINI_PROGRAM = ROOT / "scripts" / "run-gemini-task-from-brief.py"
WAIT_SECONDS = 60


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


slots = load("agy_run_slot", GENERAL_TOOLS / "agy_runs_at_most_twelve_at_once_on_ned_box_slot_take_and_release__common.py")
fixture = load("cold_read_scratch_repository_fixture", COLD_READ / "tests" / "cold-read-scratch-repository-test-fixture.py")

failures = []


def check(case_name, condition, detail=""):
    print(f"PASS  {case_name}" if condition else f"FAIL  {case_name}: {detail}")
    if not condition:
        failures.append(case_name)


def within(seconds, condition):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.05)
    return condition()


# Writes its own pid to a file named for it, then does what STUB_AGY_MODE says.
STUB_AGY = r'''#!PYTHON
import os, pathlib, subprocess, sys, time
if sys.argv[1:] == ["models"]:
    print("gemini-4-neon-high")
    sys.exit(0)
pathlib.Path(os.environ["STUB_STARTED"], str(os.getpid())).write_text("")
mode = os.environ.get("STUB_AGY_MODE", "stay")
if mode == "stay":
    time.sleep(600)
if mode == "leave-a-child":
    descriptors = [int(name) for name in os.listdir("/proc/self/fd")]
    kept = [d for d in descriptors if os.path.realpath(f"/proc/self/fd/{d}").endswith("slot-00")]
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"], pass_fds=kept,
                             start_new_session=True, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pathlib.Path(os.environ["STUB_CHILD"]).write_text(f"{child.pid} {len(kept)}")
if mode in ("report", "leave-a-child"):
    pathlib.Path(os.environ["STUB_REPORT"]).write_text("STUB AGY REPORT, long enough to count as one.\n" * 40)
print('{"event": "result", "result": {"status": "SUCCESS", "response": "stub answer"}}')
'''


class Scratch:
    """A scratch home, the stubs on PATH, and the directory each started agy writes its pid in."""

    def __init__(self, root):
        self.root = root
        self.home = root / "home"
        (self.home / ".gemini").mkdir(parents=True)
        self.started = root / "started"
        self.started.mkdir()
        self.child = root / "child"
        self.report = root / "checkout" / "report.md"
        self.report.parent.mkdir()
        bin_directory = root / "bin"
        bin_directory.mkdir()
        stub = bin_directory / "agy"
        stub.write_text(STUB_AGY.replace("#!PYTHON", "#!" + sys.executable))
        stub.chmod(0o755)
        sandbox = fixture.install_fake_sandbox_programs(root / "fake-sandbox-programs")
        self.environment = dict(os.environ, HOME=str(self.home), STUB_STARTED=str(self.started),
                                STUB_CHILD=str(self.child), STUB_REPORT=str(self.report),
                                PATH=os.pathsep.join([str(bin_directory), str(sandbox), os.environ["PATH"]]))
        self.processes = []

    def slot_directory(self):
        return self.home / ".local" / "state" / "nedsnodes" / "agy-run-slots"

    def start(self, command, mode="stay", cwd=None):
        error = self.root / f"stderr-{len(self.processes)}"
        with error.open("w") as stream:
            process = subprocess.Popen(command, env=dict(self.environment, STUB_AGY_MODE=mode), cwd=cwd,
                                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                       stderr=stream, start_new_session=True)
        process.error_path = error
        self.processes.append(process)
        return process

    def print_run(self, mode="stay"):
        return self.start([sys.executable, str(PRINT_PROGRAM), "--model", "m", "prompt"], mode)

    def started_pids(self):
        return sorted(int(name) for name in os.listdir(self.started))

    def hold_every_slot(self):
        self.slot_directory().mkdir(parents=True, exist_ok=True)
        handles = []
        for number in range(slots.AGY_RUNS_AT_ONCE_ON_NED_BOX_CEILING):
            handle = open(self.slot_directory() / f"slot-{number:02d}", "a")
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            handles.append(handle)
        return handles

    def slots_free(self):
        free = 0
        for path in sorted(self.slot_directory().glob("slot-*")):
            with open(path, "a") as handle:
                try:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    free += 1
                except BlockingIOError:
                    pass
        return free

    def waits(self, process):
        return within(WAIT_SECONDS, lambda: slots.AGY_RUN_WAITING_FOR_SLOT_PRINTED_STDERR_LINE_PHRASE
                      in process.error_path.read_text())

    def end(self):
        for process in self.processes:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
            process.wait()
        for pid in self.started_pids():
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)
        if self.child.is_file():
            with contextlib.suppress(ProcessLookupError):
                os.kill(int(self.child.read_text().split()[0]), signal.SIGKILL)


@contextlib.contextmanager
def scratch():
    with tempfile.TemporaryDirectory(prefix="agy-run-slot-test-") as temporary:
        one = Scratch(pathlib.Path(temporary).resolve())
        try:
            yield one
        finally:
            one.end()


def thirteen_at_once():
    with scratch() as one:
        runs = [one.print_run() for _ in range(13)]
        within(WAIT_SECONDS, lambda: len(one.started_pids()) >= 12)
        waiting = []
        within(WAIT_SECONDS, lambda: waiting.extend(
            run for run in runs if not waiting
            and slots.AGY_RUN_WAITING_FOR_SLOT_PRINTED_STDERR_LINE_PHRASE in run.error_path.read_text()) or waiting)
        # Longer than two checks for a free slot, so a 13th start would show.
        time.sleep(2.5 * slots.AGY_RUN_SLOT_FREE_CHECK_INTERVAL_SECONDS)
        check("13 at once: 12 start agy, and the last waits and says so",
              len(one.started_pids()) == 12 and len(waiting) == 1 and waiting[0].poll() is None,
              repr((one.started_pids(), len(waiting))))
        agy_pid = one.started_pids()[0]
        # The stand-in bwrap replaces itself with agy, so agy's parent is the program.
        program_pid = int(pathlib.Path(f"/proc/{agy_pid}/stat").read_text().rsplit(")", 1)[1].split()[1])
        parent_is_a_program = program_pid in [run.pid for run in runs]
        check("the first agy's parent is one of the programs", parent_is_a_program, repr(program_pid))
        if not parent_is_a_program:
            return  # SIGKILL would go to a process this suite did not start.
        os.kill(program_pid, signal.SIGKILL)
        time.sleep(2.5 * slots.AGY_RUN_SLOT_FREE_CHECK_INTERVAL_SECONDS)
        check("a program killed while its agy lives on leaves the slot taken",
              len(one.started_pids()) == 12, repr(one.started_pids()))
        os.kill(agy_pid, signal.SIGKILL)
        check("the waiting run starts once the killed run's agy is gone too",
              within(WAIT_SECONDS, lambda: len(one.started_pids()) == 13), repr(one.started_pids()))


def waiting_run_killed():
    with scratch() as one:
        handles = one.hold_every_slot()
        run = one.print_run()
        waited = one.waits(run)
        os.kill(run.pid, signal.SIGTERM)
        run.wait(timeout=WAIT_SECONDS)
        for handle in handles:
            handle.close()
        check("a waiting run killed leaves every slot free and starts no agy",
              waited and one.slots_free() == 12 and one.started_pids() == [],
              repr((waited, one.slots_free(), one.started_pids())))


def child_left_behind():
    for name in ("print", "gemini", "cell"):
        with scratch() as one:
            cwd = None
            if name == "print":
                command = [sys.executable, str(PRINT_PROGRAM), "--model", "m", "prompt"]
            elif name == "gemini":
                command = gemini_command(one, 1)
            else:
                cwd, command = cell_in_scratch_repository(one, 60)
            run = one.start(command, "leave-a-child", cwd=cwd)
            run.wait(timeout=WAIT_SECONDS)
            child, kept = one.child.read_text().split()
            check(f"a {name} run that ends frees its slot although a process it left holds the descriptor",
                  run.returncode == 0 and kept == "1" and pathlib.Path(f"/proc/{child}").exists()
                  and one.slots_free() == len(list(one.slot_directory().glob("slot-*"))) == 1,
                  repr((run.returncode, child, kept, one.slots_free(), run.error_path.read_text())))


def gemini_command(one, deadline_minutes):
    brief = one.root / "brief.md"
    brief.write_text("a task\n")
    return [sys.executable, str(GEMINI_PROGRAM), "-C", str(one.report.parent), "--brief", str(brief),
            "-o", str(one.report), "--run-log", str(one.root / "run.log"),
            "--deadline-minutes", str(deadline_minutes)]


def gemini_wait_does_not_use_the_deadline():
    with scratch() as one:
        handles = one.hold_every_slot()
        run = one.start(gemini_command(one, 0.1), "report")
        waited = one.waits(run)
        time.sleep(8)  # Longer than the deadline of 6 s.
        started_while_held = one.started_pids()
        handles[5].close()
        run.wait(timeout=WAIT_SECONDS)
        check("a Gemini task's wait, longer than its deadline, does not use the deadline up",
              waited and not started_while_held and run.returncode == 0 and one.report.is_file(),
              repr((waited, started_while_held, run.returncode, run.error_path.read_text())))
        check("the Gemini task's slot is free again when it ends", one.slots_free() == 1,
              repr(one.slots_free()))


def cell_in_scratch_repository(one, limit_seconds):
    """A scratch repository's agy cell that kills agy `limit_seconds` after it starts."""
    repository = one.root / "scratch-checkout"
    prompts = repository / ".claude" / "skills" / "cold-read" / "prompts"
    prompts.mkdir(parents=True)
    for prompt in (ROOT / ".claude" / "skills" / "cold-read" / "prompts").glob("*.md"):
        (prompts / prompt.name).write_bytes(prompt.read_bytes())
    (repository / "target.md").write_text("# Target\n\nOne line.\n")
    fixture.commit_seeded_cold_read_scratch_repository(repository)
    cell = repository / "nn-systems" / "cold-read" / "cold-read-agy-cell.py"
    text = cell.read_text()
    for line, value in (("COLD_READ_AGY_CELL_PER_MODEL_RUN_TIMEOUT_SECONDS = 15 * 60\n", limit_seconds),
                        ("COLD_READ_AGY_CELL_KILL_MARGIN_PAST_AGY_PRINT_TIMEOUT_SECONDS = 60\n", 0)):
        assert text.count(line) == 1, line
        text = text.replace(line, line.split("=")[0] + f"= {value}\n")
    cell.write_text(text)
    report = repository / "cold-read-records" / "2026-09-07-slot-aaaaaaa" / "2026-09-07-slot-aaaaaaa--agy-fast-clarify-fast.md"
    report.parent.mkdir(parents=True)
    one.report = report
    one.environment["STUB_REPORT"] = str(report)
    return repository, [sys.executable, str(cell), "--cell", "fast-clarify", "--tier", "fast",
                        "--target", "target.md", "--report", str(report)]


def cell_wait():
    with scratch() as one:
        repository, command = cell_in_scratch_repository(one, 6)
        handles = one.hold_every_slot()
        run = one.start(command, "report", cwd=repository)
        waited = one.waits(run)
        time.sleep(8)
        started_while_held = one.started_pids()
        handles[0].close()
        run.wait(timeout=WAIT_SECONDS)
        check("a cold-read-cell's wait, longer than its limit, does not use the limit up",
              waited and not started_while_held and run.returncode == 0 and one.report.is_file(),
              repr((waited, started_while_held, run.returncode, run.error_path.read_text())))
        check("the cell's slot is free again when it ends", one.slots_free() == 1, repr(one.slots_free()))
    with scratch() as one:
        repository, command = cell_in_scratch_repository(one, 60)
        one.hold = one.hold_every_slot()
        run = one.start(command, "report", cwd=repository)
        waited = one.waits(run)
        os.killpg(run.pid, signal.SIGTERM)
        run.wait(timeout=WAIT_SECONDS)
        for handle in one.hold:
            handle.close()
        check("a cell sent SIGTERM while it waits ends without starting agy and leaves every slot free",
              waited and run.returncode != 0 and one.started_pids() == [] and one.slots_free() == 12
              and not one.report.exists(),
              repr((waited, run.returncode, one.started_pids(), one.slots_free())))


def slot_files_cannot_be_made():
    for name in ("print", "gemini", "cell"):
        with scratch() as one:
            one.slot_directory().parent.mkdir(parents=True)
            one.slot_directory().write_text("a file where the directory goes\n")
            cwd = None
            if name == "print":
                command = [sys.executable, str(PRINT_PROGRAM), "--model", "m", "prompt"]
            elif name == "gemini":
                command = gemini_command(one, 1)
            else:
                cwd, command = cell_in_scratch_repository(one, 60)
            run = one.start(command, "report", cwd=cwd)
            run.wait(timeout=WAIT_SECONDS)
            text = run.error_path.read_text()
            check(f"slot files that cannot be made: the {name} program fails, says so and starts no agy",
                  run.returncode == 1 and str(one.slot_directory()) in text and one.started_pids() == []
                  and "Traceback" not in text and "agent-binary-missing" not in text,
                  repr((run.returncode, text, one.started_pids())))


def slot_lock_fails_after_open():
    with scratch() as one, mock.patch.dict(os.environ, {"HOME": str(one.home)}):
        def lock(descriptor, operation):
            opened.append(descriptor)
            raise OSError(errno.ENOLCK, "No locks available")

        opened = []
        slot = slots.AgyRunSlotOnNedBox("test")
        raised = None
        with mock.patch.object(slots.fcntl, "flock", lock):
            try:
                slot.take()
            except OSError as error:
                raised = error.errno
        still_open = []
        for descriptor in opened:
            with contextlib.suppress(OSError):
                os.fstat(descriptor)
                still_open.append(descriptor)
        check("a lock that fails after the slot file is open raises the error and closes the descriptor",
              raised == errno.ENOLCK and len(opened) == 1 and not still_open and slot.pass_fds == (),
              repr((raised, opened, still_open, slot.pass_fds)))


def off_linux():
    with scratch() as one:
        saved_platform, saved_home = sys.platform, os.environ.get("HOME")
        os.environ["HOME"] = str(one.home)
        sys.platform = "darwin"
        try:
            slot = slots.AgyRunSlotOnNedBox("test")
            slot.take()
            held = slot.pass_fds
            slot.release()
        finally:
            sys.platform = saved_platform
            if saved_home is None:
                del os.environ["HOME"]
            else:
                os.environ["HOME"] = saved_home
        check("off Linux no slot is taken and no directory made",
              held == () and not one.slot_directory().exists(), repr(held))


def main():
    if not sys.platform.startswith("linux"):
        print("SKIP  [this machine cannot run it] every case: the limit is on Linux only.")
        return 0
    for case in (thirteen_at_once, waiting_run_killed, child_left_behind, gemini_wait_does_not_use_the_deadline,
                 cell_wait, slot_files_cannot_be_made, slot_lock_fails_after_open, off_linux):
        case()
    print(f"\n{len(failures)} case(s) failed" if failures else "\nall cases passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
