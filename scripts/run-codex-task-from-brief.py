#!/usr/bin/env python3
"""Run one Codex task from a brief file and wait for its report.

Usage:
  scripts/run-codex-task-from-brief.py -C <checkout> --brief <file> [-o <report>]
      [--sandbox read-only|workspace-write] [-m <model>] [--effort <effort>]
      [--no-network] [--writable-root <folder>]... [--outside-git-checkout]
      [--deadline-minutes <minutes>] [--run-log <file>]
      [--prefetch-github '<gh arguments>']... [--resume <session-id>]

-o may be left out only where the log-store is on this machine, as on ned-box:
the report and its companion files then go in the run's own numbered folder,
described below, as <that folder>/report.md, where no later run writes.
Elsewhere, as on the Mac, -o is required, and a run without it is refused;
there a run that writes its report also saves a copy of it as report.md in
its own numbered folder <agent-seat>/<brief file name without its
extension>/<number> of ~/.claude/codex-or-gemini-task-run-reports/, which
scripts/transcript-mirror-to-log-store.py copies to the log-store, and
prints the copy's path on stderr. When that copy cannot be saved, the run
exits 1, and the report stays at -o.

The program an agent uses to hand Codex a task. It always:
  - reads the prompt from the brief file, never from the command line;
  - gives Codex the prompt on stdin, closed after it, never as an argument,
    because Linux refuses any one argument of 131,072 bytes or more;
  - writes Codex's whole output to a run log, by default `<report>.run.log`;
  - leaves at <report> Codex's final message, unless Codex itself wrote a
    file there during the run, as a brief may tell it to: that file is kept,
    and the final message goes to `<report>.last-message`; either way the
    `report:` line it prints on success names <report>;
  - stops Codex when the deadline passes, and on Linux kills every process
    that Codex leaves running when it ends, by itself or at the deadline,
    except as nn-systems/general-tools/codex_run_processes_left_running_kill_by_environment_marker__common.py
    says;
  - runs Codex under a permission profile that denies credential files,
    extending `:read-only`, or `:workspace` with `--sandbox workspace-write`,
    and with Codex's memory store off;
  - lets Codex's commands reach the network and gives Codex its live web
    search tool, unless given --no-network, which takes both away;
  - removes the agent-seat's GitHub tokens from Codex's environment, which
    can push and merge, and sets GH_TOKEN to the read-only token in
    ~/.config/nedsnodes-sandboxed-models/, so that Codex's `gh` reads public
    GitHub. When that token cannot be read, Codex runs without one, and the
    run log's first line says why;
  - when the log-store is on this machine, creates the run's own numbered
    folder <agent-seat>/<brief file name without its extension>/<number> of
    ~/nedsnodes-logs/codex-and-gemini-sandboxed-task-runs-shared-writable-folder/,
    1 for the brief's first run and one more than the highest number there
    after that, lets Codex write in it, prints its path on stderr, and names
    it in the brief;
  - with --sandbox workspace-write and -C naming the top folder of a git
    worktree, tells Codex to write its commit message in the file
    commit-message.txt there, and, when Codex ends without error or timeout,
    commits the run's changes and runs the nn-test-suites they touch; see
    "Commit" below.

Options that widen what Codex may do, each off by default:
  --writable-root <folder>  let Codex write in this folder as well as the
                          checkout; refused without --sandbox workspace-write;
                          repeatable;
  --outside-git-checkout  let -C name a folder that is not a git checkout.

  --prefetch-github '<gh arguments>'  run `gh <gh arguments>` in the -C
                          checkout before Codex starts, and give Codex its
                          output as a file; repeatable. Only reading
                          commands are accepted. `pr list`, `pr view`,
                          `issue list` and `issue view` take any of their
                          options, and read the -C checkout's repository
                          unless given -R OWNER/REPO (give -R with
                          --outside-git-checkout). `api` takes exactly one
                          endpoint, which may read any repository, such as
                          repos/OWNER/REPO/pulls/12 with that repository's
                          OWNER/REPO, and only these options:
                          --jq/-q, --template/-t, --header/-H, --preview/-p
                          and --cache, each with its value as the next word
                          or after =, and --include/-i,
                          --paginate and --slurp; `api` has no -R. Any other
                          `api` option is refused. The endpoint `graphql` is
                          accepted, but it cannot send a query, because a
                          query needs -f, -F or --input. The commands
                          run with the agent-seat's own login, so they
                          also work when the read-only token is missing
                          or the run has --no-network. The files go in
                          `<report>.github-data/`, and the brief Codex gets
                          ends with a list of them.

--deadline-minutes bounds the --prefetch-github commands and Codex together;
the nn-test-suites run after the commit are outside it. A deadline longer than
the selector's millisecond timeout can hold, about 24 days, is not handled:
writing the brief to Codex's stdin then raises OverflowError.

--resume <session-id> sends the brief as a follow-up to that Codex session.
The id is on the `session id:` line near the top of the earlier run's run
log. Every other option applies as in a first run, -C included: Codex works
in the -C folder, not the one the session started in. --writable-root is
refused with --resume because `codex exec resume` does not accept --add-dir.

Commit: the program, which runs outside Codex's sandbox, stages every change
in the worktree and commits it with commit-message.txt as the message, using
the git identity the worktree gives the agent-seat, then deletes that file.
A commit-message.txt already there when the run starts is deleted first.
When the file is missing or empty, it commits nothing and lists the
uncommitted changes. A run that changes nothing commits nothing, and an
unneeded commit-message.txt is deleted. After a commit, the program runs the
worktree's own `scripts/run-all-test-suites.py
--only-suites-whose-recorded-inputs-changed-since <the commit HEAD was at when
the run started> --leave-recorded-inputs-and-failure-history-unchanged` in the
worktree, copying its output to stderr. A worktree whose HEAD names no commit
is refused before Codex starts. So is a run in which the brief, the report,
the run log, <report>.last-message or, with --prefetch-github,
<report>.github-data/ would lie inside the worktree and not be ignored by git,
because the commit would take that file with the change; a brief git tracks
is refused too, even unchanged. Symlinks are followed before the check. The agent-seat reviews the commit and pushes it.

On success it prints `report: <path>` and exits 0, or exits 75 when the report is kept but a process Codex left could not be killed, as nn-systems/general-tools/codex_run_processes_left_running_kill_by_environment_marker__common.py says. It exits 1, saying what
failed, when such a run is refused or git cannot tell whether its commit
would take one of those files, when a --prefetch-github command fails, or when Codex cannot be
started, exits nonzero, writes no report, or when the run passes its
deadline, or when the run's changes cannot be committed: no commit message,
or git refused the commit; and, after a commit, when the test-suite runner
cannot be started, names failing nn-test-suites, which the message lists, or
ends without judging every suite. It exits 2 on bad arguments. It needs no terminal, so
it can run as a background task.
"""

