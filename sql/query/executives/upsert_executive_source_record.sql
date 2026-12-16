-- Store a lossless JSON safety copy of one executive.yaml entry.
INSERT INTO core.legislator_source_record (
  source_file, member_key, bioguide, record, source_artifact_id, run_id
) VALUES (
  'executive.yaml', %(member_key)s, %(bioguide_key)s, %(record)s, %(source_artifact_id)s, %(run_id)s
)
ON CONFLICT (source_file, member_key, bioguide) DO UPDATE SET
  record = EXCLUDED.record,
  source_artifact_id = EXCLUDED.source_artifact_id,
  run_id = EXCLUDED.run_id,
  loaded_at = now()
WHERE core.legislator_source_record.record IS DISTINCT FROM EXCLUDED.record
   OR core.legislator_source_record.source_artifact_id IS DISTINCT FROM EXCLUDED.source_artifact_id
RETURNING (xmax = 0) AS inserted;
