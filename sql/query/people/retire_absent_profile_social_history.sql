-- Mark previously seen social handles/accounts as retired when absent from the latest file (R24).
-- Never deletes history rows so handle changes and dropped accounts remain auditable.
UPDATE core.person_social_account_history AS h
SET retired_at = now()
WHERE h.retired_at IS NULL
  AND NOT EXISTS (
    SELECT 1
    FROM profile_social AS s
    WHERE s.bioguide = h.bioguide
      AND s.network = h.network
      AND s.handle IS NOT DISTINCT FROM h.handle
      AND s.external_id IS NOT DISTINCT FROM h.external_id
  )
RETURNING 1;
