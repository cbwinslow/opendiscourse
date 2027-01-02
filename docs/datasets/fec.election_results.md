# Federal election results

The FEC's official results for President, Senate and House, 2002-2024: every candidate, with primary, runoff, general, convention and
ranked-choice votes. Part of the [dataset guides](README.md); for the money side see [Campaign finance](fec.campaign_finance.md).

## Tables

| Table | One row is |
|---|---|
| `fact.election_line` | a published line: a candidate, one candidate's parties together, a total or a note |
| `fact.election_vote` | the votes and share of that line in one round (`stage`) |
| `fact.election_party` | what a party label meant in a year (and state, for 2024) |

- **Load:** `research-db load-statistics election_results --year 2022`, even years only. Every value is compared with the workbook before the year is saved.
- **Join the tables** on `year, sheet, entry`. `file_no` and `source_line` lead to the published file.
- **Checks:** `election-results-complete`, `statistics-match-files` and `election-results-add-up` in `inventory/checks.yaml`.

## Joins
Places: `state` is the postal code and `district` two digits (`00` for one seat per state). Use the district map of that election's Congress.
Money: an element of `fec_ids` equals the candidate id in the [FEC tables](fec.campaign_finance.md). About 4 in 100 candidate lines for Congress have no valid id; a misprinted id is kept only in `fec_id_printed` (14 candidate lines) and is never corrected or matched.
Candidates are **not** linked to members of Congress. That join is closed in `inventory/sources.yaml` until it is reviewed, and names must not be used for it. A pending-review, disabled contract `fecelections` (`inventory/contracts/fec_elections.yaml`) proposes an exact `fec_ids` → `core.person_identifier(namespace='fec')` → unique BioGuide route; it does not take effect until the operator approves it. On the live data that rule would link 7,119 candidate lines to 1,426 people; 188 lines reaching the one matched person without a BioGuide id, 32 multi-id lines with no match, one malformed-id line and the rest stay unlinked. See the [join map](joins.md) for the measured counts.

**Study mart:** `mart.mart_federal_election_results` has one row per candidate line × vote stage, with `party_name`, `district_geoid`, `district_boundary_vintage` (odd first year of Congress for 108th–118th; 2024 for 119th; NULL for President and specials) and printed `fec_ids`. It intentionally attaches no `person_id` while the `person_join` gate is blocked. See the [join map](joins.md) for boundary and party coverage.

## Traps
- **Add up only `kind = 'candidate'`.** `combined` is the sum of one candidate's party lines (New York, Connecticut, South Carolina), and `repeat` was printed twice.
- **One candidate can have several lines**, one for each party. Group by `name` within the contest before ranking.
- **`votes` can be empty** with `votes_printed` set: `Unopposed`, `n/a`, or a mark explained in a note. A number in brackets is a part of a sum and is read as a number.
- **Two contests for one seat** can share an election day. `term` is `full` or `unexpired`; New Jersey 13 and Texas 22 of 2006 are not told apart by the FEC, so their candidates add up to two totals.
- **Louisiana** votes in November and, if needed, in a `general_runoff`; in Georgia and others a runoff can also replace the first result.
- **`share` is a fraction** (0.52), of the party's votes in a primary.
- **2020 and 2022 special elections** are on sheets with `contest = 'special'`, and can belong to the year before or after.

## Gaps
- For Congress, 2024 has only the candidates on the ballot (`contest = 'ballot'`). The 2024 presidential sheet gives last names without party or id.
- Results of 1982-2000 are published as PDF only, except two sheets of 1996, and are not loaded.
- 2020: the FEC's Texas total for President is 460 below its own candidate lines.

## Example

```sql
-- Closest House races of 2022: votes between first and second
WITH ranked AS (
  SELECT l.state, l.district, l.name, sum(v.votes) AS votes, row_number() OVER (PARTITION BY l.state, l.district ORDER BY sum(v.votes) DESC) AS place
  FROM fact.election_line l JOIN fact.election_vote v USING (year, sheet, entry)
  WHERE l.year = 2022 AND l.contest = 'congress' AND l.office = 'H' AND l.term IS NULL AND l.kind = 'candidate' AND v.stage = 'general' AND v.votes IS NOT NULL
  GROUP BY l.state, l.district, l.name)
SELECT a.state, a.district, a.name, b.name AS second, a.votes - b.votes AS margin
FROM ranked a JOIN ranked b USING (state, district) WHERE a.place = 1 AND b.place = 2 ORDER BY margin LIMIT 10;
```
