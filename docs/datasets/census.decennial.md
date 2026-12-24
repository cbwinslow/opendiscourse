# 2020 census counts (incomplete)

**Only two numbers per area are loaded:** people (`P0010001`) and homes (`H0010001`) of 2020, for states and counties. The other tables of the 2020 census, every smaller
area, and the 2000 and 2010 censuses are not loaded. The [charter](../../inventory/charters/census.decennial.yaml) says what a complete load needs. For age, race, income and
housing use the [Census area tables](census.acs_5_bulk.md).

- **Row:** one number for one area in `fact.decennial_dhc_value`; the area is in `core.geography`.

## Traps
- **Most rows are parts of an area, not the area.** The file also counts the urban part, the rural part, the part inside a metro area and so on. They have the same
  `geography_type` as the whole, so 1,716 "state" rows describe 52 places. Adding them up counts people many times.
- **Take whole areas by the start of `geoid`:** `0400000US` for states, `0500000US` for counties. Any other digits after `040` or `050` mean a part or a variant.
- **Puerto Rico is included**, and the national total of 331,449,281 is without it.

## Example
```sql
SELECT right(g.geoid, 2) AS state_fips, v.value AS people
FROM fact.decennial_dhc_value v JOIN core.geography g USING (geography_id)
WHERE v.release_year = 2020 AND v.variable_id = 'P0010001' AND g.geoid LIKE '0400000US%' ORDER BY 2 DESC;
```

[Field list](../../inventory/fields/census.decennial.yaml)
