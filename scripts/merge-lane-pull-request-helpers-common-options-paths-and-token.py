"""What the merge-lane pull request helpers share: their directory options, path resolution and the merge account's token.

Loaded by path by the merge-lane-pull-request-*, merge-lane-code-review-* and
merge-lane-ghi-md-edit-* scripts beside it; not run on its own.

Every path option is made absolute when the arguments are parsed, before any
script changes directory or hands a path to git -C, so a relative path means
the same directory everywhere a script uses it.

The review worktrees, pr<n>-head, pr<n>-merged and the review tools worktree
at main, live in one directory, --merge-lane-review-worktrees-directory,
outside the log-store: ned-box's Timeshift backup copies the log-store and
leaves ~/.cache out. Its default is read from HOME when the arguments are
parsed. The outputs, such as briefs and reviewer records, stay in
--merge-lane-worktrees-and-outputs-directory.

The merge account's token is read from the one file merge-gate.sh reads, so
the gate, the retargets, the merge and every other gh call use one token.
"""

import importlib.util
import subprocess
from pathlib import Path

# merge-gate.sh reads the same module, so the merge command it prints and the
# one this program compares it with name the same repository.
_repository_names_spec = importlib.util.spec_from_file_location(
    "repository_names", Path(__file__).resolve().parents[1] / "nn-systems" / "general-tools"
    / "github_repository_name_and_name_before_project_rename__common.py")
_repository_names = importlib.util.module_from_spec(_repository_names_spec)
_repository_names_spec.loader.exec_module(_repository_names)
REPOSITORY = _repository_names.REPOSITORY
DEFAULT_MERGE_LANE_WORKTREES_AND_OUTPUTS_DIRECTORY = Path(
    "/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-helpers")
REVIEW_WORKTREES_DIRECTORY_UNDER_HOME = Path(".cache") / "merge-lane-review-worktrees"
CODEX_REVIEW_RUN_RECORD_FILE_NAME = "codex-review-run-record.json"
# A clone or worktree of this repository, from which a missing review tools
# worktree can be made.
REPOSITORY_ROOT = Path(__file__).resolve().parents[1]

_runner_spec = importlib.util.spec_from_file_location(
    "run_all_test_suites", Path(__file__).resolve().with_name("run-all-test-suites.py"))
run_all_test_suites = importlib.util.module_from_spec(_runner_spec)
_runner_spec.loader.exec_module(run_all_test_suites)
_git_output_spec = importlib.util.spec_from_file_location(
    "git_machine_readable_output_runner_and_parser__common",
    Path(__file__).resolve().parents[1] / "nn-systems" / "general-tools"
    / "git_machine_readable_output_runner_and_parser__common.py")
git_output = importlib.util.module_from_spec(_git_output_spec)
_git_output_spec.loader.exec_module(git_output)


class MergeAccountTokenUnusable(Exception):
    pass


def merge_account_token_file():
    # Read at call time, as merge-gate.sh reads $HOME at run time.
    return Path.home() / ".config" / "nedsnodes" / "ned-review-merge.token"


def read_merge_account_token():
    """Return the merge account's token, or raise MergeAccountTokenUnusable naming why."""
    token_file = merge_account_token_file()
    try:
        token = token_file.read_text(encoding="utf-8").strip()
    except OSError as error:
        raise MergeAccountTokenUnusable(
            f"could not read the merge account's token at {token_file}: "
            f"{error.strerror or error}") from error
    # An empty GH_TOKEN makes gh fall back to its stored account.
    if not token:
        raise MergeAccountTokenUnusable(f"the token file {token_file} is empty")
    return token


def commit_full_sha_or_none(directory, value):
    """Return the full SHA of the commit `value` names in `directory`, or None when it names no object.

    Raise git_output.GitCommandFailed when git cannot read the object, the object is not a commit,
    or git fails in any other way.
    """
    # Trace output goes to standard error, where it would be read as git's error. Removing the
    # GIT_TRACE2* variables is not enough: a trace2 target in git's global or system config then applies.
    environment = {name: setting for name, setting
                   in run_all_test_suites.environment_without_git_redirecting_variables().items()
                   if not name.startswith("GIT_TRACE")}
    environment.update(GIT_TRACE2="0", GIT_TRACE2_EVENT="0", GIT_TRACE2_PERF="0")
    arguments = ["rev-parse", "--verify", "--quiet", f"{value}^{{commit}}"]
    completed = subprocess.run(["git", "-C", str(directory), *arguments], capture_output=True, text=True,
                               stdin=subprocess.DEVNULL, env=environment)
    if completed.returncode == 0:
        return completed.stdout.strip()
    # --verify --quiet exits 1 and prints nothing when the value names no object. It also exits 1,
    # with an error on standard error, when it cannot read the object or the object is not a commit.
    if completed.returncode == 1 and not completed.stderr.strip():
        return None
    raise git_output.GitCommandFailed(arguments, directory, completed.returncode, completed.stderr)


