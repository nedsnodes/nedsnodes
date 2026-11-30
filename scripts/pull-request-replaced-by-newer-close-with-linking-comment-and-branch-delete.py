#!/usr/bin/env python3
"""Close a pull request that a newer one replaces, with a comment linking the newer one, and delete its branch.

Usage: pull-request-replaced-by-newer-close-with-linking-comment-and-branch-delete.py <older> <newer>

Each of <older> and <newer> is a pull request number or its github.com link. Whether the newer pull request
replaces the older is the agent's judgement; this program checks what GitHub can say: the older is open and its
branch is in this repository, and the newer is open or merged and was opened after the older. It then closes the
older with a comment naming the newer by its title and link, and deletes the older's branch on GitHub.

This is how kind 10 of the walk check program's no-answer table is carried out.

Exit codes: 0 closed and branch deleted; 1 FAILED, a gh call failed; 2 REFUSED, GitHub's answers do not allow it.
"""

import json
import re
import subprocess
import sys

USAGE = __doc__.split("\n\n")[1]
NUMBER = re.compile(r"(?:https://github\.com/[^/\s]+/[^/\s]+/pull/)?(\d+)/?")
FIELDS = "number,title,url,state,createdAt,headRefName,isCrossRepository"
BRANCH_ALREADY_GONE = "Reference does not exist"
COMMENT = "Closed because [{title}]({url}) replaces it."
BRANCH_DELETE = ["api", "-X", "DELETE", "repos/{{owner}}/{{repo}}/git/refs/heads/{branch}"]
WALK_CHECK = ("nn-systems/skills/walk-me-through/"
              "walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py")
NOT_KIND_10 = ("Closing pull request {older} therefore cannot settle without the user as kind 10 of the no-answer "
               "table in " + WALK_CHECK + ".\n"
               "A subagent passes the REFUSED line to the agent that dispatched it, and does neither step below.\n"
               "If the close came from an approval-walk item, present that approval-walk item to the user for his "
               "answer, giving the REFUSED line above as the reason it did not settle without him.\n"
               "Otherwise leave pull request {older} open, and tell whoever asked for the close, or the user if you "
               "chose it yourself, the REFUSED line above.")
GH_FAILED_MESSAGE = ("FAILED: `gh {command}` exited {code} while {doing}, so nothing has been closed or deleted. "
                     "gh said: {said}\n"
                     "If gh said it is not logged in, tell the user gh is logged out on the machine you are on, "
                     "naming it.\n"
                     "Otherwise run this program again once with the same two pull requests, {older} then {newer}; "
                     "if it fails again, treat the FAILED line that run prints as the reason the close did not "
                     "settle: present the approval-walk item that proposed it to the user for his answer, or, "
                     "outside an approval-walk, tell whoever asked for the close. A subagent passes the FAILED line "
                     "to the agent that dispatched it.")
BRANCH_DELETE_FAILED_MESSAGE = (
    "FAILED: pull request {older} is closed with its comment linking pull request {newer}, but deleting its "
    "branch {branch} with `gh {delete}` exited {code}. gh said: {said}\n"
    "Do not run this program again: it refuses a pull request that is already closed.\n"
    "Run `gh {delete}` once yourself, from a checkout of this repository, so that gh fills in {{owner}} and "
    "{{repo}}; if it fails again, tell the user that branch {branch} of closed pull request {older} could not be "
    "deleted, with what gh said, so that he can delete it on GitHub. A subagent tells the agent that "
    "dispatched it instead.")
SHAPE_REFUSAL = ("REFUSED: `{words}` is not two pull requests, each a number or its link; nothing was done. Give the "
                 "pull request to close first, then the newer one that replaces it.\n{usage}")
SAME_REFUSAL = ("REFUSED: the pull request to close and the newer one that replaces it are both pull request "
                "{number}, and a pull request cannot replace itself; nothing was done. Give the pull request to "
                "close first, then the newer one that replaces it.")
OLDER_NOT_OPEN_REFUSAL = ("REFUSED: pull request {number}, the one to close, is already {state}, so there is "
                          "nothing to close; nothing was done.\n"
                          "If its branch {branch} is still on GitHub and pull request {newer} replaces pull "
                          "request {number}, delete the branch with `gh {delete}`, run from a checkout of this "
                          "repository.\n"
                          "Otherwise do nothing more.")
CROSS_REPOSITORY_REFUSAL = ("REFUSED: pull request {older}'s branch is in another repository, where this program "
                            "cannot delete it; nothing was done.\n" + NOT_KIND_10)
