INSERT INTO core.amendment_action (
  amendment_congress, amendment_type, amendment_number, entry, source_artifact_id,
  action_date, action_time, action_code, action_type, text, committee_codes, vote_chamber, vote_congress, vote_session, vote_roll, vote_at
) VALUES (
  %(amendment_congress)s, %(amendment_type)s, %(amendment_number)s, %(entry)s, %(source_artifact_id)s,
  %(action_date)s::date, %(action_time)s, %(action_code)s, %(action_type)s, %(text)s, %(committee_codes)s::text[], %(vote_chamber)s, %(vote_congress)s::smallint, %(vote_session)s::smallint, %(vote_roll)s::integer, %(vote_at)s::timestamptz
);
