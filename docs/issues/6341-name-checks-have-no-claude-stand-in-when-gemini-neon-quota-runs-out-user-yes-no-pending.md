---
issue: "[Name checks have no Claude stand-in when Gemini Neon quota runs out (user's yes/no pending)](https://github.com/nedsnodes/nedsnodes/issues/6341)"
---

# Name checks have no Claude stand-in when Gemini Neon quota runs out (user's yes/no pending)

Filed from agent-seat pr-review-maintenance-findings-batch-fix-agent's task list at a session-handoff; not yet vetted by the user.

## Task #124 of agent-seat pr-review-maintenance-findings-batch-fix-agent: Await user's answer: add a Claude Sonnet stand-in to the two Gemini name checks

Moved here from that agent-seat's task list at a session-handoff.

User asked 2026-12-01 whether work rolls over to a Claude model when Gemini (Neon) tokens run out. Checked on origin/main b39960710: cold-read-fast-read.py falls back to claude-sonnet-5-5 low effort; cold-read-grid.py skips the Gemini cell on quota ("Individual quota reached", cold-read-cell-common.py). No fallback in: (1) .claude/agents/new-name-propose-and-check-fresh-agent.md step 1 (agy-print-prompt-run-in-empty-home-sandbox.py --model gemini-4-neon-medium; failure reported under "Not checked"); (2) scripts/new-name-full-medium-short-candidates-checked-by-name-only-model-readers.py (READERS include agy gemini-4-neon-low/medium, MAX_FAILED_READERS_FOR_A_PASS = 0). scripts/run-gemini-task-from-brief.py also has none but nothing calls it. Offered: add a Sonnet stand-in. User has not answered. If yes: agent-definition change (1) is a standing-instruction change needing his approval in an approval-walk item (/walk-me-through); program change (2) is code, goes in a PR when this seat has fewer than 2 open PRs (task #6 limit). If no: drop.
