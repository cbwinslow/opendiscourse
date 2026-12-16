select
    roll_call_id,
    person_id,
    position,
    position_raw,
    party_at_vote,
    state_at_vote
from {{ source('fact', 'member_vote') }}
