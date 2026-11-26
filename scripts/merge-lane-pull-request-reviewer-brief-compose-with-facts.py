#!/usr/bin/env python3
"""Compose the mac-claude reviewer brief for each pull request in a JSON file of brief specifications.

Usage:
  scripts/merge-lane-pull-request-reviewer-brief-compose-with-facts.py <brief specifications file>
      [--merge-lane-worktrees-and-outputs-directory DIR] [--merge-lane-review-worktrees-directory DIR] [--review-tools-worktree-at-main DIR] [--brief-file PATH]
      [--ned-box-reviewer-brief-environment-addendum-file PATH] [--instructions-file PATH]
      [--merge-lane-pull-request-reviewer-scratch-directories-parent-directory DIR]

The file holds a JSON list. Each entry has tag, number, title, author, head,
main, tests and hazards, and may have overlaps. A fix-round entry also has
reviewed_before, previous_reviews, new_commits and answer. A fix-round's
files-touched fact lists the files changed since reviewed_before; but when the
first-parent commits since it hold a merge commit, as when the author merged
main, or the head does not descend from it, the fact lists the whole pull
request's files from the merge base, so it names none of main's changes.

Each brief is three parts: the standing text, composed by --review-tools-worktree-at-main's
scripts/compose-pull-request-reviewer-brief.py with the reviewing
instructions inserted; the ned-box environment addendum; and a section of
facts, which git reads in --review-tools-worktree-at-main and in the review
worktrees directory's pr<n>-merged, and gh reads from GitHub as the merge
account. Among the facts are the merged pull requests whose not-fixed line, in
either form, links to an issue the pull request closes, as GitHub lists them,
or to the pull request itself: the reviewer judges whether this pull request
makes useless a point fix or workaround they kept. gh reads them from the
cross-references on the timeline of each of those issues and of the pull
request, which GitHub records whenever a description or comment links to one,
not from a list of every merged pull request. GitHub makes no link of a URL
inside a code span or fence, so a pull request that writes the URL only there is
not found. A gh read that fails with HTTP 502 or 504 is run once more. For each pull request a
"#follow_up_request pull request <number>" in the description names, anywhere
in it, the facts give merge-lane-2's follow-up request block for that pull
request as --review-tools-worktree-at-main's FOLLOW_UP_REQUEST_PROGRAM_FILE_NAME
prints it, so the reviewer can check the answers against the findings' own
text. The facts quote the block the author received, as the author's
follow-up request hook saved it in the git common directory of
--review-tools-worktree-at-main, where that program keeps its saved blocks, and
say whether what the program prints now has the same findings, quoting it and
naming each finding that differs when it does not; when the program refuses to
print, they quote its refusal beside the saved block. An author on the Mac saves
the block on the Mac, so the brief then says no block is saved and that the
printed block may not be the one the author received. A saved block that cannot
be read, or a printed block that is not a follow-up request block, is a failed
step. An entry whose claude_reviewer is false gets none of these follow-up
request facts, since no reviewer reads them and the Codex review and head tests
wait on the brief. The facts end with the pull request's description, which the brief
quotes as the author's claims. The reviewer runs with no GitHub login, so the
brief is where it reads the description and the follow-up request blocks. The brief is written to
briefs/brief-<tag>-mac-claude.md under the worktrees and outputs directory, and
rv<tag>/ is made under --merge-lane-pull-request-reviewer-scratch-directories-parent-directory as the reviewer's
scratch directory. That parent is outside the log-store, because the standing
text forbids the reviewer to write to the log-store.

Exit codes: 0 every brief written; 1 a step failed, such as a gh command,
named on stderr, and that brief and every later one are not composed.
"""

import argparse
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

DEFAULT_BRIEF_FILE = Path(
    "/home/nedlern/agents/merge-lane-2/walk-ledgers/mac-claude-reviewer-brief-standing-text.md")
DEFAULT_NED_BOX_REVIEWER_BRIEF_ENVIRONMENT_ADDENDUM_FILE = Path(
    "/home/nedlern/agents/merge-lane-2/walk-ledgers/"
    "ned-box-reviewer-brief-environment-addendum.md")
DEFAULT_MERGE_LANE_PULL_REQUEST_REVIEWER_SCRATCH_DIRECTORIES_PARENT_DIRECTORY = Path(
    "/home/nedlern/.cache/merge-lane-pull-request-reviewer-scratch-directories")

