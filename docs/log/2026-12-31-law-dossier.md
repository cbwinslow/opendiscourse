# One command gathers what we hold about a law

2026-12-31, `CLO-354`; no schema change.

- `research-db law-dossier 111-148` prints a law's passage and signature, passage votes by party, lobbying, cost estimates, sections of the U.S. Code, regulations and rules. `--json` gives the same for a program. It reads only.
- Every passage vote is shown with the bill's title on that day. The House passed the bill of the Affordable Care Act 416-0 as the "Service Members Home Ownership Tax Act", and that of the CARES Act 419-6 as the "Middle Class Health Benefits Tax Repeal Act". The House agreed to the final CARES Act by voice vote, so no member's vote on it exists.
- A section that cannot be read says why and the command ends with exit code 2; it is never shown as "none".
- Not included: amounts of lobbying money (a report covers all its issues together) and federal spending under a law (award records carry codes for emergency funds, but nothing here ties a code to its law).
