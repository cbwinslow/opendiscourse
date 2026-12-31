# The datasets that federal agencies publish, in the database

2026-12-31, `CLO-353`, second part. Migration `e5c9a1b7d248`.

- `research-db load-dataset-lists` reads the lists of 28 federal catalogs into `catalog.published_dataset`: 81,294 records on 2026-12-31, most of them data we do not hold.
- 139 records repeat an identifier in their own list (NASA 128, EPA's map catalog 11), and 105 of them differ from the entry they repeat. They share a row: the newest entry in full, the others in `other_records`, and their number in `listed`.
- A dataset that a later complete list leaves out gets `removed_at`; it is not deleted. A list that is refused, or names less than 80 percent of the datasets we knew, removes nothing and is reported. `--accept-short` says that the agency really dropped them.
- `changed_at` moves only when the agency's own entry differs.
- `research-db find-dataset --published medicaid enrollment` searches these lists.
- The website has the same search under "Datasets": what we hold or plan first, then what agencies publish. It does not say which published datasets we already hold, because no shared identifier links the two.
- Why not `catalog.resource`: that table holds what our own loaders can fetch, under our dataset ids (695,496 of its rows are FRED series). An agency's announcement has no such id, and most have no loader.
- Not covered: Treasury and HUD's main site (no list found), Homeland Security and Commerce (refused), state catalogs (later).
