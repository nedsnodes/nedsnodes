#!/usr/bin/env python3
"""Tests for scripts/obsidian-edits-cleanup-on-ned-box.hack.py, end to end with the Mac sync,
scripts/obsidian-copy-sync-on-mac.hack.py, on scratch repositories, with fake `claude` and `gh` programs.

Run: python3 scripts/obsidian-edits-cleanup-on-ned-box.hack-test.py
"""

import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLEANUP = HERE / "obsidian-edits-cleanup-on-ned-box.hack.py"
SYNC = HERE / "obsidian-copy-sync-on-mac.hack.py"
FAILURES = []

FAKE_CLAUDE = r'''#!/usr/bin/env python3
import json, os, sys
prompt = sys.stdin.read()
mode = os.environ.get("FAKE_CLAUDE_MODE", "clean")
merged = prompt.split("THE PAGE WITH HIS EDIT, MERGED WITH TODAY'S MAIN:\n", 1)[1][:-1]
if mode == "clean":
    answer = json.dumps({"state": "CLEANED", "text": merged.replace("rough", "Cleaned"), "message": "tidied"})
elif mode == "fail":
    print("API overloaded", file=sys.stderr); sys.exit(1)
elif mode == "same":
    base = prompt.split("THE PAGE ON MAIN BEFORE HIS EDIT:\n", 1)[1].split("\n\nTHE PAGE WITH HIS EDIT", 1)[0]
    answer = json.dumps({"state": "CLEANED", "text": base, "message": "undid it"})
elif mode == "decline":
    answer = json.dumps({"state": "DECLINED", "message": "it contradicts the code"})
else:
    answer = "I think this page is fine."
print(json.dumps({"result": answer, "is_error": False}))
'''

FAKE_GH = r'''#!/usr/bin/env python3
import json, os, sys
path = os.environ["FAKE_GH_STATE"]
state = json.load(open(path)) if os.path.exists(path) else {"prs": []}
args = sys.argv[1:]
if os.environ.get("FAKE_GH_FAIL"):
    print("gh: HTTP 502", file=sys.stderr); sys.exit(1)
def value(flag):
    return args[args.index(flag) + 1]
if args[:2] == ["pr", "list"]:
    head = value("--head")
    print(json.dumps([{k: p[k] for k in ("number", "state", "url")} for p in state["prs"] if p["head"] == head]))
elif args[:2] == ["pr", "create"]:
    if os.environ.get("FAKE_GH_FAIL_CREATE"):
        print("gh: HTTP 502 on create", file=sys.stderr); sys.exit(1)
    number = 100 + len(state["prs"])
    url = f"https://github.com/nedsnodes/nedsnodes/pull/{number}"
    state["prs"].append({"number": number, "state": "OPEN", "url": url, "head": value("--head"), "body": value("--body")})
    json.dump(state, open(path, "w"))
    print(url)
else:
    print("unexpected gh call: " + " ".join(args), file=sys.stderr); sys.exit(2)
'''


def check(name, condition, detail=""):
    print(f"{'PASS' if condition else 'FAIL'}  {name}" + ("" if condition else f"  -- {detail}"))
    if not condition:
        FAILURES.append(name)


def run(*arguments, env=None, check_exit=True):
    result = subprocess.run(list(arguments), env=env, capture_output=True, text=True)
    if check_exit and result.returncode != 0:
        raise RuntimeError(f"{arguments} failed: {result.stderr}")
    return result


def executable(path, text):
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return path


