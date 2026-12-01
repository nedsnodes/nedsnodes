#!/usr/bin/env python3
"""Run one `agy --print` prompt inside a sandbox, and print agy's answer.

Usage:
  nn-systems/general-tools/agy-print-prompt-run-in-empty-home-sandbox.py --model MODEL PROMPT
  nn-systems/general-tools/agy-print-prompt-run-in-empty-home-sandbox.py --model MODEL - < FILE

MODEL is a model name agy accepts, such as gemini-3.8-flash-medium. A PROMPT
of `-` is read from stdin; use it for a prompt of 131,072 bytes or more,
which Linux refuses as one argument.

Runs `agy --model MODEL` without --dangerously-skip-permissions, inside bwrap
or sandbox-exec, the sandbox program, and gives agy the prompt on stdin as
the cold-read agy cell does, with stream-json output. It prints agy's answer,
the response of agy's result line, to stdout, and passes agy's stderr
through. Its exit code is
listed under "Exit codes" below. Whenever the sandbox program exits nonzero,
this program adds one line of its own to stderr, after the messages of agy or
the sandbox program. GEMINI_API_KEY is removed from agy's environment, because
a key is billed per call and agy's own Google login, in ~/.gemini, is not. The
agent-seat's GitHub tokens, which can push and merge, are removed too: every
name in AGENT_SEAT_GITHUB_TOKEN_ENVIRONMENT_VARIABLES of
nn-systems/cold-read/cold-read-cell-common.py, GH_TOKEN and GITHUB_TOKEN among
them. No read-only token takes their place. How gh behaves inside the macOS
sandbox is said beside CREDENTIAL_DIRECTORIES in
nn-systems/cold-read/cold-read-cell-common.py.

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
nn-systems/cold-read/cold-read-cell-common.py: ~/.config/nedsnodes,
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
nn-systems/general-tools/agy-runs-at-most-twelve-at-once-on-ned-box-slot-take-and-release-common.py
says how. This program waits while all are taken, with no time limit, and the wait counts
toward any limit its caller sets.

Exit codes, and where each comes from:
- 2: argument parsing, on any argument error, such as a missing --model or
  PROMPT or an unknown option. Nothing was run.
- 1, with a line on stderr: agy or the sandbox program is not on PATH, or the
  run slot could not be taken. Nothing was run.
- 1, with a line on stderr: agy exited 0 but its result line is missing or
  its status is not SUCCESS. Nothing is printed to stdout.
- 64, with lines on stderr: the prompt is longer than agy reads whole, the
  limit nn-systems/cold-read/cold-read-agy-cell.py names. agy was not given it.
- any other outcome: the code the sandbox program exited with. That is agy's
  own code when agy ran. When the sandbox program failed before agy started,
  it is that program's own code: 1 for bwrap, such as for a bind it cannot
  make, and a code of sandbox-exec's own choosing on macOS.
The same code can come from more than one place: a 1 can mean a program
missing from PATH, an agy run slot that could not be taken, a bwrap failure or a
failure inside agy, a 2 can come from
agy as well as from argument parsing, and no code from bwrap or sandbox-exec
can be told from the same code from agy. Only stderr tells them apart.
Nothing is retried.
"""

import argparse
import contextlib
import importlib.util
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

PROGRAM = "agy-print-prompt-run-in-empty-home-sandbox"
AGY_PATH_INSIDE_SANDBOX = "/run/agy-bin/agy"
GEMINI_LAUNCHER_PATH = (pathlib.Path(__file__).resolve().parents[1]
                        / "cold-read" / "cold-read-agy-cell.py")


_agy_run_slot_spec = importlib.util.spec_from_file_location(
    "agy_runs_at_most_twelve_at_once_on_ned_box_slot_take_and_release_common",
    pathlib.Path(__file__).resolve().parent
    / "agy-runs-at-most-twelve-at-once-on-ned-box-slot-take-and-release-common.py")
agy_run_slot = importlib.util.module_from_spec(_agy_run_slot_spec)
_agy_run_slot_spec.loader.exec_module(agy_run_slot)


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


def load_cold_read_skill_agy_cell_launcher_program_module():
    """Return the Gemini cold-read-cell launcher, loaded from its file."""
    spec = importlib.util.spec_from_file_location("cold_read_agy_cell", GEMINI_LAUNCHER_PATH)
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    return launcher


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", required=True, help="agy model id, e.g. gemini-3.8-flash-medium")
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
            completed = subprocess.run(command, input=stdin_text, stdout=subprocess.PIPE, text=True,
                                       cwd=working_directory, env=environment, pass_fds=slot.pass_fds)
        finally:
            slot.release()
    exit_code = completed.returncode
    results = [result for result in map(
        launcher.agy_stream_json_stdout_line_final_result_event_parse_to_exit_code_and_response_or_none,
        (completed.stdout or "").splitlines()) if result is not None]
    if exit_code == 0 and (not results or results[0][0] != 0):
        print(f"{PROGRAM}: exiting 1: agy exited 0 but "
              + ("printed no result line, the stream-json line that carries its answer"
                 if not results else "its result line's status is not SUCCESS")
              + ", so there is no answer and nothing was printed to stdout.\n"
              f"{PROGRAM}: report this failure, with these lines and any stderr agy wrote "
              "above them, to the agent or user that asked you for the answer.",
              file=sys.stderr)
        return 1
    if results:
        print(results[0][1], end="")
    if exit_code != 0:
        print(f"{PROGRAM}: the sandboxed agy run failed with exit code {exit_code}; "
              f"{sandbox_program}'s or agy's own message is above.", file=sys.stderr)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
