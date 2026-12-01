#!/usr/bin/env python3
"""Keep the user's Obsidian copy of the repository's Markdown files in step with main, and send the pages he tags.

Usage:
  scripts/obsidian-copy-sync-on-mac.hack.py setup [--vault DIR] [--repository-url URL]
  scripts/obsidian-copy-sync-on-mac.hack.py sync  [--vault DIR] [--failures-only]

The copy is a separate, sparse, partial clone that holds only the tracked `.md` files (default
`~/nedsnodes-obsidian`), with its HEAD detached at the commit of main it was last refreshed to (the
copy's base). Obsidian opens it as a vault. The user's unsent edits are uncommitted changes in it.

WHAT `sync` DOES, in one pass:
  1. Answers: a page carrying a sync-question box and the user's answer tag is settled:
     `#take-cleaned` replaces the page with main's version; `#keep-mine` keeps his text and drops
     the box. A conflict box goes once no conflict marker is left on the page.
  2. Send: each changed or new page whose text gained `#publish`, `#delete` or `#rename <new name>`
     since the base becomes one commit, parented on the base, pushed to the branch
     `obsidian-edits/<UTC time>`. The tag is taken out of the page in the copy and in the commit.
     `#delete` sends the page's removal; `#rename` sends the page with the suggested name in the
     commit message. All three are suggestions for the cleanup on ned-box, which may decline them.
     A page that still holds conflict markers is not sent, nor is a page whose earlier send still
     waits after main has moved, since its text would undo main's newer changes; the status page says why.
  3. Refresh, when main has moved or a sent page's edit branch is gone: every page the user has not changed takes main's version. A
     changed page main did not change is kept. A changed page main also changed is merged with
     `git merge-file` (base, his text, main); a merge that conflicts is written with git's conflict
     markers and a box that explains them. A sent page is left alone while its edit branch is on the
     remote, since main may not yet hold its cleaned version. Once the branch is gone from the remote,
     because the cleanup has finished with it: when the cleanup's answers (branch
     `obsidian-edits-answers/<same time>`) say it did not land the page, the page keeps his text with a
     box giving the reason; otherwise it takes main's version when he has not edited it
     since sending, and otherwise gets a box showing the lines he changed since then and asking
     `#take-cleaned` or `#keep-mine`.
  4. Status: `_obsidian-sync-status.md` at the vault's top, which git does not track, says when the
     pass ran, what it sent, which pages have open boxes, and any failure.

WHAT IT DOES NOT DO OR HANDLE. It never writes to main, never commits on a branch other than a new
`obsidian-edits/` one, and never deletes a remote branch. It handles only `.md` pages. It does not
follow a rename or deletion the user makes in Finder or Obsidian rather than by tag: a page deleted
that way is restored at the next refresh, from main. It does not clean up anything: the cleanup
program on ned-box does that. Two passes at once are refused by a lock file.

TYPING DURING A PASS. The refresh reads every changed page, works out what to write, then reads
them all again just before the backup and again just before the checkout; when any page differs, it
refreshes nothing this pass and says so on the status page. After a send, the tag is taken out of the
page as it is then, not as it was first read. What can still be lost is what Obsidian saves in the
few milliseconds between the last reading and the checkout.

HOW IT CAN FAIL, AND WHAT IT CAN HARM. A git command that fails (no network, a rejected push) stops
the pass with exit 1 and a line in the status page; nothing is half-done that the next pass cannot
redo, because a page's tag is removed only after its push succeeded, and the refresh writes the
user's pages back only after copying every changed page to
`~/.local/state/nedsnodes/obsidian-sync-backups/<UTC time>/`. If the pass dies between the checkout
and the write-back, his text is in that backup folder, and the status page names it. A wrong merge by
`git merge-file` can only produce conflict markers or a combined text; his own text is in the backup.

Exit codes: 0 the pass finished, 1 it failed (the reason is printed and written to the status page).
"""

