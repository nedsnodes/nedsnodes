#!/usr/bin/env python3
"""Did the agent-arbitrator settle every point of this conflict (arbitrate), or is the user's ruling recorded (user-ruling)?

Usage, on ned-box, from the top of a checkout of this repository:
  python3 nn-systems/skills/arbitrate/arbitrate-agent-conflict-try-start-and-user-ruling-record.py \\
      arbitrate --conflict <conflict id> --package <package file>
  python3 nn-systems/skills/arbitrate/arbitrate-agent-conflict-try-start-and-user-ruling-record.py \\
      user-ruling --conflict <conflict id> --point <point id> --chosen-answer <chosen answer> --words <the user's words>

arbitrate reads the package file, whose form is
arbitrate-agent-conflict-points-and-both-sides-answers-package-schema.json beside this
program, and gives every point that has no verdict yet, in one batch, to one fresh-agent, the
agent-arbitrator. One run of it is a try. The try runs on the first model family of
AGENT_ARBITRATOR_MODEL_FAMILIES_IN_PREFERENCE_ORDER that neither side ran on, with the family's current model id from
arbitrate-model-family-to-current-model-id.json. The agent-arbitrator can only read, and
answers as arbitrate-agent-arbitrator-verdict-schema.json says, one verdict for each point:
side-a or side-b settles it; side-c, the agent-arbitrator's own answer, and needs-the-user
send it to the user, with the fields the schema requires for that verdict.

A conflict gets TRIES_PER_CONFLICT tries; the next one is refused. A point that has a
verdict goes to the user instead of into a later try, until user-ruling records his ruling
on it: side a, side b, side c or an answer of his own. An attempt that fails is recorded
and spends no try. Each try, verdict, failed attempt and ruling is one line of
<records directory>/<conflict id>.jsonl, by default in the log-store's
arbitrate-agent-conflict-records directory.

Prints one JSON object on stdout, whose `state` is one of:
  settled                exit 0: every point's verdict is side-a or side-b.
  to-the-user            exit 1: at least one point goes to the user.
  arbitrator-failed      exit 2: no verdict, because the call or the package was wrong, or
                         the agent-arbitrator could not be started, failed or timed out, or
                         its answer does not fit its schema. `cause` says which.
  user-ruling-on-conflict-point-record-succeeded   exit 0: the ruling is recorded.
  user-ruling-on-conflict-point-record-failed      exit 2: it is not; `cause` says why.
`next` says what the calling agent does. Progress and causes go to stderr. A try can take up
to AGENT_ARBITRATOR_RUN_TIMEOUT_MINUTES, so run it as a background task.

Does not handle: counting the rounds of disagreement before the first try; two calls for
one conflict at the same time, which could both start a try; a calling agent that gives a
conflict or a point a new id, which starts its count again; a machine without the
log-store, where it fails and says so; child processes of a Claude agent-arbitrator killed
at the time limit, which may outlive it.
"""

import argparse
import datetime
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

PROGRAM = "arbitrate-agent-conflict-try-start-and-user-ruling-record"
PROGRAM_FILE = Path(__file__).resolve()
SKILL_DIRECTORY = PROGRAM_FILE.parent
REPOSITORY_ROOT = PROGRAM_FILE.parents[3]


def _load(module_name, relative_path):
    specification = importlib.util.spec_from_file_location(module_name, REPOSITORY_ROOT / relative_path)
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


ned_box_home_path_constants = _load(
    "ned_box_home_directory_and_its_mac_mount_point_path_constants_common",
    "nn-systems/general-tools/ned-box-home-directory-and-its-mac-mount-point-path-constants-common.py")
cold_read_claude_cell = _load("cold_read_claude_cell", "nn-systems/cold-read/cold-read-claude-cell.py")
command_line_prefix = _load(
    "claude_code_headless_run_command_line_prefix_with_no_connectors_and_explicit_permission_mode_common",
    "nn-systems/general-tools/claude-code-headless-run-command-line-prefix-with-no-connectors-and-explicit-permission-mode-common.py")
