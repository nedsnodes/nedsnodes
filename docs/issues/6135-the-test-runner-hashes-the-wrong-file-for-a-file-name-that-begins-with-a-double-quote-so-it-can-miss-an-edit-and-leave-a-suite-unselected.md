---
issue: "[The test runner hashes the wrong file for a file name that begins with a double quote, so it can miss an edit and leave a suite unselected](https://github.com/nedsnodes/nedsnodes/issues/6135)"
---

# The test runner hashes the wrong file for a file name that begins with a double quote, so it can miss an edit and leave a suite unselected

## What is wrong

The test runner `scripts/run-all-test-suites.py` records, for each nn-test-suite it runs, the git blob hash of every file the suite read, and on a later test run leaves a suite out when every recorded hash still matches the checkout. Its function `blob_hashes` hashes those files by writing their paths, one per line, to `git hash-object --no-filters --stdin-paths` ([lines 3994 to 3997 at 4d5101011065038f3eb8344f623dc3dcd12a3b5c](https://github.com/nedsnodes/nedsnodes/blob/4d5101011065038f3eb8344f623dc3dcd12a3b5c/scripts/run-all-test-suites.py#L3994-L3997)):

```python
answer = subprocess.run(
    ["git", "-C", str(top), "hash-object", "--no-filters", "--stdin-paths"],
    input="\n".join(others) + "\n", capture_output=True, text=True,
```

`git hash-object --stdin-paths` reads a line that begins with a double quote as a C-quoted path and unquotes it. So when a checkout holds both `data.txt` and a file literally named `"data.txt"`, quote characters included, git hashes `data.txt` for the line `"data.txt"`, and the test runner records `data.txt`'s hash under the quoted name. An edit to the quoted file then leaves its recorded hash unchanged, and a suite that read it can be left out of the test run although its input changed. When no unquoted twin exists, or the name begins with a double quote but is not a well-formed C-quoted string (such as `"abc`, for which git prints `fatal: line is badly quoted`), git fails on the whole batch and every path in it is recorded as `unknown`.

Both callers of `blob_hashes` reach this code: the hashes recorded after a suite runs ([line 4169](https://github.com/nedsnodes/nedsnodes/blob/4d5101011065038f3eb8344f623dc3dcd12a3b5c/scripts/run-all-test-suites.py#L4169)), and the hashes of the checkout that selection compares with them ([`blob_hashes_of_files_read`, lines 4589 to 4595](https://github.com/nedsnodes/nedsnodes/blob/4d5101011065038f3eb8344f623dc3dcd12a3b5c/scripts/run-all-test-suites.py#L4589-L4595)). Because both sides hash the wrong file the same way, the comparison agrees, and nothing reports the miss.

A file name holding a newline breaks the same one-path-per-line input, from the same root cause: the paths reach git as lines it parses. Such a name can reach `blob_hashes`, because `checkout_files` lists the checkout with `git ls-files -z` and keeps every name whole.

## How it was found and checked

Codex reported it, and reproduced it, as finding `4b4a67c2e58a` in merge-lane-1's round-2 review [6128841125](https://github.com/nedsnodes/nedsnodes/pull/6096#pullrequestreview-6128841125) of pull request [6096](https://github.com/nedsnodes/nedsnodes/pull/6096); the review marked the finding file-for-later. The code it names is already on main, as the lines cited above show.

Reproduced again with git 2.53.0 on ned-box, in an empty repository holding `data.txt` (content `a`) and `"data.txt"` (content `b`):

```
$ printf '"data.txt"\ndata.txt\n' | git hash-object --no-filters --stdin-paths
78981922613b2afb6025042ff6bd878ac1994e85
78981922613b2afb6025042ff6bd878ac1994e85
$ git hash-object '"data.txt"' data.txt
61780798228d17af2d34fce4cfbdf35556832472
78981922613b2afb6025042ff6bd878ac1994e85
```

The first command gives both lines `data.txt`'s hash; naming the files as arguments gives the quoted file its own.

## What to do

Change `blob_hashes` so that git never parses a path out of a line: no path is C-unquoted, and a name holding a newline is hashed whole. Possible directions, for whoever builds the fix to choose between: hash each file's bytes in Python the way git hashes a blob (`blob <size>\0` followed by the content, SHA-1), which needs no git process at all and lets a file that cannot be read be recorded as `unknown` on its own instead of failing the batch; or pass the paths as arguments after `--` in batches kept under the command-line length limit. Add test cases to `scripts/run-all-test-suites-test.py`: a checkout holding both `data.txt` and `"data.txt"`, in which an edit to `"data.txt"` changes its hash and selects the suite that read it; and a checkout holding a file whose name contains a newline, in which an edit to that file changes its hash.