import argparse
import datetime
import difflib
import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_VAULT = Path.home() / "nedsnodes-obsidian"
DEFAULT_REPOSITORY_URL = "https://github.com/nedsnodes/nedsnodes.git"
BACKUP_ROOT = Path.home() / ".local" / "state" / "nedsnodes" / "obsidian-sync-backups"
REMOTE = "origin"
MAIN = "main"
EDIT_BRANCH_PREFIX = "obsidian-edits/"
ANSWERS_BRANCH_PREFIX = "obsidian-edits-answers/"
STATUS_PAGE = "_obsidian-sync-status.md"
STATE_FILE_NAME = "obsidian-sync-state.json"
LOCK_FILE_NAME = "obsidian-sync.lock"
SPARSE_PATTERNS = ["*.md", "!/cold-read-reviewer-test-cases/**", "!/nn-queue/archived/**"]
OBSIDIAN_SETTINGS = {"useMarkdownLinks": True, "newLinkFormat": "relative", "alwaysUpdateLinks": False}

SEND_TAG = re.compile(r"(?<![\w#/])#(publish|delete|rename)\b[ \t]*([^\s#]*)")
ANSWER_TAG = re.compile(r"(?<![\w#/])#(take-cleaned|keep-mine)\b")
CONFLICT_MARKER = re.compile(r"^(<{7}|={7}|>{7})( |$)", re.MULTILINE)
BOX_START = "<!-- obsidian-sync-question start -->"
BOX_END = "<!-- obsidian-sync-question end -->"
BOX = re.compile(re.escape(BOX_START) + r".*?" + re.escape(BOX_END) + r"\n?", re.DOTALL)


class SyncFailed(Exception):
    pass


def git(vault, *arguments, input_bytes=None, env=None, check=True):
    result = subprocess.run(["git", "-C", str(vault), *arguments], input=input_bytes,
                            capture_output=True, env=env)
    if check and result.returncode != 0:
        raise SyncFailed(f"git {' '.join(arguments)} failed (exit {result.returncode}): "
                         f"{result.stderr.decode(errors='replace').strip()}")
    return result


def git_text(vault, *arguments):
    return git(vault, *arguments).stdout.decode().strip()


def file_at(vault, commit, path):
    """The page's text at the commit, or None when the commit has no such page."""
    result = git(vault, "show", f"{commit}:{path}", check=False)
    return result.stdout.decode() if result.returncode == 0 else None


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def utc_stamp():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H-%M-%SZ")


def strip_box(text):
    return BOX.sub("", text)


def send_tags(text):
    return [(m.group(1), m.group(2)) for m in SEND_TAG.finditer(strip_box(text))]


def without_send_tags(text):
    return SEND_TAG.sub("", text)


def without_new_send_tags(text, base_text):
    """The text with each send tag taken out that the base text lacks, so a page that quotes a tag
    on main, such as this program's own documentation, keeps its quotation."""
    old = send_tags(base_text)
    return SEND_TAG.sub(lambda m: m.group(0) if (m.group(1), m.group(2)) in old else "", text)


def box(lines):
    body = "\n".join(f"> {line}" if line else ">" for line in lines)
    return f"{BOX_START}\n> [!question] Sync question\n{body}\n{BOX_END}\n"


def diff_lines(old, new):
    return [line.rstrip("\n") for line in difflib.unified_diff(
        old.splitlines(True), new.splitlines(True), "sent", "now", n=1)][2:]


def read_state(vault):
    path = Path(vault) / ".git" / STATE_FILE_NAME
    if not path.exists():
        return {"base": None, "sent": {}}
    return json.loads(path.read_text())


def write_state(vault, state):
    path = Path(vault) / ".git" / STATE_FILE_NAME
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, indent=2, sort_keys=True))
    temporary.replace(path)


def changed_pages(vault):
    """Each `.md` page that differs from HEAD, untracked new pages included: {path: text or None}."""
    output = git(vault, "status", "--porcelain=v1", "-z", "--untracked-files=all").stdout.decode()
    pages = {}
    for entry in output.split("\0"):
        if len(entry) < 4:
            continue
        path = entry[3:]
        if not path.endswith(".md") or path == STATUS_PAGE:
            continue
        full = Path(vault) / path
        pages[path] = full.read_text() if full.exists() else None
    return pages


def remote_branch_exists(vault, branch):
    result = git(vault, "ls-remote", "--heads", REMOTE, branch, check=False)
    if result.returncode != 0:
        raise SyncFailed(f"git ls-remote failed: {result.stderr.decode(errors='replace').strip()}")
    return bool(result.stdout.strip())