import argparse
import importlib.util
import math
import os
import pathlib
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time

_common_spec = importlib.util.spec_from_file_location(
    "cold_read_cell__common",
    pathlib.Path(__file__).resolve().parent.parent
    / "nn-systems" / "cold-read" / "cold_read_cell__common.py")
common = importlib.util.module_from_spec(_common_spec)
_common_spec.loader.exec_module(common)
_left_running_kill_spec = importlib.util.spec_from_file_location(
    "codex_run_processes_left_running_kill_by_environment_marker__common",
    pathlib.Path(__file__).resolve().parent.parent / "nn-systems" / "general-tools"
    / "codex_run_processes_left_running_kill_by_environment_marker__common.py")
left_running_kill = importlib.util.module_from_spec(_left_running_kill_spec)
_left_running_kill_spec.loader.exec_module(left_running_kill)

PROGRAM = "run-codex-task-from-brief"
PERMISSION_PROFILE_NAME = "codex-task-no-credentials"
SANDBOX_TO_PROFILE_BASE = {"read-only": ":read-only", "workspace-write": ":workspace"}
DEFAULT_DEADLINE_MINUTES = 60
# Codex gets this long to exit after SIGTERM before its process group is killed.
STOP_GRACE_SECONDS = 10
# macOS refuses a signal with EPERM while every process left in the group is a zombie,
# Codex itself included until it is reaped; the group is gone within about 0.2 s of
# Codex being reaped.
EXITING_GROUP_SIGNAL_ATTEMPTS = 50
EXITING_GROUP_SIGNAL_RETRY_SECONDS = 0.1
# The gh commands --prefetch-github runs: each only reads from GitHub.
PREFETCH_READING_SUBCOMMANDS = {("pr", "list"), ("pr", "view"), ("issue", "list"),
                                ("issue", "view")}
# The only `gh api` options --prefetch-github accepts: each only shapes how a GET
# request is sent or printed. Every other option is refused, since a deny-list of
# writing options missed forms gh still parses, such as `-iXDELETE` and `--jq -- -XPOST`.
# --verbose and --hostname are left out: one prints the request's headers, the other
# sends the login to another host.
PREFETCH_API_OPTIONS_TAKING_VALUE = {"--cache", "-H", "--header", "-p", "--preview",
                                     "-q", "--jq", "-t", "--template"}
PREFETCH_API_FLAGS_WITHOUT_VALUE = {"-i", "--include", "--paginate", "--slurp"}
PREFETCH_API_ACCEPTED_OPTIONS_TEXT = (
    "--jq/-q, --template/-t, --header/-H, --preview/-p and --cache, each followed by "
    "its value as the next word or after =, and --include/-i, --paginate and --slurp")
# Keeps a saved file's name well under the 255-byte limit of most file systems.
PREFETCH_FILE_NAME_WORDS_MAX_CHARACTERS = 80
# Its parent is the log-store, present only on ned-box.
CODEX_AND_GEMINI_SHARED_WRITABLE_FOLDER = (
    pathlib.Path.home() / "nedsnodes-logs"
    / "codex-and-gemini-sandboxed-task-runs-shared-writable-folder")
NO_AGENT_SEAT_NAME = "no-agent-seat-name"
CODEX_OR_GEMINI_COMMIT_MESSAGE_FILE_NAME = "commit-message.txt"
# A run's folder in the brief's folder: 1, 2, 3 and so on.
CODEX_OR_GEMINI_TASK_RUN_NUMBERED_FOLDER_NAME_PATTERN = re.compile(r"[1-9][0-9]*")
# Each attempt fails only when another run took that number in the same instant.
CODEX_OR_GEMINI_TASK_RUN_NUMBERED_FOLDER_CREATE_ATTEMPTS = 100
CODEX_OR_GEMINI_TASK_REPORT_FILE_NAME_IN_RUN_NUMBERED_FOLDER = "report.md"
_seat_shared_file_ship_spec = importlib.util.spec_from_file_location(
    "seat_shared_file_ship",
    pathlib.Path(__file__).resolve().parent / "seat-shared-file-ship.py")