claude_reviewer = _load(
    "merge_lane_pull_request_claude_reviewer_headless_run_and_review_post",
    "scripts/merge-lane-pull-request-claude-reviewer-headless-run-and-review-post.py")

LOG_STORE_DIRECTORY = Path(ned_box_home_path_constants.NED_BOX_HOME) / "nedsnodes-logs"
RECORDS_DIRECTORY_NAME = "arbitrate-agent-conflict-records"
PACKAGE_SCHEMA_FILE = SKILL_DIRECTORY / "arbitrate-agent-conflict-points-and-both-sides-answers-package-schema.json"
VERDICT_SCHEMA_FILE = SKILL_DIRECTORY / "arbitrate-agent-arbitrator-verdict-schema.json"
AGENT_ARBITRATOR_PROMPT_FILE_PATH = SKILL_DIRECTORY / "arbitrate-agent-arbitrator-verdict-per-conflict-point-prompt.md"
ARBITRATE_MODEL_FAMILY_TO_CURRENT_MODEL_ID_JSON_FILE_PATH = SKILL_DIRECTORY / "arbitrate-model-family-to-current-model-id.json"
RUN_CODEX_TASK_FROM_BRIEF_PROGRAM_PATH = REPOSITORY_ROOT / "scripts" / "run-codex-task-from-brief.py"

AGENT_ARBITRATOR_MODEL_FAMILIES_IN_PREFERENCE_ORDER = ("astra", "opus", "fable")
MODEL_FAMILY_TO_EFFORT = {"astra": "xhigh", "opus": "max", "fable": "high"}
MODEL_FAMILY_RUN_BY_CODEX = "astra"
TRIES_PER_CONFLICT = 2
AGENT_ARBITRATOR_RUN_TIMEOUT_MINUTES = 120
CLAUDE_TOOLS = "Read,Grep,Glob"
ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
QUOTED_OUTPUT_CHARACTERS = 4000

SIDE_VERDICTS = ("side-a", "side-b")
VERDICT_SIDE_C = "side-c"
ARBITRATE_USER_RULING_CHOSEN_ANSWER_VALUES = (*SIDE_VERDICTS, VERDICT_SIDE_C, "own-answer")
STATE_SETTLED, STATE_TO_THE_USER, STATE_FAILED = "settled", "to-the-user", "arbitrator-failed"
STATE_RULING_RECORDED, STATE_RULING_FAILED = "user-ruling-on-conflict-point-record-succeeded", "user-ruling-on-conflict-point-record-failed"
EXIT_CODE_BY_STATE = {STATE_SETTLED: 0, STATE_TO_THE_USER: 1, STATE_FAILED: 2,
                      STATE_RULING_RECORDED: 0, STATE_RULING_FAILED: 2}
ARBITRATE_CONFLICT_POINT_ESCALATED_TO_USER_REASON_AGENT_ARBITRATOR_ANSWERED_NEEDS_THE_USER = "the agent-arbitrator answered needs-the-user"
ARBITRATE_CONFLICT_POINT_ESCALATED_TO_USER_REASON_AGENT_ARBITRATOR_ANSWERED_SIDE_C = (
    "the agent-arbitrator proposed an answer of its own, side-c, which only the user may choose")
ARBITRATE_CONFLICT_POINT_ESCALATED_TO_USER_REASON_DISPUTED_AGAIN_AFTER_VERDICT = "the point already has a verdict, and was disputed again"
ARBITRATE_CONFLICT_POINT_ESCALATED_TO_USER_REASON_CONFLICT_TRIES_SPENT = f"the conflict has had its {TRIES_PER_CONFLICT} tries"
ARBITRATE_CONFLICT_POINT_ESCALATED_TO_USER_REASON_NO_MODEL_FAMILY_LEFT_FOR_AGENT_ARBITRATOR = "the sides ran on every model family an agent-arbitrator may run on"

NEXT_SETTLED = ("Act on each point's verdict: side-a means side a's answer holds, side-b means side b's. "
                "Do not ask the user about these points.")
