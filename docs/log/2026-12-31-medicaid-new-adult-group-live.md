# Medicaid's new adult group is in the live database, and the first study of a law reads it there

2026-12-31, CLO-344. No schema change.

- Loaded: 7,728 state months and 126 national months of enrollment, 2,576 state quarters and 46 national quarters of spending; 56 states and areas; January 2014 to June 2025.
- The states add up to CMS's own national row in every period that has one (`medicaid-new-adults-add-up`).
- `medicaid-new-adults-complete` first failed on age only: it wanted figures of the last 18 months. CMS's catalog had nothing newer that day, so the limit is now two years.
- `docs/research/medicaid-expansion/study.py` reads the tables instead of downloading the files. Its three result files are the same, byte for byte. It stops when the database holds another release than the one it used.
