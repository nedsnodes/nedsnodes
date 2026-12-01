---
issue: "[Idle sweep reads the task list only in the open-wait path](https://github.com/nedsnodes/nedsnodes/issues/6097)"
---

# Idle sweep reads the task list only in the open-wait path

Filed from agent-seat overall-cleanup's task list at a session-handoff; not yet vetted by the user.

## Task #112 of agent-seat overall-cleanup: Idle sweep: read the task list only in the open-wait path (PR 4903 follow-up finding 13, file-for-later)

Moved here from that agent-seat's task list at a session-handoff.

From merge-lane-2 (fu-4903.txt in nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-queue-drain-2026-11-22/): handle_seat reads the task list at line ~1311 for wait-closing branches even when no wait is open, and nudge reads it again; move the first read into the open-wait path to save one read per idle agent-seat per sweep. No pull request asked for now.
