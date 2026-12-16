-- Read roll calls that need vote_kind classification (either unclassified or on an older rule version).
SELECT roll_call_id, question, document_type
FROM core.roll_call
WHERE vote_kind IS NULL OR vote_kind_version IS DISTINCT FROM %(version)s;
