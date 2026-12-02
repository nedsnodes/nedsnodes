#!/usr/bin/env python3
"""Tests for nn-systems/general-tools/agy-print-prompt-run-in-empty-home-sandbox.py.

Run: python3 nn-systems/general-tools/tests/agy-print-prompt-run-in-empty-home-sandbox-test.py

No case runs the real agy. A scratch home holds .gemini beside other entries,
and a stub agy stands in for the real one.

  - `ls -A $HOME` run inside the sandbox prefix the program builds shows
    .gemini and nothing else.
  - Inside that prefix /usr and /etc are mounted read-only, and so is
    /run/systemd/resolve when this machine has it.
  - With bwrap missing from PATH the program refuses, exit 1, naming bwrap,
    with that one line and nothing else on stderr.
  - With agy missing from PATH the program refuses, exit 1, naming agy,
    with that one line and nothing else on stderr.
  - A stub agy that fails exits the program with the stub's code, its stderr
    passed through and a line naming the failure, followed by what it printed
    on stdout; a stub that succeeds has
    its result line's response printed and its arguments as the program built them;
    it runs as the sandbox's agy with only .gemini in its home, in the empty
    /tmp/agy-working-directory, with no agy on PATH and only the prompt's
    stream-json line on its stdin, not the caller's stdin, and a GEMINI_API_KEY, GH_TOKEN or GITHUB_TOKEN the caller set does not reach it, while
    other variables do.
  - A PROMPT of - over 131,072 bytes, read from stdin, reaches agy whole on
    stdin and in no argument.
  - A PROMPT of - exactly as long as agy reads whole reaches agy whole; one
    byte longer is refused, exit 64, before agy is given it.
  - A stub agy that exits 0 with no result line, or with a result whose
    status is not SUCCESS, makes the program exit 1 with nothing on stdout;
    with no result line, what the stub printed is on stderr.
  - A stub agy that prints its result line, then hangs, has its answer
    printed and the program exit 0 within seconds, its hanging process
    killed.
  - A result whose response holds U+0085, written unescaped, is printed whole.
  - SIGTERM sent to the program while agy runs ends the program and kills agy.
  - A process that outlives the first group SIGKILL, holding agy's stdout, as
    one whose fork was under way can on macOS (injected by making the first
    killpg do nothing), is killed by a repeated SIGKILL, and the answer is
    still returned.
  - A SIGTERM or SIGINT that arrives while agy is starting, before the
    launch function's cleanup is in force, ends the run and kills agy.
  - A stub agy that exits without reading a prompt larger than the pipe's
    buffer has its own exit code passed through, with no traceback.
  - Without --model the program refuses, exit 2.
  - Run in this process with sys.platform set, the program hands agy a fresh
    temporary working directory on macOS and none on any other platform.
  - The Gemini launcher path the macOS branch loads names an existing file.

The real bwrap cannot start inside the nn-test-sandbox. So the checks only
it makes true, the home holding nothing but .gemini, the read-only mounts and
the empty working directory, run only with --real-sandbox-cases-only, which
nn-systems/general-tools/tests/agy-print-prompt-run-in-empty-home-sandbox-real-sandbox-test.py
passes; that suite needs bwrap on PATH and fails without it. Every other case
runs with the cold-read fixture's pass-through stand-in for bwrap, which logs
the prefix the program built so a case can compare it with the program's own.

Linux only: elsewhere every case is skipped, with a line saying why. Prints
one line per case and exits non-zero if any case fails.
"""

import importlib.util
import json
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import tempfile
import time

SCRIPT_PATH = (pathlib.Path(__file__).resolve().parent.parent
               / "agy-print-prompt-run-in-empty-home-sandbox.py")
_spec = importlib.util.spec_from_file_location("agy_print_prompt_run", SCRIPT_PATH)
program = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(program)
# The cold-read fixture holds the pass-through stand-in for bwrap that the other
# suites whose programs start bwrap use too.
_fixture_spec = importlib.util.spec_from_file_location(
    "cold_read_scratch_repository_test_fixture",
    pathlib.Path(__file__).resolve().parents[2] / "cold-read" / "tests"
    / "cold-read-scratch-repository-test-fixture.py")