def cleanup_outcome(vault, branch, path, cache):
    """What the ned-box cleanup, scripts/obsidian-edits-cleanup-on-ned-box.hack.py, decided for the page:
    {"state": CLEANED, QUESTION or DECLINED, "message": ...}, or None when it wrote no answers."""
    answers_branch = ANSWERS_BRANCH_PREFIX + branch[len(EDIT_BRANCH_PREFIX):]
    if answers_branch not in cache:
        cache[answers_branch] = {}
        if remote_branch_exists(vault, answers_branch):
            git(vault, "fetch", "--quiet", REMOTE, f"refs/heads/{answers_branch}")
            shown = git(vault, "show", "FETCH_HEAD:answers.json", check=False)
            if shown.returncode == 0:
                try:
                    cache[answers_branch] = json.loads(shown.stdout.decode())
                except json.JSONDecodeError:
                    raise SyncFailed(f"the cleanup's answers on {answers_branch} are not valid JSON")
    return cache[answers_branch].get(path)


def settle_answers(vault, state, pages, report):
    for path, text in list(pages.items()):
        if text is None or BOX_START not in text:
            continue
        answers = [m.group(1) for m in ANSWER_TAG.finditer(strip_box(text))]
        full = Path(vault) / path
        if "take-cleaned" in answers:
            main_text = file_at(vault, "HEAD", path)
            if main_text is None:
                full.unlink()
            else:
                full.write_text(main_text)
            state["sent"].pop(path, None)
            report["settled"].append(f"{path}: took main's version")
        elif "keep-mine" in answers:
            full.write_text(ANSWER_TAG.sub("", strip_box(text)))
            state["sent"].pop(path, None)
            report["settled"].append(f"{path}: kept your text")
        elif "conflict" in text.split(BOX_END)[0] and not CONFLICT_MARKER.search(strip_box(text)):
            full.write_text(strip_box(text))
            report["settled"].append(f"{path}: conflict resolved")


def send_tagged_pages(vault, state, pages, report):
    base = state["base"]
    to_send = {}
    for path, text in pages.items():
        if text is None:
            continue
        base_text = file_at(vault, base, path) or ""
        tags = [tag for tag in send_tags(text) if tag not in send_tags(base_text)]
        if not tags:
            continue
        if path in state["sent"] and state["sent"][path]["base"] != base:
            report["refused"].append(f"{path}: an earlier send of this page is still waiting for the cleanup; "
                                     "publish again once its cleaned version reaches your copy")
            continue
        if CONFLICT_MARKER.search(strip_box(text)):
            report["refused"].append(f"{path}: still holds conflict markers; resolve them, then publish again")
            continue
        to_send[path] = (tags, without_new_send_tags(strip_box(text), base_text), text, base_text)
    if not to_send:
        return
    index = Path(vault) / ".git" / "obsidian-sync-index"
    env = dict(os.environ, GIT_INDEX_FILE=str(index))
    git(vault, "read-tree", base, env=env)
    message = ["Suggested edits from the user's Obsidian copy", ""]
    for path, (tags, content, _, _) in sorted(to_send.items()):
        kinds = {kind for kind, _ in tags}
        if "delete" in kinds:
            git(vault, "update-index", "--force-remove", path, env=env)
            message.append(f"delete suggested: {path}")
            continue
        blob = git(vault, "hash-object", "-w", "--stdin", input_bytes=content.encode()).stdout.decode().strip()
        git(vault, "update-index", "--add", "--cacheinfo", f"100644,{blob},{path}", env=env)
        renames = [argument for kind, argument in tags if kind == "rename"]
        if renames:
            message.append(f"rename suggested: {path} -> {renames[0] or '(no name given)'}")
        else:
            message.append(f"publish: {path}")
    tree = git(vault, "write-tree", env=env).stdout.decode().strip()
    index.unlink(missing_ok=True)
    commit = git(vault, "commit-tree", tree, "-p", base, "-m", "\n".join(message)).stdout.decode().strip()
    branch = EDIT_BRANCH_PREFIX + utc_stamp()
    git(vault, "push", REMOTE, f"{commit}:refs/heads/{branch}")
    for path, (tags, content, read_text, base_text) in to_send.items():
        full = Path(vault) / path
        now = full.read_text() if full.exists() else None
        if now == read_text:
            full.write_text(content)
        elif now is not None:
            # He typed while the push ran: take the tags out of what is there now, not the older reading.
            full.write_text(without_new_send_tags(now, base_text))
        state["sent"][path] = {"branch": branch, "content_sha": sha(content), "base": base}
        report["sent"].append(f"{path} -> {branch}")


