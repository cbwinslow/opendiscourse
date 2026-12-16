-- State Governor executive bill actions: signings, vetoes, overrides, and enactments (Phase 3C).
-- Built directly from evidence-backed core.bill_action rows promoted from OpenStates.
{{ config(materialized='table') }}

select
    ba.bill_action_id,
    ba.bill_id,
    b.jurisdiction,
    b.legislative_session,
    b.bill_type,
    b.bill_number,
    b.title as bill_title,
    ba.action_date,
    case
        when 'executive-signature' = any(ba.classification) then 'signed'
        when 'executive-veto' = any(ba.classification)
          or 'executive-veto-line-item' = any(ba.classification) then 'vetoed'
        when 'veto-override-passage' = any(ba.classification)
          or 'veto-override-failure' = any(ba.classification) then 'veto_override'
        when 'became-law' = any(ba.classification) then 'became_law'
        when 'executive-receipt' = any(ba.classification) then 'sent_to_governor'
        else 'executive_other'
    end as action_category,
    ba.classification,
    ba.description,
    ba.source_artifact_id,
    'v1'::text as metric_version
from {{ source('core', 'bill_action') }} ba
join {{ source('core', 'bill') }} b
  on b.bill_id = ba.bill_id
where b.jurisdiction <> 'us'
  and ba.classification && array[
      'executive-signature',
      'executive-veto',
      'executive-veto-line-item',
      'veto-override-passage',
      'veto-override-failure',
      'executive-receipt',
      'became-law'
  ]::text[]
