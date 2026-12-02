"""Which open pull requests count as high-priority: each one labelled high-priority, and each one a
high-priority pull request is stacked on, through any number of stacked pull requests. No label is
written: the answer is worked out from the open pull requests each time it is asked.

A pull request is stacked on the open pull request whose head branch is its base branch. The walk
down a stack stops at main, and at a base branch that no open pull request, or more than one, has as
its head branch, as the open pull request watcher's stack lookup does."""

HIGH_PRIORITY_LABEL = "high-priority"
STACK_BOTTOM_BASE_BRANCH = "main"


def high_priority_pull_request_numbers(open_pull_requests):
    """The set of numbers of the open pull requests that count as high-priority. Each pull request
    is a dict with "number", "labels" (a collection of label names), "base_branch" and
    "head_branch"."""
    open_pull_requests = list(open_pull_requests)
    by_head_branch = {}
    for pull_request in open_pull_requests:
        by_head_branch.setdefault(pull_request["head_branch"], []).append(pull_request)
    high_priority = set()
    for pull_request in open_pull_requests:
        if HIGH_PRIORITY_LABEL not in pull_request["labels"]:
            continue
        current = pull_request
        # Stopping at a pull request already counted also ends a cycle of base branches.
        while current["number"] not in high_priority:
            high_priority.add(current["number"])
            below = by_head_branch.get(current["base_branch"], [])
            if current["base_branch"] == STACK_BOTTOM_BASE_BRANCH or len(below) != 1:
                break
            current = below[0]
    return high_priority