def refresh(vault, state, report):
    base = state["base"]
    main = git_text(vault, "rev-parse", f"{REMOTE}/{MAIN}")
    if main == base and not any(not remote_branch_exists(vault, sent["branch"]) for sent in state["sent"].values()):
        return
    pages = changed_pages(vault)
    write_back, finished_sends, questions, outcomes = {}, [], [], {}
    for path, text in pages.items():
        base_text = file_at(vault, base, path)
        main_text = file_at(vault, main, path)
        sent = state["sent"].get(path)
        if text is None:
            continue
        if sent and remote_branch_exists(vault, sent["branch"]):
            write_back[path] = text
            continue
        outcome = cleanup_outcome(vault, sent["branch"], path, outcomes) if sent else None
        if sent and outcome is None:
            outcome = {"state": "UNKNOWN", "message": "the cleanup finished with this page without saying what it decided"}
        if outcome and outcome.get("state") != "CLEANED":
            mine = strip_box(text)
            # His text was written on the base of his send, not on the copy's base, which may have moved since.
            written_on = file_at(vault, sent["base"], path) if sent else base_text
            merged, conflicted = (mine, False) if written_on == main_text else \
                merge_three_ways(written_on or "", mine, main_text or "")
            reason = " ".join(str(outcome.get("message") or "no reason given").replace(BOX_START, "").replace(BOX_END, "").split())[:500]
            lines = [f"The cleanup on ned-box did not land this edit ({outcome.get('state')}): {reason}", "",
                     "Your text is still here as an unsent draft, combined with main's newer changes:",
                     "change it and #publish again, or type #keep-mine to dismiss this box."]
            if conflicted:
                lines += ["", "Main changed some of the same lines: between the `<<<<<<<` and `>>>>>>>` lines below,",
                          "the first part is yours and the second is main's. Settle them before you publish again."]
            write_back[path] = box(lines) + merged
            finished_sends.append(path)
            questions.append(path)
            continue
        if sent:
            if sha(strip_box(text)) == sent["content_sha"]:
                finished_sends.append(path)
                continue
            sent_text = file_at(vault, sent["branch"], path) or ""
            write_back[path] = box([
                "The cleaned version of this page is now on main, but you edited the page after you sent it.",
                "Lines you changed since you sent it:", "", "```diff",
                *diff_lines(without_send_tags(sent_text), strip_box(text)), "```", "",
                "Type #take-cleaned to take main's version (your text is kept in the backup folder),",
                "or #keep-mine to keep your text as an unsent draft.",
            ]) + strip_box(text)
            questions.append(path)
            continue
        if base_text == main_text:
            write_back[path] = text
            continue
        merged, conflicted = merge_three_ways(base_text or "", strip_box(text), main_text or "")
        if conflicted:
            write_back[path] = box([
                "Main changed this page while you were editing it, and git could not combine the two (a conflict).",
                "Between the `<<<<<<<` and `>>>>>>>` lines below, the first part is yours and the second is main's.",
                "Edit them into what you want and delete the three marker lines; this box then goes by itself.",
            ]) + merged
            questions.append(path)
        else:
            write_back[path] = (box_of(text) or "") + merged
    test_edit = os.environ.get("OBSIDIAN_SYNC_TEST_EDIT_DURING_REFRESH")
    if test_edit:
        edited_path, _, edited_text = test_edit.partition("=")
        (Path(vault) / edited_path).write_text(edited_text)
    if changed_pages(vault) != pages:
        report["deferred"] = "a page changed while this pass was working; the refresh waits for the next pass"
        return
    backup = BACKUP_ROOT / utc_stamp()
    for path, text in pages.items():
        if text is not None:
            target = backup / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)
    report["backup"] = str(backup) if pages else None
    if changed_pages(vault) != pages:
        report["deferred"] = "a page changed while this pass was working; the refresh waits for the next pass"
        return
    git(vault, "checkout", "-f", "--detach", main)
    for path, text in write_back.items():
        target = Path(vault) / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    for path in finished_sends:
        state["sent"].pop(path, None)
    report["questions"] += questions
    state["base"] = main
    report["refreshed_to"] = main


def box_of(text):
    match = BOX.search(text)
    return match.group(0) if match else None


