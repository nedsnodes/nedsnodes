"""Limit how many agy runs go on at once on ned-box, across every program that starts agy.

A run takes one of AGY_RUNS_AT_ONCE_ON_NED_BOX_CEILING slots before it starts agy, and
waits, with no time limit, while all are taken. A slot is an flock on a slot file in
agy_run_slot_files_directory(), never a number kept in a file, so the kernel gives back
the slot of a run that is killed. A test overrides the directory by setting HOME.

The caller passes the slot's descriptor to agy with pass_fds, so when the program that
started agy is killed and agy outlives it, the slot stays taken until agy, and whatever it
started, is gone. A run that ends releases its slot even when a process agy left behind
still holds the descriptor, and so does scripts/run-gemini-task-from-brief.py when SIGINT
interrupts it, although its agy, in a session of its own, then runs on.

Off Linux there is no limit: the programs that start agy treat Linux as ned-box.
"""

import fcntl
import os
import pathlib
import sys
import time

AGY_RUNS_AT_ONCE_ON_NED_BOX_CEILING = 12
AGY_RUN_SLOT_FREE_CHECK_INTERVAL_SECONDS = 1.0
AGY_RUN_WAITING_FOR_SLOT_PRINTED_STDERR_LINE_PHRASE = "agy runs, the most allowed at once, are going on this machine; waiting, with no time limit, for one to end"


def agy_run_slot_files_directory():
    return pathlib.Path.home() / ".local" / "state" / "nedsnodes" / "agy-run-slots"


def agy_run_slot_taken_now_or_none():
    """The descriptor of a slot file locked now, or None when every slot is taken."""
    directory = agy_run_slot_files_directory()
    directory.mkdir(parents=True, exist_ok=True)
    for number in range(AGY_RUNS_AT_ONCE_ON_NED_BOX_CEILING):
        # Never deleted: a file made again in place of a locked one would let one more run start.
        descriptor = os.open(directory / f"slot-{number:02d}", os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(descriptor)
        except BaseException:
            os.close(descriptor)
            raise
        else:
            return descriptor
    return None


class AgyRunSlotOnNedBox:
    """One run's slot. `take` waits for it; `pass_fds` is what to give subprocess, empty when
    no slot is held; `release` gives it back, and does nothing when none is held. An OSError
    from `take` means a slot file could not be made, opened or locked, so agy must not start."""

    def __init__(self, program):
        self.program = program
        self.pass_fds = ()

    def take(self):
        if not sys.platform.startswith("linux"):
            return
        descriptor = agy_run_slot_taken_now_or_none()
        if descriptor is None:
            print(f"{self.program}: {AGY_RUNS_AT_ONCE_ON_NED_BOX_CEILING} {AGY_RUN_WAITING_FOR_SLOT_PRINTED_STDERR_LINE_PHRASE}.",
                  file=sys.stderr, flush=True)
            while descriptor is None:
                time.sleep(AGY_RUN_SLOT_FREE_CHECK_INTERVAL_SECONDS)
                descriptor = agy_run_slot_taken_now_or_none()
        self.pass_fds = (descriptor,)

    def release(self):
        for descriptor in self.pass_fds:
            # Unlocking frees the slot for every process that holds the descriptor; closing it would not.
            fcntl.flock(descriptor, fcntl.LOCK_UN)
            os.close(descriptor)
        self.pass_fds = ()