def fix_round_reviewed_whole_because(git, checkout, head_reviewed_before, head):
    """Return why a fix-round is reviewed whole, from the merge base with main, or None.

    `git(checkout, *arguments)` runs git and returns its stripped output. The same
    two checks as pull-request-review-plan.py's for reviewing a fix-round whole: a
    diff from the earlier head across a merge of main holds main's changes, and one
    from a commit the head does not descend from holds the rewrite.
    """
    merges = git(checkout, "rev-list", "--merges", "--first-parent",
                 f"{head_reviewed_before}..{head}").split()
    if merges:
        return (f"the commits since the nn-head-commit reviewed before hold merge commit(s) "
                f"{', '.join(merge[:12] for merge in merges)}")
    if int(git(checkout, "rev-list", "--count", f"{head}..{head_reviewed_before}")):
        return "the head does not descend from the nn-head-commit reviewed before"
    return None


def add_directory_options(parser, holds):
    """Add the three directory options; holds names what the outputs directory holds."""
    parser.add_argument("--merge-lane-worktrees-and-outputs-directory", type=Path,
                        default=DEFAULT_MERGE_LANE_WORKTREES_AND_OUTPUTS_DIRECTORY,
                        help=f"holds {holds} "
                             f"(default: {DEFAULT_MERGE_LANE_WORKTREES_AND_OUTPUTS_DIRECTORY})")
    parser.add_argument("--merge-lane-review-worktrees-directory", type=Path,
                        help="holds the review worktrees pr<n>-head, pr<n>-merged and main "
                             f"(default: ~/{REVIEW_WORKTREES_DIRECTORY_UNDER_HOME})")
    parser.add_argument("--review-tools-worktree-at-main", type=Path,
                        help="the checkout at main whose scripts run, never the pull "
                             "request's own (default: "
                             "<merge-lane-review-worktrees-directory>/main)")


def directory_options_argv(arguments):
    """Return the three directory options as arguments, for a program this one runs."""
    return ["--merge-lane-worktrees-and-outputs-directory",
            str(arguments.merge_lane_worktrees_and_outputs_directory),
            "--merge-lane-review-worktrees-directory",
            str(arguments.merge_lane_review_worktrees_directory),
            "--review-tools-worktree-at-main", str(arguments.review_tools_worktree_at_main)]


def pull_request_head_worktree(arguments, number):
    return arguments.merge_lane_review_worktrees_directory / f"pr{number}-head"


def pull_request_merged_worktree(arguments, number):
    return arguments.merge_lane_review_worktrees_directory / f"pr{number}-merged"


def pull_request_head_test_run_log_store_root_directory(arguments, number):
    """The --log-store-root the head test run of pull request number is given."""
    return (arguments.merge_lane_worktrees_and_outputs_directory / "hr" / f"pr{number}"
            / "log-store")


def merge_lane_head_test_run_recorded_inputs_store_directory(arguments):
    """The --recorded-inputs-directory every merge-lane head test run selects by; only a
    recording that matches a merge commit on main is saved there."""
    return arguments.merge_lane_worktrees_and_outputs_directory / "hr" / "store"


def pull_request_head_test_run_saved_recorded_inputs_directory(arguments, number):
    """Where the head test runs of pull request number save their recordings, kept apart
    from the store until the merge program adopts those that match the merge commit."""
    return (arguments.merge_lane_worktrees_and_outputs_directory / "hr" / f"pr{number}"
            / "recorded-inputs")


def review_tool_missing_message(arguments, relative_path):
    """Return None when the review tools worktree holds relative_path; else what to do."""
    worktree = arguments.review_tools_worktree_at_main
    tool = worktree / relative_path
    if tool.is_file():
        return None
    # Without this check a missing tool surfaces as the interpreter's own exit
    # code, which the callers' exit codes do not document.
    if worktree.is_dir():
        return (f"{tool} is missing, so --review-tools-worktree-at-main, {worktree}, is "
                f"probably not at main.\n"
                f"Move it to main: git -C {worktree} fetch origin && "
                f"git -C {worktree} checkout --detach origin/main\n"
                f"Then run this again.\n"
                f"If this message comes back after that, main itself lacks {relative_path}: "
                f"tell the user this message.")
    return (f"{tool} is missing, because --review-tools-worktree-at-main, {worktree}, does "
            f"not exist.\n"
            f"Make it at main: git -C {REPOSITORY_ROOT} fetch origin && "
            f"git -C {REPOSITORY_ROOT} worktree add --detach {worktree} origin/main\n"
            f"Then run this again.\n"
            f"If this message comes back after that, main itself lacks {relative_path}: "
                f"tell the user this message.")


def resolve_path_options(arguments):
    """Default the review worktrees directory, make every Path argument absolute, then default the review tools worktree."""
    if arguments.merge_lane_review_worktrees_directory is None:
        arguments.merge_lane_review_worktrees_directory = (
            Path.home() / REVIEW_WORKTREES_DIRECTORY_UNDER_HOME)
    for name, value in vars(arguments).items():
        if isinstance(value, Path):
            setattr(arguments, name, value.resolve())
    if arguments.review_tools_worktree_at_main is None:
        arguments.review_tools_worktree_at_main = (
            arguments.merge_lane_review_worktrees_directory / "main")
    return arguments
