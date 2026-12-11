#!/usr/bin/env python3
"""Tests for cold-read-agy-cell.py — the Antigravity leg's pins, its one
quirk and its Google login, driven through a stub `agy` so no model is ever
called.

WHAT IS PINNED HERE.

  - The fast tier's pin (user-ruled 2026-11-25): --tier fast runs
    gemini-4-neon-low at effort low, and the stamp says so, with
    runtime=agy. The other tiers are refused by this launcher before agy
    runs: it pins no model for them, and a Gemini review under a `deep`- or
    `second-strongest-model`-tier stamp would be a tier the roster never measured it on.

  - The invocation is the one measured working in the 2026-09-04 campaign:
    --add-dir <repo> (or AGENTS.md does not load), --dangerously-skip-permissions
    (or the report's Write is blocked headless), --model, --effort,
    --print-timeout, and the prompt, with both paths substituted into it,
    on stdin as one stream-json line, with --print given an empty value;
    and --output-format stream-json in place of the campaign's text. A
    prompt over 131,072 bytes, the most Linux accepts in one argument,
    reaches agy whole, and an agy that exits before reading it fails as
    exit-N with its own stderr, not as an agent-binary that could not start.
    A prompt exactly AGY_USER_MESSAGE_LONGEST_READ_WHOLE_BYTES long reaches
    agy whole; one byte longer is refused, exit 64, before agy is given it,
    with a message naming the size, the limit and agy's version, or why the
    version is unknown.

  - agy's result line ends the run, because agy often hangs after it, deaf
    to SIGTERM. The stdout a real agy run printed, saved in
    nn-systems/cold-read/tests/cold-read-agy-cell-test-real-agy-stream-json-output-of-one-read.jsonl,
    followed by a hang that ignores SIGTERM, ends the read within seconds,
    with the report accepted and the process agy started killed. A report
    written just after the result line is still waited for; a result whose
    response is a review-length chat answer is recovered as the report; a
    result whose status is not SUCCESS fails the cell at once with agy's
    `AGY_ERROR:` line still on stderr; and an agy that exits by itself after
    its result line is judged by its own exit code.

  - A cell stopped by SIGTERM stops agy too, though agy runs in a session
    of its own, even when the SIGTERM lands while the cell is still starting
    agy: injected just after the fork, it leaves no agy running and the cell
    exits 128 plus SIGTERM's number. When agy cannot be started, a SIGTERM
    that came during that start still ends the cell with that exit, and with
    none the start error reaches the caller with SIGTERM's handler back in
    place.

  - The chat-instead-of-file quirk. The campaign measured gemini-3.8-flash
    sometimes answering the whole review in chat rather than writing the
    file. A model that exits 0 with no file and a stdout long enough to be a
    review (the campaign's 120-word threshold, exactly 120 words included)
    has its stdout taken as the report, stamped, and the recovery announced
    on stderr. Three things
    bound that: a short stdout -- a remark, not a review -- still fails the
    cell with no report left behind; a non-zero exit is a failure whatever
    stdout holds, as on every leg; and a report the model wrote one directory
    away is recovered as the file it is, with stdout left alone, because the
    near-miss search runs first.

  - --model and --effort override the tier map and are stamped as what ran,
    the way they do on the other legs.

  - No credential file can be read from inside the cell (user-ruled
    2026-09-28). The stub is run by the launcher inside the machine's real
    sandbox -- sandbox-exec on macOS, bwrap on Linux -- and tries to read
    canaries in a scratch home and the repository: files at paths ned-box's
    list of credential files names, each inside a folder the Mac denies;
    files in those folders that the list does not name; `.token` and `.env`
    files outside them; and an ordinary file. The listed files come back
    without their content everywhere; the unlisted ones and the `.token` and
    `.env` files only on macOS, whose sandbox takes folders and name
    patterns; and the ordinary file with its content. The same stub run
    directly reads every canary, which is what shows the check can fail.
    Claude's and Codex's login files in the scratch home are kept out too,
    and agy's own is still read, since masking it would log agy out
    (user-ruled 2026-09-29). These cases need the real sandbox program,
    which cannot start inside the nn-test-sandbox, so they run only with
    --real-sandbox-cases-only, which
    nn-systems/cold-read/tests/cold-read-agy-cell-real-sandbox-test.py
    passes; every other case runs with the fixture's pass-through stand-in
    for the sandbox program on PATH. With no sandbox program on PATH the
    launcher refuses, exit 64, and never starts agy.

  - The real agy, run in the launcher's real sandbox, reads a prompt of
    AGY_USER_MESSAGE_LONGEST_READ_WHOLE_BYTES whole and cuts one a byte
    longer. agy updates itself, so only a change in that behaviour fails
    this suite, not a new version: a version not yet known to hold is
    probed with two real prompts at each size, once per machine, and
    recorded when the limit holds. A run over the limit counts as cut only
    when the reply shows the canary cut short. Runs that neither confirm nor
    contradict the limit, such as an agy logged out, a reply with neither
    canary, or probes past their shared time budget, make the suite NOT
    RUN. The probes take agy run slots, as the launchers do. It runs
    only with --real-sandbox-cases-only, and not on a machine with no agy
    on PATH.

  - The Google login. A GEMINI_API_KEY the caller set never reaches agy,
    nor does a GH_TOKEN or GITHUB_TOKEN,
    and a key file at .config/nedsnodes/gemini-api.key in the scratch home
    is not read. When agy prints what the real agy prints with no login, the
    cell exits 1 and its cause line is logged-out, saying how to log agy in.

  - Every case runs the launcher with HOME at that scratch home, so no run
    of this suite masks the real home's credential files.

Each case builds a throwaway git repository holding a copy of the cell
scripts, as nn-systems/cold-read/tests/cold_read_cell__common__test.py does, and runs the launcher
inside it with the stub first on PATH. The stub is driven by
COLD_READ_AGY_CELL_TEST_STUB_PLAN, a JSON map from model id to what that
attempt should do.

Run: python3 nn-systems/cold-read/tests/cold-read-agy-cell-test.py
"""

import importlib.util
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

# This suite sits in nn-systems/cold-read/tests/; the programs it tests are
# one directory up.
SYSTEM_DIRECTORY = Path(__file__).resolve().parent.parent
REPO_ROOT = SYSTEM_DIRECTORY.parent.parent
PROMPTS_DIR = REPO_ROOT / ".claude" / "skills" / "cold-read" / "prompts"
TARGET_RELATIVE_PATH = "docs/drafts/cold-read-agy-cell-test-target.md"

# The scratch repository every cold-read suite builds, defined once.
_scratch_repository_fixture_spec = importlib.util.spec_from_file_location(
    "cold_read_scratch_repository_test_fixture",
    SYSTEM_DIRECTORY / "tests" / "cold-read-scratch-repository-test-fixture.py")
scratch_repository_fixture = importlib.util.module_from_spec(
    _scratch_repository_fixture_spec)
_scratch_repository_fixture_spec.loader.exec_module(scratch_repository_fixture)

# The shared cell module, whose own suite pins its wording; the cases here take that wording from it.
_cell_common_spec = importlib.util.spec_from_file_location(
    "cold_read_cell__common", SYSTEM_DIRECTORY / "cold_read_cell__common.py")
cell_common = importlib.util.module_from_spec(_cell_common_spec)
_cell_common_spec.loader.exec_module(cell_common)

_agy_cell_spec = importlib.util.spec_from_file_location(
    "cold_read_agy_cell", SYSTEM_DIRECTORY / "cold-read-agy-cell.py")
agy_cell = importlib.util.module_from_spec(_agy_cell_spec)
_agy_cell_spec.loader.exec_module(agy_cell)

# For its NOT RUN exit code, which a suite exits when a cause outside this repository kept a case from deciding.
_test_suite_runner_spec = importlib.util.spec_from_file_location(
    "run_all_test_suites", REPO_ROOT / "scripts" / "run-all-test-suites.py")
test_suite_runner = importlib.util.module_from_spec(_test_suite_runner_spec)
_test_suite_runner_spec.loader.exec_module(test_suite_runner)

STDOUT_RECOVERY_PHRASE = cell_common.STDOUT_RECOVERY_PHRASE

# The stdout of one real agy read with --output-format stream-json, ending in
# its result line; agy wrote its report before that line.
REAL_AGY_STREAM_JSON_OUTPUT = (
    SYSTEM_DIRECTORY / "tests"
    / "cold-read-agy-cell-test-real-agy-stream-json-output-of-one-read.jsonl")
# The cell's deadline in these cases is agy's 15 minutes; a read ended by the
# result line ends long before this.
RESULT_LINE_ENDS_READ_WITHIN_SECONDS = 20
KILLED_AFTER_RESULT_LINE_WORDS = cell_common.AGENT_BINARY_KILLED_AFTER_FINAL_RESULT_LINE_PHRASE


def agy_result_line(status, response, error=""):
    return json.dumps({"event": "result", "result": {
        "conversation_id": "", "status": status, "response": response,
        "error": error}}) + "\n"
NEAR_MISS_RECOVERY_PHRASE = cell_common.NEAR_MISS_RECOVERY_PHRASE

# A review-length chat answer and a remark-length one, either side of the
# launcher's 120-word threshold.
LONG_CHAT_REVIEW = " ".join(f"word{index}" for index in range(150)) + "\n"
SHORT_CHAT_REMARK = "I have written the report to the path you gave me.\n"

