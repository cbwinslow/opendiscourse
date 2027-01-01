-- The joined record whole, before anything moves: its row, its identifiers, and the name assertions that will be dropped.
UPDATE ingest.person_merge SET duplicate_record = jsonb_build_object(
  'person', (SELECT to_jsonb(p) FROM core.person p WHERE p.person_id = %(duplicate)s),
  'identifiers', (SELECT coalesce(jsonb_agg(to_jsonb(i) ORDER BY i.namespace, i.external_id), '[]'::jsonb)
                  FROM core.person_identifier i WHERE i.person_id = %(duplicate)s),
  'names_dropped', (SELECT coalesce(jsonb_agg(to_jsonb(d) ORDER BY d.person_name_source_id), '[]'::jsonb)
                    FROM core.person_name_source d
                    WHERE d.person_id = %(duplicate)s AND EXISTS (
                      SELECT 1 FROM core.person_name_source s
                      WHERE s.person_id = %(survivor)s AND s.name_kind = d.name_kind
                        AND s.dataset_id = d.dataset_id AND s.source_vintage = d.source_vintage)))
WHERE person_merge_id = %(merge_id)s