NEWER_CLOSED_REFUSAL = ("REFUSED: pull request {newer} is closed without being merged, so it replaces nothing and "
                        "pull request {older} stays open; nothing was done.\n" + NOT_KIND_10)
ORDER_REFUSAL = ("REFUSED: you gave pull request {older}, opened at {older_at}, as the one to close and pull request "
                 "{newer}, opened at {newer_at}, as the newer one that replaces it, but {newer} was not opened after "
                 "{older}; nothing was done.\n"
                 "If you meant to close {newer}, run this program again with {newer} first, then {older}.\n"
                 "Otherwise kind 10 covers only closing the older of two pull requests. " + NOT_KIND_10)
DONE_LINE = "DONE: closed pull request {older} as replaced by {url}, and deleted its branch {branch}."


class Stop(Exception):
    def __init__(self, line, code):
        super().__init__(line)
        self.line, self.code = line, code


def run_gh(arguments):
    return subprocess.run(["gh", *arguments], capture_output=True, text=True)


def said(result):
    return (result.stderr or result.stdout).strip()


def gh(runner, arguments, doing, pair):
    result = runner(arguments)
    if result.returncode:
        raise Stop(GH_FAILED_MESSAGE.format(command=" ".join(arguments), code=result.returncode, doing=doing,
                                            said=said(result), older=pair[0], newer=pair[1]), 1)
    return result.stdout


def pull_request(runner, number, pair):
    text = gh(runner, ["pr", "view", number, "--json", FIELDS], f"reading pull request {number}", pair)
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        raise Stop(GH_FAILED_MESSAGE.format(command=f"pr view {number} --json {FIELDS}", code=0,
                                            doing=f"reading pull request {number}", older=pair[0], newer=pair[1],
                                            said=f"no JSON ({error}): {text.strip()[:200]}"), 1)


def branch_delete_words(branch):
    return [word.format(branch=branch) for word in BRANCH_DELETE]


def close_replaced(runner, older_word, newer_word):
    numbers = [NUMBER.fullmatch(word.strip()) for word in (older_word, newer_word)]
    if not all(numbers):
        raise Stop(SHAPE_REFUSAL.format(words=f"{older_word} {newer_word}", usage=USAGE), 2)
    pair = older_number, newer_number = tuple(match[1] for match in numbers)
    if older_number == newer_number:
        raise Stop(SAME_REFUSAL.format(number=older_number), 2)
    older, newer = pull_request(runner, older_number, pair), pull_request(runner, newer_number, pair)
    branch = older["headRefName"]
    delete = branch_delete_words(branch)
    if older["state"] != "OPEN":
        raise Stop(OLDER_NOT_OPEN_REFUSAL.format(number=older_number, state=older["state"].lower(), branch=branch,
                                                 newer=newer_number, delete=" ".join(delete)), 2)
    if older["isCrossRepository"]:
        raise Stop(CROSS_REPOSITORY_REFUSAL.format(older=older_number), 2)
    if newer["state"] not in ("OPEN", "MERGED"):
        raise Stop(NEWER_CLOSED_REFUSAL.format(newer=newer_number, older=older_number), 2)
    # ISO 8601 times in UTC, as gh prints them, sort as text.
    if newer["createdAt"] <= older["createdAt"]:
        raise Stop(ORDER_REFUSAL.format(newer=newer_number, newer_at=newer["createdAt"], older=older_number,
                                        older_at=older["createdAt"]), 2)
    gh(runner, ["pr", "close", older_number, "--comment", COMMENT.format(title=newer["title"], url=newer["url"])],
       f"closing pull request {older_number}", pair)
    result = runner(delete)
    # GitHub may already have deleted the branch on close, when the repository deletes head branches itself.
    if result.returncode and BRANCH_ALREADY_GONE not in said(result):
        raise Stop(BRANCH_DELETE_FAILED_MESSAGE.format(older=older_number, newer=newer_number, branch=branch,
                                                       delete=" ".join(delete), code=result.returncode,
                                                       said=said(result)), 1)
    return DONE_LINE.format(older=older_number, url=newer["url"], branch=branch)


def main(argv, runner=run_gh):
    if argv in (["--help"], ["-h"]):
        print(__doc__)
        return 0
    if len(argv) != 2:
        print(SHAPE_REFUSAL.format(words=" ".join(argv), usage=USAGE), file=sys.stderr)
        return 2
    try:
        print(close_replaced(runner, *argv))
    except Stop as stop:
        print(stop.line, file=sys.stderr)
        return stop.code
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
