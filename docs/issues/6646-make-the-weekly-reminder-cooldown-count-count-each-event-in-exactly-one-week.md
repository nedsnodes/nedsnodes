---
issue: "[Make the weekly reminder-cooldown count count each event in exactly one week](https://github.com/nedsnodes/nedsnodes/issues/6646)"
---

# Make the weekly reminder-cooldown count count each event in exactly one week

## Reproduction

The program is `nn-systems/general-tools/reminder-cooldown-events-weekly-count-and-change-advice-user-alert-write.py`. Its cron line runs it on ned-box every Monday at 06:00 Pacific time. Each run counts the reminder-cooldown events of one window of 7 days, and the user decides from those counts whether to change a reminder. [Pull request 6476](https://github.com/nedsnodes/nedsnodes/pull/6476), which merge-lane-3 is reviewing at head 46e77e42, changes two things. Each window now ends one day before the run (`until = now - timedelta(days=1)`, `since = until - timedelta(days=7)`). And a window counts at most one reply for each agent-session key and reminder, the key being the event's `agent_session_key` field. It answers items 1 and 3 of [GHI 6258](https://github.com/nedsnodes/nedsnodes/issues/6258), which describe narrower cases. The three cases below are still counted wrong with pull request 6476.

The script `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-3/pr6476-weekly-count-repro.py` runs the program twice, a week apart, with the hidden `--events-file` and `--now` options, and prints each run's count lines. Run it on ned-box, from a checkout, giving the program's path:

```
python3 -I /home/nedlern/nedsnodes-logs/seats/merge-lane-3/pr6476-weekly-count-repro.py nn-systems/general-tools/reminder-cooldown-events-weekly-count-and-change-advice-user-alert-write.py
```

At pull request 6476's head 46e77e42 it printed:

```
A late mirror, run 1 (event not yet mirrored): (['- no events'], 0)
A late mirror, run 2 (event now mirrored):    (['- no events'], 0)
B repeated reply, run 1: (['- r: 0 shown, 1 knew, 0 useless, 0 held back soon after'], 0)
B repeated reply, run 2: (['- r: 0 shown, 1 knew, 0 useless, 0 held back soon after'], 0)
C fall change, run 2026-10-26 06:00 PDT: (['- no events'], 0)
C fall change, run 2026-11-02 06:00 PST: (['- no events'], 0)
C spring change, run 2027-03-15 06:00 PDT: (['- r: 1 shown, 0 knew, 0 useless, 0 held back soon after'], 0)
C spring change, run 2027-03-08 06:00 PST: (['- r: 1 shown, 0 knew, 0 useless, 0 held back soon after'], 0)
```

- **A, an event mirrored more than a day late.** An event of 2026-11-22 13:00 UTC lies in the window of the run on 2026-11-23. That run cannot see it, because the Mac's events file reaches the log-store only when `scripts/transcript-mirror-to-log-store.py` next copies it. The next run sees it but counts only events after 2026-11-29 14:00 UTC. So the event is never counted, and both runs exit 0.
- **B, one reply sent twice, either side of a window's end.** One agent-session sends the reply `knew` for one reminder one second before a window's end and again one second after it. Each run counts it once, so the agent-session votes twice.
- **C, a daylight-saving change.** The runs are at 06:00 Pacific time, but each window is 7 days of elapsed time ending 24 hours before the run. In the week of the fall change, the window ending before the change and the window after it leave an hour uncounted, Sunday 2026-10-25 06:00 to 07:00 Pacific daylight time: an event in it is counted by neither run. At the spring change the two windows overlap by an hour, Sunday 2027-03-07 05:00 to 06:00 Pacific standard time: an event in it is counted by both runs.

Main at 90ed3322f has A and B as well. The same script printed `- no events` for both runs of A, and `2 knew` in one run for B, because main counts every reply. Main's windows are also elapsed time, so main has C, at another hour. The output on main is in `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-3/pr6476-weekly-count-repro-on-main-90ed3322.out`. Codex found all three in its review of pull request 6476 (Codex findings c32ab84cd224, c9a3706e198d and 917bb47607e9, in `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/merge-lane-2/merge-helpers/cx/pr6476-947aed94/codex-code-review-report.md`).

## Why it matters

The count is the evidence the user acts on when the program's user-alert advises a longer or shorter reminder-cooldown, or rewording a reminder. An event left out or counted twice moves that evidence without any sign of it: every run exits 0, and its output does not say that a window missed events or shares them with another window. Each case changes a count by a few events, so it rarely changes the advice, and no work or data is lost: every event stays in the log-store. That is why the cases did not hold pull request 6476 back. They are tracked here because GHI 6258 describes only the narrower cases that pull request 6476 fixes.

## What to do

Make each event fall in exactly one weekly window, and count a window only once all its events have reached the log-store. The way to do each is the owner's choice; these are the requirements, with a way that would meet each:

1. Consecutive windows meet exactly, across a daylight-saving change too. For example, each window runs from 06:00 Pacific time on one Sunday up to, but not including, 06:00 Pacific time on the next Sunday, the day before the Monday run, as now, but measured in Pacific local time rather than elapsed hours.
2. A window is counted once the Mac's events file holds all its events, however late the mirror is. `scripts/transcript-mirror-to-log-store.py` writes the time of its last complete pass for each machine to `last-complete-mirror-pass-utc.txt`, for the Mac at `/home/nedlern/nedsnodes-logs/agent-session-files-by-machine/mac/last-complete-mirror-pass-utc.txt`. A window whose end that stamp has not passed, or with the stamp missing or unreadable, is left for a later run, and the run's output says which window it left and why. The program keeps no state today, so it needs a state file in the log-store holding the end of the last window it counted; each run then counts every complete window after that end, each in its own count lines.
3. Each agent-session key's reply to a reminder is counted once, in the window of its first reply, whatever it sends later, `knew` or `useless`. The events file is only appended to, so each run reads the whole file to find each key's first reply, and does not change the file.

Turn the reproduction script's cases into test cases of the program's nn-test-suite, each checking that every event is counted in exactly one of the two runs.

The program was written by the agent-seat design-to-main-master, in pull request 5867 (commit 8dde340e2 on main), and pull request 6476, also by design-to-main-master, changed its window and reply counting. design-to-main-master owns this fix.
