# 121 Senate amendments since the 108th Congress are missing

2026-12-31, `CLO-331`; no schema change, nothing loaded.

- From the 108th Congress on, amendments come from GovInfo's bill files. An amendment to a treaty is in no bill file, so 121 were never read; 69 of them are of the 111th. The three of those that were looked up amend the New START treaty.
- The number comes from Congress.gov's own list of amendments, which the loader of amendment texts already reads. Every other amendment on that list since the 108th is held.
- Numbers that neither source has, such as 222 of the 113th, are not on Congress.gov's list. They are no gap on our side.
- The check `amendments-listed-are-held` names the missing ones by Congress and fails until a loader reads them. Nominations, treaties and the amendments of the 97th to 107th already have `executive-business-complete`, which passes.
