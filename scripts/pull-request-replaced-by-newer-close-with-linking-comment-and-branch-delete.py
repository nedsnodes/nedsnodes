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
COMMENT = "Closed because [{title}]({url}) replaces it."
BRANCH_DELETE = ["api", "-X", "DELETE", "repos/{{owner}}/{{repo}}/git/refs/heads/{branch}"]
NOT_KIND_10 = ("It cannot be carried out as kind 10 of the walk check's no-answer table, so show the walk item to "
               "the user instead, with this line as its reason; a subagent reports this line to the agent that "
               "dispatched it.")
GH_FAILED_MESSAGE = ("FAILED: `gh {command}` exited {code} while {doing}, so {effect}. gh said: {said}\n"
                     "Run `gh auth status`; if it reports no login, tell the user gh is logged out on this machine.\n"
                     "Otherwise run this program again once with the same two pull requests; if it fails the same "
                     "way, show the walk item to the user with this line as its reason.")
NOTHING_DONE = "nothing has been closed or deleted"
CLOSED_NOT_DELETED = ("pull request {older} is closed with its comment but its branch {branch} is not deleted; "
                      "do not run this program again, since it now refuses a closed pull request: delete the branch "
                      "with `gh {delete}`")
SHAPE_REFUSAL = "REFUSED: `{words}` is not two pull requests, each a number or its link; nothing was done.\n{usage}"
SAME_REFUSAL = ("REFUSED: the older and the newer pull request are both {number}, and a pull request cannot replace "
                "itself; nothing was done. Give the older pull request first, then the newer one.")
OLDER_NOT_OPEN_REFUSAL = ("REFUSED: pull request {number} is {state}, not open, so there is nothing to close; nothing "
                          "was done.\nIf its branch {branch} is still on GitHub and the newer pull request replaces "
                          "it, delete the branch with `gh {delete}`.\nOtherwise do nothing more.")
CROSS_REPOSITORY_REFUSAL = ("REFUSED: pull request {number}'s branch is in another repository, where this program "
                            "cannot delete it; nothing was done. " + NOT_KIND_10)
NEWER_CLOSED_REFUSAL = ("REFUSED: pull request {newer} is closed without being merged, so it replaces nothing and "
                        "{older} stays open; nothing was done. " + NOT_KIND_10)
ORDER_REFUSAL = ("REFUSED: pull request {newer} was opened at {newer_at}, not after {older}, opened at {older_at}; "
                 "nothing was done.\nIf you gave the two the wrong way round, run this program again with the older "
                 "one first.\nOtherwise the pull request to close is the newer of the two, which kind 10 does not "
                 "cover. " + NOT_KIND_10)
DONE_LINE = "DONE: closed pull request {older} as replaced by {url}, and deleted its branch {branch}."


class Stop(Exception):
    def __init__(self, line, code):
        super().__init__(line)
        self.line, self.code = line, code


def run_gh(arguments):
    return subprocess.run(["gh", *arguments], capture_output=True, text=True)


def gh(runner, arguments, doing, effect=NOTHING_DONE):
    result = runner(arguments)
    if result.returncode:
        raise Stop(GH_FAILED_MESSAGE.format(command=" ".join(arguments), code=result.returncode, doing=doing,
                                            effect=effect, said=(result.stderr or result.stdout).strip()), 1)
    return result.stdout


def pull_request(runner, number):
    text = gh(runner, ["pr", "view", number, "--json", FIELDS], f"reading pull request {number}")
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        raise Stop(GH_FAILED_MESSAGE.format(command=f"pr view {number} --json {FIELDS}", code=0,
                                            doing=f"reading pull request {number}", effect=NOTHING_DONE,
                                            said=f"no JSON ({error}): {text.strip()[:200]}"), 1)


def branch_delete_words(branch):
    return [word.format(branch=branch) for word in BRANCH_DELETE]


def close_replaced(runner, older_word, newer_word):
    numbers = [NUMBER.fullmatch(word.strip()) for word in (older_word, newer_word)]
    if not all(numbers):
        raise Stop(SHAPE_REFUSAL.format(words=f"{older_word} {newer_word}", usage=USAGE), 2)
    older_number, newer_number = (match[1] for match in numbers)
    if older_number == newer_number:
        raise Stop(SAME_REFUSAL.format(number=older_number), 2)
    older, newer = pull_request(runner, older_number), pull_request(runner, newer_number)
    branch = older["headRefName"]
    if older["state"] != "OPEN":
        raise Stop(OLDER_NOT_OPEN_REFUSAL.format(number=older_number, state=older["state"].lower(), branch=branch,
                                                 delete=" ".join(branch_delete_words(branch))), 2)
    if older["isCrossRepository"]:
        raise Stop(CROSS_REPOSITORY_REFUSAL.format(number=older_number), 2)
    if newer["state"] not in ("OPEN", "MERGED"):
        raise Stop(NEWER_CLOSED_REFUSAL.format(newer=newer_number, older=older_number), 2)
    # ISO 8601 times in UTC, as gh prints them, sort as text.
    if newer["createdAt"] <= older["createdAt"]:
        raise Stop(ORDER_REFUSAL.format(newer=newer_number, newer_at=newer["createdAt"], older=older_number,
                                        older_at=older["createdAt"]), 2)
    gh(runner, ["pr", "close", older_number, "--comment", COMMENT.format(title=newer["title"], url=newer["url"])],
       f"closing pull request {older_number}")
    delete = branch_delete_words(branch)
    gh(runner, delete, f"deleting branch {branch}",
       CLOSED_NOT_DELETED.format(older=older_number, branch=branch, delete=" ".join(delete)))
    return DONE_LINE.format(older=older_number, url=newer["url"], branch=branch)


def main(argv, runner=run_gh):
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
