---
issue: "[Report a changed path or a glossary that cannot be read, instead of leaving it out, in `scripts/new-shared-names-in-changed-files-list.py`](https://github.com/nedsnodes/nedsnodes/issues/5604)"
---

# Report a changed path or a glossary that cannot be read, instead of leaving it out, in `scripts/new-shared-names-in-changed-files-list.py`

## Reproduction

Run on ned-box on 2026-11-29, Python 3.14, on main at f2d7d7f76, in temporary Git repositories. The script is `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-1/ghi-drafts/pr-5544-5547-5558-main-defects-repro/repro.py`; run it as `python3 repro.py <checkout>`. Its cases 5 and 6 are these:

- **A changed path under an unreadable directory (case 5).** A branch adds `hidden/changed.md`, which holds the phrase `fresh-round-word`. `new_shared_names()` lists the new file's path and the phrase. With `hidden/` at mode 000, the same call returns `[]`, and the `unchecked` dictionary it was given stays empty.
- **An unreadable glossary (case 6).** `every_glossary_term(checkout)`, called with no collector, returns `{'some-term'}`. With the glossary file at mode 000 it returns `set()` and raises nothing.

The collector is the `unchecked` dictionary a caller may pass; the lister records in it each source it could not read, under the source's path. The faults were injected by changing file modes. No real run was searched for them.

## Why it happens

- `changed_files()` ends with `if (checkout / path).is_file()`, which leaves out paths the working tree no longer has. `Path.is_file()` answers False, and does not raise, when the path's status cannot be read, so a path that is there but unreadable is left out too.
- `naming_reference_text()` returns an empty string for an `OSError` when it was given no collector, but raises for a byte that is not UTF-8. `nn-systems/cold-read/cold-read-fast-read-new-words-fresh-reader-meaning-check.py`, in `known_words_in_glossaries_and_ordinary_hyphenated_words_list()`, calls `every_glossary_term()` and `ordinary_hyphenated_words()` with no collector.

## Why it matters

- In the first case, a naming check reports that a changed file holds no new shared names when it never read the file. Pull request [New-shared-names lister: report each source it could not search, and raise when the caller passes no collector](https://github.com/nedsnodes/nedsnodes/pull/5547) made the lister report a source it could not search, or raise when the caller gives no collector; this path goes around that.
- In the second, the cold-read check of new words treats a glossary it could not open as having no terms, so it checks words that the glossary defines, and does not say why.

Codex found the first (finding 472d79d5fa7e), and the reviewer mac-claude found the second, in that pull request's reviews: [review 6101257083](https://github.com/nedsnodes/nedsnodes/pull/5547#pullrequestreview-6101257083) grades both. That pull request does not cause them: main had them before it.

## What to do

Make both changes in one pull request:

1. In `changed_files()`, use a check that raises, such as `stat.S_ISREG(path.stat().st_mode)`, and leave a path out only when it is missing (`FileNotFoundError` or `NotADirectoryError`) or is not a regular file. Record any other `OSError` in the collector under that path. `new_shared_names()` then does what it does for any source it could not search: it leaves the error in the caller's collector, or raises when the caller gave none. `changed_files()` takes no collector today. Give it one as a required argument: its caller `new_shared_names()` always has one.
2. In `naming_reference_text()`, raise the error itself, `OSError` or `UnicodeDecodeError`, when there is no collector. That removes the `elif` and its separate case. The cold-read check's `new_words_fresh_reader_meaning_checks_run_into_report_section_and_stderr_lines()` catches only `new_shared_names.GitFailure`, so make it also catch `OSError` and `UnicodeDecodeError` and report them in the way it reports that the glossaries could not be listed, with its message reworded to say "read" as well as "listed".

Tests: a changed file under a directory whose status cannot be read, with and without a collector; and a glossary that cannot be opened and one that is not UTF-8, for `every_glossary_term()` with no collector and for the cold-read check's report.

The agent-seat MD-skills-2 has the follow-up pull request for the findings of review 6101257083 that were left for after the merge. Three of those change the same code: 5005cd802237, 3c64c6a290f0, and the request for a test of a permission error on a glossary. Ask MD-skills-2 for that follow-up's number, and start from main once it has merged.
