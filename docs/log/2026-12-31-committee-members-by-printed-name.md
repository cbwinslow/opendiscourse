# Printed name and state find past committee members without a wrong person, when the first name is used too

31 December 2026. CLO-340, step 2. Measurement only: it approves no rule. No schema change.

**Question.** The Congressional Directory prints "David Scott, of Georgia" and no ID. Do chamber, Congress, state and surname find the right member?

**Test.** Five editions (February 2014, February 2016, October 2018, July 2020, October 2022), main pages of the standing committees of both
chambers, read by program: 180 committee lists, 5,662 printed names. Answers were compared with the versions of
`committee-membership-current.yaml` just before and after each edition, which carry BioGuide IDs.

| Chamber, Congress, state and surname find | Names | Share |
| -- | -- | -- |
| one member | 5,570 | 98.4% |
| two members with the same surname | 91 | 1.6% |
| nobody (Tom Udall, printed in 2022 after he had left) | 1 | 0.02% |

- **Wrong person: none seen.** For 5,543 of the 5,570 the printed first name agreed as well. The other 27 were read one by one: short forms
  ("Tom" for Thomas), initials ("G. K. Butterfield") or a first name lost in reading the columns.
- **The 91 shared surnames** are seven pairs or groups in the House (Scott GA, Davis IL, Maloney NY, Sánchez CA, Johnson and Green TX, Miller CA) and Rooney FL.
  The first name settled all 91, and each was on the ID list.
- **62 names** are not on either ID list for that committee, though the person is right: members joined or left between the dates.
  46 people on both ID lists were not read from the page, and 5 entries ran together and were left out.

**Older Congresses** (from our own member records): two members of one state shared a surname in 1.8% of House terms from 1869 to 1995
(544 of 30,737) and 0.4% of Senate terms (28 of 6,744), so the first name is needed there too.

**Suggested rule, for the operator to decide:** link only when chamber, Congress, state, surname and first name leave exactly one member; list
everything else for a person to look at. Never pick between two.

**Not tested:** editions before 2014, where print and scanning differ, and subcommittees. The 2012 and 2024 editions were not available in this form. The reading script was for this test only and is not in the repository.
