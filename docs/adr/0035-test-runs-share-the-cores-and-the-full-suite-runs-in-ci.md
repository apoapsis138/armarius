---
status: accepted
---

# Test runs share the cores, and the full suite runs in CI

Several worktrees may be worked in on one computer at once. Test runs that together ask for more pytest workers than there are cores compete for the CPU: Pilot and Qt tests stop at their time limit behind tests that pass in seconds alone, and the full suite flakes. Until now each run took every core (`-n auto`) and the runs took turns, one at a time, so a second change waited for the whole of the first one's run, the full suite included.

Now two test runs may go at once, and each runs on its share of the cores: the cores divided by the runs at once (`WORKERS`, 12 on a 24-core machine). `tools/runner_turns.py` is the one place that says both numbers, and story_check and slice_tests take their `-n` from it; a third run waits for a turn. The full suite runs once, in the Checks workflow on the pull request into `main` (it already did), now with the boot check after, and no longer also on the contributor's computer before it; `story_check --full` stays for reproducing a failure the workflow found.

## Considered options

- **A fixed worker count, the same on every machine (`-n 2`):** simple, but slow on a big machine and still too many on a small one; a share of `os.cpu_count()` fits both.
- **Run every check in CI on every push, with no local slice:** no load on the computer at all, but a round trip of minutes for every slice of work.
- **Also run the Checks workflow on every branch a change passes through on its way to `main`:** each runs the whole suite on GitHub again (about 15 minutes) for code that is tested once more on its pull request into `main`.
- **Keep one run at a time with every core:** each run is fastest alone, but the second waits for the whole of the first.

## Consequences

- A run is slower than one alone on every core, but two go side by side. Measured on a 24-core machine, the full suite took about 6 minutes at 12 workers alone, and 6 and 9 minutes for two at once (both green); two at 8 workers took 8 and 11 minutes, so half the cores each is the faster split. The time limits (FULL_LIMIT 900 s, SLICE_LIMIT 600 s) allow for a run beside another.
