INSERT INTO core.amendment_cosponsor (
  amendment_congress, amendment_type, amendment_number, entry, source_artifact_id,
  bioguide_id, name, party, state, district, sponsored_on, is_original, withdrawn_on
) VALUES (
  %(amendment_congress)s, %(amendment_type)s, %(amendment_number)s, %(entry)s, %(source_artifact_id)s,
  %(bioguide_id)s, %(name)s, %(party)s, %(state)s, %(district)s::smallint, %(sponsored_on)s::date, %(is_original)s::boolean, %(withdrawn_on)s::date
);
