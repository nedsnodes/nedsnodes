#!/usr/bin/env python3
"""Tests for scripts/obsidian-copy-sync-on-mac.hack.py, each on scratch git repositories.

Run: python3 scripts/obsidian-copy-sync-on-mac.hack-test.py
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

PROGRAM = Path(__file__).resolve().with_name("obsidian-copy-sync-on-mac.hack.py")
FAILURES = []


def check(name, condition, detail=""):
    print(f"{'PASS' if condition else 'FAIL'}  {name}" + ("" if condition else f"  -- {detail}"))
    if not condition:
        FAILURES.append(name)


def run(*arguments, cwd=None, env=None, check_exit=True):
    result = subprocess.run(list(arguments), cwd=cwd, env=env, capture_output=True, text=True)
    if check_exit and result.returncode != 0:
        raise RuntimeError(f"{arguments} failed: {result.stderr}")
    return result


class World:
    """A bare origin, an upstream checkout that pushes to main, and the user's vault."""

    def __init__(self, root):
        self.root = Path(root)
        self.home = self.root / "home"
        self.home.mkdir()
        self.env = dict(os.environ, HOME=str(self.home), GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t", GIT_CONFIG_NOSYSTEM="1")
        self.origin = self.root / "origin.git"
        run("git", "init", "-q", "--bare", "-b", "main", str(self.origin), env=self.env)
        self.upstream = self.root / "upstream"
        run("git", "clone", "-q", str(self.origin), str(self.upstream), env=self.env)
        run("git", "-C", str(self.upstream), "checkout", "-q", "-b", "main", env=self.env)
        self.write_upstream({"docs/a.md": "line 1\nline 2\nline 3\n", "docs/b.md": "bee\n",
                             "docs/quotes.md": "Type #publish to send a page.\n", "scripts/x.py": "print(1)\n",
                             "cold-read-reviewer-test-cases/c.md": "case\n"}, "first")
        self.vault = self.root / "vault"
        result = self.program("setup", "--repository-url", f"file://{self.origin}")
        if result.returncode != 0:
            raise RuntimeError(result.stderr)

    def write_upstream(self, files, message, deletions=()):
        for path, text in files.items():
            target = self.upstream / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)
        for path in deletions:
            run("git", "-C", str(self.upstream), "rm", "-q", path, env=self.env)
        run("git", "-C", str(self.upstream), "add", "-A", env=self.env)
        run("git", "-C", str(self.upstream), "commit", "-q", "-m", message, env=self.env)
        run("git", "-C", str(self.upstream), "push", "-q", "origin", "main", env=self.env)

    def program(self, *arguments):
        return run(sys.executable, str(PROGRAM), *arguments, "--vault", str(self.vault),
                   env=self.env, check_exit=False)

    def sync(self):
        return self.program("sync", "--failures-only")

    def page(self, path):
        target = self.vault / path
        return target.read_text() if target.exists() else None

    def edit(self, path, text):
        (self.vault / path).write_text(text)

    def edit_branches(self):
        output = run("git", "-C", str(self.origin), "for-each-ref", "--format=%(refname:short)",
                     "refs/heads/obsidian-edits/", env=self.env).stdout
        return [line for line in output.splitlines() if line]

    def show(self, ref, path):
        result = run("git", "-C", str(self.origin), "show", f"{ref}:{path}", env=self.env, check_exit=False)
        return result.stdout if result.returncode == 0 else None

    def delete_branch(self, branch, answers=None):
        """Delete an edit branch the way the ned-box cleanup does: answers first, unless answers is False."""
        if answers is not False:
            pages = run("git", "-C", str(self.origin), "diff", "--name-only", f"{branch}^", branch, env=self.env).stdout.split()
            content = json.dumps(answers or {page: {"state": "CLEANED", "message": "tidied"} for page in pages})
            git = ["git", "-C", str(self.origin)]
            blob = subprocess.run(git + ["hash-object", "-w", "--stdin"], input=content, capture_output=True,
                                  text=True, env=self.env).stdout.strip()
            tree = subprocess.run(git + ["mktree"], input=f"100644 blob {blob}\tanswers.json\n", capture_output=True,
                                  text=True, env=self.env).stdout.strip()
            commit = run(*git, "commit-tree", tree, "-m", "answers", env=self.env).stdout.strip()
            stamp = branch.split("obsidian-edits/", 1)[1]
            run(*git, "update-ref", f"refs/heads/obsidian-edits-answers/{stamp}", commit, env=self.env)
        run("git", "-C", str(self.origin), "update-ref", "-d", f"refs/heads/{branch}", env=self.env)


def world():
    return World(tempfile.mkdtemp(prefix="obsidian-sync-test-"))


