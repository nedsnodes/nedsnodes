#!/usr/bin/env python3
"""Turn the user's Obsidian edit branches into pull requests, on ned-box: clean each page to the wiki's rules, or say why not.

Usage:
  python3 scripts/obsidian-edits-cleanup-on-ned-box.hack.py run [--clone DIR] [--max-new-branches N]
      [--claude-program PATH] [--gh-program PATH] [--repository-url URL] [--failures-only]

scripts/obsidian-copy-sync-on-mac.hack.py pushes each page the user tags in Obsidian to a branch
`obsidian-edits/<UTC time>`: one commit, parented on the commit of main his copy was at. This program
runs on ned-box from cron and handles each such branch, oldest first, in its own clone (default
`~/.local/state/nedsnodes/obsidian-edits-cleanup/clone`), never in the reference-checkout.

FOR A BRANCH NOT YET HANDLED (at most --max-new-branches per run, default 2):
  1. Code lists what the commit changed against its parent: pages changed or added, pages deleted
     (a #delete), and the commit message's `rename suggested: <path> -> <name>` lines, including a
     rename of a page whose text did not change.
  2. Code merges each changed page with today's main, three ways (`git merge-file`: his starting
     text, his text, main's text). A conflict is not resolved: its outcome is QUESTION, telling him
     main changed the same lines.
  3. Judgment, one headless `claude -p` call per merged page, with no tools: bring the text into line
     with the style guide and the glossary without changing what he meant. Its answer is one JSON
     object whose `state` is CLEANED (with the whole new text), QUESTION or DECLINED (with a message
     for him). A page that is agent-instructions (anything under `.claude/`, CLAUDE.md, AGENTS.md,
     a SKILL.md, a `-prompt.md` or `-instructions.md` file) skips this step: his merged text goes
     to the pull request as he wrote it, so no model rewords instructions agents follow.
     Code checks the answer. A claude that cannot run, times out, exits non-zero or reports an error
     is a failure of this run, and the branch is retried next run. An answer that is not the JSON
     asked for, has an unlisted state, or a CLEANED text that is empty, holds conflict markers or is
     under half the merged text's length, becomes QUESTION for him, and the run also exits 1 so the
     log shows it. Messages are cut to one line of at most 500 characters.
  4. Code writes every page's outcome to `answers.json` on the branch `obsidian-edits-answers/<UTC
     time>` before anything else is pushed, then applies each CLEANED page to a topic branch
     `obsidian-edits-cleanup-<UTC time>-topic-branch` cut from main, applies a suggested deletion
     with `git rm` and a suggested rename with `git mv` (a plain `.md` file name in the same
     directory, not already taken), commits, pushes, opens a pull request whose description links his
     raw edit and gives each page's outcome, and writes the answers again with its link. Merge-lane
     reviews it like any other.
  When no page changes main (nothing CLEANED, or every CLEANED page already matches main), there is no
  pull request, and the edit branch is deleted once the answers are written.

FOR A BRANCH WHOSE PULL REQUEST EXISTS: while it is open, nothing; once merged, the edit branch is
deleted, so his Mac takes main's cleaned pages; once closed without merging, each CLEANED outcome
becomes DECLINED with the pull request's link, and the edit branch is deleted. Answers missing at that
point are rebuilt from the edit commit's pages, never written empty.

A BRANCH WHOSE HANDLING FAILS three runs in a row, before it has a pull request, gets QUESTION
answers naming the last failure for every page, and its edit branch is deleted, so the user sees it on
his Mac and the runs stop paying for it; later runs only retry that giving up, with no model call. A
failure while looking up or finishing a branch's pull request is retried every run and never gives up.
A CLEANED page whose cleaned text equals main while his merged text does not would undo his change:
it becomes QUESTION. A page his edit leaves equal to main is "already on main", with no model call.

WHAT IT DOES NOT DO OR HANDLE. It never pushes to main, never force-pushes a branch other than its
own answers and topic branches, and never deletes a branch other than an `obsidian-edits/` one it has
finished with. It does not run the project's git client-side hooks: its clone does not use them. It
does not answer review findings on its pull requests; the user or an agent does. It reads only `.md`
pages.

HOW IT CAN FAIL. A failed git, gh or claude call stops the handling of that branch, is printed to
standard error naming the branch, and makes the run exit 1; the other branches are still handled.
Nothing is deleted before the answers, the push and the pull request it depends on have succeeded,
and the topic branch is pushed with --force before its pull request exists, so the next run redoes
the branch from the start. A model that cleans badly produces a pull request merge-lane can decline;
his raw text stays on his Mac and in the edit commit, whose link the pull request gives. A run that
finds another run working exits 0 and does nothing.

Exit codes: 0 every branch handled or waiting; 1 a failure or an unusable model answer (on stderr).
"""

