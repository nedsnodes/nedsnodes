#!/usr/bin/env python3
"""Run one `agy --print` prompt inside a sandbox, and print agy's answer.

Usage:
  nn-systems/general-tools/agy-print-prompt-run-in-empty-home-sandbox.py --model MODEL PROMPT
  nn-systems/general-tools/agy-print-prompt-run-in-empty-home-sandbox.py --model MODEL - < FILE

MODEL is a model name agy accepts, such as gemini-4-neon-medium. A PROMPT
of `-` is read from stdin; use it for a prompt of 131,072 bytes or more,
which Linux refuses as one argument.

Runs `agy --model MODEL` without --dangerously-skip-permissions, inside bwrap
or sandbox-exec, the sandbox program, and gives agy the prompt on stdin as
the cold-read agy cell does, with stream-json output. It prints agy's answer,
the response of agy's result line, to stdout, and passes agy's stderr
through. agy often hangs while shutting down after its result line, so the
run ends at that line: agy runs in a process group of its own, which this
program kills with SIGKILL once the line arrives, or when it is itself
interrupted or sent SIGTERM, as the cold-read agy cell does: again and again
while agy's stdout stays open, for up to 30 seconds. Its exit code is
listed under "Exit codes" below. Whenever agy's run ends with no answer,
this program adds lines of its own to stderr, after the messages of agy or
the sandbox program. GEMINI_API_KEY is removed from agy's environment, because
a key is billed per call and agy's own Google login, in ~/.gemini, is not.
GH_TOKEN and GITHUB_TOKEN are removed too; GH_ENTERPRISE_TOKEN and
GITHUB_ENTERPRISE_TOKEN are left in place. How gh behaves inside the macOS
sandbox is said beside CREDENTIAL_DIRECTORIES in
nn-systems/cold-read/cold_read_cell__common.py.

The program's name describes the Linux sandbox; on macOS the home is not
emptied, as the macOS paragraph below says.

On Linux the sandbox is `bwrap`: the home directory holds only ~/.gemini,
where agy keeps its login, bound read-write; /usr and
/etc are read-only; the network is shared; the working directory is a fresh
empty directory in a tmpfs /tmp. The agy binary is bound read-only at
/run/agy-bin/agy, outside the home and off PATH, so a plain `agy` command
inside the sandbox, such as one a model's tool call types, finds nothing.
That does not block a nested agy: the agy running in the sandbox, or a tool
call it makes, could still start a second agy by that full path, so Linux,
like macOS, leaves a nested agy possible.

/run is an empty tmpfs, so /run/systemd/resolve is bound
in when it exists: on ned-box /etc/resolv.conf is a link to
/run/systemd/resolve/stub-resolv.conf, and without the bind agy could not
look up any host name. On a Linux machine whose /etc/resolv.conf links into
/run/systemd/resolve while the host has no /run/systemd/resolve directory,
nothing is bound in, and agy fails with its own network error.

On macOS the sandbox is `sandbox-exec`, started by the command prefix that
`credential_sandbox_prefix()` returns in nn-systems/cold-read/cold-read-agy-cell.py,
the program that runs agy for cold reads. The sandbox-exec profile, built by
`sandbox_exec_profile()` in the same file, denies reading and writing only the
credential paths, which that function assembles from the lists in
nn-systems/cold-read/cold_read_cell__common.py: ~/.config/nedsnodes,
~/.config/gh, ~/.ssh, ~/.steam and ~/nedsmessenger, Claude's and Codex's login files, and files named
*.token or .env. The
rest of the home stays readable and writable, and agy stays on PATH, so a plain `agy`
command starts another agy. On macOS this program blocks neither that home access nor that
nested agy; there it
is only as
tight as the cold reads' own agy runs. On macOS the working directory is a fresh empty
temporary directory, removed afterwards.

On Linux agy starts once this program has taken one of ned-box's 12 agy run slots, which
limit how many agy runs go on at once:
nn-systems/general-tools/agy_runs_at_most_twelve_at_once_on_ned_box_slot_take_and_release__common.py
says how. This program waits while all are taken, with no time limit, and the wait counts
toward any limit its caller sets.

Exit codes, and where each comes from:
- 2: argument parsing, on any argument error, such as a missing --model or
  PROMPT or an unknown option. Nothing was run.
- 1, with a line on stderr: agy or the sandbox program is not on PATH, or the
  run slot could not be taken. Nothing was run.
- 0: agy's result line has the status SUCCESS; its response is on stdout.
- 1, with a line on stderr: agy's result line has a status other than
  SUCCESS, or agy exited 0 without one, in which case what agy printed on
  stdout follows that line. Nothing is printed to stdout.
- 64, with lines on stderr: the prompt is longer than agy reads whole, the
  limit nn-systems/cold-read/cold-read-agy-cell.py names. agy was not given it.
- any other code, when the sandbox program exited nonzero with no result
  line on stdout, whether agy ran or not: the code the sandbox program exited
  with, and what agy printed on stdout, if anything, is copied to stderr. That is agy's own code when agy ran. When the sandbox program failed before agy started,
  it is that program's own code: 1 for bwrap, such as for a bind it cannot
  make, and a code of sandbox-exec's own choosing on macOS.
The same code can come from more than one place: a 1 can mean a program
missing from PATH, an agy run slot that could not be taken, agy exiting 0 with
no SUCCESS result line, a bwrap failure or a failure inside agy, a 2 can come from
agy as well as from argument parsing, and no code from bwrap or sandbox-exec
can be told from the same code from agy. Only stderr tells them apart.
- 143: this program was sent SIGTERM; agy is killed. After Ctrl-C, SIGINT,
  it ends as Python does on KeyboardInterrupt, with a traceback, and a shell
  reports 130; agy is killed then too.
Nothing is retried.
"""