_common_spec = importlib.util.spec_from_file_location(
    "merge_lane_pull_request_helpers_common", Path(__file__).resolve().with_name(
        "merge-lane-pull-request-helpers-common-options-paths-and-token.py"))
common = importlib.util.module_from_spec(_common_spec)
_common_spec.loader.exec_module(common)
_repository_names_spec = importlib.util.spec_from_file_location(
    "github_repository_name_and_name_before_project_rename__common",
    Path(__file__).resolve().parents[1] / "nn-systems" / "general-tools"
    / "github_repository_name_and_name_before_project_rename__common.py")
repository_names = importlib.util.module_from_spec(_repository_names_spec)
_repository_names_spec.loader.exec_module(repository_names)
_gh_read_command_spec = importlib.util.spec_from_file_location(
    "gh_read_command_run_once_more_on_http_502_or_504",
    Path(__file__).resolve().parents[1] / "nn-systems" / "general-tools"
    / "gh-read-command-run-once-more-on-http-502-or-504.py")
gh_read_command = importlib.util.module_from_spec(_gh_read_command_spec)
_gh_read_command_spec.loader.exec_module(gh_read_command)
run_all_test_suites = common.run_all_test_suites
_git_output_spec = importlib.util.spec_from_file_location(
    "git_machine_readable_output_runner_and_parser__common",
    Path(__file__).resolve().parents[1] / "nn-systems" / "general-tools"
    / "git_machine_readable_output_runner_and_parser__common.py")
git_output = importlib.util.module_from_spec(_git_output_spec)
_git_output_spec.loader.exec_module(git_output)
_defect_line_reader_spec = importlib.util.spec_from_file_location(
    "pull_request_description_defect_line_root_cause_status_and_follow_up_link_reader",
    Path(__file__).resolve().with_name("pull-request-description-defect-line-root-cause-status-and-follow-up-link-reader.py"))
defect_line_reader = importlib.util.module_from_spec(_defect_line_reader_spec)
_defect_line_reader_spec.loader.exec_module(defect_line_reader)


class StepFailed(Exception):
    """A failed step; instruction, when not None, is printed in place of main()'s generic one."""

    def __init__(self, message, instruction=None):
        super().__init__(message)
        self.instruction = instruction


GITHUB_ISSUE_OR_PULL_REQUEST_LINK = re.compile(
    r"https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/(?:issues|pull)/([0-9]+)")
FOLLOW_UP_REQUEST_PROGRAM_FILE_NAME = "pull-request-follow-up-request-after-merge-finding-answers-and-next-step.py"
FOLLOW_UP_REQUEST_PULL_REQUEST_NUMBER = re.compile(r"#follow_up_request#? pull request ([0-9]+)\b")
_follow_up_request_program_spec = importlib.util.spec_from_file_location(
    "pull_request_follow_up_request_after_merge_finding_answers_and_next_step",
    Path(__file__).resolve().with_name(FOLLOW_UP_REQUEST_PROGRAM_FILE_NAME))
follow_up_request_program = importlib.util.module_from_spec(_follow_up_request_program_spec)
_follow_up_request_program_spec.loader.exec_module(follow_up_request_program)


def parse_arguments(argv):
    parser = argparse.ArgumentParser(
        description="Compose one mac-claude reviewer brief per entry of a brief "
                    "specifications file: standing text, ned-box addendum, then facts.")
    parser.add_argument("brief_specifications_file", type=Path,
                        help="a JSON list of brief specifications")
    common.add_directory_options(parser, "briefs/")
    parser.add_argument("--brief-file", type=Path, default=DEFAULT_BRIEF_FILE,
                        help=f"the brief's standing text (default: {DEFAULT_BRIEF_FILE})")
    parser.add_argument("--ned-box-reviewer-brief-environment-addendum-file", type=Path,
                        default=DEFAULT_NED_BOX_REVIEWER_BRIEF_ENVIRONMENT_ADDENDUM_FILE,
                        help=f"the ned-box environment addendum "
                             f"(default: {DEFAULT_NED_BOX_REVIEWER_BRIEF_ENVIRONMENT_ADDENDUM_FILE})")
    parser.add_argument("--instructions-file", type=Path,
                        help="the reviewing instructions inserted into the standing text "
                             "(default: <review-tools-worktree-at-main>/docs/agents/pr-reviewer-instructions.md)")
    parser.add_argument("--merge-lane-pull-request-reviewer-scratch-directories-parent-directory", type=Path,
                        default=DEFAULT_MERGE_LANE_PULL_REQUEST_REVIEWER_SCRATCH_DIRECTORIES_PARENT_DIRECTORY,
                        help=f"the directory in which each reviewer's scratch directory rv<tag>/ is made, "
                             f"<tag> being the tag field of that pull request's entry in the brief "
                             f"specifications file, such as 1630 or 1630r1 "
                             f"(default: {DEFAULT_MERGE_LANE_PULL_REQUEST_REVIEWER_SCRATCH_DIRECTORIES_PARENT_DIRECTORY})")
    return common.resolve_path_options(parser.parse_args(argv))