class World:
    def __init__(self):
        self.root = Path(tempfile.mkdtemp(prefix="obsidian-cleanup-test-"))
        home = self.root / "home"
        home.mkdir()
        self.env = dict(os.environ, HOME=str(home), GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t", GIT_CONFIG_NOSYSTEM="1",
                        FAKE_GH_STATE=str(self.root / "gh.json"))
        self.claude = executable(self.root / "claude", FAKE_CLAUDE)
        self.gh = executable(self.root / "gh", FAKE_GH)
        self.origin = self.root / "origin.git"
        run("git", "init", "-q", "--bare", "-b", "main", str(self.origin), env=self.env)
        self.upstream = self.root / "upstream"
        run("git", "clone", "-q", str(self.origin), str(self.upstream), env=self.env)
        run("git", "-C", str(self.upstream), "checkout", "-q", "-b", "main", env=self.env)
        self.write_upstream({"docs/a.md": "line 1\nline 2\nline 3\n", "docs/b.md": "bee\n",
                             "docs/nedsnodes-wiki/nedsnodes-style-guide.md": "# Style\n",
                             "docs/nedsnodes-wiki/nedsnodes-glossary.md": "# Glossary\n"}, "first")
        self.vault = self.root / "vault"
        run(sys.executable, str(SYNC), "setup", "--vault", str(self.vault), "--repository-url",
            f"file://{self.origin}", env=self.env)

    def write_upstream(self, files, message):
        for path, text in files.items():
            (self.upstream / path).parent.mkdir(parents=True, exist_ok=True)
            (self.upstream / path).write_text(text)
        run("git", "-C", str(self.upstream), "add", "-A", env=self.env)
        run("git", "-C", str(self.upstream), "commit", "-q", "-m", message, env=self.env)
        run("git", "-C", str(self.upstream), "push", "-q", "origin", "main", env=self.env)

    def sync(self):
        return run(sys.executable, str(SYNC), "sync", "--vault", str(self.vault), "--failures-only",
                   env=self.env, check_exit=False)

    def cleanup(self, **extra_env):
        return run(sys.executable, str(CLEANUP), "run", "--clone", str(self.root / "cleanup-clone"),
                   "--repository-url", f"file://{self.origin}", "--claude-program", str(self.claude),
                   "--gh-program", str(self.gh), env={**self.env, **extra_env}, check_exit=False)

    def page(self, path):
        target = self.vault / path
        return target.read_text() if target.exists() else None

    def edit(self, path, text):
        (self.vault / path).write_text(text)

    def branches(self, prefix):
        output = run("git", "-C", str(self.origin), "for-each-ref", "--format=%(refname:short)",
                     f"refs/heads/{prefix}", env=self.env).stdout
        return [line for line in output.splitlines() if line]

    def show(self, ref, path):
        result = run("git", "-C", str(self.origin), "show", f"{ref}:{path}", env=self.env, check_exit=False)
        return result.stdout if result.returncode == 0 else None

    def gh_state(self):
        path = self.root / "gh.json"
        return json.loads(path.read_text()) if path.exists() else {"prs": []}

    def set_pr_state(self, state):
        data = self.gh_state()
        data["prs"][-1]["state"] = state
        (self.root / "gh.json").write_text(json.dumps(data))

    def merge_topic_into_main(self):
        topic = self.gh_state()["prs"][-1]["head"]
        run("git", "-C", str(self.upstream), "fetch", "-q", "origin", topic, env=self.env)
        run("git", "-C", str(self.upstream), "merge", "-q", "--no-edit", "FETCH_HEAD", env=self.env)
        run("git", "-C", str(self.upstream), "push", "-q", "origin", "main", env=self.env)


def test_cleaned_edit_becomes_a_pull_request_and_comes_back_after_merge():
    w = World()
    w.edit("docs/a.md", "line 1\nrough words #publish\nline 3\n")
    w.sync()
    result = w.cleanup()
    check("a cleanup run with one edit branch exits 0", result.returncode == 0, result.stderr)
    prs = w.gh_state()["prs"]
    check("the cleanup opens one pull request", len(prs) == 1, prs)
    topic = prs[0]["head"] if prs else ""
    check("the topic branch holds the cleaned page", w.show(topic, "docs/a.md") == "line 1\nCleaned words \nline 3\n",
          repr(w.show(topic, "docs/a.md")))
    check("the pull request links his raw edit", prs and "/compare/" in prs[0]["body"])
    answers = json.loads(w.show(w.branches("obsidian-edits-answers/")[0], "answers.json"))
    check("the answers say CLEANED with the pull request's link",
          answers["docs/a.md"]["state"] == "CLEANED" and "/pull/100" in answers["docs/a.md"]["message"], answers)
    check("the edit branch stays while the pull request is open", len(w.branches("obsidian-edits/")) == 1)
    w.cleanup()
    check("a second run while the pull request is open opens no other", len(w.gh_state()["prs"]) == 1)
    w.sync()
    check("the Mac keeps his page while the pull request is open", "rough words" in w.page("docs/a.md"))
    w.merge_topic_into_main()
    w.set_pr_state("MERGED")
    w.cleanup()
    check("after the merge the edit branch is deleted", w.branches("obsidian-edits/") == [])
    w.sync()
    check("after the merge the Mac's page takes main's cleaned version",
          w.page("docs/a.md") == "line 1\nCleaned words \nline 3\n", repr(w.page("docs/a.md")))