NEXT_TO_THE_USER = (
    "For each point whose outcome is settled, act on its verdict: side-a means side a's answer holds, side-b means "
    "side b's.\n"
    "Put each point whose outcome is to-the-user in your approval-walk, with /walk-me-through: its question, both "
    "answers, its verdict, evidence and every other field its verdict has when it has them, its reason, and your "
    "recommendation. The user picks side a, side b, side c when the verdict is side-c, or an answer of his own.\n"
    "When the user rules on a point, record his ruling, with --chosen-answer one of {choices}, then act on it: {command}\n"
    "If you are a subagent, give the points whose outcome is to-the-user to the agent that dispatched you instead of the "
    "user.")
ARBITRATE_INSTRUCTION_TEXT_TO_AGENT_CORRECT_WRONG_PROGRAM_CALL_AND_RUN_AGAIN = "Nothing was started or recorded. Correct what `cause` names and run the same command again."
ARBITRATE_INSTRUCTION_TEXT_TO_AGENT_RUN_AGAIN_AFTER_FIRST_AGENT_ARBITRATOR_FAILURE_IN_A_ROW = (
    "No try was spent, and the failure is recorded.\n"
    "If `cause` says that `claude` or Codex is logged out, or that a usage limit is reached: tell the user so, and run "
    "the same command again once that is fixed.\n"
    "If `cause` says anything else: run the same command again now.\n"
    "If you are a subagent, tell the agent that dispatched you instead of the user.")
ARBITRATE_INSTRUCTION_TEXT_TO_AGENT_TELL_USER_AFTER_AGENT_ARBITRATOR_FAILED_AGAIN_IN_A_ROW = (
    "No try was spent. The agent-arbitrator has failed {count} times in a row on this conflict, so do not run the "
    "command again yourself: tell the user which points wait and what `cause` and `earlier_causes` say, and wait for "
    "him.\n"
    "If you are a subagent, tell the agent that dispatched you instead of the user.")
ARBITRATE_INSTRUCTION_TEXT_TO_AGENT_TELL_USER_OF_UNHANDLED_PROGRAM_FAILURE = (
    "This program failed in a way it does not handle; the traceback is on its stderr. Do not run it again: tell the "
    "user what `cause` says, and wait for him.\n"
    "If you are a subagent, tell the agent that dispatched you instead of the user.")
NEXT_RULING_RECORDED = "Act on the user's ruling."
ARBITRATE_INSTRUCTION_TEXT_TO_AGENT_TELL_USER_HIS_USER_RULING_RECORD_FAILED_TWICE = (
    "The program tried twice to record the ruling, and both failed. Do not run it again: act on the user's ruling, and "
    "tell him that it could not be recorded, so this conflict's next try may not count it, and what `cause` says.\n"
    "If you are a subagent, tell the agent that dispatched you instead of the user.")


class WrongCall(Exception):
    """The call, the package or one of this program's files is wrong; nothing was started or recorded."""


class ArbitratorFailure(Exception):
    """The agent-arbitrator could not be started, or gave no usable verdict."""

    earlier_causes = ()


class ArbitrateUserRulingOnConflictPointRecordFailed(Exception):
    """Both attempts to write the user's ruling failed."""


class RaisingArgumentParser(argparse.ArgumentParser):
    """Argparse exits by itself on a wrong call, and the JSON object would not be printed."""

    def error(self, message):
        raise WrongCall(f"{message}\n{self.format_usage().strip()}")


def utc_now_text():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_json_file(path, what):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise WrongCall(f"could not read {what} {path}: {error}") from error


def check_id(value, what):
    if not ID_PATTERN.fullmatch(value):
        raise WrongCall(f"{what} {value!r} must start with a letter or digit and hold only letters, digits, '.', '_' and '-'")