seat_shared_file_ship = importlib.util.module_from_spec(_seat_shared_file_ship_spec)
_seat_shared_file_ship_spec.loader.exec_module(seat_shared_file_ship)
_test_suite_runner_spec = importlib.util.spec_from_file_location(
    "run_all_test_suites", pathlib.Path(__file__).resolve().parent / "run-all-test-suites.py")
test_suite_runner = importlib.util.module_from_spec(_test_suite_runner_spec)
_test_suite_runner_spec.loader.exec_module(test_suite_runner)
CODEX_OR_GEMINI_TEST_SUITE_RUNNER_IN_WORKTREE = pathlib.Path("scripts") / "run-all-test-suites.py"
_transcript_mirror_spec = importlib.util.spec_from_file_location(
    "transcript_mirror_to_log_store",
    pathlib.Path(__file__).resolve().parent / "transcript-mirror-to-log-store.py")
transcript_mirror = importlib.util.module_from_spec(_transcript_mirror_spec)
_transcript_mirror_spec.loader.exec_module(transcript_mirror)


def deadline_minutes_argparse_type_refuse_nonpositive_or_nonfinite(value: str) -> float:
    minutes = float(value)
    if not math.isfinite(minutes * 60) or minutes <= 0:
        raise argparse.ArgumentTypeError("use a positive deadline that is finite in seconds")
    return minutes


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scripts/run-codex-task-from-brief.py",
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-C", dest="checkout", required=True,
                        help="the checkout Codex works in")
    parser.add_argument("--brief", required=True,
                        help="file holding the whole prompt")
    parser.add_argument("-o", dest="report",
                        help="file the report ends up in: Codex's final message, or a file Codex "
                             "itself wrote at this path, which is then kept; required unless the "
                             "log-store is on this machine, where the default is report.md in "
                             "the run's numbered folder")
    parser.add_argument("--resume", metavar="SESSION_ID",
                        help="send the brief as a follow-up to this Codex session")
    parser.add_argument("--sandbox", choices=tuple(SANDBOX_TO_PROFILE_BASE),
                        default="read-only")
    parser.add_argument("-m", dest="model", help="Codex model id")
    parser.add_argument("--effort", help="reasoning effort, such as medium or xhigh")
    parser.add_argument("--no-network", action="store_true",
                        help="keep Codex's commands off the network and take away its "
                             "web search tool")
    parser.add_argument("--writable-root", action="append", default=[], metavar="FOLDER",
                        help="a folder Codex may write in besides the checkout; refused without "
                             "--sandbox workspace-write; repeatable")
    parser.add_argument("--outside-git-checkout", action="store_true",
                        help="let -C name a folder that is not a git checkout")
    parser.add_argument("--deadline-minutes", type=deadline_minutes_argparse_type_refuse_nonpositive_or_nonfinite,
                        default=DEFAULT_DEADLINE_MINUTES,
                        help="stop the run, the --prefetch-github commands and Codex "
                             f"together, after this many minutes (default {DEFAULT_DEADLINE_MINUTES})")
    parser.add_argument("--run-log", help="file for Codex's output (default <report>.run.log)")
    parser.add_argument("--prefetch-github", action="append", default=[],
                        metavar="GH_ARGUMENTS",
                        help="arguments for one reading gh command run before Codex "
                             "starts, its output given to Codex as a file; repeatable")
    return parser


def prefetch_quoting_error(gh_arguments: str):
    """Return why these gh arguments cannot be split into words, or None when they can."""
    try:
        shlex.split(gh_arguments)
    except ValueError as error:
        return str(error)
    return None


def api_refusal(words):
    """Return why these `gh api` words may do more than read, or None when they only read.

    Accepts exactly one endpoint and the options in PREFETCH_API_OPTIONS_TAKING_VALUE
    and PREFETCH_API_FLAGS_WITHOUT_VALUE. A value-taking option's value is consumed as
    gh consumes it, even when it starts with "-"."""
    endpoints = []
    index = 0
    while index < len(words):
        word = words[index]
        option, has_attached_value = word.split("=", 1)[0], "=" in word
        if not word.startswith("-") or word == "-":
            endpoints.append(word)
        elif option in PREFETCH_API_OPTIONS_TAKING_VALUE:
            if not has_attached_value:
                if index + 1 >= len(words):
                    return f"`gh api` option `{option}` has no value after it"
                index += 1
        elif word in PREFETCH_API_FLAGS_WITHOUT_VALUE:
            pass
        else:
            return f"`gh api` option `{word}` is not accepted"
        index += 1
    if len(endpoints) != 1:
        return (f"`gh api` needs exactly one endpoint, such as repos/OWNER/REPO/pulls/12, "
                f"and got {len(endpoints)}")
    return None


def prefetch_refusal(gh_arguments: str):
    """Return why --prefetch-github must not run these gh arguments, or None when it may.

    The arguments' quoting must already be readable; see prefetch_quoting_error."""
    words = shlex.split(gh_arguments)
    if tuple(words[:2]) in PREFETCH_READING_SUBCOMMANDS:
        return None
    if words[:1] == ["api"]:
        return api_refusal(words[1:])
    return "it is not `pr list`, `pr view`, `issue list`, `issue view` or `api`"


def prefetch_file_name(number: int, words) -> str:
    stem = "-".join(re.sub(r"[^A-Za-z0-9]+", "-", word).strip("-") for word in words[:4])
    return f"{number:02d}-{stem[:PREFETCH_FILE_NAME_WORDS_MAX_CHARACTERS]}.txt"