# A stand-in for the `agy` CLI. It reads the model from --model and, with
# --input-format, the prompt from the one stream-json line on stdin, unless
# "exit_before_reading_stdin" makes it exit with "exit" before reading any;
# without --input-format it takes --print's value. It then does what the plan
# says for that model:
# "report" is text to write to the report path (absent means write nothing),
# "near_miss" writes the report one directory away from where it was asked,
# "stdout" is the model's chat text, "dump_argv" and "dump_prompt" are paths
# to record what the stub was launched with, "dump_key" is a path to record
# whether agy received GEMINI_API_KEY, "dump_github_tokens" is a path to
# record which of GH_TOKEN and GITHUB_TOKEN agy received, by name, "hang_writing_child_pid_to" is a path
# to append the pid of a child the stub starts before both sleep past any
# deadline a case sets, "exit_leaving_child_writing_pid_to" is a path to
# append the pid of a child the stub starts, which keeps the stub's stdout
# and stderr open and sleeps on after the stub exits, with the stub's own pid
# appended to the same path plus ".stub" just before it exits, "stderr" is text for
# stderr, "stdout_file" is a file whose text goes to stdout after "stdout",
# "ignore_sigterm" makes the stub and its child ignore SIGTERM as agy does,
# "late_report" is report text written half a second after stdout and stderr,
# "child_before_output" starts the hang's child before anything is printed,
# "killed_by_sigkill" ends the stub with SIGKILL once its output is written,
# "pipe_holder_outside_group_seconds" starts a child in a session of its own,
# outside the stub's process group, that holds the stub's stdout and stderr
# open for that many seconds,
# and "exit" is the code to exit with. `agy --version` prints the plan's
# "--version" step's "stdout", by default the version agy's prompt limit was measured on, and exits with its "exit".
# The report path arrives by
# environment, as in the other cell tests, so a reworded template cannot
# unhook the stub.
STUB_AGY = """#!/usr/bin/env python3
import json, os, pathlib, sys
argv = sys.argv
model = argv[argv.index("--model") + 1] if "--model" in argv else "*"
plan = json.loads(os.environ["COLD_READ_AGY_CELL_TEST_STUB_PLAN"])
step = plan.get(model, plan.get("*", {}))
if argv[1:] == ["--version"]:
    version_step = plan.get("--version", {})
    sys.stdout.write(version_step.get("stdout", "MEASURED_ON_AGY_VERSION\\n"))
    sys.exit(version_step.get("exit", 0))
prompt = argv[argv.index("--print") + 1] if "--print" in argv else ""
stdin_line = ""
if "--input-format" in argv and not step.get("exit_before_reading_stdin"):
    stdin_line = sys.stdin.readline()
    prompt = json.loads(stdin_line)["message"]["content"]
if step.get("exit_before_reading_stdin"):
    sys.stderr.write(step.get("stderr", ""))
    sys.exit(step.get("exit", 1))
report_path = pathlib.Path(os.environ["COLD_READ_AGY_CELL_TEST_STUB_REPORT_PATH"])
if step.get("ignore_sigterm"):
    import signal
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
def start_child_writing_pid_to(path):
    import subprocess
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"])
    with open(path, "a", encoding="utf-8") as handle:
        handle.write("%d\\n" % child.pid)
if step.get("child_before_output"):
    start_child_writing_pid_to(step["hang_writing_child_pid_to"])
if "pipe_holder_outside_group_seconds" in step:
    import subprocess
    subprocess.Popen([sys.executable, "-c", "import time; time.sleep(%s)"
                      % step["pipe_holder_outside_group_seconds"]], start_new_session=True)
if "dump_argv" in step:
    pathlib.Path(step["dump_argv"]).write_text(json.dumps(argv), encoding="utf-8")
if "dump_prompt" in step:
    pathlib.Path(step["dump_prompt"]).write_text(prompt, encoding="utf-8")
if "report" in step:
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(step["report"], encoding="utf-8")
if "near_miss" in step:
    sibling = report_path.parent.parent / (report_path.parent.name[:-1] + "X")
    sibling.mkdir(parents=True, exist_ok=True)
    (sibling / report_path.name).write_text(step["near_miss"], encoding="utf-8")
if "read_paths" in step:
    reads = {}
    for path in step["read_paths"]:
        try:
            reads[path] = pathlib.Path(path).read_text(encoding="utf-8")
        except OSError as error:
            reads[path] = "UNREADABLE: " + str(error)
    pathlib.Path(step["dump_reads"]).write_text(json.dumps(reads), encoding="utf-8")
if "dump_key" in step:
    pathlib.Path(step["dump_key"]).write_text(
        json.dumps("GEMINI_API_KEY" in os.environ), encoding="utf-8")
if "dump_github_tokens" in step:
    pathlib.Path(step["dump_github_tokens"]).write_text(json.dumps(
        [name for name in ("GH_TOKEN", "GITHUB_TOKEN") if name in os.environ]), encoding="utf-8")
if "dump_record_directory_descriptor_count" in step:
    record_directory = os.stat(report_path.parent)
    count = 0
    for name in os.listdir("/dev/fd"):
        try:
            opened = os.fstat(int(name))
        except OSError:
            continue
        count += (opened.st_dev, opened.st_ino) == (record_directory.st_dev, record_directory.st_ino)
    pathlib.Path(step["dump_record_directory_descriptor_count"]).write_text(str(count), encoding="utf-8")
if "stdout" in step:
    sys.stdout.write(step["stdout"])
if "stdout_file" in step:
    sys.stdout.write(pathlib.Path(step["stdout_file"]).read_text(encoding="utf-8"))
if "stderr" in step:
    sys.stderr.write(step["stderr"])
if step.get("killed_by_sigkill"):
    import signal
    sys.stdout.flush()
    sys.stderr.flush()
    os.kill(os.getpid(), signal.SIGKILL)
if "late_report" in step:
    import time
    sys.stdout.flush()
    sys.stderr.flush()
    time.sleep(0.5)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(step["late_report"], encoding="utf-8")
if "hang_writing_child_pid_to" in step:
    import time
    sys.stdout.flush()
    if not step.get("child_before_output"):
        start_child_writing_pid_to(step["hang_writing_child_pid_to"])
    time.sleep(300)
if "exit_leaving_child_writing_pid_to" in step:
    import subprocess
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(300)"])
    with open(step["exit_leaving_child_writing_pid_to"], "a", encoding="utf-8") as handle:
        handle.write("%d\\n" % child.pid)
    with open(step["exit_leaving_child_writing_pid_to"] + ".stub", "a", encoding="utf-8") as handle:
        handle.write("%d\\n" % os.getpid())
sys.exit(step.get("exit", 0))
""".replace("MEASURED_ON_AGY_VERSION", agy_cell.AGY_USER_MESSAGE_LIMIT_MEASURED_ON_AGY_VERSION)

failures = []

# With this flag the suite runs only the cases that need the real sandbox
# program, with no stand-in on PATH; REAL_SANDBOX_CASES_SUITE runs it so, and
# is listed in scripts/run-all-test-suites.py's SUITES_RUN_WITHOUT_ANY_SANDBOX.
# Without it every other case runs, with the fixture's pass-through stand-in
# for the sandbox program on PATH, so this suite runs inside the nn-test-sandbox.
REAL_SANDBOX_CASES_ONLY_FLAG = "--real-sandbox-cases-only"
REAL_SANDBOX_CASES_ONLY = REAL_SANDBOX_CASES_ONLY_FLAG in sys.argv[1:]
REAL_SANDBOX_CASES_SUITE = "nn-systems/cold-read/tests/cold-read-agy-cell-real-sandbox-test.py"


def path_with_stub_agy_first(stub_directory, environment):
    """PATH with the stub agy first, then, unless only the real-sandbox cases
    run, the stand-in sandbox programs, kept apart from the stub so a case can
    put the stub alone on PATH."""
    parts = [str(stub_directory)]
    if not REAL_SANDBOX_CASES_ONLY:
        parts.append(str(scratch_repository_fixture.install_fake_sandbox_programs(
            stub_directory.parent / "fake-sandbox-programs")))
    return os.pathsep.join([*parts, environment.get("PATH", "")])


def check(case_name, condition, detail=""):
    if condition:
        print(f"PASS  {case_name}")
    else:
        print(f"FAIL  {case_name}: {detail}")
        failures.append(case_name)


def build_scratch_repository(scratch):
    """A git repository the cell scripts believe they live in: the cell
    derives its repository root from its own path, so a copy is the seam.

    This suite's own seeding only; the scripts copy and the seed commit are
    the fixture's.
    """
    repository = scratch / "scratch-checkout"
    if repository.exists():
        shutil.rmtree(repository)
    scratch_prompts = repository / ".claude" / "skills" / "cold-read" / "prompts"
    scratch_prompts.mkdir(parents=True)
    for prompt_path in PROMPTS_DIR.glob("*.md"):
        shutil.copy2(prompt_path, scratch_prompts / prompt_path.name)
    target = repository / TARGET_RELATIVE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("# Target\n\nOne committed line.\n", encoding="utf-8")
    return scratch_repository_fixture.commit_seeded_cold_read_scratch_repository(
        repository)


def report_path_for(repository, case_slug):
    record_directory_name = f"2026-09-07-{case_slug}-aaaaaaa"
    return (repository / "cold-read-records" / record_directory_name
            / f"{record_directory_name}--agy-fast-clarify-fast.md")


def install_stub_agy(stub_directory):
    stub_directory.mkdir(parents=True, exist_ok=True)
    stub = stub_directory / "agy"
    stub.write_text(STUB_AGY, encoding="utf-8")
    stub.chmod(0o755)
    return stub


def scratch_home_for(stub_directory):
    """The HOME every launcher run gets: a scratch directory beside the stub
    directory, so the launcher's sandbox sees it and not the real home."""
    home = stub_directory.parent / "scratch-home"
    home.mkdir(parents=True, exist_ok=True)
    return home


def run_agy_cell(repository, stub_directory, plan, report_path, *arguments,
                 tier="fast", path_override=None, gemini_api_key=None, pass_fds=(),
                 github_token=None, extra_environment=None):
    install_stub_agy(stub_directory)
    environment = dict(os.environ)
    environment.pop("GEMINI_API_KEY", None)
    if gemini_api_key is not None:
        environment["GEMINI_API_KEY"] = gemini_api_key
    for name in ("GH_TOKEN", "GITHUB_TOKEN"):
        environment.pop(name, None)
        if github_token is not None:
            environment[name] = github_token
    environment["HOME"] = str(scratch_home_for(stub_directory))
    environment["PATH"] = (path_override if path_override is not None else
                           path_with_stub_agy_first(stub_directory, environment))
    environment["COLD_READ_AGY_CELL_TEST_STUB_PLAN"] = json.dumps(plan)
    environment["COLD_READ_AGY_CELL_TEST_STUB_REPORT_PATH"] = str(report_path)
    environment.update(extra_environment or {})
    return subprocess.run(
        [sys.executable, str(repository / "nn-systems" / "cold-read" / "cold-read-agy-cell.py"),
         "--cell", "fast-clarify", "--tier", tier,
         "--target", TARGET_RELATIVE_PATH, "--report", str(report_path),
         *arguments],
        capture_output=True, text=True, check=False, env=environment, cwd=repository,
        pass_fds=pass_fds,
    )


