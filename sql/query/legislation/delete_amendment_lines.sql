-- The lines of one amendment are replaced as a whole: they have no identifier of their own.
WITH actions AS (
  DELETE FROM core.amendment_action WHERE amendment_congress = %(amendment_congress)s AND amendment_type = %(amendment_type)s AND amendment_number = %(amendment_number)s
)
DELETE FROM core.amendment_cosponsor WHERE amendment_congress = %(amendment_congress)s AND amendment_type = %(amendment_type)s AND amendment_number = %(amendment_number)s;