def prefetch_github_data(commands, data_folder: pathlib.Path, checkout: pathlib.Path,
                         deadline: float, deadline_minutes: float):
    """Run each gh command in the checkout and save its output, all before the monotonic
    time `deadline`; return (files, None) or (None, error)."""
    shutil.rmtree(data_folder, ignore_errors=True)
    data_folder.mkdir(parents=True)
    files = []
    for number, gh_arguments in enumerate(commands, start=1):
        words = shlex.split(gh_arguments)
        target = data_folder / prefetch_file_name(number, words)
        try:
            # In the checkout, so that gh without -R reads that checkout's repository.
            result = subprocess.run(["gh", *words], cwd=checkout, stdin=subprocess.DEVNULL,
                                    capture_output=True, text=True,
                                    timeout=max(deadline - time.monotonic(), 0.001))
        except subprocess.TimeoutExpired:
            return None, (f"`gh {gh_arguments}` was still running when the run's "
                          f"{deadline_minutes:g}-minute deadline passed, and was stopped; "
                          f"Codex was not started.\n"
                          f"The deadline covers every --prefetch-github command and Codex "
                          f"together. If the run needs longer, run it again with a larger "
                          f"--deadline-minutes.")
        except OSError as error:
            return None, f"could not run `gh {gh_arguments}`: {error}; Codex was not started."
        if result.returncode != 0:
            return None, (f"`gh {gh_arguments}` exited {result.returncode}; Codex was not "
                          f"started. gh said: {result.stderr.strip() or '(nothing)'}")
        target.write_text(result.stdout, encoding="utf-8")
        files.append((target, gh_arguments))
    return files, None


def brief_with_prefetched_files(prompt: str, files) -> str:
    listing = "\n".join(f"- {path}: the output of `gh {arguments}`" for path, arguments in files)
    return (f"{prompt.rstrip()}\n\n"
            f"The GitHub data below was fetched for you before you started, one file "
            f"per command:\n"
            f"{listing}\n")


def codex_or_gemini_task_run_subfolder_in_shared_writable_folder_create(brief: pathlib.Path):
    """Create and return this run's numbered folder inside the brief's folder of the shared
    writable folder, or None when the log-store is not on this machine."""
    if not CODEX_AND_GEMINI_SHARED_WRITABLE_FOLDER.parent.is_dir():
        return None
    return codex_or_gemini_task_run_numbered_folder_create(CODEX_AND_GEMINI_SHARED_WRITABLE_FOLDER, brief)


def codex_or_gemini_task_run_numbered_folder_create(base: pathlib.Path, brief: pathlib.Path):
    """Create and return this run's numbered folder in base/<agent-seat>/<brief stem>/."""
    seat = seat_shared_file_ship.seat_name_from_environment() or NO_AGENT_SEAT_NAME
    brief_folder = base / seat / brief.stem
    brief_folder.mkdir(parents=True, exist_ok=True)
    attempts = CODEX_OR_GEMINI_TASK_RUN_NUMBERED_FOLDER_CREATE_ATTEMPTS
    number = 1 + max((int(entry.name) for entry in brief_folder.iterdir()
                      if CODEX_OR_GEMINI_TASK_RUN_NUMBERED_FOLDER_NAME_PATTERN.fullmatch(
                          entry.name)), default=0)
    # os.mkdir fails on an existing folder, so two runs started together never share one.
    for candidate in range(number, number + attempts):
        try:
            os.mkdir(brief_folder / str(candidate))
        except FileExistsError:
            continue
        return brief_folder / str(candidate)
    raise OSError(
        f"every numbered folder from {number} to {number + attempts - 1} "
        f"in {brief_folder} was taken by another run as this one tried to create it.\n"
        f"Start the run again; if this happens again, look in {brief_folder} for what "
        f"is creating folders there.")


def codex_or_gemini_task_report_path_in_run_numbered_folder_when_dash_o_omitted(
        parser: argparse.ArgumentParser, shared_subfolder):
    """Return the report's path in the run's numbered folder; with no numbered folder, refuse
    the run through parser.error, which exits 2."""
    if shared_subfolder is None:
        parser.error(
            f"-o is required on this machine: the log-store "
            f"{CODEX_AND_GEMINI_SHARED_WRITABLE_FOLDER.parent} is not here, so the run has no "
            f"numbered folder there to write its report in.\n"
            f"Give -o with the file the report is to be written to.")
    return shared_subfolder / CODEX_OR_GEMINI_TASK_REPORT_FILE_NAME_IN_RUN_NUMBERED_FOLDER


def codex_or_gemini_task_report_copy_into_run_numbered_folder_on_a_machine_without_the_log_store(
        brief: pathlib.Path, report: pathlib.Path):
    """Where the log-store is not on this machine, copy report as report.md into this run's
    numbered folder under the folder transcript-mirror-to-log-store.py copies to the
    log-store, and return the copy's path; return None where the log-store is here."""
    if CODEX_AND_GEMINI_SHARED_WRITABLE_FOLDER.parent.is_dir():
        return None
    folder = codex_or_gemini_task_run_numbered_folder_create(
        pathlib.Path.home()
        / transcript_mirror.CODEX_OR_GEMINI_TASK_RUN_REPORTS_DIRECTORY_UNDER_HOME_ON_A_MACHINE_WITHOUT_THE_LOG_STORE,
        brief)
    copy = folder / CODEX_OR_GEMINI_TASK_REPORT_FILE_NAME_IN_RUN_NUMBERED_FOLDER
    shutil.copyfile(report, copy)
    return copy


