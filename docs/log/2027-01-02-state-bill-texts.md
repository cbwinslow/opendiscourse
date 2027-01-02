# The wording of state bills

2027-01-02. Linear CLO-329 (step 6, the last table of GitHub #444); migration `a3d9c5f7e281`.

- Added `research-db load-openstates-bill-texts`, table `core.openstates_bill_text`, view `core.openstates_bill_text_detail` and a step in the monthly refresh. It reads the monthly files we keep; nothing is downloaded.
- Measured before loading, in the restored copy: about 1.55 million texts, 11 GB with the publisher's index. In a sample of 0.5%, about one text in four was marked unreadable and empty; the others had about 9,900 characters on average.
- Left out: `search_vector`, the publisher's index of the same words. No search index of our own yet; bill search is a later task.
- Kept per bill: the newest words. Where a month changed them, the earlier words stay in that month's file only.
- Check: `openstates-bill-texts-complete`.
- Not done here: the live load, which starts after the merge.
