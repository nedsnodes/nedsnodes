#!/usr/bin/env python3
"""Tests for nn-systems/skills/arbitrate/arbitrate-agent-conflict-try-start-and-user-ruling-record.py.

Stand-in `claude` and `codex` programs, first on PATH, log how they were started and give
the case's answer; the real scripts/run-codex-task-from-brief.py runs between this program
and the stand-in `codex`. Records go to a temporary directory. The agent-arbitrator's prompt
is a short stand-in. No case runs a model or touches the log-store.

Run: python3 nn-systems/skills/arbitrate/tests/arbitrate-agent-conflict-try-start-and-user-ruling-record-test.py
Prints one line per case and exits non-zero if any case fails.
"""

import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
PROGRAM = Path(__file__).resolve().parents[1] / "arbitrate-agent-conflict-try-start-and-user-ruling-record.py"
REPOSITORY_ROOT = PROGRAM.parents[3]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


arbitrate = load("arbitrate_program", PROGRAM)
verdict_line = load(
    "nn_test_suite_verdict_line_print_and_exit_common",
    REPOSITORY_ROOT / "nn-systems/general-tools/nn-test-suite-verdict-line-print-and-exit-common.py")

CONTROL_VARIABLE = "ARBITRATE_TEST_CONTROL_DIRECTORY"
passed, failed = [], []
SIDE_C_FIELDS = ("side_c_agent_arbitrator_own_answer", "side_c_better_than_side_a_answer_because",
                 "side_c_better_than_side_b_answer_because", "side_c_answer_drawbacks")
NEEDS_THE_USER_FIELDS = ("needs_the_user_because_neither_answer_satisfies_or_sources_do_not_settle_point",
                         "no_side_c_answer_because")
FIELDS_BY_VERDICT = {"side-c": SIDE_C_FIELDS, "needs-the-user": NEEDS_THE_USER_FIELDS}

# The same stand-in under both names. Started as codex, it finds the prompt and the final-message path among its
# arguments; as claude, it reads the prompt from stdin and wraps the answer as --output-format json does.
# A verdict planned as a word gets the fields its verdict requires, each "<field> of <point id>"; one planned as an
# object is given as it stands.
STAND_IN = f"""#!{sys.executable}
import json, os, pathlib, re, sys, time
control = pathlib.Path(os.environ[{CONTROL_VARIABLE!r}])
plan = json.loads((control / "plan.json").read_text(encoding="utf-8"))
name = pathlib.Path(sys.argv[0]).name
prompt = sys.argv[-1] if name == "codex" else sys.stdin.read()
points_file = re.search(r"points: (\\S+)", prompt).group(1)
points = json.loads(pathlib.Path(points_file).read_text(encoding="utf-8"))
with (control / "calls.jsonl").open("a", encoding="utf-8") as log:
    log.write(json.dumps({{"name": name, "argv": sys.argv[1:], "prompt": prompt, "cwd": os.getcwd(),
                          "points": points}}) + "\\n")
time.sleep(plan.get("sleep_seconds", 0))
if "exit_code" in plan:
    print(plan["output"])
    sys.exit(plan["exit_code"])
if "raw" in plan:
    answer = plan["raw"]
else:
    def given(point_id, verdict):
        if isinstance(verdict, dict):
            return {{"id": point_id, **verdict}}
        return {{"id": point_id, "verdict": verdict, "evidence": "file.py:1 shows it",
                **{{field: f"{{field}} of {{point_id}}" for field in {FIELDS_BY_VERDICT!r}.get(verdict, ())}}}}
    answer = {{"points": [given(p["id"], plan["verdicts"][p["id"]])
                         for p in points["points"] if p["id"] in plan["verdicts"]] + plan.get("extra", [])}}
if name == "codex":
    final = answer if isinstance(answer, str) else json.dumps(answer)
    pathlib.Path(sys.argv[sys.argv.index("-o") + 1]).write_text(final, encoding="utf-8")
elif isinstance(answer, str):
    print(answer)
else:
    print(json.dumps({{"result": "", "structured_output": answer}}))
"""


def check(name, condition, detail=""):
    print(f"{'PASS' if condition else 'FAIL'}  {name}" + ("" if condition else f": {detail}"), flush=True)
    (passed if condition else failed).append(name)


