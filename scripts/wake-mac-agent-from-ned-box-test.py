#!/usr/bin/env python3
"""Tests for wake-mac-agent-from-ned-box.py.

ssh is replaced by a stub (NEDSNODES_SSH_PROGRAM) that records its arguments
and answers as told, so no test connects to the Mac. The round-trip case makes
the stub play sshd: it runs the Mac's forced command with SSH_ORIGINAL_COMMAND
set to the request and HOME set to a scratch directory.

Run: python3 scripts/wake-mac-agent-from-ned-box-test.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CALLER_PATH = Path(__file__).with_name("wake-mac-agent-from-ned-box.py")
FORCED_COMMAND_PATH = Path(__file__).with_name("mac-request-from-ned-box-forced-command.py")

failures = []


def check(case_name, condition, detail=""):
    if condition:
        print(f"PASS  {case_name}")
    else:
        print(f"FAIL  {case_name}: {detail}")
        failures.append(case_name)


def run_caller(arguments, ssh_body=None, play_sshd=False, timeout_seconds=None):
    """Return (result, ssh arguments or None, {agent: wake file text} on the played Mac)."""
    scratch = Path(tempfile.mkdtemp(prefix="wake-mac-agent-test-"))
    record = scratch / "ssh-arguments.json"
    stub = scratch / "ssh-stub"
    lines = ["#!/bin/sh", f"""python3 -c 'import json,sys; json.dump(sys.argv[1:], open("{record}","w"))' "$@" """]
    if play_sshd:
        lines.append('for last; do :; done')
        lines.append(f'SSH_ORIGINAL_COMMAND="$last" HOME="{scratch}" exec "{sys.executable}" "{FORCED_COMMAND_PATH}"')
    else:
        lines.append(ssh_body or "exit 0")
    stub.write_text("\n".join(lines) + "\n")
    stub.chmod(0o755)
    environment = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(scratch), "NEDSNODES_SSH_PROGRAM": str(stub)}
    if timeout_seconds:
        environment["NEDSNODES_MAC_SSH_TIMEOUT_SECONDS"] = str(timeout_seconds)
    result = subprocess.run([sys.executable, str(CALLER_PATH), *arguments], capture_output=True, text=True, env=environment)
    sent = json.loads(record.read_text()) if record.exists() else None
    wake_directory = scratch / ".local" / "state" / "nn-agents" / "wake"
    woken = {path.name: path.read_text() for path in wake_directory.iterdir()} if wake_directory.is_dir() else {}
    shutil.rmtree(scratch)
    return result, sent, woken


for arguments in ([], ["agy", "nn-leader"]):
    result, sent, _ = run_caller(arguments)
    check(f"{arguments!r} is a usage error, and nothing is sent",
          result.returncode == 2 and "usage:" in result.stderr and sent is None, (result.returncode, result.stderr))

for name in ("codex", "../agy", "agy;true", "-agy", "a b"):
    result, sent, _ = run_caller([name])
    check(f"a name the Mac would refuse is refused here, and nothing is sent: {name!r}",
          result.returncode == 2 and sent is None and "no request was sent, because" in result.stderr, (result.returncode, result.stderr))

for agent in ("agy", "nn-leader"):
    result, sent, woken = run_caller([agent], play_sshd=True)
    check(f"round trip: waking {agent} sends 'wake {agent}' as one argument after the destination, "
          "and the Mac writes that agent's wake file",
          result.returncode == 0 and sent is not None and sent[-2:] == ["el@edwards-macbook-air.local", f"wake {agent}"]
          and list(woken) == [agent], (result.returncode, result.stderr, sent, woken))

result, sent, _ = run_caller(["agy"], ssh_body="echo 'ssh: connect to host el@edwards-macbook-air.local: No route to host' >&2; exit 255")
check("an unreachable Mac exits 1 and says agy was not woken",
      result.returncode == 1 and "agy was not woken" in result.stderr, (result.returncode, result.stderr))

result, sent, _ = run_caller(["agy"], ssh_body="echo 'could not be written' >&2; exit 6")
check("a Mac that could not write the wake file exits 1 and passes its reason on",
      result.returncode == 1 and "could not be written" in result.stderr, (result.returncode, result.stderr))

result, sent, _ = run_caller(["agy"], ssh_body="sleep 5", timeout_seconds=0.5)
check("a Mac that does not answer in time exits 1 and says agy may not have been woken",
      result.returncode == 1 and "agy may not have been woken" in result.stderr, (result.returncode, result.stderr))

print()
if failures:
    print(f"{len(failures)} case(s) failed")
    sys.exit(1)
print("all cases passed")