def test_setup_holds_only_markdown_pages():
    w = world()
    check("setup checks out the Markdown pages", w.page("docs/a.md") == "line 1\nline 2\nline 3\n")
    check("setup leaves out programs", w.page("scripts/x.py") is None)
    check("setup leaves out the cold-read test cases", w.page("cold-read-reviewer-test-cases/c.md") is None)
    check("setup writes Obsidian's link settings", (w.vault / ".obsidian" / "app.json").exists())
    check("setup refuses a vault that is not empty",
          w.program("setup", "--repository-url", f"file://{w.origin}").returncode == 1)


def test_untagged_edit_is_not_sent():
    w = world()
    w.edit("docs/a.md", "line 1\nmy draft\nline 3\n")
    result = w.sync()
    check("a pass with an untagged edit exits 0", result.returncode == 0, result.stderr)
    check("an untagged edit is not sent", w.edit_branches() == [])
    check("an untagged edit stays in the copy", w.page("docs/a.md") == "line 1\nmy draft\nline 3\n")


def test_publish_sends_the_page_without_its_tag():
    w = world()
    w.edit("docs/a.md", "line 1\nnew words #publish\nline 3\n")
    result = w.sync()
    branches = w.edit_branches()
    check("#publish pushes one edit branch", len(branches) == 1, (branches, result.stderr))
    sent = w.show(branches[0], "docs/a.md") if branches else None
    check("the sent page has the user's words and no tag", sent == "line 1\nnew words \nline 3\n", repr(sent))
    parent = run("git", "-C", str(w.origin), "rev-parse", f"{branches[0]}^", env=w.env).stdout.strip()
    main = run("git", "-C", str(w.origin), "rev-parse", "main", env=w.env).stdout.strip()
    check("the edit commit's parent is the copy's base on main", parent == main)
    check("the tag is taken out of the page in the copy", "#publish" not in w.page("docs/a.md"))
    check("the status page lists the sent page", "docs/a.md" in w.page("_obsidian-sync-status.md"))


def test_delete_sends_the_removal():
    w = world()
    w.edit("docs/b.md", "bee\n#delete\n")
    w.sync()
    branches = w.edit_branches()
    check("#delete pushes an edit branch whose commit removes the page",
          len(branches) == 1 and w.show(branches[0], "docs/b.md") is None, branches)


def test_a_tag_quoted_on_main_is_not_a_send():
    w = world()
    w.edit("docs/quotes.md", "Type #publish to send a page.\nMore text.\n")
    w.sync()
    check("a page that already quotes #publish on main is not sent for that quotation", w.edit_branches() == [])


def test_refresh_takes_main_for_untouched_pages_and_keeps_drafts():
    w = world()
    w.edit("docs/b.md", "my bee draft\n")
    w.write_upstream({"docs/a.md": "line 1\nline 2\nline 3 from main\n"}, "main edits a")
    w.sync()
    check("an untouched page takes main's version", w.page("docs/a.md") == "line 1\nline 2\nline 3 from main\n")
    check("a draft main did not change is kept", w.page("docs/b.md") == "my bee draft\n")


def test_draft_and_main_on_different_lines_merge():
    w = world()
    w.edit("docs/a.md", "line 1 mine\nline 2\nline 3\n")
    w.write_upstream({"docs/a.md": "line 1\nline 2\nline 3 main\n"}, "main edits a")
    w.sync()
    check("edits on different lines are combined", w.page("docs/a.md") == "line 1 mine\nline 2\nline 3 main\n",
          repr(w.page("docs/a.md")))


def test_conflict_gets_markers_and_a_box_and_is_not_sent():
    w = world()
    w.edit("docs/a.md", "line 1\nline 2 mine\nline 3\n")
    w.write_upstream({"docs/a.md": "line 1\nline 2 main\nline 3\n"}, "main edits a")
    w.sync()
    page = w.page("docs/a.md")
    check("a conflict is written with git's markers", "<<<<<<< yours" in page and ">>>>>>> main" in page, page)
    check("a conflict gets a sync-question box", "obsidian-sync-question start" in page)
    w.edit("docs/a.md", page + "#publish\n")
    w.sync()
    check("a page with conflict markers is not sent", w.edit_branches() == [])
    w.edit("docs/a.md", page.split("<<<<<<< yours")[0] + "line 2 both\nline 3\n")
    w.sync()
    check("the box goes once no conflict marker is left", "obsidian-sync-question" not in w.page("docs/a.md"),
          w.page("docs/a.md"))


def test_sent_page_takes_the_cleaned_version_when_its_branch_is_gone():
    w = world()
    w.edit("docs/a.md", "line 1\nrough words #publish\nline 3\n")
    w.sync()
    branch = w.edit_branches()[0]
    w.write_upstream({"docs/a.md": "line 1\nCleaned words.\nline 3\n"}, "cleanup lands")
    w.sync()
    check("while the edit branch exists, the sent page is not replaced", "rough words" in w.page("docs/a.md"),
          w.page("docs/a.md"))
    w.delete_branch(branch)
    w.write_upstream({"docs/b.md": "bee 2\n"}, "main moves again")
    w.sync()
    check("once the branch is gone, the sent page takes main's cleaned version",
          w.page("docs/a.md") == "line 1\nCleaned words.\nline 3\n", repr(w.page("docs/a.md")))


