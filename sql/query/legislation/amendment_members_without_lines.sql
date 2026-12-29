-- Files of one zip whose amendments have no action yet: bills loaded before the lines were read.
-- The few amendments published without any action come back each time, which costs one small read.
SELECT DISTINCT a.source_member
FROM core.bill_amendment a
WHERE a.source_artifact_id = %(artifact_id)s
  AND NOT EXISTS (
    SELECT 1 FROM core.amendment_action l
    WHERE l.amendment_congress = a.amendment_congress AND l.amendment_type = a.amendment_type AND l.amendment_number = a.amendment_number
  )
ORDER BY 1;
