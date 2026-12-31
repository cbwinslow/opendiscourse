# The $10,000 cap on state and local taxes: who lost the deduction, whose taxes rose, and how members voted

**Law:** P.L. 115-97 (H.R. 1, 115th Congress), signed 22 December 2017. From tax year 2018 a household could deduct at most $10,000 of state and local taxes from its federal taxable income. The same law cut
most tax rates and nearly doubled the standard deduction.

## Method, fixed before the result

This part was committed on its own before any figure was computed.

**Questions**

1. How much of the deduction disappeared, and where?
2. Is it true that federal taxes rose in the districts that used the deduction most?
3. Did House Republicans from those districts vote against the law more often than other Republicans?

**Data**

- Internal Revenue Service, Statistics of Income by congressional district, tax years 2017 and 2018, ten income classes. 2018 is in `fact.irs_soi_district_value`. 2017 is not loaded; the script reads the publisher's file.
- House roll call 699 of 2017 (20 December, final passage, 224 to 201): `core.roll_call`, `fact.member_vote`. Members are matched to districts by their official identifier and term, never by name.

**Definitions**

- *Use of the deduction*: taxes paid deducted on Schedule A (`A18300`) in 2017, divided by all returns (`N1`), in dollars per return. Districts are split into five equal groups by this figure.
- *Tax rate*: total tax liability (`A10300`) divided by adjusted gross income (`A00100`), in percent.
- Pennsylvania drew new districts in 2018, so it is left out of questions 1 and 2, but kept in question 3, which needs only the 2017 lines.

**Tests**

1. Change from 2017 to 2018 in deducted taxes per return and in the share of returns that itemize, for each group.
2. Change in the tax rate for each group. The claim "federal taxes rose in the districts that used the deduction most" fails if the average change in the highest group is below zero. The range comes from drawing whole states
   again 5,000 times, because districts of one state share its taxes. Repeated with each district's 2017 mix of incomes held fixed, so that a change of incomes does not pass for a change of rates, and for each income class.
3. Among Republicans who voted: average use of the deduction for those who voted no against those who voted yes, tested by shuffling the votes 20,000 times; then shuffling within each state only.

**What this cannot show.** The cap came together with lower rates and a larger standard deduction, so question 2 measures the whole law in places that used the deduction, not the cap alone. Two years are compared, and only
one of them is before the law. Some households paid 2018 property tax early, in December 2017, which raises the 2017 figure. A vote has many reasons; a pattern across members says nothing about why one member voted as they did.
