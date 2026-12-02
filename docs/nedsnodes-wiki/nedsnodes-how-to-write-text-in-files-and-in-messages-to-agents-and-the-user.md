# How to write a text

This page says in what order to write a text and what to leave out.

The order below applies to a text that explains or proposes something, such as an approval-walk item, a design, a wiki page, a GHI-MD, a pull request description, a report or a message. The sections "What to leave out" and "How to state it" apply to every text, including tool-messages-to-agent and code comments.

## Order

1. Open with the conclusion, in one or two sentences: the decision, the recommendation, the root cause, or what the text is for.

2. When the text describes something with parts, say how they fit together and why they work that way, before any step or detail.

3. When the text has steps, give them in dependency order: a step comes before every step that uses its result. Each step says what it does, what it changes and, when the reason is not plain, why.

4. When something is unverified or unsettled, end with a section headed "Open questions": one line for each claim you have not verified and each requirement that is not settled.

## What to leave out

Include a detail only when it changes what the reader understands or what the reader does next. Name only the limits, edge cases and failures that can break the system or change the reader's decision. Leave out what the code itself shows, flags left at their defaults, and implementation details that do not change behavior.

## How to state it

State each point clearly and concisely, in the fewest words that make it clear. Cut filler and repetition, never a reason: keep "X requires Y because Z".

Write no shorthand, no sentence fragments outside headings, tables and short list items, and no word that only an agent or a tool uses, other than a glossary's term.

Be concrete: use a real, relevant or well-known example or a specific detail, not an abstraction.

Prefer short sentences that are easy to understand.

## Absolutes in agent-instructions and tool-messages-to-agent

When writing agent-instructions or a tool-message-to-agent, absolute words like "always", "never", "every", "all" or "cannot" can backfire in unforeseen conditions. Before you write such a word, look for an exception; if you find any, name each or soften the wording; if you find none, the absolute stands.
