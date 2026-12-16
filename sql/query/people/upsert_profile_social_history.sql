-- Record every observed social-media handle/external_id in append-only history (R24).
INSERT INTO core.person_social_account_history (
  person_id, bioguide, network, handle, external_id,
  first_seen_at, last_seen_at, retired_at, source_artifact_id, run_id
)
SELECT
  pi.person_id, s.bioguide, s.network, s.handle, s.external_id,
  now(), now(), NULL, s.artifact_id, s.run_id
FROM profile_social AS s
LEFT JOIN core.person_identifier AS pi
  ON pi.namespace = 'bioguide' AND pi.external_id = s.bioguide
ON CONFLICT (bioguide, network, handle, external_id) DO UPDATE
SET person_id = EXCLUDED.person_id,
    last_seen_at = now(),
    retired_at = NULL,
    source_artifact_id = EXCLUDED.source_artifact_id,
    run_id = EXCLUDED.run_id
WHERE core.person_social_account_history.retired_at IS NOT NULL
   OR core.person_social_account_history.person_id IS DISTINCT FROM EXCLUDED.person_id
   OR core.person_social_account_history.source_artifact_id IS DISTINCT FROM EXCLUDED.source_artifact_id
RETURNING (xmax = 0) AS inserted;
