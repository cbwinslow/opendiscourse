-- No lobbying report is linked to a bill introduced after the report was posted.
select l.document_id, l.raw_bill_citation, l.posted_on, b.introduced_date
from {{ ref('mart_lobbying_bill_links') }} l
join {{ source('core', 'bill') }} b using (bill_id)
where b.introduced_date > l.posted_on