import argparse
import fcntl
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CLONE = Path.home() / ".local" / "state" / "nedsnodes" / "obsidian-edits-cleanup" / "clone"
DEFAULT_REPOSITORY_URL = "https://github.com/nedsnodes/nedsnodes.git"
GITHUB_REPOSITORY = "nedsnodes/nedsnodes"
REMOTE, MAIN = "origin", "main"
EDIT_PREFIX = "obsidian-edits/"
ANSWERS_PREFIX = "obsidian-edits-answers/"
TOPIC_TEMPLATE = "obsidian-edits-cleanup-{stamp}-topic-branch"
STYLE_GUIDE = "docs/nedsnodes-wiki/nedsnodes-style-guide.md"
GLOSSARY = "docs/nedsnodes-wiki/nedsnodes-glossary.md"
CLEANUP_MODEL = "opus"
CLEANUP_TIMEOUT_SECONDS = 900
FAILED_RUNS_BEFORE_GIVING_UP = 3
MESSAGE_LIMIT = 500
STATES = ("CLEANED", "QUESTION", "DECLINED")
CONFLICT_MARKER = re.compile(r"^(<{7}|={7}|>{7})( |$)", re.MULTILINE)
RENAME_LINE = re.compile(r"^rename suggested: (\S+) -> (.+)$", re.MULTILINE)
PLAIN_MARKDOWN_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\.md$")
AGENT_INSTRUCTIONS = re.compile(r"(^|/)\.claude/|(^|/)(CLAUDE|AGENTS|SKILL)\.md$|-(prompt|instructions)\.md$|\.(prompt|instructions)\.md$")
AUTHOR = {"GIT_AUTHOR_NAME": "obsidian-edits-cleanup", "GIT_AUTHOR_EMAIL": "obsidian-edits-cleanup@ned-box",
          "GIT_COMMITTER_NAME": "obsidian-edits-cleanup", "GIT_COMMITTER_EMAIL": "obsidian-edits-cleanup@ned-box"}

SYSTEM_PROMPT = """You clean up one Markdown page the project's owner edited by hand in Obsidian.
Bring his text into line with the project's style guide and glossary, both given below: use the
glossary's terms as it spells them, follow the style guide's rules, fix spelling and grammar, and
keep the page's existing structure. Do not change what he meant, add claims, or drop content he
wrote. Change as little as the rules require; leave lines he did not touch alone unless they break
a rule as badly as his.
Answer with exactly one JSON object and nothing else:
{"state": "CLEANED", "text": "<the whole page, cleaned>", "message": "<one or two sentences on what you changed>"}
or {"state": "QUESTION", "message": "<the one question you need him to answer before you can clean it>"}
or {"state": "DECLINED", "message": "<why this edit should not land, such as it contradicts the code>"}."""


class Failed(Exception):
    pass


