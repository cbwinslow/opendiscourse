-- Link Senate roll calls to the bills their document or amendment parent names, for the ones not
-- linked yet. Runs at the end of a sync so a bill loaded after its roll call still gets linked on
-- the next run. By Congress, type and number only:
--   1. Direct bill document: document_type is one of the eight bill types and document_number is digits.
--   2. Amendment parent bill (R2): when the document itself is not one of the eight bill types
--      (e.g. S.Amdt. or empty), link via amendment_to_document_number when it names one of the eight
--      bill types (e.g. "H.R. 1", "S.Con.Res. 11"). Treaties ("Treaty Doc.") and nominations stay unlinked.
-- document_congress is the Congress the file states; older files omit it and mean the roll call's own.
-- Uses a single computed bill key in a CTE so PostgreSQL performs a fast hash/index join instead of
-- an OR nested loop across core.bill.
WITH targets AS (
  SELECT
    r.roll_call_id,
    COALESCE(r.document_congress::text, r.legislative_session) AS target_congress,
    CASE
      WHEN r.document_number ~ '^[0-9]+$'
       AND r.document_type IN (
         'H.R.', 'S.', 'H.Res.', 'S.Res.', 'H.Con.Res.', 'S.Con.Res.', 'H.J.Res.', 'S.J.Res.'
       )
      THEN translate(upper(r.document_type), ' .', '') || r.document_number
      WHEN COALESCE(r.document_type, '') NOT IN (
         'H.R.', 'S.', 'H.Res.', 'S.Res.', 'H.Con.Res.', 'S.Con.Res.', 'H.J.Res.', 'S.J.Res.'
       )
       AND r.amendment_to_document_number ~ '^(H\.R\.|S\.|H\.Res\.|S\.Res\.|H\.Con\.Res\.|S\.Con\.Res\.|H\.J\.Res\.|S\.J\.Res\.)\s*[0-9]+$'
      THEN translate(upper(r.amendment_to_document_number), ' .', '')
    END AS target_bill_key
  FROM core.roll_call r
  WHERE r.chamber = 'senate' AND r.jurisdiction = 'us' AND r.bill_id IS NULL
    AND r.legislative_session = ANY(%(congresses)s::text[])
)
UPDATE core.roll_call r
SET bill_id = b.bill_id
FROM targets t
JOIN core.bill b
  ON b.jurisdiction = 'us'
 AND b.legislative_session = t.target_congress
 AND b.bill_type IN ('hr', 'hres', 'hjres', 'hconres', 's', 'sres', 'sjres', 'sconres')
 AND upper(b.bill_type) || b.bill_number = t.target_bill_key
WHERE r.roll_call_id = t.roll_call_id
  AND t.target_bill_key IS NOT NULL;
