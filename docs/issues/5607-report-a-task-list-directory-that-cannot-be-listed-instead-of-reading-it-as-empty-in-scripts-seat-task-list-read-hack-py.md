---
issue: "[Report every task list and task file that `scripts/seat-task-list-read-hack.py` leaves out of its answer](https://github.com/nedsnodes/nedsnodes/issues/5607)"
---

# Report every task list and task file that `scripts/seat-task-list-read-hack.py` leaves out of its answer

The program has three defects in which its output says, or leaves the reader to conclude, that everything was read when something was not:

1. A task list directory that cannot be listed is read as an empty list.
2. When the Mac sends a warning with its task lists, the output says the Mac's lists were read in full even when one of them was not, such as a task list that is a symlink, which the same output names as not read.
3. In a store copied from the other machine, a task file that is a symlink, or a second hard link to another task file, is left out without notice.

A machine's store is its `~/.claude/tasks` directory, which holds its task lists. The program reads its own machine's store in place. It reads the other machine's store by having that machine send the store as one tar archive, which the program unpacks into a temporary directory.

## Reproduction

### Defect 1

Run by merge-lane-1 on ned-box on 2026-11-29, Python 3.14, on main at f2d7d7f76 and again at 712404452, with the same result. A temporary home directory holds one task list, `.claude/tasks/list-a`, with one open task in `1.json`. With `HOME` set to that directory, `scripts/seat-task-list-read-hack.py --seats --machine ned-box` prints:

| Mode of `list-a` | Line printed for the list | Exit code |
|---|---|---|
| 700 | `list-a  ned-box  1 open  1 total  list-a` | 0 |
| 000 | `list-a  ned-box  0 open  0 total  list-a` | 0 |

The script is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-1/ghi-drafts/pr-5544-5547-5558-main-defects-repro/repro.py`, case 7; run it as `python3 repro.py <checkout>`. The fault was injected by changing the directory's mode. No real run was searched for it.

### Defects 2 and 3

Run by merge-lane-1 on ned-box on 2026-11-29, Python 3.14, on main at 712404452, which is the merge of pull request [Seat task list reader: succeed on a fully read empty store, and refuse a child it cannot stat](https://github.com/nedsnodes/nedsnodes/pull/5558). The script makes its own stores and archives them with ned-box's `tar`, and a fake ssh runner returns the archive and, as the Mac's warning, a line of standard error. No real task list was read, and the Mac's own `tar` was not run. Each store's `list-a` holds the open task `1.json`, and the table's second column says what else the store holds. `--seats` on the copied store printed `list-a` with 1 open and 1 total in every row, and:

| Defect | Also in the store | Mac's warning | What the output says was not read | Says "mac's task lists arrived in full and were read" | Exit code |
|---|---|---|---|---|---|
| none | nothing | yes | nothing | yes | 1 |
| none | a second task list, a symlink to a directory that holds one task | no | the symlink | no | 1 |
| 2 | the same symlink | yes | the symlink | yes | 1 |
| 2 | `list-a/2.json`, a plain file that is not valid JSON | yes | `2.json` | yes | 1 |
| 3 | `list-a/2.json`, a symlink to a task file outside the store | no | nothing | no | 0 |
| 3 | `list-a/2.json`, a second hard link to `list-a/1.json` | no | nothing | no | 0 |
| 2 and 3 | either of the two links in the rows above | yes | nothing | yes | 1 |

In every row with a warning the exit code would be 1 for the warning alone. Defect 3 without a warning is the same with `--every-task-list` and with `--seat list-a`, and whether ned-box reads the Mac's store or the Mac reads ned-box's. The same stores read in place, as the machine's own, show the symlinked task list, and show `list-a` with 2 tasks in both cases of defect 3.

Before that merge, on main at 8b5c79663, the symlinked task list was also left out without notice, with exit code 0 when there was no warning. The pull request fixed that part.

The script is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-1/ghi-drafts/seat-task-list-reader-copied-store-skipped-links-repro/repro.py`; run it as `python3 repro.py <checkout>`.

