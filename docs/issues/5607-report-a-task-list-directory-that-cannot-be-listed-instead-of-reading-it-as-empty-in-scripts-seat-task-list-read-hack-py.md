---
issue: "[Report a task list directory that cannot be listed, instead of reading it as empty, in `scripts/seat-task-list-read-hack.py`](https://github.com/nedsnodes/nedsnodes/issues/5607)"
---

# Report a task list directory that cannot be listed, instead of reading it as empty, in `scripts/seat-task-list-read-hack.py`

## Reproduction

Run on ned-box on 2026-11-29, Python 3.14, on main at f2d7d7f76. A temporary home directory holds one task list, `.claude/tasks/list-a`, with one open task in `1.json`. With `HOME` set to that directory, `scripts/seat-task-list-read-hack.py --seats --machine ned-box` prints:

| Mode of `list-a` | Line printed for the list | Exit code |
|---|---|---|
| 700 | `list-a  ned-box  1 open  1 total  list-a` | 0 |
| 000 | `list-a  ned-box  0 open  0 total  list-a` | 0 |

The script is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-1/ghi-drafts/pr-5544-5547-5558-main-defects-repro/repro.py`, case 7; run it as `python3 repro.py <checkout>`. The fault was injected by changing the directory's mode. No real run was searched for it.

## Why it happens

`read_tasks()` lists a task list with `directory.glob("*.json")`. `Path.glob()` yields nothing, and does not raise, for a directory it cannot list. The function returns the names of the task files it could not read, but a directory it could not list is not among them.

## Why it matters

An agent that reads another agent-seat's task list is told the list is empty, with the exit code for "everything asked for was read". The reviewer mac-claude found this, and reproduced it, in its review of pull request [Seat task list reader: succeed on a fully read empty store, and refuse a child it cannot stat](https://github.com/nedsnodes/nedsnodes/pull/5558); [review 6101257325](https://github.com/nedsnodes/nedsnodes/pull/5558#pullrequestreview-6101257325) grades it. That pull request, which was open when this was written, does not cause it: main had it before it.

## What to do

In `read_tasks()`, list the directory with a call that raises, such as `sorted(path for path in directory.iterdir() if path.suffix == ".json")`. When it raises `OSError`, return no tasks and the directory's own name in the list of unreadable names. The function's three callers already print those names and end with `EXIT_SOMETHING_COULD_NOT_BE_READ`. The notice they print, from `unreadable_files_notice()`, says "These files could not be read", and tells the reader to open an unreadable file, so reword both lines to cover a directory too. The count line may still print `0 open 0 total`, because the notice follows it and the exit code says something was not read, as when a list's only task file cannot be read.

Test it by giving a task list directory mode 000 and running `--seats`, `--every-task-list` and `--seat list-a`: in each the notice itself names the directory, and the program exits with `EXIT_SOMETHING_COULD_NOT_BE_READ`.

That pull request changes the same program, so start from main once it has merged.