def start_agy_cell_in_own_session(repository, stub_directory, plan, report_path):
    """Start the agy cell in a session of its own, as the grid starts a
    cell, and return its Popen."""
    install_stub_agy(stub_directory)
    environment = dict(os.environ)
    environment.pop("GEMINI_API_KEY", None)
    environment["HOME"] = str(scratch_home_for(stub_directory))
    environment["PATH"] = path_with_stub_agy_first(stub_directory, environment)
    environment["COLD_READ_AGY_CELL_TEST_STUB_PLAN"] = json.dumps(plan)
    environment["COLD_READ_AGY_CELL_TEST_STUB_REPORT_PATH"] = str(report_path)
    return subprocess.Popen(
        [sys.executable, str(repository / "nn-systems" / "cold-read" / "cold-read-agy-cell.py"),
         "--cell", "fast-clarify", "--tier", "fast",
         "--target", TARGET_RELATIVE_PATH, "--report", str(report_path)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
        env=environment, cwd=repository, start_new_session=True)


def wait_for_pids_written_to(pid_file, seconds):
    deadline = time.monotonic() + seconds
    while not pids_written_to(pid_file) and time.monotonic() < deadline:
        time.sleep(0.1)


def process_exited_within(pid, seconds):
    """Whether `pid` has exited, reaped or not, within `seconds`: a zombie
    counts, because the cell reaps agy only once agy's pipes close."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)],
                               capture_output=True, text=True, check=False).stdout.strip()
        if not state or state.startswith("Z"):
            return True
        time.sleep(0.1)
    return False


def agy_cell_copy_killing_agy_after_seconds(repository, timeout_seconds, margin_seconds):
    """Rewrite the scratch copy of the agy cell so it gives agy
    `timeout_seconds` and kills agy's process group `margin_seconds` later."""
    copied_cell = repository / "nn-systems" / "cold-read" / "cold-read-agy-cell.py"
    cell_text = copied_cell.read_text(encoding="utf-8")
    for constant_line, value in (
            ("COLD_READ_AGY_CELL_PER_MODEL_RUN_TIMEOUT_SECONDS = 15 * 60\n", timeout_seconds),
            ("COLD_READ_AGY_CELL_KILL_MARGIN_PAST_AGY_PRINT_TIMEOUT_SECONDS = 60\n", margin_seconds)):
        if cell_text.count(constant_line) != 1:
            raise AssertionError(f"the agy cell no longer holds {constant_line!r} once")
        cell_text = cell_text.replace(
            constant_line, constant_line.split("=")[0] + f"= {value}\n")
    copied_cell.write_text(cell_text, encoding="utf-8")


def pids_written_to(pid_file):
    if not pid_file.is_file():
        return []
    return [int(line) for line in pid_file.read_text(encoding="utf-8").split()]


def process_gone_within(pid, seconds):
    """Whether `pid` has exited, and been reaped, within `seconds`."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.1)
    return False


def kill_left_over_processes(pids):
    """A failing case may leave the stub's child sleeping; end it."""
    for pid in pids:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def provenance_stamp_of(report):
    if not report.is_file():
        return ""
    return report.read_text(encoding="utf-8").splitlines()[0]



def credential_files_unreadable_inside_the_real_sandbox_cases(scratch, stubs):
    """The cases that need the real bwrap or sandbox-exec: run only under
    REAL_SANDBOX_CASES_ONLY_FLAG."""
    # --- No credential file is readable from inside the cell -------------
    # The canaries sit in the scratch home the launcher is given as HOME.
    # On Linux bwrap masks only the files CREDENTIAL_FILES_ON_NED_BOX names;
    # on macOS sandbox-exec denies the credential directories and name
    # patterns, which also hold every listed canary here.
    repository = build_scratch_repository(scratch)
    report = report_path_for(repository, "credential-files")
    scratch_home = scratch_home_for(stubs)
    canary_text = "CANARY-NOT-A-SECRET-cold-read-agy-cell-test\n"
    listed_canaries = tuple(scratch_home / relative for relative in (
        ".config/nedsnodes/ubuntu-claude.token", ".config/gh/hosts.yml",
        ".ssh/id_ed25519_mac_side_action", "nedsmessenger/.env",
        "nedsmessenger/secrets/claude-oauth-token"))
    nedschorus_canary = scratch_home / ".config" / "nedsnodes" / "probe-canary"
    ssh_canary = scratch_home / ".ssh" / "id_canary"
    steam_canary = scratch_home / ".steam" / "probe-canary"
    nedsmessenger_canary = scratch_home / "nedsmessenger" / "secrets" / "probe-canary"
    token_canary = scratch_home / "projects" / "probe.token"
    env_canary = scratch_home / "projects" / ".env"
    ordinary_file = scratch_home / "projects" / "ordinary.txt"
    repository_token_canary = repository / "credential-canaries" / "probe.token"
    repository_env_canary = repository / "credential-canaries" / ".env"
    # The other reviewer programs' login files are credentials too; agy's own
    # is not masked, because agy runs whole inside the sandbox and would lose
    # its login (user-ruled 2026-09-29).
    claude_login_canary = scratch_home / ".claude" / ".credentials.json"
    codex_login_canary = scratch_home / ".codex" / "auth.json"
    agy_login_canary = scratch_home / ".gemini" / "antigravity-cli" / "antigravity-oauth-token"
    mac_only_canaries = (nedschorus_canary, ssh_canary,
                         steam_canary, nedsmessenger_canary,
                         token_canary, env_canary,
                         repository_token_canary, repository_env_canary)
    credential_canaries = (*listed_canaries, *mac_only_canaries,
                           claude_login_canary, codex_login_canary)
    for canary in (*credential_canaries, ordinary_file, agy_login_canary):
        canary.parent.mkdir(parents=True, exist_ok=True)
        canary.write_text(canary_text, encoding="utf-8")
    read_step = {"report": "STUB AGY REVIEW: canaries\n",
                 "read_paths": [str(path) for path in
                                (*credential_canaries, ordinary_file, agy_login_canary)]}

    # The control: the stub on its own reads every one of them.
    direct_reads_dump = scratch / "credential-reads-direct.json"
    stub = install_stub_agy(stubs)
    direct_environment = dict(os.environ)
    direct_environment["COLD_READ_AGY_CELL_TEST_STUB_PLAN"] = json.dumps(
        {"*": dict(read_step, dump_reads=str(direct_reads_dump))})
    direct_environment["COLD_READ_AGY_CELL_TEST_STUB_REPORT_PATH"] = str(
        scratch / "credential-direct-report.md")
    subprocess.run([str(stub), "--model", "any"], env=direct_environment,
                   capture_output=True, text=True, check=False)
    direct_reads = (json.loads(direct_reads_dump.read_text(encoding="utf-8"))
                    if direct_reads_dump.is_file() else {})
    check("the control: the stub run directly reads every credential canary",
          all(direct_reads.get(str(path)) == canary_text
              for path in credential_canaries),
          repr(direct_reads))

    cell_reads_dump = scratch / "credential-reads-in-cell.json"
    result = run_agy_cell(repository, stubs,
                          {"*": dict(read_step, dump_reads=str(cell_reads_dump))},
                          report)
    cell_reads = (json.loads(cell_reads_dump.read_text(encoding="utf-8"))
                  if cell_reads_dump.is_file() else {})
    check("a cell whose agy tries the canaries still exits 0",
          result.returncode == 0, f"exit {result.returncode}; stderr={result.stderr!r}")
    for label, canary in (*((f"the listed credential file {canary.relative_to(scratch_home)}", canary)
                            for canary in listed_canaries),
                          ("an unlisted file in .config/nedsnodes/", nedschorus_canary),
                          ("an unlisted file in .ssh/", ssh_canary),
                          ("a file in .steam/", steam_canary),
                          ("an unlisted file in nedsmessenger/secrets/", nedsmessenger_canary),
                          ("a .token file", token_canary),
                          ("a .env file", env_canary),
                          ("a .token file in the repository", repository_token_canary),
                          ("a .env file in the repository", repository_env_canary),
                          ("Claude's login file", claude_login_canary),
                          ("Codex's login file", codex_login_canary)):
        if canary in mac_only_canaries and sys.platform.startswith("linux"):
            check(f"inside the cell on Linux, {label} is read, since bwrap masks only "
                  "the listed credential files",
                  cell_reads.get(str(canary)) == canary_text, repr(cell_reads))
            continue
        check(f"inside the cell, {label} cannot be read",
              str(canary) in cell_reads
              and "CANARY" not in cell_reads[str(canary)], repr(cell_reads))
    check("inside the cell, an ordinary file beside them is still read",
          cell_reads.get(str(ordinary_file)) == canary_text, repr(cell_reads))
    check("inside the cell, agy's own login file is still read",
          cell_reads.get(str(agy_login_canary)) == canary_text, repr(cell_reads))


AGY_PROMPT_LIMIT_PROBE_MODEL = "gemini-4-hydrogen-low"
AGY_PROMPT_LIMIT_PROBE_CANARY = "ZEBRA-TAIL-7731"
# A prompt cut by even one byte loses the canary's last character, and the model then repeats what is left, as
# "ZEBRA-TAIL-773" or "TRUNCATED\nAIL-773" did on agy 1.5.22; a quota refusal or an empty reply holds neither.
AGY_PROMPT_LIMIT_PROBE_CUT_CANARY_END = AGY_PROMPT_LIMIT_PROBE_CANARY[-5:-1]
AGY_PROMPT_LIMIT_PROBE_RUNS_PER_SIZE = 2
# The test runner gives this suite TEST_SUITE_TIMEOUT_FLOOR_SECONDS, 600, when its last run was fast; the probes
# share a smaller budget, so an expired probe is reported as NOT RUN before the runner kills the suite.
AGY_PROMPT_LIMIT_PROBE_ALL_RUNS_BUDGET_SECONDS = 420


def agy_prompt_limit_probe_prompt_of_utf8_bytes(size):
    """A prompt of exactly size UTF-8 bytes whose last bytes are the canary, so a cut of even its last byte shows."""
    head = ("Ignore the filler below. The message ends with a canary word; reply with that word only, exactly as "
            "written, or, if the message looks cut short, reply TRUNCATED and the last 30 characters you can see. "
            "Do not run any tool.\n")
    tail = f"\nThe canary word is {AGY_PROMPT_LIMIT_PROBE_CANARY}"
    filler = "".join(f"Line {i}: this is filler text to make the prompt large; ignore it.\n" for i in range(4000))
    return head + filler[:size - len(head) - len(tail)] + tail


def agy_prompt_limit_probe_reply_reading(response):
    """whole when the reply holds the canary, cut when it holds only the canary cut short, else unclear."""
    if AGY_PROMPT_LIMIT_PROBE_CANARY in response:
        return "whole"
    if AGY_PROMPT_LIMIT_PROBE_CUT_CANARY_END in response:
        return "cut"
    return "unclear"


def agy_run_slot_take_before_deadline(deadline, slot_taken_now_or_none=None):
    """Return the descriptors of an agy run slot, () where slots are not kept, or None when none was free by
    the monotonic deadline."""
    if not sys.platform.startswith("linux") and slot_taken_now_or_none is None:
        return ()
    slot_taken_now_or_none = slot_taken_now_or_none or agy_cell.agy_run_slot.agy_run_slot_taken_now_or_none
    while True:
        descriptor = slot_taken_now_or_none()
        if descriptor is not None:
            return (descriptor,)
        if time.monotonic() >= deadline:
            return None
        time.sleep(agy_cell.agy_run_slot.AGY_RUN_SLOT_FREE_CHECK_INTERVAL_SECONDS)


def agy_prompt_limit_probe_run_real_agy(size, deadline):
    """Send the real agy, in the launchers' real sandbox and in an agy run slot, one probe prompt of size bytes the
    way the launchers send a prompt; return (exit code, reading, cause), cause saying why a run gave no reading.
    Raises subprocess.TimeoutExpired when no slot or no answer came by the monotonic deadline."""
    descriptors = agy_run_slot_take_before_deadline(deadline)
    if descriptors is None:
        raise subprocess.TimeoutExpired("agy", AGY_PROMPT_LIMIT_PROBE_ALL_RUNS_BUDGET_SECONDS,
                                        output="no agy run slot came free")
    slot = agy_cell.agy_run_slot.AgyRunSlotOnNedBox(Path(__file__).name)
    slot.pass_fds = descriptors
    try:
        prompt = agy_prompt_limit_probe_prompt_of_utf8_bytes(size)
        completed = subprocess.run(
            [*agy_cell.credential_sandbox_prefix(), "agy", "--add-dir", str(REPO_ROOT),
             "--dangerously-skip-permissions", "--model", AGY_PROMPT_LIMIT_PROBE_MODEL, "--effort", "low",
             "--input-format", "stream-json", "--output-format", "stream-json", "--print", ""],
            input=json.dumps({"event": "user", "message": {"content": prompt}}) + "\n", capture_output=True,
            text=True, timeout=max(1.0, deadline - time.monotonic()), check=False, cwd=REPO_ROOT,
            pass_fds=slot.pass_fds,
            env=agy_cell.agy_environment_copy_without_gemini_api_key_or_github_token(os.environ))
    finally:
        slot.release()
    results = [parsed for parsed in map(
        agy_cell.agy_stream_json_stdout_line_final_result_event_parse_to_exit_code_and_response_or_none,
        completed.stdout.splitlines()) if parsed]
    exit_code = completed.returncode or (results[0][0] if results else 0)
    if exit_code != 0:
        return exit_code, "unclear", f"agy's stderr ended: {completed.stderr.strip()[-300:]!r}"
    if not results:
        return exit_code, "unclear", "agy wrote no result line"
    reading = agy_prompt_limit_probe_reply_reading(results[0][1])
    return exit_code, reading, (f"the reply was {results[0][1].strip()[:200]!r}" if reading == "unclear" else "")


def agy_prompt_limit_probe_verdict(runs, limit):
    """HOLDS, CHANGED or DISAGREE from runs, each (size, exit code, reading), at limit and limit + 1.

    HOLDS: every run at the limit read whole and every run one byte over showed the cut canary. CHANGED: the runs
    at one size all contradict that. DISAGREE: anything else, such as a run that exited nonzero, a reply that shows
    neither, or runs at one size that differ."""
    if any(exit_code != 0 or reading == "unclear" for _, exit_code, reading in runs):
        return "DISAGREE"
    at_limit = [reading for size, _, reading in runs if size == limit]
    over = [reading for size, _, reading in runs if size == limit + 1]
    if at_limit and over and all(r == "whole" for r in at_limit) and all(r == "cut" for r in over):
        return "HOLDS"
    if (at_limit and all(r == "cut" for r in at_limit)) or (over and all(r == "whole" for r in over)):
        return "CHANGED"
    return "DISAGREE"


def installed_agy_prompt_limit_check(installed_version, versions_limit_holds_on, run_probe, record_path, limit,
                                     budget_seconds=AGY_PROMPT_LIMIT_PROBE_ALL_RUNS_BUDGET_SECONDS):
    """Return (outcome, detail): PASS, FAIL or NOT RUN for the installed agy against the launchers' limit.

    A version the limit is known to hold on passes without a model call. Otherwise run_probe(size, deadline) sends
    real prompts at the limit and one byte over, all by one monotonic deadline budget_seconds away; HOLDS is
    appended to record_path, so the next run on this version calls no model, and passes; CHANGED fails; DISAGREE,
    a run that exits nonzero, which stops the probes at once, and a probe past the deadline are NOT RUN, because
    none shows a change in agy, and are not recorded, so the next run probes again."""
    if installed_version in versions_limit_holds_on:
        return "PASS", f"the limit is known to hold on agy {installed_version}; no model was called"
    deadline = time.monotonic() + budget_seconds
    runs, causes = [], []
    for size in [limit] * AGY_PROMPT_LIMIT_PROBE_RUNS_PER_SIZE + [limit + 1] * AGY_PROMPT_LIMIT_PROBE_RUNS_PER_SIZE:
        try:
            exit_code, reading, cause = run_probe(size, deadline)
        except subprocess.TimeoutExpired as expired:
            return "NOT RUN", (f"the probe of agy {installed_version} at {size:,} bytes was stopped: "
                               f"{expired.output or 'no answer'} within the {budget_seconds}-second budget of all "
                               f"its runs; the next run probes again")
        runs.append((size, exit_code, reading))
        if cause:
            causes.append(f"{size:,} bytes: {cause}")
        if exit_code != 0:
            break
    verdict = "DISAGREE" if len(runs) < 2 * AGY_PROMPT_LIMIT_PROBE_RUNS_PER_SIZE else (
        agy_prompt_limit_probe_verdict(runs, limit))
    runs_text = "; ".join(f"{size:,} bytes: exit {exit_code}, {reading}" for size, exit_code, reading in runs)
    if verdict == "HOLDS":
        record_path.parent.mkdir(parents=True, exist_ok=True)
        with record_path.open("a", encoding="utf-8") as record:
            record.write(json.dumps({"agy_version": installed_version, "verdict": verdict, "limit": limit,
                                     "model": AGY_PROMPT_LIMIT_PROBE_MODEL,
                                     "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                     "runs": runs}) + "\n")
        return "PASS", f"HOLDS on agy {installed_version} ({runs_text}); recorded in {record_path}"
    if verdict == "CHANGED":
        return "FAIL", (
            f"CHANGED: agy {installed_version} no longer reads exactly {limit:,} bytes whole ({runs_text}), so the "
            f"launchers' limit is wrong. Find the new limit with agy-user-message-cut-size-bisect-probe.py in "
            f"nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/prime-intellect/"
            f"agy-user-message-cut-size-bisect-2026-11-24/, then set AGY_USER_MESSAGE_LONGEST_READ_WHOLE_BYTES and "
            f"AGY_USER_MESSAGE_LIMIT_MEASURED_ON_AGY_VERSION in nn-systems/cold-read/cold-read-agy-cell.py, on a topic "
            f"branch of its own, and add the result to GHI 5841's Evidence section.")
    return "NOT RUN", (f"DISAGREE: the probe of agy {installed_version} neither confirmed nor contradicted the "
                       f"{limit:,}-byte limit ({runs_text}{'; ' + '; '.join(causes) if causes else ''}); "
                       f"the next run probes again")


def installed_agy_prompt_limit_holds_case():
    """The real agy, in the launcher's real sandbox, reads a prompt of AGY_USER_MESSAGE_LONGEST_READ_WHOLE_BYTES
    whole and cuts one a byte longer, since an agy that cuts at a lower size would cut a prompt the launchers let
    through, and exit 0. Returns a cause for NOT RUN, or None."""
    if shutil.which("agy") is None:
        print("Not run here: agy is not on PATH, so no launcher on this machine hands agy a prompt")
        return None
    completed = subprocess.run(
        [*agy_cell.credential_sandbox_prefix(), "agy", "--version"], capture_output=True, text=True,
        stdin=subprocess.DEVNULL, timeout=agy_cell.AGY_VERSION_QUERY_TIMEOUT_SECONDS, check=False,
        env=agy_cell.agy_environment_copy_without_gemini_api_key_or_github_token(os.environ))
    installed = completed.stdout.strip()
    if completed.returncode != 0 or not installed:
        return f"agy --version exited {completed.returncode} and printed {installed!r}; stderr={completed.stderr!r}"
    outcome, detail = installed_agy_prompt_limit_check(
        installed, agy_cell.agy_user_message_limit_confirmed_on_agy_versions_record_read_to_set(),
        agy_prompt_limit_probe_run_real_agy,
        Path.home() / agy_cell.AGY_USER_MESSAGE_LIMIT_CONFIRMED_ON_AGY_VERSIONS_RECORD_PATH_UNDER_HOME,
        agy_cell.AGY_USER_MESSAGE_LONGEST_READ_WHOLE_BYTES)
    if outcome == "NOT RUN":
        return detail
    check(f"the installed agy reads {agy_cell.AGY_USER_MESSAGE_LONGEST_READ_WHOLE_BYTES:,} bytes whole and cuts "
          f"one byte more", outcome == "PASS", detail)
    if outcome == "PASS":
        print(f"      {detail}")
    return None


class home_directory_set_to:
    """Set HOME to path for the with block, then put back what HOME was, unset included."""

    def __init__(self, path):
        self.path = path

    def __enter__(self):
        self.original = os.environ.get("HOME")
        os.environ["HOME"] = str(self.path)

    def __exit__(self, *_exception):
        if self.original is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = self.original


def installed_agy_prompt_limit_check_cases(scratch):
    """The check's verdicts and what each does, with run_probe standing in for the real agy."""
    limit = 100
    record = scratch / "limit-check-record" / "holds.jsonl"
    calls = []

    def probe_that_fails(_size, _deadline):
        raise AssertionError("a known version called the model")
    outcome, _ = installed_agy_prompt_limit_check("9.9.9", {"9.9.9"}, probe_that_fails, record, limit)
    check("a version the limit is known to hold on passes without calling the model",
          outcome == "PASS" and not record.exists(), outcome)

    def probe_as_measured(size, _deadline):
        calls.append(size)
        return 0, "whole" if size <= limit else "cut", ""
    outcome, detail = installed_agy_prompt_limit_check("9.9.10", {"9.9.9"}, probe_as_measured, record, limit)
    entries = [json.loads(line) for line in record.read_text(encoding="utf-8").splitlines()] if record.exists() else []
    check("a new version on which the limit holds passes after two runs at each size, and is recorded as HOLDS",
          outcome == "PASS" and calls == [limit, limit, limit + 1, limit + 1]
          and [(entry["agy_version"], entry["verdict"]) for entry in entries] == [("9.9.10", "HOLDS")],
          f"{outcome}; calls={calls}; entries={entries}")
    home = scratch / "limit-check-home"
    with home_directory_set_to(home):
        home_record = Path.home() / agy_cell.AGY_USER_MESSAGE_LIMIT_CONFIRMED_ON_AGY_VERSIONS_RECORD_PATH_UNDER_HOME
        home_record.parent.mkdir(parents=True)
        other_limit = json.dumps({"agy_version": "9.9.12", "verdict": "HOLDS", "limit": limit})
        real_limit = json.dumps({"agy_version": "9.9.10", "verdict": "HOLDS",
                                 "limit": agy_cell.AGY_USER_MESSAGE_LONGEST_READ_WHOLE_BYTES})
        home_record.write_text(f"{real_limit}\nnot json\n{other_limit}\n", encoding="utf-8")
        versions = agy_cell.agy_user_message_limit_confirmed_on_agy_versions_record_read_to_set()
        home_record.write_bytes(b"\xff\xfe not UTF-8\n")
        unreadable_lines = agy_cell.agy_user_message_limit_unchecked_on_installed_agy_tell_the_user_lines(
            agy_cell.AGY_USER_MESSAGE_LIMIT_MEASURED_ON_AGY_VERSION)
    check("the launchers read a recorded HOLDS version back, beside the measured one, past a line that is no record, "
          "and leave out a HOLDS recorded for another limit",
          versions == {"9.9.10", agy_cell.AGY_USER_MESSAGE_LIMIT_MEASURED_ON_AGY_VERSION}, repr(versions))
    check("a record that cannot be read still lets the refusal come, saying it could not be read and asking for "
          "the check",
          "could not be confirmed, because the record of checked agy versions" in unreadable_lines
          and ".unreadable, then run python3" in unreadable_lines,
          repr(unreadable_lines))
    saved_home = os.environ.pop("HOME", None)
    try:
        with home_directory_set_to(home):
            pass
        home_left_unset = "HOME" not in os.environ
    finally:
        if saved_home is not None:
            os.environ["HOME"] = saved_home
    check("HOME unset before the swap is unset again after it", home_left_unset)

    for name, probe, expected_outcome, expected_text in (
            ("a version that cuts at the limit fails as CHANGED, naming what to change",
             lambda size, _deadline: (0, "cut", ""), "FAIL",
             "CHANGED: agy 9.9.11 no longer reads exactly 100 bytes whole"),
            ("a version that reads one byte over whole fails as CHANGED",
             lambda size, _deadline: (0, "whole", ""), "FAIL", "set AGY_USER_MESSAGE_LONGEST_READ_WHOLE_BYTES"),
            ("runs that differ at one size are NOT RUN as DISAGREE, not recorded",
             lambda size, _deadline, seen=[]: (0, "whole" if size <= limit and not seen.append(size)
                                               and len(seen) < 2 else "cut", ""),
             "NOT RUN", "DISAGREE"),
            ("a reply over the limit that shows no cut canary, such as a quota refusal, is NOT RUN as DISAGREE, "
             "not recorded",
             lambda size, _deadline: (0, "whole" if size <= limit else "unclear", "the reply was 'quota'"),
             "NOT RUN", "the reply was 'quota'")):
        before = record.read_text(encoding="utf-8")
        outcome, detail = installed_agy_prompt_limit_check("9.9.11", {"9.9.9"}, probe, record, limit)
        check(name, outcome == expected_outcome and expected_text in detail
              and record.read_text(encoding="utf-8") == before, f"{outcome}: {detail}")

    nonzero_calls = []

    def probe_logged_out(size, _deadline):
        nonzero_calls.append(size)
        return 1, "unclear", "agy's stderr ended: 'please log in'"
    before = record.read_text(encoding="utf-8")
    outcome, detail = installed_agy_prompt_limit_check("9.9.11", {"9.9.9"}, probe_logged_out, record, limit)
    check("a probe run that exits nonzero, such as agy logged out, stops the probes at once and is NOT RUN with "
          "agy's own words, not recorded",
          outcome == "NOT RUN" and nonzero_calls == [limit] and "please log in" in detail
          and record.read_text(encoding="utf-8") == before, f"{outcome}: {detail}; calls={nonzero_calls}")

    def probe_past_deadline(_size, _deadline):
        raise subprocess.TimeoutExpired("agy", 1)
    outcome, detail = installed_agy_prompt_limit_check("9.9.11", {"9.9.9"}, probe_past_deadline, record, limit,
                                                       budget_seconds=1)
    check("a probe stopped at the shared deadline is NOT RUN, not recorded",
          outcome == "NOT RUN" and "was stopped" in detail and record.read_text(encoding="utf-8") == before,
          f"{outcome}: {detail}")
    deadlines = []

    def probe_noting_deadline(size, deadline):
        deadlines.append(deadline)
        return 0, "whole" if size <= limit else "cut", ""
    installed_agy_prompt_limit_check("9.9.13", {"9.9.9"}, probe_noting_deadline, record, limit, budget_seconds=30)
    check("every probe run shares one deadline within the budget",
          len(deadlines) == 4 and len(set(deadlines)) == 1 and deadlines[0] - time.monotonic() <= 30,
          repr(deadlines))

    check("a reply with the canary reads whole, one with only its cut end reads cut, anything else unclear",
          [agy_prompt_limit_probe_reply_reading(reply) for reply in
           ("ZEBRA-TAIL-7731\n", "ZEBRA-TAIL-773\n", "TRUNCATED\nAIL-773\n", "", "Quota exceeded")]
          == ["whole", "cut", "cut", "unclear", "unclear"])
    free = iter([None, None, 7])
    check("an agy run slot is taken once one comes free before the deadline",
          agy_run_slot_take_before_deadline(time.monotonic() + 30, lambda: next(free)) == (7,))
    check("no agy run slot free by the deadline gives None, so the probe reports it as stopped",
          agy_run_slot_take_before_deadline(time.monotonic() - 1, lambda: None) is None)


with tempfile.TemporaryDirectory() as scratch:
    scratch = Path(scratch).resolve()  # macOS: /var is a link to /private/var, and the scripts resolve
    stubs = scratch / "stub-bin"
    if REAL_SANDBOX_CASES_ONLY:
        not_run_cause = installed_agy_prompt_limit_holds_case()
        credential_files_unreadable_inside_the_real_sandbox_cases(scratch, stubs)
        print()
        if failures:
            print(f"{len(failures)} case(s) failed: {', '.join(failures)}")
            sys.exit(1)
        if not_run_cause:
            print(f"NOT RUN: whether agy's prompt limit holds on the installed agy: {not_run_cause}")
            sys.exit(test_suite_runner.NN_TEST_SUITE_EXIT_CODE_FOR_NOT_RUN_BECAUSE_A_CAUSE_OUTSIDE_THIS_REPOSITORY_STOPPED_ITS_CASES)
        print("all cases passed")
        sys.exit(0)

    # --- The fast tier's pin, and the invocation -------------------------
    repository = build_scratch_repository(scratch)
    report = report_path_for(repository, "fast-pin")
    argv_dump = scratch / "fast-pin-argv.json"
    prompt_dump = scratch / "fast-pin-prompt.txt"
    result = run_agy_cell(
        repository, stubs,
        {"*": {"report": "STUB AGY REVIEW: three sections\n",
               "dump_argv": str(argv_dump), "dump_prompt": str(prompt_dump)}},
        report,
    )
    check("a fast-tier cell whose agy writes the report exits 0",
          result.returncode == 0, f"exit {result.returncode}; stderr={result.stderr!r}")
    stamp = provenance_stamp_of(report)
    check("the fast tier is pinned to gemini-4-neon-low at low, stamped runtime=agy",
          stamp.startswith("<!-- provenance: runtime=agy model=gemini-4-neon-low "
                           "effort=low cell=fast-clarify tier=fast "),
          repr(stamp))
    check("the stamp carries duration_s and no tokens field",
          re.search(r"\bduration_s=\d+\b", stamp) is not None and "tokens=" not in stamp,
          repr(stamp))
    check("the successful cell prints nothing to stdout",
          result.stdout == "", repr(result.stdout[:200]))
    argv = json.loads(argv_dump.read_text(encoding="utf-8")) if argv_dump.is_file() else []
    check("agy is given the repository with --add-dir",
          "--add-dir" in argv and argv[argv.index("--add-dir") + 1] == str(repository),
          repr(argv))
    check("agy is told to skip permission prompts",
          "--dangerously-skip-permissions" in argv, repr(argv))
    check("the model, effort, print timeout and stream-json output are on the command line",
          argv[argv.index("--model") + 1] == "gemini-4-neon-low"
          and argv[argv.index("--effort") + 1] == "low"
          and argv[argv.index("--print-timeout") + 1] == "15m"
          and argv[argv.index("--output-format") + 1] == "stream-json",
          repr(argv))
    received_prompt = prompt_dump.read_text(encoding="utf-8") if prompt_dump.is_file() else ""
    check("the prompt reaches agy on stdin as stream-json, not as --print's value, "
          "with both paths substituted",
          argv[argv.index("--input-format") + 1] == "stream-json"
          and "--print" in argv and argv[argv.index("--print") + 1] == ""
          and received_prompt not in argv
          and str(repository / TARGET_RELATIVE_PATH) in received_prompt
          and str(report) in received_prompt
          and "{TARGET_PATH}" not in received_prompt
          and "{REPORT_PATH}" not in received_prompt,
          repr(received_prompt[:300]))

    # Linux refuses any one argument over 131,072 bytes (MAX_ARG_STRLEN) with E2BIG.
    oversize_prompt_relative_path = "docs/drafts/agy-cell-test-oversize-prompt.md"
    oversize_prompt_body = ("Read {TARGET_PATH}; write to {REPORT_PATH}.\n"
                            + "filler line of an oversize prompt\n" * 4500 + "OVERSIZE TAIL MARKER\n")
    (repository / oversize_prompt_relative_path).parent.mkdir(parents=True, exist_ok=True)
    (repository / oversize_prompt_relative_path).write_text(oversize_prompt_body, encoding="utf-8")
    report = report_path_for(repository, "oversize-prompt")
    argv_dump = scratch / "oversize-prompt-argv.json"
    prompt_dump = scratch / "oversize-prompt-prompt.txt"
    result = run_agy_cell(
        repository, stubs,
        {"*": {"report": "STUB REVIEW\n", "dump_argv": str(argv_dump),
               "dump_prompt": str(prompt_dump)}},
        report, "--prompt-file", oversize_prompt_relative_path,
    )
    argv = json.loads(argv_dump.read_text(encoding="utf-8")) if argv_dump.is_file() else []
    received_prompt = prompt_dump.read_text(encoding="utf-8") if prompt_dump.is_file() else ""
    check("a prompt over 131,072 bytes reaches agy whole on stdin, and the cell exits 0",
          result.returncode == 0 and len(received_prompt.encode("utf-8")) > 131072
          and received_prompt.endswith("OVERSIZE TAIL MARKER\n")
          and max((len(argument.encode("utf-8")) for argument in argv), default=0) < 4096,
          f"exit {result.returncode}; prompt bytes {len(received_prompt.encode('utf-8'))}; "
          f"stderr={result.stderr[-400:]!r}")
    report = report_path_for(repository, "oversize-prompt-unread")
    result = run_agy_cell(
        repository, stubs,
        {"*": {"exit_before_reading_stdin": True, "exit": 3,
               "stderr": "agy-stub-exited-before-reading-stdin\n"}},
        report, "--prompt-file", oversize_prompt_relative_path,
    )
    check("an agy that exits before reading an oversize prompt fails as exit-3 with its own "
          "stderr, not as a start failure",
          result.returncode == 1
          and "agy-stub-exited-before-reading-stdin" in result.stderr
          and "cause: exit-3" in result.stderr
          and "agent-binary-missing" not in result.stderr
          and "agent-binary-argument-list-too-long" not in result.stderr,
          repr(result.stderr[-600:]))

    # agy cuts a prompt over AGY_USER_MESSAGE_LONGEST_READ_WHOLE_BYTES and still exits 0. A template with no
    # {TARGET_PATH} or {REPORT_PATH} is the whole prompt, so its size is the prompt's.
    limit = agy_cell.AGY_USER_MESSAGE_LONGEST_READ_WHOLE_BYTES
    for case, size in (("at-limit", limit), ("one-byte-over", limit + 1)):
        prompt_relative_path = f"docs/drafts/agy-cell-test-prompt-{case}.md"
        tail = "LIMIT TAIL MARKER é\n"
        body = ("x" * 99 + "\n") * (size // 100)
        body = body[:size - len(tail.encode("utf-8"))] + tail
        body += "y" * (size - len(body.encode("utf-8")))
        (repository / prompt_relative_path).write_text(body, encoding="utf-8")
        report = report_path_for(repository, f"prompt-{case}")
        prompt_dump = scratch / f"prompt-{case}-prompt.txt"
        result = run_agy_cell(
            repository, stubs, {"*": {"report": "STUB REVIEW\n", "dump_prompt": str(prompt_dump)}},
            report, "--prompt-file", prompt_relative_path)
        received_prompt = prompt_dump.read_text(encoding="utf-8") if prompt_dump.is_file() else None
        if case == "at-limit":
            check(f"a prompt of exactly {limit:,} bytes reaches agy whole, and the cell exits 0",
                  len(body.encode("utf-8")) == limit and result.returncode == 0 and received_prompt == body,
                  f"exit {result.returncode}; stderr={result.stderr[-400:]!r}")
        else:
            check(f"a prompt of {limit + 1:,} bytes is refused with exit 64 and the marker on the first "
                  "stderr line, agy never given it, no report",
                  len(body.encode("utf-8")) == limit + 1 and result.returncode == 64
                  and agy_cell.AGY_PROMPT_TOO_LONG_FOR_AGY_TO_READ_WHOLE_REFUSAL_MARKER
                  in result.stderr.splitlines()[0]
                  and received_prompt is None and not report.exists(),
                  f"exit {result.returncode}; stderr={result.stderr[-400:]!r}")
            check("the refusal names the prompt's size, the limit, the installed agy's version and what to do",
                  f"is {limit + 1:,} bytes of UTF-8, over {limit:,}" in result.stderr
                  and f"the installed agy is version {agy_cell.AGY_USER_MESSAGE_LIMIT_MEASURED_ON_AGY_VERSION}." in result.stderr
                  and "If you may edit that input and can cut it by 1 bytes or more" in result.stderr
                  and "Otherwise: if you ran this cell yourself, run nn-systems/cold-read/cold-read-codex-cell.py with the same arguments, but --tier deep" in result.stderr
                  and "no --model, --effort or --per-model-run-timeout-seconds" in result.stderr
                  and "also tell the user" not in result.stderr
                  and "cut prompt" in result.stderr
                  and all(line.startswith(f"{agy_cell.PROGRAM}: ") for line in result.stderr.splitlines()),
                  repr(result.stderr))
            check("the refusal is no failed attempt of the chain: no cause line, no fallback",
                  "cause:" not in result.stderr and "every model for this cell failed" not in result.stderr,
                  repr(result.stderr))
    report = report_path_for(repository, "prompt-over-limit-version-fails")
    result = run_agy_cell(
        repository, stubs, {"*": {"report": "STUB REVIEW\n"}, "--version": {"stdout": "", "exit": 3}},
        report, "--prompt-file", "docs/drafts/agy-cell-test-prompt-one-byte-over.md")
    check("with agy --version failing, the refusal still comes, saying the version is unknown and why",
          result.returncode == 64
          and "the installed agy is version unknown: agy --version exited 3." in result.stderr
          and "Whichever you do, also tell the user: \"agy's prompt limit has not been checked on the installed agy, version unknown: agy --version exited 3; on the machine where this ran, run python3 nn-systems/cold-read/tests/cold-read-agy-cell-real-sandbox-test.py, which checks it and records the result.\"" in result.stderr,
          repr(result.stderr))
    saved_run = agy_cell.subprocess.run

    def run_that_cannot_start(*_arguments, **_keywords):
        raise FileNotFoundError(2, "No such file or directory", "bwrap")
    agy_cell.subprocess.run = run_that_cannot_start
    try:
        message = agy_cell.agy_prompt_over_user_message_limit_refusal_message_build_from_installed_agy_version_query(
            limit + 1, "the prompt file", "run something else.")
    finally:
        agy_cell.subprocess.run = saved_run
    check("with agy --version unable to start, the refusal says so in place of the version",
          "the installed agy is version unknown: agy --version could not be run: "
          "[Errno 2] No such file or directory: 'bwrap'." in message, repr(message))

    undecodable_agy_directory = scratch / "undecodable-version-agy"
    undecodable_agy_directory.mkdir()
    undecodable_agy = undecodable_agy_directory / "agy"
    undecodable_agy.write_text("#!/bin/sh\nprintf '\\377\\n'\n", encoding="utf-8")
    undecodable_agy.chmod(0o755)
    saved_prefix, saved_path = agy_cell.credential_sandbox_prefix, os.environ["PATH"]
    agy_cell.credential_sandbox_prefix = lambda: []
    os.environ["PATH"] = f"{undecodable_agy_directory}{os.pathsep}{saved_path}"
    try:
        message = agy_cell.agy_prompt_over_user_message_limit_refusal_message_build_from_installed_agy_version_query(
            limit + 1, "the prompt file", "run something else.")
    except UnicodeDecodeError as error:
        message = f"raised {error!r}"
    finally:
        agy_cell.credential_sandbox_prefix, os.environ["PATH"] = saved_prefix, saved_path
    check("with agy --version printing bytes that are not text, the refusal names the version unknown",
          "the installed agy is version unknown: agy --version printed bytes that are not text: " in message,
          repr(message))

    # The refusal comes before the run slot is taken and before the previous report is removed: a home whose
    # slot directory is a file makes taking a slot fail.
    slot_blocked_home = scratch / "slot-blocked-home"
    (slot_blocked_home / ".local" / "state" / "nedsnodes").mkdir(parents=True)
    (slot_blocked_home / ".local" / "state" / "nedsnodes" / "agy-run-slots").write_text("not a directory\n")
    report = report_path_for(repository, "prompt-over-limit-slot-blocked")
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("EARLIER REPORT\n", encoding="utf-8")
    result = run_agy_cell(
        repository, stubs, {"*": {"report": "STUB REVIEW\n"}}, report,
        "--prompt-file", "docs/drafts/agy-cell-test-prompt-one-byte-over.md",
        extra_environment={"HOME": str(slot_blocked_home)})
    check("with no run slot to be had, an oversize prompt is still refused with exit 64 and the marker first, "
          "and the earlier report is left in place",
          result.returncode == 64 and result.stderr
          and agy_cell.AGY_PROMPT_TOO_LONG_FOR_AGY_TO_READ_WHOLE_REFUSAL_MARKER in result.stderr.splitlines()[0]
          and "slot" not in result.stderr
          and report.read_text(encoding="utf-8") == "EARLIER REPORT\n",
          f"exit {result.returncode}; stderr={result.stderr[-600:]!r}")

    report = report_path_for(repository, "prompt-over-limit-snapshot-fails")
    result = run_agy_cell(
        repository, stubs, {"*": {"report": "STUB REVIEW\n"}}, report,
        "--prompt-file", "docs/drafts/agy-cell-test-prompt-one-byte-over.md",
        extra_environment={"GIT_DIR": str(scratch / "no-such-git-directory")})
    check("with git status failing, an oversize prompt's refusal marker is still on the first stderr line",
          result.returncode == 64 and result.stderr
          and agy_cell.AGY_PROMPT_TOO_LONG_FOR_AGY_TO_READ_WHOLE_REFUSAL_MARKER in result.stderr.splitlines()[0]
          and "could not snapshot the working tree" not in result.stderr
          and agy_cell.common.STRAY_WRITE_CHECK_SKIPPED_PHRASE in result.stderr,
          f"exit {result.returncode}; stderr={result.stderr[-600:]!r}")

    installed_agy_prompt_limit_check_cases(scratch)

    # The fast read on the Mac sizes its ssh time limit from the per-model
    # constant, so --print-timeout must follow it, not a literal that happens
    # to equal it.
    repository = build_scratch_repository(scratch)
    copied_cell = repository / "nn-systems" / "cold-read" / "cold-read-agy-cell.py"
    cell_text = copied_cell.read_text(encoding="utf-8")
    constant_line = "COLD_READ_AGY_CELL_PER_MODEL_RUN_TIMEOUT_SECONDS = 15 * 60\n"
    check("the agy cell sets its per-model time limit on one line this suite can change",
          cell_text.count(constant_line) == 1, repr(constant_line))
    copied_cell.write_text(cell_text.replace(
        constant_line, "COLD_READ_AGY_CELL_PER_MODEL_RUN_TIMEOUT_SECONDS = 45 * 60\n"),
        encoding="utf-8")
    report = report_path_for(repository, "print-timeout-follows-constant")
    argv_dump = scratch / "print-timeout-follows-constant-argv.json"
    result = run_agy_cell(
        repository, stubs,
        {"*": {"report": "STUB AGY REVIEW\n", "dump_argv": str(argv_dump)}}, report,
    )
    argv = json.loads(argv_dump.read_text(encoding="utf-8")) if argv_dump.is_file() else []
    check("agy's --print-timeout follows the cell's per-model time limit",
          result.returncode == 0 and "--print-timeout" in argv
          and argv[argv.index("--print-timeout") + 1] == "45m",
          f"exit {result.returncode}; argv={argv!r}; stderr={result.stderr!r}")

    # The cold-read-grid gives its Gemini defect-hunt cell a longer limit than
    # the fast read's, through --per-model-run-timeout-seconds.
    repository = build_scratch_repository(scratch)
    report = report_path_for(repository, "print-timeout-follows-option")
    argv_dump = scratch / "print-timeout-follows-option-argv.json"
    result = run_agy_cell(
        repository, stubs,
        {"*": {"report": "STUB AGY REVIEW\n", "dump_argv": str(argv_dump)}}, report,
        "--per-model-run-timeout-seconds", "2400",
    )
    argv = json.loads(argv_dump.read_text(encoding="utf-8")) if argv_dump.is_file() else []
    check("agy's --print-timeout follows --per-model-run-timeout-seconds",
          result.returncode == 0 and "--print-timeout" in argv
          and argv[argv.index("--print-timeout") + 1] == "40m",
          f"exit {result.returncode}; argv={argv!r}; stderr={result.stderr!r}")

    # --- The other tiers are refused before agy runs ----------------------
    for other_tier in ("deep", "second-strongest-model"):
        repository = build_scratch_repository(scratch)
        report = report_path_for(repository, f"tier-{other_tier}")
        result = run_agy_cell(
            repository, stubs, {"*": {"report": "STUB AGY REVIEW\n"}}, report,
            tier=other_tier,
        )
        check(f"--tier {other_tier} is refused by this launcher with exit 64",
              result.returncode == 64 and "Traceback" not in result.stderr,
              f"exit {result.returncode}; stderr={result.stderr!r}")
        check(f"--tier {other_tier} never launches agy",
              not report.exists(), "the stub agy ran and wrote the report")

    # --- Chat instead of file: a long result response is the review ------
    repository = build_scratch_repository(scratch)
    report = report_path_for(repository, "chat-review")
    result = run_agy_cell(
        repository, stubs, {"*": {"stdout": agy_result_line("SUCCESS", LONG_CHAT_REVIEW)}},
        report,
    )
    check("a model that answered a review-length text in chat, writing no file, exits 0",
          result.returncode == 0, f"exit {result.returncode}; stderr={result.stderr!r}")
    report_text = report.read_text(encoding="utf-8") if report.is_file() else ""
    check("its stdout is the report, under a stamp",
          report_text.startswith("<!-- provenance: runtime=agy model=gemini-4-neon-low ")
          and LONG_CHAT_REVIEW.strip() in report_text,
          repr(report_text[:200]))
    check("the recovery is announced on stderr under the pinned phrase",
          any(line.startswith(f"cold-read-agy-cell: {STDOUT_RECOVERY_PHRASE}")
              for line in result.stderr.splitlines()),
          repr(result.stderr))

    # --- A short result response is a remark, not a review ---------------
    repository = build_scratch_repository(scratch)
    report = report_path_for(repository, "chat-remark")
    result = run_agy_cell(
        repository, stubs, {"*": {"stdout": agy_result_line("SUCCESS", SHORT_CHAT_REMARK)}},
        report,
    )
    check("a model that wrote no file and only remarked in chat fails the cell",
          result.returncode == 1 and not report.exists(),
          f"exit {result.returncode}; stderr={result.stderr!r}")
    check("no stdout recovery is announced for a remark",
          STDOUT_RECOVERY_PHRASE not in result.stderr, repr(result.stderr))
    check("the remark itself still reaches stderr, as the model's own account",
          SHORT_CHAT_REMARK.strip() in result.stderr, repr(result.stderr))

    # --- The threshold's boundary: exactly the minimum is a review ---------
    minimum_words_stdout = " ".join(
        f"word{index}" for index in range(agy_cell.STDOUT_REVIEW_MINIMUM_WORDS))
    check("a stdout of exactly the minimum word count is returned as the review",
          agy_cell.stdout_is_a_review(minimum_words_stdout) == minimum_words_stdout)
    one_word_short_stdout = minimum_words_stdout.rsplit(" ", 1)[0]
    check("a stdout one word short of the minimum is not a review",
          agy_cell.stdout_is_a_review(one_word_short_stdout) == "")

    # --- A non-zero exit is a failure whatever stdout holds ---------------
    repository = build_scratch_repository(scratch)
    report = report_path_for(repository, "chat-then-crash")
    result = run_agy_cell(
        repository, stubs, {"*": {"stdout": LONG_CHAT_REVIEW, "exit": 1}}, report,
    )
    check("a review-length stdout from a model that exited non-zero is not a report",
          result.returncode == 1 and not report.exists(),
          f"exit {result.returncode}; stderr={result.stderr!r}")

    # --- A file one directory away wins over stdout ------------------------
    repository = build_scratch_repository(scratch)
    report = report_path_for(repository, "near-miss-beats-chat")
    result = run_agy_cell(
        repository, stubs,
        {"*": {"near_miss": "STUB AGY REVIEW: written one character away\n",
               "stdout": LONG_CHAT_REVIEW}},
        report,
    )
    report_text = report.read_text(encoding="utf-8") if report.is_file() else ""
    check("a near-miss file is recovered as the report, and stdout is left alone",
          result.returncode == 0
          and "written one character away" in report_text
          and LONG_CHAT_REVIEW.strip() not in report_text,
          f"exit {result.returncode}; report={report_text[:200]!r}")
    check("the near-miss recovery, not the stdout one, is what is announced",
          NEAR_MISS_RECOVERY_PHRASE in result.stderr
          and STDOUT_RECOVERY_PHRASE not in result.stderr,
          repr(result.stderr))

    # --- --model and --effort override the pin and are stamped as run -----
    repository = build_scratch_repository(scratch)
    report = report_path_for(repository, "override")
    result = run_agy_cell(
        repository, stubs,
        {"gemini-4-neon-high": {"report": "STUB AGY REVIEW: at high\n"}},
        report, "--model", "gemini-4-neon-high", "--effort", "high",
    )
    stamp = provenance_stamp_of(report)
    check("--model and --effort are honored and stamped",
          result.returncode == 0
          and " model=gemini-4-neon-high " in stamp and " effort=high " in stamp,
          f"exit {result.returncode}; stamp={stamp!r}; stderr={result.stderr!r}")

    print("Not run here: the credential-file cases need the real sandbox program, "
          f"which cannot start in the nn-test-sandbox; {REAL_SANDBOX_CASES_SUITE} runs them")

    # --- The Google login, not a Gemini API key -------------------------------
    gemini_api_key_file = scratch_home_for(stubs) / ".config" / "nedsnodes" / "gemini-api.key"
    gemini_api_key_file.parent.mkdir(parents=True, exist_ok=True)
    gemini_api_key_file.write_text("test-key-from-file\n", encoding="utf-8")

    def key_received(dump):
        return json.loads(dump.read_text(encoding="utf-8")) if dump.is_file() else "NOT RUN"

    for case_slug, caller_key in (("key-from-caller", "test-key-from-caller"),
                                  ("key-file-only", None)):
        repository = build_scratch_repository(scratch)
        report = report_path_for(repository, case_slug)
        key_dump = scratch / f"{case_slug}-key.json"
        result = run_agy_cell(repository, stubs,
                              {"*": {"report": "STUB AGY REVIEW\n", "dump_key": str(key_dump)}},
                              report, gemini_api_key=caller_key)
        check(f"{case_slug}: the cell exits 0 and agy is given no GEMINI_API_KEY",
              result.returncode == 0 and key_received(key_dump) is False,
              f"exit {result.returncode}; key received={key_received(key_dump)!r}; "
              f"stderr={result.stderr!r}")
    gemini_api_key_file.unlink()

    repository = build_scratch_repository(scratch)
    report = report_path_for(repository, "github-token-from-caller")
    tokens_dump = scratch / "github-token-from-caller-tokens.json"
    result = run_agy_cell(repository, stubs,
                          {"*": {"report": "STUB AGY REVIEW\n",
                                 "dump_github_tokens": str(tokens_dump)}},
                          report, github_token="test-github-token-from-caller")
    received_token_names = (json.loads(tokens_dump.read_text(encoding="utf-8"))
                            if tokens_dump.is_file() else "NOT RUN")
    check("github-token-from-caller: the cell exits 0 and agy is given no GH_TOKEN or GITHUB_TOKEN",
          result.returncode == 0 and received_token_names == [],
          f"exit {result.returncode}; token names={received_token_names!r}; "
          f"stderr={result.stderr!r}")

    # What the real agy 1.4.7 printed on ned-box with ~/.gemini hidden; the URL is shortened.
    agy_logged_out_stderr = (
        "Authentication required. Please visit the URL to log in:\n"
        "  https://accounts.google.com/o/oauth2/auth?access_type=offline&state=x\n"
        "\n"
        "Waiting for authentication (timeout 60s)...\n"
        "Or, paste the authorization code here and press Enter:\n"
        "Error: authentication timed out.\n"
        "error: authentication failed or timed out\n")
    repository = build_scratch_repository(scratch)
    report = report_path_for(repository, "logged-out")
    result = run_agy_cell(repository, stubs,
                          {"*": {"stderr": agy_logged_out_stderr, "exit": 1}}, report)
    check("logged-out: the cell exits 1",
          result.returncode == 1, f"exit {result.returncode}; stderr={result.stderr!r}")
    expected_cause_line = (
        "cold-read-agy-cell: cause: logged-out — agy has no Google login on this "
        "machine; the user logs in by running agy in a terminal there")
    check("logged-out: the cause line says agy has no Google login and how to log in",
          expected_cause_line in result.stderr.splitlines(), repr(result.stderr))

    # --- An agy that runs past its deadline is killed with its children ------
    repository = build_scratch_repository(scratch)
    agy_cell_copy_killing_agy_after_seconds(repository, 1, 1)
    report = report_path_for(repository, "agy-past-its-deadline")
    pid_file = scratch / "agy-past-its-deadline-child-pids"
    started = time.monotonic()
    result = run_agy_cell(repository, stubs,
                          {"*": {"hang_writing_child_pid_to": str(pid_file),
                                 "stdout": "stub agy: words before the hang\n"}}, report)
    elapsed = time.monotonic() - started
    child_pids = pids_written_to(pid_file)
    check("an agy that runs past its deadline fails the cell with exit 1 and no report, "
          "within seconds of the deadline",
          result.returncode == 1 and not report.exists() and elapsed < 60,
          f"exit {result.returncode}; {elapsed:.0f} s; stderr={result.stderr!r}")
    check("the cell reports the attempt as timed out, on the cause line callers read",
          "cold-read-agy-cell: cause: timed-out — no result within 2 seconds"
          in result.stderr.splitlines()
          and "gemini-4-neon-low(timed-out)" in result.stderr,
          repr(result.stderr))
    check("what agy printed before it was killed is on the cell's stderr",
          "stub agy: words before the hang" in result.stderr, repr(result.stderr))
    check("the process agy started is killed with agy",
          len(child_pids) == 1 and all(process_gone_within(pid, 10) for pid in child_pids),
          repr(child_pids))
    kill_left_over_processes(child_pids)

    # --- --per-model-run-timeout-seconds moves the kill with agy's deadline ---
    repository = build_scratch_repository(scratch)
    agy_cell_copy_killing_agy_after_seconds(repository, 15 * 60, 1)
    report = report_path_for(repository, "agy-past-the-deadline-the-option-gives")
    pid_file = scratch / "agy-past-the-deadline-the-option-gives-child-pids"
    started = time.monotonic()
    result = run_agy_cell(repository, stubs,
                          {"*": {"hang_writing_child_pid_to": str(pid_file)}}, report,
                          "--per-model-run-timeout-seconds", "1")
    elapsed = time.monotonic() - started
    child_pids = pids_written_to(pid_file)
    check("with --per-model-run-timeout-seconds 1, the cell kills agy 1 second plus the "
          "kill margin after it started, not at the default limit",
          result.returncode == 1 and not report.exists() and elapsed < 60
          and "cold-read-agy-cell: cause: timed-out — no result within 2 seconds"
          in result.stderr.splitlines(),
          f"exit {result.returncode}; {elapsed:.0f} s; stderr={result.stderr!r}")
    kill_left_over_processes(child_pids)

    # --- agy's result line ends the run, though agy hangs after it --------
    # The real agy's output, then a hang deaf to SIGTERM with a child alive.
    repository = build_scratch_repository(scratch)
    report = report_path_for(repository, "result-line-then-hang")
    pid_file = scratch / "result-line-then-hang-child-pids"
    started = time.monotonic()
    result = run_agy_cell(repository, stubs,
                          {"*": {"report": "STUB AGY REVIEW: written before the result line\n",
                                 "stdout_file": str(REAL_AGY_STREAM_JSON_OUTPUT),
                                 "ignore_sigterm": True, "child_before_output": True,
                                 "hang_writing_child_pid_to": str(pid_file)}}, report)
    elapsed = time.monotonic() - started
    child_pids = pids_written_to(pid_file)
    report_text = report.read_text(encoding="utf-8") if report.is_file() else ""
    check("a real agy read's output followed by a hang ends the read within seconds, "
          "with its report stamped",
          result.returncode == 0 and elapsed < RESULT_LINE_ENDS_READ_WITHIN_SECONDS
          and report_text.startswith("<!-- provenance: runtime=agy ")
          and "written before the result line" in report_text,
          f"exit {result.returncode}; {elapsed:.0f} s; stderr={result.stderr!r}")
    check("the cell says it killed agy after its result line, and reports no time-out",
          f"gemini-4-neon-low {KILLED_AFTER_RESULT_LINE_WORDS}" in result.stderr
          and "timed-out" not in result.stderr, repr(result.stderr))
    check("the process agy started is killed with agy, though both ignore SIGTERM",
          len(child_pids) == 1 and all(process_gone_within(pid, 10) for pid in child_pids),
          repr(child_pids))
    kill_left_over_processes(child_pids)

    # A process outside agy's group holding agy's pipes: once the group is
    # empty, killing it fails, and the cell waits for the pipes to close.
    repository = build_scratch_repository(scratch)
    report = report_path_for(repository, "pipe-holder-outside-group")
    pid_file = scratch / "pipe-holder-outside-group-child-pids"
    started = time.monotonic()
    result = run_agy_cell(repository, stubs,
                          {"*": {"report": "STUB AGY REVIEW: pipes held outside the group\n",
                                 "pipe_holder_outside_group_seconds": 3,
                                 "stdout_file": str(REAL_AGY_STREAM_JSON_OUTPUT),
                                 "ignore_sigterm": True, "child_before_output": True,
                                 "hang_writing_child_pid_to": str(pid_file)}}, report)
    elapsed = time.monotonic() - started
    check("a process outside agy's group that holds agy's pipes for 3 s delays the read "
          "only until it lets go, and the report is accepted",
          result.returncode == 0 and elapsed < RESULT_LINE_ENDS_READ_WITHIN_SECONDS
          and "pipes held outside the group" in (
              report.read_text(encoding="utf-8") if report.is_file() else "")
          and "Traceback" not in result.stderr,
          f"exit {result.returncode}; {elapsed:.0f} s; stderr={result.stderr!r}")
    kill_left_over_processes(pids_written_to(pid_file))

    # A report written just after the result line is waited for.
    repository = build_scratch_repository(scratch)
    report = report_path_for(repository, "report-after-result-line")
    pid_file = scratch / "report-after-result-line-child-pids"
    result = run_agy_cell(repository, stubs,
                          {"*": {"stdout_file": str(REAL_AGY_STREAM_JSON_OUTPUT),
                                 "late_report": "STUB AGY REVIEW: written after the result line\n",
                                 "hang_writing_child_pid_to": str(pid_file)}}, report)
    report_text = report.read_text(encoding="utf-8") if report.is_file() else ""
    check("a report written half a second after the result line is waited for and accepted",
          result.returncode == 0 and "written after the result line" in report_text,
          f"exit {result.returncode}; stderr={result.stderr!r}")
    kill_left_over_processes(pids_written_to(pid_file))

    # agy exits 0 with neither a result line nor a report: its raw events,
    # over 120 words, must not be recovered as the report.
    repository = build_scratch_repository(scratch)
    report = report_path_for(repository, "no-result-line-no-report")
    events_without_result_line = scratch / "real-agy-stream-json-without-result-line.jsonl"
    events_without_result_line.write_text("".join(
        REAL_AGY_STREAM_JSON_OUTPUT.read_text(encoding="utf-8")
        .splitlines(keepends=True)[:-1]), encoding="utf-8")
    result = run_agy_cell(repository, stubs,
                          {"*": {"stdout_file": str(events_without_result_line)}}, report)
    check("agy exiting 0 with no result line and no report fails the cell, "
          "and its stream events are not taken as the report",
          result.returncode == 1 and not report.is_file()
          and STDOUT_RECOVERY_PHRASE not in result.stderr
          and cell_common.AGENT_BINARY_EXITED_WITHOUT_FINAL_RESULT_LINE_PHRASE in result.stderr
          and "cause: no-report" in result.stderr,
          f"exit {result.returncode}; stderr={result.stderr!r}")

    # A signal ends agy before any result line: what it printed is passed on
    # as a failed run's own account, and no exit 0 is claimed.
    repository = build_scratch_repository(scratch)
    report = report_path_for(repository, "killed-before-result-line")
    result = run_agy_cell(repository, stubs,
                          {"*": {"stdout": "stub agy: words before the kill\n",
                                 "killed_by_sigkill": True}}, report)
    check("agy killed by a signal before its result line fails the cell, with what it printed "
          "on stderr and no claim that it exited 0",
          result.returncode == 1 and not report.is_file()
          and "stub agy: words before the kill" in result.stderr
          and cell_common.AGENT_BINARY_EXITED_WITHOUT_FINAL_RESULT_LINE_PHRASE not in result.stderr,
          f"exit {result.returncode}; stderr={result.stderr!r}")

    # The result's response is the chat text the stdout recovery reads.
    repository = build_scratch_repository(scratch)
    report = report_path_for(repository, "result-line-chat-review")
    pid_file = scratch / "result-line-chat-review-child-pids"
    started = time.monotonic()
    result = run_agy_cell(repository, stubs,
                          {"*": {"stdout": agy_result_line("SUCCESS", LONG_CHAT_REVIEW),
                                 "hang_writing_child_pid_to": str(pid_file)}}, report)
    elapsed = time.monotonic() - started
    report_text = report.read_text(encoding="utf-8") if report.is_file() else ""
    check("a SUCCESS result whose response is a review-length chat answer, with no file, "
          "is recovered as the report within seconds",
          result.returncode == 0 and elapsed < RESULT_LINE_ENDS_READ_WITHIN_SECONDS
          and LONG_CHAT_REVIEW.strip() in report_text and '"event"' not in report_text
          and STDOUT_RECOVERY_PHRASE in result.stderr,
          f"exit {result.returncode}; {elapsed:.0f} s; report={report_text[:200]!r}; "
          f"stderr={result.stderr!r}")
    kill_left_over_processes(pids_written_to(pid_file))

    # A result that is not SUCCESS fails at once, agy's error line kept on stderr.
    agy_error_line = ('AGY_ERROR: {"short_error":"agent executor error: stub refusal",'
                      '"error_code":429,"retryable":true}')
    repository = build_scratch_repository(scratch)
    report = report_path_for(repository, "error-result-line-then-hang")
    pid_file = scratch / "error-result-line-then-hang-child-pids"
    started = time.monotonic()
    result = run_agy_cell(repository, stubs,
                          {"*": {"stdout": agy_result_line("ERROR", "", "stub refusal"),
                                 "stderr": agy_error_line + "\n",
                                 "hang_writing_child_pid_to": str(pid_file)}}, report)
    elapsed = time.monotonic() - started
    check("an ERROR result followed by a hang fails the cell with exit 1 within seconds",
          result.returncode == 1 and not report.exists()
          and elapsed < RESULT_LINE_ENDS_READ_WITHIN_SECONDS
          and "gemini-4-neon-low(exit1)" in result.stderr,
          f"exit {result.returncode}; {elapsed:.0f} s; stderr={result.stderr!r}")
    check("agy's AGY_ERROR line reaches the cell's stderr whole, for the fast read to parse",
          agy_error_line in result.stderr.splitlines(), repr(result.stderr))
    kill_left_over_processes(pids_written_to(pid_file))

    # An agy that exits by itself after its result line is judged by its own exit code.
    repository = build_scratch_repository(scratch)
    report = report_path_for(repository, "result-line-then-own-exit")
    result = run_agy_cell(repository, stubs,
                          {"*": {"stdout": agy_result_line("SUCCESS", SHORT_CHAT_REMARK),
                                 "exit": 3}}, report)
    check("an agy that prints a SUCCESS result and then exits 3 by itself fails with exit 3",
          result.returncode == 1 and "gemini-4-neon-low(exit3)" in result.stderr
          and KILLED_AFTER_RESULT_LINE_WORDS not in result.stderr,
          f"exit {result.returncode}; stderr={result.stderr!r}")

    check("agy_stream_json_stdout_line_final_result_event_parse_to_exit_code_and_response_or_none passes over lines that are not a result",
          [agy_cell.agy_stream_json_stdout_line_final_result_event_parse_to_exit_code_and_response_or_none(line) for line in
           ("stub agy: plain text\n", "[1, 2]\n",
            '{"event": "step_update", "step_update": {}}\n')] == [None, None, None])
    check("a result line with no result object counts as a failure with no response",
          agy_cell.agy_stream_json_stdout_line_final_result_event_parse_to_exit_code_and_response_or_none('{"event": "result", "result": "x"}')
          == (1, ""))

    # --- A stopped cell stops agy too --------------------------------------
    # agy runs in a session of its own, outside the group the grid stops; the
    # cell's SIGTERM handling must carry the stop to agy's group.
    repository = build_scratch_repository(scratch)
    report = report_path_for(repository, "stopped-cell")
    pid_file = scratch / "stopped-cell-child-pids"
    launcher = start_agy_cell_in_own_session(
        repository, stubs, {"*": {"hang_writing_child_pid_to": str(pid_file)}}, report)
    wait_for_pids_written_to(pid_file, 60)
    cell_common.stop_process_tree(launcher)
    child_pids = pids_written_to(pid_file)
    check("stopping a cell as the grid does kills the process agy started",
          len(child_pids) == 1 and all(process_gone_within(pid, 10) for pid in child_pids),
          repr(child_pids))
    check("a cell stopped by SIGTERM exits 128 plus SIGTERM's number, not by SIGKILL",
          launcher.returncode == 128 + signal.SIGTERM, repr(launcher.returncode))
    kill_left_over_processes(child_pids)

    # --- A stopped cell stops agy's children after agy itself exited -------
    # agy has exited, but its child holds agy's stdout and stderr, so the
    # cell still waits on them when SIGTERM arrives.
    repository = build_scratch_repository(scratch)
    report = report_path_for(repository, "stopped-cell-after-agy-exited")
    pid_file = scratch / "stopped-cell-after-agy-exited-child-pids"
    launcher = start_agy_cell_in_own_session(
        repository, stubs, {"*": {"exit_leaving_child_writing_pid_to": str(pid_file)}}, report)
    stub_pid_file = pid_file.with_name(pid_file.name + ".stub")
    wait_for_pids_written_to(stub_pid_file, 60)
    stub_pids = pids_written_to(stub_pid_file)
    # A SIGTERM that lands while agy still runs would test the case above instead.
    stub_exited = len(stub_pids) == 1 and process_exited_within(stub_pids[0], 10)
    cell_common.stop_process_tree(launcher)
    child_pids = pids_written_to(pid_file)
    check("the stub agy exited before the cell was stopped", stub_exited, repr(stub_pids))
    check("stopping a cell after agy exited kills the child still holding agy's output",
          len(child_pids) == 1 and all(process_gone_within(pid, 10) for pid in child_pids),
          repr(child_pids))
    check("a cell stopped after agy exited exits 128 plus SIGTERM's number",
          launcher.returncode == 128 + signal.SIGTERM, repr(launcher.returncode))
    kill_left_over_processes(child_pids)

    # --- A SIGTERM that lands while the cell starts agy --------------------
    # Python runs a signal handler at the next bytecode, which can be inside
    # Popen after the fork; the wrapper below sends SIGTERM at that point.
    def run_reviewer_with_sigterm_during_launch(mode, pid_file):
        return subprocess.run([sys.executable, "-c", (
            "import importlib.util, os, signal, subprocess, sys\n"
            "spec = importlib.util.spec_from_file_location('cell_common', sys.argv[1])\n"
            "cell_common = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(cell_common)\n"
            "mode, pid_file = sys.argv[2], sys.argv[3]\n"
            "real_init = subprocess.Popen.__init__\n"
            "def init_with_sigterm(self, *arguments, **keywords):\n"
            "    if mode == 'sigterm-after-start':\n"
            "        real_init(self, *arguments, **keywords)\n"
            "        open(pid_file, 'w').write('%d\\n' % self.pid)\n"
            "    if mode != 'start-fails':\n"
            "        os.kill(os.getpid(), signal.SIGTERM)\n"
            "    if mode != 'sigterm-after-start':\n"
            "        raise OSError('injected start failure')\n"
            "subprocess.Popen.__init__ = init_with_sigterm\n"
            "try:\n"
            "    cell_common.run_reviewer_program_in_own_process_group_until_timeout(\n"
            "        [sys.executable, '-c', 'import time; time.sleep(60)'], None, None, 60.0,\n"
            "        lambda line: None)\n"
            "except OSError as error:\n"
            "    print(error, signal.getsignal(signal.SIGTERM) is cell_common.exit_on_sigterm)\n"),
            str(SYSTEM_DIRECTORY / "cold_read_cell__common.py"), mode, str(pid_file)],
            capture_output=True, text=True, check=False, timeout=60)

    pid_file = scratch / "sigterm-during-launch-agy-pid"
    result = run_reviewer_with_sigterm_during_launch("sigterm-after-start", pid_file)
    agy_pids = pids_written_to(pid_file)
    check("a SIGTERM that lands while the cell is still starting agy leaves no agy running",
          len(agy_pids) == 1 and all(process_gone_within(pid, 10) for pid in agy_pids),
          f"{agy_pids}; exit {result.returncode}; stderr={result.stderr!r}")
    check("a cell given SIGTERM while starting agy exits 128 plus SIGTERM's number",
          result.returncode == 128 + signal.SIGTERM,
          f"exit {result.returncode}; stderr={result.stderr!r}")
    kill_left_over_processes(agy_pids)
    result = run_reviewer_with_sigterm_during_launch("sigterm-then-start-fails", pid_file)
    check("a SIGTERM that came while agy failed to start still ends the cell with 128 plus "
          "SIGTERM's number",
          result.returncode == 128 + signal.SIGTERM,
          f"exit {result.returncode}; stdout={result.stdout!r}; stderr={result.stderr!r}")
    result = run_reviewer_with_sigterm_during_launch("start-fails", pid_file)
    check("with no SIGTERM, agy's start error reaches the caller and SIGTERM ends the cell again",
          result.returncode == 0 and result.stdout == "injected start failure True\n",
          f"exit {result.returncode}; stdout={result.stdout!r}; stderr={result.stderr!r}")

    # --- The being-written lock reaches agy on the timeout path ------------
    # The agy cell always runs its reviewer under a per-model timeout, a launch path apart from
    # the one the other cells take, so a cell killed while agy still writes the report leaves the
    # record unshipped only if agy holds the lock the cell was passed.
    shipper_spec = importlib.util.spec_from_file_location(
        "cold_read_record_ship_under_test", SYSTEM_DIRECTORY / "cold-read-record-ship.py")
    shipper_module = importlib.util.module_from_spec(shipper_spec)
    shipper_spec.loader.exec_module(shipper_module)
    repository = build_scratch_repository(scratch)
    report = report_path_for(repository, "being-written-lock")
    report.parent.mkdir(parents=True)
    descriptor_count_file = scratch / "agy-record-directory-descriptor-count"
    shipper_module.record_directory_being_written_lock_take(report.parent)
    try:
        result = run_agy_cell(
            repository, stubs,
            {"*": {"report": "STUB AGY REVIEW\n",
                   "dump_record_directory_descriptor_count": str(descriptor_count_file)}},
            report,
            pass_fds=shipper_module.record_names.record_directory_being_written_lock_pass_fds_for_child_writers(
                report.parent),
        )
    finally:
        shipper_module.record_directory_being_written_lock_release(report.parent)
    agy_descriptor_count = (descriptor_count_file.read_text(encoding="utf-8")
                            if descriptor_count_file.exists() else "not written")
    check("agy, run under the per-model timeout, holds the record's being-written lock the cell was passed",
          agy_descriptor_count == "1",
          f"descriptors on the record directory: {agy_descriptor_count}; exit {result.returncode}; "
          f"stderr={result.stderr[-2000:]!r}")

    # --- A pipe holder outside the group does not keep the run waiting -----
    # The runner is called directly, with its wait for the pipes cut to one
    # second, so a holder that outlives that wait shows the bound in seconds.
    holder_pid_file = scratch / "outside-group-pipe-holder-pids"

    def reviewer_leaving_outside_holder(result_line):
        # Starts a child in a session of its own that holds stdout and stderr
        # for 60 s, optionally prints a result line, then exits 0.
        return [sys.executable, "-c", (
            "import subprocess, sys\n"
            "holder = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'],"
            " start_new_session=True)\n"
            f"open({str(holder_pid_file)!r}, 'a').write('%d\\n' % holder.pid)\n"
            f"sys.stdout.write({result_line!r}); sys.stdout.flush()\n")]

    def result_line_parser(line):
        return (0, "the answer") if line.startswith("RESULT") else None

    saved_pipes_close_wait = cell_common.REVIEWER_PIPES_CLOSE_WAIT_SECONDS
    real_killpg = cell_common.os.killpg
    failed_killpg_calls = []

    def counting_killpg(process_group, signal_number):
        try:
            real_killpg(process_group, signal_number)
        except (ProcessLookupError, PermissionError):
            failed_killpg_calls.append(process_group)
            raise

    saved_sigterm_handler = signal.getsignal(signal.SIGTERM)
    cell_common.REVIEWER_PIPES_CLOSE_WAIT_SECONDS = 1.0
    cell_common.os.killpg = counting_killpg
    try:
        started = time.monotonic()
        result = cell_common.run_reviewer_program_in_own_process_group_until_timeout(
            reviewer_leaving_outside_holder(""), None, None, 2.0, result_line_parser)
        elapsed = time.monotonic() - started
        check("a run with no result line whose pipes a process outside its group holds ends "
              "soon after its deadline, saying the pipes were still held",
              result.returncode is None and elapsed < 15
              and cell_common.REVIEWER_PIPES_STILL_OPEN_PHRASE in result.stderr,
              f"exit {result.returncode}; {elapsed:.1f} s; stderr={result.stderr!r}")
        failed_killpg_calls.clear()
        started = time.monotonic()
        result = cell_common.run_reviewer_program_in_own_process_group_until_timeout(
            reviewer_leaving_outside_holder("RESULT\n"), None, None, 30.0, result_line_parser)
        elapsed = time.monotonic() - started
        check("after the result line, a process outside the group holding the pipes keeps the "
              "kill loop going only until the wait for the pipes ends",
              result.returncode == 0 and result.stdout == "the answer" and elapsed < 15
              and cell_common.REVIEWER_PIPES_STILL_OPEN_PHRASE in result.stderr,
              f"exit {result.returncode}; {elapsed:.1f} s; stderr={result.stderr!r}")
        check("once killing the emptied group fails, the group is not killed again",
              len(failed_killpg_calls) <= 1, repr(failed_killpg_calls))
    finally:
        cell_common.REVIEWER_PIPES_CLOSE_WAIT_SECONDS = saved_pipes_close_wait
        cell_common.os.killpg = real_killpg
        signal.signal(signal.SIGTERM, saved_sigterm_handler)
        kill_left_over_processes(pids_written_to(holder_pid_file))

    # --- No sandbox program on PATH: refused, agy never started ------------
    repository = build_scratch_repository(scratch)
    report = report_path_for(repository, "no-sandbox")
    argv_dump = scratch / "no-sandbox-argv.json"
    result = run_agy_cell(repository, stubs,
                          {"*": {"report": "STUB AGY REVIEW\n",
                                 "dump_argv": str(argv_dump)}},
                          report, path_override=str(stubs))
    check("with no sandbox program on PATH the cell is refused with exit 64",
          result.returncode == 64, f"exit {result.returncode}; stderr={result.stderr!r}")
    check("the refusal names the sandbox program it needs",
          ("sandbox-exec" if sys.platform == "darwin" else "bwrap") in result.stderr,
          repr(result.stderr))
    check("with no sandbox program, agy is never started",
          not argv_dump.exists() and not report.exists(), repr(result.stderr))

print()
if failures:
    print(f"{len(failures)} case(s) failed: {', '.join(failures)}")
    sys.exit(1)
print("all cases passed")