Both defects were found, and first reproduced, in round 2 of the review of that pull request. Codex found defect 2 and reproduced it with a symlinked task list, as finding 3d2faf914e5e, in `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-helpers/cx/pr5558-07e0e1dd/codex-code-review-report.md`; merge-lane-1 added the case with invalid JSON. mac-claude found and reproduced defect 3, in [its inline comment 4730521969](https://github.com/nedsnodes/nedsnodes/pull/5558#discussion_r4730521969). No real run was searched for either; mac-claude, in rounds 1 and 2 of that review, found no symlink and no hard-linked task file in ned-box's live store, and the Mac's was not searched.

## Why it happens

Defect 1: `read_tasks()` lists a task list with `directory.glob("*.json")`. `Path.glob()` yields nothing, and does not raise, for a directory it cannot list. The function returns the names of the task files it could not read, but a directory it could not list is not among them.

Defect 2: `read_task_lists()` calls `settle_fetch_problem(problem, unpacked is not None)`, so a Mac warning is printed as "mac's task lists arrived in full and were read" whenever an archive was unpacked at all, even when unpacking it left something out. The sentence is settled before the unpacked task files are read, so it cannot know whether they could be.

Defect 3: tar sends a symlink, or a second hard link to a file already in the archive, as a link member. `unpack_task_store_members()` reports a link at the top level of the store, where task lists are, but passes over one inside a task list with a bare `continue`.

## Why it matters

An agent that reads another agent-seat's task list is told, in defect 1, that the list is empty; in defect 2, that the Mac's lists were read in full when one was not; and in defect 3, that the list holds fewer tasks than it does. Defect 1, and defect 3 without a warning, come with the exit code for "everything asked for was read".

The reviewer mac-claude found defect 1, and reproduced it, in round 1 of the review of pull request [Seat task list reader: succeed on a fully read empty store, and refuse a child it cannot stat](https://github.com/nedsnodes/nedsnodes/pull/5558); [review 6101257325](https://github.com/nedsnodes/nedsnodes/pull/5558#pullrequestreview-6101257325) grades it. [Review 6102133429](https://github.com/nedsnodes/nedsnodes/pull/5558#pullrequestreview-6102133429) grades defects 2 and 3, and asks neither of that pull request. It causes none of the three: main had them before it.

## What to do

### Defect 1

Open pull request [Seat task list reader: report an unlistable task list, and keep readable lists beside a child that cannot be stat'd](https://github.com/nedsnodes/nedsnodes/pull/5686) does this, so do not start it a second time. At its head ea624327a, merge-lane-1 ran the four invocations below on a task list directory of mode 000: each named the directory in the notice and exited 1. The pull request has a test for each except `--seat list-a --task 1`, whose notice comes in a refusal; add that test once the pull request has merged, unless it has gained one by then.

In `read_tasks()`, list the directory with a call that raises, such as `sorted(path for path in directory.iterdir() if path.suffix == ".json")`. When it raises `OSError`, return no tasks and the directory's own name in the list of unreadable names. The function's three callers already print those names and end with `EXIT_SOMETHING_COULD_NOT_BE_READ`. The notice they print, from `unreadable_files_notice()`, says "These files could not be read", and tells the reader to open an unreadable file, so reword both lines to cover a directory too. The count line may still print `0 open 0 total`, because the notice follows it and the exit code says something was not read, as when a list's only task file cannot be read.

Test it by giving a task list directory mode 000 and running `--seats`, `--every-task-list`, `--seat list-a` and `--seat list-a --task 1`: in each the notice itself names the directory, and the program exits with `EXIT_SOMETHING_COULD_NOT_BE_READ`.

### Defect 2

Remove the claim, because the program cannot know it when it settles the warning. Print what the Mac said as "mac's forced command also said: …" and "Tell the user what it said.", the wording `mac_warned_about_unreadable_archive_notice()` already has, whatever was read, and change the heading "Read in full, but with a warning:" to one that claims nothing, such as "Warning:". Print the warning under that heading even when the archive could not be unpacked. What was not read is already named apart from it, under "This answer is incomplete; what follows was not read." or in the notice about unreadable files. `settle_fetch_problem()`, `mac_sent_with_warning_notice()` and the class `ReadInFullWarning` are then not needed; `print_problems()` picks out warnings by `MacSentWithWarning`. A warning still ends the run with `EXIT_SOMETHING_COULD_NOT_BE_READ`. Put the heading in one constant, and have every case in `scripts/seat-task-list-read-hack-test.py` that looks for the old heading, present or absent, look for the constant, because a case that asserts the old text is absent would otherwise pass whatever is printed. The case with a truncated archive then expects the heading. Three cases also look for "arrived in full and were read", words this change removes: the case for a Mac that warned and the case for a refusal expect them, and so fail until they expect the new wording, and the case with a truncated archive expects them absent, and so would pass whatever is printed until it expects the new wording instead.

#open_question Should a refusal print the warning under the heading too? A refusal, such as the one for `--seat no-such-seat`, prints every problem after its own message with no heading, because `main()` joins them itself and does not call `print_problems()`, so a change to `print_problems()` alone leaves it without one.

Test it with a Mac warning and, in turn, an archive that holds a readable task list and a top-level symlink, and one that holds a task file that is not valid JSON: the output names what was not read, the warning section equals the expected text exactly, and the program exits with `EXIT_SOMETHING_COULD_NOT_BE_READ`.

### Defect 3

In `unpack_task_store_members()`, for a member one level down, inside a task list:

- Write out a hard link as a plain file is written out: the file it links to is in the same archive, and `archive.extractfile()` returns that file's content for it.
- Report any other member that is not a plain file and whose `Path(name).suffix` is `.json`, as the function already reports a top-level link: add a notice that names it to the list the function returns. Make that test of the name one function, which `read_tasks()` calls too. Report no other name: leaving out a file `read_tasks()` does not read loses no task.

Test each inside a copied task list, beside a readable task. With a hard link to that task, the output shows 2 tasks and the program exits with `EXIT_EVERYTHING_ASKED_FOR_WAS_READ`. With a symlink named `2.json`, the output shows the readable task and names the symlink, and the program exits with `EXIT_SOMETHING_COULD_NOT_BE_READ`. With a symlink whose name does not end in `.json`, the output names nothing as unread and the program exits with `EXIT_EVERYTHING_ASKED_FOR_WAS_READ`.

## Outcome

All three defects are fixed on main, and the issue is closed as completed.

- Defect 1 and defect 2: pull request [Seat task list reader: report an unlistable task list, and keep readable lists beside a child that cannot be stat'd](https://github.com/nedsnodes/nedsnodes/pull/5686). Its commit db326e489 drops the claim that a Mac that warned was read in full.
- The `--seat list-a --task 1` test that defect 1's section asks for: pull request [Seat task list reader: a case for --task on an unlistable list, and the docstring names any hard-linked file and what an OSError ends](https://github.com/nedsnodes/nedsnodes/pull/5816).
- Defect 3: pull request [Seat task list reader: a copied hard link reads only a plain file's data, and the docstring names each task file it does not read](https://github.com/nedsnodes/nedsnodes/pull/5899).

The open question under defect 2, whether a refusal also prints the warning under the heading, was not ruled on. No defect waits on its answer.
