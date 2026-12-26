# Congressional misconduct and disciplinary actions

Source: [govtrack/misconduct](https://github.com/govtrack/misconduct) (public domain, CC0-1.0), maintained by GovTrack.us from official House and Senate Ethics Committee reports, Office of Congressional Ethics referrals, floor censure/expulsion resolutions, and court records.

## What a row is

- **`fact.member_misconduct`**: one documented misconduct case or ethics investigation for a Member of Congress (1789 to present), keyed by a deterministic `misconduct_key`.
- **`fact.member_misconduct_consequence`**: one dated institutional action or outcome for that case (investigation opened, letter of admonishment, censure, expulsion, conviction), retaining the official committee or report `link`.

Every published field from `misconduct.yaml` is stored in typed columns and the full original YAML object is kept in `raw_record` (`jsonb`). No fields are dropped (see [field list](../../inventory/fields/govtrack.misconduct.yaml)).

## How to load and join

```bash
uv run research-db load-misconduct
uv run research-db load-misconduct --refresh
```

Join to `core.person` on `person_id`. The loader links strictly through `core.person_identifier` where `namespace = 'govtrack'` and `external_id = govtrack_id::text`. It never matches by name; any unmatched `govtrack_id` stays `person_id IS NULL` with `link_status = 'unmatched_govtrack_id'`.

## Known traps

- Some historical consequences only give a year (`1978`) or year-month (`2024-08`). In those rows `action_date` is `NULL` so no fake day is invented; use `action_year` for timeline queries and `action_date_text` for display.
- `tags` includes both status tags (`resolved`, `unresolved`) and category tags (`ethics`, `crime`, `elections`, `sexual-harassment-abuse`, `corruption`).

## Example query

```sql
SELECT p.full_name, m.allegation, m.is_resolved, m.last_action_year, c.body, c.action, c.link
FROM fact.member_misconduct m
JOIN core.person p ON p.person_id = m.person_id
JOIN fact.member_misconduct_consequence c ON c.misconduct_key = m.misconduct_key
WHERE 'ethics' = ANY(m.tags)
ORDER BY m.last_action_year DESC NULLS LAST
LIMIT 10;
```
