---
issue: "[Report a workspace entry that cannot be checked, instead of answering unknown, in `nn-systems/main-gatekeeper/main-gatekeeper.py`](https://github.com/nedsnodes/nedsnodes/issues/5552)"
---

# Report a workspace entry that cannot be checked, instead of answering unknown, in `nn-systems/main-gatekeeper/main-gatekeeper.py`

## What is wrong

`workspace_for()` in `nn-systems/main-gatekeeper/main-gatekeeper.py` (lines 73-81 on main at b7548cba4) finds a request's workspace by listing the workspace root and returning the entry whose name is the digest and for which `entry.is_dir()` is true. `Path.is_dir()` returns False, rather than raising, when the entry cannot be stat'd, such as on a `PermissionError`. So a workspace that exists but cannot be checked is answered as no workspace at all.

Two commands read that answer as a fact about the request, and a third, the detached worker, treats it as a defect:
- `status` (`status_query()`, line 927) then emits `{"outcome": "unknown", ...}` with exit 0, saying there is "no trace of this digest on this host" and that submitting is always safe.
- `cancel` (`cancel_request()`, line 974) then emits `{"outcome": "unknown-request", ...}` with exit 0, saying a request from another machine is cancelled there.
- the detached worker (`run_worker()`, line 884) returns `EXIT_DEFECT`.

On main the same function also returns None when the root itself cannot be listed (`except OSError`, line 78). Pull request [Codex batch two: 25 reproduced fixes for GHIs 2476 and 1206](https://github.com/nedsnodes/nedsnodes/pull/5398), open on 2026-11-28, changes that branch to raise the `workspace-io-error` refusal, as its item 16, the fix of survey group G20 of GHI [Bring every program, test, help text and unbuilt design into line with the wiki page on how a program reports success, failure and findings with its exit code](https://github.com/nedsnodes/nedsnodes/issues/2476); it leaves the `is_dir()` case as it is. If that pull request does not merge, this GHI covers the listing error as well.

## Why it matters

The gatekeeper's answers decide what an agent does next. "unknown" with exit 0 tells it to submit again, and "unknown-request" tells it there is nothing here to cancel, while a request may be running in the workspace that could not be checked. Both are false reports of success on an I/O failure.

## Evidence

Codex reproduced it during the review of pull request 5398, whose changes do not cause it: [review comment](https://github.com/nedsnodes/nedsnodes/pull/5398#discussion_r4729197772) in [review 6100499110](https://github.com/nedsnodes/nedsnodes/pull/5398#pullrequestreview-6100499110). With `iterdir()` returning the matching entry and that entry's `stat()` raising `PermissionError`, `workspace_for()` returned None on both that pull request's base and its head. The fault was injected; real runs were not searched for it. On ned-box, Python 3.14.4 gives the same result for real: in a workspace root with mode 444, which can be listed but not searched, `iterdir()` returns the entry, `entry.is_dir()` returns False and `entry.stat()` raises `PermissionError`.

## What to do

In `workspace_for()`, test the entry whose name matches with a call that raises, such as `entry.stat()` and `stat.S_ISDIR`:
- `FileNotFoundError`, an entry removed between the listing and the stat, and an entry that is not a directory, still return None.
- Any other `OSError` raises the `workspace-io-error` refusal the program already raises elsewhere (for example at line 100), with facts naming the entry and the error, and a next action telling the caller to check that the workspace root and the entry are readable by this user, then retry. `main()`'s existing `except Refusal` handler (line 1381) then emits `{"outcome": "refused", "error": "workspace-io-error", ...}` with exit 1 (`EXIT_REFUSED`), the refusal exit that binding B1 of GHI [Main-gatekeeper — the single check-in gate](https://github.com/nedsnodes/nedsnodes/issues/3), in `docs/issues/3-gatekeeper-build-bindings.md`, sets; use that shape rather than a new one. The detached worker, `run_worker()` (line 884), reaches the same handler.
- The listing error gets the same refusal. Pull request 5398's item 16 does this; if it has not merged, do it here.

One call stays best-effort: in `cancel`, after the request is found already checked in (line 979), `workspace_for()` is called only to remove a leftover workspace, and an error there must not turn the `too-late` answer into a refusal. Pull request 5398 gives `workspace_for()` a `best_effort_cleanup` argument that returns None on an error for that call; keep it, or add it if that pull request has not merged.

Test, each by injecting the fault:
- the matching entry's `stat()` raises `PermissionError`: `status` and `cancel` each emit outcome `refused` with error `workspace-io-error` and exit 1;
- the root's listing raises `PermissionError`: the same;
- the matching entry's `stat()` raises `FileNotFoundError`: `status` answers `unknown` and `cancel` `unknown-request`, each with exit 0;
- a checked-in request whose leftover workspace cannot be checked: `cancel` still answers `too-late` with exit 0.