class Refused(Exception):
    """A program run refused, exiting 1 with standard error opening `REFUSED: `; the text is that error."""


def run(command, gh_token=None, refusal_allowed=False):
    environment = run_all_test_suites.environment_without_git_redirecting_variables()
    if gh_token is not None:
        environment["GH_TOKEN"] = gh_token
    # Every gh command this program runs is a read.
    if command[0] == "gh":
        completed = gh_read_command.gh_read_command_run_once_more_on_http_502_or_504(
            command, text=True, env=environment)
    else:
        completed = subprocess.run(
            command, capture_output=True, text=True, stdin=subprocess.DEVNULL, env=environment)
    if refusal_allowed and completed.returncode == 1 and completed.stderr.startswith("REFUSED: "):
        raise Refused(completed.stderr.strip())
    if completed.returncode != 0:
        raise StepFailed(f"{' '.join(command)} exited {completed.returncode}: "
                         f"{completed.stderr.strip()}")
    return completed.stdout


def git(directory, *arguments):
    return run(["git", "-C", str(directory), *arguments]).strip()


def pull_request_closing_issues_and_description(number, gh_token):
    """The issues pull request `number` closes, as GitHub lists them, and its description."""
    viewed = json.loads(run(
        ["gh", "pr", "view", str(number), "--repo", common.REPOSITORY,
         "--json", "closingIssuesReferences,body"], gh_token))
    return viewed["closingIssuesReferences"], (viewed["body"] or "").rstrip()


def quoted(text):
    return "\n".join(f"> {line}".rstrip() for line in text.split("\n"))


def files_touched_text(review_tools_worktree, base, head):
    """The files changed between base and head, each with its line counts, for the brief."""
    entries = git_output.numstat_entries(
        run(["git", "-C", str(review_tools_worktree), "diff", "-z", "--numstat", base, head]))
    texts = []
    for entry in entries:
        counts = ("binary" if entry.added is None
                  else f"+{entry.added}/-{entry.deleted}")
        if entry.origin_path is not None:
            texts.append(f"`{entry.path}` (renamed from `{entry.origin_path}`, {counts})")
        else:
            texts.append(f"`{entry.path}` ({counts})")
    return ", ".join(texts)


def linked_items(text):
    """The issues and pull requests a text links to, as (owner/repository, number), the repository's name before
    the project rename read as its name: a repository numbers its issues and pull requests in one sequence."""
    return {(repository_names.normalize_repository_name_reading_name_before_project_rename_as_current(repository), int(number))
            for repository, number in GITHUB_ISSUE_OR_PULL_REQUEST_LINK.findall(text)}


class MergedPullRequests:
    """The repository's merged pull requests that link to an issue or pull request, read from GitHub once per
    issue or pull request per run."""

    def __init__(self, gh_token):
        self.gh_token = gh_token
        self.read = {}

    def linking_to(self, item):
        """The repository's merged pull requests whose description or comments link to `item`, an
        (owner/repository, number), as the cross-references on its timeline show them, each as {number, title, url, body}."""
        if item not in self.read:
            repository, number = item
            pages = json.loads(run(
                ["gh", "api", "--paginate", "--slurp", f"repos/{repository}/issues/{number}/timeline"],
                self.gh_token))
            self.read[item] = [
                {"number": source["number"], "title": source["title"], "url": source["html_url"],
                 "body": source.get("body")}
                for page in pages for event in page
                if event.get("event") == "cross-referenced"
                for source in [(event.get("source") or {}).get("issue") or {}]
                if (source.get("pull_request") or {}).get("merged_at")
                and repository_names.normalize_repository_name_reading_name_before_project_rename_as_current(
                    (source.get("repository") or {}).get("full_name", "")) == common.REPOSITORY.lower()]
        return self.read[item]