def read_package(path):
    package = read_json_file(path, "the package file")
    problems = claude_reviewer.answer_problems(
        package, read_json_file(PACKAGE_SCHEMA_FILE, "the package schema"), "the package")
    if problems:
        raise WrongCall(f"the package file {path} does not fit {PACKAGE_SCHEMA_FILE}: {'; '.join(problems)}")
    for side in ("side_a", "side_b"):
        if not package[side]["model_families"]:
            raise WrongCall(f"the package names no model family for {side}, so the agent-arbitrator's cannot be chosen")
        # Joining an absolute path to the repository root gives the absolute path.
        package[side]["files"] = [str(REPOSITORY_ROOT / name) for name in package[side]["files"]]
        missing = [name for name in package[side]["files"] if not Path(name).exists()]
        if missing:
            raise WrongCall(f"{side} names files that are not there: {', '.join(missing)}")
    ids = [point["id"] for point in package["points"]]
    if not ids:
        raise WrongCall("the package names no point")
    for point_id in ids:
        check_id(point_id, "the point id")
    repeated = sorted({point_id for point_id in ids if ids.count(point_id) > 1})
    if repeated:
        raise WrongCall(f"the package names these point ids more than once: {', '.join(repeated)}")
    return package


def record_path(records_directory, conflict):
    check_id(conflict, "the conflict id")
    if records_directory is None:
        if not LOG_STORE_DIRECTORY.is_dir():
            raise WrongCall(f"the log-store {LOG_STORE_DIRECTORY} is not on this machine, so the conflict's record "
                            "cannot be read; run this on ned-box")
        records_directory = LOG_STORE_DIRECTORY / RECORDS_DIRECTORY_NAME
    return Path(records_directory) / f"{conflict}.jsonl"


def read_record(path):
    if not path.exists():
        return []
    try:
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    except (OSError, ValueError) as error:
        raise WrongCall(f"could not read the conflict's record {path}: {error}") from error


