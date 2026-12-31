# Amendments to treaties since 2003 can be loaded

2026-12-31, `CLO-331`; no schema change. Not loaded live yet. Follows [the note that found them](2026-12-31-missing-amendments.md).

- `research-db sync-executive-business amendment --congress N` now works from the 108th Congress on. There it reads only the amendments that Congress.gov lists and we do not hold, so it does not repeat GovInfo's bill files.
- One that names a bill is left to the bill file and named in the result (`left_to_bill_files`). One that names neither a bill nor a treaty is stored and marked, as since the 107th; the database rule already allowed it.
- The daily refresh and the build list run it. The check `amendments-listed-are-held` names the command for each Congress that has a gap.
