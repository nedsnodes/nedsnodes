---
issue: "[The tool-message-to-agent string collector reads a list that a `+` chain does not itself show as message text](https://github.com/nedsnodes/nedsnodes/issues/5657)"
---

# The tool-message-to-agent string collector reads a list that a `+` chain does not itself show as message text

## What is wrong

`nn-systems/general-tools/python_source_tool_message_to_agent_string_collector__common.py`, the tool-message-to-agent string collector, finds the strings a program shows an agent. `scripts/pull-request-review-plan.py` uses it to decide which changed strings need a cold-read-fast-read, and which changes are to wording only. One form it follows is a returned `+` chain, with no string literal in it, that holds a local name bound to a string, as in `return intro + END`. Its method `is_addition_chain_holding_a_local_string` decides whether a chain is of that form.

A chain can have that shape and build a list instead. On origin/main every such chain counts as text. Pull request [Collector: a + chain with a list or tuple operand is not a string chain](https://github.com/nedsnodes/nedsnodes/pull/5574), at its head `7f302d3d2`, leaves out a chain when an operand is itself a list or tuple display or a list comprehension. It leaves one gap: when the list is one the chain does not itself show, reached through a local, a parameter, a call such as `list(args)`, a conditional expression or an operator such as `*`, the collector takes the local's string for message text.

```python
def f(args, line, short):
    cmd = "git"
    if short:
        cmd = shlex.split(line)
    return cmd + args          # with short, cmd and args are lists
```

Here `"git"` is collected, with kind `message`, text a program prints or reports; the other kind is `prompt`, text a program hands an agent as its instructions. So the review plan would list a command's argument for a cold-read-fast-read, and a change to it could get the review tier for wording only although it changes what the program runs. No file in the repository has such a chain: the review of pull request 5574 ran the collector over all 536 tracked Python files, and the 9 chains the method accepted at the pull request's base were all string chains (https://github.com/nedsnodes/nedsnodes/pull/5574#pullrequestreview-6101556831).

## Why it happens

The method judges each operand by the expression written in the chain alone. A local's value comes from the function's assignments, a parameter's from the callers, and a call's from the called function; the collector reads none of them for lists. It cannot take every parameter for a possible list, because a prompt is built the same way, as in `return intro + END` where `END` is a parameter, and the collector must not lose a prompt. Reading the function's assignments and the operands' inner expressions lost prompts in three ways at `4ed01650f`, an earlier head of pull request 5574: a string that replaces a list in the same name, a conditional operand with one list branch, and `note %= [...]` (https://github.com/nedsnodes/nedsnodes/pull/5574#pullrequestreview-6101967873).

## Reproduction

Run on ned-box on 2026-11-29 as `python3 -I probe.py <copy of the collector>`, against the collector at `7f302d3d2`, with `probe.py` holding:

```python
import importlib.util, sys
spec = importlib.util.spec_from_file_location("c", sys.argv[1]); c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
cases = {
 "list parameter": 'import shlex\ndef f(args, line, short):\n    cmd = "git"\n    if short:\n        cmd = shlex.split(line)\n    return cmd + args\n',
 "list parameter, annotated": 'import shlex\ndef f(args: list, line, short):\n    cmd = "git"\n    if short:\n        cmd = shlex.split(line)\n    return cmd + args\n',
 "list in one branch": 'def f(args, short):\n    cmd = "git"\n    if short:\n        cmd = ["git"]\n    return cmd + args\n',
 "call of list": 'def f(args):\n    cmd = "git"\n    return cmd + list(args)\n',
 "local list": 'import shlex\ndef f(line, short):\n    cmd = "git"\n    if short:\n        cmd = shlex.split(line)\n    flags = ["-x"]\n    return cmd + flags\n',
 "prompt, parameter": 'def build_prompt(END):\n    intro = "Read it."\n    return intro + END\n',
 "prompt, replaced list": 'def build_prompt(END):\n    note = ["a.md"]\n    note = "Read a.md."\n    return note + END\n',
 "prompt, conditional": 'def build_prompt(END, full):\n    note = "Read a.md."\n    return note + (END if full else [])\n',
 "prompt, formatted with a list": 'def build_prompt(END):\n    note = "Read these files: %s."\n    note %= ["a.md"]\n    return note + END\n',
}
for name, source in cases.items():
    print(f"{name}: {[(e['text'], e['kind']) for e in c.tool_message_to_agent_string_nodes_in_source(source)] or 'nothing'}")
```

| Case | Collected at `7f302d3d2` | Wanted |
|---|---|---|
| list parameter | `git`, kind `message` | `git`, kind `message`: nothing in the file shows a list |
| list parameter, annotated | `git`, kind `message` | nothing |
| list in one branch | `git`, kind `message` | `git`, kind `message`: reading assignments lost prompts |
| call of list | `git`, kind `message` | nothing |
| local list | `git`, kind `message` | nothing |
| prompt, parameter | `Read it.`, kind `prompt` | `Read it.`, kind `prompt` |
| prompt, replaced list | `Read a.md.`, kind `prompt` | `Read a.md.`, kind `prompt` |
| prompt, conditional | `Read a.md.`, kind `prompt` | `Read a.md.`, kind `prompt` |
| prompt, formatted with a list | `Read these files: %s.`, kind `prompt` | `Read these files: %s.`, kind `prompt` |

## Next step

In the collector, count an operand as a list or tuple when the file shows that it is one, beyond what pull request 5574 reads:

- a parameter annotated `list`, `tuple`, or either with its element types, as in `args: list[str]`, written as those builtin names and not as a quoted string;
- a call by name of a function that the same file defines once, whose return annotation is one of those;
- a call of `list`, `sorted` or `tuple`, when nothing anywhere in the file binds that name;
- a local whose every assignment in the function is a list or tuple, by one of these bullets or by what pull request 5574 reads, as `flags = ["-x"]`.

An operand of any other form, such as a conditional expression or `["a"] * 2`, keeps its meaning at `7f302d3d2`, and so does a chain's string local that is also assigned a list, as in the row "list in one branch": telling it from a list that a later string always replaces takes following the function's control flow, and the attempt at `4ed01650f` to read the assignments lost prompts. A chain whose operands show none of these keeps counting as text, so that no prompt is lost; a call of a function from another file, such as `shlex.split`, stays in that group, and so does an optional annotation such as `list[str] | None`. Add each row of the table to `nn-systems/general-tools/tests/python_source_tool_message_to_agent_string_collector__common__test.py`, with its wanted result, unless pull request 5574 already added it, and one test for the return annotation, one for a tuple, one for an optional annotation and one for a file that binds `list` itself. Then compare the collector's entries for every tracked Python file before and after the change, and read each difference.

GHI 5565, whose GHI-MD is in pull request [GHI-MD for issue 5565: The tool-message-to-agent string collector loses a prompt built as a local plus a constant when it is returned through a conditional expression or a local name, so its change no longer needs the user's approval](https://github.com/nedsnodes/nedsnodes/pull/5566), is about the opposite gap, a prompt the collector loses. Its fix and this one change the same rule, so build them one after the other.
