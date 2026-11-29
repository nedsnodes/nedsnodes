---
issue: "[Agents put each question for the user on a page that pops up on his Mac, and hold the dialog with him there](https://github.com/nedsnodes/nedsnodes/issues/1186)"
kind: design
---

# Agent-seats put every page for the user on a password-protected web host of the project's own, and the user answers approval-walk items on their pages

This is a design. It replaces the claude.ai pages that agent-seats publish for the user with pages on a web host the project runs on Cloudflare's free plan, behind a login, opening on the user's Mac, iPad and phone, at home or away. Each approval-walk item page takes his answer, A, D or any other answer the approval-walk takes, and the answer reaches the agent-seat whose approval-walk it is, as if he had typed it in that agent-seat's window. Every other page an agent-seat now publishes to claude.ai moves to the same host. The section "What is decided" cites his decisions. Nothing is built. The next action: an agent-seat puts this design to the user in an approval-walk, starting with the questions under "Open questions"; once he approves it, the steps under "What GHI 2175 and task #886 become" are done, and build-slice 0 starts.

## Why

An approval-walk shows the user one item at a time in the agent-seat's window, and the item's closing line links to its item page, which the /walk-me-through skill has the agent publish to claude.ai with Claude Code's Artifact tool. He reads the page, then types his answer in the window.

- **claude.ai's daily limits stop the pages.** claude.ai refuses a new page after 100 in a day and any publish, new or update, after 200 in a day, both reset at 00:00Z. On 2026-11-28 it refused item pages from 21:10Z on with "publish 429: daily publish limit for your plan reached (200) — resets at UTC midnight", and every item page after that went unpublished (walk-minutes `nedlern@ned-box:/home/nedlern/agents/fleet-restart-at-login/docs/walk/fleet-restart-at-login-cold-read-step-9-renumbering-limited-to-prose-approval-walk-2026-11-28-minutes.md`, lines 49 to 81). It had refused new pages 4 times before with "daily new-artifact limit for your plan reached (100)" (`nedlern@ned-box:/home/nedlern/nedsnodes-logs/walk/archive-review-ghi-3836-archived-task-list-dispositions-and-mutation-hold-approval-walk-2026-11-20-minutes.md`). The user, 2026-11-28 at 21:04Z: "I think Claude limits each us to 100 artifacts, I think, a day, and 200 artifact changes a day, and we've been running to that limit pretty consistently."
- **Account changes break the pages.** A claude.ai page belongs to the Claude account Claude Code is logged in to. When he switched accounts on 2026-10-29 and on 2026-11-04, the item pages stopped opening. The user, 2026-10-28: "I love the item pages. The problem was that when I changed accounts they all became inaccessible, and that we ran into a limit of 100 new artifacts".
- **He wants to answer on the page.** The user, 2026-11-28 at 22:03Z: "find a web hosting service and to have a web server, and then we can have a full interactive web page for these, which would include things like be able to type A or D as I'm watching the web page." His decision, at 22:24Z, is quoted under "What is decided".

## Constraints

- **The pages open on all his devices, at home and away:** the Mac, the iPad and the phone, in a browser, with one login per device.
- **Only he can read or answer.** Every page and every request needs his login, or the token ned-box holds.
- **No pop-ups.** Nothing opens a page on his screen by itself; he opens an item page from its link.
- **The window stays complete.** Each item is still shown in full in the agent-seat's message, and an answer typed in the window always works, so a host that is down stops no approval-walk.
- **Code records the answer.** An answer given on a page reaches the walk-minutes through the program that records typed answers today, `nn-systems/skills/walk-me-through/walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py`, called by code, never by an agent restating the answer, and it is recorded as a page answer, never as words he typed.

## The host: Cloudflare Workers on the free plan, with Cloudflare Access for the login

The user asked for a host whose free tier runs a small backend. The hosts' own pages, read on 2026-11-28, give:

