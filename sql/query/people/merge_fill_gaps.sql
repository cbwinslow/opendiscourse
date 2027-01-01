-- The kept record takes a birthday and gender it lacks. What it already says stands.
UPDATE core.person s
SET birthday = coalesce(s.birthday, d.birthday), gender = coalesce(s.gender, d.gender)
FROM core.person d
WHERE s.person_id = %(survivor)s AND d.person_id = %(duplicate)s
  AND ((s.birthday IS NULL AND d.birthday IS NOT NULL) OR (s.gender IS NULL AND d.gender IS NOT NULL))