import argparse
import contextlib
import importlib.util
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

PROGRAM = "agy-print-prompt-run-in-empty-home-sandbox"
AGY_PATH_INSIDE_SANDBOX = "/run/agy-bin/agy"
GEMINI_LAUNCHER_PATH = (pathlib.Path(__file__).resolve().parents[1]
                        / "cold-read" / "cold-read-agy-cell.py")


_agy_run_slot_spec = importlib.util.spec_from_file_location(
    "agy_runs_at_most_twelve_at_once_on_ned_box_slot_take_and_release__common",
    pathlib.Path(__file__).resolve().parent
    / "agy_runs_at_most_twelve_at_once_on_ned_box_slot_take_and_release__common.py")
agy_run_slot = importlib.util.module_from_spec(_agy_run_slot_spec)
_agy_run_slot_spec.loader.exec_module(agy_run_slot)

_cold_read_cell_common_spec = importlib.util.spec_from_file_location(
    "cold_read_cell__common",
    pathlib.Path(__file__).resolve().parents[1] / "cold-read" / "cold_read_cell__common.py")
cold_read_cell_common = importlib.util.module_from_spec(_cold_read_cell_common_spec)
_cold_read_cell_common_spec.loader.exec_module(cold_read_cell_common)


def empty_home_sandbox_prefix(home: pathlib.Path, agy_path: str) -> list:
    """Return the bwrap argv prefix; the command after it is run as agy is."""
    return [
        "bwrap",
        "--ro-bind", "/usr", "/usr", "--ro-bind", "/etc", "/etc",
        "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
        "--symlink", "usr/lib64", "/lib64", "--symlink", "usr/sbin", "/sbin",
        "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--tmpfs", "/run",
        "--ro-bind-try", "/run/systemd/resolve", "/run/systemd/resolve",
        "--bind", str(home / ".gemini"), str(home / ".gemini"),
        "--ro-bind", agy_path, AGY_PATH_INSIDE_SANDBOX,
        "--dir", "/tmp/agy-working-directory", "--chdir", "/tmp/agy-working-directory",
        "--unshare-pid", "--unshare-ipc", "--unshare-uts", "--die-with-parent",
        "--setenv", "HOME", str(home), "--setenv", "PATH", "/usr/bin:/bin",
    ]


def stop_signal_exception(signal_number):
    if signal_number == signal.SIGINT:
        return KeyboardInterrupt()
    return SystemExit(128 + signal_number)


def agy_process_group_kill(process: subprocess.Popen) -> None:
    # Something that outlives the kill and still holds agy's stdout holds the
    # caller's stderr too, so stdout is read to its end here to tell when all are gone.
    stdout_reader = threading.Thread(target=process.stdout.read, daemon=True)
    stdout_reader.start()
    cold_read_cell_common.process_group_sigkill_and_reap_repeated_until_pipe_reader_threads_end_or_deadline(
        process, [stdout_reader],
        time.monotonic() + cold_read_cell_common.REVIEWER_PIPES_CLOSE_WAIT_SECONDS)


def agy_launch_read_stdout_to_stream_json_result_line_and_kill_process_group(command, stdin_text, cwd, environment, pass_fds, parse_result_line):
    """Run command in a session of its own, writing stdin_text to its stdin, and
    return (the first (exit code, response) parse_result_line gives for a stdout
    line, or None; the stdout lines read; its exit code, or None when the result
    line ended the run)."""
    # agy, in a session of its own, gets no signal sent to the caller's group, so a
    # SIGTERM or Ctrl-C that comes before the cleanup below is in force is held
    # until it is, and then ends the run.
    signals_held, cleanup_in_force = [], []

    def on_stop_signal(signal_number, _frame):
        if cleanup_in_force:
            raise stop_signal_exception(signal_number)
        signals_held.append(signal_number)

    previous_handlers = {number: signal.signal(number, on_stop_signal)
                         for number in (signal.SIGTERM, signal.SIGINT)}
    try:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                                   cwd=cwd, env=environment, pass_fds=pass_fds, start_new_session=True)
    except BaseException:
        for number, handler in previous_handlers.items():
            signal.signal(number, handler)
        raise

    def write_stdin():
        # A prompt larger than the pipe's buffer blocks this write until agy reads it.
        # An agy that exits without reading it all breaks the pipe; its exit code and
        # stderr then say why.
        try:
            process.stdin.write(stdin_text)
            process.stdin.close()
        except BrokenPipeError:
            pass

    stdout_lines = []
    try:
        cleanup_in_force.append(True)
        if signals_held:
            raise stop_signal_exception(signals_held[0])
        threading.Thread(target=write_stdin, daemon=True).start()
        # Iterating splits only at newlines, never inside a JSON string, as
        # str.splitlines would at a U+0085 or U+2028 in agy's answer.
        for line in process.stdout:
            stdout_lines.append(line)
            result = parse_result_line(line)
            if result is not None:
                agy_process_group_kill(process)
                return result, stdout_lines, None
        process.wait()
    except BaseException:
        agy_process_group_kill(process)
        raise
    finally:
        for number, handler in previous_handlers.items():
            signal.signal(number, handler)
    return None, stdout_lines, process.returncode