def brief_with_shared_writable_subfolder(prompt: str, subfolder: pathlib.Path) -> str:
    return (f"{prompt.rstrip()}\n\n"
            f"Write any notes or outputs of this task, other than the report and the "
            f"code you are asked to change, in this folder: {subfolder}\n")


def codex_or_gemini_workspace_write_run_worktree_path_to_commit_later_or_none(
        checkout: pathlib.Path, sandbox: str):
    """Return the checkout when the launcher commits the run's changes in it, which is when
    the run may write and the checkout is the top folder of a git worktree; else None."""
    if sandbox != "workspace-write":
        return None
    # Equality, not "inside a work tree": a stray .git above a plain folder, such as the
    # /tmp/.git a Codex sandbox with /tmp writable creates, would otherwise count.
    result = subprocess.run(["git", "-C", str(checkout), "rev-parse", "--show-toplevel"],
                            stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if result.returncode != 0 or pathlib.Path(result.stdout.strip()).resolve() != checkout:
        return None
    return checkout


def codex_or_gemini_workspace_write_run_files_the_commit_would_take_refusal(
        worktree: pathlib.Path, brief: pathlib.Path, files_the_run_writes):
    """Return why the run is refused because its commit in the worktree would take the brief
    or a file the run writes, or None when it would take neither.

    files_the_run_writes holds (what the file is, path, whether it is a folder) for each.
    Paths are resolved first, so a symlink counts where it points. Each path inside the
    worktree is refused unless git ignores it, even when git tracks it."""
    taken = []
    for what, path, is_folder in [("the brief", brief, False), *files_the_run_writes]:
        resolved = path.resolve()
        if not resolved.is_relative_to(worktree):
            continue
        # A folder-only ignore pattern, such as `logs/`, matches only a path ending in /.
        relative = resolved.relative_to(worktree).as_posix() + ("/" if is_folder else "")
        command = ["git", "check-ignore", "--quiet", "--", relative]
        result = subprocess.run(command, cwd=worktree, stdin=subprocess.DEVNULL,
                                capture_output=True, text=True)
        # check-ignore exits 1 for a path git does not ignore.
        if result.returncode not in (0, 1):
            said = result.stderr.strip() or result.stdout.strip() or "(nothing)"
            return (f"could not tell whether the run's commit would take {what} {resolved}: "
                    f"`{shlex.join(command)}`, run in {worktree}, exited {result.returncode} "
                    f"and said: {said}\n"
                    f"The model was not started.\n"
                    f"Fix what git reported, then start the run again.")
        if result.returncode == 1:
            taken.append((what, f"  {what} {resolved}{'/' if is_folder else ''}"))
    if not taken:
        return None
    listing = "\n".join(line for _, line in taken)
    beside_the_report = ("; <report>.last-message and <report>.github-data/ lie beside the "
                         "report, so they move with -o"
                         if any(what.startswith("<report>") for what, _ in taken) else "")
    return (f"refused the run before the model started: when it succeeds, the program "
            f"commits every change in {worktree} that git does not ignore, so it would commit "
            f"these files with the run's change:\n{listing}\n"
            f"Give --brief, -o and --run-log paths outside {worktree}, or paths git ignores "
            f"there{beside_the_report}.")


def brief_with_commit_message_file_instruction(prompt: str, worktree: pathlib.Path) -> str:
    message_file = worktree / CODEX_OR_GEMINI_COMMIT_MESSAGE_FILE_NAME
    return (f"{prompt.rstrip()}\n\n"
            f"When you have changed files in {worktree}, write the commit message for your "
            f"changes in the file {message_file}: a subject line, a blank line, and a body "
            f"saying what changed and why. Do not run git add or git commit: when you finish, "
            f"the program that started you stages every change in {worktree}, commits it with "
            f"that message, and deletes the file. Without the file, your changes are not "
            f"committed.\n")


def codex_or_gemini_finished_workspace_write_run_changes_commit(worktree: pathlib.Path):
    """Commit every change in the worktree with the message in its commit-message.txt, and
    delete that file; return (what was done, or None when nothing was to commit; the
    failure, or None)."""
    message_file = worktree / CODEX_OR_GEMINI_COMMIT_MESSAGE_FILE_NAME
    every_change_but_the_message_file = [
        "--", ".", f":(exclude){CODEX_OR_GEMINI_COMMIT_MESSAGE_FILE_NAME}"]
    step = "list the run's changes"
    try:
        changes = subprocess.run(
            ["git", "status", "--short", "--untracked-files=all",
             *every_change_but_the_message_file], cwd=worktree, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, check=True).stdout
        if not changes.strip():
            message_file.unlink(missing_ok=True)
            return None, None
        if not message_file.is_file() or not message_file.read_text(encoding="utf-8").strip():
            return None, (
                f"the run ended without error but left {message_file} missing or empty, so "
                f"its changes in {worktree} were not committed:\n{changes.rstrip()}\n"
                f"Review the changes; to keep them, commit them yourself with a message that "
                f"says what they do.")
        step = "stage the run's changes"
        subprocess.run(["git", "add", "--all", *every_change_but_the_message_file],
                       cwd=worktree, stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, check=True)
        step = "commit the run's changes"
        subprocess.run(["git", "commit", "--quiet", "--file", str(message_file)],
                       cwd=worktree, stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, check=True)
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=worktree,
                                stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                check=True).stdout.strip()
    except subprocess.CalledProcessError as error:
        said = (error.stderr or "").strip() or (error.stdout or "").strip() or "(nothing)"
        return None, (
            f"could not {step} in {worktree}: `{' '.join(error.cmd)}` exited "
            f"{error.returncode} and said: {said}\n"
            f"The run's changes are left in the worktree, and {message_file} is kept.\n"
            f"Fix what git reported, then commit the changes yourself, with that file as "
            f"the message, and delete the file.")
    message_file.unlink()
    return f"committed the run's changes in {worktree} as {commit}.", None