class Fixture:
    def __init__(self, root):
        self.root, self.control, self.records = root, root / "control", root / "records"
        binaries = root / "bin"
        for directory in (self.control, binaries):
            directory.mkdir()
        for name in ("claude", "codex"):
            (binaries / name).write_text(STAND_IN, encoding="utf-8")
            (binaries / name).chmod(0o755)
        self.prompt = root / "prompt.md"
        self.prompt.write_text("points: {points_file}\nschema: {verdict_schema}\n", encoding="utf-8")
        arbitrate.AGENT_ARBITRATOR_PROMPT_FILE_PATH = self.prompt
        os.environ[CONTROL_VARIABLE] = str(self.control)
        os.environ["PATH"] = f"{binaries}{os.pathsep}{os.environ['PATH']}"
        self.plan(verdicts={})

    def plan(self, **plan):
        (self.control / "plan.json").write_text(json.dumps(plan), encoding="utf-8")

    def calls(self):
        log = self.control / "calls.jsonl"
        return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []

    def forget_calls(self):
        (self.control / "calls.jsonl").unlink(missing_ok=True)

    def record(self, conflict):
        path = self.records / f"{conflict}.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def package(self, *ids, a=("opus",), b=("opus",), **changes):
        package = {"work": "docs/example.md",
                   "side_a": {"model_families": list(a), "files": ["CLAUDE.md"]},
                   "side_b": {"model_families": list(b), "files": [str(self.prompt)]},
                   "points": [{"id": i, "question": f"question {i}", "side_a_answer": f"a of {i}",
                               "side_b_answer": f"b of {i}"} for i in ids], **changes}
        path = self.root / "package.json"
        path.write_text(json.dumps(package), encoding="utf-8")
        return str(path)

    def run(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = arbitrate.main(list(argv))
        self.stderr = err.getvalue()
        return code, json.loads(out.getvalue())

    def arbitrate(self, conflict, *ids, **package):
        return self.run("arbitrate", "--conflict", conflict, "--package", self.package(*ids, **package),
                        "--records-directory", str(self.records))

    def rule(self, conflict, point, words="take side a", chosen_answer="side-a"):
        return self.run("user-ruling", "--conflict", conflict, "--point", point, "--chosen-answer", chosen_answer, "--words", words,
                        "--records-directory", str(self.records))


def outcomes(result):
    return {point["id"]: point["outcome"] for point in result["points"]}


def settled_and_to_the_user_cases(fixture):
    fixture.plan(verdicts={"p1": "side-a", "p2": "side-b"})
    code, result = fixture.arbitrate("both-sided", "p1", "p2")
    check("every point with a side is settled, exit 0", (code, result["state"]) == (0, "settled"), result)
    check("a settled result gives each verdict and its evidence",
          [(p["verdict"], p["evidence"]) for p in result["points"]]
          == [("side-a", "file.py:1 shows it"), ("side-b", "file.py:1 shows it")], result)
    record = fixture.record("both-sided")
    check("the try and each verdict are one record line",
          [(e["kind"], e.get("point")) for e in record] == [("try", None), ("verdict", "p1"), ("verdict", "p2")], record)
    check("the try line names its model family, id and effort",
          (record[0]["model_family"], record[0]["model_id"], record[0]["effort"])
          == ("astra", arbitrate.read_current_model_id_of_model_family_from_json_file("astra"), "xhigh"), record[0])
    check("a verdict line holds both sides' answers",
          (record[1]["side_a_answer"], record[1]["side_b_answer"]) == ("a of p1", "b of p1"), record[1])
    call = fixture.calls()[-1]
    check("one agent gets every point and both sides' files",
          [p["id"] for p in call["points"]["points"]] == ["p1", "p2"]
          and call["points"]["side_a_files"] == [str(REPOSITORY_ROOT / "CLAUDE.md")]
          and call["points"]["side_b_files"] == [str(fixture.prompt)], call["points"])
    check("the prompt holds the verdict schema and the points file",
          "needs-the-user" in call["prompt"] and "{" "points_file}" not in call["prompt"], call["prompt"])

    fixture.plan(verdicts={"p1": "side-a", "p2": "needs-the-user"})
    code, result = fixture.arbitrate("one-to-the-user", "p1", "p2")
    check("a needs-the-user point makes to-the-user, exit 1", (code, result["state"]) == (1, "to-the-user"), result)
    check("in a mixed batch the point with a side stays settled",
          outcomes(result) == {"p1": "settled", "p2": "to-the-user"}, result)
    point = result["points"][1]
    check("a to-the-user point has both sides, the verdict and why",
          (point["side_a_answer"], point["side_b_answer"], point["verdict"], point["reason"])
          == ("a of p2", "b of p2", "needs-the-user", arbitrate.ARBITRATE_CONFLICT_POINT_ESCALATED_TO_USER_REASON_AGENT_ARBITRATOR_ANSWERED_NEEDS_THE_USER), point)
    check("a needs-the-user point shows why neither answer will do and why there is no side c",
          [point.get(field) for field in NEEDS_THE_USER_FIELDS] == [f"{field} of p2" for field in NEEDS_THE_USER_FIELDS],
          point)
    check("a needs-the-user point shows no side-c field", not any(field in point for field in SIDE_C_FIELDS), point)
    check("to-the-user prints the user-ruling command of this conflict",
          "user-ruling --conflict one-to-the-user" in result["next"], result["next"])
    command = next(line for line in result["next"].splitlines() if "user-ruling" in line)
    check("the printed command's program path is there",
          (REPOSITORY_ROOT / command.split("python3 ")[1].split()[0]).is_file(), command)


def side_c_cases(fixture):
    fixture.plan(verdicts={"p1": "side-a", "p2": "side-c"})
    code, result = fixture.arbitrate("side-c", "p1", "p2")
    check("a side-c point is not settled: to-the-user, exit 1",
          (code, result["state"], outcomes(result)) == (1, "to-the-user", {"p1": "settled", "p2": "to-the-user"}), result)
    point = result["points"][1]
    check("a side-c point has both sides' answers, its four fields and its reason",
          (point["side_a_answer"], point["side_b_answer"], point["verdict"], point["reason"])
          == ("a of p2", "b of p2", "side-c", arbitrate.ARBITRATE_CONFLICT_POINT_ESCALATED_TO_USER_REASON_AGENT_ARBITRATOR_ANSWERED_SIDE_C)
          and [point.get(field) for field in SIDE_C_FIELDS] == [f"{field} of p2" for field in SIDE_C_FIELDS], point)
    check("a settled point shows no side-c or needs-the-user field",
          not any(field in result["points"][0] for field in SIDE_C_FIELDS + NEEDS_THE_USER_FIELDS), result["points"][0])
    check("to-the-user names every answer the user may choose",
          all(value in result["next"] for value in ("side-a", "side-b", "side-c", "own-answer"))
          and "--chosen-answer" in result["next"], result["next"])
    line = fixture.record("side-c")[-1]
    check("a side-c verdict line holds its four fields",
          [line.get(field) for field in SIDE_C_FIELDS] == [f"{field} of p2" for field in SIDE_C_FIELDS], line)
    fixture.plan(verdicts={"p1": "side-c"})
    code, result = fixture.arbitrate("all-side-c", "p1")
    check("a batch of only side-c points is to-the-user, exit 1", (code, result["state"]) == (1, "to-the-user"), result)
    code, result = fixture.arbitrate("all-side-c", "p1")
    check("a side-c point disputed again keeps its four fields",
          result["points"][0]["reason"] == arbitrate.ARBITRATE_CONFLICT_POINT_ESCALATED_TO_USER_REASON_DISPUTED_AGAIN_AFTER_VERDICT
          and [result["points"][0].get(field) for field in SIDE_C_FIELDS] == [f"{field} of p1" for field in SIDE_C_FIELDS],
          result)

    code, result = fixture.rule("all-side-c", "p1", words="take the arbitrator's answer", chosen_answer="side-c")
    check("the user's choice of side c on a side-c point is recorded",
          (code, result["chosen_answer"], fixture.record("all-side-c")[-1]["chosen_answer"]) == (0, "side-c", "side-c"),
          result)
    code, result = fixture.rule("side-c", "p2", words="neither; use a lock file", chosen_answer="own-answer")
    check("the user's own answer is recorded with his words",
          (code, fixture.record("side-c")[-1]["chosen_answer"], fixture.record("side-c")[-1]["words"])
          == (0, "own-answer", "neither; use a lock file"), result)
    for conflict, point_id, name in (("side-c", "p1", "a side-a verdict"), ("side-c", "never-seen", "no verdict"),
                                     ("all-side-c", "p1", "a side-c verdict already ruled on")):
        before = fixture.record(conflict)
        code, result = fixture.rule(conflict, point_id, chosen_answer="side-c")
        check(f"choosing side c on a point with {name} is refused and records nothing",
              (code, result["state"], fixture.record(conflict)) == (2, "user-ruling-on-conflict-point-record-failed", before)
              and "side-c" in result["cause"], result)
    code, result = fixture.rule("side-c", "p1", chosen_answer="side-d")
    check("an unlisted chosen answer is refused", code == 2 and "side-d" in result["cause"], result)


def verdict_field_cases(fixture):
    def problem(point):
        try:
            arbitrate.verdicts_from_answer(json.dumps({"points": [{"id": "p1", "evidence": "e", **point}]}), ["p1"])
        except arbitrate.ArbitratorFailure as failure:
            return str(failure)
        return None

    for verdict, fields in FIELDS_BY_VERDICT.items():
        whole = {"verdict": verdict, **{field: "f" for field in fields}}
        check(f"a {verdict} verdict with every field fits", problem(whole) is None, problem(whole))
        for field in fields:
            cause = problem({key: value for key, value in whole.items() if key != field})
            check(f"a {verdict} verdict without {field} fails", cause and f"no {field}" in cause, cause)
            cause = problem({**whole, field: ""})
            check(f"a {verdict} verdict with an empty {field} fails", cause and "shorter than 1" in cause, cause)
            cause = problem({"verdict": "side-a", field: "f"})
            check(f"a side-a verdict with {field} fails", cause and f"only a {verdict} verdict holds" in cause, cause)


def tries_cases(fixture):
    fixture.plan(verdicts={"p1": "side-a", "p2": "side-b", "p3": "side-a"})
    fixture.arbitrate("counted", "p1")
    fixture.forget_calls()
    code, result = fixture.arbitrate("counted", "p1")
    check("a point disputed again goes to the user with no try",
          (code, outcomes(result), fixture.calls(), result["tries_spent"]) == (1, {"p1": "to-the-user"}, [], 1), result)
    check("a point disputed again keeps its earlier verdict and evidence",
          (result["points"][0]["verdict"], result["points"][0]["evidence"], result["points"][0]["reason"])
          == ("side-a", "file.py:1 shows it", arbitrate.ARBITRATE_CONFLICT_POINT_ESCALATED_TO_USER_REASON_DISPUTED_AGAIN_AFTER_VERDICT), result)
    code, result = fixture.arbitrate("counted", "p1", "p2")
    check("a second try takes only the new point",
          [p["id"] for p in fixture.calls()[-1]["points"]["points"]] == ["p2"]
          and outcomes(result) == {"p1": "to-the-user", "p2": "settled"} and code == 1, result)
    fixture.forget_calls()
    code, result = fixture.arbitrate("counted", "p3")
    check("a third try is refused and its points go to the user",
          (code, result["state"], fixture.calls(), result["points"][0]["reason"])
          == (1, "to-the-user", [], arbitrate.ARBITRATE_CONFLICT_POINT_ESCALATED_TO_USER_REASON_CONFLICT_TRIES_SPENT), result)
    check("a refused try is not recorded", sum(e["kind"] == "try" for e in fixture.record("counted")) == 2)
    code, result = fixture.arbitrate("another", "p3")
    check("tries are counted per conflict id", (code, result["tries_spent"]) == (0, 1), result)

    fixture.arbitrate("ruled", "p1")
    code, result = fixture.rule("ruled", "p1", words="B, with a change")
    check("user-ruling records the words, exit 0",
          (code, result["state"], result["point_had_a_verdict"], fixture.record("ruled")[-1]["kind"],
           fixture.record("ruled")[-1]["words"])
          == (0, "user-ruling-on-conflict-point-record-succeeded", True, "user-ruling", "B, with a change"), result)
    code, result = fixture.arbitrate("ruled", "p1")
    check("after the ruling the point takes part in the second try", (code, result["tries_spent"]) == (0, 2), result)
    code, result = fixture.arbitrate("ruled", "p1")
    check("a verdict given after the ruling counts again",
          result["points"][0]["reason"] == arbitrate.ARBITRATE_CONFLICT_POINT_ESCALATED_TO_USER_REASON_DISPUTED_AGAIN_AFTER_VERDICT, result)
    fixture.rule("ruled", "p1")
    code, result = fixture.arbitrate("ruled", "p1")
    check("a ruling does not give a conflict a third try",
          (code, result["points"][0]["reason"]) == (1, arbitrate.ARBITRATE_CONFLICT_POINT_ESCALATED_TO_USER_REASON_CONFLICT_TRIES_SPENT), result)
    code, result = fixture.rule("ruled", "never-seen")
    check("a ruling on a point with no verdict says so", (code, result["point_had_a_verdict"]) == (0, False), result)


def model_cases(fixture):
    fixture.plan(verdicts={"p1": "side-a"})
    for conflict, a, b, family, name, effort in (
            ("m1", ["opus"], ["fable"], "astra", "codex", "xhigh"),
            ("m2", ["other"], ["other"], "astra", "codex", "xhigh"),
            ("m3", ["opus"], ["astra"], "fable", "claude", "high"),
            ("m4", ["astra"], ["fable", "other"], "opus", "claude", "max")):
        fixture.forget_calls()
        code, result = fixture.arbitrate(conflict, "p1", a=a, b=b)
        call = fixture.calls()[-1]
        words = " ".join(call["argv"])
        check(f"sides on {a} and {b}: the try runs on {family} at {effort}",
              (code, result["model_family"], call["name"]) == (0, family, name)
              and arbitrate.read_current_model_id_of_model_family_from_json_file(family) in call["argv"]
              and (f"--effort {effort}" in words or f"model_reasoning_effort={effort}" in words), (result, words))
        if name == "claude":
            check(f"{family} can only read",
                  call["argv"][call["argv"].index("--tools") + 1] == "Read,Grep,Glob"
                  and call["argv"][call["argv"].index("--permission-mode") + 1] == "dontAsk", words)
            check(f"{family} works in the repository", call["cwd"] == str(REPOSITORY_ROOT), call["cwd"])
    fixture.forget_calls()
    code, result = fixture.arbitrate("m5", "p1", a=["astra", "opus"], b=["fable"])
    check("sides on every family: the points go to the user with no try",
          (code, result["points"][0]["reason"], fixture.calls(), fixture.record("m5"))
          == (1, arbitrate.ARBITRATE_CONFLICT_POINT_ESCALATED_TO_USER_REASON_NO_MODEL_FAMILY_LEFT_FOR_AGENT_ARBITRATOR, [], []), result)
    ids_file = fixture.root / "ids.json"
    ids_file.write_text(json.dumps({"opus": "claude-opus-5-5", "fable": ""}), encoding="utf-8")
    original, arbitrate.ARBITRATE_MODEL_FAMILY_TO_CURRENT_MODEL_ID_JSON_FILE_PATH = arbitrate.ARBITRATE_MODEL_FAMILY_TO_CURRENT_MODEL_ID_JSON_FILE_PATH, ids_file
    try:
        code, result = fixture.arbitrate("m6", "p1")
        check("a missing model id line fails and names the family",
              (code, result["state"], fixture.calls()) == (2, "arbitrator-failed", []) and "family astra" in result["cause"],
              result)
        code, result = fixture.arbitrate("m6", "p1", a=["astra"], b=["opus"])
        check("an empty model id fails and names the family", code == 2 and "family fable" in result["cause"], result)
    finally:
        arbitrate.ARBITRATE_MODEL_FAMILY_TO_CURRENT_MODEL_ID_JSON_FILE_PATH = original
    check("the model id file has one line for each family",
          set(json.loads(original.read_text(encoding="utf-8"))) == set(arbitrate.AGENT_ARBITRATOR_MODEL_FAMILIES_IN_PREFERENCE_ORDER))


def failing_arbitrator_cases(fixture):
    sides_by_runner = {"codex": {}, "claude": {"a": ["astra"], "b": ["astra"]}}
    plans = {
        "leaves out a point": ({"verdicts": {"p1": "side-a"}}, "leaves out the point p2"),
        "names a point not given": ({"verdicts": {"p1": "side-a", "p2": "side-a"}, "extra": [
            {"id": "p9", "verdict": "side-a", "evidence": "e"}]}, "names p9"),
        "rules on a point twice": ({"verdicts": {"p1": "side-a", "p2": "side-a"}, "extra": [
            {"id": "p1", "verdict": "side-b", "evidence": "e"}]}, "p1 more than one verdict"),
        "gives an unlisted verdict": ({"verdicts": {"p1": "side-a", "p2": "neither"}}, "'neither' is not one of"),
        "gives no evidence": ({"verdicts": {"p1": "side-a"}, "extra": [
            {"id": "p2", "verdict": "side-a", "evidence": ""}]}, "shorter than 1"),
        "is not JSON": ({"raw": "side-a, I think"}, "not JSON"),
        "gives side-c with no drawbacks": ({"verdicts": {"p1": "side-a", "p2": {
            "verdict": "side-c", "evidence": "e", **{field: "f" for field in SIDE_C_FIELDS[:3]}}}},
            "the point p2, whose verdict is side-c, no side_c_answer_drawbacks"),
        "gives side-c with an empty own answer": ({"verdicts": {"p1": "side-a", "p2": {
            "verdict": "side-c", "evidence": "e", **{field: "f" for field in SIDE_C_FIELDS}, SIDE_C_FIELDS[0]: ""}}},
            "side_c_agent_arbitrator_own_answer is shorter than 1"),
        "gives needs-the-user with no reason for no side c": ({"verdicts": {"p1": "side-a", "p2": {
            "verdict": "needs-the-user", "evidence": "e", NEEDS_THE_USER_FIELDS[0]: "f"}}},
            "whose verdict is needs-the-user, no no_side_c_answer_because"),
        "gives side-a with a side-c field": ({"verdicts": {"p1": "side-a", "p2": {
            "verdict": "side-a", "evidence": "e", SIDE_C_FIELDS[0]: "f"}}},
            "whose verdict is side-a, side_c_agent_arbitrator_own_answer, which only a side-c verdict holds"),
        "exits nonzero": ({"exit_code": 3, "output": "usage limit reached"}, "usage limit reached"),
    }
    for runner, sides in sides_by_runner.items():
        for name, (plan, expected) in plans.items():
            conflict = f"fails-{runner}-{name.replace(' ', '-')}"
            fixture.plan(**plan)
            code, result = fixture.arbitrate(conflict, "p1", "p2", **sides)
            record = fixture.record(conflict)
            check(f"{runner} {name}: arbitrator-failed, exit 2, recorded, no try spent",
                  (code, result["state"], [e["kind"] for e in record]) == (2, "arbitrator-failed", ["failed-attempt"])
                  and expected in result["cause"] and result["cause"] in record[0]["cause"], (result, record))
        check(f"{runner}: the cause goes to stderr too", "usage limit reached" in fixture.stderr, fixture.stderr)
        original, arbitrate.AGENT_ARBITRATOR_RUN_TIMEOUT_MINUTES = arbitrate.AGENT_ARBITRATOR_RUN_TIMEOUT_MINUTES, 0.02
        try:
            fixture.plan(verdicts={"p1": "side-a"}, sleep_seconds=20)
            code, result = fixture.arbitrate(f"timeout-{runner}", "p1", **sides)
            check(f"{runner} runs past its time: arbitrator-failed", code == 2 and "still running" in result["cause"], result)
        finally:
            arbitrate.AGENT_ARBITRATOR_RUN_TIMEOUT_MINUTES = original
        path = os.environ["PATH"]
        empty = fixture.root / f"no-programs-{runner}"
        empty.mkdir()
        os.environ["PATH"] = str(empty)
        try:
            code, result = fixture.arbitrate(f"missing-{runner}", "p1", **sides)
            check(f"no {runner} on the machine: arbitrator-failed", code == 2 and "could not start" in result["cause"], result)
        finally:
            os.environ["PATH"] = path
    fixture.plan(raw={"unexpected": []})
    code, result = fixture.arbitrate("fails-schema", "p1")
    check("an answer of another form fails", code == 2 and "has no points" in result["cause"], result)
    fixture.plan(raw="{}")
    code, result = fixture.arbitrate("fails-no-structured", "p1", a=["astra"], b=["astra"])
    check("claude without a structured answer fails", code == 2 and "no structured answer" in result["cause"], result)
    fixture.plan(verdicts={"p1": "side-a"})
    code, result = fixture.arbitrate("fails-schema", "p1")
    check("the next attempt after a failure is the first try", (code, result["tries_spent"]) == (0, 1), result)
    original, arbitrate.RUN_CODEX_TASK_FROM_BRIEF_PROGRAM_PATH = arbitrate.RUN_CODEX_TASK_FROM_BRIEF_PROGRAM_PATH, fixture.root / "missing.py"
    try:
        code, result = fixture.arbitrate("no-runner", "p1")
        check("a missing Codex runner fails", code == 2 and "missing.py" in result["cause"], result)
    finally:
        arbitrate.RUN_CODEX_TASK_FROM_BRIEF_PROGRAM_PATH = original


def repeated_failure_cases(fixture):
    fixture.plan(exit_code=3, output="first failure")
    code, first = fixture.arbitrate("fails-twice", "p1")
    check("the first failure says to run the command again",
          (code, first["next"], first["earlier_causes"]) == (2, arbitrate.ARBITRATE_INSTRUCTION_TEXT_TO_AGENT_RUN_AGAIN_AFTER_FIRST_AGENT_ARBITRATOR_FAILURE_IN_A_ROW, []), first)
    fixture.plan(exit_code=3, output="second failure")
    code, second = fixture.arbitrate("fails-twice", "p1")
    check("the second failure in a row says to tell the user, with both causes",
          code == 2 and second["next"] == arbitrate.ARBITRATE_INSTRUCTION_TEXT_TO_AGENT_TELL_USER_AFTER_AGENT_ARBITRATOR_FAILED_AGAIN_IN_A_ROW.format(count=2)
          and "second failure" in second["cause"] and len(second["earlier_causes"]) == 1
          and "first failure" in second["earlier_causes"][0], second)
    code, third = fixture.arbitrate("fails-twice", "p1")
    check("a third failure in a row still says to tell the user",
          third["next"] == arbitrate.ARBITRATE_INSTRUCTION_TEXT_TO_AGENT_TELL_USER_AFTER_AGENT_ARBITRATOR_FAILED_AGAIN_IN_A_ROW.format(count=3) and len(third["earlier_causes"]) == 2, third)
    fixture.plan(verdicts={"p1": "side-a", "p2": "side-a"})
    fixture.arbitrate("fails-twice", "p1")
    fixture.plan(exit_code=3, output="after a try")
    code, after = fixture.arbitrate("fails-twice", "p2")
    check("a try ends the run of failures, so the next failure is a first one",
          (after["next"], after["earlier_causes"]) == (arbitrate.ARBITRATE_INSTRUCTION_TEXT_TO_AGENT_RUN_AGAIN_AFTER_FIRST_AGENT_ARBITRATOR_FAILURE_IN_A_ROW, []), after)

    original = arbitrate.arbitrate_skill_conflict_jsonl_record_file_append_entries
    attempts = []

    def failing(times):
        def append(path, entries):
            attempts.append(path)
            if len(attempts) <= times:
                raise OSError("disk full")
            original(path, entries)
        return append

    arbitrate.arbitrate_skill_conflict_jsonl_record_file_append_entries = failing(1)
    try:
        code, result = fixture.rule("ruling-write", "p1")
    finally:
        arbitrate.arbitrate_skill_conflict_jsonl_record_file_append_entries = original
    check("a ruling write that fails once is tried again and recorded",
          (code, len(attempts), [e["kind"] for e in fixture.record("ruling-write")]) == (0, 2, ["user-ruling"]), result)
    attempts.clear()
    arbitrate.arbitrate_skill_conflict_jsonl_record_file_append_entries = failing(2)
    try:
        code, result = fixture.rule("ruling-write-fails", "p1")
    finally:
        arbitrate.arbitrate_skill_conflict_jsonl_record_file_append_entries = original
    check("a ruling write that fails twice says to tell the user, and not to run it again",
          (code, result["state"], result["next"], len(attempts))
          == (2, "user-ruling-on-conflict-point-record-failed", arbitrate.ARBITRATE_INSTRUCTION_TEXT_TO_AGENT_TELL_USER_HIS_USER_RULING_RECORD_FAILED_TWICE, 2)
          and "disk full" in result["cause"], result)

    original_family = arbitrate.arbitrate_agent_arbitrator_model_family_choose_first_neither_side_ran_on
    arbitrate.arbitrate_agent_arbitrator_model_family_choose_first_neither_side_ran_on = lambda package: 1 / 0
    try:
        code, result = fixture.arbitrate("defect", "p1")
    finally:
        arbitrate.arbitrate_agent_arbitrator_model_family_choose_first_neither_side_ran_on = original_family
    check("a failure the program does not handle says not to run it again",
          (code, result["next"]) == (2, arbitrate.ARBITRATE_INSTRUCTION_TEXT_TO_AGENT_TELL_USER_OF_UNHANDLED_PROGRAM_FAILURE) and "ZeroDivisionError" in result["cause"], result)


def wrong_call_cases(fixture):
    fixture.forget_calls()
    point = {"id": "p1", "question": "q", "side_a_answer": "a", "side_b_answer": "b"}
    side = {"model_families": ["opus"], "files": []}
    for name, changes, expected in (
            ("no point", {"points": []}, "names no point"),
            ("a repeated point id", {"points": [point, point]}, "more than once: p1"),
            ("a point id with a slash", {"points": [{**point, "id": "a/b"}]}, "'a/b' must start"),
            ("a point without side b's answer", {"points": [{k: v for k, v in point.items() if k != "side_b_answer"}]},
             "has no side_b_answer"),
            ("no model family for a side", {"side_b": {**side, "model_families": []}}, "no model family for side_b"),
            ("a model family no one lists", {"side_a": {**side, "model_families": ["Opus 5.5"]}}, "'Opus 5.5' is not one of"),
            ("a file that is not there", {"side_a": {**side, "files": ["docs/no-such-file.md"]}}, "no-such-file.md")):
        code, result = fixture.arbitrate("wrong", "p1", **changes)
        check(f"a package with {name} is refused", (code, result["state"]) == (2, "arbitrator-failed")
              and expected in result["cause"] and result["next"] == arbitrate.ARBITRATE_INSTRUCTION_TEXT_TO_AGENT_CORRECT_WRONG_PROGRAM_CALL_AND_RUN_AGAIN, result)
    records = ["--records-directory", str(fixture.records)]
    code, result = fixture.run("arbitrate", "--conflict", "c", "--package", str(fixture.root / "none.json"), *records)
    check("a missing package file is refused", code == 2 and "none.json" in result["cause"], result)
    (fixture.root / "bad.json").write_text("{", encoding="utf-8")
    code, result = fixture.run("arbitrate", "--conflict", "c", "--package", str(fixture.root / "bad.json"), *records)
    check("a package that is not JSON is refused", code == 2 and "bad.json" in result["cause"], result)
    code, result = fixture.arbitrate("../up", "p1")
    check("a conflict id that is a path is refused", code == 2 and "conflict id" in result["cause"], result)
    code, result = fixture.run("arbitrate", "--conflict", "c")
    check("a missing argument still prints the JSON object",
          (code, result["state"]) == (2, "arbitrator-failed") and "--package" in result["cause"], result)
    code, result = fixture.run()
    check("no subcommand still prints the JSON object", code == 2 and "subcommand" in result["cause"], result)
    code, result = fixture.run("user-ruling", "--conflict", "c")
    check("a wrong user-ruling call fails", (code, result["state"]) == (2, "user-ruling-on-conflict-point-record-failed"), result)
    code, result = fixture.rule("c", "p1", words="  ")
    check("a ruling with no words is refused",
          (code, result["state"], fixture.record("c")) == (2, "user-ruling-on-conflict-point-record-failed", []), result)
    fixture.records.mkdir(exist_ok=True)
    (fixture.records / "broken.jsonl").write_text("not json\n", encoding="utf-8")
    code, result = fixture.arbitrate("broken", "p1")
    check("a record that cannot be read is reported", code == 2 and "broken.jsonl" in result["cause"], result)
    arbitrate.AGENT_ARBITRATOR_PROMPT_FILE_PATH = fixture.root / "no-prompt.md"
    code, result = fixture.arbitrate("no-prompt", "p1")
    arbitrate.AGENT_ARBITRATOR_PROMPT_FILE_PATH = fixture.prompt
    check("a missing prompt is reported and starts nothing",
          code == 2 and "no-prompt.md" in result["cause"] and fixture.record("no-prompt") == [], result)
    check("no wrong call starts an agent", fixture.calls() == [], fixture.calls())
    original, arbitrate.LOG_STORE_DIRECTORY = arbitrate.LOG_STORE_DIRECTORY, fixture.root / "no-log-store"
    try:
        code, result = fixture.run("arbitrate", "--conflict", "c", "--package", fixture.package("p1"))
        check("a machine without the log-store is told to use ned-box", code == 2 and "ned-box" in result["cause"], result)
        arbitrate.LOG_STORE_DIRECTORY.mkdir()
        fixture.plan(verdicts={"p1": "side-a"})
        code, result = fixture.run("arbitrate", "--conflict", "c", "--package", fixture.package("p1"))
        check("by default the record is in the log-store's arbitrate-agent-conflict-records",
              code == 0 and (fixture.root / "no-log-store/arbitrate-agent-conflict-records/c.jsonl").is_file(), result)
    finally:
        arbitrate.LOG_STORE_DIRECTORY = original
    (fixture.root / "a-file").write_text("", encoding="utf-8")
    for name, argv, state in (
            ("arbitrate", ["arbitrate", "--conflict", "c", "--package", fixture.package("p1")], "arbitrator-failed"),
            ("user-ruling", ["user-ruling", "--conflict", "c", "--point", "p1", "--chosen-answer", "side-a", "--words", "w"], "user-ruling-on-conflict-point-record-failed")):
        code, result = fixture.run(*argv, "--records-directory", str(fixture.root / "a-file"))
        check(f"{name}: a record that cannot be written still prints the JSON object, exit 2",
              (code, result["state"]) == (2, state) and "a-file" in result["cause"], result)


def main():
    with tempfile.TemporaryDirectory(prefix="arbitrate-test-") as directory:
        fixture = Fixture(Path(directory))
        for cases in (settled_and_to_the_user_cases, side_c_cases, verdict_field_cases, tries_cases, model_cases, failing_arbitrator_cases, repeated_failure_cases, wrong_call_cases):
            cases(fixture)
    verdict_line.test_suite_verdict_line_print_and_exit(len(passed), len(failed))


if __name__ == "__main__":
    main()
