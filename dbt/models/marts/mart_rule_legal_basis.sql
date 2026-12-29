-- The laws behind each rule and proposed rule since 1994: Federal Register document, the part of the regulations it changes, and each law that part's authority line cites.
-- It links a rule to what the whole part rests on, as printed, never to the one law behind one change; `basis` and `edition` say which edition was read. `authority` is the evidence.
-- A public law leads to its bill where the bill is held (`bill_id`). One rule has many rows: count distinct documents.
select r.publication_date, r.document_number, r.document_type, r.cfr_title, r.cfr_part, r.edition, r.basis, a.unit, a.heading as unit_heading,
    c.citation_type, c.form, c.status, c.usc_title, c.usc_section, c.usc_identifier, c.in_current_code, c.first_code_year, c.last_code_year,
    c.public_law, b.bill_id, c.executive_order, c.printed, a.authority, a.authority_id
from {{ ref('mart_rule_authority_edition') }} r
join {{ ref('mart_regulation_authority') }} a on a.cfr_title = r.cfr_title and a.cfr_part = r.cfr_part and a.edition = r.edition
join {{ ref('mart_authority_citation') }} c on c.authority_id = a.authority_id
left join {{ source('core', 'bill_law') }} b on b.law_type = 'Public Law' and b.law_number = c.public_law
