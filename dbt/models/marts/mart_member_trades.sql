-- Trades House members reported, linked by the reviewed seat rule (inventory/contracts/house_trades.yaml).
-- Amounts are the published ranges. Nothing here says a trade was improper.
{{ config(materialized='view') }}

select
    t.document_id,
    t.line_number,
    r.person_id,
    r.doc_id,
    r.filing_year,
    r.filed_on,
    r.link_status,
    t.owner_code,
    case t.owner_code when 'SP' then 'spouse' when 'DC' then 'dependent child' when 'JT' then 'joint' else 'member' end as owner,
    t.asset,
    t.ticker,
    t.asset_type_code,
    t.transaction_type,
    t.is_partial_sale,
    t.traded_on,
    t.notified_on,
    r.filed_on - t.traded_on as days_to_report,
    t.amount_text,
    t.amount_low,
    t.amount_high,
    t.gain_over_200,
    t.filing_status,
    t.held_in,
    t.description,
    t.location,
    t.comments,
    d.canonical_url,
    r.source_artifact_id,
    case when r.read_status = 'read' then 'established' else 'exploratory' end as reliability_tier,
    'v1'::text as metric_version
from {{ source('fact', 'house_trade') }} t
join {{ source('fact', 'house_trade_report') }} r on r.document_id = t.document_id
join {{ source('core', 'document') }} d on d.document_id = t.document_id
