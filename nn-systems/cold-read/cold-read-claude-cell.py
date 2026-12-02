#!/usr/bin/env python3
"""Run one Claude cold-read-cell against a cold-read-target.

One invocation = one cold-read-cell — the twin of the Codex cold-read-cell
launcher (nn-systems/cold-read/cold-read-codex-cell.py). Everything the two do apart
from invoking their model lives in nn-systems/cold-read/cold_read_cell__common.py and is
imported by both, so the legs cannot drift. Read that file for the report
contract, the write-detection rule, and why the reviewer writes a file rather
than answering in chat.

Usage:
  nn-systems/cold-read/cold-read-claude-cell.py --cell defect-hunt --tier second-strongest-model \\
      --target docs/drafts/foo.md \\
      --report cold-read-records/foo-2026-01-01/claude-defect-hunt-second-strongest-model.md

The cold-read-tier `second-strongest-model` asks for the agent-binary's
second-strongest model. The cold-read-tier `fast` runs Claude Sonnet at low
effort.
nn-systems/cold-read/cold-read-fast-read.py runs this tier as its backup when
the Gemini cold-read-cell fails.

The reviewer writes its findings to --report. This program prints progress
to stderr and nothing to stdout.

Exit codes: 0 a model produced a report; 1 every model in the cold-read-tier's
chain failed to produce one; 64 this program refused the invocation and never
launched a model, naming its own fix. 64 rather than the conventional 2 for the
reason written beside EXIT_BAD_INVOCATION in nn-systems/cold-read/cold_read_cell__common.py,
which both cold-read-cells share.

WHY A CLAUDE COLD-READ-CELL'S STAMP CARRIES NO `tokens=` FIELD. Every stamp
records `duration_s=` (user-ruled 2026-08-25), and Codex cold-read-cells also
record `tokens=` because the Codex CLI prints a total. The Claude CLI prints
no equivalent, so there is no figure to record and the field is omitted rather
than filled with a zero -- an omitted field reads as "not reported", a zero
would read as "this cold-read-cell cost nothing". If the CLI starts printing a
"tokens used" line, the shared parser in nn-systems/cold-read/cold_read_cell__common.py picks
it up with no change here.
"""

import importlib.util
import json
import os
import pathlib
import sys

_common_spec = importlib.util.spec_from_file_location(
    "cold_read_cell__common", pathlib.Path(__file__).with_name("cold_read_cell__common.py")
)
common = importlib.util.module_from_spec(_common_spec)
_common_spec.loader.exec_module(common)
_command_line_prefix_spec = importlib.util.spec_from_file_location(
    "claude_code_headless_run_command_line_prefix_with_no_connectors_and_explicit_permission_mode__common",
    pathlib.Path(__file__).resolve().parent.parent / "general-tools"
    / "claude_code_headless_run_command_line_prefix_with_no_connectors_and_explicit_permission_mode__common.py")
command_line_prefix = importlib.util.module_from_spec(_command_line_prefix_spec)
_command_line_prefix_spec.loader.exec_module(command_line_prefix)

PROGRAM = "cold-read-claude-cell"

# No fallback within a tier: each tier must use its pinned model rather than silently substitute a weaker reviewer.
# The fast tier is no such substitute: the fast read runs it only after its Gemini cell fails, and says so.
TIER_TO_CLAUDE_MODEL_CHAIN = {
    "deep": ("claude-opus-5-5",),
    "second-strongest-model": ("claude-fable-5-2",),
    "fast": ("claude-sonnet-5-5",),
}

# Pin effort so results do not depend on the machine's default.
TIER_TO_REASONING_EFFORT = {
    "deep": "xhigh",
    "second-strongest-model": "max",
    "fast": "low",
}

# Write is needed for the report; WebFetch lets the reviewer inspect linked pages.
ALLOWED_TOOLS = "Read,Grep,Glob,Write,WebFetch"

# --allowedTools adds to the user's own allow rules, which may allow some Bash commands; explicitly
# deny both Bash and Monitor to remove shell access, including access to keychain credentials.
DISALLOWED_TOOLS = "Bash,Monitor"

# A cell reads as a reader new to the project: CLAUDE.md, the glossaries and the text, and nothing of the
# agent-seat that launched it. The local setting source carries the agent-seat's CLAUDE.local.md; user,project
# still loads CLAUDE.md. --tools leaves out the definitions of every tool the cell may not call.
def context_limiting_flags(allowed_tools: str) -> tuple:
    return ("--setting-sources", "user,project", "--disable-slash-commands", "--tools", allowed_tools)


def claude_cell_environment_copy_without_claude_code_task_list_id(environment) -> dict:
    """Return a copy of environment without CLAUDE_CODE_TASK_LIST_ID, whose task list would reach the cell
    as a reminder."""
    return {name: value for name, value in environment.items() if name != "CLAUDE_CODE_TASK_LIST_ID"}


# Disable hooks without disabling CLAUDE.md: hooks can block reports or rebase the reviewed checkout.
# Read deny patterns need // for absolute paths; authentication happens outside model tools.
def credential_read_deny_rules(platform: str = sys.platform) -> list:
    if platform.startswith("linux"):
        return [f"Read(/{path})" for path in common.CREDENTIAL_FILES_ON_NED_BOX
                + tuple(common.reviewer_program_login_files())]
    return ([f"Read(~/{directory.relative_to(pathlib.Path.home())}/**)"
             for directory in common.CREDENTIAL_DIRECTORIES]
            + [f"Read(//**/{pattern})" for pattern in common.CREDENTIAL_FILE_NAME_PATTERNS]
            + [f"Read(/{path})" for path in common.reviewer_program_login_files()])