def codex_or_gemini_workspace_write_run_start_commit(worktree: pathlib.Path):
    """Return (the commit HEAD is at in the worktree, None), or (None, the failure)."""
    result = subprocess.run(["git", "rev-parse", "--verify", "HEAD"], cwd=worktree,
                            stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if result.returncode != 0:
        said = result.stderr.strip() or result.stdout.strip() or "(nothing)"
        return None, (
            f"could not read the commit HEAD is at in {worktree}: `git rev-parse --verify "
            f"HEAD` exited {result.returncode} and said: {said}\n"
            f"The model was not started: after committing a run's changes, the program runs "
            f"the nn-test-suites whose recorded inputs changed since that commit.\n"
            f"Give -C a topic-worktree whose branch has a commit.")
    return result.stdout.strip(), None


def codex_or_gemini_committed_run_test_suites_whose_recorded_inputs_changed_run(
        worktree: pathlib.Path, start_commit: str):
    """Run the worktree's own test-suite runner on the suites whose recorded inputs changed
    since start_commit, copying its output to stderr; return None when every suite passed,
    else the failure."""
    arguments = [str(CODEX_OR_GEMINI_TEST_SUITE_RUNNER_IN_WORKTREE),
                 "--only-suites-whose-recorded-inputs-changed-since", start_commit,
                 "--leave-recorded-inputs-and-failure-history-unchanged"]
    shown = shlex.join(arguments)
    kept = f"The run's commit is kept in {worktree}, and nothing was pushed."
    push_when_passing = f"Push the commit only once `{shown}`, run in {worktree}, passes."
    failing, unfinished = [], []
    print(f"{PROGRAM}: running the nn-test-suites the run's change touches: {shown}",
          file=sys.stderr, flush=True)
    try:
        # Started by its own path, so a worktree without the runner fails to start it.
        with subprocess.Popen([str(worktree / CODEX_OR_GEMINI_TEST_SUITE_RUNNER_IN_WORKTREE),
                               *arguments[1:]], cwd=worktree, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                              errors="replace") as runner:
            for line in runner.stdout:
                sys.stderr.write(line)
                sys.stderr.flush()
                if line.startswith(test_suite_runner.FAILED_SUITE_LINE_PREFIX):
                    suite = line[len(test_suite_runner.FAILED_SUITE_LINE_PREFIX):].split(" ", 1)[0]
                    if suite not in failing:
                        failing.append(suite)
                elif line.startswith((
                        test_suite_runner.NOT_RUN_SUITE_LINE_PREFIX,
                        *test_suite_runner.TEST_RUNNER_WHOLE_RUN_NOT_RUN_TO_THE_END_LINE_PREFIXES_FILE_PATH_AND_BARE_NAME_FORMS)):
                    unfinished.append(line.strip())
    except OSError as error:
        return (f"could not start `{shown}` in {worktree} after committing the run's changes: "
                f"{error}, so no nn-test-suite was run on the commit. {kept}\n"
                f"{push_when_passing}")
    status = runner.returncode
    if status == test_suite_runner.EXIT_ALL_PASSED:
        return None
    if status == test_suite_runner.EXIT_SOME_FAILED and failing:
        return (f"nn-test-suites the run's change touches failed after its commit: "
                f"{', '.join(failing)}. Each one's FAIL line above names its log. {kept}\n"
                f"Read each failing suite's log, fix the cause, and commit the fix in "
                f"{worktree}, yourself or with another run whose brief names the failing "
                f"suites and their logs.\n{push_when_passing}")
    printed = "".join(f"  {line}\n" for line in unfinished)
    return (f"`{shown}`, run in {worktree} after committing the run's changes, ended with "
            f"{test_suite_runner.describe_exit(status)} without naming a failing suite, so "
            f"not every suite the change touches was judged"
            + (f"; it printed\n{printed}" if printed else ".\n")
            + f"Its whole output is above. {kept}\n"
            f"Do what its output says.\n{push_when_passing}")


def codex_command(checkout: pathlib.Path, last_message: pathlib.Path, sandbox: str,
                  model, effort, prompt: str, network: bool = True,
                  writable_roots=(), outside_git_checkout: bool = False,
                  resume=None, shared_subfolder=None) -> list:
    # Resume accepts no -C; exec's working directory applies to its subcommand.
    command = ["codex", "exec", "-C", str(checkout)]
    if resume is not None:
        command.append("resume")
    command += [
        *common.codex_credential_denying_permission_profile_arguments(
            PERMISSION_PROFILE_NAME, SANDBOX_TO_PROFILE_BASE[sandbox], network=network,
            writable_paths=[shared_subfolder] if shared_subfolder else []),
        "--disable", "memories",
        "-o", str(last_message),
    ]
    for root in writable_roots:
        command += ["--add-dir", str(root)]
    if outside_git_checkout:
        command.append("--skip-git-repo-check")
    # `codex exec` does not accept --search; this config key is what that flag sets. Left
    # unset, Codex still searches from its cache (codex-cli 0.169.1 takes "disabled").
    command += ["-c", 'web_search="live"' if network else 'web_search="disabled"']
    if model:
        command += ["-m", model]
    if effort:
        command += ["-c", f"model_reasoning_effort={effort}"]
    # The prompt goes on stdin; `-` asks for it there, for exec and for resume alike.
    # `--` keeps a session id that begins with "-" from being read as an option.
    return command + ["--"] + ([resume] if resume is not None else []) + ["-"]


def signal_process_group(process: subprocess.Popen, signal_number: int) -> bool:
    """Send the signal to Codex's group; return False when the group is already gone."""
    attempts_left = EXITING_GROUP_SIGNAL_ATTEMPTS
    while True:
        try:
            os.killpg(process.pid, signal_number)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            attempts_left -= 1
            if attempts_left == 0:
                raise
            # Only this program can reap Codex, so a group whose last member is Codex's
            # zombie would refuse every attempt.
            process.poll()
            time.sleep(EXITING_GROUP_SIGNAL_RETRY_SECONDS)


def stop_process_group(process: subprocess.Popen) -> None:
    if not signal_process_group(process, signal.SIGTERM):
        return
    try:
        process.wait(timeout=STOP_GRACE_SECONDS)
    except subprocess.TimeoutExpired:
        pass
    # Codex exiting is not enough: a process it started may outlive SIGTERM in the same group.
    signal_process_group(process, signal.SIGKILL)
    process.wait()


def place_final_message(report: pathlib.Path, last_message: pathlib.Path) -> None:
    """Move Codex's final message to the report path, unless Codex wrote a file there itself.

    `codex exec -o` writes the final message after the run, so giving it the report path
    would overwrite a report a brief told Codex to write there.
    """
    if last_message.exists() and not report.exists():
        last_message.replace(report)


def fail(message: str) -> int:
    print(f"{PROGRAM}: {message}", file=sys.stderr)
    return 1


def main(argv=None) -> int:
    parser = build_argument_parser()
    args = parser.parse_args(argv)
    if args.resume is not None and args.writable_root:
        parser.error(
            "refused --writable-root with --resume: `codex exec resume` does not "
            "accept --add-dir.\n"
            "To resume without extra writable folders, omit --writable-root.\n"
            "To start a new task with extra writable folders, omit --resume.")
    if args.writable_root and args.sandbox != "workspace-write":
        parser.error("--writable-root requires --sandbox workspace-write")
    for gh_arguments in args.prefetch_github:
        quoting_error = prefetch_quoting_error(gh_arguments)
        if quoting_error:
            parser.error(
                f"could not read the quoting of --prefetch-github '{gh_arguments}': "
                f"{quoting_error}.\n"
                f"Quote it as a shell would, with every quotation mark closed, such as "
                f"--prefetch-github 'pr view 12 --json \"title,body\"'.")
        refusal = prefetch_refusal(gh_arguments)
        if refusal:
            parser.error(
                f"refused --prefetch-github '{gh_arguments}': {refusal}. The gh command runs "
                f"with the login Codex is kept from, so only commands known to read from "
                f"GitHub are accepted.\n"
                f"Use `pr list`, `pr view`, `issue list` or `issue view`, with any of their "
                f"options and -R OWNER/REPO when -C is not a checkout of that repository; "
                f"or `api` with one endpoint, which may read any repository, such as "
                f"repos/OWNER/REPO/pulls/12 with that repository's OWNER/REPO, no -R, and only "
                f"these options: {PREFETCH_API_ACCEPTED_OPTIONS_TEXT}.")
    checkout = pathlib.Path(args.checkout).resolve()
    brief = pathlib.Path(args.brief).resolve()
    if not checkout.is_dir():
        parser.error(f"the checkout {checkout} is not a directory.")
    try:
        prompt = brief.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        parser.error(f"could not read the brief {brief}: {error}")
    if not prompt.strip():
        parser.error(f"the brief {brief} is empty.")
    try:
        shared_subfolder = codex_or_gemini_task_run_subfolder_in_shared_writable_folder_create(brief)
    except OSError as error:
        return fail(f"could not create the run's folder in "
                    f"{CODEX_AND_GEMINI_SHARED_WRITABLE_FOLDER}: {error}")
    report = (pathlib.Path(args.report).resolve() if args.report is not None
              else codex_or_gemini_task_report_path_in_run_numbered_folder_when_dash_o_omitted(
                  parser, shared_subfolder))
    run_log = pathlib.Path(args.run_log).resolve() if args.run_log else report.with_name(
        report.name + ".run.log")
    if len({brief, report, run_log}) != 3:
        parser.error("--brief, -o and --run-log must name different files")
    last_message = report.with_name(report.name + ".last-message")
    github_data = report.with_name(report.name + ".github-data")
    worktree_to_commit = codex_or_gemini_workspace_write_run_worktree_path_to_commit_later_or_none(
        checkout, args.sandbox)
    if worktree_to_commit:
        # Before anything is written, so a refused run leaves the worktree as it was.
        refusal = codex_or_gemini_workspace_write_run_files_the_commit_would_take_refusal(
            worktree_to_commit, brief,
            [("the report", report, False), ("the run log", run_log, False),
             ("<report>.last-message", last_message, False),
             *([("<report>.github-data/", github_data, True)] if args.prefetch_github else [])])
        if refusal:
            return fail(refusal)
    # A report left by an earlier run must not pass for this run's.
    report.unlink(missing_ok=True)
    last_message.unlink(missing_ok=True)
    seconds_left = args.deadline_minutes * 60
    if args.prefetch_github:
        prefetch_started = time.monotonic()
        deadline = prefetch_started + seconds_left
        files, error = prefetch_github_data(
            args.prefetch_github, github_data,
            checkout, deadline, args.deadline_minutes)
        if error:
            return fail(error)
        prompt = brief_with_prefetched_files(prompt, files)
        seconds_left -= time.monotonic() - prefetch_started
        if seconds_left <= 0:
            return fail(f"the --prefetch-github commands used the whole "
                        f"{args.deadline_minutes:g}-minute deadline, so Codex was not started.\n"
                        f"The deadline covers every --prefetch-github command and Codex "
                        f"together. If the run needs longer, run it again with a larger "
                        f"--deadline-minutes.")
    if shared_subfolder:
        print(f"{PROGRAM}: this run's folder is {shared_subfolder}", file=sys.stderr)
        prompt = brief_with_shared_writable_subfolder(prompt, shared_subfolder)
    if worktree_to_commit:
        start_commit, error = codex_or_gemini_workspace_write_run_start_commit(worktree_to_commit)
        if error:
            return fail(error)
        # A message left by an earlier run must not pass for this run's.
        (worktree_to_commit / CODEX_OR_GEMINI_COMMIT_MESSAGE_FILE_NAME).unlink(missing_ok=True)
        prompt = brief_with_commit_message_file_instruction(prompt, worktree_to_commit)
    command = codex_command(
        checkout, last_message, args.sandbox, args.model, args.effort, prompt,
        network=not args.no_network,
        writable_roots=[pathlib.Path(root).resolve() for root in args.writable_root],
        outside_git_checkout=args.outside_git_checkout, resume=args.resume,
        shared_subfolder=shared_subfolder)
    environment, token_note = (
        common.process_environment_copy_with_agent_seat_github_tokens_replaced_by_read_only_github_token(
            os.environ))
    print(f"{PROGRAM}: running Codex in {checkout}; log {run_log}", file=sys.stderr)
    with left_running_kill.codex_start_environment_variables_with_run_marker_whose_processes_left_running_are_killed_on_exit(
            PROGRAM, environment) as environment:
        try:
            with open(run_log, "w", encoding="utf-8") as log:
                if token_note:
                    log.write(f"{PROGRAM}: {token_note}\n")
                    log.flush()
                # Its own process group, so the deadline stops Codex and what is in its group.
                process = subprocess.Popen(
                    command, stdin=subprocess.PIPE, stdout=log,
                    stderr=subprocess.STDOUT, start_new_session=True, text=True,
                    env=environment)
        except OSError as error:
            return fail(f"could not start Codex: {error}")
        try:
            process.communicate(prompt, timeout=seconds_left)
            exit_code = process.returncode
        except subprocess.TimeoutExpired:
            stop_process_group(process)
            exit_code = None
    common.sandboxed_model_run_output_gh_read_only_github_token_refused_by_github_check_and_report(
        PROGRAM, run_log.read_text(encoding="utf-8", errors="replace"))
    if exit_code is None:
        place_final_message(report, last_message)
        shared = ("The deadline covers every --prefetch-github command and Codex "
                  "together. " if args.prefetch_github else "")
        return fail(
            f"Codex was still running when the run's {args.deadline_minutes:g}-minute "
            f"deadline passed, and was stopped; its output so far is in {run_log}.\n"
            f"{shared}If the run needs longer, run it again with a larger "
            f"--deadline-minutes.")
    place_final_message(report, last_message)
    if exit_code != 0:
        return fail(f"Codex exited {exit_code}; its output is in {run_log}.")
    try:
        has_report = report.is_file() and report.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError) as error:
        return fail(f"could not read the report at {report}: {error}; the run log is {run_log}.")
    if not has_report:
        return fail(f"Codex exited 0 but wrote no report at {report}; "
                    f"its output is in {run_log}.")
    if last_message.exists():
        print(f"{PROGRAM}: Codex wrote the report at {report} itself, so it is kept; "
              f"Codex's final message is in {last_message}.", file=sys.stderr)
    # A copy that fails does not stop the commit: the run's changes are kept either way.
    report_copy_error = None
    try:
        report_copy = (
            codex_or_gemini_task_report_copy_into_run_numbered_folder_on_a_machine_without_the_log_store(
                brief, report))
    except OSError as error:
        report_copy, report_copy_error = None, (
            f"could not save the copy of the report that goes to the log-store: "
            f"{error}\nThe report is at {report}.")
    if report_copy:
        print(f"{PROGRAM}: a copy of the report, which goes to the log-store, is at "
              f"{report_copy}", file=sys.stderr)
    report_copy_note = f"\n{report_copy_error}" if report_copy_error else ""
    if worktree_to_commit:
        done, error = codex_or_gemini_finished_workspace_write_run_changes_commit(
            worktree_to_commit)
        if error:
            return fail(f"{error}\nThe report is at {report}.{report_copy_note}")
        if done:
            print(f"{PROGRAM}: {done}", file=sys.stderr)
            error = codex_or_gemini_committed_run_test_suites_whose_recorded_inputs_changed_run(
                worktree_to_commit, start_commit)
            if error:
                return fail(f"{error}\nThe report is at {report}.{report_copy_note}")
    if report_copy_error:
        return fail(report_copy_error)
    print(f"report: {report}")
    return 0


if __name__ == "__main__":
    sys.exit(left_running_kill.exit_code_unchanged_or_zero_replaced_by_codex_process_left_running_survived_kill_exit_status(main()))