def arbitrate_skill_conflict_jsonl_record_file_append_entries(path, entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    time = utc_now_text()
    text = "".join(json.dumps({"time": time, **entry}) + "\n" for entry in entries)
    # One write, so that a try does not stand in the record without its verdicts.
    with path.open("a", encoding="utf-8") as record:
        record.write(text)


def arbitrate_agent_arbitrator_failed_attempt_causes_since_conflict_last_try_list(record):
    causes = []
    for entry in reversed(record):
        if entry["kind"] == "try":
            break
        if entry["kind"] == "failed-attempt":
            causes.append(entry["cause"])
    return causes[::-1]


def point_id_to_verdict_with_no_user_ruling_after_it(record):
    verdicts = {}
    for entry in record:
        if entry["kind"] == "verdict":
            verdicts[entry["point"]] = entry
        elif entry["kind"] == "user-ruling":
            verdicts.pop(entry["point"], None)
    return verdicts


def arbitrate_agent_arbitrator_model_family_choose_first_neither_side_ran_on(package):
    used = {*package["side_a"]["model_families"], *package["side_b"]["model_families"]}
    return next((family for family in AGENT_ARBITRATOR_MODEL_FAMILIES_IN_PREFERENCE_ORDER if family not in used), None)


def read_current_model_id_of_model_family_from_json_file(family):
    model_ids = read_json_file(ARBITRATE_MODEL_FAMILY_TO_CURRENT_MODEL_ID_JSON_FILE_PATH, "the model id file")
    model_id = model_ids.get(family) if isinstance(model_ids, dict) else None
    if not isinstance(model_id, str) or not model_id.strip():
        raise WrongCall(f"{ARBITRATE_MODEL_FAMILY_TO_CURRENT_MODEL_ID_JSON_FILE_PATH} has no line for the model family {family}; add the family's current model id")
    return model_id


def arbitrator_prompt(points_file):
    try:
        template = AGENT_ARBITRATOR_PROMPT_FILE_PATH.read_text(encoding="utf-8")
    except OSError as error:
        raise WrongCall(f"could not read the agent-arbitrator's prompt {AGENT_ARBITRATOR_PROMPT_FILE_PATH}: {error}") from error
    # str.replace, not str.format: the schema holds braces.
    return template.replace("{points_file}", str(points_file)).replace(
        "{verdict_schema}", VERDICT_SCHEMA_FILE.read_text(encoding="utf-8").strip())


def run_codex_arbitrator(model_id, effort, prompt, scratch):
    brief, report = scratch / "brief.md", scratch / "report.json"
    brief.write_text(prompt, encoding="utf-8")
    run = subprocess.run(
        [sys.executable, str(RUN_CODEX_TASK_FROM_BRIEF_PROGRAM_PATH), "-C", str(REPOSITORY_ROOT),
         "--brief", str(brief), "-o", str(report), "--sandbox", "read-only", "-m", model_id, "--effort", effort,
         "--deadline-minutes", str(AGENT_ARBITRATOR_RUN_TIMEOUT_MINUTES)],
        stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if run.returncode:
        run_log = report.with_name(report.name + ".run.log")
        log_text = run_log.read_text(encoding="utf-8", errors="replace").strip() if run_log.exists() else ""
        raise ArbitratorFailure(f"the Codex run exited {run.returncode}: {run.stderr.strip()}\n"
                                f"The end of its run log: {log_text[-QUOTED_OUTPUT_CHARACTERS:] or 'empty'}")
    return report.read_text(encoding="utf-8")


def run_claude_arbitrator(model_id, effort, prompt, scratch):
    command = [*command_line_prefix.claude_code_headless_run_command_line_prefix_build(
                   "dontAsk", caller_claude_code_session_settings=cold_read_claude_cell.SETTINGS),
               "--model", model_id, "--effort", effort, "--output-format", "json",
               "--json-schema", VERDICT_SCHEMA_FILE.read_text(encoding="utf-8"),
               "--add-dir", str(scratch), "--tools", CLAUDE_TOOLS, "--allowedTools", CLAUDE_TOOLS]
    try:
        # The prompt goes on stdin: variadic --allowedTools can swallow a trailing positional argument.
        run = subprocess.run(command, input=prompt, cwd=REPOSITORY_ROOT, capture_output=True, text=True,
                             timeout=AGENT_ARBITRATOR_RUN_TIMEOUT_MINUTES * 60)
    except subprocess.TimeoutExpired as error:
        raise ArbitratorFailure(f"claude was still running after {AGENT_ARBITRATOR_RUN_TIMEOUT_MINUTES} minutes and was "
                                "stopped") from error
    except OSError as error:
        raise ArbitratorFailure(f"could not start claude: {error}") from error
    output_quoted = (f"Its stdout: {run.stdout.strip()[-QUOTED_OUTPUT_CHARACTERS:] or 'empty'}\n"
                     f"Its stderr: {run.stderr.strip()[-QUOTED_OUTPUT_CHARACTERS:] or 'empty'}")
    if run.returncode:
        raise ArbitratorFailure(f"claude exited {run.returncode}.\n{output_quoted}")
    try:
        result = json.loads(run.stdout)
    except ValueError as error:
        raise ArbitratorFailure(f"claude's output is not JSON: {error}.\n{output_quoted}") from error
    if not isinstance(result, dict) or result.get("structured_output") is None:
        raise ArbitratorFailure(f"claude gave no structured answer.\n{output_quoted}")
    return json.dumps(result["structured_output"])


def verdict_point_schema():
    return read_json_file(VERDICT_SCHEMA_FILE, "the verdict schema")["properties"]["points"]["items"]


def verdict_to_fields_only_it_holds(point_schema):
    """Return {verdict: [field, ...]} from the if/then rules of the schema's point, which answer_problems does not read."""
    return {verdict: rule["then"]["required"]
            for rule in point_schema.get("allOf", []) for verdict in rule["if"]["properties"]["verdict"]["enum"]}


def verdict_field_problems(points, fields_by_verdict):
    problems = []
    for point in points:
        given = f"it gives the point {point['id']}, whose verdict is {point['verdict']},"
        problems += [f"{given} no {field}" for field in fields_by_verdict.get(point["verdict"], []) if field not in point]
        problems += [f"{given} {field}, which only a {verdict} verdict holds"
                     for verdict, fields in fields_by_verdict.items() if verdict != point["verdict"]
                     for field in fields if field in point]
    return problems


def verdicts_from_answer(answer_text, point_ids):
    """Return {point id: the point's verdict fields} for exactly point_ids, or raise ArbitratorFailure."""
    quoted = f"The answer: {answer_text.strip()[:QUOTED_OUTPUT_CHARACTERS]}"
    try:
        answer = json.loads(answer_text)
    except ValueError as error:
        raise ArbitratorFailure(f"the agent-arbitrator's answer is not JSON: {error}. {quoted}") from error
    problems = claude_reviewer.answer_problems(answer, read_json_file(VERDICT_SCHEMA_FILE, "the verdict schema"))
    if not problems:
        problems += verdict_field_problems(answer["points"], verdict_to_fields_only_it_holds(verdict_point_schema()))
        answered = [point["id"] for point in answer["points"]]
        problems += [f"it leaves out the point {point_id}" for point_id in point_ids if point_id not in answered]
        problems += [f"it names {point_id}, a point it was not given" for point_id in answered if point_id not in point_ids]
        problems += [f"it gives the point {point_id} more than one verdict"
                     for point_id in sorted({point_id for point_id in answered if answered.count(point_id) > 1})]
    if problems:
        raise ArbitratorFailure(f"the agent-arbitrator's answer does not fit: {'; '.join(problems)}. {quoted}")
    return {point["id"]: {key: value for key, value in point.items() if key != "id"} for point in answer["points"]}


def verdicts_from_one_try(package, points, family, model_id):
    with tempfile.TemporaryDirectory(prefix="arbitrate-") as directory:
        scratch = Path(directory)
        points_file = scratch / "points.json"
        points_file.write_text(json.dumps({
            "work": package["work"], "side_a_files": package["side_a"]["files"],
            "side_b_files": package["side_b"]["files"], "points": points}, indent=2), encoding="utf-8")
        prompt = arbitrator_prompt(points_file)
        run = run_codex_arbitrator if family == MODEL_FAMILY_RUN_BY_CODEX else run_claude_arbitrator
        print(f"{PROGRAM}: the agent-arbitrator runs on {model_id}, on {len(points)} point(s)", file=sys.stderr, flush=True)
        return verdicts_from_answer(run(model_id, MODEL_FAMILY_TO_EFFORT[family], prompt, scratch),
                                    [point["id"] for point in points])


def reported_point(point, outcome, verdict_fields, verdict=None, reason=None):
    """verdict is a verdict as verdicts_from_answer gives it, or its record line."""
    return {**point, "outcome": outcome, "verdict": None, "evidence": None,
            **{field: value for field, value in (verdict or {}).items() if field in verdict_fields}, "reason": reason}


def user_ruling_command(arguments):
    records = "" if arguments.records_directory is None else f" --records-directory {arguments.records_directory}"
    return (f"python3 {PROGRAM_FILE.relative_to(REPOSITORY_ROOT)} user-ruling --conflict {arguments.conflict} "
            f"--point <point id> --chosen-answer <{'|'.join(ARBITRATE_USER_RULING_CHOSEN_ANSWER_VALUES)}> --words \"<his words>\"{records}")


def arbitrate(arguments):
    path = record_path(arguments.records_directory, arguments.conflict)
    package = read_package(arguments.package)
    verdict_fields = [field for field in verdict_point_schema()["properties"] if field != "id"]
    record = read_record(path)
    tries = sum(1 for entry in record if entry["kind"] == "try")
    earlier_verdicts = point_id_to_verdict_with_no_user_ruling_after_it(record)
    disputed_again = {point["id"] for point in package["points"]} & set(earlier_verdicts)
    open_points = [point for point in package["points"] if point["id"] not in disputed_again]
    verdicts, reason_not_tried, family, model_id = {}, None, None, None
    if tries >= TRIES_PER_CONFLICT:
        reason_not_tried = ARBITRATE_CONFLICT_POINT_ESCALATED_TO_USER_REASON_CONFLICT_TRIES_SPENT
    elif open_points:
        family = arbitrate_agent_arbitrator_model_family_choose_first_neither_side_ran_on(package)
        if family is None:
            reason_not_tried = ARBITRATE_CONFLICT_POINT_ESCALATED_TO_USER_REASON_NO_MODEL_FAMILY_LEFT_FOR_AGENT_ARBITRATOR
        else:
            model_id = read_current_model_id_of_model_family_from_json_file(family)
            open_point_ids = [point["id"] for point in open_points]
            try:
                verdicts = verdicts_from_one_try(package, open_points, family, model_id)
            except ArbitratorFailure as failure:
                arbitrate_skill_conflict_jsonl_record_file_append_entries(path, [{"kind": "failed-attempt", "model_family": family, "model_id": model_id,
                                         "points": open_point_ids, "cause": str(failure)}])
                failure.earlier_causes = arbitrate_agent_arbitrator_failed_attempt_causes_since_conflict_last_try_list(record)
                raise
            tries += 1
            arbitrate_skill_conflict_jsonl_record_file_append_entries(path, [
                {"kind": "try", "try": tries, "model_family": family, "model_id": model_id,
                 "effort": MODEL_FAMILY_TO_EFFORT[family], "work": package["work"], "points": open_point_ids},
                *({"kind": "verdict", "try": tries, "point": point["id"], "question": point["question"],
                   "side_a_answer": point["side_a_answer"], "side_b_answer": point["side_b_answer"],
                   **verdicts[point["id"]]} for point in open_points)])
    points = []
    for point in package["points"]:
        if point["id"] in disputed_again:
            points.append(reported_point(point, STATE_TO_THE_USER, verdict_fields, earlier_verdicts[point["id"]], ARBITRATE_CONFLICT_POINT_ESCALATED_TO_USER_REASON_DISPUTED_AGAIN_AFTER_VERDICT))
        elif reason_not_tried:
            points.append(reported_point(point, STATE_TO_THE_USER, verdict_fields, reason=reason_not_tried))
        elif verdicts[point["id"]]["verdict"] in SIDE_VERDICTS:
            points.append(reported_point(point, STATE_SETTLED, verdict_fields, verdicts[point["id"]]))
        elif verdicts[point["id"]]["verdict"] == VERDICT_SIDE_C:
            points.append(reported_point(point, STATE_TO_THE_USER, verdict_fields, verdicts[point["id"]], ARBITRATE_CONFLICT_POINT_ESCALATED_TO_USER_REASON_AGENT_ARBITRATOR_ANSWERED_SIDE_C))
        else:
            points.append(reported_point(point, STATE_TO_THE_USER, verdict_fields, verdicts[point["id"]], ARBITRATE_CONFLICT_POINT_ESCALATED_TO_USER_REASON_AGENT_ARBITRATOR_ANSWERED_NEEDS_THE_USER))
    settled = all(point["outcome"] == STATE_SETTLED for point in points)
    return {"state": STATE_SETTLED if settled else STATE_TO_THE_USER, "conflict": arguments.conflict,
            "tries_spent": tries, "model_family": family, "model_id": model_id, "points": points, "record": str(path),
            "next": NEXT_SETTLED if settled else NEXT_TO_THE_USER.format(
                choices=", ".join(ARBITRATE_USER_RULING_CHOSEN_ANSWER_VALUES), command=user_ruling_command(arguments))}


def record_user_ruling(arguments):
    path = record_path(arguments.records_directory, arguments.conflict)
    check_id(arguments.point, "the point id")
    if not arguments.words.strip():
        raise WrongCall("--words is empty; give the user's words")
    open_verdict = point_id_to_verdict_with_no_user_ruling_after_it(read_record(path)).get(arguments.point)
    if arguments.chosen_answer == VERDICT_SIDE_C and (open_verdict or {}).get("verdict") != VERDICT_SIDE_C:
        raise WrongCall(f"--chosen-answer {VERDICT_SIDE_C} needs a {VERDICT_SIDE_C} verdict on the point {arguments.point} with no "
                        f"ruling after it, and its verdict is {open_verdict and open_verdict['verdict']}")
    entry = {"kind": "user-ruling", "point": arguments.point, "chosen_answer": arguments.chosen_answer, "words": arguments.words}
    try:
        arbitrate_skill_conflict_jsonl_record_file_append_entries(path, [entry])
    except OSError:
        # A write that failed may have left the line, and a ruling recorded twice reads as one.
        try:
            arbitrate_skill_conflict_jsonl_record_file_append_entries(path, [entry])
        except OSError as error:
            raise ArbitrateUserRulingOnConflictPointRecordFailed(f"could not write the ruling to {path}: {error}") from error
    return {"state": STATE_RULING_RECORDED, "conflict": arguments.conflict, "point": arguments.point,
            "chosen_answer": arguments.chosen_answer, "point_had_a_verdict": open_verdict is not None, "record": str(path), "next": NEXT_RULING_RECORDED}


def build_argument_parser():
    parser = RaisingArgumentParser(prog=PROGRAM, description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    subcommands = parser.add_subparsers(dest="subcommand", required=True)
    for name, run, question in (
            ("arbitrate", arbitrate, "Did the agent-arbitrator settle every point of this conflict?"),
            ("user-ruling", record_user_ruling, "Is the user's ruling recorded?")):
        subcommand = subcommands.add_parser(name, help=question, description=question)
        subcommand.set_defaults(run=run)
        subcommand.add_argument("--conflict", required=True, help="the conflict's id, the same in every call on it")
        subcommand.add_argument("--records-directory", help="keep the conflict's record here instead of in the log-store")
        if name == "arbitrate":
            subcommand.add_argument("--package", required=True, help="the package file")
        else:
            subcommand.add_argument("--point", required=True, help="the point's id")
            subcommand.add_argument("--chosen-answer", required=True, choices=ARBITRATE_USER_RULING_CHOSEN_ANSWER_VALUES,
                                    help="the answer the user picked; own-answer is one of his own, in --words")
            subcommand.add_argument("--words", required=True, help="the user's words")
    return parser


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    is_ruling = argv[:1] == ["user-ruling"]
    failed_state = STATE_RULING_FAILED if is_ruling else STATE_FAILED
    try:
        arguments = build_argument_parser().parse_args(argv)
        result = arguments.run(arguments)
    except WrongCall as failure:
        result = {"state": failed_state, "cause": str(failure), "next": ARBITRATE_INSTRUCTION_TEXT_TO_AGENT_CORRECT_WRONG_PROGRAM_CALL_AND_RUN_AGAIN}
    except ArbitratorFailure as failure:
        earlier = list(failure.earlier_causes)
        result = {"state": failed_state, "cause": str(failure), "earlier_causes": earlier,
                  "next": ARBITRATE_INSTRUCTION_TEXT_TO_AGENT_TELL_USER_AFTER_AGENT_ARBITRATOR_FAILED_AGAIN_IN_A_ROW.format(count=len(earlier) + 1) if earlier else ARBITRATE_INSTRUCTION_TEXT_TO_AGENT_RUN_AGAIN_AFTER_FIRST_AGENT_ARBITRATOR_FAILURE_IN_A_ROW}
    except ArbitrateUserRulingOnConflictPointRecordFailed as failure:
        result = {"state": failed_state, "cause": str(failure), "next": ARBITRATE_INSTRUCTION_TEXT_TO_AGENT_TELL_USER_HIS_USER_RULING_RECORD_FAILED_TWICE}
    except Exception as failure:
        traceback.print_exc()
        result = {"state": failed_state, "cause": f"{type(failure).__name__}: {failure}", "next": ARBITRATE_INSTRUCTION_TEXT_TO_AGENT_TELL_USER_OF_UNHANDLED_PROGRAM_FAILURE}
    if "cause" in result:
        print(f"{PROGRAM}: {result['cause']}", file=sys.stderr)
    print(json.dumps(result, indent=2))
    return EXIT_CODE_BY_STATE[result["state"]]


if __name__ == "__main__":
    sys.exit(main())
