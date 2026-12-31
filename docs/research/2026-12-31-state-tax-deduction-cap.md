# The $10,000 cap on state and local taxes: who lost the deduction, whose taxes rose, and how members voted

Bills: 115 HR 1

**Law:** P.L. 115-97 (H.R. 1, 115th Congress), signed 22 December 2017. From tax year 2018 a household could deduct at most $10,000 of state and local taxes from its federal taxable income. The same law cut
most tax rates and nearly doubled the standard deduction.

## Answer

1. **The deduction shrank by three quarters.** Taxes deducted fell from $622 billion to $146 billion for the nation. In the fifth of districts that used it most, the average went from $9,510 to $1,905 per return, and the share of returns that itemize from 43% to 20%.
2. **"Federal taxes rose in the districts that used it most" is not true for any of those districts as a whole.** Their tax fell by 1.1 points of income on average (95% range of the average: 1.0 to 1.4). It fell more, by 1.5 points (1.4 to 1.6), in the districts that used it least. Tax rose in one of the 418 districts, Michigan's 13th, which used it little.
   Single households can still have paid more; averages of a district do not show them.
3. **Republicans from districts that used it most did vote no more often.** 10 of the 12 no votes came from the top fifth of Republican districts, and 11 of the 12 from New York, New Jersey and California. Still, 37 of the 47 members in that top fifth voted yes.

![Change in federal tax by district](state-tax-deduction-cap/tax_rate_change.png)

![Votes of House Republicans](state-tax-deduction-cap/votes.png)

| Districts, by use of the deduction in 2017 | Deducted per return, 2017 | 2018 | Tax as % of income, 2017 | 2018 | Change, points | 95% range of the average |
|---|---|---|---|---|---|---|
| Lowest fifth | $1,217 | $366 | 12.3 | 10.7 | -1.5 | -1.6 to -1.4 |
| Second | $2,020 | $562 | 12.5 | 11.0 | -1.5 | -1.6 to -1.3 |
| Third | $2,953 | $780 | 13.7 | 12.3 | -1.5 | -1.7 to -1.3 |
| Fourth | $4,240 | $1,102 | 14.9 | 13.5 | -1.4 | -1.6 to -1.2 |
| Highest fifth | $9,510 | $1,905 | 17.6 | 16.5 | -1.1 | -1.4 to -1.0 |

With each district's mix of incomes held at 2017, the falls are 1.7 points in the lowest fifth and 1.2 in the highest.

**Where the difference sits: at the top of the income scale.** For returns of $500,000 or more, tax fell by 3.0 points of income in the lowest fifth, and by 0.4 in the highest. For returns of $25,000 to $50,000 it fell by 1.0 and 1.1 ([classes.csv](state-tax-deduction-cap/classes.csv)).

**The vote.** Districts of Republicans who voted no deducted $8,264 per return, those who voted yes $2,886. Shuffled votes gave a difference as large in none of 20,000 draws. Members who voted no also stood $1,728 above the average of their own state's Republicans, as large in 0.2% of draws within states. All 189 Democrats who voted, voted no, so party
explains far more of the vote than the deduction does. All figures: [votes.csv](state-tax-deduction-cap/votes.csv), [groups.csv](state-tax-deduction-cap/groups.csv), [districts.csv](state-tax-deduction-cap/districts.csv).

## Reliability

| Statement | Tier |
|---|---|
| Deductions and tax by district and year | established (tax returns, counted by the IRS; see the limits below) |
| Tax fell in the districts that used the deduction most, and fell less than elsewhere | established for 2017 against 2018 |
| The cap is why it fell less there | estimated: the gap is widest among high incomes, as the cap would do, but one year before the law cannot rule out other causes |
| Republicans from such districts voted no more often | established as a pattern; the reason of any one member is not known |

**Mind.** The IRS places returns in districts by ZIP code and leaves out those it cannot match. It moves or drops figures of fewer than 20 returns, and drops a single return that makes up too much of a figure ([guide](https://www.irs.gov/pub/irs-soi/17incddocguide.docx)). The tax figure is total tax liability, which includes self-employment tax. One district's fall of 5 points (Texas 4th) comes from its high 2017 figure; the cause is not known. Rich districts can swing with the stock market from one year to the next.

**Does it agree with others?** Altig and others estimate that the law raised lifetime spending by 1.6% in red states and 1.3% in blue states, and among the richest tenth by 2.0% and 1.2%, "with the gap driven almost entirely by the SALT deduction limitation"
([National Tax Journal 2020](https://doi.org/10.17310/ntj.2020.4.08)). Same direction, another measure. Only the abstract was read.

## What the study found out about our data

- **District tax data for 2017 is published but not loaded.** We hold 2018 to 2023. 2017 is the only year before the law in this series, and the IRS page lists no earlier one. The nine income classes are the same as later, but written as words (`Under $1`), and the total is a row named `Total` where later files write 0.
- **The 2017 guide does not say which district lines it uses**; the 2018 guide names the 116th Congress. From 2017 to 2018 the number of returns changed by up to 18% in Pennsylvania's districts and by less than 5% in every other district, so only Pennsylvania's lines differ.
- Every state's districts add up to the state's own row in both years, within 0.5%.
- Votes, terms and districts joined without a gap: each of the 432 voting or absent members has one district.
- `mart_district_members` holds the 119th Congress only. Districts of 2017 had to come from `core.membership`.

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

**Seen before the method was fixed:** the national sums of deductions, income and tax for 2018-2023, and the total of the vote.
**Correction:** the method says ten income classes. There are nine in both years; the tenth value in the database is the total.

## Repeat it

```bash
uv run --no-project --with "psycopg[binary]" --with numpy --with matplotlib python docs/research/state-tax-deduction-cap/study.py
```

It takes a few seconds, only reads the database (`postgresql:///opendiscourse?port=5434` unless `OPENDISCOURSE_DATABASE_URL` names another), and stops if the IRS file is no longer the one used here. Keeping that file belongs to loading it (CLO-356).
