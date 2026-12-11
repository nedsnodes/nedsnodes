#!/usr/bin/env python3
"""Run a Gemini task from a UTF-8 brief file inside agy's credential sandbox.

Usage: run-gemini-task-from-brief.py -C CHECKOUT --brief FILE -o REPORT
       [--sandbox read-only|workspace-write] [-m MODEL] [--effort EFFORT]
       [--writable-root FOLDER]... [--network] [--deadline-minutes N]
       [--run-log FILE]

Reads use the cold-read agy sandbox: the filesystem, including log-store
paths, is readable except for credential paths. No --readable-root is
needed. As in that sandbox, agy's own login remains readable; Linux masks
credential files present at launch under home and the launcher's checkout,
not files created later or found elsewhere.

read-only lets agy write REPORT and nothing else, not even its own state
under ~/.gemini, so agy logs failed cache writes. workspace-write also lets
it write CHECKOUT and each --writable-root folder. The report file is bound
individually on Linux, so replacing it by rename is not supported. Existing
report content is removed before the task starts. Files in writable folders
may be overwritten by the task and are not rolled back on failure.

--network enables network access for the whole agy process, including its
model connection; without it even Gemini's API is unreachable. No proxy
separates model traffic from tool traffic. This launcher does not provision
logins, recover reports from chat, retry models, or verify report content.

agy runs on its own Google login, never on a Gemini API key: the launcher
removes GEMINI_API_KEY from agy's environment, because a key is billed per
call. It also removes GH_TOKEN and GITHUB_TOKEN, and leaves GH_ENTERPRISE_TOKEN
and GITHUB_ENTERPRISE_TOKEN in place; how gh behaves inside the macOS sandbox is
said beside CREDENTIAL_DIRECTORIES in nn-systems/cold-read/cold_read_cell__common.py.
When agy has no login, its "Authentication required." message is in
the log.

Runs `agy models` inside the same sandbox before starting the task, refusing
unknown names with the known names. The default is gemini-4-neon-high.
Gives agy the task on stdin, as the one stream-json line that the
cold-read agy cell sends, because Linux refuses any one argument of
131,072 bytes or more; agy's output is then stream-json events. Logs both output
streams to REPORT.run.log, or to
--run-log; an existing log at that path is overwritten. The
deadline covers model discovery and task execution after sandbox setup;
the Codex launcher's process-group cleanup stops agy and its children.
A deadline longer than the selector's millisecond timeout can hold, about
24 days, is not handled: writing the prompt to agy's stdin then raises
OverflowError.

On ned-box, before its first agy starts, the run takes one of the agy run slots
of nn-systems/general-tools/agy_runs_at_most_twelve_at_once_on_ned_box_slot_take_and_release__common.py,
waiting while all are taken, and keeps it to its end. The deadline starts after
the wait.

Exits 0 with `report: PATH` for a nonblank report, 2 for invalid arguments,
64 for a task longer than agy reads whole, the limit
nn-systems/cold-read/cold-read-agy-cell.py names, before agy is run,
and 1 with a diagnostic for file errors, unavailable sandbox, agy startup
or model-list failures, unknown models, timeout, nonzero exit or no report.
Requires bwrap on Linux or sandbox-exec on macOS; never runs unsandboxed.
"""

import argparse
import importlib.util
import math
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ROOT = pathlib.Path(__file__).resolve().parent.parent
agy_cell = _load("cold_read_agy_cell", ROOT / "nn-systems/cold-read/cold-read-agy-cell.py")
codex_task = _load("run_codex_task_from_brief", ROOT / "scripts/run-codex-task-from-brief.py")
git_environment = _load("git_redirecting_environment_variables_removal__common",
                        ROOT / "nn-systems/general-tools/git_redirecting_environment_variables_removal__common.py")
PROGRAM = "run-gemini-task-from-brief"


def codex_task_instead_text_for_checkout(checkout: pathlib.Path) -> str:
    """Return what an oversize brief's refusal says to run instead: the Codex launcher, with
    --outside-git-checkout when git says -C is not a git checkout.

    Run only for a refusal. git runs without the variables that would point it at another repository,
    so it judges -C itself; when git cannot tell, the text says so rather than guess."""
    text = ("run scripts/run-codex-task-from-brief.py with the same -C, --brief and -o, giving it a "
            "codex model with -m in place of any Gemini one")
    try:
        probe = subprocess.run(["git", "-C", str(checkout), "rev-parse", "--is-inside-work-tree"],
                               capture_output=True, text=True, check=False,
                               env=git_environment.environment_without_git_redirecting_variables())
    except OSError as error:
        return text + f", and --outside-git-checkout if -C is not a git checkout (git could not be run to tell: {error})."
    if probe.returncode == 0 and probe.stdout.strip() == "true":
        return text + "."
    if "not a git repository" in probe.stderr:
        return text + ", and --outside-git-checkout, because -C is not a git checkout."
    return (text + ", and --outside-git-checkout if -C is not a git checkout (git could not tell: "
            + (probe.stderr.strip() or probe.stdout.strip() or f"exit {probe.returncode}") + ").")


def _parser():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-C", dest="checkout", required=True)
    parser.add_argument("--brief", required=True)
    parser.add_argument("-o", dest="report", required=True)
    parser.add_argument("--sandbox", choices=("read-only", "workspace-write"), default="read-only")
    parser.add_argument("-m", dest="model", default="gemini-4-neon-high")
    parser.add_argument("--effort")
    parser.add_argument("--writable-root", action="append", default=[])
    parser.add_argument("--network", action="store_true")
    parser.add_argument("--deadline-minutes", type=codex_task.deadline_minutes_argparse_type_refuse_nonpositive_or_nonfinite, default=60)
    parser.add_argument("--run-log")
    return parser