def follow_up_pull_requests_text(number, closing_issues, merged_pull_requests):
    """The brief's fact naming each merged pull request whose not-fixed line links to
    an issue pull request `number` closes, or to `number` itself."""
    targets = linked_items(" ".join(issue["url"] for issue in closing_issues))
    targets.add((common.REPOSITORY.lower(), int(number)))
    linking = {}
    for target in sorted(targets):
        for merged in merged_pull_requests.linking_to(target):
            linking[merged["number"]] = merged
    found = []
    for merged in (linking[number] for number in sorted(linking)):
        for defect_line in defect_line_reader.pull_request_description_defect_lines(merged["body"] or ""):
            line = defect_line["line"]
            if (defect_line["kind"] == defect_line_reader.ROOT_CAUSE_NOT_FIXED
                    and linked_items(line) & targets):
                found.append(f"#{merged['number']} \"{merged['title']}\" ({merged['url']}), "
                             f"whose line is `{line.strip()}`")
    return ("- Merged pull requests whose not-fixed line links to an issue this pull request "
            "closes, or to this pull request: " + ("; ".join(found) or "none") + ".")


def saved_follow_up_request_block(review_tools_worktree, followed_up):
    """The path where the author's follow-up request hook saves the block merge-lane-2 sent for pull request
    `followed_up`, and that block, or None when none is saved there."""
    try:
        saved = follow_up_request_program.state_file(
            follow_up_request_program.state_directory(
                review_tools_worktree, run_all_test_suites.environment_without_git_redirecting_variables()),
            follow_up_request_program.SAVED_FINDINGS_FILE_NAME_FORMAT, followed_up)
        block = follow_up_request_program.read_text_if_present(saved)
    except follow_up_request_program.StepFailed as failure:
        raise StepFailed(f"the saved follow-up request block for pull request {followed_up}: {failure}") from None
    return saved, (block.strip() if block and block.strip() else None)


def follow_up_request_finding_lines(block, what):
    """The numbered finding lines of `block`, which holds one follow-up request block or nothing."""
    try:
        requests = follow_up_request_program.parse_follow_up_request_blocks_from_message_text(block)
    except ValueError as error:
        raise StepFailed(f"{what} is not a follow-up request block: {error}") from None
    return [line for request in requests for line in request.lines[1:]]


def reprint_differences_text(saved_block, reprint, program):
    """The brief's sentence comparing the block the author received with what `program` prints now."""
    received = follow_up_request_finding_lines(saved_block, "the saved block")
    printed = follow_up_request_finding_lines(reprint, f"what {program} printed")
    if received == printed:
        return f"{program} prints the same findings from merge-lane-2's reviews now.\n"
    differences = []
    for index in range(max(len(received), len(printed))):
        if index >= len(printed):
            differences.append(f"- Finding {index + 1} of the saved block is not in the reprint.")
        elif index >= len(received):
            differences.append(f"- Finding {index + 1} of the reprint is not in the saved block.")
        elif received[index] != printed[index]:
            differences.append(f"- Finding {index + 1} differs between the saved block and the reprint.")
    return (f"{program} prints different findings from merge-lane-2's reviews now, so check the author's answers "
            "against the saved block above, which is the one the author answered:\n\n"
            + (quoted(reprint) if reprint else "> (it printed no finding)") + "\n\n" + "\n".join(differences) + "\n")


