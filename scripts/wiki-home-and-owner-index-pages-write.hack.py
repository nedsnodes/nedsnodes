#!/usr/bin/env python3
"""Write the wiki's home page and one index page per owner from the Markdown file owner table.

Usage:
  python3 scripts/wiki-home-and-owner-index-pages-write.hack.py [--check] [--repository DIR]

The owner table, `docs/nedsnodes-wiki/nedsnodes-markdown-file-owners.json`, names the owners (the
-master agent-seats, merge-lane-2, and `project` for the project as a whole), and the owner of each
tracked Markdown file. From it this program writes:
  - `docs/nedsnodes-wiki/nedsnodes-home.md`: a short guide to the project and the wiki, a link to
    each owner's index page, and the tracked Markdown files the table does not yet list;
  - `docs/nedsnodes-wiki/index/<owner>.md`: each owner's files, in three lists: wiki and guide
    pages, GHI-MDs, and every other Markdown file.
A page's title is its first `# ` heading, else its file name. Links are relative to the page.
A file the table lists but git no longer tracks is dropped from the table when the pages are written,
so a branch that deletes or renames a Markdown file needs only a rerun of this program. The
citation check, scripts/dangling-path-citation-check.py, does not count the table and the pages as
citing a removed path, for the same reason.

With --check it writes nothing and exits 1 when a page it would write differs from the file, naming
each one, so a test or an agent can tell the pages are out of date.

WHAT IT DOES NOT DO OR HANDLE. It does not decide owners: a file the table does not list is shown on
the home page as not yet assigned, and a person or agent adds it to the table. It does not move any
file. It does not remove an index page of an owner taken out of the table; --check names it.

HOW IT CAN FAIL. A table that is not valid JSON, names an owner it does not describe, or gives an
owner a name other than lower-case letters, digits and hyphens, stops the program with exit 1 and the
reason; nothing is written then. A file git tracks but that is missing from the working tree stops it
the same way. The pages are only as current as the last run: nothing reruns it on its own.

Exit codes: 0 pages written (or, with --check, up to date); 1 a failure, or --check found a
difference.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

TABLE = "docs/nedsnodes-wiki/nedsnodes-markdown-file-owners.json"
HOME = "docs/nedsnodes-wiki/nedsnodes-home.md"
INDEX_DIRECTORY = "docs/nedsnodes-wiki/index"
GENERATED_NOTE = ("<!-- Written by scripts/wiki-home-and-owner-index-pages-write.hack.py from "
                  f"{TABLE}; edit the table, not this page. -->")
HEADING = re.compile(r"^#[ \t]+(\S.*?)[ \t]*$", re.MULTILINE)
OWNER_NAME = re.compile(r"^[a-z0-9-]+$")
FRONT_MATTER = re.compile(r"\A---\n.*?\n---\n", re.DOTALL)
GHI_NUMBER = re.compile(r"^docs/issues/(\d+)-")


class Failed(Exception):
    pass


def tracked_markdown(repository):
    result = subprocess.run(["git", "-C", str(repository), "ls-files", "-z", "*.md"], capture_output=True, text=True)
    if result.returncode != 0:
        raise Failed(f"git ls-files failed: {result.stderr.strip()}")
    return sorted(path for path in result.stdout.split("\0") if path)


def title_of(repository, path):
    try:
        text = (Path(repository) / path).read_text(encoding="utf-8", errors="replace")
    except OSError as error:
        raise Failed(f"cannot read {path}, which git tracks: {error}")
    text = FRONT_MATTER.sub("", text)
    match = HEADING.search(text)
    return match.group(1).replace("**", "").strip() if match else Path(path).name


def link(from_page, to_path, text):
    relative = os.path.relpath(to_path, os.path.dirname(from_page))
    return f"[{text.replace('[', '(').replace(']', ')')}]({relative.replace(' ', '%20')})"


def load_table(repository):
    try:
        table = json.loads((Path(repository) / TABLE).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise Failed(f"cannot read the owner table {TABLE}: {error}")
    owners, files = table.get("owners"), table.get("files")
    if not isinstance(owners, dict) or not isinstance(files, dict):
        raise Failed(f"{TABLE} must hold an `owners` object and a `files` object")
    bad_names = sorted(owner for owner in owners if not OWNER_NAME.match(owner))
    if bad_names:
        raise Failed(f"{TABLE} has owner names other than lower-case letters, digits and hyphens: {', '.join(bad_names)}")
    unknown = sorted({str(owner) for owner in files.values() if owner not in owners})
    if unknown:
        raise Failed(f"{TABLE} gives files to owners it does not describe: {', '.join(unknown)}")
    return table


def kind_of(path):
    if path.startswith("docs/issues/"):
        return "issues"
    if path.startswith("docs/nedsnodes-wiki/") or path.endswith("-architecture-overview.md"):
        return "wiki"
    return "other"


def owner_page(repository, owner, description, paths):
    page = f"{INDEX_DIRECTORY}/{owner}.md"
    lines = [f"# {owner}", "", GENERATED_NOTE, "", description, "", link(page, HOME, "Back to the wiki home page")]
    groups = {"wiki": [], "issues": [], "other": []}
    for path in paths:
        groups[kind_of(path)].append(path)
    for kind, title in (("wiki", "Wiki and guide pages"), ("issues", "GitHub issues (GHI-MDs)"),
                        ("other", "Other Markdown files")):
        if not groups[kind]:
            continue
        lines += ["", f"## {title} ({len(groups[kind])})", ""]
        entries = []
        for path in groups[kind]:
            number = GHI_NUMBER.match(path)
            label = title_of(repository, path)
            entries.append((int(number.group(1)) if number else 0, path,
                            f"- {'GHI ' + number.group(1) + ': ' if number else ''}{link(page, path, label)}"))
        lines += [entry for _, _, entry in sorted(entries)]
    return page, "\n".join(lines) + "\n"


def home_page(table, counts, unassigned, gone):
    lines = [
        "# NedsNodes wiki home", "", GENERATED_NOTE, "",
        "NedsNodes (NN) is a software development system run by code, AI agents and the user together: "
        "each step goes to the actor that does it best, and code-prompt-code programs keep the steps that "
        "need no judgment in code. Start with the [README](../../README.md), then the "
        "[project architecture overview](nedsnodes-project-architecture-overview.md). Look up any "
        "unfamiliar term in the [glossary](nedsnodes-glossary.md).",
        "", "## Pages for everyone", "",
        "- [Glossary](nedsnodes-glossary.md) and [SDLC terms](nedsnodes-sdlc-terms.md)",
        "- [Style guide](nedsnodes-style-guide.md)",
        "- [Mac and ned-box machine setup](nedsnodes-mac-and-ned-box-machine-setup.md)",
        "- [Which changes need the user's approval](nedsnodes-which-changes-need-the-users-approval.md)",
        "", "## By owner", "",
        "Each owner but `project` is the agent-seat responsible for one part of the project; each owner's "
        "page lists that part's wiki pages, GitHub issues and other Markdown files.", "",
    ]
    for owner, description in table["owners"].items():
        lines.append(f"- [{owner}](index/{owner}.md) ({counts.get(owner, 0)} files): {description}")
    if unassigned:
        lines += ["", f"## Not yet assigned to an owner ({len(unassigned)})", "",
                  f"Add each to `{TABLE}`.", ""]
        lines += [f"- {link(HOME, path, path)}" for path in unassigned]
    return "\n".join(lines) + "\n"


def pages(repository):
    table = load_table(repository)
    tracked = tracked_markdown(repository)
    generated = {HOME} | {f"{INDEX_DIRECTORY}/{owner}.md" for owner in table["owners"]}
    tracked_set = set(tracked)
    by_owner, unassigned = {owner: [] for owner in table["owners"]}, []
    for path in tracked:
        if path in generated:
            continue
        owner = table["files"].get(path)
        if owner is None:
            unassigned.append(path)
        else:
            by_owner[owner].append(path)
    gone = sorted(path for path in table["files"] if path not in tracked_set)
    result = {}
    for owner, description in table["owners"].items():
        page, text = owner_page(repository, owner, description, by_owner[owner])
        result[page] = text
    result[HOME] = home_page(table, {o: len(p) for o, p in by_owner.items()}, unassigned, gone)
    if gone:
        pruned = dict(table, files={path: owner for path, owner in table["files"].items() if path not in gone})
        result[TABLE] = json.dumps(pruned, indent=1) + "\n"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true", help="write nothing; exit 1 when a page is out of date")
    parser.add_argument("--repository", default=str(Path(__file__).resolve().parent.parent))
    arguments = parser.parse_args()
    repository = Path(arguments.repository)
    try:
        wanted = pages(repository)
    except Failed as failure:
        print(f"wiki-home-and-owner-index-pages-write FAILED: {failure}", file=sys.stderr)
        return 1
    stale = [path for path, text in wanted.items()
             if not (repository / path).exists() or (repository / path).read_text(encoding="utf-8") != text]
    extra = sorted(str(p.relative_to(repository)) for p in (repository / INDEX_DIRECTORY).glob("*.md")
                   if str(p.relative_to(repository)) not in wanted) if (repository / INDEX_DIRECTORY).exists() else []
    if arguments.check:
        for path in stale:
            print(f"out of date: {path}")
        for path in extra:
            print(f"index page of an owner the table no longer has: {path}")
        if stale or extra:
            print("Run python3 scripts/wiki-home-and-owner-index-pages-write.hack.py to rewrite the pages.")
            return 1
        return 0
    for path in stale:
        target = repository / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(wanted[path], encoding="utf-8")
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
