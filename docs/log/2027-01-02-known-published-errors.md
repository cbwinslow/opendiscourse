# Checks no longer fail on confirmed errors of the publisher

`trades-after-filing`, `unemployment-adds-up` and `us-code-titles-absent` failed every day on what the publisher printed, which hid new problems.

- `inventory/corrections/known_errors.yaml` may now list a check's exact lines under `problems`. `check-data` still runs the check and prints how many known
  errors it found, but fails only on a line that is not listed. A changed value is a new line. Nothing stored is changed.
- **House trades (64 lines, 50 reports):** compared with the filed reports on 2026-12-31.
- **Michigan, July 1998:** the counties add up to 304,351 unemployed, the state figure is 261,674. Both files of the Bureau of Labor Statistics hold the same figures.
- **U.S. Code (30 lines), read 2027-01-02:** 17 titles and appendices are in neither GovInfo's yearly list nor its records; 7 appendices exist only as a PDF
  without a name (Linear CLO-323); title 34 of 2011 to 2016 is no gap, since the old title was repealed and the new one began in 2017.
- The stored result of a check (`ingest.data_check`) counts only the new problems; the number of known ones is in the command's
  output and beside the source's name on the website's status page.
