---
issue: "[Genre-suffix naming for non-reviewable documents (-log, -report, -capture), and mechanical exclusion from the review instruments](https://github.com/nedsnodes/nedsnodes/issues/152)"
kind: design
---

# Genre-suffix naming for non-reviewable documents (-log, -report, -capture), and mechanical exclusion from the review instruments

Documents that only report what happened are not reviewable the way work-directing documents are, and today nothing marks which is which. The sanity-check runner's operating rules, in the docstring of `scripts/sanity-check-adversarial-prompts.py`, already state the exclusion in prose — it applies to actionable MDs (designs, specs, skills, plans) and never to records, defined there as documents that only report what happened — but an agent must judge each file to honor it, and judgment is what this project replaces with mechanism wherever it can.

**The naming rule.** The last token of a filename stem, the name without its extension, is the standard genre word, so a glob can find it; the earlier tokens are this project's own subjects and actions, so the name documents itself. Three genre words cover the non-reviewable class:

- `-log` — an account that accumulates entries over time (the outcomes of each approval-walk item, decision logs).
- `-report` — the point-in-time output of one run (a review's findings, a scorecard).
- `-capture` — an artifact saved off a real run (the payload of a live check-in).

"Record" is rejected as the umbrella: it carries three meanings already (a database row, records management's authoritative account, an architecture decision record), and the files it would cover are not one kind. "Specimen" is rejected for `-capture` because this project already uses it for an example of a kind of thing shown to a reviewer ("a specimen input is listed read-first and marked not-for-review", in the sanity-checker seat-brief since deleted: `git show 3c0331bf2:docs/agents/sanity-checker-instructions.md`); a captured payload is not an example of a kind.

**The mechanism.** The review instruments — `scripts/sanity-check-adversarial-prompts.py` and the cold read's `nn-systems/cold-read/cold-read-grid.py` — refuse a target whose filename stem, the name without its extension, ends in a genre suffix, matched case-sensitively, as `cold-read-grid.py` matches it (`cold-read-grid.py` already does; the sanity check does not yet), and say which rule fired rather than silently doing nothing. A refused target exits 2 before any record is made or reviewer launched. There is no override: to review such a file, rename it out of the genre or amend this design. The suffixes are the three above, which `docs/nedsnodes-wiki/nedsnodes-file-naming-and-location-standards.md` § Filename suffixes defines among its six; in code the list is today `UNREVIEWABLE_TARGET_GENRE_SUFFIXES` in `nn-systems/cold-read/cold-read-grid.py`. Announcing the refusal makes a wrong refusal visible instead of silent. A suffix list can still miss a genre nobody anticipated, and a file it misses is reviewed like any other.

**The rename pass.** Four to six committed files are genuinely in this class, among them `nn-systems/main-gatekeeper/main-gatekeeper-first-live-check-in-record.md` (a captured payload) and `docs/issues/3-slice-6-review-evidence-not-built.md` (a decision account). Under `docs/nedsnodes-wiki/nedsnodes-file-naming-and-location-standards.md` § Filename suffixes, a `.md` file with one of these suffixes is a log kept in the log-store, never in git, unless it is a GHI-MD; so a file this pass covers that is not a GHI-MD moves to the log-store. Each rename fixes every citation of the old path in the repository's files in the same commit as the rename, so nothing points at a dead path; log-store files, being logs, are not rewritten. Before each rename is committed, `scripts/dangling-path-citation-check.py --only-citations-of-removed-paths` shows no citation of the old path is left.

**Open, for the user:** whether the two gitignored working directories `sanity-check-records/` and `md-review-records/` (md-review is the cold read's former name; the cold read now writes `cold-read-records/`) rename to match, or keep their name as machine-local material that never enters the review path anyway.

This settles a question left open under GHI [Build draft-md: the drafting-stage skill run before md-review (user-ruled 2026-08-22)](https://github.com/nedsnodes/nedsnodes/issues/142): documents that record decisions keep their ruling stamps as content, because the genre suffix takes them out of the review path entirely — no exception clause is needed inside the drafting rules (see `docs/issues/142-draft-md-skill-design-notes.md`, the paragraph that opens "Settled 2026-08-23 by the genre-suffix ruling").

Search receipt: `gh issue list --state all --search "naming convention suffix"` returned nothing; `--search "md-review exclude records"` returned no issue on this subject (2026-08-23).

— filed from session https://claude.ai/code/session_01F9s9L5vPfehGRgrDHoc4Pk (doctrine-queue-drain seat)

## Deferred-decisions

- Whether `nn-systems/cold-read/cold-read-fast-read.py`, which was added after this design was filed, refuses these targets too, to be settled when the remaining instruments are built.
- Whether the refusal exempts a GHI-MD, which `docs/nedsnodes-wiki/nedsnodes-file-naming-and-location-standards.md` exempts only from being a log: `cold-read-grid.py` refuses a GHI-MD whose name ends in a genre suffix, as it refused this one, a design, while its name ended in `-log`. To be settled when the remaining instruments are built.
- The full list of committed files the rename pass covers, beyond the two named, to be settled by a search of the tracked files when the pass is built.
- Which suffix each file the rename pass covers takes, decided per file when the pass is built.
- Whether the sanity check also refuses a `--context` document whose stem ends in a genre suffix, or only its `--target`, to be settled when its refusal is built.
- How a genre suffix composes with `-draft` or `-candidate` (defined in that standards page), such as a draft log, to be settled when the first such file appears.
- Whether programs that write logs, reports or captures build the genre suffix into the names they write, settled per program when the rename pass is built.
- How this design follows the user's later rulings that a filename suffix takes a dot instead of a hyphen, as in `merge-batch.log.md` instead of `merge-batch-log.md` (2026-11-25, item 24 of 62, line 195 of `nedlern@ned-box:/home/nedlern/nedsnodes-logs/walk/ned-box-helper-open-items-approval-walk-2026-11-22-minutes.md`; and 2026-11-28, for the log-store's files, GHI [Give the log-store's files whose stems end in -log, -report, -capture, -draft, -candidate or -analysis the dot form, by a script run right after the pull request that changes the programs naming them](https://github.com/nedsnodes/nedsnodes/issues/5539)), under which the hyphen form that the naming rule above uses stays until the pull request that renames a suffix's files and changes the programs that read them: which form the rename pass gives its files, and whether the review instruments refuse the hyphen form, the dot form or both, `cold-read-grid.py` included, and from one shared list of suffixes or each from its own, to be settled when the rename pass and the remaining instruments are built.