def follow_up_request_blocks_text(description, review_tools_worktree, gh_token):
    """The brief's facts giving merge-lane-2's follow-up request block for each pull request the description names
    in a "#follow_up_request pull request <number>", lowest number first: the block the author received, as the
    author's hook saved it, beside what the follow-up request program prints from merge-lane-2's reviews now."""
    texts = []
    for followed_up in sorted({int(number) for number in FOLLOW_UP_REQUEST_PULL_REQUEST_NUMBER.findall(description)}):
        program = f"`scripts/{FOLLOW_UP_REQUEST_PROGRAM_FILE_NAME} {followed_up} " \
                  "print-follow-up-request-block-from-merge-lane-2-reviews`"
        fact = f"- merge-lane-2's follow-up request for pull request #{followed_up}, which the description names"
        saved, saved_block = saved_follow_up_request_block(review_tools_worktree, followed_up)
        received = ("The block the author received, as the author's follow-up request hook saved it at "
                    f"`{saved}`:\n\n" + quoted(saved_block) + "\n" if saved_block else None)
        not_saved = (f"No block the author received is saved at `{saved}`, where the author's follow-up request "
                     "hook saves the block merge-lane-2 sends it; an author on the Mac saves it on the Mac")
        try:
            block = run([sys.executable, str(review_tools_worktree / "scripts" / FOLLOW_UP_REQUEST_PROGRAM_FILE_NAME),
                         str(followed_up), "print-follow-up-request-block-from-merge-lane-2-reviews"], gh_token,
                        refusal_allowed=True).strip()
        except Refused as refusal:
            # A refused block is one merge-lane-2 writes by hand, so the brief is still composed, with the refusal
            # and the saved block in the printed block's place.
            texts.append(f"{fact}: {program} refused to print it from merge-lane-2's reviews, saying:\n\n"
                         + quoted(str(refusal)) + "\n\n" + (received or not_saved + ".\n"))
            continue
        if received:
            texts.append(f"{fact}. {received}\n" + reprint_differences_text(saved_block, block, program))
            continue
        texts.append(f"{fact}, as {program} prints it from merge-lane-2's reviews"
                     + (":\n\n" + quoted(block) + "\n\n" if block else
                        ": it printed no finding, so merge-lane-2's reviews of that pull request hold no "
                        "non-blocking finding. ")
                     + not_saved + ", so the block quoted here may not be the one the author received.\n")
    return texts


def check_reviewed_before_names_a_commit(review_tools_worktree, tag, reviewed_before):
    """Refuse a reviewed_before that names no commit: as a range end, an empty one means HEAD."""
    field = (f"field `reviewed_before` (the nn-head-commit reviewed in the earlier round) of entry `{tag}` in the "
             "brief specifications file")
    if not isinstance(reviewed_before, str):
        raise StepFailed(f"{field} is {json.dumps(reviewed_before)}; set it to a string, the SHA of the "
                         "nn-head-commit reviewed in the earlier round")
    try:
        found = common.commit_full_sha_or_none(review_tools_worktree, reviewed_before)
    except common.git_output.GitCommandFailed as failure:
        raise StepFailed(
            f"{field} is {json.dumps(reviewed_before)}, and git could not check it: {failure}",
            instruction="If git's error says the value is not a commit, set the field to the SHA of the "
                        "nn-head-commit reviewed in the earlier round, and run "
                        "this again.\n"
                        f"If it says anything else, leave the field as it is and tell the user: \"The reviewer brief "
                        f"for entry {tag} is not composed, because git cannot check a commit: <git's error>\"; a "
                        "subagent tells the agent that dispatched it.") from None
    if found is None:
        raise StepFailed(f"{field} is {json.dumps(reviewed_before)}, which names no commit in "
                         f"{review_tools_worktree}; set it to the SHA of the nn-head-commit reviewed in the "
                         "earlier round")


