---
issue: "[Cold-read-fast-read: a stop during the check of new words waits for every running new-word call to end, up to 10 minutes, in `nn-systems/cold-read/cold-read-fast-read-new-words-fresh-reader-meaning-check.py`](https://github.com/nedsnodes/nedsnodes/issues/6020)"
---

# Cold-read-fast-read: a stop during the check of new words waits for every running new-word call to end, up to 10 minutes, in `nn-systems/cold-read/cold-read-fast-read-new-words-fresh-reader-meaning-check.py`

## Reproduction

Codex reproduced this while reviewing PR [5976](https://github.com/nedsnodes/nedsnodes/pull/5976) (Codex finding 0989b77609c5, in review 6115513532), with a launcher stub that sleeps. That pull request does not trigger it. It was reproduced again on main at commit `f2792369f` with this script, run as `python3 repro.py <checkout> <launcher>`, where `<launcher>` is a file holding `import time; time.sleep(20)`:

```python
import importlib.util, os, pathlib, signal, sys, tempfile, threading, time

repo = pathlib.Path(sys.argv[1])
launcher = pathlib.Path(sys.argv[2])
spec = importlib.util.spec_from_file_location(
    "nw", repo / "nn-systems/cold-read/cold-read-fast-read-new-words-fresh-reader-meaning-check.py")
nw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nw)
signal.signal(signal.SIGTERM, nw.cell_common.exit_on_sigterm)  # as cold-read-fast-read.py's main() does

answer = nw.NewWordsAnswer("", [("zorbleflux", "a made-up word"), ("quimbleton", "another made-up word")], [])
ask = nw.cold_read_cell_launcher_call_function_factory_with_one_deadline_shared_by_all_calls(
    launcher, pathlib.Path(tempfile.mkdtemp()))
start = time.monotonic()
threading.Timer(1.0, lambda: os.kill(os.getpid(), signal.SIGTERM)).start()
try:
    nw.new_words_fresh_reader_meaning_checks_run_into_report_section_and_stderr_lines(
        answer, whole_document=True, ask=ask, known_words=lambda: set())
except SystemExit as stop:
    print(f"SIGTERM sent at 1.0s; SystemExit({stop.code}) reached the caller after {time.monotonic() - start:.1f}s")
```

It printed `SIGTERM sent at 1.0s; SystemExit(143) reached the caller after 20.0s`: the stop came after 1 second, but it reached the caller only when the stub launchers ended, 19 seconds later.

## What is wrong

A cold-read-fast-read checks each word that the fast-clarify cold-read-cell lists as having a meaning of its own: one model call guesses the word's meaning, and a second compares the guess with the meaning the text gives. `new_words_fresh_reader_meaning_checks_run_into_report_section_and_stderr_lines()` runs these checks, up to 8 at once (`NEW_WORDS_CHECKED_AT_ONCE`), in the worker threads of a `concurrent.futures.ThreadPoolExecutor`. Each worker starts a cold-read-cell launcher with `subprocess.Popen` and waits for it in `process.communicate(timeout=remaining)`, where `remaining` runs to a deadline shared by every call, 10 minutes after the check started (`NEW_WORDS_MEANING_CHECKS_TOTAL_TIME_LIMIT_SECONDS`).

`main()` in `nn-systems/cold-read/cold-read-fast-read.py` turns SIGTERM and SIGHUP into `SystemExit`, so that the cleanup in its `finally` runs. Python runs signal handlers only in the main thread, so the `SystemExit` is raised there, in `pool.map()`. Leaving the `with` block then calls the executor's `shutdown(wait=True)`, which waits for every worker. No worker is told of the stop: each keeps waiting in `communicate()` until its launcher ends or the 10-minute deadline passes, and the workers still take the queued checks.

So a stopped cold-read-fast-read can keep running, and keep spending on model calls, for up to 10 minutes after the stop. Catching the stop around the `communicate()` call cannot help, because the `SystemExit` is never raised in a worker thread.

## What to do

Have the workers stop when the cold-read-fast-read is stopped. For example, set a `threading.Event` when the stop arrives; have each worker wait in `communicate()` with short timeouts and check that event between them, and when it is set, stop its launcher with `cell_common.stop_process_tree()` and return. Have each worker also check the event before it starts a launcher, because each word's check makes two calls one after the other, the guess and then the compare, and a worker must not start the compare after the stop. Cancel the queued checks before waiting for the workers, such as with `shutdown(cancel_futures=True)`. Add a case to `nn-systems/cold-read/tests/` that stops a check of new words whose launcher sleeps, and checks that the stop reaches the caller within seconds and leaves no launcher running.

GHI [Cold-read-fast-read: a stop during the fast-clarify cold-read-cell kills its launcher and leaves the reviewer running, in `nn-systems/cold-read/cold-read-fast-read.py`](https://github.com/nedsnodes/nedsnodes/issues/5973) covers the same kind of stop during the read's other launcher call, the fast-clarify cold-read-cell's, where the fault differs: there, the launcher is killed with SIGKILL.

## Outcome

Fixed by PR [cold-read-fast-read: a stop during the check of new words ends the running launchers and the queued checks at once](https://github.com/nedsnodes/nedsnodes/pull/6023), merged 2026-12-02 19:49:31Z at commit `a9d87570`. A stop now ends the running launchers and cancels the queued checks. That pull request also carries a test for the fix. The issue stayed open after the merge only because the pull request's description gave it no closing reference that GitHub reads.
