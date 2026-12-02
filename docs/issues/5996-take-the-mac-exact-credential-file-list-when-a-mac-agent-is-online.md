---
issue: "[Take the Mac's exact credential-file list when a Mac agent is online](https://github.com/nedsnodes/nedsnodes/issues/5996)"
---

# Take the Mac's exact credential-file list when a Mac agent is online

Filed from agent-seat fleet-restart-at-login's task list at a session-handoff; not yet vetted by the user.

## Task #911 of agent-seat fleet-restart-at-login: Take the Mac's exact credential-file list when a Mac agent is online

Moved here from that agent-seat's task list at a session-handoff.

From prime-intellect's task #252, handed over 2026-11-29 (item 7.2 of helper2's dispatcher-merge-test-systems walk); bare task numbers below are prime-intellect's. Source: nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/prime-intellect/handover-2026-11-29/tasks-for-agent-controls-master.md

Replace the CREDENTIAL_DIRECTORIES folders, the macOS-only *.token/.env patterns and Steam/nedsmessenger folders with exact file paths: on ned-box the 16 found 2026-11-22 (plus daemon control.key and rdp-tls.key). The Mac list waits for a Mac agent. The operating notes keep "credential files" and point to the list. Background subagent, topic branch from main, pull request.

## Decided by the user

- One list of exact credential-file paths per machine, in `nn-systems/cold-read/cold_read_cell__common.py`, in place of whole folders and the macOS-only `*.token` and `.env` rule; the operating notes keep the plain phrase "credential files" and point to that list, with no new term; the Mac's list waits until a Mac agent can list the Mac's files. The user answered "A" to item 92 of 126 of approval-walk ghi-783-ghi-md-picks-and-renames-approval-walk-2026-11-05, 2026-11-22 01:44Z, walk-minutes `nedlern@ned-box:/home/nedlern/nedsnodes-logs/walk/ghi-783-ghi-md-picks-and-renames-approval-walk-2026-11-05-minutes.md`, after asking that the list hold only files that actually hold credentials. This replaces, for the Mac too, the folder design of GHI [Cold-read reviewer sandboxes deny a fixed list of credential directories instead of scanning the home directory for credential files in nn-systems/cold-read/cold_read_cell__common.py, and a daily check reports new credential files](https://github.com/nedsnodes/nedsnodes/issues/2990), approved 2026-11-10. PR [Credential files on ned-box are an exact list of files, not folders and name patterns](https://github.com/nedsnodes/nedsnodes/pull/4146) built ned-box's list.
