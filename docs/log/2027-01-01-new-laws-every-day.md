# New laws are fetched by the daily refresh

2027-01-01. No schema change.

- Public Laws 119-155, 119-163 and 119-164 had no text here. GovInfo's file list (read 2027-01-01) holds 161 public laws of the 119th Congress, the same 161 that we hold; those three are not in it.
  Congress.gov dates them 2026-12-03, 2026-12-17 and 2026-12-12 in the order 155, 164, 163.
- `refresh-congress` never ran `sync-laws`, so they would not have arrived by themselves. It is now the last step, for Congresses from the 113th.
- `laws-numbered-without-gap` and `laws-of-bills-have-text` leave out a law that a bill became in the last 60 days. After that they report it again. The 60 days are our choice, not a rule of the publisher.