def load_headless_prefix():
    path = REPOSITORY_ROOT / "nn-systems" / "general-tools" / \
        "claude-code-headless-run-command-line-prefix-with-no-connectors-and-explicit-permission-mode-common.py"
    spec = importlib.util.spec_from_file_location(
        "claude_code_headless_run_command_line_prefix_with_no_connectors_and_explicit_permission_mode_common", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def default_claude_program():
    # cron's PATH lacks ~/.local/bin, where ned-box's claude lives.
    return shutil.which("claude") or str(Path.home() / ".local" / "bin" / "claude")


def default_gh_program():
    return shutil.which("gh") or "/usr/bin/gh"


def run(arguments, cwd=None, input_text=None, env=None, check=True):
    try:
        result = subprocess.run(arguments, cwd=cwd, input=input_text, capture_output=True, text=True,
                                env=env, timeout=CLEANUP_TIMEOUT_SECONDS)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Failed(f"{Path(arguments[0]).name} {' '.join(arguments[1:3])} could not run: {error}")
    if check and result.returncode != 0:
        raise Failed(f"{Path(arguments[0]).name} {' '.join(arguments[1:4])} failed (exit {result.returncode}): "
                     f"{result.stderr.strip()[:500]}")
    return result


def one_line(message):
    return " ".join(str(message or "").split())[:MESSAGE_LIMIT]


class Repository:
    def __init__(self, clone, gh_program):
        self.clone, self.gh = Path(clone), gh_program

    def git(self, *arguments, env=None, check=True, input_text=None):
        return run(["git", "-C", str(self.clone), *arguments], env=env, check=check, input_text=input_text)

    def text(self, *arguments):
        return self.git(*arguments).stdout.strip()

    def file_at(self, commit, path):
        result = self.git("show", f"{commit}:{path}", check=False)
        return result.stdout if result.returncode == 0 else None

    def gh_json(self, *arguments):
        result = run([self.gh, *arguments], cwd=self.clone)
        try:
            return json.loads(result.stdout or "null")
        except json.JSONDecodeError as error:
            raise Failed(f"gh {' '.join(arguments[:3])} gave output that is not JSON: {error}")


def ensure_clone(clone, repository_url):
    clone = Path(clone)
    if not (clone / ".git").is_dir():
        clone.parent.mkdir(parents=True, exist_ok=True)
        run(["git", "clone", "--quiet", repository_url, str(clone)])
    return clone


def merge_three_ways(base_text, ours, theirs):
    with tempfile.TemporaryDirectory() as directory:
        paths = []
        for name, content in (("yours", ours), ("base", base_text), ("main", theirs)):
            path = Path(directory) / name
            path.write_text(content)
            paths.append(str(path))
        result = subprocess.run(["git", "merge-file", "-p", *paths], capture_output=True, text=True)
        if result.returncode < 0 or result.returncode > 127:
            raise Failed(f"git merge-file failed: {result.stderr.strip()}")
        return result.stdout, result.returncode > 0


def judge(claude_program, path, original, merged, style_guide, glossary):
    """One headless model call: (state, text, message, usable). Raises Failed when claude itself fails."""
    prefix = load_headless_prefix().claude_code_headless_run_command_line_prefix_build(
        "dontAsk", program=claude_program, caller_claude_code_session_settings={"disableAllHooks": True})
    command = [*prefix, "--model", CLEANUP_MODEL, "--output-format", "json", "--system-prompt", SYSTEM_PROMPT,
               "--tools", "", "--no-session-persistence"]
    prompt = (f"STYLE GUIDE ({STYLE_GUIDE}):\n{style_guide}\n\nGLOSSARY ({GLOSSARY}):\n{glossary}\n\n"
              f"PAGE: {path}\n\nTHE PAGE ON MAIN BEFORE HIS EDIT:\n{original}\n\n"
              f"THE PAGE WITH HIS EDIT, MERGED WITH TODAY'S MAIN:\n{merged}\n")
    completed = run(command, cwd=tempfile.gettempdir(), input_text=prompt, check=False)
    try:
        outer = json.loads(completed.stdout)
    except json.JSONDecodeError:
        outer = None
    if completed.returncode != 0 or not isinstance(outer, dict) or outer.get("is_error") or "result" not in outer:
        detail = (completed.stderr or completed.stdout or "no output").strip()[:300]
        raise Failed(f"claude -p exited {completed.returncode} without an answer for {path}: {detail}")
    answer = str(outer["result"]).strip()
    if answer.startswith("```"):
        answer = answer.strip("`").partition("\n")[2]
    try:
        parsed = json.loads(answer)
        state, text, message = parsed.get("state"), parsed.get("text"), one_line(parsed.get("message"))
    except (ValueError, AttributeError) as error:
        return "QUESTION", None, f"the cleanup's model gave no usable answer ({error})", False
    if state not in STATES:
        return "QUESTION", None, f"the cleanup's model answered with an unlisted state {one_line(state)!r}", False
    if state == "CLEANED":
        if not isinstance(text, str) or not text.strip() or CONFLICT_MARKER.search(text):
            return "QUESTION", None, "the cleanup's model returned a cleaned page that was empty or held conflict markers", False
        if len(text) < len(merged) / 2:
            return "QUESTION", None, "the cleanup's model returned a cleaned page under half the length of yours", False
    return state, text if state == "CLEANED" else None, message, True


def answers_write(repository, stamp, answers):
    blob = repository.git("hash-object", "-w", "--stdin", input_text=json.dumps(answers, indent=1) + "\n").stdout.strip()
    tree = repository.git("mktree", input_text=f"100644 blob {blob}\tanswers.json\n").stdout.strip()
    commit = repository.git("commit-tree", tree, "-m", f"Outcomes of {EDIT_PREFIX}{stamp}",
                            env={**os.environ, **AUTHOR}).stdout.strip()
    repository.git("push", "--quiet", "--force", REMOTE, f"{commit}:refs/heads/{ANSWERS_PREFIX}{stamp}")


def answers_read(repository, stamp):
    result = repository.git("show", f"refs/remotes/{REMOTE}/{ANSWERS_PREFIX}{stamp}:answers.json", check=False)
    if result.returncode != 0:
        return {}
    try:
        answers = json.loads(result.stdout)
    except json.JSONDecodeError:
        return {}
    return answers if isinstance(answers, dict) else {}


def edit_pages(repository, stamp):
    edit = repository.text("rev-parse", f"refs/remotes/{REMOTE}/{EDIT_PREFIX}{stamp}")
    changed = [f for f in repository.git("diff", "--name-only", "--no-renames", "-z", f"{edit}^", edit).stdout.split("\0") if f]
    renamed = [path for path, _ in RENAME_LINE.findall(repository.text("log", "-1", "--format=%B", edit))]
    return sorted(set(changed) | set(renamed))


def delete_edit_branch(repository, stamp):
    repository.git("push", "--quiet", REMOTE, f":refs/heads/{EDIT_PREFIX}{stamp}")


def failures_file(repository):
    return repository.clone / ".git" / "obsidian-edits-cleanup-failures.json"


def failures_read(repository):
    try:
        return json.loads(failures_file(repository).read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def failures_write(repository, failures):
    failures_file(repository).write_text(json.dumps(failures, indent=1))


def handle_new(repository, stamp, claude_program, report, warnings):
    edit = repository.text("rev-parse", f"refs/remotes/{REMOTE}/{EDIT_PREFIX}{stamp}")
    base = repository.text("rev-parse", f"{edit}^")
    main = repository.text("rev-parse", f"refs/remotes/{REMOTE}/{MAIN}")
    renames = dict(RENAME_LINE.findall(repository.text("log", "-1", "--format=%B", edit)))
    fields = [f for f in repository.git("diff", "--name-status", "--no-renames", "-z", base, edit).stdout.split("\0") if f]
    changes = {fields[i + 1]: fields[i] for i in range(0, len(fields) - 1, 2)}
    for path in renames:
        changes.setdefault(path, "R")
    topic = TOPIC_TEMPLATE.format(stamp=stamp)
    repository.git("checkout", "--quiet", "-f", "-B", topic, main)
    repository.git("clean", "--quiet", "-fd")
    style_guide = repository.file_at(main, STYLE_GUIDE) or ""
    glossary = repository.file_at(main, GLOSSARY) or ""
    answers = {}
    for path, status in sorted(changes.items()):
        if not path.endswith(".md"):
            answers[path] = {"state": "DECLINED", "message": "only Markdown pages are handled"}
            continue
        main_text = repository.file_at(main, path)
        if status == "D":
            if main_text is None:
                answers[path] = {"state": "DECLINED", "message": "the page is already gone from main"}
            else:
                repository.git("rm", "--quiet", path)
                answers[path] = {"state": "CLEANED", "message": "deletion suggested; the reviewers decide."}
            continue
        if status != "R":
            base_text = repository.file_at(base, path) or ""
            merged, conflicted = merge_three_ways(base_text, repository.file_at(edit, path) or "", main_text or "")
            if conflicted:
                answers[path] = {"state": "QUESTION", "message": "main changed the same lines after you started "
                                 "editing; your copy now shows both, so settle them and publish again"}
                continue
            if AGENT_INSTRUCTIONS.search(path):
                state, text, note = "CLEANED", merged, "agent-instructions: your text as written, not reworded by a model."
            elif merged == (main_text or ""):
                state, text, note = "CLEANED", merged, ""
            else:
                state, text, note, usable = judge(claude_program, path, base_text, merged, style_guide, glossary)
                if usable and state == "CLEANED" and text == (main_text or ""):
                    state, text, note, usable = "QUESTION", None, "the cleanup would have undone your change", False
                if not usable:
                    warnings.append(f"{EDIT_PREFIX}{stamp} {path}: {note}")
            answers[path] = {"state": state, "message": note}
            if state != "CLEANED":
                continue
            target = repository.clone / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)
            repository.git("add", path)
        elif main_text is None:
            answers[path] = {"state": "DECLINED", "message": "the page to rename is gone from main"}
            continue
        else:
            answers[path] = {"state": "CLEANED", "message": ""}
        new_name = renames.get(path, "").strip()
        if new_name:
            new_path = str(Path(path).parent / new_name)
            if PLAIN_MARKDOWN_NAME.match(new_name) and not (repository.clone / new_path).exists():
                repository.git("mv", path, new_path)
                answers[path]["message"] = (answers[path]["message"] + f" Rename to {new_name} suggested; the reviewers decide.").strip()
            else:
                answers[path]["message"] = (answers[path]["message"] + f" The suggested name {new_name!r} was not used: "
                                            "it must be a free plain .md name.").strip()
                if status == "R":
                    answers[path]["state"] = "DECLINED"
    staged = [path for path in repository.git("diff", "--cached", "--name-only", "--no-renames", "-z").stdout.split("\0") if path]
    for path, entry in answers.items():
        renamed_to = str(Path(path).parent / renames[path].strip()) if renames.get(path, "").strip() else None
        if entry["state"] == "CLEANED" and path not in staged and renamed_to not in staged:
            entry["message"] = "already on main; nothing to land."
    if not staged:
        answers_write(repository, stamp, answers)
        delete_edit_branch(repository, stamp)
        report.append(f"{EDIT_PREFIX}{stamp}: nothing to land; outcomes sent to the Mac")
        return
    cleaned = sorted(p for p, a in answers.items() if a["state"] == "CLEANED" and "already on main" not in a["message"])
    for page in cleaned:
        answers[page]["message"] = (answers[page]["message"] + " Pull request being opened.").strip()
    answers_write(repository, stamp, answers)
    title = ("Obsidian edits from the user: " + ", ".join(Path(p).name for p in cleaned))[:200]
    repository.git("commit", "--quiet", "-m", title + "\n\n" + "\n".join(
        f"- {p}: {a['state']}. {a['message']}" for p, a in sorted(answers.items())), env={**os.environ, **AUTHOR})
    repository.git("push", "--quiet", "--force", REMOTE, f"{topic}:refs/heads/{topic}")
    body = "\n".join([
        "The user edited these pages in his Obsidian copy and tagged them; the cleanup on ned-box,",
        "`scripts/obsidian-edits-cleanup-on-ned-box.hack.py`, merged them with main and had a model bring",
        "the wording into line with the style guide and the glossary (agent-instructions pages are left as",
        "he wrote them). What the pages say is his, and his edit approves it (user-ruled 2026-11-30); the",
        "wording is the model's. Review both, and decline what does not belong on main.", "",
        f"His raw edit: https://github.com/{GITHUB_REPOSITORY}/compare/{base}...{edit}", "",
        "## Each page", *[f"- `{p}`: **{a['state']}**. {a['message']}" for p, a in sorted(answers.items())],
    ])[:60000]
    url = run([repository.gh, "pr", "create", "--repo", GITHUB_REPOSITORY, "--base", MAIN, "--head", topic,
               "--title", title, "--body", body], cwd=repository.clone).stdout.strip()
    for page in cleaned:
        answers[page]["message"] = answers[page]["message"].replace("Pull request being opened.", f"Pull request: {url}")
    answers_write(repository, stamp, answers)
    report.append(f"{EDIT_PREFIX}{stamp}: pull request {url}")


def handle_existing(repository, stamp, pull_request, report):
    state = pull_request.get("state")
    if state == "OPEN":
        return
    answers = answers_read(repository, stamp)
    for page in edit_pages(repository, stamp):
        answers.setdefault(page, {"state": "CLEANED", "message": f"in pull request {pull_request.get('url')}"})
    if state == "CLOSED":
        for entry in answers.values():
            if entry.get("state") == "CLEANED":
                entry["state"] = "DECLINED"
                entry["message"] = f"the pull request was closed without merging: {pull_request.get('url')}"
    answers_write(repository, stamp, answers)
    delete_edit_branch(repository, stamp)
    report.append(f"{EDIT_PREFIX}{stamp}: pull request {str(state).lower()}; edit branch deleted")


def give_up(repository, stamp, error, report):
    answers = {page: {"state": "QUESTION", "message": one_line(
        f"the cleanup on ned-box failed {FAILED_RUNS_BEFORE_GIVING_UP} runs in a row and gave up: {error}")}
        for page in edit_pages(repository, stamp)}
    answers_write(repository, stamp, answers)
    delete_edit_branch(repository, stamp)
    report.append(f"{EDIT_PREFIX}{stamp}: gave up after {FAILED_RUNS_BEFORE_GIVING_UP} failed runs")


def run_once(clone, repository_url, claude_program, gh_program, max_new):
    clone = ensure_clone(clone, repository_url)
    lock = open(clone / ".git" / "obsidian-edits-cleanup.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return [], [], []
    repository = Repository(clone, gh_program)
    repository.git("fetch", "--quiet", "--prune", REMOTE, f"+refs/heads/{MAIN}:refs/remotes/{REMOTE}/{MAIN}",
                   f"+refs/heads/{EDIT_PREFIX}*:refs/remotes/{REMOTE}/{EDIT_PREFIX}*",
                   f"+refs/heads/{ANSWERS_PREFIX}*:refs/remotes/{REMOTE}/{ANSWERS_PREFIX}*")
    refs = repository.text("for-each-ref", "--format=%(refname)", f"refs/remotes/{REMOTE}/{EDIT_PREFIX}").splitlines()
    stamps = sorted(ref.split(EDIT_PREFIX, 1)[1] for ref in refs if ref)
    report, warnings, errors, new = [], [], [], 0
    failures = failures_read(repository)
    for stamp in stamps:
        try:
            found = repository.gh_json("pr", "list", "--repo", GITHUB_REPOSITORY, "--head",
                                       TOPIC_TEMPLATE.format(stamp=stamp), "--state", "all", "--json", "number,state,url")
            if found:
                handle_existing(repository, stamp, found[0], report)
                failures.pop(stamp, None)
                continue
        except Failed as failure:
            # A failure before or after the pull request exists is retried for ever: only handle_new gives up.
            errors.append(f"{EDIT_PREFIX}{stamp}: {failure}")
            continue
        if failures.get(stamp, {}).get("count", 0) >= FAILED_RUNS_BEFORE_GIVING_UP:
            try:
                give_up(repository, stamp, failures[stamp]["error"], report)
                failures.pop(stamp, None)
            except Failed as failure:
                errors.append(f"{EDIT_PREFIX}{stamp}: could not give up: {failure}")
        elif new < max_new:
            new += 1
            try:
                handle_new(repository, stamp, claude_program, report, warnings)
                failures.pop(stamp, None)
            except Failed as failure:
                count = failures.get(stamp, {}).get("count", 0) + 1
                failures[stamp] = {"count": count, "error": str(failure)}
                errors.append(f"{EDIT_PREFIX}{stamp} (failed run {count}): {failure}")
                if count >= FAILED_RUNS_BEFORE_GIVING_UP:
                    try:
                        give_up(repository, stamp, failure, report)
                        failures.pop(stamp, None)
                    except Failed as second:
                        errors.append(f"{EDIT_PREFIX}{stamp}: could not give up: {second}")
        failures_write(repository, failures)
    return report, warnings, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run_parser = sub.add_parser("run", help="handle the waiting obsidian-edits/ branches once")
    run_parser.add_argument("--clone", default=str(DEFAULT_CLONE))
    run_parser.add_argument("--repository-url", default=DEFAULT_REPOSITORY_URL)
    run_parser.add_argument("--max-new-branches", type=int, default=2)
    run_parser.add_argument("--claude-program", default=None, help="default: claude on PATH, else ~/.local/bin/claude")
    run_parser.add_argument("--gh-program", default=None, help="default: gh on PATH, else /usr/bin/gh")
    run_parser.add_argument("--failures-only", action="store_true", help="print nothing when the run succeeds")
    arguments = parser.parse_args()
    try:
        report, warnings, errors = run_once(arguments.clone, arguments.repository_url,
                                            arguments.claude_program or default_claude_program(),
                                            arguments.gh_program or default_gh_program(), arguments.max_new_branches)
    except Failed as failure:
        print(f"obsidian-edits-cleanup FAILED: {failure}", file=sys.stderr)
        return 1
    if report and not arguments.failures_only:
        print("\n".join(report))
    for line in warnings:
        print(f"obsidian-edits-cleanup UNUSABLE MODEL ANSWER (sent to the user as a question): {line}", file=sys.stderr)
    for line in errors:
        print(f"obsidian-edits-cleanup FAILED: {line}", file=sys.stderr)
    return 1 if warnings or errors else 0


if __name__ == "__main__":
    sys.exit(main())