def test_page_edited_after_sending_gets_a_question():
    w = world()
    w.edit("docs/a.md", "line 1\nrough #publish\nline 3\n")
    w.sync()
    branch = w.edit_branches()[0]
    w.edit("docs/a.md", "line 1\nrough\nline 3\nan afterthought\n")
    w.delete_branch(branch)
    w.write_upstream({"docs/a.md": "line 1\nCleaned.\nline 3\n"}, "cleanup lands")
    w.sync()
    page = w.page("docs/a.md")
    check("a page edited after sending gets a question box", "obsidian-sync-question start" in page, page)
    check("the box shows the line changed since sending", "+an afterthought" in page, page)
    check("the box's own answer words are not read as an answer", "an afterthought" in page)
    w.edit("docs/a.md", page + "#take-cleaned\n")
    w.sync()
    check("#take-cleaned takes main's version", w.page("docs/a.md") == "line 1\nCleaned.\nline 3\n",
          repr(w.page("docs/a.md")))


def test_page_still_waiting_is_not_sent_again_after_main_moves():
    w = world()
    w.edit("docs/a.md", "line 1\nfirst #publish\nline 3\n")
    w.sync()
    w.write_upstream({"docs/b.md": "bee 2\n"}, "main moves")
    w.sync()
    w.edit("docs/a.md", "line 1\nfirst, again #publish\nline 3\n")
    w.sync()
    check("a page whose earlier send still waits is not sent again after main moved",
          len(w.edit_branches()) == 1 and "still waiting" in w.page("_obsidian-sync-status.md"),
          (w.edit_branches(), w.page("_obsidian-sync-status.md")))


def test_typing_during_a_refresh_is_not_lost():
    w = world()
    w.edit("docs/b.md", "my draft\n")
    w.write_upstream({"docs/a.md": "line 1\nline 2\nline 3 main\n"}, "main moves")
    w.env["OBSIDIAN_SYNC_TEST_EDIT_DURING_REFRESH"] = "docs/b.md=my draft, typed during the pass\n"
    result = w.sync()
    del w.env["OBSIDIAN_SYNC_TEST_EDIT_DURING_REFRESH"]
    check("a pass whose pages change under it exits 0", result.returncode == 0, result.stderr)
    check("what was typed during the pass is kept", w.page("docs/b.md") == "my draft, typed during the pass\n",
          repr(w.page("docs/b.md")))
    check("that pass refreshes nothing and says so", w.page("docs/a.md") == "line 1\nline 2\nline 3\n"
          and "Not refreshed" in w.page("_obsidian-sync-status.md"), w.page("_obsidian-sync-status.md"))
    w.sync()
    check("the next pass refreshes and still keeps the typing",
          w.page("docs/a.md") == "line 1\nline 2\nline 3 main\n"
          and w.page("docs/b.md") == "my draft, typed during the pass\n")


def test_page_whose_branch_vanished_without_answers_is_kept_with_a_box():
    w = world()
    w.edit("docs/a.md", "line 1\nmine #publish\nline 3\n")
    w.sync()
    w.delete_branch(w.edit_branches()[0], answers=False)
    w.sync()
    page = w.page("docs/a.md")
    check("a sent page whose branch is gone with no answers keeps his text and says so",
          "mine" in page and "without saying what it decided" in page, page)


def test_declined_page_is_combined_with_main_newer_changes():
    w = world()
    w.edit("docs/a.md", "line 1 mine #publish\nline 2\nline 3\n")
    w.sync()
    branch = w.edit_branches()[0]
    w.write_upstream({"docs/a.md": "line 1\nline 2\nline 3 main\n"}, "main edits another line")
    w.delete_branch(branch, answers={"docs/a.md": {"state": "DECLINED", "message": "no"}})
    w.sync()
    page = w.page("docs/a.md")
    check("a declined page keeps his line and takes main's newer line on another line",
          "line 1 mine" in page and "line 3 main" in page and "DECLINED" in page, page)


def test_failed_fetch_exits_1_and_says_so_on_the_status_page():
    w = world()
    run("git", "-C", str(w.vault), "remote", "set-url", "origin", str(w.root / "no-such-origin.git"), env=w.env)
    result = w.sync()
    check("a failed fetch exits 1", result.returncode == 1, result.returncode)
    check("a failed fetch is written to the status page", "FAILED" in (w.page("_obsidian-sync-status.md") or ""))


def test_sync_without_setup_fails():
    w = world()
    result = run(sys.executable, str(PROGRAM), "sync", "--vault", str(w.root / "nowhere"), env=w.env,
                 check_exit=False)
    check("sync on a folder setup did not make exits 1 and says to run setup",
          result.returncode == 1 and "setup" in result.stderr, result.stderr)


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
