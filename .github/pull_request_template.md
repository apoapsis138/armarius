## Summary

<!-- Open with what the change does, for the user or the code, in a few sentences. Then the smallest diagram that shows it (a mermaid flowchart or a before/after table, not a diff, a text tree or other code block), or None. -->

## Evidence

<!-- Keep the bullet as it is laid out: **Before:**, then **After:** on the next line, indented two spaces, in the same bullet (not a table, not two bullets). Say how the after was seen: a test, a probe's screen text, a screenshot. Further bullets for tests, probes or timings go below it. -->

- **Before:** <what it did, or the test that failed>
  **After:** <what it does now, and how that was seen>

## Merge Danger

<!-- Keep the four paragraphs, with the blank lines between them. **Door:** says only one-way or two-way: two-way when a revert puts everything back, one-way when it can't (a saved field renamed, a pack's ids changed). **Blast Radius:** is one word. The detail goes in the paragraph after each, and says something (never just None or TBD). -->

**Door:** <one-way or two-way>

<what a revert puts back, and anything it doesn't>

**Blast Radius:** <one word>

<which saves, screens, packs or seats it touches>

## Armarius

### Story

<!-- STORY-n, or each story the change covers, one per line; then "Fixes #n" for each issue it fixes, or "Part of #n" for one it only partly fixes, each on its own line. -->

### Pattern

<!-- The design pattern it uses and why, or None. -->

### Rules

<!-- One line per rule built or changed: the rule in a few words, then its book and printed page (and errata), or None. -->

### Help

<!-- The help topics or how-tos changed, and any walkthrough guide or README screenshot it puts out of date, or None. -->

### Changelog

<!-- The fragment's file name, or None for a change the user won't see. -->

### Checks

<!-- `story_check --full`: N passed, N skipped; then anything else run. -->