fixture = importlib.util.module_from_spec(_fixture_spec)
_fixture_spec.loader.exec_module(fixture)

failures = []


def check(case_name, condition, detail=""):
    print(f"{'PASS' if condition else 'FAIL'}  {case_name}")
    if not condition:
        failures.append(case_name)
        if detail:
            print(f"      {detail}")


def scratch_home(root: pathlib.Path) -> pathlib.Path:
    home = root / "home"
    for directory in (".gemini", ".ssh", ".config/nedsnodes", ".local/bin"):
        (home / directory).mkdir(parents=True)
    (home / ".bashrc").write_text("export SECRET=1\n")
    (home / ".config/nedsnodes/gemini-api.key").write_text("key\n")
    return home


def stub_agy(bin_directory: pathlib.Path, body: str) -> None:
    bin_directory.mkdir(parents=True, exist_ok=True)
    stub = bin_directory / "agy"
    stub.write_text("#!/bin/sh\n" + body)
    stub.chmod(0o755)


def read_only_mount_points(mountinfo: str) -> set:
    """Return the mount points that /proc/self/mountinfo lists with the ro option."""
    read_only = set()
    for line in mountinfo.splitlines():
        fields = line.split()
        if len(fields) > 5 and "ro" in fields[5].split(","):
            read_only.add(fields[4])
    return read_only


def run_program(home, path, *arguments, extra_environment=None, caller_stdin="caller-stdin"):
    environment = {**os.environ, "HOME": str(home), "PATH": path,
                   "GEMINI_API_KEY": "caller-key", "GH_TOKEN": "caller-gh-token",
                   "GITHUB_TOKEN": "caller-github-token", "AAA_CALLER_VARIABLE": "kept-a",
                   "ZZZ_CALLER_VARIABLE": "kept-z", **(extra_environment or {})}
    return subprocess.run([sys.executable, str(SCRIPT_PATH), *arguments],
                          input=caller_stdin, capture_output=True, text=True,
                          env=environment)


# What the echoing stub agy answers, as the response of a stream-json result
# line, field by field: its arguments, then what it sees of its key, the
# caller's variables, its own path, its home, its working directory, PATH and
# stdin.
ECHOING_AGY_BODY = ('fields=$(printf "%s|" "$@" "key=${GEMINI_API_KEY-unset}${GH_TOKEN-unset}${GITHUB_TOKEN-unset}" '
                    '"${AAA_CALLER_VARIABLE-unset}" "${ZZZ_CALLER_VARIABLE-unset}" "$0" '
                    '"$(ls -A "$HOME" | tr "\\n" " ")" "cwd=$(pwd)" '
                    '"cwd-entries=$(ls -A)" "agy-on-path=$(command -v agy || echo none)" '
                    '"stdin=$(cat)")\n'
                    'python3 -c \'import json, sys; print(json.dumps({"event": "result", '
                    '"result": {"status": "SUCCESS", "response": sys.argv[1]}}))\' "$fields"\n')
SAY_HI_STDIN_LINE = '{"event": "user", "message": {"content": "say hi"}}'
ECHOED_FIELDS = ["--model", "gemini-x", "--input-format", "stream-json", "--output-format",
                 "stream-json", "--print", "",
                 "key=unsetunsetunset", "kept-a", "kept-z", program.AGY_PATH_INSIDE_SANDBOX,
                 ".gemini ", "cwd=/tmp/agy-working-directory", "cwd-entries=",
                 "agy-on-path=none", f"stdin={SAY_HI_STDIN_LINE}", ""]
# The fields only the real bwrap makes true: agy's own path is the bind's
# destination, the home holds only .gemini, and the working directory is empty.
# The stand-in starts the bind's source instead, so a case using it checks the
# path the program asked for in the stand-in's log.
FIELDS_ONLY_THE_REAL_SANDBOX_MAKES_TRUE = (11, 12, 14)

