---
status: accepted
---

# Test runs share the cores, and the full suite runs in CI

Several worktrees may be worked in on one computer at once. Test runs that together ask for more pytest workers than there are cores compete for the CPU: Pilot and Qt tests stop at their time limit behind tests that pass in seconds alone, and the full suite flakes. Until now each run took every core (`-n auto`) and the runs took turns, one at a time, so a second change waited for the whole of the first one's run, the full suite included.

Now two test runs may go at once, and each runs on its share of the cores: the cores divided by the runs at once (`WORKERS`, 12 on a 24-core machine). `tools/runner_turns.py` is the one place that says both numbers, and story_check and slice_tests take their `-n` from it; a third run waits for a turn. The full suite runs in the Checks workflow, on pull requests into `main` or a `spec-*` branch and every push to either, with the boot check after, so it no longer holds a contributor's computer; `story_check --full` stays for reproducing a failure the workflow found.

## Considered options

- **A fixed worker count, the same on every machine (`-n 2`):** simple, but slow on a big machine and still too many on a small one; a share of `os.cpu_count()` fits both.
- **Run every check in CI on every push, with no local slice:** no load on the computer at all, but a round trip of minutes for every slice of work.
- **Keep one run at a time with every core:** each run is fastest alone, but the second waits for the whole of the first.

## Consequences

- A run is slower than one alone on every core, but two go side by side. Measured on a 24-core machine, the full suite took about 6 minutes at 12 workers alone, and 6 and 9 minutes for two at once (both green); two at 8 workers took 8 and 11 minutes, so half the cores each is the faster split. The time limits (FULL_LIMIT 900 s, SLICE_LIMIT 600 s) allow for a run beside another.
- The Checks workflow also runs on `spec-*` branches (this widens ADR 0024's "pushes and pull requests to `main` only").