def test_declined_edit_comes_back_with_its_reason():
    w = World()
    w.edit("docs/a.md", "line 1\nrough words #publish\nline 3\n")
    w.sync()
    w.cleanup(FAKE_CLAUDE_MODE="decline")
    check("a declined edit opens no pull request", w.gh_state()["prs"] == [])
    check("a declined edit's branch is deleted at once", w.branches("obsidian-edits/") == [])
    w.sync()
    page = w.page("docs/a.md")
    check("the Mac shows the reason in a box and keeps his text",
          "contradicts the code" in page and "rough words" in page and "obsidian-sync-question" in page, page)
    w.edit("docs/a.md", page + "#keep-mine\n")
    w.sync()
    check("#keep-mine dismisses the box", "obsidian-sync-question" not in w.page("docs/a.md"))


def test_unusable_model_answer_is_a_question():
    w = World()
    w.edit("docs/a.md", "line 1\nrough #publish\nline 3\n")
    w.sync()
    result = w.cleanup(FAKE_CLAUDE_MODE="garbage")
    check("an unusable model answer makes the run exit 1 and say so", result.returncode == 1
          and "UNUSABLE MODEL ANSWER" in result.stderr, result.stderr)
    answers = json.loads(w.show(w.branches("obsidian-edits-answers/")[0], "answers.json"))
    check("a model answer that is not the JSON asked for becomes QUESTION",
          answers["docs/a.md"]["state"] == "QUESTION" and "no usable answer" in answers["docs/a.md"]["message"], answers)


def test_conflict_with_main_is_a_question_not_a_merge():
    w = World()
    w.edit("docs/a.md", "line 1\nline 2 mine #publish\nline 3\n")
    w.sync()
    w.write_upstream({"docs/a.md": "line 1\nline 2 main\nline 3\n"}, "main edits the same line")
    w.cleanup()
    answers = json.loads(w.show(w.branches("obsidian-edits-answers/")[0], "answers.json"))
    check("an edit that conflicts with main becomes QUESTION and opens no pull request",
          answers["docs/a.md"]["state"] == "QUESTION" and w.gh_state()["prs"] == [], answers)
    w.sync()
    page = w.page("docs/a.md")
    check("the Mac then shows his line and main's line between conflict markers",
          "line 2 mine" in page and "line 2 main" in page and "<<<<<<<" in page, page)


def test_delete_suggestion_goes_to_a_pull_request():
    w = World()
    w.edit("docs/b.md", "bee\n#delete\n")
    w.sync()
    w.cleanup()
    prs = w.gh_state()["prs"]
    check("a suggested deletion opens a pull request that removes the page",
          len(prs) == 1 and w.show(prs[0]["head"], "docs/b.md") is None, prs)


def test_closed_pull_request_becomes_declined_on_the_mac():
    w = World()
    w.edit("docs/a.md", "line 1\nrough words #publish\nline 3\n")
    w.sync()
    w.cleanup()
    w.set_pr_state("CLOSED")
    w.cleanup()
    answers = json.loads(w.show(w.branches("obsidian-edits-answers/")[0], "answers.json"))
    check("a closed pull request turns CLEANED into DECLINED and deletes the edit branch",
          answers["docs/a.md"]["state"] == "DECLINED" and w.branches("obsidian-edits/") == [], answers)


def test_failed_gh_exits_1_and_keeps_the_edit_branch():
    w = World()
    w.edit("docs/a.md", "line 1\nrough #publish\nline 3\n")
    w.sync()
    result = w.cleanup(FAKE_GH_FAIL="1")
    check("a failed gh call exits 1 and names the failure",
          result.returncode == 1 and "FAILED" in result.stderr, (result.returncode, result.stderr))
    check("a failed run deletes no edit branch", len(w.branches("obsidian-edits/")) == 1)


def test_claude_failure_is_a_run_failure_and_the_branch_is_retried_then_given_up():
    w = World()
    w.edit("docs/a.md", "line 1\nrough #publish\nline 3\n")
    w.sync()
    first = w.cleanup(FAKE_CLAUDE_MODE="fail")
    check("a claude that exits non-zero fails the run, naming the branch",
          first.returncode == 1 and "obsidian-edits/" in first.stderr, first.stderr)
    check("after one failed run the edit branch is kept and no answers are written",
          len(w.branches("obsidian-edits/")) == 1 and w.branches("obsidian-edits-answers/") == [])
    w.cleanup(FAKE_CLAUDE_MODE="fail")
    w.cleanup(FAKE_CLAUDE_MODE="fail")
    answers = json.loads(w.show(w.branches("obsidian-edits-answers/")[0], "answers.json"))
    check("after three failed runs the branch is given up with a QUESTION naming the failure",
          w.branches("obsidian-edits/") == [] and "gave up" in answers["docs/a.md"]["message"], answers)


