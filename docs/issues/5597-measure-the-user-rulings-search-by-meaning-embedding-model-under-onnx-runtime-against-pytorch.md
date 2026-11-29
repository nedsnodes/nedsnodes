---
issue: "[Measure the user-rulings search by meaning's embedding model under ONNX Runtime against PyTorch](https://github.com/nedsnodes/nedsnodes/issues/5597)"
---

# Measure the user-rulings search by meaning's embedding model under ONNX Runtime against PyTorch

The ruling lookup of GHI [ruling-agent keeps user-rulings, checks approval-walk items against them](https://github.com/nedsnodes/nedsnodes/issues/2118) is to get a search by meaning. An embedding model, BAAI/bge-small-en-v1.5, turns each store entry and each query into a vector, and the entries whose vectors are nearest to the query's come first. The search was tested with the model running on PyTorch, and it will be built on PyTorch. ONNX Runtime is a smaller library that can run the same model. This GHI asks for one measurement: is the same model much faster under ONNX Runtime, and does it give the same results?

## What the user decided

Told that the Python environment the search needs takes 1.4 GB of disk, most of it PyTorch, the user answered: "1GB of disk is not worth worrying about. But if a different method could be much faster that sounds like a good GHI to file." He then approved this GHI, answering "A" to item 28 of 69 of prime-intellect's approval-walk prime-intellect-open-items-refreshed-against-main-approval-walk-2026-11-26 (2026-11-29 03:29Z).

- Speed is the only reason to switch. Disk is not one.
- The search is to be built on PyTorch meanwhile, in the pull request that item 26 of the same approval-walk approved, which comes after pull request [Standing user-rulings lookup: score each entry by tag and phrase rarity times a recency weight, JSON in (GHI 2118)](https://github.com/nedsnodes/nedsnodes/pull/5223) merges. This GHI does not block it.
- The user set no number for "much faster". The measurement's result goes to him, and he decides whether it is fast enough to switch.

## What to measure

Write one program that runs the same model, not a quantized version of it, under PyTorch and under ONNX Runtime, on ned-box, close together in time, with the same nice level and thread count for both, and reports:

1. Load time: from starting the program to its first vector, library imports included. Time each library in a process of its own, with the model already on disk and `HF_HUB_OFFLINE=1`. The ONNX Runtime process must not import PyTorch, directly or through another library, because it would then pay PyTorch's import time too; the program checks that `torch` is not in `sys.modules` after the first vector.
2. Time per lookup: the time to turn one query into its vector and to find its top 10 by it with sqlite-vec, the SQLite extension that holds the vectors and compares them, with the model loaded. Give the two parts apart: the library that runs the model changes only the first.
3. Time per new entry: the time to turn one store entry into its vector, from its first 510 tokens, with the model loaded.
4. Same top 10: for each of the 16 cases described below, whether the two give the same ten entries in the top 10, in any order. Where they differ, list the entries that differ.

Report ned-box's load average beside each time. A switch is worth proposing only if ONNX Runtime is much faster. The user sees any case whose top 10 differs with the times.

## What is known

ONNX Runtime has not been measured. These are the PyTorch figures:

- One program that imported PyTorch, loaded the model and encoded one word took 17.37 s and peaked at 618,648 kB of memory (2026-11-28 22:23Z, in the transcript `nedlern@ned-box:/home/nedlern/.claude/projects/-home-nedlern-agents-prime-intellect/7b52df28-594f-46f7-8f0f-d769f0e08916.jsonl`). It is not a clean load time: the program did not use the downloaded copy of the model, and the time stamps in ned-box's `~/.cache/huggingface` show that it downloaded the 133 MB model during the run. How the 17.37 s divides was not measured.
- The benchmark programs' own "model load" of 0.19 s to 0.53 s starts after the first imports of the program and covers only building the model object, so it is not the load time of measurement 1.
- With the model loaded, encoding a query took a median of 0.06 s, and sqlite-vec's full scan 0.22 s, over 20 cases at a load average of 21 to 26.
- 971 new entries took 322 s, about 0.33 s each, at low priority (nice 10) and a load average of 26 to 29. That run encoded every 510-token window of each entry, 2,412 in all. The first-window method below encodes one window for each entry, so it does less work per entry; no run has timed it.

The last three come from the two results files listed below. ONNX Runtime is not installed in the benchmarks' Python environment, and their model folder holds no ONNX file of the model, so both have to be obtained.

## The 16 cases and how to rank them

Every folder named here is under `nedlern@ned-box:/home/nedlern/nedsnodes-logs/seats/prime-intellect/`.

- The cases are the 16 JSON files in `ruling-judge-benchmark-2026-11-24/cases/`. Each holds the query text (`walk_item_text`) and the time before which an entry must have been said to count (`cutoff_utc`).
- `ruling-meaning-search-2026-11-25/` holds the first benchmark: its program `ruling-meaning-search-embed-store-and-rank-benchmark-cases.py`, its Python environment (`venv`), the model (`hf-home`), the vectors (`index`) and `ruling-meaning-search-results-2026-11-25.md`.
- `ruling-meaning-search-sqlite-vec-2026-11-27/` holds the second: `ruling-meaning-search-sqlite-vec-and-pr-5223-score-rrf-benchmark.py`, the vectors of the 971 entries added since the first, and `ruling-meaning-search-sqlite-vec-results-2026-11-27.md`. Both ran with the first benchmark's `venv/bin/python`, `HF_HOME` set to its `hf-home`, and `HF_HUB_OFFLINE=1`.
- For one case, the pool is every entry with `state = 'standing'` and `said_at_utc` before the case's `cutoff_utc`, in the store `nedlern@ned-box:/home/nedlern/nedsnodes-logs/user-rulings/standing-user-rulings-decided-by-the-user-full-text-searchable.sqlite3`, opened read-only. An entry's text is its `text`, a newline, then its `agent_message_answered`, as the first benchmark's `entries()` builds it. Read the store once and embed the same texts under both libraries, because the store keeps growing and the benchmarks kept vectors but no texts.
- Use the search by meaning alone, with one normalized vector for each entry, made from its first 510 tokens, and the query in 510-token windows with the best window counting (the first benchmark's `windows()` cuts both). The results files call this method "cut". It is the one they recommend building. Compare its top 10 before it is combined with the tag-and-phrase score, because that combination is computed from this list and a score that the library does not change.
- As a check on the program, the benchmarks' PyTorch top 10 is the first ten entries of `top_50.meaning_cut` in `ruling-meaning-search-sqlite-vec-2026-11-27/ranks/<case>.json`. The program's PyTorch top 10 should match it, except where entries changed since.
- Write the program and its output in a new folder. Do not run the two benchmark programs' own commands: they write into their own folders, and `rank` overwrites the recorded results.

## What comes next

An agent runs the measurement, writes the results in the new folder, which goes beside the two benchmark folders in the log-store, and takes them to the user in an approval-walk, with a recommendation to switch or to stay on PyTorch. If he chooses to switch, the switch is a pull request of its own. Otherwise this GHI closes with the result recorded.