def compose(spec, arguments, review_tools_worktree, instructions_file, merged_pull_requests):
    tag, number = spec["tag"], spec["number"]
    head, main = spec["head"], spec["main"]
    helpers = arguments.merge_lane_worktrees_and_outputs_directory
    merge_base = git(review_tools_worktree, "merge-base", main, head)
    merged_tree = git(common.pull_request_merged_worktree(arguments, number), "rev-parse", "HEAD^{tree}")
    standing = run([sys.executable,
                    str(review_tools_worktree / "scripts" / "compose-pull-request-reviewer-brief.py"),
                    "--pull-request", str(number),
                    "--brief-file", str(arguments.brief_file),
                    "--instructions-file", str(instructions_file)])
    scratch = arguments.merge_lane_pull_request_reviewer_scratch_directories_parent_directory / f"rv{tag}"
    scratch.mkdir(parents=True, exist_ok=True)
    facts = ["## This pull request (facts from merge-lane-2)", "",
             f"- Pull request: #{number}, \"{spec['title']}\", author `{spec['author']}`.",
             f"- nn-head-commit: `{head}`.",
             f"- Merge base: `{merge_base}`.",
             f"- Main's tip when commissioned: `{main}`.",
             f"- Merged tree (head merged onto main by merge-lane-2): `{merged_tree}`.",
             f"- Your scratch directory: `{scratch}`. Use it as `<your scratchpad>`."]
    if "reviewed_before" in spec:
        check_reviewed_before_names_a_commit(review_tools_worktree, tag, spec["reviewed_before"])
        facts.append(f"- This nn-head-commit is a fix-round. nn-head-commit reviewed before: "
                     f"`{spec['reviewed_before']}` ({spec['previous_reviews']}). "
                     f"{spec['new_commits']}")
        reviewed_whole_because = common.fix_round_reviewed_whole_because(
            git, review_tools_worktree, spec["reviewed_before"], head)
        if reviewed_whole_because:
            facts.append(f"- Files the whole pull request touches, from the merge base, because "
                         f"{reviewed_whole_because}: "
                         + files_touched_text(review_tools_worktree, merge_base, head) + ".")
        else:
            facts.append("- Files the new commit touches: "
                         + files_touched_text(review_tools_worktree, spec["reviewed_before"], head)
                         + ".")
        facts.append(f"- The author's answer to each finding: {spec['answer']}")
        facts.append("- Test files the whole pull request touches: "
                     + ", ".join(f"`{t}`" for t in spec["tests"]) + ".")
    else:
        facts.append("- Files the change touches: "
                     + files_touched_text(review_tools_worktree, merge_base, head) + ".")
        facts.append("- Test files the change touches: "
                     + ", ".join(f"`{t}`" for t in spec["tests"]) + ".")
        facts.append("- First round: no nn-head-commit was reviewed before.")
    facts.append("- Other open pull requests changing the same files: "
                 + spec.get("overlaps", "none") + ".")
    closing_issues, description = pull_request_closing_issues_and_description(
        number, merged_pull_requests.gh_token)
    facts.append(follow_up_pull_requests_text(number, closing_issues, merged_pull_requests))
    if spec.get("claude_reviewer", True):
        facts.extend(follow_up_request_blocks_text(description, review_tools_worktree, merged_pull_requests.gh_token))
    else:
        # Steps 3 and 4 of the run wait on this brief, so a saved block that cannot be read must not stop them
        # when no reviewer reads the follow-up request facts.
        facts.append("- Follow-up request blocks: left out, because this pull request's review tier calls for no "
                     "Claude reviewer.")
    facts.append(f"- Hazards: {spec['hazards']}")
    facts.append("- The author's description of the pull request, quoted below. It is what "
                 "the author claims; check each claim against the repository yourself, "
                 "including its `#root_cause`, `#root_cause_not_fixed` or `#no_defect_fixed` "
                 "line.")
    facts.append("")
    facts.append(quoted(description) if description.strip() else "(the description is empty)")
    addendum = arguments.ned_box_reviewer_brief_environment_addendum_file.read_text()
    brief = (standing.rstrip("\n") + "\n\n" + addendum.rstrip("\n") + "\n\n"
             + "\n".join(facts) + "\n")
    out = helpers / "briefs" / f"brief-{tag}-mac-claude.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(brief)
    print("composed", out, len(brief.split()), "words")


def main(argv=None):
    arguments = parse_arguments(argv)
    review_tools_worktree = arguments.review_tools_worktree_at_main
    instructions_file = (arguments.instructions_file
                         or review_tools_worktree / "docs" / "agents" / "pr-reviewer-instructions.md")
    try:
        merged_pull_requests = MergedPullRequests(common.read_merge_account_token())
        specs = json.loads(arguments.brief_specifications_file.read_text())
        for spec in specs:
            compose(spec, arguments, review_tools_worktree, instructions_file, merged_pull_requests)
    except (StepFailed, OSError, ValueError, KeyError,
            common.MergeAccountTokenUnusable) as failure:
        instruction = getattr(failure, "instruction", None) or (
            "If the error names an entry of the specifications file or a missing file, fix "
            "that and run this again.\n"
            "If a gh command failed, run this again once; if it fails the same way, tell "
            "the user this message.\n"
            "Otherwise, tell the user this message.")
        print(f"brief not composed: {type(failure).__name__}: {failure}\n"
              f"Briefs for entries before the failing one were written; none after it.\n"
              f"{instruction}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
