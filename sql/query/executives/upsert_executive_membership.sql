-- Upsert one presidential or vice-presidential term in core.membership (Phase 4A).
INSERT INTO core.membership (
  person_id, organization_id, role, start_date, end_date, source_artifact_id, metadata
) VALUES (
  %(person_id)s, %(organization_id)s, %(role)s, %(start_date)s, %(end_date)s,
  %(source_artifact_id)s, %(metadata)s
)
ON CONFLICT (person_id, organization_id, role, start_date)
WHERE source_artifact_id IS NOT NULL
DO UPDATE SET
  end_date = EXCLUDED.end_date,
  source_artifact_id = EXCLUDED.source_artifact_id,
  metadata = EXCLUDED.metadata
WHERE core.membership.end_date IS DISTINCT FROM EXCLUDED.end_date
   OR core.membership.metadata IS DISTINCT FROM EXCLUDED.metadata
RETURNING (xmax = 0) AS inserted;
