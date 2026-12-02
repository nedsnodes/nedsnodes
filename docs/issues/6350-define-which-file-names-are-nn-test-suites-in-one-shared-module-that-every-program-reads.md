---
issue: "[Define which file names are nn-test-suites in one shared module that every program reads](https://github.com/nedsnodes/nedsnodes/issues/6350)"
---

# Define which file names are nn-test-suites in one shared module that every program reads

## What is wrong

The rule for which files are nn-test-suites is the list of name endings the glossary gives: `-test.py`, `__test.py`, `-test.sh` and `__test.sh`. Four programs each hold their own definition of that rule, written out in their own code:

- `scripts/run-all-test-suites.py`: the git pathspecs `TEST_SUITE_PATHSPEC` and `DOUBLE_UNDERSCORE_TEST_SUITE_PATHSPEC`;
- `scripts/pull-request-review-plan.py`: `PYTHON_NN_TEST_SUITE_FILE_NAME_ENDINGS`, and the matcher in `program_suites_in_directory_at_revision`;
- `scripts/dangling-path-citation-check.py`: `PROJECT_TEST_FILE_STEM_ENDINGS`;
- `nn-systems/general-tools/python_source_tool_message_to_agent_string_collector__common.py`: `path_is_test_file`.

This has already caused defects. [PR 6304, Shared Python modules end __common.py and their tests __common__test.py](https://github.com/nedsnodes/nedsnodes/pull/6304) added the `__test.py` ending. Its change reached some of these definitions and missed others. Findings 6, 7, 8, 10 and 11 of [GHI 6316, Follow-ups of PR 6304](https://github.com/nedsnodes/nedsnodes/issues/6316) each name a definition that missed it or a test that did not cover it. [PR 6319, Review plan and citation check recognize __test suite names](https://github.com/nedsnodes/nedsnodes/pull/6319) fixes the review plan's and the citation check's definitions by hand. The next change to the endings will miss definitions again unless they are one.

## What to do

In one pull request:

1. Add one shared module in `nn-systems/general-tools/`, where [GHI 1123, the design for shared helpers](https://github.com/nedsnodes/nedsnodes/issues/1123), puts shared modules. Name it with the new-name-propose-and-check-fresh-agent subagent; `nn_test_suite_file_names__common.py` is a starting proposal. The module holds the endings as a constant. From it, it gives a function that takes a path string and says whether its name ends in one of them, and the git pathspecs `run-all-test-suites.py` passes to `git ls-files`. Whether git tracks the file stays the caller's check.
2. Change each of the four programs above to take the rule from that module, loading it the way each already loads other `__common` modules, and delete its own definition. Where two definitions disagree today, the module takes the one that matches the glossary.
3. Search the Python and shell programs on `main` that are not tests, with `git grep -n -e '-test\.py' -e '__test\.py' -e '-test\.sh'`, for another definition of the endings, and move each one found to the module as well.
4. Add a test of the module that lists paths which are and are not nn-test-suites, such as `a-test.py`, `a__common__test.py` and `test.py`. Add a test, as GHI 1123's ruling 5 describes, that fails when a program other than the module defines the endings again.

Done means: `git grep` finds the endings defined only in the module and its tests, and the glossary entry still lists them.
