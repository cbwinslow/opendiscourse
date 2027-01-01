# The 2020 census of the four island territories can be loaded

2027-01-01, CLO-327. Schema: `fact.decennial_numbers` replaced (`c3f9a6d1e284`), no new table.

- `load-decennial --year 2020 --islands` loads American Samoa, Guam, the Northern Mariana Islands and the U.S. Virgin Islands: 2,434 tables, 11,143 areas, 2,076,045 rows from three files each. Trial on
  the real files: 10 minutes, every figure read back equal, a second run changed nothing. Live load: see a later note.
- The national loader counted every 2020 area as its own and would have deleted the territories, or they the nation. Both now name their files; tests reload each beside the other.
- `decennial_numbers` picked a table by field name and year alone. It now reads a territory only when its state code is given.
- People and homes of 2020 in Census's separate summary tables (county and place, all four) equal the files. Areas in which everyone lives in one block have homes only; that is Census's privacy rule.
- Not found: a data folder for the "detailed cross-tabulations" listed in the documentation.
