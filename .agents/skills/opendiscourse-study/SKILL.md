---
name: opendiscourse-study
description: 'Carry out a research question on the OpenDiscourse database, from the operator''s question to a merged note. Use when asked to study, analyse, compare or measure something about members, bills, votes, money, trades, districts or states, or to take the next question from Linear CLO-366.'
---

# OpenDiscourse study

The operator asks; you measure. Use the operator's question as it was asked. Add no opinion, no softened or sharpened conclusion, no advice.
When you are tempted to reframe something, ask the operator instead. In a study the operator wrote, correct plain errors only.

Read `docs/research/README.md` ("How a study is written") and one recent study. `opendiscourse_research.studykit` has the shared comparisons
and charts: use it before writing your own.

## Steps

1. **Claim it.** Comment on CLO-366 (or the question's own issue) that you have started. Work in your own worktree.
2. **Check the data before the method.** For each table: the years held, rows per year, and the newest results of its checks in
   `ingest.data_check`. Read `inventory/corrections/known_errors.yaml` for records to leave out. If data is missing, name the exact gap on the
   issue and stop: loading is another session's work.
3. **Fix the method.** Write `docs/research/<subject>/method.md`: groups, years, main measure, checks, what you expect, what it cannot show.
   Commit it before any result is computed, and post it on the issue in 3 to 5 plain lines. Then carry on; do not wait.
4. **Measure with one script** kept beside the note, which reads the database and writes every number and chart. No number is typed by hand.
   Read-only connection, a statement timeout, and no full scan of a large table while loads run.
5. **Check, and loop until nothing changes:**
   - Recompute the main number a second way (other table, or a published total). If they differ, find out why before going on.
   - Look for what speaks against the result: other years, other groups, leaving out the largest item.
   - Run the script again: the same numbers must come out. Compare every number in the text with its output.
   - A change of method after seeing results is allowed only when it is written down as such.
6. **Write it**, result first, with its range and its limits. No verdict on a person, and no cause that the method cannot carry.
7. **Ship it** with the `opendiscourse-ship` skill. Add the row in `docs/research/README.md` with the question, not the result.

## Done when

The script reproduces every number, the pull request is merged, and the issue has a two-line answer with a link.