# With this flag only the cases that need the real bwrap run;
# nn-systems/general-tools/tests/agy-print-prompt-run-in-empty-home-sandbox-real-sandbox-test.py
# runs this suite so, and is listed in scripts/run-all-test-suites.py's
# SUITES_RUN_WITHOUT_ANY_SANDBOX. Without it the other cases run with the cold-read
# fixture's pass-through stand-in for bwrap, so this suite runs inside the nn-test-sandbox.
REAL_SANDBOX_CASES_ONLY_FLAG = "--real-sandbox-cases-only"


def real_sandbox_cases(root, home):
    bwrap_directory = str(pathlib.Path(shutil.which("bwrap")).parent)
    stub_agy(home / ".local/bin", "exit 0\n")
    listing = subprocess.run(
        [*program.empty_home_sandbox_prefix(home, str(home / ".local/bin/agy")),
         "ls", "-A", str(home)], capture_output=True, text=True)
    check("the sandbox shows .gemini and no other home entry",
          listing.returncode == 0 and listing.stdout.split() == [".gemini"],
          repr((listing.returncode, listing.stdout, listing.stderr)))
    mounts = subprocess.run(
        [*program.empty_home_sandbox_prefix(home, str(home / ".local/bin/agy")),
         "cat", "/proc/self/mountinfo"], capture_output=True, text=True)
    read_only = read_only_mount_points(mounts.stdout)
    check("the sandbox mounts /usr and /etc read-only",
          mounts.returncode == 0 and {"/usr", "/etc"} <= read_only,
          repr((mounts.returncode, sorted(read_only), mounts.stderr)))
    if pathlib.Path("/run/systemd/resolve").is_dir():
        check("the sandbox mounts /run/systemd/resolve read-only, as this machine has it",
              "/run/systemd/resolve" in read_only, repr(sorted(read_only)))
    else:
        print("SKIP  [this machine cannot run it] the /run/systemd/resolve bind: this machine has no /run/systemd/resolve.")
    echoing = root / "echoing-agy"
    stub_agy(echoing, ECHOING_AGY_BODY)
    result = run_program(home, f"{echoing}:{bwrap_directory}", "--model", "gemini-x", "say hi")
    check("agy succeeding under the real bwrap: run as the sandbox's agy with only "
          ".gemini in its home, in an empty working directory, with agy off PATH, "
          "only the prompt's stream-json line on stdin and no GEMINI_API_KEY, exit 0",
          result.returncode == 0 and result.stdout.split("|") == ECHOED_FIELDS
          and result.stderr == "",
          repr((result.returncode, result.stdout, result.stderr)))