| Host, free tier | Runs a backend | Login on the free tier | What rules it out |
|---|---|---|---|
| Cloudflare Workers, with D1 and Access | yes | Cloudflare Access, free for up to 50 users | nothing found |
| Netlify Free | yes, functions | no: "Password protection isn't available on Credit-based Free and Personal plans" ([docs](https://docs.netlify.com/manage/security/secure-access-to-sites/password-protection/)) | 300 credits a month, 15 per deploy, 2 per 10,000 requests ([credits](https://docs.netlify.com/manage/accounts-and-billing/billing/billing-for-credit-based-plans/credit-based-pricing-plans/)); ned-box's fetching alone would spend about 173 a month |
| Vercel Hobby | yes, functions | only a Vercel-account login: Password Protection is "Not available on Hobby" ([docs](https://vercel.com/docs/deployment-protection)) | 1,000,000 function calls a month ([Hobby](https://vercel.com/docs/plans/hobby)), so fetching must slow to one call every 5 seconds |
| Deno Deploy | yes | none built in | "Deno Deploy will be sunset in April 2027" ([pricing](https://deno.com/deploy/pricing)) |
| Render Free | yes | none built in | sleeps after "15 minutes without receiving any inbound traffic", and "Free Render Postgres databases expire 30 days after creation" ([docs](https://render.com/docs/free)) |
| Firebase Spark | no: every Cloud Functions row says "Not applicable" ([pricing](https://firebase.google.com/pricing)) | — | no backend |
| Supabase Free | yes, edge functions | its own auth, written into the pages | "Free projects are paused after 1 week of inactivity" ([pricing](https://supabase.com/pricing)) |
| Fly.io | yes | none built in | "All organizations … require a credit card on file" ([pricing](https://docs.fly.io/about/pricing)) |
| Oracle Cloud Always Free | a whole VM | none: the project would run the server and the login | "Idle Always Free compute instances may be reclaimed" ([free tier](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)) |

The design uses Cloudflare. Its limits, against what the project needs:

- **Requests:** Workers Free allows a "daily request limit of 100,000 requests, resetting at midnight UTC" ([Workers limits](https://developers.cloudflare.com/workers/platform/limits/), updated 2026-11-25). ned-box asking for new answers every 3 seconds makes 28,800 a day; the user's page views and presses add a few hundred.
- **Storage:** D1, Cloudflare's SQLite database, allows on the free plan 100,000 rows written and 5 million read a day, and 5 GB in all ([D1 pricing](https://developers.cloudflare.com/d1/platform/pricing/), updated 2026-10-30), with at most 500 MB per database and 2,000,000 bytes per row ([D1 limits](https://developers.cloudflare.com/d1/platform/limits/), updated 2026-11-20). An item page today is about 5 KB (item 4.3 of the walk above, built on 2026-11-28, is 4,843 bytes), and the walk-minutes in the agent-homes and the log-store record 4,822 `#item_page` lines with a claude.ai link, so every item page ever published would take about 25 MB. Pages are rows in D1, not files of a deploy, because a deploy per page would meet the deploy limits of every host; Cloudflare Pages allows 500 builds a month ([Pages limits](https://developers.cloudflare.com/pages/platform/limits/), updated 2026-11-28). KV is not used: it allows "1,000 writes per day" ([KV limits](https://developers.cloudflare.com/kv/platform/limits/), updated 2026-10-30).
- **Login:** Cloudflare Zero Trust is "$0" "forever" for "50 users" ([plans](https://www.cloudflare.com/plans/sase-zero-trust.md)). Its Access can protect "one Worker's production workers.dev URL" ([workers.dev](https://developers.cloudflare.com/workers/configuration/routing/workers-dev/), updated 2026-11-06), so the host needs no domain of its own; a hostname of his own would need "An active domain on Cloudflare" ([self-hosted app](https://developers.cloudflare.com/cloudflare-one/applications/configure-apps/self-hosted-public-app/), updated 2026-04-17). He logs in with a one-time code that Access emails him, an "alternative to integrating an identity provider" ([one-time PIN](https://developers.cloudflare.com/cloudflare-one/identity/one-time-pin/), updated 2026-08-31), once per device until the login expires. ned-box gets in with an Access service token, sent as the headers `CF-Access-Client-Id` and `CF-Access-Client-Secret` ([service tokens](https://developers.cloudflare.com/cloudflare-one/identity/service-tokens/), updated 2026-11-17).
- **Paid fallback:** if the free limits are outgrown, Workers Paid has "a minimum charge of $5 USD per month" and includes 10 million requests a month ([Workers pricing](https://developers.cloudflare.com/workers/platform/pricing/), updated 2026-11-18).
- **Not verified:** whether Cloudflare asks for a card to open Zero Trust's free plan (unverified), and whether its terms of service allow this use (unverified).

### Setup

The user does the steps that need his login, in a browser on the Mac; an agent-seat on ned-box does the rest.

1. **The user:** opens a Cloudflare account at `https://dash.cloudflare.com/sign-up`, then a Zero Trust organization on its free plan from the dashboard's Zero Trust page.
2. **The user:** in the dashboard, makes an API token from the template "Edit Cloudflare Workers", with D1 edit added, and saves it on ned-box from a Terminal on his Mac: `ssh nedlern@ned-box 'umask 077; mkdir -p ~/.config/nedsnodes; cat > ~/.config/nedsnodes/page-host-cloudflare-api-token'`, pasting the token and pressing Ctrl-D. A token is used rather than `wrangler login`, whose browser sign-in expects a browser on the machine it runs on.
3. **The agent-seat:** runs, on ned-box, `npx wrangler@<pinned version> d1 create nn-pages`, then deploys the Worker of build-slice 1 with `npx wrangler@<pinned version> deploy`, which gives it the address `https://nn-pages.<his account's subdomain>.workers.dev`.
4. **The user:** in the dashboard, under the Worker's settings, turns on Cloudflare Access for its workers.dev address (the menu path is to be checked in build-slice 0), adds an Access policy that allows only his email address, with the one-time code as its login method, and makes a service token named `ned-box`, which he saves on ned-box as in step 2, in `~/.config/nedsnodes/page-host-access-service-token`.
5. **The agent-seat:** runs build-slice 0's trial.

## How a page reaches the host

1. **The push program.** A new program on ned-box, `nn-systems/page-host/page-host-page-push.py <HTML file> <page path>`, sends the file to the Worker with the service token, and prints the page's address, `https://nn-pages.<subdomain>.workers.dev/<page path>`. Pushing to a path that has a page replaces it, so a revised page keeps its address. An agent-seat on the Mac runs the same program on ned-box over ssh, giving the file on standard input, so that the tokens stay on ned-box.
2. **Item pages.** The item page builder pushes the page itself and records its `#item_page` line in the walk-minutes, so no agent publishes an item page or writes the line. An item's page path is fixed by its approval-walk and number, as in `walk/<agent-seat>/<walk name>/item-4.3`. So the builder writes the Previous and Next links of a page from the numbers alone, and no longer prints the commands that republish the page before or after it. Alongside the page, the push records on ned-box which agent-seat, machine and walk-minutes file the page belongs to; that record, not anything the host sends back, decides where an answer goes.
3. **Every other page.** An agent that would publish a page with the Artifact tool writes the HTML file and runs the push program with a page path `<agent-seat>/<subject>-<date>`, and gives the user the address it prints.

## How an answer travels

1. **The page.** Below the item's text, the page shows a button for each answer the item takes: A approve, AO approve as obvious, Aa approve after an advisor check, D disapprove, Z defer and E explain; O2 and O3 for an item with options; for an item with parts, the buttons once per part and one Send that sends every part's answer, such as `1 a 2 d`; for an item that asks no decision, one button, Next. A text field with a Send button sends a short reply in his words. The builder reads which of these the item has from the walk-document, through `nn-systems/skills/walk-me-through/walk-me-through-approval-walk-minutes-and-walk-document-item-finder-common.py`, never from the agent.
2. **A press.** Pressing D on item 4.3 of 6 sends the Worker the page's path, `4.3 of 6` and `D`. The Worker stores it as a new row with its own id and the time, and the page shows "Sent; waiting for the agent-seat" and disables its buttons and text field, so a double press sends once. The page then asks the Worker every 3 seconds, for up to 10 minutes, what became of the answer, and shows it: delivered, refused with the reason, or not delivered.
3. **ned-box fetches.** A new program on ned-box, `nn-systems/page-host/page-host-answers-fetch-and-deliver-to-agent-seat.py`, runs as a systemd user service. Every 3 seconds it asks the Worker, with the service token, for the answers after the last id it has handled. ned-box only makes outgoing HTTPS requests, so no port on it is opened to the internet.
4. **Code checks.** For each answer, the program finds the page's agent-seat and walk-minutes in the record step 2 of "How a page reaches the host" made, and refuses the answer, telling the Worker why, when the item is not the one the walk-minutes' last `#next_to_present` line names, or when it is an item that approves a guarded-file, as the section "Approvals of guarded-files" says. Otherwise it appends to the walk-minutes the line `#item_page_answer item 4.3 of 6: D (answer <id>, <time>)`, so the answer is on record before anything wakes the agent-seat.
5. **The answer reaches the agent-seat.** The program then gives the agent-session of that agent-seat the same text, `#item_page_answer item 4.3 of 6: D`, as a new turn, through the channel build-slice 0 picks, and tells the Worker it was delivered. The UserPromptSubmit hook that expands a short answer today, `nn-systems/skills/walk-me-through/walk-me-through-user-short-answer-to-approval-walk-item-expanded-into-instructions-user-prompt-submit-hook.py`, learns this one form: it matches it to the walk-minutes line of step 4 and hands the agent the same instructions as for D typed in the window, with `check` given a new flag that records the answer as a page answer, citing the line's answer id. From there the approval-walk goes on as for a typed answer: the agent runs what `check` prints, `close` included, and shows the next item, whose page the builder pushes.
6. **Words that are not an answer.** Words sent from the text field that the hook's parser does not read as one answer, such as a question, reach the agent as a turn from the page; the agent answers in the window, and the item stays waiting.

### The channel into the agent-session, which build-slice 0 picks

No channel is chosen yet, because none has been tried. The candidates:

- **Typing into the agent-seat's tmux window:** `tmux -L <agent-seat> paste-buffer` into the window, then Enter. It is what "as if typed in its window" says. Against it: `.claude/guard-hooks/synthetic-keystroke-guard-hook.py` refuses an agent's keystrokes into an attached tmux session, because they race and interleave with the user's own typing, and he often has the agent-seats' windows attached on his Mac.
- **A cross-session message:** a headless `claude -p` agent-session sends the text with Claude Code's SendMessage tool, as the idle sweep, `scripts/agent-seat-idle-sweep-headless-judge-wake-messages-send-and-user-alerts-write.py`, wakes agent-seats today. Against it: a model call for every answer, and a delivery the idle sweep checks only a minute later.

Build-slice 0 tries each and records, for each: whether the turn runs the UserPromptSubmit hooks; whether `typed_by_user` in `scripts/search-user-messages-in-transcripts.py` accepts the turn as typed by the user, which it must not; how long it takes from press to turn; what it costs per answer; what happens when the agent-session is in the middle of a turn, or the user has typed half a line in the window; and whether Claude Code's Remote Control on the iPad shows the turn. The channel that passes the first two and is fastest is used.

## Approvals of guarded-files

An item that approves a new version of a guarded-file, such as a hook, `CLAUDE.md` or a skill, puts the user's words into `.walk-approved`, and checks such as `scripts/search-user-messages-in-transcripts.py` compare them with his typed words in the transcript. A page answer is not typed in the window, so those checks must not find it, and they would not accept it. Such an item's page therefore disables its buttons and text field and asks for the answer in the window, and the fetch program refuses a page answer for it. Typing A, AO or Aa in the window stays on every item. The builder decides which items these are, by testing the paths the item's change touches, read from the item in the walk-document, with the instruction-file guard's own test for a guarded-file, and records its verdict with the page, which the fetch program reads instead of judging again.

## Failures

- **Answered twice.** Whichever answer reaches the walk-minutes first is recorded and moves the `#next_to_present` line on. A page answer arriving second names an item no longer waiting, so the fetch program refuses it, and the page says so. A typed answer arriving second answers the next item, as a typed answer does today.
- **The host or the fetch program is down.** The page shows "not delivered" once its 10 minutes pass, and he answers in the window, which always works. The fetch program logs each failed request to the shared-log; when it has failed for 10 minutes in a row, it writes a user-alert naming what failed.
- **The channel fails.** The answer is already in the walk-minutes from step 4. The fetch program tells the Worker the delivery failed, with the error, and the page says to answer in the window.
- **A page answer for an approval-walk on the Mac.** The fetch program runs on ned-box, and how it reaches an agent-session on the Mac is open question 3; until that is settled, a page whose approval-walk runs on the Mac shows the item without buttons.

## What changes to stop using claude.ai pages

Found with `git grep -l item_page` and `git grep -l -i 'claude\.ai/artifact\|Artifact tool'` on main on 2026-11-28, outside `docs/walk/` and `docs/issues/`.

- **The /walk-me-through skill,** `.claude/skills/walk-me-through/SKILL.md`, line 32: "build its page … publish that file with the Artifact tool as a private page, record its link in the minutes" becomes "run the builder, which pushes the page and records its `#item_page` line"; the republish with `--version` stays, without the Artifact tool. The skill also learns the `#item_page_answer` turn. This is an instruction change, which goes to the user before it is made.
- **The item page builder,** `nn-systems/skills/walk-me-through/walk-me-through-approval-walk-item-page-html-build-from-walk-document.py`: the answer buttons and text field; the push and the `#item_page` line; Previous and Next links from the numbers, which removes its printed republish commands; and its docstring's first paragraph, which says the agent publishes the page with the Artifact tool.
- **The hooks and programs that read the `#item_page` line**, each of whose messages to the agent say to publish with the Artifact tool:
  - `nn-systems/skills/walk-me-through/walk-me-through-agent-reply-to-user-not-ending-with-waiting-item-closing-line-refusal-stop-hook.py`, whose refusal says "Publish each such item with the Artifact tool as a private page";
  - `nn-systems/skills/walk-me-through/walk-me-through-agent-question-to-user-outside-approval-walk-items-refusal-stop-hook.py`, whose refusal says "publish its page first";
  - `nn-systems/skills/walk-me-through/walk-me-through-user-short-answer-to-approval-walk-item-expanded-into-instructions-user-prompt-submit-hook.py`, which also learns the `#item_page_answer` form;
  - `nn-systems/skills/walk-me-through/walk-me-through-answer-added-texts-cold-read-fast-read-check-and-close.py`, whose `check` gains the page-answer flag;
  - `nn-systems/handoff/handoff-supervisor.py`, whose instruction to a successor, near line 594, says to check the waiting item's page link with the Artifact tool's read action and to republish it, and its design, `nn-systems/handoff/handoff.system.design.md`, line 138; a host page keeps working across a session-handoff, so the check becomes a request to the host made by code.
  - Each has its test under `nn-systems/skills/walk-me-through/tests/` or `nn-systems/handoff/tests/`, which changes with it.
- **Unchanged:** the walk finder module, `nn-systems/skills/walk-me-through/walk-me-through-approval-walk-minutes-and-walk-document-item-finder-common.py`, whose `ITEM_PAGE_LINE_PATTERN` takes any link without a space, so a host address reads as a claude.ai one does; and the `#item_page#` entry of `docs/nedsnodes-wiki/nedsnodes-hashtag-glossary.md`, which names no host. The new `#item_page_answer` line is added to that glossary.
- **Every other page.** No instruction file in the repository tells agents to publish a page to claude.ai other than the /walk-me-through skill; the Artifact tool's own description, which ships with Claude Code, does. So moving every other page needs a new rule: a hook, `.claude/guard-hooks/claude-code-artifact-tool-publish-refusal-hook.py`, refuses every Artifact tool publish and names the push program to run instead, as `.claude/guard-hooks/claude-code-artifact-tool-claude-ai-page-delete-refusal-hook.py` refuses every delete today; the two become one hook. The Artifact tool's read action stays allowed, so old claude.ai pages can still be read. A hook is a guarded-file, so this goes to the user before it is made.

## The steps that need judgment

Everything in this design is done by code, except:

- what an agent writes on a page that is not an item page, as it writes such pages today;
- how the agent answers words from the page's text field that are not an answer, as for such words typed in the window;
- what the agent does with what `check` prints, as for a typed answer today.

Which channel and which host are used are decided once, by build-slice 0 and by the user, not at each answer.

## The build-slices

Each build-slice is one pull request that leaves main working, except build-slice 0, which merges no code.

0. **The trial.** After the setup above: a hand-written Worker with one test page and one button, on the real host; a press is fetched on ned-box and given to a test agent-session of a test agent-seat through each candidate channel, and the results listed under "The channel into the agent-session" are written into this GHI-MD, with the channel picked. It also checks the Access menu path of setup step 4, and that a login on the iPad and on the phone opens the page.
1. **The host and the push.** The Worker, `nn-systems/page-host/page-host-cloudflare-worker.js`, with its `wrangler.toml`, its D1 schema and its tests, run locally with `wrangler dev`; `page-host-page-push.py`, with tests against a stub of the Worker. Nothing calls the push yet.
2. **Item pages on the host, read only.** The builder pushes and records the `#item_page` line; the skill's sentence, the three hooks' messages and the handoff-supervisor's instruction change, with their tests. Pages have no buttons yet. The skill change goes to the user before it is made.
3. **Answers on the page.** The buttons and text field; `page-host-answers-fetch-and-deliver-to-agent-seat.py` and its systemd unit; the hook's new form; `check`'s new flag; and `search-user-messages-in-transcripts.py` told to count an `#item_page_answer` turn as a page answer, not as typed; with tests that feed the hook the turn build-slice 0 captured.
4. **Every other page.** The hook that refuses Artifact tool publishes, merged with the delete refusal. It goes to the user before it is made.

## What is decided

- **A public web host behind a password takes every page, and he answers on it** (2026-11-28). The user, at 22:24Z, while item 4.2 of 6 of fleet-restart-at-login's approval-walk `fleet-restart-at-login-cold-read-step-9-renumbering-limited-to-prose-approval-walk-2026-11-28` waited: "I think I've decided that we need just to have a public web server that's password protected, that we can push all the artifacts to, and we can, if we do that, we can make these web pages interactive, so I can type A or D right on the web page and maybe do some other stuff too. So we'll need to find a web host and figure out the basic setup, set it up, and then do whatever we need to stop using artifacts and instead to use this web system that we set up for ourselves." Earlier, at 22:03Z: "So if there's a free hosting service which will let us do a little bit of backend, that would be great. … publicly facing, but with a password. And we'll just password protect it. And then I can get it to all my devices." He approved item 4.3 of 6, which has this design written into GHI 1186, with "a" (recorded 2026-11-29 01:00Z). Walk-minutes: `nedlern@ned-box:/home/nedlern/agents/fleet-restart-at-login/docs/walk/fleet-restart-at-login-cold-read-step-9-renumbering-limited-to-prose-approval-walk-2026-11-28-minutes.md`, lines 62, 75 and 83. This changes his 2026-11-05 ruling to keep the pages on claude.ai, below.

The user decided the open questions of the earlier, claude.ai version of this design on 2026-11-05 and 2026-11-06 in fleet-restart-at-login's approval-walk `answerable-approval-walk-item-pages-design-open-questions-approval-walk-2026-11-05`, approving each recommendation; its walk-minutes are `nedlern@ned-box:/home/nedlern/nedsnodes-logs/walk/answerable-approval-walk-item-pages-design-open-questions-approval-walk-2026-11-05-minutes.md`, and the line numbers below are that file's.

- **Hosting** (item 2 of 6, approved 2026-11-05, line 18): item pages stay on claude.ai. His words: "I think the strong case against is to continue using the Claude AI artifact system for now." Changed by his 2026-11-28 decision above.
- **GHI 1186** (item 3 of 9, approved 2026-11-05, line 26): this design replaces GHI 1186's title and text, rather than being filed as a new GHI, and nothing pops up. His words: "I'm no longer I don't want pop-ups anymore. We're just moving everything into walks, and the walks show up on remote controls." Stands.
- **Approvals of guarded-files** (item 4 of 10, approved 2026-11-05, line 37): for an item that approves a guarded-file, the page disables its buttons and text field and asks for the answer in the window, and a page answer for that item is refused. His words: "Okay, A approved. Just make sure there's a [walk] item or a task or GHI to [do] the rest later."; that later work is under "Deferred-decisions". Stands.
- **The text field** (item 5 of 10, approved 2026-11-05, line 43): the page has a text field as well as the buttons. His words: "A, approve." Stands.
- **Deleting pages** (item 6 of 10, approved 2026-11-05): no change; the hook keeps refusing Artifact tool deletes of claude.ai pages. His words: "my goal is generally to make things smooth and fast and minimal interruptions, minimal user requests." Stands, and the hook is merged into build-slice 4's.
- **After an account switch** (item 7 of 10, approved 2026-11-05) and **after a new agent-session** (item 11 of 11, approved 2026-11-06): a hook had the agent republish the waiting item's page after a switch of Claude account or a new agent-session. No longer needed: a page on the host belongs to no Claude account, and the fetch program delivers to whichever agent-session runs in the agent-seat.

## What GHI 2175 and task #886 become

Once the user's approval-walk on this design approves it:

- GHI [A read-only web server on ned-box renders Markdown files as web pages on the LAN, for approval-walk item pages and other pages agents publish to claude.ai that only show text](https://github.com/nedsnodes/nedsnodes/issues/2175) is closed as replaced by GHI 1186, through the /ghi-write skill's close-GHI, with its outcome written into its GHI-MD.
- Task #886 on fleet-restart-at-login's task list, "GHI 2175 follow-on: open the ned-box page server's pages away from the house (Tailscale or similar), its own GHI or task", is deleted.

The user's 2026-11-28 decision, above, is what replaces them; neither is changed before that approval-walk approves this design.

## Open questions

These go to the user in the approval-walk on this design.

1. **An emailed code, or a password.** Access logs him in with a one-time code emailed to him, once per device until the login expires; he asked for a password. A password of the project's own needs a login page and a session cookie written into the Worker. Which does he want, and how long should a login last before he must log in again?
2. **What the host may hold.** Walk text names files, rulings and plans, and every page any agent-seat now publishes would sit on Cloudflare behind the login. Is any kind of page to stay off the host?
3. **Approval-walks on the Mac.** The Mac's agent-seats also run approval-walks. Should the fetch program reach an agent-session on the Mac, over ssh from ned-box, or should a second fetch program run on the Mac, or should Mac item pages stay without buttons?
4. **A domain of his own.** The host works at a `workers.dev` address. A domain of his own on Cloudflare costs a yearly fee and gives a shorter address. Does he want one?
5. **ned-box as the server, Cloudflare as the door.** Cloudflare Tunnel, behind the same Access login, could serve pages from ned-box itself, so no page is pushed and no answer is fetched, at the cost of a domain of his own on Cloudflare and of the pages going down whenever ned-box does. Should this replace the hosted Worker?
6. **The old claude.ai pages.** Pages already on claude.ai stay there, as the ruling on deleting pages says. Should open approval-walks move to the host when build-slice 2 merges, or finish on claude.ai?

## Deferred-decisions

- Whether the approval checks accept a page answer for an item that approves a guarded-file, which needs the transcript checks to read page answers: proposed after build-slice 3, as fleet-restart-at-login's task #482.
- Where the push program keeps its record of each page's agent-seat, machine and walk-minutes, to be settled in build-slice 1.
- Whether a page answer can carry his words with a button's answer, such as D and a reason, and whether an item with parts gets a text field per part, to be settled in build-slice 3.
- What the fetch program does with an answer whose M differs from the walk-minutes' count, to be settled in build-slice 3.
- How `check` is given his words for a page answer, and what it records for a button press, to be settled in build-slice 3.
- How the walk-document marks the paths an item's change touches, so that the builder reads them rather than guessing from the item's prose, to be settled in build-slice 3.
- How pages are deleted from the host, if ever, to be settled once the host has held pages for a month.
- Which `wrangler` version is pinned, to be settled in build-slice 1.

## Relations

- GHI [A read-only web server on ned-box renders Markdown files as web pages on the LAN, for approval-walk item pages and other pages agents publish to claude.ai that only show text](https://github.com/nedsnodes/nedsnodes/issues/2175): replaced by this design once it is approved, as "What GHI 2175 and task #886 become" says.
- GHI [Approval-walk item page publisher copying linked files into the page as timestamped copies, so short repository and log-store paths open on the iPad](https://github.com/nedsnodes/nedsnodes/issues/2168): the page publisher whose copies of linked files would be pushed beside the page.
- GHI [Switch the agent-seats to another Claude account when the current account reaches its weekly usage limit](https://github.com/nedsnodes/nedsnodes/issues/1201): the account switches that no longer break item pages.
- GHI [Approve obvious approval-walk items automatically, by criteria drawn from the user's tracked obvious approvals, after the advisor checks each one](https://github.com/nedsnodes/nedsnodes/issues/1809): decides a walk item by criteria, not by a page answer.
- GHI [A small HTTP service with SQLite on ned-box keeps one record of every agent-seat on both machines](https://github.com/nedsnodes/nedsnodes/issues/972): a service on ned-box whose store could hold the push program's records.
- GHI [Warn an agent when its reply names a document for the user without a link the user can open on his Mac](https://github.com/nedsnodes/nedsnodes/issues/1213): a host address is such a link.
- GHI 1186's trial page of 2026-10-12, [Question Page Trial](https://claude.ai/artifact/6dLHXaM8yPxEe1Uc2HH3PY).
- Search receipt: ghi-guide-agent on 2026-11-28, open and closed GHIs, asked about answerable item pages and a password-protected public host: GHIs 2175, 2168, 1186, 2390, 1213, 972 and 1809 are related, "No open issue covers hosting pages on a password-protected public web host", and no closed GHI matches.

## Provisional additions (not yet vetted by the user)

- fleet-restart-at-login, 2026-10-14: Idea: an HTML page for approval-walk items, where a short end-of-turn summary opens the full item (task #187).
- The agent-seat cold-read-improvement (2026-10-14): once the page system is in production, an approval pop-up that opens the ready-for-review file in Typora on the user's Mac and asks whether it needs changes before he approves it.
- Agent-seat agent-instructions-editor, 2026-10-14: hand build-slice 1 to an agent-seat that builds code, once the user says when.
- fleet-restart-at-login, 2026-11-21 (the user approved what this line records in the item-pages walk; adding it here is what is not yet vetted), folded from its archived task 482 by the review of its archived task list (GHI [Review the archived task list of agent-seat fleet-restart-at-login](https://github.com/nedsnodes/nedsnodes/issues/3836)), `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/fleet-restart-at-login/task-list-archive-2026-11-17/482.json`: the user approved item 4 of the item-pages walk on 2026-11-05 ("Approvals of guarded files stay in the chat") with: "Just make sure there's a walk item or a task or GHI to [do] the rest later." The rest: once a trial shows that an answer on an item page reaches the agent-session, propose as a walk item teaching the guarded-file approval checks, such as `scripts/search-user-messages-in-transcripts.py` and the instruction-file guard's check of `.walk-approved`, to accept an answer the user gave on the item page, so the page's buttons can stay on for guarded-file items; if the trial shows they do not reach it, the buttons stay off for guarded-file items. It is a later build-slice of the answerable item-pages design, when that design replaces this GHI-MD.
- fleet-restart-at-login, 2026-11-21, folded from its archived task 485 by the review of its archived task list (GHI [Review the archived task list of agent-seat fleet-restart-at-login](https://github.com/nedsnodes/nedsnodes/issues/3836)), `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/fleet-restart-at-login/task-list-archive-2026-11-17/485.json`: build-slice 3 of the answerable item-pages design (its items 7 and 11, approved 2026-11-05 and 2026-11-06): at each turn and at start, the hook compares the logged-in account, and, if the trial shows that a successor does not hear presses, the publishing agent-session's id; it republishes the waiting page, under a new link after an account switch and the same link for a new session; and it updates the `#item_page` line, the link to the page in the item's closing line, and the walk-me-through skill's republish sentences. Loose end: the skill's sentence "republishing each item's page to the link that the item's #item_page line records" becomes wrong once this lands, since the old page stays on the old account and item 6 forbids deleting it. The design is on the unmerged branch `approval-walk-item-pages-answered-on-the-page-design-topic-branch`.
