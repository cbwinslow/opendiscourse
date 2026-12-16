-- Store the versioned vote_kind classification for one roll call.
UPDATE core.roll_call
SET vote_kind = %(vote_kind)s,
    vote_kind_version = %(vote_kind_version)s
WHERE roll_call_id = %(roll_call_id)s;
