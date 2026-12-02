---
issue: "[The Markdown citation checks read a code span that looks like a Markdown link as a link](https://github.com/nedsnodes/nedsnodes/issues/5946)"
---

# The Markdown citation checks read a code span that looks like a Markdown link as a link

Filed by merge-lane-1 on 2026-11-30, from a finding that mac-claude, the GitHub account the Claude reviewer on the user's Mac posts as, reproduced while reviewing a pull request. The likely owner is the agent-seat MD-skills-2, which made the last change to both programs, in commit 7f07103df.

## What goes wrong

When a line of a Markdown file holds a backtick code span whose text looks like a Markdown link, `scripts/md-drift-lint.py` reads that text as a link. When its target is not a file, the lint reports `link target does not exist: <target>`. `scripts/dangling-path-citation-check.py` reports the same finding when the line is one a pull request adds or changes, because it takes its findings for Markdown files from the lint. A code span is literal text, not a link, so the finding is false.

Reproduced on main at efdf4ad80, on ned-box, with this file committed as `docs/repro/code-span-repro.md` on a scratch branch:

```
# Repro

The search pattern `[a](b)` matched nothing.

The search pattern `\[\s*["'](claude)["']` matched nothing.

Outside code spans, [a link](missing-file.md) is a real link.
```

`python3 scripts/dangling-path-citation-check.py --base origin/main docs/repro/code-span-repro.md` printed these findings and exited 1, and `python3 scripts/md-drift-lint.py docs/repro/code-span-repro.md` printed the same three:

```
docs/repro/code-span-repro.md:3: link target does not exist: b
docs/repro/code-span-repro.md:5: link target does not exist: claude
docs/repro/code-span-repro.md:7: link target does not exist: missing-file.md
```

The findings for lines 3 and 5 are false: each target is inside a code span. The finding for line 7 is correct, and shows the check still works on a real link.

The first real line it shows on is line 1306 of [nn-systems/handoff/docs/handoff-architecture-overview-proposed-improvements-or-changes-entries.md at f0ecceb6](https://github.com/nedsnodes/nedsnodes/blob/f0ecceb6c3c468df26c019d12da5b937fee03e29/nn-systems/handoff/docs/handoff-architecture-overview-proposed-improvements-or-changes-entries.md?plain=1#L1306). [PR 4606](https://github.com/nedsnodes/nedsnodes/pull/4606) adds that line, and it quotes the search pattern `\[\s*["'](claude)["']…` in backticks. mac-claude ran `scripts/dangling-path-citation-check.py --base 4438440833c4` on that file at f0ecceb6c; it printed `:1306: link target does not exist: claude` and exited 1. That result is in [merge-lane-1's review 6109739540 of PR 4606](https://github.com/nedsnodes/nedsnodes/pull/4606#pullrequestreview-6109739540), in its inline finding on that line.

## Why it matters

`scripts/merge-gate.sh` runs neither program (`grep -n "md-drift-lint\|dangling-path-citation-check" scripts/merge-gate.sh` finds nothing on main at efdf4ad80), so the false finding does not hold a merge. It reaches an author at push time, through `nn-systems/general-tools/claude-code-bash-git-push-of-markdown-change-citation-checks-reminder-hook.py`, which tells the agent to run the citation checks. The author then has to see that the finding is false and pass over it by hand. GHI [Test the agent-instructions files: a Vale trial for the style-guide word checker, and md-drift-lint findings on changed lines block the merge](https://github.com/nedsnodes/nedsnodes/issues/1990) would make md-drift-lint's findings on changed lines block the merge, and then this false finding would stop a merge.

## Cause

`MARKDOWN_LINK` (`scripts/md-drift-lint.py:101`) is a regular expression matched over the whole raw line. The lint skips fenced code blocks, but nothing removes inline code spans before the match. Three places match it this way:

- `check_markdown_links` in `scripts/md-drift-lint.py` (line 385), which emits the false finding above.
- `referenced_files` in `scripts/md-drift-lint.py` (line 316), which collects the files a line cites, for the checks that read those files.
- `citation_tokens_on_line` in `scripts/dangling-path-citation-check.py` (line 75; the match is on line 79), which collects the paths a line cites for the scan of citations of removed paths. A code span such as `[x](some/removed/path)` would be reported as citing that path (unverified: not reproduced).

The root cause is the one GHI [Replace the hand-written parsers in the project's hooks and scripts with real parsers](https://github.com/nedsnodes/nedsnodes/issues/1196) names: these programs read Markdown with regular expressions instead of a parser. Its build step 3 moves `scripts/md-drift-lint.py` onto the shared Markdown module, `nn-systems/general-tools/markdown_commonmark_parser_with_tables__common.py`. That step does not name `scripts/dangling-path-citation-check.py`, which calls `lint.MARKDOWN_LINK` on the raw line itself, so line 79 would still need a fix after step 3 lands unless it reads its links through the lint's parsed result.

## Next action

The owner fixes all three places so that a link inside a code span is not read as a link:

1. Give `scripts/md-drift-lint.py` one function that returns a line's link targets with code spans left out, and make `check_markdown_links`, `referenced_files` and `citation_tokens_on_line` all call it instead of matching `MARKDOWN_LINK` themselves. Link reading then changes in one place, and GHI 1196's step 3 cannot miss `scripts/dangling-path-citation-check.py`.
2. Inside that function, prefer the shared Markdown module, as GHI 1196's step 3 plans, because a parser reads every code span as CommonMark does. Strip code spans by hand only if that module cannot be used there; the stripping must then handle code spans opened by more than one backtick, such as ``` `` `[a](b)` `` ```, as well as single ones.
3. Add these tests, each of which must pass after the fix: for `md-drift-lint.py` and `dangling-path-citation-check.py`, the input above, where lines 3 and 5 give no finding and line 7 still gives one; for `referenced_files`, a line whose only link target is inside a code span collects no file; and for the scan of citations of removed paths, a change that removes a file while another Markdown file cites it only inside a code span, such as `` `[x](some/removed/path)` ``, gives no finding. That last test also settles the claim marked unverified above.
