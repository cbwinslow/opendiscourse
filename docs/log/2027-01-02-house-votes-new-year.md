# The daily job copes with a House vote page that still shows last year

2027-01-02. Linear CLO-319. No schema change.

The first hand run of `refresh-congress --congress 120` stopped at House votes: the Clerk's 2027 page is a copy of the 2026 page, and its links to
2027 vote lists answer 404. The reader now takes a page that lists only another year's votes as "no votes yet" until 60 days after January 3;
later it is an error again. The Senate reader already had this rule.
