---
issue: "[The approval-walk answer program's item_title reads item openings with its own grammar instead of the item finder's, so the title search misses earlier messages](https://github.com/nedsnodes/nedsnodes/issues/4997)"
---

# The approval-walk answer program's item_title reads item openings with its own grammar instead of the item finder's, so the title search misses earlier messages

## Reproduction

The pre-show step of `nn-systems/skills/walk-me-through/walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py` searches earlier messages for each waiting item's title, so that a user-ruling already given on the item is shown before the item is presented again. The program takes each title from the item's heading or opening line with its function `item_title`. The item finder, `nn-systems/skills/walk-me-through/walk_me_through_approval_walk_minutes_and_walk_document_item_finder__common.py`, decides which lines are item headings and openings. `item_title` reads those lines with patterns of its own, and in three cases the item finder reads a line as an item's heading or opening while `item_title` gives a title that an earlier message naming the item does not hold.

merge-lane-3's changes-requested review [6068214989](https://github.com/nedsnodes/nedsnodes/pull/4886#pullrequestreview-6068214989) of [PR 4886](https://github.com/nedsnodes/nedsnodes/pull/4886) raised the three cases as findings 7, 8 and 9 of its inline findings: the Claude reviewer's finding on `separators`, and Codex findings 048145209e5e and a0b6323cf2c5. The review asks for each to be fixed in a later pull request, because main already had each defect. PR 4886 closed on 2026-11-26 without merging, and [PR 5026](https://github.com/nedsnodes/nedsnodes/pull/5026), of the same title, replaced it and merged the same day as [4804d3fb66209ee75be75b07934147da6a163b26](https://github.com/nedsnodes/nedsnodes/commit/4804d3fb66209ee75be75b07934147da6a163b26). merge-lane-3 reproduced all three on main at [3e67fb9e7f9e24684740fdceb44ca1f7c4c03ebc](https://github.com/nedsnodes/nedsnodes/tree/3e67fb9e7f9e24684740fdceb44ca1f7c4c03ebc) on 2026-11-25, before PR 5026, with the script below, and reran the script on main at [1ebb20bb3723a5cb47d5945826b538d48c748a94](https://github.com/nedsnodes/nedsnodes/tree/1ebb20bb3723a5cb47d5945826b538d48c748a94) on 2026-11-29. The results given here are the rerun's. Save the script as `probe.py` and run `python3 -B probe.py` from the root of a checkout:

```python
import importlib.util, sys
from pathlib import Path
here = Path("nn-systems/skills/walk-me-through")
def load(name, file):
    spec = importlib.util.spec_from_file_location(name, here / file)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module
check = load("check", "walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py")
finder = load("finder", "walk_me_through_approval_walk_minutes_and_walk_document_item_finder__common.py")
search = load("search", "walk-me-through-approval-walk-item-title-search-user-messages-in-session-dialogs-and-lines-in-walk-minutes-print.py")
document = ("# Approval-walk\n\n## Items 3 and 4 of 9: two fixes\n\n### Item 3, Follow-up\n\nBody.\n\n"
            "- **Item 4 of 9** — the first\n\nBody.\n\n**Item 5 of 9: Keep this** (but not that)\n---\n\nBody.\n")
openings = finder.item_opening_lines(document, finder.markdown_parser())
lines = document.split("\n")
print("openings the finder reads:", {lines[line]: numbers for line, (numbers, _) in openings.items()})
print("unit starts:", [lines[start[-1]] for start in finder.item_unit_starts(finder.markdown_parser().parse(document), lines)])
for line, earlier_message, numbers in [
        ("### Item 3, Follow-up", "Item 3 of 9: Follow-up", ["3"]),
        ("- **Item 4 of 9** — the first", "Item 4 of 9: the first", ["4"]),
        ("- **Item 4** — the first", "Item 4: the first", ["4"]),
        ("**Item 5 of 9: Keep this** (but not that)", 'He decided "Keep this (but not that)" on Monday.', ["5"]),
        ("## **Item 5 of 9: Keep this** (but not that)", 'He decided "Keep this (but not that)" on Monday.', ["5"])]:
    title = check.item_title(finder, line)
    found = title in earlier_message and search.title_matcher(title, numbers)(earlier_message)
    print(f"{line!r}: title {title!r}; finds {earlier_message!r}: {found}")
```

The `found` test mirrors the title search: the search first selects lines that hold the title as a fixed string, then keeps those `title_matcher` accepts. On main the script prints that the item finder reads `### Item 3, Follow-up` and `- **Item 4 of 9** — the first` as openings of items 3 and 4 under the shared heading, and the Setext heading `**Item 5 of 9: Keep this** (but not that)` as the start of item 5. Every line then prints `False`, except the last, the ATX heading `## **Item 5 of 9: Keep this** (but not that)`, which prints `True`:

1. A dash after the closing bold. `item_title`'s `separators`, `[ :,.;]*`, holds no dash, although the item finder's `ITEM_LABEL` accepts a dash after the bold closes. For `- **Item 4 of 9** — the first`, and for the form without a count, `- **Item 4** — the first`, `item_title` gives `— the first`, which an earlier message `Item 4 of 9: the first` or `Item 4: the first` does not hold.
2. A heading label without a count. Under a heading several items share, the item finder reads `### Item 3, Follow-up` as item 3's opening through `ITEM_LABEL_WITHOUT_COUNT`. `item_title` reads only `HEADING_COUNT` and `ITEM_LABEL`, and neither matches this line, so it gives the whole line without its `#` marks, `Item 3, Follow-up`, and misses an earlier message that says `Item 3 of 9: Follow-up`.
3. The text after the bold in a Setext heading. For `**Item 5 of 9: Keep this** (but not that)` with `---` below it, `item_title` gives `Keep this`, so an earlier message quoting the heading's whole text, `"Keep this (but not that)"`, is missed. The ATX form gives `Keep this (but not that)`, because `item_title` tells a heading from a paragraph by a leading `#`, which a Setext heading does not have.

The pre-show step searches for the titles that `approval_walk_item_title_search_groups` gives, and that function adds a second title for some items, which the short-answer hook's `approval_walk_item_heading_point_without_links` makes from the item's heading. With the titles that function gives, the four messages this script reports as missed are still missed.

## Cases from PR 5026's review

PR 5026's reviews [6070186922](https://github.com/nedsnodes/nedsnodes/pull/5026#pullrequestreview-6070186922) and [6070956419](https://github.com/nedsnodes/nedsnodes/pull/5026#pullrequestreview-6070956419) found cases 4 and 5 below, and its review [6069721467](https://github.com/nedsnodes/nedsnodes/pull/5026#pullrequestreview-6069721467) found case 6, as Codex finding 1ec9fe3e6a4a. The second script below prints `item_title`'s titles and the headings the item finder picks. Save it as `labels.py` in the directory that holds `probe.py`, and run it from the root of a checkout as `python3 -B <that directory>/labels.py`. The results below are from main at [1ebb20bb3723a5cb47d5945826b538d48c748a94](https://github.com/nedsnodes/nedsnodes/tree/1ebb20bb3723a5cb47d5945826b538d48c748a94):

```python
import contextlib, io, tempfile
from pathlib import Path
with contextlib.redirect_stdout(io.StringIO()):
    exec(Path(__file__).with_name("probe.py").read_text())
for line in ["## Item 3 of 10 (revised): New", "## Item 3 of 10 (revised again): New", "## Item 3 of 10, revised twice: New",
             "## Item 3 of 10, revised again: New", "## **Item 3 of 10 revised**: New",
             "## __Item 3 of 9 revised__: the first", "**Item 3 of 9 (revised again):** New More.",
             "- **Item 3 of 9: Keep *this*** More detail."]:
    print(repr(line), "->", repr(check.item_title(finder, line)))
for heading in ["## Item 3 of 10: New", "## Item 3 of 10 (revised again): New", "## __Item 3 of 10 revised__: New",
                "## Item 3 of 10: Revised estimates"]:
    path = Path(tempfile.mkdtemp()) / "walk.md"
    path.write_text(f"## Item 3 of 9: Old\n\nBody.\n\n{heading}\n\nBody.\n")
    lines = path.read_text().split("\n")
    units = finder.waiting_item_units(path, "item 3 of 9", ["3"], "9", finder.markdown_parser())[1]
    print(repr(heading), "->", [lines[unit[3]] for unit in units])
```

4. `item_title` keeps some `revised` labels in the title. It drops the plain label: `## Item 3 of 10 (revised): New` gives `New`. It keeps each of these:

   | Line | Title `item_title` gives | Right title |
   |---|---|---|
   | `## Item 3 of 10 (revised again): New` | `(revised again): New` | `New` |
   | `## Item 3 of 10, revised twice: New` | `revised twice: New` | `New` |
   | `## Item 3 of 10, revised again: New` | `revised again: New` | `New` |
   | `## **Item 3 of 10 revised**: New` | `revised: New` | `New` |
   | `## __Item 3 of 9 revised__: the first` | `revised: the first` | `the first` |
   | `**Item 3 of 9 (revised again):** New More.` | `(revised again):` | `New More.` |

   This has two effects. First, a cold-read-fast-read that ran ahead on an item before the item had a number counts for the item only when the first line of the text it read has the item's title now; so `earlier_read_texts_of_item` skips such a read of an item titled `New` for each of the first four headings and for `## __Item 3 of 10 revised__: New`. Second, the title search misses `Item 3 of 9: the first` for the `__` heading, and `Item 3 of 9: New More.` for the last line when it stands under the heading `## Items 2 and 3 of 9: two`. For the first four headings the title search finds `Item 3 of 9: New`, through the second title.
5. The item finder reads a title that begins with `Revised` as the label (Codex finding b4427f80cee3). In a document that has `## Item 3 of 9: Old` and then `## Item 3 of 10: Revised estimates`, `waiting_item_units` picks the second heading for `item 3 of 9`. With `## Item 3 of 10: New` as the second heading it picks the first, and with `## Item 3 of 10 (revised again): New` the second; both are right. The item finder also misses the label in `## __Item 3 of 10 revised__: New`: with that as the second heading it picks the first.
6. A title's inner emphasis loses its end. `- **Item 3 of 9: Keep *this*** More detail.` gives `Keep *this`, and the right title is `Keep *this*`. Whether the title search should also find a message that leaves out the inner `*` marks is not part of this GHI.

## What PR 5026 changed

PR 5026 rewrote `item_title`. Since then the ATX form of case 3 gives the whole title, and case 1's form without a count gives `— the first`, as the counted form does. Its description's first `#root_cause` line says only that `item_title` now reads the item finder's `ITEM_LABEL`, and its `#root_cause_not_fixed` line names this GHI for the `revised` label, which the two programs still read differently.

## Why it matters

The pre-show step exists so that an item the user has already decided is not put to him again as if new. A missed earlier message means the user may be asked again to decide an item he decided before, and nothing reports that the search missed. The cases share one cause: the answer program and the item finder do not read an item's opening with one grammar.

## What to do

Fix the cases at the cause, by reading each opening's title from the item finder's own parse instead of from patterns of `item_title`'s own. `item_title` is given one line, and one line cannot tell a Setext heading from a paragraph, so move the title reading into the item finder, as one function that returns the title of each opening and heading the finder reads, from the label `ITEM_LABEL` or `ITEM_LABEL_WITHOUT_COUNT` matched and the heading token markdown-it gave, and have the answer program call that function. Take the place where the emphasis closes from the emphasis pairs markdown-it's parse gives, not from `scanDelims`, which `emphasis_closer` uses now. The same function also reads the `revised` label, in place of two readings: `REVISED`, by which the item finder decides that a heading supersedes an earlier one, and `APPROVAL_WALK_ITEM_HEADING_REVISED_LABEL_REGEX`, which `item_title` uses. For both uses it must tell a label, such as `(revised again)`, `, revised twice:` or the one in `**Item 3 of 10 revised**`, from a title whose first word is `Revised`, such as `: Revised estimates`. These examples are cases the tests must hold; the rest of the boundary is for the fix to settle. As they are now, neither of these two patterns can serve both uses, as PR 5026's `#root_cause_not_fixed` line says. A narrower `REVISED` silently picks a superseded heading, as PR 5026's review showed, so add `waiting_item_units` tests of documents whose two headings name the same total and of documents whose headings name different totals. A heading with a label is picked over the earlier one in both; without one, `waiting_item_units` picks the heading with the total asked for, or raises `UnusableRange` when both name that total, and `: Revised estimates` must give the same results as `: New`. GHI [The walk check program does not read a `#new` line that a shared setext heading shows above its underline](https://github.com/nedsnodes/nedsnodes/issues/4245) describes the same kind of fix, moving a rule into one item-finder function that both programs read. Add a test for each case above, and a test that, for every opening and heading in the item finder's own test documents, checks that the title the new function gives is found by `title_matcher` in a message written as `Item N of M: <title>`, so that the next form the two programs read differently fails a test. The agent-seat cold-read-improvement, which wrote main's `item_title` in commit c342ba926 and is the author of PR 5026, owns this fix. When every case above gives the right result on main, record that outcome in this GHI-MD and close the GHI as completed.