CREDENTIAL_READ_DENY_RULES = credential_read_deny_rules()
# Auto-memory would hand the cell the launching agent-seat's MEMORY.md and its memory instructions.
SETTINGS = {"disableAllHooks": True, "autoMemoryEnabled": False,
            "permissions": {"deny": CREDENTIAL_READ_DENY_RULES}}
PROMPT_CACHE_FIVE_MINUTE_TTL_SETTINGS = {"promptCacheTtl": "5m"}


def cold_read_cell_launcher_own_command_line_options_adder(parser):
    parser.add_argument(
        "--prompt-cache-five-minute-ttl", action="store_true",
        help='add "promptCacheTtl": "5m" to the run\'s Claude Code settings, so '
             "the run writes 5-minute prompt cache instead of the default 1-hour cache",
    )


def claude_code_session_settings(parsed_arguments) -> dict:
    return (
        {**SETTINGS, **PROMPT_CACHE_FIVE_MINUTE_TTL_SETTINGS}
        if parsed_arguments is not None and parsed_arguments.prompt_cache_five_minute_ttl
        else SETTINGS)


def invocation_builder(effort: str, parsed_arguments=None):
    """Return a callback yielding model argv and prompt input for the shared runner."""
    settings = claude_code_session_settings(parsed_arguments)
    # Pass the prompt on stdin: variadic --allowedTools can swallow a trailing positional argument.
    def build_invocation(model: str, prompt: str):
        # dontAsk: a tool call ALLOWED_TOOLS does not allow is refused, with no one to ask.
        command = [
            *command_line_prefix.claude_code_headless_run_command_line_prefix_build(
                "dontAsk", caller_claude_code_session_settings=settings),
            "--model", model,
            "--effort", effort,
            "--output-format", "text",
            "--allowedTools", ALLOWED_TOOLS,
            "--disallowedTools", DISALLOWED_TOOLS,
            *context_limiting_flags(ALLOWED_TOOLS),
        ]
        return command, prompt
    return build_invocation


# A JSON-answer cell's reviewer writes no file: its answer is the structured output.
STRUCTURED_ANSWER_ALLOWED_TOOLS = "Read,Grep,Glob,WebFetch"


def cold_read_cell_structured_answer_invocation_builder(
        effort: str, schema_path: pathlib.Path, answer_file: pathlib.Path, parsed_arguments=None):
    """Return a callback yielding argv and prompt input that ask claude for an answer to schema_path."""
    del answer_file  # claude prints its answer on stdout
    schema_text = schema_path.read_text(encoding="utf-8")
    settings = claude_code_session_settings(parsed_arguments)

    def build_invocation(model: str, prompt: str):
        command = [
            *command_line_prefix.claude_code_headless_run_command_line_prefix_build(
                "dontAsk", caller_claude_code_session_settings=settings),
            "--model", model,
            "--effort", effort,
            "--output-format", "json",
            "--json-schema", schema_text,
            "--allowedTools", STRUCTURED_ANSWER_ALLOWED_TOOLS,
            "--disallowedTools", DISALLOWED_TOOLS,
            *context_limiting_flags(STRUCTURED_ANSWER_ALLOWED_TOOLS),
        ]
        return command, prompt
    return build_invocation


def structured_answer_from_run(completed, answer_file: pathlib.Path):
    """Return claude's structured_output; raise ColdReadCellStructuredAnswerMissingOrRejectedError when the run has none."""
    del answer_file
    try:
        output = json.loads(completed.stdout or "")
    except ValueError:
        output = None
    if not isinstance(output, dict):
        raise common.ColdReadCellStructuredAnswerMissingOrRejectedError(
            "claude printed no JSON result object on stdout")
    # claude leaves structured_output out after a refusal or a max_tokens stop.
    if output.get("is_error") is not False or output.get("structured_output") is None:
        raise common.ColdReadCellStructuredAnswerMissingOrRejectedError(
            f"claude's result has no answer (is_error {output.get('is_error')!r}, "
            f"subtype {output.get('subtype')!r}, stop_reason {output.get('stop_reason')!r})")
    return output["structured_output"]


RECOGNISED_FAILURE_TEXTS = (
    common.RecognisedFailureText("logged-out", "Not logged in", common.DETAIL_IS_WHOLE_LINE),
)


def main() -> int:
    return common.run_cell(
        program=PROGRAM, runtime="claude", description=__doc__,
        model_help="explicit Claude model id; overrides the tier mapping",
        tier_to_model_chain=TIER_TO_CLAUDE_MODEL_CHAIN,
        tier_to_effort=TIER_TO_REASONING_EFFORT,
        invocation_builder=invocation_builder,
        recognised_failure_texts=RECOGNISED_FAILURE_TEXTS,
        structured_answer_support=common.ColdReadCellLauncherStructuredAnswerInvocationBuilderAndReader(
            cold_read_cell_structured_answer_invocation_builder, structured_answer_from_run),
        cold_read_cell_launcher_own_command_line_options_adder=cold_read_cell_launcher_own_command_line_options_adder,
        child_environment=claude_cell_environment_copy_without_claude_code_task_list_id(os.environ),
    )


if __name__ == "__main__":
    sys.exit(main())