def _run(command, checkout, log, deadline, environment, pass_fds, stdin_text=None):
    process = subprocess.Popen(command, cwd=checkout, env=environment,
                               stdin=subprocess.DEVNULL if stdin_text is None else subprocess.PIPE,
                               stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
                               text=True, pass_fds=pass_fds)
    try:
        process.communicate(stdin_text, timeout=max(0, deadline - time.monotonic()))
        code = process.returncode
    except subprocess.TimeoutExpired:
        codex_task.stop_process_group(process)
        raise RuntimeError("deadline passed; agy and its children were stopped") from None
    if code != 0:
        raise RuntimeError(f"agy exited {code}")


def main(argv=None):
    parser = _parser()
    args = parser.parse_args(argv)
    if args.writable_root and args.sandbox != "workspace-write":
        parser.error("--writable-root requires --sandbox workspace-write")
    checkout = pathlib.Path(args.checkout).resolve()
    brief = pathlib.Path(args.brief).resolve()
    report = pathlib.Path(args.report).resolve()
    log_path = (pathlib.Path(args.run_log).resolve() if args.run_log
                else report.with_name(report.name + ".run.log"))
    roots = [pathlib.Path(root).resolve() for root in args.writable_root]
    if not checkout.is_dir() or any(not root.is_dir() for root in roots):
        parser.error("-C and every --writable-root must name existing directories")
    if len({brief, report, log_path}) != 3:
        parser.error("--brief, -o and --run-log must name different files")
    sandbox = agy_cell.credential_sandbox_program()
    stage = "preparing the sandbox"
    slot = agy_cell.agy_run_slot.AgyRunSlotOnNedBox(PROGRAM)
    try:
        if sandbox is None or shutil.which(sandbox) is None:
            raise RuntimeError(f"required sandbox {sandbox or 'bwrap (Linux) or sandbox-exec (macOS)'} is unavailable")
        stage = f"reading the brief {brief}"
        prompt = brief.read_text(encoding="utf-8")
        if not prompt.strip():
            raise RuntimeError("the brief is empty")
        task = prompt + f"\n\nWrite the task's report to this exact file: {report}\n"
        try:
            agy_cell.agy_prompt_over_user_message_limit_refusal_check(
                task, prompt_source=f"the --brief file {brief} and one line naming the report",
                instead_text_build=lambda: codex_task_instead_text_for_checkout(checkout))
        except agy_cell.AgyPromptOverUserMessageLimitRefusal as refusal:
            print("\n".join(f"{PROGRAM}: {line}" for line in str(refusal).splitlines()), file=sys.stderr)
            return refusal.exit_code
        prompt_arguments, stdin_text = (
            agy_cell.agy_command_arguments_and_stream_json_stdin_line_build_for_already_length_checked_prompt(task))
        stage = "taking an agy run slot"
        slot.take()
        stage = "preparing the sandbox"
        environment = agy_cell.agy_environment_copy_without_gemini_api_key_or_github_token(os.environ)
        writable_folders = [checkout, *roots] if args.sandbox == "workspace-write" else []
        prefix = agy_cell.credential_sandbox_prefix(
            writable_paths=[(report, False), *((folder, True) for folder in writable_folders)],
            network=args.network)
        stage = f"preparing report {report} and log {log_path}"
        report.parent.mkdir(parents=True, exist_ok=True)
        report.unlink(missing_ok=True)
        # bwrap needs an existing file to bind without granting its parent directory.
        report.touch()
        with log_path.open("w+", encoding="utf-8") as log:
            deadline = time.monotonic() + args.deadline_minutes * 60
            stage = "listing models with agy models"
            _run([*prefix, "agy", "models"], checkout, log, deadline, environment, slot.pass_fds)
            log.seek(0)
            listing = re.sub(r"\x1b\[[0-9;]*m", "", log.read())
            # IDs in agy's human-readable listing are whitespace-delimited hyphenated words.
            known = sorted(set(re.findall(r"(?<![\w.-])[a-z][a-z0-9]*(?:[-.][a-z0-9]+)+(?![\w.-])", listing)))
            if args.model not in known:
                raise RuntimeError(f"unknown model {args.model!r}; known names: {', '.join(known) or '(none listed)'}")
            command = [*prefix, "agy", "--add-dir", str(checkout),
                       "--dangerously-skip-permissions", "--model", args.model,
                       "--print-timeout", f"{math.ceil(args.deadline_minutes * 60)}s"]
            for root in roots:
                command += ["--add-dir", str(root)]
            if args.effort:
                command += ["--effort", args.effort]
            command += prompt_arguments
            stage = "running the task"
            print(f"{PROGRAM}: running Gemini in {checkout}; log {log_path}", file=sys.stderr)
            _run(command, checkout, log, deadline, environment, slot.pass_fds, stdin_text)
        stage = f"reading report {report}"
        if not report.is_file() or not report.read_text(encoding="utf-8").strip():
            raise RuntimeError(f"agy exited 0 but wrote no report at {report}")
    except (OSError, UnicodeError, RuntimeError) as error:
        print(f"{PROGRAM}: failed while {stage}: {error}; output: {log_path}", file=sys.stderr)
        return 1
    finally:
        slot.release()
    print(f"report: {report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