def merge_three_ways(base_text, ours, theirs):
    with tempfile.TemporaryDirectory() as directory:
        paths = []
        for name, content in (("yours", ours), ("base", base_text), ("main", theirs)):
            path = Path(directory) / name
            path.write_text(content)
            paths.append(str(path))
        result = subprocess.run(["git", "merge-file", "-p", "-L", "yours", "-L", "base", "-L", "main", *paths],
                                capture_output=True)
        if result.returncode < 0 or result.returncode > 127:
            raise SyncFailed(f"git merge-file failed: {result.stderr.decode(errors='replace').strip()}")
        return result.stdout.decode(), result.returncode > 0


def write_status(vault, report, failure=None):
    lines = [f"# Obsidian sync status", "", f"Last pass: {report['when']}"]
    if failure:
        lines += ["", f"**FAILED:** {failure}"]
    for title, key in (("Sent", "sent"), ("Not sent", "refused"), ("Settled", "settled"),
                       ("Pages with a sync question for you", "questions")):
        if report[key]:
            lines += ["", f"## {title}", *[f"- {item}" for item in report[key]]]
    if report.get("deferred"):
        lines += ["", f"Not refreshed: {report['deferred']}."]
    if report.get("refreshed_to"):
        lines += ["", f"Refreshed to main {report['refreshed_to'][:9]}."]
    if report.get("backup"):
        lines += [f"Your changed pages were copied to {report['backup']} first."]
    (Path(vault) / STATUS_PAGE).write_text("\n".join(lines) + "\n")


def sync(vault, failures_only):
    vault = Path(vault).expanduser()
    if not (vault / ".git").is_dir():
        raise SyncFailed(f"{vault} is not a copy made by `setup`; run setup first")
    lock = open(vault / ".git" / LOCK_FILE_NAME, "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SyncFailed("another sync pass is running; this one did nothing")
    report = {"when": utc_stamp(), "sent": [], "refused": [], "settled": [], "questions": []}
    state = read_state(vault)
    try:
        if state["base"] is None:
            state["base"] = git_text(vault, "rev-parse", "HEAD")
        git(vault, "fetch", "--quiet", REMOTE, MAIN)
        settle_answers(vault, state, changed_pages(vault), report)
        write_state(vault, state)
        send_tagged_pages(vault, state, changed_pages(vault), report)
        write_state(vault, state)
        refresh(vault, state, report)
        write_state(vault, state)
    except SyncFailed as failure:
        write_status(vault, report, str(failure))
        raise
    write_status(vault, report)
    if not failures_only or report["refused"]:
        print(json.dumps(report, indent=2))


def setup(vault, repository_url):
    vault = Path(vault).expanduser()
    if vault.exists() and any(vault.iterdir()):
        raise SyncFailed(f"{vault} exists and is not empty; setup makes a new copy only")
    subprocess.run(["git", "clone", "--quiet", "--filter=blob:none", "--no-checkout", repository_url, str(vault)],
                   check=True)
    git(vault, "sparse-checkout", "set", "--no-cone", *SPARSE_PATTERNS)
    git(vault, "checkout", "--quiet", "--detach", f"{REMOTE}/{MAIN}")
    with open(vault / ".git" / "info" / "exclude", "a") as exclude:
        exclude.write(f"\n.obsidian/\n/{STATUS_PAGE}\n.DS_Store\n")
    settings = vault / ".obsidian"
    settings.mkdir(exist_ok=True)
    (settings / "app.json").write_text(json.dumps(OBSIDIAN_SETTINGS, indent=2))
    write_state(vault, {"base": git_text(vault, "rev-parse", "HEAD"), "sent": {}})
    print(f"Made the Obsidian copy at {vault}. In Obsidian, choose 'Open folder as vault' and pick it.")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    setup_parser = sub.add_parser("setup", help="make the copy")
    setup_parser.add_argument("--vault", default=str(DEFAULT_VAULT))
    setup_parser.add_argument("--repository-url", default=DEFAULT_REPOSITORY_URL)
    sync_parser = sub.add_parser("sync", help="run one pass: answers, send, refresh")
    sync_parser.add_argument("--vault", default=str(DEFAULT_VAULT))
    sync_parser.add_argument("--failures-only", action="store_true",
                             help="print nothing when the pass finished and refused nothing")
    arguments = parser.parse_args()
    try:
        if arguments.command == "setup":
            setup(arguments.vault, arguments.repository_url)
        else:
            sync(arguments.vault, arguments.failures_only)
    except (SyncFailed, subprocess.CalledProcessError) as failure:
        print(f"obsidian-copy-sync FAILED: {failure}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
