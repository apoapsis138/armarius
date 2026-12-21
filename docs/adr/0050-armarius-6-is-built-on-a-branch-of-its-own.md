---
status: accepted
---

# Armarius 6 is built on a branch of its own

Supersedes ADR 0024 until the cutover below, and restates it for after.

ADR 0024 keeps `main` as the one long-lived branch, always releasable. Armarius 6 replaces the core under the desktop (ADR 0047, ADR 0048, ADR 0049): for months the app on that core can't open a 5.x saga or host a seat, so it can't be released, while 5.x still needs bug fixes.

So, until 6.0.0:

- **`summer` is a second long-lived branch**, cut from `main`. Armarius 6 is built there, one short-lived story branch at a time, each merged by pull request like any other. Nothing is pushed to `summer` directly.
- **`main` stays 5.x.** It keeps taking fixes and releasing 5.x versions as ADR 0024 describes. A 5.x fix that matters to Armarius 6 is made again on `summer`; it is not cherry-picked, since the cores differ. Neither branch is merged into the other before the cutover.
- **Each branch keeps its own docs.** `DESIGN.md` and `CONTRIBUTING.md` on `summer` describe Armarius 6; `main`'s describe 5.x.
- **The Checks and pull request description workflows run on both**, and a pull request goes into the branch it was cut from.

**The cutover.** When `summer` meets the bar for 6.0.0 (the core saga at parity with 5.x outside the virtual tabletop and Chronicle pages, Remote seats hosted from the desktop, 5.x sagas converted on open, and Windows and Linux builds), the maintainer tags `main` as `v5-final`, copies the 5.x loader from that tag into the converter's frozen reader, and merges `summer` into `main` as 6.0.0. From then on `main` is again the one long-lived branch, trunk-based as ADR 0024 set out, and `summer` is retired.

## Considered options

- **Build Armarius 6 behind a setting on `main`** (ADR 0027): one branch, but both cores in one tree, every check run against both, and each 5.x fix made around half-built code.
- **A new repository:** a clean history, but the desktop, assets and print engine are carried across anyway, and their history with them is worth keeping.
- **Replace the core piece by piece on `main`:** no long-lived branch. It stays the fallback if the branch is stopped at its checkpoint, since the store, the single writer and the Commands can each come into 5.x behind the current desktop.

## Consequences

- The `v5-final` tag and the merge into `main` are the maintainer's, and one-way.
- `summer` never edits a 5.x changelog fragment. Each 5.x release on `main` deletes the fragments it publishes, so at the merge the deletions carry over cleanly and no 5.x entry is published twice; an edit on `summer` would make that a conflict.
- While both branches live, every pull request names its base on purpose: `main` for a 5.x change, `summer` for an Armarius 6 one.
- The converter reads 5.x saves through a frozen copy taken at the cutover, so a 5.x fix to the save format made before then is caught by `tests/test_v5_landing.py` when the copy is taken.
