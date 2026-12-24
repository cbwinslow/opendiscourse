# Presidents and vice presidents

Every term since 1789: 131 terms of 80 people, from the public-domain
[congress-legislators](https://github.com/unitedstates/congress-legislators) project (`executive.yaml`).

- **Row:** one term of one person in `mart.mart_executive_terms`, with `role` (`president` or `vice_president`), `party`, dates and `how_took_office`.
- **Load:** `research-db load-executives`, then `research-db build-marts --select mart_executive_terms`.
- **Join** on `person_id`. `bioguide_id` is filled for 107 of the 131 terms: only people who also served in Congress have one.

## Traps
- **`end_date` can be in the future.** It is the scheduled end of a term.
- **A term is not a presidency.** Two terms in a row are two rows; count people with `person_id`.
- **`congress_*` columns** count the same person's work in Congress, not in the White House.

## Example
```sql
SELECT full_name, party, start_date, how_took_office FROM mart.mart_executive_terms
WHERE role = 'president' AND how_took_office <> 'election' ORDER BY start_date;
```
