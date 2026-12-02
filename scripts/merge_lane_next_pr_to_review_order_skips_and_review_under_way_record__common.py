"""The pull request a reviewing merge-lane reviews next, and the lane's review-under-way record.

The lane's review under way comes first: the pull request its record names, while that pull request
is open and no verdict of the merge-lane account is on the nn-head-commit the record names. Its
review is not stopped by a fix-round or a high-priority pull request arriving mid-review.

Otherwise the lane's pull requests that wait for its verdict go in three levels:
  1. fix-round: a review verdict asked for changes, and a push came after it;
  2. high-priority: as scripts/pr_high_priority_label_or_stacked_base_of_labelled_one__common.py
     says, labelled high-priority or one a high-priority pull request is stacked on;
  3. the rest.
Within each level, the oldest first: the earliest first marked ready for review, then the lowest
number. Going down the order, a pull request is skipped when it is stacked on another, since that
one merges first; when it conflicts with main, since it cannot merge; and when
scripts/pull-request-review-plan.py refuses it for its content, since the lane could not review it.
A skipped pull request comes back into the order once what skipped it is cleared.

pull-request-review-plan.py writes the record, a JSON file per lane beside the assignment file,
when the lane plans a review. Planning the same pull request again keeps the first time planned."""

import json
import os
from pathlib import Path

# In the open pull request watcher's tie order. merge-lane-2 only merges.
MERGE_LANE_PULL_REQUEST_REVIEW_ASSIGNEE_AGENT_SEATS_IN_TIE_ORDER = ("merge-lane-1", "merge-lane-3")
MERGE_LANE_PULL_REQUEST_REVIEW_ASSIGNMENTS_DEFAULT_FILE = Path(
    "/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-lane-pr-review-assignments.txt")
NEXT_LINE_PREFIX = "NEXT: "
NEXT_LINE_NONE = NEXT_LINE_PREFIX + "none"
REVIEW_UNDER_WAY_RECORD_FILE_NAME_FORMAT = "merge-lane-review-under-way-{lane}.json"
STACK_BOTTOM_BASE_BRANCH = "main"
FIX_ROUND_LEVEL, HIGH_PRIORITY_LEVEL, REST_LEVEL = 1, 2, 3


class ReviewUnderWayRecordUnreadable(Exception):
    """The record exists but cannot be read or holds no usable pull request and nn-head-commit."""


def next_line(number):
    return NEXT_LINE_NONE if number is None else f"{NEXT_LINE_PREFIX}PR #{number}"


def next_pull_request_to_review_number_parsed_from_merge_lane_review_assignments_list_output(output):
    """The pull request number the last NEXT: line of the list program's output names, or None for
    NEXT: none. Raises ValueError when the output holds no NEXT: line."""
    for line in reversed(output.splitlines()):
        if line == NEXT_LINE_NONE:
            return None
        if line.startswith(NEXT_LINE_PREFIX + "PR #") and line[len(NEXT_LINE_PREFIX + "PR #"):].isdigit():
            return int(line[len(NEXT_LINE_PREFIX + "PR #"):])
    raise ValueError("it printed no NEXT: line")


def review_under_way_record_path(assignments_file, lane):
    return Path(assignments_file).with_name(REVIEW_UNDER_WAY_RECORD_FILE_NAME_FORMAT.format(lane=lane))


def review_under_way_record_read(path):
    """The record as {"pull_request", "head", "planned_at"}, or None when there is none."""
    try:
        record = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        raise ReviewUnderWayRecordUnreadable(
            f"the record of the lane's review under way, {path}, cannot be read ({error}). It names the pull request "
            f"the lane last planned a review of, which stays its NEXT: line until that review is posted. If the file "
            f"is damaged, remove it: scripts/pull-request-review-plan.py writes it again at the lane's next plan") from error
    if not (isinstance(record, dict) and type(record.get("pull_request")) is int
            and isinstance(record.get("head"), str) and isinstance(record.get("planned_at"), str)):
        raise ReviewUnderWayRecordUnreadable(
            f"the record of the lane's review under way, {path}, is not a JSON object with an integer "
            f"\"pull_request\" and the strings \"head\" and \"planned_at\". It names the pull request the lane last "
            f"planned a review of, which stays its NEXT: line until that review is posted. Remove it: "
            f"scripts/pull-request-review-plan.py writes it again at the lane's next plan")
    return record


def review_under_way_record_write(path, number, head, now_iso):
    """Record the lane's review of pull request `number` at `head` as under way, replacing a record
    that cannot be read. Raises OSError."""
    path = Path(path)
    try:
        earlier = review_under_way_record_read(path)
    except ReviewUnderWayRecordUnreadable:
        earlier = None
    planned_at = earlier["planned_at"] if earlier and earlier["pull_request"] == number else now_iso
    partial = path.with_name(path.name + ".partial")
    partial.write_text(json.dumps({"pull_request": number, "head": head, "planned_at": planned_at}), encoding="utf-8")
    os.replace(partial, path)


def next_pull_request_to_review(waiting, fix_round_numbers, high_priority_numbers, conflicts_with_main_numbers,
                                content_refusal_reason):
    """Return (the number of the pull request the lane reviews next or None, [(number, why skipped)]).
    waiting holds the lane's pull requests that wait for its verdict, each a dict with "number",
    "base_branch" and "ready_at". content_refusal_reason(number) gives the reason
    pull-request-review-plan.py refuses that pull request for its content, or None; it is asked only
    of a pull request no other skip applies to, in order, until one is not refused."""
    def level(pull_request):
        if pull_request["number"] in fix_round_numbers:
            return FIX_ROUND_LEVEL
        return HIGH_PRIORITY_LEVEL if pull_request["number"] in high_priority_numbers else REST_LEVEL

    skipped = []
    for pull_request in sorted(waiting, key=lambda each: (level(each), each["ready_at"], each["number"])):
        number = pull_request["number"]
        if pull_request["base_branch"] != STACK_BOTTOM_BASE_BRANCH:
            skipped.append((number, f"it is stacked on {pull_request['base_branch']}, which merges first"))
        elif number in conflicts_with_main_numbers:
            skipped.append((number, "it conflicts with main, and its author has been told to replace it"))
        else:
            reason = content_refusal_reason(number)
            if reason is None:
                return number, skipped
            skipped.append((number, f"scripts/pull-request-review-plan.py refuses it: {reason}"))
    return None, skipped