def cases_with_the_stand_in_sandbox(root, home):
    fake_directory = str(fixture.install_fake_sandbox_programs(root / "fake-sandbox-programs"))
    no_bwrap = root / "path-without-bwrap"
    stub_agy(no_bwrap, "exit 0\n")
    result = run_program(home, str(no_bwrap), "--model", "m", "prompt")
    check("bwrap missing from PATH: refused, exit 1, naming bwrap",
          result.returncode == 1 and result.stderr == f"{program.PROGRAM}: refused: "
          "bwrap is not on PATH, so agy was not run.\n",
          repr((result.returncode, result.stderr)))

    result = run_program(home, fake_directory, "--model", "m", "prompt")
    check("agy missing from PATH: refused, exit 1, naming agy",
          result.returncode == 1 and result.stderr == f"{program.PROGRAM}: refused: "
          "agy is not on PATH, so agy was not run.\n",
          repr((result.returncode, result.stderr)))

    failing = root / "failing-agy"
    stub_agy(failing, "echo agy-stub-failure-text >&2\necho agy-stub-error-event\nexit 7\n")
    result = run_program(home, f"{failing}:{fake_directory}", "--model", "m", "prompt")
    check("agy failing: exit code passed through, its stderr kept, failure named, its stdout "
          "copied to stderr after that",
          result.returncode == 7 and "agy-stub-failure-text" in result.stderr
          and "failed with exit code 7" in result.stderr and result.stdout == ""
          and "agy-stub-error-event" in result.stderr
          and result.stderr.index("failed with exit code 7") < result.stderr.index("agy-stub-error-event"),
          repr((result.returncode, result.stdout, result.stderr)))

    hanging = root / "hanging-agy"
    hanging_pid_file = root / "hanging-agy-pid.txt"
    stub_agy(hanging, f'cat > /dev/null\necho $$ > "{hanging_pid_file}"\n'
                      'echo \'{"event":"result","result":{"status":"SUCCESS","response":"early answer"}}\'\n'
                      'exec sleep 60\n')
    started = time.monotonic()
    result = run_program(home, f"{hanging}:{fake_directory}", "--model", "m", "prompt")
    elapsed = time.monotonic() - started
    hanging_pid = int(hanging_pid_file.read_text()) if hanging_pid_file.is_file() else None
    check("agy printing its result line, then hanging: the answer printed, exit 0, within "
          "seconds, the hanging agy killed",
          result.returncode == 0 and result.stdout == "early answer" and elapsed < 20
          and hanging_pid is not None and not pathlib.Path(f"/proc/{hanging_pid}").exists(),
          repr((result.returncode, result.stdout, result.stderr, round(elapsed, 1), hanging_pid)))

    silent = root / "silent-agy"
    silent_pid_file = root / "silent-agy-pid.txt"
    stub_agy(silent, f'echo $$ > "{silent_pid_file}"\nexec sleep 60\n')
    environment = {**os.environ, "HOME": str(home), "PATH": f"{silent}:{fake_directory}"}
    terminated = subprocess.Popen([sys.executable, str(SCRIPT_PATH), "--model", "m", "prompt"],
                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True, env=environment)
    waited_until = time.monotonic() + 15
    while not silent_pid_file.is_file() and time.monotonic() < waited_until:
        time.sleep(0.1)
    terminated.send_signal(signal.SIGTERM)
    try:
        terminated.communicate(timeout=15)
    except subprocess.TimeoutExpired:
        terminated.kill()
        terminated.communicate()
    silent_pid = int(silent_pid_file.read_text()) if silent_pid_file.is_file() else None
    time.sleep(0.5)
    check("SIGTERM while agy runs: the program exits 143 and agy is killed",
          terminated.returncode == 128 + signal.SIGTERM and silent_pid is not None
          and not pathlib.Path(f"/proc/{silent_pid}").exists(),
          repr((terminated.returncode, silent_pid)))

    unread = root / "unread-agy"
    stub_agy(unread, "exit 3\n")
    result = run_program(home, f"{unread}:{fake_directory}", "--model", "m", "-",
                         caller_stdin="a prompt agy never reads\n" * 6000)
    check("agy exiting without reading a prompt larger than the pipe's buffer: its exit code "
          "passed through, no traceback",
          result.returncode == 3 and "Traceback" not in result.stderr
          and "failed with exit code 3" in result.stderr,
          repr((result.returncode, result.stderr[-500:])))

    next_line = root / "next-line-agy"
    stub_agy(next_line, 'cat > /dev/null\npython3 -c \'import json, sys; sys.stdout.reconfigure(encoding="utf-8"); '
                        'print(json.dumps({"event": "result", '
                        '"result": {"status": "SUCCESS", "response": "one\\u0085two"}}, ensure_ascii=False))\'\n')
    result = run_program(home, f"{next_line}:{fake_directory}", "--model", "m", "prompt",
                         extra_environment={"PYTHONIOENCODING": "utf-8"})
    check("a result whose response holds an unescaped U+0085: printed whole, exit 0",
          result.returncode == 0 and result.stdout == "one\u0085two",
          repr((result.returncode, result.stdout, result.stderr)))

    echoing = root / "echoing-agy"
    stub_agy(echoing, ECHOING_AGY_BODY)
    argv_log = root / "fake-sandbox-argv.jsonl"
    result = run_program(home, f"{echoing}:{fake_directory}", "--model", "gemini-x", "say hi",
                         extra_environment={"FAKE_SANDBOX_PROGRAM_ARGV_LOG": str(argv_log)})
    fields = result.stdout.split("|")
    check("agy succeeding: its result's response printed, arguments as built, no "
          "GEMINI_API_KEY, GH_TOKEN or GITHUB_TOKEN but every other variable, in "
          "/tmp/agy-working-directory, with agy off PATH and only the prompt's "
          "stream-json line on stdin, not the caller's stdin, exit 0",
          result.returncode == 0 and len(fields) == len(ECHOED_FIELDS)
          and all(field == expected for index, (field, expected)
                  in enumerate(zip(fields, ECHOED_FIELDS))
                  if index not in FIELDS_ONLY_THE_REAL_SANDBOX_MAKES_TRUE)
          and result.stderr == "",
          repr((result.returncode, result.stdout, result.stderr)))
    launches = ([json.loads(line) for line in argv_log.read_text().splitlines()]
                if argv_log.is_file() else [])
    expected_prefix = program.empty_home_sandbox_prefix(home, str(echoing / "agy"))
    check("the program starts bwrap with the empty-home prefix, then the sandbox's agy",
          len(launches) == 1 and launches[0][1:len(expected_prefix)] == expected_prefix[1:]
          and launches[0][0] == "bwrap"
          and launches[0][len(expected_prefix)] == program.AGY_PATH_INSIDE_SANDBOX,
          repr(launches))

    # Linux refuses any one argument over 131,072 bytes (MAX_ARG_STRLEN) with E2BIG.
    recording = root / "recording-agy"
    received_stdin_path = root / "recording-agy-stdin.txt"
    received_argv_path = root / "recording-agy-argv.txt"
    stub_agy(recording, f'cat > "{received_stdin_path}"\nprintf "%s\\n" "$@" > "{received_argv_path}"\n'
                        'echo \'{"event":"result","result":{"status":"SUCCESS","response":"answer"}}\'\n')
    oversize_prompt = "filler line of an oversize prompt\n" * 4500 + "OVERSIZE TAIL MARKER\n"
    result = run_program(home, f"{recording}:{fake_directory}", "--model", "m", "-",
                         caller_stdin=oversize_prompt)
    received_line = (received_stdin_path.read_text(encoding="utf-8")
                     if received_stdin_path.is_file() else "")
    received_argv = (received_argv_path.read_text(encoding="utf-8")
                     if received_argv_path.is_file() else "")
    check("PROMPT - reads a prompt over 131,072 bytes from stdin and hands agy all of it on "
          "stdin, none of it as an argument",
          result.returncode == 0 and result.stdout == "answer"
          and json.loads(received_line or "{}").get("message", {}).get("content") == oversize_prompt
          and "OVERSIZE TAIL MARKER" not in received_argv,
          repr((result.returncode, result.stdout, result.stderr[-300:], len(received_line))))

    # agy cuts a prompt over AGY_USER_MESSAGE_LONGEST_READ_WHOLE_BYTES and still exits 0.
    agy_cell_launcher = program.load_cold_read_skill_agy_cell_launcher_program_module()
    limit = agy_cell_launcher.AGY_USER_MESSAGE_LONGEST_READ_WHOLE_BYTES
    measured_on_version = agy_cell_launcher.AGY_USER_MESSAGE_LIMIT_MEASURED_ON_AGY_VERSION
    marker = agy_cell_launcher.AGY_PROMPT_TOO_LONG_FOR_AGY_TO_READ_WHOLE_REFUSAL_MARKER
    for case, size in (("at-limit", limit), ("one-byte-over", limit + 1)):
        limit_recording = root / f"limit-recording-agy-{case}"
        limit_stdin_path = root / f"limit-recording-agy-{case}-stdin.txt"
        stub_agy(limit_recording, f'if [ "$1" = "--version" ]; then echo {measured_on_version}; exit 0; fi\n'
                                  f'cat > "{limit_stdin_path}"\n'
                                  'echo \'{"event":"result","result":{"status":"SUCCESS","response":"answer"}}\'\n')
        prompt = ("filler line of a prompt at agy's limit\n" * (size // 39 + 1))[:size - 5] + "TAIL\n"
        result = run_program(home, f"{limit_recording}:{fake_directory}", "--model", "m", "-",
                             caller_stdin=prompt)
        received_line = limit_stdin_path.read_text(encoding="utf-8") if limit_stdin_path.is_file() else None
        if case == "at-limit":
            check(f"PROMPT - of exactly {limit:,} bytes reaches agy whole, exit 0",
                  len(prompt.encode("utf-8")) == limit and result.returncode == 0 and result.stdout == "answer"
                  and received_line is not None and json.loads(received_line)["message"]["content"] == prompt,
                  repr((result.returncode, result.stderr[-300:])))
        else:
            check(f"PROMPT - of {limit + 1:,} bytes: refused with exit 64 and the marker before agy is "
                  "given it, naming the size, the limit, agy's version and what to do",
                  len(prompt.encode("utf-8")) == limit + 1 and result.returncode == 64
                  and marker in result.stderr.splitlines()[0]
                  and received_line is None and result.stdout == ""
                  and f"is {limit + 1:,} bytes of UTF-8, over {limit:,}" in result.stderr
                  and f"the installed agy is version {measured_on_version}." in result.stderr
                  and "Otherwise: no codex launcher takes this program's place" in result.stderr
                  and "If you may edit that input and can cut it by 1 bytes or more" in result.stderr
                  and all(line.startswith(f"{program.PROGRAM}: ") for line in result.stderr.splitlines()),
                  repr((result.returncode, result.stdout, result.stderr)))

    for case, stub_stdout, wanted in (
            ("printed no result line", "not a result line", "printed no result line"),
            ("a result whose status is ERROR",
             '{"event":"result","result":{"status":"ERROR","response":"partial"}}',
             "agy's result line has a status other than SUCCESS")):
        no_answer = root / f"no-answer-agy-{len(wanted)}"
        stub_agy(no_answer, f"cat > /dev/null\necho '{stub_stdout}'\nexit 0\n")
        result = run_program(home, f"{no_answer}:{fake_directory}", "--model", "m", "say hi")
        check(f"agy exiting 0 having {case}: exit 1, nothing on stdout, the cause and what "
              "to do on stderr" + (", then what agy printed" if "no result" in case else ""),
              result.returncode == 1 and result.stdout == "" and wanted in result.stderr
              and "report this failure" in result.stderr
              and ("no result" not in case or (stub_stdout in result.stderr and
                   result.stderr.index("report this failure") < result.stderr.index(stub_stdout))),
              repr((result.returncode, result.stdout, result.stderr)))

    result = run_program(home, f"{echoing}:{fake_directory}", "say hi")
    check("--model missing: refused by argument parsing, exit 2, agy not run",
          result.returncode == 2 and "--model" in result.stderr and result.stdout == "",
          repr((result.returncode, result.stdout, result.stderr)))


class StubGeminiLauncher:
    """Stands in for the Gemini launcher: a fixed macOS prefix, and an environment
    filter that removes only a test variable, so a case can tell that the
    program uses the launcher's filter rather than a list of its own."""

    EXTRA_REMOVED_VARIABLE = "AGY_PRINT_PROMPT_TEST_VARIABLE_THE_SHARED_FILTER_REMOVES"

    @staticmethod
    def credential_sandbox_prefix():
        return ["sandbox-exec"]

    agy_command_arguments_and_stream_json_stdin_line_build_for_prompt = staticmethod(
        program.load_cold_read_skill_agy_cell_launcher_program_module()
        .agy_command_arguments_and_stream_json_stdin_line_build_for_prompt)
    agy_stream_json_stdout_line_final_result_event_parse_to_exit_code_and_response_or_none = staticmethod(
        program.load_cold_read_skill_agy_cell_launcher_program_module()
        .agy_stream_json_stdout_line_final_result_event_parse_to_exit_code_and_response_or_none)

    @staticmethod
    def agy_environment_copy_without_gemini_api_key_or_github_token(environment):
        return {name: value for name, value in environment.items()
                if name != StubGeminiLauncher.EXTRA_REMOVED_VARIABLE}


def agy_run_with_stubs(platform):
    """Run main() in this process as if sys.platform were platform, with which(),
    the Gemini launcher and the agy run stubbed, and return the exit code, the
    cwd the program handed the agy run with whether that directory existed then,
    and the environment it handed the agy run."""
    seen = {}

    def fake_run(command, stdin_text, cwd, environment, pass_fds, parse_result_line):
        seen["cwd"] = cwd
        seen["existed"] = seen["cwd"] is not None and os.path.isdir(seen["cwd"])
        seen["env"] = environment
        return (0, ""), [], None

    saved = (sys.platform, sys.argv, program.shutil.which, program.agy_launch_read_stdout_to_stream_json_result_line_and_kill_process_group,
             program.load_cold_read_skill_agy_cell_launcher_program_module)
    sys.platform = platform
    sys.argv = [str(SCRIPT_PATH), "--model", "m", "prompt"]
    program.shutil.which = lambda name: f"/stub/{name}"
    program.agy_launch_read_stdout_to_stream_json_result_line_and_kill_process_group = fake_run
    program.load_cold_read_skill_agy_cell_launcher_program_module = lambda: StubGeminiLauncher
    os.environ[StubGeminiLauncher.EXTRA_REMOVED_VARIABLE] = "x"
    saved_home = os.environ["HOME"]
    try:
        # The run takes an agy run slot under HOME.
        with tempfile.TemporaryDirectory() as scratch_home_directory:
            os.environ["HOME"] = scratch_home_directory
            exit_code = program.main()
    finally:
        os.environ["HOME"] = saved_home
        (sys.platform, sys.argv, program.shutil.which, program.agy_launch_read_stdout_to_stream_json_result_line_and_kill_process_group,
         program.load_cold_read_skill_agy_cell_launcher_program_module) = saved
        del os.environ[StubGeminiLauncher.EXTRA_REMOVED_VARIABLE]
    return exit_code, seen.get("cwd"), seen.get("existed"), seen.get("env")


def working_directory_cases():
    exit_code, cwd, existed, environment = agy_run_with_stubs("darwin")
    check("on macOS agy runs in a fresh agy-working-directory- temporary directory",
          exit_code == 0 and cwd is not None and existed
          and pathlib.Path(cwd).name.startswith("agy-working-directory-"),
          repr((exit_code, cwd, existed)))
    # cygwin sorts before darwin and linux after it, so between them they tell
    # == from <= and >=.
    for platform in ("linux", "cygwin"):
        exit_code, cwd, existed, environment = agy_run_with_stubs(platform)
        check(f"on {platform} agy gets no temporary working directory, since bwrap's "
              "--chdir sets it",
              exit_code == 0 and cwd is None, repr((exit_code, cwd, existed)))
        check(f"on {platform} agy's environment comes from the Gemini launcher's filter, "
              "so a variable added to that filter does not reach agy",
              environment is not None
              and StubGeminiLauncher.EXTRA_REMOVED_VARIABLE not in environment
              and environment.get("PATH") == os.environ.get("PATH"),
              repr(sorted(environment or {})))


def process_running(pid: int) -> bool:
    """Whether pid names a process that is neither gone nor a zombie."""
    try:
        state = pathlib.Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
    except OSError:
        return False
    return state != "Z"


class LaunchStillRunning(Exception):
    pass


def launch_within(command, seconds):
    """Run the program's launch function on command in this thread, which signal
    handlers need, stopped by SIGALRM after seconds; return (finished, outcome)."""

    def stop(_number, _frame):
        raise LaunchStillRunning()

    previous = signal.signal(signal.SIGALRM, stop)
    signal.alarm(seconds)
    try:
        return True, [program.agy_launch_read_stdout_to_stream_json_result_line_and_kill_process_group(
            command, "prompt\n", None, dict(os.environ), (),
            lambda line: (0, "answer") if line.strip() == "RESULT" else None)]
    except LaunchStillRunning:
        return False, []
    except BaseException as error:
        return True, [error]
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def process_group_kill_and_startup_signal_cases():
    # Injected macOS race: the first group SIGKILL reaches agy but misses a child of
    # agy whose fork was under way, which keeps agy's stdout, and so the caller's stderr.
    real_killpg, killpg_calls = os.killpg, []

    def killpg_first_call_misses_the_child(pid, signal_number):
        killpg_calls.append(pid)
        if len(killpg_calls) == 1:
            os.kill(pid, signal_number)
        else:
            real_killpg(pid, signal_number)

    stub = ("import subprocess, sys, time\n"
            "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
            "print(f'CHILD {child.pid}', flush=True)\n"
            "print('RESULT', flush=True)\n"
            "time.sleep(60)\n")
    os.killpg = killpg_first_call_misses_the_child
    try:
        finished, outcome = launch_within([sys.executable, "-c", stub], 20)
    finally:
        os.killpg = real_killpg
    stdout_lines = outcome[0][1] if outcome and not isinstance(outcome[0], BaseException) else []
    child_pid = next((int(line.split()[1]) for line in stdout_lines if line.startswith("CHILD ")), None)
    child_gone_by = time.monotonic() + 5
    while child_pid is not None and time.monotonic() < child_gone_by and process_running(child_pid):
        time.sleep(0.1)
    child_left_running = child_pid is not None and process_running(child_pid)
    if child_left_running:
        os.kill(child_pid, signal.SIGKILL)
    check("a child of agy that outlives the first group SIGKILL, holding agy's stdout, is "
          "killed by a repeated one, and the answer is returned",
          finished and len(killpg_calls) >= 2 and child_pid is not None and not child_left_running
          and outcome[0][0] == (0, "answer"),
          repr((finished, len(killpg_calls), child_pid, child_left_running, outcome)))

    for signal_number, expected in ((signal.SIGTERM, SystemExit), (signal.SIGINT, KeyboardInterrupt)):
        real_popen, started = program.subprocess.Popen, []

        def popen_then_signal(*arguments, **keywords):
            process = real_popen(*arguments, **keywords)
            started.append(process)
            os.kill(os.getpid(), signal_number)
            time.sleep(0.2)
            return process

        # The handler the program puts back, and the one in force if the program's is not.
        previous = signal.signal(signal_number, lambda number, _frame: (_ for _ in ()).throw(
            SystemExit(99)))
        program.subprocess.Popen = popen_then_signal
        raised = None
        try:
            program.agy_launch_read_stdout_to_stream_json_result_line_and_kill_process_group(
                [sys.executable, "-c", "import time; time.sleep(60)"], "prompt\n", None,
                dict(os.environ), (), lambda line: None)
        except BaseException as error:
            raised = error
        finally:
            program.subprocess.Popen = real_popen
            signal.signal(signal_number, previous)
        child = started[0] if started else None
        child_ended = child is not None and child.poll() is not None
        if child is not None and not child_ended:
            os.killpg(child.pid, signal.SIGKILL)
            child.wait()
        check(f"{signal.Signals(signal_number).name} that arrives while agy is starting ends the run "
              "and kills agy",
              isinstance(raised, expected) and child_ended
              and (expected is KeyboardInterrupt or raised.code == 128 + signal_number),
              repr((raised, child_ended)))


def main() -> int:
    if not sys.platform.startswith("linux"):
        print("SKIP  [this machine cannot run it] every case: the empty-home sandbox is bwrap on Linux, and this "
              "machine is not Linux.")
        return 0
    real_sandbox_cases_only = REAL_SANDBOX_CASES_ONLY_FLAG in sys.argv[1:]
    if real_sandbox_cases_only and shutil.which("bwrap") is None:
        print("FAIL  the real-sandbox cases need bwrap on PATH, and this machine has none")
        return 1
    with tempfile.TemporaryDirectory() as temporary:
        root = pathlib.Path(temporary)
        home = scratch_home(root)
        if real_sandbox_cases_only:
            real_sandbox_cases(root, home)
        else:
            cases_with_the_stand_in_sandbox(root, home)

    if not real_sandbox_cases_only:
        working_directory_cases()
        process_group_kill_and_startup_signal_cases()
        check("the macOS branch's Gemini launcher path names the launcher file",
              program.GEMINI_LAUNCHER_PATH.is_file()
              and program.GEMINI_LAUNCHER_PATH.name == "cold-read-agy-cell.py",
              str(program.GEMINI_LAUNCHER_PATH))
    print(f"\n{len(failures)} failure(s)" if failures else "\nall passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