def test_pr_create_failure_after_push_recovers_on_the_next_run():
    w = World()
    w.edit("docs/a.md", "line 1\nrough words #publish\nline 3\n")
    w.sync()
    failed = w.cleanup(FAKE_GH_FAIL_CREATE="1")
    check("a failed pull request creation fails the run", failed.returncode == 1, failed.stderr)
    again = w.cleanup()
    check("the next run pushes the topic again and opens the pull request",
          again.returncode == 0 and len(w.gh_state()["prs"]) == 1, (again.stderr, w.gh_state()))


def test_model_that_undoes_his_change_is_a_question_not_a_silent_loss():
    w = World()
    w.edit("docs/a.md", "line 1\nmine #publish\nline 3\n")
    w.sync()
    result = w.cleanup(FAKE_CLAUDE_MODE="same")
    answers = json.loads(w.show(w.branches("obsidian-edits-answers/")[0], "answers.json"))
    check("a cleaned page that undoes his change becomes QUESTION, opens no pull request and exits 1",
          result.returncode == 1 and w.gh_state()["prs"] == [] and answers["docs/a.md"]["state"] == "QUESTION"
          and "undone your change" in answers["docs/a.md"]["message"], (result.stderr, answers))
    w.sync()
    check("the Mac keeps his text with the question", "mine" in w.page("docs/a.md"), w.page("docs/a.md"))


def test_edit_already_on_main_lands_nothing_without_a_model_call():
    w = World()
    w.edit("docs/a.md", "line 1\nsame #publish\nline 3\n")
    w.sync()
    w.write_upstream({"docs/a.md": "line 1\nsame \nline 3\n"}, "main already has it")
    result = w.cleanup(FAKE_CLAUDE_MODE="fail")
    answers = json.loads(w.show(w.branches("obsidian-edits-answers/")[0], "answers.json"))
    check("an edit main already has lands nothing, calls no model and exits 0",
          result.returncode == 0 and "already on main" in answers["docs/a.md"]["message"]
          and w.branches("obsidian-edits/") == [], (result.stderr, answers))


def test_declined_after_the_mac_moved_on_still_keeps_main_newer_lines():
    w = World()
    w.edit("docs/a.md", "line 1 mine #publish\nline 2\nline 3\n")
    w.sync()
    w.write_upstream({"docs/a.md": "line 1\nline 2\nline 3 main\n"}, "main edits another line")
    w.sync()
    w.cleanup(FAKE_CLAUDE_MODE="decline")
    w.sync()
    page = w.page("docs/a.md")
    check("a declined page whose Mac copy moved on before the answer still shows main's newer line",
          "line 1 mine" in page and "line 3 main" in page, page)


def test_agent_instructions_page_is_not_reworded_by_the_model():
    w = World()
    w.write_upstream({".claude/skills/x/SKILL.md": "step one\n"}, "a skill")
    w.sync()
    w.edit(".claude/skills/x/SKILL.md", "step one\nrough step two #publish\n")
    w.sync()
    w.cleanup()
    prs = w.gh_state()["prs"]
    check("an agent-instructions page goes to the pull request as he wrote it",
          len(prs) == 1 and w.show(prs[0]["head"], ".claude/skills/x/SKILL.md") == "step one\nrough step two \n",
          prs and w.show(prs[0]["head"], ".claude/skills/x/SKILL.md"))


def test_rename_only_suggestion_is_handled():
    w = World()
    w.edit("docs/b.md", "bee\n#rename bee-page.md\n")
    w.sync()
    w.cleanup()
    prs = w.gh_state()["prs"]
    check("a rename with no text change opens a pull request that renames the page",
          len(prs) == 1 and w.show(prs[0]["head"], "docs/bee-page.md") is not None
          and w.show(prs[0]["head"], "docs/b.md") is None, prs)


def test_page_name_with_spaces_is_handled():
    w = World()
    w.write_upstream({"docs/My Notes.md": "line 1\n"}, "a page with spaces")
    w.sync()
    w.edit("docs/My Notes.md", "line 1\nrough words #publish\n")
    w.sync()
    w.cleanup()
    prs = w.gh_state()["prs"]
    check("a page whose name has spaces is cleaned into the pull request and named in its title",
          len(prs) == 1 and w.show(prs[0]["head"], "docs/My Notes.md") == "line 1\nCleaned words \n"
          and "My Notes.md" in prs[0]["body"], prs)


def main():
    for name, function in list(globals().items()):
        if name.startswith("test_"):
            function()
    if FAILURES:
        print(f"\n{len(FAILURES)} case(s) failed")
        return 1
    print("\nall cases passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
