---
issue: "[The tool-message-to-agent string collector loses a prompt built as a local plus a constant when it is returned through a conditional expression or a local name, so its change no longer needs the user's approval](https://github.com/nedsnodes/nedsnodes/issues/5565)"
---

# The tool-message-to-agent string collector loses a prompt built as a local plus a constant when it is returned through a conditional expression or a local name, so its change no longer needs the user's approval

## What is wrong

`scripts/pull-request-review-plan.py` lists each changed string that a program shows an agent. It finds them with the tool-message-to-agent string collector, `nn-systems/general-tools/python-source-tool-message-to-agent-string-collector-common.py`. A string the collector returns with kind `prompt`, text a program hands an agent as its instructions, gets the label saying its change needs the user's approval; a string it returns with kind `message` gets a cold-read-fast-read command. A string the collector does not return at all gets neither.

The defect: a prompt built as a `+` chain of a local name bound to a string literal and another name, such as a module constant, gets no entry at all in these forms:

```python
END = " Then stop."

def build_prompt(x):
    intro = "Read the transcript."
    return intro + END if x else None          # a conditional expression

def build_prompt():
    intro = "Read the transcript."
    prompt = intro + END                        # bound to a local first
    return prompt
```

The same chain given as a hook output key's value loses its entry the same way: `{"additionalContext": intro + END if x else None}`, and `prompt = intro + END` then `{"additionalContext": prompt}`. So a change to the wording of `"Read the transcript."` in any of these forms is not in the review plan: where the collector gave it kind `prompt`, the change reaches the merge without the user's approval, and where it gave kind `message`, without a cold-read-fast-read; in both cases with no warning.

## Why it happens

`is_string_built_from_a_literal` counts a `+` chain only when one of its own operands is a string literal or an f-string. `intro + END` has none, so `string_building_parts` gives nothing for a conditional expression's branch holding it, and `local_string_bindings` does not record `prompt = intro + END`. Neither the local `intro` nor the chain is then followed.

The defect has been on main since pull request [Review plan blanks no module constant, and the tool-message-to-agent collector stops guessing which constants steer](https://github.com/nedsnodes/nedsnodes/pull/5287) merged on 2026-11-28. Before it, the collector found the string in every form below, through its guess about which module constants carry text, which that pull request removed with the user's approval.

Pull request [Collector follows a literal-built local in a + chain with no literal at a return or hook output value](https://github.com/nedsnodes/nedsnodes/pull/5453), open on 2026-11-29 at head `66da9cf29ecd0aaa275141473b4ebfcf71b20833`, fixes only the direct forms, `return intro + END` and `{"additionalContext": intro + END}`, with its method `is_addition_chain_holding_a_local_string`, which it calls at the return statement and the hook output value but not in `string_building_parts` or `local_string_bindings`. The Codex review cell found the forms above in the round 1 review of that pull request, finding `94cf0d0f8c1a`, inline comment on line 598 of the collector in review https://github.com/nedsnodes/nedsnodes/pull/5453#pullrequestreview-6100852822. The review graded it as a defect to file for later, not blocking that pull request, because main already has the defect.

## Reproduction

Run on ned-box on 2026-11-29 as `python3 -I probe.py <copy of the collector>`, with `probe.py` holding the script below, against the collector at three commits: `3164fabbab4c21e9739a8ab67969be2ddff0b487`'s parent on main, `3164fabba` being pull request 5287's merge commit; main at `443844083`; and pull request 5453's head `66da9cf29`. For each case it prints the kind of each entry whose text is `"Read the transcript."`, or `none`.

```python
import importlib.util, sys
spec = importlib.util.spec_from_file_location("c", sys.argv[1]); c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
H = 'END = " Then stop."\ndef build_prompt(x):\n    intro = "Read the transcript."\n'
cases = {
 "control: return intro + END": 'return intro + END',
 "return intro + END if x else None": 'return intro + END if x else None',
 "prompt = intro + END; return prompt": 'prompt = intro + END\n    return prompt',
 "control: hook value intro + END": 'return {"additionalContext": intro + END}',
 "hook value, conditional": 'return {"additionalContext": intro + END if x else None}',
 "hook value, bound to prompt": 'prompt = intro + END\n    return {"additionalContext": prompt}',
}
for k, body in cases.items():
    e = c.tool_message_to_agent_string_nodes_in_source(H + "    " + body + "\n")
    print(f"{k}: {[x['kind'] for x in e if x['text'] == 'Read the transcript.'] or 'none'}")
```

The output, one column per commit:

| Case | Before pull request 5287 | Main `443844083` | Pull request 5453 head |
|---|---|---|---|
| control: `return intro + END` | `prompt` | none | `prompt` |
| `return intro + END if x else None` | `prompt` | none | none |
| `prompt = intro + END; return prompt` | `prompt` | none | none |
| control: hook value `intro + END` | `message` | none | `message` |
| hook value, conditional | `message` | none | none |
| hook value, bound to `prompt` | `prompt` | none | none |

The two control rows are the forms pull request 5453 fixes. The other four rows are this issue: each had an entry before pull request 5287 and has none on main or at pull request 5453's head.

## What to do

1. Wait for pull request 5453 to merge, or build on its branch, since its `is_addition_chain_holding_a_local_string` is the rule this fix extends.
2. Add cases to `nn-systems/general-tools/tests/python-source-tool-message-to-agent-string-collector-common-test.py`, written as in the reproduction. Each expects exactly one entry whose text is `"Read the transcript."`, with the kind the "Before pull request 5287" column gives for that row:
   - the four forms this issue covers;
   - the operands reversed, `return END + intro`, expecting `prompt`;
   - the chain in the other branch, `return None if x else intro + END`, expecting `prompt`;
   - a local bound to the conditional, `prompt = intro + END if x else None` then `return prompt`, expecting `prompt`;
   - a chain of locals, `a = intro + END` then `b = a + END` then `return b`, expecting `prompt`.

   Each of these last four gave `prompt` before pull request 5287 and gives none on main; at pull request 5453's head, only the reversed operands give `prompt`.

   Also add cases that must give no `prompt` entry, so that a fix that goes too far fails: `return A + END` and `return (A + END) if x else None` in `build_prompt`, with `A = "Read."` and `END` both module constants, and `intro = some_call()` then `return intro + END`. Each gives no `prompt` entry at all three commits above. Run all of them and check that the first group fails.
3. Fix the root cause: make one string-building rule that the conditional branches in `string_building_parts`, the bindings in `local_string_bindings` and the return and hook output sites all use. Under it a `+` chain counts in every one of them when one of its operands, in any position, is a local name that `local_string_bindings` binds to a string literal, an f-string or another such chain, as Codex's finding suggests. Keep to what pull request 5287 carried out with the user's approval: make no new guess about which module constants carry text.
4. Run `scripts/run-all-test-suites.py --only-suites-whose-recorded-inputs-changed-since origin/main`, since the collector is a common module that other programs import, then open the pull request.