def stdout_shown(stdout_lines: list) -> str:
    return "".join(stdout_lines) or "(nothing)\n"


def load_cold_read_skill_agy_cell_launcher_program_module():
    """Return the Gemini cold-read-cell launcher, loaded from its file."""
    spec = importlib.util.spec_from_file_location("cold_read_agy_cell", GEMINI_LAUNCHER_PATH)
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    return launcher


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", required=True, help="agy model id, e.g. gemini-4-neon-medium")
    parser.add_argument("prompt", help="the prompt, or - to read the prompt from stdin")
    arguments = parser.parse_args()
    prompt = sys.stdin.read() if arguments.prompt == "-" else arguments.prompt
    sandbox_program = "sandbox-exec" if sys.platform == "darwin" else "bwrap"
    agy_path = shutil.which("agy")
    for needed, found in (("agy", agy_path), (sandbox_program, shutil.which(sandbox_program))):
        if found is None:
            print(f"{PROGRAM}: refused: {needed} is not on PATH, so agy was not run.",
                  file=sys.stderr)
            return 1
    launcher = load_cold_read_skill_agy_cell_launcher_program_module()
    try:
        prompt_arguments, stdin_text = launcher.agy_command_arguments_and_stream_json_stdin_line_build_for_prompt(
            prompt, prompt_source="PROMPT, or stdin when PROMPT is -",
            instead="no codex launcher takes this program's place, so tell the agent or user that asked for this "
                    "answer that the prompt is too long for agy.")
    except launcher.AgyPromptOverUserMessageLimitRefusal as refusal:
        print("\n".join(f"{PROGRAM}: {line}" for line in str(refusal).splitlines()), file=sys.stderr)
        return refusal.exit_code
    agy_arguments = ["--model", arguments.model, *prompt_arguments]
    working_directory_context = (tempfile.TemporaryDirectory(prefix="agy-working-directory-")
                                 if sys.platform == "darwin" else contextlib.nullcontext())
    with working_directory_context as working_directory:
        if sys.platform == "darwin":
            command = [*launcher.credential_sandbox_prefix(), agy_path, *agy_arguments]
        else:
            command = [*empty_home_sandbox_prefix(pathlib.Path.home(), agy_path),
                       AGY_PATH_INSIDE_SANDBOX, *agy_arguments]
        environment = launcher.agy_environment_copy_without_gemini_api_key_or_github_token(os.environ)
        slot = agy_run_slot.AgyRunSlotOnNedBox(PROGRAM)
        try:
            slot.take()
        except OSError as error:
            print(f"{PROGRAM}: refused: its agy run slot, one of those that limit how many agy runs go on at once, could not be taken, so agy was not run: {error}",
                  file=sys.stderr)
            return 1
        try:
            result, stdout_lines, exit_code = agy_launch_read_stdout_to_stream_json_result_line_and_kill_process_group(
                command, stdin_text, working_directory, environment, slot.pass_fds,
                launcher.agy_stream_json_stdout_line_final_result_event_parse_to_exit_code_and_response_or_none)
        finally:
            slot.release()
    if result is not None and result[0] == 0:
        print(result[1], end="")
        return 0
    if result is not None or exit_code == 0:
        print(f"{PROGRAM}: exiting 1: "
              + ("agy's result line has a status other than SUCCESS" if result is not None else
                 "agy exited 0 but printed no result line, the stream-json line that carries its answer")
              + ", so there is no answer and nothing was printed to stdout.\n"
              f"{PROGRAM}: report this failure, with these lines and any stderr agy wrote "
              "above them, to the agent or user that asked you for the answer."
              + ("" if result is not None else f"\n{PROGRAM}: agy's stdout was:\n{stdout_shown(stdout_lines)}"),
              file=sys.stderr)
        return 1
    print(f"{PROGRAM}: the sandboxed agy run failed with exit code {exit_code}; "
          f"{sandbox_program}'s or agy's own message is above, and agy's stdout was:\n"
          f"{stdout_shown(stdout_lines)}", file=sys.stderr)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
